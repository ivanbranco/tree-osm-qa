#!/usr/bin/env python3
"""Foto degli alberi per la sezione «Foto» delle schede delle specie: data/species-photos/<scheda>.json.

Per ogni scheda (species/index.json) una foto per albero, tra gli alberi di quella specie nelle regioni e nella mappa dei
monumentali: la foto che si vede nella scheda dell'albero (photo_of). La pagina (js/species-photos.js) le mostra
nell'ordine del file, tutte o di una sola stagione.

    {"updated": "AAAA-MM-GG", "places": {<regione, o "u:<nazione>" per gli alberi fuori dalle regioni>: [nome, nome inglese]},
     "photos": [{"id": nodo, "r": regione (o "c": "u:<nazione>"), "n": nome dell'albero, "k": fonte ("c" Commons,
                 "x" Panoramax, "i" iNaturalist, "f" Fotoshi: le lettere del Feed), "f": foto, "d": giorno di scatto,
                 "s": stagione (0 inverno, 1 primavera, 2 estate, 3 autunno; non tra i tropici),
                 "o": osservazione, "a": autore, "l": licenza}]}

Autore e licenza ci sono solo per iNaturalist e Fotoshi: a Commons e a Panoramax li chiede la pagina, come la galleria
della mappa. Una scheda senza foto ha l'elenco vuoto, e la sezione non si vede.

Restano fuori i ceppi, gli alberi che hanno solo una categoria di Commons o foto a 360°, quelli con un check sulla specie o
sulla foto (DOUBTS), la stessa foto su un secondo albero e le foto che Panoramax non trova. L'ordine (in_order): prima gli
alberi con un nome o monumentali, poi le foto di Commons, poi quelle di iNaturalist e di Fotoshi e le verticali di
Panoramax, che di solito mostrano l'albero intero; in fondo le orizzontali di Panoramax, di solito un particolare da
vicino. Dentro questo ordine si alternano regioni e stagioni.

L'Action «Update raw species list» lo lancia il 1° di ogni mese, o a mano (per esempio dopo una scheda nuova). Se
Panoramax non risponde non scrive niente: restano gli elenchi di prima.

    python.exe -I scripts\\species_photos.py                  (scrive in data/species-photos/)
    python.exe -I scripts\\species_photos.py --out <cartella> (prova: gli elenchi vanno lì)
"""
import argparse
import concurrent.futures as cf
import datetime
import gzip
import hashlib
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import unquote

import requests

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_species as bs         # noqa: E402
import fetch_trees as ft           # noqa: E402
import fetch_world as fw           # noqa: E402

DATA = HERE.parent / "data"
WORKERS = 4             # file letti insieme: una regione occupa fino a circa 1 GB
TRIES = 3               # per ogni richiesta a Panoramax
# check che mettono in dubbio la specie dell'albero o la sua foto: qui quelle foto non si mostrano
DOUBTS = {"inat_species", "wikidata_tree_species", "commons_far", "photo_shared", "broken_link"}
# peso nell'ordine di ogni fascia (tier); ogni foto già messa della stessa regione conta 1, della stessa stagione 0,5
TIERS = (0, 0.75, 1.5, 50)


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def commons_name(f):
    """Nome di un file di Commons senza «File:», con gli spazi e la prima lettera maiuscola, come lo scrive Commons."""
    s = unquote(f).removeprefix("File:").replace("_", " ").strip()
    return s[:1].upper() + s[1:]


def photo_of(p):
    """(fonte, [foto]) dell'albero, nell'ordine di imageInfo in index.html, o None se ha solo una categoria di Commons o
    foto a 360°. Più d'una solo per Panoramax: quale mostrare si decide dopo (pick_panoramax)."""
    round360 = {commons_name(x) for x in str(p.get("c360") or "").split(";") if x}

    def commons(files):
        return next((("c", [n]) for f in files if (n := commons_name(f)) and n not in round360), None)

    if got := commons(ft.commons_files(p)):
        return got
    flat = [x for x in dict.fromkeys(f"{p.get('panoramax') or ''};{p.get('pano_a') or ''}".lower().split(";"))
            if ft.UUID.fullmatch(x) and x not in str(p.get("pano360") or "").split(";")]
    if flat:
        return "x", flat
    if ft.FOTOSHI_ID.match(fid := ft.fotoshi_tag(p)[1]):
        return "f", [fid]
    if got := commons(ft.commons_photo_files({"image": p["image"]}) if p.get("image") else []) or commons([p.get("wd_img") or ""]):
        return got
    if p.get("inat_img") and p.get("inat_lic") in ft.INAT_SHOWN:
        return "i", [p["inat_img"]]
    return None


def read(job):
    """Alberi con foto delle specie con una scheda, da un file di data/ (job: file, regione o None per la mappa dei
    monumentali, {nome della specie: scheda}): una riga per albero, con quello che serve per scegliere e per la pagina."""
    path, region, pages = job
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        feats = json.load(fh)["features"]
    rows = []
    for f in feats:
        p = f["properties"]
        if not p.get("species") or p.get("stump") or not fw.has_photo(p):
            continue
        page = pages.get(" ".join((bs.wiki_name(p) or "").split()).lower())
        if not page:
            continue
        row = {"page": page, "id": p["id"], "r": region or p.get("qa"), "pos": f["geometry"]["coordinates"][:2],
               "n": p.get("name"), "star": bool(p.get("name") or p.get("denotation") == "natural_monument"),
               "doubt": bool(DOUBTS & set(str(p.get("issues") or "").split("|")))}
        if photo := photo_of(p):
            row["k"], row["files"] = photo
            if row["k"] == "i":
                row |= {"o": p.get("inat_obs"), "a": p.get("inat_by") or "iNaturalist", "l": p.get("inat_lic")}
            elif row["k"] == "f":
                row |= {"a": p.get("fs_author"), "l": p.get("fs_license")}
        rows.append(row)
    return rows


def ask_panoramax(ids):
    """{foto: vera se è verticale} delle foto che Panoramax trova. Un errore passa a chi chiama."""
    out = {}
    for i in range(0, len(ids), ft.PANORAMAX_BATCH):
        batch = ids[i:i + ft.PANORAMAX_BATCH]
        for n in range(TRIES):
            try:
                r = requests.get(ft.PANORAMAX_API, headers=ft.HEADERS, timeout=60, params={"ids": ",".join(batch), "limit": len(batch)})
                r.raise_for_status()
                feats = r.json().get("features") or []
                break
            except (requests.RequestException, ValueError):
                if n == TRIES - 1:
                    raise
                time.sleep(10 * (n + 1))
        for f in feats:
            p = f.get("properties") or {}
            w, h = (p.get("pers:interior_orientation") or {}).get("sensor_array_dimensions") or (0, 0)
            # le misure sono quelle del sensore: con questi valori di Orientation la foto si guarda girata di 90°
            turned = str((p.get("exif") or {}).get("Exif.Image.Orientation") or "") in ("5", "6", "7", "8")
            out[str(f.get("id") or "").lower()] = bool(w and h) and (h > w) != turned
        time.sleep(ft.URL_PAUSE)
    return out


def pick_panoramax(files, upright):
    """La foto di Panoramax da mostrare: la prima verticale, o la prima; None se Panoramax non ne trova nessuna."""
    found = [x for x in files if x in upright]
    return next((x for x in found if upright[x]), found[0] if found else None)


def day_of(row, counts):
    """Giorno di scatto (AAAA-MM-GG) dalle cache dei dati, o "". counts: la cache della mappa dei monumentali."""
    k, f = row["k"], row["f"]
    if k == "c":
        day = (ft.URL_STATUS.get("geo:File:" + f) or {}).get("t") or (counts.get("dt:" + f) or {}).get("t")
    elif k == "x":
        day = ft.panoramax_day(f)
    elif k == "i":
        day = (ft.INAT.get("obs", {}).get(str(row["o"])) or {}).get("od")
    else:
        day = (ft.FOTOSHI.get(f) or {}).get("c")
    return ft.photo_day(day)


def season(day, lat):
    """Stagione della foto (0 inverno … 3 autunno) nel suo emisfero, o None senza il giorno o tra i tropici."""
    return None if not day or abs(lat) < ft.TROPIC_LAT else (ft.season_slot(day) + (2 if lat < 0 else 0)) % 4


def tier(row, upright):
    """Fascia nell'ordine (TIERS), dalla prima: vedi in testa al file."""
    return 0 if row["star"] else 1 if row["k"] == "c" else 3 if row["k"] == "x" and not upright[row["f"]] else 2


def in_order(rows):
    """Le foto nell'ordine della pagina: ogni volta quella con il peso più basso (TIERS, regione, stagione). A parità vale
    un ordine fisso ma sparso, che non mette vicini gli alberi mappati insieme e non cambia da un mese all'altro."""
    left = sorted(rows, key=lambda r: hashlib.md5(str(r["id"]).encode()).digest())
    out, places, seasons = [], Counter(), Counter()
    while left:
        best = min(range(len(left)), key=lambda i: TIERS[left[i]["t"]] + places[left[i]["place"]] + 0.5 * seasons[left[i]["s"]])
        out.append(left.pop(best))
        places[out[-1]["place"]] += 1
        seasons[out[-1]["s"]] += 1
    return out


def countries():
    """([(chiave, riquadro, confine)] per fetch_world.region_of, {chiave: [nome, nome inglese]}) delle zone senza regioni."""
    path = DATA / "uncovered_boundaries.geojson"
    areas, names = [], {}
    for f in load(path)["features"] if path.exists() else []:
        p, xy = f["properties"], list(fw._coords(f["geometry"]["coordinates"]))
        areas.append((p["key"], (min(c[0] for c in xy), min(c[1] for c in xy), max(c[0] for c in xy), max(c[1] for c in xy)), f["geometry"]))
        names[p["key"]] = [p["name"], p.get("name_en") or p["name"]]
    return areas, names


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=DATA / "species-photos")
    out = ap.parse_args(argv).out
    pages = load(HERE.parent / "species" / "index.json")["pages"]
    files = sorted((p for p in (DATA / "regions").glob("*.geojson.gz") if not p.name.endswith(".min.geojson.gz")),
                   key=lambda p: -p.stat().st_size)
    jobs = [(p, p.name.split(".")[0], pages) for p in files]
    # la mappa dei monumentali per ultima: un albero che è anche in una regione conta con quella
    jobs += [(p, None, pages) for p in [DATA / "world" / "monumental.geojson.gz"] if p.exists()]
    with cf.ProcessPoolExecutor(WORKERS) as ex:
        rows = list({r["id"]: r for rs in reversed(list(ex.map(read, jobs))) for r in rs}.values())
    if not rows:
        sys.exit("nessun albero con foto in data/: gli elenchi restano quelli di prima")

    skipped = Counter()
    skipped["solo una categoria o foto a 360°"] = sum("k" not in r for r in rows)
    rows = [r for r in rows if "k" in r]
    skipped["check sulla specie o sulla foto"] = sum(r["doubt"] for r in rows)
    rows = [r for r in rows if not r["doubt"]]
    try:
        upright = ask_panoramax(sorted({x for r in rows if r["k"] == "x" for x in r["files"]}))
    except (requests.RequestException, ValueError) as e:
        sys.exit(f"Panoramax non risponde ({str(e)[:120]}): gli elenchi restano quelli di prima")

    areas, names = countries()
    names |= {r["slug"]: [r["name"], r.get("name_en") or r["name"]] for r in load(HERE / "regions.json")}
    counts = ft.load_json(fw.PHOTO_CACHE)
    by_page, seen = defaultdict(list), set()
    for r in sorted(rows, key=lambda r: r["id"]):
        r["f"] = pick_panoramax(r["files"], upright) if r["k"] == "x" else r["files"][0]
        if not r["f"]:
            skipped["Panoramax non trova la foto"] += 1
        elif (key := (r["page"], r["k"], r["f"])) in seen:
            skipped["foto già di un altro albero"] += 1
        else:
            seen.add(key)
            r["c"] = None if r["r"] else fw.region_of(*r["pos"], areas)
            r["place"], r["d"] = r["r"] or r["c"], day_of(r, counts)
            r["s"], r["t"] = season(r["d"], r["pos"][1]), tier(r, upright)
            by_page[r["page"]].append(r)

    out.mkdir(parents=True, exist_ok=True)
    for slug in sorted(set(pages.values())):
        photos = [{k: r[k] for k in ("id", "r", "c", "n", "k", "f", "d", "s", "o", "a", "l") if r.get(k) not in (None, "")}
                  for r in in_order(by_page[slug])]
        places = {k: names[k] for k in sorted({p.get("r") or p.get("c") for p in photos} - {None}) if k in names}
        (out / f"{slug}.json").write_text(json.dumps({"updated": datetime.date.today().isoformat(), "places": places, "photos": photos},
                                                     ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
    for p in out.glob("*.json"):
        if p.stem not in pages.values():
            p.unlink()          # la scheda non c'è più

    n = {slug: len(by_page[slug]) for slug in set(pages.values())}
    print(f"{sum(n.values())} foto in {sum(v > 0 for v in n.values())} schede su {len(n)}; per fonte:",
          ", ".join(f"{k} {v}" for k, v in Counter(r["k"] for rs in by_page.values() for r in rs).most_common()))
    print("fuori:", ", ".join(f"{k} {v}" for k, v in skipped.items() if v) or "nessuna")
    if none := sorted(slug for slug, v in n.items() if not v):
        print("schede senza foto:", ", ".join(none))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
