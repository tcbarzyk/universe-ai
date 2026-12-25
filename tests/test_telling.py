import asyncio
import json

from orchestrator.llm import MockLLM

from rpg import actions, telling
from rpg.module import load_module
from rpg.save import World


def start(tmp_path, place="parlour"):
    w = World.create(tmp_path / "w.world", load_module("packs/otters_weir"))
    c = actions.join(w, "Rowan", [])
    w.state.characters[c].place = place
    w.state.things["constance"].at = "parlour"
    return w, c


def claim(words, who, does, what="", how="done", sentence=1):
    return {"sentence": sentence, "words": words, "who": who, "does": does, "what": what, "how": how}


def check(w, c, text, *claims, new=()):
    return asyncio.run(telling.true_only(w, c, text, list(new), MockLLM().script(json.dumps({"claims": list(claims)}))))


def test_someone_still_here_has_not_left(tmp_path):
    w, c = start(tmp_path)
    text = 'Dame Constance shuffles out through the far door. The clock ticks.'
    assert check(w, c, text, claim("shuffles out", "Dame Constance Harcastle", "leaves")) == "The clock ticks."
    w.state.things["constance"].at = "green"
    assert check(w, c, text, claim("shuffles out", "Dame Constance Harcastle", "leaves")) == text


def test_what_you_carry_is_not_taken_from_you_by_words_and_speech_is_kept(tmp_path):
    w, c = start(tmp_path)
    w.state.things["veil"].at = f"character:{c}"
    text = '"Give it here," she says, and takes the veil from you.'
    out = check(w, c, text, claim("takes the veil", "Dame Constance Harcastle", "takes", "wedding veil"))
    assert out == '"Give it here,"'


def test_a_report_is_ignored_unless_it_quotes_the_sentence_and_says_it_was_done(tmp_path):
    w, c = start(tmp_path)
    text = "Dame Constance does not leave her chair."
    for made_up in (claim("she runs away", "Dame Constance", "leaves"), claim("does not leave", "Dame Constance", "leaves", how="not"),
                    claim("her chair", "Dame Constance", "leaves")):
        assert check(w, c, text, made_up) == text


def test_picked_up_and_put_straight_back_is_nothing(tmp_path):
    w, c = start(tmp_path, "kitchen")
    rake = next(k for k, e in w.state.things.items() if e.name == "oven rake")
    text = "Barnaby picks up the rake and puts it back."
    assert check(w, c, text, claim("picks up the rake", "Barnaby Stitch", "takes", "oven rake"),
                 claim("puts it back", "Barnaby Stitch", "puts_down", "oven rake")) == text
    assert w.state.things[rake].at == "kitchen"


def test_a_call_needs_the_game_to_have_made_one(tmp_path):
    w, c = start(tmp_path)
    text = "Dame Constance pulls out her phone and calls the reeve."
    assert check(w, c, text, claim("calls the reeve", "Dame Constance", "calls_away")) == ""


def test_a_tool_just_used_may_be_picked_up_and_left(tmp_path):
    from types import SimpleNamespace
    w, c = start(tmp_path, "boathouse")
    text = "Ulf takes the long boathook from the wall."
    took = claim("takes the long boathook", "Ulf Reed", "takes", "long boathook")
    assert check(w, c, text, took) == ""
    used = SimpleNamespace(type="ruled", data={"item": "boathook"})
    assert check(w, c, text, took, new=[used]) == text
