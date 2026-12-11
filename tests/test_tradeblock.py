"""Trade Block: the pure logic (kreeper/tradeblock.py) and its storage
(storage.load_block / mutate_block) against the local file and a faked
GitHub Contents API. Nothing here touches the network."""
import base64
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from kreeper import storage  # noqa: E402
from kreeper import tradeblock as tb  # noqa: E402

POS = {"p1": "RB", "p2": "WR", "p3": "WR"}.get


def _sell(owner="heath", pid="p1", asks=None, **kw):
    return tb.new_listing(owner, "sell", player_id=pid,
                          asks=asks or [{"t": "pick", "year": 2027, "round": 3}], now=1000, **kw)


# ------------------------------------------------------------------ logic
def test_relisting_the_same_player_replaces_the_open_listing():
    b = tb.add_listing(tb.blank(), _sell())
    b = tb.add_listing(b, _sell(note="lower price"))
    assert [x["status"] for x in b["listings"]] == ["withdrawn", "open"]
    assert len(tb.active(b)) == 1


def test_offer_flow_accept_declines_the_rest_and_marks_agreed():
    b = tb.add_listing(tb.blank(), _sell())
    lid = b["listings"][0]["id"]
    o1 = tb.new_offer("brandon", picks=[{"year": 2027, "round": 2, "label": "2027 R2"}])
    o2 = tb.new_offer("tanner", players=["p2"])
    b = tb.add_offer(b, lid, o1)
    b = tb.add_offer(b, lid, o2)
    b = tb.respond(b, lid, o1["id"], "accept", by="tanner")      # not his listing: ignored
    assert b["listings"][0]["status"] == "open"
    b = tb.respond(b, lid, o1["id"], "accept", by="heath")
    x = b["listings"][0]
    assert x["status"] == "agreed"
    assert [o["status"] for o in x["offers"]] == ["accepted", "declined"]
    # agreed listings take no new offers
    b = tb.add_offer(b, lid, tb.new_offer("mike", players=["p3"]))
    assert len(b["listings"][0]["offers"]) == 2


def test_decline_then_offer_again_then_accept():
    b = tb.add_listing(tb.blank(), _sell())
    lid = b["listings"][0]["id"]
    o1 = tb.new_offer("brandon", players=["p2"])
    b = tb.respond(tb.add_offer(b, lid, o1), lid, o1["id"], "decline", by="heath")
    assert b["listings"][0]["status"] == "open"
    assert tb.my_offer(b["listings"][0], "brandon") is None
    o2 = tb.new_offer("brandon", picks=[{"year": 2027, "round": 1, "label": "2027 R1"}])
    b = tb.respond(tb.add_offer(b, lid, o2), lid, o2["id"], "accept", by="heath")
    x = b["listings"][0]
    assert x["status"] == "agreed" and tb.my_offer(x, "brandon")["id"] == o2["id"]
    assert [o["status"] for o in x["offers"]] == ["declined", "accepted"]


def test_withdrawing_the_accepted_offer_reopens_the_listing():
    b = tb.add_listing(tb.blank(), _sell())
    lid = b["listings"][0]["id"]
    o = tb.new_offer("brandon", players=["p2"])
    b = tb.respond(tb.add_offer(b, lid, o), lid, o["id"], "accept", by="heath")
    b = tb.respond(b, lid, o["id"], "withdraw", by="heath")      # only the maker can withdraw
    assert b["listings"][0]["status"] == "agreed"
    b = tb.respond(b, lid, o["id"], "withdraw", by="brandon")
    assert b["listings"][0]["status"] == "open"


def test_a_seller_cannot_offer_on_their_own_listing_and_new_offers_replace_old():
    b = tb.add_listing(tb.blank(), _sell())
    lid = b["listings"][0]["id"]
    b = tb.add_offer(b, lid, tb.new_offer("heath", players=["p2"]))
    assert b["listings"][0]["offers"] == []
    b = tb.add_offer(b, lid, tb.new_offer("brandon", players=["p2"]))
    b = tb.add_offer(b, lid, tb.new_offer("brandon", players=["p3"]))
    assert [o["status"] for o in b["listings"][0]["offers"]] == ["withdrawn", "pending"]


def test_only_the_owner_can_take_a_listing_down():
    b = tb.add_listing(tb.blank(), _sell())
    lid = b["listings"][0]["id"]
    assert tb.withdraw(b, lid, "brandon")["listings"][0]["status"] == "open"
    assert tb.withdraw(b, lid, "heath")["listings"][0]["status"] == "withdrawn"


def test_refresh_closes_traded_dropped_and_expired():
    b = tb.blank()
    for x in (_sell(pid="p1"), _sell(pid="p2"), _sell(pid="p3", until="sunday")):
        tb.add_listing(b, x)
    rosters = {"heath": ["p3"], "mike": ["p1"]}          # p1 traded to Mike, p2 dropped
    assert tb.refresh(b, rosters, now=1001)
    assert [x["status"] for x in b["listings"]] == ["traded", "dropped", "open"]
    assert tb.refresh(b, rosters, now=b["listings"][2]["expires"] + 1)
    assert b["listings"][2]["status"] == "expired"
    assert not tb.refresh(b, rosters, now=10 ** 10)


def test_an_agreed_deal_closes_as_traded_once_sleeper_shows_the_move():
    b = tb.add_listing(tb.blank(), _sell(pid="p1"))
    lid = b["listings"][0]["id"]
    o = tb.new_offer("brandon", players=["p2"])
    b = tb.respond(tb.add_offer(b, lid, o), lid, o["id"], "accept", by="heath")
    assert not tb.refresh(b, {"heath": ["p1"], "brandon": ["p2"]}, now=1001)   # not in Sleeper yet
    assert tb.refresh(b, {"heath": ["p2"], "brandon": ["p1"]}, now=1002)
    assert b["listings"][0]["status"] == "traded" and tb.active(b) == []


def test_refresh_with_no_rosters_closes_nothing():
    b = tb.add_listing(tb.blank(), _sell(pid="p1"))
    assert not tb.refresh(b, {}, now=1001)
    assert b["listings"][0]["status"] == "open"


def test_trade_deadline_closes_everything_open():
    b = tb.add_listing(tb.blank(), tb.new_listing("jared", "want", want_pos="RB", now=1000))
    assert tb.refresh(b, {}, closed_for_season=True)
    assert b["listings"][0]["status"] == "expired"


def test_sunday_kickoff_is_the_next_sunday_18_utc():
    wed = datetime(2026, 11, 18, 15, tzinfo=timezone.utc).timestamp()
    k = datetime.fromtimestamp(tb.next_sunday_kickoff(wed), tz=timezone.utc)
    assert (k.year, k.month, k.day, k.hour) == (2026, 11, 22, 18)
    late_sun = datetime(2026, 11, 22, 20, tzinfo=timezone.utc).timestamp()
    assert datetime.fromtimestamp(tb.next_sunday_kickoff(late_sun), tz=timezone.utc).day == 29


def test_check_asks_against_a_viewers_assets():
    x = _sell(asks=[{"t": "pick", "year": 2027, "round": 3}, {"t": "pos", "pos": "WR"}, {"t": "offer"}])
    assets = {"picks": [{"year": 2027, "round": 2, "label": "2027 R2"},
                        {"year": 2028, "round": 1, "label": "2028 R1"}],
              "spare": {"WR": ["George Pickens"]}}
    got = tb.check_asks(x, assets)
    assert [g["ok"] for g in got] == [True, True, False]
    assert got[0]["have"] == "2027 R2" and got[1]["have"] == "George Pickens"
    assert [g["text"] for g in got] == ["2027 3rd or better", "A WR", "Make me an offer"]
    assert tb.ask_text({"t": "pick", "year": 2027, "round": 12}) == "2027 12th or better"


def test_no_faab_anywhere():
    o = tb.new_offer("b", players=["p2"])
    assert "faab" not in o
    assert tb.ask_text({"t": "faab", "min": 5}) == "Make me an offer"   # stray old data reads harmlessly


def test_offer_covers_any_one_ask():
    x = _sell(asks=[{"t": "pick", "year": 2027, "round": 3}, {"t": "pos", "pos": "WR"}])
    assert tb.offer_covers(x, tb.new_offer("b", picks=[{"year": 2027, "round": 3, "label": ""}]), POS)
    assert not tb.offer_covers(x, tb.new_offer("b", picks=[{"year": 2027, "round": 4, "label": ""}]), POS)
    assert tb.offer_covers(x, tb.new_offer("b", players=["p2"]), POS)
    assert not tb.offer_covers(x, tb.new_offer("b", players=["p1"]), POS)
    z = _sell(asks=[{"t": "offer"}])
    assert tb.offer_covers(z, tb.new_offer("b", players=["p1"]), POS)
    assert not tb.offer_covers(z, tb.new_offer("b"), POS)


# ---------------------------------------------------------------- storage
def test_local_fallback_round_trip(tmp_path, monkeypatch):
    monkeypatch.setenv("KREEPER_DATA", str(tmp_path))
    monkeypatch.setattr(storage, "_gh_config", lambda: None)
    assert storage.load_block() == {"listings": []}
    x = _sell()
    storage.mutate_block(lambda d: tb.add_listing(d, x))
    got = storage.load_block()
    assert [y["id"] for y in got["listings"]] == [x["id"]]
    assert json.loads((tmp_path / "trade_block.json").read_text())["listings"][0]["id"] == x["id"]


class _Resp:
    def __init__(self, status, body=None, content=b""):
        self.status_code, self._body, self.content = status, body, content

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class _FakeGitHub:
    """The Contents API for one file, with sha checks. `conflicts` PUTs are
    answered 409 after another writer lands a listing first."""

    def __init__(self, conflicts=0, get_status=200):
        self.data, self.sha, self.n = {"listings": []}, "s0", 0
        self.conflicts, self.get_status, self.puts, self.gets = conflicts, get_status, 0, 0

    def get(self, url, headers=None, params=None, timeout=None):
        self.gets += 1
        if "/branches/" in url:
            return _Resp(200, {})
        if self.get_status != 200:
            return _Resp(self.get_status)
        enc = base64.b64encode(json.dumps(self.data).encode()).decode()
        return _Resp(200, {"content": enc, "sha": self.sha})

    def put(self, url, headers=None, json=None, timeout=None):  # noqa: A002
        self.puts += 1
        if self.conflicts:
            self.conflicts -= 1
            self.data["listings"].append(tb.new_listing("rival", "want", want_pos="TE", now=5))
            self._bump()
            return _Resp(409)
        if json.get("sha") != self.sha:
            return _Resp(409)
        import json as _j
        self.data = _j.loads(base64.b64decode(json["content"]).decode())
        self._bump()
        return _Resp(200, {})

    def _bump(self):
        self.n += 1
        self.sha = f"s{self.n}"


@pytest.fixture
def gh(monkeypatch):
    def make(**kw):
        fake = _FakeGitHub(**kw)
        monkeypatch.setattr(storage, "_gh_config", lambda: ("tok", "o/r", "data-branch"))
        monkeypatch.setattr(storage.requests, "get", fake.get)
        monkeypatch.setattr(storage.requests, "put", fake.put)
        monkeypatch.setattr(storage, "_BLOCK_CACHE", {})
        monkeypatch.setattr(storage, "_BRANCH_SEEN", set())
        return fake
    return make


def test_github_save_reapplies_the_change_after_a_sha_conflict(gh):
    fake = gh(conflicts=1)
    x = _sell()
    storage.mutate_block(lambda d: tb.add_listing(d, x))
    owners = [y["owner"] for y in fake.data["listings"]]
    assert owners == ["rival", "heath"]          # neither write lost
    assert fake.puts == 2
    # write-through: the saver sees his own listing without another fetch
    gets = fake.gets
    assert [y["owner"] for y in storage.load_block()["listings"]] == ["rival", "heath"]
    assert fake.gets == gets


def test_github_save_gives_up_and_raises_when_conflicts_never_stop(gh):
    gh(conflicts=10)
    with pytest.raises(RuntimeError):
        storage.mutate_block(lambda d: d)


def test_github_read_is_cached_and_a_copy(gh):
    fake = gh()
    a = storage.load_block()
    a["listings"].append("junk")
    b = storage.load_block()
    assert b == {"listings": []} and fake.gets == 1


def test_github_read_serves_last_good_on_error_and_raises_with_none(gh, monkeypatch):
    fake = gh()
    storage.mutate_block(lambda d: tb.add_listing(d, _sell()))
    monkeypatch.setattr(storage, "_BLOCK_TTL", -1)        # force a refetch
    fake.get_status = 500
    assert len(storage.load_block()["listings"]) == 1     # stale-on-error
    monkeypatch.setattr(storage, "_BLOCK_CACHE", {})
    with pytest.raises(RuntimeError):
        storage.load_block()                              # never a silent empty board


def test_github_rate_limit_falls_back_to_the_raw_cdn(gh, monkeypatch):
    gh(get_status=403)
    raw = json.dumps({"listings": [_sell()]}).encode()
    monkeypatch.setattr(storage, "_raw_get", lambda repo, branch, path: raw)
    data, sha = storage._gh_get_block()
    assert len(data["listings"]) == 1 and sha == storage._blob_sha(raw)
