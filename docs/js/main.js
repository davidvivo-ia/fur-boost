/**
 * Fur Boost: start-up. Loads the model files, then hands each screen its data.
 * Everything runs in the browser; the only network requests are for this site's own static files.
 */
import {$, $$, hydrateIcons, icon, store} from './dom.js';
import {loadModel} from './model.js';
import {initTabs, onTabShown, showTab} from './tabs.js';
import {getCover, initDoctor, readForm, setCover, showCoverPicker, showSample} from './doctor.js';
import {initPhotoPicker, loadPhotoModel} from './photo.js';
import {initShelterList} from './shelter.js';
import {goalOf, initSponsor, onShelterChange} from './sponsor.js';
import {hideToast, initQuest} from './quest.js';
import {initSecondLook, setSecondLookPets} from './second.js';
import {initImpact} from './impact.js';
import {initAbout} from './about.js';
import {renderHomeNumbers, renderHomePreview} from './home.js';
import {initReset} from './reset.js';

const getJson = async name => {
  const response = await fetch(`model/${name}.json`);
  if (!response.ok) throw new Error(`model/${name}.json: HTTP ${response.status}`);
  return response.json();
};

// Files behind the evidence: "How it works" reads them, and Profile Doctor the last two for the stamp on each edit.
// When one fails, its table or stamp says so and the rest of the app still starts.
const OPTIONAL = ['headline', 'ladder', 'leakage', 'audit', 'twins', 'tried', 'traffic', 'outside', 'within', 'cover_check', 'levers', 'cover_slot'];
const getOptional = name => getJson(name).catch(error => {
  console.warn(error);
  return null;
});

/** Light or dark: follows the device unless the visitor has chosen with the header button. */
function initTheme() {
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
function labelStackedTables() {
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
 * Starts one screen. A screen that fails says so in its own tab and the others still start.
 * @param {string} tab id of the tab the screen lives in  @param {() => void} init
 */
function startScreen(tab, init) {
  try { init(); }
  catch (error) {
    console.error(error);
    $(`#${tab}`).insertAdjacentHTML('afterbegin', '<p class="card screen-error" role="alert">This section could not start. Reload the page; if it stays, use "Reset demo" at the bottom of the page.</p>');
  }
}

/** The Sponsor tab's rules paragraph joins the rest of the detail under "Read more", so the first animal is in view on a phone. */
function foldSponsorRules() {
  const rules = $('#sp-rules'), more = $('#sponsor .lede details');
  if (rules && more) more.append(rules);
}

/**
 * The guided path: any element with data-guide opens Profile Doctor, "listing" with the made-up senior dog scored
 * and "cover" at the cover photo picker. The third step is a plain shortcut to the Sponsor tab (data-go).
 */
function initGuide() {
  document.addEventListener('click', e => {
    const step = e.target.closest('[data-guide]')?.dataset.guide;
    if (!step) return;
    showTab('doctor');
    if (step === 'listing') showSample();
    else showCoverPicker();
  });
}

async function start() {
  hydrateIcons();
  initTheme();
  initTabs();
  initReset();
  labelStackedTables();
  onTabShown(hideToast);

  const [model, bot, impact, funnel, coverSwap, ...optional] = await Promise.all([loadModel(getJson),
    ...['botfilter', 'impact', 'funnel', 'cover_swap'].map(getJson), ...OPTIONAL.map(getOptional)]);
  const checks = Object.fromEntries(OPTIONAL.map((name, i) => [name, optional[i]]));

  onShelterChange(waiting => renderHomePreview(waiting, goalOf));
  onShelterChange(setSecondLookPets);
  startScreen('doctor', () => initDoctor(model, Math.round(impact.base_rate * 100), {levers: checks.levers, coverSlot: checks.cover_slot}));
  initGuide();
  startScreen('doctor', () => initPhotoPicker(setCover, coverSwap));
  startScreen('doctor', () => initShelterList(model));
  startScreen('quest', () => initSecondLook(coverSwap));
  startScreen('quest', () => initQuest(bot));
  startScreen('sponsor', () => initSponsor(model));
  foldSponsorRules();
  startScreen('impact', () => initImpact(impact, funnel));
  startScreen('about', () => initAbout(model, checks, coverSwap, impact.base_rate));
  startScreen('home', () => renderHomeNumbers(model, impact, funnel));

  // A handle for the tests (tests/smoke.py) and for curious visitors in the console.
  window.furBoost = {model, readForm, getCover, loadPhotoModel};
}

start().catch(error => {
  console.error(error);
  $('#load-error').hidden = false;
  $('#doc-out').textContent = 'The model did not load. Check your connection and reload.';
});
