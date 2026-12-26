/**
 * Profile Doctor: a shelter types a listing and sees the long-stay risk update live, what moves the estimate,
 * and which edits to try. Nothing typed here leaves the page.
 */
import {portrait} from './portrait.js';
import {$, $$, chip, esc, fieldNumber, riskLevel, settleNumberFields} from './dom.js';
import {NO_PHOTO} from './model.js';
import {currentTab, onTabShown} from './tabs.js';

/** Breeds offered in the form, as [PetFinder.my breed code, name]; the first of each list is the default. */
export const BREEDS = {
  1: [[307, 'Mixed Breed'], [20, 'Beagle'], [78, 'Doberman Pinscher'], [103, 'German Shepherd Dog'], [109, 'Golden Retriever'],
    [128, 'Jack Russell Terrier'], [141, 'Labrador Retriever'], [152, 'Miniature Pinscher'], [179, 'Poodle'], [189, 'Rottweiler'],
    [195, 'Schnauzer'], [205, 'Shih Tzu'], [213, 'Spitz'], [218, 'Terrier']],
  2: [[266, 'Domestic Short Hair'], [265, 'Domestic Medium Hair'], [264, 'Domestic Long Hair'], [299, 'Tabby'], [285, 'Persian'],
    [292, 'Siamese'], [254, 'Calico'], [306, 'Tuxedo'], [247, 'Bengal'], [243, 'American Shorthair'], [283, 'Oriental Short Hair']],
};

export const NUMERIC_FIELDS = ['Type', 'Age', 'Breed1', 'Gender', 'Color1', 'MaturitySize', 'FurLength', 'Health', 'Quantity', 'Fee', 'State',
  'photos', 'videos'];

/** True when the description already has one of the words the model looks for (model_meta.json, `kw`). */
const mentions = (listing, keyword) => new RegExp(model.meta.kw[keyword]).test(listing.desc.toLowerCase());

/** The description with one more line: what "Apply" writes into the form for an edit to the text. */
const withLine = (listing, line) => ({desc: [listing.desc.trim(), line].filter(Boolean).join('\n')});

/**
 * Edits the listing's author can make. `apply` returns the edited listing, or false when the edit does not apply.
 * They are scored by the model and shown as things to try, never as promises (see the note in the result card).
 * `lever` names the comparison inside the same rescuer that tested the same change (model/levers.json); an edit
 * without one was never tested that way. `form` returns the fields the "Apply" button writes; an edit only the
 * rescuer can make (a name, 80 words of their own) has none.
 * An edit to the description also has a `sentence` for the text to copy: a plain statement when the form already
 * holds the fact, otherwise a prompt in square brackets, because only the rescuer knows the answer.
 */
/** The prompt about toilet training, in the words used for the species: house-trained for a dog, litter trained for a cat. */
const trainPrompt = p => (+p.Type === 1 ? '[House-trained? Say so here.]' : '[Litter trained? Say so here.]');

const EDITS = [
  {key: 'free', label: 'Make the adoption free', lever: 'free', apply: p => p.Fee > 0 && {...p, Fee: 0}, form: () => ({Fee: 0})},
  {key: 'photos', label: 'Add photos (to 5)', lever: 'lphotos', apply: p => p.photos < 5 && {...p, photos: 5}, form: () => ({photos: 5})},
  {key: 'video', label: 'Add a short video', lever: 'video', apply: p => p.videos < 1 && {...p, videos: 1}, form: () => ({videos: 1})},
  {key: 'words', label: 'Write 80+ words: personality, habits, health', lever: 'lwords',
    apply: p => p.desc.trim().split(/\s+/).filter(Boolean).length < 80 && {...p, desc_words: 80},
    sentence: () => '[Add a few sentences about personality, habits and health.]'},
  {key: 'name', label: 'Give the pet a name', lever: 'named', apply: p => !p.has_name && {...p, has_name: 1}},
  {key: 'train', label: 'Mention litter / toilet training', apply: p => !mentions(p, 'kw_train') && {...p, kw_train: 1},
    sentence: p => trainPrompt(p), form: p => withLine(p, trainPrompt(p))},
  {key: 'vacc-text', label: 'Mention vaccination in the description', apply: p => !mentions(p, 'kw_vacc') && {...p, kw_vacc: 1},
    sentence: p => (p.vacc_yes ? 'Vaccinated.' : '[Vaccinated? Say so here.]'), form: p => withLine(p, p.vacc_yes ? 'Vaccinated.' : '[Vaccinated? Say so here.]')},
  {key: 'kids', label: 'Say whether the pet is good with children', apply: p => !mentions(p, 'kw_kids') && {...p, kw_kids: 1},
    sentence: () => '[Good with children? Say so here.]', form: p => withLine(p, '[Good with children? Say so here.]')},
  {key: 'vacc', label: 'Vaccinate and tick the box', lever: 'vacc', apply: p => !p.vacc_yes && {...p, vacc_yes: 1}, form: () => ({vacc_yes: 1})},
  {key: 'deworm', label: 'Deworm and tick the box', lever: 'deworm', apply: p => !p.deworm_yes && {...p, deworm_yes: 1}, form: () => ({deworm_yes: 1})},
];
const SHOWN_EDITS = 4;     // edits listed at once; the rest sit under "More edits", so the list fits a laptop screen

/**
 * The stamp on a suggested edit: what the comparison inside the same rescuer found for it. As in "How it works",
 * a difference within two standard errors counts as none, and only a shorter wait counts as seen.
 * @param {{points: number, se: number} | undefined} found the comparison, when there is one
 * @param {boolean} loaded false when the file holding the comparisons did not load
 */
function evidence(found, loaded) {
  if (!loaded) return {seen: false, stamp: 'Model only: the evidence file did not load', reading: ''};
  if (!found) return {seen: false, stamp: 'Model only: not tested inside the same rescuer', reading: ''};
  return found.points < 0 && Math.abs(found.points) > 2 * found.se
    ? {seen: true, stamp: 'Seen inside the same rescuer', reading: ' Inside the same rescuer this went with a shorter wait: a lead, not proof.'}
    : {seen: false, stamp: 'Model only: not seen inside the same rescuer', reading: ' We found no difference for this when the same rescuer listed similar animals.'};
}

/**
 * Fields shown on first view, in this order; the rest sit in "More details (optional)" and keep their starting values.
 * The three care ticks are here because a wrong default moves the estimate. The model reads nothing about who lists:
 * the form no longer asks how many pets the rescuer has listed.
 */
const ESSENTIAL_FIELDS = ['Type', 'name', 'Age', 'photos', 'Fee'];

/** A field the form used to have and the model no longer reads. Old saved listings that still carry it are read without it. */
export const RETIRED_FIELD = 'rescuer_listings';
const CARE_FIELDS = ['vacc_yes', 'deworm_yes', 'steril_yes'];
const MAX_LENGTH = {name: 60, desc: 5000};   // characters; longer text is cut when typed, pasted or read from storage

/** The words of this screen for a part of the listing the model names differently. */
const PART_LABELS = {};

const COPY_LINE = 34;      // characters that fit on one line of the copy box on a 360px screen
const RENDER_DELAY = 80;   // ms without typing before the result is redrawn
const ANNOUNCE_GAP = 1000; // ms at least between two announcements of the estimate to a screen reader
const EMPTY_STATE = 'Type a listing or pick an example to see the chance of a long wait, the edits to try and a description to copy.';

/** One-click examples, all made up, so a first-time visitor sees the tool react without typing. */
const EXAMPLES = [
  {label: 'Senior dog, thin listing', fields: {Type: 1, name: '', Age: 96, Breed1: 307, Gender: 1, Color1: 2, MaturitySize: 3, FurLength: 1,
    Health: 1, vacc_yes: 0, deworm_yes: 0, steril_yes: 0, Quantity: 1, Fee: 0, State: 41326, photos: 1, videos: 0,
    desc: 'Old dog. Owner moved away. Need a home urgently.'}},
  {label: 'Adult cat, some gaps', fields: {Type: 2, name: 'Tompok', Age: 30, Breed1: 266, Gender: 2, Color1: 1, MaturitySize: 2, FurLength: 1,
    Health: 1, vacc_yes: 0, deworm_yes: 1, steril_yes: 1, Quantity: 1, Fee: 0, State: 41401, photos: 2, videos: 0,
    desc: 'Tompok was rescued from a car park two years ago. She is shy at first but warms up after a few days. Spayed and dewormed.'}},
  {label: 'Kitten, complete listing', fields: {Type: 2, name: 'Mochi', Age: 3, Breed1: 266, Gender: 2, Color1: 5, MaturitySize: 1, FurLength: 1,
    Health: 1, vacc_yes: 1, deworm_yes: 1, steril_yes: 0, Quantity: 1, Fee: 0, State: 41326, photos: 5, videos: 1,
    desc: 'Mochi is a three-month-old kitten who was found with her two sisters behind a kopitiam. She is playful, curious and very manja: ' +
      'she follows people from room to room and falls asleep on any lap she can find. She is litter trained, eats dry and wet food, ' +
      'and gets along with other cats and gentle children. Vaccinated and dewormed; the adopter agrees to spay her at six months. ' +
      'Indoor home only. Come and meet her any weekend in Petaling Jaya, we are happy to answer every question.'}},
];

let model, averageRisk, levers, coverSlot, cover = null;   // cover: {risk, name} of the starred cover photo, set by the photo picker
let applied = [];                       // edits applied with "Apply", oldest first: {label, pct, fields, cover} as they were before each
let touched = false;                    // true once something was typed, an example chosen or a saved animal reopened
let renderTimer = 0, announceTimer = 0, announcedAt = 0;
let barWidth = '';                      // the width of the estimate bar as last drawn, so the next estimate slides from it
const changeListeners = [];

/** Calls `fn({fresh})` whenever the listing in the form changes; `fresh` is true when an example replaced it. */
export const onListingChange = fn => changeListeners.push(fn);

/** What one form field says: a tick as 0 or 1, a number kept inside the field's range (see fieldNumber), text as typed. */
function fieldValue(field) {
  if (field.type === 'checkbox') return +field.checked;
  if (field.type === 'number') return fieldNumber(field);
  return NUMERIC_FIELDS.includes(field.name) ? +field.value : field.value;
}

/** The listing as typed, with numbers as numbers. */
export function readForm() {
  const listing = {};
  for (const field of $('#pf').elements) {
    if (field.name) listing[field.name] = fieldValue(field);
  }
  for (const [name, length] of Object.entries(MAX_LENGTH)) listing[name] = listing[name].slice(0, length);
  listing.has_name = listing.name.trim() ? 1 : 0;
  listing.photo_score = cover ? cover.risk : NO_PHOTO;
  return listing;
}

function fillBreeds() {
  $('[name=Breed1]').innerHTML = BREEDS[$('[name=Type]').value].map(([code, name]) => `<option value="${code}">${esc(name)}</option>`).join('');
}

/**
 * Writes a listing into the form and redraws the result at once. The before/after line of applied edits goes:
 * it compared two states of the listing that was in the form.
 * @param {object} fields values by field name; names the form does not have are ignored
 * @param {{risk: number, name: string} | null} [coverPhoto] the cover photo the estimate reads, null for none
 */
export function fillForm(fields, coverPhoto = null) {
  applied = [];
  writeForm(fields, coverPhoto);
}

/** @param {string} [notice] what just changed, said once to a screen reader in place of the usual line */
function writeForm(fields, coverPhoto, notice) {
  const form = $('#pf');
  form.elements.Type.value = fields.Type;
  fillBreeds();
  for (const field of form.elements) {
    if (!(field.name in fields)) continue;
    if (field.type === 'checkbox') field.checked = !!fields[field.name];
    else field.value = field.name in MAX_LENGTH ? fields[field.name].slice(0, MAX_LENGTH[field.name]) : fields[field.name];
    if (field.type === 'number') fieldNumber(field);
  }
  cover = coverPhoto;
  touched = true;
  render(notice);
}

function loadExample({fields}) {
  fillForm(fields);   // an example has no photo, so the score of an earlier cover photo is dropped
  changeListeners.forEach(fn => fn({fresh: true}));
}

/**
 * Moves the fields that matter most to the top and folds the others away. The fields keep their names and values.
 * The form also gets a name for screen readers and the length limits of its two text fields.
 */
function arrangeForm() {
  const form = $('#pf'), labelOf = name => form.elements[name].closest('label');
  const essentials = document.createElement('fieldset'), more = document.createElement('details');
  const care = document.createElement('div');
  form.setAttribute('aria-label', 'Listing to check');
  for (const [name, length] of Object.entries(MAX_LENGTH)) form.elements[name].maxLength = length;
  essentials.innerHTML = '<legend>The essentials</legend>';
  more.id = 'more-details';
  more.innerHTML = `<summary>More details (optional)</summary>
    <p class="note">Breed, colour, size, health, state and more. Until you change one, the estimate uses the starting value shown here.</p>`;
  labelOf('Fee').firstChild.textContent = 'Adoption fee (RM) ';
  care.className = 'wide care';
  care.setAttribute('role', 'group');
  care.setAttribute('aria-label', 'Care already given');
  care.append(...CARE_FIELDS.map(labelOf));
  essentials.append(...ESSENTIAL_FIELDS.map(labelOf), care, labelOf('desc'));
  const optional = $$('fieldset', form);
  $('legend', optional[1]).textContent = 'Health';
  $('legend', optional[2]).textContent = 'On the site';
  more.append(...optional);
  // On a phone the result sits below the whole form: one link after the essentials goes to it.
  const jump = document.createElement('p');
  jump.className = 'see-estimate';
  jump.innerHTML = '<button type="button" class="link" id="see-estimate"></button>';
  form.append(essentials, jump, more);
}

const points = delta => {
  const value = Math.abs(delta * 100).toFixed(1);
  return `${value} ${value === '1.0' ? 'point' : 'points'}`;
};
const signed = delta => `${delta > 0 ? '+' : '−'}${points(delta)}`;

/**
 * "What moves this estimate": the parts of the listing that pull it furthest from a typical one. Each bar swaps one
 * part for its typical value and reads the change in the estimate (model.explain).
 */
function explanation(listing) {
  const {typicalRisk, parts} = model.explain(listing);
  const shown = parts.filter(p => Math.abs(p.delta) >= 0.005).slice(0, 4);
  if (!shown.length) return '';
  const scale = Math.max(...shown.map(p => Math.abs(p.delta)));
  const species = listing.Type === 1 ? 'dog' : 'cat';
  return `<h3>What moves this estimate</h3>
    <div class="rows drivers">${shown.map(p => `<div class="row"><span>${esc(PART_LABELS[p.label] ?? p.label)}</span>
      <div class="diverge ${p.delta > 0 ? 'up' : 'down'}" role="img" aria-label="${p.delta > 0 ? 'raises' : 'lowers'} the estimate by ${points(p.delta)}"><i style="width:${Math.max(3, Math.abs(p.delta) / scale * 50)}%"></i></div>
      <span class="val">${signed(p.delta)}</span></div>`).join('')}</div>
    <p class="note"><span class="key up"></span>raises the risk <span class="key down"></span>lowers it, compared with the typical ${species} listing
      (${Math.round(typicalRisk * 100)}%). Patterns in past listings, not causes.</p>`;
}

/**
 * The description to copy: the rescuer's own text, then one line for each description edit the model scores as
 * helpful. Nothing is stated that the form does not already say; what only the rescuer knows is a prompt in brackets.
 */
function copyBlock(listing, tips) {
  const additions = tips.filter(tip => tip.sentence).map(tip => tip.sentence(listing));
  const text = [listing.desc.trim(), additions.join('\n')].filter(Boolean).join('\n\n');
  const rows = text.split('\n').reduce((sum, line) => sum + Math.max(1, Math.ceil(line.length / COPY_LINE)), 1);   // room for wrapped lines on a phone
  if (!text) return '<h3>Copy improved description</h3><p class="note">Write a description in the form and it appears here, ready to copy.</p>';
  return `<h3><label for="copy-text">Copy improved description</label></h3>
    <p class="note">${additions.length ? 'Your text, then the lines the edits above ask for. Replace each part in [brackets] with what is true for this pet, or delete it.'
    : 'Your text as it is: the model has no sentence to add.'}</p>
    <textarea id="copy-text" rows="${Math.min(14, Math.max(4, rows))}">${esc(text)}</textarea>
    <div class="actions copy-actions"><button type="button" class="ghost small" id="copy-btn">Copy</button><span class="note" id="copy-msg" role="status"></span></div>`;
}

/** Copies the text of the copy block. Where the clipboard is not available the text is selected, ready to copy by hand. */
async function copyDescription() {
  const area = $('#copy-text'), message = $('#copy-msg');
  let copied = false;
  try {
    await navigator.clipboard.writeText(area.value);
    copied = true;
  } catch {
    area.focus();
    area.select();
    try { copied = document.execCommand('copy'); } catch { copied = false; }
  }
  message.textContent = copied ? 'Copied. Paste it into your listing.' : 'The text is selected: copy it with Ctrl+C, or press and hold and choose Copy.';
}

/** Redraws the result once typing pauses, so a fast typist does not pay for a redraw on every key. */
function scheduleRender() {
  clearTimeout(renderTimer);
  renderTimer = setTimeout(render, RENDER_DELAY);
}

/**
 * Tells a screen reader the estimate in one line: only when the line differs from the last one, and at most once
 * every ANNOUNCE_GAP, so typing a description is not read out key by key.
 */
function announce(text) {
  clearTimeout(announceTimer);
  const region = $('#doc-live'), wait = announcedAt + ANNOUNCE_GAP - Date.now();
  if (region.textContent === text) return;
  if (wait > 0) {
    announceTimer = setTimeout(announce, wait, text);
    return;
  }
  region.textContent = text;
  announcedAt = Date.now();
}

/** Before anything is typed there is no estimate to show: the card and the dock say what the form will give. */
function renderEmpty() {
  $('#doc-body').innerHTML = `<div id="doc-empty"><span class="eyebrow">Your result appears here</span><p>${EMPTY_STATE}</p></div>`;
  $('#doc-detail').innerHTML = '';
  $('#risk-dock').innerHTML = '<span>Fill in the form to see the estimate</span>';
}

/** One suggested edit: its name and stamp, how to read it, and what the visitor can press. */
const editRow = tip => `<li${tip.seen ? ' class="seen"' : ''}><div><b>${esc(tip.label)}</b> <span class="stamp" id="stamp-${tip.key}">${tip.stamp}</span></div>
  ${tip.action}<p class="note">${tip.text}</p></li>`;

/**
 * The cover photo as the first edit while the estimate reads none. The form cannot express it, so its button opens the
 * photo picker. model/cover_slot.json gives points of risk per step of the cover's risk score; a better cover is a step down.
 */
function coverEdit() {
  const slot = coverSlot?.heads.covers.cover, found = evidence(slot && {points: -slot.points, se: slot.se}, !!coverSlot);
  return {...found, key: 'cover', label: 'Choose the cover photo', text: `Not in the estimate until you add photos.${found.reading.replace(' this ', ' a better-scoring cover ')}`,
    action: '<button type="button" class="ghost small" data-guide="cover" aria-describedby="stamp-cover">Choose a cover</button>'};
}

/**
 * "Edits to try": the cover first, then the edits the model scores, those seen inside the same rescuer before the
 * model-only ones. Each says what the model's estimate would read, never what will happen.
 */
function editsBlock(tips) {
  const rows = [...(cover ? [] : [coverEdit()]), ...tips.map(tip => ({...tip,
    text: `The model's estimate would read ${points(tip.drop)} lower.${tip.reading}`,
    action: tip.form ? `<button type="button" class="ghost small" data-apply="${tip.key}" aria-label="Apply: ${esc(tip.label)}" aria-describedby="stamp-${tip.key}">Apply</button>`
      : '<span class="note by-hand">Yours to write</span>'}))];
  const later = rows.slice(SHOWN_EDITS);
  return `<h3 id="edits-title" tabindex="-1">Edits to try</h3>
    ${rows.length ? `<ul class="edits">${rows.slice(0, SHOWN_EDITS).map(editRow).join('')}</ul>` : '<p>No edit moves the estimate. The profile is already complete.</p>'}
    ${later.length ? `<details id="more-edits"${$('#more-edits')?.open ? ' open' : ''}><summary>${later.length} more ${later.length === 1 ? 'edit' : 'edits'}</summary><ul class="edits">${later.map(editRow).join('')}</ul></details>` : ''}
    <details class="why"><summary>Why "try" and not "do"?</summary><p class="note">Points are percentage points: 70% to 65% is 5 points. They say what the model would read, not what will happen. The stamp says whether the same change went with a shorter wait when one rescuer listed similar animals. Where it did, it is a lead, not proof. Where it did not, the model's reading comes from rescuers who differ in other ways too. Your shelter list below keeps your own record of who was adopted.</p></details>`;
}

/** @param {string} [notice] what "Apply" or "Undo" just did: said once to a screen reader, with the new estimate, in place of the usual line */
function render(notice) {
  clearTimeout(renderTimer);
  $('#doc-out .result-foot').hidden = $('#doc-detail').hidden = $('.see-estimate').hidden = !touched;   // nothing to save or to jump to yet
  if (!touched) {
    barWidth = '';
    renderEmpty();
    updateDock();
    return;
  }
  const listing = readForm();
  const wait = model.curve(listing);
  const risk = model.risk(listing), withoutCover = model.risk({...listing, photo_score: NO_PHOTO});
  const tips = EDITS.map(edit => ({...edit, edited: edit.apply(listing)})).filter(tip => tip.edited)
    .map(tip => ({...tip, drop: risk - model.risk(tip.edited), ...evidence(levers?.levers[tip.lever], !!levers)}))
    .filter(tip => tip.drop > 0.002).sort((a, b) => b.seen - a.seen || b.drop - a.drop);
  const pct = Math.round(risk * 100);
  const hasText = !!listing.desc.trim(), coverPts = Math.round((risk - withoutCover) * 100);
  const coverTag = !cover ? 'no cover photo yet'
    : `the cover photo (${coverPts ? `${coverPts > 0 ? '+' : '−'}${Math.abs(coverPts)} ${Math.abs(coverPts) === 1 ? 'point' : 'points'}` : 'no change'})`;

  $('#doc-body').innerHTML = `
    <div class="result-head"><span class="eyebrow">Chance of waiting 100+ days</span>${chip(risk)}</div>
    <div class="risk-row"><div class="risk">${pct}%</div><span class="risk-pet">${portrait({name: listing.name || 'this pet', Type: listing.Type, Color1: listing.Color1})}</span></div>
    <div class="meter" role="img" aria-label="${pct}% for this listing, ${averageRisk}% for the average listing"><i style="width:${barWidth || `${risk * 100}%`}"></i><span class="ref" style="left:${averageRisk}%"></span></div>
    <div class="meter-key"><span style="left:${averageRisk}%">average listing ${averageRisk}%</span></div>
    ${applied.length ? `<p class="moved" id="doc-moved"><span><b>${applied[0].pct}% → ${pct}%</b> by the model</span>
      <button type="button" class="ghost small" id="undo-edit" aria-label="Undo: ${esc(applied.at(-1).label)}">Undo</button></p>` : ''}
    ${editsBlock(tips)}
    <p class="next-step"><button type="button" class="ghost" data-guide="cover">Next: choose the cover photo</button></p>`;
  $('#doc-detail').innerHTML = `
    ${copyBlock(listing, tips)}
    <h3>Behind the estimate</h3>
    <div class="curve" role="group" aria-label="Waiting curve for this listing">
      ${[[wait.week, 'home by day 7'], [wait.month, 'home by day 30'], [wait.by90, 'home by day 90']].map(([p, label]) => `<div><b>${Math.round(p * 100)}%</b><span>${label}</span></div>`).join('')}
      <div class="days"><b>${Math.round(wait.days)}</b><span>days expected, counted up to day 100</span></div>
    </div>
    <p class="reads">The estimate reads <span class="tag m">the form</span> <span class="tag${hasText ? ' m' : ''}">${hasText ? 'the description' : 'no description yet'}</span> <span class="tag${cover ? ' m' : ''}">${coverTag}</span></p>
    ${risk > 0.4 ? '<p>This pet is a good candidate for <a href="#sponsor" data-go="sponsor"><b>Sponsor a Long-Stayer</b></a>.</p>' : ''}
    ${explanation(listing)}`;

  // The card is rebuilt on every keystroke: the new bar starts at the last width and, once laid out, moves to this one (style.css has the transition).
  const bar = $('#doc-body .meter i');
  bar.getBoundingClientRect();
  bar.style.width = barWidth = `${risk * 100}%`;
  $('#see-estimate').textContent = `See the estimate: ${pct}%`;
  $('#risk-dock').innerHTML = `<b>${pct}%</b><span>${riskLevel(risk)} risk of a long wait<br>Show the edits to try</span>`;
  announce(notice ? `${notice} The model's estimate now reads ${pct}%.`
    : `${pct}% chance of waiting 100+ days, ${riskLevel(risk).toLowerCase()} risk.${tips.length ? ` Top edit to try: ${tips[0].label}.` : ''}`);
  updateDock();
}

/** "Apply" on an edit: the form takes the edit, the estimate follows, and the state before it is kept for "Undo". */
function applyEdit(key) {
  const listing = readForm(), edit = EDITS.find(e => e.key === key), pct = Math.round(model.risk(listing) * 100);
  applied.push({key, label: edit.label, pct, fields: listing, cover});
  writeForm({...listing, ...edit.form(listing)}, cover, `Applied: ${edit.label}. Before: ${pct}%.`);
  changeListeners.forEach(fn => fn({fresh: false}));
  $('#undo-edit').focus();
}

/** "Undo" takes back the last applied edit and returns the keyboard to its "Apply" button. */
function undoEdit() {
  const last = applied.pop();
  writeForm(last.fields, last.cover, `Undone: ${last.label}.`);
  changeListeners.forEach(fn => fn({fresh: false}));
  const button = $(`[data-apply="${last.key}"]`);
  button.closest('details')?.setAttribute('open', '');
  button.focus();
}

/** Brings the result card into view and moves the keyboard and the screen reader to it. */
function showEstimate() {
  const card = $('#doc-out');
  scrollTo({top: card.getBoundingClientRect().top + scrollY - $('header').offsetHeight - 12});
  card.focus({preventScroll: true});
}

/**
 * First step of the guided path on the Overview: the made-up senior dog is loaded and its estimate is on screen.
 * Beside the form the card is already in view; under it (phones, tablets) the page moves to the card.
 */
export function showSample() {
  loadExample(EXAMPLES[0]);
  const card = $('#doc-out');
  if (card.getBoundingClientRect().top > innerHeight / 2) showEstimate();
  else card.focus({preventScroll: true});
}

/** Second step of the guided path: the cover photo picker, further down the same tab. */
export function showCoverPicker() {
  const title = $('#photo-tool h3');
  scrollTo({top: title.getBoundingClientRect().top + scrollY - $('header').offsetHeight - 12});
  title.focus({preventScroll: true});
}

/**
 * While someone edits the form the risk number can scroll out of view (always on a phone, and on a short laptop
 * screen when typing the description), so a dock repeats the live risk until the number is visible again. Before
 * the form is touched it stands in for the empty result the same way, without a number.
 */
function updateDock() {
  const dock = $('#risk-dock'), number = $('#doc-out .risk') ?? $('#doc-empty');
  const headerBottom = $('header').getBoundingClientRect().bottom;
  const inView = box => box.top >= headerBottom - 4 && box.bottom <= innerHeight;
  const formBox = $('#pf').getBoundingClientRect();
  const editing = formBox.bottom > headerBottom && formBox.top < innerHeight;   // not while looking at the photo picker
  dock.classList.toggle('on', currentTab() === 'doctor' && editing && !!number && !inView(number.getBoundingClientRect()));
}

/** Called by the photo picker with the starred cover photo ({risk, name}) or null; the estimate is recomputed. */
export function setCover(photo) {
  cover = photo;
  applied = [];
  if (photo) touched = true;
  render();
  changeListeners.forEach(fn => fn({fresh: false}));
}

export const getCover = () => cover;

/**
 * @param {object} riskModel from model.js
 * @param {number} baseRatePct share of all listings that wait 100+ days, in percent
 * @param {{levers: object | null, coverSlot: object | null}} checks model/levers.json and model/cover_slot.json, the
 *   comparisons inside the same rescuer behind the stamp on each edit; null when the file did not load
 */
export function initDoctor(riskModel, baseRatePct, checks) {
  model = riskModel;
  averageRisk = baseRatePct;
  ({levers, coverSlot} = checks);
  const card = $('#doc-out');
  // The card is no longer a live region: read whole on every change it was far too long. One short line is announced instead.
  card.removeAttribute('aria-live');
  card.tabIndex = -1;   // the guided path, the dock and "See the estimate" move the focus here
  card.setAttribute('role', 'region');
  card.setAttribute('aria-label', 'Estimate and edits to try');
  card.innerHTML = `<div class="result-body" id="doc-body"></div>
    <div class="result-foot"><div class="actions"><button class="act" id="save-listing" type="button">Save to my shelter list</button></div>
    <p class="note" id="save-msg" role="status"></p></div>
    <div class="result-body" id="doc-detail"></div>`;
  card.insertAdjacentHTML('afterend', '<p id="doc-live" class="sr-only" role="status"></p>');
  $('#doctor h2 .pill').textContent = 'Free in this demo';
  $('#risk-dock').removeAttribute('aria-label');   // the label hid the estimate the button shows
  arrangeForm();
  fillBreeds();
  $('#pf').addEventListener('input', e => {
    if (e.target.name === 'Type') fillBreeds();   // the breed list depends on the species
    touched = true;
    applied = [];   // the listing is no longer the one the before/after line compared
    scheduleRender();
    changeListeners.forEach(fn => fn({fresh: false}));
  });
  settleNumberFields($('#pf'));
  $('#examples').innerHTML = EXAMPLES.map((ex, i) => `<button type="button" class="ghost small" data-example="${i}">${esc(ex.label)}</button>`).join('');
  $('#examples').addEventListener('click', e => {
    const button = e.target.closest('[data-example]');
    if (button) loadExample(EXAMPLES[button.dataset.example]);
  });
  card.addEventListener('click', e => {
    const apply = e.target.closest('[data-apply]');
    if (e.target.closest('#copy-btn')) copyDescription();
    if (apply) applyEdit(apply.dataset.apply);
    if (e.target.closest('#undo-edit')) undoEdit();
  });
  addEventListener('scroll', updateDock, {passive: true});
  addEventListener('resize', updateDock);
  onTabShown(updateDock);
  $('#risk-dock').addEventListener('click', showEstimate);
  $('#see-estimate').addEventListener('click', showEstimate);
  render();
}
