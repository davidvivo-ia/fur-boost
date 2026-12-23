/**
 * Cover photo picker: a small vision transformer (DINO ViT-S/16 backbone with 8-bit weights, 23 MB, and two linear heads) scores photos on the
 * device. Photos are decoded and scored in the browser and are never uploaded.
 *
 * The backbone runs on ONNX Runtime Web. That runtime is 11 MB of WebAssembly, so it and the backbone are fetched
 * only when the first photo is added; the rest of the app never needs them. The backbone file takes pixels from 0
 * to 1 and normalises them itself.
 */
import {$, esc, icon} from './dom.js';

const SIDE = 224;                      // the model reads a 224 x 224 crop
const MAX_PHOTOS = 6;

let session, appealHead, riskHead, swap;

/** Loads the runtime, the backbone and the two heads once. Exported so the tests can reuse the runtime. */
export async function loadPhotoModel() {
  if (session) return;
  [appealHead, riskHead] = await Promise.all(['photo_head', 'photo_risk'].map(f => fetch(`model/${f}.json`).then(r => r.json())));
  if (!window.ort) {
    await new Promise((resolve, reject) => {
      const script = document.createElement('script');
      script.src = 'vendor/ort.min.js'; script.onload = resolve; script.onerror = reject;
      document.head.append(script);
    });
  }
  ort.env.wasm.wasmPaths = new URL('vendor/', location.href).href;
  ort.env.wasm.numThreads = 1;
  ort.env.logLevel = 'error';
  session = await ort.InferenceSession.create('model/photo_backbone.onnx');
}

/** Same preprocessing as training: shorter side to 256, centre crop of 224, pixels from 0 to 1. */
function toTensor(image) {
  const width = image.naturalWidth || image.width, height = image.naturalHeight || image.height;
  const crop = Math.min(width, height) * SIDE / 256;
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = SIDE;
  const ctx = canvas.getContext('2d', {willReadFrequently: true});
  ctx.imageSmoothingQuality = 'high';
  ctx.drawImage(image, (width - crop) / 2, (height - crop) / 2, crop, crop, 0, 0, SIDE, SIDE);
  const rgba = ctx.getImageData(0, 0, SIDE, SIDE).data, pixels = SIDE * SIDE;
  const input = new Float32Array(3 * pixels);
  for (let i = 0; i < pixels; i++) {
    for (let c = 0; c < 3; c++) input[c * pixels + i] = rgba[i * 4 + c] / 255;
  }
  return {tensor: new ort.Tensor('float32', input, [1, 3, SIDE, SIDE]), warnings: qualityWarnings(rgba, Math.min(width, height))};
}

/**
 * Guard, not advice: photos darker, blurrier or smaller than 99% of real listing photos are outside the range
 * where the appeal score means anything, so they are set aside. Brightness and sharpness (variance of the
 * Laplacian) are measured on the same 224-pixel crop, as in the notebook.
 */
function qualityWarnings(rgba, shorterSide) {
  const n = SIDE * SIDE, grey = new Float32Array(n);
  let brightness = 0;
  for (let i = 0; i < n; i++) {
    grey[i] = 0.299 * rgba[i * 4] + 0.587 * rgba[i * 4 + 1] + 0.114 * rgba[i * 4 + 2];
    brightness += grey[i];
  }
  brightness /= n;
  let sum = 0, sumSquares = 0, count = 0;
  for (let y = 1; y < SIDE - 1; y++) {
    for (let x = 1; x < SIDE - 1; x++) {
      const i = y * SIDE + x, laplacian = grey[i - 1] + grey[i + 1] + grey[i - SIDE] + grey[i + SIDE] - 4 * grey[i];
      sum += laplacian; sumSquares += laplacian * laplacian; count++;
    }
  }
  const sharpness = sumSquares / count - (sum / count) ** 2, limits = appealHead.thr, warnings = [];
  if (brightness < limits.dark) warnings.push('darker than 99% of listing photos');
  if (sharpness < limits.blurry) warnings.push('blurrier than 99% of listing photos');
  if (shorterSide < limits.small) warnings.push('smaller than 99% of listing photos');
  return warnings;
}

/** Scores one decoded image: appeal (Pawpularity head), its percentile, and the long-stay risk of using it as cover. */
async function scorePhoto(image) {
  const {tensor, warnings} = toTensor(image);
  const output = await session.run({[session.inputNames[0]]: tensor});
  const embedding = output[session.outputNames[0]].data;
  let appeal = appealHead.b, z = riskHead.b;
  for (let i = 0; i < embedding.length; i++) { appeal += appealHead.w[i] * embedding[i]; z += riskHead.w[i] * embedding[i]; }
  const percentile = appealHead.pct.filter(v => v <= appeal).length;   // share of reference photos scoring lower
  return {appeal, percentile, risk: 1 / (1 + Math.exp(-z)), warnings, embedding: Float32Array.from(embedding)};
}

/** Cosine similarity of two embeddings: 1 for the same picture. */
function similarity(a, b) {
  let dot = 0, aa = 0, bb = 0;
  for (let i = 0; i < a.length; i++) { dot += a[i] * b[i]; aa += a[i] * a[i]; bb += b[i] * b[i]; }
  return dot / Math.sqrt(aa * bb);
}

/**
 * Marks each photo that is nearly the same picture as one ranked above it (photo.sameAs = that photo). The limit comes from
 * the listings: 95% of real cover photos have no other cover above 0.90, and from 0.95 two covers are the same picture.
 */
function markRepeats(photos) {
  photos.forEach((photo, i) => { photo.sameAs = photos.slice(0, i).find(above => !above.sameAs && similarity(above.embedding, photo.embedding) >= riskHead.same); });
}

const decode = file => new Promise((resolve, reject) => {
  const image = new Image();
  image.onload = () => resolve(image); image.onerror = reject;
  image.src = URL.createObjectURL(file);
});

/** Decodes and scores image files on the device. Used by the photo picker and by the Second Look mission. */
export async function scorePhotos(files) {
  await loadPhotoModel();
  const photos = [];
  for (const file of files) {
    const image = await decode(file);
    photos.push({image, name: file.name, ...(await scorePhoto(image))});
  }
  return photos;
}

/** True when two embeddings are the same picture (the limit measured on real listings). */
export const samePicture = (a, b) => similarity(a, b) >= riskHead.same;

const CLEAR_GAP = 0.25;   // standard deviations of the cover score; below this two photos are a tie

/**
 * Which photo should lead, and what moving it to the front is worth. `photos` come in the order they were added, so the
 * first one stands for the current cover.
 *
 * The figure is the one measured on real listings (notebook/fur-boost-cover-swap.ipynb): with the cover, the second and the
 * third photo of the same animal scored at once, one standard deviation of the cover's long-stay score counts for more than
 * the same deviation on the second photo. A swap moves the better score into the cover slot and the worse one out of it, so
 * it is worth that difference times the gap between the two photos. The gap is capped at the 90th percentile seen in the
 * listings, because part of any gap between two scores is noise.
 *
 * @returns {{lead: object|null, current: object|null, gap: number, points: number, clear: boolean}}
 */
export function coverAdvice(photos) {
  const judged = photos.filter(p => !p.warnings.length), score = swap.long_stay_score;
  const lead = judged.reduce((best, p) => !best || p.risk < best.risk ? p : best, null), current = judged.includes(photos[0]) ? photos[0] : null;
  const gap = lead && current ? Math.min((current.risk - lead.risk) / score.sd_of_cover_score, score.short_quantiles_sd[90]) : 0;
  return {lead, current, gap, points: gap * score.three_plus.cover_minus_second.points, clear: gap >= CLEAR_GAP};
}

/** One sentence on where the swap figure comes from, shared by the picker and the Second Look mission. */
export const swapSource = () => `Measured on ${swap.long_stay_score.three_plus.listings.toLocaleString('en-US')} real listings by comparing each animal's cover with its own other photos. It is a comparison, not an experiment.`;

/** What the picker left out, in words: files that are not images and photos beyond the first MAX_PHOTOS. Empty when nothing was. */
function skippedNote(notImages, extra) {
  const parts = [];
  if (notImages) parts.push(`${notImages === 1 ? '1 file is not an image and was' : `${notImages} files are not images and were`} left out.`);
  if (extra) parts.push(`Only the first ${MAX_PHOTOS} photos are scored; ${extra === 1 ? '1 more was' : `${extra} more were`} left out.`);
  return parts.length ? `<p class="wide skipped">${icon('alert')} ${parts.join(' ')}</p>` : '';
}

/**
 * The photos whose appeal score and place in the cover-score order disagree: a photo ranked above another one that
 * has the higher appeal score, and that other one. `photos` are in cover-score order; unjudged photos have no cover score.
 */
function scoresDisagree(photos) {
  const judged = photos.filter(p => !p.warnings.length), odd = new Set();
  judged.forEach((above, i) => {
    for (const below of judged.slice(i + 1)) {
      if (below.appeal > above.appeal) { odd.add(above); odd.add(below); }
    }
  });
  return odd;
}

/**
 * @param {(cover: {risk: number, name: string} | null) => void} onCover told which photo the risk estimate should read
 * @param {object} coverSwap model/cover_swap.json: what the cover slot is worth, measured on the listings
 */
export function initPhotoPicker(onCover, coverSwap) {
  swap = coverSwap;
  const out = $('#ph-out'), drop = $('.drop');

  async function run(fileList) {
    const images = [...fileList].filter(f => f.type.startsWith('image/')), files = images.slice(0, MAX_PHOTOS);
    const skipped = skippedNote(fileList.length - images.length, images.length - files.length);
    if (!files.length) {
      out.innerHTML = skipped;
      if (skipped) onCover(null);
      return;
    }
    out.innerHTML = '<p class="wide"><span class="spinner" aria-hidden="true"></span> Scoring on your device…</p>';
    try {
      const added = await scorePhotos(files), {lead, current, points, clear} = coverAdvice(added);
      // Photos the model can judge first, then the one to lead with (lowest long-stay score) down to the weakest.
      const photos = [...added].sort((a, b) => (a.warnings.length > 0) - (b.warnings.length > 0) || a.risk - b.risk);
      markRepeats(photos);
      const label = photo => photo === lead ? 'the starred photo' : `#${photos.indexOf(photo) + 1}`;
      const advice = !lead ? 'None of these photos can be judged, so the risk estimate does not use a cover photo.'
        : added.length < 2 ? 'Add the listing\'s other photos to see which one should lead.'
        : !current ? 'The photo you added first cannot be judged, so lead with the starred one.'
        : lead === current ? 'The photo you added first is already the one to lead with. Keep it as the cover.'
        : !clear ? 'The starred photo and the one you added first score almost the same, so either can lead.'
        : `Leading with the starred photo instead of the one you added first is worth about <b>${points.toFixed(1)} points</b> off the chance of a 100-day wait. It costs nothing.`;
      const twoScores = scoresDisagree(photos);
      out.innerHTML = skipped + photos.map((p, i) => `<div class="card ph"><img src="${p.image.src}" alt="${esc(p.name)}">
        <span class="badge${p === lead ? ' best' : ''}">${p === lead ? `${icon('star')} ${photos.length > 1 ? 'Lead with this one' : 'Cover photo'}` : `#${i + 1}`}</span>
        ${added.length > 1 ? `<p>${p === added[0] ? '<b>Added first.</b> ' : ''}${p === lead ? 'Best cover score of these photos.' : p.warnings.length ? 'No cover score.'
          : `Cover score <b>${((p.risk - lead.risk) / swap.long_stay_score.sd_of_cover_score).toFixed(1)} SD</b> behind the starred photo.`}</p>` : ''}
        <p>Appeal score <b>${p.appeal.toFixed(0)}</b> · higher than ${p.percentile}% of listing photos</p>
        ${twoScores.has(p) ? '<p class="note two-scores">Two different scores: appeal is how much people like a picture, the cover score is the long-stay score of leading with it. The order here follows the cover score.</p>' : ''}
        <div class="meter${p.warnings.length ? ' ctx' : ''}" role="img" aria-label="Higher than ${p.percentile}% of listing photos" style="margin:0 .3rem .5rem"><i style="width:${p.percentile}%"></i></div>
        ${p.warnings.length ? `<p class="warn">${icon('alert')} ${p.warnings.join('; ')}. Score not reliable.</p>` : ''}
        ${p.sameAs ? `<p class="same">${icon('copy')} Almost the same picture as ${label(p.sameAs)}. A different angle or place tells adopters more.</p>` : ''}</div>`).join('') +
        `<p class="wide swap-advice">${advice}</p>
        <p class="note wide">${lead ? 'The risk estimate above now reads the starred photo as the cover. ' : ''}${added.length > 1 && lead ? `Photos are ordered by the cover score: the long-stay score of a photo used as cover, in standard deviations (SD) of real covers. ${swapSource()} ` : ''}${esc(appealHead.note)}</p>`;
      onCover(lead ? {risk: lead.risk, name: lead.name} : null);
    } catch (error) {
      out.innerHTML = `${skipped}<p class="wide">Could not score these photos on this device, so the risk estimate does not use a cover photo. Try smaller JPEG or PNG files.</p>`;
      console.warn(error);
      onCover(null);
    }
  }

  $('#ph-in').addEventListener('change', e => run(e.target.files));
  for (const type of ['dragenter', 'dragover']) drop.addEventListener(type, e => { e.preventDefault(); drop.classList.add('over'); });
  for (const type of ['dragleave', 'drop']) drop.addEventListener(type, e => { e.preventDefault(); drop.classList.remove('over'); });
  drop.addEventListener('drop', e => run(e.dataTransfer.files));
}
