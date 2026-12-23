/**
 * Paw Quest: small community actions that earn "paws" and release money from a corporate matching pool.
 * Three layers keep rewards honest:
 *   1. a behaviour check (logistic model on click timing and pointer movement, train/botfilter.py);
 *   2. a daily cap per device;
 *   3. pay-out only after the action is verified (a friend opens the link, the shelter confirms).
 * Everything is simulated in this demo; the state lives in this browser's storage.
 */
import {$, fmt, icon, isAmount, isRecord, store} from './dom.js';

/** [title, paws, what verifies it, icon] */
const QUESTS = [
  ['Share a long-stayer on social media', 10, 'a friend opens your link', 'share'],
  ['Volunteer for a photo day', 30, 'the shelter confirms', 'camera'],
  ['Rewrite a weak description', 20, 'the shelter accepts the text', 'edit'],
  ['Sign up to foster for a weekend', 50, 'the shelter confirms', 'home'],
];
const DAILY_CAP = 5;       // actions per device per day
const MATCH_RM = 2;        // RM released from the matching pool per verified action
const WINDOW = 6;          // the behaviour check reads the last six clicks
const MIN_CLICKS = 4;      // and needs at least four to say anything

let bot;                   // the behaviour model and its test results (model/botfilter.json)
let state;                 // today's counters, persisted
let pointerMoves = 0;      // pointer movement since the last click
let burst = {paws: 0, actions: 0};   // unverified actions since the last verification; voided if the pattern looks automated
const clicks = [];

const mean = values => values.reduce((a, b) => a + b, 0) / values.length;
const spread = values => { const m = mean(values); return Math.sqrt(mean(values.map(v => (v - m) ** 2))); };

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

/** Records one action and returns the message to show. */
function act(questIndex, click) {
  const [, paws, verifiedWhen] = QUESTS[questIndex];
  clicks.push(click);
  const score = botScore(clicks);
  if (score !== null && score >= bot.threshold) {
    const voided = burst.actions;
    state.pending -= burst.paws; state.pendingActions -= voided; state.today -= voided;
    burst = {paws: 0, actions: 0};
    store.set('fb_quest', state);
    return `${icon('stop')} Paused: this pattern looks automated (bot score ${score.toFixed(2)}). Nothing was counted` +
      (voided ? `, and ${voided} unverified action${voided > 1 ? 's' : ''} from this burst ${voided > 1 ? 'were' : 'was'} voided.` : '.');
  }
  if (state.today >= DAILY_CAP) return `Daily limit reached (${DAILY_CAP} actions per device). Come back tomorrow.`;
  state.today++; state.pending += paws; state.pendingActions++;
  burst.paws += paws; burst.actions++;
  store.set('fb_quest', state);
  return `Thanks! +${paws} paws are waiting until ${verifiedWhen}.` + (score !== null ? ` Bot score ${score.toFixed(2)}.` : '');
}

/** An action checked elsewhere (the Second Look photo mission): it obeys the daily limit and waits for the shelter like the others. */
export function addChecked(paws, text) {
  if (state.today >= DAILY_CAP) { render(`Daily limit reached (${DAILY_CAP} actions per device). Come back tomorrow.`); return false; }
  state.today++; state.pending += paws; state.pendingActions++;
  store.set('fb_quest', state);
  render(text);
  return true;
}

function verify() {
  if (!state.pending) return 'Nothing is waiting for verification.';
  const released = MATCH_RM * (state.pendingActions || 1);
  state.confirmed += state.pending; state.pool += released; state.pending = 0; state.pendingActions = 0;
  burst = {paws: 0, actions: 0};
  store.set('fb_quest', state);
  return `Verified. Paws confirmed, and the sponsor's matching pool released RM ${released} to the shelter (simulated).`;
}

/** Five perfectly regular clicks on the button centre with no pointer movement: what a cheap script looks like. */
function simulateScript() {
  const start = performance.now();
  clicks.length = 0;
  let message;
  for (let i = 0; i < 5; i++) message = act(i % QUESTS.length, {t: start + i * 120, x: 0, y: 0, moves: 0, touch: 0});
  return message;
}

/** On a phone the status card can be off screen when a quest button is tapped: repeat the message where it is seen. */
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

function render(message = '') {
  const tile = (value, label, extra = '') => `<div class="stat"><b>${value}</b><span>${label}</span>${extra}</div>`;
  const dots = Array.from({length: DAILY_CAP}, (_, i) => `<i class="${i < state.today ? 'on' : ''}"></i>`).join('');
  $('#q-log').innerHTML = `<div class="stats">
      ${tile(`<span id="pts">${fmt(state.confirmed)}</span>`, 'paws confirmed')}
      ${tile(fmt(state.pending), 'paws waiting for verification')}
      ${tile(`${state.today} of ${DAILY_CAP}`, 'actions today', `<small class="dots" aria-hidden="true">${dots}</small>`)}
      ${tile(`RM ${fmt(state.pool)}`, 'released from the matching pool', '<small>sandbox</small>')}</div>
    <div id="qmsg" class="card" role="status">${message}</div>
    <div class="demo"><span class="eyebrow">Demo controls: play the shelter, or play an attacker</span>
      <button class="ghost" id="q-verify">Simulate verification</button><button class="ghost" id="q-bot">Simulate a script</button></div>`;
  toast(message);
  $('#q-verify').onclick = () => render(verify());
  $('#q-bot').onclick = () => render(simulateScript());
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

/** @param {object} botModel parsed model/botfilter.json */
export function initQuest(botModel) {
  bot = botModel;
  const today = new Date().toISOString().slice(0, 10), saved = store.get('fb_quest', {}, isRecord);
  const count = value => (isAmount(value) ? value : 0);   // a counter that is missing or not a number starts at zero
  // A new day resets the daily counter; paws and the pool carry over.
  state = {day: today, today: saved.day === today ? count(saved.today) : 0, confirmed: count(saved.confirmed), pending: count(saved.pending),
    pendingActions: count(saved.pendingActions), pool: count(saved.pool)};

  document.addEventListener('pointermove', () => pointerMoves++);
  $('#quests').innerHTML = QUESTS.map(([title, paws, verifiedWhen, iconName], i) => `<div class="card quest">
    <span class="icon" aria-hidden="true">${icon(iconName)}</span><b class="t">${title}</b><span><span class="pill">+${paws} paws</span></span>
    <small>Counted when ${verifiedWhen}.</small><button class="act" data-quest="${i}">I did it</button></div>`).join('');
  $('#quests').addEventListener('click', e => {
    const button = e.target.closest('[data-quest]');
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
    render(act(+button.dataset.quest, click));
  });
  renderTestResults();
  render();
}
