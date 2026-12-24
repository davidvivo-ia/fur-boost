/**
 * Sponsor a Long-Stayer: a demo shelter ranked by the model, with a demo checkout, pledges for the adoption fee, a public ledger, and a staff view
 * that records outcomes, undoes the last one and simulates a failed charge.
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
const CARE_FUND = 'Shelter care fund';   // where unspent money goes when its donor chose so, or when every goal on the list is full
const DEMO_LINE = '<p class="demo-line">Demo: no real money moves.</p>';

let pets = [];
let showAll = false;        // the ledger shows every row
let receipts = 0;
const listeners = [];

/** Calls `fn(waiting)` with the animals still in the shelter, riskiest first, whenever the shelter is ranked or changes. */
export const onShelterChange = fn => listeners.push(fn);

const SAVE_FAILED = 'Could not save on this device.';
const NOTE_MAX = 120;       // characters of the optional staff note on an outcome
const CONSENT = {next: 'move it to the next animal on the list', fund: "give it to the shelter's care fund"};

/** A part of a care gift: where that money is now, and whether it was spent there. A gift's lots always add up to the gift. */
const isLot = lot => isRecord(lot) && isText(lot.pet) && isAmount(lot.amount);
const isUndo = u => isRecord(u) && isText(u.pet) && isText(u.outcome) && isAmount(u.t) && isRecord(u.rows) && [u.gone, u.moves, u.added].every(Array.isArray);

/** What this screen keeps in the browser, each read with a shape check so an old or damaged value cannot break the page. */
const saved = {
  funded: () => store.amounts('fb_fund'),
  pledges: () => store.amounts('fb_pledge'),
  gone: () => store.list('fb_home', isText),
  ledger: () => store.list('fb_ledger', row => isRecord(row) && isText(row.id) && isText(row.pet) && isText(row.method) && isAmount(row.amount)),
  outcomes: () => Object.fromEntries(Object.entries(store.get('fb_outcome', {}, isRecord)).filter(([, o]) => isRecord(o) && isText(o.outcome) && isAmount(o.t))),
  undo: () => store.get('fb_undo', null, isUndo),
  clock: () => store.get('fb_clock', 0, isAmount),
};
const KEYS = {ledger: 'fb_ledger', funded: 'fb_fund', pledges: 'fb_pledge', gone: 'fb_home', outcomes: 'fb_outcome', undo: 'fb_undo'};

/** The stored state. A care gift stored before gifts were tracked in lots is read as resting with its animal. */
function load() {
  const state = Object.fromEntries(Object.keys(KEYS).map(part => [part, saved[part]()]));
  for (const row of state.ledger) {
    if (row.pledge || row.moved || (Array.isArray(row.lots) && row.lots.every(isLot))) continue;
    row.lots = state.gone.includes(row.pet) ? [] : [{pet: row.pet, amount: row.amount, t: row.t}];
  }
  return state;
}

/**
 * Stores what changed. When the browser refuses a write (storage full, private mode) the parts already written are
 * put back, so the device never holds half a gift.
 * @returns {boolean} false when nothing was saved
 */
function save(state) {
  const before = load(), changed = Object.keys(KEYS).filter(part => JSON.stringify(state[part]) !== JSON.stringify(before[part]));
  const ok = changed.every(part => store.set(KEYS[part], state[part]));
  if (!ok) changed.forEach(part => store.set(KEYS[part], before[part]));
  return ok;
}

let staff = store.get('fb_staff', false, value => value === true);   // the staff view is switched on

/** Says a change aloud through the one status node that is never redrawn. */
const announce = text => { $('#sp-live').textContent = text; };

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

const dayText = t => (isAmount(t) ? new Date(t).toLocaleDateString(undefined, {day: 'numeric', month: 'short'}) : '');
const sum = rows => rows.reduce((total, row) => total + row.amount, 0);

/**
 * What shelter staff can record for an animal, and the rule each outcome applies to gifts and pledges.
 * `past` completes "NAME ..." in the ledger; `rule` is shown in the staff dialog before anything is recorded.
 */
const OUTCOMES = {
  adopted: {label: 'Adopted', past: 'was adopted', rule: name => `Gifts already spent stay with ${name}. Unspent gifts move as each donor chose: to the next animal on the list, only up to what is left of that animal's goal, or to the shelter's care fund. A pledge becomes due and is charged after a ${RETURN_DAYS}-day return window.`},
  returned: {label: 'Returned to shelter after adoption', past: 'was returned to the shelter', rule: name => `Only within ${RETURN_DAYS} days of an adoption: the pledge is not charged and stands again, and ${name} is back on the list. Gifts that already moved on stay where they are.`},
  transferred: {label: 'Transferred', past: 'was transferred to another shelter', rule: () => 'A pledge is cancelled and never charged. Gifts already spent stay; unspent gifts move on by the same rule.'},
  died: {label: 'Died', past: 'died', rule: () => 'A pledge is cancelled and never charged. Gifts already spent stay; unspent gifts move on by the same rule.'},
};
const outcomeWord = key => OUTCOMES[key]?.past || 'went home';

/** "RM 20 of RM 150 pledged. The adopter pays the remaining RM 130 unless more is pledged." */
const partLine = (pledged, fee) => `RM ${fmt(pledged)} of RM ${fmt(fee)} pledged. ${pledged < fee ? `The adopter pays the remaining RM ${fmt(fee - pledged)} unless more is pledged.` : 'The adopter pays no fee.'}`;
const FAILED_RULE = "the shelter keeps the adopter's fee arrangement; the sponsor is asked once more, then the pledge is closed";

/** What the ledger says about a pledge row, by its status. A pledge counts as raised only once it is charged. */
const PLEDGE_TEXT = {
  pledged: row => (row.why ? `Not charged: ${row.why}. The pledge stands again` : 'Not charged yet'),
  due: row => `Due: charged on ${dateText(row.at + RETURN_DAYS * DAY)} unless ${row.pet} is returned before then`,
  charged: (row, ledger) => {
    const fee = pets.find(p => p.name === row.pet)?.Fee || 0, paid = sum(pledgeRows(ledger, row.pet, 'charged'));
    return `Charged on ${dateText(row.at)}, paid to the shelter account (simulated)${paid < fee ? `. Sponsors paid RM ${fmt(paid)} of the RM ${fmt(fee)} fee; the adopter paid the remaining RM ${fmt(fee - paid)}` : ''}`;
  },
  failed: () => `Charge failed: ${FAILED_RULE}. Not counted in the totals`,
  closed: () => 'Closed after a failed charge, never charged',
  cancelled: row => `Cancelled, never charged: ${row.why || 'on request'}`,
  lapsed: () => `Lapsed after ${LAPSE_DAYS} days without an adoption, never charged`,
};
const statusOf = row => (Object.hasOwn(PLEDGE_TEXT, row.status) ? row.status : 'pledged');
const pledgeText = (row, ledger) => PLEDGE_TEXT[statusOf(row)](row, ledger);
const pledgeRows = (ledger, name, status) => ledger.filter(row => row.pledge && row.pet === name && statusOf(row) === status);

/** Updates the original pledge rows, so the ledger never shows an old status beside a new one. */
function setStatus(rows, status, at, why) {
  for (const row of rows) Object.assign(row, {status, at, why});
}

/** Sets an animal's amount in a name -> amount record, leaving no entry for nothing. */
function setAmount(record, name, amount) {
  if (amount > 0) record[name] = amount; else delete record[name];
}

/**
 * Applies what only the passing of time decides: a pledge is charged once the return window after an adoption has
 * closed (a pledge whose charge failed is closed instead), and lapses when the animal is still waiting after LAPSE_DAYS.
 * @returns {string[]} what changed, in sentences for the status line
 */
function settle() {
  const state = load(), {pledges, ledger, outcomes} = state, t = now(), news = [];
  for (const [name, outcome] of Object.entries(outcomes)) {
    const closes = outcome.t + RETURN_DAYS * DAY;
    if (outcome.outcome !== 'adopted' || outcome.final || t < closes) continue;
    const due = pledgeRows(ledger, name, 'due'), failed = pledgeRows(ledger, name, 'failed');
    setStatus(due, 'charged', closes);
    setStatus(failed, 'closed', closes);
    delete pledges[name];
    outcome.final = true;
    news.push(`${name}'s return window closed${due.length ? `: the pledge of RM ${fmt(sum(due))} was charged` : ''}.${failed.length ? ` The pledge of RM ${fmt(sum(failed))} whose charge failed was closed and not charged.` : ''}`);
  }
  for (const row of ledger) {
    if (!row.pledge || statusOf(row) !== 'pledged' || !isAmount(row.t) || t < row.t + LAPSE_DAYS * DAY) continue;
    setStatus([row], 'lapsed', row.t + LAPSE_DAYS * DAY);
    setAmount(pledges, row.pet, (pledges[row.pet] || 0) - row.amount);
    news.push(`The pledge of RM ${fmt(row.amount)} for ${row.pet} lapsed after ${LAPSE_DAYS} days and was not charged.`);
  }
  return news.length && !save(state) ? [SAVE_FAILED] : news;
}

/**
 * Gifts when an animal leaves. Money is spent oldest gift first and what was spent stays with the animal. What is
 * unspent follows each gift's own choice: down the list, each animal taking no more than what is left of its goal, or
 * to the shelter's care fund. Money that no goal has room for goes to the care fund too.
 * Every row written here is marked `moved`: it is the same money again, so it does not count as raised.
 * @returns {{first: object | undefined, moves: {pet: string, amount: number}[], toFund: number, noRoom: number}}
 *   the first animal that received money, what each animal received, and what went to the care fund by choice and for lack of room
 */
function moveGifts(pet, outcome, spent, {funded, ledger, gone}, t) {
  const why = `Moved from ${pet.name}, who ${OUTCOMES[outcome].past}`, held = funded[pet.name] || 0, moves = [];
  let toSpend = spent, toFund = 0, noRoom = 0, first;
  delete funded[pet.name];
  /** Places an amount down the list and returns the lots it became; what found no room is a care-fund lot. */
  const place = amount => {
    const lots = [];
    let rest = amount;
    for (const next of pets) {
      const part = gone.includes(next.name) ? 0 : Math.min(rest, goalOf(next) - (funded[next.name] || 0));
      if (part <= 0) continue;
      funded[next.name] = (funded[next.name] || 0) + part;
      rest -= part;
      first ??= next;
      lots.push({pet: next.name, amount: part, t});
      const move = moves.find(m => m.pet === next.name);
      if (move) move.amount += part; else moves.push({pet: next.name, amount: part});
    }
    noRoom += rest;
    return rest ? [...lots, {pet: CARE_FUND, amount: rest, t}] : lots;
  };
  let tracked = 0;
  for (const row of ledger) {
    for (const lot of (row.lots || []).filter(l => l.pet === pet.name && !l.spent)) {
      const used = Math.min(toSpend, lot.amount), free = lot.amount - used, parts = used ? [{pet: pet.name, amount: used, spent: true, t}] : [];
      toSpend -= used;
      tracked += lot.amount;
      if (free && row.ifAdopted === 'fund') { parts.push({pet: CARE_FUND, amount: free, t}); toFund += free; }
      else if (free) parts.push(...place(free));
      row.lots.splice(row.lots.indexOf(lot), 1, ...parts);
    }
  }
  place(Math.max(0, held - tracked - toSpend));   // money on the goal that no stored gift accounts for moves down the list
  const add = (kind, name, amount, method) => ledger.push({id: newId(kind), pet: name, amount, method, moved: true, t});
  if (spent) add('S', pet.name, spent, `Already spent on ${pet.name}'s care, stays with ${pet.name}`);
  for (const move of moves) add('R', move.pet, move.amount, why);
  if (toFund) add('R', CARE_FUND, toFund, `${why}: the donor chose the shelter's care fund`);
  if (noRoom) add('R', CARE_FUND, noRoom, `${why}: every goal on the list is full`);
  return {first, moves, toFund, noRoom};
}

/**
 * Records what shelter staff confirmed for an animal and applies that outcome's rule to its gifts and pledges.
 * What it changed is kept, so "Undo last outcome" can put exactly that back.
 * @returns {{ok: boolean, target?: object}} whether it was stored, and the animal whose card should take focus
 */
function recordOutcome(pet, outcome, spent, note) {
  const state = load(), {funded, pledges, ledger, outcomes} = state, t = now(), name = pet.name;
  const undo = {pet: name, outcome, t, prev: outcomes[name] || null, gone: [...state.gone], funded: funded[name] || 0, pledged: pledges[name] || 0, rows: {}, moves: [], added: []};
  ledger.forEach((row, i) => {
    if (row.pledge && row.pet === name) undo.rows[i] = {status: statusOf(row), at: row.at, why: row.why};
    else if (row.lots?.some(lot => lot.pet === name && !lot.spent)) undo.rows[i] = {lots: structuredClone(row.lots)};
  });
  let target = pet;
  if (outcome === 'returned') {
    const failed = pledgeRows(ledger, name, 'failed');
    setStatus(pledgeRows(ledger, name, 'due'), 'pledged', t, `${name} ${OUTCOMES.returned.past}`);
    setStatus(failed, 'closed', t);
    setAmount(pledges, name, (pledges[name] || 0) - sum(failed));
    state.gone = state.gone.filter(other => other !== name);
  } else {
    if (outcome === 'adopted') setStatus(pledgeRows(ledger, name, 'pledged'), 'due', t);
    else {
      setStatus(pledgeRows(ledger, name, 'pledged'), 'cancelled', t, `${name} ${OUTCOMES[outcome].past}`);
      delete pledges[name];
    }
    state.gone.push(name);
    const size = ledger.length, moved = moveGifts(pet, outcome, Math.min(spent, funded[name] || 0), state, t);
    target = moved.first;
    undo.moves = moved.moves;
    undo.added = ledger.slice(size).map((row, i) => size + i);
  }
  for (const [i, was] of Object.entries(undo.rows)) if (ledger[i].pledge) was.after = statusOf(ledger[i]);
  outcomes[name] = note ? {outcome, t, note} : {outcome, t};
  state.undo = undo;
  if (!save(state)) return {ok: false};
  render();
  return {ok: true, target};
}

/** Why the last outcome can no longer be undone, or '' when it can. */
function undoBlocked({undo, ledger}) {
  if (Object.entries(undo.rows).some(([i, was]) => was.after && (!ledger[i] || statusOf(ledger[i]) !== was.after))) {
    return 'It can no longer be undone here: its pledge has since been charged, closed or lapsed.';
  }
  const later = ledger.some((row, i) => row.pet === undo.pet && !row.moved && !(i in undo.rows) && row.t >= undo.t);
  return later ? `It can no longer be undone here: ${undo.pet} has received a gift or a pledge since.` : '';
}

/**
 * Takes the last recorded outcome back: the animal, its gifts and its pledge are exactly as before, and the ledger
 * rows the outcome wrote stay in the ledger, marked as reversed.
 * @returns {boolean} false when it could not be stored
 */
function undoOutcome() {
  const state = load(), {undo, funded, pledges, ledger, outcomes} = state, t = now();
  ledger.forEach((row, i) => {
    const was = undo.rows[i];
    if (was) Object.assign(row, row.pledge ? {status: was.status, at: was.at, why: was.why} : {lots: was.lots});
    if (undo.added.includes(i)) row.reversed = t;
  });
  for (const move of undo.moves) setAmount(funded, move.pet, (funded[move.pet] || 0) - move.amount);
  setAmount(funded, undo.pet, undo.funded);
  setAmount(pledges, undo.pet, undo.pledged);
  state.gone = undo.gone;
  if (undo.prev) outcomes[undo.pet] = undo.prev; else delete outcomes[undo.pet];
  state.undo = null;
  return save(state);
}

/** The demo's failed charge: the pledge of an adopted animal is marked failed, by the rule the pledge dialog states. */
function failCharge(pet) {
  const state = load();
  setStatus(pledgeRows(state.ledger, pet.name, 'due'), 'failed', now());
  return save(state);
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
const raisedIn = ledger => ledger.reduce((total, row) => total + (row.moved || (row.pledge && statusOf(row) !== 'charged') ? 0 : row.amount), 0);

function renderStats(waiting, {ledger, gone, outcomes}) {
  const expected = waiting.reduce((total, p) => total + p.risk, 0);
  const left = pets.filter(p => gone.includes(p.name)).map(p => outcomes[p.name]?.outcome);
  const count = (words, match) => { const n = left.filter(match).length; return n ? [`${n} ${words}`] : []; };
  const away = [...count('went home', o => o !== 'transferred' && o !== 'died'), ...count('transferred', o => o === 'transferred'), ...count('died', o => o === 'died')];
  const gloss = waiting.length ? `about ${Math.round(expected)} of these ${waiting.length} animals are expected to still be waiting after 100 days` : '';
  $('#sp-stats').innerHTML = stat(waiting.length, 'animals in the shelter', away.join(', ')) + stat(expected.toFixed(1), 'expected to wait 100+ days', gloss) +
    stat(waiting.filter(p => p.risk > FLAG_ABOVE).length, 'flagged for a boost') + stat(`RM ${fmt(raisedIn(ledger))}`, 'raised so far', 'demo, no real money');
}

/** The adoption fee on a card: what is pledged of it and who pays the rest, and "sponsored" only once the whole fee is pledged. */
function feeLine(pet, pledged) {
  const name = esc(pet.name), full = pledged >= pet.Fee, when = `charged ${RETURN_DAYS} days after adoption, if the pet is not returned`;
  if (!pledged) return `<p class="fee">${icon('heart')} Adoption fee <b>RM ${pet.Fee}</b>. A sponsor can cover it and pays only if ${name} is adopted: ${when}.</p>`;
  return `<p class="fee">${icon(full ? 'check' : 'heart')} ${full ? `<b>Fee sponsored (RM ${pet.Fee}).</b> Interview and home check still apply.` : `Adoption fee <b>RM ${pet.Fee}</b>.`}
    <span class="pledged">${partLine(pledged, pet.Fee)}</span>
    <small>A pledge is ${when}, and lapses after ${LAPSE_DAYS} days if not adopted.</small></p>`;
}

function petCard(pet, {funded, pledges, outcomes}) {
  const i = pets.indexOf(pet), name = esc(pet.name), got = funded[pet.name] || 0, goal = goalOf(pet), done = got >= goal;
  const pledged = Math.min(pet.Fee, pledges[pet.name] || 0), percent = Math.round(pet.risk * 100), back = outcomes[pet.name];
  const feeText = pledged ? `Pledge toward the RM ${pet.Fee - pledged} still open` : `Cover the RM ${pet.Fee} adoption fee`;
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
      ${pet.Fee > pledged ? `<button class="ghost" data-fee="${i}" aria-label="${feeText} for ${name}">${feeText}</button>` : ''}
      ${pledged ? `<button class="ghost" data-unpledge="${i}" aria-label="Cancel my pledge for ${name}">Cancel my pledge</button>` : ''}
      ${staff ? `<button class="link staff" data-home="${i}" aria-label="Record outcome (shelter staff) for ${name}">Record outcome (shelter staff)</button>` : ''}</article>`;
}

/** What became of the animal a care gift was for, in one sentence for "Your gifts". */
function giftOutcome(row, {gone, outcomes}) {
  const outcome = outcomes[row.pet];
  if (outcome?.outcome === 'returned' && row.t <= outcome.t) return `${row.pet} was adopted, then returned to the shelter on ${dateText(outcome.t)}.`;
  if (!gone.includes(row.pet)) return `${row.pet} is still waiting. Unspent money stays with ${row.pet} while ${row.pet} waits.`;
  return `${row.pet} ${outcomeWord(outcome?.outcome)}${outcome ? ` on ${dateText(outcome.t)}` : ''}.`;
}

/** Where each ringgit of a care gift is now: "RM 30 spent on Bujang · RM 20 moved to Coco on 24 Dec". */
function whereNow(row) {
  const parts = new Map();
  for (const lot of row.lots) {
    const text = lot.spent ? `spent on ${lot.pet}` : lot.pet === CARE_FUND ? `given to the shelter's care fund on ${dayText(lot.t)}`
      : lot.pet === row.pet ? `with ${lot.pet}, not yet spent` : `moved to ${lot.pet} on ${dayText(lot.t)}`;
    parts.set(text, (parts.get(text) || 0) + lot.amount);
  }
  return [...parts].map(([text, amount]) => `RM ${fmt(amount)} ${text}`).join(' · ');
}

/** "Your gifts": every gift and pledge made on this device, newest first, with its date, what became of it and where the money is now. */
function renderMine(state) {
  const mine = state.ledger.filter(row => !row.moved).reverse();
  const item = row => `<li><span><b>RM ${fmt(row.amount)}</b> ${row.pledge ? 'pledged toward the adoption fee of' : 'for'} ${esc(row.pet)} · ${esc(dateText(row.t))} · ${esc(row.id)}</span>
    <small>${esc(row.pledge ? pledgeText(row, state.ledger) : giftOutcome(row, state))}</small>
    ${row.pledge || !row.lots.length ? '' : `<small class="where">${esc(whereNow(row))}</small>`}
    <span class="share"><button class="link" data-share="${state.ledger.indexOf(row)}" aria-label="Share that you ${row.pledge ? 'pledged for' : 'sponsored'} ${esc(row.pet)}">Share</button><small class="shared"></small></span></li>`;
  $('#sp-mine').innerHTML = !mine.length ? '' : `<h3>Your gifts</h3><p class="note">Kept in this browser only, so only this device sees the list. Sharing names the animal, never the amount.</p>
    <ul class="mine">${mine.slice(0, MINE_SHORT).map(item).join('')}</ul>
    ${mine.length > MINE_SHORT ? `<details><summary>Show ${mine.length - MINE_SHORT} earlier</summary><ul class="mine">${mine.slice(MINE_SHORT).map(item).join('')}</ul></details>` : ''}`;
}

/** Shares a gift with the device's share sheet, or copies the message and link; either way the row says what happened. */
async function shareGift(button) {
  const row = load().ledger[button.dataset.share], pet = pets.find(p => p.name === row.pet), kind = pet ? (pet.Type === 1 ? 'a dog' : 'a cat') : 'an animal';
  const text = `${row.pledge ? `I pledged toward the adoption fee of ${row.pet}` : `I sponsored ${row.pet}`}, ${kind} who needs a little extra help to find a home. Join me on Fur Boost.`;
  const url = `${location.origin}${location.pathname}#sponsor`;
  const copy = () => (navigator.clipboard ? navigator.clipboard.writeText(`${text} ${url}`) : Promise.reject(new Error('no clipboard')))
    .then(() => `Link copied with this message: “${text}”`, () => `Could not copy. The link is ${url}`);
  const result = await (navigator.share ? navigator.share({title: 'Fur Boost', text, url}).then(() => `Shared: “${text}”`, e => (e.name === 'AbortError' ? 'Not shared.' : copy())) : copy());
  if (button.isConnected) $('.shared', button.parentElement).textContent = result;
  announce(result);
}

/** The staff view: adoptions still inside their return window, the last outcome with its undo, and the control that moves the demo's date forward. */
function renderStaff(state, news) {
  const {ledger, outcomes, undo} = state, days = saved.clock();
  const pending = pets.filter(p => outcomes[p.name]?.outcome === 'adopted' && !outcomes[p.name].final);
  const blocked = undo ? undoBlocked(state) : '', note = o => (o?.note ? ` Staff note: ${esc(o.note)}` : '');
  $('#sp-staff').innerHTML = !staff ? '' : `<h3>Shelter staff (demo)</h3>
    <p class="note">Only shelter staff record outcomes; in production this view needs a staff sign-in. Each card above now has a “Record outcome” control.${days ? ` Demo date: <b>${esc(dateText(now()))}</b>, ${days} days simulated.` : ''}</p>
    ${pending.length ? `<ul class="pending">${pending.map(p => { const due = sum(pledgeRows(ledger, p.name, 'due')), t = outcomes[p.name].t, i = pets.indexOf(p), name = esc(p.name);
      return `<li><span><b>${name}</b> was adopted on ${esc(dateText(t))}. The return window closes on ${esc(dateText(t + RETURN_DAYS * DAY))}${due ? `, when the pledge of RM ${fmt(due)} is charged` : ''}.${note(outcomes[p.name])}</span>
        <span class="tools"><button class="link staff" data-back="${i}" aria-label="Record outcome (shelter staff) for ${name}">Record outcome (shelter staff)</button>
        ${due ? `<button class="link staff" data-fail="${i}" aria-label="Simulate a failed charge for ${name}">Simulate a failed charge</button>` : ''}</span></li>`; }).join('')}</ul>` : ''}
    ${undo ? `<p class="last">Last outcome: <b>${esc(undo.pet)}</b> ${esc(outcomeWord(undo.outcome))} on ${esc(dateText(undo.t))}.${note(outcomes[undo.pet])} ${esc(blocked)}</p>` : ''}
    <p id="sp-news">${esc(news.join(' '))}</p>
    <div class="actions">${undo && !blocked ? '<button class="ghost" id="sp-undo">Undo last outcome</button>' : ''}<button class="ghost" id="sp-later">Simulate ${RETURN_DAYS} days later</button></div>`;
}

function renderLedger(ledger) {
  const rows = [...ledger].reverse();
  const status = row => (row.reversed ? `Reversed on ${dateText(row.reversed)}: staff undid the outcome` : row.pledge ? pledgeText(row, ledger) : row.moved ? 'Same money, not counted again' : 'Shelter account (simulated)');
  $('#sp-ledger').innerHTML = !rows.length ? '' : `<h3>Transparent ledger</h3><table class="stack">
    <tr><th>Date</th><th>Receipt</th><th>Pet</th><th class="num">Amount</th><th>Method</th><th>Status</th></tr>
    ${(showAll ? rows : rows.slice(0, LEDGER_SHORT)).map(row => `<tr${row.reversed ? ' class="reversed"' : ''}><td>${esc(dateText(row.t))}</td><td>${esc(row.id)}</td><td>${esc(row.pet)}</td><td class="num">RM ${fmt(row.amount)}</td><td>${esc(row.method)}</td><td>${esc(status(row))}</td></tr>`).join('')}</table>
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
  if (news.length) announce(news.join(' '));
  listeners.forEach(fn => fn(waiting));
}

/** Moves keyboard focus to an animal's Sponsor button, to its card when the button is disabled, or to the list's first card. */
function focusCard(index) {
  const card = $(`#sp-list [data-card="${index}"]`) || $('#sp-list .card');
  ($('[data-pet]:not(:disabled)', card) || card).focus();
}

/**
 * A modal dialog: focus is trapped inside, Escape closes, the page behind is inert and does not scroll, and focus
 * returns to the button that opened it. The list is redrawn after a gift, so that button is found again by the animal's index.
 * @param {number} petIndex index of the animal the dialog is about
 * @returns {() => void} the function that closes the dialog
 */
function openDialog(html, petIndex) {
  const modal = $('#modal'), opener = document.activeElement;
  const behind = [...document.body.children].filter(el => el !== modal && el.id !== 'sp-live' && !el.inert);
  modal.classList.add('on');
  document.documentElement.classList.add('modal-open');
  behind.forEach(el => { el.inert = true; });
  modal.innerHTML = `<div class="card dialog" role="dialog" aria-modal="true" aria-labelledby="pay-title">${html}</div>`;
  const close = () => {
    modal.classList.remove('on'); modal.innerHTML = '';
    document.documentElement.classList.remove('modal-open');
    behind.forEach(el => { el.inert = false; });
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

/** Shows a dialog's error, ties it to the field it is about and moves focus there. */
function fieldError(field, message) {
  $('#pay-err').textContent = message;
  field.setAttribute('aria-invalid', 'true');
  field.setAttribute('aria-describedby', 'pay-err');
  (field.matches('fieldset') ? $('input:checked', field) || $('input:not(:disabled)', field) : field).focus();
}

/** Clears the error of the dialog's fields once one of them changes. */
function clearErrors(dialog) {
  dialog.addEventListener('input', () => {
    for (const field of $$('[aria-invalid]', dialog)) { field.removeAttribute('aria-invalid'); field.removeAttribute('aria-describedby'); }
    $('#pay-err', dialog).textContent = '';
  });
}

/** The amount chips of a dialog: the chosen one is pressed, for assistive technology and with a tick that does not rely on colour. */
const amountChip = (amount, label, chosen, cls = '') => `<button type="button" class="amt${cls}${chosen ? ' on' : ''}" data-amount="${amount}" aria-pressed="${chosen}">${icon('check', 'tick')}${label}</button>`;
function pressChip(chips, chosen) {
  for (const button of chips) {
    button.classList.toggle('on', button === chosen);
    button.setAttribute('aria-pressed', button === chosen);
  }
}

/**
 * Staff record what happened to an animal in two steps: choose the outcome with its rule in view, then confirm what
 * it will do to this animal's gifts and pledge. "Returned" is offered only for an adoption still inside its return window.
 */
function openOutcome(pet) {
  const name = esc(pet.name), index = pets.indexOf(pet), before = load(), away = before.gone.includes(pet.name);
  const got = before.funded[pet.name] || 0, pledged = before.pledges[pet.name] || 0;
  const close = openDialog('', index), dialog = $('#modal .dialog');
  clearErrors(dialog);
  const giftEffect = (outcome, spent) => {
    const preview = load();
    preview.gone.push(pet.name);
    const {moves, toFund, noRoom} = moveGifts(pet, outcome, spent, preview, now());
    return [`RM ${fmt(spent)} already spent stays with ${name}.`,
      moves.length && `RM ${fmt(sum(moves))} unspent moves down the list, only up to what is left of each goal: ${moves.map(m => `RM ${fmt(m.amount)} to ${esc(m.pet)}`).join(', ')}.`,
      toFund && `RM ${fmt(toFund)} unspent goes to the shelter's care fund, as its donors chose.`,
      noRoom && `RM ${fmt(noRoom)} unspent goes to the shelter's care fund, because every goal on the list is full.`].filter(Boolean).join(' ');
  };
  const effects = (outcome, spent, note) => [
    outcome === 'returned' ? `${name} goes back on the list.` : `${name} leaves the list.`,
    got && outcome !== 'returned' && giftEffect(outcome, spent),
    pledged && {adopted: `The pledge of RM ${fmt(pledged)} becomes due and is charged on ${esc(dateText(now() + RETURN_DAYS * DAY))}, unless ${name} is returned before then.`,
      returned: `The pledge of RM ${fmt(pledged)} is not charged and stands again.`}[outcome],
    pledged && outcome !== 'adopted' && outcome !== 'returned' && `The pledge of RM ${fmt(pledged)} is cancelled and never charged.`,
    note && `Staff note: ${esc(note)}`,
    'A wrong outcome can be taken back with “Undo last outcome” in the staff view.',
  ].filter(Boolean);
  const confirm = (outcome, spent, note) => {
    dialog.innerHTML = `${DEMO_LINE}<h3 id="pay-title">Confirm: ${name} ${OUTCOMES[outcome].past}</h3>
      <p>This goes into the public ledger and donors see it under “Your gifts”.</p>
      <ul class="pledge">${effects(outcome, spent, note).map(line => `<li>${icon('check')} ${line}</li>`).join('')}</ul>
      <div class="foot"><p id="pay-err" role="alert"></p>
        <div class="actions"><button class="act" id="pay-go">Confirm: ${OUTCOMES[outcome].label.toLowerCase()}</button><button class="ghost" id="pay-back">Back</button></div></div>`;
    $('#pay-back').onclick = () => choose(outcome, spent, note);
    $('#pay-back').focus();
    $('#pay-go').onclick = () => {
      const {ok, target} = recordOutcome(pet, outcome, spent, note);
      if (!ok) { $('#pay-err').textContent = `${SAVE_FAILED} The outcome was not recorded.`; return; }
      close();
      focusCard(target ? pets.indexOf(target) : -1);
      announce(`Outcome recorded: ${pet.name} ${OUTCOMES[outcome].past}.`);
    };
  };
  const choose = (picked, spent, note) => {
    dialog.innerHTML = `${DEMO_LINE}<h3 id="pay-title">Record outcome for ${name}</h3>
      <p class="staff-only">${icon('lock')} For shelter staff only. Donors and visitors cannot record an outcome.</p>
      <fieldset class="sp-outcomes" id="out-what" role="radiogroup" aria-labelledby="out-what-l" aria-required="true"><legend id="out-what-l">What happened to ${name}?</legend>
      ${Object.entries(OUTCOMES).map(([key, o]) => `<label><input type="radio" name="outcome" value="${key}" ${key === picked ? 'checked' : ''} ${(key === 'returned') === away ? '' : 'disabled'}>
        <span><b>${o.label}</b><small>${esc(o.rule(pet.name))}</small></span></label>`).join('')}</fieldset>
      ${got && !away ? `<label>Already spent on ${name}'s care, of the RM ${fmt(got)} given (RM) <input id="out-spent" type="number" min="0" max="${got}" value="${spent}"></label>` : ''}
      <label>Reason or note for the staff record (optional, up to ${NOTE_MAX} characters) <input id="out-note" type="text" maxlength="${NOTE_MAX}" value="${esc(note)}"></label>
      <div class="foot"><p id="pay-err" role="alert"></p>
        <div class="actions"><button class="act" id="pay-go">Continue</button><button class="ghost" id="pay-x">Cancel</button></div></div>`;
    $('#pay-x').onclick = close;
    ($('[name=outcome]:checked', dialog) || $('[name=outcome]:not(:disabled)', dialog)).focus();
    $('#pay-go').onclick = () => {
      const outcome = $('[name=outcome]:checked', dialog)?.value, used = $('#out-spent') ? +$('#out-spent').value : 0;
      if (!outcome) fieldError($('#out-what'), 'Choose an outcome first.');
      else if (used < 0 || used > got || used !== Math.round(used)) fieldError($('#out-spent'), `Enter a whole amount between RM 0 and RM ${fmt(got)}.`);
      else confirm(outcome, used, $('#out-note').value.trim().slice(0, NOTE_MAX));
    };
  };
  choose(away ? 'returned' : '', 0, '');
}

/**
 * Sponsors pledge toward the adoption fee, alone or together. Nothing is charged until the animal is adopted and the
 * return window has closed: then the shelter receives the fee it would have asked the adopter for. If the animal is
 * never adopted, is transferred or dies, the sponsor never pays.
 * Why the fee: inside the same rescuer, listings with no fee wait 100+ days less often (train/levers.py).
 */
function openPledge(pet) {
  const name = esc(pet.name), index = pets.indexOf(pet), had = Math.min(pet.Fee, saved.pledges()[pet.name] || 0), left = pet.Fee - had, modal = $('#modal');
  const close = openDialog(`${DEMO_LINE}<h3 id="pay-title">Pledge toward ${name}'s adoption fee</h3>
    <p>${name}'s shelter asks <b>RM ${pet.Fee}</b> from the adopter. Sponsors can pledge toward it together, and <b>RM ${left}</b> is still open. Once the whole fee is pledged, ${name} is listed as “Fee sponsored”.</p>
    <div class="amounts" role="group" aria-label="Amount to pledge">${[...PLEDGE_CHIPS.filter(a => a < left), left].map(a => amountChip(a, a === left ? `The rest: RM ${a}` : `RM ${a}`, a === left)).join('')}</div>
    <p id="pay-rest" class="rest"></p>
    <ul class="pledge"><li>${icon('check')} No adoption, no charge. Your pledge is charged ${RETURN_DAYS} days after adoption, if the pet is not returned: you pay <b>only on the day the return window closes</b>.</li>
    <li>${icon('check')} If ${name} is returned within those ${RETURN_DAYS} days, you are not charged and the pledge stands again. If ${name} is transferred or dies, it is cancelled.</li>
    <li>${icon('check')} You can cancel the pledge yourself until the adoption, and it lapses after ${LAPSE_DAYS} days if ${name} is not adopted.</li>
    <li>${icon('alert')} If the charge fails: ${FAILED_RULE}. A failed charge is never counted as raised.</li>
    <li>${icon('check')} The shelter still receives its fee, from sponsors instead of the adopter.</li>
    <li>${icon('check')} The shelter meets and screens the adopter exactly as before. Only who pays the fee changes.</li></ul>
    <label>Charge later with <select id="pay-m"><option>Card saved now, charged later (the charge can fail)</option><option>Bank e-mandate (direct debit)</option></select></label>
    <p class="note">Charging later needs a card authorisation or an e-mandate. FPX and DuitNow QR are pay-now, so they cannot be used for a pledge.</p>
    <p class="note">In PetFinder.my's past listings, animals of the same rescuer listed with no fee were still waiting after 100 days less often. That is a comparison, not an experiment; the table in How it works has the figures and their limits.</p>
    <div class="foot"><p id="pay-err" role="alert"></p>
      <div class="actions"><button class="act" id="pay-go"></button><button class="ghost" id="pay-x">Cancel</button></div></div>`, index);
  let amount = left;
  const chips = $$('.amt', modal);
  const show = () => {
    $('#pay-go').textContent = `Pledge RM ${amount} (demo)`;
    $('#pay-rest').textContent = `With this pledge: ${partLine(had + amount, pet.Fee)}`;
  };
  for (const button of chips) {
    button.onclick = () => { pressChip(chips, button); amount = +button.dataset.amount; show(); };
  }
  show();
  $('#pay-x').onclick = close;
  $('.amt.on', modal).focus();
  $('#pay-go').onclick = () => {
    const state = load(), id = newId('P'), t = now(), total = had + amount;
    state.pledges[pet.name] = (state.pledges[pet.name] || 0) + amount;
    state.ledger.push({id, pet: pet.name, amount, method: `Pledge for the adoption fee, ${$('#pay-m').value}`, pledge: true, status: 'pledged', t});
    if (!save(state)) { $('#pay-err').textContent = `${SAVE_FAILED} The pledge was not made.`; return; }
    $('.dialog', modal).innerHTML = `${DEMO_LINE}<h3 id="pay-title">Thank you!</h3><p>Pledge <b>${id}</b>: RM ${amount} toward ${name}'s adoption fee (demo), made on ${esc(dateText(t))}.</p>
      <p>${total >= pet.Fee ? `The whole fee is now pledged, so ${name} is listed as “Fee sponsored (RM ${pet.Fee})”. Interview and home check still apply.` : partLine(total, pet.Fee)}</p>
      <p>You are charged ${RETURN_DAYS} days after adoption, if the pet is not returned. Until the adoption you can cancel the pledge on ${name}'s card.</p>
      <div class="actions"><button class="act" id="pay-x">Done</button></div>`;
    $('#pay-x').onclick = close;
    $('#pay-x').focus();
    render();
    announce(`Pledge made: RM ${amount} toward ${pet.name}'s adoption fee. Nothing is charged yet.`);
  };
}

/** A sponsor takes the pledge back. Nothing was charged, so nothing is refunded; the ledger row says it was cancelled. */
function openCancel(pet) {
  const name = esc(pet.name), index = pets.indexOf(pet), pledged = saved.pledges()[pet.name] || 0;
  const close = openDialog(`${DEMO_LINE}<h3 id="pay-title">Cancel your pledge for ${name}?</h3>
    <p>Your pledge of <b>RM ${fmt(pledged)}</b> has not been charged, so there is nothing to refund. Without it the adopter pays that part of the fee again.</p>
    <div class="foot"><p id="pay-err" role="alert"></p>
      <div class="actions"><button class="act" id="pay-go">Cancel my pledge</button><button class="ghost" id="pay-x">Keep my pledge</button></div></div>`, index);
  $('#pay-x').onclick = close;
  $('#pay-x').focus();
  $('#pay-go').onclick = () => {
    const state = load();
    setStatus(pledgeRows(state.ledger, pet.name, 'pledged'), 'cancelled', now(), 'by the sponsor');
    delete state.pledges[pet.name];
    if (!save(state)) { $('#pay-err').textContent = `${SAVE_FAILED} The pledge still stands.`; return; }
    render();
    close();
    announce(`Pledge cancelled for ${pet.name}. Nothing was charged.`);
  };
}

const MAX_GIFT = 1000;

/** Demo checkout for care units. A gift is never larger than what is left to the animal's goal, and the donor decides where it goes if the animal leaves first. */
function openCheckout(pet) {
  const name = esc(pet.name), goal = goalOf(pet), left = goal - (saved.funded()[pet.name] || 0);
  const modal = $('#modal');
  const close = openDialog(`${DEMO_LINE}<h3 id="pay-title">Sponsor ${name}</h3>
    <p>${name} has a <b>${Math.round(pet.risk * 100)}%</b> chance of waiting more than 100 days. RM ${left} is still needed for a ${boostsFor(goal).join(' + ')} and extra care.</p>
    <div class="amounts units" role="group" aria-label="What to give">${UNITS.map(([a, unit]) => amountChip(a, `<b>${unit}</b><small>RM ${a}</small>`, a === 20)).join('')}
      ${left <= FINISH_UNDER && !UNITS.some(([a]) => a === left) ? amountChip(left, `<b>Finish ${name}'s goal</b><small>RM ${left}</small>`, false, ' finish') : ''}</div>
    <details class="other"><summary>Give another amount</summary><input id="amt-custom" type="number" min="1" max="${MAX_GIFT}" placeholder="RM" aria-label="Other amount in RM"></details>
    <fieldset class="sp-outcomes" id="pay-moved" role="radiogroup" aria-labelledby="pay-moved-l" aria-required="true"><legend id="pay-moved-l">If ${name} is adopted before this is spent (your choice, required)</legend>
      ${Object.entries(CONSENT).map(([key, text]) => `<label><input type="radio" name="moved" value="${key}"><span><b>${text[0].toUpperCase()}${text.slice(1)}</b></span></label>`).join('')}</fieldset>
    <label>Pay with <select id="pay-m"><option>${esc("Touch 'n Go eWallet (DuitNow QR)")}</option><option>FPX online banking</option><option>Card</option></select></label>
    <details class="other does"><summary>What a care gift does and does not do</summary>
      <p class="note">It pays for care while ${name} waits. The prices are examples: each shelter sets what a unit costs.</p>
      <p class="note">It does not shorten the wait by itself: in the listings, vet care does not go with a shorter wait, and a better cover and a waived fee do.</p>
      <p class="note">In production the payment goes straight to the shelter's own account; Fur Boost never holds funds.</p></details>
    <p class="note last">While ${name} waits, unspent money stays with ${name}, however long the wait. Your choice above also applies if ${name} is transferred or dies. The ledger shows every move.</p>
    <div class="foot"><p id="pay-cap" class="note" role="status"></p><p id="pay-err" role="alert"></p>
      <div class="actions"><button class="act" id="pay-go">Pay (demo)</button><button class="ghost" id="pay-x">Cancel</button></div></div>`, pets.indexOf(pet));
  clearErrors($('.dialog', modal));

  let amount = 20;
  const valid = () => amount >= 1 && amount <= MAX_GIFT && amount === Math.round(amount);
  const charged = () => Math.min(amount, left);
  const showCap = () => {
    $('#pay-cap').textContent = valid() && amount > left ? `Only RM ${left} is left to ${pet.name}'s goal, so this gift will be RM ${left}, not RM ${fmt(amount)}.` : '';
  };
  const presets = $$('.amt', modal);
  for (const button of presets) {
    button.onclick = () => { pressChip(presets, button); amount = +button.dataset.amount; $('#amt-custom').value = ''; showCap(); };
  }
  $('#amt-custom').oninput = e => { pressChip(presets, null); amount = +e.target.value; showCap(); };
  $('#amt-custom').onkeydown = e => {
    if (e.key !== 'Enter') return;
    e.preventDefault();   // the key must not also press the button that takes focus on the receipt
    $('#pay-go').click();
  };

  showCap();
  $('.amt.on', modal).focus();
  $('#pay-x').onclick = close;

  $('#pay-go').onclick = () => {
    const choice = $('[name=moved]:checked', modal)?.value;
    if (!valid()) {
      $('.other', modal).open = true;
      return fieldError($('#amt-custom'), `Enter a whole amount between RM 1 and RM ${fmt(MAX_GIFT)}.`);
    }
    if (!choice) return fieldError($('#pay-moved'), `Choose what happens to your gift if ${pet.name} is adopted before it is spent.`);
    const state = load(), paid = charged(), id = newId(''), t = now(), method = $('#pay-m').value;
    state.funded[pet.name] = (state.funded[pet.name] || 0) + paid;
    state.ledger.push({id, pet: pet.name, amount: paid, method, ifAdopted: choice, lots: [{pet: pet.name, amount: paid, t}], t});
    if (!save(state)) { $('#pay-err').textContent = `${SAVE_FAILED} The gift was not recorded, so no receipt was issued.`; return; }
    $('.dialog', modal).innerHTML = `${DEMO_LINE}<h3 id="pay-title">Thank you!</h3><p>Receipt <b>${id}</b>: RM ${paid} for ${name} (demo, no real charge).</p>
      <ul class="pledge" id="pay-receipt"><li>Date: ${esc(dateText(t))}</li><li>Paid with: ${esc(method)}</li>
        <li>If ${name} is adopted before this is spent: ${CONSENT[choice]}.</li></ul>
      ${paid < amount ? `<p id="pay-capped">You chose RM ${fmt(amount)}; only RM ${paid} was left to the goal, so RM ${paid} is all that was taken.</p>` : ''}
      <p>${state.funded[pet.name] >= goal ? `${name} is now fully funded.` : `RM ${goal - state.funded[pet.name]} to go for ${name}.`}</p>
      <p class="note">This demo issues no tax receipt. In Malaysia a cash gift is deductible, up to 10% of the donor's aggregate income, only when the shelter that receives it is approved by LHDN under subsection 44(6) and issues an official receipt.</p>
      <p class="note">“Your gifts” at the top of this tab shows where the money is and has a Share button; the shared message names ${name}, never the amount.</p>
      <div class="actions"><button class="act" id="pay-x">Done</button></div>`;
    $('#pay-x').onclick = close;
    $('#pay-x').focus();
    render();
  };
}

/** The staff view's own buttons: a failed charge, the undo of the last outcome and the demo's clock. Focus stays on a control of the same view. */
function onStaffClick(e) {
  const back = e.target.closest('[data-back]'), fail = e.target.closest('[data-fail]');
  const done = (ok, said, focus) => {
    render();
    ($(focus) || $('#sp-later')).focus();
    if (!ok) $('#sp-news').textContent = SAVE_FAILED;
    announce(ok ? [$('#sp-news').textContent, said].filter(Boolean).join(' ') : SAVE_FAILED);
  };
  if (back) openOutcome(pets[back.dataset.back]);
  else if (fail) {
    const pet = pets[fail.dataset.fail];
    done(failCharge(pet), `Charge failed for ${pet.name}'s pledge: ${FAILED_RULE}.`, `#sp-staff [data-back="${fail.dataset.fail}"]`);
  } else if (e.target.closest('#sp-undo')) {
    const {pet, outcome} = saved.undo(), index = pets.findIndex(p => p.name === pet);
    done(undoOutcome(), `Outcome undone: ${pet} no longer counts as ${OUTCOMES[outcome].label.toLowerCase()}. Gifts and pledges are as before.`, `#sp-list [data-card="${index}"] [data-pet]:not(:disabled)`);
  } else if (e.target.closest('#sp-later')) {
    done(store.set('fb_clock', saved.clock() + RETURN_DAYS), `The demo date is now ${dateText(now())}.`, '#sp-later');
  }
}

export function initSponsor(model) {
  pets = makeShelter(model);
  $('#sp-stats').insertAdjacentHTML('beforebegin', `<p class="note" id="sp-rules">A pledge for an adoption fee is charged ${RETURN_DAYS} days after adoption, if the pet is not returned. A care gift pays for care while its animal waits: unspent money stays with that animal for as long as it waits.</p>
    <div id="sp-mine" class="card"></div>`);
  $('#sp-ledger').insertAdjacentHTML('afterend', `<div id="sp-view" class="card"><label class="switch"><input type="checkbox" role="switch" id="sp-staff-on" ${staff ? 'checked' : ''}> <span>Shelter staff view (demo)</span></label>
    <p class="note">Off for donors and visitors. Switched on, each card gets a “Record outcome” control and the staff tools appear here.</p><div id="sp-staff"></div></div>`);
  document.body.insertAdjacentHTML('beforeend', '<p id="sp-live" class="sr" role="status"></p>');
  $('#sp-list').addEventListener('click', e => {
    const button = e.target.closest('[data-pet]'), home = e.target.closest('[data-home]'), fee = e.target.closest('[data-fee]'), mine = e.target.closest('[data-unpledge]');
    if (button) openCheckout(pets[button.dataset.pet]);
    if (fee) openPledge(pets[fee.dataset.fee]);
    if (mine) openCancel(pets[mine.dataset.unpledge]);
    if (home) openOutcome(pets[home.dataset.home]);
  });
  $('#sp-mine').addEventListener('click', e => {
    const button = e.target.closest('[data-share]');
    if (button) shareGift(button);
  });
  $('#sp-staff-on').addEventListener('change', e => {
    staff = e.target.checked;
    store.set('fb_staff', staff);
    render();
    announce(staff ? 'Shelter staff view is on: each card has a “Record outcome” control.' : 'Shelter staff view is off.');
  });
  $('#sp-staff').addEventListener('click', onStaffClick);
  $('#sp-ledger').addEventListener('click', e => {
    if (!e.target.closest('#sp-all')) return;
    showAll = !showAll;
    renderLedger(load().ledger);
    $('#sp-all').focus();
  });
  render();
}
