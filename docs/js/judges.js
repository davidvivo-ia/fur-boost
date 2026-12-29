/**
import {t} from './i18n.js';
 * Tour for judges · ~2 minutes.
 * Injects its own button and panel so the tour does not depend on a large HTML patch.
 * Walks: problem → Profile Doctor sample → cover picker → Sponsor → Impact → About.
 * Esc / Close ends the tour. Arrow keys move between steps.
 */
import {$, $$} from './dom.js';

const STEPS = [
  {
    tab: 'home',
    title: 'The problem',
    body: 'About 28% of PetFinder.my listings still wait after 100 days. Those pets get the least attention. Fur Boost ranks who is most likely to wait — inside the same shelter — so a limited boost budget hits more true long-stayers.',
  },
  {
    tab: 'doctor',
    guide: 'listing',
    title: 'Profile Doctor (live score)',
    body: 'A made-up senior dog with a thin listing is scored on this device. The model reads the form, the description and (when present) the cover photo. Nothing is uploaded. Nothing about who listed the pet is used.',
  },
  {
    tab: 'doctor',
    guide: 'cover',
    title: 'Cover photo picker',
    body: 'Photos stay on the device. DINO ViT-S/16 (fetched only when needed) ranks which shot should lead. In the data, only about one listing in three already leads with its best-scoring photo.',
  },
  {
    tab: 'sponsor',
    title: 'Sponsor a Long-Stayer',
    body: 'Animals ranked by long-stay risk. Sponsors fund a boost or pledge toward an adoption fee. Demo only: no real money moves. Goals are priced from the animal (age, health, care), not from how the listing is written.',
  },
  {
    tab: 'impact',
    title: 'Measured reach',
    body: 'With a 20% budget inside the same shelter, the ranking reaches about 1.88× the long-stayers random choice reaches (cross-validated; 1.55× on rescuers the model never saw). Hosting is RM 0 on GitHub Pages up to ~33,000 monthly users.',
  },
  {
    tab: 'impact',
    title: 'When to help',
    body: 'Same 20% budget on animals still waiting at day 30 reaches about 52.8% of long-stayers versus 41.4% at listing (+11 points). Mechanical in part; price is a 30-day delay. Shown in Impact.',
  },
  {
    tab: 'about',
    title: 'How it works & limits',
    body: 'Linked-rescuer folds, a locked fifth of rescuers, and honest gaps (weaker on unseen rescuers; puppies under-reached). Open the notebook and ANALYSIS.md for every figure.',
  },
];

let panel, step = 0, showTab, doctorPromise;

function ensureUi() {
  if ($('#judges-tour')) return;
  // Button in the hero CTA (next to existing actions)
  const cta = $('.hero .cta');
  if (cta && !cta.querySelector('[data-judges-tour]')) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'ghost';
    btn.dataset.judgesTour = '';
    btn.textContent = 'Tour for judges · 2 min';
    cta.append(btn);
  }
  // Floating coach panel
  panel = document.createElement('aside');
  panel.id = 'judges-tour';
  panel.className = 'judges-tour';
  panel.hidden = true;
  panel.setAttribute('role', 'dialog');
  panel.setAttribute('aria-labelledby', 'judges-tour-title');
  panel.innerHTML = `
    <div class="j-head"><strong id="judges-tour-title" data-j-title></strong><span class="j-n" data-j-n></span></div>
    <p class="j-body" data-j-body></p>
    <div class="j-actions">
      <button type="button" class="ghost" data-j-close>Close</button>
      <button type="button" class="ghost" data-j-prev>Back</button>
      <button type="button" class="act" data-j-next>Next</button>
    </div>`;
  document.body.append(panel);
  // Stylesheet if not already linked
  if (![...document.styleSheets].some(s => (s.href || '').includes('extra-judges'))) {
    const link = document.createElement('link');
    link.rel = 'stylesheet';
    link.href = 'extra-judges.css';
    document.head.append(link);
  }
}

function paint() {
  const s = STEPS[step];
  panel.querySelector('[data-j-title]').textContent = s.title;
  panel.querySelector('[data-j-body]').textContent = s.body;
  panel.querySelector('[data-j-n]').textContent = `${step + 1} / ${STEPS.length}`;
  panel.querySelector('[data-j-prev]').disabled = step === 0;
  const next = panel.querySelector('[data-j-next]');
  next.textContent = step === STEPS.length - 1 ? t('tourEnd') : t('tourNext');
}

async function go(i) {
  step = Math.max(0, Math.min(STEPS.length - 1, i));
  const s = STEPS[step];
  showTab(s.tab);
  if (s.guide && doctorPromise) {
    const doctor = await doctorPromise;
    if (s.guide === 'listing') doctor?.showSample?.();
    if (s.guide === 'cover') doctor?.showCoverPicker?.();
  }
  paint();
  panel.hidden = false;
  panel.querySelector('[data-j-next]').focus();
}

function close() {
  panel.hidden = true;
  step = 0;
}

function onKey(e) {
  if (panel.hidden) return;
  if (e.key === 'Escape') { e.preventDefault(); close(); }
  if (e.key === 'ArrowRight') { e.preventDefault(); if (step < STEPS.length - 1) go(step + 1); else close(); }
  if (e.key === 'ArrowLeft') { e.preventDefault(); go(step - 1); }
}

/**
 * @param {(id: string) => void} showTabFn
 * @param {Promise<object | undefined>} doctor the Profile Doctor module when ready
 */
export function initJudgesTour(showTabFn, doctor) {
  showTab = showTabFn;
  doctorPromise = doctor;
  ensureUi();
  panel = $('#judges-tour');

  document.addEventListener('click', e => {
    if (e.target.closest('[data-judges-tour]')) {
      e.preventDefault();
      go(0);
    }
  });
  panel.querySelector('[data-j-next]').addEventListener('click', () => {
    if (step >= STEPS.length - 1) close();
    else go(step + 1);
  });
  panel.querySelector('[data-j-prev]').addEventListener('click', () => go(step - 1));
  panel.querySelector('[data-j-close]').addEventListener('click', close);
  document.addEventListener('keydown', onKey);
}
