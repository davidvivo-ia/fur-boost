/**
 * Icon set, drawn on a 24 x 24 grid. Line icons are from Feather (MIT licence, feathericons.com);
 * the paw, dog and cat are drawn for Fur Boost. Using our own SVG keeps them identical on every device.
 */
const line = body => `<g fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">${body}</g>`;

export const ICONS = {
  home: line('<path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><path d="M9 22V12h6v10"/>'),
  heart: line('<path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/>'),
  chart: line('<path d="M18 20V10M12 20V4M6 20v-6"/>'),
  share: line('<circle cx="18" cy="5" r="3"/><circle cx="6" cy="12" r="3"/><circle cx="18" cy="19" r="3"/><path d="M8.59 13.51l6.83 3.98M15.41 6.51l-6.82 3.98"/>'),
  camera: line('<path d="M23 19a2 2 0 0 1-2 2H3a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4l2-3h6l2 3h4a2 2 0 0 1 2 2z"/><circle cx="12" cy="13" r="4"/>'),
  edit: line('<path d="M12 20h9"/><path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L7 19l-4 1 1-4L16.5 3.5z"/>'),
  database: line('<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M21 12c0 1.66-4 3-9 3s-9-1.34-9-3"/><path d="M3 5v14c0 1.66 4 3 9 3s9-1.34 9-3V5"/>'),
  model: line('<circle cx="18" cy="18" r="3"/><circle cx="6" cy="6" r="3"/><path d="M6 21V9a9 9 0 0 0 9 9"/>'),
  laptop: line('<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8M12 17v4"/>'),
  search: line('<circle cx="11" cy="11" r="8"/><path d="M21 21l-4.35-4.35"/>'),
  lock: line('<rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>'),
  star: '<path fill="currentColor" d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01z"/>',
  alert: line('<path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><path d="M12 9v4M12 17h.01"/>'),
  copy: line('<rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/>'),
  check: line('<path d="M20 6L9 17l-5-5"/>'),
  stop: line('<circle cx="12" cy="12" r="10"/><path d="M4.93 4.93l14.14 14.14"/>'),
  sun: line('<circle cx="12" cy="12" r="5"/><path d="M12 1v2M12 21v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M1 12h2M21 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42"/>'),
  moon: line('<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>'),
  paw: '<g fill="currentColor"><ellipse cx="6" cy="10" rx="2.1" ry="2.8"/><ellipse cx="12" cy="7" rx="2.1" ry="2.8"/><ellipse cx="18" cy="10" rx="2.1" ry="2.8"/><path d="M12 12.5c-3.2 0-5.8 2.8-5.8 5.3 0 1.7 1.3 2.6 2.8 2.6 1.2 0 1.9-.5 3-.5s1.8.5 3 .5c1.5 0 2.8-.9 2.8-2.6 0-2.5-2.6-5.3-5.8-5.3z"/></g>',
  dog: '<g fill="currentColor"><path d="M7.5 5h9c1.9 0 3.5 1.6 3.5 3.5v3.5a8 8 0 0 1-16 0V8.5C4 6.6 5.6 5 7.5 5z" opacity=".28"/><path d="M5.2 4.2C3 4.2 1.5 6.2 1.5 9.2c0 2.7 1 4.8 2.7 4.8 1.2 0 1.8-1 1.8-2.5V5c0-.5-.3-.8-.8-.8zM18.8 4.2c2.2 0 3.7 2 3.7 5 0 2.7-1 4.8-2.7 4.8-1.2 0-1.8-1-1.8-2.5V5c0-.5.3-.8.8-.8z"/><circle cx="9" cy="10.5" r="1.2"/><circle cx="15" cy="10.5" r="1.2"/><path d="M10.2 13.8h3.6c.4 0 .6.4.4.7l-1.6 1.9a.8.8 0 0 1-1.2 0l-1.6-1.9c-.2-.3 0-.7.4-.7z"/></g>',
  cat: '<g fill="currentColor"><path d="M4 3.5l4.3 3.3a8.5 8.5 0 0 1 7.4 0L20 3.5V13a8 8 0 0 1-16 0z" opacity=".28"/><path d="M4 3.5l4.3 3.3L4 9.5zM20 3.5l-4.3 3.3L20 9.5z"/><ellipse cx="9" cy="12" rx="1.1" ry="1.5"/><ellipse cx="15" cy="12" rx="1.1" ry="1.5"/><path d="M11 15h2l-1 1.3z"/></g>',
};
