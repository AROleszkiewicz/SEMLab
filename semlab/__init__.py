"""Installed entry points; a source checkout can also use backend/semlab.py."""

import os
from pathlib import Path
import sys


def _engine():
    here = Path(__file__).resolve().parent
    engine = here / "backend"
    if not engine.is_dir():
        engine = here.parent / "backend"
    if str(engine) not in sys.path:
        sys.path.insert(0, str(engine))
    os.environ.setdefault("SEMLAB_DATA", str(Path.home() / ".semlab"))


def open(path):
    _engine()
    if (Path(__file__).resolve().parent / "backend").is_dir():
        from .backend.semlab import Image
    else:
        from backend.semlab import Image

    return Image(path)


def launch():
    _engine()
    from launch import main

    main()


def batch():
    _engine()
    from cli import main

    return main()


def watch():
    _engine()
    from watch import main

    main()
