import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
SAMPLES = BACKEND / 'samples'
FIXTURES = Path(__file__).resolve().parent / 'fixtures'

# The same tests also run inside the engine of the browser edition (node web/check.mjs). A browser tab can start no second
# process and open no network socket, so the few tests that need one are skipped there, with the reason in the report.
BROWSER = sys.platform == 'emscripten'
needs_processes = pytest.mark.skipif(BROWSER, reason='needs a second process, which a browser tab cannot start')
needs_sockets = pytest.mark.skipif(BROWSER, reason='needs a network socket, which the browser engine does not have')


def fixture(name):
    """Bytes of a fixture file."""
    return (FIXTURES / name).read_bytes()


def sidecar_text(stem):
    for ext in ('.txt', '.hdr'):
        p = FIXTURES / (stem + ext)
        if p.exists():
            return p.read_text()
    return None


DEMO = BACKEND / 'demo'


def private(name):
    """Bytes of one of the author's unpublished sample images; the test is skipped where they are not present."""
    p = SAMPLES / name
    if not p.exists():
        pytest.skip(f'{name} is a private sample and not in the repository')
    return p.read_bytes()


@pytest.fixture(autouse=True)
def _demo_workspace(monkeypatch):
    """API tests always start from the published demo images, whatever is in samples/."""
    import server
    monkeypatch.setattr(server, 'sample_dir', lambda: DEMO)
