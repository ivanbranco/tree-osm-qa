#!/usr/bin/env python3
"""Regioni modificate dopo il loro ultimo aggiornamento: changeset fatti con DendrOSM e foto aggiunte con MapComplete
(tema trees). Le usano status.py (gruppo «Regioni modificate dopo l'aggiornamento») e fetch_trees.py "edited" (l'Action
«Update tree data», ogni notte dopo «Update feed»). Si può lanciare anche da solo per vedere l'elenco:
python.exe -I scripts\\edited_regions.py

Changeset: quelli di data/feed_daily.json (archivio di 30 giorni dei feed OSMCha, fetch_feed.py) più i feed dal vivo
(gli ultimi 50 changeset di ciascuno, per quelli dopo l'ultimo lancio di «Update feed»). I tag si leggono dall'API di
OSM, 100 changeset per richiesta.
- Changeset di DendrOSM (in uno dei feed di DendrOSM): la regione è quella dello slug in source=* («…#region=<slug>»,
  changesetSource() di index.html; tutte, se JOSM ne ha unite più d'una); senza uno slug di una regione con dati, quella
  che contiene il centro del riquadro del changeset.
- Changeset di MapComplete con add-image (il numero di foto aggiunte), anche se conta come DendrOSM: la regione che
  contiene il centro del riquadro.
Fuori dalle regioni con dati non conta. «Dopo» = chiuso dopo "updated" della regione in data/index.json: una regione
il cui aggiornamento non riesce resta nell'elenco.
"""
import json
import re
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_feed              # noqa: E402  (feed di OSMCha)
import fetch_inat_todo as fi   # noqa: E402  (confini delle regioni, HEADERS)

ROOT = Path(__file__).resolve().parent.parent
OSM_CHANGESETS_API = "https://api.openstreetmap.org/api/0.6/changesets.json"
SOURCE_SLUG = re.compile(r"#region=([a-z0-9-]+)")


def edited_regions():
    """{slug: {"dendrosm": changeset di DendrOSM, "photos": foto, "photo_cs": changeset con foto, "since": giorno del
    primo changeset, "updated": "updated" della regione}}, dalla regione con più changeset."""
    cs = json.loads((ROOT / "data/feed_daily.json").read_text(encoding="utf-8")).get("cs") or {}
    fetch_feed.osmcha(cs)   # aggiunge i changeset dei feed dal vivo; il file non si riscrive
    # quelli di StreetComplete (3) qui non servono: né DendrOSM né foto di MapComplete
    ids = sorted((k for k, v in cs.items() if len(v) < 5 or v[4] != 3), key=int)
    changesets = []
    for k in range(0, len(ids), 100):
        r = requests.get(OSM_CHANGESETS_API + "?limit=100&changesets=" + ",".join(ids[k:k + 100]),
                         headers=fi.HEADERS, timeout=60)
        r.raise_for_status()
        changesets += r.json().get("changesets") or []
    idx = json.loads((ROOT / "data/index.json").read_text(encoding="utf-8"))["regions"]
    regs = fi.regions()

    def region_at(c):
        if "min_lon" not in c:
            return None
        lon, lat = (c["min_lon"] + c["max_lon"]) / 2, (c["min_lat"] + c["max_lat"]) / 2
        return next((s for s, (w, so, e, no), g in regs if so <= lat <= no
                     and (w <= lon <= e if w <= e else lon >= w or lon <= e) and fi.in_geometry(lon, lat, g)), None)

    out = {}

    def add(slug, when, **n):
        if not slug or when <= (idx.get(slug, {}).get("updated") or "9"):   # regione senza dati: "9" > ogni data
            return
        v = out.setdefault(slug, {"dendrosm": 0, "photos": 0, "photo_cs": 0, "since": when[:10],
                                  "updated": idx[slug]["updated"]})
        for key, x in n.items():
            v[key] += x
        v["since"] = min(v["since"], when[:10])

    for c in changesets:
        t = c.get("tags") or {}
        when = c.get("closed_at") or c.get("created_at") or ""
        feed = cs.get(str(c["id"])) or []
        if len(feed) == 4:   # nei feed di DendrOSM (il quinto valore segna MapComplete, 1, o le altre modifiche, 2)
            slugs = [s for s in dict.fromkeys(SOURCE_SLUG.findall(str(t.get("source", "")))) if s in idx]
            for s in slugs or [region_at(c)]:
                add(s, when, dendrosm=1)
        if str(t.get("created_by", "")).startswith("MapComplete") and str(t.get("add-image", "")).isdigit():
            add(region_at(c), when, photos=int(t["add-image"]), photo_cs=1)
    return dict(sorted(out.items(), key=lambda x: (-x[1]["dendrosm"] - x[1]["photo_cs"], x[0])))


def describe(slug, v):
    """Una riga per l'elenco: «liguria: 3 changeset DendrOSM, 5 foto in 2 changeset MapComplete dal …»."""
    parts = ([f"{v['dendrosm']} changeset DendrOSM"] if v["dendrosm"] else []) \
        + ([f"{v['photos']} foto in {v['photo_cs']} changeset MapComplete"] if v["photo_cs"] else [])
    return f"{slug}: {', '.join(parts)} dal {v['since']} (regione aggiornata il {v['updated'][:10]})"


if __name__ == "__main__":
    todo = edited_regions()
    for s, v in todo.items():
        print(describe(s, v))
    print(" ".join(todo) if todo else "Nessuna regione modificata dopo l'aggiornamento")
