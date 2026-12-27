"""Local foreground watcher. Stable input TIFFs only. No files are moved or deleted."""

import argparse
import hashlib
from pathlib import Path
import time
import cli


def scan(folder, output, recipe, previous):
    seen = {}
    for f in sorted(folder.iterdir()):
        if f.suffix.lower() not in (".tif", ".tiff") or not f.is_file() or f.is_symlink():
            continue
        st = f.stat()
        key = (st.st_size, st.st_mtime_ns)
        seen[f.name] = key
        if not key[0] or previous.get(f.name) != key:
            continue
        ident = hashlib.sha256(str((f.name, key, recipe.read_bytes())).encode()).hexdigest()[:16]
        target = output / (f.name + "." + ident + ".csv")
        if target.exists():
            continue
        try:
            status = cli.main([str(recipe), str(folder), "--only", f.name, "-o", str(target)])
            if status:
                print("Review errors in", target, flush=True)
        except SystemExit as error:
            print(f.name, error, flush=True)
    return seen


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for k in ("recipe", "folder", "output"):
        ap.add_argument(k, type=Path)
    ap.add_argument("--interval", type=float, default=10)
    args = ap.parse_args()
    cli.read_recipe(args.recipe)
    if (
        not args.folder.is_dir()
        or args.output.resolve() == args.folder.resolve()
        or not 1 <= args.interval <= 86400
    ):
        ap.error("Choose an input folder, a separate results directory and a 1–86400 second interval.")
    args.output.mkdir(parents=True, exist_ok=True)
    prev = {}
    while True:
        prev = scan(args.folder, args.output, args.recipe, prev)
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
