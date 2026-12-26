/**
 * Photo worker: runs the photo model away from the page's thread, so the page keeps scrolling and answering while photos
 * are prepared and scored. photo.js starts it, downloads the files and applies the heads.
 *
 * Messages in:  {id, type: 'prepare', runtime}       checks that this browser can run the model and loads the runtime's script
 *               {id, type: 'start', model, wasm}     compiles the runtime and the backbone from their bytes
 *               {id, type: 'embed', file}            one photo to its embedding and quality measures
 * Messages out: {id, result} or {id, error: 'network' | 'start' | 'unreadable' | 'failed', message}
 */
const SIDE = 224;   // the model reads a 224 x 224 crop

// The smallest module that uses fixed-width SIMD, which the vendored runtime is built for: (func (result v128) i32.const 0 i8x16.splat i8x16.popcnt)
const SIMD_PROBE = Uint8Array.of(0, 97, 115, 109, 1, 0, 0, 0, 1, 5, 1, 96, 0, 1, 123, 3, 2, 1, 0, 10, 10, 1, 8, 0, 65, 0, 253, 15, 253, 98, 11);

let session;

/** An error that says which message the visitor should get. */
const failure = (kind, cause) => Object.assign(new Error(String(cause?.message ?? cause)), {kind});

/** Asked before anything large is downloaded: can this browser run the runtime and prepare a photo here, and is the runtime's script within reach? */
function prepare({runtime}) {
  let able = false;
  try { able = typeof OffscreenCanvas === 'function' && typeof createImageBitmap === 'function' && WebAssembly.validate(SIMD_PROBE); } catch { /* no WebAssembly at all */ }
  if (!able) throw failure('start', 'no WebAssembly SIMD or no OffscreenCanvas in this browser');
  try { importScripts(`${runtime}ort.min.js`); } catch (error) { throw failure('network', error); }
  ort.env.wasm.wasmPaths = runtime;
}

async function start({model, wasm}) {
  try {
    Object.assign(ort.env.wasm, {wasmBinary: wasm, numThreads: 1});
    ort.env.logLevel = 'error';
    session = await ort.InferenceSession.create(model);
  } catch (error) { throw failure(navigator.onLine ? 'start' : 'network', error); }   // offline, the runtime's loader script could not be fetched
}

/**
 * One photo as the model sees it. Same preprocessing as training: shorter side to 256, centre crop of 224, pixels from 0
 * to 1 (the backbone file normalises them itself). Returns the embedding and what photo.js needs to judge whether the
 * picture is inside the range of real listing photos: brightness and sharpness (variance of the Laplacian) of the same
 * crop, as in the notebook, the share of flat pixels (a pixel is flat when its four neighbours have its grey level), and
 * the shorter side of the original.
 */
async function embed(file) {
  const bitmap = await createImageBitmap(file).catch(error => { throw failure('unreadable', error); });
  const {width, height} = bitmap, crop = Math.min(width, height) * SIDE / 256;
  const ctx = new OffscreenCanvas(SIDE, SIDE).getContext('2d', {willReadFrequently: true});
  ctx.imageSmoothingQuality = 'high';
  ctx.drawImage(bitmap, (width - crop) / 2, (height - crop) / 2, crop, crop, 0, 0, SIDE, SIDE);
  bitmap.close();
  const rgba = ctx.getImageData(0, 0, SIDE, SIDE).data, pixels = SIDE * SIDE;
  const input = new Float32Array(3 * pixels), grey = new Float32Array(pixels);
  let brightness = 0;
  for (let i = 0; i < pixels; i++) {
    for (let c = 0; c < 3; c++) input[c * pixels + i] = rgba[i * 4 + c] / 255;
    grey[i] = 0.299 * rgba[i * 4] + 0.587 * rgba[i * 4 + 1] + 0.114 * rgba[i * 4 + 2];
    brightness += grey[i];
  }
  let sum = 0, sumSquares = 0, count = 0, flat = 0;
  for (let y = 1; y < SIDE - 1; y++) {
    for (let x = 1; x < SIDE - 1; x++) {
      const i = y * SIDE + x, laplacian = grey[i - 1] + grey[i + 1] + grey[i - SIDE] + grey[i + SIDE] - 4 * grey[i];
      sum += laplacian; sumSquares += laplacian * laplacian; count++;
      if ([i - 1, i + 1, i - SIDE, i + SIDE].every(j => Math.abs(grey[j] - grey[i]) <= 1)) flat++;
    }
  }
  const output = await session.run({[session.inputNames[0]]: new ort.Tensor('float32', input, [1, 3, SIDE, SIDE])});
  return {embedding: Float32Array.from(output[session.outputNames[0]].data), brightness: brightness / pixels,
    sharpness: sumSquares / count - (sum / count) ** 2, flatShare: flat / count, shorterSide: Math.min(width, height)};
}

const ANSWERS = {prepare, start, embed: ({file}) => embed(file)};

addEventListener('message', async ({data: {id, type, ...request}}) => {
  try { postMessage({id, result: await ANSWERS[type](request)}); }
  catch (error) { postMessage({id, error: error.kind ?? 'failed', message: error.message}); }
});
