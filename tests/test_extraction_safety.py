import pytest

from app.llm.constraint_extractor import credit_range_from_text


@pytest.mark.parametrize("text, expected", [
    ("Between 6 and 12 credits, no Fridays.", (6, 12)),
    ("between 12 & 15 credits", (12, 15)),
    ("Fall 2026, 12 to 15 credits.", (12, 15)),
    ("12-16 credits please", (12, 16)),
    ("12–16 credits please", (12, 16)),
    ("exactly 15 credits", (15, 15)),
    ("I need CSCI 23500 next fall.", None),
    ("I completed CSCI 135 and 150.", None),
])
def test_credit_range_from_text(text, expected):
    assert credit_range_from_text(text) == expected


def test_fills_credits_the_model_missed(monkeypatch):
    from app.llm import constraint_extractor as ce
    from app.schemas import InterpretedRequest

    def fake_interpret(prompt):
        return InterpretedRequest(term=None, required=["CSCI 26000"], optional=[], completed=[],
                                  academic_interests=[], min_credits=None, max_credits=None)

    monkeypatch.setattr(ce, "interpret_request", fake_interpret)
    result = ce.extract_constraints("For Fall 2026 I need CSCI 26000. Between 6 and 12 credits, no Fridays.")
    assert (result.min_credits, result.max_credits) == (6, 12)


# --- Invented time and day preferences ---------------------------------------

from app.llm.constraint_extractor import mentions_time, named_days

ADA_PROMPT = ("For Fall 2026, I've completed CSCI 135, CSCI 150, CSCI 160, MATH 150 and CSCI 235. "
              "I need CSCI 260 and I want courses related to artificial intelligence. "
              "Between 6 and 12 credits, no Fridays.")


@pytest.mark.parametrize("text, expected", [
    (ADA_PROMPT, False),
    ("Fall 2026, 12 to 15 credits. I need CSCI 23500.", False),
    ("I'd like to graduate by 2027.", False),
    ("No classes before 10 AM", True),
    ("done by 3pm please", True),
    ("nothing after 18:00", True),
    ("mornings only", True),
    ("I work until 5, so evenings are best", True),
])
def test_mentions_time(text, expected):
    assert mentions_time(text) is expected


def test_named_days():
    assert named_days("No Fridays, and avoid Tues or Thursdays.") == {"Fri", "Tue", "Thu"}
    assert named_days(ADA_PROMPT) == {"Fri"}
    assert named_days("I need CSCI 23500.") == set()


def fake_interpret_with(prefs):
    from app.schemas import InterpretedRequest

    def fake(prompt):
        return InterpretedRequest(term=None, required=["CSCI 26000"], optional=[], completed=["CSCI 13500"],
                                  academic_interests=[], min_credits=6, max_credits=12, prefs=prefs)
    return fake


def test_drops_a_start_time_the_student_never_gave(monkeypatch):
    """Regression: qwen3:4b copied 'earliest_start: 10:00' from the prompt's example."""
    from app.llm import constraint_extractor as ce
    monkeypatch.setattr(ce, "interpret_request", fake_interpret_with({"earliest_start": "10:00", "latest_end": None, "avoid_days": ["Fri", "Mon"]}))
    result = ce.extract_constraints(ADA_PROMPT.replace(" and I want courses related to artificial intelligence", ""))
    assert result.prefs.earliest_start is None and result.prefs.latest_end is None
    assert result.prefs.avoid_days == ["Fri"]  # Mon was never mentioned


def test_keeps_times_the_student_did_give(monkeypatch):
    from app.llm import constraint_extractor as ce
    monkeypatch.setattr(ce, "interpret_request", fake_interpret_with({"earliest_start": "10:00", "latest_end": None, "avoid_days": ["Fri"]}))
    result = ce.extract_constraints("Fall 2026, 6 to 12 credits. I need CSCI 26000. No Fridays or classes before 10 AM.")
    assert result.prefs.earliest_start == "10:00" and result.prefs.avoid_days == ["Fri"]
