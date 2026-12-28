"""SPOILERS for Station Ten. Secrets, favours, trades and promised votes, and an end reached by either road (D-082, D-083)."""

import json
import sys
from pathlib import Path

import pytest

from orchestrator.llm import MockLLM
from rpg import accuse, actions, leverage, needs, suspicion, sway, turn, writer
from rpg.world import Event, _send

sys.path.insert(0, str(Path(__file__).parent))
from test_station_ten import FIVE, knows, later, start  # noqa: E402

ALL = ["rosalind", *FIVE]


def room(w, c, place, *people):
    """These people with the player, staying, and everybody else somewhere else."""
    w.state.characters[c].place = place
    for p in ALL:
        there = place if p in people else "garage" if place != "garage" else "kitchen"
        _send(w.state, p, there, 5000, "for the test")
        w.state.things[p].at = there


async def play(w, c, direct=None, text=""):
    model = MockLLM(default='{"manner": "", "say": "All right.", "other": "", "other_say": ""}')
    return [e async for e in turn.play_turn(w, c, text=text, direct=direct, interpreter=model, narrator=model, speaker=model)]


def shown(out):
    return " ".join(e.get("notice") or e.get("t") or "" for e in out)


def roll(monkeypatch, n):
    monkeypatch.setattr(sway, "_dice", lambda *a: n)


def bargain(give, want, who="winifred"):
    return {"action": "bargain", "target": who, "give": give, "want": want}


async def test_a_secret_kept_buys_what_they_know(tmp_path):
    w, c = start(tmp_path, "emil")
    room(w, c, "kitchen", "winifred")
    assert leverage.QUIET not in [o["id"] for o in leverage.offers(w, c, "winifred")]
    knows(w, c, "owns_winifred")
    out = shown(await play(w, c, bargain("quiet", "tell")))
    assert "swallow" in out and "odd_winifred_emil" in w.state.characters[c].clues
    assert leverage.standing(w, "winifred") == "quiet" and w.state.regard_of("winifred", c) == 1
    assert any("keep quiet" in line for _, line in leverage.journal(w, c))


async def test_a_secret_is_no_use_with_somebody_else_there(tmp_path):
    w, c = start(tmp_path, "emil")
    room(w, c, "kitchen", "winifred", "cormac")
    knows(w, c, "owns_winifred")
    assert "Cormac Daly would hear" in shown(await play(w, c, bargain("quiet", "tell")))
    assert leverage.standing(w, "winifred") == ""


async def test_telling_everybody_uses_it_up_and_breaks_a_promise(tmp_path):
    w, c = start(tmp_path, "emil")
    room(w, c, "kitchen", "winifred")
    knows(w, c, "owns_winifred")
    await play(w, c, bargain("quiet", "vote:emil"))
    assert w.state.pledges["winifred"]["of"] == "emil"
    assert "broke your word" in " ".join(leverage.out(w, c, "winifred", ["winifred", "bea"]))
    assert "winifred" not in w.state.pledges and w.state.regard_of("winifred", c) <= -2
    assert suspicion.score(w, "winifred", "player") >= 3
    assert {"quiet", "threat"}.isdisjoint(o["id"] for o in leverage.offers(w, c, "winifred"))


async def test_a_confrontation_in_private_stays_private(tmp_path):
    w, c = start(tmp_path, "emil")
    room(w, c, "kitchen", "winifred")
    knows(w, c, "lie_winifred", "tins_seen")
    out = shown(await play(w, c, {"action": "confront", "target": "winifred", "with": ["tins_seen"], "words": ""}))
    assert "Nobody else heard" in out and leverage.standing(w, "winifred") == ""
    assert not any("tins" in m.text for m in w.state.held("cormac", "memory"))
    w, c = start(tmp_path / "b" if (tmp_path / "b").mkdir() is None else tmp_path, "emil")
    room(w, c, "kitchen", "winifred", "bea")
    knows(w, c, "lie_winifred", "tins_seen")
    await play(w, c, {"action": "confront", "target": "winifred", "with": ["tins_seen"], "words": ""})
    assert leverage.standing(w, "winifred") == "out"


async def test_blackmail_gets_it_and_is_resented_or_backfires(tmp_path, monkeypatch):
    w, c = start(tmp_path, "emil")
    room(w, c, "kitchen", "winifred")
    knows(w, c, "owns_winifred")
    roll(monkeypatch, 12)
    await play(w, c, bargain("threat", "tell"))
    assert "odd_winifred_emil" in w.state.characters[c].clues and w.state.regard_of("winifred", c) == -2
    await play(w, c, bargain("threat", "vote:emil"))
    assert w.state.pledges["winifred"]["how"] == "threat"
    roll(monkeypatch, 2)
    out = shown(await play(w, c, bargain("threat", "vote:bea")))
    assert "will tell Rosalind" in out and leverage.standing(w, "winifred") == "out"


async def test_a_secret_can_be_sold_once_to_somebody_it_matters_to(tmp_path, monkeypatch):
    w, c = start(tmp_path, "emil")
    knows(w, c, "owns_winifred")
    room(w, c, "radio_room", "cormac")
    roll(monkeypatch, 12)
    out = shown(await play(w, c, bargain("sell:winifred", "tell", "cormac")))
    assert "hums" in out and "may get back to Winifred" in out and suspicion.score(w, "cormac", "winifred") >= 2
    assert leverage.standing(w, "winifred") == "out" and w.state.regard_of("winifred", c) == 0  # nobody has told them yet
    for p in ("cormac", "bea", "winifred"):  # spent: with the same person, with anybody else, and with its owner
        assert not any("winifred" in o["id"] or "tins" in o["name"] for o in leverage.offers(w, c, p))


async def test_gossip_is_not_a_secret_and_nobody_pays_for_what_they_have_heard(tmp_path):
    w, c = start(tmp_path, "emil")
    knows(w, c, "heard_cormac")  # Winifred says it to anybody who will listen
    assert not leverage.known(w, c, "cormac") and not any("private call" in o["name"] for p in FIVE for o in leverage.offers(w, c, p))
    knows(w, c, "log_seen")
    assert leverage.known(w, c, "cormac") and leverage.worth(w, "haruto", "sell:cormac")[0] >= 2
    key = next(k for k, r in w.module.reasons.items() if r.of == "cormac" and set(r.seen) & {"heard_cormac", "log_seen"} or r.of == "cormac" and r.tells == "heard_cormac")
    suspicion.take_up(w, "haruto", key, "cormac", 2, "x")
    assert leverage.worth(w, "haruto", "sell:cormac")[0] == 0


async def test_when_it_is_not_enough_they_say_what_is_and_doing_it_pays(tmp_path, monkeypatch):
    w, c = start(tmp_path, "emil")
    room(w, c, "kitchen", "winifred")
    roll(monkeypatch, 2)
    out = shown(await play(w, c, bargain("ask", "tell")))
    assert "would do it for this" in out and "beef" in out and "odd_winifred_emil" not in w.state.characters[c].clues
    assert any("A bargain" in line for _, line in leverage.journal(w, c))
    paid = " ".join(needs.settle(w, c, "joint"))
    assert "keeps their side" in paid and "swallow" in paid and "odd_winifred_emil" in w.state.characters[c].clues
    assert leverage.owed(w, "winifred") == 0


def reads(**got):
    return MockLLM(default=json.dumps({"bargain": True, "offer": 0, "want": 1, "else": "", "put": 0, "manner": "", "say": "Fine.", "other": "", "other_say": "", **got}))


async def say(w, c, text, model, **direct):
    return shown([e async for e in turn.play_turn(w, c, text=text, direct=direct or None, interpreter=model, narrator=model, speaker=model)])


async def test_an_offer_can_be_put_in_your_own_words(tmp_path):
    w, c = start(tmp_path, "emil")
    room(w, c, "kitchen", "winifred")
    knows(w, c, "owns_winifred")
    out = await say(w, c, "Winifred, I won't tell a soul about those tins, but you've got to tell me what you've noticed", reads(offer=1))
    assert "swallow" in out and leverage.standing(w, "winifred") == "quiet"


async def test_words_typed_under_bargain_count_with_what_was_picked(tmp_path, monkeypatch):
    w, c = start(tmp_path, "emil")
    room(w, c, "kitchen", "winifred")
    roll(monkeypatch, 7)
    direct = {"action": "bargain", "target": "winifred", "give": "", "want": "tell", "words": "please, you have fed me all winter and I want us all home"}
    assert "how you put it +2" in await say(w, c, "", reads(put=2), **direct)


async def test_an_offer_of_something_you_have_not_got_is_said_to_be_no_use(tmp_path, monkeypatch):
    w, c = start(tmp_path, "emil")
    room(w, c, "kitchen", "winifred")
    roll(monkeypatch, 2)
    out = await say(w, c, "Winifred, in exchange for a yacht, tell me what you know", reads(**{"else": "a yacht"}))
    assert "a yacht" in out and "odd_winifred_emil" not in w.state.characters[c].clues


async def test_what_is_left_vague_is_filled_in_from_what_there_is(tmp_path):
    w, c = start(tmp_path, "emil")
    room(w, c, "kitchen", "winifred")
    knows(w, c, "log_seen")
    got = await leverage.read(w, c, "winifred", "x", reads(want=0, **{"else": "something juicy about Cormac"}))
    assert (got["give"], got["want"], got["else"]) == ("sell:cormac", "tell", "")


async def test_an_answer_that_cannot_be_used_is_asked_for_once_more(tmp_path):
    w, c = start(tmp_path, "emil")
    room(w, c, "kitchen", "winifred")
    model = reads().script('{"type": "object"}')
    assert (await leverage.read(w, c, "winifred", "x", model))["want"] == "tell" and len(model.calls) == 2
    model = MockLLM(default="{}")
    assert await leverage.read(w, c, "winifred", "x", model) is None and len(model.calls) == 2


def test_ordinary_talk_is_not_sent_to_be_read_as_a_bargain(tmp_path):
    w, c = start(tmp_path, "emil")
    room(w, c, "kitchen", "winifred")
    for line in ("How are you?", "Seen any good films lately?", "say to Winifred Tate: What were you doing on Monday night?"):
        assert not leverage.offering(w, c, line)
    assert leverage.offering(w, c, "say to Winifred Tate: what do you want for it?") == "winifred"
    assert leverage.offering(w, c, "look nobody has to hear about that ok? what have you seen")
    assert not leverage.offering(w, c, "Those tins look good")
    knows(w, c, "owns_winifred")  # what they hide is worth bringing up only once it is known
    assert leverage.offering(w, c, "Those tins look good")


async def test_a_need_that_is_met_pays(tmp_path):
    w, c = start(tmp_path, "emil")
    room(w, c, "kitchen", "winifred")
    assert any("owes you a favour" in n for n in needs.settle(w, c, "joint"))
    await play(w, c, bargain("favour", "tell"))
    assert "odd_winifred_emil" in w.state.characters[c].clues and leverage.owed(w, "winifred") == 0


def test_whoever_is_not_real_points_at_somebody_else(tmp_path):
    w, c = start(tmp_path, "emil")
    assert w.module.trades[leverage.trade(w, c, "emil")].tells != "odd_emil_emil"
    told = [w.module.trades[leverage.trade(w, c, p)].tells for p in FIVE[:-1]]
    assert sum(k.endswith("_emil") for k in told) == 2  # the other two can only say who it is not
    assert all(k.startswith("fine_") for k in told if not k.endswith("_emil"))


def test_what_they_want_something_for_never_comes_out_in_talk(tmp_path):
    w, c = start(tmp_path, "emil")
    assert not any(k.startswith("odd_") for p in FIVE for k in actions.clues_on_offer(w, c, p))


def test_a_promised_vote_is_the_one_given_and_lasts_one_count(tmp_path):
    w, c = start(tmp_path, "emil")
    w.commit(Event(type="pledged", character=c, data={"person": "bea", "of": "haruto", "how": "favour"}))
    assert suspicion.tally(w, c, "k", ALL, False)[0]["bea"] == "haruto"
    suspicion.count(w, c, "k", ALL, False)
    assert not w.state.pledges


async def test_use_with_nothing_named_asks_on_whom(tmp_path):
    w, c = start(tmp_path, "emil")
    room(w, c, "surgery", "winifred")
    w.state.things["compass"].at = f"character:{c}"
    assert "on whom?" in shown(await play(w, c, text="use compass"))


async def test_the_line_the_page_leaves_means_the_same(tmp_path):
    w, c = start(tmp_path, "emil")
    room(w, c, "kitchen", "winifred")
    knows(w, c, "owns_winifred")
    line = "bargain with Winifred Tate: offer: Keep quiet about the hidden tins; for: Tell me what you know"
    assert leverage.typed(w, c, line) == bargain("quiet", "tell")
    assert "Choose Bargain" in shown(await play(w, c, text="blackmail Winifred"))


async def by_people(w, c, of):
    """Three secrets, three promises, and a show of hands."""
    for p in [p for p in FIVE if p != of][:3]:
        room(w, c, "surgery", p)
        knows(w, c, f"owns_{p}")
        await play(w, c, bargain("quiet", f"vote:{of}", p))
    room(w, c, "mess", *ALL)
    assert [x["id"] for x in leverage.can_force(w, c)] == [of]
    first = shown(await play(w, c, {"action": "force", "target": of}))
    assert "Go ahead" in first and w.state.stakes["named"][0] == "nobody"
    return shown(await play(w, c, text="y"))


def ended(w, c):
    later(w, c, w.module.goal.deadline_day, 23, 59)
    return w.state.stakes["verdict"][0], w.state.ending


@pytest.mark.parametrize("extra", FIVE)
async def test_the_end_can_be_reached_by_people_alone(tmp_path, extra):
    w, c = start(tmp_path, extra)
    await by_people(w, c, extra)
    assert w.state.stakes["named"][0] == extra
    verdict, ending = ended(w, c)
    assert verdict == "right" and ending is not None


async def test_a_crowd_can_be_wrong(tmp_path):
    w, c = start(tmp_path, "emil")
    await by_people(w, c, "bea")
    verdict, ending = ended(w, c)
    assert verdict == "wrong" and ending is not None


@pytest.mark.parametrize("extra", FIVE)
def test_the_end_can_be_reached_by_evidence_alone(tmp_path, extra):
    w, c = start(tmp_path, extra)
    room(w, c, "mess", *ALL)
    keys = knows(w, c, "base_six", f"wrong_{extra}", f"swings_{extra}")
    accuse.make(w, c, "rosalind", extra, "extra", keys)
    accuse.make(w, c, "rosalind", extra, "extra", keys)
    assert w.state.stakes["named"][0] == extra and not w.state.pledges and not w.state.leverage
    verdict, ending = ended(w, c)
    assert verdict == "right" and ending is not None


async def test_a_threatened_vote_can_fail_when_it_matters(tmp_path, monkeypatch):
    w, c = start(tmp_path, "emil")
    for p in ("cormac", "bea", "haruto"):
        w.commit(Event(type="pledged", character=c, data={"person": p, "of": "emil", "how": "threat"}))
    room(w, c, "mess", *ALL)
    roll(monkeypatch, 2)
    await play(w, c, {"action": "force", "target": "emil"})
    out = shown(await play(w, c, text="y"))
    assert "threatened them" in out and w.state.stakes["named"][0] == "nobody"
    assert suspicion.score(w, "rosalind", "player") >= 2


async def test_the_player_is_told_when_somebody_is_holding_something_back(tmp_path):
    w, c = start(tmp_path, "emil")
    room(w, c, "surgery", "haruto")
    got = leverage.notice(w, c)
    assert "Use Bargain" in got[1] and leverage.notice(w, c) == []


def test_what_you_do_first_does_not_hide_who_answers(tmp_path):
    w, c = start(tmp_path, "emil")
    room(w, c, "surgery", "winifred", "cormac")
    told = 'You ask Winifred about the wall. Winifred folds her arms. "Cormac was in his bunk, he says."'
    assert writer.spoken(w, c, told, "winifred") == {"winifred": "Cormac was in his bunk, he says."}
    assert writer.spoken(w, c, 'You say, "Come out." Winifred does not.', "winifred") == {}


def test_what_you_say_first_does_not_hide_who_answers(tmp_path):
    w, c = start(tmp_path, "emil")
    room(w, c, "surgery", "haruto")
    told = 'You say, "They were solid? All of them?" Haruto Endo looks up. "Solid, yes."'
    assert writer.spoken(w, c, told, "haruto") == {"haruto": "Solid, yes."}


def test_one_word_in_common_is_not_having_said_it():
    from rpg.npc import left_out
    say = "I put down a dozen of ginger beer in April, for when the sun comes back. Under the kitchen sink. If anybody's touched it I'll know."
    assert left_out(say, "I'm standing in a kitchen that smells of burnt porridge.") and not left_out(say, "There's ginger beer under the kitchen sink.")
