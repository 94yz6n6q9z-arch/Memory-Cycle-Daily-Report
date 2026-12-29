"""The email: page, charts and plain text in one message, and a clear answer whether it was taken."""
import re
import smtplib
import ssl
from dataclasses import replace

import pytest

import weekly_world as world
from src.weekly import charts, layout, mail
from src.weekly.layout import title
from weekly_world import WEEK


@pytest.fixture(scope="module")
def week(tmp_path_factory):
    """The invented week with its pictures, made once."""
    with pytest.MonkeyPatch.context() as patch:
        report, words = world.finished(tmp_path_factory.mktemp("week"), patch)
    return report, words, charts.drawn(report)


@pytest.fixture
def message(week, monkeypatch):
    report, words, pictures = week
    monkeypatch.setattr(mail, "SMTP_USER", "sender@example.com")
    monkeypatch.setattr(mail, "SMTP_PASSWORD", "x")
    monkeypatch.setattr(mail, "EMAIL_TO", "reader@example.com")
    draw = charts.drawn
    monkeypatch.setattr(charts, "drawn", lambda r: pictures if r is report else draw(r))
    return report, words, mail.message(report, words)


def test_the_message_holds_page_charts_and_text(message):
    report, words, mail_ = message
    assert mail_["Subject"] == title(report) and mail_["To"] == "reader@example.com"
    text, related = mail_.get_payload()
    page, *images = related.get_payload()
    assert [i["Content-ID"] for i in images] == ["<cycle>", "<matrix>", "<spot>", "<captive>", "<spectrum>", "<analysts>"]
    assert all(i.get_content_type() == "image/png" and len(i.get_content()) > 5000 for i in images)
    html = page.get_content()
    assert all(html.count(f"src='cid:{i['Content-ID'][1:-1]}'") == 1 for i in images) and "data:image" not in html
    assert len(html.encode()) < layout.LARGEST
    assert text.get_content_type() == "text/plain" and words.headline in text.get_content()


def test_the_daily_and_the_weekly_email_begin_alike(message):
    """A rule in the mailbox that sorts the daily report also finds the weekly one."""
    assert 'subject = f"{urgent_prefix}Memory Cycle Brief — ' in (world.REPO / "src" / "main.py").read_text(encoding="utf-8")
    assert message[2]["Subject"].startswith("Memory Cycle Brief — week to Fri 8 Jan: ")


def test_a_trial_goes_to_the_owners_own_mailbox_only(message, monkeypatch):
    report, words, real = message
    monkeypatch.setattr(mail, "EMAIL_TO", "reader@example.com, second@example.com")
    trial = mail.message(report, words, trial=True)
    assert trial["Subject"] == f"TRIAL · {title(report)}" and trial["To"] == "sender@example.com"
    assert not trial["Cc"] and not trial["Bcc"] and "reader@" not in trial.as_string() and "second@" not in trial.as_string()
    assert mail.message(report, words)["To"] == "reader@example.com, second@example.com"


@pytest.mark.parametrize("given", ["a@example.com,b@example.com", "a@example.com; b@example.com",
                                   "a@example.com\nb@example.com", "Name <a@example.com>, b@example.com, "])
def test_a_list_of_readers_may_be_written_in_any_common_way(given, monkeypatch):
    monkeypatch.setattr(mail, "EMAIL_TO", given)
    assert mail.recipients(False) == "a@example.com, b@example.com"


def test_without_a_figure_for_the_captive_ratio_there_is_no_picture_of_it(message):
    report, words, _ = message
    without = mail.message(replace(report, captive=None), words)
    page, *images = without.get_payload()[1].get_payload()
    assert [i["Content-ID"] for i in images] == ["<cycle>", "<matrix>", "<spot>", "<analysts>"]
    assert not re.search("cid:(captive|spectrum)", page.get_content())


def test_the_plain_text_reads_like_the_page(message):
    _, words, mail_ = message
    text = mail_.get_payload()[0].get_content()
    for part in ("Week ending Friday, January 8, 2027", "Executive summary", f"- {words.points[0].text}",
                 f"Next: {words.next.text}", "1. Performance overview", "SK Hynix", "4. Deep dive", "7. Data sources",
                 "Layoffs / fab idling Not fired since 1 Oct  Look for: Job cuts or idle lines"):
        assert part in text, part
    assert not re.search(r"<(?!\d)", text) and "&amp;" not in text and "\n\n\n" not in text
    assert "color:" not in text and ".exec-summary" not in text


def test_the_plain_text_names_every_cell_once():
    page = ("<html><head><style>.x { color: red; }</style><title>T</title></head><body><ul><li>One</li><li>Two</li></ul>"
            "<table class='st'><thead><tr><th>Signal</th><th>Status</th></tr></thead><tbody>"
            "<tr><td>DRAM price<span class='ph'>Fired</span></td><td class='wide'>Fired</td>"
            "<td><span class='lb'>Now:</span> High &amp; dry</td></tr></tbody></table>"
            "<table class='tg'><thead><tr><th>Ticker</th><th>1W</th></tr></thead><tbody>"
            "<tr><td>Micron</td><td>+1%</td></tr></tbody></table></body></html>")
    assert mail.plain(page) == "- One\n- Two\n\nDRAM price  Fired  Now: High & dry\n\nTicker  1W\nMicron  +1%\n"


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
    report, words, _ = message
    monkeypatch.setattr(mail, "EMAIL_TO", "")
    with pytest.raises(mail.NotSent, match="not set"):
        mail.send(mail.message(report, words))
    assert server.taken == []


def test_neither_address_nor_subject_reach_the_log(message, server, caplog):
    with caplog.at_level("DEBUG"):
        mail.send(message[2])
    assert "example.com" not in caplog.text
