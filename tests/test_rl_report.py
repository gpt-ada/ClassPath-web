from app.rl_adapter import useful_masked_reasons


def test_padding_slots_are_removed_from_the_report():
    masked = {
        0: ("episode has terminated", "CSCI 23500 prerequisites: missing MATH 15000"),
        1: ("padded candidate slot",),
        2047: ("padded candidate slot",),
        2048: ("episode has ended",),
    }
    assert useful_masked_reasons(masked) == {
        "0": ["episode has terminated", "CSCI 23500 prerequisites: missing MATH 15000"],
        "2048": ["episode has ended"],
    }


def test_missing_reasons_become_empty():
    assert useful_masked_reasons(None) == {}
