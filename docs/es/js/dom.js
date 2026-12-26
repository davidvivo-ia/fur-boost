/** Small helpers shared by every screen: element lookup, formatting, storage and the repeated bits of markup. */
import {ICONS} from './icons.js';
import {portrait} from './portrait.js';

export const $ = (selector, root = document) => root.querySelector(selector);
export const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];

/** 1234.5 -> "1,235" */
export const fmt = n => Math.round(n).toLocaleString('en-US');

/** Escapes text before it goes into innerHTML. */
export const esc = text => String(text).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'})[c]);

/**
 * JSON in localStorage. Reads return the fallback when storage is empty, blocked (private mode), corrupt, or holds
 * a value of the wrong shape (an older version of the app, or another page on the same address).
 */
export const store = {
  /** @param {(value: any) => boolean} [valid] shape check for the stored value */
  get(key, fallback = null, valid = () => true) {
    try {
      const value = JSON.parse(localStorage.getItem(key));
      return value !== null && valid(value) ? value : fallback;
    } catch { return fallback; }
  },
  /** A stored list without the items that fail `validItem`; an empty list when the stored value is not a list. */
  list(key, validItem) {
    return store.get(key, [], Array.isArray).filter(validItem);
  },
  /** A stored name -> amount record; empty when the stored value is anything else. */
  amounts(key) {
    return store.get(key, {}, value => isRecord(value) && Object.values(value).every(isAmount));
  },
  /** @returns {boolean} false when the browser refused to store the value (storage full, or blocked in private mode) */
  set(key, value) {
    try {
      localStorage.setItem(key, JSON.stringify(value));
      return true;
    } catch { return false; }
  },
  /** Removes every key that starts with `prefix`, except those listed in `keep`. */
  clear(prefix, keep = []) {
    try {
      for (const key of Object.keys(localStorage)) {
        if (key.startsWith(prefix) && !keep.includes(key)) localStorage.removeItem(key);
      }
    } catch { /* nothing was stored */ }
  },
};

/** Shape checks for stored values. */
export const isRecord = value => typeof value === 'object' && value !== null && !Array.isArray(value);
export const MAX_AMOUNT = 1_000_000;   // no amount of this demo comes near it: a larger stored figure is damage, not money
export const isAmount = value => typeof value === 'number' && Number.isFinite(value) && value >= 0 && value <= MAX_AMOUNT;
export const isText = value => typeof value === 'string';

/**
 * The value of a number field, kept inside the field's min and max. While the field is empty or holds something
 * that is not a number, the last valid value is returned, so a result never shows NaN.
 */
export function fieldNumber(input) {
  const bound = (attr, fallback) => (attr === '' ? fallback : +attr);
  const typed = input.value.trim() === '' ? NaN : +input.value;
  if (Number.isFinite(typed)) input.dataset.last = Math.min(bound(input.max, Infinity), Math.max(bound(input.min, -Infinity), typed));
  return +(input.dataset.last ?? input.defaultValue);
}

/** Writes the value a number field is read as back into it once the visitor leaves it, so screen and result agree. */
export function settleNumberFields(form) {
  form.addEventListener('change', e => {
    if (e.target.type === 'number') e.target.value = fieldNumber(e.target);
  });
}

/**
 * Spanish copy. 1 -> "1 impulso", 3 -> "3 impulsos"; "mes" -> "meses", "animal" -> "animales", "acción" -> "acciones",
 * "vez" -> "veces". Pass the SINGULAR Spanish noun. For a noun with an adjective pass the plural as the third argument:
 * plural(n, 'animal guardado', 'animales guardados'). The English words the original calls used still work.
 */
const SINGULAR = {boost: 'impulso', second: 'segundo', month: 'mes', year: 'año', animal: 'animal', photo: 'foto', day: 'día'};
const pluralOf = word => (/ión$/.test(word) ? `${word.slice(0, -3)}iones` : /z$/.test(word) ? `${word.slice(0, -1)}ces`
  : /[aeiouáéíóú]$/i.test(word) ? `${word}s` : /s$/.test(word) && !/[áéíóú]s$/.test(word) && word.length > 3 ? word : `${word}es`);
export const plural = (n, word, many) => {
  const one = SINGULAR[word] ?? word;
  return `${n} ${n === 1 ? one : many ?? pluralOf(one)}`;
};

/** An inline SVG icon by name (see icons.js). Decorative: the text beside it carries the meaning. */
export const icon = (name, cls = '') => `<svg class="ic ${cls}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name]}</svg>`;

/** Risk bands used across the app. Colour is always paired with the word. */
export const riskClass = r => (r < 0.2 ? 'lo' : r < 0.4 ? 'mid' : 'hi');
/** Spanish copy: the level as a masculine adjective ("Riesgo alto"). */
export const riskLevel = r => ({lo: 'Bajo', mid: 'Medio', hi: 'Alto'})[riskClass(r)];
export const chip = (r, text) => `<span class="chip ${riskClass(r)}">${text ?? `Riesgo ${riskLevel(r).toLowerCase()}`}</span>`;

/** A stat tile: big value, label and an optional small line. */
export const stat = (value, label, sub = '') =>
  `<div class="stat"><b>${value}</b><span>${label}</span>${sub ? `<small>${sub}</small>` : ''}</div>`;

/** Round pet avatar: a drawn portrait built from the pet's species, coat colour and name. */
export const avatar = pet => `<span class="avatar" aria-hidden="true">${portrait(pet)}</span>`;

/** "8 meses", "1 año", "2.1 años": whole months below a year, then years with at most one decimal. */
export function ageText(months) {
  if (months < 12) return plural(months, 'mes');
  return plural(+(months / 12).toFixed(1), 'año');
}

/**
 * Spanish copy: the age as a phrase that goes AFTER the noun, with no article: "de 8 meses", "de 2 años", "de 1 año".
 * Write "Un perro ${agedPhrase(age)}" -> "Un perro de 2 años" (the English put it before the noun: "a 2-year-old dog").
 */
export function agedPhrase(months) {
  return `de ${ageText(months)}`;
}

/** Fills every static <span data-icon="name"> placeholder in the page. */
export function hydrateIcons(root = document) {
  for (const el of $$('[data-icon]', root)) el.innerHTML = icon(el.dataset.icon);
}
