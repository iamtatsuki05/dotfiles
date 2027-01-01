# Agent Skills

Japanese version: [README_JA.md](README_JA.md)

This directory is the shared skill tree for Codex-compatible agents and Waza eval suites.
`dotfiles/.agent/sync.sh` symlinks it into each supported agent home.

## Overview

```text
skills/
├── .system/                 # OpenAI bundled / system skill
├── <skill>/                 # repo-local / vendored skill
├── upstreams.json           # external skill manifest
└── review-prompts/          # upstream review prompt templates
```

Each directory with a `SKILL.md` is one loadable skill.
For discovery compatibility, every regular skill lives at the flat path `skills/<name>/SKILL.md`, regardless of provenance.
`references/`, `scripts/`, `agents/`, and `assets/` are supporting files scoped to that skill.

## Ownership Types

- `repo-local`: maintained directly in this dotfiles repository.
- `system`: bundled Codex / OpenAI skill. Treat it as upstream-derived; document the intent when editing it locally.
- `vendored`: imported from an external repository. `upstreams.json` records the repository, pinned commit, mappings, and security review.
- `local-only`: installed or generated local state. Usually not tracked by Git.
- `support`: not a skill itself, but used to manage or review skills.

Use `scripts/agent_skill_upstreams.py` and `upstreams.json` when adding or updating external skills.
Do not manually copy external skill trees without recording provenance and review metadata.

## Root Repo-Local Skills

| Skill | Purpose | Notes |
|---|---|---|
| `agent-cli-consult` | Consult Codex CLI or Claude Code CLI read-only through stdin prompts for review, debugging, and analysis. | Only when the user explicitly asks for an external CLI. |
| `agent-delegation` | Scope subagent and reviewer work, verify results, and manage waits and review decisions. | Read only before delegation; does not grant authority to delegate. |
| `agent-work-log` | Maintain sessions and checkpoints for repository changes, handoffs, and delegated work. | Read supplemental-file and local-wiki references only when applicable. |
| `agent-job-scheduler` | Queue, inspect, retry, and cancel long non-interactive jobs for ten agent CLIs, with allowlist, stale recovery, and launchd scheduling. | Bundles the app, README, and pytest. |
| `ai-text-score` | Score a draft's AI-likeness per chunk with a local LoRA-merged Open Pangram EditLens model (any language; md/tex/txt/docx/pdf/pptx/html), list the sentences behind high scores with rule hints, and revise only concrete problems. | Bundles a uv app (pytest, mypy, ruff, analysis scripts, devlog). Needs gated HF access; model is CC BY-NC-SA 4.0 (non-commercial). Auto-selects CUDA/MPS/CPU. Not for judging others' authorship or detector-evasion edits. |
| `alphaxiv-paper-lookup` | Summarize, compare, and extract implementation details from arXiv papers via the alphaxiv overview and full-text Markdown. | Verify numbers against the full text before reporting. |
| `auto-debugger` | Explain or diagnose concrete errors and failing tests; make scoped fixes when requested. | Use tests, logs, or a debugger and add regression tests where useful. Route unstable reproduction or performance issues to `diagnosing-bugs`, and CI workflow issues to `ci-cd`. |
| `ci-cd` | Create, edit, and debug CI/CD workflows (GitHub Actions, GitLab CI, CircleCI). | Checks permissions and deploy impact first and confirms the real CI run before reporting. Not for app code that merely fails in CI. |
| `compatibility-safety` | Reject unjustified aliases, silent fallbacks, default-value fallbacks, legacy paths, and silent runner/backend substitution. | Read when a diff you write or review contains one, not at implementation start. |
| `database-dev` | Design and review schemas, indexes, queries, and migrations with EXPLAIN-based diagnosis, expand-contract migrations, and approval gates for shared environments. | Read once per session; SQL and NoSQL. |
| `eng-practices` | PR/CL title and description, splitting into small PRs, replying to reviewer comments. | Read only when writing the PR description. Not for performing reviews; the review request defines the output format. |
| `gemini-web-task` | Run Gemini Web Tasks via the CLI or T3 Code and verify the model and reasoning level. | Covers account selection, quotas and existing Mac MCP connections. |
| `go-dev` | Implement, test, and review Go with go.mod-aware syntax, table-driven tests, errgroup/context rules, and -race checks. | Read once per session; not for CI YAML or non-Go services. |
| `git-github-flow` | Run Git/GitHub work as check, scoped write, readback: owner/repo and login from the remote, Draft PRs with explicit assignee and labels, CI-gated Ready, no force-push. | References cover fork PRs, PR review posting, history cleanup, and gh-stack. |
| `issue-driven-development` | Implement an existing issue through specification decisions, verification, review, and requested PR delivery. | Excludes reading/creating issues and standalone PR reviews; Git/GitHub operations stay in `git-github-flow`. |
| `goal-prompt-builder` | Turn a request into a durable Codex `/goal` prompt with scope, checkpoints, and a verifiable stopping condition. | Invoked as `$goal-prompt-builder`; refuses goals that delegate production, billing, or permission decisions. |
| `gws` | Operate Google Calendar, Drive, Gmail, and Tasks through the gws CLI helpers and low-level API. | Reads run immediately; writes go through dry-run or draft and user approval. |
| `html-preview-review` | Render a verified result as a private local HTML review board and show it in one presenter, only when the user asks for a preview. | Never falls back to an OS browser; reports an undisplayed board as unmet. |
| `huggingface-jobs` | Plan and monitor Hugging Face Jobs, including TRL fine-tuning and private checkpoints. | Uses mise-managed `pipx:hf`. Preview compute cost and configuration before dispatch. |
| `kaggle-cli` | Run private Kaggle scripts, check accelerator quota, monitor quietly and retrieve versioned outputs. | Uses mise-managed `pipx:kaggle`. Each job directory allows one push attempt. |
| `markdown-docs` | Structure, syntax, links, and tables of a Markdown document itself (README, docs/, guides, release notes): create, edit, review. | Not for README edits riding along with code changes or for slides/PDF/LaTeX. Japanese naturalness belongs to `natural-japanese`. |
| `markitdown` | Convert PDF, Office, HTML, and URLs into Markdown with the markitdown CLI, with a PDF fallback via uvx. | Never retry a failed PDF; switch to markitdown[pdf] or pdftotext. |
| `missing-tools` | Run an unavailable command through project env, mise, Nix, or comma without a global install. | Record the resolved form in checkpoint.md. |
| `olcli` | Pull, diff, push, sync, and compile Overleaf projects and manage comments and tracked changes with the olcli CLI (mise `npm:@aloth/olcli`). | Run `olcli diff` before any write, push and sync text with `--ot` (minimal edits that keep History and comments), and confirm push, sync, delete, and tracked-change operations with the user. The session cookie is plaintext; never print or commit it. |
| `prompt-tuner` | Improve prompts sent to a model API (system prompt, template, few-shot) with a run-evaluate-diagnose-fix loop. | Agent instructions go to `empirical-prompt-tuning`; Codex `/goal` prompts go to `goal-prompt-builder`. |
| `python-dev` | Implement, test, and debug Python with the project's pyproject/ruff/mypy/pytest conventions; includes test-first and fail-fast rules. | Read once per session; not for notebooks, Slurm/env scripts, or docs. |
| `retrospective-codify` | Codify a session's lessons into a rule, skill, or lint check when the user asks; otherwise offer one 3-line proposal per session at most. | Agent-initiated candidates require cross-session recurrence. |
| `security-check` | Attacker-view review: secret leaks, injection, auth gaps, vulnerable dependencies. | Only when security is asked for explicitly. "Safety" reviews of launchers, rollouts, or destructive ops are normal reviews. Phase 1 secret grep is reusable alone. |
| `shaping-japanese-longform` | Restructure long-form Japanese articles, essays, and explanations without inventing facts, causes, or drama. | Removes document-progress narration and connects claims to evidence; sentence-level naturalness stays with `natural-japanese`. |
| `terraform-dev` | Write, validate, and review Terraform / OpenTofu with a plan-first workflow, moved/import blocks, state and secret handling, and approval gates for apply. | Read once per session; plan by default, apply only on request. |
| `typescript-dev` | Implement, test, and debug TypeScript / TSX using the project's tsconfig, lint, and test runner; covers Zod, type guards, and API-change sync. | Read once per session; Excludes HTML/CSS layout questions. |

## System Skills

`skills/.system/` contains bundled skills.
They use the same shape as repo-local skills, but their origin is Codex / OpenAI.

| Skill | Purpose |
|---|---|
| `imagegen` | Generate or edit AI bitmap assets and images. |
| `openai-docs` | Check current official OpenAI API / product documentation. |
| `plugin-creator` | Scaffold Codex plugin directories and manifests. |
| `skill-creator` | Guide new skill creation and skill improvements. |
| `skill-installer` | Install curated skills or GitHub-hosted skills into `$CODEX_HOME/skills`. |

## Vendored External Skills

These external skills are registered in `upstreams.json`.
Updates write security review reports under `dotfiles/.agent/work/skill-upstream-reviews/`.
Declare flat-layout-specific reference changes in `local_text_replacements`.
An update fails before overwriting local files if a source match count differs from `expected_count`.

| Group | Upstream | Local path | Contents |
|---|---|---|---|
| `empirical-prompt-tuning` | `mizchi/skills` | `empirical-prompt-tuning/` | Japanese skill for iteratively improving agent instructions through executor feedback. |
| `html-plan` | `anthropics/claude-plugins-community` | `html-plan/` | Interactive implementation plans with offline packing. Requested Git revisions fail fast; root Apache-2.0 license and plugin MIT declaration are both retained. |
| `mattpocock-skills` | `mattpocock/skills` | `grilling/`, `diagnosing-bugs/`, `domain-modeling/`, etc. | Current design, diagnosis, handoff, and architecture skills without deprecated aliases. Each skill includes the upstream LICENSE. |
| `superpowers` | `obra/superpowers` | `brainstorming/`, `dispatching-parallel-agents/`, `../skill-archives/systematic-debugging/`, `test-driven-development/`, `writing-skills/` | Five selected workflow areas. Three skills are vendored directly; systematic debugging is retained outside discovery in `../skill-archives/` with pinned upstream waiting references, and brainstorming is a minimal local Three Paths router. |
| `natural-japanese` | `coji/natural-japanese` | `natural-japanese/` | Japanese work-document writing and revision with deterministic linting, document-type guidance, and a local safety overlay. |
| `core-message-writing` | `shibayu36/agent-skills` | `core-message-writing/` | Writing guidance centered on the audience and core message. SKILL.md is unchanged; MIT LICENSE is included. |
| `herdr` | `ogulcancelik/herdr` | `herdr/` | Herdr pane/workspace control skill with a local safety overlay and copied Apache-2.0 license. |
| `no-ai-slop` | `petergyang/no-ai-slop` | `no-ai-slop/` | Edit English drafts or flag formulaic patterns without rewriting. Use `humanizer` to match a specific voice. |
| `stop-slop` | `hardikpandya/stop-slop` | `stop-slop/references/phrases.md` | English phrase dictionary for `ai-text-score` rule hints only. No skill entry point. |
| `pstack-principles` | `cursor/plugins` | `principle-make-operations-idempotent/`, `principle-separate-before-serializing-shared-state/` | Two principles for retries and shared state. Bodies and MIT LICENSE are unchanged; frontmatter is adapted, with explicit-only Codex invocation in local `agents/openai.yaml`. Other runtimes may not enforce that policy. |
| `delegate-skills` | `amElnagdy/delegate-skills` | `codex-delegate/`, `claude-delegate/` | Delegate one bounded coding task to a separate Codex CLI or Claude Code process through a relay that never commits, then review the diff and land it yourself. Local safety overlay pins read-only defaults and forbids permission-bypass flags. |
| `chatgpt-pro-line` | `pauljunsukhan/codex-chatgpt-pro-plugin` | `chatgpt-pro-line/` | Ask a logged-in ChatGPT Pro browser profile (dedicated Chrome, CDP on 127.0.0.1) for architecture, design, research, and debugging judgment with receipts and transcripts. Runtime only (no self-tests, no Codex MCP config); the local overlay requires an explicit user request, per-call approval for repo-context uploads, and keeps `.devspace/` uncommitted. |
| `japanese-tech-writing` | `k16shikano` gist `fd287c31…` | `japanese-tech-writing/` | Prose rules for Japanese technical book chapters, articles, and explanations: paragraph structure, argument rigor, reader load, restrained rhetoric, no LLM-style or translationese phrasing, no redundancy. Body unchanged; one discovery-boundary sentence is appended to the description. Work documents and sentence naturalness stay with `natural-japanese`; structure-only cleanup with `shaping-japanese-longform`. |
| `cognitive-rhythm-writing` | `k16shikano` gist `eb2929f1…` | `cognitive-rhythm-writing/` | Designs pacing for explanatory prose meant to be read through, by switching cognitive modes and keeping one unresolved tension open. Meant to be used together with `japanese-tech-writing`. Body unchanged; the frontmatter gains a license line and one discovery-boundary sentence appended to the description. |
| `k16shikano-gist-license` | `k16shikano` gist `67625f2a…` | `LICENSE` and `LICENSE-NOTICE.ja.md` in the two skills above | The author's Unlicense declaration covering all public gists. Tracked as its own entry with a separate pinned commit. |

### Matt Pocock Group

| Skill | Purpose |
|---|---|
| `codebase-design` | Provide shared vocabulary and principles for deep-module design. |
| `diagnosing-bugs` | Work through hard bugs and performance regressions with a red-capable feedback loop, minimization, hypotheses, instrumentation, and regression tests. |
| `domain-modeling` | Sharpen project terminology and prepare `CONTEXT.md` or ADR updates. |
| `grilling` | Stress-test a plan in dependency-aware rounds and wait for feedback between frontiers. |
| `grill-with-docs` | Compose `grilling` with `domain-modeling`. |
| `handoff` | Compact the conversation into a handoff document for another agent. |
| `improve-codebase-architecture` | Find architecture improvements, deep modules, and testability opportunities. |

### Superpowers Group

| Skill | Purpose |
|---|---|
| `brainstorming` | Route a software request to a spike, bounded change, or architectural design, and state the next user decision and durable artifact for each path; no approval gate, server, or telemetry. |
| `dispatching-parallel-agents` | Decide when independent tasks should be split across parallel agents. |
| `systematic-debugging` | Keep the local root-cause workflow and load pinned condition-based waiting guidance for flaky asynchronous tests. |
| `test-driven-development` | Anchor feature and bugfix implementation in TDD. |
| `writing-skills` | Support skill creation, editing, and verification workflows. |

`brainstorming` intentionally adapts only the upstream Three Paths idea. It does not vendor the upstream visual companion, background server, telemetry, automatic design commits, or universal approval gate.

## Local-Only / Ignored Skills

| Path | Contents |
|---|---|
| `hatch-pet/` | Curated skill for creating Codex pet spritesheets and packages. Installed through `skill-installer`; currently ignored as a local installation. |
| `codex-primary-runtime/` | Local Codex runtime state. Currently not tracked by Git. |
| `rex/SKILL.md` | The Rex CLI generates this file locally. Git and the managed skill inventory exclude this exact path. |
| `.hub/`, `.curator_state` | Skill hub / curator cache and state files. Not tracked by Git. |

## Support Files

| Path | Contents |
|---|---|
| `upstreams.json` | Manifest for vendored external skills. Stores repository, branch, pinned commit, mappings, tree hash, and security review metadata. |
| `review-prompts/skill-upstream-security.md` | Security review prompt template used when updating external skills. |

## Add Or Update Skills

- Add new local skills as `skills/<name>/SKILL.md`.
- Register external skills in `upstreams.json` with a pinned commit and security review.
- Use `references/` for long supporting material, `scripts/` for reusable validation or conversion scripts, and `agents/` for agent-specific files.
- Do not track secrets, caches, work logs, or local-only installations.
- When changing the `dotfiles/.agent/skills` layout, update Waza evals and the parent `dotfiles/.agent/README.md` / `README_JA.md` if needed.

## Common Checks

```bash
python3 scripts/agent_skill_upstreams.py check
find dotfiles/.agent/skills -name SKILL.md -print | sort
git status --short --ignored dotfiles/.agent/skills
```
