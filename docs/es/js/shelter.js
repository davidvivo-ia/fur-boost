/**
 * My shelter list: listings saved from Profile Doctor, ranked by risk so a shelter knows who to boost first when
 * the budget covers only a few animals. A saved animal can be reopened in the form, and the rescuer can record
 * what became of it. The list lives in this browser's storage and is never sent anywhere.
 */
import {$, MAX_AMOUNT, ageText, chip, esc, icon, isRecord, isText, plural, riskLevel, store} from './dom.js';
import {BREEDS, NUMERIC_FIELDS, RETIRED_FIELD, fillForm, onListingChange, readForm} from './doctor.js';
import {NO_PHOTO} from './model.js';

const KEY = 'fbes_shelter';
const BUDGET = 0.2;        // share of the list flagged "boost first", the default budget of the Impact tab
const MIN_TO_RANK = 5;     // below this a 20% budget is less than one animal, so nobody is flagged
const MAX_ANIMALS = 200;
const DAY_MS = 86400000;
const RECORD_FIELDS = ['id', 'savedAt', 'adopted', 'outcome'];   // kept beside what the form says: not part of the listing itself
const STORAGE_FAILED = 'No se ha guardado: el almacenamiento de este navegador está lleno o bloqueado (navegación privada). Tu lista sigue igual.';
const FORM_NAME = 'Anuncio que revisar';

/**
 * What became of a saved animal, as [stored key, words on screen and in the CSV]. The four ends are the ones staff
 * record in the Sponsor tab; an animal with nothing recorded is still waiting.
 */
const OUTCOMES = [['waiting', 'Sigue esperando'], ['adopted', 'Adoptado'], ['returned', 'Devuelto tras la adopción'], ['transferred', 'Trasladado'], ['died', 'Fallecido']];
const FOCUS_KEYS = ['data-edit', 'data-outcome', 'data-remove', 'id'];   // what names a control of the list across a redraw

let model, sayTimer, editingId = null;   // editingId: the saved animal now open in the form, or null for a new listing

/** "3 animals in your list." */
const inList = total => `${total ? plural(total, 'animal') : 'Ningún animal'} en tu lista.`;

/**
 * Says one line through #sl-status, the only live region of the list: what just happened and how long the list is now.
 * The list itself is not a live region, so the line is heard once. The same words as last time are written afresh.
 */
function announce(text) {
  const status = $('#sl-status');
  if (!status) return;
  clearTimeout(sayTimer);
  if (status.textContent !== text) { status.textContent = text; return; }
  status.textContent = '';
  sayTimer = setTimeout(() => { status.textContent = text; }, 150);
}

const MAX_NAME = 60;       // a longer stored name (an older version, or an edited store) is cut on screen and in the file
const cut = name => (name.length > MAX_NAME ? `${name.slice(0, MAX_NAME).trimEnd()}…` : name);
const label = listing => cut(listing.name.trim()) || `${listing.Type === 1 ? 'Perro' : 'Gato'} sin nombre`;

/** True for a number the form's own field could hold: inside its min and max where it has them, never negative or beyond any amount of this demo. */
const inRange = (field, value) => (({min, max}) => Number.isFinite(value) && value >= +(min || 0) && value <= +(max || MAX_AMOUNT))($('#pf').elements[field]);
/** A moment a listing can have been saved at: not before 1970 and not after tomorrow. */
const isTime = value => Number.isFinite(value) && value >= 0 && value <= Date.now() + DAY_MS;

/** A stored listing the model can score and the form can show: text is text, numbers are numbers, the species is one the form has. */
const isListing = value => isRecord(value) && [value.id, value.name, value.desc].every(isText) && NUMERIC_FIELDS.every(field => inRange(field, value[field]))
  && Object.hasOwn(BREEDS, value.Type);

const savedListings = () => store.list(KEY, isListing);

/**
 * What a listing says, without its record fields and whatever the order of its keys. A listing saved while the form still
 * asked how many pets the rescuer had listed carries that count; the model no longer reads it, so it is not part of what
 * the listing says, and the same animal saved before and after compares as equal.
 */
const content = listing => JSON.stringify(Object.keys(listing).filter(key => !RECORD_FIELDS.includes(key) && key !== RETIRED_FIELD).sort().map(key => [key, listing[key]]));

/** Saved listings with their current risk, riskiest first. Risk is recomputed, so a retrained model applies at once. */
function ranked() {
  return savedListings().map(listing => ({listing, risk: model.risk(listing)})).sort((a, b) => b.risk - a.risk);
}

/** How many animals a 20% budget covers; none while the list is too short for the share to mean anything. */
const boostCount = total => (total < MIN_TO_RANK ? 0 : Math.max(1, Math.round(total * BUDGET)));

/** The day a listing was saved, "23 Dec 2026" on screen and "2026-12-23" in the file; empty for lists saved before dates were kept. */
const savedDate = ({savedAt}, iso = false) => {
  if (!isTime(savedAt)) return '';
  const date = new Date(savedAt);
  return iso ? [date.getFullYear(), date.getMonth() + 1, date.getDate()].map(n => String(n).padStart(2, '0')).join('-')
    : date.toLocaleDateString('es-ES', {day: 'numeric', month: 'short', year: 'numeric'});
};

/** The recorded outcome as its key. Lists saved before the five states only said adopted or not, as true or false. */
const outcomeOf = ({outcome, adopted}) => (OUTCOMES.some(([key]) => key === outcome) ? outcome : adopted === true ? 'adopted' : 'waiting');

/**
 * The ranking as a CSV file a shelter can open in a spreadsheet. A cell that starts with = + - @, a tab or a
 * carriage return would be run as a formula there, so it gets an apostrophe in front and is read as text. The file
 * starts with a byte-order mark, which tells a spreadsheet that names such as 小白 or Ñandú are UTF-8.
 */
function csv(rows, boosts) {
  const cell = value => `"${String(value).replace(/^[=+\-@\t\r]/, "'$&").replace(/"/g, '""')}"`;
  const words = Object.fromEntries(OUTCOMES.map(([key, text]) => [key, text.toLowerCase()]));
  const lines = rows.map(({listing, risk}, i) => [i + 1, label(listing), listing.Type === 1 ? 'perro' : 'gato', listing.Age, Math.round(risk * 100),
    boosts ? (i < boosts ? 'sí' : 'no') : '', savedDate(listing, true), words[outcomeOf(listing)]].map(cell).join(','));
  return ['\uFEFFpuesto,nombre,especie,edad_meses,riesgo_larga_espera_porcentaje,impulsar_primero,fecha_guardado,resultado', ...lines].join('\n');
}

/** The rescuer's own follow-up on one saved animal: one of the five outcomes. */
function outcomeControl(listing) {
  const chosen = outcomeOf(listing);
  return `<select data-outcome="${esc(listing.id)}" aria-label="Resultado de ${esc(label(listing))}">
    ${OUTCOMES.map(([key, text]) => `<option value="${key}"${key === chosen ? ' selected' : ''}>${text}</option>`).join('')}</select>`;
}

/** A selector for the control of the list that has the keyboard focus, or null when the focus is elsewhere. */
function focusedControl(out) {
  const active = document.activeElement;
  const key = out.contains(active) && FOCUS_KEYS.find(name => active.hasAttribute(name));
  return key ? `[${key}="${CSS.escape(active.getAttribute(key))}"]` : null;
}

const row = ({listing, risk}, i, boosts) => {
  const open = listing.id === editingId, name = esc(label(listing));
  return `<tr${open ? ' class="here" aria-current="true"' : ''}><td data-label="Puesto">${i + 1}</td>
    <td data-label="Animal"><span><button type="button" class="link open" data-edit="${esc(listing.id)}" aria-label="Abrir ${name} en el formulario para editarlo">${name}</button> · ${listing.Type === 1 ? 'Perro' : 'Gato'}, ${ageText(listing.Age)}
      ${open ? '<span class="tag m">Abierto en el formulario</span>' : ''}${savedDate(listing) ? `<small class="saved-on">Guardado el ${savedDate(listing)}</small>` : ''}</span></td>
    <td data-label="Riesgo de larga espera">${chip(risk, `${Math.round(risk * 100)}% · riesgo ${riskLevel(risk).toLowerCase()} de larga espera`)}</td>${boosts ? `<td data-label="Con un presupuesto del 20%">${i < boosts ? '<span class="tag m">Impulsar primero</span>' : ''}</td>` : ''}
    <td data-label="Resultado">${outcomeControl(listing)}</td>
    <td class="num"><button type="button" class="link danger" data-remove="${esc(listing.id)}" aria-label="Quitar a ${name} de la lista">Quitar</button></td></tr>`;
};

/** "Clear the list", or the question it asks first, inside the page. */
const clearControl = (total, asking) => (asking
  ? `<span class="confirm" role="group" aria-label="Vaciar la lista">¿Quitar de este navegador ${total === 1 ? 'el único animal y su resultado' : `los ${plural(total, 'animal')} y sus resultados`}?
      <button type="button" class="ghost small danger" id="sl-clear-yes">Sí, vaciar la lista</button> <button type="button" class="ghost small" id="sl-clear-no">Conservar la lista</button></span>`
  : '<button type="button" class="ghost small danger" id="sl-clear">Vaciar la lista</button>');

/**
 * Draws the list. The keyboard focus stays on the control it was on (the same control of the same animal); when
 * that control is gone it moves to the heading of the list instead of falling to the page, and the caller then
 * moves it to the control that comes next (see initShelterList).
 * @param {string} [message] what just happened, when it needs saying (a change that could not be stored)
 * @param {boolean} [askClear] true to ask whether the whole list should go; the focus moves to the safe answer
 */
function render(message = '', askClear = false) {
  const rows = ranked(), out = $('#sl-out'), held = focusedControl(out);
  const failure = message ? `<p class="note failed">${message}</p>` : '';
  if (rows.length) {
    const boosts = boostCount(rows.length), adopted = rows.filter(({listing}) => outcomeOf(listing) === 'adopted').length;
    out.innerHTML = `<table class="stack"><tr><th scope="col">Puesto</th><th scope="col">Animal</th><th scope="col">Riesgo de larga espera</th>${boosts ? '<th scope="col">Con un presupuesto del 20%</th>' : ''}<th scope="col">Resultado</th><th scope="col">Quitar</th></tr>
      ${rows.map((entry, i) => row(entry, i, boosts)).join('')}</table>
      <p class="note" id="sl-tally">${adopted} de ${plural(rows.length, 'animal guardado', 'animales guardados')} adoptados hasta ahora. Es tu propio registro, no una prueba del modelo.</p>
      ${failure}
      <div class="actions"><a class="ghost small" id="sl-csv" download="fur-boost-lista-protectora.csv" href="data:text/csv;charset=utf-8,${encodeURIComponent(csv(rows, boosts))}">Descargar en CSV</a>
        ${clearControl(rows.length, askClear)}
        <span class="note">${plural(rows.length, 'animal')}${boosts ? `, ${boosts} que impulsar primero` : `. Guarda ${MIN_TO_RANK} o más para ver a quién impulsar primero`}. Toca un nombre para editarlo.</span></div>`;
  } else {
    out.innerHTML = `<p class="empty">Aún no hay animales. Rellena un anuncio arriba y pulsa «Guardar en la lista de mi protectora».</p>${failure}`;
  }
  if (askClear) $('#sl-clear-no').focus();
  else if (held) ($(held, out) ?? $('#shelter-list h3')).focus();
}

/**
 * The save button and the line under it say what saving will do now: add a new animal, or update the one being
 * edited. The line is a status region and this runs on every key, so nothing is written unless the words change.
 */
function showSaveState() {
  const editing = editingId && savedListings().find(listing => listing.id === editingId);
  if (!editing) editingId = null;
  const button = $('#save-listing'), status = $('#save-msg');
  const action = editing ? `Actualizar a ${label(editing)} en mi lista` : 'Guardar en la lista de mi protectora';
  const line = editing ? `Editando a ${esc(label(editing))}: al guardar se actualiza este animal. <button type="button" class="link" id="save-as-new">Guardar como animal nuevo</button>` : '';
  if (button.textContent !== action) button.textContent = action;
  if (status.dataset.line !== line) {
    status.dataset.line = line;
    status.innerHTML = line;
  }
  $('#pf').setAttribute('aria-label', editing ? `${FORM_NAME}: editando a ${label(editing)}` : FORM_NAME);
}

function failed(button) {
  button.textContent = 'No se ha guardado';
  $('#save-msg').textContent = STORAGE_FAILED;
  $('#save-msg').dataset.line = STORAGE_FAILED;
}

function save(button) {
  const list = savedListings(), form = readForm(), at = list.findIndex(kept => kept.id === editingId);
  if (at >= 0) {
    const record = Object.fromEntries(RECORD_FIELDS.filter(field => field in list[at]).map(field => [field, list[at][field]]));
    list[at] = {...form, ...record};
    if (!store.set(KEY, list)) { failed(button); return; }
    button.innerHTML = `${icon('check')} Actualizado: ${esc(label(list[at]))}`;
    announce(`${label(list[at])}: actualizado. ${inList(list.length)}`);
  } else {
    const listing = {...form, id: `${Date.now().toString(36)}-${list.length}`, savedAt: Date.now()};
    if (list.some(kept => content(kept) === content(listing))) {
      button.innerHTML = `${icon('check')} Ya está en tu lista`;
      announce(`${label(listing)} ya está en tu lista, así que no se ha añadido nada. ${inList(list.length)}`);
      return;
    }
    if (list.length >= MAX_ANIMALS) {
      button.textContent = `La lista está llena (${MAX_ANIMALS} animales)`;
      announce(`La lista está llena, así que ${label(listing)} no se ha guardado. ${inList(list.length)}`);
      return;
    }
    list.push(listing);
    if (!store.set(KEY, list)) { failed(button); return; }
    button.innerHTML = `${icon('check')} Guardado (${list.length} en tu lista)`;
    announce(`${label(listing)}: guardado. ${inList(list.length)}`);
  }
  render();
}

/** Puts a saved animal back into the form; the next save updates it instead of adding a copy. */
function reopen(id) {
  const listing = savedListings().find(kept => kept.id === id);
  if (!listing) return;
  editingId = id;
  fillForm(listing, listing.photo_score === NO_PHOTO ? null : {risk: listing.photo_score, name: 'foto de portada guardada'});
  showSaveState();
  render();
  // The first field takes the focus; #save-msg, a status line, has just said which animal is open and what saving does.
  const form = $('#pf');
  form.elements.Type.focus({preventScroll: true});
  form.scrollIntoView({block: 'start'});
}

/**
 * Stores a changed list, redraws and announces `said`; when the browser refuses, the list on screen stays as stored
 * and says so, on screen and through the status line.
 * @param {(total: number) => string} said what happened, given the new length of the list
 */
function update(list, said) {
  const stored = store.set(KEY, list);
  render(stored ? '' : STORAGE_FAILED);
  showSaveState();
  announce(stored ? said(list.length) : STORAGE_FAILED);
}

/** Moves the keyboard focus to the first of these controls that is on the page; the heading of the list is the last resort. */
const focusFirst = (...controls) => (controls.find(Boolean) ?? $('#shelter-list h3')).focus();

/**
 * Where a new list starts, for the focus once the list is empty and has no control left: the save button, or the
 * first field of the form while the button is still hidden because nothing was typed yet.
 */
const startControl = () => ($('#save-listing').checkVisibility() ? $('#save-listing') : $('#pf').elements.Type);

export function initShelterList(riskModel) {
  model = riskModel;
  const out = $('#sl-out');
  $('#shelter-list h3').tabIndex = -1;   // takes the focus for a moment when the control that had it is removed
  $('#doc-out').addEventListener('click', e => {
    const button = e.target.closest('#save-listing');
    if (button) save(button);
    else if (e.target.closest('#save-as-new')) {
      editingId = null;
      showSaveState();
      render();
      $('#save-listing').focus();   // the link is gone: the button it changed is the next thing to press
      announce('Ahora, al guardar se añade un animal nuevo a tu lista.');
    }
  });
  onListingChange(({fresh}) => {
    if (fresh && editingId) { editingId = null; render(); }   // an example is a new animal, not an edit of the open one
    showSaveState();
  });
  out.addEventListener('click', e => {
    const remove = e.target.closest('[data-remove]'), open = e.target.closest('[data-edit]');
    if (open) reopen(open.dataset.edit);
    else if (remove) {
      const list = savedListings(), gone = list.find(listing => listing.id === remove.dataset.remove);
      const at = [...out.querySelectorAll('[data-remove]')].indexOf(remove);
      update(list.filter(listing => listing !== gone), total => `${gone ? label(gone) : 'Animal'}: quitado. ${inList(total)}`);
      // The button is gone: Remove of the animal that took its place is next, or of the last one; with an empty list, where a new one starts.
      const left = [...out.querySelectorAll('[data-remove]')];
      focusFirst(left[Math.min(at, left.length - 1)], startControl());
    } else if (e.target.closest('#sl-clear')) {
      render('', true);
      announce('¿Quitar de este navegador todos los animales de la lista y sus resultados?');
    } else if (e.target.closest('#sl-clear-yes')) {
      update([], () => `Lista vaciada. ${inList(0)}`);
      focusFirst($('#sl-clear'), startControl());
    } else if (e.target.closest('#sl-clear-no')) {
      render();
      $('#sl-clear').focus();
      announce(`Lista conservada. ${inList(savedListings().length)}`);
    }
  });
  out.addEventListener('change', e => {
    const {outcome: id} = e.target.dataset;
    if (id === undefined) return;
    const list = savedListings().map(listing => (listing.id === id ? {...listing, outcome: e.target.value} : listing));
    const changed = list.find(listing => listing.id === id), adopted = list.filter(listing => outcomeOf(listing) === 'adopted').length;
    if (!changed) { render(); return; }
    update(list, total => `Resultado de ${label(changed)}: ${OUTCOMES.find(([key]) => key === outcomeOf(changed))[1]}. ${adopted} de ${plural(total, 'animal guardado', 'animales guardados')} adoptados hasta ahora.`);
  });
  render();
}
