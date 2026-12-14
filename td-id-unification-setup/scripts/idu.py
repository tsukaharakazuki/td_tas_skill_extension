#!/usr/bin/env python3
"""Offline ID Unification planner. Standard library only; never contacts TD."""
import argparse
import collections
import datetime as dt
import html
import json
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

IDENT = re.compile(r"[a-z][a-z0-9_]{0,62}\Z")
NORMALIZATIONS = {"exact", "trim", "trim_lower_email"}
ENDPOINTS = {
    "us": "https://api-cdp.treasuredata.com",
    "tokyo": "https://api-cdp.treasuredata.co.jp",
    "eu": "https://api-cdp.eu01.treasuredata.com",
    "korea": "https://api-cdp.ap02.treasuredata.com",
}
SOURCE_URL = "https://docs.treasure.ai/ja/products/customer-data-platform/id-unification"
STATUS = "設計・未実行"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def identifier(value, label):
    require(isinstance(value, str) and IDENT.fullmatch(value), f"{label}: 小文字英数と_の安全な識別子が必要です")
    return value


def unique(items, key, label):
    require(isinstance(items, list) and items, f"{label}は空にできません")
    result = {}
    for item in items:
        require(isinstance(item, dict), f"{label}の要素はobjectです")
        name = identifier(item.get(key), label)
        require(name not in result, f"{label}重複: {name}")
        result[name] = item
    return result


def safe_text(value, label, limit=4000):
    require(isinstance(value, str) and len(value) <= limit, f"{label}は{limit}文字以内の文字列です")
    require(all(c in '\n\t\r' or 32 <= ord(c) <= 0xD7FF or 0xE000 <= ord(c) <= 0xFFFD or 0x10000 <= ord(c) <= 0x10FFFF for c in value), f"{label}にXMLで利用できない文字は使えません")
    require('${' not in value, f"{label}にテンプレート式は使えません")
    return value


def fields(item, allowed, label):
    require(isinstance(item, dict), label + "はobjectです")
    require(set(item) <= set(allowed.split()), label + "に未対応のフィールドがあります: " + ", ".join(sorted(set(item) - set(allowed.split()))))


def validate(plan):
    require(isinstance(plan, dict) and type(plan.get("schema_version")) is int and plan["schema_version"] == 1, "schema_versionは整数1です")
    fields(plan, "schema_version title status project unification_name staging_database output_database region entity keys sources canonical_ids master_tables quality_evidence exclusions open_questions approvals", "plan")
    identifier(plan.get("project"), "project")
    identifier(plan.get("unification_name"), "unification_name")
    identifier(plan.get("staging_database"), "staging_database")
    identifier(plan.get("output_database"), "output_database")
    require(plan["output_database"] == "cdp_unification_" + plan["unification_name"], "output_databaseはサービス固定のcdp_unification_<unification_name>です")
    require(plan["staging_database"] != plan["output_database"], "ステージDBとサービス出力DBを分離してください")
    require(plan.get("region") in ENDPOINTS, "regionはus/tokyo/eu/koreaです")
    require(plan.get("entity") in {"person", "household", "device"}, "entityをperson/household/deviceから選びます")
    safe_text(plan.get("title", "ID統合設計"), "title")
    require(plan.get("status", "design_unexecuted") == "design_unexecuted", "この生成器は未実行設計専用です。実機結果は別の証跡として保存してください")
    keys = unique(plan.get("keys"), "name", "keys")
    for name, key in keys.items():
        fields(key, "name logical_name namespace semantic shared", "key")
        identifier("k_" + name, "normalization output key")
        require(name not in {"time", "cdp_customer_id", "canonical_id"}, "key名がサービス予約列と衝突します")
        identifier(key.get("namespace"), f"{name}.namespace")
        require(key.get("semantic") in {"member_id", "email", "phone", "cookie_id", "other_id"}, f"{name}: semantic不正")
        require(type(key.get("shared")) is bool, f"{name}: sharedを明示してください")
        require(key.get("shared") is False, f"{name}: 共有IDはこの保守的なv1の統合キーに利用できません")
        safe_text(key.get("logical_name", name), f"{name}.logical_name")
    sources = unique(plan.get("sources"), "alias", "sources")
    require(len(sources) <= 255, "サービス上限は255 tablesです")
    key_occurrences = collections.Counter(m.get("key") for src in sources.values() for m in src.get("key_mappings", []) if isinstance(m,dict))
    require(all(n <= 32 for n in key_occurrences.values()), "同じkeyの全table出現回数は32以下です")
    source_pairs = set()
    normalized_outputs = set()
    mapped_keys = set()
    for alias, src in sources.items():
        fields(src, "alias database table window sample_window columns key_mappings", "source")
        db = identifier(src.get("database"), f"{alias}.database")
        tbl = identifier(src.get("table"), f"{alias}.table")
        require(db not in {plan["output_database"], plan["staging_database"]}, "入力DBとステージ/出力DBを分離してください")
        require((db, tbl) not in source_pairs, "同じDB/TBLを重複登録できません")
        source_pairs.add((db, tbl))
        cols = unique(src.get("columns"), "name", f"{alias}.columns")
        require("time" in cols, f"{alias}: Unix秒のtime列が必要です")
        require(cols["time"].get("type") == "bigint", f"{alias}.timeはbigintです")
        for col, definition in cols.items():
            fields(definition, "name type logical_name purpose", "column")
            identifier("a_" + col, "attribute staging column")
            require(definition.get("type") in {"varchar", "bigint", "double", "boolean"}, f"{alias}.{col}: v1はvarchar/bigint/double/booleanのみ")
            safe_text(definition.get("logical_name", col), f"{alias}.{col}.logical_name")
            safe_text(definition.get("purpose", "未記入"), f"{alias}.{col}.purpose")
        window = src.get("window", {})
        fields(window, "start end", "window")
        require(type(window.get("start")) is int and type(window.get("end")) is int and 0 <= window["start"] < window["end"], f"{alias}: timeの半開区間start/end(Unix秒)が必要です")
        require(window["end"] <= 4102444800, f"{alias}: endが2100年より先です")
        sample = src.get("sample_window", {})
        fields(sample, "start end", "sample_window")
        require(type(sample.get("start")) is int and type(sample.get("end")) is int and window["start"] <= sample["start"] < sample["end"] <= window["end"], f"{alias}: sample_windowはWF本番window内で明示してください")
        require(sample["end"] - sample["start"] <= 7 * 86400, "調査サンプル期間は最大7日です。WF対象期間とは別に指定します")
        mappings = src.get("key_mappings")
        require(isinstance(mappings, list) and 1 <= len(mappings) <= 32, f"{alias}: key_mappingsは1〜32です")
        seen = set()
        for mapping in mappings:
            require(isinstance(mapping, dict), f"{alias}: key mapping不正")
            fields(mapping, "column key namespace normalization normalization_confirmed invalid_values", "key mapping")
            column, key = mapping.get("column"), mapping.get("key")
            require(column in cols and column != "time", f"{alias}: 未定義/予約入力列 {column}")
            require(key in keys and key not in seen, f"{alias}: 未定義/重複key {key}")
            require(mapping.get("namespace") == keys[key]["namespace"], f"{alias}.{column}: keyのnamespaceが一致しません")
            norm = mapping.get("normalization")
            require(norm in NORMALIZATIONS, f"{alias}.{column}: normalization不正")
            require(norm == "exact" or mapping.get("normalization_confirmed") is True, f"{alias}.{column}: 正規化の明示確認が必要です")
            require(norm != "trim_lower_email" or keys[key]["semantic"] == "email", "メール以外を小文字化しません")
            values = mapping.get("invalid_values", [])
            require(isinstance(values, list) and len(values) <= 100, "invalid_valuesは100要素以内です")
            for value in values:
                safe_text(value, "invalid value", 200)
            seen.add(key)
            mapped_keys.add(key)
        out = "stg_" + alias
        identifier(out, "staging table")
        normalized_outputs.add(out)
    require(mapped_keys == set(keys), "全keysに少なくとも1つの入力mappingが必要です")
    for key in keys:
        modes = {m["normalization"] for s in sources.values() for m in s["key_mappings"] if m["key"] == key}
        require(len(modes) == 1, f"{key}: v1は同じkeyに同じ正規化方法を指定してください")
    canonicals = unique(plan.get("canonical_ids"), "name", "canonical_ids")
    for name, canonical in canonicals.items():
        fields(canonical, "name merge_by_keys source_tables merge_iterations", "canonical")
        identifier(name, "canonical name")
        iterations = canonical.get("merge_iterations", 3)
        require(type(iterations) is int and 1 <= iterations <= 100, "merge_iterationsは1〜100の整数です（v1の運用上限。サービス上限ではありません）")
        merge = canonical.get("merge_by_keys")
        require(isinstance(merge, list) and merge and len(merge) == len(set(merge)) and set(merge) <= set(keys), f"{name}: merge_by_keys不正")
        aliases = canonical.get("source_tables")
        require(isinstance(aliases, list) and aliases and len(aliases) == len(set(aliases)) and set(aliases) <= set(sources), f"{name}: source_tables不正")
        present = {m["key"] for alias in aliases for m in sources[alias]["key_mappings"]}
        require(set(merge) <= present, f"{name}: 対象sourceにmerge keyがありません")
        staged_columns = {"time", "cdp_customer_id", "canonical_id"} | {"k_"+k for k in keys} | {"a_"+c["name"] for s in sources.values() for c in s["columns"]}
        require(name not in keys and name not in staged_columns, f"{name}: canonical名とkey/ステージ/予約列の衝突")
    require(len(canonicals) == 1, "v1は全入力をカバーする統合ID1つです。複数IDは別途詳細設計してください")
    covering = next(iter(canonicals.values()))
    require(set(covering["source_tables"]) == set(sources), "v1の統合IDは全入力sourceをカバーしてください")
    require(set(covering["merge_by_keys"]) == set(keys), "v1では全定義keyを統合IDのmerge_by_keysに含めてください")
    masters = unique(plan.get("master_tables"), "name", "master_tables")
    require(len(masters) == 1, "v1のマスターは1つです。複数出力は詳細設計してください")
    output_names = {"enriched_" + alias for alias in sources}
    for cid in canonicals:
        output_names.update(cid + suffix for suffix in ("_lookup", "_keys", "_tables", "_graph", "_result_key_stats", "_source_key_stats"))
    for table_name in output_names:
        identifier(table_name, "service output table")
    for name, master in masters.items():
        fields(master, "name canonical_id attributes", "master")
        require(name not in output_names and not any(name.startswith(cid+"_graph_") for cid in canonicals), f"出力名重複: {name}")
        output_names.add(name)
        canonical = master.get("canonical_id")
        require(canonical in canonicals, f"{name}: canonical_id不明")
        attrs = master.get("attributes", [])
        require(isinstance(attrs, list) and attrs, f"{name}: attributesが必要です")
        names = set()
        for attr in attrs:
            fields(attr, "name logical_name source column strategy", "attribute")
            out = identifier(attr.get("name"), "attribute name")
            require(out not in names and out not in canonicals and out not in {"time", "cdp_customer_id", "canonical_id"}, f"{name}: attribute名衝突 {out}")
            names.add(out)
            alias, column = attr.get("source"), attr.get("column")
            require(alias in sources and alias in canonicals[canonical]["source_tables"], f"{name}: attribute source不明/対象外")
            require(column in {c["name"] for c in sources[alias]["columns"]} and column != "time", f"{name}: attribute column不明/予約列")
            require(attr.get("strategy") in {"first", "last"}, "attribute strategyはfirst/lastです")
            safe_text(attr.get("logical_name", out), "attribute logical_name")
    require(not (set(keys) & set(canonicals)), "keyとcanonical名の衝突")
    for field in ("exclusions", "open_questions", "approvals"):
        require(isinstance(plan.get(field, []), list), f"{field}はlistです")
        for value in plan.get(field, []):
            safe_text(value, field)
    require(isinstance(plan.get("quality_evidence", []), list), "quality_evidenceはlistです")
    for evidence in plan.get("quality_evidence", []):
        require(isinstance(evidence, dict), "quality_evidence要素はobjectです")
        fields(evidence, "scope metric value job_id observed_at notes", "quality_evidence")
        require(evidence.get("scope") in {"sample", "population", "unknown"}, "evidence.scope不正")
        for key in ("metric", "value", "job_id", "observed_at", "notes"):
            value = evidence.get(key)
            require(value is None or isinstance(value, (str, int, float)) and not isinstance(value, bool), "evidenceの値不正")
            if isinstance(value, str): safe_text(value, "evidence " + key)
    return plan


def load(path):
    with open(path, encoding="utf-8") as f:
        return validate(json.load(f))


def literal(value):
    return "'" + str(value).replace("'", "''") + "'"


def sql_ident(value):
    """Quote already validated TD names, including SQL reserved words."""
    return '"' + identifier(value, "SQL identifier") + '"'


def normalized(mapping):
    value = f"CAST({sql_ident(mapping['column'])} AS VARCHAR)"
    if mapping["normalization"] in {"trim", "trim_lower_email"}:
        value = f"TRIM({value})"
    if mapping["normalization"] == "trim_lower_email":
        value = f"LOWER({value})"
    # Invalid-value comparisons occur AFTER the same normalization; blank is always null.
    invalid = [""] + mapping.get("invalid_values", [])
    def norm(v):
        if mapping["normalization"] in {"trim", "trim_lower_email"}: v = v.strip()
        return v.lower() if mapping["normalization"] == "trim_lower_email" else v
    vals = sorted({norm(v) for v in invalid})
    return f"CASE WHEN {value} IN ({', '.join(literal(v) for v in vals)}) THEN NULL ELSE {value} END"


def source_filter(src, sample=False):
    window = src["sample_window" if sample else "window"]
    return f"time >= {window['start']} AND time < {window['end']}"


def input_sql(plan, src):
    columns = ["time"]
    columns += [f"{normalized(m)} AS k_{m['key']}" for m in src["key_mappings"]]
    used = sorted({a["column"] for master in plan["master_tables"] for a in master["attributes"] if a["source"] == src["alias"]})
    columns += [f"{sql_ident(col)} AS a_{col}" for col in used]
    return "SELECT\n  " + ",\n  ".join(columns) + f"\nFROM {sql_ident(src['database'])}.{sql_ident(src['table'])}\nWHERE {source_filter(src)}\n"


def sample_sql(src, cap=20):
    require(type(cap) is int and 1 <= cap <= 100, "sample capは1〜100です")
    columns = [m["column"] for m in src["key_mappings"]]
    expressions = [f"CASE WHEN {sql_ident(col)} IS NULL THEN 'NULL' ELSE CONCAT('present:length=', CAST(LENGTH(CAST({sql_ident(col)} AS VARCHAR)) AS VARCHAR)) END AS {col}_shape" for col in dict.fromkeys(columns)]
    return "-- 値は返さずNULLと文字数のみ。LIMITはスキャン量を保証しません。\nSELECT\n  " + ",\n  ".join(expressions) + f"\nFROM {sql_ident(src['database'])}.{sql_ident(src['table'])}\nWHERE {source_filter(src, sample=True)}\nLIMIT {cap}\n"


def profile_sql(src, cap=10000):
    selects = []
    for m in src["key_mappings"]:
        expr = normalized(m)
        selects += [f"COUNT({expr}) AS {m['key']}_filled", f"COUNT(DISTINCT {expr}) AS {m['key']}_distinct", f"COUNT(DISTINCT CAST({sql_ident(m['column'])} AS VARCHAR)) AS {m['key']}_raw_distinct"]
    # LIMIT before aggregate, never present a sampled metric as a population metric.
    return "-- SAMPLE ONLY: 最大10000行。raw/整形後の差だけで衝突と断定しない。\nWITH bounded AS (\n SELECT " + ", ".join(sql_ident(c) for c in dict.fromkeys(m["column"] for m in src["key_mappings"])) + f"\n FROM {sql_ident(src['database'])}.{sql_ident(src['table'])}\n WHERE {source_filter(src, sample=True)}\n LIMIT {cap}\n)\nSELECT COUNT(*) AS sampled_rows,\n " + ",\n ".join(selects) + "\nFROM bounded\n"


def collision_sql(src, mapping, cap=10000):
    expr = normalized(mapping)
    column = sql_ident(mapping['column'])
    return ("-- SAMPLE ONLY: 確認済み無効値を除き、複数の元表記が同じキーになる群だけを集計。実値は返しません。\n"
            f"WITH bounded AS (SELECT {column} FROM {sql_ident(src['database'])}.{sql_ident(src['table'])} "
            f"WHERE {source_filter(src, sample=True)} LIMIT {cap}),\n"
            f"groups AS (SELECT {expr} AS normalized_key, COUNT(DISTINCT CAST({column} AS VARCHAR)) AS raw_variants "
            f"FROM bounded WHERE {expr} IS NOT NULL GROUP BY 1)\n"
            "SELECT COUNT(*) AS normalized_key_groups,\n"
            " COALESCE(SUM(CASE WHEN raw_variants > 1 THEN 1 ELSE 0 END), 0) AS collision_groups\nFROM groups\n")


def overlap_sql(left, right, key, cap=10000):
    lm = next(m for m in left["key_mappings"] if m["key"] == key)
    rm = next(m for m in right["key_mappings"] if m["key"] == key)
    def side(src, m, alias):
        return f"{alias} AS (SELECT {normalized(m)} AS k FROM (SELECT {sql_ident(m['column'])} FROM {sql_ident(src['database'])}.{sql_ident(src['table'])} WHERE {source_filter(src, sample=True)} LIMIT {cap}) bounded_{alias}), {alias}_g AS (SELECT k, COUNT(*) AS n FROM {alias} WHERE k IS NOT NULL GROUP BY k)"
    return "-- 両側の上限付きサンプル。JOIN値自体は返しません。全件照合には別承認が必要です。\nWITH " + side(left, lm, "l") + ",\n" + side(right, rm, "r") + "\nSELECT COUNT(*) AS matched_distinct_keys,\n COALESCE(SUM(l_g.n * r_g.n), 0) AS potential_join_rows,\n COALESCE(SUM(CASE WHEN l_g.n > 1 AND r_g.n > 1 THEN 1 ELSE 0 END), 0) AS many_to_many_keys\nFROM l_g JOIN r_g ON l_g.k = r_g.k\n"


def fresh_directory(path):
    path = Path(path)
    require(not path.exists() and not path.is_symlink(), "出力先は新規ディレクトリを指定してください")
    trusted_os_aliases = {"/tmp": "/private/tmp", "/var": "/private/var"} if sys.platform == "darwin" else {}
    unsafe_links = [p for p in path.parents if p.is_symlink() and trusted_os_aliases.get(str(p)) != str(p.resolve())]
    require(not unsafe_links, "出力先の親symlinkは利用できません")
    path.mkdir(parents=True, exist_ok=False)
    return path


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as f:
        f.write(text)


def json_text(value):
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def xlsx(path, sheets):
    """All values are inline strings, never formulas or hyperlinks."""
    esc = lambda value: html.escape("不明" if value is None else str(value), quote=True)
    def cellref(col, row):
        s = ""
        while col:
            col, r = divmod(col - 1, 26)
            s = chr(65+r) + s
        return s + str(row)
    ns = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    def sheet_xml(rows):
        body = []
        for r, row in enumerate(rows, 1):
            cells = ''.join(f'<c r="{cellref(c,r)}" t="inlineStr" s="{1 if r == 1 else 0}"><is><t xml:space="preserve">{esc(v)}</t></is></c>' for c,v in enumerate(row,1))
            body.append(f'<row r="{r}">{cells}</row>')
        maxcol = max((len(row) for row in rows), default=1)
        return f'<?xml version="1.0" encoding="UTF-8"?><worksheet xmlns="{ns}"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols><col min="1" max="{maxcol}" width="32" customWidth="1"/></cols><sheetData>{"".join(body)}</sheetData><autoFilter ref="A1:{cellref(maxcol,len(rows))}"/></worksheet>'
    with zipfile.ZipFile(path, "x", compression=zipfile.ZIP_DEFLATED) as z:
        def put(name, data):
            info=zipfile.ZipInfo(name, date_time=(1980,1,1,0,0,0))
            info.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(info, data)
        overrides = ''.join(f'<Override PartName="/xl/worksheets/sheet{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(1,len(sheets)+1))
        put('[Content_Types].xml', '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'+overrides+'</Types>')
        put('_rels/.rels', '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        put('xl/workbook.xml', f'<?xml version="1.0"?><workbook xmlns="{ns}" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'+''.join(f'<sheet name="{esc(name)}" sheetId="{i}" r:id="rId{i}"/>' for i,(name,rows) in enumerate(sheets,1))+'</sheets></workbook>')
        put('xl/_rels/workbook.xml.rels', '<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+''.join(f'<Relationship Id="rId{i}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i}.xml"/>' for i in range(1,len(sheets)+1))+f'<Relationship Id="rId{len(sheets)+1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>')
        put('xl/styles.xml', f'<?xml version="1.0"?><styleSheet xmlns="{ns}"><fonts count="2"><font><sz val="11"/><name val="Yu Gothic"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="11"/><name val="Yu Gothic"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF7236D4"/><bgColor indexed="64"/></patternFill></fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"><alignment vertical="top" wrapText="1"/></xf><xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFill="1" applyFont="1"><alignment wrapText="1"/></xf></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')
        for i,(name,rows) in enumerate(sheets,1):
            put(f'xl/worksheets/sheet{i}.xml', sheet_xml(rows))


def display_time(seconds):
    return dt.datetime.fromtimestamp(seconds, dt.timezone(dt.timedelta(hours=9))).strftime("%Y-%m-%d %H:%M:%S JST")


def readable(value):
    return {"person":"人", "household":"世帯", "device":"端末", "exact":"元の値（文字列化のみ）", "trim":"前後の空白を除く", "trim_lower_email":"メールの前後空白を除き小文字化", "first":"timeが最も古い行", "last":"timeが最も新しい行"}.get(value,value)


def sheets_for(plan):
    sheets = []
    sheets.append(("はじめに", [["項目", "内容"], ["案件", plan.get("title",plan["project"])], ["状態", STATUS], ["統合単位", readable(plan["entity"])], ["出力DB", plan["output_database"]], ["ステージDB", plan["staging_database"]], ["更新方式", "合意したWF対象期間の完全更新"], ["反復数", str(plan["canonical_ids"][0].get("merge_iterations",3)) + "（収束保証ではない。実機のreport_diffを確認）"], ["初期実行", "無効（人の承認は別途必要）"], ["schedule", "なし"], ["debug保持", "false（ID対応や統計表の保持は別途管理）"], ["重要", "設計で使用するデータの台帳です。実機で使われた実績・正しい本人判定・配信同意を証明しません"], ["生成者", "Treasure Work"]]))
    inputs = [["別名", "入力DB", "入力TBL", "WF対象期間開始(JST)", "WF対象期間終了(JST・未満)", "出力ステージ表", "実行状態", "調査期間開始(JST)", "調査期間終了(JST・未満)"]]
    columns = [["別名", "DB.TBL", "物理列名", "論理名", "型", "用途", "WF使用"]]
    mappings = [["統合キー", "IDの管理体系(namespace)", "入力DB.TBL", "入力列", "正規化", "無効値(正規化後比較)", "共有ID", "正規化確認"]]
    for src in plan["sources"]:
        inputs.append([src["alias"],src["database"],src["table"],display_time(src["window"]["start"]),display_time(src["window"]["end"]),plan["staging_database"]+".stg_"+src["alias"],STATUS,display_time(src["sample_window"]["start"]),display_time(src["sample_window"]["end"])])
        used = {"time"}|{m["column"] for m in src["key_mappings"]}|{a["column"] for m in plan["master_tables"] for a in m["attributes"] if a["source"] == src["alias"]}
        for col in src["columns"]:
            columns.append([src["alias"],src["database"]+"."+src["table"],col["name"],col.get("logical_name",col["name"]),col["type"],col.get("purpose","未記入"),"使用" if col["name"] in used else "不使用(調査時に確認)"])
        for m in src["key_mappings"]:
            mappings.append([m["key"],m["namespace"],src["database"]+"."+src["table"],m["column"],m["normalization"],json.dumps([""]+m.get("invalid_values",[]),ensure_ascii=False),False,m.get("normalization_confirmed", m["normalization"]=="exact")])
    sheets += [("入力データ",inputs),("カラム一覧",columns),("縫合キーと整形",mappings)]
    merges = [["統合ID", "優先順位", "キー", "対象入力別名", "説明"]]
    for canonical in plan["canonical_ids"]:
        for rank,key in enumerate(canonical["merge_by_keys"],1): merges.append([canonical["name"],rank,key,", ".join(canonical["source_tables"]),"優先順位は本人証明や配信同意の優先度ではありません"])
    sheets.append(("統合ルール",merges))
    attrs = [["出力DB", "出力マスター", "統合ID", "出力属性", "論理名", "元データ別名", "元カラム", "値の選び方"]]
    for master in plan["master_tables"]:
        for a in master["attributes"]: attrs.append([plan["output_database"],master["name"],master["canonical_id"],a["name"],a.get("logical_name",a["name"]),a["source"],a["column"],a["strategy"]])
    sheets.append(("出力属性",attrs))
    outputs = [["DB", "テーブル", "役割", "更新", "実行状態"]]
    for src in plan["sources"]:
        outputs.append([plan["staging_database"], "stg_"+src["alias"], "正規化と必要属性を保持する中間表", "create_tableで作り直し", STATUS])
        outputs.append([plan["output_database"], "enriched_"+src["alias"], "入力に統合IDを付けた表", "完全更新", STATUS])
    for cid in plan["canonical_ids"]:
        for suffix in ("_lookup", "_keys", "_tables", "_graph", "_result_key_stats", "_source_key_stats"):
            outputs.append([plan["output_database"],cid["name"]+suffix,"ID対応/graph/統計（サービス生成）","追記" if "stats" in suffix else "完全更新",STATUS])
    for master in plan["master_tables"]:
        outputs.append([plan["output_database"],master["name"],"統合後マスター","完全更新",STATUS])
    sheets.append(("出力テーブル", outputs))
    evidence = [["指標", "値", "対象範囲", "job ID", "確認日時", "補足"]]
    for e in plan.get("quality_evidence",[]): evidence.append([e.get("metric"),e.get("value"),e.get("scope"),e.get("job_id"),e.get("observed_at"),e.get("notes")])
    if len(evidence)==1: evidence.append(["実データ品質",None,"unknown",None,None,"未実行。0件・問題なしとは判定していません"])
    sheets.append(("品質確認と証跡",evidence))
    for name,field in [("除外理由","exclusions"),("承認履歴","approvals"),("未決事項","open_questions")]:
        sheets.append((name, [["番号","内容"]]+[[i,value] for i,value in enumerate(plan.get(field,[]),1)]))
    sheets.append(("出典と注意", [["項目","内容"],["公式仕様",SOURCE_URL],["状態",STATUS],["注意","サンプル品質は全母集団の品質ではありません。ID統合は配信許諾ではありません。"],["副作用","WFはDB書込・ID統合APIを含みます。push/実行/再実行/scheduleは別途承認が必要です。"]]))
    return sheets


def lineage_html(plan):
    e = lambda value: html.escape(str(value),quote=True)
    blocks = []
    for canonical in plan["canonical_ids"]:
        rows=[]
        for alias in canonical["source_tables"]:
            src=next(s for s in plan["sources"] if s["alias"]==alias)
            for mapping in src["key_mappings"]:
                if mapping["key"] not in canonical["merge_by_keys"]: continue
                rank=canonical["merge_by_keys"].index(mapping["key"])+1
                nodes=[f"{src['database']}.{src['table']}\n{mapping['column']}",f"{plan['staging_database']}\nstg_{alias}\nk_{mapping['key']}\n{readable(mapping['normalization'])}\n空・確認済無効値をNULLへ",f"{mapping['key']}\n管理体系 {mapping['namespace']} ／ 優先{rank}",canonical["name"]]
                rows.append('<li class="flow">'+''.join(f'<div class="node">{e(node).replace(chr(10),"<br>")}</div>'+('<span class="arrow" aria-label="次へ">→</span>' if i<3 else '') for i,node in enumerate(nodes))+'</li>')
        blocks.append(f'<section><h2>統合ID {e(canonical["name"])}</h2><ul class="flows">'+''.join(rows)+'</ul></section>')
    attrs=[]
    for master in plan["master_tables"]:
        for a in master["attributes"]:
            src=next(s for s in plan["sources"] if s["alias"]==a["source"])
            attrs.append('<tr>'+''.join('<td>'+e(v)+'</td>' for v in [src["database"]+"."+src["table"],a["column"],plan["staging_database"]+".stg_"+a["source"]+".a_"+a["column"],master["canonical_id"],readable(a["strategy"]),plan["output_database"]+"."+master["name"],a["name"]])+'</tr>')
    issues=''.join('<li>'+e(q)+'</li>' for q in plan.get("open_questions",[])) or '<li>記録なし（確認完了を意味しません）</li>'
    return '''<!doctype html><html lang="ja"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'"><title>ID統合 データリネージュ</title><style>body{font:16px/1.7 -apple-system,BlinkMacSystemFont,'Hiragino Sans',sans-serif;color:#26262e;margin:0;background:#faf9fd}main{max-width:1450px;margin:auto;padding:32px}h1,h2{color:#7236d4}header,section{background:white;padding:24px;margin-bottom:24px;border:1px solid #ddd7ec}.badge{display:inline-block;background:#ece6fb;color:#542896;padding:5px 14px}.flows{padding:0;list-style:none}.flow{display:flex;align-items:center;gap:12px;margin:16px 0}.node{border:1px solid #9473ca;flex:1;padding:14px;overflow-wrap:anywhere;min-height:70px}.arrow{color:#7236d4;font-size:24px}table{border-collapse:collapse;width:100%;min-width:1650px;font-size:14px}td,th{text-align:left;vertical-align:top;border-bottom:1px solid #ddd;padding:10px;white-space:nowrap}th{background:#f6f3fd}.scroll{overflow:auto}footer{color:#666}@media(max-width:750px){.flow{flex-direction:column;align-items:stretch}.arrow{transform:rotate(90deg);align-self:center}main{padding:12px}}</style><main><header><span class="badge">設計・未実行</span><h1>'''+e(plan.get("title",plan["project"]))+'''</h1><p>凡例：入力DB/TBL・列 → 正規化 → 共有するキー（優先順位） → 統合ID。下表は統合IDを使うマスターの属性リネージュです。</p><p>これは承認対象の<strong>設定リネージュ</strong>です。実際のジョブログを観測したリネージュではなく、件数・本人同一性・実行成功は未確認です。ID統合と配信同意は別です。</p></header>'''+''.join(blocks)+'''<section><h2>統合ID → マスター属性</h2><div class="scroll"><table><thead><tr><th>入力DB.TBL</th><th>入力列</th><th>属性のステージ列</th><th>統合ID</th><th>値の選択</th><th>出力DB.TBL</th><th>出力列</th></tr></thead><tbody>'''+''.join(attrs)+'''</tbody></table></div></section><section><h2>未決事項</h2><ul>'''+issues+'''</ul></section><footer>Generated with Treasure Work · 公式仕様 '''+e(SOURCE_URL)+'''<br>外部通信・CDN・外部JavaScriptなし。個人の実サンプルは含めません。</footer></main></html>'''


def generate(plan, out):
    validate(plan)
    # Construct/validate all content before creating target directory.
    native = native_config(plan)
    workflow = workflow_text(plan)
    files={"plan.json":json_text(plan),"tdx.json":json_text({"workflow_project":plan["project"]}),"config/unification.yml":json_text(native),"config/safety.yml":"execution_enabled: false\n","main.dig":workflow,"RUNBOOK.md":runbook(plan)}
    for source_index, src in enumerate(plan["sources"]):
        alias=src["alias"]
        files[f"queries/prepare_{alias}.sql"]=input_sql(plan,src)
        files[f"discovery/sample_{alias}.sql"]=sample_sql(src)
        files[f"discovery/profile_{alias}.sql"]=profile_sql(src)
        for mapping in src["key_mappings"]:
            files[f"discovery/collisions_{source_index}_{mapping['key']}.sql"]=collision_sql(src,mapping)
    for i,left in enumerate(plan["sources"]):
        for j,right in enumerate(plan["sources"][i+1:],i+1):
            shared=set(m["key"] for m in left["key_mappings"]) & set(m["key"] for m in right["key_mappings"])
            for key in sorted(shared): files[f"discovery/overlap_{i}_{j}_{key}.sql"]=overlap_sql(left,right,key)
    out=fresh_directory(out)
    for name,text in files.items(): write(out/name,text)
    xlsx(out/"ID統合設定台帳.xlsx",sheets_for(plan))
    write(out/"data-lineage.html",lineage_html(plan))
    write(out/"manifest.json",json_text({"status":"design_unexecuted","project":plan["project"],"source_tables":[s["database"]+"."+s["table"] for s in plan["sources"]],"files":sorted([*files,"ID統合設定台帳.xlsx","data-lineage.html"]),"generated_with":"Treasure Work"}))
    return out


def native_config(plan):
    """Exact documented native fields; planner-only namespace/normalization stay upstream."""
    return {
        "name": plan["unification_name"],
        "keys": [{"name":key["name"], "invalid_texts":[""]} for key in plan["keys"]],
        "tables": [{"database":plan["staging_database"], "table":"stg_"+src["alias"], "as":src["alias"], "key_columns":[{"column":"k_"+m["key"], "key":m["key"]} for m in src["key_mappings"]]} for src in plan["sources"]],
        "canonical_ids": [{"name":c["name"], "merge_by_keys":c["merge_by_keys"], "source_tables":c["source_tables"], "merge_iterations":c.get("merge_iterations",3)} for c in plan["canonical_ids"]],
        "master_tables": [{"name":master["name"], "canonical_id":master["canonical_id"], "attributes":[{"name":a["name"], "source_columns":[{"table":a["source"], "column":"a_"+a["column"], "priority":1, "order":a["strategy"], "order_by":"time"}]} for a in master["attributes"]]} for master in plan["master_tables"]],
    }


def workflow_text(plan):
    timezone = "Asia/Tokyo" if plan["region"] == "tokyo" else "UTC"
    text = f"# Generated with Treasure Work. Schedule intentionally absent.\ntimezone: {timezone}\n_export:\n  !include : config/safety.yml\n\n+execute_only_after_approval:\n  if>: ${{execution_enabled}}\n  _do:\n"
    for src in plan["sources"]:
        text += f"    +prepare_{src['alias']}:\n      td>: queries/prepare_{src['alias']}.sql\n      database: {plan['staging_database']}\n      engine: presto\n      create_table: stg_{src['alias']}\n\n"
    text += f"    +native_id_unification:\n      http_call>: {ENDPOINTS[plan['region']]}/unifications/workflow_call\n      headers:\n        - authorization: ${{secret:td.apikey}}\n      method: POST\n      retry: false\n      content_format: json\n      content:\n        run_canonical_ids: true\n        run_enrichments: true\n        run_master_tables: true\n        full_refresh: true\n        keep_debug_tables: false\n        unification:\n          !include : config/unification.yml\n  _else_do:\n    echo>: 'Execution is disabled. Review RUNBOOK and obtain explicit approval before enabling.'\n"
    return text


def runbook(plan):
    return f"""# 実行前確認 — {plan['project']}

状態: **設計・未実行**。Generated with Treasure Work。

## 書込先

- ステージDB: `{plan['staging_database']}`（新規専用DB。事前作成・権限確認が必要）
- サービスの固定出力DB: `{plan['output_database']}`。native name `{plan['unification_name']}` から決まります。
- 入力: {', '.join(s['database']+'.'+s['table'] for s in plan['sources'])}
- 接続先: `{ENDPOINTS[plan['region']]}/unifications/workflow_call`
- 入力件数/費用: **不明**（このファイルの生成は実データ調査ではありません）
- 期間は各SQLのtime半開区間。期間外は今回の統合に含まれません。

同じunification_nameを再利用すると既存のマスター・enriched・lookup/graph等が完全更新されます。
ステージ表もcreate_tableで作り直します。キー統計表は追記され得ます。既存出力があれば停止して影響を確認してください。

## 承認と実行

1. `plan.json`、Excel、HTMLの入力/キー/番号体系/正規化/属性/期間を利用者に説明し、設計合意を記録します。
2. 現在のアカウント/リージョン/実行ユーザー、ID Unificationの利用可否、入力読取・ステージ/サービス出力への書込権限を管理者と確認します。profileは変更しません。
3. `td.apikey` は公式のsecret参照名です。未登録時の実行主体を管理者と確認し、チャットへキーを貼らせません。手動secretが必要なときは管理者が安全なUI等で設定します。
4. 既存remote project/出力有無・差分を読み取り確認し、pushの承認を得ます。実際のCLIの`--help`と`tdx wf validate`が利用できるか確認し、静的検証します。
5. 設計レビュー後にAIが `config/safety.yml` のexecution_enabledをtrueへ変更した新しい版を用意します。**フラグは人の実行承認を代用しません**。
6. pushの差分承認後に、`tdx wf run {plan['project']}.main --dry-run` を実行します。無効フラグで実行したdry-runを、有効版の確認として扱いません。
7. ステージ作り直し・完全更新の全出力・対象期間/件数（不明ならその旨）・費用・TD ID統合APIへのPOSTと、返却された子Workflow実行を説明します。メール/activationは本テンプレートに含みません。
8. そのdry-runと範囲に対する**明示承認を待ってから**本実行します。validate/dry-runはSQL・API成功や全副作用検知の保証ではありません。
9. 完了attemptだけで判断せず、生成子Workflow、+report_diffの収束、巨大クラスタ、未統合率、入力期間・属性・ID変化を確認します。実際の出力schemaを調べてから集計SQLを作ります。

## 障害と保持

- HTTP成功は統合処理完了ではありません。http_call>は返却bodyをWorkflowとして組み込みます。
- retryは保守的にfalseです（公式例のtrueから意図的に変更）。重複POST安全性は未保証です。
- 失敗時はAPI受付/子Workflow/既存出力を調査して止め、無断retry・削除・全件再実行はしません。
- 完全更新や新しい関連によって統合IDが変わり得ます。固定IDを保証しません。
- サービスの永続ID/persistent_ids・増分・do_not_mergeはこのv1の生成対象外。必要なら公式詳細仕様に沿い別設計します。
- 完全更新まで削除が残る増分の性質、統計/lookup等のPII保持、同意と削除要求を運用設計してください。

公式: {SOURCE_URL}
"""


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("validate");p.add_argument("--plan",required=True)
    p=sub.add_parser("generate");p.add_argument("--plan",required=True);p.add_argument("--output-dir",required=True)
    args=parser.parse_args(argv)
    try:
        plan=load(args.plan)
        if args.command=="generate": print(generate(plan,args.output_dir))
        else: print("VALID: 設計のローカル構造確認のみ。TD実機未実行")
    except (ValueError,TypeError,KeyError,OSError,json.JSONDecodeError) as exc:
        print("ERROR: "+str(exc),file=sys.stderr);return 2
    return 0


if __name__=="__main__":
    raise SystemExit(main())
