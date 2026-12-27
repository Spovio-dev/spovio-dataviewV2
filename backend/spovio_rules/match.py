"""From the serves to the score (REGLES_CALCUL_PADEL.md v2.1, sections 3, 4.2, 7).

1. Each serve is judged on its own (judge.py).
2. The serves are read in order: the same server serving again from the
   same side tells what the previous serve was (4.2): a 2nd serve, a let,
   a replayed point, or two readings to settle (D4).
3. The serves of one server form a game; a game ends when the server
   changes.  A point whose winner is unknown (7.1) is settled when only one
   winner makes the game end exactly at the change of server.
4. The format at 40-40 is the one most games agree with (3.2, D5), and a
   tie-break is recognised by the rotation of the servers (3.4, D6).
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field

from spovio_metrics.common import _opponent
from spovio_metrics.constants import FPS, PLAYER_TEAM, PLAY_ON_MAX_GAP_S

from .judge import STATUS_OF_FAULT, Result, judge
from .settings import RulesSettings
from .timeline import Serve

MAX_OPEN_SLOTS = 12  # unknown points one game can have and still be settled


@dataclass
class Slot:
    """One point of the score, or a serve that may be one (D4)."""

    serve: Serve
    result: Result
    serve_no: int
    options: list[str | None]  # possible winners; None = "was no point"
    why: str = ""  # why it is not sure
    decided: str | None = None  # winner after settling ("" = unknown)
    sure: bool = True
    double_fault: bool = False
    deduced: bool = False


@dataclass
class Game:
    server: str
    slots: list[Slot] = field(default_factory=list)
    tiebreak: bool = False
    cut: bool = False  # not seen whole (video start or end)
    winner: str = ""  # "" = unknown (D7)
    consistent: bool = True
    no_in_set: int = 0  # 1 = first game of its set (set by _score)


# ---------------------------------------------------------------- formats

def game_over(a: int, b: int, fmt: str, tiebreak_to: int = 0) -> bool:
    """Whether a game at a-b points is won, in the given format."""
    if tiebreak_to:
        return max(a, b) >= tiebreak_to and abs(a - b) >= 2
    hi, lo = max(a, b), min(a, b)
    if fmt == "golden":
        return hi >= 4 and (hi - lo >= 2 or hi + lo == 7)
    if fmt == "star":
        return hi >= 4 and (hi - lo >= 2 or hi + lo == 11)
    return hi >= 4 and hi - lo >= 2


def formats_for(n_points: int) -> set[str]:
    """Formats in which a whole game can last n points (3.2)."""
    if n_points in (4, 5, 6):
        return {"advantage", "golden", "star"}
    out = set()
    if n_points == 7:
        out.add("golden")
    if n_points >= 8 and n_points % 2 == 0:
        out.add("advantage")
    if n_points in (8, 10, 11):
        out.add("star")
    return out


def detect_format(games: list[Game], manual: str | None) -> tuple[str, str, list[str]]:
    """(format, source, warnings): the format compatible with most whole games."""
    lengths = [len(g.slots) for g in games
               if not g.tiebreak and not g.cut and all(len(s.options) == 1 for s in g.slots)]
    informative = [n for n in lengths if formats_for(n) != {"advantage", "golden", "star"}]
    warnings = [f"jeu de {n} points : impossible dans tous les formats" for n in lengths if not formats_for(n)]
    if manual:
        bad = [n for n in lengths if manual not in formats_for(n)]
        warnings += [f"jeu de {n} points : contredit le format réglé ({manual})" for n in bad if formats_for(n)]
        return manual, "manual", warnings
    if not informative:
        return "golden", "default", warnings
    score = {f: sum(f in formats_for(n) for n in lengths) for f in ("golden", "advantage", "star")}
    best = max(score.values())
    top = [f for f, v in score.items() if v == best]
    if len(top) == 1:
        fmt = top[0]
    elif "golden" in top:
        fmt = "golden"
        warnings.append("format à 40-40 : égalité entre " + " et ".join(top) + ", point en or par défaut")
    else:
        fmt = "advantage"
        warnings.append("format à 40-40 : égalité entre avantages et Star Point, à régler à la main")
    warnings += [f"jeu de {n} points : contredit le format retenu ({fmt})"
                 for n in lengths if formats_for(n) and fmt not in formats_for(n)]
    return fmt, "detected", warnings


# ------------------------------------------------------------ the serve walk

def _decisive(points_in_game: int, fmt: str | None, tiebreak: bool) -> bool:
    """The coming point is the deciding one (receivers choose the side)."""
    if tiebreak or fmt is None:
        return False
    return (fmt == "golden" and points_in_game == 6) or (fmt == "star" and points_in_game == 10)


def walk(serves: list[Serve], results: list[Result], fmt: str | None,
         tiebreak_servers: set[int]) -> tuple[list[Slot], list[tuple[Serve, Result, int]], list[str]]:
    """Points (slots), missed serves (serve, result, index of the 2nd serve)
    and warnings, reading each serve with the next one (4.2)."""
    slots: list[Slot] = []
    faults: list[tuple[Serve, Result, int]] = []
    warnings: list[str] = []
    serve_no = 1
    points_in_game = 0
    for i, (s, r) in enumerate(zip(serves, results)):
        if i and serves[i - 1].server != s.server:
            points_in_game, serve_no = 0, 1
        nxt = serves[i + 1] if i + 1 < len(serves) else None
        same = nxt is not None and nxt.server == s.server and nxt.side == s.side and s.side != ""
        if same and _decisive(points_in_game + 1, fmt, i + 1 in tiebreak_servers):
            same = False  # the receivers chose the side of the deciding point
        at = f"{s.frame / FPS:.1f} s"

        def add(options, why="", result=r, double=False, serve=s):
            nonlocal points_in_game, serve_no
            slots.append(Slot(serve, result, serve_no, options, why, double_fault=double))
            points_in_game += 1
            serve_no = 1

        if r.kind == "fault":
            if serve_no == 2:
                add([r.winner], double=True)
                if same:
                    warnings.append(f"{at} : double faute, puis service du même côté (erreur de côté)")
            elif same or nxt is None:
                faults.append((s, r, i + 1))
                serve_no = 2
            else:
                add(["A", "B"], f"faute de 1er service, puis service de l'autre côté à {at}")
        elif r.kind == "let":
            if same or nxt is None:
                continue  # replayed with the same serve number [R9.2]
            alt = r.let_rally
            if alt is not None and alt.kind == "point":
                warnings.append(f"{at} : service let joué jusqu'au bout, le point compte")
                add([alt.winner], result=alt)
            else:
                add(["A", "B"], f"let puis service de l'autre côté à {at}")
        elif r.kind == "interrupted":
            if same:
                serve_no = 1  # point replayed [R10.1]
                warnings.append(f"{at} : échange interrompu, point rejoué")
            elif nxt is not None:
                add(["A", "B"], f"échange sans événement décisif à {at} (D3)")
        elif r.kind == "incoherent":
            if same:
                if serve_no == 1 and not r.received:
                    faults.append((s, r, i + 1))
                    serve_no = 2
                else:
                    serve_no = 1
                warnings.append(f"{at} : {r.reason}, puis service du même côté")
            else:
                add(["A", "B"], f"{r.reason} à {at}")
        else:  # a point
            if same and serve_no == 1:
                # D4: the point counts (side error), or the serve was a
                # missed 1st serve read wrong: the next serves settle it
                add([r.winner, None], f"point terminé, puis service du même côté à {at} (D4)")
            else:
                add([r.winner])
                if same:
                    warnings.append(f"{at} : point terminé, puis service du même côté (erreur de côté)")
    return slots, faults, warnings


# ------------------------------------------------------------------- games

def group_games(slots: list[Slot], first_serve_side: str) -> list[Game]:
    """Consecutive points of one server form a game; short runs of 1 then
    2 points are a tie-break (D6)."""
    games: list[Game] = []
    for sl in slots:
        if not games or games[-1].server != sl.serve.server or games[-1].tiebreak:
            games.append(Game(sl.serve.server))
        games[-1].slots.append(sl)
    # Tie-break: a run of 1 point, then runs of 2 points (the last one may
    # have 1), at least 3 runs: 1, 2, 2, ... [R Tie-break 3]
    i = 0
    while i < len(games):
        j = i + 1
        if len(games[i].slots) == 1:
            while j < len(games) and len(games[j].slots) == 2:
                j += 1
            if j < len(games) and len(games[j].slots) == 1 and j - i >= 2:
                j += 1  # the last turn of the tie-break
        if len(games[i].slots) == 1 and j - i >= 3:
            tb = Game(games[i].server, [s for g in games[i:j] for s in g.slots], tiebreak=True)
            games[i:j] = [tb]
        i += 1
    if games:
        games[-1].cut = True  # the video ends during or right after it
        if first_serve_side == "left":
            games[0].cut = True  # the video starts during a game
    return games


def settle(game: Game, fmt: str, tiebreak_to: int) -> None:
    """Pick, among the open points, the winners that end the game exactly
    at the change of server (7.1, D4); the rest stays unknown."""
    serving = PLAYER_TEAM.get(game.server, "")
    open_idx = [k for k, s in enumerate(game.slots) if len(s.options) > 1]
    if game.cut or game.tiebreak or not open_idx or len(open_idx) > MAX_OPEN_SLOTS:
        for s in game.slots:
            s.decided = s.options[0] if len(s.options) == 1 else ("" if None not in s.options else s.options[0])
            if len(s.options) > 1:
                s.sure = False
        if not open_idx and not game.cut:
            game.consistent = _ends_exactly([s.options[0] for s in game.slots], serving, fmt, tiebreak_to)
        game.winner = _last_winner(game)
        return
    combos = []
    for choice in itertools.product(*(game.slots[k].options for k in open_idx)):
        winners = [s.options[0] for s in game.slots]
        for k, c in zip(open_idx, choice):
            winners[k] = c
        if _ends_exactly(winners, serving, fmt, tiebreak_to):
            combos.append(winners)
    game.consistent = bool(combos)
    for k, s in enumerate(game.slots):
        if len(s.options) == 1:
            s.decided = s.options[0]
            continue
        s.sure = False
        seen = {c[k] for c in combos}
        if len(seen) == 1:
            s.decided, s.deduced = seen.pop(), True
        elif None in s.options:
            s.decided = s.options[0]  # D4 not settled: the point counts, "à vérifier"
        else:
            s.decided = ""
    last = {next((w for w in reversed(c) if w is not None), "") for c in combos}
    game.winner = last.pop() if len(last) == 1 else ""
    if not combos:
        game.winner = _last_winner(game)


def _ends_exactly(winners: list[str | None], serving: str, fmt: str, tiebreak_to: int) -> bool:
    a = b = 0
    pts = [w for w in winners if w is not None]
    for n, w in enumerate(pts):
        if w == serving:
            a += 1
        else:
            b += 1
        if game_over(a, b, fmt, tiebreak_to):
            return n == len(pts) - 1
    return False


def _last_winner(game: Game) -> str:
    """Winner of the game's last point, "" when unknown (D7): the change of
    server says the game is over, not who won it."""
    for s in reversed(game.slots):
        if s.decided is None:
            continue  # D4 settled as "no point"
        if s.decided:
            return s.decided
        return s.options[0] if len(s.options) == 1 and s.options[0] else ""
    return ""


# ---------------------------------------------------------------- the match

@dataclass
class MatchResult:
    outcomes: list[dict]
    serve_faults: list[dict]
    second_serves: set[int]
    report: dict
    # Hits of the rallies the engine cannot settle (incoherent, interrupted,
    # unknown winner): played, so counted in the shot stats, never in the
    # score; the last hit of each such rally has an unknown status
    played_hits: list[int] = field(default_factory=list)
    unsettled_ends: set[int] = field(default_factory=set)


def exchange_hits(serve: Serve) -> list[int]:
    """The hits of a rally the engine could not settle: the serve, then each
    hit within PLAY_ON_MAX_GAP_S of the previous one.  A longer pause is the
    ball dead (picked up and sent back before the next serve)."""
    out = [serve.hit_pos] if serve.hit_pos is not None else []
    last = serve.frame
    for e in serve.events:
        if e.kind != "hit":
            continue
        if e.frame - last > PLAY_ON_MAX_GAP_S * FPS:
            break
        out.append(e.pos)
        last = e.frame
    return out


def _unsettled(serves: list[Serve], results: list[Result], games: list[Game],
               accounted: set[int]) -> tuple[list[int], set[int]]:
    """(played hits, last hit of each rally) of the unsettled rallies."""
    unknown = {sl.serve.idx: sl.result for g in games for sl in g.slots if sl.decided == ""}
    played: list[int] = []
    ends: set[int] = set()
    for s, r in zip(serves, results):
        if r.kind in ("incoherent", "interrupted"):
            hits = exchange_hits(s)
        elif s.idx in unknown:
            hits = sorted(unknown[s.idx].hits)
        else:
            continue
        new = [k for k in hits if k not in accounted]
        if not new:
            continue
        played += new
        accounted.update(new)
        ends.add(max(new))
    return played, ends


def _end_kind(r: Result) -> str:
    """The end kinds spovio_metrics knows (its stats read them)."""
    return {"ace": "winner", "mesh": "wall", "door": "out"}.get(r.end_kind, r.end_kind)


def _outcome(sl: Slot, seq_player, sure: bool, doubt: str) -> dict:
    r, s = sl.result, sl.serve
    hits = sorted(r.hits)
    hitters = [str(seq_player[k]) for k in hits]
    team_last: dict[str, str] = {}
    for h in hitters:
        team_last[PLAYER_TEAM.get(h, "")] = h
    last = hitters[-1] if hitters else s.server
    o = {
        "rally": s.rally, "start_frame": s.frame, "end_frame": r.end_frame,
        "server": s.server, "serving_team": s.team,
        "hit_positions": hits, "hitters": hitters,
        "last_hitter": last, "last_team": PLAYER_TEAM.get(last, ""),
        "end_kind": _end_kind(r), "winning_team": sl.decided,
        "team_last_hitter": team_last, "sure": sure, "doubt": doubt,
    }
    if r.kind in ("fault", "point") and r.end_kind in STATUS_OF_FAULT:
        o["last_status"] = r.status
    return o


def play_match(hits, seq, fidx, serves_df, ball, settings: RulesSettings) -> MatchResult:
    from .timeline import build_serves

    serves = build_serves(hits, seq, fidx, serves_df, ball, settings)
    results = [judge(s, settings) for s in serves]
    first_side = serves[0].side if serves else ""

    # Pass 1 without the deciding-point rule, to measure the games; pass 2
    # with the format they give
    slots, faults, warnings = walk(serves, results, None, set())
    games = group_games(slots, first_side)
    fmt, fmt_source, fmt_warnings = detect_format(games, settings.deuce_format)
    tb_serves = {sl.serve.idx for g in games if g.tiebreak for sl in g.slots}
    slots, faults, warnings = walk(serves, results, fmt, tb_serves)
    games = group_games(slots, first_side)

    sets = _score(games, fmt, settings, warnings)
    warnings += fmt_warnings
    warnings += [w for s in serves for w in s.warnings]
    warnings += _rotation_warnings(games)

    # Missed 1st serves the D4 settling turned into "no point"
    fault_serves = [(s, r, nxt) for s, r, nxt in faults]
    for g in games:
        for sl in g.slots:
            if sl.decided is None:
                fault_serves.append((sl.serve, sl.result, sl.serve.idx + 1))

    outcomes, points_out = [], []
    second_serves: set[int] = set()
    serve_no_of: dict[int, int] = {}
    for g in games:
        for sl in g.slots:
            serve_no_of[sl.serve.idx] = sl.serve_no
    for _, _, nxt in fault_serves:
        if nxt < len(serves):
            serve_no_of[nxt] = 2
    for g_no, g in enumerate(games):
        for sl in g.slots:
            if sl.decided is None:
                continue
            if sl.deduced:
                to_check = ""  # settled by the end of the game (7.1)
            elif len(sl.options) > 1 and sl.decided:
                to_check = sl.why  # D4 not settled: counted, to check
            else:
                to_check = sl.result.to_check
            doubt = "deduit_fin_de_jeu" if sl.deduced else ("a_verifier" if to_check else "")
            if serve_no_of.get(sl.serve.idx) == 2:
                second_serves.add(sl.serve.rally)
            if sl.decided and sl.result.hits:
                # a point with no hit seen at all (serve hit missed by the AI)
                # counts in the score, not in the shot stats
                outcomes.append(_outcome(sl, seq.player, sure=sl.sure and not to_check, doubt=doubt))
            points_out.append({
                "start_s": round(sl.serve.frame / FPS, 1),
                "server": sl.serve.server,
                "winning_team": sl.decided or "?",
                "end_kind": sl.result.end_kind or sl.result.kind,
                "last_hitter": sl.result.last_hitter,
                "sure": bool(sl.decided) and sl.sure and not to_check,
                "serve_number": serve_no_of.get(sl.serve.idx, 1),
                "game": g_no + 1,
                "tiebreak": g.tiebreak,
                "to_check": to_check,
                "deduced": sl.deduced,
            })
    serve_fault_dicts = []
    for s, r, nxt in fault_serves:
        if s.hit_pos is None:
            continue
        sl = Slot(s, r, 1, [r.winner or _opponent(s.team)], decided=r.winner or _opponent(s.team))
        d = _outcome(sl, seq.player, sure=True, doubt="")
        d["hit_positions"] = [s.hit_pos]
        d["hitters"] = [s.server]
        d["second_serve_rally"] = serves[nxt].rally if nxt < len(serves) else -1
        d["last_status"] = r.status if r.kind == "fault" else "faute_service"
        serve_fault_dicts.append(d)

    manual = [list(x) for x in settings.set_scores] if settings.set_scores else None
    engine_sets = [[s["games"]["A"], s["games"]["B"]] for s in sets]
    report = {
        "engine": "rules",
        "format": {"value": fmt, "source": fmt_source},
        "sets": sets,
        "set_scores_manual": manual,
        # Production shows the typed score when there is one (3.5, D7)
        "set_scores_shown": shown_scores(manual, engine_sets)[0],
        "set_scores_gap": shown_scores(manual, engine_sets)[1],
        "points": points_out,
        "warnings": warnings + [f"réglage : {e}" for e in settings.errors],
        "counts": {
            "serves": len(serves),
            "points": len(points_out),
            "unknown_winner": sum(p["winning_team"] == "?" for p in points_out),
            "to_check": sum(bool(p["to_check"]) for p in points_out),
            "deduced": sum(p["deduced"] for p in points_out),
            "first_serve_faults": len(fault_serves),
            "lets": sum(r.kind == "let" for r in results),
            "incoherent_serves": sum(r.kind == "incoherent" for r in results),
            "serves_without_hit": sum(s.hit_pos is None for s in serves),
        },
        "settings": {
            "deuce_format": settings.deuce_format, "third_set": settings.third_set,
            "wall_variant": settings.wall_variant, "outside_play": settings.outside_play,
            "doors": len(settings.doors), "include_warmup": settings.include_warmup,
        },
    }
    accounted = {k for o in outcomes + serve_fault_dicts for k in o["hit_positions"]}
    played, ends = _unsettled(serves, results, games, accounted)
    report["counts"]["unsettled_rally_hits"] = len(played)
    return MatchResult(outcomes, serve_fault_dicts, second_serves, report, played, ends)


def _score(games: list[Game], fmt: str, settings: RulesSettings, warnings: list[str]) -> list[dict]:
    """Games and sets, settling each game's open points (7.1)."""
    sets: list[dict] = []
    cur = {"games": {"A": 0, "B": 0}, "tiebreak": None, "certain": True, "finished": False}
    for g in games:
        third = len(sets) == 2
        g.no_in_set = cur["games"]["A"] + cur["games"]["B"] + cur.get("unknown", 0) + 1
        tb_to = 0
        if g.tiebreak:
            tb_to = 10 if third and settings.third_set == "super_tiebreak" else 7
            if not third or settings.third_set == "normal":
                ga, gb = cur["games"]["A"], cur["games"]["B"]
                if (ga, gb) != (6, 6):
                    warnings.append(f"tie-break vu par la rotation des serveurs à {ga}-{gb} : "
                                    "jeux incertains (D6)")
                    cur["certain"] = False
        settle(g, fmt, tb_to)
        if not g.consistent and not g.cut:
            warnings.append(f"jeu de {g.server} à {g.slots[0].serve.frame / FPS:.1f} s : la fin du jeu "
                            "ne tombe pas au changement de serveur")
        if g.cut and g is games[-1] and not _won_inside(g, fmt, tb_to):
            continue  # last game not finished in the video
        if not g.winner:
            cur["certain"] = False  # D7
            cur["unknown"] = cur.get("unknown", 0) + 1  # still a game of the set
            continue
        if g.tiebreak:
            pts = {"A": 0, "B": 0}
            for sl in g.slots:
                if sl.decided:
                    pts[sl.decided] += 1
            cur["tiebreak"] = pts
        cur["games"][g.winner] += 1
        ga, gb = cur["games"]["A"], cur["games"]["B"]
        if g.tiebreak or (max(ga, gb) >= 6 and abs(ga - gb) >= 2):
            cur["finished"] = True
            sets.append(cur)
            cur = {"games": {"A": 0, "B": 0}, "tiebreak": None, "certain": True, "finished": False}
    if cur["games"]["A"] or cur["games"]["B"] or not sets:
        sets.append(cur)
    for st in sets:
        st.pop("unknown", None)
    return sets


def _won_inside(g: Game, fmt: str, tb_to: int) -> bool:
    winners = [s.decided for s in g.slots if s.decided]
    serving = PLAYER_TEAM.get(g.server, "")
    a = sum(w == serving for w in winners)
    return game_over(a, len(winners) - a, fmt, tb_to)


def shown_scores(manual: list[list[int]] | None, engine_sets: list[list[int]]) -> tuple[list, bool]:
    """(score shown in production, gap): a typed score wins over the
    engine's, and a gap between them stays visible in full mode (3.5, D7)."""
    return (manual or engine_sets), bool(manual) and manual != engine_sets


def _end_warnings(games: list[Game]) -> list[str]:
    """Teams change ends after the 1st, 3rd, 5th... game of each set (C8):
    between two games one team serves, its half flips once per odd game."""
    out = []
    for prev, mid, g in zip(games, games[1:], games[2:]):
        if g.tiebreak or prev.tiebreak or not g.no_in_set or not prev.no_in_set:
            continue
        a, b = prev.slots[0].serve.server_half, g.slots[0].serve.server_half
        if not a or not b or PLAYER_TEAM.get(prev.server) != PLAYER_TEAM.get(g.server):
            continue
        flips = (prev.no_in_set % 2) + (mid.no_in_set % 2)
        if (a == b) != (flips % 2 == 0):
            out.append(f"{g.slots[0].serve.frame / FPS:.0f} s")
    if not out:
        return []
    # One line: the points still count, the warning is about the video
    shown = ", ".join(out[:3]) + (" …" if len(out) > 3 else "")
    return [f"changement de camp contraire à la règle des jeux impairs {len(out)} fois (C8), dès {shown}"]


def _rotation_warnings(games: list[Game]) -> list[str]:
    """Servers alternate teams every game, and partners every turn (7.2)."""
    out = _end_warnings(games)
    normal = [g for g in games if not g.tiebreak]
    for prev, g in itertools.pairwise(normal):
        at = f"{g.slots[0].serve.frame / FPS:.1f} s"
        if PLAYER_TEAM[prev.server] == PLAYER_TEAM[g.server]:
            out.append(f"{at} : {g.server} sert juste après son partenaire (rotation)")
    by_team: dict[str, list[str]] = {}
    for g in normal:
        by_team.setdefault(PLAYER_TEAM[g.server], []).append(g.server)
    for team, servers in by_team.items():
        for a, b in itertools.pairwise(servers):
            if a == b:
                out.append(f"équipe {team} : {a} sert deux jeux de suite (rotation)")
    return out
