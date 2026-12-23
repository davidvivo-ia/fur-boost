/**
 * Sponsor a Long-Stayer: a demo shelter ranked by the model, with a sandbox checkout, receipts and a public ledger.
 * The animals are synthetic and no real money moves; gifts are kept in this browser's storage.
 */
import {$, $$, ageText, chip, esc, fmt, icon, isAmount, isRecord, isText, riskLevel, stat, store} from './dom.js';
import {BREEDS} from './doctor.js';
import {portrait} from './portrait.js';
import {resetControl} from './reset.js';

const NAMES = ['Mochi', 'Bobby', 'Coco', 'Lucky', 'Oreo', 'Milo', 'Kiki', 'Snowy', 'Brownie', 'Tiger', 'Lily', 'Max', 'Putih', 'Comel',
  'Ginger', 'Rocky', 'Bella', 'Tompok', 'Luna', 'Bujang', 'Choco', 'Leo', 'Mimi', 'Sandy'];
const CARE_PER_DAY = 8;     // RM per shelter day
const EXTRA_DAYS = 60;      // extra days in care a long-stayer costs (both are editable in the Impact tab)
const SHOWN = 8;            // animals with a sponsor card
const FLAG_ABOVE = 0.4;     // risk above which an animal is flagged for a boost

let pets = [];
const listeners = [];

/** Calls `fn(waiting)` with the animals still in the shelter, riskiest first, whenever the shelter is ranked or changes. */
export const onShelterChange = fn => listeners.push(fn);

/** What this screen keeps in the browser, each read with a shape check so an old or damaged value cannot break the page. */
const saved = {
  funded: () => store.amounts('fb_fund'),
  pledges: () => store.amounts('fb_pledge'),
  gone: () => store.list('fb_home', isText),
  ledger: () => store.list('fb_ledger', row => isRecord(row) && isText(row.id) && isText(row.pet) && isText(row.method) && isAmount(row.amount)),
};

/** The animals that have not gone home, riskiest first. */
const waitingPets = () => { const gone = saved.gone(); return pets.filter(p => !gone.includes(p.name)); };

/** A linear congruential generator, seeded so every visitor sees the same demo shelter. */
function seededRandom(seed) {
  let s = seed;
  return () => (s = (s * 1664525 + 1013904223) % 4294967296) / 4294967296;
}

function makeShelter(model) {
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
  }
  return made.sort((a, b) => b.risk - a.risk);
}

/**
 * The goal is priced from the animal, not from how its listing is written: need x expected extra days in care x daily cost,
 * rounded to RM 10. `need` ignores photos, description and name, so a worse listing can never ask for more money.
 */
export const goalOf = pet => Math.max(30, Math.round(pet.need * EXTRA_DAYS * CARE_PER_DAY / 10) * 10);

/**
 * Money still unused when a pet goes home moves to the animal with the highest risk that is not fully funded yet.
 * The ledger row of the move is marked `moved`: it is the same money again, so it does not count as raised.
 */
function rollOver(pet) {
  const funded = saved.funded(), ledger = saved.ledger(), gone = saved.gone(), pledges = saved.pledges();
  if (gone.includes(pet.name)) return;
  if (pledges[pet.name]) {   // the pledge is charged now: the shelter receives the fee and the adopter pays nothing
    ledger.push({id: `FB-A${Date.now().toString(36).toUpperCase().slice(-5)}`, pet: pet.name, amount: pledges[pet.name], method: `Adoption fee, charged because ${pet.name} was adopted`, t: Date.now()});
    delete pledges[pet.name];
  }
  const amount = funded[pet.name] || 0, next = pets.find(p => p !== pet && !gone.includes(p.name) && (funded[p.name] || 0) < goalOf(p));
  gone.push(pet.name);
  if (amount && next) {
    funded[next.name] = (funded[next.name] || 0) + amount; delete funded[pet.name];
    ledger.push({id: `FB-R${Date.now().toString(36).toUpperCase().slice(-5)}`, pet: next.name, amount, method: `Moved from ${pet.name}, who went home`, moved: true, t: Date.now()});
  }
  store.set('fb_home', gone); store.set('fb_pledge', pledges); store.set('fb_fund', funded); store.set('fb_ledger', ledger);
  render();
  focusCard(next ? pets.indexOf(next) : -1);
}
const boostsFor = goal => ['cover photo check', goal >= 120 && 'featured week', goal >= 200 && 'vet check'].filter(Boolean);

// A gift is asked for as one whole thing the animal gets, never as a bare amount: in a study with 8,673 people a whole
// monthly unit raised 57% more than asking for cash, and a small daily unit raised less (Epperson, reported by the
// Chronicle of Philanthropy). Example prices; each shelter sets its own.
const UNITS = [[10, 'A deworming dose'], [20, 'A week of food'], [50, 'A vaccination']];
const FINISH_UNDER = 50;   // a goal this close gets a one-tap "finish it" unit

/** New money only: a pledge counts once it is charged, and a row that moves money between animals never does. */
const raisedIn = ledger => ledger.reduce((sum, row) => sum + (row.pledge || row.moved ? 0 : row.amount), 0);

function renderStats(waiting, ledger) {
  const home = pets.length - waiting.length, expected = waiting.reduce((sum, p) => sum + p.risk, 0);
  $('#sp-stats').innerHTML = stat(waiting.length, 'animals in the shelter', home ? `${home} went home` : '') + stat(expected.toFixed(1), 'expected to wait 100+ days') +
    stat(waiting.filter(p => p.risk > FLAG_ABOVE).length, 'flagged for a boost') + stat(`RM ${fmt(raisedIn(ledger))}`, 'raised so far', 'sandbox, no real money');
}

function petCard(pet, funded, pledges) {
  const i = pets.indexOf(pet), got = funded[pet.name] || 0, goal = goalOf(pet), done = got >= goal;
  return `<article class="card pet" data-card="${i}" tabindex="-1">${portrait(pet, 'banner')}
      <div class="pet-head"><div><b>${pet.name}</b><small>${pet.Type === 1 ? 'Dog' : 'Cat'} · ${ageText(pet.Age)} · about ${Math.round(pet.days)} days expected</small></div>${chip(pet.risk, `${Math.round(pet.risk * 100)}% · ${riskLevel(pet.risk)}`)}</div>
      <div class="tags" aria-label="The goal covers extra care and">${boostsFor(goal).map(b => `<span>${b}</span>`).join('')}<span>extra care</span></div>
      <div><div class="goal"><span><b>RM ${fmt(got)}</b> raised</span><span>goal RM ${fmt(goal)}</span></div>
      <div class="meter" role="img" aria-label="RM ${got} of RM ${goal} raised"><i style="width:${Math.min(100, got / goal * 100)}%"></i></div></div>
      ${pet.Fee > 0 ? `<p class="fee">${icon(pledges[pet.name] ? 'check' : 'heart')} ${pledges[pet.name] ? `<b>Free to adopt:</b> a sponsor covers the RM ${pet.Fee} adoption fee.`
        : `Adoption fee <b>RM ${pet.Fee}</b>. A sponsor can cover it and pays only if ${pet.name} is adopted.`}</p>` : ''}
      ${got && !done && goal - got <= FINISH_UNDER ? `<p class="finish">${icon('check')} <b>RM ${goal - got}</b> completes ${pet.name}'s goal.</p>` : ''}
      <button class="act" data-pet="${i}" ${done ? 'disabled' : ''}>${done ? `${icon('check')} Fully funded` : `Sponsor ${pet.name}`}</button>
      ${pet.Fee > 0 && !pledges[pet.name] ? `<button class="ghost" data-fee="${i}">Cover the RM ${pet.Fee} adoption fee</button>` : ''}
      ${got || pledges[pet.name] ? `<button class="ghost" data-home="${i}">${pet.name} went home early</button>` : ''}</article>`;
}

function render() {
  const funded = saved.funded(), ledger = saved.ledger(), pledges = saved.pledges(), waiting = waitingPets();
  renderStats(waiting, ledger);
  $('#sp-list').innerHTML = waiting.length ? waiting.slice(0, SHOWN).map(pet => petCard(pet, funded, pledges)).join('')
    : `<p class="card empty" tabindex="-1">Every animal of the demo shelter has gone home. ${resetControl()} to bring them back.</p>`;
  $('#sp-ledger').innerHTML = !ledger.length ? '' : `<h3>Transparent ledger</h3><table class="stack">
    <tr><th>Receipt</th><th>Pet</th><th class="num">Amount</th><th>Method</th><th>Goes to</th></tr>
    ${ledger.slice(-6).reverse().map(gift => `<tr><td>${esc(gift.id)}</td><td>${esc(gift.pet)}</td><td class="num">RM ${fmt(gift.amount)}</td><td>${esc(gift.method)}</td><td>${gift.pledge ? 'Not charged yet' : 'Shelter account (simulated)'}</td></tr>`).join('')}</table>`;
  listeners.forEach(fn => fn(waiting));
}

/** Moves keyboard focus to an animal's Sponsor button, to its card when the button is disabled, or to the list's first card. */
function focusCard(index) {
  const card = $(`#sp-list [data-card="${index}"]`) || $('#sp-list .card');
  ($('[data-pet]:not(:disabled)', card) || card).focus();
}

/**
 * A modal dialog: focus is trapped inside, Escape closes, the page behind does not scroll, and focus returns to the
 * button that opened it. The list is redrawn after a gift, so that button is found again by the animal's index.
 * @param {number} petIndex index of the animal the dialog is about
 * @returns {() => void} the function that closes the dialog
 */
function openDialog(html, petIndex) {
  const modal = $('#modal'), opener = document.activeElement;
  modal.classList.add('on');
  document.documentElement.classList.add('modal-open');
  modal.innerHTML = `<div class="card dialog" role="dialog" aria-modal="true" aria-labelledby="pay-title">${html}</div>`;
  const close = () => {
    modal.classList.remove('on'); modal.innerHTML = '';
    document.documentElement.classList.remove('modal-open');
    document.removeEventListener('keydown', onKey);
    if (opener?.isConnected) opener.focus(); else focusCard(petIndex);
  };
  const onKey = e => {
    if (e.key === 'Escape') return close();
    if (e.key !== 'Tab') return;
    const focusable = $$('button, input, select, summary', modal), first = focusable[0], last = focusable.at(-1);
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  };
  document.addEventListener('keydown', onKey);
  modal.onclick = e => { if (e.target === modal) close(); };
  return close;
}

/**
 * A sponsor covers the adoption fee. Nothing is charged until the animal is adopted: then the shelter receives the fee it would
 * have asked the adopter for, and the adopter pays nothing. If the animal is never adopted the sponsor never pays.
 * Why the fee: inside the same rescuer, listings with no fee wait 100+ days less often (train/levers.py).
 */
function openPledge(pet) {
  const close = openDialog(`<h3 id="pay-title">Cover ${pet.name}'s adoption fee</h3>
    <p>${pet.name}'s shelter asks <b>RM ${pet.Fee}</b> from the adopter. You can take that on, so ${pet.name} is listed as free to adopt.</p>
    <ul class="pledge"><li>${icon('check')} You pay <b>only on the day ${pet.name} is adopted</b>. No adoption, no charge.</li>
    <li>${icon('check')} The shelter still receives its fee, from you instead of the adopter.</li>
    <li>${icon('check')} The shelter meets and screens the adopter exactly as before. Only who pays the fee changes.</li>
    <li>${icon('check')} Nothing is left over to move or refund.</li></ul>
    <p class="note">In PetFinder.my's past listings, animals of the same rescuer listed with no fee were still waiting after 100 days less often. That is a comparison, not an experiment; the table in How it works has the figures and their limits.</p>
    <p class="note">${icon('lock')} Sandbox: no real money moves and no card is stored.</p>
    <div class="actions"><button class="act" id="pay-go">Pledge RM ${pet.Fee} (sandbox)</button><button class="ghost" id="pay-x">Cancel</button></div>`, pets.indexOf(pet));
  $('#pay-x').onclick = close;
  $('#pay-go').focus();
  $('#pay-go').onclick = () => {
    const pledges = saved.pledges(), ledger = saved.ledger();
    pledges[pet.name] = pet.Fee;
    const id = `FB-P${Date.now().toString(36).toUpperCase().slice(-5)}`;
    ledger.push({id, pet: pet.name, amount: pet.Fee, method: 'Pledge for the adoption fee', pledge: true, t: Date.now()});
    store.set('fb_pledge', pledges); store.set('fb_ledger', ledger);
    $('#modal .dialog').innerHTML = `<h3 id="pay-title">Thank you!</h3><p>Pledge <b>${id}</b>: RM ${pet.Fee} for ${pet.name}'s adoption fee (sandbox).</p>
      <p>${pet.name} is now free to adopt. You will be charged only if ${pet.name} goes home.</p>
      <div class="actions"><button class="act" id="pay-x">Done</button></div>`;
    $('#pay-x').onclick = close;
    $('#pay-x').focus();
    render();
  };
}

const MAX_GIFT = 1000;

/** Sandbox checkout for care units. A gift is never larger than what is left to the animal's goal. */
function openCheckout(pet) {
  const goal = goalOf(pet), left = goal - (saved.funded()[pet.name] || 0);
  const modal = $('#modal');
  const close = openDialog(`<h3 id="pay-title">Sponsor ${pet.name}</h3>
    <p>${pet.name} has a <b>${Math.round(pet.risk * 100)}%</b> chance of waiting more than 100 days. RM ${left} is still needed for a ${boostsFor(goal).join(' + ')} and extra care.</p>
    <div class="amounts units">${UNITS.map(([a, unit]) => `<button class="amt${a === 20 ? ' on' : ''}" data-amount="${a}"><b>${unit}</b><small>RM ${a}</small></button>`).join('')}
      ${left <= FINISH_UNDER && !UNITS.some(([a]) => a === left) ? `<button class="amt finish" data-amount="${left}"><b>Finish ${pet.name}'s goal</b><small>RM ${left}</small></button>` : ''}</div>
    <details class="other"><summary>Give another amount</summary><input id="amt-custom" type="number" min="1" max="${MAX_GIFT}" placeholder="RM" aria-label="Other amount in RM"></details>
    <p class="note">Example prices: each shelter sets what a unit costs. These units pay for care while ${pet.name} waits; in the listings, vet care does not go with a shorter wait, and a better cover and a waived fee do.</p>
    <label>Pay with <select id="pay-m"><option>DuitNow QR</option><option>FPX online banking</option><option>Card</option></select></label>
    <p class="note">If ${pet.name} goes home before the money is used, what is left moves to the next longest-waiting animal of the same shelter, and the ledger shows it.</p>
    <p class="note">${icon('lock')} Sandbox checkout: no real money moves. In production the payment goes straight to the shelter's own account; Fur Boost never holds funds.</p>
    <div class="foot"><p id="pay-cap" class="note" role="status"></p><p id="pay-err" role="alert"></p>
      <div class="actions"><button class="act" id="pay-go">Pay (sandbox)</button><button class="ghost" id="pay-x">Cancel</button></div></div>`, pets.indexOf(pet));

  let amount = 20;
  const valid = () => amount >= 1 && amount <= MAX_GIFT && amount === Math.round(amount);
  const charged = () => Math.min(amount, left);
  const showCap = () => {
    $('#pay-cap').textContent = valid() && amount > left ? `Only RM ${left} is left to ${pet.name}'s goal, so this gift will be RM ${left}, not RM ${fmt(amount)}.` : '';
  };
  const presets = $$('.amt', modal), clearPresets = () => presets.forEach(b => b.classList.remove('on'));
  for (const button of presets) {
    button.onclick = () => { clearPresets(); button.classList.add('on'); amount = +button.dataset.amount; $('#amt-custom').value = ''; showCap(); };
  }
  $('#amt-custom').oninput = e => { clearPresets(); amount = +e.target.value; showCap(); };
  $('#amt-custom').onkeydown = e => {
    if (e.key !== 'Enter') return;
    e.preventDefault();   // the key must not also press the button that takes focus on the receipt
    $('#pay-go').click();
  };

  showCap();
  $('.amt.on', modal).focus();
  $('#pay-x').onclick = close;

  $('#pay-go').onclick = () => {
    if (!valid()) {
      $('#pay-err').textContent = `Enter a whole amount between RM 1 and RM ${fmt(MAX_GIFT)}.`;
      return;
    }
    const funded = saved.funded(), ledger = saved.ledger(), paid = charged();
    funded[pet.name] = (funded[pet.name] || 0) + paid;
    const id = `FB-${Date.now().toString(36).toUpperCase().slice(-6)}`;
    ledger.push({id, pet: pet.name, amount: paid, method: $('#pay-m').value, t: Date.now()});
    store.set('fb_fund', funded); store.set('fb_ledger', ledger);
    $('.dialog', modal).innerHTML = `<h3 id="pay-title">Thank you!</h3><p>Receipt <b>${id}</b>: RM ${paid} for ${pet.name} (sandbox, no real charge).</p>
      ${paid < amount ? `<p id="pay-capped">You chose RM ${fmt(amount)}; only RM ${paid} was left to the goal, so RM ${paid} is all that was taken.</p>` : ''}
      <p>${funded[pet.name] >= goal ? `${pet.name} is now fully funded.` : `RM ${goal - funded[pet.name]} to go for ${pet.name}.`}</p>
      <p class="note">This sandbox issues no tax receipt. In Malaysia a cash gift is deductible, up to 10% of the donor's aggregate income, only when the shelter that receives it is approved by LHDN under subsection 44(6) and issues an official receipt.</p>
      <p class="note">Share it: “I just sponsored ${pet.name}, a ${pet.Type === 1 ? 'dog' : 'cat'} who needs a little extra help to find a home. Join me on Fur Boost.”</p>
      <div class="actions"><button class="act" id="pay-x">Done</button></div>`;
    $('#pay-x').onclick = close;
    $('#pay-x').focus();
    render();
  };
}

export function initSponsor(model) {
  pets = makeShelter(model);
  $('#sp-list').addEventListener('click', e => {
    const button = e.target.closest('[data-pet]'), home = e.target.closest('[data-home]'), fee = e.target.closest('[data-fee]');
    if (button) openCheckout(pets[button.dataset.pet]);
    if (fee) openPledge(pets[fee.dataset.fee]);
    if (home) rollOver(pets[home.dataset.home]);
  });
  render();
}
