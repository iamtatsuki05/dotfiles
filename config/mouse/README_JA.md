# SteerMouse の設定

[<img src="../../docs/assets/home.svg" width="20" height="20" alt="" align="absmiddle"> dotfiles](../../README_JA.md) / [文書一覧](../../docs/README_JA.md) · [English](README.md)

`steermouse/Device.smsetting`は、登録した全デバイスの設定本体です。
このディレクトリの`.smsetting_dev`は、手動で取り込むためのデバイス別
エクスポートです。設定本体を変更しても、エクスポートは自動更新されません。

macOS のセットアップでは `~/Library/Application Support/SteerMouse & CursorSense` から、
このリポジトリの `config/mouse/steermouse/` にディレクトリ単位でリンクします。
保存時に `Device.smsetting` が置き換わっても、書き込み先はリポジトリ内です。
SteerMouse での変更は Git の差分に現れます。コミットとプッシュは手動で行ってください。

> [!WARNING]
> このリポジトリは公開されています。設定本体はバイナリのため、Git の差分では内容を確認できません。
> 公開前に SteerMouse でボタンの割り当てを開き、非公開の文字列、コマンド、URL が含まれていないか確認してください。

## セットアップ

```sh
bash scripts/setup_steermouse.sh --dry-run
bash scripts/setup_steermouse.sh
# miseのタスクを展開済みなら、次のコマンドでも実行できます。
mise run steermouse-setup
```

`features.macos=true`の場合、`zsh main.sh --profile full`と
`zsh main.sh --only config --profile full`からも実行されます。
CLI profileとLinuxでは適用しません。`--only config --dry-run`では確認のみ行います。

適用前に、SteerMouseとCursorSenseを常駐Managerも含めて終了してください。
スクリプトはアプリを停止しません。別の場所へのリンク、内容が異なる既存設定、
追加ファイルがあるフォルダは置き換えず、エラーで停止します。
これらは先に保全し、差分を整理してください。現在のデバイス設定を採用する場合は、
アプリの停止中に実環境の`Device.smsetting`を`config/mouse/steermouse/`へコピーし、
Git差分を確認してから再実行します。

内容が一致する既存ディレクトリは、
`~/Library/Application Support/SteerMouse-backup.*/settings`という一意な場所へ
丸ごと退避してからリンクします。確認が済むまではバックアップを残してください。
適用後は、[公式FAQ](https://plentycom.jp/inc/faq.php?style=j&type=sm)に従い、
SteerMouseを開いて「デバイス」タブの「再設定」を押してください。

移動・削除しないcheckoutから実行してください。checkoutを削除するとリンクが切れます。
既存のリンクを別のworktreeへ張り替える操作も、スクリプトは拒否します。
設定フォルダはCursorSenseと共用です。`~/Library/Preferences`のライセンス設定は管理しません。

## 元に戻す

1. アプリと常駐 Manager を終了してください。
2. 設定先が管理対象のシンボリックリンクであることを確認し、**リンクだけ**を削除します。
3. 直近の変更を残すには、リポジトリの `steermouse/` を元の場所に実ディレクトリとしてコピーします。セットアップ前の状態に戻す場合は、退避先の `settings` を戻してください。
4. SteerMouse を開き、「再設定」を押します。
