#!/usr/bin/env python3
"""Beefree 由来の HTML に、消えたスマホ用の CSS（<head> の <style>）を戻す。

2026-12 のリリースより前は、Engage の HTML エディタが保存時に <style> を消していた。
そのころ登録・コピーしたテンプレートは、Beefree の @media（帯の幅 100%、列の縦積み、
mobile_hide / desktop_hide、行ごとのスマホ用の文字サイズ・余白）が無く、スマホで崩れる。
class（row-content・stack・row-4 など）は残っているので、元の Beefree の <style> を戻せば元どおりに効く。

使い方:
  python3 -I restore_beefree_css.py <直す HTML> --check
  python3 -I restore_beefree_css.py <直す HTML> --from <元の Beefree の full JSON か HTML> --output <書き出す先>
  python3 -I restore_beefree_css.py <直す HTML> --generic --output <書き出す先>   # 元が見つからないとき（行ごとの指定は戻らない）

--output に直す HTML と同じパスを指定すると、そのファイルを書き換える（明示したときだけ）。
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.append(str(Path(__file__).resolve().parent))  # python3 -I では、このフォルダが検索先に入らない
from beefree_css import CLASS_RE, has_mobile_css, is_beefree_html  # noqa: E402

STYLE_RE = re.compile(r"<style\b[^>]*>[\s\S]*?</style>", re.I)
MSO_STYLE_RE = re.compile(r"<!--\[if mso[^\]]*\]>(?:(?!<!\[endif\]-->)[\s\S])*?<style[\s\S]*?<!\[endif\]-->", re.I)
# Beefree が書き出す CSS のうち、行に依らない共通の部分（元が無いときに使う）
GENERIC_CSS = (
    "<style>*{box-sizing:border-box}body{margin:0;padding:0}"
    "a[x-apple-data-detectors]{color:inherit!important;text-decoration:inherit!important}"
    "#MessageViewBody a{color:inherit;text-decoration:none}p{line-height:inherit}"
    ".desktop_hide,.desktop_hide table{mso-hide:all;display:none;max-height:0;overflow:hidden}"
    ".image_block img+div{display:none}sub,sup{font-size:75%;line-height:0}"
    "@media (max-width:%dpx){.row-content{width:100%!important}.stack .column{width:100%!important;display:block}"
    ".mobile_hide{min-height:0;max-height:0;max-width:0;display:none;overflow:hidden;font-size:0}"
    ".desktop_hide,.desktop_hide table{display:table!important;max-height:none!important}"
    ".social_block .social-table{display:inline-block!important}}</style>"
)


def generic_css(html):
    """共通の CSS。切り替える幅は Beefree と同じく、帯の幅 + 20px（最大 768px。帯の幅が読めなければ 520px）。"""
    widths = []
    for tag in re.findall(r"<[a-z][^>]*>", html, re.I):
        if is_beefree_html(tag):
            widths += re.findall(r"""(?<![\w-])width\s*(?:=\s*["']?|:\s*)(\d{3,4})(?:px)?(?![\d.%a-z])""", tag, re.I)
    return GENERIC_CSS.replace("%dpx", f"{min(max(map(int, widths)) + 20, 768) if widths else 520}px")


def row_layout(html):
    """行（row-N）の並びと、行ごとの列・ブロックの並び。"""
    rows = {}
    current = None
    for value in CLASS_RE.findall(html):
        for name in value.split():
            if re.fullmatch(r"row-\d+", name):
                current = rows.setdefault(name, [])
            elif current is not None and re.fullmatch(r"(?:column|block)-\d+", name):
                current.append(name)
    return rows


def layout_warnings(html, orig):
    """行ごとの CSS は番号で効くので、番号の指す行が元と違えば知らせる。"""
    mine, theirs = row_layout(html), row_layout(orig)
    common = [r for r in mine if r in theirs]
    found = []
    if common != [r for r in theirs if r in mine]:
        found.append("行の並びが元の Beefree と違います。行ごとの指定（文字サイズ・余白など）が、別の行に当たっているかもしれません。表示を確かめてください")
    changed = [r for r in common if mine[r] != theirs[r]]
    if changed:
        found.append("列やブロックの並びが元の Beefree と違う行があります。その行の表示を確かめてください: " + ", ".join(changed[:20]))
    return found


def head_part(html):
    end = re.search(r"</head\s*>", html, re.I)
    return html[: end.start()] if end else ""


def original_html(path):
    text = Path(path).read_text(encoding="utf-8-sig")
    if path.lower().endswith(".json"):
        data = json.loads(text)
        if not isinstance(data, list) or len(data) != 1:
            sys.exit("full JSON は 1 件の配列である必要があります")
        attrs = data[0].get("data", {}).get("attributes", {})
        html = attrs.get("htmlTemplate") or attrs.get("emailContent", {}).get("htmlTemplate") or ""
        if not html:
            sys.exit("元の JSON に htmlTemplate がありません")
        return html, attrs.get("editorType"), attrs.get("name")
    return text, None, None


def selector_classes(css):
    # 行ごとの指定（.row-4 .column-1 .block-1 …）が対象の HTML にあるかを確かめる
    return sorted(set(re.findall(r"\.((?:row|column|block)-\d+)\b", css)))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("html")
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--from", dest="source", help="元の Beefree テンプレートの full JSON（または完成 HTML）")
    src.add_argument("--generic", action="store_true", help="元が無いとき、Beefree 共通のスマホ用 CSS だけを入れる")
    ap.add_argument("--check", action="store_true", help="書き換えず、スマホ用の CSS が残っているかだけを表示する")
    ap.add_argument("--output")
    a = ap.parse_args(argv)
    # 改行コードと先頭の BOM を変えずに書き戻す
    raw = Path(a.html).read_bytes().decode("utf-8")
    bom = "\ufeff" if raw.startswith("\ufeff") else ""
    html = raw[len(bom):]
    status = {"file": a.html, "beefree_html": is_beefree_html(html), "mobile_css": has_mobile_css(html)}
    if a.check or not (a.source or a.generic):
        status["needs_restore"] = status["beefree_html"] and not status["mobile_css"]
        print(json.dumps(status, ensure_ascii=False, indent=1))
        return 2 if status["needs_restore"] else 0
    if not status["beefree_html"]:
        sys.exit("Beefree 由来の HTML（class=row-content）ではないので、戻すものがありません")
    if status["mobile_css"]:
        print(json.dumps({**status, "changed": False, "note": "スマホ用の CSS は残っています"}, ensure_ascii=False, indent=1))
        return 0
    if not a.output:
        sys.exit("--output を指定してください（直す HTML と同じパスなら、そのファイルを書き換えます）")
    if Path(a.output).exists() and Path(a.output).resolve() != Path(a.html).resolve():
        sys.exit("出力先が既にあります。別の新しいパスを指定してください（直す HTML と同じパスのときだけ上書きできます）")
    if not re.search(r"</head\s*>", html, re.I):
        sys.exit("直す HTML に </head> がありません。<head> を足してから実行してください")

    warnings = []
    if a.generic:
        block = generic_css(html)
        warnings.append("元の Beefree の行ごとの指定（スマホでの文字サイズ・余白など）は戻っていません。表示を確かめてください")
        missing = []
    else:
        orig, editor_type, name = original_html(a.source)
        head = head_part(orig)
        # 条件付き style と通常の style の元の順序を保つ（Outlook のカスケードも変えない）
        blocks_re = re.compile(MSO_STYLE_RE.pattern + "|" + STYLE_RE.pattern, re.I)
        block = "".join(match.group(0) for match in blocks_re.finditer(head))
        # 元にスマホ用の @media が無いなら、消された後の版かもしれないので何も書かない
        if not has_mobile_css(block):
            sys.exit(f"元（{name or a.source}）の <head> にも Beefree のスマホ用 CSS（@media）がありません。"
                     "消された後の版かもしれません。元の Beefree テンプレートを指定するか、--generic を使ってください")
        if editor_type and editor_type != "beefree":
            warnings.append(f"元のエディタは {editor_type} です（Beefree ではありません）。中身が正しいか確かめてください")
        target_classes = {c for x in CLASS_RE.findall(html) for c in x.split()}
        missing = [c for c in selector_classes(block) if c not in target_classes]
        if missing:
            warnings.append("元の CSS が指す class の一部が、直す HTML にありません（行を足した・消した等）: " + ", ".join(missing[:20]))
        warnings += layout_warnings(html, orig)
    end = re.search(r"</head\s*>", html, re.I)
    out = html[: end.start()] + block + html[end.start():]
    # 入れた結果にスマホ用の CSS が無ければ、書かずに止める
    if not has_mobile_css(out):
        sys.exit("CSS を入れた結果にスマホ用の @media が見つかりません。何も書いていません。")
    Path(a.output).write_bytes((bom + out).encode("utf-8"))
    print(json.dumps({**status, "changed": True, "output": a.output, "added_chars": len(block),
                      "mobile_css_after": has_mobile_css(out), "warnings": warnings}, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
