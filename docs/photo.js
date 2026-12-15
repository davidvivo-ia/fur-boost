// Cover photo picker: a small vision model (MobileNetV3-small backbone + linear head) scores photos in the browser.
// Photos are decoded and scored on the device and are never uploaded.
let phSession, phHead;
async function phLoad() {
  if (phSession) return;
  phHead = await (await fetch('model/photo_head.json')).json();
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
  return new ort.Tensor('float32', x, [1, 3, 224, 224]);
}
async function phScore(img) {
  const out = await phSession.run({[phSession.inputNames[0]]: phTensor(img)}), e = out[phSession.outputNames[0]].data;
  let s = phHead.b; for (let i = 0; i < e.length; i++) s += phHead.w[i] * e[i];
  const pct = phHead.pct.filter(v => v <= s).length;   // share of reference photos scoring lower
  return {s, pct};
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
    rows.sort((a, b) => b.s - a.s);
    out.innerHTML = rows.map((r, i) => `<div class="card ph"><img src="${r.im.src}" alt="${r.name.replace(/[<>"&]/g, '')}">
      <p><b>${i === 0 && rows.length > 1 ? '⭐ Lead with this one' : '#' + (i + 1)}</b><br>Appeal score <b>${r.s.toFixed(0)}</b> · higher than ${r.pct}% of listing photos</p></div>`).join('') +
      `<p class="note wide">${phHead.note}</p>`;
  } catch (e) { out.innerHTML = '<p>Could not score these photos on this device. Try smaller JPEG or PNG files.</p>'; console.error(e); }
}
document.querySelector('#ph-in').onchange = e => phRun(e.target.files);
