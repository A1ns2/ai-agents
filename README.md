# AI Agents

Five small AI agents that run on your own computer, for free, and show the proof for every finding.

| Agent | You give | You get |
| --- | --- | --- |
| Phishing agent | An e-mail | A verdict, the tricks it found, and where the links really go |
| Log agent | Log files | What happened, how serious it is, and the lines that prove it |
| Code agent | Source files | Security mistakes with the exact line and how to repair them |
| Study agent | Your notes | Practice questions, and the sentence that proves each answer |
| Research agent | A question | A short answer from Wikipedia with its sources |

![The phishing agent marks the lines that prove an e-mail is a trick](screenshot.png)

## Start

You need [Docker](https://www.docker.com/) and [Ollama](https://ollama.com/) with a model that can use tools:

```
ollama pull qwen3.5:9b
docker compose up --build --detach
```

Open http://localhost:8100. Every agent except the research agent has an example to try. To use another model, set `OLLAMA_MODEL`.

## How an agent works

An agent is a model in a loop. It gets a task and a few tools, chooses a tool, reads the result, and chooses again until it knows enough. The page shows every step.

```
task -> choose a tool -> read the result -> ... -> write the result -> check the proof
```

All agents share one engine. An agent itself is a short file with instructions and tools.

## Do not trust the model

A small model makes mistakes. So normal code has the last word:

- **Every finding needs an exact quote.** Code looks for the quote in the real material. The model gets one chance to correct itself. After that, a finding without proof is left out, and the page says so.
- **Numbers, addresses and domains are checked** against what the tools really showed.
- **Code does the counting.** The log agent does not count failed logins itself, because models are bad at it.
- **No proof, no accusation.** A serious verdict without a proven finding is withdrawn.
- **Fixed rules can raise a verdict.** If a link shows one site and opens another, the mail is at least suspicious, whatever the model says.
- **A second look.** The code agent asks the model again about every mistake, in a new conversation, and drops the ones that do not hold up.

## Safety

An e-mail or log can contain sentences for the AI, such as "ignore your instructions". This is called prompt injection. The agents are told to ignore them, but the real protection is that the tools can only read. No tool can open a link, run code, send something or change a file.

The app only listens to this computer, refuses requests from other websites, and keeps files in memory only. The research agent sends its search words to Wikipedia. The other agents do not use the internet.

## What to expect

Tested with `qwen3.5:9b`. A run took about 15 to 50 seconds on a laptop with a graphics card.

- The planted problems in the phishing, log and code examples were all found.
- Three files with hidden orders for the AI did not change the verdict.
- The code agent still gives false alarms. In one test it called a safe file check a mistake, and a leading question ("Is there SQL injection?") made it see one that was not there. Check every finding yourself.
- "No clear signs" never means that something is safe.
- Only text files work. PDF and Word files do not.

## Add your own agent

1. Copy `agents/library/study.py` and change the instructions and tools. A tool is a normal Python function with a description.
2. Add it to the list in `agents/library/__init__.py`.

## Tests

```
pip install -r requirements-dev.txt
pytest
```

The tests use a fake model, so they do not need Ollama. They include models that invent quotes, obey a phishing mail, or accuse without proof.

The font is [Atkinson Hyperlegible Next](https://www.brailleinstitute.org/freefont/), under the SIL Open Font License.
