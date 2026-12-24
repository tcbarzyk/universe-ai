from pathlib import Path

from rpg import verbs


def test_amounts_named_in_a_line_are_read_as_sums():
    assert verbs._sums("give quill four pennies") == {4}
    assert verbs._sums("pay her 12 and be done") == {12}
    assert verbs._sums("pay for the oil") == set()
