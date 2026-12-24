/**
 * Cover photo picker: a small vision transformer (DINO ViT-S/16 backbone with 8-bit weights, 23 MB, and three linear heads: appeal, cover score, dog or cat) scores photos on the
 * device. Photos are decoded and scored in the browser and are never uploaded.
 *
 * The backbone runs on ONNX Runtime Web. That runtime is 11 MB of WebAssembly (about 3 MB as sent), so it and the
 * backbone are fetched only when the first photo is added; the rest of the app never needs them. The backbone is
 * downloaded with visible progress and kept in the Cache API, so a later visit does not download it again. The
 * backbone file takes pixels from 0 to 1 and normalises them itself.
 */
import {$, esc, icon, plural} from './dom.js';

const SIDE = 224;                      // the model reads a 224 x 224 crop
const MAX_PHOTOS = 6;
const FLAT_SHARE = 0.4;                // a picture with more of its area in flat colour than this is a screenshot or a drawing: photos in the tests stay under 0.1, app screenshots are over 0.5

const MODEL_URL = 'model/photo_backbone.onnx';
const MODEL_BYTES = 23.2e6;            // size of the backbone: what the visitor is told before and during the download
const MODEL_CACHE = 'fb-photo-model';  // Cache API store that keeps the backbone for the next visit
const megabytes = bytes => Math.round(bytes / 1e6);

const SPECIES_URL = 'model/species_head.json';

let session, appealHead, riskHead, speciesHead = null, swap, loading;
const watchers = new Set();            // progress callbacks of everyone waiting for the model
const tell = (text, fraction) => { for (const watcher of watchers) watcher(text, fraction); };

/** The model could not be fetched (`network`) or could not start on this device. */
export class PhotoModelError extends Error {
  constructor(network, cause) {
    super(network ? 'photo model not downloaded' : 'photo model not started', {cause});
    this.network = network;
  }
}

/** The Cache API store, or null where the browser has none (private windows, pages not served over https). */
async function openCache() {
  try { return await caches.open(MODEL_CACHE); } catch { return null; }
}

/** What tells one published model file from the next: the server's tag for it, or its date and size. */
const stamp = response => response.headers.get('etag') ?? `${response.headers.get('last-modified')} ${response.headers.get('content-length')}`;

/**
 * The backbone file as bytes: from the Cache API when this device already has the published file, otherwise downloaded
 * with progress and kept for next time. Offline, the kept copy is used as it is.
 */
async function modelBytes() {
  const cache = await openCache(), kept = await cache?.match(MODEL_URL).catch(() => undefined);
  if (kept) {
    const head = await fetch(MODEL_URL, {method: 'HEAD'}).catch(() => null);
    if (!head?.ok || stamp(head) === kept.headers.get('x-stamp')) return new Uint8Array(await kept.arrayBuffer());
  }
  const response = await fetch(MODEL_URL);
  if (!response.ok) throw new Error(`${MODEL_URL}: HTTP ${response.status}`);
  // A compressed transfer reports the compressed length, so the known size of the file is used instead.
  const length = +response.headers.get('content-length'), total = length && !response.headers.get('content-encoding') ? length : MODEL_BYTES;
  const reader = response.body.getReader(), chunks = [];
  let received = 0, quarter = -1, text;
  for (;;) {
    const {done, value} = await reader.read();
    if (done) break;
    chunks.push(value); received += value.length;
    // The bar moves with every chunk; the words change only at each quarter, so a screen reader hears five lines, not twenty.
    const fraction = Math.min(received / total, 1), now = Math.floor(fraction * 4);
    if (now !== quarter) { quarter = now; text = `Downloading the photo model: ${megabytes(fraction * total)} of ${megabytes(total)} MB`; }
    tell(text, fraction);
  }
  const bytes = new Uint8Array(received);
  chunks.reduce((offset, chunk) => { bytes.set(chunk, offset); return offset + chunk.length; }, 0);
  // A full or blocked store is not an error: the model still runs, and is downloaded again next time.
  await cache?.put(MODEL_URL, new Response(bytes, {headers: {'content-type': 'application/octet-stream', 'x-stamp': stamp(response)}})).catch(() => {});
  return bytes;
}

async function fetchModel() {
  let bytes;
  try {
    [appealHead, riskHead] = await Promise.all(['photo_head', 'photo_risk'].map(async file => {
      const response = await fetch(`model/${file}.json`);
      if (!response.ok) throw new Error(`model/${file}.json: HTTP ${response.status}`);
      return response.json();
    }));
    if (!window.ort) {
      await new Promise((resolve, reject) => {
        const script = document.createElement('script');
        script.src = 'vendor/ort.min.js'; script.onload = resolve; script.onerror = () => { script.remove(); reject(new Error('vendor/ort.min.js not loaded')); };
        document.head.append(script);
      });
    }
    speciesHead ??= await fetchSpeciesHead();
    bytes = await modelBytes();
  } catch (error) { throw new PhotoModelError(true, error); }
  try {
    tell('Starting the photo model');
    ort.env.wasm.wasmPaths = new URL('vendor/', location.href).href;
    ort.env.wasm.numThreads = 1;
    ort.env.logLevel = 'error';
    session = await ort.InferenceSession.create(bytes);
  } catch (error) { throw new PhotoModelError(false, error); }
}

/**
 * The dog-or-cat head (train/species_head.py), or null when the file is missing or not what is expected: photos are then
 * scored as before and their species is 'unsure'.
 */
async function fetchSpeciesHead() {
  try {
    const head = await (await fetch(SPECIES_URL)).json();
    const sound = Array.isArray(head.w) && head.w.length > 0 && [...head.w, head.b, head.dog_to, head.cat_from].every(Number.isFinite) && head.dog_to < head.cat_from;
    return sound ? head : null;
  } catch { return null; }
}

/**
 * What animal a photo shows, from its embedding: 'dog' or 'cat' only when the head is clear about it (wrong on fewer than
 * 1 in 100 held-out listing covers), otherwise 'unsure': several animals, people, text, or no head on this device yet.
 * The head arrives with the photo model, so call it on embeddings that scorePhotos returned.
 * @param {ArrayLike<number>} embedding
 * @returns {'dog' | 'cat' | 'unsure'}
 */
export function photoSpecies(embedding) {
  if (!speciesHead || embedding?.length !== speciesHead.w.length) return 'unsure';
  let logit = speciesHead.b;
  for (let i = 0; i < embedding.length; i++) logit += speciesHead.w[i] * embedding[i];
  return logit <= speciesHead.dog_to ? 'dog' : logit >= speciesHead.cat_from ? 'cat' : 'unsure';
}

/**
 * Loads the runtime, the backbone and the two heads once; calls made while it loads share the same download.
 * Exported so the tests can reuse the runtime.
 * @param {(text: string, fraction?: number) => void} [onProgress] told what is happening, e.g. "Downloading the photo
 *   model: 12 of 23 MB"; `fraction` (0 to 1) comes with the download only
 */
export async function loadPhotoModel(onProgress) {
  if (session) return;
  if (onProgress) watchers.add(onProgress);
  loading ??= fetchModel().finally(() => { loading = null; });
  try { await loading; } finally { watchers.delete(onProgress); }
}

/** One line on what the first photo costs in download, or that the model is already on this device. */
export async function photoModelNote() {
  const kept = session || await (await openCache())?.match(MODEL_URL).catch(() => undefined);
  return kept ? 'The photo model is already on this device, so nothing more is downloaded.'
    : `The first photo downloads the photo model once: ${megabytes(MODEL_BYTES)} MB, plus about 3 MB of runtime. It is then kept on this device.`;
}

/** What to tell the visitor when scoring failed, for the picker and the Second Look mission. Plain text. */
export const failureText = error => (!(error instanceof PhotoModelError) ? 'These photos could not be scored on this device.'
  : error.network ? `The photo model (${megabytes(MODEL_BYTES)} MB) could not be downloaded. Check the connection, then try again; your photos have not left this device.`
  : 'The photo model was downloaded but could not start in this browser. Try again, or use a recent Chrome, Edge, Firefox or Safari.');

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
 * Laplacian) are measured on the same 224-pixel crop, as in the notebook. So is a picture that is mostly flat
 * colour (a pixel is flat when its four neighbours have its grey level): the heads were fitted on photographs and
 * read a screenshot as confidently as a dog.
 */
function qualityWarnings(rgba, shorterSide) {
  const n = SIDE * SIDE, grey = new Float32Array(n);
  let brightness = 0;
  for (let i = 0; i < n; i++) {
    grey[i] = 0.299 * rgba[i * 4] + 0.587 * rgba[i * 4 + 1] + 0.114 * rgba[i * 4 + 2];
    brightness += grey[i];
  }
  brightness /= n;
  let sum = 0, sumSquares = 0, count = 0, flat = 0;
  for (let y = 1; y < SIDE - 1; y++) {
    for (let x = 1; x < SIDE - 1; x++) {
      const i = y * SIDE + x, laplacian = grey[i - 1] + grey[i + 1] + grey[i - SIDE] + grey[i + SIDE] - 4 * grey[i];
      sum += laplacian; sumSquares += laplacian * laplacian; count++;
      if ([i - 1, i + 1, i - SIDE, i + SIDE].every(j => Math.abs(grey[j] - grey[i]) <= 1)) flat++;
    }
  }
  const sharpness = sumSquares / count - (sum / count) ** 2, limits = appealHead.thr, warnings = [];
  if (brightness < limits.dark) warnings.push('darker than 99% of listing photos');
  if (sharpness < limits.blurry) warnings.push('blurrier than 99% of listing photos');
  if (shorterSide < limits.small) warnings.push('smaller than 99% of listing photos');
  if (flat > count * FLAT_SHARE) warnings.push('mostly flat colour, like a screenshot or a drawing');
  return warnings;
}

/** Scores one decoded image: appeal (Pawpularity head), its percentile, the long-stay risk of using it as cover, and its species. */
async function scorePhoto(image) {
  const {tensor, warnings} = toTensor(image);
  const output = await session.run({[session.inputNames[0]]: tensor});
  const embedding = output[session.outputNames[0]].data;
  let appeal = appealHead.b, z = riskHead.b;
  for (let i = 0; i < embedding.length; i++) { appeal += appealHead.w[i] * embedding[i]; z += riskHead.w[i] * embedding[i]; }
  const percentile = appealHead.pct.filter(v => v <= appeal).length;   // share of reference photos scoring lower
  return {appeal, percentile, risk: 1 / (1 + Math.exp(-z)), warnings, embedding: Float32Array.from(embedding), species: photoSpecies(embedding)};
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
  image.onload = () => resolve(image);
  image.onerror = () => { URL.revokeObjectURL(image.src); reject(new Error(`${file.name} is not a picture this browser can open`)); };
  image.src = URL.createObjectURL(file);
});

/** Lets the browser paint and answer input before the next photo is scored (a hidden tab does not paint, so a timer backs it up). */
const breathe = () => new Promise(resolve => {
  const timer = setTimeout(resolve, 100);
  requestAnimationFrame(() => { clearTimeout(timer); setTimeout(resolve); });
});

/**
 * A file the picker tries to open: an image, or a HEIC photo that some systems hand over without a type. SVG is a drawing
 * that can carry scripts and links, not a photo, so it is left out.
 */
export const isPhotoFile = file => file.type !== 'image/svg+xml' && !/\.svgz?$/i.test(file.name) && (file.type.startsWith('image/') || /\.hei[cf]$/i.test(file.name));

/**
 * Shows progress in `box`: a spinner, or a native progress bar while the model downloads, and one line of text. The text
 * is hidden from screen readers there. `status` is given the first line of each step only (getting ready, downloading,
 * starting, scoring), not every megabyte and every photo: four lines at most, so a run with its result is heard in five.
 * @returns {(text: string, fraction?: number) => void} to pass to scorePhotos as `onProgress`
 */
export function progressView(box, status) {
  let said, step;
  return (text, fraction) => {
    if (!$('.ph-progress', box)) {
      box.innerHTML = `<p class="wide ph-progress"><span class="spinner" aria-hidden="true"></span><progress max="1" value="0" aria-label="Photo model download" hidden></progress> <span class="ph-progress-text" aria-hidden="true"></span></p>`;
    }
    const bar = $('progress', box), downloading = fraction !== undefined;
    bar.hidden = !downloading; $('.spinner', box).hidden = downloading;
    if (downloading) bar.value = fraction;
    if (text === said) return;
    said = text;
    $('.ph-progress-text', box).textContent = `${text}…`;
    const now = text.split(/[:\d]/)[0];   // "Scoring photo 2 of 3" is the step "Scoring photo "
    if (now === step) return;
    step = now;
    status.textContent = text;
  };
}

/** Frees the memory behind the thumbnails of scored photos once they are no longer on the page. */
export function releasePhotos(photos) {
  for (const photo of photos) URL.revokeObjectURL(photo.image.src);
}

/**
 * Decodes and scores image files on the device. Used by the photo picker and by the Second Look mission. A file the
 * browser cannot open (HEIC outside Safari, a damaged file) is left out and reported through `onSkip`. The caller
 * owns the thumbnails of the photos it gets back: see releasePhotos.
 * @param {File[]} files
 * @param {{onProgress?: (text: string, fraction?: number) => void, onSkip?: (name: string) => void, stale?: () => boolean}} [options]
 *   `stale` says the result is no longer wanted, so the remaining photos are not scored
 */
export async function scorePhotos(files, {onProgress = () => {}, onSkip = () => {}, stale = () => false} = {}) {
  await loadPhotoModel(onProgress);
  const list = [...files], photos = [];
  try {
    for (const [i, file] of list.entries()) {
      if (stale()) break;
      onProgress(`Scoring photo ${i + 1} of ${list.length}`);
      await breathe();
      const image = await decode(file).catch(() => null);
      if (!image) { onSkip(file.name); continue; }
      photos.push({image, name: file.name});
      Object.assign(photos.at(-1), await scorePhoto(image));
    }
  } catch (error) {
    releasePhotos(photos);
    throw error;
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

/** How far behind the photo to lead with a photo is, in standard deviations of the cover score of real covers. */
const behind = (photo, lead) => (photo.risk - lead.risk) / swap.long_stay_score.sd_of_cover_score;

/**
 * Where a photo stands as a cover next to the one to lead with, as a word for the screen to phrase.
 * @returns {'lead' | 'unjudged' | 'close' | 'weaker' | 'much weaker'}
 */
export function coverStanding(photo, lead) {
  if (photo === lead) return 'lead';
  if (photo.warnings.length) return 'unjudged';
  const gap = behind(photo, lead);
  return gap < CLEAR_GAP ? 'close' : gap < 1 ? 'weaker' : 'much weaker';
}

/** One sentence on where the swap figure comes from, shared by the picker and the Second Look mission. */
export const swapSource = () => `Measured on ${swap.long_stay_score.three_plus.listings.toLocaleString('en-US')} real listings by comparing each animal's cover with its own other photos. It is a comparison, not an experiment.`;

/**
 * What the picker left out, in words: files that are not images, photos beyond the first MAX_PHOTOS, and files the
 * browser could not open. Empty when nothing was.
 */
function skippedText(notImages, extra, unread) {
  const parts = [];
  if (notImages) parts.push(`${notImages === 1 ? '1 file is not an image and was' : `${notImages} files are not images and were`} left out.`);
  if (extra) parts.push(`Only the first ${MAX_PHOTOS} photos are scored; ${extra === 1 ? '1 more was' : `${extra} more were`} left out.`);
  if (unread.length) parts.push(`${unread.join(', ')} could not be opened by this browser and ${unread.length === 1 ? 'was' : 'were'} left out. Use JPEG or PNG.`);
  return parts.join(' ');
}

/** The same words as a paragraph of the picker. */
const skippedNote = (...left) => (skippedText(...left) ? `<p class="wide skipped">${icon('alert')} ${esc(skippedText(...left))}</p>` : '');

/**
 * The one line a screen reader hears when the photos are scored: how many, and which one to lead with. Photos are
 * numbered in the order they were added and named by their file, because the cards on screen are in cover order.
 */
function resultLine(added, {lead, current, clear}) {
  const scored = `${plural(added.length, 'photo')} scored.`, named = photo => `photo ${added.indexOf(photo) + 1}, ${photo.name}`;
  return !lead ? `${scored} None can be judged as a cover.`
    : added.length < 2 ? `${scored} Add the listing's other photos to see which one should lead.`
    : !current ? `${scored} Lead with ${named(lead)}. The photo you added first cannot be judged.`
    : lead === current ? `${scored} Keep ${named(lead)}, as the cover.`
    : !clear ? `${scored} ${named(lead).replace('p', 'P')} and photo 1 score almost the same, so either can lead.`
    : `${scored} Lead with ${named(lead)}.`;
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

const STANDING = {
  lead: 'The best cover of these photos.',
  unjudged: 'Cannot be judged as a cover.',
  close: 'About as good a cover as the starred photo.',
  weaker: 'A weaker cover than the starred photo.',
  'much weaker': 'A much weaker cover than the starred photo.',
};

/**
 * @param {(cover: {risk: number, name: string} | null) => void} onCover told which photo the risk estimate should read
 * @param {object} coverSwap model/cover_swap.json: what the cover slot is worth, measured on the listings
 */
export function initPhotoPicker(onCover, coverSwap) {
  swap = coverSwap;
  const out = $('#ph-out'), drop = $('label[for=ph-in]'), species = $('[name=Type]');
  $('#photo-tool > p').textContent = 'Add 2 to 6 photos of one pet, current cover first. The best cover is starred; nothing is uploaded.';
  // Progress, the result and failures are announced through the page's #ph-status when it has one, otherwise through a node
  // of the picker's own. #ph-out is no live region, so each of them is heard once.
  if (!$('#ph-status')) out.insertAdjacentHTML('afterend', '<p class="ph-live" id="ph-live" role="status"></p>');
  const status = $('#ph-status') ?? $('#ph-live');
  let starred = null;         // the photo the picker stars, whose species is compared with the form's
  let runs = 0, shown = [];   // only the latest selection renders; `shown` are the photos whose thumbnails are on the page

  /** Replaces what the picker shows and frees the thumbnails that left the page. */
  function show(html, photos = []) {
    out.innerHTML = html;
    releasePhotos(shown);
    shown = photos;
    starred = null;
    speciesNote();   // the note went with the old photos: the Species field no longer points at it
  }

  /**
   * A gentle line under the photos when the starred one is clearly the other animal than the Species field says. While it
   * shows, it describes the Species field, so it is read there too.
   * @returns {string} the line, or '' when there is nothing to check
   */
  function speciesNote() {
    const note = $('#ph-species'), form = species.value === '1' ? 'dog' : 'cat', odd = !!note && !!starred && starred.species !== 'unsure' && starred.species !== form;
    if (odd) species.setAttribute('aria-describedby', note.id); else species.removeAttribute('aria-describedby');
    if (!note) return '';
    note.hidden = !odd;
    note.textContent = odd ? `The starred photo looks like a ${starred.species}, but the form says ${form}. Check the Species field, or that these are this pet's photos.` : '';
    return note.textContent;
  }
  /** Says one line through the status node. The same words as last time are written again, so they are heard again. */
  const say = text => { status.textContent = ''; status.textContent = text; };
  species.addEventListener('change', () => { const line = speciesNote(); if (line) say(line); });   // a note that appears is announced, not only shown

  drop.insertAdjacentHTML('afterend', '<p class="note" id="ph-size"></p>');
  const sizeNote = async () => { $('#ph-size').textContent = await photoModelNote(); };
  sizeNote();

  async function run(selection) {
    const token = ++runs, all = [...selection], images = all.filter(isPhotoFile), files = images.slice(0, MAX_PHOTOS), unread = [];
    const left = () => [all.length - images.length, images.length - files.length, unread], skipped = () => skippedNote(...left());
    if (!files.length) {
      show(skipped());
      say(skippedText(...left()));
      onCover(null);
      return;
    }
    show('');
    const view = progressView(out, status), progress = (text, fraction) => { if (token === runs) view(text, fraction); };
    progress('Getting ready on your device');
    try {
      const added = await scorePhotos(files, {onProgress: progress, onSkip: name => unread.push(name), stale: () => token !== runs});
      if (token !== runs) return releasePhotos(added);
      sizeNote();
      if (!added.length) {
        show(`${skipped()}<p class="wide">Could not score any of these files, so the risk estimate does not use a cover photo.</p>`);
        say(`No photo could be scored. ${skippedText(...left())}`);
        onCover(null);
        return;
      }
      const {lead, current, points, clear} = coverAdvice(added);
      // Photos the model can judge first, then the one to lead with (lowest long-stay score) down to the weakest.
      const photos = [...added].sort((a, b) => (a.warnings.length > 0) - (b.warnings.length > 0) || a.risk - b.risk);
      markRepeats(photos);
      const label = photo => photo === lead ? 'the starred photo' : `#${photos.indexOf(photo) + 1}`;
      const advice = !lead ? 'None of these photos can be judged, so the risk estimate does not use a cover photo.'
        : added.length < 2 ? 'Add the listing\'s other photos to see which one should lead.'
        : !current ? 'The photo you added first cannot be judged, so lead with the starred one.'
        : lead === current ? 'The photo you added first is already the one to lead with. Keep it as the cover.'
        : !clear ? 'The starred photo and the one you added first score almost the same, so either can lead.'
        : `Put the starred photo first instead of the one you added first: worth about <b>${points.toFixed(1)} points</b> off the chance of a 100-day wait, at no cost.`;
      const measured = swap.long_stay_score;
      const aside = [scoresDisagree(photos).size ? '<span class="two-scores">Two different scores: appeal is how much people like a picture; the order follows which photo goes with a shorter wait as cover.</span>' : '',
        lead ? 'The risk estimate above now uses the starred photo.' : ''].filter(Boolean).join(' ');
      show(skipped() + photos.map((p, i) => `<div class="card ph"><img src="${p.image.src}" alt="${esc(p.name)}">
        <span class="badge${p === lead ? ' best' : ''}">${p === lead ? `${icon('star')} ${photos.length > 1 ? 'Lead with this one' : 'Cover photo'}` : `#${i + 1}`}</span>
        ${added.length > 1 && lead ? `<p>${p === added[0] ? '<b>Added first.</b> ' : ''}${STANDING[coverStanding(p, lead)]}</p>` : ''}
        <p>Appeal score <b>${p.appeal.toFixed(0)}</b> · higher than ${p.percentile}% of listing photos</p>
        <div class="meter${p.warnings.length ? ' ctx' : ''}" role="img" aria-label="Higher than ${p.percentile}% of listing photos" style="margin:0 .3rem .5rem"><i style="width:${p.percentile}%"></i></div>
        ${p.warnings.length ? `<p class="warn">${icon('alert')} ${p.warnings.map(esc).join('; ')}. Score not reliable.</p>` : ''}
        ${p.sameAs ? `<p class="same">${icon('copy')} Almost the same picture as ${label(p.sameAs)}. A different angle or place tells adopters more.</p>` : ''}</div>`).join('') +
        `<div class="wide ph-notes"><p class="swap-advice">${advice}</p>
        <p class="note ph-species" id="ph-species" hidden></p>
        ${aside ? `<p class="note">${aside}</p>` : ''}</div>
        <details class="wide ph-how"><summary>How this is scored</summary>
          <p class="note">Each photo gets a cover score: the long-stay score of a listing that leads with it. Photos are ordered by it, and gaps are counted in standard deviations (SD) of the cover scores of real listings. Under ${CLEAR_GAP} SD two photos are a tie. Moving a better photo to the front is worth ${measured.three_plus.cover_minus_second.points.toFixed(1)} points per SD, counted up to ${measured.short_quantiles_sd[90].toFixed(1)} SD. ${swapSource()}</p>
          ${lead && added.length > 1 ? `<ul class="note">${photos.filter(p => p !== lead && !p.warnings.length).map(p => `<li>${esc(p.name)}: ${behind(p, lead).toFixed(1)} SD behind the starred photo</li>`).join('')}</ul>` : ''}
          <p class="note">${esc(appealHead.note)}</p></details>`, added);
      starred = lead;
      say([resultLine(added, {lead, current, clear}), skippedText(...left()), speciesNote()].filter(Boolean).join(' '));
      onCover(lead ? {risk: lead.risk, name: lead.name} : null);
    } catch (error) {
      if (token !== runs) return;
      console.warn(error);
      show(`${skipped()}<p class="wide ph-fail">${icon('alert')} ${failureText(error)} The risk estimate does not use a cover photo.</p>
        <p class="wide"><button type="button" class="ghost" id="ph-retry">Retry</button></p>`);
      $('#ph-retry').onclick = () => { $('#ph-in').focus(); run(all); };   // the button is about to go: focus moves to the file field
      say(`${failureText(error)} The risk estimate does not use a cover photo. Press Retry to try again.`);
      onCover(null);
    }
  }

  $('#ph-in').addEventListener('change', e => run(e.target.files));
  for (const type of ['dragenter', 'dragover']) drop.addEventListener(type, e => { e.preventDefault(); drop.classList.add('over'); });
  for (const type of ['dragleave', 'drop']) drop.addEventListener(type, e => { e.preventDefault(); drop.classList.remove('over'); });
  drop.addEventListener('drop', e => run(e.dataTransfer.files));
}
