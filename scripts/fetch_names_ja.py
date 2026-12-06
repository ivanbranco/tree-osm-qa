# Nomi comuni giapponesi delle specie dai preset JOSM di Maripo GODA e collaboratori (issue #127, licenza MIT):
# https://github.com/maripo/OSM_tree_preset, file presets/*.xml (tranne playground.xml). Scrive scripts/names_ja.json:
# {"source": ..., "updated": "AAAA-MM-GG", "names": {"Q…": nome}}. fetch_trees.py (species_names) li mette nella
# tabella dei nomi giapponesi al posto di quelli di Wikidata: sono scelti da chi mappa in Giappone.
# Ogni voce del preset con un nome scientifico di specie (species, altrimenti taxon) e species:ja vale per il QID del
# suo link a Wikidata, per quello della lista wiki e per quello della cache di Wikidata con lo stesso nome scientifico;
# le voci di un genere (マツ (総称)) non contano. Uso (dalla cartella del repository):  python -I scripts/fetch_names_ja.py
# Lo lancia anche l'Action «Update reference lists».
import json, re, sys, time
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import requests
import fetch_trees as ft

REPO = "https://github.com/maripo/OSM_tree_preset"
RAW = "https://raw.githubusercontent.com/maripo/OSM_tree_preset/master/presets/{}.xml"
FILES = ("japan", "east_asia", "okinawa")
OUT = Path(__file__).resolve().parent / "names_ja.json"
NS = "{http://josm.openstreetmap.de/tagging-preset-1.0}"
QID = re.compile(r"/wiki/(Q\d+)$")


def entries(xml):
    """(nome scientifico, nome giapponese, QID del link o None) delle voci di specie del preset."""
    for item in ET.fromstring(xml).iter(NS + "item"):
        keys = {k.get("key"): (k.get("value") or "").strip() for k in item.findall(NS + "key")}
        sci, ja = keys.get("species") or keys.get("taxon") or "", keys.get("species:ja", "")
        if len(sci.split()) < 2 or not ja:
            continue
        link = next((m.group(1) for l in item.findall(NS + "link") if (m := QID.search(l.get("href") or ""))), None)
        yield sci, ja, link


def main():
    names, clash = {}, []
    for f in FILES:
        r = requests.get(RAW.format(f), timeout=60, headers=ft.HEADERS)
        r.raise_for_status()
        n = 0
        for sci, ja, link in entries(r.content):
            for q in {link, ft.list_qid(sci), ft.cached_species_qid(sci)} - {None}:
                if names.setdefault(q, ja) != ja:
                    clash.append(f"{q} ({sci}): {names[q]} / {ja}")
            n += 1
        print(f"{f}.xml: {n} specie")
        time.sleep(1)
    for c in clash:   # stesso QID con due nomi in voci diverse: resta il primo
        print("due nomi per", c)
    OUT.write_text(json.dumps({"source": REPO, "updated": time.strftime("%Y-%m-%d", time.gmtime()),
                               "names": dict(sorted(names.items(), key=lambda x: int(x[0][1:])))},
                              ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"{len(names)} QID -> {OUT}")


if __name__ == "__main__":
    main()
