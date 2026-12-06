# Nomi comuni giapponesi delle specie dai preset JOSM di Maripo GODA e collaboratori (issue #127, licenza MIT):
# https://github.com/maripo/OSM_tree_preset, file presets/*.xml (tranne playground.xml). Scrive scripts/names_ja.json:
# {"source": ..., "updated": "AAAA-MM-GG", "names": {"Q…": nome}, "species": {nome: specie}}. fetch_trees.py
# (save_species_names) mette «names» nella tabella dei nomi giapponesi al posto di quelli di Wikidata: sono scelti da
# chi mappa in Giappone. «species» vale come species_names.ja di whitelist.json (ja_species_names): species:ja=シラカシ
# senza species=* riceve il consiglio species=Quercus myrsinifolia. Solo i nomi di una specie sola (genere ed epiteto).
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
# nome scientifico di una specie: genere ed epiteto, con il segno di ibrido se c'è (Prunus × yedoensis)
SPECIES = re.compile(r"^[A-Z][a-z-]+ (?:× )?[a-z-]+$")


def entries(xml):
    """(nome scientifico, nome giapponese, QID del link o None) delle voci di specie del preset."""
    for item in ET.fromstring(xml).iter(NS + "item"):
        keys = {k.get("key"): (k.get("value") or "").strip() for k in item.findall(NS + "key")}
        sci, ja = keys.get("species") or keys.get("taxon") or "", keys.get("species:ja", "")
        if len(sci.split()) < 2 or not ja:
            continue
        link = next((m.group(1) for l in item.findall(NS + "link") if (m := QID.search(l.get("href") or ""))), None)
        yield sci, ja, link


def list_form(sci):
    """Il nome scientifico come lo vuole il sito: il nome accettato se sci è un sinonimo della whitelist (Cerasus
    itosakura -> Prunus itosakura), la specie della lista wiki con l'epiteto che finisce in -a, -us o -um se sci non c'è
    ma c'è quella (Styrax japonica -> Styrax japonicus), altrimenti sci com'è."""
    if s := ft.SYNONYMS.get(ft.norm_species(sci)):
        return s
    if ft.binomial(sci) in ft.SPECIES_BIN:
        return sci
    g, e = sci.rsplit(" ", 1)
    stem = re.sub(r"(a|us|um)$", "", e)
    for end in ("a", "us", "um"):
        if stem != e and (s := ft.SPECIES_BIN.get(ft.binomial(f"{g} {stem}{end}"))):
            return s
    return sci


def main():
    names, clash, by_name = {}, [], {}
    for f in FILES:
        r = requests.get(RAW.format(f), timeout=60, headers=ft.HEADERS)
        r.raise_for_status()
        n = 0
        for sci, ja, link in entries(r.content):
            for q in {link, ft.list_qid(sci), ft.cached_species_qid(sci)} - {None}:
                if names.setdefault(q, ja) != ja:
                    clash.append(f"{q} ({sci}): {names[q]} / {ja}")
            if SPECIES.match(sci := " ".join(sci.split())) and sci.split()[-1] not in ("sp", "spp"):
                by_name.setdefault(ja, set()).add(list_form(sci))   # solo genere ed epiteto (anche con ×)
            n += 1
        print(f"{f}.xml: {n} specie")
        time.sleep(1)
    for c in clash:   # stesso QID con due nomi in voci diverse: resta il primo
        print("due nomi per", c)
    for ja, s in sorted(by_name.items()):   # un nome di più specie non dice quale: non si usa
        if len(s) > 1:
            print(f"{ja}: più specie ({', '.join(sorted(s))}), non si usa per i consigli")
    species = {ja: next(iter(s)) for ja, s in sorted(by_name.items()) if len(s) == 1}
    OUT.write_text(json.dumps({"source": REPO, "updated": time.strftime("%Y-%m-%d", time.gmtime()),
                               "names": dict(sorted(names.items(), key=lambda x: int(x[0][1:]))),
                               "species": species},
                              ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    print(f"{len(names)} QID, {len(species)} nomi per i consigli -> {OUT}")


if __name__ == "__main__":
    main()
