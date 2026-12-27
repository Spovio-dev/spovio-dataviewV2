"""Rules engine (spovio_rules): one test and one counter-test per rule of
REGLES_CALCUL_PADEL.md v2.1, section 10.

Each test is a small synthetic sequence built by hand.  Court convention:
team A (J1, J2) in the low half (y < 10), team B (J3, J4) in the high half.
J1 serves from his right (x = 2.5): the good box is in the high half,
x >= 5, 10 < y <= 16.95.
"""

from __future__ import annotations

import pandas as pd
import pytest

from spovio_metrics.constants import PLAYER_TEAM
from spovio_rules import RulesSettings, court
from spovio_rules.judge import Result, judge
from spovio_rules.match import (
    Game,
    Slot,
    _rotation_warnings,
    _score,
    detect_format,
    group_games,
    settle,
    shown_scores,
    walk,
)
from spovio_rules.settings import Door
from spovio_rules.timeline import Ev, Serve, _clamp_bounces, find_exits, side_of_server

S = RulesSettings()


# ------------------------------------------------------------------ helpers

def hit(f, p, x=5.0, y=None):
    if y is None:
        y = 4.0 if PLAYER_TEAM[p] == "A" else 16.0
    return Ev("hit", f, pos=f, x=x, y=y, player=p, team=PLAYER_TEAM[p], side=court.half(y))


def bounce(f, x, y):
    return Ev("bounce", f, pos=f, x=x, y=y, side=court.half(min(max(y, 0.0), 20.0)))


def cross(f):
    return Ev("cross", f, pos=f)


def net(f):
    return Ev("net", f, pos=f)


def wall(f, side, material="glass"):
    y = 0.0 if side == "low" else 20.0
    return Ev("wall", f, pos=f, x=5.0, y=y, z=1.0, side=side, material=material,
              wall="Y0" if side == "low" else "Y20")


def leave(f, wall_name, how, y=10.0):
    x = {"X0": -0.3, "X10": 10.3}.get(wall_name, 5.0)
    return Ev("exit", f, x=x, y=y, z=1.0, side=court.half(min(max(y, 0.0), 20.0)), how=how, wall=wall_name)


def serve(events, server="J1", side="right", settings=S) -> Result:
    team = PLAYER_TEAM[server]
    half = "low" if team == "A" else "high"
    right_low_x = half == "low"
    x = 2.5 if (side == "right") == right_low_x else 7.5
    return judge(Serve(0, 0, server, team, side, half, x, 0, 0, events), settings)


GOOD_SERVE = [cross(5), bounce(10, 7, 13)]  # J1's serve in the box
RETURN = [hit(15, "J3", 7, 15), cross(20), bounce(25, 3, 5)]  # J3 returns into A's half


# ------------------------------------------------------------- the serve

def test_ace():
    r = serve(GOOD_SERVE + [bounce(15, 7, 18)])
    assert (r.kind, r.end_kind, r.winner, r.status) == ("point", "ace", "A", "rebond_sol")


def test_serve_outside_the_box_is_a_fault_but_inside_is_good():
    r = serve([cross(5), bounce(10, 3, 13)])  # same side of the centre line as the server
    assert (r.kind, r.end_kind, r.status) == ("fault", "out", "dehors")
    assert serve(GOOD_SERVE + [bounce(15, 7, 18)]).kind == "point"


def test_serve_into_the_net_and_receiver_volley():
    r = serve([net(3), bounce(6, 3, 8)])
    assert (r.kind, r.end_kind, r.status) == ("fault", "net", "balle_au_filet")
    r = serve([cross(5), hit(8, "J3", 7, 12)])  # volleyed before the bounce [R8.5]
    assert (r.kind, r.end_kind, r.winner) == ("point", "receiver_volley", "A")


# ------------------------------------------------------------------- D1

def test_d1_opponent_hit_before_the_ball_crossed_is_incoherent():
    r = serve([hit(3, "J3", 5, 6)])  # J3 hits on A's side, no crossing
    assert r.kind == "incoherent" and "D1" in r.reason


def test_d1_counter_opponent_hit_after_the_crossing_goes_on():
    r = serve(GOOD_SERVE + RETURN + [bounce(30, 3, 4)])
    assert (r.kind, r.winner, r.end_kind) == ("point", "B", "winner")
    assert r.hitters == ["J1", "J3"]


def test_d1_opponent_hit_beyond_the_net_implies_the_missed_crossing():
    # J1 plays, J4 volleys in his own half: the AI missed the crossing
    r = serve(GOOD_SERVE + RETURN + [hit(30, "J1", 3, 4), hit(35, "J4", 5, 15), cross(40),
                                     bounce(45, 5, 5), bounce(50, 5, 3)])
    assert (r.kind, r.winner) == ("point", "B")
    assert r.hitters == ["J1", "J3", "J1", "J4"]


def test_d1_two_hits_by_one_team_is_incoherent():
    r = serve(GOOD_SERVE + RETURN + [hit(30, "J1", 3, 4), hit(35, "J2", 6, 5)])
    assert r.kind == "incoherent" and "son équipe" in r.reason


def test_d1_counter_own_glass_then_crossing_goes_on():
    r = serve(GOOD_SERVE + RETURN + [hit(30, "J1", 3, 4), wall(33, "low"), cross(36),
                                     bounce(40, 5, 15), bounce(45, 5, 17)])
    assert (r.kind, r.winner, r.end_kind) == ("point", "A", "winner")


# ------------------------------------------------------------------- D2 / C5

def test_d2_rally_going_on_after_the_deciding_event_is_incoherent():
    r = serve(GOOD_SERVE + RETURN + [bounce(30, 3, 4),  # 2nd bounce: B's point...
                                     hit(35, "J1", 3, 4), cross(40), hit(45, "J3", 5, 15), cross(50)])
    assert r.kind == "incoherent" and "D2" in r.reason


def test_d2_c5_counter_one_hit_after_the_second_bounce_is_ignored():
    # The ball is picked up and sent back once: the point stays B's
    r = serve(GOOD_SERVE + RETURN + [bounce(30, 3, 4), bounce(32, 3, 3), hit(35, "J1", 3, 3), cross(40)])
    assert (r.kind, r.winner, r.end_kind) == ("point", "B", "winner")
    assert r.hitters == ["J1", "J3"]  # what follows the 2nd bounce is not part of the point


def test_c5_counter_bounce_hit_bounce_goes_on():
    r = serve(GOOD_SERVE + RETURN + [hit(30, "J1", 3, 4), cross(35), bounce(40, 5, 15), bounce(45, 5, 17)])
    assert (r.kind, r.winner) == ("point", "A")
    assert r.last_hitter == "J1"


# ------------------------------------------------------------------- C3 / Q4

def test_c3_mesh_after_the_service_bounce_is_a_fault():
    r = serve(GOOD_SERVE + [wall(15, "high"), wall(20, "high", "mesh")])
    assert (r.kind, r.end_kind, r.status) == ("fault", "mesh", "grillage")


def test_c3_counter_glass_then_second_bounce_is_an_ace():
    r = serve(GOOD_SERVE + [wall(15, "high"), bounce(20, 6, 18)])
    assert (r.kind, r.end_kind, r.winner) == ("point", "ace", "A")


def test_c3_mesh_in_a_rally_after_the_bounce_is_in_play():
    r = serve(GOOD_SERVE + RETURN + [wall(30, "low", "mesh"), hit(35, "J1", 3, 3), cross(40),
                                     bounce(45, 5, 15), bounce(50, 5, 17)])
    assert (r.kind, r.winner) == ("point", "A")


def test_q4_own_mesh_is_a_fault():
    r = serve(GOOD_SERVE + RETURN + [hit(30, "J1", 3, 4), wall(33, "low", "mesh")])
    assert (r.kind, r.end_kind, r.winner, r.status) == ("point", "mesh", "B", "grillage")


def test_q4_counter_own_glass_is_in_play():
    r = serve(GOOD_SERVE + RETURN + [hit(30, "J1", 3, 4), wall(33, "low"), cross(36),
                                     bounce(40, 5, 15), bounce(45, 5, 17)])
    assert r.winner == "A" and r.end_kind == "winner"


# ------------------------------------------------------------------- C4 / outside play

def test_c4_serve_out_by_the_door_is_a_fault():
    r = serve(GOOD_SERVE + [leave(15, "X10", "door", y=14)])
    assert (r.kind, r.end_kind, r.status) == ("fault", "door", "faute_service")


def test_c4_counter_door_with_outside_play_stays_in_play():
    st = RulesSettings(outside_play=True)
    r = serve(GOOD_SERVE + [leave(15, "X10", "door", y=14), hit(20, "J3", 10.5, 14), cross(25),
                            bounce(30, 3, 5), bounce(35, 3, 3)], settings=st)
    assert (r.kind, r.winner) == ("point", "B")


def test_outside_play_exit_by_the_door_with_no_hit_is_to_check():
    st = RulesSettings(outside_play=True)
    r = serve(GOOD_SERVE + RETURN + [leave(30, "X0", "door", y=5)], settings=st)
    assert (r.kind, r.winner) == ("point", "B")
    assert r.to_check


def test_outside_play_counter_exit_by_the_back_is_sure():
    st = RulesSettings(outside_play=True)
    r = serve(GOOD_SERVE + RETURN + [leave(30, "Y0", "over", y=-0.3)], settings=st)
    assert (r.kind, r.winner, r.to_check) == ("point", "B", "")


def test_q6_outside_play_allowed_hit_outside_goes_on():
    st = RulesSettings(outside_play=True)
    r = serve(GOOD_SERVE + RETURN + [leave(30, "X0", "door", y=5), hit(35, "J1", -1, 5), cross(40),
                                     bounce(45, 5, 15), bounce(50, 5, 17)], settings=st)
    assert (r.kind, r.winner) == ("point", "A")


def test_q6_counter_outside_play_not_allowed_point_to_the_hitter():
    r = serve(GOOD_SERVE + RETURN + [leave(30, "X0", "door", y=5), hit(35, "J1", -1, 5)])
    assert (r.kind, r.winner, r.to_check) == ("point", "B", "")


# ------------------------------------------------------------------- C6

def test_c6_ball_coming_back_over_the_net_is_the_hitters_point():
    r = serve(GOOD_SERVE + [hit(15, "J3", 7, 15), cross(20), bounce(25, 5, 8), cross(30), bounce(35, 5, 12)])
    assert (r.kind, r.winner) == ("point", "B")


def test_c6_counter_ball_coming_back_played_by_the_other_team_goes_on():
    r = serve(GOOD_SERVE + [hit(15, "J3", 7, 15), cross(20), bounce(25, 5, 8), cross(30),
                            hit(32, "J1", 5, 10.5), cross(34), bounce(40, 5, 15), bounce(45, 5, 17)])
    assert (r.kind, r.winner) == ("point", "A")


# ------------------------------------------------------------------- C7 let

def test_c7_let_net_then_good_box():
    r = serve([net(3), cross(5), bounce(10, 7, 13), bounce(15, 7, 18)])
    assert r.kind == "let"


def test_c7_counter_let_then_mesh_is_a_fault():
    r = serve([net(3), cross(5), bounce(10, 7, 13), wall(15, "high", "mesh")])
    assert (r.kind, r.end_kind) == ("fault", "mesh")


def test_v22_bounce_on_own_side_is_a_net_ball():
    # J1 plays, the ball falls back in his own half: it did not cross the net
    r = serve(GOOD_SERVE + RETURN + [hit(30, "J1", 3, 4), bounce(35, 1, 9)])
    assert (r.kind, r.end_kind, r.winner, r.status) == ("point", "own_side", "B", "balle_au_filet")


def test_v22_counter_ball_out_after_the_crossing_stays_out():
    r = serve(GOOD_SERVE + RETURN + [hit(30, "J1", 3, 4), cross(35), leave(40, "Y20", "over", y=20.3)])
    assert r.status == "dehors"


# ------------------------------------------------------------------- Q5 / D8

def test_q5_ball_out_over_the_back_before_bouncing_is_out():
    r = serve(GOOD_SERVE + RETURN + [hit(30, "J1", 3, 4), cross(35), leave(40, "Y20", "over", y=20.3)])
    assert (r.kind, r.end_kind, r.winner, r.status) == ("point", "out", "B", "dehors")


def _ball(rows):
    return pd.DataFrame(rows, columns=["frame", "X_m", "Y_m", "Z_m"])


def test_q5_counter_high_ball_above_the_court_is_no_exit():
    assert find_exits(_ball([(100, 5, 15, 6.0), (101, 5, 16, 6.2)]), [], S) == []


def test_d8_out_over_the_enclosure():
    exits = find_exits(_ball([(100, 5, 19.8, 4.6), (101, 5, 20.4, 4.5), (102, 5, 20.8, 4.3)]), [], S)
    assert [(e.wall, e.how) for e in exits] == [("Y20", "over")]


def test_d8_counter_through_the_back_glass_is_a_3d_error():
    assert find_exits(_ball([(100, 5, 19.8, 1.5), (101, 5, 20.4, 1.5)]), [], S) == []


def test_d8_counter_wall_contact_seen_is_not_an_exit():
    assert find_exits(_ball([(100, 5, 19.8, 4.6), (101, 5, 20.4, 4.5)]), [100.0], S) == []


def test_d8_out_by_the_door():
    st = RulesSettings(doors=(Door("X10", 9.0, 11.0, 2.0),))
    exits = find_exits(_ball([(100, 9.8, 10, 1.0), (101, 10.3, 10, 1.0)]), [], st)
    assert [(e.wall, e.how) for e in exits] == [("X10", "door")]


def test_d8_counter_side_wall_away_from_the_door_is_a_3d_error():
    st = RulesSettings(doors=(Door("X10", 9.0, 11.0, 2.0),))
    assert find_exits(_ball([(100, 9.8, 5, 1.0), (101, 10.3, 5, 1.0)]), [], st) == []
    assert find_exits(_ball([(100, 9.8, 10, 1.0), (101, 10.3, 10, 1.0)]), [], S) == []  # no door known


def test_d8_bounce_just_beyond_the_wall_goes_to_its_foot():
    evs = [hit(0, "J1", 3, 4), cross(5), bounce(10, 5, 20.05)]
    _clamp_bounces(evs)
    assert (evs[-1].y, evs[-1].how, evs[-1].side) == (20.0, "clamped", "high")
    r = serve([cross(5), bounce(10, 7, 13), evs[-1]])
    assert r.notes  # the clamping is reported


def test_d8_counter_bounce_after_an_exit_stays_outside():
    evs = [hit(0, "J1", 3, 4), cross(5), leave(8, "X10", "door", y=14), bounce(10, 10.6, 14)]
    _clamp_bounces(evs)
    assert (evs[-1].x, evs[-1].how) == (10.6, "")


# ------------------------------------------------------------------- Q3 walls

def test_q3_wall_variant():
    assert court.wall_material("wall_X10", 3.0, 2.5, RulesSettings(wall_variant=1)) == "mesh"
    assert court.wall_material("wall_X10", 3.0, 2.5, RulesSettings(wall_variant=2)) == "glass"


# ------------------------------------------------------------------- AI side

def test_ai_side_is_the_image_side():
    assert side_of_server("far", "left") == "right"
    assert side_of_server("near", "left") == "left"
    assert side_of_server("near", "right") == "right"
    assert side_of_server("?", "left") is None


# ------------------------------------------------------------------- C10

def test_c10_no_arbitrary_line_tolerance():
    assert RulesSettings().line_tolerance_m == 0.0
    assert not court.in_service_box(6.0, 17.0, 2.5, "low")  # 5 cm beyond the service line


def test_c10_measured_tolerance_is_loaded():
    st = RulesSettings.from_dict({"line_tolerance_m": 0.1})
    assert st.line_tolerance_m == 0.1 and not st.errors
    assert court.in_service_box(6.0, 17.0, 2.5, "low", st.line_tolerance_m)


# =================================================================== the walk

def srv(idx, server, side):
    team = PLAYER_TEAM[server]
    half = "low" if team == "A" else "high"
    return Serve(idx, idx * 250, server, team, side, half, 2.5, idx, idx)


def pt(w):
    return Result("point", winner=w, end_kind="winner", hits=[0], hitters=["J1"])


def fault(team="A"):
    return Result("fault", winner="B" if team == "A" else "A", end_kind="net", status="balle_au_filet")


def sides(n, start="right"):
    other = {"right": "left", "left": "right"}
    out, s = [], start
    for _ in range(n):
        out.append(s)
        s = other[s]
    return out


def run_walk(plan, fmt=None):
    """plan: (server, side, result) per serve."""
    serves = [srv(i, p, s) for i, (p, s, _) in enumerate(plan)]
    return walk(serves, [r for _, _, r in plan], fmt, set())


def test_c7_missed_first_serve_then_same_side_is_a_second_serve():
    slots, faults, _ = run_walk([("J1", "right", fault()), ("J1", "right", pt("A")), ("J1", "left", pt("A"))])
    assert len(faults) == 1 and [s.serve_no for s in slots] == [2, 1]


def test_c7_counter_good_serve_then_other_side_is_a_first_serve():
    slots, faults, _ = run_walk([("J1", "right", pt("A")), ("J1", "left", pt("A"))])
    assert not faults and [s.serve_no for s in slots] == [1, 1]


def test_c7_let_then_same_side_is_replayed_as_first_serve():
    let = Result("let", end_kind="let")
    slots, faults, _ = run_walk([("J1", "right", let), ("J1", "right", pt("A"))])
    assert len(slots) == 1 and slots[0].serve_no == 1 and not faults


def test_c7_d3_interrupted_rally_then_same_side_is_replayed():
    stop = Result("interrupted", reason="échange sans événement décisif")
    slots, _, warnings = run_walk([("J1", "right", stop), ("J1", "right", pt("A"))])
    assert len(slots) == 1 and any("rejoué" in w for w in warnings)


def test_d3_interrupted_rally_then_other_side_is_a_point_with_unknown_winner():
    stop = Result("interrupted", reason="échange sans événement décisif")
    slots, _, _ = run_walk([("J1", "right", stop), ("J1", "left", pt("A"))])
    assert slots[0].options == ["A", "B"] and "D3" in slots[0].why


def test_c7_side_error_after_a_second_serve_point_counts_with_a_warning():
    _, _, warnings = run_walk([("J1", "right", fault()), ("J1", "right", pt("A")), ("J1", "right", pt("A"))])
    assert any("erreur de côté" in w for w in warnings)


def test_c7_counter_point_then_other_side_no_warning():
    _, _, warnings = run_walk([("J1", "right", fault()), ("J1", "right", pt("A")), ("J1", "left", pt("A"))])
    assert warnings == []


def test_c2_deciding_point_from_the_same_side_is_a_normal_point():
    plan = [("J1", s, pt(w)) for s, w in zip(sides(6), "ABABAB")] + [("J1", "left", pt("A"))]
    slots, faults, warnings = run_walk(plan, fmt="golden")
    assert len(slots) == 7 and all(len(s.options) == 1 for s in slots)
    assert not faults and warnings == []


def test_c2_counter_same_side_at_30_30_is_rule_4_2():
    plan = [("J1", s, pt(w)) for s, w in zip(sides(4), "ABAB")] + [("J1", "left", pt("A"))]
    slots, _, _ = run_walk(plan, fmt="golden")
    assert slots[3].options == ["B", None]  # D4: point, or a missed 1st serve


# ------------------------------------------------------------------- D4 settled by the game

def _games(plan, first="right"):
    slots, _, _ = run_walk(plan)
    games = group_games(slots, first)
    return games


def test_d4_server_changes_one_point_early_reading_b():
    # J1: right, RIGHT again, then left, right, left; J3 serves next
    plan = ([("J1", "right", pt("A"))] + [("J1", s, pt("A")) for s in ["right", "left", "right", "left"]]
            + [("J3", "right", pt("B"))])
    g = _games(plan)[0]
    settle(g, "golden", 0)
    assert g.slots[0].decided is None and g.slots[0].deduced  # it was a missed 1st serve
    assert g.winner == "A"


def test_d4_counter_server_changes_as_reading_a_expects():
    plan = ([("J1", "right", pt("A"))] + [("J1", s, pt("A")) for s in ["right", "left", "right"]]
            + [("J3", "right", pt("B"))])
    g = _games(plan)[0]
    settle(g, "golden", 0)
    assert g.slots[0].decided == "A" and g.slots[0].deduced


def test_d4_video_ends_before_the_game_does_point_counted_to_check():
    plan = [("J1", "right", pt("A")), ("J1", "right", pt("A")), ("J1", "left", pt("B"))]
    g = _games(plan)[-1]
    assert g.cut
    settle(g, "golden", 0)
    assert g.slots[0].decided == "A" and not g.slots[0].sure and g.slots[0].why


def test_d4_counter_finished_point_then_other_side_is_sure():
    plan = [("J1", "right", pt("A")), ("J1", "left", pt("A"))]
    slots, _, _ = run_walk(plan)
    assert all(len(s.options) == 1 and not s.why for s in slots)


# ------------------------------------------------------------------- C1 / D7 unknown winners

def game(server, winners, tiebreak=False, cut=False, half=None):
    team = PLAYER_TEAM[server]
    h = half or ("low" if team == "A" else "high")
    slots = []
    for i, w in enumerate(winners):
        s = Serve(i, i * 250, server, team, sides(len(winners))[i], h, 2.5, i, i)
        slots.append(Slot(s, pt(w or "A"), 1, [w] if w else ["A", "B"]))
    return Game(server, slots, tiebreak=tiebreak, cut=cut)


def test_c1_incoherent_point_at_40_30_settled_by_the_change_of_server():
    g = game("J1", ["A", "A", "A", "B", None])
    settle(g, "golden", 0)
    assert g.slots[-1].decided == "A" and g.slots[-1].deduced and g.winner == "A"


def test_c1_counter_two_open_points_at_30_30_stay_unknown():
    g = game("J1", ["A", "A", "B", "B", None, None])
    settle(g, "golden", 0)
    assert [s.decided for s in g.slots[-2:]] == ["", ""] and g.winner == ""


def test_d7_unknown_game_winner_makes_the_set_uncertain():
    g = game("J1", ["A", "A", "A", "B", "B", "B", None])  # 3-3, golden point unknown
    sets = _score([g, game("J3", ["B"] * 4)], "golden", S, [])
    assert g.winner == "" and sets[0]["certain"] is False


def test_d7_counter_settled_game_keeps_the_set_certain():
    g = game("J1", ["A", "A", "A", "B", None])
    sets = _score([g, game("J3", ["B"] * 4)], "golden", S, [])
    assert sets[0]["certain"] is True and sets[0]["games"] == {"A": 1, "B": 1}


def test_c1_d7_typed_score_is_shown_and_the_gap_flagged():
    assert shown_scores([[6, 4]], [[6, 3]]) == ([[6, 4]], True)


def test_c1_d7_counter_same_or_no_typed_score():
    assert shown_scores([[6, 3]], [[6, 3]]) == ([[6, 3]], False)
    assert shown_scores(None, [[6, 3]]) == ([[6, 3]], False)


# ------------------------------------------------------------------- D5 / Q1 formats

def games_of(*lengths, tiebreak=False):
    return [game("J1", ["A"] * n, tiebreak=tiebreak) for n in lengths]


def test_q1_one_game_tells_the_format():
    assert detect_format(games_of(7), None)[:2] == ("golden", "detected")
    assert detect_format(games_of(11), None)[0] == "star"
    assert detect_format(games_of(12), None)[0] == "advantage"


def test_q1_counter_short_games_keep_the_default_and_9_is_an_anomaly():
    assert detect_format(games_of(4, 5, 6), None)[:2] == ("golden", "default")
    assert any("impossible" in w for w in detect_format(games_of(9), None)[2])


def test_q1_manual_setting_wins():
    fmt, source, warnings = detect_format(games_of(7), "advantage")
    assert (fmt, source) == ("advantage", "manual") and any("contredit" in w for w in warnings)


def test_q1_counter_no_setting_detects():
    assert detect_format(games_of(7), None)[1] == "detected"


def test_q1_tiebreak_of_9_points_is_no_anomaly():
    assert detect_format(games_of(9, tiebreak=True), None)[2] == []
    assert detect_format(games_of(9), None)[2] != []


def test_d5_most_compatible_format():
    fmt, _, warnings = detect_format(games_of(7, 7, 7, 7, 7, 8), None)
    assert fmt == "golden" and any("8 points" in w for w in warnings)


def test_d5_counter_tie_touching_golden_defaults_to_golden_with_warning():
    fmt, _, warnings = detect_format(games_of(7, 11), None)
    assert fmt == "golden" and any("égalité" in w for w in warnings)


def test_d5_tie_without_golden_is_advantage_set_by_hand():
    fmt, _, warnings = detect_format(games_of(11, 12), None)
    assert fmt == "advantage" and any("à la main" in w for w in warnings)


def test_d5_counter_majority_without_tie_warning():
    fmt, _, warnings = detect_format(games_of(12, 12, 11), None)
    assert fmt == "advantage" and not any("égalité" in w for w in warnings)


# ------------------------------------------------------------------- D6 tie-breaks

ROTATION = ["J1", "J3", "J2", "J4"]


def _held_games(n):
    """n games, each won by the serving team, servers in rotation."""
    return [game(ROTATION[i % 4], [PLAYER_TEAM[ROTATION[i % 4]]] * 4) for i in range(n)]


def _slots(server_runs):
    """Slots of consecutive serves: (server, points) runs."""
    out, i = [], 0
    for server, n in server_runs:
        for _ in range(n):
            s = Serve(i, i * 250, server, PLAYER_TEAM[server], "right", "low", 2.5, i, i)
            out.append(Slot(s, pt("A"), 1, ["A"]))
            i += 1
    return out


def test_d6_tiebreak_seen_from_the_rotation():
    games = group_games(_slots([("J2", 4), ("J4", 1), ("J1", 2), ("J3", 2), ("J2", 2), ("J4", 1)]), "right")
    assert [g.tiebreak for g in games] == [False, True]


def test_d6_counter_normal_rotation_has_no_tiebreak():
    games = group_games(_slots([("J1", 4), ("J3", 5), ("J2", 4), ("J4", 6)]), "right")
    assert not any(g.tiebreak for g in games)


def test_d6_tiebreak_at_6_5_makes_the_games_uncertain():
    warnings: list[str] = []
    tb = game("J4", ["A"] * 7, tiebreak=True)
    sets = _score(_held_games(11) + [tb], "golden", S, warnings)
    assert any("D6" in w for w in warnings) and sets[0]["certain"] is False


def test_d6_counter_tiebreak_at_6_6_is_normal():
    warnings: list[str] = []
    tb = game("J1", ["A"] * 7, tiebreak=True)
    sets = _score(_held_games(12) + [tb], "golden", S, warnings)
    assert not any("D6" in w for w in warnings)
    assert sets[0]["games"] == {"A": 7, "B": 6} and sets[0]["tiebreak"] == {"A": 7, "B": 0}


def _won_set(team):
    server = "J1" if team == "A" else "J3"
    return [game(server, [team] * 4) for _ in range(6)]


def test_d6_super_tiebreak_in_the_third_set():
    st = RulesSettings(third_set="super_tiebreak")
    tb = game("J1", ["A"] * 10 + ["B"] * 8, tiebreak=True, cut=True)
    sets = _score(_won_set("A") + _won_set("B") + [tb], "golden", st, [])
    assert len(sets) == 3 and sets[2]["tiebreak"] == {"A": 10, "B": 8} and sets[2]["finished"]
    # Not over at 7-5 when the third set is a super tie-break
    short = game("J1", ["A"] * 7 + ["B"] * 5, tiebreak=True, cut=True)
    assert len(_score(_won_set("A") + _won_set("B") + [short], "golden", st, [])) == 2


def test_d6_counter_normal_third_set():
    st = RulesSettings(third_set="normal")
    sets = _score(_won_set("A") + _won_set("B") + _held_games(3), "golden", st, [])
    assert len(sets) == 3 and sets[2]["tiebreak"] is None and sum(sets[2]["games"].values()) == 3


# ------------------------------------------------------------------- C8 rotation

def test_c8_wrong_server_is_warned():
    warnings = _rotation_warnings([game("J1", ["A"] * 4), game("J2", ["A"] * 4)])
    assert any("partenaire" in w for w in warnings)


def test_c8_counter_good_rotation_no_warning():
    assert _rotation_warnings(_held_games(4)) == []


def _numbered(games):
    for n, g in enumerate(games, 1):
        g.no_in_set = n
    return games


def test_c8_teams_not_changing_ends_after_game_1_is_warned():
    games = _numbered([game("J1", ["A"] * 4, half="low"), game("J3", ["B"] * 4, half="low"),
                       game("J2", ["A"] * 4, half="low")])
    assert any("C8" in w for w in _rotation_warnings(games))


def test_c8_counter_teams_changing_ends_after_game_1():
    games = _numbered([game("J1", ["A"] * 4, half="low"), game("J3", ["B"] * 4, half="low"),
                       game("J2", ["A"] * 4, half="high")])
    assert not any("C8" in w for w in _rotation_warnings(games))


# =================================================================== the option

def _serves_all():
    return pd.DataFrame([
        {"num": 1, "frame_hit": 100, "serve_player": 1, "team": "near", "side": "right", "phase": "match"},
        {"num": 2, "frame_hit": 300, "serve_player": 1, "team": "near", "side": "left", "phase": "match"},
        {"num": 3, "frame_hit": 500, "serve_player": 4, "team": "far", "side": "left", "phase": "match"},
        {"num": 4, "frame_hit": 700, "serve_player": 3, "team": "far", "side": "right", "phase": "match"},
    ])


def test_rules_engine_gives_the_same_json(match_csvs):
    from spovio_metrics.pipeline import compute_all

    ai = compute_all(dict(match_csvs))
    rules = compute_all({**match_csvs, "serves_all": _serves_all()}, engine="rules")
    assert set(rules) == set(ai)
    assert set(ai["analytics"]) <= set(rules["analytics"])
    assert rules["analytics"]["engine"] == "rules" and "rules" in rules["analytics"]
    assert ai["analytics"]["engine"] == "ai" and "rules" not in ai["analytics"]
    assert rules["analytics"]["rules"]["counts"]["serves"] == 4


def test_unknown_engine_is_refused(match_csvs):
    from spovio_metrics.pipeline import compute_all

    with pytest.raises(ValueError):
        compute_all(dict(match_csvs), engine="other")


def test_settings_file_is_read(tmp_path):
    (tmp_path / "rules_settings.json").write_text(
        '{"deuce_format": "star", "third_set": "super_tiebreak", "set_scores": [[6, 4]], "wall_variant": 7}',
        encoding="utf-8")
    st = RulesSettings.for_match(tmp_path)
    assert (st.deuce_format, st.third_set) == ("star", "super_tiebreak")
    assert st.errors  # the unknown wall variant is reported, not silently used
    assert RulesSettings.for_match(tmp_path / "none") == RulesSettings()


def test_rules_engine_without_serve_file_falls_back_to_the_ai_engine(match_csvs):
    from spovio_metrics.pipeline import compute_all

    d = compute_all(dict(match_csvs), engine="rules")
    assert d["analytics"]["engine"] == "ai" and "unavailable" in d["analytics"]["rules"]
    assert d["analytics"]["match_stats"]["B"]["points_won"] == 3


def test_counter_rules_engine_with_a_serve_file_is_used(match_csvs):
    from spovio_metrics.pipeline import compute_all

    d = compute_all({**match_csvs, "serves_all": _serves_all()}, engine="rules")
    assert d["analytics"]["engine"] == "rules" and "unavailable" not in d["analytics"]["rules"]


# ------------------------------------------------------------------- unsettled rallies

def _rally(events):
    return Serve(0, 0, "J1", "A", "right", "low", 2.5, 0, 0, events)


def test_unsettled_rally_hits_are_played_and_the_last_one_unknown():
    from spovio_rules.match import _unsettled

    s = _rally([hit(15, "J3", 7, 15), hit(30, "J1", 3, 4), hit(45, "J4", 5, 16)])
    played, ends = _unsettled([s], [Result("incoherent")], [], set())
    assert played == [0, 15, 30, 45] and ends == {45}


def test_counter_pickup_after_a_pause_is_not_play():
    from spovio_rules.match import exchange_hits

    # J3 returns, then 4 s later J1 sends the dead ball back to the server
    s = _rally([hit(15, "J3", 7, 15), hit(15 + 4 * 25, "J1", 3, 4)])
    assert exchange_hits(s) == [0, 15]


def test_counter_settled_point_hits_are_not_counted_twice():
    from spovio_rules.match import _unsettled

    s = _rally([hit(15, "J3", 7, 15)])
    assert _unsettled([s], [Result("point", winner="B")], [], set()) == ([], set())
    assert _unsettled([s], [Result("interrupted")], [], {0, 15}) == ([], set())


def test_unsettled_hits_count_in_the_shots_not_in_the_score(match_csvs):
    from spovio_metrics.pipeline import compute_all

    # Synthetic match: rallies 1 and 2 have no deciding event (unknown
    # winner), rally 3 is J1's glass error, rally 4 is cut by the video end
    d = compute_all({**match_csvs, "serves_all": _serves_all()}, engine="rules")
    a = d["analytics"]
    assert [p["winning_team"] for p in d["points"]] == ["?", "?", "B"]  # score unchanged
    assert a["rules"]["counts"]["unsettled_rally_hits"] == 7
    assert sum(a["position"][p]["total_shots"] for p in ("J1", "J2", "J3", "J4")) == 7 + 2
    # each unsettled rally's last hit has an unknown status
    assert sum(a["shots"][p]["status_counts"]["incertain"] for p in ("J1", "J2", "J3", "J4")) == 3
