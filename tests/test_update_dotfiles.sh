#!/usr/bin/env zsh
set -euo pipefail

readonly TEST_DIR="${0:A:h}"
readonly REPO_ROOT="${TEST_DIR:h}"
readonly UPDATE_SCRIPT="$REPO_ROOT/scripts/update_dotfiles.sh"

source "$TEST_DIR/lib/assertions.sh"

FIXTURE=""
CLONE=""
LOG_FILE=""

git_quiet() {
  git -c user.name=test -c user.email=test@example.invalid -c init.defaultBranch=main "$@" >/dev/null 2>&1
}

setup_fixture() {
  local seed

  FIXTURE="$(mktemp -d "${TMPDIR:-/tmp}/update-dotfiles-test.XXXXXX")"
  FIXTURE="${FIXTURE:A}"
  seed="$FIXTURE/seed"
  CLONE="$FIXTURE/clone"
  LOG_FILE="$FIXTURE/calls.log"

  mkdir -p "$seed/scripts/lib"
  cp "$REPO_ROOT/scripts/lib/"{setup_profile,update_options}.sh "$seed/scripts/lib/"
  cp "$UPDATE_SCRIPT" "$seed/scripts/update_dotfiles.sh"
  for name in apply_updates.sh update_managed_versions.sh; do
    print -r -- "print -r -- \"$name:\$*\" >> \"$LOG_FILE\"" > "$seed/scripts/$name"
  done
  print -r -- 'lock-v1' > "$seed/flake.lock"
  print -r -- 'tool-a' > "$seed/tools.txt"

  git_quiet init "$seed"
  git_quiet -C "$seed" add -A
  git_quiet -C "$seed" commit -m seed
  git_quiet clone --bare "$seed" "$FIXTURE/remote.git"
  git_quiet clone "$FIXTURE/remote.git" "$CLONE"
  mkdir -p "$CLONE/.git/hooks"
  print -r -- "#!/bin/sh
echo hook >> \"$LOG_FILE\"" > "$CLONE/.git/hooks/post-merge"
  chmod +x "$CLONE/.git/hooks/post-merge"
}

push_upstream_change() {
  local other="$FIXTURE/other"

  git_quiet clone "$FIXTURE/remote.git" "$other"
  print -r -- 'tool-b' >> "$other/tools.txt"
  print -r -- 'lock-v2' > "$other/flake.lock"
  git_quiet -C "$other" commit -am 'add tool-b'
  git_quiet -C "$other" push origin main
}

cleanup() {
  [[ -n "$FIXTURE" ]] && rm -rf "$FIXTURE"
  FIXTURE=""
}

test_pulls_then_applies_and_updates_with_passed_args() {
  setup_fixture
  push_upstream_change
  print -r -- 'lock-local' > "$CLONE/flake.lock"

  zsh "$CLONE/scripts/update_dotfiles.sh" --with-gui-apps > "$FIXTURE/out.log"

  assert_contains "$CLONE/tools.txt" 'tool-b'
  assert_contains "$CLONE/flake.lock" 'lock-v2'
  assert_contains "$FIXTURE/out.log" 'Restored modified flake.lock to HEAD before pull'
  assert_contains "$LOG_FILE" 'apply_updates.sh:'
  assert_contains "$LOG_FILE" 'update_managed_versions.sh:--with-gui-apps'
  assert_not_contains "$LOG_FILE" 'hook'
  [[ "$(sed -n 1p "$LOG_FILE")" == 'apply_updates.sh:' ]] || fail "apply_updates.sh must run before update_managed_versions.sh"
  cleanup
}

test_mise_only_scope_keeps_modified_lockfile() {
  setup_fixture
  print -r -- 'lock-local' > "$CLONE/flake.lock"

  zsh "$CLONE/scripts/update_dotfiles.sh" --only mise > "$FIXTURE/out.log"

  assert_contains "$CLONE/flake.lock" 'lock-local'
  assert_contains "$LOG_FILE" 'update_managed_versions.sh:--only mise'
  cleanup
}

test_fails_without_upstream_before_updating() {
  local rc=0

  setup_fixture
  git_quiet -C "$CLONE" checkout -b no-upstream
  print -r -- lock-local > "$CLONE/flake.lock"
  zsh "$CLONE/scripts/update_dotfiles.sh" > "$FIXTURE/out.log" 2>&1 || rc=$?

  (( rc != 0 )) || fail "expected failure without upstream"
  assert_contains "$FIXTURE/out.log" 'has no upstream'
  assert_contains "$CLONE/flake.lock" lock-local
  [[ ! -e "$LOG_FILE" ]] || fail "no update step should run without upstream"
  cleanup
}

test_invalid_options_preserve_repository() {
  local args rc before
  setup_fixture
  push_upstream_change
  print -r -- lock-local > "$CLONE/flake.lock"
  before="$(git -C "$CLONE" rev-parse HEAD)"
  for args in '--only typo' '--only' '--unknown' '--shell fish' '--profile typo' '--profile=' \
      '--nix-input typo' '--only mise --nix-input nixpkgs' '--only=hermes --nix-input=home-manager'; do
    rc=0
    zsh "$CLONE/scripts/update_dotfiles.sh" ${=args} > "$FIXTURE/out.log" 2>&1 || rc=$?
    (( rc != 0 )) || fail "invalid options accepted: $args"
    [[ "$(git -C "$CLONE" rev-parse HEAD)" == "$before" ]] || fail "invalid options pulled changes"
    assert_contains "$CLONE/flake.lock" lock-local
    assert_not_exists "$LOG_FILE"
  done
  cleanup
}

test_staged_lockfile_is_preserved() {
  local rc=0
  setup_fixture
  print -r -- lock-staged > "$CLONE/flake.lock"
  git_quiet -C "$CLONE" add flake.lock
  print -r -- lock-local > "$CLONE/flake.lock"
  zsh "$CLONE/scripts/update_dotfiles.sh" > "$FIXTURE/out.log" 2>&1 || rc=$?
  (( rc != 0 )) || fail "staged lockfile must stop update"
  [[ "$(git -C "$CLONE" show :flake.lock)" == lock-staged ]] || fail "staged lockfile changed"
  assert_contains "$CLONE/flake.lock" lock-local
  assert_not_exists "$LOG_FILE"
  cleanup
}

test_symlinked_lockfile_is_preserved() {
  local rc=0
  setup_fixture
  print -r -- lock-local > "$FIXTURE/local-lock"
  ln -sf "$FIXTURE/local-lock" "$CLONE/flake.lock"
  zsh "$CLONE/scripts/update_dotfiles.sh" > "$FIXTURE/out.log" 2>&1 || rc=$?
  (( rc != 0 )) || fail "symlinked lockfile must stop update"
  [[ -L "$CLONE/flake.lock" ]] || fail "lockfile link replaced"
  assert_file_content "$FIXTURE/local-lock" lock-local
  assert_not_exists "$LOG_FILE"
  cleanup
}

test_failed_pull_restores_local_lockfile() {
  local rc=0
  setup_fixture
  print -r -- lock-local > "$CLONE/flake.lock"
  git_quiet -C "$CLONE" remote set-url origin "$FIXTURE/missing.git"
  zsh "$CLONE/scripts/update_dotfiles.sh" > "$FIXTURE/out.log" 2>&1 || rc=$?
  (( rc != 0 )) || fail "pull should fail"
  assert_contains "$CLONE/flake.lock" lock-local
  assert_not_exists "$LOG_FILE"
  cleanup
}

trap cleanup EXIT
test_invalid_options_preserve_repository
test_staged_lockfile_is_preserved
test_symlinked_lockfile_is_preserved
test_failed_pull_restores_local_lockfile
test_pulls_then_applies_and_updates_with_passed_args
test_mise_only_scope_keeps_modified_lockfile
test_fails_without_upstream_before_updating
echo "PASS: update_dotfiles"
