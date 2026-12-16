// Fur Boost: all inference runs locally with ONNX Runtime Web.
const BREEDS = {1: [[307,'Mixed Breed'],[20,'Beagle'],[78,'Doberman Pinscher'],[103,'German Shepherd Dog'],[109,'Golden Retriever'],[128,'Jack Russell Terrier'],[141,'Labrador Retriever'],[152,'Miniature Pinscher'],[179,'Poodle'],[189,'Rottweiler'],[195,'Schnauzer'],[205,'Shih Tzu'],[213,'Spitz'],[218,'Terrier']],
  2: [[266,'Domestic Short Hair'],[265,'Domestic Medium Hair'],[264,'Domestic Long Hair'],[299,'Tabby'],[285,'Persian'],[292,'Siamese'],[254,'Calico'],[306,'Tuxedo'],[247,'Bengal'],[243,'American Shorthair'],[283,'Oriental Short Hair']]};
let trees, meta, textModel, cover = null;   // cover: the cover photo's score, set by the photo picker
const $ = s => document.querySelector(s);

const fmt = n => Math.round(n).toLocaleString('en-US');
const TABS = [...document.querySelectorAll('nav button')];
function showTab(id, focus) {
  const tst = document.getElementById('toast'); if (tst) tst.classList.remove('on');
  const b = TABS.find(t => t.dataset.tab === id) || TABS[0];
  TABS.forEach(t => { const on = t === b; t.classList.toggle('on', on); t.setAttribute('aria-selected', on); t.tabIndex = on ? 0 : -1;
    $('#' + t.dataset.tab).classList.toggle('on', on); });
  history.replaceState(null, '', '#' + b.dataset.tab);
  b.scrollIntoView({block: 'nearest', inline: 'center'}); if (focus) b.focus();
  window.scrollTo(0, 0); dock();
}
TABS.forEach((b, i) => {
  b.id = 'tab-' + b.dataset.tab; b.setAttribute('aria-controls', b.dataset.tab); $('#' + b.dataset.tab).setAttribute('aria-labelledby', b.id);
  b.onclick = () => showTab(b.dataset.tab);
  b.onkeydown = e => { const d = {ArrowRight: 1, ArrowLeft: -1}[e.key]; if (d) showTab(TABS[(i + d + TABS.length) % TABS.length].dataset.tab, true); };
});
document.addEventListener('click', e => { const g = e.target.closest('[data-go]'); if (g) showTab(g.dataset.go); });
window.addEventListener('hashchange', () => showTab(location.hash.slice(1)));

function fillBreeds() {
  const t = $('[name=Type]').value;
  $('[name=Breed1]').innerHTML = BREEDS[t].map(([id, n]) => `<option value="${id}">${n}</option>`).join('');
}

function vector(p) {
  const desc = (p.desc || '').toLowerCase();
  const f = {Type: p.Type, Age: p.Age, Breed1: p.Breed1, Breed2: 0, Gender: p.Gender, Color1: p.Color1, Color2: 0, Color3: 0,
    MaturitySize: p.MaturitySize, FurLength: p.FurLength, Health: p.Health, Quantity: p.Quantity, Fee: p.Fee, State: p.State,
    vacc_yes: p.vacc_yes, deworm_yes: p.deworm_yes, steril_yes: p.steril_yes, photos: p.photos, videos: p.videos,
    desc_words: p.desc_words ?? (desc.trim() ? desc.trim().split(/\s+/).length : 0), has_name: p.has_name,
    pure_breed: (+p.Breed1 !== 307) ? 1 : 0, rescuer_listings: p.rescuer_listings,
    photo_score: p.photo_score ?? -1, text_score: p.text_score ?? textScore(p.name, p.desc)};
  for (const [k, re] of Object.entries(meta.kw)) f[k] = p[k] ?? (new RegExp(re).test(desc) ? 1 : 0);
  return meta.cols.map(c => +f[c] || 0);
}

// Text score: a logistic model on a 2,000-term TF-IDF of the name and description (words and word pairs).
// The tokenizer and weighting repeat train/app_model_v2.py exactly; tests/smoke.py checks the two agree.
function textScore(name, desc) {
  const tok = (((name || '') + ' . ' + (desc || '')).toLowerCase().match(/[a-z0-9]{2,}/g) || []).filter(t => !textModel.drop.has(t)), n = new Map();
  const add = t => { const j = textModel.index.get(t); if (j !== undefined) n.set(j, (n.get(j) || 0) + 1); };
  tok.forEach((t, i) => { add(t); if (i + 1 < tok.length) add(t + ' ' + tok[i + 1]); });
  let dot = 0, norm = 0;
  for (const [j, c] of n) { const v = (1 + Math.log(c)) * textModel.idf[j]; dot += v * textModel.coef[j]; norm += v * v; }
  return 1 / (1 + Math.exp(-(textModel.b + (norm ? dot / Math.sqrt(norm) : 0))));
}

// The risk model is a 400-tree gradient-boosted ensemble. train/onnx_to_trees.py exports it from the ONNX file and
// checks this evaluator against ONNX Runtime, so the page needs no WebAssembly runtime to score a listing.
async function score(profiles) {
  const {roots, f, t, y, n} = trees;
  return profiles.map(p => {
    const x = Float32Array.from(vector(p)); let s = 0;
    for (let i of roots) { while (f[i] >= 0) { const v = x[f[i]]; i = v <= t[i] || v !== v ? y[i] : n[i]; } s += t[i]; }
    return 1 / (1 + Math.exp(-s));
  });
}

function readForm() {
  const f = new FormData($('#pf')), p = {};
  for (const el of $('#pf').elements) if (el.name) p[el.name] = el.type === 'checkbox' ? (el.checked ? 1 : 0) : el.value;
  p.has_name = p.name.trim() ? 1 : 0; p.photo_score = cover ? cover.risk : -1;
  for (const k of ['Type','Age','Breed1','Gender','Color1','MaturitySize','FurLength','Health','Quantity','Fee','State','photos','videos','rescuer_listings']) p[k] = +p[k];
  return p;
}

const cls = r => r < 0.2 ? 'lo' : r < 0.4 ? 'mid' : 'hi';
const level = r => ({lo: 'Low', mid: 'Medium', hi: 'High'})[cls(r)];
const chip = (r, text) => `<span class="chip ${cls(r)}">${text ?? level(r) + ' risk'}</span>`;
let AVG = 28;   // % of all listings that wait 100+ days; replaced by the measured base rate at start-up
const LEVERS = [
  ['Add photos (to 5)', p => p.photos < 5 && {...p, photos: 5}],
  ['Add a short video', p => p.videos < 1 && {...p, videos: 1}],
  ['Write 80+ words: personality, habits, health', p => { const w = (p.desc||'').trim().split(/\s+/).filter(Boolean).length; return w < 80 && {...p, desc_words: 80}; }],
  ['Give the pet a name', p => !p.has_name && {...p, has_name: 1}],
  ['Mention litter / toilet training', p => !/toilet|litter|potty|trained/.test((p.desc||'').toLowerCase()) && {...p, kw_train: 1}],
  ['Deworm and say so', p => !p.deworm_yes && {...p, deworm_yes: 1}],
];

async function runDoctor() {
  const p = readForm();
  const variants = LEVERS.map(([n, fn]) => [n, fn(p)]).filter(v => v[1]);
  const [base, bare, ...alts] = await score([p, {...p, photo_score: -1}, ...variants.map(v => v[1])]);
  const dc = Math.round((base - bare) * 100), coverTag = !cover ? 'no cover photo yet' : 'the cover photo' + (dc ? ` (${dc > 0 ? '+' : '−'}${Math.abs(dc)} ${Math.abs(dc) === 1 ? 'pt' : 'pts'})` : ' (no change)');
  const tips = variants.map(([n], i) => [n, base - alts[i]]).filter(t => t[1] > 0.002).sort((a, b) => b[1] - a[1]);
  const top = tips.length ? tips[0][1] : 1, pct = Math.round(base * 100);
  $('#doc-out').innerHTML = `
    <div class="result-head"><span class="eyebrow">Chance of waiting 100+ days</span>${chip(base)}</div>
    <div class="risk">${pct}%</div>
    <div class="meter" role="img" aria-label="${pct}% for this listing, ${AVG}% for the average listing"><i style="width:${base * 100}%"></i><span class="ref" style="left:${AVG}%"></span></div>
    <div class="meter-key"><span style="left:${AVG}%">average listing ${AVG}%</span></div>
    <p class="reads">The estimate reads <span class="tag m">the form</span> <span class="tag${p.desc.trim() ? ' m' : ''}">${p.desc.trim() ? 'the description' : 'no description yet'}</span> <span class="tag${cover ? ' m' : ''}">${coverTag}</span></p>
    ${base > 0.4 ? '<p>This pet is a good candidate for <a href="#sponsor" data-go="sponsor"><b>Sponsor a Long-Stayer</b></a>.</p>' : ''}
    <h3>Edits to try</h3>
    ${tips.length ? `<div class="rows">${tips.map(([n, d]) => `<div class="row"><span>${n}</span><div class="meter"><i style="width:${Math.max(4, d / top * 100)}%"></i></div><span class="val">−${(d * 100).toFixed(1)} pts</span></div>`).join('')}</div>
    <p class="note">Bars show the model's estimate of the drop in risk, in percentage points.</p>` : '<p>No edit moves the estimate. The profile is already complete.</p>'}
    <p class="note"><b>Why "try" and not "do":</b> in the data, shelters that post more photos are also better at adoption overall. Within the same shelter the effect is much smaller. Fur Boost can split your next listings into two groups and measure the real effect for you.</p>
    <button class="act" id="ab">Start an A/B test on my next 20 listings</button> <p class="note" id="ab-msg" role="status"></p>`;
  $('#risk-dock').innerHTML = `<b>${pct}%</b><span>${level(base)} risk of a long wait<br>Show the edits to try</span>`; dock();
  $('#ab').onclick = () => { localStorage.setItem('fb_ab', JSON.stringify({start: Date.now(), tips: tips.map(t => t[0])}));
    $('#ab-msg').textContent = '✓ Test plan saved on this device: even-numbered listings get the edits, odd ones stay as they are.'; };
}

// Sponsor: synthetic shelter, seeded RNG so the demo is reproducible. Checkout is a sandbox: no real charge.
function rng(s) { return () => (s = (s * 1664525 + 1013904223) % 4294967296) / 4294967296; }
const NAMES = ['Mochi','Bobby','Coco','Lucky','Oreo','Milo','Kiki','Snowy','Brownie','Tiger','Lily','Max','Putih','Comel','Ginger','Rocky','Bella','Tompok','Luna','Bujang','Choco','Leo','Mimi','Sandy'];
const CARE_PER_DAY = 8, EXTRA_DAYS = 60;   // RM per shelter day; extra days a long-stayer costs (editable in Impact tab)
const store = (k, v) => v === undefined ? JSON.parse(localStorage.getItem(k) || 'null') : localStorage.setItem(k, JSON.stringify(v));
let shelterPets = [];
const goalOf = p => Math.max(30, Math.round(p.risk * EXTRA_DAYS * CARE_PER_DAY / 10) * 10);
const boostList = g => { const b = [g >= 60 && 'photo session', g >= 120 && 'featured week', g >= 200 && 'vet check'].filter(Boolean); return b.length ? b : ['featured week']; };
const boostsFor = g => boostList(g).join(' + ');
const face = p => p.Type === 1 ? '🐶' : '🐱';
const age = m => m < 12 ? m + ' months' : (m / 12) + (m === 12 ? ' year' : ' years');
async function runSponsor() {
  if (!shelterPets.length) {
    const r = rng(7);
    shelterPets = NAMES.map(n => {
      const t = r() < 0.55 ? 1 : 2, b = BREEDS[t][r() < 0.7 ? 0 : 1 + Math.floor(r() * (BREEDS[t].length - 1))][0];
      return {name: n, Type: t, Age: [2,3,6,12,24,36,60,96][Math.floor(r() * 8)], Breed1: b, Gender: 1 + Math.floor(r() * 2), Color1: 1 + Math.floor(r() * 7),
        MaturitySize: 1 + Math.floor(r() * 3), FurLength: 1 + Math.floor(r() * 2), Health: r() < 0.9 ? 1 : 2, Quantity: 1, Fee: r() < 0.8 ? 0 : 150,
        State: r() < 0.6 ? 41326 : 41401, vacc_yes: +(r() < 0.5), deworm_yes: +(r() < 0.5), steril_yes: +(r() < 0.3), photos: Math.floor(r() * 6),
        videos: 0, desc_words: Math.floor(r() * 120), has_name: 1, rescuer_listings: 12, text_score: meta.text_score_mean ?? 0.28};   // demo animals have no text or photo
    });
    const risk = await score(shelterPets);
    shelterPets.forEach((p, i) => p.risk = risk[i]); shelterPets.sort((a, b) => b.risk - a.risk);
  }
  const pets = shelterPets, funded = store('fb_fund') || {}, ledger = store('fb_ledger') || [];
  const exp = pets.reduce((a, p) => a + p.risk, 0), raised = ledger.reduce((a, t) => a + t.amount, 0);
  const stat = (v, label, sub) => `<div class="stat"><b>${v}</b><span>${label}</span>${sub ? `<small>${sub}</small>` : ''}</div>`;
  $('#sp-stats').innerHTML = stat(pets.length, 'animals in the shelter') + stat(exp.toFixed(1), 'expected to wait 100+ days') +
    stat(pets.filter(p => p.risk > 0.4).length, 'flagged for a boost') + stat('RM ' + fmt(raised), 'raised so far', 'sandbox, no real money');
  $('#sp-list').innerHTML = pets.slice(0, 8).map((p, i) => {
    const got = funded[p.name] || 0, goal = goalOf(p), done = got >= goal;
    return `<article class="card pet"><div class="pet-head"><span class="avatar" aria-hidden="true">${face(p)}</span><div><b>${p.name}</b><small>${p.Type === 1 ? 'Dog' : 'Cat'} · ${age(p.Age)}</small></div></div>
      <div class="goal"><span>Long-wait risk</span>${chip(p.risk, Math.round(p.risk * 100) + '% · ' + level(p.risk))}</div>
      <div class="tags" aria-label="The goal covers extra care and">${boostList(goal).map(t => `<span>${t}</span>`).join('')}<span>extra care</span></div>
      <div><div class="goal"><span><b>RM ${fmt(got)}</b> raised</span><span>goal RM ${fmt(goal)}</span></div>
      <div class="meter" role="img" aria-label="RM ${got} of RM ${goal} raised"><i style="width:${Math.min(100, got / goal * 100)}%"></i></div></div>
      <button class="act" data-i="${i}" ${done ? 'disabled' : ''}>${done ? 'Fully funded 🎉' : 'Sponsor ' + p.name}</button></article>`;
  }).join('');
  $('#home-top').innerHTML = pets.slice(0, 4).map(p => `<div class="row"><span class="avatar" aria-hidden="true">${face(p)}</span><span><b>${p.name}</b> · ${age(p.Age)}<div class="meter" style="margin-top:.3rem"><i style="width:${p.risk * 100}%"></i></div></span>${chip(p.risk, Math.round(p.risk * 100) + '%')}</div>`).join('');
  document.querySelectorAll('#sp-list button').forEach(b => b.onclick = () => openCheckout(pets[b.dataset.i]));
  $('#sp-ledger').innerHTML = ledger.length ? `<h3>Transparent ledger</h3><table class="stack"><tr><th>Receipt</th><th>Pet</th><th class="num">Amount</th><th>Method</th><th>Goes to</th></tr>${ledger.slice(-6).reverse().map(t => `<tr><td>${t.id}</td><td>${t.pet}</td><td class="num">RM ${fmt(t.amount)}</td><td>${t.method}</td><td>Shelter account (simulated)</td></tr>`).join('')}</table>` : '';
}
function openCheckout(p) {
  const goal = goalOf(p), got = (store('fb_fund') || {})[p.name] || 0, left = goal - got;
  const m = $('#modal'), opener = document.activeElement; m.classList.add('on');
  m.innerHTML = `<div class="card dialog" role="dialog" aria-modal="true" aria-labelledby="pay-title">
    <h3 id="pay-title">Sponsor ${p.name} ${face(p)}</h3>
    <p>${p.name} has a <b>${Math.round(p.risk * 100)}%</b> chance of waiting more than 100 days. RM ${left} is still needed for a ${boostsFor(goal)} and extra care.</p>
    <div class="amounts">${[10, 20, 50].map(a => `<button class="amt${a === 20 ? ' on' : ''}" data-a="${a}">RM ${a}</button>`).join('')}<input id="amt-custom" type="number" min="1" max="1000" placeholder="Other"></div>
    <label>Pay with <select id="pay-m"><option>FPX online banking</option><option>DuitNow QR</option><option>Card</option></select></label>
    <p class="note">🔒 Sandbox checkout: no real money moves. In production the payment goes straight to the shelter's own account; Fur Boost never holds funds.</p>
    <p id="pay-err" role="alert"></p>
    <div class="actions"><button class="act" id="pay-go">Pay (sandbox)</button><button class="ghost" id="pay-x">Cancel</button></div></div>`;
  let amount = 20;
  m.querySelectorAll('.amt').forEach(b => b.onclick = () => { m.querySelectorAll('.amt').forEach(x => x.classList.remove('on')); b.classList.add('on'); amount = +b.dataset.a; $('#amt-custom').value = ''; });
  $('#amt-custom').oninput = e => { m.querySelectorAll('.amt').forEach(x => x.classList.remove('on')); amount = +e.target.value; };
  const close = () => { m.classList.remove('on'); m.innerHTML = ''; document.removeEventListener('keydown', keys); if (opener && opener.isConnected) opener.focus(); };
  const keys = e => {
    if (e.key === 'Escape') return close();
    if (e.key !== 'Tab') return;   // keep focus inside the dialog
    const f = [...m.querySelectorAll('button,input,select')], first = f[0], last = f[f.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  };
  document.addEventListener('keydown', keys); m.querySelector('.amt.on').focus();
  $('#pay-x').onclick = close; m.onclick = e => { if (e.target === m) close(); };
  $('#pay-go').onclick = () => {
    if (!(amount >= 1 && amount <= 1000) || amount !== Math.round(amount)) { $('#pay-err').textContent = 'Enter a whole amount between RM 1 and RM 1,000.'; return; }
    const funded = store('fb_fund') || {}, ledger = store('fb_ledger') || [];
    funded[p.name] = (funded[p.name] || 0) + amount; store('fb_fund', funded);
    const id = 'FB-' + Date.now().toString(36).toUpperCase().slice(-6);
    ledger.push({id, pet: p.name, amount, method: $('#pay-m').value, t: Date.now()}); store('fb_ledger', ledger);
    m.querySelector('.dialog').innerHTML = `<h3>Thank you! 🎉</h3><p>Receipt <b>${id}</b>: RM ${amount} for ${p.name} (sandbox, no real charge).</p>
      <p>${funded[p.name] >= goal ? p.name + ' is now fully funded.' : 'RM ' + (goal - funded[p.name]) + ' to go for ' + p.name + '.'}</p>
      <p class="note">Share it: “I just sponsored ${p.name}, a ${p.Type === 1 ? 'dog' : 'cat'} who needs a little extra help to find a home. Join me on Fur Boost.”</p><div class="actions"><button class="act" id="pay-x">Done</button></div>`;
    $('#pay-x').onclick = close; $('#pay-x').focus(); runSponsor();
  };
}

// Paw Quest. Three layers keep rewards honest: a behaviour model, a daily cap, and pay-out only on verified actions.
const QUESTS = [['Share a long-stayer on social media', 10, 'a friend opens your link', '📣'], ['Volunteer for a photo day', 30, 'the shelter confirms', '📸'],
  ['Rewrite a weak description', 20, 'the shelter accepts the text', '✍️'], ['Sign up to foster for a weekend', 50, 'the shelter confirms', '🏠']];
const DAILY_CAP = 5, MATCH_RM = 2;
let bot, moves = 0, burst = {pts: 0, n: 0}; const acts = [];
// The photo picker reports the cover photo here; the risk estimate is then recomputed with it.
function setCover(c) { cover = c; return runDoctor(); }
// On a phone the status card can be off screen when a quest button is tapped: repeat the message where it can be seen.
let toastTimer;
function toast(msg) {
  const t = $('#toast'), m = $('#qmsg');
  if (!t || !m) return;
  const r = m.getBoundingClientRect();
  if (!msg || (r.top >= 0 && r.bottom <= innerHeight)) return t.classList.remove('on');
  t.textContent = msg.replace(/<[^>]+>/g, ''); t.classList.add('on');
  clearTimeout(toastTimer); toastTimer = setTimeout(() => t.classList.remove('on'), 4000);
}
document.addEventListener('pointermove', () => moves++);
function botScore(a) {
  const t = a.slice(-6); if (t.length < 4) return null;
  const gaps = t.slice(1).map((v, i) => v.t - t[i].t), mean = gaps.reduce((x, y) => x + y) / gaps.length;
  const sd = v => { const m = v.reduce((x, y) => x + y) / v.length; return Math.sqrt(v.reduce((x, y) => x + (y - m) ** 2, 0) / v.length); };
  const touch = t.some(c => c.touch) ? 1 : 0, med = [...gaps].sort((x, y) => x - y)[Math.floor(gaps.length / 2)];
  const f = [Math.log10(Math.max(1, med)), sd(gaps) / mean, Math.log1p(t.reduce((x, c) => x + c.moves, 0) / t.length) * (1 - touch),
    (sd(t.map(c => c.x)) + sd(t.map(c => c.y))) / 2, t.reduce((x, c) => x + Math.hypot(c.x, c.y), 0) / t.length, touch];
  const z = f.reduce((x, v, i) => x + bot.coef[i] * (v - bot.mean[i]) / bot.scale[i], bot.intercept);
  return 1 / (1 + Math.exp(-z));
}
function runQuest() {
  const today = new Date().toISOString().slice(0, 10);
  let q = store('fb_quest') || {}; if (q.day !== today) q = {day: today, n: 0, pts: q.pts || 0, pending: q.pending || 0, pool: q.pool || 0};
  const save = () => store('fb_quest', q);
  const draw = msg => { $('#q-log').innerHTML = `<div class="stats">
      <div class="stat"><b id="pts">${fmt(q.pts)}</b><span>paws confirmed</span></div>
      <div class="stat"><b>${fmt(q.pending)}</b><span>paws waiting for verification</span></div>
      <div class="stat"><b>${q.n} of ${DAILY_CAP}</b><span>actions today</span><small class="dots" aria-hidden="true">${Array.from({length: DAILY_CAP}, (_, i) => `<i class="${i < q.n ? 'on' : ''}"></i>`).join('')}</small></div>
      <div class="stat"><b>RM ${fmt(q.pool)}</b><span>released from the matching pool</span><small>sandbox</small></div></div>
    <div id="qmsg" class="card" role="status">${msg || ''}</div>
    <div class="demo"><span class="eyebrow">Demo controls: play the shelter, or play an attacker</span><button class="ghost" id="q-verify">Simulate verification</button><button class="ghost" id="q-bot">Simulate a script</button></div>`;
    toast(msg);
    $('#q-verify').onclick = () => { if (!q.pending) return draw('Nothing is waiting for verification.'); const n = q.pendingN || 1; q.pts += q.pending; q.pool += MATCH_RM * n; q.pending = 0; q.pendingN = 0; burst = {pts: 0, n: 0}; save(); draw(`Verified. Paws confirmed, and the sponsor's matching pool released RM ${MATCH_RM * n} to the shelter (simulated).`); };
    $('#q-bot').onclick = () => { const t0 = performance.now(); acts.length = 0; let out; for (let i = 0; i < 5; i++) out = act(i % 4, {t: t0 + i * 120, x: 0, y: 0, moves: 0, touch: 0}); draw(out); };
  };
  const act = (i, c) => {
    acts.push(c); const s = botScore(acts);
    if (s !== null && s >= bot.threshold) {
      q.pending -= burst.pts; q.pendingN -= burst.n; q.n -= burst.n; const n = burst.n; burst = {pts: 0, n: 0}; save();
      return `⛔ Paused: this pattern looks automated (bot score ${s.toFixed(2)}). Nothing was counted${n ? `, and ${n} unverified action${n > 1 ? 's' : ''} from this burst ${n > 1 ? 'were' : 'was'} voided` : ''}.`;
    }
    if (q.n >= DAILY_CAP) return `Daily limit reached (${DAILY_CAP} actions per device). Come back tomorrow.`;
    q.n++; q.pending += QUESTS[i][1]; q.pendingN = (q.pendingN || 0) + 1; save(); burst.pts += QUESTS[i][1]; burst.n++;
    return `Thanks! +${QUESTS[i][1]} paws are waiting until ${QUESTS[i][2]}.` + (s !== null ? ` Bot score ${s.toFixed(2)}.` : '');
  };
  $('#quests').innerHTML = QUESTS.map(([t, v, how, icon], i) => `<div class="card quest"><span class="icon" aria-hidden="true">${icon}</span><b class="t">${t}</b><span><span class="pill">+${v} paws</span></span><small>Counted when ${how}.</small><button class="act" data-i="${i}">I did it</button></div>`).join('');
  document.querySelectorAll('#quests button').forEach(b => b.onclick = e => {
    const r = b.getBoundingClientRect(), real = e.isTrusted && (e.clientX || e.clientY);
    const c = {t: performance.now(), x: real ? (e.clientX - r.left - r.width / 2) / (r.width / 2) : 0, y: real ? (e.clientY - r.top - r.height / 2) / (r.height / 2) : 0, moves, touch: e.pointerType === 'touch' ? 1 : 0};
    moves = 0; draw(act(+b.dataset.i, c));
  });
  const f = bot.families, pct = v => (100 * v).toFixed(0) + '%';
  const bar = (label, v, digits) => `<div class="row"><span>${label}</span><div class="meter"><i style="width:${100 * v}%"></i></div><span class="val">${(100 * v).toFixed(digits)}%</span></div>`;
  $('#q-test').innerHTML = `<h3>How the bot check was tested</h3><p>No public click logs exist for PetFinder.my, so we stress-tested the check on simulated sessions and report where it fails.</p>
    <span class="eyebrow">Simulated attackers caught by the behaviour check</span>
    <div class="rows">${Object.entries(f).map(([k, v]) => bar(k, v.caught, 0)).join('')}</div>
    <p>Honest sessions paused: ${(100 * bot.human_false_pause_rate).toFixed(2)}%. Cheap scripts are stopped; careful ones are not. So the money is protected by the next two layers:</p>
    <span class="eyebrow">Share of the matching pool that reaches bots</span>
    <div class="rows">${Object.entries(bot.pool_leak).map(([k, v]) => bar(k[0].toUpperCase() + k.slice(1), v, 1)).join('')}</div>
    <p class="note">Scenario: 1,000 accounts, 5% bots trying 200 actions a day, 1 in 5 of them stealthy. Thresholds must be recalibrated on real logs before launch.</p>`;
  draw();
}

// Impact calculator: measured within-shelter gain curve + user assumptions.
let impact;
function runImpact() {
  const f = $('#imp'), n = +f.n.value, b = +f.b.value, e = +f.e.value / 100, days = +f.d.value, cost = +f.c.value, k = +f.k.value;
  $('#imp-b').textContent = b + '%'; $('#imp-e').textContent = Math.round(e * 100) + '%';
  const [reach, frac] = impact.within[b], long = n * impact.within_base_rate, boosts = Math.round(n * frac);
  const m = long * reach, r = long * frac, extra = (m - r) * e;
  const row = (name, hit) => `<tr><td>${name}</td><td class="num">${hit.toFixed(1)}</td><td class="num">${(hit * e).toFixed(1)}</td><td class="num">${fmt(hit * e * days)}</td><td class="num">RM ${fmt(hit * e * days * cost)}</td></tr>`;
  const cmp = (name, hit, c) => `<div class="row"><span>${name}</span><div class="meter ${c}"><i style="width:${hit / long * 100}%"></i></div><span class="val">${hit.toFixed(1)}</span></div>`;
  $('#imp-out').innerHTML = `<p>About <b>${long.toFixed(0)}</b> of ${fmt(n)} animals are expected to wait 100+ days. With <b>${boosts}</b> boosts (RM ${fmt(boosts * k)} raised from sponsors), this many of them get one:</p>
    <div class="compare" role="img" aria-label="Long-stayers reached: ${r.toFixed(1)} with random choice, ${m.toFixed(1)} with the Fur Boost ranking, out of ${long.toFixed(0)}">${cmp('Random choice', r, 'ctx')}${cmp('Fur Boost ranking', m, '')}</div>
    <p class="note">Long-stayers reached. Each track is all ${long.toFixed(0)} expected long-stayers.</p>
    <div class="stats">
      <div class="stat"><b>${(m / r).toFixed(2)}×</b><span>more long-stayers reached with the same money</span><small><span class="tag m">Measured</span></small></div>
      <div class="stat"><b>RM ${fmt(boosts * k / (m * e))}</b><span>per extra adoption with Fur Boost</span><small>RM ${fmt(boosts * k / (r * e))} when picked at random</small></div>
      <div class="stat"><b>${fmt(m * e * days)}</b><span>shelter days saved</span><small>${fmt(r * e * days)} when picked at random</small></div>
    </div>
    <details><summary>See the numbers as a table</summary><table><tr><th>Who gets the boosts</th><th class="num">Long-stayers reached</th><th class="num">Extra adoptions</th><th class="num">Shelter days saved</th><th class="num">Care cost saved</th></tr>${row('Random choice', r)}${row('Fur Boost ranking', m)}</table></details>`;
}

// Funds per 1,000 users: a transparent calculator; the range comes from train/funnel.py.
let funnel;
function runFunnel() {
  const f = $('#fun'), c = +f.c.value / 100, g = +f.g.value, v = +f.v.value / 100, m = +f.m.value;
  $('#fun-c').textContent = (c * 100).toFixed(1) + '%'; $('#fun-v').textContent = Math.round(v * 100) + '%';
  const donors = 1000 * c, gifts = donors * g, fees = donors * 1, match = Math.min(300, 1000 * v * m), net = gifts - fees + match;
  const r = funnel.net_to_shelters_rm.map(Math.round);
  const top = Math.max(r[2] * 1.15, net * 1.1), pos = x => (100 * Math.min(x, top) / top).toFixed(1);
  $('#fun-out').innerHTML = `<span class="eyebrow">Reaches shelters each month</span>
    <div class="hero-num">RM ${fmt(net)}</div>
    <p>That funds about <b>${(net / 60).toFixed(0)}</b> boosts of RM 60.</p>
    <table><tr><td>Sponsor gifts (${donors.toFixed(0)} donors)</td><td class="num">RM ${fmt(gifts)}</td></tr>
    <tr><td>Payment fees (RM 1 per FPX transfer)</td><td class="num">− RM ${fmt(fees)}</td></tr>
    <tr><td>Corporate matching pool (capped at RM 300)</td><td class="num">RM ${fmt(match)}</td></tr>
    <tr><td>Hosting and AI inference (static site, model runs in the browser)</td><td class="num">RM 0</td></tr>
    <tr class="total"><td>Reaches shelters each month</td><td class="num">RM ${fmt(net)}</td></tr></table>
    <div class="range" role="img" aria-label="Simulated range: RM ${r[0]} to RM ${r[2]}, median RM ${r[1]}. Your inputs give RM ${fmt(net)}."><i style="left:${pos(r[0])}%;width:${pos(r[2]) - pos(r[0])}%"></i><b style="left:${pos(net)}%"></b>
      <span class="top" style="left:${pos(net)}%">your inputs</span><span style="left:${pos(r[0])}%">RM ${r[0]}</span><span style="left:${pos(r[1])}%">median RM ${r[1]}</span><span style="left:${pos(r[2])}%">RM ${r[2]}</span></div>
    <p class="note">The band is the range from 20,000 simulated months over the uncertainty in each input (5th to 95th percentile). The 1.6% default is the share of nonprofit website visitors who donate in the M+R Benchmarks study.</p>`;
}

(async () => {
  fillBreeds(); $('[name=Type]').onchange = () => { fillBreeds(); runDoctor(); };
  meta = await (await fetch('model/model_meta.json')).json();
  $('#auc').textContent = meta.auc.toFixed(3); $('#auc-np').textContent = meta.auc_no_photo.toFixed(3);
  const c = meta.calibration, mid = c.pred.length >> 1, last = c.pred.length - 1;
  $('#cal').textContent = `predicted ${c.pred[mid].toFixed(2)} → observed ${c.obs[mid].toFixed(2)} in a middle tenth, ${c.pred[last].toFixed(2)} → ${c.obs[last].toFixed(2)} in the riskiest tenth`;
  const [tj, tm] = await Promise.all(['longstay_trees', 'text_model'].map(f => fetch(`model/${f}.json`).then(r => r.json())));
  textModel = {...tm, index: new Map(tm.terms.map((t, i) => [t, i])), drop: new Set(tm.drop)};   // drop: words about the outcome, ignored
  trees = {roots: tj.roots, f: Int8Array.from(tj.f), t: Float32Array.from(tj.t), y: Int32Array.from(tj.y), n: Int32Array.from(tj.n)};
  $('#pf').oninput = runDoctor;
  [bot, impact, funnel, ladder] = await Promise.all(['botfilter', 'impact', 'funnel', 'ladder'].map(f => fetch(`model/${f}.json`).then(r => r.json())));
  AVG = Math.round(impact.base_rate * 100);
  $('#imp-n').textContent = `${fmt(impact.shelters)} shelters, ${fmt(impact.pets)} pets`;
  $('#imp-np').textContent = `With no photos the 20% budget still reaches ${impact.within_shelter_lift_20_no_photo.toFixed(2)}× more than random choice.`;
  await runDoctor(); await runSponsor(); runQuest();
  $('#imp').oninput = runImpact; runImpact(); $('#fun').oninput = runFunnel; runFunnel();
  runHome(); runLadder();
})();

// How it works: the measured steps from the form-only model to the full offline model (train/full_model.py writes ladder.json).
let ladder;
function runLadder() {
  const app = meta.results['form + text + cover photo'], full = ladder.ladder.at(-1), sum = Object.values(ladder.summary).at(-1);
  const h = Object.values(ladder.history).map(v => v.auc).sort(), x = v => v.toFixed(2) + '×', f = v => v.toFixed(3);
  const row = (name, r, c = '') => `<tr${c}><td>${name}</td><td class="num">${f(r.auc)}</td><td class="num">${f(r.within_auc)}</td><td class="num">${x(r.reach20)}</td></tr>`;
  $('#ladder').innerHTML = `<tr><th>Model</th><th class="num">AUC</th><th class="num">Same-shelter AUC</th><th class="num">Reach, 20% budget</th></tr>` +
    row('Form only (29 inputs)', ladder.ladder[0]) +
    row('<b>This app</b>: form + description + cover photo, scored in your browser', app, ' class="here"') +
    row('Full model, offline: larger photo network, shelter profile, two boosted models', full) +
    `<tr><td>Scenario: the platform adds how each rescuer's other listings ended</td><td class="num">${h[0].toFixed(2)} to ${h[1].toFixed(2)}</td><td class="num">no gain</td><td class="num">no gain</td></tr>`;
  $('#ladder-note').textContent = `Every number comes from 5-fold cross-validation grouped by rescuer. Same-shelter AUC compares only animals of the same shelter, which is what a shelter's ranking needs. ` +
    `Split three different ways, the full model averages AUC ${f(sum.auc.mean)} (${f(sum.auc.min)} to ${f(sum.auc.max)}). ` +
    `The last row is a scenario, not a test: the data has no dates, so each rescuer's listings were split at random into two halves and a pet saw only how the other half ended. ` +
    `The lower figure leaves out likely litter-mates. Only PetFinder.my holds that history.`;
}

// Overview numbers come from the same model files the other tabs use, so they cannot drift.
function runHome() {
  const [reach, frac] = impact.within[20], net = funnel.net_to_shelters_rm;
  const stat = (v, label, sub) => `<div class="stat"><b>${v}</b><span>${label}</span><small>${sub}</small></div>`;
  $('#k-base').textContent = Math.round(impact.base_rate * 100) + '%';
  $('#home-kpi').innerHTML = stat(meta.auc.toFixed(2), 'AUC of the long-stay model', 'validated by rescuer, reading form, text and cover photo') +
    stat((reach / frac).toFixed(2) + '×', 'more long-stayers reached', 'same budget, inside the same shelter') +
    stat('RM ' + fmt(net[1]), 'to shelters per 1,000 monthly users', `simulated range RM ${fmt(net[0])} to ${fmt(net[2])}`) +
    stat('RM 0', 'hosting and AI running cost', 'everything runs in the browser');
}

// While someone edits the form the risk number can scroll out of view (always on a phone, and on a short laptop screen
// when typing the description), so a dock repeats the live risk until the number is visible again.
function dock() {
  const r = $('#doc-out .risk'), top = document.querySelector('header').getBoundingClientRect().bottom;
  const seen = r && (b => b.top >= top - 4 && b.bottom <= innerHeight)(r.getBoundingClientRect());
  const editing = (b => b.bottom > top && b.top < innerHeight)($('#pf').getBoundingClientRect());   // not while looking at the photo picker
  $('#risk-dock').classList.toggle('on', $('#doctor').classList.contains('on') && editing && !seen && !!$('#risk-dock').innerHTML);
}
addEventListener('scroll', dock, {passive: true}); addEventListener('resize', dock);
$('#risk-dock').onclick = () => scrollTo({top: $('#doc-out').getBoundingClientRect().top + scrollY - document.querySelector('header').offsetHeight - 12});
if (location.hash.length > 1 && $(location.hash + '.tab')) showTab(location.hash.slice(1));
