#!/usr/bin/env python3
"""Scarica gli alberi OSM (natural=tree e natural=tree_stump) delle regioni di scripts/regions.json via Overpass,
calcola i check QA e scrive data/regions/<regione>.geojson.gz e data/index.json.

Uso: python scripts/fetch_trees.py [all | gruppo | regione ...]   (es. "liguria veneto", "italia", "liguria,bulgaria")
Le regioni (nome, codice ISO, bbox) sono in scripts/regions.json.
"""
import calendar, collections, concurrent.futures, datetime, functools, gzip, hashlib, html, itertools, json, math, os, re, sys, time, unicodedata
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

import requests

from update_fotoshi_candidates import fetch_snapshot as fetch_fotoshi_snapshot, save_osm_references

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"     # nella release «data», non nella storia delle versioni (data_release.py)
QLEVER_DIR = HERE.parent / "qlever"   # calcoli locali con QLever (--isolated, --buildings, --access): fuori dalla
# storia delle versioni, allegati a mano alla release «data»; nelle Action li copia lì data_release.py download
OUT_DIR = DATA / "regions"
INDEX = DATA / "index.json"
REGIONS = json.loads((HERE / "regions.json").read_text(encoding="utf-8"))


def load_json(path, key=None):
    """Contenuto di un file JSON (o della sua chiave key); {} se il file manca."""
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return data.get(key, {}) if key else data

MAX_DEPTH = 3    # livelli massimi di suddivisione in 4 tile (1 -> 4 -> 16 -> 64)
BBOX_PAD = 0.1   # gradi aggiunti alla bbox di ogni regione (il confine esatto lo decide l'area OSM)
MIN_KEEP_RATIO = 0.5   # se un download dà meno della metà degli alberi dell'ultima volta, si tengono i dati vecchi

ENDPOINTS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]
HEADERS = {
    "User-Agent": "tree-osm-qa/1.0 (https://github.com/ivanbranco/tree-osm-qa)",
    "Accept-Encoding": "gzip",
}
# Server Overpass con chiave, usati prima di quelli pubblici (la chiave non è mai scritta nei file: nell'Action viene
# dai secret, in locale dalle variabili d'ambiente omonime; il secret può contenere la sola chiave o l'indirizzo
# intero copiato da overpass-turbo). La chiave va nell'indirizzo: nei messaggi compare il nome del server e la
# chiave è sempre oscurata. Se la chiave viene rifiutata o il limite del mese è esaurito, per il resto
# dell'esecuzione si usano solo gli altri server.
# - FairwayMapper (https://www.fairwaymapper.com/api/overpass): con FAIRWAYMAPPER_KEY. Piano gratuito: 10 richieste
#   al minuto e 2000 al mese.
# - overpass.ch (https://overpass.ch/docs): con OVERPASS_CH_KEY e OVERPASS_CH_OVERPASS=1 (la stessa chiave serve
#   anche per le quote, add_elevation: da sola non fa usare overpass.ch per Overpass). La chiave in uso è un piano
#   Starter concesso dall'autore: 100.000 richieste al mese, query di 3 minuti e 2 GiB di memoria al massimo (il
#   timeout più lungo della query viene abbassato; dalla versione 0.5.0 del server nella memoria contano anche i tag
#   degli elementi trovati; se non bastano, la regione si divide in tile), e va usata con UNA richiesta alla
#   volta (Overpass e quote), anche se il piano ne ammetterebbe due: lo script non fa mai richieste in parallelo a
#   overpass.ch, e le due Action che lo usano sono nello stesso gruppo "concurrency". In più, per cortesia, almeno
#   2,1 s tra due query (il limite di 30 al minuto del piano gratuito). Se ci sono tutte e due le chiavi,
#   overpass.ch viene per primo.
def _env_key(name, pattern):
    raw = os.environ.get(name, "").strip().strip("\"'")
    m = re.search(pattern, raw)
    return m.group(1) if m else (raw.split() or [""])[0]


FM_URL, OC_URL = "FairwayMapper", "overpass.ch"   # segnaposti nell'elenco ENDPOINTS
FM_KEY = _env_key("FAIRWAYMAPPER_KEY", r"/k/([^/\s]+)")
OC_KEY = _env_key("OVERPASS_CH_KEY", r"/v1/([^/?#\s]+)")
MIRRORS = {   # interval: secondi tra due richieste
    FM_URL: {"key": FM_KEY, "url": "https://api.fairwaymapper.com/k/{key}/api/interpreter", "interval": 6.5, "last": 0.0},
    OC_URL: {"key": OC_KEY, "url": "https://api.overpass.ch/v1/{key}/interpreter", "interval": 2.1, "last": 0.0},
}


def hide_key(s):
    s = str(s)
    for k in (FM_KEY, OC_KEY):
        if k:
            s = s.replace(k, "***")
    return s


if FM_KEY:
    ENDPOINTS.insert(0, FM_URL)
if OC_KEY and os.environ.get("OVERPASS_CH_OVERPASS") == "1":
    ENDPOINTS.insert(0, OC_URL)


def mirror_disable(url, reason):
    if url in ENDPOINTS:
        ENDPOINTS.remove(url)
        warn(f"{url} non usato per il resto dell'aggiornamento: {reason}")


def warn(msg):
    print(msg)
    if os.environ.get("GITHUB_ACTIONS"):
        print(f"::warning::{msg}")


def area_of(region):
    """Area OSM della regione per Overpass, nel set .a."""
    if region.get("rel"):
        return f"area({3600000000 + region['rel']})->.a;"
    return f'area["ISO3166-2"="{region["iso"]}"]["admin_level"="4"]->.a;'


def lon_boxes(bbox):
    """Riquadri per Overpass (longitudini tra -180 e 180) di una bbox che può passare l'antimeridiano: in
    regions.json l'est oltre 180 vuol dire «continua oltre i 180°» (Estremo Oriente russo: est 191 = 169° O).
    Restituisce uno o due riquadri; un tile tutto oltre i 180° (dalla divisione in 4) viene riportato indietro di 360°."""
    s, w, n, e = bbox
    if w >= 180:
        return [(s, w - 360, n, e - 360)]
    if e > 180:
        return [(s, w, n, 180), (s, -180, n, e - 360)]
    return [(s, w, n, e)]


def query(region, bbox):
    area = area_of(region)
    boxes = lon_boxes(bbox)
    sel = lambda f: "\n".join(f"  {f}(area.a)({s},{w},{n},{e});" for s, w, n, e in boxes)
    return f"""[out:json][timeout:360];
{area}
(
{sel('node["natural"="tree"]')}
{sel('node["natural"="tree_stump"]')}
{sel('node["xmas:feature"="tree"]')}
);
out meta qt;
(
{sel('way["natural"="tree_row"]')}
);
out geom qt;"""   # meta: data dell'ultima modifica (to_feature, "ts"); utente e changeset solo per il feed (save_feed)
    # filari (issue #56, tree_rows): con geom ogni way ha i tag, gli id dei nodi ("nodes") e le coordinate ("geometry")


def run_overpass(q, label, can_split, http_timeout=420):
    """Prova gli endpoint; restituisce il JSON solo se completo. Se la query è troppo pesante
    (timeout, errore di memoria, 504) e si può dividere, restituisce subito None. http_timeout: secondi di attesa
    della risposta (le query mondiali di fetch_world.py ne chiedono di più)."""
    for url in list(ENDPOINTS):
        for attempt in range(2):
            if url not in ENDPOINTS:     # server con chiave disattivato nel frattempo
                break
            try:
                real, mir = url, MIRRORS.get(url)
                if mir:
                    time.sleep(max(0.0, mir["last"] + mir["interval"] - time.time()))
                    mir["last"] = time.time()
                    real = mir["url"].format(key=mir["key"])
                r = requests.post(real, data={"data": q}, headers=HEADERS, timeout=http_timeout)
                if mir and r.status_code in (401, 403):
                    mirror_disable(url, f"chiave rifiutata (HTTP {r.status_code}): {hide_key(r.text[:150])}")
                    break
                if mir and r.status_code == 429:
                    # troppe richieste al minuto: si aspetta quanto dice Retry-After (se è poco) e si riprova;
                    # limite del mese esaurito (o attesa lunga): il server non si usa più
                    wait = r.headers.get("Retry-After", "")
                    if wait.isdigit() and int(wait) <= 120 and attempt == 0:
                        print(f" [!] {url} -> HTTP 429 ({label}), attendo {wait}s")
                        time.sleep(int(wait) + 1)
                        continue
                    mirror_disable(url, f"limite di richieste raggiunto: {hide_key(r.text[:150])}")
                    break
                if r.status_code == 504 and can_split:
                    print(f" [!] {url} -> HTTP 504 ({label}): provo a dividere")
                    return None
                if r.status_code in (429, 504):
                    print(f" [!] {url} -> HTTP {r.status_code} ({label}), attendo 60s")
                    time.sleep(60)
                    continue
                r.raise_for_status()
                data = r.json()
                remark = data.get("remark", "")
                if "elements" not in data or "error" in remark.lower():
                    print(f" [!] {url} -> incompleto ({label}): {remark[:150]}")
                    if can_split and "runtime error" in remark.lower():
                        return None
                    break
                return data
            except requests.exceptions.ReadTimeout:
                print(f" [!] {url} timeout ({label})")
                if can_split:
                    return None
            except Exception as e:
                print(f" [!] {url} fallito ({label}, tentativo {attempt + 1}/2): {hide_key(e)[:200]}")
                time.sleep(15)
    return None


def fetch_bbox(region, bbox, depth=0, min_depth=0):
    """Scarica una bbox; se fallisce (o se depth < min_depth) la divide in 4 tile."""
    label = f"{region['slug']} livello {depth}"
    if depth >= min_depth:
        data = run_overpass(query(region, bbox), label, depth < MAX_DEPTH)
        if data or depth >= MAX_DEPTH:
            return data
    print(f" -> divido la bbox in 4 tile (livello {depth + 1})")
    s, w, n, e = bbox
    mlat, mlon = (s + n) / 2, (w + e) / 2
    merged, bases, newest = {}, [], []
    for tile in [(s, w, mlat, mlon), (s, mlon, mlat, e), (mlat, w, n, mlon), (mlat, mlon, n, e)]:
        part = fetch_bbox(region, tile, depth + 1, min_depth)
        if part is None:
            return None  # meglio la cache che dati incompleti
        for el in part["elements"]:
            merged[(el.get("type"), el["id"])] = el   # nodi e way (filari) hanno numerazioni separate
        bases.append(osm_base(part))
        newest.append(part["osm3s"].get("newest") or bases[-1])
        time.sleep(5)
    # la data dei dati di una regione divisa è quella del tile più vecchio (i tile possono venire da server diversi);
    # se un tile non la dice, non si conosce. "newest": la data del tile più nuovo, per l'avviso di update_region
    known = all(bases)
    return {"elements": list(merged.values()),
            "osm3s": {"timestamp_osm_base": min(bases) if known else "", "newest": max(newest) if known else ""}}


# Data dei dati OSM di una risposta di Overpass: "osm3s.timestamp_osm_base" (AAAA-MM-GGTHH:MM:SSZ, si confronta come
# testo). I server pubblici non sono aggiornati tutti allo stesso momento: update_region non sostituisce i dati di una
# regione con dati più vecchi (campo "osm_base" di data/index.json), e avvisa se i tile di una regione divisa hanno
# date che distano più di BASE_SPREAD_MAX
OSM_BASE = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
BASE_SPREAD_MAX = 6 * 3600   # secondi


def osm_base(data):
    """Data dei dati OSM della risposta (vedi OSM_BASE); "" se manca o non è nella forma attesa."""
    v = str((data.get("osm3s") or {}).get("timestamp_osm_base") or "")
    return v if OSM_BASE.match(v) else ""


def base_seconds(v):
    return calendar.timegm(time.strptime(v, "%Y-%m-%dT%H:%M:%SZ"))


# Soglie e valori ammessi
# Circonferenza più grande registrata: 43 m, baobab africani (Adansonia digitata), record Guinness:
# https://www.guinnessworldrecords.com/world-records/living-tree-with-greatest-girth
MAX_CIRCUMFERENCE = 43.0   # m
# Albero più alto: Hyperion (Sequoia sempervirens, Redwood National Park, California), 116,22 m:
# https://www.monumentaltrees.com/en/usa/california/delnortecounty/4462_redwoodnationalpark/9104/
MAX_HEIGHT = 116.22        # m
# Chioma più larga di un albero vivo a tronco singolo: 60,4 m, record Guinness (Samanea saman "Chamchuri",
# Thailandia, 2018):
# https://www.guinnessworldrecords.com/world-records/635581-widest-crown-on-a-living-tree-single-trunk
# I baniani (Ficus benghalensis), con molti tronchi, possono superarlo.
MAX_CROWN = 60.4           # m
# Tag non documentati sugli alberi: tree=* e type=* (type=palm escluso: va sistemato in blocco)
UNDOC_TAGS = ("tree", "type")
UNDOC_IGNORE = {("type", "palm")}
# Rapporto altezza/circonferenza ("slenderness"): segnalati solo i valori esagerati. Nei dati la mediana è ~12
# (11,8 su 368.958 alberi con le due misure mappate, novembre 2026; "_default" in species_limits.json) e gli alberi
# reali più tozzi (olivi monumentali) stanno sopra 0,45.
SLENDER_MAX = 100.0        # oltre: albero troppo slanciato (es. height=24, circumference=0.01)
STOCKY_MIN = 1 / 3         # sotto: albero troppo tozzo (circonferenza più di 3 volte l'altezza)
# Slancio rispetto alla specie (check too_slender_species, solo per le specie con height_circ_ratio): provato su
# 59.169 alberi, con queste soglie ne segnalava 81, quasi tutti con tronchi di pochi cm su alberi alti
SLENDER_SP_FACTOR = 4      # oltre 4 volte il rapporto tipico della specie
SLENDER_SP_MIN = 40        # ma mai sotto 40 (specie con rapporto basso, come l'olivo: i giovani sono più slanciati)
SLENDER_SP_MIN_H = 10      # m: solo alberi alti almeno 10 m
# Misure troppo grandi per la data (check date_too_recent): circonferenza oltre YOUNG_CIRC_BASE + YOUNG_CIRC_RATE × anni
# o altezza oltre YOUNG_HEIGHT_BASE + YOUNG_HEIGHT_RATE × anni, con anni = anno corrente − anno di start_date (o
# planted_date). Le basi lasciano passare i trapianti di alberi grandi, le crescite sono quelle delle specie più rapide
# (0,3 m di circonferenza all'anno sono circa 9,5 cm di diametro): soglie larghe di proposito, per evitare falsi
# positivi. Provato il 27/11/2026 su 108.143 alberi con una data e una misura: ne segnalava 12, quasi tutti monumentali
YOUNG_CIRC_BASE, YOUNG_CIRC_RATE = 4.0, 0.3        # m, m all'anno
YOUNG_HEIGHT_BASE, YOUNG_HEIGHT_RATE = 20.0, 2.5   # m, m all'anno
# errori che rendono dubbia la misura: con uno di questi la misura non si confronta con la data
YOUNG_C_SKIP = {"circumference", "circumference_species", "too_stocky", "circ_diam_mismatch", "comma", "unit_format"}
YOUNG_H_SKIP = {"height", "height_species", "min_height", "too_slender", "too_slender_species", "comma", "unit_format"}
# con questi niente consiglio hint_ms: rapporto altezza/circonferenza o circonferenza oltre il limite (generico o della
# specie) già segnalati
NO_MASAF_HINT = {"too_slender", "too_slender_species", "too_stocky", "circumference", "circumference_species"}
# errori sul nome che tolgono i consigli hint_nl e hint_hx, oltre a quelli che iniziano con "species" (to_feature)
SPECIES_NAME_ISSUES = {"not_a_tree", "tag_in_value", "not_latin", "underscore", "multiple_values"}
# consiglio hint_wd_val (wikidata_value_gaps): con questi errori è in dubbio che l'elemento di wikidata=* sia quello
# dell'albero, e il consiglio non c'è
WD_LINK_ISSUES = {"wikidata_far", "wikidata_photo_far", "wikidata_other_node", "wikidata_links_node",
                  "wikidata_tree_species", "wikidata_masaf", "wikidata_ended"}
# e con questi è in dubbio il valore (quelli di WD_VALUE_PROPS): va prima corretto su OSM, e il consiglio non lo elenca.
# Per la specie e il genere anche tutti i codici che iniziano con "species" e "genus"
WD_VALUE_ISSUES = {
    "taxon": SPECIES_NAME_ISSUES | {"placeholder_value", "stump_taxon", "taxon_mismatch", "name_taxon_mismatch",
                                    "wikidata_mismatch", "wikidata_name_mismatch", "inat_species"},
    "sex": {"inat_sex"},
    "trunk": NO_MASAF_HINT | YOUNG_C_SKIP | {"small_monument", "date_too_recent"},
    "height": YOUNG_H_SKIP | {"too_stocky", "small_monument", "date_too_recent"},
    "crown": {"crown", "comma", "unit_format"},
    "date": {"start_date_invalid", "date_mismatch", "date_too_recent"},
}
# Albero monumentale molto piccolo (check small_monument, issue #34): soglie basse di proposito, misure di una piccola
# pianta o di una canna di bambù, per non segnalare alberi monumentali veri; le eccezioni vanno in whitelist.json.
# Provato a novembre 2026 su 58.855 alberi con denotation=natural_monument: 14 sotto 1,5 m, 28 sotto 0,2 m
SMALL_MON_HEIGHT = 1.5     # m: altezza sotto questo valore
SMALL_MON_CIRC = 0.2       # m: circonferenza sotto questo valore (anche da diameter)
# Limiti massimi per specie (altezza e circonferenza, in m), modificabili in species_limits.json. Sono i record
# della pagina wiki https://wiki.openstreetmap.org/wiki/Tag:natural%3Dtree/Tree_species_records, presi da
# monumentaltrees.com; "height_source" / "circumference_source" indicano una fonte diversa (es. "MASAF"),
# "height_url" / "circumference_url" la pagina della fonte (solo per species/records.html, i check non le usano)
_RAW_LIMITS = load_json(HERE / "species_limits.json")
# rapporti medi (mediane) usati quando la specie non ne ha uno proprio
DEFAULT_RATIOS = _RAW_LIMITS.pop("_default", {})
SPECIES_LIMITS = {" ".join(k.split()).lower(): v for k, v in _RAW_LIMITS.items()}
# Rapporto altezza/circonferenza per fasce d'altezza (issue #39), solo per stimare la circonferenza da disegnare quando
# la specie non ha un rapporto proprio (o quando la sua voce dice di usarle prima, vedi height_ratios):
# "height_circ_ratio_bands" in "_default", righe [altezza minima in m, rapporto],
# estremo inferiore incluso (6 m sta nella fascia 6–8), l'ultima fascia senza limite superiore. Sono valori fissi: le
# mediane di 351.785 alberi di data/regions con altezza e circonferenza mappate e senza denotation=natural_monument
# (novembre 2026), non ricalcolate agli aggiornamenti delle regioni. I monumentali sono esclusi perché tra gli alberi
# che ricevono la stima (altezza senza circonferenza) sono lo 0,3%, mentre tra quelli misurati sopra i 20 m sono il
# 36% e abbassano la mediana del 14%. Fasce: 0–6 (69.933 alberi, 15,4), 6–8 (59.248, 13,2), 8–15 (150.834, 11,1),
# 15–20 (46.372, 11,3), 20–30 (22.792, 12,0), 30+ (2.606, 11,4). Minimo per fidarsi di una fascia: 1.000 alberi
# (una fascia con meno va unita a una vicina). I confini a 6 e 8 m (invece di 5 e 10) seguono i dati: il rapporto
# è 15–17 fino a 6 m (anche a 5 m esatti) e scende a 11 da 8 m. Le soglie dei check non usano queste fasce.
HEIGHT_BANDS = sorted((float(lo), float(r)) for lo, r in DEFAULT_RATIOS.get("height_circ_ratio_bands", []))


def band_ratio(h, bands=None):
    """Rapporto altezza/circonferenza della fascia d'altezza di h (m), nelle fasce generali o in quelle date (righe
    [altezza minima, rapporto] ordinate); None senza altezza o sotto la prima fascia."""
    if not h or h <= 0:
        return None
    return next((r for lo, r in reversed(HEIGHT_BANDS if bands is None else bands) if h >= lo), None)


# Fasce d'altezza per specie (issue #42), sempre solo per disegnare il tronco: "height_circ_ratio_bands" nella voce
# della specie in species_limits.json. Una lista di righe [altezza minima, rapporto] = fasce proprie della specie, che
# vengono prima del suo rapporto unico; "default" = per questa specie le fasce generali vengono prima del rapporto
# unico, che sul campione sbaglia di più. Senza la chiave vale l'ordine di sempre: rapporto unico, poi fasce generali.
# Stesso campione e stessa misura dell'errore delle fasce generali (352.042 alberi, novembre 2026); valori fissi, non
# ricalcolati agli aggiornamenti. Una specie ha fasce proprie solo con almeno 1.000 alberi e 3 regioni da 100 alberi,
# fasce da almeno 300 alberi sui confini generali, e solo se, calcolando le fasce senza una regione e misurandole su
# quella (a turno per tutte), l'errore mediano è più basso sia delle fasce generali sia del rapporto unico, nella
# maggioranza delle regioni e anche fuori dalla regione con più alberi. Criteri e numeri in docs/dati.md.
# height_circ_ratio resta com'è: lo usano il check too_slender_species e la finestra «Tronco a confronto».
def height_ratios(lim, h):
    """Rapporti altezza/circonferenza da provare in ordine per stimare la circonferenza di un albero alto h (m) con
    la voce lim di species_limits.json ({} se la specie non ne ha una)."""
    own, single, general = lim.get("height_circ_ratio_bands"), lim.get("height_circ_ratio"), band_ratio(h)
    if isinstance(own, list):
        order = (band_ratio(h, sorted((float(lo), float(r)) for lo, r in own)), single, general)
    elif own == "default":
        order = (general, single)
    else:
        order = (single, general)
    return [r for r in (*order, DEFAULT_RATIOS.get("height_circ_ratio")) if r]


# apici e virgolette (dritti, tipografici, accento grave/acuto) non contano nei nomi: Ulmus 'New Horizon' è
# uguale a Ulmus ‘New Horizon’ e a Ulmus `New Horizon`
QUOTES = str.maketrans("", "", "'‘’`´\"“”")
HYBRID_SIGNS = ("×", "x", "X")   # segno di ibrido scritto come parola a sé: "x Chitalpa tashkentensis"


def name_words(sp):
    """Parole di species senza il segno di ibrido: "×" ovunque, "x" o "X" solo all'inizio ("x Chitalpa tashkentensis",
    "x carnea"). In mezzo al nome "x" e "X" restano una parola: "Platanus X hispanica" è segnalato per la maiuscola
    (species_inner_case)."""
    words = [w for w in sp.split() if w != "×"]
    return words[1:] if words and words[0] in HYBRID_SIGNS else words


# lru_cache sulle funzioni che dipendono solo dal valore di species: in una regione gli stessi nomi si ripetono
# centinaia di migliaia di volte
@functools.lru_cache(maxsize=None)
def norm_species(s):
    """Nome normalizzato per i confronti: senza virgolette, spazi singoli, 'x' tra i nomi come '×', '×' staccato dal
    nome ('Platanus ×acerifolia', come su Wikidata, = 'Platanus × acerifolia'), minuscolo."""
    words = s.translate(QUOTES).replace("×", " × ").split()
    return " ".join("×" if w in ("x", "X") else w for w in words).casefold()


# Lista di specie della wiki OSM (scripts/update_reference_lists.py): species:wikidata, leaf_type, leaf_cycle
_LIST = load_json(HERE / "species_list.json", "species")
SPECIES_REF = {norm_species(k): v for k, v in _LIST.items()}
QID_TO_SPECIES = {}
for _name, _v in _LIST.items():
    if _v.get("wikidata"):
        QID_TO_SPECIES.setdefault(_v["wikidata"], _name)

# Eccezioni ai check (scripts/whitelist.json): species:wikidata accettati per specie (es. sinonimi) e
# species vere che il check sugli errori di battitura scambierebbe per una specie della lista
_WL = load_json(HERE / "whitelist.json")
WD_WHITELIST = {norm_species(k): set(v) for k, v in _WL.get("wikidata_mismatch", {}).items()}
TYPO_WHITELIST = {" ".join(w for w in norm_species(k).split() if w != "×") for k in _WL.get("species_typo", [])}
# sinonimi: nome alternativo -> nome della lista wiki (es. "Crataegus × lavallei" -> "Crataegus × lavalleei"); il
# nome alternativo vale come quello della lista in tutti i controlli (errori di battitura, species:wikidata, nome su
# Wikidata, stime di leaf_type e leaf_cycle)
# Il nome della lista può avere una sottospecie ("Betula platyphylla": "Betula pendula subsp. mandshurica"): il nome
# alternativo vale come la specie (SYNONYMS: "Betula pendula", anche se è a sua volta nella lista wiki) e il consiglio
# hint_sy propone species e taxon:subspecies (SYNONYM_SSP: il nome intero della sottospecie). Lo stesso per una varietà
# ("Abarema jupunba": "Jupunba trapezifolia var. micradenia"): species e taxon:variety
def syn_base(v):
    """Nome della lista di un sinonimo di whitelist.json, senza l'eventuale sottospecie o varietà."""
    return re.split(r" (?:subsp|var)\. ", v)[0].strip()


SYNONYM_SSP = {norm_species(k): v for k, v in _WL.get("synonyms", {}).items() if re.search(r" (?:subsp|var)\. ", v)}
SYNONYMS = {norm_species(k): syn_base(v) for k, v in _WL.get("synonyms", {}).items()}
for _alt, _name in SYNONYMS.items():
    if norm_species(_name) in SPECIES_REF:
        if _alt in SYNONYM_SSP:
            SPECIES_REF[_alt] = SPECIES_REF[norm_species(_name)]
        else:
            SPECIES_REF.setdefault(_alt, SPECIES_REF[norm_species(_name)])
# un nome e i suoi sinonimi sono una sola specie: tutti accettano i species:wikidata di tutti (quelli della whitelist
# di ogni nome e quello della lista wiki), così il sito non propone di sostituire il QID di un nome con quello dell'altro
_GROUPS = collections.defaultdict(set)
for _alt, _name in SYNONYMS.items():
    _GROUPS[norm_species(_name)] |= {norm_species(_name), _alt}
for _members in _GROUPS.values():
    _qids = {q for m in _members for q in WD_WHITELIST.get(m, ())}
    _qids |= {SPECIES_REF[m]["wikidata"] for m in _members if m in SPECIES_REF and SPECIES_REF[m].get("wikidata")}
    # anche il QID della voce della lista di un sinonimo di sottospecie, che in SPECIES_REF ha quella della specie
    _qids |= {v["wikidata"] for k, v in _LIST.items() if norm_species(k) in _members and v.get("wikidata")}
    for m in _members:
        WD_WHITELIST[m] = set(_qids)
# nome della specie per statistiche e filtro del sito ("sp_key" in to_feature): il nome della lista wiki, per i
# sinonimi e per le scritture diverse dello stesso nome ("x" al posto di "×")
GROUP_NAME = {m: _name for _alt, _name in SYNONYMS.items() for m in (norm_species(_name), _alt)}
# ibridi della lista scritti senza il segno ×: "Tilia europaea" vale come "Tilia × europaea" (il segno dice solo che è
# un ibrido, la specie è la stessa) in tutti i controlli, nelle statistiche e nel filtro, come "x" al posto di "×".
# Solo per genere ed epiteto, e se il nome senza × non è già un altro nome della lista o un sinonimo. Non è un
# sinonimo (non va tra i sinonimi delle pagine delle specie): il consiglio hint_hx propone la forma della lista
HYBRID_ALIAS = {}
for _name in _LIST:
    _w = norm_species(_name).split()
    if "×" in _w and len(_alt := [w for w in _w if w != "×"]) == 2:
        if (_alt := " ".join(_alt)) not in SPECIES_REF and _alt not in SYNONYMS:
            HYBRID_ALIAS.setdefault(_alt, _name)
for _alt, _name in HYBRID_ALIAS.items():
    _n = norm_species(_name)
    SPECIES_REF[_alt] = SPECIES_REF[_n]
    WD_WHITELIST.setdefault(_alt, set(WD_WHITELIST.get(_n, ())))
    _g = GROUP_NAME.get(_n, _name)
    GROUP_NAME.setdefault(_n, _g)
    GROUP_NAME[_alt] = _g


# Lista dei generi della wiki OSM (scripts/update_reference_lists.py): leaf_cycle (uno o entrambi) e leaf_type
_GENERA = load_json(HERE / "genus_list.json", "genera")
GENUS_REF = {k.lstrip("× ").casefold(): (k, v) for k, v in _GENERA.items()}
# nomi comuni dei generi (colonne genus:en, genus:fr della lista e genus_names di whitelist.json per le altre lingue,
# es. pl) -> genere, per il consiglio di species_lang_only
# (issue #35): {("fr", "tilleul"): "Tilia"}. Valgono solo le coppie nome-genere che sono anche in genus_names di
# whitelist.json (nomi senza dubbi); per sicurezza un nome di più generi nella lista wiki non dà comunque consigli
_GN = {}
for _g, _v in _GENERA.items():
    for _lang, _names in _v.get("names", {}).items():
        for _n in _names:
            _GN.setdefault((_lang, _n.casefold()), set()).add(_g)
_GN_OK = {(lang, n.casefold()): g for lang, d in _WL.get("genus_names", {}).items() for n, g in d.items()}
GENUS_NAMES = {k: g for k, v in _GN.items() if len(v) == 1 and _GN_OK.get(k) == (g := next(iter(v)))}
# i nomi di whitelist.json che la lista wiki non ha per nessun genere (species:pl=Dąb -> Quercus, nelle lingue senza
# una colonna nella lista; species:en=Plane -> Platanus, che nella lista non ha il nome inglese) valgono da soli
GENUS_NAMES.update({k: g for k, g in _GN_OK.items() if k not in _GN})
# nomi dei generi che in alcune regioni o nazioni indicano anche altro (genus_names_except di whitelist.json): lì non
# danno consigli, se non per spostare il nome in genus:xx quando genus=* è già quel genere (genus_name_here).
# {("en", "plane"): {"GB-SCT"}}: in Scozia «plane» è anche Acer pseudoplatanus. Codici ISO di
# scripts/regions.json, di una regione (GB-SCT) o di una nazione (GB)
GENUS_NAMES_EXCEPT = {(lang, n.casefold()): set(isos) for lang, d in _WL.get("genus_names_except", {}).items()
                      for n, isos in d.items()}


def genus_name_here(key, genus=""):
    """Vero se la coppia (lingua, nome) di GENUS_NAMES vale nella regione che si sta aggiornando (REGION_ISO). Dove il
    nome indica anche altro (GENUS_NAMES_EXCEPT) vale solo se genus, il genus=* dell'albero, è già quel genere
    (species:es=Ciprés in Cile con genus=Cupressus)."""
    ex = GENUS_NAMES_EXCEPT.get(key)
    return (not ex or not ({REGION_ISO.upper(), REGION_ISO[:2].upper()} & ex)
            or str(genus or "").strip().casefold() == GENUS_NAMES.get(key, "").casefold() != "")
# nomi comuni delle specie (species_names di whitelist.json, scritti a mano): {("pl", "klon zwyczajny"): "Acer
# platanoides"}; per questi si propone species=<la specie>
def kana_forms(n):
    """Un nome giapponese, lo stesso in katakana e lo stesso in hiragana (けやき -> {けやき, ケヤキ}): si scrive in
    tutti e due i modi. I kanji e il segno ー restano come sono."""
    kata = "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in n)
    hira = "".join(chr(ord(c) - 0x60) if "ァ" <= c <= "ヶ" else c for c in n)
    return [n] + [f for f in dict.fromkeys((kata, hira)) if f != n]


def ja_species_names(wl, preset, skip=()):
    """Nomi giapponesi delle specie: {nome: specie}. Prima quelli di species_names.ja di whitelist.json (wl), poi
    quelli del preset JOSM (preset, «species» di names_ja.json, fetch_names_ja.py, issue #127) tranne quelli di skip
    (species_names_skip.ja di whitelist.json: モミ è anche il genere), in nessuna forma; per ognuno anche la forma in
    katakana o in hiragana (kana_forms). Un nome già presente non cambia specie."""
    out = dict(wl)
    no = {f for n in skip for f in kana_forms(n)}
    for d in (wl, {n: s for n, s in preset.items() if n not in no}):
        for n, s in d.items():
            for f in kana_forms(n):
                if f not in no or n in wl:
                    out.setdefault(f, s)
    return out


SPECIES_NAMES = {(lang, n.casefold()): s.split(" subsp. ")[0]
                 for lang, d in _WL.get("species_names", {}).items() for n, s in d.items()}
# in giapponese anche i nomi del preset JOSM e le forme in katakana o hiragana (ja_species_names)
_JA_SPECIES = ja_species_names(_WL.get("species_names", {}).get("ja", {}),
                               load_json(HERE / "names_ja.json").get("species", {}),
                               _WL.get("species_names_skip", {}).get("ja", []))
for _n, _s in _JA_SPECIES.items():
    SPECIES_NAMES.setdefault(("ja", _n.casefold()), _s.split(" subsp. ")[0])
# nomi che indicano una sottospecie ("Mirabellier": "Prunus domestica subsp. syriaca"): {("fr", "mirabellier"):
# "Prunus domestica subsp. syriaca"}; per i loro species:xx senza species=* si propone anche taxon:subspecies
SPECIES_NAME_SSP = {(lang, n.casefold()): s for lang, d in _WL.get("species_names", {}).items()
                    for n, s in d.items() if " subsp. " in s}
# gli stessi nomi scritti come in whitelist.json ({("en", "northern red oak"): "Northern Red Oak"}): la correzione con
# JOSM sistema le maiuscole di species:xx
SPECIES_NAME_FORM = {(lang, n.casefold()): n for lang, d in _WL.get("species_names", {}).items() for n in d}
for _n in _JA_SPECIES:   # le forme in katakana o hiragana restano come le ha scritte chi mappa
    SPECIES_NAME_FORM.setdefault(("ja", _n.casefold()), _n)
# nomi comuni con un genere certo che indicano anche una specie (genus_of_names di whitelist.json): {"horse chestnut":
# {"Aesculus"}}, in tutte le lingue. Solo per proporre genus=* al posto di una species=* che è quel nome
# (species_common_name), non per spostare il nome in genus:xx
GENUS_OF_NAMES = {}
for _d in _WL.get("genus_of_names", {}).values():
    for _n, _g in _d.items():
        GENUS_OF_NAMES.setdefault(_n.casefold(), set()).add(_g)
# generi con una sola specie (whitelist.json): per i loro nomi si propone species=<la specie> (Cognassier -> Cydonia oblonga)
SINGLE_SPECIES = _WL.get("single_species_genera", {})
# piante che non sono alberi (whitelist.json, check not_a_tree): species -> (QID di species:wikidata, valore di natural
# da usare), natural=plant per not_trees ({"Agave americana": ("Q161115", "plant")}), natural=shrub per shrubs
# (gli arbusti: {"Juniperus horizontalis": ("Q121427", "shrub")})
NOT_TREES = {**{s: (q, "plant") for s, q in _WL.get("not_trees", {}).items()},
             **{s: (q, "shrub") for s, q in _WL.get("shrubs", {}).items()}}
# generi senza nessuna specie che sia un albero: genere minuscolo -> (nome, natural); natural=plant per
# not_tree_genera di whitelist.json (Agave), natural=shrub per shrub_genera (generi di soli arbusti: Rosa),
# "plant_or_shrub" per plant_or_shrub_genera (erbacee e arbusti, nessun albero: Acanthus), senza un valore da proporre
NOT_TREE_GENERA = {**{g.casefold(): (g, "plant") for g in _WL.get("not_tree_genera", [])},
                   **{g.casefold(): (g, "shrub") for g in _WL.get("shrub_genera", [])},
                   **{g.casefold(): (g, "plant_or_shrub") for g in _WL.get("plant_or_shrub_genera", [])}}
# generi per cui leaf_type_mismatch accetta più leaf_type (whitelist.json, "leaf_types"): genere minuscolo -> valori
LEAF_TYPE_GENERA = {k.casefold(): set(v) for k, v in _WL.get("leaf_types", {}).items()}
# alberi monumentali piccoli davvero (id dei nodi), da non segnalare con small_monument
SMALL_MON_WHITELIST = {int(k) for k in _WL.get("small_monument", {})}
# tutele (P1435) che su un albero non indicano un albero monumentale, aggiunte caso per caso su segnalazione (oggi
# nessuna): non sono una fonte di monument_denotation (wikidata_heritage)
HERITAGE_NOT_NATURAL = set(_WL.get("heritage_not_natural", {}))

# Valori di denotation sui nodi con il numero di usi, da Taginfo (scripts/update_reference_lists.py)
DEN_COUNTS = load_json(HERE / "denotation_values.json", "values")
DEN_RARE_MAX = 10      # valore raro: usato al massimo 10 volte
DEN_COMMON_MIN = 1000  # valore comune: usato almeno 1000 volte (es. urban, avenue, park)
DEN_FORMAT = re.compile(r"^[a-z][a-z0-9_]*$")   # minuscole, cifre e _, come i valori OSM
# valori comuni, dal più lungo: "parking" va provato prima di "park"
DEN_COMMON = sorted((v for v, n in DEN_COUNTS.items() if n >= DEN_COMMON_MIN and DEN_FORMAT.match(v)), key=len, reverse=True)


# nomi che in denotation, dove la lingua non si sa, non indicano con certezza un taxon: Grab (carpino in polacco, tomba in
# tedesco), Cerro (quercia in italiano, collina in spagnolo), Sequoia (il genere, ma come nome comune anche
# Sequoiadendron giganteum: esclusa anche da genus_names di whitelist.json). Lì non valgono; sequoia_sempervirens sì
DEN_NOT_NAMES = {"grab", "cerro", "sequoia"}


def denotation_taxon(v):
    """Nome di un genere o di una specie scritto in denotation: ("genus", "Acer") o ("species", "Quercus robur"),
    altrimenti None. Le maiuscole non contano, "_" vale come uno spazio. Il nome scientifico (acer, Jacaranda,
    quercus_robur, betula pendula), solo di generi noti (KNOWN_GENERA) e di specie della lista o sinonimi
    (SPECIES_BIN), oppure un nome comune di whitelist.json in qualunque lingua (GENUS_NAMES, GENUS_OF_NAMES: hêtre,
    Яблоня; SPECIES_NAMES: klon_czerwony), se è tutto il valore e indica un solo taxon. Un nome che è sia di un genere
    sia di una specie (Corbezzolo) vale per il genere; non quelli di DEN_NOT_NAMES."""
    words = [w for w in v.replace("_", " ").casefold().split() if w != "×"]
    b = " ".join(words)
    if b in DEN_NOT_NAMES:
        return None
    if len(words) == 1 and b in KNOWN_GENERA:
        return "genus", GENUS_REF.get(b, (b.capitalize(),))[0]
    if len(words) == 2 and b in SPECIES_BIN:
        ref = SPECIES_REF_BIN.get(b)
        return "species", ref[0] if ref else " ".join(SPECIES_BIN[b].split()[:2])
    if g := common_name_genus_full(b):
        return "genus", g
    if s := common_name_species(b)[0]:
        return "species", s
    return None


def denotation_problems(t):
    """Valori di denotation sospetti (ogni parte di un valore multiplo separatamente): (valore, motivo, usi).
    genus:<Genere> o species:<Specie>: il nome scientifico o comune di un genere o di una specie (denotation_taxon),
    se il valore non è comune; Fix with JOSM (index.html) lo sposta in genus o species;
    format: caratteri non ammessi (=, :, /, spazi, maiuscole, …) o non inizia con una lettera;
    space: spazi prima o dopo il valore (urban; natural_monument): i valori si separano con ";" senza spazi, e lo
    stile della mappa (hasDen in index.html) cerca ";valore;" senza toglierli;
    glued:<comune>: un valore comune con altro testo attaccato senza _ (es. urbanheidialhoranta);
    rare: usato al massimo DEN_RARE_MAX volte. Gli ultimi due richiedono denotation_values.json."""
    out = []
    if "denotation" not in t:
        return out
    for raw in str(t["denotation"]).split(";"):
        v = raw.strip()
        if not v:
            continue
        n = DEN_COUNTS.get(v, 0)
        if n < DEN_COMMON_MIN and (tx := denotation_taxon(v)):
            out.append((v, f"{tx[0]}:{tx[1]}", n))
        elif not DEN_FORMAT.match(v):
            out.append((v, "format", n))
        elif raw != v:
            out.append((v, "space", n))
        elif not DEN_COUNTS:
            continue
        elif n < DEN_COMMON_MIN and (pre := next((c for c in DEN_COMMON
                                                  if len(v) > len(c) and v.startswith(c) and v[len(c)] != "_"), None)):
            out.append((v, "glued:" + pre, n))
        elif n <= DEN_RARE_MAX:
            out.append((v, "rare", n))
    return out


# Valori di access sui nodi con il numero di usi, da Taginfo (scripts/update_reference_lists.py), per il check
# access_value come per denotation: formato (DEN_FORMAT), spazi intorno a ";" e valori rari (al massimo
# ACCESS_RARE_MAX usi). La scheda mostra la riga «Accesso» (issue #114) con access=* dell'albero o, se manca, quello
# dell'area che lo contiene (AREA_ACCESS)
ACCESS_COUNTS = load_json(HERE / "access_values.json", "values")
ACCESS_RARE_MAX = 10
# valori che dicono se si entra: aperto o chiuso a tutti (gli altri, come customers o permit, aprono solo ad alcuni).
# Le stesse liste di ACCESS_OPEN e ACCESS_CLOSED in index.html
ACCESS_OPEN = {"yes", "permissive", "public", "designated"}
ACCESS_CLOSED = {"private", "no"}


def access_problems(t):
    """Valori di access sospetti (ogni parte di un valore multiplo separatamente): (valore, motivo, usi), con i motivi
    format, space e rare di denotation_problems. rare richiede access_values.json."""
    out = []
    for raw in str(t.get("access", "")).split(";") if "access" in t else []:
        v = raw.strip()
        if not v:
            continue
        n = ACCESS_COUNTS.get(v, 0)
        if not DEN_FORMAT.match(v):
            out.append((v, "format", n))
        elif raw != v:
            out.append((v, "space", n))
        elif ACCESS_COUNTS and n <= ACCESS_RARE_MAX:
            out.append((v, "rare", n))
    return out


def access_class(v):
    """"open", "closed" o None (valore assente, multiplo o che apre solo ad alcuni)."""
    v = str(v or "").strip()
    return "open" if v in ACCESS_OPEN else "closed" if v in ACCESS_CLOSED else None


# --- Wikidata: due cache, a ogni aggiornamento si interrogano solo i QID nuovi; se Wikidata non risponde i QID
# restano sconosciuti e i check relativi non scattano. Un elemento è un taxon se ha un nome scientifico (P225): è molto
# più veloce del controllo "istanza di taxon (Q16521) o di una sua sottoclasse" (37 s contro 4,5 s per 200 QID) e
# distingue allo stesso modo specie, illustrazioni, frutti e alberi monumentali. I QID reindirizzati (owl:sameAs) si
# seguono.
# data/wikidata_items.json, elementi di wikidata=* (i singoli alberi): {"Q…": {"taxon": bool, "coords": [[lon, lat]…]
#   (P625), "image": file di Commons (P18), "winter": file della veduta invernale (P5252, se c'è), "taxa": [QID di P10241 "individuo del taxon"], "heritage": [[etichetta it,
#   etichetta en, QID] di P1435 "tutela"; le voci scritte prima hanno solo le etichette],"wp": {"it": url, "en": url} (voci di Wikipedia), "mt": id di monumentaltrees.com
#   (P9704), "mon": true se è istanza diretta (P31) di "pianta monumentale" (Q811534), "tree": true se è un albero
#   (TREE_CLASSES; le voci scritte prima non lo hanno), "osm": [id dei nodi di P11693 «OpenStreetMap node ID»; le voci
#   scritte prima dell'8/12/2026 non lo hanno], "sphere": file dell'immagine sferica (P4640, "" se manca), "cats":
#   ["Category:…" di P373 e del collegamento a Commons] (le voci scritte prima dell'11/12/2026 non hanno questi due),
#   "vals": [valori che l'elemento ha già, vedi WD_VALUE_PROPS] (le voci scritte prima del 29/12/2026 non lo hanno)}}
# data/wikidata_taxa.json, elementi di species:wikidata, genus:wikidata e delle specie di P10241: {"Q…": {"taxon": bool,
#   "names": [P225 nome scientifico], "ranks": [QID di P105 rango], "it": etichetta, "en": etichetta (e le altre
#   lingue di NAME_LANGS), "alias": {"it": [alias nell'ordine di Wikidata], "en": […], …}}}; ci sono anche le specie di species_list.json usate
#   negli alberi, per il nome comune (le etichette italiane delle piante sono quasi sempre il nome scientifico: i
#   nomi comuni stanno negli alias, es. Cercis siliquastrum -> "Siliquastro", "Albero di Giuda")
WD_ITEMS_FILE = DATA / "wikidata_items.json"
WD_ITEMS = load_json(WD_ITEMS_FILE)
WD_TAXA_FILE = DATA / "wikidata_taxa.json"
# le voci scritte prima dell'unificazione delle cache non hanno "taxon": si richiedono di nuovo una volta
WD_TAXA = {q: v for q, v in load_json(WD_TAXA_FILE).items() if "taxon" in v}
WDQS_URL = "https://query.wikidata.org/sparql"
WD_BATCH = 200
WD_MAX_DIST = 1000   # m: oltre, l'albero è "lontano" dall'elemento Wikidata collegato (nei dati il massimo è ~0,7 km)
COMMONS_MAX_DIST = 500   # m: oltre, l'albero è "lontano" dalle coordinate del file di Commons collegato (la
                         # posizione di scatto può distare qualche decina di metri dall'albero)
POINT = re.compile(r"Point\(([-\d.eE]+) ([-\d.eE]+)\)")
WP_SITES = {"it": "https://it.wikipedia.org/", "en": "https://en.wikipedia.org/"}
# lingue dei nomi comuni delle specie (tabelle data/species-names/<lingua>.json, vedi save_species_names): anche quelle
# non ancora sul sito, per prepararle. Una lingua nuova arriva in tutte le specie al primo aggiornamento di una regione
NAME_LANGS = ("it", "en", "fr", "ja")
# ranghi (P105): species:wikidata non deve puntare a un genere o più su, genus:wikidata non a una specie o più giù
RANK_GENUS_OR_ABOVE = {"Q34740", "Q3238261", "Q3181348", "Q5998839", "Q3025161", "Q227936", "Q164280", "Q35409", "Q36602"}
RANK_SPECIES_OR_BELOW = {"Q7432", "Q68947", "Q767728", "Q279749"}
# un elemento di wikidata=* è un albero se è istanza (P31, anche di una sottoclasse, P279) di albero, pianta
# monumentale o monumento naturale (comprende "natural monument in Germany" e simili: su un nodo natural=tree è
# l'albero stesso), o di un taxon (la specie usata come classe). Solo la tutela (P1435) di un albero è una fonte di
# monument_denotation (wikidata_heritage): non quella di un'opera d'arte o di un edificio collegati all'albero
TREE_CLASSES = ("Q10884", "Q811534", "Q23790")
# Valori di un albero che un elemento di Wikidata può avere (consiglio hint_wd_val, wikidata_value_gaps): proprietà ->
# valore. Basta una delle proprietà del valore: la data è di solito in P571, in P569 per quasi tutti gli alberi bulgari, e
# vale anche l'età stimata (P7584); un diametro (P2386) senza la parte (P518) è quello del tronco. group = elemento di un
# gruppo di alberi (P2670 «has part(s) of the class»): i valori di un solo albero non sono i suoi, niente consiglio
WD_VALUE_PROPS = {"P10241": "taxon", "P21": "sex", "P2547": "trunk", "P2386": "trunk", "P2048": "height",
                  "P2049": "crown", "P571": "date", "P569": "date", "P580": "date", "P7584": "date", "P2670": "group"}
WD_CROWN = "Q2138208"   # chioma: P2386 e P2049 con P518 «si applica a» = chioma sono la larghezza della chioma
# data/wikidata_osm_nodes.json: {"<id del nodo>": ["Q…"]}, gli elementi di Wikidata che sono istanza diretta (P31) di
# TREE_CLASSES o di una loro sottoclasse e indicano il nodo con P11693 «OpenStreetMap node ID» (check wikidata_links_node).
# Si scaricano tutti insieme una volta per esecuzione (update_wd_nodes; 8/12/2026: 1166 elementi, 1528 nodi, 3 s);
# se Wikidata non risponde resta il file precedente
WD_NODES_FILE = DATA / "wikidata_osm_nodes.json"
WD_NODES = load_json(WD_NODES_FILE)
WD_NODES_ASKED = False
# data/wikidata_masaf.json: {"<codice MASAF normalizzato (masaf_code)>": ["Q…"]}, gli elementi di Wikidata con il codice
# in P528 «numero di catalogo» e il qualificatore P972 «catalogo» = elenco degli alberi monumentali d'Italia
# (MASAF_CATALOG), per il check wikidata_masaf. Si scaricano tutti insieme una volta per esecuzione (update_wd_masaf;
# 9/12/2026: circa 2100 elementi); se Wikidata non risponde resta il file precedente
MASAF_CATALOG = "Q55713737"
WD_MASAF_FILE = DATA / "wikidata_masaf.json"
WD_MASAF = load_json(WD_MASAF_FILE)
WD_MASAF_ASKED = False
# QID di wikidata=* della regione -> quanti nodi lo hanno (update_wikidata_cache): hint_wd_nb e wikidata_other_node solo se è uno
WD_USES = {}


def qids(t, key):
    """QID validi (Q…) di un tag, anche separati da ';'."""
    v = t.get(key)
    if not v:   # quasi tutti gli alberi non hanno il tag: si esce subito
        return []
    return [x.strip() for x in str(v).split(";") if WIKIDATA.match(x.strip())]


def taxon_status(q):
    """True se l'elemento è un taxon, False se non lo è, None se non è ancora stato verificato."""
    for cache in (WD_TAXA, WD_ITEMS):
        if q in cache:
            return cache[q].get("taxon")
    return None


WD_RETRIES = 3       # tentativi in più dopo un 429 (troppe richieste)
WD_WAIT_MAX = 120    # s: attesa massima per tentativo, anche se Retry-After chiede di più
# Quando Wikidata non risponde, di solito non risponde per un po' (21/12/2026: timeout, 502, 503 e risposte interrotte
# per quasi tutte le query; l'Action dei monumentali ha passato quasi un'ora ad aspettare). Dopo WD_FAILS_MAX query di
# fila non riuscite non lo si interroga per WD_PAUSE secondi: le query falliscono subito, come per un errore (restano
# le cache e i file di prima). La prima query dopo la pausa riprova; se non riesce, un'altra pausa.
# L'indice di Wikidata di QLever (qlever.dev/api/wikidata) come riserva è stato provato il 21/12/2026 e lasciato: le
# richieste dei programmi condividono un tempo di calcolo (600 s all'ora) e quel giorno erano rifiutate (429) con
# l'invito a riprovare dopo 22 minuti.
WD_FAILS_MAX = 2
WD_PAUSE = 1800      # s
WD_FAILS = 0         # query di fila non riuscite
WD_PAUSE_UNTIL = 0.0


def wdqs_paused():
    """Vero se Wikidata è in pausa dopo troppe query non riuscite (vedi WD_PAUSE)."""
    return WD_FAILS >= WD_FAILS_MAX and time.time() < WD_PAUSE_UNTIL


def wdqs(sparql):
    """Righe del risultato di una query a Wikidata; solleva un'eccezione se non risponde o se è in pausa
    (wdqs_paused). Conta le query di fila non riuscite e avvia la pausa (WD_PAUSE)."""
    global WD_FAILS, WD_PAUSE_UNTIL
    if wdqs_paused():
        raise RuntimeError(f"nessuna richiesta per altri {max(1, round((WD_PAUSE_UNTIL - time.time()) / 60))} minuti "
                           f"dopo {WD_FAILS} query di fila non riuscite")
    try:
        rows = wdqs_request(sparql)
    except Exception:
        WD_FAILS += 1
        if WD_FAILS >= WD_FAILS_MAX:
            WD_PAUSE_UNTIL = time.time() + WD_PAUSE
            print(f" Wikidata: {WD_FAILS} query di fila non riuscite, nessuna richiesta per {WD_PAUSE // 60} minuti",
                  flush=True)
        raise
    WD_FAILS = 0
    return rows


def wdqs_request(sparql):
    """Una query a Wikidata (wdqs): con 429 aspetta i secondi di Retry-After (60 se manca, al massimo WD_WAIT_MAX) e
    riprova fino a WD_RETRIES volte; solleva un'eccezione se non risponde."""
    for attempt in range(WD_RETRIES + 1):
        r = requests.post(WDQS_URL, data={"query": sparql}, timeout=120,
                          headers={**HEADERS, "Accept": "application/sparql-results+json"})
        if r.status_code != 429 or attempt == WD_RETRIES:
            break
        try:
            wait = int(r.headers.get("Retry-After", ""))
        except ValueError:   # manca, o è una data invece dei secondi
            wait = 60
        wait = min(max(wait, 1), WD_WAIT_MAX)
        print(f" Wikidata: troppe richieste (429), riprovo tra {wait} s ({attempt + 1}/{WD_RETRIES})")
        time.sleep(wait)
    r.raise_for_status()
    return r.json()["results"]["bindings"]


def ask_wikidata(todo, query, store, label, done=None):
    """Interroga Wikidata a blocchi di WD_BATCH QID: query(batch) dà lo SPARQL, store(batch, righe) salva.
    Se Wikidata non risponde si ferma: i QID rimasti si verificano al prossimo aggiornamento.
    done: insieme a cui si aggiungono i QID dei blocchi salvati."""
    for i in range(0, len(todo), WD_BATCH):
        batch = todo[i:i + WD_BATCH]
        try:
            store(batch, wdqs(query(" ".join("wd:" + q for q in batch))))
        except Exception as e:
            warn(f"Wikidata non risponde ({str(e)[:150]}): {len(todo) - i} QID restano da verificare ({label})")
            return
        if done is not None:
            done.update(batch)
        time.sleep(1)


def qid_of(b, var):
    return b[var]["value"].rsplit("/", 1)[-1]


def add(lst, v):
    if v not in lst:
        lst.append(v)


def store_items(batch, rows):
    # "vals" si tiene: lo riscrive store_item_values, con una query a parte (la mappa dei monumentali non la fa)
    found = {q: {"taxon": False, "coords": [], "image": "", "taxa": [], "heritage": [], "wp": {}, "tree": False,
                 "osm": [], "sphere": "", "cats": [],
                 **({"vals": WD_ITEMS[q]["vals"]} if "vals" in WD_ITEMS.get(q, {}) else {})} for q in batch}
    for b in rows:
        e = found[qid_of(b, "item")]
        e["taxon"] = e["taxon"] or "name" in b
        if "coord" in b and (m := POINT.search(b["coord"]["value"])):
            add(e["coords"], [float(m.group(1)), float(m.group(2))])
        if "img" in b and not e["image"]:   # indirizzo .../Special:FilePath/<nome file codificato>
            e["image"] = unquote(b["img"]["value"].rsplit("/", 1)[-1])
        if "wimg" in b and not e.get("winter"):   # veduta invernale (P5252)
            e["winter"] = unquote(b["wimg"]["value"].rsplit("/", 1)[-1])
        if "sph" in b and not e["sphere"]:   # immagine sferica (P4640)
            e["sphere"] = unquote(b["sph"]["value"].rsplit("/", 1)[-1])
        if "ccat" in b and (c := b["ccat"]["value"].strip()):   # categoria di Commons (P373, senza «Category:»)
            add(e["cats"], "Category:" + c.replace("_", " "))
        if "ccw" in b and (c := unquote(b["ccw"]["value"].split("/wiki/", 1)[-1])).startswith("Category:"):
            add(e["cats"], c.replace("_", " "))
        if "taxon" in b:
            add(e["taxa"], qid_of(b, "taxon"))
        if "her" in b:
            add(e["heritage"], [b.get("herIt", b.get("herEn", {})).get("value", qid_of(b, "her")),
                                b.get("herEn", b.get("herIt", {})).get("value", qid_of(b, "her")), qid_of(b, "her")])
        for lang in WP_SITES:
            if "wp" + lang in b:
                e["wp"][lang] = b["wp" + lang]["value"]
        if "mt" in b:
            e["mt"] = b["mt"]["value"]
        if "mon" in b:
            e["mon"] = True
        if "tr" in b or "tcl" in b:
            e["tree"] = True
        if "osmn" in b and (n := b["osmn"]["value"].strip()).isdigit():   # P11693
            add(e["osm"], n)
        if "end" in b:   # wikidata_ended: anno della data di fine, "" se il valore è «sconosciuto» (un nodo vuoto)
            m = re.match(r"^(-?\d{4})-", b["end"]["value"])
            y = m.group(1) if m else ""
            if "end" not in e or (y and (not e["end"] or y < e["end"])):   # con più date, la più vecchia
                e["end"] = y
    WD_ITEMS.update(found)


def item_values_query(v):
    """SPARQL dei valori (WD_VALUE_PROPS) che gli elementi di v ("wd:Q1 wd:Q2…") hanno: solo se ci sono, non quali. È una
    query a parte perché alcuni elementi hanno decine di misure (una per anno): insieme agli altri dati (store_items) le
    righe si moltiplicherebbero. Si guardano le dichiarazioni (p:), anche con «valore sconosciuto». La specie vale anche
    se l'elemento è istanza (P31) di un taxon."""
    return ("SELECT DISTINCT ?item ?p ?crown WHERE { VALUES ?item { " + v + " } { VALUES ?p { "
            + " ".join("p:" + p for p in WD_VALUE_PROPS) + " } ?item ?p ?st . "
            f"OPTIONAL {{ ?st pq:P518 ?crown FILTER(?crown = wd:{WD_CROWN}) }} }} "
            "UNION { ?item wdt:P31 ?c . ?c wdt:P225 [] . BIND(p:P10241 AS ?p) } }")


def store_item_values(batch, rows):
    """"vals" degli elementi del blocco, da item_values_query."""
    found = {q: set() for q in batch}
    for b in rows:
        p = qid_of(b, "p")
        if "crown" not in b:
            found[qid_of(b, "item")].add(WD_VALUE_PROPS[p])
        elif p in ("P2386", "P2049"):   # le altre misure della chioma (altezza, perimetro) non sono dell'albero intero
            found[qid_of(b, "item")].add("crown")
    for q, vals in found.items():
        WD_ITEMS[q]["vals"] = sorted(vals)


def store_taxa_info(batch, rows):
    # gli alias (nomi comuni) si tengono: li aggiorna fetch_aliases solo per le specie che non li hanno
    found = {q: {"taxon": False, "names": [], "ranks": [], **({"alias": WD_TAXA[q]["alias"]} if "alias" in WD_TAXA.get(q, {}) else {})}
             for q in batch}
    for b in rows:
        e = found[qid_of(b, "item")]
        if "name" in b:
            e["taxon"] = True
            add(e["names"], b["name"]["value"])
        if "rank" in b:
            add(e["ranks"], qid_of(b, "rank"))
        if "bas" in b:
            add(e.setdefault("basionyms", []), b["bas"]["value"])
        for lang in NAME_LANGS:
            if lang in b:
                e[lang] = b[lang]["value"]
    WD_TAXA.update(found)


def list_qid(sp):
    """QID della specie nella lista wiki (species_list.json), per un valore di species singolo."""
    sp = (sp or "").strip()
    return SPECIES_REF.get(norm_species(sp), {}).get("wikidata") if sp and ";" not in sp else None


def alias_missing(q):
    """Vero se la specie della cache non ha ancora gli alias di tutte le lingue di NAME_LANGS (anche una lingua
    aggiunta dopo)."""
    return q in WD_TAXA and not set(NAME_LANGS) <= set(WD_TAXA[q].get("alias", {}))


def fetch_aliases(todo):
    """Etichette e alias nelle lingue di NAME_LANGS, gli alias nell'ordine di Wikidata (l'API li dà ordinati, SPARQL
    no), a blocchi di 50. Le etichette servono alle lingue aggiunte dopo, per le specie che non si sono rilette.
    Se Wikidata non risponde si ferma: i QID rimasti si chiedono al prossimo aggiornamento. Vero se ha scritto qualcosa."""
    for i in range(0, len(todo), 50):
        batch = todo[i:i + 50]
        try:
            r = requests.get("https://www.wikidata.org/w/api.php", timeout=60, headers=HEADERS, params={
                "action": "wbgetentities", "ids": "|".join(batch), "props": "labels|aliases",
                "languages": "|".join(NAME_LANGS), "format": "json"})
            r.raise_for_status()
            ents = r.json()["entities"]
        except Exception as e:
            warn(f"Wikidata non risponde ({str(e)[:150]}): {len(todo) - i} QID restano senza alias")
            return i > 0
        for q in batch:   # i QID reindirizzati compaiono col QID di destinazione: restano senza alias
            ent = ents.get(q, {})
            al, lab = ent.get("aliases", {}), ent.get("labels", {})
            WD_TAXA[q]["alias"] = {lang: [a["value"] for a in al.get(lang, [])] for lang in NAME_LANGS}
            if "labels" in ent:
                for lang in NAME_LANGS:
                    if lang in lab:
                        WD_TAXA[q][lang] = lab[lang]["value"]
                    else:
                        WD_TAXA[q].pop(lang, None)
        time.sleep(1)
    return bool(todo)


@functools.lru_cache(maxsize=None)
def _ja_names():
    """Nomi giapponesi del preset JOSM (scripts/names_ja.json, fetch_names_ja.py): {QID: nome}."""
    return load_json(HERE / "names_ja.json").get("names", {})


def common_name(q, lang):
    """Nome comune di una specie: l'etichetta di Wikidata nella lingua, se non è un nome scientifico, altrimenti il
    primo alias che non lo è (non è un nome scientifico dell'elemento, non inizia con un genere noto, non ha il segno
    di ibrido). Con l'iniziale maiuscola; None se non c'è. In giapponese prima il nome del preset JOSM (_ja_names)."""
    if lang == "ja" and (n := _ja_names().get(q)):
        return n
    e = WD_TAXA.get(q, {})
    sci = {binomial(n) for n in e.get("names", [])}
    for c in [e.get(lang)] + e.get("alias", {}).get(lang, []):
        c = (c or "").strip()
        if not c or "×" in c or binomial(c) in sci or c.split()[0].casefold() in KNOWN_GENERA:
            continue
        return c[0].upper() + c[1:]
    return None


# percorso che segue anche i QID reindirizzati (owl:sameAs)
def wd_prop(p):
    return f"(wdt:{p}|owl:sameAs/wdt:{p})"


# data/wikipedia_qids.json: voci di species:wikipedia e wikipedia -> QID dell'elemento Wikidata collegato (o null se la
# voce non esiste o non ha un elemento), per i consigli su species:wikidata e species e per il check
# wikipedia_is_taxon: {"en:Quercus robur": "Q165145", …}
WP_QIDS_FILE = DATA / "wikipedia_qids.json"
WP_QIDS = load_json(WP_QIDS_FILE)
WP_VALUE = re.compile(r"^\s*([a-z][a-z-]{1,11})\s*:\s*(\S.*?)\s*$")
# Specie (QID) e voci di Wikipedia già lette in questa esecuzione: le regioni aggiornate insieme hanno quasi le
# stesse specie, e una lettura per esecuzione basta a far arrivare le correzioni fatte su Wikidata. Gli elementi
# di wikidata=* (i singoli alberi) sono diversi da regione a regione e si chiedono sempre
WD_TAXA_ASKED = set()
WP_ASKED = set()


def wp_key(v):
    """'en:Quercus_robur' -> 'en:Quercus robur' (chiave di WP_QIDS); None se il valore non è lingua:titolo o ha più voci."""
    m = WP_VALUE.match(str(v or ""))
    if not m or ";" in m.group(2) or "://" in str(v):
        return None
    title = m.group(2).replace("_", " ")
    return f"{m.group(1)}:{title[:1].upper() + title[1:]}"


TITLES_MAX_BYTES = 5000   # titoli per richiesta all'API di MediaWiki: con l'URL oltre ~8 KB risponde 414 (URI Too Long)


def title_batches(titles, size=50):
    """Blocchi di al massimo `size` titoli (il limite dell'API di MediaWiki) e TITLES_MAX_BYTES di parametro codificato
    nell'URL: in cirillico, greco, ecc. ogni lettera diventa 6 caratteri (%D0%93) e 50 titoli superano il limite."""
    batch, n = [], 0
    for t in titles:
        b = len(quote(t)) + 3   # + il separatore | codificato (%7C)
        if batch and (len(batch) >= size or n + b > TITLES_MAX_BYTES):
            yield batch
            batch, n = [], 0
        batch.append(t)
        n += b
    if batch:
        yield batch


def resolve_wikipedia(tags):
    """QID degli elementi Wikidata delle voci di species:wikipedia e wikipedia, dall'API della Wikipedia di ogni lingua
    (pageprops wikibase_item, a blocchi di title_batches; si seguono normalizzazioni e redirect). Si rileggono a ogni
    aggiornamento, come i QID, ma una volta sola per esecuzione (WP_ASKED); se Wikipedia non risponde resta la
    cache. Restituisce i QID trovati, da aggiungere alle specie da chiedere a Wikidata."""
    keys = sorted({k for t in tags for key in ("species:wikipedia", "wikipedia") if (k := wp_key(t.get(key)))})
    todo = [k for k in keys if k not in WP_ASKED]
    by_lang = {}
    for k in todo:
        lang, title = k.split(":", 1)
        by_lang.setdefault(lang, []).append(title)
    for lang, titles in by_lang.items():
        i = 0   # titoli già chiesti
        for batch in title_batches(titles):
            try:
                r = requests.get(f"https://{lang}.wikipedia.org/w/api.php", timeout=60, headers=HEADERS, params={
                    "action": "query", "prop": "pageprops", "ppprop": "wikibase_item", "redirects": 1,
                    "titles": "|".join(batch), "format": "json", "formatversion": 2})
                r.raise_for_status()
                res = r.json().get("query", {})
            except Exception as e:
                warn(f"Wikipedia ({lang}) non risponde ({str(e)[:150]}): {len(titles) - i} voci di species:wikipedia "
                     "restano da risolvere")
                break
            moved = {x["from"]: x["to"] for x in res.get("normalized", []) + res.get("redirects", [])}
            qid = {p["title"]: p.get("pageprops", {}).get("wikibase_item") for p in res.get("pages", [])}
            for title in batch:
                final = title
                for _ in range(3):   # normalizzazione, poi redirect
                    final = moved.get(final, final)
                WP_QIDS[f"{lang}:{title}"] = qid.get(final)
                WP_ASKED.add(f"{lang}:{title}")
            i += len(batch)
            time.sleep(1)
    if todo:
        WP_QIDS_FILE.write_text(json.dumps(WP_QIDS, indent=0, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    return {q for k in keys if (q := WP_QIDS.get(k))}


def wikipedia_qid(t):
    """QID dell'elemento Wikidata della voce di species:wikipedia (dalla cache), o None."""
    return WP_QIDS.get(wp_key(t.get("species:wikipedia")) or "")


def wikipedia_taxon(t):
    """QID dell'elemento Wikidata della voce di wikipedia=* se è un taxon (wikipedia dovrebbe indicare la voce del
    singolo albero, come wikidata), altrimenti None."""
    if "wikipedia" not in t:
        return None
    q = WP_QIDS.get(wp_key(t["wikipedia"]) or "")
    return q if q and taxon_status(q) is True else None


def update_wd_nodes():
    """Riscrive WD_NODES_FILE (una volta per esecuzione): prima le sottoclassi di TREE_CLASSES (~560), poi gli elementi
    che ne sono istanza diretta e hanno P11693. Con le classi scritte nella query e l'ordine fisso (optimizer None)
    Wikidata risponde in pochi secondi; con P31/P279* o lasciando scegliere l'ordine a Wikidata va in timeout."""
    global WD_NODES_ASKED
    if WD_NODES_ASKED:
        return
    WD_NODES_ASKED = True
    roots = " ".join("wd:" + c for c in TREE_CLASSES)
    try:
        cls = sorted({qid_of(b, "c") for b in wdqs(f"SELECT DISTINCT ?c WHERE {{ VALUES ?root {{ {roots} }} ?c wdt:P279* ?root }}")})
        rows = wdqs('SELECT ?item ?node WHERE { hint:Query hint:optimizer "None" . VALUES ?c { '
                    + " ".join("wd:" + c for c in cls) + " } ?item wdt:P31 ?c . ?item wdt:P11693 ?node }")
    except Exception as e:
        warn(f"Wikidata non risponde ({str(e)[:150]}): resta l'elenco precedente degli alberi con P11693")
        return
    out = {}
    for b in rows:
        if (n := b["node"]["value"].strip()).isdigit():
            add(out.setdefault(n, []), qid_of(b, "item"))
    if not out:   # una risposta vuota non è credibile: resta il file precedente
        warn("Wikidata: nessun albero con P11693, resta l'elenco precedente")
        return
    WD_NODES.clear()
    WD_NODES.update({n: sorted(qs) for n, qs in out.items()})
    WD_NODES_FILE.write_text(json.dumps(WD_NODES, indent=0, sort_keys=True) + "\n", encoding="utf-8")


def masaf_wikidata_rows():
    """[(QID, codice MASAF normalizzato)] degli elementi di Wikidata con il codice nell'elenco MASAF (P528 con
    P972 = MASAF_CATALOG); solleva un'eccezione se Wikidata non risponde. Anche per fetch_world.py."""
    rows = wdqs(f"SELECT ?item ?code WHERE {{ ?item p:P528 ?st . ?st ps:P528 ?code ; pq:P972 wd:{MASAF_CATALOG} . }}")
    return [(qid_of(b, "item"), masaf_code(b["code"]["value"])) for b in rows if b["code"]["value"].strip()]


def update_wd_masaf():
    """Riscrive WD_MASAF_FILE (una volta per esecuzione)."""
    global WD_MASAF_ASKED
    if WD_MASAF_ASKED:
        return
    WD_MASAF_ASKED = True
    try:
        rows = masaf_wikidata_rows()
    except Exception as e:
        warn(f"Wikidata non risponde ({str(e)[:150]}): restano i codici MASAF di Wikidata letti prima")
        return
    out = {}
    for q, code in rows:
        add(out.setdefault(code, []), q)
    if not out:   # una risposta vuota non è credibile: resta il file precedente
        warn("Wikidata: nessun elemento con un codice MASAF, resta l'elenco precedente")
        return
    WD_MASAF.clear()
    WD_MASAF.update({c: sorted(qs, key=lambda q: int(q[1:])) for c, qs in out.items()})
    WD_MASAF_FILE.write_text(json.dumps(WD_MASAF, indent=0, sort_keys=True) + "\n", encoding="utf-8")


# Le due query fisse (update_wd_nodes, update_wd_masaf) non dipendono dalla regione: main le fa partire in un thread
# mentre scarica la prima regione da Overpass (start_wd_prefetch), così le attese dopo un 429 di Wikidata passano
# durante il download invece di fermare la corsa. update_wikidata_cache aspetta che finiscano (wait_wd_prefetch) prima
# di fare le sue query: niente richieste a Wikidata in parallelo.
WD_PREFETCH = None


def start_wd_prefetch(masaf):
    """Avvia in un thread update_wd_nodes e, se masaf, update_wd_masaf."""
    global WD_PREFETCH

    def run():
        update_wd_nodes()
        if masaf:
            update_wd_masaf()
    ex = concurrent.futures.ThreadPoolExecutor(1)
    WD_PREFETCH = ex.submit(run)
    ex.shutdown(wait=False)


def wait_wd_prefetch():
    """Aspetta la fine delle query avviate da start_wd_prefetch (se ci sono)."""
    global WD_PREFETCH
    if WD_PREFETCH is None:
        return
    t0 = time.time()
    try:
        WD_PREFETCH.result()
    except Exception as e:   # le due funzioni gestiscono già i loro errori: qui solo l'imprevisto
        warn(f"Wikidata: query iniziali non riuscite ({str(e)[:150]})")
    WD_PREFETCH = None
    if (waited := time.time() - t0) >= 1:
        print(f" Wikidata: attese {waited:.0f} s per le query iniziali")


def update_wikidata_cache(elements, values=True):
    """Chiede a Wikidata i dati dei QID usati dalla regione: per wikidata=* (alberi) se è un taxon,
    coordinate, immagine, specie (P10241), tutela (P1435), voci di Wikipedia, id di monumentaltrees.com (P9704) e se è
    una pianta monumentale (P31 = Q811534) o un albero (TREE_CLASSES), e con values quali valori ha già (item_values_query:
    serve solo al consiglio hint_wd_val del tool QA, fetch_world.py non lo chiede); per species:wikidata, genus:wikidata e
    le specie di P10241 nome scientifico, rango ed etichette. Aggiorna e salva le due cache.
    I QID si rileggono a ogni aggiornamento, anche se sono già in cache: così le correzioni fatte su Wikidata
    arrivano nei check (le cache sono piccole, poche richieste). Le specie si chiedono una volta sola per esecuzione
    (WD_TAXA_ASKED): le regioni aggiornate insieme hanno quasi le stesse. Se Wikidata non risponde resta la cache."""
    tags = [el.get("tags", {}) for el in elements]
    wd = {q for t in tags for q in qids(t, "wikidata")}
    todo_items = sorted(wd)
    WD_USES.clear()
    WD_USES.update(collections.Counter(q for t in tags for q in qids(t, "wikidata")))
    wait_wd_prefetch()   # query fisse partite all'inizio della corsa (main)
    update_wd_nodes()    # se non sono partite prima: qui (una volta per esecuzione)
    if any("ref:masaf" in t for t in tags):   # check wikidata_masaf
        update_wd_masaf()
    ask_wikidata(todo_items, lambda v: "SELECT ?item ?name ?coord ?img ?wimg ?sph ?ccat ?ccw ?taxon ?her ?herIt ?herEn ?wpit ?wpen ?mt ?mon ?tr ?tcl ?osmn ?end WHERE { "
                 "VALUES ?item { " + v + " } "
                 "OPTIONAL { ?item wdt:P11693 ?osmn } "   # OpenStreetMap node ID (hint_wd_nb, wikidata_other_node)
                 # data di fine (wikidata_ended): scioglimento (P576), fine (P582) o morte (P570), solo dichiarazioni
                 # dirette (non i qualificatori, per esempio la fine di una tutela); anche «valore sconosciuto»
                 "OPTIONAL { ?item wdt:P576|wdt:P582|wdt:P570 ?end } "
                 # immagine sferica (P4640) e categoria di Commons (P373 o il collegamento a Commons): consigli
                 # hint_wd_img, hint_wd_win, hint_wd_sph (wikidata_photo_hints)
                 f"OPTIONAL {{ ?item {wd_prop('P4640')} ?sph }} OPTIONAL {{ ?item wdt:P373 ?ccat }} "
                 "OPTIONAL { ?ccw schema:about ?item ; schema:isPartOf <https://commons.wikimedia.org/> } "
                 # monumentali: id di monumentaltrees.com (P9704) e "istanza di" (solo diretta) pianta monumentale
                 "OPTIONAL { ?item wdt:P9704 ?mt } OPTIONAL { ?item wdt:P31 ?mon FILTER(?mon = wd:Q811534) } "
                 # albero (TREE_CLASSES, o istanza di un taxon). Le sottoclassi si risalgono dall'elemento: scritto
                 # con il valore fisso (VALUES ?tr) Wikidata scende da tutte le sottoclassi e va in timeout
                 "OPTIONAL { ?item wdt:P31/wdt:P279* ?tr FILTER(?tr IN ("
                 + ", ".join("wd:" + c for c in TREE_CLASSES) + ")) } "
                 "OPTIONAL { ?item wdt:P31 ?tcl . ?tcl wdt:P225 ?tcn } "
                 f"OPTIONAL {{ ?item {wd_prop('P225')} ?name }} OPTIONAL {{ ?item {wd_prop('P625')} ?coord }} "
                 f"OPTIONAL {{ ?item {wd_prop('P18')} ?img }} OPTIONAL {{ ?item {wd_prop('P5252')} ?wimg }} "
                 "OPTIONAL { ?item wdt:P10241 ?taxon } "
                 "OPTIONAL { ?item wdt:P1435 ?her . OPTIONAL { ?her rdfs:label ?herIt FILTER(LANG(?herIt) = 'it') } "
                 "OPTIONAL { ?her rdfs:label ?herEn FILTER(LANG(?herEn) = 'en') } } "
                 "OPTIONAL { ?wpit schema:about ?item ; schema:isPartOf <" + WP_SITES["it"] + "> } "
                 "OPTIONAL { ?wpen schema:about ?item ; schema:isPartOf <" + WP_SITES["en"] + "> } }",
                 store_items, "alberi")
    if values:   # solo degli elementi che sono un albero: gli altri non hanno il consiglio
        ask_wikidata([q for q in todo_items if WD_ITEMS.get(q, {}).get("tree")], item_values_query, store_item_values,
                     "valori degli alberi")
    # specie: quelle dei tag, quelle indicate da P10241 degli alberi e quelle della lista wiki per i valori di species
    # (per il nome comune)
    listed = {q for t in tags if (q := list_qid(t.get("species")))}
    # elementi delle voci di species:wikipedia (per i consigli) e di wikipedia (check wikipedia_is_taxon)
    from_wp = resolve_wikipedia(tags)
    todo_taxa = sorted(({q for t in tags for k in ("species:wikidata", "genus:wikidata") for q in qids(t, k)}
                        | {x for q in wd for x in WD_ITEMS.get(q, {}).get("taxa", [])} | listed | from_wp)
                       - WD_TAXA_ASKED)
    ask_wikidata(todo_taxa, lambda v: f"SELECT ?item ?name ?rank {' '.join('?' + l for l in NAME_LANGS)} ?bas WHERE {{ VALUES ?item {{ " + v + " } "
                 f"OPTIONAL {{ ?item {wd_prop('P225')} ?name }} OPTIONAL {{ ?item {wd_prop('P105')} ?rank }} "
                 f"OPTIONAL {{ ?item {wd_prop('P566')} ?b . ?b wdt:P225 ?bas }} "   # basionimo (nome scientifico)
                 + "".join(f"OPTIONAL {{ ?item rdfs:label ?{l} FILTER(LANG(?{l}) = '{l}') }} " for l in NAME_LANGS)
                 + "}", store_taxa_info, "specie", WD_TAXA_ASKED)
    # alias (nomi comuni) delle specie: species:wikidata e lista wiki
    todo_alias = sorted(q for q in ({q for t in tags for q in qids(t, "species:wikidata")} | listed)
                        if alias_missing(q))
    fetch_aliases(todo_alias)
    for todo, path, cache in ((todo_items, WD_ITEMS_FILE, WD_ITEMS), (todo_taxa or todo_alias, WD_TAXA_FILE, WD_TAXA)):
        if todo:
            path.write_text(json.dumps(cache, indent=0, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    update_redirects(tags)


# data/wikidata_redirects.json: QID dei tag wikidata e *:wikidata degli alberi che su Wikidata sono un redirect
# (unione di due elementi) o un elemento cancellato: {"Q…": QID di destinazione, o null se cancellato}. Solo questi:
# gli altri QID non ci sono. Si rileggono a ogni aggiornamento, una volta per esecuzione (WD_REDIR_ASKED)
WD_REDIR_FILE = DATA / "wikidata_redirects.json"
WD_REDIR = load_json(WD_REDIR_FILE)
WD_REDIR_ASKED = set()


def wd_keys(t):
    """Chiavi dei tag che indicano elementi Wikidata: wikidata e quelle che finiscono con :wikidata."""
    return [k for k in t if k == "wikidata" or k.endswith(":wikidata")]


def update_redirects(tags):
    """Cerca i QID reindirizzati o cancellati tra quelli di wd_keys. Su WDQS un redirect ha owl:sameAs e un elemento
    cancellato non ha schema:version: questi candidati si verificano con l'API di Wikidata (wbgetentities), che è
    sempre aggiornata (WDQS può essere indietro: un elemento appena creato non c'è ancora). Se Wikidata non risponde
    i QID rimasti restano come nella cache."""
    todo = sorted({q for t in tags for k in wd_keys(t) for q in qids(t, k)} - WD_REDIR_ASKED)
    found = {}

    def store(batch, rows):
        cand = sorted({qid_of(b, "item") for b in rows if "to" in b or "v" not in b})
        for i in range(0, len(cand), 50):
            r = requests.get("https://www.wikidata.org/w/api.php", timeout=60, headers=HEADERS, params={
                "action": "wbgetentities", "ids": "|".join(cand[i:i + 50]), "props": "info", "format": "json"})
            r.raise_for_status()
            for e in r.json().get("entities", {}).values():
                if "redirects" in e:
                    found[e["redirects"]["from"]] = e["redirects"]["to"]
                elif "missing" in e and "id" in e:
                    found[e["id"]] = None
        for q in batch:   # il blocco è verificato: i QID che non sono più redirect o cancellati si tolgono
            WD_REDIR.pop(q, None)
        WD_REDIR.update({q: found[q] for q in batch if q in found})

    ask_wikidata(todo, lambda v: "SELECT ?item ?v ?to WHERE { VALUES ?item { " + v + " } "
                 "OPTIONAL { ?item schema:version ?v } OPTIONAL { ?item owl:sameAs ?to } }", store, "redirect",
                 WD_REDIR_ASKED)
    if todo:
        WD_REDIR_FILE.write_text(json.dumps(WD_REDIR, indent=0, sort_keys=True) + "\n", encoding="utf-8")


def wikidata_redirects(t):
    """[(chiave, QID, QID di destinazione)] dei QID reindirizzati nei tag di wd_keys."""
    return [(k, q, WD_REDIR[q]) for k in wd_keys(t) for q in qids(t, k) if WD_REDIR.get(q)]


def redirect_fixes(t):
    """[(chiave, valore, valore nuovo)] con i QID reindirizzati sostituiti da quelli di destinazione (una volta sola, se
    la destinazione c'è già), per la correzione con JOSM."""
    out = []
    for k in wd_keys(t):
        old = str(t[k])
        vals = [WD_REDIR.get(x.strip()) or x.strip() for x in old.split(";")]
        new = ";".join(dict.fromkeys(vals))
        if any(WD_REDIR.get(q) for q in qids(t, k)) and new != old:
            out.append((k, old, new))
    return out


def wikidata_deleted(t):
    """[(chiave, QID)] dei QID cancellati su Wikidata nei tag di wd_keys."""
    return [(k, q) for k in wd_keys(t) for q in qids(t, k) if q in WD_REDIR and WD_REDIR[q] is None]


def taxon_names(q):
    """Nomi scientifici (P225) di un elemento Wikidata, dalla cache."""
    return WD_TAXA.get(q, {}).get("names", [])


def wd_names(q):
    """Nomi accettati per un elemento Wikidata, come binomi: nome scientifico (P225) e basionimo (P566)."""
    return {binomial(n) for n in taxon_names(q) + WD_TAXA.get(q, {}).get("basionyms", [])}


def rank_problem(k, q):
    """Rango sbagliato per la chiave: un genere o più su per species:wikidata, una specie o più giù per genus:wikidata."""
    wrong = RANK_GENUS_OR_ABOVE if k == "species:wikidata" else RANK_SPECIES_OR_BELOW
    return next((r for r in WD_TAXA.get(q, {}).get("ranks", []) if r in wrong), None)


def wikidata_rank_problems(t):
    """[(chiave, QID, QID del rango)] di species:wikidata e genus:wikidata con il rango sbagliato."""
    return [(k, q, r) for k in ("species:wikidata", "genus:wikidata") for q in qids(t, k) if (r := rank_problem(k, q))]


def genus_key(g):
    return g.replace("×", " ").split()[0].casefold() if g.replace("×", " ").split() else ""


def wikidata_name_problems(t, skip_species):
    """[(chiave, QID, nome su Wikidata)] quando il nome scientifico (P225) dell'elemento di species:wikidata o
    genus:wikidata non corrisponde a species o genus. skip_species: species:wikidata già segnalato dalla lista wiki."""
    out = []
    for k, tag in (("species:wikidata", "species"), ("genus:wikidata", "genus")):
        val = (t.get(tag) or "").strip()
        if not val or ";" in val or (k == "species:wikidata" and skip_species):
            continue
        for q in qids(t, k):
            names = taxon_names(q)
            if not names or rank_problem(k, q):      # niente nome (non è un taxon) o rango sbagliato: altri check
                continue
            if k == "species:wikidata":
                alts = {binomial(val)} | ({binomial(SYNONYMS[norm_species(val)])} if norm_species(val) in SYNONYMS else set())
                # accettato anche il QID che la lista wiki associa a species (la lista può usare un altro nome)
                ok = q in WD_WHITELIST.get(norm_species(val), ()) or bool(alts & wd_names(q)) or list_qid(val) == q
                # QID della specie che species voleva scrivere: basta l'errore di battitura (species_typo)
                if not ok and (typo := species_typo(val)):
                    ok = binomial(typo) in wd_names(q) or same_species(typo, QID_TO_SPECIES.get(q, ""))
            else:
                ok = genus_key(val) in {genus_key(n) for n in names}
            if not ok:
                out.append((k, q, names[0]))
    return out


def species_la_name(t):
    """species:la (nome latino) senza species: il nome come nella lista wiki se genere ed epiteto ci sono, altrimenti
    com'è scritto; solo con almeno due parole e con un genus assente o dello stesso genere. None altrimenti."""
    la = " ".join(str(t.get("species:la") or "").split())
    if (str(t.get("species") or "").strip() or not la or ";" in la or "=" in la or t.get("natural") == "tree_stump"
            or len(name_words(la)) < 2 or species_unidentified(la)):
        return None
    g = str(t.get("genus") or "").strip()
    name = SPECIES_BIN.get(binomial(la)) if len(name_words(la)) == 2 else None
    return name or la if not g or genus_key(g) == genus_key(genus_of_species(name or la)) else None


def osm_species_names(t):
    """[(tag, nome)]: le specie che i tag dell'albero indicano, per il confronto con Wikidata (wikidata_tree_species).
    species e i nomi di species:wikidata; senza species anche taxon=* che è una specie (taxon_precise), species:la
    (species_la_name), la voce di species:wikipedia se è una specie e name=* che è il nome di una specie senza nessun
    tag del taxon (name_taxon)."""
    sp = str(t.get("species") or "").strip()
    out = [("species", sp)] if sp and ";" not in sp else []
    out += [("species:wikidata", n) for q in qids(t, "species:wikidata") for n in taxon_names(q)]
    if sp:
        return out
    if (tp := taxon_precise(t)) and tp[0] == "species":
        out.append(("taxon", tp[1]))
    if la := species_la_name(t):
        out.append(("species:la", la))
    if ((wq := wikipedia_qid(t) if t.get("species:wikipedia") else None) and taxon_status(wq) is True
            and not rank_problem("species:wikidata", wq)):
        out += [("species:wikipedia", n) for n in taxon_names(wq) if species_name(n)]
    if (nmt := name_taxon(t)) and nmt[0] == "species" and nmt[2] == "missing":
        out.append(("name", nmt[1]))
    return out


def wikidata_tree_species(t):
    """[(QID, nome, nome su OSM)] quando la specie dell'albero su Wikidata (P10241 dell'elemento di wikidata=*) non
    corrisponde a nessuna delle specie indicate dai tag dell'albero (osm_species_names: species, species:wikidata e,
    senza species, taxon, species:la, species:wikipedia, name; si confrontano i QID e i nomi scientifici). Il nome su
    OSM è il primo di quelli dei tag. Con questo errore hint_props non propone nessun valore per species."""
    out = []
    sw, src = qids(t, "species:wikidata"), osm_species_names(t)
    own = {binomial(n) for _, n in src}
    for q in qids(t, "wikidata"):
        taxa = WD_ITEMS.get(q, {}).get("taxa", [])
        names = [n for tx in taxa for n in taxon_names(tx)]
        if taxon_status(q) is True or not names or set(sw) & set(taxa) or not own:
            continue
        # anche i sinonimi (whitelist.json): Platanus acerifolia = Platanus × hispanica
        if not own & {binomial(n) for n in names}:
            gs = {group_name(n) for k, n in src if k != "species:wikidata"}
            own |= {binomial(m) for m, n in GROUP_NAME.items() if norm_species(n) in gs}
        if not own & {binomial(n) for n in names} and not wd_tree_genus_only(names, own):
            out.append((q, names[0], src[0][1]))
    return out


def wd_tree_genus_only(names, own):
    """Il genere, se l'elemento Wikidata dell'albero indica solo il genere della specie taggata (nomi di P10241 tutti
    di una parola, quel genere): non è un errore su OSM, ma un consiglio per Wikidata (hint_wg)."""
    genera = {o.split()[0] for o in own if o}
    if names and all(len(binomial(n).split()) == 1 and binomial(n) in genera for n in names):
        return names[0]
    return None


# Generi di alberi con una sola specie vivente: la stessa lista di MONOTYPIC in index.html (test_checks.py controlla
# che siano uguali). Qui serve solo per species:wikidata della specie (hint_mw)
MONOTYPIC = {
    "Ginkgo": "Ginkgo biloba", "Metasequoia": "Metasequoia glyptostroboides", "Sequoiadendron": "Sequoiadendron giganteum",
    "Sequoia": "Sequoia sempervirens", "Cryptomeria": "Cryptomeria japonica", "Sciadopitys": "Sciadopitys verticillata",
    "Glyptostrobus": "Glyptostrobus pensilis", "Platycladus": "Platycladus orientalis", "Thujopsis": "Thujopsis dolabrata",
    "Pseudolarix": "Pseudolarix amabilis", "Wollemia": "Wollemia nobilis", "Fitzroya": "Fitzroya cupressoides",
    "Davidia": "Davidia involucrata", "Idesia": "Idesia polycarpa", "Eucommia": "Eucommia ulmoides",
    "Tetracentron": "Tetracentron sinense", "Trochodendron": "Trochodendron aralioides", "Oxydendrum": "Oxydendrum arboreum",
    "Franklinia": "Franklinia alatamaha", "Umbellularia": "Umbellularia californica", "Nerium": "Nerium oleander",
    "Cydonia": "Cydonia oblonga",
}


def species_name(n):
    """Il nome, se può essere un valore di species: almeno due parole (un genere come «Pinus» non lo è)."""
    return n if len(n.replace("×", " ").split()) >= 2 else None


def hint_props(t, osm_id=None, pos=None, issues=()):
    """Dati per i consigli della scheda (ⓘ: informazioni, non errori; index.html li mostra e non li segnala sulla
    mappa). issues: i codici degli errori dell'albero (checks), per hint_wd_val. Solo quelli che la pagina non può
    ricavare da sola:
    hint_sp: nessun species né genus, ma l'elemento di wikidata=* indica la specie (P10241, non un genere o più su)
    -> nome scientifico; non se un altro consiglio propone già una species (hint_sn, hint_wn, hint_la, hint_tx, hint_nm).
    Con l'errore wikidata_tree_species (senza species) nessuno di questi consigli propone una species;
    hint_wg: species, ma l'elemento di wikidata=* indica solo il suo genere (P10241) -> "QID|genere": su Wikidata si
    potrebbe precisare la specie, con una fonte compatibile con la sua licenza (i dati di OSM non lo sono);
    hint_sw: species (dalla lista wiki) senza species:wikidata -> QID della specie nella lista;
    hint_sn: species:wikidata (un taxon, non di rango genere o superiore) senza species -> nome scientifico
    dell'elemento (P225), solo se di almeno due parole (vale anche per hint_sp e hint_wn);
    hint_it: species:it con l'iniziale minuscola -> lo stesso valore con la maiuscola (su OSM il 98% dei valori la ha,
    ma non è una regola scritta: per questo è un consiglio e non un errore), ogni parte separata da ";";
    hint_wp: species:wikipedia senza species:wikidata (e senza il QID della lista, che dà già hint_sw) -> QID
    dell'elemento Wikidata della voce, se è una specie;
    hint_wn: species:wikipedia senza species (e senza hint_sn) -> nome scientifico (P225) di quell'elemento;
    hint_tx: taxon=* che nelle liste wiki è una specie o un genere (taxon_precise) -> "species|nome" o "genus|nome",
    o che non è nella lista ma ha la forma di una specie (genere noto ed epiteto) -> "species|valore|b": la correzione
    con JOSM lo sposta in species o genus (il consiglio su taxon=* c'è comunque, index.html);
    hint_txl: con hint_tx, i taxon:xx dell'albero ("taxon:en=Rowan" separati da "\n"): la correzione li sposta in
    species:xx o genus:xx. Se quel tag c'è già con un altro valore, né hint_tx né hint_txl;
    tx_base, tx_ssp, tx_var, tx_cv, tx_var_ok: taxon=* con il nome di una sottospecie (taxon_infra) -> come sp_base,
    sp_ssp, sp_var, sp_cv e sp_var_ok per species=*, qui sotto: la scheda propone species e taxon:subspecies (con
    taxon:variety e taxon:cultivar) al posto di taxon. tx_base_b: 1 se la specie non è nella lista wiki; tx_keys: i tag
    dell'albero che senza taxon resterebbero da soli (taxon:xx, TAXON_LINKED), separati da ";": con questi la correzione
    con JOSM non c'è;
    hint_ts: taxon:species (con il solo epiteto, il genere da taxon:genus o genus) che è una specie (taxon_species) ->
    "nome" o "nome|b" come hint_tx; hint_tsl: "taxon:genus=Pinus\ntaxon:species=nigra", i tag che la correzione con JOSM
    toglie (scrive species se manca). Non se hint_tx propone un'altra specie;
    hint_ne: name:en con l'iniziale minuscola -> il valore (index.html propone la maiuscola);
    hint_la: species:la (nome latino, almeno due parole) senza species, e senza un genus di un altro genere -> il nome
    della lista wiki con lo stesso genere ed epiteto o, se non c'è, il valore (la correzione con JOSM lo scrive in
    species, species:la resta);
    hint_hx: species è un ibrido della lista scritto senza il segno × (HYBRID_ALIAS) -> il nome della lista (la
    correzione con JOSM lo scrive in species);
    hint_sy: species è un sinonimo di whitelist.json che indica una sottospecie o una varietà (SYNONYM_SSP) -> il nome
    intero: la correzione con JOSM scrive in species la specie e in taxon:subspecies la sottospecie (in taxon:variety
    la varietà);
    hint_nl: 1 se species ha la forma di una specie ma non è nella lista wiki (not_in_list): la scheda invita ad
    aggiungerla alla lista o, se è un sinonimo, a segnalarla con una issue. Non sui ceppi; to_feature lo toglie se c'è
    un errore sul nome (SPECIES_NAME_ISSUES);
    hint_nm: name=* è il nome comune di una specie, senza species=* ma con genus=* dello stesso genere (name_taxon)
    -> "species|nome": la correzione aggiunge species e lascia name (senza nessun tag del taxon, o con un taxon
    diverso, sono i check name_taxon_missing e name_taxon_mismatch);
    hint_gl: genus:xx senza genus (genus_lang_genus) -> "genus:ru=Берёза|Betula": la correzione aggiunge genus;
    hint_nt: note=* (anche NOTE) -> righe "chiave=valore" separate da "\n" (issue #85);
    hint_imp_u: source=* di un import non documentato (scripts/imports.json) -> il valore;
    hint_imp_d: source=* di un import documentato -> "valore|pagina della wiki"; per una chiave di documented_ref
    (ref:bukea…) -> "valore|pagina della wiki|chiave";
    hint_mc: ref:masaf senza masaf:criteria -> i criteri dell'elenco MASAF (masaf_trees.json) per quei codici;
    hint_mf: solo nelle regioni italiane e non sui ceppi, codici di ref:masaf iscritti nell'elenco con le coordinate a
    più di MASAF_FAR_KM dall'albero (pos = [lon, lat]) -> righe "codice|km|comune dell'elenco" separate da "\n";
    hint_ip: image=* è una pagina web di un sito di IMAGE_PAGE_SITES, non il file dell'immagine -> il sito;
    hint_mly: quella pagina è una foto di Mapillary e manca mapillary=* -> l'identificativo della foto (la correzione
    con JOSM lo sposta in mapillary);
    hint_ms: solo nelle regioni italiane, albero senza denotation=natural_monument/landmark né ref:masaf con la
    circonferenza (taggata, o da diameter) almeno pari alla soglia MASAF della specie -> "circonferenza|soglia" in m;
    non per i membri di un insieme omogeneo MASAF (osm_id in MASAF_GROUPS), che valgono già come monumentali;
    sp_base, sp_var, sp_cv, sp_abbr, sp_ssp: species con una varietà ("var. epiteto"), una cultivar (tra virgolette, o
    senza dopo una specie della lista), una sottospecie ("subsp. epiteto") o il genere abbreviato (species_infra, issue
    #68) -> species senza sottospecie, varietà e cultivar e con il genere per esteso, la varietà (il nome intero,
    "Quercus robur var. fastigiata", come la sottospecie), la cultivar, 1 se il
    genere era abbreviato, il nome della sottospecie (le ultime quattro solo se ci sono). La scheda mostra sottospecie,
    varietà e cultivar in righe a parte e consiglia taxon:subspecies, taxon:variety e taxon:cultivar (index.html). sp_base_wd, sp_base_lt, sp_base_lc: species:wikidata, leaf_type e leaf_cycle che mancano, per
    sp_base (species_lang_extras): la correzione li aggiunge insieme. sp_gen al posto di sp_base: species è un genere
    della lista con la sola cultivar ("Magnolia 'Susan'") -> il genere; la correzione toglie species. sp_var_ok: 1 se
    la varietà è un taxon di rango varietà di wikidata_taxa.json (known_variety); senza, la scheda dà il consiglio con
    l'invito a controllare che non sia una cultivar, e nessuna correzione.
    hint_mw: genus=* di un genere con una sola specie vivente (MONOTYPIC), senza species né species:wikidata -> il
    QID della specie (la correzione con JOSM lo aggiunge con species);
    hint_inat_sp, hint_inat_ifr, hint_inat_dead, hint_inat_sex, hint_inat_acc: dalle osservazioni di iNaturalist
    (inat_hints);
    hint_wd_nb: l'elemento di wikidata=* è un albero, nella regione solo questo nodo lo ha, e su Wikidata non ha P11693
    («OpenStreetMap node ID», wikidata_node_links) -> "QID;…". Se P11693 indica altri nodi è il check
    wikidata_other_node;
    hint_wd_img, hint_wd_win, hint_wd_sph: l'elemento di wikidata=* è un albero e non ha l'immagine (P18), la veduta
    invernale (P5252) o l'immagine sferica (P4640), e l'albero ha una foto adatta (wikidata_photo_hints);
    hint_wd_val: all'elemento di wikidata=* manca un valore che i tag danno (wikidata_value_gaps) -> righe
    "QID|species,sex,circumference…" separate da "\n", con le chiavi dei tag. Su Wikidata si può aggiungere con una fonte
    compatibile con la sua licenza (i dati di OSM non lo sono);
    hint_pa: senza panoramax=* né chiavi numerate (panoramax:0…), ma con foto di Panoramax annotate sul nodo (PANO_NODE)
    e scattate in primavera (pano_spring) -> la foto da proporre per panoramax (pano_pick); tutte le annotate sono in
    pano_a."""
    out = {}
    if infra := species_infra(str(t.get("species") or "").strip(), str(t.get("genus") or "").strip()):
        only_genus = len(name_words(infra[0])) == 1
        out["sp_gen" if only_genus else "sp_base"] = infra[0]
        # la varietà con il nome intero, come la sottospecie e come la scrivono quasi tutti in taxon:variety
        # ("Quercus robur var. fastigiata", "Pinus nigra subsp. laricio var. calabrica")
        var = f"{infra[4] or infra[0]} var. {infra[1]}" if infra[1] else ""
        out.update({k: v for k, v in (("sp_var", var), ("sp_cv", infra[2]), ("sp_abbr", int(infra[3])),
                                      ("sp_ssp", infra[4])) if v})
        # la varietà di una sottospecie: "Pinus nigra subsp. laricio var. calabrica"
        if infra[1] and known_variety(infra[4] or infra[0], infra[1]):
            out["sp_var_ok"] = 1
        if not only_genus:
            out.update(species_lang_extras(t, infra[0], "sp_base_"))
    if ip := image_page(t):
        out["hint_ip"] = ip[0]
        if ip[1] and "mapillary" not in t:
            out["hint_mly"] = ip[1]
    if imp := import_source(t):
        if imp[0] == "d":
            out["hint_imp_d"] = f"{imp[1]}|{imp[2]}" + (f"|{imp[3]}" if imp[3] != "source" else "")
        else:
            out["hint_imp_u"] = imp[1]
    den = {x.strip() for x in str(t.get("denotation", "")).split(";")}
    sp_bin = binomial(t.get("species") or "") if ";" not in str(t.get("species", "")) else ""
    if (IN_ITALY and t.get("natural") == "tree" and not t.get("ref:masaf") and "landmark" not in den
            and not is_natural_monument(t) and not masaf_member(osm_id) and (min_cm := MASAF_MIN_CIRC.get(sp_bin))):
        c, _ = circ_value(t)
        if c is not None and c * 100 >= min_cm:
            out["hint_ms"] = f"{round(c, 2):g}|{min_cm / 100:g}"
    if t.get("ref:masaf") and "masaf:criteria" not in t:
        cr = {c for raw in str(t["ref:masaf"]).split(";") for c in MASAF_CRITERIA_OF.get(masaf_code(raw), [])}
        if cr:
            out["hint_mc"] = ",".join(sorted(cr, key=MASAF_ORDER.index))
    if pos and IN_ITALY and t.get("ref:masaf") and t.get("natural") != "tree_stump":
        far = []
        for raw in dict.fromkeys(x.strip() for x in str(t["ref:masaf"]).split(";") if x.strip()):
            if (mp := MASAF_POS_OF.get(masaf_code(raw))) and (km := distance_m(pos, mp[:2]) / 1000) > MASAF_FAR_KM:
                far.append(f"{raw}|{km:.1f}|{mp[2]}")
        if far:
            out["hint_mf"] = "\n".join(far)
    sit = [x.strip() for x in str(t.get("species:it", "")).split(";") if x.strip()]
    if any(x[:1].islower() for x in sit):
        out["hint_it"] = ";".join(x[:1].upper() + x[1:] for x in sit)
    if (ne := str(t.get("name:en") or "")).lstrip(" ×")[:1].islower():
        out["hint_ne"] = ne
    if (nmt := name_taxon(t)) and nmt[2] == "hint":
        out["hint_nm"] = "|".join(nmt[:2])
    if gl := genus_lang_genus(t):
        out["hint_gl"] = gl
    if nt := keys_named(t, "note"):     # note=*: righe "chiave=valore" separate da "\n" (issue #85)
        out["hint_nt"] = "\n".join(f"{k}={v}" for k, v in nt)
    if tp := taxon_precise(t):
        # taxon:xx (nome in una lingua) resterebbe senza taxon: passa in species:xx / genus:xx. Se quel tag c'è già con
        # un altro valore la proposta non sarebbe certa: nessun consiglio
        lang = [(k, str(v).strip()) for k, v in t.items() if k.startswith("taxon:") and lang_key(TAXON_LANG, k)]
        if not any(str(t.get(f"{tp[0]}:{k[6:]}") or "").strip() not in ("", v) for k, v in lang):
            out["hint_tx"] = "|".join(tp)
            if lang:
                out["hint_txl"] = "\n".join(f"{k}={v}" for k, v in sorted(lang))
    # sottospecie in taxon=*: la specie va in species e la sottospecie in taxon:subspecies. Non se la specie dell'albero
    # su Wikidata è un'altra (come per hint_tx, in fondo)
    if (ti := taxon_infra(t)) and (str(t.get("species") or "").strip() or not (
            wikidata_tree_species(t) or wikidata_tree_species({**t, "taxon": ti[0]}))):
        out.update({k: v for k, v in (
            ("tx_base", ti[0]), ("tx_base_b", int(ti[1])), ("tx_ssp", ti[2]), ("tx_var", ti[3]), ("tx_cv", ti[4]),
            ("tx_var_ok", int(bool(ti[3]) and known_variety(ti[2], ti[3].split()[-1]))),
            ("tx_keys", ";".join(sorted(k for k in t if k in TAXON_LINKED or lang_key(TAXON_LANG, k))))) if v})
    # taxon:species (con taxon:genus): la specie va in species, i due tag si tolgono. Non se taxon=* propone un'altra specie
    if ((ts := taxon_species(t)) and out.get("tx_base", ts[0]) == ts[0]
            and not (str(out.get("hint_tx", "")).startswith("species|") and out["hint_tx"].split("|")[1] != ts[0])):
        out["hint_ts"] = ts[0] + (f"|{ts[1]}" if ts[1] else "")
        out["hint_tsl"] = "\n".join(f"{k}={v}" for k, v in ts[2])
    sp = (t.get("species") or "").strip()
    if la := species_la_name(t):     # species:la senza species
        out["hint_la"] = la
    if not sp and not t.get("genus"):
        for q in qids(t, "wikidata"):
            names = [n for tx in WD_ITEMS.get(q, {}).get("taxa", []) if not rank_problem("species:wikidata", tx)
                     for n in taxon_names(tx) if species_name(n)]
            if taxon_status(q) is not True and names:
                out["hint_sp"] = names[0]
                break
    # l'elemento Wikidata dell'albero indica solo il genere della specie taggata: lo si potrebbe precisare su Wikidata
    if sp and ";" not in sp and species_name(sp):
        for q in qids(t, "wikidata"):
            names = [n for tx in WD_ITEMS.get(q, {}).get("taxa", []) for n in taxon_names(tx)]
            if taxon_status(q) is not True and (g := wd_tree_genus_only(names, {binomial(sp)})):
                out["hint_wg"] = f"{q}|{g}"
                break
    # l'elemento di wikidata=* non ha P11693: la modifica è su Wikidata
    if nb := [q for q, ns in wikidata_node_links(t, osm_id)[0] if not ns]:
        out["hint_wd_nb"] = ";".join(nb)
    # l'elemento di wikidata=* non ha P18, P5252 o P4640 e l'albero ha una foto adatta: la modifica è su Wikidata
    out.update(wikidata_photo_hints(t, osm_id, pos))
    # l'elemento di wikidata=* non ha la specie, una misura… che i tag danno: la modifica è su Wikidata
    if gaps := wikidata_value_gaps(t, issues):
        out["hint_wd_val"] = "\n".join(f"{q}|{','.join(ks)}" for q, ks in gaps)
    # foto di Panoramax annotate sul nodo, e il nodo non ha panoramax=* né chiavi numerate: la correzione aggiunge
    # panoramax=* con una di quelle, solo se è scattata in primavera (pano_spring: panoramax=* ha di solito una foto, che
    # rappresenti bene l'albero)
    if not panoramax_keys(t) and (ann := pano_spring(panoramax_photo_ids(t, osm_id), pos)):
        out["hint_pa"] = pano_pick(ann)
    # elemento Wikidata della voce di species:wikipedia, se è una specie (un taxon non di rango genere o superiore)
    wq = wikipedia_qid(t) if t.get("species:wikipedia") else None
    if wq and (taxon_status(wq) is not True or rank_problem("species:wikidata", wq)):
        wq = None
    # ibrido della lista scritto senza × (HYBRID_ALIAS): la forma della lista
    if sp and ";" not in sp and (hx := HYBRID_ALIAS.get(norm_species(sp))) and sp != hx:
        out["hint_hx"] = hx
    # sinonimo di una sottospecie o di una varietà (SYNONYM_SSP): species della lista e taxon:subspecies o taxon:variety
    if sp and ";" not in sp and (sy := SYNONYM_SSP.get(norm_species(sp))):
        out["hint_sy"] = sy
    if sp and t.get("natural") != "tree_stump" and not_in_list(sp):
        out["hint_nl"] = 1
    if (not sp and "species:wikidata" not in t and (mono := MONOTYPIC.get(str(t.get("genus") or "").strip()))
            and (q := list_qid(mono) or cached_species_qid(mono))):
        out["hint_mw"] = q
    if sp and "species:wikidata" not in t and (q := list_qid(sp)):
        out["hint_sw"] = q
    elif wq and "species:wikidata" not in t:
        out["hint_wp"] = wq
    if not sp:
        for q in qids(t, "species:wikidata"):
            # un elemento di rango genere o superiore non dà un valore per species (lo segnala già wikidata_rank)
            if (taxon_status(q) is True and not rank_problem("species:wikidata", q)
                    and (names := [n for n in taxon_names(q) if species_name(n)])):
                out["hint_sn"] = names[0]
                break
        if wq and "hint_sn" not in out and (names := [n for n in taxon_names(wq) if species_name(n)]):
            out["hint_wn"] = names[0]
    # la specie dall'elemento Wikidata dell'albero solo se nessun tag dell'albero ne propone una (species:wikidata,
    # species:wikipedia, species:la, taxon, name): uguale sarebbe un doppione, diversa un consiglio in conflitto
    if "hint_sp" in out and (any(k in out for k in ("hint_sn", "hint_wn", "hint_la", "hint_ts", "tx_base"))
                             or any(str(out.get(k, "")).startswith("species|") for k in ("hint_tx", "hint_nm"))):
        del out["hint_sp"]
    # la specie dell'albero su Wikidata è diversa da quella dei tag (errore wikidata_tree_species): nessun consiglio
    # propone un valore per species, va scelto dopo una verifica sul posto
    out.update(inat_hints(t, osm_id))   # dalle osservazioni di iNaturalist (hint_inat_*)
    if not sp and wikidata_tree_species(t):
        for k in ("hint_sp", "hint_sn", "hint_wn", "hint_la", "hint_ts", "hint_tsl"):
            out.pop(k, None)
        if str(out.get("hint_tx", "")).startswith("species|"):     # resta il consiglio su taxon, senza un nome
            out.pop("hint_tx")
            out.pop("hint_txl", None)
        if str(out.get("hint_nm", "")).startswith("species|"):
            out.pop("hint_nm")
    return out


def wikidata_ended(t):
    """[(QID, anno)] degli elementi di wikidata=* che sono alberi (TREE_CLASSES o istanza di un taxon) e su Wikidata
    hanno una data di fine: scioglimento (P576), fine (P582) o morte (P570). Anno "" se la data è «valore
    sconosciuto». Mai sui ceppi (natural=tree_stump). Le voci della cache scritte prima, senza "end", non contano."""
    if t.get("natural") == "tree_stump":
        return []
    return [(q, e["end"]) for q in qids(t, "wikidata")
            if "end" in (e := WD_ITEMS.get(q, {})) and e.get("tree") and taxon_status(q) is not True]


def wikidata_heritage(t):
    """[(QID, [etichetta it, etichetta en])] se l'elemento di wikidata=* è un albero (TREE_CLASSES) e ha una tutela
    (P1435) che non è in HERITAGE_NOT_NATURAL, e manca denotation=natural_monument (anche con monument=tree, issue
    #95). L'etichetta è quella della prima tutela che resta. Le voci della cache scritte prima, senza "tree", contano
    ancora (si rileggono al prossimo aggiornamento della regione)."""
    if "natural_monument" in [x.strip() for x in str(t.get("denotation", "")).split(";")]:
        return []
    out = []
    for q in qids(t, "wikidata"):
        if taxon_status(q) is True or WD_ITEMS.get(q, {}).get("tree") is False:
            continue
        her = [h for h in WD_ITEMS.get(q, {}).get("heritage", []) if not (len(h) > 2 and h[2] in HERITAGE_NOT_NATURAL)]
        if her:
            out.append((q, her[0][:2]))
    return out


def wikidata_extras(t, wd_ok=True):
    """Proprietà per la scheda: "sp_q", il QID della specie da cui il sito prende il nome comune nelle tabelle
    data/species-names/<lingua>.json (save_species_names), se ha un nome comune in almeno una lingua di NAME_LANGS, e
    voci di Wikipedia dell'albero (elemento di wikidata=*). La specie è quella di species:wikidata se è corretto
    (wd_ok), altrimenti quella della lista wiki per il valore di species. I file scritti prima hanno al posto di
    sp_q i nomi "sp_it" e "sp_en": la pagina li usa ancora finché la regione non si aggiorna."""
    p = {}
    sp = (t.get("species") or "").strip()
    q = (qids(t, "species:wikidata")[:1] if wd_ok else []) or [list_qid(sp)]
    if q[0] and any(common_name(q[0], lang) for lang in NAME_LANGS):
        p["sp_q"] = q[0]
    for q in qids(t, "wikidata")[:1]:
        for lang, url in WD_ITEMS.get(q, {}).get("wp", {}).items():
            p["wp_" + lang] = url
    return p


# --- Link rotti: image, website, url (indirizzi http) e file di Commons (wikimedia_commons=File:…) ---
# Stato in data/url_status.json: {"<url o commons:File:…>": {"s": stato, "d": "AAAA-MM-GG"}}; ogni link si
# ricontrolla dopo URL_RECHECK_DAYS giorni. Si segnalano solo i link sicuramente rotti (404, 410, dominio
# inesistente, file di Commons mancante): 403, 429, errori del server e timeout sono spesso blocchi verso i
# programmi automatici, non link rotti.
URL_FILE = DATA / "url_status.json"
URL_STATUS = load_json(URL_FILE)
URL_RECHECK_DAYS = 30
URL_KEYS = ("image", "website", "url")
URL_BROKEN = {"404", "410", "dns", "missing"}
URL_WORKERS = 8        # siti controllati in parallelo; i link dello stesso sito uno alla volta
URL_PAUSE = 0.5        # s tra due link dello stesso sito
# link di uno stesso sito controllati al massimo in un aggiornamento di una regione: i link dello stesso sito vanno
# uno alla volta, e una regione con migliaia di link di un sito (Armenia: ~7000 su yerevan.treemaps.app) terrebbe
# ferma l'Action per ore. Prima quelli mai controllati, poi i più vecchi; gli altri si controllano negli
# aggiornamenti successivi (un link non controllato non si segnala come rotto)
URL_HOST_MAX = 100
COMMONS_API = "https://commons.wikimedia.org/w/api.php"


def link_urls(t):
    """[(chiave, url)] degli indirizzi http in image, website e url (anche più valori separati da ';')."""
    if "image" not in t and "website" not in t and "url" not in t:
        return []
    return [(k, u) for k in URL_KEYS for u in (x.strip() for x in str(t.get(k, "")).split(";")) if URL.match(u)]


def commons_files(t):
    """File di Commons in wikimedia_commons (le categorie no)."""
    if "wikimedia_commons" not in t:
        return []
    return [x.strip() for x in str(t.get("wikimedia_commons", "")).split(";") if x.strip().startswith("File:")]


# Pagina di un file su Commons in image=* (https://commons.wikimedia.org/wiki/File:…, anche con il prefisso
# File: in un'altra lingua)
COMMONS_FILE_URL = re.compile(r"^https?://commons\.(?:m\.)?wikimedia\.org/wiki/[^/:?#]+:([^?#]+)", re.I)
# Indirizzo del file su upload.wikimedia.org, anche di una miniatura (…/commons/thumb/a/ab/<file>/800px-<file>): come
# COMMONS_UPLOAD in index.html (consiglio su wikimedia_commons)
COMMONS_UPLOAD_URL = re.compile(r"^https?://upload\.wikimedia\.org/wikipedia/commons/(?:thumb/)?[0-9a-f]/[0-9a-f]{2}/([^/?#]+)",
                                re.I)
# image=File:… : il nome di un solo file di Commons (come COMMONS_NAME e imageInfo in index.html)
COMMONS_IMAGE_NAME = re.compile(r"^\s*File:([^;]+?)\s*$")


def commons_photo_files(t):
    """File di Commons collegati all'albero: wikimedia_commons=File:…, image=File:… e image=* che punta alla pagina
    di un file su Commons o al file stesso su upload.wikimedia.org; titoli "File:…" con gli spazi al posto dei
    trattini bassi, senza doppioni."""
    if "wikimedia_commons" not in t and "image" not in t:
        return []
    out =[f.replace("_", " ") for f in commons_files(t)]
    if m := COMMONS_IMAGE_NAME.match(str(t.get("image", ""))):
        out.append("File:" + m.group(1).replace("_", " "))
    for u in str(t.get("image", "")).split(";"):
        if m := COMMONS_FILE_URL.match(u.strip()) or COMMONS_UPLOAD_URL.match(u.strip()):
            out.append("File:" + unquote(m.group(1)).replace("_", " ").strip())
    return list(dict.fromkeys(out))


# Siti che in image=* danno una pagina web e non il file dell'immagine (consiglio hint_ip). Si confronta il nome del
# sito senza «www.» né «m.»; quelli con il punto davanti valgono anche per i sottodomini (it.wikiloc.com). Non
# i.imgur.com, live.staticflickr.com, images.mapillary.com, drive.google.com/uc: danno il file. Google Foto
# (photos.app.goo.gl, photos.google.com) è accettato: è il valore più usato negli alberi, con la foto condivisa
IMAGE_PAGE_SITES = ("drive.google.com", "goo.gl", "maps.app.goo.gl",
                    "mapillary.com", "flickr.com", "geograph.org.uk", "imgur.com", ".wikiloc.com", "twitter.com",
                    "x.com", "facebook.com", "instagram.com", "1drv.ms", "onedrive.live.com", ".wikipedia.org")
# Pagina di una foto di Mapillary: …/map/im/<chiave> o …/app/?…pKey=<id> (consiglio hint_mly)
MAPILLARY_PAGE = re.compile(r"^https?://(?:www\.)?mapillary\.com/(?:map/im/([A-Za-z0-9_-]+)|app/?\?(?:[^#]*&)?pKey=([A-Za-z0-9_-]+))",
                            re.I)


def image_page(t):
    """(sito, identificativo della foto di Mapillary o "") se image=* (un solo valore) è una pagina di un sito di
    IMAGE_PAGE_SITES, altrimenti None."""
    v = str(t.get("image") or "").strip()
    if not v or ";" in v or not URL.match(v):
        return None
    u = urlparse(v)
    host = re.sub(r"^(?:www\.|m\.)", "", (u.hostname or "").lower())
    if host == "drive.google.com" and u.path.startswith("/uc"):
        return None
    for s in IMAGE_PAGE_SITES:
        if host == s.lstrip(".") or (s.startswith(".") and host.endswith(s)):
            m = MAPILLARY_PAGE.match(v)
            return host, (m.group(1) or m.group(2)) if m else ""
    return None


# Voce di Wikipedia in website=* o url=*: https://<lingua>.wikipedia.org/wiki/<titolo> (anche il sito per cellulari)
WIKIPEDIA_URL = re.compile(r"^https?://([a-z][a-z-]{1,11})\.(?:m\.)?wikipedia\.org/wiki/([^?#]+)", re.I)


def website_wikipedia(t):
    """(chiave, "lingua:Titolo") se website=* o url=* (un solo valore) è una voce di Wikipedia (check
    website_wikipedia: per le voci c'è wikipedia=*), altrimenti None."""
    for k in ("website", "url"):
        v = str(t.get(k) or "").strip()
        if ";" not in v and (m := WIKIPEDIA_URL.match(v)):
            title = unquote(m.group(2)).replace("_", " ").strip()
            if title and "|" not in title:
                return k, f"{m.group(1).lower()}:{title}"
    return None


def url_state(u):
    """Stato di un indirizzo: il codice HTTP finale, "dns" se il dominio non esiste, oppure timeout/conn/err."""
    try:
        r = requests.head(u, allow_redirects=True, timeout=15, headers=HEADERS)
        if r.status_code in (400, 403, 405, 501):   # alcuni siti non accettano HEAD: si riprova con GET
            r = requests.get(u, allow_redirects=True, timeout=15, headers=HEADERS, stream=True)
            r.close()
        return str(r.status_code)
    except requests.exceptions.Timeout:
        return "timeout"
    except requests.exceptions.ConnectionError as e:
        msg = str(e)
        return "dns" if any(x in msg for x in ("NameResolution", "Failed to resolve", "getaddrinfo failed",
                                                "Name or service not known", "nodename nor servname")) else "conn"
    except Exception:
        return "err"


def update_url_cache(elements):
    """Controlla i link e i file di Commons usati e non ancora verificati (o verificati da più di
    URL_RECHECK_DAYS giorni); aggiorna e salva data/url_status.json."""
    today = datetime.date.today()
    stale = lambda key: key not in URL_STATUS or (today - datetime.date.fromisoformat(URL_STATUS[key]["d"])).days >= URL_RECHECK_DAYS
    tags = [el.get("tags", {}) for el in elements]
    urls = sorted({u for t in tags for _, u in link_urls(t) if stale(u)})
    files = sorted({f for t in tags for f in commons_files(t) if stale("commons:" + f)})
    by_host = collections.defaultdict(list)
    for u in urls:
        by_host[urlparse(u).hostname or ""].append(u)
    left = {}   # sito -> link rimandati al prossimo aggiornamento (URL_HOST_MAX)
    for host, lst in by_host.items():
        if len(lst) > URL_HOST_MAX:
            lst.sort(key=lambda u: (u in URL_STATUS, URL_STATUS.get(u, {}).get("d", "")))   # mai controllati, poi i più vecchi
            left[host] = len(lst) - URL_HOST_MAX
            del lst[URL_HOST_MAX:]
    urls = sorted(u for lst in by_host.values() for u in lst)

    def check_host(host_urls):
        out = {}
        for u in host_urls:
            out[u] = url_state(u)
            time.sleep(URL_PAUSE)
        return out

    with concurrent.futures.ThreadPoolExecutor(URL_WORKERS) as ex:
        for res in ex.map(check_host, by_host.values()):
            URL_STATUS.update({u: {"s": s, "d": today.isoformat()} for u, s in res.items()})
    i = 0   # file già chiesti
    for batch in title_batches(files):   # file di Commons: fino a 50 titoli per richiesta all'API
        try:
            r = requests.get(COMMONS_API, headers=HEADERS, timeout=60, params={
                "action": "query", "titles": "|".join(batch), "format": "json", "formatversion": 2})
            r.raise_for_status()
            q = r.json()["query"]
            norm = {n["from"]: n["to"] for n in q.get("normalized", [])}
            missing = {p["title"] for p in q.get("pages", []) if p.get("missing") or p.get("invalid")}
            for f in batch:
                URL_STATUS["commons:" + f] = {"s": "missing" if norm.get(f, f) in missing else "ok", "d": today.isoformat()}
        except Exception as e:
            warn(f"Commons non risponde ({str(e)[:150]}): {len(files) - i} file restano da verificare")
            break
        i += len(batch)
    # coordinate dei file di Commons collegati (check commons_far): "geo:File:…" → {"c": [lat, lon, tipo] o
    # [], "t": giorno di scatto o "", "d": data}; tipo "object" (posizione del soggetto, se c'è) o "camera" (posizione
    # di scatto); il giorno di scatto (DateTimeOriginal, photo_day) serve alle foto recenti del feed (save_feed)
    # anche le foto (P18) degli elementi di wikidata=* senza coordinate proprie (check wikidata_photo_far)
    # le voci scritte prima del giorno di scatto (senza "t") si rileggono subito
    geo = sorted({f for t in tags for f in commons_photo_files(t) + [f for _, f in wikidata_photos(t)]
                  if stale("geo:" + f) or "t" not in URL_STATUS["geo:" + f]})
    i = 0   # file già chiesti
    for batch in title_batches(geo):
        try:
            r = requests.get(COMMONS_API, headers=HEADERS, timeout=60, params={
                "action": "query", "titles": "|".join(batch), "prop": "coordinates|imageinfo", "coprimary": "all",
                "colimit": "max", "iiprop": "extmetadata", "iiextmetadatafilter": "DateTimeOriginal", "uselang": "en",
                "format": "json", "formatversion": 2})
            r.raise_for_status()
            q = r.json()["query"]
            back = {n["to"]: n["from"] for n in q.get("normalized", [])}
            found, taken = {}, {}
            for pg in q.get("pages", []):
                cs = pg.get("coordinates", [])
                c = next((x for x in cs if not x.get("primary")), None) or next(iter(cs), None)
                if c:
                    found[back.get(pg["title"], pg["title"])] = [c["lat"], c["lon"], "camera" if c.get("primary") else "object"]
                meta = ((pg.get("imageinfo") or [{}])[0].get("extmetadata") or {}).get("DateTimeOriginal") or {}
                taken[back.get(pg["title"], pg["title"])] = photo_day(meta.get("value"))
            for f in batch:
                URL_STATUS["geo:" + f] = {"c": found.get(f, []), "t": taken.get(f, ""), "d": today.isoformat()}
        except Exception as e:
            warn(f"Commons non risponde ({str(e)[:150]}): coordinate di {len(geo) - i} file restano da leggere")
            break
        i += len(batch)
        time.sleep(URL_PAUSE)
    if geo:
        print(f" coordinate lette per {len(geo)} file di Commons")
    if urls or files or geo:
        broken = sum(1 for k in urls + ["commons:" + f for f in files] if URL_STATUS.get(k, {}).get("s") in URL_BROKEN)
        print(f" link controllati: {len(urls)} indirizzi, {len(files)} file di Commons ({broken} rotti)")
    if left:
        print(f" link rimandati al prossimo aggiornamento (al massimo {URL_HOST_MAX} per sito): "
              + ", ".join(f"{h} {n}" for h, n in sorted(left.items(), key=lambda x: -x[1])))
    if urls or files or geo:
        URL_FILE.write_text(json.dumps(URL_STATUS, indent=0, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def photo_day(v):
    """Giorno di scatto (AAAA-MM-GG) da una data com'è scritta da Commons (DateTimeOriginal, anche con HTML attorno o
    «2023:05:12 10:22»), Panoramax o Fotoshi; "" se non c'è o non è plausibile (prima del 1990 o nel futuro)."""
    s = re.sub(r"<[^>]*>", " ", str(v or ""))
    try:
        if m := re.search(r"((?:19|20)\d\d)[-:/.](\d\d)[-:/.](\d\d)", s):
            d = datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        # Commons in inglese (uselang=en): «17 May 2024», «May 17, 2024»
        elif m := re.search(r"\b(\d{1,2}) ([A-Za-z]{3,9}),? ((?:19|20)\d\d)\b", s):
            d = datetime.date(int(m.group(3)), MONTHS_EN[m.group(2)[:3].lower()], int(m.group(1)))
        elif m := re.search(r"\b([A-Za-z]{3,9}) (\d{1,2}),? ((?:19|20)\d\d)\b", s):
            d = datetime.date(int(m.group(3)), MONTHS_EN[m.group(1)[:3].lower()], int(m.group(2)))
        else:
            return ""
    except (ValueError, KeyError):
        return ""
    return d.isoformat() if datetime.date(1990, 1, 1) <= d <= datetime.date.today() + datetime.timedelta(days=1) else ""


MONTHS_EN = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov",
                                         "dec"), 1)}


# Autore, licenza e giorno di scatto delle foto di Fotoshi (fotoshi:photo e i tag precedenti, e le foto dei candidati di
# update_fotoshi_candidates.py): da photo_metadata dell'elenco con chiave di Fotoshi (fetch_snapshot, variabile
# FOTOSHI_DENDROSM_URL e segreto FOTOSHI_DENDROSM_TOKEN delle Action). Il sito non può leggerli (serve la chiave),
# quindi restano in data/fotoshi.json ({"<id>": {"author": …, "license": …, "c": AAAA-MM-GG o "" se manca}}), letti
# una volta sola. Senza la variabile e il segreto (in locale) la cache resta com'è.
FOTOSHI_FILE = DATA / "fotoshi.json"
FOTOSHI = load_json(FOTOSHI_FILE)
FOTOSHI_ID = re.compile(r"^[A-Za-z0-9_-]{10,}$")
FOTOSHI_BATCH = 1000   # foto per richiesta
# Tag della foto di Fotoshi in ordine di precedenza (come fotoshiId in index.html).
FOTOSHI_KEYS = ("fotoshi:photo", "image:fotoshi", "fotoshi")


def fotoshi_tag(t):
    """(chiave, valore) della foto di Fotoshi dell'albero (fotoshi:photo=*, poi i tag precedenti), o (None, "")."""
    for k in FOTOSHI_KEYS:
        if v := str(t.get(k, "")).strip():
            return k, v
    return None, ""


def merge_fotoshi_metadata(snapshot, ids):
    """Scrive in FOTOSHI e in data/fotoshi.json autore, licenza e giorno di scatto delle foto ids, da photo_metadata
    dell'elenco di Fotoshi; le altre foto dell'elenco non si salvano. Una foto che manca, senza licenza o con campi di
    un tipo inatteso resta com'era (da leggere la volta dopo). Il giorno di scatto si riduce ad AAAA-MM-GG anche se
    arriva con l'ora o in un'altra forma (photo_day), "" se manca o non si legge; senza autore resta quello già in
    cache. Dà il numero di foto cambiate; ValueError se l'elenco non ha photo_metadata."""
    metadata = snapshot.get("photo_metadata")
    if not isinstance(metadata, dict):
        raise ValueError("Missing Fotoshi photo metadata")
    changed = 0
    for pid in sorted(set(ids)):
        value = metadata.get(pid)
        if not isinstance(value, dict) or not {"author", "license", "capture_date"} <= value.keys():
            continue
        author, lic = value["author"], value["license"]
        if (author is not None and not isinstance(author, str)) or not isinstance(lic, str) or not lic.strip():
            continue
        old = FOTOSHI.get(pid) or {}
        row = {"author": (author or "").strip() or old.get("author", ""), "license": lic.strip(),
               "c": photo_day(value["capture_date"])}
        if old != row:
            FOTOSHI[pid] = row
            changed += 1
    if changed:
        FOTOSHI_FILE.write_text(json.dumps(FOTOSHI, indent=0, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    return changed


def fotoshi_incomplete(pid):
    """Vero se la foto di Fotoshi non ha in cache autore, licenza o giorno di scatto (anche "": non si sa)."""
    x = FOTOSHI.get(pid) or {}
    return not x.get("author") or not x.get("license") or "c" not in x


def update_fotoshi_cache(elements):
    """Legge da Fotoshi (merge_fotoshi_metadata) autore, licenza e giorno di scatto delle foto degli alberi che non li
    hanno ancora tutti in cache, fino a FOTOSHI_BATCH per richiesta. Se una richiesta non va, restano da leggere."""
    ids = sorted({v for v in (fotoshi_tag(el.get("tags", {}))[1] for el in elements)
                  if FOTOSHI_ID.fullmatch(v) and len(v) <= 128 and fotoshi_incomplete(v)})
    if not ids:
        return
    if not os.environ.get("FOTOSHI_DENDROSM_URL") or not os.environ.get("FOTOSHI_DENDROSM_TOKEN"):
        warn(f"Fotoshi: senza FOTOSHI_DENDROSM_URL e FOTOSHI_DENDROSM_TOKEN {len(ids)} foto restano da leggere")
        return
    done = 0
    for k in range(0, len(ids), FOTOSHI_BATCH):
        batch = ids[k:k + FOTOSHI_BATCH]
        try:
            done += merge_fotoshi_metadata(fetch_fotoshi_snapshot(batch), batch)
        except Exception as e:
            warn(f"Fotoshi non risponde ({str(e)[:120]}): {len(ids) - k} foto restano da leggere")
            break
    if done:
        print(f" Fotoshi: autore, licenza e giorno di scatto letti per {done} foto")


# Foto di Panoramax (panoramax=* e le chiavi numerate, panoramax_ids): giorno di scatto, per le foto recenti del feed
# (save_feed), e foto a 360°, che la
# scheda mostra solo se l'albero non ha altre foto (issue #138; pano360 in to_feature). Dalla ricerca dell'API
# (properties.datetimetz, l'ora del luogo, o datetime; 360° = pers:interior_orientation.field_of_view 360), fino a
# PANORAMAX_BATCH foto per richiesta. Resta in data/panoramax.json ({"<uuid>": {"d": "AAAA-MM-GG" o "" se l'API non la
# dà o non trova la foto, "s": 1 se è a 360°, "l": licenza (properties.license, es. "CC-BY-SA-4.0"; per i consigli
# hint_wd_*)}}), letto una volta sola. Le voci di prima (solo il giorno, una stringa) si
# rileggono, per sapere se sono a 360°
PANORAMAX_FILE = DATA / "panoramax.json"
PANORAMAX = load_json(PANORAMAX_FILE)
PANORAMAX_API = "https://api.panoramax.xyz/api/search"
PANORAMAX_BATCH = 50


def panoramax_day(i):
    """Giorno di scatto della foto di Panoramax i dalla cache ("" se non si conosce)."""
    v = PANORAMAX.get(i)
    return (v.get("d") or "") if isinstance(v, dict) else (v or "")


def panoramax_360(i):
    """Vero se la foto di Panoramax i è a 360° (secondo la cache)."""
    v = PANORAMAX.get(i)
    return isinstance(v, dict) and bool(v.get("s"))


# Foto sferiche (360°) di Commons tra le foto che la scheda può mostrare (card_commons_files): come quelle di
# Panoramax, la scheda le sceglie solo se l'albero non ha altre foto (c360 in to_feature, issue #138). Sferica = larga
# almeno il doppio dell'altezza (2:1, o più larga se tagliata in alto o in basso) e con i metadati delle foto sferiche
# (XMP GPano, ProjectionType=equirectangular, nel commonmetadata dell'API) o con il template {{Pano360}}, come
# gal360Commons in index.html. Resta in data/commons360.json ({"File:…": 1 se sferica, 0 altrimenti o se il file
# non c'è}), letto una volta sola
COMMONS360_FILE = DATA / "commons360.json"
COMMONS360 = load_json(COMMONS360_FILE)


def card_commons_files(t):
    """File di Commons che la scheda può mostrare come sua foto (imageInfo in index.html): wikimedia_commons=File:…,
    image con un file di Commons, l'immagine (P18) e la veduta invernale (P5252) dell'elemento di wikidata=*;
    titoli "File:…" con gli spazi."""
    out = commons_photo_files(t)
    out += ["File:" + f.replace("_", " ") for f in (wikidata_image(t), wikidata_image(t, "winter")) if f]
    return list(dict.fromkeys(out))


def update_commons360_cache(elements):
    """Legge quali file di card_commons_files non ancora in cache sono foto sferiche; aggiorna e salva
    data/commons360.json. Prima larghezza, altezza e {{Pano360}} di tutti, poi i metadati solo dei file larghi."""
    files = sorted({f for el in elements for f in card_commons_files(el.get("tags", {}))} - COMMONS360.keys())
    done = 0
    for batch in title_batches(files):
        try:
            got = {}
            for step in ("size", "meta"):
                ask = [f for f in batch if step == "size" or got.get(f) == "wide"]
                if not ask:
                    break
                params = {"action": "query", "titles": "|".join(ask), "format": "json", "formatversion": 2, "prop": "imageinfo"}
                params.update({"iiprop": "size", "prop": "imageinfo|templates", "tltemplates": "Template:Pano360",
                               "tllimit": "max"} if step == "size" else {"iiprop": "commonmetadata"})
                r = requests.get(COMMONS_API, headers=HEADERS, timeout=60, params=params)
                r.raise_for_status()
                q = r.json()["query"]
                back = {n["to"]: n["from"] for n in q.get("normalized", [])}
                for pg in q.get("pages", []):
                    f, ii = back.get(pg["title"], pg["title"]), (pg.get("imageinfo") or [{}])[0]
                    if step == "size":
                        wide = (ii.get("width") or 0) >= 1.99 * (ii.get("height") or 1e9)
                        got[f] = 1 if wide and pg.get("templates") else "wide" if wide else 0
                    elif any(m.get("name") == "ProjectionType" and m.get("value") == "equirectangular"
                             for m in ii.get("commonmetadata") or []):
                        got[f] = 1
                time.sleep(URL_PAUSE)
        except Exception as e:
            warn(f"Commons non risponde ({str(e)[:150]}): {len(files) - done} file restano da controllare (360°)")
            break
        for f in batch:
            COMMONS360[f] = 1 if got.get(f) == 1 else 0
        done += len(batch)
    if done:
        print(f" Commons: controllati {done} file (foto a 360°: {sum(1 for f in files[:done] if COMMONS360[f])})")
        COMMONS360_FILE.write_text("{\n" + ",\n".join(f"{json.dumps(k, ensure_ascii=False)}: {v}" for k, v in sorted(COMMONS360.items()))
                                   + "\n}\n", encoding="utf-8")


# Foto di Panoramax annotate sugli alberi: su una foto si può disegnare un riquadro attorno a un elemento di OSM
# (annotazione con osm=node/<id>). Valgono come le foto di panoramax=* (panoramax_photo_ids): foto della scheda,
# galleria, Completezza, foto del feed (tree_photos), consigli hint_wd_* e hint_pa, numero di foto della mappa dei monumentali. Il catalogo di tutte
# le istanze (api.panoramax.xyz) cerca nelle annotazioni solo dentro un riquadro piccolo della mappa (con uno grande
# quanto una regione non risponde): si chiede a ogni istanza, una per una, l'elenco delle foto con un'annotazione su un
# elemento qualsiasi (PANO_OSM_FILTER), e si tengono quelle dei nodi che sono alberi.
# - Aggiornamento di una regione (pano_region): solo dentro il riquadro della regione e solo alle istanze che per la
#   tabella scripts/panoramax_instances.json (curata a mano) hanno foto lì: {nome: {"url", "area": la zona a parole,
#   "regions": ["*"] per tutto il mondo, o slug e nomi di gruppo (group_en di regions.json: "France"), [] se copre
#   solo zone senza regioni del tool QA, "skip": true per non chiederla mai}}. Un'istanza senza "regions" (nuova, non
#   ancora nella tabella) si chiede per ogni regione; status.py la segnala.
# - Mappa dei monumentali (pano_world): tutto il mondo, tutte le istanze tranne quelle con "skip", al massimo una
#   volta ogni PANO_WORLD_DAYS giorni; le foto degli alberi della mappa restano in data/panoramax_osm.json.
# Un riquadro che arriva a PANO_OSM_LIMIT foto (il tetto di una risposta) si divide in quattro (pano_search).
# data/panoramax_osm.json: {"instances": {nome: {"url", "first": giorno in cui è comparsa nell'elenco del catalogo,
# "ok": giorno dell'ultima risposta, "err": errore dell'ultima richiesta o "", "down": giorno del primo errore di fila,
# solo finché l'istanza non risponde}}, "world": {"d": giorno dell'ultimo
# scaricamento per la mappa dei monumentali, "photos": {uuid: [id dei nodi]}}}. Giorno di scatto, 360° e licenza di
# ogni foto trovata vanno in data/panoramax.json, come per panoramax=*.
PANO_OSM_FILE = DATA / "panoramax_osm.json"
PANO_OSM = load_json(PANO_OSM_FILE)
PANO_TABLE_FILE = HERE / "panoramax_instances.json"
PANO_INSTANCES = "https://api.panoramax.xyz/api/instances"
PANO_OSM_FILTER = "\"semantics.osm\" IS NOT NULL"
PANO_OSM_LIMIT = 10000     # foto per risposta (il massimo dell'API)
PANO_SPLIT_MAX = 6         # divisioni in quattro di un riquadro al tetto (6: 4096 riquadri al massimo)
PANO_TIMEOUT_SPLIT = 2     # divisioni in quattro di un riquadro che va in timeout (2: 16 riquadri al massimo)
PANO_WORLD_DAYS = 7        # giorni tra due scaricamenti per la mappa dei monumentali
PANO_NODE = {}             # id del nodo -> uuid delle foto annotate (pano_region, pano_world)
OSM_NODE_REF = re.compile(r"^node/(\d+)$")


def panoramax_photo_ids(t, osm_id=None):
    """Foto di Panoramax dell'albero: quelle dei tag (panoramax_ids) e quelle annotate sul nodo osm_id (PANO_NODE)."""
    out = panoramax_ids(t)
    return out + [i for i in PANO_NODE.get(osm_id, []) if i not in out] if osm_id is not None else out


def pano_record(p):
    """Voce di data/panoramax.json dalle properties di una foto dell'API di ricerca."""
    rec = {"d": photo_day(p.get("datetimetz") or p.get("datetime")), "l": str(p.get("license") or "")}
    if str((p.get("pers:interior_orientation") or {}).get("field_of_view")) == "360":
        rec["s"] = 1
    return rec


def pano_spring(ids, pos):
    """Le foto di Panoramax di ids scattate in primavera (consiglio hint_pa): marzo–maggio a nord, settembre–novembre a
    sud (trimestri meteorologici, come la riga «Foto in <stagione>» di Completezza); quelle senza giorno di scatto non
    contano. Tra i tropici (|lat| < TROPIC_LAT), dove le stagioni non si contano, o senza posizione ([lon, lat]): tutte."""
    if not pos or abs(pos[1]) < TROPIC_LAT:
        return list(ids)
    months = ("03", "04", "05") if pos[1] > 0 else ("09", "10", "11")
    return [i for i in ids if panoramax_day(i)[5:7] in months]


def pano_pick(ids):
    """La foto di Panoramax da proporre per panoramax=* (consiglio hint_pa): prima quelle non a 360° (nella scheda si
    vedono meglio), poi la più recente (quelle senza data in fondo), poi l'ordine di ids."""
    return sorted(sorted(ids, key=panoramax_day, reverse=True), key=panoramax_360)[0]   # ordinamenti stabili


def pano_instances():
    """Istanze da chiedere: {nome: {"url", "regions"}}, dall'elenco del catalogo (aggiorna "first" e "url" in
    PANO_OSM) e dalla tabella scripts/panoramax_instances.json ("regions": None se l'istanza non c'è); senza quelle
    con "skip"."""
    today = utc_today().isoformat()
    inst = PANO_OSM.setdefault("instances", {})
    try:
        r = requests.get(PANO_INSTANCES, headers=HEADERS, timeout=60)
        r.raise_for_status()
        for x in r.json().get("instances") or []:
            if x.get("name") and str(x.get("url") or "").startswith("https://"):
                inst.setdefault(x["name"], {"first": today})["url"] = x["url"].rstrip("/")
    except Exception as e:
        warn(f"Panoramax: elenco delle istanze non letto ({str(e)[:120]}): uso quello dell'ultima volta")
    table = load_json(PANO_TABLE_FILE)
    return {n: {"url": (table.get(n) or {}).get("url") or r["url"], "regions": (table.get(n) or {}).get("regions")}
            for n, r in inst.items() if r.get("url") and not (table.get(n) or {}).get("skip")}


def pano_osm_nodes(p):
    """Nodi di OSM a cui è collegata una foto di Panoramax (properties p dell'API di ricerca): il tag osm=node/<id>
    di un riquadro disegnato sulla foto (annotations) o della foto intera (semantics, senza riquadro). Il filtro
    PANO_OSM_FILTER le trova tutte e due."""
    sems = list(p.get("semantics") or []) + [s for a in p.get("annotations") or [] for s in a.get("semantics") or []]
    return {int(m.group(1)) for s in sems
            if s.get("key") == "osm" and (m := OSM_NODE_REF.match(str(s.get("value") or "")))}


def pano_search(name, url, box, trees, got, depth=0):
    """Foto annotate dell'istanza nel riquadro box (ovest, sud, est, nord) sui nodi di trees: aggiunge a got {uuid:
    [nodi]} e le loro voci a PANORAMAX. Al tetto di PANO_OSM_LIMIT divide il riquadro in quattro. Un errore passa a
    chi chiama. Alcune istanze (a dicembre 2026 osm-be, koen, wales e altre) danno l'errore 500 con riquadro e filtro
    insieme, non con uno solo dei due: allora senza riquadro, tenendo le foto che ci cadono dentro (senza divisioni)."""
    params = {"filter": PANO_OSM_FILTER, "limit": PANO_OSM_LIMIT}
    r = requests.get(url + "/api/search", headers=HEADERS, timeout=(15, 240),
                     params={**params, "bbox": ",".join(f"{v:.6f}" for v in box)})
    # riquadro troppo grande per l'istanza (timeout del server: a dicembre 2026 IGN su un quarto del mondo): si divide
    # in quattro, come al tetto, ma al massimo PANO_TIMEOUT_SPLIT volte (un'istanza guasta darebbe centinaia di richieste)
    if r.status_code == 504 and depth < PANO_TIMEOUT_SPLIT:
        time.sleep(URL_PAUSE)
        w, s, e, n = box
        mx, my = (w + e) / 2, (s + n) / 2
        for b in ((w, s, mx, my), (mx, s, e, my), (w, my, mx, n), (mx, my, e, n)):
            pano_search(name, url, b, trees, got, depth + 1)
        return
    whole = r.status_code == 500
    if whole:
        time.sleep(URL_PAUSE)
        r = requests.get(url + "/api/search", headers=HEADERS, timeout=(15, 240), params=params)
    r.raise_for_status()
    feats = r.json().get("features") or []
    time.sleep(URL_PAUSE)
    if whole:
        if len(feats) >= PANO_OSM_LIMIT:
            warn(f"Panoramax {name}: {len(feats)} foto senza riquadro (non lo accetta con il filtro): alcune mancano")
        inside = lambda c: len(c) >= 2 and box[0] <= c[0] <= box[2] and box[1] <= c[1] <= box[3]
        feats = [f for f in feats if inside((f.get("geometry") or {}).get("coordinates") or [])]
    elif len(feats) >= PANO_OSM_LIMIT:
        if depth >= PANO_SPLIT_MAX:
            warn(f"Panoramax {name}: ancora {len(feats)} foto in un riquadro piccolo {box}: alcune mancano")
        else:
            w, s, e, n = box
            mx, my = (w + e) / 2, (s + n) / 2
            for b in ((w, s, mx, my), (mx, s, e, my), (w, my, mx, n), (mx, my, e, n)):
                pano_search(name, url, b, trees, got, depth + 1)
            return
    for f in feats:
        uid, p = str(f.get("id") or "").lower(), f.get("properties") or {}
        nodes = pano_osm_nodes(p) & trees
        if nodes and UUID.fullmatch(uid):
            got[uid] = sorted(set(got.get(uid, [])) | nodes)
            PANORAMAX[uid] = pano_record(p)


def pano_ask(names, trees):
    """Chiede le foto annotate a ogni istanza di names ({nome: (url, [riquadri (ovest, sud, est, nord)])}): ({uuid:
    [nodi]}, istanze che non hanno risposto). Aggiorna "ok", "err" e "down" in PANO_OSM."""
    today, got, failed = utc_today().isoformat(), {}, []
    inst = PANO_OSM.setdefault("instances", {})
    for name, (url, boxes) in sorted(names.items()):
        rec = inst.setdefault(name, {"url": url})
        try:
            for box in boxes:
                pano_search(name, url, box, trees, got)
            rec.update({"ok": today, "err": ""})
            rec.pop("down", None)
        except Exception as e:
            rec["err"] = str(e)[:200]
            rec.setdefault("down", today)   # primo errore di fila: resta finché l'istanza non risponde
            failed.append(name)
    return got, failed


def pano_set_nodes(photos):
    """PANO_NODE da {uuid: [nodi]}."""
    PANO_NODE.clear()
    for uid, nodes in sorted(photos.items()):
        for n in nodes:
            PANO_NODE.setdefault(int(n), []).append(uid)


def pano_save():
    PANO_OSM_FILE.write_text(json.dumps(PANO_OSM, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    save_panoramax_cache()


def pano_region(region, elements, path):
    """Foto annotate sugli alberi di una regione (elements: i nodi): PANO_NODE e PANORAMAX. Se un'istanza non
    risponde, restano anche le foto annotate (pano_a) del file della regione di prima (path)."""
    s, w, n, e = region["bbox"]
    groups = {region["slug"], region.get("group_en"), region.get("group")} - {None}
    names = {k: (v["url"], [(w, s, e, n)]) for k, v in pano_instances().items()
             if v["regions"] is None or "*" in v["regions"] or groups & set(v["regions"])}
    trees = {el["id"] for el in elements if el.get("tags", {}).get("natural") in ("tree", "tree_stump")}
    got, failed = pano_ask(names, trees)
    if failed and path.exists():
        try:
            for f in json.loads(gzip.decompress(path.read_bytes())).get("features", []):
                p = f.get("properties") or {}
                for uid in str(p.get("pano_a") or "").split(";"):
                    if uid and p.get("id") in trees:
                        got[uid] = sorted(set(got.get(uid, [])) | {p["id"]})
        except Exception as ex:
            warn(f"Panoramax: foto annotate di prima non lette ({str(ex)[:120]})")
    pano_set_nodes(got)
    print(f" Panoramax: {len(got)} foto annotate su {len(PANO_NODE)} alberi, da {len(names)} istanze"
          + (f" (non hanno risposto: {', '.join(failed)}; restano le foto di prima)" if failed else ""))
    pano_save()


def pano_world(elements):
    """Foto annotate sugli alberi della mappa dei monumentali (elements): da tutte le istanze, al massimo una volta ogni
    PANO_WORLD_DAYS giorni; nel frattempo quelle salvate. A un'istanza con le regioni nella tabella solo i riquadri di
    quelle regioni (un riquadro grande quanto il mondo manda in timeout alcune istanze piccole); il mondo intero a quelle
    con "*", con [] (zone senza regioni del tool QA) e a quelle non ancora nella tabella. Un'istanza che non risponde
    tiene le foto di prima."""
    world = PANO_OSM.setdefault("world", {})
    trees = {el["id"] for el in elements if el.get("type") == "node"}
    d = world.get("d") or ""
    if not d or (utc_today() - datetime.date.fromisoformat(d)).days >= PANO_WORLD_DAYS:
        regs = load_json(HERE / "regions.json") or []

        def boxes(sel):
            if not sel or "*" in sel:
                return [(-180, -90, 180, 90)]
            return [(r["bbox"][1], r["bbox"][0], r["bbox"][3], r["bbox"][2]) for r in regs
                    if {r["slug"], r.get("group_en"), r.get("group")} & set(sel)]
        names = {k: (v["url"], boxes(v["regions"])) for k, v in pano_instances().items()}
        got, failed = pano_ask(names, trees)
        if failed:   # le foto di prima, per i nodi ancora nella mappa
            for uid, nodes in (world.get("photos") or {}).items():
                if keep := set(nodes) & trees:
                    got[uid] = sorted(set(got.get(uid, [])) | keep)
        world.update({"d": utc_today().isoformat(), "photos": got})
        print(f" Panoramax: {len(got)} foto annotate sugli alberi della mappa, da {len(names)} istanze"
              + (f" (non hanno risposto: {', '.join(failed)})" if failed else ""))
        pano_save()
    pano_set_nodes({u: [x for x in ns if x in trees] for u, ns in (world.get("photos") or {}).items()})


def save_panoramax_cache():
    PANORAMAX_FILE.write_text("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v, sort_keys=True)}"
                                                for k, v in sorted(PANORAMAX.items())) + "\n}\n", encoding="utf-8")


def update_panoramax_cache(elements):
    """Legge giorno di scatto, 360° e licenza delle foto di Panoramax non ancora in cache; aggiorna e salva
    data/panoramax.json. Le voci scritte prima della licenza ("l") si rileggono."""
    ids = sorted(i for i in {i for el in elements for i in panoramax_ids(el.get("tags", {}))}
                 if not isinstance(PANORAMAX.get(i), dict) or "l" not in PANORAMAX[i])
    done = 0
    for k in range(0, len(ids), PANORAMAX_BATCH):
        batch = ids[k:k + PANORAMAX_BATCH]
        try:
            r = requests.get(PANORAMAX_API, headers=HEADERS, timeout=60, params={"ids": ",".join(batch), "limit": len(batch)})
            r.raise_for_status()
            got = {str(f.get("id") or "").lower(): pano_record(f.get("properties") or {})
                   for f in r.json().get("features") or []}
        except Exception as e:
            warn(f"Panoramax non risponde ({str(e)[:120]}): {len(ids) - k} foto restano da leggere")
            break
        for i in batch:
            PANORAMAX[i] = got.get(i, {"d": "", "l": ""})
        done += len(batch)
        time.sleep(URL_PAUSE)
    if done:
        print(f" Panoramax: giorno di scatto, 360° e licenza letti per {done} foto")
        save_panoramax_cache()


# Categorie di Commons degli alberi (wikimedia_commons=Category:… e P373 o collegamento a Commons dell'elemento di
# wikidata=*), per i consigli hint_wd_img, hint_wd_win e hint_wd_sph (wikidata_photo_hints): quante foto hanno, quali
# sono state scattate d'inverno e quali sono sferiche (come in update_commons360_cache). Resta in
# data/commons_cats.json ({"Category:…": {"n": foto contate (al massimo CAT_FILES_MAX), "wn": [[file, giorno]] scattate
# da dicembre a febbraio, "ws": da giugno ad agosto (l'inverno a sud dell'equatore), "s": [file sferici] (al massimo
# CAT_KEEP per lista, senza i file sferici in "wn" e "ws"), "q": giorno di scatto più recente per trimestre
# (photo_quarters), "d": giorno della lettura}}). Si rilegge dopo
# CAT_RECHECK_DAYS giorni; al massimo CAT_RUN_MAX categorie per aggiornamento, prima quelle mai lette
COMMONS_CATS_FILE = DATA / "commons_cats.json"
COMMONS_CATS = load_json(COMMONS_CATS_FILE)
CAT_RECHECK_DAYS = 90
CAT_RUN_MAX = 200
CAT_FILES_MAX = 500
CAT_PAGE = 100
CAT_KEEP = 3
PHOTO_EXT = re.compile(r"\.(jpe?g|png|tiff?|webp)$", re.I)


def equirect_files(files):
    """File di Commons (titoli "File:…") con i metadati delle foto sferiche (ProjectionType=equirectangular)."""
    out = set()
    for batch in title_batches(files):
        r = requests.get(COMMONS_API, headers=HEADERS, timeout=60, params={
            "action": "query", "titles": "|".join(batch), "prop": "imageinfo", "iiprop": "commonmetadata",
            "format": "json", "formatversion": 2})
        r.raise_for_status()
        q = r.json()["query"]
        back = {n["to"]: n["from"] for n in q.get("normalized", [])}
        for pg in q.get("pages", []):
            if any(m.get("name") == "ProjectionType" and m.get("value") == "equirectangular"
                   for m in ((pg.get("imageinfo") or [{}])[0].get("commonmetadata") or [])):
                out.add(back.get(pg["title"], pg["title"]))
        time.sleep(URL_PAUSE)
    return out


def tree_commons_cats(t):
    """Categorie di Commons dell'albero: wikimedia_commons=Category:… e quelle degli elementi di wikidata=* che sono
    un albero (non un taxon: la categoria sarebbe della specie)."""
    out = [" ".join(unquote(x.strip()).replace("_", " ").split())
           for x in str(t.get("wikimedia_commons") or "").split(";") if x.strip().startswith("Category:")]
    for q in qids(t, "wikidata"):
        if (e := WD_ITEMS.get(q, {})).get("tree") and taxon_status(q) is not True:
            out += e.get("cats", [])
    return list(dict.fromkeys(out))


def read_commons_cat(cat):
    """Voce di data/commons_cats.json per una categoria (vedi COMMONS_CATS_FILE), senza "d"."""
    pages, cont, asks = {}, {}, 0
    while asks < CAT_FILES_MAX // CAT_PAGE * 2:   # anche le pagine che continuano solo imageinfo o templates
        r = requests.get(COMMONS_API, headers=HEADERS, timeout=60, params={
            "action": "query", "generator": "categorymembers", "gcmtitle": cat, "gcmtype": "file",
            "gcmlimit": CAT_PAGE, "prop": "imageinfo|templates", "iiprop": "size|extmetadata",
            "iiextmetadatafilter": "DateTimeOriginal", "uselang": "en", "tltemplates": "Template:Pano360",
            "tllimit": "max", "format": "json", "formatversion": 2, **cont})
        r.raise_for_status()
        js, asks = r.json(), asks + 1
        for pg in (js.get("query") or {}).get("pages", []):
            x = pages.setdefault(pg["title"], {})
            if ii := (pg.get("imageinfo") or [None])[0]:
                x["wide"] = (ii.get("width") or 0) >= 1.99 * (ii.get("height") or 1e9)
                x["day"] = photo_day(((ii.get("extmetadata") or {}).get("DateTimeOriginal") or {}).get("value"))
            if pg.get("templates"):
                x["pano"] = True
        time.sleep(URL_PAUSE)
        if "continue" not in js or len(pages) >= CAT_FILES_MAX:
            break
        cont = js["continue"]
    photos = {f: x for f, x in list(pages.items())[:CAT_FILES_MAX] if PHOTO_EXT.search(f)}
    wide = [f for f, x in photos.items() if x.get("wide") and not x.get("pano")][:CAT_KEEP * 3]
    sphere = {f for f, x in photos.items() if x.get("wide") and x.get("pano")} | (equirect_files(wide) if wide else set())
    month = lambda x: int(x["day"][5:7]) if x.get("day") else 0
    flat = sorted((x["day"], f) for f, x in photos.items() if f not in sphere and x.get("day"))
    # "q": giorno di scatto più recente in ogni trimestre meteorologico (season_slot), anche delle foto sferiche, "" se
    # nessuna: riga «Foto in <stagione>» di Completezza (photo_quarters)
    q = [""] * 4
    for x in photos.values():
        if x.get("day"):
            s = season_slot(x["day"])
            q[s] = max(q[s], x["day"])
    return {"n": len(photos), "wn": [[f, d] for d, f in flat if month(photos[f]) in (12, 1, 2)][-CAT_KEEP:],
            "ws": [[f, d] for d, f in flat if month(photos[f]) in (6, 7, 8)][-CAT_KEEP:], "s": sorted(sphere)[:CAT_KEEP],
            "q": q}


def update_commons_cats(elements):
    """Legge le categorie di Commons degli alberi (tree_commons_cats) mai lette o lette da CAT_RECHECK_DAYS giorni, al
    massimo CAT_RUN_MAX; aggiorna e salva data/commons_cats.json. Le voci scritte prima di "q" (17/12/2026) si
    rileggono subito dopo quelle mai lette."""
    today = datetime.date.today()
    age = lambda c: (10 ** 6 if c not in COMMONS_CATS else 10 ** 6 - 1 if "q" not in COMMONS_CATS[c]
                     else (today - datetime.date.fromisoformat(COMMONS_CATS[c]["d"])).days)
    cats = sorted({c for el in elements for c in tree_commons_cats(el.get("tags", {}))}, key=lambda c: -age(c))
    todo = [c for c in cats if age(c) >= CAT_RECHECK_DAYS]
    done = 0
    for cat in todo[:CAT_RUN_MAX]:
        try:
            COMMONS_CATS[cat] = {**read_commons_cat(cat), "d": today.isoformat()}
        except Exception as e:
            warn(f"Commons non risponde ({str(e)[:150]}): {len(todo) - done} categorie restano da leggere")
            break
        done += 1
    if done:
        left = len(todo) - done
        print(f" Commons: lette {done} categorie degli alberi" + (f" ({left} rimandate al prossimo aggiornamento)" if left else ""))
        COMMONS_CATS_FILE.write_text("{\n" + ",\n".join(f"{json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False, sort_keys=True)}"
                                                        for k, v in sorted(COMMONS_CATS.items())) + "\n}\n", encoding="utf-8")


# Foto di Google Foto in image=* (photos.app.goo.gl, photos.google.com, un solo valore): il sito non può leggere la
# pagina condivisa (Google non permette le richieste da altri siti), quindi l'indirizzo della foto si legge qui. È
# og:image della pagina, su lh3.googleusercontent.com, senza la parte con la dimensione ("=w600-h315-p-k", che la
# ritaglia): index.html aggiunge la sua. Resta in data/gphotos.json ({"<link>": {"i": indirizzo o "", "d":
# "AAAA-MM-GG"}}) e si rilegge dopo URL_RECHECK_DAYS giorni (una condivisione può essere tolta). "" = la pagina non
# indica una foto (condivisione tolta o privata). La pagina pesa circa 1,2 MB e og:image è verso la fine
GPHOTOS_FILE = DATA / "gphotos.json"
GPHOTOS = load_json(GPHOTOS_FILE)
GPHOTOS_URL = re.compile(r"^https?://(?:photos\.app\.goo\.gl|photos\.google\.com)/[^\s;]+$", re.I)
GPHOTOS_OG = re.compile(r'<meta property="og:image" content="(https://lh3\.googleusercontent\.com/[^"=]+)')


def gphotos_link(t):
    """Il link di Google Foto in image=*, se è un solo valore; altrimenti None."""
    v = str(t.get("image") or "").strip()
    return v if GPHOTOS_URL.match(v) else None


def update_gphotos_cache(elements):
    """Legge l'indirizzo delle foto di Google Foto non ancora in cache (o lette da più di URL_RECHECK_DAYS giorni);
    aggiorna e salva data/gphotos.json."""
    today = datetime.date.today()
    stale = lambda u: u not in GPHOTOS or (today - datetime.date.fromisoformat(GPHOTOS[u]["d"])).days >= URL_RECHECK_DAYS
    links = sorted({u for el in elements if (u := gphotos_link(el.get("tags", {}))) and stale(u)})
    for u in links:
        try:
            r = requests.get(u, headers=HEADERS, timeout=30)
            if r.status_code not in (404, 410):
                r.raise_for_status()
            m = GPHOTOS_OG.search(r.text) if r.ok else None
            GPHOTOS[u] = {"i": m.group(1) if m else "", "d": today.isoformat()}
        except Exception as e:
            warn(f"Google Foto non risponde ({str(e)[:120]}): {u} resta da leggere")
        time.sleep(URL_PAUSE)
    if links:
        print(f" foto di Google Foto lette: {len(links)} ({sum(1 for u in links if GPHOTOS.get(u, {}).get('i'))} trovate)")
        GPHOTOS_FILE.write_text(json.dumps(GPHOTOS, indent=0, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


# Osservazioni di iNaturalist (issue #104), per la foto della scheda e per «Foto» in Completezza. Vengono da
# ref:inaturalist.org e dal campo «OpenStreetMap (OSM)» di iNaturalist (INAT_FIELD: l'indirizzo del nodo, messo da chi
# ha fatto l'osservazione), che si cerca tutto una volta per esecuzione, se l'ultima ricerca ha almeno
# INAT_SEARCH_DAYS giorni (o ha voci di una versione precedente). Restano in data/inaturalist.json:
# {"obs": {"<id>": {"k": regno, "o": foto, "n": foto, "d": "AAAA-MM-GG"}}, "osm": {"<nodo>": [id, …]}, "bare":
# {"<nodo>": [id, …]} (le osservazioni con il solo numero del nodo nel campo), "d": data dell'ultima ricerca sul campo}. "o" = la prima foto dell'osservazione con una licenza aperta (INAT_OPEN), "n" = la
# prima con un'altra licenza Creative Commons (meglio una non commerciale di INAT_SHOWN che una ND); foto = ["<id della foto>.<estensione>", licenza, autore] (le foto sono
# su inaturalist-open-data, la dimensione la sceglie index.html). Le osservazioni trovate con il campo non hanno "d"
# (si rileggono a ogni ricerca); quelle del solo tag si rileggono dopo URL_RECHECK_DAYS giorni. Si usa l'API v2 con i
# soli campi che servono: la risposta completa pesa circa 50 KB per osservazione
# Per i check e i consigli sul confronto con i tag (inat_compare): "t" nome del taxon, "r" rango, "c" [lon, lat] (non
# se la posizione è oscurata: "x" = 1), "a" accuratezza in m, "ag" identificazioni concordi (quella dell'autore
# compresa), "od" data dell'osservazione, "an" annotazioni [attributo, valore] senza voti contrari (solo INAT_ANN),
# "cv" la cultivar scritta in uno dei campi INAT_CV_FIELDS, "pp" il luogo pubblico o privato (INAT_PP_FIELDS). "g" = 1: un'osservazione di ref:inaturalist.org che l'API
# non restituisce (inat_missing). "v" = INAT_V: le voci di una versione precedente si rileggono
INAT_FILE = DATA / "inaturalist.json"
INAT = load_json(INAT_FILE)
INAT_API = "https://api.inaturalist.org/v2/observations"
INAT_FIELD, INAT_FIELD_ID = "OpenStreetMap (OSM)", 17260
INAT_OPEN = ("cc0", "cc-by", "cc-by-sa")   # licenze aperte: solo queste foto contano per «Foto» in Completezza
# licenze delle foto che la pagina mostra (issue #133, INAT_SHOWN in index.html): le aperte e le non commerciali; non
# le ND (le miniature quadrate tagliano la foto) né «tutti i diritti riservati»
INAT_SHOWN = INAT_OPEN + ("cc-by-nc", "cc-by-nc-sa")
INAT_V = 3
INAT_FIELDS = ("(id:!t,observed_on:!t,location:!t,obscured:!t,positional_accuracy:!t,num_identification_agreements:!t,"
               "taxon:(iconic_taxon_name:!t,name:!t,rank:!t),"
               "annotations:(controlled_attribute_id:!t,controlled_value_id:!t,vote_score:!t),"
               "ofvs:(field_id:!t,value:!t),user:(login:!t,name:!t),"
               "observation_photos:(position:!t,photo:(url:!t,license_code:!t,attribution:!t)))")
# annotazioni di iNaturalist usate: 9 = sesso (10 femmina, 11 maschio), 17 = vivo o morto (18 vivo, 19 morto)
INAT_ANN = {9: {10: "female", 11: "male"}, 17: {18: "alive", 19: "dead"}}
# campi di iNaturalist per la cultivar (testo libero): «Cultivar», «Cultivar/Variety», «Cultivar Name», «Name of cultivar»
INAT_CV_FIELDS = (301, 19778, 7618, 6311)
# campi di iNaturalist che dicono se il luogo è pubblico o privato: id -> (nome del campo, {valore in minuscolo:
# "public" o "private"}). Gli altri valori (Unsure, Unknown…) non contano. «Municipal» è un luogo pubblico
_PP = {"public": "public", "private": "private"}
INAT_PP_FIELDS = {6914: ("Public or Private?", _PP), 615: ("Public or private", _PP),
                  17643: ("Public or private propterty?", _PP),
                  10198: ("Is this observation from public or private land?", _PP),
                  15194: ("Observation from public or private land?", {**_PP, "municipal": "public"}),
                  12667: ("Private Property?", {"yes": "private"}),
                  20496: ("Observed on private property?", {"yes": "private"}),
                  7282: ("Public Owned Land?", {"yes": "public", "no": "private"})}
INAT_PER_PAGE = 200    # il massimo dell'API
INAT_PAUSE = 1.0       # s tra due richieste: iNaturalist chiede di non superare circa una richiesta al secondo
INAT_PHOTO = re.compile(r"/photos/(\d+)/[a-z]+\.(\w+)$")
INAT_NODE = re.compile(r"(?:openstreetmap|osm)\.org/node/(\d+)")
INAT_RIGHTS = re.compile(r"\s*,?\s*(?:(?:some|all|no) rights reserved|no known copyright restrictions).*$", re.I)
INAT_SEARCHED = []     # non vuota dopo la ricerca sul campo di questa esecuzione (o dopo averla saltata)
INAT_SEARCH_DAYS = 3   # la ricerca sul campo (circa 50 s) si rifà solo se l'ultima ha almeno questi giorni


def inat_ids(t):
    """Numeri delle osservazioni in ref:inaturalist.org (separati da ";"), come nella scheda (index.html)."""
    return [x for x in (s.strip() for s in str(t.get("ref:inaturalist.org") or "").split(";")) if x.isascii() and x.isdigit()]


def inat_author(attribution):
    """Autore dall'attribuzione di iNaturalist: "(c) Nome, some rights reserved (CC BY-NC)" -> "Nome"."""
    return INAT_RIGHTS.sub("", re.sub(r"^\s*\(c\)\s*", "", attribution, flags=re.I)).strip()


def inat_record(o):
    """Voce di data/inaturalist.json per un'osservazione dell'API (senza "d"). Autore: dall'attribuzione della foto;
    se non lo indica (le foto CC0 hanno solo "no rights reserved"), il nome o il login di chi ha fatto l'osservazione."""
    tx = o.get("taxon") or {}
    rec = {"k": tx.get("iconic_taxon_name") or "", "v": INAT_V}
    if tx.get("name"):
        rec.update(t=tx["name"], r=tx.get("rank") or "")
    if o.get("obscured"):
        rec["x"] = 1
    elif m := re.fullmatch(r"\s*(-?[\d.]+)\s*,\s*(-?[\d.]+)\s*", o.get("location") or ""):
        rec["c"] = [round(float(m.group(2)), 6), round(float(m.group(1)), 6)]
    if isinstance(o.get("positional_accuracy"), (int, float)):
        rec["a"] = round(o["positional_accuracy"])
    if isinstance(o.get("num_identification_agreements"), int):
        rec["ag"] = o["num_identification_agreements"]
    if o.get("observed_on"):
        rec["od"] = str(o["observed_on"])[:10]
    if an := [[a["controlled_attribute_id"], a["controlled_value_id"]] for a in o.get("annotations") or []
              if a.get("controlled_value_id") in INAT_ANN.get(a.get("controlled_attribute_id"), {})
              and (a.get("vote_score") or 0) >= 0]:
        rec["an"] = an
    if cv := next((str(v.get("value") or "").strip() for v in o.get("ofvs") or []
                   if v.get("field_id") in INAT_CV_FIELDS and str(v.get("value") or "").strip()), None):
        rec["cv"] = cv
    # luogo pubblico o privato (INAT_PP_FIELDS): [id del campo, valore com'è scritto, "public" o "private"]
    if pp := next(([v["field_id"], val, c] for v in o.get("ofvs") or [] if v.get("field_id") in INAT_PP_FIELDS
                   and (c := INAT_PP_FIELDS[v["field_id"]][1].get((val := str(v.get("value") or "").strip()).casefold()))),
                  None):
        rec["pp"] = pp
    user = o.get("user") or {}
    who = (user.get("name") or "").strip() or user.get("login") or ""
    for op in sorted(o.get("observation_photos") or [], key=lambda x: x.get("position") or 0):
        ph = op.get("photo") or {}
        lic, m = ph.get("license_code") or "", INAT_PHOTO.search(ph.get("url") or "")
        slot = "o" if lic in INAT_OPEN else "n" if lic.startswith("cc") else None
        # in "n" una foto che la pagina mostra (INAT_SHOWN) prende il posto di una ND trovata prima
        if m and slot and (slot not in rec or slot == "n" and lic in INAT_SHOWN and rec["n"][1] not in INAT_SHOWN):
            rec[slot] = [f"{m.group(1)}.{m.group(2)}", lic, inat_author(ph.get("attribution") or "") or who]
    return rec


def inat_get(params):
    """Una pagina di osservazioni dell'API v2 (con i campi di INAT_FIELDS)."""
    r = requests.get(INAT_API, headers=HEADERS, timeout=60,
                     params={**params, "per_page": INAT_PER_PAGE, "fields": INAT_FIELDS})
    time.sleep(INAT_PAUSE)
    r.raise_for_status()
    return r.json().get("results") or []


def inat_field_search():
    """Tutte le osservazioni con il campo INAT_FIELD che indica un nodo: ({nodo: [id]}, {id: voce}, {nodo: [id]
    delle osservazioni con il solo numero nel campo]})."""
    osm, found, bare, above = {}, {}, {}, 0
    while True:
        res = inat_get({f"field:{INAT_FIELD}": "", "order_by": "id", "order": "asc", "id_above": above})
        for o in res:
            vals = [str(v.get("value") or "").strip() for v in o.get("ofvs") or [] if v.get("field_id") == INAT_FIELD_ID]
            nodes = {m.group(1) for s in vals for m in [INAT_NODE.search(s)] if m}
            # il solo numero del nodo, senza il link: collegato lo stesso, e il nodo ha l'errore inat_field_number
            for s in vals:
                if s.isascii() and s.isdigit():
                    nodes.add(s)
                    bare.setdefault(s, []).append(o["id"])
            for n in nodes:
                osm.setdefault(n, []).append(o["id"])
            if nodes:
                found[str(o["id"])] = inat_record(o)
        if len(res) < INAT_PER_PAGE or res[-1]["id"] <= above:
            return ({n: sorted(ids) for n, ids in osm.items()}, found,
                    {n: sorted(set(ids)) for n, ids in bare.items()})
        above = res[-1]["id"]


def update_inat_cache(elements):
    """Cerca le osservazioni collegate con il campo (una volta per esecuzione, se l'ultima ricerca ha almeno
    INAT_SEARCH_DAYS giorni) e legge quelle di ref:inaturalist.org non ancora in cache o lette da più di
    URL_RECHECK_DAYS giorni; aggiorna e salva data/inaturalist.json."""
    today = datetime.date.today()
    obs, changed = INAT.setdefault("obs", {}), False
    if not INAT_SEARCHED:
        INAT_SEARCHED.append(1)
        last = INAT.get("d")
        # ricerca recente e con le voci della versione attuale: si tengono i risultati dell'ultima
        # INAT_FORCE=1 (casella «inat» dell'Action): ricerca rifatta comunque
        recent = (os.environ.get("INAT_FORCE") != "1"
                  and last and (today - datetime.date.fromisoformat(last)).days < INAT_SEARCH_DAYS
                  and all(v.get("v") == INAT_V for v in obs.values() if "d" not in v))
        if recent:
            print(f" iNaturalist: ricerca sul campo «{INAT_FIELD}» saltata, l'ultima è del {last} "
                  f"(si rifà dopo {INAT_SEARCH_DAYS} giorni, o con la casella «inat» dell'Action)")
    else:
        recent = True
    if not recent:
        try:
            osm, found, bare = inat_field_search()
            # le voci senza "d" vengono dalla ricerca precedente: tolte se l'osservazione non ha più il campo
            for i in [i for i, v in obs.items() if "d" not in v and i not in found]:
                del obs[i]
            obs.update(found)
            INAT["osm"], INAT["bare"], INAT["d"], changed = osm, bare, today.isoformat(), True
            print(f" iNaturalist: {len(found)} osservazioni collegate a {len(osm)} nodi con il campo «{INAT_FIELD}»")
            record_inat_history(None, len(found), len(osm) + len(bare))   # scheda «Andamento» della mappa iNat
        except Exception as e:
            warn(f"iNaturalist non risponde ({str(e)[:150]}): restano le osservazioni collegate della ricerca del "
                 f"{INAT.get('d', '(mai fatta)')}")
    # da rileggere: mai lette, lette da URL_RECHECK_DAYS giorni o con i dati di una versione precedente (INAT_V)
    stale = lambda i: (i not in obs or obs[i].get("v") != INAT_V
                       or ("d" in obs[i] and (today - datetime.date.fromisoformat(obs[i]["d"])).days >= URL_RECHECK_DAYS))
    ids = sorted({i for el in elements for i in inat_ids(el.get("tags", {})) if stale(i)}, key=int)
    done = 0
    for k in range(0, len(ids), INAT_PER_PAGE):
        batch = ids[k:k + INAT_PER_PAGE]
        try:
            got = {str(o["id"]): inat_record(o) for o in inat_get({"id": ",".join(batch)})}
        except Exception as e:
            warn(f"iNaturalist non risponde ({str(e)[:150]}): {len(ids) - k} osservazioni di ref:inaturalist.org restano da leggere")
            break
        # un'osservazione che l'API non restituisce resta senza foto, con "g" (errore inat_missing)
        for i in batch:
            obs[i] = {**got.get(i, {"g": 1, "v": INAT_V}), "d": today.isoformat()}
        done += len(batch)
        changed = True
    if done:
        print(f" iNaturalist: lette {done} osservazioni di ref:inaturalist.org")
    if changed:
        INAT_FILE.write_text(json.dumps(INAT, indent=0, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")


def inat_props(t, osm_id):
    """Proprietà per la scheda: inat_x = le osservazioni collegate al nodo con il campo e non in ref:inaturalist.org
    (";"); inat_img, inat_lic, inat_by, inat_obs = la foto da mostrare. Si sceglie prima per licenza (aperta, poi
    non commerciale di INAT_SHOWN, poi un'altra Creative Commons, che la pagina non mostra ma conta in Completezza),
    poi per osservazione (quelle del tag nel loro ordine, poi quelle collegate, solo
    piante: con il campo si collegano anche licheni, insetti o uccelli visti sull'albero), poi la prima foto."""
    tag = inat_ids(t)
    linked = [str(i) for i in INAT.get("osm", {}).get(str(osm_id), []) if str(i) not in tag]
    out = {"inat_x": ";".join(linked)} if linked else {}
    obs = INAT.get("obs", {})
    cands = [(i, obs.get(i, {})) for i in tag] + [(i, o) for i in linked if (o := obs.get(i, {})).get("k") == "Plantae"]
    for slot, ok in (("o", INAT_OPEN), ("n", INAT_SHOWN), ("n", None)):
        if found := next(((i, o[slot]) for i, o in cands if o.get(slot) and (not ok or o[slot][1] in ok)), None):
            out.update(inat_img=found[1][0], inat_lic=found[1][1], inat_by=found[1][2], inat_obs=int(found[0]))
            break
    return out


# Confronto tra l'albero e le sue osservazioni di iNaturalist (check inat_species, inat_far, inat_missing,
# inat_other_node, inat_sex e consigli hint_inat_*). Su iNaturalist gli alberi di città sono quasi tutti «casual»
# (coltivati) e spesso con la sola identificazione dell'autore: non si chiede il grado «research», i messaggi dicono
# quante identificazioni concordano. Con il campo si collegano anche insetti, licheni, edera o vischio visti
# sull'albero: il taxon si confronta solo per le piante dei generi noti (KNOWN_GENERA). I dati di iNaturalist non si
# copiano su OSM (licenza): i consigli non hanno correzioni con JOSM
INAT_MAX_DIST = 500    # m: osservazione più lontana dall'albero (e oltre la sua accuratezza) -> inat_far
INAT_RANKS_SP = {"species", "hybrid", "subspecies", "variety", "form", "infrahybrid"}   # si confronta la specie
INAT_RANKS_INFRA = {"subspecies", "variety", "form", "infrahybrid"}                    # sotto la specie
INAT_RANKS_GENUS = {"genus", "genushybrid", "subgenus", "section", "subsection", "complex"}   # si confronta il genere
_INAT_MAPS = {}


def inat_group(b):
    """Binomio (binomial) della specie della lista per un binomio e i suoi sinonimi (GROUP_NAME)."""
    if _INAT_MAPS.get("src") is not GROUP_NAME:   # ricalcolata se la tabella cambia (test_checks.py)
        _INAT_MAPS.update(src=GROUP_NAME, grp={binomial(m): binomial(n) for m, n in GROUP_NAME.items()})
    return _INAT_MAPS["grp"].get(b, b)


def inat_nodes_of(i):
    """Nodi che l'osservazione i indica nel campo INAT_FIELD (stringhe; vuoto se nessuno)."""
    if _INAT_MAPS.get("osm") is not INAT.get("osm"):
        rev = collections.defaultdict(set)
        for n, ids in (INAT.get("osm") or {}).items():
            for x in ids:
                rev[str(x)].add(n)
        _INAT_MAPS.update(osm=INAT.get("osm"), rev=rev)
    return _INAT_MAPS["rev"].get(str(i), set())


def inat_taxon(rec):
    """("species", binomio) o ("genus", genere) del taxon dell'osservazione, per il confronto; None se non è una pianta
    di un genere noto o se il rango è sopra il genere."""
    n, r = rec.get("t") or "", rec.get("r")
    if rec.get("k") != "Plantae" or not n or (g := genus_key(n)) not in KNOWN_GENERA:
        return None
    if r in INAT_RANKS_SP and len(b := binomial(n).split()) == 2:
        return "species", " ".join(b)
    return ("genus", g) if r in INAT_RANKS_GENUS else None


def osm_taxon(t):
    """(binomio di species, genere) dell'albero per il confronto con iNaturalist; None dove manca. species solo se è una
    sola, di genere noto e con l'epiteto (non «Genere sp.»); con un errore di battitura (species_typo) vale il nome
    della lista, che l'errore propone già. Il genere è quello di species o, senza, quello di genus."""
    sp, g = str(t.get("species") or "").strip(), str(t.get("genus") or "").strip()
    b = gs = None
    if sp and ";" not in sp and (gs := genus_key(sp)) in KNOWN_GENERA:
        if not species_unidentified(sp) and len(binomial(sp).split()) == 2:
            b = binomial(species_typo(sp) or sp)
            gs = b.split()[0]
    else:
        gs = None
    if not gs and g and ";" not in g and genus_key(g) in KNOWN_GENERA:
        gs = genus_key(g)
    return b, gs


def inat_compare(t, osm_id):
    """Osservazioni di iNaturalist dell'albero (in cache): [(id, voce, da dove, taxon, uguale)]. da dove: "r" =
    ref:inaturalist.org, "f" = collegata con il campo; taxon: inat_taxon; uguale: True se il taxon è quello dei tag,
    False se è diverso, None se non si può confrontare (niente taxon da confrontare sull'albero o su iNaturalist)."""
    obs, ref = INAT.get("obs", {}), inat_ids(t)
    ids = [(i, "r") for i in dict.fromkeys(ref)]
    if osm_id is not None:
        ids += [(str(i), "f") for i in INAT.get("osm", {}).get(str(osm_id), []) if str(i) not in ref]
    if not ids:
        return []
    b, g = osm_taxon(t)
    out = []
    for i, src in ids:
        rec = obs.get(i)
        if rec is None:
            continue
        tx = inat_taxon(rec)
        same = None
        if tx and b:
            same = inat_group(tx[1]) == inat_group(b) if tx[0] == "species" else tx[1] == b.split()[0]
        elif tx and g:
            same = tx[1].split()[0] == g
        out.append((i, rec, src, tx, same))
    return out


def inat_annotations(cmp, attr):
    """{valore: [id]} delle annotazioni attr (INAT_ANN) delle osservazioni dell'albero con un taxon non diverso dai tag
    (sulle altre l'annotazione può riguardare un insetto o un'altra pianta)."""
    out = collections.defaultdict(list)
    for i, rec, _, tx, same in cmp:
        if tx and same is not False:
            for a, v in rec.get("an") or []:
                if a == attr and v in INAT_ANN[attr]:
                    out[INAT_ANN[attr][v]].append(i)
    return {v: list(dict.fromkeys(ids)) for v, ids in out.items()}


def inat_places(cmp):
    """{"public" o "private": [righe "id|valore|nome del campo|valore scritto"]} dal campo sul luogo pubblico o privato
    (INAT_PP_FIELDS) delle osservazioni dell'albero con un taxon non diverso dai tag (le altre possono essere di un
    altro albero)."""
    out = {}
    for i, rec, _, _, same in cmp:
        if same is not False and (pp := rec.get("pp")) and pp[0] in INAT_PP_FIELDS:
            out.setdefault(pp[2], []).append(f"{i}|{pp[2]}|{INAT_PP_FIELDS[pp[0]][0]}|{pp[1]}")
    return out


# valori di access=* in contrasto con un luogo privato su iNaturalist (inat_access): permissive no, perché il
# proprietario può lasciar entrare
ACCESS_PUBLIC = {"yes", "public", "designated"}


def inat_by_name(rows):
    """Righe "nome|id;…|ag" dalle osservazioni [(id, voce)], una per nome di taxon (nell'ordine della prima
    osservazione): un albero famoso può avere decine di osservazioni. ag: il massimo delle identificazioni concordi
    ("" se nessuna lo indica)."""
    by = {}
    for i, rec in rows:
        by.setdefault(rec["t"], []).append((i, rec.get("ag")))
    return [f"{n}|{';'.join(i for i, _ in xs)}|{max((a for _, a in xs if a is not None), default='')}"
            for n, xs in by.items()]


def inat_checks(t, pos, osm_id):
    """[(codice, proprietà)] dei check sulle osservazioni di iNaturalist dell'albero:
    inat_species: il taxon di un'osservazione non è la specie (o il genere) dei tag -> inat_sp: righe "nome|id;…|ag"
    (inat_by_name; ag: identificazioni concordi), inat_ok: quante osservazioni concordano con i tag (anche 0);
    inat_far: osservazione a più di INAT_MAX_DIST m dall'albero e oltre la sua accuratezza (non con la posizione
    oscurata) -> inat_far: righe "id|metri";
    inat_missing: osservazione di ref:inaturalist.org che l'API non restituisce -> inat_miss: "id;…";
    inat_other_node: osservazione di ref:inaturalist.org che nel campo indica solo altri nodi -> inat_on: righe "id|nodo;…";
    inat_sex: sex=male o female e un'annotazione di iNaturalist con l'altro sesso -> inat_sx: righe "id|valore";
    inat_access: access=* dell'albero (un solo valore) yes, public o designated e un'osservazione con il luogo privato,
    o private o no e un'osservazione con il luogo pubblico (inat_places) -> inat_acc: righe "id|valore|campo|scritto"."""
    cmp = inat_compare(t, osm_id)
    if not cmp:
        return []
    out = []
    if sp := inat_by_name([(i, rec) for i, rec, _, _, same in cmp if same is False]):
        # inat_ok: quante osservazioni concordano con i tag, allo stesso livello (con species, solo quelle identificate
        # alla specie: una identificata al solo genere non conferma la specie)
        b = osm_taxon(t)[0]
        ok = sum(1 for *_, tx, same in cmp if same and (tx[0] == "species" or not b))
        out.append(("inat_species", {"inat_sp": "\n".join(sp), "inat_ok": ok}))   # anche 0: la pagina dà il totale
    far = []
    for i, rec, _, _, _ in cmp:
        if pos and rec.get("c") and not rec.get("x"):
            d = distance_m(pos, rec["c"])
            if d > INAT_MAX_DIST and d > (rec.get("a") or 0):
                far.append(f"{i}|{round(d)}")
    if far:
        out.append(("inat_far", {"inat_far": "\n".join(far)}))
    if miss := [i for i, rec, src, _, _ in cmp if src == "r" and rec.get("g")]:
        out.append(("inat_missing", {"inat_miss": ";".join(miss)}))
    on = [f"{i}|{';'.join(sorted(ns, key=int))}" for i, _, src, _, _ in cmp
          if src == "r" and (ns := inat_nodes_of(i)) and str(osm_id) not in ns]
    if on:
        out.append(("inat_other_node", {"inat_on": "\n".join(on)}))
    sex = str(t.get("sex") or "").strip()
    if sex in ("male", "female"):
        other = "female" if sex == "male" else "male"
        if ids := inat_annotations(cmp, 9).get(other):
            out.append(("inat_sex", {"inat_sx": "\n".join(f"{i}|{other}" for i in ids)}))
    acc = str(t.get("access") or "").strip()
    against = "private" if acc in ACCESS_PUBLIC else "public" if acc in ACCESS_CLOSED else None
    if against and (rows := inat_places(cmp).get(against)):
        out.append(("inat_access", {"inat_acc": "\n".join(rows)}))
    return out


def inat_hints(t, osm_id):
    """Consigli dalle osservazioni di iNaturalist (solo da leggere: niente correzione con JOSM, per la licenza):
    hint_inat_sp: albero senza species, un'osservazione indica una specie (dello stesso genere, se c'è genus) o, senza
    genus, un genere (solo se nessuna indica una specie) -> righe "nome|id;…|ag" (inat_by_name);
    hint_inat_ifr: osservazione della specie dei tag con un nome sotto la specie (sottospecie, varietà, forma) o una
    cultivar in un campo, senza taxon:subspecies, taxon:variety, taxon:cultivar, variety, cultivar e senza altro dopo
    genere ed epiteto in species (lì c'è già il consiglio su species) -> righe "rango|nome|id;…" (rango di iNaturalist:
    subspecies, variety, form, infrahybrid; "c" per la cultivar di un campo);
    hint_inat_dead: albero (non ceppo) con un'osservazione annotata «morto» -> righe "id|data";
    hint_inat_sex: senza sex, osservazioni annotate maschio o femmina -> righe "valore|id;…";
    hint_inat_acc: senza access=* sull'albero e sull'area che lo contiene (AREA_ACCESS), osservazioni con il luogo
    privato e nessuna con il luogo pubblico (inat_places) -> righe "id|private|campo|scritto". Il luogo pubblico non dà
    consigli: sugli alberi di strade e parchi access=* di solito non si scrive."""
    cmp = inat_compare(t, osm_id)
    if not cmp or t.get("natural") == "tree_stump":
        return {}
    out = {}
    b, g = osm_taxon(t)
    sp_tag = str(t.get("species") or "").strip()
    if not b and not sp_tag:
        ok = [(i, rec, tx) for i, rec, _, tx, same in cmp if tx and same is not False and (tx[0] == "species" or not g)]
        if any(tx[0] == "species" for *_, tx in ok):   # il solo genere non aggiunge niente a una specie
            ok = [x for x in ok if x[2][0] == "species"]
        if sp := inat_by_name([(i, rec) for i, rec, _ in ok]):
            out["hint_inat_sp"] = "\n".join(sp)
    if not any(str(t.get(k) or "").strip() for k in ("taxon:subspecies", "taxon:variety", "taxon:cultivar",
                                                     "variety", "cultivar")) and len(name_words(sp_tag)) <= 2:
        ifr = {}
        for i, rec, _, tx, same in cmp:
            if tx and same:
                if b and rec.get("r") in INAT_RANKS_INFRA:
                    ifr.setdefault((rec["r"], rec["t"]), []).append(i)
                elif rec.get("cv"):
                    ifr.setdefault(("c", rec["cv"]), []).append(i)
        if ifr:
            out["hint_inat_ifr"] = "\n".join(f"{r}|{n}|{';'.join(ids)}" for (r, n), ids in ifr.items())
    if dead := inat_annotations(cmp, 17).get("dead"):
        recs = {i: rec for i, rec, *_ in cmp}
        out["hint_inat_dead"] = "\n".join(f"{i}|{recs[i].get('od', '')}" for i in dead)
    if not str(t.get("sex") or "").strip() and (sx := inat_annotations(cmp, 9)):
        out["hint_inat_sex"] = "\n".join(f"{v}|{';'.join(ids)}" for v, ids in sorted(sx.items()))
    if "access" not in t and not area_access(osm_id) and (pl := inat_places(cmp)).get("private") and not pl.get("public"):
        out["hint_inat_acc"] = "\n".join(pl["private"])
    return out


def broken_links(t):
    """[(chiave, valore, stato)] dei link sicuramente rotti dell'albero."""
    out = [(k, u, URL_STATUS[u]["s"]) for k, u in link_urls(t) if URL_STATUS.get(u, {}).get("s") in URL_BROKEN]
    out += [("wikimedia_commons", f, "missing") for f in commons_files(t)
            if URL_STATUS.get("commons:" + f, {}).get("s") == "missing"]
    return out


def wikidata_image(t, key="image"):
    """File di Commons dell'immagine (P18) dell'elemento di wikidata=*, se non è un taxon (sarebbe la foto della
    specie, non dell'albero); None se manca. Con key="winter" la veduta invernale (P5252)."""
    for q in qids(t, "wikidata"):
        if taxon_status(q) is not True and WD_ITEMS.get(q, {}).get(key):
            return WD_ITEMS[q][key]
    return None


def distance_m(a, b):
    """Distanza in metri tra due punti [lon, lat] (formula dell'emisenoverso)."""
    (x1, y1), (x2, y2) = [(math.radians(p[0]), math.radians(p[1])) for p in (a, b)]
    h = math.sin((y2 - y1) / 2) ** 2 + math.cos(y1) * math.cos(y2) * math.sin((x2 - x1) / 2) ** 2
    return 2 * 6371000 * math.asin(math.sqrt(h))


def wikidata_far(t, pos):
    """[(QID, distanza in km)] degli elementi di wikidata=* (non taxon, con coordinate) a più di WD_MAX_DIST
    dall'albero; se l'elemento ha più coordinate conta la più vicina."""
    out = []
    for q in qids(t, "wikidata"):
        coords = WD_ITEMS.get(q, {}).get("coords")
        if taxon_status(q) is True or not coords:
            continue
        d = min(distance_m(pos, c) for c in coords)
        if d > WD_MAX_DIST:
            out.append((q, round(d / 1000, 2)))
    return out


def commons_far(t, pos):
    """[(file, distanza in m, tipo)] dei file di Commons collegati (commons_photo_files) le cui coordinate
    distano più di COMMONS_MAX_DIST dall'albero; tipo "object" o "camera" (vedi update_url_cache)."""
    out = []
    for f in commons_photo_files(t):
        c = URL_STATUS.get("geo:" + f, {}).get("c")
        if c and (d := distance_m(pos, [c[1], c[0]])) > COMMONS_MAX_DIST:
            out.append((f, round(d), c[2]))
    return out


def wikidata_photos(t):
    """[(QID, "File:…")] delle foto (P18) degli elementi di wikidata=* che non sono taxon e non hanno coordinate
    (P625): le coordinate della foto su Commons sostituiscono quelle dell'elemento."""
    return [(q, "File:" + WD_ITEMS[q]["image"].replace("_", " ")) for q in qids(t, "wikidata")
            if taxon_status(q) is not True and not WD_ITEMS.get(q, {}).get("coords") and WD_ITEMS.get(q, {}).get("image")]


def wikidata_node_links(t, osm_id):
    """Collegamenti tra il nodo e Wikidata con P11693 «OpenStreetMap node ID»: ([(QID, [nodi di P11693])] degli
    elementi di wikidata=* che sono un albero, che nella regione solo questo nodo ha (WD_USES) e che con P11693 non
    indicano questo nodo, lista vuota se P11693 manca (consiglio hint_wd_nb, la modifica è su Wikidata; con altri
    nodi è il check wikidata_other_node);
    [QID] degli elementi-albero che indicano questo nodo con P11693 (WD_NODES) e non sono in wikidata=* (check
    wikidata_links_node: la modifica è su OSM)). Le voci della cache scritte prima di P11693 (senza "osm") non contano."""
    if osm_id is None:
        return [], []
    nid, mine = str(osm_id), qids(t, "wikidata")
    nb = [(q, e["osm"]) for q in mine if (e := WD_ITEMS.get(q, {})).get("tree") and "osm" in e
          and nid not in e["osm"] and WD_USES.get(q, 1) == 1]
    return nb, [q for q in WD_NODES.get(nid, []) if q not in mine]


def wikidata_value_gaps(t, issues=()):
    """[(QID, [chiavi])] degli elementi di wikidata=* a cui manca un valore che i tag dell'albero danno (consiglio
    hint_wd_val: la modifica è su Wikidata). Chiavi: species (o genus, senza species), sex, circumference (o diameter),
    height, diameter_crown, start_date (o planted_date). Solo elementi che sono un albero, non un taxon né un gruppo di
    alberi, e che nella regione solo questo nodo ha (WD_USES). Mai sui ceppi, né con un errore (issues) che mette in
    dubbio il collegamento (WD_LINK_ISSUES); i valori che non si leggono o con un errore (WD_VALUE_ISSUES) non contano.
    Le voci della cache scritte prima, senza "vals", non contano."""
    if "wikidata" not in t or t.get("natural") == "tree_stump" or (iss := set(issues)) & WD_LINK_ISSUES:
        return []
    items = [(q, e["vals"]) for q in qids(t, "wikidata") if (e := WD_ITEMS.get(q, {})).get("tree") and "vals" in e
             and "group" not in e["vals"] and taxon_status(q) is not True and WD_USES.get(q, 1) == 1]
    if not items:
        return []
    positive = lambda x: x is not None and x > 0
    sp = "species" if str(t.get("species") or "").strip() else "genus"
    tags = {"taxon": sp if str(t.get(sp) or "").strip() and not any(i.startswith(("species", "genus")) for i in iss) else None,
            "sex": "sex" if t.get("sex") in ("male", "female") else None,
            "trunk": ("circumference" if "circumference" in t else "diameter") if positive(circ_value(t)[0]) else None,
            "height": "height" if positive(tree_height(t)) else None,
            "crown": "diameter_crown" if positive(num(t.get("diameter_crown"))) else None,
            "date": tree_date_key(t) if start_date_key(tree_date(t)) is not None else None}
    keys = {v: k for v, k in tags.items() if k and not iss & WD_VALUE_ISSUES[v]}
    return [(q, ks) for q, vals in items if (ks := [k for v, k in keys.items() if v not in vals])]


TROPIC_LAT = 23.44   # gradi: tra i tropici niente inverno (come GAL_TROPIC in index.html)


def commons_license_ok(lic):
    """Vero se la licenza (testo di Fotoshi o di Panoramax, codice di iNaturalist) è accettata su Wikimedia Commons:
    CC0, CC BY, CC BY-SA, pubblico dominio, Licence Ouverte (etalab); non le non commerciali né le «senza opere derivate»."""
    s = " ".join(re.sub(r"[-_]", " ", str(lic or "")).upper().split())
    if re.search(r"\b(NC|ND)\b", s):
        return False
    return bool(re.match(r"(CC0|CC BY|PUBLIC DOMAIN|PDM|ETALAB|LICENCE OUVERTE|LO \d)", s))


def winter_day(day, lat):
    """Vero se il giorno di scatto (AAAA-MM-GG) è d'inverno alla latitudine dell'albero: stagioni meteorologiche,
    da dicembre a febbraio, a sud dell'equatore da giugno ad agosto; tra i tropici mai (come galSeason in index.html)."""
    if not day or abs(lat) < TROPIC_LAT:
        return False
    return int(day[5:7]) in ((6, 7, 8) if lat < 0 else (12, 1, 2))


# Riga «Foto in <stagione>» della scheda Completezza (nel tool QA solo in modalità Expert; la mappa dei monumentali la
# calcola in fetch_world.py, photo_seasons, con le stesse chiavi): "pq0"…"pq3" = giorno di scatto più recente delle
# foto dell'albero in ogni trimestre meteorologico (0 dicembre–febbraio, 1 marzo–maggio, 2 giugno–agosto, 3
# settembre–novembre; il nome della stagione lo dà la pagina secondo l'emisfero). Solo fuori dai tropici: la pagina
# esclude gli alberi tra i tropici dalla posizione. Senza richieste nuove: contano solo le foto con il giorno di scatto
# già noto, cioè i file di Commons dei tag e le foto (P18) di wikidata=* che hanno la voce "geo:" con "t" in
# url_status.json, le categorie di Commons ("q" di commons_cats.json), Panoramax, Fotoshi e le osservazioni di
# iNaturalist con una foto (quelle che inat_props considera: del tag, o collegate e piante)
SEASON_KEYS = ("pq0", "pq1", "pq2", "pq3")


def season_slot(day):
    """Trimestre meteorologico (0–3, vedi SEASON_KEYS) del giorno AAAA-MM-GG."""
    return int(day[5:7]) % 12 // 3


def photo_quarters(t, osm_id, lat):
    """{"pq0": giorno, …} dell'albero (vedi SEASON_KEYS), solo i trimestri con una foto; {} tra i tropici."""
    if abs(lat) < TROPIC_LAT:
        return {}
    files = commons_photo_files(t) + [f for _, f in wikidata_photos(t)]
    if wd := wikidata_image(t):
        files.append("File:" + wd.replace("_", " "))
    days = [(URL_STATUS.get("geo:" + f) or {}).get("t") or "" for f in dict.fromkeys(files)]
    for c in tree_commons_cats(t):
        days += (COMMONS_CATS.get(c) or {}).get("q") or []
    days += [panoramax_day(i) for i in panoramax_photo_ids(t, osm_id)]
    if v := fotoshi_tag(t)[1]:
        days.append(str((FOTOSHI.get(v) or {}).get("c") or ""))
    tag, obs = inat_ids(t), INAT.get("obs", {})
    linked = [str(i) for i in INAT.get("osm", {}).get(str(osm_id), [])] if osm_id is not None else []
    for i in dict.fromkeys(tag + linked):
        o = obs.get(i, {})
        if (o.get("o") or o.get("n")) and (i in tag or o.get("k") == "Plantae"):
            days.append(str(o.get("od") or ""))
    out = {}
    for d in days:
        if re.fullmatch(r"\d{4}-\d\d-\d\d", str(d)[:10]):
            k = SEASON_KEYS[season_slot(d[:10])]
            out[k] = max(out.get(k, ""), d[:10])
    return out


def wikidata_photo_hints(t, osm_id, pos):
    """Consigli hint_wd_img, hint_wd_win e hint_wd_sph: l'elemento di wikidata=* è un albero (non un taxon) e non ha
    l'immagine (P18), la veduta invernale (P5252) o l'immagine sferica (P4640), e l'albero ha una foto adatta. Righe
    "QID|tipo|foto" (hint_wd_win: "|giorno di scatto"), una per elemento, separate da "\n"; la modifica è su Wikidata.
    Tipi: c = file di Commons (wikimedia_commons, image, o di una categoria dell'albero); k = categoria di Commons con
    foto (solo hint_wd_img: "QID|k|Category:…|numero di foto"); da caricare prima su Commons, solo con una licenza che
    Commons accetta (commons_license_ok): f = Fotoshi (id), i = iNaturalist ("osservazione:foto", solo le foto aperte
    di inat_props), p = Panoramax (uuid). Per P18 e P5252 niente foto sferiche; i file già usati dall'elemento (P18,
    P5252, P4640) non si propongono per un'altra proprietà, tranne P18 sferica per P4640. Prima i file di Commons
    dell'albero, poi le categorie (commons_cats.json), poi Fotoshi, iNaturalist e Panoramax. hint_wd_win solo fuori dai
    tropici (winter_day); hint_wd_sph solo con le voci della cache che hanno "sphere" (scritte dopo l'11/12/2026)."""
    items = [(q, e) for q in qids(t, "wikidata") if (e := WD_ITEMS.get(q, {})).get("tree") and taxon_status(q) is not True]
    if not items:
        return {}
    lat = pos[1] if pos else 0
    # foto dell'albero: (tipo, riferimento, giorno, sferica)
    photos = [("c", f[5:], (URL_STATUS.get("geo:" + f) or {}).get("t") or "", bool(COMMONS360.get(f)))
              for f in commons_photo_files(t)]
    v = fotoshi_tag(t)[1]
    if FOTOSHI_ID.match(v) and commons_license_ok((FOTOSHI.get(v) or {}).get("license")):
        photos.append(("f", v, FOTOSHI[v].get("c") or "", False))
    obs = INAT.get("obs", {})
    linked = [str(i) for i in INAT.get("osm", {}).get(str(osm_id), [])] if osm_id is not None else []
    for i in dict.fromkeys(inat_ids(t) + linked):
        o = obs.get(i, {})
        if o.get("o") and (i in inat_ids(t) or o.get("k") == "Plantae") and commons_license_ok(o["o"][1]):
            photos.append(("i", f"{i}:{o['o'][0]}", o.get("od") or "", False))
    for i in panoramax_photo_ids(t, osm_id):   # anche le foto annotate sul nodo
        if isinstance(x := PANORAMAX.get(i), dict) and commons_license_ok(x.get("l")):
            photos.append(("p", i, x.get("d") or "", bool(x.get("s"))))
    cats = [(c, COMMONS_CATS[c]) for c in tree_commons_cats(t) if c in COMMONS_CATS]
    out = {"hint_wd_img": [], "hint_wd_win": [], "hint_wd_sph": []}
    for q, e in items:
        own = {"File:" + str(e.get(p) or "").replace("_", " ") for p in ("image", "winter", "sphere") if e.get(p)}
        commons = lambda kind, ref: kind != "c" or "File:" + ref not in own
        tag_c = [x for x in photos if x[0] == "c" and commons("c", x[1])]
        other = [x for x in photos if x[0] != "c"]
        if not e.get("image"):
            best = next((x for x in tag_c if not x[3]), None)
            cat = next(((c, x["n"]) for c, x in cats if x.get("n")), None)
            if best:
                out["hint_wd_img"].append(f"{q}|c|{best[1]}")
            elif cat:
                out["hint_wd_img"].append(f"{q}|k|{cat[0]}|{cat[1]}")
            elif best := next((x for x in other if not x[3]), None):
                out["hint_wd_img"].append(f"{q}|{best[0]}|{best[1]}")
        if not e.get("winter") and abs(lat) >= TROPIC_LAT:
            win = [x for x in tag_c if not x[3] and winter_day(x[2], lat)]
            win += [("c", f[5:], d, False) for _, x in cats for f, d in x.get("ws" if lat < 0 else "wn", [])
                    if commons("c", f[5:])]
            win += [x for x in other if not x[3] and winter_day(x[2], lat)]
            if win:
                out["hint_wd_win"].append(f"{q}|{win[0][0]}|{win[0][1]}|{win[0][2]}")
        if "sphere" in e and not e["sphere"]:
            sph = [x[1] for x in photos if x[0] == "c" and x[3]]
            if (p18 := str(e.get("image") or "").replace("_", " ")) and COMMONS360.get("File:" + p18):
                sph.append(p18)
            sph += [f[5:] for _, x in cats for f in x.get("s", [])]
            if sph:
                out["hint_wd_sph"].append(f"{q}|c|{sph[0]}")
            elif best := next((x for x in other if x[0] == "p" and x[3]), None):
                out["hint_wd_sph"].append(f"{q}|p|{best[1]}")
    return {k: "\n".join(v) for k, v in out.items() if v}


def wikidata_photo_far(t, pos):
    """[(QID, file, distanza in m, tipo)] delle foto di wikidata_photos le cui coordinate su Commons distano più di
    COMMONS_MAX_DIST dall'albero. Le foto già collegate all'albero (commons_photo_files) le controlla commons_far."""
    out, own = [], set(commons_photo_files(t))
    for q, f in wikidata_photos(t):
        c = URL_STATUS.get("geo:" + f, {}).get("c")
        if f not in own and c and (d := distance_m(pos, [c[1], c[0]])) > COMMONS_MAX_DIST:
            out.append((q, f, round(d), c[2]))
    return out


def not_taxon_tags(t):
    """species:wikidata e genus:wikidata che puntano a un elemento che non è un taxon: [(chiave, QID)]. Non gli elementi
    cancellati (wikidata_deleted)."""
    return [(k, q) for k in ("species:wikidata", "genus:wikidata") for q in qids(t, k)
            if taxon_status(q) is False and not (q in WD_REDIR and WD_REDIR[q] is None)]


def taxon_wikidata(t):
    """QID di wikidata=* che sono taxon (wikidata dovrebbe indicare il singolo albero)."""
    return [q for q in qids(t, "wikidata") if taxon_status(q) is True]


CYCLE_GROUP = {"deciduous": "d", "semi_deciduous": "d", "evergreen": "e", "semi_evergreen": "e"}


def cycle_ok(tag, expected):
    """leaf_cycle compatibile con quelli attesi: deciduous e semi_deciduous (come evergreen e semi_evergreen) sono equivalenti."""
    return CYCLE_GROUP[tag] in {CYCLE_GROUP[e] for e in expected}


def type_ok(tag, expected, palm_like=False):
    """leaf_type compatibile: leafless non si confronta con la lista. Per le palme e le piante dall'aspetto di palma
    (palm_like, vedi palm_like) palm e broadleaved sono equivalenti; per le altre, palm non vale come broadleaved."""
    return tag == expected or tag == "leafless" or (palm_like and {tag, expected} == {"palm", "broadleaved"})


# Palme (#55). Le liste della wiki OSM non hanno palm tra i leaf_type: i generi di Arecaceae sono elencati qui.
# Minuscolo, come li confronta tree_genus.
PALM_GENERA = frozenset("""phoenix washingtonia trachycarpus chamaerops butia syagrus roystonea cocos livistona sabal
brahea jubaea archontophoenix howea dypsis chrysalidocarpus arecastrum areca elaeis caryota bismarckia copernicia rhapis
rhopalostylis wodyetia ravenea euterpe acrocomia borassus corypha latania hyophorbe pritchardia trithrinax nannorrhops
serenoa adonidia veitchia ptychosperma raphia attalea bactris mauritia ceroxylon parajubaea chamaedorea hyphaene thrinax
coccothrinax arenga licuala rhapidophyllum dictyosperma cyrtostachys hedyscepe phytelephas oenocarpus astrocaryum
aiphanes calamus metroxylon nypa pseudophoenix carpentaria normanbya saribus kentia neodypsis chambeyronia geonoma
socratea iriartea lodoicea medemia acoelorrhaphe acoelorraphe allagoptera lytocaryum beccariophoenix pinanga wallichia
salacca erythea chelyocarpus cryosophila orania synechanthus""".split())
# Piante che non sono palme ma ne hanno l'aspetto (cicadee, yucche, dracene, banani, felci arboree…): con
# leaf_type=palm non sono segnalate da leaf_type_mismatch, ma non sono disegnate come palme
PALM_LIKE_GENERA = frozenset("""yucca cordyline dracaena cycas zamia encephalartos dioon macrozamia musa ensete
strelitzia ravenala pandanus dicksonia cyathea sphaeropteris alsophila beaucarnea nolina dasylirion xanthorrhoea kingia
furcraea aloe aloidendron carica""".split())


def tree_genus(t):
    """Genere dell'albero, minuscolo: da genus se è di una sola parola, altrimenti dalla prima parola di species o,
    se manca, di taxon."""
    return _tree_genus(t.get("genus"), t.get("species") or t.get("taxon") or "")


@functools.lru_cache(maxsize=None)
def _tree_genus(g, sp):
    if g and len(genus_words(g)) == 1:
        g = genus_words(g)[0]
    else:
        g = genus_of_species(sp)
    return g.lstrip("× ").casefold()


def is_palm(t):
    """Palma: taxon:family, family, taxon o genus = Arecaceae, taxon:en=Palm, crown_type=I, oppure un genere di
    PALM_GENERA. Vale più di leaf_type (tranne leafless): una palma con leaf_type=broadleaved è disegnata come palma."""
    # i tag si guardano solo se ci sono: quasi nessun albero li ha, e la funzione è chiamata più volte per albero
    for k in ("taxon:family", "family", "taxon", "genus"):
        if (v := t.get(k)) and v.strip().casefold() == "arecaceae":
            return True
    if ((v := t.get("taxon:en")) and v.strip().casefold() == "palm") or ((v := t.get("crown_type")) and v.strip() == "I"):
        return True
    return tree_genus(t) in PALM_GENERA


def palm_like(t):
    """Palma o pianta dall'aspetto di palma: leaf_type=palm non è un errore."""
    return is_palm(t) or tree_genus(t) in PALM_LIKE_GENERA


def genus_ref(t):
    """(nome, voce) del genere nella lista: dal tag genus se è di una sola parola, altrimenti dalla species."""
    g = t.get("genus")
    g = genus_words(g)[0] if g and len(genus_words(g)) == 1 else (genus_of_species(t["species"]) if t.get("species") else "")
    return GENUS_REF.get(g.lstrip("× ").casefold()) if g else None


def leaf_species_ref(t, key):
    """Voce della lista delle specie con il valore di key (leaf_type o leaf_cycle), se species=* è una sola specie
    della lista; altrimenti None (la stima viene dal genere). Se il nome ha altro dopo genere ed epiteto (cultivar,
    autore, rango: Quercus robur 'Fastigiata'), vale la specie della lista con lo stesso genere ed epiteto, come per i
    limiti delle misure (species_max_limit); non per un ibrido scritto con i due genitori (Salix alba × fragilis)."""
    sp = t.get("species")
    ref = _leaf_species_ref(sp)[1] if sp and ";" not in sp else None
    return ref if ref and ref.get(key) else None


@functools.lru_cache(maxsize=None)
def _leaf_species_ref(sp):
    """(nome, voce) della specie della lista per le foglie di species (vedi leaf_species_ref); (None, None) se manca."""
    if ref := SPECIES_REF.get(norm_species(sp)):
        return sp.strip(), ref
    if any(w in HYBRID_SIGNS for w in sp.split()[2:]):
        return None, None
    return SPECIES_REF_BIN.get(binomial(sp), (None, None))


def leaf_tags(t):
    """Tag da cui stimare leaf_type e leaf_cycle per il disegno (to_feature): t, oppure, senza species né genus, t con
    il valore di taxon=* come genus (una parola) o come species (taxon=Olea europaea). Solo per le stime e il
    consiglio della scheda: i check sulle foglie continuano a guardare species e genus."""
    if t.get("species") or t.get("genus"):
        return t
    tx = " ".join(str(t.get("taxon") or "").split())
    if not tx or ";" in tx or "=" in tx:
        return t
    return {**t, "genus" if len(name_words(tx)) == 1 else "species": tx}


def leaf_type_estimate(t):
    """leaf_type per il disegno: per le palme (is_palm) palm, altrimenti quello delle liste (leaf_type_list)."""
    return "palm" if is_palm(t) else leaf_type_list(t)


def leaf_type_list(t):
    """leaf_type ricavato dalle liste della wiki: dalla specie; se non è nella lista, dal genere. È il valore che si
    propone quando manca: palm non si propone mai (#55: leaf_type=palm è tollerato, non suggerito), e per le palme
    le liste danno broadleaved."""
    if ref := leaf_species_ref(t, "leaf_type"):
        return ref["leaf_type"]
    g = genus_ref(t)
    return g[1].get("leaf_type") if g else None


def leaf_cycle_estimate(t):
    """leaf_cycle ricavato dalle liste della wiki, come leaf_type_estimate; None se il genere li ammette entrambi."""
    if ref := leaf_species_ref(t, "leaf_cycle"):
        return ref["leaf_cycle"]
    g = genus_ref(t)
    cycles = g[1].get("leaf_cycle") or [] if g else []
    return cycles[0] if len(cycles) == 1 else None


# --- species scritta male: confronto con la lista delle specie ---
# Il nome (genere + epiteto, senza il segno di ibrido ×) si confronta con quelli della lista contando le lettere
# da cambiare (distanza di Levenshtein). Tarato sui dati: con 1 lettera sono quasi sempre errori di battitura
# (Olea europeea, Phoenix dactilifera); con 2 anche specie vere assenti dalla lista (Myrtus communis -> Pyrus
# communis), quindi a 2 si segnala solo se il genere scritto non è un genere noto; da 3 in su troppi falsi positivi.
@functools.lru_cache(maxsize=None)
def binomial(sp):
    """Genere ed epiteto normalizzati, senza ×: 'Citrus × limon L.' -> 'citrus limon'."""
    words = [w for w in norm_species(sp).split() if w != "×"]
    return " ".join(words[:2])


SPECIES_BIN = {}
for _name in _LIST:
    SPECIES_BIN.setdefault(binomial(_name), _name)
for _alt in _WL.get("synonyms", {}):        # i sinonimi della whitelist valgono come nomi della lista
    SPECIES_BIN.setdefault(binomial(_alt), _alt)
# generi veri che non sono nelle liste della wiki ma differiscono di poco da un genere che c'è (genera di
# whitelist.json: Chimonanthus, a una lettera da Chionanthus): valgono come generi noti, così genus_typo non li segnala
KNOWN_GENERA = ({b.split()[0] for b in SPECIES_BIN} | set(GENUS_REF)
                | {g.casefold() for g in _WL.get("genera", [])})
# voci della lista che sono solo genere ed epiteto (con il segno di ibrido), per genere ed epiteto: le foglie di una
# cultivar o di un nome con l'autore sono quelle della specie (leaf_species_ref); non le cultivar della lista
SPECIES_REF_BIN = {binomial(_name): (_name, _v) for _name, _v in _LIST.items()
                   if len([w for w in norm_species(_name).split() if w != "×"]) == 2}
# epiteti delle specie della lista, di qualunque genere (species_epithet_case); non le cultivar ("Ulmus 'New Horizon'")
LIST_EPITHETS = {b.split()[1] for b, _name in SPECIES_BIN.items()
                 if len(b.split()) > 1 and name_words(_name)[1][:1].islower()}
# nomi scientifici delle specie che si riconoscono in species:xx (species_lang_scientific), per genere ed epiteto: le
# voci della lista di genere ed epiteto e basta, i sinonimi e le specie vere di species_typo di whitelist.json, scritti
# come lì ({"prunus pensylvanica": "Prunus pensylvanica"})
SCI_SPECIES = {b: n for b, (n, _v) in SPECIES_REF_BIN.items()}
for _name in [*_WL.get("synonyms", {}), *_WL.get("species_typo", [])]:
    SCI_SPECIES.setdefault(binomial(_name), _name)


def levenshtein(a, b, limit):
    """Distanza di Levenshtein tra a e b, o limit + 1 se è maggiore di limit."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        if min(cur) > limit:
            return limit + 1
        prev = cur
    return prev[-1]


@functools.lru_cache(maxsize=None)
def species_typo(sp):
    """Specie della lista che species probabilmente voleva scrivere, o None."""
    if ";" in sp:
        return None
    # genere e cultivar senza epiteto (Magnolia 'Susan'): la cultivar non è un epiteto da confrontare
    # (anche dopo il segno di ibrido: Magnolia x 'Vulcan')
    words = [w for w in name_words(sp) if w not in HYBRID_SIGNS]
    if len(words) > 1 and words[1][:1] in "'‘’`´\"“”":
        return None
    b = binomial(sp)
    # in whitelist (genere ed epiteto, senza ×: vale anche con la cultivar, Prunus × incam 'Okame')
    if b in TYPO_WHITELIST:
        return None
    if len(b.split()) < 2 or b in SPECIES_BIN:   # una parola: c'è già il check; in lista (anche cultivar): ok
        return None
    best, dist = None, 3
    letters = sorted(b)
    for cand, name in SPECIES_BIN.items():
        # stesse lettere in un altro ordine, nello stesso genere ("Prunus serratula" -> "Prunus serrulata"): vale più
        # della specie più vicina per lettere cambiate (qui "Prunus serrula")
        if len(cand) == len(b) and cand.split()[0] == b.split()[0] and sorted(cand) == letters:
            return name
        d = levenshtein(b, cand, 2)
        if d < dist:
            best, dist = (cand, name), d
    if best is None:
        return None
    # una specie della whitelist vicina almeno quanto quella della lista ("Quercus myrsinfolia": a una lettera da
    # "Quercus myrsinifolia", a due da "Quercus myrtifolia"): la specie da proporre può non essere in lista, quindi
    # nessuna proposta
    if any(levenshtein(b, w, dist) <= dist for w in TYPO_WHITELIST):
        return None
    # un'altra specie della lista (non un sinonimo) vicina quanto la prima trovata ("Pirus piraster": a due lettere sia
    # da "Pyrus pyraster" sia da "Pinus pinaster"): proposta incerta
    if any(c != best[0] and group_name(n) != group_name(best[1]) and levenshtein(b, c, dist) <= dist
           for c, n in SPECIES_BIN.items()):
        return None
    # epiteto con un'altra iniziale ("Quercus ruber" -> "Quercus suber") quando un'altra specie dello stesso genere,
    # con la stessa iniziale, è a una sola lettera in più ("Quercus robur", "Quercus rubra"): proposta incerta
    gw, ew = b.split()[:2]
    if best[0].split()[1][:1] != ew[:1] and any(
            c.split()[0] == gw and c.split()[1:2] and c.split()[1][:1] == ew[:1] and levenshtein(b, c, dist + 1) <= dist + 1
            for c in SPECIES_BIN):
        return None
    if dist == 2 and b.split()[0] != best[0].split()[0] and b.split()[0] in KNOWN_GENERA:
        return None   # genere diverso ed esistente: probabilmente un'altra specie, non un errore
    # seconda parola maiuscola di cinque lettere o meno, con due lettere cambiate e il genere scritto giusto ("Magnolia
    # Susan" -> "Magnolia yulan"): una cultivar senza virgolette (species_common_name), non un errore di battitura
    if (dist == 2 and b.split()[0] == best[0].split()[0] and len(b.split()[1]) <= 5
            and len(words) > 1 and words[1][:1].isupper()):
        return None
    return best[1]


def group_name(sp):
    """Nome normalizzato della specie, uguale per un nome e i suoi sinonimi (whitelist.json)."""
    n = norm_species(sp)
    return norm_species(GROUP_NAME.get(n, n))


def same_species(a, b):
    """a e b sono la stessa specie della lista o della whitelist (a può essere None)."""
    return bool(a) and group_name(a) == group_name(b)


def same_binomial(a, b):
    """a e b hanno lo stesso genere ed epiteto, direttamente o per i sinonimi della whitelist, anche di un altro
    genere (Sorbus intermedia = Hedlundia intermedia). Cultivar, varietà e autore dopo l'epiteto non contano."""
    ba, bb = binomial(a), binomial(b)
    if ba == bb:
        return True
    syn = {binomial(k): binomial(v) for k, v in SYNONYMS.items()}   # sinonimi come genere ed epiteto
    return syn.get(ba, ba) == syn.get(bb, bb)


def species_list_mismatches(t):
    """Incoerenze con le liste della wiki OSM: (codici, proprietà per i messaggi). species:wikidata si
    confronta con la lista delle specie; leaf_type e leaf_cycle con la specie e, se non è in lista, con il genere."""
    issues, props = [], {}
    from_genus = False   # exp_for è un genere: exp_genus, scritto solo insieme a un errore
    sp = t.get("species")
    if sp and ";" in sp:
        return issues, props
    ref = SPECIES_REF.get(norm_species(sp)) if sp and SPECIES_REF else None
    wd = (t.get("species:wikidata") or "").strip()
    # il QID va bene anche se su Wikidata il suo nome scientifico o il suo basionimo è proprio species (la lista wiki
    # può usare l'altro nome: Mespilus germanica = Crataegus germanica)
    if (sp and SPECIES_REF and wd and ";" not in wd and wd not in WD_WHITELIST.get(norm_species(sp), ())
            and binomial(sp) not in wd_names(wd)):
        if ref and ref.get("wikidata") and wd != ref["wikidata"]:
            issues.append("wikidata_mismatch")
            props.update(sp_wd=wd, exp_wd=ref["wikidata"])
        # QID noto, ma assegnato a un'altra specie; non se è la specie che species voleva scrivere (errore di
        # battitura: lo segnala species_typo, e correggendo species il QID va già bene)
        elif not ref and wd in QID_TO_SPECIES and not same_species(species_typo(sp.strip()), QID_TO_SPECIES[wd]):
            issues.append("wikidata_mismatch")
            props.update(sp_wd=wd, exp_sp=QID_TO_SPECIES[wd])
    # foglie: anche dalla specie con lo stesso genere ed epiteto, per una cultivar o un nome con l'autore (Quercus
    # robur 'Fastigiata': exp_for = Quercus robur); species:wikidata sopra resta confrontato con il nome esatto
    leaf_for, leaf_ref = _leaf_species_ref(sp) if sp and SPECIES_REF else (None, None)
    if leaf_ref:
        exp_for, exp_lt = leaf_for, leaf_ref.get("leaf_type")
        exp_lc = [leaf_ref["leaf_cycle"]] if leaf_ref.get("leaf_cycle") else []
    else:
        g = genus_ref(t)
        exp_for, exp_lt, exp_lc = (g[0], g[1].get("leaf_type"), g[1].get("leaf_cycle") or []) if g else (None, None, [])
        from_genus = bool(g)            # exp_for è un genere: il sito scrive "il genere X" / "the genus X"
    lt, lc = t.get("leaf_type"), t.get("leaf_cycle")
    # leaf_type=palm senza species né genus confrontabili: il genere si prende anche dalla prima parola di taxon
    # (taxon=Ginkgo biloba), solo per questo confronto
    if lt == "palm" and not exp_for and not palm_like(t) and (g := GENUS_REF.get(tree_genus(t))):
        exp_for, exp_lt = g[0], g[1].get("leaf_type")
        from_genus = True
    # leaf_type=palm su un albero che per la lista è broadleaved si segnala, tranne che per le palme e le piante
    # dall'aspetto di palma (palm_like); una palma con leaf_type=broadleaved non si segnala. Per i generi di
    # LEAF_TYPE_GENERA (Tamarix, Cycas) vale ogni leaf_type elencato in whitelist.json, anche con la specie in lista
    if (exp_for and lt in LEAF_TYPE and exp_lt and not type_ok(lt, exp_lt, palm_like(t))
            and lt not in LEAF_TYPE_GENERA.get(tree_genus(t), ())):
        issues.append("leaf_type_mismatch")
        props.update(exp_lt=exp_lt, exp_for=exp_for)
    if exp_for and lc in LEAF_CYCLE and exp_lc and not cycle_ok(lc, exp_lc):
        issues.append("leaf_cycle_mismatch")
        props.update(exp_lc=";".join(exp_lc), exp_for=exp_for)   # più cicli separati da ";": li unisce il sito
    if issues and from_genus and "exp_for" in props:
        props["exp_genus"] = True
    return issues, props


SPECIES_FORM = re.compile(r"[A-Z][a-zë-]+ [a-zë-]+")


@functools.lru_cache(maxsize=None)
def not_in_list(sp):
    """species ha la forma di una specie (due parole: genere con la maiuscola ed epiteto minuscolo; il segno di ibrido
    × non conta) ma non è nella lista wiki, nemmeno come sinonimo, scritta con "x" o senza il segno ×."""
    sp = sp.strip()
    if ";" in sp or not SPECIES_FORM.fullmatch(" ".join(name_words(sp))):
        return False
    return norm_species(sp) not in SPECIES_REF and norm_species(sp) not in SYNONYMS and _leaf_species_ref(sp)[1] is None


def species_limit(t):
    """Limiti e rapporti di species_limits.json per la specie dell'albero. I sinonimi della whitelist e le scritture
    diverse del nome di un gruppo ("x" al posto di "×") usano la voce del nome della lista wiki (GROUP_NAME)."""
    sp = t.get("species")
    return _species_limit(sp) if sp else None


@functools.lru_cache(maxsize=None)
def _species_limit(sp):
    sp = GROUP_NAME.get(norm_species(sp), sp)
    return SPECIES_LIMITS.get(" ".join(sp.split()).lower())


@functools.lru_cache(maxsize=None)
def _limit_by_binomial(sp):
    b = binomial(sp)
    return next((v for k, v in SPECIES_LIMITS.items() if binomial(k) == b), None)


def species_max_limit(t):
    """Limiti massimi (altezza e circonferenza) per i check height_species e circumference_species: quelli di
    species_limit o, se il nome ha altro dopo genere ed epiteto (cultivar, autore, rango: Pyrus calleryana
    'Chanticleer'), quelli della specie con lo stesso genere ed epiteto. I rapporti (height_circ_ratio) restano solo
    del nome esatto: una cultivar colonnare o nana ha un'altra forma."""
    sp = t.get("species")
    return _species_max_limit(sp) if sp else None


@functools.lru_cache(maxsize=None)
def _species_max_limit(sp):
    if lim := _species_limit(sp):
        return lim
    # non per un ibrido scritto con i due genitori (Salix alba × fragilis): non è la prima specie
    if ";" in sp or any(w in HYBRID_SIGNS for w in sp.split()[2:]):
        return None
    return _limit_by_binomial(sp)


LEAF_TYPE = {"broadleaved", "needleleaved", "leafless", "palm"}
LEAF_CYCLE ={"deciduous", "semi_deciduous", "evergreen", "semi_evergreen"}

# Il raggio di ripiego della chioma (quando manca diameter_crown) non è nei dati: lo ricava il sito da id, specie o
# genere, cultivar, data, denotation, "mg" e check monument_denotation (fallbackCrown in index.html, issue #45)
DEFAULT_STUMP_R = 0.25  # m, raggio della X di un ceppo senza circumference


# --- misure con unità (https://wiki.openstreetmap.org/wiki/Map_features/Units) ---
# Unità nella forma corretta di OSM (numero, spazio, unità minuscola: "150 cm") e fattore per i metri; ft e in si
# leggono ma, come in Osmose, si propone di scriverli con ' e " (30', 7'4")
LEN_UNITS = {"m": 1, "cm": 0.01, "mm": 0.001, "km": 1000, "ft": 0.3048, "in": 0.0254}
# Altre scritture comprensibili: il valore si usa, ma il check unit_format propone la forma corretta
LEN_ALIASES = {"metre": "m", "metres": "m", "meter": "m", "meters": "m", "mt": "m", "mtr": "m",
               "feet": "ft", "foot": "ft", "inch": "in", "inches": "in"}
# il numero può iniziare con il punto (.75): si legge 0.75; non è un errore, index.html dà un consiglio
LEN_RE = re.compile(r"^\s*([+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+))(\s*)([a-zA-Z]*)\s*$")
# virgola seguita da tre cifre dopo un numero da 1 a 999 (1,200): può essere la virgola decimale (1.2) o il separatore
# delle migliaia (1200). Il valore non si usa (niente disegno, primati, rapporti) e resta solo il check comma; "0,250"
# non è ambiguo
AMBIGUOUS_COMMA = re.compile(r"^[+-]?[1-9]\d{0,2},\d{3}$")
# piedi e pollici: 7'4" (forma della wiki); solo pollici: 5". Con le parole (7 ft 4 in, 7 feet 4 inches) o con apici
# diversi da ' e " (7′4″, 7’4”, 7'4'') il valore si usa ma è segnalato. Gli spazi (7' 4") non sono un errore (anche
# Osmose li accetta): index.html dà un consiglio
# Piedi con i decimali (9.5'): la wiki non li prevede, ma il valore è chiaro; si usa e, con DECIMAL_FEET_FIX, si
# propone 9'6" (feet_inch). Con i decimali nei piedi non si accettano anche i pollici (9.5'6" non si legge)
# DECIMAL_FEET_FIX: se False, 9.5' si legge senza segnalarlo e per 9.5 ft si propone 9.5'.
# Perché è True (decisione del 3/12/2026):
# - la wiki OSM scrive piedi e pollici solo come 7'4" (https://wiki.openstreetmap.org/wiki/Map_features/Units);
# - Osmose segnala i piedi con i decimali sulle chiavi che controlla (es. height=56.58' su node 12009916869), ma non su
#   diameter e diameter_crown: le regole che usa sono quelle di JOSM tradotte in Python
#   (https://github.com/osmose-qa/osmose-backend/blob/dev/plugins/Josm_numeric.py), e JOSM non guarda quelle chiavi;
#   l'altro controllo di Osmose (plugins/Number.py) guarda solo che sia un numero, non l'unità;
# - un mapper americano (watmildon, Slack, 3/12/2026): «9.5'» si legge bene (nel parlato «one and a half feet» è
#   normale), «.58'» no; quasi certamente voleva dire 7 pollici (7/12 = 0.583). Per estensione dalle regole di JOSM, i
#   piedi con i decimali andrebbero segnalati su tutte le misure.
# Proporre piedi e pollici (56.58' -> 56'7") rende esplicito il valore probabilmente voluto.
DECIMAL_FEET_FIX = True
FEET_INCH = re.compile(r"^\s*(?:(\d+(?:[.,]\d+)?)\s*(?:'|’|′|ft|feet|foot)\s*)?(?:(\d+(?:[.,]\d+)?)\s*(?:\"|''|”|″|in|inch|inches)\s*)?$",
                       re.I)
WRONG_QUOTES = re.compile(r"’|′|”|″|''|[a-zA-Z]")


def feet_inch(ft):
    """Piedi con i decimali nella forma della wiki: 9.5 -> 9'6", 30 -> 30' (pollici arrotondati a un decimale)."""
    whole, inch = int(ft), round((ft - int(ft)) * 12, 1)
    if inch >= 12:
        whole, inch = whole + 1, 0
    return f"{whole}'" + (f'{inch:g}"' if inch else "")


def parse_length(v, default=1.0):
    """Misura in metri da un valore OSM, e la forma corretta da proporre se è scritta in modo non standard.
    default: metri per unità quando l'unità manca (1 = metri; 0.001 per diameter, in millimetri).
    Restituisce (metri, correzioni): correzioni è [] se la forma è corretta, altrimenti le scritture da proporre
    (es. "8 metres" -> ["8", "8 m"]; "2 M" su diameter -> ["2000", "2 m"]; 7′4″ -> ['7'4"']).
    (None, []) se il valore non è leggibile."""
    return (None, []) if v is None else _parse_length(str(v), default)


@functools.lru_cache(maxsize=None)
def _parse_length(s, default):
    """parse_length per valore: le stesse misure si ripetono e ogni albero le legge più volte (check, disegno,
    primati). La lista delle correzioni è condivisa tra le chiamate: non va modificata."""
    if m := LEN_RE.match(s):
        n, space, unit = m.group(1).replace(",", "."), m.group(2), m.group(3)
        if n.lstrip("+-").startswith("."):         # numero senza lo zero davanti al punto (.75): nelle correzioni
            n = n.replace(".", "0.", 1)            # proposte si scrive con lo zero
        if AMBIGUOUS_COMMA.match(m.group(1)):
            return None, []                        # 1,200: 1.2 oppure 1200, non si usa (resta il check comma)
        if not unit:
            return float(n) * default, []          # solo numero (l'eventuale virgola è il check comma)
        canon = unit.lower()
        canon = LEN_ALIASES.get(canon, canon)
        if canon not in LEN_UNITS:
            return None, []
        x = float(n) * LEN_UNITS[canon]
        # piedi e pollici con le lettere (30 ft, 5 in): come Osmose, si propone 30' e 5"
        if canon in ("ft", "in"):
            if canon == "in":
                return x, [n + '"']
            return x, [feet_inch(float(n)) if DECIMAL_FEET_FIX else n + "'"]
        if unit == canon and space == " ":
            return x, []
        # forma corretta con l'unità e, se c'è, quella senza unità (metri; millimetri per diameter):
        # "8 metres" -> 8 oppure 8 m; diameter "2 M" -> 2000 oppure 2 m
        fix = [f"{n} {canon}"]
        if canon == "m" or LEN_UNITS[canon] == default:
            fix.insert(0, f"{x / default:.10g}")
        return x, fix
    m = FEET_INCH.match(s)
    if m and (m.group(1) or m.group(2)):
        ft_, inch = float((m.group(1) or "0").replace(",", ".")), float((m.group(2) or "0").replace(",", "."))
        if ft_ != int(ft_):                        # piedi con i decimali (9.5'): senza pollici, si propone 9'6"
            if m.group(2):
                return None, []
            if DECIMAL_FEET_FIX:
                return ft_ * 0.3048, [feet_inch(ft_)]
            ok = not WRONG_QUOTES.search(s)        # 9.5' va bene; 9.5′ o 9.5 feet: si propone 9.5'
            return ft_ * 0.3048, [] if ok else [f"{m.group(1).replace(',', '.')}'"]
        ft_ = int(ft_)
        if not WRONG_QUOTES.search(s):
            return ft_ * 0.3048 + inch * 0.0254, []
        i = (m.group(2) or "").replace(",", ".")
        fix = (f"{m.group(1)}'" if m.group(1) else "") + (f'{i}"' if i else "")
        return ft_ * 0.3048 + inch * 0.0254, [fix]
    return None, []


def num(v):
    """Misura in metri (vedi parse_length); None se manca o non è leggibile."""
    return parse_length(v)[0]


UUID = re.compile(r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


# Più foto di Panoramax sullo stesso nodo: chiavi numerate (panoramax:0, panoramax:1…), con o senza panoramax=*. La wiki
# non dice da che numero si parte (https://wiki.openstreetmap.org/wiki/Key:panoramax)
PANORAMAX_KEY = re.compile(r"panoramax(?::\d+)?")


def panoramax_keys(t):
    """Chiavi dell'albero con le foto di Panoramax: panoramax, poi quelle numerate in ordine di numero."""
    keys = [k for k in t if k.startswith("panoramax") and PANORAMAX_KEY.fullmatch(k)]
    return sorted(keys, key=lambda k: int(k[10:] or -1)) if len(keys) > 1 else keys   # k[10:]: il numero


def panoramax_ids(t):
    """UUID da panoramax=* e dalle chiavi numerate (panoramax_keys), senza doppioni (anche separati da ';'; ignora
    parametri tipo &xyz=)."""
    return list(dict.fromkeys(x.lower() for k in panoramax_keys(t) for x in UUID.findall(t[k])))


NUMERIC_TAGS = ("circumference", "height", "diameter_crown", "diameter")

# min_height (https://wiki.openstreetmap.org/wiki/Key:min_height): quota della base sopra il suolo, per un albero su un
# tetto o una terrazza; height è allora la quota della cima, e l'albero è alto height − min_height. Vale solo se i
# due valori sono numeri semplici in metri (117, 2.5) e min_height è minore di height: con virgole, unità o valori
# non leggibili restano i check su height com'è scritto, e le correzioni proposte riguardano il tag vero
PLAIN_M = re.compile(r"^\s*\d+(?:\.\d+)?\s*$")


def min_height_m(t):
    """min_height in metri se va sottratta a height (vedi PLAIN_M), altrimenti None."""
    h, mh = str(t.get("height", "")), str(t.get("min_height", ""))
    if not (PLAIN_M.match(h) and PLAIN_M.match(mh)):
        return None
    return float(mh) if 0 < float(mh) < float(h) else None


def tree_height(t):
    """Altezza dell'albero in metri: height, meno min_height se c'è (min_height_m); None se manca o non si legge."""
    h = num(t.get("height"))
    mh = min_height_m(t)
    return h - mh if h is not None and mh is not None else h


# diameter: senza unità è in millimetri (https://wiki.openstreetmap.org/wiki/Key:diameter), a differenza di
# circumference, height e diameter_crown, che sono in metri
DIAM_DEFAULT = 0.001
DIAM_RE = re.compile(r"^\s*(\d+(?:[.,]\d+)?|[.,]\d+)\s*([a-zA-Z]*)\s*$")
DIAM_MM_MIN = 10   # sotto: diameter senza unità troppo piccolo per i millimetri (tronco < 1 cm), check diameter_unit
# circumference e diameter insieme: segnalati se la circonferenza si scosta più del 20% da π × diametro (check
# circ_diam_mismatch). Il margine lascia passare le imprecisioni di misura (tronchi non rotondi, quote diverse);
# nei dati gli scarti sono quasi tutti sotto il 10% o molto grandi
CIRC_DIAM_TOL = 0.2


def diameter_small(t):
    """Vero se diameter non ha unità e vale meno di DIAM_MM_MIN (es. diameter=0.5): in millimetri sarebbe un
    tronco di meno di 1 cm. Lo zero è già segnalato da number_invalid."""
    return "diameter" in t and _diameter_small(str(t["diameter"]))


@functools.lru_cache(maxsize=None)
def _diameter_small(v):
    m = DIAM_RE.match(v)
    return bool(m) and not m.group(2) and 0 < float(m.group(1).replace(",", ".")) < DIAM_MM_MIN


def diameter_m(t):
    """Diametro del tronco in metri da diameter=*: senza unità in mm, altrimenti con l'unità scritta
    (vedi parse_length). None se manca, non è leggibile o è troppo piccolo per i millimetri (diameter_small)."""
    if "diameter" not in t or diameter_small(t):
        return None
    return parse_length(t["diameter"], DIAM_DEFAULT)[0]


def unit_fixes(t):
    """Tag numerici con l'unità scritta in modo non standard ma comprensibile (8 metres, 2 M, 150cm, 12 mt, 7′4″):
    [(chiave, valore, [correzioni])]. Il valore è comunque usato per disegnare l'albero."""
    out = []
    for k in NUMERIC_TAGS:
        if k in t and not bad_number(t[k]):
            v, fix = parse_length(t[k], DIAM_DEFAULT if k == "diameter" else 1)
            if fix:
                out.append((k, t[k], fix))
    return out


def circ_value(t):
    """Circonferenza in m, e se deriva da diameter. Se manca circumference ma c'è diameter si usa
    π × diametro (vedi diameter_m); se ci sono entrambi i tag, diameter è ignorato."""
    if "circumference" in t:
        return num(t["circumference"]), False
    d = diameter_m(t)
    return (d * math.pi, True) if d is not None else (None, False)


def comma_tags(t):
    """Tag numerici scritti con la virgola decimale (2,9 invece di 2.9); diameter è controllato anche se ignorato.
    Solo se il valore è un numero: gli elenchi ("10, 12", "66,60,51", "14 x 16,30") li segnala number_invalid."""
    return [k for k in NUMERIC_TAGS if "," in str(t.get(k, "")) and not bad_number(t[k])]


# --- check su numeri, collegamenti e fonti monumentali ---
WIKIDATA = re.compile(r"^Q[1-9]\d*$")
UUID_START = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}(?:&.*)?$")
URL = re.compile(r"^https?://\S+$", re.I)


def bad_number(v):
    """Vero se il valore non è una misura leggibile (numero con o senza unità, vedi parse_length) oppure è <= 0.
    Segnala quindi testo, intervalli, elenchi, unità sconosciute e valori nulli o negativi. Un numero come 1,200
    (AMBIGUOUS_COMMA) non si legge ma è un numero: c'è il check comma."""
    if (m := LEN_RE.match(str(v))) and AMBIGUOUS_COMMA.match(m.group(1)):
        unit = LEN_ALIASES.get(m.group(3).lower(), m.group(3).lower())
        return m.group(1).startswith("-") or (unit != "" and unit not in LEN_UNITS)
    x = parse_length(v)[0]
    return x is None or x <= 0


def bad_numeric_tags(t):
    return [k for k in NUMERIC_TAGS if k in t and bad_number(t[k])]


# wikimedia_commons=File:… : il nome del file finisce con un'estensione (.jpg, .png, .ogg…), come in commonsOfImage
# (index.html)
FILE_EXT = re.compile(r"\.[A-Za-z0-9]{2,5}$")
# Indirizzo di una pagina di Commons (…/wiki/File:… o …/wiki/Category:…, anche con commons.m.) e di un file aperto
# dalla pagina di una categoria o di una voce (…#/media/File:…)
COMMONS_PAGE_URL = re.compile(r"^https?://commons\.(?:m\.)?wikimedia\.org/wiki/(File|Category):([^?#]+)", re.I)
COMMONS_MEDIA_URL = re.compile(r"^https?://commons\.(?:m\.)?wikimedia\.org/[^#]*#/media/File:([^?#]+)$", re.I)


# caratteri codificati come in un indirizzo (%22 al posto di "): un titolo di Commons non li può contenere
ENCODED_CHAR = re.compile(r"%[0-9A-Fa-f]{2}")


def commons_value_ok(x):
    """Vero se x è un titolo di Commons: Category:… oppure File:… con l'estensione del file, senza caratteri codificati."""
    return not ENCODED_CHAR.search(x) and (x.startswith("Category:") or (x.startswith("File:") and bool(FILE_EXT.search(x))))


def commons_decoded(x):
    """Titolo di Commons scritto con i caratteri codificati (Category:1_Winterlinde_%22Klafterlinde%22), decodificato e
    con gli spazi; None se non lo è o se decodificato non vale."""
    if not ENCODED_CHAR.search(x):
        return None
    title = " ".join(unquote(x).replace("_", " ").split())
    return title if commons_value_ok(title) else None


def commons_title(u):
    """Titolo di Commons ("File:…" o "Category:…", spazi al posto dei trattini bassi) dall'indirizzo di una pagina di
    Commons o di un file su upload.wikimedia.org (anche di una miniatura); None se non lo è o se il titolo non vale."""
    u = unquote(u.strip())
    if m := COMMONS_MEDIA_URL.match(u):
        ns, name = "File", m.group(1)
    elif m := COMMONS_PAGE_URL.match(u):
        ns, name = m.group(1).capitalize(), m.group(2)
    elif m := COMMONS_UPLOAD_URL.match(u):
        ns, name = "File", m.group(1)
    else:
        return None
    title = f"{ns}:" + " ".join(name.replace("_", " ").split())
    return title if commons_value_ok(title) else None


def commons_fix(t):
    """wikimedia_commons=* corretto quando ha l'indirizzo di una pagina o di un file di Commons al posto del titolo, o il
    titolo con i caratteri codificati (correzione di link_format in index.html); None se un valore non si sa correggere
    o se non c'è niente da cambiare."""
    parts = [x.strip() for x in str(t.get("wikimedia_commons", "")).split(";")]
    fixed = [x if commons_value_ok(x) else commons_title(x) or commons_decoded(x) for x in parts]
    if not all(fixed) or fixed == parts:
        return None
    return ";".join(dict.fromkeys(fixed))


# indirizzo di Commons con dei parametri (?uselang=fr…): il link funziona, ma il valore va senza
COMMONS_URL_QUERY = re.compile(r"^https?://(?:commons\.(?:m\.)?|upload\.)wikimedia\.org/[^?#]*\?[^#]*", re.I)


def commons_query_fix(t):
    """image=* con l'indirizzo di Commons senza i parametri (correzione di link_format in index.html); None se image non
    è un solo indirizzo di Commons con dei parametri."""
    v = str(t.get("image", "")).strip()
    if ";" in v or not COMMONS_URL_QUERY.match(v):
        return None
    return re.sub(r"\?[^#]*", "", v, count=1)


def bad_link_tags(t):
    """Tag di collegamento con formato non valido."""
    bad = []
    if "wikidata" in t and not WIKIDATA.match(t["wikidata"]):
        bad.append("wikidata")
    # wikimedia_commons: titoli File:… (con l'estensione del file) o Category:…, non indirizzi né titoli codificati
    if "wikimedia_commons" in t:
        parts = [x.strip() for x in t["wikimedia_commons"].split(";")]
        if not all(commons_value_ok(x) for x in parts):
            bad.append("wikimedia_commons")
    for k in panoramax_keys(t):   # anche le chiavi numerate (panoramax:0)
        if not all(UUID_START.match(x.strip()) for x in t[k].split(";")):
            bad.append(k)
    # image: un solo indirizzo o un solo file di Commons (File:…, che dà il consiglio di spostarlo in wikimedia_commons:
    # index.html); più indirizzi separati da ";" (con o senza spazi) sono segnalati
    if "image" in t and not COMMONS_IMAGE_NAME.match(t["image"]) and (
            not URL.match(t["image"].strip()) or sum(1 for x in t["image"].split(";") if URL.match(x.strip())) > 1
            or commons_query_fix(t)):   # un indirizzo di Commons con dei parametri (?uselang=fr)
        bad.append("image")
    return bad


def is_monumentaltrees(v):
    for part in str(v or "").split(";"):
        part = part.strip()
        if not part:
            continue
        host = urlparse(part if "://" in part else "https://" + part.lstrip("/")).hostname or ""
        if host == "monumentaltrees.com" or host.endswith(".monumentaltrees.com"):
            return True
    return False


# heritage:operator degli enti che tutelano gli alberi monumentali: ICNF (Portogallo, árvores de interesse público)
# e ANF (Lussemburgo, Administration de la nature et des forêts)
HERITAGE_OPERATORS = ("icnf", "anf")
# codici del CRFOP (Centralny Rejestr Form Ochrony Przyrody, registro polacco dei pomniki przyrody, issue #8):
# ref:CRFOP e ref:gid. Su un ceppo sono normali (il monumento naturale di un albero che non c'è più)
CRFOP_KEYS = ("ref:CRFOP", "ref:gid")
# codice ÚSOP (Ústřední seznam ochrany přírody, registro ceco dei památné stromy, database DRUSOP): ref:usop, scritto
# dall'import da RUIAN (https://wiki.openstreetmap.org/wiki/Organised_Editing/Activities/Reperfect.it)
USOP_KEY = "ref:usop"


def is_natural_monument(t):
    """Albero monumentale per i suoi tag: denotation=natural_monument (anche tra più valori) o monument=tree (issue
    #95: circa 4.300 alberi nel mondo a novembre 2026, vale come denotation=natural_monument). Non per i check
    monument_denotation e wikidata_heritage, che chiedono denotation=natural_monument anche con monument=tree."""
    return ("natural_monument" in [x.strip() for x in str(t.get("denotation", "")).split(";")]
            or "tree" in [x.strip() for x in str(t.get("monument", "")).split(";")])

# tag dei registri nazionali degli alberi monumentali: (chiave, valore o None per qualsiasi valore, codice ISO della
# nazione). Check register_country: il tag su un albero di una regione di un'altra nazione
NATIONAL_TAGS = (("ref:masaf", None, "IT"), ("masaf:criteria", None, "IT"), ("ref:rami", None, "IT"),
                 ("ref:icnf", None, "PT"), ("heritage:operator", "icnf", "PT"),
                 ("heritage:operator", "anf", "LU"),
                 ("ref:CRFOP", None, "PL"), ("ref:gid", None, "PL"), (USOP_KEY, None, "CZ"))
COUNTRY = ""   # codice ISO della nazione della regione che si sta aggiornando (update_region); "" = non noto
REGION_ISO = ""   # codice ISO completo della stessa regione (GB-SCT; per una regione-nazione come COUNTRY)


def register_out_of_country(t):
    """[(tag, nazione)] dei tag di NATIONAL_TAGS di un'altra nazione rispetto a COUNTRY: "ref:masaf" o
    "heritage:operator=anf" e il codice ISO della nazione del registro. Vuota se la nazione della regione non è nota."""
    if not COUNTRY:
        return []
    out = []
    for k, v, cc in NATIONAL_TAGS:
        if cc == COUNTRY or not t.get(k):
            continue
        if v is None:
            out.append((k, cc))
        elif v in (x.strip().lower() for x in str(t[k]).split(";")):
            out.append((f"{k}={v}", cc))
    return out


def monument_sources(t):
    """Fonti che indicano un albero monumentale: ref:masaf, ref:rami, ref:monumentaltrees, ref:CRFOP, ref:gid,
    ref:usop, heritage:operator di HERITAGE_OPERATORS, elemento di wikidata=* con P9704 o istanza di Q811534, link a
    monumentaltrees.com."""
    src = [k for k in ("ref:masaf", "ref:rami", "ref:monumentaltrees", *CRFOP_KEYS, USOP_KEY) if t.get(k)]
    if "heritage:operator" in t:
        src += [f"heritage:operator={v}" for v in (x.strip().lower() for x in str(t["heritage:operator"]).split(";"))
                if v in HERITAGE_OPERATORS]
    # elemento Wikidata dell'albero con l'id di monumentaltrees.com (P9704) o istanza di pianta monumentale (Q811534)
    for q in qids(t, "wikidata"):
        item = WD_ITEMS.get(q, {})
        src += [f"wikidata={q} ({p})" for p, ok in (("P9704", item.get("mt")), ("Q811534", item.get("mon"))) if ok]
    if is_monumentaltrees(t.get("website")) or is_monumentaltrees(t.get("url")):
        src.append("monumentaltrees.com")
    return src


# Criteri di monumentalità MASAF (https://wiki.openstreetmap.org/wiki/IT:Key:ref:masaf): codici separati da virgole, senza spazi
MASAF_CRITERIA = {"a", "a1", "a2", "a2.1", "a2.2", "a2.3", "b", "c", "d", "e", "f", "g"}


def masaf_criteria_bad(t):
    """Parti di masaf:criteria che non sono codici validi (anche vuote, con spazi, maiuscole o separate da ';')."""
    if "masaf:criteria" not in t:
        return []
    return [x for x in t["masaf:criteria"].split(",") if x not in MASAF_CRITERIA]


# Elenco MASAF (scripts/masaf_list.json, da update_masaf.py): codice -> null se iscritto, [motivo, decreto] se rimosso
from update_masaf import masaf_code   # noqa: E402 (stessa normalizzazione dei codici della lista)
MASAF_LIST = load_json(HERE / "masaf_list.json", "codes")
# criteri degli alberi iscritti (scripts/masaf_trees.json, campo "cr"), per il consiglio hint_mc
MASAF_CRITERIA_OF = {x["c"]: x["cr"] for x in load_json(HERE / "masaf_trees.json", "trees") or [] if x.get("cr")}
# tipo degli alberi iscritti (campo "t": albero singolo, gruppo, filare singolo…), per i check masaf_shared e
# masaf_group_single (masaf_code_checks); codici normalizzati con masaf_code
MASAF_TYPE_OF = {masaf_code(x["c"]): x["t"] for x in load_json(HERE / "masaf_trees.json", "trees") or [] if x.get("t")}
# posizione e comune degli alberi iscritti: codice normalizzato -> (lon, lat, comune), per il consiglio hint_mf
MASAF_POS_OF = {masaf_code(x["c"]): (x["lon"], x["lat"], x.get("co") or "")
                for x in load_json(HERE / "masaf_trees.json", "trees") or [] if x.get("lat") is not None and x.get("lon") is not None}
MASAF_FAR_KM = 5   # hint_mf: distanza oltre la quale le coordinate dell'elenco MASAF si dicono lontane dall'albero
MASAF_ORDER = ["a1", "a2.1", "a2.2", "a2.3", "b", "c", "d", "e", "f", "g"]
# circonferenze minime MASAF per specie (scripts/masaf_thresholds.json, in cm), per il consiglio hint_ms; solo in Italia
MASAF_MIN_CIRC = {binomial(k): v for k, v in load_json(HERE / "masaf_thresholds.json", "species").items()}
IN_ITALY = False   # lo imposta update_region per la regione che si sta aggiornando


# Import di alberi riconosciuti da source=* (scripts/imports.json, issue #2), per i consigli hint_imp_u e hint_imp_d
def source_key(v):
    """Valore di source normalizzato per il confronto: minuscolo, senza spazi ai lati e senza la barra finale."""
    return v.strip().casefold().rstrip("/")


_IMPORTS = load_json(HERE / "imports.json")
IMPORTS_UNDOC = {source_key(v): v for v in _IMPORTS.get("undocumented", [])}
IMPORTS_DOC = {source_key(v): (v, url) for v, url in _IMPORTS.get("documented", {}).items()}
# import documentati che non scrivono source=* sugli alberi, riconosciuti dalla chiave di riferimento (ref:bukea…)
IMPORTS_REF = _IMPORTS.get("documented_ref", {})


def import_source(t):
    """("d", valore, pagina della wiki, chiave) per un import documentato, ("u", valore, None, "source") per uno non
    documentato, None se l'albero non viene da un import noto. Prima source=*, poi le chiavi di documented_ref."""
    for raw in str(t.get("source", "")).split(";"):
        k = source_key(raw)
        if k in IMPORTS_DOC:
            return ("d", raw.strip(), IMPORTS_DOC[k][1], "source")
        if k in IMPORTS_UNDOC:
            return ("u", raw.strip(), None, "source")
    for key, url in IMPORTS_REF.items():
        if str(t.get(key, "")).strip():
            return ("d", str(t[key]).strip(), url, key)
    return None


def masaf_removed(t):
    """[(ref:masaf, motivo, decreto)] dei codici di un albero (non di un ceppo) che l'elenco MASAF dà come rimossi
    (morte naturale, abbattimento, perdita di requisiti, declassamento). Per un ceppo il codice di un albero rimosso
    è normale."""
    if "ref:masaf" not in t or t.get("natural") == "tree_stump":
        return []
    out = []
    for raw in (x.strip() for x in str(t["ref:masaf"]).split(";")):
        if raw and (rm := MASAF_LIST.get(masaf_code(raw))):
            out.append((raw, rm[0], rm[1]))
    return out


def wikidata_masaf(t):
    """[(ref:masaf, [QID])] dei codici di ref:masaf che su Wikidata hanno un elemento (WD_MASAF: P528 con il catalogo
    dell'elenco MASAF) quando nessuno di quegli elementi è in wikidata=* (che manca o ha un altro valore). Il
    collegamento è per codice, quindi certo; niente correzione con JOSM (i dati di Wikidata non si copiano su OSM)."""
    if "ref:masaf" not in t or not WD_MASAF:
        return []
    mine, out = set(qids(t, "wikidata")), []
    for raw in (x.strip() for x in str(t["ref:masaf"]).split(";")):
        if raw and (qs := WD_MASAF.get(masaf_code(raw))) and not mine & set(qs):
            out.append((raw, qs))
    return out


def masaf_unknown(t):
    """Codici di ref:masaf che non sono nell'elenco MASAF, né tra gli iscritti né tra i rimossi. Il primo numero può
    avere due o tre cifre (02/G114/CN/01 vale come 002/G114/CN/01, masaf_code), non una sola (2/G114/CN/01 si
    segnala). Niente se l'elenco non è caricato o se la regione è di un'altra nazione (lo segnala già register_country)."""
    if "ref:masaf" not in t or not MASAF_LIST or (COUNTRY and COUNTRY != "IT"):
        return []
    return [raw for raw in (x.strip() for x in str(t["ref:masaf"]).split(";"))
            if raw and (masaf_code(raw) not in MASAF_LIST or len(re.sub(r"\s+", "", raw).split("/")[0]) < 2)]


# --- Insiemi omogenei MASAF (issue #9) ---
# L'elenco MASAF a volte censisce un gruppo di alberi con un solo codice. La wiki (IT:Key:ref:masaf, «Gli "insiemi
# omogenei"») lo mappa con una relazione type=site + ref:masaf + natural=tree_group + denotation=natural_monument che ha
# per membri gli alberi; i singoli alberi hanno specie e misure e una denotation diversa (park, urban…). Nelle regioni
# italiane un nodo natural=tree membro di almeno una relazione con ref:masaf (basta quel tag sulla relazione) vale
# come un albero con denotation=natural_monument: disegno, chioma di ripiego, file ridotto, mappa dei monumentali
# (fetch_world.py) e check small_monument; niente consiglio hint_ms. Non è una fonte di monument_denotation (l'albero è
# mappato come dice la wiki) e sulla relazione non ci sono check. I ceppi e gli altri membri (vie, relazioni, nodi non
# natural=tree) non cambiano.
# Proprietà "mg" della feature: una riga per relazione, separate da "\n", "id|rimosso|ref:masaf|masaf:criteria|name"
# (rimosso = 1 se l'elenco MASAF dà come rimosso almeno un codice della relazione, come masaf_removed per gli alberi;
# name per ultimo, perché può contenere "|"). Il sito ne ricava la riga del gruppo nella scheda.
MASAF_GROUPS = {}   # id del nodo -> [righe di "mg"], per la regione che si sta aggiornando (update_region)


def masaf_groups_query(region):
    """Relazioni con ref:masaf che hanno almeno un membro nell'area della regione, con tag e membri."""
    return f"""[out:json][timeout:180];
{area_of(region)}
rel["ref:masaf"](area.a);
out body;"""


def masaf_groups(elements):
    """{id del nodo: [righe di "mg"]} dalle relazioni con ref:masaf di una risposta di Overpass. Solo i membri nodo:
    quali sono alberi lo decide to_feature (natural=tree). Una relazione senza nodi membri non dà niente."""
    out = collections.defaultdict(set)
    for el in elements:
        t = el.get("tags", {})
        ref = " ".join(str(t.get("ref:masaf", "")).split())
        if el.get("type") != "relation" or not ref:
            continue
        rm = any(MASAF_LIST.get(masaf_code(c)) for c in (x.strip() for x in ref.split(";")) if c)
        row = "|".join([str(el["id"]), "1" if rm else "0", ref, str(t.get("masaf:criteria", "")).strip(),
                        " ".join(str(t.get("name", "")).split())])
        for m in el.get("members", []):
            if m.get("type") == "node":
                out[m["ref"]].add(row)
    return {k: sorted(v, key=lambda r: int(r.split("|")[0])) for k, v in out.items()}


def previous_groups(path):
    """Righe "mg" dell'ultimo aggiornamento della regione (file path), per quando le relazioni non si leggono."""
    if not path.exists():
        return {}
    return {f["properties"]["id"]: f["properties"]["mg"].split("\n")
            for f in json.loads(gzip.decompress(path.read_bytes()))["features"] if f["properties"].get("mg")}


def load_masaf_groups(region, path):
    """MASAF_GROUPS della regione (solo in Italia). Se Overpass non risponde l'aggiornamento continua con un avviso e
    con i gruppi dell'ultimo aggiornamento (dal file della regione), per gli alberi che ci sono ancora."""
    data = run_overpass(masaf_groups_query(region), f"{region['slug']} relazioni con ref:masaf", False, http_timeout=240)
    if data is not None:
        groups = masaf_groups(data["elements"])
        rels = sum(1 for el in data["elements"] if el.get("type") == "relation")
        print(f"{region['slug']}: {rels} relazioni con ref:masaf, {len(groups)} nodi membri")
        return groups
    groups = previous_groups(path)
    warn(f"{region['slug']}: relazioni con ref:masaf non lette (Overpass non risponde), uso i gruppi dell'ultimo "
         f"aggiornamento ({len(groups)} alberi membri)")
    return groups


def masaf_member(osm_id):
    """Vero se il nodo è membro di una relazione con ref:masaf (MASAF_GROUPS)."""
    return osm_id is not None and bool(MASAF_GROUPS.get(osm_id))


# --- Forma di species: specie non identificata (sp., spp.) e autore del nome (L., (L.) Kuntze, Merr.…) ---
UNIDENTIFIED = re.compile(r"^\s*(×\s*)?(\S+)\s+(sp|spp)\.?\s*$", re.I)
# altre forme della specie non identificata (voce 3.15), solo dopo un genere noto: «spec.» (abbreviazione di species,
# Ficus spec.), «species» (Prunus species), «unidentified» o «unknown» seguiti al massimo da una parola (Crataegus
# unidentified species, Chamaecyparis unidentified spe, Prunus unidentified hybrid), «Species Unidentified», «n. sp.»
# (in botanica nova species, ma nei dati di Île-de-France è usato al posto di sp.: Tilia n. sp.)
UNIDENTIFIED_WORDS = re.compile(r"^\s*(×\s*)?(\S+)\s+(?:spec\.?|n\.\s*sp\.?|species(?:\s+unidentified)?|(?:unidentified|unknown)"
                                r"(?:\s+\S+)?)\s*$", re.I)
INFRA = {"subsp.", "ssp.", "var.", "subvar.", "f.", "forma", "cv.", "nothosubsp.", "nothovar."}
# autore: iniziale maiuscola e punto (L., Mill., J.), oppure tra parentesi ((L.), (Lindl.))
AUTHOR = re.compile(r"^\(?[A-ZÀ-Ý][\w'’.-]*\.\)?$|^\([^)]*[A-ZÀ-Ý][^)]*\)$|^\([A-ZÀ-Ý]")
AUTHOR_LINK = {"ex", "&", "et", "in"}   # parole che uniscono due autori: "Kuntze ex Bureau"


@functools.lru_cache(maxsize=None)
def species_unidentified(sp):
    """Il genere, se species è "Genere sp." o "Genere spp." (specie non identificata), o una delle forme di
    UNIDENTIFIED_WORDS con un genere noto; altrimenti None."""
    if m := UNIDENTIFIED.match(sp or ""):
        return m.group(2)
    m = UNIDENTIFIED_WORDS.match(sp or "")
    return m.group(2) if m and m.group(2).casefold() in KNOWN_GENERA else None


EQ_KEYS = ("species", "genus", "taxon", "name", "start_date", "planted_date", "ref:masaf", "ref:rami")   # check tag_in_value


def not_latin(v):
    """True se il valore contiene lettere di un alfabeto non latino (cirillico, greco…); le lettere accentate latine vanno bene."""
    s = str(v or "")
    if s.isascii():   # il caso normale: nessuna lettera da controllare una per una
        return False
    return any(c.isalpha() and not unicodedata.name(c, "").startswith("LATIN") for c in s)
SCI_NAME = re.compile(r"^(×\s*)?[A-Z][a-zë-]+\s+(×\s*)?[a-zë-]+$")   # forma di un nome scientifico: Genere epiteto


@functools.lru_cache(maxsize=None)
def species_common_name(sp):
    """Se species non ha la forma di un nome scientifico perché la seconda parola è maiuscola (nomi comuni come
    "Black Matipo", "Pino Marittimo", cultivar senza virgolette come "Malus Golden Hornet"):
    il nome scientifico se è scritto tra parentesi ("Black Matipo (Pittosporum tenuifolium)"), altrimenti "".
    None se species ha la forma di un nome scientifico. Le cultivar tra virgolette e gli autori non contano."""
    if not sp or ";" in sp:
        return None
    words = name_words(sp)                       # senza "x" iniziale: x Chitalpa tashkentensis
    if len(words) < 2:
        return None                              # una parola sola: c'è già il check apposito
    second = words[1]
    if not second[:1].isupper() or second[:1] in "'‘`\"“(" or AUTHOR.match(second):
        return None
    if second == "X" and (len(words) == 2 or words[2][:1].islower()):
        return None                              # segno di ibrido scritto maiuscolo ("Crataegus X prunifolia", "Tilia X")
    if ABBR_GENUS.match(words[0]) and abbr_epithet(second):
        return None                              # genere abbreviato ed epiteto maiuscolo ("C. Siliqua"): species_genus_abbr
    m = re.search(r"\(([^)]*)\)", sp)
    return m.group(1).strip() if m and SCI_NAME.match(m.group(1).strip()) else ""


@functools.lru_cache(maxsize=None)
def species_epithet_case(sp):
    """Se species è un nome scientifico scritto con l'epiteto maiuscolo: il nome corretto. Vale per i nomi della
    lista ("Catalpa Bignonioides" -> "Catalpa bignonioides"; quello che segue l'epiteto resta com'è) e per i nomi di
    due parole con un genere noto e un epiteto della lista ("Prunus Chinensis" -> "Prunus chinensis"; non "Malus
    Zierform"); altrimenti None. Anche l'epiteto con l'iniziale minuscola ma una
    maiuscola dentro ("Ginkgo biloBa") e il genere con maiuscole dopo l'iniziale ("GINKGO biloba"), vedi
    species_inner_case."""
    if species_common_name(sp) is None:
        return species_inner_case(sp)
    if binomial(sp) in SPECIES_BIN:
        listed = SPECIES_BIN[binomial(sp)]
        if norm_species(sp) == norm_species(listed):
            return listed                        # lo stesso nome, a parte maiuscole e virgolette
        # quello che in species segue l'epiteto (cultivar, rango, altro) resta com'è: "Pyrus Communis 'Beech Hill'"
        # -> "Pyrus communis 'Beech Hill'". Della lista si prendono genere ed epiteto, con il segno di ibrido
        sw, lw = sp.split(), listed.split()
        sp_pos = [i for i, w in enumerate(sw) if w not in HYBRID_SIGNS]
        l_pos = [i for i, w in enumerate(lw) if w != "×"]
        if len(l_pos) < 2 or lw[l_pos[1]][:1] in "'‘’`´\"“”":
            return None                          # in lista c'è genere e cultivar: il resto non si può attaccare
        tail = sw[sp_pos[1] + 1:]
        # il segno di ibrido in fondo ("Platanus Acerifolia x", species_hybrid_end) è già nel nome della lista
        if len(tail) == 1 and tail[0] in HYBRID_SIGNS and "×" in lw[:l_pos[1]]:
            tail = []
        return " ".join(lw[:l_pos[1] + 1] + tail)
    words = [w for w in sp.split() if w != "×"]
    # due parole con un genere noto: la proposta c'è solo se la seconda è un epiteto, cioè l'epiteto di una specie
    # della lista (di qualunque genere: "Prunus Chinensis") o a poche lettere da una specie della lista ("Quercus
    # Rubur"). "Malus Zierform", "Tilia Greenspire" restano a species_common_name, senza proposta. Con il nome tutto
    # maiuscolo ("PINUS JEFFREYI") o con "SP" ("Cedrus SPP") la maiuscola della seconda parola non distingue niente
    if (len(words) == 2 and words[0].casefold() in KNOWN_GENERA
            and (words[1].casefold() in LIST_EPITHETS or sp.isupper() or species_unidentified(sp) or species_typo(sp))):
        # il genere con la sola iniziale maiuscola ("PRUNUS Communis" -> "Prunus communis", non "PRUNUS communis")
        return f"{words[0][:1].upper()}{words[0][1:].lower()} {words[1].lower()}"
    return None


def species_inner_case(sp):
    """Se l'epiteto ha l'iniziale minuscola e c'è una maiuscola fuori posto, nell'epiteto ("Ginkgo biloBa",
    "Platanus ×hispaNica") o nel genere dopo l'iniziale ("GINKGO biloba", "GinKgo biloba"): species con genere ed
    epiteto scritti bene ("Ginkgo biloba"), il resto (autore, cultivar) com'è. Il genere con la sola iniziale
    minuscola ("ginkgo biloba") non conta: c'è species_lowercase. Vale anche il segno di ibrido scritto "X" tra
    genere ed epiteto ("Crataegus X prunifolia" -> "Crataegus × prunifolia"); "x" minuscolo e "X" all'inizio non
    contano. Solo per i nomi della lista e per i nomi di due parole con un genere noto, come species_epithet_case;
    altrimenti None."""
    if not sp or ";" in sp:
        return None
    words = sp.split()
    pos = [i for i, w in enumerate(words) if w not in ("×", "x", "X")]
    if len(pos) < 2:
        return None
    g, e = words[pos[0]], words[pos[1]]
    gp = g[:len(g) - len(g.lstrip("×"))]                    # "×" attaccato al genere (×Chitalpa)
    gn, ep = g[len(gp):], e.lstrip("×")
    if not ep[:1].islower() or any(q in g + e for q in "'‘’`´\"“”"):
        return None
    hx = [i for i in range(pos[0] + 1, pos[1]) if words[i] == "X"]   # segno di ibrido maiuscolo
    if ep == ep.lower() and gn[1:] == gn[1:].lower() and not hx:
        return None                                         # nessuna maiuscola fuori posto
    if binomial(sp) not in SPECIES_BIN and not (len(pos) == 2 and gn.casefold() in KNOWN_GENERA):
        return None
    words[pos[0]] = gp + gn[:1].upper() + gn[1:].lower()
    words[pos[1]] = e.lower()
    for i in hx:
        words[i] = "×"
    return " ".join(words)


@functools.lru_cache(maxsize=None)
def species_hybrid_end(sp):
    """Se species è genere ed epiteto con il segno di ibrido (×, x o X) scritto in fondo come parola a sé ("Platanus
    acerifolia x", "Tilia euchlora x": issue #100): il nome della lista con quel genere ed epiteto, se nella lista ha
    il segno di ibrido ("Platanus × acerifolia"); altrimenti "" (nessuna proposta: "Salix alba x"). None negli altri
    casi: il segno in mezzo al nome (Platanus × acerifolia, Salix alba × fragilis), altro dopo il segno (cultivar,
    autore), epiteto maiuscolo, più valori."""
    if not sp or ";" in sp:
        return None
    words = sp.split()
    if len(words) < 3 or words[-1] not in HYBRID_SIGNS:
        return None
    rest = [w for w in words[:-1] if w not in HYBRID_SIGNS]   # anche con il segno già in mezzo: "Tilia × euchlora x"
    if len(rest) != 2 or not rest[1].lstrip("×")[:1].islower():
        return None
    # la proposta: un nome della lista di sole due parole più il segno (non una cultivar della lista)
    lw = norm_species(listed).split() if (listed := SPECIES_BIN.get(binomial(sp))) else []
    return listed if "×" in lw and len([w for w in lw if w != "×"]) == 2 else ""


AUTHOR_PARTICLE = {"de", "van", "von", "der", "den", "du", "da", "di", "d'", "le", "la", "ter"}   # "Siebold ex de Vriese"


def author_group(words):
    """Vero se le parole di un gruppo tra parentesi ("(Siebold", "&", "Zucc.)") sono un autore: tutte con la maiuscola,
    o parole che uniscono due autori, o particelle, o "f." (filius: "(Thunb. ex L. f.)"). "(Ulmus pedenculata, Ulmus
    effusa)" non lo è (epiteti minuscoli)."""
    parts = [w.strip("(),") for w in words]
    return all(not w or w[:1].isupper() or w in AUTHOR_LINK or w in AUTHOR_PARTICLE or w == "f." for w in parts)


def paren_author(words, i, j):
    """Vero se il gruppo tra parentesi words[i..j], fatto di parole maiuscole (author_group), è scritto come un
    autore: ha un'abbreviazione con il punto ("(L.)", "(Siebold & Zucc.)"), o una parola che unisce due autori, o è
    seguito dall'autore della combinazione ("(Siebold) Siebold ex de Vriese": dopo un autore tra parentesi c'è sempre).
    Parole maiuscole e basta in fondo al nome ("Quercus robur (Farnia)", "Hechtia sp. 10429 (Lunel)") non lo sono:
    restano a species_parentheses."""
    group = [w.strip("(),") for w in words[i:j + 1]]
    if any("." in w or w in AUTHOR_LINK for w in group):
        return True
    return j + 1 < len(words) and words[j + 1][:1].isupper()


@functools.lru_cache(maxsize=None)
def split_author(sp):
    """(species senza autore, autore trovato, resto incerto) per species_without_author e species_author_uncertain.
    Resto incerto: parole tenute che non sono genere, epiteto, ranghi infraspecifici né cultivar tra virgolette
    ("Insieme omogeneo di Fagus sylvatica L."): senza l'autore non resta un nome scientifico sicuro."""
    if not sp or ";" in sp or species_unidentified(sp):
        return None, False, False
    words = sp.split()
    base = 3 if {"×", "x", "X"} & set(words[:2]) else 2   # genere ed epiteto (con il segno di ibrido)
    # il segno di ibrido può essere attaccato all'epiteto: "Malus ×purpurea (E.Barbier) Rehder"
    if len(words) <= base or not words[base - 1].lstrip("×")[:1].islower():
        return None, False, False                # epiteto maiuscolo: non è un nome scientifico (es. "Black Matipo (…)")
    kept, found, in_author, quoted, extra, i = words[:base], False, False, False, False, base
    # pending: parole maiuscole senza punto dopo l'epiteto ("Siebold", "Sukaczev"): sono l'autore se dopo vengono un
    # autore, una parola che unisce due autori o un rango (una cultivar non sta prima di un rango); altrimenti restano
    pending = []
    while i < len(words):
        w = words[i]
        if quoted or w[:1] in "'‘`\"“":             # cultivar tra virgolette: si tiene tutta
            kept += pending + [w]
            pending, in_author = [], False
            quoted = not (w[-1:] in "'’`\"”" and (len(w) > 1 or quoted))
        elif w[:1] == "(":                           # parentesi: "(L.)", "(Siebold & Zucc.)", "(Ulmus …, …)"
            j = next((k for k in range(i, len(words)) if ")" in words[k]), len(words) - 1)
            if author_group(words[i:j + 1]) and paren_author(words, i, j):
                found, in_author, pending = True, True, []
            else:
                kept += pending + words[i:j + 1]
                pending, in_author, extra = [], False, True
            i = j
        elif w.lower() in INFRA and i + 1 < len(words):
            found = found or bool(pending)
            kept += [w, words[i + 1]]
            pending, in_author = [], False
            i += 1
        elif (AUTHOR.match(w) or (in_author and (w[:1].isupper() or w in AUTHOR_LINK))
              or (w in AUTHOR_LINK and pending)
              or (in_author and w in AUTHOR_PARTICLE and i + 1 < len(words) and words[i + 1][:1].isupper())):
            found, in_author, pending = True, True, []
        elif w[:1].isupper():
            pending.append(w)
        else:
            kept += pending + [w]
            pending, in_author, extra = [], False, True
        i += 1
    # dopo un rango con il suo epiteto, in un nome che ha già un autore: "… var. angustifolia Kimura"
    if not (pending and found and len(kept) > base and kept[-2].lower() in INFRA):
        kept += pending
    return (" ".join(kept) if found else None), found, extra


def species_without_author(sp):
    """species senza l'autore del nome, se c'è (es. "Camellia sinensis (L.) Kuntze" -> "Camellia sinensis",
    "Taxus cuspidata Siebold et Zucc." -> "Taxus cuspidata"); restano genere, epiteto, i ranghi infraspecifici
    (var., subsp. …) e le cultivar tra virgolette. None se non c'è autore."""
    return split_author(sp)[0]


def species_author_uncertain(sp):
    """Vero se species ha l'autore ma, tolto l'autore, resta altro oltre al nome scientifico (vedi split_author)."""
    return split_author(sp)[2]


# Varietà e cultivar scritte in species (issue #68): "var. epiteto" (epiteto minuscolo) e la cultivar tra virgolette,
# anche dopo "cv."; le virgolette sono quelle di QUOTES
VAR_EPITHET = re.compile(r"(?<!\S)var\.?\s+([a-zë-]+)(?!\S)")   # anche "var" senza punto
# sottospecie: "subsp. epiteto" o "ssp. epiteto" (anche senza punto), epiteto minuscolo
SSP_EPITHET = re.compile(r"(?<!\S)(?:subsp|ssp)\.?\s+([a-zë-]+)(?!\S)")
CV_QUOTED = re.compile(r"(?<!\S)(?:cv\.\s+)?['‘`´\"“](.+?)['’`´\"”](?!\S)")
ABBR_GENUS = re.compile(r"^[A-Z]\.$")                            # genere abbreviato: "T. baccata"
# Autori scritti senza punto dopo genere ed epiteto ("Betula pendula Roth", "Olea europaea L"): non sono cultivar
# senza virgolette. Lista scritta a mano, da quelli che si trovano nei dati e dai più comuni tra i nomi degli alberi
AUTHOR_NAMES = {"Linnaeus", "Linn", "Miller", "Mill", "Roth", "Vahl", "Marshall", "Marsh", "Carriere", "Carrière",
                "Labill", "Chabaud", "Zeyh", "Moench", "Moensch", "Borkh", "Donn", "Pall", "Lam", "Thunb", "Ehrh",
                "Willd", "Scop", "Münchh", "Desf", "Franco", "Mirb", "Karst", "Ten", "Sarg", "Koch", "Medik", "Aiton",
                "Jacq", "Michx", "Lindl", "Maxim", "Kuntze", "Bunge", "Batsch", "Gaertn", "Huds", "Poir", "Wangenh",
                "Siebold", "Zucc", "Hook", "Benth", "Roxb", "Blume", "Lour", "Burm", "Osbeck", "Swingle", "Cav",
                "Engelm", "Parl", "Rehder", "Schneid", "Hayata", "Mast", "Spach", "Gouan", "Planch", "Endl", "Manetti"}
ABBR_INDEX = {}   # (iniziale, epiteto) -> generi delle specie della lista; riempito alla prima chiamata


def expand_genus(initial, epithet, genus):
    """Genere per un genere abbreviato in species ("T. baccata"): quello di genus=*, se comincia con quella lettera
    ed è un genere noto (o con l'epiteto dà una specie della lista); senza genus, l'unico genere della lista wiki con
    quell'iniziale e una specie con quell'epiteto ("Z. serrata" -> Zelkova; "C. japonica" ne ha più d'uno). None se
    non si può dire."""
    if not ABBR_INDEX:
        for b, name in SPECIES_BIN.items():
            w = name_words(name)
            if len(b.split()) == 2 and w[1][:1].islower():
                ABBR_INDEX.setdefault((b[0], b.split()[1]), set()).add(w[0].lstrip("×"))
    g = genus.strip()
    if g:
        ok = (len(g.split()) == 1 and g[0] == initial and g[1:].isalpha() and g[1:].islower()
              and (g.casefold() in KNOWN_GENERA or binomial(f"{g} {epithet}") in SPECIES_BIN))
        return g if ok else None
    found = ABBR_INDEX.get((initial.lower(), epithet.casefold()), set())
    return next(iter(found)) if len(found) == 1 else None


def abbr_epithet(w):
    """Epiteto dopo un genere abbreviato: la parola com'è se è minuscola ("baccata"), minuscola se ha le maiuscole ma
    in minuscolo è l'epiteto di una specie della lista ("C. Siliqua" -> "siliqua"; non "Q. Grande"); None altrimenti."""
    if re.fullmatch(r"[a-zë-]+", w):
        return w
    low = w.lower()
    return low if w[:1].isupper() and re.fullmatch(r"[a-zë-]+", low) and low in LIST_EPITHETS else None


def genus_abbreviated(sp, genus=""):
    """(iniziale, species con il genere per esteso) se species comincia con il genere abbreviato all'iniziale e
    seguito da un epiteto (abbr_epithet: "P. avium" -> ("P", "Prunus avium"); "C. Siliqua" -> ("C", "Ceratonia
    siliqua"); "T. baccata 'Fastigiata'" con genus=Taxus -> ("T", "Taxus baccata 'Fastigiata'")); il secondo è "" se
    il genere non si può dire (expand_genus). None altrimenti."""
    w = sp.split()
    if len(w) < 2 or not ABBR_GENUS.match(w[0]) or w[1] in HYBRID_SIGNS or not (ep := abbr_epithet(w[1])):
        return None
    g = expand_genus(w[0][0], ep, genus)
    return w[0][0], " ".join([g, ep] + w[2:]) if g else ""


_VARIETY_NAMES = {}   # WD_TAXA (l'oggetto) -> nomi normalizzati dei taxon di rango varietà; riempito alla prima chiamata


def known_variety(base, variety):
    """Vero se "base var. variety" è il nome di un taxon di rango varietà (Q767728) tra quelli di
    data/wikidata_taxa.json ("Populus alba var. pyramidalis"): solo per questi la correzione scrive taxon:variety,
    perché con "var." si trovano scritte anche le cultivar ("Pyrus calleryana var. chanticleer")."""
    if id(WD_TAXA) not in _VARIETY_NAMES:
        _VARIETY_NAMES.clear()
        _VARIETY_NAMES[id(WD_TAXA)] = {norm_species(n) for e in WD_TAXA.values() if "Q767728" in e.get("ranks", [])
                                       for n in e.get("names", [])}
    return norm_species(f"{base} var. {variety}") in _VARIETY_NAMES[id(WD_TAXA)]


def unquoted_cultivar(base):
    """(genere ed epiteto, cultivar) se base è una specie della lista wiki seguita da una cultivar senza virgolette
    ("Pyrus calleryana Chanticleer", "Tilia cordata Green Spire", punto 3.3 del report): dopo l'epiteto solo parole,
    la prima con la maiuscola e almeno tre lettere, nessuna un autore (con il punto, AUTHOR; senza, AUTHOR_NAMES), un
    rango o un segno di ibrido. Con l'epiteto seguito da una parola minuscola ("Quercus robur fastigiata") non si può
    dire se è una cultivar o una varietà: None."""
    w = base.split()
    n = 3 if len(w) > 2 and w[1] in HYBRID_SIGNS else 2
    rest = w[n:]
    if (not rest or binomial(base) not in SPECIES_BIN or not w[n - 1].lstrip("×")[:1].islower()
            or not rest[0][:1].isupper() or len(rest[0]) < 3 or split_author(base)[1]):
        return None
    if any(x in AUTHOR_NAMES or x in HYBRID_SIGNS or x.lower() in INFRA or not x[:1].isalpha()
           or any(c in x for c in ".()=+,/") for x in rest):
        return None
    return " ".join(w[:n]), " ".join(rest)


@functools.lru_cache(maxsize=None)
def species_infra(sp, genus=""):
    """(species senza sottospecie, varietà e cultivar, varietà, cultivar, genere abbreviato: bool, sottospecie) se
    species ha una varietà ("Quercus robur var. fastigiata" -> ("Quercus robur", "fastigiata", "", False, ""); anche
    "var" senza punto), una cultivar tra virgolette ("Acer palmatum 'Atropurpureum'" -> ("Acer palmatum", "",
    "Atropurpureum", False, "")) o senza, dopo una specie della lista (unquoted_cultivar), una sottospecie ("Pinus
    nigra ssp laricio" -> ("Pinus nigra", "", "", False, "Pinus nigra subsp. laricio"): il nome intero, con "subsp.",
    come le sottospecie di species_names in whitelist.json) o il genere abbreviato ("T. baccata 'Fastigiata'" con
    genus=Taxus -> ("Taxus baccata", "", "Fastigiata", True, ""): expand_genus), anche insieme; la cultivar è senza
    virgolette, come in taxon:cultivar. Con l'autore None. Con un genere della lista e la
    sola cultivar ("Magnolia 'Susan'") il primo elemento è il genere ("Magnolia"). None se non c'è niente di questo,
    con più di una sottospecie, varietà o cultivar, con più valori (";"), se il valore intero è un nome della lista ("Ulmus 'New
    Horizon'"), se il genere abbreviato non si può sciogliere, o se quello che resta ha ancora virgolette, finisce con
    un rango ("Quercus robur f. 'Fastigiata'") o con il segno di ibrido."""
    # con l'autore c'è già species_author, che propone la sua species: prima quella correzione
    if not sp or ";" in sp or norm_species(sp) in SPECIES_REF or split_author(sp)[1]:
        return None
    words, abbr = sp.split(), False
    if ABBR_GENUS.match(words[0]):
        if (len(words) < 2 or not (ep := abbr_epithet(words[1]))
                or not (g := expand_genus(words[0][0], ep, genus))):
            return None
        sp, abbr = " ".join([g, ep] + words[2:]), True
    vr, cv, ss = VAR_EPITHET.findall(sp), CV_QUOTED.findall(sp), SSP_EPITHET.findall(sp)
    if len(vr) > 1 or len(cv) > 1 or len(ss) > 1:
        return None
    cultivar = cv[0].strip() if cv else ""
    base = " ".join(SSP_EPITHET.sub(" ", CV_QUOTED.sub(" ", VAR_EPITHET.sub(" ", sp))).split())
    if not cv and (uq := unquoted_cultivar(base)):
        base, cultivar = uq
    if not (vr or cultivar or abbr or ss):
        return None
    words = name_words(base)
    if (not words or base != base.translate(QUOTES) or words[-1].lower() in INFRA or words[-1] in HYBRID_SIGNS
            or (cv and (not cultivar or cultivar[0] in "'‘’`´\"“”" or cultivar[-1] in "'‘’`´\"“”"))):
        return None
    if len(words) == 1:   # genere e cultivar: solo con un genere della lista, senza varietà né sottospecie
        ref = GENUS_REF.get(words[0].lstrip("×").casefold())
        return (ref[0], "", cultivar, False, "") if ref and cultivar and not vr and not ss and not abbr and base == words[0] else None
    if not words[1].lstrip("×")[:1].islower():
        return None
    return base, (vr[0] if vr else ""), cultivar, abbr, (f"{base} subsp. {ss[0]}" if ss else "")


def genus_of_species(sp):
    """Prima parola di species, saltando il segno di ibrido (× o x iniziale)."""
    words = sp.split(";")[0].split()
    while words and words[0] in ("×", "x", "X"):
        words = words[1:]
    return words[0] if words else ""


def genus_words(g):
    """Parole di genus senza il segno di ibrido iniziale: "× Sycoparrotia" e "x Sycoparrotia" sono una parola sola
    (generi ibridi intergenerici); anche "×Sycoparrotia" attaccato perde il segno."""
    words = g.split()
    while words and words[0] in ("×", "x", "X"):
        words = words[1:]
    if words and words[0].startswith("×"):
        words[0] = words[0][1:]
    return words


def list_species_name(name):
    """Nome della lista wiki di un sinonimo di whitelist.json (Sorbus intermedia -> Hedlundia intermedia); il nome
    stesso se non è un sinonimo o se è il sinonimo di una sottospecie (Betula platyphylla: species e taxon:subspecies
    li propone hint_sy)."""
    n = norm_species(name)
    if n in SYNONYMS and n not in SYNONYM_SSP:
        return SPECIES_BIN.get(binomial(SYNONYMS[n]), name)
    return name


def genus_species(g):
    """Specie della lista wiki (con il nome scritto come nella lista) che un genus di più parole nomina: genere ed
    epiteto, con l'epiteto anche maiuscolo, seguiti da niente o dal solo autore del nome (genus=Cedrus Libani A. Rich.
    -> Cedrus libani, genus=Quercus robur -> Quercus robur). Per i sinonimi il nome della lista (genus=Sorbus
    intermedia -> Hedlundia intermedia). None con più valori, con altro dopo l'epiteto (cultivar, varietà) o se genere
    ed epiteto non sono una specie della lista."""
    if not g or ";" in g:
        return None
    w = name_words(g)   # senza il segno di ibrido (Platanus × hispanica)
    if len(w) < 2 or w[1].casefold() in NOT_EPITHETS or not (name := SPECIES_BIN.get(binomial(" ".join(w[:2])))):
        return None
    if len(w) > 2:
        # il resto deve essere solo l'autore: si guarda con l'epiteto minuscolo, come lo vuole split_author
        full = f"{w[0]} {w[1].casefold()} {' '.join(w[2:])}"
        if (species_without_author(full) or "").split() != [w[0], w[1].casefold()] or species_author_uncertain(full):
            return None
    return list_species_name(name)


# genus scritto male (genus_typo, voce 3.14): una lettera di differenza da un genere noto, due per i nomi di almeno 9
# lettere (Styphlonobium -> Styphnolobium); mai per i nomi sotto 4 lettere (Acca, a due lettere da Acer e Acacia, è un
# genere vero)
GENUS_TYPO_MIN = 4
GENUS_TYPO_LONG = 9


@functools.lru_cache(maxsize=None)
def genus_typo(word):
    """Genere noto (KNOWN_GENERA) che word, un genus di una parola che non è un genere noto, probabilmente voleva
    scrivere, con le maiuscole della lista (GENUS_REF) o con l'iniziale maiuscola; None se non c'è o se i generi più
    vicini sono più di uno (Pirus: Pinus e Pyrus)."""
    w = word.casefold()
    if len(w) < GENUS_TYPO_MIN or w in KNOWN_GENERA or not w.isalpha():
        return None
    # la dieresi è ammessa nei nomi scientifici (Hippophaë come Hippophae)
    if w.replace("ë", "e").replace("ï", "i") in KNOWN_GENERA:
        return None
    limit = 2 if len(w) >= GENUS_TYPO_LONG else 1
    # con due lettere di differenza, non un genere seguito da altre lettere (Magnoliacé, nome francese della famiglia,
    # non è Magnolia scritto male)
    near = [(d, k) for k in KNOWN_GENERA if abs(len(k) - len(w)) <= limit
            and (d := levenshtein(w, k, limit)) <= limit and not (d == 2 and w.startswith(k))]
    if not near:
        return None
    best = min(d for d, _ in near)
    found = [k for d, k in near if d == best]
    if len(found) != 1:
        return None
    k = found[0]
    return GENUS_REF[k][0].lstrip("× ") if k in GENUS_REF else k[:1].upper() + k[1:]


# famiglia o ordine scritti in genus (genus_family, voce 3.14): le famiglie finiscono in -aceae (anche i nomi
# alternativi ammessi dal codice di nomenclatura, Palmae, Leguminosae…), gli ordini in -ales
FAMILY_ALT = {"compositae", "cruciferae", "gramineae", "guttiferae", "labiatae", "leguminosae", "palmae", "umbelliferae"}
# desinenze di una famiglia scritta male (Pinacae) o nella forma di un'altra lingua (Pinacee, Pinacées, Pináceas): il
# nome proposto è la radice con -aceae (Pinaceae)
FAMILY_ENDS = re.compile(r"^([a-z]{2,}?)(?:acae|acaea|aceea|acee|acees|acées|acée|aceas|áceas|aceæ)$")


def genus_rank(word):
    """("family", nome con l'iniziale maiuscola) se word è il nome di una famiglia, ("order", nome) se è il nome di un
    ordine, altrimenti None. Una famiglia scritta male o in un'altra lingua (FAMILY_ENDS) ha il nome con -aceae."""
    w = word.casefold()
    if not w.isalpha() or w in KNOWN_GENERA:
        return None
    if w.endswith("aceae") or w in FAMILY_ALT:
        return "family", w[:1].upper() + w[1:]
    if m := FAMILY_ENDS.match(w):
        return "family", m[1][:1].upper() + m[1][1:] + "aceae"
    if w.endswith("ales") and len(w) > 6:
        return "order", w[:1].upper() + w[1:]
    return None


# valori che non indicano un taxon (placeholder_value, voce 3.14): senza lettere ("-", ".", "42"), o una parola che vuol
# dire «sconosciuto», «specie» o «nessuno», o una frase che descrive la buca o il gruppo e non un taxon (New Tree Pit,
# Mixed Species: dati di Londra, voce 3.15) (casefold, sul valore intero)
PLACEHOLDER_WORDS = {"unknown", "unidentified", "none", "null", "n/a", "desconocido", "desconocida", "sconosciuto",
                     "sconosciuta", "inconnu", "inconnue", "indéterminé", "indéterminée", "unbekannt", "nieznany",
                     "neznámý", "essence", "sp", "sp.", "spp", "spp.",
                     "new tree pit", "mistaken tree pit", "unplantable tree pit", "mixed species"}


def placeholder(v):
    """Vero se il valore (di species o genus) non contiene lettere o è una parola di PLACEHOLDER_WORDS."""
    s = str(v or "").strip()
    return bool(s) and (not any(c.isalpha() for c in s) or s.casefold() in PLACEHOLDER_WORDS)


# species o genus che vogliono dire «ceppo» (stump_taxon, voce 3.15: genus=Souche), casefold sul valore intero
STUMP_WORDS = {"souche", "stump", "tree stump", "ceppo", "tocón", "tocon", "baumstumpf"}


def stump_word(v):
    """Vero se il valore (di species o genus) è una parola di STUMP_WORDS."""
    return str(v or "").strip().casefold() in STUMP_WORDS


# species troncato (species_truncated, voce 3.15): esattamente TRUNC_LEN caratteri, con le virgolette della cultivar
# aperte e non chiuse ("Pyrus calleryana 'Chanticclere") o con l'ultima parola di una lettera sola ("Misc group of
# trees of mixed s"): alcuni import tagliano il valore a 30 caratteri
TRUNC_LEN = 30
# virgolette della cultivar. Non si chiama QUOTES: quello (riga in alto) è la tabella di norm_species, e con lo stesso
# nome questa la sostituiva per tutte le chiamate (norm_species non toglieva più le virgolette)
TRUNC_QUOTES = "'‘’`\"“”"


def species_truncated(sp):
    """Vero se species ha la forma di un valore tagliato a TRUNC_LEN caratteri (vedi sopra)."""
    s = sp.strip()
    if len(s) != TRUNC_LEN or s[-1] in TRUNC_QUOTES:
        return False
    words = s.split()
    # l'ultima lettera da sola dopo una parola, non dopo un numero ("> 10 m" è un'unità)
    return any(w[:1] in TRUNC_QUOTES for w in words[1:]) or (len(words) > 2 and len(words[-1]) == 1 and words[-1].isalpha()
                                                        and words[-1] not in HYBRID_SIGNS and words[-2].isalpha())


# nomi comuni con la seconda parola minuscola (species_common_name, voce 3.15): parole che in un nome scientifico non ci
# sono, e lettere non ASCII (gli epiteti le hanno solo nella dieresi: ë, ï)
COMMON_WORDS = {"de", "del", "della", "des", "di", "du", "da", "la", "le", "of", "the", "non", "tree", "blossom"}


def species_common_lower(sp):
    """Vero se species non ha la forma di un nome scientifico anche se la seconda parola è minuscola: la prima parola
    non è un genere noto e il nome è il nome comune di una specie (SPECIES_NAMES: Klon jawor), oppure una parola è il
    nome comune di un genere (GENUS_NAMES: London plane), è una parola di COMMON_WORDS (Micocoulier de Provence) o ha
    lettere non ASCII dopo la prima (Ciprs común). Il genere abbreviato ("T. baccata") non conta, né i nomi con la
    seconda parola che è l'epiteto di una specie della lista, anche con gli accenti: sono generi scritti male o nomi
    comuni del genere seguiti dall'epiteto (Betulla pendula, Cupréssus sempervìrens)."""
    words = name_words(sp)
    if len(words) < 2 or not words[0][:1].isupper() or words[0].endswith(".") or ";" in sp:
        return False
    if words[0].lstrip("×").casefold() in KNOWN_GENERA or species_unidentified(sp):
        return False
    # non i nomi comuni uguali al nome scientifico (Rosa canina in italiano)
    if (cn := common_name_species(sp)[0]) and norm_species(cn) != norm_species(sp):
        return True
    rest = words[1:]
    plain = "".join(c for c in unicodedata.normalize("NFD", rest[0]) if not unicodedata.combining(c)).casefold()
    if plain in LIST_EPITHETS:
        return False
    return (any(common_name_genus(w) for w in words) or any(w.casefold() in COMMON_WORDS for w in rest)
            or any(not c.isascii() and c.isalpha() and c not in "ëï" for w in rest for c in w))


# Nome della specie in una lingua: species:<codice lingua>, es. species:it, species:pl, species:en, species:zh-Hans
# (2-3 lettere, con eventuale variante). species:wikidata, species:wikipedia e simili non sono lingue.
SPECIES_LANG = re.compile(r"^species:([a-z]{2,3})(?:[-_][A-Za-z]{2,4})?$")
# I codici di due lettere devono essere lingue di ISO 639-1: species:mp e species:at non lo sono. Quelli di tre
# lettere (ISO 639-2 e 639-3, troppi da elencare) valgono tutti, tranne le sottochiavi che non indicano una lingua
LANG_2 = set("""aa ab ae af ak am an ar as av ay az ba be bg bh bi bm bn bo br bs ca ce ch co cr cs cu cv cy da de dv dz
ee el en eo es et eu fa ff fi fj fo fr fy ga gd gl gn gu gv ha he hi ho hr ht hu hy hz ia id ie ig ii ik io is it iu ja
jv ka kg ki kj kk kl km kn ko kr ks ku kv kw ky la lb lg li ln lo lt lu lv mg mh mi mk ml mn mr ms mt my na nb nd ne ng
nl nn no nr nv ny oc oj om or os pa pi pl ps pt qu rm rn ro ru rw sa sc sd se sg si sk sl sm sn so sq sr ss st su sv sw
ta te tg th ti tk tl tn to tr ts tt tw ty ug uk ur uz ve vi vo wa wo xh yi yo za zh zu""".split())
NOT_LANG_3 = {"ref", "lat", "src", "alt", "old"}


def lang_key(pattern, k):
    """Vero se la chiave k (species:xx, taxon:xx) finisce con il codice di una lingua (vedi LANG_2, NOT_LANG_3)."""
    m = pattern.match(k)
    return bool(m) and (m.group(1) in LANG_2 if len(m.group(1)) == 2 else m.group(1) not in NOT_LANG_3)


def species_lang_only(t):
    """Nomi della specie in qualche lingua (species:xx) su un albero senza species=*: [(chiave, valore)]."""
    if t.get("species"):
        return []
    return sorted((k, v) for k, v in t.items() if k.startswith("species:") and lang_key(SPECIES_LANG, k))


# Nome di taxon=* in una lingua: taxon:<codice lingua> (taxon:en, taxon:de…); taxon:cultivar e simili non sono lingue
TAXON_LANG = re.compile(r"^taxon:([a-z]{2,3})(?:[-_][A-Za-z]{2,4})?$")


def taxon_lang_only(t):
    """Nomi del taxon in qualche lingua (taxon:xx) su un albero senza taxon=*: [(chiave, valore)]."""
    if t.get("taxon"):
        return []
    return sorted((k, v) for k, v in t.items() if k.startswith("taxon:") and lang_key(TAXON_LANG, k))


# Nome del genere in una lingua: genus:<codice lingua>, come species:xx
GENUS_LANG = re.compile(r"^genus:([a-z]{2,3})(?:[-_][A-Za-z]{2,4})?$")


def genus_lang_genus(t):
    """Genere indicato dai nomi in una lingua di genus:xx su un albero senza genus (genus:ru=Берёза -> Betula):
    "genus:ru=Берёза|Betula" (più chiavi separate da "; "), solo se ogni genus:xx è un nome di GENUS_NAMES nella
    lingua della chiave (genus:en-GB vale come en, «sp.» non conta) e tutti dicono lo stesso genere. None se l'albero
    ha già un altro tag del taxon o un altro nome da cui viene già una proposta: species (il genere è implicito),
    taxon, species:xx, taxon:xx, species:wikidata, species:wikipedia, wikidata o un name che è il nome di un taxon."""
    if (any(str(t.get(k) or "").strip() for k in ("genus", "species", "taxon", "species:wikidata", "species:wikipedia",
                                                   "wikidata"))
            or species_lang_only(t) or taxon_lang_only(t) or name_taxon(t)):
        return None
    gl = sorted((k, str(v).strip()) for k, v in t.items() if k.startswith("genus:") and lang_key(GENUS_LANG, k))
    gens = set()
    for k, v in gl:
        key = (re.split(r"[-_]", k[6:])[0], SP_SUFFIX.sub("", v).casefold())
        if ";" in v or not (gen := GENUS_NAMES.get(key)) or not genus_name_here(key):
            return None
        gens.add(gen)
    if len(gens) != 1:
        return None
    return "; ".join(f"{k}={v}" for k, v in gl) + "|" + next(iter(gens))


def lang_name_caps(t):
    """Nomi in una lingua (species:xx, genus:xx, taxon:xx) scritti tutti in maiuscolo (species:ro=PLOP EUROAMERICAN):
    [(chiave, valore)]. Servono almeno due lettere maiuscole e nessuna minuscola; le scritture senza maiuscole (cinese,
    giapponese…) non contano."""
    out = []
    for k, v in sorted(t.items()):
        pat = (SPECIES_LANG if k.startswith("species:") else GENUS_LANG if k.startswith("genus:")
               else TAXON_LANG if k.startswith("taxon:") else None)
        if pat and lang_key(pat, k) and str(v).isupper() and sum(ch.isupper() for ch in str(v)) >= 2:
            out.append((k, v))
    return out


def taxon_lang_moves(t, tl):
    """Nomi di taxon_lang_only (tl) che si possono scrivere in genus:xx, species:xx o taxon:cultivar:xx: (righe, tag).
    righe = [(chiave, valore, tipo, nome, "chiave nuova=valore nuovo")], tipo "g" se il valore è il nome comune di un
    genere (GENUS_NAMES, nome = il genere; va in genus:xx con l'iniziale maiuscola e senza «sp.»), "s" se è il nome di
    una specie (SPECIES_NAMES, nome = la specie; va in species:xx, scritto come nella lista). Un nome che non è nelle
    liste ha una riga solo con species=* e taxon:cultivar=*: tipo "c", nome = la cultivar, va in taxon:cultivar:xx com'è
    scritto (taxon:fr=If d'Irlande su Taxus baccata 'Fastigiata'). Senza taxon:cultivar niente, anche con species=*: può
    essere il nome di una cultivar non indicata (taxon:it=Runsè su Malus domestica).
    tag = "species=…" o "genus=…" da aggiungere perché manca, o "".
    Una riga non c'è se il tag nuovo ha già un altro valore; nessuna riga se i nomi indicano generi o specie diversi
    tra loro o da genus e species."""
    sp, g = str(t.get("species") or "").strip(), str(t.get("genus") or "").strip()
    if ";" in sp or ";" in g:
        return [], ""
    cv = str(t.get("taxon:cultivar") or "").strip()
    rows, genera, specs = [], {genus_key(x) for x in (g, sp) if x}, {binomial(sp)} if sp else set()
    for k, v in tl:
        lang, v = k[6:], v.strip()
        code, name = re.split(r"[-_]", lang)[0], SP_SUFFIX.sub("", v)
        key = (code, name.casefold())
        if (gen := GENUS_NAMES.get(key)) and genus_name_here(key, g):
            row = (k, v, "g", gen, f"genus:{lang}", name[:1].upper() + name[1:])
            genera.add(genus_key(gen))
        elif s := SPECIES_NAMES.get((code, v.casefold())):
            row = (k, v, "s", s, f"species:{lang}", SPECIES_NAME_FORM.get((code, v.casefold())) or v)
            genera.add(genus_key(s))
            specs.add(binomial(s))
        elif sp and cv and v:
            row = (k, v, "c", cv, f"taxon:cultivar:{lang}", v)
        else:
            continue
        if (cur := str(t.get(row[4]) or "").strip()) and cur.casefold() != row[5].casefold():
            continue
        rows.append((*row[:4], f"{row[4]}={row[5]}"))
    if len(genera) > 1 or len(specs) > 1:
        return [], ""
    tag = ""
    if not sp and (s := next((r[3] for r in rows if r[2] == "s"), None)):
        tag = f"species={s}"
    elif not sp and not g and (gen := next((r[3] for r in rows if r[2] == "g"), None)):
        tag = f"genus={gen}"
    return rows, tag


# seconda parola di un nome di specie: l'epiteto, in minuscolo (con un trattino: "Prunus x-yedoensis" no, "Picea
# abies" sì). Per taxon_precise
EPITHET = re.compile(r"[a-z]+(?:-[a-z]+)?")
# parole che dopo il genere non sono un epiteto (Quercus sp, Pinus spp, Tilia x)
NOT_EPITHETS = {"sp", "spp", "ssp", "subsp", "var", "cv", "f", "x", "hybrid", "species"}


def epithet_only(sp, name):
    """Vero se species=* (sp) è solo l'epiteto del nome di specie name (species=Platyphyllos con taxon=Tilia
    platyphyllos): una parola, uguale alla seconda di name senza badare alle maiuscole."""
    w, nw = name_words(sp), name_words(name)
    return len(w) == 1 and len(nw) == 2 and w[0].casefold() == nw[1].casefold()


def taxon_precise(t, tx=None):
    """Tag più preciso per il valore di taxon=*, dalle liste wiki: ("species", nome della lista) se è genere ed
    epiteto di una specie della lista (senza cultivar o altro), ("genus", genere) se è un genere della lista;
    ("species", valore, "b") se non è nella lista ma è un genere noto con l'iniziale maiuscola seguito da un epiteto
    (taxon=Citrus sinensis): genere ed epiteto sono la forma del nome di una specie. None altrimenti, o se species o
    genus (o il genere di species) dicono già un'altra cosa: la proposta non sarebbe certa. Per taxon=* species con
    solo l'epiteto dello stesso nome non è un'altra cosa (epithet_only: la correzione con JOSM lo sostituisce). Con tx,
    lo stesso per quel valore al posto di taxon=* (name:botanical, botanical_precise). L'autore del nome in taxon=* non
    conta (taxon=Quercus robur L. -> species=Quercus robur, without_author). Una specie non identificata vale come il
    suo genere (taxon=Abies sp., Abies spp., Abies spec. -> genus=Abies, species_unidentified)."""
    own = tx is None
    tx = without_author(str(t.get("taxon") or "").strip()) if tx is None else tx.strip()
    if not tx or ";" in tx or "=" in tx:
        return None
    if gu := species_unidentified(tx):
        tx = gu
    sp, g = str(t.get("species") or "").strip(), str(t.get("genus") or "").strip()
    if own and sp and epithet_only(sp, tx):
        sp = ""
    words = name_words(tx)
    if len(words) == 2 and (name := SPECIES_BIN.get(binomial(tx))):
        same_g = not g or genus_key(g) == genus_key(genus_of_species(name))
        if same_g and (not sp or binomial(sp) == binomial(name)):
            return "species", name
        return None
    if (len(words) == 2 and words[0][:1].isupper() and words[0][1:].islower() and words[0].casefold() in KNOWN_GENERA
            and EPITHET.fullmatch(words[1]) and words[1] not in NOT_EPITHETS):
        if (not g or genus_key(g) == words[0].casefold()) and (not sp or binomial(sp) == binomial(tx)):
            return "species", " ".join(tx.split()), "b"
        return None
    if len(words) == 1 and (gr := GENUS_REF.get(words[0].lstrip("×").casefold())):
        if (not g or genus_key(g) == genus_key(gr[0])) and (not sp or genus_key(genus_of_species(sp)) == genus_key(gr[0])):
            return "genus", gr[0]
    return None


# tag che accompagnano taxon=*, oltre a taxon:<codice lingua>: senza taxon resterebbero da soli
TAXON_LINKED = {"taxon:wikidata", "taxon:wikipedia"}


def taxon_infra(t):
    """Sottospecie scritta in taxon=* ("Acer negundo subsp. californicum"), come species_infra per species=*: (specie,
    vero se non è nella lista wiki, sottospecie, varietà, cultivar), le ultime tre come sp_ssp, sp_var e sp_cv di
    hint_props (varietà e cultivar "" se non ci sono). La specie è quella che taxon_precise dà per il nome senza la
    sottospecie: con il nome della lista, e niente se species o genus dicono un'altra cosa. L'autore non conta
    (without_author). None anche se species ha un'altra sottospecie o se il nome è un sinonimo di una sottospecie
    (hint_sy ne propone già una), e con una cultivar senza virgolette, che dopo la sottospecie può essere un autore
    ("Pinus nigra subsp. laricio Maire")."""
    tx = without_author(" ".join(str(t.get("taxon") or "").split()))
    infra = species_infra(tx, str(t.get("genus") or "").strip())
    if not infra or not infra[4] or (infra[2] and not CV_QUOTED.search(tx)):
        return None
    tp, sp, epithet = taxon_precise(t, infra[0]), str(t.get("species") or "").strip(), infra[4].split()[-1]
    if (not tp or tp[0] != "species" or set(SSP_EPITHET.findall(sp)) - {epithet}
            or SYNONYM_SSP.keys() & {norm_species(sp), norm_species(tp[1])}):
        return None
    ssp = f"{tp[1]} subsp. {epithet}"
    return tp[1], len(tp) > 2, ssp, f"{ssp} var. {infra[1]}" if infra[1] else "", infra[2]


def taxon_species(t):
    """Specie di taxon:species=* (taxon:species=Pinus pinea; con il solo epiteto, il genere da taxon:genus o genus:
    taxon:species=nigra con taxon:genus=Pinus), come taxon_precise per taxon=*: (nome, "b" se non è nella lista ma ha
    la forma di una specie, altrimenti "", [(chiave, valore)] di taxon:genus e taxon:species da togliere). None se non
    è una specie, se taxon:genus indica un altro genere o se species o genus dicono un'altra cosa."""
    ts = without_author(" ".join(str(t.get("taxon:species") or "").split()))
    if not ts or ";" in ts or "=" in ts:
        return None
    tg = " ".join(str(t.get("taxon:genus") or "").split())
    words = name_words(ts)
    if len(words) == 1:
        if words[0].casefold() in KNOWN_GENERA:     # taxon:species=Pinus: un genere, non un epiteto
            return None
        g = tg or str(t.get("genus") or "").strip()
        if len(name_words(g)) != 1 or ";" in g:
            return None
        ts = f"{g} {words[0].lower()}"
    elif tg and genus_key(tg) != genus_key(ts):
        return None
    tp = taxon_precise(t, ts)
    if not tp or tp[0] != "species":
        return None
    rm = [(k, str(t[k]).strip()) for k in ("taxon:genus", "taxon:species") if str(t.get(k) or "").strip()]
    return tp[1], tp[2] if len(tp) > 2 else "", rm


# «sp.» o «spp.» in fondo a name:botanical (Betula sp.): il nome è quello del genere
SP_END = re.compile(r"\s+spp?\.?$", re.I)


def botanical_value(t):
    """name:botanical=* (deprecato sulla wiki, check name_botanical): il valore con gli spazi ripuliti, "" se manca."""
    return " ".join(str(t.get("name:botanical") or "").split())


def botanical_precise(t):
    """Tag per il valore di name:botanical=*, come taxon_precise per taxon=*: ("species", nome), ("genus", genere) o
    ("species", valore, "b"). «sp.» e «spp.» in fondo non contano (name:botanical=Betula sp. -> genus=Betula), e
    nemmeno l'autore del nome (Quercus robur L. -> species=Quercus robur, Tilia L. -> genus=Tilia), se tolto l'autore
    resta solo il nome (split_author)."""
    nb = botanical_value(t)
    if not nb:
        return None
    return taxon_precise(t, without_author(SP_END.sub("", nb))) or botanical_common(t, nb)


def without_author(v):
    """Il nome senza l'autore (Quercus robur L. -> Quercus robur, Tilia L. -> Tilia), se tolto l'autore resta solo il
    nome (split_author); altrimenti il valore com'è."""
    if not v:
        return v
    if (na := species_without_author(v)) and not species_author_uncertain(v):
        return na
    if len(w := v.split()) == 2 and AUTHOR.match(w[1]):   # genere seguito dal solo autore
        return w[0]
    return v


def botanical_conflict(t):
    """name:botanical=* che indica un'altra specie o un altro genere rispetto a species=* o genus=*: "nome|tag" (il
    nome che dà name:botanical, senza species e genus; il tag discordante, species prima di genus), o None. Nessuna
    correzione: non si sa quale dei due sia giusto."""
    if botanical_precise(t):
        return None
    bp = botanical_precise({k: v for k, v in t.items() if k not in ("species", "genus")})
    if not bp:
        return None
    name = bp[1]
    gen = genus_key(genus_of_species(name) if bp[0] == "species" else name)
    sp, g = str(t.get("species") or "").strip(), str(t.get("genus") or "").strip()
    if sp and (genus_key(genus_of_species(sp)) != gen or (bp[0] == "species" and binomial(sp) != binomial(name))):
        return f"{name}|species"
    if g and genus_key(g) != gen:
        return f"{name}|genus"
    return None


def botanical_common(t, nb):
    """name:botanical=* che è il nome comune di una specie in species_names di whitelist.json (イチイガシ -> Quercus
    gilva), in una lingua sola: ("species", specie, "c"). None se il nome è di più specie, o se species o genus dicono
    già un'altra cosa (come taxon_precise)."""
    specs = {s for (_lang, n), s in SPECIES_NAMES.items() if n == nb.casefold()}
    if len(specs) != 1:
        return None
    name = next(iter(specs))
    sp, g = str(t.get("species") or "").strip(), str(t.get("genus") or "").strip()
    if (g and genus_key(g) != genus_key(genus_of_species(name))) or (sp and binomial(sp) != binomial(name)):
        return None
    return "species", name, "c"


def botanical_lang(t, nb):
    """Per un name:botanical che è un nome comune (botanical_common): "species:xx=nome" da aggiungere, se nella lingua
    del nome (species_names di whitelist.json, una sola) species:xx manca; "" altrimenti."""
    langs = {lang for (lang, n) in SPECIES_NAMES if n == nb.casefold()}
    if len(langs) != 1 or (k := f"species:{next(iter(langs))}") in t:
        return ""
    return f"{k}={SPECIES_NAME_FORM.get((next(iter(langs)), nb.casefold())) or nb}"


def taxon_conflict(t):
    """Tag ("species" o "genus") che indica un'altra specie o un altro genere rispetto a taxon=* (check
    taxon_mismatch, voce 3.12). Si confrontano solo i valori con la forma giusta e un genere noto (KNOWN_GENERA): i
    generi sempre (la prima parola di taxon e di species, o genus di una parola), genere ed epiteto solo se taxon e
    species li hanno tutti e due; i sinonimi della whitelist valgono come la specie, cultivar, varietà e autore dopo
    genere ed epiteto non contano. None con più valori, o se non si può confrontare."""
    tx = " ".join(str(t.get("taxon") or "").split())
    if not tx or ";" in tx or "=" in tx:
        return None
    tw = name_words(tx)
    tg = genus_key(tw[0]) if tw else ""
    if tg not in KNOWN_GENERA:
        return None
    epithet = lambda w: len(w) >= 2 and EPITHET.fullmatch(w[1]) and w[1] not in NOT_EPITHETS
    sp = " ".join(str(t.get("species") or "").split())
    if sp and ";" not in sp and "=" not in sp and (sw := name_words(sp)) and (sg := genus_key(sw[0])) in KNOWN_GENERA:
        both = epithet(tw) and epithet(sw)
        # un sinonimo vale come la specie anche se il genere è un altro (species=Sorbus intermedia con
        # taxon=Hedlundia intermedia)
        if not (both and same_binomial(sp, tx)) and (sg != tg or both):
            return "species"
    g = str(t.get("genus") or "").strip()
    if g and ";" not in g and len(gw := genus_words(g)) == 1 and (gk := genus_key(gw[0])) in KNOWN_GENERA and gk != tg:
        return "genus"
    return None


def name_taxon(t):
    """name=* che è il nome comune di una specie (species_names di whitelist.json: name=Roverella) o di un genere
    (GENUS_NAMES: name=Faggio), oppure il nome scientifico di una specie della lista wiki, solo genere ed epiteto
    (name=Ceratonia siliqua, scritto come nella lista), o di un genere della lista (name=Quercus): (tipo, nome, stato,
    tag, sci) con sci True per il nome scientifico, tipo "species" o "genus" e stato:
    "missing": nessun tag del taxon (species, genus, taxon) -> check name_taxon_missing, si aggiunge tipo=nome;
    "mismatch": species o genus indicano un'altra specie o un altro genere (tag = quello diverso) -> check
    name_taxon_mismatch. Si confrontano solo i valori che hanno la forma giusta: un genere noto come genus o come prima
    parola di species, e per una specie genere ed epiteto (i sinonimi della whitelist valgono come la specie);
    "hint": nome di una specie con il solo genus, dello stesso genere -> consiglio hint_nm (species lo precisa).
    None con più valori, se il nome non è noto o se i tag coincidono."""
    nm = " ".join(str(t.get("name") or "").split())
    if not nm or ";" in nm:
        return None
    sp, g = str(t.get("species") or "").strip(), str(t.get("genus") or "").strip()
    s = common_name_species(nm)[0]
    # anche il nome scientifico di una specie della lista wiki, solo genere ed epiteto (name=Ceratonia siliqua): sci
    sci = not s and len(name_words(nm)) == 2 and (s := SPECIES_BIN.get(binomial(nm))) is not None
    kind, val = ("species", s) if s else ("genus", common_name_genus_lang(nm)[0])
    # e il nome scientifico di un genere della lista wiki (name=Quercus), se non è già il nome comune di un genere,
    # anche con «sp.» o «spp.» in fondo (name=Magnolia spp.: specie non identificata, il genere è certo)
    gn = SP_END.sub("", nm)
    if not val and len(name_words(gn)) == 1 and (gr := GENUS_REF.get(gn.lstrip("× ").casefold())):
        val, sci = gr[0], True
    if not val:
        return None
    if not sp and not g and not str(t.get("taxon") or "").strip():
        return kind, val, "missing", "", sci
    # per una specie va bene anche il genere di un suo sinonimo della whitelist (name=ソメイヨシノ, cioè Prunus ×
    # yedoensis, con genus=Cerasus: Cerasus × yedoensis è un sinonimo)
    want_g = {genus_key(genus_of_species(val) if s else val)}
    if s:
        want_g |= {genus_key(a) for a, n in SYNONYMS.items() if norm_species(n) == norm_species(val)}
    if sp and ";" not in sp and (sg := genus_key(genus_of_species(sp).lstrip("×"))) in KNOWN_GENERA:
        # un sinonimo vale come la specie anche se il genere è un altro (name=Oxelbeere, cioè Hedlundia intermedia,
        # con species=Sorbus intermedia)
        two = bool(s) and len(binomial(sp).split()) == 2
        if not (two and same_binomial(sp, s)) and (sg not in want_g or two):
            return kind, val, "mismatch", "species", sci
    if g and ";" not in g and (gk := genus_key(g.lstrip("× "))) in KNOWN_GENERA and gk not in want_g:
        return kind, val, "mismatch", "genus", sci
    # il consiglio solo con il genere del nome della lista: con quello di un sinonimo (genus=Cerasus) species=Prunus …
    # darebbe genus_mismatch
    if s and not sp and g and genus_key(g.lstrip("× ")) == genus_key(genus_of_species(val)):
        return kind, val, "hint", "", sci
    return None


def species_lang_conflict(t):
    """Nomi in una lingua (species:xx, un solo valore) che sono il nome comune di una specie (SPECIES_NAMES:
    species:pl=Klon zwyczajny) o di un genere (GENUS_NAMES: species:pl=Dąb, anche con «sp.») e indicano un'altra
    specie o un altro genere di species=* (species:pl=Dąb con species=Acer platanoides): [(chiave, valore, taxon)].
    Come per name_taxon_mismatch si confronta solo un species con la forma giusta (genere noto come prima parola; per
    una specie genere ed epiteto, i sinonimi valgono come la specie). Senza species ci pensa species_lang_only."""
    sp = " ".join(str(t.get("species") or "").split())
    if not sp or ";" in sp or "=" in sp or (sg := genus_key(genus_of_species(sp).lstrip("×"))) not in KNOWN_GENERA:
        return []
    out = []
    for k, v in sorted(t.items()):
        if not (k.startswith("species:") and lang_key(SPECIES_LANG, k)) or ";" in str(v):
            continue
        lang, name = re.split(r"[-_]", k[8:])[0], " ".join(str(v).split())
        if s := SPECIES_NAMES.get((lang, name.casefold())):
            # un sinonimo vale come la specie anche se il genere è un altro (species:de=Oxelbeere, cioè Hedlundia
            # intermedia, con species=Sorbus intermedia)
            two = len(binomial(sp).split()) == 2
            if not (two and same_binomial(sp, s)) and (genus_key(genus_of_species(s).lstrip("×")) != sg or two):
                out.append((k, v, s))
        elif ((key := (lang, SP_SUFFIX.sub("", name).casefold())) in GENUS_NAMES and genus_name_here(key)
              and genus_key(GENUS_NAMES[key]) != sg):
            out.append((k, v, GENUS_NAMES[key]))
    return out


# "sp." o "spp." dopo il nome comune: species:pl=Klon sp. vale come Klon (sp_name in index.html)
SP_SUFFIX = re.compile(r"\s+spp?\.?$", re.I)


def species_lang_genus(t, lang):
    """Nomi di species_lang_only che nella lista dei generi sono il nome comune di un genere nella stessa lingua
    (species:fr=Tilleul -> Tilia; species:en-GB vale come en; species:pl=Klon sp. come Klon): (ok, altro).
    ok = [(chiave, valore, genere, specie)] se genus manca o è già quel genere; specie è l'unica specie del genere
    (SINGLE_SPECIES, es. Cognassier -> Cydonia oblonga), altrimenti "". altro = [(chiave, valore, genere)] se genus è
    un genere diverso (species:pl=Dąb con genus=Acer). Con la stessa lingua in genus:xx (genus:pl per species:pl):
    gk = chiavi species:xx il cui nome è già in genus:xx (senza «sp.» e maiuscole); gkx = [(chiave, valore, genere,
    "genus:xx=valore")] se genus:xx ha un altro nome (species:pl=Dąb con genus:pl=Buk): due generi, nessun consiglio."""
    g = (t.get("genus") or "").strip()
    ok, other, gk, gkx = [], [], [], []
    for k, v in lang:
        name = SP_SUFFIX.sub("", v.strip())
        key = (re.split(r"[-_]", k[8:])[0], name.casefold())
        gen = GENUS_NAMES.get(key) if genus_name_here(key, g) else None
        if not gen:
            continue
        gkey = "genus:" + k[8:]
        gv = (t.get(gkey) or "").strip()
        if g and g.casefold() != gen.casefold():
            other.append((k, v, gen))
        elif gv and SP_SUFFIX.sub("", gv).casefold() != name.casefold():
            gkx.append((k, v, gen, f"{gkey}={t[gkey]}"))
        else:
            ok.append((k, v, gen, SINGLE_SPECIES.get(gen, "")))
            if gv:
                gk.append(k)
    return ok, other, gk, gkx


def species_lang_species(t, lang):
    """Nomi di species_lang_only che sono il nome comune di una specie in SPECIES_NAMES (species:pl=Klon zwyczajny
    -> Acer platanoides): [(chiave, valore, specie, nome)], con nome = il nome scritto come in whitelist.json se le
    maiuscole sono diverse (species:en=northern red oak -> Northern Red Oak), altrimenti "". Il confronto con genus lo
    fa index.html."""
    out = []
    for k, v in lang:
        key = (re.split(r"[-_]", k[8:])[0], v.strip().casefold())
        if s := SPECIES_NAMES.get(key):
            form = SPECIES_NAME_FORM.get(key, "")
            out.append((k, v, s, form if form != v.strip() else ""))
    return out


def two_words(sp):
    """Vero se sp è fatto di due parole, senza contare il segno di ibrido ("Platanus × hispanica")."""
    return len([w for w in norm_species(sp).split() if w != "×"]) == 2


def species_lang_scientific(t, lang):
    """Nomi di species_lang_only che sono il nome scientifico di una specie, genere ed epiteto e basta (species:it=
    Prunus Pensylvanica -> Prunus pensylvanica): [(chiave, valore, specie)]. La specie è scritta come in SCI_SPECIES
    (lista wiki, sinonimi e species_typo di whitelist.json) o, per le altre, come il nome scientifico dell'unico
    elemento di rango specie con quel nome nella cache di Wikidata. Non i nomi di SPECIES_NAMES (species:it=Rosa canina
    è anche il nome italiano: lo propone species_lang_species), né i valori con altro dopo l'epiteto (cultivar, autore):
    una parola in più può essere un nome comune che comincia come un genere."""
    out = []
    for k, v in lang:
        v = v.strip()
        if ";" in v or not two_words(v) or (re.split(r"[-_]", k[8:])[0], v.casefold()) in SPECIES_NAMES:
            continue
        b = binomial(v)
        s = SCI_SPECIES.get(b)
        if not s and (q := cached_species_qid(v)):
            s = next((n for n in WD_TAXA[q].get("names", []) if binomial(n) == b and two_words(n)), None)
        if s:
            out.append((k, v, s))
    return out


def species_lang_genus_of(t, lang):
    """Nomi di species_lang_only con un genere certo che indicano una specie del genere senza dire quale
    (GENUS_OF_NAMES di whitelist.json: species:it=Pino bianco -> Pinus): [(chiave, valore, genere)], solo se genus
    manca. Il nome resta in species:xx: non è il nome del genere."""
    if (t.get("genus") or "").strip():
        return []
    out = []
    for k, v in lang:
        gs = GENUS_OF_NAMES.get(v.strip().casefold(), set())
        if len(gs) == 1:
            out.append((k, v, next(iter(gs))))
    return out


def cached_species_qid(species):
    """QID di una specie che non è nella lista wiki (species:it=Pino d'Aleppo -> Pinus halepensis), dalla cache di
    Wikidata: l'unico elemento taxon di rango specie con quel nome scientifico (P225), altrimenti None."""
    return _cached_species_qid(species, len(WD_TAXA))   # la cache cresce da una regione all'altra


@functools.lru_cache(maxsize=None)
def _cached_species_qid(species, _n):
    b = binomial(species)
    found = {q for q, e in WD_TAXA.items() if e.get("taxon") and "Q7432" in e.get("ranks", [])
             and any(binomial(n) == b for n in e.get("names", []))}
    return next(iter(found)) if len(found) == 1 else None


def species_lang_extras(t, species, prefix="sp_lang_"):
    """Tag che mancano e che la specie proposta per un species:xx (species, un solo nome) permette di aggiungere
    insieme a species=*: {"sp_lang_wd": species:wikidata della lista wiki, "sp_lang_lt": leaf_type, "sp_lang_lc":
    leaf_cycle}. Servono alla correzione con JOSM, che aggiunge species. Con prefix "sp_fix_" gli stessi tag per la
    species corretta da species_author o species_typo."""
    t2 = {**t, "species": species}
    out = {}
    if "species:wikidata" not in t and (q := list_qid(species) or cached_species_qid(species)):
        out[prefix + "wd"] = q
    if "leaf_type" not in t and (lt := leaf_type_list(t2)):
        out[prefix + "lt"] = lt
    if "leaf_cycle" not in t and (lc := leaf_cycle_estimate(t2)):
        out[prefix + "lc"] = lc
    return out


def not_a_tree(t):
    """Pianta di NOT_TREES (non un albero, es. Agave americana) indicata da species=* (genere ed epiteto, anche con
    autore o cultivar) o da species:wikidata=*, su un natural=tree: (nome della specie, natural da usare); oppure un
    genere di NOT_TREE_GENERA (nessuna specie è un albero, es. Agave) indicato da genus=* o dalla prima parola di
    species=*: (nome del genere, natural); altrimenti None. natural è "plant", "shrub" (un arbusto) o "plant_or_shrub"
    (un genere con erbacee e arbusti, es. Acanthus: plant o shrub secondo la specie, nessuna correzione)."""
    if t.get("natural") != "tree":
        return None
    b, qs = binomial(t.get("species") or ""), qids(t, "species:wikidata")
    if s := next((s for s, (q, _n) in NOT_TREES.items() if (b and binomial(s) == b) or q in qs), None):
        return s, NOT_TREES[s][1]
    for v in (t.get("genus"), b.split()[0] if b else None):
        if v and ";" not in v and (gk := genus_key(v.strip().lstrip("× "))) in NOT_TREE_GENERA:
            return NOT_TREE_GENERA[gk]
    return None


def common_name_genus(word):
    """Genere di cui word è il nome comune in una lingua di GENUS_NAMES (species=oak -> Quercus), se è uno solo."""
    return common_name_genus_lang(word)[0]


def common_name_genus_full(name):
    """Genere di un nome comune scritto in species (anche di più parole): quello di GENUS_NAMES o, se il nome non è
    lì, quello di GENUS_OF_NAMES (Horse Chestnut -> Aesculus), se è uno solo; altrimenti None."""
    if g := common_name_genus(name):
        return g
    gs = GENUS_OF_NAMES.get(name.strip().casefold(), set())
    return next(iter(gs)) if len(gs) == 1 else None


def common_name_genus_lang(word):
    """(genere, lingua) se word è il nome comune di un solo genere in GENUS_NAMES (genus=wierzba -> ("Salix", "pl"));
    lingua "" se il nome è lo stesso in più lingue; (None, "") se non è il nome di un genere o è di più generi."""
    w = word.strip().casefold()
    found = {(lang, g) for (lang, n), g in GENUS_NAMES.items() if n == w and genus_name_here((lang, n))}
    genera = {g for _, g in found}
    if len(genera) != 1:
        return None, ""
    langs = {lang for lang, _ in found}
    return next(iter(genera)), next(iter(langs)) if len(langs) == 1 else ""


def common_name_species(name):
    """(specie, lingua, nome come in whitelist.json) se name è il nome comune di una sola specie in SPECIES_NAMES, in
    qualunque lingua (species=American Chestnut -> ("Castanea dentata", "en", "American Chestnut")); lingua "" se il
    nome è lo stesso in più lingue; (None, "", "") altrimenti."""
    w = " ".join(name.split()).casefold()
    found = {(lang, s) for (lang, n), s in SPECIES_NAMES.items() if n == w}
    if len({s for _, s in found}) != 1:
        return None, "", ""
    langs = {lang for lang, _ in found}
    lang = next(iter(langs)) if len(langs) == 1 else ""
    return next(iter(found))[1], lang, SPECIES_NAME_FORM.get((lang, w), "") if lang else ""


def common_name_known(k, v):
    """Vero se il valore di species o genus (k) è proprio un nome comune che le liste traducono con certezza: il nome
    di un solo genere (GENUS_NAMES: genus=береза -> Betula, species=сосна -> Pinus) o, solo per species, di una sola
    specie, scritto con più parole (SPECIES_NAMES: species=Сосна обыкновенная -> Pinus sylvestris). Serve a not_latin:
    questi nomi li segnalano i check sui nomi comuni, con la proposta."""
    s = str(v or "").strip()
    if not s or ";" in s:
        return False
    if common_name_genus(s):
        return True
    # con l'iniziale minuscola (сосна обыкновенная) i check sulla forma darebbero species_lowercase, non la proposta
    return k == "species" and len(s.split()) > 1 and s[:1].isupper() and bool(common_name_species(s)[0])


def common_name_kv(t, prefix, lang, name, sp):
    """Il nome comune scritto in species (sp) da spostare nel tag della sua lingua: "genus:pl=Brzoza" (prefix genus,
    con l'iniziale maiuscola) o "species:en=American Chestnut" (prefix species, name scritto come nella lista). None
    se la lingua non è una sola, se quel tag c'è già o se species ha altro oltre al nome."""
    if not lang or not name or f"{prefix}:{lang}" in t or " ".join(str(sp).split()).casefold() != name.casefold():
        return None
    return f"{prefix}:{lang}={name[:1].upper()}{name[1:]}"


def undocumented_tags(t):
    """Tag non documentati presenti: [(chiave, valore)], esclusi quelli in UNDOC_IGNORE."""
    return [(k, t[k]) for k in UNDOC_TAGS if k in t and (k, t[k].strip()) not in UNDOC_IGNORE]


# --- chiavi scritte male (issue #32): Species, heigth, leaftype, circumfence ---
# Chiavi note degli alberi: una chiave che non è tra queste ma ne differisce di poco è segnalata (check key_typo)
KNOWN_KEYS = ("natural", "species", "genus", "taxon", "leaf_type", "leaf_cycle", "denotation", "circumference",
              "height", "diameter_crown", "diameter", "start_date", "planted_date", "name", "wikidata", "wikipedia",
              "wikimedia_commons", "image", "species:wikidata", "species:wikipedia", "genus:wikidata",
              "genus:wikipedia", "taxon:wikidata", "taxon:wikipedia", "ref:masaf", "masaf:criteria", "ref:rami",
              "ref:monumentaltrees", "heritage:operator", "panoramax", "website", "multi_stemmed", "sex",
              "sacred_tree", "religion", "operator", "source", "description", "check_date", "survey:date",
              "source:date", "protected", *FOTOSHI_KEYS, "ref:zapis", "ref:icnf", "ref:CRFOP", "ref:gid", "ref:usop",
              "ref:TROBI", "division:champion", "champion", "monument", "ref:baumkunde", "ref:mbreg",
              "ref:inaturalist.org")
KNOWN_KEY_SET = set(KNOWN_KEYS)
NUMBERED_KEY = re.compile(r"[:_ ]?\d+$")   # image2, panoramax:1: varianti numerate, non errori


def key_tolerance(k):
    """Differenze ammesse rispetto a una chiave nota (distanza di Damerau-Levenshtein, oltre al maiuscolo): nessuna
    per le chiavi corte (name, sex), dove una lettera fa un'altra parola; 1 da 5 lettere; 2 da 12 lettere
    (circumfence, diameter_crwn), dove due lettere non bastano a fare un'altra chiave. Per le chiavi ref:… conta la
    parte dopo "ref:": ref:gid, ref:rami, ref:icnf e ref:usop valgono come chiavi corte (ref:uid e ref:fid sono altre chiavi)."""
    if k.startswith("ref:"):
        k = k[4:]
    return 0 if len(k) < 5 else 1 if len(k) < 12 else 2


def osa_distance(a, b, limit):
    """Distanza tra a e b contando come un solo errore lo scambio di due lettere vicine (heigth, Damerau-Levenshtein
    ristretta), o limit + 1 se è maggiore di limit."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    d = [list(range(len(b) + 1))] + [[i] + [0] * len(b) for i in range(1, len(a) + 1)]
    for i in range(1, len(a) + 1):
        for j in range(1, len(b) + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (a[i - 1] != b[j - 1]))
            if i > 1 and j > 1 and a[i - 1] == b[j - 2] and a[i - 2] == b[j - 1]:
                d[i][j] = min(d[i][j], d[i - 2][j - 2] + 1)
        if min(d[i]) > limit:
            return limit + 1
    return d[-1][-1]


@functools.lru_cache(maxsize=None)
def key_typo(k):
    """Chiave nota che k probabilmente voleva scrivere, o None. Non sono errori le chiavi note, le loro sottochiavi
    (species:wikipedia:it, circumference:note) e le varianti numerate (image2, panoramax:1)."""
    if k in KNOWN_KEY_SET or NUMBERED_KEY.sub("", k) in KNOWN_KEY_SET:
        return None
    if any(k.startswith(known + ":") for known in KNOWN_KEYS):
        return None
    low = k.casefold()
    best, dist = None, 99
    for known in KNOWN_KEYS:
        d = osa_distance(low, known, key_tolerance(known))
        if d <= key_tolerance(known) and d < dist:
            best, dist = known, d
    return best


# Sinonimi di planted_date (issue #90): chiavi diverse che indicano la stessa cosa. planted=* è segnalata solo se il
# valore non è yes o no (planted=yes/no è un uso a sé, non una data)
SYNONYM_KEYS = {"year_planted": "planted_date", "date:planted": "planted_date", "date_planted": "planted_date",
                "planted:date": "planted_date", "planted": "planted_date",
                # registri degli alberi monumentali con un'altra chiave (issue #95): MiPAAF è il nome precedente del
                # ministero del MASAF; DRUSOP è la banca dati del registro ÚSOP. ref:GID (maiuscole) lo trova key_typo
                "ref:mipaaf": "ref:masaf", "ref:drusop": "ref:usop", "ref:drusop:tree": "ref:usop"}


def key_synonym(k, v):
    """Chiave nota di cui k è un sinonimo (con i valori che la rendono tale), o None."""
    kn = SYNONYM_KEYS.get(k.casefold())
    return None if kn is None or (k.casefold() == "planted" and str(v).strip().casefold() in ("yes", "no")) else kn


def key_typos(t):
    """Chiavi scritte male o sinonimi: [(chiave, chiave nota, valore)]."""
    return [(k, kn, v) for k, v in t.items() if (kn := key_synonym(k, v) or key_typo(k))]


def keys_named(t, name):
    """[(chiave, valore)] delle chiavi uguali a name senza contare le maiuscole (fixme e FIXME, issue #85), con un
    valore non vuoto, in ordine di chiave. Gli a capo dentro un valore diventano spazi: le proprietà che li usano
    (fixme_kv, hint_nt) hanno una riga per tag, e un valore su più righe sarebbe diventato più avvisi."""
    return sorted((k, " ".join(str(v).split())) for k, v in t.items() if k.casefold() == name and str(v).strip())


def slenderness(t):
    """height / circumference (anche da diameter); None per i ceppi o se manca una delle due misure."""
    if t.get("natural") == "tree_stump":
        return None
    c, h = circ_value(t)[0], tree_height(t)
    return h / c if c and h and c > 0 and h > 0 else None


def checks(t, pos, osm_id=None):
    """Check QA di un albero con tag t in posizione pos ([lon, lat]) e id osm_id (per le eccezioni della
    whitelist): (codici degli errori, proprietà per i messaggi della scheda), in un solo passaggio.
    Per aggiungere un check: una riga qui con flag(codice, proprietà), e il messaggio in index.html."""
    issues, props = [], {}

    def flag(code, **p):
        issues.append(code)
        props.update(p)

    c, h, cd = circ_value(t)[0], tree_height(t), num(t.get("diameter_crown"))
    # circumference non leggibile (circumference=big, già number_invalid) con diameter: il limite si controlla su
    # diameter, che altrimenti non sarebbe guardato da nessun check. Solo per il limite: il disegno non lo usa
    c_max = d * math.pi if c is None and (d := diameter_m(t)) else c
    if c_max is not None and c_max > MAX_CIRCUMFERENCE:   # diam_used: il messaggio dice «(da diameter)»
        flag("circumference", **({"diam_used": True} if c is None and "circumference" in t else {}))
    if h is not None and h > MAX_HEIGHT:
        flag("height")
    if cd is not None and cd > MAX_CROWN:
        flag("crown")
    # min_height uguale o maggiore di height: la base non sta sotto la cima; height si usa com'è scritto (tree_height)
    if (hr := num(t.get("height"))) and hr > 0 and (mh := num(t.get("min_height"))) is not None and mh >= hr:
        flag("min_height", mh_val=str(t["min_height"]))
    uf = unit_fixes(t)
    # una chiave con unit_format non è anche in comma: le correzioni di unit_format hanno già il punto (4,1m -> 4.1)
    if comma := [k for k in comma_tags(t) if k not in {x[0] for x in uf}]:
        flag("comma", comma=";".join(comma))
    if diameter_small(t):   # come comma, vale anche se c'è circumference e diameter non si usa
        flag("diameter_unit")
    if uf:  # righe "chiave|valore|correzione|…" separate da "\n" (i valori possono contenere ";")
        flag("unit_format", unit_fix="\n".join("|".join([k, v, *fix]) for k, v, fix in uf))
    if "circumference" in t and c and c > 0 and (d := diameter_m(t)) and abs(c / (math.pi * d) - 1) > CIRC_DIAM_TOL:
        flag("circ_diam_mismatch", cd_circ=round(math.pi * d, 2))   # circonferenza che corrisponde a diameter
    lim = species_limit(t) or {}  # limite per specie: solo se non è già scattato quello generico
    mx = species_max_limit(t) or {}   # limiti massimi: anche per cultivar, autore e rango della stessa specie
    if "circumference" in mx and c is not None and "circumference" not in issues and c > mx["circumference"]:
        flag("circumference_species", lim_c=mx["circumference"],
             **({"lim_c_src": mx["circumference_source"]} if "circumference_source" in mx else {}))
    if "height" in mx and h is not None and "height" not in issues and h > mx["height"]:
        flag("height_species", lim_h=mx["height"], **({"lim_h_src": mx["height_source"]} if "height_source" in mx else {}))
    r = slenderness(t)  # solo se non è già segnalata la misura sbagliata (circonferenza o altezza oltre i limiti)
    if r is not None and r > SLENDER_MAX and not {"height", "height_species"} & set(issues):
        flag("too_slender", hc_ratio=round(r, 3), hc_circ=round(c, 2))
    # troppo slanciato per la specie: oltre SLENDER_SP_FACTOR volte il rapporto tipico (height_circ_ratio), e almeno
    # SLENDER_SP_MIN; solo da SLENDER_SP_MIN_H m di altezza, perché gli alberelli appena piantati sono sottili
    r0 = lim.get("height_circ_ratio")
    if (r is not None and r0 and h is not None and h >= SLENDER_SP_MIN_H and r <= SLENDER_MAX
            and r > max(SLENDER_SP_FACTOR * r0, SLENDER_SP_MIN) and not {"height", "height_species"} & set(issues)):
        flag("too_slender_species", hc_ratio=round(r, 3), hc_circ=round(c, 2), sp_ratio=r0)
    if r is not None and r < STOCKY_MIN and not {"circumference", "circumference_species"} & set(issues):
        flag("too_stocky", hc_ratio=round(r, 3), hc_circ=round(c, 2))
    # un tag scritto dentro un valore (es. genus=leaf_type=broadleaved); i link (image, website, url) non contano,
    # perché negli indirizzi "=" è normale. Con "=" in species i check sulla sua forma non si ripetono
    if eq := [k for k in EQ_KEYS if "=" in str(t.get(k, ""))]:
        flag("tag_in_value", eq_keys=";".join(eq))
    # species o genus in un alfabeto non latino (es. genus=череша): con questo errore non si ripetono i check sulla forma.
    # Non per un nome comune che le liste traducono con certezza (genus=береза, species=Сосна обыкновенная): per quello
    # valgono i check sui nomi comuni, che propongono il nome scientifico (common_name_known)
    if nl := [k for k in ("species", "genus") if k not in eq and not_latin(t.get(k)) and not common_name_known(k, t.get(k))]:
        flag("not_latin", nl_keys=";".join(nl))
    # species o genus che non indicano un taxon ("-", ".", Desconocido): come per "=" e l'alfabeto non latino, con
    # questo errore non si ripetono i check sulla forma del nome, né il confronto tra genus e species
    if ph := [k for k in ("species", "genus") if k not in eq and k not in nl and placeholder(t.get(k))]:
        flag("placeholder_value", ph_keys=";".join(ph))
    # species o genus che vogliono dire «ceppo» (genus=Souche): la scheda propone natural=tree_stump su un albero. Per gli
    # altri check il tag vale come un valore senza nome (ph): niente check sulla forma, niente confronto genus/species
    if st := [k for k in ("species", "genus") if k not in eq and k not in nl and k not in ph and stump_word(t.get(k))]:
        flag("stump_taxon", st_keys=";".join(st))
        ph = ph + st
    sp = t.get("species")
    spf = None if "species" in eq or "species" in nl or "species" in ph else sp   # species per i check sulla forma del nome
    # parole di species senza il segno di ibrido scritto a sé (× o x): "x carnea" è una parola sola
    spw = name_words(spf) if spf is not None else []
    # genere seguito dal solo autore ("Tilia L.", "Malus Hybr."): vale come una parola sola
    genus_author = len(spw) == 2 and bool(AUTHOR.match(spw[1])) and not species_unidentified(spf)
    # anche il genere seguito dal solo segno di ibrido scritto "x" o "X" ("Platanus x"): "×" name_words lo toglie già
    one_word = len(spw) == 1 or genus_author or (len(spw) == 2 and spw[1] in HYBRID_SIGNS)
    if one_word:
        # se la parola è un genere della lista wiki (es. species=magnolia), la scheda propone genus=Magnolia
        # se è il nome comune di un genere (species=oak), propone genus=Quercus (sp_common_genus)
        gr = GENUS_REF.get(spw[0].lstrip("×").casefold())
        cg, cg_lang = (None, "") if gr else common_name_genus_lang(spw[0])
        # sp_common_kv: il nome comune spostato in genus:xx (species=Brzoza -> genus:pl=Brzoza), come g_common_kv
        ckv = common_name_kv(t, "genus", cg_lang, spw[0], sp) if cg else None
        # sp_binom: genus seguito dalla parola di species, in qualunque maiuscola, è una specie della lista wiki
        # (genus=Taxus, species=Baccata -> species=Taxus baccata), scritta come nella lista; solo se la parola non è un
        # genere e con un genus di una parola sola (senza ";"). Vale anche l'epiteto seguito dall'autore (genus=Ulmus,
        # species=glabra Huds. -> species=Ulmus glabra, senza l'autore). sp_bin_wd, sp_bin_lt, sp_bin_lc: i tag che
        # mancano per quella specie
        g0 = str(t.get("genus") or "")
        bn = (SPECIES_BIN.get(binomial(f"{genus_words(g0)[0]} {spw[0]}"))
              if not gr and (len(spw) == 1 or genus_author) and ";" not in g0 and len(genus_words(g0)) == 1 else None)
        if bn:
            props.update(species_lang_extras(t, bn, "sp_bin_"))
        # con un genus diverso (genus=Quercus, species=Ilex) non si sa quale dei due sia sbagliato: niente sp_as_genus,
        # che direbbe di usare genus=Ilex; i due generi diversi li segnala genus_mismatch. Con una famiglia o un ordine in
        # genus (genus=Pinaceae, species=Cedrus) sp_as_genus resta: il genere di species prende il posto della famiglia
        g0w = genus_words(g0)
        if (gr and g0w and g0w[0].casefold() != gr[0].lstrip("× ").casefold()
                and not (len(g0w) == 1 and ";" not in g0 and genus_rank(g0w[0]))):
            gr = None
        flag("species", **({"sp_as_genus": gr[0]} if gr else {"sp_binom": bn} if bn else
                           {"sp_common_genus": cg} if cg else {}),
             **({"sp_common_kv": ckv} if ckv and not bn else {}))
    # Una sola correzione per le maiuscole, perché le proposte non si contraddicano: con l'autore la propone
    # species_author (sp_clean già con le maiuscole giuste), altrimenti species_epithet_case, che sistema anche
    # l'iniziale del genere; species_lowercase resta per i nomi che hanno solo l'iniziale minuscola
    no_auth = species_without_author(spf) if spf else None
    ec = species_epithet_case(spf) if spf and not no_auth else None
    # segno di ibrido in fondo al nome ("Platanus acerifolia x"). Con le maiuscole sbagliate vale il nome già corretto
    # (ec): "Platanus Acerifolia x" -> "Platanus × acerifolia" non si ripete, "Salix Alba x" -> "Salix alba x" sì.
    # hyb: il nome della lista proposto, "" se non c'è
    hyb = species_hybrid_end(ec or spf) if spf and not no_auth else None
    # con una sola parola basta l'errore precedente: la correzione è la stessa, minuscola o no
    # il segno di ibrido iniziale scritto "x" non è un'iniziale minuscola; con la proposta del segno di ibrido no,
    # perché il nome della lista ha già la maiuscola
    if len(spw) > 1 and not one_word and spw[0].lstrip("×")[:1].islower() and not no_auth and not ec and not hyb:
        flag("species_lowercase")
    if hyb is not None:
        flag("species_hybrid_end", **({"sp_hyb": hyb} if hyb else {}))
    if g_un := species_unidentified(spf) if spf else None:
        flag("species_unidentified", sp_genus=g_un)
    # valore tagliato a 30 caratteri; non con la specie non identificata, che dice già cosa fare
    # (Chamaecyparis unidentified spe)
    if spf and not g_un and species_truncated(spf):
        flag("species_truncated")
    if ec:                                                        # maiuscole sbagliate nel nome scientifico
        flag("species_epithet_case", sp_sci=ec)
    # anche i nomi comuni con la seconda parola minuscola (species_common_lower: Micocoulier de Provence, Klon jawor);
    # non la specie non identificata scritta per esteso (Quercus Unidentified Species), né i nomi con l'autore, che segnala
    # species_author (Insieme omogeneo di Fagus sylvatica L.)
    elif spf and not g_un and ((common := species_common_name(spf)) is not None
                               or (not no_auth and species_common_lower(spf))):
        # common: "" se non c'è un nome scientifico da proporre, None per i nomi con la seconda parola minuscola
        # senza nome scientifico tra parentesi: se species è il nome comune di un genere (GENUS_NAMES) o un nome con il
        # genere certo (GENUS_OF_NAMES: species=Horse Chestnut -> Aesculus), sp_cn_genus = quel genere
        # Il nome comune di una specie di SPECIES_NAMES (species=American Chestnut -> Castanea dentata): sp_sci = la
        # specie e sp_cn_sp = 1 (la correzione con JOSM la scrive), se genus manca o è il suo genere. sp_cn_kv: il nome
        # comune spostato in species:xx o genus:xx (lingua di SPECIES_NAMES o GENUS_NAMES, non GENUS_OF_NAMES), se manca;
        # sp_cn_wd, sp_cn_lt, sp_cn_lc: species:wikidata, leaf_type e leaf_cycle che mancano per quella specie
        cn_s, cn_lang, cn_form = (None, "", "") if common else common_name_species(spf)
        if cn_s and t.get("genus") and genus_key(t["genus"]) != genus_key(genus_of_species(cn_s)):
            cn_s = None
        if cn_s:
            kv = common_name_kv(t, "species", cn_lang, cn_form, sp)
            flag("species_common_name", sp_sci=cn_s, sp_cn_sp=1, **({"sp_cn_kv": kv} if kv else {}))
            props.update(species_lang_extras(t, cn_s, "sp_cn_"))
        else:
            cn_g = None if common else common_name_genus_full(spf)
            g_lang = common_name_genus_lang(spf)[1] if cn_g and common_name_genus(spf) else ""
            kv = common_name_kv(t, "genus", g_lang, spf.strip(), sp) if cn_g else None
            flag("species_common_name", **({"sp_sci": common} if common else {"sp_cn_genus": cn_g} if cn_g else {}),
                 **({"sp_cn_kv": kv} if kv else {}))
    if no_auth:   # senza proposta se, tolto l'autore, non resta solo il nome ("Insieme omogeneo di Fagus sylvatica L.")
        clean = species_inner_case(no_auth) or no_auth
        flag("species_author", **({} if species_author_uncertain(spf) else {"sp_clean": clean[:1].upper() + clean[1:]}))
    # nessun nome scientifico contiene parentesi; non si ripete se le spiegano già l'autore o il nome comune
    if spf and ("(" in spf or ")" in spf) and not {"species_author", "species_common_name"} & set(issues):
        flag("species_parentheses")
    # genere abbreviato all'iniziale ("P. avium"): sp_full = species con il genere per esteso (expand_genus), il resto
    # com'è; senza, se il genere non si può dire o se c'è l'autore (species_author propone già la sua species)
    if spf and (ab := genus_abbreviated(spf, str(t.get("genus") or "").strip())):
        flag("species_genus_abbr", **({"sp_full": ab[1]} if ab[1] and not no_auth else {}))
    if und := [k for k in ("species", "genus") if "_" in str(t.get(k, "")) and k not in eq]:
        flag("underscore", und_keys=";".join(und))
    # più valori separati da ";" in species o genus: un nodo è un solo albero, con un solo genere e una sola specie
    if mv := [k for k in ("species", "genus") if ";" in str(t.get(k, "")) and k not in eq]:
        flag("multiple_values", mv_keys=";".join(mv))
    typo = species_typo(spf) if spf and SPECIES_BIN else None
    if typo:
        flag("species_typo", sp_sugg=typo)
    # Correzione con JOSM della species: sp_fix = la specie della lista proposta da species_typo, solo se species (tolto
    # l'autore) è genere ed epiteto e basta, così la correzione non perde una cultivar o altro; con l'autore vale anche
    # per species_author, perché le due proposte non si contraddicano (Cupréssus sempervìrens L. -> Cupressus
    # sempervirens). sp_fix_wd, sp_fix_lt, sp_fix_lc: species:wikidata, leaf_type e leaf_cycle che mancano, per la
    # specie corretta (sp_fix o sp_clean): la correzione li aggiunge insieme a species
    # Con il segno di ibrido in fondo (species_hybrid_end) il segno non conta, se la specie proposta è un ibrido:
    # "Prunus yedonensis x" -> "Prunus × yedoensis"
    fix_words = name_words(no_auth or spf) if typo else []
    if typo and hyb is not None and "×" in norm_species(typo).split():
        fix_words = fix_words[:-1]
    if typo and not (no_auth and "sp_clean" not in props) and len(fix_words) == 2:
        props["sp_fix"] = typo
    if fixed := props.get("sp_fix") or props.get("sp_clean"):
        props.update(species_lang_extras(t, fixed, "sp_fix_"))
    lang_tx = {}
    if lang := species_lang_only(t):    # "species:it=Leccio" separati da "\n" (i valori possono contenere ";")
        # sp_lang_genus: righe "species:fr=Tilleul|Tilia" per i nomi di un genere della lista (issue #35), con l'unica
        # specie del genere se c'è: "species:fr=Cognassier|Cydonia|Cydonia oblonga". sp_lang_gx: le stesse righe
        # "species:pl=Dąb|Quercus" quando genus è un altro genere (l'incongruenza si segnala)
        # sp_lang_sp: righe "species:pl=Klon zwyczajny|Acer platanoides" per i nomi di una specie (species_names), con il
        # nome scritto come nella lista se le maiuscole sono diverse: "species:en=bur oak|Quercus macrocarpa|Bur Oak"
        # sp_lang_gk: chiavi species:xx (righe) il cui nome è già in genus:xx; c'è sempre insieme a sp_lang_genus, anche
        # vuoto, così index.html riconosce i dati che hanno il confronto con genus:xx (la correzione con JOSM lo richiede).
        # sp_lang_gkx: righe "species:pl=Dąb|Quercus|genus:pl=Buk" quando genus:xx ha un altro nome
        # sp_lang_sci: righe "species:it=Prunus Pensylvanica|Prunus pensylvanica" per i nomi scientifici di una specie
        # (species_lang_scientific). sp_lang_gof: righe "species:it=Pino bianco|Pinus" per i nomi con un genere certo
        # che non dicono la specie (genus_of_names), se genus manca
        gl, gx, gk, gkx = species_lang_genus(t, lang)
        sl = species_lang_species(t, lang)
        sc = species_lang_scientific(t, lang)
        go = species_lang_genus_of(t, lang)
        # sp_lang_wd, sp_lang_lt, sp_lang_lc: species:wikidata, leaf_type e leaf_cycle che mancano, per la specie
        # proposta (se è una sola): la correzione con JOSM li aggiunge insieme a species
        cand = {s for _, _, s, _ in sl} | {s for _, _, _, s in gl if s} | {s for _, _, s in sc}
        # la specie o il genere che i nomi indicano, se è uno solo e l'albero non ha né species né genus: serve a
        # not_a_tree (species:it=Rosa canina è un arbusto)
        gens = {g for _, _, g, s in gl if not s} | {g for _, _, g in go}
        if not t.get("genus"):
            lang_tx = ({"species": next(iter(cand))} if len(cand) == 1
                       else {"genus": next(iter(gens))} if not cand and len(gens) == 1 else {})
        if len(cand) == 1:
            props.update(species_lang_extras(t, next(iter(cand))))
            # sp_lang_ssp: righe "species:fr=Mirabellier|Prunus domestica subsp. syriaca" per i nomi di una sottospecie
            # (SPECIES_NAME_SSP), se è una sola e taxon:subspecies manca: la correzione con JOSM la aggiunge con species
            ssp = [(k, v, s) for k, v, _, _ in sl
                   if (s := SPECIES_NAME_SSP.get((re.split(r"[-_]", k[8:])[0], v.strip().casefold())))]
            if len({s for _, _, s in ssp}) == 1 and "taxon:subspecies" not in t:
                props["sp_lang_ssp"] = "\n".join(f"{k}={v}|{s}" for k, v, s in ssp)
        flag("species_lang_only", sp_lang="\n".join(f"{k}={v}" for k, v in lang),
             **({"sp_lang_sp": "\n".join(f"{k}={v}|{s}" + (f"|{n}" if n else "") for k, v, s, n in sl)} if sl else {}),
             **({"sp_lang_sci": "\n".join(f"{k}={v}|{s}" for k, v, s in sc)} if sc else {}),
             **({"sp_lang_gof": "\n".join(f"{k}={v}|{g}" for k, v, g in go)} if go else {}),
             **({"sp_lang_genus": "\n".join(f"{k}={v}|{g}" + (f"|{s}" if s else "") for k, v, g, s in gl),
                 "sp_lang_gk": "\n".join(gk)} if gl else {}),
             **({"sp_lang_gx": "\n".join(f"{k}={v}|{g}" for k, v, g in gx)} if gx else {}),
             **({"sp_lang_gkx": "\n".join(f"{k}={v}|{g}|{x}" for k, v, g, x in gkx)} if gkx else {}))
    if tl := taxon_lang_only(t):        # "taxon:en=Oak" separati da "\n" (i valori possono contenere ";")
        # tx_lang_mv: righe "taxon:it=pino|g|Pinus|genus:it=Pino" per i nomi che si possono scrivere in genus:xx,
        # species:xx o taxon:cultivar:xx (taxon_lang_moves; tipo g, s o c); tx_lang_add: "species=…" o "genus=…" da aggiungere con loro.
        # tx_lang_wd, tx_lang_lt, tx_lang_lc: species:wikidata, leaf_type e leaf_cycle che mancano per quella species
        mv, add = taxon_lang_moves(t, tl)
        if add.startswith("species="):
            props.update(species_lang_extras(t, add[8:], "tx_lang_"))
        flag("taxon_lang_only", tx_lang="\n".join(f"{k}={v}" for k, v in tl),
             **({"tx_lang_mv": "\n".join(f"{k}={v}|{kind}|{n}|{nkv}" for k, v, kind, n, nkv in mv)} if mv else {}),
             **({"tx_lang_add": add} if add else {}))
    # nomi in una lingua tutti in maiuscolo (species:ro=PLOP EUROAMERICAN): caps_kv = "chiave=valore" separati da "\n"
    if caps := lang_name_caps(t):
        flag("lang_name_caps", caps_kv="\n".join(f"{k}={v}" for k, v in caps))
    # una pianta che non è un albero, da species, genus o species:wikidata o, senza questi, dalla specie o dal genere
    # indicati da species:xx (lang_tx): nt_sp = il nome della specie o del genere, nt_nat = natural da usare (plant o
    # shrub)
    if nt := not_a_tree(t) or (not_a_tree({"natural": t.get("natural"), **lang_tx}) if lang_tx else None):
        flag("not_a_tree", nt_sp=nt[0], nt_nat=nt[1])
    g = t.get("genus")
    gf = None if "genus" in eq or "genus" in nl or "genus" in ph else g   # genus per i check sulla forma del nome
    gw = genus_words(gf) if gf is not None else None    # senza il segno di ibrido (× Sycoparrotia)
    if gw is not None and len(gw) > 1:
        # g_sp: la specie della lista wiki che genus nomina (genus=Cedrus Libani A. Rich. -> Cedrus libani), se species
        # manca o dice la stessa specie: la correzione con JOSM toglie genus e, se manca, aggiunge species (con
        # species:wikidata, leaf_type e leaf_cycle che mancano: gs_wd, gs_lt, gs_lc). Per i sinonimi il nome della lista
        # (genus=Sorbus intermedia -> Hedlundia intermedia); species con un sinonimo dello stesso nome vale come la stessa
        gsp, sp0 = genus_species(gf), str(sp or "").strip()
        if gsp and sp0 and binomial(list_species_name(SPECIES_BIN.get(binomial(sp0), sp0))) != binomial(gsp):
            gsp = None
        flag("genus", **({"g_sp": gsp} if gsp else {}))
        if gsp and not sp0:
            props.update(species_lang_extras(t, gsp, "gs_"))
    # genus di una parola che è il nome di una famiglia (genus=Cupressaceae) o di un ordine (genus=Arecales): la famiglia
    # va in taxon:family. g_rank: "family" o "order"; g_fam: il nome con l'iniziale maiuscola; g_fam_kv: "taxon:family=…"
    # se taxon:family manca, g_fam_same: 1 se c'è già con lo stesso nome (la correzione con JOSM toglie solo genus).
    # Al posto degli altri errori sulla forma di genus e del confronto con species.
    # g_fam_sp: 1 se species comincia con un genere noto (species=Cedrus, Cedrus deodara): c'è già un taxon più preciso,
    # la famiglia o l'ordine si tolgono senza passare in taxon:family (con species di una parola, la correzione con JOSM
    # mette il genere di species in genus)
    grk = genus_rank(gw[0]) if gw and len(gw) == 1 else None
    if grk:
        tf = str(t.get("taxon:family") or "").strip()
        fam_sp = bool(spf) and ";" not in spf and genus_of_species(spf).lstrip("×").casefold() in KNOWN_GENERA
        flag("genus_family", g_rank=grk[0], g_fam=grk[1],
             **({"g_fam_sp": 1} if fam_sp else {} if grk[0] != "family" else {"g_fam_kv": f"taxon:family={grk[1]}"}
                if not tf else {"g_fam_same": 1} if tf.casefold() == grk[1].casefold() else {}))
    # genus di una parola che non è un genere noto ma il nome comune di un genere (genus=wierzba -> Salix, in polacco):
    # al posto di genus_lowercase, che proporrebbe la maiuscola di un nome che non va bene comunque
    gcn, gcn_lang = (common_name_genus_lang(gw[0]) if gw and len(gw) == 1 and gw[0].casefold() not in KNOWN_GENERA
                     and not grk else (None, ""))
    if gcn and gcn.casefold() == gw[0].casefold():
        gcn = None
    gty = None
    if gcn:
        # g_common_kv: il nome comune spostato in genus:xx con l'iniziale maiuscola (genus=świerk -> genus:pl=Świerk),
        # se la lingua è una sola e genus:xx manca
        gkv = (f"genus:{gcn_lang}={gw[0][:1].upper()}{gw[0][1:]}"
               if gcn_lang and f"genus:{gcn_lang}" not in t and gw[0] == gf.strip() else None)
        flag("genus_common_name", g_common=gcn, **({"g_common_lang": gcn_lang} if gcn_lang else {}),
             **({"g_common_kv": gkv} if gkv else {}))
    # genus scritto male (genus=Sambuscus -> Sambucus), in qualunque maiuscola: al posto di genus_lowercase, perché il
    # genere proposto ha già l'iniziale maiuscola. g_typo: il genere proposto
    elif gty := (genus_typo(gw[0]) if gw and len(gw) == 1 and not grk else None):
        flag("genus_typo", g_typo=gty)
    elif gw and gw[0][:1].islower() and not grk:
        flag("genus_lowercase")
    # un ceppo non ha una chioma (voce 3.9)
    if t.get("natural") == "tree_stump" and str(t.get("diameter_crown") or "").strip():
        flag("stump_crown")
    if "leaf_type" in t and t["leaf_type"] not in LEAF_TYPE:
        flag("leaf_type")
    if "leaf_cycle" in t and t["leaf_cycle"] not in LEAF_CYCLE:
        flag("leaf_cycle")
    # species di una sola parola minuscola (es. species=alba): è un epiteto, non un genere da confrontare
    # (anche dopo il segno di ibrido: "x carnea"). Con più valori in genus o in species (Crataegus;Quercus) non si
    # confronta: il genere di una specie non è quello delle altre. Vale anche la parola maiuscola che non è un genere
    # noto ("Pinea" o "x Sepulcralis" con genus=Quercus o Salix): è l'epiteto scritto maiuscolo, e basta l'errore
    # species (una sola parola). L'autore dopo la parola non conta ("glabra Huds." con genus=Ulmus è un epiteto)
    sp_words = name_words(sp) if sp is not None else []
    if len(sp_words) == 2 and AUTHOR.match(sp_words[1]) and not species_unidentified(sp):
        sp_words = sp_words[:1]
    sp_epithet = len(sp_words) == 1 and (sp_words[0][:1].islower()
                                         or sp_words[0].lstrip("×").casefold() not in KNOWN_GENERA)
    if (g is not None and sp is not None and ";" not in g and ";" not in sp and len(gw := genus_words(g)) == 1
            and not sp_epithet and not nl and not ph and not grk
            and "sp_binom" not in props):   # con sp_binom species è l'epiteto; con genus famiglia o ordine basta genus_family
        sg = genus_of_species(sp).lstrip("×")   # il segno di ibrido non conta, né nel genus né nella species
        # species nome comune di una specie (SPECIES_NAMES: species=Klon zwyczajny, Сосна обыкновенная): il genere di
        # quella specie, non la prima parola (genus=Acer va bene)
        if cn := common_name_species(sp)[0]:
            sg = genus_of_species(cn).lstrip("×")
        # genere abbreviato in species (species_genus_abbr): il genere sciolto, o se non si può dire basta l'iniziale
        if ab := genus_abbreviated(sp, g.strip()):
            sg = ab[1].split()[0] if ab[1] else (gw[0] if gw[0][:1].upper() == ab[0] else sg)
        # con genus nome comune dello stesso genere di species basta genus_common_name, con genus scritto male e il
        # genere di species proposto basta genus_typo (genus=Thuya, species=Thuja plicata)
        if (sg and gw[0].casefold() != sg.casefold() and not (gcn and gcn.casefold() == sg.casefold())
                and not (gty and gty.casefold() == sg.casefold())):
            # correzione (gm_fix): genus non è un genere noto, quello di species sì, e i due nomi differiscono di poco
            # (genus=Styphlonobium con species=Styphnolobium japonicum): un errore di battitura in genus
            gm = (sg[:1].upper() + sg[1:] if sg.casefold() in KNOWN_GENERA and gw[0].casefold() not in KNOWN_GENERA
                  and not gcn and levenshtein(gw[0].casefold(), sg.casefold(), 2) <= 2 else None)
            flag("genus_mismatch", **({"gm_fix": gm} if gm else {}))
    # name=* è il nome comune di una specie o di un genere (name_taxon): senza tag del taxon (name_taxon_missing) o con
    # species/genus di un'altra specie o di un altro genere (name_taxon_mismatch). nm_tx: "species|Quercus pubescens" o
    # "genus|Fagus"; nm_tag: il tag diverso; nm_wd, nm_lt, nm_lc: species:wikidata, leaf_type e leaf_cycle che mancano
    # per la specie da aggiungere (la correzione con JOSM li aggiunge insieme a species)
    # nm_sci: 1 se name è il nome scientifico (non quello comune), per il testo del messaggio
    if (nmt := name_taxon(t)) and nmt[4]:
        props["nm_sci"] = 1
    if nmt and nmt[2] == "missing":
        flag("name_taxon_missing", nm_tx="|".join(nmt[:2]))
        if nmt[0] == "species":
            props.update(species_lang_extras(t, nmt[1], "nm_"))
    elif nmt and nmt[2] == "mismatch":
        flag("name_taxon_mismatch", nm_tx="|".join(nmt[:2]), nm_tag=nmt[3])
    # species:xx è il nome comune di un'altra specie o di un altro genere di species=* (species_lang_conflict):
    # sl_mm = righe "species:pl=Dąb|Quercus" separate da "\n" (index.html divide all'ultimo «|»)
    if slc := species_lang_conflict(t):
        flag("species_lang_mismatch", sl_mm="\n".join(f"{k}={v}|{x}" for k, v, x in slc))
    # taxon=* indica un'altra specie o un altro genere di species=* o genus=* (tx_tag: quale dei due)
    if txc := taxon_conflict(t):
        flag("taxon_mismatch", tx_tag=txc)
    # name:botanical=* è deprecato sulla wiki: il nome va in species o genus. nb: il valore (name:botanical non è tra le
    # proprietà della feature); nb_tx: "species|nome", "genus|nome" o "species|valore|b" come hint_tx (botanical_precise),
    # o "species|nome|c" se name:botanical è il nome comune della specie (botanical_common),
    # se il tag si può dire; nb_wd, nb_lt, nb_lc: species:wikidata, leaf_type e leaf_cycle che mancano per quella species
    if nb := botanical_value(t):
        bp = botanical_precise(t)
        if bp and bp[0] == "species" and not str(t.get("species") or "").strip():
            props.update(species_lang_extras(t, bp[1], "nb_"))
        # nome comune (bp[2] "c"): la correzione lo sposta in species:xx, se manca (nb_lang: "species:ja=イチイガシ")
        if bp and bp[2:] == ("c",) and (nl := botanical_lang(t, nb)):
            props["nb_lang"] = nl
        # species o genus indicano un'altra specie o genere (nb_mis: "nome|tag"): il messaggio lo dice
        if not bp and (bc := botanical_conflict(t)):
            props["nb_mis"] = bc
        flag("name_botanical", nb=nb, **({"nb_tx": "|".join(bp)} if bp else {}))
    list_issues, list_props = species_list_mismatches(t)
    nt = not_taxon_tags(t)
    wdel = wikidata_deleted(t)
    if (any(k == "species:wikidata" for k, _ in nt + wdel) and "wikidata_mismatch" in list_issues):
        # stesso tag: basta l'errore più preciso (non è un taxon, elemento cancellato)
        list_issues.remove("wikidata_mismatch")
        for k in ("sp_wd", "exp_wd", "exp_sp"):
            list_props.pop(k, None)
    issues.extend(list_issues)
    props.update(list_props)
    if nt:
        flag("wikidata_not_taxon", nt_tags=";".join(f"{k}={q}" for k, q in nt))
    if tx := taxon_wikidata(t):
        flag("wikidata_is_taxon", tx_wd=";".join(tx))
    # QID reindirizzati (wd_redir: "chiave=QID:destinazione;…"; wd_redir_fix: righe "chiave|valore|valore nuovo"
    # separate da "\n", per la correzione con JOSM: molte di queste chiavi non sono tra le proprietà) e cancellati
    # (wd_del: "chiave=QID;…"). Gli altri check su questi tag usano già i dati dell'elemento di destinazione
    if rd := wikidata_redirects(t):
        flag("wikidata_redirect", wd_redir=";".join(f"{k}={q}:{to}" for k, q, to in rd),
             wd_redir_fix="\n".join("|".join(x) for x in redirect_fixes(t)))
    if wdel:
        flag("wikidata_deleted", wd_del=";".join(f"{k}={q}" for k, q in wdel))
    if we := wikidata_ended(t):   # wd_end: "QID:anno;…" (anno vuoto se sconosciuto)
        flag("wikidata_ended", wd_end=";".join(f"{q}:{y}" for q, y in we))
    # dati di Wikidata (cache di update_wikidata_cache): valori "chiave=QID:valore" separati da ";"
    if rk := wikidata_rank_problems(t):
        # wd_rank_g: con un solo species:wikidata di rango genere, genus:wikidata assente e genus assente o lo stesso,
        # il nome del genere su Wikidata: la correzione sposta il QID in genus:wikidata (e aggiunge genus se manca)
        gq = [(q, taxon_names(q)) for k, q, r in rk if k == "species:wikidata" and r == "Q34740"]
        g0 = genus_key(t.get("genus") or "")
        rg = (gq[0][1][0] if len(gq) == 1 and len(qids(t, "species:wikidata")) == 1 and gq[0][1]
              and "genus:wikidata" not in t and (not g0 or g0 == genus_key(gq[0][1][0])) else None)
        flag("wikidata_rank", wd_rank=";".join(f"{k}={q}:{r}" for k, q, r in rk), **({"wd_rank_g": rg} if rg else {}))
    if nm := wikidata_name_problems(t, "wikidata_mismatch" in list_issues):
        flag("wikidata_name_mismatch", wd_name=";".join(f"{k}={q}:{n}" for k, q, n in nm))
    if ts := wikidata_tree_species(t):
        # wd_tree_osm: la specie indicata dai tag dell'albero, per il messaggio
        flag("wikidata_tree_species", wd_tree_sp=";".join(f"{q}:{n}" for q, n, _ in ts), wd_tree_osm=ts[0][2])
    if far := wikidata_far(t, pos):     # "QID:km;…"
        flag("wikidata_far", wd_far=";".join(f"{q}:{km}" for q, km in far))
    if wpf := wikidata_photo_far(t, pos):   # righe "QID|metri|tipo|File:…" separate da "\n"
        flag("wikidata_photo_far", wd_ph_far="\n".join(f"{q}|{m}|{k}|{f}" for q, f, m, k in wpf))
    # elementi-albero di Wikidata che indicano questo nodo con P11693 «OpenStreetMap node ID»: wd_osm "QID;…". Senza
    # correzione con JOSM: i dati di Wikidata non si copiano su OSM senza verificarne lo stato legale (wiki di OSM)
    # e elementi di wikidata=* che con P11693 indicano altri nodi: wd_on righe "QID|nodo;…"
    nb, back = wikidata_node_links(t, osm_id)
    if back:
        flag("wikidata_links_node", wd_osm=";".join(back))
    if on := [(q, ns) for q, ns in nb if ns]:
        flag("wikidata_other_node", wd_on="\n".join(f"{q}|{';'.join(ns)}" for q, ns in on))
    # codici di ref:masaf che hanno un elemento su Wikidata non in wikidata=*: wd_masaf righe "codice|QID;…"
    if wm := wikidata_masaf(t):
        flag("wikidata_masaf", wd_masaf="\n".join(f"{c}|{';'.join(qs)}" for c, qs in wm))
    if bad := bad_numeric_tags(t):
        flag("number_invalid", bad_num=";".join(bad))
    if bad := bad_link_tags(t):
        flag("link_format", bad_links=";".join(bad))
        if "image" in bad and (imf := commons_query_fix(t)):   # img_fix: l'indirizzo di Commons senza i parametri
            props["img_fix"] = imf
        if "wikimedia_commons" in bad and (wf := commons_fix(t)):   # wc_fix: il valore con i titoli di Commons
            props["wc_fix"] = wf
    if bl := broken_links(t):           # righe "chiave=valore (stato)" separate da "\n" (i valori possono contenere ";")
        flag("broken_link", bad_url="\n".join(f"{k}={v} ({s})" for k, v, s in bl))
    # osservazioni di iNaturalist con il solo numero di questo nodo nel campo INAT_FIELD, non il link (inat_field_search)
    if osm_id is not None and (bare := INAT.get("bare", {}).get(str(osm_id))):
        flag("inat_field_number", inat_num=";".join(map(str, bare)))
    # confronto con le osservazioni di iNaturalist dell'albero (inat_checks: inat_species, inat_far, inat_missing,
    # inat_other_node, inat_sex)
    for code, p in inat_checks(t, pos, osm_id):
        flag(code, **p)
    # website=* o url=* con una voce di Wikipedia: wpw "chiave|lingua:Titolo"; wpw_wp il valore di wikipedia=*, se
    # c'è (non è tra le proprietà della feature); wpw_same se è la stessa voce (la correzione con JOSM toglie la chiave)
    if wpw := website_wikipedia(t):
        wp = str(t.get("wikipedia") or "").strip()
        flag("website_wikipedia", wpw="|".join(wpw), **({"wpw_wp": wp} if wp else {}),
             **({"wpw_same": 1} if wp and wp_key(wp) == wp_key(wpw[1]) else {}))
    if cf := commons_far(t, pos):       # righe "metri|tipo|File:…" separate da "\n" (i nomi possono contenere ";")
        flag("commons_far", cm_far="\n".join(f"{m}|{k}|{f}" for f, m, k in cf))
    # un solo check per tutte le fonti monumentali, anche la tutela su Wikidata (P1435, wd_her_*): chiedono tutte
    # la stessa correzione. Mai sui ceppi (natural=tree_stump), qualunque sia la fonte
    is_stump = t.get("natural") == "tree_stump"
    hr = [] if is_stump else wikidata_heritage(t)
    src = monument_sources(t)
    den_src = [] if is_stump else src
    # monument=tree (anche tra più valori) è una fonte anche da solo: per il resto del tool vale come
    # denotation=natural_monument (is_natural_monument, issue #95), ma l'errore resta finché manca il tag
    if not is_stump and "tree" in [x.strip() for x in str(t.get("monument", "")).split(";")]:
        den_src = [*den_src, "monument=tree"]
    if (den_src or hr) and "natural_monument" not in [x.strip() for x in t.get("denotation", "").split(";")]:
        flag("monument_denotation", mon_src=";".join(den_src))
        if hr:
            q, (label_it, label_en) = hr[0]
            props.update(wd_her_q=q, wd_her_it=label_it, wd_her_en=label_en)
    # albero monumentale (natural_monument, una fonte monumentale o membro di un insieme omogeneo MASAF) molto piccolo,
    # non in whitelist (issue #34). Non si ripete la misura che un check sul rapporto altezza/circonferenza dà già per
    # sbagliata: la circonferenza se l'albero è troppo slanciato, l'altezza se è troppo tozzo. sm_keys: misure sotto la
    # soglia, separate da ";". Essere membro di un insieme omogeneo non è una fonte di monument_denotation (MASAF_GROUPS)
    if ((src or masaf_member(osm_id) or is_natural_monument(t))
            and t.get("natural") != "tree_stump" and osm_id not in SMALL_MON_WHITELIST):
        sm = []
        if h is not None and 0 < h < SMALL_MON_HEIGHT and "too_stocky" not in issues:
            sm.append("height")
        if c is not None and 0 < c < SMALL_MON_CIRC and not {"too_slender", "too_slender_species"} & set(issues):
            sm.append("circumference")
        if sm:
            flag("small_monument", sm_keys=";".join(sm), **({"sm_circ": round(c, 3)} if "circumference" in sm else {}))
    if den := denotation_problems(t):   # valori, motivi e usi, nello stesso ordine
        flag("denotation_value", den_bad=";".join(v for v, _, _ in den), den_why=";".join(w for _, w, _ in den),
             den_n=";".join(str(n) for _, _, n in den))
    if acc := access_problems(t):       # come denotation_value
        flag("access_value", acc_bad=";".join(v for v, _, _ in acc), acc_why=";".join(w for _, w, _ in acc),
             acc_n=";".join(str(n) for _, _, n in acc))
    # access=* dell'albero aperto a tutti e quello dell'area che lo contiene chiuso, o il contrario (access_conflict):
    # ar_el l'area, ar_k la chiave che vale (foot se l'area ce l'ha, altrimenti access), ar_v il suo valore
    if (own := access_class(t.get("access"))) and (ar := area_access(osm_id)) and access_class(ar[2]) not in (None, own):
        flag("access_conflict", ar_el=ar[0], ar_k=ar[1], ar_v=ar[2])
    if bad := masaf_criteria_bad(t):    # parti separate da "," come nel tag (non possono contenerne)
        flag("masaf_criteria", masaf_bad=",".join(bad))
    if rm := masaf_removed(t):          # righe "codice|motivo|decreto" separate da "\n"
        flag("masaf_removed", masaf_rm="\n".join(f"{c}|{r}|{d}" for c, r, d in rm))
    if unk := masaf_unknown(t):         # codici separati da ";"
        flag("masaf_unknown", masaf_unk=";".join(unk))
    # start_date e planted_date (issue #81), con le stesse forme. sd_bad: righe "chiave|motivo" separate da ";"
    # (motivo: invalid o future, start_date_problem). Con le due date leggibili e scritte in modo diverso: date_mismatch.
    # Nello stesso check check_date, survey:date, source:date e check_date:<misura> (survey_date_problem): non sono in KEEP, il valore
    # va nella proprietà con il nome della chiave solo quando è segnalato (le date valide delle misure sono in md_<misura>)
    sv_bad = [(k, why) for k in SURVEY_DATE_KEYS if k in t and (why := survey_date_problem(t[k]))]
    sd_bad = [(k, why) for k in DATE_KEYS if k in t and k not in eq and (why := start_date_problem(t[k]))]
    if sd_bad or sv_bad:
        flag("start_date_invalid", sd_bad=";".join(f"{k}|{w}" for k, w in sd_bad + sv_bad),
             **{k: t[k] for k, _ in sv_bad})
    if (not sd_bad and all(k in t and k not in eq for k in DATE_KEYS)
          and " ".join(t["start_date"].split()) != " ".join(t["planted_date"].split())):
        flag("date_mismatch")
    # misure troppo grandi per la data (dopo i check sulle misure, che decidono quali misure confrontare)
    if not sd_bad and (ys := young_size(t, issues)):
        flag("date_too_recent", **ys)
    # voce di wikipedia=* (wp_v) il cui elemento Wikidata (wp_tx) è un taxon; wp_genus: è di rango genere (Q34740), la
    # voce va in genus:wikipedia e non in species:wikipedia
    if wpt := wikipedia_taxon(t):
        flag("wikipedia_is_taxon", wp_tx=wpt, wp_v=t["wikipedia"],
             **({"wp_genus": 1} if "Q34740" in WD_TAXA.get(wpt, {}).get("ranks", []) else {}))
    if ro := register_out_of_country(t):   # "tag|nazione;…" (tag: "ref:masaf" o "heritage:operator=anf")
        flag("register_country", reg_out=";".join(f"{k}|{cc}" for k, cc in ro))
    if undoc := undocumented_tags(t):  # i tag non sono in KEEP: il valore va nella proprietà tag_<chiave>
        flag("undocumented_tag", **{"tag_" + k: v for k, v in undoc})
    if kt := key_typos(t):              # righe "chiave|chiave nota|valore" separate da "\n" (il valore può contenere "|")
        flag("key_typo", kt_keys="\n".join(f"{k}|{kn}|{v}" for k, kn, v in kt))
    if fx := keys_named(t, "fixme"):    # fixme=* (anche FIXME): righe "chiave=valore" separate da "\n" (issue #85)
        flag("fixme", fixme_kv="\n".join(f"{k}={v}" for k, v in fx))
    # nodo dentro un edificio, lontano dal muro (in_building, «Dentro un edificio»), senza covered=*, indoor=* o
    # location=*. ib_el: l'edificio ("way/…" o "relation/…"), ib_bt: il suo building=*, ib_m: metri dal muro
    if (t.get("natural") == "tree" and not {"covered", "indoor", "location"} & t.keys()
            and (ib := in_building(osm_id, pos))):
        flag("in_building", ib_el=ib[0], ib_bt=ib[1], ib_m=ib[2])
    return issues, props


KEEP = ["name", "species", "genus", "taxon", "taxon:subspecies", "taxon:variety", "variety", "taxon:cultivar", "cultivar",
        # elemento Wikidata della varietà e della cultivar: le righe della scheda portano lì (cardRowIvLink in index.html)
        "taxon:variety:wikidata", "taxon:cultivar:wikidata",
        "denotation", "leaf_type", "leaf_cycle", "circumference", "height",
        "diameter_crown", "image", "wikimedia_commons", "wikidata", "start_date", "planted_date",
        "ref:masaf", "masaf:criteria", "ref:rami", "website", "url", "diameter", *FOTOSHI_KEYS, "ref:zapis", "sacred_tree", "religion", "multi_stemmed",
        "heritage:operator", "ref:icnf", "ref:CRFOP", "ref:gid", "ref:usop", "sex",
        # Tree Register of Britain and Ireland e champion trees: riga ★ nella scheda (recognitions in index.html).
        # ref:trobi non è sulla wiki ma ha circa 50 usi: vale come ref:TROBI
        "ref:TROBI", "ref:trobi", "division:champion", "champion:territory", "champion:category", "champion:date",
        "ref",   # ref: tra parentesi dopo il titolo della scheda (issue #89)
        # monument=tree vale come denotation=natural_monument (is_natural_monument, isMon in index.html); schede di
        # baumkunde.de e mbreg.de e osservazioni di iNaturalist: righe con il link nella scheda (issue #95)
        "monument", "ref:baumkunde", "ref:mbreg", "ref:inaturalist.org",
        "access"]   # riga «Accesso» della scheda (issue #114)

# Alberi da frutto (rendering: puntini colorati sulla chioma, issue #3): mele, noci, limoni e arance. Solo specie
# coltivate per i frutti, non i generi interi (molti Malus e Prunus sono ornamentali). Colore del frutto per specie.
# Il confronto è su genere ed epiteto (binomial): valgono anche autore, cultivar e la forma con × (Citrus × limon).
# Per ogni specie: colore e mesi in cui l'albero è carico di frutti nell'emisfero nord (issue #4; nell'emisfero sud
# index.html li sposta di 6 mesi); None = tutto l'anno. Valori indicativi per clima temperato o mediterraneo.
FRUIT_SPECIES = {"Malus domestica": ("#d63a2f", [8, 9, 10]),             # mela, rossa
                 "Juglans regia": ("#b8d63a", [7, 8, 9, 10]),            # noce, verde come il mallo (bordo in index.html)
                 "Citrus limon": ("#f5d90a", None),                      # limone, giallo: frutti quasi tutto l'anno
                 "Citrus sinensis": ("#f28a00", [11, 12, 1, 2, 3, 4]),   # arancia, arancione: matura in inverno
                 "Citrus × aurantium": ("#f28a00", [11, 12, 1, 2, 3]),   # arancia amara (alberi dei viali), arancione
                 "Olea europaea": ("#4a2850", [10, 11, 12]),             # oliva, viola scuro
                 "Diospyros kaki": ("#e8601c", [10, 11, 12])}            # cachi, arancio rossastro (anche senza foglie)
FRUIT_BY_NAME = {}   # riempito alla prima chiamata, con genere ed epiteto normalizzati (binomial)


def fruit_info(t):
    """(colore, mesi) dei frutti da disegnare, dalla specie (FRUIT_SPECIES); None se l'albero non è da frutto."""
    if not FRUIT_BY_NAME:
        FRUIT_BY_NAME.update({binomial(k): v for k, v in FRUIT_SPECIES.items()})
    sp = t.get("species") or ""
    return FRUIT_BY_NAME.get(binomial(sp)) if ";" not in sp else None


# Alberi con fiori vistosi (rendering: fiorellini a 5 petali sulla chioma, issue #53). Solo queste specie hanno i fiori;
# flower:colour dell'albero (valore valido) cambia solo il colore. Per ogni specie: colore e mesi di fioritura
# nell'emisfero nord (index.html li sposta di 6 mesi a sud), valori indicativi per clima temperato o mediterraneo.
FLOWER_SPECIES = {"Acacia dealbata": ("#fce13a", [2, 3]),              # mimosa, giallo
                  "Prunus cerasifera": ("#d494b9", [2, 3]),            # mirabolano, rosa
                  "Prunus dulcis": ("#f7e1e6", [2, 3]),                # mandorlo, bianco rosato
                  "Prunus avium": ("#fbfaf5", [3, 4]),                 # ciliegio, bianco
                  "Prunus persica": ("#f08db0", [3, 4]),               # pesco, rosa
                  "Pyrus calleryana": ("#fbfaf5", [3, 4]),             # pero da fiore, bianco
                  "Cercis siliquastrum": ("#c2307a", [3, 4]),          # albero di Giuda, magenta
                  "Magnolia × soulangeana": ("#e6b8c8", [3, 4]),       # magnolia, rosa chiaro
                  "Prunus serrulata": ("#f4b6c8", [4]),                # ciliegio giapponese, rosa
                  "Aesculus hippocastanum": ("#f8f0e7", [4, 5]),       # ippocastano, bianco
                  "Malus domestica": ("#f5dde3", [4, 5]),              # melo, bianco rosato
                  "Paulownia tomentosa": ("#b39cd0", [4, 5]),          # paulonia, lilla
                  "Embothrium coccineum": ("#fe2214", [4, 5, 6]),      # notro, rosso
                  "Aesculus × carnea": ("#d9536b", [5]),               # ippocastano rosso, rosa-rosso
                  "Robinia pseudoacacia": ("#fdfcf8", [5]),            # robinia, bianco
                  "Melia azedarach": ("#a47fc5", [5]),                 # albero dei rosari, lilla
                  "Jacaranda mimosifolia": ("#8073b5", [5, 6]),        # jacaranda, viola
                  "Magnolia grandiflora": ("#fbf8ee", [5, 6, 7]),      # magnolia sempreverde, bianco
                  "Catalpa bignonioides": ("#fbfdfc", [6, 7]),         # catalpa, bianco
                  "Koelreuteria paniculata": ("#f2c80f", [6, 7]),      # koelreuteria, giallo
                  "Albizia julibrissin": ("#f06fa8", [6, 7, 8]),       # gaggia di Costantinopoli, rosa
                  "Lagerstroemia indica": ("#f1619e", [7, 8, 9])}      # lagerstroemia, rosa
FLOWER_BY_NAME = {}   # riempito alla prima chiamata, come FRUIT_BY_NAME
# flower:colour: esadecimale (#rgb o #rrggbb) o un nome di colore CSS; questi i nomi riconosciuti
CSS_COLOURS = {"white": "#ffffff", "black": "#000000", "gray": "#808080", "grey": "#808080", "silver": "#c0c0c0",
               "maroon": "#800000", "red": "#ff0000", "olive": "#808000", "yellow": "#ffff00", "green": "#008000",
               "lime": "#00ff00", "teal": "#008080", "aqua": "#00ffff", "cyan": "#00ffff", "navy": "#000080",
               "blue": "#0000ff", "purple": "#800080", "fuchsia": "#ff00ff", "magenta": "#ff00ff", "pink": "#ffc0cb",
               "orange": "#ffa500", "violet": "#ee82ee", "gold": "#ffd700", "ivory": "#fffff0", "lavender": "#e6e6fa",
               "crimson": "#dc143c", "salmon": "#fa8072", "orchid": "#da70d6", "plum": "#dda0dd", "beige": "#f5f5dc"}


def flower_colour(v):
    """Colore #rrggbb da un valore di flower:colour, o None se non è un colore valido."""
    v = (v or "").strip().lower()
    if re.fullmatch(r"#[0-9a-f]{6}", v):
        return v
    if re.fullmatch(r"#[0-9a-f]{3}", v):
        return "#" + "".join(c * 2 for c in v[1:])
    return CSS_COLOURS.get(v)


def flower_info(t):
    """(colore, mesi) dei fiori da disegnare, da FLOWER_SPECIES; None se la specie non è nella tabella."""
    if not FLOWER_BY_NAME:
        FLOWER_BY_NAME.update({binomial(k): v for k, v in FLOWER_SPECIES.items()})
    sp = t.get("species") or ""
    fi = FLOWER_BY_NAME.get(binomial(sp)) if ";" not in sp else None
    if fi and (c := flower_colour(t.get("flower:colour"))):
        fi = (c, fi[1])
    return fi


def stem_radii(t, trunk_r):
    """Raggi (m) dei tronchi di un albero con multi_stemmed=*, oppure None. yes (o un valore non numerico) = 2 tronchi,
    un intero = quel numero di tronchi (dividendo l'area del tronco), più valori con ";" o decimali = circonferenze dei
    singoli tronchi. Senza un tronco da disegnare (né circonferenze), None."""
    v = str(t.get("multi_stemmed", "")).strip().lower()
    if not v or v == "no":
        return None
    parts = [x.strip() for x in v.split(";") if x.strip()]
    nums = [num(x) for x in parts]
    if len(parts) > 1 or (len(parts) == 1 and nums[0] is not None and not parts[0].isdigit()):
        circs = [x for x in nums if x and x > 0]
        return [c / (2 * math.pi) for c in circs] if len(circs) > 1 else None
    n = int(parts[0]) if len(parts) == 1 and parts[0].isdigit() and 2 <= int(parts[0]) <= 12 else 2
    return [trunk_r / math.sqrt(n)] * n if trunk_r else None


def is_sacred(t):
    """Albero sacro: zapis serbo (ref:zapis=*), place_of_worship=sacred_tree o la sua sottocategoria sacred_tree=*
    (es. sacred_tree=rag_tree, i rag tree di Irlanda e Scozia), goshinboku giapponese (religion=shinto,
    https://wiki.openstreetmap.org/wiki/Tag:religion%3Dshinto)."""
    return ("ref:zapis" in t or t.get("place_of_worship") == "sacred_tree" or t.get("sacred_tree", "no") != "no"
            or t.get("religion") == "shinto")


def sizes(t):
    """Diametro chioma (solo se il tag c'è) e circonferenza per il rendering. Se manca la circonferenza
    (anche da diameter), la stima da height o da diameter_crown con i rapporti della specie
    (height_circ_ratio = altezza/circonferenza, crown_circ_ratio = diametro chioma/circonferenza) o,
    se la specie non ne ha, con quelli di "_default" in species_limits.json: per l'altezza prima il rapporto
    della fascia d'altezza (band_ratio, issue #39), poi quello generale. Alcune specie hanno fasce d'altezza
    proprie, o le fasce generali prima del rapporto unico (height_ratios, issue #42). Se un rapporto dà una
    circonferenza impossibile si passa al successivo. Le stime servono solo al rendering.
    """
    lim = species_limit(t) or {}
    h, c, cd = tree_height(t), circ_value(t)[0], num(t.get("diameter_crown"))
    max_c, max_h = lim.get("circumference", MAX_CIRCUMFERENCE), lim.get("height", MAX_HEIGHT)
    rh = height_ratios(lim, h)
    rc = [r for r in (lim.get("crown_circ_ratio"), DEFAULT_RATIOS.get("crown_circ_ratio")) if r]

    circ, circ_est = (c, False) if c and c > 0 else (None, False)
    if circ is None:
        est = None
        if h and 0 < h <= max_h:
            est = next((h / r for r in rh if h / r <= max_c), None)
        if est is None and cd and cd > 0:
            est = next((cd / r for r in rc if cd / r <= max_c), None)
        if est:
            circ, circ_est = est, True

    crown = cd if cd and cd > 0 else None   # la chioma non si stima: le stime provate risultavano troppo grandi
    return crown, circ, circ_est


def bare_feature(el, natural):
    """Feature di un albero (o ceppo) che ha il solo tag natural: nessun errore, nessun consiglio, chioma di ripiego
    (ricavata dal sito, quindi senza "cr"; per il ceppo la X di default). Le stesse proprietà, nello stesso ordine, che darebbe il percorso completo di
    to_feature: lo verifica test_checks.py (feature_failures). Se un nuovo check o consiglio vale anche per un albero
    senza altri tag, quel confronto fallisce e questa funzione va aggiornata."""
    p = {"id": el["id"]}
    if ts := el.get("timestamp"):
        p["ts"] = ts[:10]
    if natural == "tree_stump":
        p["stump"], p["sr"], p["sr_est"] = 1, DEFAULT_STUMP_R, True
    p["issues"] = "|"
    return {"type": "Feature", "properties": p,
            "geometry": {"type": "Point", "coordinates": [round(el["lon"], 7), round(el["lat"], 7)]}}


# Riga «Fonti» della scheda: source:<chiave> delle righe della scheda (ROW_KEYS di index.html) -> src_<riga>. Le righe
# di sottospecie, varietà e cultivar (iv_ssp, iv_var, iv_cv) prendono la fonte del primo tag che c'è
SOURCE_ROWS = {k: (k,) for k in ("species", "genus", "taxon", "denotation", "leaf_type", "leaf_cycle", "circumference",
                                 "diameter", "multi_stemmed", "height", "diameter_crown", "start_date", "planted_date")}
SOURCE_ROWS.update({"iv_ssp": ("taxon:subspecies",), "iv_var": ("taxon:variety", "variety"),
                    "iv_cv": ("taxon:cultivar", "cultivar")})


def source_props(t):
    """src_<riga>: source:<chiave> delle righe della scheda; src: source=* senza il valore che è già nel consiglio
    sull'import (import_source, hint_imp_u e hint_imp_d), con i valori separati da ";"."""
    out = {}
    for row, keys in SOURCE_ROWS.items():
        for k in keys:
            if k in t and (v := str(t.get(f"source:{k}", "")).strip()):
                out[f"src_{row}"] = v
                break
    imp = import_source(t)
    skip = source_key(imp[1]) if imp and imp[3] == "source" else None
    if vals := [v.strip() for v in str(t.get("source", "")).split(";") if v.strip() and source_key(v) != skip]:
        out["src"] = ";".join(vals)
    return out


def to_feature(el, fast=True):
    """Feature GeoJSON di un albero. fast=False salta l'uscita rapida degli alberi con il solo tag natural (serve a
    test_checks.py per confrontare i due percorsi)."""
    t = el.get("tags", {})
    # uscita rapida: più di metà degli alberi ha il solo tag natural, e il risultato non dipende da altro che da id,
    # data e posizione. Non per i membri di un insieme omogeneo MASAF (mg, chioma dei monumentali); i ceppi membri
    # invece non cambiano. Nemmeno per gli alberi dentro un edificio (in_building) o in un'area con access=* (riga
    # «Accesso» della scheda), che hanno un errore o proprietà in più, né per quelli collegati da un'osservazione di
    # iNaturalist con il campo (inat_x, foto, check e consigli hint_inat_*: prima del 06/12/2026 un albero con il
    # solo natural=tree non aveva il consiglio sulla specie di iNaturalist), né per quelli con una foto di Panoramax
    # annotata sul nodo (pano_a)
    if (fast and len(t) == 1 and (nat := t.get("natural")) in ("tree", "tree_stump")
            and (nat == "tree_stump" or not MASAF_GROUPS.get(el["id"]))
            and el["id"] not in IN_BUILDING and el["id"] not in AREA_ACCESS
            and str(el["id"]) not in (INAT.get("osm") or {}) and el["id"] not in PANO_NODE):
        return bare_feature(el, nat)
    p = {k: t[k] for k in KEEP if k in t}
    # albero su un tetto o una terrazza (min_height_m): "height" è l'altezza dell'albero, che il sito usa per disegno,
    # primati e confronti; h_tag e min_height sono i tag com'erano, per la riga «Altezza» della scheda
    if (mh := min_height_m(t)) is not None:
        p["height"], p["h_tag"], p["min_height"] = f"{tree_height(t):.10g}", t["height"], t["min_height"]
    p["id"] = el["id"]
    if ts := el.get("timestamp"):   # giorno dell'ultima modifica del nodo (AAAA-MM-GG): voce «modificati di recente» del menu errori
        p["ts"] = ts[:10]
    # md_<misura>: check_date:<misura> valida (measure_dates, issue #99), per l'età della misura (al posto di ts) e la scheda
    p.update({f"md_{k}": v for k, v in measure_dates(t).items()})
    p.update(source_props(t))
    if (sp := t.get("species")) and (gn := GROUP_NAME.get(norm_species(sp))) and sp != gn:
        p["sp_key"] = gn   # la stessa specie con un altro nome: il sito la conta e la filtra con gli altri
    if is_sacred(t):   # contorno azzurro sulla mappa
        p["sacred"] = 1
    pano = panoramax_ids(t)
    if pano:
        p["panoramax"] = ";".join(pano)
    # foto di Panoramax annotate sul nodo e non nei tag (update_panoramax_osm): per la scheda valgono come quelle dei tag;
    # pano_a e non panoramax, che ha solo le foto dei tag (panoramax=* e le chiavi numerate)
    if ann := panoramax_photo_ids(t, el["id"])[len(pano):]:
        p["pano_a"] = ";".join(ann)
    # foto a 360° (issue #138): per la scheda vengono dopo tutte le altre foto (imageInfo in index.html)
    if s := [i for i in pano + ann if panoramax_360(i)]:
        p["pano360"] = ";".join(s)
    # più foto non a 360°: i giorni di scatto, nell'ordine di panoramax e poi pano_a (vuoto se non si conosce). La scheda
    # sceglie la foto più vicina alla stagione in corso (panoPick in index.html); tra i tropici resta l'ordine dei tag
    if len(pano + ann) - len(s) > 1 and abs(el["lat"]) >= TROPIC_LAT and any(days := [panoramax_day(i)[:10] for i in pano + ann]):
        p["pano_d"] = ";".join(days)
    if t.get("natural") == "tree_stump":
        # ceppo: una X grande quanto la circonferenza (se manca, raggio di default e X più chiara)
        c, from_d = circ_value(t)
        p["stump"] = 1
        if c and c > 0:
            p["sr"] = round(c / (2 * math.pi), 3)
            if from_d:
                p["diam_used"] = True
        else:
            p["sr"], p["sr_est"] = DEFAULT_STUMP_R, True
    else:
        # membro di un insieme omogeneo MASAF (MASAF_GROUPS): le relazioni, per la scheda; vale come monumentale
        if grp := MASAF_GROUPS.get(el["id"]):
            p["mg"] = "\n".join(grp)
        crown, circ, circ_est = sizes(t)
        # chioma: "cr" solo con diameter_crown; senza, il raggio di ripiego lo ricava il sito (fallbackCrown in
        # index.html: dipende da id, specie, data e denotation; i membri di un insieme omogeneo hanno quello dei monumentali)
        if crown:
            p["cr"] = round(crown / 2, 2)
        c, from_d = circ_value(t)
        if from_d and c:
            p["diam_used"] = True
        if circ:  # il tronco si disegna solo se c'è una circonferenza (reale o stimata)
            p["tr"] = round(circ / (2 * math.pi), 3)
            if circ_est:
                p["tr_est"] = True
        # decorazioni disegnate da zoom 16 (index.html): tronchi multipli, edera, frutti
        if stems := stem_radii(t, p.get("tr")):
            p["stems"] = ";".join(f"{r:.3f}" for r in stems)
        if t.get("ivyclad") == "yes":
            p["ivy"] = 1
        if t.get("xmas:feature") == "tree":   # albero di Natale: lucine e stella dall'8 dicembre al 6 gennaio (#7)
            p["xmas"] = 1
        if fi := fruit_info(t):   # fruit: colore; fm: mesi della stagione (emisfero nord), assente = tutto l'anno
            p["fruit"] = fi[0]
            if fi[1]:
                p["fm"] = ",".join(map(str, fi[1]))
        if fl := flower_info(t):   # flw: colore dei fiori; flm: mesi della fioritura (emisfero nord)
            p["flw"], p["flm"] = fl[0], ",".join(map(str, fl[1]))
        # leaf_type e leaf_cycle mancanti o non validi: stimati dalle liste (forma e colore della chioma); senza
        # species né genus, da taxon (leaf_tags)
        # Le palme riconosciute da is_palm hanno lt=palm anche con un leaf_type valido diverso (broadleaved,
        # needleleaved): il sito disegna lt prima di leaf_type (#55). leafless resta com'è
        lt_t = leaf_tags(t)
        if t.get("leaf_type") not in LEAF_TYPE and (est := leaf_type_estimate(lt_t)):
            p["lt"] = est
            # lt=palm è solo per il disegno: il valore da proporre (consiglio, Fix with JOSM) è quello delle liste
            # (lts), di solito broadleaved; senza lts non si propone niente
            if est == "palm" and (lts := leaf_type_list(lt_t)):
                p["lts"] = lts
        elif t.get("leaf_type") in ("broadleaved", "needleleaved") and is_palm(t):
            p["lt"] = "palm"
        if t.get("leaf_cycle") not in LEAF_CYCLE and (est := leaf_cycle_estimate(lt_t)):
            p["lc"] = est
        # stime prese dal genere (specie assente dalla lista): lg = nome del genere, lgk = quali ("t" leaf_type,
        # "c" leaf_cycle), perché il consiglio della scheda nomini il genere e non la specie
        # (lt=palm senza lts non conta: non si propone)
        lgk = "".join(k for k, key, prop in (("t", "leaf_type", "lt"), ("c", "leaf_cycle", "lc"))
                      if prop in p and not (prop == "lt" and p["lt"] == "palm" and "lts" not in p)
                      and not leaf_species_ref(lt_t, key))
        if lgk and (g := genus_ref(lt_t)):
            p["lg"], p["lgk"] = g[0], lgk
    # foto sferiche di Commons (nomi senza «File:»): la scheda le sceglie solo se non ci sono altre foto (issue #138)
    if c360 := [f[5:] for f in card_commons_files(t) if COMMONS360.get(f)]:
        p["c360"] = ";".join(c360)
    if wd_img := wikidata_image(t):   # per la scheda, se l'albero non ha altre immagini
        p["wd_img"] = wd_img
        if wd_img_w := wikidata_image(t, "winter"):   # veduta invernale: la scheda la mostra d'inverno al posto di wd_img
            p["wd_img_w"] = wd_img_w
    if (gl := gphotos_link(t)) and (gi := GPHOTOS.get(gl, {}).get("i")):   # foto di Google Foto (gphotos.json)
        p["gp_img"] = gi
    if (fs := FOTOSHI.get(fotoshi_tag(t)[1])) and fs.get("author"):   # crediti della foto
        p["fs_author"], p["fs_license"] = fs["author"], fs.get("license", "")
    p.update(inat_props(t, el["id"]))   # osservazioni e foto di iNaturalist (inaturalist.json)
    p.update(photo_quarters(t, el["id"], el["lat"]))   # giorni delle foto per stagione (Completezza, Expert)
    iss, props = checks(t, [el["lon"], el["lat"]], el["id"])
    # nome comune della specie e voci di Wikipedia, per la scheda; se species:wikidata è sbagliato il nome comune
    # viene dalla lista wiki
    wd_bad = {"wikidata_mismatch", "wikidata_not_taxon", "wikidata_rank", "wikidata_name_mismatch"} & set(iss)
    p.update(wikidata_extras(t, not wd_bad))
    p["issues"] = "|" + "|".join(iss) + "|" if iss else "|"
    # confronto con il tronco tipico della specie (index.html, finestra «Tronco a confronto» e tasto C): solo con
    # altezza e circonferenza mappate (anche dal diametro; per i ceppi slenderness è None) e una specie con
    # height_circ_ratio, senza ripiegare sul rapporto di _default. Gli stessi campi dei check too_slender*.
    # sp_cratio: crown_circ_ratio della specie, per la chioma dell'albero tipico nel disegno dettagliato
    lim = species_limit(t) or {}
    r, r0 = slenderness(t), lim.get("height_circ_ratio")
    if r is not None and r0:
        p.update(hc_ratio=round(r, 3), hc_circ=round(circ_value(t)[0], 2), sp_ratio=r0)
        if lim.get("crown_circ_ratio"):
            p["sp_cratio"] = lim["crown_circ_ratio"]
    p.update(props)
    # albero senza access=* in un'area che ce l'ha: la riga «Accesso» della scheda mostra quello dell'area (con
    # access=* sull'albero l'area compare solo se i due sono in contrasto, access_conflict)
    if "access" not in t and (ar := area_access(el["id"])):
        p["ar_el"], p["ar_k"], p["ar_v"] = ar
    p.update(hint_props(t, el["id"], [el["lon"], el["lat"]], iss))     # consigli della scheda (non errori)
    if NO_MASAF_HINT & set(iss):     # circonferenza o rapporto già segnalati: niente consiglio sulla soglia MASAF
        p.pop("hint_ms", None)
    # nome della specie già segnalato (che propone una sua correzione): niente consigli sulla forma della lista
    if any(i.startswith("species") or i in SPECIES_NAME_ISSUES for i in iss):
        p.pop("hint_nl", None)
        p.pop("hint_hx", None)
        p.pop("hint_sy", None)
    return {"type": "Feature", "properties": p,
            "geometry": {"type": "Point", "coordinates": [round(el["lon"], 7), round(el["lat"], 7)]}}


BIG_TRUNK = {"circumference", "circumference_species"}   # tronchi già segnalati come troppo grandi: niente confronto
# near_point: due alberi a meno di NEAR_M, con coordinate diverse (voce 3.2 del report, 12/12/2026). Sui dati del
# 12/12/2026 le coppie con i due tronchi misurati diversi (due alberi distinti) stavano quasi tutte tra 15 e 30 cm, ma
# anche i doppioni (tag uguali, coppie isolate): una soglia più bassa li avrebbe persi, per questo quelle coppie si
# tolgono a parte
NEAR_M = 0.30


def neighbour_checks(feats):
    """Check tra alberi vicini (non i ceppi), dopo quelli del singolo albero:
    same_point = stesse identiche coordinate di un altro albero (sp_nodes: gli altri id);
    trunk_overlap = distanza tra i nodi minore della somma dei raggi dei tronchi misurati (non stimati, non già troppo
    grandi); un albero senza tronco misurato conta come un punto, segnalato se cade dentro il tronco di un altro.
    to_nodes: "id:distanza:raggi:tipo" separati da ";", tipo o = tronchi sovrapposti (raggi = somma dei due),
    i = questo nodo è dentro il tronco dell'altro, c = questo tronco contiene l'altro nodo (raggi = raggio del tronco);
    near_point = a meno di NEAR_M da un altro albero, con coordinate diverse: non le coppie già in trunk_overlap, né
    quelle con i due tronchi misurati (come per trunk_overlap) con valori diversi, cioè due tronchi distinti che non si
    toccano. np_nodes: "id:distanza" separati da ";", dal più vicino."""
    trees = [f for f in feats if not f["properties"].get("stump")]
    same, overlap = collections.defaultdict(list), collections.defaultdict(list)
    by_pt = collections.defaultdict(list)
    for f in trees:
        by_pt[tuple(f["geometry"]["coordinates"])].append(f["properties"]["id"])
    for ids in by_pt.values():
        for i in ids:
            same[i] += [j for j in ids if j != i]
    # alberi in celle di 15 m: i tronchi plausibili (< 43 m di circonferenza) non superano 6,9 m di raggio. Raggio 0 per
    # chi non ha un tronco misurato (stimato, mancante o già troppo grande): conta come un punto.
    # Le celle usano lo stesso coseno per tutta la regione (quello della latitudine più lontana dall'equatore: le celle
    # non sono mai più strette di 15 m), la distanza invece il coseno della latitudine media dei due alberi. Un coseno
    # diverso per ogni albero sbaglierebbe la distanza: lon × 111320 vale milioni di metri e anche una differenza minima
    # di coseno tra due alberi vicini sposta x di metri.
    CELL = 15.0
    if not trees:
        return
    kx = math.cos(math.radians(max(abs(f["geometry"]["coordinates"][1]) for f in trees)))
    # celle di NEAR_M per near_point, con chiave intera: colonna × NEAR_KEY + riga (le righe sono meno di NEAR_KEY / 2
    # in valore assoluto: 90° di latitudine sono 33,4 milioni di celle), più veloce di una tupla. fine: il primo albero
    # della cella; crowded: tutti gli alberi delle poche celle con più di uno. Una lista per ogni cella costava più del
    # check (centinaia di migliaia di liste da far passare al garbage collector)
    NEAR_KEY = 100_000_000
    grid, fine, crowded = collections.defaultdict(list), {}, {}
    for f in trees:
        p = f["properties"]
        measured = p.get("tr") and not p.get("tr_est") and not BIG_TRUNK & set(p["issues"].strip("|").split("|"))
        lon, lat = f["geometry"]["coordinates"]
        x, y = lon * 111320 * kx, lat * 111320
        t = (p["id"], lon, lat, p["tr"] if measured else 0)
        grid[(int(x // CELL), int(y // CELL))].append(t)
        key = int(x // NEAR_M) * NEAR_KEY + int(y // NEAR_M)
        if (first := fine.setdefault(key, t)) is not t:
            crowded.setdefault(key, [first]).append(t)
    overlap_pairs = set()   # coppie (id minore, id maggiore) già in trunk_overlap
    # una coppia conta solo se almeno uno dei due ha un tronco misurato: si guardano solo le celle con un tronco
    # misurato e le otto intorno (quasi tutte le altre si saltano). L'ordine delle celle resta quello di grid
    active = {(cx + dx, cy + dy) for (cx, cy), cell in grid.items() if any(t[3] for t in cell)
              for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    for (cx, cy), cell in grid.items():
        if (cx, cy) not in active:
            continue
        near = [t for dx in (-1, 0, 1) for dy in (-1, 0, 1) for t in grid.get((cx + dx, cy + dy), [])]
        for a in cell:
            for b in near:
                if b[0] <= a[0] or not (a[3] or b[3]) or b[0] in same.get(a[0], ()):
                    continue
                d = math.hypot((a[1] - b[1]) * 111320 * math.cos(math.radians((a[2] + b[2]) / 2)), (a[2] - b[2]) * 111320)
                if d < a[3] + b[3]:
                    overlap_pairs.add((a[0], b[0]))
                    if a[3] and b[3]:
                        overlap[a[0]].append(f"{b[0]}:{d:.2f}:{a[3] + b[3]:.2f}:o")
                        overlap[b[0]].append(f"{a[0]}:{d:.2f}:{a[3] + b[3]:.2f}:o")
                    else:   # uno solo ha il tronco: l'altro nodo ci cade dentro
                        t, pt = (a, b) if a[3] else (b, a)
                        overlap[pt[0]].append(f"{t[0]}:{d:.2f}:{t[3]:.2f}:i")
                        overlap[t[0]].append(f"{pt[0]}:{d:.2f}:{t[3]:.2f}:c")
    # near_point: in celle di NEAR_M due alberi più vicini di NEAR_M stanno nella stessa cella o in due celle vicine
    # (le celle non sono mai più strette di NEAR_M, come quelle da 15 m). Ogni coppia di celle si guarda una volta sola:
    # la cella con sé stessa e con quattro delle otto intorno (colonna dopo: riga prima, stessa, dopo; stessa colonna:
    # riga dopo), le altre quattro la guardano loro. Quasi tutte le celle hanno un albero solo e nessun vicino
    close = collections.defaultdict(list)
    o1, o2, o3 = NEAR_KEY - 1, NEAR_KEY, NEAR_KEY + 1
    for key, first in fine.items():
        if not (key + o1 in fine or key + o2 in fine or key + o3 in fine or key + 1 in fine or key in crowded):
            continue
        nkeys = [nk for nk in (key + o1, key + o2, key + o3, key + 1) if nk in fine]
        cell = crowded.get(key) or [first]
        nbrs = [t for nk in nkeys for t in crowded.get(nk) or [fine[nk]]]
        for k, a in enumerate(cell):
            for b in cell[k + 1:] + nbrs:
                if a[1] == b[1] and a[2] == b[2]:   # stesse coordinate: same_point
                    continue
                d = math.hypot((a[1] - b[1]) * 111320 * math.cos(math.radians((a[2] + b[2]) / 2)), (a[2] - b[2]) * 111320)
                if (d >= NEAR_M or (min(a[0], b[0]), max(a[0], b[0])) in overlap_pairs
                        or (a[3] and b[3] and a[3] != b[3])):   # due tronchi misurati diversi: due alberi distinti
                    continue
                close[a[0]].append((d, b[0]))
                close[b[0]].append((d, a[0]))
    for f in trees:
        p, extra = f["properties"], []
        if same.get(p["id"]):
            extra.append("same_point")
            p["sp_nodes"] = ";".join(map(str, sorted(same[p["id"]])))
        if overlap.get(p["id"]):
            extra.append("trunk_overlap")
            p["to_nodes"] = ";".join(overlap[p["id"]])
        if close.get(p["id"]):
            extra.append("near_point")
            p["np_nodes"] = ";".join(f"{i}:{d:.2f}" for d, i in sorted(close[p["id"]]))
        if extra:
            p["issues"] = "|" + "|".join([*p["issues"].strip("|").split("|"), *extra]).lstrip("|") + "|"


MASAF_SINGLE = {"albero singolo", "albero isolato"}                          # tipi MASAF di un albero solo
MASAF_GROUP = {"gruppo", "filare singolo", "filare doppio", "viale alberato"}  # e di più alberi (anche "insieme omogeneo…")


def masaf_kind(code):
    """"single" se l'elenco MASAF dà il codice (normalizzato) come un albero solo, "group" se come più alberi, None se
    il tipo non c'è o non si riconosce."""
    t = str(MASAF_TYPE_OF.get(code, "")).strip().casefold()
    return "single" if t in MASAF_SINGLE else "group" if t in MASAF_GROUP or t.startswith("insieme omogeneo") else None


def masaf_code_checks(feats):
    """Check sui codici ref:masaf confrontando gli alberi tra loro (non i ceppi), dopo quelli del singolo albero
    (issue #95):
    masaf_shared = un codice che l'elenco MASAF dà come albero singolo è anche su altri alberi (msh: righe
    "codice|id;id…" degli altri alberi, separate da "\n");
    masaf_group_single = solo nelle regioni italiane, un codice che l'elenco dà come gruppo, filare, viale o insieme
    omogeneo è su questo solo albero e su nessuna relazione con ref:masaf (MASAF_GROUPS) (mgs: righe "codice|tipo
    dell'elenco", separate da "\n")."""
    trees = [f for f in feats if not f["properties"].get("stump") and f["properties"].get("ref:masaf")]
    codes = lambda p: [(raw, masaf_code(raw)) for raw in (x.strip() for x in str(p["ref:masaf"]).split(";")) if raw]
    by_code = collections.defaultdict(set)
    for f in trees:
        for _, c in codes(f["properties"]):
            by_code[c].add(f["properties"]["id"])
    rel_codes = {masaf_code(c.strip()) for rows in MASAF_GROUPS.values() for row in rows
                 for c in row.split("|")[2].split(";") if c.strip()}
    for f in trees:
        p, extra, shared, group = f["properties"], [], [], []
        for raw, c in dict.fromkeys(codes(p)):
            kind = masaf_kind(c)
            if kind == "single" and len(by_code[c]) > 1:
                shared.append(f"{raw}|{';'.join(map(str, sorted(by_code[c] - {p['id']})))}")
            elif kind == "group" and IN_ITALY and len(by_code[c]) == 1 and c not in rel_codes:
                group.append(f"{raw}|{MASAF_TYPE_OF[c].strip()}")
        if shared:
            extra.append("masaf_shared")
            p["msh"] = "\n".join(shared)
        if group:
            extra.append("masaf_group_single")
            p["mgs"] = "\n".join(group)
        if extra:
            p["issues"] = "|" + "|".join([*p["issues"].strip("|").split("|"), *extra]).lstrip("|") + "|"


# Stessa foto su alberi lontani (photo_shared): una foto può mostrare più alberi vicini (un filare, una foto a 360° di
# Panoramax), quindi si segnala solo oltre PHOTO_SHARED_DIST. Nei dati quasi tutte le foto condivise restano entro
# 100 m; la soglia è la stessa di COMMONS_MAX_DIST. Vale anche per wikidata e ref:inaturalist.org (ref_shared): un
# albero mappato con due nodi vicini, o un ceppo con l'elemento dell'albero, resta sotto la soglia
PHOTO_SHARED_DIST = COMMONS_MAX_DIST
PHOTO_SHARED_LIST = 10   # altri alberi scritti nella scheda per ogni foto (i più lontani); gli altri si contano soltanto


def photo_keys(t):
    """[(chiave di confronto, tag dell'albero)] delle foto collegate: file di Commons (gli stessi di
    commons_photo_files; trattini bassi e prima lettera del nome non contano), altri indirizzi in image=* (senza http(s)://, www. e la / finale), foto di Mapillary
    (mapillary=*, o la pagina della foto in image=*), Panoramax (panoramax=* e le chiavi numerate, panoramax_keys) e
    Fotoshi (fotoshi:photo=*, image:fotoshi=* o fotoshi=*)."""
    pano = panoramax_keys(t)
    if not pano and not ({"image", "wikimedia_commons", "mapillary", *FOTOSHI_KEYS} & t.keys()):
        return []
    cm = lambda name: "c:" + (n := name.replace("_", " ").strip())[:1].upper() + n[1:]   # come in commons_photo_files
    out = [(cm(f[5:]), "wikimedia_commons=" + f) for f in commons_files(t)]
    if m := COMMONS_IMAGE_NAME.match(str(t.get("image", ""))):
        out.append((cm(m.group(1)), "image=" + t["image"].strip()))
    for u in (x.strip() for x in str(t.get("image", "")).split(";")):
        if m := COMMONS_FILE_URL.match(u) or COMMONS_UPLOAD_URL.match(u):
            out.append((cm(unquote(m.group(1))), "image=" + u))
        elif not URL.match(u):
            continue
        elif m := MAPILLARY_PAGE.match(u):
            out.append(("m:" + (m.group(1) or m.group(2)), "image=" + u))
        else:
            out.append(("u:" + re.sub(r"^https?://(?:www\.)?", "", u, flags=re.I).rstrip("/"), "image=" + u))
    for v in (x.strip() for x in str(t.get("mapillary", "")).split(";")):
        if v:
            m = MAPILLARY_PAGE.match(v)
            out.append(("m:" + ((m.group(1) or m.group(2)) if m else v), "mapillary=" + v))
    out += [("p:" + i.lower(), f"{k}={i.lower()}") for k in pano for i in UUID.findall(t[k])]
    for k in FOTOSHI_KEYS:
        if fs := str(t.get(k, "")).strip():
            out.append(("f:" + fs, f"{k}={fs}"))
    seen = set()   # una riga per foto: vale il primo tag che la collega
    return [(k, tag) for k, tag in out if not (k in seen or seen.add(k))]


def ref_keys(t):
    """[(chiave di confronto, tag dell'albero)] dei valori che indicano un solo albero: elementi di wikidata=* che
    non sono un taxon (quelli li segnala wikidata_is_taxon) e osservazioni di ref:inaturalist.org (inat_ids)."""
    return ([("w:" + q, "wikidata=" + q) for q in dict.fromkeys(qids(t, "wikidata")) if taxon_status(q) is not True]
            + [("i:" + n, "ref:inaturalist.org=" + n) for n in dict.fromkeys(inat_ids(t))])


def shared_far_checks(feats, tags, keys, code, prop):
    """Check code: un valore di keys(tag) (photo_keys, ref_keys) è anche su un altro albero o ceppo della regione a
    più di PHOTO_SHARED_DIST. tags: {id: tag del nodo}. prop: righe "n|id:metri;id:metri…|tag dell'albero"
    separate da "\n", con n = alberi lontani con lo stesso valore e al massimo PHOTO_SHARED_LIST di loro, dal più
    lontano."""
    by_key = collections.defaultdict(list)
    pos = {f["properties"]["id"]: f["geometry"]["coordinates"] for f in feats}
    own = {}
    for f in feats:
        i = f["properties"]["id"]
        if ks := keys(tags.get(i, {})):
            own[i] = ks
            for k, _ in ks:
                by_key[k].append(i)
    for f in feats:
        p = f["properties"]
        rows = []
        for k, tag in own.get(p["id"], ()):
            if len(by_key[k]) < 2:
                continue
            far = sorted(((round(d), j) for j in by_key[k] if j != p["id"]
                          and (d := distance_m(pos[p["id"]], pos[j])) > PHOTO_SHARED_DIST), reverse=True)
            if far:
                rows.append(f"{len(far)}|{';'.join(f'{j}:{d}' for d, j in far[:PHOTO_SHARED_LIST])}|{tag}")
        if rows:
            p[prop] = "\n".join(rows)
            p["issues"] = "|" + "|".join([*p["issues"].strip("|").split("|"), code]).lstrip("|") + "|"


def xmas_feature(el):
    """Albero di Natale (xmas:feature=tree) che non è natural=tree né tree_stump, spesso un albero tagliato o finto in
    una piazza: solo per il disegno dall'8 dicembre al 6 gennaio (#7), senza check. Chioma da diameter_crown o raggio
    di ripiego; leaf_type solo se documentato (senza, il sito lo disegna come un'aghifoglia)."""
    t = el.get("tags", {})
    p = {k: t[k] for k in KEEP if k in t}
    if p.get("leaf_type") not in ("broadleaved", "needleleaved", "palm"):
        p.pop("leaf_type", None)
    p.update({"id": el["id"], "xmas": 1, "issues": "|"})
    crown, _, _ = sizes(t)
    if crown:
        p["cr"] = round(crown / 2, 2)
    return {"type": "Feature", "properties": p,
            "geometry": {"type": "Point", "coordinates": [round(el["lon"], 7), round(el["lat"], 7)]}}


def tree_rows(elements):
    """Filari (way natural=tree_row) da disegnare con alberi finti (issue #56): {"id": id della way, "c": [[lon, lat],
    …], "lt": leaf_type, "lc": leaf_cycle, "flw"/"flm": fiori come per gli alberi}. lt e lc sono il tag se è valido, altrimenti la stima dalle liste (come per
    gli alberi; palm per le palme); mancano se non si conoscono. Un filare che ha tra i suoi nodi almeno un albero o
    un ceppo della regione (natural=tree o tree_stump) non c'è: i suoi alberi sono già mappati uno per uno. Solo per
    il disegno: niente check, conteggi o file ridotto."""
    trees = {e["id"] for e in elements if e.get("type") == "node"
             and e.get("tags", {}).get("natural") in ("tree", "tree_stump")}
    rows = []
    for el in elements:
        t = el.get("tags", {})
        if el.get("type") != "way" or t.get("natural") != "tree_row" or trees & set(el.get("nodes", [])):
            continue
        pts = [[round(g["lon"], 6), round(g["lat"], 6)] for g in el.get("geometry") or [] if g]
        pts = [p for i, p in enumerate(pts) if i == 0 or p != pts[i - 1]]
        if len(pts) < 2:
            continue
        row = {"id": el["id"], "c": pts}
        lt = "palm" if is_palm(t) and t.get("leaf_type") != "leafless" else t.get("leaf_type")
        if lt not in LEAF_TYPE:
            lt = leaf_type_estimate(t)
        if lt in ("broadleaved", "needleleaved", "palm"):
            row["lt"] = lt
        lc = t.get("leaf_cycle") if t.get("leaf_cycle") in LEAF_CYCLE else leaf_cycle_estimate(t)
        if lc:
            row["lc"] = lc
        if fl := flower_info(t):   # fiori (issue #107): solo con un unico valore di species=* in FLOWER_SPECIES
            row["flw"], row["flm"] = fl[0], ",".join(map(str, fl[1]))
        rows.append(row)
    return sorted(rows, key=lambda r: r["id"])


def build(data):
    nodes = [e for e in data["elements"] if e.get("type") == "node"]
    is_tree = lambda e: e.get("tags", {}).get("natural") in ("tree", "tree_stump")
    feats = [to_feature(e) for e in nodes if is_tree(e)]
    feats.sort(key=lambda f: f["properties"]["id"])  # ordine stabile: se i dati non cambiano, il file resta identico
    neighbour_checks(feats)
    masaf_code_checks(feats)
    # stessa foto (photo_shared, phs) o stesso elemento Wikidata o osservazione di iNaturalist (ref_shared, rsh) su
    # alberi lontani
    tags = {e["id"]: e.get("tags", {}) for e in nodes if is_tree(e)}
    shared_far_checks(feats, tags, photo_keys, "photo_shared", "phs")
    shared_far_checks(feats, tags, ref_keys, "ref_shared", "rsh")
    fc ={"type": "FeatureCollection", "features": feats}
    # filari senza alberi mappati tra i nodi: membro aggiuntivo "rows", come "xmas" fuori da conteggi, errori e storico
    if rows := tree_rows(data["elements"]):
        fc["rows"] = rows
    # alberi di Natale che non sono alberi OSM: in un elenco a parte ("xmas", membro aggiuntivo del GeoJSON), fuori
    # da conteggi, errori, storico e file ridotto
    if xmas := sorted((xmas_feature(e) for e in nodes if not is_tree(e)), key=lambda f: f["properties"]["id"]):
        fc["xmas"] = xmas
    return fc


def write_gz(path, raw):
    """Scrive un file .gz identico se i dati sono identici (mtime=0, nessun nome di file)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as fh:
        with gzip.GzipFile(filename="", mode="wb", fileobj=fh, compresslevel=9, mtime=0) as gz:
            gz.write(raw)


# --- Quota degli alberi: primato «Quota più alta» e consiglio sugli alberi in quota senza species (index.html) ---
# Proprietà "elev" (metri sul livello del mare, al decimetro) di ogni albero e ceppo, dall'Elevation API di
# overpass.ch (https://overpass.ch/docs): fuori da Svizzera e Liechtenstein il modello Copernicus GLO-30, una griglia
# di 30 m che misura la superficie (chiome ed edifici compresi), in Svizzera swissALTI3D (il terreno, griglia di 2 m).
# Le quote del file precedente della regione restano sempre (se l'albero non si è spostato). Quelle che mancano (alberi
# nuovi o spostati, o tutti gli alberi di una regione che non ha ancora le quote) si chiedono solo con ELEVATION=1
# (spunta "Download elevations" dell'Action, attiva di default; in locale va impostata a mano) e la chiave in
# OVERPASS_CH_KEY. Senza, o se il servizio non risponde, quegli alberi restano senza quota (il resto
# dell'aggiornamento va avanti). Se la chiave viene rifiutata (401, 402, 403) le quote non si chiedono più per il
# resto dell'esecuzione. Le richieste rispettano l'intervallo di overpass.ch (MIRRORS), una alla volta.
ELEV_URL = "https://api.overpass.ch/v1/{key}/elevation"
ELEV_BATCH = 10000     # punti per richiesta (massimo dei piani a pagamento)
ELEV_OFF = False       # True dopo un rifiuto della chiave


def add_elevation(region, fc, path):
    """Aggiunge "elev" agli alberi di fc (vedi sopra); path = il file della regione scritto dall'aggiornamento
    precedente."""
    global ELEV_OFF
    prev = {}
    if path.exists():
        for f in json.loads(gzip.decompress(path.read_bytes()))["features"]:
            if (e := f["properties"].get("elev")) is not None:
                prev[f["properties"]["id"]] = (f["geometry"]["coordinates"], e)
    todo = []
    for f in fc["features"]:
        old = prev.get(f["properties"]["id"])
        if old and old[0] == f["geometry"]["coordinates"]:
            f["properties"]["elev"] = old[1]
        else:
            todo.append(f)
    if not todo:
        return
    # senza la spunta "Download elevations" le quote nuove non si chiedono; l'avviso solo nelle regioni che le hanno
    # già (le altre restano semplicemente senza)
    if os.environ.get("ELEVATION") != "1" or ELEV_OFF:
        if prev:
            warn(f"{region['slug']}: {len(todo)} alberi senza quota (quote non richieste in questo aggiornamento)")
        return
    key = OC_KEY   # sola chiave o indirizzo copiato da overpass-turbo (https://api.overpass.ch/v1/<key>/), vedi _env_key
    if not key:
        warn(f"{region['slug']}: {len(todo)} alberi senza quota (manca OVERPASS_CH_KEY)")
        return
    hide = hide_key   # la chiave è nell'indirizzo: mai nei messaggi
    mir = MIRRORS[OC_URL]   # stesso intervallo delle query Overpass su overpass.ch
    for i in range(0, len(todo), ELEV_BATCH):
        part = todo[i:i + ELEV_BATCH]
        body = {"locations": [[f["geometry"]["coordinates"][1], f["geometry"]["coordinates"][0]] for f in part]}
        try:
            for attempt in range(3):
                time.sleep(max(0.0, mir["last"] + mir["interval"] - time.time()))
                mir["last"] = time.time()
                r = requests.post(ELEV_URL.format(key=key), json=body, headers=HEADERS, timeout=180)
                if r.status_code in (401, 402, 403):
                    ELEV_OFF = True
                if r.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                    time.sleep(15 * (attempt + 1))
                    continue
                if not r.ok:
                    raise RuntimeError(f"HTTP {r.status_code}: {' '.join(r.text.split())[:200]}")
                break
            res = r.json()["results"]
            if len(res) != len(part):
                raise RuntimeError(f"{len(res)} quote per {len(part)} punti")
        except Exception as e:
            warn(f"{region['slug']}: quote non disponibili ({hide(e)[:300]}), "
                 f"{len(todo) - i} alberi restano senza quota")
            return
        for f, x in zip(part, res):
            if x.get("elevation") is not None:
                f["properties"]["elev"] = round(float(x["elevation"]), 1)
    print(f"{region['slug']}: quote di {len(todo)} alberi (overpass.ch)")


def minimal(fc):
    """File ridotto per il caricamento in due fasi: solo gli alberi visibili a zoom basso (con errori o
    monumentali, anche i membri di un insieme omogeneo MASAF). Il sito lo carica e lo mostra subito, mentre il file
    completo si carica in secondo piano."""
    feats = [f for f in fc["features"] if f["properties"]["issues"] != "|" or f["properties"].get("mg")
             or is_natural_monument(f["properties"])]
    return json.dumps({"type": "FeatureCollection", "features": feats}, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


# --- Primati (scheda «Alberi da record» di index.html, issue #15) ---
# data/records.json = {"<regione>": {"<primato>": {"t": [alberi], "m": altri a pari merito}}}: per ogni regione e per
# ogni primato i primi RECORD_TOP alberi (issue #48), dal valore migliore, nell'ordine di record_order, ognuno con i
# tag che servono alla riga del sito (RECORD_KEEP) e la posizione ("c"); "m" = alberi a pari merito con l'ultimo della
# lista che non ci sono entrati. Il sito li usa quando nessuna regione è caricata (tutte le regioni, o quelle di una
# nazione): unisce le liste delle regioni, le riordina e ricalcola da sé il valore da mostrare. Con una regione
# caricata il sito calcola tutto dal file della regione, con le stesse regole (recValues e recTop in index.html: le
# due versioni devono restare uguali). Le regioni non ancora aggiornate hanno la forma precedente ({"n": alberi a
# pari merito al primo posto, "t": [i primi dieci di quelli]}, senza "m"): il sito le riconosce e avvisa.
# Primati: height = più alto; trunk = tronco più spesso (circumference, altrimenti π × diameter; diameter senza unità
# è sempre in millimetri, anche sotto DIAM_MM_MIN; i valori di multi_stemmed non si usano); slender e stocky = rapporto
# altezza / diametro del tronco più alto e più basso, solo con entrambe le misure e altezza di almeno RECORD_MIN_H;
# crown = chioma più larga (diameter_crown); oldest = data più vecchia (tree_date: start_date o, se manca,
# planted_date); elevation = quota più alta ("elev", solo
# nelle regioni con le quote: add_elevation). Ceppi esclusi. I valori segnalati dai
# check contano lo stesso (il sito li marca con ⚠); quelli non leggibili, nulli o negativi no.
RECORDS_FILE = DATA / "records.json"
RECORD_MIN_H = 2.0     # m: sotto, niente rapporto altezza/diametro (alberelli appena piantati)
RECORD_TOP = 10        # alberi scritti nel file per ogni primato di una regione (la lista dei primi dieci)
RECORD_LOW = {"stocky", "oldest"}   # primati in cui vince il valore più basso
# tr e tr_est: il tronco disegnato sulla mappa, per il confronto dei primi tre più alti quando manca la circonferenza
# leaf_type e lt (stimato) servono alla sagoma delle chiome nel confronto dall'alto di «Chioma più larga» (issue #60)
RECORD_KEEP = ("id", "name", "species", "sp_q", "genus", "height", "circumference", "diameter",
               "diameter_crown", "start_date", "planted_date", "issues", "comma", "unit_fix", "eq_keys", "tr", "tr_est", "leaf_type", "lt",
               "elev")
# Frasi sull'anno per «Più vecchio» (pulsante nella riga del sito): una voce per anno, decennio o secolo, scritta a
# mano. Le chiavi sono quelle di start_date_event_key
YEAR_EVENTS = HERE / "year_events.json"

# start_date (https://wiki.openstreetmap.org/wiki/Key:start_date): AAAA, AAAA-MM, AAAA-MM-GG, decennio (1850s),
# secolo (C16, anche early/mid/late C16), anni avanti Cristo (500 BC), con davanti ~, before o after, e intervalli
# (1500..1600); data del calendario giuliano (j:1918-01-31, vedi SD_JULIAN). Le date approssimative contano con l'anno più vecchio che indicano: ~1500 e before 1500 = 1500,
# 1850s = 1850, C16 = 1500 (early 1500, mid 1533, late 1566), 1500..1600 = 1500.
SD_PREFIX = re.compile(r"^(?:~|(?:before|after)\s+)\s*", re.I)
SD_DATE = re.compile(r"^(\d{3,4})(?:-(\d{1,2})(?:-(\d{1,2}))?)?$")
SD_DECADE = re.compile(r"^(\d{2,3}0)s$")
SD_CENTURY = re.compile(r"^(?:(early|mid|late)\s+)?C(\d{1,2})$", re.I)
SD_BC = re.compile(r"^(\d{1,5})\s*(?:BCE?|B\.C\.(?:E\.)?)$", re.I)
SD_THIRD = {"early": 0, "mid": 33, "late": 66}
# data del calendario giuliano (j:1918-01-31, forma della wiki di start_date): solo AAAA, AAAA-MM o AAAA-MM-GG dopo
# "j:"; il giorno si converte nel calendario gregoriano per ordinare e per l'età (julian_to_gregorian)
SD_JULIAN = "j:"
# planted_date (https://wiki.openstreetmap.org/wiki/Key:planted_date, issue #81): si legge con le stesse forme di
# start_date e la sostituisce quando manca (età nella scheda, «Più vecchio», frasi sull'anno). Con tutte e due conta
# start_date; se sono diverse c'è il check date_mismatch
DATE_KEYS = ("start_date", "planted_date")


def tree_date_key(p):
    """La chiave della data di un albero (tag o proprietà della feature): "start_date" o, se manca, "planted_date"."""
    return "start_date" if p.get("start_date") or not p.get("planted_date") else "planted_date"


def tree_date(p):
    """La data di un albero com'è scritta: start_date o, se manca, planted_date (None senza tutte e due)."""
    return p.get(tree_date_key(p))


def julian_to_gregorian(y, mo, d):
    """La data gregoriana (datetime.date) di una data del calendario giuliano, o None se nel giuliano non esiste
    (anni bisestili ogni 4, anche 1700-02-29). Dal numero del giorno giuliano: j:1918-01-31 -> 1918-02-13."""
    if not 1 <= mo <= 12:
        return None
    days = (29 if y % 4 == 0 else 28) if mo == 2 else [31, 0, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mo - 1]
    if not 1 <= d <= days:
        return None
    a = (14 - mo) // 12
    yy, mm = y + 4800 - a, mo + 12 * a - 3
    jdn = d + (153 * mm + 2) // 5 + 365 * yy + yy // 4 - 32083
    return datetime.date.fromordinal(jdn - 1721425)


def start_date_key(v):
    """Numero per ordinare start_date (anno × 10000 + mese × 100 + giorno; più basso = più vecchio); None se manca o
    non è in una delle forme lette (vedi sopra). Gli anni di una o due cifre non si leggono (start_date=50)."""
    if v is None:
        return None
    s = " ".join(str(v).split()).split("..")[0].strip()
    while m := SD_PREFIX.match(s):
        s = s[m.end():]
    julian = s.startswith(SD_JULIAN)
    if julian:
        s = s[len(SD_JULIAN):]
        if not SD_DATE.match(s):
            return None
    if m := SD_BC.match(s):
        return -int(m.group(1)) * 10000
    if m := SD_DATE.match(s):
        mo, d = int(m.group(2) or 0), int(m.group(3) or 0)
        if mo > 12 or d > 31 or (m.group(2) and not mo) or (m.group(3) and not d):
            return None
        if julian and d:
            g = julian_to_gregorian(int(m.group(1)), mo, d)
            return g.year * 10000 + g.month * 100 + g.day if g else None
        return int(m.group(1)) * 10000 + mo * 100 + d
    if m := SD_DECADE.match(s):
        return int(m.group(1)) * 10000
    if m := SD_CENTURY.match(s):
        if not int(m.group(2)):
            return None
        return ((int(m.group(2)) - 1) * 100 + SD_THIRD[(m.group(1) or "early").lower()]) * 10000
    return None


# early/mid/late davanti a un decennio (early 1850s): la wiki lo ammette; start_date_key non lo legge
SD_DECADE_PART = re.compile(r"^(?:early|mid|late)\s+(\d{2,3}0s)$", re.I)


def start_date_problem(v, today=None):
    """Perché start_date va segnalato: "invalid" se una parte (prima e dopo ".." in un intervallo) non è in una delle
    forme della wiki (vedi sopra; anche early/mid/late 1850s) o è una data che non esiste (2020-02-30), "future" se
    la data più vecchia che indica è dopo oggi (anche con before: un albero mappato esiste già oggi); None se va bene.
    Più severa di start_date_key, che per i primati legge anche queste forme: mese o giorno di una cifra (1990-5-3),
    più di un prefisso (~~1850, before after 1850), il secolo con la c minuscola (c16) e un intervallo che finisce
    prima di cominciare (1900..1800) sono "invalid"."""
    s = " ".join(str(v).split())
    parts = s.split("..")
    if len(parts) > 2 or not all(p.strip() for p in parts):   # anche il valore vuoto
        return "invalid"
    keys, ends = [], []
    for part in (p.strip() for p in parts):
        plain = SD_DECADE_PART.sub(r"\1", part)
        k = start_date_key(plain)
        if k is None:
            return "invalid"
        pre = SD_PREFIX.match(part)
        core = part[pre.end():] if pre else part
        julian = core.startswith(SD_JULIAN)
        core = core[len(SD_JULIAN):] if julian else core
        if SD_PREFIX.match(core) or re.search(r"\bc\d", core):
            return "invalid"
        m = SD_DATE.match(core)
        if m and any(x is not None and len(x) != 2 for x in m.group(2, 3)):
            return "invalid"
        if m and m.group(3):
            # una data giuliana esiste se esiste nel calendario giuliano (start_date_key l'ha già convertita)
            try:
                julian or datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            except ValueError:
                return "invalid"
        keys.append(k)
        # ultimo anno che la parte indica: un decennio arriva a 9 anni dopo, un secolo a 99 (un suo terzo a 33)
        c = SD_CENTURY.match(_sd_parts(plain)[0])
        span = 9 if SD_DECADE.match(_sd_parts(plain)[0]) else (33 if c.group(1) else 99) if c else 0
        ends.append(k + span * 10000 + (1231 if span or k % 10000 == 0 else 0))
    if len(keys) == 2 and ends[1] < keys[0]:
        return "invalid"
    today = today or datetime.date.today()
    if keys[0] > today.year * 10000 + today.month * 100 + today.day:
        return "future"
    return None


def young_size(t, issues, today=None):
    """Circonferenza o altezza troppo grandi per la data dell'albero (check date_too_recent, soglie YOUNG_*): dict con
    dr_key (la chiave della data), dr_age (anni) e, per ogni misura oltre il limite, il limite: dr_lc con dr_c
    (circonferenza usata, anche da diameter) o dr_lh (l'altezza è in height); None se va bene. La data è la più vecchia tra start_date e planted_date; niente se una
    delle due è approssimativa (~) o con before, o non si legge. Esclusi i ceppi (la data può essere quella del
    taglio), palme e piante simili (si trapiantano già grandi, e il loro tronco non si allarga), la circonferenza degli
    olivi (si trapiantano anche con tronchi molto grossi) e le misure già segnalate da un altro check (YOUNG_*_SKIP)."""
    if t.get("natural") == "tree_stump" or palm_like(t):
        return None
    dates = []
    for k in DATE_KEYS:
        if (v := t.get(k)) is None:
            continue
        s = " ".join(str(v).split()).casefold()
        if s.startswith(("~", "before")) or (key := start_date_key(v)) is None:
            return None
        dates.append((key, k))
    if not dates:
        return None
    key, k = min(dates)
    age = (today or datetime.date.today()).year - key // 10000
    if age < 0:
        return None
    out = {}
    c = circ_value(t)[0]
    if c and not YOUNG_C_SKIP & set(issues) and tree_genus(t) != "olea":
        if c > (lim := YOUNG_CIRC_BASE + YOUNG_CIRC_RATE * age):
            out.update(dr_c=round(c, 2), dr_lc=round(lim, 2))
    h = tree_height(t)
    if h and not YOUNG_H_SKIP & set(issues):
        if h > (lim := YOUNG_HEIGHT_BASE + YOUNG_HEIGHT_RATE * age):
            out["dr_lh"] = round(lim, 2)
    return {"dr_key": k, "dr_age": age, **out} if out else None


# data dell'ultimo rilievo (https://wiki.openstreetmap.org/wiki/Key:check_date e Key:survey:date): solo AAAA-MM-GG,
# o meno precisa AAAA-MM e AAAA, senza ~, intervalli o altre forme di start_date. Check start_date_invalid, anche per
# la data di una sola misura (check_date:height=*, issue #99; measure_dates) e per source:date (data della fonte,
# https://wiki.openstreetmap.org/wiki/Key:source:date), che non è un rilievo dell'albero: non conta in measure_dates
MEASURE_KEYS = ("height", "circumference", "diameter", "diameter_crown")
WHOLE_SURVEY_KEYS = ("check_date", "survey:date")
SURVEY_DATE_KEYS = WHOLE_SURVEY_KEYS + ("source:date",) + tuple(f"check_date:{k}" for k in MEASURE_KEYS)
SURVEY_DATE = re.compile(r"^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$")


def measure_dates(t):
    """Data propria delle misure (issue #99): {misura: valore di check_date:<misura>} per le misure presenti con una
    check_date:<misura> valida e non nel futuro (survey_date_problem), com'è scritta (AAAA-MM-GG, AAAA-MM o AAAA). Non
    vale se check_date o survey:date, il rilievo di tutto l'albero, è di dopo: allora conta quella, e il sito usa
    l'ultima modifica del nodo, che non è prima. Con le due date nello stesso anno o mese (2012 e 2012-05-01) vale la
    data della misura."""
    whole = [str(t[k]).strip() for k in WHOLE_SURVEY_KEYS if k in t and not survey_date_problem(t[k])]
    out = {}
    for k in MEASURE_KEYS:
        v = str(t.get(f"check_date:{k}", "")).strip()
        if k in t and v and not survey_date_problem(v) and not any(w[:len(v)] > v for w in whole):
            out[k] = v
    return out


def survey_date_problem(v, today=None):
    """Perché check_date, survey:date o source:date va segnalato: "invalid" se non è AAAA-MM-GG, AAAA-MM o AAAA, o è una data
    che non esiste (2024-02-30, 2024-13); "future" se è dopo oggi; None se va bene. Gli spazi ai lati non contano."""
    m = SURVEY_DATE.match(str(v).strip())
    if not m:
        return "invalid"
    y, mo, d = int(m.group(1)), int(m.group(2) or 1), int(m.group(3) or 1)
    try:
        datetime.date(y, mo, d)
    except ValueError:
        return "invalid"
    today = today or datetime.date.today()
    # la data più vecchia che indica (2030 = 2030-01-01) non può essere dopo oggi
    return "future" if (y, mo, d) > (today.year, today.month, today.day) else None


def _sd_parts(v):
    """start_date senza ~, before, after, senza "j:" (calendario giuliano) e senza il secondo estremo di un
    intervallo, e se era una di queste forme (non conta "j:": la data è precisa)."""
    raw = " ".join(str(v if v is not None else "").split())
    s, approx = raw.split("..")[0].strip(), ".." in raw
    while m := SD_PREFIX.match(s):
        s, approx = s[m.end():], True
    return s.removeprefix(SD_JULIAN), approx


def start_date_precision(v):
    """Precisione di start_date, per ordinare le date dello stesso anno (sdPrec in index.html): 0 giorno, 1 mese,
    2 anno, 3 decennio, 4 secolo, 5 anni avanti Cristo; mezzo punto in più con ~, before, after o un intervallo."""
    s, approx = _sd_parts(v)
    if SD_BC.match(s):
        p = 5
    elif m := SD_DATE.match(s):
        p = 0 if m.group(3) else 1 if m.group(2) else 2
    else:
        p = 3 if SD_DECADE.match(s) else 4
    return p + (0.5 if approx else 0)


def start_date_event_key(v):
    """Chiave di year_events.json per una data (sdEvent in index.html): l'anno scritto, senza zeri davanti ("1850",
    anche per ~1850, before 1850 e 1850..1900), il decennio ("1850s"), il secolo ("C16", anche early/mid/late) o
    l'anno avanti Cristo ("500 BC"); None se la data non si legge."""
    if start_date_key(v) is None:
        return None
    s, _ = _sd_parts(v)
    if m := SD_BC.match(s):
        return f"{int(m.group(1))} BC"
    if SD_DATE.match(s):     # l'anno della data letta: per una data giuliana quello del calendario gregoriano
        return str(start_date_key(v) // 10000)
    if m := SD_DECADE.match(s):
        return f"{int(m.group(1))}s"
    if m := SD_CENTURY.match(s):
        return f"C{int(m.group(2))}"
    return None


def year_event_decade(key):
    """Voce di ripiego per un anno senza voce in YEAR_EVENTS (sdEventDecade in index.html): il suo decennio, "1853"
    -> "1850s", "975 BC" -> "970s BC"; None per decenni e secoli."""
    if m := re.fullmatch(r"(\d+)( BC)?", key or ""):
        return f"{int(m.group(1)) // 10 * 10}s{m.group(2) or ''}"
    return None


def year_event(key, events, iso=""):
    """La voce di YEAR_EVENTS per la chiave, o in mancanza quella del suo decennio; None se mancano entrambe. Una
    voce può valere per una sola nazione o regione: la chiave ha davanti il codice ISO del paese ("JP:1159", anche
    "JP:1150s") o della regione ("IT-21:C16", il Piemonte), come in scripts/regions.json. Per un albero di quella
    regione (iso, il suo codice) vale prima la voce della regione, poi quella del paese, poi quella per tutti; prima
    per l'anno, poi per il decennio (yearEvent in index.html)."""
    iso = (iso or "").upper()
    pre = list(dict.fromkeys(p for p in (iso, iso[:2]) if p))   # regione e paese ("JP" una volta sola)
    keys = [x for k in (key, year_event_decade(key)) if k for x in [f"{p}:{k}" for p in pre] + [k]]
    return next((events[k] for k in keys if events.get(k)), None)


def record_values(p):
    """Valori di un albero per i primati, dalle proprietà della feature: {primato: valore}. Vuoto per i ceppi."""
    if p.get("stump"):
        return {}
    out = {}
    h, cd = num(p.get("height")), num(p.get("diameter_crown"))
    if "circumference" in p:           # come circ_value: con circumference, diameter non si usa
        c = num(p["circumference"])
        d = c / math.pi if c else None
    else:
        d = parse_length(p.get("diameter"), DIAM_DEFAULT)[0]
        c = d * math.pi if d else None
    if h and h > 0:
        out["height"] = h
    if c and c > 0:
        out["trunk"] = c
        if h and h >= RECORD_MIN_H:
            out["slender"] = out["stocky"] = h / d
    if cd and cd > 0:
        out["crown"] = cd
    if (y := start_date_key(tree_date(p))) is not None:
        out["oldest"] = y // 10000         # l'anno: le date dello stesso anno sono a pari merito
    if p.get("elev") is not None:          # anche sotto il livello del mare
        out["elevation"] = p["elev"]
    return out


RATIO_CHECKS = ("too_slender", "too_slender_species", "too_stocky")


def record_warned(k, p):
    """Vero se il valore usato dal primato k è segnalato da un check (il ⚠ del sito: recWarn in index.html): i check
    sulla misura e sul rapporto altezza/circonferenza, e virgola, unità o «tag nel valore» nei tag usati."""
    from_d = "circumference" not in p
    trunk = "diameter" if from_d else "circumference"
    h_c = ("height", "height_species", "min_height")
    t_c = ("circumference", "circumference_species", "diameter_unit" if from_d else "circ_diam_mismatch")
    tags = {"height": ("height",), "trunk": (trunk,), "slender": ("height", trunk), "stocky": ("height", trunk),
            "crown": ("diameter_crown",), "oldest": (tree_date_key(p),), "elevation": ()}[k]
    codes = {"height": h_c + RATIO_CHECKS, "trunk": t_c + RATIO_CHECKS, "slender": h_c + t_c + RATIO_CHECKS,
             "stocky": h_c + t_c + RATIO_CHECKS, "crown": ("crown",), "oldest": (), "elevation": ()}[k]
    iss = p.get("issues") or "|"
    if any(f"|{c}|" in iss for c in codes):
        return True

    def listed(prop, sep):
        return any(x.split("|")[0] in tags for x in str(p.get(prop) or "").split(sep))
    return (("|comma|" in iss and listed("comma", ";")) or ("|unit_format|" in iss and listed("unit_fix", "\n"))
            or ("|tag_in_value|" in iss and listed("eq_keys", ";")))


def record_round(v):
    """Valore per il confronto: uguali nelle prime 9 cifre significative = pari merito (recRound in index.html); i
    rapporti calcolati differiscono nelle ultime cifre."""
    return float(f"{v:.9g}")


def record_order(k, v, p):
    """Chiave d'ordine di un albero nella lista del primato k (recTop in index.html): il valore, dal migliore; a
    parità prima i valori segnalati da un check, per «Più vecchio» poi la data più precisa e, a parità, la più
    vecchia; infine l'id del nodo, che dà un ordine fisso."""
    old, v = k == "oldest", record_round(v)
    return (v if k in RECORD_LOW else -v, 0 if record_warned(k, p) else 1,
            start_date_precision(tree_date(p)) if old else 0, start_date_key(tree_date(p)) if old else 0, p["id"])


def region_records(feats):
    """Primati di una regione (vedi RECORDS_FILE): {primato: {"t": [i primi RECORD_TOP alberi], "m": altri alberi a
    pari merito con l'ultimo}}; un primato senza alberi con quella misura manca."""
    cands = collections.defaultdict(list)
    for f in feats:
        for k, v in record_values(f["properties"]).items():
            cands[k].append((record_order(k, v, f["properties"]), v, f))
    out = {}
    for k, rows in cands.items():
        rows.sort(key=lambda r: r[0])
        top, last = rows[:RECORD_TOP], record_round(rows[min(RECORD_TOP, len(rows)) - 1][1])
        out[k] = {"t": [{**{x: f["properties"][x] for x in RECORD_KEEP if x in f["properties"]},
                         "c": f["geometry"]["coordinates"]} for _, _, f in top],
                  "m": sum(1 for _, v, _ in rows[RECORD_TOP:] if record_round(v) == last)}
    return out


# «Più isolato» (isolated): gli alberi più lontani dal più vicino tra gli altri alberi (natural=tree), i boschi
# (natural=wood, landuse=forest) e i filari (natural=tree_row) di tutto il mondo, non solo della regione. Non si
# calcola dal file della regione ma con QLever (OSM di tutto il pianeta, aggiornato con i suoi tempi), in locale con
# «--isolated» (vedi QLEVER_OFF), che lo scrive in ISOLATED_FILE (da allegare a mano alla release «data», vedi
# QLEVER_DIR) e nel data/records.json del PC; data_release.py lo copia in data/records.json a ogni download, l'aggiornamento
# della regione lo tiene (save_records). Il sito non lo ricalcola: lo prende sempre da data/records.json. Due passaggi:
# 1) candidati: i 500 alberi della regione (la sua relazione OSM) più lontani dall'albero più vicino;
# 2) a gruppi di ISO_BATCH candidati, i boschi e i filari entro la distanza dall'albero più vicino del primo del
#    gruppo (un bosco più lontano non cambia il risultato), al massimo ISO_CAP_KM.
# L'isolamento è la distanza minore tra le due; ci si ferma quando il RECORD_TOP-esimo è già più isolato del prossimo
# candidato, quindi la lista è esatta. Se i candidati finiscono prima (regioni con molti boschi: in Bassa Austria ne
# servono circa 700), se ne chiedono 2000, poi 8000 (ISO_CANDS). Gli alberi della lista senza nulla entro ISO_CAP_KM
# (isole remote) hanno una query in più con il raggio fino all'albero più vicino; se non risponde valgono ISO_CAP_KM
# ("cap": il sito scrive «oltre»). Ceppi e alberi che non sono nel file della regione (QLever può essere indietro)
# non entrano.
# Ogni albero della lista ha, oltre a RECORD_KEEP e "c": "iso" (km), "nk" (cosa c'è di più vicino: tree, wood,
# forest, tree_row), "ni" (il suo elemento OSM, "node/123", "way/…", "relation/…"), "cap" se vale ISO_CAP_KM.
# Se QLever non risponde restano i valori del calcolo precedente; l'aggiornamento della regione li lascia com'erano.
# (variabile d'ambiente QLEVER_URL per un'altra istanza di QLever con lo stesso schema, vedi ql_in_rel)
QLEVER_URL = os.environ.get("QLEVER_URL") or "https://qlever.dev/api/osm-planet"
ISOLATED_FILE = QLEVER_DIR / "isolated.json"   # {"<regione>": «Più isolato» come in data/records.json}
ISO_CANDS = (500, 2000, 8000)   # candidati chiesti: se non bastano, il passo dopo
ISO_BATCH = 50
ISO_CAP_KM = 50
QL_PREFIX = """PREFIX geo: <http://www.opengis.net/ont/geosparql#>
PREFIX geof: <http://www.opengis.net/def/function/geosparql/>
PREFIX osmrel: <https://www.openstreetmap.org/relation/>
PREFIX osmnode: <https://www.openstreetmap.org/node/>
PREFIX osmkey: <https://www.openstreetmap.org/wiki/Key:>
PREFIX qlss: <https://qlever.cs.uni-freiburg.de/spatialSearch/>
"""


# Elementi dentro una relazione: dal planet del 23/11/2026 (qlever.dev/osm-planet dal 6/12) l'indice di QLever non ha
# più le triple già calcolate «osmrel:… ogc:sfContains ?x»; si usano le funzioni GeoSPARQL (geof:sfContains in un
# FILTER), che QLever esegue come join spaziale (github.com/ad-freiburg/qlever/discussions/4014).
# I join spaziali si eseguono nell'ordine scritto: in una query nuova si parte dall'insieme filtrato con la relazione
# della regione e si cerca l'altro dopo (vedi ql_area_query). Al contrario QLever filtra il secondo insieme solo con il
# riquadro attorno alla regione, che in alcune regioni contiene decine di milioni di elementi (errore «Tried to
# allocate 98.1 GB», 6/12/2026). Prima di una corsa su tutte le regioni: provarla su vienna, cechia, tanzania,
# russia-nordoccidentale, cile, giappone.
def ql_in_rel(rel, geom):
    """SPARQL: la geometria geom (variabile già legata nello stesso gruppo, es. "?g1") dentro la relazione rel."""
    return f"osmrel:{rel} geo:hasGeometry/geo:asWKT ?rel_g . FILTER geof:sfContains(?rel_g, {geom})"


# QLever rifiuta le richieste delle Action di GitHub (HTTP 403 dal suo nginx, dal 16/11/2026), non quelle da un PC:
# per questo «Più isolato» non si calcola nell'aggiornamento delle regioni ma in locale, con
# «python scripts/fetch_trees.py --isolated …» (isolated_main). Se arriva comunque un 403, non si interroga più
# QLever fino alla fine della corsa (QLEVER_OFF = il motivo).
QLEVER_OFF = None


def qlever_oversized(e):
    """Se l'errore e è QLever che chiede almeno il doppio della memoria libera («Tried to allocate 98.1 GB, but only
    40 GB were available»: la stessa cifra a ogni tentativo e in regioni diverse, 6/12/2026)."""
    m = re.search(r"allocate ([\d.]+) GB, but only ([\d.]+) GB", str(e))
    return bool(m) and float(m[1]) >= 2 * float(m[2])


def qlever_retry(e):
    """Se dopo l'errore e vale la pena di riprovare la stessa query. No dopo un timeout (la query rifatta è lenta
    come prima) né con qlever_oversized; sì per gli altri errori, anche di memoria quando ne manca poca («6.2 GB, but
    only 4.5 GB», altre query in corso che possono finire)."""
    return not (QLEVER_OFF or isinstance(e, requests.Timeout) or qlever_oversized(e))


# Limite di QLever per chi fa le query (visto il 31/12/2026, ?cmd=get-settings): 30 s di calcolo ogni 60 s e 600 s ogni
# ora. Oltre risponde HTTP 429 con i secondi da aspettare in Retry-After (429 anche quando la sua coda è piena): si
# aspetta quel tempo e si rifà la stessa query, senza contarlo come tentativo, per QLEVER_MAX_WAIT secondi in tutto.
QLEVER_MAX_WAIT = 2 * 3600


def qlever_wait(r):
    """Secondi da aspettare dopo una risposta 429: Retry-After o «Please retry in 60s» nel testo, se no 60; uno in più
    di margine."""
    m = re.fullmatch(r"\s*(\d+)\s*", r.headers.get("Retry-After") or "") or re.search(r"retry in (\d+)\s*s", r.text)
    return (int(m[1]) if m else 60) + 1


def qlever_post(q, timeout):
    """Risposta di QLever alla query q; se è un 429 aspetta e la rifà (vedi QLEVER_MAX_WAIT)."""
    waited = 0
    while True:
        r = requests.post(QLEVER_URL, data={"query": QL_PREFIX + q}, timeout=timeout,
                          headers={**HEADERS, "Accept": "application/sparql-results+json"})
        if r.status_code != 429 or waited + (s := qlever_wait(r)) > QLEVER_MAX_WAIT:
            return r
        if s > 90:    # il limite orario: le attese brevi sono normali e non si scrivono
            print(f"  limite orario di QLever raggiunto: riprendo da solo alle "
                  f"{time.strftime('%H:%M', time.localtime(time.time() + s))}", flush=True)
        time.sleep(s)
        waited += s


def qlever(q, timeout=300):
    """Righe di una query a QLever ({variabile: valore}); un secondo tentativo dopo 30 s se qlever_retry lo consiglia,
    poi solleva l'eccezione. timeout: secondi di attesa della risposta (senza le attese per il limite, qlever_post)."""
    global QLEVER_OFF
    if QLEVER_OFF:
        raise RuntimeError(QLEVER_OFF)
    for attempt in range(2):
        try:
            r = qlever_post(q, timeout)
            if r.status_code == 403:
                QLEVER_OFF = "HTTP 403: QLever rifiuta le richieste da qui"
                raise RuntimeError(QLEVER_OFF)
            if not r.ok:    # nel messaggio anche l'inizio della risposta, che spiega il rifiuto
                raise RuntimeError(f"HTTP {r.status_code}: {' '.join(r.text.split())[:300]}")
            return [{k: v["value"] for k, v in b.items()} for b in r.json()["results"]["bindings"]]
        except Exception as e:
            if attempt or not qlever_retry(e):
                raise
            time.sleep(30)


# Data del planet OSM che QLever ha caricato (quella di «Index information» della sua pagina): si legge una volta per
# corsa da ?cmd=stats, nel nome del file in "name-index" («…/planet-261123.osm.pbf» -> "2026-11-23"). I tre calcoli
# locali la scrivono in "p" accanto al giorno del calcolo "d": un calcolo con "p" più vecchio del planet di adesso (o
# senza "p", quelli fatti prima del 6/12/2026) usa dati superati, «behind» in local_regions e in status.py.
QLEVER_PLANET = None


def qlever_planet():
    """Data del planet di QLever ("AAAA-MM-GG"), "" se non si legge."""
    global QLEVER_PLANET
    if QLEVER_PLANET is None:
        try:
            r = requests.get(QLEVER_URL, params={"cmd": "stats"}, timeout=60, headers=HEADERS)
            m = re.search(r"planet-(\d\d)(\d\d)(\d\d)\.osm", r.json().get("name-index", ""))
            QLEVER_PLANET = f"20{m[1]}-{m[2]}-{m[3]}" if m else ""
        except Exception as e:
            print(f"Data del planet di QLever non letta ({str(e)[:150]})")
            QLEVER_PLANET = ""
    return QLEVER_PLANET


def qlever_stamp():
    """{"d": oggi, "p": data del planet di QLever (se si legge)} per le righe dei calcoli locali."""
    return {"d": time.strftime("%Y-%m-%d", time.gmtime()), **({"p": p} if (p := qlever_planet()) else {})}


def osm_ref(iri):
    """'https://www.openstreetmap.org/node/123' -> 'node/123'."""
    return "/".join(iri.rstrip("/").split("/")[-2:])


def iso_candidates(left, n):
    """[(id del nodo, km dall'albero più vicino, suo elemento)] degli n alberi più lontani tra quelli scelti da left
    (SPARQL che sceglie ?tree, la cui geometria è ?g1: per una regione ql_in_rel(rel, "?g1"))."""
    rows = qlever(f"""SELECT DISTINCT ?tree ?near ?dt WHERE {{
  {left}
  ?tree osmkey:natural "tree" ; geo:hasGeometry/geo:asWKT ?g1 .
  SERVICE qlss: {{
    _:c qlss:algorithm qlss:s2 ; qlss:left ?g1 ; qlss:right ?g2 ; qlss:numNearestNeighbors 2 ;
        qlss:bindDistance ?dt ; qlss:distanceUnit <http://qudt.org/vocab/unit/KiloM> ; qlss:payload ?near .
    {{ ?near osmkey:natural "tree" ; geo:hasGeometry/geo:asWKT ?g2 . }}
  }}
  FILTER (?tree != ?near)
}} ORDER BY DESC(?dt) LIMIT {n}""")
    return [(int(osm_ref(r["tree"]).split("/")[1]), float(r["dt"]), osm_ref(r["near"]))
            for r in rows if "/node/" in r["tree"]]


def iso_box(points, km):
    """Riquadro (s, w, n, e) che contiene tutto ciò che è entro km dai punti [lon, lat], con un margine; tutte le
    longitudini se passa i ±180° o si avvicina ai poli."""
    dlat = km / 110.0 * 1.2
    s, n = max(-90, min(p[1] for p in points) - dlat), min(90, max(p[1] for p in points) + dlat)
    cos = math.cos(math.radians(min(89.9, max(abs(s), abs(n)))))
    dlon = km / (111.3 * cos) * 1.2
    w, e = min(p[0] for p in points) - dlon, max(p[0] for p in points) + dlon
    return (s, -180, n, 180) if w < -180 or e > 180 else (s, w, n, e)


def iso_woods(ids, km, timeout=300, box=None):
    """{id del nodo: (km, elemento, tipo)}: il bosco, la foresta o il filare più vicino entro km, per i nodi dati.
    timeout: secondi di attesa della risposta (vedi qlever). box: riquadro (s, w, n, e, iso_box) in cui cercarli,
    per i raggi grandi: senza, la query degli alberi oltre ISO_CAP_KM confrontava i boschi di tutto il mondo e sul
    planet del 7/12/2026 superava il limite di tempo di QLever (terre-australi-francesi, 1413 km); con il riquadro
    3 s (13/12/2026)."""
    filt = ""
    if box:
        s, w, n, e = box
        filt = (f'\n      BIND("POLYGON(({w} {s}, {e} {s}, {e} {n}, {w} {n}, {w} {s}))"^^geo:wktLiteral AS ?box)'
                f"\n      FILTER geof:sfIntersects(?box, ?gw)")
    rows = qlever(f"""SELECT ?tree ?wood ?kind ?dw WHERE {{
  VALUES ?tree {{ {" ".join(f"osmnode:{i}" for i in ids)} }}
  ?tree geo:hasGeometry/geo:asWKT ?g1 .
  SERVICE qlss: {{
    _:w qlss:algorithm qlss:libspatialjoin ; qlss:left ?g1 ; qlss:right ?gw ; qlss:joinType qlss:within-dist ;
        qlss:maxDistance {max(1, math.ceil(km * 1000))} ; qlss:bindDistance ?dw ;
        qlss:distanceUnit <http://qudt.org/vocab/unit/M> ; qlss:payload ?wood, ?kind .
    {{ {{ ?wood osmkey:natural "wood" BIND("wood" AS ?kind) }} UNION {{ ?wood osmkey:landuse "forest" BIND("forest" AS ?kind) }}
      UNION {{ ?wood osmkey:natural "tree_row" BIND("tree_row" AS ?kind) }}
      ?wood geo:hasGeometry/geo:asWKT ?gw .{filt} }}
  }}
}}""", timeout=timeout)
    out = {}
    for r in rows:
        i, d = int(osm_ref(r["tree"]).split("/")[1]), float(r["dw"]) / 1000
        if i not in out or d < out[i][0]:
            out[i] = (d, osm_ref(r["wood"]), r["kind"])
    return out


def isolated_top(left, ids, label, top=RECORD_TOP, keep_prev=False, pos=None):
    """I top alberi più isolati tra quelli scelti da left (SPARQL che lega ?tree) e presenti in ids, dal più isolato:
    [(id, km, elemento più vicino, tipo, cap)]; None se QLever non risponde. Vedi «Più isolato» sopra.
    keep_prev: c'è già un calcolo con le distanze vere (senza «oltre»): se la query degli alberi oltre ISO_CAP_KM non
    risponde, None (resta quello) invece della lista con «oltre ISO_CAP_KM». pos: {id: [lon, lat]}, per cercare i
    boschi degli alberi oltre ISO_CAP_KM solo nel riquadro attorno a loro (iso_box)."""
    done, far = {}, {}      # id -> (km, elemento, tipo, cap); far: id -> (km dall'albero, albero) se oltre il tetto
    if QLEVER_OFF:          # già rifiutato in questa corsa: l'avviso c'è già stato
        print(f"{label}: «Più isolato» non calcolato ({QLEVER_OFF}), resta quello precedente")
        return None
    try:
        for n in ISO_CANDS:  # se i candidati finiscono prima che la lista sia sicura, se ne chiedono di più
            raw = iso_candidates(left, n)
            cands = [c for c in raw if c[0] in ids and c[0] not in done]
            exact = False
            for i in range(0, len(cands), ISO_BATCH):
                batch = cands[i:i + ISO_BATCH]
                best = sorted((v[0] for v in done.values()), reverse=True)
                if len(best) >= top and best[top - 1] >= batch[0][1]:
                    exact = True
                    break
                lim = min(batch[0][1], ISO_CAP_KM)
                woods = iso_woods([c[0] for c in batch], lim)
                for tid, dt, near in batch:
                    w = woods.get(tid)
                    if w and w[0] < dt:
                        done[tid] = (w[0], w[1], w[2], False)
                    elif dt <= lim:
                        done[tid] = (dt, near, "tree", False)
                    else:   # niente entro ISO_CAP_KM e albero più lontano: per ora «oltre ISO_CAP_KM»
                        done[tid] = (ISO_CAP_KM, None, None, True)
                        far[tid] = (dt, near)
            if exact or len(raw) < n:   # lista sicura, o esaminati tutti gli alberi
                break
        else:
            warn(f"{label}: «Più isolato» calcolato solo sui primi {ISO_CANDS[-1]} candidati")
    except Exception as e:
        warn(f"{label}: QLever non risponde ({str(e)[:350]}), «Più isolato» resta quello precedente"
             + (". Va calcolato in locale: python scripts/fetch_trees.py --isolated <regioni>" if QLEVER_OFF else ""))
        return None
    rows = sorted(done.items(), key=lambda x: (-record_round(x[1][0]), x[0]))[:top]
    # alberi della lista oltre il tetto (isole remote): una query sola con il raggio fino al più lontano, per la
    # distanza vera; lenta (2–3 minuti, a volte più di 5: terre-australi-francesi il 13/12/2026), quindi solo per
    # questi e con 15 minuti di attesa. Se non risponde resta il calcolo precedente (keep_prev), se no «oltre ISO_CAP_KM»
    capped = [tid for tid, v in rows if v[3]]
    if capped:
        try:
            km = max(far[t][0] for t in capped)
            box = iso_box([pos[t] for t in capped], km) if pos and all(t in pos for t in capped) else None
            woods = iso_woods(capped, km, timeout=900, box=box)
            for tid in capped:
                dt, near = far[tid]
                w = woods.get(tid)
                done[tid] = (w[0], w[1], w[2], False) if w and w[0] < dt else (dt, near, "tree", False)
            rows = sorted(done.items(), key=lambda x: (-record_round(x[1][0]), x[0]))[:top]
        except Exception as e:
            warn(f"{label}: QLever non risponde per gli alberi oltre {ISO_CAP_KM} km ({str(e)[:150]})"
                 + (", «Più isolato» resta quello precedente" if keep_prev else ""))
            if keep_prev:
                return None
    return [(tid, *v) for tid, v in rows]


def region_isolated(region, feats, prev=None):
    """Primato «Più isolato» della regione, nella forma di region_records ({"t": [...], "m": 0}); None se QLever non
    risponde o la regione non ha una relazione. prev: il calcolo precedente; se ha tutte distanze vere, non si
    sostituisce con uno che ha «oltre ISO_CAP_KM» solo perché l'ultima query non ha risposto (isolated_top)."""
    if not region.get("rel"):
        return None
    by_id = {f["properties"]["id"]: f for f in feats
             if not f["properties"].get("stump") and not f["properties"].get("xmas")}
    keep = bool(prev and prev.get("t") and not any(t.get("cap") for t in prev["t"]))
    rows = isolated_top(ql_in_rel(region["rel"], "?g1"), by_id, region["slug"], keep_prev=keep,
                        pos={i: f["geometry"]["coordinates"] for i, f in by_id.items()})
    if rows is None:
        return None
    out = []
    for tid, km, ref, kind, cap in rows:
        f = by_id[tid]
        t = {**{x: f["properties"][x] for x in RECORD_KEEP if x in f["properties"]},
             "c": f["geometry"]["coordinates"], "iso": round(km, 3)}
        if cap:
            t["cap"] = 1
        else:
            t["nk"], t["ni"] = kind, ref
        out.append(t)
    # "d" = giorno del calcolo, "p" = data del planet di QLever (qlever_stamp), per «--isolated oldest/behind»
    return {"t": out, "m": 0, **qlever_stamp()} if out else None


def save_records(slug, feats, isolated=None):
    """Scrive i primati della regione in RECORDS_FILE; isolated = «Più isolato» (region_isolated): se è None resta
    quello già nel file o, se lì manca (regione nuova), quello di ISOLATED_FILE."""
    rec = load_json(RECORDS_FILE)
    prev = (rec.get(slug) or {}).get("isolated") or load_json(ISOLATED_FILE).get(slug)
    rec[slug] = region_records(feats)
    if isolated or prev:
        rec[slug]["isolated"] = isolated or prev
    write_records(rec)


def isolated_main(names):
    """«python scripts/fetch_trees.py --isolated <regioni>»: solo «Più isolato», dai file delle regioni già scaricati
    (data/regions), scritto in ISOLATED_FILE (da allegare alla release «data»: arriva sul sito con la pubblicazione
    successiva) e in RECORDS_FILE del PC (per le anteprime) senza toccare gli altri primati. Serve perché QLever rifiuta le richieste
    delle Action (vedi QLEVER_OFF). Regioni come per main: nomi, gruppi, "all"; "oldest" = la regione con «Più
    isolato» calcolato meno di recente (prima quelle che non l'hanno); "behind" = quelle calcolate su un planet di
    QLever più vecchio di quello di adesso."""
    done = load_json(ISOLATED_FILE)
    todo = local_regions(names, lambda r: done.get(r["slug"]) or {}, "«Più isolato»")
    for i, region in enumerate(todo, 1):
        feats = json.loads(gzip.decompress((OUT_DIR / f"{region['slug']}.geojson.gz").read_bytes()))["features"]
        t = time.time()
        iso = region_isolated(region, feats, done.get(region["slug"]))
        if QLEVER_OFF:
            sys.exit(f"QLever rifiuta le richieste: {QLEVER_OFF}")
        if iso:
            done = load_json(ISOLATED_FILE)
            done[region["slug"]] = iso
            QLEVER_DIR.mkdir(exist_ok=True)
            write_records(done, ISOLATED_FILE)
            rec = load_json(RECORDS_FILE)
            if region["slug"] in rec:
                rec[region["slug"]]["isolated"] = iso
                write_records(rec)
        print(f"{region['slug']} ({i}/{len(todo)}): {'fatto' if iso else 'non calcolato'} in {time.time() - t:.0f} s"
              + (f", il primo a {iso['t'][0]['iso']} km" if iso else ""), flush=True)


def local_regions(names, row, label):
    """Regioni dei comandi locali con QLever (--isolated, --buildings, --access), tra quelle già scaricate (data/regions): nomi,
    gruppi, "all"; "oldest" (anche senza nomi) = la regione calcolata sul planet più vecchio e, a pari planet, meno di
    recente (prima quelle mai calcolate); "behind" = le regioni mai calcolate o calcolate su un planet di QLever più
    vecchio di quello di adesso (qlever_planet). row(regione): la sua riga nel file ({"d": …, "p": …}, {} se manca).
    label: cosa si calcola, per i messaggi."""
    when = lambda r: (row(r).get("p", ""), row(r).get("d", ""))
    have = [r for r in REGIONS if (OUT_DIR / f"{r['slug']}.geojson.gz").exists()]
    groups = collections.defaultdict(list)
    for r in have:
        if r.get("group"):
            groups[r["group"].lower().replace(" ", "-")].append(r)
    by_slug = {r["slug"]: r for r in have}
    todo = []
    for x in names or ["oldest"]:
        if x == "all":
            todo += have
        elif x == "oldest":
            r = min(have, key=when)
            p, d = when(r)
            print(f"oldest: {r['slug']} ({label} calcolato: {d or 'mai'}" + (f", planet {p})" if p else ")"))
            todo.append(r)
        elif x == "behind":
            cur = qlever_planet()
            if not cur:
                sys.exit("behind: data del planet di QLever non letta")
            late = [r for r in have if when(r)[0] < cur]
            print(f"behind: {len(late)} regioni con {label} calcolato prima del planet del {cur}")
            todo += late
        elif x in groups or x in by_slug:
            todo += groups.get(x) or [by_slug[x]]
        else:
            sys.exit(f"Regione sconosciuta o non ancora scaricata: {x}")
    return list({r["slug"]: r for r in todo}.values())


def write_records(rec, path=None):
    """Scrive rec in RECORDS_FILE (o in path), una regione per riga. Prima in un file temporaneo accanto, poi lo
    sostituisce all'originale (os.replace): se il PC si spegne durante la scrittura, resta il file di prima intero."""
    path = path or RECORDS_FILE
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("{\n" + ",\n".join(
            f"{json.dumps(k)}: {json.dumps(v, separators=(',', ':'), ensure_ascii=False, sort_keys=True)}"
            for k, v in sorted(rec.items())) + "\n}\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


# Scheda «Feed» del sito: a ogni aggiornamento di una regione, gli alberi modificati negli ultimi FEED_DAYS giorni
# (giorno, utente e changeset dell'ultima versione, da «out meta» di Overpass), raggruppati per giorno, utente e
# changeset di DendrOSM o no, e le foto degli alberi scattate negli ultimi FEED_DAYS giorni (FEED_PHOTOS_MAX al
# massimo, le più recenti). Due file, perché gli id degli alberi sono troppi per un file solo (330 000 alberi
# modificati in 30 giorni nel test del 5/12/2026, 96 000 in Occitania):
# - FEED_FILE (data/feed.json, una regione per riga come records.json), per la vista senza regione e per le foto:
#   {"<regione>": {"d": giorno dell'aggiornamento, "e": [[giorno, utente, 1 se di DendrOSM o 0, alberi, alberi con
#   errori, [ovest, sud, est, nord], [changeset]]], "p": [[giorno di scatto, id del nodo, lon, lat, fonte, foto, id
#   dell'osservazione di iNaturalist o 0, autore (photo_authors)]]}};
#   fonte "c" = Commons (foto = nome del file senza «File:»), "x" = Panoramax (uuid), "f" = Fotoshi (id), "i" =
#   iNaturalist (foto = "<id>.<estensione>"; da ref:inaturalist.org e, solo piante, dal
#   campo «OpenStreetMap (OSM)»; giorno = giorno dell'osservazione); "t": gli alberi modificati con almeno un
#   errore, uno per riga (la voce «Alberi» del feed senza regione), [giorno, utente, 1 o 0, id del nodo, lon, lat,
#   "codice|codice", species, name, 1 se ceppo o 0], i FEED_ERRORS_MAX più recenti; "fc": i candidati di Fotoshi (alberi
#   non su OSM) con la foto scattata negli ultimi FEED_DAYS giorni, [giorno di scatto, id del luogo, lon, lat, id della
#   foto], scritti da update_fotoshi_candidates.py (qui si tengono); solo righe degli ultimi FEED_DAYS giorni;
# - FEED_DIR/<regione>.json (data/feed/), con la regione aperta, per raggruppare i suoi alberi:
#   {"d": giorno, "e": [[giorno, utente, 1 o 0, [changeset], [id dei nodi: il primo, poi le differenze]]]}.
# Giorni in UTC, come "ts" degli alberi. Il valore «1 o 0» (lo strumento) è 2 per un changeset fatto con MapComplete
# (tema trees) e non con DendrOSM: quelli segnati 1 (non 2, altre modifiche, né 3, StreetComplete) in "cs" di data/feed_daily.json (il feed di OSMCha di MapComplete,
# archiviato da fetch_feed.py per 30 giorni, come FEED_DAYS).
FEED_FILE = DATA / "feed.json"
FEED_DIR = DATA / "feed"
FEED_DAYS = 30
FEED_PHOTOS_MAX = 1000  # tutte, per i conteggi di «Fotografi di <mese>» (il massimo a novembre 2026: 165 in Alta Francia)
FEED_ERRORS_MAX = 500   # 1142 alberi modificati con errori in 30 giorni in 40 regioni (6/12/2026), 284 in Occitania

# Changeset «di DendrOSM»: con l'hashtag #DendrOSM (hashtags=*, o nel commento) o con la fonte del sito (source con
# «tree-osm-qa» o «DendrOSM»), come i tre filtri salvati di OSMCha del feed. I tag si leggono dall'API di OSM, fino a 100 changeset
# per richiesta, e restano in CHANGESETS_FILE ({"<id>": [giorno di apertura, 1 se di DendrOSM o 0]}): un changeset
# chiuso non cambia più. Le voci aperte da più di CHANGESET_KEEP_DAYS giorni si tolgono.
CHANGESETS_FILE = DATA / "changesets.json"
CHANGESETS = load_json(CHANGESETS_FILE)
OSM_CHANGESETS_API = "https://api.openstreetmap.org/api/0.6/changesets.json"
CHANGESET_BATCH = 100
CHANGESET_KEEP_DAYS = 60


def is_dendrosm(tags):
    """True se i tag di un changeset indicano DendrOSM (hashtag dendrosm, #dendrosm nel commento, fonte del sito o «DendrOSM»)."""
    tags = {k: str(v).casefold() for k, v in (tags or {}).items()}
    return ("dendrosm" in {x.strip().lstrip("#") for x in tags.get("hashtags", "").split(";")}
            or re.search(r"#dendrosm\b", tags.get("comment", "")) is not None
            or "tree-osm-qa" in tags.get("source", "") or "dendrosm" in tags.get("source", ""))


def update_changesets(ids):
    """Legge i tag dei changeset non ancora in CHANGESETS_FILE; toglie le voci vecchie e salva il file."""
    need = sorted({str(i) for i in ids if i} - CHANGESETS.keys(), key=int)
    done = 0
    for k in range(0, len(need), CHANGESET_BATCH):
        batch = need[k:k + CHANGESET_BATCH]
        try:
            r = requests.get(OSM_CHANGESETS_API, headers=HEADERS, timeout=60,
                             params={"changesets": ",".join(batch), "limit": len(batch)})
            r.raise_for_status()
            for c in r.json().get("changesets") or []:
                CHANGESETS[str(c["id"])] = [str(c.get("created_at") or "")[:10], int(is_dendrosm(c.get("tags")))]
        except Exception as e:
            warn(f"API di OSM non risponde ({str(e)[:120]}): {len(need) - k} changeset restano da leggere (nel feed "
                 f"non risultano di DendrOSM)")
            break
        done += len(batch)
        time.sleep(URL_PAUSE)
    cut = (utc_today() - datetime.timedelta(days=CHANGESET_KEEP_DAYS)).isoformat()
    old = [i for i, v in CHANGESETS.items() if v[0] < cut]
    for i in old:
        del CHANGESETS[i]
    if done or old:
        CHANGESETS_FILE.write_text("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in
                                                      sorted(CHANGESETS.items(), key=lambda x: int(x[0]))) + "\n}\n",
                                   encoding="utf-8")


def utc_today():
    return datetime.datetime.now(datetime.timezone.utc).date()


def tree_photos(t, osm_id=None):
    """Foto dell'albero con il giorno di scatto noto: [(giorno, fonte, foto, altro)], fonti come in FEED_FILE.
    iNaturalist: le osservazioni di ref:inaturalist.org e quelle collegate al nodo con il campo (solo piante, come in
    inat_props), con il giorno dell'osservazione. Panoramax: le foto dei tag e quelle annotate sul nodo (PANO_NODE)."""
    out = []
    for f in commons_photo_files(t):
        out.append(((URL_STATUS.get("geo:" + f) or {}).get("t") or "", "c", f[5:], []))
    for i in panoramax_photo_ids(t, osm_id):
        out.append((panoramax_day(i), "x", i, []))
    if (v := fotoshi_tag(t)[1]) and FOTOSHI_ID.match(v):
        out.append(((FOTOSHI.get(v) or {}).get("c") or "", "f", v, []))
    obs, tag = INAT.get("obs", {}), inat_ids(t)
    linked = [str(i) for i in INAT.get("osm", {}).get(str(osm_id), []) if str(i) not in tag] if osm_id is not None else []
    for i in tag + linked:
        rec = obs.get(i) or {}
        if i in linked and rec.get("k") != "Plantae":
            continue
        if img := (rec.get("o") or rec.get("n") or [None])[0]:
            out.append((rec.get("od") or "", "i", img, [int(i)]))
    return [x for x in out if x[0]]


# Autore delle foto del Feed, per «Fotografi di <mese>» (scheda Feed, pulsante «Foto», nelle due mappe): il nome scritto
# nei dati della foto, non quello di chi l'ha collegata su OSM. Si chiede solo per le foto delle righe del Feed (gli
# ultimi FEED_DAYS giorni), una volta sola, e resta nella riga: "" se la foto non lo dice, null se la fonte non ha
# risposto (si richiede all'aggiornamento dopo). Da dove viene:
# - "c" Commons: il campo autore (Artist); se ha dei link, il testo del primo (come creditName in index.html);
# - "x" Panoramax: l'autore scritto nella foto, altrimenti l'account che l'ha caricata (come panoCredit in index.html);
# - "i" iNaturalist: il nome utente (login) di chi ha fatto l'osservazione; il nome mostrato non è unico;
# - "f" Fotoshi: la cache FOTOSHI, letta insieme al giorno di scatto.
# I nomi diversi della stessa persona li unisce la pagina, con scripts/photo_authors.json
AUTHOR_SOURCES = {"c": "Commons", "x": "Panoramax", "i": "iNaturalist"}
AUTHORS_DOWN = set()   # fonti che non hanno risposto in questa esecuzione: non si richiedono a ogni regione


def commons_author(artist):
    """Nome dell'autore dal campo Artist di un file di Commons (HTML), senza le parti nascoste dai template."""
    text = re.sub(r'<(\w+)\b[^>]*\bstyle="[^"]*display:\s*none[^>]*>.*?</\1>', "", str(artist or ""), flags=re.S | re.I)
    plain = lambda s: " ".join(html.unescape(re.sub(r"<[^>]*>", "", s)).split())
    links = [plain(x) for x in re.findall(r"<a\b[^>]*>(.*?)</a>", text, flags=re.S | re.I)]
    return next((x for x in links if x), "") or plain(text)


def pano_author(f):
    """Nome dell'autore di una foto di Panoramax (f: una feature dell'API di ricerca). providers: l'account che l'ha
    caricata (con id, es. "mapcomplete") e, se la foto lo indica, l'autore (senza id, dai dati EXIF)."""
    who = [(str(x.get("name") or "").strip(), x.get("id")) for x in f.get("providers") or []]
    return next((n for n, i in who if n and not i), "") or next((n for n, _ in who if n), "")


def ask_authors(kind, ids):
    """Autori di un blocco di foto dalla fonte kind (AUTHOR_SOURCES): {id: nome}. ids: titoli "File:…" di Commons, id
    delle foto di Panoramax o delle osservazioni di iNaturalist. Un errore passa a chi chiama."""
    if kind == "i":
        return {str(o["id"]): str((o.get("user") or {}).get("login") or "") for o in inat_get({"id": ",".join(ids)})}
    url, params = (PANORAMAX_API, {"ids": ",".join(ids), "limit": len(ids)}) if kind == "x" else (COMMONS_API, {
        "action": "query", "format": "json", "formatversion": 2, "prop": "imageinfo", "iiprop": "extmetadata",
        "iiextmetadatafilter": "Artist", "uselang": "en", "titles": "|".join(ids)})
    r = requests.get(url, headers=HEADERS, timeout=60, params=params)
    time.sleep(URL_PAUSE)
    r.raise_for_status()
    if kind == "x":
        return {str(f.get("id") or "").lower(): pano_author(f) for f in r.json().get("features") or []}
    q = r.json().get("query") or {}
    back = {n["to"]: n["from"] for n in q.get("normalized") or []}
    meta = lambda pg: (pg.get("imageinfo") or [{}])[0].get("extmetadata") or {}
    return {back.get(pg["title"], pg["title"]): commons_author((meta(pg).get("Artist") or {}).get("value"))
            for pg in q.get("pages") or []}


def photo_authors(photos, known):
    """Autori delle foto del Feed (vedi sopra): {(fonte, foto): nome}. photos: [(fonte, foto, id dell'osservazione di
    iNaturalist)]; known: gli autori già letti, che non si richiedono. Mancano le foto di una fonte che non risponde."""
    out, ask = {}, {}
    for kind, pid, obs in photos:
        name = ((FOTOSHI.get(pid) or {}).get("author") if kind == "f" else None) or known.get((kind, pid))
        if name is not None:
            out[kind, pid] = name
        elif kind in AUTHOR_SOURCES and kind not in AUTHORS_DOWN:
            ask.setdefault(kind, {})["File:" + pid if kind == "c" else str(obs) if kind == "i" else pid] = pid
    for kind, ids in ask.items():
        done = 0
        for batch in title_batches(sorted(ids)):   # 50 per richiesta: il massimo di Commons e di Panoramax
            try:
                got = ask_authors(kind, batch)
            except Exception as e:
                AUTHORS_DOWN.add(kind)
                warn(f"{AUTHOR_SOURCES[kind]} non risponde ({str(e)[:120]}): resta da chiedere l'autore di "
                     f"{len(ids) - done} foto del Feed")
                break
            out.update({(kind, ids[i]): got.get(i, "") for i in batch})
            done += len(batch)
        if done:
            print(f" feed: letto l'autore di {done} foto di {AUTHOR_SOURCES[kind]}")
    return out


def feed_authors(feed, known):
    """Mette l'autore nelle righe "p" di tutte le regioni di feed (FEED_FILE), anche in quelle scritte prima che ci
    fosse, che finivano con la foto o con l'osservazione."""
    rows = [p for v in feed.values() for p in v.get("p") or []]
    obs = lambda p: p[6] if len(p) > 6 else 0
    names = photo_authors([(p[4], p[5], obs(p)) for p in rows], known)
    for p in rows:
        p[6:] = [obs(p), names.get((p[4], p[5]))]


def save_feed(slug, els, feats):
    """Scrive le righe della regione in FEED_FILE e FEED_DIR/<regione>.json (vedi FEED_FILE)."""
    today = utc_today()
    cut = (today - datetime.timedelta(days=FEED_DAYS)).isoformat()
    by_id = {f["properties"]["id"]: f for f in feats if isinstance(f["properties"].get("id"), int)}
    recent = {el["id"]: el for el in els if el["id"] in by_id and str(el.get("timestamp") or "")[:10] >= cut}
    update_changesets({el.get("changeset") for el in recent.values()})
    mc = {k for k, v in load_json(DATA / "feed_daily.json", "cs").items() if len(v) > 4 and v[4] == 1}   # MapComplete
    groups = {}
    for el in recent.values():
        cs = el.get("changeset")
        tool = (CHANGESETS.get(str(cs)) or ["", 0])[1] or (2 if str(cs) in mc else 0)
        key = (el["timestamp"][:10], el.get("user") or "", tool)
        g = groups.setdefault(key, (set(), []))
        if cs:
            g[0].add(cs)
        g[1].append(el["id"])
    rows, full, errs = [], [], []
    for (day, user, dos), (cs, ids) in sorted(groups.items(), key=lambda x: (x[0][0], len(x[1][1])), reverse=True):
        ids.sort()
        pts = [by_id[i]["geometry"]["coordinates"] for i in ids]
        box = [round(min(p[0] for p in pts), 5), round(min(p[1] for p in pts), 5),
               round(max(p[0] for p in pts), 5), round(max(p[1] for p in pts), 5)]
        err = sum(1 for i in ids if by_id[i]["properties"].get("issues", "|") != "|")
        rows.append([day, user, dos, len(ids), err, box, sorted(cs)])
        full.append([day, user, dos, sorted(cs), [ids[0]] + [b - a for a, b in zip(ids, ids[1:])]])
        for i in ids:
            p = by_id[i]["properties"]
            if p.get("issues", "|") != "|":
                lon, lat = by_id[i]["geometry"]["coordinates"][:2]
                errs.append([day, user, dos, i, round(lon, 6), round(lat, 6), p["issues"].strip("|"),
                             p.get("species") or "", p.get("name") or "", int(bool(p.get("stump")))])
    errs = sorted(errs, key=lambda x: (x[0], x[3]), reverse=True)[:FEED_ERRORS_MAX]
    photos, seen = [], set()
    for el in els:
        if el["id"] not in by_id:
            continue
        lon, lat = by_id[el["id"]]["geometry"]["coordinates"][:2]
        for day, kind, pid, extra in tree_photos(el.get("tags", {}), el["id"]):
            if cut <= day and (kind, pid) not in seen:
                seen.add((kind, pid))
                photos.append([day, el["id"], round(lon, 6), round(lat, 6), kind, pid, *extra])
    photos = sorted(photos, key=lambda p: (p[0], p[1]), reverse=True)[:FEED_PHOTOS_MAX]
    feed = load_json(FEED_FILE)
    for v in feed.values():   # le righe vecchie delle altre regioni, che il sito non mostra più
        for k in ("e", "p", "t", "fc"):
            if k in v:
                v[k] = [x for x in v[k] if x[0] >= cut]
    fc = (feed.get(slug) or {}).get("fc")   # candidati di Fotoshi: li scrive update_fotoshi_candidates.py
    known = {(p[4], p[5]): p[7] for v in feed.values() for p in v.get("p") or [] if len(p) > 7 and p[7] is not None}
    feed[slug] = {"d": today.isoformat(), "e": rows, "p": photos, "t": errs, **({"fc": fc} if fc else {})}
    feed_authors(feed, known)
    write_records(feed, FEED_FILE)
    FEED_DIR.mkdir(parents=True, exist_ok=True)
    (FEED_DIR / f"{slug}.json").write_text(json.dumps({"d": today.isoformat(), "e": full}, separators=(",", ":"),
                                                      ensure_ascii=False) + "\n", encoding="utf-8")
    # nel feed vanno solo gli alberi con errori; gli altri servono ai gruppi (alberi dei changeset, utente)
    print(f" feed: {len(errs)} alberi con errori modificati dal {cut} ({len(recent)} alberi modificati in tutto, "
          f"in {len(rows)} gruppi), {len(photos)} foto recenti")


# «Dentro un edificio» (check in_building): alberi (natural=tree) il cui nodo è dentro un edificio, cioè una way o una
# relazione con building=* (non building=no; gli edifici mappati come nodi non contano). Come «Più isolato» si calcola
# con QLever, che le Action non possono usare (QLEVER_OFF): in locale con
# «python scripts/fetch_trees.py --buildings <regioni>» (buildings_main), che scrive BUILDINGS_FILE:
# {"<regione>": {"d": giorno del calcolo, "p": planet di QLever (qlever_stamp), "t": {"<id del nodo>": [lon, lat, "way/…", valore di building, metri dal
# muro]}}}. I metri dal muro sono la distanza dal bordo più vicino dell'edificio (anelli interni compresi); con più
# edifici vale quello in cui il nodo è più lontano dal muro. L'aggiornamento della regione legge il file
# (IN_BUILDING) e checks() segnala gli alberi ad almeno IN_BUILDING_MIN_M dal muro senza covered=*, indoor=* o
# location=*, con i tag del momento: chi aggiunge uno dei tre toglie l'errore al prossimo aggiornamento. Un albero
# spostato di più di IN_BUILDING_MOVED dal calcolo non si segnala più finché non si ricalcola.
# Soglia: nel test su Vienna (28/11/2026) 287 alberi dentro un edificio, 76 a meno di 1 m dal muro (nodi appoggiati
# al muro), 211 oltre.
BUILDINGS_FILE = QLEVER_DIR / "buildings.json"   # le Action lo leggono dalla release «data» (vedi QLEVER_DIR)
# La query (ql_area_query, la stessa struttura per «Accesso dell'area») parte dagli edifici che toccano la relazione
# della regione e solo dopo cerca gli alberi dentro di loro, come l'esempio «Trees inside buildings in Vienna» di
# QLever. L'ordine inverso (prima gli alberi della regione, poi gli edifici che li toccano) filtrava gli edifici solo
# con il riquadro attorno alla regione: dove nel riquadro ce ne sono molti milioni (cechia 9, russia-nordoccidentale
# 21, tanzania 15 nella sola regione) QLever rifiutava la query chiedendo 98,1 GB. Con questo ordine, 7/12/2026: gli
# stessi alberi, cechia 21 s, russia-nordoccidentale 19, tanzania 33, Vienna 10 (3 prima).
# Secondi di attesa della risposta per le due query; oltre, si passa alla regione dopo.
QL_AREA_TIMEOUT = 180
QL_AREA_BOX_TIMEOUT = 400   # per un riquadro quando la regione è divisa (ql_area_query)
QL_AREA_SPLIT = 2           # divisioni in 4 al massimo: 16 riquadri
IN_BUILDING_MIN_M = 1.0
IN_BUILDING_MOVED = 0.5   # m
IN_BUILDING = {}          # id del nodo -> riga di BUILDINGS_FILE, per la regione che si sta aggiornando (update_region)


def in_building(osm_id, pos):
    """(edificio "way/…", valore di building, metri dal muro) se il nodo è dentro un edificio (IN_BUILDING) ad almeno
    IN_BUILDING_MIN_M dal muro ed è ancora dove era al calcolo; altrimenti None."""
    row = IN_BUILDING.get(osm_id)
    if not row or row[4] < IN_BUILDING_MIN_M or (pos and distance_m(pos, row[:2]) > IN_BUILDING_MOVED):
        return None
    return row[2], row[3], round(row[4], 1)


def wkt_rings(wkt):
    """Anelli [(lon, lat), …] di un POLYGON o MULTIPOLYGON in WKT, esterni e interni."""
    return [[tuple(map(float, p.split())) for p in ring.split(",")] for ring in re.findall(r"\(([^()]+)\)", wkt)]


def wall_distance(pos, wkt):
    """Metri tra il punto pos ([lon, lat]) e il bordo più vicino del poligono wkt (piano locale intorno al punto)."""
    kx, ky = 111320 * math.cos(math.radians(pos[1])), 110540
    best = math.inf
    for ring in wkt_rings(wkt):
        for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
            ax, ay, bx, by = (x1 - pos[0]) * kx, (y1 - pos[1]) * ky, (x2 - pos[0]) * kx, (y2 - pos[1]) * ky
            dx, dy = bx - ax, by - ay
            s = max(0.0, min(1.0, -(ax * dx + ay * dy) / ((dx * dx + dy * dy) or 1)))
            best = min(best, math.hypot(ax + s * dx, ay + s * dy))
    return best


def ql_area_query(region, select, area, trees):
    """Righe di una query «alberi dentro aree della regione» (vedi BUILDINGS_FILE): prima le aree (area: SPARQL che
    lega ?a e la sua geometria ?ga, con i suoi filtri) che toccano la relazione della regione, anche a cavallo del
    confine, poi gli alberi (trees: SPARQL che lega ?tree e ?gt) che toccano le aree (geof:sfIntersects: dentro o sul
    bordo). Possono esserci alberi appena fuori dal confine, in un'area a cavallo: non danno fastidio, l'aggiornamento
    della regione cerca solo i suoi.
    Una regione che passa i 180° (est del bbox oltre 180: Estremo Oriente russo) ha in QLever un confine diviso a ±180,
    il cui riquadro copre tutte le longitudini: la query prendeva gli edifici del mondo intero e QLever la rifiutava
    («Tried to allocate 41.9 GB», 10/12/2026). Per queste regioni una query per lato dei 180°, con le aree filtrate
    prima dal riquadro del lato (lon_boxes) e poi dal confine; le righe si sommano (un'area a cavallo dei 180° può
    tornare due volte: chi legge le righe tiene una sola riga per albero o per area).
    Se QLever rifiuta la query per la memoria (qlever_oversized: giappone, «Tried to allocate 98.4 GB» sul planet del
    7/12/2026, il 30/11 passava), si rifà in 4 riquadri (split_box) con lo stesso metodo, e ognuno che non passa
    ancora in altri 4 (fino a QL_AREA_SPLIT volte). Giappone in 4, 13/12/2026: da 17 a 151 s per riquadro, per questo
    i riquadri hanno QL_AREA_BOX_TIMEOUT."""
    rel = f'  osmrel:{region["rel"]} geo:hasGeometry/geo:asWKT ?rel_g .'

    def one(box, depth=0):
        if box:    # nell'ordine provato il 10/12/2026: riquadro, aree, confine
            s, w, n, e = box
            head = (f'  BIND("POLYGON(({w} {s}, {e} {s}, {e} {n}, {w} {n}, {w} {s}))"^^geo:wktLiteral AS ?box)'
                    f"{area}\n  FILTER geof:sfIntersects(?box, ?ga)\n{rel}")
        else:
            head = f"{rel}{area}"
        try:
            return qlever(f"""SELECT {select} WHERE {{
{head}
  FILTER geof:sfIntersects(?rel_g, ?ga)
{trees}
  FILTER geof:sfIntersects(?ga, ?gt)
}}""", QL_AREA_BOX_TIMEOUT if box else QL_AREA_TIMEOUT)
        except Exception as e:
            if not qlever_oversized(e) or depth >= QL_AREA_SPLIT:
                raise
            parts = [q for b in ([box] if box else lon_boxes(region["bbox"])) for q in split_box(b)]
            print(f"{region['slug']}: troppa memoria per QLever, divisa in {len(parts)} riquadri", flush=True)
            return [r for b in parts for r in one(b, depth + 1)]
    if region["bbox"][3] <= 180:
        return one(None)
    return [r for box in lon_boxes(region["bbox"]) for r in one(box)]


def split_box(box):
    """I 4 quarti di un riquadro (s, w, n, e)."""
    s, w, n, e = box
    my, mx = (s + n) / 2, (w + e) / 2
    return [(s, w, my, mx), (s, mx, my, e), (my, w, n, mx), (my, mx, n, e)]


def region_buildings(region):
    """{"d": oggi, "t": {id del nodo: [lon, lat, edificio, building, metri dal muro]}} della regione (vedi «Dentro un
    edificio»); None se QLever non risponde. Una query (ql_area_query): gli edifici della regione, poi gli alberi che
    li toccano."""
    try:
        rows = ql_area_query(region, "?tree ?gt ?a ?bt ?ga", """
  ?a osmkey:building ?bt ; geo:hasGeometry/geo:asWKT ?ga .
  FILTER (?bt != "no" && !CONTAINS(STR(?a), "/node/"))""", """
  ?tree osmkey:natural "tree" ; geo:hasGeometry/geo:asWKT ?gt .""")
    except Exception as e:
        print(f"{region['slug']}: «Dentro un edificio» non calcolato ({e})")
        return None
    out = {}
    for r in rows:
        if "/node/" not in r["tree"]:
            continue
        m = re.search(r"POINT\(\s*([-0-9.eE]+)\s+([-0-9.eE]+)", r["gt"])
        if not m:
            continue
        pos = [float(m.group(1)), float(m.group(2))]
        d = wall_distance(pos, r["ga"])
        tid = osm_ref(r["tree"]).split("/")[1]
        if tid not in out or d > out[tid][4]:
            out[tid] = [round(pos[0], 7), round(pos[1], 7), osm_ref(r["a"]), r["bt"], round(d, 2)]
    return {**qlever_stamp(), "t": out}


def buildings_main(names):
    """«python scripts/fetch_trees.py --buildings <regioni>»: solo «Dentro un edificio», scritto in BUILDINGS_FILE
    (vedi sopra). Regioni come per --isolated: nomi, gruppi, "all"; "oldest" = la regione calcolata meno di recente
    (prima quelle mai calcolate). Gli errori arrivano sul sito con il prossimo aggiornamento della regione."""
    rec = load_json(BUILDINGS_FILE)
    todo = local_regions(names, lambda r: rec.get(r["slug"]) or {}, "«Dentro un edificio»")
    for i, region in enumerate(todo, 1):
        t = time.time()
        res = region_buildings(region)
        if QLEVER_OFF:
            sys.exit(f"QLever rifiuta le richieste: {QLEVER_OFF}")
        if res is not None:
            rec = load_json(BUILDINGS_FILE)
            rec[region["slug"]] = res
            write_records(rec, BUILDINGS_FILE)
        n = sum(1 for v in (res or {}).get("t", {}).values() if v[4] >= IN_BUILDING_MIN_M)
        print(f"{region['slug']} ({i}/{len(todo)}): " + (f"{len(res['t'])} alberi dentro un edificio, {n} ad almeno "
              f"{IN_BUILDING_MIN_M:g} m dal muro" if res is not None else "non calcolato")
              + f", {time.time() - t:.0f} s", flush=True)


# Accesso dell'area (issue #114): per gli alberi (natural=tree e tree_stump) dentro un'area con access=*, cioè una way
# chiusa o una relazione (non i nodi), quale area e il suo access. Non contano le aree in cui access=* riguarda i
# veicoli o l'ingresso in un edificio: highway=*, building=* (non building=no), i parcheggi (AREA_ACCESS_SKIP_AMENITY)
# e le zone a basse emissioni (boundary=low_emission_zone, 16/12/2026).
# Se l'area ha foot=*, vale quello (chi va a vedere l'albero va a piedi). Con più aree vale la più piccola (un giardino
# privato dentro un parco aperto). Come «Dentro un edificio» si calcola con QLever, in locale con
# «python scripts/fetch_trees.py --access <regioni>» (access_main), che scrive AREA_ACCESS_FILE:
# {"<regione>": {"d": giorno del calcolo, "p": planet di QLever (qlever_stamp), "a": [[area "way/…", access, foot o "", [id degli alberi]], …]}}: gli id di
# ogni area in ordine crescente, il primo intero e gli altri come differenza dal precedente (ids_delta), perché il
# file resti piccolo (6,4 MB con un id per albero, 2,5 con le differenze, 01/12/2026). L'aggiornamento della regione legge il file
# (AREA_ACCESS): un albero senza access=* ha nella scheda la riga «Accesso» con il valore dell'area (ar_el, ar_k,
# ar_v in to_feature), uno con access=* in contrasto con l'area è segnalato (access_conflict). Senza le posizioni: un
# albero spostato fuori dall'area la tiene fino al calcolo successivo.
# Prova su Vienna (01/12/2026): 4911 alberi in 642 aree, una volta tolti parcheggi e strade circa 4500.
AREA_ACCESS_FILE = QLEVER_DIR / "access_areas.json"   # dalla release «data», come BUILDINGS_FILE
AREA_ACCESS_SKIP_AMENITY = ("parking", "parking_space", "bicycle_parking", "motorcycle_parking")
AREA_ACCESS = {}          # id del nodo -> (area, chiave, valore), per la regione che si sta aggiornando (update_region)


def ids_delta(ids):
    """Id in ordine crescente -> il primo e le differenze dal precedente (AREA_ACCESS_FILE)."""
    ids = sorted(ids)
    return [b - a for a, b in zip([0] + ids, ids)]


def ids_undelta(deltas):
    """Il contrario di ids_delta."""
    return list(itertools.accumulate(deltas))


def load_area_access(rec):
    """AREA_ACCESS da una riga di AREA_ACCESS_FILE ({"d": …, "a": …}, anche vuota)."""
    return {i: (el, "foot" if foot else "access", foot or acc)
            for el, acc, foot, ids in (rec or {}).get("a", []) for i in ids_undelta(ids)}


def area_access(osm_id):
    """(area "way/…", chiave che vale: access o foot, valore) dell'area con access=* che contiene il nodo
    (AREA_ACCESS), altrimenti None."""
    return AREA_ACCESS.get(osm_id)


def polygon_size(wkt):
    """Superficie di un POLYGON o MULTIPOLYGON in WKT, in gradi quadrati corretti per la latitudine: serve solo a
    confrontare aree vicine (anelli esterni meno interni, con il segno dato dal verso dell'anello: si usa il valore
    assoluto di ogni anello, il primo di ogni poligono è l'esterno)."""
    total = 0.0
    for poly in re.findall(r"\(\(.*?\)\)", wkt) or [wkt]:
        for j, ring in enumerate(wkt_rings(poly)):
            if len(ring) < 3:
                continue
            k = math.cos(math.radians(ring[0][1]))
            a = abs(sum((x1 * k) * y2 - (x2 * k) * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:]))) / 2
            total += -a if j else a
    return total


def region_access(region):
    """{"d": oggi, "a": [[area, access, foot, id degli alberi con ids_delta], …]} della regione (vedi «Accesso dell'area»); None
    se QLever non risponde. Due query (ql_area_query) con le stesse condizioni (le aree con access=* della regione, poi
    gli alberi che le toccano): la prima dà le coppie albero-area senza geometria, la seconda una volta sola la
    geometria di ogni area che contiene alberi. Con la geometria in ogni riga la risposta ripeteva il poligono intero
    per ogni albero dell'area: in renania-settentrionale-vestfalia (boschi e zone militari grandi con migliaia di alberi)
    oltre 10 GB di memoria e la corsa non finiva (9/12/2026)."""
    skip = ", ".join(f'"{a}"' for a in AREA_ACCESS_SKIP_AMENITY)
    area = f"""
  ?a osmkey:access ?av ; geo:hasGeometry/geo:asWKT ?ga .
  OPTIONAL {{ ?a osmkey:foot ?fv }} OPTIONAL {{ ?a osmkey:highway ?hw }} OPTIONAL {{ ?a osmkey:building ?bd }}
  OPTIONAL {{ ?a osmkey:amenity ?am }} OPTIONAL {{ ?a osmkey:boundary ?bnd }}
  FILTER (!CONTAINS(STR(?a), "/node/") && !BOUND(?hw) && (!BOUND(?bd) || ?bd = "no")
          && (!BOUND(?am) || ?am NOT IN ({skip})) && (!BOUND(?bnd) || ?bnd != "low_emission_zone"))"""
    trees_q = """
  ?tree osmkey:natural ?nat ; geo:hasGeometry/geo:asWKT ?gt .
  FILTER (?nat IN ("tree", "tree_stump"))"""
    try:
        rows = ql_area_query(region, "?tree ?a ?av ?fv", area, trees_q)
        geoms = ql_area_query(region, "DISTINCT ?a ?ga", area, trees_q)
    except Exception as e:
        print(f"{region['slug']}: «Accesso dell'area» non calcolato ({e})")
        return None
    # superficie di ogni area (polygon_size), None se non è un poligono
    sizes = {g["a"]: polygon_size(g["ga"]) if g["ga"][:20].lstrip().upper().startswith(("POLYGON", "MULTIPOLYGON"))
             else None for g in geoms}
    best = {}    # id del nodo -> (superficie, area, access, foot)
    for r in rows:
        if "/node/" not in r["tree"] or (size := sizes.get(r["a"])) is None:
            continue
        tid = osm_ref(r["tree"]).split("/")[1]
        if tid not in best or size < best[tid][0]:
            best[tid] = (size, osm_ref(r["a"]), r["av"], r.get("fv") or "")
    trees = collections.defaultdict(list)    # (area, access, foot) -> id degli alberi
    for tid, (_, el, acc, foot) in best.items():
        trees[(el, acc, foot)].append(int(tid))
    return {**qlever_stamp(),
            "a": [[*k, ids_delta(v)] for k, v in sorted(trees.items(), key=lambda kv: min(kv[1]))]}


def access_main(names):
    """«python scripts/fetch_trees.py --access <regioni>»: solo «Accesso dell'area», scritto in AREA_ACCESS_FILE (vedi
    sopra). Regioni come per --buildings. Le righe «Accesso» e gli errori arrivano sul sito con il prossimo
    aggiornamento della regione."""
    rec = load_json(AREA_ACCESS_FILE)
    todo = local_regions(names, lambda r: rec.get(r["slug"]) or {}, "«Accesso dell'area»")
    for i, region in enumerate(todo, 1):
        t = time.time()
        res = region_access(region)
        if QLEVER_OFF:
            sys.exit(f"QLever rifiuta le richieste: {QLEVER_OFF}")
        if res is not None:
            rec = load_json(AREA_ACCESS_FILE)
            rec[region["slug"]] = res
            write_records(rec, AREA_ACCESS_FILE)
        print(f"{region['slug']} ({i}/{len(todo)}): " + (f"{sum(len(a[3]) for a in res['a'])} alberi in {len(res['a'])} aree con access"
              if res is not None else "non calcolato") + f", {time.time() - t:.0f} s", flush=True)


def missing_year_events():
    """Chiavi (anni, decenni, secoli) delle date nelle liste di «Più vecchio» di tutte le regioni di RECORDS_FILE che
    non hanno una voce in YEAR_EVENTS, né per l'anno né per il suo decennio, dalla più vecchia. I primi dieci di una nazione o di tutte le regioni sono
    sempre tra i primi dieci delle regioni, quindi l'elenco copre tutti i livelli del sito. Valore: [(chiave, regioni)],
    le regioni (slug) in cui la data è tra i primi dieci, perché le regioni aggiornate nell'Action non sono le sole."""
    events = load_json(YEAR_EVENTS)
    iso = {r["slug"]: r.get("iso", "") for r in REGIONS}   # voci di una sola nazione o regione (year_event)
    found, where = {}, collections.defaultdict(set)
    for slug, rec in load_json(RECORDS_FILE).items():
        for t in (rec.get("oldest") or {}).get("t", []):
            key = start_date_event_key(tree_date(t))
            if key and not year_event(key, events, iso.get(slug)):   # un anno con la voce del decennio non manca
                found[key] = min(found.get(key, math.inf), start_date_key(tree_date(t)))
                where[key].add(slug)
    return [(k, sorted(where[k])) for k in sorted(found, key=lambda x: (found[x], x))]


def report_year_events():
    """Riepilogo dell'Action (e log): le voci che mancano in year_events.json, da aggiungere a mano, ognuna con le
    regioni da cui viene."""
    missing = missing_year_events()
    if not missing:
        return
    text = ", ".join(f"{k} ({', '.join(r)})" for k, r in missing)
    print(f"Anni senza una voce in scripts/year_events.json ({len(missing)}): {text}")
    if path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"### Years without an entry in `scripts/year_events.json` ({len(missing)})\n\n"
                    "They appear in the top ten of \"Oldest\" (Record trees) of at least one region, of any region "
                    "and not only the ones updated by this run, and have no \"what happened that year\" sentence yet. "
                    "The regions are in brackets.\n\n```\n" + text + "\n```\n")


def update_region(region, regions_index):
    global IN_ITALY, COUNTRY, REGION_ISO, MASAF_GROUPS, IN_BUILDING, AREA_ACCESS
    slug = region["slug"]
    # alberi dentro un edificio (check in_building), dal calcolo locale con --buildings
    IN_BUILDING = {int(k): v for k, v in ((load_json(BUILDINGS_FILE).get(slug) or {}).get("t") or {}).items()}
    # alberi in un'area con access=* (riga «Accesso», check access_conflict), dal calcolo locale con --access
    AREA_ACCESS = load_area_access(load_json(AREA_ACCESS_FILE).get(slug))
    IN_ITALY = region.get("iso", "").startswith("IT")   # consiglio hint_ms (soglie MASAF)
    COUNTRY = region.get("iso", "")[:2]                 # check register_country
    REGION_ISO = region.get("iso", "")                  # nomi dei generi esclusi in una regione (genus_name_here)
    MASAF_GROUPS = {}                                   # i membri della regione precedente non valgono qui
    s, w, n, e = region["bbox"]
    bbox = (s - BBOX_PAD, w - BBOX_PAD, n + BBOX_PAD, e + BBOX_PAD)
    area = (n - s) * (e - w)
    data = fetch_bbox(region, bbox, 0, region.get("split", 1 if area > 3 else 0))
    path = OUT_DIR / f"{slug}.geojson.gz"
    if not data:
        if path.exists():
            warn(f"{slug}: download fallito, mantengo i dati precedenti")
            return True
        print(f"{slug}: download fallito e nessuna cache disponibile")
        return False
    # Un server Overpass può rispondere "senza errori" ma con dati mancanti (è successo: 0 alberi in Valle d'Aosta
    # mentre overpass-api.de dava 502). Se gli alberi sono meno di MIN_KEEP_RATIO rispetto all'ultimo aggiornamento,
    # i dati precedenti non si toccano.
    nodes = sum(1 for el in data["elements"] if el.get("type") == "node"     # solo gli alberi, non gli alberi di
                and el.get("tags", {}).get("natural") in ("tree", "tree_stump"))   # Natale che non sono natural=tree
    prev = regions_index.get(slug, {}).get("count")
    if path.exists() and prev and nodes < prev * MIN_KEEP_RATIO:
        warn(f"{slug}: solo {nodes} alberi contro {prev} dell'ultimo aggiornamento: risposta di Overpass probabilmente "
             f"incompleta, mantengo i dati precedenti")
        return True
    # Un server può anche rispondere con dati OSM più vecchi di quelli dell'ultimo aggiornamento (vedi OSM_BASE): i
    # dati precedenti non si toccano
    base, prev_base = osm_base(data), regions_index.get(slug, {}).get("osm_base", "")
    if path.exists() and base and prev_base and base < prev_base:
        warn(f"{slug}: i dati di Overpass sono del {base}, quelli dell'ultimo aggiornamento del {prev_base}: "
             f"mantengo i dati precedenti")
        return True
    newest = data["osm3s"].get("newest") or base if base else ""
    if base and base_seconds(newest) - base_seconds(base) > BASE_SPREAD_MAX:
        warn(f"{slug}: i tile della regione hanno dati OSM di date diverse, dal {base} al {newest}")
    els = [el for el in data["elements"] if el.get("type") == "node"]   # senza i filari: le cache servono agli alberi
    update_wikidata_cache(els)   # prima dei check: servono ai check su Wikidata (taxon e distanza)
    update_url_cache(els)        # e al check sui link rotti
    update_fotoshi_cache(els)    # autore, licenza e giorno di scatto delle foto di Fotoshi
    update_panoramax_cache(els)  # e foto di Panoramax a 360°, per la scheda (issue #138)
    pano_region(region, els, path)   # foto di Panoramax annotate sugli alberi della regione
    update_commons360_cache(els)  # foto sferiche di Commons, per la scheda (issue #138; dopo Wikidata: P18 e P5252)
    update_commons_cats(els)     # foto delle categorie di Commons, per i consigli hint_wd_* (dopo Wikidata: P373)
    update_gphotos_cache(els)    # indirizzo delle foto di Google Foto, per la scheda
    update_inat_cache(els)       # osservazioni e foto di iNaturalist, per la scheda e Completezza
    MASAF_GROUPS = load_masaf_groups(region, path) if IN_ITALY else {}   # insiemi omogenei MASAF, solo in Italia
    fc = build(data)
    add_elevation(region, fc, path)   # quota degli alberi (spunta "Download elevations" dell'Action)
    raw = json.dumps(fc, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    digest = hashlib.sha1(raw).hexdigest()
    save_osm_references(slug, els)
    errors = sum(1 for f in fc["features"] if f["properties"]["issues"] != "|")  # alberi con almeno un errore
    min_path = OUT_DIR / f"{slug}.min.geojson.gz"
    # primati della regione, anche quando i dati non cambiano; «Più isolato» resta quello già nel file (si calcola in
    # locale con --isolated, vedi QLEVER_OFF)
    save_records(slug, fc["features"])
    record_inat_history(slug, *region_inat_linked(fc["features"]))   # scheda «Andamento» della mappa iNat
    save_feed(slug, els, fc["features"])   # scheda «Feed»: alberi modificati e foto recenti, anche senza modifiche
    save_species_names(slug, fc["features"])   # nomi comuni delle specie (data/species-names/)
    if regions_index.get(slug, {}).get("sha1") == digest and path.exists():
        regions_index[slug]["errors"] = errors  # per gli indici scritti prima che esistesse il conteggio
        regions_index[slug].pop("diam", None)   # campo non più usato (era per fixDiameter, tolto da index.html)
        if base:
            regions_index[slug]["osm_base"] = base
        if not min_path.exists():               # regioni scaricate prima che esistesse il file ridotto
            write_gz(min_path, minimal(fc))
        record_history(slug, len(fc["features"]), errors)
        print(f"{slug}: nessuna modifica ({len(fc['features'])} alberi)")
        return True
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    write_gz(path, raw)
    write_gz(min_path, minimal(fc))
    regions_index[slug] = {"name": region["name"], "count": len(fc["features"]), "errors": errors,
                           "updated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "sha1": digest,
                           **({"osm_base": base} if base else {})}
    record_history(slug, len(fc["features"]), errors)
    print(f"{slug}: {len(fc['features'])} alberi -> {path} ({path.stat().st_size / 1e6:.1f} MB)")
    return True


# Storico degli errori per il grafico del sito: data/history.json = {"<regione>": [["AAAA-MM-GG", alberi, alberi
# con errori], …]}, in ordine di data. Una riga al giorno: se la regione si aggiorna più volte nello stesso giorno
# resta l'ultimo valore, così l'ultima riga coincide sempre con data/index.json (anche quando cambiano solo i check).
HISTORY = DATA / "history.json"


def record_history(slug, count, errors):
    hist = load_json(HISTORY)
    rows = hist.setdefault(slug, [])
    today = time.strftime("%Y-%m-%d", time.gmtime())
    if rows and rows[-1][0] == today:
        rows[-1] = [today, count, errors]
    else:
        rows.append([today, count, errors])
    HISTORY.write_text("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v, separators=(',', ':'))}"
                                          for k, v in sorted(hist.items())) + "\n}\n", encoding="utf-8")


# Storico delle osservazioni di iNaturalist collegate a OSM con il campo «OpenStreetMap (OSM)» (scheda «Andamento»
# della mappa iNat): data/inat_history.json = {"world": [["AAAA-MM-GG", osservazioni, oggetti OSM], …], "regions":
# {"<regione>": [["AAAA-MM-GG", osservazioni, alberi], …]}}. "world" = tutte le osservazioni con il campo (anche non
# piante, anche fuori dalle regioni), a ogni ricerca sul campo (update_inat_cache); le regioni = quelle collegate ai
# loro alberi, a ogni aggiornamento. Una riga al giorno, come data/history.json. Le date prima della nostra prima
# riga mondiale vengono dal registro di sylvain-m (scripts/inat_linked_seed.json, stessi numeri: ultima riga del giorno).
INAT_HISTORY = DATA / "inat_history.json"
INAT_SEED = Path(__file__).with_name("inat_linked_seed.json")


def record_inat_history(slug=None, obs=0, objs=0):
    """Aggiunge la riga di oggi alla regione slug, o al mondo se slug è None; completa il mondo con il registro di
    sylvain-m per le date prima della nostra prima riga."""
    hist = load_json(INAT_HISTORY)
    world, regions = hist.get("world", []), hist.get("regions", {})
    first = world[0][0] if world else "9999"
    world = [r for r in load_json(INAT_SEED).get("rows", []) if r[0] < first] + world
    rows = world if slug is None else regions.setdefault(slug, [])
    today = time.strftime("%Y-%m-%d", time.gmtime())
    # anche una regione senza osservazioni collegate ha la riga: nelle somme per nazione conta lo zero
    if rows and rows[-1][0] == today:
        rows[-1] = [today, obs, objs]
    else:
        rows.append([today, obs, objs])
    dump = lambda v: json.dumps(v, separators=(",", ":"))
    INAT_HISTORY.write_text('{"world": ' + dump(world) + ',\n"regions": {\n'
                            + ",\n".join(f"{json.dumps(k)}: {dump(v)}" for k, v in sorted(regions.items()))
                            + "\n}}\n", encoding="utf-8")


def region_inat_linked(feats):
    """Osservazioni collegate con il campo agli alberi della regione e alberi con almeno una (record_inat_history)."""
    osm = INAT.get("osm", {})
    linked = [osm[k] for f in feats if (k := str(f["properties"].get("id", ""))) in osm]
    return len({i for l in linked for i in l}), len(linked)


def fill_inat_history(regions_index):
    """Prima riga dello storico iNat per le regioni già scaricate che non ne hanno (non aggiornate da quando esiste lo
    storico, 18/12/2026), contata dai loro file, senza Overpass: senza, le somme per nazione del sito sono parziali."""
    if not INAT.get("osm"):
        return
    have = load_json(INAT_HISTORY).get("regions", {})
    todo = [s for s in regions_index if not have.get(s) and (OUT_DIR / f"{s}.geojson.gz").exists()]
    done = 0
    for slug in todo:
        try:
            feats = json.loads(gzip.decompress((OUT_DIR / f"{slug}.geojson.gz").read_bytes()))["features"]
            record_inat_history(slug, *region_inat_linked(feats))
            done += 1
        except Exception as e:
            warn(f"{slug}: osservazioni iNaturalist collegate non contate ({str(e)[:150]})")
    if todo:
        print(f"iNaturalist: prima riga dello storico per {done} regioni non ancora contate", flush=True)


# Nomi comuni delle specie per il sito, una tabella per lingua di NAME_LANGS: data/species-names/<lingua>.json =
# {"Q…": nome} (common_name), per i QID "sp_q" degli alberi. Gli alberi portano solo il QID: una lingua nuova arriva
# riscrivendo le tabelle, senza riaggiornare le regioni. data/species-names/used.json = {regione o "world/<mappa>":
# [QID usati dai suoi alberi]}: le tabelle hanno solo questi, e un QID che nessuna regione usa più sparisce alla
# riscrittura successiva (come le regioni tolte da regions.json).
SPECIES_NAMES_DIR = DATA / "species-names"
SPECIES_NAMES_USED = SPECIES_NAMES_DIR / "used.json"


def qid_num(q):
    return int(q[1:])


def save_species_names(key, feats):
    """Segna i QID sp_q degli alberi di key (slug della regione, "world/<mappa>" per fetch_world.py) e riscrive le
    tabelle dei nomi. Le specie senza le etichette e gli alias di una lingua di NAME_LANGS (una lingua aggiunta) li
    chiedono prima a Wikidata."""
    used = load_json(SPECIES_NAMES_USED)
    used[key] = sorted({q for f in feats if (q := f["properties"].get("sp_q"))}, key=qid_num)
    slugs = {r["slug"] for r in REGIONS}
    used = {k: v for k, v in sorted(used.items()) if k.startswith("world/") or k in slugs}
    qs = sorted(set().union(*used.values()), key=qid_num)
    if fetch_aliases([q for q in qs if alias_missing(q)]):
        WD_TAXA_FILE.write_text(json.dumps(WD_TAXA, indent=0, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    SPECIES_NAMES_DIR.mkdir(parents=True, exist_ok=True)
    for lang in NAME_LANGS:
        rows = [f"{json.dumps(q)}:{json.dumps(n, ensure_ascii=False)}" for q in qs if (n := common_name(q, lang))]
        (SPECIES_NAMES_DIR / f"{lang}.json").write_text("{\n" + ",\n".join(rows) + "\n}\n", encoding="utf-8")
    SPECIES_NAMES_USED.write_text("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v, separators=(',', ':'))}"
                                                     for k, v in used.items()) + "\n}\n", encoding="utf-8")


def save_index(regions_index):
    DATA.mkdir(parents=True, exist_ok=True)
    INDEX.write_text(json.dumps({"regions": regions_index}, ensure_ascii=False, indent=1, sort_keys=True) + "\n",
                     encoding="utf-8")


def last_run(slug, regions_index, hist):
    """Data (AAAA-MM-GG) dell'ultimo scaricamento della regione, riuscito o no: l'ultima riga di data/history.json
    (scritta anche quando i dati non cambiano) o il campo "tried" di data/index.json (scritto anche quando lo
    scaricamento non va a buon fine). "" se la regione non è mai stata scaricata."""
    rows = hist.get(slug) or []
    return max(rows[-1][0] if rows else "", regions_index.get(slug, {}).get("tried", ""))


# nome -> quanti ne scarica: "oldest" sceglie un paese intero (o una regione senza gruppo), gli altri singole regioni
OLDEST = {"oldest": 1, "three-oldest": 3, "ten-oldest": 10}


def downloaded(regions_index, regions=None):
    """Le regioni (di regions.json, o quelle date) già in data/index.json. Quelle mai scaricate (es. le regioni russe
    aggiunte senza dati) non entrano in "all", nei gruppi (es. "russia"), in "oldest", "three-oldest", "ten-oldest" e
    "all-but-recent": si scaricano solo scrivendo il loro slug, come gli stati USA che si aggiungono quando qualcuno
    li chiede."""
    regions = REGIONS if regions is None else regions
    out = [r for r in regions if r["slug"] in regions_index]
    if len(out) < len(regions):
        print(f"saltate {len(regions) - len(out)} regioni mai scaricate (si scaricano solo con il loro slug): "
              + ", ".join(r["slug"] for r in regions if r["slug"] not in regions_index), flush=True)
    return out


def oldest(groups, regions_index, n=1):
    """Per "oldest" (n=1): il paese (tutte le sue regioni già scaricate) o la regione senza gruppo scaricati meno di
    recente; la data di un paese è quella della sua regione scaricata meno di recente. Per "three-oldest" /
    "ten-oldest" (n>1): le n regioni scaricate meno di recente, ognuna per conto suo (anche dello stesso paese).
    A parità di data vale l'ordine di regions.json (sorted è stabile)."""
    hist = load_json(HISTORY)
    ok = {r["slug"] for r in downloaded(regions_index)}
    if n > 1:
        units = [[r] for r in REGIONS if r["slug"] in ok]
    else:
        units = [u for u in ([[r for r in g if r["slug"] in ok] for g in groups.values()]
                             + [[r] for r in REGIONS if not r.get("group") and r["slug"] in ok]) if u]
    dates = [min(last_run(r["slug"], regions_index, hist) for r in u) for u in units]
    out = []
    for i in sorted(range(len(units)), key=lambda k: dates[k])[:n]:
        print(f"oldest: {', '.join(r['slug'] for r in units[i])} (ultimo scaricamento: {dates[i] or 'mai'})", flush=True)
        out += units[i]
    return out


RECENT_DAYS = 7   # "all-but-recent": salta le regioni scaricate negli ultimi 7 giorni (oggi compreso)


def all_but_recent(regions_index):
    """Per "all-but-recent": tutte le regioni, nell'ordine di regions.json, tranne quelle scaricate (con o senza
    successo, come per "oldest") negli ultimi RECENT_DAYS giorni, oggi compreso, e quelle mai scaricate."""
    hist = load_json(HISTORY)
    limit = time.strftime("%Y-%m-%d", time.gmtime(time.time() - (RECENT_DAYS - 1) * 86400))
    out, skipped = [], []
    for r in downloaded(regions_index):
        (skipped if last_run(r["slug"], regions_index, hist) >= limit else out).append(r)
    print(f"all-but-recent: {len(out)} regioni"
          + (f" ({', '.join(r['slug'] for r in out)})" if out else "")
          + f"; saltate {len(skipped)} scaricate dal {limit}", flush=True)
    return out


def edited(by_slug):
    """Per "edited" (l'Action ogni notte): le regioni con changeset di DendrOSM o foto di MapComplete dopo il loro
    ultimo aggiornamento (scripts/edited_regions.py), dalla regione con più changeset; nessun tetto."""
    import edited_regions as er
    todo = er.edited_regions()
    for s, v in todo.items():
        print("edited: " + er.describe(s, v), flush=True)
    if not todo:
        print("edited: nessuna regione modificata dopo l'aggiornamento", flush=True)
    return [by_slug[s] for s in todo if s in by_slug]


def main(argv):
    # regioni separate da spazi o virgole; "all" = tutte; il nome di un gruppo (es. "italia") = tutte le sue regioni;
    # "oldest" = il paese o la regione senza gruppo scaricati meno di recente; "three-oldest" / "ten-oldest" = le tre / dieci regioni scaricate meno di recente;
    # "all-but-recent" = tutte tranne quelle scaricate negli ultimi 7 giorni; "edited" = quelle con changeset di
    # DendrOSM o foto di MapComplete dopo l'ultimo aggiornamento. Tutti questi saltano le regioni mai
    # scaricate: una regione nuova si scarica solo scrivendo il suo slug
    names = [x.lower() for a in argv for x in re.split(r"[\s,]+", a) if x] or ["all"]
    by_slug = {r["slug"]: r for r in REGIONS}
    groups = {}
    for r in REGIONS:
        if r.get("group"):
            groups.setdefault(r["group"].lower().replace(" ", "-"), []).append(r)   # "Regno Unito" -> regno-unito
    regions_index = json.loads(INDEX.read_text(encoding="utf-8")).get("regions", {}) if INDEX.exists() else {}
    if "all" in names:
        todo = downloaded(regions_index)
    else:
        unknown = [x for x in names if x not in by_slug and x not in groups and x not in OLDEST
                   and x not in ("all-but-recent", "edited")]
        if unknown:
            sys.exit(f"Regione sconosciuta: {', '.join(unknown)}. "
                     f"Disponibili: all, all-but-recent, edited, {', '.join([*OLDEST, *groups, *by_slug])}")
        todo = list({r["slug"]: r for x in names                                         # senza doppioni
                     for r in (oldest(groups, regions_index, OLDEST[x]) if x in OLDEST
                               else all_but_recent(regions_index) if x == "all-but-recent"
                               else edited(by_slug) if x == "edited"
                               else downloaded(regions_index, groups[x]) if x in groups
                               else [by_slug[x]])}.values())
    # nelle Action i calcoli QLever arrivano dalla release (data_release.py download): senza, le regioni aggiornate
    # perderebbero «Dentro un edificio» e «Accesso dell'area»
    missing = [f.name for f in (BUILDINGS_FILE, AREA_ACCESS_FILE) if not f.exists()]
    if todo and missing and os.environ.get("GITHUB_ACTIONS"):
        sys.exit(f"Mancano i calcoli QLever {', '.join(missing)}: vanno allegati alla release «data»")
    ok = True
    # query fisse di Wikidata in parallelo al download della prima regione (MASAF solo se c'è una regione italiana;
    # negli altri casi update_wikidata_cache la fa se trova ref:masaf)
    if todo:
        start_wd_prefetch(any(r.get("iso", "").startswith("IT") for r in todo))
    for i, region in enumerate(todo, 1):
        print(f"== {region['name']} ({i}/{len(todo)})", flush=True)
        ok &= update_region(region, regions_index)
        if region["slug"] in regions_index:   # data del tentativo, anche se non è andato a buon fine (per "oldest")
            regions_index[region["slug"]]["tried"] = time.strftime("%Y-%m-%d", time.gmtime())
        save_index(regions_index)
        time.sleep(5)
    fill_inat_history(regions_index)   # regioni senza storico iNat, anche se stanotte non c'è niente da scaricare
    report_year_events()   # anni di «Più vecchio» senza una frase: nel riepilogo dell'Action
    if os.environ.get("GITHUB_OUTPUT"):   # quante regioni: con 0 l'Action salta il passo dei disegni dettagliati
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write(f"regions={len(todo)}\n")
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    if sys.argv[1:2] in (["--isolated"], ["--buildings"], ["--access"]):
        {"--isolated": isolated_main, "--buildings": buildings_main, "--access": access_main}[sys.argv[1]](
            [x.lower() for a in sys.argv[2:] for x in re.split(r"[\s,]+", a) if x])
    else:
        main(sys.argv[1:])
