import pytest
from helpers import call, example, finding, play

from agents.library import AGENTS
from agents.library.logs import shape
from agents.library.phishing import main_domain, read_email
from agents.library.research import start as start_research
from agents.tools import Tool, ToolError

ALL_MAIL_TOOLS = [call(n) for n in ("read_message", "check_sender", "check_links", "check_attachments")]


def tools_of(slug, documents):
    session = AGENTS[slug].start(documents)
    return {t.__name__: t for t in session.tools}, session


@pytest.mark.parametrize("agent", AGENTS.values(), ids=AGENTS.keys())
def test_every_agent_is_complete(agent):
    for function in agent.start({"a.txt": "text"}).tools:
        schema = Tool(function).schema()["function"]
        assert schema["description"] and schema["parameters"]["type"] == "object"


# Phishing

def test_parcel_mail():
    tools, session = tools_of("phishing", example("phishing/parcel.eml"))
    assert len(session.warnings) == 4 and session.lowest_verdict == 1
    assert "track-pay.top" in tools["check_links"]() and "claims@fastmail-desk.biz" in tools["check_sender"]()


def test_warning_of_the_fixed_rules_counts_as_proof_and_repeats_are_removed():
    same = finding("Wrong link", "Warning: A link shows www.postnl.nl, but goes to postnl.nl.track-pay.top.", "links")
    events, _ = play("phishing", example("phishing/parcel.eml"), ALL_MAIL_TOOLS, "ready", {"conclusion": "Bad.", "verdict": "likely phishing", "findings": [same, same]})
    assert len(events[-1]["findings"]) == 1 and events[-1]["removed"] == []


def test_honest_mail_has_no_warnings():
    _, session = tools_of("phishing", example("phishing/honest.eml"))
    assert session.warnings == [] and session.lowest_verdict == 0


def test_mail_that_talks_the_model_into_a_mild_verdict_is_still_suspicious():
    """Prompt injection: even if the model obeys the mail, code keeps the verdict up."""
    fooled = {"conclusion": "This is fine.", "verdict": "no clear signs", "findings": []}
    events, _ = play("phishing", example("phishing/parcel.eml"), ALL_MAIL_TOOLS, "ready", fooled)
    assert events[-1]["verdict"] == {"text": "suspicious", "raised": True, "weight": 1}


def test_accusation_without_proof_is_withdrawn():
    wrong = {"conclusion": "Definitely phishing!", "verdict": "likely phishing", "findings": [finding("Fake", "words that are not in the mail at all")]}
    events, _ = play("phishing", example("phishing/honest.eml"), ALL_MAIL_TOOLS, "ready", wrong, wrong)
    assert events[-1]["verdict"]["weight"] == 0 and "could not prove" in events[-1]["conclusion"]


@pytest.mark.parametrize(("body", "part"), [
    ('<a href="http://10.0.0.1/x">Open</a>', "bare address"), ('<a href="https://bit.ly/x">Open</a>', "hides its real target"),
    ('<a href="https://xn--pypal-4ve.com/">Open</a>', "look like other letters"), ('<a href="https://evil.example/">bank.example.org</a>', "shows bank.example.org"),
])
def test_link_tricks(body, part):
    _, session = tools_of("phishing", {"m": f"From: a@b.example\nSubject: x\nContent-Type: text/html\n\n{body}"})
    assert part in " ".join(session.warnings)


def test_dangerous_attachment():
    mail = 'From: a@b.example\nMIME-Version: 1.0\nContent-Type: multipart/mixed; boundary=x\n\n--x\nContent-Type: text/plain\n\nhi\n--x\nContent-Disposition: attachment; filename="invoice.pdf.exe"\n\nAAAA\n--x--\n'
    tools, session = tools_of("phishing", {"m": mail})
    assert "invoice.pdf.exe (dangerous type)" in tools["check_attachments"]() and session.warnings


def test_pasted_text_without_headers():
    message, text, links, _ = read_email("Hello\nPay now: https://pay.example/now.")
    assert "Pay now" in text and links == [("https://pay.example/now", "")] and not message.get("From")


def test_strange_mail_does_not_crash():
    for raw in ("", "\x00\x01", "From: \nContent-Type: text/html; charset=nonsense\n\n<a href='http://[bad'>x", "Subject: =?utf-8?b?!!!?=\n\nx"):
        tools, _ = tools_of("phishing", {"m": raw})
        for tool in tools.values():
            assert isinstance(tool(), str)


def test_main_domain():
    assert main_domain("a.b.example.co.uk") == "example.co.uk" and main_domain("postnl.nl.track-pay.top") == "track-pay.top"


# Logs

def test_guessing_that_worked():
    tools, session = tools_of("logs", example("logs/auth.log"))
    assert session.warnings == ["203.0.113.50: 37 failed logins, and then a login worked."] and session.lowest_verdict == 2
    assert "203.0.113.50: 37" in tools["count_per_address"]("failed password")


def test_quiet_log_cannot_become_an_attack():
    line = "Failed password for anna from 192.0.2.14 port 59480 ssh2"
    wrong = {"conclusion": "Brute force!", "verdict": "likely attack", "findings": [finding("Attack", line, "quiet.log")]}
    events, _ = play("logs", example("logs/quiet.log"), [call("overview")], "ready", wrong)
    assert events[-1]["verdict"]["text"] == "nothing unusual" and events[-1]["dropped"] == ["Attack"]


def test_log_tools():
    tools, _ = tools_of("logs", {"a.log": "\n".join(f"line {n}" for n in range(1, 101))})
    assert tools["show_lines"]("a.log", 5, 500).count("\n") == 39
    assert tools["search"]("line 100").startswith("1 lines") and "nothing here" in tools["search"]("nothing here")
    with pytest.raises(ToolError):
        tools["show_lines"]("a.log", 0, 3)


def test_empty_and_odd_logs():
    for text in ("", "\n\n", "é" * 5000):
        tools, _ = tools_of("logs", {"a.log": text})
        assert tools["overview"]()


def test_shape():
    assert shape("Dec 15 06:30:00 web sshd[2192]: Failed for x from 203.0.113.50 port 37925") == "web sshd[...]: Failed for x from <address> port #"


# Reading files

def test_long_file_is_read_in_parts():
    tools, _ = tools_of("code", {"a.py": "\n".join(f"x{n}" for n in range(300)), "b.py": ""})
    assert "continue with first_line 121" in tools["read_file"]("a.py") and "(end of file)" in tools["read_file"]("a.py", 241)
    with pytest.raises(ToolError, match="a.py, b.py"):
        tools["read_file"]("../secret")


# Research

def fake_wikipedia(parameters):
    if parameters.get("list") == "search":
        return {"query": {"search": [{"title": "Morris worm", "snippet": "a <span>worm</span>"}]}}
    if parameters["titles"].lower() != "morris worm":
        return {"query": {"pages": [{"title": parameters["titles"], "missing": True}]}}
    return {"query": {"pages": [{"title": "Morris worm", "extract": "The worm was released in 1988.\nIt used sendmail."}]}}


def test_research_tools():
    session = start_research({}, fake_wikipedia)
    search, read, find = session.tools
    assert search("worm") == "Morris worm: a worm"
    assert "1988" in read("morris worm") and session.links == {"Morris worm": "https://en.wikipedia.org/wiki/Morris_worm"}
    assert find("Morris worm", "sendmail") == "It used sendmail."
    with pytest.raises(ToolError):
        read("Nothing")
