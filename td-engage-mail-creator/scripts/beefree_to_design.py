#!/usr/bin/env python3
"""Offline, approximate Beefree-to-blocks conversion; never changes the source.

Use --inspect for an authoritative, write-free content decision, or --output to
create a NEW design.json. Only the Python standard library is required (3.9+).
"""
import argparse
from collections import Counter
import html
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit


class ConversionError(ValueError):
    """An invalid saved response or unsupported conversion request."""


PREFIX = "mailup-bee-newsletter-modules-"
UNSUB_RE = re.compile(r"配信停止|配信解除|unsubscribe|opt-?out", re.I)
# 配信停止 URL として引き継げない値（サンプル・未入力・http(s) と差し込み以外）
SAMPLE_URL_RE = re.compile(r"^https?://(?:www\.)?example\.(?:com|org|net|invalid)\b|^https?://$", re.I)
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
PARAGRAPHS = {"p", "div", "h1", "h2", "h3", "h4", "h5", "h6", "li"}
LIQUID = re.compile(r"{{[\s\S]*?}}|{%[\s\S]*?%}")
APPROXIMATION = ("近似変換: 部分的な文字色・文字サイズ、細かな余白、Web フォント、"
                 "行・列の背景や装飾は完全には引き継がれません。メール幅は 600px になります。")


def obj(value, path, optional=True):
    if value is None and optional:
        return {}
    if not isinstance(value, dict):
        raise ConversionError(f"{path} must be an object.")
    return value


def array(value, path):
    if not isinstance(value, list):
        raise ConversionError(f"{path} must be an array.")
    return value


def string(value, path):
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ConversionError(f"{path} must be a string or null.")
    return value


def nested(value, key):
    return obj(value.get(key), key)


def css(style):
    if not isinstance(style, str):
        return {}
    return {k.strip().lower(): v.strip() for part in style.split(";") if ":" in part
            for k, v in [part.split(":", 1)]}


def px(value, default=0):
    match = re.match(r"\s*(\d+(?:\.\d+)?)", str(value or ""))
    return float(match.group(1)) if match else default


def color_of(value):
    if not isinstance(value, str):
        return ""
    match = re.search(r"#[0-9a-fA-F]{3,8}\b", value)
    return match.group(0).lower() if match else ""


def module_type(module):
    value = module.get("type")
    if not isinstance(value, str):
        raise ConversionError("module.type must be a string.")
    return value[len(PREFIX):] if value.startswith(PREFIX) else value


def load_resource(path):
    """Accept the same standalone/one-element-array JSON:API shapes as extract_email."""
    try:
        payload = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (json.JSONDecodeError, UnicodeError) as exc:
        raise ConversionError("Invalid JSON response; save one full JSON:API template response.") from exc
    return resource_fields(payload)[0]


def resource_fields(payload):
    if isinstance(payload, list):
        if len(payload) != 1:
            raise ConversionError("Expected exactly one response in the JSON array.")
        payload = payload[0]
    payload = obj(payload, "response", optional=False)
    data = obj(payload.get("data"), ".data", optional=False)
    if data.get("type") != "emailTemplates":
        raise ConversionError("Expected resource.type emailTemplates; campaigns and arbitrary wrappers are not supported.")
    attrs = obj(data.get("attributes"), ".data.attributes", optional=False)
    validate_attrs(attrs)
    return payload, attrs


def validate_attrs(attrs):
    obj(attrs, "attributes", optional=False)
    for key in ("name", "editorType", "subjectTemplate", "preheaderTemplate", "htmlTemplate", "plaintextTemplate"):
        string(attrs.get(key), key)


def load_beefree(attrs):
    """Decode an object or one JSON-string layer, validating all structural types."""
    raw = attrs.get("beefreeJson")
    if isinstance(raw, str):
        if not raw.strip():
            return None
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ConversionError("beefreeJson contains invalid JSON.") from exc
    if raw is None:
        return None
    bj = obj(raw, "beefreeJson", optional=False)
    page = obj(bj.get("page"), "beefreeJson.page", optional="page" not in bj)
    body = nested(page, "body")
    for key in ("container", "content"):
        section = nested(body, key)
        nested(section, "style")
        nested(section, "computedStyle")
    for ri, row in enumerate(array(page.get("rows", []), "page.rows")):
        path = f"page.rows[{ri}]"
        obj(row, path, optional=False)
        nested(nested(row, "content"), "style")
        for ci, column in enumerate(array(row.get("columns", []), path + ".columns")):
            cp = f"{path}.columns[{ci}]"
            obj(column, cp, optional=False)
            grid = column.get("grid-columns", 12)
            if isinstance(grid, bool) or not isinstance(grid, (int, float)) or not 0 < grid <= 12:
                raise ConversionError(cp + ".grid-columns must be a number greater than 0 and at most 12.")
            for mi, module in enumerate(array(column.get("modules", []), cp + ".modules")):
                mp = f"{cp}.modules[{mi}]"
                obj(module, mp, optional=False)
                module_type(module)
                descriptor = nested(module, "descriptor")
                nested(descriptor, "style")
                kind = module_type(module)
                if kind in {"text", "paragraph", "heading", "html", "image", "button", "divider", "spacer"}:
                    detail = nested(descriptor, kind)
                    nested(detail, "style")
                    fields = {"text": ("html",), "paragraph": ("html",), "heading": ("html",),
                              "html": ("html",), "image": ("src", "href", "alt"),
                              "button": ("label", "href")}.get(kind, ())
                    for key in fields:
                        string(detail.get(key), mp + "." + key)
                if kind == "social":
                    icons = nested(descriptor, "iconsList")
                    for icon in array(icons.get("icons", []), mp + ".icons"):
                        obj(icon, mp + ".icon", optional=False)
                        image = nested(icon, "image")
                        for key in ("src", "href", "alt"):
                            string(image.get(key), mp + ".icon." + key)
                        string(icon.get("name"), mp + ".icon.name")
    return bj


class RichText(HTMLParser):
    """Read text runs without putting normal HTML void elements on the stack."""
    def __init__(self, base=None):
        super().__init__(convert_charrefs=True)
        self.paras = [[]]
        self.stack = []
        self.aligns = []
        self.base = base or {}
        self.tags = set()

    def state(self):
        st = {"bold": False, "href": None, "color": color_of(self.base.get("color")),
              "size": px(self.base.get("font-size"))}
        for tag, attrs in self.stack:
            style = css(attrs.get("style"))
            if tag in {"strong", "b"} or style.get("font-weight") in {"bold", "700", "800", "900"}:
                st["bold"] = True
            if tag == "a" and "href" in attrs:
                st["href"] = attrs["href"] or ""
            st["color"] = color_of(style.get("color")) or st["color"]
            st["size"] = px(style.get("font-size")) or st["size"]
        return st

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        attrs = dict(attrs)
        if tag == "br":
            self.paras[-1].append(("\n", self.state()))
        if tag in PARAGRAPHS:
            if self.paras[-1]:
                self.paras.append([])
            if css(attrs.get("style")).get("text-align"):
                self.aligns.append(css(attrs.get("style"))["text-align"])
        if tag not in VOID:
            self.stack.append((tag, attrs))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break
        if tag in PARAGRAPHS and self.paras[-1]:
            self.paras.append([])

    def handle_data(self, data):
        if data:
            self.paras[-1].append((data.replace("\xa0", " "), self.state()))


def parse_rich(source, base=None):
    parser = RichText(base)
    parser.feed(source)
    parser.close()
    paras = [p for p in parser.paras if "".join(t for t, _ in p).strip()]
    align = next(iter(parser.aligns), (base or {}).get("text-align", "left"))
    return paras, align if align in ("left", "center", "right") else "left"


def runs_to_markdown(runs):
    out = []
    i = 0
    while i < len(runs):
        text, state = runs[i]
        if state["href"] is not None:
            href = state["href"]
            label = []
            while i < len(runs) and runs[i][1]["href"] == href:
                label.append(runs[i][0])
                i += 1
            out.append("[" + "".join(label) + "](" + href + ")")
            continue
        for j, line in enumerate(text.split("\n")):
            if j:
                out.append("\n")
            if state["bold"] and line.strip():
                lead = line[:len(line) - len(line.lstrip())]
                trail = line[len(line.rstrip()):]
                out.append(lead + "**" + line.strip() + "**" + trail)
            else:
                out.append(line)
        i += 1
    return re.sub(r"\n{3,}", "\n\n", "".join(out).replace("****", "")).strip()


def paras_to_markdown(paras):
    return "\n\n".join(filter(None, (runs_to_markdown(p) for p in paras)))


def plain(source):
    paras, _ = parse_rich(source)
    return re.sub(r"\s+", " ", " ".join("".join(t for t, _ in p) for p in paras)).strip()


class ContentProbe(HTMLParser):
    """A hidden descendant must not hide its visible siblings or parent content."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.visible = False
        self.hidden_text = []
        self.links = []
        self.images = []

    def hidden(self):
        return any(h for _, h in self.stack)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        style = css(attrs.get("style"))
        hidden = (self.hidden() or tag in {"style", "script", "head"} or
                  style.get("display", "").split("!", 1)[0].strip().lower() == "none" or
                  style.get("visibility", "").split("!", 1)[0].strip().lower() == "hidden" or
                  "hidden" in attrs or "preheader" in (attrs.get("class") or "").lower().split())
        if tag == "a":
            self.links.append(attrs.get("href") or "")
        if tag == "img":
            self.images.append(attrs.get("src") or "")
        if tag in {"img", "hr", "video", "audio", "input", "iframe", "svg"} and not hidden:
            self.visible = True
        if tag not in VOID:
            self.stack.append((tag, hidden))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        if not data.strip():
            return
        if any(t in {"script", "style", "head"} for t, _ in self.stack):
            return
        if self.hidden():
            self.hidden_text.append(data)
        else:
            self.visible = True


def probe(source):
    parser = ContentProbe()
    parser.feed(source)
    parser.close()
    return parser


def html_attribute(name, value):
    """Escape HTML, not Liquid expressions (matching the block renderer)."""
    tokens = LIQUID.findall(value)
    quote = "'" if any('"' in token for token in tokens) else '"'
    parts = re.split(r"({{[\s\S]*?}}|{%[\s\S]*?%})", value)
    escaped = "".join(part if i % 2 else html.escape(part, quote=True) for i, part in enumerate(parts))
    return name + "=" + quote + escaped + quote


def questionable_url(value):
    if not value or value != value.strip() or value in {"https://", "http://"}:
        return True
    if re.search(r"placeholder|example\.(?:com|org)|httphttps|/https?:", value, re.I):
        return True
    rest = LIQUID.sub("", value).strip()
    if re.search(r"(?:javascript|vbscript|data):", re.sub(r"\s", "", rest), re.I):
        return True
    if value.startswith(("{{", "{%")):
        return bool(rest) and not re.match(r"^(?:https?://|mailto:|tel:|#|/|\?|&)", rest, re.I)
    if re.match(r"^(?:mailto:|tel:|#)", value, re.I):
        return False
    try:
        url = urlsplit(value)
        return url.scheme.lower() not in {"http", "https"} or not url.netloc or bool(re.search(r"\s", value))
    except ValueError:
        return True


class Converter:
    def __init__(self):
        self.blocks = []
        self.report = []
        self.warnings = []
        self.preheaders = []
        self.text_colors = []
        self.usable_modules = 0

    def warn(self, message):
        if message not in self.warnings:
            self.warnings.append(message)

    def note(self, label, note, kind="(ignored)"):
        self.report.append({"source": label, "block": kind, "id": "", "note": note})
        self.warn(label + ": " + note)

    def add(self, label, block, note=""):
        block = {"id": f"b{len(self.blocks) + 1}", **block}
        self.blocks.append(block)
        self.report.append({"source": label, "block": block["type"], "id": block["id"], "note": note})

    def check_href(self, label, href, required=False):
        if (href or required) and questionable_url(href):
            self.warn(label + ": 不正・未設定または仮の URL を元のまま保持しました。リンク先を確認してください。")
        tokens = LIQUID.findall(href)
        if any('"' in token for token in tokens) and any("'" in token for token in tokens):
            self.warn(label + ": URL の Liquid に両方の引用符があり、安全な HTML 属性にできません。元の値を保持したので修正してください。")

    def keep_html(self, label, source, note):
        info = probe(source)
        for href in info.links:
            self.check_href(label, href, required=True)
        for src in info.images:
            if questionable_url(src):
                self.warn(label + ": HTML 内の画像 URL は元のままです。確認してください。")
        self.add(label, {"type": "html", "html": source, "padded": True}, note)

    def text_module(self, label, detail, row_bg=""):
        source = string(detail.get("html"), label + ".html")
        style = nested(detail, "style")
        paras, align = parse_rich(source, style)
        base_color = color_of(style.get("color"))
        if base_color:
            self.text_colors.append(base_color)
        # 背景色: モジュール自身 → 行・列の順に、最初に色があるもの（Beefree の色付きの帯を落とさない）
        bg = color_of(style.get("background-color")) or color_of(row_bg)
        info = probe(source)
        if not paras and not info.visible:
            self.note(label, "空の文章を省きました")
            return
        runs = [r for p in paras for r in p if r[0].strip()]
        for href in info.links:
            self.check_href(label, href, required=True)
        # The block markup cannot express every anchor or embedded HTML losslessly.
        rich = RichText(style)
        rich.feed(source)
        unsafe_markup = any("**" in t or re.search(r"\[[^\]\n]+\]\(", t) or (s["bold"] and "*" in t) or
                            (s["href"] is not None and (not s["href"] or re.search(r"[\s)]", LIQUID.sub("", s["href"])) or re.search(r"[\[\]\n]", t)))
                            for t, s in runs)
        allowed = PARAGRAPHS | {"span", "a", "b", "strong", "br"}
        if unsafe_markup or rich.tags - allowed:
            self.keep_html(label, source, "文章・リンク・埋め込み要素の損失を避けるため HTML として保持")
            self.warn(label + ": ブロック記法では表現しきれない装飾・リンクを HTML として保持しました。")
            return
        unsub = next((p for p in paras if UNSUB_RE.search("".join(t for t, _ in p)) and any(s["href"] is not None for _, s in p)), None)
        if unsub is not None:
            self.footer(label, paras, unsub, align, row_bg, base_color)
            return
        text = " ".join("".join(t for t, _ in p) for p in paras)
        sizes = [s["size"] for _, s in runs]
        colors = {s["color"] for _, s in runs if s["color"]}
        if sizes and min(sizes) >= 18 and len(text) <= 60 and not info.links:
            self.add(label, {"type": "heading", "text": paras_to_markdown(paras), "level": "2", "align": align,
                             "color": next(iter(colors)) if len(colors) == 1 else base_color, "bg": bg},
                     "大きい文字を見出しに近似変換" + (f"（背景色 {bg}）" if bg else ""))
        else:
            note = "部分的な色・サイズと細かな装飾は標準に近似"
            self.add(label, {"type": "text", "text": paras_to_markdown(paras), "align": align, "color": base_color, "bg": bg},
                     (f"背景色 {bg}／" if bg else "") + note)
        losses = []
        if colors - {base_color}:
            losses.append("部分的な文字色 " + ", ".join(sorted(colors - {base_color})))
        changed_sizes = sorted({int(n) for n in sizes if n and n != 15})
        if changed_sizes:
            losses.append("文字サイズ " + ", ".join(map(str, changed_sizes)) + "px")
        if losses:
            note = "／".join(losses) + " は標準に近似しました。"
            self.report[-1]["note"] += "／" + note
            self.warn(label + ": " + note)

    def footer(self, label, paras, unsub, align, row_bg, base_color):
        index = paras.index(unsub)
        first = next(i for i, (_, s) in enumerate(unsub) if s["href"] is not None)
        raw_href = unsub[first][1]["href"]
        href = raw_href.strip()
        end = first
        while end < len(unsub) and unsub[end][1]["href"] == raw_href:
            end += 1
        before = runs_to_markdown(unsub[:first]).split("\n")
        text = [paras_to_markdown(paras[:index]), "\n".join(before[:-1]).strip()]
        company = [runs_to_markdown(unsub[end:]), paras_to_markdown(paras[index + 1:])]
        # 元テンプレートで実際に使われていた URL はそのまま引き継ぐ。サンプル・不正な形のときだけ警告する
        note = "配信停止リンクをフッターに近似変換。後続の文・別リンクも保持"
        if SAMPLE_URL_RE.search(href) or not re.match(r"^(https?://|\{\{|\{%)", href):
            self.warn(label + f": 配信停止の URL がサンプルか不正な形です（{href}）。正しい URL に直してください")
        else:
            note += "（元テンプレートの配信停止 URL を引き継ぎ）"
        self.add(label, {"type": "footer", "text": "\n\n".join(filter(None, text)),
                         "unsubscribeText": before[-1].strip(), "unsubscribeLabel": "".join(t for t, _ in unsub[first:end]),
                         "unsubscribeUrl": href, "company": "\n".join(filter(None, company)),
                         "align": align, "bg": color_of(row_bg), "color": base_color},
                 note)
        self.warn(label + ": フッターの配置・文字装飾を近似しました。")

    def module(self, label, module, grid=12, row_bg=""):
        before = len(self.blocks)
        kind = module_type(module)
        descriptor = nested(module, "descriptor")
        detail = nested(descriptor, kind) if kind in {"text", "paragraph", "heading", "image", "html", "button", "divider", "spacer"} else {}
        if kind in {"text", "paragraph", "heading"}:
            self.text_module(label, detail, row_bg)
        elif kind == "image":
            src = detail.get("src") or ""
            href = detail.get("href") or ""
            self.check_href(label, href)
            if not src.startswith("https://"):
                self.note(label, "画像の URL が https:// ではないため、画像と代替テキストを省きました")
            else:
                width = max(20, min(100, round(100 * grid / 12)))
                style = nested(descriptor, "style")
                pad = sum(px(style.get(k)) for k in ("padding-left", "padding-right", "padding-top", "padding-bottom"))
                self.add(label, {"type": "image", "src": src, "alt": detail.get("alt") or "", "href": href,
                                 "width": width, "bleed": width == 100 and pad == 0, "align": "center"}, "画像の余白・配置を近似")
        elif kind == "button":
            label_text = plain(detail.get("label") or "")
            href = detail.get("href") or ""
            self.check_href(label, href, required=True)
            if not label_text:
                if probe(detail.get("label") or "").visible:
                    self.keep_html(label, detail.get("label") or "", "文字以外のボタン内容を HTML として保持（ボタン装飾は省略）")
                    self.warn(label + ": 文字以外のボタン内容は HTML として保持。ボタンのリンク・装飾は引き継げません。")
                else:
                    self.note(label, "空のボタンを省きました（リンク・装飾は引き継ぎません）")
            else:
                style = nested(detail, "style")
                align = nested(descriptor, "style").get("text-align", "center")
                self.add(label, {"type": "button", "label": label_text, "href": href,
                                 "align": align if align in ("left", "center", "right") else "center",
                                 "bg": color_of(style.get("background-color")), "color": color_of(style.get("color")) or "#ffffff",
                                 "radius": int(px(style.get("border-radius"), 4))}, "ラベルの HTML 装飾と余白を除き近似")
        elif kind == "divider":
            border = nested(detail, "style").get("border-top")
            self.add(label, {"type": "divider", "color": color_of(border) or "#e5e7eb", "thickness": int(px(border, 1)) or 1}, "区切り線の装飾を近似")
        elif kind == "spacer":
            self.add(label, {"type": "spacer", "height": int(px(nested(detail, "style").get("height"), 24))}, "余白を近似")
        elif kind == "html":
            source = detail.get("html") or ""
            info = probe(source)
            if not info.visible and info.hidden_text:
                text = re.sub(r"\s+", " ", " ".join(info.hidden_text)).strip()
                self.preheaders.append(text)
                self.note(label, "全内容が非表示のプレヘッダーを preheader に移しました", "(preheader)")
            elif info.visible:
                self.keep_html(label, source, "カスタム HTML はそのまま保持")
            else:
                self.note(label, "表示内容のない HTML を省きました（コメント・CSS 等を含む場合も省略）")
        elif kind == "social":
            cells = []
            for icon in array(nested(descriptor, "iconsList").get("icons", []), "icons"):
                image = nested(icon, "image")
                src, href = image.get("src") or "", image.get("href") or ""
                alt = image.get("alt") or icon.get("name") or ""
                self.check_href(label, href, required=True)
                if "placeholder" in src.lower():
                    self.warn(label + ": SNS アイコンが仮画像です。元のまま保持しました。")
                if not src and not alt:
                    self.note(label, "画像も代替テキストもない SNS アイコンを省きました")
                    continue
                cells.append('<td style="padding:0 4px;"><a ' + html_attribute("href", href) + '><img ' + html_attribute("src", src) + ' ' + html_attribute("alt", alt) + ' width="32" height="32" style="display:block;border:0;"></a></td>')
            if cells:
                self.keep_html(label, '<table role="presentation" align="center"><tbody><tr>' + "".join(cells) + '</tr></tbody></table>', "SNS アイコンを 32px の HTML に近似変換")
                self.warn(label + ": SNS アイコンのサイズ・配置を近似しました。")
            else:
                self.note(label, "空の SNS モジュールを省きました")
        else:
            self.note(label, f"未対応のモジュール「{kind}」は変換していません（元の内容・装飾は引き継がれません）")
        if len(self.blocks) > before:
            self.usable_modules += 1

    def product_item(self, column):
        modules = column.get("modules") or []
        kinds = [module_type(m) for m in modules]
        if not kinds or kinds[0] != "image" or kinds.count("image") != 1 or set(kinds) - {"image", "text", "paragraph", "heading"}:
            return None
        image = nested(nested(modules[0], "descriptor"), "image")
        if not (image.get("src") or "").startswith("https://"):
            return None
        titles = []
        for module in modules[1:]:
            kind = module_type(module)
            source = nested(nested(module, "descriptor"), kind).get("html") or ""
            parsed = RichText()
            parsed.feed(source)
            # Product titles are plain text: never flatten links or embedded content.
            if probe(source).links or parsed.tags - {"p", "div", "span", "br", "b", "strong"}:
                return None
            titles.append(plain(source))
        title = " ".join(filter(None, titles))
        if len(title) > 160:
            return None
        # Product schema has no separate alt; do not silently replace meaningful alt.
        alt = image.get("alt") or ""
        if alt and title and alt != title:
            return None
        return {"image": image.get("src"), "title": title or alt, "price": "", "href": image.get("href") or "", "label": ""}

    def row(self, index, row, first_content):
        columns = row.get("columns") or []
        label = f"行{index + 1}"
        row_bg = nested(nested(row, "content"), "style").get("background-color")
        if not color_of(row_bg):
            # 行の全幅の背景（container）だけに色がある場合も、帯として引き継ぐ
            row_bg = nested(nested(row, "container"), "style").get("background-color") or row_bg
        if not columns:
            self.note(label, "列のない行を省きました")
            return
        if len(columns) > 1:
            items = [self.product_item(c) for c in columns]
            if all(item is not None for item in items):
                count = 3 if len(items) >= 3 else 2
                for item in items:
                    self.check_href(label, item["href"])
                for start in range(0, len(items), 9):
                    self.add(label, {"type": "products", "columns": str(count), "items": items[start:start + 9]},
                             "画像と短文を商品に近似変換。短文の改行・装飾・余白は標準化")
                self.usable_modules += sum(len(c.get("modules") or []) for c in columns)
                self.warn(label + ": 商品の短文・装飾・余白を近似しました。")
                if len(items) > 3:
                    self.warn(label + f": {len(items)} 列を 3 列に並べ直しました。")
                if len(items) > 9:
                    self.warn(label + ": 商品が 9 個を超えるため、順序を保って複数ブロックに分割しました。")
                return
            self.warn(label + f": {len(columns)} 列の行を列順に縦に並べ直しました。背景・列幅・装飾は近似です。")
        for ci, column in enumerate(columns):
            modules = column.get("modules") or []
            # 行の背景が無いときは列の背景色を使う（列ごとの色を落とさない）
            col_bg = nested(column, "style").get("background-color")
            if not modules:
                self.note(label + f"-列{ci + 1}", "空の列と装飾を省きました")
            for mi, module in enumerate(modules):
                lab = label + (f"-列{ci + 1}" if len(columns) > 1 else "") + f"-{mi + 1}"
                image = nested(nested(module, "descriptor"), "image") if module_type(module) == "image" else {}
                if (len(columns) > 1 and first_content and image and (image.get("src") or "").startswith("https://")
                        and not any(b["type"] == "header" for b in self.blocks)):
                    href = image.get("href") or ""
                    self.check_href(lab, href)
                    self.add(lab, {"type": "header", "text": image.get("alt") or "", "logoUrl": image.get("src"),
                                   "logoAlt": image.get("alt") or "", "logoWidth": max(40, round(536 * column.get("grid-columns", 3) / 12)),
                                   "href": href, "align": "left", "bg": "", "color": ""}, "ロゴをヘッダーに近似変換。横並びは縦並び")
                    self.usable_modules += 1
                else:
                    self.module(lab, module, column.get("grid-columns", 12) if len(columns) > 1 else 12,
                                color_of(row_bg) or color_of(col_bg))


def _convert_rows(bj):
    converter = Converter()
    content_rows = 0
    for index, row in enumerate((bj or {}).get("page", {}).get("rows") or []):
        before = len(converter.blocks)
        converter.row(index, row, first_content=content_rows < 3)
        if len(converter.blocks) > before:
            content_rows += 1
    return converter


def _inspection(attrs, bj, converter):
    raw = attrs.get("beefreeJson")
    rows = (bj or {}).get("page", {}).get("rows") or []
    kinds = Counter(module_type(m) for r in rows for c in r.get("columns") or [] for m in c.get("modules") or [])
    html_source = attrs.get("htmlTemplate") or ""
    if attrs.get("editorType") == "beefree" and converter.blocks:
        decision, reason = "blocks", "beefreeJson に変換可能な行・モジュールがあるので、ブロック型に変換する"
    elif html_source.strip():
        decision, reason = "reuse-html", "変換可能な Beefree 本文がないため、保存済み htmlTemplate を HTML 型で使う"
    else:
        decision, reason = "stop", "変換可能な Beefree 本文も完成 HTML もない。元の画面から HTML をエクスポートしてもらう"
    return {"name": attrs.get("name"), "editorType": attrs.get("editorType"),
            "subjectTemplate": attrs.get("subjectTemplate") or "", "preheaderTemplate": attrs.get("preheaderTemplate"),
            "htmlTemplate_chars": len(html_source), "plaintextTemplate_chars": len(attrs.get("plaintextTemplate") or ""),
            "beefreeJson": {"type": type(raw).__name__, "json_chars": len(json.dumps(bj, ensure_ascii=False)) if bj is not None else 0,
                            "rows": len(rows), "modules": sum(kinds.values()), "module_types": dict(kinds),
                            "usable_modules": converter.usable_modules, "blocks": len(converter.blocks)},
            "decision": decision, "reason": reason,
            "note": "正しいフィールドは subjectTemplate / preheaderTemplate / htmlTemplate / plaintextTemplate。beefreeJson の len(dict) は文字数ではない。",
            "map": list(converter.report), "warnings": list(converter.warnings)}


def inspect(attrs):
    """Authoritative write-free decision and counts, using actual conversion viability."""
    validate_attrs(attrs)
    bj = load_beefree(attrs)
    return _inspection(attrs, bj, _convert_rows(bj))


def convert(attrs):
    """Return (design, report), without I/O or modifying attrs."""
    validate_attrs(attrs)
    bj = load_beefree(attrs)
    converter = _convert_rows(bj)
    source = _inspection(attrs, bj, converter)
    if source["decision"] != "blocks":
        raise ConversionError("No usable Beefree rows/modules for blocks; inspect decision is " + source["decision"] + ".")
    body = nested((bj or {}).get("page", {}), "body")
    content = nested(body, "content")
    computed = nested(content, "computedStyle")
    bg = color_of(nested(nested(body, "container"), "style").get("background-color")) or "#ffffff"
    text_color = Counter(converter.text_colors).most_common(1)[0][0] if converter.text_colors else color_of(nested(content, "style").get("color")) or "#1d2430"
    plaintext = attrs.get("plaintextTemplate") or ""
    plaintext_kept = bool(plaintext.strip())
    design = {"version": 1, "settings": {"bg": bg, "contentBg": color_of(computed.get("messageBackgroundColor")) or bg,
              "text": text_color, "accent": color_of(computed.get("linkColor")) or "#1a5cd6", "font": "gothic",
              "plaintext": plaintext if plaintext_kept else None}, "blocks": converter.blocks}
    converter.warn(APPROXIMATION)
    if plaintext_kept:
        converter.warn("元の静的 TXT を settings.plaintext に保持しました。ブロック編集では自動更新されません。null にすると自動生成に戻ります。")
    if not any(b["type"] == "footer" for b in converter.blocks):
        converter.warn("配信停止リンクのある文章が見つからず、フッターブロックを作っていません。")
    preheader = attrs.get("preheaderTemplate")
    extracted = " ".join(converter.preheaders) or None
    if preheader and preheader.strip() and extracted and preheader != extracted:
        converter.warn("元の preheaderTemplate を優先しました。非表示 HTML のプレヘッダー内容は本文に引き継いでいません。")
    report = {"source": source, "blocks": len(converter.blocks), "subject": attrs.get("subjectTemplate") or "",
              "preheader": preheader if preheader and preheader.strip() else extracted, "plaintext_kept": plaintext_kept,
              "map": converter.report, "warnings": converter.warnings}
    return design, report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--inspect", action="store_true", help="Inspect only; never writes files")
    mode.add_argument("--output", type=Path, help="Create a NEW design file; existing paths are refused")
    args = parser.parse_args(argv)
    try:
        # editor/renderInto read mail-edit/<draft>/design.json; a copy inside work/ is silently ignored
        # and the editor shows the blank starter. Refuse that location before reading anything.
        if args.output is not None and args.output.parent.name == "work":
            raise ConversionError("Do not write design.json inside a draft's work/ folder; the editor never reads it there. "
                                  "Use `me.mjs reuse` instead (it writes mail-edit/<draft>/design.json itself).")
        _, attrs = resource_fields(load_resource(args.source))
        if args.inspect:
            result = inspect(attrs)
        else:
            design, result = convert(attrs)
            text = json.dumps(design, ensure_ascii=False, indent=2) + "\n"
            with args.output.open("x", encoding="utf-8", newline="\n") as target:
                target.write(text)
            result["output"] = str(args.output)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except FileExistsError:
        print("error: Output already exists; choose a new path. Existing files are never overwritten.", file=sys.stderr)
    except (ConversionError, OSError) as exc:
        # All validation messages describe fields only, never JSON values or payloads.
        print("error: " + str(exc), file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
