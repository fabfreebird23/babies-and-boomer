"""Home during the playoffs: B&B's two brackets, played out from real scores.

The format (config.yaml `playoffs:`; the league's own bracket graphic):

  * Championship Bracket, seeds 1-4: 1 v 4 and 2 v 3 over two weeks (the
    semis, Wks 14+15), the winners meet over two more (the title game,
    Wks 16+17). Every game is decided by the two weeks' total.
  * "Chase for the Pick", seeds 5-10: round 1 is 5 v 8, 6 v 7 and 9 v 10 over
    the same two weeks; the three winners play a THREE-WAY in Wk 16 (one
    week, each team's own score, the top two go on); the two survivors play
    head to head in Wk 17. The Chase winner gets the most lottery balls.

Sleeper only half-models the Chase (its losers bracket has 5v8 / 6v7 and then
a head-to-head; 9 v 10 has no bracket id and the three-way doesn't exist), so
everything here is computed from each roster's WEEKLY POINTS, never from
Sleeper's bracket w/l fields. Ties on points go to the higher regular-season
seed (config `tiebreak: higher_seed`).

Seeds are Sleeper's: its brackets' round-1 slots when they're filled, else
the roster records (wins include the weekly league-median game; ties on
points for). season.standings() counts head-to-head only and ranks
differently — don't seed from it.

Two layers:
  * pure logic (no I/O): seeds_from_*, lottery_balls, bracket_state — unit
    tested with fixture data in tests/test_playoff_home.py;
  * Sleeper loaders at the bottom (playoff_format, nfl_week, load_inputs,
    live_state, final_results), which only gather plain dicts for the above.

No Streamlit in here.
"""
from __future__ import annotations

import math
import random
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

DEFAULT_WEIGHTS = [640, 320, 160, 80, 40, 20, 8, 4, 2, 1]

# The format as assumed until the commissioner confirms it — config.yaml's
# `playoffs:` block overrides any of it.
DEFAULT_FORMAT: Dict[str, Any] = {
    "confirmed": False,
    "championship": {"semis": [[1, 4], [2, 3]], "semi_weeks": [14, 15], "title_weeks": [16, 17]},
    "chase": {"pairs": [[5, 8], [6, 7], [9, 10]], "round1_weeks": [14, 15],
              "three_way_week": 16, "advance": 2, "final_week": 17},
    "tiebreak": "higher_seed",
}

GAME_ORDER = ["sf1", "sf2", "c1", "c2", "c3", "title", "three", "final"]


# =================================================================== format
def merge_format(cfg: Optional[dict]) -> dict:
    """DEFAULT_FORMAT with config.yaml's `playoffs:` block laid over it."""
    out = {k: (dict(v) if isinstance(v, dict) else v) for k, v in DEFAULT_FORMAT.items()}
    for k, v in (cfg or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = {**out[k], **v}
        else:
            out[k] = v
    return out


def playoff_weeks(fmt: dict) -> List[int]:
    c, h = fmt["championship"], fmt["chase"]
    wks = set(c["semi_weeks"]) | set(c["title_weeks"]) | set(h["round1_weeks"])
    wks |= {int(h["three_way_week"]), int(h["final_week"])}
    return sorted(int(w) for w in wks)


def week_plan(fmt: dict) -> List[dict]:
    """[{week, n, of, label}] — what each playoff week is, for the timeline."""
    c, h = fmt["championship"], fmt["chase"]
    out = []
    for w in playoff_weeks(fmt):
        bits = []
        if w in c["semi_weeks"]:
            bits.append(f"semis wk {c['semi_weeks'].index(w) + 1}")
        if w in c["title_weeks"]:
            bits.append(f"title wk {c['title_weeks'].index(w) + 1}")
        if w in h["round1_weeks"]:
            bits.append(f"chase R1 wk {h['round1_weeks'].index(w) + 1}")
        if w == int(h["three_way_week"]):
            bits.append("three-way")
        if w == int(h["final_week"]):
            bits.append("chase final")
        short = []
        if w in c["semi_weeks"]:
            short.append("semis")
        if w in c["title_weeks"]:
            short.append(f"title wk {c['title_weeks'].index(w) + 1}")
        if w in h["round1_weeks"]:
            short.append(f"R1 wk {h['round1_weeks'].index(w) + 1}")
        if w == int(h["three_way_week"]):
            short.append("3-way")
        if w == int(h["final_week"]):
            short.append("final")
        out.append({"week": w, "label": " · ".join(bits), "short": " · ".join(short)})
    return out


# ==================================================================== seeds
def seeds_from_records(rows: Iterable[dict]) -> List[str]:
    """Owner ids best first, Sleeper's way: wins (a tie is half a win), then
    points for. `rows`: [{owner, wins, losses, ties, pf}]."""
    rows = list(rows)
    rows.sort(key=lambda r: (-(float(r.get("wins", 0)) + 0.5 * float(r.get("ties", 0) or 0)),
                             -float(r.get("pf", 0))))
    return [str(r["owner"]) for r in rows]


def seeds_from_sleeper(record_order: Sequence[str], wb: Sequence[dict], lb: Sequence[dict],
                       r2o: Dict[int, str]) -> Optional[List[str]]:
    """Seeds 1-8 from Sleeper's filled round-1 bracket slots (1v4 and 2v3 in
    the winners bracket, 5v8 and 6v7 in the losers'), the rest by record.
    None until Sleeper has filled them (or if they don't look like that)."""
    def r1(br):
        ms = sorted((m for m in br or [] if m.get("r") == 1), key=lambda m: m.get("m", 0))
        if len(ms) != 2 or not all(m.get("t1") and m.get("t2") for m in ms):
            return None
        try:
            return [[r2o[int(m["t1"])], r2o[int(m["t2"])]] for m in ms]
        except (KeyError, ValueError, TypeError):
            return None
    w, l = r1(wb), r1(lb)
    if not (w and l):
        return None
    top = [w[0][0], w[1][0], w[1][1], w[0][1], l[0][0], l[1][0], l[1][1], l[0][1]]
    if len(set(top)) != 8:
        return None
    rest = [o for o in record_order if o not in top]
    return top + rest


# ================================================================== lottery
def lottery_balls(seeds: Sequence[str], champ: Optional[str], chase_winner: Optional[str],
                  weights: Sequence[int] = DEFAULT_WEIGHTS) -> Dict[str, int]:
    """Next year's lottery balls for one (champion, Chase winner) outcome:
    the Chase winner gets weights[0], the champion weights[-1], everyone else
    weights[1..] by regular-season record worst to best (seeds reversed)."""
    w = list(weights)
    out: Dict[str, int] = {}
    if chase_winner:
        out[chase_winner] = w[0]
    if champ:
        out[champ] = w[-1]
    rest = [o for o in reversed(list(seeds)) if o not in (champ, chase_winner)]
    for i, o in enumerate(rest):
        out[o] = w[min(1 + i, len(w) - 1)]
    return out


def balls_range(seeds: Sequence[str], owner: str, champ_cands: Iterable[str],
                chase_cands: Iterable[str], weights: Sequence[int] = DEFAULT_WEIGHTS) -> Tuple[int, int]:
    """(fewest, most) balls `owner` ends with if he wins neither the title
    nor the Chase, over every champion / Chase winner still possible."""
    cc = [c for c in champ_cands if c != owner] or [None]
    hh = [h for h in chase_cands if h != owner] or [None]
    vals = {lottery_balls(seeds, c, h, weights)[owner] for c in cc for h in hh}
    return min(vals), max(vals)


# ============================================================ bracket state
def _leg(o: str, wk: int, scores: dict, dists: dict, fallback: Dict[str, Tuple[float, float]]) -> dict:
    """One team's week: {state: final|live|future, pts, proj, sd}."""
    k = (scores.get(wk) or {}).get(o)
    if k:
        st = k.get("state", "final")
        pts = float(k.get("pts") or 0.0)
        if st == "final":
            return {"state": "final", "pts": pts, "proj": pts, "sd": 0.0}
        return {"state": "live", "pts": pts, "proj": float(k.get("proj", pts)),
                "sd": max(float(k.get("sd", 0.0) or 0.0), 0.1), "left": k.get("left")}
    m, sd = (dists.get(wk) or {}).get(o) or fallback.get(o) or (100.0, 25.0)
    return {"state": "future", "pts": None, "proj": float(m), "sd": float(sd)}


def _state_of(legs: List[dict]) -> str:
    sts = {l["state"] for l in legs}
    if sts == {"final"}:
        return "final"
    if sts == {"future"}:
        return "future"
    return "live"


def _p_ahead(ma, sa, mb, sb) -> float:
    s = math.sqrt(sa * sa + sb * sb)
    if s < 1e-9:
        return 1.0 if ma > mb else 0.0 if ma < mb else 0.5
    return 0.5 * (1 + math.erf((ma - mb) / (s * math.sqrt(2))))


def bracket_state(seeds: Sequence[str], scores: Dict[int, Dict[str, dict]],
                  dists: Optional[Dict[int, Dict[str, Tuple[float, float]]]] = None,
                  fmt: Optional[dict] = None, cur: int = 0,
                  weights: Sequence[int] = DEFAULT_WEIGHTS, records: Optional[Dict[str, dict]] = None,
                  last_champ: Optional[str] = None, projected_seeds: bool = False,
                  n_sims: int = 6000, seed: int = 7) -> dict:
    """Everything the playoff Home shows, from plain data.

    seeds   owner ids, seed 1 first.
    scores  {week: {owner: {state: "final"|"live", pts, proj, sd}}} for the
            weeks that are over or being played (`proj`/`sd` = the live
            outlook's projected final and its spread).
    dists   {week: {owner: (mean, sd)}} projections for weeks still to come.
    cur     the NFL week being played now.

    Returns {fmt, cur, weeks, plan, status, projected_seeds, seeds, games,
    alive, odds, balls, honors}; see the keys built below.
    """
    fmt = merge_format(fmt)
    dists = dists or {}
    records = records or {}
    seeds = [str(o) for o in seeds]
    seed_of = {o: i + 1 for i, o in enumerate(seeds)}
    by_seed = lambda n: seeds[n - 1] if 0 < n <= len(seeds) else None  # noqa: E731
    fallback = {}
    for o, r in records.items():
        g = int(r.get("wins", 0)) + int(r.get("losses", 0)) + int(r.get("ties", 0) or 0)
        if g:
            # median weeks count twice in the record, so games = weeks * 2
            fallback[o] = (float(r.get("pf", 0)) / max(1, g / 2), 25.0)
    champ_f, chase_f = fmt["championship"], fmt["chase"]
    higher = lambda a, b: a if seed_of.get(a, 99) <= seed_of.get(b, 99) else b  # noqa: E731

    def h2h(key, side, a, b, weeks, cands_a=None, cands_b=None):
        g = {"key": key, "side": side, "kind": "h2h", "weeks": list(weeks), "a": a, "b": b,
             "seed_a": seed_of.get(a), "seed_b": seed_of.get(b),
             "cands_a": cands_a or ([a] if a else []), "cands_b": cands_b or ([b] if b else []),
             "state": "future", "winner": None, "loser": None, "legs": [],
             "tot_a": 0.0, "tot_b": 0.0, "proj_a": None, "proj_b": None, "p_a": None}
        if not (a and b):
            g["state"] = "pending"
            return g
        legs = [{"week": w, "a": _leg(a, w, scores, dists, fallback), "b": _leg(b, w, scores, dists, fallback)}
                for w in weeks]
        g["legs"] = legs
        g["state"] = _state_of([l["a"] for l in legs] + [l["b"] for l in legs])
        g["tot_a"] = round(sum(l["a"]["pts"] or 0.0 for l in legs), 2)
        g["tot_b"] = round(sum(l["b"]["pts"] or 0.0 for l in legs), 2)
        g["proj_a"] = round(sum(l["a"]["proj"] for l in legs), 1)
        g["proj_b"] = round(sum(l["b"]["proj"] for l in legs), 1)
        if g["state"] == "final":
            ta, tb = g["tot_a"], g["tot_b"]
            win = a if ta > tb else b if tb > ta else higher(a, b)
            g["winner"], g["loser"] = win, (b if win == a else a)
            g["p_a"] = 100.0 if win == a else 0.0
        else:
            sa = math.sqrt(sum(l["a"]["sd"] ** 2 for l in legs))
            sb = math.sqrt(sum(l["b"]["sd"] ** 2 for l in legs))
            g["p_a"] = round(100 * _p_ahead(g["proj_a"], sa, g["proj_b"], sb), 1)
        return g

    games: Dict[str, dict] = {}
    # ---- the Championship Bracket
    for i, (sa_, sb_) in enumerate(champ_f["semis"]):
        games[f"sf{i + 1}"] = h2h(f"sf{i + 1}", "champ", by_seed(sa_), by_seed(sb_), champ_f["semi_weeks"])
    sf = [games[k] for k in ("sf1", "sf2")]
    games["title"] = h2h("title", "champ", sf[0]["winner"], sf[1]["winner"], champ_f["title_weeks"],
                         cands_a=[sf[0]["a"], sf[0]["b"]] if not sf[0]["winner"] else None,
                         cands_b=[sf[1]["a"], sf[1]["b"]] if not sf[1]["winner"] else None)
    # ---- the Chase
    r1 = []
    for i, (sa_, sb_) in enumerate(chase_f["pairs"]):
        k = f"c{i + 1}"
        games[k] = h2h(k, "chase", by_seed(sa_), by_seed(sb_), chase_f["round1_weeks"])
        r1.append(games[k])
    w3 = int(chase_f["three_way_week"])
    three = {"key": "three", "side": "chase", "kind": "three", "weeks": [w3],
             "teams": [g["winner"] for g in r1], "cands": [[g["a"], g["b"]] for g in r1],
             "state": "pending", "legs": [], "order": [], "advance": [], "out": None, "p_adv": {}}
    if all(three["teams"]):
        three["legs"] = [{"owner": o, "seed": seed_of.get(o), **_leg(o, w3, scores, dists, fallback)}
                         for o in three["teams"]]
        three["state"] = _state_of(three["legs"])
        if three["state"] == "final":
            order = sorted(three["legs"], key=lambda l: (-l["pts"], l["seed"] or 99))
            three["order"] = [l["owner"] for l in order]
            n_adv = int(chase_f.get("advance", 2))
            three["advance"], three["out"] = three["order"][:n_adv], three["order"][n_adv]
    games["three"] = three
    adv = three["advance"]
    games["final"] = h2h("final", "chase", adv[0] if adv else None, adv[1] if adv else None,
                         [int(chase_f["final_week"])])
    if not adv:
        alive3 = [o for o in three["teams"] if o] if all(three["teams"]) else []
        games["final"]["cands_a"] = alive3 or [o for c in three["cands"] for o in c]
        games["final"]["cands_b"] = []

    # ---- who's still alive
    champ = games["title"]["winner"]
    chase_w = games["final"]["winner"]
    if champ:
        alive_title = [champ]
    else:
        alive_title = [o for g in sf for o in ((g["winner"],) if g["winner"] else (g["a"], g["b"])) if o]
    if chase_w:
        alive_chase = [chase_w]
    elif games["final"]["a"]:
        alive_chase = [games["final"]["a"], games["final"]["b"]]
    elif all(three["teams"]):
        alive_chase = list(three["teams"])
    else:
        alive_chase = [o for g in r1 for o in ((g["winner"],) if g["winner"] else (g["a"], g["b"])) if o]

    # ---- what each game plays for, and what its loser keeps
    def keeps(o):
        return list(balls_range(seeds, o, alive_title, alive_chase, weights)) if o else None
    for k in ("sf1", "sf2"):
        g = games[k]
        g["win_for"] = {"what": "title_berth", "weeks": champ_f["title_weeks"]}
    games["title"]["win_for"] = {"what": "trophy", "balls": int(weights[-1])}
    for g in r1:
        g["win_for"] = {"what": "three_way", "week": w3, "balls": int(weights[0])}
    three["win_for"] = {"what": "chase_final", "week": int(chase_f["final_week"]), "balls": int(weights[0])}
    games["final"]["win_for"] = {"what": "chase", "balls": int(weights[0])}
    for k, g in games.items():
        teams = (three["teams"] if all(three["teams"]) else [o for c in three["cands"] for o in c]) \
            if k == "three" else list(dict.fromkeys((g.get("cands_a") or []) + (g.get("cands_b") or [])))
        g["lose_keeps"] = {o: keeps(o) for o in teams if o}

    # ---- odds: play the rest out
    odds, balls = _simulate(seeds, seed_of, games, scores, dists, fallback, fmt, weights, n_sims, seed)
    if odds:
        for k, g in games.items():
            if g["kind"] == "h2h" and g["a"] and g["b"] and g["state"] != "final":
                g["p_a"] = round(odds["_games"].get(k, g["p_a"] or 50.0), 1)
        if three["state"] != "final" and all(three["teams"]):
            three["p_adv"] = {o: round(odds[o]["final"], 1) for o in three["teams"]}
        odds.pop("_games", None)

    # ---- the round being played (for headers)
    weeks = playoff_weeks(fmt)
    if cur < weeks[0]:
        status = "projected"
    elif champ and chase_w:
        status = "complete"
    else:
        status = "live"
    rnd = "round1" if cur <= max(champ_f["semi_weeks"]) else "round2"

    honors = {"reg_champ": seeds[0] if seeds else None, "champion": champ,
              "runner_up": games["title"]["loser"], "chase_winner": chase_w, "last_champ": last_champ}
    return {"fmt": fmt, "cur": cur, "weeks": weeks, "plan": week_plan(fmt), "status": status,
            "round": rnd, "projected_seeds": bool(projected_seeds), "seeds": seeds, "seed_of": seed_of,
            "records": records, "games": games, "alive_title": alive_title, "alive_chase": alive_chase,
            "odds": odds, "balls": balls, "honors": honors, "weights": list(weights)}


def _simulate(seeds, seed_of, games, scores, dists, fallback, fmt, weights, n_sims, seed):
    """Monte Carlo of everything not yet final. ({owner: {champ, runner,
    chase, three, final}} in %, plus "_games": {key: % for side a}) and
    {owner: {balls: %}}. ({}, {}) when n_sims is 0."""
    if not n_sims or not seeds:
        return {}, {}
    rng = random.Random(seed)
    champ_f, chase_f = fmt["championship"], fmt["chase"]
    w3, wf = int(chase_f["three_way_week"]), int(chase_f["final_week"])
    weeks = playoff_weeks(fmt)
    legs = {(o, w): _leg(o, w, scores, dists, fallback) for o in seeds for w in weeks}
    fixed = {k: (l["pts"] if l["state"] == "final" else None) for k, l in legs.items()}
    rnd_ = {k: (l["proj"], l["sd"]) for k, l in legs.items()}
    cnt = {o: {"champ": 0, "runner": 0, "chase": 0, "three": 0, "final": 0} for o in seeds}
    gw = {k: 0 for k in games}
    bal = {o: {} for o in seeds}
    by_seed = lambda n: seeds[n - 1]  # noqa: E731
    n_adv = int(chase_f.get("advance", 2))

    for _ in range(n_sims):
        v = {}
        for k, f in fixed.items():
            if f is None:
                m, s = rnd_[k]
                v[k] = rng.gauss(m, s)
            else:
                v[k] = f

        def play(a, b, wks, key=None):
            ta = sum(v[(a, w)] for w in wks)
            tb = sum(v[(b, w)] for w in wks)
            win = a if ta > tb else b if tb > ta else (a if seed_of[a] <= seed_of[b] else b)
            if key and win == games[key]["a"]:
                gw[key] += 1
            return win, (b if win == a else a)
        s1, _l1 = play(by_seed(champ_f["semis"][0][0]), by_seed(champ_f["semis"][0][1]), champ_f["semi_weeks"], "sf1")
        s2, _l2 = play(by_seed(champ_f["semis"][1][0]), by_seed(champ_f["semis"][1][1]), champ_f["semi_weeks"], "sf2")
        ch, ru = play(s1, s2, champ_f["title_weeks"],
                      "title" if games["title"]["a"] else None)
        cw = []
        for i, (a, b) in enumerate(chase_f["pairs"]):
            cw.append(play(by_seed(a), by_seed(b), chase_f["round1_weeks"], f"c{i + 1}")[0])
        order = sorted(cw, key=lambda o: (-v[(o, w3)], seed_of[o]))
        adv = order[:n_adv]
        fw, _fl = play(adv[0], adv[1], [wf], "final" if games["final"]["a"] else None)
        cnt[ch]["champ"] += 1
        cnt[ru]["runner"] += 1
        cnt[fw]["chase"] += 1
        for o in cw:
            cnt[o]["three"] += 1
        for o in adv:
            cnt[o]["final"] += 1
        for o, b in lottery_balls(seeds, ch, fw, weights).items():
            bal[o][b] = bal[o].get(b, 0) + 1
    odds = {o: {k: 100.0 * c / n_sims for k, c in d.items()} for o, d in cnt.items()}
    odds["_games"] = {k: 100.0 * c / n_sims for k, c in gw.items()}
    balls = {o: {b: 100.0 * c / n_sims for b, c in sorted(d.items(), key=lambda x: -x[0])} for o, d in bal.items()}
    return odds, balls


def my_game(state: dict, me: Optional[str]) -> Optional[dict]:
    """The viewer's game right now: the latest game he's in (a live one
    first, then the next one he's set to play, then the last one he played)."""
    if not me:
        return None
    mine = []
    for k in GAME_ORDER:
        g = state["games"][k]
        if g["kind"] == "three":
            if me in (g.get("teams") or []):
                mine.append(g)
        elif me in (g.get("a"), g.get("b")):
            mine.append(g)
    if not mine:
        return None
    for want in ("live", "future"):
        for g in mine:
            if g["state"] == want:
                return g
    return mine[-1]


# ================================================================== loaders
# Everything below talks to Sleeper; everything above is pure.
def playoff_format() -> dict:
    from . import config
    try:
        return merge_format(config.load().get("playoffs"))
    except Exception:  # noqa: BLE001
        return merge_format(None)


def nfl_week() -> int:
    """The NFL week being played (NOT clamped to the regular season the way
    season.current_week() is). 0 before the season; 19 once the NFL's
    postseason has started (every fantasy week is over)."""
    from . import sleeper
    try:
        stt = sleeper._disk("nfl_state", 3600, lambda: sleeper._get("state/nfl") or {})  # noqa: SLF001
    except Exception:  # noqa: BLE001
        return 0
    typ = str(stt.get("season_type") or "")
    if typ == "post":
        return 19
    if typ in ("pre", "off"):
        return 0
    try:
        return int(stt.get("week") or 0)
    except (TypeError, ValueError):
        return 0


def _records(league_id: str) -> Tuple[Dict[str, dict], Dict[int, str]]:
    from . import sleeper
    rec, r2o = {}, {}
    for r in sleeper.get_rosters(league_id) or []:
        o = str(r.get("owner_id"))
        r2o[int(r["roster_id"])] = o
        s = r.get("settings") or {}
        rec[o] = {"owner": o, "wins": int(s.get("wins") or 0), "losses": int(s.get("losses") or 0),
                  "ties": int(s.get("ties") or 0),
                  "pf": float(s.get("fpts") or 0) + float(s.get("fpts_decimal") or 0) / 100}
    return rec, r2o


def load_inputs(league_id: str, season: int, cur: int, fmt: dict,
                projections: bool = True, live_ttl: int = 120) -> dict:
    """Gather the plain data bracket_state needs from Sleeper (read-only)."""
    from . import gameday, playoffs, sleeper
    rec, r2o = _records(league_id)
    order = seeds_from_records(rec.values())
    try:
        wb = sleeper.get_winners_bracket(league_id)
        lb = sleeper._disk(f"loser_bracket_{league_id}", 86400,  # noqa: SLF001
                           lambda: sleeper._get(f"league/{league_id}/losers_bracket") or [])  # noqa: SLF001
    except Exception:  # noqa: BLE001
        wb = lb = []
    weeks = playoff_weeks(fmt)
    last_regular = weeks[0] - 1
    sl = seeds_from_sleeper(order, wb, lb, r2o) if cur > last_regular - 1 else None
    seeds = sl or order
    projected_seeds = cur <= last_regular

    scores: Dict[int, Dict[str, dict]] = {}
    players = pos_of = team_of = None
    for wk in weeks:
        if wk > cur:
            continue
        rows = sleeper.get_matchups(league_id, wk, ttl=live_ttl if wk == cur else 1800) or []
        games = gameday.load_week(season, wk) if wk == cur else {}
        done = wk < cur or (games and gameday.week_complete(games))
        proj = {}
        if not done and projections:
            proj = gameday.week_projections(season, wk) or {}
            if players is None:
                players = sleeper.get_players() or {}
                pos_of = {str(k): (v.get("position") or "") for k, v in players.items()}
                team_of = {str(k): (v.get("team") or "") for k, v in players.items()}
        out = {}
        for r in rows:
            o = r2o.get(int(r.get("roster_id") or 0))
            if not o:
                continue
            pts = float(r.get("points") or 0)
            if done:
                out[o] = {"state": "final", "pts": pts}
            elif projections:
                so = gameday.side_outlook(r.get("starters") or [], r.get("players_points") or {},
                                          proj, pos_of, team_of, games)
                out[o] = {"state": "live", "pts": pts, "proj": max(so["final"], pts),
                          "sd": so["sd"], "left": so["left"]}
            else:
                out[o] = {"state": "live", "pts": pts, "proj": pts, "sd": 0.1}
        scores[wk] = out

    dists: Dict[int, Dict[str, Tuple[float, float]]] = {}
    future = [w for w in weeks if w > cur]
    if future and projections:
        try:
            s = playoffs._settings(league_id)  # noqa: SLF001
            strength = playoffs.team_strength(league_id, season, future[0], s["slots"], last=future[-1])
            for o, t in strength.items():
                for wk, (m, sd) in (t.get("weekly") or {}).items():
                    dists.setdefault(int(wk), {})[o] = (float(m), float(sd))
                for wk in future:
                    dists.setdefault(wk, {}).setdefault(o, (float(t.get("mean", 100.0)), float(t.get("sd", 22.0))))
        except Exception:  # noqa: BLE001 — projections are a nicety; records fill in
            pass
    return {"seeds": seeds, "records": rec, "scores": scores, "dists": dists,
            "projected_seeds": projected_seeds, "sleeper_seeded": bool(sl)}


def _weights() -> List[int]:
    from . import config
    try:
        w = config.load().get("lottery", {}).get("weights")
        return [int(x) for x in w] if w else list(DEFAULT_WEIGHTS)
    except (ValueError, TypeError):
        return list(DEFAULT_WEIGHTS)


def live_state(league_id: Optional[str] = None, season: Optional[int] = None, cur: Optional[int] = None,
               last_champ: Optional[str] = None, n_sims: int = 6000) -> Optional[dict]:
    """The playoff Home's state from live Sleeper data. None before the last
    regular-season week (pass `cur` to preview another week)."""
    from . import config
    league_id = league_id or config.league()["sleeper_league_id"]
    season = season or config.current_season()
    fmt = playoff_format()
    cur = nfl_week() if cur is None else int(cur)
    if cur < playoff_weeks(fmt)[0] - 1:
        return None
    inp = load_inputs(league_id, season, cur, fmt)
    st = bracket_state(inp["seeds"], inp["scores"], inp["dists"], fmt, cur, _weights(), inp["records"],
                       last_champ=last_champ, projected_seeds=inp["projected_seeds"], n_sims=n_sims)
    st["sleeper_seeded"] = inp["sleeper_seeded"]
    return st


def final_results(league_id: Optional[str] = None, season: Optional[int] = None) -> dict:
    """{champion, runner_up, chase_winner, seeds} from FINAL weekly points
    only (None while undecided) — what the lottery reads."""
    from . import config
    league_id = league_id or config.league()["sleeper_league_id"]
    season = season or config.current_season()
    fmt = playoff_format()
    cur = nfl_week()
    inp = load_inputs(league_id, season, cur, fmt, projections=False)
    # a week still being played counts as not decided
    scores = {w: v for w, v in inp["scores"].items() if all(x["state"] == "final" for x in v.values())}
    st = bracket_state(inp["seeds"], scores, {}, fmt, cur, _weights(), inp["records"], n_sims=0)
    h = st["honors"]
    return {"champion": h["champion"], "runner_up": h["runner_up"], "chase_winner": h["chase_winner"],
            "seeds": st["seeds"]}
