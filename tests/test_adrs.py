"""Keep the decision records consistent: every ADR file is indexed and has a status."""

import re
from pathlib import Path

ADR_DIR = Path(__file__).resolve().parent.parent / "docs" / "adr"
ADR_FILE = re.compile(r"^(\d{3})-[a-z0-9-]+\.md$")


def adr_files() -> list[Path]:
    return sorted(p for p in ADR_DIR.iterdir() if ADR_FILE.match(p.name))


def test_numbers_are_sequential():
    numbers = [int(ADR_FILE.match(p.name).group(1)) for p in adr_files()]
    assert numbers == list(range(1, len(numbers) + 1))


def test_each_adr_has_matching_title_and_status():
    for path in adr_files():
        number = path.name[:3]
        text = path.read_text(encoding="utf-8")
        assert text.startswith(f"# ADR {number}: "), path.name
        status = re.search(r"^- \*\*Status:\*\* (Proposed|Accepted|Superseded)", text, re.M)
        assert status, path.name


def test_index_links_every_adr():
    index = (ADR_DIR / "README.md").read_text(encoding="utf-8")
    for path in adr_files():
        assert f"]({path.name})" in index, f"{path.name} missing from docs/adr/README.md"


def test_readme_links_every_adr():
    readme = (ADR_DIR.parent.parent / "README.md").read_text(encoding="utf-8")
    for path in adr_files():
        assert f"(docs/adr/{path.name})" in readme, f"{path.name} missing from README.md"
