"""The AI's serves, each with the ball events and hits that follow it."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from spovio_metrics.constants import FPS, PLAYER_TEAM, SERVE_HIT_LEAD_S
from spovio_metrics.events import EventSeq, FrameIndex

from . import court
from .settings import RulesSettings

# A wall event this close to a perimeter crossing is the contact itself (D8)
WALL_CONTACT_FRAMES = 2
# The next server bounces the ball before serving: such a bounce, in the
# last PRE_SERVE_S before his serve and near him, belongs to no point
PRE_SERVE_S = 2.0
PRE_SERVE_NEAR_M = 1.5


@dataclass
class Ev:
    """One event after a serve: hit, bounce, cross (net crossing), net (net
    touch), wall or exit (the ball leaves the enclosure, over it or by a door)."""

    kind: str
    frame: float
    pos: int = -1  # position in the EventSeq, -1 for an exit
    x: float = math.nan
    y: float = math.nan
    z: float = math.nan
    player: str = ""
    team: str = ""
    side: str = ""  # half where it happens ("low" / "high")
    material: str = ""  # walls: "glass" / "mesh"
    how: str = ""  # exits: "over" / "door"; bounces: "clamped" (D8)
    wall: str = ""  # exits: wall crossed (X0, X10, Y0, Y20)


@dataclass
class Serve:
    idx: int
    frame: float
    server: str
    team: str
    side: str  # "right" / "left" of the server
    server_half: str
    server_x: float
    rally: int
    hit_pos: int | None
    events: list[Ev] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def _num(df: pd.DataFrame, col: str) -> np.ndarray:
    if col not in df.columns:
        return np.full(len(df), np.nan)
    return pd.to_numeric(df[col], errors="coerce").to_numpy(dtype=float)


def side_of_server(team: str, side: str) -> str | None:
    """The AI's serve side is the image side: the far team faces the camera
    (its left is the server's right), the near team has its back to it."""
    if team not in ("far", "near") or side not in ("left", "right"):
        return None
    right = (team == "far" and side == "left") or (team == "near" and side == "right")
    return "right" if right else "left"


def match_serves(serves: pd.DataFrame | None, settings: RulesSettings) -> pd.DataFrame:
    """The serves of the match, in time order (warm-up left out by default)."""
    if serves is None or serves.empty or "frame_hit" not in serves.columns:
        return pd.DataFrame(columns=["frame_hit", "serve_player", "team", "side"])
    s = serves.copy()
    if "phase" in s.columns and not settings.include_warmup:
        s = s[s["phase"].astype(str) != "warm-up"]
    s["frame_hit"] = pd.to_numeric(s["frame_hit"], errors="coerce")
    s = s[s["frame_hit"].notna()]
    return s.sort_values("frame_hit").reset_index(drop=True)


def find_exits(ball: pd.DataFrame | None, walls: list[float], settings: RulesSettings) -> list[Ev]:
    """Where the ball leaves the enclosure: over it, or through a door, with
    no wall contact at that moment (D8).  Other crossings are 3D errors."""
    if ball is None or ball.empty or not {"X_m", "Y_m", "Z_m", "frame"} <= set(ball.columns):
        return []
    b = ball.sort_values("frame")
    f, x, y, z = (_num(b, c) for c in ("frame", "X_m", "Y_m", "Z_m"))
    outside = (x < 0) | (x > court.COURT_WIDTH) | (y < 0) | (y > court.COURT_LENGTH)
    walls_arr = np.asarray(sorted(walls))
    exits = []
    for i in np.flatnonzero(outside):
        if i > 0 and outside[i - 1] and f[i] - f[i - 1] <= 2:
            continue  # same flight beyond the wall
        wall = court.crossed_wall(x[i], y[i])
        if wall is None or not math.isfinite(z[i]):
            continue
        if len(walls_arr):
            j = np.searchsorted(walls_arr, f[i])
            near = [walls_arr[k] for k in (j - 1, j) if 0 <= k < len(walls_arr)]
            if any(abs(w - f[i]) <= WALL_CONTACT_FRAMES for w in near):
                continue  # the AI saw the wall contact: not an exit
        along = x[i] if wall in ("Y0", "Y20") else y[i]
        if z[i] > court.enclosure_height(wall, along, settings):
            how = "over"
        elif wall in ("X0", "X10") and any(d.lets_through(wall, y[i], z[i]) for d in settings.doors):
            how = "door"
        else:
            continue  # through a wall: a 3D error, not an exit
        exits.append(Ev("exit", float(f[i]), x=float(x[i]), y=float(y[i]), z=float(z[i]),
                        side=court.half(min(max(y[i], 0.0), court.COURT_LENGTH)), how=how, wall=wall))
    return exits


def build_serves(
    hits: pd.DataFrame, seq: EventSeq, fidx: FrameIndex, serves: pd.DataFrame | None,
    ball: pd.DataFrame | None, settings: RulesSettings,
) -> list[Serve]:
    """Every match serve with the events that follow it, up to the next one."""
    s = match_serves(serves, settings)
    z_col = _num(hits, "Z")
    wall_frames = [float(seq.frame[k]) for k in range(seq.n) if str(seq.event[k]).startswith("wall_")]
    exits = find_exits(ball, wall_frames, settings)
    lead = SERVE_HIT_LEAD_S * FPS
    out: list[Serve] = []
    frames = s["frame_hit"].to_numpy(dtype=float)
    for i, row in s.iterrows():
        frame = float(row["frame_hit"])
        server = _player(row.get("serve_player"))
        if server not in PLAYER_TEAM:
            continue
        y_med = fidx.median_y(server, frame - 12, frame + 12)
        near = fidx.window(server, frame - 12, frame + 12)
        x_srv = float(pd.to_numeric(near["x_m"], errors="coerce").median()) if len(near) else math.nan
        s_half = court.half(y_med) if math.isfinite(y_med) else ""
        side_ai = side_of_server(str(row.get("team", "")), str(row.get("side", "")))
        side_pos = None
        if math.isfinite(x_srv) and s_half:
            side_pos = "right" if court.is_right_of(x_srv, s_half) else "left"
        warnings = []
        if side_ai and side_pos and side_ai != side_pos:
            warnings.append(f"{frame / FPS:.1f} s : côté du service {side_ai} pour l'IA, "
                            f"{side_pos} d'après la position de {server}")
        side = side_ai or side_pos or ""
        rally = int(row["rally"]) if "rally" in s.columns and pd.notna(row.get("rally")) else 100000 + int(i)

        # The serve hit: the server's hit recorded around the serve frame
        lo, hi = seq.span(frame - lead - 5, frame + 5)
        hit_pos = next((k for k in range(lo, hi) if seq.is_hit(k) and seq.player[k] == server), None)
        start = seq.frame[hit_pos] if hit_pos is not None else frame
        nxt = frames[i + 1] if i + 1 < len(frames) else math.inf
        nxt_server = _player(s.iloc[i + 1].get("serve_player")) if i + 1 < len(frames) else ""
        nxt_xy = _position(fidx, nxt_server, nxt) if nxt_server else None

        evs: list[Ev] = []
        a, b = seq.span(start, nxt - lead - 1 if math.isfinite(nxt) else math.inf)
        for k in range(a, b):
            if k == hit_pos or seq.frame[k] <= start:
                continue  # the serve hit, and the server's bounce before it
            ev = _event(seq, k, z_col[k] if k < len(z_col) else math.nan, settings)
            if ev is None:
                continue
            if ev.kind == "bounce" and nxt_xy is not None and nxt - ev.frame <= PRE_SERVE_S * FPS \
                    and math.dist((ev.x, ev.y), nxt_xy) <= PRE_SERVE_NEAR_M:
                continue  # the next server bouncing the ball before his serve
            evs.append(ev)
        evs += [e for e in exits if start < e.frame < nxt - lead]
        evs.sort(key=lambda e: (e.frame, e.pos))
        _clamp_bounces(evs)
        out.append(Serve(len(out), frame, server, PLAYER_TEAM[server], side, s_half, x_srv,
                         rally, hit_pos, evs, warnings))
    return out


def _player(v) -> str:
    if isinstance(v, str) and v.startswith("J"):
        return v
    try:
        return f"J{int(float(v))}"
    except (TypeError, ValueError):
        return ""


def _position(fidx: FrameIndex, player: str, frame: float) -> tuple[float, float] | None:
    near = fidx.window(player, frame - 12, frame + 12)
    if not len(near):
        return None
    x = pd.to_numeric(near["x_m"], errors="coerce").median()
    y = pd.to_numeric(near["y_m"], errors="coerce").median()
    return (float(x), float(y)) if math.isfinite(x) and math.isfinite(y) else None


def _event(seq: EventSeq, k: int, z: float, settings: RulesSettings) -> Ev | None:
    name = str(seq.event[k])
    f, x, y = float(seq.frame[k]), float(seq.x[k]), float(seq.y[k])
    if name == "player_hit":
        if not seq.is_hit(k):
            return None
        p = str(seq.player[k])
        # Where the ball is hit; without its position, the hitter's half (a
        # player cannot stand on the other side of the net)
        side = court.half(y) if math.isfinite(y) else str(seq.half[k] or "")
        return Ev("hit", f, k, x, y, z, player=p, team=PLAYER_TEAM[p], side=side)
    if name == "floor_bounce":
        if not (math.isfinite(x) and math.isfinite(y)):
            return None
        return Ev("bounce", f, k, x, y, z, side=court.half(min(max(y, 0.0), court.COURT_LENGTH)))
    if name == "net_crossing":
        return Ev("cross", f, k, x, y, z)
    if name == "net_hit":
        return Ev("net", f, k, x, y, z)
    if name.startswith("wall_"):
        yy = y if math.isfinite(y) else (0.0 if name == "wall_Y0" else 20.0)
        zz = z if math.isfinite(z) else 0.0
        return Ev("wall", f, k, x, yy, zz, side=court.wall_side(name, yy),
                  material=court.wall_material(name, yy, zz, settings), wall=name[5:])
    if name == "ball_out":
        return Ev("exit", f, k, x, y, z, side=court.half(min(max(y, 0.0), court.COURT_LENGTH)
                                                       if math.isfinite(y) else 0.0), how="over")
    return None


def _clamp_bounces(evs: list[Ev]) -> None:
    """A bounce beyond the perimeter with no exit just before it is a 3D
    error: it is put at the foot of the wall, inside the court (D8)."""
    exited = False
    for e in evs:
        if e.kind == "exit":
            exited = True
        elif e.kind in ("hit", "cross"):
            exited = False
        elif e.kind == "bounce" and not court.in_court(e.x, e.y) and not exited:
            e.x, e.y = court.clamp_to_court(e.x, e.y)
            e.side = court.half(e.y)
            e.how = "clamped"
