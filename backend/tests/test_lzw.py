"""LZW-compressed TIFF files are read without the imagecodecs package (as in the browser edition), with the same pixels.

The fixtures in fixtures/lzw/ were written once with imagecodecs, from backend/: PYTHONPATH=. python tests/test_lzw.py
"""
import importlib.util
import io
import sys
from pathlib import Path

import numpy as np
import pytest
import tifffile

import lzw
from test_workspace import client, entry, upload  # noqa: F401

FOLDER = Path(__file__).parent / 'fixtures' / 'lzw'
JPEG = 'u8_jpeg.tif'                                              # not LZW: a compression that stays unreadable without imagecodecs
H, W = 96, 128


def pattern(kind):
    """Smooth on the left (long repeats), hash noise on the right (a full code table and resets); no random generator."""
    y, x = np.mgrid[0:H, 0:W].astype(np.uint64)
    noise = ((x * np.uint64(2654435761) + y * np.uint64(40503) + x * y * np.uint64(97)) >> np.uint64(7)) & np.uint64(0xFFFF)
    v = np.where(x < W // 2, (x * np.uint64(7) + y * np.uint64(13)) % np.uint64(1000) * np.uint64(60), noise)
    if kind == 'u8':
        return (v >> np.uint64(8)).astype(np.uint8)
    if kind == 'u16':
        return v.astype(np.uint16)
    if kind == 'f32':
        return (v.astype(np.float32) / np.float32(7)).astype(np.float32)
    a = (v >> np.uint64(8)).astype(np.uint8)
    return np.stack([a, a[::-1], a[:, ::-1]], -1)


CASES = {
    'u8_strip.tif': ('u8', dict(compression='lzw')),
    'u8_rows.tif': ('u8', dict(compression='lzw', rowsperstrip=7)),
    'u16_predictor.tif': ('u16', dict(compression='lzw', predictor=True, rowsperstrip=10)),
    'u16_tiles.tif': ('u16', dict(compression='lzw', tile=(64, 48))),
    'rgb_predictor.tif': ('rgb', dict(compression='lzw', predictor=True, photometric='rgb', rowsperstrip=5)),
    'f32_strip.tif': ('f32', dict(compression='lzw')),
}


@pytest.fixture
def without_imagecodecs(monkeypatch):
    """Put the fallback decoder in tifffile's table, as it is when imagecodecs cannot be imported."""
    monkeypatch.setitem(tifffile.TIFF.DECOMPRESSORS._codecs, 5, lzw.decode)


def segments(name):
    """(compressed bytes, bytes the strip or tile must hold) for every strip or tile of a fixture."""
    raw = (FOLDER / name).read_bytes()
    with tifffile.TiffFile(io.BytesIO(raw)) as t:
        p = t.pages[0]
        item = p.dtype.itemsize * p.samplesperpixel
        if p.is_tiled:
            full = [p.tilewidth * p.tilelength * item] * len(p.dataoffsets)
        else:
            rows = [min(p.rowsperstrip, p.imagelength - i * p.rowsperstrip) for i in range(len(p.dataoffsets))]
            full = [r * p.imagewidth * item for r in rows]
        return [(raw[o:o + n], size) for o, n, size in zip(p.dataoffsets, p.databytecounts, full)]


@pytest.mark.parametrize('name', sorted(CASES))
def test_lzw_tiff_reads_to_the_written_pixels(name, without_imagecodecs):
    a = tifffile.imread(FOLDER / name)
    expect = pattern(CASES[name][0])
    assert a.dtype == expect.dtype and a.shape == expect.shape
    assert np.array_equal(a, expect)


@pytest.mark.parametrize('name', sorted(CASES))
def test_library_and_plain_decoders_agree_on_every_strip(name):
    parts = segments(name)
    assert len(parts) >= 1
    for data, size in parts:
        fast = lzw.decode(data, out=size)
        assert len(fast) == size
        assert lzw.plain(data, size) == fast
        assert lzw.plain(data)[:size] == fast      # without being told the size, the plain decoder stops at the end code


@pytest.mark.parametrize('name', sorted(CASES))
def test_decoders_agree_with_imagecodecs(name):
    imagecodecs = pytest.importorskip('imagecodecs')
    for data, size in segments(name):
        assert lzw.decode(data, out=size) == bytes(imagecodecs.lzw_decode(data))[:size]


def test_a_strip_of_unknown_size_falls_back_to_the_plain_decoder():
    data, size = segments('u8_strip.tif')[0]
    assert lzw.decode(data) == lzw.decode(data, out=size)
    assert lzw.decode(data, out=size + 1)[:size] == lzw.decode(data, out=size)   # a size the stream does not fill: no failure, what there is


def test_damaged_lzw_data_are_refused_not_guessed():
    with pytest.raises(ValueError, match='damaged'):
        lzw.plain(bytes([0x80, 0x3F, 0xFF, 0xFF, 0xFF]))      # clear code, then a code far beyond the table


def test_lzw_tiff_imports_and_displays(client, without_imagecodecs):  # noqa: F811
    upload(client, 'lzw_u16.tif', (FOLDER / 'u16_predictor.tif').read_bytes())
    e = entry(client, 'lzw_u16.tif')
    assert e['kind'] == 'image' and [e['width'], e['height']] == [W, H]
    r = client.get('/api/image', params=dict(name='lzw_u16.tif'))
    assert r.status_code == 200 and r.content[:8] == b'\x89PNG\r\n\x1a\n'


def test_a_missing_decompressor_is_named_in_words_a_user_can_act_on(monkeypatch):
    jpeg = ValueError("<COMPRESSION.JPEG: 7> requires the 'imagecodecs' package")
    predictor = ValueError("<PREDICTOR.FLOATINGPOINT: 3> requires the 'imagecodecs' package")
    monkeypatch.setattr(sys, 'platform', 'linux')
    assert lzw.unreadable(jpeg) == ('This TIFF file uses JPEG compression, which needs the imagecodecs package (pip install imagecodecs). '
                                    'Or save the file again without compression or with LZW.')
    monkeypatch.setattr(sys, 'platform', 'emscripten')
    assert lzw.unreadable(jpeg) == ('This TIFF file uses JPEG compression, which the browser edition cannot read. '
                                    'Open it in the desktop version, or save it again without compression or with LZW.')
    assert lzw.unreadable(predictor).startswith('This TIFF file uses the floating-point predictor, which the browser edition cannot read.')
    assert lzw.unreadable(ValueError("<COMPRESSION.JPEGXL: 50002> requires the 'imagecodecs' package")).startswith('This TIFF file uses JPEGXL compression,')
    assert lzw.unreadable(OSError('the file ends early')) == 'Could not read file: the file ends early'


def test_jpeg_compressed_tiff_is_read_with_imagecodecs_and_refused_in_plain_words_without(client):  # noqa: F811
    r = client.post('/api/import', files={'file': ('jpeg.tif', (FOLDER / JPEG).read_bytes())})
    if importlib.util.find_spec('imagecodecs'):
        assert r.status_code == 200, r.text
        assert entry(client, 'jpeg.tif')['kind'] == 'image'
    else:                                                       # the browser edition, or an installation without the package
        assert r.status_code == 422 and r.json()['detail'].startswith('This TIFF file uses JPEG compression, which '), r.text
        assert all(f['name'] != 'jpeg.tif' for f in client.get('/api/files').json())


if __name__ == '__main__':
    FOLDER.mkdir(exist_ok=True)
    for name, (kind, options) in CASES.items():
        tifffile.imwrite(FOLDER / name, pattern(kind), **options)
        print(name, (FOLDER / name).stat().st_size, 'bytes')
    tifffile.imwrite(FOLDER / JPEG, pattern('u8'), compression='jpeg')
    print(JPEG, (FOLDER / JPEG).stat().st_size, 'bytes')
