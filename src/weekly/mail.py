"""The report as an email: the page with its charts inside, and the same as plain text."""
from __future__ import annotations

import logging
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, getaddresses
from html.parser import HTMLParser

from src.config import EMAIL_FROM_NAME, EMAIL_TO, SMTP_HOST, SMTP_PASSWORD, SMTP_PORT, SMTP_USER
from src.weekly import charts, layout
from src.weekly.model import Report
from src.weekly.words import Words

logger = logging.getLogger(__name__)


class NotSent(RuntimeError):
    """The mail server has not taken the message, so it may be sent again."""


def recipients(trial: bool) -> str:
    """A trial goes to the owner's own mailbox, from which all reports are sent, and to nobody else."""
    if trial:
        return SMTP_USER
    return ", ".join(address for _, address in getaddresses([re.sub(r"[;\s]*[;\n]\s*", ", ", EMAIL_TO)]) if address)


def message(report: Report, words: Words, trial: bool = False) -> EmailMessage:
    """The pictures are attached and shown by their id: Gmail shows no pictures that are written into the page."""
    drawn = charts.drawn(report)
    page = layout.page(report, words, {name: f"cid:{name}" for name in drawn})
    if len(page.encode()) > layout.LARGEST:
        logger.warning(f"the page has {len(page.encode())} bytes, Gmail may cut it off")
    mail = EmailMessage()
    mail["Subject"] = ("TRIAL · " if trial else "") + layout.title(report)
    mail["From"] = formataddr((EMAIL_FROM_NAME, SMTP_USER))
    mail["To"] = recipients(trial)
    mail.set_content(plain(page))
    mail.add_alternative(page, subtype="html")
    for name, png in drawn.items():
        mail.get_payload()[1].add_related(png, "image", "png", cid=f"<{name}>", filename=f"{name}.png",
                                          disposition="inline")
    return mail


def send(mail: EmailMessage) -> None:
    """Raises NotSent if the message was surely not taken. Any other error leaves that open."""
    if not (SMTP_USER and SMTP_PASSWORD and mail["To"]):
        raise NotSent("sender, password or recipient of the email is not set")
    try:
        server = smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=60)
        server.starttls(context=ssl.create_default_context())       # checks who the server is
        server.login(SMTP_USER, SMTP_PASSWORD)
    except (OSError, smtplib.SMTPException) as error:
        raise NotSent(f"no connection to the mail server ({type(error).__name__})") from error
    try:
        server.send_message(mail)
    except (smtplib.SMTPSenderRefused, smtplib.SMTPRecipientsRefused, smtplib.SMTPDataError) as error:
        raise NotSent(f"the mail server refused the message ({type(error).__name__})") from error
    finally:
        server.close()
    logger.info("email sent")


class _Text(HTMLParser):
    """Headings, paragraphs and table rows of the page, one per line.

    What only a phone shows a second time is left out, and so are the heads of the
    tables that turn into blocks on a phone.
    """
    BREAKS = {"h2": "\n\n", "li": "- ", "td": "  ", "th": "  "} | dict.fromkeys(("p", "div", "h1", "h3", "ul", "table", "br"), "\n")
    ENDS = {"p", "div", "h1", "h2", "h3", "li", "tr", "table"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.open: list[tuple[str, bool]] = []              # tag, hidden
        self.block = False                                  # inside a table that turns into blocks?

    @property
    def hidden(self) -> bool:
        return bool(self.open) and self.open[-1][1]

    def handle_starttag(self, tag, attrs):
        kinds = (dict(attrs).get("class") or "").split()
        if tag == "table":
            self.block = "st" in kinds
        hidden = self.hidden or tag in ("title", "style") or "ph" in kinds or (tag == "thead" and self.block)
        self.open.append((tag, hidden))
        if not hidden:
            self.parts.append(self.BREAKS.get(tag, ""))

    def handle_endtag(self, tag):
        shown = not self.hidden
        while self.open and self.open.pop()[0] != tag:
            pass
        self.parts.append("\n" * (tag in self.ENDS and shown))

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def plain(page: str) -> str:
    reader = _Text()
    reader.feed(page)
    lines = [line.strip() for line in "".join(reader.parts).split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"
