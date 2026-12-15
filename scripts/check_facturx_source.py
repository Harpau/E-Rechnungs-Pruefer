#!/usr/bin/env python3
"""Report a new state of the repository the Factur-X EXTENDED artefacts are bound to.

The validation artefacts of Factur-X EXTENDED are bound to one commit of the FNFE-MPE
repository named in ``packaging/kosit/components.lock.json``. A newer rule release can
only be adopted once it is published there. This script reads the tags and the head of
the default branch of that repository through the GitHub REST API and reports every
state that is not recorded yet:

* a tag that is neither the bound one nor assessed in
  ``packaging/kosit/facturx-source-reviewed.json``;
* the bound tag or an assessed tag that points to another commit or no longer exists;
* a default branch whose head differs from the assessed commit.

Exit codes:

* 0: the repository shows only the bound and the assessed states;
* 1: a new or changed state needs an assessment, or an assessment is stale;
* 2: the check itself failed (network, API, unexpected data, invalid local files).

A failed check never counts as "nothing new". Tag names come from the repository and are
untrusted; they are reduced to one printable line before they are printed. The module
only uses the standard library and the request layer of ``check_pypdf_advisories.py``,
so that it runs without the project environment.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import traceback
from collections.abc import Mapping, Sequence
from datetime import date
from pathlib import Path
from typing import Any, NamedTuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

# Request layer of the pypdf advisory check: no redirects, bounded responses, the retry
# rule of the component downloads, and failures as SourceCheckError.
import check_pypdf_advisories as github_api  # noqa: E402

PROJECT_ROOT = SCRIPT_DIR.parent
LOCK_FILE = PROJECT_ROOT / "packaging" / "kosit" / "components.lock.json"
REVIEWED_FILE = PROJECT_ROOT / "packaging" / "kosit" / "facturx-source-reviewed.json"
LOCK_COMPONENT = "facturx_extended"

API_HOST = github_api.API_HOST
MAX_PAGES = 20
MAX_TAG_LENGTH = 200

REVIEW_SCHEMA_VERSION = 1
ASSESSMENT_OLDER = "älter als der gebundene Stand"
ASSESSMENT_NOT_ADOPTED = "nicht übernommen"
ASSESSMENTS = (ASSESSMENT_OLDER, ASSESSMENT_NOT_ADOPTED)
TAG_FIELDS = ("tag", "commit", "assessment", "reason", "reviewed_on")
HEAD_FIELDS = ("commit", "note", "reviewed_on")

EXIT_OK = 0
EXIT_FINDINGS = 1
EXIT_ERROR = 2

SourceCheckError = github_api.AdvisoryCheckError

_SOURCE_RE = re.compile(r"https://github\.com/([A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9_.-]{1,100})")
_COMMIT_RE = re.compile(r"[0-9a-f]{40}")
_ISO_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class BoundSource(NamedTuple):
    repository: str
    tag: str
    commit: str


class TagReview(NamedTuple):
    tag: str
    commit: str
    assessment: str
    reason: str
    reviewed_on: str


class Record(NamedTuple):
    head_commit: str
    head_reviewed_on: str
    tags: tuple[TagReview, ...]


class Upstream(NamedTuple):
    tags: Mapping[str, str]
    head: str


def _clean(value: object, limit: int = 100) -> str:
    return github_api._clean(value, limit)


def _display(path: Path) -> str:
    try:
        return path.relative_to(PROJECT_ROOT).as_posix()
    except ValueError:
        return str(path)


def _load_json(path: Path) -> Any:
    name = _display(path)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise SourceCheckError(f"{name} ist nicht lesbar: {exc}") from exc
    except ValueError as exc:
        raise SourceCheckError(f"{name} ist kein gültiges JSON: {exc}") from exc


def _valid_tag(value: object) -> bool:
    return (
        isinstance(value, str) and 0 < len(value) <= MAX_TAG_LENGTH and value.isprintable() and value == value.strip()
    )


def _valid_date(value: object) -> bool:
    if not isinstance(value, str) or not _ISO_DATE_RE.fullmatch(value):
        return False
    try:
        date.fromisoformat(value)
    except ValueError:
        return False
    return True


def read_bound_source(path: Path) -> BoundSource:
    """Read repository, tag and commit of the Factur-X EXTENDED component from the lock file."""

    name = _display(path)
    payload = _load_json(path)
    component = payload.get("components", {}).get(LOCK_COMPONENT) if isinstance(payload, dict) else None
    if not isinstance(component, dict):
        raise SourceCheckError(f"{name} enthält die Komponente {LOCK_COMPONENT} nicht.")
    source, tag, commit = component.get("source"), component.get("tag"), component.get("commit")
    match = _SOURCE_RE.fullmatch(source) if isinstance(source, str) else None
    if match is None:
        raise SourceCheckError(f"{name}: source der Komponente {LOCK_COMPONENT} ist keine GitHub-Repository-Adresse.")
    if not isinstance(tag, str) or not _valid_tag(tag):
        raise SourceCheckError(f"{name}: tag der Komponente {LOCK_COMPONENT} fehlt oder hat eine unerwartete Form.")
    if not isinstance(commit, str) or not _COMMIT_RE.fullmatch(commit):
        raise SourceCheckError(f"{name}: commit der Komponente {LOCK_COMPONENT} ist keine vollständige Commit-Kennung.")
    return BoundSource(match.group(1), tag, commit)


def load_record(path: Path, bound: BoundSource) -> Record:
    """Read and validate the assessed states of the source repository."""

    name = _display(path)
    payload = _load_json(path)
    if (
        not isinstance(payload, dict)
        or set(payload) != {"schema_version", "repository", "default_branch_head", "tags"}
        or type(payload["schema_version"]) is not int
        or payload["schema_version"] != REVIEW_SCHEMA_VERSION
        or not isinstance(payload["tags"], list)
    ):
        raise SourceCheckError(
            f"{name} muss genau die Felder schema_version (Wert {REVIEW_SCHEMA_VERSION}), repository, "
            "default_branch_head und tags (Liste) enthalten."
        )
    if payload["repository"] != bound.repository:
        raise SourceCheckError(
            f"{name}: repository nennt nicht das gebundene Repository {bound.repository}. Nach einem Wechsel der "
            "Quelle müssen alle Bewertungen neu entstehen."
        )
    head = payload["default_branch_head"]
    if (
        not isinstance(head, dict)
        or set(head) != set(HEAD_FIELDS)
        or not all(isinstance(value, str) for value in head.values())
    ):
        raise SourceCheckError(f"{name}: default_branch_head braucht genau die Textfelder {', '.join(HEAD_FIELDS)}.")
    if not _COMMIT_RE.fullmatch(head["commit"]):
        raise SourceCheckError(f"{name}: default_branch_head.commit ist keine vollständige Commit-Kennung.")
    if not head["note"].strip():
        raise SourceCheckError(f"{name}: default_branch_head.note fehlt.")
    if not _valid_date(head["reviewed_on"]):
        raise SourceCheckError(f"{name}: default_branch_head.reviewed_on ist kein Datum der Form JJJJ-MM-TT.")
    reviews: list[TagReview] = []
    for index, entry in enumerate(payload["tags"], start=1):
        where = f"{name}, Eintrag {index}"
        if (
            not isinstance(entry, dict)
            or set(entry) != set(TAG_FIELDS)
            or not all(isinstance(value, str) for value in entry.values())
        ):
            raise SourceCheckError(f"{where}: Erwartet werden genau die Textfelder {', '.join(TAG_FIELDS)}.")
        review = TagReview(**entry)
        if not _valid_tag(review.tag):
            raise SourceCheckError(f"{where}: tag fehlt oder hat eine unerwartete Form.")
        if any(review.tag == other.tag for other in reviews):
            raise SourceCheckError(f"{where}: Der Tag ist mehrfach eingetragen.")
        if review.tag == bound.tag:
            raise SourceCheckError(
                f"{where}: Der gebundene Tag {_clean(bound.tag)} gehört nicht in die Bewertungen. Nach einer "
                "Umstellung wird der Eintrag des neuen Tags entfernt und der bisherige Tag als "
                f"{ASSESSMENT_OLDER!r} eingetragen."
            )
        if not _COMMIT_RE.fullmatch(review.commit):
            raise SourceCheckError(f"{where}: commit ist keine vollständige Commit-Kennung.")
        if review.assessment not in ASSESSMENTS:
            raise SourceCheckError(f"{where}: Als Bewertung sind nur {' und '.join(map(repr, ASSESSMENTS))} zulässig.")
        if not review.reason.strip():
            raise SourceCheckError(f"{where}: Die Begründung fehlt.")
        if not _valid_date(review.reviewed_on):
            raise SourceCheckError(f"{where}: reviewed_on ist kein Datum der Form JJJJ-MM-TT.")
        reviews.append(review)
    return Record(head["commit"], head["reviewed_on"], tuple(reviews))


def _parse_json(body: bytes, what: str) -> Any:
    try:
        return json.loads(body.decode("utf-8"))
    except ValueError as exc:
        raise SourceCheckError(f"Die Antwort der GitHub-API auf die Abfrage {what} ist kein gültiges JSON.") from exc


def _commit_of(item: object, key: str, what: str) -> str:
    value: object = item
    for part in key.split("."):
        value = value.get(part) if isinstance(value, dict) else None
    if not isinstance(value, str) or not _COMMIT_RE.fullmatch(value):
        raise SourceCheckError(f"Die GitHub-API liefert {what} ohne vollständige Commit-Kennung.")
    return value


def fetch_upstream(repository: str, token: str | None) -> Upstream:
    """Read all tags and the head of the default branch of the source repository."""

    if token is not None and not github_api._TOKEN_RE.fullmatch(token):
        # Rejected here, without echoing it: http.client would name the value in its error.
        raise SourceCheckError("GITHUB_TOKEN enthält Leerraum oder andere unzulässige Zeichen.")
    tags: dict[str, str] = {}
    url = f"https://{API_HOST}/repos/{repository}/tags?per_page=100"
    for _ in range(MAX_PAGES):
        body, headers = github_api._get(url, token)
        page = _parse_json(body, "der Tags")
        if not isinstance(page, list):
            raise SourceCheckError("Die GitHub-API liefert die Tags nicht als Liste.")
        for item in page:
            name = item.get("name") if isinstance(item, dict) else None
            if not isinstance(name, str) or not _valid_tag(name):
                raise SourceCheckError("Die GitHub-API liefert einen Tag ohne Namen oder mit einem unerwarteten Namen.")
            if name in tags:
                raise SourceCheckError(f"Die GitHub-API lieferte den Tag {_clean(name)} mehrfach.")
            tags[name] = _commit_of(item, "commit.sha", f"den Tag {_clean(name)}")
        next_url = github_api._next_url(headers)
        if next_url is None:
            break
        url = next_url
    else:
        raise SourceCheckError(f"Die Liste der Tags endet nach {MAX_PAGES} Seiten nicht.")
    if not tags:
        raise SourceCheckError(
            f"Die GitHub-API lieferte für {repository} keinen Tag. Die Antwort ist unvollständig und gilt nicht "
            "als Entwarnung."
        )
    body, _headers = github_api._get(f"https://{API_HOST}/repos/{repository}/commits?per_page=1", token)
    commits = _parse_json(body, "des Standardzweigs")
    if not isinstance(commits, list) or len(commits) != 1:
        raise SourceCheckError("Die GitHub-API liefert den Stand des Standardzweigs in einer unerwarteten Form.")
    return Upstream(tags, _commit_of(commits[0], "sha", "den Standardzweig"))


def evaluate(bound: BoundSource, record: Record, upstream: Upstream) -> list[str]:
    """Return one line per state that is not recorded; an empty list means nothing is new."""

    findings: list[str] = []
    bound_commit = upstream.tags.get(bound.tag)
    if bound_commit is None:
        findings.append(f"Der gebundene Tag {_clean(bound.tag)} existiert im Repository nicht mehr.")
    elif bound_commit != bound.commit:
        findings.append(
            f"Der gebundene Tag {_clean(bound.tag)} zeigt auf Commit {bound_commit} statt auf den gebundenen "
            f"Commit {bound.commit}."
        )
    reviewed = {review.tag: review for review in record.tags}
    for review in record.tags:
        commit = upstream.tags.get(review.tag)
        if commit is None:
            findings.append(
                f"Der bewertete Tag {_clean(review.tag)} existiert im Repository nicht mehr; die Bewertung ist veraltet."
            )
        elif commit != review.commit:
            findings.append(
                f"Der bewertete Tag {_clean(review.tag)} zeigt auf Commit {commit} statt auf den bewerteten "
                f"Commit {review.commit}."
            )
    for tag in sorted(upstream.tags):
        if tag != bound.tag and tag not in reviewed:
            findings.append(f"Neuer Tag {_clean(tag)} (Commit {upstream.tags[tag]}).")
    if upstream.head != record.head_commit:
        findings.append(
            f"Der Standardzweig steht auf Commit {upstream.head}; bewertet ist Commit {record.head_commit} "
            f"vom {record.head_reviewed_on}."
        )
    return findings


def render(bound: BoundSource, record: Record, upstream: Upstream, findings: Sequence[str]) -> list[str]:
    lines = [
        f"Factur-X-Quelle: Repository {bound.repository}",
        f"Gebunden: Tag {_clean(bound.tag)}, Commit {bound.commit} ({_display(LOCK_FILE)})",
        f"Tags im Repository: {len(upstream.tags)}, davon bewertet: "
        f"{sum(1 for review in record.tags if review.tag in upstream.tags)}",
        f"Standardzweig: Commit {upstream.head}",
        "",
    ]
    if not findings:
        lines.append("Ergebnis: Das Repository zeigt nur den gebundenen und bewertete Stände.")
        return lines
    lines.append(f"Zu bewerten ({len(findings)}):")
    lines.extend(f"  - {finding}" for finding in findings)
    lines += [
        "",
        "Nächster Schritt: prüfen, ob der neue Stand einen neuen Regelstand von Factur-X EXTENDED enthält, und die",
        "Umstellung vorbereiten, wenn das so ist. In jedem Fall den Stand mit Begründung in dieser Datei festhalten:",
        f"  {_display(REVIEWED_FILE)}",
    ]
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Meldet einen neuen Stand des Repositorys, an das die Factur-X-EXTENDED-Artefakte gebunden sind.",
        epilog=(
            "Rückgabewerte: 0 = nur gebundene und bewertete Stände, 1 = neuer oder geänderter Stand zu bewerten "
            "oder Bewertung veraltet, 2 = Prüfung selbst fehlgeschlagen. Ein gesetztes GITHUB_TOKEN hebt das "
            "Anfragelimit."
        ),
    )
    parser.parse_args(argv)
    try:
        bound = read_bound_source(LOCK_FILE)
        record = load_record(REVIEWED_FILE, bound)
        upstream = fetch_upstream(bound.repository, os.environ.get("GITHUB_TOKEN", "").strip() or None)
        findings = evaluate(bound, record, upstream)
        print("\n".join(render(bound, record, upstream, findings)))
    except SourceCheckError as exc:
        print(f"Prüfung des Factur-X-Quellrepositorys fehlgeschlagen: {exc}", file=sys.stderr)
    except Exception:
        # An internal error must end with the exit code of a failed check, not with
        # Python's default exit code 1, which stands for a state to assess.
        for line in traceback.format_exc().splitlines():
            print(f"| {_clean(line, 500)}", file=sys.stderr)
        print("Prüfung des Factur-X-Quellrepositorys mit einem unerwarteten Fehler abgebrochen.", file=sys.stderr)
    else:
        return EXIT_FINDINGS if findings else EXIT_OK
    print(
        "Das ist ein technischer Fehler des Laufs. Er sagt nichts darüber aus, ob ein neuer Stand vorliegt.",
        file=sys.stderr,
    )
    return EXIT_ERROR


if __name__ == "__main__":
    raise SystemExit(main())
