import random

from kreeper import playoffs


def _teams(means):
    return {o: {"mean": m, "sd": 1.0, "wins": 0, "losses": 0, "ties": 0, "pf": 0.0} for o, m in means.items()}


def test_bracket_favours_the_strongest_seed():
    t = _teams({"a": 200, "b": 100, "c": 90, "d": 80})
    rng = random.Random(1)
    assert all(playoffs._bracket(rng, t, ["a", "b", "c", "d"], [2, 2]) == "a" for _ in range(50))


def test_simulate_title_odds_sum_to_100():
    t = _teams({"a": 150, "b": 140, "c": 130, "d": 120, "e": 110, "f": 100})
    sched = {1: [("a", "b"), ("c", "d"), ("e", "f")]}
    out = playoffs.simulate(t, sched, 4, n_sims=2000, round_weeks=[2, 2])
    total = sum(v["title_pct"] for v in out["teams"].values())
    assert 99 <= total <= 101
    assert out["teams"]["a"]["title_pct"] > out["teams"]["d"]["title_pct"]
    # without round_weeks the output is unchanged (stakes.py relies on that)
    assert "title_pct" not in playoffs.simulate(t, sched, 4, n_sims=200)["teams"]["a"]


_BRACKET = [
    {"m": 1, "r": 1, "w": None, "l": None, "t1": 1, "t2": 4},
    {"m": 2, "r": 1, "w": None, "l": None, "t1": 2, "t2": 3},
    {"p": 1, "m": 3, "r": 2, "w": None, "l": None, "t1": None, "t2": None,
     "t1_from": {"w": 1}, "t2_from": {"w": 2}},
    {"p": 3, "m": 4, "r": 2, "w": None, "l": None, "t1": None, "t2": None,
     "t1_from": {"l": 1}, "t2_from": {"l": 2}},
]
_R2O = {1: "a", 2: "b", 3: "c", 4: "d"}


def test_bracket_title_odds_sum_to_100_and_favour_the_strongest():
    t = _teams({"a": 150, "b": 140, "c": 130, "d": 120, "e": 200})
    out = playoffs.bracket_title_odds(t, _BRACKET, _R2O, [2, 2], n_sims=2000)
    assert 99 <= sum(out.values()) <= 101
    assert "e" not in out                      # not in the bracket, no title odds
    assert out["a"] > out.get("d", 0)


def test_bracket_title_odds_keeps_decided_matches():
    t = _teams({"a": 150, "b": 140, "c": 130, "d": 120})
    played = [dict(m) for m in _BRACKET]
    played[0]["w"], played[0]["l"] = 4, 1      # d upset a
    out = playoffs.bracket_title_odds(t, played, _R2O, [2, 2], n_sims=500)
    assert "a" not in out and set(out) <= {"b", "c", "d"}
    played[2]["w"] = 4                         # and won the final
    assert playoffs.bracket_title_odds(t, played, _R2O, [2, 2], n_sims=10) == {"d": 100.0}


def test_bracket_title_odds_without_a_final_is_empty():
    assert playoffs.bracket_title_odds(_teams({"a": 1}), [], _R2O, [1]) == {}
