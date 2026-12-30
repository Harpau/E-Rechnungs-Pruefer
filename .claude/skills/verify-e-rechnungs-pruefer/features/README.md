# E-Rechnungs-Prüfer verification map

This directory is the maintained source for verifying what users of E-Rechnungs-Prüfer see and do. Read this index before driving the app, then use the matching feature file as the recipe.

## Baseline preconditions

- Work in the root of the checkout under test and set `V=.claude/skills/verify-e-rechnungs-pruefer/scripts/verify.mjs`.
- Run `"$V" start`, then `"$V" doctor`, and require `ok` on every line. A feature file names other start options where it needs them.
- Run `eval "$("$V" env)"` in every shell that uses `$BASE`, `$EVIDENCE`, `$INPUTS` or `$API_TOKEN_FILE`.
- Every recipe starts on the start page. Run `"$V" open` to get there.
- Never drive an instance that was not started by this verification run.

## Driving conventions

- Treat every command as literal and run the bullets of a recipe in order.
- `upload` and `example` print `result: …` or `error: …`. Compare the line with the recipe.
- Quoted UI texts are German and must stay unchanged.
- Expected amounts, statuses and rule IDs belong to the named synthetic file. If a fixture or rule changes on purpose, update the map in the same change.

## Proof and skip reporting

- UI proof is a `shot` (screenshot and ARIA snapshot) of the resulting state. Look at the image.
- Export proof is the saved file and a check of its content.
- API proof is the status code, the headers and the body.
- Name the feature ID and the entry point in every evidence file name, for example `open-drop-cii-o`.
- Report an unreachable path with the attempted command and the unmet precondition.
- Do not report a skipped entry point as verified through a different path.
- Finish every run with `"$V" leftovers`, then `"$V" stop`.

## Feature entry contract

Each feature file starts with an H1 title and one paragraph describing the user-visible behavior. It then uses exactly four H2 sections in this order.

1. `Sub-features` lists short IDs with one line for each behavior.
2. `How to get to it (user POV)` lists every user entry point.
3. `Driving it with verify.mjs` starts with `Preconditions:` and uses labeled bullets that pair each user action with an exact command and observable result.
4. `Gotchas` lists traps that can waste or invalidate a verification run.

Keep implementation details out of the map.

## Features

- [Open an invoice](./open-invoice.md) covers click, keyboard, drag and drop, examples, hybrid PDFs and rejected files.
- [Read the invoice](./read-invoice.md) covers the invoice tab, VAT categories, the XML data table, raw XML and going back.
- [Check the validation result](./validation-result.md) covers the three status axes and every official KoSIT outcome.
- [Save and print reports](./save-reports.md) covers JSON, XML, both HTML reports and printing.
- [Use the HTTP API](./http-api.md) covers all endpoints, the PDF report, errors and the protected mode with a token.

Not mapped: Windows desktop mode and service (see `docs/ACCEPTANCE.md`), Docker, the Node-RED example flow, and the 503 answer under load.
