#!/usr/bin/env python3
"""Build metadata-only candidate suggestions from information_schema rows. No network."""
import argparse
import csv
import importlib.util
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
spec=importlib.util.spec_from_file_location("idu",Path(__file__).with_name("idu.py"))
idu=importlib.util.module_from_spec(spec);spec.loader.exec_module(idu)


def inventory(rows):
    idu.require(isinstance(rows,list), "入力はinformation_schema.columnsの行object配列です。CLI独自envelopeは事前に確認して配列だけ取り出してください")
    groups={}
    for row in rows:
        idu.require(isinstance(row,dict),"metadata rowはobjectです")
        db=idu.identifier(row.get("table_schema"),"table_schema")
        table=idu.identifier(row.get("table_name"),"table_name")
        name=idu.identifier(row.get("column_name"),"column_name")
        datatype=idu.safe_text(row.get("data_type"),"data_type",200)
        item=groups.setdefault((db,table),{"database":db,"table":table,"columns":[],"candidate_keys":[],"score":0,"notes":[]})
        idu.require(name not in {c["name"] for c in item["columns"]},"同じ列の重複metadataです。ページ/DB範囲を確認してください")
        item["columns"].append({"name":name,"type":datatype})
        semantic=None
        if any(word in name for word in ("member_id","customer_id","user_id","contact_id")):semantic="member_id"
        elif "email" in name or "e_mail" in name:semantic="email"
        elif "phone" in name or "tel_" in name:semantic="phone"
        elif name in {"td_client_id","td_global_id","cookie_id","device_id"}:semantic="cookie_id"
        if semantic:
            item["candidate_keys"].append({"column":name,"hypothesis":semantic,"status":"未確認","reason":"列名だけの仮説。値の品質・管理体系・共有有無・利用許諾は未確認"})
            item["score"]+=2 if semantic=="member_id" else 1
    for item in groups.values():
        names={c["name"] for c in item["columns"]}
        if "time" not in names:item["notes"].append("time列なし。既定の期間限定サンプルは生成せず別設計")
        if any(word in item["table"] for word in ("tmp_","backup","_bak","stg_")):
            item["score"]-=3;item["notes"].append("中間・バックアップ表の可能性。除外は人が判断")
        if not item["candidate_keys"]:item["notes"].append("名前からID候補を特定できません。データ所有者に確認")
    return sorted(groups.values(),key=lambda item:(-item["score"],item["database"],item["table"]))


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--columns",required=True);p.add_argument("--output-dir",required=True)
    a=p.parse_args(argv)
    try:
        rows=json.loads(Path(a.columns).read_text(encoding="utf-8"));result=inventory(rows)
        out=idu.fresh_directory(a.output_dir)
        idu.write(out/"candidates.json",idu.json_text({"status":"metadata_hypothesis","coverage":"渡されたmetadata行のみ。権限外/切捨て行は含みません","tables":result}))
        with (out/"candidates.csv").open("x",encoding="utf-8-sig",newline="") as f:
            writer=csv.writer(f);writer.writerow(["DB","TBL","列数","候補キー(未確認)","推薦理由・注意"])
            for item in result:
                writer.writerow([item["database"],item["table"],len(item["columns"]),", ".join(k["column"] for k in item["candidate_keys"])," / ".join(item["notes"]+["列名の仮説のみ。次に上位最大3表の値を返さないSQLサンプルで確認"])])
        print(out);return 0
    except (ValueError,OSError,json.JSONDecodeError) as exc:
        print("ERROR: "+str(exc),file=sys.stderr);return 2


if __name__=="__main__":raise SystemExit(main())
