"""What one serve gives: a point, a serve fault, a let, an interrupted rally
or an incoherent one (REGLES_CALCUL_PADEL.md v2.1, sections 4 and 5).

The ball is followed shot by shot.  After a hit by team H the ball is
either still on H's side (A), over the net before bouncing (B), or has
bounced once on the other side (C).  The first decisive event ends the
point; what follows is ignored (correction 5) unless the rally clearly
goes on (D2).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from spovio_metrics.common import _opponent

from . import court
from .settings import RulesSettings
from .timeline import Ev, Serve

# D2: this many alternating hits, each followed by a net crossing, after the
# decisive event mean the rally went on: the decisive event was a detection
# error
PLAY_ON_HITS = 2

STATUS_OF_FAULT = {
    "net": "balle_au_filet", "own_side": "balle_au_filet", "wall": "directe_vitre",
    "mesh": "grillage", "out": "dehors", "door": "faute_service",
}


@dataclass
class Result:
    kind: str  # point | fault | let | interrupted | incoherent
    winner: str = ""  # team that wins the point
    end_kind: str = ""  # winner, ace, net, own_side, wall, mesh, out, door, receiver_volley
    status: str = ""  # status of the last hit (shots tab)
    last_hitter: str = ""
    hits: list[int] = field(default_factory=list)  # EventSeq positions of the point's hits
    hitters: list[str] = field(default_factory=list)
    end_frame: float = 0.0
    to_check: str = ""  # why the point is "à vérifier" ("" = sure)
    reason: str = ""  # why incoherent / interrupted
    received: bool = False  # the receivers touched the ball
    let_rally: Result | None = None  # serve was a let but the rally was played on
    notes: list[str] = field(default_factory=list)


class _Play:
    def __init__(self, serve: Serve, settings: RulesSettings):
        self.serve, self.settings = serve, settings
        self.half = {serve.team: serve.server_half, _opponent(serve.team): court.other(serve.server_half)}
        self.hits: list[int] = [serve.hit_pos] if serve.hit_pos is not None else []
        self.hitters: list[str] = [serve.server] if serve.hit_pos is not None else []
        self.notes: list[str] = []
        self._new_shot(serve.team, serve.server, is_serve=True)
        self.let_candidate = False
        self.let_rally_from: int | None = None

    def _new_shot(self, team: str, player: str, is_serve: bool = False) -> None:
        self.h, self.player, self.is_serve = team, player, is_serve
        self.crossed = False
        self.bounced = 0
        self.net_touched = False
        self.returned = False  # came back over the net after bouncing (C, correction 6)
        self.waiting_outside = False  # left by the side / a door, outside play allowed
        self.glass_after_bounce = False

    # -- results ---------------------------------------------------------
    def _done(self, kind: str, e: Ev | None, **kw) -> Result:
        return Result(kind, hits=list(self.hits), hitters=list(self.hitters),
                      last_hitter=self.hitters[-1] if self.hitters else self.serve.server,
                      end_frame=e.frame if e is not None else (self.serve.events[-1].frame
                                                                if self.serve.events else self.serve.frame),
                      received=any(_team(p) != self.serve.team for p in self.hitters),
                      notes=list(self.notes), **kw)

    def _fault(self, e: Ev, end_kind: str) -> Result:
        """The last hitter's team loses: a serve fault on the serve."""
        if self.is_serve:
            return self._done("fault", e, end_kind=end_kind, winner=_opponent(self.h),
                              status=STATUS_OF_FAULT[end_kind])
        return self._done("point", e, end_kind=end_kind, winner=_opponent(self.h),
                          status=STATUS_OF_FAULT[end_kind])

    def _won(self, e: Ev | None, to_check: str = "") -> Result:
        """The last hitter's team wins (the other team could not play the ball)."""
        if self.is_serve and self.let_candidate:
            return self._done("let", e, end_kind="let", winner="")
        end_kind = "ace" if self.is_serve else "winner"
        return self._done("point", e, end_kind=end_kind, winner=self.h, status="rebond_sol",
                          to_check=to_check)

    def _incoherent(self, e: Ev, reason: str) -> Result:
        return self._done("incoherent", e, reason=reason)

    # -- the walk ----------------------------------------------------------
    def run(self) -> tuple[Result, int]:
        """The result, and the index of the deciding event (-1: none)."""
        evs = self.serve.events
        for i, e in enumerate(evs):
            r = self.step(e)
            if r is not None:
                return r, i
        if self.waiting_outside:
            return self._won(None, to_check="sortie par le côté ou la porte, aucune frappe vue ensuite"), -1
        if self.returned:
            return self._won(None), -1
        r = self._done("interrupted", None, reason="échange sans événement décisif")
        return r, -1

    def step(self, e: Ev) -> Result | None:
        own, opp = self.half[self.h], self.half[_opponent(self.h)]
        if self.waiting_outside:
            if e.kind == "hit" and e.team != self.h:
                self._hit(e)
                return None
            return self._won(e, to_check="sortie par le côté ou la porte, aucune frappe vue ensuite")
        if self.returned:
            # Back on the hitter's side after bouncing: the other team may still
            # play it [R14.1.g]; anything else gives the point to the hitter
            if e.kind == "hit" and e.team != self.h:
                self._hit(e)
                return None
            return self._won(e)

        # A bounce, a wall contact, or the other team's hit, on the other
        # side means the ball crossed (the AI may miss a net crossing)
        if not self.crossed and e.side == opp and (
                e.kind in ("bounce", "wall", "exit") or (e.kind == "hit" and e.team != self.h)):
            self.crossed = True
        elif self.crossed and self.bounced and e.kind in ("bounce", "wall") and e.side == own:
            self.returned = True
            return self.step(e)

        if e.kind == "net":
            if not self.crossed:
                self.net_touched = True
            return None
        if e.kind == "cross":
            if not self.crossed:
                self.crossed = True
                return None
            if not self.bounced:
                return self._incoherent(e, "la balle repasse le filet sans rebond ni frappe")
            self.returned = True
            return None
        if e.kind == "hit":
            return self._on_hit(e)
        if e.kind == "bounce":
            return self._on_bounce(e)
        if e.kind == "wall":
            return self._on_wall(e)
        if e.kind == "exit":
            return self._on_exit(e)
        return None

    def _hit(self, e: Ev) -> None:
        self.hits.append(e.pos)
        self.hitters.append(e.player)
        if self.is_serve and self.let_candidate:
            self.let_rally_from = len(self.hits) - 1
        self._new_shot(e.team, e.player)

    def _on_hit(self, e: Ev) -> Result | None:
        if e.team == self.h:
            return self._incoherent(e, f"{e.player} frappe juste après son équipe (D1)")
        if not self.crossed:
            return self._incoherent(e, f"{e.player} frappe avant que la balle passe le filet (D1)")
        if self.is_serve and not self.bounced:
            # The receivers must let the serve bounce [R8.1, R8.5]
            self.hits.append(e.pos)
            self.hitters.append(e.player)
            return self._done("point", e, end_kind="receiver_volley", winner=self.h, status="")
        self._hit(e)
        return None

    def _on_bounce(self, e: Ev) -> Result | None:
        if e.how == "clamped":
            self.notes.append(f"rebond hors du terrain sans sortie avant, ramené au pied du mur à {e.frame / 25:.1f} s")
        if not self.crossed:
            return self._fault(e, "net" if self.net_touched else "own_side")
        if not self.bounced:
            if self.is_serve:
                s = self.serve
                if not court.in_service_box(e.x, e.y, _server_x(s), s.server_half,
                                            self.settings.line_tolerance_m):
                    return self._fault(e, "out")
                self.let_candidate = self.net_touched
            elif not court.in_court(e.x, e.y):
                return self._fault(e, "out")
            self.bounced = 1
            return None
        return self._won(e)  # second bounce

    def _on_wall(self, e: Ev) -> Result | None:
        if not self.crossed:
            if e.material == "mesh":
                return self._fault(e, "mesh")  # own mesh [R13.1.l]
            if self.is_serve:
                return self._fault(e, "wall")
            return None  # own glass is allowed [R14.1.b]
        if not self.bounced:
            return self._fault(e, "mesh" if e.material == "mesh" else "wall")
        if self.is_serve:
            if e.material == "mesh":
                self.let_candidate = False  # a let with mesh is a fault [R7.1.e]
                return self._fault(e, "mesh")
            self.glass_after_bounce = True
        return None  # after the bounce, glass and mesh are in play [R12.3]

    def _on_exit(self, e: Ev) -> Result | None:
        if not self.crossed or not self.bounced:
            return self._fault(e, "out")
        side_exit = e.wall in ("X0", "X10")
        if self.is_serve and e.how == "door" and not self.glass_after_bounce and not self.settings.outside_play:
            self.let_candidate = False
            return self._fault(e, "door")  # [R7.1.f]
        if self.settings.outside_play and side_exit:
            self.waiting_outside = True  # [R14.1.j]
            return None
        return self._won(e)


def _server_x(s: Serve) -> float:
    """The server's x, or the middle of his side when he was not tracked."""
    if s.server_x == s.server_x:  # not NaN
        return s.server_x
    right_is_low_x = s.server_half == "low"
    low_x = (s.side == "right") == right_is_low_x
    return 2.5 if low_x else 7.5


def _team(player: str) -> str:
    from spovio_metrics.constants import PLAYER_TEAM

    return PLAYER_TEAM.get(player, "")


def play_on_after(evs: list[Ev], i: int) -> bool:
    """D2: after the deciding event, alternating hits each followed by a net
    crossing show the rally went on.  A crossing the AI missed is read from
    the next hit, by the other team on the other side of the net."""
    after = evs[i + 1:]
    hits = [k for k, e in enumerate(after) if e.kind == "hit"]
    for n, k in enumerate(hits):
        nxt = hits[n + 1] if n + 1 < len(hits) else len(after)
        crossed = any(e.kind == "cross" for e in after[k + 1:nxt])
        if n + 1 < len(hits):
            a, b = after[k], after[nxt]
            if a.team == b.team:
                break  # not alternating: no exchange
            crossed = crossed or (a.side != "" and b.side != "" and a.side != b.side)
        if not crossed:
            break
        if n + 1 >= PLAY_ON_HITS:
            return True
    return False


def judge(serve: Serve, settings: RulesSettings) -> Result:
    """The result of one serve, with the rally it opens."""
    p = _Play(serve, settings)
    result, i = p.run()
    if result.kind in ("point", "fault", "let") and i >= 0 and play_on_after(serve.events, i):
        result = Result("incoherent", hits=result.hits, hitters=result.hitters,
                        last_hitter=result.last_hitter, end_frame=result.end_frame,
                        reason="l'échange continue après l'événement décisif (D2)", notes=result.notes)
    if p.let_candidate and p.let_rally_from is not None:
        # The serve touched the net and landed in: a let [R9.1.a], but the
        # receivers played on.  The next serve tells which one it was.
        return Result("let", end_kind="let", hits=result.hits[:1], hitters=result.hitters[:1],
                      last_hitter=serve.server, end_frame=result.end_frame, let_rally=result,
                      notes=result.notes)
    return result
