#!/usr/bin/env python3
"""Stratified page sample for eye-labeling table vs prose.

Reads the four-book DocLay TSVs, takes high / mid / low doclay_table_frac
pages from each book, copies images, writes a worksheet.

Usage:
  python3 scripts/computus/sample_table_labels.py \\
    --results results_2026-09-16 --out labels/table_page_sample
"""
from __future__ import annotations

import argparse
import csv
import shutil
from pathlib import Path


BOOKS = (
    "blb_aug_perg_229",
    "csg_0349",
    "cccc_422",
    "pal_lat_495",
)


def _read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def _frac(row: dict[str, str]) -> float:
    try:
        return float(row.get("doclay_table_frac") or 0.0)
    except ValueError:
        return 0.0


def _pick(rows: list[dict[str, str]], n: int, *, reverse: bool) -> list[dict[str, str]]:
    ranked = sorted(rows, key=_frac, reverse=reverse)
    seen: set[str] = set()
    out: list[dict[str, str]] = []
    for r in ranked:
        stem = r.get("stem") or ""
        if stem in seen:
            continue
        seen.add(stem)
        out.append(r)
        if len(out) >= n:
            break
    return out


def sample_book(rows: list[dict[str, str]], *, n_high: int, n_low: int, n_mid: int) -> list[dict[str, str]]:
    high = _pick(rows, n_high, reverse=True)
    used = {r["stem"] for r in high}
    rest = [r for r in rows if r.get("stem") not in used]
    low = _pick(rest, n_low, reverse=False)
    used |= {r["stem"] for r in low}
    mid_pool = [r for r in rest if r.get("stem") not in used]
    mid_pool.sort(key=lambda r: abs(_frac(r) - 0.12))
    mid = mid_pool[:n_mid]
    picked = high + low + mid
    picked.sort(key=lambda r: int(r.get("page_index") or 0))
    return picked


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--results", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--n-high", type=int, default=4)
    ap.add_argument("--n-low", type=int, default=4)
    ap.add_argument("--n-mid", type=int, default=2)
    args = ap.parse_args()
    results = args.results.expanduser().resolve()
    out = args.out.expanduser().resolve()
    img_dir = out / "pages"
    img_dir.mkdir(parents=True, exist_ok=True)

    worksheet: list[dict[str, str]] = []
    for slug in BOOKS:
        tsv = results / f"table_pages_{slug}.tsv"
        if not tsv.is_file():
            print(f"MISSING {tsv}")
            continue
        rows = _read_tsv(tsv)
        picked = sample_book(rows, n_high=args.n_high, n_low=args.n_low, n_mid=args.n_mid)
        print(f"{slug}: sampled {len(picked)} / {len(rows)}")
        for r in picked:
            src = Path(r["path"])
            dest_name = f"{slug}__{int(r['page_index']):04d}__{src.name}"
            dest = img_dir / dest_name
            if src.is_file():
                shutil.copy2(src, dest)
            worksheet.append({
                "book": slug,
                "page_index": r.get("page_index", ""),
                "stem": r.get("stem", ""),
                "doclay_table_frac": r.get("doclay_table_frac", ""),
                "n_doclay_tables": r.get("n_doclay_tables", ""),
                "grid_is_table": r.get("grid_is_table", ""),
                "grid_score": r.get("grid_score", ""),
                "n_hlines": r.get("n_hlines", ""),
                "n_vlines": r.get("n_vlines", ""),
                "gold_label": "",
                "gold_notes": "",
                "image": str(dest),
                "source": r.get("path", ""),
            })

    sheet = out / "table_page_labels.worksheet.tsv"
    fields = [
        "book", "page_index", "stem", "gold_label", "gold_notes",
        "doclay_table_frac", "n_doclay_tables",
        "grid_is_table", "grid_score", "n_hlines", "n_vlines",
        "image", "source",
    ]
    with sheet.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(worksheet)
    print(f"wrote {sheet}")
    print(f"copied {sum(1 for p in img_dir.iterdir() if p.is_file())} images to {img_dir}")
    print("gold_label: easter_grid | other_table | prose | blank | other")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
