"""Game of the Week: what each of this week's games is worth.

Ported from the Kreeper League app (kreeper/stakes.py there); B&B's
playoffs.py is byte-identical, so the sim is the Playoffs page's own.

For every game on the slate, the rest of the season is simulated twice, once
with each side taking it (the other games this week still play out), using
the Playoffs page's team strengths and its sim loop (`simulate_pct`, a copy
of `playoffs.simulate` that can pin one result). The gap
between the two runs, summed over every team, is the game's *stakes*: how
many points of playoff odds it moves across the whole league. The biggest
one is the Game of the Week, picked automatically every week.

Both runs share a random seed, so the small per-team differences (the
"root for" tips, often only 2-3 points) aren't just sim noise.

B&B plays the league median every week (`league_average_match`), so a team
that wins its game AND finishes in the top half banks two wins; the sim
already plays that second game for the weeks still to come.

`replay=True` rebuilds each team's record from the week-by-week results
before `week` instead of Sleeper's season-to-date roster totals, so a past
week can be shown as it stood going in (the app's `?preview_week=`).

`h2h` is the two managers' all-time head-to-head, regular season only,
walking Sleeper's previous_league_id chain.
"""
from __future__ import annotations

from typing import Dict, Iterable, List, Optional

from . import playoffs, sleeper


def tally(weeks: Iterable[List[dict]], r2o: Dict[int, str], median: bool = False) -> Dict[str, dict]:
    """{owner: {wins, losses, ties, pf, games}} from raw Sleeper matchup rows,
    one list per played week. With `median`, the top half of the week's
    scorers bank an extra win and the bottom half an extra loss. `games`
    counts weeks played (not median games), so pf / games is a weekly
    average."""
    out: Dict[str, dict] = {}
    for rows in weeks:
        pts: Dict[str, float] = {}
        by: Dict[int, list] = {}
        for r in rows or []:
            o = r2o.get(r.get("roster_id"))
            if not o or r.get("matchup_id") is None:
                continue
            p = float(r.get("points") or 0)
            pts[o] = p
            by.setdefault(r["matchup_id"], []).append(o)
        if not any(pts.values()):
            continue  # not scored yet
        for o in pts:
            rec = out.setdefault(o, {"wins": 0, "losses": 0, "ties": 0, "pf": 0.0, "games": 0})
            rec["pf"] += pts[o]
            rec["games"] += 1
        for pair in by.values():
            if len(pair) != 2:
                continue
            a, b = pair
            if pts[a] == pts[b]:
                out[a]["ties"] += 1
                out[b]["ties"] += 1
            else:
                w, l_ = (a, b) if pts[a] > pts[b] else (b, a)
                out[w]["wins"] += 1
                out[l_]["losses"] += 1
        if median:
            order = sorted(pts, key=pts.get, reverse=True)
            half = len(order) // 2
            for i, o in enumerate(order):
                out[o]["wins" if i < half else "losses"] += 1
    return out


def records_before(league_id: str, week: int, median: bool = False) -> Dict[str, dict]:
    """Every team's record from the results of weeks 1..week-1."""
    r2o = {r["roster_id"]: str(r.get("owner_id")) for r in sleeper.get_rosters(league_id) or []}
    rows = [sleeper.get_matchups(league_id, wk) or [] for wk in range(1, int(week))]
    return tally(rows, r2o, median)


def _apply_records(teams: dict, recs: Dict[str, dict]) -> dict:
    """team_strength's output with wins/losses/pf/actual replaced by `recs`,
    and each weekly mean re-blended on the replayed scoring average."""
    for o, t in teams.items():
        r = recs.get(o) or {"wins": 0, "losses": 0, "ties": 0, "pf": 0.0, "games": 0}
        old_actual = t.get("actual")
        actual = r["pf"] / r["games"] if r["games"] else None
        if old_actual and actual and t.get("games", 0) >= 2 and r["games"] >= 2:
            # team_strength blends 60% projection + 40% actual; swap the actual
            shift = 0.4 * (actual - old_actual)
            t["weekly"] = {wk: (m + shift, sd) for wk, (m, sd) in t.get("weekly", {}).items()}
            if t["weekly"]:
                t["mean"] = sum(m for m, _ in t["weekly"].values()) / len(t["weekly"])
        t.update(wins=r["wins"], losses=r["losses"], ties=r["ties"], pf=r["pf"],
                 games=r["games"], actual=actual)
    return teams


def simulate_pct(teams: dict, schedule: Dict[int, List[tuple]], playoff_teams: int,
                 n_sims: int = 10000, seed: int = 11, median: bool = False,
                 pin: Optional[tuple] = None) -> Dict[str, int]:
    """{owner: playoff_pct}: playoffs.simulate's regular-season loop (same
    draws, same wins-then-points-for seeding, same whole-number rounding),
    plus `pin` = (week, winner, loser) to force one game's result.

    The pinned game is still PLAYED: its scores are redrawn until the right
    side wins, so both teams keep their points for and, in a median league,
    their shot at the median win that week. Kreeper's version dropped the
    game from the week instead, which in B&B would quietly cost both teams
    the median game (about half a win each)."""
    import random
    rng = random.Random(seed)
    # redraws for the pinned game come from their own stream, so every other
    # draw lines up between the two pinned runs (that's what keeps the small
    # per-team gaps from being sim noise)
    pin_rng = random.Random(seed + 1)
    owners = sorted(teams)
    if len(owners) < 2:
        return {}
    made = {o: 0 for o in owners}
    weeks = sorted(schedule)

    def draw(o, wk, r=rng):
        m, d = teams[o].get("weekly", {}).get(wk, (teams[o]["mean"], teams[o]["sd"]))
        return r.gauss(m, d)
    for _ in range(n_sims):
        wins = {o: teams[o]["wins"] + 0.5 * teams[o].get("ties", 0) for o in owners}
        pf = {o: teams[o]["pf"] for o in owners}
        for wk in weeks:
            week_pts = {}
            for a, b in schedule[wk]:
                if a not in teams or b not in teams:
                    continue
                sa, sb = draw(a, wk), draw(b, wk)
                if pin and pin[0] == wk and {a, b} == {pin[1], pin[2]}:
                    for _try in range(200):
                        if (sa >= sb) == (a == pin[1]):
                            break
                        sa, sb = draw(a, wk, pin_rng), draw(b, wk, pin_rng)
                    else:  # a hopeless underdog: just hand over the result
                        if (sa >= sb) != (a == pin[1]):
                            sa, sb = sb, sa
                week_pts[a], week_pts[b] = sa, sb
                pf[a] += sa
                pf[b] += sb
                wins[a if sa >= sb else b] += 1
            if median and week_pts:
                for o in sorted(week_pts, key=week_pts.get, reverse=True)[:len(week_pts) // 2]:
                    wins[o] += 1
        order = sorted(owners, key=lambda o: (-wins[o], -pf[o]))
        for o in order[:playoff_teams]:
            made[o] += 1
    return {o: (max(1, round(100 * made[o] / n_sims)) if made[o] else 0) for o in owners}


def week_stakes(league_id: str, season: int, week: int, n_sims: int = 20000,
                replay: bool = False) -> dict:
    """{"week", "playoff_teams", "base": {owner: pct}, "games": [...]}, games
    sorted biggest stakes first, each {a, b, stakes, if_a: {owner: pct},
    if_b: {owner: pct}}. Empty games once the regular season is over."""
    s = playoffs._settings(league_id)
    if week > s["last_regular"]:
        return {"week": week, "playoff_teams": s["playoff_teams"], "base": {}, "games": []}
    teams = playoffs.team_strength(league_id, season, week, s["slots"], last=s["last_regular"])
    if replay:
        teams = _apply_records(teams, records_before(league_id, week, s["median"]))
    elif s["median"]:
        # Sleeper's roster totals count the median as a second game each week
        # (13 weeks = 26 games), so team_strength's points-per-game is half a
        # real week's score. Re-blend on the weekly average.
        teams = _apply_records(teams, {o: {**t, "games": t.get("games", 0) // 2} for o, t in teams.items()})
    fx = playoffs.fixtures(league_id, week, s["last_regular"])
    slate = fx.get(week) or []
    n_po = min(s["playoff_teams"], len(teams))

    def run(pin=None):
        return simulate_pct(teams, fx, n_po, n_sims=n_sims, seed=11, median=s["median"], pin=pin)

    base = run() if fx else {}
    games = []
    for a, b in slate:
        if a not in teams or b not in teams:
            continue
        # one shared seed for both results, so the gap isn't sim noise
        if_a, if_b = run((week, a, b)), run((week, b, a))
        stakes = sum(abs(if_a.get(o, 0) - if_b.get(o, 0)) for o in teams)
        games.append({"a": a, "b": b, "stakes": stakes, "if_a": if_a, "if_b": if_b})
    games.sort(key=lambda g: -g["stakes"])
    return {"week": week, "playoff_teams": n_po, "base": base, "games": games}


def h2h(league_id: str, a: str, b: str, season: int, week: int) -> dict:
    """All-time regular-season meetings of a and b before (season, week):
    {"a": wins, "b": wins, "games": [(season, week, pts_a, pts_b)], newest first}."""
    out = {"a": 0, "b": 0, "games": []}
    for lg in sleeper.league_chain(league_id):
        lid, yr = lg["league_id"], lg["season"]
        info = sleeper.get_league(lid) or {}
        last = int((info.get("settings") or {}).get("playoff_week_start") or 15) - 1
        if int(yr) == int(season):
            last = min(last, week - 1)
        r2o = {r["roster_id"]: str(r.get("owner_id")) for r in sleeper.get_rosters(lid) or []}
        for wk in range(last, 0, -1):
            rows = sleeper.get_matchups(lid, wk) or []
            by: Dict[int, dict] = {}
            for r in rows:
                if r.get("matchup_id") is not None:
                    by.setdefault(r["matchup_id"], {})[r2o.get(r["roster_id"])] = float(r.get("points") or 0)
            for pts in by.values():
                if a in pts and b in pts and (pts[a] or pts[b]):
                    out["games"].append((yr, wk, pts[a], pts[b]))
                    if pts[a] != pts[b]:
                        out["a" if pts[a] > pts[b] else "b"] += 1
    return out


def rooting(games: List[dict], me: Optional[str]) -> Dict[tuple, Optional[tuple]]:
    """{(a, b): (side_to_root_for, points_it_adds)} for `me`; None for me's own
    game, and a side with 0 points when the result doesn't matter to me."""
    out: Dict[tuple, Optional[tuple]] = {}
    if not me:
        return out
    for g in games:
        if me in (g["a"], g["b"]):
            out[(g["a"], g["b"])] = None
            continue
        da = g["if_a"].get(me, 0) - g["if_b"].get(me, 0)
        out[(g["a"], g["b"])] = (g["a"] if da >= 0 else g["b"], abs(da))
    return out
