"""Runs the whole suite against a site that is already being served, and prints one line per file and a grand total.

    python -m http.server 8765 -d docs &
    python tests/run_all.py http://localhost:8765/          (add -v to see every check as it runs)

Starts no server. First the unit tests of the scorer (node --test, no browser), then every browser file in sequence:
smoke.py, then tests/test_*.py. Each browser file ends with "N of M checks passed"; a file that ends without that line
(a crash, a timeout) counts as failed. Exits non-zero when any check or any file failed.

Environment, passed on to every file (see tests/common.py):
  CHROME   the browser binary; default /usr/bin/google-chrome, else Playwright's own Chromium
  AXE      axe.min.js for the accessibility scans; default node_modules/axe-core/axe.min.js of the repository.
           Without it the scans FAIL: they are never skipped.
"""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

TESTS = Path(__file__).resolve().parent
ROOT = TESTS.parent
TIMEOUT = 900   # seconds for one file
SUMMARY = re.compile(r'^(\d+) of (\d+) checks passed\s*$', re.M)


def environment():
    env = dict(os.environ, PYTHONUNBUFFERED='1')
    for name in ('NO_PROXY', 'no_proxy'):   # the site is local: never through a proxy
        hosts = [h for h in env.get(name, '').split(',') if h]
        env[name] = ','.join(hosts + [h for h in ('localhost', '127.0.0.1') if h not in hosts])
    local_axe = ROOT / 'node_modules' / 'axe-core' / 'axe.min.js'
    if env.get('AXE'):
        env['AXE'] = str(Path(env['AXE']).resolve())   # the files run with the repository as working directory
    elif local_axe.is_file():
        env['AXE'] = str(local_axe)
    return env


def run(command, env, verbose):
    """Runs one file. Returns (output, exit code, seconds); the exit code is None after a timeout."""
    start = time.time()
    process = subprocess.Popen(command, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace')
    try:
        if verbose:
            lines = []
            for line in process.stdout:
                lines.append(line)
                print('    ' + line, end='', flush=True)
            process.wait(timeout=TIMEOUT)
            output = ''.join(lines)
        else:
            output, _ = process.communicate(timeout=TIMEOUT)
        code = process.returncode
    except subprocess.TimeoutExpired:
        process.kill()
        output, code = (process.communicate()[0] or '') + f'\nTIMEOUT after {TIMEOUT} s\n', None
    return output, code, time.time() - start


def node_counts(output):
    """(passed, total) from the summary of `node --test`, or None when there is none."""
    found = {key: int(value) for key, value in re.findall(r'^\D{0,2}(tests|pass) (\d+)\s*$', output, re.M)}
    return (found['pass'], found['tests']) if {'tests', 'pass'} <= found.keys() else None


def python_counts(output):
    found = SUMMARY.findall(output)
    return (int(found[-1][0]), int(found[-1][1])) if found else None


def main():
    args = [a for a in sys.argv[1:] if a not in ('-v', '--verbose')]
    verbose = len(args) < len(sys.argv) - 1
    if len(args) != 1:
        sys.exit('usage: python tests/run_all.py [-v] BASE_URL     for example http://localhost:8765/')
    url = args[0] if args[0].endswith('/') else args[0] + '/'
    env = environment()
    units = sorted(TESTS.glob('*.test.mjs'))
    browser_files = [TESTS / 'smoke.py'] + sorted(TESTS.glob('test_*.py'))
    jobs = [(f'node --test ({", ".join(f.name for f in units)})', ['node', '--test', *map(str, units)], node_counts)]
    jobs += [(f.name, [sys.executable, str(f), url], python_counts) for f in browser_files]

    width = max(len(name) for name, _, _ in jobs)
    grand_passed = grand_total = 0
    broken = []
    began = time.time()
    for name, command, counts_of in jobs:
        if verbose:
            print(f'--- {name}', flush=True)
        output, code, seconds = run(command, env, verbose)
        counts = counts_of(output)
        passed, total = counts or (0, 0)
        ok = code == 0 and counts is not None and passed == total and total > 0
        grand_passed += passed
        grand_total += total
        note = '' if ok else '  FAILED' if counts else ('  TIMED OUT' if code is None else f'  CRASHED (exit {code}, no summary line)')
        print(f'{name:<{width}}  {passed}/{total}  {seconds:.0f} s{note}', flush=True)
        if not ok:
            broken.append(name)
            if not verbose:   # what failed, and the end of the output when the file did not finish
                wrong = [line for line in output.splitlines() if re.match(r'\s*(FAIL|not ok)\b', line)]
                for line in wrong or output.splitlines()[-25:]:
                    print('    ' + line[:600])
    print(f'\nTOTAL  {grand_passed}/{grand_total} checks passed in {len(jobs)} files, {time.time() - began:.0f} s'
          + (f'; FAILED: {", ".join(broken)}' if broken else ''))
    sys.exit(1 if broken else 0)


if __name__ == '__main__':
    main()
