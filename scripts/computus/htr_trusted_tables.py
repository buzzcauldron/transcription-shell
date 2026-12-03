#!/usr/bin/env python3
"""Kraken HTR on eye-trusted Easter-table pages only.

Not gated on DocLay: the four-book pass put Table=0 on every true grid.
Crops drop colour bars / BAV footer, then run r7. Tokens are checked
against a small gold list transcribed from the page image.
"""
from __future__ import annotations

import argparse
import csv
import re
import subprocess
from pathlib import Path

from PIL import Image

TOKEN_RE = re.compile(r"[A-Za-z0-9ivxlcdmIVXLCDM]+")

GOLD = {
    "fr610kh2998_252F422_041_TC_46_default": [
        "kl", "febr", "apr", "non",
    ],
    "fr610kh2998_252F422_042_TC_46_default": [
        "i", "ii", "iii", "xix", "v", "x",
    ],
    "fr610kh2998_252F422_043_TC_46_default": [
        "i", "ii", "xix", "v",
    ],
    "fr610kh2998_252F422_044_TC_46_default": [
        "nulle", "kapr", "kla", "apr",
    ],
    "fr610kh2998_252F422_045_TC_46_default": [
        "nulle", "kapr", "apr",
    ],
    "Pal.lat.495.f.279v_default": [
        "circulus", "epact", "conc", "nulle", "xviii",
    ],
    "Pal.lat.495.f.280r_default": [
        "circulus", "epact", "conc", "nulle", "dcccl",
    ],
    "Pal.lat.495.f.280v_default": [
        "circulus", "epact", "conc", "nulle",
    ],
    "Pal.lat.495.f.281r_default": [
        "circulus", "epact", "conc", "nulle",
    ],
}

# Negative controls: must not look like Easter numbers.
NEG = {
    "csg-0349_020_default",
    "csg-0349_040_default",
    "csg-0349_080_default",
}


def crop_page(src: Path, dest: Path) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        w, h = im.size
        # Drop colour/target bars and BAV footer.
        x0, y0 = int(w * 0.06), int(h * 0.06)
        x1, y1 = int(w * 0.94), int(h * 0.88)
        if "Pal.lat" in src.name:
            y1 = int(h * 0.82)
        if "16936" in src.name:
            x0 = int(w * 0.22)  # skip Kodak chart
        im.crop((x0, y0, x1, y1)).save(dest)
    return dest


def ocr(image: Path, *, model: Path, py: str, kraken: str | None = None) -> str:
    if kraken:
        kraken_bin = kraken
    else:
        cand = Path(py).expanduser().parent / "kraken"
        kraken_bin = str(cand) if cand.is_file() else "/mnt/constantinople/seth/.venv-kraken/bin/kraken"
    out_txt = image.with_suffix(".txt")
    cmd = [kraken_bin, "-i", str(image), str(out_txt),
           "binarize", "segment", "-bl", "ocr", "-m", str(model)]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "")[-240:].replace("\n", " ")
        return f"__OCR_FAIL__ {err}"
    if out_txt.is_file():
        return out_txt.read_text(encoding="utf-8", errors="replace").strip()
    return proc.stdout.strip()


def norm_tokens(text: str) -> set[str]:
    return {t.lower() for t in TOKEN_RE.findall(text)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--images", type=Path, nargs="+", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--model", type=Path, required=True)
    ap.add_argument("--py", default="/mnt/constantinople/seth/.venv-kraken/bin/python")
    ap.add_argument("--kraken", default="/mnt/constantinople/seth/.venv-kraken/bin/kraken")
    args = ap.parse_args()
    out = args.out.expanduser().resolve()
    crop_dir = out / "crops"
    out.mkdir(parents=True, exist_ok=True)

    rows = []
    for src in args.images:
        src = src.expanduser().resolve()
        crop = crop_page(src, crop_dir / f"{src.stem}.png")
        text = ocr(crop, model=args.model.expanduser().resolve(), py=args.py, kraken=args.kraken)
        if text.startswith("__OCR_FAIL__"):
            toks: set[str] = set()
            gold = GOLD.get(src.stem, [])
            hit, miss = [], list(gold)
        else:
            toks = norm_tokens(text)
            gold = GOLD.get(src.stem, [])
            hit = [g for g in gold if g in toks or any(g in t for t in toks)]
            miss = [g for g in gold if g not in hit]
        nums = [t for t in TOKEN_RE.findall(text) if t.isdigit() or re.fullmatch(r"[ivxlcdm]+", t, re.I)]
        rec = {
            "stem": src.stem,
            "n_gold": len(gold),
            "n_hit": len(hit),
            "n_miss": len(miss),
            "gold_recall": round(len(hit) / max(1, len(gold)), 3),
            "n_numish": len(nums),
            "hits": " ".join(hit),
            "misses": " ".join(miss),
            "text": text.replace("\t", " ").replace("\n", " | ")[:500],
        }
        rows.append(rec)
        print(f"{src.stem}  recall={rec['gold_recall']} hit={rec['hits']!r} miss={rec['misses']!r} nums={rec['n_numish']}")

    tsv = out / "trusted_cell_htr.tsv"
    fields = ["stem", "n_gold", "n_hit", "n_miss", "gold_recall", "n_numish", "hits", "misses", "text"]
    with tsv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {tsv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
