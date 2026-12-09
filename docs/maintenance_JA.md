# 日常のメンテナンス

[English](maintenance.md) · [ドキュメント一覧](README_JA.md)

最初にリポジトリを更新し、変更された設定層だけを適用します。Git pull hook は
軽量な管理ファイルを同期しますが、Nix や mise の明示的な更新は代行しません。

## 既存 clone を更新する

別の PC で mise・Homebrew・Nix に追加した tool をこの PC にも入れて最新にするときは、
次の 1 コマンドで済みます。

```sh
mise run update                       # CLI のみ
mise run update -- --with-gui-apps    # GUI アプリと Homebrew cask も含める
```

`git pull --ff-only` で他 PC の変更を取り込み、`scripts/apply_updates.sh` で chezmoi・
agent ファイル・Git hook を適用してから、`mise run package-update` と同じ更新
（未導入 tool の導入を含む）を実行します。引数は `scripts/update_managed_versions.sh`
へそのまま渡します。`flake.lock` は更新で作り直すため、ローカルで変更されていれば
一時ディレクトリへ退避してから HEAD に戻して pull します（`--only mise` と
`--only hermes` では触りません）。それ以外のローカル変更が pull と衝突した場合は
git が止めます。

段階ごとに確認しながら更新する場合は、次の手順を使います。

```sh
cd ~/src/dotfiles
git pull --ff-only

# chezmoi 管理のホームファイルを確認して適用
zsh scripts/chezmoi_apply.sh --dry-run
zsh scripts/chezmoi_apply.sh --mark-default

# CLI 用 Nix profile をビルド確認して適用
zsh scripts/nix_install.sh --cli-only --dry-run
zsh scripts/nix_install.sh --cli-only
```

GUI アプリも更新する desktop host では、次を実行します。

```sh
zsh scripts/nix_install.sh --with-gui-apps
```

`flake.nix`、`flake.lock`、`config/nix/` が変わった場合は、Nix の手順を実行します。
`dotfiles/.agent/` が変わった場合は、agent sync を実行します。

## 目的に合う最小の更新 task を選ぶ

```sh
# flake.lock だけ更新
mise run lock-update

# nixpkgs input だけ更新
mise run lock-update-nixpkgs

# Nix 管理 tool を更新して適用
mise run nix-update

# nixpkgs を更新してから Nix package set を適用
mise run nixpkgs-update

# mise 管理 tool を、設定済み release line 内で更新
mise run mise-update

# Nix、mise 管理 tool、Hermes Agent をまとめて更新
mise run package-update
```

`features.macos` が `true`（既定値）の macOS で Homebrew の GUI fallback entry がある場合、
`mise run package-update` は既定で CLI 用 Nix profile を使います。Nix の GUI package set
と Homebrew 管理の GUI fallback の両方を適用する場合は、`-- --with-gui-apps` を付けて
ください。
Hermes Agent だけなら `mise run hermes-update` を使います。

Macで `features.macos` が `false` の場合は、`--with-gui-apps` を指定してもGUIパッケージや
管理対象のHomebrew更新は有効になりません。CLIパッケージとmiseは維持します。
詳しくは[Mac用の追加機能をOFFにする](configuration-ownership_JA.md#mac用の追加機能をoffにする)を参照してください。

### Antigravity CLI のインストールを復旧する

macOS で Homebrew が `bin/agy` に対して `already a Command Wrapper` と表示した場合は、
リポジトリのルートで次を実行します。

```sh
bash scripts/repair_antigravity_cli.sh
```

旧版の実行ファイルの署名を確認し、表示されたパスに退避してから Homebrew でインストールします。
インストールに失敗し、`bin/agy` が空いていれば旧版を元に戻します。
復旧後は `mise run package-update -- --with-gui-apps` を再実行できます。

## Git pull hook が行う範囲を把握する

`main.sh` は、リポジトリ内に3つの Git hook を設定します。

- `post-merge`: 通常の `git pull` または merge 後に実行。
- `post-rewrite`: `git pull --rebase` などの後に実行。
- `post-checkout`: branch checkout 後に実行。

hook は `scripts/apply_updates.sh` を呼び、chezmoi ファイル、AI agent ファイル、
hook 自体を同期します。nix-darwin / Home Manager の switch、Homebrew の削除、
mise tool の導入は実行しません。

Agent 同期でも、不足した Hermes MCP 依存パッケージを自動導入しなくなりました。
必要な場合は `zsh dotfiles/.agent/sync.sh --install-deps` を明示して実行します。パッケージのダウンロードを伴う場合があります。


手動で入れ直す場合は、次を実行します。

```sh
zsh scripts/setup_git_hooks.sh
```

## リポジトリは毎日定期 pull される

`full` profile は、Macで `features.macos` が `true` の場合に、nix-darwinのlaunchd agentとして
`dotfiles-auto-update` を宣言します。Linuxでは、この値にかかわらずHome Managerのsystemd user timerを使います。
毎日 06:00 に `${HOME}/src/dotfiles` で `git pull --ff-only` を実行し、ログは
`/tmp/dotfiles-git-pull.log` に書きます。

Macの機能がONの場合、Nix適用時に旧管理用cronブロックも削除します。
OFFにすると、管理対象のlaunchd agentは次のNix切り替えで削除されますが、旧cronの整理は行いません。

この定期 pull にも Git hook と同じ境界があります。flake が変わっても、
それだけで新しい Nix generation へ切り替わることはありません。

## 変更を共有する前に検証する

```sh
# ローカルの全体テスト
zsh tests/run.sh

# 同じ mise task
mise run dotfiles-test

# 主な管理境界ごとの focused test
zsh tests/test_chezmoi_source_state.sh
zsh tests/test_chezmoi_rendered_home.sh
zsh tests/test_nix_migration.sh
zsh tests/test_agent_sync.sh
```

test runner は shell 構文、補助スクリプト、生成済み chezmoi source の drift、
一時 HOME への render を確認します。ローカルに chezmoi がなければ、render の
integration test だけを skip します。GitHub Actions では chezmoi を導入し、
macOS と Ubuntu の両方で実行します。

## パッケージ管理領域を安全に整理する

`--apply` を付けない限り、cleanup は dry-run です。

```sh
mise run package-cleanup
mise run package-cleanup -- --apply
mise run package-cleanup -- --include-mise
mise run package-cleanup -- --include-mise --apply
```

この task は、古い Nix generation と cache を削除できます。generation を
削除すると rollback 履歴が減ります。`--include-mise` は、未使用の mise tool
version と古い mise cache も対象にします。適用前に表示された対象を確認して
ください。

ディスクが逼迫したときは `storage-cleanup`（alias `cleanup`）を使います。上の
cleanup を `--include-mise` 付きで実行しますが、Nix generation は 14 日分だけ
残します（`package-cleanup` は 30 日分）。そのうえで、必要になれば再取得される
cache も削除します。対象は npm、bun、Go module、Hugging Face の hub・xet・datasets
cache（token は残します）、gcloud のログ、Chrome cache です。symlink になっている
cache ディレクトリは飛ばします。macOS では最後に Time Machine のローカル
スナップショットを間引きます。スナップショットが残っていると、削除したデータの
領域が解放されないためです。これでローカルの復元ポイントは消えますが、Time
Machine ディスク上のバックアップは残ります。

```sh
mise run cleanup                          # dry-run。cache ディレクトリのサイズを表示
mise run cleanup -- --apply
mise run cleanup -- --apply --with-sudo   # 古い Nix system generation も削除
```

`docker system prune --all --force` は、daemon 上の未使用 image、停止中の
container、network、build cache をすべて削除します。共有の Linux host では他の
ユーザーの分も対象です。volume は残します。Hugging Face cache を消すと、次に
使うときにモデルを再ダウンロードします。`--with-sudo` は
`sudo nix-collect-garbage --delete-older-than 14d` を実行し、すべての profile で
14 日より古い rollback 先を削除します（`--older-than` で両方の期限を変更でき
ます）。端末のバックアップ、agent の会話ログ、書類は対象にしません。
