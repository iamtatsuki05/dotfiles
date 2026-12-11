---
name: olcli
description: "Use when the user asks to work with an Overleaf project from the terminal via olcli: installing or signing in, pulling, diffing, pushing, syncing, uploading or editing files, compiling or downloading outputs (PDF, .bbl, zip), managing projects, or reading and managing comments and tracked changes. Do not use for local-only LaTeX builds, LaTeX writing advice, or the Overleaf web UI."
---

# olcli

Operate Overleaf projects (overleaf.com or self-hosted) from the terminal with `olcli` (1.2.0 verified). There is no public Overleaf API: olcli acts with the user's session cookie, so every write lands in a shared project under the user's name and collaborators see it immediately.

## Install and sign-in

Managed by mise (`"npm:@aloth/olcli" = "latest"`, needs Node 22+).

```bash
olcli --version                      # or: mise exec 'npm:@aloth/olcli' -- olcli --version
olcli auth status                    # instance, account, credential source, config path; exit 4 = not signed in
```

- If `auth status` exits 4, ask the user to run `olcli auth --browser` themselves (it opens a browser and waits for login). Without a usable browser, they can run `olcli auth --cookie` with no value for a hidden prompt. Do not ask for the cookie in chat, and do not pass it on the command line (`auth --cookie <value>` or the per-command `--cookie <session>` override).
- Credentials are read in this order: `OVERLEAF_SESSION`, `.olauth` in the current directory, the global config (`~/Library/Preferences/olcli-nodejs/config.json` on macOS), then `OVERLEAF_EMAIL`/`OVERLEAF_PASSWORD` or a password stored with `auth --save-password`. Everything on disk is plaintext. Never print these values (no `env`, `echo`, or `cat` of the files) and never commit them; do not use `--save-local` inside a git repository unless `.olauth` is gitignored. `logout` clears the files but cannot unset environment variables.
- Self-hosted: `olcli config set-url <url>` and, if needed, `olcli config set-cookie-name overleaf.sid`, or `--base-url` per command.

## Reading (no remote writes)

```bash
olcli list --json                    # project names and IDs (24-char hex from the URL also works as the project)
olcli info "My Paper"
olcli pull "My Paper" [dir]          # default dir is the project name; writes .olcli.json there
olcli diff                           # local vs. the live remote; a/ = remote, b/ = local
olcli diff --name-only --exit-code   # 0 same, 1 differs, 2 failed (including an expired session)
olcli comments list --status open --context 2
olcli comments list --changes        # tracked changes with their ids
olcli project history -n 20
```

- Inside a pulled directory (with `.olcli.json`) the project argument can be omitted.
- `pull` keeps local files modified after the last pull recorded in `.olcli.json`; `pull --force` overwrites them. Without `.olcli.json` (for example an existing directory passed as `[dir]`) it overwrites local files with no check, so never pull into an existing working tree without confirming.
- `diff --latexdiff` (latexdiff on PATH) only writes a marked-up `.tex` locally under `.olcli-diff/`. Adding `--pdf` is not read-only: it uploads `olcli-latexdiff.tex` to the project, compiles, and deletes it again. Treat it as a write.

## Build outputs

```bash
olcli compile [-r chapters/main.tex]     # -r picks the root document (also on pdf and output); pass it every time when the project has several
olcli pdf -o paper.pdf
olcli output --list
olcli output bbl -o main.bbl             # arXiv needs the .bbl
olcli zip -o project.zip
```

Exit 1 covers compile errors as well as network, not-found, and Overleaf errors. When the compile itself ran and failed, fetch `olcli output log -o main.log` and report the first LaTeX error instead of retrying.

## Writing to Overleaf

Every command not listed under Reading or Build outputs changes the shared project. Before running one, state the target project, the files, and the command, and get the user's go-ahead.

1. Run `olcli diff` (fetches the remote fresh) and show what will be overwritten. `push --dry-run` only lists files by modification time, so it is not a content check.
2. Prefer the narrowest write:
   - one text edit: `olcli edit main.tex --old "..." --new "..." --dry-run`, then rerun without `--dry-run` and with `--expected-version <n>` from the preview. It goes through Overleaf's real-time channel and merges with coauthors; add `--track` to leave it as a suggestion.
   - changed files: `olcli push --ot`. Always pass `--ot` to `push`, `sync`, and `upload` of text files. It sends only the changed characters over the real-time channel, so Overleaf History shows the actual edit, comments on untouched text stay anchored, and concurrent coauthor edits are 3-way merged (merged text is written back to the local file). Binary files fall back to a plain upload.
   - plain `olcli push` without `--ot` replaces each remote file wholesale: History records a whole-file change, comments anchored in it can be lost, and coauthor edits to it are discarded. Use it only when the user explicitly asks for it.
   - `--ot` merges against the last-synced snapshot in `.olcli-base/`, written by `pull`. If a file has no snapshot, it stops with a conflict; run `olcli pull` (or `olcli diff`) first instead of adding `--force`. On exit 5, nothing was written for that file: pull, re-check, and retry. Keep `.olcli-base/` out of git commits.
   - `olcli sync --ot` is pull + push and also deletes remote files that were deleted locally. Use `sync --ot --no-delete` unless the user asked for deletions, and preview with `olcli sync --dry-run --verbose`.
   - one file: `olcli upload --ot <file>` (text) or `olcli upload <file>` (binary). A relative local path keeps its folders, an absolute one lands at the project root under its basename; pass `--to <path>` to be explicit.
3. Afterwards, run `olcli diff --name-only` to confirm nothing is left over.

When working through review comments: before retrying a `comments reply`, check `comments list --json` for the same reply so it is not posted twice, and before `comments resolve`, compile and confirm the fix shows in the PDF.

These need their own explicit confirmation even when the user asked for a sync:

- overwrite or delete remote content: `push --all`, `push --delete`, `--ot --force` (skips the 3-way merge), `--no-ignore` / `--no-default-ignore` (upload build artifacts), `upload` without `--ot` (replaces an existing remote file), plain `push`/`sync` without `--ot`, `delete`/`rm`, `rename`/`mv`.
- review state: `comments add|reply|resolve|reopen|delete`, `changes accept`, `changes reject --yes`, `changes suggest --yes`. `changes reject` and `changes suggest` without `--yes` only preview; show that preview first.
- projects and account: `project create`, `project rename`, `project rename-bulk --yes` (dry run without it), `logout`.

## Failures

- Exit 4 or `Overleaf rejected the session`: the cookie expired. Ask the user to rerun `olcli auth --browser`; do not loop.
- Exit 5: the project changed since the preview, or the write would collide with what is there (for example a rename onto an existing path); nothing was written. Re-run `diff` and show the user the new state.
- Timeouts on large projects: `olcli --timeout 60000 <command>`. Debug HTTP with the global `--verbose`.
- Files missing after push: check `olcli ignored` and `push --show-ignored` (`.olignore`, `.olignore.local`, built-in LaTeX artifact rules; a PDF next to a same-named `.tex` is ignored).

`olcli <command> --help`, `olcli help exit-codes`, and `olcli help environment` cover options not listed here. The git remote helper (`git clone overleaf::<url>`) and the MCP server (`olcli-mcp`) ship with the package but are not configured in this setup; use them only when the user asks.
