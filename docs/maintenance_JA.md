# 日常のメンテナンス

[<img src="assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../README_JA.md) / [文書一覧](README_JA.md) · [English](maintenance.md)

[更新](#既存-clone-を更新する) · [タスク一覧](#目的に合う最小の更新-task-を選ぶ) · [Git フック](#git-pull-hook-が行う範囲を把握する) · [検証](#変更を共有する前に検証する) · [整理](#パッケージ管理領域を安全に整理する)

最初にリポジトリを更新し、変更された設定層だけを適用します。Git pull hook は
軽量な管理ファイルを同期しますが、Nix や mise の明示的な更新は代行しません。

## 既存 clone を更新する

別の PC で mise・Homebrew・Nix に追加した tool をこの PC にも入れて最新にするときは、
次の 1 コマンドで済みます。

```sh
mise run update                       # CLI のみ
mise run update -- --with-gui-apps    # GUI アプリと Homebrew cask も含める
```

`mise run update` は、引数と現在のブランチの追跡先を確認してから
`git pull --ff-only` を実行します。次に `scripts/apply_updates.sh` で chezmoi、
エージェント設定、Git フックを適用し、`scripts/update_managed_versions.sh` に
元の引数を渡します。`--only` が対象を絞るのは最後のパッケージ更新だけです。

`flake.lock` の再生成には、ステージ済みの変更がない通常ファイルが必要です。
ファイルがない場合やシンボリックリンクの場合は、取得前に停止します。
ステージしていない変更があると、更新処理は一時ファイルに退避してから
`flake.lock` を HEAD に戻します。退避先は実行ログで確認してください。
取得に失敗し、途中で `flake.lock` に別の変更がなければ、退避内容を自動で戻します。
取得後の適用に失敗した場合は、表示された退避先と現在のファイルを比較してください。
`--only mise` と `--only hermes` は退避や書き戻しを行いません。ローカルの変更と
競合する場合は Git が取得を中止します。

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

スクリプトは旧版の実行ファイルの署名を確認し、表示されたパスに退避してから
Homebrew でインストールします。失敗した場合に旧版を元に戻す条件は、
`bin/agy` が空いていることです。復旧後は `mise run package-update -- --with-gui-apps`
を再実行できます。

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

`full` プロファイルでは、Mac で `features.macos` が `true` の場合に
`dotfiles-auto-update` を nix-darwin の launchd エージェントとして登録します。
Linux ではこの値にかかわらず Home Manager の systemd ユーザータイマーを使います。
実行時刻は毎日 06:00 です。`${HOME}/src/dotfiles` で `git pull --ff-only` を実行し、
`/tmp/dotfiles-git-pull.log` に記録します。

Macの機能がONの場合、Nix適用時に旧管理用cronブロックも削除します。
OFFにすると、管理対象のlaunchd agentは次のNix切り替えで削除されますが、旧cronの整理は行いません。

この定期 pull にも Git hook と同じ境界があります。flake が変わっても、
それだけで新しい Nix generation へ切り替わることはありません。

## 変更を共有する前に検証する

リポジトリのルートで `zsh tests/run.sh --syntax-only` を実行すると、Bash と
zsh の構文を確認できます。検査項目の一覧は `zsh tests/run.sh --list` で確認します。

全体テストは、[依存関係と隔離条件](../tests/README_JA.md)を確認し、
使い捨ての環境で `zsh tests/run.sh` または `mise run dotfiles-test` を実行します。
GitHub Actions は macOS と Ubuntu で chezmoi を導入し、実際に一時ホームへ展開します。

## パッケージ管理領域を安全に整理する

`--apply` を付けない限り、cleanup は dry-run です。

```sh
mise run package-cleanup
mise run package-cleanup -- --apply
mise run package-cleanup -- --include-mise
mise run package-cleanup -- --include-mise --apply
```

古い Nix 世代とキャッシュを削除すると、以前の設定に戻せる範囲が狭くなります。
`--include-mise` を指定すると、未使用のツールのバージョンと古い mise キャッシュも
削除対象です。適用前に、表示された対象を確認してください。

### Docker と Time Machine の削除を個別に指定する

`mise run cleanup` は `storage-cleanup` の別名です。`--apply` だけでは Docker と
Time Machine に触れません。以前の一括削除を行うには、次の両方のオプションが必要です。

| 追加オプション | `--apply` を付けた場合の影響 |
|---|---|
| `--prune-docker` | `docker system prune --all --force` で接続先全体の停止中のコンテナ、未使用のイメージとネットワーク、ビルドキャッシュを削除します。ボリュームは残りますが、コンテナ内だけに保存した変更は失われます。 |
| `--thin-local-snapshots` | macOS で `tmutil thinlocalsnapshots / 999999999999 4` を実行します。ローカルの復元点がすべて消える場合があります。 |

先に削除予定を確認してください。以下のコマンドでは削除しません。

```sh
mise run cleanup
mise run cleanup -- --prune-docker
mise run cleanup -- --thin-local-snapshots
```

削除を実行するには、対象を確認したコマンドに `--apply` を追加します。共有の Docker
デーモンでは他のユーザーの資産も対象です。復元点の削除前に、外部バックアップから
必要なデータを復元できることを確認してください。

各オプションを指定した場合も、通常の整理は実行されます。対象は
`package-cleanup --include-mise` に加え、npm、bun、Go、Hugging Face、Chrome の
キャッシュと gcloud のログです。Hugging Face のトークンは残り、次の利用時に
モデルを再取得します。直接削除するディレクトリは、ホームから対象までの途中に
シンボリックリンクがあればスキップします。

Nix の世代を残す期間は `cleanup` が既定で14日、`package-cleanup` が30日です。
`--with-sudo` を加えるとシステムを含む全プロファイルの古い世代も削除します。
`--older-than 30d` のように期間を指定できます。この期間は Docker や Time Machine
には適用されません。
