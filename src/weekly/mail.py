"""The report as an email: the page with its two charts inside, and the same as plain text."""
from __future__ import annotations

import logging
import re
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr
from html.parser import HTMLParser

from src.config import EMAIL_FROM_NAME, EMAIL_TO, SMTP_HOST, SMTP_PASSWORD, SMTP_PORT, SMTP_USER
from src.weekly import charts, layout
from src.weekly.model import Report
from src.weekly.words import Words

logger = logging.getLogger(__name__)

CHARTS = {"price": charts.price_chart, "dram": charts.dram_chart}
LARGEST = 95_000            # bytes of the page; Gmail cuts off everything after 102 KB


class NotSent(RuntimeError):
    """The mail server has not taken the message, so it may be sent again."""


def message(report: Report, words: Words, trial: bool = False) -> EmailMessage:
    page = layout.page(report, words, {name: f"cid:{name}" for name in CHARTS})
    if len(page.encode()) > LARGEST:
        logger.warning(f"the page has {len(page.encode())} bytes, Gmail may cut it off")
    mail = EmailMessage()
    mail["Subject"] = ("TRIAL · " if trial else "") + layout.title(report)
    mail["From"] = formataddr((EMAIL_FROM_NAME, SMTP_USER))
    mail["To"] = EMAIL_TO
    mail.set_content(plain(page))
    mail.add_alternative(page, subtype="html")
    for name, draw in CHARTS.items():
        mail.get_payload()[1].add_related(draw(report), "image", "png", cid=f"<{name}>", filename=f"{name}.png")
    return mail


def send(mail: EmailMessage) -> None:
    """Raises NotSent if the message was surely not taken. Any other error leaves that open."""
    if not (SMTP_USER and SMTP_PASSWORD and EMAIL_TO):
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
    """Headings, paragraphs, list items and table rows of the page, one per line."""
    BREAKS = {"p", "div", "h1", "h2", "h3", "li", "tr", "ul", "table", "br"}

    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.skip = False

    def handle_starttag(self, tag, attrs):
        self.skip = self.skip or tag in ("title", "style")
        self.parts.append({"li": "\n- ", "h2": "\n\n", "td": "  ", "th": "  "}.get(tag, "\n" * (tag in self.BREAKS)))

    def handle_endtag(self, tag):
        self.skip = self.skip and tag not in ("title", "style")
        self.parts.append("\n" * (tag in self.BREAKS and tag not in ("li", "br")))

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def plain(page: str) -> str:
    reader = _Text()
    reader.feed(page)
    lines = [re.sub(r"\s*\n\s*|\s+$", "", line).strip() for line in "".join(reader.parts).split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"
