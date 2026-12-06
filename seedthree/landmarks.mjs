// Riferimenti del disegno dettagliato (finestre di confronto con un albero oltre 40 m): scarica i modelli di 3DMR
// (https://3dmr.eu, CC0) alla revisione scritta qui sotto in seedthree/vendor/, li disegna di lato con Chrome senza
// finestra (bake/landmarks.js) e scrive seedthree/img/<nome>.webp. Uso, dalla cartella seedthree/: npm run landmarks.
// Stampa larghezza e altezza di ogni immagine in metri: vanno in CMP_REF_IMG di index.html se cambiano (nuova
// revisione o nuove misure).
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';
import puppeteer from 'puppeteer-core';
import sharp from 'sharp';

const HERE = path.dirname(fileURLToPath(import.meta.url));
// pisa: https://3dmr.eu/model/112 (ysimonx), già in metri, inclinata; il terreno è y = 0 (le fondazioni restano sotto).
// liberty: https://3dmr.eu/model/74 (phandangle, da Sketchfab: vikramart2001), senza scala né texture: statua e
// piedistallo, senza la base a stella di Fort Wood. Portata a 73,18 m (piedistallo 27,13 m + statua 46,05 m, da
// https://en.wikipedia.org/wiki/Statue_of_Liberty) e colorata a fasce: granito, rame ossidato, fiamma dorata
const MODELS = {
  pisa: { id: 112, rev: 2, job: { ground: 'zero' } },
  liberty: { id: 74, rev: 1, job: { ground: 'min', h: 73.18, bands: [[24.3, '#b9b2a6'], [71.2, '#5f9c86'], [Infinity, '#d4a838']] } },
};
const VENDOR = path.join(HERE, 'vendor');
const PX = 336;   // altezza dell'immagine: come le viste di lato degli alberi (PX.side di bake.mjs), il doppio della finestra
const WEBP = { quality: 60, alphaQuality: 70, effort: 6 };

function chrome() {   // come in bake.mjs
  const c = [process.env.CHROME, 'C:/Program Files/Google/Chrome/Application/chrome.exe', 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    'C:/Program Files/Microsoft/Edge/Application/msedge.exe', '/usr/bin/google-chrome', '/usr/bin/chromium', '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'];
  const p = c.find((x) => x && fs.existsSync(x));
  if (!p) throw new Error('Chrome o Edge non trovato: indicarne il percorso nella variabile CHROME');
  return p;
}
const glb = (m) => `3dmr-${m.id}-${m.rev}.glb`;
for (const m of Object.values(MODELS)) {
  if (fs.existsSync(path.join(VENDOR, glb(m)))) continue;
  console.log(`Scarico il modello 3DMR ${m.id}, revisione ${m.rev}…`);
  const r = await fetch(`https://3dmr.eu/api/model/${m.id}/${m.rev}`, { headers: { 'User-Agent': 'dendrosm-seedthree-bake' } });
  if (!r.ok || !String(r.headers.get('content-type')).includes('gltf')) throw new Error(`3DMR ${m.id}: ${r.status} ${r.headers.get('content-type')}`);
  fs.mkdirSync(VENDOR, { recursive: true });
  fs.writeFileSync(path.join(VENDOR, glb(m)), Buffer.from(await r.arrayBuffer()));
}
const server = await createServer({
  configFile: false, root: path.join(HERE, 'bake'), publicDir: VENDOR, logLevel: 'warn', clearScreen: false,
  server: { port: 5393, strictPort: false, fs: { allow: [HERE] } }, optimizeDeps: { entries: ['landmarks.html'] },   // non bake.js
});
await server.listen();
const browser = await puppeteer.launch({ executablePath: chrome(), headless: true, args: ['--ignore-gpu-blocklist', '--enable-gpu'] });
try {
  const page = await browser.newPage();
  page.on('pageerror', (e) => console.log('  [pagina]', e.message));
  await page.goto(new URL('landmarks.html', server.resolvedUrls.local[0]).href, { waitUntil: 'load', timeout: 180000 });
  await page.waitForFunction('window.landmarkReady === true', { timeout: 120000 });
  for (const [name, m] of Object.entries(MODELS)) {
    // disegnato grande (20 px/m) e poi ridotto: i bordi restano puliti
    const r = await page.evaluate((f, j) => window.landmark(f, j), '/' + glb(m), { ...m.job, pxm: 20 });
    const png = Buffer.from(r.url.split(',')[1], 'base64'), md = await sharp(png).metadata(), out = path.join(HERE, 'img', `${name}.webp`);
    await sharp(png).resize(Math.round(md.width * PX / md.height), PX).webp(WEBP).toFile(out);
    console.log(`seedthree/img/${name}.webp: ${r.w.toFixed(2)} × ${r.h.toFixed(2)} m${name === 'pisa' ? `, pendenza ${r.lean.toFixed(2)}°` : ''}, ${(fs.statSync(out).size / 1024).toFixed(1)} KB`);
  }
} finally {
  await browser.close();
  await server.close();
}
