// Fur Boost: all inference runs locally with ONNX Runtime Web.
const BREEDS = {1: [[307,'Mixed Breed'],[20,'Beagle'],[78,'Doberman Pinscher'],[103,'German Shepherd Dog'],[109,'Golden Retriever'],[128,'Jack Russell Terrier'],[141,'Labrador Retriever'],[152,'Miniature Pinscher'],[179,'Poodle'],[189,'Rottweiler'],[195,'Schnauzer'],[205,'Shih Tzu'],[213,'Spitz'],[218,'Terrier']],
  2: [[266,'Domestic Short Hair'],[265,'Domestic Medium Hair'],[264,'Domestic Long Hair'],[299,'Tabby'],[285,'Persian'],[292,'Siamese'],[254,'Calico'],[306,'Tuxedo'],[247,'Bengal'],[243,'American Shorthair'],[283,'Oriental Short Hair']]};
let session, meta;
const $ = s => document.querySelector(s);

document.querySelectorAll('nav button').forEach(b => b.onclick = () => {
  document.querySelectorAll('nav button,.tab').forEach(e => e.classList.remove('on'));
  b.classList.add('on'); $('#' + b.dataset.tab).classList.add('on');
});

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
    pure_breed: (+p.Breed1 !== 307) ? 1 : 0, rescuer_listings: p.rescuer_listings};
  for (const [k, re] of Object.entries(meta.kw)) f[k] = p[k] ?? (new RegExp(re).test(desc) ? 1 : 0);
  return meta.cols.map(c => +f[c] || 0);
}

async function score(profiles) {
  const rows = profiles.map(vector);
  const x = new ort.Tensor('float32', Float32Array.from(rows.flat()), [rows.length, meta.cols.length]);
  const out = await session.run({x});
  const pr = out.probabilities.data;
  return profiles.map((_, i) => pr[2 * i + 1]);
}

function readForm() {
  const f = new FormData($('#pf')), p = {};
  for (const el of $('#pf').elements) if (el.name) p[el.name] = el.type === 'checkbox' ? (el.checked ? 1 : 0) : el.value;
  p.has_name = p.name.trim() ? 1 : 0;
  for (const k of ['Type','Age','Breed1','Gender','Color1','MaturitySize','FurLength','Health','Quantity','Fee','State','photos','videos','rescuer_listings']) p[k] = +p[k];
  return p;
}

const cls = r => r < 0.2 ? 'lo' : r < 0.4 ? 'mid' : 'hi';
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
  const [base, ...alts] = await score([p, ...variants.map(v => v[1])]);
  const tips = variants.map(([n], i) => [n, base - alts[i]]).filter(t => t[1] > 0.002).sort((a, b) => b[1] - a[1]);
  $('#doc-out').innerHTML = `
    <div>Chance of waiting 100+ days</div>
    <div class="risk ${cls(base)}">${Math.round(base * 100)}%</div>
    <div class="bar"><i style="width:${base * 100}%"></i></div>
    <p>Average listing: 28%. ${base > 0.4 ? 'High risk: this pet is a good candidate for <b>Sponsor a Long-Stayer</b>.' : ''}</p>
    <h3>Edits to try</h3>
    ${tips.length ? `<table>${tips.map(([n, d]) => `<tr><td>${n}</td><td>model: −${(d * 100).toFixed(1)} pp</td></tr>`).join('')}</table>` : '<p>No edit moves the estimate. The profile is already complete.</p>'}
    <p class="note"><b>Why "try" and not "do":</b> in the data, shelters that post more photos are also better at adoption overall. Within the same shelter the effect is much smaller. Fur Boost can split your next listings into two groups and measure the real effect for you.</p>
    <button class="act" id="ab">Start an A/B test on my next 20 listings</button> <span id="ab-msg"></span>`;
  $('#ab').onclick = () => { localStorage.setItem('fb_ab', JSON.stringify({start: Date.now(), tips: tips.map(t => t[0])}));
    $('#ab-msg').textContent = 'Test plan saved on this device: even-numbered listings get the edits, odd ones stay as they are.'; };
}

// Sponsor: synthetic shelter, seeded RNG so the demo is reproducible. Checkout is a sandbox: no real charge.
function rng(s) { return () => (s = (s * 1664525 + 1013904223) % 4294967296) / 4294967296; }
const NAMES = ['Mochi','Bobby','Coco','Lucky','Oreo','Milo','Kiki','Snowy','Brownie','Tiger','Lily','Max','Putih','Comel','Ginger','Rocky','Bella','Tompok','Luna','Bujang','Choco','Leo','Mimi','Sandy'];
const CARE_PER_DAY = 8, EXTRA_DAYS = 60;   // RM per shelter day; extra days a long-stayer costs (editable in Impact tab)
const store = (k, v) => v === undefined ? JSON.parse(localStorage.getItem(k) || 'null') : localStorage.setItem(k, JSON.stringify(v));
let shelterPets = [];
const goalOf = p => Math.max(30, Math.round(p.risk * EXTRA_DAYS * CARE_PER_DAY / 10) * 10);
const boostsFor = g => [g >= 60 && 'photo session', g >= 120 && 'featured week', g >= 200 && 'vet check'].filter(Boolean).join(' + ') || 'featured week';
async function runSponsor() {
  if (!shelterPets.length) {
    const r = rng(7);
    shelterPets = NAMES.map(n => {
      const t = r() < 0.55 ? 1 : 2, b = BREEDS[t][r() < 0.7 ? 0 : 1 + Math.floor(r() * (BREEDS[t].length - 1))][0];
      return {name: n, Type: t, Age: [2,3,6,12,24,36,60,96][Math.floor(r() * 8)], Breed1: b, Gender: 1 + Math.floor(r() * 2), Color1: 1 + Math.floor(r() * 7),
        MaturitySize: 1 + Math.floor(r() * 3), FurLength: 1 + Math.floor(r() * 2), Health: r() < 0.9 ? 1 : 2, Quantity: 1, Fee: r() < 0.8 ? 0 : 150,
        State: r() < 0.6 ? 41326 : 41401, vacc_yes: +(r() < 0.5), deworm_yes: +(r() < 0.5), steril_yes: +(r() < 0.3), photos: Math.floor(r() * 6),
        videos: 0, desc_words: Math.floor(r() * 120), has_name: 1, rescuer_listings: 12};
    });
    const risk = await score(shelterPets);
    shelterPets.forEach((p, i) => p.risk = risk[i]); shelterPets.sort((a, b) => b.risk - a.risk);
  }
  const pets = shelterPets, funded = store('fb_fund') || {}, ledger = store('fb_ledger') || [];
  const exp = pets.reduce((a, p) => a + p.risk, 0), raised = ledger.reduce((a, t) => a + t.amount, 0);
  $('#sp-stats').innerHTML = `<div><b>${pets.length}</b> animals in shelter</div><div><b>${exp.toFixed(1)}</b> expected to wait 100+ days</div><div><b>${pets.filter(p => p.risk > 0.4).length}</b> flagged for a boost</div><div><b>RM ${raised}</b> raised (sandbox)</div>`;
  $('#sp-list').innerHTML = pets.slice(0, 8).map((p, i) => {
    const got = funded[p.name] || 0, goal = goalOf(p), done = got >= goal;
    return `<div class="card"><b>${p.Type === 1 ? '🐶' : '🐱'} ${p.name}</b>, ${p.Age} months
      <div>Long-wait risk <b class="${cls(p.risk)}">${Math.round(p.risk * 100)}%</b></div>
      <div class="note">Goal covers the expected extra care cost and a ${boostsFor(goal)}.</div>
      <div>RM ${got} of ${goal}</div><div class="bar"><i style="width:${Math.min(100, got / goal * 100)}%"></i></div>
      <p><button class="act" data-i="${i}" ${done ? 'disabled' : ''}>${done ? 'Fully funded 🎉' : 'Sponsor ' + p.name}</button></p></div>`;
  }).join('');
  document.querySelectorAll('#sp-list button').forEach(b => b.onclick = () => openCheckout(pets[b.dataset.i]));
  $('#sp-ledger').innerHTML = ledger.length ? `<h3>Transparent ledger</h3><table>${ledger.slice(-6).reverse().map(t => `<tr><td>${t.id}</td><td>${t.pet}</td><td>RM ${t.amount}</td><td>${t.method}</td><td>→ shelter account (simulated)</td></tr>`).join('')}</table>` : '';
}
function openCheckout(p) {
  const goal = goalOf(p), got = (store('fb_fund') || {})[p.name] || 0, left = goal - got;
  const m = $('#modal'); m.classList.add('on');
  m.innerHTML = `<div class="card dialog" role="dialog" aria-label="Sponsor ${p.name}">
    <h3>Sponsor ${p.name} ${p.Type === 1 ? '🐶' : '🐱'}</h3>
    <p>${p.name} has a <b>${Math.round(p.risk * 100)}%</b> chance of waiting more than 100 days. RM ${left} is still needed for a ${boostsFor(goal)} and extra care.</p>
    <div class="amounts">${[10, 20, 50].map(a => `<button class="amt${a === 20 ? ' on' : ''}" data-a="${a}">RM ${a}</button>`).join('')}<input id="amt-custom" type="number" min="1" max="1000" placeholder="Other"></div>
    <label>Pay with <select id="pay-m"><option>FPX online banking</option><option>DuitNow QR</option><option>Card</option></select></label>
    <p class="note">🔒 Sandbox checkout: no real money moves. In production the payment goes straight to the shelter's own account; Fur Boost never holds funds.</p>
    <p id="pay-err" class="hi"></p>
    <button class="act" id="pay-go">Pay (sandbox)</button> <button class="ghost" id="pay-x">Cancel</button></div>`;
  let amount = 20;
  m.querySelectorAll('.amt').forEach(b => b.onclick = () => { m.querySelectorAll('.amt').forEach(x => x.classList.remove('on')); b.classList.add('on'); amount = +b.dataset.a; $('#amt-custom').value = ''; });
  $('#amt-custom').oninput = e => { m.querySelectorAll('.amt').forEach(x => x.classList.remove('on')); amount = +e.target.value; };
  const close = () => { m.classList.remove('on'); m.innerHTML = ''; };
  $('#pay-x').onclick = close; m.onclick = e => { if (e.target === m) close(); };
  $('#pay-go').onclick = () => {
    if (!(amount >= 1 && amount <= 1000) || amount !== Math.round(amount)) { $('#pay-err').textContent = 'Enter a whole amount between RM 1 and RM 1,000.'; return; }
    const funded = store('fb_fund') || {}, ledger = store('fb_ledger') || [];
    funded[p.name] = (funded[p.name] || 0) + amount; store('fb_fund', funded);
    const id = 'FB-' + Date.now().toString(36).toUpperCase().slice(-6);
    ledger.push({id, pet: p.name, amount, method: $('#pay-m').value, t: Date.now()}); store('fb_ledger', ledger);
    m.querySelector('.dialog').innerHTML = `<h3>Thank you! 🎉</h3><p>Receipt <b>${id}</b>: RM ${amount} for ${p.name} (sandbox, no real charge).</p>
      <p>${funded[p.name] >= goal ? p.name + ' is now fully funded.' : 'RM ' + (goal - funded[p.name]) + ' to go for ' + p.name + '.'}</p>
      <p class="note">Share it: “I just sponsored ${p.name}, a ${p.Type === 1 ? 'dog' : 'cat'} who needs a little extra help to find a home. Join me on Fur Boost.”</p><button class="act" id="pay-x">Done</button>`;
    $('#pay-x').onclick = close; runSponsor();
  };
}

// Paw Quest. Three layers keep rewards honest: a behaviour model, a daily cap, and pay-out only on verified actions.
const QUESTS = [['📣 Share a long-stayer on social media', 10, 'a friend opens your link'], ['📸 Volunteer for a photo day', 30, 'the shelter confirms'],
  ['✍️ Rewrite a weak description', 20, 'the shelter accepts the text'], ['🏠 Sign up to foster for a weekend', 50, 'the shelter confirms']];
const DAILY_CAP = 5, MATCH_RM = 2;
let bot, moves = 0, burst = {pts: 0, n: 0}; const acts = [];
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
  const draw = msg => { $('#q-log').innerHTML = `Your paws: <b id="pts">${q.pts}</b> confirmed, ${q.pending} waiting for verification · actions today: ${q.n} of ${DAILY_CAP} · matching pool released: <b>RM ${q.pool}</b> (sandbox)
    <div id="qmsg">${msg || ''}</div><p><button class="ghost" id="q-verify">Simulate verification</button> <button class="ghost" id="q-bot">Simulate a script</button></p>`;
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
  $('#quests').innerHTML = QUESTS.map(([t, v, how], i) => `<div class="card">${t}<p><b>+${v}</b> paws <small>counted when ${how}</small></p><button class="act" data-i="${i}">I did it</button></div>`).join('');
  document.querySelectorAll('#quests button').forEach(b => b.onclick = e => {
    const r = b.getBoundingClientRect(), real = e.isTrusted && (e.clientX || e.clientY);
    const c = {t: performance.now(), x: real ? (e.clientX - r.left - r.width / 2) / (r.width / 2) : 0, y: real ? (e.clientY - r.top - r.height / 2) / (r.height / 2) : 0, moves, touch: e.pointerType === 'touch' ? 1 : 0};
    moves = 0; draw(act(+b.dataset.i, c));
  });
  const f = bot.families, pct = v => (100 * v).toFixed(0) + '%';
  $('#q-test').innerHTML = `<h3>How the bot check was tested</h3><p>No public click logs exist for PetFinder.my, so we stress-tested the check on simulated sessions and report where it fails.</p>
    <table><tr><th>Simulated attacker</th><th>Caught</th></tr>${Object.entries(f).map(([k, v]) => `<tr><td>${k}</td><td>${pct(v.caught)}</td></tr>`).join('')}</table>
    <p>Honest sessions paused: ${(100 * bot.human_false_pause_rate).toFixed(2)}%. Cheap scripts are stopped; careful ones are not. So the money is protected by the next two layers:</p>
    <table><tr><th>Controls in place</th><th>Share of the matching pool reaching bots</th></tr>${Object.entries(bot.pool_leak).map(([k, v]) => `<tr><td>${k}</td><td>${(100 * v).toFixed(1)}%</td></tr>`).join('')}</table>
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
  const row = (name, hit) => `<tr><td>${name}</td><td><b>${hit.toFixed(1)}</b> long-stayers reached</td><td>${(hit * e).toFixed(1)} extra adoptions</td><td>${Math.round(hit * e * days)} shelter days saved</td><td>RM ${Math.round(hit * e * days * cost)} care cost saved</td></tr>`;
  $('#imp-out').innerHTML = `<p>About <b>${long.toFixed(0)}</b> of ${n} animals are expected to wait 100+ days. With <b>${boosts}</b> boosts (RM ${boosts * k} raised from sponsors):</p>
    <table>${row('Random choice', r)}${row('Fur Boost ranking', m)}</table>
    <p><b>${(m / r).toFixed(2)}×</b> more long-stayers reached with the same money. Under these assumptions, one extra adoption of a long-stayer costs sponsors <b>RM ${Math.round(boosts * k / (m * e))}</b> with Fur Boost, against RM ${Math.round(boosts * k / (r * e))} when animals are picked at random.</p>`;
}

// Funds per 1,000 users: a transparent calculator; the range comes from train/funnel.py.
let funnel;
function runFunnel() {
  const f = $('#fun'), c = +f.c.value / 100, g = +f.g.value, v = +f.v.value / 100, m = +f.m.value;
  $('#fun-c').textContent = (c * 100).toFixed(1) + '%'; $('#fun-v').textContent = Math.round(v * 100) + '%';
  const donors = 1000 * c, gifts = donors * g, fees = donors * 1, match = Math.min(300, 1000 * v * m), net = gifts - fees + match;
  const r = funnel.net_to_shelters_rm.map(x => Math.round(x / 10) * 10);
  $('#fun-out').innerHTML = `<table><tr><td>Sponsor gifts (${donors.toFixed(0)} donors)</td><td>RM ${gifts.toFixed(0)}</td></tr>
    <tr><td>Payment fees (RM 1 per FPX transfer)</td><td>− RM ${fees.toFixed(0)}</td></tr>
    <tr><td>Corporate matching pool (capped at RM 300)</td><td>RM ${match.toFixed(0)}</td></tr>
    <tr><td>Hosting and AI inference (static site, model runs in the browser)</td><td>RM 0</td></tr>
    <tr><td><b>Reaches shelters each month</b></td><td><b>RM ${net.toFixed(0)}</b></td></tr></table>
    <p>That funds about <b>${(net / 60).toFixed(0)}</b> boosts. Simulated over the uncertainty in each input (20,000 runs): RM ${r[0]} to RM ${r[2]}, median RM ${r[1]}. The 1.6% default is the share of nonprofit website visitors who donate in the M+R Benchmarks study.</p>`;
}

(async () => {
  fillBreeds(); $('[name=Type]').onchange = () => { fillBreeds(); runDoctor(); };
  meta = await (await fetch('model/model_meta.json')).json();
  $('#auc').textContent = meta.auc.toFixed(3);
  ort.env.wasm.wasmPaths = new URL('vendor/', location.href).href; ort.env.wasm.numThreads = 1; ort.env.logLevel = 'error';
  session = await ort.InferenceSession.create('model/longstay.onnx');
  $('#pf').oninput = runDoctor;
  bot = await (await fetch('model/botfilter.json')).json();
  await runDoctor(); await runSponsor(); runQuest();
  impact = await (await fetch('model/impact.json')).json(); $('#imp').oninput = runImpact; runImpact();
  funnel = await (await fetch('model/funnel.json')).json(); $('#fun').oninput = runFunnel; runFunnel();
})();
