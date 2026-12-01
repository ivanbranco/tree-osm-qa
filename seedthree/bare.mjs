// Immagine spoglia per le chiome dettagliate della mappa (seedthree/bake.mjs): i rami di SeedThree visti dall'alto sono
// chiari e larghi un pixel, e sulla mappa quasi spariscono. Qui si ingrossano di un pixel (ogni pixel prende il vicino
// più coprente, entro 1 px) e si scuriscono e smorzano un po'. Da applicare una volta sola a ogni immagine.
import sharp from 'sharp';

export const DARK = 0.55, SAT = 0.6;

export async function bareFx(input) {
  const { data, info } = await sharp(input).ensureAlpha().raw().toBuffer({ resolveWithObject: true });
  const { width: W, height: H } = info, out = Buffer.alloc(data.length);
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    let best = (y * W + x) * 4;
    for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) {
      const yy = y + dy, xx = x + dx;
      if (yy < 0 || yy >= H || xx < 0 || xx >= W) continue;
      const j = (yy * W + xx) * 4;
      if (data[j + 3] > data[best + 3]) best = j;
    }
    const i = (y * W + x) * 4, r = data[best], g = data[best + 1], b = data[best + 2];
    const l = 0.3 * r + 0.59 * g + 0.11 * b;
    out[i] = (l + (r - l) * SAT) * DARK; out[i + 1] = (l + (g - l) * SAT) * DARK; out[i + 2] = (l + (b - l) * SAT) * DARK;
    out[i + 3] = data[best + 3];
  }
  return sharp(out, { raw: { width: W, height: H, channels: 4 } });
}
