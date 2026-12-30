# Check the validation result

The tab `Prüfbericht` shows three independent results: the official KoSIT check, the internal checks and the completeness of processing. A technical problem must never look like a rejected invoice.

## Sub-features

- `val-accepted` shows `Akzeptiert` with rule set and scenario.
- `val-rejected` shows `Abgelehnt` with the violated rules and the raw KoSIT report.
- `val-not-requested` shows `Nicht angefordert` when the user switched the official check off.
- `val-unsupported` shows `Nicht unterstützt` for an unknown profile, without running KoSIT.
- `val-indeterminate` shows `Unbestimmt` when KoSIT produced no usable report.
- `val-disabled` offers only the internal check when KoSIT is not set up.
- `val-internal` lists internal findings with location, actual and expected value.

## How to get to it (user POV)

- Open an invoice and choose the tab `Prüfbericht`.
- Before opening, tick or untick `Offizielle KoSIT-Prüfung ausführen`.

## Driving it with verify.mjs

Preconditions:

- `"$V" doctor` reports `ok` on every line, including `KoSIT: configured=true xrechnung=true facturx_extended=true`.
- `eval "$("$V" env)"` was run and the start page is open.

- **Accepted XRechnung.** Run `"$V" upload tests/fixtures/xrechnung-3.0-cii-valid.xml`, then `"$V" tab validation` and `"$V" expect --text "Offizielle Konformitätsprüfung: Akzeptiert" --id official-state`. Run `"$V" expect --text "Prüfszenario: EN16931 XRechnung (CII)" --id official-state`.
- **Accepted Factur-X EXTENDED.** Run `"$V" open`, then `"$V" upload tests/fixtures/cii-facturx-extended-valid.xml`, `"$V" tab validation` and `"$V" expect --text "nach Factur-X 1.09.2 EXTENDED akzeptiert" --id official-state`.
- **Rejected.** Run `"$V" open`, then `"$V" upload tests/fixtures/xrechnung-3.0-ubl-invoice-br-de-6.xml`. The badge reads `HANDLUNGSBEDARF`. Run `"$V" tab validation`, `"$V" expect --text "Offizielle Konformitätsprüfung: Abgelehnt" --id official-state`, `"$V" expect --text "Interne Prüfung: Unauffällig" --id official-state` and `"$V" expect --text "[BR-DE-6]" --id findings-list`. The axes stay independent.
- **Raw report.** Run `"$V" click --css "#official-report-details summary"`, then `"$V" expect --text "<rep:engine><rep:name>KoSIT Validator" --id official-report-raw`.
- **Proof.** Run `"$V" shot val-rejected`. The image shows the three axes and the BR-DE-6 finding.
- **Internal findings.** Run `"$V" open`, then `"$V" example cii`, `"$V" tab validation`, `"$V" expect --text "DATE-002" --id findings-list` and `"$V" expect --text "Erwartet: nicht vor 2026-07-20" --id findings-list`.
- **Semantic VAT warning.** Run `"$V" open`, then `"$V" upload tests/fixtures/cii-category-g-mismatch.xml`, `"$V" tab validation`, `"$V" expect --text "TAX-SEM-001" --id findings-list` and `"$V" expect --text "Interne Prüfung: Hinweise" --id official-state`. It is a warning, not an error.
- **Unsupported profile.** Run `"$V" open`, then `"$V" upload "$INPUTS/unsupported-profile.xml"`, `"$V" tab validation` and `"$V" expect --text "Offizielle Konformitätsprüfung: Nicht unterstützt" --id official-state`.
- **Not requested.** Run `"$V" open`, then `"$V" uncheck --id official-checkbox`, `"$V" example ubl`, `"$V" tab validation` and `"$V" expect --text "Offizielle Konformitätsprüfung: Nicht angefordert" --id official-state`.
- **Nothing stored.** Run `"$V" leftovers`.

Two sub-features need their own run:

- **`val-indeterminate`.** Start with `--set KOSIT_JAVA_BIN=/bin/sleep`. Then `example ubl` and `tab validation` show `Offizielle Konformitätsprüfung: Unbestimmt` and `Verarbeitung: Unvollständig`. `Abgelehnt` must not appear anywhere.
- **`val-disabled`.** Start with `--no-kosit`. The start page shows `KoSIT-Anbindung ist deaktiviert.` and the checkbox is disabled. After `example cii` the official axis reads `Nicht angefordert` and the internal findings are still there.

## Gotchas

- The first KoSIT check of a run takes several seconds. `upload` and `example` wait for it, so do not add sleeps.
- `"$V" open` ticks the official check again. Untick it after `open`, not before.
- The user interface cannot show `Nicht verfügbar`: without KoSIT the checkbox is disabled and the check is not requested. The API shows that status, see [Use the HTTP API](./http-api.md).
- With `--set KOSIT_JAVA_BIN=/bin/sleep` the doctor still reports KoSIT as ready, because the program exists. With a path that does not exist it reports `FAIL`, as intended.
- The rejected and the accepted UBL fixture have the same number `XR-UBL-SYNTH-1`.
