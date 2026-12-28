"""Runs agents in the background, one at a time, and remembers the last few runs.

Files and results only live in memory. A restart clears them.
"""

import secrets
import threading
from collections import OrderedDict
from collections.abc import Callable

from agents.engine import Agent, Chat, ModelProblem, run

KEEP = 20


class Run:
    def __init__(self, agent: Agent, files: list[str], question: str):
        self.id = secrets.token_urlsafe(9)
        self.agent, self.files, self.question = agent, files, question
        self.events: list[dict] = []
        self.finished = False


class Runs:
    def __init__(self, chat: Chat):
        self._chat = chat
        self._runs: OrderedDict[str, Run] = OrderedDict()
        self._lock = threading.Lock()  # protects the list of runs
        self._model = threading.Lock()  # one agent at a time, because the model fits in memory once

    def get(self, run_id: str) -> Run | None:
        with self._lock:
            return self._runs.get(run_id)

    def busy(self) -> bool:
        with self._lock:
            return sum(not r.finished for r in self._runs.values()) >= 3

    def start(self, agent: Agent, documents: dict[str, str], question: str) -> Run:
        item = Run(agent, list(documents), question)
        with self._lock:
            self._runs[item.id] = item
            for old in [i for i, r in self._runs.items() if r.finished][: max(0, len(self._runs) - KEEP)]:
                del self._runs[old]
        threading.Thread(target=self._work, args=(item, documents), daemon=True).start()
        return item

    def _work(self, item: Run, documents: dict[str, str]) -> None:
        try:
            with self._model:
                for event in run(item.agent, documents, item.question, self._chat):
                    item.events.append(event)
        except ModelProblem as problem:
            item.events.append({"type": "error", "text": str(problem)})
        except Exception:
            item.events.append({"type": "error", "text": "Something went wrong in the app. The details are in its log."})
            raise
        finally:
            item.finished = True
