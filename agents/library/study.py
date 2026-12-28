"""Makes practice questions from your own notes."""

from agents.engine import Agent, Session
from agents.library.reading import reading_tools


def start(documents: dict[str, str]) -> Session:
    return Session(tools=list(reading_tools(documents)), sources=documents)


AGENT = Agent(
    slug="study",
    name="Study agent",
    job="Makes practice questions from your own notes",
    give="Your notes as text or Markdown",
    get="Questions with answers, and the sentence in your notes that proves each answer",
    instructions="""You are a tutor who makes practice questions from the notes of a student.
Read all the notes before you write questions. Ask about the ideas that matter, not about details such as dates or file names.
Use only what the notes say, also when you know more. Mix questions about what something is, how it works, and how two things differ.""",
    start=start,
    task="Make 6 practice questions about these notes.",
    task_label="What do you want to practise?",
    finding_title="title: the question, ending with a question mark",
    finding_text="explanation: the correct answer in one or two sentences, using only the notes",
    result_word="Questions",
    needs_findings=True,
)
