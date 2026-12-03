"""Table detection and coarse grid recognition for computus pages.

Word HTR of Easter tables does not emit ``epacta`` / ``embolismus``. The
layout signal has to come from the *image*: ruled grids and DocLay Table
boxes. A consecutive run of table pages is then a computus-quire vote
even when the technical lexicon is empty.

See ``recognize.score_page`` and ``scripts/computus/score_table_pages.py``.
"""

from transcriber_shell.tables.grid import GridEstimate, estimate_grid
from transcriber_shell.tables.recognize import (
    PageTableScore,
    is_table_page,
    load_doclay_model,
    score_page,
    score_pages,
)

__all__ = [
    "GridEstimate",
    "PageTableScore",
    "estimate_grid",
    "is_table_page",
    "load_doclay_model",
    "score_page",
    "score_pages",
]
