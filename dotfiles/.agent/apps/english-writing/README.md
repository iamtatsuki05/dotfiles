# English Writing

日本語のメモから英語で書くときも、英文を直すときも、english-writing が用途に合うスキルを選びます。メール、業務報告、記事、技術文書の執筆、校正、文体合わせなど、入口を含めて10件です。

## 使い方

Claude Code では `/english-writing:english-writing`、Codex ではスキル一覧の english-writing を使います。「このメモから顧客宛てのメールを英国英語で書いて。納期はまだ確約しないで」「論文の英文の文法だけ指摘して」のように、用途と残したい条件を伝えます。メールの送信やフックの登録は行いません。

## 導入

dotfiles の共有スキルを使用中なら追加インストールは不要です。別の環境用には dotfiles のルートで次を実行します。出力先には新しいディレクトリを指定してください。

```bash
market="$HOME/dotfiles-writing"
bash scripts/build_japanese_writing_plugin.sh "$market"
```

日本語版と英語版を同じマーケットプレイスに生成します。スキルは Git の現在のコミットから取り出します。別の端末では隠しディレクトリを含めて丸ごとコピーし、market に移動先を設定します。登録後も出力先を残してください。更新は自動同期されません。

利用するクライアントのコマンドだけを実行します。日本語版で同じパスを登録済みなら、マーケットプレイスの追加は不要です。

### Codex

```bash
codex plugin marketplace add "$market"
codex plugin add english-writing@dotfiles-writing
```

### Claude Code

```bash
claude plugin marketplace add "$market"
claude plugin install english-writing@dotfiles-writing
```

## 利用条件

個人用のローカル配布です。各スキルのライセンスと著作権表示は skills 以下に保持しています。プラグイン全体の再配布条件は未設定です。

数値評価を明示したときだけ使う ai-text-score は uv と Hugging Face の利用承認が必要で、初回に約6.5 GB のモデルを取得します。非商用の条件などは同梱の `skills/ai-text-score/SKILL.md` を確認してください。論文執筆や出典検証の専用スキルは別途導入が必要です。
