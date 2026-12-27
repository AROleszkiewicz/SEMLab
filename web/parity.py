"""Compare two JUnit reports of the test suite: the desktop engine against the browser engine.

    python web/parity.py native.xml browser.xml [--out parity.md]

The desktop report comes from `cd backend && python -m pytest tests --junitxml=native.xml -o junit_family=xunit1`,
the browser report from `node web/check.mjs --out browser.xml`. Exit code 1 when a test fails or ends in an error in
the browser engine, 0 otherwise. Tests that pass on the desktop and are skipped in the browser engine are listed with
the reason for the skip, because a skip there is expected for tests that need private files, other reader libraries,
a second process or a network socket.
"""

import argparse
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


def read(path):
    """{test id: (outcome, seconds, first line of the message)} for every test case of a JUnit file."""
    out = {}
    for case in ET.parse(path).getroot().iter("testcase"):
        module = case.get("classname", "")
        if "tests." in module:  # the same test is `backend.tests.test_x` from the repository and `tests.test_x` in the browser engine
            module = module[module.index("tests.") :]
        key = f"{module}::{case.get('name', '')}"
        outcome, note = "passed", ""
        for child in case:
            if child.tag in ("failure", "error", "skipped"):
                outcome = {"failure": "failed", "error": "error", "skipped": "skipped"}[child.tag]
                note = " ".join((child.get("message") or child.text or "").split())[:200]
                break
        out[key] = (outcome, float(case.get("time") or 0), note)
    return out


def totals(run):
    count = {k: sum(1 for o, _, _ in run.values() if o == k) for k in ("passed", "failed", "error", "skipped")}
    return dict(tests=len(run), seconds=sum(t for _, t, _ in run.values()), **count)


def report(native, browser):
    a, b = totals(native), totals(browser)
    lines = ["# Test suite: desktop engine against browser engine", "", "| | Desktop | Browser |", "|---|---:|---:|"]
    for key in ("tests", "passed", "failed", "error", "skipped"):
        lines.append(f"| {key} | {a[key]} | {b[key]} |")
    lines.append(f"| time in tests, s | {a['seconds']:.0f} | {b['seconds']:.0f} |")
    both = [k for k in native if k in browser and native[k][0] == browser[k][0] == "passed"]
    slow, fast = sum(browser[k][1] for k in both), sum(native[k][1] for k in both)
    lines += [
        "",
        f"Tests that pass in both: {len(both)}. Time spent in them: {fast:.0f} s on the desktop, {slow:.0f} s in the browser engine" + (f" ({slow / fast:.1f} times as long)." if fast > 0 else "."),
    ]
    differ = sorted(k for k in native if k in browser and native[k][0] != browser[k][0])
    lines += ["", f"## Different outcome ({len(differ)})", ""]
    if differ:
        lines += ["| Test | Desktop | Browser | Message |", "|---|---|---|---|"]
        for k in differ:
            note = (browser[k][2] or native[k][2]).replace("|", "/")
            lines.append(f"| `{k}` | {native[k][0]} | {browser[k][0]} | {note} |")
    else:
        lines.append("None.")
    for title, keys in (("Only in the desktop report", sorted(set(native) - set(browser))), ("Only in the browser report", sorted(set(browser) - set(native)))):
        lines += ["", f"## {title} ({len(keys)})", ""] + ([f"- `{k}`" for k in keys] or ["None."])
    worse = [k for k in browser if browser[k][0] in ("failed", "error")]
    return "\n".join(lines) + "\n", len(worse)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("native")
    ap.add_argument("browser")
    ap.add_argument("--out")
    a = ap.parse_args()
    text, worse = report(read(a.native), read(a.browser))
    if a.out:
        Path(a.out).write_text(text, encoding="utf-8")
    print(text)
    return 1 if worse else 0


if __name__ == "__main__":
    sys.exit(main())
