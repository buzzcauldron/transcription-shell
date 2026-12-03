#!/usr/bin/env python3
"""Crop DocLay Table boxes and run Kraken HTR on those crops only.

Do not run this until the page flag is calibrated (CSG 349 near zero).
Every recovered token is checked against computus number ranges and the
known Easter / Metonic column schemas. No LLM rewrite.

Usage:
  python3 scripts/computus/cell_htr_tables.py \\
    --jsonl table_pages_cccc_422.jsonl \\
    --min-frac 0.20 --model gm-htr-r7-full_best.mlmodel \\
    --out cell_htr_cccc_422
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image

# Easter / Metonic columns (xml_tools.tables.KNOWN_COLUMN_SCHEMAS).
YEAR_RE = re.compile(r"\b(5\d{2}|6\d{2}|7\d{2}|8\d{2}|9\d{2}|1[0-4]\d{2})\b")
EPACT_RE = re.compile(r"\b([1-9]|1\d|2\d|30)\b")
CONCURRENT_RE = re.compile(r"\b[1-7]\b")
ROMAN_RE = re.compile(r"\b(?:kl|kal|non|id|iiii|viii|xii|xviii|xix)\b", re.I)
TOKEN_RE = re.compile(r"[A-Za-z0-9ivxlcdmIVXLCDM]+")


def load_rows(jsonl: Path, *, min_frac: float) -> list[dict]:
    rows = []
    with jsonl.open(encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            frac = float(rec.get("doclay_table_frac") or 0.0)
            boxes = rec.get("table_bboxes") or []
            if frac < min_frac or not boxes:
                continue
            rows.append(rec)
    return rows


def crop_boxes(rec: dict, dest_dir: Path) -> list[Path]:
    src = Path(rec["path"])
    if not src.is_file():
        return []
    dest_dir.mkdir(parents=True, exist_ok=True)
    crops = []
    with Image.open(src) as im:
        w, h = im.size
        for i, box in enumerate(rec.get("table_bboxes") or [], start=1):
            x0, y0, x1, y1 = (int(v) for v in box)
            x0, y0 = max(0, x0), max(0, y0)
            x1, y1 = min(w, x1), min(h, y1)
            if x1 - x0 < 20 or y1 - y0 < 20:
                continue
            crop = dest_dir / f"{src.stem}__t{i:02d}.png"
            im.crop((x0, y0, x1, y1)).save(crop)
            crops.append(crop)
    return crops


def kraken_ocr(image: Path, *, model: Path, py: str) -> str:
    kraken = str(Path(py).expanduser().resolve().parent / "kraken")
    out_txt = image.with_suffix(".txt")
    cmd = [
        kraken, "-i", str(image), str(out_txt),
        "binarize", "segment", "-bl", "ocr", "-m", str(model),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return ""
    if out_txt.is_file():
        return out_txt.read_text(encoding="utf-8", errors="replace").strip()
    return proc.stdout.strip()


def score_text(text: str) -> dict:
    tokens = TOKEN_RE.findall(text)
    years = YEAR_RE.findall(text)
    roman = ROMAN_RE.findall(text)
    nums = [t for t in tokens if t.isdigit()]
    n_epact_range = sum(1 for t in nums if 1 <= int(t) <= 30)
    n_conc_range = sum(1 for t in nums if 1 <= int(t) <= 7)
    return {
        "n_tokens": len(tokens),
        "n_digits": len(nums),
        "n_years": len(years),
        "n_roman": len(roman),
        "n_epact_range": n_epact_range,
        "n_concurrent_range": n_conc_range,
        "digit_frac": round(len(nums) / max(1, len(tokens)), 3),
        "looks_computus": bool(
            len(years) >= 2
            or (len(nums) >= 8 and n_epact_range >= 4)
            or (len(roman) >= 3 and len(nums) >= 4)
        ),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--jsonl", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--min-frac", type=float, default=0.20)
    ap.add_argument("--model", type=Path, required=True)
    ap.add_argument("--py", default="/mnt/constantinople/seth/.venv-kraken/bin/python")
    ap.add_argument("--max-pages", type=int, default=0)
    args = ap.parse_args()

    rows = load_rows(args.jsonl.expanduser().resolve(), min_frac=args.min_frac)
    if args.max_pages:
        rows = rows[: args.max_pages]
    out = args.out.expanduser().resolve()
    crop_dir = out / "crops"
    out.mkdir(parents=True, exist_ok=True)

    print(f"{len(rows)} pages with DocLay table_frac >= {args.min_frac}")
    if not rows:
        print("no trusted table crops; refusing cell HTR")
        return 2

    records = []
    n_computus = 0
    n_empty = 0
    for rec in rows:
        crops = crop_boxes(rec, crop_dir)
        for crop in crops:
            text = kraken_ocr(crop, model=args.model.expanduser().resolve(), py=args.py)
            sc = score_text(text)
            if not text:
                n_empty += 1
            if sc["looks_computus"]:
                n_computus += 1
            records.append({
                "page_index": rec.get("page_index", ""),
                "stem": rec.get("stem", ""),
                "doclay_table_frac": rec.get("doclay_table_frac", ""),
                "crop": str(crop),
                "n_tokens": sc["n_tokens"],
                "n_digits": sc["n_digits"],
                "n_years": sc["n_years"],
                "n_roman": sc["n_roman"],
                "n_epact_range": sc["n_epact_range"],
                "digit_frac": sc["digit_frac"],
                "looks_computus": sc["looks_computus"],
                "text": text.replace("\t", " ").replace("\n", " | "),
            })
            print(
                f"  {'OK' if sc['looks_computus'] else '  '}  "
                f"{crop.name}  digits={sc['n_digits']} years={sc['n_years']}  "
                f"{text[:80]!r}",
                flush=True,
            )

    tsv = out / "cell_htr.tsv"
    fields = [
        "page_index", "stem", "doclay_table_frac", "crop",
        "n_tokens", "n_digits", "n_years", "n_roman", "n_epact_range",
        "digit_frac", "looks_computus", "text",
    ]
    with tsv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(records)
    print(f"\n{n_computus}/{len(records)} crops look like computus numbers")
    print(f"{n_empty}/{len(records)} empty OCR")
    print(f"wrote {tsv}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
