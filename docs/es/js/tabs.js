/** Tab navigation: one panel visible at a time, the address bar follows; arrow keys, Home and End move between tabs. */
import {$, $$} from './dom.js';

const tabs = $$('nav [role=tab]');
const listeners = [];

/** Calls `fn(id)` every time a tab is shown. */
export const onTabShown = fn => listeners.push(fn);

export const currentTab = () => tabs.find(t => t.classList.contains('on')).dataset.tab;

const isTab = id => tabs.some(t => t.dataset.tab === id);

/**
 * Shows a tab by id; an unknown id shows the first tab.
 * @param {object} [options]
 * @param {boolean} [options.focus] move keyboard focus to the tab button (used by the keyboard)
 * @param {boolean} [options.record] add the tab to the browser history, so Back returns to the previous tab
 */
export function showTab(id, {focus = false, record = true} = {}) {
  const active = tabs.find(t => t.dataset.tab === id) || tabs[0];
  for (const tab of tabs) {
    const on = tab === active;
    tab.classList.toggle('on', on);
    tab.setAttribute('aria-selected', on);
    tab.tabIndex = on ? 0 : -1;
    $(`#${tab.dataset.tab}`).classList.toggle('on', on);
  }
  if (record && location.hash.slice(1) !== active.dataset.tab) history.pushState(null, '', `#${active.dataset.tab}`);
  active.scrollIntoView({block: 'nearest', inline: 'center'});
  if (focus) active.focus();
  window.scrollTo(0, 0);
  listeners.forEach(fn => fn(active.dataset.tab));
}

/** The address changed (Back, Forward or a typed link): follow it when it names a tab, and ignore any other anchor. */
function followAddress() {
  const id = location.hash.slice(1);
  if (!id || isTab(id)) showTab(id, {record: false});
}

/** On a narrow screen the tab strip scrolls sideways: its edges fade on the side where more tabs are waiting. */
function initStripFade() {
  const strip = $('nav');
  const mark = () => {
    strip.classList.toggle('more-left', strip.scrollLeft > 4);
    strip.classList.toggle('more-right', strip.scrollWidth - strip.clientWidth - strip.scrollLeft > 4);
  };
  strip.addEventListener('scroll', mark, {passive: true});
  window.addEventListener('resize', mark);
  mark();
}

/** "Skip to content" moves keyboard focus into the open tab without touching the address. */
function initSkipLink() {
  const main = $('main');
  main.tabIndex = -1;
  $('.skip').addEventListener('click', e => {
    e.preventDefault();
    main.focus();
    main.scrollIntoView();
  });
}

export function initTabs() {
  tabs.forEach((tab, i) => {
    const panel = $(`#${tab.dataset.tab}`);
    tab.id = `tab-${tab.dataset.tab}`;
    tab.setAttribute('aria-controls', panel.id);
    panel.setAttribute('aria-labelledby', tab.id);
    tab.addEventListener('click', () => showTab(tab.dataset.tab));
    tab.addEventListener('keydown', e => {
      const last = tabs.length - 1, to = {ArrowRight: i === last ? 0 : i + 1, ArrowLeft: i ? i - 1 : last, Home: 0, End: last}[e.key];
      if (to === undefined) return;
      e.preventDefault();
      showTab(tabs[to].dataset.tab, {focus: true});
    });
  });
  // Any element with data-go="tab" is a shortcut to that tab.
  document.addEventListener('click', e => {
    const shortcut = e.target.closest('[data-go]');
    if (shortcut) { e.preventDefault(); showTab(shortcut.dataset.go); }
  });
  window.addEventListener('hashchange', followAddress);
  initSkipLink();
  initStripFade();
  if (isTab(location.hash.slice(1))) showTab(location.hash.slice(1), {record: false});
}
