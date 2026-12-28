import time

import pytest
from fastapi.testclient import TestClient
from helpers import FakeModel, call, finding

from agents import web
from agents.engine import ModelProblem
from agents.runs import Runs

HOME = "http://localhost:8100"


@pytest.fixture
def client():
    return TestClient(web.app, base_url=HOME, headers={"Origin": HOME})


def use(*answers):
    web.app.state.runs = Runs(FakeModel(*answers))


def wait(client, address):
    for _ in range(100):
        data = client.get(f"{address}/events").json()
        if data["finished"]:
            return data["events"]
        time.sleep(0.02)
    raise AssertionError("not finished")


def test_pages(client):
    assert client.get("/health").json() == {"status": "ok"}
    page = client.get("/")
    assert page.text.count('href="/agent/') == 5
    assert "script-src 'self'" in page.headers["content-security-policy"]
    for slug in ("phishing", "logs", "code", "study", "research"):
        assert client.get(f"/agent/{slug}").status_code == 200
    assert client.get("/agent/nothing").status_code == client.get("/run/nothing").status_code == client.get("/run/x/events").status_code == 404


def test_browser_may_tell_the_app_where_a_form_came_from(client):
    """With "no-referrer" a browser sends "Origin: null", and nobody could start an agent."""
    assert client.get("/agent/study").headers["referrer-policy"] == "same-origin"


def test_complete_run(client):
    use([call("read_file", file="networks.md")], "ready", {"conclusion": "x", "findings": [finding("What is a port?", "A port is a number that tells the computer")]})
    answer = client.post("/agent/study", data={"example": "networks.md"}, follow_redirects=False)
    assert answer.status_code == 303
    events = wait(client, answer.headers["location"])
    assert events[-1]["type"] == "result" and events[-1]["findings"][0]["line"] == 9
    assert client.get(answer.headers["location"] + "/events?after=1").json()["events"][0]["type"] == "writing"


def test_uploaded_names_are_cleaned(client):
    use([call("list_files")], "ready", {"conclusion": "x", "findings": [finding("Q", "hello world")]})
    files = [("files", ("../../<b>evil.md", b"hello world")), ("files", ("C:\\x\\<b>evil.md", b"again"))]
    answer = client.post("/agent/study", files=files, follow_redirects=False)
    assert wait(client, answer.headers["location"])[0]["result"] == "_b_evil.md: 1 lines\n__b_evil.md: 1 lines"


@pytest.mark.parametrize(("slug", "options", "message"), [
    ("study", {}, "Paste a text"), ("study", {"data": {"text": "  "}}, "Paste a text"), ("research", {}, "Type a question"),
    ("study", {"data": {"example": "../../requirements.txt"}}, "does not exist"), ("study", {"files": {"files": ("a.pdf", b"%PDF\0")}}, "not a text file"),
    ("study", {"files": {"files": ("a.txt", b"x" * 1_000_002)}}, "too big"), ("study", {"files": [("files", (f"{n}", b"x")) for n in range(13)]}, "at most 12"),
    ("study", {"data": {"text": "x", "question": "x" * 501}}, "under 500"),
])
def test_wrong_input_is_explained(client, slug, options, message):
    answer = client.post(f"/agent/{slug}", **options)
    assert answer.status_code == 400 and message in answer.text


def test_question_is_escaped(client):
    answer = client.post("/agent/study", data={"question": '"><script>alert(1)</script>'})
    assert "<script>alert" not in answer.text


def test_other_websites_cannot_start_an_agent(client):
    for headers in ({"Origin": "https://evil.example"}, {"Origin": "null"}, {"Origin": ""}):
        assert client.post("/agent/study", data={"text": "x"}, headers=headers).status_code == 403
    assert TestClient(web.app, base_url="http://evil.example").get("/").status_code == 400


def test_problem_with_the_model_is_shown(client):
    def broken(*args, **kwargs):
        raise ModelProblem("Ollama does not answer.")

    web.app.state.runs = Runs(broken)
    answer = client.post("/agent/study", data={"text": "x"}, follow_redirects=False)
    assert wait(client, answer.headers["location"]) == [{"type": "error", "text": "Ollama does not answer."}]


def test_waiting_line_is_limited(client):
    def slow(*args, **kwargs):
        time.sleep(0.6)
        raise ModelProblem("done")

    web.app.state.runs = Runs(slow)
    codes = [client.post("/agent/study", data={"text": "x"}, follow_redirects=False).status_code for _ in range(4)]
    assert codes == [303, 303, 303, 400]
