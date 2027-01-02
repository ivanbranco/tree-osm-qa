#!/usr/bin/env python3
"""Riepilogo di quello che è da allineare nel sito, da lanciare a mano ogni tanto:

    python.exe -I scripts\\status.py

Non scrive niente nel repository: confronta i file tra loro. Rete: la release «data» (gli archivi dei dati), il
catalogo di SeedThree su GitHub (le specie che ha, alla versione di seedthree/species.json), letto da seedthree/vendor/
quando c'è, il planet di QLever e i tag dei changeset del feed dall'API di OSM. Gruppi:

- dati sul PC: parti di data/ più vecchie della release «data» (scripts/data_release.py download), file cambiati sul PC;
  le regioni vecchie solo come informazione (i controlli non le leggono);
- iNaturalist: specie di INAT_TAXA (index.html) senza data/inat/<scheda>.json, regioni mai contate, conteggi vecchi,
  colori delle regioni da ricalcolare (dati della regione cambiati dopo il calcolo: fetch_inat_todo.py --classes),
  data/inat/all/ diverso dai file delle specie (fetch_inat_todo.py --all); i conteggi li fa l'Action «Update
  iNaturalist counts», i colori anche «Update tree data»;
- schede delle specie: nel modello vecchio (scripts/species_template.html è cambiato) o generate da molto;
- frasi sugli anni: date di «Più vecchio» (regioni e schede) senza una voce in scripts/year_events.json, schede da
  rifare per le voci aggiunte dopo;
- SeedThree: specie del catalogo con una scheda ma senza disegno (seedthree/species.json), disegni non cotti;
- traduzioni (i18n/): frasi mancanti, da tradurre, da ricontrollare, non più usate (come scripts/i18n_missing.py);
- regioni con i dati vecchi;
- regioni modificate dopo l'ultimo aggiornamento: changeset di DendrOSM (slug in source=*) e foto aggiunte con
  MapComplete (scripts/edited_regions.py; le aggiorna ogni notte «Update tree data» con "edited");
- calcoli locali con QLever (Più isolato, Dentro un edificio, Accesso dell'area) mai fatti, vecchi o fatti su un
  planet di QLever più vecchio di quello di adesso, file di qlever/ diversi da quelli allegati alla release «data»;
- liste di riferimento (Action «Update reference lists») aggiornate da molto;
- dati che si rifanno una volta al mese, vecchi o mancanti: elenco completo delle specie, foto nelle schede delle specie,
  numeri mondiali e città della Dashboard;
- fotografi del mese (Feed): lo stesso nome scritto in modi diversi e non unito in scripts/photo_authors.json;
- ± delle circonferenze prese con il telefono diverso dalle prove con il metro (trunk-test/);
- plugin Every Door non allineato alle liste di riferimento.

Per ogni gruppo: ✓ se è a posto, altrimenti cosa manca e il comando da lanciare.
"""
import contextlib
import datetime
import io
import json
import re
import sys
import unicodedata
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
OLD_DAYS = 30          # giorni: oltre, conteggi, regioni e schede sono «vecchi»
INAT_HOURS = 4         # ore di conteggi di un lancio di «Update iNaturalist counts» (INAT_MINUTES in update-inat.yml)
# colori delle regioni e file di tutte le specie: li rifà «Update tree data» dopo ogni aggiornamento di regioni
INAT_CLASSES_FIX = ("lo fa «Update tree data» dopo il prossimo aggiornamento; subito: Action «Update iNaturalist "
                    "counts» con la spunta «only_classes»")
TODAY = datetime.date.today()
problems = 0


def days(iso):
    return (TODAY - datetime.date.fromisoformat(iso[:10])).days


def group(title, lines, fix=None):
    """Stampa un gruppo: ✓ se lines è vuota, se no le righe e il comando."""
    global problems
    if not lines:
        print(f"✓ {title}")
        return
    problems += 1
    print(f"\n✗ {title}")
    for line in lines:
        print(f"  - {line}")
    if fix:
        print(f"  → {fix}")
    print()


def short(items, n=8):
    items = list(items)
    return ", ".join(items[:n]) + (f" e altre {len(items) - n}" if len(items) > n else "")


# ---------------------------------------------------------------- dati sul PC
def local_data():
    """data/ del PC confrontata con la release «data» (scripts/data_release.py): i controlli qui sotto leggono i dati
    del PC, che con una parte più vecchia della release darebbero risultati vecchi."""
    import data_release as d
    state = d.local_state()
    if state is None:
        group("Dati sul PC (release «data»)", ["release non letta (GitHub non risponde?): i controlli usano i dati del PC"])
        return
    if state == "missing":
        group("Dati sul PC (release «data»)", ["la release «data» non c'è ancora"],
              "la crea l'Action «Publish site» al primo push con scripts/data_release.py")
        return
    old_parts, changed = state
    # i controlli qui sotto leggono solo le parti piccole (inat, other); le regioni (~360 MB, cambiano quasi ogni
    # notte) servono solo a schede, calcoli QLever e SeedThree: vecchie non sono un problema, solo un'informazione
    small = [(p, why) for p, why in old_parts if p != "regions"]
    group("Dati sul PC (release «data»)", [f"{p}: {why}" for p, why in small],
          "Strumenti.bat, voce 1 (le scarica da sola) o 4, o: python.exe -I scripts\\data_release.py download "
          "--parts inat,other" if small else None)
    for p, why in old_parts:
        if p == "regions":
            print(f"  (regioni: {why}; aggiornate servono solo per schede delle specie, calcoli QLever e SeedThree: "
                  "le scaricano le voci 4, 5 e 6 se rispondi s)")
    if changed:
        print(f"  ({len(changed)} file di data/ cambiati sul PC dopo il download, es. {short(changed, 3)}: "
              "il download li rimette come nella release)")


# ---------------------------------------------------------------- iNaturalist
def inat_todo():
    """(specie mai contate, {specie: regioni mai contate}, {specie: regioni contate più di OLD_DAYS giorni fa})."""
    import fetch_inat_todo as f
    regions = sorted(json.loads((ROOT / "data/index.json").read_text(encoding="utf-8"))["regions"])
    missing, partial, old = [], {}, {}
    for page in f.INAT_SPECIES:
        p = ROOT / "data/inat" / f"{page}.json"
        if not p.exists():
            missing.append(page)
            continue
        d = json.loads(p.read_text(encoding="utf-8"))
        dates = d.get("dates") or {}
        never = [r for r in regions if r not in dates]
        if never:
            partial[page] = never
        stale = [r for r, x in dates.items() if days(x) > OLD_DAYS]
        if stale:
            old[page] = stale
    return missing, partial, old


def inat():
    import fetch_inat_todo as f
    missing, partial, old = inat_todo()
    lines = []
    if missing:
        lines.append(f"{len(missing)} specie mai contate: {' '.join(missing)}")
    for page, rs in partial.items():
        lines.append(f"{page}: {len(rs)} regioni mai contate ({short(rs, 6)})")
    for page, rs in old.items():
        lines.append(f"{page}: {len(rs)} regioni contate più di {OLD_DAYS} giorni fa")
    fix = None
    if missing or partial or old:
        fix = ("Action «Update iNaturalist counts» con i campi vuoti: conta queste, una specie dopo l'altra, per al "
               f"massimo {INAT_HOURS} ore (se non bastano, si rilancia)")
    group("iNaturalist: conteggi delle specie", lines, fix)
    # colori delle regioni nella vista d'insieme («best»): da ricalcolare se i dati della regione sono cambiati
    idx = json.loads((ROOT / "data/index.json").read_text(encoding="utf-8"))["regions"]
    colors = {}
    for page in f.INAT_SPECIES:
        p = ROOT / "data/inat" / f"{page}.json"
        if p.exists():
            rs = f.stale(json.loads(p.read_text(encoding="utf-8")), idx)
            if rs:
                colors[page] = sorted(rs)
    regs = sorted(set().union(*colors.values())) if colors else []
    group("iNaturalist: colori delle regioni", [f"{len(regs)} regioni con i colori da ricalcolare ({short(regs, 6)}), "
                                                f"in {len(colors)} specie"] if regs else [],
          INAT_CLASSES_FIX if regs else None)
    # file di ?inat=all (data/inat/all/, write_all): le specie e la somma per regione come nei file delle specie
    files = {p: json.loads((ROOT / "data/inat" / f"{p}.json").read_text(encoding="utf-8"))
             for p in f.INAT_SPECIES if (ROOT / "data/inat" / f"{p}.json").exists()}
    summ = ROOT / "data/inat/all/summary.json"
    s = json.loads(summ.read_text(encoding="utf-8")) if summ.exists() else {}
    tot = {}
    for d in files.values():
        for r, n in (d.get("regions") or {}).items():
            tot[r] = tot.get(r, 0) + n
    off = files and (sorted(s.get("pages") or []) != sorted(files) or (s.get("regions") or {}) != tot)
    group("iNaturalist: file di tutte le specie", ["data/inat/all/ non corrisponde ai file delle specie"] if off else [],
          INAT_CLASSES_FIX if off else None)


# ---------------------------------------------------------------- schede delle specie
def pages():
    import build_species as b
    tpl = b.TEMPLATE.read_text(encoding="utf-8")
    old_tpl, old_data, old_fields = [], [], []
    for p in sorted(b.OUT_DIR.glob("*.html")):
        d = b.page_data(p)
        if not d:
            continue
        src = p.read_text(encoding="utf-8")
        # la pagina come sarebbe nel modello di oggi, con i suoi dati e la sua intestazione
        try:
            m = re.search(r'<meta property="og:url" content="(.*?)">\n(.*?)<meta name="twitter:card" content="(.*?)">', src, re.S)
            new = (tpl.replace("{{DATA}}", re.search(r'<script type="application/json" id="data">(.*?)</script>', src, re.S).group(1))
                   .replace("{{TITLE}}", re.search(r"<title>(.*?)</title>", src, re.S).group(1))
                   .replace("{{DESC}}", re.search(r'<meta name="description" content="(.*?)">', src, re.S).group(1))
                   .replace("{{URL}}", m.group(1)).replace("{{OG_IMAGE}}", m.group(2)).replace("{{CARD}}", m.group(3)))
        except AttributeError:
            new = None
        if new != src:
            old_tpl.append(p.stem)
        if d.get("updated") and days(d["updated"]) > OLD_DAYS:
            old_data.append((p.stem, days(d["updated"])))
        # dati che lo script di oggi salva e la scheda no (generata prima): quote ("elev", poi "lo"/"hi" per
        # species/records.html), latitudine ("lat" e i record «Più a nord»/«Più a sud»). Si sistemano solo
        # rigenerando la scheda, non rimettendola nel modello
        st = d.get("stats") or {}
        if "elev" not in st or (st["elev"] and "lo" not in st["elev"]) or "lat" not in st:
            old_fields.append(p.stem)
    # specie della lista wiki «Tree species records» (scripts/species_limits.json, nomi con maiuscole in RAW_NAMES)
    # senza una scheda; solo i nomi di specie (due parole o più), non i generi. I nomi di MERGED (Washingtonia
    # robusta) sono varietà di un'altra specie e stanno nella sua scheda
    have = {x["name"].lower() for x in json.loads((ROOT / "species/index.json").read_text(encoding="utf-8"))["list"]}
    no_page = sorted(n for k, n in b.RAW_NAMES.items() if " " in k and k not in have | {m.lower() for m in b.MERGED})
    lines = []
    if no_page:
        lines.append(f"{len(no_page)} specie della lista wiki senza scheda: {', '.join(no_page)}")
    # solo per informazione: la lista wiki «List of Species» (scripts/species_list.json, centinaia di specie)
    ref = json.loads((ROOT / "scripts/species_list.json").read_text(encoding="utf-8"))["species"]
    ref_no = sorted(n for n in ref if n.lower() not in have)
    print(f"  (Schede: {len(ref_no)} delle {len(ref)} specie di «List of Species» senza scheda, es. {short(ref_no, 10)};"
          " la scheda si fa dopo averle aggiunte a «Tree species records»)")
    if old_tpl:
        lines.append(f"{len(old_tpl)} schede nel modello vecchio: {short(old_tpl)}")
    if old_data:
        lines.append(f"{len(old_data)} schede generate più di {OLD_DAYS} giorni fa: "
                     + short(f"{s} ({n} g)" for s, n in sorted(old_data, key=lambda x: -x[1])))
    if old_fields:
        lines.append(f"{len(old_fields)} schede senza dati che lo script ora salva (quote e latitudine per «Record delle specie»): "
                     + short(old_fields))
    fix = None
    if old_data or no_page or old_fields:
        fix = 'python.exe -I scripts\\build_species.py "Nome specie" … (con --keep-isolated se basta il modello)'
    elif old_tpl:
        fix = "rimettere le schede nel modello senza rete, con i dati già dentro (page_data di build_species.py)"
    group("Schede delle specie", lines, fix)


# ---------------------------------------------------------------- frasi sugli anni
def year_events():
    """Date di «Più vecchio» senza una voce in scripts/year_events.json (né per l'anno né per il decennio): nei record
    delle regioni (data/records.json, come il riepilogo dell'Action) e nelle schede delle specie (lista "oldest" della
    pagina, regione "r" per le voci di una nazione). Più le schede con una data che ora ha la voce ma la pagina no
    (generata prima di aggiungerla: si rifà con --keep-isolated)."""
    import fetch_trees as ft
    events = ft.load_json(ft.YEAR_EVENTS)
    iso = {r["slug"]: r.get("iso", "") for r in ft.REGIONS}
    lines = []
    reg = ft.missing_year_events()
    if reg:
        lines.append(f"{len(reg)} anni nei record delle regioni: " + "; ".join(f"{k} ({', '.join(r)})" for k, r in reg))
    import build_species as b
    sp, rebuild = {}, []
    for p in sorted(b.OUT_DIR.glob("*.html")):
        d = b.page_data(p)
        for t in ((d or {}).get("records") or {}).get("oldest") or []:
            key = ft.start_date_event_key(ft.tree_date(t.get("tags") or {}))
            if not key or t.get("ev"):
                continue
            if ft.year_event(key, events, iso.get(t.get("r"), "")):
                rebuild.append(d["name"])
            else:
                sp.setdefault(key, set()).add(f"{p.stem}" + (f" {t['r']}" if t.get("r") else ""))
    if sp:
        order = lambda k: (ft.start_date_key(k.replace("s BC", "0 BC")) or 0, k)
        lines.append(f"{len(sp)} anni nelle schede delle specie: "
                     + "; ".join(f"{k} ({', '.join(sorted(v))})" for k, v in sorted(sp.items(), key=lambda kv: order(kv[0]))))
    rebuild = sorted(set(rebuild))
    if rebuild:
        lines.append(f"{len(rebuild)} schede da rifare per le frasi aggiunte dopo: {short(rebuild)}")
    fix = None
    if reg or sp:
        fix = "aggiungere le voci a scripts/year_events.json"
    if rebuild:
        fix = ((fix + "; poi " if fix else "") + "python.exe -I scripts\\build_species.py --keep-isolated "
               + " ".join(f'"{n}"' for n in rebuild))
    group("Frasi sugli anni («Più vecchio»)", lines, fix)


# ---------------------------------------------------------------- SeedThree
def seedthree_catalog(commit):
    """{chiave del modello (camelCase): nome latino} delle specie di SeedThree alla versione commit."""
    vendor = ROOT / "seedthree/vendor" / f"SeedThree-{commit[:12]}" / "src/species"
    texts = {}
    if vendor.exists():
        texts = {p.stem: p.read_text(encoding="utf-8") for p in vendor.glob("*.js")}
    else:
        h = {"User-Agent": "tree-osm-qa (status.py)"}
        url = f"https://api.github.com/repos/SkyeShark/SeedThree/contents/src/species?ref={commit}"
        with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30) as r:
            names = [x["name"] for x in json.load(r) if x["name"].endswith(".js")]
        for n in names:
            raw = f"https://raw.githubusercontent.com/SkyeShark/SeedThree/{commit}/src/species/{n}"
            with urllib.request.urlopen(urllib.request.Request(raw, headers=h), timeout=30) as r:
                texts[n[:-3]] = r.read().decode("utf-8")
    out = {}
    for t in texts.values():
        for key, latin in re.findall(r"export const (\w+) = \{.*?latin:\s*'([^']+)'", t, re.S):
            out[key] = latin
    return out


def seedthree():
    cfg = json.loads((ROOT / "seedthree/species.json").read_text(encoding="utf-8"))
    ours = cfg["species"]
    have = {x["name"].lower(): x["slug"] for x in json.loads((ROOT / "species/index.json").read_text(encoding="utf-8"))["list"]}
    lines = []
    try:
        cat = seedthree_catalog(cfg["commit"])
        used = set(ours.values()) | set(cfg.get("skip", {}))   # skip: preset che il bake non sa adattare
        free = sorted(((k, n) for k, n in cat.items() if k not in used), key=lambda kv: kv[1])
        new = [f"{latin} ({key})" for key, latin in free if latin.lower() in have]
        if new:
            lines.append(f"{len(new)} specie del catalogo con una scheda ma senza disegno: {', '.join(new)}")
        # solo per informazione: nella lista di riferimento (scripts/species_list.json) ma senza scheda
        ref = {n.lower() for n in json.loads((ROOT / "scripts/species_list.json").read_text(encoding="utf-8"))["species"]}
        info = [f"{latin} ({key})" for key, latin in free if latin.lower() not in have and latin.lower() in ref]
        if info:
            print(f"  (SeedThree: nel catalogo e nella lista di riferimento, ma senza scheda: {', '.join(info)})")
    except OSError as e:
        lines.append(f"catalogo di SeedThree non letto (GitHub non risponde: {e})")
    man = ROOT / "seedthree/img/manifest.json"
    manifest = json.loads(man.read_text(encoding="utf-8")) if man.exists() else {}
    baked = set(manifest.get("species", {}))   # nomi latini
    raw = [f"{n} ({k})" for n, k in ours.items() if n not in baked or not (ROOT / "seedthree/img" / k).is_dir()]
    if manifest.get("seedthree") and manifest["seedthree"] != cfg["commit"]:
        lines.append("immagini cotte con un'altra versione di SeedThree da quella di seedthree/species.json")
    if raw:
        lines.append(f"in seedthree/species.json ma senza immagini: {', '.join(raw)}")
    fix = None
    if lines:
        fix = "aggiungere le specie a seedthree/species.json, poi da seedthree/: npm run bake (docs/seedthree.md)"
    group("SeedThree: disegni dettagliati", lines, fix)


# ---------------------------------------------------------------- traduzioni
def translations():
    import i18n_missing as t
    idx = t.read_index()
    en, it = idx["en"], idx.get("it", {})
    last = json.loads(t.LAST.read_text(encoding="utf-8")) if t.LAST.exists() else {}
    lines, waiting = [], []
    for path in sorted((ROOT / "i18n").glob("*.js")):
        tr, src, _ = t.read_lang(path)
        needed = [n for n in en if not (n in it and it[n][0] == en[n][0])]
        missing = [n for n in needed if n not in tr]
        changed = [n for n in needed if n in tr and n in last and last[n] != en[n][0]]
        todo = [n for n in needed if n in tr and (tr[n][0] == en[n][0] and t.marked(src, tr[n][1], t.TODO)
                                                  or t.check_line(src, tr[n][1], n))]
        stale = [n for n in tr if n not in en]
        pct = 100 * (len(needed) - len(todo) - len(missing)) // max(len(needed), 1)
        parts = [f"{len(x)} {w}" for x, w in ((missing, "nuove da aggiungere"), (changed, "con l'inglese cambiato"),
                                              (todo, "da tradurre o ricontrollare"), (stale, "non più usate")) if x]
        if missing or changed or stale:
            lines.append(f"{path.stem} ({pct}%): " + ", ".join(parts))
        elif todo:   # il file è già allineato: resta solo il lavoro del traduttore, niente da lanciare
            waiting.append(f"{path.stem} {pct}%, {len(todo)} frasi")
    fix = "python.exe -I scripts\\i18n_missing.py, poi il file va al traduttore" if lines else None
    group("Traduzioni della comunità", lines, fix)
    if waiting and not lines:
        print(f"  (in attesa dei traduttori: {'; '.join(waiting)})")


# ---------------------------------------------------------------- regioni
def regions():
    idx = json.loads((ROOT / "data/index.json").read_text(encoding="utf-8"))["regions"]
    # come dataDate di index.html: data dell'ultimo scaricamento (osm_base), non dell'ultima volta che gli alberi sono
    # cambiati ("updated", che resta indietro nelle regioni riscaricate senza modifiche); "updated" solo se manca
    dates = {s: r.get("osm_base") or r.get("updated") for s, r in idx.items()}
    old = sorted(((s, days(d)) for s, d in dates.items() if d and days(d) > OLD_DAYS), key=lambda x: -x[1])
    lines = [f"{len(old)} regioni aggiornate più di {OLD_DAYS} giorni fa: " + short(f"{s} ({n} g)" for s, n in old)] if old else []
    group("Dati delle regioni", lines, "Action «Update tree data», campo regions: " + " ".join(s for s, _ in old[:10]) if old else None)


# ---------------------------------------------------------------- regioni modificate
def edited():
    """Regioni con changeset di DendrOSM o foto di MapComplete dopo l'ultimo aggiornamento (scripts/edited_regions.py):
    le aggiorna ogni notte «Update tree data» con "edited", qui per vedere cosa aspetta il prossimo giro."""
    import edited_regions as er
    todo = er.edited_regions()
    group("Regioni modificate dopo l'aggiornamento (DendrOSM, foto MapComplete)",
          [er.describe(s, v) for s, v in todo.items()],
          "lo fa la notte «Update tree data» (edited); subito: Action «Update tree data», campo regions: "
          + " ".join(todo) if todo else None)


# ---------------------------------------------------------------- calcoli locali con QLever
def qlever_planet():
    """Data del planet OSM caricato in QLever ("AAAA-MM-GG", come qlever_planet di fetch_trees.py), "" se non si legge."""
    try:
        h = {"User-Agent": "tree-osm-qa (status.py)"}
        with urllib.request.urlopen(urllib.request.Request("https://qlever.dev/api/osm-planet?cmd=stats", headers=h),
                                    timeout=30) as r:
            m = re.search(r"planet-(\d\d)(\d\d)(\d\d)\.osm", json.load(r).get("name-index", ""))
        return f"20{m[1]}-{m[2]}-{m[3]}" if m else ""
    except Exception:
        return ""


def qlever_todo(planet=None):
    """([(etichetta, opzione di fetch_trees.py, regioni mai calcolate, regioni calcolate più di OLD_DAYS giorni fa,
    regioni calcolate su un planet più vecchio di quello di QLever)], data del planet di QLever) per i tre calcoli che
    le Action non possono fare (QLever risponde 403), in qlever/: «Più isolato» (isolated.json), «Dentro un edificio»
    (buildings.json), «Accesso dell'area» (access_areas.json). Se il planet di QLever non si legge vale il più
    recente tra quelli dei calcoli ("p"). Le regioni già calcolate vanno dalla più vecchia alla più recente (planet,
    poi giorno del calcolo): è l'ordine in cui la voce 6 di Strumenti.bat le rifà."""
    have = sorted(json.loads((ROOT / "data/index.json").read_text(encoding="utf-8"))["regions"])
    load = lambda name: json.loads(p.read_text(encoding="utf-8")) if (p := ROOT / "qlever" / name).exists() else {}
    rec, bld, acc = load("isolated.json"), load("buildings.json"), load("access_areas.json")
    calcs = (("Più isolato", "--isolated", lambda s: rec.get(s) or {}),
             ("Dentro un edificio", "--buildings", lambda s: bld.get(s) or {}),
             ("Accesso dell'area", "--access", lambda s: acc.get(s) or {}))
    if planet is None:
        planet = qlever_planet() or max((row(s).get("p", "") for _, _, row in calcs for s in have), default="")
    out = []
    for label, opt, row in calcs:
        done = sorted((s for s in have if row(s).get("d")), key=lambda s: (row(s).get("p", ""), row(s)["d"]))
        out.append((label, opt, [s for s in have if s not in done],
                    [s for s in done if days(row(s)["d"]) > OLD_DAYS],
                    [s for s in done if planet and row(s).get("p", "") < planet]))
    return out, planet


def qlever_local():
    lines, fixes = [], []
    todo, planet = qlever_todo()
    for label, opt, never, old, behind in todo:
        if never or old or behind:
            lines.append(f"{label}: " + ", ".join(x for x in (
                f"{len(never)} regioni mai calcolate ({short(never, 6)})" if never else "",
                f"{len(behind)} calcolate prima del planet di QLever del {planet}" if behind else "",
                f"{len(old)} calcolate più di {OLD_DAYS} giorni fa" if old else "") if x))
            redo = list(dict.fromkeys(never + behind + old))
            fixes.append(f"python scripts\\fetch_trees.py {opt} {'all' if len(redo) > 10 else ' '.join(redo)}")
    import data_release as d
    state = d.qlever_state()
    if state is None:
        lines.append("release «data» non raggiungibile: non so se i file di qlever/ sono allegati")
    lines += [f"qlever/{name}: {why}" for name, why in state or []]
    if fixes:
        fixes[-1] += " (poi allegare i file cambiati alla release «data»)"
    if state:
        fixes.append(f"allegare {', '.join(n for n, _ in state)} alla release «data» (pagina della release su GitHub, "
                     "Edit: togliere i vecchi, trascinare i nuovi da qlever/)")
    if fixes:
        fixes[-1] += ": «Più isolato» arriva con la pubblicazione successiva, gli altri con l'aggiornamento delle regioni"
    group("Calcoli locali con QLever", lines, "; ".join(fixes) or None)


# ---------------------------------------------------------------- Panoramax
PANO_DAYS = 7    # giorni: un'istanza che non risponde da più tempo si segnala


def panoramax():
    """Istanze di Panoramax per le foto annotate sugli alberi (pano_region e pano_world di fetch_trees.py): istanze
    dell'elenco del catalogo senza le regioni di riferimento in scripts/panoramax_instances.json, regioni della
    tabella che non esistono, istanze che non hanno mai risposto o non rispondono da più di PANO_DAYS giorni, contati dal
    primo errore di fila (non quelle con "skip", che non si chiedono)."""
    load = lambda p: json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    inst = load(ROOT / "data" / "panoramax_osm.json").get("instances") or {}
    table = load(ROOT / "scripts" / "panoramax_instances.json")
    regs = json.loads((ROOT / "scripts" / "regions.json").read_text(encoding="utf-8"))
    known = {"*"} | {r["slug"] for r in regs} | {r[k] for r in regs for k in ("group", "group_en") if r.get(k)}
    lines, fixes = [], []
    if miss := sorted(n for n in inst if (table.get(n) or {}).get("regions") is None and not (table.get(n) or {}).get("skip")):
        lines.append("A queste istanze mancano le regioni di riferimento (intanto si chiedono per ogni regione): "
                     + "; ".join(f"{n} ({inst[n].get('url')})" for n in miss))
        fixes.append("scrivere le regioni in scripts/panoramax_instances.json (\"*\" per tutto il mondo, slug o gruppi "
                     "come \"France\", [] se copre solo zone senza regioni, \"skip\": true per non chiederla mai)")
    if bad := sorted({f"{n}: {x}" for n, v in table.items() for x in (v or {}).get("regions") or [] if x not in known}):
        lines.append("regioni sconosciute in scripts/panoramax_instances.json: " + "; ".join(bad))
        fixes.append("correggerle (slug di regions.json o i suoi gruppi)")
    asked = lambda n: not (table.get(n) or {}).get("skip")
    # "down" = giorno del primo errore di fila (fetch_trees.py); nei dati scritti prima che ci fosse, ripiego su "ok"
    since = lambda r: r.get("down") or r.get("ok") or ""
    err = lambda n, r: (f"{n}, dal {since(r)} ({days(since(r))} giorni)" if since(r) else f"{n}, da una data sconosciuta") \
        + f" ({r.get('url')}: {r.get('err', '')[:80]})"
    late = lambda r: not since(r) or days(since(r)) > PANO_DAYS
    bad_inst = [(n, r) for n, r in sorted(inst.items()) if asked(n) and r.get("err") and late(r)]
    if never := [err(n, r) for n, r in bad_inst if not r.get("ok")]:
        lines.append(f"istanze che non hanno mai risposto: " + "; ".join(never))
    if down := [err(n, r) for n, r in bad_inst if r.get("ok")]:
        lines.append(f"istanze che non rispondono da più di {PANO_DAYS} giorni: " + "; ".join(down))
    if never or down:
        fixes.append("un'istanza spenta da tempo si può segnare con \"skip\": true")
    group("Istanze di Panoramax", lines, "; ".join(fixes) or None)


# ---------------------------------------------------------------- liste di riferimento
def reference_lists():
    """Liste di riferimento (wiki OSM e Taginfo, update_reference_lists.py) aggiornate più di OLD_DAYS giorni fa: la
    data dell'ultimo lancio riuscito è in scripts/reference_lists_updated.json."""
    p = ROOT / "scripts/reference_lists_updated.json"
    d = (json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}).get("updated")
    if not d:
        lines = ["data dell'ultimo aggiornamento non registrata (scripts/reference_lists_updated.json manca)"]
    else:
        lines = [f"aggiornate più di {OLD_DAYS} giorni fa ({d}, {days(d)} g)"] if days(d) > OLD_DAYS else []
    group("Liste di riferimento (wiki OSM, Taginfo)", lines,
          "Action «Update reference lists» (poi python.exe -I everydoor\\build_plugin.py se cambiano)" if lines else None)


# ---------------------------------------------------------------- elenco completo delle specie
def species_all():
    """Elenco «raw» delle specie (species/all.html): data/species_all.json manca o è più vecchio di 40 giorni (lo
    rifà una volta al mese «Update raw species list», dopo «Update reference lists»). Legge la copia di data/ sul PC."""
    p = ROOT / "data/species_all.json"
    d = (json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}).get("date")
    if not d:
        lines = ["data/species_all.json manca (o non ha la data): la pagina species/all.html è vuota"]
    else:
        lines = [f"fatto più di 40 giorni fa ({d}, {days(d)} g)"] if days(d) > 40 else []
    group("Elenco completo delle specie (species/all.html)", lines,
          "Action «Update raw species list» (poi data_release.py download --parts other)" if lines else None)


# ---------------------------------------------------------------- foto nelle schede delle specie
def species_photos():
    """Elenchi della sezione «Foto» delle schede (data/species-photos/<scheda>.json, species_photos.py): una scheda è senza
    il suo (una senza foto ha l'elenco vuoto) o sono più vecchi di 40 giorni. Legge la copia di data/ sul PC."""
    slugs = sorted(set(json.loads((ROOT / "species/index.json").read_text(encoding="utf-8"))["pages"].values()))
    files = {s: p for s in slugs if (p := ROOT / "data/species-photos" / f"{s}.json").exists()}
    missing = [s for s in slugs if s not in files]
    lines = [f"{len(missing)} schede senza l'elenco delle foto: {short(missing)}"] if missing else []
    if files:
        d = min(json.loads(p.read_text(encoding="utf-8"))["updated"] for p in files.values())
        if days(d) > 40:
            lines.append(f"elenchi fatti più di 40 giorni fa ({d}, {days(d)} g)")
    group("Foto nelle schede delle specie", lines,
          "Action «Update raw species list» (poi data_release.py download --parts other)" if lines else None)


# ---------------------------------------------------------------- numeri mondiali di OSM
def osm_world():
    """Numeri mondiali per la Dashboard (data/osm_world.json, fetch_osm_world.py): mancano, sono più vecchi di 40
    giorni (li rifà «Update dashboard» il 1° del mese) o l'ultimo mese non ha «specie o genere» (overpass.ch non ha
    dato il conteggio). Legge la copia di data/ sul PC."""
    p = ROOT / "data/osm_world.json"
    d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    snaps = d.get("snapshots") or []
    if not snaps:
        lines = ["data/osm_world.json manca (o non ha valori del mese): la Dashboard non ha i numeri di OpenStreetMap"]
    else:
        last = snaps[-1]
        lines = [f"fatti più di 40 giorni fa ({last['date']}, {days(last['date'])} g)"] if days(last["date"]) > 40 else []
        if last.get("keys", {}).get("species|genus") is None:
            lines.append(f"il {last['date']} manca «specie o genere» (overpass.ch non ha dato il conteggio)")
    group("Numeri mondiali di OpenStreetMap (Dashboard)", lines,
          "Action «Update dashboard» (poi data_release.py download --parts other)" if lines else None)


# ---------------------------------------------------------------- città (regola 10-20-30)
def cities():
    """Regola 10-20-30 nelle città per la Dashboard (data/cities.json, fetch_cities.py): manca, è più vecchia di 40 giorni
    (la rifà «Update dashboard» il 1° del mese), non ha città di scripts/cities.json la cui regione ha già i dati, o lascia
    fuori un genere con almeno 100 alberi che non è in scripts/families.json. Legge la copia di data/ sul PC."""
    p = ROOT / "data/cities.json"
    d = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    if not d.get("updated"):
        lines = ["data/cities.json manca: la Dashboard non ha le città"]
    else:
        lines = [f"fatte più di 40 giorni fa ({d['updated']}, {days(d['updated'])} g)"] if days(d["updated"]) > 40 else []
        have = {c["slug"] for c in d["cities"]}
        ready = json.loads((ROOT / "data/index.json").read_text(encoding="utf-8"))["regions"]
        missing = [c["name"] for c in json.loads((ROOT / "scripts/cities.json").read_text(encoding="utf-8"))["cities"]
                   if c["slug"] not in have and c["region"] in ready]
        if missing:
            lines.append(f"mancano città la cui regione ha già i dati: {short(missing)}")
        genera = [f"{g} ({n})" for g, n in d.get("no_family", {}).items() if n >= 100]
        if genera:
            lines.append(f"generi senza famiglia con almeno 100 alberi: {short(genera)}; se non sono scritti male vanno "
                         "aggiunti a scripts/families.json e a EXTRA in scripts/make_families.py")
    group("Regola 10-20-30 nelle città (Dashboard)", lines,
          "Action «Update dashboard» (poi data_release.py download --parts other)" if lines else None)


# ---------------------------------------------------------------- fotografi del mese
def photo_names():
    """«Fotografi di <mese>» (scheda Feed): autori delle foto degli ultimi 30 giorni con lo stesso nome a parte spazi,
    trattini, punti e accenti, che la pagina conta come persone diverse e scripts/photo_authors.json non unisce. Legge
    la copia di data/ sul PC."""
    load = lambda p: json.loads((ROOT / p).read_text(encoding="utf-8")) if (ROOT / p).exists() else {}
    # come cleanName e nameKey in index.html
    clean = lambda s: re.sub(r"\s+", " ", re.sub("^@", "", unicodedata.normalize("NFC", s or "").strip()))
    joined = {clean(a).lower(): b for a, b in load("scripts/photo_authors.json").items()}
    names = [p[7] for v in load("data/feed.json").values() for p in v.get("p") or [] if len(p) > 7]
    names += [p[4] for p in load("data/world/monumental.feed.json").get("p") or [] if len(p) > 4]
    same = {}
    for n in map(clean, names):
        n = clean(joined.get(n.lower(), n))
        if k := re.sub(r"[\W_]", "", unicodedata.normalize("NFKD", n)).lower():
            same.setdefault(k, {}).setdefault(n.lower(), n)
    lines = sorted(" / ".join(sorted(v.values())) for v in same.values() if len(v) > 1)
    group("Fotografi del mese (Feed): nomi scritti in modi diversi", lines,
          "se sono la stessa persona, scrivere in scripts/photo_authors.json \"nome nella foto\": \"nome da mostrare\"")


# ---------------------------------------------------------------- ± del telefono
def phone_error():
    """± delle circonferenze prese con il telefono (MEAS_ERR in index.html, le fasce con pct): devono andare dal tronco più
    sottile al più grosso confrontati con il metro (trunk-test/measurements.json, dalla versione 2 della pagina di prova) e
    ognuna deve contenere almeno l'80% delle sue misure. Quante stanno entro il ± è nel titolo."""
    sys.path.insert(0, str(ROOT / "trunk-test"))
    import table
    bands = [tuple(map(float, b)) for b in re.findall(r"from: ([\d.]+), to: ([\d.]+), pct: (\d+)",
                                                      (ROOT / "index.html").read_text(encoding="utf-8"))]
    if not bands:
        group("± del telefono (scheda dell'albero)", ["fasce non trovate in MEAS_ERR (index.html)"])
        return
    tests = [(x["tape"], table.from_positions(x["readings"])[0]) for x in
             json.loads((ROOT / "trunk-test/measurements.json").read_text(encoding="utf-8")) if x["version"] >= 2]
    tests = [(tape, 100 * abs(phone / tape - 1)) for tape, phone in tests if phone]
    lo, hi, first, last = min(b[0] for b in bands), max(b[1] for b in bands), min(tests)[0], max(tests)[0]
    lines = [] if (lo, hi) == (first, last) else [f"tronchi provati da {first} a {last} m, ± mostrato da {lo} a {hi} m"]
    counts = []
    for i, (a, b, pct) in enumerate(bands):   # come nella pagina, vale la prima fascia che contiene la misura
        errs = [e for tape, e in tests if a <= tape <= b and not any(c <= tape <= d for c, d, _ in bands[:i])]
        ok = sum(e <= pct for e in errs)
        counts.append(f"{ok} su {len(errs)} entro il {pct:g}%")
        if ok < 0.8 * len(errs):
            lines.append(f"da {a} a {b} m solo {counts[-1]}")
    group(f"± del telefono (scheda dell'albero): {', '.join(counts)}", lines,
          "aggiornare MEAS_ERR in index.html e «Measurement errors» in docs/scheda.md" if lines else None)


# ---------------------------------------------------------------- Every Door
def everydoor():
    sys.path.insert(0, str(ROOT / "everydoor"))
    import build_plugin as e
    with contextlib.redirect_stdout(io.StringIO()):   # build_data stampa i conteggi
        _, _, digest, *_ = e.plugin_files()
    ver = json.loads((e.OUT / "version.json").read_text(encoding="utf-8"))
    lines = [] if ver.get("hash") == digest else ["il plugin non corrisponde più alle liste di riferimento (o ai nomi comuni)"]
    group("Plugin Every Door", lines, "python.exe -I everydoor\\build_plugin.py" if lines else None)


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    # --todo <opzione>: stampa solo le regioni da calcolare con quell'opzione di fetch_trees.py (per Strumenti.bat)
    # --todo inat: una riga per specie da contare, «<scheda> <regioni…>» (solo la scheda = tutte le regioni)
    if len(sys.argv) == 3 and sys.argv[1:] == ["--todo", "inat"]:
        missing, partial, old = inat_todo()
        for page in missing:
            print(page)
        for page in dict.fromkeys([*partial, *old]):
            print(" ".join([page, *sorted({*partial.get(page, []), *old.get(page, [])})]))
        return
    # --todo <opzione> new: solo quelle mai calcolate (Strumenti.bat le fa per prime, per tutti e tre i calcoli)
    if len(sys.argv) in (3, 4) and sys.argv[1] == "--todo":
        for _, opt, never, old, behind in qlever_todo()[0]:
            if opt == sys.argv[2]:
                print(" ".join(never if sys.argv[3:] == ["new"] else dict.fromkeys(never + behind + old)))
        return
    print(f"DendrOSM: cose da allineare ({TODAY.isoformat()})\n")
    for f in (local_data, inat, pages, year_events, seedthree, translations, regions, edited, qlever_local, panoramax,
              reference_lists, species_all, species_photos, osm_world, cities, photo_names, phone_error, everydoor):
        try:
            f()
        except Exception as e:   # un gruppo che non si riesce a controllare non ferma gli altri
            group(f.__name__, [f"controllo non riuscito: {type(e).__name__}: {e}"])
    print(f"\n{problems} gruppi da allineare" if problems else "\nTutto allineato")


if __name__ == "__main__":
    main()
