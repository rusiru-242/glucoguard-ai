"""Minimal SAS transport (XPORT v5) writer for numeric-only test fixtures.

pandas can read XPT but not write it; this produces tiny files for tests only.
"""

from __future__ import annotations

import math
import struct
from pathlib import Path

_DT = "01JAN24:00:00:00"


def _rec(text: str) -> bytes:
    data = text.encode("ascii")
    assert len(data) <= 80
    return data.ljust(80, b" ")


def _hdr(kind: str, tail: str) -> bytes:
    return _rec(f"HEADER RECORD*******{kind:<8}HEADER RECORD!!!!!!!{tail}")


def ibm_float(value: float) -> bytes:
    """IEEE double -> 8-byte IBM System/360 float (big-endian)."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return b"." + b"\x00" * 7  # SAS missing value
    if value == 0:
        return b"\x00" * 8
    sign = 0x80 if value < 0 else 0
    frac, exp = abs(float(value)), 64
    while frac >= 1:
        frac /= 16
        exp += 1
    while frac < 1 / 16:
        frac *= 16
        exp -= 1
    mant = int(round(frac * 2**56))
    if mant >= 2**56:
        mant //= 16
        exp += 1
    return bytes([sign | exp]) + mant.to_bytes(7, "big")


def write_xpt(path: Path, columns: dict[str, list[float]], dsname: str = "TEST") -> Path:
    names = list(columns)
    nrows = len(next(iter(columns.values()))) if names else 0
    out = bytearray()
    out += _hdr("LIBRARY", "0" * 30 + "  ")
    out += _rec(f"{'SAS':<8}{'SAS':<8}{'SASLIB':<8}{'9.1':<8}{'X64_7PRO':<8}{'':24}{_DT}")
    out += _rec(_DT)
    out += _hdr("MEMBER", "000000000000000001600000000140  ")
    out += _hdr("DSCRPTR", "0" * 30 + "  ")
    out += _rec(f"{'SAS':<8}{dsname:<8}{'SASDATA':<8}{'9.1':<8}{'X64_7PRO':<8}{'':24}{_DT}")
    out += _rec(f"{_DT}{'':16}{'':40}{'':8}")
    out += _hdr("NAMESTR", f"000000{len(names):04d}" + "0" * 20 + "  ")
    namestr = bytearray()
    for i, name in enumerate(names):
        namestr += struct.pack(
            ">hhhh8s40s8shhh2s8shhl52s",
            1,
            0,
            8,
            i + 1,
            name.encode().ljust(8),
            b" " * 40,
            b" " * 8,
            0,
            0,
            0,
            b"\x00\x00",
            b" " * 8,
            0,
            0,
            i * 8,
            b"\x00" * 52,
        )
    namestr += b" " * (-len(namestr) % 80)
    out += namestr
    out += _hdr("OBS", "0" * 30 + "  ")
    data = bytearray()
    for r in range(nrows):
        for name in names:
            data += ibm_float(columns[name][r])
    data += b" " * (-len(data) % 80)
    out += data
    path.write_bytes(bytes(out))
    return path
