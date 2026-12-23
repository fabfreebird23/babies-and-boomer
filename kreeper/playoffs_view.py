"""The Playoffs page, drawn the way the Draft Room draws it.

One fact strip, "where you finish" as a bar per seed, your win % week by
week, the biggest game, then two drawers: where everyone lands, and your
players in the playoff weeks. Colours come from the hub's own theme tokens
(--panel, --line, --ink, --muted, --teal, --amber, --red), so the same file
reads right in Kreeper's black-and-royal, B&B's light purple and 7½ Men's
Bloody Sunday.
"""
from __future__ import annotations

import html
from typing import Callable, Optional

import streamlit as st

CSS = """<style>
.po-strip{display:flex;flex-wrap:wrap;align-items:baseline;gap:8px 16px;padding:8px 2px 12px;margin:0 0 12px;border-bottom:1px solid var(--line)}
.po-sf{display:inline-flex;align-items:baseline;gap:8px;font-size:13px;color:var(--muted);white-space:nowrap}
.po-sf b{font-family:var(--font-display);font-weight:600;font-size:20px;color:var(--ink)}
.po-sf b.g{color:var(--teal)} .po-sf b.a{color:var(--amber)} .po-sf b.d{color:var(--red)}
.po-sf i{font-style:normal;opacity:.75;font-size:12px}
.po-box{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 16px;max-width:820px}
.po-k{font-family:var(--font-body);font-size:12px;color:var(--muted)}
.po-seeds{display:flex;gap:8px;align-items:flex-end;height:118px;margin-top:12px}
.po-sd{flex:1;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;gap:4px;min-width:0}
.po-sd i{display:block;width:100%;border-radius:6px 6px 6px 6px;background:var(--muted);opacity:.45}
.po-sd.in i{background:var(--teal);opacity:.9}
.po-sd.zero i{background:var(--line);opacity:1}
.po-sd.top b{color:var(--ink)}
.po-sd b{font-family:var(--font-body);font-size:12px;font-weight:600;color:var(--muted)}
.po-sd span{font-family:var(--font-body);font-size:12px;color:var(--muted)}
.po-cap{font-size:12px;color:var(--muted);margin-top:8px}
.po-cap b{color:var(--ink)}
.po-strip2{display:grid;gap:8px;max-width:820px;margin-top:8px}
.po-wk{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:8px 2px 8px;display:flex;flex-direction:column;align-items:center;gap:4px;height:118px;justify-content:flex-end;min-width:0}
.po-wk.big{border-color:var(--amber);box-shadow:inset 0 0 0 1px var(--amber)}
.po-wk span{font-family:var(--font-body);font-size:12px;color:var(--muted);order:-2;margin-bottom:auto}
.po-wk b{font-family:var(--font-display);font-weight:600;font-size:16px;order:-1}
.po-wk i{display:block;width:58%;border-radius:6px;opacity:.6}
.po-wk em{font-style:normal;font-size:12px;color:var(--muted);max-width:92%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.po-g{color:var(--teal)} .po-a{color:var(--amber)} .po-d{color:var(--red)}
.po-wk i.po-g{background:var(--teal)} .po-wk i.po-a{background:var(--amber)} .po-wk i.po-d{background:var(--red)}
.po-big{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 12px;margin-top:12px;max-width:820px}
.po-big .po-k{color:var(--amber)} .po-big .po-k b{color:var(--ink);font-weight:600;margin-left:8px}
.po-big div{font-size:13px;color:var(--muted);margin-top:4px;line-height:1.5}
.po-big div b{color:var(--ink)}
.po-t{width:100%;border-collapse:collapse;font-size:13px}
.po-t th{font-family:var(--font-body);font-size:12px;color:var(--muted);text-align:right;font-weight:600;padding:8px 8px;border-bottom:1px solid var(--line)}
.po-t th:first-child,.po-t td:first-child{text-align:left}
.po-t td{padding:8px 8px;border-bottom:1px solid var(--line);text-align:right;color:var(--ink)}
.po-t tr.me td{font-weight:600}
.po-t tr.cut td{border-bottom:2px solid var(--amber)}
.po-t .chip{font-size:12px;padding:2px 8px;border-radius:6px;border:1px solid var(--line);white-space:nowrap}
@media (max-width:760px){.po-t th,.po-t td{padding-left:3px;padding-right:3px;font-size:12px}.po-t .chip{padding:2px 4px}}
.po-t .chip.easy{color:var(--teal);border-color:var(--teal)} .po-t .chip.hard{color:var(--red);border-color:var(--red)}
.po-note{font-size:12px;color:var(--muted);margin:8px 0 2px;line-height:1.5;max-width:90ch}
@media (max-width:760px){.po-sf + .po-sf::before{display:none}.po-wk{height:104px}.po-wk em{font-size:12px}}
</style>"""


# the playoff Home (app.py, _po_*)
HOME_CSS = """<style>
.kpo .pof{width:32px;height:32px;border-radius:50%;flex:none;display:inline-flex;align-items:center;justify-content:center;
 object-fit:cover;background:var(--panel2);font:600 12px var(--font-display);color:var(--purple)}
.kpo .me>.pof,.kpo .pof.me{box-shadow:0 0 0 2px var(--gold)}
.kpo :is(em,small,u,s){font-style:normal;text-decoration:none}

/* your game: two prints, two scores, one chance */
.kpo .pmy{margin:4px 0 16px;border-radius:12px;overflow:hidden;background:var(--panel);border:1px solid var(--line)}
.kpo .pmy-h{padding:12px 16px 0;font:600 14px var(--font-body);color:var(--ink)}
.kpo .pmy-h u{font-weight:400;font-size:12px;color:var(--muted);margin-left:8px}
.kpo .pmy-g{display:grid;grid-template-columns:minmax(0,1fr) 200px minmax(0,1fr);align-items:center;padding:16px}
.kpo .pmy-s{display:grid;grid-template-columns:112px minmax(0,1fr);gap:0 16px;align-items:center;min-width:0}
.kpo .pmy-s>*{grid-column:2}.kpo .pmy-s>.pof.big{grid-column:1;grid-row:1 / 5}
.kpo .pmy-s:not(.me){grid-template-columns:minmax(0,1fr) 112px;text-align:right}
.kpo .pmy-s:not(.me)>*{grid-column:1}.kpo .pmy-s:not(.me)>.pof.big{grid-column:2}
.kpo .pof.big{width:112px;height:112px;border-radius:8px;background:var(--purple-d);box-shadow:none;font-size:28px;color:var(--on-royal)}
.kpo .pmy-n{font:600 20px/1.2 var(--font-display);color:var(--ink)}
.kpo .pmy-n i{font-style:normal;color:var(--muted);margin-right:8px}
.kpo .pmy-s small{display:block;font:400 12px/1.4 var(--font-body);color:var(--muted);overflow-wrap:anywhere}
.kpo .pmy-t{font:400 40px/1.2 var(--font-poster);color:var(--ink)}
.kpo .pmy-m{text-align:center;display:grid;gap:4px}
.kpo .pmy-m b{font:600 40px/1 var(--font-display);color:var(--purple)}
.kpo .pmy-m :is(em,small){font:400 12px/1.4 var(--font-body);color:var(--muted)}
.kpo .pmy-f{padding:12px 16px 16px;display:grid;gap:8px;border-top:1px solid var(--line)}

/* what a result is worth: the outcome in a narrow column, the meaning beside it */
.kpo .pos-st{display:grid;grid-template-columns:40px minmax(0,1fr);gap:8px;font:400 13px/1.45 var(--font-body);color:var(--muted)}
.kpo .pos-st b{color:var(--ink);font-weight:600}
.kpo .pos-st u{font-weight:600}.kpo .pos-st u.w{color:var(--teal)}.kpo .pos-st u.l{color:var(--red)}

/* the round's games */
.kpo .pocs{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,430px),1fr));gap:12px;margin:4px 0 8px}
.kpo .pocs.sm{grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr))}
.kpo .pocs-h{font:600 14px var(--font-body);color:var(--ink);margin:24px 0 8px}
.kpo .poc{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 16px;display:grid;gap:4px;align-content:start}
.kpo .poc.mine{border-color:var(--gold-d)}
.kpo .poh{display:flex;align-items:baseline;gap:4px 12px;flex-wrap:wrap}
.kpo .poh b{font:600 16px var(--font-display);color:var(--ink)}
.kpo .poh em{font:400 12px var(--font-body);color:var(--muted)}
.kpo .poh u{font:600 12px var(--font-body);color:var(--muted)}.kpo .poh u.live{color:var(--red)}
.kpo .por{display:grid;grid-template-columns:32px minmax(0,1fr) auto 64px 52px;gap:4px 12px;align-items:center;padding:8px 0;border-top:1px solid var(--line)}
.kpo .poh+.por{border-top:0}
.kpo .por .pn{min-width:0;line-height:1.3}
.kpo .por .pn b{display:block;font:600 14px var(--font-body);color:var(--ink);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.kpo .por .pn b i{font-style:normal;color:var(--muted);margin-right:8px}
.kpo .por.me .pn b{color:var(--gold-ink)}
/* the losing side steps back in colour, never in opacity */
.kpo .por.lost :is(.pn b,.ptot strong,.plg s){color:var(--muted)}
.kpo .por .pn small,.kpo .plg s small,.kpo .ptot small{display:block;font:400 12px var(--font-body);color:var(--muted)}
.kpo .por .pn small{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.kpo .plg{display:flex;gap:4px}
.kpo .plg s{min-width:44px;text-align:right;font:500 13px/1.2 var(--font-body);color:var(--ink)}
.kpo .plg s.live{color:var(--red)}.kpo .plg s.proj{color:var(--muted)}
.kpo .ptot{text-align:right;line-height:1.2}.kpo .ptot strong{font:600 20px var(--font-display);color:var(--ink)}
.kpo .por>em{font:600 13px var(--font-body);color:var(--ink);text-align:right}
.kpo .por>em.adv{color:var(--teal)}.kpo .por>em.out{color:var(--muted);font-weight:400}
.kpo .pstk{display:grid;gap:4px;padding-top:12px;border-top:1px solid var(--line);margin-top:4px}
.kpo .popend{display:flex;flex-wrap:wrap;gap:8px 16px;padding:8px 0 4px}
.kpo .pog{display:flex;align-items:center}.kpo .pog .pof{margin-right:-8px;box-shadow:0 0 0 2px var(--panel)}
.kpo .pog i{font-style:normal;margin-left:16px;font:600 13px/1.3 var(--font-body);color:var(--ink)}
.kpo .pog i small{display:block;font:400 12px var(--font-body);color:var(--muted)}
.kpo .pnote{font:400 12px var(--font-body);color:var(--muted)}

/* what every finish is worth */
.kpo .pold,.kpo .potab{background:var(--panel);border:1px solid var(--line);border-radius:12px;overflow:hidden;margin:4px 0 12px}
.kpo .pol{display:grid;grid-template-columns:200px 200px minmax(0,1fr);gap:4px 16px;align-items:center;padding:8px 16px;min-height:52px}
.kpo .pol+.pol{border-top:1px solid var(--line)}
.kpo .pol b{display:block;font:600 16px/1.3 var(--font-display);color:var(--ink)}
.kpo .pol small{display:block;font:400 12px/1.4 var(--font-body);color:var(--muted)}
.kpo .pol .lw{display:flex;flex-wrap:wrap;gap:4px 16px}
.kpo .who{flex:none;white-space:nowrap;display:inline-flex;align-items:center;gap:8px;font:500 13px var(--font-body);color:var(--ink)}
.kpo .who .pof{width:24px;height:24px}.kpo .who em{color:var(--muted)}
.kpo .who.me,.kpo .who.me em{color:var(--gold-ink)}
.kpo .ptr{display:grid;grid-template-columns:24px minmax(0,1.2fr) 100px minmax(0,1.6fr);gap:4px 12px;align-items:center;
 padding:8px 16px;border-top:1px solid var(--line);font:400 13px var(--font-body);color:var(--ink)}
.kpo .ptr.th{border-top:0;font:400 12px var(--font-body);color:var(--muted)}.kpo .ptr.th b{font:inherit;color:inherit}
.kpo .ptr.me{background:var(--gold-soft)}
.kpo .ptr b.sd{font:600 16px var(--font-display);color:var(--muted)}
.kpo .ptr .nm{display:flex;align-items:center;gap:8px;min-width:0;white-space:nowrap}.kpo .ptr .nm .pof{width:28px;height:28px}
.kpo .ptr .nm b{font-weight:600;overflow:hidden;text-overflow:ellipsis}.kpo .ptr .nm small{font-size:12px;color:var(--muted)}
.kpo .ptr .st{font:400 12px var(--font-body);white-space:nowrap;color:var(--muted)}.kpo .ptr .st.title{color:var(--ink);font-weight:600}
.kpo .bls{display:flex;flex-wrap:wrap;gap:4px 12px}
.kpo .bl{white-space:nowrap;color:var(--muted)}.kpo .bl b{color:var(--ink);font-weight:600}.kpo .bl.hi b{color:var(--purple)}
.kpo .pfoot{font:400 12px/1.6 var(--font-body);color:var(--muted);margin:8px 0 0;max-width:90ch}.kpo .pfoot.notes{margin-top:16px}

/* honors: one row */
.kpo .pohs{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr));gap:1px;margin:4px 0 8px;background:var(--line);
 border:1px solid var(--line);border-radius:12px;overflow:hidden}
.kpo .poh-t{display:flex;gap:12px;align-items:center;background:var(--panel);padding:12px 16px}
.kpo .poh-t .pof{width:40px;height:40px}
.kpo .poh-t :is(small,span){display:block;font:400 12px/1.4 var(--font-body);color:var(--muted)}
.kpo .poh-t b{display:block;font:600 16px/1.3 var(--font-display);color:var(--ink)}
.kpo .poh-t.tbd b{color:var(--muted)}
@media (max-width:760px){
 iframe[srcdoc*="bb-playoff-grid"]{height:600px !important}
 [data-testid="stElementContainer"]:has(> iframe[srcdoc*="bb-playoff-grid"]){max-height:600px;height:600px;overflow:hidden}
 .kpo .pmy-g{grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;align-items:start}
 .kpo .pmy-m{order:3;grid-column:1 / -1;grid-template-columns:auto minmax(0,1fr);gap:0 12px;text-align:left;align-items:center;border-top:1px solid var(--line);padding-top:12px}
 .kpo .pmy-m b{grid-row:1 / 4;font-size:28px}
 .kpo .pmy-s,.kpo .pmy-s:not(.me){grid-template-columns:minmax(0,1fr);gap:4px}
 .kpo .pmy-s>*,.kpo .pmy-s>.pof.big,.kpo .pmy-s:not(.me)>.pof.big{grid-column:1;grid-row:auto}.kpo .pmy-s:not(.me)>.pof.big{justify-self:end}
 .kpo .pof.big{width:80px;height:80px}.kpo .pmy-n{font-size:16px}.kpo .pmy-t{font-size:28px}
 .kpo .por{grid-template-columns:32px minmax(0,1fr) 60px 50px;gap:4px 8px}.kpo .por .plg{display:none}
 .kpo .pol{grid-template-columns:minmax(0,1fr) minmax(0,1fr);padding:12px;align-items:start}.kpo .pol .lw{grid-column:1/-1}
 .kpo .ptr{grid-template-columns:20px minmax(0,1fr) auto;padding:8px 12px}.kpo .ptr .bls{grid-column:2/-1}
 .kpo .ptr.th b:nth-child(3){display:none}
}
</style>"""


def _e(s) -> str:
    return html.escape(str(s or ""))


def _tone(p: float) -> str:
    return "po-g" if p >= 60 else ("po-a" if p >= 50 else "po-d")


def _ordinal(n: int) -> str:
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def render(out: dict, me: Optional[str], name_of: Callable[[str], str], slate: Optional[dict] = None,
           pick_team_hint: str = "") -> None:
    """Draw the page from playoffs.outlook() (+ playoff_slate() for `me`)."""
    s, sim, teams = out["settings"], out.get("sim") or {}, out["teams"]
    pt = min(s["playoff_teams"], len(teams))
    pw = s["playoff_weeks"]
    pw_txt = f"{pw[0]}–{pw[-1]}" if len(pw) > 1 else (str(pw[0]) if pw else "—")
    odds = sim.get("teams") or {}
    mine = odds.get(me or "", {})

    # ---- the strip -----------------------------------------------------------
    facts = []
    if me and mine:
        p = mine["playoff_pct"]
        facts.append((f'{p}%', "g" if p >= 50 else ("a" if p >= 20 else "d"), "Playoff odds", f"top {pt} make it"))
        facts.append((f'{mine["avg_seed"]:.1f}', "", "Projected seed", f"of {len(teams)} teams"))
    else:
        facts.append((f"{pt}", "", "make the playoffs", f"of {len(teams)} teams"))
    facts.append((pw_txt, "", "Playoff weeks", "from this league's settings"))
    facts.append((str(out["weeks_left"]), "", "Weeks to play", "before the bracket"))
    if me and mine:
        # The hub draws the strip as its page hero (the .kx classes live in
        # kreeper/theme.py): your odds as the cover number, the rest in the grid
        seeds = sim.get("seeds") or []
        likely = (seeds.index(max(seeds)) + 1) if seeds else None
        grid = "".join(f'<div><span>{_e(l)}</span><b>{_e(v)}</b><i>{_e(sub)}</i></div>'
                       for v, _c, l, sub in facts[1:])
        st.markdown(f'<div class="kx bh ink has-grid"><div class="bh-l"><span class="bh-k">Playoff picture · '
                    f'10,000 seasons</span><b class="bh-n">{mine["playoff_pct"]}%</b><em>to make it'
                    + (f' — most likely the <b>{_ordinal(likely)} seed</b>' if likely else "")
                    + f'</em></div><div class="bh-grid">{grid}</div></div>', unsafe_allow_html=True)
    elif sim or out["weeks_left"]:
        st.markdown('<div class="po-strip">' + "".join(
            f'<span class="po-sf"><b class="{c}">{_e(v)}</b>{_e(l)}<i>{_e(sub)}</i></span>' for v, c, l, sub in facts)
            + '</div>', unsafe_allow_html=True)

    if not sim:
        if out["weeks_left"]:
            st.markdown('<div class="po-note">No remaining schedule from Sleeper yet.</div>', unsafe_allow_html=True)
    elif me and sim.get("seeds"):
        _arc(out, me, name_of, pt)
    elif pick_team_hint:
        st.markdown(f'<div class="po-note">{pick_team_hint}</div>', unsafe_allow_html=True)

    # ---- the drawers --------------------------------------------------------
    if odds:
        lead = max(odds.items(), key=lambda kv: kv[1]["playoff_pct"])[0]
        with st.expander(f"**Where everyone lands**  ·  {len(teams)} teams · "
                         f"{name_of(lead)} most likely in", expanded=not me):
            rows = sorted(odds.items(), key=lambda kv: (-kv[1]["playoff_pct"], kv[1]["avg_seed"]))
            body = []
            for i, (o, r) in enumerate(rows):
                t = teams[o]
                cls = " ".join(x for x in ("me" if o == me else "", "cut" if i == pt - 1 else "") if x)
                rec = f'{t["wins"]}–{t["losses"]}' + (f'–{t["ties"]}' if t.get("ties") else "")
                body.append(f'<tr class="{cls}"><td>{_e(name_of(o))}</td><td>{rec}</td>'
                            f'<td>{t["mean"]:.0f}</td>'
                            f'<td class="{_tone(r["playoff_pct"] * 0.6 + 20)}">{r["playoff_pct"]}%</td>'
                            f'<td>{r["avg_seed"]:.1f}</td></tr>')
            st.markdown('<table class="po-t"><thead><tr><th>Team</th><th>Record</th><th>~Pts/wk</th>'
                        '<th>Playoffs</th><th>~Seed</th></tr></thead><tbody>' + "".join(body)
                        + '</tbody></table>', unsafe_allow_html=True)
            st.markdown(f'<div class="po-note">The line under the {_ordinal(pt)} team is the cut. '
                        '~Pts/wk is the strength each team is simulated at: its best lineup by this '
                        "week's projections, blended 60/40 with its actual scoring once two weeks are in.</div>",
                        unsafe_allow_html=True)
    if me and slate is not None:
        with st.expander(f"**Your players in the playoff weeks**  ·  weeks {pw_txt} strength of schedule", expanded=not sim):
            rows = slate.get("rows") or []
            if not rows:
                st.markdown('<div class="po-note">No playoff-week schedule yet.</div>', unsafe_allow_html=True)
            else:
                head = "".join(f"<th>Wk {w}</th>" for w in pw)
                body = []
                for r in rows:
                    cells = "".join(f'<td>{_e(opp)}' + (f' <span style="opacity:.6">#{rk}</span>' if rk else "")
                                    + '</td>' for _w, opp, rk in r["weeks"])
                    g = r["grade"]
                    chip = (f'<span class="chip {g}">{ {"easy": "easy slate", "hard": "hard slate", "avg": "average"}[g] }</span>'
                            if g else "—")
                    body.append(f'<tr><td>{_e(r["name"])} <span style="opacity:.6">{_e(r["pos"])}</span></td>'
                                f'{cells}<td>{chip}</td></tr>')
                st.markdown(f'<table class="po-t"><thead><tr><th>Starter</th>{head}<th>Grade</th></tr></thead>'
                            '<tbody>' + "".join(body) + '</tbody></table>', unsafe_allow_html=True)
                st.markdown(f'<div class="po-note">#N is the opponent\'s rank against that position by '
                            f'fantasy points allowed per game ({_e(slate.get("label"))}); 1 is the stingiest '
                            f'of {slate.get("n_def", 32)}.</div>', unsafe_allow_html=True)


def _arc(out: dict, me: str, name_of: Callable[[str], str], pt: int) -> None:
    sim, t = out["sim"], out["teams"][me]
    seeds = sim["seeds"]
    top = max(seeds) or 1
    likely = seeds.index(max(seeds)) + 1
    bars = []
    for i, p in enumerate(seeds):
        cls = " ".join(x for x in ("in" if i < pt else "", "zero" if p == 0 else "",
                                   "top" if i + 1 == likely else "") if x)
        h = 3 if p == 0 else max(6, 78 * p / top)
        bars.append(f'<div class="po-sd {cls}"><b>{p}%</b><i style="height:{h:.0f}px"></i><span>{i + 1}</span></div>')
    rec = f'{t["wins"]}–{t["losses"]}' + (f'–{t["ties"]}' if t.get("ties") else "")
    st.markdown(f'<div class="po-box"><div class="po-k">Where you finish · {rec} now · 10,000 seasons</div>'
                f'<div class="po-seeds">{"".join(bars)}</div>'
                f'<div class="po-cap">Top {pt} make it. Most likely: <b>{_ordinal(likely)}</b>.</div></div>',
                unsafe_allow_html=True)
    weeks = sim.get("weeks") or []
    if not weeks:
        return
    # The biggest game is the one whose RESULT is in doubt AND moves the odds:
    # a 98% favourite you'd be crushed to lose is not where the season turns.
    lev = lambda w: w["swing"] * 4 * (w["p_win"] / 100) * (1 - w["p_win"] / 100)  # noqa: E731
    big = max(weeks, key=lev)
    cells = []
    for w in weeks:
        tn = _tone(w["p_win"])
        cells.append(f'<div class="po-wk{" big" if (w is big and lev(big) >= 3) else ""}">'
                     f'<span>W{w["week"]}</span><b class="{tn}">{w["p_win"]}</b>'
                     f'<i class="{tn}" style="height:{max(4, w["p_win"] * 0.42):.0f}px"></i>'
                     f'<em>{_e(name_of(w["opp"]))}</em></div>')
    st.markdown(f'<div class="po-k" style="margin-top:16px">Week by week · your win %</div>'
                f'<div class="po-strip2" style="grid-template-columns:repeat({len(weeks)},minmax(0,1fr))">'
                + "".join(cells) + '</div>', unsafe_allow_html=True)
    if lev(big) >= 3:
        st.markdown(f'<div class="po-big"><div class="po-k">Biggest game<b>Week {big["week"]} · vs '
                    f'{_e(name_of(big["opp"]))} · {big["p_win"]}%</b></div>'
                    f'<div>Win it and your odds go to <b class="po-g">{big["if_win"]}%</b>; lose and they '
                    f'drop to <b class="po-d">{big["if_lose"]}%</b>. No other game is both this close '
                    f'and this decisive.</div></div>', unsafe_allow_html=True)
