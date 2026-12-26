# Accessibility

The aim is WCAG 2 level AA. This file says what the automated tests check, what was run on 26 December 2026, and what is not covered. It is not a formal audit and no certificate is claimed.

## What the tests check

The tests drive a real Chrome through Playwright. The accessibility scans use axe-core and **fail when axe is missing: they are never skipped** (`tests/common.py`).

| Check | Where |
|---|---|
| axe scan, WCAG 2 A and AA rules, on each of the six tabs, in the light and the dark theme, at a desktop and a phone size | `tests/smoke.py` |
| axe scan of the checkout, the staff dialog with an error shown, the spending dialog and the Sponsor tab with the staff view on | `tests/test_sponsor_rules.py` |
| axe scan of Paw Quest with an error on show | `tests/test_quest_rules.py` |
| Tabs by keyboard: arrow keys move and wrap, Home and End go to the first and last tab | `tests/test_layout.py`, `tests/test_shell.py` |
| Dialogs by keyboard: Tab and Shift+Tab, Enter, and Escape closes without recording anything | `tests/test_sponsor_rules.py`, `tests/test_sponsor_flows.py`, `tests/smoke.py` |
| Screen-reader announcements: one live region per card, each result said once, nothing said when the page opens, and where the focus is after each action (saved list, photo picker, download, failure and Retry) | `tests/test_status.py` |
| Sliders: a short status line at most once a second instead of re-reading a whole card | `tests/test_layout.py` |
| Touch targets of at least 44 px on the saved list and the photo picker | `tests/test_status.py` |
| No sideways scroll at 320, 360, 412 and 768 px, at the default text size and with text enlarged to 130%; tables that scroll are named regions the keyboard reaches | `tests/test_layout.py`, `tests/smoke.py` |
| Placeholder text contrast of at least 4.5:1 in both themes | `tests/test_layout.py` |
| Scripts off: a line says what needs them | `tests/test_shell.py` |

Also in the markup and styles (read in the code, not separately tested here): a "Skip to content" link, `lang="en"`, every chart as an image with a text summary plus the same numbers in a table, colour always paired with a word for risk bands, and motion switched off under `prefers-reduced-motion`.

## What was run on 26 December 2026

`tests/smoke.py` was run against a local copy while other parts of the site were being changed. Its 24 axe checks (six tabs × two themes × two sizes) all passed. Other checks in that run failed for unrelated reasons (figures and one screen mid-change), so the whole suite was **not** green at that moment. The other files in the table were not rerun for this statement. Run `python tests/run_all.py http://localhost:8765/` for the current state.

## Known gaps

- **No test with a real screen reader.** The tests read live regions and focus from the page; nobody has recorded a pass with NVDA, JAWS, VoiceOver or TalkBack.
- **No testing with disabled users.**
- axe finds only what a machine can find. A clean scan is not proof of conformance.
- **English only.** There is no Malay version, though the audience is in Malaysia.
- Windows high-contrast mode (`forced-colors`) is not tested.
- Text is tested enlarged to 130% only. Zoom to 200% or 400% is not tested as such; the 320 px layout checks are the nearest thing.
- The photo picker downloads about 26 MB before its first use. On a slow connection that is a long wait, and it is announced only when it starts and when it ends.
- The model's reasons and the money figures use numbers and percentages throughout. Plain-language help is limited to the short notes beside them.
- The demo video's captions and transcript are not covered by this file.

## Report a problem

Open an issue on the repository and say which tab, which device and which assistive technology.
