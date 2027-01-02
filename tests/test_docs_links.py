"""Relative links, images and anchors of the documentation lead somewhere."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
PAGES = ["README.md", "CHANGELOG.md", "tools/readme_figures/README.md", "docs/METHOD.md", "docs/DATA.md", "docs/CONFIG.md",
         "docs/RAW_DOWNLOAD.md", "docs/GEMEINDE_CONTROLS.md", "docs/RELEASES.md", "docs/EARLIER_ATTEMPTS.md",
         "docs/HOW_IT_WORKS.md", "docs/RESULTS.md", "docs/USAGE.md", "docs/regional-estimates.md"]


def _prose(page: Path) -> str:
    return re.sub(r"```.*?```", "", page.read_text(encoding="utf-8"), flags=re.DOTALL)


def _anchors(page: Path) -> set[str]:
    """Anchors as GitHub builds them from the headings."""
    found: dict[str, int] = {}
    anchors = set(re.findall(r'(?:id|name)="([^"]+)"', _prose(page)))
    for heading in re.findall(r"^#+ +(.+?) *$", _prose(page), flags=re.MULTILINE):
        words = re.sub(r"\[([^]]*)\]\([^)]*\)", r"\1", heading).lower()
        anchor = re.sub(r"[^\w\- ]", "", words).replace(" ", "-")
        count = found[anchor] = found.get(anchor, -1) + 1
        anchors.add(f"{anchor}-{count}" if count else anchor)
    return anchors


@pytest.mark.parametrize("name", PAGES)
def test_links_lead_somewhere(name):
    page = ROOT / name
    text = _prose(page)
    links = re.findall(r"\]\(([^)\s]+)\)", text) + re.findall(r'(?:src|srcset|href)="([^"]+)"', text)
    broken = []
    for link in links:
        if re.match(r"[a-z]+:", link):
            continue
        path, _, anchor = link.partition("#")
        target = (page.parent / path).resolve() if path else page
        if not target.exists() or (anchor and target.suffix == ".md" and anchor not in _anchors(target)):
            broken.append(link)
    assert not broken
