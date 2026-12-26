"""Tests for core.decode: TIFF plane checks and SEM calibration metadata (ZEISS CZ_SEM, FEI)."""
import io

import numpy as np
import pytest
import tifffile
from fastapi import HTTPException

from conftest import private
from core import decode

ZEISS = 'Group_2_10_120_1.tif'


def tiff(a, **kw):
    b = io.BytesIO()
    tifffile.imwrite(b, a, **kw)
    return b.getvalue()


def czsem(text_pixel):
    """Real CZ_SEM block from a sample, with the pixel-size line replaced."""
    with tifffile.TiffFile(io.BytesIO(private(ZEISS))) as t:
        tag = t.pages[0].tags[34118]
        t.filehandle.seek(tag.valueoffset)
        raw = t.filehandle.read(tag.count)
    return raw.replace(b'Image Pixel Size = 73.31 nm', text_pixel.encode('latin-1'))


def zeiss_tiff(text_pixel, shape=(64, 80)):
    raw = czsem(text_pixel)
    return tiff(np.zeros(shape, np.uint8), extratags=[(34118, 's', len(raw), raw, True)])


def fei_tiff(width, height):
    ini = f'[User]\r\nDate=01/02/2026\r\n[Scan]\r\nPixelWidth={width}\r\nPixelHeight={height}\r\n'.encode()
    return tiff(np.zeros((40, 50), np.uint8), extratags=[(34682, 's', len(ini), ini, True)])


# ---- real Zeiss samples -------------------------------------------------------

@pytest.mark.parametrize('name,pixel,mag', [
    ('Group_2_10_120_1.tif', 73.31, '1.52 K X'),
    ('Group_2_16.tif', 6.237, '17.90 K X'),
    ('Group_2_23.tif', 145.6, '767 X'),
])
def test_zeiss_samples(name, pixel, mag):
    a, view, info = decode(private(name))
    assert a.shape == (768, 1024) and view.dtype == np.uint8
    assert info['source'] == 'ZEISS CZ_SEM'
    assert info['pixel'] == pytest.approx(pixel)
    assert info['magnification'] == mag
    assert info['voltage'] == '10.0 kV'
    assert info['working_distance'] == '14.5 mm'
    assert info['detector'] == 'SE2'
    assert info['date'] == '11 Nov 2026'
    assert info['stage'] == [0.0, 0.0]
    assert len(info['sha256']) == 64


def test_zeiss_palette_is_grayscale_and_unchanged():
    """The Zeiss samples are linear grayscale palette images: values must stay as stored."""
    raw = private(ZEISS)
    a, view, _ = decode(raw)
    with tifffile.TiffFile(io.BytesIO(raw)) as t:
        assert t.pages[0].photometric.name == 'PALETTE'
        assert np.array_equal(a, t.pages[0].asarray())
    assert np.array_equal(view, a)


# ---- CZ_SEM unit handling -----------------------------------------------------

@pytest.mark.parametrize('line,nm', [
    ('Image Pixel Size = 2.5 nm', 2.5),
    ('Image Pixel Size = 1.25 µm', 1250),
    ('Image Pixel Size = 0.004 mm', 4000),
])
def test_czsem_units(line, nm):
    info = decode(zeiss_tiff(line))[2]
    assert info['source'] == 'ZEISS CZ_SEM'
    assert info['pixel'] == pytest.approx(nm)


def test_czsem_unknown_unit_is_uncalibrated():
    info = decode(zeiss_tiff('Image Pixel Size = 3 furlongs'))[2]
    assert info['pixel'] is None and info['source'] == 'Uncalibrated'


# ---- FEI ----------------------------------------------------------------------

def test_fei_square_pixels():
    info = decode(fei_tiff(2.5e-9, 2.5e-9))[2]
    assert info['source'].startswith('FEI')
    assert info['pixel'] == pytest.approx(2.5)


def test_fei_anisotropic_pixels_are_not_calibrated():
    info = decode(fei_tiff(2.5e-9, 3.0e-9))[2]
    assert info['pixel'] is None and info['source'] == 'Uncalibrated'


# ---- plain and unusual TIFFs --------------------------------------------------

def test_plain_tiff_uncalibrated_and_metadata_not_recorded():
    a = np.arange(30 * 40, dtype=np.uint8).reshape(30, 40)
    out, view, info = decode(tiff(a, resolution=(1000, 1000)))  # print resolution must be ignored
    assert np.array_equal(out, a) and np.array_equal(view, a)
    assert info['pixel'] is None and info['source'] == 'Uncalibrated'
    assert info['voltage'] == 'Not recorded' and info['stage'] is None
    assert (info['width'], info['height'], info['dtype']) == (40, 30, 'uint8')


def test_uint16_keeps_native_values_and_stretches_view():
    a = np.linspace(1000, 3000, 20 * 20).astype(np.uint16).reshape(20, 20)
    out, view, _ = decode(tiff(a))
    assert out.dtype == np.uint16 and np.array_equal(out, a)
    assert view.dtype == np.uint8 and view.min() == 0 and view.max() == 255


def test_float32_supported():
    a = np.random.default_rng(0).random((16, 16)).astype(np.float32)
    out, view, _ = decode(tiff(a))
    assert out.dtype == np.float32 and view.dtype == np.uint8


def test_miniswhite_view_is_inverted():
    a = np.zeros((8, 8), np.uint8); a[0, 0] = 255
    out, view, _ = decode(tiff(a, photometric='miniswhite'))
    assert out[0, 0] == 255 and view[0, 0] == 0 and view[1, 1] == 255


def test_nonlinear_grayscale_palette_is_applied():
    lut = (np.arange(256) ** 2 // 255 * 257).astype(np.uint16)
    cmap = np.stack([lut, lut, lut])
    a = np.array([[0, 128, 255]], np.uint8)
    out, _, _ = decode(tiff(a, photometric='palette', colormap=cmap))
    assert out.tolist() == [[lut[0], lut[128], lut[255]]]


@pytest.mark.parametrize('kind', ['rgb', 'colour palette', 'multipage', 'nan'])
def test_rejected_inputs(kind):
    if kind == 'rgb':
        raw = tiff(np.arange(192, dtype=np.uint8).reshape(8, 8, 3), photometric='rgb')
    elif kind == 'colour palette':
        ramp = np.arange(256, dtype=np.uint16) * 257
        raw = tiff(np.zeros((8, 8), np.uint8), photometric='palette', colormap=np.stack([ramp, ramp[::-1], ramp]))
    elif kind == 'multipage':
        raw = tiff(np.zeros((2, 8, 8), np.uint8), photometric='minisblack')
    else:
        a = np.zeros((8, 8), np.float32); a[0, 0] = np.nan
        raw = tiff(a)
    with pytest.raises(HTTPException) as e:
        decode(raw)
    assert e.value.status_code == 422
