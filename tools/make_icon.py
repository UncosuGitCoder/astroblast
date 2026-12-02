# -*- coding: utf-8 -*-
"""Genera assets/astroblast.ico y assets/astroblast.png sin dependencias."""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
MASTER = 768

BG_TOP = (14, 30, 60)
BG_BOTTOM = (5, 9, 20)
CYAN = (53, 214, 255)
CYAN_SOFT = (142, 240, 255)
BODY_LIGHT = (245, 253, 255)
BODY_SHADE = (165, 228, 245)
FIN = (21, 90, 122)
FLAME = (255, 140, 66)
FLAME_INNER = (255, 209, 102)
WINDOW_DARK = (7, 32, 47)
WHITE = (255, 255, 255)
GOLD = (255, 225, 150)

STAR_SPECS = (
    (0.17, 0.22, 0.010, CYAN_SOFT),
    (0.80, 0.18, 0.007, WHITE),
    (0.23, 0.76, 0.006, GOLD),
    (0.83, 0.73, 0.011, CYAN_SOFT),
    (0.70, 0.40, 0.005, WHITE),
    (0.39, 0.15, 0.004, WHITE),
    (0.11, 0.54, 0.005, GOLD),
    (0.89, 0.51, 0.004, CYAN_SOFT),
)


def _mix(c1, c2, t):
    t = max(0.0, min(1.0, t))
    return tuple(int(round(a + (b - a) * t)) for a, b in zip(c1, c2))


def _rounded_box_dist(x, y, cx, cy, half, radius):
    qx = abs(x - cx) - (half - radius)
    qy = abs(y - cy) - (half - radius)
    return (
        math.hypot(max(qx, 0.0), max(qy, 0.0))
        + min(max(qx, qy), 0.0)
        - radius
    )


def _point_in_poly(x, y, points):
    inside = False
    j = len(points) - 1
    for i in range(len(points)):
        xi, yi = points[i]
        xj, yj = points[j]
        if (yi > y) != (yj > y):
            if x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                inside = not inside
        j = i
    return inside


def _body_contains(lx, ly, n, grow=0.0):
    r = 0.078 * n + grow
    if -r <= lx <= r and -0.24 * n <= ly <= 0.18 * n:
        return True
    if ly > 0.18 * n and lx * lx + (ly - 0.18 * n) ** 2 <= r * r:
        return True
    tip = -0.41 * n - grow * 1.4
    base = -0.24 * n
    if tip <= ly <= base:
        width = (0.078 * n + grow) * (ly - tip) / (base - tip)
        if abs(lx) <= width:
            return True
    return False


def _render_master():
    n = MASTER
    data = bytearray(n * n * 4)
    cx = cy = n / 2
    theta = math.radians(-18.0)
    cos_t, sin_t = math.cos(theta), math.sin(theta)

    star_px = [
        (sx * n, sy * n, sr * n, color)
        for sx, sy, sr, color in STAR_SPECS
    ]

    for py in range(n):
        y = py + 0.5
        for px in range(n):
            x = px + 0.5
            alpha = 0
            color = (0, 0, 0)
            dist = _rounded_box_dist(x, y, cx, cy, n * 0.455, n * 0.19)

            if dist <= 0.0:
                alpha = 255
                t = (y / n) ** 0.85
                color = _mix(BG_TOP, BG_BOTTOM, t)

                if dist > -n * 0.014:
                    color = _mix(color, CYAN, 0.5)
                elif dist > -n * 0.022:
                    color = _mix(color, (20, 60, 90), 0.7)

                glow = math.hypot(x - cx, y - cy)
                if glow < 0.40 * n:
                    color = _mix(
                        color, (30, 120, 160), 0.14 * (1 - glow / (0.40 * n))
                    )

                for sx, sy, sr, sc in star_px:
                    if (x - sx) ** 2 + (y - sy) ** 2 <= sr * sr:
                        color = _mix(color, sc, 0.85)

                dx, dy = x - cx, y - cy
                if dx * dx + dy * dy < (0.47 * n) ** 2:
                    lx = dx * cos_t + dy * sin_t
                    ly = -dx * sin_t + dy * cos_t

                    flame_outer = (
                        (-0.058 * n, 0.17 * n),
                        (0.058 * n, 0.17 * n),
                        (0.0, 0.43 * n),
                    )
                    flame_inner = (
                        (-0.031 * n, 0.18 * n),
                        (0.031 * n, 0.18 * n),
                        (0.0, 0.345 * n),
                    )
                    fin_left = (
                        (-0.058 * n, 0.015 * n),
                        (-0.215 * n, 0.205 * n),
                        (-0.058 * n, 0.175 * n),
                    )
                    fin_right = (
                        (0.058 * n, 0.015 * n),
                        (0.215 * n, 0.205 * n),
                        (0.058 * n, 0.175 * n),
                    )

                    if _point_in_poly(lx, ly, flame_outer):
                        color = FLAME
                    if _point_in_poly(lx, ly, flame_inner):
                        color = FLAME_INNER
                    if _point_in_poly(lx, ly, fin_left) or _point_in_poly(
                        lx, ly, fin_right
                    ):
                        color = FIN

                    if _body_contains(lx, ly, n, 0.008 * n) and not _body_contains(
                        lx, ly, n
                    ):
                        color = CYAN
                    if _body_contains(lx, ly, n):
                        shade = (lx + 0.078 * n) / (0.156 * n)
                        shade = max(0.0, min(1.0, shade))
                        color = _mix(BODY_SHADE, BODY_LIGHT, shade)
                        if ly > 0.12 * n:
                            color = _mix(color, (190, 225, 238), 0.4)

                    wx, wy = lx, ly + 0.11 * n
                    wr = 0.052 * n
                    if wx * wx + wy * wy <= (wr + 0.012 * n) ** 2:
                        color = CYAN
                    if wx * wx + wy * wy <= wr * wr:
                        color = WINDOW_DARK
                    gx, gy = wx + 0.017 * n, wy + 0.015 * n
                    if gx * gx + gy * gy <= (0.015 * n) ** 2:
                        color = CYAN_SOFT

            index = (py * n + px) * 4
            data[index : index + 4] = bytes(
                (color[0], color[1], color[2], alpha)
            )
    return data


def _resample(master, master_size, size):
    step = master_size // size
    if step * size != master_size:
        raise ValueError("El tamaño debe dividir el máster")
    out = bytearray(size * size * 4)
    area = step * step
    for oy in range(size):
        for ox in range(size):
            r = g = b = a = 0
            for sy in range(oy * step, (oy + 1) * step):
                row = sy * master_size
                for sx in range(ox * step, (ox + 1) * step):
                    i = (row + sx) * 4
                    aa = master[i + 3]
                    r += master[i] * aa
                    g += master[i + 1] * aa
                    b += master[i + 2] * aa
                    a += aa
            i = (oy * size + ox) * 4
            if a:
                out[i] = min(255, r // a)
                out[i + 1] = min(255, g // a)
                out[i + 2] = min(255, b // a)
                out[i + 3] = min(255, a // area)
            else:
                out[i : i + 4] = b"\x00\x00\x00\x00"
    return bytes(out)


def _dib(size, rgba):
    xor = bytearray()
    row_bytes = size * 4
    for y in range(size - 1, -1, -1):
        row = rgba[y * row_bytes : (y + 1) * row_bytes]
        for x in range(size):
            r, g, b, a = row[x * 4 : x * 4 + 4]
            xor += bytes((b, g, r, a))
    mask_stride = ((size + 31) // 32) * 4
    mask = bytes(mask_stride * size)
    header = struct.pack(
        "<IiiHHIIiiII",
        40,
        size,
        size * 2,
        1,
        32,
        0,
        len(xor) + len(mask),
        0,
        0,
        0,
        0,
    )
    return header + bytes(xor) + mask


def _ico_bytes(images):
    count = len(images)
    header = struct.pack("<HHH", 0, 1, count)
    offset = 6 + 16 * count
    entries = bytearray()
    payload = bytearray()
    for size, dib in images:
        entries += struct.pack(
            "<BBBBHHII",
            size if size < 256 else 0,
            size if size < 256 else 0,
            0,
            0,
            1,
            32,
            len(dib),
            offset,
        )
        payload += dib
        offset += len(dib)
    return header + bytes(entries) + bytes(payload)


def _png_bytes(size, rgba):
    stride = size * 4
    raw = bytearray()
    for y in range(size):
        raw.append(0)
        raw += rgba[y * stride : (y + 1) * stride]

    def chunk(kind, data):
        payload = kind + data
        return (
            struct.pack(">I", len(data))
            + payload
            + struct.pack(">I", zlib.crc32(payload) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )


def main():
    ASSETS.mkdir(parents=True, exist_ok=True)
    print(f"Renderizando icono maestro {MASTER}x{MASTER}...")
    master = _render_master()

    sizes = (16, 24, 32, 48, 64, 128, 256)
    images = []
    for size in sizes:
        print(f"  - {size}x{size}")
        rgba = _resample(master, MASTER, size)
        images.append((size, _dib(size, rgba)))
        if size == 256:
            preview = rgba

    ico_path = ASSETS / "astroblast.ico"
    ico_path.write_bytes(_ico_bytes(images))
    (ASSETS / "astroblast.png").write_bytes(_png_bytes(256, preview))
    print(f"Listo: {ico_path}")


if __name__ == "__main__":
    main()
