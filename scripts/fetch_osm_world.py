#!/usr/bin/env python3
"""Numeri mondiali di OpenStreetMap per la Dashboard (tab OpenStreetMap): data/osm_world.json, parte «other» della
release. Lo lancia l'Action «Update dashboard» il 1° di ogni mese, o a mano. Sul PC (senza la chiave di overpass.ch
manca solo «specie o genere»):

    python.exe -I scripts\\fetch_osm_world.py [--out <file>]

Fonti (scelte di Ivan, 18/12/2026):
- Taginfo, cronologie (variazioni giornaliere dal 2007, contate sui soli nodi): le curve del passato. Per le chiavi sono
  i nodi con la chiave, non solo gli alberi: una stima, un po' più alta del vero (fino a +1,6% per species:wikidata il
  18/12/2026). Si salvano una volta alla settimana, contando all'indietro dall'ultimo giorno di Taginfo ("series"). Gli
  alberi anche giorno per giorno ("days", 30/12/2026), perché nel grafico di un solo anno i salti cadano sulle righe
  degli import: il primo numero è il totale, gli altri le differenze dal giorno prima, che pesano meno dei totali;
- Taginfo, combinazioni (alberi con natural=tree che hanno anche la chiave o il tag): i valori esatti di oggi. Per
  height e start_date la cronologia non è usabile (metà dei nodi con height non sono alberi): solo i valori esatti;
- overpass.ch (OVERPASS_CH_KEY): alberi con genus e senza species. Sommati a quelli con species (combinazioni di
  Taginfo) danno «specie o genere», un'unione che Taginfo non conta.

I valori esatti si aggiungono a "snapshots", uno al mese (se l'Action si rilancia nello stesso mese, sostituisce quello
del mese): dal primo in poi la Dashboard li usa al posto della stima. Il passato non si rifà: il file è nella copia di
riserva settimanale («Back up data»). Se Taginfo non risponde il file resta com'era; se overpass.ch non dà il conteggio, il
mese ha «specie o genere» vuoto. L'aggiornamento si segna in data/news.json, per la scheda «Feed» (news.py), non con --out.
"""
import datetime
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import news   # noqa: E402

OUT = ROOT / "data" / "osm_world.json"
TAGINFO = "https://taginfo.openstreetmap.org/api/4/"
UA = "tree-osm-qa (fetch_osm_world.py)"
STEP = 7   # giorni tra due punti delle curve

# curve: nome nel file -> (tag o key, chiave, valore)
SERIES = {
    "trees": ("tag", "natural", "tree"),
    "monument": ("tag", "denotation", "natural_monument"),
    "species": ("key", "species", None),
    "genus": ("key", "genus", None),
    "species:wikidata": ("key", "species:wikidata", None),
    "circumference": ("key", "circumference", None),
    "leaf_type": ("key", "leaf_type", None),
    "leaf_cycle": ("key", "leaf_cycle", None),
    "diameter_crown": ("key", "diameter_crown", None),
}
# valori esatti: chiavi insieme a natural=tree (combinazioni di Taginfo)
KEYS = ["leaf_type", "leaf_cycle", "species", "genus", "height", "circumference", "diameter_crown", "species:wikidata"]
# alberi con genus e senza species (circa 360.000 a dicembre 2026). Non l'unione intera, 2,5 milioni di alberi: una query su
# overpass.ch ha 2 GiB di memoria (piano Starter) e dalla versione 0.5.0 del server (28/12/2026) contano anche i tag degli
# elementi trovati, quindi l'unione si ferma con «Query run out of memory»
GENUS_ONLY_QUERY = '[out:json][timeout:170];node["natural"="tree"]["genus"][!"species"];out count;'


def warn(msg):
    print(("::warning::" if os.environ.get("GITHUB_ACTIONS") else "Attenzione: ") + msg, flush=True)


def get_json(url, data=None, tries=3):
    for n in range(tries):
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=200) as r:
                return json.load(r)
        except Exception as e:   # rete, HTTP, JSON: si riprova
            if n == tries - 1:
                raise
            print(f"  riprovo ({e})", flush=True)
            time.sleep(10 * (n + 1))


def taginfo(path, **params):
    time.sleep(1)   # per cortesia, una richiesta al secondo
    return get_json(TAGINFO + path + "?" + urllib.parse.urlencode(params))


def chronology(kind, key, value):
    """Nodi con la chiave (o il tag) giorno per giorno: {data: totale cumulato}."""
    j = taginfo(f"{kind}/chronology", key=key, **({"value": value} if value else {}))
    return {e["date"]: e["nodes"] for e in j["data"]}, j["data_until"][:10]


def totals(changes, first, last):
    """Totali cumulati di ogni giorno, da first a last (il primo comprende anche i giorni prima)."""
    days = sorted(changes)
    day, k, tot, out = first, 0, 0, []
    while day <= last:
        ds = day.isoformat()
        while k < len(days) and days[k] <= ds:
            tot += changes[days[k]]
            k += 1
        out.append(tot)
        day += datetime.timedelta(days=1)
    return out


def combinations():
    """Alberi (nodi con natural=tree) con ciascuna chiave di KEYS e con denotation=natural_monument."""
    want = set(KEYS) | {("denotation", "natural_monument")}
    found, page = {}, 1
    while want - set(found):
        j = taginfo("tag/combinations", key="natural", value="tree", filter="nodes", sortname="together_count",
                    sortorder="desc", rp=100, page=page)
        for e in j["data"]:
            k = e["other_key"] if not e["other_value"] else (e["other_key"], e["other_value"])
            if k in want:
                found[k] = e["together_count"]
        if page * 100 >= j["total"] or not j["data"]:
            break
        page += 1
    for k in want - set(found):
        warn(f"Taginfo non ha la combinazione natural=tree + {k if isinstance(k, str) else '='.join(k)}")
    return found


def species_or_genus(species):
    """Alberi con species o genus: species (quelli con species, da Taginfo) più quelli con genus e senza species, da
    overpass.ch. None se uno dei due numeri manca (senza chiave, o se overpass.ch non dà il conteggio)."""
    if species is None:   # l'avviso l'ha già dato combinations
        return None
    raw = os.environ.get("OVERPASS_CH_KEY", "").strip().strip("\"'")
    m = re.search(r"/v1/([^/?#\s]+)", raw)
    key = m.group(1) if m else (raw.split() or [""])[0]
    if not key:
        warn("manca OVERPASS_CH_KEY: «specie o genere» resta vuoto")
        return None
    try:
        j = get_json(f"https://api.overpass.ch/v1/{key}/interpreter",
                     data=urllib.parse.urlencode({"data": GENUS_ONLY_QUERY}).encode(), tries=2)
        # una query interrotta (memoria, tempo) risponde lo stesso HTTP 200: il motivo è in "remark"
        remark = j.get("remark", "")
        if "error" in remark.lower() or not j.get("elements"):
            raise RuntimeError(remark or "risposta senza il conteggio")
        return species + int(j["elements"][0]["tags"]["nodes"])
    except Exception as e:
        warn(f"overpass.ch non ha dato il conteggio, «specie o genere» resta vuoto: {str(e).replace(key, '***')}")
        return None


def main(argv):
    out = Path(argv[argv.index("--out") + 1]) if "--out" in argv else OUT
    old = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}

    print("Taginfo: cronologie", flush=True)
    chron, until = {}, None
    for name, (kind, key, value) in SERIES.items():
        chron[name], u = chronology(kind, key, value)
        until = max(until or u, u)
    last = datetime.date.fromisoformat(until)
    first = min(datetime.date.fromisoformat(min(c)) for c in chron.values() if c)
    first = last - datetime.timedelta(days=STEP * ((last - first).days // STEP))   # così l'ultimo punto è last
    daily = {n: totals(c, first, last) for n, c in chron.items()}
    series = {"end": until, "step": STEP, **{n: t[::STEP] for n, t in daily.items()}}
    # gli alberi anche giorno per giorno, fino all'ultimo giorno intero: Taginfo si ferma poco dopo la mezzanotte, e il
    # giorno appena cominciato sembrerebbe un giorno senza alberi nuovi
    t = daily["trees"][:-1]
    days = {"end": (last - datetime.timedelta(days=1)).isoformat(), "trees": t[:1] + [b - a for a, b in zip(t, t[1:])]}

    print("Taginfo: combinazioni e totali", flush=True)
    comb = combinations()
    stats = lambda k, v: next(e["count"] for e in taginfo("tag/stats", key=k, value=v)["data"] if e["type"] == "nodes")
    snap = {
        "date": until,
        "trees": stats("natural", "tree"),
        "monument_trees": comb.get(("denotation", "natural_monument")),
        "monument_nodes": stats("denotation", "natural_monument"),
        "keys": {k: comb.get(k) for k in KEYS},
    }
    print("overpass.ch: alberi con genus e senza species", flush=True)
    snap["keys"]["species|genus"] = species_or_genus(comb.get("species"))

    snaps = [s for s in old.get("snapshots", []) if s["date"][:7] != until[:7]] + [snap]
    data = {"updated": until, "series": series, "days": days, "snapshots": sorted(snaps, key=lambda s: s["date"])}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    if out == OUT:
        news.add(news.DATA, dash=1)
    print(f"{out}: {out.stat().st_size // 1024} kB, curve fino al {until} ({len(series['trees'])} punti, alberi anche "
          f"giorno per giorno: {len(t)}), {len(data['snapshots'])} mesi di valori esatti; alberi {snap['trees']}, specie o genere "
          f"{snap['keys']['species|genus']}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
