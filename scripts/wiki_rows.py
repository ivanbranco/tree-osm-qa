"""Righe per la tabella wiki «Tree species records» (Tag:natural=tree/Tree_species_records) dai TSV di QLever, e le
voci da mettere in species_limits.json. Si lancia a mano quando si aggiungono specie alla tabella (e alle schede):

    python.exe -I scripts\\wiki_rows.py --planet 2026-11-23 "Picea pungens.tsv" h=32.20 c=2.79 "Cocos nucifera.tsv" h=29

Dopo ogni TSV i record di monumentaltrees.com (facoltativi): h=<altezza>, c=<circonferenza>; con ~ davanti al numero
(c=~15.45) la nota dice «about». Il nome della specie è quello del file; i nomi dopo « + » («Styphnolobium japonicum +
Sophora japonica.tsv») sono sinonimi raggruppati nel campione, citati in una nota della riga.

Più specie in un solo TSV (query unica con la colonna ?group): ogni valore di ?group è una specie, con la stessa
regola del « + » per i sinonimi; i record si scrivono dopo il nome della specie (quello prima di « + »):

    python.exe -I scripts\\wiki_rows.py --planet 2026-12-08 "specie.tsv" "Ulmus minor" h=32 c=8.1 "Quercus petraea" h=45

Il TSV è quello della query QLever di Ivan: colonne ?tree, ?circumference, ?height, ?crown, ?hasgeometry, con
?diameter e ?group facoltative (?sp e altre colonne sono ignorate). Le misure si leggono come sul sito (parse_length di
fetch_trees.py): unità scritte (3 m, 40cm), virgola decimale, punto ripetuto (2..50 = 2.50); la circonferenza, se
manca, viene da diameter (senza unità in mm, come circ_value). Restano fuori solo i valori che non si leggono
(intervalli, più tronchi, zero, diameter sotto i 10 mm): il riepilogo li conta per specie.

Scrive le righe, nell'ordine per usi di species=* su Taginfo (scaricati a ogni lancio) e con un commento che dice
dopo quale riga della tabella incollarle (le righe della tabella sono le voci di species_limits.json), in
.claude/wiki-righe-<data>.txt (o in -o <file>). Stampa le voci per species_limits.json: i rapporti
(height_circ_ratio, crown_circ_ratio) solo con almeno MIN_RATIO alberi nel campione. Non modifica niente nel repository.
"""
import argparse
import collections
import datetime
import json
import math
import re
import statistics
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import fetch_trees as ft  # noqa: E402

MIN_RATIO = 20          # alberi minimi per scrivere un rapporto in species_limits.json (come MIN_SAMPLE delle schede)
TAGINFO = "https://taginfo.openstreetmap.org/api/4/key/values?key=species&page={}&rp=999&sortname=count&sortorder=desc"
TAGINFO_PAGES = 3       # i primi 2.997 valori di species=*: bastano per le specie della tabella
RED = 'style="background-color: #FFCCCC;" | '


def parse_args():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--planet", required=True, help="data del planet di QLever (ultima colonna della riga)")
    ap.add_argument("-o", "--out", help="file da scrivere (normale: .claude/wiki-righe-<oggi>.txt)")
    ap.add_argument("items", nargs="+", help='"<specie>.tsv" [h=<altezza>] [c=<circonferenza>] ...')
    a = ap.parse_args()
    species, cur = [], None
    for it in a.items:
        if m := re.fullmatch(r"([hc])=(~?)([\d.]+)", it):
            if cur is None:
                ap.error(f"{it}: prima del record ci vuole il file .tsv")
            cur[m.group(1)] = (float(m.group(3)), "about " if m.group(2) else "")
        elif (p := Path(it)).is_file():
            groups = tsv_groups(p)
            if groups:          # TSV con più specie: una voce per ogni valore di ?group
                for g in groups:
                    names = [n.strip() for n in g.split("+")]
                    species.append({"file": p, "group": g, "name": names[0], "syn": names[1:]})
                cur = None
            else:
                names = [n.strip() for n in p.stem.split("+")]
                cur = {"file": p, "name": names[0], "syn": names[1:]}
                species.append(cur)
        else:
            cur = next((s for s in species if "group" in s and s["name"] == it.strip()), None)
            if cur is None:
                ap.error(f"{it}: file non trovato, né specie di un TSV con ?group già nominato")
    return a, species


def tsv_head(fh):
    return [h.strip().lstrip("?") for h in fh.readline().rstrip("\r\n").split("\t")]


def tsv_groups(path):
    """Valori di ?group del TSV, nell'ordine in cui compaiono ([] se la colonna non c'è)."""
    with open(path, encoding="utf-8") as fh:
        head = tsv_head(fh)
        if "group" not in head:
            return []
        i, out = head.index("group"), {}
        for line in fh:
            parts = line.rstrip("\r\n").split("\t")
            if i < len(parts) and (g := parts[i].strip().strip('"')):
                out[g] = None
    return list(out)


class Reader:
    """Misure in metri dai valori del TSV; tiene il conto dei valori che non si leggono."""

    def __init__(self):
        self.excluded = collections.Counter()

    def __call__(self, raw, key):
        if raw is None:
            return None
        s = re.sub(r"\.\.+", ".", raw.strip())
        if key == "diameter":
            x = None if ft.diameter_small({"diameter": s}) else ft.parse_length(s, ft.DIAM_DEFAULT)[0]
        else:
            x = ft.parse_length(s)[0]
        if x is None or x <= 0:
            self.excluded[key] += 1
            return None
        return x


def read_tsv(path, read, group=None):
    """Righe del TSV; con group solo quelle di quel valore di ?group."""
    rows = []
    with open(path, encoding="utf-8") as fh:
        head = tsv_head(fh)
        for line in fh:
            parts = line.rstrip("\r\n").split("\t")
            d = {h: (parts[i].strip().strip('"') or None) if i < len(parts) else None for i, h in enumerate(head)}
            if group is not None and d.get("group") != group:
                continue
            m = re.search(r"/(node|way|relation)/(\d+)", d.get("tree") or "")
            if not m:
                continue
            r = {"id": f"{m.group(1)}/{m.group(2)}", "h": read(d.get("height"), "height"),
                 "cr": read(d.get("crown"), "diameter_crown"), "c": read(d.get("circumference"), "circumference")}
            if r["c"] is None and d.get("circumference") is None and d.get("diameter"):
                dm = read(d["diameter"], "diameter")
                if dm:
                    r["c"], r["from_d"] = dm * math.pi, True
            if r["h"] and r["c"]:
                r["hc"] = r["h"] / r["c"]
            if r["cr"] and r["c"]:
                r["crc"] = r["cr"] / r["c"]
            rows.append(r)
    return rows


def fmt(x):
    return f"{x:.2f}".rstrip("0").rstrip(".")


def link(ids, value):
    """[[osm:node/..|v]] per un albero, v ([[..|1]] and [[..|2]]) per due, v (N trees) per di più."""
    if len(ids) == 1:
        return f"[[osm:{ids[0]}|{value}]]"
    if len(ids) == 2:
        return f"{value} ([[osm:{ids[0]}|1]] and [[osm:{ids[1]}|2]])"
    return f"{value} ({len(ids)} trees)"


def extreme(rows, key, best):
    vs = [r for r in rows if r.get(key) is not None]
    if not vs:
        return None, []
    v = best(r[key] for r in vs)
    return v, [r for r in vs if abs(r[key] - v) < 1e-9]


def median_cell(vals):
    if not vals:
        return ""
    n = len(vals)
    return f"{statistics.median(vals):.2f}<ref>Median, not average. Sample: {n:,} tree{'s' if n != 1 else ''}.</ref>"


def article(name):
    return "an" if name[0] in "AEIOU" else "a"


def record_cell(rows, key, rec, name, what):
    v, t = extreme(rows, key, max)
    if v is None:
        return ""
    ref = ""
    if rec:
        ref = (f"<ref>According to monumentaltrees.com, the {what} for {article(name)} {name} is "
               f"{rec[1]}{rec[0]:.2f} m</ref>")
    return (RED if rec and v > rec[0] else "") + link([r["id"] for r in t], fmt(v)) + ref


def ratio_cell(rows, key, best, a, a_unit, b="c"):
    v, t = extreme(rows, key, best)
    if v is None:
        return ""
    return link([r["id"] for r in t], fmt(v)) + f" ({fmt(t[0][a])} m {a_unit}, {fmt(t[0][b])} m girth)"


def build_row(sp, rows, planet):
    name = sp["name"]
    H = [r["h"] for r in rows if r["h"]]
    C = [r["c"] for r in rows if r["c"]]
    HC = [r["hc"] for r in rows if r.get("hc")]
    CRC = [r["crc"] for r in rows if r.get("crc")]
    head = name
    if sp["syn"]:
        names = [name] + sp["syn"]
        head += f"<ref>Grouped data of the synonyms {', '.join(names[:-1])} and {names[-1]}.</ref>"
    crown_max, t = extreme(rows, "cr", max)
    cells = [head,
             median_cell(H), record_cell(rows, "h", sp.get("h"), name, "tallest height"),
             median_cell(C), record_cell(rows, "c", sp.get("c"), name, "biggest circumference"),
             median_cell(HC), ratio_cell(rows, "hc", min, "h", "tall"), ratio_cell(rows, "hc", max, "h", "tall"),
             "" if crown_max is None else link([r["id"] for r in t], fmt(crown_max)),
             median_cell(CRC), ratio_cell(rows, "crc", min, "cr", "crown"), ratio_cell(rows, "crc", max, "cr", "crown"),
             "", planet]
    limits = {}
    if sp.get("h"):
        limits["height"] = sp["h"][0]
    if sp.get("c"):
        limits["circumference"] = sp["c"][0]
    if len(HC) >= MIN_RATIO:
        limits["height_circ_ratio"] = round(statistics.median(HC), 2)
    if len(CRC) >= MIN_RATIO:
        limits["crown_circ_ratio"] = round(statistics.median(CRC), 2)
    stats = dict(trees=len(rows), height=len(H), circumference=len(C), from_diameter=sum(1 for r in rows if r.get("from_d")),
                 h_circ=len(HC), crown_circ=len(CRC))
    return "|-\n|" + "\n|".join(cells), limits, stats


def taginfo_counts():
    out = {}
    for page in range(1, TAGINFO_PAGES + 1):
        req = urllib.request.Request(TAGINFO.format(page), headers={"User-Agent": "DendrOSM wiki_rows.py"})
        with urllib.request.urlopen(req, timeout=60) as r:
            for d in json.load(r)["data"]:
                out[d["value"]] = d["count"]
    return out


def main():
    a, species = parse_args()
    tag = taginfo_counts()
    today = datetime.date.today()
    table = [(tag.get(k, 0), k) for k in ft._RAW_LIMITS if not k.startswith("_")]   # righe già nella tabella
    done, report = [], []
    for sp in sorted(species, key=lambda s: -tag.get(s["name"], 0)):
        read = Reader()
        rows = read_tsv(sp["file"], read, sp.get("group"))
        text, limits, stats = build_row(sp, rows, a.planet)
        n = tag.get(sp["name"], 0)
        # dopo la riga con meno usi tra quelle che ne hanno almeno n (contando anche le nuove già messe)
        after = min(((c, k) for c, k in table + done if c >= n and k != sp["name"]), default=(None, "(in cima)"))[1]
        done.append((n, sp["name"]))
        report.append(f"<!-- {sp['name']}: {n:,} usi su Taginfo ({today.day}/{today.month}/{today.year}), dopo {after} -->\n{text}")
        excl = ", ".join(f"{k} {v}" for k, v in read.excluded.items()) or "nessuno"
        print(f"{sp['name']}: {json.dumps(stats)}\n  valori esclusi: {excl}\n"
              f'  species_limits.json: "{sp["name"]}": {json.dumps(limits, ensure_ascii=False)},')
    out = Path(a.out) if a.out else ROOT / ".claude" / f"wiki-righe-{today.isoformat()}.txt"
    out.parent.mkdir(exist_ok=True)
    out.write_text(f"Righe nuove per Tag:natural=tree/Tree_species_records (planet {a.planet}, QLever).\n"
                   "Ordine per usi di species=* su Taginfo: ogni riga dice dopo quale riga va incollata.\n\n"
                   + "\n\n".join(report) + "\n", encoding="utf-8")
    print(f"righe scritte in {out}")


if __name__ == "__main__":
    main()
