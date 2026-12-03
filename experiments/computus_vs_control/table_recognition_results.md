# Table recognition, four-book pass (2026-10-02)

DocLay = `doclayout_yolo.YOLOv10` on local
`/mnt/constantinople/seth/layout_training/doclayout_yolo_docstructbench_imgsz1024.pt`
(DocStructBench classes: title / plain text / figure / table / …).
Weights loaded once. `is_table` from DocLay table-frac only; grid recorded separately.

## Book totals

| book | pages | DocLay table>0 | DocLay ≥0.12 | grid_is_table | max table-run |
|---|---:|---:|---:|---:|---:|
| Karlsruhe Aug.perg.229 | 450 | 2 | 2 | 417 | 1 |
| CSG 349 | 137 | 0 | 0 | 103 | 0 |
| CCCC 422 | 596 | 0 | 0 | 477 | 0 |
| Pal. lat. 495 | 629 | 0 | 0 | 126 | 0 |

Karlsruhe hits are false positives (Kodak colour chart on 16936; damaged board on 16956).

## Eye labels (43 pages)

9 Easter-grid (all catalogue spans: CCCC 41–45, Pal. 279v–281r),
6 saints’ kalendar, 26 prose, 1 blank, 1 other.
There are not 20 Easter-grid pages in these four books’ known table spans.

DocLay table-frac > 0 on **0/9** Easter-grid pages and **0/8** CSG 349 pages.
Grid fires on CCCC 41–44 (true) and also on CCCC 46–47 (OE prose) and most of 349.

## Threshold

Any DocLay table-frac cutoff ≥ 0.01 keeps CSG 349 at zero and also
drops every true Easter table. No cutoff recovers CCCC 41–45 or Pal. 279v–281r.
Do not fold DocLay Table or the ruling heuristic into the official measure.

## Cell HTR (Kraken r7, baseline segment, no LLM)

DocLay Table boxes were empty on the gold grids, so crops are margin
trims of the 9 eye-trusted Easter pages. Two CSG 349 prose pages are
negative controls only. Column order is collapsed by line HTR; the
check is token recovery against gold read from the page image.

| page | gold | recovered | ok |
|---|---|---|---|
| CCCC 041 | kl / apr / non / paschal | kl, apr, non, paSchał | yes |
| CCCC 042 | row labels i–xix | i, ii, iii, xix | yes |
| CCCC 044 | year lxi; k.apr | lxi, kapr, idap | yes |
| CCCC 044 | Nulle | not read | no |
| CCCC 045 | k.apr (partial table) | kapr, apr | yes |
| Pal. 279v | circulus 22; 931 nulle; id.ap | CIRCULUS DION; deccc xxxi nulle; idap | yes |
| Pal. 280r | circulus 23; dcccl; k.ap; Otto rex | cirexlus; dccccl xiiimullei; k ap; Otto rex | yes (garbled) |
| Pal. 280v | circulus 24; Nulla | OUARTUS CIRCULUS; Nulla; dccc lxuiiii | yes |
| Pal. 281r | circulus 25; nullae | quintus cirexlus; nullae | yes |
| CSG 349 p.20 | no computus tokens | collect prose; 0/4 schema hits | yes (neg) |
| CSG 349 p.40 | no computus tokens | collect prose; 0/4 schema hits | yes (neg) |

Every catalogue Easter-grid page yields computus schema or dates.
CSG 349 does not. Karlsruhe 229 still has no trusted table crop.
Do not fold DocLay Table or this HTR into the official measure.
