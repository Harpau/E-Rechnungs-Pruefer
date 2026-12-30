# Save and print reports

From the result view the user saves the analysis as JSON, the original invoice XML, a readable or a complete HTML report, or prints the readable report from the browser.

## Sub-features

- `save-json` saves the complete analysis, schema 2.
- `save-xml` saves the invoice XML byte for byte, also out of a PDF.
- `save-html` saves the readable report without technical data.
- `save-complete` saves the report with all XML data and raw reports.
- `save-print` opens the readable report in a new window for printing.

## How to get to it (user POV)

- Open an invoice, then choose `Prüfbericht JSON`, `XML speichern`, `HTML-Bericht`, `Vollständiger Bericht` or `Drucken / PDF` above the result.

## Driving it with verify.mjs

Preconditions:

- `"$V" doctor` reports `ok` on every line and `eval "$("$V" env)"` was run.
- The start page is open.

- **Load a hybrid PDF.** Run `"$V" upload "$INPUTS/hybrid-cii.pdf"`. The result title is `Rechnung XR-CII-SYNTH-1`.
- **XML out of the PDF.** Run `"$V" download --role button --name "XML speichern" --as save-xml-hybrid.xml`. The browser name is `factur-x.xml`. Run `cmp "$EVIDENCE/save-xml-hybrid.xml" tests/fixtures/xrechnung-3.0-cii-valid.xml`. No output means identical bytes.
- **JSON.** Run `"$V" download --role button --name "Prüfbericht JSON" --as save-json.json`. The browser name is `XR-CII-SYNTH-1-pruefbericht.json`. Run `python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); assert d["schema_version"]==2 and d["document"]["id"]=="XR-CII-SYNTH-1" and d["assessment"]["official"]["status"]=="accepted"' "$EVIDENCE/save-json.json"`.
- **Readable HTML.** Run `"$V" download --role button --name "HTML-Bericht" --as save-html.html`. The browser name ends in `-lesbare-e-rechnung.html`. Run `grep -q 'data-report-scope="readable"' "$EVIDENCE/save-html.html"`.
- **Complete HTML.** Run `"$V" download --role button --name "Vollständiger Bericht" --as save-complete.html`. The browser name ends in `-vollstaendiger-e-rechnungsbericht.html`. Run `grep -q 'data-report-scope="complete"' "$EVIDENCE/save-complete.html"`.
- **Print.** Run `"$V" print --as save-print`. The window title is `E-Rechnungsbericht XR-CII-SYNTH-1`. Run `grep -q "Berichtsumfang: Lesbarer Bericht" "$EVIDENCE/save-print.txt"`. Look at `save-print.png` and `save-print.pdf`.
- **XML from an XML file.** Run `"$V" open`, then `"$V" example ubl` and `"$V" download --role button --name "XML speichern" --as save-xml-ubl.xml`. Run `cmp "$EVIDENCE/save-xml-ubl.xml" app/examples/ubl-rechnung-demo.xml`.
- **Nothing stored.** Run `"$V" leftovers`.

## Gotchas

- Both HTML reports and printing analyse the file again, including KoSIT. Each one takes several seconds.
- The headless browser shows no print dialog. `save-print.pdf` is the browser's print rendering of the opened report, not the PDF of the API (`/api/report/pdf`), which has its own layout.
- Printing needs a pop-up window. If the app reports a blocked window, the command fails with that message.
- If an export fails, the app shows an alert box. The helper reports it as `alert: …` and fails.
