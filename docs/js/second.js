/**
 * Second Look: a Paw Quest mission where a volunteer retakes the cover photo of a long-stayer.
 *
 * Why this mission: on the listings whose real page views are known, more views do not go with a shorter wait once the
 * animal is held fixed, and a better-looking cover does (train/traffic.py). So the action worth paying for is a better photo.
 *
 * The photo is checked on the device by the same network as the photo picker, with three tests a script cannot pass by
 * clicking: the photo can be judged (not too dark, blurry or small), it is not a picture already handed in on this device,
 * and it lowers the model's estimate for that animal. The device cannot tell whether it is the right animal, so the paws
 * still wait for the shelter, like every other action.
 */
import {$, $$, ageText, esc, icon, store} from './dom.js';
import {portrait} from './portrait.js';
import {scorePhotos, samePicture} from './photo.js';
import {addChecked} from './quest.js';

const PAWS = 40;
const KEPT = 12;            // embeddings of handed-in photos remembered on this device

const OFFERED = 4;          // animals a volunteer can choose between

let model, pet, offered = [];

/** The animals with the most to gain from a new cover among those still waiting (see sponsor.js: pet.room); the first is proposed. */
export function setSecondLookPets(pets) {
  const gone = store.get('fb_home', []);
  const byRoom = pets.filter(p => !gone.includes(p.name)).sort((a, b) => b.room - a.room);
  // Two dogs and two cats, so a volunteer who can only reach one kind of animal still has a mission.
  offered = [1, 2].flatMap(type => byRoom.filter(p => p.Type === type).slice(0, OFFERED / 2)).sort((a, b) => b.room - a.room);
  if (offered.length && !offered.includes(pet)) { pet = offered[0]; render(); }
}

function render(result = '') {
  if (!pet || !$('#second')) return;
  $('#second').innerHTML = `<div class="second-head">${portrait(pet, 'banner')}
    <div><span class="eyebrow">Mission of the week · +${PAWS} paws</span><h3>Second Look: retake ${esc(pet.name)}'s cover photo</h3>
    <p>${esc(pet.name)} is a ${pet.Type === 1 ? 'dog' : 'cat'} of ${ageText(pet.Age)} with a <b>${Math.round(pet.risk * 100)}%</b> chance of waiting more than 100 days.
    A better cover could take up to <b>${Math.round(pet.room * 100)} points</b> off that estimate${pet === offered[0] ? ', more than for any other animal in this shelter' : ''}.</p>
    <div class="second-pick" role="group" aria-label="Animals with the most to gain from a new cover">${offered.map((p, i) =>
      `<button class="ghost${p === pet ? ' on' : ''}" data-second="${i}" aria-pressed="${p === pet}">${esc(p.name)} · ${p.Type === 1 ? 'dog' : 'cat'}</button>`).join('')}</div></div></div>
    <label class="drop" for="second-in"><input type="file" id="second-in" accept="image/*"><b>${icon('camera')} Add your new photo of ${esc(pet.name)}</b><span>It is checked on this device and never uploaded.</span></label>
    <p class="note second-tip">Any phone and any backdrop will do. In a test with 680 people the background of a shelter dog's photo did not change who clicked (Lamb and others, PLOS ONE 2021); what counts is the animal, close and well lit.</p>
    <div id="second-out" role="status">${result}</div>`;
  $('#second-in').addEventListener('change', e => check(e.target.files[0]));
  for (const button of $$('[data-second]', $('#second'))) button.onclick = () => { pet = offered[+button.dataset.second]; render(); };
}

async function check(file) {
  if (!file || !file.type.startsWith('image/')) return;
  $('#second-out').innerHTML = '<p><span class="spinner" aria-hidden="true"></span> Checking on your device…</p>';
  let photo;
  try { [photo] = await scorePhotos([file]); }
  catch (error) { console.error(error); return render('<p>Could not read this photo on this device. Try a smaller JPEG or PNG file.</p>'); }
  const seen = store.get('fb_second', []), withPhoto = model.risk({...pet, photo_score: photo.risk});
  const tests = [
    ['The photo can be judged', !photo.warnings.length, photo.warnings.join('; ')],
    ['It is not a picture already handed in', !seen.some(old => samePicture(old, photo.embedding)), 'almost the same picture as one handed in before'],
    [`It lowers the estimate for ${esc(pet.name)}`, withPhoto < pet.risk, `${Math.round(pet.risk * 100)}% now, ${Math.round(withPhoto * 100)}% with this cover`],
  ];
  const failed = tests.findIndex(([, passed]) => !passed), passed = failed < 0;
  const list = `<ul class="second-tests">${tests.map(([label, good, why], i) => failed >= 0 && i > failed ? `<li class="skip">${label}</li>` :
    `<li class="${good ? 'yes' : 'no'}">${icon(good ? 'check' : 'alert')} ${label}${good ? '' : `: ${esc(why)}`}</li>`).join('')}</ul>`;
  let credited = false;
  if (passed) {
    credited = addChecked(PAWS, `Second Look: +${PAWS} paws are waiting until the shelter confirms it is ${esc(pet.name)} and uses the photo.`);
    if (credited) store.set('fb_second', [...seen, Array.from(photo.embedding, v => +v.toFixed(3))].slice(-KEPT));
  }
  render(`<div class="second-result"><img src="${photo.image.src}" alt="${esc(photo.name)}"><div>${list}
    ${passed ? `<p><b>${Math.round(pet.risk * 100)}% → ${Math.round(withPhoto * 100)}%</b> with this photo as cover. ${credited ? 'Sent to the shelter for a last look.' : 'Not counted: the daily limit is reached.'}</p>`
             : `<p>Not counted. ${failed === 1 ? 'Hand in a different shot.' : 'Try another shot: face visible, good light, the animal filling the frame.'}</p>`}</div></div>`);
}

/** @param {object} appModel the risk model (model.js) */
export function initSecondLook(appModel) { model = appModel; }
