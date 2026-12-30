# Use the HTTP API

Automations send an invoice to the local API and receive the analysis, the original XML, or an HTML or PDF report. In protected mode every call except the health check needs a bearer token.

## Sub-features

- `api-health` reports version, schema and KoSIT readiness.
- `api-example` serves the two synthetic example files.
- `api-analyze` returns the analysis, schema 2.
- `api-xml` returns the invoice XML byte for byte.
- `api-report` returns the HTML report with status headers.
- `api-pdf` returns the PDF report with the same headers.
- `api-error` answers unusable files with 422 and a German reason.
- `api-docs` shows the interactive endpoint list in a browser.
- `api-token` refuses calls without a valid token and keeps the browser session separate.

## How to get to it (user POV)

- Call `GET /api/health` or `GET /api/examples/{cii|ubl}`.
- Send a form with `file` to `POST /api/analyze`, `/api/xml`, `/api/report` or `/api/report/pdf`. Optional fields are `official` and, for reports, `scope`.
- Open `/api/docs` in a browser for the endpoint list.

## Driving it with verify.mjs

Preconditions:

- `"$V" doctor` reports `ok` on every line and `eval "$("$V" env)"` was run.

- **Health.** Run `curl -fsS -o "$EVIDENCE/api-health.json" "$BASE/api/health"`. The file contains `"status":"ok"` and the version from `VERSION`.
- **Example.** Run `curl -fsS -o "$EVIDENCE/api-example.xml" "$BASE/api/examples/cii"`, then `cmp "$EVIDENCE/api-example.xml" app/examples/cii-rechnung-demo.xml`.
- **Analyze.** Run `curl -fsS -F "file=@tests/fixtures/xrechnung-3.0-cii-valid.xml" -o "$EVIDENCE/api-analyze.json" "$BASE/api/analyze"`, then `python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); a=d["assessment"]; assert d["schema_version"]==2 and [a[k]["status"] for k in ("official","internal","processing")]==["accepted","clear","complete"]' "$EVIDENCE/api-analyze.json"`.
- **XML.** Run `curl -fsS -F "file=@$INPUTS/hybrid-cii.pdf" -o "$EVIDENCE/api-xml.xml" "$BASE/api/xml"`, then `cmp "$EVIDENCE/api-xml.xml" tests/fixtures/xrechnung-3.0-cii-valid.xml`.
- **HTML report.** Run `curl -fsS -D "$EVIDENCE/api-report.headers" -F "file=@tests/fixtures/xrechnung-3.0-ubl-invoice-br-de-6.xml" -o "$EVIDENCE/api-report.html" "$BASE/api/report"`, then `grep -qi "^x-einvoice-conformity-status: rejected" "$EVIDENCE/api-report.headers"`, `grep -qi "^x-einvoice-internal-status: clear" "$EVIDENCE/api-report.headers"` and `grep -qi "^x-einvoice-report-scope: readable" "$EVIDENCE/api-report.headers"`.
- **PDF report.** Run `curl -fsS -D "$EVIDENCE/api-pdf.headers" -F "file=@app/examples/cii-rechnung-demo.xml" -F "scope=complete" -o "$EVIDENCE/api-pdf.pdf" "$BASE/api/report/pdf"`, then `grep -qi "^x-einvoice-report-scope: complete" "$EVIDENCE/api-pdf.headers"` and `.venv/bin/python -c 'import sys; from pypdf import PdfReader; r=PdfReader(sys.argv[1]); assert "CII-DEMO-1" in "".join(p.extract_text() for p in r.pages)' "$EVIDENCE/api-pdf.pdf"`. Open the PDF and look at it.
- **Unusable file.** Run `test "$(curl -sS -o "$EVIDENCE/api-error.json" -w "%{http_code}" -F "file=@$INPUTS/view-only.pdf" "$BASE/api/analyze")" = 422`, then `grep -q '"type":"invoice_input_error"' "$EVIDENCE/api-error.json"`.
- **Nothing stored.** Run `"$V" leftovers`.

`api-docs` is a known failure as of version 2.2.2:

- **Endpoint list.** Run `"$V" open /api/docs`. Expected is a list of all endpoints. Actual is `FAILED: request outside the app: https://cdn.jsdelivr.net/…` and an empty page. Report it as failed, then run `"$V" open` to get back. See Gotchas.

`api-token` needs its own run, started with `--api-token`:

- **Refused.** `curl -sS -w " %{http_code}" -F "file=@app/examples/ubl-rechnung-demo.xml" "$BASE/api/analyze"` answers 403 with `"type":"desktop_session_error"`. The header `Authorization: Bearer falsch` also gives 403, with `Das API-Zugriffstoken ist ungültig.`
- **Accepted.** The same call with `-H "Authorization: Bearer $(cat "$API_TOKEN_FILE")"` answers 200.
- **Health stays open.** `curl -fsS "$BASE/api/health"` works without a token.
- **Browser session.** `"$V" open` and `"$V" example ubl` work without the bearer token.

A server without KoSIT needs `--no-kosit`: `POST /api/analyze` without `official=false` answers 200 with `assessment.official.status` = `unavailable` and `assessment.processing.status` = `incomplete`, never `rejected`.

## Gotchas

- `/api/docs` answers 200, but the page stays blank. It loads its script and styles from a public CDN, and the app's own Content-Security-Policy blocks that. A status check with `curl` hides the problem. Remove this entry when the page works without external requests.
- `official` defaults to `true`. Without KoSIT send `official=false`, otherwise the processing is reported as incomplete.
- `-f` makes `curl` fail on 4xx, which hides the body. Leave it out when the error answer is what you want to prove.
- In a git worktree there is no `.venv`. Use the Python of the main checkout for the PDF check.
- The API sends the fixed name `E-Rechnungs-Pruefbericht.pdf`, not the invoice number. That protects invoice data.
- Never print the bearer token or copy it into evidence.
