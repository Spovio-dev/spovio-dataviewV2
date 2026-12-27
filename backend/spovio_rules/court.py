"""Court geometry (REGLES_CALCUL_PADEL.md section 2, FIP "The Court")."""

from __future__ import annotations

from spovio_metrics.constants import COURT_LENGTH, COURT_WIDTH, NET_Y

from .settings import RulesSettings

SERVICE_LINE_M = 6.95  # from the net
CENTRE_X = COURT_WIDTH / 2
BACK_GLASS_M = 3.0  # back walls: glass up to 3 m, mesh up to 4 m
BACK_HEIGHT_M = 4.0


def half(y: float) -> str:
    """'low' (y < 10) or 'high'."""
    return "low" if y < NET_Y else "high"


def other(h: str) -> str:
    return "high" if h == "low" else "low"


def is_right_of(x: float, h: str) -> bool:
    """Facing the net, a player of the low half has his right at small x."""
    return x < CENTRE_X if h == "low" else x > CENTRE_X


def in_court(x: float, y: float, tol: float = 0.0) -> bool:
    return -tol <= x <= COURT_WIDTH + tol and -tol <= y <= COURT_LENGTH + tol


def clamp_to_court(x: float, y: float) -> tuple[float, float]:
    """A bounce placed beyond a wall with no exit before it: at the wall's foot (D8)."""
    return min(max(x, 0.0), COURT_WIDTH), min(max(y, 0.0), COURT_LENGTH)


def in_service_box(x: float, y: float, server_x: float, server_half: str, tol: float = 0.0) -> bool:
    """The diagonal box: other half, within the service line, other side of
    the centre line from the server; lines are good [R6.5, R7.1.c]."""
    if half(y) == server_half:
        return False
    if abs(y - NET_Y) > SERVICE_LINE_M + tol:
        return False
    if not (-tol <= x <= COURT_WIDTH + tol):
        return False
    if server_x < CENTRE_X:
        return x >= CENTRE_X - tol
    return x <= CENTRE_X + tol


def wall_side(event: str, y: float) -> str:
    """Half whose wall the ball touched."""
    if event == "wall_Y0":
        return "low"
    if event == "wall_Y20":
        return "high"
    return half(y)


def wall_material(event: str, y: float, z: float, settings: RulesSettings) -> str:
    """'glass' or 'mesh' for a wall contact (2: walls, by court variant)."""
    if event in ("wall_Y0", "wall_Y20"):
        return "glass" if z <= BACK_GLASS_M else "mesh"
    d = min(y, COURT_LENGTH - y)  # distance to the nearest back wall
    if d > 4:
        return "mesh"
    if settings.wall_variant == 1 and d > 2:
        return "glass" if z <= 2.0 else "mesh"
    return "glass" if z <= 3.0 else "mesh"


def enclosure_height(wall: str, y: float, settings: RulesSettings) -> float:
    """Height of the enclosure (wall + mesh) where the ball crosses it."""
    if wall in ("Y0", "Y20"):
        return BACK_HEIGHT_M
    d = min(y, COURT_LENGTH - y)
    if settings.wall_variant == 1:
        return 4.0 if d <= 4 else 3.0
    return 4.0 if d <= 2 else 3.0


def crossed_wall(x: float, y: float) -> str | None:
    """Which wall a point beyond the perimeter lies behind."""
    if y < 0:
        return "Y0"
    if y > COURT_LENGTH:
        return "Y20"
    if x < 0:
        return "X0"
    if x > COURT_WIDTH:
        return "X10"
    return None
