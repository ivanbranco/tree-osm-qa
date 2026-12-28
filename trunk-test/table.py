"""Tabella delle circonferenze misurate con il telefono e con il metro (pagina di prova trunk-test/).

    python.exe -I trunk-test\\table.py                                    riscrive solo la tabella
    python.exe -I trunk-test\\table.py risultati.txt --by nome            aggiunge i risultati e la riscrive
    opzioni: --phone "Pixel 8"  --arcore 1.50

risultati.txt è il testo di «Condividi i risultati». I dati completi vanno in measurements.json (una misura per riga: note
e nodi si correggono lì a mano), la tabella in measurements.md. I calcoli sono gli stessi di index.html (parte «calcolo»):
se cambiano là vanno cambiati anche qui, e la tabella si ricalcola tutta dalle letture. Gli orari non si salvano."""
import argparse
import json
import math
import re
import statistics
import sys
from datetime import datetime
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA, TABLE = HERE / "measurements.json", HERE / "measurements.md"
LIMIT = .10


# ---------------------------------------------------------------- calcolo, come in index.html
def det(m):
    a, b, c = m
    return a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0])


def edges_of(r):
    """Bordo sinistro e destro: ritoccati sulla foto (e, dalla versione 3), altrimenti le punte della freccia."""
    return r.get("e") or [r["w"], r["w"]]


def fit_circle(readings):
    n, v = [[0] * 3 for _ in range(3)], [0] * 3
    for r in readings:
        m, (left, right) = r["m"], edges_of(r)
        for t in (-left / r["proj"][0], right / r["proj"][0]):
            x, z = t * m[0] - m[6], t * m[2] - m[8]
            k = (1 if z * m[6] - x * m[8] > 0 else -1) / math.hypot(x, z)
            row = [-z * k, x * k, -1]
            b = row[0] * m[9] + row[1] * m[11]
            for i in range(3):
                v[i] += row[i] * b
                for j in range(3):
                    n[i][j] += row[i] * row[j]
    d = det(n)
    return [det([[v[i] if j == k else n[i][j] for j in range(3)] for i in range(3)]) / d for k in range(3)] if d > 1e-9 else None


def between(a, b):
    d = math.atan2(a["m"][6], a["m"][8]) - math.atan2(b["m"][6], b["m"][8])
    return math.degrees(math.acos(math.cos(d)))


def circle_of(g):
    """(circonferenza, distanze dalla corteccia) o None."""
    f = fit_circle(g) if any(between(a, b) > 40 for a, b in combinations(g, 2)) else None
    if not f or f[2] <= 0:
        return None
    dist = []
    for r in g:
        m, t = r["m"], statistics.mean(edges_of(r)) / r["proj"][0]
        far = math.hypot(f[0] - m[9], f[1] - m[11])
        if far - f[2] <= .08 or abs(math.log(f[2] / far / (t / math.hypot(t, m[6], m[8])))) >= .4:
            return None
        dist.append(far - f[2])
    return 2 * math.pi * f[2], dist


def from_positions(readings):
    placed = [r for r in readings if r.get("m")]
    found = [c for s in dict.fromkeys(r["s"] for r in placed) if (c := circle_of([r for r in placed if r["s"] == s]))]
    return (statistics.mean(c for c, _ in found), [d for _, ds in found for d in ds]) if found else (None, [])


def before_zoom(readings):
    """Circonferenza dalle posizioni senza il ritocco sulle foto; None se il ritocco non c'è stato."""
    return from_positions([{k: v for k, v in r.items() if k != "e"} for r in readings])[0] if any(r.get("e") for r in readings) else None


# ---------------------------------------------------------------- nuovi risultati
def parse_tape(s):
    k = re.fullmatch(r"(\d+(?:[.,]\d+)?)\s*(cm|m)?", str(s or "").strip(), re.I)
    v = float(k[1].replace(",", ".")) / (100 if (k[2] or "").lower() == "cm" else 1) if k else 0
    return round(v, 4) if 0 < v <= 30 else None


def clean(readings):
    """Toglie gli orari, anche dai risultati fatti prima che lo facesse la pagina (at, s in millisecondi)."""
    parts, out = list(dict.fromkeys(r.get("s") for r in readings)), []
    for r in readings:
        r = dict(r)
        at, s = r.pop("at", None), r.get("s")
        if at:
            r["day"] = at[:10]
            if s:
                r["t"] = round(datetime.fromisoformat(at.replace("Z", "+00:00")).timestamp() - s / 1000)
        if s:
            r["s"] = parts.index(s) + 1
        out.append(r)
    return out


def read_results(text, by, phone, arcore):
    start = min((i for i in (text.find('{"v"'), text.find('{"ua"')) if i >= 0), default=-1)
    if start < 0:
        sys.exit("Nel testo manca l'ultima riga, quella con i dati completi.")
    data = json.JSONDecoder().raw_decode(text[start:])[0]
    chrome = re.search(r"Chrome/(\d+)", data.get("ua", ""))
    common = {"by": by, "phone": phone or data.get("phone"), "os": data.get("os"), "arcore": arcore,
              "browser": data.get("browser") or (f"Chrome {chrome[1]}" if chrome else None)}
    out = []
    for t in data["trees"]:
        tape, readings = parse_tape(t.get("tape")), clean(t["readings"])
        if not tape or not readings:
            print(f"Albero {t['n']}: saltato, manca {'la misura con il metro' if readings else 'una lettura'}")
            continue
        note = t.get("note") or ""
        node = re.search(r"node/(\d+)", note)
        note = re.sub(r"\(?\s*node/\d+\s*\)?", " ", note)
        # la versione è quella dell'albero, non di chi invia: nel telefono restano anche le misure fatte con la 1, che non la salvava
        out.append({"day": readings[0].get("day"), **common, "version": t.get("v", 1), "node": int(node[1]) if node else None,
                    "note": " ".join(note.split()), "tape": tape, "readings": readings})
    return out


# ---------------------------------------------------------------- tabella
def cell(s):
    return re.sub(r"([|<>\[\]`*_\\])", r"\\\1", " ".join(str(s or "").split()))


def pct(e):
    return "" if e is None else f"{'**' if abs(e) > LIMIT else ''}{'−' if e < 0 else '+'}{abs(e) * 100:.1f}%{'**' if abs(e) > LIMIT else ''}"


def summary(version, name, errs):
    errs = [e for e in errs if e is not None]
    if not errs:
        return f"| {version} | {name} | 0 | | | |"
    return (f"| {version} | {name} | {len(errs)} | {statistics.median(map(abs, errs)) * 100:.1f}% | {pct(statistics.mean(errs)).strip('*')} "
            f"| {sum(abs(e) > LIMIT for e in errs)} |")


def table(items):
    rows, errs = [], {}                      # errori per versione della pagina: dalle posizioni, prima del ritocco, dalla distanza
    zoom = any(before_zoom(x["readings"]) for x in items)                  # senza ritocchi la colonna sarebbe tutta vuota
    for i, x in enumerate(items, 1):
        pos, dist = from_positions(x["readings"])
        before, far = before_zoom(x["readings"]), statistics.mean(r["c"] for r in x["readings"])
        e = [c and c / x["tape"] - 1 for c in (pos, before, far)]
        for k in range(3):
            errs.setdefault(x["version"], ([], [], []))[k].append(e[k])
        node = f"[{x['node']}](https://www.openstreetmap.org/node/{x['node']})" if x["node"] else ""
        rows.append(f"| {i} | {x['day'] or ''} | {cell(x['by'])} | {cell(x['phone'])} | {cell(x['browser'])} | {cell(x['arcore'])} | {x['version']} | {node} "
                    f"| {f'{min(dist):.1f}–{max(dist):.1f}' if dist else ''} | {x['tape']:.2f} | {f'{pos:.2f}' if pos else '–'} | {pct(e[0])} "
                    f"|{f' {pct(e[1])} |' if zoom else ''} {far:.2f} | {pct(e[2])} | {cell(x['note'])} |")
    return "\n".join([
        "# Trunk circumference: phone and tape",
        "",
        "<!-- Written by table.py from measurements.json: do not edit by hand. -->",
        "Trunks measured with the [phone test page](https://ivanbranco.github.io/tree-osm-qa/trunk-test/) and with a tape, to find out how precise the phone is.",
        "To add yours, use [this form](https://github.com/ivanbranco/tree-osm-qa/issues/new?template=trunk-measurements.yml).",
        "The [report](report.md) explains in words what came out; the complete readings are in [measurements.json](measurements.json).",
        "",
        "| Tool version | Method | Measurements | Typical error | Mean error | Over 10% |",
        "|--:|---|--:|--:|--:|--:|",
        *(summary(v, name, errs[v][k]) for v in sorted(errs) for k, name in enumerate(("From positions", "From positions, before the photos", "From distance"))
          if k != 1 or any(errs[v][k])),
        "",
        "- **From positions**: from how far the phone moved between readings taken from different sides.",
        *(["- **Before the photos**: error of the same readings before the tips of the arrow were adjusted on the photos, the last step since version 3."] if zoom else []),
        "- **From distance**: from the distance to the trunk estimated by the phone, average of the readings.",
        "- **Error**: difference from the tape; in bold if over 10%. The typical error is the median, ignoring the sign.",
        "- **Phone to bark**: nearest and farthest reading, worked out from the positions.",
        "- **ARCore**: version of Google Play Services for AR on the phone. The page cannot read it, so it is there only if whoever measured wrote it.",
        "- **Tool version**: version of the DendrOSM test page. It changes when the drawing on the trunk, the calculation or the guide to the next reading changes. "
        "Version 1 has two yellow lines on a darkened background, version 2 a red arrow that starts at half the width of the screen; "
        "in version 3 the tips of the arrow are also adjusted at the end, on two photos per reading enlarged four times; "
        "in version 4 on one photo per reading, which shows the whole trunk; "
        "in version 5 a small map, with the trunk seen from above, shows where to take the next reading, instead of written advice.",
        "",
        f"| # | Date | By | Phone | Browser | ARCore | Tool version | OSM node | Phone to bark (m) | Tape (m) | From positions (m) | Error |{' Before the photos |' if zoom else ''} From distance (m) | Error | Notes |",
        f"|--:|---|---|---|---|---|--:|---|--:|--:|--:|--:|{'--:|' if zoom else ''}--:|--:|---|",
        *rows, ""])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("results", nargs="?")
    p.add_argument("--by")
    p.add_argument("--phone")
    p.add_argument("--arcore")
    a = p.parse_args()
    items = json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else []
    if a.results:
        # le stesse letture si riconoscono dalle posizioni: chi non cancella tutto le rimanda ogni volta
        key = lambda x: json.dumps([[r["c"], r["w"], r.get("m")] for r in x["readings"]])
        known, new = {key(x) for x in items}, read_results(Path(a.results).read_text(encoding="utf-8-sig"), a.by, a.phone, a.arcore)
        fresh = [x for x in new if key(x) not in known]
        items += fresh
        print(f"Aggiunte {len(fresh)} misure, {len(new) - len(fresh)} c'erano già")
        lines = ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in items)
        DATA.write_text(f"[\n{lines}\n]\n", encoding="utf-8", newline="\n")
    TABLE.write_text(table(items), encoding="utf-8", newline="\n")
    print(f"Tabella: {len(items)} misure")


if __name__ == "__main__":
    main()
