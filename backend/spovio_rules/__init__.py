"""Second scoring engine: the padel rules applied to the AI events.

Rules: REGLES_CALCUL_PADEL.md v2.1 (copy in this folder).  Used by
spovio_metrics.compute_all(csvs, engine="rules"); the JSON is the same as
the default engine's, plus an ``analytics.rules`` block.
"""

from .match import MatchResult, play_match
from .settings import RulesSettings

__all__ = ["MatchResult", "RulesSettings", "play_match"]
