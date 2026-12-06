import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))
SAMPLES = BACKEND / 'samples'
FIXTURES = Path(__file__).resolve().parent / 'fixtures'


def fixture(name):
    """Bytes of a fixture file."""
    return (FIXTURES / name).read_bytes()


def sidecar_text(stem):
    for ext in ('.txt', '.hdr'):
        p = FIXTURES / (stem + ext)
        if p.exists():
            return p.read_text()
    return None
