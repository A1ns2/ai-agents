"""Tools for reading text files, shared by several agents."""

from agents.tools import ToolError

LINE_LENGTH = 300


def pick(documents: dict[str, str], file: str) -> str:
    """The text of a file. If there is only one file, its name does not matter."""
    if file in documents:
        return documents[file]
    if len(documents) == 1:
        return next(iter(documents.values()))
    raise ToolError(f"There is no file named {file}. The files are: {', '.join(documents)}.")


def numbered(lines: list[str], first: int) -> str:
    return "\n".join(f"{number}: {line[:LINE_LENGTH]}" for number, line in enumerate(lines, first))


def reading_tools(documents: dict[str, str], page: int = 120, hits: int = 20):
    def list_files() -> str:
        """Lists the files and how many lines each one has."""
        return "\n".join(f"{name}: {len(text.splitlines())} lines" for name, text in documents.items())

    def read_file(file: str, first_line: int = 1) -> str:
        """Reads a part of a file, starting at first_line. Every line starts with its number."""
        lines = pick(documents, file).splitlines()
        if not 1 <= first_line <= max(1, len(lines)):
            raise ToolError(f"This file has {len(lines)} lines.")
        part = lines[first_line - 1:first_line - 1 + page]
        rest = len(lines) - (first_line - 1 + len(part))
        return numbered(part, first_line) + (f"\n({rest} more lines, continue with first_line {first_line + len(part)})" if rest else "\n(end of file)")

    def search(text: str) -> str:
        """Finds the lines that contain a text, in all files. Upper and lower case are the same."""
        if not text.strip():
            raise ToolError("Give a text to search for.")
        found = [(name, number, line) for name, whole in documents.items() for number, line in enumerate(whole.splitlines(), 1) if text.lower() in line.lower()]
        shown = "\n".join(f"{name}, line {number}: {line.strip()[:LINE_LENGTH]}" for name, number, line in found[:hits])
        return f"{len(found)} lines contain {text!r}." + (f"\n{shown}" if shown else "") + (f"\n(only the first {hits} are shown)" if len(found) > hits else "")

    return list_files, read_file, search
