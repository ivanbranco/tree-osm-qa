# Nomi comuni candidati per species_names di whitelist.json in una lingua (prima il tedesco, dopo l'arrivo della
# Germania): etichette e alias di Wikidata delle specie della lista wiki (species_list.json) e della cache di
# Wikidata (data/wikidata_taxa.json), confrontati con i valori di species:<lingua> su OSM (Taginfo). Non scrive in
# whitelist.json: i nomi vanno rivisti a mano prima di metterli lì (i dati di Wikidata non si copiano su OSM senza
# controllo; con la revisione la lista diventa nostra e il consiglio può avere Fix with JOSM).
# Scarta i nomi di più specie, quelli che sono anche il nome di un genere (genus_names e genus_of_names di
# whitelist.json, etichette e alias dei generi su Wikidata) e quelli che sembrano scientifici. Il confronto con i
# valori di OSM ignora maiuscole, trattini e spazi (Stiel-Eiche = Stieleiche).
# Scrive .claude/nomi-<lingua>-candidati.txt: per ogni valore di species:<lingua> su OSM (dal più usato) la specie
# proposta, oppure il motivo per cui non c'è. Uso (dalla cartella del repository):
#   python -I scripts/names_candidates.py de
import re, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import requests
import fetch_trees as ft

ROOT = Path(__file__).resolve().parent.parent
TAGINFO = "https://taginfo.openstreetmap.org/api/4/key/values"


def norm(n):
    """Nome per il confronto: minuscole, senza trattini, spazi e apostrofi (Stiel-Eiche = Stieleiche)."""
    return re.sub(r"[-\s'’]", "", n.casefold())


def wd_names(values, lang, by="item"):
    """{QID o nome scientifico: [etichetta e alias nella lingua]}. by="item": values sono QID; by="genus": values sono
    nomi scientifici di generi (P225 con rango genere, Q34740)."""
    out = {}
    for i in range(0, len(values), ft.WD_BATCH):
        batch = values[i:i + ft.WD_BATCH]
        if by == "item":
            head = f"VALUES ?item {{ {' '.join('wd:' + q for q in batch)} }} BIND(STR(?item) AS ?key)"
        else:
            vals = " ".join('"' + g.replace('"', '') + '"' for g in batch)
            head = f"VALUES ?key {{ {vals} }} ?item wdt:P225 ?key; wdt:P105 wd:Q34740."
        rows = ft.wdqs(f"""SELECT ?key ?n WHERE {{ {head}
          {{ ?item rdfs:label ?n }} UNION {{ ?item skos:altLabel ?n }} FILTER(LANG(?n) = "{lang}") }}""")
        for b in rows:
            k = b["key"]["value"].rsplit("/", 1)[-1]
            out.setdefault(k, []).append(b["n"]["value"].strip())
        print(f" Wikidata ({by}): {min(i + ft.WD_BATCH, len(values))}/{len(values)}")
        time.sleep(1)
    return out


def taginfo_values(key):
    """[(valore, usi)] di una chiave su Taginfo, dal più usato."""
    out, page = [], 1
    while True:
        r = requests.get(TAGINFO, timeout=60, headers=ft.HEADERS, params={
            "key": key, "page": page, "rp": 999, "sortname": "count", "sortorder": "desc"})
        r.raise_for_status()
        d = r.json()
        out += [(x["value"], x["count"]) for x in d["data"]]
        if page * 999 >= d["total"]:
            return out
        page += 1
        time.sleep(1)


def main():
    lang = sys.argv[1] if len(sys.argv) > 1 else "de"
    wl = ft._WL
    # specie: QID -> nome scientifico (genere ed epiteto)
    species = {}
    for s, v in ft.load_json(ft.HERE / "species_list.json", "species").items():
        if v.get("wikidata"):
            species.setdefault(v["wikidata"], s)
    for q, e in ft.WD_TAXA.items():
        if e.get("taxon") and "Q7432" in e.get("ranks", []) and e.get("names") and q not in species:
            if ft.two_words(n := e["names"][0]):
                species[q] = n
    sp_names = wd_names(sorted(species), lang)
    genera = sorted({s.split()[0] for s in species.values()} | {g for g, _ in ft.GENUS_REF.values()})
    g_names = wd_names(genera, lang, by="genus")

    # nomi dei generi: non dicono la specie
    genus_of = {}
    for g, names in g_names.items():
        for n in names:
            genus_of.setdefault(norm(n), set()).add(g)
    for d in (wl.get("genus_names", {}).get(lang, {}), wl.get("genus_of_names", {}).get(lang, {})):
        for n, g in d.items():
            genus_of.setdefault(norm(n), set()).add(g)
    for (l, n), g in ft.GENUS_NAMES.items():
        if l == lang:
            genus_of.setdefault(norm(n), set()).add(g)

    # nome -> specie
    by_name, forms = {}, {}
    for q, names in sp_names.items():
        s = species[q]
        for n in names:
            w = n.split()
            if not n or "×" in n or ft.binomial(n) == ft.binomial(s) or (w and w[0].casefold() in ft.KNOWN_GENERA):
                continue
            by_name.setdefault(norm(n), set()).add(ft.SYNONYMS.get(ft.norm_species(s), s))
            forms.setdefault(norm(n), n)
    done = {norm(n): s for n, s in wl.get("species_names", {}).get(lang, {}).items()}

    rows, add = [], []
    for v, c in taginfo_values(f"species:{lang}"):
        k = norm(ft.SP_SUFFIX.sub("", v.strip()))
        if k in done:
            why = f"già in whitelist: {done[k]}"
        elif k in genus_of:
            why = f"genere: {', '.join(sorted(genus_of[k]))}"
        elif k not in by_name:
            why = "-"
        elif len(by_name[k]) > 1:
            why = f"più specie: {', '.join(sorted(by_name[k]))}"
        else:
            s = next(iter(by_name[k]))
            why = f"=> {s}"
            add.append((v.strip(), s, c))
        rows.append(f"{c}\t{v}\t{why}")
    out = ROOT / ".claude" / f"nomi-{lang}-candidati.txt"
    out.write_text("\n".join(rows) + "\n", encoding="utf-8")
    tot = sum(c for _, _, c in add)
    print(f"{len(sp_names)} specie con nomi, {len(rows)} valori di species:{lang} su OSM, "
          f"{len(add)} con una specie proposta ({tot} usi) -> {out}")


if __name__ == "__main__":
    main()
