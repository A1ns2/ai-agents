import pytest

from agents.evidence import find_quote, unknown_facts

TEXT = "first line\nThe  Admin said: “stop” – now\nlogin from 203.0.113.50 port 22 failed again today\nlast line"


@pytest.mark.parametrize(("quote", "line"), [
    ("first line", 1), ('the admin said: "stop" - now', 2), ("2: The Admin said", 2), ("Admin said: \"stop\"...", 2), ("line\nThe Admin", 1),
])
def test_quote_is_found(quote, line):
    assert find_quote(quote, {"a": TEXT}).line == line


@pytest.mark.parametrize("quote", ["", "  ", "line", "something else entirely", "login from 203.0.113.51 port 22 failed again today"])
def test_quote_is_refused(quote):
    assert find_quote(quote, {"a": TEXT}) is None


def test_small_copying_mistake_is_accepted_but_the_real_line_is_shown():
    place = find_quote("login from 203.0.113.50, port 22 failed again todat", {"a": TEXT})
    assert place.text == "login from 203.0.113.50 port 22 failed again today"


def test_preferred_source_comes_first():
    assert find_quote("same words", {"a": "same words", "b": "x\nsame words"}, "b").source == "b"


def test_long_paragraph_is_cut_to_the_sentence():
    text = "Filler sentence that says little. " * 15 + "The worm was released in 1988 from a laboratory computer. " + "More filler text follows here. " * 9
    assert find_quote("The worm was released in 1988", {"a": text}).text == "The worm was released in 1988 from a laboratory computer."


def test_unknown_facts():
    seen = "37 failures from 203.0.113.50 at 06:30:02, cost 1.95, 1,204 lines, see example.org"
    assert unknown_facts("37 failures from 203.0.113.50, 1.95 euro, 1204 lines, 3 users, example.org", seen) == []
    assert unknown_facts("38 failures from 203.0.113.5 and evil.top, CVE-2026-1234", seen) == ["38", "203.0.113.5", "evil.top", "CVE-2026-1234"]
    assert unknown_facts("Use SHA-256 with 600000 rounds", seen, numbers=False) == []
