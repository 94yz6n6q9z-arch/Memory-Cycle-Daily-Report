"""The look of the daily email, for the weekly one.

Both reports have to look like the same letter. SHARED repeats, word for word,
the style rules of src/email_module/template.py that this page needs, and
tests/test_weekly_look.py fails if the two drift apart. The colours of badges,
tiers, chart boxes and event categories come from the daily template itself.

OWN is what the weekly page adds. On a phone the wide tables of the daily email
squeeze five columns into the width of a hand, so there, and in any window too
narrow for the tables, each row becomes a block with its labels inside. On a
computer they stay the tables they are. A figure or a badge never breaks.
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
.case-block { display: inline-block; padding: 6px 10px; margin: 4px 6px 4px 0; border-radius: 3px; font-size: 13px; }
.case-base { background: #FAEEDA; color: #854F0B; }
.case-bull { background: #EAF3DE; color: #4A6B17; }
.case-bear { background: #FCEBEB; color: #791F1F; }
.exec-brief { background: #f5f3ed; border-left: 3px solid #534AB7; padding: 14px 18px; margin: 14px 0 0 0; font-size: 14px; line-height: 1.55; color: #2d2d2d; }
.exec-brief .anchor-link, .anchor-link { color: #534AB7; text-decoration: none; font-weight: 600; padding: 0 2px; border-bottom: 1px dotted #534AB7; }
.exec-brief .anchor-link:hover, .anchor-link:hover { text-decoration: underline; }
.big-movers { background: #fff; border: 1px solid #e0ddd4; padding: 12px 16px; margin: 12px 0; border-radius: 4px; font-size: 13px; }
.market-summary { background: #f5f3ed; padding: 10px 14px; margin: 12px 0; font-size: 13px; border-radius: 4px; border-left: 3px solid #888780; }
table { border-collapse: collapse; width: 100%; margin: 12px 0; font-size: 12px; background: #fff; table-layout: fixed; }
th { background: #534AB7; color: #fff; padding: 8px 10px; text-align: left; font-weight: 600; }
td { padding: 8px 10px; border-bottom: 1px solid #e0ddd4; vertical-align: top; word-break: break-word; overflow-wrap: anywhere; }
tr:last-child td { border-bottom: none; }
.perf-pos { color: #0F6E56; font-weight: 600; }
.perf-neg { color: #A32D2D; font-weight: 600; }
.perf-flat { color: #888780; }
.status-badge { display: inline-block; padding: 2px 8px; border-radius: 3px; font-size: 11px; font-weight: 600; color: #2c2c2a; }
.news-item { padding: 8px 12px; border-left: 2px solid #e0ddd4; margin: 8px 0; background: #fff; }
.news-item a { color: #185FA5; text-decoration: none; font-weight: 500; }
.news-item a:hover { text-decoration: underline; }
.why-matters { color: #5F5E5A; font-size: 12px; margin-top: 4px; font-style: italic; }
.footer { margin-top: 40px; padding-top: 12px; border-top: 1px solid #e0ddd4; color: #888780; font-size: 11px; }
img.chart { max-width: 100%; height: auto; display: block; margin: 12px 0; border: 1px solid #e0ddd4; border-radius: 4px; }
.indicator-cell { font-size: 12px; line-height: 1.45; }
.indicator-cell strong { color: #2c2c2a; }
.links-list a { color: #185FA5; text-decoration: none; font-size: 11px; }
.links-list a:hover { text-decoration: underline; }
.validation-summary { font-size: 13px; margin: 8px 0 12px 0; padding: 8px 12px; background: #fff; border: 1px solid #e0ddd4; border-radius: 4px; }
.validation-pill { display: inline-block; padding: 2px 10px; border-radius: 10px; font-size: 11px; font-weight: 700; margin-right: 6px; letter-spacing: 0.3px; }
.validation-ok { background: #EAF3DE; color: #4A6B17; }
.validation-warn { background: #FAEEDA; color: #854F0B; }
.validation-fail { background: #FCEBEB; color: #791F1F; }
.validation-skipped { background: #ECEAE3; color: #5F5E5A; }
.validation-quiet { background: #ECEAE3; color: #6B6960; opacity: 0.85; }
.source-row-warn td { background: #FFFBF1; }
.source-row-fail td { background: #FCF3F3; }
.source-status-badge { display: inline-block; padding: 2px 8px; border-radius: 3px; font-size: 11px; font-weight: 700; letter-spacing: 0.3px; }
.source-error { color: #791F1F; font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 11px; }
.source-detail { color: #5F5E5A; font-size: 11px; font-style: italic; }
"""

# Short class names, because every row of the page repeats them.
OWN = """
.lbl, .ph, .li { display: none; }
.g { color: #888; font-size: 11px; font-weight: 400; }
.n { font-variant-numeric: tabular-nums; }
.gr td { background: #f0eee5; font-weight: 700; color: #534AB7; padding: 4px 10px; font-size: 12px; }
.p { font-size: 13px; margin: 8px 0; }
.nt { font-size: 12px; color: #5F5E5A; margin-top: 0; }
.nb { white-space: nowrap; }
.n, .tg td, .status-badge, .source-status-badge { word-break: normal; overflow-wrap: normal; }
.ic td { line-height: 1.45; }
.links-list { margin-top: 6px; }
.bx { width: 25%; border: 4px solid #fafaf7; }
.pic { border: none; padding: 0 4px; }
.card { border: 1px solid #e0ddd4; border-radius: 6px; margin: 8px 0; padding: 14px 18px; background: #fff; }
@media only screen and (max-width: 760px) {
body { padding: 12px !important; }
.exec-summary, .exec-brief, .urgent-banner, .card { padding: 12px !important; }
.st, .st tbody, .st tr, .st td { display: block !important; width: auto !important; }
.st thead, .wide, .st .wide { display: none !important; }
.st tr { border-bottom: 1px solid #e0ddd4; padding: 8px 0; }
.st td { border: none !important; padding: 3px 12px !important; font-size: 14px !important; }
.st .gr { padding: 0; }
.st .in { display: inline-block !important; }
.st .br { margin-right: 45%; }
.lbl, .ph, .pic { display: block !important; width: auto !important; }
.pic { padding: 0 0 8px !important; }
.li { display: inline !important; }
.source-row-warn, .source-row-warn td { background: #FFFBF1; }
.source-row-fail, .source-row-fail td { background: #FCF3F3; }
.p, .market-summary, .big-movers, .why-matters, .news-item { font-size: 14px !important; }
.links-list a, .g { font-size: 12px !important; }
.tg th, .tg td { padding: 6px 2px !important; font-size: 11px !important; letter-spacing: -0.2px; }
}
"""
# White text on "Partially fired" as well, as in the daily email.
BADGE = {FIRED: "fi", PARTIAL: "pa", NOT_FIRED: "no"}
STYLE = SHARED + "".join(f".{kind} {{ background: {STATUS_COLORS[status]}; color: "
                         f"{'#1a1a1a' if status == NOT_FIRED else '#fff'}; }}\n" for status, kind in BADGE.items()) + OWN

# Box, border, label and text colours by the status a signal moved to.
BANNER = {FIRED: ("#FCEBEB", "#A32D2D", "#B91C1C", "#791F1F"),
          PARTIAL: ("#FFF6E0", "#B58A1A", "#8A5A00", "#5A3F00"),
          NOT_FIRED: ("#EAF4E2", "#4C8B3B", "#2F6B2F", "#244F24")}
SELL = ("#F6E0E0", "#7A1212", "#7A1212", "#5A0E0E")
ALERT = ("#FCEBEB", "#A32D2D", "#A32D2D", "#791F1F")          # the two boxes with a text of their own
WARNING = ("#FCEBEB", "#B36B00", "#B36B00", "#791F1F")
STAGE = ("#EEEBF5", "#5B4B8A", "#5B4B8A", "#3D3260")
ALARM = {1: ("⚠️", BANNER[PARTIAL]), 2: ("🚨", BANNER[FIRED]), 3: ("🛑", SELL)}
TRIGGER = {FIRED: ("#B91C1C", "#7A1212", "#FFFFFF"), PARTIAL: ("#FAC775", "#B58A1A", "#5A3F00"),
           NOT_FIRED: ("#C0DD97", "#6B8B4A", "#1a3300")}
PROGRESS = (STAGE[0], STAGE[1], STAGE[3])


def badge(status: str) -> str:
    """The status in its colour. Anything that is no status of a signal is grey."""
    kind = f"status-badge {BADGE[status]}'" if status in BADGE else "status-badge' style='background:#ccc'"
    return f"<span class='{kind}>{escape(status)}</span>"


def banner(colors: tuple[str, str, str, str], label: str, text: str, more: str = "") -> str:
    """The box at the top of the page. `text` and `more` are ready HTML."""
    box, border, pill, body = colors
    below = f"<div style='margin-top:6px;font-size:13px;color:{body}'>{more}</div>" if more else ""
    return (f"<div class='urgent-banner' style='background:{box};border:2px solid {border}'>"
            f"<span class='label' style='background:{pill};color:#fff'>{escape(label)}</span><br/>"
            f"<span class='text' style='color:{body}'>{text}</span>{below}</div>")


def trigger(colors: tuple[str, str, str], label: str, content: str) -> str:
    """One entry of the executive summary, coloured by the status a signal moved to."""
    back, border, text = colors
    return (f"<div style='background:{back};border-left:4px solid {border};padding:10px 14px;margin:8px 0;"
            f"font-size:13px;color:{text};border-radius:3px'><span style='display:inline-block;background:{border};"
            "color:#fff;padding:2px 8px;border-radius:3px;font-size:11px;font-weight:700;letter-spacing:0.3px;"
            f"margin-right:8px'>{escape(label)}</span>{content}</div>")


def table(columns: list[tuple[str, int]], rows: list[str], kind: str = "st") -> str:
    """`columns` are heading and width in percent. `st` becomes blocks on a phone, `tg` stays a table."""
    head = "".join(f"<th style='width:{width}%'>{escape(name)}</th>" for name, width in columns)
    return (f"<table class='{kind}'><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>")


def group(title: str, columns: int, hidden: int = 0) -> str:
    """The row that opens a group inside a table. `hidden`: how many columns a phone leaves out."""
    rest = f"<td class='wide' colspan='{hidden}'></td>" if hidden else ""
    return f"<tr class='gr'><td colspan='{columns - hidden}'>{escape(title)}</td>{rest}</tr>"


def label(text: str) -> str:
    """Names a cell on the phone, where the head of the table is gone."""
    return f"<span class='lbl g'>{escape(text, quote=False)}</span>"


def inline(text: str) -> str:
    """The same within the line, for short values."""
    return f"<span class='li g'>{escape(text)} </span>"
