"""Schede delle specie (issue #79): una pagina HTML per ogni specie della pagina wiki «Tree species records», con
primati, misure tipiche, altitudine, distribuzione nelle regioni del sito, monumentali e aspetto sulla mappa; per le specie dioiche
anche i tratti che distinguono maschi e femmine (sex_info, dai testi di index.html).

Nelle schede degli alberi delle mappe la specie è un link alla sua pagina, per le specie elencate in
species/index.json (scritto alla fine, con tutte le pagine della cartella). Si generano solo le specie indicate:

    python.exe -I scripts\\build_species.py "Acer platanoides" "Quercus robur" "Liriodendron tulipifera"

Con --keep-isolated non si interroga QLever (qualche minuto per specie): il «più isolato» resta quello della pagina
generata prima. Serve quando è cambiato solo il modello. species/index.html (l'elenco delle schede) è scritta a mano
e legge species/index.json.

Legge data/regions/*.geojson.gz (gli alberi delle regioni), data/world/monumental.geojson.gz (i monumentali di tutto
il mondo, anche fuori dalle regioni), scripts/masaf_trees.json (l'elenco MASAF), scripts/year_events.json (le frasi
sull'anno di «Più vecchio», copiate nella pagina), data/regions_boundaries.geojson e data/index.json; scrive species/<slug>.html dal modello scripts/species_template.html, con i dati della specie dentro
la pagina, e species/<slug>.mon.json con i monumentali della specie ([lon, lat, id, nome]), che la pagina scarica
solo quando si accende la casella «Monumentali». Se la specie ha sottospecie, varietà o cultivar con almeno SUB_MIN alberi,
anche species/<slug>.sub.json (sub_views): i numeri della pagina per ogni voce del menu accanto al nome, che la pagina scarica
quando si usa il menu. I contorni delle regioni li carica la pagina da
data/regions_boundaries.geojson. Alla fine riscrive species/index.json e species/records.json (write_index) con tutte le
schede della cartella: records.json lo legge species/records.html, il confronto dei record di tutte le specie (pagina
scritta a mano, collegata dall'elenco delle specie e dalla sezione «Alberi da record» delle schede). Le schede nuove e
quelle con dati nuovi le segna in news.json (news.py), per la scheda «Feed» del sito: va committato con le schede.
"""
import collections
import datetime
import gzip
import html
import json
import math
import multiprocessing
import re
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import fetch_trees as ft  # noqa: E402
import news  # noqa: E402

OUT_DIR = ROOT / "species"
SITE = "https://ivanbranco.github.io/tree-osm-qa/"      # indirizzo del sito, per l'anteprima sui social (og:url)
TEMPLATE = HERE / "species_template.html"
GRID = 0.1            # lato in gradi delle celle della mappa di densità
TOP = 5               # alberi per primato
MIN_SAMPLE = 20       # alberi minimi per mostrare una mediana
SUB_MIN = 100         # alberi minimi nelle regioni perché una sottospecie, varietà o cultivar abbia la sua voce nel menu
READERS = 4           # regioni lette insieme (processi)
GROUP_EN = {"Italia": "Italy", "Austria": "Austria", "Francia": "France", "Spagna": "Spain", "Irlanda": "Ireland",
            "Polonia": "Poland", "Germania": "Germany", "Regno Unito": "United Kingdom", "Stati Uniti": "United States"}

# nome della lista wiki (con maiuscole) per ogni voce di species_limits.json
RAW_NAMES = {" ".join(k.split()).lower(): k for k in ft._RAW_LIMITS if not k.startswith("_")}
BY_OBJ = {id(v): k for k, v in ft.SPECIES_LIMITS.items()}
# nomi comuni per il QID sp_q degli alberi (fetch_trees.save_species_names), in italiano e inglese come le schede
SP_NAMES = {k: ft.load_json(ft.SPECIES_NAMES_DIR / f"{k}.json") for k in ("it", "en")}


# Nomi della lista wiki che sono una varietà di un'altra specie della lista: niente scheda propria, i loro alberi si contano
# in quella della specie, con la loro voce nel menu. nome: (specie, rango come in INFRA_KEYS, epiteto)
MERGED = {"Washingtonia robusta": ("Washingtonia filifera", "var", "robusta")}


def wiki_name(props):
    """Nome della lista wiki per la specie dell'albero (sinonimi e scritture diverse compresi), o None."""
    lim = ft.species_limit(props)
    return RAW_NAMES.get(BY_OBJ.get(id(lim))) if lim is not None else None


def slug_of(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower().replace("×", "x")).strip("-")


def ring_area(ring):
    """Area in km² di un anello [lon, lat] sulla sfera."""
    r, s = 6371.0088, 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        s += math.radians(x2 - x1) * (2 + math.sin(math.radians(y1)) + math.sin(math.radians(y2)))
    return abs(s) * r * r / 2


def geom_area(g):
    polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
    return sum(ring_area(p[0]) - sum(ring_area(h) for h in p[1:]) for p in polys)


def median(vals):
    return round(statistics.median(vals), 2) if len(vals) >= MIN_SAMPLE else None


def histogram(vals, step, cap_q=0.99):
    """Conteggi per classi di larghezza step, fino al 99° percentile (le code lunghe sono quasi sempre errori)."""
    if len(vals) < MIN_SAMPLE:
        return None
    vs = sorted(vals)
    top = vs[min(len(vs) - 1, int(len(vs) * cap_q))]
    n = max(1, math.ceil(top / step))
    bins = [0] * n
    for v in vs:
        if v <= top:
            bins[min(n - 1, int(v // step))] += 1
    return {"step": step, "bins": bins, "over": sum(1 for v in vs if v > top)}


def elevation_stats(vals):
    """Quota degli alberi ("elev" dei file delle regioni, fetch_trees.add_elevation) per il riquadro «Altitudine»:
    mediana, fascia del 90% centrale (dal 5° al 95° percentile) e istogramma dallo 0,5° al 99,5° percentile (le code
    sono tagliate da entrambe le parti: in mare il modello dà la profondità, quindi valori negativi), con classi di
    10, 20, 50, 100, 200 o 500 m, le più strette che stanno in 30 colonne. start = quota della prima classe; under e
    over = alberi fuori dal grafico. In metri interi; None con meno di MIN_SAMPLE alberi."""
    if len(vals) < MIN_SAMPLE:
        return None
    vs = sorted(vals)
    q = lambda p: vs[min(len(vs) - 1, int(len(vs) * p))]   # noqa: E731
    lo, hi = q(0.005), q(0.995)
    step = next((s for s in (10, 20, 50, 100, 200) if (hi - lo) / s <= 30), 500)
    start = math.floor(lo / step) * step
    n = max(1, math.ceil((hi - start) / step))
    bins = [0] * n
    for v in vs:
        if lo <= v <= hi:
            bins[min(n - 1, int((v - start) // step))] += 1
    # lo, hi: quota più bassa e più alta del grafico (0,5° e 99,5° percentile), per species/records.html
    return {"n": len(vs), "med": round(statistics.median(vs)), "p5": round(q(0.05)), "p95": round(q(0.95)),
            "lo": round(lo), "hi": round(hi),
            "hist": {"step": step, "start": start, "bins": bins, "under": sum(1 for v in vs if v < lo),
                     "over": sum(1 for v in vs if v > hi)}}


def scatter(pairs, nx=120, ny=80, cap_q=0.99):
    """Nuvola di punti (x, y) per i grafici dei rapporti: le coppie raccolte in una griglia di nx × ny celle fino al 99°
    percentile di ciascun asse (le code lunghe sono quasi sempre errori). pts = [i, j, alberi, i, j, alberi, ...], con
    i e j indici della cella (x da i·sx a (i+1)·sx); over = coppie fuori dal grafico. Le misure su OSM sono quasi
    sempre arrotondate, quindi le celle occupate sono poche rispetto agli alberi."""
    if len(pairs) < MIN_SAMPLE:
        return None
    def top(vals):
        vs = sorted(vals)
        return vs[min(len(vs) - 1, int(len(vs) * cap_q))]
    tx, ty = top([x for x, _ in pairs]), top([y for _, y in pairs])
    if tx <= 0 or ty <= 0:
        return None
    sx, sy = tx / nx, ty / ny
    cells, over = collections.Counter(), 0
    for x, y in pairs:
        if x > tx or y > ty:
            over += 1
            continue
        cells[(min(nx - 1, int(x / sx)), min(ny - 1, int(y / sy)))] += 1
    pts = [v for (i, j), c in sorted(cells.items()) for v in (i, j, c)]
    return {"sx": round(sx, 5), "sy": round(sy, 5), "nx": nx, "ny": ny, "pts": pts, "over": over}


def species_colors():
    """«Colori delle specie» di index.html (SPECIES_COLORS): {specie: [colore, mesi o None, autunnale]}. Servono a dire
    se il disegno della specie è dedicato o quello generico."""
    src = (ROOT / "index.html").read_text(encoding="utf-8")
    block = src[src.index("const SPECIES_COLORS = {"):]
    block = block[:block.index("};")]
    out = {}
    for m in re.finditer(r'"([A-Z][a-z]+ [a-z-]+)": \["(#[0-9a-fA-F]{6})", (null|\[[\d, ]+\])(, true)?\]', block):
        out[m.group(1)] = [m.group(2), json.loads(m.group(3)), bool(m.group(4))]
    return out


def species_spots():
    """«Chiome a macchiette» di index.html (SPECIES_SPOTS): {specie: {"leaf": [chioma, macchietta, macchietta],
    "autumn": [...]}}. Anche queste fanno dedicato il disegno della specie."""
    src = (ROOT / "index.html").read_text(encoding="utf-8")
    block = src[src.index("const SPECIES_SPOTS = {"):]
    block = block[:block.index("};")]
    cols = r'\[((?:"#[0-9a-fA-F]{6}",? ?){3})\]'
    return {m.group(1): {"leaf": re.findall(r"#[0-9a-fA-F]{6}", m.group(2)), "autumn": re.findall(r"#[0-9a-fA-F]{6}", m.group(3))}
            for m in re.finditer(r'"([A-Z][a-z]+ [a-z-]+)": \{ leaf: ' + cols + r', autumn: ' + cols + r' \}', block)}


def species_seasons():
    """Calendari propri di alcune specie (SPECIES_SEASONS di index.html): {specie: {"leaves": [primo, ultimo mese],
    "autumn": [...], "bare": [...]}}, emisfero nord. La scheda li mostra al posto dei mesi di tutte le caducifoglie."""
    src = (ROOT / "index.html").read_text(encoding="utf-8")
    block = src[src.index("const SPECIES_SEASONS = {"):]
    block = block[:block.index("};")]
    rng = r'\[(\d+), (\d+)\]'
    return {m.group(1): {"leaves": [int(m.group(2)), int(m.group(3))], "autumn": [int(m.group(4)), int(m.group(5))],
                         "bare": [int(m.group(6)), int(m.group(7))]}
            for m in re.finditer(r'"([A-Z][a-z]+ [a-z-]+)": \{ leaves: ' + rng + r', autumn: ' + rng + r', bare: ' + rng + r' \}',
                                 block)}


# corteccia di un colore proprio (TRUNK_COLOR in index.html: tenerli uguali; Populus alba: il colore del tronco giovane)
BARK = {"Betula utilis": "#f4f1e8", "Acer griseum": "#b5532b", "Populus alba": "#d3d3ca"}


_SEX_ENTRY = re.compile(r'(?:"([^"]+)"|([A-Z][a-z]+)): \{ female: ("(?:[^"\\]|\\.)*"),\s*male: ("(?:[^"\\]|\\.)*") \}')


def _sex_entries(text):
    """Voci «chiave: { female: "...", male: "..." }» di un pezzo di index.html: {chiave: {"female", "male"}}."""
    return {m.group(1) or m.group(2): {"female": json.loads(m.group(3)), "male": json.loads(m.group(4))}
            for m in _SEX_ENTRY.finditer(text)}


def sex_info(n, counts):
    """I due sessi di una specie dioica, per il paragrafo «Maschio e femmina» della scheda: i tratti che li distinguono
    (L.sexTraits di index.html, in italiano e in inglese: tenuti lì, qui si leggono soltanto), la foto di Commons e la
    sua didascalia se ci sono (SEX_PHOTO, L.sexPhotoAlt) e gli alberi con sex=male / sex=female nelle regioni.
    La chiave è la specie o, per tutte le sue specie, il genere. None se la specie non è in L.sexTraits."""
    src = (ROOT / "index.html").read_text(encoding="utf-8")

    def blocks(start, end):         # i pezzi tra start e end: il primo è dei testi italiani, il secondo degli inglesi
        out, i = [], src.find(start)
        while i >= 0:
            j = src.index(end, i)
            out.append(_sex_entries(src[i:j]))
            i = src.find(start, j)
        return out
    traits, alts = blocks("sexTraits: {", "\n    },"), blocks("sexPhotoAlt: {", "\n")
    photos = (blocks("const SEX_PHOTO = {", "\n") or [{}])[0]
    if len(traits) != 2:
        sys.exit("index.html: sexTraits non trovato due volte (it, en)")
    keys = [n, n.split()[0]]
    key = next((k for k in keys if k in traits[0] and k in traits[1]), None)
    if key is None:
        return None
    pk = next((k for k in keys if k in photos), None)
    out = {"n": {x: counts.get(x, 0) for x in ("male", "female")}}
    for x in ("male", "female"):
        out[x] = {"it": traits[0][key][x], "en": traits[1][key][x]}
        if pk:
            out[x]["img"] = photos[pk][x]
            out[x]["alt"] = {lang: a[pk][x] for lang, a in zip(("it", "en"), alts) if pk in a}
    return out


def synonyms_of(n, counts):
    """Sinonimi di whitelist.json (e nomi di MERGED) che valgono come la specie n, contati con lei in tutta la pagina:
    [[nome come in whitelist.json, alberi nelle regioni con quel nome]], dal più usato. Vuoto se non ne ha."""
    target = ft.norm_species(n)
    out = [[alt, counts.get(ft.norm_species(alt), 0)] for alt, name in ft._WL.get("synonyms", {}).items()
           if ft.norm_species(ft.syn_base(name)) == target]
    out += [[m, counts.get(m, 0)] for m, x in MERGED.items() if x[0] == n]
    return sorted(out, key=lambda r: (-r[1], r[0]))


# Sottospecie, varietà e cultivar degli alberi contati come la specie: i tag letti, in ordine (il primo che c'è).
# Solo i tag: gli alberi con la cultivar o la varietà scritta in species non hanno il nome della lista (wiki_name)
INFRA_KEYS = {"ssp": ("taxon:subspecies",), "var": ("taxon:variety", "variety"), "cv": ("taxon:cultivar", "cultivar")}
RANK_WORD = {"ssp": r"(?:subsp|ssp)\.?", "var": r"var\.?", "cv": r"cv\.?"}
NO_QUOTES = str.maketrans("", "", "'‘’`´\"“”")


def infra_value(n, k, v):
    """Valore di sottospecie, varietà o cultivar da contare per la specie n, per riunire le scritture diverse dello
    stesso nome: senza virgolette e spazi in più, senza la specie e il rango davanti ("Acer platanoides 'Globosum'" ->
    "Globosum", "Acer platanoides var. Emerald Queen" -> "Emerald Queen"). La sottospecie è il nome intero con
    "subsp." ("laricio" e "Pinus nigra ssp. laricio" -> "Pinus nigra subsp. laricio"). "" se non resta niente."""
    v = " ".join(v.translate(NO_QUOTES).split())
    # la specie davanti, anche con x o senza il segno di ibrido
    sp = r"\s+".join("[×xX]?" if w == "×" else re.escape(w) for w in n.split()).replace(r"\s+[×xX]?\s+", r"\s+(?:[×xX]\s+)?")
    v = re.sub(rf"^{sp}(?:\s+|$)", "", v, flags=re.I)
    v = re.sub(rf"^{RANK_WORD[k]}\s+", "", v, flags=re.I).strip()
    if k == "ssp" and v:
        return f"{n} subsp. {v}" if " " not in v else re.sub(r"(?<!\S)ssp\.?(?!\S)", "subsp.", v)
    return v


def infra_of(counts):
    """{"ssp" | "var" | "cv": [[nome, alberi]]}, dal più usato; le scritture che differiscono solo per le maiuscole
    sono un nome solo, scritto come la più usata. Senza le chiavi vuote."""
    out = {}
    for k, c in counts.items():
        by = {}
        for v, m in c.items():
            by.setdefault(v.casefold(), collections.Counter())[v] = m
        rows = [[f.most_common(1)[0][0], sum(f.values())] for f in by.values()]
        if rows:
            out[k] = sorted(rows, key=lambda r: (-r[1], r[0]))
    return out


def subs_of(n, pr):
    """Sottospecie, varietà e cultivar dell'albero pr della specie n: {(rango, nome)}, dai tag (INFRA_KEYS) e dal nome in
    species se è un sinonimo di una sottospecie o varietà (ft.SYNONYM_SSP) o un nome di MERGED. Non legge la cultivar o la
    varietà scritta per esteso in species: quegli alberi non sono nella scheda (wiki_name)."""
    out = {(k, v) for k, keys in INFRA_KEYS.items()
           for v in {infra_value(n, k, x) for x in str(next((pr[t] for t in keys if pr.get(t)), "")).split(";")} - {""}}
    if full := ft.SYNONYM_SSP.get(ft.norm_species(pr.get("species") or "")):
        k = "var" if " var. " in full else "ssp"
        out.add((k, infra_value(n, k, full)))
    if m := MERGED.get(wiki_name(pr)):
        out.add(m[1:])
    return out


def new_stats():
    """Conteggi vuoti degli alberi di una scheda, o di una voce del suo menu (add_tree, build_data)."""
    c = collections.Counter
    return {"feats": [], "per_region": c(), "grid": c(), "ids": set(), "lt": c(), "lc": c(), "fruit": c(), "it": c(), "en": c(),
            "qid": c(), "sex": c(), "syn": c(), "issues": 0, "sample": None, "sp_q": c(), "infra": {k: c() for k in INFRA_KEYS},
            "trees": [], "mon": [], "masaf": 0}


def add_tree(s, slug, f, count):
    """Aggiunge ai conteggi s l'albero f della regione slug; count: alberi della regione (per l'albero d'esempio)."""
    pr, (lon, lat) = f["properties"], f["geometry"]["coordinates"]
    s["per_region"][slug] += 1
    s["ids"].add(pr["id"])
    s["grid"][(round(math.floor(lon / GRID) * GRID + GRID / 2, 3), round(math.floor(lat / GRID) * GRID + GRID / 2, 3))] += 1
    if pr.get("issues", "|") != "|":   # segnalati: ceppi compresi, come il totale (per_region)
        s["issues"] += 1
    if pr.get("stump"):
        return
    s["feats"].append((slug, f))
    # come leafOf di index.html: lt (palm per le palme, anche con un altro leaf_type) prima del tag
    s["lt"][pr.get("lt") or pr.get("leaf_type")] += 1
    s["lc"][pr.get("leaf_cycle") if pr.get("leaf_cycle") in ft.LEAF_CYCLE else pr.get("lc")] += 1
    if pr.get("fruit"):
        s["fruit"][(pr["fruit"], pr.get("fm") or "")] += 1
    if pr.get("sex"):
        s["sex"][pr["sex"]] += 1
    if wiki_name(pr) in MERGED:        # nomi comuni, elemento Wikidata ed esempio sono quelli della specie
        return
    for k in ("it", "en"):   # dalla tabella dei nomi (sp_q) o, nei file scritti prima, sp_it / sp_en
        if nm := pr.get("sp_" + k) or SP_NAMES[k].get(pr.get("sp_q")):
            s[k][nm] += 1
    if pr.get("hint_sw"):
        s["qid"][pr["hint_sw"]] += 1
    if pr.get("sp_q"):
        s["sp_q"][pr["sp_q"]] += 1
    # albero d'esempio per «vedi sulla mappa»: nella regione più piccola, senza errori, con la chioma mappata
    if pr.get("issues", "|") == "|" and pr.get("diameter_crown"):
        key = (count, pr["id"])
        if s["sample"] is None or key < s["sample"][0]:
            s["sample"] = (key, slug, pr["id"])


FEATURE = '{"type":"Feature",'      # inizio di ogni albero nei file delle regioni


def read_region(job):
    """(slug, alberi con species=*, alberi dei nomi della lista wiki wanted), in un processo a parte. Legge un albero alla
    volta, senza tenere in memoria tutta la regione. None al posto dei numeri se la regione non c'è."""
    slug, wanted = job
    p = ROOT / "data" / "regions" / f"{slug}.geojson.gz"
    if not p.exists():
        return slug, None, []
    with gzip.open(p, "rt", encoding="utf-8") as fh:
        text = fh.read()
    if FEATURE in text:
        dec = json.JSONDecoder()

        def trees():
            i = text.find(FEATURE)
            while i >= 0:
                f, end = dec.raw_decode(text, i)
                yield f
                i = text.find(FEATURE, end)
    else:
        def trees():
            yield from json.loads(text)["features"]
    n_sp, out = 0, []
    for f in trees():
        if not f["properties"].get("species"):
            continue
        n_sp += 1
        if wiki_name(f["properties"]) in wanted:
            fresh_limits(f)
            out.append(f)
    return slug, n_sp, out


def sub_views(n, s, mon, build):
    """Menu accanto al nome della scheda n: (voci, dati), (None, None) se nessuna sottospecie, varietà o cultivar ha almeno
    SUB_MIN alberi nelle regioni. voci, nella pagina: {"none": alberi senza nessuna, "list": [[chiave "rango|nome", nome,
    alberi, nome in species se è di MERGED]], "small": [quante sotto SUB_MIN, alberi]}. dati, in <slug>.sub.json:
    {chiave o "none": i numeri della pagina per quegli alberi}, con i monumentali come id (i punti sono in .mon.json).
    mon: [(monumentale, sue sottospecie…)]; build: build_data già pronta, che vuole solo i conteggi."""
    names = {}
    for _, _, subs in s["trees"]:
        for (k, low), v in {(k, v.casefold()): v for k, v in subs}.items():
            names.setdefault((k, low), collections.Counter())[v] += 1
    order = sorted(names, key=lambda x: (-sum(names[x].values()), x))
    keys = [x for x in order if sum(names[x].values()) >= SUB_MIN]
    if not keys:
        return None, None
    small, out, menu = [x for x in order if x not in keys], {}, []
    for key in [None, *keys]:
        # None: gli alberi senza nessuna sottospecie, varietà o cultivar, anche tra quelle con pochi alberi
        ok = (lambda subs: not subs) if key is None else (lambda subs: key in {(k, v.casefold()) for k, v in subs})
        w = new_stats()
        for slug, f, subs in s["trees"]:
            if ok(subs):
                add_tree(w, slug, f, 0)
        for f, subs in mon:
            if ok(subs):
                w["mon"].append(f["properties"]["id"])
                if f["properties"]["id"] not in s["ids"] and not f["properties"].get("stump"):
                    w["feats"].append((None, f))
        name = next((m for m, x in MERGED.items() if key and (x[0], x[1], x[2].casefold()) == (n, *key)), None)
        d = build(n, w, view=True)
        d["wiki"] = wiki_of(name or n) if name or key is None else {}     # il record della lista wiki è della specie
        d["stats"].pop("lat", None)
        d["regions"], d["nations"] = ({k: r["n"] for k, r in d[x].items() if r["n"]} for x in ("regions", "nations"))
        d["mon"] = w["mon"]
        out["none" if key is None else "|".join(key)] = d
        if key:
            menu.append(["|".join(key), names[key].most_common(1)[0][0], d["total"], *([name] if name else [])])
    return {"none": out["none"]["total"], "list": menu, "small": [len(small), sum(sum(names[x].values()) for x in small)]}, out


WIKI_KEYS = ("height", "circumference", "height_circ_ratio", "crown_circ_ratio", "height_source", "circumference_source",
             "height_url", "circumference_url")


def wiki_of(n, merged=()):
    """Record e medie della lista wiki per la scheda; *_source e *_url: fonte del record (se non è monumentaltrees.com) e
    link alla sua pagina, per species/records.html. Con i nomi di MERGED contati nella scheda, per ogni misura il record più
    grande tra tutti e nessuna media: sulla wiki le medie sono separate."""
    lims = [ft._RAW_LIMITS.get(x, {}) for x in (n, *merged)]
    if not merged:
        return {k: lims[0][k] for k in WIKI_KEYS if lims[0].get(k)}
    out = {}
    for k in ("height", "circumference"):
        top = max((x for x in lims if x.get(k)), key=lambda x: x[k], default={})
        out.update({y: top[y] for y in (k, f"{k}_source", f"{k}_url") if top.get(y)})
    return out


def wikipedia_info(qid):
    """Voci di Wikipedia (it, en) dell'elemento Wikidata della specie e la loro immagine principale (pageimages, la
    foto in testa alla voce): {"it": {"url", "img"}, "en": {...}}. Autore e licenza della foto li chiede la pagina a
    Commons, come la scheda dell'albero. Vuoto senza qid; None se Wikidata, Wikipedia o Commons non rispondono (main
    riprende allora le voci della pagina generata prima, se c'è)."""
    import urllib.parse
    import urllib.request

    def get(url):
        req = urllib.request.Request(url, headers={"User-Agent": ft.HEADERS["User-Agent"]})
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    out = {}
    if not qid:
        return out
    try:
        ent = get(f"https://www.wikidata.org/wiki/Special:EntityData/{qid}.json")["entities"]
        ent = next(iter(ent.values()))
        for lang in ("it", "en"):
            title = (ent.get("sitelinks", {}).get(f"{lang}wiki") or {}).get("title")
            if not title:
                continue
            q = get(f"https://{lang}.wikipedia.org/w/api.php?action=query&format=json&formatversion=2&prop=pageimages"
                    f"&piprop=name&titles={urllib.parse.quote(title)}")
            page = q["query"]["pages"][0]
            out[lang] = {"url": f"https://{lang}.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}",
                         "img": page.get("pageimage")}
        # ripiego: l'immagine dell'elemento Wikidata (P18)
        p18 = ent.get("claims", {}).get("P18")
        if p18:
            out["p18"] = p18[0]["mainsnak"]["datavalue"]["value"]
        # anteprima sui social (og:image): l'indirizzo diretto della foto della voce inglese (o italiana, o P18),
        # larga 1200 px, chiesto a Commons
        img = (out.get("en") or {}).get("img") or (out.get("it") or {}).get("img") or out.get("p18")
        if img:
            q = get("https://commons.wikimedia.org/w/api.php?action=query&format=json&formatversion=2&prop=imageinfo"
                    f"&iiprop=url&iiurlwidth=1200&titles={urllib.parse.quote('File:' + img)}")
            info = (q["query"]["pages"][0].get("imageinfo") or [{}])[0]
            if info.get("thumburl"):
                out["og"] = info["thumburl"].split("?")[0]      # senza i parametri utm_* aggiunti dall'API
    except Exception as e:  # noqa: BLE001 - la foto non è indispensabile
        print(f"{qid}: Wikipedia non risponde ({e})", file=sys.stderr)
        return None
    return out


LIMIT_CHECKS = {"height_species", "circumference_species", "too_slender_species"}


def fresh_limits(f):
    """Rifà sull'albero f i check che usano la voce della specie in species_limits.json: per una specie aggiunta da poco
    alla lista wiki la regione non li ha ancora, e nella scheda i primati oltre il record resterebbero senza ⚠ (e
    conterebbero nelle mediane). Gli altri errori restano quelli della regione."""
    pr = f["properties"]
    now = ft.checks({k: v for k, v in pr.items() if isinstance(v, str)}, f["geometry"]["coordinates"], pr["id"])[0]
    old = [c for c in (pr.get("issues") or "").split("|") if c]
    codes = [c for c in old if c not in LIMIT_CHECKS] + [c for c in now if c in LIMIT_CHECKS]
    if set(codes) != set(old):
        pr["issues"] = "|" + "".join(f"{c}|" for c in codes)


def most_common(c):
    return c.most_common(1)[0][0] if c else None


def main(names, keep_isolated=False):
    for n in names:
        if " ".join(n.split()).lower() not in RAW_NAMES:
            sys.exit(f"{n}: non è nella lista wiki (species_limits.json)")
    # il nome scritto come nella lista wiki ("quercus robur" -> "Quercus robur"): è quello che dà wiki_name agli alberi
    names = list(dict.fromkeys(RAW_NAMES[" ".join(n.split()).lower()] for n in names))
    for n in names:
        if n in MERGED:
            sys.exit(f"{n}: non ha una scheda, i suoi alberi sono in quella di {MERGED[n][0]}")
    want = {n: slug_of(n) for n in names}
    page_of = {**{n: n for n in names}, **{m: x[0] for m, x in MERGED.items() if x[0] in names}}   # nome -> scheda
    regions = ft.load_json(HERE / "regions.json")
    rinfo = {r["slug"]: r for r in regions}
    index = ft.load_json(ROOT / "data" / "index.json")["regions"]
    bounds = ft.load_json(ROOT / "data" / "regions_boundaries.geojson")["features"]
    group_of = {f["properties"]["key"]: f["properties"]["group"] for f in bounds}
    area = {f["properties"]["key"]: round(geom_area(f["geometry"]), 1) for f in bounds}

    S = {n: new_stats() for n in names}
    sp_trees = collections.Counter()      # alberi con species=* per regione
    # data dei dati: l'aggiornamento più recente tra le regioni lette. Sul PC data/regions può essere più vecchio di
    # data/index.json (le parti della release si scaricano separatamente): allora vale l'ora del file della regione
    updated = ""
    with multiprocessing.Pool(READERS) as pool:
        for slug, n_sp, feats in pool.imap(read_region, [(r["slug"], frozenset(page_of)) for r in regions]):
            if n_sp is None:
                continue
            p = ROOT / "data" / "regions" / f"{slug}.geojson.gz"
            written = datetime.datetime.fromtimestamp(p.stat().st_mtime, datetime.timezone.utc)
            updated = max(updated, min(index.get(slug, {}).get("updated", ""), written.strftime("%Y-%m-%dT%H:%M:%SZ")))
            sp_trees[slug] = n_sp
            for f in feats:
                pr = f["properties"]
                name = wiki_name(pr)
                n = page_of[name]
                s = S[n]
                if name in MERGED:
                    s["syn"][name] += 1
                elif (ns := ft.norm_species(pr["species"])) in ft.SYNONYMS:      # contato con il nome di un sinonimo
                    s["syn"][ns] += 1
                for k, keys in INFRA_KEYS.items():          # sottospecie, varietà e cultivar dei tag (infra_of)
                    for v in {infra_value(n, k, x) for x in str(next((pr[t] for t in keys if pr.get(t)), "")).split(";")} - {""}:
                        s["infra"][k][v] += 1
                s["trees"].append((slug, f, subs_of(n, pr)))
                add_tree(s, slug, f, index.get(slug, {}).get("count", 1e12))
            print(slug, n_sp, len(feats), file=sys.stderr)

    # monumentali (mappa mondiale): conteggio, punti e, se non sono già nelle regioni, candidati ai primati
    with gzip.open(ROOT / "data" / "world" / "monumental.geojson.gz", "rt", encoding="utf-8") as fh:
        mon = json.load(fh)["features"]
    mon_subs = {n: [] for n in names}
    for f in mon:
        pr = f["properties"]
        n = page_of.get(wiki_name(pr))
        if n is None:
            continue
        lon, lat = f["geometry"]["coordinates"]
        S[n]["mon"].append([round(lon, 5), round(lat, 5), pr["id"], pr.get("name") or ""])
        mon_subs[n].append((f, subs_of(n, pr)))
        if pr["id"] not in S[n]["ids"] and not pr.get("stump"):
            fresh_limits(f)
            S[n]["feats"].append((None, f))
    masaf = ft.load_json(HERE / "masaf_trees.json")["trees"]
    for n in names:
        b = {ft.binomial(m) for m, page in page_of.items() if page == n}
        S[n]["masaf"] = sum(1 for t in masaf if ft.binomial(t.get("s") or "") in b)

    template = TEMPLATE.read_text(encoding="utf-8")
    OUT_DIR.mkdir(exist_ok=True)
    rels = [rinfo[slug]["rel"] for slug in index if slug in rinfo and rinfo[slug].get("rel")]
    for n, s in S.items():
        def build(n, s, view=False):
            return build_data(n, s, rinfo, index, sp_trees, group_of, area, updated, view)
        data = build(n, s)
        menu, views = sub_views(n, s, mon_subs[n], build)
        if menu:
            data["subs"] = menu
        if data["wp"] is None:      # Wikipedia non risponde: foto e link della pagina generata prima, se c'è
            data["wp"] = prev_wp(want[n])
            print(f"{n}: {'foto e link di Wikipedia dalla pagina precedente' if data['wp'] else 'pagina senza foto né link a Wikipedia'}",
                  file=sys.stderr)
        iso = None if keep_isolated else species_isolated(n, s, rels)
        if iso is None:     # QLever non risponde o --keep-isolated: resta la lista della pagina generata prima, se c'è
            iso = prev_isolated(want[n])
        if iso:
            data["records"]["isolated"] = iso
        js = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
        sci = n
        en = data["names"].get("en") or ""
        # anteprima sui social: con la foto la scheda grande, senza solo titolo e descrizione
        og = data["wp"].get("og")
        og_img = (f'<meta property="og:image" content="{html.escape(og)}">\n'
                  f'<meta property="og:image:alt" content="{html.escape(sci)}">\n') if og else ""
        page = (template.replace("{{DATA}}", js)
                .replace("{{TITLE}}", html.escape(f"{sci}{' (' + en + ')' if en else ''} · DendrOSM"))
                .replace("{{DESC}}", html.escape(f"{sci} on OpenStreetMap: records, typical sizes, where it is mapped "
                                                 f"and monumental trees, from {data['total']:,} mapped trees."))
                .replace("{{URL}}", f"{SITE}species/{want[n]}.html")
                .replace("{{OG_IMAGE}}", og_img)
                .replace("{{CARD}}", "summary_large_image" if og else "summary"))
        out = OUT_DIR / f"{want[n]}.html"
        out.write_text(page, encoding="utf-8")
        mon = json.dumps(s["mon"], ensure_ascii=False, separators=(",", ":"))
        (OUT_DIR / f"{want[n]}.mon.json").write_text(mon + "\n", encoding="utf-8")
        sub = OUT_DIR / f"{want[n]}.sub.json"
        if views:
            js_sub = json.dumps(views, ensure_ascii=False, separators=(",", ":"))
            sub.write_text(js_sub + "\n", encoding="utf-8")
        elif sub.exists():
            sub.unlink()
        print(f"{out.relative_to(ROOT)}: {data['total']} alberi, {len(js) // 1024} kB di dati, "
              f"{len(mon) // 1024} kB di monumentali" + (f", {len(views)} voci nel menu, {len(js_sub) // 1024} kB" if views else ""))
    write_index()


def species_isolated(n, s, rels):
    """«Più isolato» della specie (come il tab «Alberi da record», ft.isolated_top): i primi TOP tra gli alberi della
    specie delle pagine (regioni del sito e monumentali fuori dalle regioni), con la distanza dal più vicino tra gli
    altri alberi, i boschi e i filari di tutto il mondo. A QLever si chiedono gli alberi con uno dei valori di species
    usati da quegli alberi, dentro le relazioni delle regioni (rels) o tra i monumentali fuori dalle regioni; [] senza
    alberi, None se QLever non risponde."""
    where = {f["properties"]["id"]: slug for slug, f in s["feats"]}
    if not where:
        return []
    names = sorted({f["properties"]["species"] for _, f in s["feats"] if f["properties"].get("species")})
    extra = [i for i, slug in where.items() if slug is None]
    # specie e relazioni nello stesso gruppo del FILTER geof:sfContains: con la specie fuori dalla UNION, QLever
    # esaurisce la memoria (prova del 6/12/2026)
    left = (f"{{ VALUES ?sp {{ {' '.join(json.dumps(x, ensure_ascii=False) for x in names)} }}\n"
            f"    ?tree osmkey:species ?sp ; geo:hasGeometry/geo:asWKT ?g1 .\n"
            f"    VALUES ?rel {{ {' '.join(f'osmrel:{r}' for r in rels)} }} ?rel geo:hasGeometry/geo:asWKT ?rel_g .\n"
            f"    FILTER geof:sfContains(?rel_g, ?g1) }}"
            + (f" UNION {{ VALUES ?tree {{ {' '.join(f'osmnode:{i}' for i in extra)} }} }}" if extra else ""))
    rows = ft.isolated_top(left, where, n, TOP, pos={f["properties"]["id"]: f["geometry"]["coordinates"]
                                                      for _, f in s["feats"] if f.get("geometry")})
    if rows is None:
        return None
    feats = {f["properties"]["id"]: f for _, f in s["feats"]}
    out = []
    for tid, km, ref, kind, cap in rows:
        t = {"v": round(km, 3), "w": False, "r": where[tid], "id": tid,
             "name": feats[tid]["properties"].get("name") or "", "tags": {}}
        if cap:
            t["cap"] = 1
        else:
            t["nk"] = kind
        out.append(t)
    return out


def prev_isolated(slug):
    """«Più isolato» della pagina species/<slug>.html generata prima (None se manca)."""
    p = OUT_DIR / f"{slug}.html"
    d = page_data(p) if p.exists() else None
    return (d.get("records") or {}).get("isolated") if d else None


def prev_wp(slug):
    """Voci di Wikipedia e foto della pagina species/<slug>.html generata prima ({} se manca)."""
    p = OUT_DIR / f"{slug}.html"
    d = page_data(p) if p.exists() else None
    return (d.get("wp") or {}) if d else {}


def page_data(p):
    """Dati dentro una pagina species/<slug>.html già scritta (None se non è una scheda)."""
    m = re.search(r'<script type="application/json" id="data">(.*?)</script>', p.read_text(encoding="utf-8"), re.S)
    try:
        return json.loads(m.group(1).replace("<\\/", "</")) if m else None
    except ValueError:
        return None


def write_index():
    """species/index.json, da tutte le schede della cartella (anche quelle generate prima):
    - "pages": {nome in minuscolo: slug}. Lo legge index.html per il link sulla specie nella scheda dell'albero; il
      nome è quello della lista wiki, come sp_key degli alberi. Ci sono anche i nomi di MERGED, con la scheda della specie;
    - "subs": {nome di MERGED in minuscolo: voce del menu della scheda}, per aprirla già su quella voce (?sub=);
    - "list": una voce per scheda, in ordine di nome, per l'elenco species/index.html (pagina scritta a mano): nome,
      slug, nomi comuni, sinonimi, alberi, monumentali, tipo di foglia e ciclo, foto (quella della scheda in inglese).
    Scrive anche species/records.json (records_index), per la pagina species/records.html, e in news.json le schede nuove
    e quelle con dati nuovi rispetto ai due file di prima (news.page_changes)."""
    old = ft.load_json(OUT_DIR / "index.json", "list")
    old_dates = {r["slug"]: r.get("updated") for r in ft.load_json(OUT_DIR / "records.json", "list")}
    pages, subs, rows, recs, reg_names = {}, {}, [], [], {}
    for p in sorted(OUT_DIR.glob("*.html")):
        d = page_data(p)
        if not d or d.get("slug") != p.stem:
            continue
        pages[" ".join(d["name"].split()).lower()] = p.stem
        for key, _, _, *name in (d.get("subs") or {}).get("list", []):
            if name:
                pages[name[0].lower()], subs[name[0].lower()] = p.stem, key
        wp = d.get("wp") or {}
        img = (wp.get("en") or {}).get("img") or (wp.get("it") or {}).get("img") or wp.get("p18")
        # syn: i sinonimi di whitelist.json contati con la specie, per la ricerca dell'elenco
        row = {"name": d["name"], "slug": p.stem, "it": d["names"].get("it"), "en": d["names"].get("en"),
               "syn": [s[0] for s in d.get("synonyms") or []] or None,
               "n": d["total"], "mon": d.get("mon_n", 0), "lt": d.get("lt"), "lc": d.get("lc"), "img": img}
        rows.append({k: v for k, v in row.items() if v is not None})
        recs.append(records_row(d))
        for slug, r in (d.get("regions") or {}).items():
            reg_names[slug] = [r["name"], r.get("name_en") or r["name"]]
    rows.sort(key=lambda r: r["name"].lower())
    (OUT_DIR / "index.json").write_text(json.dumps({"pages": pages, "subs": subs, "list": rows}, ensure_ascii=False, indent=1) + "\n",
                                        encoding="utf-8")
    print(f"species/index.json: {len(pages)} pagine")
    records_index(recs, reg_names)
    new, upd = news.page_changes(old, old_dates, rows, {r["slug"]: r.get("updated") for r in recs}) if old else ([], [])
    if new or upd:
        news.add(news.SITE, new=new, upd=upd)
        print(f"news.json: {len(new)} schede nuove, {len(upd)} con dati nuovi (scheda «Feed» del sito)")


# primati della scheda (REC di species_template.html), nello stesso ordine
REC_KEYS = ("height", "trunk", "crown", "slender", "stocky", "oldest", "north", "south", "isolated")
LAT_KEYS = ("north", "south")   # primati di latitudine: nessun check li segnala (build_data)


def _rec_slim(t):
    """Albero di un primato della scheda senza la frase sull'anno ("ev"), che species/records.html non usa."""
    return {k: v for k, v in t.items() if k != "ev"}


def records_row(d):
    """Riga di species/records.json per la scheda d (i dati dentro la pagina), con gli stessi numeri che la scheda
    mostra:
    - "med": {misura: [mediana o None sotto MIN_SAMPLE, alberi del campione]} (stats);
    - "rec": {primato: {"top": il primo della classifica, segnalato o no, "ok": il primo non segnalato}}. "ok" manca
      se "top" non è segnalato (è lui); è None se la specie non ha valori non segnalati; manca anche se i primi TOP
      sono tutti segnalati e la scheda è stata generata prima di records_ok (la pagina dice di rigenerarla);
    - "ref": {"height" | "trunk": {"v": record della wiki, "src": fonte, "url": pagina della fonte, se c'è}}. La
      fonte è quella della scheda; per le schede generate prima che la scheda la salvasse, quella di
      species_limits.json se il record è lo stesso.
    - "elev": [quota più bassa, mediana, quota più alta, alberi] (elevation_stats: dallo 0,5° al 99,5° percentile;
      per le schede generate prima che li salvasse, i bordi delle classi occupate dell'istogramma). Manca sotto
      MIN_SAMPLE alberi con la quota;
    - "lat": {"bins": [[grado, alberi], …], "med": mediana o None sotto MIN_SAMPLE} (stats.lat, per il grafico
      «Latitudine»); manca nelle schede generate prima che la salvassero;
    "updated": la data dei dati della scheda."""
    st, ok_all = d.get("stats") or {}, d.get("records_ok")
    med = {k: [st[k].get("med"), st[k].get("n", 0)] for k in ("height", "trunk", "crown", "h_c", "cr_c") if k in st}
    ev, elev = st.get("elev"), None
    if ev:
        lo, hi = ev.get("lo"), ev.get("hi")
        if lo is None or hi is None:
            h = ev["hist"]
            used = [i for i, c in enumerate(h["bins"]) if c]
            lo = h["start"] + h["step"] * used[0] if used else ev["p5"]
            hi = h["start"] + h["step"] * (used[-1] + 1) if used else ev["p95"]
        elev = [lo, ev["med"], hi, ev["n"]]
    rec = {}
    for k in REC_KEYS:
        lst = (d.get("records") or {}).get(k) or []
        if not lst:
            continue
        r = {"top": _rec_slim(lst[0])}
        if lst[0]["w"]:
            ok = next((t for t in lst if not t["w"]), None)
            if ok is not None:
                r["ok"] = _rec_slim(ok)
            elif ok_all is not None:
                r["ok"] = _rec_slim(ok_all[k]) if ok_all.get(k) else None
        rec[k] = r
    w, lim = d.get("wiki") or {}, ft._RAW_LIMITS.get(d["name"], {})
    ref = {}
    for k, key in (("height", "height"), ("trunk", "circumference")):
        if not w.get(key):
            continue
        # scheda generata prima che salvasse la fonte (records_ok manca): fonte e link di adesso, se il record è
        # uguale; altrimenti la fonte non si sa
        src = w if ok_all is not None else lim if lim.get(key) == w[key] else None
        ref[k] = {"v": w[key]}
        if src is not None:
            ref[k]["src"] = src.get(f"{key}_source") or "monumentaltrees.com"
            if src.get(f"{key}_url"):
                ref[k]["url"] = src[f"{key}_url"]
    row = {"name": d["name"], "slug": d["slug"], "it": d["names"].get("it"), "en": d["names"].get("en"),
           "n": d["total"], "updated": d.get("updated"), "med": med, "elev": elev,
           "lat": {"bins": st["lat"]["bins"], "med": st["lat"]["med"]} if st.get("lat") else None,
           "rec": rec, "ref": ref}
    return {k: v for k, v in row.items() if v is not None}


def records_index(recs, reg_names):
    """species/records.json per species/records.html (pagina scritta a mano):
    {"min_sample": alberi minimi per una mediana (MIN_SAMPLE), "regions": {slug: [nome, nome inglese]} delle regioni
    degli alberi elencati, "cov": fasce di latitudine coperte dalle regioni, "list": una riga per scheda (records_row),
    in ordine di nome}. Ogni specie su una riga del file, perché le differenze si leggano.
    "cov": [[sud, nord], …] dai bbox (approssimati) delle regioni scaricate (data/index.json), unite quando si toccano
    o quasi (mezzo grado); fuori di lì il grafico «Latitudine» ha solo i monumentali."""
    recs.sort(key=lambda r: r["name"].lower())
    used = sorted({t["r"] for r in recs for x in r["rec"].values() for t in (x["top"], x.get("ok")) if t and t.get("r")})
    regions = {s: reg_names[s] for s in used if s in reg_names}
    have = ft.load_json(ROOT / "data" / "index.json")["regions"]
    cov = []
    for s, _, n, _ in sorted(r["bbox"] for r in ft.load_json(HERE / "regions.json") if r["slug"] in have):   # sud, ovest, nord, est
        if cov and s <= cov[-1][1] + 0.5:
            cov[-1][1] = max(cov[-1][1], n)
        else:
            cov.append([s, n])
    dump = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))   # noqa: E731
    text = (f'{{"min_sample":{MIN_SAMPLE},"regions":' + dump(regions) + ',"cov":' + dump(cov) + ',\n"list":[\n'
            + ",\n".join(dump(r) for r in recs) + "\n]}\n")
    (OUT_DIR / "records.json").write_text(text, encoding="utf-8")
    print(f"species/records.json: {len(recs)} specie, {len(text) // 1024} kB")


def year_events(n, oldest, rinfo):
    """Frase sull'anno per gli alberi di «Più vecchio» (come il tab «Alberi da record»): la voce di
    scripts/year_events.json per la data dell'albero (ft.year_event, con il codice ISO della sua regione; i monumentali
    fuori dalle regioni hanno solo le voci per tutti) va nella pagina come "ev". Le date senza una voce, né per l'anno
    né per il decennio, si scrivono nel log, da aggiungere a mano; dopo averle aggiunte si rifà la pagina."""
    events = ft.load_json(ft.YEAR_EVENTS)
    missing = []
    for t in oldest:
        key = ft.start_date_event_key(ft.tree_date(t["tags"]))   # start_date o, se manca, planted_date
        if not key:
            continue
        ev = ft.year_event(key, events, (rinfo.get(t["r"]) or {}).get("iso", ""))
        if ev:
            t["ev"] = ev
        else:
            missing.append(key)
    if missing:
        print(f"{n}: anni senza una voce in scripts/year_events.json: {', '.join(dict.fromkeys(missing))}",
              file=sys.stderr)


def build_data(n, s, rinfo, index, sp_trees, group_of, area, updated, view=False):
    """Dati della scheda n dai conteggi s. view: solo i numeri che cambiano con il menu accanto al nome (sub_views)."""
    # primati: come il tab «Alberi da record» (record_values, record_order, ⚠ da record_warned)
    cands = collections.defaultdict(list)
    meas = collections.defaultdict(list)       # valori non segnalati, per mediane e istogrammi
    cr_c_pts, h_c_pts = [], []                 # coppie (circonferenza, chioma o altezza) per i grafici dei rapporti
    for slug, f in s["feats"]:
        pr = f["properties"]
        vals = ft.record_values(pr)
        for k, v in vals.items():
            cands[k].append((ft.record_order(k, v, pr), v, slug, f))
            if not ft.record_warned(k, pr):
                meas[k].append(v)
        if "crown" in vals and "trunk" in vals and not ft.record_warned("crown", pr) and not ft.record_warned("trunk", pr):
            meas["crown_circ"].append(vals["crown"] / vals["trunk"])
            cr_c_pts.append((vals["trunk"], vals["crown"]))
        # «Più a nord» e «Più a sud»: la latitudine, solo nelle schede (non nel tab della mappa). Come la quota, nessun
        # check la segnala; vince la più alta per north, la più bassa per south, a parità l'id del nodo
        lat = f["geometry"]["coordinates"][1]
        cands["north"].append(((-lat, pr["id"]), lat, slug, f))
        cands["south"].append(((lat, pr["id"]), lat, slug, f))
        meas["lat"].append(lat)
    def rec_tree(k, v, slug, f):
        return {"v": round(v, 3), "w": k not in LAT_KEYS and ft.record_warned(k, f["properties"]), "r": slug,
                "id": f["properties"]["id"], "name": f["properties"].get("name") or "",
                "tags": {t: f["properties"][t] for t in ("height", "circumference", "diameter", "diameter_crown",
                                                        "start_date", "planted_date") if t in f["properties"]}}
    # per ogni primato i primi TOP, valori segnalati compresi (⚠), come il tab «Alberi da record». records_ok: per i
    # primati con i primi TOP tutti segnalati, il primo albero non segnalato della classifica (None se non ce n'è
    # nessuno), per l'interruttore «Escludi i valori segnalati» di species/records.html; la scheda non lo mostra
    records, records_ok = {}, {}
    for k, rows in cands.items():
        rows.sort(key=lambda r: r[0])
        records[k] = [rec_tree(k, v, slug, f) for _, v, slug, f in rows[:TOP]]
        if all(t["w"] for t in records[k]):
            ok = next(((v, slug, f) for _, v, slug, f in rows[TOP:] if not ft.record_warned(k, f["properties"])), None)
            records_ok[k] = rec_tree(k, *ok) if ok else None
    year_events(n, records.get("oldest", []), rinfo)
    h_c = []                                   # rapporto altezza / circonferenza, come la colonna della wiki
    for slug, f in s["feats"]:
        pr = f["properties"]
        vals = ft.record_values(pr)
        if "height" in vals and "trunk" in vals and not ft.record_warned("slender", pr):
            h_c.append(vals["height"] / vals["trunk"])
            h_c_pts.append((vals["trunk"], vals["height"]))
    # max: il valore più grande non segnalato, per il righello sotto il grafico (mediana, max, record della wiki)
    top = lambda k: round(max(meas[k]), 2) if meas[k] else None   # noqa: E731
    stats = {
        "height": {"med": median(meas["height"]), "n": len(meas["height"]), "hist": histogram(meas["height"], 1),
                   "max": top("height")},
        "trunk": {"med": median(meas["trunk"]), "n": len(meas["trunk"]), "hist": histogram(meas["trunk"], 0.25),
                  "max": top("trunk")},
        "crown": {"med": median(meas["crown"]), "n": len(meas["crown"]), "hist": histogram(meas["crown"], 1)},
        "h_c": {"med": median(h_c), "n": len(h_c), "sc": scatter(h_c_pts)},
        "cr_c": {"med": median(meas["crown_circ"]), "n": len(meas["crown_circ"]), "sc": scatter(cr_c_pts)},
        "oldest_n": len(meas["oldest"]),
        # quota: gli alberi delle regioni che ce l'hanno (ceppi esclusi); "of" = alberi delle regioni nel conto, per
        # dire se ne manca una parte (regioni non ancora aggiornate con le quote)
        "elev": elevation_stats([f["properties"]["elev"] for slug, f in s["feats"]
                                 if slug and f["properties"].get("elev") is not None]),
        "elev_of": sum(1 for slug, _ in s["feats"] if slug),
        # latitudine (gli stessi alberi dei primati: regioni e monumentali fuori dalle regioni, ceppi esclusi), per il
        # grafico «Latitudine» di species/records.html: alberi per grado ([grado, alberi], il grado è quello sotto:
        # 45,7 -> 45, -0,3 -> -1) e mediana
        "lat": {"bins": sorted([k, c] for k, c in collections.Counter(math.floor(v) for v in meas["lat"]).items()),
                "med": median(meas["lat"]), "n": len(meas["lat"])} if meas["lat"] else None,
    }
    # distribuzione: per regione e per nazione (contorno "g:<gruppo>" o la regione stessa se è una nazione)
    regs, nations = {}, collections.defaultdict(lambda: {"n": 0, "sp": 0, "all": 0, "regions": 0})
    for slug, info in index.items():
        if slug not in rinfo:
            continue
        c = s["per_region"].get(slug, 0)
        regs[slug] = {"n": c, "sp": sp_trees.get(slug, 0), "all": info.get("count", 0), "km2": area.get(slug),
                      "name": rinfo[slug]["name"], "name_en": rinfo[slug].get("name_en") or rinfo[slug]["name"]}
        g = group_of.get(slug)
        nk = f"g:{g}" if g else slug
        nat = nations[nk]
        nat.update(name=g or rinfo[slug]["name"], name_en=GROUP_EN.get(g, g) if g else regs[slug]["name_en"],
                   km2=area.get(nk))
        nat["n"] += c
        nat["sp"] += regs[slug]["sp"]
        nat["all"] += regs[slug]["all"]
        nat["regions"] += 1 if c else 0
    nums = {"total": sum(s["per_region"].values()), "issues": s["issues"], "n_regions": sum(1 for v in s["per_region"].values() if v),
            "mon_n": len(s["mon"]), "records": records, "stats": stats, "regions": regs, "nations": dict(nations),
            "grid": [[x, y, c] for (x, y), c in sorted(s["grid"].items())]}
    if view:
        return nums
    fruit = most_common(s["fruit"])
    sample = s["sample"]
    # QID dai consigli degli alberi; se le regioni non ne hanno ancora (specie aggiunta da poco alla lista wiki),
    # quello di species_list.json; per una specie che non è nella lista, quello di species:wikidata degli alberi (sp_q)
    qid = most_common(s["qid"]) or ft.list_qid(n) or most_common(s["sp_q"])
    return {
        "wp": wikipedia_info(qid),
        "spColor": species_colors().get(n),
        "spots": species_spots().get(n),
        "seasons": species_seasons().get(n),
        "bark": BARK.get(n),
        "sex": sex_info(n, s["sex"]),
        "synonyms": synonyms_of(n, s["syn"]),
        "infra": infra_of(s["infra"]),
        "name": n, "slug": slug_of(n), "genus": n.split()[0],
        "names": {k: most_common(s[k]) for k in ("it", "en") if s[k]},
        "qid": qid,
        "lt": most_common(s["lt"]), "lc": most_common(s["lc"]),
        "fruit": {"color": fruit[0], "months": [int(m) for m in fruit[1].split(",") if m]} if fruit else None,
        "masaf": s["masaf"],      # i punti dei monumentali sono in <slug>.mon.json
        "records_ok": records_ok, **nums,
        "wiki": wiki_of(n, [m for m, x in MERGED.items() if x[0] == n]),
        "sample": {"r": sample[1], "id": sample[2]} if sample else None,
        "updated": updated,
    }


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--keep-isolated"]
    if not args:
        sys.exit(__doc__)
    main(args, keep_isolated=len(args) < len(sys.argv) - 1)
