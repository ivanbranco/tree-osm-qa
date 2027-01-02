// Disegna un modello di SeedThree adattato alle misure di un albero (altezza, larghezza della chioma, circonferenza a
// 1,3 m), su fondo trasparente: di lato e dall'alto (variante) oppure tagliato a 1,3 m e visto dall'alto, senza foglie
// (tronco). Lo usa seedthree/bake.mjs: window.model(specie) -> altezze a cui il modello riesce bene e proporzione della
// sua chioma; window.bake(job) -> { images: { side, top, bare } o { cut } (PNG data URL), meta }.
// Le misure in meta sono in metri del modello; la pagina del sito le porta alla scala dell'albero.
import * as THREE from 'three/webgpu';
import { generate, buildAssets, placeholderAssets, setSun, setWind } from '@st/api/seedthree.js';
import { generateSkeleton } from '@st/core/weber-penn.js';
import { generateDichotomous } from '@st/core/dichotomous.js';
import { individualizePalm } from '@st/core/tree.js';
import { planTrunk } from '@st/core/palm-trunk.js';
import { selfPrune } from '@st/core/self-pruning.js';
import { Rng } from '@st/core/rng.js';
import { SPECIES } from '@st/species/index.js';

const renderer = new THREE.WebGPURenderer({ antialias: true, alpha: true, forceWebGL: new URLSearchParams(location.search).has('webgl') });
renderer.setPixelRatio(1);
renderer.setClearColor(0x000000, 0);
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.4;
document.body.appendChild(renderer.domElement);
await renderer.init();
setWind({ strength: 0 });   // albero fermo

const scene = new THREE.Scene();
scene.add(new THREE.HemisphereLight(0xe8f0ff, 0x5a4a38, 1.6));
const sun = new THREE.DirectionalLight(0xfff4e2, 2.6);
scene.add(sun, sun.target);

const loader = new THREE.TextureLoader(), assetCache = {};
const loadTexture = async (path, { srgb }) => {
  const t = await loader.loadAsync(path);
  t.wrapS = t.wrapT = THREE.RepeatWrapping;
  t.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
  t.anisotropy = 8;
  return t;
};
const assetsFor = async (species) => assetCache[species] ??= await buildAssets({ species, loadTexture, assetsDir: '' });
const lod0 = (group) => (group.levels.find((l) => l.object.userData?.lodName === 'LOD0') ?? group.levels[0]).object;

// palme (foglie «fronds»): un fusto senza rami con un ciuffo di foglie in cima. Non hanno livelli di rami da allungare o
// aprire: si adattano con le loro manopole (fitPalm). Sempre dritte: la pagina disegna il tronco verticale
const isPalm = (species) => SPECIES[species]?.foliageType === 'fronds';
for (const s of Object.values(SPECIES)) if (s.foliageType === 'fronds') Object.assign(s.params, { gnarliness: 0, trunkUndulation: 0, continuationKink: 0, curlUp: 0 });
// tronco della palma, come lo fa SeedThree (individualizePalm + generateDichotomous + planTrunk, lo stesso seme): una
// catena di segmenti di livello 0, uniti in una sola linea
function palmTrunk(shaped, seed) {
  const { params } = individualizePalm(shaped, seed), { stems } = generateDichotomous(params, new Rng(`${shaped.name}:${seed}`));
  for (const s of stems) s.winds ??= s.points.map(() => 0);
  if (params.trunk) planTrunk(stems, params, `${shaped.name}:${seed}`);
  const points = [], radii = [];
  stems.filter((s) => s.level === 0).forEach((s, j) => s.points.forEach((p, i) => { if (j && !i) return; points.push(p); radii.push(s.radii[i]); }));
  let length = 0;
  for (let i = 1; i < points.length; i++) length += points[i].distanceTo(points[i - 1]);
  return { points, radii, length };
}
// raggio e centro del tronco all'altezza y
function trunkPoint(t, y) {
  for (let i = 1; i < t.points.length; i++) {
    const a = t.points[i - 1], b = t.points[i];
    if (b.y >= y) {
      const k = (y - a.y) / Math.max(b.y - a.y, 1e-9);
      return { r: t.radii[i - 1] + (t.radii[i] - t.radii[i - 1]) * k, x: a.x + (b.x - a.x) * k, z: a.z + (b.z - a.z) * k };
    }
  }
  return { r: t.radii.at(-1), x: 0, z: 0 };
}
// tronco dallo scheletro (lo stesso che SeedThree usa per la mesh): raggio e centro all'altezza y, raggio alla base e
// verso la cima, lunghezza, cima e base della chioma (il primo ramo principale; nelle palme la mette measure, dalle
// foglie). parts: il tronco si divide in più fusti (partedTrunk, sharedBole), e lo scheletro dà solo il pezzo in comune
function trunkAt(shaped, seed, y) {
  let t, hb = Infinity, parts = false;
  if (shaped.foliageType === 'fronds') t = palmTrunk(shaped, seed);
  else {
    const grown = generateSkeleton(shaped.params, new Rng(`${shaped.name}:${seed}`)).stems;
    const stems = shaped.params.pruned ? selfPrune(grown, shaped.params.pruned, new Rng(`${shaped.name}:${seed}:pruned`)) : grown;
    t = stems.find((s) => s.level === 0);
    parts = t.role === 'partedTrunk' || t.role === 'sharedBole';
    hb = Math.min(...stems.filter((s) => s.level === 1).map((s) => s.points[0].y), Infinity);
  }
  const top = t.points.at(-1).y;
  return { ...trunkPoint(t, y), rBase: t.radii[0], rTop: trunkPoint(t, top * 0.9).r, trunkLen: t.length, top, hb: isFinite(hb) ? hb : top * 0.3, parts };
}
// Misure esatte dell'albero: altezza e, per 72 direzioni (ogni 2,5°), dove comincia e dove finisce visto da lì. Il
// riquadro di three.js non va bene con le foglie, che sono copie di pochi cartoncini: girando l'albero diventa più largo
// del vero
const DIRS = 72, COS = Array.from({ length: DIRS }, (_, i) => Math.cos(i * Math.PI / DIRS)), SIN = Array.from({ length: DIRS }, (_, i) => Math.sin(i * Math.PI / DIRS));
function outline(obj) {
  if (obj.userData.outline) return obj.userData.outline;
  const lo = new Float64Array(DIRS).fill(Infinity), hi = new Float64Array(DIRS).fill(-Infinity), v = new THREE.Vector3(), M = new THREE.Matrix4();
  let H = 0;
  obj.updateMatrixWorld(true);
  obj.traverse((o) => {
    const a = o.geometry?.attributes.position;
    if (!a) return;
    for (let n = 0; n < (o.isInstancedMesh ? o.count : 1); n++) {
      if (o.isInstancedMesh) { o.getMatrixAt(n, M); M.premultiply(o.matrixWorld); } else M.copy(o.matrixWorld);
      for (let i = 0; i < a.count; i++) {
        v.fromBufferAttribute(a, i).applyMatrix4(M);
        if (v.y > H) H = v.y;
        for (let d = 0; d < DIRS; d++) { const p = v.x * COS[d] + v.z * SIN[d]; if (p < lo[d]) lo[d] = p; if (p > hi[d]) hi[d] = p; }
      }
    }
  });
  return obj.userData.outline = { H, lo, hi };
}
// misure dell'albero girato di dir passi da 2,5° e allargato o stretto di sq (fit)
function measure(res, seed, sq = 1, dir = 0) {
  const { H, lo, hi } = outline(lod0(res.group)), tr = trunkAt(res.shaped, seed, 1.3);
  const d2 = (dir + DIRS / 2) % DIRS, back = dir >= DIRS / 2;   // la profondità: la direzione a 90°
  const box = { min: { x: lo[dir] * sq, z: (back ? -hi[d2] : lo[d2]) * sq }, max: { x: hi[dir] * sq, y: H, z: (back ? -lo[d2] : hi[d2]) * sq } };
  tr.r *= sq; tr.x *= sq; tr.z *= sq;
  if (res.shaped.foliageType === 'fronds') {
    // palma: la chioma comincia dove sono attaccate le foglie più basse (crownDepth sotto la cima del fusto; nelle foglie a
    // ventaglio depth, più la gonna di foglie secche), non dove arrivano (quelle vecchie e secche pendono fino a terra)
    const F = res.shaped.foliage, fan = F?.fan;
    tr.hb = Math.max(0, tr.top - (fan ? (fan.depth ?? 0.55) + (fan.skirt ?? 0.12) * tr.top : F?.crownDepth ?? 1.5));
  }
  if (tr.top < 0.6 * H) tr.parts = true;
  return { H, Wx: box.max.x - box.min.x, Wz: box.max.z - box.min.z, box, tr };
}

// valori della specie: il modello predefinito (altezza H0, chioma W0, raggio del tronco r0) e il preset, per tarare la
// densità; fork0: angolo tra i fusti, se il tronco si divide presto
const baseCache = {};
function baseOf(species) {
  if (baseCache[species]) return baseCache[species];
  const sp = SPECIES[species], p = sp.params;
  const m = measure(generate({ species, seed: 1, controls: { trunks: 1 }, assets: placeholderAssets(species), lod: {} }), 1);
  return baseCache[species] = { p, H0: m.H, W0: (m.Wx + m.Wz) / 2, r0: m.tr.r, fork0: p.trunkForkHeight != null && p.trunkForkAngle > 10 ? p.trunkForkAngle : 0,
    keys: new Set((sp.controls ?? []).map((d) => d.key)), leafSize: sp.foliage?.size, curtain: sp.foliage?.mode === 'willowCurtains' ? sp.foliage.length : null };
}
// Altezze a cui il modello riesce bene, in multipli della sua. Alcune parti hanno lunghezze in metri (il tronco libero
// sotto la prima divisione, i rametti): un albero molto più basso non ha più posto per la chioma (sotto i 3-4 m il platano
// non si disegna), uno molto più alto la perde. bake.mjs prepara solo le classi di altezza dentro questi limiti, e la
// pagina porta comunque ogni variante all'altezza dell'albero
const MODEL_H = { tree: [0.5, 1.6], palm: [0.5, 2.2] };
window.model = (species) => { const { H0, W0 } = baseOf(species); return { h: MODEL_H[isPalm(species) ? 'palm' : 'tree'].map((k) => k * H0), wh: W0 / H0 }; };

// Densità dai valori del preset. Più alto del modello: più rami (rametti e foglie hanno misure assolute, altrimenti la
// chioma resta rada). Chioma più larga del modello rispetto all'altezza: più rami principali (non una stella di pochi
// rami lunghi). Rametti e foglie secondo la larghezza della chioma, non l'altezza (un albero alto con la chioma stretta
// li ha come uno piccolo, altrimenti da soli fanno la chioma larga). Il ciliegio, fatto per un albero da frutto, anche
// più pieno; il salice piangente con le tende ricadenti in proporzione all'albero. Niente fiori (paulonia)
const LENS = ['lengthAbsolute', 'lengthMin', 'lengthMax'];
function density(job, B) {
  const { p, H0, W0, keys } = B, cherry = job.species === 'cherry';
  const f = Math.max(1, job.h / H0), wide = Math.max(1, (job.w / job.h) / (W0 / H0)), fs = Math.max(1, job.w / W0);
  const k = (e) => Math.pow(f, e) * Math.pow(wide, e * 1.2), ks = (e) => Math.pow(fs, e);
  const b = p.branches, gap = p.branchSpacing ?? [], last = p.levels - 1, po = { branches: {}, length: {} };
  // quanti rami: dove il preset dà la distanza tra l'uno e l'altro (branchSpacing) lo decide quella
  po.branches[1] = Math.min(Math.max(30, b[1]), Math.round(b[1] * (cherry ? 1.25 : 1) * k(0.6)));
  if (b[2] && !gap[2]) po.branches[2] = Math.min(Math.max(48, b[2]), Math.round(b[2] * (cherry ? 1.375 : 1) * k(0.5)));
  if (b[3] && !gap[3]) po.branches[3] = Math.min(Math.max(30, b[3]), Math.round(b[3] * (cherry ? 1.2 : 1) * k(0.3)));
  const small = Math.max(0.3, Math.min(1, 1.5 * job.w / W0));   // chioma molto più stretta del modello: anche i rametti si accorciano
  for (const key of LENS) if (p[key]?.[last]) po[key] = { [last]: p[key][last] * ks(0.6) * small };
  for (let l = 2; l <= last; l++) if (gap[l] > 0) (po.branchSpacing ??= {})[l] = gap[l] * ks(0.6) * small;
  // lunghezze in metri dei rami intermedi (per esempio i rami secondari di americanSycamore, 3,4-6 m; il minimo di 1 m
  // dei laterali di douglasFir): non seguono l'albero, e una chioma più stretta del modello resterebbe larga quanto
  // loro. Si accorciano con la larghezza della chioma (lv: quali sono; fit le riduce ancora se non basta)
  const lv = [];
  for (let l = 1; l < last; l++) for (const key of LENS) {
    if (p[key]?.[l] > 0) { (po[key] ??= {})[l] = p[key][l] * Math.min(1, job.w / W0); lv.push([key, l]); }
  }
  const c = keys.has('bloomShare') ? { bloomShare: 0 } : {};
  if (keys.has('leafSize') && B.leafSize) c.leafSize = B.leafSize * ks(0.45) * small ** 0.7;
  if (keys.has('curtainLength') && B.curtain) {
    const r = Math.min(job.h / H0, (job.w / job.h) / (W0 / H0) * job.h / H0);
    c.curtainLength = Math.min(7, Math.max(2, B.curtain * r));
  }
  return { po, c, lv };
}

// Adatta il modello: altezza (lunghezza del tronco), chioma (tre modi, uno dopo l'altro: rami principali più lunghi o
// più corti; al limite più aperti o più chiusi; chiusi del tutto e ancora troppo larga, rami secondari più corti; dove il
// tronco si divide presto, prima l'angolo tra i fusti) e tronco (il raggio a 1,3 m). La forma cambia a scatti con le
// misure (i rami nascono in altri punti): si tiene la prova migliore, e quello che manca lo fa sq, che allarga o stringe un
// po' tutto l'albero
const CLEAR = {}, TRIES = 9, SQ = [0.6, 1.3];
const still = (p) => Object.fromEntries(['curve', 'curveBack', 'curveV', 'zigzagAngle', 'zigzagAngleV', 'twist', 'swing', 'wander']
  .filter((q) => Array.isArray(p[q])).map((q) => [q, { 0: 0 }]));
function fit(job) {
  const { species, seed = 1, h, c, w } = job, ph = placeholderAssets(species), F = SPECIES[species].foliage;
  const B = baseOf(species), D = density(job, B), { p, fork0 } = B, last = p.levels - 1, ang0 = p.downAngle[1], rWant = c / (2 * Math.PI);
  // spazio senza foglie attorno al tronco: in metri nel preset, qui segue la chioma
  if (F?.trunkClearRadius) F.trunkClearRadius = (CLEAR[species] ??= F.trunkClearRadius) * Math.min(1, w / B.W0);
  // tronco dritto, perché quello della pagina lo copra; non dove si divide in più fusti, che restano curvi come nel modello
  const straight = fork0 ? {} : still(p);
  const ctl = { trunks: 1, height: h * p.scale / B.H0, trunkThickness: rWant / (B.r0 * h / B.H0), ...D.c };
  let L1 = p.length[1], L2 = D.po.length[2] ?? p.length[2], ang = ang0, fork = fork0, best = null;
  const aim = (q) => {   // q: rapporto chioma/altezza voluto, diviso per quello ottenuto
    if (fork0) fork = Math.min(1.6 * fork0, Math.max(3, fork * Math.pow(q, 0.8)));
    const want = L1 * Math.pow(q, fork0 ? 0.5 : 0.9);
    if (want < 0.15 && ang <= 12.01 && q < 1 && L2 != null) {
      const k = Math.pow(q, 0.9);
      L2 = Math.max(0.1, L2 * k);
      for (const [key, l] of D.lv) D.po[key][l] *= k;   // anche le lunghezze in metri dei rami intermedi
      for (const key of LENS) if (D.po[key]?.[last]) D.po[key][last] = Math.max(D.po[key][last] * k, p[key][last] * 0.25);
    } else if (want < 0.15 || want > 2.5) ang = Math.min(88, Math.max(12, ang * Math.pow(q, 1.2)));
    L1 = Math.min(2.5, Math.max(0.15, want));
    if (fork0) p.trunkForkAngle = fork;   // un numero solo: non passa da paramOverrides, si cambia nel preset
    ctl.paramOverrides = { ...straight, ...D.po, length: { ...D.po.length, 1: L1, ...(L2 != null ? { 2: L2 } : {}) }, downAngle: { 1: ang } };
    // rami più chiusi del preset: in proporzione anche le differenze di angolo tra l'uno e l'altro
    if (ang < ang0) for (const key of ['downAngleProgress', 'downAngleV']) if (p[key]?.[1]) ctl.paramOverrides[key] = { 1: p[key][1] * ang / ang0 };
  };
  aim((w / h) / (B.W0 / B.H0));
  for (let it = 0; it < TRIES; it++) {
    const m = measure(generate({ species, seed, controls: ctl, assets: ph, lod: {} }), seed);
    if (!(m.H > 0 && m.tr.r > 0)) break;   // niente albero a queste misure: chiederne uno infinito bloccherebbe SeedThree
    const q = (w / h) / ((m.Wx + m.Wz) / 2 / m.H), e = Math.abs(Math.log(q)) + 0.25 * Math.abs(m.H / h - 1);
    if (!best || e < best.e) best = { e, q, ang, fork, ctl: { ...ctl, paramOverrides: structuredClone(ctl.paramOverrides) } };
    if (e < 0.08) break;
    ctl.height *= h / m.H; ctl.trunkThickness *= rWant / m.tr.r;
    aim(q);
  }
  if (!best) return { ctl, sq: 1, forced: true };
  if (fork0) p.trunkForkAngle = best.fork;
  // forzata: rami aperti di oltre 30° rispetto al preset (chiome larghe: i rami scendono fino a terra); chiuderli per
  // le chiome strette dà alberi colonnari credibili
  return { ctl: best.ctl, sq: Math.min(SQ[1], Math.max(SQ[0], best.q)), forced: best.ang - ang0 > 30 };
}

// Adatta la palma: altezza con l'altezza del fusto (le foglie in cima aggiungono quasi la stessa altezza a ogni fusto),
// chioma con la lunghezza delle foglie (da 1 a 8 m; a ventaglio, con il loro gambo, da 0,3 a 2,2 volte quella del
// modello: oltre, la variante esce fuori misura e bake.mjs non la usa), tronco come gli altri alberi. Senza pendenza e senza
// la variazione d'altezza per seme
const PALM_FROND = [1, 8], FAN_FROND = [0.3, 2.2];
function fitPalm(job) {
  const { species, seed = 1, h, c, w } = job, sp = SPECIES[species], ph = placeholderAssets(species), { fan, frondLength: F0 } = sp.foliage;
  const [lo, hi] = fan ? FAN_FROND.map((k) => k * F0) : PALM_FROND, has = new Set([...sp.controls, ...sp.advancedControls ?? []].map((d) => d.key));
  const ctl = { lean: 0, heightVar: 0, trunkHeight: Math.max(1, h - F0 * 0.5), frondLength: F0, trunkThickness: 1, ...(fan ? { stalk: fan.stalk } : {}) };
  // grappoli di datteri, frutti e fiori: hanno misure fisse (1 m, su gambi di 2,3 m), con le foglie corte sarebbero più
  // grandi della chioma: senza, sotto i 3 m di foglia (a ventaglio, sotto 0,6 volte quella del modello)
  const extras = (fan ? ['flowers'] : ['dates', 'fruit', 'flowers', 'bunches']).filter((k) => has.has(k)), short = fan ? F0 * 0.6 : 3;
  for (let it = 0; it < 15; it++) {
    for (const k of extras) if (ctl.frondLength < short) ctl[k] = 0; else delete ctl[k];
    const m = measure(generate({ species, seed, controls: ctl, assets: ph, lod: {} }), seed), W = (m.Wx + m.Wz) / 2;
    if (it === 14 || Math.abs(m.H / h - 1) < 0.02 && Math.abs(W / w - 1) < 0.03) { ctl.trunkThickness = (c / (2 * Math.PI)) / m.tr.r; break; }
    ctl.trunkHeight = Math.max(1, ctl.trunkHeight + (h - m.H));
    ctl.frondLength = Math.min(hi, Math.max(lo, ctl.frondLength * Math.pow(w / W, 0.9)));
    if (fan) ctl.stalk = fan.stalk * ctl.frondLength / F0;
  }
  return { ctl, sq: 1, forced: false };
}

// rotazione attorno al tronco (in passi da 2,5°): di lato si vede la larghezza più vicina a quella voluta (la chioma non
// è tonda)
function bestTurn(obj, w) {
  const { lo, hi } = outline(obj);
  let best = 0, err = Infinity;
  for (let d = 0; d < DIRS; d++) { const e = Math.abs(hi[d] - lo[d] - w); if (e < err) { err = e; best = d; } }
  return best;
}
// toglie l'albero dalla scena e libera la sua geometria (i materiali e le texture della specie restano, condivisi)
const clear = () => { for (const o of [...scene.children]) if (o.userData.tree) {
  scene.remove(o); o.traverse((x) => { if (x.geometry && !x.geometry.userData?.shared) x.geometry.dispose(); }); } };
function shot(cam, w, h) {
  setSun(sun);   // la luce che passa dalle foglie segue il sole di questa vista
  renderer.setSize(w, h, false);
  renderer.domElement.width = w; renderer.domElement.height = h;
  renderer.render(scene, cam);
  return renderer.domElement.toDataURL('image/png');
}
const r3 = (v) => +v.toFixed(3);
// Altezza (metri) fino a cui le foglie coprono l'asse del tronco, dall'immagine di lato appena disegnata (sw × sh px, S px
// per metro, tronco a tx e terreno a gy metri dall'angolo in alto a sinistra): nelle chiome aperte a V (tronco diviso in
// basso, per esempio Cercis canadensis) il tronco della pagina spunterebbe nel vuoto tra i rami. Dall'alto, la prima fascia
// alta il 5% dell'albero coperta almeno a metà
function leafTop(sw, sh, S, tx, gy) {
  const g = new OffscreenCanvas(sw, sh).getContext('2d', { willReadFrequently: true });
  g.drawImage(renderer.domElement, 0, 0);
  const half = Math.max(2, Math.round(0.012 * sh)), W = 2 * half + 1, n = Math.round(0.05 * sh);
  const px = g.getImageData(Math.round(tx * S) - half, 0, W, sh).data;
  const row = Array.from({ length: sh }, (_, y) => { let k = 0; for (let x = 0; x < W; x++) if (px[4 * (y * W + x) + 3] > 100) k++; return k / W; });
  let sum = 0;
  for (let y = 0; y < sh; y++) { sum += row[y] - (y >= n ? row[y - n] : 0); if (y >= n && sum / n >= 0.5) return gy - (y - n) / S; }
  return 0;
}

// centro e raggio del tronco dove la mesh taglia il piano all'altezza y: in alcune specie, per esempio Juniperus
// virginiana, non è dove dice lo scheletro. Il centro è a metà tra i due lati, senza le strisce di corteccia che sporgono
function section(obj, y) {
  const X = [], Z = [], v = [0, 1, 2].map(() => new THREE.Vector3()), at = (a, k) => a.toSorted((p, q) => p - q)[Math.round(k * (a.length - 1))];
  obj.updateMatrixWorld(true);
  obj.traverse((o) => {
    const a = o.geometry?.attributes.position, ix = o.geometry?.index;
    if (!a || o.isInstancedMesh) return;
    for (let i = 0; i + 2 < (ix ?? a).count; i += 3) {
      v.forEach((p, k) => p.fromBufferAttribute(a, ix ? ix.getX(i + k) : i + k).applyMatrix4(o.matrixWorld));
      for (let k = 0; k < 3; k++) {
        const p = v[k], q = v[(k + 1) % 3], s = (y - p.y) / (q.y - p.y);
        if ((p.y - y) * (q.y - y) < 0) { X.push(p.x + (q.x - p.x) * s); Z.push(p.z + (q.z - p.z) * s); }
      }
    }
  });
  if (X.length < 12) return null;
  const [x, z] = [X, Z].map((a) => (at(a, 0.04) + at(a, 0.96)) / 2);
  return { x, z, r: at(X.map((q, i) => Math.hypot(q - x, Z[i] - z)), 0.5) };
}
// Il tronco tagliato a 1,3 m: la camera sta a 1,3 m sul tronco e guarda in basso (sopra non c'è nulla). Solo il tronco,
// senza rami e senza divisioni: nelle specie piccole cominciano più in basso
async function bakeCut(job) {
  const { species, seed = 1, h, c } = job, B = baseOf(species), { p } = B, own = { trunkForkHeight: p.trunkForkHeight, parting: p.parting };
  const ctl = isPalm(species) ? fitPalm(job).ctl : { trunks: 1, height: h * p.scale / B.H0, trunkThickness: 1, paramOverrides: { ...still(p), branches: { 1: 0 } } };
  Object.assign(ctl, { showLeaves: false, paramOverrides: { ...ctl.paramOverrides, radialSegments: { 0: 32 } } });
  p.trunkForkHeight = p.parting = null;
  try {
    let tr;
    for (let it = 0; it < 4; it++) {
      if (tr) ctl.trunkThickness *= (c / (2 * Math.PI)) / tr.r;
      tr = trunkAt(generate({ species, seed, controls: ctl, assets: placeholderAssets(species), lod: {} }).shaped, seed, 1.3);
    }
    const res = generate({ species, seed, controls: ctl, assets: await assetsFor(species), lod: { meshQuality: 1 } }), tree = lod0(res.group);
    tree.userData.tree = true; clear(); scene.add(tree);
    Object.assign(tr, section(tree, 1.3));
    const R = Math.max(tr.rBase * 1.6, tr.r * 2.2), px = 500, cam = new THREE.OrthographicCamera(-R, R, R, -R, 0, 20);
    cam.up.set(0, 0, -1); cam.position.set(tr.x, 1.3, tr.z); cam.lookAt(tr.x, 0, tr.z);
    sun.position.set(tr.x - 3, 10, tr.z + 2); sun.target.position.set(tr.x, 0, tr.z);
    // cut: larghezza dell'immagine e raggio del tronco a 1,3 m
    return { images: { cut: shot(cam, px, px) }, meta: { flare: isPalm(species) ? 0 : res.shaped.params.flare || 0, cut: { span: r3(2 * R), r: r3(tr.r) } } };
  } finally { Object.assign(p, own); clear(); }
}

window.bake = async (job) => {
  if (job.views.includes('cut')) return bakeCut(job);
  const { species, seed = 1, w, h } = job, palm = isPalm(species), { ctl, sq, forced } = palm ? fitPalm(job) : fit(job);
  const assets = await assetsFor(species);
  ctl.paramOverrides = { ...ctl.paramOverrides, radialSegments: { 0: 32, 1: 10 } };   // tronco rotondo: solo la mesh
  const LOD = { meshQuality: 1 };
  const build = (leaves) => { const res = generate({ species, seed, controls: leaves ? ctl : { ...ctl, showLeaves: false }, assets, lod: LOD }), tree = lod0(res.group); tree.userData.tree = true; return { res, tree }; };
  const place = (tree, turn) => { clear(); tree.scale.set(sq, 1, sq); tree.rotation.y = turn; scene.add(tree); };
  const { res, tree } = build(true);
  const dir = bestTurn(tree, w * outline(tree).H / h / sq), turn = dir * Math.PI / DIRS, m = measure(res, seed, sq, dir);
  place(tree, turn);
  { const ca = Math.cos(turn), sa = Math.sin(turn), { x, z } = m.tr; m.tr.x = x * ca + z * sa; m.tr.z = -x * sa + z * ca; }
  // La pagina disegna il tronco come un cono lungo L (raggio zero in cima), allargato alla base nel 15% più basso di L, fino
  // a poco sotto la cima del tronco (top). Il fusto della palma quasi non si assottiglia: L è la lunghezza del cono che a
  // 1,3 m e al 90% dell'altezza ha i suoi raggi (al massimo 50 volte il fusto), e niente allargamento (con L così lungo
  // coprirebbe tutto il fusto). Un tronco diviso in più fusti continua dentro la chioma come se fosse uno solo
  const { tr } = m, q = Math.min(0.98, tr.rTop / tr.r);   // (L - 0,9 cima) / (L - 1,3) = q
  const L = palm ? Math.min(50 * tr.top, Math.max(1.1 * tr.top, (tr.top * 0.9 - 1.3 * q) / (1 - q))) : tr.parts ? m.H * 0.97 : tr.trunkLen;
  const b = m.box, images = {}, meta = {
    H: r3(m.H), Wx: r3(m.Wx), Wz: r3(m.Wz), c: r3(2 * Math.PI * tr.r), L: r3(L), top: r3(palm ? tr.top / 0.92 : tr.parts ? m.H * 0.85 : tr.top), hb: r3(tr.hb),
    flare: palm ? 0 : res.shaped.params.flare || 0, forced,
  };
  if (job.views.includes('side')) {   // di lato, guardando lungo -z; terreno in basso (y = 0); 2 px di margine
    const S = 900 / b.max.y, x0 = b.min.x - 2 / S, y1 = b.max.y + 2 / S;
    const sw = Math.ceil((b.max.x - b.min.x) * S) + 4, sh = Math.ceil(b.max.y * S) + 4;
    const cam = new THREE.OrthographicCamera(x0, x0 + sw / S, y1, y1 - sh / S, 0.1, 500);
    cam.position.set(0, 0, 200); cam.lookAt(0, 0, 0);
    sun.position.set(-30, 50, 60); sun.target.position.set(0, b.max.y / 2, 0);
    images.side = shot(cam, sw, sh);
    meta.side = { w: r3(sw / S), h: r3(sh / S), gy: r3(y1), tx: r3(tr.x - x0) };   // metri: immagine, terreno dall'alto, tronco da sinistra
    // il tronco della pagina finisce dove le foglie lo coprono ancora (almeno poco sopra il primo ramo)
    const y = palm ? Infinity : Math.max(leafTop(sw, sh, S, tr.x - x0, y1), 1.3 * tr.hb);
    if (y < meta.top) { meta.top = r3(y); meta.L = r3(Math.min(L, Math.max(y * 1.25, 0.75 * m.H))); }
  }
  if (job.views.includes('top')) {   // dall'alto: x a destra, z in basso; il centro dell'immagine è il centro della chioma
    const ST = 600 / Math.max(b.max.x - b.min.x, b.max.z - b.min.z), x0 = b.min.x - 2 / ST, z0 = b.min.z - 2 / ST;
    const tw = Math.ceil((b.max.x - b.min.x) * ST) + 4, th = Math.ceil((b.max.z - b.min.z) * ST) + 4;
    const cam = new THREE.OrthographicCamera(x0, x0 + tw / ST, -z0, -z0 - th / ST, 0.1, 500);
    cam.up.set(0, 0, -1); cam.position.set(0, 300, 0); cam.lookAt(0, 0, 0);
    sun.position.set(-20, 80, 30); sun.target.position.set(0, 0, 0);
    images.top = shot(cam, tw, th);
    meta.topv = { w: r3(tw / ST), h: r3(th / ST) };
    // spoglio (chiome dettagliate della mappa, caducifoglie d'inverno): lo stesso albero senza foglie, con la stessa
    // rotazione e la stessa inquadratura della vista con le foglie, così le due immagini si sovrappongono
    if (job.views.includes('bare')) { place(build(false).tree, turn); images.bare = shot(cam, tw, th); }
  }
  clear();
  return { images, meta };
};
window.bakeReady = true;
