"""Unit tests for Game of the Week stakes (kreeper/stakes.py)."""
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kreeper import stakes  # noqa: E402


def test_rooting_picks_the_side_that_helps_you():
    games = [
        {"a": "chase", "b": "mike", "stakes": 69,
         "if_a": {"chase": 66, "mike": 70, "me": 91}, "if_b": {"chase": 32, "mike": 94, "me": 94}},
        {"a": "me", "b": "heath", "stakes": 31,
         "if_a": {"me": 90, "heath": 1}, "if_b": {"me": 75, "heath": 5}},
        {"a": "ned", "b": "jared", "stakes": 4,
         "if_a": {"me": 80}, "if_b": {"me": 80}},
    ]
    r = stakes.rooting(games, "me")
    assert r[("chase", "mike")] == ("mike", 3)
    assert r[("me", "heath")] is None          # your own game
    assert r[("ned", "jared")][1] == 0          # doesn't move you
    assert stakes.rooting(games, None) == {}


R2O = {1: "a", 2: "b", 3: "c", 4: "d"}


def _rows(pts):
    """pts: [(roster_id, matchup_id, points)]"""
    return [{"roster_id": r, "matchup_id": m, "points": p} for r, m, p in pts]


def test_tally_counts_the_median_as_a_second_game():
    wk1 = _rows([(1, 1, 120), (2, 1, 100), (3, 2, 110), (4, 2, 90)])
    rec = stakes.tally([wk1], R2O, median=True)
    # a: beat b and top half -> 2-0; b: lost, bottom half... b scored 100,
    # c 110, so top half is a + c
    assert (rec["a"]["wins"], rec["a"]["losses"]) == (2, 0)
    assert (rec["b"]["wins"], rec["b"]["losses"]) == (0, 2)
    assert (rec["c"]["wins"], rec["c"]["losses"]) == (2, 0)
    assert (rec["d"]["wins"], rec["d"]["losses"]) == (0, 2)
    assert rec["a"]["games"] == 1 and rec["a"]["pf"] == 120
    no_med = stakes.tally([wk1], R2O, median=False)
    assert (no_med["a"]["wins"], no_med["a"]["losses"]) == (1, 0)


def test_tally_skips_unscored_weeks_and_counts_ties():
    unscored = _rows([(1, 1, 0), (2, 1, 0), (3, 2, 0), (4, 2, 0)])
    tie = _rows([(1, 1, 100), (2, 1, 100), (3, 2, 90), (4, 2, 80)])
    rec = stakes.tally([unscored, tie], R2O)
    assert rec["a"]["ties"] == 1 and rec["b"]["ties"] == 1
    assert rec["a"]["games"] == 1


def _teams(**means):
    return {o: {"mean": m, "sd": 15.0, "wins": 0, "losses": 0, "ties": 0, "pf": 0.0, "games": 0,
                "actual": None, "weekly": {}} for o, m in means.items()}


def test_pinned_result_is_forced_and_shares_the_seed():
    teams = _teams(a=60, b=140, c=100, d=100)
    sched = {1: [("a", "b"), ("c", "d")]}
    # one week, top 2 make it; a pinned to beat a much better b always banks a win
    won = stakes.simulate_pct(teams, sched, 2, n_sims=2000, pin=(1, "a", "b"))
    lost = stakes.simulate_pct(teams, sched, 2, n_sims=2000, pin=(1, "b", "a"))
    assert won["a"] > lost["a"]
    assert lost["b"] == 100
    # same seed, same pin -> same answer
    assert won == stakes.simulate_pct(teams, sched, 2, n_sims=2000, pin=(1, "a", "b"))


def test_pinned_game_still_plays_for_the_median():
    # the pinned pair keeps its median chance: a strong team pinned to lose
    # its head-to-head game can still bank the median win that week
    teams = _teams(a=200, b=210, c=80, d=80)
    sched = {1: [("a", "b"), ("c", "d")]}
    out = stakes.simulate_pct(teams, sched, 2, n_sims=1000, median=True, pin=(1, "b", "a"))
    # a loses to b but outscores c and d: 1-1 beats c/d's 1-1 on points
    assert out["a"] == 100 and out["b"] == 100


def _fake_league(n_weeks_left=2):
    owners = ["a", "b", "c", "d"]
    teams = _teams(a=120, b=118, c=100, d=90)
    for o in owners:
        teams[o].update(wins=4, losses=4, pf=800.0, games=8, actual=100.0,
                        weekly={11: (teams[o]["mean"], 15.0), 12: (teams[o]["mean"], 15.0)})
    fx = {11: [("a", "b"), ("c", "d")], 12: [("a", "c"), ("b", "d")]}
    settings = {"playoff_teams": 2, "last_regular": 12, "median": False, "slots": []}
    return teams, fx, settings


def test_week_stakes_ranks_every_game_and_stops_after_the_regular_season():
    teams, fx, settings = _fake_league()
    with patch.object(stakes.playoffs, "_settings", return_value=settings), \
         patch.object(stakes.playoffs, "team_strength", return_value=teams), \
         patch.object(stakes.playoffs, "fixtures", return_value=fx):
        out = stakes.week_stakes("L", 2026, 11, n_sims=1500)
        late = stakes.week_stakes("L", 2026, 13, n_sims=10)
    assert [(g["a"], g["b"]) for g in out["games"]] and len(out["games"]) == 2
    assert out["games"][0]["stakes"] >= out["games"][1]["stakes"]
    for g in out["games"]:
        assert g["stakes"] == sum(abs(g["if_a"][o] - g["if_b"][o]) for o in teams)
        assert g["if_a"][g["a"]] >= g["if_b"][g["a"]]    # winning never hurts you
    assert late["games"] == []


def test_median_league_takes_team_strength_as_is():
    # team_strength already averages points for over weeks played (not
    # Sleeper's median-doubled game count), so the stakes sim must not
    # re-blend it a second time
    teams, fx, settings = _fake_league()
    settings["median"] = True
    for t in teams.values():
        t.update(wins=8, losses=8, games=16, weeks=8, actual=100.0)
    before = {o: t["mean"] for o, t in teams.items()}
    with patch.object(stakes.playoffs, "_settings", return_value=settings), \
         patch.object(stakes.playoffs, "team_strength", return_value=teams), \
         patch.object(stakes.playoffs, "fixtures", return_value=fx):
        stakes.week_stakes("L", 2026, 11, n_sims=50)
    for o, t in teams.items():
        assert t["actual"] == 100.0 and t["mean"] == before[o]


def test_records_before_replays_the_results():
    by_week = {1: _rows([(1, 1, 120), (2, 1, 100), (3, 2, 110), (4, 2, 90)]),
               2: _rows([(1, 1, 80), (3, 1, 130), (2, 2, 95), (4, 2, 105)])}
    with patch.object(stakes.sleeper, "get_rosters",
                      return_value=[{"roster_id": r, "owner_id": o} for r, o in R2O.items()]), \
         patch.object(stakes.sleeper, "get_matchups", side_effect=lambda lid, wk: by_week.get(wk, [])):
        rec = stakes.records_before("L", 3, median=False)
        only1 = stakes.records_before("L", 2, median=False)
    assert (rec["a"]["wins"], rec["a"]["losses"]) == (1, 1)
    assert rec["c"]["wins"] == 2 and rec["c"]["pf"] == 240
    assert only1["a"]["games"] == 1
