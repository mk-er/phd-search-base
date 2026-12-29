"""A small converter from Markdown to HTML, for the profiles that agents write.

It knows headings, paragraphs, bold, italics, code, links, tables, and numbered and plain lists with one nested level.
Everything else stays visible as plain text. No HTML from the file ever reaches the page.
"""
from __future__ import annotations

import re

from pages.style import link, table, text

_HEADING = re.compile(r"(#{1,6})\s+(.+?)\s*#*$")
_ITEM = re.compile(r"(\s*)(?:([-*+])|(\d{1,9})[.)])\s+(.*)")
_RULE = re.compile(r"\s*([-*_])(\s*\1){2,}\s*$")
_FENCE = re.compile(r"\s*(```|~~~)")
_TABLE_LINE = re.compile(r"\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")

_INLINE = re.compile(r"""
    \\(?P<escaped>[\\`*_\[\]()\#+.!|~-])
  | (?P<ticks>`+)(?P<code>.+?)(?P=ticks)(?!`)
  | \[(?P<label>[^\[\]]+)\]\((?P<url>(?:[^()\s]|\([^()\s]*\))+)(?:\s+"[^"]*")?\)
  | <?(?P<bare>https?://[^\s<>"|]*[^\s<>"|.,;:!?()\[\]*_'])>?
  | \*\*(?=\S)(?P<bold>.+?)(?<=\S)\*\*(?!\*)
  | (?<!\w)__(?=\S)(?P<bold2>.+?)(?<=\S)__(?!\w)
  | (?<![\w*])\*(?=[^\s*])(?P<italic>.+?)(?<=[^\s*])\*(?![\w*])
  | (?<!\w)_(?=[^\s_])(?P<italic2>.+?)(?<=[^\s_])_(?!\w)
  | (?P<newline>[ ]{2,}\n)
""", re.X | re.S)


def inline(source: str, links: bool = True) -> str:
    """The HTML of one piece of running text. `links` is False inside the words of a link."""
    out, end = [], 0
    for m in _INLINE.finditer(source):
        out.append(text(source[end:m.start()]))
        end = m.end()
        bold, italic = m["bold"] or m["bold2"], m["italic"] or m["italic2"]
        if m["escaped"]:
            out.append(text(m["escaped"]))
        elif m["code"]:
            out.append(f"<code>{text(m['code'].strip())}</code>")
        elif m["label"]:
            out.append(link(inline(m["label"], links=False), m["url"], text(m[0])) if links else text(m[0]))
        elif m["bare"]:
            out.append(link(text(m["bare"]), m["bare"], text(m[0])) if links else text(m[0]))
        elif bold:
            out.append(f"<strong>{inline(bold, links)}</strong>")
        elif italic:
            out.append(f"<em>{inline(italic, links)}</em>")
        else:
            out.append("<br>\n")
    return "".join(out) + text(source[end:])


def _cells(line: str) -> list[str]:
    line = re.sub(r"^\s*\||(?<!\\)\|\s*$", "", line)
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", line)]


def _table(lines: list[str]) -> str:
    head, *rows = [[inline(cell) for cell in _cells(line)] for line in [lines[0], *lines[2:]]]
    return table(head, [row + [""] * (len(head) - len(row)) for row in rows])


def _read_items(lines: list[str], n: int) -> tuple[list[tuple[int, str, str]], int]:
    """The items of the list that starts at line n, as (indent, number or "", text), and the first line after it."""
    items = []
    while n < len(lines) and not _RULE.match(lines[n]):
        item = _ITEM.match(lines[n])
        if item:
            items.append((len(item[1]), item[3] or "", item[4]))
        elif not lines[n].strip():  # an empty line ends the list, unless the next line still belongs to it
            following = lines[n + 1] if n + 1 < len(lines) else ""
            if not (_ITEM.match(following) or following.startswith("  ")):
                break
        elif _starts_block(lines, n):
            break
        else:  # the item before it goes on
            indent, start, words = items[-1]
            items[-1] = (indent, start, words + ("\n" if lines[n - 1].strip() else "  \n") + lines[n].strip())
        n += 1
    return items, n


def _list(items: list[tuple[int, str, str]]) -> str:
    """The HTML of these items. An item with a larger indent than the first one goes into the nested list of the item
    before it."""
    base, out, open_tag = items[0][0], [], ""
    n = 0
    while n < len(items):
        _, start, words = items[n]
        nested = n + 1
        while nested < len(items) and items[nested][0] >= base + 2:
            nested += 1
        tag = "ol" if start else "ul"
        if tag != open_tag:
            out.append((f"</{open_tag}>" if open_tag else "") + (f'<ol start="{int(start)}">' if start else "<ul>"))
            open_tag = tag
        inner = [(0, number, line) for _, number, line in items[n + 1:nested]]
        out.append(f"<li>{inline(words)}{_list(inner) if inner else ''}</li>")
        n = nested
    return "".join(out) + f"</{open_tag}>"


def _starts_block(lines: list[str], n: int) -> bool:
    """Whether line n ends the paragraph before it. A number other than 1 does not start a list there, because it may
    be the end of a sentence, such as "in 2027."."""
    item = _ITEM.match(lines[n])
    return bool(not lines[n].strip() or _HEADING.match(lines[n]) or _FENCE.match(lines[n]) or _RULE.match(lines[n])
                or (item and item[3] in (None, "1")) or _is_table(lines, n))


def _is_table(lines: list[str], n: int) -> bool:
    return "|" in lines[n] and n + 1 < len(lines) and "|" in lines[n + 1] and bool(_TABLE_LINE.match(lines[n + 1]))


def to_html(source: str, top: int = 1) -> str:
    """The HTML of a whole document. `top` is the level of its largest heading on the page."""
    lines, out, n = source.replace("\t", "    ").splitlines(), [], 0
    while n < len(lines):
        first = n
        if not lines[n].strip():
            n += 1
        elif _FENCE.match(lines[n]):
            n += 1
            while n < len(lines) and not _FENCE.match(lines[n]):
                n += 1
            out.append("<pre><code>" + text("\n".join(lines[first + 1:n])) + "</code></pre>")
            n += 1
        elif m := _HEADING.match(lines[n]):
            level = min(len(m[1]) + top - 1, 6)
            out.append(f"<h{level}>{inline(m[2])}</h{level}>")
            n += 1
        elif _RULE.match(lines[n]):
            out.append("<hr>")
            n += 1
        elif _is_table(lines, n):
            n += 2
            while n < len(lines) and "|" in lines[n]:
                n += 1
            out.append(_table(lines[first:n]))
        elif _ITEM.match(lines[n]):
            items, n = _read_items(lines, n)
            out.append(_list(items))
        else:
            n += 1
            while n < len(lines) and not _starts_block(lines, n):
                n += 1
            paragraph = re.sub(r"(?m)^ +", "", "\n".join(lines[first:n])).rstrip()
            out.append(f"<p>{inline(paragraph)}</p>")
    return "\n".join(out)
