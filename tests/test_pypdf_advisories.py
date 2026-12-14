from __future__ import annotations

import importlib.util
import io
import json
import re
import time
import tomllib
import urllib.error
import urllib.request
from email.message import Message
from pathlib import Path
from typing import Any

import pytest
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.version import Version

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "check_pypdf_advisories.py"
SPEC = importlib.util.spec_from_file_location("check_pypdf_advisories", SCRIPT_PATH)
assert SPEC and SPEC.loader
advisories = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(advisories)

# Synthetic identifiers: the GHSA alphabet has no "a", "e", "s" or "t", so none of them can exist.
AFFECTING = "GHSA-test-aaaa-0001"
SECOND = "GHSA-test-aaaa-0002"
FIXED_EARLIER = "GHSA-test-aaaa-0003"
NEXT_PAGE = "https://api.github.com/repositories/1/security-advisories?state=published&per_page=100&after=Y3Vyc29y"
TOKEN = "synthetisches-token"


def _advisory(
    ghsa_id: str,
    version_range: str | None,
    *,
    package: str | None = "pypdf",
    summary: str = "Synthetic advisory",
    published: str = "2026-12-01T10:00:00Z",
    state: str = "published",
) -> dict[str, Any]:
    """Build one record with the field structure of GET /repos/{owner}/{repo}/security-advisories."""

    return {
        "ghsa_id": ghsa_id,
        "cve_id": None,
        "url": f"https://api.github.com/repos/py-pdf/pypdf/security-advisories/{ghsa_id}",
        "html_url": f"https://github.com/py-pdf/pypdf/security/advisories/{ghsa_id}",
        "summary": summary,
        "description": "### Impact\r\n\r\nSynthetic record for the regression tests.",
        "severity": "medium",
        "author": None,
        "publisher": None,
        "identifiers": [{"value": ghsa_id, "type": "GHSA"}],
        "state": state,
        "created_at": None,
        "updated_at": published,
        "published_at": published,
        "closed_at": None,
        "withdrawn_at": None,
        "submission": None,
        "vulnerabilities": [
            {
                "package": None if package is None else {"ecosystem": "pip", "name": package},
                "vulnerable_version_range": version_range,
                "patched_versions": "",
                "vulnerable_functions": [],
            }
        ],
        "cvss_severities": {"cvss_v3": None, "cvss_v4": None},
        "cwes": [{"cwe_id": "CWE-400", "name": "Uncontrolled Resource Consumption"}],
        "cwe_ids": ["CWE-400"],
        "credits": [],
        "credits_detailed": [],
        "collaborating_users": None,
        "collaborating_teams": None,
        "private_fork": None,
    }


def _review(ghsa_id: str, *, pypdf_version: str = "7.4.0", **changes: str) -> dict[str, str]:
    entry = {
        "ghsa_id": ghsa_id,
        "pypdf_version": pypdf_version,
        "assessment": "nicht auf dem Lesepfad",
        "reason": "Betrifft Seitenlabels; app/source.py ruft sie nicht ab.",
        "reviewed_on": "2026-12-14",
    }
    entry.update(changes)
    return entry


class _Response:
    def __init__(self, payload: Any, *, link: str | None = None, status: int = 200) -> None:
        self._body = payload if isinstance(payload, bytes) else json.dumps(payload).encode("utf-8")
        self.status = status
        self.headers = Message()
        if link is not None:
            self.headers["Link"] = link

    def read(self, amount: int = -1) -> bytes:
        return self._body if amount < 0 else self._body[:amount]

    def __enter__(self) -> _Response:
        return self

    def __exit__(self, *exc_info: object) -> None:
        return None


class _Opener:
    """Scripted stand-in for the urllib opener: an exception is raised, anything else is returned."""

    def __init__(self, *steps: Any) -> None:
        self.steps = list(steps)
        self.requests: list[urllib.request.Request] = []

    def open(self, request: urllib.request.Request, timeout: float) -> Any:
        assert timeout == advisories.REQUEST_TIMEOUT_SECONDS
        self.requests.append(request)
        step = self.steps.pop(0)
        if isinstance(step, BaseException):
            raise step
        return step


def _http_error(status: int, *, message: str = "", headers: dict[str, str] | None = None) -> urllib.error.HTTPError:
    response_headers = Message()
    for name, value in (headers or {}).items():
        response_headers[name] = value
    body = json.dumps({"message": message}).encode("utf-8") if message else b""
    return urllib.error.HTTPError(advisories.ADVISORIES_URL, status, "synthetic", response_headers, io.BytesIO(body))


@pytest.fixture
def pauses(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Record the waiting times between attempts instead of sleeping."""

    recorded: list[float] = []
    monkeypatch.setattr(time, "sleep", recorded.append)
    return recorded


def _run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *steps: Any,
    locked: str = "7.4.0",
    lower_bound: str = "7.4.0",
    reviewed: tuple[dict[str, str], ...] = (),
    arguments: tuple[str, ...] = (),
    token: str | None = None,
    minimum: int | None = 1,
) -> tuple[int, _Opener]:
    """Run the script against synthetic project files and scripted API answers."""

    lock = tmp_path / "requirements-release.txt"
    lock.write_text(
        f"packaging==26.2 --hash=sha256:{'a' * 64}\npypdf=={locked} --hash=sha256:{'b' * 64}\n",
        encoding="utf-8",
    )
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        f'[project]\nname = "beispiel"\ndependencies = ["lxml>=5.3,<7", "pypdf>={lower_bound},<8"]\n',
        encoding="utf-8",
    )
    reviewed_file = tmp_path / "pypdf-advisories-reviewed.json"
    reviewed_file.write_text(json.dumps({"schema_version": 1, "reviewed": list(reviewed)}), encoding="utf-8")
    opener = _Opener(*steps)
    monkeypatch.setattr(advisories, "WINDOWS_LOCK", lock)
    monkeypatch.setattr(advisories, "PYPROJECT", pyproject)
    monkeypatch.setattr(advisories, "REVIEWED_FILE", reviewed_file)
    monkeypatch.setattr(advisories, "_OPENER", opener)
    if minimum is not None:
        monkeypatch.setattr(advisories, "MIN_EXPECTED_ADVISORIES", minimum)
    if token is None:
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    else:
        monkeypatch.setenv("GITHUB_TOKEN", token)
    return advisories.main(list(arguments)), opener


@pytest.mark.parametrize(
    ("version_range", "version", "expected"),
    [
        ("< 7.4.0", "7.3.1", True),
        ("< 7.4.0", "7.4.0", False),
        ("<= 7.4.0", "7.4.0", True),
        ("<= 7.4.0", "7.4.1", False),
        ("<=3.8.1", "3.8.1", True),
        ("> 7.0.0", "7.0.0", False),
        ("> 7.0.0", "7.0.1", True),
        (">= 7.1.0", "7.1.0", True),
        (">= 7.1.0", "7.0.9", False),
        ("= 7.1.0", "7.1.0", True),
        ("= 7.1.0", "7.1.1", False),
        ("== 7.1.0", "7.1.0", True),
        (">= 3.7.0, <= 3.16.4", "3.7.0", True),
        (">= 3.7.0, <= 3.16.4", "3.16.4", True),
        (">= 3.7.0, <= 3.16.4", "3.16.5", False),
        (">=3.7.0,<=3.16.4", "3.6.9", False),
        (">= 7.0.0, < 7.1.1", "7.1.0", True),
        (">= 7.0.0, < 7.1.1", "7.1.1", False),
        (">= 7.1.0, <= 7.1.0", "7.1.0", True),
        # Segments compare as numbers, not as text.
        ("< 7.10.0", "7.9.0", True),
        ("< 7.9.0", "7.10.0", False),
        # Trailing zeros do not create a different version.
        ("= 7.4", "7.4.0", True),
        ("< 7.4", "7.4.0", False),
        ("< 7.4.0.1", "7.4", True),
    ],
)
def test_version_range_evaluation_covers_the_forms_found_in_advisories(
    version_range: str, version: str, expected: bool
) -> None:
    assert advisories.range_contains(version_range, advisories.parse_version(version)) is expected


@pytest.mark.parametrize(
    "version_range",
    [
        "",
        " ",
        "7.4.0",
        "<",
        "all versions",
        "< 7.4.0rc1",
        "< 7.4.0.post1",
        "< v7.4.0",
        "< 7.*",
        "< 7..4",
        "< 7.4.",
        "< ７.４.０",
        "< 1234567890",
        "~= 7.1",
        "!= 7.1.0",
        "=< 7.4.0",
        "<< 7.4.0",
        "PyPDF2==2.10.5",
        "< 7.4.0,",
        ">= 7.0.0 < 7.4.0",
        "< 7.4.0 || >= 8.0.0",
        "< 7.4.0\n>= 8.0.0",
        # Two bounds are only read as "lower bound, upper bound" with a non-empty range between them.
        "< 7.4.0, < 8.0.0",
        "< 7.4.0, >= 7.0.0",
        "= 7.1.0, = 7.2.0",
        ">= 8.0.0, < 7.0.0",
        ">= 7.0.0, < 7.0.0",
        "> 7.0.0, <= 7.0.0",
        ">= 6.0.0, < 6.1.3, >= 7.0.0",
    ],
)
def test_unknown_version_range_forms_are_rejected_instead_of_guessed(version_range: str) -> None:
    with pytest.raises(advisories.RangeFormError):
        advisories.range_contains(version_range, advisories.parse_version("7.4.0"))


def test_version_range_evaluation_agrees_with_packaging_for_plain_release_versions() -> None:
    versions = [
        *("0", "1.27.8", "3.7.0", "3.16.4", "3.16.5", "6.21.4", "7", "7.0", "7.0.0", "7.0.1", "7.1.0", "7.1.1"),
        *("7.3.1", "7.4", "7.4.0", "7.4.0.1", "7.4.1", "7.9.0", "7.10.0", "8.0.0", "10.0"),
    ]
    ranges = [
        *("< 7.4.0", "<= 7.4.0", "<=3.8.1", "> 7.0.0", ">= 7.1.0", "= 7.1.0", "== 7.4", "< 7.10.0", "< 7.9.0"),
        *(">= 3.7.0, <= 3.16.4", ">=3.7.0,<=3.16.4", ">= 7.0.0, < 7.1.1", "> 7.0.0, <= 7.4.0"),
    ]

    for version_range in ranges:
        specifier = SpecifierSet(re.sub(r"(?<![<>=])=(?!=)", "==", version_range).replace(" ", ""))
        for version in versions:
            assert advisories.range_contains(version_range, advisories.parse_version(version)) is (
                Version(version) in specifier
            ), (version_range, version)


def test_repository_lock_and_project_metadata_yield_the_checked_versions() -> None:
    locked = advisories.read_locked_version(advisories.WINDOWS_LOCK)
    lower_bound = advisories.read_lower_bound(advisories.PYPROJECT)

    project = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    requirement = next(
        Requirement(value) for value in project["project"]["dependencies"] if Requirement(value).name == "pypdf"
    )
    assert f"pypdf=={locked} --hash=sha256:" in advisories.WINDOWS_LOCK.read_text(encoding="utf-8")
    assert {str(clause) for clause in requirement.specifier if clause.operator == ">="} == {f">={lower_bound}"}
    checked = advisories.checked_versions(locked, lower_bound)
    assert checked[0].text == locked
    assert {version.text for version in checked} == {locked, lower_bound}


def test_checked_versions_name_lock_and_lower_bound_separately_when_they_differ() -> None:
    same = advisories.checked_versions("7.4.0", "7.4")
    different = advisories.checked_versions("7.4.0", "7.1.0")

    assert [(version.text, version.origin) for version in same] == [
        ("7.4.0", "Windows-Lock und Untergrenze aus pyproject.toml")
    ]
    assert [(version.text, version.origin) for version in different] == [
        ("7.4.0", "Windows-Lock"),
        ("7.1.0", "Untergrenze aus pyproject.toml"),
    ]
    with pytest.raises(advisories.AdvisoryCheckError, match="liegt über"):
        advisories.checked_versions("7.1.0", "7.4.0")
    with pytest.raises(advisories.AdvisoryCheckError, match="Zahlen und Punkten"):
        advisories.checked_versions("7.4.0rc1", "7.1.0")


@pytest.mark.parametrize(
    "content",
    [
        "",
        f"pypdf>=7.4.0 --hash=sha256:{'b' * 64}\n",
        "pypdf==7.4.0\n",
        f"pypdf==7.4.0 --hash=sha256:{'b' * 64}\npypdf==7.4.1 --hash=sha256:{'c' * 64}\n",
        f"pypdf2==3.0.1 --hash=sha256:{'b' * 64}\n",
    ],
)
def test_windows_lock_without_exactly_one_pinned_pypdf_line_is_an_error(tmp_path: Path, content: str) -> None:
    lock = tmp_path / "requirements-release.txt"
    lock.write_text(content, encoding="utf-8")

    with pytest.raises(advisories.AdvisoryCheckError, match="genau eine Zeile"):
        advisories.read_locked_version(lock)
    with pytest.raises(advisories.AdvisoryCheckError, match="nicht lesbar"):
        advisories.read_locked_version(tmp_path / "fehlt.txt")


@pytest.mark.parametrize(
    ("dependencies", "expected"),
    [
        ('["pypdf>=7.4.0,<8"]', "7.4.0"),
        ('["lxml>=5.3,<7", "PyPDF >= 7.4.0, < 8"]', "7.4.0"),
        ("[\"pypdf[crypto]>=7.4.0,<8; python_version >= '3.11'\"]", "7.4.0"),
        ('["pypdf==7.4.0"]', "7.4.0"),
        # Another distribution whose name merely starts with "pypdf" is not pypdf.
        ('["pypdf2>=3", "pypdf>=7.4.0"]', "7.4.0"),
        ('["pypdf-tools>=1", "pypdf>=7.4.0"]', "7.4.0"),
    ],
)
def test_lower_bound_is_read_from_the_project_dependencies(tmp_path: Path, dependencies: str, expected: str) -> None:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(f"[project]\ndependencies = {dependencies}\n", encoding="utf-8")

    assert advisories.read_lower_bound(pyproject) == expected


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("[project]\ndependencies = [\n", "keine lesbare Liste"),
        ("[tool.beispiel]\nwert = 1\n", "keine lesbare Liste"),
        ('[project]\ndependencies = "pypdf>=7.4.0"\n', "genau einmal"),
        ('[project]\ndependencies = ["lxml>=5.3"]\n', "genau einmal"),
        ('[project]\ndependencies = ["pypdf"]\n', "genau einmal"),
        ('[project]\ndependencies = ["pypdf<8"]\n', "genau einmal"),
        ('[project]\ndependencies = ["pypdf~=7.4"]\n', "genau einmal"),
        ('[project]\ndependencies = ["pypdf>=7.4.0,==7.4.1"]\n', "genau einmal"),
        ('[project]\ndependencies = ["pypdf>=7.1.0", "pypdf>=7.4.0"]\n', "genau einmal"),
        ('[project]\ndependencies = ["pypdf @ https://example.test/pypdf.whl"]\n', "genau einmal"),
    ],
)
def test_unreadable_lower_bound_is_an_error(tmp_path: Path, content: str, message: str) -> None:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(content, encoding="utf-8")

    with pytest.raises(advisories.AdvisoryCheckError, match=message):
        advisories.read_lower_bound(pyproject)
    with pytest.raises(advisories.AdvisoryCheckError, match="nicht lesbar"):
        advisories.read_lower_bound(tmp_path / "fehlt.toml")


def test_repository_review_entries_are_valid_and_bound_to_the_locked_pypdf_version() -> None:
    """Offline guard: raising pypdf without revisiting the acknowledged advisories fails here."""

    locked = advisories.read_locked_version(advisories.WINDOWS_LOCK)
    outdated = [
        review.ghsa_id
        for review in advisories.load_reviews(advisories.REVIEWED_FILE)
        if advisories.parse_version(review.pypdf_version) != advisories.parse_version(locked)
    ]

    assert outdated == [], (
        f"packaging/pypdf-advisories-reviewed.json enthält Quittungen für eine andere Version als das gesperrte "
        f"pypdf {locked}. Einträge entfernen; betrifft ein Hinweis auch {locked}, neu bewerten und neu eintragen."
    )


def test_review_file_accepts_a_complete_entry(tmp_path: Path) -> None:
    path = tmp_path / "reviewed.json"
    path.write_text(json.dumps({"schema_version": 1, "reviewed": [_review(AFFECTING)]}), encoding="utf-8")

    assert advisories.load_reviews(path) == [
        advisories.Review(
            ghsa_id=AFFECTING,
            pypdf_version="7.4.0",
            assessment="nicht auf dem Lesepfad",
            reason="Betrifft Seitenlabels; app/source.py ruft sie nicht ab.",
            reviewed_on="2026-12-14",
        )
    ]


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ("kein JSON", "kein gültiges JSON"),
        ([], "schema_version"),
        ({"schema_version": 2, "reviewed": []}, "schema_version"),
        ({"schema_version": True, "reviewed": []}, "schema_version"),
        ({"schema_version": 1, "reviewed": {}}, "schema_version"),
        ({"schema_version": 1, "reviewed": [], "ignored": []}, "schema_version"),
        ({"schema_version": 1, "reviewed": ["GHSA-test-aaaa-0001"]}, "genau die Textfelder"),
        ({"schema_version": 1, "reviewed": [{"ghsa_id": AFFECTING}]}, "genau die Textfelder"),
        ({"schema_version": 1, "reviewed": [{**_review(AFFECTING), "note": "x"}]}, "genau die Textfelder"),
        ({"schema_version": 1, "reviewed": [{**_review(AFFECTING), "reviewed_on": 20261214}]}, "genau die Textfelder"),
        ({"schema_version": 1, "reviewed": [_review("CVE-2026-0001")]}, "keine GHSA-Kennung"),
        ({"schema_version": 1, "reviewed": [_review(AFFECTING), _review(AFFECTING)]}, "mehrfach"),
        ({"schema_version": 1, "reviewed": [_review(AFFECTING, pypdf_version="7.4.0rc1")]}, "Zahlen und Punkten"),
        ({"schema_version": 1, "reviewed": [_review(AFFECTING, assessment="Risiko akzeptiert")]}, "nur 'nicht auf dem"),
        ({"schema_version": 1, "reviewed": [_review(AFFECTING, assessment="auf dem Lesepfad")]}, "nur 'nicht auf dem"),
        ({"schema_version": 1, "reviewed": [_review(AFFECTING, reason="  ")]}, "Begründung fehlt"),
        ({"schema_version": 1, "reviewed": [_review(AFFECTING, reviewed_on="14.12.2026")]}, "JJJJ-MM-TT"),
        ({"schema_version": 1, "reviewed": [_review(AFFECTING, reviewed_on="2026-02-30")]}, "JJJJ-MM-TT"),
        ({"schema_version": 1, "reviewed": [_review(AFFECTING, reviewed_on="20261214")]}, "JJJJ-MM-TT"),
    ],
)
def test_review_file_with_unexpected_content_is_an_error(tmp_path: Path, payload: Any, message: str) -> None:
    path = tmp_path / "reviewed.json"
    path.write_text(payload if isinstance(payload, str) else json.dumps(payload), encoding="utf-8")

    with pytest.raises(advisories.AdvisoryCheckError, match=message):
        advisories.load_reviews(path)
    with pytest.raises(advisories.AdvisoryCheckError, match="nicht lesbar"):
        advisories.load_reviews(tmp_path / "fehlt.json")


def test_advisory_for_the_locked_version_fails_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    page = [
        _advisory(AFFECTING, "< 7.4.1", summary="Synthetic memory usage", published="2026-12-10T08:00:00Z"),
        _advisory(FIXED_EARLIER, "< 7.4.0"),
    ]

    exit_code, opener = _run(tmp_path, monkeypatch, _Response(page))

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_FINDINGS == 1
    assert "Geprüft: pypdf 7.4.0 (Windows-Lock und Untergrenze aus pyproject.toml)" in output.out
    assert "Veröffentlichte Hinweise: 2" in output.out
    assert "Offen (1): betreffen die geprüfte Version und sind nicht bewertet" in output.out
    assert f"  {AFFECTING}  2026-12-10  < 7.4.1  Synthetic memory usage" in output.out
    assert FIXED_EARLIER not in output.out
    assert "Ergebnis: 1 offener Hinweis." in output.out
    assert "https://github.com/py-pdf/pypdf/security/advisories/<GHSA-Kennung>" in output.out
    assert "Lesepfad von app/source.py" in output.out
    assert output.err == ""
    assert len(opener.requests) == 1


def test_no_advisory_for_the_locked_version_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    page = [_advisory(FIXED_EARLIER, "< 7.4.0"), _advisory(SECOND, ">= 3.7.0, <= 3.16.4")]

    exit_code, _ = _run(tmp_path, monkeypatch, _Response(page))

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_OK == 0
    assert "Ergebnis: Kein veröffentlichter Hinweis betrifft eine geprüfte Version." in output.out
    assert "Offen" not in output.out
    assert output.err == ""


def test_acknowledged_advisory_passes_and_stays_visible(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code, _ = _run(
        tmp_path, monkeypatch, _Response([_advisory(AFFECTING, "< 7.4.1")]), reviewed=(_review(AFFECTING),)
    )

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_OK
    assert "Quittiert (1): bewertet als 'nicht auf dem Lesepfad'" in output.out
    assert f"  {AFFECTING}  2026-12-01  < 7.4.1  Synthetic advisory" in output.out
    assert "    2026-12-14: Betrifft Seitenlabels; app/source.py ruft sie nicht ab." in output.out
    assert "Ergebnis: keine offenen Hinweise; 1 quittierter Hinweis betrifft die geprüfte Version weiterhin." in (
        output.out
    )
    assert "Offen" not in output.out


def test_one_unreviewed_advisory_next_to_an_acknowledged_one_still_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    page = [_advisory(AFFECTING, "< 7.4.1"), _advisory(SECOND, "<= 7.4.0")]

    exit_code, _ = _run(tmp_path, monkeypatch, _Response(page), reviewed=(_review(AFFECTING),))

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_FINDINGS
    assert "Offen (1)" in output.out
    assert "Quittiert (1)" in output.out
    assert "Ergebnis: 1 offener Hinweis." in output.out


def test_stale_review_entries_fail_the_run_and_name_their_cause(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    page = [_advisory(FIXED_EARLIER, "< 7.4.0"), _advisory(AFFECTING, "< 7.4.1")]
    reviewed = (
        _review(FIXED_EARLIER),
        _review(SECOND),
        _review(AFFECTING, pypdf_version="7.3.1"),
    )

    exit_code, _ = _run(tmp_path, monkeypatch, _Response(page), reviewed=reviewed)

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_FINDINGS
    assert "Veraltete Quittungen (3): aus " in output.out
    assert "entfernen oder neu bewerten" in output.out
    assert f"  {FIXED_EARLIER}: betrifft keine geprüfte Version mehr" in output.out
    assert f"  {SECOND}: steht nicht mehr unter den veröffentlichten Hinweisen" in output.out
    assert f"  {AFFECTING}: für pypdf 7.3.1 bewertet, geprüft wird pypdf 7.4.0" in output.out
    # An entry for another pypdf version does not acknowledge the advisory for the locked one.
    assert "Offen (1)" in output.out
    assert "Quittiert" not in output.out
    assert "Ergebnis: 1 offener Hinweis, 3 veraltete Quittungen." in output.out


def test_stale_review_entry_alone_fails_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code, _ = _run(
        tmp_path, monkeypatch, _Response([_advisory(FIXED_EARLIER, "< 7.4.0")]), reviewed=(_review(FIXED_EARLIER),)
    )

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_FINDINGS
    assert "Ergebnis: 1 veraltete Quittung." in output.out
    assert "Offen" not in output.out


@pytest.mark.parametrize(
    ("version_range", "shown"),
    [
        ("< 7.4.0rc1", "< 7.4.0rc1"),
        ("all versions", "all versions"),
        ("< 7.4.0, < 8.0.0", "< 7.4.0, < 8.0.0"),
        ("", "ohne Versionsangabe"),
        (None, "ohne Versionsangabe"),
    ],
)
def test_version_range_that_cannot_be_evaluated_counts_as_affected(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    version_range: str | None,
    shown: str,
) -> None:
    exit_code, _ = _run(tmp_path, monkeypatch, _Response([_advisory(AFFECTING, version_range)]))

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_FINDINGS
    assert f"  {AFFECTING}  2026-12-01  {shown}  Synthetic advisory" in output.out
    assert "[Versionsbereich nicht auswertbar, gilt als betroffen]" in output.out
    assert "Ergebnis: 1 offener Hinweis." in output.out


def test_advisory_without_any_version_information_counts_as_affected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    without_list = _advisory(AFFECTING, "< 1.0.0")
    without_list["vulnerabilities"] = None
    empty_list = _advisory(SECOND, "< 1.0.0")
    empty_list["vulnerabilities"] = []

    exit_code, _ = _run(tmp_path, monkeypatch, _Response([without_list, empty_list]))

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_FINDINGS
    assert "Offen (2)" in output.out
    assert output.out.count("ohne Versionsangabe") == 2


def test_unreadable_version_range_can_be_acknowledged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code, _ = _run(
        tmp_path, monkeypatch, _Response([_advisory(AFFECTING, "all versions")]), reviewed=(_review(AFFECTING),)
    )

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_OK
    assert "Quittiert (1)" in output.out
    assert "[Versionsbereich nicht auswertbar, gilt als betroffen]" in output.out


def test_only_the_known_pypdf2_entries_are_skipped_and_every_other_entry_counts_as_pypdf(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    open_ended, unreadable = sorted(advisories.PYPDF2_ADVISORIES)
    known = _advisory(open_ended, "<= 3.8.1", summary="Known PyPDF2 advisory")
    known["vulnerabilities"].append(
        {"package": {"ecosystem": "pip", "name": "PyPDF2"}, "vulnerable_version_range": ">=2.2.0"}
    )
    page = [
        known,
        _advisory(unreadable, "PyPDF2==2.10.5", package="PyPDF2", summary="Known PyPDF2 advisory"),
        # The same entries in any other advisory are not trusted to mean another distribution.
        _advisory("GHSA-test-aaaa-0004", ">=2.2.0", package="PyPDF2", summary="New entry named PyPDF2"),
        _advisory("GHSA-test-aaaa-0005", "PyPDF2==2.10.5", package="PyPDF2", summary="New unreadable entry"),
        _advisory("GHSA-test-aaaa-0006", "< 7.4.1", package="pypi", summary="Misspelled package name"),
        _advisory("GHSA-test-aaaa-0007", "< 7.4.1", package=None, summary="No package name"),
        _advisory("GHSA-test-aaaa-0008", "<=1.27.8", package="PyPDF2", summary="Range below the locked version"),
    ]

    exit_code, _ = _run(tmp_path, monkeypatch, _Response(page))

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_FINDINGS
    assert "Nicht ausgewertet: 2 Einträge für das Vorgängerpaket PyPDF2 in bekannten Hinweisen von 2023" in output.out
    assert "Offen (4)" in output.out
    for summary in ("New entry named PyPDF2", "New unreadable entry", "Misspelled package name", "No package name"):
        assert summary in output.out
    assert "Known PyPDF2 advisory" not in output.out
    assert "Range below the locked version" not in output.out


def test_known_pypdf2_advisory_is_still_evaluated_for_its_other_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    known = _advisory(sorted(advisories.PYPDF2_ADVISORIES)[0], "< 7.4.1", summary="Known advisory, other entry")
    known["vulnerabilities"].append(
        {"package": {"ecosystem": "pip", "name": "PyPDF2"}, "vulnerable_version_range": ">=2.2.0"}
    )

    exit_code, _ = _run(tmp_path, monkeypatch, _Response([known]))

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_FINDINGS
    assert "Nicht ausgewertet: 1 Eintrag für das Vorgängerpaket PyPDF2" in output.out
    assert "< 7.4.1  Known advisory, other entry" in output.out
    assert ">=2.2.0" not in output.out


def test_implausibly_short_advisory_list_is_a_technical_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert advisories.MIN_EXPECTED_ADVISORIES == 80
    records = [_advisory(f"GHSA-test-aaaa-{index:04d}", "< 7.4.0") for index in range(1, 81)]

    exit_code, _ = _run(tmp_path, monkeypatch, _Response(records[:79]), minimum=None)

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_ERROR
    assert output.out == ""
    assert "lieferte nur 79 veröffentlichte Hinweise für py-pdf/pypdf; erwartet werden mindestens 80." in output.err
    assert "gilt nicht als Entwarnung" in output.err

    exit_code, _ = _run(tmp_path, monkeypatch, _Response(records), minimum=None)

    assert exit_code == advisories.EXIT_OK
    assert "Veröffentlichte Hinweise: 80" in capsys.readouterr().out


def test_advisory_with_one_range_per_release_line_is_matched_by_any_of_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    record = _advisory(AFFECTING, ">= 6.0.0, < 6.21.5")
    record["vulnerabilities"].append(
        {"package": {"ecosystem": "pip", "name": "pypdf"}, "vulnerable_version_range": ">= 7.0.0, < 7.4.1"}
    )

    exit_code, _ = _run(tmp_path, monkeypatch, _Response([record]))

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_FINDINGS
    assert f"  {AFFECTING}  2026-12-01  >= 6.0.0, < 6.21.5; >= 7.0.0, < 7.4.1  Synthetic advisory" in output.out


def test_advisory_that_only_affects_the_lower_bound_is_reported_with_its_origin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    page = [_advisory(AFFECTING, "< 7.2.0"), _advisory(SECOND, "< 7.4.1"), _advisory(FIXED_EARLIER, "< 7.1.0")]

    exit_code, _ = _run(tmp_path, monkeypatch, _Response(page), lower_bound="7.1.0")

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_FINDINGS
    assert "Geprüft: pypdf 7.4.0 (Windows-Lock) und pypdf 7.1.0 (Untergrenze aus pyproject.toml)" in output.out
    assert "Offen (2): betreffen mindestens eine geprüfte Version und sind nicht bewertet" in output.out
    assert (
        f"{AFFECTING}  2026-12-01  < 7.2.0  Synthetic advisory  [betrifft 7.1.0 (Untergrenze aus pyproject.toml)]"
        in (output.out)
    )
    assert (
        f"{SECOND}  2026-12-01  < 7.4.1  Synthetic advisory  "
        "[betrifft 7.4.0 (Windows-Lock) und 7.1.0 (Untergrenze aus pyproject.toml)]"
    ) in output.out
    assert FIXED_EARLIER not in output.out


def test_advisory_that_only_affects_the_lower_bound_can_be_acknowledged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    exit_code, _ = _run(
        tmp_path,
        monkeypatch,
        _Response([_advisory(AFFECTING, "< 7.2.0")]),
        lower_bound="7.1.0",
        reviewed=(_review(AFFECTING),),
    )

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_OK
    assert "Quittiert (1)" in output.out
    assert "[betrifft 7.1.0 (Untergrenze aus pyproject.toml)]" in output.out
    assert "Veraltete Quittungen" not in output.out


def test_another_version_can_be_checked_before_raising_pypdf(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    page = [_advisory(AFFECTING, "< 7.4.1"), _advisory(SECOND, "< 7.5.1")]

    exit_code, _ = _run(
        tmp_path,
        monkeypatch,
        _Response(page),
        reviewed=(_review(AFFECTING), _review(SECOND)),
        arguments=("--pypdf-version", "7.5.0"),
    )

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_FINDINGS
    assert "Geprüft: pypdf 7.5.0 (Vorgabe --pypdf-version)" in output.out
    assert f"  {SECOND}  2026-12-01  < 7.5.1  Synthetic advisory" in output.out
    assert f"  {AFFECTING}: für pypdf 7.4.0 bewertet, geprüft wird pypdf 7.5.0" in output.out
    assert "Ergebnis: 1 offener Hinweis, 2 veraltete Quittungen." in output.out


def test_text_from_the_api_is_printed_as_one_harmless_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    summary = "Erste Zeile\r\n::error::Zweite Zeile ##[add-mask]GHSA \x1b[31m\u202e" + "x" * 500
    record = _advisory(AFFECTING, "< 7.4.1\n::warning::Bereich", summary=summary, published="kein Datum\n::notice::")

    exit_code, _ = _run(tmp_path, monkeypatch, _Response([record]))

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_FINDINGS
    finding = next(line for line in output.out.splitlines() if AFFECTING in line)
    assert finding.startswith(
        f"  {AFFECTING}  ohne Datum  < 7.4.1 : :warning: :Bereich  "
        "Erste Zeile : :error: :Zweite Zeile ## [add-mask]GHSA [31m xxx"
    )
    assert finding.endswith("xxx...  [Versionsbereich nicht auswertbar, gilt als betroffen]")
    assert len(finding) < 400
    # The runner reads "::command::" at the start of a line and "##[command]" anywhere in it.
    assert "::" not in output.out
    assert "##[" not in output.out
    assert all(character.isprintable() for line in output.out.splitlines() for character in line)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("::error::x", ": :error: :x"),
        (":::", ": : :"),
        ("std::vector", "std: :vector"),
        ("##[add-mask]x", "## [add-mask]x"),
        ("###[group]x", "### [group]x"),
        ("https://example.test/a#b[c]", "https://example.test/a#b[c]"),
    ],
)
def test_log_command_markers_are_broken_up(text: str, expected: str) -> None:
    assert advisories._clean(text) == expected


def test_all_pages_are_read_and_requests_carry_the_expected_headers(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    first = _Response(
        [_advisory(FIXED_EARLIER, "< 7.4.0")],
        link=f'<https://api.github.com/x?before=abc>; rel="prev", <{NEXT_PAGE}>; rel="next"',
    )
    second = _Response([_advisory(AFFECTING, "< 7.4.1")], link='<https://api.github.com/x?before=def>; rel="prev"')

    exit_code, opener = _run(tmp_path, monkeypatch, first, second)

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_FINDINGS
    assert "Veröffentlichte Hinweise: 2" in output.out
    assert AFFECTING in output.out
    assert [request.full_url for request in opener.requests] == [advisories.ADVISORIES_URL, NEXT_PAGE]
    assert advisories.ADVISORIES_URL == (
        "https://api.github.com/repos/py-pdf/pypdf/security-advisories"
        "?state=published&sort=published&direction=desc&per_page=100"
    )
    for request in opener.requests:
        assert request.get_method() == "GET"
        assert request.get_header("User-agent") == "pypdf-advisory-check"
        assert request.get_header("Accept") == "application/vnd.github+json"
        assert request.get_header("X-github-api-version") == "2026-03-10"
        assert request.get_header("Authorization") is None


def test_token_is_sent_only_as_a_header_that_is_not_forwarded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    first = _Response([_advisory(FIXED_EARLIER, "< 7.4.0")], link=f'<{NEXT_PAGE}>; rel="next"')
    second = _Response([_advisory(AFFECTING, "< 7.4.1")])

    exit_code, opener = _run(tmp_path, monkeypatch, first, second, token=f"  {TOKEN}\n")

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_FINDINGS
    for request in opener.requests:
        assert request.get_header("Authorization") == f"Bearer {TOKEN}"
        assert "Authorization" not in request.headers
        assert request.unredirected_hdrs == {"Authorization": f"Bearer {TOKEN}"}
    assert TOKEN not in output.out + output.err


@pytest.mark.parametrize(
    "token", ["erste Zeile\nzweite Zeile", "mit Leerzeichen", "nicht-ascii-\u00fc", "steuer\x1bzeichen"]
)
def test_malformed_token_is_rejected_without_being_printed_or_sent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], token: str
) -> None:
    exit_code, opener = _run(tmp_path, monkeypatch, token=token)

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_ERROR
    assert output.out == ""
    assert "GITHUB_TOKEN enthält Leerraum oder andere unzulässige Zeichen." in output.err
    assert token not in output.err
    assert opener.requests == []


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_redirects_are_reported_instead_of_followed(status: int) -> None:
    """The real opener turns a redirect into an HTTP error; following it would need the network."""

    request = urllib.request.Request(advisories.ADVISORIES_URL)
    request.add_unredirected_header("Authorization", f"Bearer {TOKEN}")
    headers = Message()
    headers["Location"] = "https://example.test/elsewhere"

    with pytest.raises(urllib.error.HTTPError) as caught:
        advisories._OPENER.error("http", request, io.BytesIO(b""), status, "synthetic", headers)

    assert caught.value.code == status
    assert caught.value.headers["Location"] == "https://example.test/elsewhere"


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (_http_error(404, message="Not Found"), "HTTP 404 auf https://api.github.com/repos/py-pdf/pypdf/"),
        (_http_error(400, message="Unsupported API version"), "(Unsupported API version)"),
        (_http_error(403, message="Resource not accessible by integration"), "HTTP 403"),
        (
            _http_error(403, message="API rate limit exceeded", headers={"x-ratelimit-remaining": "0"}),
            "Das Anfragelimit ist erschöpft; mit der Umgebungsvariable GITHUB_TOKEN gilt ein höheres Limit.",
        ),
        (
            _http_error(301, headers={"Location": "https://api.github.com/repositories/1/security-advisories"}),
            "Die Weiterleitung nach 'https://api.github.com/repositories/1/security-advisories' wird nicht verfolgt.",
        ),
    ],
)
def test_final_api_errors_are_technical_failures_without_repetition(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    pauses: list[float],
    error: urllib.error.HTTPError,
    message: str,
) -> None:
    exit_code, opener = _run(tmp_path, monkeypatch, error)

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_ERROR == 2
    assert output.out == ""
    assert "Prüfung der pypdf-Sicherheitshinweise fehlgeschlagen: Die GitHub-API antwortet mit HTTP" in output.err
    assert message in output.err
    assert "Er sagt nichts darüber aus, ob Hinweise vorliegen." in output.err
    assert "Kein veröffentlichter Hinweis" not in output.err
    assert len(opener.requests) == 1
    assert pauses == []


def test_rejected_token_is_named_without_printing_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], pauses: list[float]
) -> None:
    exit_code, _ = _run(tmp_path, monkeypatch, _http_error(401, message="Bad credentials"), token=TOKEN)

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_ERROR
    assert "HTTP 401" in output.err
    assert "(Bad credentials). Das Token aus GITHUB_TOKEN wird abgelehnt." in output.err
    assert TOKEN not in output.out + output.err
    assert pauses == []


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (_http_error(500, message="Server Error"), "HTTP 500"),
        (_http_error(429, headers={"retry-after": "60"}), "Das Anfragelimit ist erschöpft"),
        (urllib.error.URLError("synthetischer Verbindungsfehler"), "Die GitHub-API ist nicht erreichbar"),
        (TimeoutError("synthetische Zeitüberschreitung"), "synthetische Zeitüberschreitung"),
    ],
)
def test_temporary_api_errors_are_repeated_and_then_fail_the_run(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    pauses: list[float],
    error: Exception,
    message: str,
) -> None:
    exit_code, opener = _run(tmp_path, monkeypatch, error, error, error, error)

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_ERROR
    assert output.out == ""
    assert message in output.err
    assert "Aufgegeben nach 4 Versuchen." in output.err
    assert "Versuch 1 von 4 fehlgeschlagen" in output.err
    assert "Neuer Versuch in 15 Sekunden." in output.err
    assert len(opener.requests) == 4
    assert pauses == [2.0, 5.0, 15.0]


def test_temporary_api_error_followed_by_an_answer_does_not_fail_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], pauses: list[float]
) -> None:
    exit_code, opener = _run(
        tmp_path, monkeypatch, _http_error(503), _Response([_advisory(FIXED_EARLIER, "< 7.4.0")]), token=TOKEN
    )

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_OK
    assert "Ergebnis: Kein veröffentlichter Hinweis betrifft eine geprüfte Version." in output.out
    assert "Versuch 1 von 4 fehlgeschlagen: Die GitHub-API antwortet mit HTTP 503" in output.err
    assert len(opener.requests) == 2
    assert pauses == [2.0]


@pytest.mark.parametrize(
    ("steps", "message"),
    [
        ((_Response(b"<html>kein JSON</html>"),), "kein gültiges JSON"),
        ((_Response(b"\xff\xfe"),), "kein gültiges JSON"),
        ((_Response({"message": "Not Found"}),), "keine Liste von Hinweisen"),
        ((_Response([]),), "lieferte nur 0 veröffentlichte Hinweise"),
        ((_Response([_advisory(FIXED_EARLIER, "< 7.4.0")], status=206),), "unerwarteten Status 206"),
        ((_Response(["GHSA-test-aaaa-0001"]),), "kein Objekt"),
        ((_Response([{"summary": "ohne Kennung"}]),), "ohne gültige GHSA-Kennung"),
        ((_Response([_advisory("GHSA-test\n::error::", "< 7.4.1")]),), "ohne gültige GHSA-Kennung"),
        ((_Response([_advisory(AFFECTING, "< 7.4.1", state="draft")]),), "unerwarteten Zustand 'draft'"),
        ((_Response([{**_advisory(AFFECTING, "< 7.4.1"), "vulnerabilities": "< 7.4.1"}]),), "nicht die erwartete Form"),
        (
            (_Response([{**_advisory(AFFECTING, "< 7.4.1"), "vulnerabilities": ["< 7.4.1"]}]),),
            "nicht die erwartete Form",
        ),
        ((_Response([_advisory(AFFECTING, "< 7.4.0"), _advisory(AFFECTING, "< 7.4.0")]),), "mehrfach"),
        (
            (
                _Response([_advisory(AFFECTING, "< 7.4.0")], link=f'<{NEXT_PAGE}>; rel="next"'),
                _Response([_advisory(AFFECTING, "< 7.4.0")]),
            ),
            "mehrfach",
        ),
        (
            (_Response([_advisory(FIXED_EARLIER, "< 7.4.0")], link='<https://example.test/next>; rel="next"'),),
            "unerwartete Adresse",
        ),
        (
            (_Response([_advisory(FIXED_EARLIER, "< 7.4.0")], link='<http://api.github.com/next>; rel="next"'),),
            "unerwartete Adresse",
        ),
        (
            (
                _Response(
                    [_advisory(FIXED_EARLIER, "< 7.4.0")], link='<https://api.github.com@example.test/n>; rel="next"'
                ),
            ),
            "unerwartete Adresse",
        ),
        # A following page that is announced in another notation must not be dropped silently.
        (
            (_Response([_advisory(FIXED_EARLIER, "< 7.4.0")], link=f'<{NEXT_PAGE}\x1b[31m>; rel="next"'),),
            "unerwartete Adresse",
        ),
        (
            (_Response([_advisory(FIXED_EARLIER, "< 7.4.0")], link=f"<{NEXT_PAGE}>; rel=next"),),
            "unerwarteten Form der Link-Kopfzeile",
        ),
        (
            (_Response([_advisory(FIXED_EARLIER, "< 7.4.0")], link=f'<{NEXT_PAGE}>; rel="prev next"'),),
            "unerwarteten Form der Link-Kopfzeile",
        ),
    ],
)
def test_unexpected_api_answers_are_technical_failures(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    steps: tuple[_Response, ...],
    message: str,
) -> None:
    exit_code, _ = _run(tmp_path, monkeypatch, *steps)

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_ERROR
    assert output.out == ""
    assert message in output.err
    assert "Er sagt nichts darüber aus, ob Hinweise vorliegen." in output.err
    assert not any(line.lstrip().startswith("::") for line in output.err.splitlines())


def test_oversized_and_endless_answers_are_technical_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(advisories, "MAX_RESPONSE_BYTES", 64)
    exit_code, _ = _run(tmp_path, monkeypatch, _Response([_advisory(AFFECTING, "< 7.4.1")]))
    assert exit_code == advisories.EXIT_ERROR
    assert "ist größer als 64 Bytes" in capsys.readouterr().err

    monkeypatch.setattr(advisories, "MAX_RESPONSE_BYTES", 8 * 1024 * 1024)
    monkeypatch.setattr(advisories, "MAX_PAGES", 3)
    pages = [
        _Response([_advisory(f"GHSA-test-aaaa-000{index}", "< 7.4.0")], link=f'<{NEXT_PAGE}{index}>; rel="next"')
        for index in range(1, 4)
    ]
    exit_code, opener = _run(tmp_path, monkeypatch, *pages)
    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_ERROR
    assert output.out == ""
    assert "endet nach 3 Seiten nicht" in output.err
    assert len(opener.requests) == 3


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"locked": "7.4.0rc1"}, "requirements-release.txt: Die Version '7.4.0rc1' besteht nicht nur aus"),
        ({"locked": "7.1.0", "lower_bound": "7.4.0"}, "liegt über der in"),
        ({"reviewed": ({"ghsa_id": AFFECTING},)}, "genau die Textfelder"),
        ({"arguments": ("--pypdf-version", "neueste")}, "--pypdf-version: Die Version 'neueste' besteht nicht nur aus"),
    ],
)
def test_invalid_local_input_is_a_technical_failure_before_any_request(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    change: dict[str, Any],
    message: str,
) -> None:
    exit_code, opener = _run(tmp_path, monkeypatch, **change)

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_ERROR
    assert output.out == ""
    assert message in output.err
    assert opener.requests == []


def test_internal_error_ends_with_the_exit_code_of_a_failed_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken(*arguments: object) -> None:
        raise RuntimeError("synthetischer interner Fehler\n::error::Folgezeile ##[add-mask]GHSA")

    monkeypatch.setattr(advisories, "evaluate", broken)

    exit_code, _ = _run(tmp_path, monkeypatch, _Response([_advisory(AFFECTING, "< 7.4.1")]))

    output = capsys.readouterr()
    assert exit_code == advisories.EXIT_ERROR
    assert output.out == ""
    assert "| RuntimeError: synthetischer interner Fehler" in output.err
    assert "| : :error: :Folgezeile ## [add-mask]GHSA" in output.err
    assert "::" not in output.err
    assert "##[" not in output.err
    assert "mit einem unerwarteten Fehler abgebrochen" in output.err
    assert "Er sagt nichts darüber aus, ob Hinweise vorliegen." in output.err


def test_script_is_type_checked_and_documented() -> None:
    project = tomllib.loads((PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    release_docs = (PROJECT_ROOT / "docs" / "RELEASE.md").read_text(encoding="utf-8")
    setup_docs = (PROJECT_ROOT / "docs" / "GITHUB_SETUP.md").read_text(encoding="utf-8")

    assert "scripts/check_pypdf_advisories.py" in project["tool"]["mypy"]["files"]
    for document in (release_docs, setup_docs):
        assert "scripts/check_pypdf_advisories.py" in document
        assert "packaging/pypdf-advisories-reviewed.json" in document
    assert "python scripts/check_pypdf_advisories.py\n" in release_docs
    assert "nicht auf dem Lesepfad" in release_docs
