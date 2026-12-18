#!/usr/bin/env python3
"""Dati del sito (la cartella data/) nella release «data» del repository, fuori dalla storia delle versioni.

La storia delle versioni (quella che GitHub Desktop salva a ogni commit) teneva ogni versione dei file dei dati: in
sei settimane 3,7 GB, quasi tutti versioni vecchie dei file delle regioni. Ora i dati sono file allegati alla release
«data» (sezione Releases del repository): un archivio nuovo sostituisce il vecchio, che sparisce davvero. Le release
non contano nella dimensione del repository; GitHub ne limita solo i singoli file (meno di 2 GiB l'uno). Il sito lo
pubblica l'Action «Publish site»: i file del repository più i dati della release (docs/dati.md).

I dati sono divisi in tre parti, ognuna un archivio allegato alla release:
- regions: data/regions/ (i file delle regioni, quasi tutto il peso), .tar (i file sono già compressi);
- inat: data/inat/ (conteggi e stelle di iNaturalist), .tar.gz;
- other: tutto il resto di data/ (indici, cache, primati, storico, mappa dei monumentali, feed…), .tar.gz.
Ogni archivio si chiama <parte>-<AAAAMMGG>T<HHMMSS>Z.<estensione> (ora UTC del caricamento): vale il più recente di
ogni parte. Si carica prima quello nuovo e solo dopo si cancellano i più vecchi, così nella release c'è sempre una copia
intera di ogni parte. Copie di riserva: backup-<AAAA-MM-GG>.tar.gz (inat e other, senza le regioni, che si rifanno da
OSM), le ultime BACKUPS.

Comandi. Sul PC solo download (senza chiave: la release è pubblica):
    python.exe -I scripts\\data_release.py download [--parts regions,inat,other] [--yes]
                scarica in data/ le parti che nella release sono cambiate (default tutte); sul PC una parte più grande
                di ASK_MB (le regioni, ~360 MB) solo dopo una conferma, o con --yes

Sul PC data/ non deve stare sempre allineata alla release: i dati servono solo per alcuni lavori (stato dei lavori,
schede delle specie, calcoli QLever, disegni SeedThree, anteprime) e vanno bene anche di qualche giorno prima. Le
regioni cambiano quasi ogni notte e sono un archivio solo: con una connessione a consumo si scaricano quando servono.
Nelle Action (con GITHUB_TOKEN):
    upload      ricarica nella release le parti scaricate da download e poi cambiate
    seed        («Publish site») crea la release, o le parti che le mancano, con i dati che sono in data/: serve una
                volta sola, al passaggio alla release, quando data/ era ancora nella storia delle versioni
    backup      copia di riserva di inat e other; tiene le ultime BACKUPS
    restore AAAA-MM-GG
                rimette in data/ la copia di riserva di quel giorno e la ricarica nella release
    check       prima di pubblicare: dati completi e dimensione del sito (Pages pubblica al massimo 1 GB)

download e upload ricordano in data/.release.json quale archivio c'è in data/ per ogni parte e l'impronta (sha256) di
ogni file: upload ricarica solo le parti con file cambiati, aggiunti o tolti; download controlla anche le impronte,
così un file cambiato sul PC (per esempio per un'anteprima) torna com'è nella release.

Calcoli QLever (qlever/isolated.json, buildings.json, access_areas.json): QLever rifiuta le Action, quindi si fanno sul
PC (fetch_trees.py --isolated, --buildings, --access). Dal 18/12/2026 non sono più nella storia delle versioni: si
allegano a mano alla release «data» (pagina della release su GitHub, Edit, si tolgono i vecchi e si trascinano i nuovi,
con lo stesso nome: GitHub rifiuta un file con il nome di uno già allegato). download li copia in qlever/: nelle
Action sempre, sul PC solo quelli che mancano (quelli del PC sono i calcoli più recenti). Poi «Più isolato» si copia
in data/records.json: il sito lo mostra dalla prima pubblicazione dopo il caricamento; gli altri due arrivano con
l'aggiornamento delle regioni.
"""
import datetime
import hashlib
import json
import os
import re
import shutil
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
MARK = DATA / ".release.json"               # cosa c'è in data/ (file nascosto: non va né nella release né nel sito)
QLEVER = ROOT / "qlever"                    # calcoli QLever fatti sul PC, allegati a mano alla release
QLEVER_FILES = ("isolated.json", "buildings.json", "access_areas.json")
ISOLATED = QLEVER / "isolated.json"
RECORDS = DATA / "records.json"
REPO = os.environ.get("GITHUB_REPOSITORY") or "ivanbranco/tree-osm-qa"
TAG = "data"
API = f"https://api.github.com/repos/{REPO}"
IN_ACTION = os.environ.get("GITHUB_ACTIONS") == "true"
# la chiave solo nelle Action (quella dell'Action, GITHUB_TOKEN): sul PC la release si legge senza chiave
TOKEN = os.environ.get("GITHUB_TOKEN", "") if IN_ACTION else ""
UA = "tree-osm-qa (data_release.py)"
PARTS = {"regions": ".tar", "inat": ".tar.gz", "other": ".tar.gz"}   # anche l'ordine di caricamento e di download
BACKUP_PARTS = ("inat", "other")
BACKUPS = 4                                  # copie di riserva tenute
MIN_KEEP = 0.5                               # upload rifiuta una parte rimasta con meno della metà dei file
ASK_MB = 50                                  # sul PC le parti più grandi (le regioni) si scaricano dopo una conferma
SITE_WARN, SITE_MAX = 900 * 2**20, 1024 * 2**20   # GitHub Pages: sito pubblicato fino a 1 GB


class NotFound(Exception):
    pass


def part_of(rel):
    """Parte di un file di data/ (percorso relativo con /)."""
    top = rel.split("/", 1)[0]
    return top if "/" in rel and top in ("regions", "inat") else "other"


def local_files():
    """{percorso relativo: Path} dei file di data/, senza quelli nascosti (.release.json) e i temporanei (.tmp)."""
    out = {}
    if DATA.exists():
        for p in sorted(DATA.rglob("*")):
            rel = p.relative_to(DATA).as_posix()
            if p.is_file() and not any(x.startswith(".") for x in rel.split("/")) and not rel.endswith(".tmp"):
                out[rel] = p
    return out


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def hashes(part, files=None):
    files = local_files() if files is None else files
    return {rel: digest(p) for rel, p in files.items() if part_of(rel) == part}


def mb(n):
    return f"{n / 2**20:.1f} MB"


def when(name):
    """Data e ora (UTC) di un archivio dal suo nome, «17/12/2026 05:40 UTC»."""
    m = re.search(r"-(\d{4})(\d\d)(\d\d)T(\d\d)(\d\d)", name or "")
    return f"{m[3]}/{m[2]}/{m[1]} {m[4]}:{m[5]} UTC" if m else "?"


def load_mark():
    try:
        m = json.loads(MARK.read_text(encoding="utf-8"))
        return m if isinstance(m.get("parts"), dict) else {"parts": {}}
    except (OSError, ValueError):
        return {"parts": {}}


def save_mark(mark):
    DATA.mkdir(exist_ok=True)
    MARK.write_text(json.dumps(mark, indent=1, sort_keys=True) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- API di GitHub
def request(url, method="GET", body=None, tries=4):
    """Richiesta all'API (JSON), con la chiave nelle Action. Riprova sugli errori di rete e del server."""
    h = {"User-Agent": UA, "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if TOKEN:
        h["Authorization"] = f"Bearer {TOKEN}"
    data = None
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        h["Content-Type"] = "application/json"
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, method=method, headers=h),
                                        timeout=60) as r:
                raw = r.read()
                return json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise NotFound(url) from None
            if (e.code < 500 and e.code != 429) or i == tries - 1:
                raise RuntimeError(f"{method} {url}: HTTP {e.code} {e.read()[:300]!r}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if i == tries - 1:
                raise RuntimeError(f"{method} {url}: {e}") from None
        time.sleep(5 * 2 ** i)


def release(create=False):
    """La release «data» (None se non c'è); con create=True la crea."""
    try:
        return request(f"{API}/releases/tags/{TAG}")
    except NotFound:
        if not create:
            return None
    print(f"Creo la release «{TAG}»")
    try:
        return request(f"{API}/releases", "POST", {
            "tag_name": TAG, "target_commitish": os.environ.get("GITHUB_SHA") or "main", "name": "Data",
            "body": "Data files of the site (the `data/` folder), replaced by the GitHub Actions at every update: "
                    "this is not a software release. They are kept here, out of the repository history, so that "
                    "old versions do not pile up. See [docs/dati.md](../blob/main/docs/dati.md).",
            "draft": False, "prerelease": True, "make_latest": "false"})
    except RuntimeError:
        return request(f"{API}/releases/tags/{TAG}")   # creata nel frattempo da un'altra Action


def assets(rel):
    out, page = [], 1
    while True:
        got = request(f"{API}/releases/{rel['id']}/assets?per_page=100&page={page}") or []
        out += got
        if len(got) < 100:
            return out
        page += 1


def of_part(name, part):
    """name è un archivio della parte (<parte>-AAAAMMGGTHHMMSSZ.<estensione>)?"""
    return re.fullmatch(rf"{part}-\d{{8}}T\d{{6}}Z{re.escape(PARTS[part])}", name) is not None


def current(all_assets, part):
    """L'archivio più recente della parte, caricato per intero (None se non ce n'è)."""
    mine = sorted((a for a in all_assets if of_part(a["name"], part) and a.get("state", "uploaded") == "uploaded"),
                  key=lambda a: a["name"])
    return mine[-1] if mine else None


def fetch(asset, dest):
    """Scarica un allegato dal suo indirizzo pubblico (senza chiave) in dest, con l'avanzamento sul PC."""
    for i in range(4):
        try:
            req = urllib.request.Request(asset["browser_download_url"], headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
                done, shown = 0, -1
                while block := r.read(1 << 20):
                    f.write(block)
                    done += len(block)
                    if not IN_ACTION and done * 10 // max(asset["size"], 1) != shown:
                        shown = done * 10 // max(asset["size"], 1)
                        print(f"\r  {asset['name']}: {mb(done)} di {mb(asset['size'])}", end="", flush=True)
            if not IN_ACTION:
                print()
            if dest.stat().st_size != asset["size"]:
                raise OSError(f"scaricati {dest.stat().st_size} byte invece di {asset['size']}")
            return
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise NotFound(asset["name"]) from None
            if i == 3:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
            if i == 3:
                raise
        time.sleep(5 * 2 ** i)


def upload_asset(rel, path, name):
    """Carica path come allegato name. Se un tentativo precedente l'ha già caricato (risposta persa), lo tiene; se l'ha
    lasciato a metà, lo cancella e riprova."""
    url = rel["upload_url"].split("{")[0] + "?name=" + urllib.parse.quote(name)
    size = path.stat().st_size
    for i in range(4):
        h = {"User-Agent": UA, "Accept": "application/vnd.github+json", "Authorization": f"Bearer {TOKEN}",
             "Content-Type": "application/octet-stream", "Content-Length": str(size)}
        try:
            with open(path, "rb") as f, urllib.request.urlopen(
                    urllib.request.Request(url, data=f, method="POST", headers=h), timeout=1800) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 422:   # c'è già un allegato con quel nome
                same = [a for a in assets(rel) if a["name"] == name]
                if same and same[0].get("state") == "uploaded" and same[0]["size"] == size:
                    return same[0]
                for a in same:
                    delete_asset(a)
            elif (e.code < 500 and e.code != 429) or i == 3:
                raise RuntimeError(f"caricamento di {name}: HTTP {e.code} {e.read()[:300]!r}") from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            if i == 3:
                raise RuntimeError(f"caricamento di {name}: {e}") from None
        time.sleep(10 * 2 ** i)
    raise RuntimeError(f"caricamento di {name} non riuscito")


def delete_asset(a):
    try:
        request(f"{API}/releases/assets/{a['id']}", "DELETE")
    except NotFound:
        pass


def need_token():
    if not TOKEN:
        sys.exit("Questo comando si usa solo nelle Action (serve la loro chiave): sul PC c'è solo download")


# ---------------------------------------------------------------- archivi
def pack(parts, dest, files=None):
    """Archivio dei file di data/ delle parti scelte (.tar o .tar.gz secondo il nome)."""
    files = local_files() if files is None else files
    gz = dest.name.endswith(".gz")
    with tarfile.open(dest, "w:gz" if gz else "w", **({"compresslevel": 6} if gz else {})) as t:
        for rel, p in files.items():
            if part_of(rel) in parts:
                t.add(p, arcname=rel, recursive=False)
    return dest


def extract(archive, parts):
    """Rimette in data/ i file delle parti dall'archivio. Prima li scompatta in una cartella temporanea (un archivio
    rovinato non tocca data/), poi toglie da data/ i file di quelle parti e ci sposta i nuovi."""
    with tempfile.TemporaryDirectory() as tmp, tarfile.open(archive) as t:
        members = [m for m in t.getmembers() if m.isfile()]
        bad = [m.name for m in members if part_of(m.name) not in parts]
        if bad:
            raise ValueError(f"file inattesi nell'archivio {archive.name}: {', '.join(bad[:5])}")
        t.extractall(tmp, members=members, filter="data")   # "data": niente percorsi fuori dalla cartella
        for rel, p in local_files().items():
            if part_of(rel) in parts:
                p.unlink()
        for m in members:
            dest = DATA / m.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(os.path.join(tmp, m.name), dest)
    # cartelle rimaste vuote (regioni o specie tolte)
    for d in sorted((p for p in DATA.rglob("*") if p.is_dir()), key=lambda p: -len(p.parts)):
        if not any(d.iterdir()):
            d.rmdir()


def stamp():
    return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())


def put(rel, part, mark, files=None):
    """Carica la parte come archivio nuovo, poi cancella i suoi archivi più vecchi; aggiorna il segno."""
    files = local_files() if files is None else files
    name = f"{part}-{stamp()}{PARTS[part]}"
    with tempfile.TemporaryDirectory() as tmp:
        path = pack({part}, Path(tmp) / name, files)
        upload_asset(rel, path, name)
        size = path.stat().st_size
    for a in assets(rel):   # solo i più vecchi di questo: la parte non resta mai senza archivio
        if of_part(a["name"], part) and a["name"] < name:
            delete_asset(a)
    mark["parts"][part] = {"asset": name, "files": hashes(part, files)}
    save_mark(mark)
    print(f"{part}: caricato {name} ({mb(size)}, {len(mark['parts'][part]['files'])} file)")


# ---------------------------------------------------------------- calcoli QLever fatti sul PC
def qlever_asset(all_assets, name):
    """L'allegato della release con il file QLever name (None se non c'è). Se ce n'è più d'uno (uno allegato con un
    nome che comincia allo stesso modo, per esempio «isolated.1.json»), quello caricato più di recente."""
    stem = name[:-len(".json")]
    mine = [a for a in all_assets if a.get("state", "uploaded") == "uploaded" and a["name"].endswith(".json")
            and (a["name"] == name or a["name"].startswith(stem + "."))]
    return max(mine, key=lambda a: a.get("created_at") or "") if mine else None


def fetch_qlever(all_assets):
    """Copia in qlever/ i calcoli QLever allegati alla release: nelle Action sempre (sostituiscono quelli del
    repository, se ci sono ancora), sul PC solo quelli che mancano."""
    for name in QLEVER_FILES:
        dest = QLEVER / name
        if not IN_ACTION and dest.exists():
            continue
        a = qlever_asset(all_assets, name)
        if a is None:
            if IN_ACTION:
                print(f"::warning::{name} non è allegato alla release «{TAG}»"
                      + ("" if dest.exists() else ": i suoi dati mancano finché non si allega"))
            continue
        QLEVER.mkdir(exist_ok=True)
        tmp = dest.with_name(name + ".tmp")
        fetch(a, tmp)
        try:
            json.loads(tmp.read_text(encoding="utf-8"))
        except ValueError:
            tmp.unlink()
            print(f"::warning::{a['name']} nella release non è un JSON valido: non lo uso" if IN_ACTION
                  else f"{a['name']} nella release non è un JSON valido: non lo uso")
            continue
        os.replace(tmp, dest)
        print(f"Calcoli QLever: {a['name']} della release in qlever/{name}")


def qlever_state():
    """Per status.py: [(file, motivo)] dei calcoli QLever del PC diversi da quelli allegati alla release (da
    caricare a mano); None se la release non si legge. Confronto con l'impronta sha256 dell'allegato, se GitHub la
    dà, altrimenti con la dimensione."""
    try:
        rel = release()
        all_assets = assets(rel) if rel else []
    except (RuntimeError, OSError):
        return None
    out = []
    for name in QLEVER_FILES:
        p = QLEVER / name
        if not p.exists():
            continue
        a = qlever_asset(all_assets, name)
        if a is None:
            out.append((name, "non è allegato alla release"))
        elif (a.get("digest") or "").startswith("sha256:"):
            if a["digest"][7:] != digest(p):
                out.append((name, f"diverso da quello allegato il {a.get('created_at', '?')[:10]}"))
        elif a["size"] != p.stat().st_size:
            out.append((name, f"diverso da quello allegato il {a.get('created_at', '?')[:10]}"))
    return out


def merge_isolated():
    """Copia qlever/isolated.json in data/records.json (stesso formato di write_records di fetch_trees.py: una
    regione per riga). True se records.json è cambiato."""
    if not ISOLATED.exists() or not RECORDS.exists():
        return False
    iso = json.loads(ISOLATED.read_text(encoding="utf-8"))
    rec = json.loads(RECORDS.read_text(encoding="utf-8"))
    changed = False
    for slug, v in iso.items():
        if slug in rec and v and rec[slug].get("isolated") != v:
            rec[slug]["isolated"] = v
            changed = True
    if changed:
        tmp = RECORDS.with_name(RECORDS.name + ".tmp")
        tmp.write_text("{\n" + ",\n".join(
            f"{json.dumps(k)}: {json.dumps(v, separators=(',', ':'), ensure_ascii=False, sort_keys=True)}"
            for k, v in sorted(rec.items())) + "\n}\n", encoding="utf-8")
        os.replace(tmp, RECORDS)
    return changed


# ---------------------------------------------------------------- comandi
def confirm(part, cur, old, have):
    """Sul PC, prima di scaricare una parte grande: perché va scaricata, quanto pesa, e la domanda. True = sì."""
    if old.get("asset") == cur["name"]:
        n = sum(1 for k in have.keys() | old["files"].keys() if have.get(k) != old["files"].get(k))
        why = f"{n} file cambiati sul PC: per rimetterli come nella release si riscarica tutta la parte"
    else:
        why = (f"nella release la versione del {when(cur['name'])}"
               + (f", sul PC quella del {when(old['asset'])}" if old.get("asset") else ", sul PC mai scaricata"))
    print(f"{part}: {why} ({mb(cur['size'])})")
    if part == "regions":
        print("  Aggiornate servono solo per le schede delle specie, i calcoli QLever e i disegni SeedThree.")
    try:
        answer = input(f"  Scaricare {part} adesso ({mb(cur['size'])})? [s/N] ").strip().lower()
    except EOFError:   # lanciato senza tastiera (per esempio da un altro programma): vale no
        answer = ""
        print()
    if answer in ("s", "si", "sì", "y", "yes"):
        return True
    print(f"{part}: non scaricata, resta quella del PC")
    return False


def download(parts, ask=False):
    """Scarica le parti cambiate nella release. ask (sul PC): le parti più grandi di ASK_MB solo dopo una conferma."""
    rel = release()
    if rel is None:
        sys.exit(f"La release «{TAG}» non c'è ancora: la crea l'Action «Publish site»")
    mark, files = load_mark(), local_files()
    all_assets = assets(rel)
    for part in PARTS:
        if part not in parts:
            continue
        have = hashes(part, files)
        for _ in range(3):
            cur = current(all_assets, part)
            if cur is None:
                print(f"{part}: nessun archivio nella release")
                mark["parts"][part] = {"asset": None, "files": have}
                break
            old = mark["parts"].get(part) or {}
            if old.get("asset") == cur["name"] and old.get("files") == have:
                print(f"{part}: già aggiornata ({when(cur['name'])})")
                break
            if ask and cur["size"] > ASK_MB * 2**20 and not confirm(part, cur, old, have):
                break
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / cur["name"]
                try:
                    fetch(cur, path)
                except NotFound:   # sostituito da un'Action mentre lo scaricavo: rileggo la release
                    all_assets = assets(rel)
                    continue
                extract(path, {part})
            mark["parts"][part] = {"asset": cur["name"], "files": hashes(part)}
            print(f"{part}: scaricata la versione del {when(cur['name'])} ({mb(cur['size'])}, "
                  f"{len(mark['parts'][part]['files'])} file)")
            break
        else:
            sys.exit(f"{part}: archivio non scaricato")
        save_mark(mark)
    fetch_qlever(assets(rel))   # riletti: un archivio può essere cambiato nel frattempo, gli allegati QLever no
    if merge_isolated():
        print("Più isolato: copiato da qlever/isolated.json in data/records.json")
    # records.json con «Più isolato» copiato è il punto di partenza: upload non lo ricarica solo per questo
    if (mark["parts"].get("other") or {}).get("files") is not None and RECORDS.exists():
        mark["parts"]["other"]["files"]["records.json"] = digest(RECORDS)
        save_mark(mark)


def upload():
    need_token()
    rel = release()
    if rel is None:
        sys.exit(f"La release «{TAG}» non c'è")
    mark, files = load_mark(), local_files()
    changed = []
    try:
        for part in PARTS:
            old = mark["parts"].get(part)
            if old is None:   # non scaricata in questa Action: non si sa cosa sia cambiato, non si tocca
                continue
            have = hashes(part, files)
            if have == old["files"]:
                print(f"{part}: nessuna modifica")
                continue
            if not have or (old["files"] and len(have) < len(old["files"]) * MIN_KEEP):
                sys.exit(f"{part}: {len(have)} file invece di {len(old['files'])}: non la carico (dati da controllare)")
            diff = sum(1 for k in have.keys() | old["files"].keys() if have.get(k) != old["files"].get(k))
            print(f"{part}: {diff} file cambiati, aggiunti o tolti")
            put(rel, part, mark, files)
            changed.append(part)
    finally:   # anche se una parte non si carica: le altre già caricate vanno pubblicate
        out = os.environ.get("GITHUB_OUTPUT")
        if out:
            with open(out, "a", encoding="utf-8") as f:
                f.write(f"changed={'true' if changed else 'false'}\nparts={' '.join(changed)}\n")
        print("Parti caricate: " + (", ".join(changed) if changed else "nessuna"))


def seed():
    """Crea la release, o le parti che le mancano, con i file che sono in data/. Se ha già tutte le parti, niente."""
    need_token()
    rel = release()
    missing = [p for p in PARTS if current(assets(rel) if rel else [], p) is None]
    if not missing:
        print(f"La release «{TAG}» c'è già, con tutte le parti")
        return
    files = local_files()
    can = [p for p in missing if any(part_of(r) == p for r in files)]
    for p in missing:
        if p not in can:
            print(f"::warning::La parte {p} manca nella release e in data/: si ricrea con il prossimo aggiornamento"
                  if IN_ACTION else f"La parte {p} manca nella release e in data/")
    if not can:
        return
    rel = rel or release(create=True)
    mark = {"parts": {}}
    for part in can:
        put(rel, part, mark, files)


def backup():
    need_token()
    download(BACKUP_PARTS)
    rel = release()
    name = f"backup-{datetime.date.today().isoformat()}.tar.gz"
    with tempfile.TemporaryDirectory() as tmp:
        path = pack(set(BACKUP_PARTS), Path(tmp) / name)
        for a in assets(rel):
            if a["name"] == name:   # rilanciata lo stesso giorno: la sostituisce
                delete_asset(a)
        upload_asset(rel, path, name)
        print(f"Copia di riserva {name} ({mb(path.stat().st_size)})")
    copies = sorted((a for a in assets(rel) if re.fullmatch(r"backup-\d{4}-\d\d-\d\d\.tar\.gz", a["name"])),
                    key=lambda a: a["name"])
    for a in copies[:-BACKUPS]:
        delete_asset(a)
        print(f"Tolta la copia {a['name']}")


def restore(day):
    need_token()
    rel = release()
    name = f"backup-{day}.tar.gz"
    found = [a for a in assets(rel) if a["name"] == name] if rel else []
    if not found:
        have = sorted(a["name"][7:17] for a in (assets(rel) if rel else []) if a["name"].startswith("backup-"))
        sys.exit(f"Nessuna copia del {day}. Copie disponibili: {', '.join(have) or 'nessuna'}")
    download(BACKUP_PARTS)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / name
        fetch(found[0], path)
        extract(path, set(BACKUP_PARTS))
    merge_isolated()
    print(f"Rimessa la copia del {day} ({', '.join(BACKUP_PARTS)})")
    upload()


def check():
    """Prima di pubblicare: ogni regione di data/index.json con i suoi due file, i file che il sito legge sempre, e
    la dimensione del sito (come la conta l'Action di Pages: senza .git, .github e i file nascosti)."""
    problems = []
    index = DATA / "index.json"
    idx = {}
    if index.exists():
        idx = json.loads(index.read_text(encoding="utf-8")).get("regions") or {}
    if not idx:
        problems.append("data/index.json manca o è vuoto")
    miss = [f for s in idx for f in (f"{s}.geojson.gz", f"{s}.min.geojson.gz") if not (DATA / "regions" / f).exists()]
    if miss:
        problems.append(f"{len(miss)} file delle regioni mancanti: {', '.join(miss[:10])}")
    for f in ("records.json", "history.json", "regions_boundaries.geojson", "world/index.json"):
        if not (DATA / f).exists():
            problems.append(f"manca data/{f}")
    size = sum(p.stat().st_size for p in ROOT.rglob("*")
               if p.is_file() and not any(x.startswith(".") for x in p.relative_to(ROOT).parts))
    print(f"Sito: {mb(size)} (GitHub Pages pubblica fino a 1 GB), {len(idx)} regioni")
    if size > SITE_MAX:
        problems.append(f"il sito supera 1 GB ({mb(size)})")
    elif size > SITE_WARN:
        print(f"::warning::Il sito pesa {mb(size)}: GitHub Pages pubblica fino a 1 GB")
    if problems:
        sys.exit("Non pubblico:\n- " + "\n- ".join(problems))
    print("Dati completi")


def local_state():
    """Per status.py: ([(parte, motivo)] delle parti di data/ più vecchie della release, [file di data/ cambiati sul
    PC dopo l'ultimo download]); "missing" se la release non c'è ancora, None se non si legge."""
    try:
        rel = release()
        if rel is None:
            return "missing"
        all_assets = assets(rel)
    except (RuntimeError, OSError):
        return None
    mark, files, old_parts, changed = load_mark(), local_files(), [], []
    for part in PARTS:
        cur = current(all_assets, part)
        had = mark["parts"].get(part) or {}
        if cur is None:
            continue
        if had.get("asset") != cur["name"]:
            old_parts.append((part, f"nella release la versione del {when(cur['name'])} ({mb(cur['size'])})"
                                    + (f", sul PC quella del {when(had['asset'])}" if had.get("asset") else ", mai scaricata")))
            continue
        have = hashes(part, files)
        changed += sorted(k for k in have.keys() | had["files"].keys() if have.get(k) != had["files"].get(k))
    return old_parts, changed


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")   # i messaggi di sys.exit
    cmd, rest = (argv[0], argv[1:]) if argv else ("", [])
    if cmd == "download":
        parts = list(PARTS)
        if "--parts" in rest and rest.index("--parts") + 1 < len(rest):
            parts = [p for p in rest[rest.index("--parts") + 1].split(",") if p]
            bad = [p for p in parts if p not in PARTS]
            if bad:
                sys.exit(f"Parti sconosciute: {', '.join(bad)} (ci sono: {', '.join(PARTS)})")
        download(parts, ask=not IN_ACTION and "--yes" not in rest)
    elif cmd == "upload":
        upload()
    elif cmd == "seed":
        seed()
    elif cmd == "backup":
        backup()
    elif cmd == "restore" and len(rest) == 1 and re.fullmatch(r"\d{4}-\d\d-\d\d", rest[0]):
        restore(rest[0])
    elif cmd == "check":
        check()
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
