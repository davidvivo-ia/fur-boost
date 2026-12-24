"""Shared by every browser test file: which browser to launch, where axe-core is, and the summary line.

CHROME   a Chrome/Chromium binary. When it is not set, /usr/bin/google-chrome is used if it exists,
         and otherwise the Chromium that `playwright install chromium` downloaded (as in CI).
AXE      a local axe.min.js. The accessibility checks FAIL when it is not set or not there: they are never skipped.
"""
import os
import sys

SYSTEM_CHROME = '/usr/bin/google-chrome'
AXE = os.environ.get('AXE') or None
if AXE and not os.path.isfile(AXE):
    AXE = None
AXE_MISSING = 'AXE must be the path of a local axe.min.js (npm install --no-save axe-core); it is %s' % (os.environ.get('AXE') or 'not set')


def chrome_path():
    """The binary to launch, or None for Playwright's own Chromium."""
    chosen = os.environ.get('CHROME')
    if chosen:
        return chosen
    return SYSTEM_CHROME if os.path.exists(SYSTEM_CHROME) else None


def launch_options():
    path = chrome_path()
    return {'args': ['--no-sandbox'], **({'executable_path': path} if path else {})}


def launch(playwright):
    """Starts Chromium. With the async API the result must be awaited, as chromium.launch itself."""
    return playwright.chromium.launch(**launch_options())


def finish(results):
    """Prints the summary line every file ends with ("N of M checks passed") and exits: 0 only when every check passed and there was at least one."""
    results = [bool(r) for r in results]
    print(f'\n{sum(results)} of {len(results)} checks passed')
    sys.exit(0 if results and all(results) else 1)
