#!/usr/bin/env python3
"""Compare the locked pypdf version with the security advisories of the pypdf project.

pip-audit and Dependabot read the PyPI advisory data and the GitHub Advisory Database.
The pypdf project publishes its advisories as repository advisories first, and they can
be missing from both databases for weeks. This script reads the published repository
advisories of py-pdf/pypdf through the GitHub REST API and reports every advisory whose
vulnerable version range includes the pypdf version locked for the Windows packages or
the lower bound declared in ``pyproject.toml``.

Advisories that were assessed as not reachable from the read path of ``app/source.py``
are acknowledged in ``packaging/pypdf-advisories-reviewed.json``. Every entry is bound to
the pypdf version it was assessed for.

Exit codes:

* 0: no open advisory and no stale review entry;
* 1: an advisory needs an assessment, or a review entry is stale;
* 2: the check itself failed (network, API, unexpected data, invalid local files).

A failed check never counts as "no advisories", and a version range that cannot be
evaluated counts as affecting the checked version. The module only uses the standard
library so that it runs without the project environment.
"""

from __future__ import annotations

import argparse
import http.client
import json
import operator
import os
import re
import sys
import time
import tomllib
import traceback
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from datetime import date
from email.message import Message
from pathlib import Path
from typing import Any, NamedTuple
from urllib.parse import urlsplit

PROJECT_ROOT = Path(__file__).resolve().parents[1]
WINDOWS_LOCK = PROJECT_ROOT / "packaging" / "windows" / "requirements-release.txt"
PYPROJECT = PROJECT_ROOT / "pyproject.toml"
REVIEWED_FILE = PROJECT_ROOT / "packaging" / "pypdf-advisories-reviewed.json"

REPOSITORY = "py-pdf/pypdf"
API_HOST = "api.github.com"
# Sorted explicitly: without it the API does not return the newest advisories first.
ADVISORIES_URL = (
    f"https://{API_HOST}/repos/{REPOSITORY}/security-advisories"
    "?state=published&sort=published&direction=desc&per_page=100"
)
ADVISORY_PAGE = f"https://github.com/{REPOSITORY}/security/advisories"
API_VERSION = "2026-03-10"
USER_AGENT = "pypdf-advisory-check"
REQUEST_TIMEOUT_SECONDS = 30
MAX_PAGES = 20
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
# Same rule as the component downloads in kosit_components.py: pauses before the
# second, third and fourth attempt of a request that can fail temporarily.
RETRY_DELAYS_SECONDS: tuple[float, ...] = (2.0, 5.0, 15.0)
_RETRYABLE_CLIENT_ERRORS = frozenset({408, 425, 429})
# The repository also holds advisories for the predecessor distribution PyPDF2. Two of
# them carry a PyPDF2 entry that would match every pypdf version (">=2.2.0" without an
# upper bound) or cannot be evaluated ("PyPDF2==2.10.5"). Only the PyPDF2 entries of
# exactly these advisories are skipped. Every other entry is evaluated as pypdf, whatever
# package it names: names in the advisories have been wrong before ("pypi"), and a
# skipped entry is never looked at again.
PYPDF2_ADVISORIES = frozenset({"GHSA-4vvm-4w3v-6mr8", "GHSA-hm9v-vj3r-r55m"})
# 91 advisories were published on 2026-12-14 and the number only grows. A shorter list
# is an incomplete answer and must not pass as "nothing found".
MIN_EXPECTED_ADVISORIES = 80

REVIEW_SCHEMA_VERSION = 1
ASSESSMENT_NOT_ON_READ_PATH = "nicht auf dem Lesepfad"
REVIEW_FIELDS = ("ghsa_id", "pypdf_version", "assessment", "reason", "reviewed_on")

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_ERROR = 2

_GHSA_RE = re.compile(r"GHSA(?:-[0-9a-z]{4}){3}")
_VERSION_RE = re.compile(r"[0-9]{1,9}(?:\.[0-9]{1,9})*")
_CLAUSE_RE = re.compile(r"(<=|>=|==|=|<|>)\s*([0-9]{1,9}(?:\.[0-9]{1,9})*)")
_ISO_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_LOCK_LINE_RE = re.compile(r"^pypdf==(\S+) --hash=sha256:[0-9a-f]{64}$", re.MULTILINE)
_REQUIREMENT_RE = re.compile(
    r"pypdf(?![A-Za-z0-9._-])\s*(?:\[[^\]]*\])?(?P<specifier>[^;\[\]]*)(?:;.*)?",
    re.IGNORECASE,
)
_NEXT_LINK_RE = re.compile(r'<([^<>\s]+)>\s*;\s*rel="next"')
_TOKEN_RE = re.compile(r"[!-~]+")

Version = tuple[int, ...]

_COMPARISONS: dict[str, Callable[[Version, Version], bool]] = {
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
    "=": operator.eq,
    "==": operator.eq,
}


class AdvisoryCheckError(RuntimeError):
    """The check could not be carried out; its result is unknown."""


class RangeFormError(ValueError):
    """A version or a version range has a form this script does not evaluate."""


class CheckedVersion(NamedTuple):
    text: str
    origin: str
    key: Version


class Advisory(NamedTuple):
    ghsa_id: str
    published: str
    summary: str
    # Raw ranges of the evaluated entries; "" stands for a missing range.
    ranges: tuple[str, ...]
    # Number of PyPDF2 entries that were skipped, see PYPDF2_ADVISORIES.
    skipped: int


class Review(NamedTuple):
    ghsa_id: str
    pypdf_version: str
    assessment: str
    reason: str
    reviewed_on: str


class Finding(NamedTuple):
    advisory: Advisory
    versions: tuple[CheckedVersion, ...]
    unreadable: tuple[str, ...]


class Report(NamedTuple):
    total: int
    skipped: int
    unreviewed: tuple[Finding, ...]
    acknowledged: tuple[tuple[Finding, Review], ...]
    stale: tuple[tuple[Review, str], ...]


def _clean(value: object, limit: int = 160) -> str:
    """Reduce text from the API or a local file to one printable line without log commands.

    The GitHub Actions runner reads ``##[command]`` anywhere in a log line and
    ``::command::`` at its start; both markers are broken up.
    """

    text = value[: 4 * limit] if isinstance(value, str) else ""
    text = " ".join("".join(character if character.isprintable() else " " for character in text).split())
    text = re.sub(r":(?=:)|##(?=\[)", r"\g<0> ", text)
    return text if len(text) <= limit else text[: limit - 3] + "..."


def _display(path: Path) -> str:
    try:
        return path.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return str(path)


def parse_version(text: str) -> Version:
    """Parse a release version such as ``7.4.0``; trailing zeros do not matter."""

    if not _VERSION_RE.fullmatch(text):
        raise RangeFormError(f"Die Version {_clean(text, 60)!r} besteht nicht nur aus Zahlen und Punkten.")
    parts = [int(part) for part in text.split(".")]
    while len(parts) > 1 and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def parse_range(text: str) -> tuple[tuple[str, Version], ...]:
    """Parse a vulnerable version range in the forms GitHub documents for advisories.

    Accepted are one comparison (``< 7.4.0``, ``<= 3.8.1``, ``= 2.10.5``, ``>= 2.2.0``)
    and a lower bound followed by an upper bound (``>= 3.7.0, <= 3.16.4``). Everything
    else is rejected instead of guessed, because a misread range would hide an advisory.
    """

    problem = RangeFormError(f"Der Versionsbereich {_clean(text, 60)!r} hat keine unterstützte Form.")
    clauses: list[tuple[str, Version]] = []
    for part in text.split(","):
        match = _CLAUSE_RE.fullmatch(part.strip())
        if match is None:
            raise problem
        clauses.append((match.group(1), parse_version(match.group(2))))
    if len(clauses) == 1:
        return tuple(clauses)
    if len(clauses) == 2:
        (lower_operator, lower), (upper_operator, upper) = clauses
        closed = lower_operator == ">=" and upper_operator == "<="
        if (
            lower_operator in {">", ">="}
            and upper_operator in {"<", "<="}
            and (lower < upper or (lower == upper and closed))
        ):
            return tuple(clauses)
    raise problem


def range_contains(text: str, version: Version) -> bool:
    """Tell whether ``version`` lies inside the range; raise ``RangeFormError`` for unknown forms."""

    return all(_COMPARISONS[comparison](version, bound) for comparison, bound in parse_range(text))


def _local_version(text: str, source: str) -> Version:
    try:
        return parse_version(text)
    except RangeFormError as exc:
        raise AdvisoryCheckError(f"{source}: {exc}") from exc


def read_locked_version(path: Path) -> str:
    """Return the pypdf version pinned in the Windows release lock."""

    try:
        content = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise AdvisoryCheckError(f"{_display(path)} ist nicht lesbar: {exc}") from exc
    versions = _LOCK_LINE_RE.findall(content)
    if len(versions) != 1:
        raise AdvisoryCheckError(
            f"{_display(path)} muss genau eine Zeile der Form 'pypdf==<Version> --hash=sha256:<Digest>' enthalten."
        )
    return str(versions[0])


def read_lower_bound(path: Path) -> str:
    """Return the lowest pypdf version the project metadata allows."""

    name = _display(path)
    try:
        project = tomllib.loads(path.read_text(encoding="utf-8"))
        dependencies = project["project"]["dependencies"]
    except OSError as exc:
        raise AdvisoryCheckError(f"{name} ist nicht lesbar: {exc}") from exc
    except (tomllib.TOMLDecodeError, KeyError, TypeError) as exc:
        raise AdvisoryCheckError(f"{name} enthält keine lesbare Liste project.dependencies.") from exc
    specifiers = [
        match.group("specifier")
        for dependency in (dependencies if isinstance(dependencies, list) else [])
        if isinstance(dependency, str) and (match := _REQUIREMENT_RE.fullmatch(dependency.strip()))
    ]
    bounds = [
        clause.strip()[2:].strip()
        for specifier in specifiers
        for clause in specifier.split(",")
        if clause.strip().startswith((">=", "=="))
    ]
    if len(specifiers) != 1 or len(bounds) != 1:
        raise AdvisoryCheckError(
            f"{name} muss pypdf genau einmal mit einer Untergrenze der Form 'pypdf>=<Version>' verlangen."
        )
    return bounds[0]


def checked_versions(locked: str, lower_bound: str) -> list[CheckedVersion]:
    """Return the versions to check; the locked version always comes first."""

    locked_key = _local_version(locked, _display(WINDOWS_LOCK))
    lower_key = _local_version(lower_bound, _display(PYPROJECT))
    if lower_key > locked_key:
        raise AdvisoryCheckError(
            f"Die Untergrenze {lower_bound} in {_display(PYPROJECT)} liegt über der in "
            f"{_display(WINDOWS_LOCK)} gesperrten Version {locked}."
        )
    if lower_key == locked_key:
        return [CheckedVersion(locked, "Windows-Lock und Untergrenze aus pyproject.toml", locked_key)]
    return [
        CheckedVersion(locked, "Windows-Lock", locked_key),
        CheckedVersion(lower_bound, "Untergrenze aus pyproject.toml", lower_key),
    ]


def load_reviews(path: Path) -> list[Review]:
    """Read and validate the acknowledged advisories."""

    name = _display(path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise AdvisoryCheckError(f"{name} ist nicht lesbar: {exc}") from exc
    except ValueError as exc:
        raise AdvisoryCheckError(f"{name} ist kein gültiges JSON: {exc}") from exc
    if (
        not isinstance(payload, dict)
        or set(payload) != {"schema_version", "reviewed"}
        or type(payload["schema_version"]) is not int
        or payload["schema_version"] != REVIEW_SCHEMA_VERSION
        or not isinstance(payload["reviewed"], list)
    ):
        raise AdvisoryCheckError(
            f"{name} muss genau die Felder schema_version (Wert {REVIEW_SCHEMA_VERSION}) und reviewed (Liste) enthalten."
        )
    reviews: list[Review] = []
    for index, entry in enumerate(payload["reviewed"], start=1):
        where = f"{name}, Eintrag {index}"
        if (
            not isinstance(entry, dict)
            or set(entry) != set(REVIEW_FIELDS)
            or not all(isinstance(value, str) for value in entry.values())
        ):
            raise AdvisoryCheckError(f"{where}: Erwartet werden genau die Textfelder {', '.join(REVIEW_FIELDS)}.")
        review = Review(**entry)
        if not _GHSA_RE.fullmatch(review.ghsa_id):
            raise AdvisoryCheckError(f"{where}: ghsa_id ist keine GHSA-Kennung.")
        if any(review.ghsa_id == other.ghsa_id for other in reviews):
            raise AdvisoryCheckError(f"{where}: {review.ghsa_id} ist mehrfach eingetragen.")
        _local_version(review.pypdf_version, where)
        if review.assessment != ASSESSMENT_NOT_ON_READ_PATH:
            raise AdvisoryCheckError(
                f"{where}: Als Bewertung ist nur {ASSESSMENT_NOT_ON_READ_PATH!r} zulässig. Ein Hinweis auf dem "
                "Lesepfad wird nicht quittiert, sondern durch Anheben von pypdf behoben."
            )
        if not review.reason.strip():
            raise AdvisoryCheckError(f"{where}: Die Begründung fehlt.")
        try:
            if not _ISO_DATE_RE.fullmatch(review.reviewed_on):
                raise ValueError(review.reviewed_on)
            date.fromisoformat(review.reviewed_on)
        except ValueError as exc:
            raise AdvisoryCheckError(f"{where}: reviewed_on ist kein Datum der Form JJJJ-MM-TT.") from exc
        reviews.append(review)
    return reviews


def _parse_advisory(item: object) -> Advisory:
    if not isinstance(item, dict):
        raise AdvisoryCheckError("Die GitHub-API lieferte einen Eintrag, der kein Objekt ist.")
    ghsa_id = item.get("ghsa_id")
    if not isinstance(ghsa_id, str) or not _GHSA_RE.fullmatch(ghsa_id):
        raise AdvisoryCheckError("Die GitHub-API lieferte einen Hinweis ohne gültige GHSA-Kennung.")
    if item.get("state") != "published":
        raise AdvisoryCheckError(
            f"{ghsa_id} hat den unerwarteten Zustand {_clean(item.get('state'), 40)!r}; "
            "angefragt waren veröffentlichte Hinweise."
        )
    vulnerabilities = item.get("vulnerabilities")
    if vulnerabilities is None:
        vulnerabilities = []
    if not isinstance(vulnerabilities, list) or not all(isinstance(entry, dict) for entry in vulnerabilities):
        raise AdvisoryCheckError(f"{ghsa_id}: Das Feld vulnerabilities hat nicht die erwartete Form.")
    ranges: list[str] = []
    skipped = 0
    for entry in vulnerabilities:
        package = entry.get("package")
        name = package.get("name") if isinstance(package, dict) else None
        if ghsa_id in PYPDF2_ADVISORIES and isinstance(name, str) and name.lower() == "pypdf2":
            skipped += 1
            continue
        value = entry.get("vulnerable_version_range")
        ranges.append(value.strip() if isinstance(value, str) else "")
    if not vulnerabilities:
        ranges.append("")
    published = item.get("published_at")
    return Advisory(
        ghsa_id=ghsa_id,
        published=published[:10] if isinstance(published, str) and _ISO_DATE_RE.match(published) else "ohne Datum",
        summary=_clean(item.get("summary")) or "(ohne Titel)",
        ranges=tuple(ranges),
        skipped=skipped,
    )


def parse_advisories(body: bytes) -> list[Advisory]:
    """Turn one response page of the advisory list into advisories."""

    try:
        payload = json.loads(body.decode("utf-8"))
    except (ValueError, RecursionError) as exc:
        raise AdvisoryCheckError("Die Antwort der GitHub-API ist kein gültiges JSON.") from exc
    if not isinstance(payload, list):
        raise AdvisoryCheckError("Die Antwort der GitHub-API ist keine Liste von Hinweisen.")
    return [_parse_advisory(item) for item in payload]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Report a redirect as an HTTP error instead of following it with the request headers."""

    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


_OPENER = urllib.request.build_opener(_NoRedirect)


def _http_failure(exc: urllib.error.HTTPError, url: str, with_token: bool) -> str:
    detail = ""
    try:
        payload = json.loads(exc.read(64 * 1024).decode("utf-8", "replace"))
        if isinstance(payload, dict):
            detail = _clean(payload.get("message"))
    except (OSError, ValueError, AttributeError):
        pass
    text = f"Die GitHub-API antwortet mit HTTP {exc.code} auf {_clean(url, 300)}"
    if detail:
        text += f" ({detail})"
    headers = exc.headers
    if exc.code in {403, 429} and (headers.get("x-ratelimit-remaining") == "0" or headers.get("retry-after")):
        text += ". Das Anfragelimit ist erschöpft"
        if not with_token:
            text += "; mit der Umgebungsvariable GITHUB_TOKEN gilt ein höheres Limit"
    elif exc.code == 401:
        text += ". Das Token aus GITHUB_TOKEN wird abgelehnt"
    elif 300 <= exc.code < 400:
        text += f". Die Weiterleitung nach {_clean(headers.get('location'), 200)!r} wird nicht verfolgt"
    return text + "."


def _may_succeed_on_retry(exc: Exception) -> bool:
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code >= 500 or exc.code in _RETRYABLE_CLIENT_ERRORS
    return True


def _get(url: str, token: str | None) -> tuple[bytes, Message]:
    """Fetch one API page; a temporary failure is repeated, any other one ends the check."""

    attempts = len(RETRY_DELAYS_SECONDS) + 1
    attempt = 0
    while True:
        attempt += 1
        request = urllib.request.Request(
            url,
            headers={
                "Accept": "application/vnd.github+json",
                "User-Agent": USER_AGENT,
                "X-GitHub-Api-Version": API_VERSION,
            },
        )
        if token:
            request.add_unredirected_header("Authorization", f"Bearer {token}")
        try:
            with _OPENER.open(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                status: object = response.status
                body: bytes = response.read(MAX_RESPONSE_BYTES + 1)
                headers: Message = response.headers
        except (OSError, http.client.HTTPException) as exc:
            if isinstance(exc, urllib.error.HTTPError):
                failure = _http_failure(exc, url, bool(token))
            else:
                failure = f"Die GitHub-API ist nicht erreichbar ({_clean(url, 300)}): {_clean(str(exc), 200)}."
            if attempt == attempts or not _may_succeed_on_retry(exc):
                tried = f" Aufgegeben nach {attempt} Versuchen." if attempt > 1 else ""
                raise AdvisoryCheckError(failure + tried) from exc
            pause = RETRY_DELAYS_SECONDS[attempt - 1]
            print(
                f"Versuch {attempt} von {attempts} fehlgeschlagen: {failure} Neuer Versuch in {pause:g} Sekunden.",
                file=sys.stderr,
            )
            time.sleep(pause)
            continue
        if status != 200:
            raise AdvisoryCheckError(
                f"Die GitHub-API antwortet mit dem unerwarteten Status {status} auf {_clean(url, 300)}."
            )
        if len(body) > MAX_RESPONSE_BYTES:
            raise AdvisoryCheckError(
                f"Die Antwort der GitHub-API auf {_clean(url, 300)} ist größer als {MAX_RESPONSE_BYTES} Bytes."
            )
        return body, headers


def _next_url(headers: Message) -> str | None:
    link = ", ".join(headers.get_all("Link") or [])
    match = _NEXT_LINK_RE.search(link)
    if match is None:
        if re.search(r"\bnext\b", link, re.IGNORECASE):
            raise AdvisoryCheckError(
                "Die GitHub-API nennt eine nächste Seite in einer unerwarteten Form der Link-Kopfzeile."
            )
        return None
    url = match.group(1)
    parts = urlsplit(url)
    if parts.scheme != "https" or parts.netloc != API_HOST or not (url.isascii() and url.isprintable()):
        raise AdvisoryCheckError("Die GitHub-API verweist für die nächste Seite auf eine unerwartete Adresse.")
    return url


def fetch_advisories(token: str | None) -> list[Advisory]:
    """Read all published repository advisories, following the pagination links."""

    if token is not None and not _TOKEN_RE.fullmatch(token):
        # Rejected here, without echoing it: http.client would name the value in its error.
        raise AdvisoryCheckError("GITHUB_TOKEN enthält Leerraum oder andere unzulässige Zeichen.")
    advisories: dict[str, Advisory] = {}
    url = ADVISORIES_URL
    for _ in range(MAX_PAGES):
        body, headers = _get(url, token)
        for advisory in parse_advisories(body):
            if advisory.ghsa_id in advisories:
                raise AdvisoryCheckError(f"Die GitHub-API lieferte {advisory.ghsa_id} mehrfach.")
            advisories[advisory.ghsa_id] = advisory
        next_url = _next_url(headers)
        if next_url is None:
            break
        url = next_url
    else:
        raise AdvisoryCheckError(f"Die Liste der Hinweise endet nach {MAX_PAGES} Seiten nicht.")
    if len(advisories) < MIN_EXPECTED_ADVISORIES:
        raise AdvisoryCheckError(
            f"Die GitHub-API lieferte nur {len(advisories)} veröffentlichte Hinweise für {REPOSITORY}; "
            f"erwartet werden mindestens {MIN_EXPECTED_ADVISORIES}. Die Antwort ist unvollständig und gilt "
            "nicht als Entwarnung."
        )
    return list(advisories.values())


def _match(advisory: Advisory, versions: Sequence[CheckedVersion]) -> Finding | None:
    hits: list[CheckedVersion] = []
    unreadable: list[str] = []
    for text in advisory.ranges:
        try:
            hits.extend(version for version in versions if range_contains(text, version.key))
        except RangeFormError:
            unreadable.append(text)
    if not hits and not unreadable:
        return None
    return Finding(advisory, tuple(version for version in versions if version in hits), tuple(unreadable))


def evaluate(advisories: Sequence[Advisory], versions: Sequence[CheckedVersion], reviews: Sequence[Review]) -> Report:
    """Sort the advisories into open and acknowledged ones and find stale review entries.

    ``versions[0]`` is the locked version; a review entry only counts for that version.
    """

    locked = versions[0]
    newest_first = sorted(advisories, key=lambda advisory: (advisory.published, advisory.ghsa_id), reverse=True)
    findings = {
        finding.advisory.ghsa_id: finding
        for finding in (_match(advisory, versions) for advisory in newest_first)
        if finding is not None
    }
    valid = {review.ghsa_id: review for review in reviews if parse_version(review.pypdf_version) == locked.key}
    published = {advisory.ghsa_id for advisory in advisories}
    stale: list[tuple[Review, str]] = []
    for review in reviews:
        if review.ghsa_id not in valid:
            stale.append((review, f"für pypdf {review.pypdf_version} bewertet, geprüft wird pypdf {locked.text}"))
        elif review.ghsa_id not in published:
            stale.append((review, "steht nicht mehr unter den veröffentlichten Hinweisen"))
        elif review.ghsa_id not in findings:
            stale.append((review, "betrifft keine geprüfte Version mehr"))
    return Report(
        total=len(advisories),
        skipped=sum(advisory.skipped for advisory in advisories),
        unreviewed=tuple(finding for ghsa_id, finding in findings.items() if ghsa_id not in valid),
        acknowledged=tuple((finding, valid[ghsa_id]) for ghsa_id, finding in findings.items() if ghsa_id in valid),
        stale=tuple(stale),
    )


def _plural(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def _finding_line(finding: Finding, versions: Sequence[CheckedVersion]) -> str:
    advisory = finding.advisory
    ranges = "; ".join(_clean(text, 60) or "ohne Versionsangabe" for text in advisory.ranges)
    notes: list[str] = []
    if finding.unreadable:
        notes.append("Versionsbereich nicht auswertbar, gilt als betroffen")
    if len(versions) > 1 and finding.versions:
        notes.append("betrifft " + " und ".join(f"{version.text} ({version.origin})" for version in finding.versions))
    suffix = f"  [{'; '.join(notes)}]" if notes else ""
    return f"  {advisory.ghsa_id}  {advisory.published}  {ranges}  {advisory.summary}{suffix}"


def render(report: Report, versions: Sequence[CheckedVersion]) -> list[str]:
    """Format the report as German text lines."""

    reviewed_file = _display(REVIEWED_FILE)
    target = "die geprüfte Version" if len(versions) == 1 else "mindestens eine geprüfte Version"
    lines = [
        f"pypdf-Sicherheitshinweise: Repository-Advisories von {REPOSITORY}",
        "Geprüft: " + " und ".join(f"pypdf {version.text} ({version.origin})" for version in versions),
        f"Veröffentlichte Hinweise: {report.total}",
    ]
    if report.skipped:
        lines.append(
            f"Nicht ausgewertet: {_plural(report.skipped, 'Eintrag', 'Einträge')} für das Vorgängerpaket "
            "PyPDF2 in bekannten Hinweisen von 2023"
        )
    if report.unreviewed:
        lines += ["", f"Offen ({len(report.unreviewed)}): betreffen {target} und sind nicht bewertet"]
        lines += [_finding_line(finding, versions) for finding in report.unreviewed]
    if report.acknowledged:
        lines += ["", f"Quittiert ({len(report.acknowledged)}): bewertet als '{ASSESSMENT_NOT_ON_READ_PATH}'"]
        for finding, review in report.acknowledged:
            lines += [_finding_line(finding, versions), f"    {review.reviewed_on}: {_clean(review.reason, 300)}"]
    if report.stale:
        lines += ["", f"Veraltete Quittungen ({len(report.stale)}): aus {reviewed_file} entfernen oder neu bewerten"]
        lines += [f"  {review.ghsa_id}: {cause}" for review, cause in report.stale]
    lines.append("")
    if report.unreviewed or report.stale:
        counts = [
            _plural(len(report.unreviewed), "offener Hinweis", "offene Hinweise") if report.unreviewed else "",
            _plural(len(report.stale), "veraltete Quittung", "veraltete Quittungen") if report.stale else "",
        ]
        lines.append("Ergebnis: " + ", ".join(count for count in counts if count) + ".")
    elif report.acknowledged:
        still = _plural(len(report.acknowledged), "quittierter Hinweis betrifft", "quittierte Hinweise betreffen")
        lines.append(f"Ergebnis: keine offenen Hinweise; {still} {target} weiterhin.")
    else:
        lines.append("Ergebnis: Kein veröffentlichter Hinweis betrifft eine geprüfte Version.")
    if report.unreviewed:
        lines += [
            f"Details: {ADVISORY_PAGE}/<GHSA-Kennung>",
            "Bewertung: Liegt die beschriebene Funktion auf dem Lesepfad von app/source.py (Öffnen der PDF, "
            "eingebettete Dateien, Seitenzahl), wird pypdf angehoben. Andernfalls wird der Hinweis mit Begründung "
            f"in {reviewed_file} quittiert; siehe docs/RELEASE.md, Abschnitt 2.",
        ]
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Gleicht die gesperrte pypdf-Version mit den Sicherheitshinweisen des pypdf-Projekts ab.",
        epilog=(
            "Rückgabewerte: 0 = kein offener Hinweis und keine veraltete Quittung, 1 = Hinweis zu bewerten oder "
            "Quittung veraltet, 2 = Prüfung selbst fehlgeschlagen. Ein gesetztes GITHUB_TOKEN hebt das Anfragelimit."
        ),
    )
    parser.add_argument(
        "--pypdf-version",
        metavar="VERSION",
        help="nur diese Version prüfen statt Lock und Untergrenze, zum Beispiel vor einer Anhebung",
    )
    args = parser.parse_args(argv)
    try:
        if args.pypdf_version is not None:
            key = _local_version(args.pypdf_version, "--pypdf-version")
            versions = [CheckedVersion(args.pypdf_version, "Vorgabe --pypdf-version", key)]
        else:
            versions = checked_versions(read_locked_version(WINDOWS_LOCK), read_lower_bound(PYPROJECT))
        reviews = load_reviews(REVIEWED_FILE)
        advisories = fetch_advisories(os.environ.get("GITHUB_TOKEN", "").strip() or None)
        report = evaluate(advisories, versions, reviews)
        print("\n".join(render(report, versions)))
    except AdvisoryCheckError as exc:
        print(f"Prüfung der pypdf-Sicherheitshinweise fehlgeschlagen: {exc}", file=sys.stderr)
    except Exception:
        # An internal error must end with the exit code of a failed check, not with
        # Python's default exit code 1, which stands for an advisory to assess.
        for line in traceback.format_exc().splitlines():
            print(f"| {_clean(line, 500)}", file=sys.stderr)
        print("Prüfung der pypdf-Sicherheitshinweise mit einem unerwarteten Fehler abgebrochen.", file=sys.stderr)
    else:
        return EXIT_FINDINGS if report.unreviewed or report.stale else EXIT_OK
    print(
        "Das ist ein technischer Fehler des Laufs. Er sagt nichts darüber aus, ob Hinweise vorliegen.",
        file=sys.stderr,
    )
    return EXIT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
