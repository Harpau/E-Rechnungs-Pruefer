---
name: verify-e-rechnungs-pruefer
description: Launch and drive the real E-Rechnungs-Prüfer (local FastAPI web app with a German browser UI, HTML/PDF reports and an HTTP API) and capture evidence. Use after changing anything under app/ (UI, parsers, validators, KoSIT, reports, API, access tokens), when asked to run, screenshot or verify the app, or to reproduce a user-visible bug. Not for the Windows installers, the Windows service or release acceptance.
---

# Verify E-Rechnungs-Prüfer

The app is a local web server without a database. A user opens `/` in a browser, loads an XML or PDF invoice, reads
the result in four tabs and saves reports. Automations use the same functions through `/api/*`.

`scripts/verify.mjs` starts a private instance (own port, own headless browser, own temp directory) and drives it.
Run every command from the root of the checkout under test:

```sh
V=.claude/skills/verify-e-rechnungs-pruefer/scripts/verify.mjs
"$V" help
```

Shell variables do not survive between tool calls, so set `V` again in each call. Every command exits 1 and prints
`FAILED: …` on failure. Do not hide that behind a pipe such as `| head`.

What to verify for a feature is in [`features/README.md`](features/README.md). Read it before driving.

## Out of scope

- Windows desktop mode, Windows service, installers, tray, autostart: follow `docs/ACCEPTANCE.md`. Those runs need
  the user's approval for each VM step. A pass here is no evidence for a release acceptance.
- Docker (`docker compose up`) uses the fixed port 8080 and is not covered by the helper.
- The repository gate `./scripts/check.sh` stays mandatory for changes. This skill does not replace it.

## Launch

```sh
"$V" start
```

This prints `run=`, `base=`, `evidence=` and `inputs=` once the instance is usable: `/api/health` answers, the
browser runs and the start page shows the drop zone. It takes about 10 seconds. There is nothing to migrate or seed.
`start` writes synthetic upload files to `inputs`, including PDFs, which must never be committed.

| Option | Use |
|---|---|
| `--no-kosit` | the app as a user without KoSIT sees it |
| `--api-token` | protected mode: the browser gets its own session, API calls need a bearer token |
| `--set KEY=VALUE` | any documented setting, for example `--set MAX_UPLOAD_BYTES=2097152` |

Requirements, all found automatically:

- `.venv` with the project dependencies. If missing: `./scripts/bootstrap_dev.sh`.
- Java and `vendor/kosit`. If missing: `python scripts/install_kosit.py`, or use `--no-kosit`.
- Node (tested with 26) and Playwright with Chromium from the npx cache. If missing:
  `npx -y playwright@1.64.1 install chromium`.

The three install commands download files. Ask the user before running them. In a git worktree the helper takes
`.venv` and `vendor/kosit` from the main checkout, but always runs the `app/` of the worktree.

Several runs can be live at the same time. Then pass `--run <id>` or set `VERIFY_RUN`; the helper refuses to guess.
Never drive an instance you did not start, especially one on port 8080: that is the user's own session.

## Doctor

```sh
"$V" doctor
```

Read-only. It checks that the process and the port are ours, the version matches `VERSION`, `app/` is unchanged since
start, KoSIT is ready for all rule sets, access control answers as configured, and the browser is alive. Run it after
`start` and whenever something looks off. On any `FAIL`, stop and start again. There is no auto-reload, so an edit under
`app/` always needs a new run. The one expected `FAIL` is `KoSIT` when you broke KoSIT on purpose with `--set`.

## Drive

```sh
"$V" example cii
"$V" upload tests/fixtures/cii-category-o.xml --via drop
"$V" tab validation
"$V" text --id official-state
"$V" expect --text "Akzeptiert" --id official-state
"$V" click --role button --name "← Andere Rechnung"
```

- `upload` and `example` wait for the analysis and print `result: <title> | <badge> | <amount>` or `error: <message>`.
  Both count as success of the command. Compare the line with what the recipe expects.
- Handles, in order of preference: `--id` (the IDs in `REQUIRED_UI_IDS` of `app/static/app.js` are a checked contract),
  `--role` with `--name`, then `--css`. The tabs are plain buttons, use `tab`.
- `text` and `expect` read only what is visible. An element in an inactive tab fails instead of returning hidden text.
- A command also fails on a JavaScript error, on an alert box of the app, and on any request to a host other than the
  instance. The app must never call external services during analysis, so such a request is a finding.
- For the API, use `curl` as an integrator would. `eval "$("$V" env)"` sets `RUN`, `BASE`, `EVIDENCE`, `INPUTS` and, in
  protected mode, `API_TOKEN_FILE`.

## Evidence

Everything goes to `reports/verify/<run>/evidence/` (ignored by Git, excluded from the release ZIP):

- `run.json`: commit, uncommitted files, hash of `app/`, version, KoSIT components, options.
- `actions.jsonl`: every browser command with its result, written automatically.
- `server.log`: the server output. The browser session token is removed on `stop`.
- What you save: `shot NAME` (full-page PNG plus ARIA snapshot), `text --as FILE`, `download --as FILE`,
  `print --as BASENAME`, and `curl -o "$EVIDENCE/…"`.

Proof standards:

- Use the path a user takes. Calling `analyze_bytes` or a FastAPI `TestClient` proves nothing here.
- Capture the action and the resulting state. Look at the screenshot, do not only create it.
- Open what was exported. A download event alone does not prove the content.
- `"$V" leftovers` after the last analysis proves that no upload stayed in the server's temp directory. KoSIT writes the
  invoice there while it runs, so call it only when no analysis is running.
- Do not mock KoSIT. If it is not installed, report the official checks as skipped, with the reason.
- Use only synthetic invoices (`app/examples`, `tests/fixtures`, `inputs`). If the user asks you to reproduce something
  with a real invoice, tell them that evidence then contains its data, and delete that run directory when done.

## Cleanup

```sh
"$V" stop
"$V" list
```

`stop` ends only the two process groups that `start` created and deletes `scratch/` (browser profile, inputs, tokens).
The evidence stays. `list` must show the run as `stopped`. Run `stop` after failed attempts as well; a failed `start`
cleans up after itself and keeps `server.log`. In a git worktree the evidence lies inside the worktree, so copy it before
the worktree is removed. Delete old run directories only if they are yours.

## Helpers

- `scripts/verify.mjs <command>`: all of the above. `help` lists every command. macOS and Linux only.
- `scripts/make_inputs.py <directory>`: writes the synthetic upload files. `start` calls it, you rarely need it directly:
  `.venv/bin/python .claude/skills/verify-e-rechnungs-pruefer/scripts/make_inputs.py <directory>`.
