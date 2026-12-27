"""Per-match settings of the rules engine (REGLES_CALCUL_PADEL.md v2.1).

Every setting has a default; a match can override them with a
``rules_settings.json`` file next to its CSVs, for example::

    {"deuce_format": "golden", "third_set": "super_tiebreak",
     "wall_variant": 2, "outside_play": false,
     "doors": [{"wall": "X10", "from_y": 9.0, "to_y": 11.0, "height_m": 2.0}],
     "set_scores": [[6, 4], [3, 6]]}
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

DEUCE_FORMATS = ("advantage", "golden", "star")
THIRD_SETS = ("normal", "super_tiebreak", "tiebreak7")
SETTINGS_FILE = "rules_settings.json"


@dataclass(frozen=True)
class Door:
    """An opening in a side wall (X0 or X10), between two y, up to a height."""

    wall: str
    from_y: float
    to_y: float
    height_m: float = 2.0

    def lets_through(self, wall: str, y: float, z: float) -> bool:
        return wall == self.wall and self.from_y <= y <= self.to_y and z <= self.height_m


@dataclass(frozen=True)
class RulesSettings:
    # None: detected from the length of the games (3.2); else forced (manual)
    deuce_format: str | None = None
    third_set: str = "normal"
    # FIP side walls: 1 = glass 3 m for 2 m then 2 m for 2 m; 2 = 3 m for 4 m
    wall_variant: int = 1
    outside_play: bool = False
    # Door positions differ between clubs: none known means no door exit
    doors: tuple[Door, ...] = ()
    # Set scores typed by hand, team A first: shown in production (3.5)
    set_scores: tuple[tuple[int, int], ...] | None = None
    # Count the serves the AI labels "warm-up" (default: they are not points)
    include_warmup: bool = False
    # Tolerances on lines: fixed after the 3D error is measured (correction 10)
    line_tolerance_m: float = 0.0
    errors: tuple[str, ...] = field(default=(), compare=False)

    @classmethod
    def from_dict(cls, data: dict | None) -> RulesSettings:
        """Settings from a dict (JSON file or API), unknown values reported."""
        data = dict(data or {})
        errors: list[str] = []
        kwargs: dict = {}
        fmt = data.get("deuce_format")
        if fmt is not None:
            if fmt in DEUCE_FORMATS:
                kwargs["deuce_format"] = fmt
            else:
                errors.append(f"deuce_format {fmt!r}: {', '.join(DEUCE_FORMATS)}")
        third = data.get("third_set")
        if third is not None:
            if third in THIRD_SETS:
                kwargs["third_set"] = third
            else:
                errors.append(f"third_set {third!r}: {', '.join(THIRD_SETS)}")
        variant = data.get("wall_variant")
        if variant is not None:
            if variant in (1, 2):
                kwargs["wall_variant"] = variant
            else:
                errors.append(f"wall_variant {variant!r}: 1 or 2")
        for key in ("outside_play", "include_warmup"):
            if key in data:
                kwargs[key] = bool(data[key])
        if "line_tolerance_m" in data:
            kwargs["line_tolerance_m"] = float(data["line_tolerance_m"])
        doors = []
        for d in data.get("doors") or []:
            try:
                doors.append(Door(str(d["wall"]), float(d["from_y"]), float(d["to_y"]),
                                  float(d.get("height_m", 2.0))))
            except (KeyError, TypeError, ValueError):
                errors.append(f"door {d!r}: wall, from_y, to_y (height_m)")
        kwargs["doors"] = tuple(doors)
        scores = data.get("set_scores")
        if scores:
            try:
                kwargs["set_scores"] = tuple((int(a), int(b)) for a, b in scores)
            except (TypeError, ValueError):
                errors.append(f"set_scores {scores!r}: [[6, 4], [3, 6]]")
        return cls(**kwargs, errors=tuple(errors))

    @classmethod
    def for_match(cls, match_dir: str | Path) -> RulesSettings:
        path = Path(match_dir) / SETTINGS_FILE
        if not path.exists():
            return cls()
        try:
            return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:
            return cls(errors=(f"{SETTINGS_FILE}: {exc}",))
