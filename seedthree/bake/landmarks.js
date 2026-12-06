// Disegna di lato un modello di 3DMR (riferimenti delle finestre di confronto: Torre di Pisa, Statua della Libertà) su
// fondo trasparente. Lo usa seedthree/landmarks.mjs: window.landmark(file, job) -> { url (PNG data URL), w, h, lean }.
// La vista è da +X verso -X (per la Torre di Pisa da est: il sud a sinistra, pende a sinistra come la sagoma
// schematica). job: pxm pixel per metro, h altezza in metri dal terreno alla cima (il modello si porta a questa scala;
// senza, il modello è già in metri), ground "zero" (terreno a y = 0: le fondazioni sotto restano fuori) o "min" (il
// punto più basso del modello), bands [[y massima in metri, colore], …] per colorare il modello a fasce di altezza
// (modelli senza texture). w e h sono le misure dell'immagine in metri.
import * as THREE from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';

window.landmark = async (file, job) => {
  const root = (await new GLTFLoader().loadAsync(file)).scene;
  root.updateMatrixWorld(true);
  let box = new THREE.Box3().setFromObject(root);
  const g0 = job.ground === 'min' ? box.min.y : 0;
  const k = job.h ? job.h / (box.max.y - g0) : 1;
  root.scale.multiplyScalar(k); root.position.y = -g0 * k;
  root.updateMatrixWorld(true);
  box = new THREE.Box3().setFromObject(root);
  if (job.bands) root.traverse((o) => { if (!o.isMesh) return;
    const p = o.geometry.attributes.position, col = new Float32Array(p.count * 3), v = new THREE.Vector3(), C = new THREE.Color();
    for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i).applyMatrix4(o.matrixWorld);
      C.set((job.bands.find((b) => v.y < b[0]) ?? job.bands.at(-1))[1]); col.set([C.r, C.g, C.b], i * 3); }
    o.geometry.setAttribute('color', new THREE.BufferAttribute(col, 3));
    o.material = new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.85, metalness: 0 }); });
  const z0 = box.min.z, z1 = box.max.z, top = box.max.y;
  const W = Math.ceil((z1 - z0) * job.pxm), H = Math.ceil(top * job.pxm);
  const r = new THREE.WebGLRenderer({ antialias: true, alpha: true, preserveDrawingBuffer: true });
  r.setPixelRatio(1); r.setSize(W, H); r.setClearColor(0, 0);
  r.toneMapping = THREE.ACESFilmicToneMapping; r.toneMappingExposure = 1;
  const scene = new THREE.Scene();
  scene.add(root, new THREE.HemisphereLight(0xe8f0ff, 0x6a5a48, 1.3));
  const sun = new THREE.DirectionalLight(0xfff4e2, 2.4); sun.position.set(60, 50, 45); scene.add(sun);
  // camera su +X: la sua destra è -Z, quindi left = -z1 e right = -z0
  const cam = new THREE.OrthographicCamera(-z1, -z0, top, 0, 0.1, 1000);
  cam.position.set(500, 0, 0); cam.lookAt(0, 0, 0);
  r.render(scene, cam);
  // pendenza (solo informativa): centro della pianta per fasce di 4 m fino a 44 m, retta z = a + b·y
  const pts = [];
  root.traverse((o) => { if (!o.isMesh) return;
    const p = o.geometry.attributes.position, v = new THREE.Vector3(), b = {};
    for (let i = 0; i < p.count; i++) { v.fromBufferAttribute(p, i).applyMatrix4(o.matrixWorld);
      const q = Math.floor(v.y / 4); if (q < 0 || q > 10) continue; const s = b[q] ??= [Infinity, -Infinity];
      s[0] = Math.min(s[0], v.z); s[1] = Math.max(s[1], v.z); }
    for (const [q, s] of Object.entries(b)) pts.push([q * 4 + 2, (s[0] + s[1]) / 2]); });
  const my = pts.reduce((a, p) => a + p[0], 0) / pts.length, mz = pts.reduce((a, p) => a + p[1], 0) / pts.length;
  const slope = pts.reduce((a, p) => a + (p[0] - my) * (p[1] - mz), 0) / pts.reduce((a, p) => a + (p[0] - my) ** 2, 0);
  const url = r.domElement.toDataURL('image/png');
  r.dispose();
  return { url, w: z1 - z0, h: top, lean: Math.atan(slope) * 180 / Math.PI };
};
window.landmarkReady = true;
