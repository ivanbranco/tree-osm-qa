#!/usr/bin/env python3
"""Scrive scripts/families.json, la famiglia di ogni genere, per la regola 10-20-30 delle città (fetch_cities.py).

Fonte: World Checklist of Vascular Plants (WCVP) dei Royal Botanic Gardens, Kew, CC BY 4.0, file wcvp_names.csv. Generi
presi: quelli con almeno una specie accettata che è un albero (campo lifeform_description), più quelli usati su OSM
(data/species_all.json) e nelle liste della wiki, anche se per la WCVP sono sinonimi o non hanno alberi.
Un genere che manca si può anche aggiungere a mano nella riga della sua famiglia: qui va messo in EXTRA, altrimenti al
prossimo lancio sparisce.

Uso: python scripts/make_families.py <wcvp_names.csv>"""
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "families.json"
SOURCE = "World Checklist of Vascular Plants (WCVP), Royal Botanic Gardens, Kew, CC BY 4.0"
# generi che la WCVP scrive in un altro modo o che oggi unisce a un altro, ma che si trovano nei dati
EXTRA = {"Acoelorrhaphe": "Arecaceae", "Euchryphia": "Cunoniaceae", "Waterhousea": "Myrtaceae"}
# nomi che nella WCVP sono un'altra pianta rispetto a come si usano per gli alberi (Wellingtonia: lì un sinonimo di
# Meliosma, qui la sequoia gigante) o generi scritti male che coincidono con uno vero (Tillia, Olivaea)
SKIP = {"Olivaea", "Tillia", "Wellingtonia", "Evodia", "Cactus"}
STATUS = {"Accepted": 0, "Synonym": 1}      # a parità di nome vale il genere accettato, poi il sinonimo


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def genus(name):
    return name.replace("×", " ").split()[0]


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    trees, ranks = defaultdict(Counter), {}
    with open(sys.argv[1], encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh, delimiter="|"):
            if r["taxon_rank"] == "Species":
                if r["taxon_status"] == "Accepted" and "tree" in r["lifeform_description"].lower():
                    trees[r["genus"]][r["family"]] += 1
            elif r["taxon_rank"] == "Genus":
                s = STATUS.get(r["taxon_status"], 2)
                if r["genus"] not in ranks or s < ranks[r["genus"]][0]:
                    ranks[r["genus"]] = (s, r["family"])
    fam = {g: c.most_common(1)[0][0] for g, c in trees.items()}
    used = {genus(g) for g in load(HERE / "genus_list.json")["genera"]} | {genus(s) for s in load(HERE / "species_list.json")["species"]}
    if (p := HERE.parent / "data" / "species_all.json").exists():
        used |= {g["g"] for g in load(p)["genera"]}
    for g in used - SKIP:
        if g not in fam and g in ranks:
            fam[g] = ranks[g][1]
    fam |= EXTRA
    by = defaultdict(list)
    for g in sorted(set(fam) - SKIP):
        by[fam[g]].append(g)
    OUT.write_text('{"source": ' + json.dumps(SOURCE) + ',\n "families": {\n' + ",\n".join(
        f"  {json.dumps(f)}: {json.dumps(by[f], ensure_ascii=False)}" for f in sorted(by)) + "\n}}\n", encoding="utf-8", newline="\n")
    print(f"{sum(map(len, by.values()))} generi, {len(by)} famiglie -> {OUT}")


if __name__ == "__main__":
    main()
