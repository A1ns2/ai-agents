import json
from pathlib import Path

from agents.engine import run
from agents.library import AGENTS

EXAMPLES = Path(__file__).parent.parent / "examples"


def example(path: str) -> dict[str, str]:
    file = EXAMPLES / path
    return {file.name: file.read_text("utf-8")}


def call(name, **arguments):
    return {"function": {"name": name, "arguments": arguments}}


def finding(title="A finding", quote="", source="", explanation="Because.", **more):
    return {"title": title, "explanation": explanation, "source": source, "quote": quote} | more


class FakeModel:
    """Plays a fixed list of answers, and remembers what it was asked."""

    def __init__(self, *answers, review=lambda question: True):
        self.answers, self.asked, self.review = list(answers), [], review

    def __call__(self, messages, tools=None, form=None):
        self.asked.append([dict(m) for m in messages])
        if form and "comes_from" in form["properties"]:
            return {"content": json.dumps({"comes_from": "", "protection": "", "real": self.review(messages[-1]["content"])})}
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, list):
            return {"content": "", "tool_calls": answer}
        return {"content": answer if isinstance(answer, str) else json.dumps(answer)}


def play(slug, documents, *answers, question="", **options):
    model = FakeModel(*answers, **options)
    events = list(run(AGENTS[slug], documents, question, model))
    return events, model
