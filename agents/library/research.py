"""Answers a question with Wikipedia, and shows the sentences it used."""

import re
from collections.abc import Callable
from urllib.parse import quote

from agents.engine import Agent, Session
from agents.tools import ToolError

API = "https://en.wikipedia.org/w/api.php"
PART = 5000


def ask_wikipedia(parameters: dict) -> dict:
    import httpx  # only this agent needs the internet

    headers = {"User-Agent": "ai-agents/1.0 (https://github.com/A1ns2/ai-agents)"}
    try:
        response = httpx.get(API, params=parameters | {"format": "json", "formatversion": 2}, headers=headers, timeout=15)
        response.raise_for_status()
        return response.json()
    except (httpx.HTTPError, ValueError):
        raise ToolError("Wikipedia did not answer.") from None


def start(documents: dict[str, str], ask: Callable[[dict], dict] | None = None) -> Session:
    ask = ask or ask_wikipedia
    session = Session(tools=[], sources={})

    def article(title: str) -> tuple[str, str]:
        for known, text in session.sources.items():
            if known.lower() == title.strip().lower():
                return known, text
        pages = ask({"action": "query", "prop": "extracts", "explaintext": 1, "redirects": 1, "titles": title}).get("query", {}).get("pages", [])
        if not pages or not pages[0].get("extract"):
            raise ToolError(f"There is no article named {title}. Search first, and copy the title.")
        name, text = pages[0]["title"], pages[0]["extract"]
        session.sources[name] = text
        session.links[name] = "https://en.wikipedia.org/wiki/" + quote(name.replace(" ", "_"))
        return name, text

    def search_wikipedia(words: str) -> str:
        """Searches Wikipedia with a few words and returns the titles of articles."""
        hits = ask({"action": "query", "list": "search", "srsearch": words, "srlimit": 6}).get("query", {}).get("search", [])
        return "\n".join(f"{hit['title']}: {re.sub(r'<[^>]+>', '', hit.get('snippet', ''))}" for hit in hits) or "Nothing found. Try other words."

    def read_article(title: str) -> str:
        """Reads the start of an article. Use the exact title from a search."""
        name, text = article(title)
        return f"{name}\n{text[:PART]}" + ("\n(The article is longer. Use find_in_article for details.)" if len(text) > PART else "")

    def find_in_article(title: str, word: str) -> str:
        """Finds the paragraphs of an article that contain a word."""
        name, text = article(title)
        found = [p for p in text.split("\n") if word.lower() in p.lower()]
        return "\n\n".join(p[:900] for p in found[:5]) or f"{name} does not contain {word}."

    session.tools = [search_wikipedia, read_article, find_in_article]
    return session


AGENT = Agent(
    slug="research",
    name="Research agent",
    job="Answers a question with Wikipedia and shows its sources",
    give="A question",
    get="A short answer, with the sentences and articles it comes from",
    instructions="""You answer questions with Wikipedia.
Search first, then read the best article. Read a second article when the first does not answer everything.
Answer only with what the articles say, even if you remember something else. If they do not answer the question, say that plainly.""",
    start=start,
    task="",
    task_label="Your question",
    finding_title="title: one fact that is part of the answer",
    finding_text="explanation: how this fact answers the question, in one sentence",
    files=False,
    result_word="Facts",
    needs_findings=True,
)
