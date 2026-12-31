# Änderungsprotokoll

Alle wesentlichen Änderungen werden in diesem Dokument festgehalten. Das Projekt verwendet Semantic Versioning.

## Unveröffentlicht

### Sicherheitsaktualisierung: pypdf 7.4.2 (Quell-, Container- und Windows-Installationen)

- pypdf ist von 7.4.0 auf 7.4.2 angehoben. Quell- und Containerinstallationen verlangen jetzt `pypdf>=7.4.2,<8`; der
  Windows-Release-Lock legt pypdf 7.4.2 mit dem SHA-256 des auf PyPI veröffentlichten Wheels fest. Der Schutztest
  schließt 7.4.1 aus, weil dort die neue Grenze für ASCII85 durch einen Tippfehler zehnmal zu hoch lag. Die übrigen
  Einträge des Windows-Locks bleiben unverändert.
- Behoben ist damit GHSA-rv89-cpj4-746j (mittel): Ein Anhang mit dem Filter `/ASCII85Decode` konnte beim Auslesen
  übermäßig viel Arbeitsspeicher belegen. Der Fall liegt auf dem Lesepfad von `app/source.py`, und die
  Größenbegrenzung der Anwendung greift erst nach dem Dekodieren. Nachgestellt mit einer synthetischen PDF von
  0,07 MiB: rund 6,5 GiB zusätzlicher Speicher unter 7.4.0, rund 270 MiB unter 7.4.2. Rechnungsdaten fließen dabei
  nicht ab.
- **Noch offen** ist GHSA-rvrg-hgq3-7xhv (mittel), laut Hinweis behoben in pypdf 7.5.0. Diese Version war am
  2026-12-31 noch nicht erschienen. Berichtigung zu 2.2.2: Dort heißt es, der Hinweis betreffe nur die Textextraktion
  und sei mit 7.4.0 behoben. Das entsprach dem damaligen Stand (betroffen: Versionen vor 7.4.0). Das pypdf-Projekt hat
  den Hinweis seither auf alle Versionen vor 7.5.0 erweitert; zu den genannten Korrekturen gehört jetzt eine für
  Objektströme. pypdf entpackt Objektströme beim Auflösen von Seiten und Anhängen, also auf dem Lesepfad der
  Anwendung, und behält ihren Inhalt bis zum Ende der Verarbeitung im Speicher. Das ist mit synthetischen PDFs auch
  unter 7.4.2 nachgestellt. Der Hinweis wird deshalb nicht quittiert, und der wöchentliche Lauf von
  `dependency-audit.yml` bleibt rot, bis pypdf auf eine korrigierte Version angehoben ist.
- Zwei neue Regressionstests mit synthetischen PDFs: Eine ASCII85-kodierte Rechnungs-XML über mehrere Blockgrenzen des
  neuen Dekoders bleibt bytegenau erhalten, und die Dekodiergrenze greift. Der zweite Test scheitert unter 7.4.0.
- Aktualisierung im Quellbetrieb: Eine vorhandene `.venv` behält ihre pypdf-Version, bis die Abhängigkeiten dort
  einmalig mit `python -m pip install -r requirements.txt` neu installiert werden.

### API-Übersicht

- Die Seite `/api/docs` blieb im Browser leer: Sie lud Swagger UI von einem öffentlichen CDN, und die
  Content-Security-Policy der Anwendung blockiert solche Anfragen. Die Anwendung erzeugt die Seite jetzt selbst aus
  ihrem OpenAPI-Schema, ohne JavaScript und ohne externe Anfragen. Sie zeigt für jeden Endpunkt Angaben, Antworten
  und Antwortheader auf Deutsch. Ein Ausprobieren von Aufrufen direkt auf der Seite gibt es nicht. Die
  Content-Security-Policy, die Endpunkte und ihre Antworten ändern sich nicht; `/openapi.json` enthält zusätzlich
  deutsche Kurzbeschreibungen und nennt für `/api/xml` und `/api/examples/{example_name}` jetzt das tatsächliche
  Antwortformat `application/xml` statt JSON.

### Abhängigkeitsprüfung

- Neuer Abgleich der pypdf-Version mit den Sicherheitshinweisen des pypdf-Projekts:
  `scripts/check_pypdf_advisories.py` liest die veröffentlichten Repository-Advisories von `py-pdf/pypdf` über die
  GitHub-REST-API und meldet jeden Hinweis, dessen betroffener Versionsbereich die im Windows-Release-Lock
  gesperrte Version oder die Untergrenze aus `pyproject.toml` einschließt. Das pypdf-Projekt veröffentlicht seine
  Hinweise zuerst dort; in der GitHub Advisory Database und in den PyPI-Auditdaten, aus denen Dependabot und
  `pip-audit` lesen, können sie wochenlang fehlen. Der Workflow `dependency-audit.yml` führt den Abgleich
  wöchentlich und bei manuellem Start als zusätzlichen Schritt aus; er benötigt weiterhin nur `contents: read`
  und keine eigens angelegten Secrets. Die Anwendung und ihre Abhängigkeiten ändern sich dadurch nicht.
- Hinweise, die den Lesepfad von `app/source.py` nicht betreffen, werden nach der Bewertung in
  `packaging/pypdf-advisories-reviewed.json` mit Begründung, Datum und bewerteter pypdf-Version quittiert. Ein
  Hinweis ohne Quittung, eine Quittung für eine andere als die gesperrte Version und eine Quittung, deren Hinweis
  keine geprüfte Version mehr betrifft, lassen den Lauf fehlschlagen. Ein Test im lokalen Gate verlangt, dass alle
  Quittungen zur gesperrten Version gehören; eine Anhebung von pypdf kann die Datei damit nicht veralten lassen.
  In `docs/RELEASE.md` ersetzt das Skript die mit 2.2.2 eingeführte manuelle Abfrage; die Bewertungsregel bleibt
  und ist um die Quittung ergänzt.
- Ein Versionsbereich, der keine der von GitHub dokumentierten Formen hat, und eine fehlende Versionsangabe
  gelten als betroffen. Der Paketname eines Eintrags entscheidet nicht: Auch ein Eintrag mit fehlendem oder
  falschem Namen wird wie pypdf ausgewertet; übergangen werden nur die PyPDF2-Einträge zweier bekannter Hinweise
  von 2023. Netzwerk- und API-Fehler, unerwartete Antworten und eine Hinweisliste mit weniger als 80 Einträgen
  (am 2026-12-14 waren es 91) beenden den Lauf mit eigenem Rückgabewert als technischen Fehler und nie als
  „keine Hinweise“. Vorübergehende Fehler werden nach der Regel der Komponenten-Downloads bis zu drei Mal
  wiederholt. Text aus den Hinweisen wird vor der Ausgabe auf eine druckbare Zeile reduziert, in der die
  Kommando-Schreibweisen des Actions-Protokolls aufgebrochen sind.
- Neue Meldung für einen neuen Stand der Factur-X-Quelle: `scripts/check_facturx_source.py` liest die Tags und den
  Standardzweig des FNFE-MPE-Repositorys, an dessen Commit die Prüfdateien von Factur-X EXTENDED gebunden sind. Der
  wöchentliche Lauf von `dependency-audit.yml` schlägt fehl, sobald dort ein Tag oder ein Stand des Standardzweigs
  erscheint, der nicht in `packaging/kosit/facturx-source-reviewed.json` bewertet ist, oder sobald der gebundene
  oder ein bewerteter Tag auf einen anderen Commit zeigt. So fällt auf, wenn FNFE-MPE dort Factur-X 1.10
  veröffentlicht. Netzwerk- und API-Fehler beenden den Schritt mit eigenem Rückgabewert als technischen Fehler und
  nie als „nichts Neues“. Die Anwendung, ihre Abhängigkeiten und die gebundenen Prüfdateien ändern sich dadurch
  nicht.

## 2.2.2 – 2026-12-15

### Sicherheitsaktualisierung: pypdf 7.4.0 (Quell-, Container- und Windows-Installationen)

- pypdf, das eingebettete Rechnungs-XML aus hochgeladenen PDF-Dateien liest und damit nicht vertrauenswürdige
  Eingaben verarbeitet, ist von 7.1.0 auf 7.4.0 angehoben. Quell- und Containerinstallationen verlangen jetzt
  `pypdf>=7.4.0,<8` statt `>=7.1.0,<8`; der Windows-Release-Lock legt pypdf 7.4.0 mit dem SHA-256 des auf PyPI
  veröffentlichten Wheels fest. Der Schutztest prüft Untergrenze, Ausschluss von 7.3.1, der Reihe 6 und der
  nächsten Hauptversion 8, Lock-Version und Wheel-Digest. pypdf 7.4.0 bringt unter CPython 3.11 und neuer
  weiterhin keine eigenen Laufzeitabhängigkeiten mit; die übrigen Einträge des Windows-Locks bleiben unverändert.
- Anlass sind dreizehn Sicherheitshinweise, die das pypdf-Projekt zwischen dem 18. November und dem 14. Dezember
  2026 veröffentlicht hat und die pypdf 7.1.0 betreffen. Sie beschreiben, dass eine präparierte PDF übermäßig
  viel Arbeitsspeicher belegen kann; die Maintainer stufen alle als mittel ein. Vier davon liegen auf dem
  Lesepfad der Anwendung:
  - GHSA-5chg-c4f3-fw2p (CVE-2026-145060, behoben in 7.1.1): Beim Öffnen einer PDF mit vielen
    Querverweis-Strömen blieb deren Inhalt unnötig im Speicher.
  - GHSA-p3v2-r3fx-qpm6 (behoben in 7.1.1): Bei einer hybriden Querverweistabelle ließ sich die Eintragsgrenze
    für Querverweis-Ströme umgehen.
  - GHSA-cqpq-3wwr-f5p2 (behoben in 7.1.1): Zugriff auf einen Strom mit dem Filter `/ASCIIHexDecode`.
  - GHSA-8228-3pmm-p2wh (CVE-2026-150311, behoben in 7.2.0): Laden der eingebetteten Dateien.

  Die ersten beiden wirken schon beim Öffnen der PDF, also bevor die eigenen Grenzen der Anwendung für Anzahl und
  Größe der Anhänge greifen; davor steht nur die Uploadgrenze. Mögliche Folge ist ein stark wachsender oder
  abbrechender Prozess, kein Abfluss von Rechnungsdaten. Die Zuordnung zum Lesepfad folgt aus den Hinweistexten
  und dem Aufrufpfad in `app/source.py`; nachgestellt wurde keiner der Fälle.
- Die übrigen neun Hinweise betreffen Funktionen, die die Anwendung nicht aufruft; sie liest ausschließlich
  eingebettete Dateien und die Seitenzahl. Es sind Seitenlabels (GHSA-j9r2-rv26-5qv2), Inline-Bilder
  (GHSA-7f8r-xhw3-553h), `/Indexed`-Farbräume (GHSA-q8xc-gmv4-62h9), CMaps (GHSA-vxwm-8m4v-3m2w,
  GHSA-q6rc-4jr6-xr5p), benannte Ziele (GHSA-qhwx-25gm-r8w7), Gliederungen beim Schreiben
  (GHSA-cqgj-xrgp-fjxw), dekodierte Inhaltsströme bei der Textextraktion (GHSA-rvrg-hgq3-7xhv) und
  Artikel-Threads beim Schreiben (GHSA-897p-rv66-3vvf). Mit 7.4.0 sind auch sie behoben. Am 2026-12-14 lagen für
  pypdf 7.4.0 keine Sicherheitshinweise vor, weder beim pypdf-Projekt noch in der GitHub Advisory Database oder
  in den PyPI-Auditdaten.
- Verhaltensänderung bei verschachtelten Anhangsbäumen: pypdf durchläuft den Namensbaum der eingebetteten Dateien
  seit 7.2.0 vollständig. Bis 7.1.1 las es nur die Blätter direkt unter der Wurzel; ein Anhang unter einem
  Zwischenknoten (ISO 32000-1, 7.9.6) blieb unsichtbar. Eine Hybrid-PDF, deren Rechnungs-XML dort liegt, wurde
  deshalb mit `422 invoice_input_error` als Sicht-PDF ohne eingebettete XML-Rechnung abgelehnt und wird jetzt
  gelesen. Lag daneben ein weiterer XML-Anhang in einem Blatt direkt unter der Wurzel, wurde bisher dieser ohne
  Hinweis als Rechnung ausgewählt und ausgewertet; jetzt gilt der Vorrang bekannter Rechnungsnamen über den
  ganzen Baum. Bei solchen PDFs ändern sich damit `source.container.selected_attachment`,
  `source.container.attachment_count`, `source.invoice_xml`, `source.attachments[]` und das daraus abgeleitete
  Prüfergebnis. Die Grenze von 100 eingebetteten Dateien gilt jetzt ebenfalls für den ganzen Baum. Zwei neue
  Regressionstests mit synthetischen PDFs decken beide Fälle ab; sie scheitern unter pypdf 7.1.0.
- Zwei Randfälle bei Namensbäumen, die nicht der Norm entsprechen: Enthält die Wurzel zugleich `/Names` und
  `/Kids`, stehen die Einträge der Wurzel in `source.attachments[]` jetzt vor denen der Kindknoten statt
  dahinter; die Nummerierung gleichnamiger Anhänge folgt dieser Reihenfolge, die Auswahl der Rechnung ändert
  sich nicht. Ist `/Kids` der Wurzel kein Array, werden die Einträge unter `/Names` jetzt gelesen statt
  übergangen.
- Die bisherigen Regressionstests mit synthetischen Hybrid-PDFs laufen unter pypdf 7.4.0 unverändert durch.
  Kennwortgeschützte PDFs werden weiterhin abgelehnt, mit leerem Passwort verschlüsselte weiterhin verarbeitet,
  und eine Sicht-PDF ohne eingebettete XML gilt weiterhin nicht als E-Rechnung. pypdf begrenzt die Zahl
  eingebetteter Dateien seit 7.2.0 selbst auf 1000; die Grenze der Anwendung von 100 greift vorher und meldet
  sich mit dem bisherigen Text. Die Robustheitsänderungen von pypdf 7.1.1 bis 7.4.0 für beschädigte
  Querverweis-, Objektstrom- und Filterdaten ändern an der Behandlung nichts: Eine solche PDF wird entweder
  gelesen oder endet kontrolliert mit dem bestehenden Eingabefehler; der daran angehängte Fehlertext von pypdf
  kann anders lauten.
- Neuer Schutztest für den Lesepfad üblicher PDF-Dateien: Eine byteweise gebaute, synthetische PDF 1.5 enthält
  einen Querverweis-Strom mit PNG-Prädiktor, einen Objektstrom und einen FlateDecode-komprimierten Anhang. Die
  übrigen Test-PDFs entstehen mit dem `PdfWriter` und verwenden klassische Querverweistabellen, sodass dieser
  Pfad bisher nicht abgedeckt war; pypdf 7.4.0 hat die Prädiktor-Dekodierung in ein eigenes Modul verlegt.
- Berichtigung zu 2.2.1: Dort heißt es, zu den Härtungen aus pypdf 7.0.0 und 7.0.1 seien keine CVE- oder
  GHSA-Kennungen veröffentlicht und für pypdf 6.21.4 hätten am 2026-11-13 keine bekannten Sicherheitshinweise
  vorgelegen. Das traf nicht zu. Das pypdf-Projekt hatte am 6. und 10. November 2026 sechs Hinweise mit
  GHSA-Kennung für Versionen vor 7.0.0 beziehungsweise 7.0.1 veröffentlicht (GHSA-g7p9-v9rc-c6rj,
  GHSA-rfv5-695j-j993, GHSA-cmpx-464x-82c3, GHSA-59jv-x5x2-gg4c, GHSA-mwj3-fpmc-hjcv, GHSA-fhff-j4m8-439h), die
  damit auch 6.21.4 betrafen. Sie stehen bis heute nur als Repository-Advisories bei `py-pdf/pypdf` und fehlen
  in der GitHub Advisory Database und in den PyPI-Auditdaten, aus denen Dependabot und `pip-audit` lesen; die
  damalige Prüfung stützte sich auf diese Quellen. Für 7.1.0 lagen am 2026-11-13 tatsächlich noch keine Hinweise
  vor, und 2.2.1 enthielt die Korrekturen aus 7.0.0 und 7.0.1 bereits. `docs/RELEASE.md` nennt die Abfrage der
  Repository-Advisories jetzt als eigenen Schritt der Qualitätsprüfung.
- Aktualisierung im Quellbetrieb: `scripts/start.sh` und `scripts\start.bat` installieren Abhängigkeiten nur, wenn
  ein Import fehlschlägt. Eine vorhandene `.venv` behält deshalb ihre pypdf-Version (je nach Installationszeitpunkt
  7.1.0 bis 7.3.1), bis die Abhängigkeiten dort einmalig mit `python -m pip install -r requirements.txt` neu
  installiert werden. Die Windows-Installer enthalten pypdf 7.4.0; ein neu gebautes Container-Image installiert
  pypdf nach `requirements.txt`.

### Offizielle Prüfkomponenten (KoSIT)

- `scripts/install_kosit.py` und `scripts/prepare_windows_components.py` wiederholen einen fehlgeschlagenen
  Download einer gesperrten Komponente bis zu drei Mal nach Pausen von 2, 5 und 15 Sekunden und melden jede
  Wiederholung auf der Fehlerausgabe. Wiederholt wird nur, was vorübergehend sein kann: Zeitüberschreitungen,
  Verbindungs- und Protokollfehler, die HTTP-Statuscodes 408, 425 und 429 sowie alle Statuscodes ab 500. Dazu
  zählt der nicht standardisierte Status `618 jwt:expired`, mit dem GitHub den Abruf eines Release-Assets ablehnt,
  wenn es das Token der signierten Weiterleitung als abgelaufen ansieht; daran war ein CI-Lauf beim Laden der
  XRechnung-Konfiguration gescheitert. Eindeutige Clientfehler wie 403 oder 404 und eine abweichende Größe oder
  SHA-256-Prüfsumme beenden den Lauf weiterhin sofort. Die Bindung jeder Datei an ihre Prüfsumme und der
  Austausch erst nach vollständiger Verifikation bleiben unverändert.
- Die Windows-Vorbereitung lädt Java-Laufzeit, Validator und XRechnung-Konfiguration über dieselbe
  Download-Funktion in `scripts/kosit_components.py` wie die Factur-X-EXTENDED-Artefakte. Ein endgültig
  gescheiterter Download nennt jetzt die vollständige URL und die Zahl der Versuche.

### Windows-Build

- `scripts/install_inno_setup.ps1` wiederholt den Download des festgeschriebenen Inno-Setup-Installers nach
  derselben Regel wie die Komponenten-Downloads: bis zu drei Mal nach 2, 5 und 15 Sekunden bei
  Zeitüberschreitungen, Verbindungsfehlern, HTTP 408, 425, 429 und jedem Status ab 500. Eindeutige Clientfehler
  wie 403 oder 404 und eine abweichende SHA-256-Prüfsumme beenden den Lauf weiterhin sofort. Das Skript lädt den
  Installer in CI- und Release-Läufen bei jedem Windows-Build von GitHub Releases; bisher brach ein einzelner
  abgelehnter Abruf den Build ab.

## 2.2.1 – 2026-11-16

### Umstellung auf pypdf 7 (Quell-, Container- und Windows-Installationen)

- pypdf, das eingebettete Rechnungs-XML aus hochgeladenen PDF-Dateien liest und damit nicht vertrauenswürdige
  Eingaben verarbeitet, ist von der Versionsreihe 6 auf die Reihe 7 umgestellt. Quell- und Containerinstallationen
  verlangen jetzt `pypdf>=7.1.0,<8` statt `>=6.21.4,<7`; der Windows-Release-Lock legt pypdf 7.1.0 mit dem SHA-256
  des auf PyPI veröffentlichten Wheels fest. Die Reihe 6 hat seit 6.21.4 (2026-10-28) kein Release mehr erhalten;
  die Härtungen aus 7.0.0 und 7.0.1 sind dort nicht enthalten. Der Schutztest prüft Untergrenze, Ausschluss der
  Reihe 6 und der nächsten Hauptversion 8, Lock-Version und Wheel-Digest.
- Verhaltensänderung bei der Auswahl des Rechnungsanhangs: Anhangsnamen, die nach PDF 2.0 als UTF-8-Textstring mit
  vorangestellter Byte-Order-Mark gespeichert sind, dekodiert pypdf seit 7.0.1 korrekt. Bisher erschien ein solcher
  Name mit den Zeichen `ï»¿` am Anfang (zum Beispiel `ï»¿factur-x.xml`) und galt deshalb nicht als bekannter
  Rechnungsname; enthielt die PDF weitere XML-Anhänge, konnte ein anderer Anhang als Rechnung ausgewählt werden.
  Jetzt wird der Name unverfälscht angezeigt und behält den Vorrang bekannter Rechnungsnamen. Betroffen sind
  `source.container.selected_attachment`, `source.invoice_xml.filename` und `source.attachments[].name`
  ausschließlich bei solchen PDFs; ein neuer Regressionstest mit synthetischer PDF deckt den Fall ab.
- pypdf 7.0.0 lehnt Objektströme ab, deren Offsets nicht streng aufsteigen. Eine derart konstruierte PDF endet wie
  andere beschädigte PDFs kontrolliert mit dem bestehenden Eingabefehler, dass die PDF-Datei oder ihre
  eingebetteten Dateien nicht gelesen werden konnten. Die weiteren Härtungen aus 7.0.0 und 7.0.1 (begrenzte
  Dekodierarbeit für XFA-Formulare, strengere Bildgrößenlimits, zufällige statt aus dem Inhalt abgeleitete
  Dateikennungen beim Schreiben) betreffen Funktionen, die die Anwendung nicht aufruft: Sie liest ausschließlich
  eingebettete Dateien und die Seitenzahl. Zu diesen Härtungen sind keine CVE- oder GHSA-Kennungen veröffentlicht;
  für pypdf 6.21.4 und 7.1.0 lagen am 2026-11-13 keine bekannten Sicherheitshinweise vor. (Berichtigt in 2.2.2:
  Die Aussage zu den Kennungen und zu 6.21.4 traf nicht zu, siehe dort.)
- Die bisherigen Regressionstests mit synthetischen Hybrid-PDFs laufen unter pypdf 7.1.0 unverändert durch.
  Kennwortgeschützte PDFs werden weiterhin abgelehnt, mit leerem Passwort verschlüsselte weiterhin verarbeitet,
  und eine Sicht-PDF ohne eingebettete XML gilt weiterhin nicht als E-Rechnung. pypdf 7 entfernt lange
  angekündigte Schnittstellen sowie die Unterstützung für Python 3.9 und für cryptography vor Version 43; die
  Anwendung verwendet keine der entfernten Schnittstellen, setzt Python 3.11 voraus und bindet cryptography nicht
  ein. pypdf 7.1.0 bringt unter CPython 3.11 und neuer keine eigenen Laufzeitabhängigkeiten mit; die übrigen
  Einträge des Windows-Locks bleiben unverändert.
- Aktualisierung im Quellbetrieb: `scripts/start.sh` und `scripts\start.bat` installieren Abhängigkeiten nur, wenn
  ein Import fehlschlägt. Eine vorhandene `.venv` mit pypdf 6 bleibt deshalb unverändert, bis die Abhängigkeiten
  dort einmalig mit `python -m pip install -r requirements.txt` neu installiert werden. Die Windows-Installer
  enthalten pypdf 7.1.0; ein neu gebautes Container-Image installiert pypdf nach `requirements.txt`.

## 2.2.0 – 2026-11-06

### Geändertes Prüfverhalten: Hinweise für Automatisierungen und Upgrades

Analyseschema 2 bleibt stabil; Feldnamen und Statuswerte sind unverändert. Geändert hat sich, wann welcher Status
entsteht. Wer `assessment.official` oder den Header `X-Einvoice-Conformity-Status` automatisiert auswertet, sollte drei
Punkte prüfen:

- `unsupported` statt `indeterminate`: Eine Profilkennung ohne gebundenes Szenario (zum Beispiel `xrechnung_2.3` oder
  eine eigene CIUS) ergibt jetzt `official = unsupported` bei `processing = complete`, ohne KoSIT-Lauf. Bis 2.1.0
  lautete das Ergebnis `indeterminate` bei `processing = incomplete`. Nach `docs/AUTOMATION_INTEGRATION.md` ist das ein
  abgeschlossenes, qualifiziertes Ergebnis (Bericht versenden, weitere Kandidaten prüfen) statt eines begrenzt zu
  wiederholenden Laufs.
- Entfernte Rückfälle: `accepted` und `rejected` entstehen nur noch aus der an Szenario und Dokument-Hash gebundenen
  Berichtsdatei. Ein Lauf, dessen Ergebnis bisher aus dem Attribut `valid`, einem Textstatus, dem Rückgabecode oder
  einem Konsolenbericht abgeleitet wurde, endet jetzt `indeterminate` mit `KOSIT-REPORT` oder `KOSIT-SCENARIO`.
  `report_source` liefert nur noch `file` oder `null`.
- Vorprüfung: Weichen Szenariodatei oder Regelartefakte von der gepinnten XRechnung-Konfiguration 2026-08-31 ab, lautet
  das Ergebnis `unavailable` mit `KOSIT-CONFIG` bei `processing = incomplete`, und KoSIT wird nicht gestartet. Das
  betrifft im Quellbetrieb eine eigene Konfiguration über `KOSIT_SCENARIOS` oder `KOSIT_REPOSITORIES` und eine bis
  einschließlich 2.0.3 eingerichtete Installation (Konfiguration 2026-01-31); `python scripts/install_kosit.py --force`
  richtet den gebundenen Stand ein. Die Windows-Pakete enthalten ihn bereits. `/api/health` meldet den Stand in
  `kosit.xrechnung_configured`.

Neu und additiv sind das optionale Feld `assessment.official.scenario` und `kosit.xrechnung_configured` in
`/api/health`. Die Einzelheiten stehen in den folgenden Abschnitten, in `docs/VALIDATION.md` und in
`docs/API_MIGRATION_V2.md`.

### Offizielle Prüfung von XRechnung und EN 16931 mit gebundenem KoSIT-Bericht

- Das Regelsatzregister `app/official_rulesets.py` enthält jetzt die elf Szenarien der KoSIT-Validator-Konfiguration
  XRechnung 2026-08-31 (XRechnung 3.0.2, XRechnung Extension und XRechnung CVD jeweils für CII, UBL Invoice und UBL
  CreditNote, soweit die Konfiguration das Szenario kennt, sowie EN 16931 für alle drei Wurzelelemente). Die Auswahl
  liest neben `GuidelineSpecifiedDocumentContextParameter/ID` (CII) nun auch `cbc:CustomizationID` (UBL Invoice und
  CreditNote) exakt und unnormalisiert aus dem Originalbaum; Leerraum, Kommentare, abweichende Schreibweise, mehrere
  Kennungen oder eine Kennung am falschen Wurzelelement erhalten wie bei Factur-X EXTENDED die internen Hinweise
  `PROFILE-002` beziehungsweise `PROFILE-003` und keine offizielle Prüfung.
- Verhaltensänderung: Eine Profilkennung ohne gebundenes Szenario (zum Beispiel `xrechnung_2.3`, eine eigene CIUS oder
  eine UBL-Gutschrift mit XRechnung-Extension-Kennung) ergibt `assessment.official.status = unsupported` ohne
  KoSIT-Lauf; die Verarbeitung bleibt `complete`. Bisher wurde KoSIT ungebunden gestartet und das Ergebnis als
  `indeterminate` mit unvollständiger Verarbeitung ausgewiesen. Die Profilfamilien XRechnung und EN 16931 allein
  schalten keine gebündelte Prüfung mehr frei; nur die exakte Szenarioauswahl tut das.
- Jeder KoSIT-Lauf ist jetzt gebunden. Der VARL-Bericht aus `rechnung-report.xml` wird für XRechnung und EN 16931
  genauso wie für Factur-X EXTENDED an VARL-Namespace, Prüf-Engine, den erwarteten Szenarionamen, den SHA-256-Hash
  der übergebenen XML-Bytes und genau eine ausdrückliche Annahme oder Ablehnung gebunden. Fehlendes oder abweichendes
  Szenario (`rep:noScenarioMatched`, falscher Name) ergibt `indeterminate` mit `KOSIT-SCENARIO`, jeder andere
  Bindungsfehler `indeterminate` mit `KOSIT-REPORT`; ein widersprüchlicher Rückgabecode bleibt die Warnung
  `KOSIT-RESULT-MISMATCH`. Die Rückfälle auf das Attribut `valid`, textuelle Statuswerte, den Rückgabecode und auf
  Berichte aus `stdout`, `stderr` oder dem `[Format error!]`-Wrapper sind entfernt. `report_source` liefert nur noch
  `file` oder `null`; die Werte `stdout`, `stderr` und `stderr-format-error` bleiben im Schema deklariert, werden aber
  nicht mehr erzeugt.
- Vor jedem XRechnung- oder EN-16931-Lauf müssen die konfigurierte Szenariodatei und die 25 von den Szenarien
  geladenen XSD-, Schematron- und Report-Stylesheets mit Größe und SHA-256 der gepinnten Konfiguration 2026-08-31
  vorhanden sein; zulässig sind genau eine Szenariodatei und genau ein Ressourcenverzeichnis. Jede Abweichung ergibt
  `unavailable` mit Klartextbefund `KOSIT-CONFIG`, ohne dass Java gestartet wird. Die Sperrdateien bleiben unverändert
  (`schema_version` 2); die Hashes stehen im Register, die Integrationssuite prüft sie gegen die frisch installierte
  Konfiguration.
- Die Zusammenfassung einer offiziellen Prüfung nennt Prüfszenario, Regelstand und Herausgeber, zum Beispiel
  `Prüfszenario: EN16931 XRechnung (UBL Invoice). Regelstand: XRechnung 3.0.2 / Validator-Konfiguration 2026-08-31 /
  EN 16931 1.3.16 / XRechnung-Schematron 2.6.0 (KoSIT)`. `assessment.official` erhält das optionale Feld `scenario`
  mit dem gebundenen Szenarionamen; der PDF-Bericht zeigt es als Zeile „Prüfszenario“. Analyseschema 2 bleibt stabil
  (`docs/API_MIGRATION_V2.md`).
- `/api/health` meldet zusätzlich `kosit.xrechnung_configured`: ob die gebundene XRechnung-Konfiguration vollständig
  und unverändert eingerichtet ist. `kosit.configured` behält seine bisherige Bedeutung (JAR, Java, Szenariodatei und
  Ressourcenverzeichnis vorhanden).
- Neue synthetische Fixtures `tests/fixtures/xrechnung-3.0-*.xml` (CII-Rechnung, UBL-Rechnung, UBL-Gutschrift, eine
  Ablehnung mit `BR-DE-6`), die Regressionssuite `tests/test_kosit_xrechnung.py` mit synthetischen Berichten für alle
  elf Szenarien und sämtliche Bindungsfehler sowie die Integrationssuite `tests/test_kosit_xrechnung_integration.py`
  (Marker `kosit_integration`) mit dem echten Validator: Register gegen die installierte `scenarios.xml`, Annahme für
  XRechnung CII, UBL Invoice und UBL CreditNote sowie EN 16931, Extension- und CVD-Bindung, Schematron-Ablehnung mit
  Regelkennung aus dem Attribut `code`, Hash im Bericht gleich Original, falsches und fehlendes Szenario, manipulierte
  Konfiguration. CI und Release-Workflow führen beide Integrationssuiten aus; die Windows-Pakettests prüfen zusätzlich
  einen gebundenen XRechnung-Annahmefall.

### Windows-Installationen mit langen Pfaden

- Fehlerbehebung: Die Vorprüfung der offiziellen Prüfung liest das Validator-JAR, die Szenariodatei und alle
  gebundenen Regelartefakte unter Windows über erweiterte Pfade (`\\?\`). Bisher öffnete Python diese Dateien mit
  einfachen Pfaden. Liegt ein Pfad bei 260 Zeichen oder mehr und ist `LongPathsEnabled` nicht gesetzt, öffnet Windows
  ihn so nicht; die Vorprüfung meldete die Datei dann als fehlend (`unavailable` mit `KOSIT-CONFIG`,
  `kosit.facturx_extended_configured` gleich `false`), obwohl KoSIT sie lesen kann. Betroffen waren nur ungewöhnlich
  lange Installationsziele: seit 2.1.0 der Factur-X-EXTENDED-Dateisatz, mit der neuen Hashbindung der
  XRechnung-Konfiguration ohne diese Korrektur auch XRechnung und EN 16931. Die Hashbindung selbst und die an Java
  übergebenen Pfade bleiben unverändert.
- Regressionstests in `tests/test_kosit.py` und `tests/test_kosit_extended.py` weisen nach, dass jeder Dateizugriff
  der Vorprüfung über den erweiterten Pfad läuft. Der Windows-Lauf der CI prüft zusätzlich einen echten
  Installationsbaum mit Pfaden über 260 Zeichen bei abgeschaltetem `LongPathsEnabled`. Der
  Windows-10-Kompatibilitätslauf in `docs/RELEASE.md` verlangt jetzt, dass der Healthcheck im langen
  Installationsziel beide gebundenen Konfigurationen als eingerichtet meldet.

### Darstellung

- Startseite, HTML-Bericht und PDF-Bericht zeigen in der Fußzeile den sichtbaren Hinweis „Diese Anwendung ist eine
  Anwendung der Norm EN 16931 (DIN EN 16931-1, elektronische Rechnung).“, wie die DIN-Nutzungsbedingungen der Norm es
  für darauf aufbauende Anwendungen verlangen. Der Text stammt aus einer gemeinsamen Konstante in
  `app/report_presentation.py`; ein Test prüft alle drei Ausgaben.

## 2.1.0 – 2026-11-04

### Offizielle Prüfung von Factur-X EXTENDED

- Eine CII-Rechnung mit exakt der Kennung `urn:cen.eu:en16931:2017#conformant#urn:factur-x.eu:1p0:extended` wird
  jetzt offiziell gegen Factur-X 1.09.2 EXTENDED geprüft, sobald die Artefakte über `scripts/install_kosit.py`
  eingerichtet sind. Das neue Register `app/official_rulesets.py` bindet Wurzelelement, Namespace und die rohe
  Kennung aus dem Originalbaum an genau einen Regelsatz; Leerraum, Kommentare, abweichende Schreibweise, ähnliche
  Kennungen, mehrere Kennungen oder eine UBL-Datei mit derselben Kennung schalten keine Prüfung frei und erhalten
  bei Leerraum oder Kommentaren den internen Hinweis `PROFILE-002`, bei mehreren Kennungen `PROFILE-003`.
- Der Extended-Lauf verwendet eigene Szenario- und Ressourcenpfade (`KOSIT_FACTURX_EXTENDED_SCENARIOS`,
  `KOSIT_FACTURX_EXTENDED_REPOSITORIES`, automatisch unter `vendor/kosit/facturx-extended/`). Vor jedem Start
  müssen alle gebundenen Artefakte mit Größe und SHA-256 vorhanden sein; andernfalls lautet der offizielle Status
  `unavailable` mit Klartextbefund. Der XRechnung-Pfad bleibt davon unberührt.
- Der VARL-Bericht eines Extended-Laufs wird an Szenarioname, Dokument-Hash (SHA-256) und genau eine ausdrückliche
  Annahme oder Ablehnung gebunden. Fehlendes Szenario, abweichender Hash, unbekannter Algorithmus, ungültiges Base64,
  fehlende, doppelte oder widersprüchliche Bewertung und ein falscher Namespace ergeben `indeterminate` mit den
  Verarbeitungsbefunden `KOSIT-SCENARIO` beziehungsweise `KOSIT-REPORT`; weder das Attribut `valid` noch der
  Prozess-Rückgabecode ersetzen die Entscheidung. Regelkennungen stammen aus dem Attribut `code` der Berichtsmeldungen,
  Befunde tragen Profil und Regelstand.
- Für alle Prüfpfade gilt: Ein KoSIT-Bericht mit `rep:noScenarioMatched` ist keine Ablehnung mehr, sondern
  `indeterminate` mit dem Befund `KOSIT-SCENARIO`.
- Der KoSIT-Prozess erhält eine eigene, sofort geschlossene Pipe als Standardeingabe. KoSIT prüft beim Start mit
  `System.in.available()`, ob eine Eingabe über stdin kommt; ein geerbter stdin-Handle, der keine Pipe ist (etwa
  `NUL` auf CI-Runnern), ließ den Validator unter Windows mit `java.io.IOException: Incorrect function` abbrechen,
  bevor ein Bericht entstand. Das betraf jeden KoSIT-Lauf in solchen Umgebungen, nicht nur Factur-X EXTENDED.
- Die Zusammenfassung einer Extended-Prüfung nennt Regelstand und Herausgeber (`Factur-X 1.09.2 EXTENDED /
  FNFE-MPE France_RFE v1.4.0.03 (a63e6b5)`), weist den Regelstand als Festlegung des Prüfers aus und stellt klar,
  dass nur die XML und nicht die PDF-Konformität geprüft wurde. Browseransicht, HTML- und PDF-Bericht zeigen
  denselben Text über den gemeinsamen Präsentationsvertrag.
- Befunde mit einer der zwölf Regeln, die im Release 1.09.2 eine bekannte, in FNFE `fix-FR04` korrigierte
  Abweichung haben (`BR-FXEXT-S/Z/E/AE/IC/G/O/AF/AG-01`, `BR-FXEXT-CO-10/12/13`), erhalten zusätzlich den
  Infobefund `KOSIT-RULE-NOTICE` auf der Verarbeitungsachse; der offizielle Befund bleibt unverändert.
- `/api/health` nennt unter `kosit.components` zusätzlich `facturx_extended` (`1.09.2`) und
  `facturx_extended_source` und meldet in `kosit.facturx_extended_configured`, ob das Extended-Regelpaket
  vollständig und unverändert eingerichtet ist. `docs/VALIDATION.md`, `docs/ARCHITECTURE.md` und `README.md`
  beschreiben Auswahl, Bindung, Statusmatrix, bekannte Abweichungen und die Grenzen der Prüfung.
- Grenzen der Prüfung: Die Kennung `urn:factur-x.eu:1p0:extended` nennt keine Spezifikationsversion; der
  Regelstand 1.09.2 ist eine Festlegung des Prüfers. Der FNFE-Hotfix `fix-FR04` aus v1.4.0.04 wird nicht verwendet.
  Geprüft wird ausschließlich die XML, nicht die PDF/A-Konformität einer Hybrid-PDF. Installer und Windows-Pakete
  verwenden nur die Apache-2.0-lizenzierten Validierungsartefakte von FNFE-MPE; Spezifikationstexte,
  Codelisten-Tabellen, Beispielrechnungen und Logos aus dem FeRD-Paket werden nicht verteilt.

### Abnahme mit echten Regelläufen

- Neue Integrationssuite `tests/test_kosit_facturx_extended_integration.py` mit dem registrierten Marker
  `kosit_integration`: Ohne `EINVOICE_KOSIT_INTEGRATION=1` wird sie übersprungen; mit gesetzter Variable schlagen
  fehlende, unvollständige oder manipulierte Komponenten und fehlendes Java fehl statt zu überspringen. Sie prüft mit
  dem echten KoSIT-Validator und den gebundenen Artefakten echte Annahme und Ablehnung mit Regelkennungen, fehlende
  Dateien und falsche Hashes (`unavailable`), falschen Szenarionamen und fehlendes Szenario (`indeterminate`),
  Start- und Zeitüberschreitungsfehler, ähnliche Kennungen und UBL ohne Freischaltung, bytegleiche Übergabe und
  unveränderten Export über `/api/xml`, unveränderte EN-16931-/XRechnung-Kontrollfälle, den Health-Endpunkt und
  das Fehlen externer Referenzen in den installierten Artefakten.
- `ci.yml` und `release.yml` führen die Suite in einem eigenen Schritt unmittelbar nach der Bereitstellung der
  gebundenen Java- und KoSIT-Komponenten aus. `scripts/test_windows_package.ps1` und
  `scripts/test_windows_service_package.ps1` prüfen zusätzlich einen Factur-X-EXTENDED-Annahme- und -Ablehnungsfall
  im installierten Desktop- und Dienstpaket; der Paket-Healthcheck verlangt `kosit.facturx_extended_configured`.

### Offizielle Prüfkomponenten (KoSIT)

- Die Sperrdateien `packaging/kosit/components.lock.json` und `packaging/windows/components.lock.json` tragen
  `schema_version` 2 und binden zusätzlich die Komponente `facturx_extended`: die Validierungsartefakte für Factur-X
  1.09.2 EXTENDED (vier XSD, Schematron, kompilierte XSLT, Codelisten und LICENSE) aus dem Repository
  `fnfempe/France_RFE` von FNFE-MPE, Tag v1.4.0.03, Commit `a63e6b538bdaff460f17c38dc1bc5455cf1ba35a`, je Datei mit
  Größe und SHA-256 an diesen Commit gebunden (Apache License 2.0). Die Dateien sind bytegleich mit dem technischen
  Teil des FeRD-Pakets ZUGFeRD 2.5.2 vom 04.08.2026. Die Loader lehnen Branch- oder Tag-Referenzen, Nicht-HTTPS-URLs,
  absolute oder aufsteigende Zielpfade, unter Windows kollidierende Zielnamen und unvollständige Hashes ab.
- `scripts/install_kosit.py` lädt diese Artefakte zusätzlich zu Validator und XRechnung-Konfiguration, legt sie unter
  `vendor/kosit/facturx-extended/` ab, kopiert die versionierte Szenariodatei
  `packaging/kosit/facturx-extended/scenarios.xml` und `resources/default-report.xsl` aus der XRechnung-Konfiguration
  dorthin, schreibt `SOURCE.txt` mit Herkunft und Hashliste und ergänzt `.env.kosit` um
  `KOSIT_FACTURX_EXTENDED_SCENARIOS` und `KOSIT_FACTURX_EXTENDED_REPOSITORIES`. Eine vorhandene Installation
  aus 2.0.x wird mit `python scripts/install_kosit.py --force` aktualisiert; ohne die Extended-Artefakte bleibt der
  offizielle Status einer Factur-X-EXTENDED-Rechnung `unavailable`, EN-16931- und XRechnung-Prüfungen laufen
  unverändert.
- Installer und `scripts/prepare_windows_components.py` tauschen `vendor/kosit` beziehungsweise `runtime/java` erst
  nach vollständiger Verifikation aller Komponenten aus, sichern den bisherigen Baum und nehmen den Austausch bei
  jedem Fehler zurück; `.env.kosit` wird atomar geschrieben und bleibt bei einem Fehlschlag unverändert. Die
  gemeinsame Logik liegt in `scripts/kosit_components.py`.
- `scripts/build_release.py` gibt genau die Datei `packaging/kosit/facturx-extended/scenarios.xml` für das
  Repository-ZIP frei, nicht das Verzeichnis; `MANIFEST.in` nimmt sie in die Source Distribution auf. `THIRD_PARTY.md`
  nennt die Herkunft und Lizenz der Artefakte; `.env.example` nennt die neuen Schlüssel und das JAR 1.6.3.

### Tests

- Synthetische Fixtures unter `tests/fixtures/` für Factur-X EXTENDED: gültige Rechnung, gültige Rechnung mit
  Unterpositionen, XSD-Fehler, Schematron-Verstoß, Kennungen mit Leerraum, Kommentaren, abweichender Schreibweise,
  `#compliant#`, Suffix, ZUGFeRD-2.0-Kennung und doppeltem Kontextparameter, eine UBL-Rechnung mit derselben Kennung
  sowie 15 synthetische KoSIT-VARL-Berichte nach dem Aufbau von Validator 1.6.3. Die CII-Fixtures wurden gegen die
  echten Regeln geprüft; die Tests sichern, dass ähnliche Kennungen keine offizielle Prüfung freischalten.

## 2.0.5 – 2026-11-02

### Windows-Dienst-Installer

- Behebt den in der 2.0.4-Abnahme dokumentierten Befund F-002: Ein stilles Update des Windows-Dienstes ohne
  `/TASKS` setzte den Starttyp seit 1.4.0 auf `Manual` statt `Automatic (Delayed Start)`, weil die Inno-Setup-Aufgabe
  `systemstart` das Flag `checkedonce` trug und deshalb bei jeder Folgeinstallation abgewählt wurde. Das Flag ist
  entfernt; der Dienst-Installer belegt die Aufgabe **Beim Systemstart starten (verzögert)** bei einem Update aus
  dem tatsächlichen Starttyp des vorhandenen Dienstes vor (`Automatic` → gewählt, `Manual` oder `Disabled` →
  abgewählt) und ignoriert die von Inno Setup gespeicherte Aufgabenauswahl früherer Läufe (`UsePreviousTasks=no`).
  Eine ausdrückliche Angabe per `/TASKS=`, `/MERGETASKS=` oder `/LOADINF` mit `Tasks=` behält Vorrang. Ein bewusst
  auf `Manual` gesetzter Dienst bleibt damit auch nach einem Update manuell; ein `Disabled`-Dienst wird wie bisher
  zu `Manual`. Der Workaround aus den 2.0.4-Release-Notes (`/MERGETASKS="systemstart"` beziehungsweise
  `sc.exe config ERechnungsPrueferService start= delayed-auto`) ist nicht mehr erforderlich. Das Installerprotokoll
  nennt die Herkunft der Vorbelegung.
- `scripts/test_windows_service_package.ps1` prüft zusätzlich drei stille Updates ohne `/TASKS`: Am laufenden
  Dienst bleibt `Automatic (Delayed Start)` erhalten; ein per `sc.exe` wieder auf verzögerten Autostart gesetzter
  Dienst bleibt automatisch, obwohl Inno Setup die Aufgabe als abgewählt gespeichert hat; ein per `sc.exe` auf
  `Manual` gesetzter Dienst bleibt manuell, obwohl Inno Setup die Aufgabe als gewählt gespeichert hat. Der Test
  läuft unverändert im CI-Job „Windows package and smoke test“ und im signierten Release-Workflow.

### Unterstützte Python-Versionen

- Python 3.15 wird als Laufzeit unterstützt. Die CI-Matrix testet die Anwendung zusätzlich zu Python 3.11 bis 3.14
  unter Python 3.15, und das Docker-Image baut auf `python:3.15-slim` statt `python:3.13-slim` auf. Die
  Mindestversion bleibt Python 3.11; Quality-Gate, Dependency-Audit, Windows-Paket und Release-Build bleiben
  unverändert auf CPython 3.13.

## 2.0.4 – 2026-10-31

### Release-Paketierung

- `scripts/build_release.py` schließt den lokalen Ordner `.claude/` (Claude-Code-Session-Worktrees und lokale
  Einstellungen) aus dem Repository-ZIP aus. Lokale Builds aus einem Checkout mit Session-Worktrees haben diese
  bisher mitverpackt; CI-Builds waren nicht betroffen.

### Offizielle Prüfkomponenten (KoSIT)

- Die Sperrdateien `packaging/kosit/components.lock.json` und `packaging/windows/components.lock.json` binden
  KoSIT Validator 1.6.3 statt 1.6.2 und die XRechnung-Validator-Konfiguration 2026-08-31 statt 2026-01-31,
  weiterhin für XRechnung 3.0.2. Enthalten sind die CEN-EN-16931-Regeln 1.3.16 statt 1.3.15 und das
  XRechnung-Schematron 2.6.0 statt 2.5.0. Installer, Windows-Build, `/api/health`, Dokumenttyp-Registry und
  Dokumentation nennen denselben Stand; Szenarionamen und Archivaufbau der Konfiguration sind unverändert.
  Validator 1.6.3 behebt GHSA-hg2c-p2m3-q29m im von der Anwendung nicht verwendeten Modus `STRICT_LOCAL`.
- Die Dokumenttyp-Registry heißt jetzt `CEN-EN16931-validation-1.3.16`. Mit CEN 1.3.16 wechseln die
  UNTDID-1001-Codes `502` (Selbst ausgestellte Factoring-Gutschrift) und `503` (Vorauszahlungsgutschrift) bei UBL
  von der `Invoice`- in die `CreditNote`-Liste. Eine UBL-`CreditNote` mit diesen Codes gilt in der internen
  Vorprüfung nun als kompatibel; eine UBL-`Invoice` mit `502` oder `503` erhält den Befund `BR-CL-01`
  „Rechnungsartcode passt nicht zum UBL-Wurzelelement“. Die UBL-`Invoice`-Liste umfasst damit 50 und die
  UBL-`CreditNote`-Liste 13 Codes; der Gesamtumfang von 62 Codes und die CII-Liste bleiben unverändert.
- Regeländerungen der Upstream-Artefakte, die bei einer offiziellen KoSIT-Prüfung sichtbar werden können und
  keine Anwendungsheuristiken sind: XRechnung-Schematron 2.6.0 hebt `BR-TMP-2` (BT-124 „External document
  location“ muss eine absolute URL mit gültigem Schema sein) von `warning` auf `fatal` und führt `BR-TMP-4`,
  `BR-TMP-5` und `BR-TMP-7` (CII) sowie `BR-TMP-6` (UBL, Datumsformat JJJJ-MM-TT) als Warnungen ein. Die
  Konfiguration 2026-08-31 setzt `CII-SR-465` und `CII-SR-466` auf `error` sowie `CII-SR-475` und `CII-SR-476`
  auf `information`. Die Anwendung wertet weiterhin ausschließlich `<rep:accept/>` beziehungsweise
  `<rep:reject/>` des VARL-Berichts aus.

### Sicherheitswartung der Java-Laufzeit (Windows-Paket)

- Die im Windows-Paket gebündelte Java-Laufzeit ist in `packaging/windows/components.lock.json` von Eclipse Temurin
  JRE 21.0.11+10 auf 21.0.13+9 angehoben (`OpenJDK21U-jre_x64_windows_hotspot_21.0.13_9.zip`; SHA-256 lokal
  nachgerechnet und mit der veröffentlichten Prüfsumme abgeglichen). 21.0.13 schließt die OpenJDK-Advisories vom
  2026-07-21 (elf OpenJDK-CVEs, höchster CVSS 7.5, betroffen bis 21.0.11) und vom 2026-10-20 (höchster CVSS 7.0 für
  OpenJDK, darunter drei Befunde in `xml/jaxp`; betroffen bis 21.0.12.1). Die Zwischenversionen 21.0.12 und 21.0.12.1
  wurden bewusst übersprungen.
- Zum Oracle Security Alert CVE-2026-91403 vom 2026-10-21 (kompromittierte eMudhra-Zwischenzertifikate): Temurin
  21.0.13+9 baut seinen Truststore aus Mozillas Zertifikatsdaten NSS 3.131.1 und enthält die Wurzeln, die diese
  Zwischenzertifikate signiert haben („AAA Certificate Services“, „emSign ECC Root CA - G3“), nicht mehr; verblieben
  ist nur „emSign Root CA - G1“. Ketten über die kompromittierten Zwischenzertifikate validieren damit nicht.
  Nicht enthalten sind die zusätzliche explizite Sperrliste aus OpenJDK 21.0.13.0.2 (16 Einträge in
  `blocked.certs`) und die Entfernung der übrigen emSign-Wurzeln aus OpenJDK 21.0.13.0.3; Adoptium hat dafür keinen
  gesonderten Build angekündigt. Für dieses Paket besteht ohnehin kein Angriffspfad, weil die Laufzeit ausschließlich
  den lokalen KoSIT-Prozess ohne Netzwerk- oder TLS-Verbindungen bedient. Die Einträge werden mit dem nächsten
  regulären Temurin-Update geprüft.
- Der wöchentliche pip-audit-Workflow deckt die Java-Laufzeit nicht ab; der Pin wird manuell gepflegt. Eigene
  Prüflogik, Darstellung, Analyseschema und Bedienung sind von diesem Wechsel nicht betroffen.

### Sicherheitswartung der Abhängigkeiten (Windows-Paket)

- pypdf, das eingebettete Rechnungs-XML aus hochgeladenen PDF-Dateien liest und damit nicht vertrauenswürdige
  Eingaben verarbeitet, ist im Windows-Paket von 6.21.1 auf 6.21.4 aktualisiert. Die Versionen 6.21.2 bis 6.21.4
  schließen zehn Befunde, bei denen fehlerhafte oder verschlüsselte PDFs lange Laufzeiten, Endlosschleifen oder
  hohen Speicherverbrauch auslösen konnten: CVE-2026-115572, -115580 und -115585 (behoben in 6.21.2),
  CVE-2026-119206 bis -119209 (6.21.3) sowie CVE-2026-119203 bis -119205 (6.21.4). Quell- und
  Containerinstallationen verlangen jetzt mindestens pypdf 6.21.4 statt 6.19; der Schutztest prüft Untergrenze,
  Lock-Version und Wheel-Digest.
- Die Regressionstests mit synthetischen Hybrid-PDFs laufen unter pypdf 6.21.4 unverändert durch. pypdf begrenzt
  zusätzlich die Größe klassischer Xref-Tabellen und die Anzahl der Einträge in Querverweis-Streams und erkennt
  Schleifen beim Kopieren von Wörterbuchobjekten; derart konstruierte PDFs enden kontrolliert mit dem bestehenden
  Eingabefehler, dass die PDF-Datei oder ihre eingebetteten Dateien nicht gelesen werden konnten. Eine Sicht-PDF
  ohne eingebettete XML gilt weiterhin nicht als E-Rechnung.
- certifi ist von 2026.7.22 auf 2026.10.23 angehoben (PYSEC-2026-4320 / GHSA-6q48-6c7w-9gw2, behoben ab
  2026.10.18). Wie bei der Java-Laufzeit geht es um den eMudhra-Vorfall: Das Zertifikatsbündel enthält die Wurzeln
  „emSign ECC Root CA - G3“, „emSign ECC Root CA - C3“ und „emSign Root CA - C1“ nicht mehr (lokal zwischen beiden
  Wheels verglichen, 118 statt 121 Einträge); verblieben ist „emSign Root CA - G1“. Im Windows-Paket benötigen nur
  httpx und httpcore der gelockten Test- und Buildumgebung certifi. Die Anwendung baut bei der Rechnungsprüfung
  keine TLS-Verbindungen auf; Installer- und Buildskripte laden Komponenten über `urllib` der Standardbibliothek
  und prüfen sie gegen die SHA-256-Werte der Sperrdateien.
- Pillow ist in `requirements-release.txt` und `requirements-build.txt` von 12.3.0 auf 13.0.0 angehoben (39 Befunde:
  PYSEC-2026-4326 bis -4343, CVE-2026-96638, -96640 und -96778, siebzehn CVEs aus den Bereichen CVE-2026-112390 bis
  -112406 und -112891 bis -112900 sowie GHSA-78g4-xqwv-q3g8). Im Paket zeichnet Pillow nur das Tray-Symbol des
  Desktop-Starters (`Image.new`, `ImageDraw`) und ist Pflichtabhängigkeit von reportlab; hochgeladene Dateien
  werden nicht mit Pillow dekodiert, und der PDF-Bericht bettet keine Rasterbilder ein. Pillow 13 entfernt lange
  angekündigte Schnittstellen und die Unterstützung für Python 3.10; der Desktop-Starter verwendet keine der
  entfernten Schnittstellen, und das Paket baut auf CPython 3.13 auf.
- setuptools ist von 83.0.0 auf 84.2.1 angehoben (GHSA-xmj3-9gf7-h52w, Schweregrad niedrig: Pfadausbruch unter
  Windows über `namespace_packages.txt` bei der veralteten Egg-Installation eines Wheels; behoben ab 84.1.0).
  setuptools ist nur als Pflichtabhängigkeit von PyInstaller in der Build- und Testumgebung enthalten; die
  Anwendung importiert es nicht.
- Die transitiven Pins des Locks erfüllen die Abhängigkeitsangaben der neuen Versionen unverändert; weitere
  Einträge waren nicht anzupassen. Der wöchentliche Dependency-Audit des gelockten Windows-Pakets, seit dem Lauf
  vom 2026-10-27 mit 52 Befunden in diesen vier Paketen rot, ist damit wieder ohne Befund. Eigene Prüflogik,
  Darstellung, Analyseschema und Bedienung sind von diesem Wechsel nicht betroffen.

## 2.0.3 – 2026-10-18

### Sicherheitswartung der Abhängigkeiten

- pypdf, das eingebettete Rechnungs-XML aus PDF-Dateien liest, ist im Windows-Paket von 6.15.0 auf 6.21.1
  aktualisiert. Quell- und Containerinstallationen verlangen mindestens pypdf 6.19, die erste Version ohne die
  gemeldeten Befunde PYSEC-2026-3910, -3911, -3913 und -4153 bis -4160.
- Die gelockte Windows-Build- und Testumgebung verwendet HTTPX2 und HTTPCore2 2.13.1 statt 2.9.1
  (PYSEC-2026-3844 bis -3849) sowie pip 26.2.1 statt 26.1.2 (PYSEC-2026-3721). Die Anwendung selbst importiert
  diese Pakete nicht.
- Wohlgeformte Hybrid-PDFs werden unverändert verarbeitet. Durch die neue pypdf-Version werden beschädigte
  Anhang- oder Seitenbäume teilweise toleranter gelesen, und Anhangsstreams mit mehr als 16 Filtern werden als
  nicht auslesbar abgewiesen. Eine Sicht-PDF ohne eingebettete XML gilt weiterhin nicht als E-Rechnung.
- Der wöchentliche Dependency-Audit des gelockten Windows-Pakets ist damit wieder ohne Befund. Eigene Prüflogik,
  Darstellung, Analyseschema und Bedienung bleiben gegenüber 2.0.2 unverändert.

## 2.0.2 – 2026-08-17

### Windows-Oberfläche und KoSIT-Ausführung

- HTML, JavaScript und CSS werden über eine aus Anwendungsversion, Analyseschema und Assetinhalt berechnete
  UI-Revision ausgeliefert. Die Startseite ist nicht cachebar, statische Dateien besitzen inhaltsadressierte
  Pfade, und veraltete offene Browser-Tabs werden kontrolliert mit `409 ui_version_mismatch` oder nach einem
  Prozessneustart mit `403 desktop_session_error` samt Wiederöffnungshinweis beendet. Damit
  kann nach einem Update kein gemischter HTML-/JavaScript-Stand mehr den bisherigen Fehler
  `Cannot set properties of null` bei einer KoSIT-Prüfung auslösen.
- Desktop- und Dienst-Pakettests prüfen den Revisionsvertrag, die Cache-Header, einen veralteten Browseraufruf
  und weiterhin einen davon unabhängigen Bearer-API-Aufruf. Die manuelle Abnahme ist risikobasiert reduziert:
  Windows 10 22H2 erhält einen Best-Effort-Neuinstallations-/Lauffähigkeits-Smoke einschließlich des langen
  XSD-Zielpfads; unter Windows 11 verbleiben die fokussierten Desktop- und Dienst-Upgrades von 2.0.1. Historische
  Upgrades, Reboot-/Recovery-, Identitäts- und Performanceprüfungen sind nur noch anlassbezogen verpflichtend.
- Der Desktop-Lebenszeit-Mutex bleibt bis zum betriebssystemseitigen Prozessende geöffnet. Installer und
  Uninstaller beginnen dadurch erst nach dem Abbau des Python-Interpreters und geladener nativer Module mit dem
  Dateiaustausch. Der Windows-Pakettest verlangt nach der regulären Deinstallation den vollständig entfernten
  Installationsbaum und erhält bei Resten Uninstall-Log sowie ein maschinenlesbares Inventar.
- Der schlanke Öffnen-Client des Windows-Dienstpakets lädt beim Start keine Browser-Assets mehr. Fehler vor oder
  während seiner internen Ausführung enden kontrolliert und ohne modalen PyInstaller-Dialog, sodass ein
  unbeaufsichtigter Installer nicht auf eine unsichtbare Fehlerbestätigung wartet.

### Prüfung und Analyseschema 2

- Vorhandene, aber unparsebare Pflichtwerte wie ein ungültiges Rechnungsdatum oder `NaN` als Zahlbetrag führen
  nun zu expliziten Formatfehlern. Sie können beim Aufbau des öffentlichen Modells nicht mehr als `null`
  verschwinden und gleichzeitig den internen Status `clear` erzeugen.
- Befundvorkommen trennen den nullbasierten Arrayindex einer Rechnungsposition von ihrer fachlichen Kennung.
  Eine Position mit der Kennung `42` verweist daher korrekt auf `/lines/0` und behält `42` separat als
  `identifier`.
- Rechnungswerte oberhalb der dokumentierten Feldlängen führen kontrolliert und ohne Rückgabe des Werts zu
  HTTP 422 `invoice_input_error`; andere interne Modellfehler bleiben weiterhin sichtbar und werden nicht
  pauschal als Eingabefehler maskiert.
- Große Dezimalwerte innerhalb des begrenzten Verarbeitungsbudgets bleiben bei Berechnungen sowie in API-,
  HTML- und PDF-Ausgaben exakt. Finanzielle Operanden mit mehr als 4.096 Ziffern werden kontrolliert und ohne
  Rückgabe des Werts mit HTTP 422 abgewiesen, statt einen internen Fehler auszulösen.

### XML-Sicherheit und Parser

- Ein vorgeschaltetes XML-Strukturbudget begrenzt Elemente, Attribute, Namespace-Deklarationen, Kommentare und
  Processing Instructions vor dem Aufbau des eigentlichen XML-Baums. Die technische Feldliste verwendet
  lineare Geschwisterzähler sowie ein eigenes monotones Zeitbudget und weist Zeilen- und Zeitbegrenzungen im
  Verarbeitungsstatus getrennt aus.
- UBL- und CII-Parser wählen Fachfelder ausschließlich über die vorgeschriebenen Namespace-URIs aus. Korrekte,
  frei gewählte Präfixe bleiben zulässig; gleichnamige Elemente aus fremden Child-Namespaces werden nicht mehr
  als Rechnungsdaten interpretiert und bleiben im technischen Anhang erhalten.
- Direkte Textwerte bleiben auch dann erhalten, wenn XML-Kommentare oder Processing Instructions den Text
  aufteilen. Die zulässigen direkten CII-Varianten für Datums- und Indikatorwerte werden weiterhin erkannt,
  ohne dabei gleichnamige Inhalte aus fremden Wrapper-Namespaces zu übernehmen.

### Abhängigkeiten, Automatisierung und Releaseprozess

- `pypdf` ist in Laufzeitdeklarationen und Windows-Release-Lock mindestens beziehungsweise exakt auf 6.15.0
  aktualisiert. Damit enthält das neue Windows-Paket die Korrekturen für CVE-2026-71852 und CVE-2026-71870.
- Der Node-RED-Mailflow behandelt `official=unsupported` auch bei verpflichtender offizieller Prüfung als
  qualifizierten Bericht und verarbeitet anschließend weitere Kandidaten. Der Status wird weder als offizielle
  Annahme noch als offizielle Ablehnung ausgegeben; die Behandlung von `not-requested`, `unavailable` und
  `indeterminate` bleibt unverändert. Bereits importierte Flow-Kopien müssen manuell aktualisiert oder neu
  importiert werden.
- Signierte Vorab-Artefakte werden 14 Tage aufbewahrt. Ein Tag-Lauf erzeugt nach allen Prüfungen ausschließlich
  einen GitHub-Release-Draft; die exakt taggebauten und signierten Dateien müssen vor einer manuellen
  Veröffentlichung erneut geprüft und protokolliert werden.
- Windows-Installer werden ausschließlich mit dem festgeschriebenen Inno Setup 7.0.2 x64 gebaut. Dadurch können
  auch enthaltene XSD-Dateien installiert werden, deren vollständiger Zielpfad die klassische 260-Zeichen-Grenze
  erreicht; ein abweichender oder ungeprüfter Installercompiler wird vom Build abgewiesen.

## 2.0.1 – 2026-08-06

### Browseroberfläche

- Der Ladezustand kombiniert den animierten Fortschrittsindikator nicht mehr mit einer großflächigen
  Hintergrundunschärfe. Dadurch sättigt Microsoft Edge bei offiziellen CII-/UBL-Prüfungen über RDP auf
  ressourcenarmen Windows-VMs nicht mehr dauerhaft die CPU. KoSIT-Ausführung und Standardtimeout von 60 Sekunden
  bleiben unverändert.

## 2.0.0 – 2026-08-03

### Breaking API-Änderung

- `POST /api/analyze` liefert ab sofort ausschließlich das geschlossene Analyseschema 2 am bestehenden
  Endpunkt. Es gibt keinen Legacy-Endpunkt, Versionsparameter oder Adapter für das bisherige Schema; Consumer
  müssen `schema_version == 2` verlangen und gemeinsam mit dem Server migriert werden.
- Der bisherige Sammelblock `validation` wurde durch die drei unabhängigen Achsen `assessment.official`,
  `assessment.internal` und `assessment.processing` ersetzt. Ein gemeinsamer
  `ok`-/`warning`-/`invalid`-Status wird nicht mehr gebildet.
- HTML- und PDF-Berichte liefern jetzt `X-Einvoice-Analysis-Schema`, `X-Einvoice-Syntax`,
  `X-Einvoice-Conformity-Status`, `X-Einvoice-Internal-Status` und `X-Einvoice-Processing-Status`. Die früheren
  Header `X-Einvoice-Validation-Status` und `X-Einvoice-Official-Status` entfallen.
- HTML- und PDF-Berichte verwenden den Form-Parameter `scope=readable|complete` und standardmäßig den
  menschenlesbaren Umfang `readable`; der tatsächlich gelieferte Umfang steht in
  `X-Einvoice-Report-Scope`. Technische XML-/KoSIT-Rohdaten sind nur noch mit `scope=complete` enthalten.
- Beträge, Mengen, Codes, Kennungen, Parteien, Positionen, Steuern, Zahlungsanweisungen, Quellmetadaten und
  technische Felder wurden in explizite Schema-2-Objekte überführt. Die Migrationsanleitung mit den zentralen
  Alt→Neu-Zuordnungen steht in `docs/API_MIGRATION_V2.md`.
- Browseroberfläche, Windows-Pakettests und der mitgelieferte Node-RED-Flow wurden atomar auf Schema 2 umgestellt.
  Bereits importierte Flow-Kopien und eigene Consumer müssen gleichzeitig aktualisiert werden; der neue Flow
  verlangt Schemaversion 2, alle sechs Berichtsheader und ausdrücklich `scope=readable`.

### Dokumenttypen, Rollen und Prüfung

- versionierte Registry für alle 62 Dokumenttypcodes der gebündelten CEN-EN-16931-Regeln 1.3.15 ergänzt;
  bekannte, unbekannte und fehlende Codes bleiben unterscheidbar, und UBL `Invoice`/`CreditNote` wird auf
  Root-Kompatibilität geprüft
- Profil- und Self-Billing-Semantik trennt Dokumentaussteller/-empfänger von Gläubiger/Schuldner und einer aus
  Typ und Vorzeichen abgeleiteten erwarteten Zahlungsrichtung; diese Rollen behaupten keine tatsächliche oder
  zwingende Zahlung
- insbesondere bleibt bei einer positiven Eigenabrechnung des Typs `389` die erwartete Zahlungsrichtung
  Käufer → Verkäufer, während sie bei einer positiven Gutschrift des Typs `381` Verkäufer → Käufer lautet
- Zahlungsprüfungen auf die konkreten Regeln BR-CO-25, BR-49, XRechnung BR-DE-1 und BR-DE-17 ausgerichtet; ein
  positiver Zahlbetrag allein erzeugt keine allgemeine Pflicht zu einer Zahlungsanweisung
- Befunde enthalten strukturierte Regelmetadaten, fachliche `semantic_references`, ein separates
  `occurrence` und nur bei realer XML-Fundstelle `xml_location`; BG-/BT-Kennungen werden nicht mehr als
  technische Ortsangaben dargestellt
- XML-Syntax und Decimal-Werte werden strikt verarbeitet; nichtendliche Werte, Exponenten, Dezimalkomma und
  freie Texte werden nicht stillschweigend in Rechenwerte umgewandelt

### Berichts- und Druckdarstellung

- Browseransicht, eigenständiger HTML-Bericht und ReportLab-PDF verwenden einen gemeinsamen
  Präsentationsvertrag für deutsche Statusbezeichnungen, 30 Kopffakten, Zahlungsfluss und Abschnittsreihenfolge
- „Drucken / PDF“ und „HTML-Bericht“ erzeugen den lesbaren Bericht; die getrennte Aktion „Vollständiger Bericht“
  lädt den eigenständigen HTML-Bericht einschließlich der technischen Anhänge
- der direkte Browserdruck enthält Rechnungsdarstellung und menschenlesbare Prüfergebnisse, blendet jedoch
  Roh-XML und technische Detailansichten aus; der Druckkopf ist hell und tintensparend
- In Rechnungspositionen steht der Steuersatz nun im Vordergrund und der Kategoriecode platzsparend darunter;
  ein zusätzlicher Hinweis erscheint nur bei Abweichungen zwischen Positionen und Steueraufschlüsselung. Der
  Steuersatz beziehungsweise ersatzweise Kategoriecode verwendet in Browser- und Druckdarstellung dieselbe
  Schriftgröße und Fettschrift wie der Nettobetrag; sekundäre Steuerangaben bleiben bewusst kleiner.

### Abdeckung, Datenschutz und Komponenten

- CII-/UBL-Feldabdeckung für Parteien, Rollen, Zeiträume, Referenzen, Positionsdetails, Preisbestandteile,
  Nachlässe/Zuschläge, Steuerwährungen und Zahlungsarten erweitert; unbekannte XML-Inhalte bleiben im
  technischen Anhang und im bytegetreuen Export verfügbar
- Liefertermin, Lieferort, Lieferempfänger und Liefer-/Leistungszeitraum werden getrennt modelliert; direkte
  Parteienkennungen bleiben von rechtlichen Registerkennungen unterscheidbar, UBL-Steuerzeitpunktcodes (BT-8)
  werden nicht als Zeitraumtexte ausgegeben und Hinweisartcodes (BT-21) bleiben strukturiert erhalten
- Kartenkontokennungen werden im strukturierten Modell maskiert und aus technischen XML-Textansichten redigiert;
  der ausdrücklich bytegetreue `/api/xml`-Export bleibt unverändert und ist kein anonymisierter Export
- der interaktive Quellstart richtet bei konfiguriertem API-Bearer-Token automatisch eine getrennte,
  cookiegeschützte Browsersitzung ein, sodass Oberfläche und Beispiele funktionieren, ohne das dauerhafte
  Automatisierungstoken an den Browser weiterzugeben
- öffentliche Health-Metadaten und Dokumentation weisen die gepinnten Komponenten aus
  `packaging/kosit/components.lock.json` aus: KoSIT Validator 1.6.2, XRechnung 3.0.2,
  Konfigurationsstand 2026-01-31, CEN EN 16931 1.3.15 und XRechnung-Schematron 2.5.0
- der KoSIT-Installer ermittelt keine wechselnde neueste Veröffentlichung mehr, sondern installiert nur die in
  dieser Sperrdatei festgelegten Artefakte nach verpflichtender SHA-256-Prüfung
- Die Browserübersicht zeigt zu Beginn nur noch 30 wesentliche Rechnungsfelder; die Typregister-Version bleibt
  im technischen Schema verfügbar. Die Kopfzeile nennt die Rechnungsart mit Dokumenttypcode und Bezeichnung und
  kennzeichnet unbekannte oder fehlende Codes ausdrücklich. Das Gesamtstatusfeld bleibt mit allen möglichen
  Beschriftungen einzeilig und vollständig; die Kopfzeile wechselt anhand ihrer tatsächlich verfügbaren Breite
  kontrolliert in die zweizeilige Anordnung. Im Zahlungsbereich ersetzen Dokumentfluss und erwarteter
  Zahlungsfluss die ausführliche Rollenmatrix. Semantische Überschriftenebenen für Zahlungsabschnitte,
  -anweisungen und -details sowie deutlich kleinere Ableitungshinweise und zum Folgeinhalt gesetzte Abstände
  verbessern die visuelle Gruppierung.

### Release-Paketierung und Dokumentation

- Der gemeinsame Präsentationsvertrag wird in Wheel, Source Distribution und beiden Windows-Laufzeitpaketen
  mitgeführt. Die Source Distribution enthält außerdem die zentrale KoSIT-Sperrdatei, den Node-RED-Beispielflow
  und die zugehörigen JavaScript-Regressionstests.
- Das Repository-Release-ZIP schließt auch verschachtelte `.env`-Varianten aus; allein die Vorlage
  `.env.example` bleibt zulässig. Der Versionsabgleich prüft zusätzlich den Versionskopf in `START_HERE.txt` und
  genau einen datierten Changelog-Abschnitt für die aktuelle Version.
- Die GitHub-Release-Notizen stellen den inkompatiblen Wechsel auf Analyseschema 2 vor die automatisch erzeugten
  Notizen und verlinken die Migrationsanleitung sowie das kuratierte Changelog.

## 1.5.0 – 2026-07-28

### Windows-Dienst und Desktopbetrieb

- Der Dienst-Installer führt keinen automatischen Wechsel aus einer vorhandenen Desktopinstallation mehr durch. Der Desktopmodus muss einschließlich Autostart vor der Dienstinstallation vollständig entfernt werden; Desktop und Dienst bleiben getrennte, nicht parallel zu betreibende Betriebsarten.
- Die bisherige Inno-Option `/MIGRATEDESKTOPTOKEN=1` wird ersatzlos nicht mehr unterstützt. Der Dienst erzeugt beziehungsweise erhält sein eigenes Maschinentoken; Integrationen wie Node-RED müssen dieses Token kontrolliert neu provisionieren.
- Bei der Dienstdeinstallation ausdrücklich erhaltenes ProgramData gilt allein nicht als installierter Gegenmodus: Der Desktopmodus darf es weder blockieren noch verändern, und eine spätere Dienstneuinstallation verwendet dasselbe geschützte Maschinentoken weiter.
- Unvollständige v1.4.0-Migrations-, Transfer-, Seal-, Quarantäne- und kombinierte Alttransaktionszustände werden nicht übernommen oder automatisch wiederhergestellt. Paket- und Freigabetests müssen deshalb auf einer sauberen Wegwerf-VM ohne solche Altzustände beginnen.
- Der interne Dienst-Testinstaller sowie seine Build- und Testparameter sind recovery-neutral benannt. Der service-only `COMMIT_STARTED`-Hard-Kill-Test, Rollback/Roll-forward und die manuelle Reboot-Abnahme bleiben erhalten; der v1.3.0-Desktopmigrationstest entfällt.
- Die Dienst-Recovery unterscheidet bei einem verbliebenen `COMMIT_STARTED`-Beleg zwischen noch ausstehenden Vorwärtsaktionen und einem bereits vollständig erreichten, stabil geprüften Zielzustand; im terminalen Fall finalisiert sie nur noch den geschützten Transaktionsbeleg, statt erneut einen Roll-forward zu melden.
- Der Dienst-Preflight öffnet abgemeldete `NTUSER.DAT`-/`NTUSER.MAN`-Hives nicht mehr mit dem für normale Benutzerhives ungeeigneten `RegLoadAppKeyW`. Stattdessen liest ein zeitbegrenzter Hilfsprozess genau einen gesperrten, größenbegrenzten Snapshot rein lesend in den gepinnten Offline-Parser Regipy ein, ohne den Hive zu mounten oder eine Kopie auf Datenträger anzulegen.
- Dadurch werden auch nicht laufende Desktop-Altinstallationen und Autostarts in benutzerdefinierten Verzeichnissen abgemeldeter Profile weiterhin vor jeder Maschinenänderung erkannt. Inkonsistente, veränderte, umgeleitete, mehrdeutige oder nicht vollständig auswertbare Hives blockieren die Dienstinstallation geschlossen.

## 1.4.0 – 2026-07-26

### Windows-Dienst und Desktopbetrieb

- zusätzlicher administrativer, systemweiter Windows-Dienst-Installer mit eigener App-ID; der vorhandene nicht privilegierte Desktop-/Tray-Installer und sein optionaler HKCU-Autostart bleiben als eigenständige Betriebsart erhalten
- gemeinsamer UI-freier Loopback-Serverlebenszyklus für Desktop und Dienst; ein geschützter maschinenweiter Mutex und die feste Portreservierung verhindern parallele Backends und schlagen bei Konflikten geschlossen fehl
- SCM-kompatibler Dienst unter `LocalService` mit dienstspezifischem SID, verzögertem automatischem oder manuellem Start, Recovery-Aktionen, geordnetem Stopp und begrenztem Beenden laufender KoSIT-Prozesse; ein vor dem ersten Java-Start geerbtes Kill-on-close-Job-Objekt, feste Ausgabe-/Berichtsbudgets sowie ein unter dem verifizierten privaten ProgramData-Elternpfad atomar service-spezifisch geschützter temporärer KoSIT-Baum für Rechnungs-XML und VARL härten den Prozesspfad gegen Lesen und Namensaustausch durch andere `LocalService`-Dienste
- unveränderliche Dienstdateien unter `%ProgramFiles%` sowie streng validierte Maschinenkonfiguration, dauerhaft atomar verwaltetes API-Token und datensparsame, nach jeder Rotation erneut ACL-geschützte technische Logs unter dem per Windows-Known-Folder-API bestimmten `%ProgramData%`; IPC-Fehler protokollieren nur Phase, Exception-Typ und numerischen Windows-Fehler, niemals Anfrage, Browseradresse oder Token
- explizite geschützte DACLs für `SYSTEM`, lokale Administratoren und den Service-SID; konkrete Node-RED-Identitäten können gezielt Leserechte erhalten, breite lokale Gruppen dagegen nicht
- Dienststart und Neuinstallation tolerieren ausschließlich auf den beiden geschützten Dienstverzeichnissen genau einen von Windows Explorer erzeugten, expliziten Vollzugriffs-ACE für einen direkten Benutzer der lokalen Administratorgruppe; Dateien, Gruppen, abweichende Rechte und mehrere Zusatzidentitäten bleiben geschlossen abgewiesen, und Dienst beziehungsweise erhöhte Setup-Vorprüfung stellen vor dem Lesen des Maschinenzustands die kanonische DACL wieder her
- interaktiver Öffnen-Client mit authentifizierter lokaler Named-Pipe-IPC, bestätigter Antwortübergabe und kurzlebigem, einmaligem Browserbootstrap; das dauerhafte Bearer-Token gelangt nicht in URL, Browser-Speicher, Pipe oder normale Logs, und harte Kapazitätsgrenzen begrenzen lokale Bootstrap- und Sitzungstabellen
- kontrollierter Wechsel vom Desktop zum Dienst beendet die Tray-App, entfernt den exakten HKCU-Autostart, deaktiviert die alte Backend-EXE transaktional und übernimmt ein gültiges Desktop-Token nur nach ausdrücklicher Zustimmung und mit neuer Maschinen-DACL; ein fehlgeschlagener Wechsel startet den zuvor laufenden Desktop aus dem ursprünglichen Programmverzeichnis und ohne geerbten PyInstaller-Zustand wieder; laufende Altprozesse, Autostarts und weitere v1.3-Installationen werden sitzungs- beziehungsweise profilübergreifend einschließlich nicht geladener und Entra-ID-Profile erkannt und blockieren den Moduswechsel
- der Dienst-Installer aktiviert seinen Assistenten nach dem UAC-Wechsel erst nach dem sichtbaren Einblenden einmalig; verweigert Windows die Fokusübernahme, hält ein eingabefreier, auf zehn Sekunden begrenzter Sichtbarkeitshinweis das Fenster vorübergehend über dem Ausgangsfenster; ein bestätigter Abbruch auf der Lizenzseite beendet das Setup vor jeder noch nicht initialisierten Installationspfad- oder Rollbackauswertung
- ein interaktiver Direktstart der Dienst-EXE endet kontrolliert mit einem deutschen Hinweis auf den Öffnen-Client, während der normale SCM-Start und Session 0 weiterhin ohne interaktive Oberfläche arbeiten
- Migrationsplan und optionale Tokenübergabe verwenden einen kurzlebigen, DACL-geschützten Transferbaum unter `%ProgramData%` statt des privaten Inno-Tempverzeichnisses; exakte Inventur, no-follow-/Hardlink-Prüfungen und nichtrekursive Bereinigung begrenzen den Austausch auf die erwarteten Objekte, und ein Folgelauf entfernt ausschließlich streng erkennbare Transferreste eines zuvor unterbrochenen Setups
- Dienstupdates stoppen und deaktivieren den Dienst vor dem atomaren Austausch des vollständigen Bundlebaums, erhalten Konfiguration und Token, sichern SCM-Metadaten über die Dienst-APIs und starten nur einen zuvor laufenden Dienst neu; ein gemeinsamer systemweiter Vorgangsmutex serialisiert Setup, Update, Recovery und Deinstallation sitzungsübergreifend; die Deinstallation ist über einen getrennten atomaren SCM-/RUNNING-Beleg wiederaufnehmbar, entfernt den SCM-Dienst und löscht ProgramData nur nach klarer Benutzerentscheidung sowie erneuter, geschlossener Prüfung jedes bekannten Zustandsobjekts; exakt inventarisierte transiente KoSIT-Crashreste werden dagegen beim nächsten Dienststart und bei jeder Deinstallation unabhängig von der Aufbewahrungsentscheidung entfernt
- Besitzer-, Reparse-Point-/Junction- und Hardlink-Prüfungen härten den Maschinenzustand vor Lesen, Schreiben und ACL-Änderungen; Log-DACLs unterdrücken die implizite Schreibberechtigung des dienstübergreifend geteilten `LocalService`-Besitzers, die erhöhte Profilinventur hält ausschließlich lokale Pfadkomponenten no-follow ohne Schreib-/Löschfreigabe und lädt Offline-Hives nur aus einer administrativen Momentaufnahme, und ein geschützter Phasenbeleg bindet Preflight, Commit und Rollback; unsichere Altzustände werden nicht durch Neuvergabe von ACLs übernommen

### API und Automatisierung

- lokaler Node-RED-Vertrag für Endpunkt, Bearer-Authentifizierung, Status, Retry und Fehler bleibt unverändert in Desktop- und Dienstmodus verfügbar
- `EINVOICE_REQUIRE_KOSIT=false` sendet weiterhin `official=false` und überspringt KoSIT tatsächlich; PDF-Bericht, KoSIT-Seitenumbruch und bytegetreuer Original-XML-Export bleiben regressionsgeprüft
- sichere Diensttoken-Provisionierung und -rotation für eine zuvor ermittelte Node-RED-Windows-Identität dokumentiert; für einen vollständigen Ablauf vor Benutzeranmeldung muss auch Node-RED als Dienst laufen

### Windows-Build und Qualität

- getrennte PyInstaller-Artefakte für Desktop, Dienst und Öffnen-Client sowie zwei eindeutig benannte Inno-Setup-Installer ergänzt
- Authenticode-Signierung und nachgelagerte SHA-256-Prüfsummen decken alle drei eigenen EXEs und beide Installer ab; ein veröffentlichtes Bundle-ZIP macht die im Manifest genannten EXE-Pfade prüfbar
- Windows-Integrationstests prüfen Desktop- und Dienstinstallation, API/PDF/XML, reale KoSIT-Ausführung, SCM/DACLs, Tokenpersistenz, laufende Updates, Deinstallation sowie die Migration vom veröffentlichten Desktopstand v1.3.0
- der Windows-Dienstpakettest bestimmt direkte Benutzer und das tatsächlich verwendete Dienstkonto ausschließlich über sprachneutrale numerische Kontotypen und SIDs, sodass deutsche und englische Windows-Installationen denselben Sicherheitsvertrag prüfen
- manuelle signierte Vorab-Probeläufe stellen den internen Recovery-Testinstaller für einen Tag als getrenntes, deutlich markiertes Actions-Artefakt bereit; Tag-Läufe, Produktionsartefakte und öffentliche Releases schließen ihn weiterhin aus
- Releaseprozess verlangt weiterhin einen signierten Vorab-Probelauf, eine manuelle Windows-11-Abnahme einschließlich echtem Neustart und Dienststart vor Anmeldung sowie ausdrückliche Freigabe vor Tag und öffentlicher Veröffentlichung

## 1.3.0 – 2026-07-22

### API und Automatisierung

- HTML-Berichte liefern maschinenlesbare Header für erkannte Syntax, gemeinsamen Prüfstatus und den differenzierten KoSIT-Status
- zusätzlicher PDF-Berichtsendpunkt mit festen, datensparsamen Antwortnamen; der Node-RED-Mailflow versendet direkt öffnungsfähige PDF- statt temporärer HTML-Anhänge
- robuste PDF-Darstellung mit eingebetteten Noto-Schriften, sichtbarem Fallback für nicht unterstützte Zeichen, festen Inhaltsbudgets, 200-Seiten-Schutz und begrenzter Render-Parallelität
- technische KoSIT-Rohberichte beginnen mit ihrer Überschrift auf einer neuen Seite und nutzen den verfügbaren Seitenraum ohne unteilbare Textblöcke
- Rechnungsanalysen und KoSIT-Aufrufe blockieren den API-Event-Loop nicht mehr, sind pro Prozess auf zwei gleichzeitige Prüfungen begrenzt und melden Überlast sofort mit `503`/`Retry-After`
- installierte Windows-App stellt `/api/*` auf einem festen Loopback-Port mit einem separaten persistenten Bearer-Token für lokale Automatisierungen bereit
- API-Token-Schutz greift auch ohne Desktop-Sitzung; der öffentliche Healthcheck prüft weiterhin den lokalen Host und veröffentlicht nur Version und KoSIT-Bereitschaft
- Windows-Launcher unterstützt mit `--background` einen stillen Start von Webserver und Infobereich ohne automatisches Browserfenster
- Windows-Installer bietet einen optionalen, nicht privilegierten Autostart bei Benutzeranmeldung und entfernt ihn bei Abwahl oder Deinstallation
- Installer und Uninstaller können eine laufende neue Desktop-Version kontrolliert beenden; ein laufender Autostart wird nach einem Update im Hintergrund wiederhergestellt
- API-Token werden als URL-sicheres ASCII validiert und auch frühe Port-/Konfigurationsfehler im Startprotokoll festgehalten
- anonymisierter Node-RED-Beispielflow enthält einen sicher vorkonfigurierten IMAP-Eingang, verarbeitet alle XML-/PDF-Kandidaten über die lokale Berichts-API, trennt Verbindungsfehler vom normalen Antwortpfad und quittiert erst nach terminalem Abschluss
- die lokale API-URL wird mit einer Node-RED-Function-kompatiblen, streng verankerten Prüfung validiert; der Test-Harness bildet die eingeschränkte Node-RED-Sandbox nach
- `EINVOICE_REQUIRE_KOSIT=false` wird vom Node-RED-Flow als `official=false` an die Berichts-API weitergegeben und überspringt die KoSIT-Prüfung tatsächlich
- lokale Healthchecks und der Node-RED-Berichtsaufruf umgehen Prozess-Proxys ausdrücklich, damit weder lokale Starts fehlschlagen noch Rechnungsdaten oder API-Token an externe Proxys gelangen
- echter Node.js-Laufzeittest prüft Multipart-Bytes, Status-/Retryregeln, Mehrfachberichte und SMTP-/IMAP-ACK-Semantik; das HTTP-Zeitlimit wird wirksam über `msg.requestTimeout` gesetzt

### Dokumentation

- verbindlichen fachlichen Vertrag für Node-RED- und andere Automatisierungsintegrationen mit getrennten Erkennungs-, Prüf- und KoSIT-Status, Fehlerklassen, Retry- und Quittierungsregeln ergänzt

### Wartung

- Azure-Login im Release-Workflow auf die native Node.js-24-Version aktualisiert
- Windows-Pakettest verweigert Eingriffe in bestehende Installationen und Benutzerzustände, bereinigt nur den eigenen Testprozess und verlangt eine ausdrücklich bestätigte Wegwerf-VM oder Testidentität
- optionale Autostart-Registrywerte werden im Windows-Pakettest auch auf vollständig sauberen Benutzerprofilen kontrolliert und ohne irreführenden Vorabfehler gelesen

## 1.2.0 – 2026-07-20

### Windows-Paket

- nativer Windows-x64-Installer mit eingebettetem Python, Java, festgeschriebenem KoSIT-Validator und XRechnung-Konfiguration vorbereitet
- Desktop-Launcher mit dynamischem Loopback-Port, Einmal-Startlink, strengem Sitzungscookie, Host-/Origin-Prüfung, Einzelinstanz und Infobereich-Menü ergänzt
- KoSIT-Prüfungen starten den eingebetteten Java-Prozess ohne sichtbares Terminalfenster
- Windows-Build prüft Komponenten-Hashes, Authenticode-Signaturen, Installation, echte KoSIT-Ausführung, bytegetreuen XML-Export und Deinstallation
- Release-Signierung über GitHub OIDC und einen nicht exportierbaren Azure-Key-Vault-HSM-Schlüssel ergänzt; PFX-Dateien und dauerhafte Azure-Client-Secrets sind nicht erforderlich

### Darstellung und Prüfung

- Der Browser fordert bei nicht eingerichteter KoSIT-Anbindung keine offizielle Prüfung mehr an; der deaktivierte Schalter ist nicht ausgewählt und verursacht keine irreführende Konfigurationswarnung im Prüfergebnis
- Hybrid-PDFs mit Kennwortschutz, mehrdeutigen Rechnungskandidaten, beschädigten Anhängen oder überschrittenem Dekodierungsbudget werden kontrolliert abgelehnt; leer entschlüsselbare PDFs bleiben unterstützt
- Der Konsolenstart erzeugt mit `--open` auch für explizite IPv6-Adressen eine gültige, geklammerte Browser-URL

### Qualität

- HTTPX2 als bevorzugtes TestClient-Backend ergänzt und die veraltete HTTPX-Kompatibilität durch eine gezielte Pytest-Warnungsprüfung abgesichert
- PDF-Randfälle, bytegetreuer XML-Export und Größenbegrenzungen werden durch zusätzliche Regressionstests und den Windows-Smoke-Test abgedeckt
- pypdf 6 als Mindestversion festgelegt, um dessen zusätzliche Dekompressionsbegrenzung zu nutzen
- Risikobasierte Regressionstests sichern UBL-Gutschriften, gemeinsame Parser- und XML-Hilfen, die Umgebungskonfiguration sowie den Konsolenstart ab; das kombinierte Coverage-Gate wurde auf 80 Prozent angehoben
- Java-, KoSIT- und XRechnung-Versionen für den Windows-Build werden in einer Sperrdatei mit offiziellen SHA-256-Prüfsummen nachvollziehbar festgelegt

## 1.1.0 – 2026-07-18

### Darstellung und Prüfung

- Steuergruppen zeigen Code, Bezeichnung, Steuersatz, Kategorienettobetrag beziehungsweise Bemessungsgrundlage, Begründung und Begründungscode gleichzeitig an
- Kategorie `O` wird als „Nicht der Umsatzsteuer unterliegend“ dargestellt und ohne künstliche `0 %`-Anzeige behandelt
- interne Regeln für unzulässige Steuersätze bei `O`, erforderliche Nullsätze bei `Z`, `E`, `AE`, `G` und `K` sowie Null-Steuerbeträge ergänzt
- Warnung bei semantisch widersprüchlichen Kombinationen, insbesondere `G` zusammen mit „nicht im Inland steuerbar“ oder Reverse-Charge-Hinweisen
- Konsistenzregeln für die exklusive Verwendung der Kategorie `O` ergänzt

### Codex und GitHub

- repository-weite Codex-Anweisungen in `AGENTS.md`
- vollständige Entwicklungs-, Architektur-, Validierungs-, Steuer-, Sicherheits-, GitHub- und Release-Dokumentation
- GitHub Actions für Linux-/Windows-CI, CodeQL, Dependency Audit und tagbasierte Releases
- Dependabot, Issue Forms und Pull-Request-Vorlage
- Bootstrap-, Check-, Git-Initialisierungs-, Versions- und Release-Skripte für Windows und Unix
- bereinigtes Release-ZIP mit Schutz vor versehentlich aufgenommenen Rechnungen, Schlüsseln, lokalen Konfigurationen und KoSIT-Dateien

### Qualität

- Ruff, Mypy, Pytest Coverage, Pre-commit, Build, Twine und pip-audit als Entwicklungswerkzeuge integriert
- Versionskonsistenz zwischen `VERSION`, Paketmetadaten, Anwendung und KoSIT-Installer wird automatisiert geprüft
- zusätzliche Regressionstests für Steuerdarstellung und Steuerkategorien

## 1.0.2 – 2026-07-15

- KoSIT-Berichte werden primär aus der erzeugten XML-Berichtsdatei gelesen; `-p/--print` wird nicht mehr verwendet
- KoSIT-Ausgaben der Form `[Format error!] <<?xml ...` werden als Konsolen-Darstellungsfehler erkannt
- gültige VARL-Berichte werden ersatzweise aus `stdout` oder `stderr` extrahiert
- `<rep:accept/>` beziehungsweise `<rep:reject/>` hat Vorrang vor dem Prozessrückgabecode

## 1.0.1 – 2026-07-15

- KoSIT-Installer lädt ausschließlich das ausführbare `validator-<Version>-standalone.jar`
- JAR-Manifestprüfung auf `Main-Class` und optionale SHA-256-Prüfung ergänzt
- technische Startfehler werden nicht mehr als Rechnungsablehnung dargestellt

## 1.0.0 – 2026-07-15

- erste vollständige Version mit CII-/UBL-Parsern, Hybrid-PDF-Extraktion, Webansicht, technischem XML-Anhang, interner Prüfung, optionaler KoSIT-Anbindung und Exporten
