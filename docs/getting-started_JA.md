# 導入ガイド

[<img src="assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../README_JA.md) / [文書一覧](README_JA.md) · [English](getting-started.md)

| 目的 | 手順 |
| --- | --- |
| 今の環境を使う | [設定だけを反映](#設定だけを反映する) · [シェルだけを導入](#bash-専用-shell-の導入) |
| 新しい端末を用意する | [前提条件](#前提を導入する) · [プロファイルの選択](#nix-全体の-profile-を選ぶ) |
| 導入後に確認する | [動作確認](#導入結果を確認する) · [設定の管理場所](#次に管理境界を確認する) |

Nix と Home Manager を含む環境全体には `main.sh` を使います。
Bash と chezmoi が導入済みなら、`bash scripts/setup_shell.sh` でシェル設定だけを適用できます。
この場合、Nix、Homebrew、mise、別のシェルやパッケージの導入とログインシェルの変更は行いません。

## 設定だけを反映する

既存環境では `--only` で反映対象を選べます。repository 直下で実行してください。

```sh
zsh main.sh --only config --dry-run
zsh main.sh --only config
zsh main.sh --only agent --dry-run
zsh main.sh --only agent
zsh main.sh --only config,agent
```

- `config`: chezmoi が管理する `home/` の設定を反映し、manager と profile の記録を更新します。Nix / Home Manager が管理する設定は対象外です。
- `agent`: Agent の設定、共通指示、skills、hooks、plugins、pets、補助コマンドを配置します。既存の `shell/secrets.env` に対応する値がある場合は、Agent 用 `.env` も生成・置換します。
- `config,agent`: 通常設定、Agent 設定の順で反映します。途中で失敗した場合、適用済みの変更は自動では戻しません。

この経路では sudo、アプリ・依存パッケージの導入、Git hook の導入を実行しません。
`config` には導入済みの chezmoi が必要です。見つからなければ自動取得せず停止します。
`--profile cli|full` は従来どおり選択でき、省略時は macOS が `full`、Linux が `cli` です。
保存済み profile を自動選択する指定ではありません。

`--dry-run` は `--only` と併用します。適用予定を表示し、設定・リンク・権限・manager/profile の記録を変更しません。
Agent の秘密値は表示しませんが、通常設定の preview には設定内容が含まれるため、出力の共有には注意してください。
実際の適用は既存ファイルやリンクを置き換える場合があります。Agent の同期は設定項目単位の部分編集ではありません。
反映後の再読み込みや再起動は自動では行いません。

`--only` を付けない全体セットアップは従来の導入処理を維持します。
`--skip-mas-apps` は全体セットアップ用なので `--only` とは併用できません。

## 前提を導入する

不足している tool は、OS の package manager または各 tool の公式文書から導入します。
リポジトリでは、確認していない download-and-execute pipeline を貼り付けるよう求めません。

- Git: [Pro Git の Git 導入手順](https://git-scm.com/book/en/v2/Getting-Started-Installing-Git)
- Bash: [GNU Bash Reference Manual](https://www.gnu.org/software/bash/manual/)
- chezmoi: [公式の導入手順](https://www.chezmoi.io/install/)
- full 経路で使う Nix: [公式の Nix download page](https://nixos.org/download/)
- tool version 管理に使う mise: [公式の mise 導入手順](https://mise.jdx.dev/installing-mise.html)

### Nix 全体導入の前提

- `aarch64` または `x86_64` の macOS / Linux。
- 初回コマンドの前に Git と zsh が使えること。
- 初回 clone と package 取得に必要な network 接続。
- macOS で通常の Nix を導入するための管理者権限。Linux では、Nix が `PATH` から
  利用できる必要があります。なければ先に導入するか、後述の nix-portable を使います。
- `full` profile で `config/nix/mas-apps.nix` の app を入れる場合は、サインイン済みの
  Mac App Store account。

### Bash 専用導入の前提

- Bash 3.2 以降。古い macOS にある system Bash も、意図した構文範囲に含まれます。
- 実行可能な chezmoi。
- この repository を取得する Git と、`mkdir`、`mktemp`、`cmp`、`chmod` などの標準
  Unix utility。

Bash 専用 command は6つの allowlist target を render します。そのために Nix、zsh、
mise、Fish、csh、tcsh は必要ありません。導入後の adapter を使う場合だけ、
Fish/csh/tcsh runtime が任意で必要になります。

この repository は個人環境用です。すでに別の方法で管理している host へ適用する前に、
[設定の管理境界](configuration-ownership_JA.md)を確認してください。

## Bash 専用 shell の導入

repository を clone し、command の interface を確認してから、6つの target を preview
して適用します。

```sh
git clone https://github.com/iamtatsuki05/dotfiles.git
cd dotfiles
bash --version
chezmoi --version
bash scripts/setup_shell.sh --help
bash scripts/setup_shell.sh --dry-run
bash scripts/setup_shell.sh
bash scripts/setup_shell.sh --verify
```

シェルの共通設定の保存先は `$HOME/.config` 配下です。`XDG_CONFIG_HOME` が
別の場所を指す場合は、Fish が共通設定を読み込めるよう、その場所にも
読み込み用のファイルを生成します。

`.profile` は変更しません。csh/tcsh の起動設定は `.cshrc` と既存の `.tcshrc`
に追記します。ファイルがないときに新規作成するのは `.cshrc` だけです。
`~/.config/shell/dotfiles-shell-common.csh` を読む古い手動の `source` 行がある場合は、
bootstrap前にその行を取り除いてください。bootstrapはユーザー本文を保持し、
その行を検出・移行・削除しません。詳しくは
[Shell の役割と起動境界](configuration-ownership_JA.md#shell-の役割と起動境界)を参照してください。

bootstrap は書き込み前に既存 target と render 結果を比較し、内容が異なる target を
拒否します。同一内容なら再利用できます。異なる target を置き換える明示的な option
は `--force` です。flags の正確な一覧は、実行する script の `--help` を確認してください。

## Nix 全体の profile を選ぶ

新しい端末に Nix と Home Manager も導入する場合は、前提条件を確認してから
`main.sh` を実行してください。macOS では必要に応じて Nix も導入します。
Linux では Nix の事前インストールが必要です。

`main.sh` は選択したプロファイルで Nix と chezmoi を適用し、リポジトリの Git フックを
設定します。Mac App Store のアプリの導入は任意です。

`main.sh` は OS に応じて既定の profile を選びます。

- `full` は macOS の既定値です。nix-darwin、Home Manager、GUI app、macOS defaults、
  user timer、mise tool、home file を対象にします。
- `cli` は Linux の既定値です。GUI app、macOS 固有設定、user timer を省き、共通の
  CLI package set と home file を適用します。

macOS の `full` の例は、`features.macos` が `true`（既定値）であることを前提にします。
`false` にすると、Macの追加OS設定やアプリ導入を停止し、Nix・CLIの設定は維持します。
詳しくは[Mac用の追加機能をOFFにする](configuration-ownership_JA.md#mac用の追加機能をoffにする)を参照してください。

macOS に小さい構成を入れたい場合は、`cli` を明示します。

```sh
zsh main.sh --cli-only
```

Mac App Store にサインインしていない場合や、一覧の一部 app が利用できない場合は、
macOS の full setup から MAS だけを省けます。

```sh
zsh main.sh --full --skip-mas-apps
```

Linux では、`main.sh` の前に `nix --version` が成功することを確認します。Nix が
なければ host で承認された方法で導入するか、nix-portable を使います。

```sh
git clone https://github.com/iamtatsuki05/dotfiles.git
cd dotfiles
zsh main.sh
```

full setup は再実行できます。ただし、エラーを確認してから再実行してください。
Nix の初回導入後は新しい shell が必要になる場合があります。`features.macos` が `true`
で fallback entry が残っている場合は、Homebrew も必要です。

### sudo が使えない Linux

通常の `/nix` store を作成・mount できない host では、nix-portable を使います。

```sh
zsh scripts/nix_portable_install.sh
export PATH="$HOME/.local/bin:$PATH"
nixp --version
dotfiles-nix-shell

# リポジトリの CLI package set 内でコマンドを1つ実行
dotfiles-nix-run git --version
```

nix-portable の既定 runtime は `proot` です。mount namespace が制限された host でも
動作します。`scripts/nix_rootless_install.sh` は `nix-user-chroot` 用に残していますが、
その store を参照できるのは chroot 内だけです。これは Nix の代替経路であり、すべての
WSL kernel、BSD host、RHEL installation への互換性を保証するものではありません。

## 導入結果を確認する

Bash専用経路では、`--verify` が6つの展開対象、csh/tcshの管理用起動部分、
custom-XDG Fish loaderを書き換えずに確認します。

full 経路では、まず状態を書き換えない確認を実行します。

```sh
# chezmoi 管理 file を変更せずに照合
zsh scripts/chezmoi_apply.sh --verify

# CLI 用 Nix 構成を、切り替えずに build
zsh scripts/nix_install.sh --cli-only --dry-run

# Bash と zsh の構文を確認
zsh tests/run.sh --syntax-only
```

全体テストは使い捨ての環境で実行してください。
依存関係と隔離条件は[テスト手順](../tests/README_JA.md)にまとめています。

`chezmoi_apply.sh --verify` は、すべて一致すれば終了コード 0、drift があれば 1 を
返します。Nix の dry-run は選択した flake output を build しますが、現在の system や
Home Manager generation は切り替えません。

shell runtime の結果と platform 境界は、[クロスプラットフォーム検証の境界](configuration-ownership_JA.md#クロスプラットフォーム検証の境界)を
参照してください。CI は実 Fish/csh/tcsh runtime と、Intel macOS、Debian、Fedora の
shell-only cell を検証できる構成にします。platform を検証済みと扱う前に、対象 commit
の CI run を確認してください。WSL kernel、BSD、実際の RHEL は未検証の境界です。

## 次に管理境界を確認する

展開済みの file を編集する前に、[設定の管理境界](configuration-ownership_JA.md)を
読んでください。canonical source を Nix、`config/`、`home/`、Bash 専用 bootstrap、
共有 agent tree のどこに置くべきかを説明しています。
