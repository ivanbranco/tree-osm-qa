"""Candidati di Fotoshi (issue #21): alberi fotografati su Fotoshi che non sono su OSM.

Fotoshi pubblica un elenco con chiave (FOTOSHI_DENDROSM_URL, token nel segreto FOTOSHI_DENDROSM_TOKEN dell'Action
«Update tree data»), già diviso per regione e senza gli alberi che hanno un albero OSM entro 15 m. Da qui si scrive
data/fotoshi-candidates/<regione>.geojson.gz, il livello dei candidati nella mappa. Si tolgono i candidati che un
albero OSM collega già (tag di Fotoshi in data/fotoshi-references/, scritti da fetch_trees.py a ogni aggiornamento
di una regione) e si aggiungono la foto e il suo credito (autore e licenza, da photo_metadata dello stesso elenco,
tenuti nella cache di fetch_trees.py). I candidati con la foto scattata negli ultimi 30 giorni vanno anche in
data/feed.json ("fc"), per le foto del Feed. fetch_snapshot serve anche a fetch_trees.py, per le foto degli alberi OSM.
Se qualcosa non va, il passo dell'Action fallisce e restano i file di prima.
"""
import datetime
import gzip
import hashlib
import json
import math
import os
import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import requests

ROOT = Path(__file__).resolve().parents[1]
MAX_BYTES = 5 * 1024 * 1024    # risposta di Fotoshi più grande: si ferma
# tag che collegano un albero OSM a Fotoshi: il luogo (l'id del candidato) e la foto
PLACE_KEYS = ("fotoshi:feature", "fotoshi:place", "ref:fotoshi")
PHOTO_KEYS = ("fotoshi:photo", "image:fotoshi", "fotoshi")   # come FOTOSHI_KEYS in fetch_trees.py
REFERENCE_DIR = ROOT / "data" / "fotoshi-references"
CANDIDATE_DIR = ROOT / "data" / "fotoshi-candidates"
PHOTO_ID = re.compile(r"^[A-Za-z0-9_-]{10,}$")              # come FOTOSHI_ID in fetch_trees.py


def photo_hash(oid):
    """Le foto si confrontano per hash: l'elenco di Fotoshi dà solo l'hash delle foto di ogni candidato."""
    return hashlib.sha256(oid.encode()).hexdigest()


def save_osm_references(slug, nodes):
    """Scrive data/fotoshi-references/<regione>.json con i luoghi e le foto di Fotoshi collegati dagli alberi OSM
    della regione (anche più valori separati da ;). Lo chiama fetch_trees.py a ogni aggiornamento della regione."""
    refs = {"fids": set(), "photo_hashes": set()}
    for node in nodes:
        tags = node.get("tags", {})
        if tags.get("natural") != "tree":
            continue
        for key in PLACE_KEYS:
            refs["fids"].update(v.strip() for v in tags.get(key, "").split(";") if v.strip())
        for key in PHOTO_KEYS:
            refs["photo_hashes"].update(photo_hash(v.strip()) for v in tags.get(key, "").split(";") if v.strip())
    REFERENCE_DIR.mkdir(exist_ok=True)
    target = REFERENCE_DIR / f"{slug}.json"
    data = json.dumps({key: sorted(values) for key, values in refs.items()}, separators=(",", ":")) + "\n"
    if target.exists() and target.read_text(encoding="utf-8") == data:
        return
    temp = target.with_suffix(".tmp")
    temp.write_text(data, encoding="utf-8")
    temp.replace(target)


def load_osm_references(slug):
    """(luoghi, hash delle foto) collegati dagli alberi OSM della regione; vuoti se la regione non è ancora stata
    aggiornata con questo script."""
    path = REFERENCE_DIR / f"{slug}.json"
    if not path.exists():
        return set(), set()
    refs = json.loads(path.read_text(encoding="utf-8"))
    return set(refs["fids"]), set(refs["photo_hashes"])


def validate_feature(feature):
    """Controlla un candidato dell'elenco di Fotoshi: solo i campi attesi, un punto valido e il link al loro editor."""
    fid = feature["id"]
    if set(feature) != {"type", "id", "geometry", "properties"} or feature["type"] != "Feature":
        raise ValueError("Unexpected feature fields")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", fid):
        raise ValueError("Invalid Fotoshi place ID")
    geometry = feature["geometry"]
    lon, lat = geometry["coordinates"]
    if (set(geometry) != {"type", "coordinates"} or geometry["type"] != "Point"
            or any(type(value) not in (int, float) or not math.isfinite(value) for value in (lon, lat))
            or not -180 <= lon <= 180 or not -90 <= lat <= 90):
        raise ValueError("Invalid subject point")
    properties = feature["properties"]
    if set(properties) != {"review_url"}:
        raise ValueError("Unexpected candidate properties")
    url = urlsplit(properties["review_url"])
    if (url.scheme != "https" or url.netloc != "osm.fotoshi.com" or url.path != "/" or url.query
            or parse_qs(url.fragment).get("fotoshi_place") != [fid]):
        raise ValueError("Invalid Fotoshi review link")


def candidate_photo(feature):
    """Id della foto del candidato, dal link all'editor (…&photo=fotoshi/<id>&…), o None."""
    value = (parse_qs(urlsplit(feature["properties"]["review_url"]).fragment).get("photo") or [""])[0]
    pid = value.removeprefix("fotoshi/")
    return pid if value.startswith("fotoshi/") and PHOTO_ID.match(pid) else None


def prepare(snapshot, slugs, new=frozenset()):
    """{regione: [candidati]} dall'elenco di Fotoshi, senza quelli già collegati da un albero OSM di una regione
    qualsiasi (un albero può essere stato aggiunto oltre il confine). L'elenco deve avere tutte le regioni, tranne
    quelle nuove (new: senza un file dei candidati), che Fotoshi aggiunge al suo elenco solo dopo il primo
    aggiornamento: restano senza candidati. Le regioni dell'elenco che non sono in data/index.json (tolte) non
    contano."""
    if snapshot["version"] != 1 or snapshot["license"] != "ODbL-1.0":
        raise ValueError("Unsupported snapshot schema or licence")
    regions = {k: v for k, v in snapshot["regions"].items() if k in slugs}
    if missing := slugs - set(regions) - set(new):
        raise ValueError(f"Snapshot must explicitly include every indexed region (missing: {', '.join(sorted(missing))})")
    if late := sorted((slugs & set(new)) - set(regions)):
        print(f"Candidati Fotoshi: regioni nuove non ancora nell'elenco di Fotoshi: {', '.join(late)}")
    photo_refs = snapshot["photo_ref_hashes"]
    matched_fids, matched_photos = set(), set()
    for slug in slugs:
        fids, photos = load_osm_references(slug)
        matched_fids.update(fids)
        matched_photos.update(photos)
    outputs = {}
    for slug, features in regions.items():
        if not re.fullmatch(r"[a-z0-9-]+", slug) or not isinstance(features, list):
            raise ValueError("Invalid region entry")
        seen, remaining = set(), []
        for feature in features:
            validate_feature(feature)
            fid = feature["id"]
            if fid in seen:
                raise ValueError("Duplicate candidate ID")
            seen.add(fid)
            hashes = photo_refs[fid]
            if not isinstance(hashes, list) or not all(isinstance(v, str) and re.fullmatch(r"[a-f0-9]{64}", v) for v in hashes):
                raise ValueError("Invalid photo reference hashes")
            if fid not in matched_fids and not matched_photos.intersection(hashes):
                remaining.append(feature)
        outputs[slug] = sorted(remaining, key=lambda f: f["id"])
    return outputs


def add_photos(outputs, credits):
    """Aggiunge ai candidati la foto (photo) con autore e licenza (fs_author, fs_license, come per gli alberi OSM).
    credits: {id della foto: {"author": …, "license": …}}. Senza autore la foto non si mostra (la licenza lo chiede)."""
    for features in outputs.values():
        for feature in features:
            pid = candidate_photo(feature)
            credit = credits.get(pid) or {} if pid else {}
            if credit.get("author"):
                feature["properties"].update({"photo": pid, "fs_author": credit["author"],
                                              "fs_license": credit.get("license", "")})


def feed_rows(features, credits, cut, limit):
    """Righe "fc" di data/feed.json per una regione (vedi FEED_FILE in fetch_trees.py): i candidati con la foto (solo
    quelle mostrate, con l'autore: add_photos) scattata dal giorno cut in poi, [giorno di scatto, id del luogo, lon,
    lat, id della foto], le più recenti per prime, al massimo limit. Senza giorno di scatto noto il candidato non c'è."""
    rows = []
    for feature in features:
        pid = feature["properties"].get("photo")
        day = (credits.get(pid) or {}).get("c") or "" if pid else ""
        if day and day >= cut:
            lon, lat = feature["geometry"]["coordinates"]
            rows.append([day, feature["id"], round(lon, 6), round(lat, 6), pid])
    return sorted(rows, reverse=True)[:limit]


def save_feed(outputs, ft):
    """Scrive in data/feed.json le righe "fc" delle regioni dell'elenco (feed_rows); quelle senza candidati recenti
    perdono le loro. Le altre righe del file le scrive fetch_trees.py a ogni aggiornamento della regione."""
    cut = (ft.utc_today() - datetime.timedelta(days=ft.FEED_DAYS)).isoformat()
    feed = ft.load_json(ft.FEED_FILE)
    for slug, features in outputs.items():
        if rows := feed_rows(features, ft.FOTOSHI, cut, ft.FEED_PHOTOS_MAX):
            feed.setdefault(slug, {})["fc"] = rows
        elif slug in feed:
            feed[slug].pop("fc", None)
            if not feed[slug]:
                del feed[slug]
    ft.write_records(feed, ft.FEED_FILE)


def encode(features):
    return gzip.compress((json.dumps({"type": "FeatureCollection", "features": features},
                                     separators=(",", ":"), ensure_ascii=False) + "\n").encode("utf-8"), mtime=0)


def fetch_snapshot(photo_ids=None):
    """L'elenco di Fotoshi (FOTOSHI_DENDROSM_URL, con il token). Con photo_ids (POST) ha anche photo_metadata: autore,
    licenza e giorno di scatto di quelle foto, per fetch_trees.update_fotoshi_cache. ValueError oltre MAX_BYTES o se
    non è un elenco della versione 1 con licenza ODbL."""
    endpoint = os.environ["FOTOSHI_DENDROSM_URL"]
    url = urlsplit(endpoint)
    if url.scheme != "https" or url.netloc != "api.fotoshi.com" or url.query or url.fragment:
        raise ValueError("Expected a Fotoshi HTTPS API endpoint")
    headers = {"Authorization": f"Bearer {os.environ['FOTOSHI_DENDROSM_TOKEN']}",
               "User-Agent": "DendrOSM refresh (github.com/ivanbranco/tree-osm-qa)"}
    # niente reindirizzamenti: il token va solo ad api.fotoshi.com
    kwargs = dict(headers=headers, timeout=(10, 60), stream=True, allow_redirects=False)
    request = (requests.get(endpoint, **kwargs) if photo_ids is None
               else requests.post(endpoint, json={"photo_ids": photo_ids}, **kwargs))
    with request as response:
        if response.status_code != 200:
            raise RuntimeError(f"Fotoshi snapshot request failed ({response.status_code})")
        payload = bytearray()
        for chunk in response.iter_content(65536):
            payload.extend(chunk)
            if len(payload) > MAX_BYTES:
                raise ValueError("Fotoshi snapshot exceeds size limit")
    snapshot = json.loads(payload)
    if (not isinstance(snapshot, dict) or snapshot.get("version") != 1
            or snapshot.get("license") != "ODbL-1.0"):
        raise ValueError("Unsupported snapshot schema or licence")
    return snapshot


def main():
    snapshot = fetch_snapshot()
    slugs = set(json.loads((ROOT / "data" / "index.json").read_text(encoding="utf-8"))["regions"])
    new = {s for s in slugs if not (CANDIDATE_DIR / f"{s}.geojson.gz").exists()}
    outputs = prepare(snapshot, slugs, new)
    # crediti delle foto: da photo_metadata dello stesso elenco, nella cache delle foto degli alberi OSM
    # (data/fotoshi.json, di fetch_trees.py: importato qui e non in cima perché fetch_trees.py importa questo file).
    # Se l'elenco non li ha, i candidati si aggiornano lo stesso, con i crediti già in cache
    import fetch_trees as ft
    photos = {pid for features in outputs.values() for f in features if (pid := candidate_photo(f))}
    try:
        ft.merge_fotoshi_metadata(snapshot, photos)
    except ValueError as e:
        ft.warn(f"Candidati Fotoshi: {e}, crediti delle foto dalla cache")
    add_photos(outputs, ft.FOTOSHI)
    for slug, features in outputs.items():
        data, target = encode(features), CANDIDATE_DIR / f"{slug}.geojson.gz"
        if target.exists() and target.read_bytes() == data:
            continue
        temp = target.with_suffix(".tmp")
        temp.write_bytes(data)
        temp.replace(target)
    for path in CANDIDATE_DIR.glob("*.geojson.gz"):   # regioni tolte da data/index.json
        if path.name.removesuffix(".geojson.gz") not in outputs:
            path.unlink()
    save_feed(outputs, ft)   # foto dei candidati nel Feed del sito, con la cornice tratteggiata
    print(f"Candidati Fotoshi: {sum(map(len, outputs.values()))} in {sum(1 for v in outputs.values() if v)} regioni")


if __name__ == "__main__":
    main()
