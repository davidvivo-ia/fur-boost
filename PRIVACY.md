# Privacy

Fur Boost is a static page. There is no server of ours, no account, no cookie and no analytics. What you type or upload is processed on your device and is not sent anywhere.

This was checked in the code on 26 December 2026. Each claim names where to look.

## What the page can reach

The page's Content-Security-Policy (first lines of `docs/index.html`) starts from `default-src 'none'` and allows:

- scripts, styles, images and requests from this site only (`'self'`; images also from `blob:`, which is how your own photos are shown);
- `connect-src 'self'`: the page cannot send a request to any other address;
- `form-action 'none'`: no form can be submitted anywhere.

Every `fetch` in `docs/js/` asks for one of this site's own files (`model/*.json`, the photo model, the runtime). There is no `sendBeacon`, `XMLHttpRequest` or `WebSocket` in the code. `tests/test_shell.py` fails on any Content-Security-Policy violation across the six tabs.

## What stays on your device

**localStorage.** Every key starts with `fb_`. "Reset demo" removes all of them except the theme (`docs/js/reset.js`).

| Key | What it holds | Written by |
|---|---|---|
| `fb_theme` | light or dark | `main.js` |
| `fb_shelter` | the listings you saved in Profile Doctor: the form values, and what became of each animal if you record it | `shelter.js` |
| `fb_fund`, `fb_pledge`, `fb_ledger` | demo gifts, demo pledges and the demo ledger of the Sponsor tab | `sponsor.js` |
| `fb_home`, `fb_outcome`, `fb_undo` | which demo animals left the list, the outcome staff recorded, and what Undo needs | `sponsor.js` |
| `fb_clock`, `fb_staff` | the simulated days and whether the staff view is on | `sponsor.js` |
| `fb_quest`, `fb_quest_feed`, `fb_quest_done` | Paw Quest counters, the activity list and the log of actions done | `quest.js` |
| `fb_quest_contact` | the first name and contact a volunteer typed on a sign-up card | `quest.js` |
| `fb_second` | number summaries (embeddings) of the last 12 photos handed in to Second Look, to notice a repeated picture. Not the photos | `second.js` |

Payments are simulated. No card or bank detail is asked for or stored.

**Cache API.** Three stores, all holding this site's own files and nothing of yours:

- `fb-shell-<version>`: the page, its scripts, styles and model files, kept by the service worker;
- `fb-photo-model`: the photo model (about 23 MB), kept after the first photo;
- `fb-photo-runtime`: the WebAssembly runtime that runs it.

**Your photos** are read by the browser, scored in a worker (`docs/js/photo-worker.js`) and never uploaded. They are not written to storage.

## The service worker

`docs/sw.js` answers requests for this site's own files from the device after the first visit, so the app opens with no connection. It handles only `GET` requests to this site, only for the files on its list, and stores nothing from another address. It does not read what you type. A new version of the site replaces the old cache.

## When something does leave the page

Only when you choose to:

- **Copy** puts text on your clipboard.
- **Share** hands a caption and a link to the app you pick in your device's share sheet.
- **Share on WhatsApp** opens `wa.me` with the caption and a link. The link holds the animal's name (`?pet=...`). WhatsApp then sees what you send.
- **CSV export** in Profile Doctor saves a file on your device.
- The Video, Notebook and GitHub links open other sites, which have their own policies.

## Hosting

The demo is served by GitHub Pages. Like any web host, GitHub receives your IP address and the files you request. We have no access to those logs and add nothing to them.

## If this became a real product

Real gifts would be paid at a payment provider and recorded by the platform, not on this page (see [COST.md](COST.md)). That would need its own privacy notice, and this file would no longer describe it.
