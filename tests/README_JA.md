# テスト

[<img src="../docs/assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../README_JA.md) / [文書一覧](../docs/README_JA.md) · [English](README.md)

リポジトリのルートから実行します。検査項目の一覧は `zsh tests/run.sh --list`、
シェルの構文検査は `zsh tests/run.sh --syntax-only` で確認できます。

**全体テストは使い捨ての環境で実行してください。** 実機の設定、認証情報、
共有の Docker デーモンが見える環境は避けてください。`HOME` や `PATH` だけを
変更しても、システムの起動ファイルが設定し直すことがあります。

## 構成

### 実行と隔離

- [`run.sh`](run.sh) · 通常のテストを実行順に登録します。
- [`test_dotfiles_test_runner.sh`](test_dotfiles_test_runner.sh) · テストの登録漏れや実行条件を確認します。
- [`lib/`](lib/) · シェルテストの共通処理、試験用データ、実行環境の判定をまとめています。
- [`test_fixture_isolation.sh`](test_fixture_isolation.sh) · 試験領域外への書き込み、外部通信、実機の管理コマンドが遮断されることを確認します。
- [`integration/`](integration/) · 追加の実行環境が必要な個別テストです。

### シェルとホーム設定

- [`test_runtime.py`](test_runtime.py) · Bash と zsh のコマンド探索と一時ファイル作成を確認します。
- `test_chezmoi_*.sh` · chezmoi の設定元と一時ホームに展開した結果を照合します。
- [`test_multi_shell_config.sh`](test_multi_shell_config.sh) · 複数のシェルで設定の展開、Mac 機能の切り替え、zsh 補完の分離を確認します。
- [`test_setup_shell.sh`](test_setup_shell.sh) · 展開対象、csh/tcsh の既存設定の保持と一度だけの読み込み、事前検査、プレビュー、照合を確認します。

### 導入とメンテナンス

- [`test_feature_flags.sh`](test_feature_flags.sh) · 機能フラグが不正なときに以前の設定が残らないことを確認します。
- `test_macos_*.sh` · macOS の導入・更新手順と Nix モジュールの有効・無効を検証します。
- [`test_nix_migration.sh`](test_nix_migration.sh) · Nix と Homebrew の移行、パッケージの構成を検証します。
- [`test_update_dotfiles.sh`](test_update_dotfiles.sh) · ローカルの Git リポジトリで引数の検証、取得の失敗、`flake.lock` の保護を確認します。
- [`test_cleanup_storage.sh`](test_cleanup_storage.sh) · 代役コマンドで Docker・Time Machine の個別指定とリンク先の保護を確認します。
- `test_agent_*.sh` · エージェントの設定と対応状況、外部スキルの登録を検査します。

## 全体テスト

[GitHub Actions の設定](../.github/workflows/dotfiles-test.yml)に合わせて、
Python 3.13、Node.js 22、zsh、Bash 5、chezmoi を用意します。macOS では
`/bin/bash` の Bash 3.2 も使用します。仮想環境で Python の依存関係を導入してください。

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r tests/requirements.txt
zsh tests/run.sh
```

macOS の導入・更新・ストレージ整理の試験は `sandbox-exec` を使い、試験領域外への
書き込み、通信、実機の管理コマンドの実行を制限します。隔離を確認できない場合は
停止します。この制限は全試験には適用されません。Linux では macOS 固有の試験を
省略します。Nix がある場合は構文とモジュールを検査します。世代の切り替えは行いません。

`--skip-chezmoi` はホームへの展開やシェル導入の段階を省略します。
テストランナー自身の試験には引き続き chezmoi が必要です。
任意のシェルを導入済みで実行に失敗した場合は `FAIL` と判定します。
同じ実行ファイルを指す csh と tcsh は別々の成功として数えません。

変更箇所に応じて、同じ使い捨て環境で個別に検証できます。

```sh
zsh tests/test_cleanup_storage.sh
zsh tests/test_update_dotfiles.sh
zsh tests/test_agent_sync.sh
zsh tests/test_chezmoi_rendered_home.sh
bash tests/test_setup_shell.sh
zsh tests/test_nix_migration.sh
```

## 追加の実行環境が必要なテスト

[DeepSeek Harness の試験](integration/test_deepseek_runtime.mjs)には、mise で導入した
`npm:@deepseek-ai/dsh@0.2.0-rc.2` が必要です。[Gemini の再接続試験](integration/test_gemini_task_reconnect.py)は
uv で FastMCP 4.2.7 を用意し、一時的な Unix ドメインソケットとテスト用サーバーを使います。
初回は uv が依存関係をダウンロードする場合があります。

```sh
node --test tests/integration/test_deepseek_runtime.mjs
uv run --script tests/integration/test_gemini_task_reconnect.py
```

## テストを追加する

1. 変更した機能を `tests/test_*.sh`、`.py`、`.mjs` のいずれかで検証します。
2. [run.sh](run.sh) に実行コマンドを追加します。`test_claude_account_processes.py` は
   `test_claude_account.sh` が呼び出すため、重複して登録しません。
3. [ランナーの自己テスト](test_dotfiles_test_runner.sh)の `create_runner_fixture` に
   代役を追加します。`zsh tests/test_dotfiles_test_runner.sh` で登録漏れを確認します。
4. 通常の実行環境にないツールを必要とする試験は `integration/` に置き、
   前提条件とコマンドをこのページに記載します。
