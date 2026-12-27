# Sharing SEMLab

Four ways to share, from simplest to most central.

## 1. Send a result: `.semlab` project file
Results > Export > **Save whole project** writes one `.semlab` file. It holds the original images (byte for byte), every measurement layer, calibrations, folders, tags and notes. A colleague imports it with **Import files** and sees exactly what you saw. PDF and CSV exports are for people who do not run SEMLab.

## 2. Give a colleague their own copy (Windows, no installation)
Send `SEMLab-<version>-windows.zip` (about 170 MB), or a link to it on the [GitHub releases page](https://github.com/AROleszkiewicz/SEMLab/releases). It contains its own Python, so nothing needs installing and no admin rights are needed.
1. Unzip it anywhere (not inside the zip viewer).
2. Double-click **SEMLab.bat**. The browser opens SEMLab at `http://127.0.0.1:8000`.
3. Leave the window open. If necessary, copy the address it prints. Make a shortcut to the batch file for everyday use.

Build it with `python tools/build_windows.py --version 2.0-beta` (needs internet access to nuget.org and PyPI; runs on any OS). On pull requests, the portable-windows job tests the extracted app and offers the ZIP as a temporary build artifact, not a published release.

## Installed Windows desktop beta

Download SEMLab-Setup from a passing GitHub Actions job, extract it, and run SEMLab-Setup.exe. Follow your institution's unsigned software policy. The installer creates Start menu and desktop shortcuts. Windows controls the default TIFF handler. Use Open with → SEMLab and choose Always if desired. Ctrl+O also opens files.

The installed application uses a separate per-user folder under %APPDATA% (Help → About shows the exact path). The portable browser workspace is not automatically moved. Save a .semlab project in the old copy, then import it into the new one. Keep your original datasets and project backups. Export unsaved measurements before quitting.

Help → Check for updates queries GitHub. Startup checks are opt-in, off by default. A compatible stable GitHub release needs an installer and electron-builder update metadata (latest.yml) from the same build. The app asks before downloading and before restarting to install. CI never publishes a release. An update from a real signed release still requires a staging test.

## 3. macOS, Linux, or Windows with Python installed
Clone or download the source from https://github.com/AROleszkiewicz/SEMLab (or unzip a source zip) and open `SEMLab.command` (macOS), run `sh start-semlab.sh` (Linux), or open `start-semlab.bat` (Windows). The first start creates `.venv` and installs the requirements (Python 3.11 or newer). Keep the folder intact.

## 4. One lab server for everyone
Run SEMLab on one computer and let colleagues open it in their browser.

    Windows package:  SEMLab-share.bat (asks for the accounts)
    Source:           set SEMLAB_USERS=aurelia:secret1,sam:secret2   (macOS/Linux: export SEMLAB_USERS=...)
                      start-semlab.bat --share                       (./start-semlab.sh --share)

- Everyone signs in with their name and password (HTTP Basic). **Each account has a private workspace**: imports, folders, measurements and Trash are not visible to other accounts. Built-in samples are shared read-only.
- SEMLab refuses to listen on the network without accounts.
- The address to give colleagues is printed in the window (for example `http://192.168.1.20:8000`). Allow Python through the firewall on private networks when Windows asks.
- Traffic is not encrypted (no HTTPS). Use it on a trusted lab or university network, or put it behind an HTTPS reverse proxy (Caddy, nginx, IIS) if it must be reachable from outside.
- Back up `backend/storage` (`app\backend\storage` in the Windows package): it holds every workspace.

## A link that needs no installation: the browser edition
`make web` writes `web-dist/`, a folder of static files that any web host can serve (a university web space, GitHub Pages, a static site service). Whoever opens the address gets the whole program in the browser tab: the analysis engine runs there, so the images a visitor opens stay on their computer and the host only ever serves the program itself.

Good for a first look, teaching and a quick measurement on a computer where nothing may be installed. Not a replacement for the desktop version: the first start downloads about 60 MB, analyses use one processor thread, nothing is kept after the tab is closed, and folder runs, accounts and JPEG-compressed TIFF files are not available. Details and tests: [web/README.md](web/README.md).

A hosted copy runs at [nanoveris-studio.pplx.app](https://nanoveris-studio.pplx.app). Send that address to a colleague who wants a first look: nothing is installed, no account is needed, and the images they open are not uploaded. The copy is updated by hand and can lag behind the repository; `build.json` on the site names the build it serves.

## Hosting on the internet
Possible with any service that runs a Python web app (a university VM, a small cloud VM), using option 4 plus an HTTPS reverse proxy. Uploaded images then live on that server, so check your institute's data policy first.
