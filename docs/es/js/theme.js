/* Applies a saved theme before the first paint. Loaded as a blocking script ahead of the style sheets, so there is no flash. */
try { const t = JSON.parse(localStorage.getItem('fb_theme')); if (t) document.documentElement.dataset.theme = t; } catch (e) {}

/* The filled part of a slider. WebKit has no ::range-progress, so each slider's position goes into --fill (style.css
   paints the rail up to it). Run for every slider when the page is built or redrawn, and for one when it moves. */
{
  const fill = slider => { const min = +slider.min || 0, max = slider.max === '' ? 100 : +slider.max; slider.style.setProperty('--fill', `${(slider.value - min) / (max - min || 1) * 100}%`); };
  const fillAll = () => document.querySelectorAll('input[type=range]').forEach(fill);
  addEventListener('input', event => { if (event.target.type === 'range') fill(event.target); }, true);
  addEventListener('DOMContentLoaded', () => { fillAll(); new MutationObserver(fillAll).observe(document.body, {childList: true, subtree: true}); });
}
