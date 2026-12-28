"""Novità del sito per la scheda «Feed» (docs/pannello.md): che cosa si è aggiunto o aggiornato, giorno per giorno.
Due file con la stessa forma, un giorno per riga dal più recente, che la pagina unisce (loadNews in index.html):

- news.json, nel repository: le schede delle specie (le scrive build_species.py) e, da aggiungere a mano, le pagine nuove
  del sito con "page" (il nome e l'indirizzo vanno anche in index.html: L.fd.news e NEWS_URL) e le schede nuove della
  Dashboard con "tab" (in L.fd.news il nome e la descrizione, <scheda> e <scheda>Sub);
- data/news.json, nella release «data»: quello che aggiornano le Action.

    {"AAAA-MM-GG": {"new": [schede nuove], "upd": [schede con dati nuovi],    slug di species/<slug>.html
                    "page": [pagine nuove],                                   "list" elenco completo, "dash" Dashboard
                    "tab": [schede nuove della Dashboard],                     il nome in #tab=: "rule" regola 10-20-30
                    "ed": versione del plugin caricata nell'archivio di Every Door,    plugin(), da fetch_feed.py
                    "list": 1 se si è rifatto l'elenco completo delle specie,          build_species_all.py
                    "dash": 1 se si sono rifatti i dati del mese della Dashboard,      fetch_osm_world.py, fetch_cities.py
                    "map": alberi in più (negativo: in meno) della mappa dei monumentali dopo un aggiornamento di
                           tutto il mondo, 0 se sono gli stessi o non si sa}}          fetch_world.py

Solo libreria standard: lo usano anche le Action che non installano altro."""
import datetime
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "news.json"
DATA = ROOT / "data" / "news.json"
KEEP = 60   # giorni conservati (il Feed ne mostra 30: FEED_DAYS in index.html)
# elenco dei plugin di Every Door; exp=1: con l'ultima versione anche se è segnata come sperimentale, come le nostre
PLUGINS = "https://plugins.every-door.app/api/list?exp=1"


def add(path, day=None, **what):
    """Aggiunge a path le novità del giorno day (oggi, se manca) e toglie i giorni più vecchi di KEEP. Più lanci nello
    stesso giorno: gli elenchi si uniscono, "map" si somma, il resto si sostituisce. Una scheda nuova quel giorno non è
    anche aggiornata."""
    today = datetime.date.today()
    news = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    d = news.setdefault(day or today.isoformat(), {})
    for k, v in what.items():
        if k in ("new", "upd", "page", "tab"):
            d[k] = sorted({*d.get(k, []), *v})
        elif k == "map":
            d[k] = d.get(k, 0) + v
        else:
            d[k] = v
    d["upd"] = [s for s in d.get("upd", []) if s not in d.get("new", [])]
    cut = (today - datetime.timedelta(days=KEEP)).isoformat()
    rows = [(k, {x: y for x, y in v.items() if y != []}) for k, v in sorted(news.items(), reverse=True) if k >= cut]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in rows if v) + "\n}\n",
                    encoding="utf-8")


def plugin(path=DATA):
    """Segna in path la versione del plugin che è nell'archivio di Every Door, nel giorno (UTC) in cui è stata caricata lì:
    la stessa a ogni lancio, finché non ne arriva un'altra. Quelle di everydoor/ non ancora caricate non contano (scelta di
    Ivan, 28/12/2026). Se l'archivio non risponde il file resta com'è."""
    try:
        with urllib.request.urlopen(PLUGINS, timeout=60) as r:
            p = next(p for p in json.load(r) if p["id"] == "dendrosm")
        day, version = datetime.date.fromisoformat(p["updated"][:10]).isoformat(), str(p["version"])
    except Exception as e:   # rete, HTTP, plugin assente o risposta di un'altra forma: chi chiama va avanti lo stesso
        print(f"Archivio dei plugin di Every Door non letto ({type(e).__name__}: {str(e)[:100]})")
        return
    add(path, day, ed=version)
    print(f"Every Door: versione {version} del plugin, caricata il {day}")


def page_changes(old, old_dates, rows, dates):
    """(schede nuove, schede con dati nuovi), come slug. old e rows: "list" di species/index.json prima e dopo; old_dates e
    dates: {slug: data dei dati della scheda} prima e dopo (species/records.json). Una scheda che ha cambiato nome
    (quello di prima è ora tra i suoi sinonimi) non è nuova: conta tra le aggiornate."""
    had, names = {r["slug"] for r in old}, {r["name"].casefold() for r in old}
    new, upd = [], []
    for r in rows:
        s = r["slug"]
        if s not in had:
            (upd if names & {x.casefold() for x in r.get("syn") or []} else new).append(s)
        elif dates.get(s) != old_dates.get(s, dates.get(s)):
            upd.append(s)
    return new, upd
