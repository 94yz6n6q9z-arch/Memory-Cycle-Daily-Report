"""The email: page, charts and plain text in one message, and a clear answer whether it was taken."""
import smtplib
import ssl

import pytest

import weekly_world as world
from src.weekly import mail
from src.weekly.layout import title
from weekly_world import WEEK


@pytest.fixture
def message(tmp_path, monkeypatch):
    monkeypatch.setattr(mail, "SMTP_USER", "sender@example.com")
    monkeypatch.setattr(mail, "SMTP_PASSWORD", "x")
    monkeypatch.setattr(mail, "EMAIL_TO", "reader@example.com")
    report, words = world.finished(tmp_path, monkeypatch)
    return report, words, mail.message(report, words)


def test_the_message_holds_page_charts_and_text(message):
    report, words, mail_ = message
    assert mail_["Subject"] == title(report) and mail_["To"] == "reader@example.com"
    text, related = mail_.get_payload()
    page, *images = related.get_payload()
    assert [i["Content-ID"] for i in images] == ["<price>", "<dram>"]
    assert all(i.get_content_type() == "image/png" and len(i.get_content()) > 5000 for i in images)
    html = page.get_content()
    assert "cid:price" in html and "cid:dram" in html and "data:image" not in html
    assert len(html.encode()) < mail.LARGEST
    assert text.get_content_type() == "text/plain" and words.headline in text.get_content()
    assert mail.message(report, words, trial=True)["Subject"] == f"TRIAL · {title(report)}"


def test_the_plain_text_reads_like_the_page(message):
    _, words, mail_ = message
    text = mail_.get_payload()[0].get_content()
    for part in ("Week ending Friday 8 January 2027", "The week in brief", f"- {words.changed[0].text}",
                 "Memory maker cuts spending", "SK Hynix", "Data and cost"):
        assert part in text
    assert "<" not in text and "&amp;" not in text and "\n\n\n" not in text


class Server:
    """Stands in for smtplib.SMTP; `fails` names the step that raises, and the error."""
    fails, taken = {}, []

    def __init__(self, *a, **k):
        self._step("connect")

    def _step(self, name):
        if name in self.fails:
            raise self.fails[name]

    def starttls(self, context):
        assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
        self._step("starttls")

    def login(self, *a):
        self._step("login")

    def send_message(self, message):
        self._step("send")
        self.taken.append(message)

    def close(self):
        pass


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setattr(mail.smtplib, "SMTP", Server)
    monkeypatch.setattr(Server, "fails", {})
    monkeypatch.setattr(Server, "taken", [])
    return Server


def test_sent(message, server):
    mail.send(message[2])
    assert server.taken == [message[2]]


@pytest.mark.parametrize("step, error", [
    ("connect", ConnectionRefusedError()), ("starttls", smtplib.SMTPNotSupportedError("x")),
    ("login", smtplib.SMTPAuthenticationError(535, b"reader@example.com")),
    ("send", smtplib.SMTPRecipientsRefused({"reader@example.com": (550, b"no")})),
    ("send", smtplib.SMTPDataError(552, b"too large"))])
def test_a_message_that_was_not_taken_may_be_sent_again(message, server, step, error):
    server.fails[step] = error
    with pytest.raises(mail.NotSent) as raised:
        mail.send(message[2])
    assert "example.com" not in str(raised.value)               # the text is saved in a public place


def test_a_connection_lost_while_sending_leaves_it_open(message, server):
    server.fails["send"] = smtplib.SMTPServerDisconnected("lost")
    with pytest.raises(smtplib.SMTPServerDisconnected):
        mail.send(message[2])


def test_missing_settings_are_named(message, server, monkeypatch):
    monkeypatch.setattr(mail, "EMAIL_TO", "")
    with pytest.raises(mail.NotSent, match="not set"):
        mail.send(message[2])


def test_neither_address_nor_subject_reach_the_log(message, server, caplog):
    with caplog.at_level("DEBUG"):
        mail.send(message[2])
    assert "example.com" not in caplog.text
