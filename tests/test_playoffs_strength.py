"""playoffs.team_strength: the scoring average is per WEEK, even when the
league's records count the weekly median game (two results a week)."""
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kreeper import playoffs  # noqa: E402


def _strength(median_setting, wins, losses, fpts):
    rosters = [{"roster_id": 1, "owner_id": "a", "players": [],
                "settings": {"wins": wins, "losses": losses, "ties": 0, "fpts": fpts, "fpts_decimal": 0}}]
    league = {"settings": {"playoff_week_start": 14, "league_average_match": median_setting},
              "roster_positions": ["QB"]}
    with patch.object(playoffs.sleeper, "get_players", return_value={}), \
         patch.object(playoffs.sleeper, "get_rosters", return_value=rosters), \
         patch.object(playoffs.sleeper, "get_league", return_value=league), \
         patch.object(playoffs.gameday, "week_projections", return_value={}):
        return playoffs.team_strength("L", 2026, 14, ["QB"], last=14)["a"]


def test_median_league_averages_points_over_weeks_not_record_games():
    # 13 weeks with the median game: Sleeper says 20-6 (26 "games")
    t = _strength(1, 20, 6, 1300)
    assert t["games"] == 26 and t["weeks"] == 13
    assert t["actual"] == 100.0
    assert t["mean"] == 100.0          # no projections: strength is the actual average


def test_plain_league_unchanged():
    t = _strength(0, 10, 3, 1300)
    assert t["games"] == t["weeks"] == 13
    assert t["actual"] == 100.0 and t["mean"] == 100.0


def test_explicit_median_flag_overrides_the_setting():
    rosters = [{"roster_id": 1, "owner_id": "a", "players": [],
                "settings": {"wins": 20, "losses": 6, "fpts": 1300}}]
    with patch.object(playoffs.sleeper, "get_players", return_value={}), \
         patch.object(playoffs.sleeper, "get_rosters", return_value=rosters), \
         patch.object(playoffs.gameday, "week_projections", return_value={}):
        t = playoffs.team_strength("L", 2026, 14, ["QB"], last=14, median=True)["a"]
    assert t["actual"] == 100.0
