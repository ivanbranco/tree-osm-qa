#!/usr/bin/env python3
"""Elenco «raw» di tutte le specie e i generi degli alberi delle regioni (pagina species/all.html, collegata dal piè di
pagina dell'elenco delle schede, species/index.html).

Legge data/regions/*.geojson.gz e scrive data/species_all.json (parte «other» della release) e una riga in data/news.json,
per la scheda «Feed» (news.py). Lo lancia l'Action «Update raw species list» una volta al mese, dopo «Update reference
lists», o a mano. Sul PC:

    python.exe -I scripts\\build_species_all.py

Come si costruisce l'elenco (scelte di Ivan, 17/12/2026):
- conta solo species=* e, per gli alberi senza species, genus=*; non i ceppi;
- un valore di species senza errori va nella riga della sua specie: il nome della lista wiki se è nella lista, anche
  come sinonimo di scripts/whitelist.json o come ibrido scritto senza × (gli stessi gruppi dei check, GROUP_NAME),
  altrimenti il nome stesso; le scritture che si confrontano uguali (norm_species: x/×, maiuscole, spazi, virgolette)
  vanno insieme. Le scritture diverse dal nome della riga sono sotto-voci, ognuna con il suo conteggio;
- un valore con un errore sul nome (⚠) che propone un altro nome (la correzione di Fix with JOSM: sp_fix, sp_clean,
  sp_hyb, sp_full, sp_sci, sp_genus, sp_as_genus…) è una sotto-voce del nome proposto (una specie o la riga «solo
  genere»); senza proposta è una riga a sé, allo stesso livello delle specie, o in fondo («Altri valori») se il primo
  nome non è un genere noto;
- le sottospecie, varietà e cultivar di taxon:subspecies, taxon:variety e taxon:cultivar (o variety, cultivar) sono
  rientrate sotto la specie (o la riga «solo genere»), senza segni; un valore con una sola sottospecie, varietà o
  cultivar dentro species e senza errori (consiglio sp_base / sp_gen, ⓘ, o nessun segno se la mappa non la riconosce,
  «var. Pyramidalis») è una sotto-voce di quella forma, dove la sposta la correzione (18/12/2026), e conta nella
  forma e nella specie; gli altri valori con più di genere ed epiteto sono righe a sé allo stesso livello delle specie;
- le sotto-voci di species=* che sono sinonimi del nome della riga (synonyms di scripts/whitelist.json) hanno
  l'etichetta «syn.»; quelle di taxon=* e genus=* no;
- taxon=* è una sotto-voce del nome che propone il consiglio o, senza proposta, della specie (della lista) delle sue
  prime due parole anche se dopo c'è altro («Acer pseudoplatanus f. atropurpureum», 18/12/2026), se no del genere;
- i segni sono quelli della mappa: ⚠ per gli errori sulla forma del nome (FORM_CODES: solo quelli che dipendono dal
  valore, non i confronti con altri tag), ⓘ per i consigli sul nome (sp_base, sp_gen, hint_hx, hint_sy, hint_nl e il
  segno di ibrido scritto «x», che la pagina calcola da sola). Si calcolano rifacendo i check di fetch_trees.py sul solo
  valore (con la posizione del primo albero che lo ha), così sono gli stessi per tutti gli alberi con quel nome.
"""
import collections
import datetime
import gzip
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import fetch_trees as ft  # noqa: E402
import news  # noqa: E402

OUT = ft.DATA / "species_all.json"
SPECIES_INDEX = ROOT / "species" / "index.json"
# errori sulla forma del valore di species o genus (gruppo «name» del menu errori, ISSUE_GROUPS in index.html), senza
# quelli che confrontano più tag (genus_mismatch, name_taxon_*, species_lang_*, taxon_*, name_botanical)
FORM_CODES = {"species", "species_lowercase", "species_typo", "species_epithet_case", "species_hybrid_end",
              "species_common_name", "species_unidentified", "species_truncated", "species_author",
              "species_parentheses", "species_genus_abbr", "not_a_tree", "underscore", "multiple_values",
              "tag_in_value", "not_latin", "placeholder_value", "stump_taxon", "genus", "genus_lowercase",
              "genus_typo", "genus_family", "genus_common_name"}
# proprietà dei check con il nome proposto: prima le specie, poi i generi
SP_TARGETS = ("sp_fix", "sp_clean", "sp_hyb", "sp_full", "sp_binom", "g_sp")
GENUS_TARGETS = ("sp_as_genus", "sp_cn_genus", "sp_common_genus", "sp_genus", "g_typo", "g_common")
LIST_NAME = {ft.norm_species(k): k for k in ft._LIST}
# tag delle forme sotto la specie, elencate sotto di lei in quest'ordine: sottospecie, varietà, cultivar
INFRA_TAGS = (("s", ("taxon:subspecies",)), ("v", ("taxon:variety", "variety")), ("c", ("taxon:cultivar", "cultivar")))
RANK_WORDS = {"s": ("subsp.", "subsp", "ssp.", "ssp"), "v": ("var.", "var")}


def infra_label(kind, value):
    """Il nome della forma senza genere, epiteto e rango («Pinus nigra subsp. laricio» e «subsp. laricio» ->
    «laricio»; la cultivar senza virgolette): la pagina aggiunge «subsp.», «var.» o le virgolette."""
    v = value.strip().strip("'\"‘’“”")
    words = v.split()
    ranks = RANK_WORDS.get(kind, ())
    if any(w.casefold() in ranks for w in words):
        words = words[[w.casefold() in ranks for w in words].index(True) + 1:]
    return " ".join(words) or v


class Count:
    """Alberi e regioni di un valore."""
    __slots__ = ("n", "regions", "pos", "qids")

    def __init__(self):
        self.n, self.regions, self.pos, self.qids = 0, set(), None, collections.Counter()

    def add(self, region, pos, qid=None):
        self.n += 1
        self.regions.add(region)
        if self.pos is None:
            self.pos = pos
        if qid:
            self.qids[qid] += 1


def read_regions():
    """(species -> Count, genus senza species -> Count, (species o genus, rango, forma) -> Count, taxon -> Count di
    tutti gli alberi con quel taxon, taxon -> Count dei soli alberi senza species né genus, regioni lette)."""
    sp_c, g_c, cv_c, tx_c, tx_only = (collections.defaultdict(Count) for _ in range(5))
    files = sorted(p for p in (ft.DATA / "regions").glob("*.geojson.gz") if not p.name.endswith(".min.geojson.gz"))
    for i, path in enumerate(files):
        region = path.name[:-len(".geojson.gz")]
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            feats = json.load(fh).get("features", [])
        for f in feats:
            p = f["properties"]
            if p.get("stump"):
                continue
            sp, g = str(p.get("species") or "").strip(), str(p.get("genus") or "").strip()
            pos = f["geometry"]["coordinates"]
            # taxon=* di tutti gli alberi, anche con species o genus (scelta di Ivan, 17/12/2026): sotto-voce del nome
            # che il consiglio propone; nei totali contano solo gli alberi che non hanno né species né genus
            if tx := str(p.get("taxon") or "").strip():
                tx_c[tx].add(i, pos)
                if not sp and not g:
                    tx_only[tx].add(i, pos)
            if not sp and not g:
                continue
            (sp_c[sp] if sp else g_c[g]).add(i, pos, p.get("sp_q"))
            # sottospecie, varietà e cultivar nei loro tag: "s", "v", "c"
            for kind, keys in INFRA_TAGS:
                if v := next((str(p[k]).strip() for k in keys if str(p.get(k) or "").strip()), ""):
                    cv_c[("s" if sp else "g", sp or g, kind, v)].add(i, pos)
        print(f"{i + 1}/{len(files)} {region}: {len(feats)} alberi", flush=True)
    return sp_c, g_c, cv_c, tx_c, tx_only, len(files)


def canon_species(name):
    """Nome della lista wiki (anche da un sinonimo o da un ibrido senza ×) o None."""
    n = ft.norm_species(name)
    return ft.GROUP_NAME.get(n) or ft.SYNONYMS.get(n) or LIST_NAME.get(n)


def genus_name(word):
    """Il genere come lo scrivono le liste wiki, se è noto; altrimenti la parola con l'iniziale maiuscola."""
    w = word.lstrip("×").strip()
    ref = ft.GENUS_REF.get(w.casefold())
    return ref[0].lstrip("× ") if ref else w[:1].upper() + w[1:]


def known_genus(word):
    return word.lstrip("×").strip().casefold() in ft.KNOWN_GENERA


def genus_like(word):
    """Un genere noto o una parola con la forma di un genere (maiuscola e poi solo lettere minuscole o trattini): gli
    altri valori («+Pyrocydonia danieli», «? duplicate?») vanno in fondo, tra gli altri valori."""
    w = word.lstrip("×").strip()
    return known_genus(w) or (len(w) > 1 and w[0].isupper() and w[1:].replace("-", "").isalpha() and w[1:].islower())


def first_word(name):
    words = ft.name_words(name)
    return words[0] if words else ""


def x_sign(value):
    """Segno di ibrido scritto con la lettera x come parola a sé (consiglio calcolato dalla pagina)."""
    return any(w in ("x", "X") for w in value.split())


def with_times(value):
    """Il valore con il segno × al posto della x scritta come parola a sé (la proposta del consiglio della pagina)."""
    return " ".join("×" if w in ("x", "X") else w for w in value.split())


def infra_fix(h):
    """La correzione del consiglio sp_base / sp_gen: species (o genus) senza la cultivar, varietà o sottospecie, e i
    tag taxon:* che la tengono."""
    parts = [f"species={h['sp_base']}" if h.get("sp_base") else f"genus={h['sp_gen']}"]
    parts += [f"taxon:subspecies={h['sp_ssp']}"] if h.get("sp_ssp") else []
    parts += [f"taxon:variety={h['sp_var']}"] if h.get("sp_var") else []
    parts += [f"taxon:cultivar={h['sp_cv']}"] if h.get("sp_cv") else []
    return " + ".join(parts)


def classify_species(value, pos):
    """(segno "w"/"i"/"", tipo, nome, spiegazione): tipo "s" sotto-voce o riga della specie nome, "g" sotto-voce della
    riga «solo genere» del genere nome, "x" riga a sé nel genere nome, "o" in fondo, tra gli altri valori.
    Spiegazione (per il passaggio del mouse sul segno): {"k": codici degli errori (FORM_CODES) o dei consigli ("cv",
    "hx", "sy", "nl", "x"), "p": la correzione proposta, scritta come tag}."""
    t = {"natural": "tree", "species": value}
    iss, props = ft.checks(t, pos)
    if codes := sorted(FORM_CODES & set(iss)):
        info = {"k": codes}
        for k in SP_TARGETS:
            if props.get(k):
                return "w", "s", props[k], {**info, "p": f"species={props[k]}"}
        if props.get("sp_sci") and ("species_epithet_case" in iss or props.get("sp_cn_sp")
                                    or len(ft.name_words(props["sp_sci"])) >= 2):
            return "w", "s", props["sp_sci"], {**info, "p": f"species={props['sp_sci']}"}
        for k in GENUS_TARGETS:
            if props.get(k):
                return "w", "g", props[k], {**info, "p": f"genus={props[k]}"}
        # senza proposta, ma con il nome di una specie della lista scritto in un altro modo (species_lowercase:
        # «quercus robur»): sotto-voce di quella specie
        if canon_species(value):
            return "w", "s", value, info
        # solo il genere in minuscolo, fuori dalla lista («araucaria imbricata»: la mappa non propone la correzione):
        # sotto-voce della stessa specie con la maiuscola, se lì finirebbe come sotto-voce o riga della specie
        if codes == ["species_lowercase"] and value[:1].islower() and known_genus(first_word(value)):
            up = classify_species(value[:1].upper() + value[1:], pos)
            if up[1] == "s":
                return "w", "s", up[2], info
        fw = first_word(value)
        return ("w", "x", genus_name(fw), info) if fw and known_genus(fw) else ("w", "o", "", info)
    hints = ft.hint_props(t, None, pos)
    if hints.get("sp_base") or hints.get("sp_gen"):
        return "i", "x", genus_name(first_word(hints.get("sp_base") or hints["sp_gen"])), \
            {"k": ["cv"], "p": infra_fix(hints)}
    info = {}
    if hints.get("hint_hx"):
        info = {"k": ["hx"], "p": f"species={hints['hint_hx']}"}
    elif hints.get("hint_sy"):
        key = "taxon:variety" if " var. " in hints["hint_sy"] else "taxon:subspecies"
        info = {"k": ["sy"], "p": f"species={ft.syn_base(hints['hint_sy'])} + {key}={hints['hint_sy']}"}
    elif x_sign(value):
        info = {"k": ["x"], "p": f"species={with_times(value)}"}
    if hints.get("hint_nl"):
        info = {**info, "k": info.get("k", []) + ["nl"]}
    mark = "i" if info else ""
    if not canon_species(value) and not genus_like(first_word(value)):
        return mark, "o", "", info
    # un nome fuori dalla lista con altro dopo genere ed epiteto (cultivar senza virgolette dopo un ibrido scritto «x»,
    # «Platanus acerifolia x Tremonia»): riga a sé, come le cultivar dentro species
    if not canon_species(value) and len(ft.name_words(value)) > 2:
        return mark, "x", genus_name(first_word(value)), info
    return mark, "s", value, info


def classify_genus(value, pos):
    """Come classify_species, per genus=* senza species."""
    iss, props = ft.checks({"natural": "tree", "genus": value}, pos)
    if codes := sorted(FORM_CODES & set(iss)):
        info = {"k": codes}
        if props.get("g_sp"):
            return "w", "s", props["g_sp"], {**info, "p": f"species={props['g_sp']}"}
        for k in GENUS_TARGETS:
            if props.get(k):
                return "w", "g", props[k], {**info, "p": f"genus={props[k]}"}
        # genus_lowercase («quercus»): sotto-voce della riga del genere
        words = ft.genus_words(value)
        if len(words) == 1 and known_genus(words[0]):
            return "w", "g", words[0], {**info, "p": f"genus={genus_name(words[0])}"}
        return "w", "o", "", info
    info = {"k": ["x"], "p": f"genus={with_times(value)}"} if x_sign(value) else {}
    mark = "i" if info else ""
    return (mark, "g", value, info) if genus_like(value) else (mark, "o", "", info)


def classify_taxon(value, pos):
    """Come classify_species, per taxon=*: sulla mappa ha sempre un consiglio (ⓘ); se il valore è una specie o un genere
    delle liste, o ha la forma del nome di una specie (taxon_precise, consiglio hint_tx), la correzione lo sposta in
    species o genus e toglie taxon: sotto-voce di quel nome. Gli altri dove andrebbero in species=*, ma solo sotto
    un genere noto; il resto in fondo."""
    t = {"natural": "tree", "taxon": value}
    tp, ti = ft.taxon_precise(t), ft.taxon_infra(t)
    # "tx": con la correzione (sposta il nome e toglie taxon), "txs": sottospecie, che va in species e taxon:subspecies
    # (consiglio tx_base), "tx0": solo il consiglio, senza una proposta
    if tp:
        info = {"k": ["tx"], "p": f"{tp[0]}={tp[1]}"}
    elif ti:
        info = {"k": ["txs"], "p": infra_fix({"sp_base": ti[0], "sp_ssp": ti[2], "sp_var": ti[3], "sp_cv": ti[4]})}
    else:
        info = {"k": ["tx0"]}
    if tp and len(tp) == 2:      # una specie o un genere delle liste
        return "i", ("s" if tp[0] == "species" else "g"), tp[1], info
    # gli altri valori dove andrebbero in species=* (un nome scritto male sotto quello proposto, una cultivar sotto la
    # sua specie, un genere seguito da altro sotto il genere), con la proposta solo se la mappa la dà
    _, kind, name, _ = classify_species(value, pos)
    if kind == "x":
        infra = infra_of(value)
        base = infra[0] if infra and len(ft.name_words(infra[0])) > 1 else loose_species(value)
        kind, name = ("s", base) if base else ("g", name)
    # solo sotto un genere noto: taxon=* ha anche nomi comuni e cultivar («Goldrenette», «Giant Sequoia»), che non
    # devono diventare generi
    if kind in ("s", "g") and not known_genus(first_word(name) if kind == "s" else name):
        kind, name = "o", ""
    return "i", kind, name, info


def infra_of(name):
    """ft.species_infra, anche con il rango e il nome dopo scritti con la maiuscola («Olea europaea Var. Sylvestris»): qui serve
    solo a mettere il nome sotto la sua specie, non a proporre una correzione."""
    if ft.split_author(name)[1]:      # con l'autore (la correzione dell'epiteto lo lascia): senza
        name = ft.split_author(name)[0]
    return ft.species_infra(name) or ft.species_infra(
        re.sub(r"(?<=\s)(var|subsp|ssp)(\.?\s+)(\w[\w-]*)", lambda m: m.group(1).lower() + m.group(2) + m.group(3).lower(),
               name, flags=re.I))


def loose_species(value):
    """Genere ed epiteto all'inizio di un nome che infra_of non scioglie (una forma «f.», virgolette doppie in fondo:
    «Acer pseudoplatanus f. atropurpureum», «Acer saccharinum 'Laciniatum Wieri''» -> «Acer pseudoplatanus», «Acer
    saccharinum»); None se genere ed epiteto non sono una specie della lista (anche sinonimo), con un segno di ibrido
    o se dopo c'è un altro genere noto. Solo per mettere taxon=* sotto la sua specie."""
    words = value.split()
    if len(words) < 3 or any(w.strip("()") in ("x", "X", "×") or w.startswith("×") for w in words):
        return None
    if any(known_genus(w.strip("'\"‘’“”,;()")) and w[:1].isupper() for w in words[2:]):
        return None
    return canon_species(f"{words[0]} {words[1]}")


def infra_form(value):
    """(specie o genere, "s"|"v"|"c", nome della forma) se value è una specie (o un genere) con una sola sottospecie,
    varietà o cultivar («Ostrya carpinifolia var. Pyramidalis» -> ("Ostrya carpinifolia", "v", "Pyramidalis")); None
    altrimenti, anche con il genere abbreviato."""
    infra = infra_of(value)
    if not infra or infra[3]:
        return None
    base, var, cv, _, ssp = infra
    forms = [(k, v) for k, v in (("s", ssp), ("v", var), ("c", cv)) if v]
    if len(forms) != 1:
        return None
    kind, v = forms[0]
    label = infra_label(kind, v)
    # come è scritta nel valore («var. Pyramidalis»: infra_of la legge in minuscolo)
    label = next((w for w in value.split() if w.casefold() == label.casefold()), label)
    return base, kind, label


def species_key(name):
    """Chiave della riga di una specie: il nome della lista o il nome normalizzato; per un nome con sottospecie,
    varietà o cultivar la specie senza (se è nella lista). Senza l'autore: la correzione dell'epiteto lo lascia
    («Acer Campestre L.» -> «Acer campestre L.», riga di Acer campestre)."""
    if ft.split_author(name)[1]:
        name = ft.split_author(name)[0]
    if c := canon_species(name):
        return ft.norm_species(c), c
    infra = infra_of(name)
    if infra and (c := canon_species(infra[0])):
        return ft.norm_species(c), c
    return ft.norm_species(name), None


def main():
    sp_c, g_c, cv_c, tx_c, tx_only, n_regions = read_regions()
    names = {k: ft.load_json(ft.SPECIES_NAMES_DIR / f"{k}.json") for k in ("it", "en")}
    pages = {r["name"]: r["slug"] for r in (ft.load_json(SPECIES_INDEX).get("list") or [])}
    # righe: specie -> {"list": nome della lista o None, "vals": [(etichetta, Count, segno, nome della riga)]};
    # generi -> valori. Un valore che finisce nella riga dell'altro tag ha il tag davanti: «species=Platanus» nella riga
    # «solo genere», «genus=Cedrus libani» nella specie
    spg = collections.defaultdict(lambda: {"list": None, "vals": [], "cv": collections.defaultdict(list)})
    gng = collections.defaultdict(lambda: {"vals": [], "cv": collections.defaultdict(list)})
    xrows, other = collections.defaultdict(list), []
    where = {}    # ("s"|"g", valore) -> dove sono finite le cultivar dei suoi alberi
    for tag, counts, classify in (("s", sp_c, classify_species), ("g", g_c, classify_genus)):
        for value, c in counts.items():
            mark, kind, name, info = classify(value, c.pos)
            if kind == "s":
                key, lst = species_key(name)
                spg[key]["list"] = spg[key]["list"] or lst
                spg[key]["vals"].append((value if tag == "s" else f"genus={value}", c, mark, name, info, c))
                where[(tag, value)] = ("s", key)
            elif kind == "g":
                gk = genus_name(name).casefold()
                gng[gk]["vals"].append((value if tag == "g" else f"species={value}", c, mark, name, info, c))
                where[(tag, value)] = ("g", gk)
            elif kind == "x" and mark != "w" and (form := infra_form(value)):
                # una sola forma (sottospecie, varietà o cultivar) scritta dentro species, senza errori: sotto quella forma
                # nella riga della sua specie (o nella riga «solo genere»), dove la sposta la correzione (scelta di Ivan,
                # 18/12/2026), come i nomi scritti male sotto il nome proposto
                base, fkind, label = form
                if len(ft.name_words(base)) > 1:
                    key, lst = species_key(base)
                    grp = spg[key]
                    grp["list"], grp["base"] = grp["list"] or lst, grp.get("base") or base
                    where[(tag, value)] = ("s", key)
                else:
                    grp = gng[genus_name(base).casefold()]
                    where[(tag, value)] = ("g", genus_name(base).casefold())
                # con il tag davanti: la riga della forma è quella di taxon:subspecies, taxon:variety o taxon:cultivar
                grp["cv"][(fkind, ft.norm_species(label))].append(
                    (label, c, f"{'species' if tag == 's' else 'genus'}={value}", mark, info))
            elif kind == "x":
                # in ordine dopo la specie di cui è una forma (sottospecie, varietà, cultivar), se è nella lista
                infra = infra_of(value)
                base = species_key(infra[0]) if infra and len(ft.name_words(infra[0])) > 1 else None
                order = [base[1] if base and base[1] else value, value]
                xrows[name.casefold()].append((value, c, mark, order, info))
                where[(tag, value)] = ("s", base[0]) if base else None
            else:
                other.append((value if tag == "s" else f"genus={value}", c, mark, None, info))
    # taxon=*: sotto-voce «taxon=…» del nome proposto, con il conteggio di tutti gli alberi che lo hanno; nei totali
    # della riga e del genere (sesto elemento) solo quelli senza species né genus, che non sono già contati
    for value, c in tx_c.items():
        mark, kind, name, info = classify_taxon(value, c.pos)
        label, tot = f"taxon={value}", tx_only.get(value) or Count()
        if kind == "s":
            key, lst = species_key(name)
            spg[key]["list"] = spg[key]["list"] or lst
            spg[key]["vals"].append((label, c, mark, name, info, tot))
        elif kind == "g":
            gng[genus_name(name).casefold()]["vals"].append((label, c, mark, name, info, tot))
        else:
            other.append((label, c, mark, None, info))
    # sottospecie, varietà e cultivar dei loro tag (taxon:subspecies, taxon:variety, taxon:cultivar…): sotto la riga in
    # cui sono finiti gli alberi; le scritture che si confrontano uguali (maiuscole, spazi, virgolette) insieme
    for (k, value, kind, v), c in cv_c.items():
        dest = where.get((k, value))
        if dest:
            label = infra_label(kind, v)
            (spg if dest[0] == "s" else gng)[dest[1]]["cv"][(kind, ft.norm_species(label))].append((label, c))
    # specie e righe «x» nei generi
    genera = collections.defaultdict(lambda: {"rows": [], "n": 0, "regions": set()})

    def cultivars(cv):
        """Forme sotto la specie [nome, alberi, regioni, "s"|"v"|"c", sotto-voci?]: prima le sottospecie, poi le
        varietà, poi le cultivar, ognuna per numero di alberi. Nella forma gli alberi dei tag (taxon:cultivar…) e quelli
        che la hanno dentro species; questi ultimi sono anche sotto-voci, con il valore intero e il segno."""
        out = []
        for (kind, _), vals in cv.items():
            n = sum(v[1].n for v in vals)
            regs = set().union(*(v[1].regions for v in vals))
            names = collections.Counter()
            for v in vals:
                names[v[0]] += v[1].n
            row = [max(names, key=lambda k: (names[k], k)), n, len(regs), kind]
            inside = [(v[2], v[1], v[3], None, v[4]) for v in vals if len(v) > 2]
            if var := variants(inside, None):
                row.append(var)
            out.append(row)
        return sorted(out, key=lambda r: ("svc".index(r[3]), -r[1], r[0].casefold()))

    def inside_trees(cv):
        """Alberi con la forma dentro species (non contati altrove), con le loro regioni."""
        cs = [v[1] for vals in cv.values() for v in vals if len(v) > 2]
        return sum(c.n for c in cs), set().union(*(c.regions for c in cs))

    def explain(info):
        """Codici e correzione proposta di un segno: [codici] o [codici, correzione]."""
        return [info["k"]] + ([info["p"]] if info.get("p") else [])

    def synonym_of(label, head):
        """Il nome di cui il valore di species=* è un sinonimo nella whitelist, se è quello della riga (head) o, senza
        head, qualunque; None altrimenti, anche per taxon=* e genus=* (scelte di Ivan, 19/12/2026: l'etichetta «syn.»
        della pagina solo sul tag giusto per il nome)."""
        if label.startswith(("taxon=", "genus=")):
            return None
        value = label.split("=", 1)[1] if label.startswith("species=") else label
        name = ft.SYNONYMS.get(ft.norm_species(value))
        return name if name and (head is None or ft.norm_species(name) == ft.norm_species(head)) else None

    def variants(vals, head):
        """Sotto-voci [etichetta, alberi, regioni, segno?, codici?, correzione?, sinonimo di?]: tutte le scritture
        tranne quella della riga. Vale anche per gli altri valori. Il sinonimo (settimo elemento, il nome della
        whitelist) c'è solo per i sinonimi: prima i posti vuoti ("", [], "") se mancano segno e correzione."""
        out = []
        for v in vals:
            if v[0] == head:
                continue
            row = [v[0], v[1].n, len(v[1].regions)] + ([v[2]] + explain(v[4]) if v[2] else [])
            if syn := synonym_of(v[0], head):
                row += ["", [], ""][len(row) - 3:] + [syn]
            out.append(row)
        return sorted(out, key=lambda r: (-r[1], r[0]))

    def put_mark(row, v):
        """Segno, codici ("k") e correzione proposta ("f") di un valore nella riga."""
        if v[2]:
            row["m"], row["k"] = v[2], v[4]["k"]
            if v[4].get("p"):
                row["f"] = v[4]["p"]

    def head_of(vals, lst):
        """Nome della riga: quello della lista o, fuori dalla lista, il nome (anche proposto) degli alberi più numerosi
        tra quelli senza segni."""
        if lst:
            return lst
        weight = collections.Counter()
        mine = [v for v in vals if not v[0].startswith("taxon=")] or vals   # taxon=* solo se non c'è altro
        for v in ([v for v in mine if not v[2]] or mine):
            weight[v[3]] += v[1].n
        return max(weight, key=lambda k: (weight[k], k))

    for key, grp in spg.items():
        vals, lst = grp["vals"], grp["list"]
        # una specie che c'è solo con una forma dentro species: il nome della specie senza la forma
        head = head_of(vals, lst) if lst or vals else grp["base"]
        n_in, regs_in = inside_trees(grp["cv"])
        n = sum(v[5].n for v in vals) + n_in
        regs = set().union(regs_in, *(v[5].regions for v in vals))
        own = [v for v in vals if v[0] == head]
        # una specie che c'è solo in taxon=* di alberi con species o genus: nella riga gli alberi con quel taxon (nel
        # totale del genere restano 0, sono già contati)
        row = {"t": "s", "s": head, "n": n or sum(v[1].n for v in vals),
               "r": len(regs or set().union(*(v[1].regions for v in vals)))}
        if lst:
            row["w"] = 1
        if own:
            put_mark(row, own[0])
        elif not lst and vals and all(v[2] for v in vals):
            # nessuna scrittura senza segni: quello della scrittura più usata, "i" prima di "w"
            put_mark(row, min(vals, key=lambda v: (v[2], -v[1].n)))
        qids = collections.Counter()
        for v in vals + [v for cv in grp["cv"].values() for v in cv if len(v) > 2]:
            qids.update(v[1].qids)
        q = (ft.SPECIES_REF.get(key) or {}).get("wikidata") if lst else None
        q = q or (qids.most_common(1)[0][0] if qids else None)
        if q:
            row["q"] = q
            for lang in ("it", "en"):
                if names[lang].get(q):
                    row[lang] = names[lang][q]
        if head in pages:
            row["p"] = pages[head]
        if var := variants(vals, head):
            row["v"] = var
        if grp["cv"]:
            row["c"] = cultivars(grp["cv"])
        gk = genus_name(first_word(head)).casefold()
        genera[gk]["rows"].append(row)
        genera[gk]["n"] += n
        genera[gk]["regions"] |= regs
    for gk, vals in xrows.items():
        for value, c, mark, order, info in vals:
            row = {"t": "x", "s": value, "n": c.n, "r": len(c.regions), "o": order}
            put_mark(row, (value, c, mark, None, info))
            genera[gk]["rows"].append(row)
            genera[gk]["n"] += c.n
            genera[gk]["regions"] |= c.regions
    for gk, grp in gng.items():
        vals = grp["vals"]
        head = genus_name(gk)
        n_in, regs_in = inside_trees(grp["cv"])
        n = sum(v[5].n for v in vals) + n_in
        regs = set().union(regs_in, *(v[5].regions for v in vals))
        row = {"t": "g", "n": n, "r": len(regs)}
        own = [v for v in vals if v[0] == head]
        if own:
            put_mark(row, own[0])
        if var := variants(vals, head):
            row["v"] = var
        if grp["cv"]:
            row["c"] = cultivars(grp["cv"])
        genera[gk]["rows"].append(row)
        genera[gk]["n"] += n
        genera[gk]["regions"] |= regs
    out_genera = []
    for gk, g in genera.items():
        name = genus_name(gk)
        # prima la riga «solo genere», poi specie e righe a sé in ordine alfabetico (le cultivar scritte in species
        # vengono così subito dopo la loro specie)
        def order(r):
            fold = lambda s: " ".join(s.replace("×", " ").casefold().split())
            base, value = r.get("o") or [r.get("s", ""), ""]
            return r["t"] != "g", fold(base), r["t"] == "x", fold(value)
        rows = sorted(g["rows"], key=order)
        for r in rows:
            r.pop("o", None)
        out_genera.append({"g": name, **({"w": 1} if gk in ft.GENUS_REF else {}), "n": g["n"],
                           "r": len(g["regions"]), "rows": rows})
    out_genera.sort(key=lambda g: g["g"].casefold())
    other_rows = variants(other, None)
    total = sum(c.n for d in (sp_c, g_c, tx_only) for c in d.values())
    data = {"date": datetime.date.today().isoformat(), "regions": n_regions, "trees": total,
            "genera": out_genera, "other": other_rows}
    OUT.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    news.add(news.DATA, list=1)
    n_sp = sum(1 for g in out_genera for r in g["rows"] if r["t"] == "s")
    print(f"{OUT.name}: {len(out_genera)} generi, {n_sp} specie, {len(other_rows)} altri valori, {total} alberi, "
          f"{OUT.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
