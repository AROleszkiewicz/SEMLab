# Browser edition

Nanoveris Studio as a static web page. Python and its numerical libraries are compiled to WebAssembly
([Pyodide](https://pyodide.org/)) and run inside the visitor's browser tab, so the page needs no server and the images a
visitor opens are not uploaded anywhere.

The analysis code is the desktop backend, unchanged. Nothing in `backend/` is rewritten for the browser.

## Build

```
python web/build.py            # writes web-dist/
python web/build.py --out DIR  # or to another folder
```

or `make web`. The folder holds only static files and can be served by any web host:

```
npx serve web-dist
```

Needs Node (for `esbuild`, already a development dependency) and a network connection on the first build, to download
four pure-Python libraries that Pyodide does not carry (`tifffile`, `python-multipart`, `ezdxf`, `reportlab`). Their
versions and SHA-256 hashes are pinned in `build.py`; a file that does not match is refused.

`build.json` in the output records the version, the hash of the engine archive and the library versions. The version
ends in eight characters of a hash over every published file, so two builds with the same version are the same build.

## What is published, and what is not

`build.py` packs a fixed list of folders (`PACKED`): the backend modules, plug-ins, vendor readers, model files, fonts
and the synthetic demo images. `backend/samples/`, `storage/`, `cache/` and the tests are never packed, and the build
stops if a path from those folders is about to be included.

A copy of the built folder is published at <https://nanoveris-studio.pplx.app>. It is put there by hand after a build,
so it can lag behind the repository: <https://nanoveris-studio.pplx.app/build.json> names the version and the engine
hash it serves, to compare with `build.json` of a local build. [VALIDATION.md](../VALIDATION.md) records the checks
run against that address.

## What the page may reach

The built page carries a content policy (`POLICY` in `build.py`, written into `index.html` and recorded in
`build.json`). The browser enforces it:

- the page and its engine may connect only to the address the Python runtime is downloaded from
  (`https://cdn.jsdelivr.net`);
- pictures may come only from memory (`blob:` and `data:` addresses);
- no form may be sent anywhere, and no frame, plug-in, font or media element may load from any address.

A fault in the page or in the engine therefore cannot send an image to another address by any of these routes, and a
file that a visitor opens cannot make the page fetch from an address of its author's choosing.

What the policy does not do. Scripts and styles are not restricted, so that the page still loads on a host that serves
it without an origin of its own. Links that a visitor clicks are not covered. The runtime's download address serves code
that runs in the page: it is pinned to one version, but its files carry no integrity check.

The engine's worker takes over the policy when it is started from memory or from an embedded address (the first, second
and fourth of the four ways the page tries). When it is started from the site's own `worker.js` (the third way), it is
governed by whatever policy the host sends with that file.

`qa/browser-edition.js` checks all of this in a real browser: a request to another address is refused in the page and
inside the worker, a picture from another address is refused, and a project file whose results name remote pictures
leaves nothing in the page that points there.

## How it works

| File | Role |
|---|---|
| `index.html`, `web.css` | Loading screen, the notice strip and the About dialog with the limits. |
| `boot.js` | Starts the engine in a web worker, shows progress, and gives the interface `window.__NV_BRIDGE__`. |
| `worker.js` | Loads Pyodide and the libraries, unpacks the engine archive, answers requests. |
| `bridge.py` | Hands each request to the FastAPI application in place: no network, no threads. |
| `../net.jsx` | The one place where the interface asks for data: the local server on the desktop, the bridge here. |
| `engine.js` (built) | The engine archive as text, because some hosts do not serve binary files to scripts. |

The interface sends the same requests as on the desktop. On the desktop they travel to `127.0.0.1`; here `boot.js`
passes them to the worker, which calls the application directly and returns status, headers and body. Images are shown
from memory (`blob:` addresses), since there is no address a picture could be loaded from.

Some hosts show a page inside a locked-down frame that refuses the usual way of starting a worker. `boot.js` therefore
tries four ways in turn and uses the first that works; `window.__NV_BRIDGE__.info.mode` names the one in use.

While the engine starts or answers a request, the worker runs a timer that does nothing, five times a second. WebKit's
Linux build sometimes failed to wake the worker after a library had been compiled, and a start then stood still for
up to several minutes; the timer wakes it. If the start reports nothing for 45 seconds, the loading card says that the
step is slow and offers to start again.

The page does not use `localStorage`, `sessionStorage` or `IndexedDB` (the build fails if it would). Nothing is kept
between visits: the workspace lives in memory and is gone when the tab is closed or reloaded.

## Limits compared with the desktop version

- One processor thread. The 554 tests that run in both engines took about twice as long in the browser engine as on
  the desktop (158 s against 72 s in one pair of runs, 181 s against 113 s in another). In a real browser, particle
  analysis of a 4096 × 4096 image took 3.7 s against 1.8 s and a 7 × 7 median 13.3 s against 5.9 s (see
  `VALIDATION.md`).
- The first start downloads about 60 MB of libraries from the Pyodide content delivery network, so the page needs a
  network connection to start, although the images never leave the computer.
- Memory is that of one browser tab: its process reached 1.7 GB while a 4096 × 4096 image was analysed. Files over
  about 100 MB belong in the desktop version.
- TIFF files compressed with JPEG, and floating-point TIFF files saved with a predictor, cannot be read: the library
  that decodes them (`imagecodecs`) does not exist for the browser. LZW, Deflate, PackBits, Zstandard and LZMA are read.
- EMD files are read in place. On the desktop a helper process reads them, so that a damaged file which makes the HDF5
  library loop ends as a refusal; in the browser such a file would stop the engine until the tab is reloaded.
- The command-line tools (`tools/`), folder runs, accounts and sharing over a network do not exist in a browser tab.

## Tests

The project's test suite runs inside the browser engine, on the files a visitor would receive:

```
npm install --no-save pyodide@314.0.8     # once; or set NV_PYODIDE to a folder that holds the package
node web/check.mjs                        # or: make web-check
node web/check.mjs --site DIR --out report.xml -- tests/test_particles.py -k area
```

The run needs about 2.5 GB of memory. Tests that need a second process or a network socket are skipped there and say
so (`needs_processes`, `needs_sockets` in `backend/tests/conftest.py`).

To compare with the desktop engine:

```
cd backend && python -m pytest tests --junitxml=../native.xml -o junit_family=xunit1 && cd ..
node web/check.mjs --out browser.xml
python web/parity.py native.xml browser.xml
```

`parity.py` lists every test whose outcome differs, with the reason for each skip, and exits with 1 if a test fails or
ends in an error in the browser engine. Skips are expected there for tests that need private files, other reader
libraries, a second process or a network socket.

The interface tests in `qa/` run against the page with a preload that waits for the engine to start:

```
URL=http://127.0.0.1:3000/index.html node -r ./web/qa-wait.cjs qa/modalities.js
URL=http://127.0.0.1:3000/index.html node -r ./web/qa-wait.cjs qa/colloids.js
```

A check in a real browser, and the same questions put to a desktop server with an empty workspace:

```
URL=http://127.0.0.1:3000/index.html NV_FILES=files NV_BIG=big.tif NV_OUT=out-browser node qa/browser-edition.js
URL=http://127.0.0.1:8000/           NV_FILES=files NV_BIG=big.tif NV_OUT=out-desktop node qa/browser-edition.js
python web/compare_runs.py out-browser out-desktop
```

`NV_FILES` is a folder of files to import one by one (TIFF variants, instrument files) and `NV_BIG` one large image
for timing; both are optional. The script records what each engine answers and creates, chooses files with the Import
button, downloads every export, opens the page at phone width, and holds one download back to see that the loading
card says so. `NV_BROWSER=firefox` or `NV_BROWSER=webkit` runs it in another browser (Chromium is the default). `compare_runs.py` exits with 1 if the two engines
disagree about any file: the answer, the catalogue entry, the picture on screen, or the pixels, description and scale
tags of the stored TIFF. A file the browser edition refuses with the words "which the browser edition cannot read" is
listed as a stated limit and is not counted as a disagreement.

`testclient.py` gives the test suite a client that needs no helper thread; it is used only by `check.mjs`.
