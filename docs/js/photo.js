/**
 * Cover photo picker: a small vision transformer (DINO ViT-S/16 backbone with 8-bit weights, 23 MB, and three linear heads: appeal, cover score, dog or cat) scores photos on the
 * device. Photos are decoded and scored in the browser and are never uploaded.
 *
 * The backbone runs on ONNX Runtime Web, 12 MB of WebAssembly and script. Both are fetched only when the first photo is
 * added, after a check that this browser can run them; the rest of the app never needs them. The download shows its
 * progress over all files and can be cancelled; backbone and runtime are then kept in the Cache API, so a later visit
 * does not download them again. A worker (photo-worker.js) downloads, prepares each photo and runs the backbone, so the
 * page stays responsive; the heads, which are a few sums, are applied here.
 */
import {$, esc, icon, plural} from './dom.js';
import {portrait} from './portrait.js';

const MAX_PHOTOS = 6;
const FLAT_SHARE = 0.4;                // a picture with more of its area in flat colour than this is a screenshot or a drawing: photos in the tests stay under 0.1, app screenshots are over 0.5

// What the first photo downloads, with the size of each file and the Cache API store that keeps it for the next visit.
const MODEL = {url: 'model/photo_backbone.onnx', bytes: 23.2e6, store: 'fb-photo-model'};
const RUNTIME = {url: 'vendor/ort-wasm-simd-threaded.wasm', bytes: 11.2e6, store: 'fb-photo-runtime'};
const SCRIPT_BYTES = 0.5e6;            // vendor/ort.min.js and its loader, fetched by the worker as scripts
const DOWNLOAD_BYTES = MODEL.bytes + RUNTIME.bytes + SCRIPT_BYTES;
const megabytes = bytes => Math.round(bytes / 1e6);
const ONE_TIME = 'One-time download, kept on this device.';

const SPECIES_URL = 'model/species_head.json';

let worker, ready = false, appealHead, riskHead, speciesHead = null, swap, loading, download;
const calls = new Map();               // requests the worker has not answered yet, by id
const watchers = new Set();            // everyone waiting for the model: {onProgress, stale}
const tell = (text, fraction) => { for (const {onProgress} of watchers) onProgress(text, fraction); };

/** The model could not be fetched (`network`) or could not start on this device. */
export class PhotoModelError extends Error {
  constructor(network, cause) {
    super(network ? 'photo model not downloaded' : 'photo model not started', {cause});
    this.network = network;
  }
}

/** The Cache API store of that name, or null where the browser has none (private windows, pages not served over https). */
async function openCache(name) {
  try { return await caches.open(name); } catch { return null; }
}

/** True when backbone and runtime are both kept on this device. */
const isKept = async () => (await Promise.all([MODEL, RUNTIME].map(async ({url, store}) => (await openCache(store))?.match(url).catch(() => undefined)))).every(Boolean);

/** What tells one published file from the next: the server's tag for it, or its date and size. */
const stamp = response => response.headers.get('etag') ?? `${response.headers.get('last-modified')} ${response.headers.get('content-length')}`;

/**
 * Finds out where one file comes from: its Cache API store when this device already has the published file (offline,
 * the kept copy is used as it is), otherwise the network. Returns its bytes, or the response to read them from with
 * `size`, the file's own length, and `sent`, the bytes that travel: a compressed transfer reports its compressed length.
 */
async function open({url, bytes, store}, signal) {
  const cache = await openCache(store), kept = await cache?.match(url).catch(() => undefined);
  if (kept) {
    const head = await fetch(url, {method: 'HEAD', signal}).catch(() => null);
    if (!head?.ok || stamp(head) === kept.headers.get('x-stamp')) return {data: new Uint8Array(await kept.arrayBuffer())};
  }
  const response = await fetch(url, {signal});
  if (!response.ok) throw new Error(`${url}: HTTP ${response.status}`);
  const length = +response.headers.get('content-length'), size = length && !response.headers.get('content-encoding') ? length : bytes;
  return {url, cache, response, size, sent: length || size};
}

/** Reads a file that `open` found on the network, telling `onBytes` how much of `sent` has arrived, and keeps it for next time. */
async function read({data, url, cache, response, size, sent}, onBytes) {
  if (data) return data;
  const reader = response.body.getReader(), chunks = [];
  let received = 0;
  for (;;) {
    const {done, value} = await reader.read();
    if (done) break;
    chunks.push(value); received += value.length;
    onBytes(Math.min(received / size, 1) * sent);
  }
  data = new Uint8Array(received);
  chunks.reduce((offset, chunk) => { data.set(chunk, offset); return offset + chunk.length; }, 0);
  // A full or blocked store is not an error: the file is still used, and is downloaded again next time.
  await cache?.put(url, new Response(data, {headers: {'content-type': 'application/octet-stream', 'x-stamp': stamp(response)}})).catch(() => {});
  return data;
}

/**
 * Backbone and runtime as bytes, downloading what is not on this device yet with one progress figure over all of it.
 * The runtime's script counts from the start, because the worker has fetched it by then. The bar moves with every
 * chunk; the words change with each megabyte.
 */
async function downloadFiles() {
  download = new AbortController();
  try {
    const sources = await Promise.all([MODEL, RUNTIME].map(file => open(file, download.signal)));
    const done = sources.map(() => 0), total = sources.reduce((sum, source) => sum + (source.sent ?? 0), SCRIPT_BYTES);
    const report = () => {
      const sum = done.reduce((a, b) => a + b, SCRIPT_BYTES);
      tell(`Downloading the photo model: ${megabytes(sum)} of ${megabytes(total)} MB`, sum / total);
    };
    if (total > SCRIPT_BYTES) report();
    return await Promise.all(sources.map((source, i) => read(source, bytes => { done[i] = bytes; report(); })));
  } catch (error) {
    download.abort();   // one file failed: the other stops too
    throw error;
  }
}

/**
 * Sends one request to the worker, starting it when needed, and resolves with its answer. A worker that dies fails
 * every open request, and the next one starts a new worker.
 * @param {object} request  @param {Transferable[]} [handed] buffers the worker takes over instead of copying
 */
function ask(request, handed = []) {
  if (!worker) {
    worker = new Worker(new URL('photo-worker.js', import.meta.url));
    worker.onmessage = ({data: {id, result, error, message}}) => {
      const call = calls.get(id);
      calls.delete(id);
      if (error) call.reject(Object.assign(new Error(message), {kind: error})); else call.resolve(result);
    };
    worker.onerror = event => {
      for (const call of calls.values()) call.reject(Object.assign(new Error(event.message || 'photo worker failed'), {kind: 'start'}));
      calls.clear();
      worker.terminate();
      worker = null; ready = false;
    };
  }
  return new Promise((resolve, reject) => {
    const id = crypto.randomUUID();
    calls.set(id, {resolve, reject});
    worker.postMessage({id, ...request}, handed);
  });
}

async function fetchModel() {
  // Asked before anything large is downloaded: where the model cannot run, 35 MB would be of no use.
  if (typeof WebAssembly !== 'object' || typeof Worker !== 'function') throw new PhotoModelError(false, new Error('no WebAssembly or no Worker in this browser'));
  try { await ask({type: 'prepare', runtime: new URL('vendor/', location.href).href}); }
  catch (error) { throw new PhotoModelError(error.kind === 'network', error); }
  let model, wasm;
  try {
    [appealHead, riskHead] = await Promise.all(['photo_head', 'photo_risk'].map(async file => {
      const response = await fetch(`model/${file}.json`);
      if (!response.ok) throw new Error(`model/${file}.json: HTTP ${response.status}`);
      return response.json();
    }));
    speciesHead ??= await fetchSpeciesHead();
    [model, wasm] = await downloadFiles();
  } catch (error) { throw new PhotoModelError(true, error); }
  try {
    tell('Starting the photo model');
    await ask({type: 'start', model, wasm}, [model.buffer, wasm.buffer]);
  } catch (error) { throw new PhotoModelError(error.kind === 'network', error); }
  ready = true;
  keepRuntimeScripts();
}

/**
 * Asks the service worker (sw.js) to keep the runtime's two scripts with the app's files, so photos can be scored with
 * no connection on a later visit. They are not among the files every visitor gets, because only photo users need them.
 */
function keepRuntimeScripts() {
  navigator.serviceWorker?.ready.then(({active}) => active.postMessage('keep-photo-runtime')).catch(() => {});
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
 * Loads the runtime, the backbone and the heads once; calls made while it loads share the same download.
 * Exported so the tests can reuse the runtime.
 * @param {(text: string, fraction?: number) => void} [onProgress] told what is happening, e.g. "Downloading the photo
 *   model: 12 of 35 MB"; `fraction` (0 to 1) comes with the download only
 * @param {() => boolean} [stale] says the caller no longer wants the model: see stopUnwantedDownload
 */
export async function loadPhotoModel(onProgress = () => {}, stale = () => false) {
  if (ready) return;
  const watcher = {onProgress, stale};
  watchers.add(watcher);
  loading ??= fetchModel().finally(() => { loading = null; });
  try { await loading; } finally { watchers.delete(watcher); }
}

/**
 * Cancel was pressed: stops the download when nobody who asked for the model still wants it. What has arrived so far is
 * dropped; a file that was complete is kept.
 */
export function stopUnwantedDownload() {
  if (loading && [...watchers].every(({stale}) => stale())) download?.abort();
}

/** One line on what the first photo costs in download, or that the model is already on this device. */
export async function photoModelNote() {
  return ready || await isKept() ? 'The photo model is already on this device, so nothing more is downloaded.'
    : `The first photo needs a one-time download of up to ${megabytes(DOWNLOAD_BYTES)} MB: the photo model (${megabytes(MODEL.bytes)} MB) and its runtime. Both are then kept on this device.`;
}

/** What to tell the visitor when scoring failed, for the picker and the Second Look mission. Plain text. */
export const failureText = error => (!(error instanceof PhotoModelError) ? 'These photos could not be scored on this device.'
  : !error.network ? 'The photo model cannot run in this browser. Try again, or use a recent Chrome, Edge, Firefox or Safari.'
  : navigator.onLine ? `The photo model (up to ${megabytes(DOWNLOAD_BYTES)} MB) could not be downloaded. Check the connection, then try again; your photos have not left this device.`
  : `You are offline, and the photo model (up to ${megabytes(DOWNLOAD_BYTES)} MB) is not on this device yet, so it could not be downloaded. Connect once, then try again; your photos have not left this device.`);

/**
 * Guard, not advice: photos darker, blurrier or smaller than 99% of real listing photos are outside the range
 * where the appeal score means anything, so they are set aside. So is a picture that is mostly flat colour: the heads
 * were fitted on photographs and read a screenshot as confidently as a dog. The worker measures, the limits are here.
 */
function qualityWarnings({brightness, sharpness, shorterSide, flatShare}) {
  const limits = appealHead.thr, warnings = [];
  if (brightness < limits.dark) warnings.push('darker than 99% of listing photos');
  if (sharpness < limits.blurry) warnings.push('blurrier than 99% of listing photos');
  if (shorterSide < limits.small) warnings.push('smaller than 99% of listing photos');
  if (flatShare > FLAT_SHARE) warnings.push('mostly flat colour, like a screenshot or a drawing');
  return warnings;
}

/** Scores one photo file: appeal (Pawpularity head), its percentile, the long-stay risk of using it as cover, and its species. */
async function scorePhoto(file) {
  const {embedding, ...measures} = await ask({type: 'embed', file});
  let appeal = appealHead.b, z = riskHead.b;
  for (let i = 0; i < embedding.length; i++) { appeal += appealHead.w[i] * embedding[i]; z += riskHead.w[i] * embedding[i]; }
  const percentile = appealHead.pct.filter(v => v <= appeal).length;   // share of reference photos scoring lower
  return {appeal, percentile, risk: 1 / (1 + Math.exp(-z)), warnings: qualityWarnings(measures), embedding, species: photoSpecies(embedding)};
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

/** Opens a file as an image for its thumbnail; rejects when this browser cannot read it. */
const decode = file => new Promise((resolve, reject) => {
  const image = new Image();
  image.onload = () => resolve(image);
  image.onerror = () => { URL.revokeObjectURL(image.src); reject(new Error(`${file.name} is not a picture this browser can open`)); };
  image.src = URL.createObjectURL(file);
});

/**
 * A file the picker tries to open: an image, or a HEIC photo that some systems hand over without a type. SVG is a drawing
 * that can carry scripts and links, not a photo, so it is left out.
 */
export const isPhotoFile = file => file.type !== 'image/svg+xml' && !/\.svgz?$/i.test(file.name) && (file.type.startsWith('image/') || /\.hei[cf]$/i.test(file.name));

/**
 * Shows progress in `box`: a spinner while the model gets ready, a native progress bar while it downloads (megabytes) and
 * while photos are scored (photos done), one line of text, and a Cancel button. The text is hidden from screen readers
 * there. `status` is given the first line of each step only (getting ready, downloading, starting, scoring), not every
 * megabyte and every photo: four lines at most, so a run with its result is heard in five.
 * @param {HTMLElement} box  @param {HTMLElement} status
 * @param {() => void} onCancel called when Cancel is pressed; the caller stops its run and says so
 * @returns {(text: string, fraction?: number) => void} to pass to scorePhotos as `onProgress`
 */
export function progressView(box, status, onCancel) {
  let said, step;
  return (text, fraction) => {
    if (!$('.ph-progress', box)) {
      box.innerHTML = `<p class="wide ph-progress"><span class="spinner" aria-hidden="true"></span><progress max="1" value="0" hidden></progress> <span class="ph-progress-text" aria-hidden="true"></span>
        <button type="button" class="ghost ph-cancel">Cancel</button><span class="note ph-once" hidden>${ONE_TIME}</span></p>`;
      $('.ph-cancel', box).onclick = onCancel;
    }
    const bar = $('progress', box), measured = fraction !== undefined, downloading = text.startsWith('Downloading');
    bar.hidden = !measured; $('.spinner', box).hidden = measured;
    if (measured) { bar.value = fraction; bar.setAttribute('aria-label', downloading ? 'Photo model download' : 'Photos scored'); }
    $('.ph-once', box).hidden = !downloading;
    if (text === said) return;
    said = text;
    $('.ph-progress-text', box).textContent = `${text}…`;
    const now = text.split(/[:\d]/)[0];   // "Scoring photo 2 of 3" is the step "Scoring photo "
    if (now === step) return;
    step = now;
    status.textContent = downloading ? `${text}. ${ONE_TIME}` : text;
  };
}

/** Frees the memory behind the thumbnails of scored photos once they are no longer on the page. */
export function releasePhotos(photos) {
  for (const photo of photos) URL.revokeObjectURL(photo.image.src);
}

/**
 * Scores image files on the device, one after the other, in the worker. Used by the photo picker and by the Second Look
 * mission. A file the browser cannot open (HEIC outside Safari, a damaged file) is left out and reported through
 * `onSkip`. The caller owns the thumbnails of the photos it gets back: see releasePhotos.
 * @param {File[]} files
 * @param {{onProgress?: (text: string, fraction?: number) => void, onSkip?: (name: string) => void, stale?: () => boolean}} [options]
 *   `onProgress` gets the download in megabytes, then each photo with the share already scored; `stale` says the result
 *   is no longer wanted (a newer selection, or Cancel), so the remaining photos are not scored
 */
export async function scorePhotos(files, {onProgress = () => {}, onSkip = () => {}, stale = () => false} = {}) {
  await loadPhotoModel(onProgress, stale);
  const list = [...files], photos = [];
  try {
    for (const [i, file] of list.entries()) {
      if (stale()) break;
      onProgress(`Scoring photo ${i + 1} of ${list.length}`, i / list.length);
      const image = await decode(file).catch(() => null);
      const scores = image && await scorePhoto(file).catch(error => {
        URL.revokeObjectURL(image.src);
        if (error.kind !== 'unreadable') throw error;
        return null;
      });
      if (scores) photos.push({image, name: file.name, ...scores}); else onSkip(file.name);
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

const SAMPLE_LINE = 'Sample drawings, to show how the picker works; real photos give a real score.';

/**
 * Four sample pictures for a visitor with no pet photos at hand, drawn here in the browser: the app's own drawn portrait
 * (js/portrait.js) on a canvas, once sharp and centred, once dark, once blurred and once small in a corner. No photo of a
 * real animal is used or fetched. They are drawings, so the picker's own guard says their scores are not reliable.
 * @returns {Promise<File[]>} PNG files, the sharp one first
 */
export async function samplePictures() {
  const W = 640, H = 480, BACK = '#ffe1cc';
  const svg = portrait({name: 'Sample', Type: 1, Color1: 3, Age: 36}, 'banner').replace('<svg ', '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="480" ');
  const url = URL.createObjectURL(new Blob([svg], {type: 'image/svg+xml'}));
  const canvasOf = (width, height) => Object.assign(document.createElement('canvas'), {width, height});
  try {
    const drawing = new Image();
    drawing.src = url;
    await drawing.decode();
    const centred = ctx => ctx.drawImage(drawing, (W - 2 * H) / 2, 0, 2 * H, H);   // the banner is twice as wide as tall: its face lands in the middle
    const kinds = [
      ['sample-sharp-centred.png', centred],
      ['sample-dark.png', ctx => { centred(ctx); ctx.fillStyle = 'rgba(0, 0, 0, .9)'; ctx.fillRect(0, 0, W, H); }],
      ['sample-blurred.png', ctx => {   // drawn very small, then stretched: blurred in every browser, with no canvas filter
        const small = canvasOf(W / 20, H / 20);
        small.getContext('2d').drawImage(drawing, (W - 2 * H) / 40, 0, H / 10, H / 20);
        ctx.imageSmoothingEnabled = true; ctx.imageSmoothingQuality = 'high';
        ctx.drawImage(small, 0, 0, W, H);
      }],
      ['sample-small-in-corner.png', ctx => { ctx.fillStyle = BACK; ctx.fillRect(0, 0, W, H); ctx.drawImage(drawing, 180, 0, 600, 480, W - 260, H - 140, 150, 120); }],
    ];
    return await Promise.all(kinds.map(([name, paint]) => new Promise((resolve, reject) => {
      const canvas = canvasOf(W, H);
      paint(canvas.getContext('2d'));
      canvas.toBlob(blob => (blob ? resolve(new File([blob], name, {type: 'image/png'})) : reject(new Error('The sample pictures could not be drawn.'))), 'image/png');
    })));
  } finally {
    URL.revokeObjectURL(url);
  }
}

/**
 * @param {(cover: {risk: number, name: string} | null) => void} onCover told which photo the risk estimate should read
 * @param {object} coverSwap model/cover_swap.json: what the cover slot is worth, measured on the listings
 */
export function initPhotoPicker(onCover, coverSwap) {
  swap = coverSwap;
  const out = $('#ph-out'), drop = $('label[for=ph-in]'), species = $('[name=Type]');
  $('#photo-tool > p').textContent = 'Add 2 to 6 photos of one pet, current cover first. The best is starred; nothing is uploaded.';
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
  // For a visitor with no pet photos at hand: four drawings made in the browser, scored like any selection.
  $('#ph-size').insertAdjacentHTML('afterend', `<p class="ph-try"><button type="button" class="ghost" id="ph-sample">Try with sample pictures</button>
    <span class="note">No photos at hand? Four drawings made in your browser: one sharp, one dark, one blurred, one small in a corner.</span></p>`);
  $('#ph-sample').addEventListener('click', async () => {
    $('#ph-in').value = '';
    try {
      await run(await samplePictures(), true);
    } catch (error) {
      console.warn(error);
      show(`<p class="wide ph-fail">${icon('alert')} The sample pictures could not be drawn in this browser. Choose any two photos from your device instead.</p>`);
      say('The sample pictures could not be drawn in this browser.');
      onCover(null);
    }
  });

  /**
   * @param {Iterable<File>} selection the files chosen, dropped or drawn
   * @param {boolean} [sample] the selection is the sample drawings: the result says so, and the risk estimate never reads them
   */
  async function run(selection, sample = false) {
    const sampleNote = sample ? `<p class="wide ph-sample" id="ph-sample-note"><b>Sample drawings</b>, to show how the picker works; real photos give a real score.</p>` : '';
    const token = ++runs, all = [...selection], images = all.filter(isPhotoFile), files = images.slice(0, MAX_PHOTOS), unread = [];
    const left = () => [all.length - images.length, images.length - files.length, unread], skipped = () => skippedNote(...left());
    if (!files.length) {
      show(skipped());
      say(skippedText(...left()));
      onCover(null);
      return;
    }
    show('');
    // Cancel: the run goes stale, a download nobody else waits for stops, and the focus moves to the file field as the button
    // goes. The field is emptied, so that choosing the same photos again counts as a new choice.
    const cancel = () => {
      runs++;
      stopUnwantedDownload();
      $('#ph-in').value = '';
      $('#ph-in').focus();
      show('<p class="wide">Cancelled: no photo was scored, so the risk estimate does not use a cover photo.</p>');
      say('Cancelled. No photo was scored.');
      onCover(null);
    };
    const view = progressView(out, status, cancel), progress = (text, fraction) => { if (token === runs) view(text, fraction); };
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
        !lead ? '' : sample ? 'The risk estimate above does not use the sample drawings.' : 'The risk estimate above now uses the starred photo.'].filter(Boolean).join(' ');
      show(sampleNote + skipped() + photos.map((p, i) => `<div class="card ph"><img src="${p.image.src}" alt="${esc(p.name)}">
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
      starred = sample ? null : lead;   // the drawings are not this pet: the Species field is not checked against them
      say([sample ? SAMPLE_LINE : '', resultLine(added, {lead, current, clear}), skippedText(...left()), sample ? '' : speciesNote()].filter(Boolean).join(' '));
      onCover(lead && !sample ? {risk: lead.risk, name: lead.name} : null);
    } catch (error) {
      if (token !== runs) return;
      console.warn(error);
      show(`${skipped()}<p class="wide ph-fail">${icon('alert')} ${failureText(error)} The risk estimate does not use a cover photo.</p>
        <p class="wide"><button type="button" class="ghost" id="ph-retry">Retry</button></p>`);
      $('#ph-retry').onclick = () => { $('#ph-in').focus(); run(all, sample); };   // the button is about to go: focus moves to the file field
      say(`${failureText(error)} The risk estimate does not use a cover photo. Press Retry to try again.`);
      onCover(null);
    }
  }

  $('#ph-in').addEventListener('change', e => run(e.target.files));
  for (const type of ['dragenter', 'dragover']) drop.addEventListener(type, e => { e.preventDefault(); drop.classList.add('over'); });
  for (const type of ['dragleave', 'drop']) drop.addEventListener(type, e => { e.preventDefault(); drop.classList.remove('over'); });
  drop.addEventListener('drop', e => run(e.dataTransfer.files));
}
