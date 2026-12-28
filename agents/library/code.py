"""Looks for security mistakes in source code. It reads the code and never runs it."""

import re

from agents.engine import Agent, Session
from agents.library.reading import reading_tools


# A name that gets its value from the settings of the computer. That is the right way to store a key.
FROM_SETTINGS = re.compile(r"^(?:const |let |var )?\w+\s*[:=][^=].*(os\.environ|os\.getenv|process\.env)", re.IGNORECASE)


def start(documents: dict[str, str]) -> Session:
    return Session(tools=list(reading_tools(documents)), sources=documents, harmless=lambda line: bool(FROM_SETTINGS.search(line)))


AGENT = Agent(
    slug="code",
    name="Code agent",
    job="Looks for security mistakes in your code",
    give="One or more source files",
    get="Mistakes with the exact line, and how to repair them",
    instructions="""You review source code for security mistakes.
Read every file completely. Look for: user input that ends up in a database query, a command, a file path or a web page; passwords and keys written in the code; missing login or permission checks; weak encryption or password storage; reading data in an unsafe format.
Follow the input from where it enters to where it is used. If the code handles it safely, for example with query parameters or a fixed list, it is not a mistake, so do not report it.
Report only real mistakes you can point to. Never list things that are done well. It is fine to find nothing. Do not report style, missing comments or missing tests.""",
    start=start,
    task="Find the security mistakes in this code.",
    task_label="Anything special to look for?",
    levels=("high", "medium", "low"),
    finding_title="title: the mistake in a few words",
    finding_text="explanation: what an attacker could do, and how to repair it, in two short sentences",
    result_word="Mistakes",
    second_opinion="""You check a claim about a security mistake in source code. Many claims are wrong.
comes_from: where the value in this line comes from, in one sentence.
protection: copy every line of code that checks, limits or cleans this value before it is used, and say what it stops. Write "none" if there is no such line.
real: false if the value comes from a fixed list, a query parameter (?), an environment variable or a safe function, if the protection stops this attack, or if the claim is about something that is done well, about missing validation of settings, or about a crash. Otherwise true.
A password or key that is written in the code as text is real. MD5 or SHA-1 for passwords is real.""",
    check_numbers=False,
)
