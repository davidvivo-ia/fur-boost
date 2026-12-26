/**
 * A small line chart drawn as SVG at the container's real pixel width, so text stays the same size on a phone.
 * It comes with a legend, a hover read-out (crosshair and tooltip) and a table of the same numbers.
 * Series colours are CSS classes (style.css: .c-main, .c-alt, .c-ref), so light and dark themes share this code.
 */
import {esc} from './dom.js';

const observers = new WeakMap();

/**
 * @param {HTMLElement} el container; its content is replaced
 * @param {object} cfg
 * @param {{name: string, cls: string, points: number[][], dashed?: boolean, dots?: boolean}[]} cfg.series points are [x, y]
 * @param {{label: string, max: number, ticks: number[], format: (v: number) => string}} cfg.x
 * @param {{label: string, max: number, ticks: number[], format: (v: number) => string}} cfg.y
 * @param {number} [cfg.marker] x value of a vertical guide (for example the budget chosen on a slider)
 * @param {string} [cfg.markerLabel]
 * @param {number} [cfg.height] plot height in pixels
 * @param {number} [cfg.maxWidth] cap on the chart width in pixels
 * @param {boolean} [cfg.endLabels] name each line at its right end when there is room (default true)
 * @param {string} cfg.summary one sentence for screen readers
 */
export function lineChart(el, cfg) {
  const draw = () => render(el, cfg);
  observers.get(el)?.disconnect();
  let lastWidth = 0;
  const observer = new ResizeObserver(([entry]) => {
    const width = Math.round(entry.contentRect.width);
    if (width && width !== lastWidth) { lastWidth = width; draw(); }
  });
  observers.set(el, observer);
  observer.observe(el);
  draw();
}

function render(el, {series, x, y, marker, markerLabel, height = 240, maxWidth = 720, endLabels = true, summary}) {
  const width = Math.min(maxWidth, el.clientWidth || 560);
  const showEnds = endLabels && width >= 520;             // on narrow screens the legend alone names the lines
  const m = {top: 14, right: showEnds ? 176 : 14, bottom: 40, left: 46};
  const w = width - m.left - m.right, h = height - m.top - m.bottom;
  const px = v => m.left + (v / x.max) * w, py = v => m.top + h - (v / y.max) * h;
  const path = pts => pts.map(([a, b], i) => `${i ? 'L' : 'M'}${px(a).toFixed(1)} ${py(b).toFixed(1)}`).join('');

  // End labels: nudged apart when two lines finish close together.
  const ends = series.map(s => ({s, y: py(s.points.at(-1)[1])})).sort((a, b) => a.y - b.y);
  for (let i = 1; i < ends.length; i++) ends[i].y = Math.max(ends[i].y, ends[i - 1].y + 15);

  // The marker's label sits to the right of its line. Where it would leave the plot (and run into the names at the ends of the
  // lines, or off a narrow chart) it goes to the left of the line and above the plot instead, clear of the lines, which are highest there. Its width is estimated generously: 8 px a letter at 12 px.
  const flip = marker !== undefined && markerLabel && px(marker) + 6 + 8 * markerLabel.length > m.left + w;

  const svg = `<svg width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" role="img" aria-label="${esc(summary)}">
    ${y.ticks.map(t => `<line class="gridline" x1="${m.left}" x2="${m.left + w}" y1="${py(t)}" y2="${py(t)}"/><text class="tick" x="${m.left - 8}" y="${py(t) + 4}" text-anchor="end">${y.format(t)}</text>`).join('')}
    ${x.ticks.map(t => `<text class="tick" x="${px(t)}" y="${m.top + h + 18}" text-anchor="middle">${x.format(t)}</text>`).join('')}
    <line class="axis" x1="${m.left}" x2="${m.left + w}" y1="${m.top + h}" y2="${m.top + h}"/>
    <text class="tick" x="${m.left + w / 2}" y="${height - 4}" text-anchor="middle">${esc(x.label)}</text>
    ${marker === undefined ? '' : `<line class="guide" x1="${px(marker)}" x2="${px(marker)}" y1="${m.top}" y2="${m.top + h}"/>
      ${markerLabel ? `<text class="tick strong marker" x="${px(marker) + (flip ? -6 : 6)}" y="${m.top + (flip ? -2 : 10)}"${flip ? ' text-anchor="end"' : ''}>${esc(markerLabel)}</text>` : ''}`}
    ${series.map(s => `<path class="line ${s.cls}${s.dashed ? ' dashed' : ''}" d="${path(s.points)}"/>` +
      (s.dots ? s.points.map(([a, b]) => `<circle class="dot ${s.cls}" cx="${px(a)}" cy="${py(b)}" r="4"/>`).join('') : '')).join('')}
    ${showEnds ? ends.map(e => `<text class="end" x="${m.left + w + 8}" y="${e.y + 4}">${esc(e.s.name)}</text>`).join('') : ''}
    <g class="hover" hidden><line class="cross" y1="${m.top}" y2="${m.top + h}"/>${series.map(s => `<circle class="dot ${s.cls}" r="5"/>`).join('')}</g>
    <rect class="hit" x="${m.left}" y="${m.top}" width="${w}" height="${h}" fill="transparent"/>
  </svg>`;

  const legend = `<div class="legend">${series.map(s => `<span><i class="${s.cls}${s.dashed ? ' dashed' : ''}"></i>${esc(s.name)}</span>`).join('')}</div>`;
  const xs = series[0].points.map(p => p[0]);
  const valueAt = (s, i) => s.points.find(p => p[0] === xs[i])?.[1];
  const table = `<details><summary>Ver los números en una tabla</summary><div class="scroll" tabindex="0" role="region" aria-label="${esc(y.label)}, según ${esc(x.label[0].toLowerCase() + x.label.slice(1))}, tabla"><table><caption class="sr">${esc(y.label)}, según ${esc(x.label[0].toLowerCase() + x.label.slice(1))}</caption>
    <tr><th scope="col">${esc(x.label)}</th>${series.map(s => `<th scope="col" class="num">${esc(s.name)}</th>`).join('')}</tr>
    ${xs.map((v, i) => `<tr><td>${x.format(v)}</td>${series.map(s => `<td class="num">${valueAt(s, i) === undefined ? '' : y.format(valueAt(s, i))}</td>`).join('')}</tr>`).join('')}
  </table></div></details>`;
  el.innerHTML = `<div class="chart"><div class="chart-head"><span class="eyebrow">${esc(y.label)}</span>${legend}</div>
    <div class="plot">${svg}<div class="tip" hidden></div></div>${table}</div>`;

  // Hover: snap to the nearest x, show a crosshair, a dot on each line and one tooltip with every value.
  const hit = el.querySelector('.hit'), hover = el.querySelector('.hover'), tip = el.querySelector('.tip');
  const dots = [...hover.querySelectorAll('circle')], cross = hover.querySelector('.cross');
  const show = e => {
    const box = hit.getBoundingClientRect();
    const target = ((e.clientX - box.left) / box.width) * x.max;
    const i = xs.reduce((best, v, j) => (Math.abs(v - target) < Math.abs(xs[best] - target) ? j : best), 0);
    cross.setAttribute('x1', px(xs[i])); cross.setAttribute('x2', px(xs[i]));
    series.forEach((s, k) => {
      const v = valueAt(s, i);
      dots[k].toggleAttribute('hidden', v === undefined);
      if (v !== undefined) { dots[k].setAttribute('cx', px(xs[i])); dots[k].setAttribute('cy', py(v)); }
    });
    tip.innerHTML = `<b>${esc(x.label)}: ${x.format(xs[i])}</b>` + series.filter(s => valueAt(s, i) !== undefined)
      .map(s => `<span><i class="${s.cls}"></i>${esc(s.name)}<b>${y.format(valueAt(s, i))}</b></span>`).join('');
    hover.removeAttribute('hidden'); tip.removeAttribute('hidden');
    const left = px(xs[i]) > width / 2 ? px(xs[i]) - tip.offsetWidth - 12 : px(xs[i]) + 12;
    tip.style.left = `${Math.max(0, left)}px`; tip.style.top = `${m.top}px`;
  };
  const hide = () => { hover.setAttribute('hidden', ''); tip.setAttribute('hidden', ''); };
  hit.addEventListener('pointermove', show);
  hit.addEventListener('pointerdown', show);
  hit.addEventListener('pointerleave', hide);
}
