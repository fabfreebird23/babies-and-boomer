"""Unit tests for the playoff Home's bracket logic (kreeper/playoff_home.py).

Fixture league: ten teams "s1".."s10" seeded 1..10, B&B's assumed format
(semis + Chase R1 Wks 14+15, title Wks 16+17, three-way Wk 16, final Wk 17).
"""
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kreeper import playoff_home as ph  # noqa: E402

SEEDS = [f"s{i}" for i in range(1, 11)]
W = [640, 320, 160, 80, 40, 20, 8, 4, 2, 1]


def fin(pts):
    return {"state": "final", "pts": pts}


def week(**pts):
    """{owner: final score} for one week; keys like s1=120."""
    return {k: fin(v) for k, v in pts.items()}


def flat_dists(weeks=(14, 15, 16, 17), mean=100.0, sd=20.0):
    return {w: {o: (mean, sd) for o in SEEDS} for w in weeks}


# ------------------------------------------------------------------ seeds
def test_seeds_from_records_wins_then_points_for():
    rows = [{"owner": "a", "wins": 10, "losses": 4, "pf": 1500},
            {"owner": "b", "wins": 12, "losses": 2, "pf": 1400},
            {"owner": "c", "wins": 10, "losses": 4, "pf": 1600},
            {"owner": "d", "wins": 9, "losses": 4, "ties": 2, "pf": 1000}]
    # d's two ties make 10 "wins" like a and c; points for breaks it
    assert ph.seeds_from_records(rows) == ["b", "c", "a", "d"]


def test_seeds_from_records_ties_count_half():
    rows = [{"owner": "a", "wins": 10, "losses": 4, "pf": 1500},
            {"owner": "c", "wins": 10, "losses": 4, "pf": 1600},
            {"owner": "d", "wins": 10, "losses": 3, "ties": 1, "pf": 1000}]
    assert ph.seeds_from_records(rows) == ["d", "c", "a"]


def test_seeds_from_sleeper_reads_round1_slots():
    # the real 2026 shape: wb 1v4 (rosters 9, 2), 2v3 (5, 3); lb 5v8 (10, 6), 6v7 (4, 7)
    r2o = {i: f"r{i}" for i in range(1, 11)}
    wb = [{"m": 1, "r": 1, "t1": 9, "t2": 2}, {"m": 2, "r": 1, "t1": 5, "t2": 3},
          {"m": 3, "r": 2, "p": 1, "t1_from": {"w": 1}, "t2_from": {"w": 2}}]
    lb = [{"m": 1, "r": 1, "t1": 10, "t2": 6}, {"m": 2, "r": 1, "t1": 4, "t2": 7}]
    record = ["r9", "r5", "r3", "r2", "r10", "r4", "r7", "r6", "r8", "r1"]
    seeds = ph.seeds_from_sleeper(record, wb, lb, r2o)
    assert seeds == ["r9", "r5", "r3", "r2", "r10", "r4", "r7", "r6", "r8", "r1"]


def test_seeds_from_sleeper_none_until_filled():
    assert ph.seeds_from_sleeper(SEEDS, [{"m": 1, "r": 1, "t1": None, "t2": None}], [], {}) is None


# ---------------------------------------------------------------- lottery
def test_lottery_balls_chase_winner_first_champion_last_rest_worst_first():
    b = ph.lottery_balls(SEEDS, "s2", "s9", W)
    assert b["s9"] == 640 and b["s2"] == 1
    assert b["s10"] == 320 and b["s8"] == 160 and b["s7"] == 80
    assert b["s1"] == 2 and b["s3"] == 4
    assert sorted(b.values()) == sorted(W)


def test_balls_range_for_a_chase_loser():
    alive_title = ["s1", "s2", "s3", "s4"]
    # s10 (worst record) loses: nobody is below him, so 320 whoever wins
    assert ph.balls_range(SEEDS, "s10", alive_title, ["s5", "s6", "s9"], W) == (320, 320)
    # s9 loses: 160, or 320 if s10 goes on to win the Chase
    assert ph.balls_range(SEEDS, "s9", alive_title, ["s5", "s6", "s10"], W) == (160, 320)
    # s5 loses: every possible Chase winner has a worse record, so a fixed 20
    assert ph.balls_range(SEEDS, "s5", alive_title, ["s6", "s7", "s8", "s9", "s10"], W) == (20, 20)


# ------------------------------------------------ mid round 1 (Wk 14 of 17, live)
def _mid_round1():
    scores = {14: {o: {"state": "live", "pts": 10.0, "proj": 110.0, "sd": 18.0} for o in SEEDS}}
    scores[14]["s10"] = {"state": "live", "pts": 22.3, "proj": 95.0, "sd": 15.0}
    scores[14]["s9"] = {"state": "live", "pts": 6.0, "proj": 120.0, "sd": 20.0}
    return ph.bracket_state(SEEDS, scores, flat_dists((15, 16, 17)), None, cur=14, weights=W,
                            n_sims=3000)


def test_mid_round1_games_and_states():
    st = _mid_round1()
    g = st["games"]
    assert (g["sf1"]["a"], g["sf1"]["b"]) == ("s1", "s4")
    assert (g["sf2"]["a"], g["sf2"]["b"]) == ("s2", "s3")
    assert [(g[k]["a"], g[k]["b"]) for k in ("c1", "c2", "c3")] == [("s5", "s8"), ("s6", "s7"), ("s9", "s10")]
    for k in ("sf1", "sf2", "c1", "c2", "c3"):
        assert g[k]["state"] == "live"
        assert [l["week"] for l in g[k]["legs"]] == [14, 15]
        assert g[k]["legs"][1]["a"]["state"] == "future"
    assert g["c3"]["tot_a"] == 6.0 and g["c3"]["tot_b"] == 22.3
    assert g["c3"]["proj_a"] == 220.0 and g["c3"]["proj_b"] == 195.0
    # future slots are "A or B"
    assert g["title"]["state"] == "pending"
    assert g["title"]["cands_a"] == ["s1", "s4"] and g["title"]["cands_b"] == ["s2", "s3"]
    assert g["three"]["state"] == "pending" and g["three"]["cands"] == [["s5", "s8"], ["s6", "s7"], ["s9", "s10"]]
    assert st["status"] == "live" and st["round"] == "round1"
    assert st["alive_chase"] == ["s5", "s8", "s6", "s7", "s9", "s10"]


def test_mid_round1_stakes():
    g = _mid_round1()["games"]
    assert g["c3"]["win_for"] == {"what": "three_way", "week": 16, "balls": 640}
    assert g["c3"]["lose_keeps"]["s10"] == [320, 320]
    assert g["c3"]["lose_keeps"]["s9"] == [160, 320]
    assert g["sf1"]["win_for"]["what"] == "title_berth"
    assert g["title"]["win_for"] == {"what": "trophy", "balls": 1}
    assert g["final"]["win_for"]["balls"] == 640


def test_mid_round1_odds_are_probabilities():
    st = _mid_round1()
    assert abs(sum(st["odds"][o]["champ"] for o in SEEDS) - 100) < 1e-6
    assert abs(sum(st["odds"][o]["chase"] for o in SEEDS) - 100) < 1e-6
    assert all(st["odds"][o]["champ"] == 0 for o in SEEDS[4:])
    assert all(st["odds"][o]["chase"] == 0 for o in SEEDS[:4])
    # s9 projects 25 more than s10 -> favoured
    assert st["games"]["c3"]["p_a"] > 60
    for o in SEEDS:
        assert abs(sum(st["balls"][o].values()) - 100) < 1e-6
    assert st["balls"]["s10"].get(320, 0) + st["balls"]["s10"].get(640, 0) > 99.9


def test_my_game_is_the_viewers_live_game():
    st = _mid_round1()
    assert ph.my_game(st, "s10")["key"] == "c3"
    assert ph.my_game(st, "s1")["key"] == "sf1"
    assert ph.my_game(st, None) is None


# --------------------------------------------------- round 1 over, three-way resolved
def _round1_scores():
    wk = {}
    # semis: s1 beats s4, s3 beats s2; chase: s8 beats s5, s6 beats s7, s10 beats s9
    a = dict(s1=120, s4=100, s2=90, s3=110, s5=80, s8=100, s6=100, s7=90, s9=95, s10=105)
    wk[14] = week(**a)
    wk[15] = week(**a)
    return wk


def test_three_way_resolved_top_two_advance():
    scores = _round1_scores()
    scores[16] = week(s1=100, s3=100, s8=130, s6=90, s10=110)
    st = ph.bracket_state(SEEDS, scores, flat_dists((17,)), None, cur=17, weights=W, n_sims=2000)
    g = st["games"]
    assert [g[k]["winner"] for k in ("sf1", "sf2", "c1", "c2", "c3")] == ["s1", "s3", "s8", "s6", "s10"]
    t = g["three"]
    assert t["teams"] == ["s8", "s6", "s10"]
    assert t["state"] == "final" and t["order"] == ["s8", "s10", "s6"]
    assert t["advance"] == ["s8", "s10"] and t["out"] == "s6"
    assert (g["final"]["a"], g["final"]["b"]) == ("s8", "s10")
    assert g["final"]["state"] == "future" and g["final"]["weeks"] == [17]
    assert (g["title"]["a"], g["title"]["b"]) == ("s1", "s3")
    assert g["title"]["state"] == "live"           # leg 1 final, leg 2 to come
    assert st["alive_chase"] == ["s8", "s10"]
    assert st["round"] == "round2"
    # the three-way's odd man out keeps a record tier
    assert g["three"]["lose_keeps"]["s6"][0] >= 20


def test_three_way_tie_goes_to_higher_seed():
    scores = _round1_scores()
    scores[16] = week(s1=100, s3=100, s8=100, s6=90, s10=100)
    st = ph.bracket_state(SEEDS, scores, flat_dists((17,)), None, cur=17, weights=W, n_sims=0)
    # s8 and s10 tie on 100: s8 (higher seed) ranks first; s6 is out
    assert st["games"]["three"]["order"] == ["s8", "s10", "s6"]


def test_two_week_tie_goes_to_higher_seed():
    scores = _round1_scores()
    scores[14]["s9"], scores[15]["s9"] = fin(100), fin(105)
    scores[14]["s10"], scores[15]["s10"] = fin(105), fin(100)   # 205 v 205
    st = ph.bracket_state(SEEDS, scores, flat_dists((16, 17)), None, cur=16, weights=W, n_sims=0)
    assert st["games"]["c3"]["winner"] == "s9" and st["games"]["c3"]["loser"] == "s10"


# ---------------------------------------------------------------- season complete
def test_season_complete():
    scores = _round1_scores()
    scores[16] = week(s1=100, s3=110, s8=130, s6=90, s10=110)
    scores[17] = week(s1=130, s3=100, s8=90, s10=120)
    st = ph.bracket_state(SEEDS, scores, {}, None, cur=19, weights=W, n_sims=500)
    h = st["honors"]
    # title: s1 230 v s3 210
    assert h["champion"] == "s1" and h["runner_up"] == "s3"
    assert h["chase_winner"] == "s10" and h["reg_champ"] == "s1"
    assert st["status"] == "complete"
    assert all(g["state"] == "final" for g in st["games"].values())
    assert st["odds"]["s1"]["champ"] == 100 and st["odds"]["s10"]["chase"] == 100
    final = ph.lottery_balls(SEEDS, "s1", "s10", W)
    for o in SEEDS:
        assert st["balls"][o] == {final[o]: 100.0}


def test_projected_before_the_playoffs():
    rec = {o: {"wins": 10, "losses": 16, "pf": 1500} for o in SEEDS}
    st = ph.bracket_state(SEEDS, {}, {}, None, cur=13, weights=W, records=rec,
                          projected_seeds=True, n_sims=200)
    assert st["status"] == "projected" and st["projected_seeds"]
    assert st["games"]["sf1"]["state"] == "future"
    # no projection given: the team's regular-season scoring rate stands in
    assert st["games"]["sf1"]["proj_a"] == round(2 * 1500 / 13, 1)


# ------------------------------------------------------------------ the format
def test_format_is_config_driven():
    fmt = {"chase": {"three_way_week": 17, "final_week": 18}, "confirmed": True}
    m = ph.merge_format(fmt)
    assert m["chase"]["pairs"] == [[5, 8], [6, 7], [9, 10]]   # untouched defaults kept
    assert m["chase"]["three_way_week"] == 17 and m["confirmed"] is True
    assert ph.playoff_weeks(m) == [14, 15, 16, 17, 18]
    scores = _round1_scores()
    scores[16] = week(s1=100, s3=110)
    scores[17] = week(s1=100, s3=110, s8=130, s6=90, s10=110)
    st = ph.bracket_state(SEEDS, scores, flat_dists((18,)), fmt, cur=18, weights=W, n_sims=0)
    assert st["games"]["three"]["weeks"] == [17] and st["games"]["three"]["advance"] == ["s8", "s10"]
    assert st["games"]["final"]["weeks"] == [18]


def test_week_plan_labels():
    plan = {p["week"]: p["label"] for p in ph.week_plan(ph.merge_format(None))}
    assert plan[14] == "semis wk 1 · chase R1 wk 1"
    assert plan[16] == "title wk 1 · three-way"
    assert plan[17] == "title wk 2 · chase final"


def test_config_yaml_block_matches_the_assumed_format():
    from kreeper import config
    fmt = ph.merge_format(config.load().get("playoffs"))
    assert fmt["championship"]["semi_weeks"] == [14, 15] and fmt["championship"]["title_weeks"] == [16, 17]
    assert fmt["chase"]["round1_weeks"] == [14, 15] and fmt["chase"]["three_way_week"] == 16
    assert fmt["chase"]["final_week"] == 17 and fmt["tiebreak"] == "higher_seed"


def test_final_results_ignores_a_week_still_being_played():
    scores = _round1_scores()
    scores[16] = week(s1=100, s3=110, s8=130, s6=90, s10=110)
    scores[17] = {o: {"state": "live", "pts": 50.0} for o in ("s1", "s3", "s8", "s10")}
    inp = {"seeds": SEEDS, "records": {}, "scores": scores, "dists": {}, "projected_seeds": False,
           "sleeper_seeded": True}
    with patch.object(ph, "load_inputs", return_value=inp), patch.object(ph, "nfl_week", return_value=17), \
         patch.object(ph, "_weights", return_value=W):
        res = ph.final_results("x", 2026)
    assert res["champion"] is None and res["chase_winner"] is None
    scores[17] = week(s1=130, s3=100, s8=90, s10=120)
    with patch.object(ph, "load_inputs", return_value=inp), patch.object(ph, "nfl_week", return_value=18), \
         patch.object(ph, "_weights", return_value=W):
        res = ph.final_results("x", 2026)
    assert res["champion"] == "s1" and res["chase_winner"] == "s10"
