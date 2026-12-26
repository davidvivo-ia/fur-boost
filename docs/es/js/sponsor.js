/**
 * Sponsor a Long-Stayer: a demo shelter ranked by the model, with a demo checkout, pledges for the adoption fee, a public ledger, and a staff view
 * that records outcomes and spending, undoes outcomes newest first, simulates a failed charge with its second request, and corrects an adoption
 * recorded by mistake, with a refund when money was charged. The animal most at risk leads the list with its story, every animal
 * has a WhatsApp share, and "See it happen" plays a pledge, an adoption and the charge on one animal with the staff view's own functions.
 * The animals are synthetic and no real money moves; gifts are kept in this browser's storage.
 */
import {$, $$, chip, esc, fmt, icon, isRecord, isText, riskClass, stat, store} from './dom.js';
import {BREEDS} from './doctor.js';
import {portrait} from './portrait.js';
import {resetControl} from './reset.js';
import {caption, copy, edad, shareLink, whatsappLink} from './quest.js';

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
const DEMO_LINE = '<p class="demo-line">Demo: no se mueve dinero real.</p>';
/** What is stored in English (a payment method chosen in a dialog, the care fund) and how it is shown. */
const SHOWN_ES = {
  [DEMO_METHOD]: 'Tarjeta guardada ahora, cobro más adelante (el cobro puede fallar)',
  'Bank e-mandate (direct debit)': 'Mandato bancario electrónico (domiciliación)',
  'FPX online banking': 'Banca en línea FPX',
  'Card': 'Tarjeta',
  [CARE_FUND]: 'Fondo de cuidados de la protectora',
};
/** A stored method or name as it is shown: a stored English value, alone or at the end of a sentence, is put in Spanish. */
const shownText = text => { const en = Object.keys(SHOWN_ES).find(key => text === key || text.endsWith(`, ${key}`)); return en ? text.slice(0, text.length - en.length) + SHOWN_ES[en] : text; };

let pets = [];
let played = null;          // "See it happen": the animal it was last played on and its pledge's receipt, or what stopped it
let playing = false;        // its three steps are running
let showAll = false;        // the ledger shows every row
let receipts = 0;
const listeners = [];

/** Calls `fn(waiting)` with the animals still in the shelter, riskiest first, whenever the shelter is ranked or changes. */
export const onShelterChange = fn => listeners.push(fn);

const SAVE_FAILED = 'No se ha podido guardar en este dispositivo.';
const STALE = 'No se ha cambiado nada: los datos de este dispositivo han cambiado desde que se dibujó esta vista.';
const NOTE_MAX = 120;       // characters of the optional staff note on an outcome
const CONSENT = {next: 'pasarlo al siguiente animal de la lista', fund: 'darlo al fondo de cuidados de la protectora'};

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
  funded: () => amountsOf('fbes_fund'),
  pledges: () => amountsOf('fbes_pledge'),
  gone: () => store.list('fbes_home', name => NAMES.includes(name)),
  ledger: () => store.list('fbes_ledger', isLedgerRow).map(clipped),
  outcomes: () => Object.fromEntries(Object.entries(store.get('fbes_outcome', {}, isRecord)).filter(([name, o]) => NAMES.includes(name) && isOutcome(o))
    .map(([name, o]) => [name, {...o, note: isText(o.note) ? clip(o.note, NOTE_MAX) : undefined}])),
  /** The outcomes that can be undone, the newest last. A single record, as stored before there was a stack, is read as a stack of one. */
  undo: () => { const kept = store.get('fbes_undo', []); return (Array.isArray(kept) ? kept : [kept]).filter(isUndo); },
  clock: () => store.get('fbes_clock', 0, days => Number.isInteger(days) && days >= 0 && days <= MAX_CLOCK),
};
const KEYS = {ledger: 'fbes_ledger', funded: 'fbes_fund', pledges: 'fbes_pledge', gone: 'fbes_home', outcomes: 'fbes_outcome', undo: 'fbes_undo'};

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

let staff = store.get('fbes_staff', false, value => value === true);   // the staff view is switched on

/** Says a change aloud through the one status node that is never redrawn. */
const announce = text => { $('#sp-live').textContent = text; };

/** The demo's date: today plus the days added with the staff view's "Simulate ... later" controls. */
const now = () => Date.now() + saved.clock() * DAY;
/** "24 Dec 2026", the same on every device. */
const dateText = t => (isTime(t) ? new Date(t).toLocaleDateString('es-ES', {day: 'numeric', month: 'short', year: 'numeric'}) : '');
/** Spanish agreement for a demo animal named in a sentence: "adoptada" for a female, "adoptado" otherwise. */
const isFemale = name => pets.find(p => p.name === name)?.Gender === 2;
const adoptado = name => (isFemale(name) ? 'adoptada' : 'adoptado');
/** "Perra", "Gato": the species with the animal's gender. */
const especie = pet => (pet.Type === 1 ? (pet.Gender === 2 ? 'Perra' : 'Perro') : pet.Gender === 2 ? 'Gata' : 'Gato');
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

/** The labels of model.explain() as model.js may word them in Spanish, each with the English label the phrases below are keyed by. */
const WHY_KEYS = {};

/**
 * One part of the record the model's estimate leans on, in plain words that fit after "is raised most by". It names what the
 * record says (no photos, the age), never a cause: the model compares listings, it does not know why an animal waits.
 * @param {string} label a label of model.explain()
 */
function whyPhrase(pet, label) {
  const name = pet.name;
  const phrases = {
    'Age': `la edad de ${name} (${edad(pet.Age)})`,
    'Breed': `la raza de ${name}`,
    'Colour, size and fur': `el color, el tamaño y el pelo de ${name}`,
    'Gender and group size': pet.Quantity > 1 ? 'el número de animales del anuncio' : `que ${name} sea ${pet.Gender === 1 ? 'macho' : 'hembra'}`,
    'Health and care': `el historial de salud y cuidados de ${name}`,
    'Fee': pet.Fee > 0 ? `la tarifa de adopción de RM ${pet.Fee}` : 'un anuncio sin tarifa de adopción',
    'State': `la zona donde se anuncia a ${name}`,
    'Photos and videos': pet.photos === 0 ? 'un anuncio sin fotos' : pet.photos <= FEW_PHOTOS ? `un anuncio con pocas fotos (${pet.photos})` : 'el número de fotos y vídeos',
    'Description': pet.desc_words < SHORT_WORDS ? 'una descripción corta' : 'la descripción',
    'Name': 'el nombre del anuncio',
    'Cover photo': 'la foto de portada',
  };
  return phrases[WHY_KEYS[label] || label] || label.toLowerCase();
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
  adopted: {label: 'Adopción', past: name => `fue ${adoptado(name)}`, said: name => `fue ${adoptado(name)}`, rule: name => `Los donativos ya gastados se quedan con ${name}. Los no gastados se mueven como eligió quien los hizo: al siguiente animal de la lista, solo hasta lo que le falte a su objetivo, o al fondo de cuidados de la protectora. Un compromiso pasa a estar pendiente y se cobra tras un plazo de devolución de ${RETURN_DAYS} días.`},
  returned: {label: 'Devolución tras la adopción', past: () => 'volvió a la protectora', said: () => 'volvió a la protectora', rule: name => `Solo en los ${RETURN_DAYS} días siguientes a una adopción: el compromiso no se cobra y vuelve a estar en pie, también si su cobro había fallado, y ${name} vuelve a la lista. Los donativos que ya se movieron se quedan donde están.`},
  transferred: {label: 'Traslado', past: () => 'pasó a otra protectora', said: () => 'pasó a otra protectora', rule: () => 'El compromiso se cancela y nunca se cobra. Los donativos ya gastados se quedan; los no gastados se mueven con la misma regla.'},
  died: {label: 'Muerte', past: () => 'murió', said: () => 'ha muerto', rule: () => 'El compromiso se cancela y nunca se cobra. Los donativos ya gastados se quedan; los no gastados se mueven con la misma regla.'},
};
const outcomeWord = (key, name) => (OUTCOMES[key] || OUTCOMES.adopted).past(name);

/** "RM 20 of RM 150 pledged. The adopter pays the remaining RM 130 unless more is pledged." */
const partLine = (pledged, fee) => `RM ${fmt(pledged)} de RM ${fmt(fee)} comprometidos. ${pledged < fee ? `Quien adopta paga los RM ${fmt(fee - pledged)} restantes, salvo que se comprometa más.` : 'Quien adopta no paga tarifa.'}`;
/** Who bears the loss when a charge fails; `unpaid` is the amount in words, as in "the unpaid RM 70". */
const failedRule = unpaid => `quien adopta no debe nada más; la protectora asume ${unpaid} y puede pedir ese pago una vez más a quien apadrina`;
const unpaidText = amount => `los RM ${fmt(amount)} sin pagar`;

/** What the ledger says about a pledge row, by its status. A pledge counts as raised only while it is charged. */
const PLEDGE_TEXT = {
  pledged: row => (row.why ? `No se cobró: ${row.why}. El compromiso vuelve a estar en pie` : 'Aún sin cobrar'),
  due: row => `Pendiente: se cobra el ${dateText(row.at + RETURN_DAYS * DAY)}, salvo que ${row.pet} vuelva antes a la protectora`,
  charged: (row, ledger) => {
    const fee = pets.find(p => p.name === row.pet)?.Fee || 0, paid = sum(pledgeRows(ledger, row.pet, 'charged'));
    const unpaid = sum(ledger.filter(other => other.pledge && other.pet === row.pet && other.asked !== 'paid' && isTime(other.failedAt))), rest = fee - paid - unpaid;
    return `Cobrado el ${dateText(row.at)}${row.asked ? ' en la segunda petición, después de que fallara el primer cobro' : ''}, pagado a la cuenta de la protectora (simulado)${paid < fee ? `. Quienes apadrinan pagaron RM ${fmt(paid)} de los RM ${fmt(fee)} de la tarifa` : ''}${
      paid < fee && rest > 0 ? `; quien adoptó pagó los RM ${fmt(rest)} restantes` : ''}${unpaid ? `; RM ${fmt(unpaid)} siguen sin pagar tras un cobro fallido` : ''}`;
  },
  failed: row => `Cobro fallido: ${failedRule(unpaidText(row.amount))}. No cuenta en los totales`,
  closed: row => (row.asked ? `Cerrado: la segunda petición tampoco se pagó. Nunca se cobró; la protectora asumió RM ${fmt(row.amount)}`
    : 'Cerrado, nunca se cobró: el cobro había fallado cuando el personal corrigió la adopción'),
  refunded: row => `Cobrado el ${dateText(row.chargedAt)}, reembolsado el ${dateText(row.at)}: el personal corrigió el resultado. No cuenta en los totales`,
  cancelled: row => `Cancelado, nunca se cobró: ${row.why || 'a petición'}`,
  lapsed: row => (row.why ? `Caducó a los ${LAPSE_DAYS} días del compromiso, nunca se cobró: ${row.why} tras una adopción y no hubo otra adopción`
    : `Caducó a los ${LAPSE_DAYS} días sin adopción, nunca se cobró`),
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
  state.ledger.push({id, pet: pet.name, amount, method: `Compromiso para la tarifa de adopción, ${method}`, pledge: true, status: 'pledged', t});
  return save(state) ? {id, t} : null;
}

/** Moves the demo's date forward. @returns {boolean} false when the date is past the demo's range or could not be stored */
function advanceClock(add) {
  const days = saved.clock() + add;
  return days <= MAX_CLOCK && store.set('fbes_clock', days);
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
    news.push(`Se cerró el plazo de devolución de ${name}${due.length ? `: se cobró el compromiso de RM ${fmt(sum(due))}` : ''}.${failed ? ` El cobro de RM ${fmt(failed)} falló: ${failedRule(unpaidText(failed))}.` : ''}`);
  }
  for (const row of ledger) {
    if (!row.pledge || statusOf(row) !== 'pledged' || !isTime(row.t) || t < row.t + LAPSE_DAYS * DAY) continue;
    setStatus([row], 'lapsed', row.t + LAPSE_DAYS * DAY, row.why);   // a pledge that stood again after a return keeps saying so
    setAmount(pledges, row.pet, (pledges[row.pet] || 0) - row.amount);
    news.push(`El compromiso de RM ${fmt(row.amount)} para ${row.pet} caducó a los ${LAPSE_DAYS} días y no se cobró.`);
  }
  for (const pet of pets) {
    if (state.gone.includes(pet.name)) continue;
    const {moves, toFund, noRoom} = moveGifts(pet.name, `Movido desde ${pet.name} tras 12 meses sin gastar`, 0, state, t, false);
    const moved = sum(moves) + toFund + noRoom;
    if (moved) news.push(`RM ${fmt(moved)} donados para ${pet.name} seguían sin gastar a los 12 meses y se movieron como eligió quien los donó.`);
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
  if (spent) add('S', name, spent, `Ya gastado en el cuidado de ${name}, se queda con ${name}`);
  for (const move of moves) add('R', move.pet, move.amount, why);
  if (toFund) add('R', CARE_FUND, toFund, `${why}: quien apadrina eligió el fondo de cuidados de la protectora`);
  if (noRoom) add('R', CARE_FUND, noRoom, `${why}: ningún otro objetivo de la lista tiene hueco`);
  return {first, moves, toFund, noRoom};
}
const leftWhy = (name, outcome) => `Movido desde ${name}, que ${OUTCOMES[outcome].past(name)}`;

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
    for (const row of pledgeRows(ledger, name, 'failed')) Object.assign(row, {status: 'pledged', at: t, why: `el cobro falló y ${name} ${OUTCOMES.returned.past(name)}`, failedAt: undefined});
    setStatus(pledgeRows(ledger, name, 'due'), 'pledged', t, `${name} ${OUTCOMES.returned.past(name)}`);
    state.gone = state.gone.filter(other => other !== name);
  } else {
    if (outcome === 'adopted') setStatus(pledgeRows(ledger, name, 'pledged'), 'due', t);
    else {
      setStatus(pledgeRows(ledger, name, 'pledged'), 'cancelled', t, `${name} ${OUTCOMES[outcome].past(name)}`);
      delete pledges[name];
    }
    state.gone.push(name);
    const moved = moveGifts(name, leftWhy(name, outcome), Math.min(spent, funded[name] || 0), state, t);
    target = moved.first;
    undo.moves = moved.moves;
  }
  // An outcome that changed no gift and no pledge still gets its dated row, so the ledger shows every recorded outcome.
  if (JSON.stringify(ledger) === before) ledger.push({id: newId('O'), pet: name, amount: 0, method: `Resultado registrado por el personal: ${name} ${OUTCOMES[outcome].past(name)}`, event: true, t});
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
  const rows = Object.entries(undo.rows), gone = 'Aquí ya no se puede deshacer: ';
  const fits = ([i, was]) => ledger[i] && (ledger[i].pledge ? isText(was.status) && ledger[i].pet === undo.pet : Array.isArray(was.lots) && !!ledger[i].lots);
  if (!rows.every(fits) || !undo.added.every(i => ledger[i]?.moved || ledger[i]?.event)) return `${gone}el registro de este dispositivo ya no coincide con él.`;
  if (rows.some(([i, was]) => was.after && statusOf(ledger[i]) !== was.after)) return `${gone}su compromiso se ha cobrado, cancelado o cerrado, o ha caducado, desde entonces.`;
  if (ledger.some((row, i) => row.pet === undo.pet && row.event && !row.reversed && row.t >= undo.t && !undo.added.includes(i))) return `${gone}en el registro hay un resultado o una corrección posterior de ${undo.pet}.`;
  if (ledger.some((row, i) => row.pet === undo.pet && !row.moved && !row.event && !(i in undo.rows) && row.t >= undo.t)) return `${gone}${undo.pet} ha recibido un donativo o un compromiso desde entonces.`;
  return ledger.some((row, i) => row.moved && !row.reversed && row.t >= undo.t && !undo.added.includes(i)) ? `${gone}desde entonces se han movido donativos entre animales o se han gastado.` : '';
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
  ledger.push(charged.length ? {id: newId('F'), pet: name, amount: sum(charged), method: 'Reembolso a quien apadrina: el personal corrigió un resultado cobrado', why: note, refund: true, t}
    : {id: newId('C'), pet: name, amount: 0, method: 'El personal corrigió una adopción registrada por error; no se cobró nada, así que no se reembolsa nada', why: note, event: true, t});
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
  ledger.push({id: newId('S'), pet: name, amount, method: `Gastado en el cuidado de ${name}`, why: what, moved: true, t});
  return save(state) ? '' : SAVE_FAILED;
}
const boostsFor = goal => ['revisión de la foto de portada', goal >= 120 && 'semana destacada', goal >= 200 && 'revisión veterinaria'].filter(Boolean);

// A gift is asked for as one whole thing the animal gets, never as a bare amount: in a study with 8,673 people a whole
// monthly unit raised 57% more than asking for cash, and a small daily unit raised less (Epperson, reported by the
// Chronicle of Philanthropy). Example prices; each shelter sets its own.
const UNITS = [[10, 'Una desparasitación'], [20, 'Una semana de comida'], [50, 'Una vacuna']];
const FINISH_UNDER = 50;   // a goal this close gets a one-tap "finish it" unit
const PLEDGE_CHIPS = [20, 50];   // part pledges toward the adoption fee; the rest of the fee is always offered too

/** The words a sponsor sees for the model's risk band; the percentage is kept beside it in small print. */
const WAIT_LABEL = {lo: 'Probablemente encuentre hogar antes', mid: 'Puede esperar 100 días o más', hi: 'Probablemente espere 100 días o más'};

/** New money only: a pledge counts while it is charged, and a row that moves, spends or refunds money never does. */
const raisedIn = ledger => ledger.reduce((total, row) => total + (row.moved || row.refund || (row.pledge && statusOf(row) !== 'charged') ? 0 : row.amount), 0);

function renderStats(waiting, {ledger, gone, outcomes}) {
  const expected = waiting.reduce((total, p) => total + p.risk, 0);
  const left = pets.filter(p => gone.includes(p.name)).map(p => outcomes[p.name]?.outcome);
  const count = ([one, many], match) => { const n = left.filter(match).length; return n ? [`${n} ${n === 1 ? one : many}`] : []; };
  const away = [...count(['adopción', 'adopciones'], o => o !== 'transferred' && o !== 'died'), ...count(['traslado', 'traslados'], o => o === 'transferred'), ...count(['muerte', 'muertes'], o => o === 'died')];
  const flagged = waiting.filter(p => p.risk > FLAG_ABOVE).length, shown = Math.min(SHOWN, waiting.length);
  const gloss = waiting.length ? `se espera que unos ${Math.round(expected)} de estos ${waiting.length} animales sigan esperando a los 100 días` : '';
  $('#sp-stats').innerHTML = stat(waiting.length, 'animales en la protectora', away.join(', ')) + stat(expected.toFixed(1).replace('.', ','), 'se espera que esperen 100 días o más', gloss) +
    stat(flagged, 'marcados para un impulso', flagged > shown ? `arriba se muestran los ${shown} con más probabilidad de esperar` : '') + stat(`RM ${fmt(raisedIn(ledger))}`, 'recaudados hasta ahora');
}

/** The adoption fee on a card: what is pledged of it and who pays the rest, and "sponsored" only once the whole fee is pledged. */
function feeLine(pet, pledged) {
  const name = esc(pet.name), full = pledged >= pet.Fee, when = `se cobra ${RETURN_DAYS} días después de la adopción, si el animal no es devuelto`;
  if (!pledged) return `<p class="fee">${icon('heart')} Tarifa de adopción <b>RM ${pet.Fee}</b>. Alguien puede apadrinarla y solo paga si adoptan a ${name}: ${when}.</p>`;
  return `<p class="fee">${icon(full ? 'check' : 'heart')} ${full ? `<b>Tarifa apadrinada (RM ${pet.Fee}).</b> La entrevista y la visita al hogar siguen igual.` : `Tarifa de adopción <b>RM ${pet.Fee}</b>.`}
    <span class="pledged">${partLine(pledged, pet.Fee)}</span>
    <small>Un compromiso ${when}, y caduca a los ${LAPSE_DAYS} días si no hay adopción.</small></p>`;
}

/**
 * The three steps of a pledge as a small timeline: Pledge, Adopted, Charged after the return window. A step that has
 * happened carries a tick and the word "done" for screen readers, so the state never rests on colour.
 * @param {(string | boolean)[]} done for each step: false, true, or a short text of when or how much
 */
function timeline(name, done) {
  const steps = ['Compromiso', 'Adopción', `Cobro a los ${RETURN_DAYS} días`];
  return `<ol class="sp-steps" aria-label="El compromiso para ${esc(name)}, paso a paso">${steps.map((step, i) =>
    `<li${done[i] ? ' class="done"' : ''}><span class="dot" aria-hidden="true">${done[i] ? icon('check') : i + 1}</span><span>${step}${done[i] ? '<span class="sr"> (hecho)</span>' : ''}${
      isText(done[i]) ? `<small>${esc(done[i])}</small>` : ''}</span></li>`).join('')}</ol>`;
}

/** Why an animal is on the list again, when staff recorded that. */
const BACK_LINE = {
  returned: t => `Volvió a la protectora el ${dateText(t)} tras una adopción y espera de nuevo.`,
  corrected: t => `De nuevo en la lista desde el ${dateText(t)}: el personal corrigió una adopción registrada por error.`,

};

/** One animal's card. The animal at the top of the list is the `lead`: a wide card with why it may wait and what a gift buys. */
function petCard(pet, {funded, pledges, outcomes, ledger}, lead) {
  const i = pets.indexOf(pet), name = esc(pet.name), got = funded[pet.name] || 0, goal = goalOf(pet), done = got >= goal, care = careOf(pet.name, {ledger, outcomes});
  const staffTool = (data, label) => `<button class="link staff" data-${data}="${i}" aria-label="${label}: ${name}">${label}</button>`;
  const pledged = Math.min(pet.Fee, pledges[pet.name] || 0), percent = Math.round(pet.risk * 100), back = outcomes[pet.name];
  const feeText = pledged ? `Comprometerte con los RM\u00a0${pet.Fee - pledged} que faltan` : `Cubrir la tarifa de adopción de RM\u00a0${pet.Fee}`;
  const [unitPrice, unit] = UNITS[1];
  return `<article class="card pet${lead ? ' lead' : ''}" data-card="${i}" tabindex="-1">${portrait(pet, 'banner')}<div class="pet-body">
      ${lead ? '<span class="eyebrow">Con más probabilidad de esperar esta semana</span>' : ''}
      <div class="pet-head"><div><b>${name}</b><small>${especie(pet)} · ${edad(pet.Age)} · unos ${Math.round(pet.days)} días de espera previstos</small></div></div>
      <p class="wait">${chip(pet.risk, WAIT_LABEL[riskClass(pet.risk)])} <small title="Estimación del modelo de que ${name} siga esperando a los 100 días">${percent}% de probabilidad</small></p>
      ${back && BACK_LINE[back.outcome] ? `<p class="fee">${icon('alert')} ${esc(BACK_LINE[back.outcome](back.t))}</p>` : ''}
      ${lead ? `<ul class="story">${pet.why.length ? `<li><span>Por qué ${name} puede esperar</span> Lo que más sube la estimación del modelo: ${esc(pet.why.join(' y '))}.</li>` : ''}
        <li><span>Qué se paga con RM ${unitPrice}</span> ${unit} para ${name}.</li></ul>` : ''}
      <div class="tags" aria-label="El objetivo cubre cuidados extra y">${boostsFor(goal).map(b => `<span>${b}</span>`).join('')}<span>cuidados extra</span></div>
      <div><div class="goal"><span><b>RM ${fmt(got)}</b> recaudados</span><span>objetivo RM ${fmt(goal)}</span></div>
      <div class="meter" role="img" aria-label="RM ${got} de RM ${goal} recaudados"><i style="width:${Math.min(100, got / goal * 100)}%"></i></div>
      ${care.spent ? `<small class="spent">De ellos, RM ${fmt(care.spent)} ya gastados en el cuidado de ${name}.</small>` : ''}</div>
      ${pet.Fee > 0 ? feeLine(pet, pledged) + timeline(pet.name, [pledged > 0 && `RM ${fmt(pledged)}`, false, false]) : ''}
      ${got && !done && goal - got <= FINISH_UNDER ? `<p class="finish">${icon('check')} <b>RM ${goal - got}</b> completan el objetivo de ${name}.</p>` : ''}
      <button class="act" data-pet="${i}" ${done ? 'disabled' : ''}>${done ? `${icon('check')} Objetivo cubierto` : `Apadrinar a ${name}`}</button>
      ${pet.Fee > pledged ? `<button class="ghost" data-fee="${i}" aria-label="${feeText}: ${name}">${feeText}</button>` : ''}
      ${pledgeRows(ledger, pet.name, 'pledged').map(row => `<button class="ghost rid" data-unpledge="${i}" data-id="${esc(row.id)}" aria-label="Cancelar el compromiso ${esc(row.id)} de RM ${fmt(row.amount)} para ${name}">Cancelar compromiso ${esc(row.id)}</button>`).join('')}
      <p class="share-row"><a class="link wa" href="${esc(whatsappLink(pet))}" target="_blank" rel="noopener noreferrer" aria-label="Compartir a ${name} por WhatsApp">${icon('share')} Compartir por WhatsApp</a>
        <button class="link" data-caption="${i}" aria-label="Copiar el texto de ${name}">Copiar texto</button><small class="shared"></small></p>
      ${staff ? staffTool('home', 'Registrar resultado (personal de la protectora)') : ''}${staff && care.unspent ? staffTool('spend', 'Registrar gasto (personal de la protectora)') : ''}</div></article>`;
}

/** What became of the animal a care gift was for, in one sentence for "Your gifts". */
function giftOutcome(row, {gone, outcomes}) {
  const outcome = outcomes[row.pet];
  if (outcome?.outcome === 'returned' && row.t <= outcome.t) return `${row.pet} fue ${adoptado(row.pet)} y volvió a la protectora el ${dateText(outcome.t)}.`;
  if (!gone.includes(row.pet)) return `${row.pet} sigue esperando. A los 12 meses, el dinero sin gastar se mueve como elegiste.`;
  return `${row.pet} ${outcomeWord(outcome?.outcome, row.pet)}${outcome ? ` el ${dateText(outcome.t)}` : ''}.`;
}

/** Where each ringgit of a care gift is now: "RM 30 spent on Bujang · RM 20 moved to Coco on 24 Dec 2026". */
function whereNow(row) {
  const parts = new Map();
  for (const lot of row.lots) {
    const text = lot.spent ? `gastados en ${lot.pet}` : lot.pet === CARE_FUND ? `donados al fondo de cuidados de la protectora el ${dateText(lot.t)}`
      : lot.pet === row.pet ? `con ${lot.pet}, aún sin gastar` : `movidos a ${lot.pet} el ${dateText(lot.t)}`;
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
  const item = row => `<li><span><b>RM ${fmt(row.amount)}</b> ${row.pledge ? 'comprometidos para la tarifa de adopción de' : 'para'} ${esc(row.pet)} · ${esc(dateText(row.t))} · ${receipt(row.id)}</span>
    <small>${esc(row.pledge ? pledgeText(row, state.ledger) : giftOutcome(row, state))}</small>
    ${row.pledge || !row.lots.length ? '' : `<small class="where">${esc(whereNow(row))}</small>`}
    ${petOf(row) ? `<span class="share"><button class="link" data-share="${esc(row.id)}" aria-label="Compartir que ${row.pledge ? 'te has comprometido con' : 'has apadrinado a'} ${esc(row.pet)}">Compartir</button><small class="shared"></small></span>` : ''}</li>`;
  $('#sp-mine').innerHTML = !mine.length ? '' : `<h3 tabindex="-1">Tus donativos</h3><p class="note">Se guardan solo en este navegador, así que solo este dispositivo ve la lista. Al compartir se nombra al animal, nunca la cantidad.</p>
    <ul class="mine">${mine.slice(0, MINE_SHORT).map(item).join('')}</ul>
    ${mine.length > MINE_SHORT ? `<details><summary>Ver los anteriores (${mine.length - MINE_SHORT})</summary><ul class="mine">${mine.slice(MINE_SHORT).map(item).join('')}</ul></details>` : ''}`;
}

/**
 * Shares a gift with the device's share sheet, or copies the message and link; either way the row says what happened.
 * The message is built from the app's own animal, never from the stored text, so nothing planted in storage is shared.
 */
async function shareGift(button) {
  const row = load().ledger.find(r => r.id === button.dataset.share && isGiven(r)), pet = row && petOf(row);
  if (!pet) return;
  const text = `${row.pledge ? `Me he comprometido con la tarifa de adopción de ${pet.name}` : `He apadrinado a ${pet.name}`}, ${pet.Gender === 2 ? 'una' : 'un'} ${especie(pet).toLowerCase()} que necesita un poco más de ayuda para encontrar hogar. Únete en Fur Boost.`;
  const url = `${location.origin}${location.pathname}#sponsor`;
  const copy = () => (navigator.clipboard ? navigator.clipboard.writeText(`${text} ${url}`) : Promise.reject(new Error('no clipboard')))
    .then(() => `Enlace copiado con este mensaje: «${text}»`, () => `No se ha podido copiar. El enlace es ${url}`);
  const result = await (navigator.share ? navigator.share({title: 'Fur Boost', text, url}).then(() => `Compartido: «${text}»`, e => (e.name === 'AbortError' ? 'No se ha compartido.' : copy())) : copy());
  if (button.isConnected) $('.shared', button.parentElement).textContent = result;
  announce(result);
}

/** Copies an animal's caption and link, as a rescuer would post them, and says so on its card. */
async function copyCaption(button) {
  const pet = pets[button.dataset.caption];
  const result = await copy(`${caption(pet)} ${shareLink(pet)}`).then(() => `Texto y enlace de ${pet.name} copiados.`, () => `No se ha podido copiar. El enlace es ${shareLink(pet)}`);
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
  if (!pet) { played = {problem: 'Ningún animal en espera tiene una tarifa de adopción por cubrir, así que no hay nada que reproducir.'}; renderDemo(load()); announce(played.problem); return; }
  const amount = pet.Fee - (saved.pledges()[pet.name] || 0), pause = matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : DEMO_STEP_MS;
  const steps = [
    () => { const made = makePledge(pet, amount, DEMO_METHOD); if (made) { played = {name: pet.name, id: made.id, amount}; render(); } return !!made; },
    () => !saved.gone().includes(pet.name) && recordOutcome(pet, 'adopted', 0, 'Reproducido con «Míralo en acción»').ok,
    () => { const moved = advanceClock(RETURN_DAYS); if (moved) render(); return moved; },
  ];
  const locked = [$('#sp-list'), $('#sp-mine'), $('#sp-view')];
  const end = problem => {
    playing = false;
    for (const part of locked) part.inert = false;
    if (problem) played = {problem};
    renderDemo(load());
    announce(problem || `Reproducido: se comprometieron RM ${fmt(amount)} para la tarifa de adopción de ${pet.name}, ${pet.name} fue ${adoptado(pet.name)} y el compromiso se cobró ${RETURN_DAYS} días después. El recibo ${played.id} está en el registro.`);
  };
  const run = i => {
    if (!steps[i]()) return end(`La demo se paró en el paso ${i + 1} de ${steps.length}: los datos de este dispositivo cambiaron mientras tanto o no se pudieron guardar. Lo que hizo antes está en el registro.`);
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
  button.lastChild.textContent = playing ? ' Reproduciendo…' : played?.name ? ' Reproducir otra vez' : ' Míralo en acción';
  if (!played?.name) { out.innerHTML = played ? `<p>${esc(played.problem)} ${resetControl()} hace volver a todos los animales.</p>` : ''; return; }
  const row = ledger.find(r => r.id === played.id), adopted = outcomes[played.name]?.outcome === 'adopted' && outcomes[played.name], status = row ? statusOf(row) : '';
  const charged = status === 'charged', pledged = ['pledged', 'due', 'charged'].includes(status);
  out.innerHTML = `${timeline(played.name, [pledged && `RM ${fmt(played.amount)} el ${dateText(row.t)}`, pledged && adopted && `${played.name}, el ${dateText(adopted.t)}`, charged && `el ${dateText(row.at)}`])}
    <p>${charged ? `La protectora recibió la tarifa de ${esc(played.name)}, RM ${fmt(played.amount)}, de quien apadrina y no de quien adopta. El recibo ${receipt(played.id)} está en el registro de abajo, y la vista del personal aún puede corregirlo.`
      : pledged ? `${esc(played.name)}: compromiso ${receipt(played.id)} de RM ${fmt(played.amount)}. No se cobra nada antes de que se cierre el plazo de devolución.`
      : `El compromiso ${receipt(played.id)} para ${esc(played.name)} ha cambiado desde entonces; el registro de abajo dice cómo.`}</p>`;
}

/** One adoption in the staff view: its return window, what was charged, a failed charge with who bears it, and the controls that fit. */
function adoptionRow(pet, {ledger, outcomes}) {
  const outcome = outcomes[pet.name], i = pets.indexOf(pet), name = esc(pet.name), closes = esc(dateText(outcome.t + RETURN_DAYS * DAY));
  const amount = status => sum(pledgeRows(ledger, pet.name, status)), due = amount('due'), failed = amount('failed'), charged = amount('charged');
  const asked = ledger.filter(row => row.pledge && row.pet === pet.name && row.asked), failedOn = esc(dateText(ledger.find(row => row.pledge && row.pet === pet.name && isTime(row.failedAt))?.failedAt));
  const said = [`<b>${name}</b> fue ${adoptado(pet.name)} el ${esc(dateText(outcome.t))}.`,
    outcome.final ? `El plazo de devolución se cerró el ${closes}.` : `El plazo de devolución se cierra el ${closes}${due ? `, cuando se cobra el compromiso de RM ${fmt(due)}` : ''}.`,
    charged && `Se cobraron RM ${fmt(charged)}.`,
    failed && `<span class="failed">${icon('alert')} El cobro de RM ${fmt(failed)} falló el ${failedOn}: ${failedRule(unpaidText(failed))}.</span>`,
    failed && !outcome.final && 'La segunda petición se puede hacer cuando se haya cerrado el plazo de devolución.',
    asked.length && `<span class="failed">${icon('alert')} El cobro de RM ${fmt(sum(asked))} falló el ${failedOn} y se pidió una vez más a quien apadrina: ${
      asked[0].asked === 'paid' ? 'se pagó en la segunda petición' : `no se pagó, así que el compromiso se cerró y la protectora asumió RM ${fmt(sum(asked))}`}.</span>`,
    outcome.note && `Nota del personal: ${esc(outcome.note)}`];
  const tool = (data, label) => `<button class="link staff" ${data} aria-label="${label}: ${name}">${label}</button>`;
  const RESULT_ES = {paid: 'pagada', closed: 'cerrada'};
  return `<li><span>${said.filter(Boolean).join(' ')}</span><span class="tools">
    ${outcome.final ? '' : tool(`data-back="${i}"`, 'Registrar resultado (personal de la protectora)')}
    ${due ? tool(`data-fail="${i}"`, 'Simular un cobro fallido') : ''}
    ${failed && outcome.final ? `<span class="ask" role="group" aria-label="Simular la segunda petición para ${name}">Simular la segunda petición:
      ${['paid', 'closed'].map(result => `<button class="link staff" data-ask="${i}" data-result="${result}" aria-label="Simular la segunda petición para ${name}: ${RESULT_ES[result]}">${RESULT_ES[result]}</button>`).join('')}</span>` : ''}
    ${outcome.final ? tool(`data-correct="${i}"`, charged ? 'Corregir un resultado cobrado' : 'Corregir esta adopción') : ''}</span></li>`;
}

/** The staff view: every adoption, with its correction once the return window has closed, the outcomes that can be undone, and the controls that move the demo's date forward. */
function renderStaff(state, news) {
  const {ledger, outcomes} = state, days = saved.clock(), undo = state.undo.at(-1), blocked = undo ? undoBlocked(undo, ledger) : '';
  const open = pets.filter(p => outcomes[p.name]?.outcome === 'adopted');
  const later = (id, add, label) => `<button class="ghost" id="${id}" data-later="${add}" ${days + add > MAX_CLOCK ? 'disabled' : ''}>Simular ${label} después</button>`;
  $('#sp-staff').innerHTML = !staff ? '' : `<h3>Personal de la protectora (demo)</h3>
    <p class="note">Solo el personal de la protectora registra resultados; en producción esta vista exige que el personal inicie sesión. Cada tarjeta de arriba tiene ahora un control «Registrar resultado».${days ? ` Fecha de la demo: <b>${esc(dateText(now()))}</b>, ${days} días simulados.` : ''}</p>
    ${open.length ? `<ul class="pending">${open.map(p => adoptionRow(p, state)).join('')}</ul>` : ''}
    ${undo ? `<p class="last">Último resultado: <b>${esc(undo.pet)}</b> ${esc(outcomeWord(undo.outcome, undo.pet))} el ${esc(dateText(undo.t))}.${outcomes[undo.pet]?.note ? ` Nota del personal: ${esc(outcomes[undo.pet].note)}` : ''} ${
      esc(blocked || (state.undo.length > 1 ? `Deshacer retrocede un resultado cada vez. Resultados anteriores que se pueden deshacer después: ${state.undo.length - 1}.` : ''))}</p>` : ''}
    <p id="sp-news">${esc(news.join(' '))}</p>
    <div class="actions">${undo && !blocked ? `<button class="ghost" id="sp-undo" data-undo="${esc(undo.pet)}:${undo.t}">Deshacer el último resultado</button>` : ''}${later('sp-later', RETURN_DAYS, `${RETURN_DAYS} días`)}${later('sp-year', GIFT_DAYS, '12 meses')}</div>`;
}

function renderLedger(ledger) {
  const rows = [...ledger].reverse(), columns = ['Fecha', 'Recibo', 'Animal', 'Importe', 'Método', 'Estado'];
  const status = row => (row.reversed ? `Anulado el ${dateText(row.reversed)}: el personal deshizo el resultado` : row.pledge ? pledgeText(row, ledger) : row.moved ? 'El mismo dinero, no se cuenta otra vez'
    : row.refund ? 'Reembolsado a quien apadrina (simulado). La fila cobrada sigue en el registro' : row.event ? 'No se movió dinero' : 'Cuenta de la protectora (simulado)');
  /** What staff wrote for a refund, a correction or spending follows the method; a pledge's `why` is part of its status. */
  const method = row => (row.why && !row.pledge ? `${shownText(row.method)}: ${row.why}` : shownText(row.method));
  const cells = row => [esc(dateText(row.t)), receipt(row.id), esc(shownText(row.pet)), `${row.refund ? '−' : ''}RM ${fmt(row.amount)}`, esc(method(row)), esc(status(row))];
  $('#sp-ledger').innerHTML = !rows.length ? '' : `<h3 tabindex="-1">Registro</h3><table class="cards">
    <tr>${columns.map(name => `<th scope="col"${name === 'Importe' ? ' class="num"' : ''}>${name}</th>`).join('')}</tr>
    ${(showAll ? rows : rows.slice(0, LEDGER_SHORT)).map(row => `<tr${row.reversed ? ' class="reversed"' : ''}>${cells(row).map((cell, i) => `<td data-label="${columns[i]}"${columns[i] === 'Importe' ? ' class="num"' : ''}>${cell}</td>`).join('')}</tr>`).join('')}</table>
    ${rows.length > LEDGER_SHORT ? `<button class="link" id="sp-all" aria-expanded="${showAll}">${showAll ? `Ver solo los últimos ${LEDGER_SHORT}` : `Ver los ${rows.length}`}</button>` : ''}`;
}

function render() {
  const news = settle(), state = load(), waiting = waitingPets();
  renderStats(waiting, state);
  renderMine(state);
  $('#sp-list').innerHTML = waiting.length ? waiting.slice(0, SHOWN).map((pet, i) => petCard(pet, state, i === 0)).join('')
    : `<p class="card empty" tabindex="-1">Todos los animales de la protectora de la demo han encontrado hogar o han salido de la lista. ${resetControl()} para que vuelvan.</p>`;
  renderStaff(state, news);
  renderLedger(state.ledger);
  renderDemo(state);
  renderJumps();
  if (news.length) announce(news.join(' '));
  listeners.forEach(fn => fn(waiting));
}

/** The sections below the cards that the "Jump to" line and a receipt link to. A section with nothing in it yet has no link. */
const JUMPS = {mine: ['#sp-mine', 'Tus donativos'], ledger: ['#sp-ledger', 'Registro'], view: ['#sp-view', 'Vista del personal']};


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
    return [recorded && `RM ${fmt(recorded)} registrados antes como gastados se quedan con ${name}.`, spent && `RM ${fmt(spent)} ya gastados se quedan con ${name}.`,
      moves.length && `RM ${fmt(sum(moves))} sin gastar bajan por la lista, solo hasta lo que le falte a cada objetivo: ${moves.map(m => `RM ${fmt(m.amount)} para ${esc(m.pet)}`).join(', ')}.`,
      toFund && `RM ${fmt(toFund)} sin gastar van al fondo de cuidados de la protectora, como eligió quien los donó.`,
      noRoom && `RM ${fmt(noRoom)} sin gastar van al fondo de cuidados de la protectora, porque ningún otro objetivo de la lista tiene hueco.`].filter(Boolean).join(' ');
  };
  const effects = (outcome, spent, note) => [
    outcome === 'returned' ? `${name} vuelve a la lista.` : `${name} sale de la lista.`,
    got && outcome !== 'returned' && giftEffect(outcome, spent),
    pledged && {adopted: `El compromiso de RM ${fmt(pledged)} pasa a estar pendiente y se cobra el ${esc(dateText(now() + RETURN_DAYS * DAY))}, salvo que ${name} vuelva antes a la protectora.`,
      returned: `El compromiso de RM ${fmt(pledged)} no se cobra y vuelve a estar en pie.`}[outcome],
    pledged && outcome !== 'adopted' && outcome !== 'returned' && `El compromiso de RM ${fmt(pledged)} se cancela y nunca se cobra.`,
    note && `Nota del personal: ${esc(note)}`,
    `Un resultado equivocado se puede retirar con «Deshacer el último resultado» en la vista del personal${outcome === 'adopted' ? `; una vez cerrado el plazo de devolución, se corrige en la vista del personal, que deja registrado lo que anula${pledged ? ', con un reembolso si el compromiso se cobró' : ''}` : ''}.`,
  ].filter(Boolean);
  const confirm = (outcome, spent, note) => {
    const title = `Confirmar: ${name} ${OUTCOMES[outcome].said(pet.name)}`;
    dialog.innerHTML = `${DEMO_LINE}<h3 id="pay-title">${title}</h3>
      <p>Esto va al registro público y quienes apadrinan lo ven en «Tus donativos».</p>
      <ul class="pledge">${effects(outcome, spent, note).map(line => `<li>${icon('check')} ${line}</li>`).join('')}</ul>
      <div class="foot"><p id="pay-err" role="alert"></p>
        <div class="actions"><button class="act" id="pay-go">${title}</button><button class="ghost" id="pay-back">Atrás</button></div></div>`;
    $('#pay-back').onclick = () => choose(outcome, spent, note);
    $('#pay-back').focus();
    $('#pay-go').onclick = () => {
      const {ok, target} = recordOutcome(pet, outcome, spent, note);
      if (!ok) { $('#pay-err').textContent = `${SAVE_FAILED} El resultado no se registró.`; return; }
      close();
      focusCard(target ? pets.indexOf(target) : -1);
      announce(`Resultado registrado: ${pet.name} ${OUTCOMES[outcome].past(pet.name)}.`);
    };
  };
  const choose = (picked, spent, note) => {
    dialog.innerHTML = `${DEMO_LINE}<h3 id="pay-title">Registrar resultado de ${name}</h3>
      <p class="staff-only">${icon('lock')} Solo para el personal de la protectora. Quienes apadrinan y quienes visitan la página no pueden registrar un resultado.</p>
      <fieldset class="sp-outcomes" id="out-what" role="radiogroup" aria-labelledby="out-what-l" aria-required="true"><legend id="out-what-l">¿Qué ha pasado con ${name}?</legend>
      ${Object.entries(OUTCOMES).map(([key, o]) => `<label><input type="radio" name="outcome" value="${key}" ${key === picked ? 'checked' : ''} ${(key === 'returned') === away ? '' : 'disabled'}>
        <span><b>${o.label}</b><small>${esc(o.rule(pet.name))}</small></span></label>`).join('')}</fieldset>
      ${free > 0 && !away ? `<label>${recorded ? `Gastado en el cuidado de ${name} y aún sin registrar, de los RM ${fmt(free)} todavía sin gastar (RM)` : `Ya gastado en el cuidado de ${name}, de los RM ${fmt(got)} donados (RM)`}
        <input id="out-spent" type="number" min="0" max="${free}" value="${spent}"></label>` : ''}
      <label>Motivo o nota para el registro del personal (opcional, hasta ${NOTE_MAX} caracteres) <input id="out-note" type="text" maxlength="${NOTE_MAX}" value="${esc(note)}"></label>
      <div class="foot"><p id="pay-err" role="alert"></p>
        <div class="actions"><button class="act" id="pay-go">Continuar</button><button class="ghost" id="pay-x">Cancelar</button></div></div>`;
    $('#pay-x').onclick = close;
    ($('[name=outcome]:checked', dialog) || $('[name=outcome]:not(:disabled)', dialog)).focus();
    $('#pay-go').onclick = () => {
      const outcome = $('[name=outcome]:checked', dialog)?.value, used = $('#out-spent') ? +$('#out-spent').value : 0;
      if (!outcome) fieldError($('#out-what'), 'Elige primero un resultado.');
      else if (used < 0 || used > free || used !== Math.round(used)) fieldError($('#out-spent'), `Escribe un importe entero entre RM 0 y RM ${fmt(free)}.`);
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
  const charged = amount('charged'), failed = amount('failed'), title = charged ? `Corregir un resultado cobrado de ${name}` : `Corregir la adopción registrada de ${name}`;
  const writes = charged ? [`Se reembolsan RM ${fmt(charged)} a quien apadrina, en una fila nueva del registro.`, 'No se borra nada: la fila cobrada sigue en el registro y queda marcada como reembolsada.']
    : ['Se escribe en el registro una fila de corrección con fecha. No reembolsa nada, porque no se cobró dinero.', 'No se borra nada.'];
  const close = openDialog(`${DEMO_LINE}<h3 id="pay-title">${title}</h3>
    <p class="staff-only">${icon('lock')} Solo para el personal de la protectora.</p>
    <p>La adopción de ${name} se registró el ${esc(dateText(outcomes[pet.name]?.t))} y ${charged ? `se cobraron <b>RM ${fmt(charged)}</b>` : '<b>no se cobró nada</b>'}. Si al final no hubo adopción:</p>
    <ul class="pledge">${[...writes, failed && `El cobro fallido de RM ${fmt(failed)} se cierra y no se vuelve a pedir.`, 'Tu motivo se escribe en esa fila del registro.',
      `${name} vuelve a la lista. Los donativos que ya se movieron se quedan donde están.`].filter(Boolean).map(line => `<li>${icon('check')} ${line}</li>`).join('')}</ul>
    <label>Motivo para el registro del personal (obligatorio, hasta ${NOTE_MAX} caracteres) <input id="out-note" type="text" maxlength="${NOTE_MAX}" aria-required="true"></label>
    <div class="foot"><p id="pay-err" role="alert"></p>
      <div class="actions"><button class="act" id="pay-go">${charged ? `Registrar el reembolso de RM ${fmt(charged)}` : 'Registrar la corrección'}</button><button class="ghost" id="pay-x">Cancelar</button></div></div>`, index);
  clearErrors($('#modal .dialog'));
  $('#pay-x').onclick = close;
  $('#out-note').focus();
  $('#pay-go').onclick = () => {
    const note = $('#out-note').value.trim().slice(0, NOTE_MAX);
    if (!note) return fieldError($('#out-note'), 'Indica el motivo de la corrección.');
    const problem = correctAdoption(pet, note);
    if (problem) { $('#pay-err').textContent = problem; return; }
    render();
    close();
    announce(`Resultado corregido: ${charged ? `se reembolsan RM ${fmt(charged)} en una fila nueva del registro` : 'hay en el registro una fila de corrección sin dinero'} y ${pet.name} vuelve a estar en la lista. No se ha borrado nada.`);
  };
}

/** Staff record what was spent on a waiting animal's care, up to what was given for it and is not yet spent, and what it was for. */
function openSpend(pet) {
  const name = esc(pet.name), index = pets.indexOf(pet), free = careOf(pet.name, load()).unspent;
  const close = openDialog(`${DEMO_LINE}<h3 id="pay-title">Registrar gasto de ${name}</h3>
    <p class="staff-only">${icon('lock')} Solo para el personal de la protectora.</p>
    <p><b>RM ${fmt(free)}</b> donados para ${name} siguen sin gastar.</p>
    <ul class="pledge"><li>${icon('check')} Va al registro público una fila con fecha, con el importe y en qué se gastó.</li>
      <li>${icon('check')} El dinero registrado como gastado se queda con ${name}: ya no se mueve a los 12 meses ni cuando ${name} salga de la lista.</li></ul>
    <label>Importe gastado en el cuidado de ${name} (RM) <input id="spend-amount" type="number" min="1" max="${free}" aria-required="true"></label>
    <label>En qué se gastó (obligatorio, hasta ${NOTE_MAX} caracteres) <input id="spend-what" type="text" maxlength="${NOTE_MAX}" aria-required="true"></label>
    <div class="foot"><p id="pay-err" role="alert"></p>
      <div class="actions"><button class="act" id="pay-go">Registrar gasto</button><button class="ghost" id="pay-x">Cancelar</button></div></div>`, index);
  clearErrors($('#modal .dialog'));
  $('#pay-x').onclick = close;
  $('#spend-amount').focus();
  $('#pay-go').onclick = () => {
    const amount = +$('#spend-amount').value, what = $('#spend-what').value.trim().slice(0, NOTE_MAX);
    if (amount < 1 || amount > free || amount !== Math.round(amount)) return fieldError($('#spend-amount'), `Escribe un importe entero entre RM 1 y RM ${fmt(free)}.`);
    if (!what) return fieldError($('#spend-what'), 'Indica en qué se gastó el dinero.');
    const problem = recordSpending(pet, amount, what);
    if (problem) { $('#pay-err').textContent = problem; return; }
    render();
    close();
    announce(`Gasto registrado: RM ${fmt(amount)} en el cuidado de ${pet.name}, en una fila nueva del registro. RM ${fmt(free - amount)} donados para ${pet.name} siguen sin gastar.`);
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
  const rules = [`Pagas <b>solo el día en que se cierra el plazo de devolución</b>, ${RETURN_DAYS} días después de la adopción.`,
    `Si ${name} vuelve a la protectora en esos ${RETURN_DAYS} días, no se te cobra y el compromiso vuelve a estar en pie. Si ${name} pasa a otra protectora o muere, se cancela.`,
    `El compromiso caduca a los ${LAPSE_DAYS} días si nadie adopta a ${name}.`,
    `Si el cobro falla: ${failedRule('el importe sin pagar')}. Un cobro fallido nunca cuenta como recaudado.`,
    'Si una adopción se registró por error y se te cobró, el personal de la protectora te lo reembolsa; el registro conserva las dos filas.',
    `Varias personas pueden comprometerse juntas. Cuando toda la tarifa está comprometida, ${name} aparece con «Tarifa apadrinada».`,
    'La protectora sigue recibiendo su tarifa, de quienes apadrinan en lugar de quien adopta.',
    'La protectora conoce y evalúa a quien adopta exactamente igual que antes. Solo cambia quién paga la tarifa.',
    'Cobrar más adelante exige una autorización de tarjeta o un mandato electrónico. FPX y DuitNow QR son de pago inmediato, así que no sirven para un compromiso.',
    'En los anuncios antiguos de PetFinder.my, los animales del mismo rescatador anunciados sin tarifa seguían esperando a los 100 días con menos frecuencia. Es una comparación, no un experimento; la tabla de Cómo funciona tiene las cifras y sus límites.'];
  const close = openDialog(`${DEMO_LINE}<h3 id="pay-title">Comprometerte con la tarifa de adopción de ${name}</h3>
    <p>La protectora de ${name} pide <b>RM ${pet.Fee}</b> a quien adopta; quedan <b>RM ${left}</b> por cubrir.</p>
    <div class="amounts" role="group" aria-label="Importe del compromiso">${[...PLEDGE_CHIPS.filter(a => a < left), left].map(a => amountChip(a, a === left ? `El resto: RM ${a}` : `RM ${a}`, a === left)).join('')}</div>
    <p id="pay-rest" class="rest"></p>
    <p id="pay-terms">Sin adopción no hay cobro. Se cobra ${RETURN_DAYS} días después de la adopción, si el animal no es devuelto. Puedes cancelar cuando quieras antes de la adopción.</p>
    <label>Cobrar más adelante con <select id="pay-m"><option value="${DEMO_METHOD}">Tarjeta (el cobro puede fallar)</option><option value="Bank e-mandate (direct debit)">Mandato bancario electrónico</option></select></label>
    <details class="other does" id="pay-rules"><summary>Las reglas completas</summary><ul class="pledge">${rules.map(rule => `<li>${rule}</li>`).join('')}</ul></details>
    <div class="foot"><p id="pay-err" role="alert"></p>
      <div class="actions"><button class="act" id="pay-go"></button><button class="ghost" id="pay-x">Cancelar</button></div></div>`, index);
  let amount = left;
  const chips = $$('.amt', modal);
  const show = () => {
    $('#pay-go').textContent = `Comprometer RM ${amount} (demo)`;
    $('#pay-rest').textContent = `Con este compromiso: ${partLine(had + amount, pet.Fee)}`;
  };
  for (const button of chips) {
    button.onclick = () => { pressChip(chips, button); amount = +button.dataset.amount; show(); };
  }
  show();
  $('#pay-x').onclick = close;
  $('.amt.on', modal).focus();
  $('#pay-go').onclick = () => {
    const made = makePledge(pet, amount, $('#pay-m').value), total = had + amount;
    if (!made) { $('#pay-err').textContent = `${SAVE_FAILED} El compromiso no se hizo.`; return; }
    $('.dialog', modal).innerHTML = `${DEMO_LINE}<h3 id="pay-title">¡Gracias!</h3><p>Compromiso <b>${receipt(made.id)}</b>: RM ${amount} para la tarifa de adopción de ${name}, hecho el ${esc(dateText(made.t))}.</p>
      <p>${total >= pet.Fee ? `Toda la tarifa está ya comprometida, así que ${name} aparece con «Tarifa apadrinada (RM ${pet.Fee})». La entrevista y la visita al hogar siguen igual.` : partLine(total, pet.Fee)}</p>
      <p>Se te cobra ${RETURN_DAYS} días después de la adopción, si el animal no es devuelto. Hasta la adopción puedes cancelar el compromiso en la tarjeta de ${name}.</p>
      <div class="actions"><button class="act" id="pay-x">Hecho</button><button class="ghost" id="pay-mine">Ver «Tus donativos»</button></div>`;
    $('#pay-x').onclick = close;
    $('#pay-mine').onclick = () => { close(); jumpTo('mine'); };
    $('#pay-x').focus();
    render();
    announce(`Compromiso hecho: RM ${amount} para la tarifa de adopción de ${pet.name}. Aún no se cobra nada.`);
  };
}

/** A sponsor takes one pledge back, named by its receipt number. Nothing was charged, so nothing is refunded; the ledger row says it was cancelled. */
function openCancel(pet, id) {
  const name = esc(pet.name), index = pets.indexOf(pet), find = ledger => pledgeRows(ledger, pet.name, 'pledged').find(row => row.id === id), amount = find(load().ledger)?.amount || 0;
  const close = openDialog(`${DEMO_LINE}<h3 id="pay-title">¿Cancelar el compromiso ${receipt(id)} para ${name}?</h3>
    <p>Este compromiso de <b>RM ${fmt(amount)}</b> no se ha cobrado, así que no hay nada que reembolsar. Sin él, quien adopta vuelve a pagar esa parte de la tarifa. No cambia ningún otro compromiso.</p>
    <div class="foot"><p id="pay-err" role="alert"></p>
      <div class="actions"><button class="act rid" id="pay-go">Cancelar compromiso ${esc(id)}</button><button class="ghost" id="pay-x">Mantener mi compromiso</button></div></div>`, index);
  $('#pay-x').onclick = close;
  $('#pay-x').focus();
  $('#pay-go').onclick = () => {
    const state = load(), row = find(state.ledger);
    if (row) {
      setStatus([row], 'cancelled', now(), 'lo canceló quien lo hizo');
      setAmount(state.pledges, pet.name, (state.pledges[pet.name] || 0) - row.amount);
      if (!save(state)) { $('#pay-err').textContent = `${SAVE_FAILED} El compromiso sigue en pie.`; return; }
    }
    render();
    close();
    announce(row ? `Compromiso ${id} para ${pet.name} cancelado. No se cobró nada.` : STALE);
  };
}

const MAX_GIFT = 1000;

/** Demo checkout for care units. A gift is never larger than what is left to the animal's goal, and the sponsor decides where it goes if it is not spent on that animal. */
function openCheckout(pet) {
  const name = esc(pet.name), goal = goalOf(pet), left = goal - (saved.funded()[pet.name] || 0);
  const modal = $('#modal');
  const close = openDialog(`${DEMO_LINE}<h3 id="pay-title">Apadrinar a ${name}</h3>
    <p>${name} tiene un <b>${Math.round(pet.risk * 100)}%</b> de probabilidad de esperar 100 días o más. Aún faltan RM ${left} para: ${boostsFor(goal).join(' + ')} y cuidados extra.</p>
    <div class="amounts units" role="group" aria-label="Qué donar">${UNITS.map(([a, unit]) => amountChip(a, `<b>${unit}</b><small>RM ${a}</small>`, a === 20)).join('')}
      ${left <= FINISH_UNDER && !UNITS.some(([a]) => a === left) ? amountChip(left, `<b>Completar el objetivo de ${name}</b><small>RM ${left}</small>`, false, ' finish') : ''}</div>
    <details class="other"><summary>Donar otra cantidad</summary><input id="amt-custom" type="number" min="1" max="${MAX_GIFT}" placeholder="RM" aria-label="Otra cantidad en RM"></details>
    <fieldset class="sp-outcomes" id="pay-moved" role="radiogroup" aria-labelledby="pay-moved-l" aria-required="true"><legend id="pay-moved-l">Si adoptan a ${name} antes de que se gaste (tú eliges, obligatorio)</legend>
      ${Object.entries(CONSENT).map(([key, text]) => `<label><input type="radio" name="moved" value="${key}"><span><b>${text[0].toUpperCase()}${text.slice(1)}</b></span></label>`).join('')}</fieldset>
    <label>Pagar con <select id="pay-m"><option value="${esc("Touch 'n Go eWallet (DuitNow QR)")}">Touch 'n Go eWallet</option><option value="FPX online banking">Banca en línea FPX</option><option value="Card">Tarjeta</option></select></label>
    <details class="other does"><summary>Qué hace y qué no hace un donativo de cuidados</summary>
      <p class="note">Paga los cuidados mientras ${name} espera. Los precios son ejemplos: cada protectora fija lo que cuesta una unidad.</p>
      <p class="note">Por sí solo no acorta la espera: en los anuncios, la atención veterinaria no va unida a una espera más corta; una portada mejor y una tarifa a cero, sí.</p>
      <p class="note">En producción el pago va directo a la cuenta de la protectora; Fur Boost nunca guarda fondos.</p></details>
    <p class="note last">El dinero sin gastar se queda con ${name} mientras espera; a los 12 meses, el dinero sin gastar se mueve como elegiste. Tu elección vale también si ${name} pasa a otra protectora o muere. El registro muestra cada movimiento.</p>
    <div class="foot"><p id="pay-cap" class="note" role="status"></p><p id="pay-err" role="alert"></p>
      <div class="actions"><button class="act" id="pay-go">Pagar (demo)</button><button class="ghost" id="pay-x">Cancelar</button></div></div>`, pets.indexOf(pet));
  clearErrors($('.dialog', modal));

  let amount = 20;
  const valid = () => amount >= 1 && amount <= MAX_GIFT && amount === Math.round(amount);
  const charged = () => Math.min(amount, left);
  const showCap = () => {
    $('#pay-cap').textContent = valid() && amount > left ? `Al objetivo de ${pet.name} solo le faltan RM ${left}, así que este donativo será de RM ${left}, no de RM ${fmt(amount)}.` : '';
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
      return fieldError($('#amt-custom'), `Escribe un importe entero entre RM 1 y RM ${fmt(MAX_GIFT)}.`);
    }
    if (!choice) return fieldError($('#pay-moved'), `Elige qué pasa con tu donativo si adoptan a ${pet.name} antes de que se gaste.`);
    const state = load(), paid = charged(), id = newId(''), t = now(), method = $('#pay-m').value;
    state.funded[pet.name] = (state.funded[pet.name] || 0) + paid;
    state.ledger.push({id, pet: pet.name, amount: paid, method, ifAdopted: choice, lots: [{pet: pet.name, amount: paid, t}], t});
    if (!save(state)) { $('#pay-err').textContent = `${SAVE_FAILED} El donativo no se registró, así que no se emitió recibo.`; return; }
    $('.dialog', modal).innerHTML = `${DEMO_LINE}<h3 id="pay-title">¡Gracias!</h3><p>Recibo <b>${receipt(id)}</b>: RM ${paid} para ${name}.</p>
      <ul class="pledge" id="pay-receipt"><li>Fecha: ${esc(dateText(t))}</li><li>Pagado con: ${esc(shownText(method))}</li>
        <li>Si adoptan a ${name} antes de que se gaste, o si sigue sin gastar a los 12 meses: ${CONSENT[choice]}.</li></ul>
      ${paid < amount ? `<p id="pay-capped">Elegiste RM ${fmt(amount)}; al objetivo solo le faltaban RM ${paid}, así que solo se han cobrado RM ${paid}.</p>` : ''}
      <p>${state.funded[pet.name] >= goal ? `El objetivo de ${name} ya está cubierto.` : `Faltan RM ${goal - state.funded[pet.name]} para el objetivo de ${name}.`}</p>
      <p class="note">Esta demo no emite recibo fiscal. En Malasia un donativo en efectivo desgrava, hasta el 10 % de tus ingresos totales, solo si la protectora que lo recibe está aprobada por la LHDN según el apartado 44(6) y emite un recibo oficial.</p>
      <p class="note">«Tus donativos», en esta pestaña, muestra dónde está el dinero y tiene un botón Compartir; el mensaje compartido nombra a ${name}, nunca la cantidad.</p>
      <div class="actions"><button class="act" id="pay-x">Hecho</button><button class="ghost" id="pay-mine">Ver «Tus donativos»</button></div>`;
    $('#pay-x').onclick = close;
    $('#pay-mine').onclick = () => { close(); jumpTo('mine'); };
    $('#pay-x').focus();
    render();
    announce(`Donativo hecho: RM ${paid} para ${pet.name}, recibo ${id}.`);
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
    done(failCharge(failed), `Falló el cobro del compromiso de ${failed.name}: ${failedRule(unpaidText(amount))}.`, `#sp-staff [data-back="${pressed('fail').dataset.fail}"]`);
  } else if (pressed('ask')) {
    const asked = pet('ask'), paid = pressed('ask').dataset.result === 'paid', amount = sum(pledgeRows(load().ledger, asked.name, 'failed'));
    done(askAgain(asked, paid), `Segunda petición del compromiso de ${asked.name}: ${paid ? `se pagaron RM ${fmt(amount)}, que ahora cuentan como recaudados` : `no se pagó, así que el compromiso se cierra y la protectora asume RM ${fmt(amount)}`}.`,
      `#sp-staff [data-correct="${pressed('ask').dataset.ask}"]`);
  } else if (pressed('undo')) {
    const early = settle(), state = load(), undo = state.undo.at(-1), index = pets.findIndex(p => p.name === undo?.pet);
    const blocked = undo ? undoBlocked(undo, state.ledger) : '';
    const problem = !undo || `${undo.pet}:${undo.t}` !== pressed('undo').dataset.undo ? STALE : blocked ? `No se ha deshecho nada. ${blocked}` : undoOutcome(state) ? '' : SAVE_FAILED;
    done(problem, `Resultado deshecho: ${undo?.pet} ${undo?.outcome === 'returned' ? 'vuelve a contar como adopción' : 'vuelve a estar en la lista'}. Los donativos y los compromisos están como antes.`,
      `#sp-list [data-card="${index}"] [data-pet]:not(:disabled)`, early);
  } else if (pressed('later')) {
    done(advanceClock(+pressed('later').dataset.later) ? '' : SAVE_FAILED, `La fecha de la demo es ahora el ${dateText(now())}.`, `#${pressed('later').id}`);
  }
}

export function initSponsor(model) {
  pets = makeShelter(model);
  $('#sp-stats').insertAdjacentHTML('beforebegin', '<div id="sp-mine" class="card"></div>');
  $('#sp-list').insertAdjacentHTML('beforebegin', `<div id="sp-demo" class="demo"><button type="button" class="ghost" id="sp-play">${icon('heart')} Míralo en acción</button>
    <span class="say">Un compromiso, una adopción y el cobro ${RETURN_DAYS} días después, reproducidos con un animal inventado en unos segundos.</span><div id="sp-demo-out"></div></div>`);
  $('#sponsor .lede').insertAdjacentHTML('beforeend', `<p class="jump" id="sp-jump"><span>Ir a:</span> ${Object.entries(JUMPS).map(([key, [, label]]) =>
    `<button type="button" class="link" data-jump="${key}">${label}</button>`).join(' ')}</p>`);
  $('#sp-jump').addEventListener('click', e => { const button = e.target.closest('[data-jump]'); if (button) jumpTo(button.dataset.jump); });
  $('#sp-play').addEventListener('click', playDemo);
  $('#sp-list').insertAdjacentHTML('afterend', `<p class="note" id="sp-rules">Un compromiso para una tarifa de adopción se cobra ${RETURN_DAYS} días después de la adopción, si el animal no es devuelto. Un donativo de cuidados paga los cuidados mientras su animal espera; a los 12 meses, el dinero sin gastar se mueve como elegiste.</p>`);
  $('#sp-ledger').insertAdjacentHTML('afterend', `<div id="sp-view" class="card"><label class="switch"><input type="checkbox" role="switch" id="sp-staff-on" ${staff ? 'checked' : ''}> <span>Vista del personal de la protectora (demo)</span></label>
    <p class="note">Desactivada para quienes apadrinan y para quienes visitan la página. Al activarla, cada tarjeta recibe un control «Registrar resultado» y las herramientas del personal aparecen aquí.</p><div id="sp-staff"></div></div>`);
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
    store.set('fbes_staff', staff);
    render();
    announce(staff ? 'La vista del personal está activada: cada tarjeta tiene un control «Registrar resultado».' : 'La vista del personal está desactivada.');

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
