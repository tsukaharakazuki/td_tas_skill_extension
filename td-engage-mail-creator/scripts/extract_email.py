#!/usr/bin/env python3
"""Offline Engage email helpers: URL parsing, HTML extraction, draft creation and post-registration comparison.

No network access, no credentials, no registration and no sending.
"""
import argparse
from collections import Counter
import difflib
from html.parser import HTMLParser
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit
from uuid import UUID

sys.dont_write_bytecode = True
sys.path.append(str(Path(__file__).resolve().parent))  # python3 -I では、このフォルダが検索先に入らない
from beefree_css import has_mobile_css, is_beefree_html  # noqa: E402


class ExtractionError(ValueError):
    pass


PROFILE_VAR = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
PROFILE_REF = re.compile(r"\bprofile\.([A-Za-z_][A-Za-z0-9_]*)\b")


def load_resource(path):
    """Load one saved CLI response.

    tdx 2026.10.5 prints `--full --json` as a one-element JSON array, so that shape is accepted.
    Multi-element lists and arbitrary wrappers are rejected.
    """
    payload = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if isinstance(payload, list):
        if len(payload) != 1 or not isinstance(payload[0], dict):
            raise ExtractionError("Expected exactly one resource in the JSON array; save a single resource per file.")
        payload = payload[0]
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
        raise ExtractionError("Expected a single JSON:API resource object at .data.")
    return payload


def template_fields(payload):
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), dict):
        raise ExtractionError("Expected a single JSON:API resource object at .data; lists and arbitrary wrappers are not supported.")
    data = payload["data"]
    attrs = data.get("attributes")
    if not isinstance(attrs, dict):
        raise ExtractionError("Missing .data.attributes. Fetch a full JSON:API response (--full --json).")
    return data, attrs


def parse_console_url(value):
    url = urlsplit(value)
    host = url.hostname or ""
    match = re.fullmatch(r"console-next\.([a-z]{2}\d{2})\.treasuredata\.com", host)
    if url.scheme != "https" or not match or url.username or url.password or url.port:
        raise ExtractionError("Use an HTTPS console-next.<site>.treasuredata.com URL without credentials or port.")
    path = re.fullmatch(r"/app/es/([^/]+)/(em|aoc|ooc)/([^/]+)/?", url.path)
    if not path:
        raise ExtractionError("Unsupported console route; resolve the workspace and resource using read-only discovery.")
    workspace, route, message = path.groups()
    try:
        workspace_id, message_id = (str(UUID(x)) for x in (workspace, message))
    except ValueError as exc:
        raise ExtractionError("Workspace and message identifiers must be UUIDs.") from exc
    hint = {"em": "template", "aoc": "always-on-campaign", "ooc": "campaign"}[route]
    return {"site": match.group(1), "workspace_id": workspace_id,
            "message_id": message_id, "route_hint": hint,
            "resource_kind": "unresolved_until_verified"}


class FormattingNewlines(HTMLParser):
    """Change only whitespace-only text nodes; never attribute, comment or CSS/JS data."""

    def __init__(self, source):
        super().__init__(convert_charrefs=False)
        self.source = source
        self.line_starts = [0] + [m.end() for m in re.finditer("\n", source)]
        self.raw_depth = 0
        self.edits = []

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "pre", "textarea"}:
            self.raw_depth += 1

    def handle_endtag(self, tag):
        if tag in {"script", "style", "pre", "textarea"} and self.raw_depth:
            self.raw_depth -= 1

    def handle_data(self, data):
        if self.raw_depth or not re.fullmatch(r"(?:[\s]|\\r\\n|\\n|\\r)+", data):
            return
        new = re.sub(r"\\r\\n|\\n|\\r", "\n", data)
        if new != data:
            line, column = self.getpos()
            start = self.line_starts[line - 1] + column
            self.edits.append((start, start + len(data), new))


def normalize_formatting_newlines(html):
    parser = FormattingNewlines(html)
    parser.feed(html)
    parser.close()
    for start, end, replacement in reversed(parser.edits):
        html = html[:start] + replacement + html[end:]
    return html, len(parser.edits)


def extract_html(payload, kind="auto", unwrap_html_json=False, formatting_newlines=False):
    if kind not in {"auto", "template", "campaign"}:
        raise ExtractionError("Unknown source kind.")
    data, attrs = template_fields(payload)
    email = attrs.get("emailContent")
    email = email if isinstance(email, dict) else {}
    paths = {
        "template": (".data.attributes.htmlTemplate", attrs.get("htmlTemplate")),
        "campaign": (".data.attributes.emailContent.htmlTemplate", email.get("htmlTemplate")),
    }
    if kind == "auto":
        candidates = [key for key, (_, value) in paths.items() if isinstance(value, str) and value.strip()]
        if len(candidates) != 1:
            raise ExtractionError("No unique non-empty HTML field. Specify --kind when ambiguous; Beefree JSON alone cannot be converted by this tool.")
        kind = candidates[0]
    path, html = paths[kind]
    if not isinstance(html, str) or not html.strip():
        raise ExtractionError("Selected HTML field is missing, empty or not a string. Do not reconstruct HTML from beefreeJson.")
    if not unwrap_html_json and html.lstrip().startswith('"'):
        raise ExtractionError("HTML may contain an extra JSON string layer; inspect it and explicitly use --unwrap-html-json if confirmed.")
    if unwrap_html_json:
        try:
            html = json.loads(html)
        except json.JSONDecodeError as exc:
            raise ExtractionError("HTML field is not an extra JSON-encoded string; remove --unwrap-html-json.") from exc
        if not isinstance(html, str):
            raise ExtractionError("Extra JSON decoding did not yield an HTML string.")
    html = html.replace("\r\n", "\n").replace("\r", "\n")
    edits = 0
    if formatting_newlines:
        html, edits = normalize_formatting_newlines(html)
    if not re.search(r"<(?:html|body|table|div|p|a|h[1-6]|img|span)\b", html, flags=re.I):
        raise ExtractionError("No recognizable HTML body markup; inspect the source. Do not globally unescape entities.")
    if "\x00" in html:
        raise ExtractionError("NUL byte found in HTML.")
    metadata = {
        "source_kind": kind, "html_path": path,
        "source_id": data.get("id"), "source_resource_type": data.get("type"),
        "source_editor_type": attrs.get("editorType", email.get("editorType")),
        "formatting_text_nodes_normalized": edits,
        "remaining_literal_newlines": len(re.findall(r"\\r\\n|\\n|\\r", html)),
        "sha256": sha256(html),
    }
    return html, metadata


def sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def q(value):
    """YAML double-quoted scalar. JSON string escaping is valid for these values."""
    return json.dumps(value, ensure_ascii=False)


def make_output_dir(path):
    out = Path(path)
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        raise ExtractionError("output-dir must be a new or empty directory; existing files are never overwritten.")
    out.mkdir(parents=True, exist_ok=True)
    return out


def write_new(path, text):
    with Path(path).open("x", encoding="utf-8", newline="\n") as target:
        target.write(text)


def build_draft(payload, output_dir, name, workspace, converted_html=None, subject_override=None):
    """Create a new grapesjs (HTML editor) template draft from a saved template resource.

    The draft is never pushed here. Writes only into a new/empty output_dir.
    """
    data, attrs = template_fields(payload)
    if data.get("type") != "emailTemplates":
        raise ExtractionError("draft supports template resources only (type emailTemplates). Campaign drafts need a verified mapping first.")
    name, workspace = (name or "").strip(), (workspace or "").strip()
    if not name or not workspace:
        raise ExtractionError("--name and --workspace are required.")
    source_name = str(attrs.get("name") or "").strip()
    if name == source_name:
        raise ExtractionError("New name equals the source name. Push matches by name and would UPDATE the original template. Choose a different name.")
    # Converted HTML is rendered from a separate design.json; never alter the source response.
    html_payload = payload
    if converted_html is not None:
        if attrs.get("editorType") != "beefree":
            raise ExtractionError("--converted-html is only for an explicit Beefree block conversion.")
        html_payload = {"data": {**data, "attributes": {**attrs, "htmlTemplate": converted_html}}}
    html, meta = extract_html(html_payload, "template")
    subject = subject_override if subject_override is not None else attrs.get("subjectTemplate")
    if not isinstance(subject, str) or not subject.strip():
        raise ExtractionError("subjectTemplate is missing or empty; set the subject explicitly before drafting.")
    preheader = attrs.get("preheaderTemplate")
    plaintext = attrs.get("plaintextTemplate") if isinstance(attrs.get("plaintextTemplate"), str) else ""

    warnings = []
    if converted_html is not None:
        warnings.append("Beefree was approximately converted to blocks; review conversion.json for mapping and lost styling.")
    if preheader is not None and not isinstance(preheader, str):
        raise ExtractionError("preheaderTemplate must be a string or null.")
    if subject != subject.strip():
        warnings.append("Subject has leading/trailing whitespace; kept as in the source. Trim it if unintended.")
    if is_beefree_html(html) and not has_mobile_css(html):
        warnings.append("Beefree-origin HTML has lost its mobile CSS (removed by Engage before 2026-12). Find the original Beefree template and run restore_beefree_css.py --from it (or --generic) before review.")
    corpus = "\n".join([html, subject, preheader or "", plaintext])
    declared = set()
    variables = []
    for var in attrs.get("templateVariables") or []:
        var_name = var.get("name") if isinstance(var, dict) else None
        if not isinstance(var_name, str) or not PROFILE_VAR.fullmatch(var_name):
            raise ExtractionError("Unsupported variable name in source; map it by hand.")
        declared.add(var_name)
        preview = "{{profile." + var_name + "}}"
        if var.get("previewValue") != preview:
            warnings.append(f"variable {var_name}: source previewValue {var.get('previewValue')!r} is not a Liquid profile tag; draft uses {preview}. Confirm the parent-segment column with tdx ps desc.")
        if not re.search(r"\bprofile\." + re.escape(var_name) + r"\b", corpus):
            warnings.append(f"variable {var_name} is declared but not referenced in the content; confirm it is needed.")
        default = var.get("defaultValue") or ""
        if not default:
            warnings.append(f"variable {var_name}: no default_value; set one if its non-null rate is below 100%.")
        variables.append({"name": var_name, "display_name": var.get("displayName") or var_name,
                          "preview": preview, "default": default})
    for used in sorted(set(PROFILE_REF.findall(corpus)) - declared):
        warnings.append(f"content uses profile.{used} but no variable is declared for it; add it after confirming the column.")

    lines = ["type: template", f"name: {q(name)}", f"workspace: {q(workspace)}",
             "editor_type: grapesjs", f"subject: {q(subject)}"]
    if preheader is not None:
        lines.append(f"preheader: {q(preheader)}")
    lines.append("html_file: email.html")
    if plaintext.strip():
        lines.append("plaintext_file: email.txt")
    if variables:
        lines.append("variables:")
        for var in variables:
            lines.append(f"  - name: {q(var['name'])}")
            lines.append(f"    display_name: {q(var['display_name'])}")
            lines.append(f"    preview_value: {q(var['preview'])}")
            if var["default"]:
                lines.append(f"    default_value: {q(var['default'])}")
    else:
        lines.append("variables: []")
    yaml_text = "\n".join(lines) + "\n"

    out = make_output_dir(output_dir)
    files = {"email.yaml": yaml_text, "email.html": html, "subject.txt": subject + "\n"}
    if plaintext.strip():
        files["email.txt"] = plaintext
    if preheader is not None:
        files["preheader.txt"] = preheader + "\n"
    report = {
        "source_id": meta["source_id"], "source_editor_type": meta["source_editor_type"],
        "name": name, "workspace": workspace, "editor_type": "grapesjs",
        "files": sorted(files), "html_sha256": meta["sha256"],
        "warnings": warnings,
        "next": "Run template validate, then push with explicit --workspace and --dry-run. Do not push without approval.",
    }
    for fname, text in files.items():
        write_new(out / fname, text)
    write_new(out / "draft-report.json", json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


class Inventory(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags = Counter()
        self.links = []
        self.images = []
        self.text = []
        self.comments = 0
        self.hidden = []

    def handle_starttag(self, tag, attrs):
        self.tags[tag] += 1
        values = dict(attrs)
        if tag == "a":
            self.links.append(values.get("href"))
        if tag == "img":
            self.images.append((values.get("src"), values.get("alt"), values.get("width"), values.get("height")))
        if tag in {"script", "style"}:
            self.hidden.append(tag)

    def handle_endtag(self, tag):
        if self.hidden and self.hidden[-1] == tag:
            self.hidden.pop()

    def handle_comment(self, data):
        self.comments += 1

    def handle_data(self, data):
        if not self.hidden and data.strip():
            self.text.append(re.sub(r"\s+", " ", data).strip())


def inventory(html):
    parser = Inventory()
    parser.feed(html)
    parser.close()
    return {"tags": dict(parser.tags), "links": parser.links, "images": parser.images,
            "visible_text": parser.text, "comments": parser.comments,
            "style_blocks": parser.tags.get("style", 0)}


def compare_payloads(source, registered, expect_name=None, original_current=None):
    """Compare a saved source with a re-fetched registered template.

    'must' checks decide the exit status. 'informational' lists server sanitization changes to review.
    """
    _, sa = template_fields(source)
    _, ra = template_fields(registered)
    source_html, _ = extract_html(source, "template")
    registered_html, _ = extract_html(registered, "template")
    before, after = inventory(source_html), inventory(registered_html)
    must = {
        "workspace_matches": sa.get("workspaceId") == ra.get("workspaceId"),
        "editor_is_grapesjs": ra.get("editorType") == "grapesjs",
        "name_matches": expect_name is None or ra.get("name") == expect_name,
        "subject_exact": sa.get("subjectTemplate") == ra.get("subjectTemplate"),
        "preheader_exact": sa.get("preheaderTemplate") == ra.get("preheaderTemplate"),
        "plaintext_exact": sa.get("plaintextTemplate") == ra.get("plaintextTemplate"),
        "variables_exact": sa.get("templateVariables") == ra.get("templateVariables"),
        "visible_text_exact": before["visible_text"] == after["visible_text"],
        "links_exact": before["links"] == after["links"],
        "images_exact": before["images"] == after["images"],
    }
    if original_current is not None:
        _, ca = template_fields(original_current)
        must["original_unchanged"] = ca == sa
    tag_changes = {t: after["tags"].get(t, 0) - before["tags"].get(t, 0)
                   for t in sorted(set(before["tags"]) | set(after["tags"]))
                   if after["tags"].get(t, 0) != before["tags"].get(t, 0)}
    info = {
        "html_exact": source_html == registered_html,
        "html_chars_before": len(source_html), "html_chars_after": len(registered_html),
        "html_sha256_registered": sha256(registered_html),
        "comments_before": before["comments"], "comments_after": after["comments"],
        "style_blocks_before": before["style_blocks"], "style_blocks_after": after["style_blocks"],
        "tag_count_changes": tag_changes,
    }
    diff = "\n".join(difflib.unified_diff(source_html.splitlines(), registered_html.splitlines(),
                                          fromfile="source.html", tofile="registered.html", lineterm=""))
    ok = all(must.values())
    return ok, {"ok": ok, "must_pass": must, "informational": info}, diff


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    url_parser = commands.add_parser("parse-url", help="Parse a console URL without network access")
    url_parser.add_argument("url")

    extract = commands.add_parser("extract", help="Extract saved HTML from one full API response")
    extract.add_argument("response", type=Path)
    extract.add_argument("--output", required=True, type=Path)
    extract.add_argument("--kind", choices=["auto", "template", "campaign"], default="auto")
    extract.add_argument("--unwrap-html-json", action="store_true", help="Explicitly decode one extra JSON string layer")
    extract.add_argument("--normalize-formatting-newlines", action="store_true",
                         help="Decode literal newlines only in whitespace-only HTML text nodes")

    draft = commands.add_parser("draft", help="Create a new HTML-editor (grapesjs) draft in a new folder; never pushes")
    draft.add_argument("response", type=Path)
    draft.add_argument("--output-dir", required=True, type=Path)
    draft.add_argument("--name", required=True, help="New template name; must differ from the source name")
    draft.add_argument("--workspace", required=True, help="Destination workspace name (also pass --workspace to push)")
    draft.add_argument("--converted-html", type=Path, help="HTML rendered from a Beefree block conversion; source is never modified")
    draft.add_argument("--subject", help="Explicit user-provided subject, for a source with no subject")

    compare = commands.add_parser("compare", help="Compare a saved source with a re-fetched registered template")
    compare.add_argument("source", type=Path)
    compare.add_argument("registered", type=Path)
    compare.add_argument("--expect-name")
    compare.add_argument("--original-current", type=Path, help="Re-fetched source, to prove the original was not changed")
    compare.add_argument("--html-diff", type=Path, help="New file path for the unified diff")

    args = parser.parse_args(argv)
    try:
        if args.command == "parse-url":
            result = parse_console_url(args.url)
        elif args.command == "extract":
            payload = load_resource(args.response)
            html, result = extract_html(payload, args.kind, args.unwrap_html_json, args.normalize_formatting_newlines)
            write_new(args.output, html)
            result["output"] = str(args.output)
        elif args.command == "draft":
            converted = args.converted_html.read_text(encoding="utf-8") if args.converted_html else None
            result = build_draft(load_resource(args.response), args.output_dir, args.name, args.workspace,
                                 converted_html=converted, subject_override=args.subject)
        else:
            original = load_resource(args.original_current) if args.original_current else None
            ok, result, diff = compare_payloads(load_resource(args.source), load_resource(args.registered),
                                                args.expect_name, original)
            if args.html_diff:
                write_new(args.html_diff, diff + "\n")
                result["html_diff"] = str(args.html_diff)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if ok else 2
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (ExtractionError, ValueError, OSError) as exc:
        # Never print raw API responses; they may contain private content.
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
