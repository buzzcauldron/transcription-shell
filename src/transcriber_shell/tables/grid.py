"""Ruled-grid estimate from a page image. No YOLO, no HTR.

Easter tables and Dionysian cycles are columns of short tokens under
horizontal and vertical rulings (or tight column alignment). Projection
profiles recover that geometry when Kraken has already turned the page
into number-soup.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PIL import Image


@dataclass(frozen=True)
class GridEstimate:
    n_rows: int
    n_cols: int
    n_hlines: int
    n_vlines: int
    row_frac: float
    col_frac: float
    ink_frac: float
    score: float

    @property
    def is_table(self) -> bool:
        # Spanning rulings, not projection peaks from a text column.
        return self.n_hlines >= 6 and self.n_vlines >= 4 and self.score >= 0.55


def _gray(image: Image.Image) -> np.ndarray:
    return np.asarray(image.convert("L"), dtype=np.float32)


def _binarize(gray: np.ndarray) -> np.ndarray:
    """Ink = darker than a parchment-relative threshold."""
    med = float(np.median(gray))
    thr = max(40.0, min(200.0, med * 0.82))
    return gray < thr


def _smooth(profile: np.ndarray, k: int = 5) -> np.ndarray:
    k = max(1, int(k) | 1)
    kernel = np.ones(k, dtype=np.float32) / k
    return np.convolve(profile, kernel, mode="same")


def _peaks(profile: np.ndarray, *, min_height: float, min_gap: int) -> list[int]:
    """Local maxima above *min_height*, at least *min_gap* samples apart."""
    if profile.size < 3:
        return []
    out: list[int] = []
    for i in range(1, profile.size - 1):
        if profile[i] < min_height:
            continue
        if profile[i] >= profile[i - 1] and profile[i] >= profile[i + 1]:
            if out and i - out[-1] < min_gap:
                if profile[i] > profile[out[-1]]:
                    out[-1] = i
                continue
            out.append(i)
    return out


def _span_lines(binary: np.ndarray, axis: int, *, min_span: float) -> int:
    """Count rows/cols where ink covers both ends (a ruling, not a word)."""
    # axis=1 → each row; axis=0 → each column
    ink = binary.mean(axis=axis)
    if axis == 1:
        left = binary[:, : max(1, binary.shape[1] // 4)].mean(axis=1)
        right = binary[:, -max(1, binary.shape[1] // 4) :].mean(axis=1)
        span = (left > 0.15) & (right > 0.15) & (ink > min_span)
    else:
        top = binary[: max(1, binary.shape[0] // 4), :].mean(axis=0)
        bot = binary[-max(1, binary.shape[0] // 4) :, :].mean(axis=0)
        span = (top > 0.15) & (bot > 0.15) & (ink > min_span)
    # Collapse adjacent True runs to one line.
    n = 0
    prev = False
    for flag in span:
        if flag and not prev:
            n += 1
        prev = bool(flag)
    return n


def estimate_grid(image: Image.Image, *, max_edge: int = 900) -> GridEstimate:
    """Return a coarse row/col estimate for *image*."""
    im = image
    w, h = im.size
    if max(w, h) > max_edge:
        scale = max_edge / max(w, h)
        im = im.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.BILINEAR)
    gray = _gray(im)
    binary = _binarize(gray)
    ink_frac = float(binary.mean())
    if ink_frac < 0.01 or ink_frac > 0.55:
        return GridEstimate(0, 0, 0, 0, 0.0, 0.0, ink_frac, 0.0)

    h_prof = _smooth(binary.mean(axis=1), k=max(3, binary.shape[0] // 80))
    v_prof = _smooth(binary.mean(axis=0), k=max(3, binary.shape[1] // 80))
    min_gap_h = max(4, binary.shape[0] // 40)
    min_gap_v = max(4, binary.shape[1] // 40)
    row_peaks = _peaks(h_prof, min_height=max(0.12, float(h_prof.mean()) * 1.4), min_gap=min_gap_h)
    col_peaks = _peaks(v_prof, min_height=max(0.10, float(v_prof.mean()) * 1.35), min_gap=min_gap_v)
    n_hlines = _span_lines(binary, axis=1, min_span=0.28)
    n_vlines = _span_lines(binary, axis=0, min_span=0.26)
    n_rows = max(len(row_peaks), n_hlines)
    n_cols = max(len(col_peaks), n_vlines)
    row_frac = n_rows / max(1.0, binary.shape[0] / 18.0)
    col_frac = n_cols / max(1.0, binary.shape[1] / 22.0)

    # Only spanning rulings count. Peak counts from text lines/minims
    # inflate n_rows/n_cols on ordinary two-column pages.
    ruled = min(1.0, (min(n_hlines, 14) / 8.0) * (min(n_vlines, 10) / 5.0))
    score = float(ruled)
    if n_hlines < 6 or n_vlines < 4:
        score *= 0.25
    return GridEstimate(
        n_rows=n_rows,
        n_cols=n_cols,
        n_hlines=n_hlines,
        n_vlines=n_vlines,
        row_frac=round(row_frac, 3),
        col_frac=round(col_frac, 3),
        ink_frac=round(ink_frac, 3),
        score=round(score, 3),
    )
