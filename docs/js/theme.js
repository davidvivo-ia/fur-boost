/* Applies a saved theme before the first paint. Loaded as a blocking script ahead of the style sheets, so there is no flash. */
try { const t = JSON.parse(localStorage.getItem('fb_theme')); if (t) document.documentElement.dataset.theme = t; } catch (e) {}
