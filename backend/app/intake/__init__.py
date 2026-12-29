"""Turn whatever Adaption returned into rows of (id, prompt, original answer, adapted answer)."""
from .detect import NeedsChoice, NoOriginals, analyse, build_rows, missing_rows  # noqa: F401
from .read import BadFile, read_table  # noqa: F401
