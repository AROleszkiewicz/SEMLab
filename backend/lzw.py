"""LZW-compressed TIFF files where the imagecodecs package is absent (the browser edition, or a minimal install).

tifffile reads the structure of a TIFF file itself and asks imagecodecs only to decompress each strip or tile. OpenCV carries the reference TIFF
library, which has the same decoder. Each compressed strip is therefore wrapped in a minimal one-strip TIFF header and handed to OpenCV; tifffile then
undoes the predictor and assembles the image exactly as it would have done. A strip that the library declines is decoded by a plain, slow
implementation of the published algorithm. Where imagecodecs is installed nothing is registered and nothing changes.
"""

import math
import re
import struct
import sys

import cv2
import numpy as np
import tifffile

SIDE = 1 << 20  # OpenCV declines an image wider or taller than this many pixels


def wrapped(data, width, height):
    """A little-endian TIFF of one LZW strip that decodes to `height` rows of `width` bytes."""
    tags = [(256, 4, width), (257, 4, height), (258, 3, 8), (259, 3, 5), (262, 3, 1), (273, 4, None), (277, 3, 1), (278, 4, height), (279, 4, len(data))]
    start = 8 + 2 + 12 * len(tags) + 4
    parts = [b"II*\x00", struct.pack("<I", 8), struct.pack("<H", len(tags))]
    for tag, kind, value in tags:
        value = start if value is None else value
        parts.append(struct.pack("<HHI", tag, kind, 1) + (struct.pack("<I", value) if kind == 4 else struct.pack("<HH", value, 0)))
    return b"".join(parts + [struct.pack("<I", 0), bytes(data)])


def plain(data, size=None):
    """TIFF LZW as published (codes of 9 to 12 bits, most significant bit first, width raised one code early), in Python."""
    table = [bytes([i]) for i in range(256)] + [b"", b""]
    out = bytearray()
    held, bits, width, last = 0, 0, 9, None
    for byte in bytes(data):
        held, bits = (held << 8) | byte, bits + 8
        while bits >= width:
            bits -= width
            code, held = held >> bits, held & ((1 << bits) - 1)
            if code == 256:
                del table[258:]
                width, last = 9, None
                continue
            if code == 257:
                return bytes(out)
            if last is None:
                if code > 255:
                    raise ValueError("The LZW data of this TIFF file are damaged.")
                entry = table[code]
            elif code < len(table):
                entry = table[code]
                table.append(last + entry[:1])
            elif code == len(table):
                entry = last + last[:1]
                table.append(entry)
            else:
                raise ValueError("The LZW data of this TIFF file are damaged.")
            out += entry
            last = entry
            if len(table) >= (1 << width) - 1 and width < 12:
                width += 1
            if size and len(out) >= size:
                return bytes(out[:size])
    return bytes(out)


def decode(data, out=None):
    """One LZW strip or tile as bytes. tifffile passes the number of bytes the strip must hold as `out`."""
    size = int(out) if isinstance(out, (int, np.integer)) and not isinstance(out, bool) else 0
    if size > 0:
        # Any rectangle of that many bytes will do. The squarest one keeps both sides within the limit whenever the strip itself does.
        height = next(h for h in range(math.isqrt(size), 0, -1) if size % h == 0)
        if size // height <= SIDE:
            image = cv2.imdecode(np.frombuffer(wrapped(data, size // height, height), np.uint8), cv2.IMREAD_UNCHANGED)
            if image is not None and image.dtype == np.uint8 and image.size == size:
                return image.tobytes()
    return plain(data, size or None)


NAMES = {"JPEG": "JPEG compression", "FLOATINGPOINT": "the floating-point predictor", "JPEG2000": "JPEG 2000 compression", "WEBP": "WebP compression"}


def unreadable(error):
    """The message for a file that could not be read, in words a microscope user can act on.

    tifffile reports a missing decompressor as "<COMPRESSION.JPEG: 7> requires the 'imagecodecs' package". That names a Python package, which
    means nothing in a browser tab, so it is translated here; every other message is passed on shortened.
    """
    text = str(error)
    m = re.search(r"<(COMPRESSION|PREDICTOR)\.(\w+): \d+> requires the 'imagecodecs' package", text)
    if not m:
        return "Could not read file: " + text[:160]
    what = NAMES.get(m[2], f"{m[2]} {m[1].lower()}")
    if sys.platform == "emscripten":
        return f"This TIFF file uses {what}, which the browser edition cannot read. Open it in the desktop version, or save it again without compression or with LZW."
    return f"This TIFF file uses {what}, which needs the imagecodecs package (pip install imagecodecs). Or save the file again without compression or with LZW."


def register():
    """Give tifffile this decoder where it has none; returns whether it was needed."""
    codecs = getattr(tifffile.TIFF.DECOMPRESSORS, "_codecs", None)
    if not isinstance(codecs, dict):
        return False
    try:
        tifffile.TIFF.DECOMPRESSORS[5]
        return False
    except (KeyError, ValueError):
        codecs[5] = decode
        return True


register()
