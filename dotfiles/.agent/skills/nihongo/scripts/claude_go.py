"""不自然な言い方（Claude語）の候補を出す。辞書は claude_go.json。

コードブロック、インラインコード、URL、引用行は見ない。
level が fix の物は開発の話だと前後から分かる言い方、look の物は読んで決める言い方。
near が true の規則は、本物の物も指す言葉（棚、枝、控えなど）に使う。同じ文と前後の文にデータや開発の言葉が無い時と、
「」の中がその言葉だけの時は、level を look に下げる。
dev が true の規則は、文書に開発の言葉（ブランチ、API、デプロイなど）が2種類以上ある時だけ使う。
"""
from __future__ import annotations

import json
import os
import re

try:
    from . import trim_commas
except ImportError:
    import trim_commas

_DICT_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "claude_go.json")
_SKIP_RE = re.compile(
    r"`[^`\n]*`"
    r"|https?://[!-~]+"
    r"|「[^「」\n]{0,80}\.[A-Za-z0-9]{1,5}」"
    r"|[^\s「」、。（）]{1,60}\.(?:xlsx|docx|pptx|csv|md|txt|pdf|json|ya?ml|py|js|ts)\b"
)
_DEV_RE = re.compile(
    r"push|プッシュ|コミット|commit|ブランチ|マージ|リポジトリ|\bPR\b|プルリク|デプロイ|\bAPI|\bCI\b|サーバー|環境変数"
    r"|ビルド|main|rebase|検証環境|本番環境|クエリ|マイグレーション|データベース|ステージング|テストコード|関数|ライブラリ|Docker|npm|pip|Python|Node|git|エンドポイント|コンポーネント",
    re.ASCII | re.IGNORECASE,
)
_NEAR_RE = re.compile(
    r"フォルダ|ファイル|データ|コード|ブランチ|マージ|サーバー|設定|スクリプト|本番|環境|テーブル|アプリ|システム|ログ|ツール|バックアップ|プログラム"
    r"|リポジトリ|機能|画面|実装|不具合|更新|リリース|テスト|自動|検査|メモリ|一覧|手順|作業|main|push|commit|API|PR|CI|DB|\.[a-z]{2,4}\b"
    r"|仕様|シート|ドキュメント|議事録|移行|アップロード|ダウンロード|レビュー|集計|検索|バッチ|通知|タスク|優先度|フォーム|クエリ|キャッシュ|バックエンド|フロントエンド"
    r"|計算式|サイト|Markdown|Notion|Slack|Google|Excel|CSV|PDF|GitHub|Git|正答率|モデル|プロンプト|トークン|スクリーンショット|問い合わせ|回答|分析|応答|処理|URL|リンク",
    re.ASCII | re.IGNORECASE,
)
_CHUNK = 2000  # 改行の無い長い行は、この長さごとに分けて探す


def load_rules(path: str = _DICT_PATH) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        rules = json.load(f)
    for rule in rules:
        rule["_re"] = re.compile(rule["pattern"])
        rule["_keep"] = re.compile(rule["keep"]) if rule.get("keep") else None
    return rules


def is_dev_text(text: str) -> bool:
    """開発の言葉が2種類以上あれば、開発の話とみなす。"""
    seen = set()
    for m in _DEV_RE.finditer(text):
        seen.add(m.group(0).lower())
        if len(seen) >= 2:
            return True
    return False


def has_open_fence(text: str) -> bool:
    """閉じていないコードブロックがあるか。"""
    parts = trim_commas.split_fences(text)
    if not parts or not parts[-1][0]:
        return False
    lines = parts[-1][1].rstrip("\r\n").splitlines()
    fence = trim_commas.FENCE_OPEN.match(lines[0]).group(1)
    closing = r"[ \t]{0,3}" + re.escape(fence[0]) + "{" + str(len(fence)) + r",}[ \t]*"
    return len(lines) < 2 or not re.fullmatch(closing, lines[-1])


def _sentences(line: str):
    for m in re.finditer(r"[^。！？]+", line):
        text = m.group(0)
        for start in range(0, len(text), _CHUNK):
            yield text[start:start + _CHUNK]


def find(text: str, rules: list[dict] | None = None) -> list[dict]:
    """候補を [{line, text, say, level}] で返す。line は1始まり。"""
    rules = load_rules() if rules is None else rules
    if not is_dev_text(text):
        rules = [rule for rule in rules if not rule.get("dev")]
    hits: list[dict] = []
    number = 0
    for is_code, part in trim_commas.split_fences(text):
        for line in part.splitlines():
            number += 1
            if is_code or line.lstrip().startswith(">"):
                continue
            # 位置を保つため、見ない所は同じ長さの空白に替える
            pieces = (line[i:i + _CHUNK] for i in range(0, len(line), _CHUNK))
            target = "".join(_SKIP_RE.sub(lambda m: " " * len(m.group(0)), piece) for piece in pieces)
            sentences = list(_sentences(target))
            for index, sentence in enumerate(sentences):
                around = " ".join(sentences[max(0, index - 1):index] + sentences[index + 1:index + 2])
                taken = bytearray(len(sentence))
                for rule in rules:
                    if rule["_keep"] and rule["_keep"].search(sentence):
                        continue
                    for m in rule["_re"].finditer(sentence):
                        if any(taken[m.start():m.end()]):
                            continue
                        taken[m.start():m.end()] = b"\x01" * (m.end() - m.start())
                        level = rule["level"]
                        # 「」の中がその言葉だけなら、言葉そのものの話なので止めない
                        # 「確かめる」のような短い引用と、「版→バージョン」のような言い換えの説明も同じ
                        opened = sentence.rfind("「", 0, m.start() + 1)
                        closed = sentence.find("」", m.end())
                        named = (opened >= 0 and closed >= 0 and closed - opened <= 10 and "」" not in sentence[opened:m.start()]) \
                            or bool(re.match(r"[ぁ-ん]{0,3}」?\s*(?:→|->|⇒)", sentence[m.end():m.end() + 8])) \
                            or bool(re.search(r"[×✕✗→⇒]\s*「?$|(?:×|✕)[^。（）()]{0,12}[、・]$", sentence[max(0, m.start() - 16):m.start()]))
                        rest = sentence[:m.start()] + " " + sentence[m.end():]
                        if named or (rule.get("near") and not (_NEAR_RE.search(rest) or _NEAR_RE.search(around))):
                            level = "look"
                        hits.append({"line": number, "text": m.group(0), "say": rule["say"], "level": level})
    return hits
