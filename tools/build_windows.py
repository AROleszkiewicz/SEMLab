"""Build the no-install Windows package: SEMLab-<version>-windows.zip.

Contents: python/ (CPython for Windows x64 from the official NuGet 'python' package, with SEMLab's
requirements unpacked into Lib/site-packages), app/ (backend + dist), SEMLab.bat, SEMLab-share.bat, README-FIRST.txt.
Runs on any OS with network access to nuget.org and PyPI:

    python tools/build_windows.py --version 1.2 --out /path/to/dir
"""
import argparse
import io
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PYVER = '3.13.17'
APP_SKIP = {'samples', 'cache', 'storage', '__pycache__', '.pytest_cache', '.ruff_cache', 'tests'}

BAT = r"""@echo off
rem Start SEMLab on this computer. Close this window to stop it.
title SEMLab
cd /d "%~dp0app\backend"
"%~dp0python\python.exe" launch.py %*
if errorlevel 1 pause
"""
SHARE = r"""@echo off
rem Start SEMLab as a lab server for colleagues on the same network.
rem Each person signs in with a name and password and gets a private workspace.
title SEMLab server
cd /d "%~dp0app\backend"
if "%SEMLAB_USERS%"=="" (
  echo Enter accounts as name:password pairs separated by commas, e.g. aurelia:secret1,sam:secret2
  set /p SEMLAB_USERS=Accounts: 
)
"%~dp0python\python.exe" launch.py --share %*
pause
"""
README = """SEMLab {version} for Windows (64-bit) - no installation needed

1. Unzip this folder anywhere (for example Documents\\SEMLab). Do not run it from inside the zip.
2. Double-click SEMLab.bat. Your browser opens SEMLab at http://127.0.0.1:8000
   (the next free port if 8000 is busy). Keep the black window open while you work; close it to stop SEMLab.
3. If the browser does not open, copy the local address from the SEMLab window.
   For future launches, make a desktop shortcut to SEMLab.bat. Do not move the batch file on its own.

Share with colleagues on the same network: double-click SEMLab-share.bat, enter accounts as
name:password pairs (e.g. aurelia:secret1,sam:secret2), and give each person the address it prints.
Windows Firewall will ask once whether to allow Python on private networks: allow it.
Each person has a private workspace. Use it only on a trusted network (no HTTPS).

Your imported files, folders and measurements are stored in app\\backend\\storage.
To upgrade, unzip the new version and copy that storage folder into it.
Your original files are never changed: SEMLab works on copies.
"""


def fetch(url):
    with urllib.request.urlopen(url, timeout=300) as r:
        return r.read()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--version', required=True)
    ap.add_argument('--out', default=str(ROOT.parent))
    ap.add_argument('--python', default=PYVER)
    a = ap.parse_args()
    name = f'SEMLab-{a.version}-windows'
    with tempfile.TemporaryDirectory() as tmp:
        dst = Path(tmp) / name
        py = dst / 'python'
        print('Python', a.python, 'from nuget.org')
        with zipfile.ZipFile(io.BytesIO(fetch(f'https://api.nuget.org/v3-flatcontainer/python/{a.python}/python.{a.python}.nupkg'))) as z:
            for i in z.infolist():
                if i.filename.startswith('tools/') and not i.is_dir():
                    t = py / i.filename[len('tools/'):]
                    t.parent.mkdir(parents=True, exist_ok=True)
                    t.write_bytes(z.read(i))
        if not (py / 'python.exe').exists():
            sys.exit('python.exe missing from the NuGet package')
        site = py / 'Lib' / 'site-packages'
        site.mkdir(parents=True, exist_ok=True)
        wheels = Path(tmp) / 'wheels'
        tag = a.python.rsplit('.', 1)[0]
        subprocess.run([sys.executable, '-m', 'pip', 'download', '-q', '--only-binary=:all:', '--platform', 'win_amd64',
                        '--python-version', tag, '--implementation', 'cp', '-d', str(wheels), '-r', str(ROOT / 'backend' / 'requirements.txt')], check=True)
        for w in sorted(wheels.glob('*.whl')):
            with zipfile.ZipFile(w) as z:
                for i in z.infolist():
                    if i.is_dir():
                        continue
                    parts = i.filename.split('/')
                    if parts[0].endswith('.data'):          # wheel data: purelib/platlib go into site-packages
                        if len(parts) > 2 and parts[1] in ('purelib', 'platlib'):
                            t = site.joinpath(*parts[2:])
                        else:
                            continue
                    else:
                        t = site / i.filename
                    t.parent.mkdir(parents=True, exist_ok=True)
                    t.write_bytes(z.read(i))
            print('  +', w.name)
        # OpenCV needs the MSVC C++ runtime (msvcp140.dll), which not every PC has; numpy ships a copy: put it beside python.exe.
        if not (py / 'msvcp140.dll').exists():
            cand = sorted(site.glob('*.libs/msvcp140-*.dll'))
            if cand:
                shutil.copy(cand[0], py / 'msvcp140.dll')
                print('  + msvcp140.dll (from', cand[0].parent.name + ')')
        app = dst / 'app'
        for part in ('backend', 'dist'):
            shutil.copytree(ROOT / part, app / part, ignore=lambda d, names: [n for n in names if n in APP_SKIP or n.endswith('.pyc')])
        for f in ('README.md', 'USER_GUIDE.md', 'SHARING.md', 'CHANGELOG.md', 'PLUGINS.md', 'VALIDATION.md', 'MICROSCOPY_MODES.md', 'LICENSE'):
            if (ROOT / f).exists():
                shutil.copy(ROOT / f, app / f)
        (dst / 'SEMLab.bat').write_bytes(BAT.replace('\n', '\r\n').encode())
        (dst / 'SEMLab-share.bat').write_bytes(SHARE.replace('\n', '\r\n').encode())
        (dst / 'README-FIRST.txt').write_bytes(README.format(version=a.version).replace('\n', '\r\n').encode())
        out = Path(a.out) / (name + '.zip')
        with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for f in sorted(dst.rglob('*')):
                if f.is_file():
                    z.write(f, f.relative_to(dst.parent))
        print(out, round(out.stat().st_size / 1e6, 1), 'MB')


if __name__ == '__main__':
    main()
