/**
 * My shelter list: listings saved from Profile Doctor, ranked by risk so a shelter knows who to boost first when
 * the budget covers only a few animals. A saved animal can be reopened in the form, and the rescuer can record
 * what became of it. The list lives in this browser's storage and is never sent anywhere.
 */
import {$, ageText, chip, esc, icon, isRecord, isText, plural, riskLevel, store} from './dom.js';
import {BREEDS, NUMERIC_FIELDS, fillForm, onListingChange, readForm} from './doctor.js';
import {NO_PHOTO} from './model.js';

const KEY = 'fb_shelter';
const BUDGET = 0.2;        // share of the list flagged "boost first", the default budget of the Impact tab
const MIN_TO_RANK = 5;     // below this a 20% budget is less than one animal, so nobody is flagged
const MAX_ANIMALS = 200;
const RECORD_FIELDS = ['id', 'savedAt', 'adopted', 'outcome'];   // kept beside what the form says: not part of the listing itself
const STORAGE_FAILED = 'Not saved: this browser\'s storage is full or blocked (private browsing). Your list is unchanged.';
const FORM_NAME = 'Listing to check';

/**
 * What became of a saved animal, as [stored key, words on screen and in the CSV]. The four ends are the ones staff
 * record in the Sponsor tab; an animal with nothing recorded is still waiting.
 */
const OUTCOMES = [['waiting', 'Still waiting'], ['adopted', 'Adopted'], ['returned', 'Returned after adoption'], ['transferred', 'Transferred'], ['died', 'Died']];
const FOCUS_KEYS = ['data-edit', 'data-outcome', 'data-remove', 'id'];   // what names a control of the list across a redraw

let model, editingId = null;   // editingId: the saved animal now open in the form, or null for a new listing

const label = listing => listing.name.trim() || `Unnamed ${listing.Type === 1 ? 'dog' : 'cat'}`;

/** A stored listing the model can score and the form can show: text is text, numbers are numbers, the species is one the form has. */
const isListing = value => isRecord(value) && [value.id, value.name, value.desc].every(isText) && NUMERIC_FIELDS.every(field => Number.isFinite(value[field]))
  && Object.hasOwn(BREEDS, value.Type);

const savedListings = () => store.list(KEY, isListing);

/** What a listing says, without its record fields and whatever the order of its keys. */
const content = listing => JSON.stringify(Object.keys(listing).filter(key => !RECORD_FIELDS.includes(key)).sort().map(key => [key, listing[key]]));

/** Saved listings with their current risk, riskiest first. Risk is recomputed, so a retrained model applies at once. */
function ranked() {
  return savedListings().map(listing => ({listing, risk: model.risk(listing)})).sort((a, b) => b.risk - a.risk);
}

/** How many animals a 20% budget covers; none while the list is too short for the share to mean anything. */
const boostCount = total => (total < MIN_TO_RANK ? 0 : Math.max(1, Math.round(total * BUDGET)));

/** The day a listing was saved, "23 Dec 2026" on screen and "2026-12-23" in the file; empty for lists saved before dates were kept. */
const savedDate = ({savedAt}, iso = false) => {
  if (!Number.isFinite(savedAt)) return '';
  const date = new Date(savedAt);
  return iso ? [date.getFullYear(), date.getMonth() + 1, date.getDate()].map(n => String(n).padStart(2, '0')).join('-')
    : date.toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric'});
};

/** The recorded outcome as its key. Lists saved before the five states only said adopted or not, as true or false. */
const outcomeOf = ({outcome, adopted}) => (OUTCOMES.some(([key]) => key === outcome) ? outcome : adopted === true ? 'adopted' : 'waiting');

/**
 * The ranking as a CSV file a shelter can open in a spreadsheet. A cell that starts with = + - @, a tab or a
 * carriage return would be run as a formula there, so it gets an apostrophe in front and is read as text.
 */
function csv(rows, boosts) {
  const cell = value => `"${String(value).replace(/^[=+\-@\t\r]/, "'$&").replace(/"/g, '""')}"`;
  const words = Object.fromEntries(OUTCOMES.map(([key, text]) => [key, text.toLowerCase()]));
  const lines = rows.map(({listing, risk}, i) => [i + 1, label(listing), listing.Type === 1 ? 'dog' : 'cat', listing.Age, Math.round(risk * 100),
    boosts ? (i < boosts ? 'yes' : 'no') : '', savedDate(listing, true), words[outcomeOf(listing)]].map(cell).join(','));
  return ['rank,name,species,age_months,long_wait_risk_percent,boost_first,saved_date,outcome', ...lines].join('\n');
}

/** The rescuer's own follow-up on one saved animal: one of the five outcomes. */
function outcomeControl(listing) {
  const chosen = outcomeOf(listing);
  return `<select data-outcome="${esc(listing.id)}" aria-label="Outcome for ${esc(label(listing))}">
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
  return `<tr${open ? ' class="here" aria-current="true"' : ''}><td data-label="Rank">${i + 1}</td>
    <td data-label="Pet"><span><button type="button" class="link open" data-edit="${esc(listing.id)}" aria-label="Open ${name} in the form to edit">${name}</button> · ${listing.Type === 1 ? 'Dog' : 'Cat'}, ${ageText(listing.Age)}
      ${open ? '<span class="tag m">Open in the form</span>' : ''}${savedDate(listing) ? `<small class="saved-on">Saved ${savedDate(listing)}</small>` : ''}</span></td>
    <td data-label="Long-wait risk">${chip(risk, `${Math.round(risk * 100)}% · ${riskLevel(risk)}`)}</td>${boosts ? `<td data-label="With a 20% budget">${i < boosts ? '<span class="tag m">Boost first</span>' : ''}</td>` : ''}
    <td data-label="Outcome">${outcomeControl(listing)}</td>
    <td class="num"><button type="button" class="link" data-remove="${esc(listing.id)}" aria-label="Remove ${name} from the list">Remove</button></td></tr>`;
};

/** "Clear the list", or the question it asks first, inside the page. */
const clearControl = (total, asking) => (asking
  ? `<span class="confirm" role="group" aria-label="Clear the list">Remove all ${plural(total, 'animal')} and their outcomes from this browser?
      <button type="button" class="ghost small" id="sl-clear-yes">Yes, clear the list</button> <button type="button" class="ghost small" id="sl-clear-no">Keep the list</button></span>`
  : '<button type="button" class="ghost small" id="sl-clear">Clear the list</button>');

/**
 * Draws the list. The keyboard focus stays on the control it was on (the same control of the same animal); when
 * that control is gone, as after Remove, it moves to the heading of the list instead of falling to the page.
 * @param {string} [message] what just happened, when it needs saying (a change that could not be stored)
 * @param {boolean} [askClear] true to ask whether the whole list should go; the focus moves to the safe answer
 */
function render(message = '', askClear = false) {
  const rows = ranked(), out = $('#sl-out'), held = focusedControl(out);
  const failure = message ? `<p class="note failed">${message}</p>` : '';
  if (rows.length) {
    const boosts = boostCount(rows.length), adopted = rows.filter(({listing}) => outcomeOf(listing) === 'adopted').length;
    out.innerHTML = `<table class="stack"><tr><th scope="col">Rank</th><th scope="col">Pet</th><th scope="col">Long-wait risk</th>${boosts ? '<th scope="col">With a 20% budget</th>' : ''}<th scope="col">Outcome</th><th scope="col">Remove</th></tr>
      ${rows.map((entry, i) => row(entry, i, boosts)).join('')}</table>
      <p class="note" id="sl-tally">${adopted} of ${plural(rows.length, 'saved animal')} adopted so far. This is your own record, not a test of the model.</p>
      ${failure}
      <div class="actions"><a class="ghost small" id="sl-csv" download="fur-boost-shelter-list.csv" href="data:text/csv;charset=utf-8,${encodeURIComponent(csv(rows, boosts))}">Download as CSV</a>
        ${clearControl(rows.length, askClear)}
        <span class="note">${plural(rows.length, 'animal')}${boosts ? `, ${boosts} to boost first` : `. Save ${MIN_TO_RANK} or more to see who to boost first`}. Tap a name to edit it.</span></div>`;
  } else {
    out.innerHTML = `<p class="note">No animals yet. Fill in a listing above and press "Save to my shelter list".</p>${failure}`;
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
  const action = editing ? `Update ${label(editing)} in my list` : 'Save to my shelter list';
  const line = editing ? `Editing ${esc(label(editing))}: saving updates this animal. <button type="button" class="link" id="save-as-new">Save as a new animal instead</button>` : '';
  if (button.textContent !== action) button.textContent = action;
  if (status.dataset.line !== line) {
    status.dataset.line = line;
    status.innerHTML = line;
  }
  $('#pf').setAttribute('aria-label', editing ? `${FORM_NAME}: editing ${label(editing)}` : FORM_NAME);
}

function failed(button) {
  button.textContent = 'Not saved';
  $('#save-msg').textContent = STORAGE_FAILED;
  $('#save-msg').dataset.line = STORAGE_FAILED;
}

function save(button) {
  const list = savedListings(), form = readForm(), at = list.findIndex(kept => kept.id === editingId);
  if (at >= 0) {
    const record = Object.fromEntries(RECORD_FIELDS.filter(field => field in list[at]).map(field => [field, list[at][field]]));
    list[at] = {...form, ...record};
    if (!store.set(KEY, list)) { failed(button); return; }
    button.innerHTML = `${icon('check')} Updated ${esc(label(list[at]))}`;
  } else {
    const listing = {...form, id: `${Date.now().toString(36)}-${list.length}`, savedAt: Date.now()};
    if (list.some(kept => content(kept) === content(listing))) { button.innerHTML = `${icon('check')} Already in your list`; return; }
    if (list.length >= MAX_ANIMALS) { button.textContent = `The list is full (${MAX_ANIMALS} animals)`; return; }
    list.push(listing);
    if (!store.set(KEY, list)) { failed(button); return; }
    button.innerHTML = `${icon('check')} Saved (${list.length} in your list)`;
  }
  render();
}

/** Puts a saved animal back into the form; the next save updates it instead of adding a copy. */
function reopen(id) {
  const listing = savedListings().find(kept => kept.id === id);
  if (!listing) return;
  editingId = id;
  fillForm(listing, listing.photo_score === NO_PHOTO ? null : {risk: listing.photo_score, name: 'saved cover photo'});
  showSaveState();
  render();
  const form = $('#pf');
  form.tabIndex = -1;
  form.focus({preventScroll: true});
  form.scrollIntoView({block: 'start'});
}

/** Stores a changed list and redraws; when the browser refuses, the list on screen stays as stored and says so. */
function update(list) {
  render(store.set(KEY, list) ? '' : STORAGE_FAILED);
  showSaveState();
}

export function initShelterList(riskModel) {
  model = riskModel;
  const out = $('#sl-out');
  $('#shelter-list h3').tabIndex = -1;   // the heading takes the focus when the control that had it is removed
  $('#doc-out').addEventListener('click', e => {
    const button = e.target.closest('#save-listing');
    if (button) save(button);
    else if (e.target.closest('#save-as-new')) {
      editingId = null;
      showSaveState();
      render();
      $('#save-listing').focus();   // the link is gone: the button it changed is the next thing to press
    }
  });
  onListingChange(({fresh}) => {
    if (fresh && editingId) { editingId = null; render(); }   // an example is a new animal, not an edit of the open one
    showSaveState();
  });
  out.addEventListener('click', e => {
    const remove = e.target.closest('[data-remove]'), open = e.target.closest('[data-edit]');
    if (open) reopen(open.dataset.edit);
    else if (remove) update(savedListings().filter(listing => listing.id !== remove.dataset.remove));
    else if (e.target.closest('#sl-clear')) render('', true);
    else if (e.target.closest('#sl-clear-yes')) update([]);
    else if (e.target.closest('#sl-clear-no')) { render(); $('#sl-clear').focus(); }
  });
  out.addEventListener('change', e => {
    const {outcome: id} = e.target.dataset;
    if (id !== undefined) update(savedListings().map(listing => (listing.id === id ? {...listing, outcome: e.target.value} : listing)));
  });
  render();
}
