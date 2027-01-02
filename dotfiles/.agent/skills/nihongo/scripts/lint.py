"""書いた文を1つだけ読み、直訳の言葉・相手に合わない敬語・読みにくい文・抜けた事実を探す（AIは呼ばない）。

調べる物は4種類。
言葉：開発の話の「枝」、仕事の報告の「正本」など、前後の文から用語だと分かる物。規則は lint_rules.json と claude_go.json。
距離感：scene で相手を指定した時に、丁寧すぎる言葉とくだけすぎた言葉。
読みやすさ：読点の多さ、文の長さ、同じ文末の連続、箇条書きの形のずれ。
事実：元の文（orig）を渡した時に、消えた数字・曜日・URL・コード・未確認の断り。

結果は「止める物」（level が fix）と「候補」（look）に分ける。フックが止めるのは fix だけ。書き換えはしない。
フック：保存・投稿の前（PreToolUse）と返事の終わり（Stop）で、同じ文を止めるのは最大2回。2回目は事実が消えた時だけ。
"""
from __future__ import annotations

import functools
import hashlib
import json
import os
import re
import stat
import tempfile
import time
from collections import Counter

try:
    from . import check_meaning, claude_go, trim_commas
except ImportError:
    import check_meaning
    import claude_go
    import trim_commas

_HERE = os.path.dirname(os.path.abspath(__file__))
_WORK_RE = re.compile(
    r"ファイル|フォルダ|テスト|試験|設定|不具合|エラー|バグ|アプリ|プログラム|コード|データ|資料|文書|スライド|スキル|ルール|トークン"
    r"|バックアップ|集計|原稿|画面|ページ|リンク|更新|保存|実行|検証|未確認|対応|承認|締切|メモリ|ログ|フック|システム|サイト|シート"
    r"|push|プッシュ|commit|コミット|ブランチ|マージ|リポジトリ|デプロイ|ビルド|サーバー|本番|(?<![A-Za-z])(?:PR|CI|API|DB)(?![A-Za-z])"
    r"|公開|移行|項目|件数|分類|自動|修正|調査|会議|議題|アンケート|フォーム|通知|アドレス|経費|明細|領収書|勉強会|案内文|進行表|申し込み|規約|広告|予算|売上|計画|契約|予約|録音|台本|担当者|管理者|メール|[A-Za-z0-9_-]+\.(?:md|json|py|js|ts|csv|pdf|xlsx)")
_TALK_RE = re.compile(r"(?:よ|ね|よね|かな|けど)[。！!？?]*(?=\n|$)", re.M)
_REPORT_RE = re.compile(r"ました|ません|ています|済みです|未確認です|見込みです|予定です")

# ---- 距離感 ----
_LAUGH = (("(?<=[ぁ-んァ-ヶ一-龠])っす(?=[。！!？?、\\s]|$)", "です・ます", "fix"), ("(?<=[ぁ-んァ-ヶ一-龠。！!？?])[wｗ]+(?=[。、\\s]|$)", "削除", "fix"),
          ("[\U0001F300-\U0001FAFF]", "相手が使っていなければ削除", "look"))
_CASUAL = _LAUGH + (
    (r"(?:なん|ん)だけど|(?:なん|ん|た|る|い)だよ(?:ね)?(?=[、\s]|$)|[たるい]よ(?:ね)?(?=[。！!？?\s]|$)|じゃん", "です・ます", "fix"),
    (r"(?:て|で)(?:くれる|もらえる|くれない|もらえない)$", "「〜していただけますか」", "fix"),
    (r"(?:て|で)もらえると(?:助か|うれし|嬉し)", "「〜していただけると助かります」", "fix"),
    (r"さくっと|ざっくり|サクッと|ちゃちゃっと|めっちゃ|めちゃ(?=[ぁ-んァ-ヶ一-龠])|やばい|ヤバい|無理ゲー|ぶっちゃけ|(?<!はん)ガチ(?=[でな])|マジ(?=[でな])", "普段の丁寧な言葉", "fix"),
    (r"オッケー|(?:て|で)?おきますね?っ|送っときます|(?:し|っ|い|き)ちゃい(?:ます|まし)|ちょうだい|いけますか|よろしくです", "普段の丁寧な言葉", "fix"),
    (r"全然(?:いい|大丈夫|OK|相談|あり)|きつかったら|相談(?:に)?乗ります", "「ご相談ください」など", "look"))
_ORG = (("御中", "「〇〇様」か宛名なし", "fix"), ("平素(?:は|より)", "名乗りと用件から始める", "fix"), ("ご査収", "「ご確認ください」", "fix"),
        ("貴社|貴院|貴店", "「そちら」か名前", "look"))
_STIFF = ((r"謹んで|幸甚|ご高覧|ご高配|弊方|時下|ご清[栄祥]|賜(?:り|る|れ|っ|わ)|拝啓|敬具|の儀(?:につき|は)|当該|企図|脱落|新規導入", "です・ますの普段の言葉", "fix"),
          (r"(?:の|水漏れ|不具合|異音)事象(?:が|は|を)", "起きている事をそのまま書く", "fix"), (r"において[^。]{0,15}(?:発生|実施)", "「〜で〜しています」", "look"),
          (r"を?実施いたし(?:まし|ます)", "「〜しました」", "look"), (r"次第でござい?ます|申し上げておる", "「〜です」「〜しています」", "fix"))
_STORE = (("お世話になって(?:おり|い)ます", "名乗りと予約の情報から始める", "fix"), ("何卒", "「よろしくお願いします」。お詫びや交渉なら可", "look"),
          ("存じます", "「思います」か削除", "look"), ("させていただきたく", "「〜したいです」「〜をお願いします」", "look"))
_FRIEND = tuple((p, "友達や家族への普段の言い方", "fix") for p in (
    "お世話になって(?:おり|い)ます", "恐れ入りますが", "何卒", "幸いです", "存じます", "承知(?:いた)?しました", "つきましては", "ご検討", "ご希望", "申し上げ",
    "見込んでおります", "ご共有", "精査", "差し上げ", "ご足労", "(?<!ありがとう)(?<!おめでとう)ございます|いたします"))
SCENES = {
    "b2b": _CASUAL + (_STIFF[-1],), "formal": _CASUAL, "public": _LAUGH,
    "customer": _ORG + _STORE + _STIFF + _CASUAL,
    "senior": _ORG + _STIFF + _CASUAL,
    "work": _ORG + _STIFF[:1] + (("存じます", "「思います」", "look"), ("させていただきたく", "「〜します」「〜したいです」", "look")),
    "casual": _FRIEND + _STIFF[:1],
}
_SHOP_RE = re.compile(r"(?:歯科|医院|クリニック|病院|診療所|整体院|接骨院|美容室|美容院|居酒屋|食堂|レストラン|カフェ|旅館|サロン|鮨|寿司|焼肉)[^\n。]{0,12}?[ 　]*御中")
_VISIT_RE = re.compile(r"予約|受診|診察|診療|通院|来店|来院|席|名様?で|施術")
_BUSINESS_RE = re.compile(r"請求|契約|見積|納品|取引|求人|応募|採用|弊社|当社|提案|営業|申請")

# ---- 読みやすさ ----
_BULLET_RE = re.compile(r"^\s*(?:[-*・●]|[0-9０-９]{1,2}[.．)）])\s*(.+)$")
_LABEL_SENTENCE_RE = re.compile(r"^(?:\*\*)?[^：\n]{1,14}(?:\*\*)?[：:]\s*.{16,}(?:です|ます|ました|ません|である|した|する|ない)。?$")
_DASH_RE = re.compile(r"[—―─]{2,}|(?<=[ぁ-んァ-ヶ一-龠、。）)」』])\s*[—―]\s*(?=[ぁ-んァ-ヶ一-龠（「『])")
_EMPTY_PHRASE_RE = re.compile(r"正面から(?:扱|向き合|見|書|立|回収)|深掘り(?:す|し|でき)|言語化(?:す|し|でき)|多角的に|に他ならない")
_AI_COPY_RE = re.compile(r"次世代の[^。、\n]{1,14}を|を再定義(?:す|し)|シームレス(?:な|に)|圧倒的な(?:体験|生産性|スピード|効率)|続行してもよろしいですか")
_PARTICLE_END_RE = re.compile(r"(?:[はがをにへでとも]|から|まで|より|の|く|て|り|し|ば|ら)$")

_ADVICE = "1語だけを替えず、その文を意味から書き直してください。数字、名前、条件、未確認の範囲は変えません。引用や固有の名前なら、そのままで構いません。"
# 本物の物も指すが、AIが仕事の報告でたとえに使う事が多い言葉。前後から決められない時は、書いた本人に判断させる
_ASK_RE = re.compile(r"枝|棚|札|箱|束|物置|物差し|ものさし|見張|門番|関門|手当て|出どころ|出処|突き?合わせ|置き場|置場|控え|写し|受け口|題$|直し|正本|版|段目|土台|型$|静かに|黙って"
                     r"|当て直|組み直|道順|下見|決まり|台本|持ち主|台帳|見本|知らせ|掘|拾|倒|穴|住|運|約束|伏せ|効|接地|解像度|握|踏|赤|緑|倉庫|原料|輸出|沈黙|(?:^|[^一-龠])口|窓|手触り|引き継ぎ")
_ASK_ADVICE = "次の言葉は、たとえや直訳で使った時だけ書き直してください。本物の物や普段の意味なら、そのままで構いません："
_TEXT_KEYS = ("content", "new_string", "text", "body", "message", "markdown")
_DOC_EXT = (".md", ".txt", ".tex")  # 保存の前に検査する文書の種類
_POST_RE = re.compile(r"(?:post|send|reply|create|update|add)\w*(?:message|comment|reply|draft|page|doc)", re.I)
_UNSURE_RE = re.compile(r"未確認|未検証|(?:確認|検証|テスト)(?:は|が)?(?:でき|し)て(?:い)?(?:ません|ない)|まだ(?:確認|試し|検証)|試して(?:い)?(?:ません|ない)")

# 数字に付く単位。「人」と「名」のように、書き方だけが違う物は同じ単位として比べる
_UNIT = (r"(?:[ \t]*(?:[かヶカヵケ箇]月|時間|日間|週間|年間|分間|秒間|文字|パーセント|°C|(?:[KMGTPEZY]i?B|ms|px|mg|kg|km|cm|mm|ml|mL|[gmLt])(?![A-Za-z])"
         r"|[%件時分秒日週月年人名円万億個枚回章字倍行歳才台本杯冊部点割階番位度℃]))")
_NUMBER_RE = re.compile(rf"[0-9]+月[0-9]+日|[0-9]+時[0-9]+分|[0-9]+(?:[.,:/][0-9]+)*{_UNIT}?")
# 一覧に無い単位（15箱 の「箱」など）が付いた数字も、裸の数字とは区別する
_VALUE_RE = re.compile(rf"([0-9]+(?:[.,][0-9]+)*)({_UNIT}|[一-龥々ァ-ヴA-Za-z])?")
_SAME_UNIT = {"名": "人", "文字": "字", "才": "歳", "パーセント": "%", "°C": "℃", "日間": "日", "週間": "週", "年間": "年", "分間": "分", "秒間": "秒",
              **{x + "月": "か月" for x in "ヶカヵケ箇"}}


def is_report(text: str) -> bool:
    """仕事の報告か。仕事の言葉が2種類以上あり（長い文では500字に1つ以上）、結果や状態を述べている。会話の書き起こしは除く。"""
    if len(_TALK_RE.findall(text)) >= 3:
        return False
    found = [m.group(0) for m in _WORK_RE.finditer(text)]
    return bool(_REPORT_RE.search(text)) and len(set(found)) >= 2 and len(found) * 500 >= len(text)


def _is_work(text: str) -> bool:
    return len(_TALK_RE.findall(text)) < 3 and bool(_REPORT_RE.search(text) and _WORK_RE.search(text))


def _own_words() -> list[dict]:
    """本人が ~/.nihongo/words.json に足した言葉。読めなければ使わない。"""
    path = os.path.expanduser("~/.nihongo/words.json")
    try:
        return claude_go.load_rules(path) if os.path.isfile(path) else []
    except (OSError, ValueError, KeyError, re.error):
        return []


@functools.lru_cache(maxsize=None)
def _rules() -> tuple[dict, ...]:
    """規則は1回だけ読む。"""
    return tuple(r for name in ("lint_rules.json", "ng_rules.json") for r in claude_go.load_rules(os.path.join(_HERE, name)))


def _is_doc(text: str) -> bool:
    """保存する文書が仕事の文書か。「ました」が無い計画書や手順書も含める。会話の書き起こしは除く。"""
    return len(_TALK_RE.findall(text)) < 3 and len({m.group(0) for m in _WORK_RE.finditer(text)}) >= 2


def word_hits(text: str, doc: bool = False) -> list[dict]:
    """doc が真の時（.md や .txt への保存）は、常体の計画書や手順書も仕事の報告と同じ規則で調べる。"""
    hits = claude_go.find(text, claude_go.load_rules()) if claude_go.is_dev_text(text) else []
    report = is_report(text) or (doc and _is_doc(text))
    # always はいつでも、work は仕事の話が少しでもあれば、report は仕事の報告だと分かる時だけ使う
    active = {"always", "work", "report"} if report else {"always", "work"} if _is_work(text) else {"always"}
    # near の規則は、同じ文にデータや開発の言葉がある時だけ止めるので、短い返事でも使う
    # ng_rules.json はNGワード辞書を規則にした物。min がある規則は、その回数以上使った時だけ候補にする
    rules = [r for r in _rules() if r["when"] in active or r.get("near")]
    hits += claude_go.find(text, [r for r in rules if "min" not in r] + (_own_words() if report else []))
    for rule in (r for r in rules if "min" in r):
        found = claude_go.find(text, [rule])
        hits += found if len(found) >= rule["min"] else []
    seen: set[tuple] = set()
    return [h for h in sorted(hits, key=lambda h: h["line"])
            if (h["line"], h["text"]) not in seen and not seen.add((h["line"], h["text"]))]


def distance_hits(text: str, scene: str) -> list[dict]:
    """相手に合わない言葉。「」の中は人の言葉の引用なので見ない。"""
    rules = [{"_re": re.compile(p), "_keep": None, "say": say, "level": level} for p, say, level in SCENES[scene]]
    return claude_go.find(re.sub(r"「[^「」\n]*」", lambda m: "　" * len(m.group(0)), text), rules)


def _shop_hits(text: str) -> list[dict]:
    """相手の指定が無くても分かる間違い：予約や受診の連絡で、店や病院に「御中」を付けた物。"""
    m = _SHOP_RE.search(text)
    if not m or not _VISIT_RE.search(text) or _BUSINESS_RE.search(text):
        return []
    return [{"line": text.count("\n", 0, m.start()) + 1, "text": "御中", "say": "「〇〇様」か宛名なし（予約する客からの連絡のため）", "level": "fix"}]


def _prose_lines(text: str):
    """コードブロックと引用行を除いた行を (行番号, 行) で返す。"""
    number = 0
    for is_code, part in trim_commas.split_fences(text):
        for line in part.splitlines():
            number += 1
            if not is_code and not line.lstrip().startswith((">", "|")):
                yield number, line


def _bullet_shape(body: str) -> str:
    body = re.sub(r"[*`]", "", body).rstrip("。 　")
    if re.search(r"[？?]$", body):
        return "問い"
    return "文" if re.search(r"(?:です|ます|ません|ました|ください|でした|である|する|した|ない)$", body) else "語"


def readability_hits(text: str) -> list[dict]:
    hits: list[dict] = []

    def add(line: int, quote: str, say: str, level: str = "look") -> None:
        hits.append({"line": line, "text": quote if len(quote) <= 40 else quote[:38] + "…", "say": say, "level": level})

    endings: list[tuple[int, str, str]] = []
    bullets: list[tuple[int, str, str]] = []
    first = True

    def close_bullets() -> None:
        shapes = Counter(s for _, _, s in bullets)
        if len(bullets) >= 3 and len(shapes) > 1:
            main = shapes.most_common(1)[0][0]
            for n, body, shape in bullets:
                if shape != main:
                    add(n, body, f"ほかの行と同じ形にそろえる（多くの行は「{main}」）")
        labeled = [(n, body) for n, body, _ in bullets if _LABEL_SENTENCE_RE.match(body.strip())]
        if len(labeled) >= 3:
            add(labeled[0][0], labeled[0][1], "「項目：説明文」の箇条書きが続いている。因果や経緯は地の文でつなぐ")
        bullets.clear()

    for number, line in _prose_lines(text):
        item = _BULLET_RE.match(line)
        if item:
            bullets.append((number, item.group(1), _bullet_shape(item.group(1))))
            body = item.group(1)
        else:
            if line.strip():
                close_bullets()
            body = line
        if line.lstrip().startswith("#"):
            if _DASH_RE.search(re.sub(r"`[^`\n]*`", " ", line)):
                add(number, line.lstrip("# ").strip(), "見出しの区切り線やダッシュを外し、自然な1句にする")
            continue
        plain_line = re.sub(r"「[^「」\n]*」|`[^`\n]*`", lambda q: "○" * len(q.group(0)), body)
        if _DASH_RE.search(plain_line):
            add(number, body.strip(), "ダッシュは括弧（）にするか、句点で2文に分ける")
        em = _EMPTY_PHRASE_RE.search(plain_line)
        if em:
            add(number, em.group(0), "中身を具体的に書く（姿勢の宣言や空虚な強調を避ける）")
        ac = _AI_COPY_RE.search(plain_line)
        if ac:
            add(number, ac.group(0), "具体的な動作や変化に書き換える（AI製サイト・UIに多い定型表現）")
        for m in re.finditer(r"[^。！？!?]+[。！？!?]?", plain_line):
            shown = body[m.start():m.end()].strip()
            sentence = m.group(0).strip()
            if len(sentence) < 8:
                continue
            parts = sentence.rstrip("。！？!?").split("、")
            loose = sum(bool(_PARTICLE_END_RE.search(p)) for p in parts[:-1])
            if len(parts) >= 5 and len(sentence) <= 8 * (len(parts) - 1) and loose * 2 >= len(parts) - 1:
                add(number, shown, "読点が多すぎる。読み違える所だけに残し、2つの文に分ける", "fix")
            elif len(parts) >= 6 and loose * 2 >= len(parts) - 1:
                add(number, shown, "読点が多い。文を分けるか、語順を変える")
            elif re.search(r"を、(?!「)", sentence) and len(sentence) < 40:
                add(number, shown, "「を」の後の読点は外す")
            if len(sentence) > 100:
                add(number, shown, f"1文が{len(sentence)}字。言いたい事ごとに分ける")
            elif first and len(sentence) > 80:
                add(number, shown, f"最初の文が{len(sentence)}字。答えか用件だけにする")
            first = False
            if not item and sentence.endswith("。"):
                endings.append((number, shown, re.sub(r".*(?=.{4}。$)", "", sentence)))
    close_bullets()
    run = 1
    for i in range(1, len(endings) + 1):
        if i < len(endings) and endings[i][2] == endings[i - 1][2]:
            run += 1
            continue
        if run >= 4:
            add(endings[i - 1][0], endings[i - 1][1], f"「{endings[i - 1][2]}」で終わる文が{run}つ続く。つなげるか、並べ方を変える")
        run = 1
    return hits


_LABEL_RE = re.compile(r"[A-ZＡ-Ｚ]案|案[0-9０-９A-ZＡ-Ｚ]|(?<![A-Za-z0-9#/._$-])(?!A[3-5]|B[45]|M[1-4]|H[1-6]|P[0-9]|Q[1-4]|V[0-9])[A-Z][0-9]{1,2}(?![A-Za-z0-9.%:/-])")


def label_hits(text: str) -> list[dict]:
    """作業中に付けた呼び名（A案、W3 など）が、説明の無いまま出てくる所。説明が1回でもあれば止めない。"""
    hits: list[dict] = []
    first: dict[str, int] = {}
    known: set[str] = set()
    for number, line in _prose_lines(text):
        plain = re.sub(r"`[^`\n]*`", " ", line)
        for m in _LABEL_RE.finditer(plain):
            label = m.group(0)
            before, after = plain[max(0, m.start() - 2):m.start()], plain[m.end():m.end() + 3]
            head = not plain[:m.start()].strip(" 　-*・|#0123456789.）)")
            if (re.match(r"\**\s*(?:[（(＝=：:|｜]|は「|とは|は、?[^。]{2,}(?:案|形|物|方法|条件)です)", after) or re.search(r"[（(＝=「]\**$", before)
                    or (head and re.match(r"\**\s*[：:　 |]", after))):
                known.add(label)
            first.setdefault(label, number)
    for label, number in first.items():
        if label not in known:
            hits.append({"line": number, "text": label, "say": "何の事かを書く（作業中に付けた呼び名は、読む人には通じない）", "level": "look"})
    return hits


def _values(text: str) -> list[tuple[str, str]]:
    """数字と単位の組。単位が無ければ空。"""
    return [(n, _SAME_UNIT.get(u.strip(), u.strip())) for n, u in _VALUE_RE.findall(text)]


def _lost_numbers(a: str, b: str) -> list[str]:
    """a にあって b に無い数字。単位付きの数字は単位も合う物だけを同じとみなし、15時 が 15件 に隠れないようにする。
    10時〜15時 → 10〜15時 のように単位を省いた時は、裸の数字が元の文より増えているので、残っているとみなす。"""
    va, vb = Counter(_values(a)), Counter(_values(b))
    digits = set(re.findall(r"[0-9]+", b))

    def kept(n: str, u: str) -> bool:
        if not u:
            return set(re.findall(r"[0-9]+", n)) <= digits
        return (n, u) in vb or vb[n, ""] > va[n, ""]
    return [x for x in dict.fromkeys(_NUMBER_RE.findall(a)) if not all(kept(n, u) for n, u in _values(x))]


def lost_facts(orig: str, draft: str, ignore: tuple[str, ...] = ()) -> list[str]:
    """元の文にあり、書き直した文に無い数字・曜日・URL・コード・未確認の断り。同じ数字は1つ残っていればよい。"""
    a, b = check_meaning.norm(orig), check_meaning.norm(draft)
    for word in ignore:
        a = a.replace(check_meaning.norm(word), "　")
    lost = []
    for pattern in (check_meaning.URL, check_meaning.CODE):
        lost += [x for x in dict.fromkeys(pattern.findall(a)) if x not in b]
        a, b = pattern.sub("　", a), pattern.sub("　", b)
    lost += _lost_numbers(a, b)
    days = {re.sub(r"[()曜日]", "", x) or "日" for x in check_meaning.WEEK.findall(b)}
    lost += [x for x in dict.fromkeys(check_meaning.WEEK.findall(a)) if (re.sub(r"[()曜日]", "", x) or "日") not in days]
    if _UNSURE_RE.search(a) and not _UNSURE_RE.search(b):
        lost.append("未確認の断り")
    return lost


def check(text: str, scene: str | None = None, orig: str | None = None, doc: bool = False) -> list[dict]:
    """全部の検査。[{line, text, say, level, kind}] を返す。level が fix の物だけが「止める物」。"""
    out = [{**h, "kind": "言葉"} for h in word_hits(text, doc)]
    out += [{**h, "kind": "距離感"} for h in (distance_hits(text, scene) if scene else _shop_hits(text))]
    out += [{**h, "kind": "読みやすさ"} for h in readability_hits(text)]
    out += [{**h, "kind": "呼び名"} for h in label_hits(text)]
    if orig is not None:
        out += [{"line": 0, "text": x, "say": "元の文にある。残すか、消してよいかを確認する", "level": "fix", "kind": "事実"} for x in lost_facts(orig, text)]
    return sorted(out, key=lambda h: h["line"])


def problems(text: str, skip: tuple[str, ...] = (), doc: bool = False) -> list[str]:
    """止める物を、文ごとに1行へまとめる。skip は、書き手が前に確認して残した言葉。"""
    lines = text.splitlines()
    grouped: dict[str, list[str]] = {}
    for h in check(text, doc=doc):
        if h["level"] != "fix" or h["text"] in skip:
            continue
        if h["kind"] == "読みやすさ":
            grouped.setdefault(f"「{h['text']}」", []).append(h["say"])
            continue
        line = lines[h["line"] - 1] if 0 < h["line"] <= len(lines) else h["text"]
        sentence = next((s for s in re.findall(r"[^。！？!?]+", line) if h["text"] in s), h["text"]).strip()
        at = sentence.find(h["text"])
        if len(sentence) > 44:
            start = max(0, at - 16)
            sentence = ("…" if start else "") + sentence[start:start + 42] + "…"
        grouped.setdefault(f"「{sentence}」", []).append(f"{h['text']}→{h['say']}")
    return [f"・{s}：{'／'.join(dict.fromkeys(v))}" for s, v in grouped.items()][:8]


def doubtful(text: str, skip: tuple[str, ...] = ()) -> list[str]:
    """たとえかどうかを、書いた本人に判断させる言葉。結果や状態を述べた文だけで見る。"""
    if len(_TALK_RE.findall(text)) >= 3 or not re.search(_REPORT_RE.pattern + r"|(?:です|ます|でした|ください)(?=[。！\s]|$)", text):
        return []
    found = {h["text"]: h["say"] for h in word_hits(text) if h["level"] == "look" and _ASK_RE.search(h["text"]) and h["text"] not in skip}
    return [f"{word}→{say}" for word, say in found.items()][:6]


# ---- フック ----
def _state_path(*key: str) -> str | None:
    """止めた下書きを置くファイル。自分だけが読める一時フォルダを使い、1日より古い物は消す。使えない時は None。"""
    uid = getattr(os, "getuid", lambda: 0)()
    folder = os.path.join(tempfile.gettempdir(), f"nihongo-lint-{uid}")
    try:
        os.makedirs(folder, mode=0o700, exist_ok=True)
        info = os.lstat(folder)
        if not stat.S_ISDIR(info.st_mode) or (hasattr(os, "getuid") and (info.st_uid != uid or info.st_mode & 0o077)):
            return None
        for entry in os.scandir(folder):
            if entry.is_file(follow_symlinks=False) and time.time() - entry.stat(follow_symlinks=False).st_mtime > 86400:
                os.unlink(entry.path)
    except OSError:
        return None
    return os.path.join(folder, hashlib.sha256(json.dumps(key).encode()).hexdigest()[:24])


def _load(path: str | None) -> dict:
    try:
        with open(path or "", encoding="utf-8") as f:
            state = json.load(f)
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(path: str | None, state: dict) -> bool:
    if path is None:
        return False
    try:
        if os.path.lexists(path):
            os.unlink(path)
        with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False)
        return True
    except OSError:
        return False


def _forget(path: str | None) -> None:
    try:
        os.unlink(path or "")
    except OSError:
        pass


def _judge(text: str, path: str | None, again: bool, remember: bool, doc: bool = False) -> str | None:
    """止める理由を返す。1回目は書き方、2回目は1回目の下書きから消えた事実だけを見る。

    remember が真の時（保存・投稿）は、書き直した後にも残した言葉を覚え、同じ場所では同じ言葉で止めない。
    """
    state = _load(path)
    count = state.get("count", 0)
    if count == 1:
        # 止めた言葉の中の数字（「2段目」など）は、書き換えで消えてよい
        lost = lost_facts(str(state.get("text", "")), text, tuple(state.get("flagged", ())))
        if lost and _save(path, {**state, "count": 2}):
            return ("（nihongo-check）書き直しで消えた事実があります：" + "、".join(lost[:8])
                    + "。必要な物を戻してください。不要だと判断した物は、そのままで構いません。")
    if count or again:
        _forget(path)
        kept = [w for w in state.get("flagged", ()) if w in text]
        if remember and kept:
            _save(path, {"count": 0, "kept": kept})
        return None
    kept = tuple(state.get("kept", ()))
    found = problems(text, kept, doc)
    ask = doubtful(text, kept)
    if not found and not ask:
        return None
    flagged = [*kept, *(h["text"] for h in check(text, doc=doc) if h["level"] == "fix" and h["kind"] != "読みやすさ"), *(a.split("→")[0] for a in ask)]
    if not _save(path, {"count": 1, "text": text, "flagged": flagged}):
        return None  # 記録できない時は、何度も止めてしまわないように通す
    parts = ["（nihongo-check）"]
    if found:
        parts.append("普段の日本語に書き直す所：\n" + "\n".join(found) + "\n" + _ADVICE)
    if ask:
        parts.append(_ASK_ADVICE + "、".join(ask))
    return "\n".join(parts).replace("（nihongo-check）\n", "（nihongo-check）", 1)


def _patch_text(patch: str) -> tuple[str, str]:
    """Codex の apply_patch から、文書に追加する行とファイル名を取り出す。"""
    path, paths, lines = "", [], []
    for line in patch.splitlines():
        head = re.match(r"\*\*\* (Add File|Update File|Delete File|Move to): (.+)", line)
        if head:
            path = head[2].strip()
        elif line.startswith("+") and path.lower().endswith(_DOC_EXT):
            lines.append(line[1:])
            if path not in paths:
                paths.append(path)
    return "\n".join(lines), "|".join(paths)


def _tool_text(name: str, data: dict) -> tuple[str, str]:
    if name == "apply_patch":
        return _patch_text(str(data.get("command") or ""))
    target = str(data.get("file_path") or "")
    if name in ("Write", "Edit"):
        if not target.lower().endswith(_DOC_EXT):
            return "", ""
    elif not _POST_RE.search(name):
        return "", ""
    text = "\n".join(str(data[k]) for k in _TEXT_KEYS if isinstance(data.get(k), str))
    return text, target or name


def run_hook(raw: str) -> dict | None:
    """フックの入力（JSON）を受け取り、返す JSON を作る。エラーの時は何も言わずに通す。"""
    try:
        data = json.loads(raw)
        event = data.get("hook_event_name")
        session = str(data.get("session_id", ""))
        if event == "PreToolUse":
            text, target = _tool_text(str(data.get("tool_name", "")), data.get("tool_input") or {})
            is_file = target.lower().endswith(_DOC_EXT)
            reason = _judge(text, _state_path(session, target), False, True, is_file) if text else None
            if reason:
                return {"hookSpecificOutput": {"hookEventName": event, "permissionDecision": "deny",
                                               "permissionDecisionReason": reason + "\nまだ保存・投稿していません。書き直してから、もう一度実行してください。"}}
        elif event == "Stop":
            again = bool(data.get("stop_hook_active"))
            path = _state_path(session, "Stop")
            if not again:
                _forget(path)  # 前の返事の記録が残っていたら消す
            reason = _judge(str(data.get("last_assistant_message") or ""), path, again, False)
            if reason:
                return {"decision": "block", "reason": reason + "\n書き直した返事の全文だけを、経過を書かずに出力してください。"}
    except Exception:  # フックの不具合で作業を止めない
        return None
    return None
