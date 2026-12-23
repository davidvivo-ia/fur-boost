/**
 * Second Look: a Paw Quest mission where a volunteer goes through the photos of a long-stayer and says which one should lead.
 *
 * Why this mission: when the cover, the second and the third photo of the same animal are scored at once, the cover's score
 * predicts the wait better than the second photo's (3.9 points, se 1.3), and the second no better than the third
 * (notebook/fur-boost-cover-swap.ipynb). Only about one listing in three leads with the animal's best-scoring photo. So the
 * cheapest useful action is not a new photo but a better choice among the ones the listing already has.
 *
 * The photos are checked on the device by the same network as the photo picker, with two tests a script cannot pass by
 * clicking: at least two of them can be judged (not too dark, blurry or small), and they are different pictures that were
 * not handed in before on this device. The device cannot tell whether it is the right animal, so the paws still wait for
 * the shelter, like every other action.
 */
import {$, $$, ageText, esc, icon, store} from './dom.js';
import {resetControl} from './reset.js';
import {portrait} from './portrait.js';
import {coverAdvice, scorePhotos, samePicture, swapSource} from './photo.js';
import {addChecked} from './quest.js';

const PAWS = 40;
const KEPT = 12;            // embeddings of handed-in photos remembered on this device
const OFFERED = 4;          // animals a volunteer can choose between
const MAX_PHOTOS = 6;

let swap, pet = null, offered = [];

/** A remembered photo embedding: a list of numbers. */
const isEmbedding = value => Array.isArray(value) && value.length > 0 && value.every(Number.isFinite);

/**
 * The animals most at risk among those still waiting whose listing has at least two photos to choose from; the first is
 * proposed, and again whenever the animal on the card has gone home.
 * @param {object[]} waiting the animals still in the shelter
 */
export function setSecondLookPets(waiting) {
  const eligible = waiting.filter(p => p.photos >= 2).sort((a, b) => b.risk - a.risk);
  // Two dogs and two cats, so a volunteer who can only reach one kind of animal still has a mission.
  offered = [1, 2].flatMap(type => eligible.filter(p => p.Type === type).slice(0, OFFERED / 2)).sort((a, b) => b.risk - a.risk);
  const shown = $$('[data-second]', $('#second')).map(button => button.textContent).join();
  const changed = !offered.includes(pet) || shown !== offered.map(pickLabel).join();
  if (!offered.includes(pet)) pet = offered[0] ?? null;
  if (changed || !$('#second').innerHTML) render();   // an unchanged card keeps the result it is showing
}

const pickLabel = p => `${p.name} · ${p.Type === 1 ? 'dog' : 'cat'}`;

function render(result = '') {
  if (!swap) return;
  $('#second').innerHTML = pet ? mission(result)
    : `<h3>Second Look</h3><p class="empty">No animal still waiting has two photos to choose from, so there is no photo mission this week. ${resetControl()} to bring the demo animals back.</p>`;
  if (!pet) return;
  $('#second-in').addEventListener('change', e => check([...e.target.files]));
  for (const button of $$('[data-second]', $('#second'))) button.onclick = () => { pet = offered[+button.dataset.second]; render(); };
}

function mission(result) {
  const measured = swap.long_stay_score, three = measured.three_plus;
  return `<div class="second-head">${portrait(pet, 'banner')}
    <div><span class="eyebrow">Mission of the week · +${PAWS} paws</span><h3>Second Look: choose ${esc(pet.name)}'s cover photo</h3>
    <p>${esc(pet.name)} is a ${pet.Type === 1 ? 'dog' : 'cat'} of ${ageText(pet.Age)} with a <b>${Math.round(pet.risk * 100)}%</b> chance of waiting more than 100 days, and a listing with ${pet.photos} photos.
    On real listings the cover counts about ${Math.round(three.cover.points / three.second.points)} times as much as the second photo, and only ${Math.round(100 * measured.cover_is_own_best_share)}% lead with the animal's best-scoring one.</p>
    <div class="second-pick" role="group" aria-label="Animals most at risk with photos to choose from">${offered.map((p, i) =>
      `<button class="ghost${p === pet ? ' on' : ''}" data-second="${i}" aria-pressed="${p === pet}">${esc(pickLabel(p))}</button>`).join('')}</div></div></div>
    <label class="drop" for="second-in"><input type="file" id="second-in" accept="image/*" multiple><b>${icon('camera')} Add ${esc(pet.name)}'s photos, current cover first</b><span>2 to ${MAX_PHOTOS} photos. They are checked on this device and never uploaded.</span></label>
    <p class="note second-tip">A new shot counts too. Any phone and any backdrop will do: in a test with 680 people the background of a shelter dog's photo did not change who clicked (Lamb and others, PLOS ONE 2021); what counts is the animal, close and well lit.</p>
    <div id="second-out" role="status">${result}</div>`;
}

async function check(files) {
  files = files.filter(f => f.type.startsWith('image/')).slice(0, MAX_PHOTOS);
  if (!files.length) return;
  $('#second-out').innerHTML = '<p><span class="spinner" aria-hidden="true"></span> Checking on your device…</p>';
  let photos;
  try { photos = await scorePhotos(files); }
  catch (error) { console.error(error); return render('<p>Could not read these photos on this device. Try smaller JPEG or PNG files.</p>'); }
  const seen = store.list('fb_second', isEmbedding), judged = photos.filter(p => !p.warnings.length);
  // Different pictures only: a photo that repeats an earlier one in the same batch gives no choice.
  const distinct = judged.filter((p, i) => !judged.slice(0, i).some(q => samePicture(q.embedding, p.embedding)));
  const rejected = photos.find(p => p.warnings.length);
  const tests = [
    ['At least two photos can be judged', judged.length >= 2, !rejected ? 'one photo gives nothing to choose from' : `${esc(rejected.name)} is ${rejected.warnings.join('; ')}`],
    ['They are different pictures, not handed in before', distinct.length >= 2 && !judged.some(p => seen.some(old => samePicture(old, p.embedding))),
      distinct.length < 2 ? 'these are almost the same picture' : 'almost the same picture as one handed in before'],
  ];
  const failed = tests.findIndex(([, passed]) => !passed), passed = failed < 0;
  const list = `<ul class="second-tests">${tests.map(([label, good, why], i) => failed >= 0 && i > failed ? `<li class="skip">${label}</li>` :
    `<li class="${good ? 'yes' : 'no'}">${icon(good ? 'check' : 'alert')} ${label}${good ? '' : `: ${why}`}</li>`).join('')}</ul>`;
  if (!passed) {
    return render(`<div class="second-result"><img src="${photos[0].image.src}" alt="${esc(photos[0].name)}"><div>${list}
      <p>Not counted. ${failed ? 'Hand in different shots.' : 'Add shots with the face visible, good light and the animal filling the frame.'}</p></div></div>`);
  }
  const {lead, current, points, clear} = coverAdvice(photos);
  const credited = addChecked(PAWS, `Second Look: +${PAWS} paws are waiting until the shelter confirms it is ${esc(pet.name)} and sets the cover.`);
  if (credited) store.set('fb_second', [...seen, ...judged.map(p => Array.from(p.embedding, v => +v.toFixed(3)))].slice(-KEPT));
  const verdict = !current ? `The current cover cannot be judged. Lead with <b>${esc(lead.name)}</b>.`
    : lead === current ? `The current cover is already ${esc(pet.name)}'s best-scoring photo. Keep it.`
    : !clear ? `<b>${esc(lead.name)}</b> and the current cover score almost the same. Either can lead.`
    : `Lead with <b>${esc(lead.name)}</b>: about <b>${points.toFixed(1)} points</b> off ${esc(pet.name)}'s chance of a 100-day wait, at no cost.`;
  render(`<div class="second-result"><img src="${lead.image.src}" alt="${esc(lead.name)}"><div>${list}
    <p>${verdict} ${credited ? 'Sent to the shelter for a last look.' : 'Not counted: the daily limit is reached.'}</p>
    <p class="note">${swapSource()}</p></div></div>`);
}

/** @param {object} coverSwap model/cover_swap.json: what the cover slot is worth, measured on the listings */
export function initSecondLook(coverSwap) { swap = coverSwap; }
