"""All agents. To add one: write a file like the others and put it in this list."""

from agents.library import code, logs, phishing, research, study

AGENTS = {module.AGENT.slug: module.AGENT for module in (phishing, logs, code, study, research)}
