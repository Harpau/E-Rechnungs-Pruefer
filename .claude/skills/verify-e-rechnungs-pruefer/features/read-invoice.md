# Read the invoice

After opening a file, the user reads the invoice in the tab `Rechnung`, searches every XML value in `Alle XML-Daten`, views the source in `Roh-XML` and returns to the start page for another file.

## Sub-features

- `read-summary` shows document type, number, amount due and due date.
- `read-tax` shows the VAT category code with its meaning, basis, rate and exemption reason together.
- `read-lines` shows positions with quantity, price, VAT and net amount.
- `read-technical` lists every XML value, with search and pages of 200 rows.
- `read-raw` shows the XML text and copies it.
- `read-back` returns to an empty start page.

## How to get to it (user POV)

- Open any invoice. The tab `Rechnung` is active.
- Choose the tabs `Alle XML-Daten` or `Roh-XML`.
- Choose `← Andere Rechnung`, or the logo, to go back.

## Driving it with verify.mjs

Preconditions:

- `"$V" doctor` reports `ok` on every line and `eval "$("$V" env)"` was run.
- The start page is open.

- **Summary.** Run `"$V" example cii`, then `"$V" expect --text "Rechnungsart · 380 – Handelsrechnung" --id document-type-summary` and `"$V" expect --text "Fällig am 18.07.2026" --id due-date-summary`.
- **Totals.** Run `"$V" expect --text "Rechnungsbetrag mit Umsatzsteuer (BT-112) 13.820,42 €" --id totals-section`.
- **Lines.** Run `"$V" expect --text "6 Positionen" --id line-count` and `"$V" expect --text "Testartikel" --id line-items-body`.
- **Proof.** Run `"$V" shot read-summary-cii`. The image shows parties, six positions, VAT and totals.
- **Category O.** Run `"$V" open`, then `"$V" upload tests/fixtures/cii-category-o.xml`. Run `"$V" expect --text "O – Nicht der Umsatzsteuer unterliegend" --id tax-section`, `"$V" expect --text "Bemessungsgrundlage 495,00 € · Begründung: Leistung nicht im Inland steuerbar" --id tax-section` and `"$V" expect --text "0 %" --id tax-section --gone`. Basis and reason appear together, and no rate is invented.
- **Category O in lines.** Run `"$V" expect --text "ohne Steuersatz" --id line-items-body`.
- **Category G.** Run `"$V" open`, then `"$V" upload tests/fixtures/cii-category-g-mismatch.xml`. Run `"$V" expect --text "G – Steuerfreie Ausfuhr außerhalb der EU · 0 %" --id tax-section`, then `"$V" shot read-tax-g`.
- **All XML data.** Run `"$V" open`, then `"$V" upload "$INPUTS/many-rows.xml"` and `"$V" tab technical`. Run `"$V" expect --text "413 Einträge · Seite 1 von 3" --id technical-page-info`.
- **Pages.** Run `"$V" click --id technical-next`, then `"$V" expect --text "Seite 2 von 3" --id technical-page-info`. Run `"$V" click --id technical-prev`, then `"$V" expect --text "Seite 1 von 3" --id technical-page-info`.
- **Search.** Run `"$V" fill --id technical-search --value "testartikel"`, then `"$V" expect --text "1 Einträge · Seite 1 von 1" --id technical-page-info` and `"$V" expect --text "Testartikel" --id technical-body`.
- **No match.** Run `"$V" fill --id technical-search --value "zzzz"`, then `"$V" expect --text "Keine passenden XML-Daten gefunden." --id technical-body`.
- **Raw XML.** Run `"$V" tab raw`, then `"$V" expect --text "<ram:Content>Synthetischer Hinweis 300</ram:Content>" --id raw-xml`.
- **Copy.** Run `"$V" click --id copy-xml-button`, then `"$V" expect --text "Kopiert ✓" --id copy-xml-button`.
- **Back.** Run `"$V" click --id new-file-button`, then `"$V" expect --text "Datei hier ablegen" --id drop-zone`.
- **Back with the logo.** Run `"$V" example ubl`, then `"$V" click --role link --name "Startseite"` and `"$V" expect --text "Datei hier ablegen" --id drop-zone`.

## Gotchas

- The category fixtures are deliberately minimal. KoSIT rejects them, so the badge reads `HANDLUNGSBEDARF`. That is correct and says nothing about the VAT display.
- Labels in small capitals are uppercase in `text` output. `expect` ignores case, so quote the label as written in the page.
- `Kopiert ✓` disappears after 1.4 seconds. Run the check directly after the click. It proves the message, not the clipboard content.
- The document number of `many-rows.xml` is also `CII-DEMO-1`. Tell the two apart by the number of entries.
