/**
 * Sponsor a Long-Stayer: a demo shelter ranked by the model, with a sandbox checkout, receipts and a public ledger.
 * The animals are synthetic and no real money moves; gifts are kept in this browser's storage.
 */
import {$, $$, ageText, chip, esc, fmt, icon, riskLevel, stat, store} from './dom.js';
import {BREEDS} from './doctor.js';
import {portrait} from './portrait.js';

const NAMES = ['Mochi', 'Bobby', 'Coco', 'Lucky', 'Oreo', 'Milo', 'Kiki', 'Snowy', 'Brownie', 'Tiger', 'Lily', 'Max', 'Putih', 'Comel',
  'Ginger', 'Rocky', 'Bella', 'Tompok', 'Luna', 'Bujang', 'Choco', 'Leo', 'Mimi', 'Sandy'];
const CARE_PER_DAY = 8;     // RM per shelter day
const EXTRA_DAYS = 60;      // extra days in care a long-stayer costs (both are editable in the Impact tab)
const SHOWN = 8;            // animals with a sponsor card
const FLAG_ABOVE = 0.4;     // risk above which an animal is flagged for a boost

let pets = [];
const listeners = [];

/** Calls `fn(pets)` whenever the shelter is ranked or a gift changes the totals. */
export const onShelterChange = fn => listeners.push(fn);

/** A linear congruential generator, seeded so every visitor sees the same demo shelter. */
function seededRandom(seed) {
  let s = seed;
  return () => (s = (s * 1664525 + 1013904223) % 4294967296) / 4294967296;
}

function makeShelter(model, goodCover) {
  const r = seededRandom(7), pick = list => list[Math.floor(r() * list.length)];
  const made = NAMES.map(name => {
    const Type = r() < 0.55 ? 1 : 2;
    const breed = BREEDS[Type][r() < 0.7 ? 0 : 1 + Math.floor(r() * (BREEDS[Type].length - 1))][0];
    return {
      name, Type, Age: pick([2, 3, 6, 12, 24, 36, 60, 96]), Breed1: breed, Gender: 1 + Math.floor(r() * 2), Color1: 1 + Math.floor(r() * 7),
      MaturitySize: 1 + Math.floor(r() * 3), FurLength: 1 + Math.floor(r() * 2), Health: r() < 0.9 ? 1 : 2, Quantity: 1, Fee: r() < 0.8 ? 0 : 150,
      State: r() < 0.6 ? 41326 : 41401, vacc_yes: +(r() < 0.5), deworm_yes: +(r() < 0.5), steril_yes: +(r() < 0.3), photos: Math.floor(r() * 6),
      videos: 0, desc_words: Math.floor(r() * 120), has_name: 1, rescuer_listings: 12,
      text_score: model.meta.text_score_mean,   // demo animals have no text or photo, so the text score is the average one
    };
  });
  for (const pet of made) {
    pet.risk = model.risk(pet); pet.need = model.needRisk(pet); pet.days = model.curve(pet).days;
    // What a better cover could take off the estimate: the same listing read with a cover as good as the best tenth of real covers.
    pet.room = Math.max(0, pet.risk - model.risk({...pet, photo_score: goodCover}));
  }
  return made.sort((a, b) => b.risk - a.risk);
}

/**
 * The goal is priced from the animal, not from how its listing is written: need x expected extra days in care x daily cost,
 * rounded to RM 10. `need` ignores photos, description and name, so a worse listing can never ask for more money.
 */
export const goalOf = pet => Math.max(30, Math.round(pet.need * EXTRA_DAYS * CARE_PER_DAY / 10) * 10);

/** Money still unused when a pet goes home moves to the animal with the highest risk that is not fully funded yet. */
function rollOver(pet) {
  const funded = store.get('fb_fund', {}), ledger = store.get('fb_ledger', []), gone = store.get('fb_home', []);
  const amount = funded[pet.name] || 0, next = pets.find(p => p !== pet && !gone.includes(p.name) && (funded[p.name] || 0) < goalOf(p));
  gone.push(pet.name); store.set('fb_home', gone);
  if (amount && next) {
    funded[next.name] = (funded[next.name] || 0) + amount; delete funded[pet.name];
    ledger.push({id: `FB-R${Date.now().toString(36).toUpperCase().slice(-5)}`, pet: next.name, amount, method: `Moved from ${pet.name}, who went home`, t: Date.now()});
    store.set('fb_fund', funded); store.set('fb_ledger', ledger);
  }
  render();
}
const boostsFor = (goal, pet) => ['new cover photo', pet?.Fee > 0 && 'adoption fee covered', goal >= 120 && 'featured week', goal >= 200 && 'vet check'].filter(Boolean);

// A gift is asked for as one whole thing the animal gets, never as a bare amount: in a study with 8,673 people a whole
// monthly unit raised 57% more than asking for cash, and a small daily unit raised less (Epperson, reported by the
// Chronicle of Philanthropy). Example prices; each shelter sets its own.
const UNITS = [[10, 'A deworming dose'], [20, 'A week of food'], [50, 'A vaccination']];
const FINISH_UNDER = 50;   // a goal this close gets a one-tap "finish it" unit

function render() {
  const funded = store.get('fb_fund', {}), ledger = store.get('fb_ledger', []);
  const expected = pets.reduce((sum, p) => sum + p.risk, 0), raised = ledger.reduce((sum, gift) => sum + gift.amount, 0);
  $('#sp-stats').innerHTML = stat(pets.length, 'animals in the shelter') + stat(expected.toFixed(1), 'expected to wait 100+ days') +
    stat(pets.filter(p => p.risk > FLAG_ABOVE).length, 'flagged for a boost') + stat(`RM ${fmt(raised)}`, 'raised so far', 'sandbox, no real money');
  const gone = store.get('fb_home', []), waiting = pets.filter(p => !gone.includes(p.name));
  $('#sp-list').innerHTML = waiting.slice(0, SHOWN).map(pet => {
    const i = pets.indexOf(pet), got = funded[pet.name] || 0, goal = goalOf(pet), done = got >= goal;
    return `<article class="card pet">${portrait(pet, 'banner')}
      <div class="pet-head"><div><b>${pet.name}</b><small>${pet.Type === 1 ? 'Dog' : 'Cat'} · ${ageText(pet.Age)} · about ${Math.round(pet.days)} days expected</small></div>${chip(pet.risk, `${Math.round(pet.risk * 100)}% · ${riskLevel(pet.risk)}`)}</div>
      <p class="room">${icon('camera')} A better cover photo could take up to <b>${Math.round(pet.room * 100)} points</b> off this estimate.</p>
      <div class="tags" aria-label="The goal covers extra care and">${boostsFor(goal, pet).map(b => `<span>${b}</span>`).join('')}<span>extra care</span></div>
      <div><div class="goal"><span><b>RM ${fmt(got)}</b> raised</span><span>goal RM ${fmt(goal)}</span></div>
      <div class="meter" role="img" aria-label="RM ${got} of RM ${goal} raised"><i style="width:${Math.min(100, got / goal * 100)}%"></i></div></div>
      ${got && !done && goal - got <= FINISH_UNDER ? `<p class="finish">${icon('check')} <b>RM ${goal - got}</b> completes ${pet.name}'s goal.</p>` : ''}
      <button class="act" data-pet="${i}" ${done ? 'disabled' : ''}>${done ? `${icon('check')} Fully funded` : `Sponsor ${pet.name}`}</button>
      ${got ? `<button class="ghost" data-home="${i}">${pet.name} went home early</button>` : ''}</article>`;
  }).join('');
  $('#sp-ledger').innerHTML = !ledger.length ? '' : `<h3>Transparent ledger</h3><table class="stack">
    <tr><th>Receipt</th><th>Pet</th><th class="num">Amount</th><th>Method</th><th>Goes to</th></tr>
    ${ledger.slice(-6).reverse().map(gift => `<tr><td>${esc(gift.id)}</td><td>${esc(gift.pet)}</td><td class="num">RM ${fmt(gift.amount)}</td><td>${esc(gift.method)}</td><td>Shelter account (simulated)</td></tr>`).join('')}</table>`;
  listeners.forEach(fn => fn(pets));
}

/** Sandbox checkout in a modal dialog: focus is trapped inside, Escape closes, focus returns to the opener. */
function openCheckout(pet) {
  const goal = goalOf(pet), left = goal - (store.get('fb_fund', {})[pet.name] || 0);
  const modal = $('#modal'), opener = document.activeElement;
  modal.classList.add('on');
  modal.innerHTML = `<div class="card dialog" role="dialog" aria-modal="true" aria-labelledby="pay-title">
    <h3 id="pay-title">Sponsor ${pet.name}</h3>
    <p>${pet.name} has a <b>${Math.round(pet.risk * 100)}%</b> chance of waiting more than 100 days. RM ${left} is still needed for a ${boostsFor(goal, pet).join(' + ')} and extra care.</p>
    <div class="amounts units">${UNITS.map(([a, unit]) => `<button class="amt${a === 20 ? ' on' : ''}" data-amount="${a}"><b>${unit}</b><small>RM ${a}</small></button>`).join('')}
      ${left <= FINISH_UNDER && !UNITS.some(([a]) => a === left) ? `<button class="amt finish" data-amount="${left}"><b>Finish ${pet.name}'s goal</b><small>RM ${left}</small></button>` : ''}</div>
    <details class="other"><summary>Give another amount</summary><input id="amt-custom" type="number" min="1" max="1000" placeholder="RM" aria-label="Other amount in RM"></details>
    <p class="note">Example prices: each shelter sets what a unit costs.</p>
    <label>Pay with <select id="pay-m"><option>DuitNow QR</option><option>FPX online banking</option><option>Card</option></select></label>
    <p class="note">If ${pet.name} goes home before the money is used, what is left moves to the next longest-waiting animal of the same shelter, and the ledger shows it.</p>
    <p class="note">${icon('lock')} Sandbox checkout: no real money moves. In production the payment goes straight to the shelter's own account; Fur Boost never holds funds.</p>
    <p id="pay-err" role="alert"></p>
    <div class="actions"><button class="act" id="pay-go">Pay (sandbox)</button><button class="ghost" id="pay-x">Cancel</button></div></div>`;

  let amount = 20;
  const presets = $$('.amt', modal), clearPresets = () => presets.forEach(b => b.classList.remove('on'));
  for (const button of presets) {
    button.onclick = () => { clearPresets(); button.classList.add('on'); amount = +button.dataset.amount; $('#amt-custom').value = ''; };
  }
  $('#amt-custom').oninput = e => { clearPresets(); amount = +e.target.value; };

  const close = () => {
    modal.classList.remove('on'); modal.innerHTML = '';
    document.removeEventListener('keydown', onKey);
    if (opener?.isConnected) opener.focus();
  };
  const onKey = e => {
    if (e.key === 'Escape') return close();
    if (e.key !== 'Tab') return;
    const focusable = $$('button, input, select', modal), first = focusable[0], last = focusable.at(-1);
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  };
  document.addEventListener('keydown', onKey);
  $('.amt.on', modal).focus();
  $('#pay-x').onclick = close;
  modal.onclick = e => { if (e.target === modal) close(); };

  $('#pay-go').onclick = () => {
    if (!(amount >= 1 && amount <= 1000) || amount !== Math.round(amount)) {
      $('#pay-err').textContent = 'Enter a whole amount between RM 1 and RM 1,000.';
      return;
    }
    const funded = store.get('fb_fund', {}), ledger = store.get('fb_ledger', []);
    funded[pet.name] = (funded[pet.name] || 0) + amount;
    const id = `FB-${Date.now().toString(36).toUpperCase().slice(-6)}`;
    ledger.push({id, pet: pet.name, amount, method: $('#pay-m').value, t: Date.now()});
    store.set('fb_fund', funded); store.set('fb_ledger', ledger);
    $('.dialog', modal).innerHTML = `<h3>Thank you!</h3><p>Receipt <b>${id}</b>: RM ${amount} for ${pet.name} (sandbox, no real charge).</p>
      <p>${funded[pet.name] >= goal ? `${pet.name} is now fully funded.` : `RM ${goal - funded[pet.name]} to go for ${pet.name}.`}</p>
      <p class="note">This sandbox issues no tax receipt. In Malaysia a cash gift is deductible, up to 10% of the donor's aggregate income, only when the shelter that receives it is approved by LHDN under subsection 44(6) and issues an official receipt.</p>
      <p class="note">Share it: “I just sponsored ${pet.name}, a ${pet.Type === 1 ? 'dog' : 'cat'} who needs a little extra help to find a home. Join me on Fur Boost.”</p>
      <div class="actions"><button class="act" id="pay-x">Done</button></div>`;
    $('#pay-x').onclick = close;
    $('#pay-x').focus();
    render();
  };
}

/** @param {number} goodCover photo score of the best tenth of real covers (model/photo_risk.json) */
export function initSponsor(model, goodCover) {
  pets = makeShelter(model, goodCover);
  $('#sp-list').addEventListener('click', e => {
    const button = e.target.closest('[data-pet]'), home = e.target.closest('[data-home]');
    if (button) openCheckout(pets[button.dataset.pet]);
    if (home) rollOver(pets[home.dataset.home]);
  });
  render();
}
