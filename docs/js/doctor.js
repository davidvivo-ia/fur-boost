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
  'photos', 'videos', 'rescuer_listings'];

/** True when the description already has one of the words the model looks for (model_meta.json, `kw`). */
const mentions = (listing, keyword) => new RegExp(model.meta.kw[keyword]).test(listing.desc.toLowerCase());

/**
 * Edits the listing's author can make. `apply` returns the edited listing, or false when the edit does not apply.
 * They are scored by the model and shown as things to try, never as promises (see the note in the result card).
 * An edit to the description also has a `sentence` for the text to copy: a plain statement when the form already
 * holds the fact, otherwise a prompt in square brackets, because only the rescuer knows the answer.
 */
const EDITS = [
  {label: 'Add photos (to 5)', apply: p => p.photos < 5 && {...p, photos: 5}},
  {label: 'Add a short video', apply: p => p.videos < 1 && {...p, videos: 1}},
  {label: 'Write 80+ words: personality, habits, health', apply: p => p.desc.trim().split(/\s+/).filter(Boolean).length < 80 && {...p, desc_words: 80},
    sentence: () => '[Add a few sentences about personality, habits and health.]'},
  {label: 'Give the pet a name', apply: p => !p.has_name && {...p, has_name: 1}},
  {label: 'Mention litter / toilet training', apply: p => !mentions(p, 'kw_train') && {...p, kw_train: 1},
    sentence: () => '[Litter trained? Say so here.]'},
  {label: 'Mention vaccination in the description', apply: p => !mentions(p, 'kw_vacc') && {...p, kw_vacc: 1},
    sentence: p => (p.vacc_yes ? 'Vaccinated.' : '[Vaccinated? Say so here.]')},
  {label: 'Say whether the pet is good with children', apply: p => !mentions(p, 'kw_kids') && {...p, kw_kids: 1},
    sentence: () => '[Good with children? Say so here.]'},
  {label: 'Deworm and say so', apply: p => !p.deworm_yes && {...p, deworm_yes: 1}},
];

/**
 * Fields shown on first view, in this order; the rest sit in "More details (optional)" and keep their starting values.
 * The rescuer's listing count and the three care ticks are here because a wrong default moved the estimate the most.
 */
const ESSENTIAL_FIELDS = ['Type', 'name', 'Age', 'photos', 'Fee', 'rescuer_listings'];
const CARE_FIELDS = ['vacc_yes', 'deworm_yes', 'steril_yes'];
const MAX_LENGTH = {name: 60, desc: 5000};   // characters; longer text is cut when typed, pasted or read from storage

/** The words of this screen for a part of the listing the model names differently. */
const PART_LABELS = {'Listings by this shelter': 'How many pets you have listed on the site'};

const COPY_LINE = 34;      // characters that fit on one line of the copy box on a 360px screen
const RENDER_DELAY = 80;   // ms without typing before the result is redrawn
const ANNOUNCE_GAP = 1000; // ms at least between two announcements of the estimate to a screen reader
const EMPTY_STATE = 'Type a listing or pick an example to see the chance of a long wait, the edits to try and a description to copy.';

/** One-click examples, all made up, so a first-time visitor sees the tool react without typing. */
const EXAMPLES = [
  {label: 'Senior dog, thin listing', fields: {Type: 1, name: '', Age: 96, Breed1: 307, Gender: 1, Color1: 2, MaturitySize: 3, FurLength: 1,
    Health: 1, vacc_yes: 0, deworm_yes: 0, steril_yes: 0, Quantity: 1, Fee: 0, State: 41326, photos: 1, videos: 0, rescuer_listings: 2,
    desc: 'Old dog. Owner moved away. Need a home urgently.'}},
  {label: 'Adult cat, some gaps', fields: {Type: 2, name: 'Tompok', Age: 30, Breed1: 266, Gender: 2, Color1: 1, MaturitySize: 2, FurLength: 1,
    Health: 1, vacc_yes: 0, deworm_yes: 1, steril_yes: 1, Quantity: 1, Fee: 0, State: 41401, photos: 2, videos: 0, rescuer_listings: 6,
    desc: 'Tompok was rescued from a car park two years ago. She is shy at first but warms up after a few days. Spayed and dewormed.'}},
  {label: 'Kitten, complete listing', fields: {Type: 2, name: 'Mochi', Age: 3, Breed1: 266, Gender: 2, Color1: 5, MaturitySize: 1, FurLength: 1,
    Health: 1, vacc_yes: 1, deworm_yes: 1, steril_yes: 0, Quantity: 1, Fee: 0, State: 41326, photos: 5, videos: 1, rescuer_listings: 12,
    desc: 'Mochi is a three-month-old kitten who was found with her two sisters behind a kopitiam. She is playful, curious and very manja: ' +
      'she follows people from room to room and falls asleep on any lap she can find. She is litter trained, eats dry and wet food, ' +
      'and gets along with other cats and gentle children. Vaccinated and dewormed; the adopter agrees to spay her at six months. ' +
      'Indoor home only. Come and meet her any weekend in Petaling Jaya, we are happy to answer every question.'}},
];

let model, averageRisk, cover = null;   // cover: {risk, name} of the starred cover photo, set by the photo picker
let touched = false;                    // true once something was typed, an example chosen or a saved animal reopened
let renderTimer = 0, announceTimer = 0, announcedAt = 0;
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
 * Writes a listing into the form and redraws the result at once.
 * @param {object} fields values by field name; names the form does not have are ignored
 * @param {{risk: number, name: string} | null} [coverPhoto] the cover photo the estimate reads, null for none
 */
export function fillForm(fields, coverPhoto = null) {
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
  render();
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
  const listings = document.createElement('div'), care = document.createElement('div');
  form.setAttribute('aria-label', 'Listing to check');
  for (const [name, length] of Object.entries(MAX_LENGTH)) form.elements[name].maxLength = length;
  essentials.innerHTML = '<legend>The essentials</legend>';
  more.id = 'more-details';
  more.innerHTML = `<summary>More details (optional)</summary>
    <p class="note">Breed, colour, size, health, state and more. Until you change one, the estimate uses the starting value shown here.</p>`;
  labelOf('Fee').firstChild.textContent = 'Adoption fee (RM) ';
  labelOf('rescuer_listings').firstChild.textContent = 'How many pets you have listed on the site, counting this one ';
  listings.className = 'field';
  listings.innerHTML = '<p class="note" id="listings-hint">Count every pet you have ever listed there, adopted or not. A first listing is 1.</p>';
  form.elements.rescuer_listings.setAttribute('aria-describedby', 'listings-hint');
  listings.prepend(labelOf('rescuer_listings'));
  care.className = 'wide care';
  care.setAttribute('role', 'group');
  care.setAttribute('aria-label', 'Care already given');
  care.append(...CARE_FIELDS.map(labelOf));
  essentials.append(...ESSENTIAL_FIELDS.map(name => (name === 'rescuer_listings' ? listings : labelOf(name))), care, labelOf('desc'));
  const optional = $$('fieldset', form);
  $('legend', optional[1]).textContent = 'Health';
  $('legend', optional[2]).textContent = 'On the site';
  more.append(...optional);
  form.append(essentials, more);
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
  $('#risk-dock').innerHTML = '<span>Fill in the form to see the estimate</span>';
}

function render() {
  clearTimeout(renderTimer);
  $('#doc-out .result-foot').hidden = !touched;   // nothing to save yet
  if (!touched) {
    renderEmpty();
    updateLayout();
    return;
  }
  const listing = readForm();
  const wait = model.curve(listing);
  const risk = model.risk(listing), withoutCover = model.risk({...listing, photo_score: NO_PHOTO});
  const tips = EDITS.map(edit => ({...edit, edited: edit.apply(listing)})).filter(tip => tip.edited)
    .map(tip => ({...tip, drop: risk - model.risk(tip.edited)})).filter(tip => tip.drop > 0.002).sort((a, b) => b.drop - a.drop);
  const pct = Math.round(risk * 100), biggest = tips.length ? tips[0].drop : 1;
  const hasText = !!listing.desc.trim(), coverPts = Math.round((risk - withoutCover) * 100);
  const coverTag = !cover ? 'no cover photo yet'
    : `the cover photo (${coverPts ? `${coverPts > 0 ? '+' : '−'}${Math.abs(coverPts)} ${Math.abs(coverPts) === 1 ? 'point' : 'points'}` : 'no change'})`;

  $('#doc-body').innerHTML = `
    <div class="result-head"><span class="eyebrow">Chance of waiting 100+ days</span>${chip(risk)}</div>
    <div class="risk-row"><div class="risk">${pct}%</div><span class="risk-pet">${portrait({name: listing.name || 'this pet', Type: listing.Type, Color1: listing.Color1})}</span></div>
    <div class="meter" role="img" aria-label="${pct}% for this listing, ${averageRisk}% for the average listing"><i style="width:${risk * 100}%"></i><span class="ref" style="left:${averageRisk}%"></span></div>
    <div class="meter-key"><span style="left:${averageRisk}%">average listing ${averageRisk}%</span></div>
    <div class="curve" role="group" aria-label="Waiting curve for this listing">
      ${[[wait.week, 'home by day 7'], [wait.month, 'home by day 30'], [wait.by90, 'home by day 90']].map(([p, label]) => `<div><b>${Math.round(p * 100)}%</b><span>${label}</span></div>`).join('')}
      <div class="days"><b>${Math.round(wait.days)}</b><span>days expected, counted up to day 100</span></div>
    </div>
    <p class="reads">The estimate reads <span class="tag m">the form</span> <span class="tag${hasText ? ' m' : ''}">${hasText ? 'the description' : 'no description yet'}</span> <span class="tag${cover ? ' m' : ''}">${coverTag}</span></p>
    ${risk > 0.4 ? '<p>This pet is a good candidate for <a href="#sponsor" data-go="sponsor"><b>Sponsor a Long-Stayer</b></a>.</p>' : ''}
    <p class="note gloss">Points are percentage points: 70% to 65% is 5 points.</p>
    ${explanation(listing)}
    <h3>Edits to try</h3>
    ${tips.length ? `<div class="rows">${tips.map(tip => `<div class="row"><span>${esc(tip.label)}</span><div class="meter"><i style="width:${Math.max(4, tip.drop / biggest * 100)}%"></i></div><span class="val">−${points(tip.drop)}</span></div>`).join('')}</div>` : '<p>No edit moves the estimate. The profile is already complete.</p>'}
    <details class="why"><summary>Why "try" and not "do"?</summary><p class="note">Bars are the model's estimate of the drop in risk. In the data, shelters that post more photos are also better at adoption overall; within the same shelter the effect is much smaller. So an edit is something to try, not a promise. Your shelter list below keeps your own record of who was adopted.</p></details>
    ${copyBlock(listing, tips)}`;

  $('#risk-dock').innerHTML = `<b>${pct}%</b><span>${riskLevel(risk)} risk of a long wait<br>Show the edits to try</span>`;
  announce(`${pct}% chance of waiting 100+ days, ${riskLevel(risk).toLowerCase()} risk.${tips.length ? ` Top edit to try: ${tips[0].label}.` : ''}`);
  updateLayout();
}

const MIN_CARD_HEIGHT = 300;   // px; below this the card would show its buttons and nothing else
const CARD_GAP = 16;           // px kept free under the card

/**
 * On a wide screen the result card stays beside the form. It is as tall as the room between its top edge and the
 * bottom of the window, so its save button is in view wherever the page is scrolled; the details scroll above it.
 */
function fitResultCard() {
  const card = $('#doc-out'), beside = getComputedStyle(card).position === 'sticky';
  card.style.maxHeight = beside ? `${Math.max(MIN_CARD_HEIGHT, innerHeight - card.getBoundingClientRect().top - CARD_GAP)}px` : '';
}

function updateLayout() {
  if (currentTab() === 'doctor') fitResultCard();
  updateDock();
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
  if (photo) touched = true;
  render();
  changeListeners.forEach(fn => fn({fresh: false}));
}

export const getCover = () => cover;

/**
 * @param {object} riskModel from model.js
 * @param {number} baseRatePct share of all listings that wait 100+ days, in percent
 */
export function initDoctor(riskModel, baseRatePct) {
  model = riskModel;
  averageRisk = baseRatePct;
  const card = $('#doc-out');
  // The card is no longer a live region: read whole on every change it was far too long. One short line is announced instead.
  card.removeAttribute('aria-live');
  card.innerHTML = `<div class="result-body" id="doc-body"></div>
    <div class="result-foot"><div class="actions"><button class="act" id="save-listing" type="button">Save to my shelter list</button></div>
    <p class="note" id="save-msg" role="status"></p></div>`;
  card.insertAdjacentHTML('afterend', '<p id="doc-live" class="sr-only" role="status"></p>');
  $('#doctor h2 .pill').textContent = 'Free in this demo';
  $('#risk-dock').removeAttribute('aria-label');   // the label hid the estimate the button shows
  arrangeForm();
  fillBreeds();
  $('#pf').addEventListener('input', e => {
    if (e.target.name === 'Type') fillBreeds();   // the breed list depends on the species
    touched = true;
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
    if (e.target.closest('#copy-btn')) copyDescription();
  });
  addEventListener('scroll', updateLayout, {passive: true});
  addEventListener('resize', updateLayout);
  onTabShown(updateLayout);
  $('#risk-dock').addEventListener('click', () => {
    scrollTo({top: card.getBoundingClientRect().top + scrollY - $('header').offsetHeight - 12});
  });
  render();
}
