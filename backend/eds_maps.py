"""EDS / EDX element maps: reading map files and guessing the element from the file name.

Maps are grayscale or colour-tinted images (TIFF, PNG, JPEG, BMP) exported by EDS software, typically at a lower
resolution than the SEM image but covering the same scan field. Colour maps are reduced to intensity with the
maximum over channels (a tinted map keeps its counts in its strongest channel).
"""
import re

import cv2
import numpy as np

SYMBOLS = ('H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr Rb Sr Y Zr Nb '
           'Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au '
           'Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U').split()
LINES = re.compile(r'^(K|L|M)(a|b|α|β)?\d?$', re.I)
MAP_EXT = ('.png', '.jpg', '.jpeg', '.bmp')


def element(name):
    """Element symbol in a file name such as 'Si Ka1.png', 'Group_2_16_Ti.png', 'EDS_Fe-La.png'; None if absent.
    Single-letter symbols count only when they stand alone or are followed by an X-ray line (K, L, M)."""
    stem = re.sub(r'\.[A-Za-z0-9]+$', '', name)
    toks = [t for t in re.split(r'[\s_\-.()\[\]]+', stem) if t]
    for i, t in enumerate(toks):
        m = re.fullmatch(r'([A-Z][a-z]?)(K|L|M)?(a|b|α|β)?\d?', t)
        if not m or m.group(1) not in SYMBOLS:
            continue
        sym, line = m.group(1), m.group(2)
        nxt = toks[i + 1] if i + 1 < len(toks) else ''
        if len(sym) == 2 or line or LINES.match(nxt) or (len(toks) > 1 and i == len(toks) - 1 and len(t) == 1):
            return sym
    return None


def read(b):
    """Intensity array (float) from map file bytes, or None if they are not an image."""
    a = cv2.imdecode(np.frombuffer(b, np.uint8), cv2.IMREAD_UNCHANGED)
    if a is None:
        return None
    if a.ndim == 3:
        a = a[..., :3].max(axis=2)
    return a.astype(float)
