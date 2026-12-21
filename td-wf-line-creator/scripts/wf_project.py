#!/usr/bin/env python3
"""Generate and maintain the td-wf-line-creator Treasure Workflow project (offline; never pushes or runs).

Commands:
  init           create the project skeleton from wf-template/ and lw-settings.json (adds missing files only)
  secrets        print which TD Workflow secret names must be registered (never values)
  segment-sql    wrap an Audience Studio segment SQL (tdx sg sql) into audience_prod.sql
  add-creative   install an export (messages.json / richmenu.json) as creatives/<id>/ plus root launchers
  enable-prod    record the approved recipient cap and allow production sends for one creative
  disable-prod   block production sends again
  check          lint the project (secrets, quoting, required files, test recipients)
"""
import argparse
import datetime
import json
import re
import shutil
import sys
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent
TEMPLATE = SKILL / "wf-template"
UID_RE = re.compile(r"^U[0-9a-f]{32}$")
IDENT = re.compile(r"^[a-z0-9_]{1,128}$")
COLUMN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
CREATIVE_ID = re.compile(r"^[a-z][a-z0-9_]{1,39}$")
SECRET = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
TEST_MAX = 20
# TD current stable custom-script image (docs: workflows/customscript/custom-scripts-docker-images). Keep in sync with wf-template/creative/*.tmpl
DOCKER_IMAGE = "treasuredata/customscript-python:3.12.11-td4"


class Fail(Exception):
    pass


def jdump(v):
    return json.dumps(v, ensure_ascii=False, indent=2) + "\n"


def load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise Fail(f"JSONを読めません: {path}: {e}")


def write_new(path, text, overwrite=False):
    path = Path(path)
    if path.is_symlink():
        raise Fail(f"シンボリックリンクには書き込みません: {path}")
    if path.exists() and not overwrite:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return True


def project(path, must_exist=True):
    p = Path(path).resolve()
    if p.name != "td-wf-line-creator":
        raise Fail("プロジェクトフォルダ名は td-wf-line-creator にしてください")
    if must_exist and not (p / "lw-settings.json").is_file():
        raise Fail("lw-settings.json がありません。先に init を実行してください")
    return p


def validate_settings(s):
    errors = []
    if s.get("format") != "td-wf-line-settings" or s.get("version") != 1:
        errors.append("format/version は td-wf-line-settings / 1 にしてください")
    if not IDENT.match(s.get("main_db", "")):
        errors.append("main_db（WFのメインDB）は英小文字・数字・_ で指定してください")
    if s.get("td_endpoint", "api.treasuredata.com") not in ("api.treasuredata.com", "api.treasuredata.co.jp", "api.eu01.treasuredata.com", "api.ap02.treasuredata.com"):
        errors.append("td_endpoint はTDのAPIエンドポイント（例 api.treasuredata.com / api.treasuredata.co.jp）にしてください")
    sec = s.get("secrets", {})
    for k in ("td_apikey", "line_token"):
        if not SECRET.match(sec.get(k, "")):
            errors.append(f"secrets.{k} にシークレット名を指定してください")
    if sec.get("mapping_salt") and not SECRET.match(sec["mapping_salt"]):
        errors.append("secrets.mapping_salt の名前が不正です")
    ps = s.get("profile_source") or {}
    if ps.get("enabled"):
        if not IDENT.match(ps.get("database", "")) or not IDENT.match(ps.get("table", "")):
            errors.append("profile_source.database / table を指定してください")
        for k in ("line_uid_column", "key_column"):
            if ps.get(k) and not COLUMN.match(ps[k]):
                errors.append(f"profile_source.{k} が列名として不正です")
        if not ps.get("line_uid_column"):
            errors.append("profile_source.line_uid_column（LINE UIDの列）を指定してください")
    rm = s.get("richmenu") or {}
    if rm.get("link_method", "connector") not in ("connector", "api"):
        errors.append("richmenu.link_method は connector か api です")
    if rm.get("link_method", "connector") == "connector" and rm.get("line_connection") and not re.match(r"^[^\"\n\r]{1,200}$", rm["line_connection"]):
        errors.append("richmenu.line_connection（LINE Messaging認証名）が不正です")
    for e in s.get("notify_to", []):
        if not re.match(r"^[^@\s\"]+@[^@\s\"]+\.[^@\s\"]+$", e):
            errors.append(f"notify_to のメールアドレスが不正です: {e}")
    wl = s.get("weblog") or {}
    if wl.get("enabled"):
        for k in ("database", "table"):
            if not IDENT.match(wl.get(k, "")):
                errors.append(f"weblog.{k} を指定してください")
        for k in ("url_column", "cookie_column", "member_id_column"):
            if wl.get(k) and not COLUMN.match(wl[k]):
                errors.append(f"weblog.{k} が列名として不正です")
    if errors:
        raise Fail("設定エラー:\n- " + "\n- ".join(errors))
    return s


def render(name, mapping):
    text = (TEMPLATE / name).read_text(encoding="utf-8")
    for k, v in mapping.items():
        text = text.replace(k, v)
    left = re.findall(r"__[A-Z_]+__", text)
    if left:
        raise Fail(f"テンプレートの置換漏れ: {name}: {sorted(set(left))}")
    return text


def cmd_init(a):
    p = project(a.project_dir, must_exist=False)
    s = validate_settings(load(a.settings))
    p.mkdir(parents=True, exist_ok=True)
    created = []
    for rel in ("common/__init__.py", "common/lw_common.py", "common/line_send.py", "common/line_richmenu.py", "common/sql/ddl_store.sql", "common/sql/ddl_mapping.sql", "common/sql/ddl_registry.sql"):
        src = TEMPLATE / rel
        text = src.read_text(encoding="utf-8") if src.exists() else ""
        if write_new(p / rel, text, overwrite=a.refresh_common and rel.endswith(".py")):
            created.append(rel)
    rm = s.get("richmenu") or {}
    if write_new(p / "config/common.yml", render("config/common.yml.tmpl", {"__MAIN_DB__": s["main_db"], "__TD_ENDPOINT__": s.get("td_endpoint", "api.treasuredata.com"), "__LINE_CONNECTION__": rm.get("line_connection", "")})):
        created.append("config/common.yml")
    if s.get("notify_to"):
        if write_new(p / "common/error.dig", render("common/error.dig.tmpl", {"__NOTIFY_TO_YAML__": "\n".join(f'    - "{e}"' for e in s["notify_to"])})):
            created.append("common/error.dig")
    if write_new(p / "lw-settings.json", jdump(s), overwrite=True):
        created.append("lw-settings.json")
    if write_new(p / "tdx.json", jdump({"workflow_project": p.name})):
        created.append("tdx.json")
    if write_new(p / ".gitignore", "# 実在のLINE UIDをGitに残さない\ncreatives/*/test_recipients.json\ncreatives/*/_history/\n"):
        created.append(".gitignore")
    if (s.get("weblog") or {}).get("enabled") and s["secrets"].get("mapping_salt"):
        wl = s["weblog"]
        if write_new(p / "line_id_mapping.dig", render("launcher/line_id_mapping.dig.tmpl", {})):
            created.append("line_id_mapping.dig")
        if write_new(p / "common/sql/mapping_build.sql", render("common/sql/mapping_build.sql.tmpl", {"__WEBLOG_DB__": wl["database"], "__WEBLOG_TABLE__": wl["table"], "__URL_COL__": wl.get("url_column", "td_url"), "__COOKIE_COL__": wl.get("cookie_column", "td_client_id"), "__MEMBERS_CTE__": (f"  SELECT {wl.get('cookie_column', 'td_client_id')} AS cookie_id, MAX_BY(CAST({wl['member_id_column']} AS VARCHAR), time) AS member_id\n  FROM {wl['database']}.{wl['table']}\n  WHERE TD_INTERVAL(time, '-{int(wl.get('days', 90))}d', 'JST') AND {wl['member_id_column']} IS NOT NULL\n  GROUP BY 1" if wl.get("member_id_column") else "  SELECT CAST(NULL AS VARCHAR) AS cookie_id, CAST(NULL AS VARCHAR) AS member_id WHERE 1 = 0"), "__DAYS__": str(int(wl.get("days", 90))), "__PARAM__": wl.get("param", "trk_id")})):
            created.append("common/sql/mapping_build.sql")
    return {"command": "init", "project": str(p), "created": created, "kept_existing": True, "secrets": secrets_table(s), "pushed": False}


def secrets_table(s):
    sec = s["secrets"]
    rows = [
        {"name": sec["td_apikey"], "value": "TDのAPIキー（書き込み可能なマスターキー）。WF内のクエリ実行と送信結果の書き込みに使う", "required": True},
        {"name": sec["line_token"], "value": "LINE Developersの対象チャネルの「チャネルアクセストークン（長期）」", "required": True},
    ]
    if sec.get("mapping_salt"):
        rows.append({"name": sec["mapping_salt"], "value": "マッピングKEYのハッシュ用の秘密文字列（32文字以上のランダム値。一度決めたら変えない）", "required": True})
    return rows


def cmd_secrets(a):
    p = project(a.project_dir)
    s = load(p / "lw-settings.json")
    return {"command": "secrets", "project_name": p.name, "where": "TDコンソール → Workflows → プロジェクト td-wf-line-creator → Project Settings（歯車）→ Secrets", "secrets": secrets_table(s), "note": "値はチャット・ファイル・Gitに書かない。担当者がTDコンソールで直接登録する"}


def strip_sql(sql):
    sql = sql.strip()
    while sql.endswith(";"):
        sql = sql[:-1].rstrip()
    if ";" in re.sub(r"'(?:[^']|'')*'", "", sql):
        raise Fail("SQLは1文にしてください（; を含めない）")
    return sql


def cmd_segment_sql(a):
    p = project(a.project_dir)
    s = load(p / "lw-settings.json")
    ps = s.get("profile_source") or {}
    if not ps.get("enabled"):
        raise Fail("profile_source（Audience Studioのcustomers等）が未設定です")
    cols = [x for x in (a.variables or "").split(",") if x]
    for col in cols:
        if not COLUMN.match(col) or col in ("line_uid", "trk_id"):
            raise Fail(f"変数の列名が不正です: {col}")
    seg = strip_sql(Path(a.segment_sql).read_text(encoding="utf-8"))
    key = ps.get("key_column") or "cdp_customer_id"
    select = [f"CAST(p.{ps['line_uid_column']} AS VARCHAR) AS line_uid"] + [f"p.{col}" for col in cols]
    sql = (f"-- 本番の送信対象（Audience Studio セグメント: {a.segment_name}）\n-- 元SQL: tdx sg sql で取得（{datetime.date.today().isoformat()}）。セグメントの条件を変えたら取り直す\n"
           f"WITH seg AS (\n{seg}\n)\nSELECT DISTINCT\n  " + ",\n  ".join(select) +
           f"\nFROM seg s\nJOIN {ps['database']}.{ps['table']} p ON p.{key} = s.{key}\nWHERE p.{ps['line_uid_column']} IS NOT NULL\n")
    out = Path(a.out)
    if out.exists() and not a.overwrite:
        raise Fail(f"出力先が既にあります: {out}")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(sql, encoding="utf-8")
    return {"command": "segment-sql", "out": str(out), "columns": ["line_uid", *cols], "next": "tdx query で LIMIT 10 の読み取り確認をしてから add-creative に渡す"}


def test_sql(s, uids, cols):
    values = ", ".join(f"'{u}'" for u in uids)
    ps = s.get("profile_source") or {}
    if ps.get("enabled") and cols:
        inner = ", ".join([f"CAST({ps['line_uid_column']} AS VARCHAR) AS line_uid"] + cols)
        return (f"-- テスト送信の対象（test_recipients.json と同じUID。変数はプロファイルから取得、無ければ既定値）\n"
                f"SELECT t.line_uid, " + ", ".join(f"p.{c}" for c in cols) +
                f"\nFROM (VALUES {values}) AS t(line_uid)\nLEFT JOIN (\n  SELECT {inner}\n  FROM {ps['database']}.{ps['table']}\n  WHERE {ps['line_uid_column']} IS NOT NULL\n) p ON p.line_uid = t.line_uid\n")
    if cols:
        return f"-- テスト送信の対象（変数の取得元が未設定のため、変数は既定値になります）\nSELECT t.line_uid, " + ", ".join(f"CAST(NULL AS VARCHAR) AS {c}" for c in cols) + f"\nFROM (VALUES {values}) AS t(line_uid)\n"
    return f"-- テスト送信の対象（test_recipients.json と同じUID）\nSELECT t.line_uid\nFROM (VALUES {values}) AS t(line_uid)\n"


def cmd_add_creative(a):
    p = project(a.project_dir)
    s = load(p / "lw-settings.json")
    exp = Path(a.export_dir)
    kind = "message" if (exp / "messages.json").is_file() else "richmenu" if (exp / "richmenu.json").is_file() else None
    if not kind:
        raise Fail("export フォルダに messages.json / richmenu.json がありません（lw.mjs export の出力を指定）")
    payload = load(exp / ("messages.json" if kind == "message" else "richmenu.json"))
    cid = payload.get("creativeId", "")
    if not CREATIVE_ID.match(cid):
        raise Fail("creativeId が不正です")
    uids = load(a.test_recipients).get("line_uids", []) if a.test_recipients else None
    if uids is not None:
        if not uids or len(uids) > TEST_MAX or not all(isinstance(u, str) and UID_RE.match(u) for u in uids) or len(set(uids)) != len(uids):
            raise Fail(f"test_recipients は U+32桁の16進のLINE UIDを1〜{TEST_MAX}件（重複なし）にしてください")
    cdir = p / "creatives" / cid
    exists = cdir.exists()
    if exists and not a.update:
        raise Fail(f"creatives/{cid} は既にあります。内容を差し替えるときは --update（旧ファイルは _history に退避）")
    if not exists and uids is None:
        raise Fail("初回は --test-recipients（テスト送信先のLINE UID）が必要です")
    prod_sql = Path(a.audience_sql).read_text(encoding="utf-8") if a.audience_sql else None
    if prod_sql is not None:
        if not re.search(r"\bline_uid\b", prod_sql):
            raise Fail("本番の対象SQLは line_uid 列を出力してください")
        strip_sql(prod_sql)
    elif not exists:
        raise Fail("初回は --audience-sql（本番の対象SQL）が必要です")
    if exists:
        stamp = datetime.datetime.now().strftime("%Y%m%dT%H%M%S")
        hist = cdir / "_history" / stamp
        hist.mkdir(parents=True)
        for f in cdir.iterdir():
            if f.is_file():
                shutil.copy2(f, hist / f.name)
    cdir.mkdir(parents=True, exist_ok=True)
    old = load(cdir / "creative.json") if (cdir / "creative.json").exists() else {}
    variables = payload.get("variables", []) if kind == "message" else []
    title = a.title or payload.get("name", cid)
    write_new(cdir / ("messages.json" if kind == "message" else "richmenu.json"), jdump(payload), overwrite=True)
    for extra in ("routes.json",):
        if (exp / extra).is_file():
            shutil.copy2(exp / extra, cdir / extra)
    if uids is not None:
        write_new(cdir / "test_recipients.json", jdump({"line_uids": uids}), overwrite=True)
    else:
        uids = load(cdir / "test_recipients.json")["line_uids"]
    if prod_sql is not None:
        write_new(cdir / "audience_prod.sql", prod_sql if prod_sql.endswith("\n") else prod_sql + "\n", overwrite=True)
    write_new(cdir / "audience_test.sql", test_sql(s, uids, variables), overwrite=True)
    creative = {"creative_id": cid, "kind": kind, "title": title, "plan_id": payload.get("planId", ""), "design_sha": payload.get("designSha", ""),
                "send_key": old.get("send_key") if (old.get("send_key") and not a.new_send_key) else f"{cid}_{payload.get('planId', '')}",
                "prod_send_enabled": False, "max_recipients": None, "test_max_recipients": TEST_MAX, "validate_only": False, "dedupe": True, "max_workers": 10,
                "updated_at": datetime.datetime.now().isoformat(timespec="seconds")}
    write_new(cdir / "creative.json", jdump(creative), overwrite=True)
    (cdir / "lw_entry.py").write_text((TEMPLATE / "creative/lw_entry.py").read_text(encoding="utf-8"), encoding="utf-8")
    sec = s["secrets"]
    common = {"__TITLE__": title.replace("\n", " "), "__SECRET_TD_APIKEY__": sec["td_apikey"], "__SECRET_LINE_TOKEN__": sec["line_token"]}
    launchers = []
    if kind == "message":
        mapping_on = ((payload.get("tracking") or {}).get("mapping") or {}).get("enabled") is True
        if mapping_on and not sec.get("mapping_salt"):
            raise Fail("マッピングモードには secrets.mapping_salt の設定が必要です（lw-settings.json）")
        env = f"    LINE_MAPPING_SALT: ${{secret:{sec['mapping_salt']}}}\n" if mapping_on else ""
        write_new(cdir / "run.dig", render("creative/run_message.dig.tmpl", {**common, "__MAPPING_ENV__": env}), overwrite=True)
        for mode in ("test", "prod"):
            launchers.append((f"msg_{cid}__{mode}.dig", mode, "send", f"LINEメッセージ送信（{'テスト' if mode == 'test' else '本番'}）: {title}"))
    else:
        method = (s.get("richmenu") or {}).get("link_method", "connector")
        if method == "connector":
            if not (s.get("richmenu") or {}).get("line_connection"):
                raise Fail("コネクタ方式には richmenu.line_connection（LINE Messaging認証名）が必要です")
            for f in ("link_richmenu.sql", "record_richmenu.sql"):
                shutil.copy2(TEMPLATE / "creative" / f, cdir / f)
            for action in ("link", "unlink"):
                settings = ("    target: rich_menu\n    rich_menu_action: link\n    use_rich_menu_id: true\n    rich_menu_id: ${rich_menu_id}\n    rich_menu_skip_invalid_users: true\n" if action == "link"
                            else "    target: rich_menu\n    rich_menu_action: unlink\n    rich_menu_skip_invalid_users: true\n")
                name = "run.dig" if action == "link" else "run_unlink.dig"
                write_new(cdir / name, render("creative/run_richmenu_connector.dig.tmpl", {**common, "__RESULT_SETTINGS__": settings}), overwrite=True)
        else:
            write_new(cdir / "run.dig", render("creative/run_richmenu_api.dig.tmpl", common), overwrite=True)
        launchers += [(f"rm_{cid}__test.dig", "test", "link", f"リッチメニュー紐付け（テスト）: {title}"),
                      (f"rm_{cid}__test_unlink.dig", "test", "unlink", f"リッチメニュー解除（テスト送信先のみ）: {title}"),
                      (f"rm_{cid}__prod.dig", "prod", "link", f"リッチメニュー紐付け（本番）: {title}")]
    error_block = "_error:\n  +notify:\n    call>: common/error.dig\n" if (p / "common/error.dig").exists() else "# エラー通知は未設定（lw-settings.json の notify_to）\n"
    for fname, mode, action, label in launchers:
        text = render("launcher/launcher.dig.tmpl", {"__TITLE__": label, "__CREATIVE_ID__": cid, "__RUN_MODE__": mode, "__ACTION__": action, "__ERROR_BLOCK__": error_block})
        if kind == "richmenu" and action == "unlink":
            text = text.replace(f"call>: creatives/{cid}/run.dig", f"call>: creatives/{cid}/run_unlink.dig") if (cdir / "run_unlink.dig").exists() else text
        write_new(p / fname, text, overwrite=True)
    return {"command": "add-creative", "creative_id": cid, "kind": kind, "folder": str(cdir), "launchers": [l[0] for l in launchers], "variables": variables,
            "prod_send_enabled": False, "updated": exists, "send_key": creative["send_key"], "pushed": False,
            "next": ["python3 -I wf_project.py check", "tdx wf push（承認後）", f"tdx wf run td-wf-line-creator.{launchers[0][0][:-4]} --dry-run → 説明 → 承認 → 実行"]}


def cmd_enable_prod(a, enable=True):
    p = project(a.project_dir)
    f = p / "creatives" / a.creative_id / "creative.json"
    if not f.is_file():
        raise Fail("creative.json がありません")
    c = load(f)
    if enable:
        if a.max_recipients < 1:
            raise Fail("--max-recipients は1以上")
        c.update({"prod_send_enabled": True, "max_recipients": a.max_recipients, "approved_at": datetime.datetime.now().isoformat(timespec="seconds"), "approved_note": a.note or ""})
    else:
        c.update({"prod_send_enabled": False})
    f.write_text(jdump(c), encoding="utf-8")
    return {"command": "enable-prod" if enable else "disable-prod", "creative_id": a.creative_id, "prod_send_enabled": c["prod_send_enabled"], "max_recipients": c.get("max_recipients"), "pushed": False, "note": "反映には tdx wf push が必要"}


def cmd_check(a):
    p = project(a.project_dir)
    s = load(p / "lw-settings.json")
    errors, warnings = [], []
    try:
        validate_settings(s)
    except Fail as e:
        errors.append(str(e))
    secret_names = {r["name"] for r in secrets_table(s)} if not errors else set()
    for f in sorted(p.rglob("*")):
        if not f.is_file() or "_history" in f.parts:
            continue
        rel = f.relative_to(p).as_posix()
        text = f.read_text(encoding="utf-8", errors="replace")
        if re.search(r"Bearer\s+[A-Za-z0-9+/=]{20,}|[A-Za-z0-9+/]{150,}={0,2}", text) and not rel.endswith((".json",)):
            errors.append(f"{rel}: トークンのような長い文字列があります。シークレットはファイルに書かないでください")
        if f.suffix == ".dig":
            for m in re.finditer(r"\$\{secret:([^}]+)\}", text):
                if m.group(1) not in secret_names:
                    warnings.append(f"{rel}: シークレット {m.group(1)} が lw-settings.json の一覧にありません")
            for m in re.finditer(r'image:\s*"?([^"\s]+)', text):
                if m.group(1) != DOCKER_IMAGE:
                    warnings.append(f"{rel}: Dockerイメージ {m.group(1)} は推奨の {DOCKER_IMAGE} ではありません（add-creative --update で更新）")
            for line in text.splitlines():
                if re.search(r":\s+\$\{[^}]*\?[^}]*:[^}]*\}\s*$", line) and not re.search(r":\s+[\"'].*\$\{", line):
                    errors.append(f"{rel}: 三項演算子の式は引用符で囲んでください: {line.strip()}")
    for cdir in sorted((p / "creatives").glob("*")) if (p / "creatives").exists() else []:
        cid = cdir.name
        c = load(cdir / "creative.json") if (cdir / "creative.json").exists() else {}
        need = ["creative.json", "run.dig", "lw_entry.py", "audience_prod.sql", "audience_test.sql", "test_recipients.json", "messages.json" if c.get("kind") == "message" else "richmenu.json"]
        for n in need:
            if not (cdir / n).is_file():
                errors.append(f"creatives/{cid}: {n} がありません")
        if (cdir / "test_recipients.json").is_file():
            uids = load(cdir / "test_recipients.json").get("line_uids", [])
            if not uids or len(uids) > TEST_MAX or not all(UID_RE.match(u or "") for u in uids):
                errors.append(f"creatives/{cid}: test_recipients.json が不正です")
        if c.get("prod_send_enabled"):
            warnings.append(f"creatives/{cid}: 本番送信が有効です（上限 {c.get('max_recipients')} 件）")
        prefix = "msg_" if c.get("kind") == "message" else "rm_"
        for mode in ("test", "prod"):
            if not (p / f"{prefix}{cid}__{mode}.dig").is_file():
                errors.append(f"{prefix}{cid}__{mode}.dig がありません")
    return {"command": "check", "ok": not errors, "errors": errors, "warnings": warnings, "secrets": sorted(secret_names), "pushed": False}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    x = sub.add_parser("init"); x.add_argument("--project-dir", required=True); x.add_argument("--settings", required=True); x.add_argument("--refresh-common", action="store_true", help="common/*.py をSkillの版で更新する")
    x = sub.add_parser("secrets"); x.add_argument("--project-dir", required=True)
    x = sub.add_parser("segment-sql"); x.add_argument("--project-dir", required=True); x.add_argument("--segment-sql", required=True); x.add_argument("--segment-name", required=True); x.add_argument("--variables", default=""); x.add_argument("--out", required=True); x.add_argument("--overwrite", action="store_true")
    x = sub.add_parser("add-creative"); x.add_argument("--project-dir", required=True); x.add_argument("--export-dir", required=True); x.add_argument("--audience-sql"); x.add_argument("--test-recipients"); x.add_argument("--title"); x.add_argument("--update", action="store_true"); x.add_argument("--new-send-key", action="store_true")
    x = sub.add_parser("enable-prod"); x.add_argument("--project-dir", required=True); x.add_argument("--creative-id", required=True); x.add_argument("--max-recipients", type=int, required=True); x.add_argument("--note")
    x = sub.add_parser("disable-prod"); x.add_argument("--project-dir", required=True); x.add_argument("--creative-id", required=True)
    x = sub.add_parser("check"); x.add_argument("--project-dir", required=True)
    a = ap.parse_args(argv)
    try:
        fn = {"init": cmd_init, "secrets": cmd_secrets, "segment-sql": cmd_segment_sql, "add-creative": cmd_add_creative, "enable-prod": cmd_enable_prod, "disable-prod": lambda v: cmd_enable_prod(v, False), "check": cmd_check}[a.cmd]
        r = fn(a)
        print(jdump(r), end="")
        return 0 if r.get("ok", True) else 1
    except Fail as e:
        print(jdump({"ok": False, "error": str(e)}), end="")
        return 2


if __name__ == "__main__":
    sys.exit(main())
