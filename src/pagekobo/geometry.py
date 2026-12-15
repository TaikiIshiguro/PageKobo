"""PDF座標系（行ベクトル規約 [x y 1]·M）のアフィン変換ヘルパと用紙サイズ."""

from __future__ import annotations

Matrix = tuple[float, float, float, float, float, float]

IDENTITY: Matrix = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)

MM = 72.0 / 25.4

# 縦向きの寸法（pt）。B判はJIS。
PAPER_SIZES: dict[str, tuple[float, float]] = {
    "A3": (297 * MM, 420 * MM),
    "A4": (210 * MM, 297 * MM),
    "A5": (148 * MM, 210 * MM),
    "B4": (257 * MM, 364 * MM),
    "B5": (182 * MM, 257 * MM),
    "Letter": (612.0, 792.0),
}


def mul(m1: Matrix, m2: Matrix) -> Matrix:
    """m1 を適用した後に m2 を適用する変換."""
    a1, b1, c1, d1, e1, f1 = m1
    a2, b2, c2, d2, e2, f2 = m2
    return (
        a1 * a2 + b1 * c2,
        a1 * b2 + b1 * d2,
        c1 * a2 + d1 * c2,
        c1 * b2 + d1 * d2,
        e1 * a2 + f1 * c2 + e2,
        e1 * b2 + f1 * d2 + f2,
    )


def chain(*ms: Matrix) -> Matrix:
    out = IDENTITY
    for m in ms:
        out = mul(out, m)
    return out


def translate(tx: float, ty: float) -> Matrix:
    return (1.0, 0.0, 0.0, 1.0, float(tx), float(ty))


def scale(s: float) -> Matrix:
    return (float(s), 0.0, 0.0, float(s), 0.0, 0.0)


def rot_cw(r: int, w: float, h: float) -> Matrix:
    """幅w・高さhの領域を時計回りに r 度回転し、原点を左下に合わせる変換."""
    r %= 360
    if r == 0:
        return IDENTITY
    if r == 90:
        return (0.0, -1.0, 1.0, 0.0, 0.0, float(w))
    if r == 180:
        return (-1.0, 0.0, 0.0, -1.0, float(w), float(h))
    if r == 270:
        return (0.0, 1.0, -1.0, 0.0, float(h), 0.0)
    raise ValueError(f"rotation must be a multiple of 90: {r}")


def apply(m: Matrix, x: float, y: float) -> tuple[float, float]:
    a, b, c, d, e, f = m
    return a * x + c * y + e, b * x + d * y + f


def rotated_size(w: float, h: float, r: int) -> tuple[float, float]:
    return (h, w) if r % 180 else (w, h)


def paper_name(w: float, h: float, tol: float = 3.0) -> str:
    """寸法から用紙名と向きを推定する（例: 'A4 縦'）."""
    lo, hi = sorted((w, h))
    orient = "縦" if h >= w else "横"
    for name, (pw, ph) in PAPER_SIZES.items():
        if abs(lo - pw) <= tol and abs(hi - ph) <= tol:
            return f"{name} {orient}"
    return f"{w / MM:.0f}×{h / MM:.0f} mm"
