# 設定の管理境界

[<img src="assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../README_JA.md) / [文書一覧](README_JA.md) · [English](configuration-ownership.md)

設定の変更はリポジトリ内の原本に反映してください。`$HOME` に展開したファイルだけを編集すると、次回の適用で上書きされる場合があります。

[編集先の一覧](#管理対象と適用経路) · [ルートのファイル](#リポジトリ直下のファイル) · [シェルの起動](#shell-の役割と起動境界) · [検証範囲](#クロスプラットフォーム検証の境界)

## 管理対象と適用経路

| 変更したいもの | 設定の原本と適用方法 |
| --- | --- |
| シェルの設定値 | [共通の TOML](../home/.chezmoidata.toml) を chezmoi と Nix で共有 |
| Bash・zsh | [環境変数とエイリアス](../home/.chezmoitemplates/dotfiles-shell-common.sh)を chezmoi で展開 |
| シェルの起動設定 | [起動ファイル](../config/shell/)と[共通テンプレート](../home/.chezmoitemplates/)、[各シェルの設定](../home/private_dot_config/)を chezmoi で展開 |
| セッションとシェルの表示 | [Home Manager](../config/nix/home-manager/) または nix-darwin で適用 |
| ホームファイル | [`home/`](../home/README_JA.md) を chezmoi で展開 |
| シェルのみの導入 | [`setup_shell.sh`](../scripts/setup_shell.sh) を Bash で実行 |
| AI エージェント | [規約、設定、フック、スキル](../dotfiles/.agent/README_JA.md)を [`sync.sh`](../dotfiles/.agent/sync.sh) で同期 |
| その他の共有ファイル | [`dotfiles/`](../dotfiles/README_JA.md) からツール別に配置 |
| ツールの版とタスク | [mise の設定](../config/mise/config.toml)で指定 |
| Nix にない Mac 用パッケージ | [生成された一覧](../config/nix/homebrew-fallback.nix)を nix-darwin や Homebrew で使用 |
| Mac App Store | [アプリ一覧](../config/nix/mas-apps.nix)を[導入スクリプト](../scripts/install_mas_apps.sh)で使用 |

シェルの設定値の原本は [`home/.chezmoidata.toml`](../home/.chezmoidata.toml) です。[Bash と zsh の共通テンプレート](../home/.chezmoitemplates/dotfiles-shell-common.sh)と [Home Manager のセッション設定](../config/nix/home-manager/session.nix)は同じファイルを参照します。

## リポジトリ直下のファイル

次の設定はツールが決められたパスから読み込みます。ユーザー共通の設定に移すと、別のプロジェクトにも影響が及ぶため、リポジトリに置いています。

| パス | 役割 |
| --- | --- |
| [`.devin/mcp_config.json`](../.devin/mcp_config.json) | [Devin](https://docs.devin.ai/cli/reference/configuration/global-vs-local) が Claude の設定を取り込まない場合でも、Gemini Notebook に接続できます。 |
| [`.agents/mcp_config.json`](../.agents/mcp_config.json) | [Antigravity](https://antigravity.google/docs/mcp/?tab=cli) がワークスペース用の Model Context Protocol（MCP）サーバーを読み込む場所です。 |
| [`.mcp.json`](../.mcp.json) | [Claude Code](https://code.claude.com/docs/en/mcp) がプロジェクト用の MCP サーバーを読み込みます。 |
| [`.cursorignore`](../.cursorignore) | [共通の除外設定](../dotfiles/.agent/apps/cursor/.cursorignore)を参照するシンボリックリンクです。 |
| [`.chezmoiroot`](../.chezmoiroot) | [chezmoi](https://www.chezmoi.io/reference/special-files/chezmoiroot/) の展開元に [`home/`](../home/README_JA.md) を指定します。 |
| [`.waza.yaml`](../.waza.yaml) | [Waza](https://microsoft.github.io/waza/reference/waza-yaml/) が親ディレクトリをたどって評価対象の場所と既定値を読み込みます。 |

3つの MCP 設定はクライアントごとに書式が異なり、どれも `gemini-notebook stdio` を起動します。認証と動作確認の手順は [Gemini Notebook の設定](ai-agents_JA.md#このプロジェクトで-gemini-notebook-を使う)を参照してください。

## Shell の役割と起動境界

対話 shell の役割は、意図的に限定しています。

- ローカルの対話作業は zsh を使います。
- server の対話 session は Bash を使います。
- 新しく portable script を追加するときは Bash で実装し、Bash に対応する
  shebang を付けます。既存 script は宣言済みの shebang と shell 固有の挙動を
  保ちます。これは全 script を Bash へ移行する方針でも、shell 間の完全な
  同等性を保証する方針でもありません。

### shell の canonical data

shell integration の値は `home/.chezmoidata.toml` を編集します。`EDITOR` と4つの
XDG default が対象です。名前付きの PATH 候補、safe alias、shell ごとの mise policy
もここで管理します。PATH 候補は `home_local_bin`、
`darwin_arm64_homebrew_bin`、`darwin_x86_64_homebrew_bin` のような named scalar
であり、配列の index に意味を持たせません。Darwin では Apple Silicon の
`/opt/homebrew` と Intel の `/usr/local` を別の候補として扱います。

3つの native shell template は共通の
`home/.chezmoitemplates/shell-data-validate` で schema を検証します。不正または
安全でない値は render 時に失敗させます。旧 schema 用の key、alias、silent
fallback は追加しません。

`config/nix/home-manager/session.nix` は `builtins.fromTOML` で同じ TOML を読みます。
default 値を変えるときは TOML だけを変更し、Nix module に値をコピーしないでください。

### Mac用の追加機能をOFFにする

`home/.chezmoidata.toml` の次の値を `false` にします。初期値は `true` です。

```toml
[features]
macos = false
```

OFFでは、Mac用Homebrew PATH・`intel`/`arm` alias・ZshのHomebrew補完に加え、
Dock・Touch IDなどの追加OS設定、NixのGUIパッケージとアプリコピー、Homebrew・
Rosetta・Mac App Storeの導入、管理対象のHomebrew更新を停止します。
Macの `full`・`--with-gui-apps` 指定よりもOFFを優先しますが、プロファイル名や
Darwinの実行経路は変更しません。Nix基盤、CLIパッケージ（OS固有のCLIツールを含む）、
共通環境変数、mise、ビルドに必要なmacOS SDKの処理は維持します。
LinuxのGUI指定には影響しません。

変更後はchezmoiでシェル設定を再生成し、Zsh補完にはNixの再適用も行ってください。
Nixは `config/nix/features.nix` で同じ値を読みます。
値の欠落、文字列の `"false"`、未定義の項目はエラーにします。
すでに起動しているシェルのaliasや、継承したPATHは削除しません。

OFFは過去の状態への復元ではありません。既存アプリのアンインストールや、
Dock・DNSなどに以前設定した値の推測による復元は行いません。
Nix管理のファイルやlaunchd定義は、次の世代への切り替え時に通常の管理処理で
更新・削除されます。既存の非管理cronや、手動の `brew` コマンドは対象外です。
導入前のスクリプトは、追加依存のないreaderで、引用符なしの `[features]` と
`macos = true` / `macos = false` を読みます。TOML全体を解析するNixとは異なり、
この節だけを検証し、引用符付きの項目名やinline tableには対応しません。
環境変数による上書きはありません。

### Shell ごとの挙動

`home/.chezmoitemplates/dotfiles-shell-common.sh` は、非 secret の共通環境変数、
PATH、safe alias、Bash/Zsh 固有の `DOTFILES_REPO_ROOT`、Bash/Zsh の interactive
mise activation を一度だけ担当します。Zsh の prompt、completion、option、
oh-my-zsh、SSH補完の `_ssh` は `config/nix/home-manager/zsh.nix` が担当します。この module
に共通環境や mise activation を重複して書きません。
共通fileを読み直しても、Zsh側のSSH補完は上書きしません。

Fish 用の `~/.config/fish/conf.d/zz-dotfiles.fish` は任意で利用できます。
対象は機密情報を含まない共通の環境変数、PATH、対話時に使えるエイリアスです。
公式の `mise activate fish` フックは対話セッションでのみ有効になり、
生成や読み込みに失敗するとエラーを返します。

csh/tcsh には `~/.config/shell/dotfiles-shell-common.csh` の standalone adapter が
あります。限定した非 secret の環境変数、PATH、prompt 内の safe alias だけを提供し、
activation は行いません。起動時に既存のmise shimディレクトリをPATHへ追加するため、
shimが用意されたツールは通常のコマンド名で実行できます。
shim経由のツールには `mise.toml` の環境変数も渡ります。ただし、csh/tcsh自身の
環境変数をディレクトリ移動に応じて自動変更する機能やprompt hookは提供しません。
shimを通らないコマンドにも環境を渡す場合は `mise exec`・`mise run` を使います。
shimの配置先は、空でない `MISE_DATA_DIR`、空でない `XDG_DATA_HOME`、`HOME` の
優先順で1つ選びます。その配置先にshimディレクトリがなくても、下位の配置先を
探し直すことはありません。
どちらの optional adapter も `DOTFILES_REPO_ROOT` を提供せず、`secrets.env` を読みません。

Bash、zsh、Fish、csh、tcsh は `MISE_GLOBAL_CONFIG_FILE` に値があれば保持します。
未設定または空の場合に限り、`$HOME/.config/mise/config.toml` を読み取れることを
確認してからそのパスを指定します。`XDG_CONFIG_HOME` を変更した場合も、
リポジトリで管理する mise のツールとタスクを利用できる仕組みです。

### 固定 managed path と custom XDG

managed shell file は `$HOME/.config` 配下に固定します。

- `~/.config/shell/dotfiles-shell-common.sh`
- `~/.config/shell/dotfiles-shell-common.csh`
- `~/.config/fish/conf.d/zz-dotfiles.fish`
- `~/.config/mise/config.toml`

`XDG_CONFIG_HOME` は application の設定 default または override であり、managed
file の配置先を変えません。Bash と Zsh の起動 wrapper は、常に固定 path の common
file を探します。custom `XDG_CONFIG_HOME` が有効な場合、shell bootstrap は
`$XDG_CONFIG_HOME/fish/conf.d/zz-dotfiles-canonical.fish` に derived Fish loader
も生成します。この loader は `$HOME/.config` 配下の canonical Fish adapter を
source するもので、chezmoi の別の source file ではありません。custom XDG path を
変えたときは bootstrap を再実行してください。

csh/tcshの自動読み込みには、次節の `scripts/setup_shell.sh` を実行します。
chezmoiによるファイル展開だけでは、起動ファイルへの登録は行いません。
bootstrapは `.cshrc` と、すでに存在する `.tcshrc` に管理用の読み込み部分を追加します。
`.cshrc` がなければ作成しますが、`.tcshrc` は新規作成しません。
これは、tcshが既存の `.cshrc` を読まなくなることを防ぐためです。

既存の本文とファイルモードは保持し、末尾に改行がなければ区切りの改行を加えます。
このアダプタを読む古い手動の `source` 行がある場合は、bootstrap前にその行を取り除いてください。
bootstrapはユーザー本文を保持し、その行を検出・移行・削除しません。
初回の登録後に追記したユーザー設定も保持します。
管理ブロック経由なら、`.tcshrc` が `.cshrc` を読む構成でも共通設定を1プロセスにつき1回だけ
読み込みます。判定に使う `df_csh_loaded` は予約変数なので、ユーザーの起動設定には使わないでください。
設定を再生成した後は、新しいシェルを起動してください。

## Bash 専用の shell bootstrap

シェル設定だけを導入する場合は、Bash 3.2 以降で `scripts/setup_shell.sh`
を実行してください。Nix プロファイルの導入は不要です。

```sh
bash scripts/setup_shell.sh --dry-run
bash scripts/setup_shell.sh
bash scripts/setup_shell.sh --verify
```

必要なのは Bash、chezmoi、標準 Unix utility です。package、Nix、Homebrew、mise、
別の shell を install せず、login shell を変更したり `chsh` を実行したりしません。
`.profile`、`~/.config/fish/config.fish`、`secrets.env`、
対象外の application file も変更しません。

chezmoiで展開する対象は、次の6つに固定しています。

- [Bash の起動](../home/dot_bashrc.tmpl) → `~/.bashrc`
- [Bash のログイン](../home/dot_bash_profile.tmpl) → `~/.bash_profile`
- [Bash と zsh の共通設定](../home/private_dot_config/shell/dotfiles-shell-common.sh.tmpl) → `~/.config/shell/dotfiles-shell-common.sh`
- [csh と tcsh の共通設定](../home/private_dot_config/shell/dotfiles-shell-common.csh.tmpl) → `~/.config/shell/dotfiles-shell-common.csh`
- [Fish の設定](../home/private_dot_config/fish/conf.d/zz-dotfiles.fish.tmpl) → `~/.config/fish/conf.d/zz-dotfiles.fish`
- [mise の設定](../home/private_dot_config/mise/private_config.toml.tmpl) → `~/.config/mise/config.toml`

custom `XDG_CONFIG_HOME` を使う場合は、前述の Fish loader が derived file として
追加されます。これは custom path 専用の生成物であり、managed source target の数には
含めません。
前述のcsh/tcsh起動部分も、6つの展開対象とは別に登録します。

書き込み前に各ファイルを検査します。既存の通常ファイルが展開内容と異なる場合は、
差分を確認した上で `--force` を指定してください。`--dry-run` は変更予定を表示し、
`--verify` は展開済みのファイル、csh/tcsh の起動設定、Fish の読み込み設定を確認します。

スクリプトが直接書き込むのは、カスタム `XDG_CONFIG_HOME` に置く Fish の
読み込みファイルと、csh/tcsh の起動ファイルです。別名のファイルに変更が及んだり、
名前付きパイプで処理が止まったりするのを防ぐため、シンボリックリンク、ハードリンク、
ディレクトリ、名前付きパイプなどは `--force` でも拒否します。csh/tcsh の管理用マーカーが
壊れている場合や重複している場合も、適用前に停止します。
オプションの一覧は `bash scripts/setup_shell.sh --help` で確認してください。

## クロスプラットフォーム検証の境界

shell check は、optional runtime がない場合と、存在する runtime が失敗した場合を
区別します。Fish は required check が成功すれば `PASS`、binary があるのに check
または activation が失敗すれば `FAIL`、binary がない場合だけ not-applicable の
`SKIP` です。csh/tcsh は runtime の identity を記録し、同じ binary を2つの名前で
呼んでいるだけの場合は、genuine csh の別検証を示す `PASS` としません。

CI は実 Fish/csh/tcsh runtime と、Intel macOS、Debian、Fedora の shell-only cell を
検証できる構成にします。CI の結果は、その実行で使った runner と commit に対する
証跡です。この文書は全 distribution、kernel、shell implementation の成功を保証
しません。WSL kernel、BSD host、実 RHEL host は未検証の境界です。対象が検証済み
cell の外にある場合は、その host で focused check を実行してから利用してください。

## パッケージと宣言的なシェル設定は Nix が管理する

macOS は nix-darwin と Home Manager、Linux は standalone Home Manager を使い、同じ
package list を共有します。zsh と Neovim は `config/nix/home-manager/`、macOS
defaults と定期更新 agent は `config/nix/darwin/` で宣言します。

macOS defaults には keyboard repeat、sudo Touch ID、スクリーンショット保存先
`${HOME}/SS` が含まれます。この個人設定を別の Mac へ適用する前に、
`config/nix/darwin/defaults.nix` を確認してください。

`flake.nix`、`flake.lock`、`config/nix/` を変更した場合は、この層を適用します。

```sh
zsh scripts/nix_install.sh --cli-only --dry-run
zsh scripts/nix_install.sh --cli-only
```

GUI package も対象にする host では `--with-gui-apps` を使います。

## ホームへ展開するファイルは chezmoi が管理する

リポジトリルートの `.chezmoiroot` は `home/` を指します。`dot_*` と
`private_dot_config/` 配下の file は、対応する `$HOME` 配下へ render されます。

`config/shell/` と `home/.chezmoitemplates/bash*` の小さな wrapper は同期を保ちます。
Bash/Zsh 共通実装を管理する場所は
`home/.chezmoitemplates/dotfiles-shell-common.sh` だけです。削除した大きな mirror を
2つ目の編集先として扱いません。

通常の chezmoi 経路では、適用前に preview と verify を実行します。

```sh
zsh scripts/chezmoi_apply.sh --dry-run
zsh scripts/chezmoi_apply.sh --mark-default
zsh scripts/chezmoi_apply.sh --verify
```

`--mark-default` は `~/.config/dotfiles/manager` に `chezmoi` を記録し、選択した
profile を `~/.config/dotfiles/profile` に保存します。Bash 専用 bootstrap はこの
marker を書きません。

## Tool version と task alias は mise が管理する

`config/mise/config.toml` に mise 管理の tool と repo task alias を宣言しています。
更新するときは、目的に合う最小の task を選びます。`node@22` のように major release
line 自体を変える場合は、一括更新ではなく設定変更が必要です。

shell integration policy は `home/.chezmoidata.toml` に分けて宣言します。Fish は
`interactive-only`、csh/tcsh は `unsupported-activation` です。csh/tcsh adapter の
shim 優先順位は `MISE_DATA_DIR`、`XDG_DATA_HOME`、`HOME` の順で、Fish は公式
activation hook に委譲します。この policy は shell integration 用のデータであり、
csh/tcsh の activation を追加したり、`config/mise/config.toml` の tool version と
task alias を置き換えたりするものではありません。

## Homebrew と MAS は限定的な fallback として使う

パッケージの優先順位は `Nix > Homebrew > MAS` です。Homebrew は、まだ Nix へ移せない
entry だけに使います。Mac App Store アプリは、1件の取得失敗で Nix activation 全体が
失敗しないよう、別の script で導入します。

fallback の一覧変更や Homebrew の削除前に、[パッケージ管理と移行](package-management_JA.md)
を確認してください。

## 共有 agent ファイルには別の同期手順がある

共通規約の canonical source は `dotfiles/.agent/AGENTS.md` です。委譲と作業記録の
詳細は `agent-delegation` と `agent-work-log` を条件付きで参照します。アプリ別設定、
hook、skill、eval も同じ tree で管理します。別ファイルの
[リポジトリ直下の AGENTS.md](../AGENTS.md) には dotfiles 固有の規約を置き、agent home には配布しません。

```sh
zsh dotfiles/.agent/sync.sh
zsh tests/test_agent_sync.sh
```

sync test は canonical prompt 全体を managed link 経由で検証します。shell policy の
詳細はこの管理境界に集約し、shared prompt には役割の短いメモだけを置きます。

対応範囲と検証方法は[AI エージェント設定](ai-agents_JA.md)を参照してください。
