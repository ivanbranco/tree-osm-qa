#!/usr/bin/env python3
"""Parti del feed (scheda «Feed» di index.html) che si aggiornano ogni giorno, in tutto il mondo, con poche richieste.
Lo lancia ogni giorno l'Action «Update feed» (si può lanciare anche a mano: python.exe -I scripts\\fetch_feed.py).
Scrive data/feed_daily.json:

    {"updated": "AAAA-MM-GGThh:mm:ssZ",
     "cs": {"<changeset>": [ora di chiusura ISO, utente, commento, [ovest, sud, est, nord](, 1, 2 o 3)]},
     "obs": [[giorno di caricamento, scheda, regione, osservazioni]]}

- "cs": i changeset dei sette feed RSS di OSMCha del sito (OSMCHA_FEEDS, MAPCOMPLETE_FEED, STREETCOMPLETE_FEEDS e
  OTHER_FEED, gli stessi che il sito legge dal vivo), che danno solo gli ultimi 50 changeset ciascuno (di solito alcuni
  giorni; quello dei tipi di foglia di StreetComplete circa uno, quindi qui ne può mancare qualcuno): conservati qui per DAYS
  giorni, il sito li unisce a quelli dal vivo. Un changeset già nel file non si riscrive. Il quinto valore c'è solo nei
  changeset non di DendrOSM: 1 = fatto con MapComplete (tema trees), 3 = fatto con StreetComplete (tipo di foglia,
  genere o specie), 2 = solo nel feed di tutte le modifiche a natural=tree. Un changeset in più feed conta come DendrOSM,
  poi MapComplete, poi StreetComplete (KIND_ORDER; cambia tipo se era già nel file).
- "obs": le osservazioni di iNaturalist da collegare caricate negli ultimi DAYS giorni, delle specie di INAT_TAXA, con
  gli stessi filtri della mappa (senza il campo «OpenStreetMap (OSM)», posizione pubblica, accuratezza nota fino a
  20 m, non segnate «DendrOSM unmatchable», autore che permette i campi a tutti: vedi fetch_inat_todo.py), contate per
  giorno di caricamento (UTC), specie e regione (dentro il confine di data/regions_boundaries.geojson). Ogni volta si
  rileggono gli ultimi INAT_REREAD giorni (un'osservazione caricata in ritardo o collegata nel frattempo cambia il
  numero); i giorni prima restano come erano. Il conteggio non guarda se c'è un albero della specie vicino (lo fa la
  mappa a regione aperta).

Segna anche in data/news.json l'ultima versione del plugin caricata nell'archivio di Every Door (news.plugin).
"""
import datetime
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import fetch_inat_todo as fi   # noqa: E402  (INAT_TAXA, filtri, regioni e richieste all'API di iNaturalist)
import news   # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "data"
OUT = DATA / "feed_daily.json"
DAYS = 30            # come FEED_DAYS in index.html
INAT_REREAD = 3      # giorni di osservazioni riletti a ogni lancio
OSMCHA_FEEDS = [f"https://osmcha.org/api/v1/aoi/{u}/changesets/feed/" for u in
                ("02a115fa-24fc-4f8e-a3d7-9c5d168e3cc7",    # hashtag
                 "25c888a4-2b02-4df2-8f43-1f6258e39dc1",    # fonte con l'indirizzo del sito
                 "4639f48a-f2c9-447c-876d-c29dfee976b9")]   # fonte con «DendrOSM»
# MapComplete con il tema trees (host https://mapcomplete.org/trees.html), letto dopo i tre di DendrOSM
MAPCOMPLETE_FEED = "https://osmcha.org/api/v1/aoi/64d398b6-1cc1-4019-b24d-afd7e6ef0375/changesets/feed/"
# StreetComplete, letti dopo MapComplete. Il tipo di foglia è solo quello degli alberi (missione AddTreeLeafType),
# non quello di boschi e filari, che ha lo stesso commento «Specify leaf types»
STREETCOMPLETE_FEEDS = [f"https://osmcha.org/api/v1/aoi/{u}/changesets/feed/" for u in
                        ("4b8a97bb-5985-431f-9d8f-c6cea63c9f02",    # tipo di foglia degli alberi
                         "025bf929-20b1-46f6-8797-a415f5da3753")]   # genere o specie
# modifiche a natural=tree di chiunque (filtro «natural=tree» di OSMCha), letto per ultimo
OTHER_FEED = "https://osmcha.org/api/v1/aoi/5172f49f-b384-4181-aa35-ec72618b6eda/changesets/feed/"
KIND_ORDER = (0, 1, 3, 2)   # tipi dei changeset, da quello che vince (come CS_ORDER in index.html)
GEORSS = "{http://www.georss.org/georss}polygon"


def osmcha(cs):
    """Aggiunge a cs i changeset dei feed di OSMCha; restituisce quanti sono nuovi. Un feed che non risponde si salta.
    Tipo (quinto valore): nessuno = DendrOSM, 1 = MapComplete, 3 = StreetComplete, 2 = altro; vale il primo feed che lo
    dà (KIND_ORDER), anche per uno già nel file con un tipo che viene dopo."""
    new = 0
    for url in [*OSMCHA_FEEDS, MAPCOMPLETE_FEED, *STREETCOMPLETE_FEEDS, OTHER_FEED]:
        kind = 1 if url == MAPCOMPLETE_FEED else 3 if url in STREETCOMPLETE_FEEDS else 2 if url == OTHER_FEED else 0
        try:
            r = requests.get(url, headers=fi.HEADERS, timeout=60)
            r.raise_for_status()
            items = ET.fromstring(r.content).iter("item")
        except (requests.RequestException, ET.ParseError) as e:
            print(f"OSMCha non risponde ({str(e)[:100]}): {url}")
            continue
        for it in items:
            m = re.fullmatch(r"Changeset (\d+) by (.+)", (it.findtext("title") or "").strip())
            if not m:
                continue
            if m.group(1) in cs:
                old = cs[m.group(1)]
                if KIND_ORDER.index(kind) < KIND_ORDER.index(old[4] if len(old) > 4 else 0):   # già nel file con un tipo che viene dopo
                    cs[m.group(1)] = old[:4] + ([kind] if kind else [])
                continue
            try:
                when = datetime.datetime.strptime((it.findtext("pubDate") or "").strip(), "%a, %d %b %Y %H:%M:%S %z")
            except ValueError:
                continue
            v = [float(x) for x in (it.findtext(GEORSS) or "").split()]
            lats, lons = v[0::2], v[1::2]
            box = [round(min(lons), 5), round(min(lats), 5), round(max(lons), 5), round(max(lats), 5)] if lons else []
            comment = (it.findtext("description") or "").split("<br>")[0].strip()
            cs[m.group(1)] = [when.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), m.group(2), comment, box] + ([kind] if kind else [])
            new += 1
    return new


def inat(since):
    """{(giorno, scheda, regione): osservazioni} delle osservazioni da collegare caricate dal giorno since."""
    regs = [(slug, box, g) for slug, box, g in fi.regions()]
    by_taxon = {v: k for k, v in fi.INAT_SPECIES.items()}
    out, above = {}, 0
    while True:
        res = fi.get({"taxon_id": ",".join(map(str, by_taxon)), "created_d1": since, "order_by": "id", "order": "asc",
                      "id_above": above, "per_page": fi.PER_PAGE,
                      "fields": "(id:!t,location:!t,created_at:!t,taxon:(id:!t,ancestor_ids:!t),ofvs:(field_id:!t),"
                                "user:(preferences:(prefers_observation_fields_by:!t)))"}).get("results") or []
        for o in res:
            if not o.get("location") or fi.skipped(o):
                continue
            t = o.get("taxon") or {}
            page = next((by_taxon[x] for x in [t.get("id"), *(t.get("ancestor_ids") or [])][::-1] if x in by_taxon), None)
            if not page:
                continue
            lat, lon = map(float, o["location"].split(","))
            for slug, (w, s, e, n), g in regs:
                if s <= lat <= n and (w <= lon <= e if w <= e else lon >= w or lon <= e) and fi.in_geometry(lon, lat, g):
                    day = datetime.datetime.fromisoformat(o["created_at"]).astimezone(datetime.timezone.utc).date().isoformat()
                    out[(day, page, slug)] = out.get((day, page, slug), 0) + 1
                    break
        if len(res) < fi.PER_PAGE:
            return out
        above = res[-1]["id"]


def write(d):
    """Una voce per riga, come gli altri file di data/."""
    cs = sorted(d["cs"].items(), key=lambda kv: kv[1][0], reverse=True)
    OUT.write_text('{"updated": ' + json.dumps(d["updated"]) + ',\n"cs": {\n'
                   + ",\n".join(f"{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in cs)
                   + '\n},\n"obs": [\n' + ",\n".join(json.dumps(r, ensure_ascii=False) for r in d["obs"]) + "\n]}\n",
                   encoding="utf-8")


def main():
    now = datetime.datetime.now(datetime.timezone.utc)
    cut = (now - datetime.timedelta(days=DAYS)).date().isoformat()
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    cs = {k: v for k, v in (old.get("cs") or {}).items() if v[0][:10] >= cut}
    new = osmcha(cs)
    since = (now - datetime.timedelta(days=INAT_REREAD - 1)).date().isoformat()
    obs = [r for r in old.get("obs") or [] if cut <= r[0] < since]
    try:
        got = inat(since)
        # created_d1 non è in UTC: le osservazioni caricate poco dopo la mezzanotte locale del primo giorno cadono il
        # giorno prima in UTC, già contato dal lancio precedente
        obs += [[day, page, slug, n] for (day, page, slug), n in got.items() if day >= since]
        print(f"iNaturalist: {sum(got.values())} osservazioni da collegare caricate dal {since} nelle regioni")
    except requests.RequestException as e:
        # iNaturalist non risponde: restano le righe di prima, anche quelle degli ultimi giorni
        print(f"iNaturalist non risponde ({str(e)[:100]}): le osservazioni restano quelle del lancio precedente")
        obs = [r for r in old.get("obs") or [] if r[0] >= cut]
    obs.sort(key=lambda r: (r[0], r[3], r[1], r[2]), reverse=True)
    write({"updated": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "cs": cs, "obs": obs})
    print(f"OSMCha: {new} changeset nuovi, {len(cs)} negli ultimi {DAYS} giorni")
    news.plugin()


if __name__ == "__main__":
    main()
