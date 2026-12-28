"""Checks if an e-mail is phishing. It never opens a link or an attachment."""

import re
from email import message_from_string, policy
from email.message import EmailMessage
from email.utils import parseaddr
from html.parser import HTMLParser
from urllib.parse import urlsplit

from agents.engine import Agent, Session

URL = re.compile(r"https?://[^\s<>\"')\]]+", re.IGNORECASE)
DOMAIN = re.compile(r"\b(?:[a-z0-9-]+\.)+[a-z]{2,}\b", re.IGNORECASE)
DOUBLE_ENDINGS = {"co.uk", "org.uk", "gov.uk", "ac.uk", "com.au", "co.nz", "co.jp", "com.br", "co.za"}
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "ow.ly", "cutt.ly", "rebrand.ly"}
DANGEROUS = (".exe", ".scr", ".js", ".vbs", ".bat", ".cmd", ".ps1", ".msi", ".iso", ".img", ".lnk", ".hta", ".html", ".htm", ".docm", ".xlsm")


def main_domain(host: str) -> str:
    """mail.shop.example.co.uk becomes example.co.uk."""
    parts = host.lower().rstrip(".").split(".")
    return ".".join(parts[-3:] if ".".join(parts[-2:]) in DOUBLE_ENDINGS else parts[-2:])


def host_of(link: str) -> str:
    try:
        return urlsplit(link).hostname or ""
    except ValueError:
        return ""


class PageReader(HTMLParser):
    """Collects the visible text and the links of an HTML message."""

    def __init__(self):
        super().__init__()
        self.text, self.links, self._link, self._hidden = [], [], None, 0

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script", "title"):
            self._hidden += 1
        elif tag == "a":
            self._link = [dict(attrs).get("href") or "", ""]
        elif tag in ("p", "br", "div", "tr", "li", "h1", "h2", "h3"):
            self.text.append("\n")

    def handle_endtag(self, tag):
        if tag in ("style", "script", "title"):
            self._hidden = max(0, self._hidden - 1)
        elif tag == "a" and self._link:
            self.links.append((self._link[0], " ".join(self._link[1].split())))
            self._link = None

    def handle_data(self, data):
        if not self._hidden:
            self.text.append(data)
            if self._link:
                self._link[1] += data


def read_email(raw: str) -> tuple[EmailMessage, str, list[tuple[str, str]], list[str]]:
    """Returns the message, its text, its links as (target, shown text), and the names of attachments."""
    message = message_from_string(raw.lstrip(), policy=policy.default)
    if not any(message.get(name) for name in ("From", "Subject", "To", "Received")):
        message = EmailMessage(policy=policy.default)  # only the text was pasted
        message.set_content(raw)
    texts, links, attachments = [], [], []
    for part in message.walk():
        if part.is_multipart():
            continue
        name = part.get_filename()
        if name or part.get_content_disposition() == "attachment":
            attachments.append(name or "attachment without a name")
            continue
        if part.get_content_maintype() != "text":
            continue
        try:
            content = part.get_content()
        except (LookupError, ValueError):
            content = (part.get_payload(decode=True) or b"").decode("utf-8", "replace")
        if part.get_content_subtype() == "html":
            reader = PageReader()
            reader.feed(content)
            texts.append("\n".join(line.strip() for line in "".join(reader.text).splitlines() if line.strip()))
            links += [link for link in reader.links if link[0].lower().startswith(("http:", "https:"))]
        else:
            texts.append(content.strip())
            links += [(link.rstrip(".,;"), "") for link in URL.findall(content)]
    return message, "\n\n".join(dict.fromkeys(texts)), list(dict.fromkeys(links)), attachments


def sender_facts(message: EmailMessage) -> tuple[list[str], list[str]]:
    lines, warnings = [], []
    if not message.get("From"):
        return ["Only the text was given, so the sender cannot be checked."], []
    name, address = parseaddr(str(message.get("From")))
    domain = address.rpartition("@")[2].lower()
    lines.append(f"Shown name: {name or '(none)'}\nReal address: {address}")
    shown = [d for d in DOMAIN.findall(name) if main_domain(d) != main_domain(domain)]
    if shown:
        warnings.append(f"The sender name shows {shown[0]}, but the mail comes from {domain}.")
    reply = parseaddr(str(message.get("Reply-To", "")))[1]
    if reply:
        lines.append(f"Answers go to: {reply}")
        if main_domain(reply.rpartition("@")[2]) != main_domain(domain):
            warnings.append(f"Answers go to {reply}, which is a different domain than the sender.")
    # Only the first one was added by your own mail provider. Others can be written by the sender.
    checks = str((message.get_all("Authentication-Results") or [""])[0])
    results = dict(re.findall(r"\b(spf|dkim|dmarc)=(\w+)", checks.lower()))
    if results:
        lines.append("Checks by the mail provider: " + ", ".join(f"{key} {value}" for key, value in results.items()))
        if results.get("dmarc") == "fail" or (results.get("spf") == "fail" and results.get("dkim", "none") != "pass"):
            warnings.append(f"The mail provider could not confirm that this mail really comes from {domain}.")
    else:
        lines.append("There are no results of sender checks in this mail.")
    return lines, warnings


def link_facts(links: list[tuple[str, str]]) -> tuple[list[str], list[str]]:
    lines, warnings = [], []
    for target, shown in links[:25]:
        host = host_of(target)
        lines.append(f"Goes to: {target[:200]}\n  Main domain: {main_domain(host) if host else 'unreadable'}" + (f"\n  Shown text: {shown[:120]}" if shown else ""))
        named = DOMAIN.search(shown)
        if named and host and main_domain(named[0]) != main_domain(host):
            warnings.append(f"A link shows {named[0]}, but goes to {host}.")
        if re.fullmatch(r"[\d.]+", host):
            warnings.append(f"A link goes to a bare address ({host}) instead of a name.")
        if "xn--" in host:
            warnings.append(f"A link uses letters that look like other letters ({host}).")
        if main_domain(host) in SHORTENERS:
            warnings.append(f"A link hides its real target behind {main_domain(host)}.")
    return lines or ["There are no links."], list(dict.fromkeys(warnings))


def start(documents: dict[str, str]) -> Session:
    message, text, links, attachments = read_email("\n".join(documents.values()))
    headers = "\n".join(f"{name}: {message[name]}" for name in ("From", "Reply-To", "To", "Subject", "Date") if message.get(name))
    sender, sender_warnings = sender_facts(message)
    targets, link_warnings = link_facts(links)
    risky = [name for name in attachments if name.lower().endswith(DANGEROUS)]
    warnings = sender_warnings + link_warnings + [f"The attachment {name} is a type that can run programs or steal passwords." for name in risky]

    def read_message() -> str:
        """Shows the sender, subject and text of the e-mail."""
        return f"{headers}\n\n{text}".strip()

    def check_sender() -> str:
        """Shows the real sender address, where answers go, and what the mail provider said about the sender."""
        return "\n".join(sender + [f"Warning: {w}" for w in sender_warnings])

    def check_links() -> str:
        """Shows where every link really goes. It does not open them."""
        return "\n".join(targets + [f"Warning: {w}" for w in link_warnings])

    def check_attachments() -> str:
        """Shows the names of the attachments. It does not open them."""
        return "\n".join(f"{name}{' (dangerous type)' if name in risky else ''}" for name in attachments) or "There are no attachments."

    sources = {"e-mail": f"{headers}\n\n{text}".strip(), "sender": check_sender(), "links": check_links(), "attachments": check_attachments()}
    return Session(
        tools=[read_message, check_sender, check_links, check_attachments], sources=sources,
        lowest_verdict=1 if warnings else 0, warnings=warnings,
    )


AGENT = Agent(
    slug="phishing",
    name="Phishing agent",
    job="Checks if an e-mail is trying to trick you",
    give="An e-mail, pasted or as an .eml file",
    get="A verdict, the tricks it found, and where the links really go",
    instructions="""You check whether an e-mail is phishing: a message that tricks people into giving away passwords, money or access.
Look at the message, the sender, the links and the attachments. Use all four tools.
Signs of phishing: the real address or link does not belong to the company it claims to be, pressure to act fast, threats, a request for a password, code or payment, an unexpected attachment, a prize.
Links to the company's own domain, or to its subdomains, are normal. Many honest companies send bills, reminders and news, so a request to pay is not enough by itself.
"no clear signs" means that you found none of these signs. Never write that a mail is safe.""",
    start=start,
    task="Is this e-mail phishing?",
    task_label="Do you have a question about it?",
    verdicts=("no clear signs", "suspicious", "likely phishing"),
    finding_title="title: the sign you found, in a few words",
)
