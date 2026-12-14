import copy
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]

def module(name, filename):
    spec=importlib.util.spec_from_file_location(name, ROOT/"scripts"/filename)
    obj=importlib.util.module_from_spec(spec);spec.loader.exec_module(obj);return obj

idu=module("idu","idu.py")
discover=module("discover","discover.py")


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.plan=json.loads((ROOT/"examples/sample-plan.json").read_text())

    def invalid(self, modify):
        modify(self.plan)
        with self.assertRaises(ValueError):idu.validate(self.plan)

    def test_valid(self):
        self.assertIs(idu.validate(self.plan),self.plan)

    def test_unknown_top_field_rejected(self):self.invalid(lambda p:p.update(execution_enabled=True))
    def test_status_cannot_fake_execution(self):self.invalid(lambda p:p.update(status="executed_success"))
    def test_missing_version(self):self.invalid(lambda p:p.pop("schema_version"))
    def test_region_allowlist(self):self.invalid(lambda p:p.update(region="https://evil.invalid"))
    def test_output_db_is_derived(self):self.invalid(lambda p:p.update(output_database="arbitrary_database"))
    def test_source_output_database_collision(self):self.invalid(lambda p:p["sources"][0].update(database=p["output_database"]))
    def test_staging_source_database_collision(self):self.invalid(lambda p:p["sources"][0].update(database=p["staging_database"]))
    def test_staging_service_database_collision(self):self.invalid(lambda p:p.update(staging_database=p["output_database"]))
    def test_sql_identifier_injection(self):self.invalid(lambda p:p["sources"][0].update(table="x; drop table users"))
    def test_template_identifier_injection(self):self.invalid(lambda p:p.update(project="${secret:td.apikey}"))
    def test_path_traversal(self):self.invalid(lambda p:p["sources"][0].update(alias="../../escape"))
    def test_duplicate_source(self):self.invalid(lambda p:p["sources"].append(copy.deepcopy(p["sources"][0])))
    def test_duplicate_column(self):self.invalid(lambda p:p["sources"][0]["columns"].append(copy.deepcopy(p["sources"][0]["columns"][0])))
    def test_missing_time(self):self.invalid(lambda p:p["sources"][0]["columns"].pop(0))
    def test_unsupported_type(self):self.invalid(lambda p:p["sources"][0]["columns"][1].update(type="array(varchar)"))
    def test_unknown_mapping_key(self):self.invalid(lambda p:p["sources"][0]["key_mappings"][0].update(key="missing"))
    def test_unknown_mapping_column(self):self.invalid(lambda p:p["sources"][0]["key_mappings"][0].update(column="missing"))
    def test_namespace_mismatch(self):self.invalid(lambda p:p["sources"][0]["key_mappings"][0].update(namespace="another_crm"))
    def test_shared_id_fails_closed(self):self.invalid(lambda p:p["keys"][1].update(shared=True))
    def test_unknown_canonical_source(self):self.invalid(lambda p:p["canonical_ids"][0]["source_tables"].append("missing"))
    def test_covering_canonical_required(self):self.invalid(lambda p:p["canonical_ids"][0].update(source_tables=["members"]))
    def test_unknown_master_canonical(self):self.invalid(lambda p:p["master_tables"][0].update(canonical_id="missing"))
    def test_attribute_missing_column(self):self.invalid(lambda p:p["master_tables"][0]["attributes"][0].update(column="missing"))
    def test_attribute_output_collision(self):self.invalid(lambda p:p["master_tables"][0]["attributes"][0].update(name="last_channel"))
    def test_member_key_can_be_master_attribute(self):
        self.plan["master_tables"][0]["attributes"].append({"name":"member_id","source":"members","column":"member_id","strategy":"last"})
        idu.validate(self.plan)
        self.assertIn('"member_id" AS a_member_id',idu.input_sql(self.plan,self.plan["sources"][0]))
    def test_service_output_collision(self):self.invalid(lambda p:p["master_tables"][0].update(name="unified_person_id_lookup"))
    def test_reserved_attribute_collision(self):self.invalid(lambda p:p["master_tables"][0]["attributes"][0].update(name="cdp_customer_id"))
    def test_graph_loop_name_collision(self):self.invalid(lambda p:p["master_tables"][0].update(name="unified_person_id_graph_unify_loop_1"))
    def test_normalization_requires_confirmation(self):self.invalid(lambda p:p["sources"][0]["key_mappings"][0].update(normalization="trim"))
    def test_inconsistent_normalization_rejected(self):self.invalid(lambda p:p["sources"][0]["key_mappings"][0].update(normalization="trim",normalization_confirmed=True))
    def test_unknown_attribute_field(self):self.invalid(lambda p:p["master_tables"][0]["attributes"][0].update(priority=7))
    def test_invalid_window(self):self.invalid(lambda p:p["sources"][0]["window"].update(end=0))
    def test_sample_window_separate_and_bounded(self):self.invalid(lambda p:p["sources"][0]["sample_window"].update(start=0))
    def test_unknown_evidence_scope(self):self.invalid(lambda p:p.update(quality_evidence=[{"scope":"verified"}]))
    def test_template_text_rejected(self):self.invalid(lambda p:p.update(title="${secret:token}"))

    def test_native_contract(self):
        config=idu.native_config(idu.validate(self.plan))
        self.assertEqual(set(config),{"name","keys","tables","canonical_ids","master_tables"})
        self.assertEqual(config["name"],self.plan["unification_name"])
        self.assertNotIn("output_database",json.dumps(config))
        self.assertEqual(config["tables"][1]["key_columns"][0],{"column":"k_member_id","key":"member_id"})
        attr=config["master_tables"][0]["attributes"][0]
        self.assertEqual(attr["source_columns"][0],{"table":"members","column":"a_loyalty_rank","priority":1,"order":"last","order_by":"time"})
        self.assertNotIn("namespace",json.dumps(config))

    def test_workflow_guard_and_native_call(self):
        wf=idu.workflow_text(self.plan)
        self.assertIn("if>: ${execution_enabled}",wf)
        self.assertIn("_else_do:",wf)
        self.assertNotIn("schedule:",wf)
        self.assertIn("http_call>: https://api-cdp.treasuredata.co.jp/unifications/workflow_call",wf)
        self.assertIn("authorization: ${secret:td.apikey}",wf)
        self.assertIn("full_refresh: true",wf)
        self.assertIn("retry: false",wf)
        self.assertNotIn("store_data",wf)
        self.assertNotIn("call>:",wf.replace("http_call>:",""))
        self.assertNotIn("--profile",wf)

    def test_production_not_sample_sql(self):
        src=self.plan["sources"][0]
        prod=idu.input_sql(self.plan,src)
        sample=idu.sample_sql(src)
        self.assertNotIn("LIMIT",prod)
        self.assertIn(str(src["window"]["start"]),prod)
        self.assertNotIn(str(src["sample_window"]["start"]),prod)
        self.assertIn(str(src["sample_window"]["start"]),sample)
        self.assertIn("LIMIT 20",sample)
        self.assertNotIn("SELECT *",prod+sample)
        self.assertNotIn(" AS member_id\n",sample)
        self.assertIn("present:length=",sample)

    def test_invalid_value_quoted_and_zero_preserved_by_default(self):
        m=self.plan["sources"][0]["key_mappings"][0]
        expression=idu.normalized(m)
        self.assertIn("IN ('')",expression)
        self.assertNotIn("'0'",expression)
        m["invalid_values"]=["O'BRIEN"]
        self.assertIn("'O''BRIEN'",idu.normalized(m))

    def test_email_normalization_in_sql(self):
        m={"column":"email", "normalization":"trim_lower_email", "invalid_values":[" N/A "]}
        expr=idu.normalized(m)
        self.assertIn('LOWER(TRIM(CAST("email" AS VARCHAR)))',expr)
        self.assertIn("'n/a'",expr)
        self.assertNotIn("REGEXP_REPLACE",expr)

    def test_profile_and_overlap_only_aggregates(self):
        left,right=self.plan["sources"]
        profile=idu.profile_sql(right)
        overlap=idu.overlap_sql(left,right,"member_id")
        self.assertIn("LIMIT 10000",profile)
        self.assertIn("_raw_distinct",profile)
        self.assertIn("potential_join_rows",overlap)
        self.assertIn("many_to_many_keys",overlap)
        self.assertIn("l_g.k = r_g.k",overlap)
        self.assertNotIn("SELECT k FROM",overlap)
        self.assertEqual(overlap.count("LIMIT 10000"),2)

    def test_full_generation_xlsx_html_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=idu.generate(self.plan,Path(tmp)/"design-v1")
            self.assertEqual((out/"config/safety.yml").read_text(),"execution_enabled: false\n")
            self.assertEqual(json.loads((out/"tdx.json").read_text()),{"workflow_project":self.plan["project"]})
            native=json.loads((out/"config/unification.yml").read_text())
            self.assertEqual(native,idu.native_config(self.plan))
            manifest=json.loads((out/"manifest.json").read_text())
            self.assertEqual(manifest["status"],"design_unexecuted")
            for path in manifest["files"]:self.assertTrue((out/path).is_file(),path)
            with zipfile.ZipFile(out/"ID統合設定台帳.xlsx") as z:
                self.assertIsNone(z.testzip())
                for name in z.namelist():ET.fromstring(z.read(name))
                wb=ET.fromstring(z.read("xl/workbook.xml"))
                self.assertEqual(len(wb.find("{*}sheets")),12)
                text="".join(z.read(n).decode() for n in z.namelist() if n.startswith("xl/worksheets/"))
                for needed in ("sample_crm","sample_web","login_member_id","member_id","sample_idu_stage_v1","設計・未実行","不明"):
                    self.assertIn(needed,text)
                self.assertNotIn("<f>",text)
            page=(out/"data-lineage.html").read_text()
            self.assertIn("設計・未実行",page)
            self.assertIn("番号体系" if "番号体系" in page else "管理体系",page)
            self.assertIn("stg_web_events",page)
            self.assertNotIn("<script",page)
            self.assertNotIn("<link",page)

    def test_xlsx_formula_and_html_injection(self):
        self.plan["title"]="=HYPERLINK(\"https://example.invalid\") </script><script>alert(1)</script>"
        self.plan["open_questions"]=["<img src=x onerror=alert(1)>","+SUM(1,2)","@secret"]
        idu.validate(self.plan)
        with tempfile.TemporaryDirectory() as tmp:
            out=idu.generate(self.plan,Path(tmp)/"safe")
            page=(out/"data-lineage.html").read_text()
            self.assertNotIn("<script",page)
            self.assertNotIn("<img",page)
            self.assertIn("&lt;script&gt;",page)
            with zipfile.ZipFile(out/"ID統合設定台帳.xlsx") as z:
                for path in z.namelist():
                    if path.startswith("xl/worksheets/"):
                        xml=ET.fromstring(z.read(path))
                        self.assertFalse(xml.findall(".//{*}f"))
                        self.assertTrue(all(c.get("t")=="inlineStr" for c in xml.findall(".//{*}c")))

    def test_no_overwrite_file_dir_or_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            existing=root/"existing";existing.mkdir()
            with self.assertRaises(ValueError):idu.generate(self.plan,existing)
            file=root/"file";file.write_text("untouched")
            with self.assertRaises(ValueError):idu.generate(self.plan,file)
            link=root/"link";link.symlink_to(existing,target_is_directory=True)
            with self.assertRaises(ValueError):idu.generate(self.plan,link)
            with self.assertRaises(ValueError):idu.generate(self.plan,link/"child")
            self.assertEqual(file.read_text(),"untouched")

    def test_validate_failure_creates_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.plan["project"]="bad/project"
            target=Path(tmp)/"not_created"
            with self.assertRaises(ValueError):idu.generate(self.plan,target)
            self.assertFalse(target.exists())

    def test_generate_deterministic_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            a=idu.generate(self.plan,Path(tmp)/"a");b=idu.generate(self.plan,Path(tmp)/"b")
            for path in a.rglob("*"):
                if path.is_file():self.assertEqual(path.read_bytes(),(b/path.relative_to(a)).read_bytes())

    def test_sql_normalization_null_empty_collision(self):
        import sqlite3
        # This tests the portable CASE/CAST/TRIM/LOWER subset, not TD execution.
        db=sqlite3.connect(":memory:")
        m={"column":"email","normalization":"trim_lower_email","invalid_values":[" N/A "]}
        expr=idu.normalized(m)
        def norm(value):return db.execute("SELECT "+expr+" FROM (SELECT ? AS email)",[value]).fetchone()[0]
        self.assertIsNone(norm(None));self.assertIsNone(norm(""));self.assertIsNone(norm("  "));self.assertIsNone(norm("n/a"))
        self.assertEqual(norm(" A@EXAMPLE.TEST "),"a@example.test")
        self.assertEqual(norm("A@example.test"),norm("a@example.test"))
        self.assertEqual(norm("0"),"0")
        db.close()

    def test_service_key_occurrence_limit(self):
        base=self.plan["sources"][0]
        self.plan["sources"]=[]
        for i in range(33):
            src=copy.deepcopy(base);src["alias"]=f"src_{i}";src["table"]=f"source_{i}"
            self.plan["sources"].append(src)
        with self.assertRaisesRegex(ValueError,"出現回数"):idu.validate(self.plan)

    def test_xml_unsafe_character_rejected(self):self.invalid(lambda p:p.update(title="bad"+chr(0xfffe)))

    def test_bool_schema_version_rejected(self):
        self.invalid(lambda p:p.update(schema_version=True))

    def test_iterations_recorded_in_native_and_workbook(self):
        self.plan["canonical_ids"][0]["merge_iterations"]=5
        idu.validate(self.plan)
        self.assertEqual(idu.native_config(self.plan)["canonical_ids"][0]["merge_iterations"],5)
        self.assertTrue(any(row[0]=="反復数" and row[1].startswith("5（") for row in idu.sheets_for(self.plan)[0][1]))

    def test_invalid_iterations_rejected(self):
        for value in (0,101,True,"5"):
            plan=copy.deepcopy(self.plan);plan["canonical_ids"][0]["merge_iterations"]=value
            with self.assertRaises(ValueError):idu.validate(plan)

    def test_reserved_sql_names_are_quoted(self):
        mapping={"column":"group","normalization":"exact","invalid_values":[]}
        self.assertIn('CAST("group" AS VARCHAR)',idu.normalized(mapping))
        src=copy.deepcopy(self.plan["sources"][0]);src["database"]="default";src["table"]="order"
        self.assertIn('FROM "default"."order"',idu.input_sql(self.plan,src))

    def test_collision_sql_returns_only_counts(self):
        src=self.plan["sources"][0];sql=idu.collision_sql(src,src["key_mappings"][0])
        self.assertIn("LIMIT 10000",sql)
        self.assertIn("WHERE CASE",sql)
        self.assertIn("collision_groups",sql)
        self.assertTrue(sql.rstrip().endswith("FROM groups"))
        self.assertNotIn("SELECT normalized_key",sql)

    def test_lineage_includes_actual_staging_columns(self):
        page=idu.lineage_html(self.plan)
        self.assertIn("k_member_id",page)
        self.assertIn("stg_members.a_loyalty_rank",page)
        self.assertIn("timeが最も新しい行",page)

    def test_reference_links_exist(self):
        skill=(ROOT/"SKILL.md").read_text()
        for path in re.findall(r"\]\((references/[^)]+)\)",skill):self.assertTrue((ROOT/path).is_file(),path)
        self.assertLess(len(skill.splitlines()),250)


class MetadataTests(unittest.TestCase):
    def test_synthetic_metadata(self):
        rows=json.loads((ROOT/"examples/sample-columns.json").read_text())
        candidates=discover.inventory(rows)
        self.assertEqual(len(candidates),2)
        self.assertEqual(candidates[0]["table"],"pageviews")
        self.assertTrue(all(k["status"]=="未確認" for c in candidates for k in c["candidate_keys"]))

    def test_no_envelope_guess(self):
        with self.assertRaises(ValueError):discover.inventory({"data":[]})

    def test_empty_metadata_allowed_not_zero_customers(self):self.assertEqual(discover.inventory([]),[])

    def test_duplicate_metadata_rejected(self):
        row={"table_schema":"db", "table_name":"users", "column_name":"member_id", "data_type":"varchar"}
        with self.assertRaises(ValueError):discover.inventory([row,row])

    def test_metadata_injection_rejected(self):
        with self.assertRaises(ValueError):discover.inventory([{"table_schema":"x'; drop table y", "table_name":"t", "column_name":"id", "data_type":"varchar"}])

    def test_metadata_cli_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            target=Path(tmp)/"inventory"
            result=subprocess.run([sys.executable,"-I","-B",str(ROOT/"scripts/discover.py"),"--columns",str(ROOT/"examples/sample-columns.json"),"--output-dir",str(target)],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            self.assertTrue((target/"candidates.csv").is_file())
            self.assertEqual(json.loads((target/"candidates.json").read_text())["status"],"metadata_hypothesis")


if __name__=="__main__":unittest.main()
