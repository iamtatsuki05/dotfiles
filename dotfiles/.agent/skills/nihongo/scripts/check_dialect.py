"""Claudeの文に出やすい和語・帳簿語を、3つの条件に分けて探す（AIは呼ばない）。

unconditional：いつも探す。context_gated：ITや文書の話の時、または場面が work・formal・tech の時だけ。
report_verb：場面が work・formal・tech の時だけ。casual では探さない。
コードブロック、インラインコード、引用行、URLは見ない。書き換えはせず、候補と標準的な言葉を返す。
"""
from __future__ import annotations

import re
from dataclasses import dataclass

try:
    from . import claude_go
except ImportError:
    import claude_go

FORMAL_SCENES = {"work", "formal", "tech", "b2b", "public"}
_IT_RE = re.compile(r"ファイル|フォルダ|設定|コード|Git|API|ツール|リリース|サーバー|データ|スクリプト|アプリ|テスト|ブランチ|バックアップ|不具合|更新", re.I)


@dataclass(frozen=True)
class DialectRule:
    id: str
    tier: str
    pattern: re.Pattern[str]
    allow_patterns: tuple[re.Pattern[str], ...]
    suggestion: str


def _rule(tier: str, word: str, suggestion: str, allow: str = "", pattern: str = "") -> DialectRule:
    return DialectRule(word, tier, re.compile(pattern or word), tuple(re.compile(a) for a in allow.split()), suggestion)


_U, _C, _V = "unconditional", "context_gated", "report_verb"
RULES = (
    _rule(_U, "棚", "フォルダ", "本棚|戸棚|棚卸し|棚上げ|食器棚|商品棚 (?:店|商品|売り場|倉庫|家具|台所)[^。]*棚"),
    _rule(_U, "枝", "ブランチ", "小枝|枝豆|枝分かれ|枝葉|枝毛 (?:木|庭|桜|剪定|幹)[^。]*枝 枝[^。]*(?:木|庭|剪定|葉)"),
    _rule(_U, "写し", "コピー", "書き写し|引き写し|写し出|生き写し (?:住民票|証明書|免許|戸籍|書類)[^。]*写し"),
    _rule(_U, "控え", "バックアップ", "控えめ|控え室|差し控え|控えて|控える|控えた|控えま (?:申込|領収|伝票|予約|受付)[^。]*控え"),
    _rule(_U, "道具", "ツール", "道具箱|大道具|小道具 (?:料理|掃除|釣り|工具|画材|台所|スポーツ|園芸)[^。]*道具"),
    _rule(_U, "確かめ", "確認", "味を確かめ|気持ちを確かめ"),
    _rule(_U, "直し", "修正", "手直し|見直し|やり直し|書き直し|作り直し|言い直し|仕切り直し|立て直し|お直し|し直し|り直し", r"直し(?=[をがはのも、。]|$)"),
    _rule(_U, "置き場", "保存先", "(?:自転車|ゴミ|ごみ|荷物|傘|車|バイク|資材)置き場 置き場所"),
    _rule(_U, "見張り", "監視", "(?:警備|夜|店)[^。]*見張り"),
    _rule(_U, "出どころ", "出典、情報元"),
    _rule(_C, "版", "バージョン", r"[A-Za-z0-9]+版|[一-龠ァ-ヶー]+版|版画|版権|版元", r"(?<![一-龠ァ-ヶーA-Za-z0-9])版|(?:新しい|古い|前の|元の|今の|この|その|た)版"),
    _rule(_C, "正本", "元のファイル、原本", "(?:契約書|戸籍|判決|公正証書)[^。]*正本"),
    _rule(_C, "台帳", "一覧、管理表", "顧客台帳|売上台帳|資産台帳"),
    _rule(_C, "入口", "最初の画面、目次", "(?:正面|建物|駅|店|会場|北|南|東|西|裏)[^。]{0,6}入口"),
    _rule(_C, "段目", "ステップ", "階段|[一二三]段目の(?:棚|引き出し)", r"[0-9０-９一二三四五最初の]段目"),
    _rule(_C, "効く", "反映される、機能する", "薬|痛み|冷房|暖房|エアコン|ブレーキ|融通|鼻", r"効(?:く|いて|いた|かな|きま)"),
    _rule(_C, "材料", "元データ、情報", "料理|判断材料|建築|原材料|食材|好材料"),
    _rule(_C, "見本", "サンプル、例", "見本市|見本帳"),
    *(_rule(_V, f"{a}ます", b, "", rf"(?<![見手書言仕立]){a}(?:ます|ました|て(?:い|おき)ま)" + ("|" + a[:-1] + "って(?:い|おき)ま" if a == "作り" else ""))
      for a, b in (("直し", "修正します"), ("作り", "作成します"), ("比べ", "比較します"), ("変え", "変更します"), ("入れ", "追加します"), ("始め", "開始します"))),
)


def find(text: str, scene: str | None = None) -> list[dict]:
    formal = scene in FORMAL_SCENES
    gated = formal or (scene != "casual" and len({m.group(0).lower() for m in _IT_RE.finditer(text)}) >= 2)
    active = [r for r in RULES if r.tier == _U or (r.tier == _C and gated) or (r.tier == _V and formal)]
    tiers = {_U: "Tier1", _C: "Tier2", _V: "Tier3"}
    hits: list[dict] = []
    for rule in active:
        # allow は文ごとに見る。1つの文に両方ある時は、見逃す方を選ぶ
        spec = [{"_re": rule.pattern, "_keep": None, "say": rule.suggestion, "level": "fix"}]
        if rule.allow_patterns:
            spec[0]["_keep"] = re.compile("|".join(p.pattern for p in rule.allow_patterns))
        hits += [{**h, "tier": tiers[rule.tier]} for h in claude_go.find(text, spec)]
    return sorted(hits, key=lambda h: h["line"])


def added(orig: str, draft: str, scene: str | None = None) -> list[str]:
    """原文より増えた候補だけを返す。本人が使った言葉は挙げない。"""
    out = []
    for h in find(draft, scene):
        if draft.count(h["text"]) > orig.count(h["text"]):
            out.append(f"[Claude方言/{h['tier']}] 「{h['text']}」→「{h['say']}」を検討")
    return list(dict.fromkeys(out))
