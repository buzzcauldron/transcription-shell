"""Ruled-grid table detector: Easter tables vs prose pages."""

from pathlib import Path

from PIL import Image, ImageDraw

from transcriber_shell.figures.doclay import FIGURE_LABELS, TABLE_LABELS, TEXT_LABELS
from transcriber_shell.tables.grid import estimate_grid
from transcriber_shell.tables.recognize import is_table_page, score_page


def test_doclay_label_aliases_cover_structbench():
    assert "table" in TABLE_LABELS
    assert "plain text" in TEXT_LABELS
    assert "figure" in FIGURE_LABELS


def _ruled_table(w=420, h=360, rows=8, cols=6) -> Image.Image:
    im = Image.new("RGB", (w, h), (245, 236, 214))
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = 30, 24, w - 20, h - 20
    for i in range(rows + 1):
        y = y0 + i * (y1 - y0) / rows
        d.line([(x0, y), (x1, y)], fill=(20, 20, 20), width=2)
    for j in range(cols + 1):
        x = x0 + j * (x1 - x0) / cols
        d.line([(x, y0), (x, y1)], fill=(20, 20, 20), width=2)
    return im


def _prose_page(w=420, h=360) -> Image.Image:
    im = Image.new("RGB", (w, h), (245, 236, 214))
    d = ImageDraw.Draw(im)
    for i in range(14):
        y = 28 + i * 22
        d.line([(36, y), (w - 48, y)], fill=(70, 70, 70), width=3)
    return im


def test_ruled_grid_is_table():
    g = estimate_grid(_ruled_table())
    assert g.n_rows >= 4
    assert g.n_cols >= 3
    assert g.is_table
    assert is_table_page(g)


def test_prose_lines_are_not_a_table():
    g = estimate_grid(_prose_page())
    assert not g.is_table
    assert not is_table_page(g)


def test_score_page_roundtrip(tmp_path: Path):
    p = tmp_path / "easter.jpg"
    _ruled_table().save(p)
    rec = score_page(p, use_doclay=False)
    assert rec.is_table
    assert rec.backend == "grid"
    d = rec.to_dict()
    assert d["n_rows"] >= 4
    assert d["grid_score"] >= 0.45


def test_doclay_only_flag_ignores_grid(tmp_path: Path):
    p = tmp_path / "easter.jpg"
    _ruled_table().save(p)
    rec = score_page(p, use_doclay=False, combine_grid=False)
    assert rec.grid.is_table
    assert rec.is_table is False
    assert rec.doclay_table_frac == 0.0
