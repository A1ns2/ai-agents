"""Investigates log files. Code does the counting, because models are bad at it."""

import re
from collections import Counter

from agents.engine import Agent, Session
from agents.evidence import ADDRESS
from agents.library.reading import LINE_LENGTH, numbered, pick, reading_tools
from agents.tools import ToolError


FAILED = re.compile(r"failed password|authentication failure|login failed|failed login|invalid password", re.IGNORECASE)
ACCEPTED = re.compile(r"accepted (password|publickey)|login successful|successful login|logged in", re.IGNORECASE)
MANY = 5  # fewer failures than this from one address are normal typing mistakes


def logins_per_address(lines: list[str]) -> dict[str, dict]:
    people: dict[str, dict] = {}
    for line in lines:
        address = re.search(ADDRESS, line)
        kind = "failed" if FAILED.search(line) else "worked" if ACCEPTED.search(line) else ""
        if not address or not kind:
            continue
        person = people.setdefault(address[0], {"failed": 0, "worked": 0, "names": set(), "after": False})
        person[kind] += 1
        if name := re.search(r"\bfor (?:invalid user )?(\S+) from", line):
            person["names"].add(name[1])
        if kind == "worked" and person["failed"] >= MANY:
            person["after"] = True
    return people


def login_summary(people: dict[str, dict]) -> str:
    """Per address: how many logins failed and worked, in how many names, and what that means."""
    out = []
    for address, p in sorted(people.items(), key=lambda item: -item[1]["failed"])[:12]:
        if p["after"]:
            meaning = "Password guessing that probably SUCCEEDED: a login worked after many failures."
        elif p["failed"] >= MANY:
            meaning = "Password guessing."
        else:
            meaning = "Normal number of mistakes."
        out.append(f"{address}: {p['failed']} failed, {p['worked']} worked, {len(p['names'])} different user names. {meaning}")
    return "\n".join(out)


def shape(line: str) -> str:
    """The line without the parts that change, so lines of the same kind can be counted together."""
    line = re.sub(r"^\w{3}\s+\d+ [\d:]+ |^\[?\d{4}-\d\d-\d\d[T ][\d:.,+Z-]+\]? ?", "", line)
    line = re.sub(ADDRESS, "<address>", line)
    line = re.sub(r"\[[^\]]*\d[^\]]*\]", "[...]", line)
    return re.sub(r"\b\d+\b", "#", line)[:160]


def start(documents: dict[str, str]) -> Session:
    _, _, search = reading_tools(documents, hits=12)
    lines = [(name, line) for name, text in documents.items() for line in text.splitlines() if line.strip()]

    people = logins_per_address([line for _, line in lines])
    kinds = Counter(shape(line) for _, line in lines).most_common()
    kinds_text = "\n".join(f"{count} times: {kind}" for kind, count in kinds[:10])

    def overview() -> str:
        """Shows how big the files are, the first and last line, the most common kinds of lines and the rare ones, and the busiest addresses. Start with this."""
        parts = ["Logins per address, judged by fixed rules:\n" + login_summary(people)] if people else []
        for name, text in documents.items():
            own = [line for line in text.splitlines() if line.strip()]
            parts.append(f"{name}: {len(own)} lines\nfirst: {own[0][:LINE_LENGTH]}\nlast: {own[-1][:LINE_LENGTH]}" if own else f"{name}: empty")
        parts.append("Most common kinds of lines:\n" + kinds_text)
        if len(kinds) > 10:
            parts.append("Rarest kinds of lines:\n" + "\n".join(f"{count} times: {kind}" for kind, count in kinds[10:][-10:]))
        busy = Counter(address for _, line in lines for address in set(re.findall(ADDRESS, line))).most_common(8)
        parts.append("Lines per address:\n" + "\n".join(f"{address}: {count}" for address, count in busy))
        return "\n\n".join(parts)

    def count_per_address(text: str) -> str:
        """Counts, for the lines that contain this text, how often each address appears."""
        found = [line for _, line in lines if text.lower() in line.lower()]
        counts = Counter(address for line in found for address in set(re.findall(ADDRESS, line))).most_common(15)
        return f"{len(found)} lines contain {text!r}.\n" + "\n".join(f"{address}: {count}" for address, count in counts)

    def show_lines(file: str, first_line: int, last_line: int) -> str:
        """Shows the lines around something you found, at most 40 at once."""
        own = pick(documents, file).splitlines()
        if not 1 <= first_line <= last_line or first_line > len(own):
            raise ToolError(f"Choose lines between 1 and {len(own)}.")
        return numbered(own[first_line - 1:min(last_line, first_line + 39)], first_line)

    def harmless(line: str) -> bool:
        """A few typing mistakes from an address that is otherwise normal."""
        address = re.search(ADDRESS, line)
        person = people.get(address[0]) if address else None
        return bool(person and person["failed"] < MANY and FAILED.search(line) and len(line) < 200)

    summary = "\n".join(part for part in (login_summary(people), kinds_text) if part)
    warnings = [f"{address}: {p['failed']} failed logins, and then a login worked." for address, p in people.items() if p["after"]]
    warnings += [f"{address}: {p['failed']} failed logins." for address, p in people.items() if p["failed"] >= MANY and not p["after"]]
    lowest = 2 if any(p["after"] for p in people.values()) else 1 if warnings else 0
    return Session(tools=[overview, search, count_per_address, show_lines], sources=documents | {"counts": summary},
                   warnings=warnings, lowest_verdict=lowest, harmless=harmless)


AGENT = Agent(
    slug="logs",
    name="Log agent",
    job="Investigates log files and tells you what happened",
    give="Log files, such as auth.log or the log of a web server",
    get="What happened, how serious it is, and the log lines that prove it",
    instructions="""You investigate log files, like an analyst in a security team.
Start with the overview. Then look deeper at what stands out: many failures from one address, requests for strange pages, a success after many failures, new users, changed rights, stopped services.
Always check whether an attack worked: search for a success from the same address, and look at the lines after it.
Take numbers only from the tools and never count yourself. A few failed logins from an address that normally logs in are typing mistakes, not an attack. If the overview calls the number of mistakes normal, believe it.
If nothing stands out, the verdict is "nothing unusual", findings is empty, and the conclusion says that the use looks normal.
If there are several problems, report all of them, the most serious one first.""",
    start=start,
    task="What happened in these logs, and is there a sign of an attack?",
    task_label="What do you want to know?",
    verdicts=("nothing unusual", "worth checking", "likely attack"),
    finding_title="title: what happened, with the address or user",
)
