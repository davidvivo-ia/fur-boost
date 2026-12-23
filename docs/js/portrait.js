/**
 * Drawn pet portraits. The demo never shows a real animal or a competition photo, so every pet gets a small
 * illustration built from its own listing: species, coat colour, and a few details picked from its name
 * (ear shape, a patch, a bib), so the same pet always looks the same.
 */

/** Coat colours of the PetFinder.my colour table: [coat, shade for ears and patches, light for muzzle and bib]. */
const COATS = {
  1: ['#4a423d', '#2f2925', '#8a7d74'],   // black
  2: ['#9a6642', '#6f452b', '#e3c3a4'],   // brown
  3: ['#dc9a45', '#b67628', '#f8e2bd'],   // golden
  4: ['#ecc76c', '#cfa243', '#fbf0cf'],   // yellow
  5: ['#f0dcbb', '#d9bd92', '#fffaf0'],   // cream
  6: ['#a3a6ad', '#7c8088', '#e6e8ec'],   // gray
  7: ['#fbf6ef', '#e3d8ca', '#ffffff'],   // white
};
const BACKDROPS = ['#ffe1cc', '#d9f0e0', '#d8e8fd', '#fde3ec', '#fff0c2', '#e6e1fb'];
const INK = '#2b2420', BLUSH = '#f4978e', NOSE_PINK = '#e8857c';

/** A small stable hash of the pet's name: the same name always gives the same details. */
function seedOf(text) {
  let h = 2166136261;
  for (const ch of String(text)) h = Math.imul(h ^ ch.charCodeAt(0), 16777619);
  return h >>> 0;
}

const eyes = (y, dx, r) => [-dx, dx].map(x =>
  `<circle cx="${60 + x}" cy="${y}" r="${r}" fill="${INK}"/><circle cx="${60 + x + r * .35}" cy="${y - r * .35}" r="${r * .33}" fill="#fff"/>`).join('');
const cheeks = y => `<circle cx="35" cy="${y}" r="6" fill="${BLUSH}" opacity=".35"/><circle cx="85" cy="${y}" r="6" fill="${BLUSH}" opacity=".35"/>`;

function dog([coat, shade, light], seed) {
  const ears = seed % 3 === 0
    ? `<path d="M34 30 L24 6 L52 22 Z" fill="${shade}"/><path d="M86 30 L96 6 L68 22 Z" fill="${shade}"/>`                        // upright
    : `<path d="M31 26 C12 26 8 52 16 70 C22 78 32 72 33 60 Z" fill="${shade}"/><path d="M89 26 C108 26 112 52 104 70 C98 78 88 72 87 60 Z" fill="${shade}"/>`;   // floppy
  const patch = seed % 4 === 1 ? `<ellipse cx="44" cy="52" rx="13" ry="14" fill="${shade}" opacity=".85"/>` : '';
  const tongue = seed % 2 ? `<path d="M55 86 h10 v6 a5 5 0 0 1 -10 0 Z" fill="${BLUSH}"/>` : '';
  return `${ears}<path d="M60 18 C86 18 94 38 94 58 C94 86 78 100 60 100 C42 100 26 86 26 58 C26 38 34 18 60 18 Z" fill="${coat}"/>${patch}
    <ellipse cx="60" cy="76" rx="20" ry="16" fill="${light}"/>${cheeks(70)}${eyes(54, 15, 4.6)}
    <path d="M52 68 h16 a3 3 0 0 1 2 5 l-7 7 a4 4 0 0 1 -6 0 l-7 -7 a3 3 0 0 1 2 -5 Z" fill="${INK}"/>
    <path d="M60 80 v5 M60 85 c-4 5 -10 4 -12 0 M60 85 c4 5 10 4 12 0" fill="none" stroke="${INK}" stroke-width="2.2" stroke-linecap="round"/>${tongue}`;
}

function cat([coat, shade, light], seed) {
  const stripes = seed % 3 === 0
    ? `<path d="M60 26 v12 M50 28 l2 10 M70 28 l-2 10" stroke="${shade}" stroke-width="4" stroke-linecap="round" fill="none"/>` : '';
  const bib = seed % 4 === 1 ? `<path d="M60 62 C74 62 82 76 78 92 C70 100 50 100 42 92 C38 76 46 62 60 62 Z" fill="${light}"/>` : `<ellipse cx="60" cy="80" rx="15" ry="11" fill="${light}"/>`;
  return `<path d="M27 46 L24 8 L52 26 Z" fill="${coat}"/><path d="M93 46 L96 8 L68 26 Z" fill="${coat}"/>
    <path d="M30 34 L29 17 L43 27 Z" fill="${NOSE_PINK}" opacity=".8"/><path d="M90 34 L91 17 L77 27 Z" fill="${NOSE_PINK}" opacity=".8"/>
    <path d="M60 22 C88 22 98 42 98 62 C98 86 80 100 60 100 C40 100 22 86 22 62 C22 42 32 22 60 22 Z" fill="${coat}"/>${stripes}${bib}${cheeks(74)}
    ${[-16, 16].map(x => `<ellipse cx="${60 + x}" cy="58" rx="5.2" ry="6.4" fill="${INK}"/><circle cx="${61.8 + x}" cy="55.5" r="1.9" fill="#fff"/>`).join('')}
    <path d="M55 72 h10 l-5 6 Z" fill="${NOSE_PINK}"/>
    <path d="M60 78 v3 M60 81 c-3 4 -8 3 -9 0 M60 81 c3 4 8 3 9 0" fill="none" stroke="${INK}" stroke-width="2" stroke-linecap="round"/>
    <path d="M40 76 l-17 -4 M40 81 l-17 3 M80 76 l17 -4 M80 81 l17 3" stroke="${INK}" stroke-width="1.4" stroke-linecap="round" opacity=".55"/>`;
}

/**
 * The portrait of a pet as an SVG string.
 * @param {{name?: string, Type: number, Color1?: number}} pet
 * @param {'round' | 'banner'} shape `round` is the small avatar, `banner` fills the top of a card
 */
export function portrait(pet, shape = 'round') {
  const seed = seedOf(pet.name || 'pet'), coat = COATS[pet.Color1] || COATS[seed % 7 + 1];
  const back = BACKDROPS[seed % BACKDROPS.length], face = (+pet.Type === 2 ? cat : dog)(coat, seed >>> 3);
  if (shape === 'banner') {
    return `<svg class="portrait banner" viewBox="0 0 240 120" aria-hidden="true">
      <rect x="-400" y="-200" width="1040" height="520" fill="${back}"/><circle cx="40" cy="20" r="34" fill="#fff" opacity=".35"/><circle cx="214" cy="104" r="46" fill="#fff" opacity=".3"/>
      <g transform="translate(60 8)">${face}</g></svg>`;
  }
  return `<svg class="portrait" viewBox="0 0 120 120" aria-hidden="true"><circle cx="60" cy="60" r="60" fill="${back}"/><g transform="translate(9 12) scale(.85)">${face}</g></svg>`;
}
