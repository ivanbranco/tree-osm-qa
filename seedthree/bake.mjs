// Disegni dettagliati delle finestre di confronto (Tronco a confronto, Tronco visto dall'alto, i primi tre di Alberi
// da record): prepara le immagini dei modelli di SeedThree (https://github.com/SkyeShark/SeedThree, MIT) per le specie
// di seedthree/species.json. Uso, dalla cartella seedthree/: npm install (una volta), poi npm run bake.
//
// 1. Scarica SeedThree alla versione di species.json in seedthree/vendor/ (solo il codice e le texture delle specie).
// 2. Legge gli alberi delle regioni (data/regions) e dei monumentali (data/world): per ogni specie le varianti che
//    servono, cioè le coppie (classe di altezza, classe chioma/altezza) degli alberi con un'altezza leggibile. Le classi
//    di altezza sono solo quelle in cui il modello riesce bene (hk nel manifest): gli alberi più bassi o più alti usano
//    la più vicina, con la stessa proporzione della chioma.
// 3. Disegna con Chrome senza finestra le varianti che mancano (di lato e dall'alto, con il tronco sottile: quello
//    vero lo disegna la pagina), il tronco tagliato a 1,3 m di ogni specie e la corteccia; toglie le varianti che non
//    servono più. Scrive seedthree/img/<specie>/… e seedthree/img/manifest.json, letto dalla pagina.
// Opzioni: --all rifà tutte le immagini (per esempio dopo aver cambiato la versione di SeedThree); --only=datePalm,olive
// lavora solo su quelle specie (chiavi di SeedThree), le altre restano come sono nel manifest (vale anche con --all);
// --jobs=1 quante specie disegnare insieme, ognuna in un Chrome suo (di solito fino a 3).
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import zlib from 'node:zlib';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createServer } from 'vite';
import puppeteer from 'puppeteer-core';
import sharp from 'sharp';
import { bareFx } from './bare.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url)), ROOT = path.resolve(HERE, '..');
const CFG = JSON.parse(fs.readFileSync(path.join(HERE, 'species.json'), 'utf8'));
const SHA = CFG.commit, VENDOR = path.join(HERE, 'vendor', `SeedThree-${SHA.slice(0, 12)}`), IMG = path.join(HERE, 'img');
const MAN = path.join(IMG, 'manifest.json');
const ALL = process.argv.includes('--all'), opt = (k) => process.argv.find((a) => a.startsWith(`--${k}=`))?.slice(k.length + 3);
const ONLY = opt('only')?.split(',').filter(Boolean) ?? null;
const JOBS = Math.max(1, Number(opt('jobs')) || Math.min(3, Math.floor(os.cpus().length / 4)));
// classi: altezza a passi di ×1,6, chioma/altezza a passi di ×1,25 (la pagina usa le stesse: STEPS nel manifest)
const STEPS = { h: 1.6, wh: 1.25 };
const LIMITS = { h: [2, 120], wh: [0.1, 4] };   // fuori da qui niente variante: l'albero resta schematico
const THIN_HC = 50;   // tronco del modello nelle varianti (altezza/circonferenza): sottile, lo copre quello della pagina
const STOCKY_HC = 3;  // altezza/circonferenza minima per il disegno: tronchi più tozzi restano schematici (pagina e
                      // scripts/seedthree_report.py lo leggono dal manifest, come passi, limiti e thin)
const TYP_HC = 12;    // tronco del modello tagliato a 1,3 m (solo la forma: la pagina lo porta alla circonferenza)
const CUT_HK = 4;     // … e la sua classe di altezza minima (6,6 m)
const MIN_CROWNS = 10;   // chiome mappate che servono per la chioma tipica di una specie; con meno, quella del modello
// grandezza delle immagini: il doppio di quella della finestra (schermi ad alta densità), WebP qualità 60
const PX = { side: 336, top: 380, cut: 380, bark: 160 };
const WEBP = { quality: 60, alphaQuality: 70, effort: 6 };

const log = (...a) => console.log(...a);
const exists = (p) => fs.existsSync(p);
const norm = (s) => String(s ?? '').trim().replace(/\s+/g, ' ').toLowerCase();
// f su ogni elemento di list, al massimo n insieme
async function pool(list, n, f) { const q = [...list]; await Promise.all(Array.from({ length: Math.min(n, q.length) }, async (_, i) => { while (q.length) await f(q.shift(), i); })); }

// ---- 1. SeedThree alla versione scelta: il codice (src/) e le texture delle specie usate. Se c'è già tutto, niente rete
const UA = { 'User-Agent': 'dendrosm-seedthree-bake' };
let listing = null;   // i file di questa versione su GitHub, letti solo se manca qualcosa
async function files() {
  if (listing) return listing;
  const u = `https://api.github.com/repos/SkyeShark/SeedThree/git/trees/${SHA}?recursive=1`, r = await fetch(u, { headers: UA });
  if (!r.ok) throw new Error(`${u}: ${r.status}`);
  return listing = new Set((await r.json()).tree.filter((t) => t.type === 'blob').map((t) => t.path));
}
async function download(rel) {
  const out = path.join(VENDOR, rel);
  if (exists(out)) return;
  const r = await fetch(`https://raw.githubusercontent.com/SkyeShark/SeedThree/${SHA}/${rel}`, { headers: UA });
  if (!r.ok) throw new Error(`${rel}: ${r.status}`);
  const buf = Buffer.from(await r.arrayBuffer());
  fs.mkdirSync(path.dirname(out), { recursive: true });
  fs.writeFileSync(out, buf);
}
// modelli di SeedThree: { chiave: preset } (src/species/index.js)
async function ensureVendor() {
  if (!exists(path.join(VENDOR, 'src', 'api', 'seedthree.js'))) {
    log(`Scarico SeedThree ${SHA.slice(0, 7)} (codice)…`);
    await pool([...await files()].filter((p) => (p.startsWith('src/') || p === 'LICENSE') && p !== 'src/api/seedthree.js'), 8, download);
    await download('src/api/seedthree.js');   // per ultimo: se c'è, il codice è completo
  }
  const load = (rel) => import(pathToFileURL(path.join(VENDOR, 'src', rel)).href);
  const { SPECIES } = await load('species/index.js'), { barkLayersFor } = await load('core/tree.js');
  for (const key of Object.values(CFG.species)) {
    const s = SPECIES[key], mark = path.join(VENDOR, `.assets-${key}`);
    if (!s) throw new Error(`SeedThree non ha la specie "${key}" (species.json)`);
    if (exists(mark)) continue;
    log(`Scarico le texture di ${s.latin}…`);
    // le stesse che legge buildAssets di SeedThree (i frutti in 3D, .glb, non si usano); alcune non esistono per tutte
    const maps = (dir, file, more = []) => { const b = file?.replace(/(_albedo)?\.png$/, ''); return b ? [file, ...['normal', 'roughness', ...more].map((x) => `${b}_${x}.png`)].map((x) => `assets/${dir}/${x}`) : []; };
    const need = [...maps('bark', s.bark), ...maps('leaves', s.leaf, ['translucency', 'dry_albedo', 'dryest_albedo']), ...maps('bark', s.deadBark),
      ...maps('bark', s.thatchBark), ...maps('bark', s.headBark), ...maps('bark', s.corkBark, ['height']), ...barkLayersFor(s)?.moss > 0 ? ['assets/bark/moss_albedo.png'] : [],
      ...s.bloomStalks ? ['albedo', 'normal', 'orm'].map((x) => `assets/leaves/${s.bloomStalks.map}_${x}.png`) : []];
    const have = await files();
    await pool([...new Set(need)].filter((p) => have.has(p)), 8, download);
    fs.writeFileSync(mark, '');
  }
  return SPECIES;
}

// ---- 2. Varianti necessarie, dagli alberi dei dati (le stesse regole della pagina: lenM, classi, limiti)
const LEN_UNITS = { m: 1, cm: 0.01, mm: 0.001, km: 1000, ft: 0.3048, in: 0.0254 };
const LEN_ALIASES = { metre: 'm', metres: 'm', meter: 'm', meters: 'm', mt: 'm', mtr: 'm', feet: 'ft', foot: 'ft', inch: 'in', inches: 'in' };
const LEN_RE = /^\s*([+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+))(\s*)([a-zA-Z]*)\s*$/;
const FEET_INCH = /^\s*(?:(\d+)\s*(?:'|’|′|ft|feet|foot)\s*)?(?:(\d+(?:[.,]\d+)?)\s*(?:"|''|”|″|in|inch|inches)\s*)?$/i;
const AMBIG_COMMA = /^[+-]?[1-9]\d{0,2},\d{3}$/;
function lenM(v) {   // come lenM di index.html (metri; null se non è leggibile)
  if (v == null) return null;
  const s = String(v);
  let m = LEN_RE.exec(s);
  if (m) {
    if (AMBIG_COMMA.test(m[1])) return null;
    const n = Number(m[1].replace(',', '.'));
    if (!m[3]) return n;
    const u = m[3].toLowerCase(), c = Object.hasOwn(LEN_ALIASES, u) ? LEN_ALIASES[u] : u;
    return Object.hasOwn(LEN_UNITS, c) ? n * LEN_UNITS[c] : null;
  }
  m = FEET_INCH.exec(s);
  return m && (m[1] || m[2]) ? Number(m[1] || 0) * 0.3048 + Number((m[2] || '0').replace(',', '.')) * 0.0254 : null;
}
const cls = (x, s) => Math.round(Math.log(x) / Math.log(s)), within = (v, [a, b]) => v >= a && v <= b;
// nomi di un albero per i disegni, dal più preciso: la varietà, species com'è scritto, sp_key (come stKey di index.html)
function namesOf(p) {
  const v = String(p['taxon:variety'] || p.variety || p.sp_var || '').trim(), sp = p.sp_key || p.species, m = /^(.*?)\s*\bvar\.?\s+(\S+)/i.exec(v);
  return [v && sp && `${m?.[1] || sp} var. ${m?.[2] || v.split(/\s+/).pop()}`, p.species, p.sp_key].filter(Boolean);
}
// alberi per specie; vale anche ogni altro nome della stessa pianta (synonyms di species.json)
function readTrees(latins) {
  const want = new Map(latins.flatMap((l) => [l, ...CFG.synonyms?.[l] ?? []].map((n) => [norm(n), l]))), out = Object.fromEntries(latins.map((l) => [l, []]));
  const list = fs.readdirSync(path.join(ROOT, 'data', 'regions')).filter((f) => f.endsWith('.geojson.gz') && !f.endsWith('.min.geojson.gz'))
    .map((f) => path.join(ROOT, 'data', 'regions', f));
  const world = path.join(ROOT, 'data', 'world', 'monumental.geojson.gz');
  if (exists(world)) list.push(world);
  const seen = new Set();
  for (const f of list) {
    const d = JSON.parse(zlib.gunzipSync(fs.readFileSync(f)).toString('utf8'));
    for (const ft of d.features ?? []) {
      const p = ft.properties ?? {};
      if (p.stump || !p.species) continue;
      const l = namesOf(p).map((n) => want.get(norm(n))).find(Boolean);
      if (!l || seen.has(p.id)) continue;
      seen.add(p.id);
      const h = lenM(p.height), cd = lenM(p.diameter_crown);
      if (h > 0) out[l].push({ h, wh: cd > 0 ? cd / h : null });
    }
  }
  return out;
}
// varianti di una specie. M: il modello (window.model di bake/bake.js: altezze possibili e chioma/altezza); typ: l'albero
// tipico della scheda, se c'è. need: { variante: quanti alberi la usano }
function plan(trees, M, typ) {
  const log16 = (x) => Math.log(x) / Math.log(STEPS.h), hk = [Math.ceil(log16(M.h[0]) - 1e-9), Math.floor(log16(M.h[1]) + 1e-9)];
  const hkOf = (h) => Math.min(hk[1], Math.max(hk[0], cls(h, STEPS.h))), median = (a) => a.sort((x, y) => x - y)[a.length >> 1];
  const t = trees.filter((x) => within(x.h, LIMITS.h) && (!x.wh || within(x.wh, LIMITS.wh))), wks = t.filter((x) => x.wh).map((x) => cls(x.wh, STEPS.wh));
  // chioma non mappata: la classe mediana della specie, o quella del modello se le chiome mappate sono poche
  const wk0 = wks.length >= MIN_CROWNS ? median(wks) : cls(M.wh, STEPS.wh), hk0 = hkOf(t.length ? STEPS.h ** median(t.map((x) => cls(x.h, STEPS.h))) : Math.sqrt(M.h[0] * M.h[1]));
  const need = { [`${hk0}_${wk0}`]: 0 };   // la più comune c'è sempre, anche se nessun albero ha l'altezza
  for (const x of t) { const k = `${hkOf(x.h)}_${x.wh ? cls(x.wh, STEPS.wh) : wk0}`; need[k] = (need[k] ?? 0) + 1; }
  if (typ && within(typ.h, LIMITS.h) && (!typ.wh || within(typ.wh, LIMITS.wh))) need[`${hkOf(typ.h)}_${typ.wh ? cls(typ.wh, STEPS.wh) : wk0}`] ??= 0;
  return { need, hk, hk0, wk0, n: t.length };
}
// «Albero tipico» della scheda della specie (species_template.html, typTree): alto la mediana dell'altezza, con la
// circonferenza altezza ÷ mediana di altezza/circonferenza e la chioma circonferenza × mediana di chioma/circonferenza,
// dalle mediane di species/records.json (scripts/build_species.py). La sua variante si prepara anche se nessun albero
// mappato la usa. { latino: { h, wh } }; vuoto senza il file
function typicalTrees() {
  const f = path.join(ROOT, 'species', 'records.json'), out = {};
  if (!exists(f)) return out;
  for (const r of JSON.parse(fs.readFileSync(f, 'utf8')).list ?? []) {
    const h = r.med?.height?.[0], hc = r.med?.h_c?.[0], rc = r.med?.cr_c?.[0];
    if (h > 0 && hc > 0) out[norm(r.name)] = { h, wh: rc > 0 ? rc / hc : null };   // chioma/altezza = (h / hc × rc) / h
  }
  return out;
}

// ---- 3. Disegno
const png = (dataUrl) => Buffer.from(dataUrl.split(',')[1], 'base64');
async function toWebp(dataUrl, size, side, out) {   // side: alta size px; le altre: il lato più lungo
  const img = png(dataUrl), m = await sharp(img).metadata(), k = side ? size / m.height : size / Math.max(m.width, m.height);
  await sharp(img).resize(Math.max(1, Math.round(m.width * k)), Math.max(1, Math.round(m.height * k))).webp(WEBP).toFile(out);
}
// mattonella della corteccia: nelle palme solo la parte del tronco (nella stessa immagine ci sono anche le radici, il ciuffo
// e le strisce dei gambi: region dal basso a sinistra, da 0 a 1; regionU nella palma da datteri)
async function toBark(s, out) {
  const img = sharp(path.join(VENDOR, 'assets', 'bark', s.bark)), { width: W, height: H } = await img.metadata();
  const [u0, v0, u1, v1] = s.foliageType === 'fronds' ? s.params.trunk?.region ?? [0, 0, s.params.barkAtlas?.regionU ?? 1, 1] : [0, 0, 1, 1];
  await img.extract({ left: Math.round(u0 * W), top: Math.round((1 - v1) * H), width: Math.round((u1 - u0) * W), height: Math.round((v1 - v0) * H) })
    .resize(PX.bark, PX.bark, { fit: 'fill' }).webp({ quality: 70 }).toFile(out);
}
function chrome() {
  const c = [process.env.CHROME, 'C:/Program Files/Google/Chrome/Application/chrome.exe', 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    'C:/Program Files/Microsoft/Edge/Application/msedge.exe', '/usr/bin/google-chrome', '/usr/bin/chromium', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'];
  const p = c.find((x) => x && exists(x));
  if (!p) throw new Error('Chrome o Edge non trovato: indicarne il percorso nella variabile CHROME');
  return p;
}

// presets: i modelli di SeedThree che species.json non usa (per chiave: il nome può essere diverso, come per una varietà)
const SPECIES = await ensureVendor(), latins = Object.keys(CFG.species);
const presets = Object.entries(SPECIES).filter(([key]) => !Object.values(CFG.species).includes(key)).map(([key, s]) => ({ key, latin: s.latin }));
const old = exists(MAN) ? JSON.parse(fs.readFileSync(MAN, 'utf8')) : null, same = old?.seedthree === SHA, reuse = same && !ALL;
if (ONLY) {
  const bad = ONLY.filter((k) => !Object.values(CFG.species).includes(k));
  if (bad.length) throw new Error(`--only: ${bad.join(', ')} non è in species.json`);
  if (!same) throw new Error('--only serve un manifest della stessa versione di SeedThree: prima npm run bake');
}
const todo = ONLY ? latins.filter((l) => ONLY.includes(CFG.species[l])) : latins;
log('Leggo gli alberi delle regioni e dei monumentali…');
const trees = readTrees([...new Set([...latins, ...presets.map((p) => p.latin)])]), typ = typicalTrees();
const man = { seedthree: SHA, steps: STEPS, limits: LIMITS, thin: THIN_HC, stocky: STOCKY_HC, species: {} };
// specie del manifest nell'ordine di species.json: quelle rifatte e, con --only o se il comando si interrompe, le altre
// com'erano (non con --all: così, rilanciando npm run bake, riprende da quelle che mancano). syn: gli altri nomi (synonyms)
const save = () => fs.writeFileSync(MAN, JSON.stringify({ ...man, species: Object.fromEntries(latins.map((l) => [l, man.species[l] ?? (ONLY || reuse ? old.species[l] : null)])
  .filter(([, v]) => v).map(([l, v]) => [l, { ...v, syn: CFG.synonyms?.[l] }])) }));

const server = await createServer({
  configFile: false, root: path.join(HERE, 'bake'), publicDir: path.join(VENDOR, 'assets'), logLevel: 'error', clearScreen: false,
  resolve: { alias: { '@st': path.join(VENDOR, 'src') } }, server: { port: 5392, strictPort: false, hmr: false, watch: null, fs: { allow: [HERE] } },
  optimizeDeps: { entries: ['index.html'] },   // non landmarks.js
});
await server.listen();
const browsers = [], failed = [];
// pagina nuova per ogni specie, così la memoria delle texture e dei modelli si libera
async function openPage(i) {
  if (!browsers[i]?.connected) browsers[i] = await puppeteer.launch({ executablePath: chrome(), headless: true, args: ['--enable-unsafe-webgpu', '--ignore-gpu-blocklist', '--enable-gpu'] });
  const page = await browsers[i].newPage();
  page.on('pageerror', (e) => log('  [pagina]', e.message));
  await page.goto(server.resolvedUrls.local[0], { waitUntil: 'load', timeout: 180000 });
  await page.waitForFunction('window.bakeReady === true', { timeout: 300000 });
  return page;
}
async function bakeSpecies(latin, i) {
  const key = CFG.species[latin], sp = SPECIES[key], dir = path.join(IMG, key), prev = reuse ? old.species[latin] : null, file = (k, v) => path.join(dir, `${k}_${v}.webp`);
  const page = await openPage(i), bake = (k, hc, views) => { const [hk, wk] = k.split('_').map(Number), h = STEPS.h ** hk; return page.evaluate((j) => window.bake(j), { species: key, h, w: h * STEPS.wh ** wk, c: h / hc, views }); };
  try {
    const pl = plan(trees[latin], await page.evaluate((k) => window.model(k), key), typ[norm(latin)]);
    const S = { key, tile: sp.tileWorldSize ?? 1.5, hk: pl.hk, wk0: pl.wk0, flare: prev?.flare ?? null, cut: prev?.cut ?? null, v: {} };
    // caducifoglie: anche la vista dall'alto spoglia (<k>_bare.webp), per le chiome dettagliate della mappa d'inverno
    const views = ['side', 'top', ...(CFG.evergreen ?? []).includes(key) ? [] : ['bare']];
    if (views.includes('bare')) S.bare = 1;
    if (sp.foliageType === 'fronds') S.rings = 0;   // palme: legno senza anelli annuali nel tronco tagliato (stWood di js/drawing.js)
    fs.mkdirSync(dir, { recursive: true });
    let made = 0, kept = 0;
    for (const k of Object.keys(pl.need).sort()) {
      // non usabile: resta segnata, senza immagini
      if (prev?.v?.[k] && (!prev.v[k].ok || views.every((v) => exists(file(k, v))))) { S.v[k] = prev.v[k]; kept++; continue; }
      const { images, meta: m } = await bake(k, THIN_HC, views), wh = STEPS.wh ** k.split('_')[1];
      made++;
      // usabile: la chioma di lato entro il 15% e i rami non aperti a forza (altrimenti la pagina resta schematica)
      if (!(m.H > 0) || m.forced || !(Math.abs(m.Wx / m.H / wh - 1) <= 0.15) || views.some((v) => !(images[v]?.length > 100))) { S.v[k] = { ok: 0 }; continue; }
      await toWebp(images.side, PX.side, true, file(k, 'side'));
      await toWebp(images.top, PX.top, false, file(k, 'top'));
      if (images.bare) {   // spoglia: rami più spessi e scuri (bare.mjs), dopo la riduzione alla grandezza finale
        await toWebp(images.bare, PX.top, false, file(k, 'bare'));
        const img = await bareFx(fs.readFileSync(file(k, 'bare')));
        await img.webp(WEBP).toFile(file(k, 'bare'));
      }
      S.v[k] = { ok: 1, H: m.H, Wx: m.Wx, Wz: m.Wz, L: m.L, top: m.top, hb: m.hb, side: m.side, topv: m.topv };
      S.flare = m.flare;
      if (made % 10 === 0) log(`  ${latin}: ${made} varianti disegnate…`);
    }
    // il tronco tagliato: uno per specie, nella classe più comune (almeno CUT_HK: più in basso 1,3 m è già verso la cima)
    if (!S.cut || !exists(path.join(dir, 'cut.webp'))) {
      const r = await bake(`${Math.min(pl.hk[1], Math.max(CUT_HK, pl.hk0))}_${pl.wk0}`, TYP_HC, ['cut']);
      await toWebp(r.images.cut, PX.cut, false, path.join(dir, 'cut.webp'));
      S.cut = r.meta.cut; S.flare = r.meta.flare;
    }
    if (!prev || !exists(path.join(dir, 'bark.webp'))) await toBark(sp, path.join(dir, 'bark.webp'));
    // immagini che non servono più
    let removed = 0;
    for (const f of fs.readdirSync(dir)) {
      const k = f.match(/^(-?\d+_-?\d+)_(side|top|bare)\.webp$/);
      if (k && !(S.v[k[1]]?.ok && views.includes(k[2]))) { fs.unlinkSync(path.join(dir, f)); removed++; }
    }
    const bad = Object.keys(S.v).filter((k) => !S.v[k].ok), out = bad.reduce((a, k) => a + pl.need[k], 0);
    log(`${latin}: ${pl.n} alberi con altezza, ${Object.keys(S.v).length} varianti: ${made} nuove, ${kept} già pronte; ${removed} immagini tolte`
      + (bad.length ? `; non riuscite ${bad.join(' ')} (${out} alberi schematici)` : ''));
    man.species[latin] = S;
    save();   // dopo ogni specie: se il comando si interrompe, quelle già fatte restano buone per la volta dopo
  } finally { await page.close(); }
}
try {
  await (await openPage(0)).close();   // la prima volta Vite prepara le librerie: prima di aprire le altre
  // le specie con più varianti per prime, così le ultime non restano su un Chrome solo
  const size = Object.fromEntries(todo.map((l) => [l, new Set(trees[l].map((x) => `${cls(x.h, STEPS.h)}_${x.wh ? cls(x.wh, STEPS.wh) : ''}`)).size]));
  await pool([...todo].sort((a, b) => size[b] - size[a]), JOBS, (l, i) => bakeSpecies(l, i).catch((e) => { failed.push(l); log(`${l}: NON RIUSCITA, ${e.message}`); }));
} finally {
  await Promise.all(browsers.map((b) => b?.close()));
  await server.close();
}
// specie che non servono più (tolte da species.json): via le cartelle
for (const f of fs.readdirSync(IMG, { withFileTypes: true })) {
  if (f.isDirectory() && !Object.values(CFG.species).includes(f.name)) { fs.rmSync(path.join(IMG, f.name), { recursive: true }); log(`Tolta la cartella ${f.name}`); }
}
fs.copyFileSync(path.join(VENDOR, 'LICENSE'), path.join(IMG, 'SeedThree-LICENSE.txt'));   // licenza MIT di SeedThree, con le immagini
const kb = (d) => fs.readdirSync(d, { withFileTypes: true }).reduce((a, f) => a + (f.isDirectory() ? kb(path.join(d, f.name)) : fs.statSync(path.join(d, f.name)).size), 0);
log(`Immagini in seedthree/img: ${(kb(IMG) / 1048576).toFixed(1)} MB`);
// specie di SeedThree con alberi nelle regioni ma senza immagini (da aggiungere a species.json, dopo averle provate);
// non quelle di skip (preset che il bake non sa adattare)
const missing = presets.filter((p) => !(p.key in (CFG.skip ?? {})) && trees[p.latin]?.length).map((p) => `${p.latin} (${trees[p.latin].length})`);
if (missing.length) log(`Specie di SeedThree con alberi nei dati ma senza disegni: ${missing.join(', ')}`);
if (failed.length) { log(`Da rifare (rilanciare npm run bake): ${failed.join(', ')}`); process.exitCode = 1; }
