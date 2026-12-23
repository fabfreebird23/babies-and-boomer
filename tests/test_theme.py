"""Guards on the site's look: the rules that are easy to break one line at a
time (another typeface, 9px text, pale gold on cream)."""
import ast
import re
from pathlib import Path

from kreeper import faces, playoffs_view, theme

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "app.py").read_text()
SHEETS = theme.CSS + theme.TRADE_BLOCK_CSS + faces.CSS + APP + (ROOT / "kreeper" / "playoffs_view.py").read_text()


def _token(name):
    v = re.search(rf"--{name}:(#[0-9a-f]{{3,6}}|var\(--[\w-]+\))", theme.CSS).group(1)
    if v.startswith("var"):
        return _token(v[6:-1])
    return v if len(v) == 7 else "#" + "".join(c * 2 for c in v[1:])


def _contrast(a, b):
    def lum(h):
        c = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        c = [v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4 for v in c]
        return .2126 * c[0] + .7152 * c[1] + .0722 * c[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + .05) / (lo + .05)


def test_text_tokens_read_on_every_surface():
    for text in ("ink", "muted", "dim", "gold-ink", "teal", "amber", "red", "blue"):
        for surface in ("bg", "panel", "panel2"):
            assert _contrast(_token(text), _token(surface)) >= 4.5, (text, surface)
    assert _contrast(_token("ink"), _token("gold")) >= 4.5
    assert _contrast(_token("on-royal"), _token("royal")) >= 4.5


def test_typefaces():
    faces = set(re.findall(r"family=([A-Za-z+]+)", theme.CSS))
    assert faces == {"Inter", "Oswald", "Anton", "Yellowtail"}
    assert not re.search(r"Playfair|Roboto Mono", SHEETS)


def test_no_text_under_12px():
    small = [s for s in re.findall(r"font-size:([\d.]+)px", SHEETS) if float(s) < 12]
    assert small == []


def test_markdown_text_colour_is_inherited():
    """A blanket `span{color:… !important}` is what whited out the gold buttons."""
    assert not re.search(r'stMarkdownContainer"\] (p|span|li)\s*[,{][^}]*!important', theme.CSS)


def test_every_css_variable_used_is_defined():
    defined = set(re.findall(r"(--[\w-]+)\s*:", SHEETS))
    assert set(re.findall(r"var\((--[\w-]+)", SHEETS)) <= defined


def test_stat_html_leaves_out_what_it_is_not_given():
    assert theme.stat_html("$5", "Pot") == '<div class="stat"><span>Pot</span><b>$5</b></div>'
    full = theme.stat_html("+190", "Favorite", "Chase", "win")
    assert "<small>win</small>" in full and "<i>Chase</i>" in full


def test_icons_are_line_drawings_not_typed_characters():
    out = theme.icon("chevron") if "chevron" in theme._ICONS else theme.icon(next(iter(theme._ICONS)))
    assert out.startswith("<svg") and 'aria-hidden="true"' in out


def test_heroes_use_the_sites_typefaces():
    for f in (ROOT / "kreeper" / "static").glob("*.html"):
        src = f.read_text()
        fams = set(re.findall(r"family=([A-Za-z+]+)", src))
        assert fams <= {"Anton", "Inter", "Oswald"}, f.name


def test_playoff_home_has_no_glow_outside_the_scene():
    css = playoffs_view.HOME_CSS
    assert "gradient" not in css and "border-left:3px" not in css and "opacity" not in css.replace("never in opacity", "")
    assert not re.search(r"#[0-9a-f]{3,6}\b", css), "colours come from the tokens"


def test_no_developer_text_on_the_page():
    assert "python scripts/" not in "\n".join(l for l in APP.splitlines() if "st." in l)


def test_no_list_scrolls_inside_its_own_box():
    assert not re.search(r"max-height:\d+px;overflow", APP)


def test_title_odds_fit_a_phone():
    """Team, odds and win % stay as columns; the rest folds under the name."""
    from pathlib import Path
    src = (Path(__file__).resolve().parent.parent / "app.py").read_text()
    fn = src[src.index("def render_odds("):src.index("def render_draft_board(")]
    assert fn.count('num wide') == 3 and fn.count('<th class="wide">') == 3
    assert '<i class="ph">{r["Record"]}' in fn


def test_a_finished_teams_odds_say_out():
    fn = APP[APP.index("def render_odds("):APP.index("def render_draft_board(")]
    assert ">Out<" in fn


def _app_fn(name, **ns):
    """One pure helper lifted out of app.py, which can't be imported here."""
    node = next(n for n in ast.parse(APP).body if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(compile(ast.Module([node], []), "app.py", "exec"), ns)
    return ns[name]


def test_score_chips_print_no_html_entities():
    assert _app_fn("_po_plain", re=re)("<b>Win</b> &gt; 5&ndash;4 &amp; out") == "Win > 5\u20134 & out"


def test_a_playoff_game_is_not_live_before_a_point_is_scored():
    on = _app_fn("_po_on")
    leg = lambda a, b, st="live": {"a": {"pts": a, "state": st}, "b": {"pts": b, "state": st}}
    assert not on({"state": "live", "kind": "h2h", "legs": [leg(0, None)]})
    assert on({"state": "live", "kind": "h2h", "legs": [leg(0, 6.2)]})
    assert not on({"state": "final", "kind": "h2h", "legs": [leg(90, 80, "final")]})
    assert on({"state": "live", "kind": "three", "legs": [{"pts": 0, "state": "live"}, {"pts": 1.0, "state": "live"}]})


def test_a_two_week_games_win_chance_is_the_whole_games():
    f = _app_fn("_game_wp", _wp=lambda a, b: 0.9)
    g = {"a": "1", "b": "2", "p_a": 30.0}
    ctx = {"bracket": {"1": g, "2": g}}
    assert f(ctx, {"owner": "1"}, {}, {}) == .3 and f(ctx, {"owner": "2"}, {}, {}) == .7
    assert f({"bracket": {}}, {"owner": "1"}, {}, {}) == .9


def test_a_pages_styles_outlive_it():
    """Streamlit drops a page's own <style> before its last frame has faded."""
    head = APP[APP.index("st.set_page_config("):APP.index("LEAGUE = ")]
    for css in ("theme.CSS", "faces.CSS", "playoffs_view.CSS", "playoffs_view.HOME_CSS", "theme.TRADE_BLOCK_CSS"):
        assert css in head and APP.count(css) == 1, css
    assert '"\\n".join((theme.CSS' in head, "run together, all but the first are printed on the page"
