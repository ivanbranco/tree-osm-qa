#!/usr/bin/env python3
"""Mappa mondiale di DendrOSM (monumental-trees/): scarica da Overpass tutti gli alberi monumentali
(denotation=natural_monument o monument=tree) del mondo, calcola gli stessi check del tool QA e scrive
data/world/<mappa>.geojson.gz e data/world/index.json (stessa forma di data/index.json).

Ogni albero che cade in una regione del tool QA con dati riceve la proprietà "qa" (lo slug della regione): la
scheda della mappa mondiale mostra allora, se l'albero ha errori, il solo link «vedi nel tool QA».

Uso: python scripts/fetch_world.py [monumental] [--from-regions]   (senza argomenti: tutte le mappe di MAPS)
Con --from-regions non si scarica niente da Overpass: gli alberi delle regioni del tool QA aggiornate dopo la mappa si
prendono dai loro file (l'Action «Update tree data», quindi ogni notte): vedi update_from_regions.
Un aggiornamento di tutto il mondo si segna in data/news.json, per la scheda «Feed» del sito (news.py); quello dalle
regioni no.
I link (image, website, url) non si ricontrollano qui: il check broken_link usa solo la cache dei link del tool QA."""
import datetime
import gzip
import hashlib
import json
import math
import re
import sys
import time
import urllib.parse

import requests

import fetch_trees as ft
import news

WORLD_DIR = ft.DATA / "world"
WORLD_INDEX = WORLD_DIR / "index.json"
BOUNDARIES = ft.DATA / "regions_boundaries.geojson"

# La query si fa a riquadri ({bbox} = sud,ovest,nord,est): in una sola query mondiale (circa 90.000 nodi, novembre
# 2026) Overpass superava il tempo massimo durante la stampa dei risultati ("Query timed out in print").
# Nei riquadri solo il valore esatto denotation=natural_monument, senza ["natural"="tree"]: con quel filtro anche i
# riquadri quasi vuoti superavano i 120 s ("timed out in query"); natural=tree si controlla dopo, in Python. I valori
# multipli (natural_monument;landmark, una manciata di nodi su Taginfo a novembre 2026) arrivano da "multi", una
# query mondiale a parte che esclude il valore esatto. monument=tree vale come denotation=natural_monument (issue #95,
# is_natural_monument di fetch_trees.py): nei riquadri anche il valore esatto monument=tree, nella query "multi" i valori
# multipli (monument=tree;…).
MAPS = {
    "monumental": {
        "name": "Alberi monumentali",
        "query": """[out:json][timeout:300];
(node["denotation"="natural_monument"]({bbox});
 node["monument"="tree"]({bbox}););
out body qt;""",
        "multi": """[out:json][timeout:300];
(node["denotation"~"(^|;)natural_monument(;|$)"]["denotation"!="natural_monument"];
 node["monument"~"(^|;)tree(;|$)"]["monument"!="tree"];);
out body qt;""",
    },
}
# Riquadri: si parte dal mondo e si divide in 4 (come fetch_bbox di fetch_trees.py) finché un riquadro ha al massimo
# TILE_MAX alberi nei dati dell'aggiornamento precedente (al massimo TILE_MAX_DEPTH livelli); un riquadro che non
# risponde si divide ancora, al massimo TILE_EXTRA_DEPTH livelli in più (Overpass risponde 504 anche quando è solo
# sovraccarico: così le richieste non si moltiplicano). Senza dati precedenti si parte dai 4 quadranti del mondo.
TILE_MAX = 15000           # con i dati di novembre 2026: 22 riquadri
TILE_MAX_DEPTH = 9
TILE_EXTRA_DEPTH = 2
TILE_HTTP_TIMEOUT = 360    # secondi di attesa della risposta (la query ha [timeout:300])


# Sfoltimento per zoom: sotto FULL_Z la pagina mostra solo alcuni alberi, uno per zona. Per ogni zoom z < FULL_Z il
# mondo si divide in celle di CELL_PX pixel (tile da 512 px, come MapLibre) e in ogni cella si sceglie un albero
# (rank: prima quelli con una foto, poi il più grande); "mz" = il primo zoom in cui un albero è scelto. Le celle di uno
# zoom contengono esattamente quattro celle dello zoom dopo, quindi un albero visibile a uno zoom resta visibile
# avvicinandosi. Gli alberi con mz vanno anche nel file ridotto <mappa>.low.geojson.gz, l'unico usato sotto FULL_Z
# (nelle viste Circonferenza e Altezza .low-circ e .low-height, con mzc e mzh: vedi LOW_FILES).
FULL_Z = 7
CELL_PX = 48
# errori che rendono inaffidabili le misure: quegli alberi contano come senza misura nella scelta
BAD_CIRC = {"circumference", "circumference_species", "diameter_unit", "circ_diam_mismatch", "number_invalid",
            "comma", "too_slender", "too_slender_species", "too_stocky"}
BAD_HEIGHT = {"height", "height_species", "min_height", "number_invalid", "comma", "too_slender", "too_slender_species", "too_stocky"}


COMMONS_IN_URL = ("commons.wikimedia.org/wiki/", "commons.m.wikimedia.org/wiki/", "upload.wikimedia.org/wikipedia/commons/")


def has_photo(p):
    """Vero se l'albero ha una foto che la scheda mostra (photoShown in index.html): wikimedia_commons, panoramax o
    una foto di Panoramax annotata sul nodo (pano_a), image:fotoshi o fotoshi, image con un file di Commons (File:… o un link), immagine dell'elemento Wikidata, foto di
    iNaturalist con inat_lic in INAT_SHOWN (aperta o non commerciale, issue #133). Non image con l'indirizzo di un
    altro sito (licenza sconosciuta) né le foto di iNaturalist ND o con tutti i diritti riservati."""
    image = str(p.get("image", ""))
    return bool(p.get("wikimedia_commons") or p.get("panoramax") or p.get("pano_a") or ft.fotoshi_tag(p)[0] or p.get("wd_img")
                or image.startswith("File:") or any(s in image for s in COMMONS_IN_URL)
                or p.get("inat_lic") in ft.INAT_SHOWN)


def sizes(p):
    """(circonferenza, altezza) in metri, 0 se manca o non è affidabile: circonferenza misurata (o dal diametro, non
    stimata), altezza leggibile, senza gli errori di BAD_CIRC e BAD_HEIGHT."""
    issues = set(p["issues"].strip("|").split("|"))
    circ = 2 * math.pi * p["tr"] if p.get("tr") and not p.get("tr_est") and not BAD_CIRC & issues else 0
    h = ft.num(p.get("height")) if not BAD_HEIGHT & issues else None
    return circ, h if h and h > 0 else 0


def rank(p):
    """Chiave di scelta (più grande = prima): con una foto prima di tutto (la mappa a zoom bassi mostra soprattutto
    alberi con la foto), poi circonferenza misurata (o dal diametro), altezza, nome o wikidata, infine l'id più basso
    (ordine fisso tra un aggiornamento e l'altro)."""
    circ, h = sizes(p)
    return (has_photo(p), circ, h, bool(p.get("name") or p.get("wikidata")), -p["id"])


# Viste Circonferenza e Altezza della mappa (issue #49): "cv" e "hv" = circonferenza e altezza affidabili (sizes), che la
# pagina colora dal più piccolo al più grande della finestra; "mzc" e "mzh" come "mz", ma in ogni cella vince il tronco
# più grosso (poi il più alto) o l'albero più alto (poi il più grosso); la foto conta solo dopo le misure
def rank_circ(p):
    circ, h = sizes(p)
    return (circ, h, has_photo(p), bool(p.get("name") or p.get("wikidata")), -p["id"])


def rank_height(p):
    circ, h = sizes(p)
    return (h, circ, has_photo(p), bool(p.get("name") or p.get("wikidata")), -p["id"])


MZ_KEYS = (("mz", rank), ("mzc", rank_circ), ("mzh", rank_height))
# file ridotti, uno per scelta: <mappa>.low (viste Alberi e Foto), .low-circ e .low-height (gli alberi con quella chiave)
LOW_FILES = (("mz", "low"), ("mzc", "low-circ"), ("mzh", "low-height"))


def add_min_zoom(fc):
    """Scrive "mz", "mzc", "mzh" negli alberi scelti per gli zoom sotto FULL_Z (e "cv", "hv"); restituisce il numero di
    alberi con almeno uno dei tre."""
    pos = []
    for f in fc["features"]:
        p = f["properties"]
        circ, h = sizes(p)
        if circ:
            p["cv"] = round(circ, 2)
        if h:
            p["hv"] = round(h, 1)
        lon, lat = f["geometry"]["coordinates"]
        lat = max(-85.0, min(85.0, lat))
        x = (lon + 180) / 360
        y = (1 - math.log(math.tan(math.radians(lat)) + 1 / math.cos(math.radians(lat))) / math.pi) / 2
        pos.append((x, y, p))
    for key, rk in MZ_KEYS:
        ranked = [(x, y, rk(p), p) for x, y, p in pos]
        for z in range(FULL_Z):
            n = 512 * 2 ** z / CELL_PX           # celle per lato
            best = {}
            for x, y, r, p in ranked:
                cell = (int(x * n), int(y * n))
                if cell not in best or r > best[cell][0]:
                    best[cell] = (r, p)
            for _, p in best.values():
                p.setdefault(key, z)
    return sum(1 for *_, p in pos if any(k in p for k, _ in MZ_KEYS))


# Alberi dell'elenco MASAF (scripts/masaf_trees.json, da update_masaf.py) non ancora su OpenStreetMap: la mappa dei
# monumentali li mostra con il contorno tratteggiato. Un albero dell'elenco è già su OSM se un nodo (in Italia, anche
# non monumentale), una via o una relazione (es. una coppia di glicini mappata come relazione) ha il suo codice in
# ref:masaf. Niente confronto per vicinanza (scelta del 9/12/2026): un albero dell'elenco accanto a un albero OSM senza
# ref:masaf aiuta a riconoscerli e a collegarli.
MASAF_TREES = ft.HERE / "masaf_trees.json"
MASAF_CROWN_R = 5.0       # m (i monumentali OSM senza diameter_crown hanno il raggio di fallbackCrown in index.html)
MASAF_CROWN_R_WIDE = 6.0   # m, per gli alberi iscritti anche per l'ampiezza della chioma (criterio a2.3)
# ref:masaf su vie e relazioni (i dati del tool hanno solo i nodi): una query leggera, solo i tag
MASAF_OTHER_QUERY = """[out:json][timeout:300];
(
  way["ref:masaf"];
  relation["ref:masaf"];
);
out tags;"""


def masaf_codes_other():
    """Codici di ref:masaf su vie e relazioni; insieme vuoto (con un avviso) se Overpass non risponde."""
    data = ft.run_overpass(MASAF_OTHER_QUERY, "ref:masaf su vie e relazioni", False)
    if not data:
        ft.warn("MASAF: Overpass non risponde, i ref:masaf su vie e relazioni non sono stati letti")
        return set()
    return {ft.masaf_code(r) for el in data["elements"] for r in str(el.get("tags", {}).get("ref:masaf", "")).split(";")
            if r.strip()}


# Regione di un albero dell'elenco: l'ultima parte del codice (001/A005/LC/03) è il codice ISTAT della regione; il
# Trentino-Alto Adige è diviso nelle due province autonome (21 Bolzano, 22 Trento). Slug come in regions.json.
MASAF_REGIONS = {"01": "piemonte", "02": "valle-d-aosta", "03": "lombardia", "05": "veneto", "06": "friuli-venezia-giulia",
                 "07": "liguria", "08": "emilia-romagna", "09": "toscana", "10": "umbria", "11": "marche", "12": "lazio",
                 "13": "abruzzo", "14": "molise", "15": "campania", "16": "puglia", "17": "basilicata", "18": "calabria",
                 "19": "sicilia", "20": "sardegna", "21": "trentino-alto-adige", "22": "trentino-alto-adige"}


def masaf_missing(fc):
    """(FeatureCollection degli alberi MASAF non ancora su OSM, alberi iscritti, {slug della regione: [già su OSM,
    iscritti]}), per la mappa e per la scheda Completezza; tutto vuoto se manca scripts/masaf_trees.json."""
    data = ft.load_json(MASAF_TREES)
    if not data.get("trees"):
        return {"type": "FeatureCollection", "features": []}, 0, {}
    codes = masaf_codes_other()
    print(f"MASAF: {len(codes)} codici su vie e relazioni")
    italy = [r["slug"] for r in ft.REGIONS if r.get("group") == "Italia"]
    for slug in italy:                     # ref:masaf anche sugli alberi non monumentali
        path = ft.OUT_DIR / f"{slug}.geojson.gz"
        if path.exists():
            for f in json.loads(gzip.decompress(path.read_bytes()))["features"]:
                codes.update(ft.masaf_code(r) for r in str(f["properties"].get("ref:masaf", "")).split(";") if r.strip())
    for f in fc["features"]:
        codes.update(ft.masaf_code(r) for r in str(f["properties"].get("ref:masaf", "")).split(";") if r.strip())
    feats, regions = [], {}
    for t in data["trees"]:
        on_osm = ft.masaf_code(t["c"]) in codes
        if slug := MASAF_REGIONS.get(t["c"].rsplit("/", 1)[-1]):
            r = regions.setdefault(slug, [0, 0])
            r[0] += on_osm
            r[1] += 1
        if on_osm:
            continue
        props = {"masaf": t["c"], **{k: t[k] for k in ("v", "co", "pr", "lo", "t") if k in t},
                 "cr": ",".join(t.get("cr", []))}
        # chioma: 6 m di raggio se l'albero è iscritto anche per l'ampiezza della chioma (criterio a2.3)
        props.update(drawing_props(t.get("s", ""), t.get("g", ""), t.get("h"), t.get("ci"),
                                   MASAF_CROWN_R_WIDE if "a2.3" in t.get("cr", []) else MASAF_CROWN_R))
        feats.append({"type": "Feature", "properties": props,
                      "geometry": {"type": "Point", "coordinates": [t["lon"], t["lat"]]}})
    print(f"MASAF: {len(data['trees'])} alberi iscritti, {len(feats)} non ancora su OSM")
    return {"type": "FeatureCollection", "features": feats}, len(data["trees"]), regions


def drawing_props(species, genus, h, ci, crr):
    """Proprietà per la scheda e il disegno di un albero non su OSM (elenco MASAF, Wikidata), come gli alberi OSM:
    "sp_full" la specie senza l'autore (es. "Wisteria sinensis (Sims) Sweet" -> "Wisteria sinensis"), con i ranghi
    infraspecifici (subsp., var.) come species_without_author di fetch_trees.py; "species" solo genere ed epiteto;
    "genus"; "h" e "ci" (m); "lt" e "lc" tipo e ciclo delle foglie stimati dalle liste della wiki (specie, o genere),
    per colore e forma della chioma (issue #17); "crr" il raggio della chioma; "tr" il raggio del tronco dalla
    circonferenza, o stimato dall'altezza con i rapporti della specie ("tr_est", sizes di fetch_trees.py)."""
    words = (species or "").split()
    sp = " ".join(words[:2]) if len(words) > 1 and words[1][:1].islower() else ""
    genus = genus or (words[0] if words and words[0][:1].isupper() else "")
    props = {"crr": crr}
    if genus:
        props["genus"] = genus
    if full := ft.species_without_author(species or "") or species:
        props["sp_full"] = full
    if sp:
        props["species"] = sp
    if h:
        props["h"] = h
    if ci:
        props["ci"] = ci
    est = {"species": sp, "genus": genus}
    if lt := ft.leaf_type_estimate(est):
        props["lt"] = lt
    if lc := ft.leaf_cycle_estimate(est):
        props["lc"] = lc
    _, circ, circ_est = ft.sizes({**est, "denotation": "natural_monument", **({"height": str(h)} if h else {}),
                                  **({"circumference": str(ci)} if ci else {})})
    if circ:
        props["tr"] = round(circ / (2 * math.pi), 3)
        if circ_est:
            props["tr_est"] = True
    return props


# Elementi di Wikidata istanza diretta (P31) di «pianta monumentale» (Q811534) con coordinate (P625) che nessun albero
# OSM ha in wikidata=*: la mappa dei monumentali li mostra come gli alberi MASAF non su OSM (stessa icona). Le
# sottoclassi (alberi commemorativi, della luna…) no. Si tolgono gli elementi di un albero che non c'è più (P576
# «data di scioglimento», P582 «data di fine»), quelli che indicano già un nodo con P11693 «OpenStreetMap node ID»
# (sulla mappa sarebbero un doppione; il check wikidata_links_node chiede di aggiungere wikidata al nodo) e quelli con
# un codice dell'elenco MASAF (P528 con il catalogo MASAF_CATALOG di fetch_trees.py): vale l'albero MASAF, e se è già
# su OSM il check wikidata_masaf chiede di aggiungere wikidata. Niente confronto per vicinanza (scelta del 9/12/2026).
# Alberi OSM con wikidata: tutti quelli di WD_OSM_QUERY (tutto il mondo, solo i tag), più quelli dei dati del sito
# (mappa e regioni del tool QA) se Overpass non risponde. Nella scheda i dati si mostrano solo da leggere: niente
# «Sistema con JOSM» con i valori di Wikidata.
# Proprietà: "wd" QID, "n" etichetta (mul, altrimenti in una lingua ufficiale della nazione dell'albero, poi l'inglese,
# poi la prima in ordine di lingua), "n_<lingua>"
# l'etichetta nelle lingue di NAME_LANGS se è diversa, "img" il file di Commons (P18), più quelle di drawing_props: specie
# da P10241 «individuo del taxon» (nome scientifico P225), altezza P2048 e circonferenza P2547 «perimetro» in metri.
WD_OSM_QUERY = """[out:json][timeout:300];
nwr["natural"~"^(tree|tree_row|tree_group|tree_stump)$"]["wikidata"];
out tags;"""
WD_MON = "wdt:P31 wd:Q811534"
WD_MAX_H, WD_MAX_CI = 130, 40   # m: oltre, la misura su Wikidata non si usa (unità sbagliata o altro)


def wd_rows(sparql, label):
    """Righe di una query a Wikidata (ft.wdqs), con due tentativi in più se si interrompe; nessuno se Wikidata è in
    pausa dopo troppe query non riuscite (ft.wdqs_paused)."""
    for attempt in range(3):
        try:
            return ft.wdqs(sparql)
        except Exception as e:
            if attempt == 2 or ft.wdqs_paused():
                raise
            print(f" Wikidata ({label}): {str(e)[:120]}, riprovo tra 30 s", flush=True)
            time.sleep(30)


def osm_wikidata_qids(fc):
    """QID di wikidata=* degli alberi OSM (WD_OSM_QUERY); se Overpass non risponde, quelli dei dati del sito."""
    qs = set()
    add = lambda v: qs.update(q.strip() for q in str(v or "").split(";") if re.fullmatch(r"Q\d+", q.strip()))
    data = ft.run_overpass(WD_OSM_QUERY, "alberi con wikidata", False)
    if data:
        for el in data["elements"]:
            add(el.get("tags", {}).get("wikidata"))
        return qs
    ft.warn("Wikidata: Overpass non risponde, confronto con i soli alberi dei dati del sito")
    for f in fc["features"]:
        add(f["properties"].get("wikidata"))
    for slug in ft.load_json(ft.INDEX, "regions"):
        path = ft.OUT_DIR / f"{slug}.geojson.gz"
        if path.exists():
            for f in json.loads(gzip.decompress(path.read_bytes()))["features"]:
                add(f["properties"].get("wikidata"))
    return qs


def wikidata_missing(fc):
    """FeatureCollection degli elementi Wikidata di alberi monumentali non collegati da OSM; None se Wikidata non
    risponde (resta il file precedente)."""
    qid = lambda b, v="item": b[v]["value"].rsplit("/", 1)[-1]
    try:
        coords = wd_rows(f"SELECT ?item ?c WHERE {{ ?item {WD_MON} ; wdt:P625 ?c }}", "coordinate")
        skip = {qid(b) for b in wd_rows(f"SELECT DISTINCT ?item WHERE {{ ?item {WD_MON} . {{ ?item wdt:P576 [] }} "
                                        "UNION { ?item wdt:P582 [] } UNION { ?item wdt:P11693 [] } }", "esclusi")}
        skip |= {q for q, _ in ft.masaf_wikidata_rows()}
        labels = wd_rows(f"SELECT ?item ?l WHERE {{ ?item {WD_MON} ; rdfs:label ?l }}", "etichette")
        # lingue ufficiali (P37, codice P424) della nazione (P17), per scegliere l'etichetta locale
        # (in due query: con il percorso intero Wikidata interrompe la risposta)
        country = wd_rows(f"SELECT ?item ?c WHERE {{ ?item {WD_MON} ; wdt:P17 ?c }}", "nazioni")
        cs = " ".join(sorted({"wd:" + qid(b, "c") for b in country}))
        codes = {}
        for b in wd_rows(f"SELECT ?c ?code WHERE {{ VALUES ?c {{ {cs} }} ?c wdt:P37/wdt:P424 ?code }}", "lingue"):
            codes.setdefault(qid(b, "c"), set()).add(b["code"]["value"])
        local = [(qid(b), code) for b in country for code in codes.get(qid(b, "c"), ())]
        imgs = wd_rows(f"SELECT ?item ?img WHERE {{ ?item {WD_MON} ; wdt:P18 ?img }}", "immagini")
        taxa = wd_rows(f"SELECT ?item ?n WHERE {{ ?item {WD_MON} ; wdt:P10241 ?t . ?t wdt:P225 ?n }}", "specie")
        meas = {k: wd_rows(f"SELECT ?item ?v WHERE {{ ?item {WD_MON} ; p:{p}/psn:{p}/wikibase:quantityAmount ?v }}", k)
                for k, p in (("h", "P2048"), ("ci", "P2547"))}
    except Exception as e:
        ft.warn(f"Wikidata non risponde ({str(e)[:150]}): restano gli alberi di Wikidata letti prima")
        return None
    linked = osm_wikidata_qids(fc)
    items = {}
    for b in coords:
        q = qid(b)
        if q in skip or q in linked or q in items:
            continue
        if m := ft.POINT.match(b["c"]["value"]):
            items[q] = {"pos": [round(float(m.group(1)), 6), round(float(m.group(2)), 6)], "names": {}}
    for b in labels:
        if it := items.get(qid(b)):
            it["names"][b["l"].get("xml:lang", "")] = b["l"]["value"]
    for q, code in local:
        if it := items.get(q):
            it.setdefault("local", set()).add(code)
    for b in imgs:
        if (it := items.get(qid(b))) and "img" not in it:
            it["img"] = urllib.parse.unquote(b["img"]["value"].rsplit("/", 1)[-1]).replace("_", " ")
    for b in taxa:
        if (it := items.get(qid(b))) and "sp" not in it:
            it["sp"] = b["n"]["value"]
    for k, rows in meas.items():
        top = WD_MAX_H if k == "h" else WD_MAX_CI
        for b in rows:
            try:
                v = float(b["v"]["value"])
            except ValueError:
                continue
            if (it := items.get(qid(b))) and k not in it and 0 < v <= top:
                it[k] = round(v, 2)
    feats = []
    for q, it in sorted(items.items(), key=lambda x: int(x[0][1:])):
        names = it["names"]
        loc = it.get("local", set())
        langs = sorted(names, key=lambda lg: (lg != "mul", lg not in loc, lg != "en", lg))
        props = {"wd": q}
        if langs:
            props["n"] = names[langs[0]]
            props.update({f"n_{lg}": names[lg] for lg in ft.NAME_LANGS if names.get(lg, props["n"]) != props["n"]})
        if it.get("img"):
            props["img"] = it["img"]
        props.update(drawing_props(it.get("sp", ""), "", it.get("h"), it.get("ci"), MASAF_CROWN_R))
        feats.append({"type": "Feature", "properties": props, "geometry": {"type": "Point", "coordinates": it["pos"]}})
    print(f"Wikidata: {len(coords)} alberi monumentali con coordinate, {len(skip)} esclusi (non più esistenti, con "
          f"P11693 o un codice MASAF), {len(feats)} non collegati da OSM", flush=True)
    return {"type": "FeatureCollection", "features": feats}


# Alberi monumentali secondo altre fonti ma senza denotation=natural_monument su OSM (issue #13): quelli che nel tool
# QA hanno il check monument_denotation (ref:masaf, ref:rami, ref:CRFOP, ref:gid, ref:usop, monumentaltrees.com, heritage:operator, P9704 o Q811534
# o tutela P1435 su Wikidata; wikidata_heritage è il vecchio codice della tutela, nei dati non ancora aggiornati). Si prendono dai dati delle regioni del tool QA, già
# controllati, e sulla mappa si disegnano come monumentali; "imp" = 1, e la scheda spiega da dove viene la monumentalità
# (mon_src, wd_her_*).
# Si aggiungono, solo in Italia, gli alberi con il consiglio hint_ms (circonferenza almeno pari alla soglia MASAF della
# specie, senza denotation=natural_monument/landmark né ref:masaf): la scheda lo dice con una nota a parte. Non quelli
# con un errore sulla circonferenza (BAD_CIRC), perché la misura non è affidabile.
IMPLICIT_CHECKS = ("|monument_denotation|", "|wikidata_heritage|")
# Membri di un insieme omogeneo MASAF (proprietà "mg" dei dati delle regioni italiane, vedi MASAF_GROUPS in
# fetch_trees.py): si prendono anche loro dalle regioni del tool QA e sulla mappa sono monumentali come gli altri, senza
# "imp" (la scheda li spiega con la riga del gruppo, non con la nota delle altre fonti), anche quando hanno un ref:masaf
# loro senza natural_monument. A quelli che hanno già denotation=natural_monument (arrivati dalla query) si aggiunge solo
# "mg". Quelli monumentali solo per il gruppo (group_only) non contano nel confronto per vicinanza con l'elenco MASAF
# (masaf_missing) né nella divisione in riquadri (plan_tiles).


def group_only(p):
    """Vero per un membro di un insieme omogeneo MASAF senza denotation=natural_monument (né monument=tree)."""
    return bool(p.get("mg")) and not ft.is_natural_monument(p)


def other_sources(p):
    """Vero se l'albero è monumentale per altre fonti (IMPLICIT_CHECKS), non solo per la soglia MASAF."""
    return any(c in p.get("issues", "") for c in IMPLICIT_CHECKS)


def region_monuments(slug):
    """Alberi della mappa (non ceppi) dal file di una regione del tool QA: (con denotation=natural_monument o
    monument=tree, monumentali solo per altre fonti o per la soglia MASAF (con "imp"), membri di insiemi omogenei MASAF
    (anche con natural_monument), QID di wikidata=* e codici di ref:masaf di tutti gli alberi e ceppi). Tutti con "qa"."""
    own, implicit, members, qids, codes = [], [], [], set(), set()
    for f in json.loads(gzip.decompress((ft.OUT_DIR / f"{slug}.geojson.gz").read_bytes()))["features"]:
        p = f["properties"]
        if v := p.get("wikidata"):
            qids.update(q.strip() for q in str(v).split(";") if re.fullmatch(r"Q\d+", q.strip()))
        if v := p.get("ref:masaf"):
            codes.update(ft.masaf_code(r) for r in str(v).split(";") if r.strip())
        if p.get("stump"):
            continue
        if p.get("mg"):
            p["qa"] = slug
            members.append(f)
            continue
        # monument=tree ha l'errore monument_denotation (anche senza altre fonti), ma vale come natural_monument
        # (issue #95): tra gli impliciti sarebbe un doppione
        if ft.is_natural_monument(p):
            p["qa"] = slug
            own.append(f)
            continue
        if p.get("hint_ms") and BAD_CIRC & set(p.get("issues", "").strip("|").split("|")):
            del p["hint_ms"]                   # circonferenza non affidabile: niente nota sulla soglia
        if other_sources(p) or p.get("hint_ms"):
            p["imp"], p["qa"] = 1, slug
            implicit.append(f)
    return own, implicit, members, qids, codes


def implicit_monuments():
    """Feature degli alberi monumentali solo per altre fonti o per la soglia MASAF, dalle regioni del tool QA con dati
    (con "qa" e "imp"), e dei membri di insiemi omogenei MASAF (con "qa"): (feature, {id: feature dei membri})."""
    feats, members = [], {}
    for slug in ft.load_json(ft.INDEX, "regions"):
        if (ft.OUT_DIR / f"{slug}.geojson.gz").exists():
            _, implicit, group, _, _ = region_monuments(slug)
            feats += implicit
            members.update((f["properties"]["id"], f) for f in group)
    return feats, members


def in_ring(x, y, ring):
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def in_geometry(x, y, g):
    polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
    return any(in_ring(x, y, p[0]) and not any(in_ring(x, y, h) for h in p[1:]) for p in polys)


def qa_regions():
    """[(slug, bbox, geometria)] delle regioni del tool QA con dati (confini da regions_boundaries.geojson)."""
    idx = ft.load_json(ft.INDEX, "regions")
    out = []
    for f in ft.load_json(BOUNDARIES).get("features", []):
        slug = f["properties"].get("key")
        if slug in idx:
            pts = [c for c in _coords(f["geometry"]["coordinates"])]
            xs, ys = [c[0] for c in pts], [c[1] for c in pts]
            out.append((slug, (min(xs), min(ys), max(xs), max(ys)), f["geometry"]))
    return out


def _coords(c):
    if isinstance(c[0], (int, float)):
        yield c
    else:
        for x in c:
            yield from _coords(x)


def region_of(x, y, regions):
    for slug, (w, s, e, n), g in regions:
        if w <= x <= e and s <= y <= n and in_geometry(x, y, g):
            return slug
    return None


WORLD_BBOX = (-90.0, -180.0, 90.0, 180.0)   # sud, ovest, nord, est


def split4(b):
    s, w, n, e = b
    ms, mw = (s + n) / 2, (w + e) / 2
    return [(s, w, ms, mw), (s, mw, ms, e), (ms, w, n, mw), (ms, mw, n, e)]


def plan_tiles(key):
    """[(bbox, livello)] da scaricare: divisione del mondo in base agli alberi dell'aggiornamento precedente (solo
    quelli della query, senza i monumentali impliciti "imp"); i riquadri senza alberi restano, per quelli nuovi."""
    path = WORLD_DIR / f"{key}.geojson.gz"
    pts = []
    if path.exists():
        pts = [f["geometry"]["coordinates"] for f in json.loads(gzip.decompress(path.read_bytes()))["features"]
               if not f["properties"].get("imp") and not group_only(f["properties"])]
    if not pts:
        return [(t, 1) for t in split4(WORLD_BBOX)]

    def rec(b, pts, depth):
        if len(pts) <= TILE_MAX or depth >= TILE_MAX_DEPTH:
            return [(b, depth)]
        out = []
        for t in split4(b):
            s, w, n, e = t
            out += rec(t, [p for p in pts if w <= p[0] <= e and s <= p[1] <= n], depth + 1)
        return out
    return rec(WORLD_BBOX, pts, 0)


def fetch_tile(key, query, b, depth, max_depth):
    """Elementi di un riquadro; se non risponde lo divide in 4 (fino a max_depth). None se una parte manca."""
    bbox = bbox_str(b)
    data = ft.run_overpass(query.replace("{bbox}", bbox), f"{key} {bbox}", depth < max_depth,
                           http_timeout=TILE_HTTP_TIMEOUT)
    if data is not None:
        return data["elements"]
    if depth >= max_depth:
        return None
    print(f" -> divido il riquadro {bbox} in 4 (livello {depth + 1})", flush=True)
    out = []
    for t in split4(b):
        part = fetch_tile(key, query, t, depth + 1, max_depth)
        if part is None:
            return None      # meglio i dati precedenti che dati incompleti
        out += part
        time.sleep(3)
    return out


def bbox_str(b):
    return ",".join(f"{round(x, 6):g}" for x in b)


def fetch_map(key, spec):
    """{"elements": [...]} degli alberi (natural=tree) di tutti i riquadri e della query "multi", senza doppioni sui
    bordi; None se un riquadro non risponde. Se non risponde "multi" si continua con un avviso."""
    tiles = plan_tiles(key)
    print(f"{key}: {len(tiles)} riquadri", flush=True)
    merged = {}
    for i, (b, depth) in enumerate(tiles, 1):
        part = fetch_tile(key, spec["query"], b, depth, depth + TILE_EXTRA_DEPTH)
        if part is None:
            return None
        for el in part:
            merged[(el["type"], el["id"])] = el
        print(f" riquadro {i}/{len(tiles)}: {len(part)} elementi", flush=True)
        time.sleep(3)
    if spec.get("multi"):
        data = ft.run_overpass(spec["multi"], f"{key} valori multipli", False, http_timeout=TILE_HTTP_TIMEOUT)
        if data is None:
            ft.warn(f"{key}: Overpass non risponde, mancano gli alberi con denotation a valori multipli")
        for el in data["elements"] if data else []:
            merged[(el["type"], el["id"])] = el
    trees = [el for el in merged.values() if el.get("tags", {}).get("natural") == "tree"]
    print(f"{key}: {len(merged)} elementi, {len(trees)} con natural=tree", flush=True)
    return {"elements": trees}


# Vista Foto della mappa (issue #131): per ogni albero con una foto che la scheda mostra (has_photo) "phn" = numero di
# foto che la galleria della scheda mostra (galStatic e galMore in index.html): i file di
# Commons dei tag (wikimedia_commons=File:…, image con un file o un link di Commons), le immagini (P18) e le vedute
# invernali (P5252) degli elementi di wikidata=* che non sono taxon, panoramax, le foto di Panoramax annotate sul
# nodo (pano_a) e Fotoshi, tutti i file delle categorie
# di Commons (wikimedia_commons=Category:… e quelle degli elementi Wikidata: P373 e il collegamento a Commons; al
# massimo tre, come la galleria) senza contare due volte i file già contati, e le foto aperte o non commerciali
# (INAT_SHOWN, issue #133) delle osservazioni di iNaturalist (ref:inaturalist.org, e quelle collegate se sono piante). Non image con
# l'indirizzo di un altro sito né Google Foto: licenza sconosciuta.
# "phf" = primo file della categoria, per la miniatura degli alberi che hanno solo la categoria.
# Cache in data/photo_counts.json: "wd:Q…" {"c": [categorie], "f": [file]}, "cat:Category:…" {"n": file, "f1": primo
# file}, "file:<nome>" {"c": [categorie]}, "inat:<id>" {"s": foto con licenza di INAT_SHOWN, "p": pianta}; ognuna con "d"
# (data). Si rilegge dopo
# PHOTO_RECHECK_DAYS giorni più uno scarto fisso per voce (così non scadono tutte lo stesso giorno); il numero di file
# delle categorie ("n") a ogni aggiornamento, per il Feed. La prima volta
# sono circa 400 richieste (~10 minuti); se un servizio non risponde restano i dati in cache.
PHOTO_CACHE = ft.DATA / "photo_counts.json"
PHOTO_RECHECK_DAYS = 30
PHOTO_PAUSE = 0.5          # s tra due richieste a Wikidata o Commons
GAL_CATS = 3               # categorie per albero, come la galleria
COMMONS_PAGE = re.compile(r"^https?://commons\.(?:m\.)?wikimedia\.org/wiki/[^/:?#]+:([^?#]+)", re.I)
COMMONS_UPLOAD = re.compile(r"^https?://upload\.wikimedia\.org/wikipedia/commons/(?:thumb/)?[0-9a-f]/[0-9a-f]{2}/([^/?#]+)", re.I)


def commons_title(name):
    """Nome di un file o di una categoria come lo scrive Commons: caratteri codificati (%22) decodificati, spazi al posto
    di _, prima lettera maiuscola."""
    name = " ".join(urllib.parse.unquote(str(name)).replace("_", " ").split())
    return name[:1].upper() + name[1:]


def photo_counts(features, ask=None):
    """Scrive phn (e phf) negli alberi con foto di features; aggiorna e salva PHOTO_CACHE; dà le righe del Feed
    (photo_seasons). ask: id degli alberi per cui chiedere dati a Wikidata, Commons e iNaturalist (None = tutti); per
    gli altri vale la cache."""
    cache = ft.load_json(PHOTO_CACHE)
    today = datetime.date.today()

    def fresh(k):
        v = cache.get(k)
        if not v:
            return False
        extra = int(hashlib.md5(k.encode()).hexdigest(), 16) % 15
        return (today - datetime.date.fromisoformat(v["d"])).days < PHOTO_RECHECK_DAYS + extra

    def get(url, params):
        time.sleep(PHOTO_PAUSE)
        r = requests.get(url, headers=ft.HEADERS, timeout=60, params={**params, "format": "json"})
        r.raise_for_status()
        return r.json()

    trees = [f["properties"] for f in features if has_photo(f["properties"])]
    asked = trees if ask is None else [p for p in trees if p["id"] in ask]
    qid_list = lambda p: [q.strip() for q in str(p.get("wikidata", "")).split(";") if re.fullmatch(r"Q\d+", q.strip())]
    ids = lambda v: [x.strip() for x in str(v or "").split(";") if x.strip().isdigit()]
    d = today.isoformat()
    # Wikidata: categorie e immagini degli elementi
    todo = sorted({q for p in asked for q in qid_list(p) if not fresh("wd:" + q)})
    try:
        for i in range(0, len(todo), 50):
            r = get("https://www.wikidata.org/w/api.php", {"action": "wbgetentities", "ids": "|".join(todo[i:i + 50]),
                                                          "props": "claims|sitelinks", "sitefilter": "commonswiki"})
            for q, e in (r.get("entities") or {}).items():
                c = e.get("claims") or {}
                val = lambda k: [x["mainsnak"]["datavalue"]["value"] for x in c.get(k, []) if x.get("mainsnak", {}).get("datavalue")]
                if c.get("P225") or any(isinstance(x, dict) and x.get("id") == "Q16521" for x in val("P31")):
                    cache["wd:" + q] = {"c": [], "f": [], "d": d}   # taxon: la galleria lo salta
                    continue
                cats = ["Category:" + commons_title(x) for x in val("P373")]
                cw = (e.get("sitelinks") or {}).get("commonswiki", {}).get("title", "")
                if cw.startswith("Category:"):
                    cats.append("Category:" + commons_title(cw[9:]))
                cache["wd:" + q] = {"c": list(dict.fromkeys(cats)), "f": [commons_title(x) for x in val("P18") + val("P5252")], "d": d}
    except Exception as e:
        ft.warn(f"Wikidata non risponde ({str(e)[:150]}): numero di foto dalla cache")
    # foto di ogni albero già note dai tag e da Wikidata
    static, cats_of = {}, {}
    for p in trees:
        files, other = set(), set()
        c = str(p.get("wikimedia_commons", ""))
        if c.startswith("File:"):
            files.add(commons_title(c[5:]))
        for u in str(p.get("image", "")).split(";"):
            u = urllib.parse.unquote(u.strip())
            m = COMMONS_PAGE.match(u) or COMMONS_UPLOAD.match(u) or re.match(r"^File:(.+)$", u)
            if m and re.search(r"\.[a-z0-9]{2,5}$", m.group(1).strip(), re.I):
                files.add(commons_title(m.group(1)))
        cats = [commons_title(c)] if c.startswith("Category:") else []
        for q in qid_list(p):
            w = cache.get("wd:" + q, {})
            cats += w.get("c", [])
            files.update(w.get("f", []))
        for k in ("wd_img", "wd_img_w"):
            if p.get(k):
                files.add(commons_title(p[k]))
        other.update("p:" + x for x in ft.panoramax_ids(p) + str(p.get("pano_a") or "").split(";") if x)
        if ft.fotoshi_tag(p)[0]:
            other.add("fs")
        static[p["id"]] = (files, other)
        cats_of[p["id"]] = list(dict.fromkeys(cats))[:GAL_CATS]
    inat_shown = lambda p: p.get("inat_img") and p.get("inat_lic") in ft.INAT_SHOWN

    def has_thumb(p):
        """Vero se la foto della scheda viene prima della categoria (imageInfo in index.html): un file di Commons,
        Panoramax, Fotoshi o iNaturalist con una licenza di INAT_SHOWN. Non le foto a 360° di Panoramax e di Commons
        (pano360, c360): vengono dopo la categoria (issue #138)."""
        files, other = static[p["id"]]
        s360 = {"p:" + x for x in str(p.get("pano360") or "").split(";") if x}
        c360 = {commons_title(x) for x in str(p.get("c360") or "").split(";") if x}
        return bool(files - c360 or other - s360 or inat_shown(p))
    # Commons: numero di file delle categorie, categorie dei file già contati (per non contarli due volte), primo file
    # delle categorie degli alberi che hanno solo quelle. Il numero di file si rilegge a ogni aggiornamento, non solo
    # dopo PHOTO_RECHECK_DAYS (circa 75 richieste da 50 categorie): una categoria con file nuovi si rilegge per le date
    # (photo_seasons), così una foto caricata da poco arriva nel Feed al primo aggiornamento della mappa
    try:
        todo = sorted({c for p in asked for c in cats_of[p["id"]]})
        for batch in ft.title_batches(todo):
            r = get(ft.COMMONS_API, {"action": "query", "prop": "categoryinfo", "titles": "|".join(batch), "formatversion": 2})
            q = r.get("query") or {}
            back = {n["to"]: n["from"] for n in q.get("normalized", [])}
            for pg in q.get("pages", []):
                old = cache.get("cat:" + back.get(pg["title"], pg["title"]), {})
                cache["cat:" + back.get(pg["title"], pg["title"])] = {**old, "n": (pg.get("categoryinfo") or {}).get("files", 0), "d": d}
        todo = sorted({f for p in asked if cats_of[p["id"]] for f in static[p["id"]][0] if not fresh("file:" + f)})
        for batch in ft.title_batches(["File:" + f for f in todo]):
            cont = {}
            while True:
                r = get(ft.COMMONS_API, {"action": "query", "prop": "categories", "cllimit": "max", "titles": "|".join(batch),
                                         "formatversion": 2, **cont})
                q = r.get("query") or {}
                back = {n["to"]: n["from"] for n in q.get("normalized", [])}
                for pg in q.get("pages", []):
                    k = "file:" + back.get(pg["title"], pg["title"])[5:]
                    if cache.get(k, {}).get("d") != d:
                        cache[k] = {"c": [], "d": d}
                    cache[k]["c"] += [c["title"] for c in pg.get("categories", [])]
                if not r.get("continue"):
                    break
                cont = r["continue"]
        for p in asked:
            if has_thumb(p):
                continue
            for c in cats_of[p["id"]]:
                v = cache.get("cat:" + c, {})
                if v.get("n") and "f1" not in v:
                    r = get(ft.COMMONS_API, {"action": "query", "list": "categorymembers", "cmtype": "file", "cmlimit": 1,
                                             "cmtitle": c, "formatversion": 2})
                    m = (r.get("query") or {}).get("categorymembers", [])
                    v["f1"] = m[0]["title"][5:] if m else ""
    except Exception as e:
        ft.warn(f"Commons non risponde ({str(e)[:150]}): numero di foto dalla cache")
    # iNaturalist: foto delle osservazioni con una licenza di INAT_SHOWN ("s"; le voci scritte prima, senza "s", si
    # rileggono: avevano "n", tutte le foto, o "o", solo quelle aperte)
    try:
        todo = sorted({i for p in asked for i in ids(p.get("ref:inaturalist.org")) + ids(p.get("inat_x"))
                       if not fresh("inat:" + i) or "s" not in cache["inat:" + i]})
        for i in range(0, len(todo), 30):
            part = todo[i:i + 30]
            r = requests.get("https://api.inaturalist.org/v1/observations", headers=ft.HEADERS, timeout=60,
                             params={"id": ",".join(part), "per_page": len(part)})
            time.sleep(ft.INAT_PAUSE)
            r.raise_for_status()
            for o in r.json().get("results", []):
                cache["inat:" + str(o["id"])] = {"s": sum(1 for ph in o.get("photos") or [] if ph.get("license_code") in ft.INAT_SHOWN and ph.get("url")),
                                                 "p": (o.get("taxon") or {}).get("iconic_taxon_name") == "Plantae", "d": d}
            for x in part:   # osservazioni cancellate o nascoste: nessuna foto
                if "s" not in cache.get("inat:" + x, {}) or cache["inat:" + x]["d"] != d:
                    cache["inat:" + x] = {"s": 0, "p": False, "d": d}
    except Exception as e:
        ft.warn(f"iNaturalist non risponde ({str(e)[:150]}): numero di foto dalla cache")
    feed = photo_seasons(features, trees, asked, static, cats_of, cache, get, ids)
    PHOTO_CACHE.write_text(json.dumps(cache, indent=0, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    # numero di foto e primo file della categoria
    for p in trees:
        files, other = static[p["id"]]
        cats = cats_of[p["id"]]
        n = len(files) + len(other) + sum(cache.get("cat:" + c, {}).get("n", 0) for c in cats)
        n -= sum(1 for f in files if set(cache.get("file:" + f, {}).get("c", [])) & set(cats))
        tag, linked = ids(p.get("ref:inaturalist.org")), ids(p.get("inat_x"))
        known = False
        for i in dict.fromkeys(tag + linked):
            v = cache.get("inat:" + i)
            if v and "s" in v:
                known = True
                if i in tag or v["p"]:
                    n += v["s"]
        if inat_shown(p) and not known:
            n += 1
        p["phn"] = max(n, 1)
        if not has_thumb(p):
            f1 = next((cache.get("cat:" + c, {}).get("f1") for c in cats if cache.get("cat:" + c, {}).get("f1")), None)
            if f1:
                p["phf"] = f1
    print(f"numero di foto: {len(trees)} alberi con foto, {sum(p['phn'] for p in trees)} foto in tutto", flush=True)
    return feed


# Riga «Foto in <stagione>» della scheda Completezza (solo mappa dei monumentali): per ogni albero con foto fuori dai
# tropici "pq0"…"pq3" = giorno di scatto più recente (AAAA-MM-GG) delle sue foto in ogni trimestre meteorologico
# (0 dicembre–febbraio, 1 marzo–maggio, 2 giugno–agosto, 3 settembre–novembre: la pagina dà il nome della stagione
# secondo l'emisfero); "pqt" = 1 per gli alberi tra i tropici (|lat| < TROPIC_LAT), dove le stagioni non si contano.
# Contano solo le foto con il giorno di scatto: per i file di Commons DateTimeOriginal (photo_day, niente data di
# caricamento), per iNaturalist il giorno dell'osservazione, per Panoramax e Fotoshi quello delle loro cache.
# Foto: le stesse di phn (file dei tag e di Wikidata, file delle categorie, Panoramax, Fotoshi, iNaturalist).
# Cache in PHOTO_CACHE: "dt:<file>" {"t": giorno o ""} per i file dei tag e di Wikidata (se url_status.json non ha già
# il giorno), per sempre; nelle voci "cat:…" "t" = giorni di scatto dei file della categoria, senza doppioni, "tm" =
# {"AAAA-MM": [giorno, file]} il file scattato più di recente in ogni mese (per il Feed, qui sotto) e "tn" = numero di
# file quando sono stati letti: si rileggono quando "n" cambia o manca "tm". La prima volta sono circa 3.600
# richieste: al massimo SEASON_REQ_MAX per aggiornamento, le altre categorie al prossimo.
# Feed della mappa (scheda Feed della pagina, file <mappa>.feed.json in WORLD_DIR): per ogni albero con foto, anche tra
# i tropici, e per ogni mese la foto scattata più di recente, come riga [giorno, id dell'albero, fonte, foto]: fonti
# come in data/feed.json ("c" file di Commons, "x" Panoramax, "f" Fotoshi, "i" iNaturalist con il file della prima
# foto dell'osservazione con una licenza che la pagina mostra, INAT_SHOWN); stesso giorno: la fonte che viene prima in
# FEED_KINDS. Le righe degli ultimi ft.FEED_DAYS giorni hanno anche l'autore della foto (feed_authors), per «Fotografi
# di <mese>». Righe dalla più recente. Le foto delle categorie senza "tm" (lette prima che ci fosse) mancano finché la
# categoria non si rilegge.
SEASON_REQ_MAX = 1200
SEASON_KEYS = ("pq0", "pq1", "pq2", "pq3")
FEED_KINDS = "cxfi"


def season_slot(day):
    """Trimestre meteorologico (0–3, vedi sopra) del giorno AAAA-MM-GG."""
    return int(day[5:7]) % 12 // 3


def photo_seasons(features, trees, asked, static, cats_of, cache, get, ids):
    """Scrive pq0…pq3 e pqt (vedi sopra), aggiorna nella cache le date dei file e delle categorie degli alberi di asked
    e dà le righe del Feed (vedi sopra) di tutti."""
    tropic = {f["properties"]["id"] for f in features if abs(f["geometry"]["coordinates"][1]) < ft.TROPIC_LAT}
    for f in features:
        if f["properties"]["id"] in tropic:
            f["properties"]["pqt"] = 1
    known = lambda f: "t" in ft.URL_STATUS.get("geo:File:" + f, {})
    budget = SEASON_REQ_MAX
    try:
        todo = sorted({f for p in asked for f in static[p["id"]][0] if not known(f) and "dt:" + f not in cache})
        for batch in ft.title_batches(["File:" + f for f in todo]):
            if budget <= 0:
                break
            budget -= 1
            r = get(ft.COMMONS_API, {"action": "query", "prop": "imageinfo", "iiprop": "extmetadata",
                                     "iiextmetadatafilter": "DateTimeOriginal", "uselang": "en", "titles": "|".join(batch),
                                     "formatversion": 2})
            q = r.get("query") or {}
            back = {n["to"]: n["from"] for n in q.get("normalized", [])}
            for pg in q.get("pages", []):
                meta = ((pg.get("imageinfo") or [{}])[0].get("extmetadata") or {}).get("DateTimeOriginal") or {}
                cache["dt:" + back.get(pg["title"], pg["title"])[5:]] = {"t": ft.photo_day(meta.get("value"))}
            for f in batch:   # file che Commons non ha restituito
                cache.setdefault("dt:" + f[5:], {"t": ""})
        todo = sorted({c for p in asked for c in cats_of[p["id"]]
                       if (v := cache.get("cat:" + c, {})).get("n") and (v.get("tn") != v["n"] or "tm" not in v)})
        left = 0
        for c in todo:
            v = cache["cat:" + c]
            if budget < -(-v["n"] // 50):
                left += 1
                continue
            days, months, cont = set(), {}, {}
            while True:
                budget -= 1
                r = get(ft.COMMONS_API, {"action": "query", "generator": "categorymembers", "gcmtitle": c, "gcmtype": "file",
                                         "gcmlimit": 50, "prop": "imageinfo", "iiprop": "extmetadata",
                                         "iiextmetadatafilter": "DateTimeOriginal", "uselang": "en", "formatversion": 2, **cont})
                for pg in (r.get("query") or {}).get("pages", []):
                    meta = ((pg.get("imageinfo") or [{}])[0].get("extmetadata") or {}).get("DateTimeOriginal") or {}
                    if d := ft.photo_day(meta.get("value")):
                        days.add(d)
                        last = (d, pg["title"][5:])
                        if last > tuple(months.get(d[:7], ("", ""))):
                            months[d[:7]] = list(last)
                if not r.get("continue"):
                    break
                cont = r["continue"]
            v["t"], v["tn"], v["tm"] = sorted(days), v["n"], dict(sorted(months.items()))
        if left:
            print(f"stagioni delle foto: {left} categorie di Commons rimandate al prossimo aggiornamento", flush=True)
    except Exception as e:
        ft.warn(f"Commons non risponde ({str(e)[:150]}): stagioni delle foto dalla cache")
    n, rows, today = 0, [], datetime.date.today().isoformat()
    obs = ft.INAT.get("obs", {})
    day_ok = lambda d: re.fullmatch(r"\d{4}-\d\d-\d\d", d) is not None and d <= today
    for p in trees:
        files, other = static[p["id"]]
        # (giorno, fonte, foto) delle foto con la foto nota; days: i giorni per le stagioni, anche dei file delle
        # categorie senza "tm" e delle osservazioni senza una foto mostrabile
        photos = [(ft.URL_STATUS["geo:File:" + f]["t"] if known(f) else cache.get("dt:" + f, {}).get("t", ""), "c", f) for f in files]
        days = [d for d, _, _ in photos]
        for c in cats_of[p["id"]]:
            v = cache.get("cat:" + c, {})
            days += v.get("t", [])
            photos += [(d, "c", f) for d, f in (v.get("tm") or {}).values()]
        pano = [(ft.panoramax_day(x[2:]), "x", x[2:]) for x in other if x.startswith("p:")]
        photos += pano
        days += [d for d, _, _ in pano]
        if "fs" in other:
            fid = ft.fotoshi_tag(p)[1]
            photos.append((str((ft.FOTOSHI.get(fid) or {}).get("c") or ""), "f", fid))
            days.append(photos[-1][0])
        tag = ids(p.get("ref:inaturalist.org"))
        for i in dict.fromkeys(tag + ids(p.get("inat_x"))):
            v = cache.get("inat:" + i) or {}
            if v.get("s") and (i in tag or v.get("p")):
                rec = obs.get(i, {})
                o, nc = rec.get("o"), rec.get("n")
                img = o[0] if o else nc[0] if nc and len(nc) > 1 and nc[1] in ft.INAT_SHOWN else ""
                days.append(str(rec.get("od") or ""))
                if img:
                    photos.append((days[-1], "i", img))
        if p["id"] not in tropic:
            best = {}
            for d in days:
                if re.fullmatch(r"\d{4}-\d\d-\d\d", d[:10]):
                    s = season_slot(d[:10])
                    best[s] = max(best.get(s, ""), d[:10])
            for s, d in best.items():
                p[SEASON_KEYS[s]] = d
            n += bool(best)
        # Feed: per mese la foto più recente; stesso giorno, la fonte che viene prima in FEED_KINDS
        month = {}
        for d, k, pid in photos:
            d = str(d or "")[:10]
            if pid and day_ok(d):
                key = (d, -FEED_KINDS.index(k), str(pid))
                if key > month.get(d[:7], ("",)):
                    month[d[:7]] = key
        rows += [[d, p["id"], FEED_KINDS[-k], pid] for d, k, pid in month.values()]
    rows.sort(key=lambda r: (r[0], -r[1]), reverse=True)   # dalla più recente; stesso giorno, per id
    print(f"stagioni delle foto: {n} alberi fuori dai tropici con foto datate, su {len(trees)} con foto; "
          f"Feed: {len(rows)} foto (una per albero e mese)", flush=True)
    return rows


def feed_authors(rows, old):
    """Aggiunge l'autore (ft.photo_authors) alle righe del Feed degli ultimi FEED_DAYS giorni; old: le righe del file di
    prima, con gli autori già letti. L'osservazione di una foto di iNaturalist è quella che ce l'ha nella cache."""
    cut = (ft.utc_today() - datetime.timedelta(days=ft.FEED_DAYS)).isoformat()
    recent = [r for r in rows if r[0] >= cut]
    known = {(r[2], r[3]): r[4] for r in old if len(r) > 4 and r[4] is not None}
    obs = {rec[k][0]: i for i, rec in ft.INAT.get("obs", {}).items() for k in ("o", "n") if rec.get(k)}
    names = ft.photo_authors([(k, pid, obs.get(pid)) for _, _, k, pid in recent], known)
    for r in recent:
        r.append(names.get((r[2], r[3])))


def write_map(key, fc, feed, day):
    """Scrive i file della mappa: tutti gli alberi, i file ridotti e il Feed (day: il suo "d"); dà lo sha1 dei dati."""
    n_low = add_min_zoom(fc)
    raw = json.dumps(fc, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    ft.write_gz(WORLD_DIR / f"{key}.geojson.gz", raw)
    # un file ridotto per scelta (LOW_FILES): la pagina scarica solo quello della vista aperta
    for mz_key, suffix in LOW_FILES:
        low = {"type": "FeatureCollection", "features": [f for f in fc["features"] if mz_key in f["properties"]]}
        low_path = WORLD_DIR / f"{key}.{suffix}.geojson.gz"
        ft.write_gz(low_path, json.dumps(low, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
        print(f"{key}: {len(low['features'])} alberi visibili sotto zoom {FULL_Z} ({mz_key}) -> {low_path} "
              f"({low_path.stat().st_size / 1e3:.0f} KB)")
    print(f"{key}: {n_low} alberi in almeno un file ridotto")
    # Feed della scheda Feed (vedi FEED_KINDS): "d" = giorno dell'aggiornamento («foto fino al» della pagina)
    feed_path = WORLD_DIR / f"{key}.feed.json"
    feed_authors(feed, ft.load_json(feed_path).get("p") or [])
    feed_path.write_text(json.dumps({"d": day, "p": feed}, separators=(",", ":"), ensure_ascii=False) + "\n",
                         encoding="utf-8")
    print(f"{key}: {len(feed)} foto nel Feed -> {feed_path} ({feed_path.stat().st_size / 1e3:.0f} KB)")
    return hashlib.sha1(raw).hexdigest()


def update_map(key, index):
    """Aggiornamento completo: tutto il mondo da Overpass."""
    spec = MAPS[key]
    print(f"== {spec['name']}", flush=True)
    data = fetch_map(key, spec)
    if not data:
        ft.warn(f"{key}: Overpass non ha risposto, mantengo i dati precedenti")
        return False
    nodes = sum(1 for el in data["elements"] if el.get("type") == "node")
    prev = index.get(key, {}).get("count")
    if prev and nodes < prev * ft.MIN_KEEP_RATIO:
        ft.warn(f"{key}: solo {nodes} alberi contro {prev} dell'ultimo aggiornamento: mantengo i dati precedenti")
        return False
    # check su Wikidata, foto e voci di Wikipedia nella scheda; niente valori: servono solo ai consigli del tool QA
    ft.update_wikidata_cache(data["elements"], values=False)
    ft.update_fotoshi_cache(data["elements"])
    ft.update_panoramax_cache(data["elements"])   # foto a 360° di Panoramax e di Commons, che la scheda mostra
    ft.pano_world(data["elements"])             # foto di Panoramax annotate sugli alberi (al massimo una volta a settimana)
    ft.update_commons360_cache(data["elements"])  # solo se non ce ne sono altre (issue #138)
    ft.update_gphotos_cache(data["elements"])   # foto di Google Foto in image=*, per la scheda
    ft.update_inat_cache(data["elements"])      # osservazioni e foto di iNaturalist, per la scheda
    # accesso dell'area (riga «Accesso» della scheda) dal calcolo locale con --access, di tutte le regioni insieme
    ft.AREA_ACCESS = {k: v for rec in ft.load_json(ft.AREA_ACCESS_FILE).values() for k, v in ft.load_area_access(rec).items()}
    fc = ft.build(data)
    regions = qa_regions()
    for f in fc["features"]:
        slug = region_of(*f["geometry"]["coordinates"], regions)
        if slug:
            f["properties"]["qa"] = slug
    implicit, members = implicit_monuments() if key == "monumental" else ([], {})
    # un albero che ha ricevuto natural_monument dopo l'aggiornamento della sua regione arriva già dalla query
    ids = {f["properties"]["id"] for f in fc["features"]}
    implicit = [f for f in implicit if f["properties"]["id"] not in ids]
    n_ms = sum(not other_sources(f["properties"]) for f in implicit)
    for f in fc["features"]:                   # membri con natural_monument: solo le righe del gruppo
        if m := members.pop(f["properties"]["id"], None):
            f["properties"]["mg"] = m["properties"]["mg"]
    groups = sorted(members.values(), key=lambda f: f["properties"]["id"])
    fc["features"] += implicit + groups
    print(f"{key}: {len(implicit)} alberi monumentali solo per altre fonti (dalle regioni del tool QA), "
          f"{n_ms} dei quali solo per la soglia MASAF; {len(groups)} solo come membri di un insieme omogeneo MASAF")
    ft.save_species_names("world/" + key, fc["features"])   # nomi comuni delle specie (data/species-names/)
    feed = photo_counts(fc["features"])        # numero di foto (phn) per la vista Foto, righe del Feed
    sha1 = write_map(key, fc, feed, datetime.date.today().isoformat())
    # alberi dell'elenco MASAF non ancora su OSM, e conteggi per la scheda Completezza
    masaf, masaf_total, masaf_regions = masaf_missing(fc) if key == "monumental" else (None, 0, {})
    if masaf is not None:
        ft.write_gz(WORLD_DIR / "masaf.geojson.gz", json.dumps(masaf, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    # alberi monumentali di Wikidata non collegati da OSM (None se Wikidata non risponde: resta il file precedente)
    wd = wikidata_missing(fc) if key == "monumental" else None
    if wd is not None:
        ft.write_gz(WORLD_DIR / "wikidata.geojson.gz", json.dumps(wd, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    errors = sum(1 for f in fc["features"] if f["properties"]["issues"] != "|")
    old_wd = index.get(key, {}).get("wikidata")
    # senza "regions_updated": le regioni aggiornate dopo ce le rimette update_from_regions
    index[key] = {"name": spec["name"], "count": len(fc["features"]), "errors": errors,
                  "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "sha1": sha1}
    index[key]["implicit"] = len(implicit)
    index[key]["masaf_size"] = n_ms
    if masaf is not None:
        index[key]["masaf"] = len(masaf["features"])
        index[key]["masaf_total"] = masaf_total        # alberi iscritti; masaf_regions: {slug: [già su OSM, iscritti]}
        index[key]["masaf_regions"] = masaf_regions
        index[key]["masaf_version"] = ft.load_json(MASAF_TREES).get("version", "")
    if wd is not None or old_wd is not None:   # alberi di Wikidata non su OSM (il numero di prima se non risponde)
        index[key]["wikidata"] = len(wd["features"]) if wd is not None else old_wd
    path = WORLD_DIR / f"{key}.geojson.gz"
    print(f"{key}: {len(fc['features'])} alberi ({sum(1 for f in fc['features'] if 'qa' in f['properties'])} "
          f"nelle regioni del tool QA) -> {path} ({path.stat().st_size / 1e6:.1f} MB)")
    news.add(news.DATA, map=len(fc["features"]) - (prev or len(fc["features"])))
    return True


# Aggiornamento dai file delle regioni (--from-regions): lo lancia «Update tree data» dopo aver scaricato le regioni,
# quindi ogni notte, senza chiedere niente a Overpass. Per ogni regione del tool QA aggiornata dopo la mappa
# (newer_regions) gli alberi si prendono dal suo file, con i check già fatti lì, e prendono il posto di quelli che la
# mappa aveva in quella regione ("qa"); gli altri restano com'erano. Si rifanno per tutti la scelta sotto FULL_Z e i
# conteggi; le foto si chiedono solo per gli alberi sostituiti (photo_counts, ask), quindi il giorno del Feed ("d")
# resta quello dell'ultimo aggiornamento che le ha chieste per tutti. Degli alberi MASAF e di Wikidata non su OSM si
# tolgono quelli che ora un albero di quelle regioni collega; quelli da aggiungere (un nodo cancellato, un elemento
# nuovo) aspettano l'aggiornamento completo, come gli alberi fuori dalle regioni. Nell'indice "updated" resta la data
# dell'ultimo aggiornamento completo; "regions_updated" = {slug: {"updated": data dei dati, "bbox": [ovest, sud, est,
# nord]}} le regioni aggiornate dopo (la pagina mostra la data della zona inquadrata), e un aggiornamento completo lo
# svuota.
# I confini di regions_boundaries.geojson, da cui viene "qa" nell'aggiornamento completo, sono semplificati: un albero
# vicino al confine può avere la regione sbagliata (71 su 74.457 con i dati del 21/12/2026, al massimo a 260 m). Un albero
# che manca nel file della sua regione quindi si toglie solo se è a più di BORDER_M dal confine; altrimenti resta,
# senza "qa", fino all'aggiornamento completo o a quello della regione che lo ha.
BORDER_M = 700             # m: semplificazione dei confini (0,005°, circa 550 m) più l'arrotondamento a 0,001°
MAP_SKIP = ("ts", "elev")  # proprietà delle regioni che la mappa non usa: con tutte e due il file pesa il 10% in più


def newer_regions(entry, regions):
    """({slug: data} delle regioni il cui file è cambiato dopo la mappa, {slug: data} di quelle scaricate dopo ma senza
    modifiche). entry: voce della mappa nell'indice; regions: data/index.json. Le Action dei dati sono in coda, una
    per volta: un file scritto dopo la mappa viene da uno scaricamento successivo. La data è quella dei dati."""
    changed, same = {}, {}
    for slug, r in regions.items():
        seen = max(entry.get("updated", ""), (entry.get("regions_updated") or {}).get(slug, {}).get("updated", ""))
        when = max(r.get("updated", ""), r.get("osm_base", ""))
        if r.get("updated", "") > seen:
            changed[slug] = when
        elif when > seen:
            same[slug] = when
    return changed, same


def border_distance(x, y, g):
    """Distanza in metri di un punto dal confine (contorni esterni e buchi) di una geometria."""
    kx, ky = 111320 * math.cos(math.radians(y)), 111320
    best = math.inf
    for poly in [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]:
        for ring in poly:
            pts = [((c[0] - x) * kx, (c[1] - y) * ky) for c in ring]
            for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                dx, dy = bx - ax, by - ay
                n = dx * dx + dy * dy
                t = max(0.0, min(1.0, -(ax * dx + ay * dy) / n)) if n else 0.0
                best = min(best, math.hypot(ax + t * dx, ay + t * dy))
    return best


def drop_linked(name, linked):
    """Toglie dal file name di WORLD_DIR (alberi MASAF o Wikidata non su OSM) quelli per cui linked(proprietà) è vero;
    dà (proprietà dei tolti, quanti ne restano), ([], None) se il file non c'è."""
    path = WORLD_DIR / name
    if not path.exists():
        return [], None
    fc = json.loads(gzip.decompress(path.read_bytes()))
    gone = [f["properties"] for f in fc["features"] if linked(f["properties"])]
    if gone:
        fc["features"] = [f for f in fc["features"] if not linked(f["properties"])]
        ft.write_gz(path, json.dumps(fc, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    return gone, len(fc["features"])


def merge_regions(old, slugs, geoms):
    """Alberi della mappa con le regioni slugs rifatte dai loro file: ({"features": …}, id degli alberi presi dai file,
    QID e codici MASAF degli alberi di quelle regioni). old: la mappa com'era; geoms: {slug: confine}. L'ordine è quello
    dell'aggiornamento completo: alberi della query per id, impliciti per regione, membri di insiemi omogenei per id."""
    own, implicit, groups, qids, codes = [], [], [], set(), set()
    for slug in slugs:
        mon, imp, members, q, c = region_monuments(slug)
        for f in mon + [m for m in members if not group_only(m["properties"])]:
            for k in MAP_SKIP:
                f["properties"].pop(k, None)
            own.append(f)
        implicit += imp
        groups += [m for m in members if group_only(m["properties"])]
        qids |= q
        codes |= c
    ids = {f["properties"]["id"] for f in own + implicit + groups}
    gone = 0
    for f in old["features"]:
        p = f["properties"]
        if p["id"] in ids:
            continue
        if (slug := p.get("qa")) in geoms:
            if p.get("imp") or group_only(p) or border_distance(*f["geometry"]["coordinates"], geoms[slug]) > BORDER_M:
                gone += 1
                continue
            del p["qa"]
        for k, _ in MZ_KEYS:   # si rifanno sull'insieme (add_min_zoom)
            p.pop(k, None)
        (implicit if p.get("imp") else groups if group_only(p) else own).append(f)
    print(f"{len(ids)} alberi dai file di {len(slugs)} regioni, {gone} tolti perché non ci sono più")
    by_id = lambda f: f["properties"]["id"]
    feats = (sorted(own, key=by_id) + sorted(implicit, key=lambda f: (f["properties"]["qa"], by_id(f)))
             + sorted(groups, key=by_id))
    return {**old, "features": feats}, ids, qids, codes


def update_from_regions(key, index):
    path, entry = WORLD_DIR / f"{key}.geojson.gz", dict(index.get(key) or {})
    if not path.exists() or not entry.get("updated"):
        ft.warn(f"{key}: manca {path}, serve prima un aggiornamento completo")
        return False
    boxes = {slug: (b, g) for slug, b, g in qa_regions()}
    changed, same = newer_regions(entry, ft.load_json(ft.INDEX, "regions"))
    slugs = sorted(s for s in changed if s in boxes and (ft.OUT_DIR / f"{s}.geojson.gz").exists())
    dates = {s: d for s, d in {**same, **{s: changed[s] for s in slugs}}.items() if s in boxes}
    print(f"== {MAPS[key]['name']} dai file delle regioni: "
          + (", ".join(slugs) if slugs else "nessuna regione cambiata dopo la mappa"), flush=True)
    if slugs:
        fc, ids, qids, codes = merge_regions(json.loads(gzip.decompress(path.read_bytes())), slugs,
                                             {s: boxes[s][1] for s in slugs})
        ft.save_species_names("world/" + key, fc["features"])
        feed = photo_counts(fc["features"], ids)
        day = ft.load_json(WORLD_DIR / f"{key}.feed.json").get("d") or entry["updated"][:10]
        entry["sha1"] = write_map(key, fc, feed, day)
        props = [f["properties"] for f in fc["features"]]
        implicit = [p for p in props if p.get("imp")]
        entry.update(count=len(props), errors=sum(p["issues"] != "|" for p in props), implicit=len(implicit),
                     masaf_size=sum(not other_sources(p) for p in implicit))
        found, left = drop_linked("masaf.geojson.gz", lambda p: ft.masaf_code(p["masaf"]) in codes)
        if left is not None:
            entry["masaf"] = left
            for p in found:   # [già su OSM, iscritti] della sua regione (masaf_missing)
                if r := (entry.get("masaf_regions") or {}).get(MASAF_REGIONS.get(p["masaf"].rsplit("/", 1)[-1])):
                    r[0] += 1
        linked, left = drop_linked("wikidata.geojson.gz", lambda p: p["wd"] in qids)
        if left is not None:
            entry["wikidata"] = left
        print(f"{key}: {len(props)} alberi; ora su OSM {len(found)} alberi MASAF e {len(linked)} di Wikidata")
    if dates:
        done = {**(entry.get("regions_updated") or {}),
                **{s: {"updated": d, "bbox": [round(x, 4) for x in boxes[s][0]]} for s, d in dates.items()}}
        entry["regions_updated"] = dict(sorted(done.items()))
    index[key] = entry
    return True


def main(argv):
    from_regions = "--from-regions" in argv
    keys = [a for a in argv if a and a != "--from-regions"] or list(MAPS)
    unknown = [k for k in keys if k not in MAPS]
    if unknown:
        sys.exit(f"Mappa sconosciuta: {', '.join(unknown)}. Disponibili: {', '.join(MAPS)}")
    index = ft.load_json(WORLD_INDEX, "regions")
    ok = True
    for key in keys:
        ok &= update_from_regions(key, index) if from_regions else update_map(key, index)
        WORLD_DIR.mkdir(parents=True, exist_ok=True)
        WORLD_INDEX.write_text(json.dumps({"regions": index}, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                               encoding="utf-8")
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1:])
