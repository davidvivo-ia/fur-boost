/**
 * Fur Boost: start-up, in two steps.
 *
 * 1. The shell: the theme button, the tabs, the shortcuts and Reset demo. It needs five small modules, so the buttons
 *    answer as soon as the page is painted, while the models are still on their way. Each tab ends in a placeholder
 *    (extra-photo.css) until its screen has its data.
 * 2. The screens: every other module and the model files are loaded together, then each screen is handed its data.
 *
 * Nothing is imported statically. This file is then the only script that has to arrive for the failure of any other
 * one to be said on the page, with a Reload button, instead of leaving a page that looks ready and does nothing.
 * Everything runs in the browser; the only network requests are for this site's own static files.
 */
const SCREENS = ['model', 'doctor', 'photo', 'shelter', 'sponsor', 'quest', 'second', 'impact', 'about', 'home'];

const getJson = async name => {
  const response = await fetch(`model/${name}.json`);
  if (!response.ok) throw new Error(`model/${name}.json: HTTP ${response.status}`);
  return response.json();
};

// Files behind the evidence: "How it works" reads them, and Profile Doctor levers and cover_slot for the stamp on each edit.
// When one fails, its table or stamp says so and the rest of the app still starts.
const OPTIONAL = ['headline', 'ladder', 'leakage', 'audit', 'twins', 'tried', 'traffic', 'outside', 'within', 'cover_check', 'levers', 'cover_slot', 'timing', 'onetime', 'pilot'];
const getOptional = name => getJson(name).catch(error => {
  console.warn(error);
  return null;
});

const main = document.getElementById('main');

/**
 * A script of the app did not load or threw while starting: says so at the top of the page, with a Reload button.
 * Built with plain DOM calls, because the module that failed may be the one with the helpers.
 */
function showStartFailure(error) {
  console.error(error);
  const box = document.createElement('div'), text = document.createElement('p'), reload = document.createElement('button');
  box.id = 'start-error'; box.className = 'card'; box.setAttribute('role', 'alert');
  text.textContent = 'Fur Boost could not start: part of the app did not load. Check your connection, then reload the page.';
  reload.type = 'button'; reload.className = 'act'; reload.textContent = 'Reload';
  reload.addEventListener('click', () => location.reload());
  box.append(text, reload);
  main.prepend(box);
  main.classList.add('started');   // the placeholders go: nothing more is on its way
}

/** Light or dark: follows the device unless the visitor has chosen with the header button. */
function initTheme({$, icon, store}) {
  const button = $('#theme'), root = document.documentElement;
  const isDark = () => (root.dataset.theme || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light')) === 'dark';
  const paint = () => {
    button.innerHTML = icon(isDark() ? 'sun' : 'moon');
    button.setAttribute('aria-label', isDark() ? 'Switch to the light theme' : 'Switch to the dark theme');
  };
  button.addEventListener('click', () => {
    root.dataset.theme = isDark() ? 'light' : 'dark';
    store.set('fb_theme', root.dataset.theme);
    paint();
  });
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', paint);
  paint();
}

/**
 * The stacked tables (the shelter list and the ledger) hide their header row on a phone. Every cell gets the name of its
 * column in data-label, which style.css reads out before the value, each time one of the two is drawn again.
 */
function labelStackedTables({$, $$}) {
  const label = () => {
    for (const table of $$('table.stack')) {
      const columns = [...table.rows[0].cells].map(th => th.textContent.trim());
      for (const td of $$('td', table)) if (columns[td.cellIndex]) td.dataset.label ||= columns[td.cellIndex];
    }
  };
  const redrawn = new MutationObserver(label);
  for (const id of ['#sl-out', '#sp-ledger']) redrawn.observe($(id), {childList: true, subtree: true});
  label();
}

/**
 * The guided path: any element with data-guide opens Profile Doctor at once, "listing" with the made-up senior dog
 * scored and "cover" at the cover photo picker as soon as the screens have started. The third step is a plain shortcut
 * to the Sponsor tab (data-go).
 * @param {(id: string) => void} showTab  @param {Promise<object | undefined>} doctor the Profile Doctor module, once its screen runs
 */
function initGuide(showTab, doctor) {
  document.addEventListener('click', async e => {
    const step = e.target.closest('[data-guide]')?.dataset.guide;
    if (!step) return;
    showTab('doctor');
    const screen = await doctor;
    if (step === 'listing') screen?.showSample(); else screen?.showCoverPicker();
  });
}

/**
 * Step 1. Returns the shell's modules; the buttons of the header, the tabs and the shortcuts work from here on.
 * @param {Promise<object | undefined>} doctor see initGuide
 */
async function startShell(doctor) {
  const [dom, tabs, reset, judges, i18n] = await Promise.all(['dom', 'tabs', 'reset', 'judges', 'i18n'].map(name => import(`./${name}.js`)));
  dom.hydrateIcons();
  initTheme(dom);
  tabs.initTabs();
  reset.initReset();
  labelStackedTables(dom);
  initGuide(tabs.showTab, doctor);
  judges.initJudgesTour(tabs.showTab, doctor);
  i18n.initLangToggle();
  return {dom, tabs};
}

/**
 * Starts the downloads of step 2 at once, side by side with the shell: the screens' modules and the model files.
 * @returns {{modules: Promise<object[]>, files: Promise<object[]>}} in the order of SCREENS, and the model then the data files
 */
function loadScreens() {
  const modules = Promise.all(SCREENS.map(name => import(`./${name}.js`)));
  const files = Promise.all([import('./model.js').then(({loadModel}) => loadModel(getJson)), ...['botfilter', 'impact', 'funnel', 'cover_swap'].map(getJson), ...OPTIONAL.map(getOptional)]);
  for (const load of [modules, files]) load.catch(() => {});   // said where each is awaited, not as an unhandled rejection
  return {modules, files};
}

/**
 * Step 2. Starts every screen once its module and the model files are here. A missing model file is said at the top of
 * the page; a screen that fails says so in its own tab and the others still start.
 * @returns {Promise<object | undefined>} the Profile Doctor module once its screen runs, for the guided path
 */
async function startScreens({dom: {$}, tabs: {onTabShown}}, loads) {
  const [, doctor, photo, shelter, sponsor, quest, second, impactScreen, about, home] = await loads.modules;
  let model, bot, impact, funnel, coverSwap, optional;
  try { [model, bot, impact, funnel, coverSwap, ...optional] = await loads.files; }
  catch (error) {
    console.error(error);
    $('#load-error').hidden = false;
    $('#doc-out').textContent = 'The model did not load. Check your connection and reload.';
    return undefined;
  }
  const checks = Object.fromEntries(OPTIONAL.map((name, i) => [name, optional[i]]));
  const startScreen = (tab, init) => {
    try { init(); }
    catch (error) {
      console.error(error);
      $(`#${tab}`).insertAdjacentHTML('afterbegin', '<p class="card screen-error" role="alert">This section could not start. Reload the page; if it stays, use "Reset demo" at the bottom of the page.</p>');
    }
  };

  onTabShown(quest.hideToast);
  sponsor.onShelterChange(waiting => home.renderHomePreview(waiting, sponsor.goalOf));
  sponsor.onShelterChange(second.setSecondLookPets);
  startScreen('doctor', () => doctor.initDoctor(model, Math.round(impact.base_rate * 100), {levers: checks.levers, coverSlot: checks.cover_slot}));
  startScreen('doctor', () => photo.initPhotoPicker(doctor.setCover, coverSwap));
  startScreen('doctor', () => shelter.initShelterList(model));
  startScreen('quest', () => second.initSecondLook(coverSwap));
  startScreen('quest', () => quest.initQuest(bot));
  startScreen('sponsor', () => sponsor.initSponsor(model));
  // The Sponsor tab's rules paragraph joins the rest of the detail under "Read more", so the first animal is in view on a phone.
  const rules = $('#sp-rules'), more = $('#sponsor .lede details');
  if (rules && more) more.append(rules);
  startScreen('impact', () => impactScreen.initImpact(impact, funnel));
  startScreen('about', () => about.initAbout(model, checks, coverSwap, impact.base_rate));
  startScreen('home', () => home.renderHomeNumbers(model, impact, funnel));

  // A handle for the tests (tests/smoke.py) and for curious visitors in the console.
  window.furBoost = {model, readForm: doctor.readForm, getCover: doctor.getCover, loadPhotoModel: photo.loadPhotoModel};
  // Overview and Impact draw their figures when the stricter evaluation arrives: the placeholders stay until then,
  // so the page is shown once, complete, and nothing on it moves afterwards.
  await home.loadHeadline();
  return doctor;
}

/**
 * Offline and repeat visits: the service worker (sw.js) keeps the app's own files after the first visit, so a reload
 * with no connection works and a later visit downloads nothing. Registered once the screens run, so that its copy of
 * the files does not slow the first start. The address is relative: the site lives under a path on GitHub Pages.
 */
function keepForOffline() {
  navigator.serviceWorker?.register('sw.js').catch(error => console.warn(error));
}

let screens;
const guided = new Promise(resolve => { screens = resolve; }), loads = loadScreens();
try {
  const doctor = await startScreens(await startShell(guided), loads);
  screens(doctor);
  main.classList.add('started');
  if (doctor) keepForOffline();
} catch (error) {
  screens();
  showStartFailure(error);
}
