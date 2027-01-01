# AI エージェント設定

[<img src="assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../README_JA.md) / [文書一覧](README_JA.md) · [English](ai-agents.md)

共有設定の原本は [`dotfiles/.agent/`](../dotfiles/.agent/README_JA.md) にあります。変更後は同期を実行し、原本と各ツールへの反映結果を確認してください。

| 分類 | 項目 |
| --- | --- |
| 共有設定 | [管理場所](#canonical-file-と管理境界) · [同期と検証](#同期して検証する) · [配布先](#agentごとのskill配布) |
| アカウント | [切り替え](#codexantigravitypideepseek-harnesshermes-のアカウント切替) · [Claude Code](#claude-codeをアカウント別に起動する) · [使用量と自動選択](#使用量に応じたアカウントの自動選択とウォームアップ) |
| Gemini | [T3 Code と CLI](gemini-task_JA.md) · [Mac 接続](#mac-の作業ディレクトリを-gemini-task-につなぐ) · [Notebook](#このプロジェクトで-gemini-notebook-を使う) |
| スキル | [評価](#skill-と-prompt-を評価する) · [更新とレビュー](#外部-skill-の由来と-review-を保つ) · [Cursor](#選定したcursorプラグインのskill) · [Pstack](#pstackのワークフロー) |
| 作業ツール | [RTK](#rtkによるコマンド出力の圧縮) · [TokenEconomizer](#tokeneconomizerによる繰り返し作業の削減) · [Notion](#notion-cli) · [Graphify](#graphifyによるコードベースの知識グラフ) · [PDF 検査](#pdfのプロンプトインジェクション検査) |
| デザイン・文章 | [Hallmark](#hallmarkによるwebデザイン) · [Yomiyasu](#yomiyasuによる日本語の推敲) · [I-have-ADHD](#i-have-adhdによる返答形式の切り替え) · [Unslop](#unslopによるuiの改善) |

## RTKによるコマンド出力の圧縮

通常のセットアップで[RTK](https://github.com/rtk-ai/rtk)をmise経由で導入します。
Agent同期で、Claude Code、Codex、Copilot、Cursor、Antigravity CLI、Hermes、
OpenCode、OpenClaw、Piの公式hook・pluginを有効にします。固定したバージョンでは、
Devin、Grok、Muse Codeの公式連携はありません。DeepSeek HarnessにはRTK利用指示を追加し、自動変換とは区別します。

```sh
mise install github:rtk-ai/rtk
zsh scripts/setup_agent_files.sh
rtk --version
rtk gain
```

RTKは対応するシェルコマンドを書き換えます。組み込みのファイル読み取り・検索
ツールは対象外です。CopilotのCLI固有hook形式ではRTK経由の再実行を促し、
今回採用したPascalCase形式では`updatedInput`による書き換えに対応します。Codexでは
`/hooks`から`rtk hook codex`の定義を確認し、信頼を承認してください。
[Codexのhook仕様](https://learn.chatgpt.com/docs/hooks)により、新規hookは承認まで実行されません。
同期後はAgentを再起動してください。OpenClawではGatewayの再読み込みも必要です。
起動済みのセッションへの反映は別途確認してください。無加工の出力が必要な場合は`rtk proxy <command>`を使います。

権限チェックは書き換え後の`rtk ...`を評価する場合があり、コマンド単位の許可・
拒否ルールによっては確認の挙動が変わります。既存の権限設定は緩和しません。

本体と公式pluginをRTKのリリース0.51.0に揃えて固定しています。
[配布元・更新手順](../dotfiles/.agent/apps/rtk/README.md)を参照してください。
管理対象のHOMEに直接`rtk init`を実行すると、共有プロンプトの変更やsymlinkの
置換が起きる可能性があります。設定の反映にはAgent同期を使ってください。
既存の`opencode/plugins`が非空の実ディレクトリの場合、同期は保護のため
置換をスキップします。その場合はRTKも配置されないため、警告を確認してください。

## TokenEconomizerによる繰り返し作業の削減

通常の全体セットアップでは、miseのツール導入後に[TokenEconomizer](https://github.com/microsoft/TokenEconomizer)を登録します。
対象はClaude Code、Codex、Copilot CLI、Pi、OpenCodeです。OpenCodeは上流で実験的対応です。
既存環境への導入と再適用には、次のコマンドを使います。

```sh
mise run tokeneconomizer-setup -- --dry-run
mise run tokeneconomizer-setup
# 1つだけ導入する場合
bash scripts/setup_tokeneconomizer.sh --agent pi
```

単独のAgent同期と `main.sh --only agent` は設定だけを反映します。
初回は上の導入コマンドも実行してください。未導入のCLIは `SKIP` と表示します。
`--agent` で指定したCLIがなければエラーになります。

上流のコミット `e428fc91b0f8ffecb5a596d56b14fe2f1485a5f9` を `~/.local/share/dotfiles/tokeneconomizer` に保持します。ライセンスは Apache-2.0 です。上流コードや LICENSE、帰属情報は変更しません。

- **Claude Code・Copilot** はローカルのマーケットプレイスに登録します。Claude Code では標準の設定先に加え、`claude-account` に登録済みのアカウントも対象です。
- **Pi** にはローカルパッケージとして登録します。
- **Codex** は同じコミットに固定した Git マーケットプレイス、**OpenCode** は設定の `plugin` から読み込みます。

各 CLI の登録情報と Pi のパッケージ一覧は各クライアントが管理し、共有プロンプトは変更しません。
`CLAUDE_CONFIG_DIR` を明示した場合は、その設定先だけが対象です。認証情報は変更しません。
更新するときは導入スクリプトとCodex設定のコミットを揃え、検証後に導入コマンドを再実行してください。
checkout内に変更がある場合は上書きせず停止します。

機能は上流既定のままです。Micro-skillsは無効、未使用ツールの除外とLoop guardは有効です。
Loop guardの判定には利用中のAgent経由で追加のモデル呼び出しが発生します。
学習状態は `~/.tokeneconomizer` に保存され、ツール除外はプロジェクトのローカル設定を変更します。
Pi・OpenCodeにはツール除外機能がありません。既存のRTK連携は保持します。

導入後は各Agentを再起動してください。Codexでは `/hooks` からTokenEconomizerの定義を
確認して信頼を承認し、もう一度起動します。インストール処理は信頼・権限設定を変更しません。
Claude CodeとCopilotでは、初回とCLI更新後にツール一覧を取得します。
次のコマンドは上流の仕組みで一覧を取得し、有料モデルの応答を必要としません。

```sh
~/.local/share/dotfiles/tokeneconomizer/plugin/scripts/te --host claude toolprune refresh-catalog
~/.local/share/dotfiles/tokeneconomizer/plugin/scripts/te --host copilot toolprune refresh-catalog
~/.local/share/dotfiles/tokeneconomizer/plugin/scripts/te --host codex status
```

一時停止するには、起動時に `TE_DISABLE=1` を指定してください。完全に解除する手順は次のとおりです。

1. ツールを除外した各プロジェクトで `te --host <agent> toolprune restore` を実行します。
2. 各 CLI のプラグインやパッケージをアンインストールします。
3. 再同期で復活しないよう、管理元の TokenEconomizer 設定も削除してください。

詳細は[上流の導入ガイド](https://github.com/microsoft/TokenEconomizer/blob/main/plugin/README.md)を参照してください。

## HallmarkによるWebデザイン

[Hallmark](https://github.com/Nutlope/hallmark) は、コミットを固定して配布する新規ページ作成用の共有スキルです。Claude Code、Codex、Cursor、OpenCode、Copilot から利用できます。

- 既存のデザインを変更するときは `hallmark redesign <path>` を指定します。
- 確認だけなら `hallmark audit <path>` を指定してください。

通常の全体セットアップは、miseのツール導入後にブラウザ検証用の依存を導入します。
既存環境では `mise run hallmark-setup` を実行してください。Nodeはmise管理の24を使い、
固定した `puppeteer-core` を `dotfiles/.agent/node_modules` に配置します。
インストール時のpackage scriptは実行せず、Chrome自体は追加導入しません。
render検証にはChromeまたはChromiumが必要です。標準位置にない場合は `CHROME_PATH` を指定します。

上流コード、MIT LICENSE、写真の帰属情報は保持しています。上流との差分は
`upstreams.json` の5件の指示変更です。有料Together API、既存ブラウザへの接続、
追加hookには明示的な依頼・許可を必要とし、toolの権限を広げる提案を除いています。
APIキーがあるだけでは画像生成を行いません。Claude Codeでは上流の編集時hookを有効にし、Hallmark印のあるHTML/CSSと `.hallmark` のあるプロジェクトのコンポーネントを検査します。指摘は通知だけで処理を止めません。CodexにはHallmark hookを登録しません。
Agentを再起動するか、新しい会話で `/hallmark`、Codexでは `$hallmark` を指定してください。

## Yomiyasuによる日本語の推敲

[Yomiyasu](https://github.com/nanaism/yomiyasu)を、上流から変更せず固定版の共有skillとして管理します。
使うときは `yomiyasuで推敲して` と明示してください。既存の文章系skillと適用条件は変更しません。
Python標準ライブラリの検査で表現と原文との差分を確認し、提出する本文が検査済みの最終稿と一致するか照合します。意味の正しさを保証する検査ではありません。
既定では原文と最終稿の写しがローカルの `.yomiyasu/` に残ります。保存が不要な場合は記録を残さないよう指定してください。その場合、記録とのハッシュ照合はできません。
Claude CodeとCodexの管理設定で上流hookを有効にしています。明示的に登録された原稿について、完了や投稿の前に最終稿の検査記録を確認し、未検査なら処理を止める場合があります。未登録の文書は対象外です。一般的なEdit/Write後の検査を行う既存の日本語文章lint hookも保持します。
同期後はAgentを再起動してください。Codexの新しいhook定義は `/hooks` での承認が別途必要です。セットアップは信頼設定を変更しません。追加したskillは新しい会話で読み込んでください。

## I-have-ADHDによる返答形式の切り替え

[I-have-ADHD](https://github.com/ayghri/i-have-adhd)を、行動を先に示す返答形式の共有skillとして固定版で管理します。
Codexでは `$i-have-adhd`、Claude Codeでは `/i-have-adhd` と明示して呼び出します。呼び出した会話では `stop adhd mode` または `normal mode` と伝えるまで適用する指示です。
上流のメタデータで自動呼び出しは無効です。常時適用hookや利用者についての永続的な前提は追加せず、既存の文章系skillとAgentの規約は変更しません。
同期後、新しいAgentの会話で追加したskillを読み込んでください。

## UnslopによるUIの改善

[Unslop](https://github.com/heydamir/unslop)は、Damir Sokolovsky（@heydamir）による既存UIの点検・改善用skillです。固定版に補助ツールの利用条件を示す指示だけを追加し、コードは変更せず管理します。Codexでは `$unslop`、Claude Codeでは `/unslop` と指定でき、UI改善の依頼内容から選ばれる場合もあります。既存のデザイン系skillは変更しません。
CC BY 4.0のライセンス、作者表記、`CITATION.cff`を保持します。hookや画像生成サービスの設定は追加せず、有料画像生成には明示的な許可を必要とします。
任意機能のライブサイト取得には実行先プロジェクトのPlaywright、動画作成にはさらにffmpegが必要です。これらは機能を使うときに導入してください。生成したページや動画はローカルファイルで、自動公開されません。
取得したHTMLは未信頼の実行可能コンテンツとして扱い、取得結果や出所不明のHTMLを動画helperへ渡しません。動画helperは `.story-frames` を削除し、出力を上書きするため、信頼済みの生成HTMLを、機密ファイルやsymlinkのない新規の使い捨てディレクトリで処理してください。明示的な上書き依頼がなければ、新しい出力先を使います。
追加したskillは新しいAgentの会話で読み込んでください。

## Google AI Ultra で Gemini を使う

[Google の試行提供](https://ai.dev/connect)は 2027年1月9日までです。対象は個人の Google AI Ultra 契約者と、ファミリープランの料金を支払う管理者です。Pro、Plus、共有メンバー、Workspace は対象外です。対象アプリの月間利用枠は Antigravity と別です。各アプリで個別にログインし、同意画面のアプリ名を確認してください。

入力したコードやプロンプト、ツール呼び出し、応答は Google が記録し、製品改善に使う場合があります。機密情報を含む作業には使わないでください。非公式プロキシを経由せず、別料金が発生し得る Gemini API キーと区別してください。

- **Pi** では `pi-account auth-login ultra` を実行し、[Pi のログイン画面](https://docs.pi.dev/latest/subscriptions)で `/login google-ai-ultra`、ブラウザーで承認、`/model` で Google AI Ultra plan のモデルを選択、`/quit` の順に進めます。次回は `pi-account ultra --model google-ai-ultra/gemini-4-hydrogen` で起動できます。ログイン中と Ultra プロファイルでは Billion Context の自動プロキシを停止します。Pi は Google のユーザー ID を保存しないため、この端末での認可を照合します。7日後の再認証などで新しい認可を取得する場合は、`pi-account auth-login ultra --replace` で置き換えを確認してください。T3 との連携を設定済みなら、ログイン後に **Pi (ultra)** が追加されます。
- **OpenCode** では `opencode auth login google-ai-plan` で Sign in with Google (AI Ultra) を選び、`opencode mini --agent gemini-ultra` を起動します。通常の画面でもエージェント選択から `gemini-ultra` を選べます。モデルは `google-ai-plan/gemini-4-hydrogen` です。既定の Kimi は維持します。
- **Hermes** では公式 Google プラグインを使い、`hermes-account auth-login google-ai-ultra` の後に `hermes --provider google-ai-ultra -m gemini-4-hydrogen` で起動します。アカウント名はプラグインが付けます。このログイン操作では T3 の登録を変更しません。
- **OpenClaw** では [Google のログイン](https://docs.openclaw.ai/providers/google-ai-ultra-plan)に `openclaw --profile ultra models auth login --provider google --method oauth --set-default` を使います。以後も `--profile ultra` を付けてください。この専用環境だけで Hydrogen が既定になり、リポジトリにリンクされた通常の設定は変わりません。
- **T3 Code** では[Pi 連携](https://t3.codes/docs/providers-pi)で公式の Pi を起動します。新しいスレッドで **Pi (ultra)** を選ぶと、そのプロファイルでログインした Gemini モデルを選択できます。表示されない場合は[アカウント連携](#codexantigravitypideepseek-harnesshermes-のアカウント切替)のリンクを確認し、`pi-account list` の後に Settings → Providers で Pi を更新してください。Google が T3 向けに案内する内蔵の **Antigravity** は、別の利用枠で動作します。

## Mac の作業ディレクトリを Gemini Task につなぐ

作業したいフォルダで `gemini-task` を実行します。Gemini からのツール呼び出しはターミナルに表示され、`y` を入力すると Desktop Commander が Mac 上で実行し、結果を Gemini に返します。起動したフォルダが作業の開始位置です。Mac のユーザー権限で他の場所の読み書きもできます。

**文書の編集**には `gemini-task --docs` を使います。`gemini-task --yolo` も同じモードです。たとえば `cd ~/src` の後に起動すると、`jabara/README.md` のように相対パスで指定できます。

- 認証済みタスクが閲覧できるのは、作業ディレクトリのテキストと dotfiles のスキルです。
- 書き込み先は起動ディレクトリと直下の Git リポジトリにある `README.md`、`README_*.md`、`docs/` 内の Markdown に限ります。範囲は `get_config` で確認してください。
- 公開するのは文書用の6ツールです。シェルの実行や範囲外の操作は即座に拒否し、ターミナルの承認待ちは発生しません。

Gemini 側の確認頻度は「連携サービス」→「Gemini Task On Mac」で操作ごとに設定できます。

**開発作業**には対象ディレクトリで `gemini-task --dev` を起動してください。文書モードの範囲内は確認なしで処理し、それ以外の Desktop Commander 操作は Mac のターミナルにツール名と引数を表示して承認を求めます。Git、GitHub CLI やテストの実行には `start_process`、続きの出力の取得には `read_process_output` を使います。

> [!WARNING]
> 承認なしで動かすには `gemini-task --dev --yolo` を使います。Gemini は Desktop Commander の全ツールを確認なしで Mac 上で実行でき、`start_process` で Git、GitHub CLI、テスト、push、PR 操作を含む任意のシェルコマンドを実行できます。ファイルの読み書きも文書モードの範囲に限られません。Gemini に無人で任せてよい作業だけに使い、終わったら Ctrl-C で停止してください。Desktop Commander の `blockedCommands` 設定（既定で `sudo` などを拒否）は、Gemini が `set_config_value` で変更できるため、安全策にはなりません。

Mac 側では Node.js 22.12 以降、npm、Python 3、uv、Tailscale を使います。Google の案内では、カスタムアプリは米国の 18 歳以上の個人アカウント向けで、英語と履歴の有効化が必要です。

初回は Tailscale に接続し、このデバイスで Funnel を有効にします。コマンドが表示する HTTPS URL を Gemini ウェブ版の「設定」→「アプリ連携」→「カスタムアプリ」に登録します。承認画面で求められるコードは、ターミナルに表示されたファイルで確認してください。タスクで `@アプリ名` を選んで作業を依頼します。[Google の利用条件と登録手順](https://support.google.com/gemini/answer/17209137)

`Ctrl-C` で接続を閉じます。別のフォルダに移動して同じコマンドを実行すると、登録した URL が新しい作業場所につながります。以前のタスクからも接続できるので、承認前に操作内容を確認してください。認証情報は `~/.config/gemini-task/` に保存されます。接続を解除するには Gemini のカスタムアプリを削除します。

### CLI から Gemini Web の Task に依頼する

Mac で `gemini-task` を起動したまま、別のターミナルで `gemini-task chrome-setup` を実行します。ログイン済みの Chrome プロファイルで `chrome://extensions` を開き、デベロッパー モードで「パッケージ化されていない拡張機能を読み込む」から、出力の `extension` にあるフォルダを選びます。[Chrome の手順](https://developer.chrome.com/docs/extensions/get-started/tutorial/hello-world#load-unpacked)に従ってください。対象のプロファイルは 1 つです。

```bash
gemini-task login --chrome "Gemini Task On Mac 2"
gemini-task accounts --json
gemini-task status --json
gemini-task models --json
gemini-task usage --json
gemini-task run --dry-run --json
gemini-task run --json < request.txt
gemini-task run --model helium --effort medium "README の構成を確認してください"
gemini-task limit --parallel 1
```

`--chrome` には連携済みアプリの正確な名前を指定します。公開先が起動中の Mac と一致しなければ送信しません。既定のプロファイルは `personal` です。同じ Chrome 内の別の Google アカウントには、たとえば `login --account work --chrome "My Mac" --user 1` を実行し、以降は各コマンドに `--account work` を付けます。`--user` は Google のアカウント番号です。`--email` で本人情報を指定して照合できます。

拡張は `gemini.google.com` に限って CLI 専用のタブを開きます。Chrome の [Native Messaging](https://developer.chrome.com/docs/extensions/develop/concepts/native-messaging) でローカルの CLI と接続します。Cookie やパスワードは読み出しません。`~/.config/gemini-task/accounts/名前/chrome.json` に保存するのはメールアドレス照合用のハッシュ、番号、アプリ名です。同じ macOS ユーザーのプロセスは CLI から依頼を送れるため、信頼できるプログラムにだけ操作を許可してください。接続が切れたら拡張アイコンをクリックします。解除するには拡張を削除し、`gemini-task chrome-setup --remove` でホストの登録を消します。元の MCP 設定は維持されます。

拡張を更新した後に `status --json` で `reload_required` が `true` なら、`chrome://extensions` で「Gemini Task on Mac · CLI」の再読み込みボタンを押します。ログインのやり直しは不要です。

`run` の既定は `neon` と `high` です。`--effort` で `low`、`medium`、`high` を指定できます。`--dry-run` はアカウント・接続先・Task のモデルを確認し、依頼は送りません。Task の送信時に思考レベルを指定する非公式の処理には、仕様変更やアカウント制限のリスクがあります。`sent_effort` は送信時の指定、`reported_model` は応答ラベルです。`verification` は一致時に `matched`、強度が分からなければ `unknown`、不一致なら `mismatch` です。実際の計算量は測定できません。`outcome_unknown` の場合は再送前に Gemini で実行状況を確認してください。

`usage` の `used_ratio` は使用割合（1 で上限）です。Chrome ではリセット時刻を画面の表記で返します。`status` で接続設定と実行数を確認し、`limit` でこの Mac のプロファイルごとの上限を設定します。既定は同時に 1 件です。同じファイルへの並列書き込みに注意してください。Google の上限は変わりません。

[Gemini-Web2API v0.2.4](https://github.com/Mag1cFall/Gemini-Web2API/releases/tag/v0.2.4) の専用ファイルを使う場合は、別のプロファイルで `login --account api --storage-state /path/to/storage-state.json` を実行します。初回ビルドに Go が必要です。ファイルにメールアドレスがなければ `--email` を指定します。取り込み元は変更しません。専用のログイン状態は機密情報です。共有やコミットを避けてください。

## このプロジェクトで Gemini Notebook を使う

Claude Code と Antigravity CLI は、リポジトリ直下の設定から Google 公式の `gemini-notebook-api` に接続します。公開プレビューでは個人の Google アカウントを使います。初回はそのアカウントで [Gemini Notebook](https://notebook.google.com/) を開いてください。

Google Auth Platform の「クライアント」で、この個人用プロジェクトのデスクトップ OAuth クライアントを選び、ダウンロードした JSON のパスを `client_json` に指定してください。認証ファイルはリポジトリの外に保存します。[Google の認証ガイド](https://developers.google.com/notebook/docs/authentication)

以下はリポジトリのルートで実行します。プロジェクト ID を個人用の値に置き換えてください。最初のコマンド群は対象プロジェクトの API を有効にし、ブラウザで同意したアカウントの Application Default Credentials（ADC）を専用ディレクトリに保存します。

```bash
project_id='YOUR_PERSONAL_PROJECT_ID'
profile_dir="$HOME/.config/gemini-notebook/gcloud"
client_json="/path/to/desktop-client.json"
gcloud services enable notebook.googleapis.com --project="$project_id"
(
  export CLOUDSDK_CONFIG="$profile_dir"
  gcloud auth application-default login --client-id-file="$client_json" --project="$project_id" \
    --scopes=https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/notebook &&
    gcloud auth application-default set-quota-project "$project_id"
)
python3 scripts/gemini_notebook.py check
```

初回の `set-quota-project` で `cloudresourcemanager.googleapis.com` の `SERVICE_DISABLED` が返った場合は、対象プロジェクトの Cloud Resource Manager API が無効です。gcloud が権限を照会するにはこの API が必要です。

`check` はノート一覧を最大 1 件読み取ってアクセス権を確認し、MCP（Model Context Protocol）のツール名だけを表示します。

Claude Code、Antigravity CLI、Devin は[リポジトリ直下の設定](configuration-ownership_JA.md#リポジトリ直下のファイル)から `gemini-notebook stdio` を起動します。Codex、Copilot、Cursor、Hermes、OpenCode、OpenClaw、Grok、DeepSeek Harness、Pi、Muse も同じコマンドを使います。公式サーバーへのリクエストごとに使うのは専用の ADC です。

新しい端末では `zsh scripts/setup_agent_files.sh` でコマンドと設定を配布し、エージェントを再起動してください。初回は各クライアントでプロジェクトや MCP の承認画面が表示される場合があります。

例えば「この URL を指定したノートに追加し、`get_source` で `ACTIVE` を確認して」と依頼できます。PDF・Office 文書・画像・音声は、送信してよいファイルと保存先を選び、次のコマンドで REST API に送ります。

```bash
python3 scripts/gemini_notebook.py upload notebooks/NOTEBOOK_ID ./report.pdf
```

ファイル名がソース名になります。コマンドは受付後にリソース名を表示し、処理結果を確認します。タイムアウトや通信切断の後は、同じファイルを再送する前に `list_sources` または `get_source` で登録状況を確認してください。質問・音声解説の生成は Notebook の画面で行います。公開プレビュー中の API 利用料は無料で、ファイルは 1 件 200 MiB・50 万語までです。[公式 MCP ガイド](https://developers.google.com/notebook/docs/mcp) · [対応ソース](https://developers.google.com/notebook/docs/sources) · [料金と上限](https://developers.google.com/notebook/docs/rate-limits)

## Notion CLI

Notion公式CLIの `ntn` を、miseのツール（`"npm:ntn" = "latest"`）として導入します。共有skillの `notion-cli` は [makenotion/skills](https://github.com/makenotion/skills) の固定版です。上流の文面からの変更は3点です。まず、導入方法を上流のcurl installerからmiseに置き換えました。次に、存在しない `ntn pages update` を `ntn pages edit` に直し、ページ全体が置き換わることと、削除や確認省略のflagは明示的な依頼があるときだけ使うことを注記しています。最後の1点は `NOTION_API_TOKEN` の確認方法の変更で、値の表示や `ntn auth token` の実行はせず、設定の有無だけを調べる形です。
認証は `ntn login` か、個人用アクセストークンを `NOTION_API_TOKEN` に設定して行います。どちらの方法でも本人のNotion権限で動くため、Agentはあなたのアカウントで閲覧できるページを読み、編集できるページを変更できます。ゲストと制限付きメンバーは、ログインも個人用アクセストークンの作成もできません。複数のworkspaceを使う場合は、`NOTION_WORKSPACE_ID` でコマンドごとに対象を指定するか、workspaceごとのトークンを必要なコマンドにだけ `NOTION_API_TOKEN` で渡してください。shellの起動ファイルでトークンを常時exportすることは避けてください。
追加したskillは新しいAgentの会話で読み込んでください。

## Graphifyによるコードベースの知識グラフ

[Graphify](https://github.com/Graphify-Labs/graphify)（Apache-2.0）のCLIを、miseのツール（`"pipx:graphifyy"`、version `0.9.128`）として導入します。入れるのはCLIだけで、`graphify install` は実行しません。このコマンドは各プロジェクトの `AGENTS.md` や `CLAUDE.md` への指示の書き込みと、ReadやBashの前に動くhookの登録を行い、既存の規約やpstackの誘導と競合するためです。

大きなコードベースを読むときに、対象のリポジトリで手動で実行します。

```sh
GRAPHIFY_BACKEND=none graphify extract . --code-only
graphify query "<question>"
graphify path "A" "B"
```

コードはtree-sitterでローカルに解析し、外部へ送信しません。文書・PDF・画像の解析は設定済みのAPIキーから送信先を自動で選び、Kimiを選んだ場合は中国のサーバーへ送ります。送信を避けるときは `GRAPHIFY_BACKEND=none` と `--code-only` を指定してください。結果は対象リポジトリの `graphify-out/` に書き出されるため、必要に応じて `.gitignore` に追加してください。

## PDFのプロンプトインジェクション検査

[pif](https://github.com/erodner/pif)（AGPL-3.0）の CLI は、mise の `"pipx:erodner/pif"` で導入します。PyPI での公開がないため、取得元は GitHub のタグ `v2.0.0` です。

基本パッケージのルールと描画の確認を使い、オフラインで検査します。`ml` と `ocr` の追加機能は含めません。OCR の追加機能には Python 3.13 向けの wheel がありません。

Agentに読ませる前に、PDFやディレクトリを検査します。

```sh
pif scan paper.pdf
pif scan docs/ -f sarif --fail-on medium
```

`--fail-on` を指定すると、指定した重大度以上の検出があったときに終了コード1を返します。検出結果は攻撃の可能性を示す手がかりにとどまるため、報告された文面を確認してください。

## Pstackのワークフロー

- **Claude Code・Codex** は [michael-denyer/pstack-claude](https://github.com/michael-denyer/pstack-claude) の `7a08148e166b`（バージョン `1.0.3`）を `dotfiles/.agent/apps/pstack/canonical` から配布します。
- **Cursor** の配布元は `dotfiles/.agent/apps/pstack/cursor` です。`cursor/plugins@3f7f415a493a`（バージョン `0.15.51`）を保持します。

独立した2つの原則スキルは、従来の導入元と明示呼び出しの方針を維持します。

`mise run pstack-setup` は導入済みの Claude Code、Codex、Cursor Agent に各バージョンを登録するコマンドです。対象の限定には `--agent claude|codex|cursor`、適用前の確認には `--dry-run` を使ってください。通常の全体セットアップでも、mise のツール導入後に実行します。

Claude Code と Codex のマーケットプレイスは共通の `canonical` を参照します。登録名は `pstack@dotfiles-pstack` で、マニフェストは実行環境ごとに独立しています。

Claude ではインストールに続いて対象範囲の更新を行い、参照先とキャッシュのバージョン情報をそろえます。既存アカウントも対象ですが、`CLAUDE_CONFIG_DIR` を指定した場合はその設定先に限定します。

Cursor の `~/.cursor/plugins/local/pstack` に配置するのは保持した旧版だけです。再実行時は内容が同じなら維持し、記録と一致する管理済みコピーだけを更新します。管理外の同名ディレクトリやローカル変更がある場合は停止します。

起動ごとに指定するコマンドは `cursor-agent --plugin-dir <repo>/dotfiles/.agent/apps/pstack/cursor` です。`canonical` の変更で Cursor の版が切り替わることはありません。

再起動後、Codexでは `$pstack:poteto-mode`、Claudeでは `/pstack:poteto-mode` と指定してください。新しいforkは69 skillで、従来のcanonical版に対して `babysit`、`deslop`、`fix-ci`、`fix-merge-conflicts`、`get-pr-comments`、`make-pr-easy-to-review`、`thermo-nuclear-code-quality-review`、`thermo-nuclear-review`、`thermos`、`what-did-i-get-done`、`no-prose` が追加され、`make-bot-ui` は含みません。Cursor版は59個で、両方に `reframe` が含まれます。旧Benny automationテンプレートはnative版には含まれず、保持したCursor版に残ります。セットアップは既存の稼働中automationを変更しません。名前空間付きの `pstack:unslop` と、独立したUIデザイン用の `unslop` は別のままです。

新しいClaude Code・Codex用SessionStart hookは、モデル設定シートを読み、複数ファイルの変更・設計・原因未特定の不具合調査でpstackへ誘導する文面を出力します。通信や永続ファイルへの書き込みはありません。Codexでは実行環境のhook信頼操作が必要で、セットアップはその許可を与えません。既存の `session hook: off` 設定も尊重します。導入時に `setup-pstack` の実行、モデル設定シートの変更、helperの初期セットアップ、automationの起動は行いません。commit・公開・有料サービス利用の許可も追加しません。各入口には従来のローカル統合方針を適用し、利用できないモデル・ツール・実行経路へ黙って代替しないよう制約しています。

## 選定したCursorプラグインのskill

2026-11-02に `cursor/plugins@ae5650f` の全129件を確認し、4つの提供元から指示文のみの9個のskillを選定しました。pstack全体は別途導入済みです。既存の共有skill配置を使い、新しいhook・常時ルール・MCPサービス・カスタムAgentは登録しません。

- `cursor-team-kit`：`control-cli`、`control-ui`、`deslop`、`verify-this`。CLI/UIの実証と、pstackが参照する操作・コード整理の依存を補います。
- `cli-for-agent`：`cli-for-agents`。非対話CLIの設計・レビューに使います。
- `create-plugin`：`create-plugin-scaffold`、`review-plugin-submission`。リポジトリ管理下でのプラグイン作成と、提出前の静的確認に使います。
- `teaching`：`create-learning-path`、`run-learning-retrospective`。学習計画と、実績に基づく進捗の見直しに使います。

MITライセンスとCursorの帰属情報を保持しています。宣言した指示差分で、作業範囲・既存コメント・ユーザーが起動したプロセスを保護し、非対話CLIの入力不足は勝手に対話モードへ移らずエラーにする方針を明記しました。プラグインの作成と有効化も区別します。ブラウザ・端末の操作は現在のホストの規約に従い、今回の導入では実操作や新しいプラグインの公開を行いません。

残る124件は、既存機能との重複、自動記憶やループの方針、未完成の canvas、現在の用途がないホスト・サービス・SDK への依存を理由に見送りました。導入範囲は4プラグインのうち上記のスキルに限ります。第三者サービス112件は有効化せず、既存の接続を保持します。

## Agentごとのskill配布

PiとDeepSeekには、クライアント同期cacheを新たに取り込まず、管理対象のskillを個別リンクで配布します。同じGitリポジトリの別checkoutから明示的に移行する場合は、配布元にするcheckoutで次を実行します。

```sh
python3 -B scripts/sync_agent_skills.py --repo-root "$PWD" --agent pi --migrate-from /absolute/previous-checkout/dotfiles/.agent/skills --dry-run
python3 -B scripts/sync_agent_skills.py --repo-root "$PWD" --agent pi --migrate-from /absolute/previous-checkout/dotfiles/.agent/skills
# DeepSeekの場合は --agent deepseek を指定します。
```

旧checkoutと個人・同期skillのファイルは削除しません。Piでは元の場所への参照を保持するため、旧checkoutを移動・削除する前に、その参照も別途移す必要があります。通常の同期では、未承認の配布元変更やユーザーファイルとの衝突を拒否します。この専用helperはモデル・hook設定を変更しません。

Antigravity の dotfiles-agent マニフェストには、管理対象の入れ子のスキルを明示し、直下の探索で見つかる既存候補も残します。プラグインのルートは実ディレクトリです。配下の参照にはシンボリックリンクを使います。

Grokは `~/.grok/dotfiles-skills` 経由の個別パスを `[skills].paths` に登録します。既存のbundled `docx` は上書きせず、`pptx` を同期cacheから追加することもしません。他の互換経路の候補まで消える一括 `ignore` は設定しません。管理skillを追加したときは配布リストも更新し、`tests/test_skill_distribution.py` で網羅性を確認します。

## Canonical file と管理境界

- [`AGENTS.md`](../AGENTS.md): dotfiles 固有の規約。agent home には配布しません。
- `dotfiles/.agent/AGENTS.md`: 常時読む共通規約。委譲と作業記録は `agent-delegation` と `agent-work-log` を条件付きで参照します。
- `dotfiles/.agent/apps/`: アプリ別設定と hook。
- `dotfiles/.agent/skills/`: local skill と review 済みの vendored skill。
- `dotfiles/.agent/evals/`: Waza evaluation suite。
- `dotfiles/.agent/sync.sh`: 対応する agent home への同期処理。

リポジトリ直下の規約は独立した通常ファイルで、共通規約へのシンボリックリンクは使いません。
一部の展開先は canonical tree を指す symlink です。展開済みファイルは別の
source of truth ではありません。

support matrix、ファイル対応、ignore、hook の挙動は、このリポジトリ全体の
説明より頻繁に変わります。編集前に
[AI agent ディレクトリの README](../dotfiles/.agent/README_JA.md)を確認してください。

## 同期して検証する

```sh
zsh dotfiles/.agent/sync.sh
zsh tests/test_agent_sync.sh
zsh tests/test_agent_support_matrix.sh
```

Agent 関連だけを反映する入口は `zsh main.sh --only agent` です。
`--dry-run` を付けると、秘密値を表示せず配置予定を確認できます。
`zsh dotfiles/.agent/sync.sh --dry-run` も同じ同期処理を使います。

単独の同期コマンドでは、依存パッケージを自動導入しません。
従来の Hermes MCP 依存パッケージも必要な場合は `zsh dotfiles/.agent/sync.sh --install-deps` を使ってください。
この指定は環境を変更し、ネットワークにアクセスする場合があります。`main.sh` の全体セットアップではこの指定が有効です。
設定と秘密情報の反映範囲は[導入ガイド](getting-started_JA.md)を参照してください。

ファイルの同期が成功しても、起動中の agent process が設定を再読込したとは
限りません。対象 client の仕様に応じて再起動または reload し、live config は
別に確認してください。

## Skill と prompt を評価する

Waza の command routing を確認するときは、先に dry-run を使います。

```sh
mise run waza-eval-model -- --agent all --dry-run
```

focused command と suite の構成は `dotfiles/.agent/README_JA.md` に記載しています。
評価結果が示すのは、選択した suite と agent の結果です。sync test や live client
の確認を代替するものではありません。

## 外部 skill の由来と review を保つ

外部 skill は `dotfiles/.agent/skills/upstreams.json` に登録し、
`scripts/agent_skill_upstreams.py` で管理します。upstream の pinned commit、license、
attribution、local overlay、security review、focused validation を残してください。
review 済み tree にファイルを直接上書きして更新しないでください。

```sh
python3 scripts/agent_skill_upstreams.py check
```

## Codex・Antigravity・Pi・DeepSeek Harness・Hermes のアカウント切替

Bash と Zsh で `codex-account`、`agy-account`、`pi-account`、`dsh-account`、`hermes-account` を使えます。Python 3.11 以降が必要です。各アカウントは初回にブラウザーでログインします。`default` で選んだアカウントは次回から通常の `codex`、`agy`、`pi`、`dsh` に適用されます（Hermes はプロファイルを持たないため対象外です）。プロファイル名を直接指定するとそのアカウントで起動し、`--clear` で通常のログインに戻ります。

```sh
codex-account auth-login work
codex-account default work
codex-account list
codex-account work exec "Explain this project"
codex-account default --clear

agy-account auth-login personal
agy-account default personal
agy-account list
agy-account personal --model MODEL
agy-account default --clear
```

各プロファイルの保存先は `${XDG_CONFIG_HOME:-$HOME/.config}/ツール名-account/accounts/プロファイル名/home` です。再ログインには `auth-login PROFILE` を使います。別のアカウントとして登録し直す場合は `auth-login PROFILE --replace` を実行し、確認欄にプロファイル名を入力します。再ログインの前に、同じプロファイルで起動したシェルのセッションを終了してください。

- **Codex** は `CODEX_HOME` を分け、ChatGPT のログイン情報、設定、会話履歴をプロファイルごとに保存します。ユーザーとワークスペースの照合には app-server のアカウント API を使います（Codex 0.173.0 で確認）。T3 Code と連携するには `~/.config/codex-account/` を作成し、その中の `t3-settings.json` を `~/.t3/userdata/settings.json` へのシンボリックリンクにします。設定の保存先を変更している場合はパスを読み替えてください。`codex-account list` で登録済みプロファイルを同期し、`codex-account default PROFILE` で T3 の標準 Codex も切り替わります。新規ログインでも個別プロバイダーが追加されます。`--clear` は T3 の以前の設定を復元します。
- **Antigravity** は agy 1.5.18 以降の個人 Google アカウントに対応します。名前付きで起動した agy とその子プロセスには、専用の `HOME` と XDG ディレクトリを設定します。`~/.gitconfig` などを参照するツールもこのプロファイルの設定を使います。一覧で確認するのは保存済みログインの本人情報です。Google 側で失効した場合は再ログインしてください。同じログインを T3 で使うには、Codex と同じ手順で `agy-account` ディレクトリに `t3-settings.json` へのリンクを作成します。`agy-account list` を実行すると、新しい T3 スレッドで **Antigravity (プロファイル名)** を選べます。各プロバイダーは `agy-account PROFILE acp --stdio` をローカルで起動し、登録済みの本人情報を照合します。以降の新規ログインは自動で同期されます。T3 標準の Antigravity は独自のログインを使います。[T3 のローカル ACP コマンド](https://t3.codes/docs/providers-acp#add-an-agent)
- **Pi** は `pi-account` で使います。専用の `PI_CODING_AGENT_DIR` を作り、`~/.pi/agent` の拡張や設定はリンクで共有し、`auth.json` だけをプロファイルごとに分けます。`settings.json` は既定モデルの選択が書き込まれるため、初回にコピーしてプロファイルごとに持たせます。`pi-account auth-login PROFILE` で Pi が起動するので、`/login` で ChatGPT、Claude、[Google AI Ultra](#google-ai-ultra-で-gemini-を使う) のいずれかを選び、`/quit` で終了します。1 つのプロファイルに登録できるサブスクリプションのログインは 1 つだけです。ChatGPT はトークンに含まれるアカウント ID（Pi の `openai` ログインではユーザー ID）で照合し、Claude は Anthropic の OAuth プロファイル API で照合します。後者は Pi の実機では未確認です。T3 と連携するには、Codex と同じ手順で `pi-account` ディレクトリに `t3-settings.json` へのリンクを作成します。`pi-account list` を実行すると、T3 の Pi ドライバーに **Pi (プロファイル名)** が追加されます。この経路では起動時の照合は行われないため、一覧で状態を確認してください。
- **DeepSeek Harness (dsh)** は `dsh-account` で使います。専用の `DSH_HOME` を作り、`~/.dsh` の内容はリンクで共有し、`.credentials.yaml` だけを分けます。`dsh-account auth-login PROFILE` は `dsh web` を起動するので、Settings で ChatGPT か Claude にログインし、Ctrl-C で終了します。照合には PyYAML が必要です。同じく `dsh-account` ディレクトリに `t3-settings.json` へのリンクを作成すると、T3 では `dsh-account PROFILE --profile acp` をローカルの ACP コマンドとして起動し、登録済みの本人情報を照合します。
- **Hermes Agent** は Hermes 自身の認証プールに複数のログインを持てるため、プロファイルを分けません。`hermes-account auth-login LABEL openai-codex|anthropic` は `hermes auth add` で OAuth ログインを追加し、`hermes-account list` は `hermes auth list` を実行します。`~/.config/hermes-account/t3-settings.json` を T3 の設定ファイルへのシンボリックリンクにしておくと、この 2 つのコマンドで T3 に **Hermes** が 1 つ登録されます。複数ログインの切り替えと上限時の待機は Hermes のローテーション設定に従います。

T3 から直接起動する Pi と Hermes には、T3 の環境にある `ANTHROPIC_API_KEY`、`OPENAI_API_KEY`、`GEMINI_API_KEY`、`GOOGLE_API_KEY` がそのまま渡ります。サブスクリプションだけで使う場合は、T3 の環境にこれらの API キーを置かないでください。

Pi、dsh、Hermes で Claude のサブスクリプションを使う場合は、Anthropic の利用規約で第三者製ツールからのサブスクリプション利用が認められているかを、各自で確認してください。

## Claude Codeをアカウント別に起動する

Claude Code 2.1.261以降が必要です。アカウントごとの固定ディレクトリを `CLAUDE_CONFIG_DIR` に指定し、通常の `auth login` を保存します。[公式認証仕様](https://code.claude.com/docs/en/authentication)はmacOS Keychainもこのディレクトリごとに分離すると説明しており、2.1.261で異なるKeychain項目を参照することを資格情報なしで確認しています。

初回は各コマンドで開くブラウザのアカウントと組織を確認してログインしてください。プロファイル名に使えるのは小文字の英字、数字、ドット、ハイフン、アンダースコアです。

旧版の共有ログインや setup-token は自動移行しません。以前登録したアカウントも一度再登録してください。トークンのコピーは不要です。

```sh
claude-account auth-login personal
claude-account auth-login work
claude-account list
```

ロックが解放されない場合は、管理中のプロセスを確認して終了できます。

```sh
claude-account ps                 # 全プロファイルの PID・親 PID・端末
claude-account ps elyza
claude-account kill elyza --force # elyza の管理プロセスを強制終了
claude-account kill --all --force # 全プロファイルの管理プロセスを強制終了
claude-account --help
claude-account man
```

強制終了は SIGKILL を送り、実行中の処理や未保存の作業を失う可能性があります。通常は `/exit` を使い、強制終了は対象セッションの外にある別ターミナルから実行してください。対象は現在のユーザーのログイン用ロック保持者とその子孫です。通常起動した Claude、ロック保持者から切り離されたプロセス、一覧取得後に起動したプロセスは対象外です。終了後は `ps` で再確認してください。ロックファイルは削除しません。プロセス操作には `python3`・`ps`・`lsof` が必要です。

`claude-account man` はリポジトリの man ページを直接開きます。chezmoi 適用後は `~/.local/share/man/man1/` にも配置され、そのディレクトリが man の検索対象なら `man claude-account` でも開けます。


普段は名前で選択します。別アカウントのsessionを終了する必要はありません。

```sh
claude-account personal --model fable
claude-account work --model fable --dangerously-skip-permissions
```

上限に達したsessionを終了し、そのプロジェクトのディレクトリから、利用枠のある別アカウントで再開します。他のsessionは継続できます。

```sh
claude-account work --resume SESSION_ID --model fable
```

元sessionを開いたまま履歴を分岐する場合は `--fork-session` も指定します。同じsession IDを二つのprocessで同時に更新しないでください。別組織のアカウントでresumeすると、過去の会話やコードもその組織の認証で送信されます。業務データを送ってよいアカウントを選んでください。

認証の更新が必要なときだけ `claude-account auth-login work` を再実行します。そのprofileのsessionが動いている間は再loginを拒否しますが、他profileには影響しません。切替のたびのブラウザloginは不要です。

ログイン成功時は対話画面の初期設定完了も保存します。以前登録したprofileで、認証済みなのに初回ログイン画面が出る場合は、そのprofileのsessionを終了して `claude-account repair work` を実行してください。通常起動と同じ共有設定リンクの確認・整備と、現在の本人情報の照合を行います。その後、profileの状態JSONに初期設定完了フラグだけを補います。再ログインや認証情報・プロジェクトの信頼設定のコピーは行いません。

初回登録でアカウントを間違えた場合は、`claude-account auth-login personal --replace` で紐付けを置き換えます。確認欄に `personal` と入力し、ブラウザで正しいアカウントと組織を選んでください。通常の再loginは別の本人情報への変更を拒否します。`--replace` も、そのprofileのsessionが動いている間は実行できません。キャンセルやlogin失敗では登録情報を維持しますが、Claude本体が保存した認証情報は変わっている場合があります。その場合は再loginしてください。

通常の `claude` で使うアカウントは、次のように選びます。

```sh
claude-account default personal
claude --model fable
claude --resume SESSION_ID --model fable --dangerously-skip-permissions
claude-account default
```

設定は `~/.config/claude-account/default-profile`（`XDG_CONFIG_HOME` 設定時はその配下）に保存します。更新済みのdotfilesシェル設定を読み込んだBash・Zshで有効です。新しいターミナルにも引き継ぎますが、実行中sessionのアカウントは変えません。`claude-account work ...` はデフォルトに関係なく `work` を使います。デフォルト先の認証が無効な場合は停止し、別の認証へ自動切替しません。デフォルトに選んだprofileを `--replace` すると、次回起動から置換後のアカウントを使います。

`claude-account default --clear` でデフォルト指定を解除します。未設定時は従来のClaude本体の認証と引数をそのまま使います。`command claude ...`、実行ファイルの直接起動、シェル関数を読み込まないスクリプトはデフォルト指定の対象外です。デフォルト設定後の認証操作は `claude auth login` ではなく `claude-account auth-login PROFILE` を使ってください。

T3 Code でも同じデフォルトを使うには、次のリンクを一度作成し、`claude-account default PROFILE` を実行します。

```sh
ln -s "$HOME/.t3/userdata/settings.json" "${XDG_CONFIG_HOME:-$HOME/.config}/claude-account/t3-settings.json"
```

プロファイルの選択は T3 Code の標準 Claude プロバイダーの `config.homePath` に保存され、新しいセッションに反映されます。解除には `--clear` を使ってください。

- `claude-account list` は登録済みの各プロファイルを `Claude (プロファイル名)` として T3 に追加します。`login required` のものは無効な状態で登録し、`auth-login` の成功後に有効になります。
- 新規ログインでも自動で追加されます。状態を更新するには一覧を再実行してください。リンクを削除すると連携が止まります。

保存先は `~/.config/claude-account/accounts/PROFILE/` です。`XDG_CONFIG_HOME` を設定した場合はその配下に置きます。

- **個別に管理**　資格情報、アカウント情報、プラグイン、常駐プロセスの状態を分離します。プロファイルのディレクトリは権限700、本人照合用のメールアドレスと組織 ID のハッシュは権限600で保存します。
- **リンクで共有**　`~/.claude` にある `settings.json`、`.mcp.json`、`CLAUDE.md`、skills、hooks、commands、agents、rules、projects が対象です。projects を共有するため、従来の会話も再開できます。

旧共有ログイン、登録ファイル、setup-token は削除しません。

引数は原則そのまま渡しますが、認証を上書きする `--settings`、`--setting-sources`、`--managed-settings` と `--bare` は拒否します。Agent Viewは無効にし、background・cloud・Remote Control起動は対象外です。session内の `/login`・`/logout` を隠し、認証変更は `auth-login` に集約します。

subscription認証の確認は、Fableの利用資格や無料枠の残量の確認とは別です。wrapperはモデルを変更せず、usage creditsも購入・有効化しませんが、アカウント側で有効な追加課金までは禁止しません。追加料金を避ける場合は、Claudeの利用設定でusage creditsを無効にし、Fable専用枠を確認してください。credits要求が出た場合は同意せず、契約・残量・認証状態を確認します。実アカウントでのFable課金・再開は導入後の確認事項です。

CodexBarの監視用登録はwrapperから独立しています。複数アカウントの同時表示には、CodexBar側にアカウントごとのWebセッションを登録し、次で確認します。

```sh
codexbar usage --provider claude --all-accounts --format json --pretty
```

この一覧は `CLAUDE_CONFIG_DIR` を自動探索しません。setup-tokenや短命なOAuth tokenをコピーして同期する仕組みも追加していません。Webセッションの期限切れ時はCodexBar側で更新します。cookieはログイン資格情報なので、Gitやチャットへ貼り付けないでください。[CodexBarの認証・複数アカウント仕様](https://github.com/steipete/CodexBar/blob/v0.56.3/docs/claude.md)も参照してください。`claude-account work /usage` では選択profileの利用状況を直接確認できます。

## 使用量に応じたアカウントの自動選択とウォームアップ

`claude-account`、`codex-account`、`agy-account` は、設定で有効にしたときだけ、使用量とリセット時刻を基に起動するアカウントを選びます。未使用のアカウントに軽いリクエストを送る目的は、5時間枠と週次枠のカウントを先に始めることです。設定ファイルがなければ従来どおり動きます。

`~/.config/agent-account-usage/config.toml`(`XDG_CONFIG_HOME` 設定時はその配下)に、対象のツールと profile を明示します。

```toml
[claude]
profiles = ["elyza", "personal"]
auto_select = true   # 名前なしの claude で profile を自動選択
warmup = true        # 未使用の profile の枠を launchd ジョブで開始

[codex]
profiles = ["work", "personal"]
auto_select = true

[agy]
profiles = ["tatsuki", "satuki"]
warmup = true
```

`profiles` は登録済みの profile だけを受け付けます。未登録の名前、未知のキー、真偽値以外の値は起動時にエラーにします。

### 起動時の選び方

`auto_select = true` のツールは、名前を付けずに起動したとき(`claude`、`codex`、`agy` のシェル関数と `run-default`)に次の順で profile を選び、選んだ理由を標準エラーに1行表示します。`claude-account work` のように名前を指定した起動は、これまでどおりその profile を使います。

1. 5時間枠か週次枠の使用率が90%以上の profile を、その枠のリセットまで除外します。
2. `--resume`・`--continue`(codex は `resume`、agy は `--conversation` も)で再開するときは、前回その会話を実行した profile を使います。Claude は各 profile の `history.jsonl`、Codex は各 profile の `sessions/` で会話 ID を探します。ID がない場合や見つからない場合(agy は常に)は、同じディレクトリで最後に使った profile を使います。
3. 同じディレクトリで実行中の profile、または1時間以内に終了した profile があれば、それを使い続けます。同時に動かす複数の session が system prompt やツール定義の prompt cache を共有できます。
4. 残りの候補からは、週次枠のリセットが最も早い profile を選びます。期限が近い残量から使い切るためです。使用量を取得できず推定しかない profile と、枠が始まっていない profile は後に回します。

全 profile が上限付近のときは、最も早く使えるようになる profile を選びます。起動後の session は途中で別アカウントへ切り替えません。

使用量の取得元は次のとおりです。取得結果は5分間キャッシュし、同時に起動した複数の session は1回の取得を共有します。

- Claude: profile ごとの Keychain 項目にある OAuth アクセストークンで `https://api.anthropic.com/api/oauth/usage` を読みます。トークンの更新は Claude Code に任せ、期限切れのトークンは送信しません。
- Codex: profile の `CODEX_HOME` で `codex app-server` を起動し、`account/rateLimits/read` を読みます。
- Antigravity: 公式の取得手段がないため、このラッパーからの起動とウォームアップの時刻をもとに5時間枠を推定します。T3 Code など他の経路で使った分は推定に入りません。

### 状態を確認する

```sh
claude-account usage            # 各 profile の使用率・リセット時刻・実行中の session と、次に選ばれる profile
claude-account usage --refresh  # キャッシュを無視して再取得
codex-account usage
agy-account warmup --dry-run    # ウォームアップ対象だけを表示
```

### ウォームアップ

`warmup = true` のツールは、nix-darwin の launchd ジョブ `agent-account-usage` が15分ごとにプロファイルを確認します。利用枠が始まっていないプロファイルだけに「OK と返して」というプロンプトを送ります。

- Claude は Haiku を使い、ツールと MCP を無効にします。Codex の推論強度は low です。どちらも会話を保存しません。
- agy は既定モデルの print モードを使います。

同じプロファイルへの送信は1時間に1回までです。手動実行と launchd ジョブが重なると、後から始めた側は何もせず終了します。応答が5分を超えると子プロセスごと停止します。手動実行には `claude-account warmup` を使ってください。

このプロンプトは実際の利用枠をわずかに消費します。Claude では共有の `settings.json` に登録した hook もウォームアップのたびに動きます。ジョブを有効にするには `darwin-rebuild switch` で設定を反映してください。ログは `~/Library/Logs/agent-account-usage.log` に出力します。
