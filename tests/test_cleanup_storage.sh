#!/usr/bin/env zsh
set -euo pipefail

readonly TEST_DIR="${0:A:h}"
readonly REPO_ROOT="${TEST_DIR:h}"

source "$TEST_DIR/lib/assertions.sh"

FIXTURE=""
LOG_FILE=""
OUT_FILE=""

setup_fixture() {
  local tool

  FIXTURE="$(mktemp -d "${TMPDIR:-/tmp}/cleanup-storage-test.XXXXXX")"
  FIXTURE="${FIXTURE:A}"
  LOG_FILE="$FIXTURE/calls.log"
  OUT_FILE="$FIXTURE/out.log"

  mkdir -p "$FIXTURE/repo/scripts/lib" "$FIXTURE/bin"
  cp "$REPO_ROOT/scripts/cleanup_storage.sh" "$FIXTURE/repo/scripts/"
  cp "$REPO_ROOT/scripts/lib/command.sh" "$FIXTURE/repo/scripts/lib/"
  print -r -- "print -r -- \"package:\$*\" >> \"$LOG_FILE\"" > "$FIXTURE/repo/scripts/cleanup_package_caches.sh"

  for tool in npm bun go docker sudo nix-collect-garbage tmutil; do
    print -r -- "#!/bin/sh
echo \"$tool:\$*\" >> \"$LOG_FILE\"" > "$FIXTURE/bin/$tool"
    chmod +x "$FIXTURE/bin/$tool"
  done

  mkdir -p "$FIXTURE/home/.cache/huggingface/hub" "$FIXTURE/home/.config/gcloud/logs"
  print -r -- model > "$FIXTURE/home/.cache/huggingface/hub/model.bin"
  print -r -- secret > "$FIXTURE/home/.cache/huggingface/token"
  print -r -- log > "$FIXTURE/home/.config/gcloud/logs/a.log"
  print -r -- keep > "$FIXTURE/home/.config/gcloud/credentials.db"
}

run_cleanup() {
  HOME="$FIXTURE/home" PATH="$FIXTURE/bin:/bin:/usr/bin" \
    zsh "$FIXTURE/repo/scripts/cleanup_storage.sh" "$@" > "$OUT_FILE" 2>&1
}

cleanup() {
  [[ -n "$FIXTURE" ]] && rm -rf "$FIXTURE"
  FIXTURE=""
}

test_dry_run_removes_nothing() {
  local tool

  setup_fixture
  run_cleanup

  assert_contains "$OUT_FILE" 'DRY-RUN: nothing was removed'
  assert_contains "$OUT_FILE" 'npm cache clean --force'
  assert_contains "$OUT_FILE" "rm -rf $FIXTURE/home/.cache/huggingface/hub/*"
  assert_contains "$OUT_FILE" 'Skipping Nix system generations'
  assert_contains "$LOG_FILE" 'package:--include-mise --older-than 14d'
  assert_not_contains "$LOG_FILE" 'package:--include-mise --older-than 14d --apply'
  for tool in npm bun go sudo tmutil; do
    assert_not_contains "$LOG_FILE" "$tool:"
  done
  assert_not_contains "$LOG_FILE" 'docker:system prune'
  assert_file "$FIXTURE/home/.cache/huggingface/hub/model.bin"
  cleanup
}

test_apply_runs_every_step_and_keeps_other_files() {
  setup_fixture
  run_cleanup --apply --with-sudo --older-than 7d

  assert_contains "$LOG_FILE" 'package:--include-mise --older-than 7d --apply'
  assert_contains "$LOG_FILE" 'npm:cache clean --force'
  assert_contains "$LOG_FILE" 'bun:pm cache rm'
  assert_contains "$LOG_FILE" 'go:clean -modcache'
  assert_contains "$LOG_FILE" 'docker:system prune --all --force'
  assert_contains "$LOG_FILE" 'sudo:nix-collect-garbage --delete-older-than 7d'
  assert_contains "$LOG_FILE" 'tmutil:thinlocalsnapshots / 999999999999 4'
  assert_not_exists "$FIXTURE/home/.cache/huggingface/hub/model.bin"
  assert_file "$FIXTURE/home/.cache/huggingface/token"
  assert_not_exists "$FIXTURE/home/.config/gcloud/logs/a.log"
  assert_file "$FIXTURE/home/.config/gcloud/credentials.db"
  assert_contains "$OUT_FILE" 'Storage cleanup complete'
  cleanup
}

test_failed_step_continues_and_fails_at_end() {
  local rc=0

  setup_fixture
  print -r -- '#!/bin/sh
exit 3' > "$FIXTURE/bin/npm"
  run_cleanup --apply || rc=$?

  (( rc != 0 )) || fail "expected non-zero exit when a step fails"
  assert_contains "$OUT_FILE" 'finished with failures: npm'
  assert_contains "$LOG_FILE" 'go:clean -modcache'
  cleanup
}

test_skips_symlinked_cache_directory() {
  setup_fixture
  mkdir -p "$FIXTURE/shared/hub"
  print -r -- shared > "$FIXTURE/shared/hub/model.bin"
  rm -rf "$FIXTURE/home/.cache/huggingface/hub"
  ln -s "$FIXTURE/shared/hub" "$FIXTURE/home/.cache/huggingface/hub"
  run_cleanup --apply

  assert_contains "$OUT_FILE" 'is a symlink'
  assert_file "$FIXTURE/shared/hub/model.bin"
  cleanup
}

test_failed_package_cleanup_fails_dry_run() {
  local rc=0

  setup_fixture
  print -r -- 'exit 2' > "$FIXTURE/repo/scripts/cleanup_package_caches.sh"
  run_cleanup || rc=$?

  (( rc != 0 )) || fail "expected dry-run to fail when package cleanup fails"
  assert_contains "$OUT_FILE" 'finished with failures: package caches'
  cleanup
}

test_rejects_invalid_older_than() {
  local rc=0

  setup_fixture
  run_cleanup --older-than 2w || rc=$?

  (( rc != 0 )) || fail "expected failure for --older-than 2w"
  assert_contains "$OUT_FILE" '--older-than must look like 14d'
  cleanup
}

trap cleanup EXIT
test_dry_run_removes_nothing
test_apply_runs_every_step_and_keeps_other_files
test_failed_step_continues_and_fails_at_end
test_skips_symlinked_cache_directory
test_failed_package_cleanup_fails_dry_run
test_rejects_invalid_older_than
echo "PASS: cleanup_storage"
