"""What the pages share: the look, and small pieces of HTML.

Every text from a data file must pass through text(), link() or another function of this file before it reaches a page.
Names that end in `html` hold HTML that is ready to use. The colours and fonts are those of results/posts.html.
"""
from __future__ import annotations

import html
import re

GRADES = {5: "great fit", 4: "good fit", 3: "possible fit", 2: "weak fit", 1: "no fit", 0: "out of scope"}
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December")

STYLE = """
:root {
  color-scheme: light dark;
  --bg: #f5f6f8; --surface: #ffffff; --text: #1f2328; --muted: #6e7781; --border: #d8dee4;
  --head: #eaeef2; --alt: #f9fafb; --link: #0a5bb5;
  --g5-bg: #1a7f37; --g5-fg: #ffffff; --g4-bg: #b4ebc1; --g4-fg: #0d4a1f; --g3-bg: #fdefc0; --g3-fg: #6a4b00;
  --g2-bg: #ffdcbf; --g2-fg: #8a3b00; --g1-bg: #ffd5d5; --g1-fg: #8c1c1c; --g0-bg: #e4e7eb; --g0-fg: #57606a;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #0d1117; --surface: #151b23; --text: #e6edf3; --muted: #8b949e; --border: #30363d;
    --head: #1f2630; --alt: #121820; --link: #6cb6ff;
    --g5-bg: #238636; --g5-fg: #ffffff; --g4-bg: #1d4a2a; --g4-fg: #9fe3ae; --g3-bg: #4a3a05; --g3-fg: #f2cc60;
    --g2-bg: #5a2c0c; --g2-fg: #ffb77c; --g1-bg: #5c1d1d; --g1-fg: #ffa0a0; --g0-bg: #2d333b; --g0-fg: #9aa4ae;
  }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text); overflow-wrap: break-word;
  font: 15px/1.5 system-ui, -apple-system, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; }
main { max-width: 68rem; margin: 0 auto; padding: 1.25rem clamp(0.75rem, 2.5vw, 2rem) 2.5rem; }
h1 { font-size: 1.35rem; margin: 0 0 0.4rem; }
h2 { font-size: 1.15rem; margin: 2rem 0 0.5rem; }
h3 { font-size: 1rem; margin: 1.4rem 0 0.4rem; }
h4, h5, h6 { font-size: 0.95rem; margin: 1.1rem 0 0.3rem; }
p { margin: 0.4rem 0; max-width: 75ch; }
ul, ol { margin: 0.4rem 0; padding-left: 1.5rem; }
li { margin: 0.2rem 0; max-width: 75ch; }
a { color: var(--link); text-decoration: none; }
a:hover { text-decoration: underline; }
hr { border: 0; border-top: 1px solid var(--border); margin: 1.2rem 0; }
code { background: var(--head); border-radius: 4px; padding: 0.05rem 0.3rem; font-size: 0.9em; }
pre { background: var(--head); border-radius: 8px; padding: 0.7rem 0.9rem; overflow-x: auto; }
pre code { padding: 0; }
sup { line-height: 0; }
.muted { color: var(--muted); }
.small { font-size: 0.9rem; }
.card { background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 0.9rem 1.1rem 1rem; margin: 1rem 0; }
.card > h2 { margin-top: 0; }
.box { overflow-x: auto; border: 1px solid var(--border); border-radius: 8px; background: var(--surface); margin: 0.6rem 0; }
table { border-collapse: separate; border-spacing: 0; width: 100%; font-size: 14px; }
th, td { text-align: left; vertical-align: top; padding: 0.5rem 0.65rem; border-bottom: 1px solid var(--border); }
th { background: var(--head); font-weight: 600; }
tbody tr:last-child > * { border-bottom: 0; }
tbody tr:nth-child(even) td { background: var(--alt); }
.wide table { min-width: 48rem; }
.sides { display: grid; gap: 0.6rem 1.5rem; grid-template-columns: repeat(auto-fit, minmax(min(100%, 20rem), 1fr)); }
.sides h4, .sides .people { margin: 0.4rem 0; }
.people { list-style: none; padding: 0; display: grid; gap: 0.6rem 1.5rem; grid-template-columns: repeat(auto-fill, minmax(min(100%, 24rem), 1fr)); }
.people > li { border-top: 1px solid var(--border); padding-top: 0.4rem; margin: 0; }
td.num, th.num { text-align: right; white-space: nowrap; }
tr.sum td { font-weight: 700; border-top: 2px solid var(--border); }
.badge { display: inline-block; padding: 0.05rem 0.55rem; border-radius: 999px; font-size: 0.85rem; font-weight: 600; white-space: nowrap; }
.g5 { background: var(--g5-bg); color: var(--g5-fg); }
.g4 { background: var(--g4-bg); color: var(--g4-fg); }
.g3 { background: var(--g3-bg); color: var(--g3-fg); }
.g2 { background: var(--g2-bg); color: var(--g2-fg); }
.g1 { background: var(--g1-bg); color: var(--g1-fg); }
.g0 { background: var(--g0-bg); color: var(--g0-fg); }
details { margin: 0.6rem 0; }
summary { cursor: pointer; color: var(--link); }
@media (max-width: 640px) {
  body { font-size: 14px; }
  table { font-size: 13px; }
  .card { padding: 0.75rem 0.8rem 0.8rem; }
}
"""

# The colour of a word. The word is always written, so the colour is only a help.
_COLOURS = {"passes": "g4", "good": "g4", "yes": "g4", "ok": "g3", "mixed": "g2", "fails": "g1", "bad": "g1", "no": "g1"}


def text(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def link(label_html: str, url, otherwise_html: str = "") -> str:
    """A link, if the address is a web page or an e-mail address. Otherwise only the words, so that no other kind of
    address (such as javascript:) can be opened from a page."""
    if isinstance(url, str) and re.match(r"(https?://|mailto:)[^\s]+$", url, re.I):
        return f'<a href="{text(url)}" rel="noreferrer">{label_html}</a>'
    return otherwise_html or label_html


def badge(state: str, words: str = "") -> str:
    """A coloured word, such as "passes" or "unknown"."""
    return f'<span class="badge {_COLOURS.get(state, "g0")}">{text(words or state)}</span>'


def grade(value) -> str:
    if value in GRADES and not isinstance(value, bool):
        return f'<span class="badge g{int(value)}">{int(value)}, {GRADES[value]}</span>'
    return '<span class="badge g0">no grade yet</span>'


def amount(value: float | None, currency) -> str:
    """Such as "34,500 NOK", or "unknown". No amount on a page has cents, because no cost of a life is known that well."""
    if value is None:
        return "unknown"
    return text(f"{'−' if round(value) < 0 else ''}{abs(round(value)):,}\u00a0{currency or '(currency unknown)'}")


def day(value) -> str:
    """"2027-01-10" becomes "10 January 2027". Any other text stays as it is."""
    m = re.fullmatch(r"(\d{4})-(\d\d)-(\d\d)", str(value or ""))
    if not m or not 1 <= int(m[2]) <= 12:
        return text(value or "unknown")
    return f"{int(m[3])} {MONTHS[int(m[2]) - 1]} {m[1]}"


def table(head: list[str], rows: list[list[str]], numbers: tuple[int, ...] = (), wide: bool = False) -> str:
    """A table in a box of its own, which scrolls when the screen is too narrow. The cells are HTML. `numbers` are the
    columns with numbers, which stand on the right."""
    def cells(tag: str, row: list[str]) -> str:
        return "".join(f'<{tag} class="num">{c}</{tag}>' if n in numbers else f"<{tag}>{c}</{tag}>" for n, c in enumerate(row))
    body = "".join(f"<tr>{cells('td', row)}</tr>" for row in rows)
    return (f'<div class="box{" wide" if wide else ""}"><table><thead><tr>{cells("th", head)}</tr></thead>'
            f"<tbody>{body}</tbody></table></div>")


def page(title: str, *body_html: str) -> str:
    """A whole page. It holds no script and loads nothing, and the security policy in its head forbids both."""
    return "\n".join([
        "<!DOCTYPE html>",
        "<!-- Written by python scripts/phd_search.py render. Do not edit by hand. -->",
        '<html lang="en">', "<head>", '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        '<meta name="color-scheme" content="light dark">',
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'\">",
        f"<title>{text(title)}</title>", f"<style>{STYLE}</style>", "</head>", "<body>", "<main>",
        f"<h1>{text(title)}</h1>", *[part for part in body_html if part], "</main>", "</body>", "</html>", ""])
