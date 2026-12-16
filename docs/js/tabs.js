/** Tab navigation: one panel visible at a time, the address bar follows, arrow keys move between tabs. */
import {$, $$} from './dom.js';

const tabs = $$('nav [role=tab]');
const listeners = [];

/** Calls `fn(id)` every time a tab is shown. */
export const onTabShown = fn => listeners.push(fn);

export const currentTab = () => tabs.find(t => t.classList.contains('on')).dataset.tab;

/**
 * Shows a tab by id; an unknown id shows the first tab.
 * @param {boolean} [focus] move keyboard focus to the tab button (used by the arrow keys)
 */
export function showTab(id, focus = false) {
  const active = tabs.find(t => t.dataset.tab === id) || tabs[0];
  for (const tab of tabs) {
    const on = tab === active;
    tab.classList.toggle('on', on);
    tab.setAttribute('aria-selected', on);
    tab.tabIndex = on ? 0 : -1;
    $(`#${tab.dataset.tab}`).classList.toggle('on', on);
  }
  history.replaceState(null, '', `#${active.dataset.tab}`);
  active.scrollIntoView({block: 'nearest', inline: 'center'});
  if (focus) active.focus();
  window.scrollTo(0, 0);
  listeners.forEach(fn => fn(active.dataset.tab));
}

export function initTabs() {
  tabs.forEach((tab, i) => {
    const panel = $(`#${tab.dataset.tab}`);
    tab.id = `tab-${tab.dataset.tab}`;
    tab.setAttribute('aria-controls', panel.id);
    panel.setAttribute('aria-labelledby', tab.id);
    tab.addEventListener('click', () => showTab(tab.dataset.tab));
    tab.addEventListener('keydown', e => {
      const step = {ArrowRight: 1, ArrowLeft: -1}[e.key];
      if (step) showTab(tabs[(i + step + tabs.length) % tabs.length].dataset.tab, true);
    });
  });
  // Any element with data-go="tab" is a shortcut to that tab.
  document.addEventListener('click', e => {
    const shortcut = e.target.closest('[data-go]');
    if (shortcut) { e.preventDefault(); showTab(shortcut.dataset.go); }
  });
  window.addEventListener('hashchange', () => showTab(location.hash.slice(1)));
  const fromLink = location.hash.slice(1);
  if (tabs.some(t => t.dataset.tab === fromLink)) showTab(fromLink);
}
