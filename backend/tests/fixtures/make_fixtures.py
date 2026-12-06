"""Generate synthetic SEM fixtures with known calibration. Run from backend/: python tests/fixtures/make_fixtures.py

Every image is a grating of vertical bright lines: period PERIOD px, line width WIDTH px, Gaussian edge blur and noise,
plus a white instrument info bar of BAR rows at the bottom. Each vendor file carries a different pixel size so a test
can tell which reader produced the calibration. Expected physical values: pitch = PERIOD * pixel, width = WIDTH * pixel.
"""
import json
from pathlib import Path

import numpy as np
import tifffile
from scipy.ndimage import gaussian_filter

HERE = Path(__file__).parent
W, H, BAR, PERIOD, WIDTH = 320, 240, 16, 20, 8
PIXEL = dict(zeiss=5.0, thermo=2.5, tescan=4.0, tescan_hdr=4.0, jeol=10.0, hitachi=1.25, hitachi_embedded=1.25, plain=None)


def grating(seed=0):
    rng = np.random.default_rng(seed)
    x = np.arange(W)
    row = ((x % PERIOD) >= (PERIOD - WIDTH) // 2) & ((x % PERIOD) < (PERIOD - WIDTH) // 2 + WIDTH)
    img = np.where(row[None, :], 200.0, 40.0) * np.ones((H, 1))
    img = gaussian_filter(img, 1.0) + rng.normal(0, 4, img.shape)
    img[H - BAR:] = 255
    img[H - BAR + 4:H - 4, 10:120] = 0          # dark text block inside the bar
    return np.clip(img, 0, 255).astype(np.uint8)


def write(name, extratags=(), description=None):
    tifffile.imwrite(HERE / f'{name}.tif', grating(len(name)), extratags=list(extratags), description=description, metadata=None)


def main():
    cz = ('0\r\n0\r\n0\r\nAP_IMAGE_PIXEL_SIZE\r\nImage Pixel Size = 5.000 nm\r\nAP_ACTUALKV\r\nEHT = 5.00 kV\r\nAP_MAG\r\nMag = 60.00 K X\r\n'
          'AP_WD\r\nWD = 4.2 mm\r\nDP_DETECTOR_TYPE\r\nDetector = InLens\r\nAP_DATE\r\nDate :01 Dec 2026\r\nAP_STAGE_AT_X\r\nStage at X = 12.5 mm\r\n'
          'AP_STAGE_AT_Y\r\nStage at Y = 7.25 mm\r\n').encode()
    write('zeiss', [(34118, 's', 0, cz, True)])
    fei = ('[User]\r\nDate=12/01/2026\r\nTime=10:00:00 AM\r\n[Beam]\r\nHV=10000\r\n[Scan]\r\nPixelWidth=2.5e-09\r\nPixelHeight=2.5e-09\r\n'
           'HorFieldsize=8e-07\r\n[Stage]\r\nWorkingDistance=0.005\r\nStageX=0.001\r\nStageY=0.002\r\n[Detectors]\r\nName=ETD\r\nMode=SE\r\n').encode()
    write('thermo', [(34682, 's', 0, fei, True)])
    tes = ('[MAIN]\r\nDevice=TESCAN MIRA\r\nDate=2026-12-01\r\nTime=09:30:00\r\nMagnification=75000\r\nPixelSizeX=4e-09\r\nPixelSizeY=4e-09\r\n'
           '[SEM]\r\nHV=15000\r\nWD=0.0061\r\nDetector=SE\r\nStageX=0.0105\r\nStageY=-0.002\r\n').encode()
    write('tescan', [(50431, 'B', len(tes) + 6, b'\x00\x01\x02\x03\x04\x05' + tes, True)])
    write('tescan_hdr')
    (HERE / 'tescan_hdr.hdr').write_text(tes.decode())
    write('jeol')
    (HERE / 'jeol.txt').write_text('$CM_FORMAT JEOL/SEM\n$CM_VERSION 1.0\n$CM_IMAGE_NAME jeol\n$CM_FULL_SIZE 320 240\n$CM_MAG 30000\n'
                                   '$CM_ACCEL_VOLT 15.00\n$CM_SIGNAL SEI\n$CM_DATE 2026/12/01\n$CM_TIME 11:00:00\n$SM_WD 10.0\n'
                                   '$$SM_MICRON_BAR 100\n$$SM_MICRON_MARKER 1um\n')
    hit = ('[SemImageFile]\nInstructName=SU8230\nDate=2026/12/01\nTime=12:00:00\nDataSize=320x240\nPixelSize=1.25\nSignalName=SE(U)\n'
           'AcceleratingVoltage=2000 Volt\nMagnification=100000\nWorkingDistance=3100 um\n')
    write('hitachi')
    (HERE / 'hitachi.txt').write_text(hit)
    write('hitachi_embedded', description=hit)
    write('plain')
    write('fei_anisotropic', [(34682, 's', 0, fei.replace(b'PixelHeight=2.5e-09', b'PixelHeight=3.0e-09'), True)])
    (HERE / 'expected.json').write_text(json.dumps(dict(period_px=PERIOD, width_px=WIDTH, bar_rows=BAR, size=[W, H], pixel_nm=PIXEL), indent=1))


if __name__ == '__main__':
    main()
