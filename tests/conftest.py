"""Shared test fixtures.

``libzbar`` is loaded from ``vendor/`` when the system does not provide it,
so that the QR round-trip test works on a machine where the package manager
cannot install zbar.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SPEC_DIR = ROOT / "spec"
STYLE_GUIDE = SPEC_DIR / "style-guide-qr-bill-en.pdf"


def _preload_zbar() -> bool:
    """Make ``libzbar`` findable by pyzbar; return True on success.

    pyzbar resolves the library through ``ctypes.util.find_library``, which
    only looks at the linker cache.  When the system has no zbar package, the
    copy under ``vendor/`` is offered to that lookup instead.
    """
    if ctypes.util.find_library("zbar"):
        return True
    for candidate in sorted(ROOT.glob("vendor/**/libzbar.so.*")):
        try:
            ctypes.CDLL(str(candidate))
        except OSError:
            continue
        original = ctypes.util.find_library

        def find_library(name: str, _path=str(candidate), _original=original):
            return _path if name == "zbar" else _original(name)

        ctypes.util.find_library = find_library
        return True
    return False


ZBAR_AVAILABLE = _preload_zbar()
