# 秘密情報と安全な操作

[<img src="assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../README_JA.md) / [文書一覧](README_JA.md) · [English](secrets-and-safety.md)

[秘密情報](#ローカルの-shell-secret) · [エージェント](#agent-sync-はローカルの環境ファイルを生成する) · [プレビュー](#適用前に変更内容を確認する) · [復旧](#復旧手段を減らす操作を把握する) · [認証](#認証変更は排他的な操作として扱う)

実際の認証情報は、ignore 済みのローカルファイルか OS の credential store だけに
保存します。リポジトリ内の template は変数名を示すためのもので、利用可能な
secret value を入れてはいけません。

## ローカルの shell secret

管理対象のローカルファイルは `~/.config/shell/secrets.env` です。初回 setup では、
ファイルが存在しない場合に限り、chezmoi が
`config/shell/secrets.env.example` から生成します。そのマシンで必要な値だけを
入力し、shell を再起動してください。Bash 専用の `scripts/setup_shell.sh` は、この
file を意図的に変更しません。

主な変数名は次のとおりです。

```sh
export SLACK_WEBHOOK_URL=""
export OPENAI_API_KEY=""
export ANTHROPIC_API_KEY=""
export GEMINI_API_KEY=""
export GITHUB_TOKEN=""
export OPENCODE_API_KEY=""
export DEVIN_API_KEY=""
```

実際の認証情報を `config/`、`home/`、文書、test fixture、session log に入れないで
ください。対象には次のような情報が含まれます。

- 実際の webhook URL
- token または password
- private key
- export 済み credential

差分を共有する前に、tracked file と untracked file の両方を確認します。

## Agent sync はローカルの環境ファイルを生成する

`dotfiles/.agent/sync.sh` はローカルの secrets file を読み、次の agent 用 env file を
mode 600 で更新します。

- `~/.gemini/antigravity-cli/.env`: `DEVIN_API_KEY`
- `~/.hermes/.env`: `DEVIN_API_KEY`、`OPENCODE_API_KEY`、OpenCode の値から作る
  `OPENCODE_GO_API_KEY`
- `~/.openclaw/.env`: `DEVIN_API_KEY` と `OPENCODE_API_KEY`

sync が更新するのは ignore 対象のローカルファイルであり、値を外部サービスへ
送信する処理ではありません。ただし認証情報の複製ではあるため、外部共有する
backup、diagnostic、support bundle には含めないでください。

## Shell 起動設定の管理場所

起動時の役割、固定の設定パス、`XDG_CONFIG_HOME` を変更した場合の
Fish・csh・tcsh の挙動は[設定の管理境界](configuration-ownership_JA.md#shell-の役割と起動境界)で
確認してください。Bash 専用の `scripts/setup_shell.sh` では、`secrets.env` は
展開対象外です。秘密情報を読み込むのは管理対象の Bash と zsh に限り、
他のシェルの設定や生成ファイルには値を複製しないでください。

## 適用前に変更内容を確認する

状態を書き換えない mode がある場合は、先に利用します。

```sh
bash scripts/setup_shell.sh --dry-run

zsh scripts/chezmoi_apply.sh --dry-run
zsh scripts/chezmoi_apply.sh --verify
zsh scripts/nix_install.sh --cli-only --dry-run
zsh scripts/migrate_brew_to_nix.sh
zsh scripts/remove_homebrew.sh --dry-run
mise run package-cleanup
```

対応する apply operation を実行する前に、解決済みの対象と選択 profile を確認して
ください。

## 復旧手段を減らす操作を把握する

- Homebrew の削除では package manager が消えます。Nix に未登録の package が
  ないか確認が必要です。script は宣言済み fallback が残っていれば拒否しますが、
  untracked なローカル利用までは判定できません。
- package cleanup は古い Nix generation を削除できるため、rollback 履歴が
  減ります。
- `mise run cleanup -- --apply` に `--prune-docker` を加えると、接続先全体の停止中の
  コンテナも削除します。`--thin-local-snapshots` を加えると、Time Machine のローカル
  復元点をすべて失う場合があります。[適用前に削除対象を確認してください](maintenance_JA.md#docker-と-time-machine-の削除を個別に指定する)。
- chezmoi の適用は、管理対象 home file の drift を上書きできます。先に差分を
  確認し、意図したローカル変更は canonical source へ戻します。
- Nix switch は、現在の system または Home Manager generation を切り替えます。
  意味のある設定変更後は、先に `--dry-run` でビルドしてください。

nix-darwin の初回適用では、既存の `/etc/pam.d/sudo_local` を
`/etc/pam.d/sudo_local.before-nix-darwin` に保存します。sudo Touch ID の挙動を
確認するまで、この backup を残してください。

## 認証変更は排他的な操作として扱う

Claude Code の資格情報はprofileごとの `CLAUDE_CONFIG_DIR` に分離します。
`claude-account auth-login PROFILE` の前に終了するのは、そのprofileのsessionだけです。
同じディレクトリを使って通常の `claude auth login` を直接実行するとロックを迂回するため、
認証変更にはwrapperを使ってください。会話ファイルは共有するので、別組織でresumeする前に
送信先とデータの扱いを確認します。手順は[AI エージェント設定](ai-agents_JA.md)を参照してください。
