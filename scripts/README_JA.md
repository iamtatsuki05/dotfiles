# Scripts

English version: [README.md](README.md)

このディレクトリは、dotfiles workflow で使う setup、migration、update、sync、test helper script を置く場所です。

## 構成

| Path | 用途 |
|---|---|
| `agent/` | Waza の評価処理と [Pi・Muse の設定マージ](agent/merge_runtime_configs.py)。設定の同期には `setup_agent_files.sh` を使います。 |
| `lib/` | シェル用の共通処理。[更新オプションの検証](lib/update_options.sh)を更新用の2つのスクリプトで共有します。 |
| `utils/` | primary setup path ではない小さな utility script。 |
| `*_install.sh`、`install_*.sh` | Nix、Homebrew、Mac App Store のアプリの導入と適用。 |
| `update_dotfiles.sh` | 追跡先の変更を取得し、設定を適用してからパッケージを更新します。 |
| `update_managed_versions.sh` | パッケージの更新だけを実行します。`--only` で範囲を絞れます。 |
| `cleanup_storage.sh` | 既定では削除予定を表示します。Docker と Time Machine は[個別の指定](../docs/maintenance_JA.md#docker-と-time-machine-の削除を個別に指定する)が必要です。 |
| `waza_eval_*.sh` | Waza / agent eval entrypoint の互換 wrapper。 |
| `agent-run-compact` | Agentが明示的に使う、成功時の出力を抑えつつ失敗時の診断ログを残すcommand wrapper。 |
| `agent_skill_upstreams.py` | 外部 skill update と security review manifest の管理 tool。 |
| `analyze_agent_delegation.py` | prompt、response、tool引数・出力を表示せず、Codex subagent の起動バッチと観測上の重複実行時間を集計する。 |
| `setup_agent_files.sh` | AI agent config、hook、skill、pet sync の canonical script。 |
| `setup_hermes_agent.sh` | upstream が pip/PyPI と Homebrew 配布を廃止したため、Hermes Agent を公式 shell installer で導入・更新する script。 |
| `setup_muse_app.sh` | Meta の Muse for Mac を Sparkle の appcast から取得し、Meta の署名と公証を確認して導入する script。導入済みなら何もしない。 |
| `setup_muse.sh` | Muse Code を公式 shell installer で導入する script。shell の rc ファイルは書き換えず、以後は launcher が自己更新する。 |

## Muse のフックの管理範囲

`setup_agent_files.sh --only muse` で既存の `settings.json` に管理対象のフックを
統合しても、同じグループにある個人用のコマンドと適用条件は残ります。
一時的に参照できなくなる個人スクリプトは、Muse の `hooks/` とは別の場所に
置いてください。直下のファイルが見つからない場合、同期処理はそのフックを
廃止済みとみなします。

## 更新ルール

- test や automation から呼ばれる script は、可能な限り non-interactive にします。
- shell behavior の重複は `lib/` の shared helper に寄せます。
- `lib/homebrew.sh` を使う場合は先に `lib/runtime.sh` を読み込んでください。
  共通のコマンド検索処理は `PATH` の空要素と特殊ファイルを除外します。
- secret を hard-code しません。
- 破壊的操作には dry-run または明示確認 path を残します。
- script 挙動を変えた場合は test も更新します。

## Agent向けの出力抑制

`agent-run-compact`は、明示的に渡されたcommandにだけ作用します。人間がcommandを直接実行した場合の表示は変わりません。

```bash
agent-run-compact -- pytest tests/
agent-run-compact --verbose -- pytest tests/
```

compact modeでは、成功時の表示を要約と末尾数行に抑え、長時間実行中は低頻度のheartbeatを出します。成功後、一時ログは削除されます。失敗または中断時に表示するのは、診断用の抜粋と権限を絞った完全ログのpathです。この場合も元のshell終了状態を維持します。`--verbose`は、captureやwrapperの要約を挟まず、child commandの出力をそのまま表示するmodeです。

秘密情報を出力する可能性があるcommandには使わないでください。保持された失敗ログは機密情報として扱い、診断後に削除してください。

## よく使う確認コマンド

```bash
zsh tests/run.sh --syntax-only
python3 scripts/agent_skill_upstreams.py check
```

全体テストは[テスト手順](../tests/README_JA.md)を確認し、使い捨ての環境で実行してください。
