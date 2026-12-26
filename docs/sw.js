/**
 * Fur Boost service worker: after the first visit the app's own files are answered from this device, so a reload with no
 * connection works and a later visit downloads nothing.
 *
 * - Cache first, one cache per VERSION. VERSION is the first 12 hex digits of the SHA-256 of every file listed below, in
 *   order, so a deploy that changes any of them changes this file: the browser then installs the new worker, which
 *   fetches the whole list afresh and removes the old cache. tests/test_shell.py fails when VERSION is out of date and
 *   prints the value to set.
 * - Only this site's own GET requests are answered, and only from the list: nothing from another origin is ever stored.
 * - The photo backbone and the runtime's WebAssembly stay in their own Cache API stores (js/photo-worker.js). The
 *   runtime's two scripts are kept here from the first time photos are scored, on a message from js/photo.js.
 * - Every address is relative to this file, so the site works under a path such as /fur-boost/ on GitHub Pages.
 */
const VERSION = '33ea12b66362';
const SHELL = ['./', 'favicon.ico', 'style.css', 'extra-sponsor.css', 'extra-doctor.css', 'extra-photo.css', 'extra-quest.css',
  ...['theme', 'main', 'dom', 'icons', 'portrait', 'tabs', 'reset', 'model', 'doctor', 'photo', 'photo-worker', 'shelter', 'sponsor', 'quest', 'second', 'home', 'impact', 'charts', 'about'].map(name => `js/${name}.js`),
  ...['model_meta', 'longstay_trees', 'text_model', 'home_week_trees', 'home_month_trees', 'botfilter', 'impact', 'funnel', 'cover_swap', 'headline', 'ladder', 'leakage', 'audit', 'twins', 'tried',
    'traffic', 'outside', 'within', 'cover_check', 'levers', 'cover_slot', 'timing', 'onetime', 'pilot', 'photo_head', 'photo_risk', 'species_head'].map(name => `model/${name}.json`)];
const PHOTO_RUNTIME = ['vendor/ort.min.js', 'vendor/ort-wasm-simd-threaded.mjs'];
const PREFIX = 'fb-shell-', CACHE = PREFIX + VERSION;

/** Fetches files past the browser's HTTP cache, which may still hold the previous deploy, and stores them. */
const keep = async files => (await caches.open(CACHE)).addAll(files.map(file => new Request(file, {cache: 'no-cache'})));

// A device that already scores photos offline keeps doing so after an update.
addEventListener('install', event => event.waitUntil((async () => {
  await keep(await caches.match(PHOTO_RUNTIME[0]) ? [...SHELL, ...PHOTO_RUNTIME] : SHELL);
  await skipWaiting();
})()));

addEventListener('activate', event => event.waitUntil((async () => {
  for (const name of await caches.keys()) if (name.startsWith(PREFIX) && name !== CACHE) await caches.delete(name);
})()));

addEventListener('fetch', event => {
  const {request} = event, url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== location.origin) return;
  // The page itself is stored under the folder's address, whatever the visitor typed after it.
  const address = (url.origin + url.pathname).replace(/\/index\.html$/, '/');
  event.respondWith((async () => await (await caches.open(CACHE)).match(address) ?? fetch(request))());
});

addEventListener('message', event => {
  if (event.data === 'keep-photo-runtime') event.waitUntil(keep(PHOTO_RUNTIME));
});
