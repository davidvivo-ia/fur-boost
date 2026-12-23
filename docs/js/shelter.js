/**
 * My shelter list: listings saved from Profile Doctor, ranked by risk so a shelter knows who to boost first when
 * the budget covers only a few animals. A saved animal can be reopened in the form, and the rescuer can record
 * whether it was adopted. The list lives in this browser's storage and is never sent anywhere.
 */
import {$, ageText, chip, esc, icon, isRecord, isText, plural, riskLevel, store} from './dom.js';
import {NUMERIC_FIELDS, fillForm, onListingChange, readForm} from './doctor.js';
import {NO_PHOTO} from './model.js';

const KEY = 'fb_shelter';
const BUDGET = 0.2;        // share of the list flagged "boost first", the default budget of the Impact tab
const MIN_TO_RANK = 5;     // below this a 20% budget is less than one animal, so nobody is flagged
const MAX_ANIMALS = 200;
const RECORD_FIELDS = ['id', 'savedAt', 'adopted'];   // kept beside what the form says: not part of the listing itself
const STORAGE_FAILED = 'Not saved: this browser\'s storage is full or blocked (private browsing). Your list is unchanged.';

let model, editingId = null;   // editingId: the saved animal now open in the form, or null for a new listing

const label = listing => listing.name.trim() || `Unnamed ${listing.Type === 1 ? 'dog' : 'cat'}`;

/** A stored listing the model can score: the text fields are text and every numeric field is a number. */
const isListing = value => isRecord(value) && [value.id, value.name, value.desc].every(isText) && NUMERIC_FIELDS.every(field => Number.isFinite(value[field]));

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

const outcome = ({adopted}) => (adopted === true ? 'adopted' : adopted === false ? 'not yet' : '');

/**
 * The ranking as a CSV file a shelter can open in a spreadsheet. A cell that starts with = + - @, a tab or a
 * carriage return would be run as a formula there, so it gets an apostrophe in front and is read as text.
 */
function csv(rows, boosts) {
  const cell = value => `"${String(value).replace(/^[=+\-@\t\r]/, "'$&").replace(/"/g, '""')}"`;
  const lines = rows.map(({listing, risk}, i) => [i + 1, label(listing), listing.Type === 1 ? 'dog' : 'cat', listing.Age, Math.round(risk * 100),
    boosts ? (i < boosts ? 'yes' : 'no') : '', savedDate(listing, true), outcome(listing)].map(cell).join(','));
  return ['rank,name,species,age_months,long_wait_risk_percent,boost_first,saved_date,outcome', ...lines].join('\n');
}

/** "Adopted? Yes / Not yet": the rescuer's own follow-up on one saved animal. */
function adoptedControl(listing) {
  const button = (value, text) => `<button type="button" class="ghost small" data-adopted="${value}" data-id="${esc(listing.id)}" aria-pressed="${listing.adopted === (value === 'yes')}">${text}</button>`;
  return `<span class="adopted" role="group" aria-label="Was ${esc(label(listing))} adopted?"><span>Adopted?</span>${button('yes', 'Yes')}${button('no', 'Not yet')}</span>`;
}

/** @param {string} [message] what just happened, when it needs saying (a change that could not be stored) */
function render(message = '') {
  const rows = ranked(), out = $('#sl-out');
  if (!rows.length) {
    out.innerHTML = `<p class="note">No animals yet. Fill in a listing above and press "Save to my shelter list".</p>${message ? `<p class="note failed">${message}</p>` : ''}`;
    return;
  }
  const boosts = boostCount(rows.length), adopted = rows.filter(({listing}) => listing.adopted === true).length;
  out.innerHTML = `<table class="stack"><tr><th>Rank</th><th>Pet</th><th>Long-wait risk</th>${boosts ? '<th>With a 20% budget</th>' : ''}<th>Your follow-up</th><th></th></tr>
    ${rows.map(({listing, risk}, i) => `<tr${listing.id === editingId ? ' class="here"' : ''}><td>${i + 1}</td>
      <td><button type="button" class="link open" data-edit="${esc(listing.id)}" aria-label="Open ${esc(label(listing))} in the form to edit">${esc(label(listing))}</button> · ${listing.Type === 1 ? 'Dog' : 'Cat'}, ${ageText(listing.Age)}
        ${savedDate(listing) ? `<small class="saved-on">Saved ${savedDate(listing)}</small>` : ''}</td>
      <td>${chip(risk, `${Math.round(risk * 100)}% · ${riskLevel(risk)}`)}</td>${boosts ? `<td>${i < boosts ? '<span class="tag m">Boost first</span>' : ''}</td>` : ''}
      <td>${adoptedControl(listing)}</td>
      <td class="num"><button type="button" class="link" data-remove="${esc(listing.id)}" aria-label="Remove ${esc(label(listing))} from the list">Remove</button></td></tr>`).join('')}</table>
    <p class="note" id="sl-tally">${adopted} of ${plural(rows.length, 'saved animal')} adopted so far. This is your own record, not a test of the model.</p>
    ${message ? `<p class="note failed">${message}</p>` : ''}
    <div class="actions"><a class="ghost small" id="sl-csv" download="fur-boost-shelter-list.csv" href="data:text/csv;charset=utf-8,${encodeURIComponent(csv(rows, boosts))}">Download as CSV</a>
      <button type="button" class="ghost small" id="sl-clear">Clear the list</button>
      <span class="note">${plural(rows.length, 'animal')}${boosts ? `, ${boosts} to boost first` : `. Save ${MIN_TO_RANK} or more to see who to boost first`}. Tap a name to edit it.</span></div>`;
}

/** The save button and the line under it say what saving will do now: add a new animal, or update the one being edited. */
function showSaveState(note = '') {
  const editing = savedListings().find(listing => listing.id === editingId);
  if (!editing) editingId = null;
  $('#save-listing').textContent = editing ? `Update ${label(editing)} in my list` : 'Save to my shelter list';
  $('#save-msg').innerHTML = note || (editing ? `Editing ${esc(label(editing))}: saving updates this animal. <button type="button" class="link" id="save-as-new">Save as a new animal instead</button>` : '');
}

function failed(button) {
  button.textContent = 'Not saved';
  $('#save-msg').textContent = STORAGE_FAILED;
}

function save(button) {
  const list = savedListings(), form = readForm(), at = list.findIndex(kept => kept.id === editingId);
  if (at >= 0) {
    const {id, savedAt, adopted} = list[at];
    list[at] = {...form, id, ...(savedAt === undefined ? {} : {savedAt}), ...(adopted === undefined ? {} : {adopted})};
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
  $('#doc-out').addEventListener('click', e => {
    const button = e.target.closest('#save-listing');
    if (button) save(button);
    else if (e.target.closest('#save-as-new')) { editingId = null; showSaveState(); render(); }
  });
  onListingChange(({fresh}) => {
    if (fresh && editingId) { editingId = null; render(); }   // an example is a new animal, not an edit of the open one
    showSaveState();
  });
  $('#sl-out').addEventListener('click', e => {
    const remove = e.target.closest('[data-remove]'), answer = e.target.closest('[data-adopted]'), open = e.target.closest('[data-edit]');
    if (open) reopen(open.dataset.edit);
    else if (remove) update(savedListings().filter(listing => listing.id !== remove.dataset.remove));
    else if (answer) update(savedListings().map(listing => (listing.id === answer.dataset.id ? {...listing, adopted: answer.dataset.adopted === 'yes'} : listing)));
    else if (e.target.closest('#sl-clear')) update([]);
  });
  render();
}
