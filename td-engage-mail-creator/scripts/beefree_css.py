"""Beefree 由来の HTML と、スマホ用の CSS の有無を見分ける。check_email・extract_email・restore_beefree_css が使う。

エディタと plan は scripts/lib/checks.mjs の hasMobileCss が同じ決まりで見分ける。
決まりを変えるときは両方を直し、tests/mobile_css_cases.json に例を足す（Python と Node の両方のテストが読む）。
"""
import re

CLASS_RE = re.compile(r"""\bclass\s*=\s*["']([^"']*)["']""", re.I)
# コメントを先に読み飛ばすので、Outlook 用の条件付きコメントの中の <style> は拾わない
COMMENT_OR_STYLE_RE = re.compile(r"<!--[\s\S]*?-->|<style\b([^>]*)>([\s\S]*?)</style\s*>", re.I)
# 幅が狭いときの条件: max-width / width <= 600px / 600px >= width
NARROW_RE = re.compile(r"\bmax-(?:device-)?width\b|\bwidth\s*<|>=?\s*width\b", re.I)
NOT_RE = re.compile(r"\s*not\b", re.I)


def is_beefree_html(html):
    return any("row-content" in value.lower().split() for value in CLASS_RE.findall(html))


def visible_css(html):
    """メールソフトが画面で使う <style> の中身。CSS のコメントと印刷専用の style は除く。"""
    found = []
    for match in COMMENT_OR_STYLE_RE.finditer(html):
        if match.group(2) is None:
            continue
        media = re.search(r"""(?<![\w-])media\s*=\s*["']?([^"'>]*)""", match.group(1), re.I)
        if media and not for_screen(media.group(1)):
            continue
        found.append(re.sub(r"/\*[\s\S]*?(?:\*/|$)", "", match.group(2)))
    return "\n".join(found)


def for_screen(media):
    """印刷専用ではないか。"""
    return any(not re.search(r"\b(?:screen|all)\b" if NOT_RE.match(q) else r"\bprint\b", q, re.I) for q in media.split(","))


def for_narrow(query):
    """幅の狭い画面に効く条件か。not は全体を裏返すので、「not 印刷」「not 広い幅」も当てはまる。"""
    if NOT_RE.match(query):
        return bool(re.search(r"\bprint\b|\bmin-(?:device-)?width\b", query, re.I))
    return for_screen(query) and bool(NARROW_RE.search(query))


def block_after(css, start):
    depth = 1
    for i in range(start, len(css)):
        depth += {"{": 1, "}": -1}.get(css[i], 0)
        if depth == 0:
            return css[start:i]
    return css[start:]


def has_mobile_css(html):
    """幅の狭い画面向けの @media の中に、.row-content の指定があるか。"""
    css = visible_css(html)
    for match in re.finditer(r"@media\b([^{};]*)\{", css, re.I):
        narrow = any(map(for_narrow, match.group(1).split(",")))
        if narrow and re.search(r"\.row-content(?![\w-])", block_after(css, match.end()), re.I):
            return True
    return False
