"""Babies and Boomer — Keeper Hub (Streamlit app).

Pages (sidebar nav):
  Home            — top-30 keeper-value leaderboard + per-team submitted keepers
  Set my keepers  — pick your roster's keepers, with live cost + eligibility
  Consensus ADP   — daily multi-source consensus ADP (all sources averaged)
"""
from __future__ import annotations

import datetime as dt
import json
import math
import re
import sys
import threading

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

def _fresh_kreeper() -> None:
    """Drop stale kreeper.* modules after a deploy, so a push never needs a
    Reboot.

    Streamlit re-executes THIS file on every run, but everything it imports
    stays in sys.modules for the life of the process — and Streamlit Cloud
    keeps the process across a push. So new app.py code ran against the last
    deploy's theme.py / sleeper.py, and anything new on them (a helper, a
    constant) raised AttributeError until someone pressed Reboot.

    Fingerprint the package's files (size + mtime, which a git checkout
    changes); if the loaded copy was built from different files — or predates
    this guard and carries no fingerprint at all — forget every kreeper
    module so the imports below load fresh. A plain rerun keeps them. Same
    fix as the Draft Room's _fresh_draftkit.
    """
    import hashlib
    import pathlib
    root = pathlib.Path(__file__).resolve().parent / "kreeper"
    h = hashlib.sha1()
    for f in sorted(root.rglob("*.py")):
        try:
            st_ = f.stat()
        except OSError:
            continue
        h.update(f"{f.relative_to(root)}:{st_.st_size}:{st_.st_mtime_ns}".encode())
    fp = h.hexdigest()
    loaded = sys.modules.get("kreeper")
    if loaded is not None and getattr(loaded, "_fingerprint", None) != fp:
        for name in [m for m in sys.modules if m == "kreeper" or m.startswith("kreeper.")]:
            del sys.modules[name]
    import kreeper
    kreeper._fingerprint = fp


# One visitor at a time: two first loads after a deploy used to drop the
# modules out from under each other (KeyError: 'kreeper'). The lock lives on
# `sys` because this file runs again, from the top, for everyone.
with sys.__dict__.setdefault("_kreeper_lock", threading.RLock()):
    _fresh_kreeper()

    from kreeper import (config, nextyear, draftboard, engine, gameday, history, live_draft, phase, season,
                         playoffs, playoffs_view, stakes,
                         sleeper, storage, theme)
    from kreeper import tradeblock
    from kreeper import faces
    from kreeper.adp import consensus as adp_consensus
    from kreeper.names import normalize_name

st.set_page_config(page_title="Babies and Boomer — Keeper Hub", layout="wide")
st.markdown(theme.CSS + faces.CSS, unsafe_allow_html=True)   # theme.inject + the faces' styles, one element (no gap)

LEAGUE = config.league()
SEASON = config.current_season()
MANAGERS = config.managers()  # owner_id -> {handle, name, team}
# Championship-bracket size, from Sleeper's league settings.
_LG_SETTINGS = sleeper.get_league(LEAGUE["sleeper_league_id"]).get("settings", {}) or {}
PLAYOFF_TEAMS = int(_LG_SETTINGS.get("playoff_teams") or 4)
NAME_TO_ID = {m["name"]: oid for oid, m in MANAGERS.items()}
NT = int(LEAGUE["num_teams"])
DRAFT_ROUNDS = int(LEAGUE["draft_rounds"])
# Scope ADP risers/fallers + the Consensus ADP move view to the players actually
# in range of being drafted — the top 100 by consensus ADP.
DRAFT_SCOPE_RANK = 100
MAX_REG = int(LEAGUE.get("max_regular_keepers", 3))
MAX_ROOKIE = int(LEAGUE.get("max_rookie_keepers", 2))
# How a rookie keeper costs when moved into a regular slot: "original_round"
# (the round they were drafted as a rookie) or "last_rounds".
ROOKIE_CONV_MODE = str(config.rules().get("rookie_conversion_cost", "last_rounds"))
# When false, a keeper just costs its computed round (no snapping to an owned
# pick even if the cost round was traded away). See config `enforce_owned_picks`.
ENFORCE_OWNED = bool(LEAGUE.get("enforce_owned_picks", False))


def keeper_lock() -> tuple:
    """(deadline_or_None, locked_bool). Locked once now >= the deadline."""
    deadline = config.keeper_deadline()
    if deadline is None:
        return None, False
    now = dt.datetime.now(deadline.tzinfo) if deadline.tzinfo else dt.datetime.now()
    return deadline, now >= deadline


def _fmt_ts(iso: str) -> str:
    try:
        d = dt.datetime.fromisoformat(iso)
        return d.strftime("%b %d, %-I:%M %p")
    except (ValueError, TypeError):
        return iso or ""


_COUNTDOWN_TEMPLATE = """
<!doctype html><html><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600&family=Oswald:wght@500;600;700&display=swap" rel="stylesheet">
<style>
 *{margin:0;box-sizing:border-box;}
 html,body{background:transparent;overflow:hidden;font-family:'Oswald',sans-serif;}
 .cd{display:flex;flex-direction:column;align-items:center;gap:6px;
   background:#fff;border:2px solid #4b2d9f;border-radius:16px;padding:14px 18px;
   box-shadow:0 6px 22px rgba(123,92,255,.18);}
 .ttl{font-family:'Oswald',sans-serif;font-weight:600;text-transform:uppercase;letter-spacing:3px;
   font-size:15px;color:#4b2d9f;}
 .units{display:flex;gap:16px;}
 .u{display:flex;flex-direction:column;align-items:center;min-width:60px;}
 .u .n{font-family:'Oswald',sans-serif;font-weight:600;font-size:42px;line-height:1;color:#4b2d9f;
   text-shadow:0 0 12px rgba(255,79,157,.45);}
 .u .l{font-size:10px;letter-spacing:2px;text-transform:uppercase;color:#8b86a0;margin-top:5px;}
 .sub{font-size:12px;letter-spacing:1px;color:#6a6580;}
 .locked{font-family:'Oswald',sans-serif;font-weight:600;font-size:30px;color:#4b2d9f;letter-spacing:2px;}
</style></head><body>
<div class="cd">
  <div class="ttl">&#9203; Keepers Due In</div>
  <div id="units" class="units"></div>
  <div class="sub" id="when"></div>
</div>
<script>
 var target=new Date("__ISO__").getTime();
 var box=document.getElementById('units'), when=document.getElementById('when');
 when.textContent="Announce by "+new Date(target).toLocaleString('en-US',
   {timeZone:'__TZ__',weekday:'long',month:'long',day:'numeric',hour:'numeric',minute:'2-digit',timeZoneName:'short'});
 function pad(n){return String(n).padStart(2,'0');}
 function tick(){
   var d=target-Date.now();
   if(d<=0){box.innerHTML='<div class="locked">&#128274; KEEPERS LOCKED</div>';
            when.textContent="The deadline has passed.";return;}
   var days=Math.floor(d/86400000),h=Math.floor(d/3600000)%24,
       m=Math.floor(d/60000)%60,s=Math.floor(d/1000)%60;
   var cells=[[days,'Days'],[h,'Hrs'],[m,'Min'],[s,'Sec']];
   box.innerHTML=cells.map(function(c){
     var n=(c[1]==='Days')?c[0]:pad(c[0]);
     return '<div class="u"><div class="n">'+n+'</div><div class="l">'+c[1]+'</div></div>';
   }).join('');
 }
 tick(); setInterval(tick,1000);
</script></body></html>
"""


def render_countdown() -> None:
    deadline = config.keeper_deadline()
    if deadline is None:
        return
    html = (_COUNTDOWN_TEMPLATE
            .replace("__ISO__", deadline.isoformat())
            .replace("__TZ__", config.keeper_timezone_name()))
    components.html(html, height=150)


# ---------------------------------------------------------------- data loaders
@st.cache_resource(show_spinner="Loading league history from Sleeper…")
def get_history() -> history.DraftHistory:
    return history.build_history()


@st.cache_data(ttl=3600, show_spinner=False)
def get_candidates():
    return history.roster_candidates()


@st.cache_data(ttl=300, show_spinner=False)
def get_adp():
    return adp_consensus.load(SEASON), adp_consensus.adp_lookup(SEASON), adp_consensus.load_meta(SEASON)


@st.cache_data(ttl=600, show_spinner=False)
def get_board():
    return draftboard.build_board()


@st.cache_data(ttl=600, show_spinner=False)
def get_owned():
    """owner_id -> Counter of draft rounds the team owns (after trades)."""
    return draftboard.owned_picks_by_owner()


@st.cache_data(ttl=600, show_spinner=False)
def get_owned_for(season: int):
    """owner_id -> Counter of rounds owned for a given (incl. future) season."""
    return draftboard.owned_picks_by_owner(season=season)


def owned_for(owner_id: str):
    """The owned-pick Counter to cost keepers against, or None when the league
    doesn't enforce pick ownership (then a keeper just costs its computed round)."""
    return get_owned().get(owner_id) if ENFORCE_OWNED else None


@st.cache_data(ttl=600, show_spinner=False)
def current_draft_done() -> bool:
    """True once this season's draft has been run. After that its picks are
    spent — they're players on rosters now — so anything that trades picks
    has to start from next year's draft."""
    try:
        lg = sleeper.get_league(LEAGUE["sleeper_league_id"])
        return (sleeper.get_draft(lg["draft_id"]) or {}).get("status") == "complete"
    except Exception:
        return False


def current_pick_slots():
    """owner_id -> {round: [overall pick_no, ...]} for the CURRENT season, using
    the real snake- and trade-aware draft slots from the board (so a 1.01 and a
    1.03 are distinct picks with distinct values)."""
    board = get_board()
    r2o = {rid: o for o, rid in board["owner_to_roster"].items()}
    out: dict = {}
    for (rnd, _slot), c in board["cells"].items():
        owner = r2o.get(c["owner_roster"])
        if owner is None:
            continue
        out.setdefault(owner, {}).setdefault(rnd, []).append(c["pick_no"])
    for rounds in out.values():
        for nums in rounds.values():
            nums.sort()
    return out


@st.cache_data(ttl=86400, show_spinner=False)
def get_name_index():
    """normalized name -> Sleeper player_id (skill positions; prefer active/with team)."""
    from kreeper import sleeper
    idx = {}
    for pid, p in sleeper.get_players().items():
        if p.get("position") not in ("QB", "RB", "WR", "TE"):
            continue
        nm = normalize_name(p.get("full_name") or "")
        if not nm:
            continue
        score = (1 if p.get("active") else 0, 1 if p.get("team") else 0)
        if nm not in idx or score > idx[nm][1]:
            idx[nm] = (pid, score)
    return {k: v[0] for k, v in idx.items()}


@st.cache_data(ttl=86400, show_spinner=False)
def get_espn_headshots():
    """sleeper_pid -> ESPN headshot id, so rookies with no Sleeper photo still
    get a real headshot. Sleeper's own espn_id wins; otherwise match by name to
    ESPN's board. Best-effort — returns {} if ESPN is unreachable."""
    from kreeper import sleeper
    from kreeper.adp import espn
    try:
        by_name = espn.headshot_ids(SEASON)
    except Exception:  # noqa: BLE001
        return {}
    out = {}
    for pid, p in sleeper.get_players().items():
        if p.get("position") not in ("QB", "RB", "WR", "TE"):
            continue
        eid = p.get("espn_id") or by_name.get(normalize_name(p.get("full_name") or ""))
        if eid:
            out[str(pid)] = str(eid)
    return out


H = get_history()
CANDS = get_candidates()
ADP_DF, ADP_LK, ADP_META = get_adp()

# player_id -> the owner who CURRENTLY rosters them (after Sleeper trades). Lets us
# drop a declared keeper from a team that has since traded the player away.
PID_OWNER = {str(p): str(o) for o, pids in CANDS.items() for p in pids}


def submitted_keepers(season=None):
    """Saved keeper selections, dropping any player no longer on that owner's
    current Sleeper roster (e.g. traded away after declaring them). Use this for
    every CURRENT-season submission display; historical reads keep storage.load(yr)."""
    season = season or SEASON
    out = {}
    for oid, picks in storage.load(season).items():
        out[str(oid)] = [s for s in picks
                         if s.get("player_id") and PID_OWNER.get(str(s["player_id"])) == str(oid)]
    return out


def manager_submitted(owner_id, season=None):
    """A single manager's still-rostered submitted keepers (post-trade aware)."""
    return submitted_keepers(season).get(str(owner_id), [])
theme.set_espn_ids(get_espn_headshots())


def adp_rank_for(name: str, position: str = "") -> float | None:
    key = f"{normalize_name(name)}|{position.lower()}" if position else None
    if key and key in ADP_LK:
        return ADP_LK[key]
    return ADP_LK.get(normalize_name(name))


def build_candidate_rows(owner_id: str) -> pd.DataFrame:
    rows = []
    owned = owned_for(owner_id)
    for pid in CANDS.get(owner_id, []):
        pm = H.player_meta(pid)
        if pm.position not in ("QB", "RB", "WR", "TE"):
            continue  # keepers are skill-position players in this league
        prof = H.keeper_profile(owner_id, pid, SEASON)
        rank = adp_rank_for(pm.name, pm.position)
        cost = engine.compute(prof, adp_rank=rank, is_rookie_keeper=False)
        from_rookie = _rookie_ledger_holds(owner_id, pid) and not ever_regular_keeper(pid)
        # A rookie->regular conversion under original_round mode is costed like a
        # Year-1 keeper anchored at the rookie draft round (snapped to a pick you own).
        conv_anchor = rookie_draft_round(pid) if (from_rookie and ROOKIE_CONV_MODE == "original_round") else None
        inherits = (not from_rookie) and prof.get("acquired_via") in ("draft", "trade") and prof.get("original_round")
        no_pick = False
        if conv_anchor:
            # Cost like a Year-1 keeper anchored at the rookie draft round — but
            # allow_adp_discount still applies, so if ADP is a later (cheaper)
            # round than the rookie round, use that instead (matches the
            # allocate_keeper_costs conversion path used when keepers are saved).
            conv_prof = {**prof, "next_keep_year": 1, "consecutive_keeper_years": 0,
                         "acquired_via": "draft", "original_round": conv_anchor}
            conv_cost = engine.compute(conv_prof, adp_rank=rank, is_rookie_keeper=False)
            target = conv_cost.recommended_round or conv_anchor
            placed = engine.adjust_to_owned(target, owned, DRAFT_ROUNDS)
            if placed is None:
                no_pick = True
                reg_cost = "No pick to keep"
            else:
                reg_cost = f"Round {placed}"
        elif inherits:
            # The pick used is the cost round, or the nearest earlier (higher)
            # pick you own. If you own nothing at the cost round or earlier, you
            # can't keep this player.
            placed = engine.adjust_to_owned(cost.recommended_round, owned, DRAFT_ROUNDS)
            if placed is None:
                no_pick = True
                reg_cost = "No pick to keep"
            else:
                reg_cost = f"Round {placed}"
        else:
            reg_cost = "Last rounds"
        if from_rookie:
            keep_year, acq = 1, "rookie→reg"
            eligible = not no_pick
            if no_pick:
                keep_year = "NO PICK"
        elif not cost.eligible:
            keep_year, acq, eligible = "DONE", prof.get("acquired_via"), False
        elif no_pick:
            keep_year, acq, eligible = "NO PICK", prof.get("acquired_via"), False
        else:
            keep_year, acq, eligible = cost.keep_year, prof.get("acquired_via"), True
        rows.append(
            {
                "player_id": pid,
                "Photo": theme.headshot(pid),
                "Player": pm.name,
                "Pos": pm.position,
                "NFL": pm.team,
                "Keep Year": keep_year,
                "Eligible": eligible,
                "Reg. Cost": reg_cost,
                "ADP Rank": int(rank) if rank else None,
                "Orig. Rd": conv_anchor if conv_anchor else (prof.get("original_round") if inherits else None),
                "Acq.": acq,
            }
        )
    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values(["Eligible", "ADP Rank"], ascending=[False, True], na_position="last")
    return df.reset_index(drop=True)


def _contract_card_html(row) -> str:
    """One player's keeper economics as a position-accent card — the same
    build_candidate_rows() row Set My Keepers uses, just rendered as a card
    instead of a data_editor row."""
    keep_year = row["Keep Year"]
    keep_year_int = int(keep_year) if isinstance(keep_year, (int, float)) and not isinstance(keep_year, bool) else None
    is_rookie = keep_year == 1 and row["Acq."] == "rookie→reg"
    eligible = bool(row["Eligible"])
    at_wall = eligible and keep_year_int == 3
    tier_cls = ("wall" if at_wall else "" if eligible else "ineligible")
    css_cls = f'ccard pos-{row["Pos"]} {tier_cls}'.strip()

    cost_round = None
    m = re.match(r"Round (\d+)", str(row["Reg. Cost"]))
    if m:
        cost_round = int(m.group(1))
    cost_label = row["Reg. Cost"] if isinstance(row["Reg. Cost"], str) else "—"
    cost_big, cost_small = (f"R{cost_round}", "cost") if cost_round is not None else ("—", cost_label)

    # pandas stores a missing numeric as NaN, not None or falsy — `if row["ADP
    # Rank"]` alone would let a NaN through (bool(nan) is True) and crash
    # adp_rank_to_round's math.ceil(). pd.notna() is the correct guard.
    adp_round = (engine.adp_rank_to_round(row["ADP Rank"], NT)
                 if pd.notna(row["ADP Rank"]) else None)

    pips_n = keep_year_int if keep_year_int is not None else (3 if keep_year == "DONE" else 0)
    pips = "".join(f'<span class="pip{" on" if i < pips_n else ""}"></span>' for i in range(3))

    badges = []
    if is_rookie:
        badges.append('<span class="badge rookie">Rookie Keeper</span>')
    elif keep_year_int is not None:
        badges.append(f'<span class="badge">Year {keep_year_int} of 3</span>')
    if adp_round:
        badges.append(f'<span class="badge">ADP R{adp_round}</span>')
    surplus = keeper_value(row["ADP Rank"], cost_round) if (cost_round is not None and pd.notna(row["ADP Rank"])) else None
    if surplus is not None:
        cls = "surplus-pos" if surplus > 0 else ("surplus-neg" if surplus < 0 else "")
        sign = f"+{surplus}" if surplus > 0 else str(surplus)
        badges.append(f'<span class="badge {cls}">{sign} KEEPER VALUE</span>')

    if not eligible:
        note = ("Not eligible to keep — clock's up or no pick left to use." if keep_year == "DONE"
                else "No pick available at or before this round.")
    elif surplus is not None and surplus >= 25:
        note = "Worth far more than that round's pick would land — a strong keep."
    elif surplus is not None and surplus < 0:
        note = "Underwater vs. ADP — the market's moved past this cost."
    else:
        note = ""

    return (
        f'<div class="{css_cls}">'
        f'<div class="ccard-top">'
        + (_ph_img(row.get("player_id"), "cface") if row.get("player_id") else "")
        + f'<div><h4>{row["Player"]}</h4><div class="pos">{row["Pos"]} · {row["NFL"] or "FA"}</div></div>'
        f'<div class="cost"><b>{cost_big}</b><small>{cost_small}</small></div>'
        f'</div>'
        f'<div class="pips">{pips}</div>'
        f'<div class="badges">{"".join(badges)}</div>'
        + (f'<div class="note">{note}</div>' if note else "")
        + '</div>'
    )


def _contract_cards_grid_html(df: pd.DataFrame) -> str:
    return '<div class="contract-grid">' + "".join(_contract_card_html(r) for _, r in df.iterrows()) + '</div>'


def render_contract_cards(name: str, df: pd.DataFrame, show_title: bool = True) -> None:
    eligible_n = int(df["Eligible"].sum()) if not df.empty else 0
    if show_title and not df.empty:
        _best, _bv = None, None
        for _, r in df[df["Eligible"]].iterrows():
            m = re.match(r"Round (\d+)", str(r["Reg. Cost"]))
            v = keeper_value(r["ADP Rank"], int(m.group(1))) if (m and r["ADP Rank"]) else None
            if v is not None and (_bv is None or v > _bv):
                _best, _bv = r, v
        st.markdown(_bh("ink", f"Contracts · {name}", str(eligible_n),
                        "eligible to keep" + (f' — <b>{_best["Player"]}</b> is the best value, {_bv:+d}'
                                              if _best is not None else ""),
                        photo=_best.get("player_id") if _best is not None else None), unsafe_allow_html=True)
    head = (
        f'<div class="kr-section-head"><h3>Contracts — <span class="g">{name}</span></h3>'
        f'<span class="tag">{eligible_n} eligible</span></div>'
        if show_title else ""
    )
    body = _contract_cards_grid_html(df) if not df.empty else '<p style="color:var(--muted);font-size:13px;">Nothing to show.</p>'
    st.markdown(f'<div class="kr-section">{head}{body}</div>', unsafe_allow_html=True)


def _years_exp(pid: str):
    return (H.players.get(str(pid)) or {}).get("years_exp")


def ever_regular_keeper(pid: str, hist=None) -> bool:
    """True if the player has EVER been kept as a regular (non-rookie) keeper.
    Moving a rookie keeper into a normal keeper slot is permanent — once they've
    been a regular keeper they can never go back to a rookie-keeper spot."""
    hist = hist or H
    pid = str(pid)
    return any(p == pid and (p, s) not in hist.rookie_kept_set for (p, s) in hist.kept_set)


def _rookie_ledger_holds(owner_id: str, pid: str, season: int = SEASON, hist=None) -> bool:
    """This owner kept him as a rookie keeper before AND has held him ever
    since. A rookie keeper who was traded away and later came back is a
    veteran pickup now — neither rookie-eligible nor a rookie->regular
    conversion."""
    hist = hist or H
    prior = list(storage.prior_rookie_seasons(owner_id, pid, season))
    # Asking about NEXT season: this season's rookie keepers count too (they
    # live in this season's saved selections, not the prior-season ledger).
    if season > SEASON and any(str(x.get("player_id")) == str(pid) and x.get("is_rookie_keeper")
                               for x in storage.load(SEASON).get(str(owner_id), [])):
        prior.append(SEASON)
    if not prior:
        return False
    ps = hist.player_seasons.get(str(pid), {})
    return all(not ps.get(y) or str(ps[y].get("owner")) == str(owner_id)
               for y in range(max(prior) + 1, season))


def rookie_keeper_eligible(owner_id: str, pid: str, season: int = SEASON, hist=None) -> bool:
    """A player may be kept as a ROOKIE keeper only if THIS team drafted them in
    the player's rookie season and has held them continuously since. A trade (or
    picking them up as a veteran) breaks rookie-keeper eligibility, and so does
    ever having been moved into a regular keeper slot (the conversion is permanent).
    """
    pid = str(pid)
    # Converted to a regular keeper at some point -> can't return to a rookie slot.
    hist = hist or H
    if ever_regular_keeper(pid, hist):
        return False
    # An established rookie keeper for THIS owner stays eligible (seeded ledger
    # may predate our Sleeper draft window).
    if _rookie_ledger_holds(owner_id, pid, season, hist):
        return True
    ye = _years_exp(pid)
    if ye is None:
        return False
    rookie_season = SEASON - int(ye)
    ps = hist.player_seasons.get(pid, {})
    rec = ps.get(rookie_season)
    # Must be their rookie-season DRAFT pick (not a keeper slot) by THIS owner.
    if not rec or str(rec.get("owner")) != str(owner_id) or rec.get("is_keeper"):
        return False
    # Held continuously since — any season under a different owner = traded.
    for s in range(rookie_season, season):
        r = ps.get(s)
        if r and str(r.get("owner")) != str(owner_id):
            return False
    return True


def rookie_draft_round(pid: str):
    """The round this player was drafted in their rookie year — the cost basis for
    a rookie->regular conversion under `rookie_conversion_cost: original_round`.
    Returns None if it can't be determined from draft history.
    """
    pid = str(pid)
    ps = H.player_seasons.get(pid, {})
    ye = _years_exp(pid)
    if ye is not None:
        rec = ps.get(SEASON - int(ye))
        if rec and not rec.get("is_keeper"):
            return rec.get("round")
    # Fallback: the earliest season we have a (draft) pick on record for them.
    return ps[min(ps)].get("round") if ps else None


@st.cache_data(ttl=3600, show_spinner=False)
def round_replacement_value() -> dict:
    """{round: talent value of the player a pick in that round actually lands
    once keepers are off the board}.

    A keeper league's draft is a depleted pool: an early pick doesn't land an
    early-round talent, it lands whoever's left after every team's keepers.
    Built from the league's REAL keepers (this season's, else the latest
    season that has them) — not a projection, since projected keepers are
    chosen by this value and would be circular. Keepers occupy picks too, so
    each round has fewer free picks than teams; a round is valued at its
    middle free pick.
    """
    from collections import Counter
    kept = {}
    for yr in (SEASON, SEASON - 1, SEASON - 2):
        kept = storage.load(yr)
        if any(kept.values()):
            break
    kept_names, per_round = set(), Counter()
    for picks in kept.values():
        for x in picks:
            if x.get("player_name"):
                kept_names.add(normalize_name(x["player_name"]))
            cr = x.get("cost_round")
            if str(cr).isdigit():
                per_round[int(cr)] += 1
    ranks = sorted(int(r["consensus_rank"]) for _, r in ADP_DF.iterrows()
                   if r.get("position") in ("QB", "RB", "WR", "TE") and not pd.isna(r.get("consensus_rank"))
                   and normalize_name(r["name"]) not in kept_names)
    out, cum = {}, 0
    for rnd in range(1, DRAFT_ROUNDS + 1):
        free = max(1, NT - per_round[rnd])
        i = min(int(cum + free / 2), len(ranks) - 1) if ranks else 0
        out[rnd] = _draft_value(ranks[i]) if ranks else _draft_value((rnd - 1) * NT + NT // 2)
        cum += free
    return out


def keeper_value(adp_rank, cost_round) -> int | None:
    """What keeping a player is worth: his talent (the draft-value curve at his
    ADP, pick #1 ≈ 100) minus the talent that same round's pick would actually
    land in our keeper-depleted draft (round_replacement_value). Credits an
    elite player kept early — the old "cost round minus ADP round" scored a
    1st-round star kept in the 1st as +0 — as well as the cheap late keeper.
    """
    if adp_rank is None or cost_round is None or pd.isna(adp_rank):
        return None
    return int(_draft_value(int(adp_rank)) - round_replacement_value().get(int(cost_round), 1))


def build_value_leaderboard(top_n: int = 50, hide_rookie_keepers: bool = False) -> pd.DataFrame:
    """Best keeper bargains across every roster.

    Value = keeper_value(): his talent minus what that round's pick would
    actually land in our keeper-depleted draft. (Was: cost round minus ADP
    round, i.e. how many rounds of draft
    capital you'd gain by keeping the player versus drafting them at market.
    The "Kept" column flags players a manager has already declared as a keeper.
    Real NFL rookies (years_exp == 0) are excluded — they live on the Rookies tab.
    """
    # Players already declared as keepers (match by Sleeper id and by name).
    submitted = submitted_keepers()
    kept_ids, kept_names = set(), set()
    for picks in submitted.values():
        for s in picks:
            if s.get("player_id"):
                kept_ids.add(str(s["player_id"]))
            if s.get("player_name"):
                kept_names.add(normalize_name(s["player_name"]))

    # (owner, player) pairs previously kept as a rookie keeper -> last-round cost.
    rookie_hist = set()
    for yr in range(SEASON - 1, SEASON - 7, -1):
        for oid, picks in storage.load(yr).items():
            for s in picks:
                if s.get("is_rookie_keeper") and s.get("player_id"):
                    rookie_hist.add((str(oid), str(s["player_id"])))

    rows = []
    for owner_id, pids in CANDS.items():
        mgr = config.manager_name(owner_id)
        for pid in pids:
            pm = H.player_meta(pid)
            if pm.position not in ("QB", "RB", "WR", "TE"):
                continue
            if _years_exp(pid) == 0:
                continue  # real NFL rookie -> Rookies tab
            rank = adp_rank_for(pm.name, pm.position)
            if not rank:
                continue
            prof = H.keeper_profile(owner_id, pid, SEASON)
            cost = engine.compute(prof, adp_rank=rank, is_rookie_keeper=False)
            # Current rookie keeper = still rookie-eligible (drafted by this team as
            # a rookie, held since, never converted to a regular). Using eligibility
            # rather than just the prior-rookie history INCLUDES first-time rookie
            # keepers (e.g. a 2nd-year stud kept for the first time) that were
            # otherwise mis-costed as regular keepers and dropped from the board.
            from_rookie = rookie_keeper_eligible(owner_id, str(pid))
            if from_rookie and hide_rookie_keepers:
                continue
            if from_rookie:
                # On the value board a rookie keeper is shown at their rookie-keeper
                # cost (a last-round pick) — the cheap, career-long way they'd be
                # kept. (Converting to a regular slot costs their original draft
                # round and starts the clock, a deliberate downgrade handled in
                # "Set my keepers", not the bargain board.)
                cost_round, keep_yr = DRAFT_ROUNDS, 1
            else:
                if not cost.eligible:
                    continue  # already kept 3 years
                inherits = prof.get("acquired_via") in ("draft", "trade") and prof.get("original_round")
                if inherits:
                    # Must own a pick at the cost round or earlier (a higher pick);
                    # otherwise the team can't keep this player at all -> not a
                    # keeper option, so drop them from the value board.
                    cost_round = engine.adjust_to_owned(
                        cost.recommended_round, owned_for(owner_id), DRAFT_ROUNDS)
                else:
                    cost_round = DRAFT_ROUNDS
                keep_yr = cost.keep_year
            if not cost_round:
                continue  # ineligible (no high-enough pick) or no round resolved
            adp_round = engine.adp_rank_to_round(rank, NT)
            is_kept = str(pid) in kept_ids or normalize_name(pm.name) in kept_names
            rows.append(
                {
                    "_pid": str(pid),
                    "Player": pm.name, "Pos": pm.position, "Team": mgr,
                    "Kept": is_kept, "Rookie": from_rookie, "FA": False,
                    "Keep Yr": keep_yr, "Cost Rd": cost_round,
                    "ADP": int(rank), "ADP Rd": adp_round,
                    "Value": keeper_value(rank, cost_round),
                }
            )

    # Free agents: ADP-ranked skill players not on any 2026 roster. If kept they'd
    # cost a last-round pick (the undrafted rule), so value = last round - ADP round.
    rostered_pids = {str(p) for ps in CANDS.values() for p in ps}
    rostered_names = {normalize_name(H.player_meta(p).name) for ps in CANDS.values() for p in ps}
    name_idx = get_name_index()
    for _, ar in ADP_DF.iterrows():
        pos = ar.get("position")
        rank = ar.get("consensus_rank")
        if pos not in ("QB", "RB", "WR", "TE") or pd.isna(rank):
            continue
        nm = normalize_name(ar["name"])
        fa_pid = name_idx.get(nm, "")
        if not fa_pid or fa_pid in rostered_pids or nm in rostered_names:
            continue  # unresolved (likely incoming rookie) or already on a roster
        if _years_exp(fa_pid) == 0:
            continue  # real NFL rookie -> Rookies tab
        # Drafted-then-dropped players keep at their drafted round; only the truly
        # undrafted keep at a last-round pick.
        ps = H.player_seasons.get(str(fa_pid), {})
        fa_cost = ps[max(ps)]["round"] if ps else DRAFT_ROUNDS
        adp_round = engine.adp_rank_to_round(rank, NT)
        rows.append(
            {
                "_pid": fa_pid or "0",
                "Player": ar["name"], "Pos": pos, "Team": "Free Agent",
                "Kept": False, "Rookie": False, "FA": True,
                "Keep Yr": 1, "Cost Rd": fa_cost,
                "ADP": int(rank), "ADP Rd": adp_round,
                "Value": keeper_value(rank, fa_cost),
            }
        )

    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df = df.sort_values("Value", ascending=False).head(top_n).reset_index(drop=True)
    df.insert(0, "#", range(1, len(df) + 1))
    return df


def build_trade_targets() -> pd.DataFrame:
    """Every rostered keeper's cost round — the round that carries over to a new
    team on a trade. Lets you scout, for a round you'd keep someone at, which
    players across the league you could deal for.
    """
    # (owner, player) pairs currently IN rookie-keeper status (not yet converted).
    rookie_hist = set()
    for yr in range(SEASON - 1, SEASON - 7, -1):
        for oid, picks in storage.load(yr).items():
            for s in picks:
                if s.get("is_rookie_keeper") and s.get("player_id"):
                    rookie_hist.add((str(oid), str(s["player_id"])))

    rows = []
    for owner_id, pids in CANDS.items():
        mgr = config.manager_name(owner_id)
        for pid in pids:
            pm = H.player_meta(pid)
            if pm.position not in ("QB", "RB", "WR", "TE"):
                continue
            if _years_exp(pid) == 0:
                continue  # real NFL rookie -> Rookies tab
            rank = adp_rank_for(pm.name, pm.position)
            if not rank:
                continue
            from_rookie = ((str(owner_id), str(pid)) in rookie_hist
                           and not ever_regular_keeper(pid))
            if from_rookie:
                # On a trade a rookie keeper converts to a regular keeper (the new
                # owner didn't draft them as a rookie), costing the round they were
                # originally drafted as a rookie — this league's conversion rule —
                # with the 3-year clock starting at Year 1. allow_adp_discount still
                # applies: a later (cheaper) ADP round wins over the rookie round.
                rdr = rookie_draft_round(pid)
                if rdr:
                    prof = H.keeper_profile(owner_id, pid, SEASON)
                    conv_prof = {**prof, "next_keep_year": 1, "consecutive_keeper_years": 0,
                                 "acquired_via": "draft", "original_round": rdr}
                    conv_cost = engine.compute(conv_prof, adp_rank=rank, is_rookie_keeper=False)
                    cost_round = conv_cost.recommended_round or rdr
                else:
                    cost_round = DRAFT_ROUNDS
                keep_yr = 1
            else:
                prof = H.keeper_profile(owner_id, pid, SEASON)
                cost = engine.compute(prof, adp_rank=rank, is_rookie_keeper=False)
                if not cost.eligible:
                    continue  # already kept the max years
                inherits = prof.get("acquired_via") in ("draft", "trade") and prof.get("original_round")
                # The keeper's natural round carries on a trade; undrafted/waiver
                # pickups would slot at a last-round pick for the new owner.
                cost_round = cost.recommended_round if inherits else DRAFT_ROUNDS
                keep_yr = cost.keep_year if inherits else 1
            if not cost_round:
                continue
            adp_round = engine.adp_rank_to_round(rank, NT)
            rows.append({
                "_pid": str(pid), "Player": pm.name, "Pos": pm.position,
                "Owner": mgr, "Keep Yr": keep_yr, "Rookie": from_rookie,
                "Cost Rd": int(cost_round), "ADP": int(rank), "ADP Rd": adp_round,
                "Value": keeper_value(rank, cost_round),
            })
    return pd.DataFrame(rows)


@st.cache_data(ttl=86400, show_spinner=False)
def position_keeper_caps() -> dict:
    """Max keepers a team would realistically hold at a position, from the league's
    starting lineup (you don't keep two QBs/TEs when you only start one). Positions
    not listed are uncapped (RB/WR fill flex)."""
    from collections import Counter
    from kreeper import sleeper
    rp = sleeper.get_league(LEAGUE["sleeper_league_id"]).get("roster_positions", [])
    c = Counter(rp)
    return {"QB": c.get("QB", 0) + c.get("SUPER_FLEX", 0) or 1,
            "TE": c.get("TE", 0) or 1}


def _select_keepers(team_lb, cap, pos_cap, seed_positions=None,
                    max_rookie=None, max_reg=None):
    """Pick a team's realistic keeper set: top by value, but respecting the
    league's keeper rules — at most `max_rookie` ROOKIE keepers and `max_reg`
    REGULAR keepers (defaults to the league's MAX_ROOKIE / MAX_REG), and no more
    than the positional cap at QB/TE. A rookie keeper is cheap (last-round cost),
    so without the separate rookie cap a team would over-fill rookie slots and
    starve its regular keepers. Returns a list of leaderboard rows."""
    from collections import Counter
    if max_rookie is None:
        max_rookie = MAX_ROOKIE
    if max_reg is None:
        max_reg = MAX_REG
    pcount = Counter(seed_positions or [])
    chosen, n_rook, n_reg = [], 0, 0
    for _, r in team_lb.sort_values("Value", ascending=False).iterrows():
        if len(chosen) >= cap:
            break
        is_rk = bool(r.get("Rookie"))
        if is_rk and n_rook >= max_rookie:
            continue  # rookie-keeper slots full
        if not is_rk and n_reg >= max_reg:
            continue  # regular-keeper slots full
        limit = pos_cap.get(r["Pos"])
        if limit is not None and pcount[r["Pos"]] >= limit:
            continue  # already keeping the max QBs/TEs
        chosen.append(r)
        pcount[r["Pos"]] += 1
        if is_rk:
            n_rook += 1
        else:
            n_reg += 1
    return chosen


@st.cache_data(ttl=300, show_spinner=False)
def draft_keepers() -> dict:
    """The keepers as they stood AT THE DRAFT, once it has run: every
    submitted keeper, by the team that kept him — including players traded
    or dropped since (Achane, Dart, Pacheco in 2026). Before the draft it's
    submitted_keepers(), where a keeper traded away no longer counts for the
    team that gave him up."""
    return storage.load(SEASON) if current_draft_done() else submitted_keepers()


def _projected_kept_ids() -> set:
    """player_ids likely off the draft board: everyone declared as a keeper, plus
    each team's most valuable eligible keepers (respecting roster + positional
    limits — no team keeps two QBs or two TEs)."""
    declared_pos = {}   # owner -> [positions already declared]
    kept = set()
    for oid, picks in submitted_keepers().items():
        for s in picks:
            if s.get("player_id"):
                kept.add(str(s["player_id"]))
                declared_pos.setdefault(str(oid), []).append(s.get("position"))
    lb = build_value_leaderboard(400)
    cap = MAX_REG + MAX_ROOKIE
    pos_cap = position_keeper_caps()
    for o in MANAGERS:
        seeded = declared_pos.get(str(o), [])
        team = lb[(lb["Team"] == config.manager_name(o)) & (~lb["_pid"].astype(str).isin(kept))]
        for r in _select_keepers(team, cap - len(seeded), pos_cap, seeded):
            kept.add(str(r["_pid"]))
    return kept


def starter_slots() -> list:
    """Ordered starting-lineup slots from the league settings (no bench/IR)."""
    from kreeper import sleeper
    rp = sleeper.get_league(LEAGUE["sleeper_league_id"]).get("roster_positions", [])
    starters = [p for p in rp if p not in ("BN", "IR", "TAXI")]
    return starters or ["QB", "RB", "RB", "WR", "WR", "TE", "FLEX", "FLEX", "FLEX"]


def team_keeper_rows(owner_id) -> list:
    """A team's keeper set. Once submissions are locked, this is exactly
    what's declared — no filling remaining slots with a value-based guess,
    since there's nothing left to decide. Before the deadline it's declared
    + best-by-value fill, so the site can preview a likely keeper set while
    picks are still open."""
    lb = build_value_leaderboard(400)
    declared = manager_submitted(owner_id)
    seeded = [s.get("position") for s in declared]
    declared_ids = {str(s["player_id"]) for s in declared}
    dec_rk = sum(1 for s in declared if s.get("is_rookie_keeper"))
    # For a player a manager has DECLARED, trust the declared type — keeping a
    # rookie-eligible player in a regular slot is a valid choice the value board's
    # eligibility flag would otherwise override.
    dec_type = {str(s["player_id"]): bool(s.get("is_rookie_keeper")) for s in declared}
    team = lb[lb["Team"] == config.manager_name(owner_id)]
    out = []
    for r in team[team["_pid"].astype(str).isin(declared_ids)].to_dict("records"):
        r["Rookie"] = dec_type.get(str(r["_pid"]), r.get("Rookie"))
        out.append(r)

    _, locked = keeper_lock()
    if locked:
        return out

    dec_reg = len(declared) - dec_rk
    cap = MAX_REG + MAX_ROOKIE
    rest = team[~team["_pid"].astype(str).isin(declared_ids)]
    out += [dict(r) for r in _select_keepers(
        rest, cap - len(declared), position_keeper_caps(), seeded,
        max_rookie=MAX_ROOKIE - dec_rk, max_reg=MAX_REG - dec_reg)]
    return out


def build_rookies_table(top_n: int = 40) -> pd.DataFrame:
    """This year's NFL rookies (years_exp == 0) ranked by consensus ADP."""
    name_idx = get_name_index()
    rows = []
    for _, ar in ADP_DF.iterrows():
        pos, rank = ar.get("position"), ar.get("consensus_rank")
        if pos not in ("QB", "RB", "WR", "TE") or pd.isna(rank):
            continue
        pid = name_idx.get(normalize_name(ar["name"]), "")
        if not pid or _years_exp(pid) != 0:
            continue
        p = H.players.get(pid, {}) or {}
        cadp = ar.get("consensus_adp")
        rows.append(
            {
                "_pid": pid, "Player": ar["name"], "Pos": pos,
                "NFL": p.get("team") or "FA", "ADP": int(rank),
                "Consensus ADP": None if pd.isna(cadp) else round(float(cadp), 1),
            }
        )
    df = pd.DataFrame(rows)
    if df.empty:
        return df
    df = df.sort_values("ADP").head(top_n).reset_index(drop=True)
    df.insert(0, "#", range(1, len(df) + 1))
    return df


# --------------------------------------------------------------------- pages
def _leaderboard_html(df) -> str:
    rows = []
    for _, r in df.iterrows():
        kept = bool(r["Kept"])
        is_fa = bool(r.get("FA"))
        cls = ' class="kept"' if kept else (' class="fa"' if is_fa else "")
        badge = '<span class="kept-badge">kept</span>' if kept else ""
        rk_badge = '<span class="rk-badge" title="rookie keeper">RK</span>' if r.get("Rookie") else ""
        v = int(r["Value"])
        vtxt = f"+{v}" if v >= 0 else str(v)
        team = '<span class="fa-tag">Free Agent</span>' if is_fa else r["Team"]
        rows.append(
            f'<tr{cls}><td class="rk">{r["#"]}</td>'
            f'<td class="pl">{theme.img_tag(r["_pid"])}{r["Player"]} {badge}{rk_badge}</td>'
            f'<td class="pos"><span class="posdot p-{r["Pos"]}"></span>{r["Pos"]}</td>'
            f'<td>{team}</td>'
            f'<td class="num">{r["Keep Yr"]}</td>'
            f'<td class="num">R{r["Cost Rd"]}</td>'
            f'<td class="num">{r["ADP"]}</td>'
            f'<td class="val">{vtxt}</td></tr>'
        )
    head = ('<tr><th>#</th><th>Player</th><th>Pos</th><th>Team</th>'
            '<th>Keep&nbsp;Yr</th><th>Cost</th><th>ADP</th><th>Value</th></tr>')
    return ('<div class="neonwrap" style="max-height:660px;overflow:auto;">'
            '<table class="lb lb-value"><thead>' + head + '</thead><tbody>'
            + "".join(rows) + '</tbody></table></div>')


def _biggest_adp_mover(top_n: int = 50, window_days: int = 30):
    """The single largest ADP-rank move among currently top-`top_n` players
    over the last `window_days`, or None if there's not enough history yet."""
    mv = adp_consensus.adp_movement(SEASON, window_days=window_days)
    moves = [m for m in mv.get("moves", []) if abs(m["delta"]) >= 1 and m["now"] <= top_n]
    if not moves:
        return None
    return max(moves, key=lambda m: abs(m["delta"]))


def render_home_glance() -> None:
    """Quick-glance liquid-fill stats: this year's title favorite and the
    biggest ADP mover inside the realistic draft pool."""
    stats = []

    try:
        odds = build_championship_odds()
    except Exception:  # noqa: BLE001
        odds = []
    if odds:
        top = odds[0]
        stats.append(theme.liquid_stat_html(
            top["Win %"] / 100, f'{top["Win %"]:g}%', "Win",
            "Title Favorite", top["Team"],
        ))

    mover = _biggest_adp_mover()
    if mover:
        arrow = "▲" if mover["delta"] > 0 else "▼"
        stats.append(theme.liquid_stat_html(
            0.65, f'{arrow}{abs(mover["delta"])}', f'#{mover["now"]}',
            "Biggest ADP Move", f'{mover["name"]} ({mover["pos"]})',
            accent=theme.GOLD_D if mover["delta"] > 0 else theme.RED,
        ))

    if not stats:
        return
    st.markdown(
        '<div class="glance"><div class="glance-stats">' + "".join(stats) + '</div></div>',
        unsafe_allow_html=True,
    )


def render_keeper_value_board() -> None:
    """Top keeper bargains league-wide, plus the CSV export and the
    shared-URL submission audit trail — split off Home into its own page
    (Pre-Season > Keepers > Keeper Value Board) so Home can stay focused on
    whatever's actually useful right now (see render_home)."""
    st.markdown('<h2 class="two-tone">Top 50 <span class="g">Keeper Values</span></h2>', unsafe_allow_html=True)
    st.caption("Best keeper bargains across every roster — draft value gained by keeping a "
               "player: his talent minus what his cost round's pick would actually land once keepers "
               "are off the board, so elite players kept early count too. Green = declared keeper · "
               "purple RK = rookie keeper · cyan = free agent. Real NFL rookies are on the ADP tab.")
    fc1, fc2, fc3 = st.columns([1, 1, 1])
    with fc1:
        pos_f = st.selectbox("Position", ["All", "QB", "RB", "WR", "TE"], key="lb_pos")
    with fc2:
        team_f = st.selectbox("Team", ["All teams"] + [m["name"] for m in MANAGERS.values()] + ["Free Agent"], key="lb_team")
    with fc3:
        hide_rk = st.toggle("Hide rookie keepers", value=False,
                            help="Filter out players currently in rookie-keeper status.")
    lb = build_value_leaderboard(400, hide_rookie_keepers=hide_rk)
    if not lb.empty:
        if pos_f != "All":
            lb = lb[lb["Pos"] == pos_f]
        if team_f != "All teams":
            lb = lb[lb["Team"] == team_f]
        lb = lb.head(50).reset_index(drop=True)
        lb["#"] = range(1, len(lb) + 1)
    if lb.empty:
        st.info("No players match those filters (or no ADP data yet).")
    else:
        st.markdown(_leaderboard_html(lb), unsafe_allow_html=True)

    # Export — grab every submitted keeper to paste into the year-to-year sheet.
    data = submitted_keepers()
    if any(data.values()):
        export = []
        for oid, m in MANAGERS.items():
            for s in sorted(data.get(oid, []), key=lambda x: (x.get("cost_round") or 99)):
                export.append({
                    "Team": m["name"], "Player": s.get("player_name"), "Pos": s.get("position"),
                    "Type": "Rookie" if s.get("is_rookie_keeper") else "Regular",
                    "Keep Year": s.get("keep_year"), "Round": s.get("cost_round"),
                })
        st.download_button(
            "Download all keepers (CSV)",
            pd.DataFrame(export).to_csv(index=False),
            file_name=f"kreeper_keepers_{SEASON}.csv", mime="text/csv",
        )

    # Recent updates — who changed their keepers and when (shared-URL audit trail).
    st.markdown('<h3 class="two-tone">Recent <span class="g">Updates</span></h3>', unsafe_allow_html=True)
    deadline, locked = keeper_lock()
    if deadline:
        st.caption((f"Submissions closed {deadline:%b %d, %Y · %-I:%M %p}."
                    if locked else
                    f"Submissions close {deadline:%b %d, %Y · %-I:%M %p}."))
    log = storage.load_log(SEASON)
    if not log:
        st.caption("No keeper updates yet.")
    else:
        lines = []
        for e in reversed(log[-12:]):
            n = int(e.get("count", 0) or 0)
            who = e.get("name") or config.manager_name(e.get("owner", ""))
            lines.append(f"- **{who}** → {n} keeper{'' if n == 1 else 's'} · {_fmt_ts(e.get('ts', ''))}")
        st.markdown("\n".join(lines))


def _glance_box(tiles: list) -> None:
    """A gradient-bordered headline strip of liquid-fill stat rings — same
    box as Home's FAAB Pot / Title Favorite, reused for a page's top-line
    stats. `tiles` is [(pct, value_html, ring_label, label, sub, accent), ...]."""
    stats = "".join(
        theme.liquid_stat_html(pct, value, ring_label, label, sub, accent=accent)
        for pct, value, ring_label, label, sub, accent in tiles
    )
    st.markdown(
        f'<div class="glance-panel"><div class="glance-panel-in">'
        f'<div class="liquid-stats">{stats}</div></div></div>',
        unsafe_allow_html=True,
    )


@st.cache_data(ttl=600, show_spinner=False)
def get_standings():
    return season.standings()


@st.cache_data(ttl=600, show_spinner=False)
def get_season_results():
    return season.season_results()


@st.cache_data(ttl=600, show_spinner=False)
def get_power_rankings():
    return season.power_rankings()


@st.cache_data(ttl=600, show_spinner=False)
def get_luck():
    return season.luck()


def _no_season_yet(what: str) -> bool:
    """Shared empty state for every results-driven page. True (and renders a
    note) when no regular-season game has been played yet — these pages are
    all honest about having nothing to say rather than showing a table of
    zeroes that looks like real standings."""
    table = get_standings()
    if any(r["weeks_played"] for r in table):
        return False
    st.info(f"🏈 {what} shows up here once Week 1 is in the books.")
    return True


def render_standings() -> None:
    st.markdown(theme.section_head('Standings &amp; <span class="g">Scoreboard</span>',
                                    f'top {PLAYOFF_TEAMS} make the bracket', page=True), unsafe_allow_html=True)
    if _no_season_yet("The standings table"):
        return

    table = get_standings()
    _med = bool(table and table[0].get("median"))
    st.caption("Live from real weekly results. Records count the weekly league-median game "
               "the way Sleeper does (a second win or loss each week for scoring above or "
               "below the league median), so they match Sleeper's seeding: record, then "
               "points for. Each row also shows the head-to-head record alone (H2H); streaks are head-to-head."
               if _med else
               "Live from real weekly results. Sorted by record, then points for — "
               "the same tiebreak Sleeper uses.")
    played = max(r["weeks_played"] for r in table)
    total = season.regular_season_weeks()
    leader = table[0]
    top_scorer = max(table, key=lambda r: r["points_for"])
    # the cover: your place (or the leader's, before a team is picked), then
    # the table as a ranked list — points-for bars, streaks, the line in gold
    me = _me()
    mine = next((r for r in table if r["owner"] == me), None)
    cut = next((r for r in table if r["rank"] == PLAYOFF_TEAMS), None)
    _grid = [("First place", f'{leader["wins"]}&ndash;{leader["losses"]}', config.manager_name(leader["owner"])),
             ("Most points", f'{top_scorer["points_for"]:,.0f}', config.manager_name(top_scorer["owner"])),
             ("Weeks played", str(played), f"{total - played} to play"),
             ("Playoff line", f'{cut["wins"]}&ndash;{cut["losses"]}' if cut else "&mdash;",
              f'{config.manager_name(cut["owner"])}, #{PLAYOFF_TEAMS}' if cut else "")]
    _kick = (f"Standings · week {played + 1} of {total}" if played < total
             else "Standings · regular season final")
    if mine:
        _pf_rank = sorted(table, key=lambda r: -r["points_for"]).index(mine) + 1
        _rec = f'{mine["wins"]}&ndash;{mine["losses"]}'
        _line = (f"{_rec} with the league's most points — the record undersells you"
                 if _pf_rank == 1 and mine["rank"] > 1 else
                 f"{_rec}, {_ordinal(_pf_rank)} in points for" +
                 (" — inside the line" if mine["rank"] <= PLAYOFF_TEAMS else
                  f" — {mine['rank'] - PLAYOFF_TEAMS} spot{'s' if mine['rank'] - PLAYOFF_TEAMS != 1 else ''} out"))
        st.markdown(_bh("ink", _kick, _ordinal(mine["rank"]), _line,
                        grid=_grid), unsafe_allow_html=True)
    else:
        st.markdown(_bh("ink", _kick, f'{leader["wins"]}&ndash;{leader["losses"]}',
                        f'{config.manager_name(leader["owner"])} leads the league', grid=_grid),
                    unsafe_allow_html=True)
    lo = min(r["points_for"] for r in table)
    span = max(1.0, max(r["points_for"] for r in table) - lo)
    body = []
    for r in table:
        rec = f'{r["wins"]}-{r["losses"]}' + (f'-{r["ties"]}' if r["ties"] else "")
        if _med:
            rec += (f' &middot; {r["h2h_wins"]}-{r["h2h_losses"]}'
                    + (f'-{r["h2h_ties"]}' if r["h2h_ties"] else "") + " H2H")
        if r["rank"] == PLAYOFF_TEAMS + 1:
            body.append(f'<div class="sr-cut"><span>PLAYOFF LINE &middot; TOP {PLAYOFF_TEAMS} MAKE THE BRACKET</span></div>')
        w = 18 + 82 * (r["points_for"] - lo) / span
        stk = r["streak"] or ""
        tag = ('<em class="sr-tag">leader</em>' if r["rank"] == 1 and played else
               '<em class="sr-tag meal">buys the draft meal</em>' if r["rank"] == len(table) and played else "")
        body.append(
            f'<div class="sr{" me" if r["owner"] == me else ""}"><span class="sr-n">{r["rank"]}</span>'
            f'<div class="sr-t">{_mgr_face(r["owner"], "lead" if r["rank"] == 1 and played else "last" if r["rank"] == len(table) and played else "")}'
            f'<div><b>{config.manager_name(r["owner"])}{tag}</b>'
            f'<span>{rec} &middot; {r["points_for"]:.0f} for &middot; {r["points_against"]:.0f} against</span></div></div>'
            f'<div class="sr-b"><i style="width:{w:.0f}%"></i><em>{r["points_for"]:.0f}</em></div>'
            f'<span class="sr-k {"w" if stk.startswith("W") else ""}">{stk or "&mdash;"}</span></div>')
    st.markdown('<div class="kx">' + "".join(body) + "</div>", unsafe_allow_html=True)
    st.caption(f"Top {PLAYOFF_TEAMS} make the championship bracket — the line sits under "
               f"#{PLAYOFF_TEAMS}. Everyone below plays the consolation bracket "
               f"(and the last-place finisher buys the draft meal).")

    st.markdown(theme.section_head('Weekly Scoreboard', 'pick a week'), unsafe_allow_html=True)
    results = get_season_results()
    if not results:
        return
    weeks = sorted(results, reverse=True)
    pick = st.selectbox("Week", weeks, format_func=lambda w: f"Week {w}",
                        label_visibility="collapsed")
    cards = []
    for g in results[pick]:
        for side, opp in ((g["home"], g["away"]), (g["away"], g["home"])):
            side["_won"] = (not g["tie"]) and g["winner"] == side["owner"]
        rows = "".join(
            f'<div class="mu-row{" win" if s["_won"] else ""}">'
            f'<span class="mu-team">{config.manager_name(s["owner"])}</span>'
            f'<span class="mu-pts">{s["points"]:.1f}</span></div>'
            for s in (g["home"], g["away"])
        )
        note = "TIE" if g["tie"] else f'by {g["margin"]:.1f}'
        cards.append(f'<div class="matchup">{rows}<div class="mu-note">{note}</div></div>')
    st.markdown('<div class="matchups">' + "".join(cards) + '</div>', unsafe_allow_html=True)


def render_power() -> None:
    st.markdown(theme.section_head('Power <span class="g">Rankings</span>',
                                    'record &middot; scoring &middot; form', page=True), unsafe_allow_html=True)
    st.caption("Driven by what's actually happened: 45% win rate, 35% scoring, 20% recent form. "
               "Separate from Playoff and Title Odds, which simulate the games still to play.")
    if _no_season_yet("Power rankings"):
        return

    ranks = get_power_rankings()
    risers = [r for r in ranks if r["rank_delta"] > 0]
    best_riser = max(risers, key=lambda r: r["rank_delta"], default=None)
    hottest = max(ranks, key=lambda r: r["recent_avg"], default=None)
    tiles = [(1.0, f'#{ranks[0]["rank"]}', "power", "Strongest Team",
              config.manager_name(ranks[0]["owner"]), theme.TEAL)]
    if hottest:
        tiles.append((1.0, f'{hottest["recent_avg"]:.0f}', "avg", "Hottest (last 3)",
                      config.manager_name(hottest["owner"]), theme.AMBER))
    if best_riser:
        tiles.append((1.0, f'+{best_riser["rank_delta"]}', "spots", "Most Underrated",
                      f'{config.manager_name(best_riser["owner"])} · standings say '
                      f'#{best_riser["rank"] + best_riser["rank_delta"]}', theme.PURPLE))
    _glance_box(tiles)

    body = []
    for r in ranks:
        d = r["rank_delta"]
        arrow = (f'<span class="pr-up">&#9650; {d}</span>' if d > 0
                 else f'<span class="pr-down">&#9660; {abs(d)}</span>' if d < 0
                 else '<span class="pr-flat">&ndash;</span>')
        body.append(
            f'<tr><td class="rk">{r["rank"]}</td>'
            f'<td class="pl">{config.manager_name(r["owner"])}</td>'
            f'<td class="num" style="font-family:var(--font-display);font-weight:600;color:var(--accent);">{r["score"]}</td>'
            f'<td class="num">{r["win_pct"] * 100:.0f}%</td>'
            f'<td class="num">{r["points_for"]:.1f}</td>'
            f'<td class="num">{r["recent_avg"]:.1f}</td>'
            f'<td class="num">{arrow}</td></tr>'
        )
    st.markdown(
        '<div class="neonwrap"><table class="lb"><thead><tr>'
        '<th>#</th><th>Team</th><th>Power</th><th>Win%</th><th>PF</th>'
        '<th>Last 3</th><th>vs. Standings</th>'
        f'</tr></thead><tbody>{"".join(body)}</tbody></table></div>',
        unsafe_allow_html=True,
    )
    st.caption("“vs. Standings” compares power rank to where the record has them — "
               "green means the record undersells them.")

    st.markdown(theme.section_head('Playoff &amp; Title Odds', '10,000 simulations'), unsafe_allow_html=True)
    odds = get_title_odds()
    if odds["teams"]:
        st.caption(f"The rest of the season on the real schedule, then the bracket, 10,000 times — the same "
               f"sim as the Playoffs page. Top {PLAYOFF_TEAMS} make it." if odds["source"] == "sim" else
               "The regular season is done: the bracket as it stands, played out 10,000 times. "
               "Points already scored in a round still being played aren't counted yet.")
    else:
        st.caption("Nothing left to simulate yet.")
    if odds["teams"]:
        rec = {r["owner"]: r for r in get_standings()}
        obody = []
        for o, v in sorted(odds["teams"].items(),
                           key=lambda kv: (-kv[1]["playoff_pct"], -kv[1].get("title_pct", 0),
                                           kv[1]["avg_seed"] or 99)):
            pct, title = v["playoff_pct"], v.get("title_pct", 0.0)
            color = ("var(--teal)" if pct >= 75 else "var(--amber)" if pct >= 25 else "var(--red)")
            r = rec.get(o, {})
            seed = f'{v["avg_seed"]:.1f}' if odds["source"] == "sim" else (f'#{v["avg_seed"]}' if v["avg_seed"] else "&mdash;")
            bar = title if odds["source"] == "bracket" else pct
            obody.append(
                f'<tr><td class="pl">{config.manager_name(o)}</td>'
                f'<td class="num" style="font-family:var(--font-display);font-weight:600;font-size:16px;color:{color};">'
                f'{(f"{pct:.0f}%" if odds["source"] == "sim" else ("In" if pct else "Out"))}</td>'
                f'<td class="num">{title:.0f}%</td>'
                f'<td class="num">{r.get("wins", 0)}&ndash;{r.get("losses", 0)}</td>'
                f'<td class="num">{seed}</td>'
                f'<td style="min-width:120px;"><div class="burnbar-track">'
                f'<div class="burnbar-fill" style="width:{bar:.0f}%;background:{color};"></div>'
                f'</div></td></tr>'
            )
        st.markdown(
            '<div class="neonwrap"><table class="lb"><thead><tr>'
            '<th>Team</th><th>Playoffs</th><th>Title</th><th>Record</th>'
            f'<th>{"Avg seed" if odds["source"] == "sim" else "Seed"}</th><th></th>'
            f'</tr></thead><tbody>{"".join(obody)}</tbody></table></div>',
            unsafe_allow_html=True,
        )

    st.markdown(theme.section_head('Luck', 'expected vs. actual wins'), unsafe_allow_html=True)
    rows = sorted(get_luck(), key=lambda r: -r["luck"])
    st.caption("Expected wins = what your scores would've earned against the whole league "
               "each week" + (", plus the median win if you cleared the league median (wins "
                              "include the median game, as on Sleeper)" if rows and rows[0].get("median") else "")
               + ". Positive luck means the schedule has been kind.")
    lbody = "".join(
        f'<tr><td class="pl">{config.manager_name(r["owner"])}</td>'
        f'<td class="num">{r["wins"]}</td>'
        f'<td class="num">{r["expected_wins"]:.2f}</td>'
        f'<td class="num" style="font-weight:700;color:'
        f'{"var(--teal)" if r["luck"] > 0 else "var(--red)" if r["luck"] < 0 else "var(--muted)"};">'
        f'{r["luck"]:+.2f}</td></tr>'
        for r in rows
    )
    st.markdown(
        '<div class="neonwrap"><table class="lb"><thead><tr>'
        '<th>Team</th><th>Actual W</th><th>Expected W</th><th>Luck</th>'
        f'</tr></thead><tbody>{lbody}</tbody></table></div>',
        unsafe_allow_html=True,
    )


def _payout_row(label: str, who: str, amount, sub: str, accent: str) -> str:
    money = f"${amount:,.0f}" if isinstance(amount, (int, float)) else amount
    return (f'<div class="payout-row"><div class="po-amt" style="color:{accent};">{money}</div>'
            f'<div class="po-txt"><div class="po-lbl">{label}</div>'
            f'<div class="po-who">{who}</div><div class="po-sub">{sub}</div></div></div>')



_PHASE_ORDER = ["keepers_open", "pre_draft", "pre_season", "in_season", "offseason"]


def _current_phase() -> str:
    """The phase driving Home + the top-bar chip."""
    try:
        return phase.current_phase()
    except Exception:  # noqa: BLE001 — a flaky Sleeper call shouldn't crash Home
        return "keepers_open"


def _phase_label_sub(current: str) -> tuple:
    """(label, sub) for a phase, shown in the top-bar status line."""
    deadline = config.keeper_deadline()
    info = {
        "keepers_open": ("Keepers Open", f"Due {deadline.strftime('%b %-d')}" if deadline else ""),
        "pre_draft": ("Draft Prep", phase.draft_date_label()),
        "pre_season": ("Pre-Season", ""),
        "in_season": ("In-Season", ""),
        "offseason": ("Offseason", ""),
    }
    return info.get(current, ("Draft Prep", ""))


def _status_line_html(current: str) -> str:
    """A thin one-line phase indicator under the wordmark in the top bar,
    persistent on every page (replaces the old corner liquid-ring chip)."""
    label, sub = _phase_label_sub(current)
    sub_html = f' <span class="muted">&middot; {sub}</span>' if sub else ""
    return f'<div class="status-line"><span class="dot"></span>{label.upper()}{sub_html}</div>'


# ------------------------------------------------------------------ playoffs
# From the last regular-season week through the final, Home is the playoff
# page: the Bracket Grid hero (kreeper/static/grid_playoffs.html), your game,
# this round leg by leg, what every finish is worth, honors. The bracket logic
# is kreeper/playoff_home.py; the format is config.yaml `playoffs:`.
# Preview any time with ?playoffs=1 (and ?po_week=N to pretend it's week N);
# ?playoffs=0 turns it off.
def _po_week():
    """The NFL week the playoff Home should show, or None for the regular
    Home. Never raises."""
    try:
        from kreeper import playoff_home
        q = st.query_params
        if q.get("playoffs") == "0" or _preview_week():  # ?preview_week= shows a regular week
            return None
        if q.get("po_week"):
            return int(q.get("po_week"))
        cur = playoff_home.nfl_week()
        if q.get("playoffs") == "1":
            return cur or playoff_home.playoff_weeks(playoff_home.playoff_format())[0]
        weeks = playoff_home.playoff_weeks(playoff_home.playoff_format())
        if _current_phase() == "in_season" and weeks[0] - 1 <= cur <= weeks[-1] + 1:
            return cur
    except Exception:  # noqa: BLE001
        return None
    return None


def _po_last_champ():
    """owner id of last season's champion (the record book), or None."""
    try:
        seasons, _agg = build_record_book()
        last = seasons[0] if seasons else None
        return NAME_TO_ID.get(last["champ"] or "") if last else None
    except Exception:  # noqa: BLE001
        return None


@st.cache_data(ttl=120, show_spinner=False)
def get_playoff_state(cur: int, last_champ):
    from kreeper import playoff_home
    return playoff_home.live_state(LEAGUE["sleeper_league_id"], SEASON, cur, last_champ=last_champ)


@st.cache_data(show_spinner=False)
def _po_face_uri(owner: str) -> str:
    import base64
    from pathlib import Path
    p = Path(__file__).parent / "assets" / "managers" / f"{owner}.webp"
    try:
        return "data:image/webp;base64," + base64.b64encode(p.read_bytes()).decode()
    except OSError:
        return ""


def _po_face(owner, cls: str = "", px: int = 34, look: str = "k") -> str:
    """A playoff face: natural colour up to 64px, the halftone print `look`
    above that (the size rule in kreeper/faces.py)."""
    uri = (_face_uri(owner, px, look) or "") if px > faces.NATURAL_MAX else (_po_face_uri(str(owner)) if owner else "")
    if uri:
        return f'<img class="pof {cls}" src="{uri}" alt="">'
    return f'<span class="pof ini {cls}">{_initials(owner) if owner else "?"}</span>'


def _po_short(owner) -> str:
    """Last name, with a first initial where two managers share one."""
    if not owner:
        return "TBD"
    nm = config.manager_name(owner).split()
    last = nm[-1] if nm else "?"
    dup = sum(1 for m in MANAGERS.values() if m["name"].split()[-1:] == [last]) > 1
    return f"{nm[0][0]}. {last}" if dup and len(nm) > 1 else last


def _po_rec(state, owner) -> str:
    r = (state.get("records") or {}).get(owner) or {}
    t = f"&ndash;{r['ties']}" if r.get("ties") else ""
    return f'{r.get("wins", 0)}&ndash;{r.get("losses", 0)}{t}'


def _po_sub(state, owner) -> str:
    """Small second line: team name (if any) · record."""
    tn = _team_name(owner)
    return (f"{tn} &middot; " if tn else "") + _po_rec(state, owner)


def _po_balls(rng) -> str:
    if not rng:
        return ""
    lo, hi = rng
    return f"{lo}" if lo == hi else f"{lo}&ndash;{hi}"


def _po_wks(weeks) -> str:
    return f"Wk {weeks[0]}" if len(weeks) == 1 else f"Wks {weeks[0]}&ndash;{weeks[-1]}"


_PO_TITLES = {"sf1": "Semifinal", "sf2": "Semifinal", "title": "Title game", "c1": "Chase round 1",
              "c2": "Chase round 1", "c3": "Chase round 1", "three": "Chase three-way", "final": "Chase final"}


def _po_game_title(state, g) -> str:
    s = state["seed_of"]
    if g["kind"] == "h2h" and g["a"] and g["b"] and g["key"] not in ("title", "final"):
        return f'{_PO_TITLES[g["key"]]} &middot; {s[g["a"]]} v {s[g["b"]]}'
    return _PO_TITLES[g["key"]]


def _po_stakes(state, g, me=None) -> str:
    """'Win: … · Lose: …' for a game."""
    wf = g.get("win_for") or {}
    keeps = g.get("lose_keeps") or {}

    def kept(o):
        return (f'you keep {_po_balls(keeps.get(o))}' if o == me
                else f'{_po_short(o)} keeps {_po_balls(keeps.get(o))}')
    teams = ([o for o in g.get("teams") or [] if o] if g["kind"] == "three"
             else [o for o in (g.get("a"), g.get("b")) if o])
    lose = " &middot; ".join(kept(o) for o in teams if keeps.get(o))
    what = wf.get("what")
    if what == "title_berth":
        win = f'a title-game berth ({_po_wks(wf["weeks"])})'
        lose_t = f'a record-tier lottery spot: {lose} balls' if lose else ""
    elif what == "trophy":
        win = f'the trophy &middot; <b>{wf["balls"]} lottery ball</b> (the fewest)'
        lose_t = f'runner-up, record tier: {lose} balls' if lose else ""
    elif what == "three_way":
        win = f'a seat in the Wk {wf["week"]} three-way &middot; <b>{wf["balls"]} balls</b> alive'
        lose_t = f'{lose} balls' if lose else ""
    elif what == "chase_final":
        win = f'top two scores go to the Wk {wf["week"]} final for <b>{wf["balls"]} balls</b>'
        lose_t = f'third place in it: {lose} balls' if lose else ""
    elif what == "chase":
        win = f'<b>{wf["balls"]} balls</b>: the best odds in the {SEASON + 1} draft-order lottery'
        lose_t = f'{lose} balls' if lose else ""
    else:
        return ""
    return (f'<div class="pos-st"><span class="w">WIN</span>{win}</div>'
            + (f'<div class="pos-st"><span class="l">LOSE</span>{lose_t}</div>' if lose_t else ""))


def _po_leg_cell(leg) -> str:
    if leg["state"] == "final":
        return f'<u class="final">{leg["pts"]:.1f}</u>'
    if leg["state"] == "live":
        return f'<u class="live">{leg["pts"]:.1f}</u>'
    return f'<u class="fut">&mdash;<small>proj {leg["proj"]:.0f}</small></u>'


def _po_row(state, g, side, me) -> str:
    """One team's row in a head-to-head card: face, seed · name, legs, total, win %."""
    o = g[side]
    s = state["seed_of"].get(o, "")
    legs = "".join(_po_leg_cell(l[side]) for l in g["legs"])
    tot = g["tot_" + side]
    win = None
    if g["state"] == "final":
        win = g["winner"] == o
    p = g.get("p_a")
    pct = "" if p is None else (p if side == "a" else 100 - p)
    pct_html = ("" if pct == "" or g["state"] == "final"
                else f'<em>{pct:.0f}%</em>' if 1 <= pct <= 99 or pct in (0, 100) else f'<em>{"&lt;1" if pct < 1 else "&gt;99"}%</em>')
    proj = g["proj_" + side]
    sub = _po_sub(state, o)
    return (f'<div class="por{" me" if o == me else ""}{" won" if win else " lost" if win is False else ""}">'
            f'{_po_face(o)}<div class="pn"><b><i>{s}</i>{config.manager_name(o)}{" (you)" if o == me else ""}</b>'
            f'<small>{sub}</small></div><div class="plg">{legs}</div>'
            f'<div class="ptot"><strong>{tot:.1f}</strong>'
            f'<small>{"final" if g["state"] == "final" else f"proj {proj:.0f}"}</small></div>{pct_html}</div>')


def _po_three_rows(state, g, me) -> str:
    rows = []
    legs = sorted(g["legs"], key=lambda l: (-(l["pts"] or 0), l["seed"] or 99)) if g["state"] == "final" else g["legs"]
    for l in legs:
        o = l["owner"]
        tag = ""
        if g["state"] == "final":
            tag = '<em class="adv">ADVANCES</em>' if o in g["advance"] else '<em class="out">OUT</em>'
        elif g["p_adv"].get(o) is not None:
            tag = f'<em>{g["p_adv"][o]:.0f}%</em>'
        cell = _po_leg_cell(l)
        rows.append(f'<div class="por{" me" if o == me else ""}">{_po_face(o)}<div class="pn"><b>'
                    f'<i>{state["seed_of"].get(o, "")}</i>{config.manager_name(o)}{" (you)" if o == me else ""}</b>'
                    f'<small>{_po_sub(state, o)}</small></div><div class="plg">{cell}</div>'
                    f'<div class="ptot"><strong>{(l["pts"] or 0):.1f}</strong><small>'
                    f'{"final" if l["state"] == "final" else "proj " + format(l["proj"], ".0f")}</small></div>{tag}</div>')
    return "".join(rows)


def _po_pending(state, g, me) -> str:
    """A future slot: 'A or B' faces."""
    if g["kind"] == "three":
        groups = g["cands"]
    elif g["key"] == "final":
        three = state["games"]["three"]
        groups = [list(three["teams"])] if all(three["teams"]) else []
    else:
        groups = [x for x in (g.get("cands_a"), g.get("cands_b")) if x]
    s = state["seed_of"]
    out = []
    for grp in groups:
        faces = "".join(_po_face(o, "me" if o == me else "") for o in grp)
        names = " or ".join(("you" if o == me else _po_short(o)) for o in grp)
        seeds = " or ".join(str(s.get(o, "")) for o in grp)
        out.append(f'<span class="pog">{faces}<i>{names}<small>seed {seeds}</small></i></span>')
    note = {"title": "winner of 1 v 4 against the winner of 2 v 3",
            "three": "the three round-1 winners, one week, each team's own score",
            "final": "first v second from the three-way, head to head"}.get(g["key"], "")
    return f'<div class="popend">{"".join(out)}</div><div class="pnote">{note}</div>'


def _po_card(state, g, me, *, mine: bool = False) -> str:
    gold = g["side"] == "champ" or mine
    title = ("Your game &middot; " if mine else "") + _po_game_title(state, g)
    if g["kind"] == "three":
        body = _po_three_rows(state, g, me) if all(g["teams"]) else _po_pending(state, g, me)
        sub = f'{_po_wks(g["weeks"])} &middot; top two scores advance'
    elif g["a"] and g["b"]:
        body = _po_row(state, g, "a", me) + _po_row(state, g, "b", me)
        n = len(g["weeks"])
        sub = _po_wks(g["weeks"]) + (" &middot; two-week total" if n == 2 else " &middot; head to head")
        if g["state"] == "live" and n > 1:
            done = sum(1 for l in g["legs"] if l["a"]["state"] != "future")
            sub += f' &middot; leg {done} of {n}'
    else:
        body = _po_pending(state, g, me)
        sub = _po_wks(g["weeks"])
    badge = {"live": '<span class="pobadge live">LIVE</span>', "final": '<span class="pobadge">FINAL</span>'}.get(g["state"], "")
    return (f'<div class="poc{" gold" if gold else ""}{" mine" if mine else ""}"><div class="poh"><b>{title}</b>'
            f'{badge}<span>{sub}</span></div>{body}{_po_stakes(state, g, me)}</div>')


def _po_my_card(state, me) -> str:
    """The viewer's game as a face-off: two faces, both legs, projection, what's on the line."""
    from kreeper import playoff_home
    g = playoff_home.my_game(state, me)
    if not g:
        return ""
    if g["kind"] == "three" or not (g["a"] and g["b"]):
        return _po_card(state, g, me, mine=True)
    opp_side = "b" if g["a"] == me else "a"
    my_side = "a" if opp_side == "b" else "b"
    opp = g[opp_side]
    p_me = g["p_a"] if my_side == "a" else (100 - g["p_a"] if g["p_a"] is not None else None)

    def side(o, sd):
        legs = " &middot; ".join(
            f'Wk {l["week"]} ' + (f'{l[sd]["pts"]:.1f}' if l[sd]["state"] != "future" else f'proj {l[sd]["proj"]:.0f}')
            for l in g["legs"])
        return (f'<div class="pmy-s{" me" if o == me else ""}">{_po_face(o, "big", 92, "g" if o == me else "p")}'
                f'<div class="pmy-n"><i>{state["seed_of"].get(o, "")}</i>{_po_short(o).upper()}{" &middot; YOU" if o == me else ""}</div>'
                f'<small>{_po_sub(state, o)}</small>'
                f'<div class="pmy-t">{g["tot_" + sd]:.1f}</div><small class="lg">{legs}</small></div>')
    n = len(g["weeks"])
    if g["state"] == "final":
        mid = f'<b>{"WON" if g["winner"] == me else "LOST"}</b><span>final</span>'
    else:
        done = sum(1 for l in g["legs"] if l["a"]["state"] != "future")
        pct = "&lt;1" if p_me is not None and p_me < 1 else "&gt;99" if p_me is not None and p_me > 99 else f"{p_me:.0f}"
        mid = (f'<b>{pct}%</b><span>to win{" the two-week game" if n > 1 else ""}</span>'
               f'<small>proj {g["proj_" + my_side]:.0f} &ndash; {g["proj_" + opp_side]:.0f}</small>'
               + (f'<small>leg {max(done, 1)} of {n}</small>' if n > 1 and g["state"] == "live" else ""))
    head = f'Your game &middot; {_po_game_title(state, g)} &middot; {_po_wks(g["weeks"])}'
    return (f'<div class="pmy"><div class="pmy-h">{head}</div><div class="pmy-g">'
            f'{side(me, my_side)}<div class="pmy-m">{mid}</div>{side(opp, opp_side)}</div>'
            f'<div class="pmy-f">{_po_stakes(state, g, me)}</div></div>')


def _po_round_cards(state, me) -> str:
    g = state["games"]
    if state["round"] == "round1":
        now = ["sf1", "sf2", "c1", "c2", "c3"]
        nxt = ["title", "three", "final"]
    else:
        now = ["title", "three", "final"]
        nxt = []
    live = [k for k in now if g[k]["state"] in ("live", "final") or (g[k].get("a") and g[k]["kind"] == "h2h")]
    pend = [k for k in now if k not in live] + nxt
    html = '<div class="pocs">' + "".join(_po_card(state, g[k], me) for k in live) + "</div>"
    if pend:
        html += ('<div class="pocs-h">Still to come</div><div class="pocs sm">'
                 + "".join(_po_card(state, g[k], me) for k in pend) + "</div>")
    return html


def _po_ladder(state, me) -> str:
    """Every finish and what it's worth, with each team's chances."""
    odds, balls, W = state.get("odds") or {}, state.get("balls") or {}, state["weights"]
    seeds = state["seeds"]

    def chips(key):
        rows = sorted(((o, odds[o][key]) for o in seeds if odds.get(o, {}).get(key, 0) >= 0.5), key=lambda x: -x[1])
        return "".join(f'<span class="who{" me" if o == me else ""}">{_po_face(o)}{_po_short(o)} '
                       f'<em>{v:.0f}%</em></span>' for o, v in rows) or '<span class="who"><em>decided</em></span>'
    top = [("Champion", f"The trophy &middot; {W[-1]} ball", "the title game, Wks 16&ndash;17", "champ", "gold"),
           ("Chase winner", f"{W[0]} balls", f"the most in the {SEASON + 1} lottery", "chase", "cy"),
           ("Runner-up", "Keeps a record tier", "lost the title game", "runner", "")]
    rows = "".join(f'<div class="pol {c}"><div class="lp"><b>{lab}</b><small>{sub}</small></div>'
                   f'<div class="lc"><b>{val}</b></div><div class="lw">{chips(k)}</div></div>'
                   for lab, val, sub, k, c in top)
    # every team's lottery outlook, worst record first
    trs = []
    for o in reversed(seeds):
        dist = balls.get(o) or {}
        cells = "".join(f'<span class="bl{" hi" if b == W[0] else ""}"><b>{b}</b> {p:.0f}%</span>'
                        for b, p in dist.items() if p >= 0.5) or "&mdash;"
        status = ("title" if o in state["alive_title"] and state["honors"]["champion"] is None
                  else "chase" if o in state["alive_chase"] and state["honors"]["chase_winner"] is None else "out")
        lab = {"title": "title alive", "chase": "Chase alive", "out": "done"}[status]
        trs.append(f'<div class="ptr{" me" if o == me else ""}"><b class="sd">{state["seed_of"][o]}</b>'
                   f'<div class="nm">{_po_face(o)}<b>{config.manager_name(o)}</b><small>{_po_rec(state, o)}</small></div>'
                   f'<div><em class="st {status}">{lab}</em></div><div class="bls">{cells}</div></div>')
    note = (f'Everyone else is ranked by regular-season record, worst to best: '
            f'{", ".join(str(x) for x in W[1:-1])} balls. Win the Chase and a team jumps out of that order, '
            f'so the teams with a worse record move up a tier.')
    return (f'<div class="pold">{rows}</div><div class="potab"><div class="ptr th"><b>#</b><b>Team</b>'
            f'<b>Now</b><b>{SEASON + 1} lottery balls &middot; chance</b></div>{"".join(trs)}'
            f'</div><div class="pfoot">{note}</div>')


def _po_honors(state) -> str:
    h = state["honors"]

    def tile(kick, o, sub, cls=""):
        if o:
            return (f'<div class="poh-t {cls}">{_po_face(o)}<div><small>{kick}</small>'
                    f'<b>{config.manager_name(o)}</b><span>{sub}</span></div></div>')
        return f'<div class="poh-t {cls} tbd"><div><small>{kick}</small><b>Decided Wk {sub}</b></div></div>'
    rc = h["reg_champ"]
    r = (state.get("records") or {}).get(rc) or {}
    weeks = state["weeks"]
    tiles = [tile(f"{SEASON} regular-season champ", rc, f'{_po_rec(state, rc)} &middot; {r.get("pf", 0):,.0f} pts &middot; seed 1', "gold"),
             tile(f"{SEASON} champion", h["champion"], "won the title game" if h["champion"] else max(state["fmt"]["championship"]["title_weeks"]), "gold"),
             tile(f"{SEASON} Chase for the Pick", h["chase_winner"],
                  f'{state["weights"][0]} balls' if h["chase_winner"] else state["fmt"]["chase"]["final_week"], "c")]
    if h.get("last_champ"):
        tiles.append(tile(f"{SEASON - 1} champion", h["last_champ"],
                          "defending" if h["last_champ"] in state["alive_title"] else "out of the title race"))
    _ = weeks
    return '<div class="pohs">' + "".join(tiles) + "</div>"


_PO_CSS = """<style>
.pof{width:34px;height:34px;border-radius:50%;flex:none;display:inline-flex;align-items:center;justify-content:center;
 object-fit:cover;background:var(--panel2);box-shadow:0 0 0 2px var(--purple-l);font:600 12px var(--font-display);color:var(--purple)}
.pof.me,.me>.pof,.me .pof{box-shadow:0 0 0 2px var(--gold-d)}
.pmy{margin:6px 0 18px;border-radius:16px;overflow:hidden;background:var(--purple-d);color:#fff;
 box-shadow:0 10px 30px rgba(42,26,94,.25)}
.pmy-h{padding:10px 16px;font:600 12px var(--font-body);letter-spacing:.12em;text-transform:uppercase;color:#d9ccff;
 background:linear-gradient(90deg,rgba(255,206,31,.22),transparent)}
.pmy-g{display:grid;grid-template-columns:minmax(0,1fr) 170px minmax(0,1fr);align-items:center;padding:16px 14px 10px}
.pmy-s{text-align:center;min-width:0}
.pmy-s .pof.big{width:92px;height:92px;background:#1c1238;object-fit:cover;box-shadow:0 0 0 4px var(--purple-l),0 0 24px rgba(122,91,216,.6)}
.pmy-s.me .pof.big{box-shadow:0 0 0 4px var(--gold),0 0 26px rgba(255,206,31,.55)}
.pmy-n{margin-top:10px;font:600 22px var(--font-display);letter-spacing:.04em;color:#fff}
.pmy-n i{font-style:normal;color:#b8a6f0;margin-right:8px}
.pmy-s.me .pmy-n{color:var(--gold)}
.pmy-s small{display:block;font:500 12px var(--font-body);color:#c9bcef;overflow-wrap:anywhere}
.pmy-t{font:600 46px/1.05 var(--font-display);margin-top:6px}
.pmy-s.me .pmy-t{color:var(--gold)}
.pmy-s small.lg{color:#e9e1ff;font-size:12.5px}
.pmy-m{text-align:center;display:grid;gap:3px}
.pmy-m b{font:600 40px/1 var(--font-display);color:var(--gold)}
.pmy-m span{font:500 12px var(--font-body);color:#d9ccff}
.pmy-m small{font:500 12px var(--font-body);color:#b8a6f0}
.pmy-f{padding:10px 16px 14px;display:grid;gap:6px;background:rgba(0,0,0,.18)}
.pmy-f .pos-st{color:#efe8ff}.pmy-f .pos-st b{color:var(--gold)}
.pos-st{font:500 13px/1.4 var(--font-body);color:var(--ink)}
.pos-st span{display:inline-block;font:700 10.5px var(--font-body);letter-spacing:.1em;padding:1px 7px;border-radius:4px;margin-right:8px}
.pos-st span.w{background:rgba(31,138,91,.16);color:var(--teal)}.pos-st span.l{background:rgba(214,51,108,.14);color:var(--red)}
.pmy-f .pos-st span.w{background:rgba(127,216,180,.2);color:#8ff0c4}.pmy-f .pos-st span.l{background:rgba(255,120,160,.2);color:#ffb3c7}
.pocs{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,430px),1fr));gap:12px;margin:4px 0 8px}
.pocs.sm{grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr))}
.pocs-h{font:600 11px var(--font-body);letter-spacing:.14em;text-transform:uppercase;color:var(--muted);margin:14px 0 4px}
.poc{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:10px 14px 12px;display:grid;gap:4px;align-content:start}
.poc.gold{border-color:rgba(201,151,0,.45)}
.poc.mine{box-shadow:0 0 0 2px var(--gold)}
.poh{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap}
.poh b{font:600 15px var(--font-display);letter-spacing:.04em;text-transform:uppercase;color:var(--purple)}
.poc.gold .poh b{color:var(--gold-d)}
.poh span{font:500 12px var(--font-body);color:var(--muted)}
.pobadge{font:700 10px var(--font-body);letter-spacing:.12em;padding:2px 7px;border-radius:4px;background:var(--panel2);color:var(--muted)}
.pobadge.live{background:rgba(214,51,108,.12);color:var(--red)}
.por{display:grid;grid-template-columns:34px minmax(0,1fr) auto 64px 40px;gap:4px 10px;align-items:center;padding:7px 0;border-top:1px solid var(--line)}
.poh+.por{border-top:0}
.por .pn{min-width:0;line-height:1.25}
.por .pn b{display:block;font:600 14px var(--font-body);color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.por .pn b i{font-style:normal;color:var(--purple-l);margin-right:6px}
.por.me .pn b{color:var(--gold-d)}
.por .pn small{display:block;font:500 12px var(--font-body);color:var(--muted);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.plg{display:flex;gap:6px}
.plg u{text-decoration:none;min-width:46px;text-align:right;font:600 13px var(--font-body);color:var(--ink)}
.plg u.live{color:var(--red)}.plg u.fut{color:var(--muted)}
.plg u small{display:block;font:500 10.5px var(--font-body);color:var(--muted)}
.ptot{text-align:right;line-height:1.1}.ptot strong{font:600 22px var(--font-display);color:var(--ink)}
.por.me .ptot strong{color:var(--gold-d)}
.ptot small{display:block;font:500 11px var(--font-body);color:var(--muted)}
.por>em{font:600 12.5px var(--font-body);font-style:normal;color:var(--purple);text-align:right}
.por>em.adv{color:var(--teal);font-size:10.5px;letter-spacing:.06em}.por>em.out{color:var(--red);font-size:10.5px;letter-spacing:.06em}
.por.lost{opacity:.6}
.popend{display:flex;flex-wrap:wrap;gap:8px 18px;padding:6px 0 2px}
.pog{display:flex;align-items:center}.pog .pof{width:30px;height:30px;margin-right:-8px}
.pog i{font-style:normal;margin-left:16px;font:600 13px var(--font-body);color:var(--ink);line-height:1.2}
.pog i small{display:block;font:500 11px var(--font-body);color:var(--muted)}
.pnote{font:500 12px var(--font-body);color:var(--muted)}
.pold{display:grid;gap:8px;margin:4px 0 10px}
.pol{display:grid;grid-template-columns:200px 170px minmax(0,1fr);gap:12px;align-items:center;background:var(--panel);
 border:1px solid var(--line);border-radius:12px;padding:9px 14px}
.pol.gold{border-color:rgba(201,151,0,.5)}.pol.cy{border-color:rgba(35,144,192,.45)}
.pol .lp b{display:block;font:600 16px var(--font-display);text-transform:uppercase;color:var(--purple)}
.pol.gold .lp b{color:var(--gold-d)}.pol.cy .lp b{color:var(--cyan)}
.pol small{font:500 12px var(--font-body);color:var(--muted)}
.pol .lc b{font:600 18px var(--font-display);color:var(--ink)}
.pol .lw{display:flex;flex-wrap:wrap;gap:6px}
.who{flex:none;white-space:nowrap;display:inline-flex;align-items:center;gap:6px;padding:2px 9px 2px 2px;border-radius:99px;background:var(--panel2);
 font:600 12.5px var(--font-body);color:var(--ink)}
.who .pof{width:24px;height:24px}.who em{font-style:normal;color:var(--purple)}.who.me{background:rgba(255,206,31,.22)}
.potab{background:var(--panel);border:1px solid var(--line);border-radius:12px;overflow:hidden}
.ptr{display:grid;grid-template-columns:40px minmax(0,1.2fr) 110px minmax(0,1.6fr);gap:4px 10px;align-items:center;
 padding:6px 12px;border-top:1px solid var(--line);font:500 13px var(--font-body);color:var(--ink)}
.ptr.th{border-top:0;font:600 11px var(--font-body);letter-spacing:.1em;text-transform:uppercase;color:var(--muted)}
.ptr.th b{font:inherit;color:inherit}
.ptr.me{background:rgba(255,206,31,.12)}
.ptr b.sd{font:600 16px var(--font-display);color:var(--purple-l)}
.ptr .nm{display:flex;align-items:center;gap:8px;min-width:0;white-space:nowrap}.ptr .nm .pof{width:28px;height:28px}
.ptr .nm b{font-weight:600;overflow:hidden;text-overflow:ellipsis}.ptr .nm small{color:var(--muted)}
.ptr .st{font:700 10.5px var(--font-body);font-style:normal;letter-spacing:.08em;text-transform:uppercase;padding:2px 7px;border-radius:4px;white-space:nowrap}
.ptr .st.title{background:rgba(255,206,31,.25);color:#8a6400}.ptr .st.chase{background:rgba(35,144,192,.14);color:var(--cyan)}
.ptr .st.out{background:var(--panel2);color:var(--muted)}
.bls{display:flex;flex-wrap:wrap;gap:4px 10px}
.bl{white-space:nowrap;color:var(--muted)}.bl b{color:var(--ink)}.bl.hi b{color:var(--cyan)}
.pfoot{font:500 12.5px/1.5 var(--font-body);color:var(--muted);margin:8px 2px 0}
.pohs{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr));gap:10px;margin:4px 0 8px}
.poh-t{display:flex;gap:10px;align-items:center;background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:10px 12px}
.poh-t.gold{background:linear-gradient(180deg,#fff8d6,#fff);border-color:rgba(201,151,0,.45)}
.poh-t.c{border-color:rgba(35,144,192,.4)}
.poh-t .pof{width:46px;height:46px}
.poh-t small{display:block;font:600 10.5px var(--font-body);letter-spacing:.1em;text-transform:uppercase;color:var(--muted)}
.poh-t b{display:block;font:600 18px var(--font-display);color:var(--ink)}
.poh-t span{font:500 12px var(--font-body);color:var(--muted)}
.poh-t.tbd b{color:var(--muted)}
@media (max-width:760px){
 iframe[srcdoc*="bb-playoff-grid"]{height:600px !important}
 [data-testid="stElementContainer"]:has(> iframe[srcdoc*="bb-playoff-grid"]){max-height:600px;overflow:hidden}
 .pmy-g{grid-template-columns:minmax(0,1fr) 92px minmax(0,1fr);padding:12px 6px 8px}
 .pmy-s .pof.big{width:64px;height:64px}.pmy-n{font-size:17px}.pmy-t{font-size:32px}.pmy-m b{font-size:28px}
 .pmy-s small{font-size:11px}
 .por{grid-template-columns:30px minmax(0,1fr) 56px 34px}.por .plg{display:none}.por .pof{width:30px;height:30px}
 .pol{grid-template-columns:1fr 1fr}.pol .lw{grid-column:1/-1}
 .ptr{grid-template-columns:24px minmax(0,1fr) auto;padding:7px 10px}.ptr .bls{grid-column:2/-1}
 .ptr.th b:nth-child(3){display:none}.ptr.th b:nth-child(4){grid-column:3}
 .who{font-size:12px}
}
</style>"""


def _render_playoff_home() -> bool:
    """Home in playoff mode (the last regular-season week through the
    final, or previewed with ?playoffs=1). False — and Home renders as usual
    — when it isn't the playoffs or anything here fails."""
    cur = _po_week()
    if cur is None:
        return False
    me = _me()
    try:
        state = get_playoff_state(cur, _po_last_champ())
        if not state:
            return False
        hero = _po_hero_html(state, me)
        my = _po_my_card(state, me) if me else ""
        rounds = _po_round_cards(state, me)
        ladder = _po_ladder(state, me)
        honors = _po_honors(state)
    except Exception:  # noqa: BLE001 — never take Home down
        return False
    if hero:
        components.html(hero, height=660)
    st.markdown(_PO_CSS, unsafe_allow_html=True)
    if me:
        st.markdown(my, unsafe_allow_html=True)
    else:
        st.markdown(_picker_html(compact=True), unsafe_allow_html=True)
    head = "This <span class=\"g\">round</span>" if state["status"] != "projected" else "If the season ended <span class=\"g\">today</span>"
    weeks = state["weeks"]
    r1 = state["fmt"]["championship"]["semi_weeks"]
    cap = (f"semis + Chase round 1 &middot; wks {r1[0]}&ndash;{r1[-1]}" if state["round"] == "round1"
           else f"title game + the Chase &middot; wks {weeks[2]}&ndash;{weeks[-1]}")
    st.markdown(theme.section_head(head, cap), unsafe_allow_html=True)
    st.markdown(rounds, unsafe_allow_html=True)
    st.markdown(theme.section_head('What every finish is <span class="g">worth</span>',
                                   f"the trophy and the {SEASON + 1} draft-order lottery"), unsafe_allow_html=True)
    st.markdown(ladder, unsafe_allow_html=True)
    st.markdown(theme.section_head('<span class="g">Honors</span>', "this year so far, and last year"),
                unsafe_allow_html=True)
    st.markdown(honors, unsafe_allow_html=True)
    notes = ["Seeds and records are Sleeper's: wins include the weekly league-median game, ties broken on points for."]
    if state["projected_seeds"]:
        notes.append("Projected seeds: the bracket locks when the last regular-season week is final.")
    notes.append("Every game is decided on points scored in its weeks; a tie goes to the higher seed. "
                 "Win % comes from each lineup's projection, played out 6,000 times.")
    if not state["fmt"].get("confirmed"):
        c = state["fmt"]["chase"]
        notes.append(f"Format assumed, not yet confirmed by the commissioner: the Chase's round 1 over "
                     f"wks {c['round1_weeks'][0]}&ndash;{c['round1_weeks'][-1]}, a wk {c['three_way_week']} three-way "
                     f"(top {c.get('advance', 2)} go on) and a wk {c['final_week']} final, and the tiebreak.")
    st.markdown('<div class="pfoot">' + "<br>".join(notes) + "</div>", unsafe_allow_html=True)
    return True


def _po_plain(html: str) -> str:
    return re.sub(r"<[^>]+>", "", html or "").replace("&middot;", "·").replace("&ndash;", "–").replace("&amp;", "&")


def _po_hero_data(state, me) -> dict:
    """Everything the Grid template draws, keyed by seed (__DATA__)."""
    from kreeper import playoff_home
    seeds, so, G0 = state["seeds"], state["seed_of"], state["games"]
    fmt, W = state["fmt"], state["weights"]
    h = state["honors"]
    done = (h["champion"] is not None, h["chase_winner"] is not None)
    S = {}
    for o in seeds:
        n = so[o]
        alive = o in state["alive_title"] or o in state["alive_chase"]
        S[n] = {"k": o, "last": _po_short(o).upper(), "name": config.manager_name(o), "team": _team_name(o),
                "rec": _po_plain(_po_rec(state, o)), "me": o == me, "out": not alive, "ini": _initials(o)}
    sd = lambda o: so.get(o) if o else None  # noqa: E731
    wks = lambda ws: f"Wk {ws[0]}" if len(ws) == 1 else f"Wks {ws[0]}–{ws[-1]}"  # noqa: E731
    mine = playoff_home.my_game(state, me)
    mine_key = mine["key"] if mine else None

    def parts(g):
        st_html = _po_stakes(state, g, me)
        bits = re.findall(r'<div class="pos-st"><span class="(\w)">\w+</span>(.*?)</div>', st_html)
        win = next((b for c, b in bits if c == "w"), "")
        lose = next((b for c, b in bits if c == "l"), "")
        return win, ("Lose: " + lose if lose else "")
    G = {}
    for k in playoff_home.GAME_ORDER:
        g = G0[k]
        plays, note = parts(g)
        e = {"side": g["side"], "state": g["state"], "mine": k == mine_key, "round": _po_plain(_po_game_title(state, g)),
             "wks": wks(g["weeks"]), "plays": plays, "note": note}
        if g["kind"] == "three":
            e["chip"] = f"THREE-WAY · WK {g['weeks'][0]}"
            e["foot"] = f"TOP {fmt['chase'].get('advance', 2)} ADVANCE · 3RD OUT"
            e["from"] = [[sd(o) for o in c] for c in g["cands"]]
            if all(g["teams"]):
                rows = []
                for l in g["legs"]:
                    o = l["owner"]
                    tag = ("ADV" if o in g["advance"] else "OUT") if g["state"] == "final" else (
                        f'{g["p_adv"].get(o, 0):.0f}% ON' if g["p_adv"] else "")
                    score = f'{l["pts"]:.1f}' if l["state"] != "future" else f'{l["proj"]:.0f}'
                    rows.append({"seed": sd(o), "score": score, "tag": tag})
                if g["state"] == "final":
                    rows.sort(key=lambda r: (r["tag"] != "ADV", r["seed"]))
                e["rows"] = rows
                e["pj"] = ("one week, each team's own score" if g["state"] == "future"
                           else "final" if g["state"] == "final" else "score so far · top two go on")
                e["from"] = [[sd(o)] for o in g["teams"]]
            G[k] = e
            continue
        e.update({"a": sd(g["a"]), "b": sd(g["b"]), "winner": sd(g["winner"])})
        if k in ("sf1", "sf2") or k.startswith("c"):
            pair = (fmt["championship"]["semis"][int(k[2]) - 1] if k.startswith("sf")
                    else fmt["chase"]["pairs"][int(k[1:]) - 1])
            e["pa_seed"], e["pb_seed"] = pair
        if g["a"] and g["b"]:
            e["sa"], e["sb"] = f'{g["tot_a"]:.1f}', f'{g["tot_b"]:.1f}'
            lab = {"sf1": "SEMI", "sf2": "SEMI", "title": "TITLE", "final": "CHASE FINAL"}.get(k, "CHASE R1")
            e["chip"] = ("YOUR GAME · " if k == mine_key else lab + " · ") + f'{sd(g["a"])} v {sd(g["b"])}'
            pa = g["p_a"] if g["p_a"] is not None else 50.0
            if g["state"] == "final":
                e["line"] = f'FINAL · {_po_short(g["winner"]).upper()} WINS'
                e["pj"] = "final" + (" · two-week total" if len(g["weeks"]) > 1 else "")
            else:
                e["line"] = f'PROJ {g["proj_a"]:.0f}–{g["proj_b"]:.0f} · {pa:.0f}/{100 - pa:.0f}%'
                legs_in = sum(1 for l in g["legs"] if l["a"]["state"] != "future")
                e["pj"] = ((f"score so far · leg {max(legs_in, 1)} of {len(g['weeks'])} · " if g["state"] == "live" else "")
                           + f'proj {g["proj_a"]:.0f}–{g["proj_b"]:.0f} · win {pa:.0f}% / {100 - pa:.0f}%')
        else:
            if k == "title":
                e["chip"] = f"TITLE · {wks(g['weeks']).upper()}"
                e["from"] = [[sd(o) for o in (g.get("cands_a") or [])], [sd(o) for o in (g.get("cands_b") or [])]]
            else:
                e["chip"] = f"CHASE FINAL · {wks(g['weeks']).upper()}"
                th = G0["three"]
                e["from"] = [[sd(o) for o in th["teams"]]] if all(th["teams"]) else []
                e["foot"] = "TWO OF THESE THREE"
        G[k] = e
    cur, weeks = state["cur"], state["weeks"]
    plan = [{"week": p["week"], "label": p.get("short") or p["label"],
             "cls": "now" if p["week"] == cur else "done" if p["week"] < cur else ""} for p in state["plan"]]
    if state["status"] == "projected":
        title = f"{SEASON} PLAYOFFS · <b>PROJECTED</b>"
        sub = f"if the season ended today · the bracket locks after wk {weeks[0] - 1}"
    elif state["status"] == "complete":
        title = f"{SEASON} PLAYOFFS · <b>FINAL</b>"
        sub = "the title and the Chase are decided"
    else:
        title = f"{SEASON} PLAYOFFS · <b>WK {cur}</b> OF {weeks[-1]}"
        sub = next((p["label"] for p in state["plan"] if p["week"] == cur), "")
    chips = []
    if h["reg_champ"]:
        r = (state.get("records") or {}).get(h["reg_champ"]) or {}
        chips.append({"kind": "g", "seed": 1, "label": "Reg-season champ",
                      "text": f'{_po_short(h["reg_champ"])} {r.get("wins", 0)}–{r.get("losses", 0)}'})
    if h["champion"]:
        chips.append({"kind": "g", "seed": sd(h["champion"]), "label": f"{SEASON} champ", "text": _po_short(h["champion"])})
    if h["chase_winner"]:
        chips.append({"kind": "c", "seed": sd(h["chase_winner"]), "label": f"{SEASON} Chase", "text": _po_short(h["chase_winner"])})
    if h.get("last_champ") and h["last_champ"] in so:
        chips.append({"kind": "g", "seed": sd(h["last_champ"]), "label": f"{SEASON - 1} champ", "text": _po_short(h["last_champ"])})
    last_w = max(fmt["championship"]["title_weeks"])
    trophy = ({"l1": "CHAMPION", "l2": config.manager_name(h["champion"]).upper()} if h["champion"]
              else {"l1": "CHAMPION", "l2": f"DECIDED WK {last_w}"})
    drum = ({"l1": f"{W[0]} BALLS", "l2": config.manager_name(h["chase_winner"]).upper()} if h["chase_winner"]
            else {"l1": f"{W[0]} BALLS", "l2": f"CHASE WINNER · {SEASON + 1} LOTTERY"})
    holo = ({"seed": sd(h["last_champ"]), "l1": f"{SEASON - 1} CHAMP", "l2": config.manager_name(h["last_champ"]).upper()}
            if h.get("last_champ") in so else None)
    q = st.query_params
    return {"S": S, "G": G, "faces": {o: _po_face_uri(o) for o in seeds if _po_face_uri(o)},
            "semis": fmt["championship"]["semis"], "pairs": fmt["chase"]["pairs"],
            "me": sd(me), "mineKey": mine_key, "balls": int(W[0]), "trophy": trophy, "drum": drum, "holo": holo,
            "hud": {"title": title, "sub": sub, "chips": chips, "weeks": plan},
            "take": q.get("po_take") or "", "still": q.get("po_still") == "1", "_done": list(done)}


@st.cache_data(ttl=900, show_spinner=False)
def _po_grid_html(data_json: str, tpl_mtime: float) -> str:
    from pathlib import Path
    tpl = (Path(__file__).parent / "kreeper" / "static" / "grid_playoffs.html").read_text()
    return tpl.replace("__DATA__", data_json.replace("</", "<\\/"))


def _po_hero_html(state, me) -> str:
    """The 3D Bracket Grid hero (kreeper/static/grid_playoffs.html), or ""
    if anything about it fails — the cards below carry every number anyway."""
    try:
        from pathlib import Path
        tpl = Path(__file__).parent / "kreeper" / "static" / "grid_playoffs.html"
        return _po_grid_html(json.dumps(_po_hero_data(state, me)), tpl.stat().st_mtime)
    except Exception:  # noqa: BLE001
        return ""


def render_home() -> None:
    """Home leads with whatever's actually useful right now — keeper
    decisions while they're still open, draft prep once they're locked, the
    draft recap once it wraps, and title odds once the season's live. See
    kreeper/phase.py for how the phase is inferred. The top-bar masthead
    already carries the branding and phase status, so Home goes
    straight into content."""
    if _render_playoff_home():  # the playoffs (or ?playoffs=1): Home is the bracket
        return
    ph = _current_phase()
    if ph == "pre_draft":
        _render_home_pre_draft()
    elif ph == "pre_season":
        _render_home_pre_season()
    elif ph == "in_season":
        _render_home_in_season()
    elif ph == "offseason":
        _render_home_offseason()
    else:
        _render_home_keepers_open()
    render_refresh_control()


def render_refresh_control() -> None:
    """Refresh-after-a-trade, parked at the foot of Home: drop the cached
    rosters, traded picks and transactions so a deal shows up now instead of
    in ~30 minutes."""
    st.divider()
    st.caption(f"**{LEAGUE.get('name', 'Babies and Boomer')}** · season **{SEASON}** · {NT} teams · "
               f"{DRAFT_ROUNDS} rds · {str(LEAGUE.get('scoring', 'ppr')).upper()}")
    if st.button("Refresh rosters & picks", key="refresh_rosters",
                 help="Just made a trade? Pull the latest rosters, traded picks and trades "
                      "from Sleeper instead of waiting ~30 min for the cache."):
        # getattr: belt and braces on top of _fresh_kreeper, so a stale
        # sleeper module can never take Home down over a missing helper
        inval = getattr(sleeper, "invalidate_league_cache", None)
        if inval:
            inval(LEAGUE["sleeper_league_id"])
        st.cache_data.clear()
        st.rerun()


def _render_home_keepers_open() -> None:
    render_countdown()
    render_home_glance()
    render_keeper_value_board()


def _render_home_pre_draft() -> None:
    render_home_glance()
    render_draft_capital()


def _render_home_pre_season() -> None:
    st.markdown('<h2 class="two-tone">The <span class="g">Draft</span></h2>', unsafe_allow_html=True)
    st.caption("It's in the books — here's how it landed.")
    render_draft_board()
    render_odds()


def _team_of(owner: str) -> str:
    """How a team is labelled everywhere: the manager's real name (the league
    goes by names, not team names). The team name is _team_name, used as the
    small second line."""
    return config.manager_name(owner)


def _team_name(owner: str) -> str:
    """The Sleeper team name, or "" for someone who never named a team."""
    m = MANAGERS.get(str(owner)) or {}
    return m.get("team") or ""


def _two_cell(owner: str, win: bool = False) -> str:
    """Two-line table cell: the manager's name on top, their team name under it."""
    return (f'<td class="two{" w" if win else ""}"><div class="tw">{_mgr_face(owner)}<div><b>{_team_of(owner)}</b>'
            f'<span>{_team_name(owner)}</span></div></div></td>')


@st.cache_data(ttl=900, show_spinner=False)
def get_recent_moves():
    return season.recent_moves(limit=8)


def _move_player_html(pid: str) -> str:
    p = sleeper.get_players().get(str(pid)) or {}
    nm = p.get("full_name") or p.get("last_name") or str(pid)
    pos = p.get("position") or ""
    return f'{nm}<span class="pos">{pos}</span>' if pos else nm


# ------------------------------------------------------------------ this week
# The Draft Room's weekly screens, rebuilt for Kreeper: a live matchup card,
# lineup advice, every matchup slot by slot. These are the only pages that
# know whose phone they're on — see _me(). Everything league-wide stays
# league-wide.
_START_CHIP = '<span class="chip good">start</span>'
_POSC = {"QB": "#a2447f", "RB": "#1f8a5b", "WR": "#2563b5", "TE": "#b07400", "K": "#6b6580", "DEF": "#4b5a73"}


def _me():
    """The manager this device belongs to, or None.

    Carried in the URL as `me=<owner_id>`. The browser remembers it in
    localStorage and the nav script (render_bottom_bar) puts it back on every
    in-app link, and on a bare URL or bookmark reloads once with it added. A
    cookie would be simpler but Streamlit Cloud's proxy doesn't pass app
    cookies through to st.context — it worked locally and forgot the team on
    every page change in production. No passwords: it only decides whose
    matchup leads, and anyone can switch from the masthead dropdown."""
    q = st.query_params.get("me")
    if q in MANAGERS:
        st.session_state["me"] = q
        return q
    s = st.session_state.get("me")
    return s if s in MANAGERS else None


def _href_with(**kv) -> str:
    """This page's URL with some params replaced — for links that should
    switch something (the team) without leaving the page."""
    from urllib.parse import urlencode
    q = {k: st.query_params.get(k) for k in st.query_params.keys()}
    q.update({k: v for k, v in kv.items() if v is not None})
    return "?" + urlencode(q)


def _initials(owner: str) -> str:
    parts = config.manager_name(owner).split()
    if not parts:
        return "?"
    return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else parts[0][1:2])).upper()


@st.cache_data(show_spinner=False)
def _mgr_photo(owner, tone: str = "") -> str | None:
    """A manager's photo file as a data URI: natural colour (tone "") or one
    of the printed treatments (faces.LOOKS). None when there's no file.
    Pages ask by drawn size through _face_uri, not by tone."""
    return faces.data_uri(owner, tone)


def _face_uri(owner, px: float, look: str = "k") -> str | None:
    """THE size rule (kreeper/faces.py): natural colour for a face drawn up
    to faces.NATURAL_MAX px, the halftone print `look` (g you, p them,
    k neutral) above that."""
    return _mgr_photo(str(owner), faces.look_for(px, look)) if owner else None


def _mgr_face(owner, cls: str = "") -> str:
    """The manager's circle (64px or less, so natural colour): their photo,
    or their initials until one exists."""
    src = _face_uri(owner, faces.NATURAL_MAX)
    inner = f'<img src="{src}" alt="">' if src else _initials(owner) if owner else "?"
    return f'<i class="mf{" " + cls if cls else ""}{"" if src else " ini"}">{inner}</i>'


@st.cache_data(ttl=86400, show_spinner=False)
def get_player_meta() -> dict:
    """{pid: (name, pos, nfl_team)} for every skill-position player."""
    out = {}
    for pid, p in sleeper.get_players().items():
        pos = p.get("position")
        if pos in gameday.LINEUP_POS:
            nm = p.get("full_name") or f'{p.get("first_name", "")} {p.get("last_name", "")}'.strip()
            out[str(pid)] = (nm or str(pid), pos, p.get("team") or "")
    return out


@st.cache_data(ttl=86400, show_spinner=False)
def _pos_team_maps():
    meta = get_player_meta()
    return {p: m[1] for p, m in meta.items()}, {p: m[2] for p, m in meta.items()}


def _pname(pid: str) -> str:
    return get_player_meta().get(str(pid), (str(pid), "", ""))[0]


@st.cache_data(ttl=3600, show_spinner=False)
def get_injury_map() -> dict:
    """{pid: (injury_status, practice_participation, body_part)} for every
    flagged lineup-position player, from Sleeper's player blob (refreshed
    daily — Sleeper asks for no more than that)."""
    out = {}
    for pid, p in sleeper.get_players().items():
        if p.get("position") in gameday.LINEUP_POS and (p.get("injury_status") or p.get("practice_participation")):
            out[str(pid)] = (p.get("injury_status"), p.get("practice_participation"), p.get("injury_body_part"))
    return out


def _risk(ctx: dict, pid: str) -> dict:
    """gameday.injury_risk for one player in this week's context, plus the
    evidence behind it for the hover text."""
    pos_of, team_of = _pos_team_maps()
    status, practice, part = get_injury_map().get(str(pid), (None, None, None))
    r = gameday.injury_risk(status, practice, pos_of.get(str(pid), ""),
                            gameday.status(ctx["games"], team_of.get(str(pid), "")))
    r["why"] = " · ".join(x for x in (status, part, f"practice: {practice}" if practice else None) if x)
    return r


def _risk_td(ctx: dict, pid: str) -> str:
    r = _risk(ctx, pid)
    if r["pct"] is None:
        return '<td class="risk"><span class="rkp ok">&mdash;</span></td>'
    lab = f'{r["label"]} ' if r["label"] else ""
    tip = r["why"] or "no injury tag — the usual in-game risk for his position"
    return f'<td class="risk" title="{tip}"><span class="rkp {r["level"]}">{lab}{r["pct"]}%</span></td>'


_RISK_NOTE = ("Risk % = the chance a player misses the game or gets hurt in it: his injury tag "
              "(moved by this week's practice report) plus a typical in-game rate for his "
              "position. Projections are discounted by the chance he misses, so an Out player "
              "projects 0. An estimate, not a medical model; tags refresh daily.")


@st.cache_data(ttl=30, show_spinner=False)
def get_week_ctx(week: int) -> dict:
    """Everything the weekly pages need for one week, cached 30s so a page
    refreshing every 30s for eight phones is still one call per source.

    sides: {owner: {mid, starters, players, actual}}; starters are aligned
    to `slots` the way Sleeper stores them.

    In a playoff week, `labels` names each game ({frozenset(a, b): "Semifinal
    · leg 1 of 2"}) from the playoff Home's bracket (kreeper/playoff_home.py),
    and teams Sleeper leaves unpaired (B&B's Chase 9 v 10 is not a Sleeper
    matchup) are paired the way the league's format plays them, under a
    made-up matchup id. `three` lists a three-way Chase week's teams."""
    lid = LEAGUE["sleeper_league_id"]
    games = gameday.load_week(SEASON, week)
    live = gameday.any_live(games)
    rows = sleeper.get_matchups(lid, week, ttl=30 if live else 600) or []
    rosters = sleeper.get_rosters(lid)
    r2o = {int(r["roster_id"]): str(r.get("owner_id")) for r in rosters}
    roster_players = {r2o[int(r["roster_id"])]: [str(p) for p in (r.get("players") or [])] for r in rosters}
    slots = [s for s in (sleeper.get_league(lid).get("roster_positions") or [])
             if s not in ("BN", "IR", "TAXI")]
    sides, loose = {}, {}
    for m in rows:
        o = r2o.get(int(m.get("roster_id") or 0))
        if not o:
            continue
        (sides if m.get("matchup_id") is not None else loose)[o] = {
            "owner": o, "mid": m.get("matchup_id"),
            "starters": [str(p) for p in (m.get("starters") or [])],
            "players": [str(p) for p in (m.get("players") or [])] or roster_players.get(o, []),
            "actual": {str(k): float(v or 0) for k, v in (m.get("players_points") or {}).items()}}
    labels, three = {}, []
    if week > season.regular_season_weeks():
        for i, g in enumerate(_po_games(week)):
            if g["kind"] == "three":
                three = [o for o in g["teams"] if o in sides or o in loose]
                continue
            a, b = g["a"], g["b"]
            labels[frozenset((a, b))] = g["label"]
            if a in loose and b in loose:
                for o in (a, b):
                    sides[o] = {**loose.pop(o), "mid": 9000 + i}
    # Projections are Sleeper's, discounted by each player's chance of missing
    # the game. Sleeper is slow to zero an Out player, and undiscounted the
    # lineup advice told people to START him (Breece Hall, Out, quad).
    proj = dict(gameday.week_projections(SEASON, week))
    for pid, (status, practice, _part) in get_injury_map().items():
        if pid in proj:
            miss = gameday.injury_risk(status, practice, "")["miss"]
            if miss:
                proj[pid] = round(proj[pid] * (1 - miss), 2)
    return {"week": week, "games": games, "live": live, "slots": slots, "sides": sides,
            "proj": proj, "labels": labels, "three": three, "loose": loose}


_PO_LABEL = {"sf1": "Semifinal", "sf2": "Semifinal", "title": "Championship",
             "c1": "Chase for the Pick", "c2": "Chase for the Pick", "c3": "Chase for the Pick",
             "three": "Chase three-way", "final": "Chase final"}


def _po_games(week: int) -> list:
    """The playoff games that play `week`, from the playoff Home's bracket
    state: [{kind: "h2h", a, b, label} | {kind: "three", teams, label}].
    [] when the bracket can't be read (Live then shows Sleeper's pairs)."""
    try:
        state = get_playoff_state(week, _po_last_champ()) or {}
    except Exception:  # noqa: BLE001
        return []
    out = []
    for k, g in (state.get("games") or {}).items():
        wks = list(g.get("weeks") or [])
        if week not in wks:
            continue
        label = _PO_LABEL.get(k, "Playoffs") + (f" · leg {wks.index(week) + 1} of {len(wks)}" if len(wks) > 1 else "")
        if g.get("kind") == "three":
            out.append({"kind": "three", "teams": list(g.get("teams") or []), "label": label})
        elif g.get("a") and g.get("b"):
            out.append({"kind": "h2h", "a": g["a"], "b": g["b"], "label": label})
    return out


def _outlook(ctx: dict, side: dict, starters=None) -> dict:
    pos_of, team_of = _pos_team_maps()
    return gameday.side_outlook(starters if starters is not None else side["starters"],
                                side["actual"], ctx["proj"], pos_of, team_of, ctx["games"])


def _pairs(ctx: dict, me=None) -> list:
    """[(side_a, side_b)] for every matchup, `me` first and on the left."""
    by_mid = {}
    for s in ctx["sides"].values():
        by_mid.setdefault(s["mid"], []).append(s)
    out = []
    for mid in sorted(by_mid):
        pair = by_mid[mid]
        if len(pair) != 2:
            continue
        a, b = pair
        if b["owner"] == me:
            a, b = b, a
        out.append((a, b))
    out.sort(key=lambda ab: ab[0]["owner"] != me)
    return out


def _wp(a: dict, b: dict) -> float:
    return gameday.win_prob(a["final"], a["sd"], b["final"], b["sd"])


def _week_started(ctx: dict) -> bool:
    return any(g.get("state") != "pre" for g in ctx["games"].values())


def _slot_chip(pos: str, slot: str = "") -> str:
    c = _POSC.get(pos, "#8a8a95")
    return f'<span class="slot" style="--c:{c}">{slot or pos or "&mdash;"}</span>'


def _two_div(owner: str, win: bool = False) -> str:
    return (f'<div class="two{" w" if win else ""}"><b>{_team_of(owner)}</b>'
            f'<span>{_team_name(owner)}</span></div>')


_THUMB = "https://sleepercdn.com/content/nfl/players/thumb/{}.jpg"


_NOFACE = '<span class="xl-f"></span>'


def _ph_img(pid, cls: str) -> str:
    return (f'<img class="{cls}" src="{_THUMB.format(pid)}" alt="" onerror="this.style.visibility=\'hidden\'">'
            if pid else "")


def _top_pid(ctx: dict, side: dict):
    """The side's best projected starter — the face its scoreboard half wears."""
    ps = [p for p in (side.get("starters") or []) if p and p != "0"]
    return max(ps, key=lambda p: ctx["proj"].get(p, 0.0)) if ps else None


def _rec_of(owner: str) -> str:
    r = next((x for x in get_standings() if x["owner"] == owner), None)
    return f'{r["wins"]}-{r["losses"]}' if r else ""


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _bh(tone: str, kick: str, num, line: str, *, photo=None, grid=None) -> str:
    """A page's cover: royal when it wants you to act, black with a gold edge
    when it's telling you where you stand."""
    g = ""
    if grid:
        g = '<div class="bh-grid">' + "".join(f'<div><span>{k}</span><b>{v}</b><i>{s_}</i></div>'
                                              for k, v, s_ in grid) + '</div>'
    ph = _ph_img(photo, "bh-duo") if (photo and not grid) else ""
    return (f'<div class="kx bh {tone}{" has-grid" if grid else ""}"><div class="bh-l"><span class="bh-k">{kick}</span>'
            f'<b class="bh-n">{num}</b><em>{line}</em></div>{g}{ph}</div>')


def _hero_html(a: str, b: str, *, pill: str, big_a: float, big_b: float, kicker: str,
               wp: float, sub_a: str, sub_b: str, cells: list, photo_a=None, photo_b=None) -> str:
    """The matchup as a fight poster: you in the gold halftone print from the
    left edge, them in the purple print mirrored from the right, each fading
    before the score, a skewed gold VS on the seam, the win probability as the
    gold cover number in the middle, then four tiles. Without both prints it
    is the old cover: each side's best player."""
    tiles = "".join(f'<div><span>{k}</span><b class="{c}">{v}</b><i>{s_}</i></div>' for k, v, s_, c in cells)
    ra, rb = _rec_of(a), _rec_of(b)
    ga, gb = _face_uri(a, 200, "g"), _face_uri(b, 200, "p")
    fight = bool(ga and gb)
    ph_a = f'<img class="xb-ph xb-mg" src="{ga}" alt="">' if fight else _ph_img(photo_a, "xb-ph")
    ph_b = f'<img class="xb-ph xb-mg" src="{gb}" alt="">' if fight else _ph_img(photo_b, "xb-ph")
    lab = f"{kicker} · {pill}".replace("&middot;", "·").upper()
    vs = '<span class="xb-vs">VS</span>' if fight else ""
    f_ = " fight" if fight else ""
    return (
        f'<div class="kx xb{f_}{_intro("xb") if fight else ""}"><div class="xb-s me{f_}">{ph_a}<div class="xb-t">'
        f'<span>{_team_of(a)}{" &middot; " + ra if ra else ""}</span><b>{big_a:.1f}</b><i>{sub_a}</i></div></div>'
        f'<div class="xb-m">{vs}<span class="xb-k">{lab}</span><b>{wp * 100:.0f}<sup>%</sup></b><em>win probability</em>'
        f'<div class="xb-bar"><i style="width:{wp * 100:.0f}%"></i></div></div>'
        f'<div class="xb-s op{f_}"><div class="xb-t"><span>{_team_of(b)}{" &middot; " + rb if rb else ""}</span>'
        f'<b>{big_b:.1f}</b><i>{sub_b}</i></div>{ph_b}</div></div>'
        f'<div class="kx xb-tiles">{tiles}</div>')


def _flap(new: float, old) -> str:
    """A score as split-flap digits: the ones that changed since `old` (the
    last value this session showed) flip over like a stadium board."""
    ns = f"{new:.1f}"
    os_ = f"{old:.1f}" if isinstance(old, (int, float)) else ns
    os_ = os_.rjust(len(ns))[-len(ns):]
    out = []
    for c, o in zip(ns, os_):
        cls = "fd pt" if c == "." else "fd"
        if c == o:
            out.append(f'<span class="{cls} s">{c}</span>')
        else:
            o = o.strip() or "&nbsp;"
            out.append(f'<span class="{cls}"><span class="h t"><span>{c}</span></span><span class="h b"><span>{o}</span></span>'
                       f'<span class="ft"><span>{o}</span></span><span class="fb"><span>{c}</span></span></span>')
    return '<span class="fl">' + "".join(out) + '</span>'


def _intro(key: str) -> str:
    """" in" the first time `key` renders this session, so an entrance plays
    once per page load (every nav link is a full load) and not again on a
    rerun or Live's 30-second refresh."""
    seen = st.session_state.setdefault("_intros", set())
    if key in seen:
        return ""
    seen.add(key)
    return " in"


def _advice(me: str, week: int) -> dict | None:
    """Lineup advice for `me` in `week`, or None if they have no game."""
    ctx = get_week_ctx(week)
    side = ctx["sides"].get(me)
    if not side or not ctx["slots"]:
        return None
    pos_of, team_of = _pos_team_maps()
    locked = {p for p in side["players"]
              if gameday.status(ctx["games"], team_of.get(p, "")) in ("in", "post")}
    adv = gameday.lineup_advice(side["starters"], side["players"], ctx["slots"], ctx["proj"],
                                pos_of, locked=locked)
    adv["byes"] = [p for p in side["players"] if pos_of.get(p) in gameday.LINEUP_POS
                   and team_of.get(p) and team_of[p] not in ctx["games"] and ctx["games"]]
    adv["ctx"], adv["side"], adv["week"] = ctx, side, week
    return adv


def _todo_html(me: str, adv: dict) -> str:
    wk = adv["week"]
    cards = []
    for i, o, gain in adv["swaps"][:3]:
        cards.append(("&uarr;", f"Start {_pname(i)}, bench {_pname(o)}",
                      f"Week {wk} &middot; worth <b>+{gain:.1f}</b> to your total.",
                      f"+{gain:.1f}", "points", ""))
    for h in adv["holes"]:
        cards.append(("+", f"No {h} for Week {wk}",
                      "Nobody on your roster can fill it. Claim one before waivers run Wednesday.",
                      "0.0", "projected", "bad"))
    if adv["byes"]:
        cards.append(("&#9650;", f'Week {wk} takes {len(adv["byes"])} of yours',
                      ", ".join(_pname(p) for p in adv["byes"]) + ".",
                      str(len(adv["byes"])), "on bye", "bad"))
    ctx_ = adv["ctx"]
    hurt = [(p, _risk(ctx_, p)) for p in adv["side"]["starters"] if p and p != "0"]
    hurt = sorted(((p, r) for p, r in hurt if r["level"] in ("high", "out")), key=lambda x: -(x[1]["pct"] or 0))
    if hurt:
        cards.append(("+", f'{len(hurt)} starter{"s" if len(hurt) != 1 else ""} at real risk this week',
                      ", ".join(f'{_pname(p)} ({r["label"] or "—"}, {r["pct"]}%)' for p, r in hurt[:3])
                      + ". Line up a backup before he locks.",
                      f'{hurt[0][1]["pct"]}%', "risk", "bad"))
    if not cards:
        cards.append(("&#10003;", f"Your Week {wk} lineup is the best one you have",
                      "Nothing to change.", "", "", "good"))
    html = "".join(
        f'<div class="todo {c}{" hot" if (i == 0 and c != "good") else ""}"><span class="ic">{ic}</span><div><b>{t}</b><span>{s}</span></div>'
        f'<div class="tv"><b>{v}</b><i>{k}</i></div></div>' for i, (ic, t, s, v, k, c) in enumerate(cards))
    # B&B runs priority waivers, not FAAB, so there's no budget to show.
    html += '<div class="todo-foot">Waivers run <b>Wednesday</b>.</div>'
    return html


def _lineup_rows(ctx: dict, side: dict, *, flag=frozenset(), show_actual=True) -> str:
    """One lineup as one list: slot, face, name and game, a royal-to-gold bar,
    the risk chip and the points. A flagged row (one to bench) turns royal."""
    pos_of, team_of = _pos_team_maps()
    vals = []
    for pid in side["starters"]:
        played = gameday.status(ctx["games"], team_of.get(pid, "")) in ("in", "post")
        vals.append(side["actual"].get(pid, 0.0) if (show_actual and played) else ctx["proj"].get(pid, 0.0))
    mx = max(vals + [1.0])
    rows = []
    for slot, pid, v in zip(ctx["slots"], side["starters"], vals):
        if not pid or pid == "0":
            rows.append(f'<div class="xl swap"><span class="xl-s">{slot}</span><span></span>'
                        '<div class="xl-n"><b>Empty</b><i>nobody in this slot</i></div><div class="xl-b"></div>'
                        '<div class="xl-r"></div><b class="xl-p">0.0</b></div>')
            continue
        tm = team_of.get(pid, "")
        risk = _risk_td(ctx, pid).replace('<td class="risk"', '<div class="xl-r"').replace("</td>", "</div>")
        rows.append(
            f'<div class="xl{" swap" if pid in flag else ""}"><span class="xl-s">{slot}</span>{_ph_img(pid, "xl-f")}'
            f'<div class="xl-n"><b>{_pname(pid)}</b><i>{tm} &middot; {gameday.game_label(ctx["games"], tm)}</i></div>'
            f'<div class="xl-b"><i style="width:{100 * v / mx:.0f}%"></i></div>{risk}'
            f'<b class="xl-p">{v:.1f}</b></div>')
    return '<div class="kx xl-wrap">' + "".join(rows) + "</div>"


def _picker_html(compact: bool = False) -> str:
    me = _me()
    cards = "".join(
        f'<a class="tp{" on" if o == me else ""}" '
        f'href="{_href_with(me=o, p="home" if page == "pick" else None)}" target="_self">'
        f'<b>{m["name"]}</b><em>{m.get("team") or ""}</em></a>'
        for o, m in MANAGERS.items())
    blurb = ("It decides whose matchup and lineup lead Home and the This Week pages. "
             "Asked once, remembered on this device; switch any time from the masthead. "
             "Everything league-wide stays league-wide.")
    return (f'<div class="card picker"><div class="eyebrow">{"Make it yours" if compact else "This device"}</div>'
            f'<h3>Which team is yours?</h3><p>{blurb}</p><div class="tpgrid">{cards}</div></div>')


def render_team_picker() -> None:
    st.markdown(_picker_html(), unsafe_allow_html=True)


def _need_me(what: str):
    """The current owner, or render the picker and return None."""
    me = _me()
    if me is None:
        st.caption(f"{what} is about your team — pick it once and this device remembers.")
        st.markdown(_picker_html(compact=True), unsafe_allow_html=True)
    return me


def _render_home_my_week(me: str, cur: int) -> None:
    """Home's top: your live matchup, what to do, and your lineup."""
    ctx = get_week_ctx(cur)
    pair = next((ab for ab in _pairs(ctx, me) if ab[0]["owner"] == me), None)
    if pair:
        a, b = (_outlook(ctx, s) for s in pair)
        started = _week_started(ctx)
        done = gameday.week_complete(ctx["games"])
        aw = gameday.advice_week(cur, ctx["games"])
        adv = _advice(me, aw)
        rec = next((r for r in get_standings() if r["owner"] == me), None)
        lineup_cell = (("Week %d lineup" % aw,
                        (f'{len(adv["swaps"])} change{"s" if len(adv["swaps"]) != 1 else ""}'
                         + (f' + {len(adv["holes"])} hole' if adv["holes"] else "")),
                        f'worth +{adv["best_total"] - adv["set_total"]:.1f} pts',
                        "amber" if adv["swaps"] or adv["holes"] else "good") if adv else
                       ("Lineup", "&mdash;", "no game that week", ""))
        st.markdown(_hero_html(
            me, pair[1]["owner"], photo_a=_top_pid(ctx, pair[0]), photo_b=_top_pid(ctx, pair[1]),
            pill=f"Week {cur} &middot; {'final' if done else 'live' if started else 'preview'}",
            big_a=a["points"] if started else a["final"], big_b=b["points"] if started else b["final"],
            kicker="final" if done else "live" if started else "projected", wp=_wp(a, b),
            sub_a=f'you &middot; {a["left"]} still to play', sub_b=f'{b["left"]} still to play',
            cells=[("Projected final", f'{a["final"]:.0f}&ndash;{b["final"]:.0f}', "actual + what's left", "good"),
                   ("Still to play", str(a["left"]), f'theirs {b["left"]}', ""),
                   lineup_cell,
                   (("Record", _rec_at(me).replace("-", "&ndash;") or "&mdash;", "going into the week", "")
                    if _preview_week() else
                    ("Record", f'{rec["wins"]}&ndash;{rec["losses"]}' if rec else "&mdash;",
                     f'#{rec["rank"]} in the league' if rec else "", ""))]),
            unsafe_allow_html=True)
        left = sorted((g for g in ctx["games"].values() if g.get("state") == "pre" and g.get("home")),
                      key=gameday.kickoff_ts)
        if left and not done:
            nxt = left[0]
            st.markdown(f'<div class="lockline">Week {cur} &middot; next kickoff <b>{nxt["opp"]} @ '
                        f'{[t for t, g in ctx["games"].items() if g is nxt][0]}</b> '
                        f'{gameday.kickoff_label(nxt)} &middot; {len(left)} game{"s" if len(left) != 1 else ""} to go</div>',
                        unsafe_allow_html=True)
        else:
            st.markdown('<div class="lockline"></div>', unsafe_allow_html=True)
        todo = _todo_html(me, adv) if adv else ""
        # the lineup itself lives on Matchup only; Home links to it
        st.markdown(
            (f'<div class="eyebrow">What to do</div>{todo}' if todo else "") +
            '<a class="to-matchup" href="?p=inseason&g=week&t=matchup" target="_self">'
            'Your lineup, start/sit and injury risk on Matchup &rarr;</a>', unsafe_allow_html=True)


def _render_around_league(cur: int, me=None) -> None:
    ctx = get_week_ctx(cur)
    pairs = _pairs(ctx, me)
    if not pairs:
        return
    done = gameday.week_complete(ctx["games"])
    st.markdown(theme.section_head('Around the <span class="g">League</span>',
                                   f"week {cur} &middot; {'final' if done else f'all {len(pairs)} games'}"),
                unsafe_allow_html=True)
    rows = []
    for sa, sb in pairs:
        a, b = _outlook(ctx, sa), _outlook(ctx, sb)
        to_play = a["left"] + b["left"]
        rows.append(f'<tr>{_two_cell(sa["owner"], a["final"] > b["final"])}'
                    f'{_two_cell(sb["owner"], b["final"] > a["final"])}'
                    f'<td class="num">{a["points"]:.1f} &ndash; {b["points"]:.1f}</td>'
                    f'<td class="num mut">{f"{to_play} to play" if to_play else "final"}</td></tr>')
    st.markdown('<table class="dt">' + "".join(rows) + "</table>", unsafe_allow_html=True)


# ---------------------------------------------------------------- Game of the Week
# Ported from Kreeper (its app.py "Game of the Week" block). Every game this
# week, scored by how much it moves the league's playoff odds
# (kreeper/stakes.py). The biggest is the Game of the Week: a cover on Home and
# Live, the tale of the tape, and who it moves; Around the League becomes a
# stakes ladder with a meter and a rooting tip per row; Home adds your rooting
# card. Only while the regular season is on: in the playoffs nothing is left
# to swing, so none of it renders (Live shows plain matchup cards).
#
# `?preview_week=N` (any regular-season week) renders Home and Live as of
# week N going in, records replayed from the results before it. Read-only:
# it never decides anything else and a banner says it's on.

_NFL_CITY = {
    "ARI": "Arizona", "ATL": "Atlanta", "BAL": "Baltimore", "BUF": "Buffalo", "CAR": "Carolina",
    "CHI": "Chicago", "CIN": "Cincinnati", "CLE": "Cleveland", "DAL": "Dallas", "DEN": "Denver",
    "DET": "Detroit", "GB": "Green Bay", "HOU": "Houston", "IND": "Indianapolis", "JAX": "Jacksonville",
    "KC": "Kansas City", "LAC": "the Chargers", "LAR": "the Rams", "LV": "Las Vegas", "MIA": "Miami",
    "MIN": "Minnesota", "NE": "New England", "NO": "New Orleans", "NYG": "the Giants", "NYJ": "the Jets",
    "PHI": "Philadelphia", "PIT": "Pittsburgh", "SEA": "Seattle", "SF": "San Francisco",
    "TB": "Tampa Bay", "TEN": "Tennessee", "WAS": "Washington",
}


def _preview_week():
    """The regular-season week `?preview_week=` asks for, or None."""
    try:
        w = int(st.query_params.get("preview_week") or 0)
    except (TypeError, ValueError):
        return None
    return w if 1 <= w <= season.regular_season_weeks() else None


def _view_week() -> int:
    """The week Home and Live are about: the preview week, else Sleeper's."""
    return _preview_week() or season.current_week()


def _live_week() -> int:
    """The week Live and Matchup are about: the preview week, else the week
    being played now, playoff weeks included (_view_week stops at the last
    regular-season week; Home switches to the playoff page by then)."""
    return _preview_week() or season.live_week()


def _league_playoffs() -> bool:
    """True once the regular season is over and the bracket is being played
    (season.current_week() stays clamped to the last regular week then)."""
    if _preview_week():
        return False
    state = sleeper.get_nfl_state() or {}
    try:
        wk = int(state.get("week") or 0)
    except (TypeError, ValueError):
        wk = 0
    return str(state.get("season_type") or "") == "post" or wk > season.regular_season_weeks()


def _preview_banner() -> None:
    w = _preview_week()
    if w:
        st.info(f"👁️ Previewing **Week {w}** as it stood going in — "
                "remove `?preview_week=` from the URL to see the real one.")


@st.cache_data(ttl=3600, show_spinner=False)
def _records_at(week: int) -> dict:
    """{owner: "W-L"} from the results before `week`, median games included
    when the league plays them (the standings' own rule), for the preview."""
    try:
        recs = stakes.records_before(LEAGUE["sleeper_league_id"], week,
                                     median=season.plays_median(LEAGUE["sleeper_league_id"]))
    except Exception:  # noqa: BLE001
        return {}
    return {o: f'{r["wins"]}-{r["losses"]}' for o, r in recs.items()}


def _rec_at(owner: str) -> str:
    w = _preview_week()
    return _records_at(w).get(str(owner), "") if w else _rec_of(owner)


@st.cache_data(ttl=3600, show_spinner="Simulating the rest of the season…")
def get_stakes(week: int, replay: bool = False) -> dict:
    try:
        return stakes.week_stakes(LEAGUE["sleeper_league_id"], SEASON, week, n_sims=12000, replay=replay)
    except Exception:  # noqa: BLE001
        return {"games": []}


def _stakes_for(week: int) -> dict:
    """This week's stakes, or no games in the playoffs (nothing to swing)."""
    if _league_playoffs():
        return {"games": []}
    return get_stakes(week, replay=bool(_preview_week()))


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def get_h2h(a: str, b: str, week: int) -> dict:
    try:
        return stakes.h2h(LEAGUE["sleeper_league_id"], a, b, SEASON, week)
    except Exception:  # noqa: BLE001
        return {"a": 0, "b": 0, "games": []}


def _first(owner) -> str:
    return (config.manager_name(owner).split() or ["?"])[0]


def _tname(owner) -> str:
    """The Sleeper team name, or "" for someone who never named a team."""
    return (MANAGERS.get(str(owner)) or {}).get("team") or ""


def _gw_label(owner, rec: bool = True) -> str:
    """'<b>Manager</b><span>Team · 3-3</span>' — names first, team second."""
    r = _rec_at(owner) if rec else ""
    sub = " &middot; ".join(x for x in (_tname(owner), r) if x)
    return f'<b>{config.manager_name(owner)}</b><span>{sub}</span>'


def _gotw(sk: dict):
    """(game, all games) for this week, or (None, games) when there's nothing to rank."""
    games = sk.get("games") or []
    return (games[0], games) if games and games[0]["stakes"] > 0 else (None, games)


def _gotw_cover(ctx: dict, g: dict, games: list, me, cur: int) -> str:
    """The fight cover: both managers in halftone print from the outer edges
    (the ringed circle on a colour band when a print is missing), the score
    and both odds; the stakes in the middle."""
    a, b = g["a"], g["b"]
    sa, sb = ctx["sides"].get(a), ctx["sides"].get(b)
    oa, ob = (_outlook(ctx, sa), _outlook(ctx, sb)) if sa and sb else (None, None)
    started = _week_started(ctx)

    def side(o, cls, out):
        win, lose = (g["if_a"], g["if_b"]) if o == a else (g["if_b"], g["if_a"])
        rec = _rec_at(o)
        big = (f'{out["points"]:.1f}' if started else f'{out["final"]:.1f}') if out else _first(o)
        band = (f'<img class="gw-ph" src="{prints[o]}" alt="">' if prints
                else f'<div class="gw-band">{_mgr_face(o, "gw-cf")}</div>')
        txt = (f'<div class="gw-t"><span>{config.manager_name(o)}{" &middot; " + rec if rec else ""}</span>'
               f'<b>{big}</b><i>win &rarr; <em class="up">{win.get(o, 0)}%</em> &middot; '
               f'lose &rarr; <em class="dn">{lose.get(o, 0)}%</em> playoffs</i></div>')
        return (f'<div class="gw-s {cls}{" fight" if prints else ""}">'
                + (band + txt if cls == "l" else txt + band) + '</div>')
    # in print when both have one: gold for the viewer, purple for whoever
    # he's up against; gold for both when it isn't his game
    prints = {o: _face_uri(o, 200, "p" if me in (a, b) and o != me else "g") for o in (a, b)}
    prints = prints if all(prints.values()) else {}
    nxt = games[1] if len(games) > 1 else None
    sub = (f'next: {_first(nxt["a"])}&ndash;{_first(nxt["b"])} &middot; {nxt["stakes"]}'
           if nxt and nxt["stakes"] else "the week's only game that matters")
    kick = "final" if started and gameday.week_complete(ctx["games"]) else "live" if started else "projected"
    mid = (f'<div class="gw-m"><span class="gw-k">Stakes &middot; week {cur}</span><b>{g["stakes"]}</b>'
           f'<span class="gw-vs">VS</span><em>points of playoff odds on the line</em>'
           f'<span class="gw-sub">{kick} scores &middot; {sub}</span></div>')
    cover = f'<div class="kx gw{_intro("gw")}">{side(a, "l", oa)}{mid}{side(b, "r", ob)}</div>'

    # tiles: all-time, the score, the ripple, your rooting interest
    h = get_h2h(a, b, cur)
    if h["games"]:
        lead = a if h["a"] > h["b"] else b if h["b"] > h["a"] else None
        big = (f'{max(h["a"], h["b"])}&ndash;{min(h["a"], h["b"])} {_first(lead)}' if lead
               else f'Tied {h["a"]}&ndash;{h["b"]}')
        yr, wk, pa, pb = h["games"][0]
        t1 = ("All-time", big, f'last met {yr} wk {wk}: {_first(a if pa >= pb else b)} '
                              f'by {abs(pa - pb):.1f}', "")
    else:
        t1 = ("All-time", "First meeting", "no regular-season games on record", "")
    if oa:
        wp = _wp(oa, ob)
        fav, p = (a, wp) if wp >= 0.5 else (b, 1 - wp)
        if started:
            t2 = ("Final" if kick == "final" else "Live", f'{oa["points"]:.1f}&ndash;{ob["points"]:.1f}',
                  (f'{_first(a if oa["points"] >= ob["points"] else b)} by {abs(oa["points"] - ob["points"]):.1f}'
                   if kick == "final" else
                   f'{_first(fav)} {p * 100:.0f}% to win &middot; {oa["left"] + ob["left"]} still to play'), "")
        else:
            t2 = ("Projected", f'{oa["final"]:.0f}&ndash;{ob["final"]:.0f}',
                  f'{_first(fav)} by {abs(oa["final"] - ob["final"]):.0f} &middot; {p * 100:.0f}% to win', "")
    else:
        t2 = ("Projected", "&mdash;", "", "")
    others = [o for o in g["if_a"] if o not in (a, b)]
    rip = max(others, key=lambda o: abs(g["if_a"][o] - g["if_b"].get(o, 0)), default=None)
    if rip and abs(g["if_a"][rip] - g["if_b"].get(rip, 0)) >= 1:
        hi_with = a if g["if_a"][rip] > g["if_b"][rip] else b
        lo_v, hi_v = sorted((g["if_a"][rip], g["if_b"][rip]))
        t3 = ("The ripple", f'{_first(rip)} +{hi_v - lo_v}',
              f'{"an" if _first(hi_with)[:1].upper() in "AEIOU" else "a"} {_first(hi_with)} win lifts {_first(rip)} {lo_v}% &rarr; {hi_v}%', "")
    else:
        t3 = ("The ripple", "None", "nobody else's odds move", "")
    if me in (a, b):
        t4 = ("Your game", f'&plusmn;{abs(g["if_a"][me] - g["if_b"][me])}',
              f'{max(g["if_a"][me], g["if_b"][me])}% with a win, {min(g["if_a"][me], g["if_b"][me])}% with a loss', "amber")
    elif me and me in g["if_a"]:
        root = stakes.rooting([g], me).get((a, b))
        if root and root[1] >= 1:
            t4 = ("Your rooting", f'{_first(root[0])} +{root[1]}',
                  f"you're {max(g['if_a'][me], g['if_b'][me])}% if {_first(root[0])} wins, "
                  f"{min(g['if_a'][me], g['if_b'][me])}% if not", "amber")
        else:
            t4 = ("Your rooting", "Either way", "this one doesn't move your odds", "")
    else:
        t4 = ("Your rooting", "&mdash;", "pick your team to see who to root for", "")
    tiles = "".join(f'<div><span>{k}</span><b class="{c}">{v}</b><i>{s_}</i></div>' for k, v, s_, c in (t1, t2, t3, t4))
    return cover + f'<div class="kx xb-tiles gw-tiles">{tiles}</div>'


def _tape_html(ctx: dict, g: dict) -> str:
    """The marquee position battles: each side's best QB, RB, and top two WRs
    by projection (TE when a side has fewer than two WRs). Live points once a
    player's game is on, like the slot-by-slot rows."""
    a, b = g["a"], g["b"]
    sa, sb = ctx["sides"].get(a), ctx["sides"].get(b)
    if not sa or not sb:
        return ""
    pos_of, team_of = _pos_team_maps()
    proj = ctx["proj"]

    def by_pos(side):
        out = {}
        for p in side["starters"] or []:
            if p and p != "0":
                out.setdefault(pos_of.get(p, ""), []).append(p)
        return {k: sorted(v, key=lambda x: -proj.get(x, 0.0)) for k, v in out.items()}

    def val(side, pid):
        """(projected final, finished?) — the side outlook's rule per player:
        done = his points, mid-game = points + half his projection, not yet
        started = his projection."""
        a_, pj = side["actual"].get(pid, 0.0), proj.get(pid, 0.0)
        stt = gameday.status(ctx["games"], team_of.get(pid, ""))
        if stt in ("post", "bye"):
            return a_, True
        return (a_ + 0.5 * pj, False) if stt == "in" else (pj, False)
    pa, pb = by_pos(sa), by_pos(sb)
    want = [("QB", 0, "QB"), ("RB", 0, "RB1"), ("WR", 0, "WR1"), ("WR", 1, "WR2"), ("TE", 0, "TE")]
    rows = []
    for pos, i, lab in want:
        if len(rows) == 4:
            break
        if len(pa.get(pos, [])) > i and len(pb.get(pos, [])) > i:
            x, y = pa[pos][i], pb[pos][i]
            vx, lx = val(sa, x)
            vy, ly = val(sb, y)
            d = vx - vy
            w = min(100.0, abs(d) / 12 * 100)
            fill = f'<i style="width:{w:.0f}%"></i>'
            rows.append(
                f'<div class="gw-tp"><b class="gw-n">{_pname(x)}<span>{team_of.get(x, "")}</span></b>'
                f'<b class="gw-p{" w" if d > 0 else ""}{"" if lx else " pj"}">{vx:.1f}</b>'
                f'<div class="gw-e"><div class="gw-h l">{fill if d > 0 else ""}</div><span>{lab}</span>'
                f'<div class="gw-h r">{fill if d < 0 else ""}</div></div>'
                f'<b class="gw-p{" w" if d < 0 else ""}{"" if ly else " pj"}">{vy:.1f}</b>'
                f'<b class="gw-n r">{_pname(y)}<span>{team_of.get(y, "")}</span></b></div>')
    # the notes: a manager facing a player who shares his name, and NFL teams
    # both sides are leaning on
    notes = []
    for mgr, opp in ((a, sb), (b, sa)):
        mine = {w.lower(): w for w in config.manager_name(mgr).split() if len(w) > 2}
        for p in opp["starters"] or []:
            nm = _pname(p) if p and p != "0" else ""
            hit = next((mine[w.lower()] for w in nm.replace("'", " ").split() if w.lower() in mine), None)
            if hit:
                notes.append(f'<b>{hit} vs {hit}.</b> {config.manager_name(mgr)} is facing {nm}.')
                break

    def last(pid):
        parts = [w for w in _pname(pid).split() if w not in ("Jr.", "Sr.", "II", "III", "IV")]
        return parts[-1] if parts else _pname(pid)
    ta = {}
    for o, side in ((a, sa), (b, sb)):
        for p in side["starters"] or []:
            if p and p != "0" and team_of.get(p) and pos_of.get(p) in gameday.SKILL:
                ta.setdefault(team_of[p], {}).setdefault(o, []).append(last(p))
    shared = [t for t, m in ta.items() if len(m) == 2]
    if shared:
        t = shared[0]

        def names(xs):
            return " and ".join(xs) if len(xs) <= 2 else ", ".join(xs[:-1]) + " and " + xs[-1]
        notes.append(f'Both sides lean on {_NFL_CITY.get(t, t)}: {_first(a)} starts {names(ta[t][a])}, '
                     f'{_first(b)} starts {names(ta[t][b])}.')
    note = f'<div class="gw-note">{" ".join(notes)}</div>' if notes else ""
    head = (f'<div class="gw-th">{_mgr_face(a, "gw-f")}<div>{_gw_label(a)}</div>'
            f'<div class="r">{_gw_label(b)}</div>{_mgr_face(b, "gw-f")}</div>')
    key = '<div class="gw-key">projected finals &middot; <i>italic</i> = still playing or yet to play</div>'
    return f'<div class="kx gw-tape">{head}{"".join(rows)}{key}{note}</div>' if rows else ""


def _riding_html(g: dict) -> str:
    """Everyone this one game moves: where their playoff odds land under each result."""
    a, b = g["a"], g["b"]
    moved = sorted((o for o in g["if_a"] if abs(g["if_a"][o] - g["if_b"].get(o, 0)) >= 2),
                   key=lambda o: -abs(g["if_a"][o] - g["if_b"].get(o, 0)))
    if not moved:
        return ""
    rows = []
    for o in moved:
        x, y = g["if_a"][o], g["if_b"].get(o, 0)
        lo, hi = min(x, y), max(x, y)
        rows.append(f'<div class="gw-rd">{_mgr_face(o)}<b>{_first(o)}</b><div class="gw-tr">'
                    f'<i class="gw-band2" style="left:{lo}%;width:{hi - lo}%"></i>'
                    f'<i class="gw-dot a" style="left:{x}%"></i><i class="gw-dot b" style="left:{y}%"></i></div>'
                    f'<div class="gw-nums"><em class="a">{x}%</em> / <em class="b">{y}%</em></div></div>')
    big = moved[0]
    lose = min(g["if_a"][big], g["if_b"][big])
    win = max(g["if_a"][big], g["if_b"][big])
    return (f'<div class="kx gw-ride"><div class="gw-leg"><div><i class="gw-dot a"></i>if {_first(a)} wins</div>'
            f'<div><i class="gw-dot b"></i>if {_first(b)} wins</div><div class="dim">playoff odds, 0&ndash;100</div></div>'
            + "".join(rows) +
            f'<div class="gw-note">{_first(big)} has the most riding on it: {win}% with a win, {lose}% with a loss.</div></div>')


def _render_gotw(cur: int, me=None, full: bool = True, sk=None) -> None:
    """The Game of the Week section. `sk` is this week's stakes, fetched by
    the caller (Live passes it into its 30-second fragment so a refresh never
    runs the sim)."""
    g, games = _gotw(sk if sk is not None else _stakes_for(cur))
    if not g:
        return
    ctx = get_week_ctx(cur)
    st.markdown(theme.section_head('Game of the <span class="g">Week</span>',
                                   "picked by what's at stake &middot; the playoff sim, run both ways"),
                unsafe_allow_html=True)
    st.markdown(_gotw_cover(ctx, g, games, me, cur), unsafe_allow_html=True)
    tape = _tape_html(ctx, g)
    ride = _riding_html(g) if full else ""
    if tape and ride:
        st.markdown(f'<div class="wk-cols gw-cols"><div><div class="eyebrow">Tale of the tape</div>{tape}</div>'
                    f'<div><div class="eyebrow">What&rsquo;s riding on it</div>{ride}</div></div>', unsafe_allow_html=True)
    elif tape or ride:
        st.markdown(f'<div class="gw-cols"><div class="eyebrow">{"Tale of the tape" if tape else "What&rsquo;s riding on it"}</div>'
                    f'{tape or ride}</div>', unsafe_allow_html=True)


def _render_stakes_ladder(cur: int, me=None) -> None:
    """Around the League as a stakes ladder: every game this week, biggest
    stakes first, with the score, a meter for how much it moves the league's
    playoff odds, and who `me` should root for. Falls back to the plain
    Around the League table when there's nothing at stake."""
    games = _stakes_for(cur).get("games") or []
    ctx = get_week_ctx(cur)
    pairs = _pairs(ctx, me)
    if not games or not pairs:
        _render_around_league(cur, me)
        return
    done = gameday.week_complete(ctx["games"])
    by_pair = {frozenset((x["a"], x["b"])): x for x in games}
    top = max((x["stakes"] for x in games), default=0) or 1
    gotw = frozenset((games[0]["a"], games[0]["b"])) if games[0]["stakes"] else None
    roots = stakes.rooting(games, me)
    st.markdown(theme.section_head('Around the <span class="g">League</span>',
                                   f"week {cur} &middot; biggest stakes first" + (" &middot; final" if done else "")),
                unsafe_allow_html=True)
    pairs = sorted(pairs, key=lambda p: -(by_pair.get(frozenset((p[0]["owner"], p[1]["owner"]))) or {}).get("stakes", 0))
    rows = []
    for sa, sb in pairs:
        a, b = _outlook(ctx, sa), _outlook(ctx, sb)
        to_play = a["left"] + b["left"]
        key = frozenset((sa["owner"], sb["owner"]))
        gm = by_pair.get(key)
        hot = key == gotw

        def team(o, right=False, won=False):
            txt = (f'<div><b{" class=w" if won else ""}>{config.manager_name(o)}</b>'
                   f'<span>{" &middot; ".join(x for x in (_tname(o), _rec_at(o)) if x)}</span></div>')
            return f'<div class="gw-lt{" r" if right else ""}">' + (txt + _mgr_face(o) if right else _mgr_face(o) + txt) + '</div>'
        state = f"{to_play} to play" if to_play else "final"
        if gm:
            meter = (f'<div class="gw-meter"><i style="width:{100 * gm["stakes"] / top:.0f}%"></i></div>'
                     f'<div class="gw-ms">{gm["stakes"]} pts of odds at stake &middot; {state}'
                     + ('<em class="gw-tag" title="Game of the Week">GOTW</em>' if hot else "") + '</div>')
        else:
            meter = f'<div class="gw-ms">{state}</div>'
        r = roots.get((gm["a"], gm["b"])) if gm else "none"
        if gm and me in (sa["owner"], sb["owner"]):
            mine = abs(gm["if_a"].get(me, 0) - gm["if_b"].get(me, 0))
            root = (f'<div class="gw-root you">your game &middot; &plusmn;{mine}</div>' if mine
                    else '<div class="gw-root you">your game &middot; no swing</div>')
        elif r and r != "none" and r[1] >= 1:
            root = f'<div class="gw-root">root for <b>{_first(r[0])}</b> +{r[1]}</div>'
        elif r and r != "none":
            root = '<div class="gw-root no">doesn&rsquo;t move you</div>'
        else:
            root = '<div class="gw-root none"></div>'
        rows.append(
            f'<div class="gw-lr{" hot" if hot else ""}">{team(sa["owner"], won=done and a["points"] > b["points"])}'
            f'<div class="gw-mid"><div class="gw-sc"><b>{a["points"]:.1f}</b><i>&ndash;</i><b>{b["points"]:.1f}</b></div>'
            f'{meter}</div>'
            f'{team(sb["owner"], right=True, won=done and b["points"] > a["points"])}{root}</div>')
    st.markdown('<div class="kx gw-ladder">' + "".join(rows) + "</div>", unsafe_allow_html=True)
    if me:
        st.caption("Root for = which result helps your own playoff odds, and by how much "
                   "(the playoff sim run both ways, the weekly median game included).")


def _render_rooting_card(cur: int, me) -> None:
    """Every other game this week that moves YOUR playoff odds, as one strip:
    who to root for, what it's worth, and how that side's doing right now."""
    if not me:
        return
    games = _stakes_for(cur).get("games") or []
    roots = stakes.rooting(games, me)
    picks = [(g, roots[(g["a"], g["b"])]) for g in games
             if roots.get((g["a"], g["b"])) and roots[(g["a"], g["b"])][1] >= 1]
    if not picks:
        return
    ctx = get_week_ctx(cur)
    chips = []
    for g, (side, pts) in sorted(picks, key=lambda x: -x[1][1]):
        other = g["b"] if side == g["a"] else g["a"]
        sa, sb = ctx["sides"].get(side), ctx["sides"].get(other)
        status = ""
        if sa and sb:
            oa, ob = _outlook(ctx, sa), _outlook(ctx, sb)
            if gameday.week_complete(ctx["games"]):
                won = oa["points"] >= ob["points"]
                status = f'<em class="{"up" if won else "dn"}">{"came through" if won else "lost"}</em>'
            else:
                wp = _wp(oa, ob)
                status = f'<em class="{"up" if wp >= 0.5 else "dn"}">{wp * 100:.0f}% to win</em>'
        chips.append(f'<div class="rc-c">{_mgr_face(side)}<div><b>{_first(side)} <i>+{pts}</i></b>'
                     f'<div class="rc-s">over {_first(other)} &middot; {status}</div></div></div>')
    total = sum(p for _g, (_s, p) in picks)
    st.markdown(f'<div class="kx rc"><div class="rc-h"><div class="rc-k">Your rooting card &middot; week {cur}</div>'
                f'<b>+{total}</b><em>about that much on your playoff odds if they all go your way</em></div>'
                f'<div class="rc-row">{"".join(chips)}</div></div>', unsafe_allow_html=True)


def _review_week(cur: int) -> int:
    """The last finished week: this one once it's final, else the one before.
    A preview shows the week before the previewed one (as it stood going in)."""
    if _preview_week():
        return cur - 1
    try:
        return cur if season.week_is_final(LEAGUE["sleeper_league_id"], cur) else cur - 1
    except Exception:  # noqa: BLE001
        return cur - 1


@st.cache_data(ttl=3600, show_spinner=False)
def get_week_review(week: int) -> dict:
    """A finished week's story from its box scores: the blowout, the
    nail-biter, the upset (by Sleeper's pre-game projections), points left on
    every bench and the luckiest win."""
    if week < 1 or not season.week_is_final(LEAGUE["sleeper_league_id"], week):
        return {}
    ctx = get_week_ctx(week)
    pos_of, _tm = _pos_team_maps()
    pre = gameday.week_projections(SEASON, week) or {}
    pts, proj_tot, bench = {}, {}, {}
    for o, sd in ctx["sides"].items():
        st_ = [p for p in sd["starters"] if p and p != "0"]
        pts[o] = sum(sd["actual"].get(p, 0.0) for p in st_)
        proj_tot[o] = sum(float(pre.get(p, 0) or 0) for p in st_)
        best = gameday.optimal_lineup(sd["players"], ctx["slots"], sd["actual"], pos_of, prefer=st_)
        bench[o] = max(0.0, sum(sd["actual"].get(p, 0.0) for _s, p in best if p) - pts[o])
    games = []
    for sa, sb in _pairs(ctx):
        a, b = sa["owner"], sb["owner"]
        w, l_ = (a, b) if pts[a] >= pts[b] else (b, a)
        games.append({"w": w, "l": l_, "margin": pts[w] - pts[l_]})
    if not games:
        return {}
    star = max(((p, o, sd["actual"].get(p, 0.0)) for o, sd in ctx["sides"].items()
                for p in sd["starters"] if p and p != "0"), key=lambda x: x[2], default=None)
    upsets = [g for g in games if proj_tot[g["w"]] < proj_tot[g["l"]]]
    upset = max(upsets, key=lambda g: proj_tot[g["l"]] - proj_tot[g["w"]]) if upsets else None
    lucky = min(games, key=lambda g: pts[g["w"]])
    beaten_by = sum(1 for o in pts if pts[o] > pts[lucky["w"]])
    return {"week": week, "pts": pts, "bench": bench,
            "blowout": max(games, key=lambda g: g["margin"]),
            "close": min(games, key=lambda g: g["margin"]),
            "upset": upset, "upset_gap": proj_tot[upset["l"]] - proj_tot[upset["w"]] if upset else 0,
            "lucky": lucky, "lucky_beaten": beaten_by,
            "top": max(pts, key=pts.get), "star": star,
            "benchiest": max(bench, key=bench.get)}


def _render_week_review(week: int) -> None:
    r = get_week_review(week)
    if not r:
        return
    pts, bench = r["pts"], r["bench"]
    st.markdown(theme.section_head(f'Week {week} in <span class="g">Review</span>', "the final box scores"),
                unsafe_allow_html=True)
    b, c, lk = r["blowout"], r["close"], r["lucky"]
    tiles = [("Blowout", f'+{b["margin"]:.1f}', f'{_first(b["w"])} over {_first(b["l"])}, {pts[b["w"]]:.1f}', ""),
             ("Nail-biter", f'{c["margin"]:.1f}', f'{_first(c["w"])} over {_first(c["l"])}, '
                                                 f'{pts[c["w"]]:.1f}&ndash;{pts[c["l"]]:.1f}', "")]
    if r["upset"]:
        u = r["upset"]
        tiles.append(("Upset", _first(u["w"]),
                      f'over {_first(u["l"])}, projected {r["upset_gap"]:.1f} worse', "amber"))
    tiles.append(("Top score", f'{pts[r["top"]]:.1f}', config.manager_name(r["top"]), "good"))
    if r["star"]:
        pid, o, v = r["star"]
        tiles.append(("Player of the week", f'{v:.1f}', f'{_pname(pid)} &middot; {_first(o)}', ""))
    bo = r["benchiest"]
    tiles.append(("Left on the bench", f'{bench[bo]:.1f}',
                  f'{config.manager_name(bo)}&rsquo;s best lineup would have added it', "amber" if bench[bo] >= 10 else ""))
    tiles.append(("Luckiest win", _first(lk["w"]),
                  (f'{pts[lk["w"]]:.1f} and won; {r["lucky_beaten"]} team{"s" if r["lucky_beaten"] != 1 else ""} scored more'
                   if r["lucky_beaten"] else "the week's top score, no luck needed"), ""))
    # fill whole rows: 6 tiles = 3 across, 7-8 = 4 across with the last one widened
    cols = 3 if len(tiles) in (3, 6) else 4
    gap = (-len(tiles)) % cols
    wide = f' style="grid-column:span {gap + 1}"' if gap else ""
    html = "".join(f'<div{wide if i == len(tiles) - 1 else ""}>'
                   f'<span>{k}</span><b class="{cl}">{v}</b><i>{s_}</i></div>'
                   for i, (k, v, s_, cl) in enumerate(tiles))
    st.markdown(f'<div class="kx xb-tiles wr" style="--wr-cols:{cols}">{html}</div>', unsafe_allow_html=True)
    rows = sorted(bench.items(), key=lambda kv: -kv[1])
    st.markdown('<div class="kx wr-bench"><div class="eyebrow">Points left on the bench</div>'
                + "".join(f'<div class="wr-b">{_mgr_face(o)}<b>{_first(o)}</b>'
                          f'<div class="wr-bar"><i style="width:{100 * v / max(1.0, rows[0][1]):.0f}%"></i></div>'
                          f'<em>{v:.1f}</em></div>' for o, v in rows) + '</div>', unsafe_allow_html=True)


def _faceoff_html(ctx: dict, sa: dict, sb: dict) -> str:
    pos_of, team_of = _pos_team_maps()

    def cell(side, pid, right=False):
        if not pid or pid == "0":
            return f'<div class="fo{" r" if right else ""}"><div class="fn"><b>Empty</b><em>&mdash;</em></div><div class="fp">0.0</div></div>'
        tm = team_of.get(pid, "")
        s = gameday.status(ctx["games"], tm)
        val = (f'{side["actual"].get(pid, 0.0):.1f}' if s in ("post", "in", "bye")
               else f'<span class="proj">{ctx["proj"].get(pid, 0.0):.1f}</span>')
        cls = {"pre": "live", "in": "inplay"}.get(s, "")
        return (f'<div class="fo {"r" if right else ""} {cls}"><div class="fn"><b>{_pname(pid)}</b>'
                f'<em>{pos_of.get(pid, "")} &middot; <span class="gl">{gameday.game_label(ctx["games"], tm)}</span>'
                f'<span class="gs">{gameday.game_label(ctx["games"], tm, short=True)}</span></em></div>'
                f'<div class="fp">{val}</div></div>')

    rows = []
    for slot, pa, pb in zip(ctx["slots"], sa["starters"], sb["starters"]):
        done = all(gameday.status(ctx["games"], team_of.get(p, "")) in ("post", "bye") for p in (pa, pb))
        d = sa["actual"].get(pa, 0.0) - sb["actual"].get(pb, 0.0) if done else None
        mid = _slot_chip(pos_of.get(pa) or pos_of.get(pb, ""), slot) + (
            f'<i class="{"pos" if d > 0 else "neg" if d < 0 else ""}">{d:+.1f}</i>' if d is not None else "<i>&middot;</i>")
        rows.append(f'<div class="forow">{cell(sa, pa)}<div class="fm">{mid}</div>{cell(sb, pb, True)}</div>')
    return "".join(rows)


def _h2h_html(ctx: dict, sa: dict, sb: dict) -> str:
    """Slot by slot as head-to-head rows: points (actual once his game has
    started, projection before) and an edge bar that fills toward the winner."""
    pos_of, team_of = _pos_team_maps()

    def val(side, pid):
        if not pid or pid == "0":
            return 0.0, False
        stt = gameday.status(ctx["games"], team_of.get(pid, ""))
        if stt in ("in", "post"):
            return side["actual"].get(pid, 0.0), True
        return ctx["proj"].get(pid, 0.0), False
    rows = []
    for slot, pa, pb in zip(ctx["slots"], sa["starters"], sb["starters"]):
        va, la = val(sa, pa)
        vb, lb = val(sb, pb)
        d = va - vb
        w = min(100.0, abs(d) / 20 * 100)
        fill = f'<i style="width:{w:.0f}%"></i>'
        na = _pname(pa) if pa and pa != "0" else "Empty"
        nb = _pname(pb) if pb and pb != "0" else "Empty"
        rows.append(
            f'<div class="khs"><span class="xl-s">{slot}</span><b class="hn">{na}</b>'
            f'<b class="hp{" win" if d > 0 else ""}{"" if la else " pj"}">{va:.1f}</b>'
            f'<div class="he"><div class="hh l">{fill if d > 0 else ""}</div><span>{d:+.1f}</span>'
            f'<div class="hh r">{fill if d < 0 else ""}</div></div>'
            f'<b class="hp{" win" if d < 0 else ""}{"" if lb else " pj"}{" zero" if vb == 0 else ""}">{vb:.1f}</b>'
            f'<b class="hn r">{nb}</b></div>')
    return "".join(rows)


def render_live() -> None:
    st.markdown(theme.section_head('<span class="g">Live</span>', "every Kreeper matchup", page=True),
                unsafe_allow_html=True)
    cur = _live_week()
    if not cur:
        st.info("🏈 Live scores show up here once the season kicks off.")
        return
    _preview_banner()
    me = _me()
    # the stakes sim runs here, outside the 30-second fragment (cached an hour)
    sk = _stakes_for(cur)
    auto = st.toggle("Auto-refresh while a game is on", value=True, key="live_auto")
    every = 30 if (auto and get_week_ctx(cur)["live"]) else None

    @st.fragment(run_every=every)
    def _body():
        ctx = get_week_ctx(cur)
        from zoneinfo import ZoneInfo
        now = dt.datetime.now(ZoneInfo("America/New_York"))
        st.caption(f"Updated {now:%-I:%M:%S %p} ET · "
                   + ("refreshes every 30s while a game is on" if every
                      else "no game on right now — reload to update" if auto else "auto-refresh off"))
        homes = sorted(((t, g) for t, g in ctx["games"].items() if g.get("home")),
                       key=lambda tg: ({"in": 0, "pre": 1, "post": 2}.get(tg[1]["state"], 3),
                                       gameday.kickoff_ts(tg[1])))
        tiles = "".join(
            f'<div class="gm {g["state"]}"><span>{g["opp"]}</span><b>{"" if g["state"] == "pre" else int(g["opp_score"])}</b>'
            f'<span>{t}</span><b>{"" if g["state"] == "pre" else int(g["score"])}</b>'
            f'<em>{gameday.game_label(ctx["games"], t, short=True)}</em></div>' for t, g in homes)
        if tiles:
            st.markdown(f'<div class="eyebrow">The slate &middot; week {cur}</div><div class="strip">{tiles}</div>',
                        unsafe_allow_html=True)
        _render_gotw(cur, me, full=False, sk=sk)
        pairs = _pairs(ctx, me)
        st.markdown(theme.section_head("Every <span class=\"g\">Matchup</span>",
                                       "yours first" if me else ""), unsafe_allow_html=True)
        labels = ctx.get("labels") or {}
        if me and ctx.get("three") and me in ctx["three"]:
            pass  # his game is the three-way, listed below
        elif me and labels and not any(me in (sa["owner"], sb["owner"]) for sa, sb in pairs):
            st.caption(f"No game for {config.manager_name(me)} in Week {cur}.")
        if any("leg" in v for v in labels.values()):
            st.caption("Playoff rounds are two-week totals: each card is this week's leg. "
                       "Home has the round totals and the bracket.")
        cards = []
        for i, (sa, sb) in enumerate(pairs):
            a, b = _outlook(ctx, sa), _outlook(ctx, sb)
            wp = _wp(a, b)
            mine = me is not None and sa["owner"] == me
            tag = labels.get(frozenset((sa["owner"], sb["owner"])))
            if tag:
                cards.append(f'<div class="eyebrow pad">{tag}</div>')

            def half(side, o, cls):
                r = _rec_of(side["owner"])
                img = (_mgr_face(side["owner"], "mm-mf") if _face_uri(side["owner"], 52)
                       else _ph_img(_top_pid(ctx, side), "mm-f"))
                last = st.session_state.setdefault("_flaps", {})
                old = last.get((cur, side["owner"]))
                last[(cur, side["owner"])] = o["points"]
                gain = (f'<em class="fl-d">+{o["points"] - old:.1f}</em>'
                        if isinstance(old, (int, float)) and o["points"] - old >= 0.05 else "")
                txt = (f'<div><span>{_team_of(side["owner"])}{" <em class=mrec>&middot; " + r + "</em>" if r else ""}</span>'
                       f'<b class="flb">{_flap(o["points"], old)}{gain}</b><i>proj {o["final"]:.0f} &middot; {o["left"]} to play</i></div>')
                return f'<div class="mm-s {cls}">' + (img + txt if cls == "a" else txt + img) + '</div>'
            cards.append(
                f'<div class="mm{" me" if mine else ""}">{half(sa, a, "a")}'
                f'<div class="mm-m"><b>{wp * 100:.0f}<sup>%</sup></b><div class="mm-bar"><i style="width:{wp * 100:.0f}%"></i></div></div>'
                f'{half(sb, b, "b")}</div>'
                + (f'<div class="eyebrow pad">Your matchup &middot; slot by slot</div>{_h2h_html(ctx, sa, sb)}' if mine else ""))
        st.markdown('<div class="kx">' + "".join(cards) + '</div>', unsafe_allow_html=True)
        if ctx.get("three"):
            pts = sorted(((o, _outlook(ctx, ctx["sides"].get(o) or ctx["loose"][o]))
                          for o in ctx["three"]), key=lambda t: -t[1]["points"])
            st.markdown(theme.section_head("Chase <span class=\"g\">three-way</span>",
                                           "own score each &middot; top two go on"), unsafe_allow_html=True)
            st.markdown('<div class="kx">' + "".join(
                f'<div class="sr{" me" if o == me else ""}"><span class="sr-n">{i}</span>'
                f'<div class="sr-t"><b>{config.manager_name(o)}</b>'
                f'<span>proj {ot["final"]:.0f} &middot; {ot["left"]} to play</span></div>'
                f'<span class="sr-k">{ot["points"]:.1f}</span></div>'
                for i, (o, ot) in enumerate(pts, 1)) + '</div>', unsafe_allow_html=True)
        if not me:
            st.caption("Pick your team (masthead, top right) to see your matchup slot by slot.")

    _body()
    # last finished week, outside the refresh (its numbers are final)
    _render_week_review(_review_week(cur))


def render_matchup() -> None:
    st.markdown(theme.section_head('<span class="g">Matchup</span>', "your next game &middot; start / sit", page=True),
                unsafe_allow_html=True)
    me = _need_me("Matchup")
    cur = season.live_week()
    if me is None:
        return
    if not cur:
        st.info("🏈 Matchups show up here once the season kicks off.")
        return
    aw = gameday.advice_week(cur, get_week_ctx(cur)["games"])
    if aw > cur and aw > season.last_week():
        aw = cur  # the season's last week: there is no next week to set
    adv = _advice(me, aw)
    ctx = get_week_ctx(aw)
    pair = next((ab for ab in _pairs(ctx, me) if ab[0]["owner"] == me), None)
    if not adv or not pair:
        st.info(f"No matchup for you in Week {aw}.")
        return
    sa, sb = pair
    a, b = _outlook(ctx, sa), _outlook(ctx, sb)
    best = [p for _, p in adv["best"] if p]
    fixed = _outlook(ctx, sa, starters=best)
    pre = sorted((g for g in ctx["games"].values() if g.get("state") == "pre"), key=gameday.kickoff_ts)
    started = _week_started(ctx)
    st.markdown(_hero_html(
        me, sb["owner"], photo_a=_top_pid(ctx, sa), photo_b=_top_pid(ctx, sb), pill=f"Week {aw} &middot; {'live' if started else 'preview'}",
        big_a=a["final"], big_b=b["final"], kicker="projected final", wp=_wp(a, b),
        sub_a="you &middot; lineup as set", sub_b="their lineup as set",
        cells=[("Lineup", f'{len(adv["swaps"])} change{"s" if len(adv["swaps"]) != 1 else ""}'
                + (f' + {len(adv["holes"])} hole' if adv["holes"] else ""),
                f'worth +{adv["best_total"] - adv["set_total"]:.1f} pts'
                + (f' &middot; no {", ".join(adv["holes"])}' if adv["holes"] else ""),
                "amber" if adv["swaps"] or adv["holes"] else "good"),
               ("On bye", str(len(adv["byes"])), "of your skill players", "bad" if adv["byes"] else ""),
               ("Next lock", gameday.kickoff_label(pre[0]) if pre else "&mdash;",
                "first game still to kick off" if pre else "every game has started", ""),
               ("Win prob if fixed", f"{_wp(fixed, b) * 100:.0f}%",
                f"from {_wp(a, b) * 100:.0f}% as it stands", "good")]),
        unsafe_allow_html=True)
    pos_of, team_of = _pos_team_maps()
    flag_out = {o for _, o, _g in adv["swaps"]}
    flag_in = {i for i, _o, _g in adv["swaps"]}
    bench = sorted((p for p in sa["players"] if p not in sa["starters"] and pos_of.get(p) in gameday.LINEUP_POS),
                   key=lambda p: -ctx["proj"].get(p, 0.0))
    brows = "".join(
        f'<tr class="{"swap" if p in flag_in else ""}"><td class="two"><b>{_pname(p)}<span class="pos">{pos_of.get(p, "")}</span></b>'
        f'<span>{team_of.get(p, "")}</span></td>'
        f'<td class="num mut">{gameday.game_label(ctx["games"], team_of.get(p, ""), short=True)}</td>'
        f'{_risk_td(ctx, p)}<td class="num">{ctx["proj"].get(p, 0.0):.1f}</td>'
        f'<td>{_START_CHIP if p in flag_in else ""}</td></tr>'
        for p in bench)
    st.markdown(
        f'<div class="lockline"></div><div class="wk-cols">'
        f'<div><div class="eyebrow">What to do &middot; Week {aw}</div>{_todo_html(me, adv)}'
        f'<div class="eyebrow pad">Your bench</div><table class="dt">{brows}</table></div>'
        f'<div><div class="eyebrow">Your lineup as set on Sleeper</div>'
        f'{_lineup_rows(ctx, sa, flag=flag_out, show_actual=started)}</div></div>',
        unsafe_allow_html=True)
    with st.expander(f"{_team_of(sb['owner'])}'s lineup as set"):
        st.markdown(_lineup_rows(ctx, sb, show_actual=started), unsafe_allow_html=True)
    st.caption(f'As set: {adv["set_total"]:.1f} projected; best available {adv["best_total"]:.1f}. '
               "Projections from Sleeper; a player on bye projects 0. Players whose game has started "
               "stay where they are. " + _RISK_NOTE + " Win probability treats each lineup's total as a range, wider "
               "for riskier positions — the Draft Room's model.")


# ------------------------------------------------------------- keeper outlook
# The Draft Room's Keepers screen on Kreeper's own engine: if the season ended
# today, what would each player on your roster cost to keep next year, how
# does that price climb, and which five would you keep. One price per player
# can't be checked; the whole ladder with the rule beside it can.
@st.cache_resource(ttl=600, show_spinner=False)
def _history_through_this_season():
    """H plus THIS season's submitted keepers in the ledger. H only loads
    seasons before this one (that's all the current keeper deadline needs),
    and Sleeper has no keeper flags on our offline-entered draft, so without
    this next year's prices would treat every 2026 keeper as merely drafted."""
    import dataclasses
    kept, rook = set(H.kept_set), set(H.rookie_kept_set)
    for picks in storage.load(SEASON).values():
        for x in picks:
            if x.get("player_id"):
                kept.add((str(x["player_id"]), SEASON))
                if x.get("is_rookie_keeper"):
                    rook.add((str(x["player_id"]), SEASON))
    return dataclasses.replace(H, kept_set=kept, rookie_kept_set=rook)


def _keeper_outlook_rows(owner: str, market: bool = False) -> list:
    """Every rostered skill player priced for NEXT season under B&B's rules:
    year 1 = the round he came from (ADP may make it cheaper —
    allow_adp_discount), year 2 = up `year2_bump_rounds` (or ADP if cheaper),
    year 3 = ADP; rookie keepers take the last rounds with no clock; a rookie
    moved to a regular slot costs his ORIGINAL rookie draft round
    (rookie_conversion_cost: original_round) and starts the clock; an
    undrafted add keeps at the last round. Pick ownership isn't enforced in
    this league, so a cost never blocks on a traded-away pick.

    With `market`, the price the player CARRIES in a trade instead: the round
    and clock follow him, and a rookie keeper converts to a regular at his
    original rookie draft round (rookie status doesn't travel) — no five
    picked, no last-round step-down."""
    nxt = SEASON + 1
    hist = _history_through_this_season()
    rules = config.rules()
    bump = int(rules.get("year2_bump_rounds", 3))
    owned = (get_owned_for(nxt).get(owner) or {}) if ENFORCE_OWNED else None
    rows = []
    for pid in CANDS.get(owner, []):
        pid = str(pid)
        pm = H.player_meta(pid)
        if pm.position not in gameday.SKILL:
            continue
        # next season's price: the projected 2027 ADP (kreeper/nextyear.py),
        # this season's consensus only for anyone FantasyCalc doesn't price
        rank = (nextyear.rank(pid, NT, nextyear.ppr_for(LEAGUE.get("scoring", "ppr")))
                or adp_rank_for(pm.name, pm.position))
        adp_rd = engine.adp_rank_to_round(rank, NT) if rank else None
        prof = hist.keeper_profile(owner, pid, nxt)
        r = {"_pid": pid, "name": pm.name, "Pos": pm.position, "adp": rank, "adp_rd": adp_rd,
             "nfl": (H.players.get(pid) or {}).get("team") or "", "Rookie": False,
             "cost": None, "ladder": [], "how": "", "blocked": ""}
        if market and rookie_keeper_eligible(owner, pid, season=nxt, hist=hist):
            anchor = rookie_draft_round(pid)
            if anchor and ROOKIE_CONV_MODE == "original_round":
                conv = engine.compute({**prof, "next_keep_year": 1, "consecutive_keeper_years": 0,
                                       "acquired_via": "draft", "original_round": anchor}, adp_rank=rank)
                c = conv.recommended_round or anchor
                r.update(Rookie=True, cost=c,
                         how=(f"Rookie keeper &middot; a trade makes him a regular at his rookie round, R{anchor}"
                              + (f" &middot; ADP makes it R{c}" if c != anchor else "")))
            else:
                r.update(Rookie=True, cost=DRAFT_ROUNDS, last=True,
                         how="Rookie keeper &middot; converts to a regular at a last-round pick on a trade")
        elif rookie_keeper_eligible(owner, pid, season=nxt, hist=hist):
            r.update(Rookie=True, cost=DRAFT_ROUNDS, last=True,
                     ladder=[(str(nxt), f"R{DRAFT_ROUNDS}"), ("then", "no clock")],
                     how="Rookie keeper &middot; your last rounds, no 3-year clock")
            # if he misses a rookie slot he can still be kept as a regular, at
            # his original rookie draft round
            anchor = rookie_draft_round(pid)
            if anchor and ROOKIE_CONV_MODE == "original_round":
                conv = engine.compute({**prof, "next_keep_year": 1, "consecutive_keeper_years": 0,
                                       "acquired_via": "draft", "original_round": anchor}, adp_rank=rank)
                r["conv_cost"] = conv.recommended_round or anchor
        else:
            from_rookie = (_rookie_ledger_holds(owner, pid, nxt, hist)
                           and not ever_regular_keeper(pid, hist))
            if from_rookie and ROOKIE_CONV_MODE == "original_round" and rookie_draft_round(pid):
                anchor = rookie_draft_round(pid)
                kc = engine.compute({**prof, "next_keep_year": 1, "consecutive_keeper_years": 0,
                                     "acquired_via": "draft", "original_round": anchor}, adp_rank=rank)
                k, base = 1, kc.recommended_round or anchor
                r["how"] = f"Rookie keeper &rarr; regular &middot; his rookie draft round, R{anchor}"
            else:
                kc = engine.compute(prof, adp_rank=rank)
                if not kc.eligible:
                    r["blocked"] = f"kept {rules.get('max_keep_years', 3)} years &middot; ages out"
                    k = base = None
                else:
                    k = kc.keep_year
                    via, orig = prof.get("acquired_via"), prof.get("original_round")
                    if k == 1 and not (via in ("draft", "trade") and orig):
                        base, r["how"], r["last"] = DRAFT_ROUNDS, f"Undrafted in {SEASON} &middot; keeps at your last round", True
                    else:
                        base = kc.recommended_round
                        if k == 1 and via == "trade":
                            r["how"] = (f'From {config.manager_name(prof.get("prev_owner") or "").split()[0]} '
                                        f"&middot; inherits his R{orig}")
                        elif k == 1:
                            r["how"] = f"Drafted R{orig} in {SEASON}"
                        elif k == 2:
                            r["how"] = f"Kept in {SEASON} &middot; year 2 moves up {bump} rounds, or ADP if cheaper"
                        else:
                            r["how"] = "Year 3 &middot; costs his ADP round"
            if k is not None:
                cost = (engine.adjust_to_owned(base, owned, DRAFT_ROUNDS)
                        if (base and owned is not None and not market) else base)
                if base and cost is None:
                    r["blocked"] = f"needs a {nxt} pick in R{base} or earlier &middot; you don't own one"
                elif base is None:
                    r["blocked"] = "no ADP yet to price year 3"
                else:
                    r["cost"] = cost
                    # allow_adp_discount: say so when ADP made him cheaper than
                    # the round he came from, or "Drafted R7" next to an R12
                    # cost reads like a bug
                    orig = prof.get("original_round")
                    if k == 1 and orig and cost > orig and not r.get("last"):
                        r["how"] += f" &middot; ADP makes it R{cost}"
                    if k == 1:
                        r["ladder"] = [(str(nxt), f"R{cost}"), (str(nxt + 1), f"R{max(1, base - bump)}"),
                                       (str(nxt + 2), "ADP")]
                    elif k == 2:
                        r["ladder"] = [(str(nxt), f"R{cost}"), (str(nxt + 1), "ADP"), ("", "done")]
                    else:
                        r["ladder"] = [(str(nxt), f"R{cost} &middot; ADP"), ("", "done")]
        r["Value"] = keeper_value(rank, r["cost"]) if r["cost"] else None
        rows.append(r)
    if market:
        return rows

    # Pick the five: rookie slots first from rookie-eligible players; a rookie
    # who misses a rookie slot competes for a regular slot at his conversion
    # price (his original rookie round here), not cut behind a worse veteran.
    from collections import Counter
    caps, pc = position_keeper_caps(), Counter()

    def fits(x):
        lim = caps.get(x["Pos"])
        return lim is None or pc[x["Pos"]] < lim

    cands = [x for x in rows if x["Value"] is not None]
    rook_pick, reg_pick = [], []
    for x in sorted((c for c in cands if c["Rookie"]), key=lambda c: -c["Value"]):
        if len(rook_pick) < MAX_ROOKIE and fits(x):
            rook_pick.append(x)
            pc[x["Pos"]] += 1
    for x in rows:
        if x["Rookie"] and x not in rook_pick and x.get("conv_cost"):
            c = x["conv_cost"]
            x.update(Rookie=False, converted=True, last=False, cost=c, Value=keeper_value(x["adp"], c),
                     ladder=[(str(nxt), f"R{c}"), (str(nxt + 1), f"R{max(1, c - bump)}"), (str(nxt + 2), "ADP")],
                     how=f"Rookie keeper &rarr; regular &middot; his rookie draft round, R{c}")
    cands = [x for x in rows if x["Value"] is not None]
    for x in sorted((c for c in cands if c not in rook_pick and not c["Rookie"]), key=lambda c: -c["Value"]):
        if len(reg_pick) < MAX_REG and fits(x):
            reg_pick.append(x)
            pc[x["Pos"]] += 1
    # Last-round keepers (rookie slots, undrafted adds) step down from the
    # last round: R16, R15, ...
    rnd = DRAFT_ROUNDS
    for x in rook_pick + reg_pick:
        if x.get("last"):
            x["cost"] = rnd
            x["Value"] = keeper_value(x["adp"], rnd) if x["adp"] else x["Value"]
            x["ladder"] = ([(str(nxt), f"R{rnd}"), ("then", "no clock")] if x["Rookie"] else
                           [(str(nxt), f"R{rnd}"), (str(nxt + 1), f"R{max(1, rnd - bump)}"), (str(nxt + 2), "ADP")])
            rnd -= 1
    keep_ids = [x["_pid"] for x in rook_pick + reg_pick]
    for x in rows:
        x["verdict"] = "keep" if x["_pid"] in keep_ids else "blocked" if x["blocked"] else "cut"
        x["slot"] = "rookie" if x in rook_pick else "regular"
    cuts = sorted((x for x in rows if x["verdict"] == "cut" and x["Value"] is not None),
                  key=lambda x: -x["Value"])
    if cuts:
        cuts[0]["verdict"] = "next"
    order = {"keep": 0, "next": 1, "cut": 2, "blocked": 3}
    rows.sort(key=lambda x: (order[x["verdict"]], keep_ids.index(x["_pid"]) if x["_pid"] in keep_ids else 0,
                             -(x["Value"] if x["Value"] is not None else -99)))
    return rows


def _headshot(pid: str) -> str:
    return (f'<img class="kh-img" src="https://sleepercdn.com/content/nfl/players/thumb/{pid}.jpg" '
            f'onerror="this.style.visibility=\'hidden\'" alt="">')


def _keeper_tray_html(rows: list) -> str:
    keeps = [r for r in rows if r["verdict"] == "keep"]
    reg = [r for r in keeps if r["slot"] == "regular"]
    rook = [r for r in keeps if r["slot"] == "rookie"]
    slots = [(f"Keeper {i + 1}", reg[i] if i < len(reg) else None) for i in range(MAX_REG)] + \
            [(f"Rookie {i + 1}", rook[i] if i < len(rook) else None) for i in range(MAX_ROOKIE)]
    cells = []
    for lab, r in slots:
        if r is None:
            cells.append(f'<div class="kt empty"><i>{lab}</i><b>open</b><span>nobody worth it</span></div>')
            continue
        v = r["Value"]
        cells.append(f'<div class="kt"><i>{lab}</i>{_headshot(r["_pid"])}<b>{r["name"]}</b>'
                     f'<span>R{r["cost"]} &middot; <em class="{"good" if (v or 0) > 0 else "bad" if (v or 0) < 0 else ""}">'
                     f'{v:+d}</em></span></div>')
    return f'<div class="ktray">{"".join(cells)}</div>'


_VERDICT = {"keep": ("keep", "good"), "next": ("first out", "amber"), "cut": ("cut", ""),
            "blocked": ("blocked", "bad")}


def _keeper_card_html(r: dict) -> str:
    lab, tone = _VERDICT[r["verdict"]]
    steps = "".join(
        f'<span class="ks{" now" if i == 0 else ""}"><i>{yr}</i><b>{price}</b></span>'
        + ('<span class="ka">&rarr;</span>' if i < len(r["ladder"]) - 1 else "")
        for i, (yr, price) in enumerate(r["ladder"]))
    if r["blocked"]:
        steps = f'<span class="kb">{r["blocked"]}</span>'
    v = r["Value"]
    val = (f'<div class="kv {"good" if v > 0 else "bad" if v < 0 else ""}"><b>{v:+d}</b><i>value</i></div>'
           if v is not None else
           f'<div class="kv"><b>&mdash;</b><i>{"blocked" if r["blocked"] else "no ADP"}</i></div>')
    adp = f'{SEASON + 1} ADP R{r["adp_rd"]} (#{int(r["adp"])})' if r["adp"] else "no ADP"
    return (f'<div class="kcard2 {r["verdict"]}">{_headshot(r["_pid"])}<div class="kc-main">'
            f'<div class="kc-top"><b>{r["name"]}</b><span class="pos">{r["Pos"]} &middot; {r["nfl"] or "FA"}</span>'
            f'<span class="chip {tone}">{lab}</span></div>'
            f'<div class="kladder">{steps}</div>'
            f'<div class="kc-how">{r["how"] or "&nbsp;"} &middot; {adp}</div></div>{val}</div>')


def render_keeper_outlook() -> None:
    nxt = SEASON + 1
    st.markdown(theme.section_head(f'{nxt} <span class="g">Keepers</span>', "if the season ended today",
                                   page=True), unsafe_allow_html=True)
    me = _need_me("Keepers")
    if me is None:
        return
    rows = _keeper_outlook_rows(me)
    if not rows:
        st.info("No skill players on your roster to price.")
        return
    keeps = [r for r in rows if r["verdict"] == "keep"]
    blocked = [r for r in rows if r["verdict"] == "blocked"]
    best = max(keeps, key=lambda r: r["Value"] or -99) if keeps else None
    bump = int(config.rules().get("year2_bump_rounds", 3))
    cells = [("Keeper slots", str(MAX_REG + MAX_ROOKIE), f"{MAX_REG} regular + {MAX_ROOKIE} rookie", ""),
             ("Best value", best["name"].split()[-1] if best else "&mdash;",
              f'{best["Value"]:+d} value' if best else "", "good"),
             ("Blocked", str(len(blocked)), blocked[0]["name"] if blocked else "nobody aged out",
              "bad" if blocked else ""),
             ("Escalation", f"&minus;{bump} rds", f'year 2 &middot; year {config.rules().get("max_keep_years", 3)} is ADP', "")]
    _late = [r for r in keeps if (r.get("cost") or 0) >= DRAFT_ROUNDS - 2]
    if _late:
        _num, _line = str(len(_late)), (f"of your {len(keeps)} would cost a round-{DRAFT_ROUNDS - 2}-or-later pick — "
                                        f'<b>{_late[0]["name"]}</b> at R{_late[0]["cost"]}')
    elif best:
        _num, _line = f'{best["Value"]:+d}', f'keeper value — <b>{best["name"]}</b> is your best keep'
    else:
        _num, _line = "0", "keepers worth their price yet"
    st.markdown(_bh("ink", f"{nxt} keepers · if the season ended today", _num, _line,
                    grid=[(k, v, s_) for k, v, s_, _c in cells]), unsafe_allow_html=True)
    st.markdown(f'<div class="eyebrow pad">The five it would keep</div>{_keeper_tray_html(rows)}',
                unsafe_allow_html=True)

    notes = []
    for b in blocked[:1]:
        notes.append(("&#8856;", f'{b["name"]} can\'t be kept in {nxt}',
                      f'{b["blocked"].replace("&middot;", "—")}. From here he\'s a rental, so his trade value only falls.',
                      "bad"))
    cheap = [r for r in keeps if (r["Value"] or 0) >= 25]
    if cheap:
        notes.append(("&#9678;", ", ".join(r["name"] for r in cheap[:3]),
                      "Cost a late pick and are worth an early one — build trades around them, don't sell them.",
                      "good"))
    nxt_out = next((r for r in rows if r["verdict"] == "next"), None)
    if nxt_out:
        notes.append(("!", f'{nxt_out["name"]} is the first one out',
                      f'{nxt_out["Value"]:+d} value. If a keeper above gets hurt or traded, he\'s the replacement.',
                      ""))
    notes.append(("$", f"A waiver add keeps at R{DRAFT_ROUNDS}",
                  "So a mid-season breakout is the cheapest keeper there is. Every claim competes with the list below.",
                  "good"))
    st.markdown('<div class="eyebrow pad">What this changes now</div>' + "".join(
        f'<div class="todo {c}"><span class="ic">{ic}</span><div><b>{t}</b><span>{s}</span></div></div>'
        for ic, t, s, c in notes), unsafe_allow_html=True)

    st.markdown(theme.section_head("Your roster, <span class=\"g\">priced year by year</span>"),
                unsafe_allow_html=True)
    st.markdown('<div class="kgrid">' + "".join(_keeper_card_html(r) for r in rows) + "</div>",
                unsafe_allow_html=True)
    st.caption(f"**Value** is what keeping him is worth: his talent (a draft-value curve, the #1 player ≈ 100) "
               f"minus what that round's pick would actually land in our draft once ~40 keepers are off the board. "
               f"That's why an elite player kept in the 1st still scores well — a 1st-round pick only lands about "
               f"the 35th-best player — and why a stud at a last-round price scores best of all. ADP is next "
               f"summer's, projected from FantasyCalc's trade market: dynasty and redraft value averaged, and "
               f"dynasty alone for a player on IR or out for the year. Costs follow the house rules: the round he came from, up {bump} rounds in year 2, ADP in "
               f"year 3 (ADP can always make a keeper cheaper here); rookie keepers take your last rounds with no clock, "
               f"and one moved to a regular slot costs his original rookie draft round. "
               f"Set My Keepers does the exact allocation before the draft.")


def _render_home_payouts() -> None:
    """The league's payouts as liquid bowls, from config.yaml `payouts:`.
    Hidden until the amounts are filled in — better no section than a wrong
    one. Shape:
        payouts:
          buy_in: 100
          places:
            - {label: "Champion", amount: 600, note: "..."}
    """
    cfg = config.load().get("payouts") or {}
    places = [p for p in (cfg.get("places") or []) if p.get("amount")]
    if not places:
        return
    total = sum(float(p["amount"]) for p in places)
    buy_in = cfg.get("buy_in")
    cap = (f'${float(buy_in):,.0f} buy-in &middot; ${total:,.0f} paid out' if buy_in
           else f'${total:,.0f} paid out')
    st.markdown(theme.section_head('The <span class="g">Money</span>', cap), unsafe_allow_html=True)
    top = max(float(p["amount"]) for p in places)
    colors = [theme.PURPLE, theme.GOLD_D, theme.TEAL, theme.CYAN, theme.RED]
    bowls = []
    for i, p in enumerate(places):
        amt = float(p["amount"])
        ring = theme.liquid_ring_html(amt / top, f"${amt:,.0f}", "", size=132, accent=colors[i % len(colors)])
        bowls.append(f'<div class="bowl">{ring}<div class="bl">{p.get("label", "")}</div>'
                     f'<div class="bn">{p.get("note", "")}</div></div>')
    st.markdown('<div class="money-bowls">' + "".join(bowls) + "</div>", unsafe_allow_html=True)


def _render_home_in_season() -> None:
    """Live season, as a Command Center: your matchup and what to do first
    (for whichever team this device picked — see _me; the lineup itself is on
    Matchup), then the Game of the Week, every game by what's at stake, your
    rooting card, the money and recent moves. With no team picked, the picker
    sits where your matchup would be. Week in Review lives on Live.
    """
    cur = _view_week()
    if not cur:
        # The season hasn't kicked off — nothing live to lead with.
        render_home_glance()
        render_odds()
        return
    _preview_banner()

    # ---- your week (the Command Center) ----
    me = _me()
    if me:
        _render_home_my_week(me, cur)
    else:
        st.markdown(_picker_html(compact=True), unsafe_allow_html=True)

    # ---- the week's biggest game, every game by what's at stake, and who
    # you should root for (plain Around the League once nothing's at stake) ----
    _render_gotw(cur, me)
    _render_stakes_ladder(cur, me)
    _render_rooting_card(cur, me)

    # ---- the money ----
    _render_home_payouts()

    # (power rankings live on League › Standings; Home keeps one of each thing)

    # ---- recent moves ----
    moves = get_recent_moves()
    if moves:
        st.markdown(theme.section_head('Recent <span class="g">Moves</span>',
                                       "claims, adds and trades"), unsafe_allow_html=True)
        mrow = "".join(
            f'<tr><td class="two"><b>{m["kind"]}</b><span>week {m["week"]}</span></td>'
            f'<td class="two"><b>{_move_player_html(m["player_id"])}</b>'
            f'<span>{config.manager_name(m["owner"])}</span></td>'
            '</tr>' for m in moves)
        st.markdown(
            '<div class="neonwrap"><table class="lb"><thead><tr><th>Move</th><th>Player</th>'
            f'</tr></thead><tbody>{mrow}</tbody></table></div>', unsafe_allow_html=True)


def _render_home_offseason() -> None:
    st.caption("Season's over — here's the recap.")
    render_home_glance()
    render_record_book()
    render_superlatives()


def render_rookies() -> None:
    st.markdown(f'<h2 class="two-tone">{SEASON} Top <span class="g">Rookies</span></h2>', unsafe_allow_html=True)
    _last_summer("last summer's rookie class and draft ADP")
    st.caption("This year's NFL rookie class ranked by our consensus ADP — your rookie-keeper targets.")
    df = build_rookies_table(40)
    if df.empty:
        st.info("No rookies found in the current ADP data yet — run `python scripts/refresh_adp.py`.")
        return
    rows = []
    for _, r in df.iterrows():
        cadp = "" if r["Consensus ADP"] is None else f'{r["Consensus ADP"]:.1f}'
        rows.append(
            f'<tr><td class="rk">{r["#"]}</td>'
            f'<td class="pl">{theme.img_tag(r["_pid"])}{r["Player"]}</td>'
            f'<td class="pos"><span class="posdot p-{r["Pos"]}"></span>{r["Pos"]}</td>'
            f'<td>{r["NFL"]}</td>'
            f'<td class="num">{r["ADP"]}</td>'
            f'<td class="num">{cadp}</td></tr>'
        )
    head = ('<tr><th>#</th><th>Player</th><th>Pos</th><th>NFL</th>'
            '<th>ADP&nbsp;Rank</th><th>Consensus&nbsp;ADP</th></tr>')
    st.markdown('<div class="neonwrap" style="max-height:660px;overflow:auto;">'
                '<table class="lb lb-rook"><thead>' + head + '</thead><tbody>'
                + "".join(rows) + '</tbody></table></div>', unsafe_allow_html=True)


@st.cache_data(ttl=1800, show_spinner=False)
def get_recent_trades(limit: int = 8) -> list:
    from kreeper import trades as trades_mod
    return trades_mod.recent_trades(lambda pid: H.player_meta(pid).name, limit=limit)


def render_recent_trades() -> None:
    st.markdown('<h2 class="two-tone">Recent <span class="g">Trades</span></h2>', unsafe_allow_html=True)
    st.caption("Every deal carries its keeper round obligations forward to the new team.")
    deals = get_recent_trades()
    if not deals:
        st.info("No completed trades on record yet.")
        return
    # each trade as a card: faces for players, gold chips for picks
    me = _me()
    mine = [t for t in deals if any(NAME_TO_ID.get(nm) == me for nm, _ in t["teams"])] if me else []
    if me and mine:
        # the trade that brought you the most players, not the biggest pick swap
        _big = max(mine, key=lambda t: sum(1 for nm, a in t["teams"] if NAME_TO_ID.get(nm) == me
                                           for x in a if x in t.get("pid_of", {})))
        _got = next((a for nm, a in _big["teams"] if NAME_TO_ID.get(nm) == me), [])
        _ppl = [x for x in _got if x in _big.get("pid_of", {})]
        st.markdown(_bh("ink", f"Trades · {len(deals)} this season", str(len(mine)),
                        "of them yours" + (f' — one brought you <b>{", ".join(_ppl[:2])}</b>' if _ppl else ""),
                        photo=_big["pid_of"].get(_ppl[0]) if _ppl else None), unsafe_allow_html=True)

    def chips(assets, pid_of):
        return "".join(f'<span class="ktp">{_ph_img(pid_of[a], "ktp-f")}{a}</span>' if a in pid_of
                       else f'<span class="ktp pk">{a}</span>' for a in assets) or '<span class="ktp pk">nothing</span>'
    cards = []
    for t in deals:
        (na, aa), (nb, ab) = (t["teams"] + [("", [])])[:2]
        cards.append(
            f'<div class="tc"><div class="tc-h"><b>{na}</b><span>traded with</span><b>{nb}</b><em>{t["date"]}</em></div>'
            f'<div class="tc-c"><div><span class="tl">{na} gets</span>{chips(aa, t.get("pid_of", {}))}</div>'
            f'<div class="tc-x">&#8644;</div><div><span class="tl">{nb} gets</span>{chips(ab, t.get("pid_of", {}))}</div></div></div>')
    st.markdown('<div class="kx">' + "".join(cards) + '</div>', unsafe_allow_html=True)


@st.cache_data(ttl=1800, show_spinner=False)
def get_keeper_market() -> list:
    """Every rostered player's next-season keeper price as it would travel in
    a trade (see _keeper_outlook_rows(market=True))."""
    out = []
    for o in MANAGERS:
        for r in _keeper_outlook_rows(o, market=True):
            if r["cost"] and r["Value"] is not None:
                out.append({**r, "owner": o})
    return out


def _render_keeper_market_next() -> None:
    """The Keeper Trade Market once this year's draft is done: next year's
    prices and value — the same numbers as the next-year Keepers page."""
    nxt = SEASON + 1
    st.markdown(f'<h2 class="two-tone">Keeper Trade <span class="g">Market</span></h2>', unsafe_allow_html=True)
    st.caption(f"Who you could trade for and keep in {nxt}, at the round he'd cost you — the keeper "
               f"round carries over on a trade. Same prices and value as {nxt} Keepers.")
    rows = get_keeper_market()
    if not rows:
        st.info("No keeper prices yet.")
        return
    me = _me()
    c1, c2 = st.columns(2)
    with c1:
        rnd = st.selectbox(f"Costs a {nxt} pick in round", list(range(1, DRAFT_ROUNDS + 1)), index=1, key="tm_rd")
    with c2:
        pos_f = st.selectbox("Position", ["All", "QB", "RB", "WR", "TE"], key="tm_pos")
    view = [r for r in rows if r["cost"] == rnd and (pos_f == "All" or r["Pos"] == pos_f) and r["owner"] != me]
    view.sort(key=lambda r: (-r["Value"], r["adp"] or 999))
    if not view:
        st.info(f"Nobody on another roster costs a {nxt} round-{rnd} pick.")
        return
    vmax = max(1, max(abs(r["Value"]) for r in view))
    out = []
    for r in view:
        val = int(r["Value"])
        rk = ' <span class="rk-badge">RK</span>' if r.get("Rookie") else ""
        adp = f' &middot; {nxt} ADP #{int(r["adp"])}' if r["adp"] else ""
        out.append(
            f'<div class="mk">{_ph_img(r["_pid"], "xl-f")}<div class="mk-n"><b>{r["name"]}{rk}</b>'
            f'<span>{config.manager_name(r["owner"])} &middot; {r["Pos"]} &middot; {r["how"]}{adp}</span></div>'
            f'<div class="mk-b"><i class="{"neg" if val < 0 else ""}" style="width:{max(4, 100 * abs(val) / vmax):.0f}%"></i></div>'
            f'<em class="{"neg" if val < 0 else ""}">{val:+d}</em></div>')
    st.markdown(f'<p style="margin:.2rem 0 .6rem;">Keepable at <b>{nxt} round {rnd}</b>:</p>',
                unsafe_allow_html=True)
    st.markdown('<div class="kx">' + "".join(out[:25]) + '</div>', unsafe_allow_html=True)
    st.caption(f"Value = his talent on the draft-value curve minus what that round's pick would land in a "
               f"keeper-depleted draft — the {nxt} Keepers number. **RK** = a rookie keeper now; on a trade "
               "he converts to a regular keeper at his original rookie draft round and the 3-year clock starts.")


def render_trade_targets() -> None:
    if current_draft_done():
        _render_keeper_market_next()
        return
    st.markdown('<h2 class="two-tone">Keeper Trade <span class="g">Market</span></h2>', unsafe_allow_html=True)
    st.caption("Pick the round you'd keep someone at — these are the players across "
               "the league whose keeper cost is that round. The keeper round carries "
               "over on a trade, so you could deal for one and keep them there. Best "
               "value (cheapest relative to ADP) up top.")
    df = build_trade_targets()
    if df.empty:
        st.info("No keeper data yet — run `python scripts/refresh_adp.py` to populate ADP.")
        return

    c1, c2, c3 = st.columns([1, 1, 1])
    with c1:
        rnd = st.selectbox("Keeper cost round", list(range(1, DRAFT_ROUNDS + 1)),
                           index=1, help="The round a keeper would cost you.")
    with c2:
        pos_f = st.selectbox("Position", ["All", "QB", "RB", "WR", "TE"], key="tm_pos")
    with c3:
        me = st.selectbox("Hide my own players (optional)",
                          ["— show everyone —"] + list(NAME_TO_ID.keys()), index=0)

    view = df[df["Cost Rd"] == rnd].copy()
    if pos_f != "All":
        view = view[view["Pos"] == pos_f]
    if me in NAME_TO_ID:
        view = view[view["Owner"] != me]

    view = view.sort_values(["Value", "ADP"], ascending=[False, True])
    if view.empty:
        st.info(f"No keeper-eligible players cost Round {rnd} right now.")
        return

    vmax = max(1, int(view["Value"].abs().max()))
    rows = []
    for _, r in view.iterrows():
        val = int(r["Value"])
        rk = ' <span class="rk-badge">RK</span>' if r.get("Rookie") else ""
        rows.append(
            f'<div class="mk">{_ph_img(r["_pid"], "xl-f")}<div class="mk-n"><b>{r["Player"]}{rk}</b>'
            f'<span>{r["Owner"]} &middot; {r["Pos"]} &middot; keep year {r["Keep Yr"]} &middot; ADP {r["ADP"]}</span></div>'
            f'<div class="mk-b"><i class="{"neg" if val < 0 else ""}" style="width:{max(4, 100 * abs(val) / vmax):.0f}%"></i></div>'
            f'<em class="{"neg" if val < 0 else ""}">{val:+d}</em></div>')
    st.markdown(f'<p style="margin:.2rem 0 .6rem;">Keepable at <b>Round {rnd}</b>:</p>', unsafe_allow_html=True)
    st.markdown('<div class="kx">' + "".join(rows) + '</div>', unsafe_allow_html=True)
    st.caption(f"Value = the player's talent minus what a Round {rnd} pick would actually "
               "land once keepers are off the board. **RK** = currently a rookie keeper — on a "
               "trade they convert to a regular keeper at the round they were originally "
               "drafted as a rookie (rookie status doesn't transfer and the 3-year clock "
               "starts), which is the cost shown here.")


def build_record_book():
    from kreeper import sleeper
    chain = sleeper.league_chain(LEAGUE["sleeper_league_id"])
    seasons = []  # newest first: {season, standings:[...], champ, runner}
    agg = {o: {"w": 0, "l": 0, "pf": 0.0, "titles": 0, "runner": 0, "seasons": 0, "best": ""}
           for o in MANAGERS}
    for c in chain:
        if c["season"] == SEASON:
            continue
        rosters = sleeper.get_rosters(c["league_id"])
        r2o = {int(r["roster_id"]): str(r.get("owner_id")) for r in rosters}
        champ = runner = None
        try:
            for m in sleeper.get_winners_bracket(c["league_id"]):
                if m.get("p") == 1:
                    champ, runner = r2o.get(m.get("w")), r2o.get(m.get("l"))
        except Exception:  # noqa: BLE001
            pass
        standings = []
        for r in rosters:
            o = str(r.get("owner_id"))
            s = r.get("settings", {}) or {}
            w, l = s.get("wins", 0) or 0, s.get("losses", 0) or 0
            pf = s.get("fpts", 0) + s.get("fpts_decimal", 0) / 100
            standings.append({"owner": o, "name": config.manager_name(o), "w": w, "l": l, "pf": round(pf, 1)})
            if o in agg:
                agg[o]["w"] += w; agg[o]["l"] += l; agg[o]["pf"] += pf; agg[o]["seasons"] += 1
                if o == champ:
                    agg[o]["titles"] += 1
                if o == runner:
                    agg[o]["runner"] += 1
        standings.sort(key=lambda x: (-x["w"], -x["pf"]))
        seasons.append({"season": c["season"], "standings": standings,
                        "champ": config.manager_name(champ) if champ else None,
                        "runner": config.manager_name(runner) if runner else None})
    return seasons, agg


def render_managers() -> None:
    """The league as trading cards: the manager's print, rank, name and
    record on the front; tap (or Enter/Space) to flip to this season, points
    for, all-time, titles, the odds and head-to-head with you on the back.
    Hover tilts the card on a pointer that can hover."""
    st.markdown(theme.section_head('The <span class="g">Managers</span>', "tap a card to flip it", page=True),
                unsafe_allow_html=True)
    if _no_season_yet("The managers' cards"):
        return
    table = get_standings()
    try:
        _seasons, agg = build_record_book()
    except Exception:  # noqa: BLE001
        agg = {}
    odds = get_title_odds()
    teams, src = odds.get("teams") or {}, odds.get("source")
    by_pf = {r["owner"]: i + 1 for i, r in enumerate(sorted(table, key=lambda r: -r["points_for"]))}
    played = max((r["weeks_played"] for r in table), default=0)
    reg = season.regular_season_weeks()
    me = _me()
    cards = []
    for r in table:
        o = r["owner"]
        a = agg.get(o) or {}
        ph = _face_uri(o, 200, "g" if o == me else "k")
        front = f'<img src="{ph}" alt="">' if ph else f'<em class="mc-ini">{_initials(o)}</em>'
        w_all, l_all = a.get("w", 0) + r["wins"], a.get("l", 0) + r["losses"]
        titles, runner = a.get("titles", 0), a.get("runner", 0)
        t = teams.get(o) or {}
        if src == "bracket":
            po = "in" if t.get("playoff_pct", 0) >= 99.5 else "out" if t.get("playoff_pct", 100) <= .5 else f'{t["playoff_pct"]:.0f}%'
        else:
            po = f'{t["playoff_pct"]:.0f}%' if "playoff_pct" in t else "&mdash;"
        tp = t.get("title_pct")
        rows = [("This season", f'{r["wins"]}&ndash;{r["losses"]}' + (f'&ndash;{r["ties"]}' if r.get("ties") else "")),
                ("Points for", f'{r["points_for"]:,.0f} &middot; #{by_pf.get(o, "-")}'),
                ("All-time", f'{w_all}&ndash;{l_all}'),
                ("Titles", f'{titles}' + (f' &middot; {runner} runner-up' + ("s" if runner > 1 else "") if runner else "")),
                ("Playoffs", po),
                ("Title odds", ("&lt;1%" if 0 < tp < 1 else f"{tp:.0f}%") if tp is not None else "&mdash;")]
        if me and o != me and played:
            h = get_h2h(me, o, reg + 1)
            if h["games"]:
                rows.append(("vs you", f'{h["b"]}&ndash;{h["a"]}'))
        seasons_in = a.get("seasons", 0) + 1
        note = (f"{titles}-time champion" if titles > 1 else "a champion" if titles else
                f"{seasons_in} season{'s' if seasons_in != 1 else ''} in the league")
        cards.append(
            f'<div class="mcard{" me" if o == me else ""}" tabindex="0" role="button" aria-pressed="false" '
            f'aria-label="{_team_of(o)}: flip for the record">'
            f'<div class="mc-in"><div class="mc-f"><em class="mc-rk">#{r["rank"]}</em><div class="mc-ph">{front}</div>'
            f'<div class="mc-ft"><b>{_team_of(o)}</b><small>{_team_name(o) + " &middot; " if _team_name(o) else ""}'
            f'{r["wins"]}&ndash;{r["losses"]}</small></div></div>'
            f'<div class="mc-b"><b class="mc-h">{_team_of(o)}</b>'
            + "".join(f'<div class="mc-row"><small>{k}</small><b>{v}</b></div>' for k, v in rows)
            + f'<small class="mc-note">{note}</small></div></div></div>')
    st.markdown('<div class="kx mcards">' + "".join(cards) + "</div>", unsafe_allow_html=True)
    st.caption("All-time = every regular season on Sleeper, this one included (records count the weekly "
               "median game, as Sleeper does). Odds come from the same playoff model as the Standings page.")


def render_record_book() -> None:
    st.markdown('<h2 class="two-tone">League <span class="g">Record Book</span></h2>', unsafe_allow_html=True)
    seasons, agg = build_record_book()
    if not seasons:
        st.info("No completed seasons on record yet.")
        return

    champ_season = max(seasons, key=lambda x: x["season"])
    best_wp = max(agg.items(), key=lambda kv: kv[1]["w"] / max(1, kv[1]["w"] + kv[1]["l"]), default=None)
    me = _me()
    _mine = agg.get(me) if me else None
    _mine_titles = [x["season"] for x in seasons if me and NAME_TO_ID.get(x["champ"] or "") == me]
    _grid = [("Reigning champ", (champ_season["champ"] or "&mdash;").split()[0], str(champ_season["season"]))]
    if best_wp:
        _grid.append(("Best all-time", f'{best_wp[1]["w"]}&ndash;{best_wp[1]["l"]}', config.manager_name(best_wp[0])))
    _pf = max(agg.items(), key=lambda kv: kv[1]["pf"], default=None)
    if _pf:
        _grid.append(("Most points", f'{int(_pf[1]["pf"]):,}', config.manager_name(_pf[0])))
    if _mine:
        _grid.append(("Your record", f'{_mine["w"]}&ndash;{_mine["l"]}',
                      f'{_mine["w"] / max(1, _mine["w"] + _mine["l"]):.3f} &middot; {_mine["titles"]} title{"s" if _mine["titles"] != 1 else ""}'))
    _first = min(x["season"] for x in seasons)
    _champs = {x["champ"] for x in seasons if x["champ"]}
    st.markdown(_bh("ink", f"League record book · since {_first}", str(len(_champs)),
                    f'champion{"s" if len(_champs) != 1 else ""} in {len(seasons)} season{"s" if len(seasons) != 1 else ""}'
                    + (f' — <b>you won {", ".join(map(str, _mine_titles))}</b>' if _mine_titles else ""),
                    grid=_grid[:4]), unsafe_allow_html=True)
    st.markdown('<div class="kx chs">' + "".join(
        f'<div class="ch"><em>{x["season"]}</em><b>{x["champ"] or "&mdash;"}</b>'
        f'<span>{("over " + x["runner"]) if x.get("runner") else ""}</span></div>' for x in seasons) + '</div>',
        unsafe_allow_html=True)

    st.markdown("##### All-Time Standings")
    rows = []
    order = sorted(agg.items(),
                   key=lambda kv: (kv[1]["titles"], kv[1]["w"] / max(1, kv[1]["w"] + kv[1]["l"])),
                   reverse=True)
    for i, (o, a) in enumerate(order, 1):
        if a["seasons"] == 0:
            continue
        wp = a["w"] / max(1, a["w"] + a["l"])
        rings = (f'<span style="color:var(--gold-d);font-weight:700;">&times;{a["titles"]}</span>' if a["titles"] else "")
        rows.append(
            f'<tr><td class="rk">{i}</td>'
            f'<td class="pl">{config.manager_name(o)} {rings}</td>'
            f'<td class="num">{a["w"]}-{a["l"]}</td>'
            f'<td class="num">{wp:.3f}</td>'
            f'<td class="num">{int(a["pf"])}</td>'
            f'<td class="num">{a["titles"]}</td>'
            f'<td class="num">{a["titles"] + a["runner"]}</td></tr>'  # Finals = appearances
        )
    head = ('<tr><th>#</th><th>Manager</th><th>All-Time</th><th>Win%</th>'
            '<th>Points</th><th>Titles</th><th>Finals</th></tr>')
    st.markdown('<div class="neonwrap"><table class="lb lb-record"><thead>' + head
                + '</thead><tbody>' + "".join(rows) + '</tbody></table></div>',
                unsafe_allow_html=True)

    st.markdown("##### Season by Season")
    for s in seasons:
        title = f"{s['season']} — {s['champ'] or '—'}"
        with st.expander(title):
            body = "".join(
                f'<tr><td class="rk">{i}</td><td class="pl">{r["name"]}</td>'
                f'<td class="num">{r["w"]}-{r["l"]}</td><td class="num">{r["pf"]}</td></tr>'
                for i, r in enumerate(s["standings"], 1))
            st.markdown('<table class="lb"><thead><tr><th>#</th><th>Team</th>'
                        '<th>Record</th><th>Points</th></tr></thead><tbody>'
                        + body + '</tbody></table>', unsafe_allow_html=True)


def _draft_value(pos: int) -> int:
    """Trade-value points for an asset at overall draft position `pos` (a standard
    decaying draft-value curve; pick #1 ≈ 100)."""
    return max(1, round(100 * (0.965 ** (max(1, pos) - 1))))


def asset_value(rank: int, rookie: bool, rookie_factor: float | None = None) -> int:
    """Trade value of an available draft asset. Veterans = talent by their ADP.
    Rookies are worth MORE than their rookie-year ADP because a hit becomes a
    near-free last-round keeper for their whole career — so we scale a rookie's
    talent by the league's rookie premium (1/rookie_factor; at 0.4 that's ~2.5x).
    This is why a stud rookie tops the board and the 1.01 is so valuable."""
    base = _draft_value(rank)
    if not rookie:
        return base
    rf = _mock_rookie_factor() if rookie_factor is None else rookie_factor
    return max(1, round(base / max(0.15, rf)))


def _pick_value(rnd: int) -> int:
    """Points for a draft pick in a given round (valued at a mid-round slot)."""
    return _draft_value((rnd - 1) * NT + NT // 2)


def pick_market_values():
    """Realistic value of each draft pick = the trade-asset value of the player
    projected AVAILABLE at that slot once keepers are off the board — including the
    rookie-keeper premium, so the 1.01 lands the top rookie (a career last-round
    keeper) and is the most valuable pick, not an abstract '#1 overall'. A pick
    occupied by a keeper in the projection is valued by the nearest open pick.
    Returns (by_pick: {pick_no: pts}, by_round: {round: avg pts})."""
    rf = _mock_rookie_factor()
    mock = build_mock_draft()
    by_pick = {}
    for _, r in mock.iterrows():
        rank = r.get("ADP")
        if not bool(r.get("Keeper")) and rank is not None and not pd.isna(rank):
            by_pick[int(r["Pick"])] = asset_value(int(rank), bool(r.get("Rookie")), rf)
    valued = sorted(by_pick)
    for _, r in mock.iterrows():
        pn = int(r["Pick"])
        if pn not in by_pick and valued:
            by_pick[pn] = by_pick[min(valued, key=lambda p: abs(p - pn))]
    by_round: dict = {}
    for _, r in mock.iterrows():
        by_round.setdefault(int(r["Round"]), []).append(by_pick.get(int(r["Pick"]), 1))
    by_round = {rd: max(1, round(sum(v) / len(v))) for rd, v in by_round.items()}
    return by_pick, by_round


# ---------------------------------------------------------------- trade block
# In-Season > Trades > Trade Block, ported from the Kreeper hub. A manager
# lists a player with what he'd take back (or posts a want), others offer,
# the lister accepts/declines; Sleeper is still where the trade happens and a
# listing closes itself once its player moves. Logic in kreeper/tradeblock.py,
# storage in storage.load_block/mutate_block. No FAAB in this league (waiver
# priority), so asks and offers are picks and players only. Same trust model
# as every "me" page: no logins, the team picker decides who you are.
def get_trade_block():
    """The block, or None when it can't be read (the page says so instead of
    showing an empty board). getattr: a stale storage module mid-deploy."""
    load = getattr(storage, "load_block", None)
    if load is None:
        return None
    try:
        return load()
    except Exception:  # noqa: BLE001
        return None


def _tb_write(fn, ok_msg: str, clear: tuple = ()) -> None:
    """Save a change; on failure say nothing changed (never a silent loss).
    `clear`: widget-key prefixes to reset after a successful save (a sent
    offer or posted listing shouldn't sit in its form, ready to resend)."""
    save = getattr(storage, "mutate_block", None)
    try:
        if save is None:
            raise RuntimeError("the app is mid-update")
        save(fn)
    except Exception as e:  # noqa: BLE001
        st.error(f"Couldn't save that, so nothing changed ({type(e).__name__}). Try again in a minute.")
        return
    for k in [k for k in st.session_state if isinstance(k, str) and k.startswith(clear)] if clear else []:
        del st.session_state[k]
    st.toast(ok_msg)
    st.rerun()


def _tb_league_state():
    """(closed, deadline_week): trading is closed from the Sleeper trade
    deadline through the playoffs; the block reopens once the season's over.
    BB_TRADE_BLOCK_OPEN=1 forces it open, for local testing only."""
    import os
    if os.environ.get("BB_TRADE_BLOCK_OPEN") == "1":
        return False, 0
    lg = sleeper.get_league(LEAGUE["sleeper_league_id"]) or {}
    s = lg.get("settings") or {}
    dl, leg = int(s.get("trade_deadline") or 0), int(s.get("leg") or 0)
    return bool(lg.get("status") in ("in_season", "post_season") and dl and leg > dl), dl


def _tb_rosters() -> dict:
    try:
        return {str(r.get("owner_id")): [str(p) for p in (r.get("players") or [])]
                for r in sleeper.get_rosters(LEAGUE["sleeper_league_id"]) if r.get("owner_id")}
    except Exception:  # noqa: BLE001
        return {}


def _tb_pick_years() -> list:
    first = SEASON + 1 if current_draft_done() else SEASON
    return [first, first + 1, first + 2]


def _tb_my_picks(oid: str) -> list:
    out = []
    for yr in _tb_pick_years():
        owned = get_owned_for(yr).get(oid) or {}
        for rnd in range(1, DRAFT_ROUNDS + 1):
            n = int(owned.get(rnd, 0) or 0)
            for i in range(n):
                out.append({"year": yr, "round": rnd,
                            "label": f"{yr} R{rnd}" + (f" (#{i + 1})" if n > 1 else "")})
    return out


def _tb_assets(oid: str, rosters: dict) -> dict:
    """What `oid` could hand over right now: picks, and players by position
    (bench first, starters after)."""
    r = next((x for x in sleeper.get_rosters(LEAGUE["sleeper_league_id"])
              if str(x.get("owner_id")) == oid), {}) or {}
    starters = {str(p) for p in (r.get("starters") or [])}
    spare = {}
    for pid in sorted(rosters.get(oid, []), key=lambda p: (p in starters,)):
        pm = H.player_meta(pid)
        if pm.position in tradeblock.POSITIONS:
            spare.setdefault(pm.position, []).append(pm.name)
    return {"picks": _tb_my_picks(oid), "spare": spare}


@st.cache_data(ttl=1800, show_spinner=False)
def _tb_keeper_rounds() -> dict:
    """{pid: (round or None, why-not)}: the round each rostered player can be
    kept in next year by whoever trades for him — B&B's own engine via
    _keeper_outlook_rows(market=True) (original-round anchor, ADP discount,
    a rookie keeper converts at his rookie round)."""
    out = {}
    for o in MANAGERS:
        try:
            rows = _keeper_outlook_rows(o, market=True)
        except Exception:  # noqa: BLE001
            continue
        for r in rows:
            out[str(r["_pid"])] = (r.get("cost"), re.sub(r"<[^>]+>|&\w+;", " ", r.get("blocked") or r.get("how") or ""))
    return out


def _tb_value_chip(pid: str) -> str:
    """The round he can be kept in next year, for whoever gets him."""
    cost, why = _tb_keeper_rounds().get(str(pid), (None, ""))
    why = " ".join(why.split()).replace('"', "'")
    if cost:
        return (f' <span class="kv" title="Keepable in {SEASON + 1} at this round by whoever has him'
                f'{": " + why if why else ""}">{SEASON + 1} R{cost}</span>')
    return f' <span class="kv neg" title="No {SEASON + 1} keeper price{": " + why if why else ""}">Rental</span>'


def _tb_offer_text(o: dict, rounds: bool = False) -> str:
    def nm(p):
        c = _tb_keeper_rounds().get(str(p), (None, ""))[0] if rounds else None
        return H.player_meta(p).name + (f" ({SEASON + 1} R{c})" if c else "")
    bits = [nm(p) for p in o["players"]] + [p["label"] for p in o["picks"]]
    return ", ".join(bits) or "nothing"


def _tb_card(x: dict, me, assets) -> str:
    kind = "agreed" if x["status"] == "agreed" else x["kind"]
    kl = {"sell": "Selling", "want": "Buying", "agreed": "Agreed"}[kind]
    tn = _team_name(x["owner"])
    rec = _rec_of(x["owner"])
    head = (f'<div class="sl">{_mgr_face(x["owner"])}<div class="tbw"><b>{_team_of(x["owner"])}</b>'
            + (f'<em>{tn}</em>' if tn else "") + '</div>'
            + (f'<i class="rec">{rec}</i>' if rec else "") + f'<em class="kd {kind}">{kl}</em></div>')
    theirs = bool(me) and me != x["owner"]
    if x["kind"] == "sell":
        pm = H.player_meta(x["player_id"])
        top = (f'<div class="pt">{_ph_img(x["player_id"], "")}<div><b>{pm.name}{_tb_value_chip(x["player_id"])}</b>'
               f'<small>{pm.position} &middot; {pm.team or "FA"}</small></div></div>')
        checks = tradeblock.check_asks(x, assets) if (assets and theirs) else \
            [{"text": tradeblock.ask_text(a), "ok": False, "have": ""} for a in x["asks"]]
        ws = "".join(f'<span class="w{" ok" if c["ok"] else ""}">{"&#10003; " if c["ok"] else ""}{c["text"]}</span>'
                     for c in checks)
        body = f'<div class="wl">Would take</div><div class="ws">{ws}</div>'
        hits = [c for c in checks if c["ok"]]
        ml = (f'<div class="ml">You have it: <b>{"</b> &middot; <b>".join(c["have"] or c["text"] for c in hits)}</b></div>'
              if hits else "")
    else:
        top = (f'<div class="pt"><div><small>Looking for</small><b>A{"n" if x["want_pos"] == "RB" else ""} '
               f'{x["want_pos"]}</b></div></div>')
        ws = ("".join(f'<span class="w">{o}</span>' for o in x["offering"])
              or '<span class="w">Make an offer</span>')
        body = f'<div class="wl">Offering</div><div class="ws">{ws}</div>'
        have = (assets or {}).get("spare", {}).get(x["want_pos"]) if theirs else None
        ml = f'<div class="ml">You have {x["want_pos"]}s: <b>{", ".join(have[:2])}</b></div>' if have else ""
    if me == x["owner"]:
        n = sum(1 for o in x["offers"] if o["status"] == "pending")
        acc = next((o for o in x["offers"] if o["status"] == "accepted"), None)
        ml = (f'<div class="ml me">Agreed with <b>{_team_of(acc["from"])}</b> &middot; send it in Sleeper</div>' if acc
              else f'<div class="ml me">Your listing &middot; <b>{n} offer{"s" if n != 1 else ""} waiting</b></div>')
    if theirs and x["status"] == "agreed":
        ml = ""  # the deal's done; "you have what they want" is noise now
    mine = tradeblock.my_offer(x, me)
    if mine:
        st_ = "accepted, send it in Sleeper" if mine["status"] == "accepted" else mine["status"]
        ml += f'<div class="ft">Your offer: {_tb_offer_text(mine)} &middot; {st_}</div>'
    elif theirs:
        last = next((o for o in reversed(x["offers"]) if o["from"] == me), None)
        if last and last["status"] == "declined":
            ml += f'<div class="ft">Your offer ({_tb_offer_text(last)}) was declined. You can send another.</div>'
    from html import escape
    note = f'<p class="nt">&ldquo;{escape(x["note"])}&rdquo;</p>' if x.get("note") else ""
    live = len(tradeblock.live_offers(x))
    until = ("until Sunday kickoff" if x["until"] == "sunday" else
             "until the trade deadline" if x["until"] == "deadline" else "until taken down")
    foot = f'<div class="ft">{live} offer{"s" if live != 1 else ""} &middot; up {until}</div>'
    return f'<div class="tbk">{head}{top}{body}{note}{ml}{foot}</div>'


def _tb_player_opts(me: str, rosters: dict) -> dict:
    out = {}
    for p in rosters.get(me, []):
        pm = H.player_meta(p)
        if pm.position in tradeblock.POSITIONS:
            out[f'{pm.name} ({pm.position} · {pm.team or "FA"})'] = p
    return out


def _tb_offer_form(x: dict, me: str, rosters: dict, assets: dict) -> None:
    k = x["id"]
    my_players = _tb_player_opts(me, rosters)
    picks = {p["label"]: p for p in assets["picks"]}
    pl = st.multiselect("Players", list(my_players), key=f"tbo_pl_{k}")
    pk = st.multiselect("Picks", list(picks), key=f"tbo_pk_{k}")
    nt = st.text_input("Note (optional)", key=f"tbo_nt_{k}", max_chars=200)
    offer = tradeblock.new_offer(me, [my_players[p] for p in pl], [picks[p] for p in pk], nt)
    if pl or pk:
        if tradeblock.offer_covers(x, offer, lambda p: H.player_meta(p).position):
            st.success("Covers what they asked for.")
        else:
            st.caption("Doesn't match any of their asks. You can still send it.")
    if st.button("Send offer", key=f"tbo_go_{k}", type="primary", disabled=not (pl or pk)):
        _tb_write(lambda d: tradeblock.add_offer(d, k, offer), "Offer sent", clear=(f"tbo_pl_{k}", f"tbo_pk_{k}", f"tbo_nt_{k}"))


def _tb_inbox(x: dict, me: str) -> None:
    from html import escape
    k = x["id"]
    pend = tradeblock.live_offers(x)
    if not pend:
        st.caption("No offers yet.")
    for o in pend:
        st.markdown(f'**{_team_of(o["from"])}** offers {_tb_offer_text(o, rounds=True)}'
                    + (f' &middot; _{escape(o["note"])}_' if o.get("note") else ""), unsafe_allow_html=True)
        if o["status"] == "accepted":
            st.success("Agreed. Send it in Sleeper; this listing closes by itself once the trade goes through.")
            continue
        c1, c2 = st.columns(2)
        if c1.button("Accept", key=f"tba_{o['id']}", type="primary", use_container_width=True):
            _tb_write(lambda d: tradeblock.respond(d, k, o["id"], "accept", me), "Accepted. Now send it in Sleeper")
        if c2.button("Decline", key=f"tbd_{o['id']}", use_container_width=True):
            _tb_write(lambda d: tradeblock.respond(d, k, o["id"], "decline", me), "Declined")
    if st.button("Take it down", key=f"tbw_{k}"):
        _tb_write(lambda d: tradeblock.withdraw(d, k, me), "Taken down")


def _tb_post_form(me: str, rosters: dict, assets: dict) -> None:
    kind = st.radio("I'm", ["Selling a player", "Looking for a player"], horizontal=True, key="tbp_kind")
    asks, offering, pid, want = [], [], None, None
    if kind == "Selling a player":
        mine = _tb_player_opts(me, rosters)
        if not mine:
            st.caption("No players on your roster.")
            return
        pid = mine[st.selectbox("Player", list(mine), key="tbp_pl")]
        want_kinds = st.multiselect("I'd take", ["A pick", "A QB", "An RB", "A WR", "A TE", "Make me an offer"],
                                    default=["A pick"], key="tbp_asks")
        if "A pick" in want_kinds:
            c1, c2 = st.columns(2)
            yr = c1.selectbox("Pick year", _tb_pick_years(), key="tbp_yr")
            rd = c2.selectbox("Round or better", list(range(1, DRAFT_ROUNDS + 1)), index=4, key="tbp_rd")
            asks.append({"t": "pick", "year": int(yr), "round": int(rd)})
        for w in want_kinds:
            if w.split()[-1] in tradeblock.POSITIONS:
                asks.append({"t": "pos", "pos": w.split()[-1]})
        if "Make me an offer" in want_kinds or not asks:
            asks.append({"t": "offer"})
    else:
        want = st.selectbox("Position", list(tradeblock.POSITIONS), index=1, key="tbp_pos")
        names = [H.player_meta(p).name for p in rosters.get(me, [])
                 if H.player_meta(p).position in tradeblock.POSITIONS]
        offering = st.multiselect("Offering", names + [p["label"] for p in assets["picks"]], key="tbp_off")
    until = st.radio("Up until", ["Sunday kickoff", "The trade deadline", "I take it down"], index=1,
                     horizontal=True, key="tbp_until")
    note = st.text_input("Note (optional)", max_chars=200, key="tbp_note")
    if st.button("Post to the block", type="primary", key="tbp_go"):
        x = tradeblock.new_listing(me, "sell" if pid else "want", player_id=pid, want_pos=want, asks=asks,
                                   offering=offering, note=note,
                                   until={"Sunday kickoff": "sunday", "The trade deadline": "deadline"}.get(until, "manual"))
        _tb_write(lambda d: tradeblock.add_listing(d, x), "Posted to the block", clear=("tbp_",))


def render_trade_block() -> None:
    st.markdown(getattr(theme, "TRADE_BLOCK_CSS", "")
                + theme.section_head('Trade <span class="g">Block</span>', page=True), unsafe_allow_html=True)
    st.caption(f"Put a player up for trade and say what you'd take, or post what you're looking for. "
               f"Green checks mark the asks you could cover right now; the pill by each name is the "
               f"round he can be kept in for {SEASON + 1}. Deals still happen in Sleeper, and a listing "
               "closes by itself once its player moves.")
    me = _me()
    closed, dl = _tb_league_state()
    rosters = _tb_rosters()
    blob = get_trade_block()
    if blob is None:
        st.warning("Couldn't reach the Trade Block just now. Reload in a minute.")
        return
    if tradeblock.refresh(blob, rosters, closed_for_season=closed):
        save = getattr(storage, "mutate_block", None)
        try:
            if save:
                blob = save(lambda d: (tradeblock.refresh(d, rosters, closed_for_season=closed), d)[1])
        except Exception:  # noqa: BLE001
            pass  # the closes are re-derived on the next view; show them now either way
    if closed:
        st.info(f"Trading is closed: the Sleeper trade deadline was week {dl}. "
                "The block reopens once the season's over.")
        return
    assets = _tb_assets(me, rosters) if me else None
    live = tradeblock.active(blob)

    def is_match(x):
        if not me or x["owner"] == me:
            return False
        if x["kind"] == "sell":
            return any(c["ok"] for c in tradeblock.check_asks(x, assets))
        return bool(assets["spare"].get(x["want_pos"]))

    n_match = sum(1 for x in live if is_match(x))
    opts = [f"Everything · {len(live)}", f"You have what they want · {n_match}",
            f"Buying · {sum(x['kind'] == 'want' for x in live)}", f"Yours · {sum(x['owner'] == me for x in live)}"]
    f = st.radio("Show", opts if me else opts[:1] + opts[2:3], horizontal=True,
                 label_visibility="collapsed", key="tb_filter")
    view = [x for x in live if f == opts[0] or (f == opts[1] and is_match(x))
            or (f == opts[2] and x["kind"] == "want") or (f == opts[3] and x["owner"] == me)]
    if not live:
        st.info("Nothing on the block yet. Be the first to post below.")
    elif not view:
        st.caption("Nothing here.")
    grid = st.container(key="tbgrid")
    for row in range(0, len(view), 3):  # row by row, so a phone reads them in order
        cols = grid.columns(3)
        for col, x in zip(cols, view[row:row + 3]):
            with col:
                st.markdown(_tb_card(x, me, assets), unsafe_allow_html=True)
                if not me:
                    continue
                if x["owner"] == me:
                    with st.popover(f'Offers ({len(tradeblock.live_offers(x))})', use_container_width=True):
                        _tb_inbox(x, me)
                elif x["status"] == "open":
                    with st.popover("Make an offer" if x["kind"] == "sell" else "Offer a player",
                                    use_container_width=True):
                        _tb_offer_form(x, me, rosters, assets)
                mine = tradeblock.my_offer(x, me)
                if mine and st.button("Withdraw my offer", key=f"tbx_{mine['id']}", use_container_width=True):
                    _tb_write(lambda d, k=x["id"], oid=mine["id"]: tradeblock.respond(d, k, oid, "withdraw", me),
                              "Offer withdrawn")

    st.markdown(theme.section_head('Post', 'a player for sale, or what you need'), unsafe_allow_html=True)
    if not me:
        st.caption("Pick your team (masthead, top right) to post or make offers.")
        return
    with st.container(key="tbpost"):
        with st.expander("Put a player on the block", expanded=not live):
            _tb_post_form(me, rosters, assets)


def render_trade_analyzer() -> None:
    st.markdown('<h2 class="two-tone">Trade <span class="g">Analyzer</span></h2>', unsafe_allow_html=True)
    st.caption("Build a deal and grade it. Each player is valued by their talent "
               "(ADP draft position) plus any keeper bargain on top; picks by a "
               "draft-value curve. Higher total wins.")

    tt = build_trade_targets()
    if tt.empty:
        st.info("No keeper data yet — run `python scripts/refresh_adp.py` to populate ADP.")
        return
    kv = {str(r["_pid"]): int(r["Value"]) for _, r in tt.iterrows() if r["Value"] is not None}  # keeper value (talent pts)
    adp = {str(r["_pid"]): int(r["ADP"]) for _, r in tt.iterrows()}      # ADP rank

    names = list(NAME_TO_ID.keys())
    _mine = config.manager_name(_me()) if _me() else None   # open on the viewer's team
    c1, c2 = st.columns(2)
    with c1:
        a = st.selectbox("Team A", names, index=names.index(_mine) if _mine in names else 0, key="ta_a")
    with c2:
        b = st.selectbox("Team B", [n for n in names if n != a], index=0, key="ta_b")
    oa, ob = NAME_TO_ID[a], NAME_TO_ID[b]

    def roster_opts(oid):
        out = {}
        for pid in CANDS.get(oid, []):
            pm = H.player_meta(pid)
            if pm.position in ("QB", "RB", "WR", "TE"):
                out[f"{pm.name} ({pm.position})"] = str(pid)
        return out

    # Once this year's draft has run its picks are gone, so the tradeable
    # picks are the next three drafts — listing the spent year showed rounds a
    # team no longer has (and hid the ones it does).
    first_year = SEASON + 1 if current_draft_done() else SEASON
    pick_seasons = [first_year, first_year + 1, first_year + 2]
    cur_slots = current_pick_slots()
    by_pick, by_round = pick_market_values()

    def owned_picks(oid):
        """[(label, points)] for every pick `oid` owns. Picks are valued by the
        player projected AVAILABLE at that slot once keepers are off the board (so
        the 1.01 is worth the best un-kept player, and a 1.03 differs from a 1.01).
        This year uses the real snake/trade-aware slot ('2026 R1 (1.03)'); future
        years use that round's average value, discounted ~20% per year out."""
        items = []
        for yr in pick_seasons:
            discount = 0.8 ** (yr - first_year)
            if yr == SEASON:
                for rnd in sorted(cur_slots.get(oid, {})):
                    for pick_no in cur_slots[oid][rnd]:
                        pir = pick_no - (rnd - 1) * NT
                        pts = by_pick.get(pick_no, by_round.get(rnd, 1))
                        items.append((f"{yr} R{rnd} ({rnd}.{pir:02d})", pts * discount))
            else:
                owned = get_owned_for(yr).get(oid) or {}
                for rnd in range(1, DRAFT_ROUNDS + 1):
                    cnt = owned.get(rnd, 0)
                    for i in range(cnt):
                        label = f"{yr} R{rnd}" + (f" (#{i+1})" if cnt > 1 else "")
                        items.append((label, by_round.get(rnd, _pick_value(rnd)) * discount))
        return items

    ra, rb = roster_opts(oa), roster_opts(ob)
    a_picks, b_picks = owned_picks(oa), owned_picks(ob)
    a_pts_map, b_pts_map = dict(a_picks), dict(b_picks)
    with c1:
        a_pl = st.multiselect(f"{a} sends — players", list(ra.keys()), key="ta_apl")
        a_pk = st.multiselect(f"{a} sends — picks", [lbl for lbl, _ in a_picks], key="ta_apk")
    with c2:
        b_pl = st.multiselect(f"{b} sends — players", list(rb.keys()), key="ta_bpl")
        b_pk = st.multiselect(f"{b} sends — picks", [lbl for lbl, _ in b_picks], key="ta_bpk")

    def player_value(pid):
        """Talent (by ADP draft position) + a bonus for any keeper bargain."""
        pid = str(pid)
        ar = adp.get(pid) or adp_rank_for(H.player_meta(pid).name, H.player_meta(pid).position)
        talent = _draft_value(int(ar)) if ar else 4
        bonus = max(0, kv.get(pid, 0))   # keeper value — same talent-point units, on top of talent
        return talent + bonus

    def side_value(players, ropts, picks, pts_map):
        pv = sum(player_value(ropts[p]) for p in players)
        pc = sum(pts_map.get(p, 0) for p in picks)
        return pv, pc

    # What each team RECEIVES (the other side's outgoing assets).
    a_pv, a_pc = side_value(b_pl, rb, b_pk, b_pts_map)   # A receives B's stuff
    b_pv, b_pc = side_value(a_pl, ra, a_pk, a_pts_map)   # B receives A's stuff

    if not (a_pl or a_pk or b_pl or b_pk):
        st.info("Pick players and/or picks for each side to grade the deal.")
        return

    a_score, b_score = a_pv + a_pc, b_pv + b_pc
    diff = a_score - b_score
    even = abs(diff) <= max(10, 0.08 * max(a_score, b_score, 1))
    verdict = "Even deal" if even else f"Edge to {a if diff > 0 else b}"
    share = 100 * a_score / max(1.0, a_score + b_score)
    st.markdown(
        f'<div class="kx xb"><div class="xb-s me"><div class="xb-t"><span>{a} receives</span>'
        f'<b>{round(a_score)}</b><i>players {round(a_pv)} &middot; picks {round(a_pc)}</i></div></div>'
        f'<div class="xb-m"><span class="xb-k">trade grade</span><b style="font-size:40px">{verdict}</b>'
        f'<em>{"both sides roughly equal" if even else f"by ~{abs(round(diff))} pts"}</em>'
        f'<div class="xb-bar"><i style="width:{share:.0f}%"></i></div></div>'
        f'<div class="xb-s op"><div class="xb-t"><span>{b} receives</span>'
        f'<b>{round(b_score)}</b><i>players {round(b_pv)} &middot; picks {round(b_pc)}</i></div></div></div>'
        f'<div class="xb-gap"></div>', unsafe_allow_html=True)
    st.caption("Heuristic only — player value = a draft-value curve at their ADP "
               "plus a bonus for any keeper discount. Picks are valued by the player "
               "projected available at that slot once keepers are off the board, "
               "including the rookie-keeper premium — so the 1.01 lands the top rookie "
               "(a near-free last-round keeper for years) and is the most valuable pick, "
               "and a 1.03 differs from a 1.01. Future-year picks use that round's "
               "average value, discounted ~20% per year out. Doesn't model roster need.")


def render_keeper_landscape() -> None:
    st.markdown('<h2 class="two-tone">Keeper <span class="g">Landscape</span></h2>', unsafe_allow_html=True)
    done = current_draft_done()
    if done:
        # The draft has run: show who was actually kept, by the team that kept
        # him — not a projection, and not whoever rosters him now.
        st.caption("Positional scarcity: of the top players at each position, who was "
                   "kept at the draft (and by whom) vs. who went into the pool.")
        pid_owner = {str(x["player_id"]): config.manager_name(o)
                     for o, picks in draft_keepers().items() for x in picks if x.get("player_id")}
        kept = set(pid_owner)
    else:
        st.caption("Positional scarcity: of the top players at each position, who's "
                   "likely kept (and by whom) vs. left in the draft pool. Thin pools "
                   "= positions to target early; deep pools = wait.")
        kept = _projected_kept_ids()
        pid_owner = {}
    for o, pids in ({} if done else CANDS).items():
        for pid in pids:
            pid_owner[str(pid)] = config.manager_name(o)
    name_idx = get_name_index()
    by_pos = {p: [] for p in ("RB", "WR", "QB", "TE")}
    seen = set()
    for _, ar in ADP_DF.iterrows():
        pos, rank = ar.get("position"), ar.get("consensus_rank")
        if pos not in by_pos or pd.isna(rank):
            continue
        pid = name_idx.get(normalize_name(ar["name"]), "")
        if not pid or str(pid) in seen:
            continue
        seen.add(str(pid))
        owner = pid_owner.get(str(pid)) if str(pid) in kept else None
        by_pos[pos].append((int(rank), ar["name"], str(pid), owner))

    tops = {pos: sorted(by_pos[pos], key=lambda x: x[0])[:18] for pos in by_pos}
    avail = {pos: sum(1 for *_, o in tops[pos] if not o) for pos in tops}
    thin = min(avail, key=lambda p: avail[p] / max(1, len(tops[p]))) if tops else None
    st.markdown(_bh("ink", "Keeper landscape · " + ("kept at the draft" if done else "likely kept"),
                    str(sum(avail.values())),
                    f"of the top {sum(len(v) for v in tops.values())} are in the draft pool"
                    + (f" — thinnest at <b>{thin}</b>, {avail[thin]} of {len(tops[thin])} left" if thin else "")),
                unsafe_allow_html=True)
    tabs = st.tabs(["RB", "WR", "QB", "TE"])
    for tab, pos in zip(tabs, ["RB", "WR", "QB", "TE"]):
        with tab:
            players = tops[pos]
            kept_n = len(players) - avail[pos]
            st.caption(f"Top {len(players)} {pos}s — **{kept_n} {'kept' if done else 'likely kept'}**, "
                       f"**{avail[pos]} available**.")
            rows = "".join(
                f'<div class="ls-r{" lsav" if not owner else ""}"><span class="ls-n">{rank}</span>{_ph_img(pid, "xl-f") or _NOFACE}'
                f'<b>{nm}</b><span class="ls-s">{("kept &middot; " + owner) if owner else "available"}</span></div>'
                for rank, nm, pid, owner in players)
            st.markdown(f'<div class="kx">{rows}</div>', unsafe_allow_html=True)


def render_adp_trends() -> None:
    st.markdown('<h2 class="two-tone">ADP <span class="g">Risers &amp; Fallers</span></h2>', unsafe_allow_html=True)
    win = st.selectbox("Window", [7, 14, 30], format_func=lambda d: f"Last {d} days", key="adp_win")
    # getattr guard: a stale cached consensus module (Streamlit Cloud hot rerun)
    # may not yet have adp_movement; treat as "no history yet" rather than crash.
    _mv_fn = getattr(adp_consensus, "adp_movement", None)
    mv = _mv_fn(SEASON, window_days=win) if _mv_fn else {"moves": []}
    if not mv.get("moves"):
        st.info("Collecting ADP history — risers & fallers show up once there are "
                "two daily snapshots. A snapshot is saved with each daily ADP refresh, "
                "so check back tomorrow.")
        return
    st.caption(f"Consensus-ADP movement **{mv['prior']} → {mv['latest']}**, limited to the "
               f"top {DRAFT_SCOPE_RANK} by current consensus ADP (the realistic draft pool). "
               "▲ = climbing draft boards (being drafted earlier).")
    # Only players currently inside the draft pool — deep-waiver churn isn't useful.
    moves = [m for m in mv["moves"] if abs(m["delta"]) >= 1 and m["now"] <= DRAFT_SCOPE_RANK]
    if not moves:
        st.info(f"No top-{DRAFT_SCOPE_RANK} players moved over this window yet.")
        return
    # Split by direction so a faller never lands in the risers column (and vice versa).
    risers = sorted([m for m in moves if m["delta"] > 0], key=lambda x: -x["delta"])[:15]
    fallers = sorted([m for m in moves if m["delta"] < 0], key=lambda x: x["delta"])[:15]

    def _tbl(data):
        body = []
        for m in data:
            d = m["delta"]
            color = "#1c9b63" if d > 0 else "#b3235a"
            arrow = "▲" if d > 0 else "▼"
            body.append(
                f'<tr><td class="pl">{m["name"]} <span style="font-size:10px;color:#8a7fb3;">{m["pos"]}</span></td>'
                f'<td class="num">{m["was"]}→{m["now"]}</td>'
                f'<td class="num" style="color:{color};font-weight:700;">{arrow}{abs(d)}</td></tr>')
        return ('<table class="lb"><thead><tr><th>Player</th><th>ADP</th><th>Move</th>'
                '</tr></thead><tbody>' + "".join(body) + "</tbody></table>")

    c1, c2 = st.columns(2)
    c1.markdown("##### Risers")
    c1.markdown(_tbl(risers), unsafe_allow_html=True)
    c2.markdown("##### Fallers")
    c2.markdown(_tbl(fallers), unsafe_allow_html=True)


def render_draft_capital() -> None:
    st.markdown('<h2 class="two-tone">Draft <span class="g">Capital</span> &amp; Keeper Cost</h2>',
                unsafe_allow_html=True)
    _, locked = keeper_lock()
    st.caption("What each team brings to the draft after keepers: picks they'll "
               "actually make, future-pick stash, and a win-now vs. rebuild lean. "
               + ("Tap a team to see their locked keepers." if locked else
                  "Tap a team to see their full keeper contracts."))
    rows = []
    for o in MANAGERS:
        kr = team_keeper_rows(o)
        nk = len(kr)
        p26 = sum(get_owned_for(SEASON).get(o, {}).values())
        p27 = sum(get_owned_for(SEASON + 1).get(o, {}).values())
        p28 = sum(get_owned_for(SEASON + 2).get(o, {}).values())
        draftable = max(0, p26 - nk)
        kval = sum(int(r.get("Value", 0)) for r in kr)
        net_future = (p27 - DRAFT_ROUNDS) + (p28 - DRAFT_ROUNDS)
        if net_future >= 2:
            lean, lean_cls = "Rebuild", "rebuild"
        elif net_future <= -2 or draftable <= 8:
            lean, lean_cls = "Win-Now", "win-now"
        else:
            lean, lean_cls = "Balanced", "balanced"
        rows.append((o, config.manager_name(o), nk, kval, p26, draftable, p27, p28, lean, lean_cls))
    rows.sort(key=lambda x: -x[3])  # by keeper value
    max_abs = max((abs(r[3]) for r in rows), default=1) or 1

    cards = []
    for i, (o, nm, nk, kval, p26, dr, p27, p28, lean, lean_cls) in enumerate(rows, 1):
        pct = max(4, round(100 * abs(kval) / max_abs))
        val_cls = "val-pos" if kval >= 0 else "val-neg"
        df = build_candidate_rows(o)
        if locked:
            kept_ids = {s.get("player_id") for s in manager_submitted(o)}
            df = df[df["player_id"].isin(kept_ids)]
        body = (_contract_cards_grid_html(df) if not df.empty
                else '<p class="empty-note">Nothing submitted.</p>')
        cards.append(
            f'<details class="dc-row">'
            f'<summary>'
            f'<span class="dc-rank">{i}</span>'
            f'<span class="dc-main"><b>{nm}</b>'
            f'<span class="dc-meta">'
            f'<span class="chip {lean_cls}">{lean}</span>'
            f'<span class="chip">{nk} keepers</span>'
            f'<span class="chip">{dr}/{p26} picks {SEASON}</span>'
            f'<span class="chip">{p27} &middot; {p28} future</span>'
            f'</span></span>'
            f'<span class="dc-stat"><b class="{val_cls}">{kval:+d}</b><small>Keeper Val</small>'
            f'<span class="dc-bar"><span class="{val_cls}" style="width:{pct}%"></span></span></span>'
            f'</summary>'
            f'<div class="dc-body">{body}</div>'
            f'</details>'
        )
    st.markdown('<div class="dc-list">' + "".join(cards) + '</div>', unsafe_allow_html=True)
    st.caption(f"Picks {SEASON} = total owned / actually draftable after keepers. {SEASON+1} · "
               f"{SEASON+2} future = total picks owned those years ({DRAFT_ROUNDS} = untouched). "
               "Lean: hoarding future picks → rebuild; sold future/early picks or thin on this "
               "year's picks → win-now.")


_DEFAULT_LOTTERY_WEIGHTS = [640, 320, 160, 80, 40, 20, 8, 4, 2, 1]


def _lottery_weights() -> list:
    """Read straight from config.load() (always present) rather than a newer
    config.* function — so a stale cached config module on Streamlit Cloud
    (which doesn't reload on a hot rerun) can't AttributeError here."""
    try:
        w = config.load().get("lottery", {}).get("weights")
        return [int(x) for x in w] if w else list(_DEFAULT_LOTTERY_WEIGHTS)
    except (ValueError, TypeError):
        return list(_DEFAULT_LOTTERY_WEIGHTS)


def _lottery_rules_caption() -> str:
    w = _lottery_weights()
    return (f"**{SEASON}'s results set the {SEASON+1} draft lottery.** \"Chase for the Pick\" "
            f"winner (seeds 5-10: round 1, a Wk-16 three-way, a Wk-17 final) gets the most balls ({w[0]}); the "
            f"league champion gets the fewest ({w[-1]}); the remaining 8 teams are seeded by "
            f"regular-season record, worst to best, at {', '.join(str(x) for x in w[1:-1])} "
            "balls. The draw sets a **selection order** — 1st choice picks any draft slot they "
            "want, 2nd choice picks from what's left, and so on — not a slot directly.")


def _lottery_bar_panels(items: list, eyebrow: str, weight_label: str = "Weight",
                         weight_fmt=lambda w: f"{w:g}") -> None:
    """Shared bar-chart rendering for every lottery state — `items` is
    [(name, weight, sub_html), ...], any ordering; sorted here by weight
    descending. A hero leads with your share when a team is picked; your row
    carries the purple wash."""
    items = sorted(items, key=lambda x: -x[1])
    max_weight = max(w for _, w, _ in items) or 1
    total = sum(w for _, w, _ in items) or 1
    me = _me()
    me_name = config.manager_name(me) if me else None
    mine = next(((i, w) for i, (nm, w, _s) in enumerate(items) if me_name and nm == me_name), None)
    if mine:
        i, w = mine
        st.markdown(_bh("ink", f"Draft-order lottery · {eyebrow}", f"{100 * w / total:.1f}%",
                        f"your share of the balls — <b>{_ordinal(i + 1)}</b> most of {len(items)}"),
                    unsafe_allow_html=True)
    rows = "".join(
        f'<div class="lt{" me" if nm == me_name else ""}"><span class="lt-n">#{i + 1}</span>'
        f'<div class="lt-t"><b>{nm}</b><span>{sub}</span></div>'
        f'<div class="lt-b"><i style="width:{max(round(100 * w / max_weight), 3)}%"></i></div>'
        f'<em>{weight_fmt(w)}</em></div>'
        for i, (nm, w, sub) in enumerate(items))
    st.markdown(f'<div class="eyebrow pad">{weight_label} &middot; {eyebrow}</div><div class="kx">{rows}</div>',
                unsafe_allow_html=True)


def render_lottery() -> None:
    from kreeper import lottery
    st.markdown(f'<h2 class="two-tone">Draft-Order <span class="g">Lottery</span></h2>', unsafe_allow_html=True)
    st.caption("Weighted odds set next season's draft position directly.")
    st.caption(_lottery_rules_caption())

    complete = lottery.season_is_complete()
    if not complete:
        _render_lottery_live_projection()
    else:
        _render_lottery_conduct()


def _render_lottery_live_projection() -> None:
    from kreeper import lottery
    proj = lottery.live_projection()
    if not any(r["wins"] + r["losses"] for r in proj["rows"]):
        _render_lottery_preseason_projection()
        return
    st.caption("**Live approximation** — shifts every week until the season ends: seeds "
               "the top/next groups by CURRENT record, then models each bracket's winner by "
               "this season's win% and points scored. The real weights lock in once both "
               "brackets finish.")
    items = [(
        config.manager_name(r["owner"]), r["expected_weight"],
        f'{r["wins"]}-{r["losses"]} · {r["pf"]} PF · {r["p_chase_winner"]*100:.0f}% chase-bound'
    ) for r in proj["rows"]]
    _lottery_bar_panels(items, eyebrow="Live projection · current record",
                         weight_label="Projected Ball Weights", weight_fmt=lambda w: f"{w:g}")
    st.caption("Proj. Balls = a blended expected weight (P(champ)×lowest + P(chase)×highest + "
               "P(neither)×the standings-tier weight at your current rank). For sorting/vibes "
               "only — the real draw only uses the final, locked weights below once the season ends.")


def _render_lottery_preseason_projection() -> None:
    """No games played yet, so there's no record to project from — fall back
    to the same pre-season power score the Title Odds page uses (3 seasons
    of history blended with keeper strength/value)."""
    st.caption("Pre-season approximation — no games played yet.")
    odds = build_championship_odds()  # best (title favorite) to worst
    if not odds:
        st.info("Nothing to project lottery odds from yet — check back once games have been played.")
        return
    weights = _lottery_weights()
    n = len(odds)
    items = []
    for rank, r in enumerate(odds):  # rank 0 = best power score
        if rank == 0:
            w, basis = weights[-1], "Title favorite"
        elif rank == n - 1:
            w, basis = weights[0], "Weakest power score"
        else:
            w, basis = weights[min(rank, len(weights) - 2)], "Power rank"
        items.append((r["Team"], w, basis))
    _lottery_bar_panels(items, eyebrow="Pre-season projection · power score",
                         weight_label="Projected Ball Weights", weight_fmt=lambda w: f"{w:g}")
    st.caption("Power rank = this year's Title Odds model (3-yr history + keeper strength/value). "
               "Purely for early-offseason vibes — the real weights lock in once the season ends.")


def _render_lottery_conduct() -> None:
    from kreeper import lottery
    tiers = lottery.final_tiers()
    if not tiers:
        st.error("Season shows complete but tiers couldn't be computed — check the "
                 "`playoffs:` format in config.yaml against the weekly scores on Sleeper.")
        return

    total = sum(t["weight"] for t in tiers.values())
    items = [(config.manager_name(o), info["weight"], info["tier"]) for o, info in tiers.items()]
    _lottery_bar_panels(items, eyebrow="Weighted by final standing",
                         weight_label="Final Ball Weights", weight_fmt=lambda w: f"{w:g}")
    st.caption(f"{total} balls total.")

    weights = {o: info["weight"] for o, info in tiers.items()}
    probs = lottery.position_probabilities(weights)
    order_by_weight = sorted(tiers, key=lambda o: -tiers[o]["weight"])
    n = len(order_by_weight)

    st.markdown("##### Odds at 1st choice")
    st.caption("Quick-scan favorite — the full position-by-position breakdown is below.")
    bar_rows = "".join(
        f'<div class="lot-row"><div class="lot-label"><b>{config.manager_name(o)}</b>'
        f'<small>{tiers[o]["tier"]} · {tiers[o]["weight"]} balls</small></div>'
        f'<div class="lot-track"><div class="lot-fill" style="width:{max(probs[o][0]*100, 1.5):.1f}%">'
        f'{probs[o][0]*100:.1f}%</div></div>'
        f'<div class="lot-pos">#{i+1}</div></div>'
        for i, o in enumerate(order_by_weight)
    )
    st.markdown(f'<div class="lot-wrap">{bar_rows}</div>', unsafe_allow_html=True)

    st.markdown("##### Full odds — every selection position")
    st.caption("Each team's exact chance at each selection position (1st choice through last).")
    head = '<tr><th>Team</th>' + "".join(f'<th>{i+1}{"st" if i==0 else "nd" if i==1 else "rd" if i==2 else "th"}</th>' for i in range(n)) + '</tr>'
    body = "".join(
        f'<tr><td class="pl">{config.manager_name(o)}</td>'
        + "".join(f'<td class="num">{probs[o][i]*100:.1f}%</td>' for i in range(n))
        + '</tr>'
        for o in order_by_weight
    )
    st.markdown('<div class="neonwrap" style="overflow-x:auto;"><table class="lb" style="font-size:12px;">'
                '<thead>' + head + '</thead><tbody>' + body + '</tbody></table></div>',
                unsafe_allow_html=True)

    st.markdown("##### Conduct the lottery")
    record = lottery.load_record(SEASON)
    draw = record.get("draw_order")

    if not draw:
        st.caption("Nobody's run the draw yet. This is a single random weighted pick without "
                   "replacement, live — refresh-proof once it's run (saved immediately).")
        if st.button("Run the lottery", type="primary"):
            drawn = lottery.draw_order(weights)
            record = {"season": SEASON, "weights": weights, "tiers": tiers,
                      "draw_order": drawn, "slot_picks": {}}
            lottery.save_record(record, SEASON)
            st.rerun()
        return

    st.success("The lottery has been run — this order is locked in.")
    st.markdown("###### Selection order (1st choice → last)")
    rev = "".join(
        f'<div class="draw-row"><span class="pickno">{i+1}</span>'
        f'<div><div class="who">{config.manager_name(o)}</div>'
        f'<div class="sub">{tiers.get(o, {}).get("tier", "")} · {weights.get(o, "?")} balls</div></div></div>'
        for i, o in enumerate(draw)
    )
    st.markdown(f'<div class="draw-list">{rev}</div>', unsafe_allow_html=True)

    st.markdown("###### Pick your slot")
    st.caption("In the order above, each team picks their actual draft slot from what's left. "
               "Once all 10 are in, carry this order into next season's `config.yaml` "
               "`draft_order` when the new season starts.")
    picks: dict = dict(record.get("slot_picks", {}))
    taken_slots = set(picks.values())
    for i, o in enumerate(draw):
        name = config.manager_name(o)
        if o in picks:
            st.markdown(f"**#{i+1}. {name}** → Draft Slot **{picks[o]}** ✓")
            continue
        if i > 0 and draw[i-1] not in picks:
            st.markdown(f"#{i+1}. {name} — waiting on the picks ahead.")
            break
        avail = [s for s in range(1, len(draw) + 1) if s not in taken_slots]
        c1, c2 = st.columns([3, 1])
        choice = c1.selectbox(f"#{i+1}. {name} picks their slot", avail, key=f"lottery_slot_{o}")
        if c2.button("Confirm", key=f"lottery_confirm_{o}"):
            picks[o] = choice
            record["slot_picks"] = picks
            lottery.save_record(record, SEASON)
            st.rerun()
        break

    if len(picks) == len(draw):
        st.balloons()
        st.markdown("###### Final draft order")
        final_rows = "".join(
            f'<tr><td class="rk">{slot}</td><td class="pl">{config.manager_name(o)}</td></tr>'
            for o, slot in sorted(picks.items(), key=lambda kv: kv[1])
        )
        st.markdown('<div class="neonwrap"><table class="lb"><thead>'
                    '<tr><th>Slot</th><th>Team</th></tr></thead><tbody>'
                    + final_rows + '</tbody></table></div>', unsafe_allow_html=True)

    if st.button("Reset the lottery (redo)", help="Clears the draw and any slot picks made so far."):
        lottery.save_record({}, SEASON)
        st.rerun()


def render_roster_needs() -> None:
    st.markdown('<h2 class="two-tone">Roster <span class="g">Needs</span></h2>', unsafe_allow_html=True)
    st.caption("After likely keepers, the starting spots each team still has to draft. "
               "green = set · amber = one short · red = multiple holes.")
    from collections import Counter
    slots = starter_slots()
    need = Counter(s for s in slots if s in ("QB", "RB", "WR", "TE"))
    n_start = len([s for s in slots])
    cols_pos = ["QB", "RB", "WR", "TE"]

    def cell(have, req):
        gap = req - have
        bg = "#1c9b63" if gap <= 0 else ("#d98a00" if gap == 1 else "#b3235a")
        return (f'<td class="num"><span style="background:{bg};color:#fff;padding:2px 9px;'
                f'border-radius:6px;">{have}/{req}</span></td>')

    body = []
    for o in MANAGERS:
        kr = team_keeper_rows(o)
        pc = Counter(r["Pos"] for r in kr)
        filled, flex_left = 0, sum(1 for s in slots if s == "FLEX")
        for p in ("QB", "RB", "WR", "TE"):
            use = min(pc.get(p, 0), need.get(p, 0))
            filled += use
            overflow = pc.get(p, 0) - use
            if p in ("RB", "WR", "TE"):
                take = min(overflow, flex_left)
                filled += take
                flex_left -= take
        cells = "".join(cell(pc.get(p, 0), need.get(p, 0)) for p in cols_pos)
        body.append(f'<tr><td class="pl">{config.manager_name(o)}</td>{cells}'
                    f'<td class="num">{filled}/{n_start}</td></tr>')
    head = ('<tr><th>Team</th>' + "".join(f"<th>{p}</th>" for p in cols_pos)
            + '<th>Starters&nbsp;Set</th></tr>')
    st.markdown('<div class="neonwrap"><table class="lb"><thead>' + head
                + '</thead><tbody>' + "".join(body) + '</tbody></table></div>',
                unsafe_allow_html=True)
    st.caption(f"Each cell = keepers / starters needed at that position ({dict(need)}). "
               "Starters Set counts FLEX filled by extra RB/WR/TE.")


@st.cache_data(ttl=86400 * 7, show_spinner=False)
def _season_stats(yr: int) -> dict:
    """player_id -> season stat line (pos_rank_ppr...). Disk-cached + resilient so a
    flaky/slow fetch never blocks the page (this machine's urllib3 can hang)."""
    import json as _json
    import requests
    p = config.DATA_DIR / f"cache_stats_{yr}.json"
    if p.exists():
        try:
            return _json.loads(p.read_text())
        except Exception:  # noqa: BLE001
            pass
    try:
        r = requests.get(f"https://api.sleeper.app/v1/stats/nfl/regular/{yr}",
                         headers={"User-Agent": "babies-and-boomer/1.0"}, timeout=15)
        r.raise_for_status()
        data = r.json() or {}
    except Exception:  # noqa: BLE001
        return {}
    try:
        p.write_text(_json.dumps(data))
    except Exception:  # noqa: BLE001
        pass
    return data


@st.cache_data(ttl=3600, show_spinner="Grading old keeper calls…")
def build_keeper_hitrate():
    thresh = {"QB": 12, "RB": 24, "WR": 30, "TE": 12}
    stats = {}
    per_owner, decisions = {}, []
    for yr in range(SEASON - 3, SEASON):
        ss = stats.get(yr) or _season_stats(yr)
        stats[yr] = ss
        for oid, picks in storage.load(yr).items():
            for s in picks:
                pid = s.get("player_id")
                if not pid:
                    continue
                pos = H.player_meta(pid).position
                if pos not in thresh:
                    continue
                pr = (ss.get(str(pid)) or {}).get("pos_rank_ppr")
                if pr is None:
                    continue
                hit = pr <= thresh[pos]
                d = per_owner.setdefault(oid, {"hit": 0, "tot": 0})
                d["hit"] += 1 if hit else 0
                d["tot"] += 1
                decisions.append({"owner": oid, "season": yr,
                                  "name": s.get("player_name") or H.player_meta(pid).name,
                                  "pos": pos, "fin": int(pr), "hit": hit})
    return per_owner, decisions


def render_keeper_hitrate() -> None:
    st.markdown('<h2 class="two-tone">Keeper <span class="g">Hit-Rate</span></h2>', unsafe_allow_html=True)
    st.caption("Did past keepers pay off? A keep \"hits\" if the player finished a "
               "startable positional rank that season (QB/TE top-12, RB top-24, WR top-30).")
    per_owner, decisions = build_keeper_hitrate()
    if not decisions:
        st.info("No prior keeper seasons on record yet (or season stats unavailable).")
        return
    rows = []
    for oid, d in sorted(per_owner.items(), key=lambda kv: -(kv[1]["hit"] / max(1, kv[1]["tot"]))):
        rate = d["hit"] / max(1, d["tot"])
        rows.append(f'<tr><td class="pl">{config.manager_name(oid)}</td>'
                    f'<td class="num">{d["hit"]}/{d["tot"]}</td>'
                    f'<td class="num" style="font-weight:700;color:{"#1c9b63" if rate>=.5 else "#b3235a"};">'
                    f'{rate*100:.0f}%</td></tr>')
    st.markdown('##### Manager hit-rate (last 3 seasons)')
    st.markdown('<table class="lb"><thead><tr><th>Manager</th><th>Hits</th><th>Rate</th>'
                '</tr></thead><tbody>' + "".join(rows) + '</tbody></table>', unsafe_allow_html=True)
    best = sorted(decisions, key=lambda x: x["fin"])[:6]
    worst = sorted([d for d in decisions if not d["hit"]], key=lambda x: -x["fin"])[:6]
    c1, c2 = st.columns(2)
    c1.markdown("##### Best keeper calls")
    c1.markdown("\n".join(
        f'- **{d["name"]}** ({d["pos"]}{d["fin"]}, {d["season"]}) · {config.manager_name(d["owner"]).split()[0]}'
        for d in best))
    c2.markdown("##### Coldest keeps")
    c2.markdown("\n".join(
        f'- **{d["name"]}** ({d["pos"]}{d["fin"]}, {d["season"]}) · {config.manager_name(d["owner"]).split()[0]}'
        for d in worst))


def render_superlatives() -> None:
    st.markdown('<h2 class="two-tone">Superlatives</h2>', unsafe_allow_html=True)
    cards = []

    def card(title, who, sub):
        cards.append(f'<div class="kcard"><h4>{title}</h4>'
                     f'<div class="who">{who}</div><div class="sub">{sub}</div></div>')

    lb = build_value_leaderboard(400)
    if not lb.empty:
        top = lb.sort_values("Value", ascending=False).iloc[0]
        card("Biggest Keeper Steal", top["Player"],
             f'{top["Team"]} · keep R{top["Cost Rd"]} vs ADP {top["ADP"]} (+{int(top["Value"])})')

    odds = build_championship_odds()
    if odds:
        card("Title Favorite", odds[0]["Team"], f'{odds[0]["Odds"]} · {odds[0]["Win %"]}%')

    if not season.current_week():
        # draft-capital superlatives only mean something before the draft
        cap = []
        for o in MANAGERS:
            nk = len(team_keeper_rows(o))
            p26 = sum(get_owned_for(SEASON).get(o, {}).values())
            cap.append((config.manager_name(o), max(0, p26 - nk), p26))
        allin = min(cap, key=lambda x: x[1])
        deep = max(cap, key=lambda x: x[2])
        card("Most All-In", allin[0], f'only {allin[1]} picks left to draft')
        card("Deepest War Chest", deep[0], f'{deep[2]} draft picks in {SEASON}')
    else:
        # in-season: what the games have actually said
        luck = get_luck()
        if luck:
            unl = min(luck, key=lambda r: r["luck"])
            card("Unluckiest", config.manager_name(unl["owner"]),
                 f'{unl["wins"]} wins on {unl["expected_wins"]:.1f} expected')
        best_wk = None
        for wk, games in (get_season_results() or {}).items():
            for g in games:
                for side in (g["home"], g["away"]):
                    o, pts = side.get("owner"), side.get("points")
                    if o and pts and (best_wk is None or pts > best_wk[2]):
                        best_wk = (o, wk, pts)
        if best_wk:
            card("Biggest Week", config.manager_name(best_wk[0]), f'{best_wk[2]:.1f} in week {best_wk[1]}')

    seasons, agg = build_record_book()
    # every manager tied at the top, not just the first one max() lands on
    top_t = max((a["titles"] for a in agg.values()), default=0)
    if top_t:
        tied = [o for o, a in agg.items() if a["titles"] == top_t]
        if len(tied) == 1:
            who = config.manager_name(tied[0])
        else:
            firsts = [config.manager_name(o).split()[0] for o in tied]
            who = ", ".join(firsts[:-1]) + " & " + firsts[-1]
        card("Most Titles", who,
             f'{top_t} title{"s" if top_t != 1 else ""}' + (" each" if len(tied) > 1 else ""))
    runner = max(agg.items(), key=lambda kv: (kv[1]["runner"], -kv[1]["titles"]))
    if runner[1]["runner"] and not runner[1]["titles"]:
        card("Always a Bridesmaid", config.manager_name(runner[0]),
             f'{runner[1]["runner"]} finals, 0 titles')
    best_rec = max(agg.items(), key=lambda kv: kv[1]["w"] / max(1, kv[1]["w"] + kv[1]["l"]))
    card("Best All-Time Record", config.manager_name(best_rec[0]),
         f'{best_rec[1]["w"]}-{best_rec[1]["l"]}')
    st.markdown('<div class="kcards">' + "".join(cards) + "</div>", unsafe_allow_html=True)


def _mock_rookie_factor() -> float:
    """Read the rookie premium straight from config.load() (always present) rather
    than a newer config.* function — so a stale cached config module on Streamlit
    Cloud (which doesn't reload on a hot rerun) can't AttributeError here."""
    try:
        return float(config.load().get("mock_draft_rookie_factor", 0.4))
    except (ValueError, TypeError):
        return 0.4


def build_mock_draft(rookie_factor: float | None = None) -> pd.DataFrame:
    """A full projected draft board: each team's likely KEEPERS occupy their pick
    slots, and every other pick is filled by the best available player (ADP with
    our league's rookie premium). Accounts for traded picks via the real board."""
    if rookie_factor is None:
        rookie_factor = _mock_rookie_factor()
    board = get_board()
    cells, rounds = board["cells"], board["rounds"]
    owner_to_roster = board["owner_to_roster"]

    # 1) Place each team's projected keepers onto a pick they OWN (their keeper
    #    cost round, or the nearest owned pick), marking those pick numbers.
    keeper_at = {}     # pick_no -> {player, pos, adp, owner}
    kept_ids, used = set(), set()
    for o in MANAGERS:
        rid = owner_to_roster.get(str(o))
        owned = {}     # round -> [pick_no]
        for (r, _slot), c in cells.items():
            if c["owner_roster"] == rid:
                owned.setdefault(r, []).append(c["pick_no"])
        for k in sorted(team_keeper_rows(o), key=lambda x: (x.get("Cost Rd") or 99)):
            kept_ids.add(str(k["_pid"]))
            rd = int(k.get("Cost Rd") or rounds)
            cand = [rd] + [rd - i for i in range(1, rd)] + [rd + i for i in range(1, rounds)]
            spot = next((pn for cr in cand for pn in owned.get(cr, []) if pn not in used), None)
            if spot is not None:
                used.add(spot)
                keeper_at[spot] = {"player": k["Player"], "pos": k["Pos"], "pid": str(k["_pid"]),
                                   "adp": k.get("ADP"), "owner": config.manager_name(o)}

    # 2) Available pool: ADP-ranked, keepers removed, league rookie premium applied.
    name_idx, pool, seen = get_name_index(), [], set()
    for _, ar in ADP_DF.iterrows():
        pos, rank = ar.get("position"), ar.get("consensus_rank")
        if pos not in ("QB", "RB", "WR", "TE") or pd.isna(rank):
            continue
        pid = name_idx.get(normalize_name(ar["name"]), "")
        if not pid or str(pid) in kept_ids or str(pid) in seen:
            continue
        seen.add(str(pid))
        rookie = _years_exp(pid) == 0
        pool.append((float(rank) * (rookie_factor if rookie else 1.0), str(pid),
                     ar["name"], pos, int(rank), rookie))
    pool.sort(key=lambda x: x[0])

    # 3) Walk the board in pick order; keeper cells = keepers, else next available.
    rows, pi = [], 0
    for (r, slot), c in sorted(cells.items(), key=lambda kv: kv[1]["pick_no"]):
        pn = c["pick_no"]
        base = {"Pick": pn, "Round": r, "Slot": slot, "Team": c["owner_name"]}
        if pn in keeper_at:
            k = keeper_at[pn]
            rows.append({**base, "_pid": k["pid"], "Player": k["player"], "Pos": k["pos"],
                         "ADP": k["adp"], "Rookie": False, "Keeper": True})
        elif pi < len(pool):
            _adj, pid, nm, pos, adp, rk = pool[pi]
            pi += 1
            rows.append({**base, "_pid": pid, "Player": nm, "Pos": pos,
                         "ADP": adp, "Rookie": rk, "Keeper": False})
    return pd.DataFrame(rows)


def _last_summer(what: str) -> None:
    """Once this year's draft is done, the pre-season pages are history: say
    so up top and point at the page that's about next year. Styled inline so
    it needs nothing new from theme.py."""
    if current_draft_done():
        st.markdown(
            '<div style="background:rgba(255,206,31,.14);border:1px solid var(--gold-d,#c99700);'
            'border-left:4px solid var(--gold-d,#c99700);border-radius:8px;padding:9px 12px;'
            'font-size:13px;line-height:1.5;margin:0 0 12px;color:var(--ink,#241a40);">'
            f'This is <b>{what}</b>, from before the {SEASON} draft. For next year, see '
            '<a href="?p=inseason&g=week&t=keepers" target="_self" '
            'style="color:var(--purple,#4b2d9f);font-weight:700;">'
            f'{SEASON + 1} Keepers &rarr;</a></div>', unsafe_allow_html=True)


def render_mock_draft() -> None:
    st.markdown('<h2 class="two-tone">Projected <span class="g">Draft</span></h2>', unsafe_allow_html=True)
    _last_summer("last summer's mock draft")
    st.caption("A full projected board: each team's likely keepers (locked in, declared + "
               "best by value) sit in their pick slots, and every other pick is the "
               "best available by consensus ADP with our league's rookie premium.")
    rf = _mock_rookie_factor()
    c1, c2 = st.columns([2, 1])
    with c1:
        rf = st.slider("Rookie premium (lower = rookies go higher)", 0.15, 1.0,
                       value=float(rf), step=0.05,
                       help="A rookie's draft rank = ADP rank × this. 1.0 = no premium.")
    df = build_mock_draft(rf)
    if df.empty:
        st.info("No ADP data yet — run `python scripts/refresh_adp.py`.")
        return
    only_rd = c2.selectbox("Show round", ["Full board (all rounds)", "First 3 rounds"]
                           + [f"Round {r}" for r in range(1, DRAFT_ROUNDS + 1)])
    if only_rd.startswith("Full board"):
        view = df
    elif only_rd == "First 3 rounds":
        view = df[df["Round"] <= 3]
    else:
        view = df[df["Round"] == int(only_rd.split()[1])]
    me = _me()
    if me:
        _mine = df[(df["Team"] == config.manager_name(me)) & (~df["Keeper"].astype(bool))].sort_values(["Round", "Slot"])
        if not _mine.empty:
            r0 = _mine.iloc[0]
            st.markdown(_bh("ink", "Projected draft · keepers in their slots, best available elsewhere",
                            f'{int(r0["Round"])}.{int(r0["Slot"]):02d}',
                            f'your first live pick — projected to land <b>{r0["Player"]}</b>',
                            photo=r0.get("_pid")), unsafe_allow_html=True)
    rows = []
    multi_round = view["Round"].nunique() > 1
    cur_round = None
    for _, r in view.iterrows():
        if multi_round and int(r["Round"]) != cur_round:
            cur_round = int(r["Round"])
            rows.append(f'<tr class="rd-sep"><td colspan="5">Round {cur_round}</td></tr>')
        keep = bool(r.get("Keeper"))
        tag = (' <span class="kept-badge">KEEP</span>' if keep
               else (' <span class="rk-badge">RK</span>' if r["Rookie"] else ""))
        adp = "" if (keep or not r["ADP"]) else r["ADP"]
        tr = ' class="kept"' if keep else ""
        rows.append(
            f'<tr{tr}><td class="rk">{int(r["Round"])}.{int(r["Slot"]):02d}</td>'
            f'<td class="pl">{theme.img_tag(r["_pid"])}{r["Player"]}{tag}</td>'
            f'<td class="pos"><span class="posdot p-{r["Pos"]}"></span>{r["Pos"]}</td>'
            f'<td>{r["Team"]}</td>'
            f'<td class="num">{adp}</td></tr>'
        )
    head = '<tr><th>Pick</th><th>Player</th><th>Pos</th><th>On the clock</th><th>ADP</th></tr>'
    st.markdown('<div class="neonwrap"><table class="lb lb-mock"><thead>' + head
                + '</thead><tbody>' + "".join(rows) + '</tbody></table></div>',
                unsafe_allow_html=True)
    st.caption("**KEEP** = a kept player (occupies that pick) · everyone else = projected "
               "pick by ADP. **RK** = rookie. Tune the rookie premium above to match "
               "how your league really values rookies.")


def render_my_keepers() -> None:
    st.markdown('<h3>Set Your <span class="g">Keepers</span></h3>', unsafe_allow_html=True)
    deadline, locked = keeper_lock()
    if locked:
        st.warning(f"Keeper submissions closed on **{deadline:%b %d, %Y · %-I:%M %p}**. "
                   "The board is final — selections are read-only.")
        _last_summer(f"the locked {SEASON} keeper board")
    elif deadline:
        st.caption(f"Submissions close **{deadline:%b %d, %Y · %-I:%M %p}**.")

    # Start on the team this device picked (masthead dropdown), if any.
    _names = list(NAME_TO_ID.keys())
    _mine = _me()
    _idx = _names.index(MANAGERS[_mine]["name"]) if _mine and MANAGERS[_mine]["name"] in _names else None
    name = st.selectbox("Who are you?", _names, index=_idx,
                        placeholder="Pick your name…")
    if not name:
        st.info("Select your name to load your roster.")
        return

    owner_id = NAME_TO_ID[name]

    if locked:
        saved = manager_submitted(owner_id)
        if not saved:
            st.info(f"{name} didn't submit any keepers before the deadline.")
            return
        st.markdown("##### Your locked keepers")
        kept_ids = {s.get("player_id") for s in saved}
        df = build_candidate_rows(owner_id)
        df = df[df["player_id"].isin(kept_ids)]
        render_contract_cards(name, df, show_title=False)
        return

    df = build_candidate_rows(owner_id)
    if df.empty:
        st.warning("No skill-position players found on your roster.")
        return
    render_contract_cards(name, df)

    saved = {s["player_id"]: s for s in manager_submitted(owner_id)}
    df["Keep"] = df["player_id"].map(lambda p: p in saved)
    df["Rookie Keeper"] = df["player_id"].map(
        lambda p: bool(saved.get(p, {}).get("is_rookie_keeper", False)))

    st.caption("Tick **Keep** for players you want to keep. Tick **Rookie Keeper** "
               "for career-long rookie keepers (kept at your last rounds, exempt from the 3-year clock).")
    edited = st.data_editor(
        df,
        key=f"editor_{owner_id}",
        hide_index=True,
        use_container_width=True,
        column_order=["Keep", "Rookie Keeper", "Photo", "Player", "Pos", "NFL",
                      "Keep Year", "Reg. Cost", "ADP Rank", "Orig. Rd", "Acq."],
        column_config={
            "player_id": None,
            "Eligible": None,
            "Photo": st.column_config.ImageColumn("", width="small"),
            "Keep": st.column_config.CheckboxColumn("Keep", width="small"),
            "Rookie Keeper": st.column_config.CheckboxColumn("Rookie Keeper", width="small"),
            "ADP Rank": st.column_config.NumberColumn("ADP Rank", help="Consensus overall ADP rank"),
            "Orig. Rd": st.column_config.NumberColumn("Orig. Rd", help="Round originally drafted"),
        },
        disabled=["Photo", "Player", "Pos", "NFL", "Keep Year", "Reg. Cost", "ADP Rank", "Orig. Rd", "Acq."],
    )

    # Ticking Rookie Keeper auto-keeps the player — no need to tick both.
    picked = edited[edited["Keep"] | edited["Rookie Keeper"]]

    st.markdown("##### Your keeper slip")
    st.caption("Tip: ticking **Rookie Keeper** keeps the player automatically — "
               "you don't need to also tick Keep.")

    items = []
    ineligible = []
    year2_choices = {}
    for _, r in picked.iterrows():
        pid = r["player_id"]
        is_rookie = bool(r["Rookie Keeper"])
        # A rookie keeper must have been drafted by THIS team in the player's
        # rookie season; a trade-acquired player can't be a rookie keeper.
        if is_rookie and not rookie_keeper_eligible(owner_id, pid):
            ineligible.append(
                f"**{r['Player']}** can't be a *rookie keeper* — you must have drafted "
                "them in their rookie season and held them since (this player was "
                "acquired by trade or not drafted by you as a rookie). Untick Rookie "
                "Keeper; keep them as a regular keeper if eligible."
            )
            continue
        prof = H.keeper_profile(owner_id, pid, SEASON)
        rank = adp_rank_for(r["Player"], r["Pos"])
        # Was a rookie keeper, now kept as a regular keeper. Under original_round
        # mode that costs their rookie draft round; the 3-year clock resets.
        from_rookie = ((not is_rookie) and _rookie_ledger_holds(owner_id, pid)
                       and not ever_regular_keeper(pid))
        if not is_rookie and not from_rookie:
            base = engine.compute(prof, adp_rank=rank, is_rookie_keeper=False)
            if not base.eligible:
                ineligible.append(f"**{r['Player']}** — {base.reason}")
                continue
            # Any keep year may now offer a choice (e.g. rule cost vs. cheaper ADP).
            opt_rounds = [o.round for o in base.options]
            if len([x for x in opt_rounds if x is not None]) > 1:
                labels = [o.label for o in base.options]
                ridx = opt_rounds.index(base.recommended_round) if base.recommended_round in opt_rounds else 0
                choice = st.radio(f"{r['Player']} — keeper cost (Year {base.keep_year})",
                                  labels, horizontal=True, index=ridx,
                                  key=f"cost_{owner_id}_{pid}")
                year2_choices[pid] = choice.split(" (")[0]
        items.append({
            "player_id": pid, "name": r["Player"], "position": r["Pos"],
            "is_rookie": is_rookie, "from_rookie": from_rookie, "profile": prof, "adp_rank": rank,
            "rookie_draft_round": rookie_draft_round(pid) if from_rookie else None,
            "year2_choice": year2_choices.get(pid),
        })

    costs = engine.allocate_keeper_costs(items, draft_rounds=DRAFT_ROUNDS,
                                         owned=owned_for(owner_id),
                                         rookie_owned=get_owned().get(owner_id))
    reg_items = [i for i in items if not i["is_rookie"]]
    rook_items = [i for i in items if i["is_rookie"]]

    summary = []
    for it in items:
        c = costs[it["player_id"]]
        summary.append({
            "Player": it["name"], "Pos": it["position"],
            "Type": "Rookie" if it["is_rookie"] else "Regular",
            "Keep Year": c.keep_year,
            "Cost": f"Round {c.recommended_round}" if c.recommended_round else c.recommended_label,
        })

    # Ownership eligibility: a keeper must cost a pick at its round or earlier (a
    # higher pick). allocate_keeper_costs flags anyone you can't actually keep.
    for it in items:
        c = costs[it["player_id"]]
        if not c.eligible or c.recommended_round is None:
            reason = c.reason or "no pick available to keep this player."
            ineligible.append(f"**{it['name']}** — {reason}")

    for msg in ineligible:
        st.error("Can't keep: " + msg)
    problems = []
    if len(reg_items) > MAX_REG:
        problems.append(f"Too many **regular** keepers: {len(reg_items)} (max {MAX_REG}).")
    if len(rook_items) > MAX_ROOKIE:
        problems.append(f"Too many **rookie** keepers: {len(rook_items)} (max {MAX_ROOKIE}).")

    if summary:
        st.dataframe(pd.DataFrame(summary), hide_index=True, use_container_width=True)
    st.caption(f"Regular: {len(reg_items)}/{MAX_REG} · Rookie: {len(rook_items)}/{MAX_ROOKIE}")
    for p in problems:
        st.warning(p)

    disabled = bool(problems or ineligible)
    if st.button("Save my keepers", type="primary", disabled=disabled):
        # Re-check server-side: the set must still be valid and the deadline open
        # (it could have passed, or another tab changed things, since page load).
        _, locked_now = keeper_lock()
        if locked_now:
            st.error("Submissions just closed — your changes weren't saved.")
        elif problems or ineligible:
            st.error("Fix the issues above before saving.")
        else:
            payload = []
            for it in items:
                c = costs[it["player_id"]]
                payload.append({
                    "player_id": it["player_id"], "player_name": it["name"], "position": it["position"],
                    "is_rookie_keeper": it["is_rookie"], "keep_year": c.keep_year,
                    "cost_choice": it.get("year2_choice"), "cost_round": c.recommended_round,
                })
            try:
                storage.save_manager_selections(owner_id, payload, SEASON)
                storage.append_log(owner_id, name, len(payload),
                                   dt.datetime.now().isoformat(timespec="seconds"), SEASON)
                st.success(f"Saved {len(payload)} keepers for {name}.")
            except Exception as e:  # noqa: BLE001
                st.error(f"Couldn't save — try again in a moment. ({type(e).__name__})")


_POS_COLOR = {"QB": "var(--gold-d)", "RB": "var(--purple-l)", "WR": "var(--cyan)", "TE": "var(--red)"}
# Same four hues as _POS_COLOR, as raw rgb() triples for building translucent
# cell-shading rgba() below (CSS can't tint a var() color with an alpha).
_POS_RGB = {"QB": "201,151,0", "RB": "122,91,216", "WR": "35,144,192", "TE": "214,51,108"}


def _clean_pos(pos) -> str:
    """A stray NaN (a consensus-ADP row with no position for some
    source combination) stored straight into a logged pick renders as the
    literal string "nan" otherwise — pandas/JSON round-trip a float NaN
    right through an f-string. Anything that isn't a real position string
    becomes "", not text."""
    return pos if isinstance(pos, str) and pos.upper() in _POS_COLOR else ""


def _pos_span(pos: str) -> str:
    """A player's position, colored to match the posdot convention used
    everywhere else (ADP tables, contract cards) — lets a positional run
    jump out while scanning the draft grid instead of every filled cell
    reading as the same flat color."""
    pos = _clean_pos(pos)
    if not pos:
        return ""
    return f'<span style="font-weight:700;color:{_POS_COLOR[pos]};">{pos}</span>'


def _pos_cell_style(pos: str) -> str:
    """Shade a filled draft-grid cell by the position drafted — the same
    hues as _pos_span, now as the cell's own background/ring instead of
    just the position label, so a positional run is visible at a glance
    across the whole grid, not just on close reading."""
    rgb = _POS_RGB.get(_clean_pos(pos))
    if not rgb:
        return ""
    return f'background:rgba({rgb},.16);box-shadow:inset 0 0 0 1px rgba({rgb},.45);color:var(--ink);'


def _dbplayer_html(pid: str, name: str, pos: str, extra: str = "") -> str:
    """Small headshot + stacked name/position, the same treatment headshots
    already get everywhere else on the site (leaderboards, ADP, contract
    cards) — just sized down for the draft grid's tight cells. No pid (a
    D/ST or kicker pick, which the ADP/name index doesn't resolve) just
    skips the photo rather than showing a broken image. `extra` (a rookie-
    keeper badge, a cross-team owner tag) rides along in the text stack."""
    img = theme.img_tag(pid, cls="hs-sm") if pid else ""
    return (f'<div class="dbplayer">{img}<div class="dbplayer-txt">'
            f'<b>{name}</b><span class="pos">{_pos_span(pos)}{extra}</span></div></div>')


def _board_cell_html(c: dict, keepers: list) -> str:
    pick = f'<span class="dbpick">#{c["pick_no"]}</span>'
    if keepers:
        conflict = False
        parts = []
        for k in keepers:
            rk = ' <span class="rk-badge">RK</span>' if k.get("is_rookie_keeper") else ""
            # Keeper on an acquired pick (not their own column) -> tag the owner.
            tag = "" if k.get("_home") else f' <span style="font-size:9px;">({k.get("_owner_short","")})</span>'
            parts.append(_dbplayer_html(k.get("player_id", ""), k["player_name"],
                                        k.get("position", ""), rk + tag))
            conflict = conflict or k.get("_conflict")
        names = "".join(parts)
        if conflict:
            return (f'<td class="dbcell db-conflict">{pick}{names}'
                    f'<span style="font-size:9px;">no pick this round</span></td>')
        style = _pos_cell_style(keepers[0].get("position", ""))
        return f'<td class="dbcell" style="{style}">{pick}{names}</td>'
    if c["traded"]:
        return (f'<td class="dbcell db-traded">{pick}<br><b>{c["owner_short"]}</b><br>'
                f'<span style="font-size:9px;">◄ {c["base_short"]}</span></td>')
    return f'<td class="dbcell db-base">{pick}<br>{c["owner_short"]}</td>'


@st.cache_data(ttl=1800, show_spinner="Setting the line…")
def build_championship_odds():
    """A for-fun Vegas-style title line. Rosters reset at the draft, so the only
    thing that carries over is each team's KEEPERS — the model blends three
    seasons of results with keeper strength (talent retained) and keeper value
    (draft capital saved), then converts to win probabilities and American odds
    with a bookmaker's vig."""
    from kreeper import sleeper

    chain = sleeper.league_chain(LEAGUE["sleeper_league_id"])
    completed = [c["season"] for c in chain if c["season"] != SEASON]
    recency = dict(zip(sorted(completed, reverse=True), [0.5, 0.3, 0.2, 0.1, 0.05]))

    hist = {o: 0.0 for o in MANAGERS}       # recency-weighted win %
    record = {o: [0, 0] for o in MANAGERS}  # aggregate W, L over completed seasons
    for c in chain:
        if c["season"] not in recency:
            continue
        wt = recency[c["season"]]
        for r in sleeper.get_rosters(c["league_id"]):
            o = str(r.get("owner_id"))
            if o not in hist:
                continue
            stt = r.get("settings", {}) or {}
            w, l = stt.get("wins", 0) or 0, stt.get("losses", 0) or 0
            hist[o] += wt * (w / max(1, w + l))
            record[o][0] += w
            record[o][1] += l

    # Keeper-based strength: only the players a team can carry over matter. Take
    # each team's most valuable eligible keepers (their likely keep set) and
    # measure the talent retained (ADP) and the draft capital saved (value).
    lb = build_value_leaderboard(400)
    keep_n = MAX_REG + MAX_ROOKIE
    pos_cap = position_keeper_caps()
    talent, kcap, best = {}, {}, {}
    for o in MANAGERS:
        team = lb[lb["Team"] == config.manager_name(o)]
        sel = _select_keepers(team, keep_n, pos_cap)  # realistic keep set (no 2 QB/TE)
        talent[o] = float(sum(max(0, 260 - int(r["ADP"])) for r in sel))
        kcap[o] = float(sum(r["Value"] for r in sel))
        best[o] = [r["Player"] for r in sel[:3]]

    def _z(d):
        v = list(d.values())
        m = sum(v) / len(v)
        sd = (sum((x - m) ** 2 for x in v) / len(v)) ** 0.5 or 1.0
        return {k: (x - m) / sd for k, x in d.items()}

    hz, tz, vz = _z(hist), _z(talent), _z(kcap)
    power = {o: 0.35 * hz[o] + 0.40 * tz[o] + 0.25 * vz[o] for o in MANAGERS}

    T = 1.05  # temperature: lower = bigger favorites, higher = more parity
    exps = {o: math.exp(power[o] / T) for o in power}
    tot = sum(exps.values())
    fair = {o: exps[o] / tot for o in power}
    keeprank = {o: i + 1 for i, o in enumerate(sorted(talent, key=talent.get, reverse=True))}
    # Once games are played the win shares come from the playoff model (the
    # rest of the season, then the bracket) — the same numbers as Standings
    # and the Playoffs page. Before kickoff the keeper line above stands.
    sim = get_title_odds()["teams"]
    if sim:
        fair = {o: sim.get(o, {}).get("title_pct", 0.0) / 100 for o in fair}

    def american(p):
        p = min(0.95, max(0.01, p * 1.16))  # ~16% overround (the house edge)
        return f"-{round(p / (1 - p) * 100)}" if p >= 0.5 else f"+{round((1 - p) / p * 100)}"

    rows = []
    for o in sorted(fair, key=fair.get, reverse=True):
        rows.append({
            "Team": config.manager_name(o),
            "Odds": american(fair[o]) if fair[o] > 0 or not sim else "OUT",  # eliminated
            "Win %": round(fair[o] * 100, 1),
            "Record": f"{record[o][0]}-{record[o][1]}",
            "KeeperRk": keeprank[o],
            "KeepVal": round(kcap[o]),
            "Best": best[o],
        })
    return rows


@st.cache_data(ttl=900, show_spinner="Simulating the rest of the season…")
def get_playoff_outlook(me):
    return playoffs.outlook(me=me)


@st.cache_data(ttl=900, show_spinner=False)
def get_title_odds() -> dict:
    """One playoff model for every odds table: {"source", "teams"} where teams
    is {owner: {playoff_pct, title_pct, avg_seed|None}}.

    source "sim": regular-season weeks remain — the Playoffs page's sim plays
    them out on the real schedule, then the bracket. source "bracket": the
    regular season is over and Sleeper's winners bracket is set — the bracket
    is played from where it stands (decided matches kept). None: no games yet
    or nothing to play (the pre-season keeper line stands in)."""
    if not season.current_week():
        return {"source": None, "teams": {}}
    try:
        out = get_playoff_outlook(None)
    except Exception:  # noqa: BLE001
        return {"source": None, "teams": {}}
    sim = (out.get("sim") or {}).get("teams") or {}
    if sim and all("title_pct" in v for v in sim.values()):
        return {"source": "sim", "teams": sim}
    try:
        lid = LEAGUE["sleeper_league_id"]
        r2o = {int(r["roster_id"]): str(r.get("owner_id")) for r in sleeper.get_rosters(lid) or []}
        bracket = sleeper.get_winners_bracket(lid) or []
        pct = playoffs.bracket_title_odds(out.get("teams") or {}, bracket, r2o,
                                          (out.get("settings") or {}).get("round_weeks") or [1])
    except Exception:  # noqa: BLE001
        pct = {}
    if not pct:
        return {"source": None, "teams": {}}
    # seeds straight off round one of a fixed 4-team bracket (1v4, 2v3)
    seeds = {}
    r1 = sorted((m for m in bracket if m.get("r") == 1 and m.get("t1") and m.get("t2")), key=lambda m: m["m"])
    if len(r1) == 2:
        order = [r1[0]["t1"], r1[1]["t1"], r1[1]["t2"], r1[0]["t2"]]
        seeds = {r2o.get(int(rid)): i + 1 for i, rid in enumerate(order)}
    in_bracket = {r2o.get(int(m[k])) for m in bracket for k in ("t1", "t2") if m.get(k)}
    teams = {o: {"playoff_pct": 100 if o in in_bracket else 0, "title_pct": pct.get(o, 0.0),
                 "avg_seed": seeds.get(o)} for o in (out.get("teams") or {})}
    return {"source": "bracket", "teams": teams}


@st.cache_data(ttl=3600, show_spinner=False)
def get_playoff_slate(me, season, week, slots, weeks):
    return playoffs.playoff_slate(LEAGUE["sleeper_league_id"], season, week, me, list(slots), list(weeks))


def render_playoffs() -> None:
    """The Draft Room's Playoffs tab: the rest of the season 10,000 times on the
    real schedule — your seed spread, win % each week, the biggest game, the
    league table and your starters' playoff-week matchups."""
    st.markdown(theme.section_head('Playoff <span class="g">Picture</span>', '10,000 simulations',
                                   page=True), unsafe_allow_html=True)
    me = _me()
    out = get_playoff_outlook(me)
    slate = None
    if me and out["settings"]["playoff_weeks"]:
        try:
            slate = get_playoff_slate(me, out["season"], out["week"], tuple(out["settings"]["slots"]),
                                      tuple(out["settings"]["playoff_weeks"]))
        except Exception:  # noqa: BLE001 — a schedule hiccup must not take the page down
            slate = {"rows": []}
    playoffs_view.render(out, me, config.manager_name, slate,
                         pick_team_hint="Pick your team from the masthead to see where you finish, "
                                        "your win % each week and the game that matters most.")


def render_odds() -> None:
    st.markdown(f'<h2 class="two-tone">{SEASON} <span class="g">Title Odds</span></h2>', unsafe_allow_html=True)
    src = get_title_odds()["source"]
    st.caption("For fun — a Vegas-style line, juice included. Not a real sportsbook. "
               + ("From the playoff sim: the rest of the season and the bracket, 10,000 times."
                  if src == "sim" else
                  "From the bracket as it stands, played out 10,000 times."
                  if src == "bracket" else
                  "Pre-season: rosters reset at the draft, so this prices each team on what "
                  "carries over — three seasons of results plus keeper strength and value."))
    rows = build_championship_odds()
    body = []
    n = len(rows)
    for i, r in enumerate(rows):
        tag = ('<span class="kept-badge">FAVORITE</span>' if i == 0 else
               ('<span class="rk-badge">LONGSHOT</span>' if i >= n - 2 else ""))
        keepers = ", ".join(r["Best"][:3]) or "—"
        body.append(
            f'<tr><td class="rk">{i+1}</td>'
            f'<td class="pl">{r["Team"]} {tag}</td>'
            f'<td class="num" style="font-family:var(--font-display);font-weight:600;font-size:17px;color:var(--purple);">{r["Odds"]}</td>'
            f'<td class="num">{r["Win %"]}%</td>'
            f'<td class="num">{r["Record"]}</td>'
            f'<td class="num">{r["KeeperRk"]}/{n}</td>'
            f'<td class="num">{r["KeepVal"]:+d}</td>'
            f'<td style="font-size:12px;opacity:.85;">{keepers}</td></tr>'
        )
    head = ('<tr><th>#</th><th>Team</th><th>Odds</th><th>Win&nbsp;%</th>'
            '<th>3-Yr&nbsp;W-L</th><th>Keeper&nbsp;Rk</th><th>Keeper&nbsp;Value</th>'
            '<th>Top Keepers</th></tr>')
    st.markdown('<div class="neonwrap"><table class="lb lb-odds"><thead>' + head
                + '</thead><tbody>' + "".join(body) + '</tbody></table></div>',
                unsafe_allow_html=True)
    st.caption("Odds = how the model prices each team to win it all (American "
               "format: −150 = favorite, +600 = longshot). Keeper Rk = strength of "
               "your kept players by ADP (1 = best core) · Keeper Value = draft "
               "rounds gained by your best keepers.")


def _keeper_cell_map(board: dict) -> dict:
    """Overlay submitted keepers onto a pick the team OWNS that round —
    preferring their own column, then an acquired pick's slot. So two
    keepers at the same round (when the team owns two of that pick) split
    across both cells instead of stacking. Each cell is used at most once.
    Shared by the static Draft Board and the live draft board — both need
    to know which cells are already spoken for by a keeper."""
    from collections import defaultdict
    cells = board["cells"]
    data = draft_keepers()
    owner_to_slot = board["owner_to_slot"]
    owner_to_roster = board["owner_to_roster"]
    owned_slots = defaultdict(list)  # (round, roster_id) -> [slots that roster owns]
    for (r, slot), c in cells.items():
        owned_slots[(r, c["owner_roster"])].append(slot)

    keeper_cell: dict = {}
    used_cells: set = set()
    for owner_id, picks in data.items():
        roster = owner_to_roster.get(str(owner_id))
        own_slot = owner_to_slot.get(str(owner_id))
        if roster is None:
            continue
        short = config.manager_name(owner_id).split()[0]
        for s in sorted(picks, key=lambda x: (x.get("cost_round") or 99)):
            rd = s.get("cost_round")
            if not rd:
                continue
            rd = int(rd)
            cands = sorted(owned_slots.get((rd, roster), []),
                           key=lambda sl: (sl != own_slot, sl))
            placed = next((sl for sl in cands if (rd, sl) not in used_cells), None)
            conflict = placed is None
            if placed is None:
                placed = own_slot  # team owns no pick this round — flag it
            used_cells.add((rd, placed))
            entry = dict(s)
            entry["_owner_short"] = short
            entry["_home"] = placed == own_slot
            entry["_conflict"] = conflict
            keeper_cell.setdefault((rd, placed), []).append(entry)
    return keeper_cell


def render_draft_board() -> None:
    st.markdown(f'<h3>{SEASON} <span class="g">Draft Board</span></h3>', unsafe_allow_html=True)
    try:
        board = get_board()
    except Exception as e:  # noqa: BLE001
        st.error(f"Couldn't load the draft board from Sleeper: {e}")
        return

    if not board["order_set"]:
        st.caption("Draft order isn't set in Sleeper yet — slots show in default roster "
                   "order and will update automatically once the commissioner sets it. "
                   "Traded picks are already reflected.")

    teams, rounds, cells = board["teams"], board["rounds"], board["cells"]
    keeper_cell = _keeper_cell_map(board)
    me = _me()
    _rid = board.get("owner_to_roster", {}).get(str(me)) if me else None
    if _rid is not None:
        _mine = sorted(c["pick_no"] for c in cells.values() if c["owner_roster"] == _rid)
        _rounds = {r for (r, _sl), c in cells.items() if c["owner_roster"] == _rid}
        _missing = [r for r in range(1, rounds + 1) if r not in _rounds]
        _kept = sum(1 for (r, sl), ks in keeper_cell.items() if cells[(r, sl)]["owner_roster"] == _rid for _k in ks)
        st.markdown(_bh("ink", f"{SEASON} draft · {teams} teams · {rounds} rounds", str(len(_mine)),
                        "picks you hold" + (f" — first at <b>#{_mine[0]}</b>" if _mine else "")
                        + (f", {_kept} spent on keepers" if _kept else "")
                        + (f" · no R{', R'.join(map(str, _missing))}" if _missing else "")),
                    unsafe_allow_html=True)
    html = ['<div class="neonwrap"><table class="dboard">']
    html.append('<tr><th style="width:32px;">Rd</th>')
    for slot in range(1, teams + 1):
        html.append(f'<th>{slot}. {board["slot_team"][slot].split()[0]}</th>')
    html.append("</tr>")
    for r in range(1, rounds + 1):
        html.append("<tr>")
        html.append(f'<td class="dbcell db-rd">{r}</td>')
        for slot in range(1, teams + 1):
            html.append(_board_cell_html(cells[(r, slot)], keeper_cell.get((r, slot))))
        html.append("</tr>")
    html.append("</table></div>")
    st.markdown("".join(html), unsafe_allow_html=True)
    st.markdown(
        '<p style="font-size:14px;color:var(--muted);">'
        'A shaded cell is a locked-in keeper, colored by position — '
        f'{_pos_span("QB")} &middot; {_pos_span("RB")} &middot; {_pos_span("WR")} &middot; {_pos_span("TE")} '
        '(a name in parentheses = kept on a pick acquired via trade) &middot; '
        '<span style="display:inline-block;width:9px;height:9px;background:rgba(255,206,31,.6);'
        'margin-right:5px;"></span>traded pick (new owner, &#9666; original owner) &middot; plain cell = pick owner. '
        "Keepers appear here for everyone as soon as they're saved.</p>",
        unsafe_allow_html=True,
    )


def _live_cell_html(c: dict, keepers: list, live: dict, is_onclock: bool) -> str:
    if keepers:
        return _board_cell_html(c, keepers)
    pick = f'<span class="dbpick">#{c["pick_no"]}</span>'
    # Traded picks get the same small "◄ original owner" tag as the static
    # Draft Board, so it's obvious a slot changed hands even once it's filled.
    trade_tag = (f'<span class="dbtrade">&#9666; {c["base_short"]}</span>'
                 if c.get("traded") else "")
    if live:
        pos = live.get("position") or ""
        nfl = f' · {live["nfl"]}' if live.get("nfl") else ""
        style = _pos_cell_style(pos)
        player = _dbplayer_html(live.get("player_id", ""), live["player_name"], pos, nfl)
        return f'<td class="dbcell" style="{style}">{pick}{player}{trade_tag}</td>'
    cls = "dbcell db-open db-onclock" if is_onclock else "dbcell db-open"
    return (f'<td class="{cls}">{pick}<br><span style="font-size:9px;">{c["owner_short"]}</span>'
            f'<br>{trade_tag}</td>')


def _live_draft_body() -> None:
    """The auto-refreshing half of the live draft board — grid, on-the-clock
    banner, and the pick-entry form. Wrapped in st.fragment(run_every=...)
    by render_live_draft() so every open tab picks up new picks on its own,
    no manual refresh needed."""
    try:
        board = get_board()
    except Exception as e:  # noqa: BLE001
        st.error(f"Couldn't load the draft board from Sleeper: {e}")
        return

    teams, rounds, cells = board["teams"], board["rounds"], board["cells"]
    keeper_cell = _keeper_cell_map(board)
    record = live_draft.load_record(SEASON)
    picks: dict = record.get("picks", {})

    ordered = sorted(cells.items(), key=lambda kv: kv[1]["pick_no"])
    open_slots = [(r, slot, c) for (r, slot), c in ordered
                  if (r, slot) not in keeper_cell and str(c["pick_no"]) not in picks]
    onclock = open_slots[0] if open_slots else None
    on_deck = open_slots[1:4]  # next few picks, for the "on deck" preview

    total_picks = teams * rounds
    made = len(keeper_cell) + len(picks)

    # A chime for everyone watching (not just whoever logged the pick) —
    # each browser tab tracks the last pick count it saw in its own
    # session_state, so a jump on this auto-refresh (someone else's pick
    # landed) or right after this tab's own "Log pick" both fire it once.
    # Browsers block audio before any user gesture on the page, so the
    # very first chime of a session may be silent until someone taps
    # something — routine after that.
    #
    # The chime iframe is rendered on EVERY rerun (height 0), not just when a
    # pick lands: inserting a brand-new component element mid-page makes the
    # browser re-layout and jump the viewer to the top of the page every
    # time someone picked. A slot that's always there just swaps content.
    last_seen = st.session_state.get("ld_seen_picks")
    play = st.session_state.get("ld_sound", True) and last_seen is not None and made > last_seen
    components.html(
        "<script>(function(){"
        f"if(!{'true' if play else 'false'}) return;"
        "try{"
        "const ctx = new (window.AudioContext || window.webkitAudioContext)();"
            "function tone(freq, start, dur){"
            "  const o = ctx.createOscillator(), g = ctx.createGain();"
            "  o.type = 'sine'; o.frequency.value = freq;"
            "  g.gain.setValueAtTime(0.0001, ctx.currentTime + start);"
            "  g.gain.exponentialRampToValueAtTime(0.3, ctx.currentTime + start + 0.02);"
            "  g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + start + dur);"
            "  o.connect(g); g.connect(ctx.destination);"
            "  o.start(ctx.currentTime + start); o.stop(ctx.currentTime + start + dur + 0.05);"
            "}"
        "tone(660, 0, 0.12); tone(880, 0.11, 0.2);"
        "}catch(e){}"
        "})();</script>",
        height=0,
    )
    st.session_state["ld_seen_picks"] = made

    if onclock:
        r, slot, c = onclock
        # The CELL's current owner, not the slot's base/column owner — a pick
        # traded away from the slot's original team must show the new owner.
        team = c["owner_name"]
        trade_note = (f' <span style="font-size:12px;color:var(--gold-d);font-weight:400;">'
                      f'(traded from {c["base_short"]})</span>' if c.get("traded") else "")
        deck_html = ""
        if on_deck:
            names = " &rarr; ".join(f'<b>{dr[2]["owner_name"]}</b>' for dr in on_deck)
            deck_html = f'<div class="meta">On deck: {names}</div>'
        st.markdown(
            f'<div class="ld-clock"><div><div class="who">On the clock: {team}{trade_note}</div>'
            f'<div class="meta">Round {r}, Pick {c["pick_no"]} (slot {slot})</div>'
            f'{deck_html}</div>'
            f'<div class="badge">{made}/{total_picks} picks in</div></div>',
            unsafe_allow_html=True,
        )

        st.markdown("##### Log the pick")
        kept_names = {normalize_name(s.get("player_name", ""))
                      for ps in submitted_keepers().values() for s in ps}
        live_names = {normalize_name(p.get("player_name", "")) for p in picks.values()}
        taken = kept_names | live_names

        pool = ADP_DF[~ADP_DF["name_key"].isin(taken)] if not ADP_DF.empty else ADP_DF
        pool = pool.sort_values("name")

        if pool.empty:
            st.info("No undrafted players left.")
        else:
            # A single searchable dropdown — Streamlit's own selectbox already
            # filters its options as you type, so there's no need for a
            # separate search box feeding a second "matches" box.
            options = {f'{row["name"]} — {row["position"]}': row for _, row in pool.iterrows()}
            choice = st.selectbox("Search player", list(options.keys()), key="ld_choice", index=None,
                                  placeholder="Start typing a name…")
            if choice and st.button("Log pick", type="primary", key="ld_log"):
                row = options[choice]
                name_idx = get_name_index()
                pid = name_idx.get(normalize_name(row["name"]), "")
                nfl = (H.players.get(pid, {}) or {}).get("team") if pid else ""
                picks[str(c["pick_no"])] = {
                    "player_id": pid, "player_name": row["name"],
                    "position": row["position"] if pd.notna(row["position"]) else "",
                    "nfl": nfl or "",
                }
                record["picks"] = picks
                record["season"] = SEASON
                try:
                    live_draft.save_record(record, SEASON)
                    st.session_state.pop("ld_choice", None)
                    st.rerun(scope="fragment")
                except Exception as e:  # noqa: BLE001
                    st.error("Couldn't save this pick — GitHub is throttling writes right now. "
                             "Jot it down and log it again in a few minutes; the board itself "
                             f"stays live. ({type(e).__name__})")
    else:
        st.success(f"All {total_picks} picks are in — the draft is complete.")

    html = ['<div class="neonwrap"><table class="dboard">']
    html.append('<tr><th style="width:32px;">Rd</th>')
    for slot in range(1, teams + 1):
        html.append(f'<th>{slot}. {board["slot_team"][slot].split()[0]}</th>')
    html.append("</tr>")
    for r in range(1, rounds + 1):
        html.append("<tr>")
        html.append(f'<td class="dbcell db-rd">{r}</td>')
        for slot in range(1, teams + 1):
            c = cells[(r, slot)]
            live = picks.get(str(c["pick_no"]))
            is_onclock = onclock is not None and onclock[0] == r and onclock[1] == slot
            html.append(_live_cell_html(c, keeper_cell.get((r, slot)), live, is_onclock))
        html.append("</tr>")
    html.append("</table></div>")
    st.markdown("".join(html), unsafe_allow_html=True)

    export_rows = []
    for (r, slot), c in sorted(cells.items(), key=lambda kv: kv[1]["pick_no"]):
        ks = keeper_cell.get((r, slot))
        live_pick = picks.get(str(c["pick_no"]))
        base = {
            "Pick": c["pick_no"], "Round": r, "Slot": slot,
            "Team": c["owner_name"],
            "Traded From": c["base_short"] if c.get("traded") else "",
        }
        if ks:
            for k in ks:
                export_rows.append({**base,
                    "Type": "Rookie Keeper" if k.get("is_rookie_keeper") else "Keeper",
                    "Player": k["player_name"], "Pos": k.get("position", ""), "NFL": ""})
        elif live_pick:
            export_rows.append({**base, "Type": "Live Pick",
                "Player": live_pick["player_name"],
                "Pos": _clean_pos(live_pick.get("position", "")),
                "NFL": live_pick.get("nfl", "")})
        else:
            export_rows.append({**base, "Type": "", "Player": "", "Pos": "", "NFL": ""})
    st.download_button(
        "Download draft results (CSV)",
        pd.DataFrame(export_rows).to_csv(index=False),
        file_name=f"babies_and_boomer_draft_{SEASON}.csv", mime="text/csv",
        key="ld_export",
    )

    if picks:
        st.markdown("##### Recent picks")
        recent = sorted(picks.items(), key=lambda kv: -int(kv[0]))[:8]
        for pn, p in recent:
            col1, col2 = st.columns([5, 1])
            col1.markdown(
                f'<div class="ld-recent-row"><span class="pk">#{pn}</span>'
                f'<span class="nm">{p["player_name"]}</span>'
                f'<span style="color:var(--muted);font-size:11px;">{p.get("position","")}</span></div>',
                unsafe_allow_html=True,
            )
            if col2.button("Undo", key=f"ld_undo_{pn}"):
                picks.pop(pn, None)
                record["picks"] = picks
                try:
                    live_draft.save_record(record, SEASON)
                    st.rerun(scope="fragment")
                except Exception as e:  # noqa: BLE001
                    st.error(f"Couldn't undo right now — GitHub is throttling writes. ({type(e).__name__})")

    with st.expander("Reset the live draft"):
        st.caption("Clears every logged pick. Keepers aren't affected — they're computed "
                   "live from Set My Keepers, not stored here.")
        if st.button("Reset all picks", key="ld_reset"):
            try:
                live_draft.save_record({}, SEASON)
                st.rerun(scope="fragment")
            except Exception as e:  # noqa: BLE001
                st.error(f"Couldn't reset right now — GitHub is throttling writes. ({type(e).__name__})")


def render_live_draft() -> None:
    st.markdown('<h2 class="two-tone">Live <span class="g">Draft Board</span></h2>', unsafe_allow_html=True)
    st.caption("Track the actual (offline) draft pick by pick. Keepers are pre-filled from "
               "Set My Keepers; everyone with this page open sees new picks on their own — "
               "no refresh needed.")
    c1, c2 = st.columns(2)
    auto = c1.toggle("Auto-refresh (every 5s)", value=True, key="ld_auto")
    c2.toggle("Sound on new pick", value=True, key="ld_sound")
    st.fragment(run_every=(5 if auto else None))(_live_draft_body)()


def render_adp_freshness() -> None:
    """When the consensus was last pulled and how each source fared, so a
    stale or half-failed refresh is visible on the page it affects."""
    if not ADP_META:
        st.warning("No ADP pulled yet. Run `python scripts/refresh_adp.py`.")
        return
    upd = ADP_META.get("updated_utc") or ""
    try:
        upd = dt.datetime.strptime(upd, "%Y-%m-%dT%H:%M:%SZ").strftime("%b %-d, %Y · %H:%M UTC")
    except ValueError:
        upd = upd or "—"
    status = ADP_META.get("status") or {}
    bad = [k for k, v in status.items() if not (str(v).startswith("ok") or str(v) == "disabled")]
    st.caption(f"Updated {upd} · {len(ADP_META.get('sources', []))} sources"
               + (f" · {len(bad)} feed{'s' if len(bad) != 1 else ''} failed on the last pull" if bad else ""))
    if status:
        with st.expander("Source status"):
            for k, v in status.items():
                v = str(v)
                tag = "OK" if v.startswith("ok") else "OFF" if v == "disabled" else "FAILED"
                st.write(f"{tag} · **{k}** — {v}")


def render_adp() -> None:
    st.markdown(f'<h2 class="two-tone">{SEASON} Consensus <span class="g">ADP</span></h2>', unsafe_allow_html=True)
    st.caption("One consensus number per player, averaged across all sources: "
               + ", ".join(ADP_META.get("sources", [])) + ". The **Move** column shows each "
               "player's consensus-rank change over the selected window (up = drafted earlier).")
    render_adp_freshness()
    if ADP_DF.empty:
        st.info("No ADP data yet. Run `python scripts/refresh_adp.py`.")
        return
    c1, c2, c3 = st.columns([2, 1, 1])
    with c1:
        q = st.text_input("Search player", "")
    with c2:
        pos = st.multiselect("Position", ["QB", "RB", "WR", "TE"], default=[])
    with c3:
        win = st.selectbox("Move window", [7, 14, 30], index=2,
                           format_func=lambda d: f"Last {d} days", key="cadp_win")

    _mv_fn = getattr(adp_consensus, "adp_movement", None)
    mv = _mv_fn(SEASON, window_days=win) if _mv_fn else {"moves": []}
    move_map = {normalize_name(m["name"]): m["delta"] for m in mv.get("moves", [])}
    name_idx = get_name_index()

    def _fmt_move(d):
        if d is None or (isinstance(d, float) and pd.isna(d)):
            return '<span style="color:var(--muted);">—</span>'
        d = int(d)
        if d > 0:
            return f'<span style="color:#1c9b63;font-weight:700;">▲ {d}</span>'
        if d < 0:
            return f'<span style="color:var(--red);font-weight:700;">▼ {abs(d)}</span>'
        return '<span style="color:var(--muted);">—</span>'

    view = ADP_DF.copy()
    if q:
        view = view[view["name"].str.contains(q, case=False, na=False)]
    if pos:
        view = view[view["position"].isin(pos)]
    view = view.sort_values("consensus_rank")
    if view.empty:
        st.info("No players match those filters.")
        return
    rows = []
    for _, r in view.iterrows():
        pid = name_idx.get(normalize_name(r["name"]), "")
        cadp = "" if pd.isna(r["consensus_adp"]) else f'{r["consensus_adp"]:.1f}'
        rows.append(
            f'<tr><td class="rk">{int(r["consensus_rank"])}</td>'
            f'<td class="pl">{theme.img_tag(pid) if pid else ""}{r["name"]}</td>'
            f'<td class="pos"><span class="posdot p-{r["position"]}"></span>{r["position"]}</td>'
            f'<td class="num">{cadp}</td>'
            f'<td class="num">{_fmt_move(move_map.get(r["name_key"]))}</td></tr>'
        )
    head = ('<tr><th>#</th><th>Player</th><th>Pos</th>'
            '<th>Consensus&nbsp;ADP</th><th>Move&nbsp;({}d)</th></tr>').format(win)
    st.markdown('<div class="neonwrap" style="max-height:660px;overflow:auto;">'
                '<table class="lb lb-rook"><thead>' + head + '</thead><tbody>'
                + "".join(rows) + '</tbody></table></div>', unsafe_allow_html=True)
    if not mv.get("moves"):
        st.caption("ADP movement appears once two daily snapshots exist — check back after "
                   "the next daily refresh.")


# ----------------------------------------------------------------- navigation
# Three-level routing via `?p=<home|preseason|inseason>&g=<group>&t=<leaf>` —
# mirrors kreeper-league's nav so both apps behave the same way. `page` is
# the top-level section; Pre-Season/In-Season each fan out through a
# group -> leaf popover (render_bottom_bar) instead of on-page tab rows.
_TOP_SECTIONS = {"home", "preseason", "inseason"}
page = st.query_params.get("p", "home")
if page not in _TOP_SECTIONS:
    page = "home"

# Sub-tab trees for the two sections that have them.
PRESEASON_GROUPS = [("keepers", "Keepers"), ("draft", "Draft"), ("players", "Players")]
PRESEASON_LEAVES = {
    "keepers": [("setkeepers", "Set My Keepers"), ("value", "Keeper Value Board"),
                ("landscape", "Keeper Landscape")],
    "draft": [("live", "Live Draft Board"), ("board", "Draft Board"), ("projected", "Projected Draft")],
    "players": [("adp", "ADP & Rookies")],
}
INSEASON_GROUPS = [("week", "This Week"), ("trades", "Trades"), ("league", "League"), ("history", "History")]
INSEASON_LEAVES = {
    "week": [("live", "Live"), ("matchup", "Matchup"), ("keepers", f"{SEASON + 1} Keepers")],
    "trades": [("recent", "Trades"), ("block", "Trade Block"), ("analyzer", "Trade Analyzer")],
    "league": [("standings", "Standings"), ("playoffs", "Playoffs"), ("managers", "Managers"),
               ("lottery", "Draft-Order Lottery")],
    "history": [("record", "Record Book")],
}
# Pages that were folded into another one. Old links (shared in the group
# chat, bookmarked) land on the page that now holds that content.
LEAF_ALIASES = {
    "preseason": {("keepers", "needs"): ("keepers", "landscape"),
                  ("draft", "capital"): ("draft", "board"),
                  ("players", "trends"): ("players", "adp")},
    "inseason": {("trades", "market"): ("trades", "recent"),
                 ("league", "odds"): ("league", "standings"),
                 ("league", "superlatives"): ("history", "record"),
                 ("history", "hitrate"): ("history", "record")},
}


def _resolve_leaf(section: str, leaves_by_group: dict, default_g: str):
    """(group, leaf) for the current URL, following LEAF_ALIASES and writing
    the canonical pair back so the nav highlights the right item."""
    g = st.query_params.get("g", default_g)
    t = st.query_params.get("t", "")
    if (g, t) in LEAF_ALIASES.get(section, {}):
        g, t = LEAF_ALIASES[section][(g, t)]
        st.query_params["g"], st.query_params["t"] = g, t
    if g not in leaves_by_group:
        g = default_g
    if t not in dict(leaves_by_group[g]):
        t = leaves_by_group[g][0][0]
    return g, t


def _stack(*renders) -> None:
    """One page made of several former pages, in order."""
    for i, fn in enumerate(renders):
        if i:
            st.markdown('<div style="height:18px"></div>', unsafe_allow_html=True)
        fn()


def _group_popover_html(pop_id: str, section_label: str, groups: list,
                         leaves_by_group: dict, page_key: str) -> str:
    """One flat sheet for a bottom-bar section — every leaf listed directly
    under a plain (non-tappable) group label, one tap from the bar to any
    page. Shared by Pre-Season and In-Season."""
    cur_g = st.query_params.get("g", "")
    cur_t = st.query_params.get("t", "")

    def leaf_links(leaves, gk):
        return "".join(
            f'<a class="bb-pop-item{" leaf-active" if page == page_key and cur_g == gk and cur_t == k else ""}" '
            f'href="?p={page_key}&g={gk}&t={k}" target="_self">'
            f'<span class="lbl">{label}</span></a>'
            for k, label in leaves
        )

    sections = "".join(
        f'<div class="bb-sec-label">{glabel}</div>' + leaf_links(leaves_by_group[gk], gk)
        for gk, glabel in groups
    )
    return (
        f'<div class="bb-pop" id="bb-pop-{pop_id}">'
        f'<div class="bb-pop-head"><span class="bb-pop-title">{section_label}</span></div>'
        f'<div class="bb-pop-list">{sections}</div>'
        f'</div>'
    )


def _me_popover_html() -> str:
    """The masthead team dropdown: every team, each a link to THIS page with
    that team as `me`."""
    me = _me()
    items = "".join(
        f'<a class="bb-pop-item{" leaf-active" if o == me else ""}" href="{_href_with(me=o)}" target="_self">'
        f'<span class="lbl">{m["name"]}</span><span class="sub">{m.get("team") or ""}</span></a>'
        for o, m in MANAGERS.items())
    return ('<div class="bb-pop bb-pop-me" id="bb-pop-me"><div class="bb-pop-head">'
            '<span class="bb-pop-title">Whose phone is this?</span></div>' + items + "</div>")


# Installed once per page load, in the PAGE's own JS realm (window.parent.eval),
# not the components iframe's: Streamlit rebuilds both the iframe and the
# masthead on reruns, so per-element listeners bound from the iframe go stale
# or die with it. One delegated capture-phase handler covers every case:
#   - [data-toggle] opens/closes a sheet (bottom bar sections, the team chip)
#   - the scrim closes them
#   - any in-app link ("?p=...") gets the remembered team appended, so the
#     choice survives every page change.
_MOTION_JS = r"""
(function(){
  // 3D motion (ported from Kreeper): tilt + a gold shine on the covers, and
  // the Managers page's flip cards. Installed once per page document.
  if (document.__bbMotion) return;
  document.__bbMotion = true;
  var still = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var hover = window.matchMedia && window.matchMedia('(hover: hover) and (pointer: fine)').matches;
  // the matchup and Game of the Week covers lean toward the pointer and a
  // gold glint follows it across (pointers that hover only, never on touch)
  var cur = null;
  function reset(el){ if (!el) return; el.style.transform = ''; el.style.setProperty('--sx', '130%'); }
  if (!still && hover) {
    document.addEventListener('pointermove', function(e){
      var el = e.target.closest && e.target.closest('.kx.gw, .kx.xb');
      if (el !== cur) { reset(cur); cur = el; }
      if (!el) return;
      var r = el.getBoundingClientRect();
      var x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5;
      el.style.transform = 'perspective(1100px) rotateY(' + (x * 6).toFixed(2) + 'deg) rotateX(' + (-y * 4).toFixed(2) + 'deg)';
      el.style.setProperty('--sx', (110 - (x + 0.5) * 90).toFixed(1) + '%');
    }, {passive: true});
    document.addEventListener('pointerleave', function(e){ if (!e.relatedTarget) { reset(cur); cur = null; } }, true);
  }
  // manager cards flip on tap / Enter / Space
  function flip(c){ c.classList.toggle('on'); c.setAttribute('aria-pressed', c.classList.contains('on') ? 'true' : 'false'); }
  document.addEventListener('click', function(e){
    var c = e.target.closest && e.target.closest('.mcard');
    if (c) flip(c);
  });
  document.addEventListener('keydown', function(e){
    var c = e.target.closest && e.target.closest('.mcard');
    if (c && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); flip(c); }
  });
})();
"""


_NAV_HANDLER_JS = r"""
(function(){
  if (document.__kreeperNav) return;
  document.__kreeperNav = true;
  var KEY = 'kreeper_me';
  function closeAll(){
    document.querySelectorAll('.bb-pop').forEach(function(p){ p.classList.remove('on'); });
    var sc = document.getElementById('bb-scrim'); if (sc) sc.classList.remove('on');
  }
  document.addEventListener('click', function(e){
    var tg = e.target.closest('[data-toggle]');
    if (tg) {
      e.preventDefault(); e.stopPropagation();
      var pop = document.getElementById(tg.getAttribute('data-toggle'));
      var was = pop && pop.classList.contains('on');
      closeAll();
      if (pop && !was) { pop.classList.add('on'); var sc = document.getElementById('bb-scrim'); if (sc) sc.classList.add('on'); }
      return;
    }
    if (e.target.id === 'bb-scrim') { closeAll(); return; }
    var a = e.target.closest('a[href]');
    if (!a) return;
    var h = a.getAttribute('href') || '';
    if (h.charAt(0) !== '?') return;
    var u = new URLSearchParams(h.slice(1));
    if (u.get('me')) { try { localStorage.setItem(KEY, u.get('me')); } catch(_) {} return; }
    var m = null; try { m = localStorage.getItem(KEY); } catch(_) {}
    if (m) { u.set('me', m); a.setAttribute('href', '?' + u.toString()); }
  }, true);
})();
"""


def render_bottom_bar() -> None:
    """Fixed floating pill bar — the site's only nav. Home is a plain link;
    Pre-Season / In-Season pop a sheet above the bar so you can jump
    straight to a leaf sub-page instead of landing at the section root.
    Also carries the masthead's team dropdown and remembers the team."""
    ps_pop = _group_popover_html("preseason", "Pre-Season", PRESEASON_GROUPS, PRESEASON_LEAVES, "preseason")
    is_pop = _group_popover_html("inseason", "In-Season", INSEASON_GROUPS, INSEASON_LEAVES, "inseason")

    active = lambda k: " active" if page == k else ""
    bar_html = (
        '<div class="bb-scrim" id="bb-scrim"></div>'
        + ps_pop + is_pop + _me_popover_html() +
        '<div class="bottom-bar-wrap"><div class="bottom-bar">'
        f'<a class="navlink{active("home")}" href="?p=home" target="_self">Home</a>'
        f'<div class="navlink{active("preseason")}" data-toggle="bb-pop-preseason">Pre-Season</div>'
        f'<div class="navlink{active("inseason")}" data-toggle="bb-pop-inseason">In-Season</div>'
        '</div></div>'
    )
    # st.markdown silently strips <script> tags, so this can't live there.
    # components.html runs real JS in a same-origin iframe, which reaches the
    # app's document as window.parent.document: the bar is injected THERE
    # (its CSS lives in the app document, and position:fixed then anchors to
    # the real viewport). Community Cloud's own badge lives one level further
    # out, in Cloud's wrapper page, so hiding it needs window.top.
    #
    # Team memory: a URL `me` is saved to localStorage; a bare URL with a
    # saved team reloads once with it (that's a fresh visit, so the server
    # can't know the team any other way — see _me for why not a cookie). The
    # reload runs through P.eval: this iframe is sandboxed without
    # allow-top-navigation, so it may not navigate its parent itself.
    valid = json.dumps(list(MANAGERS))
    components.html(
        "<script>(function(){"
        "const P = window.parent, doc = P.document, topDoc = window.top.document;"
        f"const VALID = {valid};"
        "try {"
        "  const q = new URLSearchParams(P.location.search);"
        "  const me = q.get('me');"
        "  if (me && VALID.includes(me)) { P.localStorage.setItem('kreeper_me', me); }"
        "  else { const saved = P.localStorage.getItem('kreeper_me');"
        "    if (saved && VALID.includes(saved)) { q.set('me', saved);"
        "      P.eval('location.replace(' + JSON.stringify(P.location.pathname + '?' + q.toString()) + ')');"
        "      return; } }"
        "} catch (e) {}"
        "if (!topDoc.getElementById('kreeper-hide-cloud-chrome')) {"
        "  const s = topDoc.createElement('style');"
        "  s.id = 'kreeper-hide-cloud-chrome';"
        "  s.textContent = '[class*=\"viewerBadge\"], [class*=\"profileContainer\"], "
        "[class*=\"profilePreview\"], [data-testid=\"manage-app-button\"], "
        "a[href=\"https://streamlit.io/cloud\"], a[href*=\"share.streamlit.io\"]"
        "{ display:none !important; }';"
        "  topDoc.head.appendChild(s);"
        "}"
        "const old = doc.getElementById('kreeper-bottom-bar-root');"
        "if (old) old.remove();"
        "const root = doc.createElement('div');"
        "root.id = 'kreeper-bottom-bar-root';"
        f"root.innerHTML = {json.dumps(bar_html)};"
        "doc.body.appendChild(root);"
        f"P.eval({json.dumps(_NAV_HANDLER_JS)});"
        f"P.eval({json.dumps(_MOTION_JS)});"
        "})();</script>",
        height=0,
    )


def _masthead_right(current: str) -> str:
    """Right-hand side of the masthead. In-season: the season line ("2026 ·
    Week 4 of 13") and the whose-phone chip, which opens the team dropdown.
    In every other phase, the phase status line."""
    if current == "in_season":
        wk = season.live_week()
        total = season.regular_season_weeks()
        line = ((f'Playoffs &middot; Week {wk} of {season.last_week()}' if wk > total else f'Week {wk} of {total}')
                if wk else "Kickoff")
        me = _me()
        chip = (f'<span class="mechip" role="button" data-toggle="bb-pop-me">{_mgr_face(me, "mchip")}'
                f'{_team_of(me)} <i>&#9662;</i></span>' if me else
                '<span class="mechip" role="button" data-toggle="bb-pop-me">Pick your team <i>&#9662;</i></span>')
        return f'<div class="mh-right"><div class="mh-meta">{SEASON} &middot; {line}</div>{chip}</div>'
    return _status_line_html(current)


# Masthead on every page: a full-bleed solid purple band with the gold stripe
# under it, the script wordmark on the left (clickable through to Home) and
# the season line + team chip on the right. Section links live in the fixed
# bottom bar.
st.markdown(
    f'<div class="masthead">'
    f'<a class="mh-home" href="?p=home" target="_self">'
    f'{theme.wordmark_html()}</a>'
    f'{_masthead_right(_current_phase())}'
    f'</div>',
    unsafe_allow_html=True,
)

if page == "home":
    render_home()
elif page == "pick":
    render_team_picker()
elif page == "preseason":
    g, t = _resolve_leaf("preseason", PRESEASON_LEAVES, "keepers")
    {("keepers", "setkeepers"): render_my_keepers,
     ("keepers", "value"): render_keeper_value_board,
     ("keepers", "landscape"): lambda: _stack(render_keeper_landscape, render_roster_needs),
     ("draft", "live"): render_live_draft,
     ("draft", "board"): lambda: _stack(render_draft_board, render_draft_capital),
     ("draft", "projected"): render_mock_draft,
     ("players", "adp"): lambda: _stack(render_rookies, render_adp, render_adp_trends),
     }[(g, t)]()
elif page == "inseason":
    g, t = _resolve_leaf("inseason", INSEASON_LEAVES, "week")
    {("week", "live"): render_live,
     ("week", "matchup"): render_matchup,
     ("week", "keepers"): render_keeper_outlook,
     ("trades", "recent"): lambda: _stack(render_recent_trades, render_trade_targets),
     ("trades", "analyzer"): render_trade_analyzer,
     ("trades", "block"): render_trade_block,
     ("league", "standings"): lambda: _stack(render_standings, render_power, render_odds),
     ("league", "playoffs"): render_playoffs,
     ("league", "managers"): render_managers,
     ("league", "lottery"): render_lottery,
     ("history", "record"): lambda: _stack(render_record_book, render_superlatives, render_keeper_hitrate),
     }[(g, t)]()

render_bottom_bar()
