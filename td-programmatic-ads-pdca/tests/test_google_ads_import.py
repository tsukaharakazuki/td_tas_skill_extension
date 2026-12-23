"""Mock-only tests. Run: python3 -I tests/test_google_ads_import.py"""
import contextlib
import copy
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import traceback
import unittest
from unittest import mock
import urllib.error
import urllib.parse

sys.dont_write_bytecode = True
MODULE = (Path(__file__).resolve().parents[1] / "assets" / "google-ads-import"
          / "pyscript" / "google_ads.py")
_spec = importlib.util.spec_from_file_location("google_ads_import", MODULE)
ads = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ads)
ENV = {"GADS_CLIENT_ID": "synthetic-client+id", "GADS_CLIENT_SECRET": "synthetic-secret&x",
       "GADS_REFRESH_TOKEN": "synthetic-refresh", "GADS_DEVELOPER_TOKEN": "synthetic-developer",
       "TD_API_KEY": "synthetic-td-key"}
QUERY = ("SELECT campaign.id FROM campaign WHERE segments.date BETWEEN "
         "'{{start_date}}' AND '{{end_date}}'")


def response(value):
    return io.BytesIO(value if isinstance(value, bytes) else json.dumps(value).encode())


def http_error(status, retry_after=None):
    headers = {} if retry_after is None else {"Retry-After": retry_after}
    return urllib.error.HTTPError("https://synthetic.invalid/", status,
                                  "synthetic-private-error", headers,
                                  io.BytesIO(b"synthetic-secret-response-body"))


class Opener:
    def __init__(self, *steps):
        self.steps = list(steps)
        self.requests = []

    def open(self, request, timeout):
        self.requests.append(request)
        if not self.steps:
            raise AssertionError("unexpected mock request")
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return response(step)


class ImportTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "queries").mkdir()
        self.query = self.root / "queries" / "campaign.gaql"
        self.query.write_text(QUERY, encoding="utf-8")
        self.config = {
            "api_read_enabled": True, "write_enabled": False, "customer_id": "123-456-7890",
            "run_id": "synthetic-run-1", "start_date": "2026-12-01", "end_date": "2026-12-02",
            "raw_database": "synthetic_raw", "raw_table": "google_ads",
            "td_endpoint": "https://api.treasuredata.com", "max_pages": 3, "max_records": 10,
            "reports": {"campaign": {"enabled": True, "query_file": "queries/campaign.gaql"}},
        }
        self.sink, self.sleep = mock.Mock(), mock.Mock()
        # Fail closed: no test can accidentally construct a real network opener.
        guard = mock.patch.object(ads.urllib.request, "build_opener", side_effect=AssertionError("network forbidden"))
        guard.start()
        self.addCleanup(guard.stop)

    def collect(self, opener, config=None, **kwargs):
        options = {"env": ENV, "opener": opener, "sleep": self.sleep, "now": lambda: 1234.9,
                   "sink": self.sink, "workflow_root": self.root}
        options.update(kwargs)
        return ads.collect(self.config if config is None else config, **options)

    def auth(self, *pages):
        return Opener({"access_token": "synthetic-access"}, *pages)

    def second_report(self):
        self.config["reports"]["customer"] = {"enabled": True, "query_file": "queries/campaign.gaql"}

    def test_disabled_guard_before_any_access_and_digdag_signature(self):
        class Forbidden(dict):
            def get(self, *args):
                raise AssertionError("secret access forbidden")
        for config in (None, {}, {"api_read_enabled": False}, {"api_read_enabled": "true"}):
            with self.subTest(config=config), self.assertRaises(ValueError):
                ads.collect(config, env=Forbidden(), opener=mock.Mock())
        with self.assertRaises(ValueError):
            ads.run(unrelated="ignored")
        with mock.patch.object(ads, "collect", return_value={"total_records": 0}) as collect:
            self.assertEqual(ads.run(self.config, unrelated="ignored"), {"total_records": 0})
            collect.assert_called_once_with(self.config)
        automatic = dict(self.config, run_id="auto")
        with mock.patch.object(ads, "collect") as collect:
            ads.run(automatic)
            ads.run(automatic)
            ids = [call.args[0]["run_id"] for call in collect.call_args_list]
            self.assertNotEqual(ids[0], ids[1])
            self.assertTrue(all(len(value) == 32 and int(value, 16) >= 0 for value in ids))
            self.assertEqual(automatic["run_id"], "auto")
        self.config["run_id"] = "auto"
        self.config["write_enabled"] = True
        self.collect(self.auth({}))
        self.assertEqual(self.sink.call_args.args[0][0]["report_run_id"], "auto")

    def test_oauth_and_ads_fixed_post_headers_body(self):
        self.config["login_customer_id"] = "987-654-3210"
        opener = self.auth({"results": []})
        self.collect(opener)
        oauth, search = opener.requests
        self.assertEqual(oauth.full_url, "https://oauth2.googleapis.com/token")
        self.assertEqual(oauth.get_method(), "POST")
        self.assertEqual(oauth.get_header("Content-type"), "application/x-www-form-urlencoded")
        self.assertEqual(urllib.parse.parse_qs(oauth.data.decode()), {
            "grant_type": ["refresh_token"], "client_id": [ENV["GADS_CLIENT_ID"]],
            "client_secret": [ENV["GADS_CLIENT_SECRET"]], "refresh_token": [ENV["GADS_REFRESH_TOKEN"]]})
        self.assertEqual(search.full_url, "https://googleads.googleapis.com/v26/customers/1234567890/googleAds:search")
        self.assertEqual(search.get_method(), "POST")
        self.assertEqual(search.get_header("Authorization"), "Bearer synthetic-access")
        self.assertEqual(search.get_header("Developer-token"), ENV["GADS_DEVELOPER_TOKEN"])
        self.assertEqual(search.get_header("Login-customer-id"), "9876543210")
        self.assertEqual(search.get_header("Content-type"), "application/json")
        self.assertEqual(json.loads(search.data), {"query": QUERY.replace("{{start_date}}", "2026-12-01").replace("{{end_date}}", "2026-12-02")})

    def test_sequential_pagination_uniform_raw_and_manifest_counts(self):
        self.config["write_enabled"] = True
        self.second_report()
        source = {"campaign": {"id": "1", "name": "synthetic-日本語"}}
        opener = self.auth({"results": [source], "nextPageToken": "synthetic-next"},
                           {"results": [{"campaign": {"id": "2"}}]}, {"results": [{"customer": {"id": "3"}}]})
        self.sink.side_effect = lambda *args: self.assertEqual(len(opener.requests), 4)
        summary = self.collect(opener)
        self.assertEqual(summary, {"reports": {"campaign": 2, "customer": 1}, "total_records": 3,
                                   "written_records": 3, "manifest_count": 1})
        self.sink.assert_called_once()
        rows, config, env = self.sink.call_args.args
        self.assertEqual([r["row_index"] for r in rows], [0, 1, 0, -1])
        self.assertEqual([r["record_type"] for r in rows], ["data"] * 3 + ["run_manifest"])
        self.assertEqual(json.loads(rows[0]["raw_json"]), source)
        self.assertEqual({r["time"] for r in rows}, {1234})
        self.assertIs(type(rows[0]["time"]), int)
        self.assertEqual({r["customer_id"] for r in rows}, {"1234567890"})
        self.assertEqual({r["report_run_id"] for r in rows}, {"synthetic-run-1"})
        expected_keys = {"time", "record_type", "report_name", "report_run_id", "customer_id", "api_version",
                         "window_start_date", "window_end_date", "row_index", "raw_json"}
        self.assertTrue(all(set(r) == expected_keys for r in rows))
        manifest = rows[-1]
        self.assertEqual(manifest["report_name"], "__run_manifest__")
        metadata = json.loads(manifest["raw_json"])
        self.assertEqual(metadata["reports"], {"campaign": 2, "customer": 1})
        self.assertEqual(metadata["window_start_date"], "2026-12-01")
        self.assertEqual(metadata["window_end_date"], "2026-12-02")
        self.assertEqual(metadata["query_version"], "example-v1")
        self.assertEqual(set(metadata["report_queries"]), {"campaign", "customer"})
        self.assertEqual(metadata["report_queries"]["campaign"], json.loads(opener.requests[1].data)["query"])
        self.assertEqual(json.loads(opener.requests[2].data)["pageToken"], "synthetic-next")
        self.assertNotIn("pageToken", json.loads(opener.requests[3].data))
        self.assertTrue(all("pageSize" not in json.loads(r.data) for r in opener.requests[1:]))
        self.assertIsNone(opener.requests[1].get_header("Login-customer-id"))
        self.assertEqual(self.config["customer_id"], "123-456-7890")  # caller config unchanged

    def test_blank_optional_manager_and_explicit_query_version(self):
        self.config.update(login_customer_id="", query_version="approved-query-v2", write_enabled=True)
        opener = self.auth({})
        self.collect(opener)
        self.assertIsNone(opener.requests[1].get_header("Login-customer-id"))
        metadata = json.loads(self.sink.call_args.args[0][-1]["raw_json"])
        self.assertEqual(metadata["query_version"], "approved-query-v2")

    def test_write_disabled_counts_only_and_no_output_or_td_key(self):
        output = io.StringIO()
        env = {k: v for k, v in ENV.items() if k != "TD_API_KEY"}
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            summary = self.collect(self.auth({"results": [{"private": "synthetic-private-row"}]}), env=env)
        self.assertEqual(output.getvalue(), "")
        self.assertEqual(summary["written_records"], 0)
        self.assertEqual(summary["total_records"], 1)
        self.assertNotIn("synthetic", repr(summary))
        self.sink.assert_not_called()

    def test_zero_results_and_no_enabled_reports_still_append_manifest(self):
        self.config["write_enabled"] = True
        for page in ({}, {"results": []}):
            with self.subTest(page=page):
                self.sink.reset_mock()
                summary = self.collect(self.auth(page))
                self.assertEqual(summary["total_records"], 0)
                self.assertEqual(summary["manifest_count"], 1)
                rows = self.sink.call_args.args[0]
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["record_type"], "run_manifest")
                self.assertEqual(json.loads(rows[0]["raw_json"])["reports"], {"campaign": 0})
        self.config["reports"]["campaign"]["enabled"] = False
        opener = Opener()
        summary = self.collect(opener, env={"TD_API_KEY": "synthetic-td-key"})
        self.assertEqual(opener.requests, [])
        self.assertEqual(summary["reports"], {})
        self.assertEqual(len(self.sink.call_args.args[0]), 1)

    def test_401_refresh_once_and_retry_current_page(self):
        opener = self.auth({"results": [{}], "nextPageToken": "page-2"}, http_error(401),
                           {"access_token": "synthetic-refreshed"}, {"results": [{}]})
        self.assertEqual(self.collect(opener)["total_records"], 2)
        self.assertEqual(opener.requests[2].data, opener.requests[4].data)
        self.assertEqual(opener.requests[4].get_header("Authorization"), "Bearer synthetic-refreshed")
        self.sleep.assert_not_called()
        failing = self.auth(http_error(401), {"access_token": "synthetic-new"}, http_error(401))
        with self.assertRaisesRegex(RuntimeError, "authorization failed"):
            self.collect(failing)
        self.assertEqual(len(failing.requests), 4)
        self.sink.assert_not_called()

    def test_repeated_tokens_and_page_cap_fail_without_sink_or_manifest(self):
        self.config["write_enabled"] = True
        for pages, cap in (([{"nextPageToken": "same"}, {"nextPageToken": "same"}], 3),
                           ([{"nextPageToken": "more"}], 1)):
            with self.subTest(cap=cap):
                self.config["max_pages"] = cap
                with mock.patch.object(ads, "_raw", wraps=ads._raw) as raw:
                    with self.assertRaisesRegex(RuntimeError, "page token|page limit"):
                        self.collect(self.auth(*pages))
                    raw.assert_not_called()
                self.sink.assert_not_called()

    def test_record_cap_is_global_and_manifest_does_not_consume_cap(self):
        self.config.update(write_enabled=True, max_records=1)
        self.assertEqual(self.collect(self.auth({"results": [{}]}))["total_records"], 1)
        self.assertEqual(len(self.sink.call_args.args[0]), 2)
        self.sink.reset_mock()
        self.second_report()
        with self.assertRaisesRegex(RuntimeError, "record limit"):
            self.collect(self.auth({"results": [{}]}, {"results": [{}]}))
        self.sink.assert_not_called()

    def test_429_and_transient_status_retries_are_bounded(self):
        for status in (429, 500, 502, 503, 504):
            with self.subTest(status=status):
                self.sleep.reset_mock()
                opener = self.auth(*[http_error(status, "999999") for _ in range(4)])
                with self.assertRaises(RuntimeError):
                    self.collect(opener)
                self.assertEqual(len(opener.requests), 5)
                self.assertEqual(self.sleep.call_args_list, [mock.call(30)] * 3)
        self.sleep.reset_mock()
        self.collect(self.auth(http_error(429, "nonsense"), http_error(503, "nan"), http_error(500, "-2"), {}))
        self.assertEqual(self.sleep.call_args_list, [mock.call(1), mock.call(2), mock.call(0)])
        self.sleep.reset_mock()
        self.collect(Opener(http_error(429, "0.5"), {"access_token": "synthetic-access"}, {}))
        self.sleep.assert_called_once_with(0.5)
        self.sleep.reset_mock()
        with mock.patch.object(ads.time, "time", return_value=0):
            self.collect(self.auth(http_error(429, "Thu, 01 Jan 1970 00:00:10 GMT"), {}))
        self.sleep.assert_called_once_with(10)

    def test_400_no_retry_and_error_body_never_exposed(self):
        for opener in (self.auth(http_error(400)), self.auth(http_error(403)), Opener(http_error(400))):
            with self.subTest():
                out = io.StringIO()
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                    try:
                        self.collect(opener)
                        self.fail("expected HTTP failure")
                    except RuntimeError as error:
                        rendered = "".join(traceback.format_exception(type(error), error, error.__traceback__))
                self.assertNotIn("synthetic-private", rendered)
                self.assertNotIn("synthetic-secret", rendered)
                self.assertEqual(out.getvalue(), "")
                self.assertFalse(opener.steps)
        self.sleep.assert_not_called()

    def test_default_opener_disables_redirects_and_302_does_not_retry(self):
        opener = self.auth(http_error(302))
        with mock.patch.object(ads.urllib.request, "build_opener", return_value=opener) as build:
            with self.assertRaisesRegex(RuntimeError, "302"):
                self.collect(None)
            handler = build.call_args.args[0]
            self.assertIsInstance(handler, ads._NoRedirect)
            self.assertIsNone(handler.redirect_request(None, None, 302, "", {}, "https://synthetic.invalid/"))
        self.assertEqual(len(opener.requests), 2)
        self.sleep.assert_not_called()

    def test_invalid_configs_and_iso_dates_fail_before_requests(self):
        cases = [("write_enabled", "false"), ("customer_id", 1234567890), ("customer_id", "12345"),
                 ("login_customer_id", "bad"), ("api_version", "v26/escape"), ("run_id", " "),
                 ("run_id", "unsafe/token"), ("start_date", "2026-02-30"), ("start_date", "20261201"),
                 ("end_date", "2026-11-01"), ("raw_database", "db;drop"), ("raw_table", "Upper"),
                 ("td_endpoint", "https://api.treasuredata.com.evil.invalid"),
                 ("td_endpoint", "http://api.treasuredata.com"), ("td_endpoint", None),
                 ("max_pages", True), ("max_pages", 0), ("max_pages", 1001),
                 ("max_records", 1000001), ("reports", []),
                 ("reports", {"bad": {"enabled": "true", "query_file": "queries/campaign.gaql"}})]
        for key, value in cases:
            config = copy.deepcopy(self.config)
            config[key] = value
            opener = Opener()
            with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                self.collect(opener, config)
            self.assertEqual(opener.requests, [])
        for endpoint in ads._ENDPOINTS:
            self.assertEqual(ads._config(dict(self.config, td_endpoint=endpoint))["td_endpoint"], endpoint)

    def test_query_paths_traversal_and_symlink_escapes_rejected(self):
        for path in ("../queries/campaign.gaql", "queries/../campaign.gaql", "/tmp/campaign.gaql",
                     "queries/campaign.sql", "queries//campaign.gaql", "queries/missing.gaql"):
            config = copy.deepcopy(self.config)
            config["reports"]["campaign"]["query_file"] = path
            with self.subTest(path=path), self.assertRaises(ValueError):
                self.collect(Opener(), config)
        outside = self.root / "outside.gaql"
        outside.write_text(QUERY)
        self.query.unlink()
        self.query.symlink_to(outside)
        with self.assertRaises(ValueError):
            self.collect(Opener())
        self.query.unlink()
        (self.root / "queries").rmdir()
        (self.root / "queries").symlink_to(self.root, target_is_directory=True)
        (self.root / "campaign.gaql").write_text(QUERY)
        with self.assertRaises(ValueError):
            self.collect(Opener())

    def test_gaql_guard_resources_comments_dates_and_unresolved_braces(self):
        for resource in ads._RESOURCES:
            self.query.write_text("-- comment\nSELECT customer.id /* safe */ FROM " + resource + ";")
            self.assertEqual(self.collect(self.auth({}))["total_records"], 0)
        self.query.write_text("SELECT campaign.name FROM campaign WHERE campaign.name = 'DELETE -- keep'")
        opener = self.auth({})
        self.collect(opener)
        self.assertIn("'DELETE -- keep'", json.loads(opener.requests[1].data)["query"])
        for query in ("DELETE FROM campaign", "SELECT x FROM ad_group", "SELECT x FROM campaign; DELETE FROM customer",
                      "SELECT x FROM campaign; SELECT x FROM customer", "SELECT x FROM campaign, customer",
                      "SELECT x FROM campaign WHERE x={{unknown}}", "SELECT x FROM campaign WHERE x={x}",
                      "SELECT x FROM campaign WHERE x IN (SELECT x FROM customer)"):
            self.query.write_text(query)
            with self.subTest(query=query), self.assertRaises(ValueError):
                self.collect(Opener())

    def test_malformed_ads_data_fails_redacted_without_sink(self):
        self.config["write_enabled"] = True
        for page in (b"synthetic-private-invalid-json", b"\xff", [], None, {"error": {"message": "synthetic-private"}},
                     {"results": {}}, {"results": None}, {"results": [1]}, {"nextPageToken": 1},
                     {"nextPageToken": None}, b'{"results":[{"x":NaN}]}'):
            with self.subTest(page=page), self.assertRaises(RuntimeError) as caught:
                self.collect(self.auth(page))
            self.assertNotIn("synthetic-private", str(caught.exception))
            self.sink.assert_not_called()

    def test_missing_secrets_and_header_controls_never_logged(self):
        for key in ("GADS_DEVELOPER_TOKEN", "GADS_CLIENT_ID", "GADS_CLIENT_SECRET", "GADS_REFRESH_TOKEN"):
            for value in (None, "synthetic-secret\nheader"):
                env = dict(ENV, **{key: value})
                output = io.StringIO()
                with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                    with self.subTest(key=key, value=value), self.assertRaises(ValueError) as caught:
                        self.collect(Opener(), env=env)
                self.assertNotIn("synthetic-secret", str(caught.exception))
                self.assertEqual(output.getvalue(), "")
        self.config["write_enabled"] = True
        env = {k: v for k, v in ENV.items() if k != "TD_API_KEY"}
        opener = Opener()
        with self.assertRaises(ValueError):
            self.collect(opener, env=env)
        self.assertEqual(opener.requests, [])

    def test_mocked_real_sink_uses_single_append_and_explicit_endpoint(self):
        self.config["write_enabled"] = True
        self.config["td_endpoint"] = "https://api.ap02.treasuredata.com"
        pandas, pytd = mock.Mock(), mock.Mock()
        frame = pandas.DataFrame.return_value
        output = io.StringIO()
        with mock.patch.dict(sys.modules, {"pandas": pandas, "pytd": pytd}):
            with contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
                summary = self.collect(self.auth({"results": [{}]}), sink=None)
        pytd.Client.assert_called_once_with(apikey=ENV["TD_API_KEY"], endpoint=self.config["td_endpoint"], database="synthetic_raw")
        pytd.Client.return_value.load_table_from_dataframe.assert_called_once_with(
            frame, "synthetic_raw.google_ads", writer="bulk_import", if_exists="append", fmt="msgpack")
        self.assertEqual(len(pandas.DataFrame.call_args.args[0]), 2)
        self.assertEqual(summary["written_records"], 1)
        self.assertEqual(output.getvalue(), "")

    def test_sink_failure_redaction_and_missing_dependency_clear_failure(self):
        self.config["write_enabled"] = True
        self.sink.side_effect = RuntimeError("synthetic-secret-sink-error")
        with self.assertRaisesRegex(RuntimeError, "^TD RAW append failed$"):
            self.collect(self.auth({}))
        with mock.patch.dict(sys.modules, {"pandas": None, "pytd": None}):
            with self.assertRaisesRegex(RuntimeError, "preinstalled pandas and pytd"):
                self.collect(self.auth({}), sink=None)
        pytd = mock.Mock()
        pytd.Client.side_effect = RuntimeError("synthetic-secret-sdk-error")
        with mock.patch.dict(sys.modules, {"pandas": mock.Mock(), "pytd": pytd}):
            with self.assertRaisesRegex(RuntimeError, "^TD RAW append failed$"):
                self.collect(self.auth({}), sink=None)
        with self.assertRaises(ValueError):
            ads.write_raw([], dict(self.config, write_enabled=False), ENV)

    def test_malformed_oauth_and_oauth_401_are_not_ads_refresh_loops(self):
        for payload in ({}, {"access_token": ""}, {"access_token": 1}, {"access_token": "bad\nheader"},
                        {"error": "synthetic-private"}, [], b"not json"):
            opener = Opener(payload)
            with self.subTest(payload=payload), self.assertRaises(RuntimeError):
                self.collect(opener)
            self.assertEqual(len(opener.requests), 1)
        opener = Opener(http_error(401))
        with self.assertRaisesRegex(RuntimeError, "401"):
            self.collect(opener)
        self.assertEqual(len(opener.requests), 1)

    def test_failed_second_report_and_transport_errors_never_write(self):
        self.config["write_enabled"] = True
        self.second_report()
        for failure in (http_error(400), OSError("synthetic-private-transport"), TimeoutError("synthetic-secret")):
            opener = self.auth({"results": [{}]}, failure)
            with mock.patch.object(ads, "_raw", wraps=ads._raw) as raw:
                with self.subTest(failure=type(failure)), self.assertRaises(RuntimeError) as caught:
                    self.collect(opener)
                self.assertTrue(all(call.args[2] != "__run_manifest__" for call in raw.call_args_list))
            self.assertNotIn("synthetic", str(caught.exception))
            self.sink.assert_not_called()
        self.sleep.assert_not_called()


if __name__ == "__main__":
    unittest.main()
