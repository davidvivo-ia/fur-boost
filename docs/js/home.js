/** Overview: headline numbers and a preview of the ranking. Everything is read from the model files, so it cannot drift. */
import {$, ageText, avatar, chip, fmt, stat} from './dom.js';
import {portrait} from './portrait.js';

export function renderHomeNumbers({meta}, impact, funnel) {
  const [reach, budget] = impact.within[20], [low, median, high] = funnel.net_to_shelters_rm;
  $('#k-base').textContent = `${Math.round(impact.base_rate * 100)}%`;
  $('#home-kpi').innerHTML =
    stat(meta.auc.toFixed(2), 'AUC of the long-stay model', 'validated by rescuer, reading form, text and cover photo') +
    stat(`${(reach / budget).toFixed(2)}×`, 'more long-stayers reached', 'same budget, inside the same shelter') +
    stat(`RM ${fmt(median)}`, 'to shelters per 1,000 monthly users', `simulated range RM ${fmt(low)} to ${fmt(high)}`) +
    stat('RM 0', 'hosting and AI running cost', 'everything runs in the browser');
}

/** The animal at the top of the demo shelter's ranking, introduced by name, and the three that follow. */
export function renderHomePreview(pets, goalOf) {
  const [first, ...rest] = pets, kind = first.Type === 1 ? 'dog' : 'cat';
  $('#home-meet').innerHTML = `${portrait(first, 'banner')}<div class="meet-body">
    <span class="eyebrow">Top of this week's ranking</span>
    <h3>Meet ${first.name}</h3>
    <p>A ${ageText(first.Age).replace(/s$/, '')}-old ${kind} with a <b>${Math.round(first.risk * 100)}%</b> chance of still waiting after 100 days. RM ${fmt(goalOf(first))} covers the extra care and a boost.</p></div>`;
  $('#home-top').innerHTML = rest.slice(0, 3).map(pet => `<div class="row">${avatar(pet)}
    <span><b>${pet.name}</b> · ${ageText(pet.Age)}<div class="meter" style="margin-top:.3rem"><i style="width:${pet.risk * 100}%"></i></div></span>
    ${chip(pet.risk, `${Math.round(pet.risk * 100)}%`)}</div>`).join('');
}
