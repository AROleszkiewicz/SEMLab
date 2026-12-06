"""Centred log-magnitude spectrum of the image area (instrument info bar excluded)."""
from core import *
from metrology import data_height


def run(a, v, m, p):
    H = data_height(v)
    x = a[:H].astype(float)
    f = np.fft.fftshift(np.fft.fft2((x - x.mean()) * np.outer(np.hanning(x.shape[0]), np.hanning(x.shape[1]))))
    z = cv2.normalize(np.log1p(abs(f)), None, 0, 255, cv2.NORM_MINMAX, dtype=cv2.CV_8U)
    bar = f' Instrument info bar below row {H} excluded.' if H < a.shape[0] else ''
    return result('FFT horizontal bin', (1000 if m['pixel'] else 1) / (a.shape[1] * (m['pixel'] or 1)), 'cycles/µm' if m['pixel'] else 'cycles/px',
                  spectrum=png(z), data_height=H, method='Mean removed; Hann window; centered log magnitude. Frequency domain, not a spatial overlay.' + bar)
