/** Overview: headline numbers and a preview of the ranking. Everything is read from the model files, so it cannot drift. */
import {$, agedPhrase, ageText, avatar, chip, esc, fmt, stat} from './dom.js';
import {portrait} from './portrait.js';
import {resetControl} from './reset.js';

export function renderHomeNumbers({meta}, impact, funnel) {
  const [low, median, high] = funnel.net_to_shelters_rm;
  $('#k-base').textContent = `${Math.round(impact.base_rate * 100)}%`;
  const timesIn100 = Math.round(meta.auc * 100);   // AUC: how often a long-stayer is ranked above an animal that is not one
  $('#home-kpi').innerHTML =
    stat(`${timesIn100} in 100`, `The model ranks a true long-stayer above another animal ${timesIn100} times in 100`,
      `50 is a coin toss. Validated by rescuer, reading form, text and cover photo (AUC ${meta.auc.toFixed(2)})`) +
    stat(`${impact.within_shelter_lift_20.toFixed(2)}×`, 'more long-stayers reached', 'same budget, inside the same shelter') +
    stat(`RM ${fmt(median)}`, 'to shelters per 1,000 monthly users', `typical month in our simulation, range RM ${fmt(low)} to ${fmt(high)}`) +
    stat('RM 0', 'hosting and AI running cost', 'everything runs in the browser');
}

/**
 * The animal at the top of the demo shelter's ranking, introduced by name, and the three that follow.
 * @param {object[]} waiting the animals still in the shelter, riskiest first
 */
export function renderHomePreview(waiting, goalOf) {
  const [first, ...rest] = waiting;
  $('#home-meet').innerHTML = first ? meet(first, goalOf(first))
    : `<div class="meet-body"><h3>Everyone went home</h3><p>No animal of the demo shelter is waiting any more. ${resetControl()} to start again.</p></div>`;
  $('#home-top').innerHTML = rest.slice(0, 3).map(pet => `<div class="row">${avatar(pet)}
    <span><b>${esc(pet.name)}</b> · ${ageText(pet.Age)}<div class="meter" style="margin-top:.3rem"><i style="width:${pet.risk * 100}%"></i></div></span>
    ${chip(pet.risk, `${Math.round(pet.risk * 100)}%`)}</div>`).join('');
}

function meet(pet, goal) {
  return `${portrait(pet, 'banner')}<div class="meet-body">
    <span class="eyebrow">Top of this week's ranking</span>
    <h3>Meet ${esc(pet.name)}</h3>
    <p>${agedPhrase(pet.Age).replace(/^a/, 'A')} ${pet.Type === 1 ? 'dog' : 'cat'} with a <b>${Math.round(pet.risk * 100)}%</b> chance of still waiting after 100 days. RM ${fmt(goal)} covers the extra care and a boost.</p></div>`;
}
