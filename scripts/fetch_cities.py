#!/usr/bin/env python3
"""Regola 10-20-30 per le città (scheda «10-20-30» della Dashboard): data/cities.json.

La regola (Santamour, 1990): in una città non più del 10% degli alberi della stessa specie, del 20% dello stesso genere
e del 30% della stessa famiglia. Per ogni città di scripts/cities.json (una riga = una città) conta gli alberi dentro il
confine comunale, senza i ceppi, e tra quelli con la specie le prime TOP specie, generi e famiglie. Le tre quote hanno lo
stesso denominatore, gli alberi con la specie ("known"): così specie <= genere <= famiglia. La pagina mostra una città
solo se "known" è almeno MIN_SHARE % di "trees"; nel file ci sono tutte.

    {"updated": "AAAA-MM-GG", "min": 50, "rule": [10, 20, 30],
     "cities": [{"slug", "name", "name_en", "region", "date": <aggiornamento della regione>, "trees": n, "known": n,
                 "box": [ovest, sud, est, nord] degli alberi (tree_box): il nome della città ci apre la mappa,
                 "sp": [[nome, alberi, {"it": nome comune, "en": …}], …], "ge": [[nome, alberi], …], "fa": [[nome, alberi], …]}],
     "no_family": {genere: alberi}}

Specie: il valore di species=* letto con le regole di species/all.html (build_species_all.py): sinonimi riportati al nome
della lista, cultivar e sottospecie alla loro specie, nomi con un errore al nome che la mappa propone. Famiglie:
scripts/families.json (make_families.py); un albero di un genere che non c'è non conta tra quelli con la specie, e il
genere finisce in "no_family": quasi sempre è scritto male, altrimenti va aggiunto.

Confini: data/cities_boundaries.geojson; quelli che mancano si chiedono a Nominatim. Se la relation della città è quella
della sua regione (Berlino, Vienna…) il confine non serve: contano tutti gli alberi della regione. Le città delle regioni
non ancora scaricate si saltano, ed entrano da sole quando la regione c'è. L'Action «Update dashboard» lo lancia il 1° di
ogni mese; l'aggiornamento si segna in data/news.json per la scheda «Feed» (news.py), non con --out.

    python.exe -I scripts\\fetch_cities.py                  (scrive in data/)
    python.exe -I scripts\\fetch_cities.py --out <cartella> (prova: i due file vanno lì)
"""
import argparse
import concurrent.futures as cf
import datetime
import functools
import gzip
import json
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_species_all as b      # noqa: E402
import fetch_trees as ft           # noqa: E402
import news                        # noqa: E402
import update_boundaries as ub     # noqa: E402
from fetch_osm_world import warn   # noqa: E402

DATA = HERE.parent / "data"
BOUNDS = "cities_boundaries.geojson"
MIN_SHARE = 50          # % di alberi con la specie sotto cui la pagina non mostra la città
RULE = [10, 20, 30]     # % massima di specie, genere e famiglia
TOP = 3
WORKERS = 4             # regioni lette insieme: ognuna occupa fino a circa 1 GB
THRESHOLD = 0.0002      # gradi: semplificazione dei confini chiesta a Nominatim (circa 20 m; per le regioni è più grossa)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")


def rounded(c):
    return [round(c[0], 5), round(c[1], 5)] if isinstance(c[0], (int, float)) else [rounded(x) for x in c]


class Area:
    """Confine con i lati divisi in fasce di latitudine: il controllo di un punto guarda solo quelli della sua fascia."""

    def __init__(self, g, bands=400):
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        rings = [r for p in polys for r in p]
        xs, ys = [c[0] for r in rings for c in r], [c[1] for r in rings for c in r]
        self.w, self.e, self.s, self.n = min(xs), max(xs), min(ys), max(ys)
        self.k = bands / ((self.n - self.s) or 1)
        self.bands = [[] for _ in range(bands + 1)]
        for r in rings:
            for (x1, y1), (x2, y2) in zip(r, r[1:]):
                if y1 > y2:
                    x1, y1, x2, y2 = x2, y2, x1, y1
                if y1 < y2:
                    for i in range(int((y1 - self.s) * self.k), int((y2 - self.s) * self.k) + 1):
                        self.bands[i].append((x1, y1, x2, y2))

    def has(self, x, y):
        if not (self.w <= x <= self.e and self.s <= y <= self.n):
            return False
        inside = False
        for x1, y1, x2, y2 in self.bands[int((y - self.s) * self.k)]:
            if y1 <= y < y2 and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                inside = not inside     # anche i buchi: ogni contorno attraversato inverte
        return inside


def boundaries(cities, out):
    """{relation: geometria} delle città: quelle già salvate, le altre da Nominatim. Riscrive il file se cambia."""
    src = next((d / BOUNDS for d in (out, DATA) if (d / BOUNDS).exists()), None)
    old = {f["properties"]["rel"]: f["geometry"] for f in load(src)["features"]} if src else {}
    have = {c["rel"]: old[c["rel"]] for c in cities if c["rel"] in old}
    todo = [c["rel"] for c in cities if c["rel"] not in have]
    if todo:
        ub.THRESHOLD = THRESHOLD
        try:
            for i in range(0, len(todo), ub.LOOKUP_MAX):    # una richiesta per volta: se una fallisce restano le altre
                for rel, f in ub.lookup(todo[i:i + ub.LOOKUP_MAX]).items():
                    if f["geometry"]["type"] in ("Polygon", "MultiPolygon"):
                        have[rel] = {"type": f["geometry"]["type"], "coordinates": rounded(f["geometry"]["coordinates"])}
        except (Exception, SystemExit) as e:    # le città con il confine già salvato si contano lo stesso
            warn(f"confini delle città non scaricati da Nominatim: {str(e)[:120]}")
    if have != old:
        dump(out / BOUNDS, {"type": "FeatureCollection", "features": [
            {"type": "Feature", "properties": {"rel": c["rel"], "slug": c["slug"]}, "geometry": have[c["rel"]]}
            for c in cities if c["rel"] in have]})
    return have


def tree_box(pts):
    """Riquadro [ovest, sud, est, nord] degli alberi [(lon, lat)] di una città, o None se non ce ne sono. Senza l'1% più
    esterno di ogni lato: pochi alberi su un'isola lontana (Amburgo, Tokyo) allargherebbero la vista a tutto il mare in
    mezzo. Dagli alberi e non dal confine, che può comprendere il mare: per Tokyo ne è la parte più grande."""
    if not pts:
        return None
    k = len(pts) // 100
    (w, e), (s, n) = ((v[k], v[-1 - k]) for v in map(sorted, zip(*pts)))
    return [round(c, 4) for c in (w, s, e, n)]


def count(job):
    """Una regione: {città: (alberi, Counter dei valori di species, tree_box)}. Geometria None = tutta la regione."""
    region, cities = job
    with gzip.open(DATA / "regions" / f"{region}.geojson.gz", "rt", encoding="utf-8") as fh:
        feats = json.load(fh)["features"]
    areas = [(slug, Area(g) if g else None) for slug, g in cities]
    res = {slug: ([], Counter()) for slug, _ in cities}
    for f in feats:
        p = f["properties"]
        if p.get("stump") or f["geometry"]["type"] != "Point":
            continue
        x, y = f["geometry"]["coordinates"][:2]
        for slug, a in areas:
            if a is None or a.has(x, y):
                res[slug][0].append((x, y))
                if p.get("species"):
                    res[slug][1][str(p["species"]).strip()] += 1
                break
    return {slug: (len(pts), values, tree_box(pts)) for slug, (pts, values) in res.items()}


NAMES = {}      # chiave della specie -> nome mostrato


@functools.cache
def species_of(value):
    """Nome della specie di un valore di species=*, o None se non ne indica una (solo il genere, cultivar senza specie…)."""
    _, kind, name, _ = b.classify_species(value, [0, 45])
    if kind == "x":
        inf = b.infra_of(value)
        name = inf[0] if inf and len(ft.name_words(inf[0])) > 1 else b.loose_species(value)
    if kind not in ("s", "x") or not name or len(ft.name_words(name)) < 2:
        return None
    key, listed = b.species_key(name)
    return NAMES.setdefault(key, listed or name)


def tally(values, family):
    """Dai valori di species di una città {valore: alberi} e dalla tabella {genere: famiglia}: gli alberi per specie, per
    genere e per famiglia (tre Counter con la stessa somma), e quelli dei generi senza famiglia, lasciati fuori."""
    sp, ge, fa, missing = Counter(), Counter(), Counter(), Counter()
    for v, n in values.items():
        if not (name := species_of(v)):
            continue
        genus = name.replace("×", " ").split()[0]
        if genus not in family:
            missing[genus] += n
            continue
        sp[name] += n
        ge[genus] += n
        fa[family[genus]] += n
    return sp, ge, fa, missing


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=DATA)
    out = ap.parse_args(argv).out
    cities = load(HERE / "cities.json")["cities"]
    family = {g: f for f, gs in load(HERE / "families.json")["families"].items() for g in gs}
    whole = {r["slug"]: r["rel"] for r in load(HERE / "regions.json")}
    index = load(DATA / "index.json")["regions"]
    geo = boundaries([c for c in cities if whole.get(c["region"]) != c["rel"]], out)

    jobs, skipped = {}, []
    for c in cities:
        if not (DATA / "regions" / f"{c['region']}.geojson.gz").exists():
            skipped.append(f"{c['name']} (regione {c['region']} senza dati)")
        elif whole.get(c["region"]) != c["rel"] and c["rel"] not in geo:
            skipped.append(f"{c['name']} (relation {c['rel']} senza confine)")
        else:
            jobs.setdefault(c["region"], []).append((c["slug"], geo.get(c["rel"])))
    if not jobs:
        sys.exit("nessuna regione delle città in data/regions/: data/cities.json resta com'era")
    big = sorted(jobs.items(), key=lambda j: -(DATA / "regions" / f"{j[0]}.geojson.gz").stat().st_size)
    common = {lang: load(p) for lang in ("it", "en") if (p := DATA / "species-names" / f"{lang}.json").exists()}
    by_slug, no_family, rows = {c["slug"]: c for c in cities}, Counter(), []
    with cf.ProcessPoolExecutor(WORKERS) as ex:
        for res in ex.map(count, big):      # qui si leggono i nomi delle specie, intanto gli altri processi contano
            for slug, (trees, values, box) in res.items():
                c = by_slug[slug]
                sp, ge, fa, missing = tally(values, family)
                no_family += missing
                top = [[name, n, {lang: t[q] for lang, t in common.items() if (q := ft.list_qid(name)) in t}]
                       for name, n in sp.most_common(TOP)]
                rows.append({k: c[k] for k in ("slug", "name", "name_en", "region")}
                            | {"date": index.get(c["region"], {}).get("updated", "")[:10], "trees": trees, "known": sum(sp.values()),
                               "box": box, "sp": top, "ge": [list(x) for x in ge.most_common(TOP)], "fa": [list(x) for x in fa.most_common(TOP)]})
    rows.sort(key=lambda r: (-r["known"] / (r["trees"] or 1), r["slug"]))
    dump(out / "cities.json", {"updated": datetime.date.today().isoformat(), "min": MIN_SHARE, "rule": RULE,
                               "cities": rows, "no_family": dict(sorted(no_family.items(), key=lambda x: (-x[1], x[0])))})
    if out == DATA:
        news.add(news.DATA, dash=1)

    for r in rows:
        k = r["known"] or 1
        line = ", ".join(f"{r[x][0][0]} {100 * r[x][0][1] / k:.0f}%" for x in ("sp", "ge", "fa") if r[x])
        print(f"{r['name']}: {r['trees']} alberi, {100 * r['known'] / (r['trees'] or 1):.0f}% con la specie; {line}")
    enough = sum(round(100 * r["known"] / (r["trees"] or 1)) >= MIN_SHARE for r in rows)    # arrotondata, come nella pagina
    print(f"{len(rows)} città, {enough} con almeno il {MIN_SHARE}%")
    for title, items in (("Saltate", skipped), ("Generi senza famiglia", [f"{g} {n}" for g, n in no_family.most_common(20)])):
        if items:
            print(f"{title}: {', '.join(items)}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
