/**
 * Profile Doctor: a shelter types a listing and sees the long-stay risk update live, what moves the estimate,
 * and which edits to try. Nothing typed here leaves the page.
 */
import {portrait} from './portrait.js';
import {$, chip, esc, fieldNumber, icon, riskLevel, settleNumberFields, store} from './dom.js';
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

/**
 * Edits the listing's author can make. Each returns the edited listing, or false when the edit does not apply.
 * They are scored by the model and shown as things to try, never as promises (see the note in the result card).
 */
const EDITS = [
  ['Add photos (to 5)', p => p.photos < 5 && {...p, photos: 5}],
  ['Add a short video', p => p.videos < 1 && {...p, videos: 1}],
  ['Write 80+ words: personality, habits, health', p => p.desc.trim().split(/\s+/).filter(Boolean).length < 80 && {...p, desc_words: 80}],
  ['Give the pet a name', p => !p.has_name && {...p, has_name: 1}],
  ['Mention litter / toilet training', p => !/toilet|litter|potty|trained/i.test(p.desc) && {...p, kw_train: 1}],
  ['Deworm and say so', p => !p.deworm_yes && {...p, deworm_yes: 1}],
];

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
  listing.has_name = listing.name.trim() ? 1 : 0;
  listing.photo_score = cover ? cover.risk : NO_PHOTO;
  return listing;
}

function fillBreeds() {
  $('[name=Breed1]').innerHTML = BREEDS[$('[name=Type]').value].map(([code, name]) => `<option value="${code}">${name}</option>`).join('');
}

function loadExample({fields}) {
  const form = $('#pf');
  form.elements.Type.value = fields.Type;
  fillBreeds();
  for (const [name, value] of Object.entries(fields)) {
    const field = form.elements[name];
    if (field.type === 'checkbox') field.checked = !!value; else field.value = value;
  }
  render();
}

const points = delta => `${Math.abs(delta * 100).toFixed(1)} pts`;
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
    <div class="rows drivers">${shown.map(p => `<div class="row"><span>${p.label}</span>
      <div class="diverge ${p.delta > 0 ? 'up' : 'down'}" role="img" aria-label="${p.delta > 0 ? 'raises' : 'lowers'} the estimate by ${points(p.delta)}"><i style="width:${Math.max(3, Math.abs(p.delta) / scale * 50)}%"></i></div>
      <span class="val">${signed(p.delta)}</span></div>`).join('')}</div>
    <p class="note"><span class="key up"></span>raises the risk <span class="key down"></span>lowers it, compared with the typical ${species} listing
      (${Math.round(typicalRisk * 100)}%). Patterns in past listings, not causes.</p>`;
}

function render() {
  const listing = readForm();
  const edits = EDITS.map(([label, edit]) => [label, edit(listing)]).filter(([, edited]) => edited);
  const wait = model.curve(listing);
  const risk = model.risk(listing), withoutCover = model.risk({...listing, photo_score: NO_PHOTO});
  const tips = edits.map(([label, edited]) => [label, risk - model.risk(edited)]).filter(([, drop]) => drop > 0.002).sort((a, b) => b[1] - a[1]);
  const pct = Math.round(risk * 100), biggest = tips.length ? tips[0][1] : 1;
  const hasText = !!listing.desc.trim(), coverPts = Math.round((risk - withoutCover) * 100);
  const coverTag = !cover ? 'no cover photo yet'
    : `the cover photo (${coverPts ? `${coverPts > 0 ? '+' : '−'}${Math.abs(coverPts)} ${Math.abs(coverPts) === 1 ? 'pt' : 'pts'}` : 'no change'})`;

  $('#doc-out').innerHTML = `<div class="result-body">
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
    ${explanation(listing)}
    <h3>Edits to try</h3>
    ${tips.length ? `<div class="rows">${tips.map(([label, drop]) => `<div class="row"><span>${label}</span><div class="meter"><i style="width:${Math.max(4, drop / biggest * 100)}%"></i></div><span class="val">−${points(drop)}</span></div>`).join('')}</div>` : '<p>No edit moves the estimate. The profile is already complete.</p>'}
    <details class="why"><summary>Why "try" and not "do"?</summary><p class="note">Bars are the model's estimate of the drop in risk, in percentage points. In the data, shelters that post more photos are also better at adoption overall; within the same shelter the effect is much smaller. So Fur Boost can split your next listings into two groups and measure the real effect for you.</p></details></div>
    <div class="result-foot"><div class="actions"><button class="act" id="ab">Start an A/B test on my next 20 listings</button>
      <button class="ghost" id="save-listing" type="button">Save to my shelter list</button></div>
    <p class="note" id="ab-msg" role="status"></p></div>`;

  $('#ab').onclick = () => {
    store.set('fb_ab', {start: Date.now(), tips: tips.map(([label]) => label)});
    $('#ab-msg').innerHTML = `${icon('check')} Test plan saved on this device: even-numbered listings get the edits, odd ones stay as they are.`;
  };
  $('#risk-dock').innerHTML = `<b>${pct}%</b><span>${riskLevel(risk)} risk of a long wait<br>Show the edits to try</span>`;
  updateLayout();
}

const MIN_CARD_HEIGHT = 300;   // px; below this the card would show its buttons and nothing else
const CARD_GAP = 16;           // px kept free under the card

/**
 * On a wide screen the result card stays beside the form. It is as tall as the room between its top edge and the
 * bottom of the window, so its two buttons are in view wherever the page is scrolled; the details scroll above them.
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
 * screen when typing the description), so a dock repeats the live risk until the number is visible again.
 */
function updateDock() {
  const dock = $('#risk-dock'), number = $('#doc-out .risk');
  const headerBottom = $('header').getBoundingClientRect().bottom;
  const inView = box => box.top >= headerBottom - 4 && box.bottom <= innerHeight;
  const formBox = $('#pf').getBoundingClientRect();
  const editing = formBox.bottom > headerBottom && formBox.top < innerHeight;   // not while looking at the photo picker
  dock.classList.toggle('on', currentTab() === 'doctor' && editing && !!number && !inView(number.getBoundingClientRect()));
}

/** Called by the photo picker with the starred cover photo ({risk, name}) or null; the estimate is recomputed. */
export function setCover(photo) {
  cover = photo;
  render();
}

export const getCover = () => cover;

/**
 * @param {object} riskModel from model.js
 * @param {number} baseRatePct share of all listings that wait 100+ days, in percent
 */
export function initDoctor(riskModel, baseRatePct) {
  model = riskModel;
  averageRisk = baseRatePct;
  fillBreeds();
  $('#pf').addEventListener('input', e => {
    if (e.target.name === 'Type') fillBreeds();   // the breed list depends on the species
    render();
  });
  settleNumberFields($('#pf'));
  $('#examples').innerHTML = EXAMPLES.map((ex, i) => `<button type="button" class="ghost small" data-example="${i}">${esc(ex.label)}</button>`).join('');
  $('#examples').addEventListener('click', e => {
    const button = e.target.closest('[data-example]');
    if (button) loadExample(EXAMPLES[button.dataset.example]);
  });
  addEventListener('scroll', updateLayout, {passive: true});
  addEventListener('resize', updateLayout);
  onTabShown(updateLayout);
  $('#risk-dock').addEventListener('click', () => {
    scrollTo({top: $('#doc-out').getBoundingClientRect().top + scrollY - $('header').offsetHeight - 12});
  });
  render();
}
