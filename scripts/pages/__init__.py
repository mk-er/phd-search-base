"""The pages that a person opens to make a decision: the profile, the regions and the life check.

write_pages() reads the data files and writes the pages. The other modules get the data and return HTML, so they can be
tested without files. guides/data-files.md describes the data.
"""
from __future__ import annotations

from pathlib import Path

import repo_paths
from data_files import DataError, read_json, read_records
from pages import countries, judge, life, profile, regions, shapes


def _records(folder: Path, shape: dict, warnings: list[str]) -> dict[str, dict]:
    """The usable files of a folder. A part with the wrong form is left out, with a warning."""
    records = {}
    for key, record in read_records(folder, warnings).items():
        problems: list[str] = []
        records[key] = shapes.fitting(record, shape, "", problems)
        warnings += [f"{folder.name}/{key}.json: {problem}. This part is left out until somebody repairs it." for problem in problems]
    return records


def _limits(root: Path) -> dict:
    """The limits of the person. A mistake here is an error, because a page without a limit would say that it holds."""
    limits, problems = read_json(root / repo_paths.LIMITS, {}), []
    limits = shapes.fitting(limits, shapes.LIMITS, "", problems)
    if problems:
        raise DataError(f"{repo_paths.LIMITS}: {'; '.join(problems)}")
    return limits or {}


def _profiles(root: Path, people: dict[str, dict]) -> dict[str, list[str]]:
    """The Markdown of each person's profile."""
    found = {}
    for key, person in people.items():
        names = person.get("profile") or f"people/{key}/profile.md"
        paths = [root / name for name in ([names] if isinstance(names, str) else names)]
        found[key] = [path.read_text(encoding="utf-8-sig") for path in paths if path.suffix == ".md" and path.exists()]
    return found


def write_pages(root: Path, warnings: list[str] | None = None) -> list[Path]:
    """Write each page for which there is data, and give their paths. A page that exists is always written again, so
    that it never shows what is no longer true. Nothing is removed.

    A mistake in one file stops only what depends on it. `warnings` gets a sentence for each mistake."""
    root, warnings, written = Path(root), [] if warnings is None else warnings, []
    try:
        settings = read_json(root / repo_paths.SETTINGS, {})
        people = settings.get("people") or {}
        names = {key: str(person.get("name") or key) for key, person in people.items()}
    except (DataError, AttributeError) as error:  # without the people, every page would be wrong
        warnings.append(f"No page was written, because {repo_paths.SETTINGS} cannot be used: {error}")
        return []
    all_regions = _records(root / repo_paths.REGIONS, shapes.REGION, warnings)
    professors = list(_records(root / repo_paths.PROFESSORS, shapes.PROFESSOR, warnings).values())

    def profile_page() -> tuple[object, str]:
        profiles = _profiles(root, people)
        together = root / "people/together.md"
        return any(profiles.values()), profile.render(names, profiles, together.read_text(encoding="utf-8-sig") if together.exists() else "")

    def regions_page() -> tuple[object, str]:
        limits = _limits(root)
        warnings.extend(countries.doubts(all_regions, limits))
        return all_regions or professors, regions.render(all_regions, professors, names, limits)

    def life_page() -> tuple[object, str]:
        limits = _limits(root)
        has_data = any(judge.select(all_regions, limits, names)) or any(map(judge.is_rough, all_regions.values()))
        return has_data, life.render(all_regions, limits, names, settings.get("others") or [], professors)

    for name, build in ((repo_paths.PROFILE_PAGE, profile_page), (repo_paths.REGIONS_PAGE, regions_page), (repo_paths.LIFE_PAGE, life_page)):
        path = root / name
        try:
            has_data, html = build()
            if has_data or path.exists():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(html, encoding="utf-8", newline="\n")
                written.append(path)
        except Exception as error:  # noqa: BLE001 - one page must not stop the others, whatever is wrong with it
            old = " The page still shows what it showed before." if path.exists() else ""
            warnings.append(f"{name} was not written: {type(error).__name__}: {error}.{old}")
    return written
