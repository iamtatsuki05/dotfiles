---
name: huggingface-hub
description: "Use the Hugging Face hf CLI for Hub authentication, model and dataset search, downloads, uploads, repositories and Spaces. For remote training or compute use huggingface-jobs."
license: MIT
metadata:
  version: 1.0.1
  author: Hugging Face
  tags: "huggingface, hf, models, datasets, hub, mlops"
  platforms: "linux, macos, windows"
---

# Hugging Face CLI (`hf`) Reference Guide

The `hf` command is the modern command-line interface for interacting with the Hugging Face Hub, providing tools to manage repositories, models, datasets, and Spaces.

> **IMPORTANT:** The `hf` command replaces the now deprecated `huggingface-cli` command.

## Quick Start
*   **Installation:** This repository manages `pipx:hf` with mise. Check `mise which hf` and `mise exec -- hf version`. Install a missing configured CLI with `mise install pipx:hf`.
*   **Help:** Use `hf --help` to view all available functions and real-world examples.
*   **Authentication:** Check `hf auth whoami` privately. Let the user sign in with `hf auth login` if needed. Keep tokens out of arguments, logs and commits.
*   **Training:** Use `$huggingface-jobs` for TRL fine-tuning, GPU pricing, dry runs, monitoring, checkpointing and recovery.

---

## Core Commands

### General Operations
*   `hf download REPO_ID`: Download files from the Hub.
*   `hf upload REPO_ID`: Upload files/folders (recommended for single-commit; also handles resumable uploads of large directories).
*   Preview downloads with `hf download REPO_ID --revision COMMIT --dry-run`. For datasets add `--repo-type dataset`. Before uploading, check the exact file set, authorization and destination visibility. An existing repo retains its visibility.
*   `hf sync`: Sync files between a local directory and a bucket.
*   `hf env` / `hf version`: View environment and version details.

### Authentication (`hf auth`)
*   `login` / `logout`: Manage sessions using tokens from [huggingface.co/settings/tokens](https://huggingface.co/settings/tokens).
*   `list` / `switch`: Manage and toggle between multiple stored access tokens.
*   `whoami`: Identify the currently logged-in account.

### Repository Management (`hf repos`)
*   `create` / `delete`: Create or permanently remove repositories.
*   `duplicate`: Clone a model, dataset, or Space to a new ID.
*   `move`: Transfer a repository between namespaces.
*   `branch` / `tag`: Manage Git-like references.
*   `delete-files`: Remove specific files using patterns.

---

## Specialized Hub Interactions

### Datasets & Models
*   **Datasets:** `hf datasets list`, `info`, and `parquet` (list parquet URLs).
*   **SQL Queries:** `hf datasets sql SQL` — Execute raw SQL via DuckDB against dataset parquet URLs.
*   **Models:** `hf models list` and `info`.
*   **Papers:** `hf papers ls` — View daily papers.

### Discussions & Pull Requests (`hf discussions`)
*   Manage the lifecycle of Hub contributions: `list`, `create`, `info`, `comment`, `close`, `reopen`, and `rename`.
*   `diff`: View changes in a PR.
*   `merge`: Finalize pull requests.

### Infrastructure & Compute
*   **Endpoints:** Deploy and manage Inference Endpoints (`deploy`, `pause`, `resume`, `scale-to-zero`, `catalog`).
*   **Jobs:** Inspect existing runs with `hf jobs ps` and `hf jobs inspect NAMESPACE/JOB_ID`. Submitting or rerunning a Job can incur charges.
*   **Spaces:** Manage interactive apps. Includes `dev-mode` and `hot-reload` for Python files without full restarts.

### Storage & Automation
*   **Buckets:** Manage storage with `hf buckets create`, `cp`, `move`, `remove`, and `sync`.
*   **Cache:** Manage local storage with `list`, `prune` (remove detached revisions), and `verify` (checksum checks).
*   **Webhooks:** Automate workflows by managing Hub webhooks (`create`, `watch`, `enable`/`disable`).
*   **Collections:** Organize Hub items into collections (`add-item`, `update`, `list`).

---

## Advanced Usage & Tips

### Output flags on supported subcommands
*   `--format json`: Produces machine-readable output for automation.
*   `-q` / `--quiet`: Limits output to IDs only.

### Extensions & Skills
*   **Extensions:** Extend CLI functionality via GitHub repositories using `hf extensions install REPO_ID`.
*   **Skills:** Manage AI assistant skills with `hf skills add`.
