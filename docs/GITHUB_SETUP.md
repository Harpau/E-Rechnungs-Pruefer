# GitHub-Einrichtung

## Repository initialisieren

### Automatisiert

Linux/macOS:

```sh
./scripts/init_git.sh https://github.com/OWNER/REPOSITORY.git
```

Windows PowerShell:

```powershell
.\scripts\init_git.ps1 -RemoteUrl https://github.com/OWNER/REPOSITORY.git
```

Die Skripte initialisieren `main`, prüfen den Index und erstellen den ersten Commit, sofern `user.name` und `user.email` konfiguriert sind. Sie führen aus Sicherheitsgründen keinen automatischen Push durch.

### Manuell

```sh
git init -b main
git add .
git diff --cached --check
git commit -m "Initial import of E-Rechnungs-Pruefer"
git remote add origin https://github.com/OWNER/REPOSITORY.git
git push -u origin main
```

Vor `git add` immer kontrollieren, dass keine Rechnung, `.env.kosit` oder `vendor/` im Projektordner liegt.

## GitHub CLI

Nach Anmeldung mit `gh auth login` kann ein neues privates Repository angelegt werden:

```sh
gh repo create REPOSITORY --private --source=. --remote=origin --push
```

Die Sichtbarkeit später nur nach einer Prüfung auf Datenschutz, Lizenzen und echte Rechnungsdaten ändern.

## Actions

Enthaltene Workflows:

- `ci.yml`: Lint, Format, Typen, Coverage, Python-Matrix, beide Windows-x64-Installer samt Installationstests und Docker-Build
- `codeql.yml`: statische Sicherheitsanalyse für Python und JavaScript
- `dependency-audit.yml`: wöchentliche Prüfung der Python-Abhängigkeiten mit `pip-audit` und Abgleich der
  gesperrten pypdf-Version mit den Sicherheitshinweisen des pypdf-Projekts
- `release.yml`: Tagprüfung, Quellartefakte, beide signierten Windows-x64-Installer, Windows-Binaries-ZIP,
  Prüfsummen und einen bewusst unveröffentlicht bleibenden GitHub-Release-Draft

Für Releases benötigt der Workflow Schreibrechte auf `contents`. Diese werden nur im Release-Job angefordert.

### Wöchentliche Abhängigkeitsprüfung

`dependency-audit.yml` läuft dienstags um 05:31 UTC und lässt sich unter **Actions → Dependency audit → Run
workflow** manuell starten. Der Workflow benötigt nur `contents: read` und keine eigens angelegten Secrets.

Die beiden `pip-audit`-Schritte lesen die PyPI-Auditdaten. Der Schritt „Check pypdf repository advisories“ ruft
zusätzlich `scripts/check_pypdf_advisories.py` auf, weil das pypdf-Projekt Sicherheitshinweise zuerst als
Repository-Advisories veröffentlicht und sie in den PyPI-Auditdaten und in der GitHub Advisory Database
wochenlang fehlen können. Das Skript liest die veröffentlichten Hinweise von `py-pdf/pypdf` über die
GitHub-REST-API. Veröffentlichte Hinweise eines öffentlichen Repositorys sind ohne Anmeldung und ohne
zusätzliche Berechtigung lesbar; der Schritt übergibt das Standard-`GITHUB_TOKEN` nur, damit statt des Limits
von 60 Anfragen je Stunde und IP-Adresse das Limit von 1.000 Anfragen je Stunde und Repository gilt. Der Schritt
läuft auch dann, wenn ein `pip-audit`-Schritt davor fehlgeschlagen ist.

Der Schritt schlägt fehl, wenn

- ein Hinweis die gesperrte pypdf-Version oder die Untergrenze aus `pyproject.toml` betrifft und nicht in
  `packaging/pypdf-advisories-reviewed.json` quittiert ist (Rückgabewert 1),
- eine Quittung veraltet ist (Rückgabewert 1) oder
- die Prüfung selbst scheitert, etwa wegen eines Netzwerk- oder API-Fehlers (Rückgabewert 2). Ein solcher Lauf
  sagt nichts über die Hinweise aus und wird wiederholt.

Bewertung und Quittierung beschreibt [`RELEASE.md`](RELEASE.md), Abschnitt 2.

Der Schritt „Check Factur-X source repository for a new state“ ruft `scripts/check_facturx_source.py` auf. Die
Prüfdateien von Factur-X EXTENDED sind an einen Commit des FNFE-MPE-Repositorys gebunden
(`packaging/kosit/components.lock.json`); ein neuerer Regelstand kann erst übernommen werden, wenn er dort
veröffentlicht ist. Das Skript liest über die GitHub-REST-API die Tags und den Stand des Standardzweigs dieses
Repositorys, wie der pypdf-Schritt ohne zusätzliche Berechtigung. Der Schritt schlägt fehl, wenn

- ein Tag erscheint, der weder gebunden noch in `packaging/kosit/facturx-source-reviewed.json` bewertet ist, oder
  der Standardzweig auf einem anderen als dem bewerteten Commit steht (Rückgabewert 1),
- der gebundene oder ein bewerteter Tag auf einen anderen Commit zeigt oder nicht mehr existiert (Rückgabewert 1)
  oder
- die Prüfung selbst scheitert (Rückgabewert 2). Ein solcher Lauf sagt nichts über den Stand aus und wird
  wiederholt.

Bei Rückgabewert 1 wird geprüft, ob der neue Stand einen neuen Regelstand von Factur-X EXTENDED enthält. Danach wird
er in `packaging/kosit/facturx-source-reviewed.json` festgehalten: ein nicht verwendeter Tag unter `tags` mit Commit,
Bewertung („älter als der gebundene Stand“ oder „nicht übernommen“), Begründung und Datum, der Stand des
Standardzweigs unter `default_branch_head`. Wird ein neuer Tag übernommen, steht er in beiden Sperrdateien und nicht
in dieser Datei; der bisher gebundene Tag wird dann als „älter als der gebundene Stand“ eingetragen. Die Datei
steuert nur diese Meldung. Welche Dateien installiert und geprüft werden, legen weiterhin allein die Sperrdateien
mit Commit und SHA-256 fest.

Ein fehlgeschlagener geplanter Lauf fällt nur auf, wenn jemand benachrichtigt wird: GitHub benachrichtigt das
Konto, das die `cron`-Zeile des Workflows zuletzt geändert hat, sofern dieses Konto Benachrichtigungen für
GitHub Actions aktiviert hat. In einem öffentlichen Repository deaktiviert GitHub geplante Workflows außerdem,
wenn 60 Tage lang keine Repository-Aktivität stattgefunden hat; der Workflow muss dann unter **Actions** wieder
aktiviert werden.

### Geschützte Signing-Umgebung

Für die Azure-Key-Vault-Signierung muss unter **Settings → Environments** eine Umgebung namens `release` eingerichtet werden:

- mindestens einen erforderlichen Reviewer festlegen und Selbstfreigabe nur dann erlauben, wenn kein zweiter berechtigter Reviewer vorhanden ist;
- Deployment nur für den Branch `main` und Tags nach dem Muster `v*` zulassen;
- Environment-Secrets `AZURE_CLIENT_ID`, `AZURE_TENANT_ID` und `AZURE_SUBSCRIPTION_ID` anlegen;
- Environment-Variablen `AZURE_KEY_VAULT_URL` und `AZURE_CODE_SIGNING_CERTIFICATE` anlegen.

Die Entra-Anwendung benötigt eine federierte GitHub-Identität für genau diese Umgebung. Bei Repositorys mit unveränderlichen OIDC-Subjects müssen Owner- und Repository-ID enthalten sein. Der Key-Vault-Service-Principal erhält am Vault die Rollen `Key Vault Reader` und `Key Vault Crypto User`.

Die Windows-Installer werden nur mit gültiger Authenticode-Signatur veröffentlicht. Der Workflow speichert weder
PFX-Datei noch Client-Secret und bricht bei fehlender oder ungültiger Signatur ab. Ein manueller Workflow-Start
auf `main` erzeugt ein signiertes, für 14 Tage aufbewahrtes Vorab-Artefakt sowie ein getrenntes, nur einen Tag
verfügbares internes Recovery-Testartefakt, veröffentlicht aber keinen GitHub Release. Das interne Artefakt wird
von Tag-Läufen und dem Publish-Job ausgeschlossen und darf wegen seines erhöhten Testkontexts ausschließlich auf
einer isolierten Wegwerf-VM verwendet werden. In einem öffentlichen Repository sind diese Actions-Artefakte
nicht vertraulich: Angemeldete GitHub-Nutzer mit Repository-Lesezugriff können sie herunterladen.

## Empfohlener Branch-Schutz

Für `main`:

- Pull Request vor Merge verlangen;
- mindestens eine Review verlangen;
- erfolgreiche Checks `quality`, `tests`, `windows-smoke` und `docker` verlangen;
- Branch aktuell halten;
- direkte Force-Pushes und Branch-Löschung verbieten;
- CodeQL-Ergebnisse aktivieren, sofern im Kontomodell verfügbar.

## Repository-Einstellungen

- Private Vulnerability Reporting aktivieren.
- Secret Scanning und Push Protection aktivieren, sofern verfügbar.
- Dependabot Alerts und Security Updates aktivieren.
- Labels `dependencies`, `python`, `github-actions` und `docker` anlegen; `.github/dependabot.yml` weist sie den
  Dependabot-Pull-Requests zu, und Dependabot kommentiert jeden Pull Request mit einem Fehler, solange sie fehlen.
- Issues und Discussions nur aktivieren, wenn sie tatsächlich betreut werden.
- keine echten Rechnungen als Issue-Anhang zulassen; auf `SUPPORT.md` verweisen.

## Releases

Ein annotierter Tag löst den Release-Workflow aus:

```sh
git tag -a vX.Y.Z -m "E-Rechnungs-Pruefer X.Y.Z"
git push origin vX.Y.Z
```

Vor dem ersten Tag kann der Workflow unter **Actions → Release → Run workflow** auf `main` manuell gestartet
werden. Nach Freigabe der Umgebung `release` werden beide signierten Installer, das Windows-Binaries-ZIP und die
Prüfsummen als kurzlebiges Actions-Artefakt bereitgestellt, ohne einen öffentlichen Release anzulegen. Das
getrennte interne Recovery-Testartefakt bleibt ausschließlich für die isolierte Abnahme bestimmt.

Ein Tag-Lauf legt nach erfolgreichen Prüfungen nur einen Draft an und lädt die taggenau erzeugten Artefakte
hoch. Der Workflow veröffentlicht den Draft nicht. Vor der manuellen Veröffentlichung müssen genau diese
Draft-Dateien gegen Inventar, Prüfsummen und Signaturen geprüft werden; ein internes Recovery-Testartefakt darf
nicht enthalten sein. In einer fokussierten Windows-11-x64-Desktop-Neuinstallation müssen aktuelle Oberfläche,
Health-Zielversion, ein einfacher synthetischer Analyseaufruf und die vollständige Deinstallation nachgewiesen
werden. Tag, Commit, Workflowlauf, Prüfsummen und Windows-/Edge-Stand werden protokolliert. Ein Fehler sperrt die
Veröffentlichung. Ein zuvor getestetes Preview-Artefakt ist wegen möglicher Build- und Signaturzeitstempel kein
byteidentischer Ersatz.

Partielle Reruns beziehen die erfolgreichen Vorjob-Artefakte über ihre unveränderlichen IDs. Ein bereits
angelegter Draft wird nur fortgesetzt, wenn vorhandene Assets byteidentisch sind; fremde oder abweichende
Dateien und ein bereits veröffentlichtes Release blockieren den Workflow.

Vorher müssen `VERSION`, `pyproject.toml`, `app/__init__.py`, KoSIT-Installer und Changelog synchron sein. Details stehen in `docs/RELEASE.md`.
