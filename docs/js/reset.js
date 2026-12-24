/**
 * Reset demo: puts the demo back to its first state by clearing what this app stored in the browser (gifts, pledges,
 * animals that left the list, the outcomes staff recorded for them and the record that undoes the last one, the staff
 * view switch, the simulated days, paws, saved listings).
 * Every key the app stores starts with PREFIX, so a new one (fb_undo, fb_staff) is cleared too. The theme choice is kept.
 * The question is asked inside the page.
 */
import {$, store} from './dom.js';

const PREFIX = 'fb_';
const KEPT = ['fb_theme'];

/** Markup for a "Reset demo" control; any screen can place one, the clicks are handled here. */
export const resetControl = () => '<span class="reset"><button type="button" class="link" data-reset="ask">Reset demo</button></span>';

function ask(holder) {
  holder.innerHTML = `<span role="group" aria-label="Reset demo">Clear the gifts, pledges, recorded outcomes, paws and saved listings kept in this browser?
    <button type="button" class="link" data-reset="yes">Yes, reset</button> <button type="button" class="link" data-reset="no">Cancel</button></span>`;
  $('[data-reset=no]', holder).focus();
}

function cancel(holder) {
  holder.outerHTML = resetControl();
}

function reset() {
  store.clear(PREFIX, KEPT);
  location.reload();
}

/** Adds the control to the page footer and answers every "Reset demo" control on the page. */
export function initReset() {
  $('footer').insertAdjacentHTML('beforeend', ` · ${resetControl()}`);
  document.addEventListener('click', e => {
    const button = e.target.closest('[data-reset]');
    if (!button) return;
    const holder = button.closest('.reset'), parent = holder.parentElement;
    if (button.dataset.reset === 'ask') ask(holder);
    else if (button.dataset.reset === 'yes') reset();
    else { cancel(holder); $('[data-reset=ask]', parent).focus(); }
  });
}
