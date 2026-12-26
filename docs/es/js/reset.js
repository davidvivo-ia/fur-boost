/**
 * Reset demo: puts the demo back to its first state by clearing what this app stored in the browser (gifts, pledges,
 * animals that left the list, the outcomes staff recorded for them and the record that undoes the last one, the staff
 * view switch, the simulated days, paws, saved listings).
 * Every key the app stores starts with PREFIX, so a new one (fb_undo, fb_staff) is cleared too. The theme choice is kept.
 * The question is asked inside the page.
 */
import {$, store} from './dom.js';

// Spanish copy: its keys start with fbes_, so Reset demo here clears them and leaves the English site's (fb_) alone.
// The theme (fb_theme) is shared with the English site and is outside the prefix, so it is kept.
const PREFIX = 'fbes_';
const KEPT = [];

/** Markup for a "Reset demo" control; any screen can place one, the clicks are handled here. */
export const resetControl = () => '<span class="reset"><button type="button" class="link" data-reset="ask">Reiniciar la demo</button></span>';

function ask(holder) {
  holder.innerHTML = `<span role="group" aria-label="Reiniciar la demo">¿Borrar las donaciones, los compromisos, los resultados anotados, las huellas y los anuncios guardados en este navegador?
    <button type="button" class="link" data-reset="yes">Sí, reiniciar</button> <button type="button" class="link" data-reset="no">Cancelar</button></span>`;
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
