# Open an invoice

A user opens a local XML invoice or a PDF with embedded invoice XML and lands on the result view. Files that are not usable invoices stay on the start page with a German explanation.

## Sub-features

- `open-click` opens a file through the file dialog after a click on the drop zone.
- `open-key` opens the same dialog with the keyboard.
- `open-drop` opens a file dropped on the drop zone.
- `open-example` loads one of the two built-in examples.
- `open-hybrid-pdf` reads the XML embedded in a PDF and names it in the source details.
- `open-reject` explains why a file cannot be used and never shows a result for it.
- `open-limit` rejects a file above the configured size.

## How to get to it (user POV)

- Click `Datei hier ablegen` and choose a file.
- Focus the drop zone with the keyboard and press Enter or Space.
- Drag a file onto the drop zone.
- Choose `CII-Beispiel` or `UBL-Beispiel`.

## Driving it with verify.mjs

Preconditions:

- `"$V" doctor` reports `ok` on every line and `eval "$("$V" env)"` was run.
- The start page is open.

- **Click entry.** Choose a CII file. Run `"$V" upload tests/fixtures/xrechnung-3.0-cii-valid.xml`. The line reads `result: Rechnung XR-CII-SYNTH-1 | AUSGEWERTET | 119,00 €`.
- **Go back.** Run `"$V" click --id new-file-button`, then `"$V" expect --text "Rechnung öffnen"`. The start page is visible again.
- **Keyboard entry.** Focus the drop zone and press Enter. Run `"$V" upload tests/fixtures/xrechnung-3.0-ubl-creditnote-valid.xml --via enter`. The result title is `Gutschrift XR-CN-SYNTH-1`. For the space bar run `"$V" open`, then `"$V" upload app/examples/ubl-rechnung-demo.xml --via space`. The result title is `Rechnung UBL-DEMO-1`.
- **Drop entry.** Run `"$V" open`, then `"$V" upload tests/fixtures/xrechnung-3.0-ubl-invoice-valid.xml --via drop`. The result title is `Rechnung XR-UBL-SYNTH-1`.
- **CII example.** Run `"$V" open`, then `"$V" example cii`. The line reads `result: Rechnung CII-DEMO-1 | MIT HINWEISEN | 13.820,42 €`.
- **UBL example.** Run `"$V" open`, then `"$V" example ubl`. The line reads `result: Rechnung UBL-DEMO-1 | AUSGEWERTET | 119,00 €`.
- **Hybrid PDF.** Run `"$V" open`, then `"$V" upload "$INPUTS/hybrid-cii.pdf"`. The result title is `Rechnung XR-CII-SYNTH-1`. Run `"$V" expect --text "Gewählte Einbettung factur-x.xml" --id source-section`.
- **Proof.** Run `"$V" shot open-hybrid-pdf`. The image shows the invoice, and `hybrid-cii.pdf` under `Quelldatei`.
- **PDF without XML.** Run `"$V" open`, then `"$V" upload "$INPUTS/view-only.pdf"`. The line starts with `error: Die PDF enthält keine erkennbare eingebettete XML-Rechnung.` Run `"$V" shot open-reject-view-only`. No result view is visible.
- **Encrypted PDF.** Run `"$V" upload "$INPUTS/encrypted.pdf"`. The error is `Kennwortgeschützte PDF-Dateien werden nicht unterstützt.`
- **DTD or ENTITY.** Run `"$V" upload "$INPUTS/dtd.xml"`. The error names `DTD- oder ENTITY-Deklarationen` and security reasons.
- **Malformed XML.** Run `"$V" upload "$INPUTS/malformed.xml"`. The error starts with `Das XML ist nicht wohlgeformt:`.
- **Other files.** Run `"$V" upload "$INPUTS/empty.xml"` and `"$V" upload "$INPUTS/not-an-invoice.txt"`. Both show `Unterstützt werden XML-Rechnungen sowie PDF-Dateien mit eingebetteter XML-Rechnung.`
- **Recover from an error.** Without reloading, run `"$V" upload app/examples/ubl-rechnung-demo.xml`. The result replaces the error.
- **Nothing stored.** Run `"$V" leftovers`. It reports an empty temp directory.

`open-limit` needs its own run: start with `--set MAX_UPLOAD_BYTES=8000`, then `example ubl` succeeds and `example cii` shows `error: Die Datei ist größer als die zulässigen 0.00762939 MB.`

## Gotchas

- The drop is a synthetic browser event with a real file. It proves the page's drop handling, not the drag from Finder or Explorer.
- In a real browser, choosing the very same file again right after an error may do nothing, because the file field did not change. The helper always triggers the change, so it cannot show this.
- A limit below 1 MB is displayed as `maximal 0 MB` on the start page. That follows from the tiny test limit.
- The three `XR-…-SYNTH-1` invoices look alike and share the amount 119,00 €. Check the document number, not only the amount.
