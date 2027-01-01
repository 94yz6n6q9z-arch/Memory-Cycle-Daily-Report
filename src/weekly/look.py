"""The look of the daily email, for the weekly one.

Both reports have to look like the same letter. SHARED repeats, word for word,
the style rules of src/email_module/template.py that this page needs, and
tests/test_weekly_look.py fails if the two drift apart. The colours of badges,
tiers and event categories come from the daily template itself.

OWN is what the weekly page adds. On a phone, and in any window too narrow for
them, the tables of the signals become one block per signal. Tables of figures
stay tables. A figure or a badge never breaks.
"""
from __future__ import annotations

from html import escape

from src.email_module.template import STATUS_COLORS
from src.weekly.model import FIRED, NOT_FIRED, PARTIAL

SHARED = """
body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Helvetica, Arial, sans-serif; color: #2c2c2a; line-height: 1.5; max-width: 920px; margin: 0 auto; padding: 20px; background: #fafaf7; }
h1 { color: #534AB7; font-size: 26px; margin: 0 0 4px 0; }
h2 { color: #2c2c2a; font-size: 18px; margin: 28px 0 10px 0; border-bottom: 1px solid #e0ddd4; padding-bottom: 4px; }
h3 { color: #534AB7; font-size: 15px; margin: 22px 0 8px 0; }
.subtitle { color: #888780; font-size: 13px; margin-bottom: 24px; }
.urgent-banner { background: #FCEBEB; border: 2px solid #A32D2D; padding: 16px 20px; margin: 16px 0; border-radius: 6px; }
.urgent-banner .label { display: inline-block; background: #A32D2D; color: #fff; padding: 3px 10px; border-radius: 3px; font-size: 11px; font-weight: 700; letter-spacing: 0.5px; margin-bottom: 8px; }
.urgent-banner .text { color: #791F1F; font-weight: 500; font-size: 14px; }
.exec-summary { background: #fff; border: 1px solid #e0ddd4; padding: 20px 24px; margin: 16px 0; border-radius: 6px; box-shadow: 0 1px 3px rgba(0,0,0,0.04); }
.exec-summary h2 { margin-top: 0; border: none; padding: 0; color: #534AB7; }
.exec-line { font-size: 14px; line-height: 1.7; margin: 8px 0; }
.exec-line strong { color: #2c2c2a; }
.phase-tag { display: inline-block; background: #FAEEDA; color: #854F0B; padding: 3px 10px; border-radius: 3px; font-weight: 600; font-size: 13px; margin-right: 4px; }
.exec-brief { background: #f5f3ed; border-left: 3px solid #534AB7; padding: 14px 18px; margin: 14px 0 0 0; font-size: 14px; line-height: 1.55; color: #2d2d2d; }
table { border-collapse: collapse; width: 100%; margin: 12px 0; font-size: 12px; background: #fff; table-layout: fixed; }
th { background: #534AB7; color: #fff; padding: 8px 10px; text-align: left; font-weight: 600; }
td { padding: 8px 10px; border-bottom: 1px solid #e0ddd4; vertical-align: top; word-break: break-word; overflow-wrap: anywhere; }
tr:last-child td { border-bottom: none; }
.perf-pos { color: #0F6E56; font-weight: 600; }
.perf-neg { color: #A32D2D; font-weight: 600; }
.perf-flat { color: #888780; }
.status-badge { display: inline-block; padding: 2px 8px; border-radius: 3px; font-size: 11px; font-weight: 600; color: #2c2c2a; }
.news-item { padding: 8px 12px; border-left: 2px solid #e0ddd4; margin: 8px 0; background: #fff; }
.footer { margin-top: 40px; padding-top: 12px; border-top: 1px solid #e0ddd4; color: #888780; font-size: 11px; }
img.chart { max-width: 100%; height: auto; display: block; margin: 12px 0; border: 1px solid #e0ddd4; border-radius: 4px; }
.validation-summary { font-size: 13px; margin: 8px 0 12px 0; padding: 8px 12px; background: #fff; border: 1px solid #e0ddd4; border-radius: 4px; }
.validation-pill { display: inline-block; padding: 2px 10px; border-radius: 10px; font-size: 11px; font-weight: 700; margin-right: 6px; letter-spacing: 0.3px; }
.validation-ok { background: #EAF3DE; color: #4A6B17; }
.validation-warn { background: #FAEEDA; color: #854F0B; }
.validation-fail { background: #FCEBEB; color: #791F1F; }
.validation-skipped { background: #ECEAE3; color: #5F5E5A; }
.validation-quiet { background: #ECEAE3; color: #6B6960; opacity: 0.85; }
"""

# Short class names, because every row of the page repeats them.
OWN = """
.ph { display: none; }
.g { color: #888; font-size: 11px; font-weight: 400; }
.g a { color: #185FA5; text-decoration: none; }
.n { font-variant-numeric: tabular-nums; }
.gr td { background: #f0eee5; font-weight: 700; color: #534AB7; padding: 4px 10px; }
.p { font-size: 13px; margin: 8px 0; }
.nt { font-size: 12px; color: #5F5E5A; margin: 6px 0 0; }
.nb { white-space: nowrap; }
.li { margin: 8px 0 0; padding-left: 18px; }
.li li { margin: 5px 0; }
.ev .g, .ev a { color: inherit; }
.ev a { text-decoration: underline; }
.n, .tg td, .status-badge { word-break: normal; overflow-wrap: normal; }
.lb { display: none; }
.lf { color: #5F5E5A; }
.pic { border: none; padding: 0 4px; }
@media only screen and (max-width: 760px) {
body { padding: 12px !important; }
.exec-summary, .exec-brief, .urgent-banner { padding: 12px !important; }
.st, .st tbody, .st tr, .st td { display: block !important; width: auto !important; }
.st thead, .wide, .st .wide { display: none !important; }
.st tr { border-bottom: 1px solid #e0ddd4; padding: 7px 0; }
.st td { border: none !important; padding: 2px 10px !important; font-size: 14px !important; }
.ph { display: block !important; }
.lb { display: inline !important; color: #888; font-size: 12px; font-weight: 600; }
.pic { display: block !important; width: auto !important; padding: 0 0 8px !important; }
.p, .li, .news-item { font-size: 14px !important; }
.g { font-size: 12px !important; }
.tg th, .tg td { padding: 6px 2px !important; font-size: 11px !important; letter-spacing: -0.2px; }
.tg .g { font-size: 11px !important; }
.tg .tx { font-size: 13px !important; letter-spacing: 0; }
}
"""
# White text on "Partially fired" as well, as in the daily email.
BADGE = {FIRED: "fi", PARTIAL: "pa", NOT_FIRED: "no"}
STYLE = SHARED + "".join(f".{kind} {{ background: {STATUS_COLORS[status]}; color: "
                         f"{'#1a1a1a' if status == NOT_FIRED else '#fff'}; }}\n" for status, kind in BADGE.items()) + OWN

# Box, border, label and text colours of the boxes on top, and of a change in the executive summary.
CLEAR, ALERT, RISK = (("#EAF4E2", "#4C8B3B", "#2F6B2F", "#244F24"), ("#FFF6E0", "#B58A1A", "#8A5A00", "#5A3F00"),
                      ("#FCEBEB", "#A32D2D", "#B91C1C", "#791F1F"))
SELL = ("#F6E0E0", "#7A1212", "#7A1212", "#5A0E0E")
STAGE = ("#EEEBF5", "#5B4B8A", "#5B4B8A", "#3D3260")        # a later stage of the cycle, neither good nor bad
RUN = ("#E8F1FA", "#1F5A96", "#1F5A96", "#143A61")          # the circuit breaker in parabola mode, while its stop holds
ALARM = {0: ("✅", CLEAR), 1: ("⚠️", ALERT), 2: ("🚨", RISK), 3: ("🛑", SELL)}
CHANGE = {FIRED: ("#B91C1C", "#7A1212", "#FFFFFF"), PARTIAL: ("#FAC775", "#B58A1A", "#5A3F00"),
          NOT_FIRED: ("#C0DD97", "#6B8B4A", "#1a3300")}


def badge(status: str) -> str:
    """The status in its colour."""
    return f"<span class='status-badge {BADGE[status]}'>{escape(status)}</span>"


def banner(colors: tuple[str, str, str, str], label: str, text: str) -> str:
    """The box at the top of the page. `text` is ready HTML."""
    box, border, pill, body = colors
    return (f"<div class='urgent-banner' style='background:{box};border:2px solid {border}'>"
            f"<span class='label' style='background:{pill};color:#fff'>{escape(label)}</span><br/>"
            f"<span class='text' style='color:{body}'>{text}</span></div>")


def trigger(colors: tuple[str, ...], label: str, content: str) -> str:
    """One change of a signal in the executive summary. `content` is ready HTML."""
    back, border, text = colors
    return (f"<div class='ev' style='background:{back};border-left:4px solid {border};padding:10px 14px;margin:8px 0;"
            f"font-size:13px;color:{text};border-radius:3px'><span style='display:inline-block;background:{border};"
            "color:#fff;padding:2px 8px;border-radius:3px;font-size:11px;font-weight:700;letter-spacing:0.3px;"
            f"margin-right:8px'>{escape(label)}</span> {content}</div>")


def table(columns: list[tuple[str, int]], rows: list[str], kind: str = "st") -> str:
    """`columns` are heading and width in percent. `st` becomes blocks on a phone, `tg` stays a table."""
    head = "".join(f"<th style='width:{width}%'>{escape(name)}</th>" for name, width in columns)
    return f"<table class='{kind}'><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>"
