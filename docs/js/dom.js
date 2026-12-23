/** Small helpers shared by every screen: element lookup, formatting, storage and the repeated bits of markup. */
import {ICONS} from './icons.js';
import {portrait} from './portrait.js';

export const $ = (selector, root = document) => root.querySelector(selector);
export const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

/** 1234.5 -> "1,235" */
export const fmt = n => Math.round(n).toLocaleString('en-US');

/** Escapes text before it goes into innerHTML. */
export const esc = text => String(text).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'})[c]);

/** JSON in localStorage. Reads return the fallback when storage is empty, blocked (private mode) or corrupt. */
export const store = {
  get(key, fallback = null) {
    try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
  },
  set(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* the demo still works for this visit */ }
  },
};

/** An inline SVG icon by name (see icons.js). Decorative: the text beside it carries the meaning. */
export const icon = (name, cls = '') => `<svg class="ic ${cls}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name]}</svg>`;

/** Risk bands used across the app. Colour is always paired with the word. */
export const riskClass = r => (r < 0.2 ? 'lo' : r < 0.4 ? 'mid' : 'hi');
export const riskLevel = r => ({lo: 'Low', mid: 'Medium', hi: 'High'})[riskClass(r)];
export const chip = (r, text) => `<span class="chip ${riskClass(r)}">${text ?? `${riskLevel(r)} risk`}</span>`;

/** A stat tile: big value, label and an optional small line. */
export const stat = (value, label, sub = '') =>
  `<div class="stat"><b>${value}</b><span>${label}</span>${sub ? `<small>${sub}</small>` : ''}</div>`;

/** Round pet avatar: a drawn portrait built from the pet's species, coat colour and name. */
export const avatar = pet => `<span class="avatar" aria-hidden="true">${portrait(pet)}</span>`;

/** "8 months", "1 year", "2.5 years" */
export const ageText = months => (months < 12 ? `${months} months` : `${months / 12} ${months === 12 ? 'year' : 'years'}`);

/** Fills every static <span data-icon="name"> placeholder in the page. */
export function hydrateIcons(root = document) {
  for (const el of $$('[data-icon]', root)) el.innerHTML = icon(el.dataset.icon);
}
