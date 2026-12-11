"""Old-school Eastbay '90s theme: purple/gold/black duotone magazine look —
brush-script wordmark, yellow cut-out frames, white/black label tags, gritty
halftone field. Shared CSS for the custom HTML surfaces (leaderboard, team
cards, draft board) plus purple-duotone, gold-framed Sleeper headshots.
"""
from __future__ import annotations

import math

_ASSETS = None  # (sneaker assets no longer used; section icon is an inline SVG)

SLEEPER_IMG = "https://sleepercdn.com/content/nfl/players/thumb/{pid}.jpg"
SLEEPER_DEFAULT = "https://sleepercdn.com/images/v2/icons/player_default.webp"
ESPN_IMG = "https://a.espncdn.com/i/headshots/nfl/players/full/{eid}.png"

# sleeper_pid -> espn player/headshot id, populated by app at startup
# (set_espn_ids). Lets newly-added rookies — who have no Sleeper photo — fall
# back to ESPN's headshot before the generic silhouette.
_ESPN_BY_PID: dict = {}


def set_espn_ids(mapping: dict) -> None:
    _ESPN_BY_PID.clear()
    _ESPN_BY_PID.update({str(k): str(v) for k, v in mapping.items() if v})


# Eastbay palette
PURPLE = "#4b2d9f"
PURPLE_L = "#7a5bd8"
PURPLE_D = "#2a1a5e"
GOLD = "#ffce1f"
GOLD_D = "#e0a400"
INK = "#0d0a14"
CYAN = "#3fd0e8"
RED = "#ff4f4f"
TEAL = "#1f8a5b"   # good
AMBER = "#b07400"  # warning

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=Oswald:wght@500;600;700&family=Yellowtail&family=Anton&family=Playfair+Display:ital,wght@0,700;1,700&family=Roboto+Mono:wght@500&display=swap');

:root{
  --bg:#f4f0e6; --panel:#ffffff; --panel2:#f3eef9;
  --purple:#4b2d9f; --purple-d:#2a1a5e; --purple-l:#7a5bd8;
  --gold:#ffce1f; --gold-d:#c99700; --cyan:#2390c0; --red:#d6336c;
  --ink:#241a40; --muted:#6f6593; --line:#e3dcf2;
  /* type: Oswald display, Inter for text and every number (tabular figures);
     Yellowtail is the wordmark only (an inline SVG, see theme.wordmark_html) */
  --font-display:'Oswald', system-ui, sans-serif; --font-body:'Inter', system-ui, sans-serif;
  --mono:'Inter', system-ui, sans-serif; --display-ls:.4px; --display-wt:600;
  /* flattened kit: purple surfaces, gold highlights, no gradients or glow */
  --royal:var(--purple); --trim:var(--gold); --accent:var(--purple);
  --teal:#1f8a5b; --amber:#b07400; --g1:var(--gold-d);
  --grad:linear-gradient(var(--purple), var(--purple));
  --hl:linear-gradient(var(--gold-d), var(--gold-d));
}

/* light cream/lavender magazine field */
.stApp{ background:var(--bg); }
html, body, [class*="css"]{ font-family:var(--font-body); color:var(--ink);
  font-variant-numeric:tabular-nums; }

/* the masthead sits flush at the top of the page: no Streamlit header strip
   (it is a 60px overlay whose toolbar would sit on the purple band), no top
   padding on the content column, and no flex gap left by style-only markdown
   elements — the theme's own <style> element comes before the masthead, and
   an empty element still takes the column's 16px gap. A display:none
   element's <style> still applies. */
[data-testid="stHeader"]{ height:0; min-height:0; background:transparent; }
[data-testid="stToolbar"], [data-testid="stDecoration"], [data-testid="stStatusWidget"],
[data-testid="stAppDeployButton"], #MainMenu{ display:none !important; }
[data-testid="stElementContainer"]:has(> [data-testid="stMarkdown"] [data-testid="stMarkdownContainer"] > style):not(:has([data-testid="stMarkdownContainer"] > :not(style))){
  display:none !important; }
/* no sidebar anywhere in this app — hide Streamlit's collapsed-sidebar
   toggle so there's no dangling entry point to an empty panel. */
[data-testid="stSidebarCollapsedControl"]{ display:none !important; }

/* headings — heavy condensed caps. h2 = magazine "panel" bar. */
h1,h2,h3{ font-family:var(--font-display) !important; font-weight:600 !important; letter-spacing:2px; text-transform:uppercase; }
h1, h1 *{ color:var(--purple) !important; }
h2{ background:var(--purple); border-bottom:3px solid var(--gold);
  padding:9px 14px; display:flex; align-items:center; box-shadow:5px 5px 0 rgba(123,91,216,.18); }
h2, h2 *{ color:#fff !important; }
h3, h3 *{ color:var(--purple-d) !important; }

.stButton>button{ font-family:var(--font-display); font-weight:600; letter-spacing:2px; text-transform:uppercase;
  background:var(--gold); color:var(--purple-d); border:none; border-radius:0; }
.stButton>button:hover{ background:var(--purple); color:#fff; box-shadow:0 0 0 2px var(--gold); }

/* ---- shared custom tables ---- */
/* No boxed card around tables — the gold header row + striped rows carry
   the structure, so the table sits directly on the page like everything else. */
.neonwrap{ overflow:auto; max-height:72vh; }
/* Plain rows on a bottom border, no card/box around the table — the gold
   underline on th and the row dividers are the only structure, so it reads
   as a list that sits on the page rather than a boxed data-grid. */
table.lb{ width:100%; border-collapse:collapse; font-family:var(--font-body); font-size:14px; }
table.lb th{ color:var(--muted); text-transform:uppercase; letter-spacing:1px;
  font-family:var(--font-display); font-weight:600; font-size:11px; text-align:left; padding:8px 10px;
  border-bottom:2px solid var(--gold); position:sticky; top:0; z-index:5; background:var(--bg); }
table.lb th.r{ text-align:right; }
table.lb td{ padding:7px 10px; border-bottom:1px solid var(--line); color:var(--ink); }
table.lb tr:hover td{ background:rgba(75,45,159,.04); }
table.lb tr.kept td{ background:linear-gradient(90deg, rgba(255,206,31,.30), rgba(255,206,31,.06)); }
table.lb tr.kept td:first-child{ box-shadow:inset 4px 0 0 var(--gold-d); }
.lb .rk{ font-family:var(--font-display); font-weight:600; color:var(--gold-d); width:34px; text-align:center; }
.lb .pl{ font-weight:600; color:var(--ink); }
.lb .pos{ color:var(--muted); font-size:11px; font-weight:600; white-space:nowrap; }
.lb .val{ font-family:var(--font-display); font-weight:600; color:#1c9b63; text-align:right; letter-spacing:1px; }
.lb .num{ text-align:right; color:var(--ink); }
.lb .kept-badge{ color:var(--purple-d); background:var(--gold); font-weight:700; font-size:10px;
  font-family:var(--font-display); font-weight:600; padding:1px 6px; text-transform:uppercase; letter-spacing:1px; }
.lb .rk-badge{ color:var(--purple-d); background:var(--gold); font-weight:700; font-size:10px;
  font-family:var(--font-display); font-weight:600; padding:1px 6px; text-transform:uppercase; letter-spacing:1px; margin-left:4px; }
.lb .fa-tag{ color:var(--cyan); font-weight:600; font-size:12px; font-style:italic; }
table.lb tr.fa td{ background:rgba(35,144,192,.08); }
table.lb tr.rd-sep td{ background:var(--purple-d); color:var(--gold); font-family:var(--font-display); font-weight:600;
  letter-spacing:2px; text-transform:uppercase; font-size:12px; padding:5px 12px;
  position:sticky; top:38px; z-index:4; }

/* purple-duotone, gold-framed headshots (full colour on hover) */
.hs{ width:32px; height:32px; border-radius:4px; object-fit:cover; vertical-align:middle;
  background:#ece5fb; border:2px solid var(--gold-d); margin-right:9px;
  filter:grayscale(1) contrast(1.05) sepia(.55) hue-rotate(205deg) saturate(1.9) brightness(1.02);
  transition:filter .15s; }
.hs:hover{ filter:none; }
/* Round, full-color (no duotone) at this size — the stylized filter reads
   fine at 32px+ elsewhere on the site but turns to mush at grid size. A
   two-layer ring (solid white, then a dark hairline outside it) keeps the
   photo visually separated from the cell's tint no matter how pale that
   tint is — a single white ring nearly disappears against a light tint. */
.hs-sm{ width:32px; height:32px; border-radius:50%; object-fit:cover; flex:none;
  background:#ece5fb; border:2px solid #fff;
  box-shadow:0 0 0 1px rgba(42,26,94,.4); }
.dbplayer{ display:flex; align-items:center; gap:7px; margin-top:3px; width:100%; }
.dbplayer-txt{ min-width:0; line-height:1.2; flex:1 1 auto; }
.dbplayer-txt b{ display:-webkit-box; -webkit-box-orient:vertical; -webkit-line-clamp:2;
  overflow:hidden; font-size:11.5px; font-weight:700; white-space:normal; }
.dbplayer-txt .pos{ font-size:9px; white-space:nowrap; }
.posdot{ display:inline-block; width:7px;height:7px;border-radius:50%;margin-right:5px;vertical-align:middle;}
.p-QB{background:var(--gold-d);} .p-RB{background:var(--purple-l);} .p-WR{background:var(--cyan);} .p-TE{background:var(--red);}

/* stat cards (Superlatives, lottery draw order) — thin border + left accent
   rail, no drop shadow or gold top-bar, echoing the Draft Capital rows and
   contract cards rather than a heavier boxed style of its own. */
.kcards{ display:grid; grid-template-columns:repeat(4,1fr); gap:10px; }
.kcard{ border:1px solid var(--line); border-radius:10px; background:#fff;
  padding:12px 14px; position:relative; overflow:hidden; box-shadow:0 2px 6px rgba(75,45,159,.05); }
.kcard::before{ content:""; position:absolute; left:0; top:0; bottom:0; width:3px; background:var(--gold-d); }
.kcard h4{ font-family:var(--font-display); font-weight:600; font-size:10.5px; letter-spacing:.6px;
  text-transform:uppercase; color:var(--muted); margin:0 0 4px; }
.kcard .who{ font-family:var(--font-display); font-weight:600; font-size:16px; color:var(--purple-d); }
.kcard .sub{ font-size:11.5px; color:var(--muted); margin-top:3px; }

/* lottery draw-order reveal — a single-line row list, same idea as the
   Draft Capital rows, instead of a grid of boxed cards. */
.draw-list{ display:flex; flex-direction:column; gap:6px; }
.draw-row{ display:flex; align-items:center; gap:12px; border:1px solid var(--line);
  border-radius:10px; background:#fff; padding:10px 14px; box-shadow:0 2px 6px rgba(75,45,159,.05); }
.draw-row .pickno{ font-family:var(--font-display); font-weight:600; font-size:18px; color:var(--gold-d);
  width:28px; text-align:center; flex:none; }
.draw-row .who{ font-family:var(--font-display); font-weight:600; font-size:15px; color:var(--purple-d); }
.draw-row .sub{ font-size:11.5px; color:var(--muted); }

/* draft board */
/* opaque base so the page's own decorative diagonal-line texture can't
   show through a cell's translucent state color (traded/conflict/position
   tints are all rgba, same reason table.lb needed this) */
table.dboard{ width:100%; border-collapse:collapse; table-layout:fixed; font-family:var(--font-body); font-size:12px; background:#fff; }
table.dboard th{ background:var(--gold); color:var(--purple-d); text-align:center; font-family:var(--font-display); font-weight:600;
  font-size:11px; padding:5px; border:1px solid #fff; text-transform:uppercase; letter-spacing:1px; }
.dbcell{ border:1px solid var(--line); padding:4px 5px; vertical-align:top; height:64px; }
table.dboard td.dbcell{ padding:3px 4px; }
.dbpick{ color:var(--muted); font-size:9px; white-space:nowrap; }
.db-base{ background:#faf7ff; color:#8a7fb3; }
.db-traded{ background:rgba(255,206,31,.28); color:var(--gold-d); }
.db-conflict{ background:rgba(214,51,108,.14); color:#b3235a; box-shadow:inset 0 0 0 1px rgba(214,51,108,.4); }
.db-rd{ background:var(--purple); color:var(--gold); font-family:var(--font-display); font-weight:600; text-align:center; white-space:nowrap; }
.db-open{ background:#fff; color:var(--muted); }
.dbtrade{ display:block; margin-top:2px; font-size:8px; color:var(--gold-d); font-weight:600; white-space:nowrap; }
.db-open.db-onclock{ background:rgba(255,206,31,.30); box-shadow:inset 0 0 0 2px var(--gold-d);
  animation:onclock-pulse 2s ease-in-out infinite; }
@keyframes onclock-pulse{ 0%,100%{ box-shadow:inset 0 0 0 2px var(--gold-d);} 50%{ box-shadow:inset 0 0 0 2px rgba(201,151,0,.35);} }
@media (prefers-reduced-motion: reduce){ .db-open.db-onclock{ animation:none !important; } }

/* live draft: on-the-clock banner + pick-entry panel */
.ld-clock{ display:flex; align-items:center; justify-content:space-between; gap:14px;
  background:#fff; border:2px solid var(--gold); border-radius:12px; padding:14px 18px; margin-bottom:14px; }
.ld-clock .who{ font-family:var(--font-display); font-weight:600; font-size:19px; color:var(--purple-d); }
.ld-clock .meta{ font-size:12px; color:var(--muted); margin-top:2px; }
.ld-clock .badge{ font-family:var(--font-display); font-weight:600; font-size:12px; background:var(--gold); color:var(--purple-d);
  padding:6px 12px; border-radius:999px; white-space:nowrap; }
.ld-recent{ display:flex; flex-direction:column; gap:6px; }
.ld-recent-row{ display:flex; align-items:center; gap:10px; padding:7px 10px; border:1px solid var(--line);
  border-radius:9px; font-size:12.5px; }
.ld-recent-row .pk{ font-family:var(--font-display); font-weight:600; color:var(--gold-d); width:34px; flex:none; }
.ld-recent-row .nm{ font-weight:700; flex:1; }

/* thin phase status line, persistent on every page, inside the top bar
   band above the gold rule (replaces the old corner liquid-ring chip). */
.status-line{ display:flex; align-items:center; justify-content:center; gap:6px;
  margin-top:9px; font-family:var(--font-body); font-weight:700; font-size:11.5px;
  color:var(--purple-d); text-transform:uppercase; letter-spacing:.4px; }
.status-line .dot{ width:5px; height:5px; border-radius:50%; background:var(--gold-d); flex:none; }
.status-line .muted{ color:var(--muted); font-weight:500; text-transform:none; letter-spacing:0; }

/* fixed bottom pill nav — replaces the old static top bar. Leave room at
   the foot of the page so content never sits under it. */
[data-testid="stAppViewContainer"] .block-container{ padding-bottom:92px !important; }
.bottom-bar-wrap{ position:fixed; left:0; right:0; bottom:max(16px, env(safe-area-inset-bottom)); display:flex;
  justify-content:center; z-index:1000; pointer-events:none; }
.bottom-bar{ pointer-events:auto; display:flex; align-items:center; gap:2px;
  background:rgba(255,255,255,.97); backdrop-filter:blur(10px);
  border:2px solid var(--purple); border-radius:999px; padding:5px 8px;
  box-shadow:0 12px 30px rgba(75,45,159,.28); }
.navlink{ font-family:var(--font-display); font-weight:600; text-transform:uppercase; letter-spacing:.6px; font-size:12px;
  color:var(--purple) !important; text-decoration:none !important; padding:9px 16px !important;
  border-radius:999px !important; border:none !important; background:none; transition:opacity .2s, background .2s;
  white-space:nowrap; opacity:.72; cursor:pointer; touch-action:manipulation;
  -webkit-tap-highlight-color:transparent; user-select:none; }
.navlink:hover{ opacity:1; }
.navlink.active{ opacity:1; background:var(--gold); color:var(--purple-d) !important; }

/* bottom-bar popover — Pre-Season / In-Season drill down into their
   sub-pages from a sheet anchored above the bar, instead of jumping
   straight to a page and landing at the top of a long nested-tabs stack. */
.bb-scrim{ position:fixed; inset:0; background:rgba(42,26,94,0); pointer-events:none;
  transition:background .25s; z-index:998; }
.bb-scrim.on{ background:rgba(42,26,94,.35); pointer-events:auto; }
.bb-pop{ position:fixed; left:50%; bottom:76px; transform:translate(-50%,10px) scale(.96);
  width:min(340px, calc(100% - 32px)); background:#fff; border:2px solid var(--purple);
  border-radius:16px; padding:8px; box-shadow:0 16px 44px rgba(42,26,94,.35); opacity:0;
  pointer-events:none; transition:opacity .2s ease, transform .2s ease; z-index:999; }
.bb-pop.on{ opacity:1; pointer-events:auto; transform:translate(-50%,0) scale(1); }
.bb-pop-head{ display:flex; align-items:center; gap:8px; padding:8px 10px 10px; }
.bb-pop-title{ font-family:var(--font-display); font-weight:600; font-size:12px; text-transform:uppercase;
  letter-spacing:.5px; color:var(--purple); }
/* every leaf in the section, one flat list — no group-then-leaf drill-down */
.bb-pop-list{ max-height:min(360px, 60vh); overflow-y:auto; }
.bb-sec-label{ font-family:var(--font-display); font-weight:600; font-size:10.5px; font-weight:400;
  letter-spacing:.6px; text-transform:uppercase; color:var(--gold-d); padding:10px 12px 3px; }
.bb-sec-label:first-child{ padding-top:4px; }
.bb-pop-item{ display:block; padding:10px 12px;
  border-radius:10px; font-family:var(--font-body); font-size:13.5px; font-weight:600; color:var(--ink) !important;
  text-decoration:none !important; cursor:pointer; transition:background .15s;
  touch-action:manipulation; -webkit-tap-highlight-color:transparent; }
.bb-pop-item:hover{ background:var(--panel2); }
.bb-pop-item.leaf-active{ background:rgba(255,206,31,.22); }
.bb-pop-item.leaf-active .lbl{ color:var(--purple-d); }

/* sub-tabs (st.tabs) -> gold accent */
[data-baseweb="tab-list"]{ border-bottom:2px solid var(--line) !important; }
button[data-baseweb="tab"] [data-testid="stMarkdownContainer"] p{ font-family:var(--font-display); font-weight:600; letter-spacing:1px; text-transform:uppercase; font-size:14px; }
[data-baseweb="tab-highlight"]{ background:var(--gold-d) !important; }
button[data-baseweb="tab"][aria-selected="true"]{ color:var(--gold-d) !important; }

/* ---------------- mobile ---------------- */
/* per-team collapsible contract-card sections — plain HTML <details>/<summary>
   instead of st.expander, so each one can carry its own accent color. */
details.team-details{ border:1px solid var(--line); border-left:4px solid var(--purple);
  background:#fff; margin-bottom:10px; overflow:hidden; box-shadow:0 4px 12px rgba(75,45,159,.06); }
details.team-details summary{ list-style:none; cursor:pointer; padding:13px 16px;
  font-family:var(--font-display); font-weight:600; letter-spacing:.3px; font-size:15px; color:var(--purple-d);
  transition:background .12s; }
details.team-details summary::-webkit-details-marker{ display:none; }
details.team-details summary:hover{ background:rgba(255,206,31,.10); }
details.team-details .team-details-body{ padding:6px 16px 16px; }
details.team-details .empty-note{ color:var(--muted); font-size:13px; padding:0 0 4px; margin:0; }

/* two-tone heading accent — wrap the one word that matters in <span class="g"> */
.g{ background:none; -webkit-text-fill-color:var(--purple-l); color:var(--purple-l); }
/* a bare h2 stays the filled purple/gold panel bar; opt any heading into the
   two-tone look (no filled bar, no white text) with this class instead */
h2.two-tone{ background:none !important; border:none !important; box-shadow:none !important;
  padding:0 !important; display:block !important; color:var(--purple) !important;
  font-size:1.55rem !important; margin-bottom:4px !important; }
h2.two-tone, h2.two-tone *{ color:var(--purple) !important; }
h2.two-tone .g{ -webkit-text-fill-color:var(--purple-l) !important; color:var(--purple-l) !important; }

/* ---------------- glance panel: liquid-fill gauges ---------------- */
.glance{ border:1px solid var(--gold-d); background:#fff; margin:14px 0 26px;
  padding:20px 26px; box-shadow:0 8px 26px rgba(75,45,159,.10); position:relative; }
.glance::before{ content:""; position:absolute; left:0; top:0; bottom:0; width:5px; background:var(--gold); }
.glance-stats{ display:flex; gap:40px; flex-wrap:wrap; }
.gstat{ display:flex; align-items:center; gap:16px; }
.liq-ring{ position:relative; display:inline-flex; }
.liq-ring svg{ display:block; }
.liq-val{ position:absolute; inset:0; display:flex; flex-direction:column; align-items:center;
  justify-content:center; text-align:center; line-height:1.1; pointer-events:none; }
.liq-val b{ font-family:var(--font-display); font-weight:600; color:var(--purple-d); }
.liq-val small{ font-size:8px; color:var(--muted); text-transform:uppercase; letter-spacing:.4px; }
.gstat .txt .lbl{ font-family:var(--font-display); font-weight:600; font-size:11px; letter-spacing:.8px; text-transform:uppercase; color:var(--purple); }
.gstat .txt .sub{ font-size:12.5px; color:var(--muted); margin-top:3px; max-width:190px; }
.liq-bob{ transform:translateY(var(--sy,0px)); }
.liq-wv.front{ animation:liq-front 7s linear infinite; }
.liq-wv.back{ animation:liq-back 11s linear infinite; }
@keyframes liq-front{ from{ transform:translateX(0);} to{ transform:translateX(-200px);} }
@keyframes liq-back{ from{ transform:translateX(0);} to{ transform:translateX(200px);} }
@media (prefers-reduced-motion: reduce){ .liq-wv.front, .liq-wv.back{ animation:none !important; } }

/* ---------------- lean chips + value coloring (shared) ---------------- */
.val-pos{ color:#1c9b63; font-weight:600; }
.val-neg{ color:var(--red); font-weight:600; }
.chip{ display:inline-block; font-family:var(--font-display); font-weight:600; font-size:10px; letter-spacing:.6px;
  text-transform:uppercase; padding:3px 9px; }
.chip.win-now{ background:rgba(28,155,99,.14); color:#1c9b63; border:1px solid rgba(28,155,99,.4); }
.chip.rebuild{ background:rgba(214,51,108,.12); color:var(--red); border:1px solid rgba(214,51,108,.4); }
.chip.balanced{ background:rgba(75,45,159,.08); color:var(--purple); border:1px solid rgba(75,45,159,.3); }

/* ---------------- draft capital: ranked, expandable cards ---------------- */
.dc-list{ display:flex; flex-direction:column; gap:10px; }
details.dc-row{ background:#fff; border:1px solid var(--line); border-radius:12px; overflow:hidden;
  box-shadow:0 3px 10px rgba(75,45,159,.06); }
details.dc-row summary{ list-style:none; cursor:pointer; display:grid;
  grid-template-columns:2.2rem 1fr auto; align-items:start; gap:14px; padding:14px 18px;
  transition:background .12s; }
details.dc-row summary::-webkit-details-marker{ display:none; }
details.dc-row summary:hover{ background:rgba(255,206,31,.08); }
.dc-rank{ font-family:var(--font-display); font-weight:600; font-size:17px; color:var(--gold-d); text-align:center; }
.dc-main b{ display:block; font-family:var(--font-body); font-weight:700; font-size:15px; color:var(--ink); }
.dc-meta{ display:flex; gap:6px; flex-wrap:wrap; margin-top:7px; }
.dc-stat{ text-align:right; min-width:110px; }
.dc-stat b{ display:block; font-family:var(--font-display); font-weight:600; font-size:19px; line-height:1; }
.dc-stat small{ font-size:9.5px; color:var(--muted); text-transform:uppercase; letter-spacing:.5px; }
.dc-bar{ display:block; width:90px; height:5px; border-radius:3px; background:var(--panel2);
  overflow:hidden; margin:6px 0 0 auto; }
.dc-bar span{ display:block; height:100%; }
.dc-bar span.val-pos{ background:#1c9b63; }
.dc-bar span.val-neg{ background:var(--red); }
.dc-body{ padding:2px 18px 18px; border-top:1px solid var(--line); margin-top:2px; }

/* ---------------- contract cards (full browse grid) ---------------- */
.kr-section{ margin-bottom:26px; }
.kr-section-head{ display:flex; align-items:baseline; justify-content:space-between; gap:14px; margin-bottom:12px; }
.kr-section-head h3{ font-family:var(--font-display) !important; font-weight:600 !important; font-size:20px !important;
  font-weight:400 !important; letter-spacing:.3px; margin:0 !important; color:var(--purple-d) !important; }
.kr-section-head .tag{ font-family:var(--font-body); font-weight:600; font-size:10.5px; letter-spacing:.6px;
  text-transform:uppercase; color:var(--purple); }
.contract-grid{ display:grid; grid-template-columns:repeat(2,1fr); gap:12px; }
.ccard{ border:1px solid var(--line); border-radius:0; padding:13px 15px 14px; position:relative;
  background:#fff; overflow:hidden; box-shadow:0 4px 12px rgba(75,45,159,.06); transition:box-shadow .15s; }
.ccard:hover{ box-shadow:0 6px 18px rgba(75,45,159,.14); }
.ccard::before{ content:""; position:absolute; left:0; top:0; bottom:0; width:4px; background:var(--muted); }
.ccard.pos-QB::before{ background:var(--gold-d); }
.ccard.pos-RB::before{ background:var(--purple-l); }
.ccard.pos-WR::before{ background:var(--cyan); }
.ccard.pos-TE::before{ background:var(--red); }
.ccard.wall{ box-shadow:inset 0 0 0 1px rgba(214,51,108,.5); }
.ccard.ineligible{ opacity:.55; }
.ccard-top{ display:flex; justify-content:space-between; align-items:flex-start; gap:10px; }
.ccard h4{ font-family:var(--font-display); font-weight:600; font-size:17px; color:var(--purple-d); margin:0; letter-spacing:.2px; line-height:1.15; }
.ccard .pos{ font-size:11px; color:var(--muted); margin-top:1px; }
.ccard .cost{ text-align:right; }
.ccard .cost b{ font-family:var(--font-display); font-weight:600; font-size:17px; color:var(--gold-d); display:block; line-height:1; font-weight:400; }
.ccard .cost small{ font-size:9px; color:var(--muted); text-transform:uppercase; letter-spacing:.5px; }
.ccard .pips{ display:flex; gap:4px; margin:8px 0 7px; }
.ccard .pip{ width:15px; height:6px; background:var(--line); }
.ccard .pip.on{ background:var(--purple); }
.ccard .badges{ display:flex; gap:6px; flex-wrap:wrap; margin-bottom:4px; }
.ccard .badge{ font-family:var(--font-body); font-weight:600; font-size:9.5px; letter-spacing:.3px; text-transform:uppercase;
  padding:3px 7px; border:1px solid var(--line); color:var(--muted); background:var(--panel2); }
.ccard .badge.rookie{ background:rgba(123,91,216,.12); border-color:rgba(123,91,216,.35); color:var(--purple); }
.ccard .badge.surplus-pos{ background:rgba(28,155,99,.12); border-color:rgba(28,155,99,.35); color:#1c9b63; }
.ccard .badge.surplus-neg{ background:rgba(214,51,108,.12); border-color:rgba(214,51,108,.35); color:var(--red); }
.ccard .note{ font-size:11.5px; color:var(--muted); margin-top:1px; }

/* ---------------- recent trades ---------------- */
.trades-wrap{ padding:6px 0; }
.trade{ padding:15px 0; border-bottom:1px solid var(--line); }
.trade:last-child{ border-bottom:none; padding-bottom:2px; }
.trade-teams{ font-size:15px; font-weight:600; margin-bottom:10px; color:var(--ink); }
.trade-teams .vs{ color:var(--muted); font-weight:400; font-size:12px; margin:0 6px; }
.trade-assets{ display:grid; grid-template-columns:repeat(auto-fit,minmax(220px,1fr)); gap:16px; }
.trade-assets div b{ display:block; font-size:9.5px; color:var(--muted); text-transform:uppercase;
  letter-spacing:.6px; margin-bottom:7px; font-weight:600; }
.chip.asset{ display:inline-block; font-size:11.5px; background:rgba(75,45,159,.06);
  border:1px solid rgba(75,45,159,.28); color:var(--purple-d); padding:4px 10px; border-radius:999px;
  margin:0 6px 6px 0; text-transform:none; font-family:var(--font-body); font-weight:500; letter-spacing:0; }
.trade-date{ font-size:10.5px; color:var(--muted); margin-top:10px; text-transform:uppercase; letter-spacing:.5px; }

/* ---------------- lottery bars ---------------- */
.lot-wrap{ padding:12px 0 18px; border-top:1px solid var(--line); margin-bottom:8px; }
.lot-head{ display:flex; align-items:baseline; justify-content:space-between; gap:14px; margin-bottom:14px; }
.lot-head h4{ font-family:var(--font-display); font-weight:600; font-size:16px; color:var(--purple-d); margin:0; letter-spacing:.3px; }
.lot-eyebrow{ font-family:var(--font-body); font-weight:600; font-size:10.5px; letter-spacing:.5px; text-transform:uppercase; color:var(--muted); }
.lot-row{ display:flex; align-items:center; gap:14px; padding:8px 0; }
.lot-label{ width:170px; flex:0 0 auto; }
.lot-label b{ display:block; font-size:13.5px; font-weight:600; color:var(--ink); }
.lot-label small{ display:block; font-size:10px; color:var(--muted); margin-top:1px; }
.lot-track{ flex:1; height:20px; background:var(--panel2); border-radius:2px; position:relative; overflow:hidden; }
.lot-fill{ height:100%; background:linear-gradient(90deg, var(--purple), var(--purple-l) 55%, var(--gold-d));
  display:flex; align-items:center; justify-content:flex-end; padding-right:8px; font-size:10.5px;
  color:#fff; font-weight:600; font-variant-numeric:tabular-nums; min-width:2px; }
.lot-pos{ width:26px; text-align:right; font-family:var(--font-display); font-weight:600; color:var(--gold-d); font-size:13px; }

/* ---------------- mobile ---------------- */
/* Kept last in the stylesheet on purpose: every rule in here overrides a
   same-specificity base rule declared earlier (e.g. table.lb, .dc-stat,
   .lot-row), and CSS breaks ties by source order, not by media-query
   presence — a mobile override placed before its base rule loses. */
@media (max-width: 640px){
  /* hide Streamlit's own in-app chrome — the bottom bar is the site's only
     nav here and this stuff just eats space over it. */
  [data-testid="stToolbar"], [data-testid="stDecoration"],
  [data-testid="stStatusWidget"], [data-testid="stAppDeployButton"],
  #MainMenu, footer{ display:none !important; }

  [data-testid="stAppViewContainer"] .block-container{ padding-bottom:84px !important; }
  .bottom-bar-wrap{ bottom:max(10px, env(safe-area-inset-bottom)); }
  .bottom-bar{ gap:0; padding:4px; }
  .navlink{ font-size:10px; padding:8px 11px !important; letter-spacing:.3px; }
  .bb-pop{ bottom:68px; }
  h1{ font-size:1.5rem !important; }
  h2{ font-size:1.25rem !important; }
  h3{ font-size:1.15rem !important; }
  .block-container{ padding-left:.6rem !important; padding-right:.6rem !important; padding-top:0 !important; }
  .neonwrap{ max-height:none !important; }

  

  table.lb{ font-size:11px; }
  table.lb th{ padding:5px 5px; font-size:9px; }
  table.lb td{ padding:4px 5px; }
  .hs{ width:24px; height:24px; margin-right:5px; }
  .lb .rk{ width:20px; }
  .lb .kept-badge, .lb .rk-badge{ font-size:8px; padding:1px 4px; margin-left:3px; }
  .lb-value th:nth-child(5), .lb-value td:nth-child(5),
  .lb-value th:nth-child(7), .lb-value td:nth-child(7){ display:none; }
  .lb-rook th:nth-child(6), .lb-rook td:nth-child(6){ display:none; }
  .lb-odds th:nth-child(8), .lb-odds td:nth-child(8){ display:none; }

  .kcards{ grid-template-columns:1fr 1fr; gap:8px; }
  .kcard{ padding:10px 11px; }
  .kcard .who{ font-size:14px; }

  table.dboard{ font-size:9px; }
  table.dboard th{ padding:3px 2px; font-size:8px; }
  .dbcell{ height:auto; }
  table.dboard td.dbcell{ padding:2px 3px; }
  .db-rd{ font-size:10px; }
  .hs-sm{ display:none; }
  .dbplayer{ gap:0; }
  .dbplayer-txt b{ font-size:9.5px; }
  .dbplayer-txt .pos{ font-size:8px; }

  .glance-stats{ gap:20px !important; }
  .contract-grid{ grid-template-columns:1fr !important; }
  details.team-details summary{ font-size:13px; padding:11px 13px; }
  details.dc-row summary{ grid-template-columns:1.6rem 1fr; padding:12px 14px; }
  .dc-stat{ grid-column:1 / -1; text-align:left; margin-top:8px; }
  .dc-bar{ margin:6px 0 0; }

  .trade-assets{ grid-template-columns:1fr; gap:10px; }

  /* lottery bar rows: stack label above the bar, like kreeper's mobile fix */
  .lot-head{ flex-direction:column; align-items:flex-start; gap:2px; }
  .lot-row{ flex-wrap:wrap; row-gap:4px; }
  .lot-label{ width:auto; flex:1 1 100%; }
  .lot-track{ flex:1 1 auto; }
}
/* masthead — a full-bleed gradient band, not an inset bar. Streamlit caps its
   content column and pads it, so the band is pushed back out to the viewport
   edges with negative margins sized off that padding; 100vw would overflow by
   the scrollbar's width and produce a horizontal scroll. */
.masthead{ display:flex; align-items:center; justify-content:space-between; gap:24px;
  flex-wrap:wrap; background:var(--grad); border-bottom:4px solid var(--trim);
  margin:0 calc(-1 * var(--block-pad)) 26px;
  padding:14px var(--block-pad); }
/* season line — the in-season stand-in for the phase chip */
.mh-meta{ font-family:var(--font-body); font-size:11px; letter-spacing:2.4px;
  text-transform:uppercase; color:rgba(255,255,255,.88); white-space:nowrap; }
.masthead .topbar-chip{ background:rgba(0,0,0,.24); border-color:rgba(255,255,255,.26); }
.masthead .topbar-chip .txt .lbl{ color:#fff; }
.masthead .topbar-chip .txt .sub{ color:rgba(255,255,255,.8); }

/* ---- Home: the mock's own surfaces ---- */

/* money bowls — four big liquid rings across, each with a label and a line
   of explanation under it */
.money-bowls{ display:grid; grid-template-columns:repeat(4,1fr); gap:18px; margin-bottom:18px; }
.money-bowls .bowl{ text-align:center; }
.money-bowls .bowl .liq-ring{ margin:0 auto 10px; }
.money-bowls .bowl .liq-val b{ font-size:23px !important; }
.money-bowls .bl{ font-size:10.5px; letter-spacing:1.8px; text-transform:uppercase; color:var(--ink); }
.money-bowls .bn{ font-size:11px; color:var(--muted); margin-top:4px; line-height:1.4; }
@media (max-width: 760px){
  .money-bowls{ grid-template-columns:repeat(2,1fr); gap:14px; }
}

/* two-line table cell: the thing in bold, who owns it underneath */
table.lb td.two{ padding-top:9px; padding-bottom:9px; }
table.lb td.two b{ display:block; font-weight:700; font-size:13.5px; color:var(--ink); }
table.lb td.two span{ display:block; font-size:11px; color:var(--muted); margin-top:1px; }
table.lb td.two.w b{ color:var(--teal); }
table.lb td.two b .pos{ display:inline !important; color:var(--muted); font-size:10.5px;
  font-weight:400; margin-left:5px; }

/* power bar inside a table row */
/* a plain table cell: display:flex on a <td> drops it out of the row's
   table layout, which floated the bar above its row on phones */
table.lb td.pw{ vertical-align:middle; min-width:56px; }
table.lb th{ white-space:nowrap; }
.pbar{ flex:1; height:5px; background:rgba(36,26,64,.08); border-radius:3px;
  overflow:hidden; min-width:60px; }
.pbar i{ display:block; height:100%; background:var(--hl); }

/* movement / status chip */
.chip{ display:inline-block; font-size:9.5px; letter-spacing:1.1px; text-transform:uppercase;
  border:1px solid var(--line); border-radius:999px; padding:3px 9px; color:var(--muted);
  white-space:nowrap; }
.chip.good{ color:var(--teal); border-color:rgba(31,138,91,.4); }
.chip.bad{ color:var(--red); border-color:rgba(214,51,108,.4); }

/* the explanatory paragraph that follows a dense table */
.sec-note{ font-size:12px; color:var(--muted); line-height:1.6; margin:10px 0 0; max-width:780px; }
.sec-note b{ color:var(--ink); font-weight:600; }

/* section header — title, a hairline rule running to the right edge, and a
   right-aligned micro-caption. Replaces bare <h2> + st.caption stacked, which
   left every section starting with two left-aligned lines and no horizontal
   structure. */
.sechead{ display:flex; align-items:center; gap:16px; margin:34px 0 14px; }
.sechead.page{ margin-top:4px; }
.sechead h2{ font-family:var(--font-display); font-weight:var(--display-wt); font-size:1.55rem; letter-spacing:.4px;
  text-transform:uppercase;
  margin:0 !important; white-space:nowrap; color:var(--ink); }
.sechead .rule{ flex:1; height:1px; background:var(--line); }
.sechead .cap{ font-size:10px; letter-spacing:1.8px; text-transform:uppercase;
  color:var(--muted); white-space:nowrap; }
@media (max-width: 640px){
  .sechead{ gap:10px; margin:24px 0 12px; }
  .sechead .cap{ display:none; }
}

/* the masthead team dropdown: same sheet, hung from the top-right chip */
.bb-pop.bb-pop-me{ top:64px; bottom:auto; left:auto; right:16px; transform:translateY(-8px) scale(.98);
  width:min(300px, calc(100% - 32px)); }
.bb-pop.bb-pop-me.on{ transform:none; }
.bb-pop-item .sub{ font-size:11px; font-weight:500; color:var(--muted); margin-left:12px; white-space:nowrap; }
span.mechip{ cursor:pointer; user-select:none; }
/* ================= This Week: Draft Room layout, Kreeper skin =================
   Hero matchup card, action cards, panel tables, the slate, matchup cards and
   slot-by-slot rows. Ported from the approved remock. */
.mechip{ display:inline-flex; align-items:center; gap:8px; background:rgba(0,0,0,.26);
  border:1px solid rgba(255,255,255,.28); border-radius:999px; padding:4px 12px 4px 4px;
  font-size:12px; font-weight:600; color:#fff !important; text-decoration:none !important; white-space:nowrap; }
.mechip i{ font-style:normal; opacity:.7; }
/* the site-wide link rule ([data-testid=stMarkdownContainer] a, !important)
   would paint the chip, its initials and the picker cards accent-purple */
[data-testid="stMarkdownContainer"] a.mechip{ color:#fff !important; }
[data-testid="stMarkdownContainer"] a.tp{ color:var(--ink) !important; }
[data-testid="stMarkdownContainer"] span.av.av{ color:#fff !important; }   /* .av.av: beats the span reset below */
.mh-right{ display:flex; align-items:center; gap:14px; }
.av{ width:46px; height:46px; border-radius:10px; background:var(--purple); color:#fff; display:inline-flex;
  align-items:center; justify-content:center; font-family:var(--font-display); font-size:17px;
  font-weight:700; flex:0 0 auto; }
.av.sm{ width:24px; height:24px; border-radius:50%; font-size:10px; }
.av.dim{ background:#8f84b3; }
.eyebrow{ font-size:10px; font-weight:600; letter-spacing:1.6px; text-transform:uppercase;
  color:var(--muted); margin:0 0 8px; }
.eyebrow.pad{ margin:16px 0 8px; }

.hero{ position:relative; border:1px solid var(--line); border-radius:14px; overflow:hidden; padding:18px 18px 0;
  background:var(--panel); border-top:3px solid var(--royal); }
.hrow{ display:flex; align-items:center; justify-content:space-between; gap:12px; }
.who{ display:flex; align-items:center; gap:12px; min-width:0; }
.who.r{ text-align:right; }
.who b{ display:block; font-family:var(--font-display); font-size:21px; font-weight:600; line-height:1.1; }
.who em{ font-style:normal; font-size:10px; font-weight:600; letter-spacing:1.2px; text-transform:uppercase; color:var(--muted); }
.wkpill{ font-size:10.5px; font-weight:600; letter-spacing:1.4px; color:var(--purple-d); border:1px solid rgba(255,255,255,.22);
  background:rgba(75,45,159,.22); border-radius:999px; padding:4px 12px; white-space:nowrap; }
.hnum{ display:flex; align-items:baseline; justify-content:space-between; margin:10px 0 8px; }
.hnum .big{ font-family:var(--font-display); font-size:58px; font-weight:600; line-height:1; }
.big.dim{ color:var(--muted); }
.hk{ font-size:10px; font-weight:600; letter-spacing:1.8px; color:var(--muted); text-transform:uppercase; }
.wpbar{ height:10px; border-radius:6px; background:rgba(36,26,64,.08); overflow:hidden; }
.wpbar.sm{ height:6px; margin:10px 0 6px; }
.wpbar i{ display:block; height:100%; background:var(--hl); border-radius:6px; }
.hrow.lab{ margin:8px 0 14px; font-size:11px; color:var(--muted); }
.hrow.lab b{ color:var(--teal); font-size:15px; }
.hcells{ display:grid; grid-template-columns:repeat(4,1fr); margin:0 -18px; border-top:1px solid var(--line); }
.hc{ padding:12px 18px 14px; border-left:1px solid var(--line); }
.hc:first-child{ border-left:none; }
.hc i{ display:block; font-style:normal; font-size:9.5px; font-weight:600; letter-spacing:1.5px; color:var(--muted); text-transform:uppercase; }
.hc b{ display:block; font-family:var(--font-display); font-size:24px; font-weight:600; margin:3px 0 1px; }
.hc b.good{ color:var(--teal); } .hc b.amber{ color:var(--amber); } .hc b.bad{ color:var(--red); }
.hc span{ font-size:11.5px; color:var(--muted); }
.lockline{ font-size:10.5px; font-weight:600; letter-spacing:1.4px; color:var(--muted); margin:14px 0 16px; text-transform:uppercase; }
.lockline b{ color:var(--g1); }

.todo{ --c:var(--amber); display:flex; gap:14px; align-items:center; background:var(--panel);
  border:1px solid var(--line); border-radius:10px; padding:13px 14px; margin-bottom:8px; box-shadow:inset 3px 0 0 var(--c); }
.todo.bad{ --c:var(--red); } .todo.good{ --c:var(--teal); }
.todo .ic{ width:30px; height:30px; border-radius:8px; border:1px solid var(--c); color:var(--c);
  display:flex; align-items:center; justify-content:center; flex:0 0 auto; }
.todo b{ display:block; font-size:14px; font-weight:600; }
.todo span{ font-size:12px; color:var(--muted); }
.todo span b{ display:inline; color:var(--ink); }
.todo .tv{ margin-left:auto; text-align:right; }
.todo .tv b{ font-family:var(--font-display); font-size:22px; color:var(--c); }
.todo .tv i{ font-style:normal; font-size:9px; font-weight:600; letter-spacing:1.4px; color:var(--muted); }
.todo-foot{ font-size:12px; color:var(--muted); background:var(--panel); border:1px solid var(--line);
  border-radius:10px; padding:11px 14px; }
.todo-foot b{ color:var(--ink); }

table.dt{ width:100%; border-collapse:collapse; background:var(--panel); border:1px solid var(--line);
  border-radius:10px; overflow:hidden; font-size:13.5px; }
table.dt td{ padding:8px 12px; border-top:1px solid var(--line); vertical-align:middle; }
table.dt tr:first-child td{ border-top:none; }
table.dt td.two b{ display:block; font-weight:600; font-size:13.5px; }
table.dt td.two span{ display:block; font-size:10.5px; color:var(--muted); margin-top:2px; }
table.dt td.two.w b{ color:var(--teal); }
table.dt td.two b .pos{ display:inline !important; font-size:10px; color:var(--muted); font-weight:500; margin-left:4px; }
table.dt td.rk{ font-family:var(--font-display); font-weight:600; color:var(--muted); font-size:16px; width:30px; text-align:center; }
table.dt td.num{ text-align:right; white-space:nowrap; font-weight:500; }
table.dt td.mut{ color:var(--muted); }
table.dt tr.swap td{ background:rgba(176,116,0,.08); }
.slot{ display:inline-block; min-width:42px; text-align:center; font-size:10px; font-weight:700;
  border:1px solid; border-radius:6px; padding:3px 6px; }
td.barc{ width:30%; }
.bar{ height:6px; border-radius:4px; background:rgba(36,26,64,.08); overflow:hidden; }
.bar i{ display:block; height:100%; background:var(--hl); border-radius:4px; }

.strip{ display:grid; grid-template-columns:repeat(auto-fill,minmax(118px,1fr)); gap:6px; margin-bottom:6px; }
.gm{ display:grid; grid-template-columns:1fr auto; gap:1px 8px; background:var(--panel); border:1px solid var(--line);
  border-radius:8px; padding:8px 10px; font-size:12px; }
.gm b{ text-align:right; } .gm em{ grid-column:1/-1; font-style:normal; font-size:9.5px; font-weight:600;
  letter-spacing:1.2px; color:var(--muted); margin-top:3px; }
.gm.in{ border-color:rgba(31,138,91,.6); } .gm.in em{ color:var(--teal); }
.gm.pre{ border-color:rgba(201,151,0,.55); } .gm.pre em{ color:var(--g1); }
.gm.post{ opacity:.55; padding:6px 9px; font-size:11px; }

.lcard{ background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:12px 14px; }
.lcard.mine{ border-color:rgba(75,45,159,.5); box-shadow:0 0 0 1px rgba(75,45,159,.2) inset; margin-bottom:12px; padding-bottom:4px; }
.lhead{ display:grid; grid-template-columns:1fr auto 1fr; align-items:center; gap:10px; }
.lhead .two b{ font-family:var(--font-display); font-size:17px; font-weight:600; display:block; }
.lhead .two span{ font-size:10.5px; color:var(--muted); display:block; }
.lhead .two:last-child{ text-align:right; }
.lhead .two.w b{ color:var(--teal); }
.ls{ font-family:var(--font-display); font-size:30px; font-weight:600; display:flex; gap:8px; align-items:baseline; }
.ls span{ color:var(--muted); font-size:18px; } .ls .dim{ color:var(--muted); }
.lfoot{ display:flex; justify-content:space-between; font-size:10.5px; color:var(--muted); gap:8px; }
.lfoot b{ color:var(--ink); }
.lgrid{ display:grid; grid-template-columns:repeat(3,1fr); gap:12px; }
.lgrid .lhead{ grid-template-columns:1fr; gap:4px; }
.lgrid .lhead .two:last-child{ text-align:left; }
.lgrid .ls{ font-size:24px; } .lgrid .lfoot .mid{ display:none; }
.forow{ display:grid; grid-template-columns:1fr 64px 1fr; align-items:center; border-top:1px solid var(--line);
  margin:0 -14px; padding:0 14px; }
.fo{ display:flex; align-items:center; justify-content:space-between; gap:10px; padding:8px 0; }
.fo.r{ flex-direction:row-reverse; text-align:right; }
.fn b{ display:block; font-size:13.5px; font-weight:600; }
.fn em{ font-style:normal; font-size:10px; color:var(--muted); }
.fp{ font-family:var(--font-display); font-size:20px; font-weight:600; }
.fo.live .fn em{ color:var(--g1); } .fo.inplay .fn em{ color:var(--teal); }
.fp .proj{ color:var(--muted); font-size:15px; }
.fp .proj::before{ content:"proj "; font-family:var(--font-body); font-size:9px; }
.fm{ display:flex; flex-direction:column; align-items:center; gap:3px; }
.fm i{ font-style:normal; font-size:10px; color:var(--muted); }
.fm i.pos{ color:var(--teal); } .fm i.neg{ color:var(--red); }
.gs{ display:none; }

.picker h3{ font-family:var(--font-display) !important; font-weight:600 !important; font-size:26px !important;
  text-transform:uppercase; margin:2px 0 6px !important; padding:0 !important; }
.picker p{ margin:0 0 14px; font-size:13px; line-height:1.55; color:var(--muted); }
.tpgrid{ display:grid; grid-template-columns:1fr 1fr; gap:8px; }
a.tp{ display:block; border:1px solid var(--line); border-radius:10px; padding:10px 12px; background:var(--panel2);
  text-decoration:none !important; color:var(--ink) !important; }
a.tp b{ display:block; font-size:13.5px; } a.tp em{ font-style:normal; font-size:11px; color:var(--muted); }
a.tp:hover, a.tp.on{ background:linear-gradient(var(--panel2),var(--panel2)) padding-box, var(--hl) border-box;
  border:1px solid transparent; }
.wk-cols{ display:grid; grid-template-columns:1fr 1.15fr; gap:20px; align-items:start; }

/* The theme forces every markdown <span> to --ink (!important) so Streamlit's
   own greys never leak in. These components colour their spans on purpose,
   so they reset to inherit and re-assert their own colours at a higher
   specificity. Slot chips carry their colour in --c because an inline
   `color` would lose to the !important too. */
[data-testid="stMarkdownContainer"] :is(.hero, .todo, .todo-foot, table.dt, .lcard, .strip, .picker, .mh-right, .lockline, .ktray, .kgrid) span{ color:inherit !important; }
[data-testid="stMarkdownContainer"] .hero .big.dim, [data-testid="stMarkdownContainer"] .ls .dim{ color:var(--muted) !important; }
[data-testid="stMarkdownContainer"] :is(.hk, .hc span, .todo div > span, table.dt td.two span, .lhead .two span, .ls span, .fp .proj, .kt span, .kc-top .pos, .ka){ color:var(--muted) !important; }
[data-testid="stMarkdownContainer"] .kgrid span.chip.amber.amber{ color:var(--amber) !important; border-color:rgba(176,116,0,.4); }
[data-testid="stMarkdownContainer"] span.chip.good.good{ color:var(--teal) !important; }
[data-testid="stMarkdownContainer"] span.chip.bad.bad{ color:var(--red) !important; }
/* .slot.slot: out-ranks the inherit reset above, which carries a table.dt */
[data-testid="stMarkdownContainer"] span.slot.slot{ color:var(--c, var(--muted)) !important; border-color:color-mix(in srgb, var(--c, #8a8a95) 35%, transparent);
  background:color-mix(in srgb, var(--c, #8a8a95) 8%, transparent); }

/* keeper outlook: the five-slot tray, then one card per player with his ladder */
.hero.kh{ padding:0; } .hero.kh .hcells{ margin:0; border-top:none; }
.ktray{ display:grid; grid-template-columns:repeat(5,1fr); gap:8px; }
.kt{ background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:12px 10px; text-align:center; }
.kt i{ display:block; font-style:normal; font-size:9.5px; font-weight:600; letter-spacing:1.4px; text-transform:uppercase; color:var(--muted); margin-bottom:8px; }
.kt .kh-img{ width:52px; height:52px; border-radius:50%; object-fit:cover; background:var(--panel2); display:block; margin:0 auto 8px; }
.kt b{ display:block; font-size:13px; font-weight:600; line-height:1.2; }
.kt span{ display:block; font-size:11px; margin-top:3px; }
.kt em{ font-style:normal; font-weight:600; } .kt em.good{ color:var(--teal); } .kt em.bad{ color:var(--red); }
.kt.empty{ border-style:dashed; opacity:.6; } .kt.empty b{ font-family:var(--font-display); font-size:20px; margin:18px 0 4px; }
.kgrid{ display:grid; grid-template-columns:1fr 1fr; gap:10px; }
.kcard2{ display:flex; align-items:center; gap:12px; background:var(--panel); border:1px solid var(--line);
  border-radius:12px; padding:12px 14px; }
.kcard2.keep{ box-shadow:inset 3px 0 0 var(--teal); } .kcard2.next{ box-shadow:inset 3px 0 0 var(--amber); }
.kcard2.blocked{ opacity:.7; } .kcard2.cut{ opacity:.82; }
.kcard2 .kh-img{ width:44px; height:44px; border-radius:50%; object-fit:cover; background:var(--panel2); flex:0 0 auto; }
.kc-main{ flex:1; min-width:0; }
.kc-top{ display:flex; align-items:center; gap:8px; flex-wrap:wrap; }
.kc-top b{ font-size:14px; font-weight:600; } .kc-top .pos{ font-size:11px; }
.kc-top .chip{ margin-left:auto; }
.kladder{ display:flex; align-items:center; gap:6px; margin:8px 0 6px; flex-wrap:wrap; }
.ks{ display:inline-flex; flex-direction:column; align-items:center; background:var(--panel2); border:1px solid var(--line);
  border-radius:8px; padding:3px 9px; min-width:54px; }
.ks i{ font-style:normal; font-size:9px; font-weight:600; letter-spacing:1px; color:var(--muted); }
.ks b{ font-family:var(--font-display); font-size:15px; font-weight:600; }
.ks.now{ border-color:rgba(75,45,159,.55); background:rgba(75,45,159,.12); }
.ka{ font-size:12px; } .kb{ font-size:12px; color:var(--red) !important; font-weight:600; }
.kc-how{ font-size:11px; color:var(--muted); }
.kv{ text-align:right; flex:0 0 auto; }
.kv b{ display:block; font-family:var(--font-display); font-size:24px; font-weight:600; line-height:1; }
.kv i{ font-style:normal; font-size:9px; font-weight:600; letter-spacing:1.2px; color:var(--muted); text-transform:uppercase; }
.kv.good b{ color:var(--teal); } .kv.bad b{ color:var(--red); }

@media (max-width: 760px){
  .wk-cols{ grid-template-columns:1fr; }
  .hero .wkpill, .mh-right .mh-meta{ display:none; }
  .who{ flex:1 1 0; gap:8px; } .who.r{ justify-content:flex-end; }
  .who b{ font-size:15px; } .who em{ font-size:8.5px; letter-spacing:.8px; }
  .av{ width:34px; height:34px; font-size:13px; border-radius:8px; }
  .hnum .big{ font-size:42px; }
  .hcells{ grid-template-columns:1fr 1fr; } .hc:nth-child(3){ border-left:none; }
  .hc:nth-child(n+3){ border-top:1px solid var(--line); } .hc b{ font-size:20px; }
  .lgrid{ grid-template-columns:1fr; }
  .lhead .two b{ font-size:14px; } .ls{ font-size:22px; }
  .gl{ display:none; } .gs{ display:inline; } .fp{ font-size:17px; } .fn b{ font-size:12px; line-height:1.25; }
  .forow{ grid-template-columns:1fr 46px 1fr; } .fo{ gap:6px; } .slot{ min-width:36px; padding:2px 4px; font-size:9px; }
  .tpgrid{ grid-template-columns:1fr; }
  table.lb .pf{ display:none; } .pbar{ min-width:36px; }
  table.lb td.two b{ font-size:12.5px; line-height:1.25; } .chip{ padding:2px 6px; letter-spacing:.4px; }
  .ktray{ grid-template-columns:repeat(3,1fr); } .kgrid{ grid-template-columns:1fr; }
  .kt .kh-img{ width:40px; height:40px; } .kt b{ font-size:12px; }
  td.barc{ width:22%; }
}

/* ---- Kreeper page components used by the ported standings/power pages ---- */
.glance-panel{ border-radius:16px; padding:1px; margin:10px 0 26px; border:1px solid var(--line);
  background:linear-gradient(135deg, rgba(212,177,94,.4), rgba(42,91,176,.28), rgba(106,166,240,.4)); }
.glance-panel-in{ background:var(--panel); border-radius:15px; padding:20px 24px; }
.liquid-stats{ display:flex; gap:36px; flex-wrap:wrap; }
.liquid-stat{ display:flex; align-items:center; gap:14px; }
.liquid-stat .txt .lbl{ font-size:10.5px; text-transform:uppercase; letter-spacing:1px; color:var(--muted); }
.liquid-stat .txt .sub{ font-size:13px; color:var(--ink); margin-top:3px; max-width:180px; }

.faab-pot{ text-align:center; padding:18px 12px; border-radius:12px; border:1px solid transparent;
  background:var(--panel2); border:1px solid var(--line);
  margin-bottom:16px; }
.faab-pot b{ font-family:var(--font-display); font-weight:var(--display-wt); font-size:38px; background:var(--hl); -webkit-background-clip:text;
  background-clip:text; -webkit-text-fill-color:transparent; display:block; line-height:1; }
.faab-pot span{ font-size:12px; color:var(--muted); text-transform:uppercase; letter-spacing:1px; }

/* FAAB burn-down chart */
.burn-wrap{ background:var(--panel2); border:1px solid var(--line); border-radius:12px;
  padding:14px 16px 10px; margin-bottom:16px; }
.burn-svg{ width:100%; height:auto; display:block; }
.burn-legend{ display:flex; flex-wrap:wrap; gap:12px; margin-top:10px; padding-top:10px;
  border-top:1px solid var(--line); }
.burn-key{ display:flex; align-items:center; gap:6px; font-size:11px; color:var(--muted);
  white-space:nowrap; }
.burn-key.on{ color:var(--ink); font-weight:600; }
.burn-key b{ font-family:var(--font-display); font-weight:var(--display-wt); color:var(--ink); }
.burn-dot{ width:9px; height:9px; border-radius:2px; flex:0 0 auto; }

/* standings — the playoff cut line sits UNDER the last qualifying row */
tr.playoff-cut td{ border-bottom:2px solid var(--accent) !important; }

/* weekly scoreboard cards */
.matchups{ display:grid; grid-template-columns:repeat(auto-fit, minmax(230px, 1fr)); gap:12px; }
.matchup{ background:var(--panel2); border:1px solid var(--line); border-radius:12px; padding:12px 14px; }
.mu-row{ display:flex; align-items:center; justify-content:space-between; gap:10px;
  padding:5px 0; font-size:13.5px; color:var(--muted); }
.mu-row.win{ color:var(--ink); font-weight:700; }
.mu-row.win .mu-pts{ color:var(--teal); }
.mu-team{ overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.mu-pts{ font-family:var(--font-display); font-weight:var(--display-wt); font-size:15px; flex:0 0 auto; }
.mu-note{ margin-top:6px; padding-top:6px; border-top:1px solid var(--line);
  font-size:9.5px; text-transform:uppercase; letter-spacing:1px; color:var(--muted); text-align:right; }

/* power ranking movement arrows */
.pr-up{ color:var(--teal); font-weight:700; }
.pr-down{ color:var(--red); font-weight:700; }
.pr-flat{ color:var(--muted); }

.payout-row{ display:flex; align-items:center; gap:14px; background:var(--panel2);
  border:1px solid var(--line); border-radius:12px; padding:14px 16px; }
.payout-row .po-amt{ font-family:var(--font-display); font-weight:var(--display-wt); font-size:26px; line-height:1; white-space:nowrap; }
.payout-row .po-lbl{ font-size:9.5px; text-transform:uppercase; letter-spacing:1.2px; color:var(--muted); }
.payout-row .po-who{ font-size:14px; font-weight:600; color:var(--ink); margin-top:2px; line-height:1.2; }
.payout-row .po-sub{ font-size:11px; color:var(--muted); margin-top:2px; line-height:1.3; }
.burnbar-track{ width:100%; height:8px; border-radius:5px; background:var(--bg); overflow:hidden; }
.burnbar-fill{ height:100%; border-radius:5px; }

/* ---- B&B specifics on top of the ported layout ---- */
/* B&B's ink is dark, so anything sitting on the purple masthead must say
   white explicitly (Kreeper's ink is white, so its chip inherited it). The
   doubled classes out-rank the theme's markdown-span colour reset. */
[data-testid="stMarkdownContainer"] .mh-right span.mechip.mechip,
[data-testid="stMarkdownContainer"] .mh-right .mh-meta.mh-meta{ color:#fff !important; }
.lockline b{ color:var(--purple) !important; }
/* the wordmark (theme.wordmark_html) is the link home: two inline SVG cuts,
   one shown per width — the full lockup with the tagline, and the smaller
   phone cut below 900px, where the tagline would crowd the season line and
   a picked team's chip. The link box is the SVG itself (sized to the drawing,
   swash and drop included), pulled in with negative margins so it takes the
   same 30px (26px on phones) the old script did and the band height never
   changes. Gold keyboard-only focus ring. */
.mh-home{ display:block; flex:0 0 auto; line-height:0; margin:-12px 0; border-radius:6px;
  outline:none; text-decoration:none !important; }
.mh-home:focus-visible{ outline:2px solid var(--gold); outline-offset:0; }
.mh-home .wm{ display:block; overflow:visible; }
.mh-home .wm-phone{ display:none; }
@media (max-width: 899px){
  .mh-home{ margin:-7px 0; }
  .mh-home .wm-full{ display:none; } .mh-home .wm-phone{ display:block; }
}
.masthead .status-line{ margin:0; color:#fff; }
.masthead .status-line .muted{ color:rgba(255,255,255,.75); }
.masthead .status-line .dot{ background:var(--gold); }
/* section headers are plain titles, not B&B's filled purple h2 bar */
.sechead h2{ background:none !important; border:none !important; box-shadow:none !important;
  padding:0 !important; display:block !important; }
.sechead h2, .sechead h2 *{ color:var(--ink) !important; }
.sechead h2 .g{ -webkit-text-fill-color:var(--purple-l) !important; color:var(--purple-l) !important; }
/* the page's content column: 3rem gutters on desktop, 12px on phones (the
   phone rule must use this same selector or it loses on specificity) */
[data-testid="stAppViewContainer"] .block-container{ --block-pad:3rem;
  padding-left:var(--block-pad) !important; padding-right:var(--block-pad) !important; padding-top:0 !important; }
.lb .num{ white-space:nowrap; } table.lb th{ white-space:nowrap; }
@media (max-width: 640px){
  [data-testid="stAppViewContainer"] .block-container{ --block-pad:12px;
    padding-left:var(--block-pad) !important; padding-right:var(--block-pad) !important; padding-top:0 !important; }
  .masthead{ padding-top:10px; padding-bottom:10px; margin-bottom:16px; flex-wrap:nowrap; gap:10px; }
  .mh-home{ margin:-9px 0; }
  .mh-meta{ font-size:9px; letter-spacing:1.2px; flex:0 0 auto; }
  .masthead .status-line{ font-size:10px; }
}

/* injury-risk badge in lineup rows: grey when it's the usual in-game risk,
   amber worth watching, coral high, solid coral out. Doubled classes beat
   the markdown-span colour reset. */
table.dt td.risk{ width:1%; white-space:nowrap; text-align:right; padding-left:4px; padding-right:4px; }
[data-testid="stMarkdownContainer"] :is(td.risk, .xl-r) span.rkp.rkp{ display:inline-block; font-size:10.5px; font-weight:600;
  padding:2px 7px; border-radius:999px; border:1px solid var(--line); color:var(--muted) !important; }
[data-testid="stMarkdownContainer"] :is(td.risk, .xl-r) span.rkp.rkp.watch{ color:var(--amber) !important;
  border-color:color-mix(in srgb, var(--amber) 45%, transparent); }
[data-testid="stMarkdownContainer"] :is(td.risk, .xl-r) span.rkp.rkp.high{ color:var(--red) !important;
  border-color:color-mix(in srgb, var(--red) 50%, transparent); }
[data-testid="stMarkdownContainer"] :is(td.risk, .xl-r) span.rkp.rkp.out{ color:#fff !important; background:var(--red); border-color:var(--red); }

/* ==== The editorial look (from the Draft Room), in B&B purple / gold, on a light page (heroes stay dark) ====
   Royal does the Draft Room's red job (the page wants you to act), black with
   a gold edge its status job; gold where it had cream. Everything sits under
   .kx so the theme's "every markdown span is --ink" rule can be reset once. */
[data-testid="stMarkdownContainer"] .kx span{ color:inherit !important; }
.kx{ --kr:#4b2d9f; --kr2:#7a5bd8; --kg:#ffce1f; --kink:#2a1a5e; --kl:#3d2a78; }
/* heroes */
.kx.bh{ position:relative; display:grid; grid-template-columns:1fr; align-items:end; border-radius:12px; overflow:hidden;
  min-height:200px; margin:0 0 14px; }
.kx.bh.has-grid{ grid-template-columns:1fr auto; }
.kx.bh.royal{ background:var(--kr); } .kx.bh.ink{ background:var(--kink); box-shadow:inset 0 0 0 1px var(--kl); }
.kx.bh.ink::after{ content:""; position:absolute; left:0; top:0; bottom:0; width:5px; background:var(--kg); z-index:3; }
.kx.bh.ink::before{ content:""; position:absolute; right:0; top:0; bottom:0; width:42%; z-index:0;
  background:radial-gradient(ellipse 60% 75% at 72% 100%,rgba(75,45,159,.6),transparent 70%); }
.kx.bh.ink.has-grid::before{ display:none; }
.kx .bh-l{ position:relative; z-index:2; padding:16px 22px 18px; }
[data-testid="stMarkdownContainer"] .kx .bh-k{ display:block; font-size:10.5px; letter-spacing:.18em; font-weight:700; color:var(--kg) !important; text-transform:uppercase; }
[data-testid="stMarkdownContainer"] .kx.royal .bh-k{ color:#ffe58a !important; }
.kx .bh-n{ display:block; font-family:'Anton',sans-serif; font-weight:400; font-size:120px; line-height:.92; color:var(--ink); margin-top:20px; }
.kx.ink .bh-n{ color:var(--kg); }
.kx .bh-l em{ display:block; font-family:'Playfair Display',serif; font-style:italic; font-weight:700; font-size:22px; color:var(--ink);
  margin-top:6px; max-width:46ch; line-height:1.25; }
.kx .bh-l em b{ font-style:normal; text-decoration:underline; text-decoration-color:var(--kg); text-underline-offset:4px; }
.kx .bh-grid{ position:relative; z-index:2; display:grid; grid-template-columns:repeat(2,minmax(140px,1fr)); align-self:stretch;
  border-left:1px solid rgba(255,206,31,.25); }
.kx .bh-grid div{ padding:11px 15px; border-bottom:1px solid rgba(255,206,31,.18); border-right:1px solid rgba(255,206,31,.18); }
[data-testid="stMarkdownContainer"] .kx .bh-grid span{ display:block; font-size:10px; letter-spacing:.14em; color:var(--kg) !important; text-transform:uppercase; }
.kx .bh-grid b{ display:block; font-family:'Anton',sans-serif; font-weight:400; font-size:34px; color:var(--ink); }
.kx .bh-grid i{ font-style:normal; font-size:11.5px; color:var(--muted); }
.kx .bh-duo{ position:absolute; right:3%; bottom:0; height:112%; max-height:260px; object-fit:cover !important; object-position:center bottom !important; z-index:1; }
.kx.royal .bh-duo{ filter:grayscale(1) contrast(1.15); mix-blend-mode:multiply; opacity:.95; }
.kx.ink .bh-duo{ filter:grayscale(1) contrast(1.2); opacity:.8;
  -webkit-mask-image:radial-gradient(ellipse 56% 92% at 50% 100%,#000 62%,transparent 100%); mask-image:radial-gradient(ellipse 56% 92% at 50% 100%,#000 62%,transparent 100%); }
/* scoreboard */
.kx.xb{ display:grid; grid-template-columns:1fr 280px 1fr; border-radius:12px 12px 0 0; overflow:hidden; min-height:176px; }
.kx .xb-s{ display:flex; align-items:flex-end; gap:14px; padding:14px 20px; overflow:hidden; min-width:0; }
.kx .xb-s.me{ background:var(--kr); justify-content:flex-end; } .kx .xb-s.op{ background:var(--kink); box-shadow:inset 0 0 0 1px var(--kl); }
.kx .xb-ph{ height:190px; width:auto; max-width:none; aspect-ratio:350 / 254; object-fit:cover !important; object-position:center bottom !important;
  filter:grayscale(1) contrast(1.2); margin-bottom:-24px; flex:none; }
.kx .xb-s.me .xb-ph{ mix-blend-mode:multiply; }
.kx .xb-s.op .xb-ph{ opacity:.6; -webkit-mask-image:radial-gradient(ellipse 56% 92% at 50% 100%,#000 62%,transparent 100%);
  mask-image:radial-gradient(ellipse 56% 92% at 50% 100%,#000 62%,transparent 100%); }
.kx .xb-t{ min-width:0; } .kx .xb-t b{ white-space:nowrap; } .kx .xb-t i{ display:block; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
[data-testid="stMarkdownContainer"] .kx .xb-t span{ display:block; font-size:10.5px; letter-spacing:.16em; font-weight:700; color:#ffe58a !important;
  text-transform:uppercase; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
[data-testid="stMarkdownContainer"] .kx .xb-s.op .xb-t span{ color:var(--kg) !important; }
.kx .xb-t b{ display:block; font-family:'Anton',sans-serif; font-weight:400; font-size:76px; line-height:.98; color:var(--ink); }
.kx .xb-s.op .xb-t b{ color:#b9b9c2; }
.kx .xb-t i{ font-style:normal; font-size:12px; color:#e4dcfa; } .kx .xb-s.op .xb-t i{ color:var(--muted); }
.kx .xb-m{ background:#1c1238; box-shadow:inset 0 1px 0 var(--kl), inset 0 -1px 0 var(--kl); display:flex; flex-direction:column;
  align-items:center; justify-content:center; padding:10px; }
[data-testid="stMarkdownContainer"] .kx .xb-k{ font-family:'Roboto Mono',monospace; font-size:10px; letter-spacing:.14em; color:var(--kg) !important; text-transform:uppercase; }
.kx .xb-m b{ font-family:'Anton',sans-serif; font-weight:400; font-size:84px; line-height:1; color:var(--kg); }
.kx .xb-m sup{ font-size:30px; }
.kx .xb-m em{ font-family:'Playfair Display',serif; font-style:italic; font-size:16px; color:var(--muted); }
.kx .xb-bar{ width:80%; height:6px; background:var(--kl); border-radius:99px; margin-top:10px; overflow:hidden; }
.kx .xb-bar i{ display:block; height:100%; background:linear-gradient(90deg,var(--kr2),var(--kg)); }
.kx.xb-tiles{ display:grid; grid-template-columns:repeat(4,1fr); gap:1px; background:var(--kl); border:1px solid var(--kl); border-top:0;
  border-radius:0 0 12px 12px; overflow:hidden; margin-bottom:12px; }
.kx.xb-tiles div{ background:var(--kink); padding:10px 14px; min-width:0; }
[data-testid="stMarkdownContainer"] .kx.xb-tiles span{ display:block; font-size:10px; letter-spacing:.14em; color:var(--muted) !important; text-transform:uppercase; }
.kx.xb-tiles b{ display:block; font-family:'Anton',sans-serif; font-weight:400; font-size:28px; color:var(--ink); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.kx.xb-tiles b.amber{ color:var(--kg); }
.kx.xb-tiles i{ font-style:normal; font-size:11.5px; color:var(--muted); }
/* the lineup as one list */
.kx.xl-wrap{ display:block; }
.kx .xl{ display:grid; grid-template-columns:42px 34px minmax(0,1fr) minmax(50px,140px) 64px 48px; gap:10px; align-items:center;
  padding:7px 6px; border-bottom:1px solid var(--line); }
.kx .xl.swap{ background:var(--kr); border-radius:10px; border:0; margin:3px 0; }
[data-testid="stMarkdownContainer"] .kx .xl-s{ font-family:'Roboto Mono',monospace; font-size:10px; color:var(--muted) !important; }
.kx .xl-f{ width:34px; height:34px; border-radius:50%; object-fit:cover !important; object-position:top !important; background:var(--panel2); filter:grayscale(1); }
.kx .xl-n{ min-width:0; } .kx .xl-n b{ display:block; font-family:'Oswald',sans-serif; font-weight:500; font-size:15px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.kx .xl-n i{ display:block; font-style:normal; font-size:11px; color:var(--muted); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.kx .xl.swap .xl-n i{ color:#e4dcfa; }
.kx .xl-b{ height:9px; background:var(--panel2); border-radius:99px; overflow:hidden; }
.kx .xl-b i{ display:block; height:100%; background:linear-gradient(90deg,var(--kr),var(--kr2) 60%,var(--kg)); }
.kx .xl.swap .xl-b{ background:rgba(0,0,0,.3); } .kx .xl.swap .xl-b i{ background:var(--kg); }
.kx .xl-r{ text-align:center; }
.kx .xl-p{ font-family:'Anton',sans-serif; font-weight:400; font-size:21px; text-align:right; color:var(--ink); }
/* standings as a ranked list */
.kx .sr{ display:grid; grid-template-columns:36px minmax(0,1.3fr) minmax(0,1.6fr) 56px; gap:10px; align-items:center; padding:8px 10px;
  border-bottom:1px solid var(--line); }
.kx .sr.me{ background:linear-gradient(90deg,rgba(75,45,159,.45),transparent 70%); border-radius:10px; }
.kx .sr-n{ font-family:'Anton',sans-serif; font-size:26px; color:var(--muted); } .kx .sr.me .sr-n{ color:var(--kg); }
.kx .sr-t{ min-width:0; } .kx .sr-t b{ display:block; font-family:'Oswald',sans-serif; font-weight:500; font-size:15px; }
[data-testid="stMarkdownContainer"] .kx .sr-t span{ font-size:11px; color:var(--muted) !important; }
.kx .sr-b{ position:relative; height:16px; background:var(--panel2); border-radius:4px; }
.kx .sr-b i{ position:absolute; left:0; top:0; bottom:0; background:#d9d0ee; border-radius:4px; } .kx .sr.me .sr-b i{ background:var(--kr2); }
.kx .sr-b em{ position:absolute; right:6px; top:1px; font-style:normal; font-family:'Roboto Mono',monospace; font-size:10.5px; color:var(--ink); }
[data-testid="stMarkdownContainer"] .kx .sr-k{ font-family:'Roboto Mono',monospace; font-size:11px; text-align:center; padding:3px 0; border-radius:6px;
  border:1px solid var(--kl); color:var(--muted) !important; }
[data-testid="stMarkdownContainer"] .kx .sr-k.w{ color:var(--kg) !important; border-color:rgba(255,206,31,.5); }
.kx .sr-cut{ border-top:2px solid var(--kg); margin:4px 0; padding-top:3px; }
[data-testid="stMarkdownContainer"] .kx .sr-cut span{ font-family:'Roboto Mono',monospace; font-size:9.5px; letter-spacing:.12em; color:var(--kg) !important; }
/* the to-do list: quiet, the first that needs you on royal */
.todo{ --c:var(--muted); } .todo.bad{ --c:var(--gold); } .todo.good{ --c:var(--muted); }
.todo .tv b{ font-family:'Anton',sans-serif !important; font-weight:400; font-size:28px; color:var(--ink) !important; }
.todo.hot{ background:#4b2d9f !important; border-color:#4b2d9f !important; --c:#ffe58a; }
[data-testid="stMarkdownContainer"] .todo.hot div > span{ color:#e4dcfa !important; }
/* the keeper tray: black-and-white portraits, gold rounds */
.ktray .kt{ background:var(--panel); border:0; border-radius:4px; padding:0 0 10px; overflow:hidden; box-shadow:inset 0 -3px 0 #7a5bd8; }
.ktray .kt i{ padding-top:8px; }
/* the thumbs are 350x254: keep that shape (capped) so a wide tile shows the face, not a crop of the forehead */
.ktray .kt .kh-img{ width:100%; height:auto; aspect-ratio:350 / 254; max-height:190px; border-radius:0; object-fit:cover; object-position:center top; filter:grayscale(1); margin:0 0 6px; }
.ktray .kt b{ font-family:'Playfair Display',serif; font-size:14.5px; }
.ktray .kt.empty{ box-shadow:none; }
@media (max-width:1100px){
  /* the hub's content column is narrow: the photo sits BEHIND the score */
  .kx.xb{ grid-template-columns:1fr 220px 1fr; }
  .kx .xb-s{ position:relative; min-height:176px; }
  .kx .xb-ph{ position:absolute; bottom:0; height:150px; margin:0; z-index:0; }
  .kx .xb-s.me .xb-ph{ left:-10px; } .kx .xb-s.op .xb-ph{ right:-10px; opacity:.45; }
  .kx .xb-t{ position:relative; z-index:1; } .kx .xb-s.me .xb-t{ text-align:right; }
  .kx .xb-t b{ font-size:60px; } .kx .xb-m b{ font-size:66px; }
}
@media (max-width:760px){
  .kx.bh.has-grid{ grid-template-columns:1fr; } .kx .bh-grid{ border-left:0; border-top:1px solid rgba(255,206,31,.25); }
  .kx .bh-n{ font-size:84px; } .kx .bh-l em{ font-size:18px; } .kx .bh-duo{ opacity:.5; }
  .kx.xb{ grid-template-columns:1fr 1fr; min-height:0; }
  .kx .xb-m{ grid-column:1 / -1; grid-row:2; flex-direction:row; flex-wrap:wrap; gap:4px 10px; padding:8px 12px; }
  .kx .xb-m b{ font-size:44px; } .kx .xb-bar{ width:100%; }
  .kx .xb-s{ position:relative; padding:10px 12px; min-height:118px; }
  .kx .xb-ph{ position:absolute; bottom:0; height:104px; margin:0; z-index:0; } .kx .xb-s.me .xb-ph{ left:-14px; } .kx .xb-s.op .xb-ph{ right:-14px; opacity:.4; }
  .kx .xb-t{ position:relative; z-index:1; } .kx .xb-s.me .xb-t{ text-align:right; } .kx .xb-t b{ font-size:44px; white-space:nowrap; }
  .kx.xb-tiles{ grid-template-columns:repeat(2,1fr); } .kx.xb-tiles b{ font-size:22px; }
  .kx .xl{ grid-template-columns:34px 30px minmax(0,1fr) 56px 40px; gap:6px; } .kx .xl-b{ display:none; }
  .kx .sr{ grid-template-columns:26px minmax(0,1fr) 90px 48px; gap:6px; }
}

/* ==== the rest of the in-season pages (Live, Trades, Playoffs, FAAB, Lottery, Record Book) */
.kx .mm{ display:grid; grid-template-columns:1fr 150px 1fr; border-radius:12px; overflow:hidden; margin-bottom:8px; min-height:84px; box-shadow:inset 0 0 0 1px var(--line); }
.kx .mm-s{ display:flex; align-items:center; gap:10px; padding:8px 14px; background:var(--panel); min-width:0; }
.kx .mm-s.b{ justify-content:flex-end; text-align:right; } .kx .mm.me .mm-s.a{ background:#4b2d9f; }
.kx .mm-s > div{ min-width:0; }
.kx .mm-f{ width:52px; height:52px; border-radius:50%; object-fit:cover !important; object-position:top !important; filter:grayscale(1); background:var(--panel2); flex:none; }
[data-testid="stMarkdownContainer"] .kx .mm-s span{ display:block; font-size:10px; letter-spacing:.12em; font-weight:700; color:var(--gold) !important;
  text-transform:uppercase; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
[data-testid="stMarkdownContainer"] .kx .mm.me .mm-s.a span{ color:#ffe58a !important; }
.kx .mm-s b{ display:block; font-family:'Anton',sans-serif; font-weight:400; font-size:34px; line-height:1; color:var(--ink); }
.kx .mm-s i{ font-style:normal; font-size:11px; color:var(--muted); } .kx .mm.me .mm-s.a i{ color:#e4dcfa; }
.kx .mm-m{ background:#1c1238; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:4px; }
.kx .mm-m b{ font-family:'Anton',sans-serif; font-weight:400; font-size:32px; color:var(--gold); line-height:1; } .kx .mm-m sup{ font-size:13px; }
.kx .mm-bar{ width:70%; height:4px; background:var(--line); border-radius:9px; overflow:hidden; } .kx .mm-bar i{ display:block; height:100%; background:linear-gradient(90deg,#7a5bd8,#c99700); }
.kx .khs{ display:grid; grid-template-columns:40px minmax(0,1fr) 48px 150px 48px minmax(0,1fr); gap:8px; align-items:center; padding:6px 0; border-bottom:1px solid var(--line); }
.kx .hn{ font-size:13px; font-weight:600; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; } .kx .hn.r{ text-align:right; }
.kx .hp{ font-family:'Anton',sans-serif; font-weight:400; font-size:20px; text-align:center; color:var(--muted); } .kx .hp.win{ color:var(--ink); }
.kx .hp.pj{ opacity:.75; } .kx .hp.zero{ color:var(--gold); }
.kx .he{ display:grid; grid-template-columns:1fr 46px 1fr; align-items:center; gap:4px; }
[data-testid="stMarkdownContainer"] .kx .he span{ font-family:'Roboto Mono',monospace; font-size:11px; text-align:center; color:var(--muted) !important; }
.kx .hh{ height:8px; background:var(--panel2); border-radius:99px; display:flex; overflow:hidden; } .kx .hh.l{ justify-content:flex-end; }
.kx .hh.l i{ background:#7a5bd8; display:block; } .kx .hh.r i{ background:#cfc6e3; display:block; }
.kx .tc{ background:var(--panel); border:1px solid var(--line); border-left:4px solid var(--gold); border-radius:12px; padding:12px 14px; margin-bottom:10px; }
.kx .tc-h{ display:flex; align-items:baseline; gap:8px; flex-wrap:wrap; } .kx .tc-h b{ font-family:'Oswald',sans-serif; font-weight:500; font-size:16px; }
[data-testid="stMarkdownContainer"] .kx .tc-h span{ font-size:11px; color:var(--muted) !important; }
.kx .tc-h em{ margin-left:auto; font-style:normal; font-family:'Roboto Mono',monospace; font-size:10.5px; color:var(--muted); }
.kx .tc-c{ display:grid; grid-template-columns:1fr 40px 1fr; gap:10px; align-items:start; margin-top:10px; }
.kx .tc-x{ text-align:center; font-size:20px; color:var(--gold); padding-top:22px; }
[data-testid="stMarkdownContainer"] .kx .tl{ display:block; font-family:'Roboto Mono',monospace; font-size:9.5px; letter-spacing:.12em; color:var(--muted) !important; margin-bottom:6px; text-transform:uppercase; }
[data-testid="stMarkdownContainer"] .kx .ktp{ display:inline-flex; align-items:center; gap:7px; background:var(--panel); border:1px solid var(--line); border-radius:999px;
  padding:3px 10px 3px 3px; margin:0 6px 6px 0; font-size:12.5px; font-weight:600; color:var(--ink) !important; }
.kx .ktp-f{ width:28px; height:28px; border-radius:50%; object-fit:cover !important; object-position:top !important; filter:grayscale(1); background:var(--panel2); }
[data-testid="stMarkdownContainer"] .kx .ktp.pk{ padding:5px 12px; color:var(--gold) !important; border-color:rgba(255,206,31,.45); font-family:'Roboto Mono',monospace; font-size:11.5px; }
.kx .mk{ display:grid; grid-template-columns:34px minmax(0,1.3fr) 1fr 50px; gap:10px; align-items:center; padding:7px 0; border-bottom:1px solid var(--line); }
.kx .mk-n b{ display:block; font-family:'Oswald',sans-serif; font-weight:500; font-size:15px; }
[data-testid="stMarkdownContainer"] .kx .mk-n span{ font-size:11px; color:var(--muted) !important; }
.kx .mk-b{ height:10px; background:var(--panel2); border-radius:99px; overflow:hidden; } .kx .mk-b i{ display:block; height:100%; background:linear-gradient(90deg,#4b2d9f,#c99700); }
.kx .mk-b i.neg{ background:#cfc6e3; }
.kx .mk em{ font-style:normal; font-family:'Anton',sans-serif; font-size:22px; color:var(--gold); text-align:right; } .kx .mk em.neg{ color:var(--muted); }
.kx .sp{ display:grid; grid-template-columns:minmax(0,150px) 1fr 50px 130px; gap:10px; align-items:center; padding:7px 0; border-bottom:1px solid var(--line); }
.kx .sp b{ font-family:'Oswald',sans-serif; font-weight:500; font-size:15px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; } .kx .sp.me b{ color:var(--gold); }
.kx .sp-b{ height:14px; background:var(--panel2); border-radius:4px; display:flex; overflow:hidden; }
.kx .sp-b i.live{ background:var(--gold); } .kx .sp-b i.dead{ background:#e9d48a; }
.kx .sp em{ font-style:normal; font-family:'Anton',sans-serif; font-size:20px; text-align:right; color:var(--ink); }
[data-testid="stMarkdownContainer"] .kx .sp span{ font-family:'Roboto Mono',monospace; font-size:10.5px; color:var(--muted) !important; }
.kx .lt{ display:grid; grid-template-columns:36px minmax(0,1fr) 1.6fr 64px; gap:10px; align-items:center; padding:7px 10px; border-bottom:1px solid var(--line); }
.kx .lt.me{ background:linear-gradient(90deg,rgba(75,45,159,.45),transparent 70%); border-radius:10px; }
[data-testid="stMarkdownContainer"] .kx .lt-n{ font-family:'Anton',sans-serif; font-size:22px; color:var(--muted) !important; }
.kx .lt-t b{ display:block; font-family:'Oswald',sans-serif; font-weight:500; font-size:15px; }
[data-testid="stMarkdownContainer"] .kx .lt-t span{ font-size:11px; color:var(--muted) !important; }
.kx .lt-b{ height:14px; background:var(--panel2); border-radius:4px; overflow:hidden; } .kx .lt-b i{ display:block; height:100%; background:linear-gradient(90deg,#4b2d9f,#c99700); }
.kx .lt em{ font-style:normal; font-family:'Anton',sans-serif; font-size:20px; color:var(--gold); text-align:right; }
.kx.chs{ display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:10px; margin:0 0 16px; }
.kx .ch{ background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:12px 14px; }
.kx .ch em{ display:block; font-style:normal; font-family:'Anton',sans-serif; font-size:40px; color:var(--gold); line-height:1; }
.kx .ch b{ display:block; font-family:'Playfair Display',serif; font-style:italic; font-size:19px; margin-top:4px; }
[data-testid="stMarkdownContainer"] .kx .ch span{ font-size:11.5px; color:var(--muted) !important; }
/* Playoffs (kreeper/playoffs_view.py): seeds gold-to-royal, Anton numbers, the big game on royal */
.po-sd.in i{ background:linear-gradient(180deg,#c99700,#7a5bd8) !important; opacity:1 !important; }
.po-sd b{ font-family:'Anton',sans-serif !important; font-weight:400 !important; font-size:15px !important; }
.po-sd.in b{ color:var(--ink) !important; }
.po-wk b{ font-family:'Anton',sans-serif !important; font-weight:400 !important; font-size:20px !important; color:var(--ink) !important; }
.po-wk b.po-d{ color:var(--muted) !important; }
.po-wk i.po-g,.po-wk i.po-a{ background:#c99700 !important; opacity:.85 !important; } .po-wk i.po-d{ background:#cfc6e3 !important; }
.po-wk.big{ background:#4b2d9f !important; border-color:#4b2d9f !important; box-shadow:none !important; }
.po-big{ background:#4b2d9f !important; border:0 !important; color:#e4dcfa; }
.po-big .po-k{ color:#ffe58a !important; } .po-big div{ color:#e4dcfa !important; }
.po-big div b{ color:var(--ink) !important; font-family:'Playfair Display',serif; font-style:italic; font-size:15px; }
.kx.bh ~ .po-box, .po-box{ max-width:none !important; } .po-strip2, .po-big{ max-width:none !important; }
@media (max-width:760px){
  .kx .mm{ grid-template-columns:1fr 70px 1fr; } .kx .mm-f{ display:none; } .kx .mm-s b{ font-size:24px; } .kx .mm-m b{ font-size:22px; }
  .kx .khs{ grid-template-columns:30px minmax(0,1fr) 36px 50px 36px minmax(0,1fr); gap:4px; } .kx .hh{ display:none; } .kx .he{ grid-template-columns:1fr; }
  .kx .tc-c{ grid-template-columns:1fr; } .kx .tc-x{ padding:0; }
  .kx .sp{ grid-template-columns:80px 1fr 40px; } .kx .sp span{ display:none; }
  .kx .lt{ grid-template-columns:28px minmax(0,1fr) 70px 50px; }
}

/* ---- B&B: the page is light, so the dark surfaces (heroes, scoreboards) set
   their own light text, and everything that sits on the page reads dark */
.kx.bh.royal{ background:#4b2d9f; } .kx.bh.ink{ background:#2a1a5e; box-shadow:none; }
.kx.bh .bh-n, .kx.bh .bh-l em, .kx .bh-grid b{ color:#fff !important; }
.kx.bh.ink .bh-n{ color:#ffce1f !important; }
.kx .bh-grid i{ color:#d8cff5 !important; }
[data-testid="stMarkdownContainer"] .kx .bh-k, [data-testid="stMarkdownContainer"] .kx .bh-grid span{ color:#ffce1f !important; }
.kx .bh-l em b{ text-decoration-color:#ffce1f; }
.kx.bh.ink::after{ background:#ffce1f; }
.kx .xb-s.op{ background:#1c1238 !important; box-shadow:none !important; }
.kx .xb-t b{ color:#fff !important; } .kx .xb-s.op .xb-t b{ color:#cfc6e8 !important; }
[data-testid="stMarkdownContainer"] .kx .xb-s.op .xb-t span{ color:#ffce1f !important; }
.kx .xb-t i{ color:#e4dcfa !important; } .kx .xb-s.op .xb-t i{ color:#b9aee0 !important; }
.kx .xb-m b{ color:#ffce1f !important; } [data-testid="stMarkdownContainer"] .kx .xb-k{ color:#ffce1f !important; }
.kx .xb-m em{ color:#b9aee0 !important; } .kx .xb-bar{ background:#3d2a78; } .kx .xb-bar i{ background:linear-gradient(90deg,#7a5bd8,#ffce1f); }
.kx.xb-tiles{ background:var(--line); border-color:var(--line); } .kx.xb-tiles div{ background:var(--panel); }
.kx.xb-tiles b{ color:var(--ink) !important; } .kx.xb-tiles b.amber{ color:#c99700 !important; }
.kx .mm{ box-shadow:none; } .kx .mm-s{ background:#2a1a5e; } .kx .mm.me .mm-s.a{ background:#4b2d9f; }
.kx .mm-s b{ color:#fff !important; } .kx .mm-s i{ color:#cfc6e8 !important; }
[data-testid="stMarkdownContainer"] .kx .mm-s span{ color:#ffce1f !important; }
.kx .mm-m{ background:#1c1238; } .kx .mm-m b{ color:#ffce1f !important; }
.kx .xl.swap{ background:#4b2d9f; } .kx .xl.swap .xl-n b, .kx .xl.swap .xl-p{ color:#fff; }
.kx .xl-b i, .kx .mk-b i, .kx .lt-b i{ background:linear-gradient(90deg,#4b2d9f,#7a5bd8 60%,#c99700) !important; }
.kx .mk em, .kx .lt em{ color:#4b2d9f !important; }
.kx .sr.me, .kx .lt.me{ background:linear-gradient(90deg,rgba(75,45,159,.14),transparent 70%); }
.kx .sr.me .sr-n{ color:#4b2d9f; } .kx .sr.me .sr-b i{ background:#4b2d9f; }
.kx .sr-cut{ border-top-color:#c99700; } [data-testid="stMarkdownContainer"] .kx .sr-cut span{ color:#c99700 !important; }
[data-testid="stMarkdownContainer"] .kx .sr-k.w{ color:#c99700 !important; border-color:rgba(201,151,0,.5); }
.kx .hh.l i{ background:#4b2d9f; }
.kx .tc{ border-left-color:#c99700; } .kx .tc-x{ color:#c99700; }
[data-testid="stMarkdownContainer"] .kx .ktp{ background:var(--panel2); border-color:var(--line); }
[data-testid="stMarkdownContainer"] .kx .ktp.pk{ color:#8a6a00 !important; border-color:rgba(201,151,0,.55); }
.kx .ch{ background:var(--panel); border-color:var(--line); } .kx .ch em{ color:#c99700; } .kx .ch b{ color:var(--purple-d); }
.ktray .kt{ background:#2a1a5e !important; box-shadow:inset 0 -3px 0 #ffce1f !important; }
.ktray .kt b{ color:#fff !important; } [data-testid="stMarkdownContainer"] .ktray .kt span{ color:#cfc6e8 !important; }
[data-testid="stMarkdownContainer"] .ktray .kt i{ color:#ffce1f !important; }
.todo.hot{ background:#4b2d9f !important; border-color:#4b2d9f !important; }
[data-testid="stMarkdownContainer"] .todo.hot div > span{ color:#e4dcfa !important; }
.todo.hot b, .todo.hot .tv b{ color:#fff !important; }
.po-wk.big{ background:#4b2d9f !important; border-color:#4b2d9f !important; } .po-big{ background:#4b2d9f !important; }
.po-wk.big b, .po-big div b{ color:#fff !important; }
.po-sd.in i{ background:linear-gradient(180deg,#ffce1f,#4b2d9f) !important; }

/* pre-season: contract faces, the landscape as a ranked list (light page) */
.ccard .ccard-top{ display:flex; align-items:center; gap:12px; }
.ccard .ccard-top .cost{ margin-left:auto; }
.ccard .cface{ width:52px; height:52px; border-radius:10px; object-fit:cover !important; object-position:top !important; filter:grayscale(1);
  background:var(--panel2); flex:none; }
.kx .ls-r{ display:grid; grid-template-columns:40px 34px minmax(0,1fr) auto; gap:10px; align-items:center; padding:7px 8px; border-bottom:1px solid var(--line); }
.kx .ls-r.lsav{ background:linear-gradient(90deg,rgba(255,206,31,.18),transparent 70%); border-radius:8px; }
[data-testid="stMarkdownContainer"] .kx .ls-n{ font-family:'Anton',sans-serif; font-size:20px; color:var(--muted) !important; }
.kx .ls-r b{ font-family:'Oswald',sans-serif; font-weight:500; font-size:15px; color:var(--ink); }
[data-testid="stMarkdownContainer"] .kx .ls-s{ font-size:11px; letter-spacing:.06em; text-transform:uppercase; color:var(--muted) !important; }
[data-testid="stMarkdownContainer"] .kx .ls-r.lsav .ls-s{ color:#8a6a00 !important; font-weight:700; }

/* ==== the remaining tools, in the editorial look (light page) ============= */
.dboard .db-keep{ background:rgba(255,206,31,.22) !important; color:#5c4500 !important; box-shadow:inset 0 0 0 1px rgba(201,151,0,.5) !important; }
.dboard .db-traded{ background:rgba(75,45,159,.12) !important; color:#2a1a5e !important; }
.dboard th{ font-family:'Roboto Mono',monospace !important; font-size:10px !important; letter-spacing:.12em !important; }
.dboard td.db-rd{ font-family:'Anton',sans-serif !important; font-size:18px !important; color:var(--muted) !important; }
table.lb thead th{ font-family:'Roboto Mono',monospace !important; font-size:10px !important; letter-spacing:.12em !important; }
table.lb td.rk{ font-family:'Anton',sans-serif !important; font-weight:400 !important; font-size:18px !important; color:var(--muted) !important; }
table.lb td.pl{ font-family:'Oswald',sans-serif !important; font-weight:500 !important; font-size:15px !important; }
table.lb td.pl img{ filter:grayscale(1); }
table.lb tr.kept td{ background:rgba(255,206,31,.16); }
/* ==== Game of the Week, the stakes ladder, the rooting card, Week in Review
   (app._render_gotw & co, ported from Kreeper). Kreeper's black/royal/gold is
   re-mapped to B&B: royal halves on a deep-purple middle for the cover, the
   rest on white panels. The cover is the circle-photo variant: each side gets
   a colour band with the manager's ringed circle (the photos are small
   crops, never shown past 64px). Spans carry the stMarkdownContainer prefix +
   !important where they set a colour, to beat the theme's span reset. */
i.mf.mf{ width:34px; height:34px; border-radius:50%; overflow:hidden; flex:none; display:inline-flex; align-items:center;
  justify-content:center; background:var(--panel2); border:2px solid #4b2d9f; font-style:normal; opacity:1;
  font-family:'Oswald',sans-serif; font-weight:600; font-size:12px; color:#4b2d9f; line-height:1; }
i.mf.mf img{ width:100%; height:100%; object-fit:cover; display:block; border-radius:50%; }
i.mf.gw-f{ width:40px; height:40px; border-color:#c99700; }
i.mf.gw-cf{ width:64px; height:64px; border:3px solid #2a1a5e; box-shadow:0 0 0 3px rgba(255,255,255,.35); font-size:20px; }
.kx .gw-s.r i.mf.gw-cf{ border-color:#ffce1f; }
.kx.gw{ display:grid; grid-template-columns:minmax(0,1fr) 260px minmax(0,1fr); min-height:176px; border-radius:12px 12px 0 0; overflow:hidden;
  background:#1c1238; border-bottom:3px solid #ffce1f; }
.kx .gw-s{ display:flex; align-items:stretch; min-width:0; background:#4b2d9f; }
.kx .gw-s.l{ text-align:right; }
.kx .gw-band{ flex:none; width:112px; display:flex; align-items:center; justify-content:center; }
.kx .gw-s.l .gw-band{ background:linear-gradient(135deg,#ffd84d,#e0a400); }
.kx .gw-s.r .gw-band{ background:linear-gradient(135deg,#9a80e8,#6a4cc8); }
.kx .gw-t{ flex:1; min-width:0; display:flex; flex-direction:column; justify-content:center; padding:14px 20px; }
[data-testid="stMarkdownContainer"] .kx .gw-t span{ display:block; font-size:10.5px; letter-spacing:.14em; font-weight:700; text-transform:uppercase;
  color:#ffce1f !important; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.kx .gw-t b{ display:block; font-family:'Anton',sans-serif; font-weight:400; font-size:64px; line-height:1; color:#fff; margin:4px 0; }
.kx .gw-t i{ display:block; font-style:normal; font-size:12.5px; color:#e4dcfa; }
.kx .gw-t em{ font-style:normal; font-weight:700; } .kx .gw-t em.up{ color:#8ff0bf; } .kx .gw-t em.dn{ color:#ffa3bf; }
.kx .gw-m{ display:flex; flex-direction:column; align-items:center; justify-content:center; text-align:center; padding:12px 10px; min-width:0; }
[data-testid="stMarkdownContainer"] .kx .gw-k{ font-family:'Roboto Mono',monospace; font-size:10px; letter-spacing:.14em; text-transform:uppercase; color:#ffce1f !important; }
.kx .gw-m b{ font-family:'Anton',sans-serif; font-weight:400; font-size:72px; line-height:1; color:#ffce1f; }
[data-testid="stMarkdownContainer"] .kx .gw-vs{ display:inline-block; font-family:'Oswald',sans-serif; font-weight:700; font-style:italic; font-size:16px; line-height:1;
  color:#2a1a5e !important; background:#ffce1f; padding:4px 9px; border-radius:4px; transform:rotate(-4deg); margin:2px 0 6px; }
.kx .gw-m em{ font-family:'Playfair Display',serif; font-style:italic; font-size:15px; color:#d8cff5; }
[data-testid="stMarkdownContainer"] .kx .gw-sub{ font-size:11px; color:#b9aee0 !important; margin-top:4px; }
.kx.gw-tiles{ border-radius:0 0 12px 12px; overflow:hidden; }
.kx.xb-tiles b.good{ color:#1f8a5b !important; }
.gw-cols{ margin-top:16px; }
.kx.gw-tape, .kx.gw-ride{ background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:12px 14px; }
.kx .gw-th{ display:grid; grid-template-columns:auto minmax(0,1fr) minmax(0,1fr) auto; gap:10px; align-items:center; margin-bottom:6px; }
.kx .gw-th > div{ min-width:0; } .kx .gw-th .r{ text-align:right; }
.kx .gw-th b{ display:block; font-family:'Oswald',sans-serif; font-weight:600; font-size:15px; color:var(--ink); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
[data-testid="stMarkdownContainer"] .kx .gw-th span{ display:block; font-size:11px; color:var(--muted) !important; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.kx .gw-tp{ display:grid; grid-template-columns:minmax(0,1fr) 52px 120px 52px minmax(0,1fr); gap:8px; align-items:center; padding:8px 0; border-top:1px solid var(--line); }
.kx .gw-n{ font-size:13.5px; font-weight:600; color:var(--ink); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; min-width:0; } .kx .gw-n.r{ text-align:right; }
[data-testid="stMarkdownContainer"] .kx .gw-n span{ margin-left:5px; font-size:10px; font-weight:500; color:var(--muted) !important; }
.kx .gw-p{ font-family:'Anton',sans-serif; font-weight:400; font-size:22px; text-align:center; color:#b3aac9; }
.kx .gw-p.w{ color:#4b2d9f; } .kx .gw-p.pj{ font-style:italic; }
.kx .gw-key{ margin-top:6px; font-size:10.5px; color:var(--muted); } .kx .gw-key i{ font-style:italic; color:var(--ink); }
.kx .gw-e{ display:grid; grid-template-columns:minmax(0,1fr) 36px minmax(0,1fr); align-items:center; }
[data-testid="stMarkdownContainer"] .kx .gw-e span{ text-align:center; font-family:'Roboto Mono',monospace; font-size:9.5px; letter-spacing:.1em; color:#8a6a00 !important; }
.kx .gw-h{ height:6px; background:var(--panel2); border-radius:4px; overflow:hidden; display:flex; } .kx .gw-h.l{ justify-content:flex-end; }
.kx .gw-h i{ display:block; height:100%; background:#e0a400; }
.kx .gw-note{ margin-top:10px; background:#fff8dc; border:1px solid rgba(201,151,0,.35); border-radius:10px; padding:9px 12px;
  font-size:12.5px; line-height:1.5; color:var(--ink); } .kx .gw-note b{ color:#8a6a00; }
.kx .gw-leg{ display:flex; gap:16px; flex-wrap:wrap; margin-bottom:6px; font-size:11.5px; color:var(--muted); } .kx .gw-leg .dim{ opacity:.75; }
.kx .gw-leg .gw-dot{ position:static; display:inline-block; transform:none; margin-right:6px; vertical-align:-2px; }
.kx .gw-rd{ display:grid; grid-template-columns:34px 70px minmax(0,1fr) 84px; gap:10px; align-items:center; padding:6px 0; border-top:1px solid var(--line); }
.kx .gw-rd b{ font-family:'Oswald',sans-serif; font-weight:600; font-size:14.5px; color:var(--ink); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.kx .gw-tr{ position:relative; height:10px; border-radius:6px; background:var(--panel2); }
.kx .gw-tr::after{ content:""; position:absolute; left:50%; top:-4px; bottom:-4px; width:1px; background:rgba(36,26,64,.18); }
.kx .gw-band2{ position:absolute; top:0; bottom:0; background:rgba(255,206,31,.45); border-radius:6px; }
.kx .gw-dot{ position:absolute; top:50%; width:14px; height:14px; border-radius:50%; transform:translate(-50%,-50%); border:2px solid #fff; box-shadow:0 0 0 1px rgba(36,26,64,.2); }
.kx .gw-dot.a{ background:#4b2d9f; } .kx .gw-dot.b{ background:#ffce1f; }
.kx .gw-nums{ font-size:12px; text-align:right; color:var(--muted); } .kx .gw-nums em{ font-style:normal; font-weight:700; }
.kx .gw-nums em.a{ color:#4b2d9f; } .kx .gw-nums em.b{ color:#8a6a00; }
/* Around the League as a stakes ladder */
.kx.gw-ladder{ display:flex; flex-direction:column; gap:8px; }
.kx .gw-lr{ display:grid; grid-template-columns:minmax(0,1fr) minmax(0,220px) minmax(0,1fr) 150px; gap:14px; align-items:center;
  background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:10px 14px; }
.kx .gw-lr.hot{ border-color:#e0a400; box-shadow:0 0 0 1px #e0a400 inset, 0 8px 24px rgba(201,151,0,.14);
  background:linear-gradient(90deg,rgba(255,206,31,.16),rgba(255,206,31,.04) 40%,rgba(255,206,31,.04) 60%,rgba(255,206,31,.16)),var(--panel); }
.kx .gw-lt{ display:flex; align-items:center; gap:10px; min-width:0; } .kx .gw-lt.r{ justify-content:flex-end; text-align:right; }
.kx .gw-lt > div{ min-width:0; }
.kx .gw-lt b{ display:block; font-size:13.5px; font-weight:600; color:var(--ink); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.kx .gw-lt b.w{ color:#1f8a5b; }
[data-testid="stMarkdownContainer"] .kx .gw-lt span{ display:block; font-size:11px; color:var(--muted) !important; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.kx .gw-mid{ text-align:center; min-width:0; }
.kx .gw-sc{ display:flex; justify-content:center; align-items:baseline; gap:8px; }
.kx .gw-sc b{ font-family:'Anton',sans-serif; font-weight:400; font-size:22px; color:#4b2d9f; } .kx .gw-sc i{ font-style:normal; color:var(--muted); }
.kx .gw-tp2, .kx .gw-ms{ font-size:10.5px; color:var(--muted); margin-top:2px; }
.kx .gw-meter{ height:6px; border-radius:5px; background:var(--panel2); overflow:hidden; margin-top:6px; }
.kx .gw-meter i{ display:block; height:100%; background:linear-gradient(90deg,#4b2d9f,#7a5bd8 60%,#ffce1f); }
.kx .gw-tag{ display:inline-block; margin-left:6px; font-style:normal; font-size:9px; font-weight:700; letter-spacing:.12em; text-transform:uppercase;
  background:#ffce1f; color:#2a1a5e; padding:2px 7px; border-radius:999px; vertical-align:1px; }
.kx .gw-root{ justify-self:end; font-size:12px; font-weight:600; color:#1f8a5b; background:rgba(31,138,91,.1); border-radius:999px; padding:4px 10px;
  white-space:nowrap; overflow:hidden; text-overflow:ellipsis; max-width:100%; }
.kx .gw-root b{ color:#14663f; } .kx .gw-root.you{ color:#4b2d9f; background:rgba(75,45,159,.1); }
.kx .gw-root.no{ color:var(--muted); background:var(--panel2); font-weight:500; } .kx .gw-root.none{ background:none; padding:0; }
/* the rooting card: one row of chips */
.kx.rc{ background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:12px 14px; margin:14px 0 4px; }
.kx .rc-h{ display:flex; align-items:baseline; gap:10px; flex-wrap:wrap; margin-bottom:10px; }
.kx .rc-k{ font-size:10.5px; font-weight:700; letter-spacing:.16em; text-transform:uppercase; color:#4b2d9f; }
.kx .rc-h b{ font-family:'Anton',sans-serif; font-weight:400; font-size:28px; line-height:1; color:#1f8a5b; }
.kx .rc-h em{ font-style:normal; font-size:12px; color:var(--muted); }
.kx .rc-row{ display:grid; grid-template-columns:repeat(auto-fill,minmax(190px,1fr)); gap:8px; }
.kx .rc-c{ display:flex; align-items:center; gap:10px; background:var(--panel2); border:1px solid var(--line); border-radius:999px; padding:5px 14px 5px 5px; min-width:0; }
.kx .rc-c > div{ min-width:0; }
.kx .rc-c b{ display:block; font-family:'Oswald',sans-serif; font-weight:600; font-size:15px; color:var(--ink); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.kx .rc-c b i{ font-style:normal; color:#1f8a5b; }
.kx .rc-s{ font-size:11px; color:var(--muted); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.kx .rc-c em{ font-style:normal; font-weight:700; } .kx .rc-c em.up{ color:#1f8a5b; } .kx .rc-c em.dn{ color:#d6336c; }
/* Week in Review */
.kx.xb-tiles.wr{ grid-template-columns:repeat(var(--wr-cols,4),minmax(0,1fr)); border-radius:12px; border-top:1px solid var(--line); overflow:hidden; }
.kx.xb-tiles.wr b{ font-size:26px; color:#4b2d9f !important; } .kx.xb-tiles.wr b.amber{ color:#c99700 !important; } .kx.xb-tiles.wr b.good{ color:#1f8a5b !important; }
.kx.xb-tiles i{ display:block; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.kx.wr-bench{ margin-top:12px; background:var(--panel); border:1px solid var(--line); border-radius:12px; padding:12px 14px; }
.kx .wr-b{ display:grid; grid-template-columns:34px 90px minmax(0,1fr) 52px; gap:10px; align-items:center; padding:5px 0; }
.kx .wr-b b{ font-family:'Oswald',sans-serif; font-weight:600; font-size:14px; color:var(--ink); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.kx .wr-bar{ height:7px; background:var(--panel2); border-radius:4px; overflow:hidden; }
.kx .wr-bar i{ display:block; height:100%; background:linear-gradient(90deg,#4b2d9f,#7a5bd8 60%,#ffce1f); }
.kx .wr-b em{ font-style:normal; font-family:'Anton',sans-serif; font-size:17px; text-align:right; color:var(--ink); }
[data-testid="stMarkdownContainer"] a.to-matchup{ display:inline-block; margin-top:10px; font-size:13px; font-weight:600; color:#4b2d9f !important; text-decoration:none; }
[data-testid="stMarkdownContainer"] a.to-matchup:hover{ text-decoration:underline; }
@media (max-width:1100px){
  .kx.gw{ grid-template-columns:minmax(0,1fr) 200px minmax(0,1fr); }
  .kx .gw-band{ width:84px; } i.mf.gw-cf{ width:56px; height:56px; }
  .kx .gw-t{ padding:12px 14px; } .kx .gw-t b{ font-size:48px; } .kx .gw-m b{ font-size:56px; }
  .kx .gw-lr{ grid-template-columns:minmax(0,1fr) minmax(0,170px) minmax(0,1fr) 130px; gap:10px; }
}
@media (max-width:760px){
  /* phone: the two halves side by side, band (face) on top of each, the
     stakes row under both; nothing sits on a face */
  .kx.gw{ grid-template-columns:minmax(0,1fr) minmax(0,1fr); min-height:0; }
  .kx .gw-s{ flex-direction:column; }
  .kx .gw-s.l, .kx .gw-s.r{ text-align:center; }
  .kx .gw-s.r .gw-band{ order:-1; }
  .kx .gw-band{ width:auto; height:84px; }
  .kx .gw-t{ padding:8px 8px 12px; }
  .kx .gw-t b{ font-size:34px; } .kx .gw-t i{ font-size:11px; line-height:1.35; }
  [data-testid="stMarkdownContainer"] .kx .gw-t span{ font-size:9.5px; letter-spacing:.08em; white-space:normal; }
  .kx .gw-m{ grid-column:1 / -1; grid-row:2; padding:10px 10px 14px; } .kx .gw-m b{ font-size:52px; }
  .kx .gw-tp{ grid-template-columns:minmax(0,1fr) 44px 44px minmax(0,1fr); row-gap:6px; } .kx .gw-e{ grid-column:1 / -1; order:5; }
  .kx .gw-n{ white-space:normal; } [data-testid="stMarkdownContainer"] .kx .gw-n span{ display:block; margin:0; }
  .kx .gw-rd{ grid-template-columns:34px minmax(0,1fr) 80px; } .kx .gw-tr{ grid-column:1 / -1; order:5; }
  .kx .gw-lr{ grid-template-columns:minmax(0,1fr) minmax(0,1fr); row-gap:8px; gap:8px; padding:10px; }
  .kx .gw-mid{ grid-column:1 / -1; grid-row:2; }
  .kx .gw-root{ grid-column:1 / -1; justify-self:center; }
  .kx .gw-root.none{ display:none; }
  .kx.xb-tiles.wr{ grid-template-columns:repeat(2,minmax(0,1fr)); } .kx.xb-tiles.wr > div{ grid-column:auto !important; }
  .kx.xb-tiles.wr > div:last-child:nth-child(odd){ grid-column:1 / -1 !important; }
  .kx .rc-row{ grid-template-columns:minmax(0,1fr); }
  .kx.xb-tiles i{ white-space:normal; }
  .kx .wr-b{ grid-template-columns:30px 70px minmax(0,1fr) 46px; }
}
</style>
"""

def headshot(pid: str) -> str:
    return SLEEPER_IMG.format(pid=pid)


def img_tag(pid: str, cls: str = "hs") -> str:
    """Headshot <img>. Source is picked server-side because Streamlit's HTML
    sanitizer strips `onerror`, so an in-browser fallback chain can't run.

    ESPN's headshots cover both veterans and incoming rookies (where Sleeper's
    CDN often has no photo), so we use ESPN whenever we have an id for the
    player and fall back to the Sleeper thumb otherwise.
    """
    eid = _ESPN_BY_PID.get(str(pid))
    src = ESPN_IMG.format(eid=eid) if eid else headshot(pid)
    return f'<img class="{cls}" src="{src}" loading="lazy">'


# The masthead wordmark ("athletic script", design/logo_options.html option A):
# Yellowtail with a stacked purple-dark drop, a jersey swash under "Boomer" and
# the tagline set beside it. Inline SVG so the theme's markdown font resets
# can't reach it, and every line carries textLength so the mark is the same
# size in every browser and a failed font load can't blow it up or clip it.
_WM_FONT = "Yellowtail, 'Brush Script MT', 'Segoe Script', cursive"
_WM_TAG_FONT = "Oswald, 'Arial Narrow', sans-serif"


def _wm_svg(cls: str, w: int, h: int, size: int, y: float, tl: int, swash: str, tag: bool) -> str:
    def word(dx: float, fill: str) -> str:
        return (f'<text x="{2 + dx:g}" y="{y + dx:g}" font-size="{size}" textLength="{tl}" '
                f'lengthAdjust="spacingAndGlyphs" fill="{fill}" style="font-family:{_WM_FONT}">'
                f'Babies &amp; Boomer</text>')
    body = "".join(word(dx, PURPLE_D) for dx in (2.7, 1.8, 0.9)) + word(0, GOLD)
    body += (f'<path d="{swash}" stroke="{PURPLE_D}" stroke-width="4.5" fill="none" '
             f'stroke-linecap="round" transform="translate(2,2)"/>'
             f'<path d="{swash}" stroke="{GOLD}" stroke-width="3" fill="none" stroke-linecap="round"/>')
    if tag:
        t = (f'font-size="9" font-weight="600" letter-spacing="2.6" lengthAdjust="spacing" '
             f'style="font-family:{_WM_TAG_FONT}"')
        body += (f'<text x="270" y="22.88" textLength="68.6" {t} fill="#fff" opacity=".9">THE KEEPER</text>'
                 f'<text x="270" y="34.88" textLength="81.4" {t} fill="{GOLD}">SPORTSOURCE</text>')
    return (f'<svg class="wm {cls}" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" '
            f'aria-label="Babies &amp; Boomer" focusable="false">{body}</svg>')


def wordmark_html() -> str:
    """The masthead wordmark: the full lockup with the tagline, and the
    smaller cut without it for phones and mid widths (CSS shows one)."""
    return (_wm_svg("wm-full", 352, 54, 44, 34.32, 250, "M 75.0 48 Q 162.5 53 256 42", True)
            + _wm_svg("wm-phone", 196, 44, 34, 26.52, 186, "M 55.8 38 Q 120.9 43 192 32", False))


def _wave_d(amp: float, phase: float, second: float = 0.45) -> str:
    """One seamless wave surface as an SVG path, in local coords where y=0 is
    the still surface and +y is down. Two sine components at 200 and 100
    units — both divide the 200-unit loop distance exactly, so translating
    the path by -200 lands it back on itself with no visible seam.
    (Identical generator to kreeper-league's — proven to tile cleanly.)"""
    pts = []
    x = -200.0
    while x <= 400.0:
        y = (amp * math.sin(2 * math.pi * x / 200.0 + phase)
             + amp * second * math.sin(2 * math.pi * x / 100.0 - phase * 1.7))
        pts.append("%.1f,%.2f" % (x, y))
        x += 8.0
    return "M " + " L ".join(pts) + " L 400,420 L -200,420 Z"


_WAVE_FRONT = _wave_d(6.5, 0.0)
_WAVE_BACK = _wave_d(4.8, 2.1, second=0.3)
_liq_uid_counter = 0


def liquid_ring_html(pct: float, value_html: str, label: str = "", size: int = 78,
                      accent: str = PURPLE) -> str:
    """A small animated liquid-wave-fill circle gauge, with an HTML value
    overlaid in the middle. `pct` in [0, 1]."""
    global _liq_uid_counter
    _liq_uid_counter += 1
    uid = f"liq{_liq_uid_counter}"
    p = max(0.06, min(0.94, pct))
    surface = 200.0 - 200.0 * p
    inner = size - 8
    k = inner / 200.0
    off = (size - inner) / 2
    cx = cy = size / 2
    return (
        f'<span class="liq-ring" style="width:{size}px;height:{size}px;">'
        f'<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}" aria-hidden="true">'
        f'<circle cx="{cx}" cy="{cy}" r="{(size-3)/2:.1f}" fill="none" '
        f'stroke="#e3dcf2" stroke-width="1.5"/>'
        f'<defs><clipPath id="{uid}"><circle cx="{cx}" cy="{cy}" r="{inner/2:.1f}"/></clipPath></defs>'
        f'<g clip-path="url(#{uid})">'
        f'<g transform="translate({off:.1f},{off:.1f}) scale({k:.4f})">'
        f'<g class="liq-bob" style="--sy:{surface:.1f}px">'
        f'<path class="liq-wv back" d="{_WAVE_BACK}" fill="{accent}" opacity=".4"/>'
        f'<path class="liq-wv front" d="{_WAVE_FRONT}" fill="{accent}" opacity=".85"/>'
        f'</g></g></g></svg>'
        f'<span class="liq-val"><b>{value_html}</b>'
        + (f'<small>{label}</small>' if label else '') + '</span>'
        f'</span>'
    )


def liquid_stat_html(pct: float, value_html: str, ring_label: str, label: str, sub: str = "",
                      size: int = 78, accent: str = PURPLE) -> str:
    """A quick-glance stat: a liquid ring next to a label/sub text block."""
    ring = liquid_ring_html(pct, value_html, ring_label, size=size, accent=accent)
    return (f'<div class="gstat">{ring}'
            f'<div class="txt"><div class="lbl">{label}</div>'
            + (f'<div class="sub">{sub}</div>' if sub else '') + '</div></div>')


def inject(st) -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def section_head(title_html: str, caption: str = "", page: bool = False) -> str:
    """Title + hairline rule + right-aligned micro-caption (Kreeper's section
    header). `title_html` may carry a `<span class="g">` for the emphasised
    word. `caption` is terse metadata, NOT prose — it's nowrap. `page=True`
    for the title at the top of a page."""
    cap = f'<span class="cap">{caption}</span>' if caption else ""
    cls = "sechead page" if page else "sechead"
    return (f'<div class="{cls}"><h2>{title_html}</h2>'
            f'<span class="rule"></span>{cap}</div>')


# The Trade Block (In-Season > Trades > Trade Block), injected by that page
# only. Kreeper's black/royal/gold re-cut for the light purple/gold kit.
# Every span colour carries !important on doubled classes to beat the
# markdown-span reset; grid/flex children get min-width:0 so long names
# ellipsize instead of pushing a phone sideways.
TRADE_BLOCK_CSS = """<style>
.tbk{ display:grid; grid-template-columns:minmax(0,1fr); gap:9px; padding:14px; border-radius:12px; background:var(--panel);
  border:1px solid var(--line); margin-bottom:6px; min-width:0; }
.tbk .sl{ display:flex; align-items:center; gap:9px; min-width:0; }
.tbk .sl .tbw{ flex:1; min-width:0; line-height:1.2; }
.tbk .sl .tbw b{ display:block; font-size:13.5px; font-weight:600; color:var(--ink); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.tbk .sl .tbw em{ display:block; font-style:normal; font-size:11px; color:var(--muted); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.tbk .sl .rec{ flex:none; font-size:12px; color:var(--muted); font-style:normal; }
.tbk .kd{ flex:none; font:600 10px var(--font-body); font-style:normal; letter-spacing:.1em; text-transform:uppercase; padding:3px 8px; border-radius:999px; }
.tbk .kd.sell{ background:rgba(255,206,31,.28); color:#6e5200; }
.tbk .kd.want{ background:rgba(75,45,159,.1); color:var(--purple); }
.tbk .kd.agreed{ background:rgba(31,138,91,.13); color:var(--teal); }
.tbk .pt{ display:flex; gap:12px; align-items:center; padding:10px; border-radius:10px; background:var(--panel2); min-width:0; }
.tbk .pt img{ width:64px; height:48px; object-fit:cover; object-position:top; border-radius:8px; flex:none; background:#fff; }
.tbk .pt > div{ min-width:0; }
.tbk .pt b{ display:block; font-family:var(--font-display); font-size:19px; font-weight:600; text-transform:uppercase;
  line-height:1.15; color:var(--ink); overflow-wrap:anywhere; }
.tbk .pt small{ display:block; font-size:12px; color:var(--muted); }
[data-testid="stMarkdownContainer"] .tbk span.kv.kv{ display:inline-block; vertical-align:middle; margin-left:8px; font:700 11.5px var(--font-body);
  letter-spacing:.02em; text-transform:none; padding:2px 7px; border-radius:999px; background:rgba(31,138,91,.12);
  color:var(--teal) !important; white-space:nowrap; }
[data-testid="stMarkdownContainer"] .tbk span.kv.neg{ background:rgba(214,51,108,.1); color:var(--red) !important; }
.tbk .wl{ font:600 10px var(--font-body); letter-spacing:.12em; text-transform:uppercase; color:var(--muted); }
.tbk .ws{ display:flex; flex-wrap:wrap; gap:6px; min-width:0; }
[data-testid="stMarkdownContainer"] .tbk span.w.w{ font-size:12px; font-weight:600; padding:4px 9px; border-radius:6px; background:var(--panel2);
  color:var(--ink) !important; box-shadow:inset 0 0 0 1px var(--line); overflow-wrap:anywhere; }
[data-testid="stMarkdownContainer"] .tbk span.w.ok{ background:rgba(31,138,91,.1); color:var(--teal) !important;
  box-shadow:inset 0 0 0 1px rgba(31,138,91,.45); }
.tbk .nt{ font-size:13px; font-style:italic; color:var(--muted); margin:0; overflow-wrap:anywhere; }
.tbk .ml{ font-size:12.5px; padding:7px 10px; border-radius:8px; background:rgba(31,138,91,.08); color:var(--muted); overflow-wrap:anywhere; }
.tbk .ml b{ color:var(--teal); } .tbk .ml.me{ background:rgba(255,206,31,.2); } .tbk .ml.me b{ color:var(--purple); }
.tbk .ft{ font-size:12px; color:var(--muted); overflow-wrap:anywhere; }
.st-key-tbpost [data-testid="stExpander"] summary p{ font-weight:600; }
/* the theme paints every button gold; on the block only the yes-actions
   (Send offer, Accept, Post) are, so Decline / Take it down / Withdraw read
   as the quieter choice */
:is(.st-key-tbgrid, [data-testid="stPopoverBody"]) .stButton>button[kind="secondary"]{ background:var(--panel);
  color:var(--purple-d); box-shadow:inset 0 0 0 1px var(--line); }
:is(.st-key-tbgrid, [data-testid="stPopoverBody"]) .stButton>button[kind="secondary"]:hover{ background:var(--panel2);
  color:var(--purple); box-shadow:inset 0 0 0 1px var(--purple-l); }
</style>"""
