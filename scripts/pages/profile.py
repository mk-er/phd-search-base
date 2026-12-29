"""results/profile.html: who each person is and what they look for. The decision is "is this right?"."""
from __future__ import annotations

from pages.markdown import to_html
from pages.style import page, text


def render(people: dict[str, str], profiles: dict[str, list[str]], together: str = "") -> str:
    """`people` maps keys to names, and `profiles` maps the same keys to the Markdown of each person's profile.
    `together` is the Markdown of what they need as a household. It gets a card of its own, before the others."""
    out = ["<p><strong>Read this page, and tell your agent what is wrong or missing.</strong></p>"]
    if together.strip():
        heading = "" if together.lstrip().startswith("# ") else "<h2>What you need together</h2>"
        out.append(f'<section class="card">{heading}{to_html(together, top=2)}</section>')
    for key, name in people.items():
        documents = [d for d in profiles.get(key, []) if d.strip()]
        out.append('<section class="card">')
        if not documents or not documents[0].lstrip().startswith("# "):
            out.append(f"<h2>{text(name)}</h2>")
        out += [to_html(d, top=2) for d in documents] or ["<p>There is no profile yet. The agent writes it after the interview.</p>"]
        out.append("</section>")
    return page("Profile" if len(people) == 1 else "Profiles", *out)
