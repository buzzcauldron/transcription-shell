"""Page-level table score: ruled-grid heuristic plus optional DocLay Table.

A page is a table page when the image has a grid *or* DocLay reports a
large Table box. That flag is what the computus measure was missing on
Karlsruhe 229 / CCCC 422 / Pal. lat. 495 — raw HTR of those pages has
zero technical tokens.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image

from transcriber_shell.tables.grid import GridEstimate, estimate_grid


@dataclass(frozen=True)
class PageTableScore:
    path: str
    is_table: bool
    table_frac: float
    grid: GridEstimate
    n_doclay_tables: int = 0
    doclay_table_frac: float = 0.0
    n_doclay_text: int = 0
    doclay_text_frac: float = 0.0
    n_doclay_figures: int = 0
    doclay_figure_frac: float = 0.0
    table_bboxes: list[tuple[int, int, int, int]] = field(default_factory=list)
    backend: str = "grid"
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["grid_score"] = self.grid.score
        d["n_rows"] = self.grid.n_rows
        d["n_cols"] = self.grid.n_cols
        d["n_hlines"] = self.grid.n_hlines
        d["n_vlines"] = self.grid.n_vlines
        d["table_bboxes"] = [list(b) for b in self.table_bboxes]
        return d


def is_table_page(
    grid: GridEstimate,
    *,
    doclay_table_frac: float = 0.0,
    min_doclay_frac: float = 0.12,
) -> bool:
    if grid.is_table:
        return True
    if doclay_table_frac >= min_doclay_frac:
        return True
    # Near-miss grid + any DocLay Table box: still a table page.
    if grid.score >= 0.30 and grid.n_rows >= 4 and grid.n_cols >= 3 and doclay_table_frac > 0:
        return True
    return False


def _doclay_layout(image_path: Path, *, device: str = "cpu",
                   model=None) -> dict[str, Any]:
    empty = {
        "n_tables": 0, "table_frac": 0.0,
        "n_text": 0, "text_frac": 0.0,
        "n_figures": 0, "figure_frac": 0.0,
        "bboxes": [], "warnings": [],
    }
    try:
        from transcriber_shell.figures.doclay import detect_figures
    except ImportError as e:
        empty["warnings"] = [f"doclay import failed: {e}"]
        return empty
    try:
        report = detect_figures(
            image_path,
            classes_of_interest=("Table", "Text", "List-item", "Picture", "Figure"),
            min_confidence=0.25,
            min_area_frac=0.02,
            device=device,
            model=model,
        )
    except Exception as e:  # YOLO/HF missing is expected on CPU-only hosts
        empty["warnings"] = [f"doclay unavailable: {e}"]
        return empty
    try:
        with Image.open(image_path) as im:
            area = float(max(1, im.size[0] * im.size[1]))
    except OSError:
        empty["warnings"] = ["could not read image for area"]
        return empty

    def _frac(figs: list) -> float:
        if not figs:
            return 0.0
        return float(min(1.0, sum(
            max(0, (b[2] - b[0]) * (b[3] - b[1])) for b in (f.bbox for f in figs)
        ) / area))

    from transcriber_shell.figures.doclay import FIGURE_LABELS, TABLE_LABELS, TEXT_LABELS

    tables = [f for f in report.figures if f.label.lower() in TABLE_LABELS]
    texts = [f for f in report.figures if f.label.lower() in TEXT_LABELS]
    figs = [f for f in report.figures if f.label.lower() in FIGURE_LABELS]
    return {
        "n_tables": len(tables),
        "table_frac": _frac(tables),
        "n_text": len(texts),
        "text_frac": _frac(texts),
        "n_figures": len(figs),
        "figure_frac": _frac(figs),
        "bboxes": [tuple(int(x) for x in t.bbox) for t in tables],
        "warnings": list(report.warnings),
    }


def score_page(
    image_path: Path,
    *,
    use_doclay: bool = False,
    device: str = "cpu",
    model=None,
    combine_grid: bool = True,
) -> PageTableScore:
    """Score one page image. ``use_doclay`` needs ``transcriber-shell[figures]``.

    Pass a preloaded YOLO ``model`` when scoring a job. Reloading weights
    per page is how a 450-page run would take hours.
    ``combine_grid=False`` records the grid but decides ``is_table`` from
    DocLay only — use that while calibrating against a collectarium.
    """
    path = Path(image_path).expanduser().resolve()
    warnings: list[str] = []
    with Image.open(path) as im:
        grid = estimate_grid(im)
    n_dt, dt_frac = 0, 0.0
    n_tx, tx_frac = 0, 0.0
    n_fg, fg_frac = 0, 0.0
    bboxes: list[tuple[int, int, int, int]] = []
    backend = "grid"
    if use_doclay:
        lay = _doclay_layout(path, device=device, model=model)
        n_dt = int(lay["n_tables"])
        dt_frac = float(lay["table_frac"])
        n_tx = int(lay["n_text"])
        tx_frac = float(lay["text_frac"])
        n_fg = int(lay["n_figures"])
        fg_frac = float(lay["figure_frac"])
        bboxes = list(lay["bboxes"])
        warnings.extend(lay["warnings"])
        backend = "grid+doclay" if n_dt or not lay["warnings"] else "grid"
    if combine_grid:
        flag = is_table_page(grid, doclay_table_frac=dt_frac)
    else:
        flag = dt_frac >= 0.12
    table_frac = max(grid.score, dt_frac) if combine_grid else dt_frac
    return PageTableScore(
        path=str(path),
        is_table=flag,
        table_frac=round(table_frac, 3),
        grid=grid,
        n_doclay_tables=n_dt,
        doclay_table_frac=round(dt_frac, 3),
        n_doclay_text=n_tx,
        doclay_text_frac=round(tx_frac, 3),
        n_doclay_figures=n_fg,
        doclay_figure_frac=round(fg_frac, 3),
        table_bboxes=bboxes,
        backend=backend,
        warnings=warnings,
    )


def load_doclay_model(model_path_or_repo: str | None = None):
    """Load YOLO once. Returns None if ultralytics/HF is missing."""
    try:
        from transcriber_shell.figures.doclay import DEFAULT_MODEL_REPO, load_model
    except ImportError:
        return None
    try:
        return load_model(model_path_or_repo or DEFAULT_MODEL_REPO)
    except Exception:
        return None


def score_pages(
    image_paths: list[Path],
    *,
    use_doclay: bool = False,
    device: str = "cpu",
    combine_grid: bool = True,
    model=None,
) -> list[PageTableScore]:
    """Score many pages. Loads YOLO at most once."""
    if use_doclay and model is None:
        model = load_doclay_model()
        if model is None:
            use_doclay = False
    return [
        score_page(
            p,
            use_doclay=use_doclay,
            device=device,
            model=model,
            combine_grid=combine_grid,
        )
        for p in image_paths
    ]
