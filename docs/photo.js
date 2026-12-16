// Cover photo picker: a small vision model (MobileNetV3-small backbone + linear head) scores photos in the browser.
// Photos are decoded and scored on the device and are never uploaded.
let phSession, phHead, phRisk;
async function phLoad() {
  if (phSession) return;
  [phHead, phRisk] = await Promise.all(['photo_head', 'photo_risk'].map(f => fetch(`model/${f}.json`).then(r => r.json())));
  // The ONNX runtime (11 MB of WebAssembly) is fetched only now, the first time someone scores a photo.
  if (!window.ort) await new Promise((ok, bad) => { const sc = document.createElement('script'); sc.src = 'vendor/ort.min.js'; sc.onload = ok; sc.onerror = bad; document.head.append(sc); });
  ort.env.wasm.wasmPaths = new URL('vendor/', location.href).href; ort.env.wasm.numThreads = 1; ort.env.logLevel = 'error';
  phSession = await ort.InferenceSession.create('model/photo_backbone.onnx');
}
// Same preprocessing as training: shorter side to 256, centre crop 224, ImageNet normalisation.
function phTensor(img) {
  const w = img.naturalWidth || img.width, h = img.naturalHeight || img.height, c = Math.min(w, h) * 224 / 256;
  const cv = document.createElement('canvas'); cv.width = cv.height = 224;
  const g = cv.getContext('2d', {willReadFrequently: true}); g.imageSmoothingQuality = 'high';
  g.drawImage(img, (w - c) / 2, (h - c) / 2, c, c, 0, 0, 224, 224);
  const d = g.getImageData(0, 0, 224, 224).data, x = new Float32Array(3 * 224 * 224), M = [0.485, 0.456, 0.406], S = [0.229, 0.224, 0.225];
  for (let i = 0; i < 224 * 224; i++) for (let k = 0; k < 3; k++) x[k * 50176 + i] = (d[i * 4 + k] / 255 - M[k]) / S[k];
  return {tensor: new ort.Tensor('float32', x, [1, 3, 224, 224]), quality: phQuality(d, Math.min(w, h))};
}
// Brightness, contrast and sharpness (variance of the Laplacian) of the same 224-pixel crop, as in the notebook.
function phQuality(d, minSide) {
  const N = 224, g = new Float32Array(N * N); let m = 0;
  for (let i = 0; i < N * N; i++) { g[i] = 0.299 * d[i * 4] + 0.587 * d[i * 4 + 1] + 0.114 * d[i * 4 + 2]; m += g[i]; }
  m /= N * N; let v = 0; for (let i = 0; i < N * N; i++) v += (g[i] - m) ** 2;
  let lm = 0, l2 = 0, n = 0;
  for (let y = 1; y < N - 1; y++) for (let x = 1; x < N - 1; x++) { const i = y * N + x, l = g[i - 1] + g[i + 1] + g[i - N] + g[i + N] - 4 * g[i]; lm += l; l2 += l * l; n++; }
  const q = {brightness: m, contrast: Math.sqrt(v / (N * N)), sharpness: l2 / n - (lm / n) ** 2, minSide}, t = phHead.thr, warn = [];
  // Guard, not advice: these photos are outside the range of 99% of real listing photos, where the score is unreliable.
  if (q.brightness < t.dark) warn.push('darker than 99% of listing photos'); if (q.sharpness < t.blurry) warn.push('blurrier than 99% of listing photos');
  if (q.minSide < t.small) warn.push('smaller than 99% of listing photos');
  return {...q, warn};
}
async function phScore(img) {
  const {tensor, quality} = phTensor(img), out = await phSession.run({[phSession.inputNames[0]]: tensor}), e = out[phSession.outputNames[0]].data;
  let s = phHead.b, z = phRisk.b; for (let i = 0; i < e.length; i++) { s += phHead.w[i] * e[i]; z += phRisk.w[i] * e[i]; }
  const pct = phHead.pct.filter(v => v <= s).length;   // share of reference photos scoring lower
  // risk: the long-stay score of this photo used as cover (a second head on the same embedding), fed to the risk model
  return {s, pct, risk: 1 / (1 + Math.exp(-z)), warn: quality.warn};
}
function phImage(file) {
  return new Promise((ok, bad) => { const im = new Image(); im.onload = () => ok(im); im.onerror = bad; im.src = URL.createObjectURL(file); });
}
async function phRun(files) {
  const out = document.querySelector('#ph-out'); files = [...files].filter(f => f.type.startsWith('image/')).slice(0, 6);
  if (!files.length) return;
  out.innerHTML = '<p>Scoring on your device…</p>';
  try {
    await phLoad();
    const rows = [];
    for (const f of files) { const im = await phImage(f); rows.push({im, name: f.name, ...(await phScore(im))}); }
    rows.sort((a, b) => (a.warn.length > 0) - (b.warn.length > 0) || b.s - a.s);   // photos the model can judge first, then by appeal
    const lead = rows[0].warn.length ? null : rows[0];           // the cover the risk estimate will read; none if every photo is unreliable
    out.innerHTML = rows.map((r, i) => { const best = r === lead;
      return `<div class="card ph"><img src="${r.im.src}" alt="${r.name.replace(/[<>"&]/g, '')}">
      <span class="badge${best ? ' best' : ''}">${best ? (rows.length > 1 ? '⭐ Lead with this one' : '⭐ Cover photo') : '#' + (i + 1)}</span>
      <p>Appeal score <b>${r.s.toFixed(0)}</b> · higher than ${r.pct}% of listing photos</p>
      <div class="meter${r.warn.length ? ' ctx' : ''}" role="img" aria-label="Higher than ${r.pct}% of listing photos" style="margin:0 .3rem .5rem"><i style="width:${r.pct}%"></i></div>
      ${r.warn.length ? `<p class="warn">⚠ ${r.warn.join('; ')}. Score not reliable.</p>` : ''}</div>`; }).join('') +
      `<p class="note wide">${lead ? 'The risk estimate above now reads the starred photo as the cover. ' : 'None of these photos can be judged, so the risk estimate does not use a cover photo. '}${phHead.note}</p>`;
    await setCover(lead ? {risk: lead.risk, name: lead.name} : null);
  } catch (e) { out.innerHTML = '<p>Could not score these photos on this device. Try smaller JPEG or PNG files.</p>'; console.error(e); }
}
document.querySelector('#ph-in').onchange = e => phRun(e.target.files);
// Drag and drop onto the picker.
const phDrop = document.querySelector('.drop');
['dragenter', 'dragover'].forEach(t => phDrop.addEventListener(t, e => { e.preventDefault(); phDrop.classList.add('over'); }));
['dragleave', 'drop'].forEach(t => phDrop.addEventListener(t, e => { e.preventDefault(); phDrop.classList.remove('over'); }));
phDrop.addEventListener('drop', e => phRun(e.dataTransfer.files));
