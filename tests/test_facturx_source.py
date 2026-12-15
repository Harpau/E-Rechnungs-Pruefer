from __future__ import annotations

import importlib.util
import io
import json
import time
import urllib.error
import urllib.request
from datetime import date
from email.message import Message
from pathlib import Path
from typing import Any

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = PROJECT_ROOT / "scripts" / "check_facturx_source.py"
SPEC = importlib.util.spec_from_file_location("check_facturx_source", SCRIPT_PATH)
assert SPEC and SPEC.loader
source = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(source)

# Synthetic repository and commits; none of them exists.
REPOSITORY = "beispiel/regeln"
BOUND = "1" * 40
OLDER = "2" * 40
HOTFIX = "3" * 40
NEW = "4" * 40
TAGS_URL = f"https://api.github.com/repos/{REPOSITORY}/tags?per_page=100"
NEXT_PAGE = "https://api.github.com/repositories/1/tags?per_page=100&page=2"
TOKEN = "synthetisches-token"


def _lock(**changes: Any) -> dict[str, Any]:
    component = {
        "kind": "fileset",
        "source": f"https://github.com/{REPOSITORY}",
        "tag": "v1.0.3",
        "commit": BOUND,
    }
    component.update(changes)
    return {"schema_version": 2, "components": {"facturx_extended": component}}


def _tag_entry(tag: str, commit: str, **changes: str) -> dict[str, str]:
    entry = {
        "tag": tag,
        "commit": commit,
        "assessment": "älter als der gebundene Stand",
        "reason": "Vor dem gebundenen Tag veröffentlicht.",
        "reviewed_on": "2026-12-15",
    }
    entry.update(changes)
    return entry


def _record(*tags: dict[str, str], head: str = HOTFIX, **changes: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "schema_version": 1,
        "repository": REPOSITORY,
        "default_branch_head": {"commit": head, "note": "Entspricht dem Tag v1.0.4.", "reviewed_on": "2026-12-15"},
        "tags": list(tags)
        or [_tag_entry("v1.0.2", OLDER), _tag_entry("v1.0.4", HOTFIX, assessment="nicht übernommen")],
    }
    payload.update(changes)
    return payload


KNOWN_TAGS = {"v1.0.4": HOTFIX, "v1.0.3": BOUND, "v1.0.2": OLDER}


def _tags(tags: dict[str, str]) -> list[dict[str, Any]]:
    return [{"name": name, "commit": {"sha": sha, "url": "https://example.invalid"}} for name, sha in tags.items()]


def _head(sha: str) -> list[dict[str, Any]]:
    return [{"sha": sha, "commit": {"message": "synthetic"}}]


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
        assert timeout == source.github_api.REQUEST_TIMEOUT_SECONDS
        self.requests.append(request)
        step = self.steps.pop(0)
        if isinstance(step, BaseException):
            raise step
        return step


def _http_error(status: int) -> urllib.error.HTTPError:
    return urllib.error.HTTPError(TAGS_URL, status, "synthetic", Message(), io.BytesIO(b""))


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
    lock: dict[str, Any] | None = None,
    record: Any = None,
    token: str | None = None,
) -> tuple[int, _Opener]:
    lock_file = tmp_path / "components.lock.json"
    lock_file.write_text(json.dumps(lock or _lock()), encoding="utf-8")
    record_file = tmp_path / "facturx-source-reviewed.json"
    record_file.write_text(json.dumps(_record() if record is None else record), encoding="utf-8")
    opener = _Opener(*steps)
    monkeypatch.setattr(source, "LOCK_FILE", lock_file)
    monkeypatch.setattr(source, "REVIEWED_FILE", record_file)
    monkeypatch.setattr(source.github_api, "_OPENER", opener)
    if token is None:
        monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    else:
        monkeypatch.setenv("GITHUB_TOKEN", token)
    return source.main([]), opener


def _bound() -> Any:
    return source.BoundSource(REPOSITORY, "v1.0.3", BOUND)


def _loaded_record(tmp_path: Path, payload: Any) -> Any:
    path = tmp_path / "record.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    return source.load_record(path, _bound())


# --- repository files -------------------------------------------------------------------------------------------


def test_repository_lock_names_the_bound_source_in_both_lock_files() -> None:
    bound = source.read_bound_source(source.LOCK_FILE)

    assert bound.repository == "fnfempe/France_RFE"
    assert bound == source.read_bound_source(PROJECT_ROOT / "packaging" / "windows" / "components.lock.json")
    lock = json.loads(source.LOCK_FILE.read_text(encoding="utf-8"))["components"]["facturx_extended"]
    assert (bound.tag, bound.commit) == (lock["tag"], lock["commit"])
    assert lock["base_url"] == f"https://raw.githubusercontent.com/{bound.repository}/{bound.commit}/"


def test_repository_record_is_valid_for_the_bound_source() -> None:
    bound = source.read_bound_source(source.LOCK_FILE)
    record = source.load_record(source.REVIEWED_FILE, bound)

    # A change of the bound tag must not leave its former assessment behind: load_record refuses the bound tag.
    assert bound.tag not in {review.tag for review in record.tags}
    assert record.tags
    assert all(date.fromisoformat(review.reviewed_on) <= date.today() for review in record.tags)
    assert date.fromisoformat(record.head_reviewed_on) <= date.today()


# --- local files ------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("lock", "message"),
    [
        ({"schema_version": 2, "components": {}}, "enthält die Komponente facturx_extended nicht"),
        (_lock(source="https://example.invalid/beispiel/regeln"), "keine GitHub-Repository-Adresse"),
        (_lock(source="https://github.com/beispiel/regeln/tree/main"), "keine GitHub-Repository-Adresse"),
        (_lock(tag=""), "tag der Komponente"),
        (_lock(tag=None), "tag der Komponente"),
        (_lock(commit=BOUND[:12]), "keine vollständige Commit-Kennung"),
        ([], "enthält die Komponente facturx_extended nicht"),
    ],
)
def test_lock_file_without_a_complete_github_source_is_an_error(tmp_path: Path, lock: Any, message: str) -> None:
    path = tmp_path / "lock.json"
    path.write_text(json.dumps(lock), encoding="utf-8")

    with pytest.raises(source.SourceCheckError, match=message):
        source.read_bound_source(path)


def test_record_file_accepts_complete_entries(tmp_path: Path) -> None:
    record = _loaded_record(tmp_path, _record())

    assert record.head_commit == HOTFIX
    assert [(review.tag, review.assessment) for review in record.tags] == [
        ("v1.0.2", "älter als der gebundene Stand"),
        ("v1.0.4", "nicht übernommen"),
    ]


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ([], "genau die Felder"),
        (_record(schema_version=2), "genau die Felder"),
        (_record(schema_version=True), "genau die Felder"),
        (_record(extra="x"), "genau die Felder"),
        (_record(tags={}), "genau die Felder"),
        (_record(repository="anderes/repository"), "nicht das gebundene Repository"),
        (_record(default_branch_head={"commit": HOTFIX}), "default_branch_head braucht genau"),
        (_record(head="abc"), "default_branch_head.commit"),
        (_record(default_branch_head={"commit": HOTFIX, "note": " ", "reviewed_on": "2026-12-15"}), "note fehlt"),
        (
            _record(default_branch_head={"commit": HOTFIX, "note": "x", "reviewed_on": "15.12.2026"}),
            "default_branch_head.reviewed_on",
        ),
        (_record({"tag": "v1.0.2"}), "genau die Textfelder"),
        (_record(_tag_entry("", OLDER)), "tag fehlt"),
        (_record(_tag_entry(" v1.0.2", OLDER)), "tag fehlt"),
        (_record(_tag_entry("v1.0.2", OLDER), _tag_entry("v1.0.2", OLDER)), "mehrfach eingetragen"),
        (_record(_tag_entry("v1.0.3", BOUND)), "gehört nicht in die Bewertungen"),
        (_record(_tag_entry("v1.0.2", OLDER[:7])), "commit ist keine vollständige"),
        (_record(_tag_entry("v1.0.2", OLDER, assessment="übernommen")), "Als Bewertung sind nur"),
        (_record(_tag_entry("v1.0.2", OLDER, reason="  ")), "Begründung fehlt"),
        (_record(_tag_entry("v1.0.2", OLDER, reviewed_on="2026-02-30")), "reviewed_on ist kein Datum"),
    ],
)
def test_record_file_with_unexpected_content_is_an_error(tmp_path: Path, payload: Any, message: str) -> None:
    with pytest.raises(source.SourceCheckError, match=message):
        _loaded_record(tmp_path, payload)


# --- evaluation -------------------------------------------------------------------------------------------------


def _evaluate(tmp_path: Path, tags: dict[str, str], head: str = HOTFIX) -> list[str]:
    return source.evaluate(_bound(), _loaded_record(tmp_path, _record()), source.Upstream(tags, head))


def test_bound_and_assessed_states_are_not_reported(tmp_path: Path) -> None:
    assert _evaluate(tmp_path, KNOWN_TAGS) == []


def test_unknown_tag_is_reported_with_its_commit(tmp_path: Path) -> None:
    findings = _evaluate(tmp_path, {"v1.1.0": NEW, **KNOWN_TAGS})

    assert findings == [f"Neuer Tag v1.1.0 (Commit {NEW})."]


def test_new_head_of_the_default_branch_is_reported_without_a_new_tag(tmp_path: Path) -> None:
    findings = _evaluate(tmp_path, KNOWN_TAGS, head=NEW)

    assert len(findings) == 1
    assert f"Der Standardzweig steht auf Commit {NEW}; bewertet ist Commit {HOTFIX} vom 2026-12-15." in findings


def test_new_release_reports_tag_and_head_together(tmp_path: Path) -> None:
    findings = _evaluate(tmp_path, {"v1.1.0": NEW, **KNOWN_TAGS}, head=NEW)

    assert len(findings) == 2
    assert findings[0].startswith("Neuer Tag v1.1.0")
    assert findings[1].startswith("Der Standardzweig steht auf Commit")


def test_bound_tag_that_moved_or_vanished_is_reported(tmp_path: Path) -> None:
    moved = _evaluate(tmp_path, {**KNOWN_TAGS, "v1.0.3": NEW})
    gone = _evaluate(tmp_path, {name: sha for name, sha in KNOWN_TAGS.items() if name != "v1.0.3"})

    assert moved == [f"Der gebundene Tag v1.0.3 zeigt auf Commit {NEW} statt auf den gebundenen Commit {BOUND}."]
    assert gone == ["Der gebundene Tag v1.0.3 existiert im Repository nicht mehr."]


def test_assessed_tag_that_moved_or_vanished_is_reported_as_stale(tmp_path: Path) -> None:
    moved = _evaluate(tmp_path, {**KNOWN_TAGS, "v1.0.2": NEW})
    gone = _evaluate(tmp_path, {name: sha for name, sha in KNOWN_TAGS.items() if name != "v1.0.2"})

    assert moved == [f"Der bewertete Tag v1.0.2 zeigt auf Commit {NEW} statt auf den bewerteten Commit {OLDER}."]
    assert gone == ["Der bewertete Tag v1.0.2 existiert im Repository nicht mehr; die Bewertung ist veraltet."]


# --- complete runs ----------------------------------------------------------------------------------------------


def test_known_state_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, opener = _run(tmp_path, monkeypatch, _Response(_tags(KNOWN_TAGS)), _Response(_head(HOTFIX)))

    captured = capsys.readouterr()
    assert code == source.EXIT_OK
    assert f"Factur-X-Quelle: Repository {REPOSITORY}" in captured.out
    assert "Tags im Repository: 3, davon bewertet: 2" in captured.out
    assert "Ergebnis: Das Repository zeigt nur den gebundenen und bewertete Stände." in captured.out
    assert captured.err == ""
    assert [request.full_url for request in opener.requests] == [
        TAGS_URL,
        f"https://api.github.com/repos/{REPOSITORY}/commits?per_page=1",
    ]
    assert all(request.get_header("Authorization") is None for request in opener.requests)
    assert all(not request.unredirected_hdrs for request in opener.requests)


def test_new_tag_fails_the_run_and_names_the_record_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _opener = _run(tmp_path, monkeypatch, _Response(_tags({"v1.1.0": NEW, **KNOWN_TAGS})), _Response(_head(NEW)))

    captured = capsys.readouterr()
    assert code == source.EXIT_FINDINGS
    assert "Zu bewerten (2):" in captured.out
    assert f"  - Neuer Tag v1.1.0 (Commit {NEW})." in captured.out
    assert "In jedem Fall den Stand mit Begründung in dieser Datei festhalten:" in captured.out
    assert captured.out.rstrip().endswith("facturx-source-reviewed.json")
    assert "Ergebnis:" not in captured.out


def test_all_tag_pages_are_read_and_the_token_is_not_forwarded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, opener = _run(
        tmp_path,
        monkeypatch,
        _Response(_tags({"v1.0.4": HOTFIX, "v1.0.3": BOUND}), link=f'<{NEXT_PAGE}>; rel="next"'),
        _Response(_tags({"v1.0.2": OLDER, "v1.1.0": NEW})),
        _Response(_head(HOTFIX)),
        token=TOKEN,
    )

    captured = capsys.readouterr()
    assert code == source.EXIT_FINDINGS
    assert "Neuer Tag v1.1.0" in captured.out
    assert [request.full_url for request in opener.requests][:2] == [TAGS_URL, NEXT_PAGE]
    for request in opener.requests:
        assert request.unredirected_hdrs == {"Authorization": f"Bearer {TOKEN}"}
        assert "Authorization" not in request.headers
    assert TOKEN not in captured.out + captured.err


def test_malformed_token_is_rejected_without_being_printed_or_sent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, opener = _run(tmp_path, monkeypatch, token="geheim mit leerraum")

    captured = capsys.readouterr()
    assert code == source.EXIT_ERROR
    assert opener.requests == []
    assert "GITHUB_TOKEN enthält Leerraum" in captured.err
    assert "geheim" not in captured.out + captured.err


def test_tag_name_from_the_repository_is_printed_as_one_harmless_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _opener = _run(
        tmp_path,
        monkeypatch,
        _Response(_tags({"::error::x##[group]y": NEW, **KNOWN_TAGS})),
        _Response(_head(HOTFIX)),
    )

    captured = capsys.readouterr()
    assert code == source.EXIT_FINDINGS
    assert "::error" not in captured.out
    assert "##[" not in captured.out
    assert "Neuer Tag : :error: :x## [group]y" in captured.out


@pytest.mark.parametrize(
    "steps",
    [
        [_Response({"message": "kein Listenformat"})],
        [_Response([])],
        [_Response([{"name": "v1.0.3"}])],
        [_Response([{"name": "v1.0.3", "commit": {"sha": "abc"}}])],
        [_Response([{"name": "zeile\numbruch", "commit": {"sha": BOUND}}])],
        [_Response([{"name": "x" * 201, "commit": {"sha": BOUND}}])],
        [_Response(_tags({"v1.0.3": BOUND}) * 2)],
        [_Response(b"kein json")],
        [_Response(_tags(KNOWN_TAGS)), _Response([])],
        [_Response(_tags(KNOWN_TAGS)), _Response(_head("abc"))],
        [_Response(_tags(KNOWN_TAGS)), _Response({"sha": HOTFIX})],
        [_Response(_tags(KNOWN_TAGS), link='<https://example.invalid/next>; rel="next"')],
    ],
)
def test_unexpected_api_answers_are_technical_failures(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], steps: list[Any]
) -> None:
    code, _opener = _run(tmp_path, monkeypatch, *steps)

    captured = capsys.readouterr()
    assert code == source.EXIT_ERROR
    assert "Prüfung des Factur-X-Quellrepositorys fehlgeschlagen:" in captured.err
    assert "Er sagt nichts darüber aus, ob ein neuer Stand vorliegt." in captured.err
    assert "Ergebnis:" not in captured.out


def test_temporary_api_errors_are_repeated_and_then_fail_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], pauses: list[float]
) -> None:
    code, opener = _run(tmp_path, monkeypatch, *[_http_error(503) for _ in range(4)])

    captured = capsys.readouterr()
    assert code == source.EXIT_ERROR
    assert len(opener.requests) == 4
    assert pauses == list(source.github_api.RETRY_DELAYS_SECONDS)
    assert "Aufgegeben nach 4 Versuchen." in captured.err


def test_temporary_api_error_followed_by_an_answer_does_not_fail_the_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], pauses: list[float]
) -> None:
    code, _opener = _run(
        tmp_path, monkeypatch, _http_error(502), _Response(_tags(KNOWN_TAGS)), _Response(_head(HOTFIX))
    )

    assert code == source.EXIT_OK
    assert pauses == [source.github_api.RETRY_DELAYS_SECONDS[0]]
    assert "Ergebnis:" in capsys.readouterr().out


def test_invalid_local_files_are_technical_failures_before_any_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, opener = _run(tmp_path, monkeypatch, record=_record(_tag_entry("v1.0.3", BOUND)))

    assert code == source.EXIT_ERROR
    assert opener.requests == []
    assert "gehört nicht in die Bewertungen" in capsys.readouterr().err


def test_internal_error_ends_with_the_exit_code_of_a_failed_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def broken(*_args: object) -> list[str]:
        raise RuntimeError("synthetischer Fehler ::error::")

    monkeypatch.setattr(source, "evaluate", broken)
    code, _opener = _run(tmp_path, monkeypatch, _Response(_tags(KNOWN_TAGS)), _Response(_head(HOTFIX)))

    captured = capsys.readouterr()
    assert code == source.EXIT_ERROR
    assert "mit einem unerwarteten Fehler abgebrochen" in captured.err
    assert "::error" not in captured.err
