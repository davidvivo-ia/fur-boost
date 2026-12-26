/**
 * Sponsor a Long-Stayer: a demo shelter ranked by the model, with a demo checkout, pledges for the adoption fee, a public ledger, and a staff view
 * that records outcomes and spending, undoes outcomes newest first, simulates a failed charge with its second request, and corrects an adoption
 * recorded by mistake, with a refund when money was charged. The animal most at risk leads the list with its story, every animal
 * has a WhatsApp share, and "See it happen" plays a pledge, an adoption and the charge on one animal with the staff view's own functions.
 * The animals are synthetic and no real money moves; gifts are kept in this browser's storage.
 */
import {$, $$, ageText, chip, esc, fmt, icon, isRecord, isText, riskClass, stat, store} from './dom.js';
import {BREEDS} from './doctor.js';
import {portrait} from './portrait.js';
import {resetControl} from './reset.js';
import {caption, copy, shareLink, whatsappLink} from './quest.js';

const NAMES = ['Mochi', 'Bobby', 'Coco', 'Lucky', 'Oreo', 'Milo', 'Kiki', 'Snowy', 'Brownie', 'Tiger', 'Lily', 'Max', 'Putih', 'Comel',
  'Ginger', 'Rocky', 'Bella', 'Tompok', 'Luna', 'Bujang', 'Choco', 'Leo', 'Mimi', 'Sandy'];
const CARE_PER_DAY = 8;     // RM per shelter day
const EXTRA_DAYS = 60;      // extra days in care a long-stayer costs (both are editable in the Impact tab)
const SHOWN = 8;            // animals with a sponsor card
const FLAG_ABOVE = 0.4;     // risk above which an animal is flagged for a boost
const DAY = 86400000;       // milliseconds
const RETURN_DAYS = 14;     // an adopter can bring the animal back this long; a pledge is charged only after it
const LAPSE_DAYS = 90;      // a pledge lapses when the animal is not adopted within this many days
const GIFT_DAYS = 365;      // "12 months": a care gift still unspent with a waiting animal after this long moves as its sponsor chose
const LEDGER_SHORT = 6;     // ledger rows shown before "Show all"
const MINE_SHORT = 3;       // rows of "Your gifts" shown before the rest is unfolded
const UNDO_DEPTH = 10;      // recorded outcomes that can be undone, newest first
const CARE_FUND = 'Shelter care fund';   // where unspent money goes when its sponsor chose so, or when no other goal has room
const WHY_PARTS = 2;        // parts of the record named on the lead card as raising the estimate most
const FEW_PHOTOS = 2;       // a listing with this many photos or fewer is said to have "few photos"
const SHORT_WORDS = 30;     // a description under this many words is called short
const WHY_ABOVE = 0.01;     // a part is named only when it raises the estimate by more than one point
const DEMO_STEP_MS = 1400;  // pause between the three steps of "See it happen"; none when the visitor asked for reduced motion
const DEMO_METHOD = 'Card saved now, charged later (the charge can fail)';
const DEMO_LINE = '<p class="demo-line">Demo: no real money moves.</p>';

let pets = [];
let played = null;          // "See it happen": the animal it was last played on and its pledge's receipt, or what stopped it
let playing = false;        // its three steps are running
let showAll = false;        // the ledger shows every row
let receipts = 0;
const listeners = [];

/** Calls `fn(waiting)` with the animals still in the shelter, riskiest first, whenever the shelter is ranked or changes. */
export const onShelterChange = fn => listeners.push(fn);

const SAVE_FAILED = 'Could not save on this device.';
const STALE = 'Nothing was changed: the records on this device have changed since this view was drawn.';
const NOTE_MAX = 120;       // characters of the optional staff note on an outcome
const CONSENT = {next: 'move it to the next animal on the list', fund: "give it to the shelter's care fund"};

// Limits on what is read back from storage. Another page on the same address can write there, so a stored value is
// used only inside these limits: a sum never overflows, a date is always a date and no text is longer than the app writes.
const MAX_AMOUNT = 1000000;      // RM
const AHEAD_DAYS = 365;          // a stored time may lie this far past the demo date, and no further
const MAX_CLOCK = 3650;          // simulated days
const TEXT_MAX = 160;            // characters of a stored method or reason
const NAME_MAX = 40;             // characters of a stored name or receipt number
const isMoney = value => Number.isFinite(value) && value > 0 && value <= MAX_AMOUNT;
const isTime = value => Number.isFinite(value) && value >= 0 && value <= now() + AHEAD_DAYS * DAY;
const clip = (text, max = TEXT_MAX) => (text.length > max ? `${text.slice(0, max)}…` : text);

/** Money that went to one of the demo's animals or to the care fund. */
const isMove = move => isRecord(move) && (NAMES.includes(move.pet) || move.pet === CARE_FUND) && isMoney(move.amount);
/** A part of a care gift: where that money is now, since when, and whether it was spent there. A gift's lots always add up to the gift. */
const isLot = lot => isMove(lot) && isTime(lot.t);
const isOutcome = o => isRecord(o) && isText(o.outcome) && isTime(o.t);
/** A row carries money, except an `event` row: a dated record of something staff did that moved no money. */
const isLedgerRow = row => isRecord(row) && isText(row.id) && isText(row.pet) && isText(row.method) && (isMoney(row.amount) || (row.amount === 0 && row.event === true))
  && (row.t === undefined || isTime(row.t)) && (row.lots === undefined || (Array.isArray(row.lots) && row.lots.every(isLot)));

/**
 * What one recorded outcome changed, kept so it can be put back: every ledger row it touched (by position) with its
 * state before, the money it moved and the rows it added. A record of any other shape is ignored.
 */
const isUndo = u => isRecord(u) && NAMES.includes(u.pet) && Object.hasOwn(OUTCOMES, u.outcome) && isTime(u.t) && (u.prev === null || isOutcome(u.prev))
  && [u.funded, u.pledged].every(amount => amount === 0 || isMoney(amount)) && isRecord(u.rows)
  && Object.entries(u.rows).every(([i, was]) => /^\d+$/.test(i) && isRecord(was) && (isText(was.status) || (Array.isArray(was.lots) && was.lots.every(isLot))))
  && Array.isArray(u.moves) && u.moves.every(isMove) && Array.isArray(u.added) && u.added.every(Number.isInteger);

/** A stored name -> amount record, without the entries that are not one of the demo's animals with an amount inside the limits. */
const amountsOf = key => Object.fromEntries(Object.entries(store.get(key, {}, isRecord)).filter(([name, amount]) => NAMES.includes(name) && isMoney(amount)));

/** A ledger row with its texts cut to the lengths the app itself writes. */
function clipped(row) {
  return {...row, id: clip(row.id, NAME_MAX), pet: clip(row.pet, NAME_MAX), method: clip(row.method), why: isText(row.why) ? clip(row.why) : undefined};
}

/** What this screen keeps in the browser, each read with a shape check so an old, damaged or planted value cannot break the page. */
const saved = {
  funded: () => amountsOf('fb_fund'),
  pledges: () => amountsOf('fb_pledge'),
  gone: () => store.list('fb_home', name => NAMES.includes(name)),
  ledger: () => store.list('fb_ledger', isLedgerRow).map(clipped),
  outcomes: () => Object.fromEntries(Object.entries(store.get('fb_outcome', {}, isRecord)).filter(([name, o]) => NAMES.includes(name) && isOutcome(o))
    .map(([name, o]) => [name, {...o, note: isText(o.note) ? clip(o.note, NOTE_MAX) : undefined}])),
  /** The outcomes that can be undone, the newest last. A single record, as stored before there was a stack, is read as a stack of one. */
  undo: () => { const kept = store.get('fb_undo', []); return (Array.isArray(kept) ? kept : [kept]).filter(isUndo); },
  clock: () => store.get('fb_clock', 0, days => Number.isInteger(days) && days >= 0 && days <= MAX_CLOCK),
};
const KEYS = {ledger: 'fb_ledger', funded: 'fb_fund', pledges: 'fb_pledge', gone: 'fb_home', outcomes: 'fb_outcome', undo: 'fb_undo'};

/** The stored state. A care gift whose lots are missing or do not add up to the gift is read as resting with its animal. */
function load() {
  const state = Object.fromEntries(Object.keys(KEYS).map(part => [part, saved[part]()]));
  for (const row of state.ledger) {
    if (row.pledge || row.moved || row.refund || row.event || (row.lots && sum(row.lots) === row.amount)) continue;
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

/** The demo's date: today plus the days added with the staff view's "Simulate ... later" controls. */
const now = () => Date.now() + saved.clock() * DAY;
/** "24 Dec 2026", the same on every device. */
const dateText = t => (isTime(t) ? new Date(t).toLocaleDateString('en-GB', {day: 'numeric', month: 'short', year: 'numeric'}) : '');
const newId = kind => `FB-${kind}${(Date.now() + receipts++).toString(36).toUpperCase().slice(-5)}`;
/** A receipt number in markup: it never breaks across two lines. */
const receipt = id => `<span class="rid">${esc(id)}</span>`;

/** The animals that have not left, riskiest first. */
const waitingPets = () => { const gone = saved.gone(); return pets.filter(p => !gone.includes(p.name)); };

/** A linear congruential generator, seeded so every visitor sees the same demo shelter. */
function seededRandom(seed) {
  let s = seed;
  return () => (s = (s * 1664525 + 1013904223) % 4294967296) / 4294967296;
}

/**
 * One part of the record the model's estimate leans on, in plain words that fit after "is raised most by". It names what the
 * record says (no photos, the age), never a cause: the model compares listings, it does not know why an animal waits.
 * @param {string} label a label of model.explain()
 */
function whyPhrase(pet, label) {
  const name = pet.name, its = `${name}'s`;
  const phrases = {
    'Age': `${its} age (${ageText(pet.Age)})`,
    'Breed': `${its} breed`,
    'Colour, size and fur': `${its} colour, size and fur`,
    'Gender and group size': pet.Quantity > 1 ? 'the number of animals in the listing' : `${name} being ${pet.Gender === 1 ? 'male' : 'female'}`,
    'Health and care': `${its} health and care record`,
    'Fee': pet.Fee > 0 ? `the adoption fee of RM ${pet.Fee}` : 'a listing with no adoption fee',
    'State': `where ${name} is listed`,
    'Photos and videos': pet.photos === 0 ? 'a listing with no photos' : pet.photos <= FEW_PHOTOS ? `a listing with few photos (${pet.photos})` : 'the number of photos and videos',
    'Description': pet.desc_words < SHORT_WORDS ? 'a short description' : 'the description',
    'Name': 'the name in the listing',
    'Cover photo': 'the cover photo',
  };
  return phrases[label] || label.toLowerCase();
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
      videos: 0, desc_words: Math.floor(r() * 120), has_name: 1,
      text_score: model.meta.text_score_mean,   // demo animals have no text or photo, so the text score is the average one
    };
  });
  for (const pet of made) {
    pet.risk = model.risk(pet); pet.need = model.needRisk(pet); pet.days = model.curve(pet).days;
    pet.why = model.explain(pet).parts.filter(part => part.delta > WHY_ABOVE).slice(0, WHY_PARTS).map(part => whyPhrase(pet, part.label));
  }
  return made.sort((a, b) => b.risk - a.risk);
}

/**
 * The goal is priced from the animal, not from how its listing is written: need x expected extra days in care x daily cost,
 * rounded to RM 10. `need` ignores photos, description and name, so a worse listing can never ask for more money.
 */
export const goalOf = pet => Math.max(30, Math.round(pet.need * EXTRA_DAYS * CARE_PER_DAY / 10) * 10);

const sum = rows => rows.reduce((total, row) => total + row.amount, 0);

/** An animal's care money by its lots: what rests with it unspent, and what was spent on it since it was last put on the list. */
function careOf(name, {ledger, outcomes}) {
  const lots = ledger.flatMap(row => row.lots || []).filter(lot => lot.pet === name), since = outcomes[name]?.t ?? 0;
  return {unspent: sum(lots.filter(lot => !lot.spent)), spent: sum(lots.filter(lot => lot.spent && lot.t >= since))};
}

/**
 * What shelter staff can record for an animal, and the rule each outcome applies to gifts and pledges.
 * `past` completes "NAME ..." in the ledger, `said` in the confirm step; `rule` is shown in the staff dialog before anything is recorded.
 */
const OUTCOMES = {
  adopted: {label: 'Adopted', past: 'was adopted', said: 'was adopted', rule: name => `Gifts already spent stay with ${name}. Unspent gifts move as each sponsor chose: to the next animal on the list, only up to what is left of that animal's goal, or to the shelter's care fund. A pledge becomes due and is charged after a ${RETURN_DAYS}-day return window.`},
  returned: {label: 'Returned after adoption', past: 'was returned to the shelter', said: 'was returned to the shelter', rule: name => `Only within ${RETURN_DAYS} days of an adoption: the pledge is not charged and stands again, also when its charge had failed, and ${name} is back on the list. Gifts that already moved on stay where they are.`},
  transferred: {label: 'Transferred', past: 'was transferred to another shelter', said: 'was transferred to another shelter', rule: () => 'A pledge is cancelled and never charged. Gifts already spent stay; unspent gifts move on by the same rule.'},
  died: {label: 'Died', past: 'died', said: 'has died', rule: () => 'A pledge is cancelled and never charged. Gifts already spent stay; unspent gifts move on by the same rule.'},
};
const outcomeWord = key => OUTCOMES[key]?.past || 'was adopted';

/** "RM 20 of RM 150 pledged. The adopter pays the remaining RM 130 unless more is pledged." */
const partLine = (pledged, fee) => `RM ${fmt(pledged)} of RM ${fmt(fee)} pledged. ${pledged < fee ? `The adopter pays the remaining RM ${fmt(fee - pledged)} unless more is pledged.` : 'The adopter pays no fee.'}`;
/** Who bears the loss when a charge fails; `unpaid` is the amount in words, as in "the unpaid RM 70". */
const failedRule = unpaid => `the adopter owes nothing more; the shelter absorbs ${unpaid} and can ask the sponsor once more`;
const unpaidText = amount => `the unpaid RM ${fmt(amount)}`;

/** What the ledger says about a pledge row, by its status. A pledge counts as raised only while it is charged. */
const PLEDGE_TEXT = {
  pledged: row => (row.why ? `Not charged: ${row.why}. The pledge stands again` : 'Not charged yet'),
  due: row => `Due: charged on ${dateText(row.at + RETURN_DAYS * DAY)} unless ${row.pet} is returned before then`,
  charged: (row, ledger) => {
    const fee = pets.find(p => p.name === row.pet)?.Fee || 0, paid = sum(pledgeRows(ledger, row.pet, 'charged'));
    const unpaid = sum(ledger.filter(other => other.pledge && other.pet === row.pet && other.asked !== 'paid' && isTime(other.failedAt))), rest = fee - paid - unpaid;
    return `Charged on ${dateText(row.at)}${row.asked ? ' at the second request, after the first charge failed' : ''}, paid to the shelter account (simulated)${paid < fee ? `. Sponsors paid RM ${fmt(paid)} of the RM ${fmt(fee)} fee` : ''}${
      paid < fee && rest > 0 ? `; the adopter paid the remaining RM ${fmt(rest)}` : ''}${unpaid ? `; RM ${fmt(unpaid)} is unpaid after a failed charge` : ''}`;
  },
  failed: row => `Charge failed: ${failedRule(unpaidText(row.amount))}. Not counted in the totals`,
  closed: row => (row.asked ? `Closed: the second request was not paid either. Never charged; the shelter absorbed RM ${fmt(row.amount)}`
    : 'Closed, never charged: the charge had failed when staff corrected the adoption'),
  refunded: row => `Charged on ${dateText(row.chargedAt)}, refunded on ${dateText(row.at)}: staff corrected the outcome. Not counted in the totals`,
  cancelled: row => `Cancelled, never charged: ${row.why || 'on request'}`,
  lapsed: row => (row.why ? `Lapsed after ${LAPSE_DAYS} days from the pledge, never charged: ${row.why} after an adoption and was not adopted again`
    : `Lapsed after ${LAPSE_DAYS} days without an adoption, never charged`),
};
const statusOf = row => (Object.hasOwn(PLEDGE_TEXT, row.status) ? row.status : 'pledged');
const pledgeText = (row, ledger) => PLEDGE_TEXT[statusOf(row)](row, ledger);
const pledgeRows = (ledger, name, status) => ledger.filter(row => row.pledge && row.pet === name && statusOf(row) === status);

/**
 * Writes a pledge toward an animal's adoption fee: one ledger row, not charged yet.
 * @returns {{id: string, t: number} | null} its receipt number and date, or null when the browser could not store it
 */
function makePledge(pet, amount, method) {
  const state = load(), id = newId('P'), t = now();
  state.pledges[pet.name] = (state.pledges[pet.name] || 0) + amount;
  state.ledger.push({id, pet: pet.name, amount, method: `Pledge for the adoption fee, ${method}`, pledge: true, status: 'pledged', t});
  return save(state) ? {id, t} : null;
}

/** Moves the demo's date forward. @returns {boolean} false when the date is past the demo's range or could not be stored */
function advanceClock(add) {
  const days = saved.clock() + add;
  return days <= MAX_CLOCK && store.set('fb_clock', days);
}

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
 * closed (a pledge whose charge failed stays open for the second request), a pledge lapses when the animal is still
 * waiting after LAPSE_DAYS, and a care gift still unspent with a waiting animal after GIFT_DAYS moves as its sponsor chose.
 * @returns {string[]} what changed, in sentences for the status line
 */
function settle() {
  const state = load(), {pledges, ledger, outcomes} = state, t = now(), news = [];
  for (const [name, outcome] of Object.entries(outcomes)) {
    const closes = outcome.t + RETURN_DAYS * DAY;
    if (outcome.outcome !== 'adopted' || outcome.final || t < closes) continue;
    const due = pledgeRows(ledger, name, 'due'), failed = sum(pledgeRows(ledger, name, 'failed'));
    setStatus(due, 'charged', closes);
    delete pledges[name];
    outcome.final = true;
    news.push(`${name}'s return window closed${due.length ? `: the pledge of RM ${fmt(sum(due))} was charged` : ''}.${failed ? ` The charge of RM ${fmt(failed)} failed: ${failedRule(unpaidText(failed))}.` : ''}`);
  }
  for (const row of ledger) {
    if (!row.pledge || statusOf(row) !== 'pledged' || !isTime(row.t) || t < row.t + LAPSE_DAYS * DAY) continue;
    setStatus([row], 'lapsed', row.t + LAPSE_DAYS * DAY, row.why);   // a pledge that stood again after a return keeps saying so
    setAmount(pledges, row.pet, (pledges[row.pet] || 0) - row.amount);
    news.push(`The pledge of RM ${fmt(row.amount)} for ${row.pet} lapsed after ${LAPSE_DAYS} days and was not charged.`);
  }
  for (const pet of pets) {
    if (state.gone.includes(pet.name)) continue;
    const {moves, toFund, noRoom} = moveGifts(pet.name, `Moved from ${pet.name} after 12 months unspent`, 0, state, t, false);
    const moved = sum(moves) + toFund + noRoom;
    if (moved) news.push(`RM ${fmt(moved)} given for ${pet.name} was still unspent after 12 months and moved as its sponsors chose.`);
  }
  return news.length && !save(state) ? [SAVE_FAILED] : news;
}

/**
 * Moves care gifts away from an animal. When it leaves the list, money is spent oldest gift first and what was spent,
 * then or earlier with "Record spending", stays with the animal; when it keeps waiting, only the gifts that rested with it for GIFT_DAYS move. What moves
 * follows each gift's own choice: down the list, each other animal taking no more than what is left of its goal, or
 * to the shelter's care fund. Money that no other goal has room for goes to the care fund too.
 * Every row written here is marked `moved`: it is the same money again, so it does not count as raised.
 * @param {string} why how the ledger rows start, as in "Moved from Coco, who was adopted"
 * @returns {{first: object | undefined, moves: {pet: string, amount: number}[], toFund: number, noRoom: number}}
 *   the first animal that received money, what each animal received, and what went to the care fund by choice and for lack of room
 */
function moveGifts(name, why, spent, {funded, ledger, gone, outcomes}, t, leaving = true) {
  const held = funded[name] || 0, moves = [], spentBefore = careOf(name, {ledger, outcomes}).spent;
  let toSpend = spent, toFund = 0, noRoom = 0, tracked = 0, first;
  /** Places an amount down the list and returns the lots it became; what found no room is a care-fund lot. */
  const place = amount => {
    const lots = [];
    let rest = amount;
    for (const next of pets) {
      const part = next.name === name || gone.includes(next.name) ? 0 : Math.min(rest, goalOf(next) - (funded[next.name] || 0));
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
  for (const row of ledger) {
    for (const lot of (row.lots || []).filter(l => l.pet === name && !l.spent && (leaving || t >= l.t + GIFT_DAYS * DAY))) {
      const used = Math.min(toSpend, lot.amount), free = lot.amount - used, parts = used ? [{pet: name, amount: used, spent: true, t}] : [];
      toSpend -= used;
      tracked += lot.amount;
      if (free && row.ifAdopted === 'fund') { parts.push({pet: CARE_FUND, amount: free, t}); toFund += free; }
      else if (free) parts.push(...place(free));
      row.lots.splice(row.lots.indexOf(lot), 1, ...parts);
    }
  }
  if (leaving) place(Math.max(0, held - spentBefore - tracked - toSpend));   // money on the goal that no stored gift accounts for moves down the list
  setAmount(funded, name, leaving ? 0 : held - tracked);
  const add = (kind, pet, amount, method) => ledger.push({id: newId(kind), pet, amount, method, moved: true, t});
  if (spent) add('S', name, spent, `Already spent on ${name}'s care, stays with ${name}`);
  for (const move of moves) add('R', move.pet, move.amount, why);
  if (toFund) add('R', CARE_FUND, toFund, `${why}: the sponsor chose the shelter's care fund`);
  if (noRoom) add('R', CARE_FUND, noRoom, `${why}: no other goal on the list has room`);
  return {first, moves, toFund, noRoom};
}
const leftWhy = (name, outcome) => `Moved from ${name}, who ${OUTCOMES[outcome].past}`;

/**
 * Records what shelter staff confirmed for an animal and applies that outcome's rule to its gifts and pledges.
 * What it changed is put on the undo stack, so "Undo last outcome" can put exactly that back.
 * @returns {{ok: boolean, target?: object}} whether it was stored, and the animal whose card should take focus
 */
function recordOutcome(pet, outcome, spent, note) {
  const state = load(), {funded, pledges, ledger, outcomes} = state, t = now(), name = pet.name;
  const undo = {pet: name, outcome, t, prev: outcomes[name] || null, funded: funded[name] || 0, pledged: pledges[name] || 0, rows: {}, moves: [], added: []};
  const size = ledger.length, before = JSON.stringify(ledger);
  ledger.forEach((row, i) => {
    if (row.pledge && row.pet === name) undo.rows[i] = {status: statusOf(row), at: row.at, why: row.why, failedAt: row.failedAt};
    else if (row.lots?.some(lot => lot.pet === name && !lot.spent)) undo.rows[i] = {lots: structuredClone(row.lots)};
  });
  let target = pet;
  if (outcome === 'returned') {
    // One rule for every pledge of a returned animal: it is not charged and stands again, also when its charge had failed.
    for (const row of pledgeRows(ledger, name, 'failed')) Object.assign(row, {status: 'pledged', at: t, why: `the charge failed and ${name} ${OUTCOMES.returned.past}`, failedAt: undefined});
    setStatus(pledgeRows(ledger, name, 'due'), 'pledged', t, `${name} ${OUTCOMES.returned.past}`);
    state.gone = state.gone.filter(other => other !== name);
  } else {
    if (outcome === 'adopted') setStatus(pledgeRows(ledger, name, 'pledged'), 'due', t);
    else {
      setStatus(pledgeRows(ledger, name, 'pledged'), 'cancelled', t, `${name} ${OUTCOMES[outcome].past}`);
      delete pledges[name];
    }
    state.gone.push(name);
    const moved = moveGifts(name, leftWhy(name, outcome), Math.min(spent, funded[name] || 0), state, t);
    target = moved.first;
    undo.moves = moved.moves;
  }
  // An outcome that changed no gift and no pledge still gets its dated row, so the ledger shows every recorded outcome.
  if (JSON.stringify(ledger) === before) ledger.push({id: newId('O'), pet: name, amount: 0, method: `Outcome recorded by staff: ${name} ${OUTCOMES[outcome].past}`, event: true, t});
  undo.added = ledger.slice(size).map((row, i) => size + i);
  for (const [i, was] of Object.entries(undo.rows)) if (ledger[i].pledge) was.after = statusOf(ledger[i]);
  outcomes[name] = note ? {outcome, t, note} : {outcome, t};
  state.undo = [...state.undo, undo].slice(-UNDO_DEPTH);
  if (!save(state)) return {ok: false};
  render();
  return {ok: true, target};
}

/** Why the newest outcome on the stack can no longer be undone, or '' when it can. Read from storage each time it is asked. */
function undoBlocked(undo, ledger) {
  const rows = Object.entries(undo.rows), gone = 'It can no longer be undone here: ';
  const fits = ([i, was]) => ledger[i] && (ledger[i].pledge ? isText(was.status) && ledger[i].pet === undo.pet : Array.isArray(was.lots) && !!ledger[i].lots);
  if (!rows.every(fits) || !undo.added.every(i => ledger[i]?.moved || ledger[i]?.event)) return `${gone}the ledger on this device no longer matches it.`;
  if (rows.some(([i, was]) => was.after && statusOf(ledger[i]) !== was.after)) return `${gone}its pledge has since been charged, cancelled, closed or lapsed.`;
  if (ledger.some((row, i) => row.pet === undo.pet && row.event && !row.reversed && row.t >= undo.t && !undo.added.includes(i))) return `${gone}a later outcome or correction for ${undo.pet} is in the ledger.`;
  if (ledger.some((row, i) => row.pet === undo.pet && !row.moved && !row.event && !(i in undo.rows) && row.t >= undo.t)) return `${gone}${undo.pet} has received a gift or a pledge since.`;
  return ledger.some((row, i) => row.moved && !row.reversed && row.t >= undo.t && !undo.added.includes(i)) ? `${gone}gifts have moved between animals or been spent since.` : '';
}

/**
 * Takes the newest recorded outcome back: the animal, its gifts and its pledge are exactly as before, and the ledger
 * rows the outcome wrote stay in the ledger, marked as reversed. The outcome recorded before it is then the newest.
 * @returns {boolean} false when it could not be stored
 */
function undoOutcome(state) {
  const {funded, pledges, ledger, outcomes} = state, undo = state.undo.pop(), t = now();
  ledger.forEach((row, i) => {
    const was = undo.rows[i];
    if (was) Object.assign(row, row.pledge ? {status: was.status, at: was.at, why: was.why, failedAt: was.failedAt} : {lots: was.lots});
    if (undo.added.includes(i)) row.reversed = t;
  });
  for (const move of undo.moves) setAmount(funded, move.pet, (funded[move.pet] || 0) - move.amount);
  setAmount(funded, undo.pet, undo.funded);
  setAmount(pledges, undo.pet, undo.pledged);
  state.gone = undo.outcome === 'returned' ? [...state.gone, undo.pet] : state.gone.filter(name => name !== undo.pet);
  if (undo.prev) outcomes[undo.pet] = undo.prev; else delete outcomes[undo.pet];
  return save(state);
}

/**
 * A staff action on the pledges of one animal that are in `status`. It is applied to the stored rows as they are now,
 * so a view drawn before another tab changed them changes nothing.
 * @returns {string} '' when it was stored, otherwise why not
 */
function changePledges(pet, status, change) {
  const state = load(), rows = pledgeRows(state.ledger, pet.name, status);
  if (!rows.length) return STALE;
  change(rows, state);
  return save(state) ? '' : SAVE_FAILED;
}

/**
 * The demo's failed charge: the pledge of an adopted animal is marked failed, by the rule the pledge dialog states.
 * The failure is dated on the day the charge is attempted, which is the day the return window closes.
 */
const failCharge = pet => changePledges(pet, 'due', (rows, {outcomes}) => {
  const attempted = outcomes[pet.name].t + RETURN_DAYS * DAY;
  for (const row of rows) Object.assign(row, {status: 'failed', at: attempted, failedAt: attempted});
});

/** The demo's second request for a failed charge: the sponsor pays after all, or the pledge is closed and the shelter absorbs it. */
const askAgain = (pet, paid) => changePledges(pet, 'failed', rows => { for (const row of rows) Object.assign(row, {status: paid ? 'charged' : 'closed', at: now(), asked: paid ? 'paid' : 'closed'}); });

/**
 * Corrects an adoption recorded by mistake, once its return window has closed, whatever became of the charge. It records
 * what it reverses: a charge is refunded on a new ledger row and the charged rows stay, marked refunded; when nothing
 * was charged a correction row without money is written instead. A failed charge still open is closed. The row carries
 * the reason staff gave, the animal is back on the list and nothing is deleted.
 * @returns {string} '' when it was stored, otherwise why not
 */
function correctAdoption(pet, note) {
  const state = load(), {ledger, outcomes} = state, name = pet.name, t = now(), charged = pledgeRows(ledger, name, 'charged');
  if (outcomes[name]?.outcome !== 'adopted' || !outcomes[name].final) return STALE;
  for (const row of charged) Object.assign(row, {status: 'refunded', chargedAt: row.at, at: t});
  setStatus(pledgeRows(ledger, name, 'failed'), 'closed', t);
  ledger.push(charged.length ? {id: newId('F'), pet: name, amount: sum(charged), method: 'Refund to the sponsor, staff corrected a charged outcome', why: note, refund: true, t}
    : {id: newId('C'), pet: name, amount: 0, method: 'Staff corrected an adoption recorded by mistake, nothing was charged so nothing is refunded', why: note, event: true, t});
  state.gone = state.gone.filter(other => other !== name);
  outcomes[name] = {outcome: 'corrected', t, note};
  return save(state) ? '' : SAVE_FAILED;
}

/**
 * Staff record money spent on the care of an animal that is still waiting: the oldest unspent gifts are marked spent,
 * so they stay with the animal and no longer move, and a dated ledger row says what it was for.
 * @returns {string} '' when it was stored, otherwise why not
 */
function recordSpending(pet, amount, what) {
  const state = load(), {ledger} = state, name = pet.name, t = now();
  if (state.gone.includes(name) || amount > careOf(name, state).unspent) return STALE;
  let rest = amount;
  for (const row of ledger) {
    for (const lot of (row.lots || []).filter(l => l.pet === name && !l.spent)) {
      const used = Math.min(rest, lot.amount);
      if (!used) continue;
      rest -= used;
      row.lots.splice(row.lots.indexOf(lot), 1, {pet: name, amount: used, spent: true, t}, ...(used < lot.amount ? [{...lot, amount: lot.amount - used}] : []));
    }
  }
  ledger.push({id: newId('S'), pet: name, amount, method: `Spent on ${name}'s care`, why: what, moved: true, t});
  return save(state) ? '' : SAVE_FAILED;
}
const boostsFor = goal => ['cover photo check', goal >= 120 && 'featured week', goal >= 200 && 'vet check'].filter(Boolean);

// A gift is asked for as one whole thing the animal gets, never as a bare amount: in a study with 8,673 people a whole
// monthly unit raised 57% more than asking for cash, and a small daily unit raised less (Epperson, reported by the
// Chronicle of Philanthropy). Example prices; each shelter sets its own.
const UNITS = [[10, 'A deworming dose'], [20, 'A week of food'], [50, 'A vaccination']];
const FINISH_UNDER = 50;   // a goal this close gets a one-tap "finish it" unit
const PLEDGE_CHIPS = [20, 50];   // part pledges toward the adoption fee; the rest of the fee is always offered too

/** The words a sponsor sees for the model's risk band; the percentage is kept beside it in small print. */
const WAIT_LABEL = {lo: 'Likely to find a home sooner', mid: 'May wait 100+ days', hi: 'Likely to wait 100+ days'};

/** New money only: a pledge counts while it is charged, and a row that moves, spends or refunds money never does. */
const raisedIn = ledger => ledger.reduce((total, row) => total + (row.moved || row.refund || (row.pledge && statusOf(row) !== 'charged') ? 0 : row.amount), 0);

function renderStats(waiting, {ledger, gone, outcomes}) {
  const expected = waiting.reduce((total, p) => total + p.risk, 0);
  const left = pets.filter(p => gone.includes(p.name)).map(p => outcomes[p.name]?.outcome);
  const count = (words, match) => { const n = left.filter(match).length; return n ? [`${n} ${words}`] : []; };
  const away = [...count('adopted', o => o !== 'transferred' && o !== 'died'), ...count('transferred', o => o === 'transferred'), ...count('died', o => o === 'died')];
  const flagged = waiting.filter(p => p.risk > FLAG_ABOVE).length, shown = Math.min(SHOWN, waiting.length);
  const gloss = waiting.length ? `about ${Math.round(expected)} of these ${waiting.length} animals are expected to still be waiting after 100 days` : '';
  $('#sp-stats').innerHTML = stat(waiting.length, 'animals in the shelter', away.join(', ')) + stat(expected.toFixed(1), 'expected to wait 100+ days', gloss) +
    stat(flagged, 'flagged for a boost', flagged > shown ? `the ${shown} most likely to wait are shown above` : '') + stat(`RM ${fmt(raisedIn(ledger))}`, 'raised so far');
}

/** The adoption fee on a card: what is pledged of it and who pays the rest, and "sponsored" only once the whole fee is pledged. */
function feeLine(pet, pledged) {
  const name = esc(pet.name), full = pledged >= pet.Fee, when = `charged ${RETURN_DAYS} days after adoption, if the pet is not returned`;
  if (!pledged) return `<p class="fee">${icon('heart')} Adoption fee <b>RM ${pet.Fee}</b>. A sponsor can cover it and pays only if ${name} is adopted: ${when}.</p>`;
  return `<p class="fee">${icon(full ? 'check' : 'heart')} ${full ? `<b>Fee sponsored (RM ${pet.Fee}).</b> Interview and home check still apply.` : `Adoption fee <b>RM ${pet.Fee}</b>.`}
    <span class="pledged">${partLine(pledged, pet.Fee)}</span>
    <small>A pledge is ${when}, and lapses after ${LAPSE_DAYS} days if not adopted.</small></p>`;
}

/**
 * The three steps of a pledge as a small timeline: Pledge, Adopted, Charged after the return window. A step that has
 * happened carries a tick and the word "done" for screen readers, so the state never rests on colour.
 * @param {(string | boolean)[]} done for each step: false, true, or a short text of when or how much
 */
function timeline(name, done) {
  const steps = ['Pledge', 'Adopted', `Charged after ${RETURN_DAYS} days`];
  return `<ol class="sp-steps" aria-label="The pledge for ${esc(name)}, step by step">${steps.map((step, i) =>
    `<li${done[i] ? ' class="done"' : ''}><span class="dot" aria-hidden="true">${done[i] ? icon('check') : i + 1}</span><span>${step}${done[i] ? '<span class="sr"> (done)</span>' : ''}${
      isText(done[i]) ? `<small>${esc(done[i])}</small>` : ''}</span></li>`).join('')}</ol>`;
}

/** Why an animal is on the list again, when staff recorded that. */
const BACK_LINE = {
  returned: t => `Returned to the shelter on ${dateText(t)} after an adoption, and waiting again.`,
  corrected: t => `Back on the list since ${dateText(t)}: staff corrected an adoption that was recorded by mistake.`,
};

/** One animal's card. The animal at the top of the list is the `lead`: a wide card with why it may wait and what a gift buys. */
function petCard(pet, {funded, pledges, outcomes, ledger}, lead) {
  const i = pets.indexOf(pet), name = esc(pet.name), got = funded[pet.name] || 0, goal = goalOf(pet), done = got >= goal, care = careOf(pet.name, {ledger, outcomes});
  const staffTool = (data, label) => `<button class="link staff" data-${data}="${i}" aria-label="${label} for ${name}">${label}</button>`;
  const pledged = Math.min(pet.Fee, pledges[pet.name] || 0), percent = Math.round(pet.risk * 100), back = outcomes[pet.name];
  const feeText = pledged ? `Pledge toward the RM ${pet.Fee - pledged} still open` : `Cover the RM ${pet.Fee} adoption fee`;
  const [unitPrice, unit] = UNITS[1];
  return `<article class="card pet${lead ? ' lead' : ''}" data-card="${i}" tabindex="-1">${portrait(pet, 'banner')}<div class="pet-body">
      ${lead ? '<span class="eyebrow">Most likely to wait this week</span>' : ''}
      <div class="pet-head"><div><b>${name}</b><small>${pet.Type === 1 ? 'Dog' : 'Cat'} · ${ageText(pet.Age)} · about ${Math.round(pet.days)} days expected</small></div></div>
      <p class="wait">${chip(pet.risk, WAIT_LABEL[riskClass(pet.risk)])} <small title="The model's estimate that ${name} is still waiting after 100 days">${percent}% chance</small></p>
      ${back && BACK_LINE[back.outcome] ? `<p class="fee">${icon('alert')} ${esc(BACK_LINE[back.outcome](back.t))}</p>` : ''}
      ${lead ? `<ul class="story">${pet.why.length ? `<li><span>Why ${name} may wait</span> The model's estimate is raised most by ${esc(pet.why.join(' and by '))}.</li>` : ''}
        <li><span>What RM ${unitPrice} buys</span> ${unit} for ${name}.</li></ul>` : ''}
      <div class="tags" aria-label="The goal covers extra care and">${boostsFor(goal).map(b => `<span>${b}</span>`).join('')}<span>extra care</span></div>
      <div><div class="goal"><span><b>RM ${fmt(got)}</b> raised</span><span>goal RM ${fmt(goal)}</span></div>
      <div class="meter" role="img" aria-label="RM ${got} of RM ${goal} raised"><i style="width:${Math.min(100, got / goal * 100)}%"></i></div>
      ${care.spent ? `<small class="spent">RM ${fmt(care.spent)} of it spent on ${name}'s care so far.</small>` : ''}</div>
      ${pet.Fee > 0 ? feeLine(pet, pledged) + timeline(pet.name, [pledged > 0 && `RM ${fmt(pledged)}`, false, false]) : ''}
      ${got && !done && goal - got <= FINISH_UNDER ? `<p class="finish">${icon('check')} <b>RM ${goal - got}</b> completes ${name}'s goal.</p>` : ''}
      <button class="act" data-pet="${i}" ${done ? 'disabled' : ''}>${done ? `${icon('check')} Fully funded` : `Sponsor ${name}`}</button>
      ${pet.Fee > pledged ? `<button class="ghost" data-fee="${i}" aria-label="${feeText} for ${name}">${feeText}</button>` : ''}
      ${pledgeRows(ledger, pet.name, 'pledged').map(row => `<button class="ghost rid" data-unpledge="${i}" data-id="${esc(row.id)}" aria-label="Cancel pledge ${esc(row.id)} of RM ${fmt(row.amount)} for ${name}">Cancel pledge ${esc(row.id)}</button>`).join('')}
      <p class="share-row"><a class="link wa" href="${esc(whatsappLink(pet))}" target="_blank" rel="noopener noreferrer" aria-label="Share ${name} on WhatsApp">${icon('share')} Share on WhatsApp</a>
        <button class="link" data-caption="${i}" aria-label="Copy the caption for ${name}">Copy caption</button><small class="shared"></small></p>
      ${staff ? staffTool('home', 'Record outcome (shelter staff)') : ''}${staff && care.unspent ? staffTool('spend', 'Record spending (shelter staff)') : ''}</div></article>`;
}

/** What became of the animal a care gift was for, in one sentence for "Your gifts". */
function giftOutcome(row, {gone, outcomes}) {
  const outcome = outcomes[row.pet];
  if (outcome?.outcome === 'returned' && row.t <= outcome.t) return `${row.pet} was adopted, then returned to the shelter on ${dateText(outcome.t)}.`;
  if (!gone.includes(row.pet)) return `${row.pet} is still waiting. After 12 months unspent money moves as you chose.`;
  return `${row.pet} ${outcomeWord(outcome?.outcome)}${outcome ? ` on ${dateText(outcome.t)}` : ''}.`;
}

/** Where each ringgit of a care gift is now: "RM 30 spent on Bujang · RM 20 moved to Coco on 24 Dec 2026". */
function whereNow(row) {
  const parts = new Map();
  for (const lot of row.lots) {
    const text = lot.spent ? `spent on ${lot.pet}` : lot.pet === CARE_FUND ? `given to the shelter's care fund on ${dateText(lot.t)}`
      : lot.pet === row.pet ? `with ${lot.pet}, not yet spent` : `moved to ${lot.pet} on ${dateText(lot.t)}`;
    parts.set(text, (parts.get(text) || 0) + lot.amount);
  }
  return [...parts].map(([text, amount]) => `RM ${fmt(amount)} ${text}`).join(' · ');
}

/** The animal a gift or pledge was for, when it is one of the app's own: only then is there anything to share. */
const petOf = row => pets.find(p => p.name === row.pet);
/** A gift or a pledge a sponsor made, not a row the shelter's own records wrote. */
const isGiven = row => !row.moved && !row.refund && !row.event;

/** "Your gifts": every gift and pledge made on this device, newest first, with its date, what became of it and where the money is now. */
function renderMine(state) {
  const mine = state.ledger.filter(isGiven).reverse();
  const item = row => `<li><span><b>RM ${fmt(row.amount)}</b> ${row.pledge ? 'pledged toward the adoption fee of' : 'for'} ${esc(row.pet)} · ${esc(dateText(row.t))} · ${receipt(row.id)}</span>
    <small>${esc(row.pledge ? pledgeText(row, state.ledger) : giftOutcome(row, state))}</small>
    ${row.pledge || !row.lots.length ? '' : `<small class="where">${esc(whereNow(row))}</small>`}
    ${petOf(row) ? `<span class="share"><button class="link" data-share="${esc(row.id)}" aria-label="Share that you ${row.pledge ? 'pledged for' : 'sponsored'} ${esc(row.pet)}">Share</button><small class="shared"></small></span>` : ''}</li>`;
  $('#sp-mine').innerHTML = !mine.length ? '' : `<h3 tabindex="-1">Your gifts</h3><p class="note">Kept in this browser only, so only this device sees the list. Sharing names the animal, never the amount.</p>
    <ul class="mine">${mine.slice(0, MINE_SHORT).map(item).join('')}</ul>
    ${mine.length > MINE_SHORT ? `<details><summary>Show ${mine.length - MINE_SHORT} earlier</summary><ul class="mine">${mine.slice(MINE_SHORT).map(item).join('')}</ul></details>` : ''}`;
}

/**
 * Shares a gift with the device's share sheet, or copies the message and link; either way the row says what happened.
 * The message is built from the app's own animal, never from the stored text, so nothing planted in storage is shared.
 */
async function shareGift(button) {
  const row = load().ledger.find(r => r.id === button.dataset.share && isGiven(r)), pet = row && petOf(row);
  if (!pet) return;
  const text = `${row.pledge ? `I pledged toward the adoption fee of ${pet.name}` : `I sponsored ${pet.name}`}, ${pet.Type === 1 ? 'a dog' : 'a cat'} who needs a little extra help to find a home. Join me on Fur Boost.`;
  const url = `${location.origin}${location.pathname}#sponsor`;
  const copy = () => (navigator.clipboard ? navigator.clipboard.writeText(`${text} ${url}`) : Promise.reject(new Error('no clipboard')))
    .then(() => `Link copied with this message: “${text}”`, () => `Could not copy. The link is ${url}`);
  const result = await (navigator.share ? navigator.share({title: 'Fur Boost', text, url}).then(() => `Shared: “${text}”`, e => (e.name === 'AbortError' ? 'Not shared.' : copy())) : copy());
  if (button.isConnected) $('.shared', button.parentElement).textContent = result;
  announce(result);
}

/** Copies an animal's caption and link, as a rescuer would post them, and says so on its card. */
async function copyCaption(button) {
  const pet = pets[button.dataset.caption];
  const result = await copy(`${caption(pet)} ${shareLink(pet)}`).then(() => `Caption and link copied for ${pet.name}.`, () => `Could not copy. The link is ${shareLink(pet)}`);
  if (button.isConnected) $('.shared', button.parentElement).textContent = result;
  announce(result);
}

/**
 * "See it happen": the three steps of a pledge played on one waiting animal whose fee is still open, with the same
 * functions the pledge dialog and the staff view use. So every step is a real row or status in the ledger, the outcome can
 * be undone or corrected like any other, and Reset demo clears it. The steps follow each other DEMO_STEP_MS apart, at once
 * when the visitor asked for reduced motion; the list cannot be used meanwhile, and the result is announced once, at the end.
 */
function playDemo() {
  const pet = waitingPets().find(p => p.Fee > (saved.pledges()[p.name] || 0));
  if (playing) return;
  if (!pet) { played = {problem: 'No waiting animal has an adoption fee still open, so there is nothing to play.'}; renderDemo(load()); announce(played.problem); return; }
  const amount = pet.Fee - (saved.pledges()[pet.name] || 0), pause = matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : DEMO_STEP_MS;
  const steps = [
    () => { const made = makePledge(pet, amount, DEMO_METHOD); if (made) { played = {name: pet.name, id: made.id, amount}; render(); } return !!made; },
    () => !saved.gone().includes(pet.name) && recordOutcome(pet, 'adopted', 0, 'Played with “See it happen”').ok,
    () => { const moved = advanceClock(RETURN_DAYS); if (moved) render(); return moved; },
  ];
  const locked = [$('#sp-list'), $('#sp-mine'), $('#sp-view')];
  const end = problem => {
    playing = false;
    for (const part of locked) part.inert = false;
    if (problem) played = {problem};
    renderDemo(load());
    announce(problem || `Played: RM ${fmt(amount)} was pledged toward ${pet.name}'s adoption fee, ${pet.name} was adopted, and the pledge was charged ${RETURN_DAYS} days later. Receipt ${played.id} is in the ledger.`);
  };
  const run = i => {
    if (!steps[i]()) return end(`The demo stopped at step ${i + 1} of ${steps.length}: the records on this device changed meanwhile or could not be saved. What it did before is in the ledger.`);
    renderDemo(load());
    if (i + 1 === steps.length) end('');
    else if (pause) setTimeout(run, pause, i + 1);
    else run(i + 1);
  };
  playing = true;
  for (const part of locked) part.inert = true;
  run(0);
}

/** The "See it happen" strip: its button, and the timeline of the animal it was last played on, read from the ledger as it is now. */
function renderDemo({ledger, outcomes}) {
  const button = $('#sp-play'), out = $('#sp-demo-out');
  button.setAttribute('aria-disabled', playing);
  button.lastChild.textContent = playing ? ' Playing…' : played?.name ? ' Play it again' : ' See it happen';
  if (!played?.name) { out.innerHTML = played ? `<p>${esc(played.problem)} ${resetControl()} brings every animal back.</p>` : ''; return; }
  const row = ledger.find(r => r.id === played.id), adopted = outcomes[played.name]?.outcome === 'adopted' && outcomes[played.name], status = row ? statusOf(row) : '';
  const charged = status === 'charged', pledged = ['pledged', 'due', 'charged'].includes(status);
  out.innerHTML = `${timeline(played.name, [pledged && `RM ${fmt(played.amount)} on ${dateText(row.t)}`, pledged && adopted && `${played.name}, on ${dateText(adopted.t)}`, charged && `on ${dateText(row.at)}`])}
    <p>${charged ? `The shelter received ${esc(played.name)}'s fee of RM ${fmt(played.amount)} from a sponsor, not from the adopter. Receipt ${receipt(played.id)} is in the ledger below, and the staff view can still correct it.`
      : pledged ? `${esc(played.name)}: pledge ${receipt(played.id)} of RM ${fmt(played.amount)}. Nothing is charged before the return window closes.`
      : `Pledge ${receipt(played.id)} for ${esc(played.name)} has since been changed; the ledger below says how.`}</p>`;
}

/** One adoption in the staff view: its return window, what was charged, a failed charge with who bears it, and the controls that fit. */
function adoptionRow(pet, {ledger, outcomes}) {
  const outcome = outcomes[pet.name], i = pets.indexOf(pet), name = esc(pet.name), closes = esc(dateText(outcome.t + RETURN_DAYS * DAY));
  const amount = status => sum(pledgeRows(ledger, pet.name, status)), due = amount('due'), failed = amount('failed'), charged = amount('charged');
  const asked = ledger.filter(row => row.pledge && row.pet === pet.name && row.asked), failedOn = esc(dateText(ledger.find(row => row.pledge && row.pet === pet.name && isTime(row.failedAt))?.failedAt));
  const said = [`<b>${name}</b> was adopted on ${esc(dateText(outcome.t))}.`,
    outcome.final ? `The return window closed on ${closes}.` : `The return window closes on ${closes}${due ? `, when the pledge of RM ${fmt(due)} is charged` : ''}.`,
    charged && `RM ${fmt(charged)} was charged.`,
    failed && `<span class="failed">${icon('alert')} The charge of RM ${fmt(failed)} failed on ${failedOn}: ${failedRule(unpaidText(failed))}.</span>`,
    failed && !outcome.final && 'The second request can be made once the return window has closed.',
    asked.length && `<span class="failed">${icon('alert')} The charge of RM ${fmt(sum(asked))} failed on ${failedOn} and the sponsor was asked once more: ${
      asked[0].asked === 'paid' ? 'paid at the second request' : `not paid, so the pledge was closed and the shelter absorbed RM ${fmt(sum(asked))}`}.</span>`,
    outcome.note && `Staff note: ${esc(outcome.note)}`];
  const tool = (data, label) => `<button class="link staff" ${data} aria-label="${label} for ${name}">${label}</button>`;
  return `<li><span>${said.filter(Boolean).join(' ')}</span><span class="tools">
    ${outcome.final ? '' : tool(`data-back="${i}"`, 'Record outcome (shelter staff)')}
    ${due ? tool(`data-fail="${i}"`, 'Simulate a failed charge') : ''}
    ${failed && outcome.final ? `<span class="ask" role="group" aria-label="Simulate the second request for ${name}">Simulate the second request:
      ${['paid', 'closed'].map(result => `<button class="link staff" data-ask="${i}" data-result="${result}" aria-label="Simulate the second request for ${name}: ${result}">${result}</button>`).join('')}</span>` : ''}
    ${outcome.final ? tool(`data-correct="${i}"`, charged ? 'Correct a charged outcome' : 'Correct this adoption') : ''}</span></li>`;
}

/** The staff view: every adoption, with its correction once the return window has closed, the outcomes that can be undone, and the controls that move the demo's date forward. */
function renderStaff(state, news) {
  const {ledger, outcomes} = state, days = saved.clock(), undo = state.undo.at(-1), blocked = undo ? undoBlocked(undo, ledger) : '';
  const open = pets.filter(p => outcomes[p.name]?.outcome === 'adopted');
  const later = (id, add, label) => `<button class="ghost" id="${id}" data-later="${add}" ${days + add > MAX_CLOCK ? 'disabled' : ''}>Simulate ${label} later</button>`;
  $('#sp-staff').innerHTML = !staff ? '' : `<h3>Shelter staff (demo)</h3>
    <p class="note">Only shelter staff record outcomes; in production this view needs a staff sign-in. Each card above now has a “Record outcome” control.${days ? ` Demo date: <b>${esc(dateText(now()))}</b>, ${days} days simulated.` : ''}</p>
    ${open.length ? `<ul class="pending">${open.map(p => adoptionRow(p, state)).join('')}</ul>` : ''}
    ${undo ? `<p class="last">Last outcome: <b>${esc(undo.pet)}</b> ${esc(outcomeWord(undo.outcome))} on ${esc(dateText(undo.t))}.${outcomes[undo.pet]?.note ? ` Staff note: ${esc(outcomes[undo.pet].note)}` : ''} ${
      esc(blocked || (state.undo.length > 1 ? `Undo goes back one outcome at a time: ${state.undo.length - 1} earlier can follow.` : ''))}</p>` : ''}
    <p id="sp-news">${esc(news.join(' '))}</p>
    <div class="actions">${undo && !blocked ? `<button class="ghost" id="sp-undo" data-undo="${esc(undo.pet)}:${undo.t}">Undo last outcome</button>` : ''}${later('sp-later', RETURN_DAYS, `${RETURN_DAYS} days`)}${later('sp-year', GIFT_DAYS, '12 months')}</div>`;
}

function renderLedger(ledger) {
  const rows = [...ledger].reverse(), columns = ['Date', 'Receipt', 'Pet', 'Amount', 'Method', 'Status'];
  const status = row => (row.reversed ? `Reversed on ${dateText(row.reversed)}: staff undid the outcome` : row.pledge ? pledgeText(row, ledger) : row.moved ? 'Same money, not counted again'
    : row.refund ? 'Paid back to the sponsor (simulated). The charged row stays in the ledger' : row.event ? 'No money moved' : 'Shelter account (simulated)');
  /** What staff wrote for a refund, a correction or spending follows the method; a pledge's `why` is part of its status. */
  const method = row => (row.why && !row.pledge ? `${row.method}: ${row.why}` : row.method);
  const cells = row => [esc(dateText(row.t)), receipt(row.id), esc(row.pet), `${row.refund ? '−' : ''}RM ${fmt(row.amount)}`, esc(method(row)), esc(status(row))];
  $('#sp-ledger').innerHTML = !rows.length ? '' : `<h3 tabindex="-1">Ledger</h3><table class="cards">
    <tr>${columns.map(name => `<th scope="col"${name === 'Amount' ? ' class="num"' : ''}>${name}</th>`).join('')}</tr>
    ${(showAll ? rows : rows.slice(0, LEDGER_SHORT)).map(row => `<tr${row.reversed ? ' class="reversed"' : ''}>${cells(row).map((cell, i) => `<td data-label="${columns[i]}"${columns[i] === 'Amount' ? ' class="num"' : ''}>${cell}</td>`).join('')}</tr>`).join('')}</table>
    ${rows.length > LEDGER_SHORT ? `<button class="link" id="sp-all" aria-expanded="${showAll}">${showAll ? `Show the last ${LEDGER_SHORT}` : `Show all ${rows.length}`}</button>` : ''}`;
}

function render() {
  const news = settle(), state = load(), waiting = waitingPets();
  renderStats(waiting, state);
  renderMine(state);
  $('#sp-list').innerHTML = waiting.length ? waiting.slice(0, SHOWN).map((pet, i) => petCard(pet, state, i === 0)).join('')
    : `<p class="card empty" tabindex="-1">Every animal of the demo shelter has gone home or left the list. ${resetControl()} to bring them back.</p>`;
  renderStaff(state, news);
  renderLedger(state.ledger);
  renderDemo(state);
  renderJumps();
  if (news.length) announce(news.join(' '));
  listeners.forEach(fn => fn(waiting));
}

/** The sections below the cards that the "Jump to" line and a receipt link to. A section with nothing in it yet has no link. */
const JUMPS = {mine: ['#sp-mine', 'Your gifts'], ledger: ['#sp-ledger', 'Ledger'], view: ['#sp-view', 'Staff view']};

/** Scrolls to a section below the cards and moves keyboard focus to its heading (for the staff view, to the switch that heads it). */
function jumpTo(key) {
  const section = $(JUMPS[key][0]), heading = $('h3', section) || $('#sp-staff-on', section);   // the staff view is headed by its switch
  if (!heading) return;
  section.scrollIntoView({block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'});
  heading.focus({preventScroll: true});
}

/** The "Jump to" line under the intro: one link for every section that has something to show. */
function renderJumps() {
  for (const button of $$('#sp-jump [data-jump]')) button.hidden = !$(JUMPS[button.dataset.jump][0]).firstElementChild;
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
  const got = before.funded[pet.name] || 0, pledged = before.pledges[pet.name] || 0, recorded = careOf(pet.name, before).spent, free = got - recorded;
  const close = openDialog('', index), dialog = $('#modal .dialog');
  clearErrors(dialog);
  const giftEffect = (outcome, spent) => {
    const preview = load();
    preview.gone.push(pet.name);
    const {moves, toFund, noRoom} = moveGifts(pet.name, leftWhy(pet.name, outcome), spent, preview, now());
    return [recorded && `RM ${fmt(recorded)} recorded as spent earlier stays with ${name}.`, spent && `RM ${fmt(spent)} already spent stays with ${name}.`,
      moves.length && `RM ${fmt(sum(moves))} unspent moves down the list, only up to what is left of each goal: ${moves.map(m => `RM ${fmt(m.amount)} to ${esc(m.pet)}`).join(', ')}.`,
      toFund && `RM ${fmt(toFund)} unspent goes to the shelter's care fund, as its sponsors chose.`,
      noRoom && `RM ${fmt(noRoom)} unspent goes to the shelter's care fund, because no other goal on the list has room.`].filter(Boolean).join(' ');
  };
  const effects = (outcome, spent, note) => [
    outcome === 'returned' ? `${name} goes back on the list.` : `${name} leaves the list.`,
    got && outcome !== 'returned' && giftEffect(outcome, spent),
    pledged && {adopted: `The pledge of RM ${fmt(pledged)} becomes due and is charged on ${esc(dateText(now() + RETURN_DAYS * DAY))}, unless ${name} is returned before then.`,
      returned: `The pledge of RM ${fmt(pledged)} is not charged and stands again.`}[outcome],
    pledged && outcome !== 'adopted' && outcome !== 'returned' && `The pledge of RM ${fmt(pledged)} is cancelled and never charged.`,
    note && `Staff note: ${esc(note)}`,
    `A wrong outcome can be taken back with “Undo last outcome” in the staff view${outcome === 'adopted' ? `, and once the return window has closed with the correction in the staff view, which records what it reverses${pledged ? ', with a refund if the pledge was charged' : ''}` : ''}.`,
  ].filter(Boolean);
  const confirm = (outcome, spent, note) => {
    const title = `Confirm: ${name} ${OUTCOMES[outcome].said}`;
    dialog.innerHTML = `${DEMO_LINE}<h3 id="pay-title">${title}</h3>
      <p>This goes into the public ledger and sponsors see it under “Your gifts”.</p>
      <ul class="pledge">${effects(outcome, spent, note).map(line => `<li>${icon('check')} ${line}</li>`).join('')}</ul>
      <div class="foot"><p id="pay-err" role="alert"></p>
        <div class="actions"><button class="act" id="pay-go">${title}</button><button class="ghost" id="pay-back">Back</button></div></div>`;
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
      <p class="staff-only">${icon('lock')} For shelter staff only. Sponsors and visitors cannot record an outcome.</p>
      <fieldset class="sp-outcomes" id="out-what" role="radiogroup" aria-labelledby="out-what-l" aria-required="true"><legend id="out-what-l">What happened to ${name}?</legend>
      ${Object.entries(OUTCOMES).map(([key, o]) => `<label><input type="radio" name="outcome" value="${key}" ${key === picked ? 'checked' : ''} ${(key === 'returned') === away ? '' : 'disabled'}>
        <span><b>${o.label}</b><small>${esc(o.rule(pet.name))}</small></span></label>`).join('')}</fieldset>
      ${free > 0 && !away ? `<label>${recorded ? `Spent on ${name}'s care and not yet recorded, of the RM ${fmt(free)} still unspent (RM)` : `Already spent on ${name}'s care, of the RM ${fmt(got)} given (RM)`}
        <input id="out-spent" type="number" min="0" max="${free}" value="${spent}"></label>` : ''}
      <label>Reason or note for the staff record (optional, up to ${NOTE_MAX} characters) <input id="out-note" type="text" maxlength="${NOTE_MAX}" value="${esc(note)}"></label>
      <div class="foot"><p id="pay-err" role="alert"></p>
        <div class="actions"><button class="act" id="pay-go">Continue</button><button class="ghost" id="pay-x">Cancel</button></div></div>`;
    $('#pay-x').onclick = close;
    ($('[name=outcome]:checked', dialog) || $('[name=outcome]:not(:disabled)', dialog)).focus();
    $('#pay-go').onclick = () => {
      const outcome = $('[name=outcome]:checked', dialog)?.value, used = $('#out-spent') ? +$('#out-spent').value : 0;
      if (!outcome) fieldError($('#out-what'), 'Choose an outcome first.');
      else if (used < 0 || used > free || used !== Math.round(used)) fieldError($('#out-spent'), `Enter a whole amount between RM 0 and RM ${fmt(free)}.`);
      else confirm(outcome, used, $('#out-note').value.trim().slice(0, NOTE_MAX));
    };
  };
  choose(away ? 'returned' : '', 0, '');
}

/**
 * Staff correct an adoption that was recorded by mistake, once its return window has closed. The dialog says what the
 * correction writes: a refund on a new ledger row with the charged row kept, or a correction row when nothing was charged.
 */
function openCorrect(pet) {
  const name = esc(pet.name), index = pets.indexOf(pet), {ledger, outcomes} = load(), amount = status => sum(pledgeRows(ledger, pet.name, status));
  const charged = amount('charged'), failed = amount('failed'), title = charged ? `Correct a charged outcome for ${name}` : `Correct the adoption recorded for ${name}`;
  const writes = charged ? [`RM ${fmt(charged)} is refunded to the sponsor, on a new ledger row.`, 'Nothing is deleted: the charged row stays in the ledger and is marked as refunded.']
    : ['A dated correction row is written to the ledger. It refunds nothing, because no money was charged.', 'Nothing is deleted.'];
  const close = openDialog(`${DEMO_LINE}<h3 id="pay-title">${title}</h3>
    <p class="staff-only">${icon('lock')} For shelter staff only.</p>
    <p>${name} was recorded as adopted on ${esc(dateText(outcomes[pet.name]?.t))} and ${charged ? `<b>RM ${fmt(charged)}</b> was charged` : '<b>nothing was charged</b>'}. If ${name} was not adopted after all:</p>
    <ul class="pledge">${[...writes, failed && `The failed charge of RM ${fmt(failed)} is closed and never asked for again.`, 'Your reason is written on that ledger row.',
      `${name} goes back on the list. Gifts that already moved on stay where they are.`].filter(Boolean).map(line => `<li>${icon('check')} ${line}</li>`).join('')}</ul>
    <label>Reason for the staff record (required, up to ${NOTE_MAX} characters) <input id="out-note" type="text" maxlength="${NOTE_MAX}" aria-required="true"></label>
    <div class="foot"><p id="pay-err" role="alert"></p>
      <div class="actions"><button class="act" id="pay-go">${charged ? `Record the refund of RM ${fmt(charged)}` : 'Record the correction'}</button><button class="ghost" id="pay-x">Cancel</button></div></div>`, index);
  clearErrors($('#modal .dialog'));
  $('#pay-x').onclick = close;
  $('#out-note').focus();
  $('#pay-go').onclick = () => {
    const note = $('#out-note').value.trim().slice(0, NOTE_MAX);
    if (!note) return fieldError($('#out-note'), 'Give the reason for the correction.');
    const problem = correctAdoption(pet, note);
    if (problem) { $('#pay-err').textContent = problem; return; }
    render();
    close();
    announce(`Outcome corrected: ${charged ? `RM ${fmt(charged)} is refunded on a new ledger row` : 'a correction row without money is in the ledger'} and ${pet.name} is back on the list. Nothing was deleted.`);
  };
}

/** Staff record what was spent on a waiting animal's care, up to what was given for it and is not yet spent, and what it was for. */
function openSpend(pet) {
  const name = esc(pet.name), index = pets.indexOf(pet), free = careOf(pet.name, load()).unspent;
  const close = openDialog(`${DEMO_LINE}<h3 id="pay-title">Record spending for ${name}</h3>
    <p class="staff-only">${icon('lock')} For shelter staff only.</p>
    <p><b>RM ${fmt(free)}</b> given for ${name} is not yet spent.</p>
    <ul class="pledge"><li>${icon('check')} A dated row with the amount and what it was for goes into the public ledger.</li>
      <li>${icon('check')} Money recorded as spent stays with ${name}: it no longer moves after 12 months or when ${name} leaves the list.</li></ul>
    <label>Amount spent on ${name}'s care (RM) <input id="spend-amount" type="number" min="1" max="${free}" aria-required="true"></label>
    <label>What it was for (required, up to ${NOTE_MAX} characters) <input id="spend-what" type="text" maxlength="${NOTE_MAX}" aria-required="true"></label>
    <div class="foot"><p id="pay-err" role="alert"></p>
      <div class="actions"><button class="act" id="pay-go">Record spending</button><button class="ghost" id="pay-x">Cancel</button></div></div>`, index);
  clearErrors($('#modal .dialog'));
  $('#pay-x').onclick = close;
  $('#spend-amount').focus();
  $('#pay-go').onclick = () => {
    const amount = +$('#spend-amount').value, what = $('#spend-what').value.trim().slice(0, NOTE_MAX);
    if (amount < 1 || amount > free || amount !== Math.round(amount)) return fieldError($('#spend-amount'), `Enter a whole amount between RM 1 and RM ${fmt(free)}.`);
    if (!what) return fieldError($('#spend-what'), 'Say what the money was spent on.');
    const problem = recordSpending(pet, amount, what);
    if (problem) { $('#pay-err').textContent = problem; return; }
    render();
    close();
    announce(`Spending recorded: RM ${fmt(amount)} on ${pet.name}'s care, on a new ledger row. RM ${fmt(free - amount)} given for ${pet.name} is still unspent.`);
  };
}

/**
 * Sponsors pledge toward the adoption fee, alone or together. Nothing is charged until the animal is adopted and the
 * return window has closed: then the shelter receives the fee it would have asked the adopter for. If the animal is
 * never adopted, is transferred or dies, the sponsor never pays.
 * Why the fee: inside the same rescuer, listings with no fee wait 100+ days less often (train/levers.py).
 */
function openPledge(pet) {
  const name = esc(pet.name), index = pets.indexOf(pet), had = Math.min(pet.Fee, saved.pledges()[pet.name] || 0), left = pet.Fee - had, modal = $('#modal');
  const rules = [`You pay <b>only on the day the return window closes</b>, ${RETURN_DAYS} days after the adoption.`,
    `If ${name} is returned within those ${RETURN_DAYS} days, you are not charged and the pledge stands again. If ${name} is transferred or dies, it is cancelled.`,
    `The pledge lapses after ${LAPSE_DAYS} days if ${name} is not adopted.`,
    `If the charge fails: ${failedRule('the unpaid amount')}. A failed charge is never counted as raised.`,
    'If an adoption was recorded by mistake and you were charged, shelter staff refund you; the ledger keeps both rows.',
    `Sponsors can pledge together. Once the whole fee is pledged, ${name} is listed as “Fee sponsored”.`,
    'The shelter still receives its fee, from sponsors instead of the adopter.',
    'The shelter meets and screens the adopter exactly as before. Only who pays the fee changes.',
    'Charging later needs a card authorisation or an e-mandate. FPX and DuitNow QR are pay-now, so they cannot be used for a pledge.',
    "In PetFinder.my's past listings, animals of the same rescuer listed with no fee were still waiting after 100 days less often. That is a comparison, not an experiment; the table in How it works has the figures and their limits."];
  const close = openDialog(`${DEMO_LINE}<h3 id="pay-title">Pledge toward ${name}'s adoption fee</h3>
    <p>${name}'s shelter asks <b>RM ${pet.Fee}</b> from the adopter; <b>RM ${left}</b> is still open.</p>
    <div class="amounts" role="group" aria-label="Amount to pledge">${[...PLEDGE_CHIPS.filter(a => a < left), left].map(a => amountChip(a, a === left ? `The rest: RM ${a}` : `RM ${a}`, a === left)).join('')}</div>
    <p id="pay-rest" class="rest"></p>
    <p id="pay-terms">No adoption, no charge. Charged ${RETURN_DAYS} days after adoption, if the pet is not returned. Cancel any time before adoption.</p>
    <label>Charge later with <select id="pay-m"><option value="${DEMO_METHOD}">Card (charge can fail)</option><option value="Bank e-mandate (direct debit)">Bank e-mandate</option></select></label>
    <details class="other does" id="pay-rules"><summary>The full rules</summary><ul class="pledge">${rules.map(rule => `<li>${rule}</li>`).join('')}</ul></details>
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
    const made = makePledge(pet, amount, $('#pay-m').value), total = had + amount;
    if (!made) { $('#pay-err').textContent = `${SAVE_FAILED} The pledge was not made.`; return; }
    $('.dialog', modal).innerHTML = `${DEMO_LINE}<h3 id="pay-title">Thank you!</h3><p>Pledge <b>${receipt(made.id)}</b>: RM ${amount} toward ${name}'s adoption fee, made on ${esc(dateText(made.t))}.</p>
      <p>${total >= pet.Fee ? `The whole fee is now pledged, so ${name} is listed as “Fee sponsored (RM ${pet.Fee})”. Interview and home check still apply.` : partLine(total, pet.Fee)}</p>
      <p>You are charged ${RETURN_DAYS} days after adoption, if the pet is not returned. Until the adoption you can cancel the pledge on ${name}'s card.</p>
      <div class="actions"><button class="act" id="pay-x">Done</button><button class="ghost" id="pay-mine">See “Your gifts”</button></div>`;
    $('#pay-x').onclick = close;
    $('#pay-mine').onclick = () => { close(); jumpTo('mine'); };
    $('#pay-x').focus();
    render();
    announce(`Pledge made: RM ${amount} toward ${pet.name}'s adoption fee. Nothing is charged yet.`);
  };
}

/** A sponsor takes one pledge back, named by its receipt number. Nothing was charged, so nothing is refunded; the ledger row says it was cancelled. */
function openCancel(pet, id) {
  const name = esc(pet.name), index = pets.indexOf(pet), find = ledger => pledgeRows(ledger, pet.name, 'pledged').find(row => row.id === id), amount = find(load().ledger)?.amount || 0;
  const close = openDialog(`${DEMO_LINE}<h3 id="pay-title">Cancel pledge ${receipt(id)} for ${name}?</h3>
    <p>This pledge of <b>RM ${fmt(amount)}</b> has not been charged, so there is nothing to refund. Without it the adopter pays that part of the fee again. No other pledge is changed.</p>
    <div class="foot"><p id="pay-err" role="alert"></p>
      <div class="actions"><button class="act rid" id="pay-go">Cancel pledge ${esc(id)}</button><button class="ghost" id="pay-x">Keep my pledge</button></div></div>`, index);
  $('#pay-x').onclick = close;
  $('#pay-x').focus();
  $('#pay-go').onclick = () => {
    const state = load(), row = find(state.ledger);
    if (row) {
      setStatus([row], 'cancelled', now(), 'by the sponsor');
      setAmount(state.pledges, pet.name, (state.pledges[pet.name] || 0) - row.amount);
      if (!save(state)) { $('#pay-err').textContent = `${SAVE_FAILED} The pledge still stands.`; return; }
    }
    render();
    close();
    announce(row ? `Pledge ${id} cancelled for ${pet.name}. Nothing was charged.` : STALE);
  };
}

const MAX_GIFT = 1000;

/** Demo checkout for care units. A gift is never larger than what is left to the animal's goal, and the sponsor decides where it goes if it is not spent on that animal. */
function openCheckout(pet) {
  const name = esc(pet.name), goal = goalOf(pet), left = goal - (saved.funded()[pet.name] || 0);
  const modal = $('#modal');
  const close = openDialog(`${DEMO_LINE}<h3 id="pay-title">Sponsor ${name}</h3>
    <p>${name} has a <b>${Math.round(pet.risk * 100)}%</b> chance of waiting 100+ days. RM ${left} is still needed for a ${boostsFor(goal).join(' + ')} and extra care.</p>
    <div class="amounts units" role="group" aria-label="What to give">${UNITS.map(([a, unit]) => amountChip(a, `<b>${unit}</b><small>RM ${a}</small>`, a === 20)).join('')}
      ${left <= FINISH_UNDER && !UNITS.some(([a]) => a === left) ? amountChip(left, `<b>Finish ${name}'s goal</b><small>RM ${left}</small>`, false, ' finish') : ''}</div>
    <details class="other"><summary>Give another amount</summary><input id="amt-custom" type="number" min="1" max="${MAX_GIFT}" placeholder="RM" aria-label="Other amount in RM"></details>
    <fieldset class="sp-outcomes" id="pay-moved" role="radiogroup" aria-labelledby="pay-moved-l" aria-required="true"><legend id="pay-moved-l">If ${name} is adopted before this is spent (your choice, required)</legend>
      ${Object.entries(CONSENT).map(([key, text]) => `<label><input type="radio" name="moved" value="${key}"><span><b>${text[0].toUpperCase()}${text.slice(1)}</b></span></label>`).join('')}</fieldset>
    <label>Pay with <select id="pay-m"><option value="${esc("Touch 'n Go eWallet (DuitNow QR)")}">Touch 'n Go eWallet</option><option>FPX online banking</option><option>Card</option></select></label>
    <details class="other does"><summary>What a care gift does and does not do</summary>
      <p class="note">It pays for care while ${name} waits. The prices are examples: each shelter sets what a unit costs.</p>
      <p class="note">It does not shorten the wait by itself: in the listings, vet care does not go with a shorter wait, and a better cover and a waived fee do.</p>
      <p class="note">In production the payment goes straight to the shelter's own account; Fur Boost never holds funds.</p></details>
    <p class="note last">Unspent money stays with ${name} while ${name} waits; after 12 months unspent money moves as you chose. Your choice also applies if ${name} is transferred or dies. The ledger shows every move.</p>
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
    $('.dialog', modal).innerHTML = `${DEMO_LINE}<h3 id="pay-title">Thank you!</h3><p>Receipt <b>${receipt(id)}</b>: RM ${paid} for ${name}.</p>
      <ul class="pledge" id="pay-receipt"><li>Date: ${esc(dateText(t))}</li><li>Paid with: ${esc(method)}</li>
        <li>If ${name} is adopted before this is spent, or it is unspent after 12 months: ${CONSENT[choice]}.</li></ul>
      ${paid < amount ? `<p id="pay-capped">You chose RM ${fmt(amount)}; only RM ${paid} was left to the goal, so RM ${paid} is all that was taken.</p>` : ''}
      <p>${state.funded[pet.name] >= goal ? `${name} is now fully funded.` : `RM ${goal - state.funded[pet.name]} to go for ${name}.`}</p>
      <p class="note">This demo issues no tax receipt. In Malaysia a cash gift is deductible, up to 10% of your aggregate income, only when the shelter that receives it is approved by LHDN under subsection 44(6) and issues an official receipt.</p>
      <p class="note">“Your gifts” on this tab shows where the money is and has a Share button; the shared message names ${name}, never the amount.</p>
      <div class="actions"><button class="act" id="pay-x">Done</button><button class="ghost" id="pay-mine">See “Your gifts”</button></div>`;
    $('#pay-x').onclick = close;
    $('#pay-mine').onclick = () => { close(); jumpTo('mine'); };
    $('#pay-x').focus();
    render();
    announce(`Gift made: RM ${paid} for ${pet.name}, receipt ${id}.`);
  };
}

/**
 * The staff view's own buttons: a failed charge and its second request, the correction of an adoption, the undo
 * of the newest outcome and the demo's clock. Each one reads storage again when it is pressed, so a view that another
 * tab has overtaken changes nothing. Focus stays on a control of the same view.
 */
function onStaffClick(e) {
  const pressed = name => e.target.closest(`[data-${name}]`), pet = name => pets[pressed(name).dataset[name]];
  /** Redraws, then says `said`, or the `problem` that kept the action from being stored. */
  const done = (problem, said, focus, early = []) => {
    const news = [...early, ...settle()].join(' ');
    render();
    ($(focus) || $('#sp-later')).focus();
    $('#sp-news').textContent = problem || news;
    announce(problem || [news, said].filter(Boolean).join(' '));
  };
  if (pressed('back')) openOutcome(pet('back'));
  else if (pressed('correct')) openCorrect(pet('correct'));
  else if (pressed('fail')) {
    const failed = pet('fail'), amount = sum(pledgeRows(load().ledger, failed.name, 'due'));
    done(failCharge(failed), `Charge failed for ${failed.name}'s pledge: ${failedRule(unpaidText(amount))}.`, `#sp-staff [data-back="${pressed('fail').dataset.fail}"]`);
  } else if (pressed('ask')) {
    const asked = pet('ask'), paid = pressed('ask').dataset.result === 'paid', amount = sum(pledgeRows(load().ledger, asked.name, 'failed'));
    done(askAgain(asked, paid), `Second request for ${asked.name}'s pledge: ${paid ? `RM ${fmt(amount)} was paid and now counts as raised` : `not paid, so the pledge is closed and the shelter absorbs RM ${fmt(amount)}`}.`,
      `#sp-staff [data-correct="${pressed('ask').dataset.ask}"]`);
  } else if (pressed('undo')) {
    const early = settle(), state = load(), undo = state.undo.at(-1), index = pets.findIndex(p => p.name === undo?.pet);
    const blocked = undo ? undoBlocked(undo, state.ledger) : '';
    const problem = !undo || `${undo.pet}:${undo.t}` !== pressed('undo').dataset.undo ? STALE : blocked ? `Nothing was undone. ${blocked}` : undoOutcome(state) ? '' : SAVE_FAILED;
    done(problem, `Outcome undone: ${undo?.pet} ${undo?.outcome === 'returned' ? 'counts as adopted again' : 'is back on the list'}. Gifts and pledges are as before.`,
      `#sp-list [data-card="${index}"] [data-pet]:not(:disabled)`, early);
  } else if (pressed('later')) {
    done(advanceClock(+pressed('later').dataset.later) ? '' : SAVE_FAILED, `The demo date is now ${dateText(now())}.`, `#${pressed('later').id}`);
  }
}

export function initSponsor(model) {
  pets = makeShelter(model);
  $('#sp-stats').insertAdjacentHTML('beforebegin', '<div id="sp-mine" class="card"></div>');
  $('#sp-list').insertAdjacentHTML('beforebegin', `<div id="sp-demo" class="demo"><button type="button" class="ghost" id="sp-play">${icon('heart')} See it happen</button>
    <span class="say">A pledge, an adoption and the charge ${RETURN_DAYS} days later, played on one made-up animal in a few seconds.</span><div id="sp-demo-out"></div></div>`);
  $('#sponsor .lede').insertAdjacentHTML('beforeend', `<p class="jump" id="sp-jump"><span>Jump to:</span> ${Object.entries(JUMPS).map(([key, [, label]]) =>
    `<button type="button" class="link" data-jump="${key}">${label}</button>`).join(' ')}</p>`);
  $('#sp-jump').addEventListener('click', e => { const button = e.target.closest('[data-jump]'); if (button) jumpTo(button.dataset.jump); });
  $('#sp-play').addEventListener('click', playDemo);
  $('#sp-list').insertAdjacentHTML('afterend', `<p class="note" id="sp-rules">A pledge for an adoption fee is charged ${RETURN_DAYS} days after adoption, if the pet is not returned. A care gift pays for care while its animal waits; after 12 months unspent money moves as you chose.</p>`);
  $('#sp-ledger').insertAdjacentHTML('afterend', `<div id="sp-view" class="card"><label class="switch"><input type="checkbox" role="switch" id="sp-staff-on" ${staff ? 'checked' : ''}> <span>Shelter staff view (demo)</span></label>
    <p class="note">Off for sponsors and visitors. Switched on, each card gets a “Record outcome” control and the staff tools appear here.</p><div id="sp-staff"></div></div>`);
  document.body.insertAdjacentHTML('beforeend', '<p id="sp-live" class="sr" role="status"></p>');
  $('#sp-list').addEventListener('click', e => {
    const button = e.target.closest('[data-pet]'), home = e.target.closest('[data-home]'), spend = e.target.closest('[data-spend]'), fee = e.target.closest('[data-fee]'), mine = e.target.closest('[data-unpledge]');
    const copies = e.target.closest('[data-caption]');
    if (copies) copyCaption(copies);
    if (button) openCheckout(pets[button.dataset.pet]);
    if (fee) openPledge(pets[fee.dataset.fee]);
    if (mine) openCancel(pets[mine.dataset.unpledge], mine.dataset.id);
    if (home) openOutcome(pets[home.dataset.home]);
    if (spend) openSpend(pets[spend.dataset.spend]);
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
