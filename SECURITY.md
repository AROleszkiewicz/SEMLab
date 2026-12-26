# Security

## Reporting a vulnerability

Please do not describe a vulnerability in a public issue. Use the "Report a vulnerability" form under the Security tab
of the repository (https://github.com/AROleszkiewicz/SEMLab/security). If the form is not offered there, open an issue
that says only that you have a security report, and a private channel will be arranged.

A useful report names the version (About dialog, or `build.json` of the browser edition), the file or the steps that
show the problem, and what an attacker gains. This is a research preview kept by one person, so an answer can take some
days.

## What the software handles

Nanoveris Studio opens files that may come from somebody else: microscope images, instrument files, drawings (DXF) and
project files (`.semlab`). A file must never be able to run code, write outside the workspace, or make the program
contact another address.

- **Desktop version.** The server listens on this computer only, unless it is started for a network on purpose, and
  then with user accounts. It sends nothing to any other address.
- **Browser edition.** There is no server. The analysis engine runs inside the browser tab, the files a visitor opens
  are not uploaded, and nothing is kept in the browser between visits. The page carries a content policy under which
  the browser refuses connections to any address other than the one the Python runtime is downloaded from; see
  [web/README.md](web/README.md) for what that policy covers and what it does not.

## Known limits

- The browser edition downloads the Python runtime (Pyodide) from a public content network, pinned to one version, with
  no integrity check on its files. Whoever controls that address controls code that runs in the page.
- Installers and packages are not signed.
- No independent security audit has been made. A review before the first publication of the browser edition found that
  a project file could make the page fetch a picture from an address of its author's choosing; that is repaired and
  covered by a test (see the changelog for 2.1.0).
