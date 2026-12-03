#!/usr/bin/env python3
"""Score every page image in a job for Easter-table geometry.

Word HTR of Karlsruhe 229 / CCCC 422 / Pal. lat. 495 has zero ``epacta``.
This pass looks at the *image*: ruled grid + optional DocLay Table boxes.
A consecutive run of table pages is the missing computus-quire vote.

Usage:
  python3 scripts/computus/score_table_pages.py --job /path/to/job
  python3 scripts/computus/score_table_pages.py --images /path/to/pages --out table_pages.tsv
  python3 scripts/computus/score_table_pages.py --job JOB --doclay   # needs [figures]
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "src"))

from transcriber_shell.tables.recognize import (  # noqa: E402
    load_doclay_model,
    score_page,
)

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp"}
PAGE_DIRS = (
    "01_pages_2500", "01_pages", "01_images",
    "00_sources", "pages", "images",
)


def discover_images(root: Path) -> list[Path]:
    if root.is_file() and root.suffix.lower() in IMAGE_EXTS:
        return [root]
    for sub in PAGE_DIRS:
        d = root / sub
        if d.is_dir():
            hits = sorted(p for p in d.rglob("*") if p.suffix.lower() in IMAGE_EXTS)
            if hits:
                return hits
    return sorted(p for p in root.rglob("*") if p.suffix.lower() in IMAGE_EXTS)


def max_run(flags: list[bool]) -> int:
    best = cur = 0
    for f in flags:
        if f:
            cur += 1
            best = max(best, cur)
        else:
            cur = 0
    return best


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--job", type=Path, help="Job directory (looks in 01_pages, …)")
    ap.add_argument("--images", type=Path, help="Directory or single image")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--doclay", action="store_true",
                    help="Also run DocLay Table detection (needs ultralytics)")
    ap.add_argument("--doclay-only", action="store_true",
                    help="Decide is_table from DocLay frac only (grid still recorded)")
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--weights", type=Path, default=None,
                    help="Local YOLO .pt (skips HuggingFace)")
    ap.add_argument("--limit", type=int, default=0)
    args = ap.parse_args()
    root = args.images or args.job
    if root is None:
        raise SystemExit("pass --job or --images")
    root = root.expanduser().resolve()
    images = discover_images(root)
    if args.limit:
        images = images[: args.limit]
    if not images:
        raise SystemExit(f"no images under {root}")

    out = args.out
    if out is None:
        dest_dir = root if root.is_dir() else root.parent
        if args.job:
            dest_dir = args.job.expanduser().resolve()
        out = dest_dir / "table_pages.tsv"
    out = out.expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    jsonl = out.with_suffix(".jsonl")

    model = None
    if args.doclay:
        weights = str(args.weights) if args.weights else None
        model = load_doclay_model(weights)
        if model is None:
            print("WARNING: DocLay requested but YOLO did not load; grid only",
                  file=sys.stderr)

    rows = []
    combine_grid = not args.doclay_only
    n = len(images)
    for i, path in enumerate(images, start=1):
        rec = score_page(
            path,
            use_doclay=args.doclay and model is not None,
            device=args.device,
            model=model,
            combine_grid=combine_grid,
        )
        d = rec.to_dict()
        d["page_index"] = i
        d["stem"] = path.stem
        d["grid_is_table"] = rec.grid.is_table
        d["doclay_is_table"] = rec.doclay_table_frac >= 0.12
        rows.append(d)
        if i == 1 or i == n or i % 25 == 0 or rec.is_table:
            mark = "TABLE" if rec.is_table else "     "
            print(
                f"  {mark}  {i:>4}/{n}  dt={rec.doclay_table_frac:5.2f}  "
                f"grid={rec.grid.score:5.2f}  r{rec.grid.n_rows:<3}c{rec.grid.n_cols:<3}  "
                f"{path.name}",
                flush=True,
            )

    fields = [
        "page_index", "stem", "is_table", "table_frac",
        "grid_is_table", "grid_score",
        "n_rows", "n_cols", "n_hlines", "n_vlines",
        "doclay_is_table", "n_doclay_tables", "doclay_table_frac",
        "n_doclay_text", "doclay_text_frac",
        "n_doclay_figures", "doclay_figure_frac",
        "backend", "path",
    ]
    with out.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t", extrasaction="ignore",
                           lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    with jsonl.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    flags = [bool(r["is_table"]) for r in rows]
    n_tab = sum(flags)
    run = max_run(flags)
    grid_flags = [bool(r["grid_is_table"]) for r in rows]
    dt_flags = [bool(r["doclay_is_table"]) for r in rows]
    print(f"\n{n_tab}/{len(rows)} is_table  max_run={run}  (combine_grid={combine_grid})")
    print(f"  grid-only   {sum(grid_flags)}/{len(rows)}  max_run={max_run(grid_flags)}")
    print(f"  doclay>=0.12 {sum(dt_flags)}/{len(rows)}  max_run={max_run(dt_flags)}")
    if run >= 2:
        print("  consecutive-run: computus_quire candidate (layout, not lexicon)")
    else:
        print("  no table-page run ≥ 2")
    print(f"wrote {out}")
    print(f"wrote {jsonl}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
