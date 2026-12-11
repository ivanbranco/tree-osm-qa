#!/usr/bin/env python3
"""Osservazioni di iNaturalist da collegare, contate per regione (mappa index.html?inat=<specie>).

Per ogni specie di INAT_TAXA (in index.html, l'unico elenco) e per ogni regione con dati scarica dall'API di iNaturalist
le osservazioni nel riquadro della regione senza il campo «OpenStreetMap (OSM)» né «DendrOSM unmatchable», con la posizione pubblica e
un'accuratezza nota fino a 20 m (gli stessi filtri della mappa), e conta quante cadono dentro il suo confine
(data/regions_boundaries.geojson); i totali nel mondo sono tre richieste a parte. Scrive un file per specie,
data/inat/<scheda>.json (la mappa e la scheda leggono solo quello della loro specie):

    {"taxon": 64350, "all": <nel mondo, con accuratezza ≤ 20 m>, "linked": <di queste, con il campo>,
     "total": <da collegare nel mondo>, "updated": "AAAA-MM-GG",
     "regions": {"<slug>": n}, "dates": {"<slug>": "AAAA-MM-GG"}, "best": {"<slug>": 0-3}, "trees": {"<slug>": sha1},
     "points": {"<slug>": [[lon, lat, acc(, gruppo)], …]}}

"all" e "linked" sono i numeri della sezione «Su iNaturalist» delle schede (così le schede non chiedono niente
all'API). "points": la posizione di ogni osservazione da collegare della regione, con l'accuratezza in metri (nei file
più vecchi manca: la mappa usa 20 m); la mappa le raggruppa in cerchi con il numero sotto lo zoom delle osservazioni dal
vivo, e da quello zoom non chiede niente dove non ce ne sono. Il quarto numero, solo nei punti che ne hanno uno, è il
gruppo di osservazioni (groups: 1, 2… nella regione; gli autori servono solo a calcolarlo e non si salvano): la mappa
dà un alone ai cerchi che contengono un gruppo. "dates":
il giorno in cui è stata contata ogni regione (anche quelle con 0); "updated" è il più vecchio, quello che mostra la mappa.
"best": per ogni regione con punti, la classe di accuratezza migliore tra le osservazioni con un albero della specie
nel raggio (0 nessuna, 1 arancio, 2 giallo, 3 viola, come nella mappa a regione aperta), calcolata con gli alberi di
data/regions/<slug>.geojson.gz: la mappa ne colora le regioni. "trees": l'inizio dello sha1 (data/index.json) dei dati
della regione usati; se la regione viene aggiornata, --classes ricalcola le classi senza chiedere niente a iNaturalist.

Si lancia a mano, quando serve (Action «Update iNaturalist counts», o in locale). Si possono scegliere le specie e le
regioni (slug o gruppi di scripts/regions.json, es. "italia"; default tutte): le altre restano come erano nel file.

    python.exe -I scripts\\fetch_inat_todo.py
    python.exe -I scripts\\fetch_inat_todo.py --species magnolia-grandiflora piemonte
    python.exe -I scripts\\fetch_inat_todo.py --species ginkgo-biloba,magnolia-grandiflora --regions italia austria
    python.exe -I scripts\\fetch_inat_todo.py --classes      (le classi, senza rete, poi le stelle; --no-stars: senza)
    python.exe -I scripts\\fetch_inat_todo.py --stars        (solo le stelle)
    python.exe -I scripts\\fetch_inat_todo.py --all          (solo i file di ?inat=all, senza rete)
    python.exe -I scripts\\fetch_inat_todo.py --no-stars magnolia-grandiflora danimarca   (senza le stelle alla fine)

Alla fine di ogni lancio riscrive anche i file di index.html?inat=all, data/inat/all/ (write_all(): le specie sommate
senza punti, e i punti di ogni regione a parte), e data/inat/stars.json, le stelle blu della mappa (stars()). Le stelle
non dipendono dalle specie e dalle regioni scelte: si rifanno per tutte, leggendo tutte le regioni (un paio di minuti).
Per una serie di lanci, uno per specie, conviene --no-stars a ogni lancio e un --stars alla fine.

Ogni richiesta aspetta PAUSE s dopo la precedente: per una specie comune su tutte le regioni sono centinaia di richieste,
quindi conviene lanciarlo per poche specie alla volta.
"""
import datetime
import gzip
import heapq
import json
import math
import re
import sys
import time
from pathlib import Path

import requests

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
OUT = DATA / "inat"          # un file per specie: <scheda>.json
OLD = DATA / "inat_todo.json"   # formato vecchio (tutte le specie in un file): si legge solo per non perdere i conteggi
BOUNDARIES =DATA / "regions_boundaries.geojson"
INDEX = DATA / "index.json"
HEADERS = {"User-Agent": "tree-osm-qa/1.0 (https://github.com/ivanbranco/tree-osm-qa)"}
API = "https://api.inaturalist.org/v2/observations"


def inat_taxa():
    """INAT_TAXA di index.html (JSON tra «const INAT_TAXA = {» e la riga «};»): {scheda: {name, genus, taxon}}."""
    m = re.search(r"^const INAT_TAXA = (\{.*?^\});", (HERE.parent / "index.html").read_text(encoding="utf-8"), re.S | re.M)
    return json.loads(m.group(1))


INAT_TAXA = inat_taxa()
INAT_SPECIES = {k: v["taxon"] for k, v in INAT_TAXA.items()}   # scheda della specie -> numero del taxon su iNaturalist
FIELD = "OpenStreetMap (OSM)"
ACC = 20            # m: accuratezza massima, come INAT_ACC in index.html
PER_PAGE = 200      # il massimo dell'API
PAUSE = 1.0         # s tra due richieste: iNaturalist chiede di restare intorno a una richiesta al secondo


def in_ring(x, y, ring):
    inside, j = False, len(ring) - 1
    for i in range(len(ring)):
        (xi, yi), (xj, yj) = ring[i], ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def in_geometry(x, y, g):
    polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
    return any(in_ring(x, y, p[0]) and not any(in_ring(x, y, h) for h in p[1:]) for p in polys)


def regions():
    """[(slug, (ovest, sud, est, nord), geometria)] delle regioni con dati."""
    idx = json.loads(INDEX.read_text(encoding="utf-8"))["regions"]
    out = []
    for f in json.loads(BOUNDARIES.read_text(encoding="utf-8"))["features"]:
        slug = f["properties"].get("key") or f["properties"].get("slug")
        if slug not in idx:
            continue
        g = f["geometry"]
        rings = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        pts = [c for poly in rings for c in poly[0]]
        xs, ys = [c[0] for c in pts], [c[1] for c in pts]
        w, e = min(xs), max(xs)
        # confine spezzato all'antimeridiano (Nominatim lo divide a ±180: Estremo Oriente russo): il riquadro va dalla
        # parte est alla parte ovest passando per i 180°, con ovest > est (observations lo divide in due)
        if e - w > 180:
            w, e = min(x for x in xs if x >= 0), max(x for x in xs if x < 0)
        out.append((slug, (w, min(ys), e, max(ys)), g))
    return out


# Campo «DendrOSM unmatchable» (id SKIP_ID): osservazioni segnate come impossibili da abbinare, escluse come nella mappa
# (INAT_SKIP in index.html). L'API accetta un solo without_field: si scartano qui, leggendo i campi di ogni osservazione.
SKIP_ID, SKIP_NAME = 23313, "DendrOSM unmatchable"
FILTERS = {"without_field": FIELD, "geoprivacy": "open", "taxon_geoprivacy": "open", "acc_below": ACC + 1}


def skipped(o):
    """Osservazione da scartare, come inatSkipped in index.html: segnata con SKIP_ID, o il cui autore permette di
    aggiungere campi solo ai curatori o solo a sé (prefers_observation_fields_by diverso da "anyone")."""
    if any(v.get("field_id") == SKIP_ID for v in o.get("ofvs") or ()):
        return True
    return (((o.get("user") or {}).get("preferences") or {}).get("prefers_observation_fields_by") or "anyone") != "anyone"


RETRY_WAIT = (15, 60, 180)   # s di attesa prima di ogni nuovo tentativo, se iNaturalist non risponde o chiude la connessione


def get(params, base=True):
    """Una richiesta all'API; base: con i filtri della mappa (FILTERS)."""
    for wait in (*RETRY_WAIT, None):
        try:
            r = requests.get(API, headers=HEADERS, timeout=120,
                             params={"fields": "(id:!t,location:!t,positional_accuracy:!t,ofvs:(field_id:!t),"
                                               "user:(id:!t,preferences:(prefers_observation_fields_by:!t)))", **(FILTERS if base else {}), **params})
            time.sleep(PAUSE)
            r.raise_for_status()
            return r.json()
        except requests.RequestException as e:
            if wait is None:
                raise
            print(f"\n  iNaturalist non risponde ({str(e)[:80]}): nuovo tentativo tra {wait} s", flush=True)
            time.sleep(wait)


def observations(taxon, box):
    """Punti [(lon, lat, accuratezza in m, autore)] delle osservazioni da collegare della specie nel riquadro (ovest,
    sud, est, nord), a pagine di PER_PAGE per id crescente. Una ricerca per regione: scaricare tutte quelle del mondo
    richiedeva più di 10 s a pagina. L'accuratezza serve alla mappa per colorare i cerchi (albero della specie nel
    raggio o no), l'autore (il suo numero, non salvato) per i gruppi di osservazioni (groups).
    Con ovest > est il riquadro passa i 180°: due ricerche, fino a 180 e da -180."""
    w, s, e, n = box
    if w > e:
        return observations(taxon, (w, s, 180, n)) + observations(taxon, (-180, s, e, n))
    pts, above = [], 0
    while True:
        res = get({"taxon_id": taxon, "swlng": w, "swlat": s, "nelng": e, "nelat": n,
                   "order_by": "id", "order": "asc", "id_above": above, "per_page": PER_PAGE}).get("results") or []
        for o in res:
            if o.get("location") and not skipped(o):
                lat, lon = map(float, o["location"].split(","))
                acc = o.get("positional_accuracy")
                pts.append((lon, lat, ACC if acc is None else acc, (o.get("user") or {}).get("id")))
        if len(res) < PER_PAGE:
            return pts
        above = res[-1]["id"]


# Classi di accuratezza, come INAT_CLS e accCls in index.html: 0 senza alberi della specie nel raggio, 1 oltre 10 m
# (arancio), 2 fino a 10 m (giallo), 3 fino a 5 m (viola). Raggio: l'accuratezza, almeno MIN_R m (INAT_MIN_R).
MIN_R = 15


def acc_cls(acc):
    return 3 if acc <= 5 else 2 if acc <= 10 else 1


def is_sp_of(t, p):
    """Albero della specie t di INAT_TAXA (o del solo genere, senza species): come isSpOf in index.html."""
    if p.get("stump"):
        return False
    return (p.get("sp_key") or p.get("species")) == t["name"] or (
        not p.get("species") and (p.get("genus") in genera(t) or p.get("taxon") == t["name"]))


def genera(t):   # genus di INAT_TAXA: un nome o un elenco di nomi
    return t["genus"] if isinstance(t["genus"], list) else [t["genus"]]


def dist_m(a, b):   # metri, approssimazione equirettangolare (distM in index.html)
    k = math.pi / 180
    x = (b[0] - a[0]) * k * math.cos((a[1] + b[1]) / 2 * k)
    return math.hypot(x, (b[1] - a[1]) * k) * 6371000


def best_class(pts, trees):
    """Classe migliore tra i punti [lon, lat, acc] di una regione, con gli alberi della specie [(lon, lat)]: la stessa
    che la mappa dà ai punti a regione aperta (refreshPts). Alberi in caselle di 0,001° come nella mappa."""
    K, grid = 1000, {}
    for c in trees:
        grid.setdefault((math.floor(c[0] * K), math.floor(c[1] * K)), []).append(c)
    best = 0
    for x, y, *a in pts:
        acc = a[0] if a else ACC
        cls = acc_cls(acc)
        if cls <= best:
            continue
        r, gx, gy = max(acc, MIN_R), math.floor(x * K), math.floor(y * K)
        if any(dist_m((x, y), t) <= r for i in (-1, 0, 1) for j in (-1, 0, 1) for t in grid.get((gx + i, gy + j), ())):
            best = cls
            if best == 3:
                break
    return best


# Gruppi di osservazioni, come GR_R, GR_N, GR_U e grCompute in index.html: almeno GR_N osservazioni di almeno GR_U
# autori diversi, tutte entro GR_R m dal centro (la media delle posizioni). Ricerca avida: il punto con più vicini
# entro GR_R, il centro spostato sulla media (fino a tre volte), i punti tolti; un punto sta in un solo gruppo.
GR_R, GR_N, GR_U = 10, 3, 2


def groups(pts):
    """Numero del gruppo di ogni punto (lon, lat, acc, autore) di una regione, 0 fuori dai gruppi. I vicini si cercano
    in caselle di GR_R m; il punto con più vicini si sceglie da una coda, ricontando quando lo si prende (i conteggi
    possono solo scendere, man mano che i punti finiscono nei gruppi)."""
    n = len(pts)
    out = [0] * n
    if n < GR_N:
        return out
    cell = lambda x, y: (math.floor(x * 111320 * math.cos(math.radians(y)) / GR_R), math.floor(y * 110540 / GR_R))
    grid = {}
    for i, p in enumerate(pts):
        grid.setdefault(cell(p[0], p[1]), []).append(i)
    used = set()

    def within(c):
        gx, gy = cell(c[0], c[1])
        return [j for a in (-1, 0, 1) for b in (-1, 0, 1) for j in grid.get((gx + a, gy + b), ())
                if j not in used and dist_m(c, pts[j]) <= GR_R]

    def mean(g):
        return (sum(pts[j][0] for j in g) / len(g), sum(pts[j][1] for j in g) / len(g))

    heap = [(-len(within(p)), i) for i, p in enumerate(pts)]
    heapq.heapify(heap)
    gid = 0
    while heap:
        neg, i = heapq.heappop(heap)
        if i in used:
            continue
        g = within(pts[i])
        if len(g) < GR_N:
            continue
        if len(g) < -neg:          # ha perso vicini: torna in coda con il conteggio giusto
            heapq.heappush(heap, (-len(g), i))
            continue
        for _ in range(3):
            g2 = within(mean(g))
            if len(g2) < GR_N:
                break
            g = g2
        if len({pts[j][3] for j in g}) < GR_U:
            continue
        gid += 1
        for j in g:
            used.add(j)
            out[j] = gid
    return out


def sha(idx, slug):
    return idx[slug]["sha1"][:10]


def stale(d, idx, force=()):
    """Regioni con punti di un file da (ri)classificare: senza classe, con dati della regione cambiati, o in force."""
    return {s for s in d.get("points", {}) if s in idx and (s in force or (d.get("trees") or {}).get(s) != sha(idx, s))}


def classes(files, force=None):
    """Aggiunge a ogni file {scheda: dati} "best" (classe migliore per regione, solo quelle con punti: la mappa colora
    così le regioni) e "trees" (inizio dello sha1 dei dati della regione usati, da data/index.json: a regione
    aggiornata la classe va ricalcolata). Ricalcola solo le regioni di stale() (force: {scheda: regioni appena
    contate}); ogni regione si legge una volta sola per tutte le specie. Restituisce le schede cambiate."""
    idx = json.loads(INDEX.read_text(encoding="utf-8"))["regions"]
    todo = {page: stale(d, idx, (force or {}).get(page, ())) for page, d in files.items()}
    changed = set()
    for page, d in files.items():   # le regioni senza punti non hanno classe
        for k in ("best", "trees"):
            old = d.get(k) or {}
            d[k] = {s: v for s, v in old.items() if s in d.get("points", {})}
            if d[k] != old:
                changed.add(page)
    want = sorted(set().union(*todo.values()))
    for n, slug in enumerate(want, 1):
        print(f"\r  classi: {n}/{len(want)} regioni ({slug})" + " " * 20, end="", flush=True)
        with gzip.open(DATA / "regions" / f"{slug}.geojson.gz", "rt", encoding="utf-8") as fh:
            feats = [f for f in json.load(fh)["features"] if f["geometry"]["type"] == "Point"]
        for page, d in files.items():
            if slug in todo[page]:
                t = INAT_TAXA[page]
                d["best"][slug] = best_class(d["points"][slug], [f["geometry"]["coordinates"] for f in feats
                                                                 if is_sp_of(t, f["properties"])])
                d["trees"][slug] = sha(idx, slug)
                changed.add(page)
    for d in files.values():
        d["best"], d["trees"] = dict(sorted(d["best"].items())), dict(sorted(d["trees"].items()))
    if want:
        print()
    return changed


def pick_regions(regs, names):
    """Regioni scelte: slug, gruppi di scripts/regions.json (es. "italia"), "all" (anche nessun nome)."""
    groups = {}
    for r in json.loads((HERE / "regions.json").read_text(encoding="utf-8")):
        if r.get("group"):
            groups.setdefault(r["group"].lower().replace(" ", "-"), set()).add(r["slug"])
    have = {slug for slug, _, _ in regs}
    want = set()
    for x in names or ["all"]:
        if x == "all":
            want |= have
        elif x in groups or x in have:
            want |= (groups.get(x) or {x}) & have
        else:
            sys.exit(f"Regione sconosciuta o senza dati: {x}. Disponibili: all, {', '.join([*groups, *sorted(have)])}")
    return [r for r in regs if r[0] in want]


def args(argv):
    """Specie (schede di INAT_SPECIES, default tutte) e regioni (default all), separate da virgole o spazi, in
    qualsiasi ordine: una parola che è una scheda è una specie, le altre sono regioni. --species e --regions si
    possono scrivere per chiarezza, ma non cambiano niente."""
    words = [x.lower() for a in argv for x in re.split(r"[\s,]+", a) if x and x not in ("--species", "--regions")]
    species = [w for w in words if w in INAT_SPECIES]
    names = [w for w in words if w not in INAT_SPECIES]
    return species or list(INAT_SPECIES), names


def previous(page):
    """Conteggi già fatti della specie: data/inat/<scheda>.json, o quelli del file vecchio data/inat_todo.json."""
    f = OUT / f"{page}.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    if OLD.exists():
        old = json.loads(OLD.read_text(encoding="utf-8"))
        prev = dict(old.get("species", {}).get(page) or {})
        if prev and not prev.get("dates"):
            prev["dates"] = {s: prev.get("updated") or old.get("updated", "") for s in {*prev.get("regions", {}), *prev.get("points", {})}}
        return prev
    return {}


def save(f, text):
    """Scrive in un file accanto e poi lo rinomina: se il programma si chiude a metà, il file resta quello di prima
    (mai troncato), così si può chiudere la finestra in qualsiasi momento."""
    tmp = f.with_name(f.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(f)


def write(page, s):
    # una riga per regione: con un punto per riga il file sarebbe lunghissimo
    head = {k: v for k, v in s.items() if k != "points"}
    pts = list(s.get("points", {}).items())
    lines = [json.dumps(head, ensure_ascii=False)[:-1] + ', "points": {']
    lines += [f' "{slug}": {json.dumps(p, separators=(",", ":"))}' + ("," if j < len(pts) - 1 else "")
              for j, (slug, p) in enumerate(pts)]
    lines.append("}}")
    OUT.mkdir(exist_ok=True)
    f = OUT / f"{page}.json"
    save(f, "\n".join(lines) + "\n")
    json.loads(f.read_text(encoding="utf-8"))   # il file scritto a mano dev'essere JSON valido
    print(f"scritto {f.relative_to(HERE.parent)}")


STARS = OUT / "stars.json"
STAR_CHUNK = 150    # osservazioni per richiesta (id=…)


def stars():
    """Stelle blu della mappa: le osservazioni in ref:inaturalist.org degli alberi delle regioni che passano i filtri
    della mappa (senza il campo, posizione pubblica, accuratezza fino a ACC m, non scartate) e sono di una specie di
    INAT_TAXA. Manca solo il campo sull'osservazione. Indipendenti dai conteggi: poche richieste (gli id, a gruppi di
    STAR_CHUNK) per tutte le specie insieme; la lettura delle regioni richiede un paio di minuti. Scrive data/inat/stars.json:
    {"updated": "AAAA-MM-GG", "stars": {"<slug>": [[lon, lat, id, "<scheda>"], …]}}; se iNaturalist non risponde non cambia."""
    idx = json.loads(INDEX.read_text(encoding="utf-8"))["regions"]
    refs = {}   # id dell'osservazione -> regione dell'albero
    for n, slug in enumerate(sorted(idx), 1):
        print(f"\r  stelle: {n}/{len(idx)} regioni ({slug})" + " " * 20, end="", flush=True)
        f = DATA / "regions" / f"{slug}.geojson.gz"
        if not f.exists():
            continue
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            for ft in json.load(fh)["features"]:
                for v in str(ft["properties"].get("ref:inaturalist.org") or "").split(";"):
                    if v.strip().isascii() and v.strip().isdigit():
                        refs[v.strip()] = slug
    print()
    by_taxon = {t["taxon"]: page for page, t in INAT_TAXA.items()}
    out, ids = {}, sorted(refs, key=int)
    try:
        for k in range(0, len(ids), STAR_CHUNK):
            part = ids[k:k + STAR_CHUNK]
            for o in get({"id": ",".join(part), "per_page": len(part),
                          "fields": "(id:!t,location:!t,positional_accuracy:!t,taxon:(id:!t,ancestor_ids:!t),ofvs:(field_id:!t),"
                                    "user:(preferences:(prefers_observation_fields_by:!t)))"}).get("results") or []:
                tx = o.get("taxon") or {}
                # la specie dell'elenco: il taxon stesso o un antenato (sottospecie, varietà…), come spOfObs in index.html
                page = by_taxon.get(tx.get("id")) or next((by_taxon[a] for a in reversed(tx.get("ancestor_ids") or []) if a in by_taxon), None)
                if not page or not o.get("location") or skipped(o):
                    continue
                lat, lon = map(float, o["location"].split(","))
                out.setdefault(refs[str(o["id"])], []).append([round(lon, 5), round(lat, 5), o["id"], page])
    except requests.RequestException as e:
        print(f"iNaturalist non risponde ({e}): {STARS.relative_to(HERE.parent)} non cambia")
        return
    save(STARS, json.dumps({"updated": datetime.date.today().isoformat(),
                            "stars": {s: sorted(v) for s, v in sorted(out.items())}}, ensure_ascii=False) + "\n")
    print(f"scritto {STARS.relative_to(HERE.parent)}: {sum(map(len, out.values()))} stelle in {len(out)} regioni")


ALL = OUT / "all"   # ?inat=all: all/summary.json e i punti di una regione per volta, all/<slug>.json


def write_all():
    """File di index.html?inat=all, ricavati da quelli delle specie (le specie di INAT_SPECIES con un file):
    - all/summary.json: le specie sommate, senza i punti, come le unisce la mappa: {"updated": il più vecchio,
      "pages": [schede], "regions": {slug: somma}, "best": {slug: la classe migliore, o null se manca per una specie con
      punti lì}, "dates": {slug: il giorno più vecchio, solo le regioni contate per tutte le specie}};
    - all/<slug>.json: i punti della regione, {"<scheda>": [[lon, lat, acc(, gruppo)], …]}, solo le regioni con punti.
    Così la vista d'insieme di tutte le specie non scarica i punti (quasi tutto il peso), che arrivano a regione aperta.
    I file di regioni che non hanno più punti si cancellano."""
    files = {p: json.loads((OUT / f"{p}.json").read_text(encoding="utf-8")) for p in INAT_SPECIES if (OUT / f"{p}.json").exists()}
    if not files:
        return
    regs, best, pts = {}, {}, {}
    for page, d in files.items():
        for s, n in (d.get("regions") or {}).items():
            regs[s] = regs.get(s, 0) + n
        for s, p in (d.get("points") or {}).items():
            b = (d.get("best") or {}).get(s)
            best[s] = None if b is None or best.get(s, 0) is None else max(best.get(s, 0), b)
            pts.setdefault(s, {})[page] = p
    dates = {}
    if len(files) == len(INAT_SPECIES):
        first = next(iter(files.values()))
        for s in first.get("dates") or {}:
            if all((d.get("dates") or {}).get(s) for d in files.values()):
                dates[s] = min(d["dates"][s] for d in files.values())
    ALL.mkdir(exist_ok=True)
    save(ALL / "summary.json", json.dumps({
        "updated": min(d.get("updated") or "" for d in files.values()), "pages": sorted(files),
        "regions": dict(sorted(regs.items(), key=lambda kv: (-kv[1], kv[0]))), "best": dict(sorted(best.items())),
        "dates": dict(sorted(dates.items()))}, ensure_ascii=False, separators=(",", ":")) + "\n")
    for s, by in pts.items():
        save(ALL / f"{s}.json", json.dumps(dict(sorted(by.items())), separators=(",", ":")) + "\n")
    for f in ALL.glob("*.json"):
        if f.stem != "summary" and f.stem not in pts:
            f.unlink()
    print(f"scritto {ALL.relative_to(HERE.parent)}: summary.json e {len(pts)} regioni")


def recolor(files, force=None):
    """Classi delle regioni (classes) e riscrittura dei file cambiati."""
    for page in sorted(classes(files, force)):
        write(page, files[page])


def main(argv):
    if argv == ["--stars"]:     # solo le stelle (data/inat/stars.json)
        stars()
        return
    if argv == ["--all"]:       # solo i file di ?inat=all (data/inat/all/), senza rete
        write_all()
        return
    if sorted(argv) in (["--classes"], ["--classes", "--no-stars"]):   # le classi, senza rete, e le stelle (non con
        recolor({p: json.loads((OUT / f"{p}.json").read_text(encoding="utf-8"))   # --no-stars): dopo l'aggiornamento
                 for p in INAT_SPECIES if (OUT / f"{p}.json").exists()})          # di regioni già contate
        write_all()
        if "--no-stars" not in argv:
            stars()
        return
    # --no-stars: senza le stelle alla fine, per i lanci in serie (una specie per volta): poi una volta --stars
    no_stars = "--no-stars" in argv
    species, names = args([a for a in argv if a != "--no-stars"])
    regs = pick_regions(regions(), names)
    today = datetime.date.today().isoformat()
    done = {}   # specie contate: {scheda: (dati, regioni contate)}
    for page, taxon in INAT_SPECIES.items():
        prev = previous(page)
        if prev.get("taxon") != taxon:
            prev = {}
        if page not in species:
            if prev and not (OUT / f"{page}.json").exists():
                write(page, prev)   # dal file vecchio a quello nuovo, senza richieste
            continue
        print(f"{page} (taxon {taxon}), {len(regs)} regioni")
        # si parte da quello che c'era: le regioni non scelte restano come sono
        counts, points = dict(prev.get("regions", {})), dict(prev.get("points", {}))
        dates = dict(prev.get("dates") or {})
        try:
            total = get({"taxon_id": taxon, "per_page": 0}).get("total_results", 0) \
                - get({"taxon_id": taxon, "per_page": 0, f"field:{SKIP_NAME}": ""}).get("total_results", 0)
            # numeri delle schede: tutte quelle con accuratezza ≤ 20 m, e di queste quelle con il campo (senza without_field)
            some = {k: v for k, v in FILTERS.items() if k != "without_field"}
            n_all = get({"taxon_id": taxon, "per_page": 0, **some}, base=False).get("total_results", 0)
            n_linked = get({"taxon_id": taxon, "per_page": 0, **some, f"field:{FIELD}": ""}, base=False).get("total_results", 0)
            for k, (slug, box, g) in enumerate(regs, 1):
                inside = [p for p in observations(taxon, box) if in_geometry(p[0], p[1], g)]
                counts.pop(slug, None)
                points.pop(slug, None)
                if inside:
                    counts[slug] = len(inside)
                    # 5 decimali: circa un metro, basta per i cerchi della mappa; accuratezza in metri interi (per
                    # eccesso); il numero del gruppo di osservazioni solo per i punti che ne hanno uno (l'autore no)
                    points[slug] = sorted([round(x, 5), round(y, 5), math.ceil(a)] + ([k] if k else [])
                                          for (x, y, a, _), k in zip(inside, groups(inside)))
                dates[slug] = today
                print(f"\r  {k}/{len(regs)} regioni, {sum(counts.get(s, 0) for s, _, _ in regs[:k])} osservazioni",
                      end="", flush=True)
        except requests.RequestException as e:
            recolor({p: d for p, (d, _) in done.items()}, {p: r for p, (_, r) in done.items()})
            write_all()
            sys.exit(f"\niNaturalist non risponde ({e}): data/inat/{page}.json non cambia")
        print()
        # "updated": il conteggio più vecchio tra le regioni contate (quello che mostra la mappa); classi ("best",
        # "trees") delle regioni non contate come erano, le altre alla fine (recolor)
        d = {"taxon": taxon, "all": n_all, "linked": n_linked, "total": total,
             "updated": min(dates.values()) if dates else today,
             "regions": dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))),
             "dates": dict(sorted(dates.items())),
             "best": prev.get("best") or {}, "trees": prev.get("trees") or {},
             "points": dict(sorted(points.items()))}
        write(page, d)
        done[page] = (d, {slug for slug, _, _ in regs})
        print(f"  {sum(counts.values())} nelle regioni ({len(counts)} regioni), {total} nel mondo")
    # classi alla fine, per tutte le specie contate insieme: ogni regione si legge una volta sola
    recolor({p: d for p, (d, _) in done.items()}, {p: r for p, (_, r) in done.items()})
    write_all()   # i file di ?inat=all, dai file delle specie
    if no_stars:
        print("stelle non rifatte (--no-stars): alla fine della serie lanciare --stars")
    else:
        stars()   # le stelle di tutte le specie, rifatte a ogni lancio (poche richieste, ma si leggono tutte le regioni)


if __name__ == "__main__":
    main(sys.argv[1:])
