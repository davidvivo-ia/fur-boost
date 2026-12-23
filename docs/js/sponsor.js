/**
 * Sponsor a Long-Stayer: a demo shelter ranked by the model, with a demo checkout, pledges for the adoption fee, staff-recorded outcomes and a public ledger.
 * The animals are synthetic and no real money moves; gifts are kept in this browser's storage.
 */
import {$, $$, ageText, chip, esc, fmt, icon, isAmount, isRecord, isText, riskClass, stat, store} from './dom.js';
import {BREEDS} from './doctor.js';
import {portrait} from './portrait.js';
import {resetControl} from './reset.js';

const NAMES = ['Mochi', 'Bobby', 'Coco', 'Lucky', 'Oreo', 'Milo', 'Kiki', 'Snowy', 'Brownie', 'Tiger', 'Lily', 'Max', 'Putih', 'Comel',
  'Ginger', 'Rocky', 'Bella', 'Tompok', 'Luna', 'Bujang', 'Choco', 'Leo', 'Mimi', 'Sandy'];
const CARE_PER_DAY = 8;     // RM per shelter day
const EXTRA_DAYS = 60;      // extra days in care a long-stayer costs (both are editable in the Impact tab)
const SHOWN = 8;            // animals with a sponsor card
const FLAG_ABOVE = 0.4;     // risk above which an animal is flagged for a boost
const DAY = 86400000;       // milliseconds
const RETURN_DAYS = 14;     // an adopter can bring the animal back this long; a pledge is charged only after it
const LAPSE_DAYS = 90;      // a pledge lapses when the animal is not adopted within this many days
const LEDGER_SHORT = 6;     // ledger rows shown before "Show all"
const MINE_SHORT = 3;       // rows of "Your gifts" shown before the rest is unfolded
const CARE_FUND = 'Shelter care fund';   // where unspent money goes when every goal on the list is full
const DEMO_LINE = '<p class="demo-line">Demo: no real money moves.</p>';

let pets = [];
let showAll = false;        // the ledger shows every row
let receipts = 0;
const listeners = [];

/** Calls `fn(waiting)` with the animals still in the shelter, riskiest first, whenever the shelter is ranked or changes. */
export const onShelterChange = fn => listeners.push(fn);

/** What this screen keeps in the browser, each read with a shape check so an old or damaged value cannot break the page. */
const saved = {
  funded: () => store.amounts('fb_fund'),
  pledges: () => store.amounts('fb_pledge'),
  gone: () => store.list('fb_home', isText),
  ledger: () => store.list('fb_ledger', row => isRecord(row) && isText(row.id) && isText(row.pet) && isText(row.method) && isAmount(row.amount)),
  outcomes: () => Object.fromEntries(Object.entries(store.get('fb_outcome', {}, isRecord)).filter(([, o]) => isRecord(o) && isText(o.outcome) && isAmount(o.t))),
  clock: () => store.get('fb_clock', 0, isAmount),
};
const load = () => ({funded: saved.funded(), pledges: saved.pledges(), gone: saved.gone(), ledger: saved.ledger(), outcomes: saved.outcomes()});
const save = state => {
  store.set('fb_fund', state.funded); store.set('fb_pledge', state.pledges); store.set('fb_home', state.gone);
  store.set('fb_ledger', state.ledger); store.set('fb_outcome', state.outcomes);
};

/** The demo's date: today plus the days added with "Simulate 14 days later". */
const now = () => Date.now() + saved.clock() * DAY;
const dateText = t => (isAmount(t) ? new Date(t).toLocaleDateString(undefined, {day: 'numeric', month: 'short', year: 'numeric'}) : '');
const newId = kind => `FB-${kind}${(Date.now() + receipts++).toString(36).toUpperCase().slice(-5)}`;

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
 * What shelter staff can record for an animal, and the rule each outcome applies to gifts and pledges.
 * `past` completes "NAME ..." in the ledger; `rule` is shown in the staff dialog before anything is recorded.
 */
const OUTCOMES = {
  adopted: {label: 'Adopted', past: 'was adopted', rule: name => `Gifts already spent stay with ${name}. Unspent gifts move to the next animal on the list, only up to what is left of that animal's goal. A pledge becomes due and is charged after a ${RETURN_DAYS}-day return window.`},
  returned: {label: 'Returned to shelter after adoption', past: 'was returned to the shelter', rule: name => `Only within ${RETURN_DAYS} days of an adoption: the pledge is not charged and stands again, and ${name} is back on the list. Gifts that already moved on stay where they are.`},
  transferred: {label: 'Transferred', past: 'was transferred to another shelter', rule: () => 'A pledge is cancelled and never charged. Gifts already spent stay; unspent gifts move on by the same capped rule.'},
  died: {label: 'Died', past: 'died', rule: () => 'A pledge is cancelled and never charged. Gifts already spent stay; unspent gifts move on by the same capped rule.'},
};

/** What the ledger says about a pledge row, by its status. A pledge counts as raised only once it is charged. */
const PLEDGE_TEXT = {
  pledged: row => (row.why ? `Not charged: ${row.why}. The pledge stands again` : 'Not charged yet'),
  due: row => `Due: charged on ${dateText(row.at + RETURN_DAYS * DAY)} unless ${row.pet} is returned before then`,
  charged: row => `Charged on ${dateText(row.at)}, paid to the shelter account (simulated)`,
  cancelled: row => `Cancelled, never charged: ${row.why || 'on request'}`,
  lapsed: () => `Lapsed after ${LAPSE_DAYS} days without an adoption, never charged`,
};
const statusOf = row => (Object.hasOwn(PLEDGE_TEXT, row.status) ? row.status : 'pledged');
const pledgeText = row => PLEDGE_TEXT[statusOf(row)](row);
const pledgeRows = (ledger, name, status) => ledger.filter(row => row.pledge && row.pet === name && statusOf(row) === status);

/** Updates the original pledge rows, so the ledger never shows an old status beside a new one. */
function setStatus(rows, status, at, why) {
  for (const row of rows) Object.assign(row, {status, at, why});
}

/**
 * Applies what only the passing of time decides: a pledge is charged once the return window after an adoption has
 * closed, and lapses when the animal is still waiting after LAPSE_DAYS.
 * @returns {string[]} what changed, in sentences for the staff area
 */
function settle() {
  const state = load(), {pledges, ledger, outcomes} = state, t = now(), news = [];
  for (const [name, outcome] of Object.entries(outcomes)) {
    const closes = outcome.t + RETURN_DAYS * DAY;
    if (outcome.outcome !== 'adopted' || outcome.final || t < closes) continue;
    const due = pledgeRows(ledger, name, 'due');
    setStatus(due, 'charged', closes);
    delete pledges[name];
    outcome.final = true;
    news.push(due.length ? `${name}'s return window closed: the pledge of RM ${fmt(due.reduce((sum, row) => sum + row.amount, 0))} was charged.` : `${name}'s return window closed.`);
  }
  for (const row of ledger) {
    if (!row.pledge || statusOf(row) !== 'pledged' || !isAmount(row.t) || t < row.t + LAPSE_DAYS * DAY) continue;
    setStatus([row], 'lapsed', row.t + LAPSE_DAYS * DAY);
    pledges[row.pet] = Math.max(0, (pledges[row.pet] || 0) - row.amount);
    if (!pledges[row.pet]) delete pledges[row.pet];
    news.push(`The pledge of RM ${fmt(row.amount)} for ${row.pet} lapsed after ${LAPSE_DAYS} days and was not charged.`);
  }
  if (news.length) save(state);
  return news;
}

/**
 * Gifts when an animal leaves: what was already spent stays with it, and what is unspent moves down the list, each
 * animal taking no more than what is left of its goal. Money that no goal has room for goes to the shelter's care fund.
 * Every row written here is marked `moved`: it is the same money again, so it does not count as raised.
 * @returns {object | undefined} the first animal that received money
 */
function moveGifts(pet, outcome, spent, {funded, ledger, gone}, t) {
  const why = `Moved from ${pet.name}, who ${OUTCOMES[outcome].past}`;
  let unspent = (funded[pet.name] || 0) - spent, first;
  delete funded[pet.name];
  if (spent) ledger.push({id: newId('S'), pet: pet.name, amount: spent, method: `Already spent on ${pet.name}'s care, stays with ${pet.name}`, moved: true, t});
  for (const next of pets) {
    const part = gone.includes(next.name) ? 0 : Math.min(unspent, goalOf(next) - (funded[next.name] || 0));
    if (part <= 0) continue;
    funded[next.name] = (funded[next.name] || 0) + part;
    unspent -= part;
    first ??= next;
    ledger.push({id: newId('R'), pet: next.name, amount: part, method: why, moved: true, t});
  }
  if (unspent) ledger.push({id: newId('R'), pet: CARE_FUND, amount: unspent, method: `${why}: every goal on the list is full`, moved: true, t});
  return first;
}

/** Records what shelter staff confirmed for an animal and applies that outcome's rule to its gifts and pledges. */
function recordOutcome(pet, outcome, spent) {
  const state = load(), {funded, pledges, ledger, outcomes} = state, t = now();
  let target = pet;
  if (outcome === 'returned') {
    setStatus(pledgeRows(ledger, pet.name, 'due'), 'pledged', t, `${pet.name} ${OUTCOMES.returned.past}`);
    state.gone = state.gone.filter(name => name !== pet.name);
  } else {
    if (outcome === 'adopted') setStatus(pledgeRows(ledger, pet.name, 'pledged'), 'due', t);
    else {
      setStatus(pledgeRows(ledger, pet.name, 'pledged'), 'cancelled', t, `${pet.name} ${OUTCOMES[outcome].past}`);
      delete pledges[pet.name];
    }
    state.gone.push(pet.name);
    target = moveGifts(pet, outcome, Math.min(spent, funded[pet.name] || 0), state, t);
  }
  outcomes[pet.name] = {outcome, t};
  save(state);
  render();
  return target;
}
const boostsFor = goal => ['cover photo check', goal >= 120 && 'featured week', goal >= 200 && 'vet check'].filter(Boolean);

// A gift is asked for as one whole thing the animal gets, never as a bare amount: in a study with 8,673 people a whole
// monthly unit raised 57% more than asking for cash, and a small daily unit raised less (Epperson, reported by the
// Chronicle of Philanthropy). Example prices; each shelter sets its own.
const UNITS = [[10, 'A deworming dose'], [20, 'A week of food'], [50, 'A vaccination']];
const FINISH_UNDER = 50;   // a goal this close gets a one-tap "finish it" unit
const PLEDGE_CHIPS = [20, 50];   // part pledges toward the adoption fee; the rest of the fee is always offered too

/** The words a donor sees for the model's risk band; the percentage is kept beside it in small print. */
const WAIT_LABEL = {lo: 'Likely to find a home sooner', mid: 'May wait 100+ days', hi: 'Likely to wait 100+ days'};

/** New money only: a pledge counts once it is charged, and a row that moves money between animals never does. */
const raisedIn = ledger => ledger.reduce((sum, row) => sum + (row.moved || (row.pledge && statusOf(row) !== 'charged') ? 0 : row.amount), 0);

function renderStats(waiting, {ledger, gone, outcomes}) {
  const expected = waiting.reduce((sum, p) => sum + p.risk, 0);
  const left = pets.filter(p => gone.includes(p.name)).map(p => outcomes[p.name]?.outcome);
  const count = (words, match) => { const n = left.filter(match).length; return n ? [`${n} ${words}`] : []; };
  const away = [...count('went home', o => o !== 'transferred' && o !== 'died'), ...count('transferred', o => o === 'transferred'), ...count('died', o => o === 'died')];
  $('#sp-stats').innerHTML = stat(waiting.length, 'animals in the shelter', away.join(', ')) + stat(expected.toFixed(1), 'expected to wait 100+ days') +
    stat(waiting.filter(p => p.risk > FLAG_ABOVE).length, 'flagged for a boost') + stat(`RM ${fmt(raisedIn(ledger))}`, 'raised so far', 'demo, no real money');
}

/** The adoption fee on a card: what is pledged of it, and "sponsored" only once the whole fee is pledged. */
function feeLine(pet, pledged) {
  const name = esc(pet.name), full = pledged >= pet.Fee;
  if (!pledged) return `<p class="fee">${icon('heart')} Adoption fee <b>RM ${pet.Fee}</b>. A sponsor can cover it and pays only if ${name} is adopted.</p>`;
  return `<p class="fee">${icon(full ? 'check' : 'heart')} ${full ? `<b>Fee sponsored (RM ${pet.Fee}).</b> Interview and home check still apply.`
    : `Adoption fee <b>RM ${pet.Fee}</b>. The adopter still pays it until the whole fee is pledged.`}
    <span class="pledged">RM ${pledged} of RM ${pet.Fee} pledged</span>
    <small>A pledge is charged only after an adoption and lapses after ${LAPSE_DAYS} days if not adopted.</small></p>`;
}

function petCard(pet, {funded, pledges, outcomes}) {
  const i = pets.indexOf(pet), name = esc(pet.name), got = funded[pet.name] || 0, goal = goalOf(pet), done = got >= goal;
  const pledged = Math.min(pet.Fee, pledges[pet.name] || 0), percent = Math.round(pet.risk * 100), back = outcomes[pet.name];
  return `<article class="card pet" data-card="${i}" tabindex="-1">${portrait(pet, 'banner')}
      <div class="pet-head"><div><b>${name}</b><small>${pet.Type === 1 ? 'Dog' : 'Cat'} · ${ageText(pet.Age)} · about ${Math.round(pet.days)} days expected</small></div></div>
      <p class="wait">${chip(pet.risk, WAIT_LABEL[riskClass(pet.risk)])} <small title="The model's estimate that ${name} is still waiting after 100 days">${percent}% chance</small></p>
      ${back?.outcome === 'returned' ? `<p class="fee">${icon('alert')} Returned to the shelter on ${esc(dateText(back.t))} after an adoption, and waiting again.</p>` : ''}
      <div class="tags" aria-label="The goal covers extra care and">${boostsFor(goal).map(b => `<span>${b}</span>`).join('')}<span>extra care</span></div>
      <div><div class="goal"><span><b>RM ${fmt(got)}</b> raised</span><span>goal RM ${fmt(goal)}</span></div>
      <div class="meter" role="img" aria-label="RM ${got} of RM ${goal} raised"><i style="width:${Math.min(100, got / goal * 100)}%"></i></div></div>
      ${pet.Fee > 0 ? feeLine(pet, pledged) : ''}
      ${got && !done && goal - got <= FINISH_UNDER ? `<p class="finish">${icon('check')} <b>RM ${goal - got}</b> completes ${name}'s goal.</p>` : ''}
      <button class="act" data-pet="${i}" ${done ? 'disabled' : ''}>${done ? `${icon('check')} Fully funded` : `Sponsor ${name}`}</button>
      ${pet.Fee > pledged ? `<button class="ghost" data-fee="${i}">${pledged ? `Pledge toward the RM ${pet.Fee - pledged} still open` : `Cover the RM ${pet.Fee} adoption fee`}</button>` : ''}
      ${pledged ? `<button class="ghost" data-unpledge="${i}">Cancel my pledge</button>` : ''}
      <button class="link staff" data-home="${i}">Record outcome (shelter staff)</button></article>`;
}

/** What became of a care gift, in one sentence for "Your gifts". */
function giftOutcome(row, {gone, outcomes}) {
  const outcome = outcomes[row.pet], moved = 'What was not yet spent moved to the next animal on the list.';
  if (outcome?.outcome === 'returned' && row.t <= outcome.t) return `${row.pet} was adopted, then returned to the shelter on ${dateText(outcome.t)}. ${moved}`;
  if (!gone.includes(row.pet)) return `${row.pet} is still waiting. Your gift is part of ${row.pet}'s care goal.`;
  return `${row.pet} ${OUTCOMES[outcome?.outcome]?.past || 'went home'}${outcome ? ` on ${dateText(outcome.t)}` : ''}. ${moved}`;
}

/** "Your gifts": every gift and pledge made on this device, newest first, with its date and what became of it. */
function renderMine(state) {
  const mine = state.ledger.filter(row => !row.moved).reverse();
  const item = row => `<li><span><b>RM ${fmt(row.amount)}</b> ${row.pledge ? 'pledged toward the adoption fee of' : 'for'} ${esc(row.pet)} · ${esc(dateText(row.t))} · ${esc(row.id)}</span>
    <small>${esc(row.pledge ? pledgeText(row) : giftOutcome(row, state))}</small></li>`;
  $('#sp-mine').innerHTML = !mine.length ? '' : `<h3>Your gifts</h3><p class="note">Kept in this browser only, so only this device sees the list.</p>
    <ul class="mine">${mine.slice(0, MINE_SHORT).map(item).join('')}</ul>
    ${mine.length > MINE_SHORT ? `<details><summary>Show ${mine.length - MINE_SHORT} earlier</summary><ul class="mine">${mine.slice(MINE_SHORT).map(item).join('')}</ul></details>` : ''}`;
}

/** The staff area: adoptions still inside their return window, and the control that moves the demo's date forward. */
function renderStaff({ledger, outcomes}, news) {
  const pending = pets.filter(p => outcomes[p.name]?.outcome === 'adopted' && !outcomes[p.name].final), days = saved.clock();
  const open = ledger.some(row => row.pledge && ['pledged', 'due'].includes(statusOf(row)));
  $('#sp-staff').innerHTML = !pending.length && !open && !days ? '' : `<h3>Shelter staff (demo)</h3>
    <p class="note">Only shelter staff record outcomes; in production this area needs a staff sign-in.${days ? ` Demo date: <b>${esc(dateText(now()))}</b>, ${days} days simulated.` : ''}</p>
    ${pending.length ? `<ul class="pending">${pending.map(p => { const due = pledgeRows(ledger, p.name, 'due').reduce((sum, row) => sum + row.amount, 0), t = outcomes[p.name].t;
      return `<li><span><b>${esc(p.name)}</b> was adopted on ${esc(dateText(t))}. The return window closes on ${esc(dateText(t + RETURN_DAYS * DAY))}${due ? `, when the pledge of RM ${fmt(due)} is charged` : ''}.</span>
        <button class="link staff" data-back="${pets.indexOf(p)}">Record outcome (shelter staff)</button></li>`; }).join('')}</ul>` : ''}
    <p id="sp-news" role="status">${esc(news.join(' '))}</p>
    <button class="ghost" id="sp-later">Simulate ${RETURN_DAYS} days later</button>`;
}

function renderLedger(ledger) {
  const rows = [...ledger].reverse();
  const status = row => (row.pledge ? pledgeText(row) : row.moved ? 'Same money, not counted again' : 'Shelter account (simulated)');
  $('#sp-ledger').innerHTML = !rows.length ? '' : `<h3>Transparent ledger</h3><table class="stack">
    <tr><th>Date</th><th>Receipt</th><th>Pet</th><th class="num">Amount</th><th>Method</th><th>Status</th></tr>
    ${(showAll ? rows : rows.slice(0, LEDGER_SHORT)).map(row => `<tr><td>${esc(dateText(row.t))}</td><td>${esc(row.id)}</td><td>${esc(row.pet)}</td><td class="num">RM ${fmt(row.amount)}</td><td>${esc(row.method)}</td><td>${esc(status(row))}</td></tr>`).join('')}</table>
    ${rows.length > LEDGER_SHORT ? `<button class="link" id="sp-all" aria-expanded="${showAll}">${showAll ? `Show the last ${LEDGER_SHORT}` : `Show all ${rows.length}`}</button>` : ''}`;
}

function render() {
  const news = settle(), state = load(), waiting = waitingPets();
  renderStats(waiting, state);
  renderMine(state);
  $('#sp-list').innerHTML = waiting.length ? waiting.slice(0, SHOWN).map(pet => petCard(pet, state)).join('')
    : `<p class="card empty" tabindex="-1">Every animal of the demo shelter has gone home or left the list. ${resetControl()} to bring them back.</p>`;
  renderStaff(state, news);
  renderLedger(state.ledger);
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
    const focusable = $$('button, input, select, summary', modal).filter(el => !el.disabled), first = focusable[0], last = focusable.at(-1);
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  };
  document.addEventListener('keydown', onKey);
  modal.onclick = e => { if (e.target === modal) close(); };
  return close;
}

/**
 * Staff record what happened to an animal in two steps: choose the outcome with its rule in view, then confirm what
 * it will do to this animal's gifts and pledge. "Returned" is offered only for an adoption still inside its return window.
 */
function openOutcome(pet) {
  const name = esc(pet.name), index = pets.indexOf(pet), away = saved.gone().includes(pet.name);
  const got = saved.funded()[pet.name] || 0, pledged = saved.pledges()[pet.name] || 0;
  const close = openDialog('', index), dialog = $('#modal .dialog');
  const effects = (outcome, spent) => [
    outcome === 'returned' ? `${name} goes back on the list.` : `${name} leaves the list.`,
    got && `RM ${fmt(spent)} already spent stays with ${name}. RM ${fmt(got - spent)} unspent moves to the next animal on the list, only up to what is left of that animal's goal; any rest goes further down the list.`,
    pledged && {adopted: `The pledge of RM ${fmt(pledged)} becomes due and is charged on ${esc(dateText(now() + RETURN_DAYS * DAY))}, unless ${name} is returned before then.`,
      returned: `The pledge of RM ${fmt(pledged)} is not charged and stands again.`}[outcome],
    pledged && outcome !== 'adopted' && outcome !== 'returned' && `The pledge of RM ${fmt(pledged)} is cancelled and never charged.`,
  ].filter(Boolean);
  const confirm = (outcome, spent) => {
    dialog.innerHTML = `${DEMO_LINE}<h3 id="pay-title">Confirm: ${name} ${OUTCOMES[outcome].past}</h3>
      <p>This goes into the public ledger and donors see it under “Your gifts”.</p>
      <ul class="pledge">${effects(outcome, spent).map(line => `<li>${icon('check')} ${line}</li>`).join('')}</ul>
      <div class="actions"><button class="act" id="pay-go">Confirm: ${OUTCOMES[outcome].label.toLowerCase()}</button><button class="ghost" id="pay-back">Back</button></div>`;
    $('#pay-back').onclick = () => choose(outcome, spent);
    $('#pay-back').focus();
    $('#pay-go').onclick = () => {
      const target = recordOutcome(pet, outcome, spent);
      close();
      focusCard(target ? pets.indexOf(target) : -1);
    };
  };
  const choose = (picked, spent) => {
    dialog.innerHTML = `${DEMO_LINE}<h3 id="pay-title">Record outcome for ${name}</h3>
      <p class="staff-only">${icon('lock')} For shelter staff only. Donors and visitors cannot record an outcome.</p>
      <fieldset class="sp-outcomes"><legend>What happened to ${name}?</legend>
      ${Object.entries(OUTCOMES).map(([key, o]) => `<label><input type="radio" name="outcome" value="${key}" ${key === picked ? 'checked' : ''} ${(key === 'returned') === away ? '' : 'disabled'}>
        <span><b>${o.label}</b><small>${esc(o.rule(pet.name))}</small></span></label>`).join('')}</fieldset>
      ${got && !away ? `<label>Already spent on ${name}'s care, of the RM ${fmt(got)} given (RM) <input id="out-spent" type="number" min="0" max="${got}" value="${spent}"></label>` : ''}
      <div class="foot"><p id="pay-err" role="alert"></p>
        <div class="actions"><button class="act" id="pay-go">Continue</button><button class="ghost" id="pay-x">Cancel</button></div></div>`;
    $('#pay-x').onclick = close;
    ($('[name=outcome]:checked', dialog) || $('[name=outcome]:not(:disabled)', dialog)).focus();
    $('#pay-go').onclick = () => {
      const outcome = $('[name=outcome]:checked', dialog)?.value, used = $('#out-spent') ? +$('#out-spent').value : 0;
      if (!outcome) $('#pay-err').textContent = 'Choose an outcome first.';
      else if (used < 0 || used > got || used !== Math.round(used)) $('#pay-err').textContent = `Enter a whole amount between RM 0 and RM ${fmt(got)}.`;
      else confirm(outcome, used);
    };
  };
  choose(away ? 'returned' : '', 0);
}

/**
 * Sponsors pledge toward the adoption fee, alone or together. Nothing is charged until the animal is adopted and the
 * return window has closed: then the shelter receives the fee it would have asked the adopter for. If the animal is
 * never adopted, is transferred or dies, the sponsor never pays.
 * Why the fee: inside the same rescuer, listings with no fee wait 100+ days less often (train/levers.py).
 */
function openPledge(pet) {
  const name = esc(pet.name), left = pet.Fee - Math.min(pet.Fee, saved.pledges()[pet.name] || 0), modal = $('#modal');
  const close = openDialog(`${DEMO_LINE}<h3 id="pay-title">Pledge toward ${name}'s adoption fee</h3>
    <p>${name}'s shelter asks <b>RM ${pet.Fee}</b> from the adopter. Sponsors can pledge toward it together, and <b>RM ${left}</b> is still open. Once the whole fee is pledged, ${name} is listed as “Fee sponsored”.</p>
    <div class="amounts">${[...PLEDGE_CHIPS.filter(a => a < left), left].map(a => `<button class="amt${a === left ? ' on' : ''}" data-amount="${a}">${a === left ? `The rest: RM ${a}` : `RM ${a}`}</button>`).join('')}</div>
    <ul class="pledge"><li>${icon('check')} No adoption, no charge. You pay <b>only on the day the return window closes</b>, ${RETURN_DAYS} days after ${name} is adopted.</li>
    <li>${icon('check')} If ${name} is returned within those ${RETURN_DAYS} days, you are not charged and the pledge stands again. If ${name} is transferred or dies, it is cancelled.</li>
    <li>${icon('check')} You can cancel the pledge yourself until the adoption, and it lapses after ${LAPSE_DAYS} days if ${name} is not adopted.</li>
    <li>${icon('check')} The shelter still receives its fee, from sponsors instead of the adopter.</li>
    <li>${icon('check')} The shelter meets and screens the adopter exactly as before. Only who pays the fee changes.</li></ul>
    <label>Charge later with <select id="pay-m"><option>Card (authorised now, charged later)</option><option>Bank e-mandate (direct debit)</option></select></label>
    <p class="note">Charging later needs a card authorisation or an e-mandate. FPX and DuitNow QR are pay-now, so they cannot be used for a pledge.</p>
    <p class="note">In PetFinder.my's past listings, animals of the same rescuer listed with no fee were still waiting after 100 days less often. That is a comparison, not an experiment; the table in How it works has the figures and their limits.</p>
    <div class="actions"><button class="act" id="pay-go">Pledge RM ${left} (demo)</button><button class="ghost" id="pay-x">Cancel</button></div>`, pets.indexOf(pet));
  let amount = left;
  const chips = $$('.amt', modal);
  for (const button of chips) {
    button.onclick = () => {
      chips.forEach(b => b.classList.toggle('on', b === button));
      amount = +button.dataset.amount;
      $('#pay-go').textContent = `Pledge RM ${amount} (demo)`;
    };
  }
  $('#pay-x').onclick = close;
  $('#pay-go').focus();
  $('#pay-go').onclick = () => {
    const pledges = saved.pledges(), ledger = saved.ledger(), id = newId('P');
    pledges[pet.name] = (pledges[pet.name] || 0) + amount;
    ledger.push({id, pet: pet.name, amount, method: `Pledge for the adoption fee, ${$('#pay-m').value}`, pledge: true, status: 'pledged', t: now()});
    store.set('fb_pledge', pledges); store.set('fb_ledger', ledger);
    $('.dialog', modal).innerHTML = `${DEMO_LINE}<h3 id="pay-title">Thank you!</h3><p>Pledge <b>${id}</b>: RM ${amount} toward ${name}'s adoption fee (demo).</p>
      <p>${amount === left ? `The whole fee is now pledged, so ${name} is listed as “Fee sponsored (RM ${pet.Fee})”. Interview and home check still apply.` : `RM ${left - amount} of the fee is still open; until then the adopter pays the fee.`}</p>
      <p>You are charged only if ${name} is adopted, ${RETURN_DAYS} days after the adoption. Until the adoption you can cancel the pledge on ${name}'s card.</p>
      <div class="actions"><button class="act" id="pay-x">Done</button></div>`;
    $('#pay-x').onclick = close;
    $('#pay-x').focus();
    render();
  };
}

/** A sponsor takes the pledge back. Nothing was charged, so nothing is refunded; the ledger row says it was cancelled. */
function openCancel(pet) {
  const name = esc(pet.name), index = pets.indexOf(pet), pledged = saved.pledges()[pet.name] || 0;
  const close = openDialog(`${DEMO_LINE}<h3 id="pay-title">Cancel your pledge for ${name}?</h3>
    <p>Your pledge of <b>RM ${fmt(pledged)}</b> has not been charged, so there is nothing to refund. Without it the adopter pays that part of the fee again.</p>
    <div class="actions"><button class="act" id="pay-go">Cancel my pledge</button><button class="ghost" id="pay-x">Keep my pledge</button></div>`, index);
  $('#pay-x').onclick = close;
  $('#pay-x').focus();
  $('#pay-go').onclick = () => {
    const state = load();
    setStatus(pledgeRows(state.ledger, pet.name, 'pledged'), 'cancelled', now(), 'by the sponsor');
    delete state.pledges[pet.name];
    save(state);
    render();
    close();
  };
}

const MAX_GIFT = 1000;

/** Demo checkout for care units. A gift is never larger than what is left to the animal's goal. */
function openCheckout(pet) {
  const name = esc(pet.name), goal = goalOf(pet), left = goal - (saved.funded()[pet.name] || 0);
  const modal = $('#modal');
  const close = openDialog(`${DEMO_LINE}<h3 id="pay-title">Sponsor ${name}</h3>
    <p>${name} has a <b>${Math.round(pet.risk * 100)}%</b> chance of waiting more than 100 days. RM ${left} is still needed for a ${boostsFor(goal).join(' + ')} and extra care.</p>
    <div class="amounts units">${UNITS.map(([a, unit]) => `<button class="amt${a === 20 ? ' on' : ''}" data-amount="${a}"><b>${unit}</b><small>RM ${a}</small></button>`).join('')}
      ${left <= FINISH_UNDER && !UNITS.some(([a]) => a === left) ? `<button class="amt finish" data-amount="${left}"><b>Finish ${name}'s goal</b><small>RM ${left}</small></button>` : ''}</div>
    <details class="other"><summary>Give another amount</summary><input id="amt-custom" type="number" min="1" max="${MAX_GIFT}" placeholder="RM" aria-label="Other amount in RM"></details>
    <label>Pay with <select id="pay-m"><option>${esc("Touch 'n Go eWallet (DuitNow QR)")}</option><option>FPX online banking</option><option>Card</option></select></label>
    <details class="other does"><summary>What a care gift does and does not do</summary>
      <p class="note">It pays for care while ${name} waits. The prices are examples: each shelter sets what a unit costs.</p>
      <p class="note">It does not shorten the wait by itself: in the listings, vet care does not go with a shorter wait, and a better cover and a waived fee do.</p>
      <p class="note">In production the payment goes straight to the shelter's own account; Fur Boost never holds funds.</p></details>
    <p class="note last">If ${name} leaves the shelter first, unspent money moves to the next animal on the list, up to what is left of its goal. The ledger shows it.</p>
    <div class="foot"><p id="pay-cap" class="note" role="status"></p><p id="pay-err" role="alert"></p>
      <div class="actions"><button class="act" id="pay-go">Pay (demo)</button><button class="ghost" id="pay-x">Cancel</button></div></div>`, pets.indexOf(pet));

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
    const id = newId('');
    ledger.push({id, pet: pet.name, amount: paid, method: $('#pay-m').value, t: now()});
    store.set('fb_fund', funded); store.set('fb_ledger', ledger);
    $('.dialog', modal).innerHTML = `${DEMO_LINE}<h3 id="pay-title">Thank you!</h3><p>Receipt <b>${id}</b>: RM ${paid} for ${name} (demo, no real charge).</p>
      ${paid < amount ? `<p id="pay-capped">You chose RM ${fmt(amount)}; only RM ${paid} was left to the goal, so RM ${paid} is all that was taken.</p>` : ''}
      <p>${funded[pet.name] >= goal ? `${name} is now fully funded.` : `RM ${goal - funded[pet.name]} to go for ${name}.`}</p>
      <p class="note">This demo issues no tax receipt. In Malaysia a cash gift is deductible, up to 10% of the donor's aggregate income, only when the shelter that receives it is approved by LHDN under subsection 44(6) and issues an official receipt.</p>
      <p class="note">Share it: “I just sponsored ${name}, a ${pet.Type === 1 ? 'dog' : 'cat'} who needs a little extra help to find a home. Join me on Fur Boost.”</p>
      <div class="actions"><button class="act" id="pay-x">Done</button></div>`;
    $('#pay-x').onclick = close;
    $('#pay-x').focus();
    render();
  };
}

export function initSponsor(model) {
  pets = makeShelter(model);
  $('#sp-stats').insertAdjacentHTML('beforebegin', '<div id="sp-mine" class="card"></div>');
  $('#sp-ledger').insertAdjacentHTML('beforebegin', '<div id="sp-staff" class="card"></div>');
  $('#sp-list').addEventListener('click', e => {
    const button = e.target.closest('[data-pet]'), home = e.target.closest('[data-home]'), fee = e.target.closest('[data-fee]'), mine = e.target.closest('[data-unpledge]');
    if (button) openCheckout(pets[button.dataset.pet]);
    if (fee) openPledge(pets[fee.dataset.fee]);
    if (mine) openCancel(pets[mine.dataset.unpledge]);
    if (home) openOutcome(pets[home.dataset.home]);
  });
  $('#sp-staff').addEventListener('click', e => {
    const back = e.target.closest('[data-back]');
    if (back) openOutcome(pets[back.dataset.back]);
    if (!e.target.closest('#sp-later')) return;
    store.set('fb_clock', saved.clock() + RETURN_DAYS);
    render();
    $('#sp-later').focus();
  });
  $('#sp-ledger').addEventListener('click', e => {
    if (!e.target.closest('#sp-all')) return;
    showAll = !showAll;
    renderLedger(saved.ledger());
    $('#sp-all').focus();
  });
  render();
}
