/**
 * Paw Quest: small community actions that earn "paws" and release money from a corporate matching pool.
 * Each mission is a small task that this device can check where that is possible (a share that completed, a text of
 * its own, a foster offer with real dates); a mission it cannot check says so. Three layers keep rewards honest:
 *   1. a behaviour check (logistic model on click timing and pointer movement, train/botfilter.py);
 *   2. a daily cap per device, by the local date and re-checked on every action;
 *   3. pay-out only after the action is verified (a friend opens the link, the shelter confirms).
 * Everything is simulated in this demo; the state lives in this browser's storage.
 */
import {$, $$, ageText, esc, fmt, icon, isAmount, isRecord, isText, plural, store} from './dom.js';

/** What each mission earns and what confirms it. Second Look is checked in second.js and counted through addChecked. */
const MISSIONS = {
  share: {paws: 10, title: 'Share a long-stayer', icon: 'share', until: 'a friend opens your link'},
  photoday: {paws: 30, title: 'Volunteer for a photo day', icon: 'camera', until: 'the shelter marks you present on the day'},
  rewrite: {paws: 20, title: 'Rewrite a weak description', icon: 'edit', until: 'the shelter accepts the text'},
  foster: {paws: 50, title: 'Offer to foster for a weekend', icon: 'home', until: 'the shelter confirms the dates'},
};
const DAILY_CAP = 5;       // actions per device per day
const MATCH_RM = 2;        // RM released from the matching pool per verified action
const WINDOW = 6;          // the behaviour check reads the last six clicks
const MIN_CLICKS = 4;      // and needs at least four to say anything
const BURST_GAPS = 4;      // a click belongs to the burst before it when it follows within this many typical gaps
const KEY_GAP_MS = 600;    // keyboard presses typically closer together than this cannot be a person going from task to task
const PAUSE_S = 10;        // after a pause nothing counts for this long, so the rest of a burst earns nothing either
const SHARES_A_DAY = 2;
const SHARE_GAP_S = 20;    // a share that follows another sooner than this was not sent to anyone
const PHOTO_DAYS = 3;      // coming photo days offered for sign-up
const MIN_WORDS = 30;      // a rewritten description shorter than this is not handed in
const MIN_KNOWN = 0.6;     // share of its words that must be plain English
const MIN_KNOWN_DISTINCT = 15;
const MIN_TOPIC_WORDS = 3; // words on character, habits or home
const SIGN_BITS = 128;     // size of a text's fingerprint
const NEAR_COPY_BITS = 32; // two fingerprints that differ in at most this many bits are the same text, lightly edited
const MAX_NIGHTS = 14;     // a foster offer longer than this is not a weekend any more
const FEED_KEPT = 12;      // actions remembered for the "What happened next" list
const FEED_SHOWN = 6;
const LOG_KEPT = 200;      // hand-ins remembered, so the same one is not counted twice
const DAY_MS = 86400000;

/** What a description of a shelter animal talks about. A handed-in text must touch on these, and the feedback names them. */
const TOPICS = {
  character: new Set(('calm gentle playful shy friendly quiet curious loving sweet brave clever smart loyal affectionate energetic lively timid nervous'
    + ' confident cuddly patient independent cheerful happy relaxed active social trusting bold cautious easygoing soft kind mild lazy silly funny'
    + ' stubborn sensitive obedient alert character nature temper').split(' ')),
  habits: new Set(('walk play eat sleep sit run fetch purr bark chase nap cuddle greet wait follow climb jump lead leash toy ball treat food bowl litter'
    + ' tray train brush groom bath morning evening night lap sofa bed window habit routine').split(' ')),
  home: new Set(('home house flat apartment garden yard family child children kid adult couple owner company visitor pet alone indoors outdoors space'
    + ' balcony household people person someone senior retired').split(' ')),
};
/** Plain English a volunteer is likely to use, in base form (endings are taken off before the lookup). Keyboard mash is not in it. */
const COMMON = new Set(('the be to of and a in that have i it for not on with he as you do at this but his by from they we say her she or an will my one'
  + ' all would there their what so up out if about who get which go me when make can like time no just him know take into year your good some could'
  + ' them see other than then now look only come its over think also back after use two how our work first well way even new want because any these'
  + ' give day most us is are was were been being has had does did am very much more many few each every both own same such too still again always'
  + ' often never sometimes usually already soon once here where why while until before during around near next between under along through without'
  + ' within across beside behind since ago old young little small big large long short high low right left best better great full early late last'
  + ' half enough real sure quite rather almost though although however maybe perhaps really please thank need love enjoy prefer keep let help start'
  + ' stop try find feel seem become live stay leave bring show tell ask meet learn move turn put set hold carry call name girl boy lady male female'
  + ' month week hour thing lot bit sort place room door floor car water hand head eye ear tail paw fur coat nose face body leg colour color black'
  + ' white brown grey gray ginger orange golden spotted striped health healthy vet vaccinate neuter spay deworm clean strong weight medical care'
  + ' adopt adoption adopter shelter rescue found street stray foster forever chance ready hope dog puppy cat kitten animal breed mix nice easy hard'
  + ' warm cold sound noise loud stranger man men woman women friend human gets got goes went came made took gave knew saw felt kept left met ran sat'
  + ' slept ate lost born life world heart side end part three four five six seven eight nine ten').split(' '));
const SPECIES_WORDS = {dog: ['dog', 'puppy', 'pup'], cat: ['cat', 'kitten', 'kitty']};

export const CAP_TEXT = 'Daily limit reached: come back tomorrow.';

let bot;                   // the behaviour model and its test results (model/botfilter.json)
let state;                 // counters and the time of the last share, persisted in fb_quest
let feed = [];             // this device's own actions and what became of them, persisted in fb_quest_feed
let pets = [];             // the animals a mission can be done for
let pointerMoves = 0;      // pointer movement since the last click
let log = [];              // what was handed in on this device, so it is not counted twice: keys, dates and text fingerprints, never the text (fb_quest_done)
let burst = [];            // unverified actions since the last verification, with the time of their click; struck out if those clicks look automated
let pausedUntil = 0;       // end of the wait after a pause, on the performance.now() clock
let lastScore = null;      // behaviour score of the visitor's latest click, shown to judges only
let checkedShown = false;  // the status card holds a message of addChecked
const clicks = [];

const mean = values => values.reduce((a, b) => a + b, 0) / values.length;
const spread = values => { const m = mean(values); return Math.sqrt(mean(values.map(v => (v - m) ** 2))); };
const two = n => String(n).padStart(2, '0');
/** The date on the visitor's own calendar, as 2026-12-24: a day ends at their midnight, not at midnight UTC. */
const localDay = (date = new Date()) => `${date.getFullYear()}-${two(date.getMonth() + 1)}-${two(date.getDate())}`;
const dayOf = text => { const [y, m, d] = text.split('-').map(Number); return new Date(y, m - 1, d); };
const shortDate = text => dayOf(text).toLocaleDateString('en-GB', {day: 'numeric', month: 'short'});
const longDate = text => dayOf(text).toLocaleDateString('en-GB', {weekday: 'long', day: 'numeric', month: 'short'});
const kind = pet => (pet.Type === 1 ? 'dog' : 'cat');
const wordsOf = text => text.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? [];
const capital = text => text[0].toUpperCase() + text.slice(1);

const gapsOf = recent => recent.slice(1).map((click, i) => click.t - recent[i].t);
const typical = gaps => [...gaps].sort((a, b) => a - b)[Math.floor(gaps.length / 2)];

/**
 * Probability that the recent clicks come from a script, or null when there are too few to judge.
 * Pointer clicks go through the model. Features (the same six as train/botfilter.py): typical gap between clicks, how
 * regular the gaps are, pointer movement between clicks, how much the click position varies, how far from the button
 * centre, and touch or mouse.
 * A press of Enter or Space has no position and no pointer movement, which is exactly what the model reads as a script.
 * So a window with a keyboard activation in it is judged on timing alone: it reaches the threshold of 0.5 only when the
 * presses typically follow each other faster than KEY_GAP_MS, however regular they are.
 */
function botScore(history) {
  const recent = history.slice(-WINDOW);
  if (recent.length < MIN_CLICKS) return null;
  const gaps = gapsOf(recent), median = typical(gaps);
  if (recent.some(click => click.keyed)) return 1 / (1 + (median / KEY_GAP_MS) ** 2);
  const touch = recent.some(click => click.touch) ? 1 : 0;
  const features = [
    Math.log10(Math.max(1, median)),
    spread(gaps) / mean(gaps),
    Math.log1p(mean(recent.map(click => click.moves))) * (1 - touch),
    (spread(recent.map(click => click.x)) + spread(recent.map(click => click.y))) / 2,
    mean(recent.map(click => Math.hypot(click.x, click.y))),
    touch,
  ];
  const z = features.reduce((sum, value, i) => sum + bot.coef[i] * (value - bot.mean[i]) / bot.scale[i], bot.intercept);
  return 1 / (1 + Math.exp(-z));
}

function save() {
  store.set('fb_quest', state);
  store.set('fb_quest_feed', feed);
  store.set('fb_quest_done', log);
}

/** A new local day resets the daily counter; paws and the pool carry over. Photo days and foster offers that have passed are forgotten. */
function rollover() {
  const day = localDay();
  if (state.day === day) return;
  state.day = day; state.today = 0;
  burst = [];
  log = log.filter(stillOpen);
  save();
  if ($('#q-days')) renderMissions();   // the dates on offer and the earliest foster day move with the calendar
}

/** A photo day or a foster offer is remembered until its last day; everything else for good. */
const dated = done => done.key.startsWith('photoday:') || done.key.startsWith('foster:');
const stillOpen = done => !dated(done) || done.until >= localDay();
const handedIn = key => log.some(done => done.key === key);
const sharesToday = () => log.filter(done => done.key.startsWith('share:') && done.day === state.day);

/**
 * Counts one action as waiting, writes it in the feed and remembers its key so that it is not counted twice.
 * @param {{key: string, who: string, what: string, gain?: string, record?: object}} action `gain` is what the animal has once the
 *   action is confirmed; `record` is what else to remember with the key
 * @param {number} t when the click that did it was made
 */
function count(mission, paws, {key, who, what, gain, record = {}}, t = performance.now()) {
  const id = Math.max(0, ...feed.map(entry => entry.id), ...log.map(done => done.id)) + 1;
  state.today++; state.pending += paws; state.pendingActions++;
  feed = [...feed, {id, mission, who, what, gain, paws, status: 'waiting'}].slice(-FEED_KEPT);
  log = [...log, {id, key, day: state.day, ...record}].slice(-LOG_KEPT);
  burst.push({id, paws, t});
  save();
}

/**
 * The behaviour check on a click that is about to count. When the recent clicks look automated, the unverified actions
 * of the burst are struck out: those made by the last clicks that followed each other closely. What was done before
 * the burst stays, however few clicks ago it was.
 * @returns {{paused: boolean, score: number | null, voided: number}}
 */
function judge(click) {
  clicks.push(click);
  const score = botScore(clicks);
  if (score === null || score < bot.threshold) return {paused: false, score, voided: 0};
  const recent = clicks.slice(-WINDOW), gaps = gapsOf(recent), limit = BURST_GAPS * typical(gaps);
  let first = recent.length - 1;
  while (first > 0 && gaps[first - 1] <= limit) first--;
  const since = recent[first].t, struck = burst.filter(action => action.t >= since), ids = struck.map(action => action.id);
  for (const entry of feed) if (ids.includes(entry.id)) entry.status = 'void';
  log = log.filter(done => !ids.includes(done.id));
  state.pending -= struck.reduce((sum, action) => sum + action.paws, 0); state.pendingActions -= struck.length; state.today -= struck.length;
  burst = burst.filter(action => action.t < since);
  clicks.length = 0;       // the next try is judged on its own clicks
  save();
  return {paused: true, score, voided: struck.length};
}

/** True when no more actions count today. Safe to call before the screen has started. */
export function capReached() {
  if (!state) return false;
  rollover();
  return state.today >= DAILY_CAP;
}

/**
 * An action checked elsewhere (the Second Look photo mission): it obeys the daily limit and waits for the shelter like the others.
 * @param {string} text the message for the status card  @param {string} who the animal  @param {string} what what was done, for the feed
 * @returns {boolean} false when the daily limit stopped it
 */
export function addChecked(paws, text, who, what) {
  const capped = capReached();
  if (!capped) count('second', paws, {key: `second:${who}`, who, what, gain: `${who}'s listing leads with its strongest photo`});
  paint();
  say(capped ? CAP_TEXT : text);
  checkedShown = !capped;
  return !capped;
}

/** Takes the message of an earlier addChecked off the status card, when what it said no longer describes the last hand-in. */
export function clearChecked() {
  if (checkedShown) say('');
}

/** The animals a mission can be done for: those most at risk of a long wait (second.js passes them on). */
export function setQuestPets(list) {
  const changed = list.map(pet => pet.name).join() !== pets.map(pet => pet.name).join();
  pets = list;
  if (changed && state) renderMissions();
}

function verify() {
  rollover();
  if (!state.pending) return 'Nothing is waiting for verification.';
  const released = MATCH_RM * (state.pendingActions || 1), paws = state.pending, gains = [];
  state.confirmed += paws; state.pool += released; state.pending = 0; state.pendingActions = 0;
  for (const entry of feed) {
    if (entry.status !== 'waiting') continue;
    entry.status = 'confirmed';
    if (entry.gain) gains.push(entry.gain);
  }
  burst = [];
  save();
  const gained = gains.length ? ` What it changed: ${esc(gains.slice(-3).join('; '))}${gains.length > 3 ? `; and ${gains.length - 3} more below` : ''}.` : '';
  return `Verified. ${fmt(paws)} paws confirmed, and the sponsor's matching pool released RM ${released} to the shelter (simulated).${gained}`;
}

/**
 * Evenly spaced clicks on the button centre with no pointer movement: what a cheap script looks like. It runs on a blank
 * copy of the counters, and the visitor's own paws, actions and click history are put back afterwards.
 */
function simulateScript() {
  const kept = JSON.stringify({state, feed, log, burst}), keptClicks = clicks.splice(0), start = performance.now();
  state = {...state, today: 0};
  burst = [];
  let result = {paused: false, score: null, voided: 0}, made = 0;
  while (made < WINDOW && !result.paused) {
    const t = start + made * 120;
    result = judge({t, x: 0, y: 0, moves: 0, touch: 0, keyed: false});
    if (!result.paused) count('share', MISSIONS.share.paws, {key: `script:${made}`, who: `script ${made}`, what: 'scripted click'}, t);
    made++;
  }
  ({state, feed, log, burst} = JSON.parse(kept));
  clicks.splice(0, clicks.length, ...keptClicks);
  save();
  return result.paused
    ? `${icon('stop')} Paused at the script's click ${made}: the pattern looks automated (bot score ${result.score.toFixed(2)}). The ${plural(result.voided, 'action')} the script had made before it ${result.voided === 1 ? 'was' : 'were'} struck out, so the script earned nothing. It ran on a blank copy of the counters: your own paws and actions are as they were.`
    : `${icon('alert')} The script made ${made} clicks without being paused by the behaviour check. The daily limit and the shelter's confirmation are what stop it.`;
}

/** On a phone the status card can be off screen when a mission is handed in: repeat the message where it is seen. */
let toastTimer;
function toast(message) {
  const el = $('#toast'), card = $('#qmsg').getBoundingClientRect();
  if (!message || (card.top >= 0 && card.bottom <= innerHeight)) return el.classList.remove('on');
  const plain = document.createElement('p');
  plain.innerHTML = message;       // the same markup as the card, read back as text: no icon, no escapes
  el.textContent = plain.textContent.trim();
  el.classList.add('on');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('on'), 4000);
}
export const hideToast = () => $('#toast').classList.remove('on');

/** Writes the status card (and the toast when the card is out of view). The card is a live region that stays in the page. */
function say(message) {
  checkedShown = false;
  $('#qmsg').innerHTML = message;
  toast(message);
}

/** Has a screen reader speak a line that is shown inside a mission card. The node stays in the page, so every change is announced. */
function announce(text) {
  const live = $('#q-live');
  live.textContent = text && text === live.textContent ? `${text}\u00a0` : text;   // the same line twice is spoken twice
}

const FEED_END = {
  waiting: entry => (entry.mission === 'share' ? 'waiting for a friend to open the link' : 'waiting for the shelter'),
  confirmed: entry => `confirmed, RM ${MATCH_RM} released to the shelter${entry.gain ? `. ${capital(entry.gain)}.` : ''}`,
  void: () => 'not counted: the clicks looked automated',
};

/** The status strip, the daily-limit notices and the feed: everything that follows the counters. */
function paint() {
  rollover();
  const item = (value, label) => `<div class="stat"><b>${value}</b><span>${label}</span></div>`;
  $('#q-strip').innerHTML = item(`<span id="pts">${fmt(state.confirmed)}</span>`, 'paws confirmed') + item(fmt(state.pending), 'paws waiting')
    + item(`${state.today} of ${DAILY_CAP}`, 'actions today') + item(`RM ${fmt(state.pool)}`, 'released from the matching pool');
  $('#q-cap').hidden = state.today < DAILY_CAP;
  const shown = feed.slice(-FEED_SHOWN).reverse();
  $('#q-feed-list').innerHTML = shown.length ? shown.map(entry =>
    `<li class="${entry.status}">${icon(entry.status === 'confirmed' ? 'check' : entry.status === 'void' ? 'stop' : 'paw')} <span><b>${esc(entry.who)}</b>: ${esc(entry.what)}, ${esc(FEED_END[entry.status](entry))}</span></li>`).join('')
    : '<li class="none">Nothing yet. What you do on this device is listed here, with what the shelter did about it.</li>';
  $('#q-score').textContent = lastScore === null ? 'not enough clicks yet (it needs four)' : lastScore.toFixed(2);
  document.dispatchEvent(new CustomEvent('fb-quest'));
}

const chosen = select => pets.find(pet => pet.name === $(select).value);
const shareLink = () => `${location.origin}${location.pathname}#sponsor`;
const shareText = pet => `Meet ${pet.name}, a ${kind(pet)} of ${ageText(pet.Age)} who is likely to wait a long time for a home. One share can change that.`;
/** The demo animals have no written listing, so the weak text to improve is put together from their fields. */
const weakText = pet => `${pet.name}, ${kind(pet)}, ${ageText(pet.Age)}. For adoption.`;
const shareLabel = pet => `${pet.name} · ${kind(pet)}${handedIn(`share:${pet.name}`) ? ' · already shared' : ''}`;

/** The shelter's coming photo days: the next Saturdays after today (made up for the demo, like the shelter). */
function photoDays() {
  const days = [], date = dayOf(localDay());
  while (days.length < PHOTO_DAYS) {
    date.setDate(date.getDate() + 1);
    if (date.getDay() === 6) days.push(localDay(date));
  }
  return days;
}

/** The dates to sign up for. One the volunteer already has is shown as such and cannot be chosen again. */
function showPhotoDays() {
  $('#q-days').innerHTML = `<legend>Choose a date</legend>${photoDays().map(date => {
    const signed = handedIn(`photoday:${date}`);
    return `<label class="q-day"><input type="radio" name="q-day" id="q-day-${date}" value="${date}" required${signed ? ' disabled' : ''}>
      <span>${esc(longDate(date))}, 10:00 to 12:00${signed ? ' · you are signed up' : ''}</span></label>`;
  }).join('')}`;
}

/** Draws the mission cards. What was typed or chosen in them, and the keyboard focus, survive a new list of animals. */
function renderMissions() {
  const holder = $('#q-missions'), active = document.activeElement;
  const focus = !holder.contains(active) ? '' : active.id ? `#${active.id}` : active.dataset.mission ? `[data-mission=${active.dataset.mission}]` : '#q-missions';
  const typed = $$('select, textarea, input', holder).map(field => [field.id, field.type === 'radio' ? field.checked : field.value]);
  const card = (key, body) => { const {title, paws, icon: iconName} = MISSIONS[key]; return `<form class="card quest" id="q-${key}" novalidate aria-labelledby="q-${key}-title">
    <span class="icon" aria-hidden="true">${icon(iconName)}</span><b class="t" id="q-${key}-title">${title}</b><span><span class="pill">+${paws} paws</span></span>
    ${body}<p class="q-note" id="q-${key}-note"></p></form>`; };
  const firstUnshared = pets.find(pet => !handedIn(`share:${pet.name}`));
  const pick = (id, label, preferred) => `<label>${label} <select id="${id}" aria-describedby="${id.replace('-pet', '-note')}">${pets.map(pet =>
    `<option value="${esc(pet.name)}"${pet === preferred ? ' selected' : ''}>${esc(id === 'q-share-pet' ? shareLabel(pet) : `${pet.name} · ${kind(pet)}`)}</option>`).join('')}</select></label>`;
  const none = '<small>No animal is waiting at the moment, so there is nobody to do this for.</small>';
  const today = localDay();
  holder.innerHTML = card('share', pets.length ? `${pick('q-share-pet', 'Animal', firstUnshared)}
      <p class="q-quote" id="q-share-text"></p>
      <button class="act" data-mission="share">${icon(navigator.share ? 'share' : 'copy')} ${navigator.share ? 'Share' : 'Copy message and link'}</button>
      <small>Checked on this device: it counts when the share sheet or the copy completes, once for each animal and twice a day at most, ${SHARE_GAP_S} seconds apart. The paws then wait until ${MISSIONS.share.until}.</small>` : none)
    + card('photoday', `<small>Give two hours at a photo day and help take new covers for the long-stayers.</small>
      <fieldset class="q-days" id="q-days" role="radiogroup" aria-required="true" aria-describedby="q-photoday-note"></fieldset>
      <button class="act" data-mission="photoday">Put my name down</button>
      <small>One sign-up for each date (the dates are made up for the demo). Your presence cannot be checked on your device: the paws count only when ${MISSIONS.photoday.until}.</small>`)
    + card('rewrite', pets.length ? `${pick('q-rewrite-pet', 'Animal')}
      <p class="q-quote" id="q-rewrite-old"></p>
      <label>Your fuller description <textarea id="q-rewrite-text" rows="5" required aria-describedby="q-rewrite-count q-rewrite-note" placeholder="Character, habits, what kind of home would suit…"></textarea></label>
      <small id="q-rewrite-count"></small>
      <button class="act" data-mission="rewrite">Hand in the text</button>
      <small>Checked on this device: long enough, plain English about this animal, and not a copy of the current text or of one handed in before (only a fingerprint of your text is kept here, not the text). The app's description model is not used here. The paws wait until ${MISSIONS.rewrite.until}.</small>` : none)
    + card('foster', `<div class="q-dates"><label>From <input type="date" id="q-foster-from" min="${today}" required aria-describedby="q-foster-note"></label><label>To <input type="date" id="q-foster-to" min="${today}" required aria-describedby="q-foster-note"></label></div>
      <label>I can take <select id="q-foster-type"><option>a dog</option><option>a cat</option><option>a dog or a cat</option></select></label>
      <button class="act" data-mission="foster">Send the offer</button>
      <small>Checked on this device: dates from today on, 1 to ${MAX_NIGHTS} nights, not overlapping an offer you already made. The offer stays pending until ${MISSIONS.foster.until}.</small>`);
  showPhotoDays();
  for (const [id, value] of typed) {
    const field = id && document.getElementById(id);
    if (!field) continue;
    if (field.type === 'radio') field.checked = value && !field.disabled;
    else if (field.tagName !== 'SELECT' || [...field.options].some(option => option.value === value)) field.value = value;
  }
  if (pets.length) { showShareText(); showWeakText(); showWordCount(); }
  if (focus) ($(focus, holder.parentElement) ?? holder).focus();
}

const showShareText = () => { $('#q-share-text').textContent = `${shareText(chosen('#q-share-pet'))} ${shareLink()}`; };
const showWeakText = () => { $('#q-rewrite-old').textContent = `Current text (made up for the demo, like the animal): “${weakText(chosen('#q-rewrite-pet'))}”`; };
const showWordCount = () => { $('#q-rewrite-count').textContent = `${wordsOf($('#q-rewrite-text').value).length} words · at least ${MIN_WORDS}`; };

/** Puts text on the clipboard; throws when the browser allows neither the clipboard API nor the older copy command. */
async function copy(text) {
  try { await navigator.clipboard.writeText(text); }
  catch {
    const area = document.createElement('textarea'), focused = document.activeElement;
    area.value = text; area.setAttribute('aria-hidden', 'true'); area.className = 'q-copy';
    document.body.append(area);
    area.select();
    const copied = document.execCommand('copy');
    area.remove();
    focused?.focus();        // selecting the text took the focus away
    if (!copied) throw new Error('copy refused');
  }
}

/** The word a text's word stands for in COMMON or TOPICS ("sitting" is "sit", "loves" is "love"), or '' when it is not plain English. */
function baseOf(word) {
  const forms = [word, word.replace(/s$/, ''), word.replace(/es$/, ''), word.replace(/ies$/, 'y'), word.replace(/ily$/, 'y'),
    word.replace(/(ed|ing|ly|er|est)$/, ''), word.replace(/(ed|ing|er|est)$/, 'e'), word.replace(/(.)\1(ed|ing|er|est)$/, '$1'), word.replace(/d$/, '')];
  return forms.find(form => COMMON.has(form) || Object.values(TOPICS).some(topic => topic.has(form))) ?? '';
}

/**
 * A fingerprint of a set of words (SimHash): texts that share most of their words get fingerprints that differ in few bits,
 * whatever the order of the words. It is what is kept of a handed-in text, so a near-copy is recognised without storing the text.
 */
function fingerprint(words) {
  const sums = new Array(SIGN_BITS).fill(0);
  for (const word of words) {
    for (let part = 0; part < SIGN_BITS / 32; part++) {
      let hash = 0x811c9dc5 + part;
      for (const letter of word) hash = Math.imul(hash ^ letter.codePointAt(0), 0x01000193);
      hash ^= hash >>> 16; hash = Math.imul(hash, 0x85ebca6b); hash ^= hash >>> 13; hash = Math.imul(hash, 0xc2b2ae35); hash ^= hash >>> 16;
      for (let bit = 0; bit < 32; bit++) sums[32 * part + bit] += (hash >>> bit) & 1 ? 1 : -1;
    }
  }
  return sums.map(sum => (sum > 0 ? 1 : 0)).join('');
}
const bitsApart = (a, b) => [...a].filter((bit, i) => bit !== b[i]).length;

/**
 * Reads a rewritten description the way the device can: is it long enough, plain English, about this animal, and new?
 * It cannot tell whether the text is true or kind; that is the shelter's part.
 * @returns {{problem: string} | {words: number, sign: string, praise: string}} one line on what is missing, or what was good
 */
function readRewrite(text, pet) {
  const words = wordsOf(text), counts = new Map();
  for (const word of words) counts.set(word, (counts.get(word) ?? 0) + 1);
  const unique = [...counts.keys()], name = wordsOf(pet.name), species = SPECIES_WORDS[kind(pet)];
  if (words.length < MIN_WORDS) return {problem: `Too short to help: ${words.length} of at least ${MIN_WORDS} words.`};
  const [padding, times] = [...counts].filter(([word]) => word.length > 3).sort((a, b) => b[1] - a[1])[0] ?? ['', 0];
  if (times > Math.max(3, words.length / 12)) return {problem: `“${padding}” comes back ${times} times. Say something new about ${pet.name} instead.`};
  if (unique.length < words.length / 2) return {problem: `The same words come back too often. Say more about ${pet.name}.`};
  const bases = unique.map(baseOf), known = words.filter(word => baseOf(word)).length;
  if (known < words.length * MIN_KNOWN || bases.filter(Boolean).length < MIN_KNOWN_DISTINCT) {
    return {problem: `Only ${known} of ${words.length} words read as plain English. Write full sentences about ${pet.name}.`};
  }
  const named = name.every(part => counts.has(part));
  if (!named && !species.some(word => counts.has(word) || counts.has(`${word}s`))) {
    return {problem: `Nothing says who this is about. Use the name ${pet.name}, or the word “${kind(pet)}”.`};
  }
  const covered = Object.keys(TOPICS).filter(topic => bases.some(base => TOPICS[topic].has(base)));
  const missing = Object.keys(TOPICS).filter(topic => !covered.includes(topic));
  if (bases.filter(base => covered.some(topic => TOPICS[topic].has(base))).length < MIN_TOPIC_WORDS) {
    return {problem: `It says little about ${pet.name}. Add ${missing.length ? missing.join(', ').replace(/, ([^,]+)$/, ' or $1') : 'more on character, habits or home'}: what an adopter wants to know.`};
  }
  const old = new Set(wordsOf(weakText(pet)));
  if (unique.filter(word => !old.has(word)).length < unique.length * 0.6) return {problem: 'Too close to the current text. Add what it leaves out.'};
  const sign = fingerprint(unique.filter(word => !name.includes(word) && !species.includes(word)));
  if (log.some(done => done.sign && bitsApart(done.sign, sign) <= NEAR_COPY_BITS)) {
    return {problem: 'Almost the same as a description already handed in from this device. Write a new one for this animal.'};
  }
  if (log.some(done => done.key === `rewrite:${pet.name}` && done.day === state.day)) {
    return {problem: `One description a day counts for each animal, and ${pet.name} has today's. Choose another animal.`};
  }
  const praise = `${words.length} words that ${named ? `name ${pet.name}` : `describe the ${kind(pet)}`} and cover ${covered.join(', ').replace(/, ([^,]+)$/, ' and $1')}`
    + (missing.length ? '' : ': all an adopter looks for');
  return {words: words.length, sign, praise};
}

/** Why a foster offer is not sent (with the field to correct), or null when its dates make sense and are free. */
function fosterProblem(from, to) {
  if (!from) return {problem: 'Choose the first day.', field: 'q-foster-from'};
  if (!to) return {problem: 'Choose the last day.', field: 'q-foster-to'};
  if (from < localDay()) return {problem: 'The first day is in the past.', field: 'q-foster-from'};
  const nights = Math.round((dayOf(to) - dayOf(from)) / DAY_MS);
  if (nights < 1) return {problem: 'The last day must be after the first.', field: 'q-foster-to'};
  if (nights > MAX_NIGHTS) return {problem: `That is ${nights} nights. An offer covers up to ${MAX_NIGHTS}.`, field: 'q-foster-to'};
  const taken = log.find(done => done.key.startsWith('foster:') && from <= done.until && to >= done.from);
  return taken ? {problem: `These dates overlap the offer you already made for ${shortDate(taken.from)} to ${shortDate(taken.until)}. Choose other dates.`, field: 'q-foster-from'} : null;
}

/**
 * The task of each mission: checks what the device can check, and returns what to count (see `count`, plus `praise` for
 * the thanks and `done` to tidy the card), or one line on why not and the field to correct (`{problem, field}`).
 * Nothing is counted here.
 */
const TASKS = {
  async share() {
    const pet = chosen('#q-share-pet'), text = shareText(pet), url = shareLink(), key = `share:${pet.name}`, earlier = sharesToday();
    if (handedIn(key)) return {problem: `${pet.name} was already shared from this device, and a share counts once for each animal. Choose another animal.`, field: 'q-share-pet'};
    if (earlier.length >= SHARES_A_DAY) return {problem: `${capital(plural(SHARES_A_DAY, 'share'))} a day count, so that each one goes to someone who may care. ${pet.name} can be shared tomorrow.`};
    const wait = Math.ceil(SHARE_GAP_S - (Date.now() - Math.max(0, ...earlier.map(done => done.at))) / 1000);
    if (wait > 0) return {problem: `Send your last share to someone first. The next one counts in ${plural(wait, 'second')}.`};
    try {
      if (navigator.share) await navigator.share({title: 'Fur Boost', text, url});
      else await copy(`${text} ${url}`);
    } catch (error) {
      return {problem: error.name === 'AbortError' ? 'Share cancelled: nothing was counted.'
        : 'This browser could not share or copy. You can copy the message above by hand, but that cannot be checked, so it is not counted.'};
    }
    return {key, who: pet.name, what: navigator.share ? 'shared' : 'message and link copied', record: {at: Date.now()},
      gain: `a friend opened your link to ${pet.name}'s listing`, praise: `${pet.name}'s message is on its way.`,
      done: () => { $('#q-share-pet').selectedOptions[0].textContent = shareLabel(pet); }};
  },
  photoday() {
    const days = photoDays().filter(date => !handedIn(`photoday:${date}`)), picked = $('#q-days input:checked:not(:disabled)');
    if (!days.length) return {problem: 'You are signed up for every coming photo day. New dates appear as these pass.'};
    if (!picked || !days.includes(picked.value)) return {problem: 'Choose one of the dates first.', field: `q-day-${days[0]}`};
    const date = picked.value;
    return {key: `photoday:${date}`, who: 'Photo day', what: `signed up for ${longDate(date)}`, record: {until: date},
      gain: `the photo day of ${shortDate(date)} had one more helper for new covers`, praise: `See you on ${longDate(date)}.`, done: showPhotoDays};
  },
  rewrite() {
    const pet = chosen('#q-rewrite-pet'), read = readRewrite($('#q-rewrite-text').value, pet);
    if (read.problem) return {problem: read.problem, field: 'q-rewrite-text'};
    return {key: `rewrite:${pet.name}`, who: pet.name, what: `new description handed in (${read.words} words)`, record: {sign: read.sign, words: read.words},
      gain: `${pet.name}'s listing has a fuller description`, praise: `A text the shelter can use: ${read.praise}.`,
      done: () => { $('#q-rewrite-text').value = ''; showWordCount(); }};
  },
  foster() {
    const from = $('#q-foster-from').value, to = $('#q-foster-to').value, type = $('#q-foster-type').value;
    return fosterProblem(from, to) ?? {key: `foster:${from}:${to}`, who: 'Weekend foster', what: `offer for ${type}, ${shortDate(from)} to ${shortDate(to)}`,
      record: {from, until: to}, gain: `${type} can spend ${shortDate(from)} to ${shortDate(to)} in a home instead of a kennel`,
      praise: `The shelter has your dates, ${shortDate(from)} to ${shortDate(to)}.`};
  },
};

/** Shows why a mission was not counted, on its card and to a screen reader, and takes the visitor to the field to correct. */
function refuse(mission, problem, fieldId) {
  $(`#q-${mission}-note`).textContent = problem;
  say('');                 // an earlier "Thanks" no longer describes the last press
  announce(problem);
  const field = fieldId && document.getElementById(fieldId);
  if (!field) return;
  (field.closest('[role=radiogroup]') ?? field).setAttribute('aria-invalid', 'true');
  field.focus();
}

/** Takes the last refusal off a mission card. */
function clearRefusal(mission) {
  $(`#q-${mission}-note`).textContent = '';
  for (const field of $$(`#q-${mission} [aria-invalid]`)) field.removeAttribute('aria-invalid');
}

/** Runs a mission's task after its button is pressed, then counts it if the behaviour check and the daily limit allow. */
async function hand(mission, click) {
  const button = $(`[data-mission=${mission}]`);
  clearRefusal(mission);
  if (capReached()) return say(CAP_TEXT);
  const wait = Math.ceil((pausedUntil - click.t) / 1000);
  if (wait > 0) return say(`${icon('stop')} Still paused after the burst: nothing counts for another ${plural(wait, 'second')}.`);
  const task = await TASKS[mission]();
  if (task.problem) return refuse(mission, task.problem, task.field);
  const {paused, score, voided} = judge(click);
  lastScore = score;
  if (paused) {
    pausedUntil = click.t + PAUSE_S * 1000;
    renderMissions();      // what was struck out is open again: its date can be chosen, its animal shared
  }
  const counted = !paused && !capReached();
  if (counted) {
    count(mission, MISSIONS[mission].paws, task, click.t);
    task.done?.();
  }
  paint();
  say(paused ? `${icon('stop')} Paused: these presses came too fast and too evenly to count${voided ? `, and the ${plural(voided, 'unverified action')} made in the same burst ${voided > 1 ? 'were' : 'was'} struck out` : ''}. Wait ${PAUSE_S} seconds, then try again.`
    : !counted ? CAP_TEXT
    : `Thanks! ${esc(task.praise)} +${MISSIONS[mission].paws} paws are waiting until ${MISSIONS[mission].until}.`);
  if (!document.activeElement || document.activeElement === document.body) button.focus();   // the field that had the focus was redrawn
}

/** How the check was tested, including where it fails. */
function renderTestResults() {
  const bar = (label, share, digits) => `<div class="row"><span>${label}</span><div class="meter"><i style="width:${100 * share}%"></i></div><span class="val">${(100 * share).toFixed(digits)}%</span></div>`;
  $('#q-test').innerHTML = `<h3>How the bot check was tested</h3>
    <p>No public click logs exist for PetFinder.my, so we stress-tested the check on simulated sessions and report where it fails.</p>
    <span class="eyebrow">Simulated attackers caught by the behaviour check</span>
    <div class="rows">${Object.entries(bot.families).map(([family, result]) => bar(family, result.caught, 0)).join('')}</div>
    <p>Honest sessions paused: ${(100 * bot.human_false_pause_rate).toFixed(2)}%. Cheap scripts are stopped; careful ones are not. So the money is protected by the next two layers:</p>
    <span class="eyebrow">Share of the matching pool that reaches bots</span>
    <div class="rows">${Object.entries(bot.pool_leak).map(([defence, leak]) => bar(capital(defence), leak, 1)).join('')}</div>
    <p class="note">Scenario: 1,000 accounts, 5% bots trying 200 actions a day, 1 in 5 of them stealthy. Thresholds must be recalibrated on real logs before launch.</p>`;
}

/** Lays out the tab: status first, then the missions, the feed, and the bot demo folded away for those who look for it. */
function build() {
  $('#second').before($('#q-log'));
  $('#q-log').innerHTML = `<div class="q-strip" id="q-strip" role="group" aria-label="Your Paw Quest status"></div>
    <p class="note q-paw">A paw is a count of confirmed help. Confirmed paws release the sponsor's matching money for the animal (RM ${MATCH_RM} per action, simulated here). A paw buys nothing and is not a prize.</p>
    <div id="qmsg" class="card" role="status"></div><p id="q-live" class="q-live" role="status"></p>`;
  $('#quests').innerHTML = `<p class="wide q-cap" id="q-cap" hidden>${icon('alert')} ${CAP_TEXT} Up to ${DAILY_CAP} actions count per device each day; anything you do now is not counted.</p>
    <div id="q-missions" class="wide grid" tabindex="-1"></div>`;
  $('#quests').insertAdjacentHTML('afterend', `<div class="card" id="q-feed"><h3>What happened next</h3>
      <ul id="q-feed-list" class="q-feed"></ul>
      <div class="demo"><span class="eyebrow">Demo control: play the shelter</span><button class="ghost" id="q-verify">Simulate verification</button></div></div>
    <details class="card" id="q-judges"><summary>For judges: how fake clicks are caught</summary>
      <p>Every mission button records when and where it was pressed. A small model reads the last six presses that counted and pauses a pattern that looks scripted; the daily limit and the shelter's confirmation stop what gets past it.</p>
      <p>A press of Enter or Space has no position and no pointer movement, so keyboard use is judged on timing alone: only presses that follow each other faster than a person can go from one task to the next are paused. A pause strikes out the actions of that burst, not what was done before it.</p>
      <p>Behaviour score of your own latest clicks: <b id="q-score"></b>. A burst is paused from ${bot.threshold} up.</p>
      <div class="demo"><span class="eyebrow">Play an attacker: evenly spaced clicks on the button centre</span><button class="ghost" id="q-bot">Simulate a script</button></div>
      <p id="q-bot-out" role="status"></p></details>`);
  $('#q-judges').append($('#q-test'));
  $('#q-test').classList.remove('card');
}

/** @param {object} botModel parsed model/botfilter.json */
export function initQuest(botModel) {
  bot = botModel;
  const saved = store.get('fb_quest', {}, isRecord), sameDay = saved.day === localDay();
  const amount = value => (isAmount(value) ? value : 0);   // a counter that is missing or not a number starts at zero
  state = {day: localDay(), today: sameDay ? amount(saved.today) : 0, confirmed: amount(saved.confirmed), pending: amount(saved.pending),
    pendingActions: amount(saved.pendingActions), pool: amount(saved.pool)};
  feed = store.list('fb_quest_feed', entry => isRecord(entry) && Number.isFinite(entry.id) && isText(entry.who) && isText(entry.what)
    && isText(entry.mission) && Object.hasOwn(FEED_END, entry.status) && (entry.gain === undefined || isText(entry.gain)));
  const optional = (value, valid) => value === undefined || valid(value);
  log = store.list('fb_quest_done', done => isRecord(done) && Number.isFinite(done.id) && isText(done.key) && isText(done.day) && optional(done.at, Number.isFinite)
    && optional(done.from, isText) && optional(done.sign, sign => isText(sign) && sign.length === SIGN_BITS)
    && (isText(done.until) || !dated(done))).filter(stillOpen);

  build();
  renderMissions();
  paint();
  document.addEventListener('pointermove', () => pointerMoves++);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) paint(); });   // a tab left open overnight starts a new day
  $('#quests').addEventListener('change', e => {
    if (e.target.id === 'q-share-pet') showShareText();
    if (e.target.id === 'q-rewrite-pet') showWeakText();
  });
  $('#quests').addEventListener('input', e => {
    if (e.target.id === 'q-rewrite-text') showWordCount();
    (e.target.closest('[role=radiogroup]') ?? e.target).removeAttribute('aria-invalid');   // the field is being corrected
  });
  $('#quests').addEventListener('submit', e => e.preventDefault());   // Enter in a field presses the card's button, which is handled below
  $('#quests').addEventListener('click', e => {
    const button = e.target.closest('[data-mission]');
    if (!button) return;
    // Where on the button the click landed, from -1 to 1 on each axis. A keyboard activation (detail 0) has no position.
    const box = button.getBoundingClientRect(), keyed = e.detail === 0, real = e.isTrusted && !keyed && (e.clientX || e.clientY);
    const click = {
      t: performance.now(),
      x: real ? (e.clientX - box.left - box.width / 2) / (box.width / 2) : 0,
      y: real ? (e.clientY - box.top - box.height / 2) / (box.height / 2) : 0,
      moves: pointerMoves,
      touch: e.pointerType === 'touch' ? 1 : 0,
      keyed,
    };
    pointerMoves = 0;
    hand(button.dataset.mission, click);
  });
  $('#q-verify').onclick = () => { const message = verify(); paint(); say(message); };
  $('#q-bot').onclick = () => { $('#q-bot-out').innerHTML = simulateScript(); paint(); };
  renderTestResults();
}
