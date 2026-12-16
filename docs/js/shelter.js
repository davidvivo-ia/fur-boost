/**
 * My shelter list: listings saved from Profile Doctor, ranked by risk so a shelter knows who to boost first when
 * the budget covers only a few animals. The list lives in this browser's storage and is never sent anywhere.
 */
import {$, ageText, chip, esc, icon, riskLevel, store} from './dom.js';
import {readForm} from './doctor.js';

const KEY = 'fb_shelter';
const BUDGET = 0.2;        // share of the list flagged "boost first", the default budget of the Impact tab
const MAX_ANIMALS = 200;

let model;

const label = listing => listing.name.trim() || `Unnamed ${listing.Type === 1 ? 'dog' : 'cat'}`;

/** Saved listings with their current risk, riskiest first. Risk is recomputed, so a retrained model applies at once. */
function ranked() {
  return store.get(KEY, []).map(listing => ({listing, risk: model.risk(listing)})).sort((a, b) => b.risk - a.risk);
}

/** The ranking as a CSV file a shelter can open in a spreadsheet. */
function csv(rows, boosts) {
  const cell = value => `"${String(value).replace(/"/g, '""')}"`;
  const lines = rows.map(({listing, risk}, i) => [i + 1, label(listing), listing.Type === 1 ? 'dog' : 'cat', listing.Age, Math.round(risk * 100), i < boosts ? 'yes' : 'no'].map(cell).join(','));
  return ['rank,name,species,age_months,long_wait_risk_percent,boost_first', ...lines].join('\n');
}

function render() {
  const rows = ranked(), out = $('#sl-out');
  if (!rows.length) {
    out.innerHTML = '<p class="note">No animals yet. Fill in a listing above and press "Save to my shelter list".</p>';
    return;
  }
  const boosts = Math.max(1, Math.round(rows.length * BUDGET));
  out.innerHTML = `<table class="stack"><tr><th>Rank</th><th>Pet</th><th>Long-wait risk</th><th>With a 20% budget</th><th></th></tr>
    ${rows.map(({listing, risk}, i) => `<tr><td>${i + 1}</td><td><b>${esc(label(listing))}</b> · ${listing.Type === 1 ? 'Dog' : 'Cat'}, ${ageText(listing.Age)}</td>
      <td>${chip(risk, `${Math.round(risk * 100)}% · ${riskLevel(risk)}`)}</td><td>${i < boosts ? '<span class="tag m">Boost first</span>' : ''}</td>
      <td class="num"><button type="button" class="link" data-remove="${listing.id}" aria-label="Remove ${esc(label(listing))} from the list">Remove</button></td></tr>`).join('')}</table>
    <div class="actions"><a class="ghost small" id="sl-csv" download="fur-boost-shelter-list.csv" href="data:text/csv;charset=utf-8,${encodeURIComponent(csv(rows, boosts))}">Download as CSV</a>
      <button type="button" class="ghost small" id="sl-clear">Clear the list</button>
      <span class="note">${rows.length} ${rows.length === 1 ? 'animal' : 'animals'}, ${boosts} to boost first.</span></div>`;
}

function save(button) {
  const list = store.get(KEY, []);
  if (list.length >= MAX_ANIMALS) { button.textContent = `The list is full (${MAX_ANIMALS} animals)`; return; }
  list.push({...readForm(), id: Date.now().toString(36)});
  store.set(KEY, list);
  button.innerHTML = `${icon('check')} Saved (${list.length} in your list)`;
  render();
}

export function initShelterList(riskModel) {
  model = riskModel;
  // The result card is redrawn on every keystroke, so its button is handled from the card itself.
  $('#doc-out').addEventListener('click', e => {
    const button = e.target.closest('#save-listing');
    if (button) save(button);
  });
  $('#sl-out').addEventListener('click', e => {
    const remove = e.target.closest('[data-remove]');
    if (remove) store.set(KEY, store.get(KEY, []).filter(listing => listing.id !== remove.dataset.remove));
    else if (e.target.closest('#sl-clear')) store.set(KEY, []);
    else return;
    render();
  });
  render();
}
