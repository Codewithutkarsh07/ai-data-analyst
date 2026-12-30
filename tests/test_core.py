import io
import json
import unittest
import zipfile
from unittest import mock

import openpyxl
import pandas as pd

from core import agent, ai, data, report
from core.charts import figure
from core.excel import SHEETS, build_workbook
from core.export import to_html
from core.samples import SAMPLES

EVIL = "</script><script>alert(1)</script>"


def csv(text: str) -> data.Dataset:
    return data.clean(data.read_file(text.encode("utf-8"), "t.csv"))


class Cleaning(unittest.TestCase):
    def test_types_and_formats(self):
        ds = csv("Order Date,Amount,City,Phone,Empty\n"
                 "05/01/2026,\"₹1,200\",Delhi,09876543210,\n"
                 "25/01/2026,\"(300)\",Delhi,09876543211,\n"
                 "07/02/2026,n/a,Pune,09876543212,\n")
        self.assertEqual(ds.kinds["Order Date"], "date")
        self.assertEqual(ds.df["Order Date"].iloc[0], pd.Timestamp("2026-01-05"))
        self.assertEqual(ds.kinds["Amount"], "numeric")
        self.assertEqual(ds.df["Amount"].sum(), 900)
        self.assertEqual(ds.df["Phone"].iloc[0], "09876543210")
        self.assertNotIn("Empty", ds.df.columns)
        self.assertEqual(ds.health["missing"], 1)

    def test_us_and_iso_dates(self):
        self.assertEqual(csv("d\n01/25/2026\n").df["d"].iloc[0], pd.Timestamp("2026-01-25"))
        self.assertEqual(csv("d\n2026-03-04\n").df["d"].iloc[0], pd.Timestamp("2026-03-04"))

    def test_duplicates_are_optional(self):
        raw = pd.DataFrame({"a": [1, 1, 2]})
        self.assertEqual(len(data.clean(raw).df), 3)
        self.assertEqual(len(data.clean(raw, drop_duplicates=True).df), 2)

    def test_empty_file_rejected(self):
        with self.assertRaises(ValueError):
            data.clean(pd.DataFrame({"a": [None, None]}))


class Analysis(unittest.TestCase):
    def setUp(self):
        self.ds = data.clean(SAMPLES["Sales"]())

    def test_every_sample_gives_full_report(self):
        for name, make in SAMPLES.items():
            ds = data.clean(make())
            result = ai.rule_based(ds)
            self.assertEqual(len(result["kpis"]), 4, name)
            self.assertGreaterEqual(len(result["charts"]), 3, name)
            self.assertEqual(len(result["summary"]), 6, name)
            for spec in result["charts"]:
                self.assertIsNotNone(figure(ds.df, spec), name)

    def test_bad_ai_output_is_repaired(self):
        result = ai.validate_analysis(self.ds, {
            "domain": "Retail", "summary": ["ek"],
            "kpis": [{"label": "x", "column": "Nope", "agg": "sum"}, {"label": "y", "column": "City", "agg": "sum"}],
            "charts": [{"type": "line", "x": "City", "y": "*", "agg": "count"}, "junk"],
        })
        self.assertEqual(len(result["kpis"]), 4)
        self.assertEqual(len(result["summary"]), 6)
        self.assertTrue(all(c["x"] in self.ds.kinds for c in result["charts"]))
        ai.validate_analysis(self.ds, {"kpis": "bad", "charts": None, "summary": 5})

    def test_payload_stays_small_and_has_five_rows(self):
        wide = data.clean(pd.DataFrame({f"column number {i}": ["some long text value"] * 9 for i in range(150)}))
        payload = ai.build_payload(data.profile(wide))
        self.assertLessEqual(len(payload), 12_000)
        self.assertEqual(len(json.loads(ai.build_payload(data.profile(self.ds)))["sample_rows"]), 5)

    def test_groq_request_and_response(self):
        reply = mock.MagicMock()
        reply.choices[0].message.content = json.dumps({"domain": "Retail", "summary": ["a"] * 6})
        with mock.patch("groq.Groq") as client:
            client.return_value.chat.completions.create.return_value = reply
            result = ai.analyze(self.ds, data.profile(self.ds), [{"name": "Groq", "key": "k", "model": ai.DEFAULT_MODEL}])
        self.assertEqual(result["domain"], "Retail")
        sent = client.return_value.chat.completions.create.call_args.kwargs
        self.assertEqual(sent["response_format"], {"type": "json_object"})

    def test_next_provider_is_used_when_one_fails(self):
        good = mock.MagicMock(status_code=200)
        good.json.return_value = {"choices": [{"message": {"content": '```json\n{"overview": "theek"}\n```'}}]}
        providers = [{"name": n, "key": "k", "model": "m"} for n in ("Google Gemini", "OpenRouter")]
        full = report.build(self.ds, self.ds.df, ai.rule_based(self.ds))
        with mock.patch("requests.post", side_effect=[mock.MagicMock(status_code=429), good]) as post:
            result = ai.advise(ai.rule_based(self.ds), full, providers)
        self.assertEqual(result["overview"], "theek")
        self.assertEqual(post.call_count, 2)
        self.assertNotIn("ORD-1", ai.advice_payload(ai.rule_based(self.ds), full))

    def test_findings_match_the_data(self):
        full = report.build(self.ds, self.ds.df, ai.rule_based(self.ds))
        returned = next(f for f in full["findings"] if "'Returned'" in f["problem"] or "'Pending'" in f["problem"])
        value = returned["problem"].split("'")[1]
        self.assertIn(f"{int((self.ds.df.Status == value).sum()):,} entries", returned["evidence"])
        self.assertTrue(any("Duplicate" in f["problem"] for f in full["findings"]))
        self.assertEqual(len(full["actions"]), len(full["findings"]))

    def test_chat_query(self):
        spec = {"mode": "query", "group_by": "City", "metric": "Sales Amount", "agg": "sum", "limit": 2,
                "filters": [{"column": "Status", "op": "==", "value": "delivered"}]}
        _, table = ai.run_query(self.ds, self.ds.df, spec)
        want = self.ds.df[self.ds.df.Status == "Delivered"].groupby("City")["Sales Amount"].sum().max()
        self.assertEqual(table.iloc[0, 1], want)
        self.assertEqual(len(table), 2)

    def test_chat_rejects_unknown_things(self):
        for spec in ({"metric": "os.system", "agg": "sum"}, {"agg": "count", "group_by": "nope"},
                     {"agg": "count", "filters": [{"column": "City", "op": "eval", "value": 1}]},
                     {"agg": "count", "filters": "junk"}):
            with self.assertRaises(ai.AIError):
                ai.run_query(self.ds, self.ds.df, spec)

    def test_filters(self):
        got = data.apply_filters(self.ds, {"City": ["Delhi", data.BLANK]}, {"Order Date": ("2026-03-01", "2026-03-31")})
        self.assertTrue(got["City"].fillna(data.BLANK).isin(["Delhi", data.BLANK]).all())
        self.assertEqual(set(got["Order Date"].dt.month), {3})

    def test_partial_month_compares_same_days(self):
        days = pd.date_range("2026-01-01", "2026-02-10")
        frame = pd.DataFrame({"d": days, "v": 1.0})
        change, label = data.period_change(frame, "d", "v", "sum")
        self.assertEqual(change, 0)
        self.assertIn("1–10", label)


class Agent(unittest.TestCase):
    def setUp(self):
        self.ds = data.clean(SAMPLES["Sales"]())
        self.providers = [{"name": "Groq", "key": "k", "model": "m"}]

    def ask(self, replies):
        sent = []

        def fake(providers, system, user, max_tokens):
            sent.append(user)
            item = replies[min(len(sent) - 1, len(replies) - 1)]
            if isinstance(item, Exception):
                raise item
            return item

        with mock.patch("core.ai._call", side_effect=fake):
            return agent.run(self.ds, self.ds.df, "Sales kyun giri?", self.providers), sent

    def test_it_reads_results_before_concluding(self):
        query = {"action": "query", "group_by": "City", "metric": "Sales Amount", "agg": "sum", "why": "city"}
        outcome, sent = self.ask([query, {"action": "final", "answer": "ok"}])
        self.assertEqual(outcome["answer"], "ok")
        self.assertEqual(len(outcome["steps"]), 1)
        top = outcome["steps"][0]["table"].iloc[0, 0]
        self.assertIn(top, sent[1].split("RESULT:")[1])
        self.assertNotIn("ORD-1", "".join(sent))  # no raw rows or IDs leave the app

    def test_it_cannot_loop_forever_or_read_ids(self):
        outcome, sent = self.ask([{"action": "query", "group_by": "Order ID", "metric": "*", "agg": "count"}])
        self.assertEqual(len(sent), agent.MAX_STEPS + 1)
        self.assertEqual(outcome["steps"], [])
        self.assertNotIn("ORD-1", "".join(sent))

    def test_limit_in_the_middle_keeps_the_evidence(self):
        query = {"action": "query", "metric": "*", "agg": "count"}
        outcome, _ = self.ask([query, ai.AIError("limit")])
        self.assertIn("limit", outcome["answer"])
        self.assertEqual(len(outcome["steps"]), 1)


class Hostile(unittest.TestCase):
    BAD = "</script><img src=x onerror=alert(1)>"

    def test_huge_unpacked_excel_is_refused(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("xl/sharedStrings.xml", b"0" * (data.MAX_UNZIPPED + 1))
        with self.assertRaisesRegex(ValueError, "badi"):
            data.excel_sheets(buffer.getvalue())

    def test_upload_text_stays_text_in_both_downloads(self):
        frame = pd.DataFrame({"City": [self.BAD, "=1+1", "Delhi"] * 4, self.BAD: [1, 2, 3] * 4})
        ds = data.clean(frame)
        analysis = ai.rule_based(ds)
        full = report.build(ds, ds.df, analysis)
        page = to_html(ds.df, ds.df, analysis, ds.health, self.BAD, None, full["findings"]).decode()
        self.assertNotIn("<img src=x", page)
        book = openpyxl.load_workbook(io.BytesIO(build_workbook(ds, ds.df, analysis, "")))
        sheet = book["Cleaned Data"]
        cell = next(c for row in sheet.iter_rows() for c in row if c.value == "=1+1")
        self.assertEqual(cell.data_type, "s")


class Exports(unittest.TestCase):
    def setUp(self):
        raw = SAMPLES["Sales"]()
        raw.loc[0, "City"] = EVIL
        raw.loc[1, "City"] = "=HYPERLINK(\"http://x\")"
        self.ds = data.clean(raw)
        self.analysis = ai.rule_based(self.ds)
        self.analysis["summary"][0] = EVIL

    def test_excel(self):
        advice = {"overview": EVIL, "problems": [{"problem": "=1+1", "why": "w", "solution": "s", "steps": ["a"]}],
                  "opportunities": ["o"], "risks": []}
        blob = build_workbook(self.ds, self.ds.df, self.analysis, "", advice)
        book = openpyxl.load_workbook(io.BytesIO(blob))
        self.assertEqual(book.sheetnames, SHEETS)
        self.assertEqual(book["Cleaned Data"].max_row, len(self.ds.df) + 1)
        # The only formulas are our own KPI formulas.
        formulas = [(ws.title, c.value) for ws in book for r in ws.iter_rows() for c in r if c.data_type == "f"]
        self.assertTrue(formulas)
        self.assertTrue(all(t == "KPI & Group Summary" and "'Cleaned Data'!" in v for t, v in formulas))

    def test_excel_for_every_sample(self):
        for make in SAMPLES.values():
            ds = data.clean(make())
            build_workbook(ds, ds.df, ai.rule_based(ds), "")
        plain = data.clean(pd.DataFrame({"name": ["a", "b", "c"]}))
        build_workbook(plain, plain.df, ai.rule_based(plain), "")

    def test_html_is_offline_and_escaped(self):
        page = to_html(self.ds.df, self.ds.df, self.analysis, self.ds.health, "City: " + EVIL).decode()
        self.assertNotIn(EVIL, page)
        self.assertNotIn('src="https://cdn.plot.ly', page)
        self.assertGreater(len(page), 1_000_000)  # plotly.js is inside the file

    def test_exports_with_no_rows(self):
        empty = self.ds.df.iloc[0:0]
        build_workbook(self.ds, empty, self.analysis, "x")
        to_html(empty, self.ds.df, self.analysis, self.ds.health, "x")


if __name__ == "__main__":
    unittest.main()
