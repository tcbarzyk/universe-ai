import asyncio
import json

import pytest

from orchestrator.llm import MockLLM
from rpg import actions, orders, tasks
from rpg.module import load_module
from rpg.save import World


@pytest.fixture
def town(tmp_path):
    w = World.create(tmp_path / "s.world", load_module("packs/switchboard"))
    c = actions.join(w, "Joe", [])
    actions.move(w, c, "bakery")
    return w, c


def agreed(thing, clock="08:00", tomorrow=True, minutes=0, yes=True):
    return MockLLM().script(json.dumps({"agreed": yes, "thing": thing, "clock": clock, "tomorrow": tomorrow, "minutes": minutes}))


def order(w, c, judge, asked="Can you do me a loaf for the morning?", reply="I'll have it ready."):
    return asyncio.run(orders.take(w, c, "dora", asked, reply, judge))


def test_an_order_is_written_down_and_exists_when_it_is_due(town, tmp_path):
    w, c = town
    saved = tmp_path / "s.world"
    assert "a loaf" not in " ".join(order(w, c, agreed("a loaf of bread")))
    assert "NOT ready" in " ".join(actions.stands(w, "dora"))
    assert orders.ripen(w, c) == []
    actions.wait(w, c, 14 * 60)
    assert orders.ripen(w, c) == ["Dora Kettering sets out your loaf of bread."]
    assert "Say it is ready" in " ".join(actions.stands(w, "dora"))
    loaf = next(i for i in actions.observe(w, c).items if i.name == "loaf of bread")
    actions.take(w, c, loaf.name)
    assert "collected" in " ".join(actions.stands(w, "dora"))
    assert World.load(saved).state.orders == w.state.orders


def test_talking_of_it_again_does_not_order_it_again(town):
    w, c = town
    order(w, c, agreed("a loaf"))
    assert order(w, c, agreed("a loaf")) == [] and len(w.state.orders) == 1


def test_a_refusal_orders_nothing_and_nor_does_a_thing_the_town_already_has(town):
    w, c = town
    assert order(w, c, agreed("", yes=False), reply="I will not.") == []
    assert order(w, c, agreed("another parcel")) == []
    assert not w.state.orders


def test_a_promise_in_talk_comes_through_as_an_order(town):
    w, c = town
    judge = MockLLM().script(json.dumps({"steps": []}),
                             json.dumps({"agreed": True, "thing": "a loaf", "clock": "", "tomorrow": False, "minutes": 30}))
    got = asyncio.run(tasks.promised(w, c, "dora", "I'll do you a loaf.", judge, "A loaf please"))
    assert got and w.state.orders[0]["due"] == w.state.minute + 30
