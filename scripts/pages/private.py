"""Does a page show something that the person wants to keep off the pages?

People show their pages to others, and somebody may look over their shoulder. Reasons that are private stay in
people/<key>/interview.md. The words that would give them away stand in "never_show" in people/settings.json. This check
finds them on the pages, also in the address of a link. It cannot understand a sentence, so the agent still reads every
page with the eyes of a stranger before the person sees it.
"""
from __future__ import annotations

import html
import re
from pathlib import Path

import repo_paths
from data_files import read_json


def _ours(root: Path) -> dict[str, str]:
    """What agents wrote for people to read. The table of posts is not searched as a whole, because an advert may use any word."""
    without_style = lambda page: re.sub(r"<(style|script)\b.*?</\1>", "", page, flags=re.S)
    texts = {name: html.unescape(without_style((root / name).read_text(encoding="utf-8"))) for name in (repo_paths.PROFILE_PAGE, repo_paths.REGIONS_PAGE, repo_paths.LIFE_PAGE)
             if (root / name).exists()}
    grades = (read_json(root / repo_paths.POSTS / "grades.json") or {}).get("grades") or {}
    marks = (read_json(root / repo_paths.POSTS / "marks.json") or {}).get("marks") or {}
    texts.update({f"the grade of {key}": " ".join(map(str, [g.get("reason"), g.get("display_title"), g.get("start_text"), *(g.get("problems") or [])])) for key, g in grades.items()})
    texts.update({f"the mark of {key}": str(m.get("note")) for key, m in marks.items()})
    return texts


def shown(root: Path) -> list[str]:
    """A sentence for each private word that a page shows. "child" also finds "children" and "childcare"."""
    words = [str(word).strip() for word in (read_json(root / repo_paths.SETTINGS) or {}).get("never_show") or [] if str(word).strip()]
    if not words:
        return []
    return [f"PRIVATE: {name} shows \"{word}\", which is in never_show in people/settings.json. Change the data before the person opens or shows the page"
            for name, text in _ours(root).items() for word in words if re.search(rf"(?<!\w){re.escape(word)}", text, re.I)]
