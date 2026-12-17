#!/usr/bin/env python3
"""Offline heuristics for email drafts. Not a sanitizer, Liquid renderer or legal audit."""
import argparse
import hashlib
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

sys.dont_write_bytecode = True
sys.path.append(str(Path(__file__).resolve().parent))  # python3 -I では、このフォルダが検索先に入らない
from beefree_css import has_mobile_css, is_beefree_html  # noqa: E402

PROFILE = re.compile(r"\bprofile\.([A-Za-z_][A-Za-z0-9_]*)")
UNSUB_TEXT = re.compile(r"配信停止|配信解除|購読停止|unsubscribe|opt-?out", re.I)
PLACEHOLDER = re.compile(r"\b(?:REPLACE_[A-Z0-9_]+|TODO|FIXME)\b|https?://(?:www\.)?example\.(?:com|org|net|invalid)\b", re.I)


class EmailParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.errors = []
        self.warnings = []
        self.hrefs = []
        self.tags = set()
        self.unsubscribe_links = []
        self._text = ""
        self._link = None

    def handle_data(self, data):
        self._text = (self._text + data)[-80:]
        if self._link is not None:
            self._link["text"] += data

    def handle_endtag(self, tag):
        if tag == "a" and self._link is not None:
            link, self._link = self._link, None
            # 配信停止リンク: URL・リンクの文言・直前の文のどれかに「配信停止」などがあるもの
            if UNSUB_TEXT.search(link["href"]) or UNSUB_TEXT.search(link["text"]) or UNSUB_TEXT.search(link["before"]):
                self.unsubscribe_links.append(link["href"])
            self._text = ""  # 前のリンクの「配信停止」を次のリンクの文脈にしない

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        attrs = dict(attrs)
        if tag in {"script", "iframe", "object", "embed", "form", "input", "button", "video", "audio", "svg", "link", "base"}:
            self.errors.append("Unsupported or active element: " + tag)
        for name, value in attrs.items():
            if name.startswith("on"):
                self.errors.append("Event handler attribute: " + name)
            if name in {"srcdoc", "srcset"}:
                self.errors.append("Review/remove unsupported attribute: " + name)
            if name == "style" and re.search(r"expression\s*\(|javascript\s*:|@import", value or "", re.I):
                self.errors.append("Unsafe inline CSS")
            if name not in {"href", "src", "background"}:
                continue
            value = (value or "").strip()
            if name == "href":
                self.hrefs.append(value)
                if tag == "a":
                    self._link = {"href": value, "text": "", "before": self._text[-30:]}
                    self._text = ""
            if not value:
                self.errors.append("Empty " + name)
            elif "{{" in value or "{%" in value:
                self.warnings.append("Dynamic URL needs rendered verification")
            else:
                parsed = urlsplit(value)
                scheme = parsed.scheme.lower()
                allowed = {"https", "http", "mailto"} if name == "href" else {"https", "http"}
                if scheme not in allowed:
                    self.errors.append("Unsupported/relative URL in " + name)
                if scheme in {"https", "http"} and not parsed.netloc:
                    self.errors.append("HTTP URL has no host in " + name)
                if re.search(r"[\r\n\t]", value):
                    self.errors.append("Control character in URL")
        if tag == "img" and not attrs.get("alt"):
            self.warnings.append("Image lacks descriptive alt; inspect whether it carries essential text")

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)


def check_email(html, subject, plaintext, variables=(), unsubscribe_markers=(), preheader=None):
    parser = EmailParser()
    try:
        parser.feed(html)
        parser.close()
    except ValueError:
        parser.errors.append("Malformed HTML/URL; inspect the draft")
    errors, warnings = parser.errors, parser.warnings
    if not subject.strip():
        errors.append("Subject is empty")
    if preheader is not None and len(preheader) > 220:
        errors.append("Preheader exceeds 220 characters")
    if not plaintext.strip():
        errors.append("Plaintext is empty")
    if not parser.tags.intersection({"html", "body", "table", "div", "p", "a", "h1", "h2", "img", "span"}):
        errors.append("HTML body markup is missing")
    combined = "\n".join((html, subject, plaintext, preheader or ""))
    if PLACEHOLDER.search(combined):
        errors.append("Unresolved scaffold/example placeholders remain")
    used = set(PROFILE.findall(combined))
    missing = sorted(used - set(variables))
    if missing:
        errors.append("Undeclared profile variables: " + ", ".join(missing))
    if "profile[" in combined or "profile [" in combined:
        warnings.append("Bracket/dynamic profile access needs manual variable mapping")
    # 配信停止: --unsubscribe-marker が無ければ、HTML 内の配信停止リンク（元テンプレートの実 URL など）をそのまま使う
    def usable_unsubscribe(url):
        if not url or PLACEHOLDER.search(url):
            return False
        if url.startswith(("{{", "{%")):
            return True
        try:
            parsed = urlsplit(url)
            return parsed.scheme.lower() in {"http", "https"} and bool(parsed.hostname)
        except ValueError:
            return False
    found = [u for u in dict.fromkeys(parser.unsubscribe_links) if usable_unsubscribe(u)]
    if not unsubscribe_markers:
        if not found:
            errors.append("No unsubscribe link found in HTML; add one or pass --unsubscribe-marker")
        for url in found:
            if "{{" not in url and "{%" not in url and url not in plaintext:
                warnings.append("Unsubscribe URL in HTML is missing from plaintext: " + url)
    for marker in unsubscribe_markers:
        if not marker or not any(marker in href for href in parser.hrefs):
            errors.append("Verified unsubscribe marker is missing from HTML links")
        if not marker or marker not in plaintext:
            errors.append("Verified unsubscribe marker is missing from plaintext")
    html_urls = {href for href in parser.hrefs if href.startswith(("http://", "https://"))}
    text_urls = {url.rstrip(".,;、。）」】") for url in re.findall(r"https?://[^\s<>\"']+", plaintext)}
    if html_urls != text_urls:
        warnings.append("HTML/plaintext URL sets differ; compare destinations, UTM and unsubscribe manually")
    if set(PROFILE.findall(html + subject)) != set(PROFILE.findall(plaintext + subject)):
        warnings.append("HTML/plaintext profile-variable sets differ")
    if is_beefree_html(html) and not has_mobile_css(html):
        errors.append("Beefree HTML lost its mobile CSS (@media for .row-content); restore it with restore_beefree_css.py")
    if re.search(r"\\r\\n|\\n|\\r", html):
        warnings.append("Literal newline escapes remain; inspect their context, do not blindly replace")
    if "charset" not in html.lower():
        warnings.append("Declare UTF-8 charset in a full HTML document")
    return {
        "ok": not errors, "errors": sorted(set(errors)), "warnings": sorted(set(warnings)),
        "profile_variables": sorted(used), "unsubscribe_links": found, "html_link_count": len(parser.hrefs),
        "sha256": {"html": hashlib.sha256(html.encode()).hexdigest(),
                   "plaintext": hashlib.sha256(plaintext.encode()).hexdigest(),
                   "subject": hashlib.sha256(subject.encode()).hexdigest()},
        "limits": "Heuristic checks only; visual review, Liquid samples, factual/compliance review and saved-server comparison remain required.",
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("html", type=Path)
    parser.add_argument("--subject-file", required=True, type=Path)
    parser.add_argument("--plaintext", required=True, type=Path)
    parser.add_argument("--preheader-file", type=Path)
    parser.add_argument("--variable", action="append", default=[], help="Declared YAML variable name; repeat as needed")
    parser.add_argument("--unsubscribe-marker", action="append", default=[], help="Opt-out URL or Liquid marker that must appear in HTML and plaintext; repeat as needed. Omit to use the unsubscribe links found in the HTML")
    args = parser.parse_args(argv)
    try:
        read = lambda path: path.read_text(encoding="utf-8-sig")
        result = check_email(read(args.html), read(args.subject_file).rstrip("\r\n"),
                             read(args.plaintext), args.variable, args.unsubscribe_marker,
                             read(args.preheader_file).rstrip("\r\n") if args.preheader_file else None)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["ok"] else 2
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
