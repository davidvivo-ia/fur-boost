/** Minimal EN/MS for hero and judges tour. Stored in localStorage. */
const STR = {
  en: {
    tourBtn: 'Tour for judges · 2 min',
    heroH2: 'See which pets may wait longest. <em>Help them first.</em>',
    heroP: 'About <b id="k-base">28%</b> of listed pets still wait after 100 days. Fur Boost estimates each pet\'s chance and suggests what to try.',
    ctaDoctor: 'Check a pet listing',
    ctaSponsor: 'Sponsor a pet',
    tourClose: 'Close',
    tourPrev: 'Back',
    tourNext: 'Next',
    tourEnd: 'End tour',
  },
  ms: {
    tourBtn: 'Lawatan untuk juri · 2 min',
    heroH2: 'Lihat haiwan mana yang mungkin menunggu paling lama. <em>Bantu mereka dahulu.</em>',
    heroP: 'Kira-kira <b id="k-base">28%</b> haiwan yang disenaraikan masih menunggu selepas 100 hari. Fur Boost menganggarkan peluang setiap haiwan dan cadangkan apa yang boleh dicuba.',
    ctaDoctor: 'Semak senarai haiwan',
    ctaSponsor: 'Taja haiwan',
    tourClose: 'Tutup',
    tourPrev: 'Kembali',
    tourNext: 'Seterusnya',
    tourEnd: 'Tamat lawatan',
  },
};

let lang = localStorage.getItem('fb_lang') || 'en';

export function t(key) {
  return (STR[lang] || STR.en)[key] || STR.en[key] || key;
}

export function setLang(code) {
  lang = STR[code] ? code : 'en';
  localStorage.setItem('fb_lang', lang);
  apply();
  return lang;
}

export function getLang() { return lang; }

export function apply() {
  // Hero
  const h2 = document.querySelector('.hero h2');
  if (h2) h2.innerHTML = t('heroH2');
  const p = document.querySelector('.hero p');
  if (p && !p.classList.contains('hero-demo')) p.innerHTML = t('heroP');
  const doctorBtn = document.querySelector('[data-go="doctor"].act');
  if (doctorBtn) doctorBtn.textContent = t('ctaDoctor');
  const sponsorBtn = document.querySelector('[data-go="sponsor"].ghost');
  if (sponsorBtn && !sponsorBtn.dataset.judgesTour) sponsorBtn.textContent = t('ctaSponsor');
  // Tour button
  const tourBtn = document.querySelector('[data-judges-tour]');
  if (tourBtn) tourBtn.textContent = t('tourBtn');
  // Tour panel buttons (if present)
  const close = document.querySelector('[data-j-close]');
  if (close) close.textContent = t('tourClose');
  const prev = document.querySelector('[data-j-prev]');
  if (prev) prev.textContent = t('tourPrev');
  const next = document.querySelector('[data-j-next]');
  if (next && next.textContent !== 'End tour' && next.textContent !== 'Tamat lawatan') {
    next.textContent = t('tourNext');
  }
}

export function initLangToggle() {
  const bar = document.querySelector('.toplinks');
  if (!bar || document.getElementById('lang-toggle')) return;
  const btn = document.createElement('button');
  btn.id = 'lang-toggle';
  btn.type = 'button';
  btn.className = 'icon-btn';
  btn.textContent = lang === 'ms' ? 'EN' : 'MS';
  btn.setAttribute('aria-label', 'Switch language');
  btn.addEventListener('click', () => {
    setLang(lang === 'en' ? 'ms' : 'en');
    btn.textContent = lang === 'ms' ? 'EN' : 'MS';
  });
  bar.insertBefore(btn, bar.querySelector('#theme'));
  apply();
}
