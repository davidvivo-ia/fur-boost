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

// Sponsor: synthetic shelter, seeded RNG so the demo is reproducible.
function rng(s) { return () => (s = (s * 1664525 + 1013904223) % 4294967296) / 4294967296; }
const NAMES = ['Mochi','Bobby','Coco','Lucky','Oreo','Milo','Kiki','Snowy','Brownie','Tiger','Lily','Max','Putih','Comel','Ginger','Rocky','Bella','Tompok','Luna','Bujang','Choco','Leo','Mimi','Sandy'];
async function runSponsor() {
  const r = rng(7), pets = NAMES.map((n, i) => {
    const t = r() < 0.55 ? 1 : 2, b = BREEDS[t][r() < 0.7 ? 0 : 1 + Math.floor(r() * (BREEDS[t].length - 1))][0];
    return {name: n, Type: t, Age: [2,3,6,12,24,36,60,96][Math.floor(r() * 8)], Breed1: b, Gender: 1 + Math.floor(r() * 2), Color1: 1 + Math.floor(r() * 7),
      MaturitySize: 1 + Math.floor(r() * 3), FurLength: 1 + Math.floor(r() * 2), Health: r() < 0.9 ? 1 : 2, Quantity: 1, Fee: r() < 0.8 ? 0 : 150,
      State: r() < 0.6 ? 41326 : 41401, vacc_yes: +(r() < 0.5), deworm_yes: +(r() < 0.5), steril_yes: +(r() < 0.3), photos: Math.floor(r() * 6),
      videos: 0, desc_words: Math.floor(r() * 120), has_name: 1, rescuer_listings: 12};
  });
  const risk = await score(pets);
  pets.forEach((p, i) => p.risk = risk[i]); pets.sort((a, b) => b.risk - a.risk);
  const funded = JSON.parse(localStorage.getItem('fb_fund') || '{}');
  const exp = risk.reduce((a, b) => a + b, 0);
  $('#sp-stats').innerHTML = `<div><b>${pets.length}</b> animals in shelter</div><div><b>${exp.toFixed(1)}</b> expected to wait 100+ days</div><div><b>${pets.filter(p => p.risk > 0.4).length}</b> flagged for a boost</div>`;
  $('#sp-list').innerHTML = pets.slice(0, 8).map(p => {
    const got = funded[p.name] || 0;
    return `<div class="card"><b>${p.Type === 1 ? '🐶' : '🐱'} ${p.name}</b>, ${p.Age} months
      <div>Long-wait risk <b class="${cls(p.risk)}">${Math.round(p.risk * 100)}%</b></div>
      <div>Boost fund: RM ${got} / 60</div><div class="bar"><i style="width:${Math.min(100, got / 60 * 100)}%"></i></div>
      <p><button class="act" data-n="${p.name}" ${got >= 60 ? 'disabled' : ''}>Sponsor RM 20 (simulated)</button></p></div>`;
  }).join('');
  document.querySelectorAll('#sp-list button').forEach(b => b.onclick = () => {
    funded[b.dataset.n] = (funded[b.dataset.n] || 0) + 20; localStorage.setItem('fb_fund', JSON.stringify(funded)); runSponsor(); });
}

// Paw Quest with a lightweight, on-device bot check.
const QUESTS = [['📣 Share a long-stayer on social media', 10], ['📸 Volunteer for a photo day', 30], ['✍️ Rewrite a weak description', 20], ['🏠 Sign up to foster for a weekend', 50]];
const clicks = []; let moves = 0;
document.addEventListener('pointermove', () => moves++);
function botScore() {
  const t = clicks.slice(-4); if (t.length < 3) return 0;
  const gaps = t.slice(1).map((v, i) => v - t[i]), mean = gaps.reduce((a, b) => a + b) / gaps.length;
  const sd = Math.sqrt(gaps.reduce((a, g) => a + (g - mean) ** 2, 0) / gaps.length);
  let s = 0; if (mean < 800) s += 0.5; if (sd < 40) s += 0.3; if (moves < 5) s += 0.3; return Math.min(1, s);
}
function runQuest() {
  let pts = +(localStorage.getItem('fb_pts') || 0);
  $('#quests').innerHTML = QUESTS.map(([q, v], i) => `<div class="card">${q}<p><b>+${v}</b> paws</p><button class="act" data-i="${i}">I did it</button></div>`).join('');
  $('#q-log').innerHTML = `Your paws: <b id="pts">${pts}</b><div id="qmsg"></div>`;
  document.querySelectorAll('#quests button').forEach(b => b.onclick = () => {
    clicks.push(performance.now()); const s = botScore();
    if (s >= 0.6) { $('#qmsg').textContent = `Paused: this looks automated (score ${s.toFixed(1)}). Slow down and try again.`; return; }
    pts += QUESTS[b.dataset.i][1]; localStorage.setItem('fb_pts', pts); $('#pts').textContent = pts; $('#qmsg').textContent = 'Thanks! Counted.'; moves = 0;
  });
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

(async () => {
  fillBreeds(); $('[name=Type]').onchange = () => { fillBreeds(); runDoctor(); };
  meta = await (await fetch('model/model_meta.json')).json();
  $('#auc').textContent = meta.auc.toFixed(3);
  ort.env.wasm.wasmPaths = new URL('vendor/', location.href).href; ort.env.wasm.numThreads = 1; ort.env.logLevel = 'error';
  session = await ort.InferenceSession.create('model/longstay.onnx');
  $('#pf').oninput = runDoctor;
  await runDoctor(); await runSponsor(); runQuest();
  impact = await (await fetch('model/impact.json')).json(); $('#imp').oninput = runImpact; runImpact();
})();
