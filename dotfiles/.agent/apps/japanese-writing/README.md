# Japanese Writing

日本語の文章を書くときに、読者と目的に合ったスキルを選ぶ個人用のローカルプラグインです。入口の japanese-writing と、執筆・構成整理・推敲・文体診断を担当する9件を同梱しています。起動時のフックや外部サーバーは登録しません。

## 使い方

Claude Code では `/japanese-writing:japanese-writing` を呼び出します。Codex ではスキル一覧から japanese-writing を選びます。

たとえば「このメモから、上司に判断を仰ぐ週報を書いて。未確定の予定はそのまま残して」と頼むと、判断に必要な材料を絞り、提出用の文章に整えます。「AIっぽく読める理由だけ教えて」と頼めば、原稿を書き換えずに指摘します。

## 導入

dotfiles から共有スキルを読み込んでいる環境では、重複を避けるため追加インストールは不要です。別の環境に導入するときは、dotfiles のルートで次を実行します。出力先はまだ存在しないディレクトリを指定してください。

```bash
market="$HOME/dotfiles-writing"
bash scripts/build_japanese_writing_plugin.sh "$market"
```

英語版も同じマーケットプレイスに生成します。英語版で同じパスを登録済みなら、マーケットプレイスの追加は不要です。スキルは現在の Git コミットから取り出します。未コミットの変更は含みません。別の端末に移す場合は隠しディレクトリも含めて出力先を丸ごとコピーし、移動先で market をそのパスに設定してください。利用するクライアントのコマンドだけを実行します。

### Codex

```bash
codex plugin marketplace add "$market"
codex plugin add japanese-writing@dotfiles-writing
```

### Claude Code

```bash
claude plugin marketplace add "$market"
claude plugin install japanese-writing@dotfiles-writing
```

登録後も出力先を残してください。スキルの変更は自動同期されません。

## 利用条件

各スキルのライセンスと著作権表示は skills 以下の同梱ファイルを参照してください。プラグイン全体の再配布条件は未設定です。

通常の文章作成に採点モデルは不要です。本人の原稿を数値で評価する ai-text-score は別途 uv と Hugging Face の利用承認が必要で、初回に約6.5 GB のモデルを取得します。非商用の利用条件などは 同梱の `skills/ai-text-score/SKILL.md` を確認してください。
