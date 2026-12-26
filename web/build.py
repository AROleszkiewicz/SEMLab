"""Build the browser edition of Nanoveris Studio into web-dist/ (static files, no server).

    python web/build.py [--out web-dist]

The engine is this repository's backend, unchanged. It is packed into one archive together with four pure-Python
libraries that the browser Python distribution (Pyodide) does not carry. Only listed folders are packed, so the
owner's private samples, the workspace storage, caches and tests can never end up in a published page.

The interface is the normal one, bundled with settings kept in memory instead of browser storage. See web/README.md.
"""

import argparse
import base64
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
PYODIDE = "https://cdn.jsdelivr.net/pyodide/v314.0.8/full/"

# Pure-Python wheels added to the engine archive: version, file name, sha256 (checked after download).
WHEELS = {
    "tifffile": ("2026.12.12", "tifffile-2026.12.12-py3-none-any.whl", "3330e1fcafb4ac7f00f0519195fde10943bd2f35615b6ef3985a79e6ddbb5fb2"),
    "python-multipart": ("0.0.37", "python_multipart-0.0.37-py3-none-any.whl", "d5b93904aa435d764f9fe8136daf870671aeaba51655be8c1112131bfe8369cd"),
    "ezdxf": ("1.4.5", "ezdxf-1.4.5-py3-none-any.whl", "70a79ec7d40990f60453e3c87ffe9f668907ee061cf6f4c0a3794d032ec2b40e"),
    "reportlab": ("5.2.0", "reportlab-5.2.0-py3-none-any.whl", "f4a845887546f3df3fe67b5efc48742daa3bf5540a756921e1e3253f0cd70629"),
}

# What the engine archive may contain, relative to backend/. Anything else is left out.
PACKED = ["*.py", "plugins/*.py", "vendors/*.py", "models/*.json", "fonts/*", "demo/*"]
NEVER = ("samples", "storage", "cache", "tests", "__pycache__")
CHUNK = 3 * 1024 * 1024  # bytes of archive per text piece in engine.js
# What the hosted page may reach, enforced by the browser. Scripts and styles are not restricted, so that the page still loads on a
# host that serves it without an origin of its own; what is restricted is every way of fetching from or sending to another address.
RUNTIME_ORIGIN = "https://" + PYODIDE.split("/")[2]
POLICY = (
    f"connect-src {RUNTIME_ORIGIN} blob: data:; img-src blob: data:; font-src 'none'; media-src 'none'; object-src 'none'; "
    "frame-src 'none'; form-action 'none'; base-uri 'none'"
)
STORAGE_WORDS = ("local" + "Storage", "session" + "Storage", "indexed" + "DB")  # the hosted page must not use browser storage


def wheel(name):
    """Path of a pinned wheel in web/.cache, downloaded from PyPI on first use and checked against its hash."""
    version, filename, digest = WHEELS[name]
    path = WEB / ".cache" / filename
    if not path.exists():
        path.parent.mkdir(exist_ok=True)
        with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=60) as r:
            listed = json.load(r)["urls"]
        url = next(u["url"] for u in listed if u["filename"] == filename)
        with urllib.request.urlopen(url, timeout=120) as r:
            path.write_bytes(r.read())
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        path.unlink()
        raise SystemExit(f"{filename}: the downloaded file does not match its recorded hash.")
    return path


def engine_files():
    """(name in the archive, path) for every file of the engine, in a fixed order."""
    out = []
    for pattern in PACKED:
        for p in sorted((ROOT / "backend").glob(pattern)):
            rel = p.relative_to(ROOT / "backend")
            if p.is_file() and not p.name.startswith(".") and not any(part in NEVER for part in rel.parts):
                out.append(("backend/" + rel.as_posix(), p))
    out.append(("bridge.py", WEB / "bridge.py"))
    out += [("wheels/" + wheel(n).name, wheel(n)) for n in sorted(WHEELS)]
    names = [n for n, _ in out]
    if any(part in NEVER for n in names for part in n.split("/")):
        raise SystemExit("A private or test folder was about to be packed.")
    return out


def engine_archive():
    """The archive as bytes; identical inputs give identical bytes (fixed dates and order)."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, path in engine_files():
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o644 << 16
            stored = name.endswith(".whl")  # wheels are already compressed
            z.writestr(info, path.read_bytes(), zipfile.ZIP_STORED if stored else zipfile.ZIP_DEFLATED)
    return buf.getvalue()


def bundle(out):
    """The interface, with its two small settings kept in page memory instead of browser storage."""
    cmd = ["npx", "esbuild", "live.jsx", "--bundle", "--minify", "--define:" + STORAGE_WORDS[0] + "=__nvMemory", f"--outfile={out / 'app.js'}", "--log-level=warning"]
    subprocess.run(cmd, cwd=ROOT, check=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=str(ROOT / "web-dist"))
    a = ap.parse_args()
    out = Path(a.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    for old in out.iterdir():  # empty the folder but keep it, so a preview server pointed at it keeps working
        shutil.rmtree(old) if old.is_dir() else old.unlink()

    archive = engine_archive()
    bundle(out)
    for name in ("style.css", "live.css"):
        shutil.copyfile(ROOT / "dist" / name, out / name)
    shutil.copyfile(WEB / "web.css", out / "web.css")

    app_version = re.search(r"version='([^']+)'", (ROOT / "backend" / "server.py").read_text(encoding="utf-8")).group(1)
    worker = (WEB / "worker.js").read_text(encoding="utf-8").replace("__PYODIDE_URL__", PYODIDE)
    stamp = hashlib.sha256()
    for part in (archive, (out / "app.js").read_bytes(), (out / "live.css").read_bytes(), (out / "style.css").read_bytes(), (out / "web.css").read_bytes(), worker.encode(), (WEB / "boot.js").read_bytes(), (WEB / "index.html").read_bytes()):
        stamp.update(hashlib.sha256(part).digest())
    version = f"{app_version}.{stamp.hexdigest()[:8]}"

    pieces = [base64.b64encode(archive[i : i + CHUNK]).decode() for i in range(0, len(archive), CHUNK)]
    (out / "engine.js").write_text("window.__NV_ENGINE__=" + json.dumps(pieces) + ";\n", encoding="utf-8")
    (out / "worker.js").write_text(worker, encoding="utf-8")
    boot = (WEB / "boot.js").read_text(encoding="utf-8").replace("__WORKER_SOURCE__", json.dumps(worker)).replace("__VERSION__", version)
    (out / "boot.js").write_text(boot, encoding="utf-8")
    page = (WEB / "index.html").read_text(encoding="utf-8")
    if page.count("__POLICY__") != 1:
        raise SystemExit("index.html must carry the content policy exactly once.")
    (out / "index.html").write_text(page.replace("__VERSION__", version).replace("__POLICY__", POLICY), encoding="utf-8")
    manifest = dict(
        product="Nanoveris Studio, browser edition",
        version=version,
        engine_sha256=hashlib.sha256(archive).hexdigest(),
        engine_files=len(engine_files()),
        pyodide=PYODIDE,
        policy=POLICY,
        wheels={n: v[0] for n, v in WHEELS.items()},
    )
    (out / "build.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")

    for p in out.iterdir():
        text = p.read_text(encoding="utf-8", errors="ignore")
        if p.name != "engine.js" and any(w in text for w in STORAGE_WORDS):
            raise SystemExit(f"{p.name} uses browser storage, which the hosted page may not.")
    total = sum(p.stat().st_size for p in out.iterdir())
    print(f"browser edition {version}: {len(engine_files())} engine files, archive {len(archive) / 1e6:.1f} MB, site {total / 1e6:.1f} MB in {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
