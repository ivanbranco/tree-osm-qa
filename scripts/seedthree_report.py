"""Riepiloghi delle Action sui disegni dettagliati (SeedThree, docs/seedthree.md). Non cambia nulla nel repository.

python scripts/seedthree_report.py variants
    «Update tree data», dopo l'aggiornamento: quanti alberi delle specie con i disegni restano schematici solo perché
    la variante della loro classe non è ancora stata preparata (si prepara in locale con npm run bake, in seedthree/).
    Non contano gli alberi esclusi dalle regole (misure fuori dai limiti, varianti che il modello non sa fare), che
    resterebbero schematici comunque. Niente riga se sono zero.
python scripts/seedthree_report.py species
    «Update reference lists», una volta al mese: le specie dei modelli di SeedThree nella sua versione più recente su
    GitHub che hanno alberi nei dati ma non hanno ancora i disegni (non sono in seedthree/species.json), con il numero
    di alberi; e, solo come informazione, se SeedThree ha una versione più recente di quella usata. Scarica solo
    l'elenco dei preset e i loro file (pochi KB), niente texture né altri file pesanti.

Gli alberi sono quelli che legge seedthree/bake.mjs: le regioni (data/regions) e la mappa dei monumentali
(data/world/monumental.geojson.gz), ognuno una volta sola. Vanno scaricati prima dalla release «data»
(scripts/data_release.py download; nelle Action lo fa un passo prima di questo): se mancano lo script si ferma. Classi e
limiti sono quelli della pagina (stSideOf in js/drawing.js) e di bake.mjs: passi, limiti e tronco del modello si leggono
da seedthree/img/manifest.json, che scrive bake.mjs e legge la pagina. Il riepilogo va nel log e, nell'Action, in
GITHUB_STEP_SUMMARY.
"""
import gzip
import json
import math
import os
import re
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from fetch_trees import parse_length   # noqa: E402  (la stessa lettura delle misure di lenM della pagina)

SPECIES_CFG = ROOT / "seedthree" / "species.json"
MANIFEST = ROOT / "seedthree" / "img" / "manifest.json"
REPO = "SkyeShark/SeedThree"
API = f"https://api.github.com/repos/{REPO}"
DOC = "https://github.com/ivanbranco/tree-osm-qa/blob/main/docs/seedthree.md#updating"


def norm(s):
    """Come norm/stNorm di bake.mjs e index.html: spazi ridotti, minuscole."""
    return re.sub(r"\s+", " ", str(s or "").strip()).lower()


def length(v, default=1.0):
    return parse_length(v, default)[0] if v is not None else None


def tree_names(p):
    """Nomi di un albero per i disegni, dal più preciso: la varietà (taxon:variety, variety o scritta in species),
    species=* com'è scritto e sp_key, il nome con cui il sito raggruppa; come stKey di index.html."""
    v, sp = str(p.get("taxon:variety") or p.get("variety") or p.get("sp_var") or "").strip(), p.get("sp_key") or p.get("species")
    m = re.match(r"(.*?)\s*\bvar\.?\s+(\S+)", v, re.I)
    full = f"{m and m[1] or sp} var. {m[2] if m else v.split()[-1]}" if v and sp else None
    return [n for n in (full, p.get("species"), p.get("sp_key")) if n]


def read_trees(names, synonyms=None):
    """{nome normalizzato: [proprietà degli alberi]} per le specie richieste, come readTrees di bake.mjs: niente ceppi,
    la specie è la prima richiesta tra i nomi dell'albero (tree_names), ogni albero una volta sola. synonyms: altri nomi
    di una specie richiesta (synonyms di species.json)."""
    want = {norm(a): norm(n) for n in names for a in (n, *(synonyms or {}).get(n, []))}
    out = {n: [] for n in want.values()}
    files = sorted(f for f in (ROOT / "data" / "regions").glob("*.geojson.gz") if not f.name.endswith(".min.geojson.gz"))
    if not files:   # senza i dati il conto sarebbe zero, e il riepilogo direbbe che non c'è nessuna specie da aggiungere
        sys.exit("Mancano gli alberi (data/regions): prima va lanciato scripts/data_release.py download")
    world = ROOT / "data" / "world" / "monumental.geojson.gz"
    if world.exists():
        files.append(world)
    seen = set()
    for f in files:
        with gzip.open(f, "rt", encoding="utf-8") as fh:
            data = json.load(fh)
        for ft in data.get("features") or []:
            p = ft.get("properties") or {}
            if p.get("stump") or not p.get("species"):
                continue
            k = next((want[n] for n in map(norm, tree_names(p)) if n in want), None)
            if k is None or p.get("id") in seen:
                continue
            seen.add(p.get("id"))
            out[k].append(p)
    return out


def summary(text):
    """Nel log e nel riepilogo dell'Action (Markdown)."""
    print(text)
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as f:
            f.write(text + "\n\n")


# ---- variants: alberi senza la variante della loro classe

def circumference(p):
    """Circonferenza a 1,3 m in metri, come recMeasure della pagina (circumference, altrimenti diameter in mm), poi il
    tronco misurato per la mappa (tr senza tr_est); None se non si legge."""
    c = length(p.get("circumference"))
    if not c and p.get("circumference") is None:
        d = length(p.get("diameter"), 0.001)
        c = d * math.pi if d else None
    if not c and p.get("tr") and not p.get("tr_est"):
        c = 2 * math.pi * float(p["tr"])
    return c if c and c > 0 else None


def variant_key(M, S, p):
    """Chiave della variante (classe di altezza _ classe chioma/altezza) che la pagina cerca per l'albero, oppure None
    se l'albero resta schematico per le regole, qualunque variante ci sia: le stesse di stSideOf in js/drawing.js e di
    plan() in bake.mjs."""
    h = length(p.get("height"))
    lim, steps = M["limits"], M["steps"]
    if not h or not lim["h"][0] <= h <= lim["h"][1]:
        return None
    c = circumference(p)
    if c and not M["stocky"] <= h / c <= M["thin"]:
        return None
    w = length(p.get("diameter_crown"))
    wh = w / h if w and w > 0 else None
    if wh and not lim["wh"][0] <= wh <= lim["wh"][1]:
        return None
    cls = lambda x, s: math.floor(math.log(x) / math.log(s) + 0.5)   # come Math.round (round di Python arrotonda al pari)
    lo, hi = S.get("hk") or (-math.inf, math.inf)   # classi di altezza del modello: fuori, la più vicina
    return f"{min(max(cls(h, steps['h']), lo), hi)}_{cls(wh, steps['wh']) if wh else S['wk0']}"


def report_variants():
    M = json.loads(MANIFEST.read_text(encoding="utf-8"))
    cfg = json.loads(SPECIES_CFG.read_text(encoding="utf-8"))
    latins = [l for l in cfg["species"] if l in M["species"]]
    trees = read_trees(latins, cfg.get("synonyms"))
    parts, total, variants = [], 0, 0
    for latin in latins:
        S = M["species"][latin]
        keys = [k for p in trees[norm(latin)] if (k := variant_key(M, S, p)) and k not in S["v"]]
        if keys:
            n = len(set(keys))
            parts.append(f"*{latin}* {len(keys):,} ({n} variant{'s' if n > 1 else ''})")
            total += len(keys)
            variants += len(set(keys))
    # specie aggiunte a species.json ma mai preparate: tutte le immagini mancano
    unbaked = [l for l in cfg["species"] if l not in M["species"]]
    if not total and not unbaked:
        print("Disegni dettagliati: nessun albero senza la variante della sua classe")
        return
    text = "### Detailed drawings: variants to prepare\n\n"
    if total:
        text += (f"{total:,} trees of the species with detailed drawings stay schematic because the variant of their "
                 f"class has not been prepared yet: {', '.join(parts)}. ")
    if unbaked:
        text += f"No images yet for {', '.join(f'*{l}*' for l in unbaked)} (in `seedthree/species.json`). "
    text += f"Run `npm run bake` again locally, in `seedthree/` ([docs/seedthree.md]({DOC}))."
    summary(text)


# ---- species: specie nuove nella versione più recente di SeedThree

def gh(path):
    """GitHub API (con il token dell'Action, se c'è: il limite senza token è condiviso tra i server di GitHub)."""
    headers = {"User-Agent": "dendrosm-seedthree-check", "Accept": "application/vnd.github+json"}
    if tok := os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {tok}"
    r = requests.get(f"{API}/{path}", headers=headers, timeout=60)
    r.raise_for_status()
    return r.json()


def presets(sha):
    """[(chiave, nome latino)] dei preset di SeedThree (src/species/*.js) a un commit, come presets() di bake.mjs."""
    out = []
    for f in gh(f"contents/src/species?ref={sha}"):
        if f.get("type") != "file" or not f["name"].endswith(".js"):
            continue
        r = requests.get(f["download_url"], headers={"User-Agent": "dendrosm-seedthree-check"}, timeout=60)
        r.raise_for_status()
        key = re.search(r"export const (\w+) = \{", r.text)
        latin = re.search(r"\n\s+latin: '([^']+)'", r.text)
        if key and latin:
            out.append((key.group(1), latin.group(1)))
    return out


def commits_ahead(used, latest):
    """Di quanti commit latest è più avanti di used, oppure None se GitHub non dà il confronto (risponde 422 quando le
    differenze tra le due versioni sono troppo grandi). È solo un'informazione: il riepilogo si scrive lo stesso."""
    try:
        return gh(f"compare/{used}...{latest}").get("ahead_by")
    except requests.RequestException as e:
        print(f"SeedThree: confronto tra le due versioni non disponibile ({e})")
        return None


def report_species():
    cfg = json.loads(SPECIES_CFG.read_text(encoding="utf-8"))
    used = cfg["commit"]
    head = gh("commits/HEAD")
    latest, day = head["sha"], head["commit"]["committer"]["date"][:10]
    P = presets(latest)
    # i nomi di ogni specie, anche quelli di synonyms: SeedThree può usarne un altro (Washingtonia robusta è la varietà)
    names = {l: {norm(n) for n in (l, *cfg.get("synonyms", {}).get(l, []))} for l in cfg["species"]}
    have = set().union(*names.values())
    skip = set(cfg.get("skip", {}))   # preset che il bake non sa adattare (ceppaia, arbusto, rampicante, cactus)
    new = [(k, l) for k, l in P if norm(l) not in have and k not in skip]
    trees = read_trees([l for _, l in new])
    rows = sorted(((l, k, trees[norm(l)]) for k, l in new if trees[norm(l)]), key=lambda x: -len(x[2]))
    text = "### SeedThree species\n\n"
    if rows:
        text += ("SeedThree species with trees on the site and no detailed drawings yet (number of trees, with "
                 f"`height` in brackets; to add one, see [docs/seedthree.md]({DOC})):\n\n")
        text += "\n".join(f"* *{l}* (`{k}`): {len(t):,} trees ({sum(1 for p in t if (length(p.get('height')) or 0) > 0):,})"
                          for l, k, t in rows)
    else:
        text += "No new SeedThree species with trees on the site."
    # specie di species.json che la versione più recente non ha più (o ha con un altro nome)
    gone = [l for l in cfg["species"] if not names[l] & {norm(x) for _, x in P}]
    if gone:
        text += f"\n\nNot in the latest version of SeedThree any more: {', '.join(f'*{l}*' for l in gone)}."
    if latest == used:
        text += f"\n\nThe version of SeedThree in use (`{used[:7]}`, {day}) is the latest."
    else:
        n = commits_ahead(used, latest)
        ahead = f", {n} commits after the one in use (`{used[:7]}`)" if n is not None else f" (in use: `{used[:7]}`)"
        text += (f"\n\nFor information: SeedThree has a newer version, `{latest[:7]}` of {day}{ahead}. The drawings "
                 "stay at the version in `seedthree/species.json` until it is changed by hand.")
    summary(text)


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else ""
    if what == "variants":
        report_variants()
    elif what == "species":
        report_species()
    else:
        sys.exit("uso: seedthree_report.py variants | species")
