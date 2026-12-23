/**
 * Paw Quest: small community actions that earn "paws" and release money from a corporate matching pool.
 * Each mission is a small task that this device can check where that is possible (a share that completed, a text of
 * its own, a foster offer with real dates); a mission it cannot check says so. Three layers keep rewards honest:
 *   1. a behaviour check (logistic model on click timing and pointer movement, train/botfilter.py);
 *   2. a daily cap per device, by the local date and re-checked on every action;
 *   3. pay-out only after the action is verified (a friend opens the link, the shelter confirms).
 * Everything is simulated in this demo; the state lives in this browser's storage.
 */
import {$, ageText, esc, fmt, icon, isAmount, isRecord, isText, store} from './dom.js';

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
const MIN_WORDS = 30;      // a rewritten description shorter than this is not handed in
const MAX_NIGHTS = 14;     // a foster offer longer than this is not a weekend any more
const FEED_KEPT = 12;      // actions remembered for the "What happened next" list
const FEED_SHOWN = 6;
const DAY_MS = 86400000;

export const CAP_TEXT = 'Daily limit reached: come back tomorrow.';

let bot;                   // the behaviour model and its test results (model/botfilter.json)
let state;                 // counters and today's missions, persisted in fb_quest
let feed = [];             // this device's own actions and what became of them, persisted in fb_quest_feed
let pets = [];             // the animals a mission can be done for
let pointerMoves = 0;      // pointer movement since the last click
let burst = {paws: 0, ids: []};   // unverified actions since the last verification; voided if the pattern looks automated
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
const kind = pet => (pet.Type === 1 ? 'dog' : 'cat');
const wordsOf = text => text.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? [];

/**
 * Probability that the recent clicks come from a script, or null when there are too few to judge.
 * Features (the same six as train/botfilter.py): typical gap between clicks, how regular the gaps are, pointer
 * movement between clicks, how much the click position varies, how far from the button centre, and touch or mouse.
 */
function botScore(history) {
  const recent = history.slice(-WINDOW);
  if (recent.length < MIN_CLICKS) return null;
  const gaps = recent.slice(1).map((click, i) => click.t - recent[i].t);
  const median = [...gaps].sort((a, b) => a - b)[Math.floor(gaps.length / 2)];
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
}

/** A new local day resets the daily counter and the list of missions done; paws and the pool carry over. */
function rollover() {
  const day = localDay();
  if (state.day === day) return;
  state.day = day; state.today = 0; state.done = [];
  burst = {paws: 0, ids: []};
  save();
}

/** Counts one action as waiting and writes it in the feed. `key` names the mission and its animal, so it counts once a day. */
function count(mission, paws, key, who, what) {
  const id = (feed.at(-1)?.id ?? 0) + 1;
  state.today++; state.pending += paws; state.pendingActions++; state.done.push(key);
  feed = [...feed, {id, mission, key, who, what, paws, status: 'waiting'}].slice(-FEED_KEPT);
  burst.paws += paws; burst.ids.push(id);
  save();
}

/**
 * One checked action: the behaviour check first, then the daily limit, then once per mission and animal a day.
 * @returns {{outcome: 'counted' | 'paused' | 'cap' | 'repeat', score: number | null, voided: number}}
 */
function attempt(mission, who, what, click) {
  rollover();
  clicks.push(click);
  const score = botScore(clicks), key = `${mission}:${who}`;
  if (score !== null && score >= bot.threshold) {
    const voided = feed.filter(entry => burst.ids.includes(entry.id));
    for (const entry of voided) entry.status = 'void';
    state.pending -= burst.paws; state.pendingActions -= voided.length; state.today -= voided.length;
    state.done = state.done.filter(done => !voided.some(entry => entry.key === done));
    burst = {paws: 0, ids: []};
    clicks.length = 0;       // the next try is judged on its own clicks
    save();
    return {outcome: 'paused', score, voided: voided.length};
  }
  if (state.today >= DAILY_CAP) return {outcome: 'cap', score, voided: 0};
  if (state.done.includes(key)) return {outcome: 'repeat', score, voided: 0};
  count(mission, MISSIONS[mission].paws, key, who, what);
  return {outcome: 'counted', score, voided: 0};
}

const voidedText = n => (n ? `, and ${n} unverified action${n > 1 ? 's' : ''} from this burst ${n > 1 ? 'were' : 'was'} not counted` : '');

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
  if (!capped) count('second', paws, `second:${who}`, who, what);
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
  const released = MATCH_RM * (state.pendingActions || 1);
  state.confirmed += state.pending; state.pool += released; state.pending = 0; state.pendingActions = 0;
  for (const entry of feed) if (entry.status === 'waiting') entry.status = 'confirmed';
  burst = {paws: 0, ids: []};
  save();
  return `Verified. Paws confirmed, and the sponsor's matching pool released RM ${released} to the shelter (simulated).`;
}

/**
 * Five perfectly regular clicks on the button centre with no pointer movement: what a cheap script looks like. It runs on
 * a blank copy of the counters, and the visitor's own paws, actions and click history are put back afterwards.
 */
function simulateScript() {
  const kept = JSON.stringify({state, feed, burst}), keptClicks = clicks.splice(0), start = performance.now();
  state = {...state, today: 0, done: []};
  burst = {paws: 0, ids: []};
  let result = {outcome: 'counted', score: null, voided: 0};
  for (let i = 0; i < 5 && result.outcome !== 'paused'; i++) {
    result = attempt(Object.keys(MISSIONS)[i % 4], `script ${i}`, 'scripted click', {t: start + i * 120, x: 0, y: 0, moves: 0, touch: 0});
  }
  ({state, feed, burst} = JSON.parse(kept));
  clicks.splice(0, clicks.length, ...keptClicks);
  save();
  return `${icon('stop')} Paused: this pattern looks automated (bot score ${result.score.toFixed(2)}). Nothing was counted${voidedText(result.voided)}. Your own paws and actions were not touched.`;
}

/** On a phone the status card can be off screen when a mission is handed in: repeat the message where it is seen. */
let toastTimer;
function toast(message) {
  const el = $('#toast'), card = $('#qmsg').getBoundingClientRect();
  if (!message || (card.top >= 0 && card.bottom <= innerHeight)) return el.classList.remove('on');
  el.textContent = message.replace(/<[^>]+>/g, '').trim();
  el.classList.add('on');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove('on'), 4000);
}
export const hideToast = () => $('#toast').classList.remove('on');

/** Writes the status card (and the toast when the card is out of view). */
function say(message) {
  checkedShown = false;
  $('#qmsg').innerHTML = message;
  toast(message);
}

const FEED_END = {
  waiting: entry => (entry.mission === 'share' ? 'waiting for a friend to open the link' : 'waiting for the shelter'),
  confirmed: () => `confirmed, RM ${MATCH_RM} released to the shelter`,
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
    `<li class="${entry.status}">${icon(entry.status === 'confirmed' ? 'check' : entry.status === 'void' ? 'stop' : 'paw')} <span><b>${esc(entry.who)}</b>: ${esc(entry.what)}, ${FEED_END[entry.status](entry)}</span></li>`).join('')
    : '<li class="none">Nothing yet. What you do on this device is listed here, with what the shelter did about it.</li>';
  $('#q-score').textContent = lastScore === null ? 'not enough clicks yet (it needs four)' : lastScore.toFixed(2);
  document.dispatchEvent(new CustomEvent('fb-quest'));
}

const chosen = select => pets[+$(select).value];
const shareLink = () => `${location.origin}${location.pathname}#sponsor`;
const shareText = pet => `Meet ${pet.name}, a ${kind(pet)} of ${ageText(pet.Age)} who is likely to wait a long time for a home. One share can change that.`;
/** The demo animals have no written listing, so the weak text to improve is put together from their fields. */
const weakText = pet => `${pet.name}, ${kind(pet)}, ${ageText(pet.Age)}. For adoption.`;

function renderMissions() {
  const card = (key, body) => { const {title, paws, icon: iconName} = MISSIONS[key]; return `<div class="card quest" id="q-${key}">
    <span class="icon" aria-hidden="true">${icon(iconName)}</span><b class="t">${title}</b><span><span class="pill">+${paws} paws</span></span>
    ${body}<p class="q-note" id="q-${key}-note" role="status"></p></div>`; };
  const pick = (id, label) => `<label>${label} <select id="${id}">${pets.map((pet, i) => `<option value="${i}">${esc(pet.name)} · ${kind(pet)}</option>`).join('')}</select></label>`;
  const none = '<small>No animal is waiting at the moment, so there is nobody to do this for.</small>';
  const today = localDay();
  $('#q-missions').innerHTML = card('share', pets.length ? `${pick('q-share-pet', 'Animal')}
      <p class="q-quote" id="q-share-text"></p>
      <button class="act" data-mission="share">${icon(navigator.share ? 'share' : 'copy')} ${navigator.share ? 'Share' : 'Copy message and link'}</button>
      <small>Checked on this device: it counts when the share sheet or the copy completes. The paws then wait until ${MISSIONS.share.until}.</small>` : none)
    + card('photoday', `<small>Give two hours at the next photo day and help take new covers for the long-stayers.</small>
      <button class="act" data-mission="photoday">Put my name down</button>
      <small>This cannot be checked on your device: the paws count only when ${MISSIONS.photoday.until}.</small>`)
    + card('rewrite', pets.length ? `${pick('q-rewrite-pet', 'Animal')}
      <p class="q-quote" id="q-rewrite-old"></p>
      <label>Your fuller description <textarea id="q-rewrite-text" rows="5" placeholder="Character, habits, what kind of home would suit…"></textarea></label>
      <small id="q-rewrite-count"></small>
      <button class="act" data-mission="rewrite">Hand in the text</button>
      <small>Checked on this device for length and for not being a copy of the current text only; the app's description model is not used here. The paws wait until ${MISSIONS.rewrite.until}.</small>` : none)
    + card('foster', `<div class="q-dates"><label>From <input type="date" id="q-foster-from" min="${today}"></label><label>To <input type="date" id="q-foster-to" min="${today}"></label></div>
      <label>I can take <select id="q-foster-type"><option>a dog</option><option>a cat</option><option>a dog or a cat</option></select></label>
      <button class="act" data-mission="foster">Send the offer</button>
      <small>Checked on this device: dates from today on, 1 to ${MAX_NIGHTS} nights. The offer stays pending until ${MISSIONS.foster.until}.</small>`);
  if (pets.length) { showShareText(); showWeakText(); showWordCount(); }
}

const showShareText = () => { $('#q-share-text').textContent = `${shareText(chosen('#q-share-pet'))} ${shareLink()}`; };
const showWeakText = () => { $('#q-rewrite-old').textContent = `Current text (made up for the demo, like the animal): “${weakText(chosen('#q-rewrite-pet'))}”`; };
const showWordCount = () => { $('#q-rewrite-count').textContent = `${wordsOf($('#q-rewrite-text').value).length} words · at least ${MIN_WORDS}`; };

/** Puts text on the clipboard; throws when the browser allows neither the clipboard API nor the older copy command. */
async function copy(text) {
  try { await navigator.clipboard.writeText(text); }
  catch {
    const area = document.createElement('textarea');
    area.value = text; area.setAttribute('aria-hidden', 'true'); area.className = 'q-copy';
    document.body.append(area);
    area.select();
    const copied = document.execCommand('copy');
    area.remove();
    if (!copied) throw new Error('copy refused');
  }
}

/** Why a rewritten description is not handed in, or '' when it passes: long enough, not padding, not the old text again. */
function rewriteProblem(text, original) {
  const words = wordsOf(text), unique = new Set(words), old = new Set(wordsOf(original));
  if (words.length < MIN_WORDS) return `Too short to help: ${words.length} of at least ${MIN_WORDS} words.`;
  if (unique.size < words.length / 2) return 'The same words come back too often. Say more about the animal.';
  if ([...unique].filter(word => !old.has(word)).length < unique.size * 0.6) return 'Too close to the current text. Add what it leaves out.';
  return '';
}

/** Why a foster offer is not sent, or '' when its dates make sense. */
function fosterProblem(from, to) {
  if (!from || !to) return 'Choose both dates.';
  if (from < localDay()) return 'The first day is in the past.';
  const nights = Math.round((dayOf(to) - dayOf(from)) / DAY_MS);
  return nights < 1 ? 'The last day must be after the first.' : nights > MAX_NIGHTS ? `That is ${nights} nights. An offer covers up to ${MAX_NIGHTS}.` : '';
}

/**
 * The task of each mission: checks what the device can check, and returns who and what to count, or a reason not to
 * (`{problem}`). Nothing is counted here.
 */
const TASKS = {
  async share() {
    const pet = chosen('#q-share-pet'), text = shareText(pet), url = shareLink();
    try {
      if (navigator.share) await navigator.share({title: 'Fur Boost', text, url});
      else await copy(`${text} ${url}`);
    } catch (error) {
      return {problem: error.name === 'AbortError' ? 'Share cancelled: nothing was counted.'
        : 'This browser could not share or copy. You can copy the message above by hand, but that cannot be checked, so it is not counted.'};
    }
    return {who: pet.name, what: navigator.share ? 'shared' : 'message and link copied'};
  },
  photoday: () => ({who: 'Photo day', what: 'name put down'}),
  rewrite() {
    const pet = chosen('#q-rewrite-pet'), words = wordsOf($('#q-rewrite-text').value).length;
    const problem = rewriteProblem($('#q-rewrite-text').value, weakText(pet));
    return problem ? {problem} : {who: pet.name, what: `new description handed in (${words} words)`, done: () => { $('#q-rewrite-text').value = ''; showWordCount(); }};
  },
  foster() {
    const from = $('#q-foster-from').value, to = $('#q-foster-to').value, problem = fosterProblem(from, to);
    return problem ? {problem} : {who: 'Weekend foster', what: `offer for ${$('#q-foster-type').value}, ${shortDate(from)} to ${shortDate(to)}`};
  },
};

/** Runs a mission's task after a click on its button, then counts it if the behaviour check and the daily limit allow. */
async function hand(mission, click) {
  const note = text => { $(`#q-${mission}-note`).textContent = text; };
  note('');
  if (capReached()) return say(CAP_TEXT);
  const task = await TASKS[mission]();
  if (task.problem) return note(task.problem);
  const {outcome, score, voided} = attempt(mission, task.who, task.what, click);
  lastScore = score;
  paint();
  if (outcome === 'repeat') return note('Already counted today. It counts once a day for each animal.');
  if (outcome === 'counted') task.done?.();
  say(outcome === 'cap' ? CAP_TEXT
    : outcome === 'paused' ? `${icon('stop')} Paused: these clicks came too fast and too evenly to count${voidedText(voided)}. Wait a moment, then try again.`
    : `Thanks! +${MISSIONS[mission].paws} paws are waiting until ${MISSIONS[mission].until}.`);
}

/** How the check was tested, including where it fails. */
function renderTestResults() {
  const bar = (label, share, digits) => `<div class="row"><span>${label}</span><div class="meter"><i style="width:${100 * share}%"></i></div><span class="val">${(100 * share).toFixed(digits)}%</span></div>`;
  const capital = text => text[0].toUpperCase() + text.slice(1);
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
    <div id="qmsg" class="card" role="status"></div>`;
  $('#quests').innerHTML = `<p class="wide q-cap" id="q-cap" hidden>${icon('alert')} ${CAP_TEXT} Up to ${DAILY_CAP} actions count per device each day; anything you do now is not counted.</p>
    <div id="q-missions" class="wide grid"></div>`;
  $('#quests').insertAdjacentHTML('afterend', `<div class="card" id="q-feed"><h3>What happened next</h3>
      <ul id="q-feed-list" class="q-feed"></ul>
      <div class="demo"><span class="eyebrow">Demo control: play the shelter</span><button class="ghost" id="q-verify">Simulate verification</button></div></div>
    <details class="card" id="q-judges"><summary>For judges: how fake clicks are caught</summary>
      <p>Every mission button records when and where it was pressed. A small model reads the last six presses and pauses a pattern that looks scripted; the daily limit and the shelter's confirmation stop what gets past it.</p>
      <p>Behaviour score of your own latest clicks: <b id="q-score"></b>. A burst is paused from ${bot.threshold} up.</p>
      <div class="demo"><span class="eyebrow">Play an attacker: five evenly spaced clicks on the button centre</span><button class="ghost" id="q-bot">Simulate a script</button></div>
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
    pendingActions: amount(saved.pendingActions), pool: amount(saved.pool), done: sameDay && Array.isArray(saved.done) ? saved.done.filter(isText) : []};
  feed = store.list('fb_quest_feed', entry => isRecord(entry) && Number.isFinite(entry.id) && isText(entry.who) && isText(entry.what) && isText(entry.key)
    && isText(entry.mission) && Object.hasOwn(FEED_END, entry.status));

  build();
  renderMissions();
  paint();
  document.addEventListener('pointermove', () => pointerMoves++);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) paint(); });   // a tab left open overnight starts a new day
  $('#quests').addEventListener('change', e => {
    if (e.target.id === 'q-share-pet') showShareText();
    if (e.target.id === 'q-rewrite-pet') showWeakText();
  });
  $('#quests').addEventListener('input', e => { if (e.target.id === 'q-rewrite-text') showWordCount(); });
  $('#quests').addEventListener('click', e => {
    const button = e.target.closest('[data-mission]');
    if (!button) return;
    // Where on the button the click landed, from -1 to 1 on each axis. Keyboard and scripted clicks land on the centre.
    const box = button.getBoundingClientRect(), real = e.isTrusted && (e.clientX || e.clientY);
    const click = {
      t: performance.now(),
      x: real ? (e.clientX - box.left - box.width / 2) / (box.width / 2) : 0,
      y: real ? (e.clientY - box.top - box.height / 2) / (box.height / 2) : 0,
      moves: pointerMoves,
      touch: e.pointerType === 'touch' ? 1 : 0,
    };
    pointerMoves = 0;
    hand(button.dataset.mission, click);
  });
  $('#q-verify').onclick = () => { const message = verify(); paint(); say(message); };
  $('#q-bot').onclick = () => { $('#q-bot-out').innerHTML = simulateScript(); paint(); };
  renderTestResults();
}
