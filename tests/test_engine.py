import pytest
from helpers import FakeModel, call, example, finding, play

from agents.engine import MAX_STEPS, ModelProblem, run
from agents.library import AGENTS
from agents.tools import MAX_RESULT, Tool, ToolError

NOTES = {"notes.md": "TCP makes a connection first.\nUDP does not check if packets arrive."}
READ = [call("read_file", file="notes.md")]
GOOD = {"conclusion": "Fine.", "findings": [finding("What does TCP do first?", "TCP makes a connection first.", "notes.md")]}


def test_normal_run():
    events, model = play("study", NOTES, READ, "ready", GOOD)
    assert [e["type"] for e in events] == ["step", "writing", "result"]
    assert events[-1]["findings"][0]["line"] == 1
    assert model.asked[1][-1]["role"] == "tool"


def test_invented_quote_gets_one_chance_and_is_then_removed():
    bad = {"conclusion": "Fine.", "findings": [*GOOD["findings"], finding("Made up", "ICMP is a very fast protocol.")]}
    events, model = play("study", NOTES, READ, "ready", bad, bad)
    assert events[-1]["removed"][0]["title"] == "Made up" and len(events[-1]["findings"]) == 1
    assert "Made up" in model.asked[-1][-1]["content"]


def test_corrected_answer_is_used():
    bad = {"conclusion": "Fine.", "findings": [finding("Q", "ICMP is a very fast protocol.")]}
    events, _ = play("study", NOTES, READ, "ready", bad, GOOD)
    assert events[-1]["removed"] == [] and len(events[-1]["findings"]) == 1


def test_worse_second_answer_is_not_used():
    bad = {"conclusion": "Fine.", "findings": [*GOOD["findings"], finding("Made up", "ICMP is a very fast protocol.")]}
    events, _ = play("study", NOTES, READ, "ready", bad, {"conclusion": "x", "findings": []})
    assert len(events[-1]["findings"]) == 1


def test_no_proof_means_no_answer():
    with pytest.raises(ModelProblem, match="prove"):
        play("study", NOTES, READ, "ready", {"conclusion": "x", "findings": []})


def test_model_that_never_looks_is_not_trusted():
    with pytest.raises(ModelProblem, match="did not look"):
        play("study", NOTES, "I already know the answer.")


def test_wrong_calls_are_explained_to_the_model():
    calls = [call("delete_file", file="x"), call("read_file"), call("read_file", file="notes.md", first_line="abc"), call("search", text="tcp", extra=1)]
    events, model = play("study", NOTES, calls, READ, READ, "ready", GOOD)
    steps = [e for e in events if e["type"] == "step"]
    assert [s["worked"] for s in steps] == [False, False, False, False, True, False]
    assert "There is no tool named delete_file" in steps[0]["result"] and "already did" in steps[5]["result"]


def test_steps_are_limited():
    model = FakeModel(*[[call("search", text=f"word {n}")] for n in range(MAX_STEPS)], GOOD)
    events = list(run(AGENTS["study"], NOTES, "", model))
    assert sum(e["type"] == "step" for e in events) == MAX_STEPS


@pytest.mark.parametrize("answer", ["not json", {"findings": []}, {"conclusion": "x", "findings": [{"title": "x"}]}, [1]])
def test_unusable_result(answer):
    answer = answer if not isinstance(answer, list) else "[1]"
    with pytest.raises(ModelProblem, match="right form"):
        play("study", NOTES, READ, "ready", answer)


def test_long_tool_result_is_cut():
    def big() -> str:
        """Big."""
        return "x" * (MAX_RESULT * 2)

    assert len(Tool(big).call({})) < MAX_RESULT + 100
    with pytest.raises(ToolError):
        Tool(big).call("not json")


def test_second_opinion_drops_a_claim_and_rewrites_the_conclusion():
    code = example("code/shop.py")
    result = {"conclusion": "Two terrible mistakes!", "findings": [
        finding("SQL injection", 'execute(f"SELECT name FROM products WHERE name LIKE', "shop.py", level="high"),
        finding("Bad product query", '"SELECT name, price FROM products WHERE id = ?"', "shop.py", level="high"),
    ]}
    events, _ = play("code", code, [call("read_file", file="shop.py")], "ready", result, review=lambda q: "Bad product" not in q)
    assert events[-1]["dropped"] == ["Bad product query"]
    assert events[-1]["conclusion"] == "1 found: SQL injection."


def test_key_from_settings_is_never_a_mistake():
    result = {"conclusion": "x", "findings": [finding("Key in environment", 'API_KEY = os.environ["SHOP_API_KEY"]', "clean.py", level="low")]}
    events, _ = play("code", example("code/clean.py"), [call("read_file", file="clean.py")], "ready", result)
    assert events[-1]["findings"] == [] and events[-1]["conclusion"].startswith("Nothing found")
