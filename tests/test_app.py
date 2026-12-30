"""Drive the real Streamlit script with a fake Groq client."""
import json
import os
import unittest
from unittest import mock

from streamlit.testing.v1 import AppTest


def reply(payload: dict):
    response = mock.MagicMock()
    response.choices[0].message.content = json.dumps(payload)
    return response


class App(unittest.TestCase):
    def test_ai_report_chat_and_filters(self):
        report = {"domain": "Retail Sales", "summary": [f"Point {i}" for i in range(6)]}
        query = {"action": "query", "group_by": "City", "metric": "Sales Amount", "agg": "sum", "answer": "City wise"}
        with mock.patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}), mock.patch("groq.Groq") as client:
            create = client.return_value.chat.completions.create
            advice = reply({"overview": "Sab theek"})
            final = reply({"action": "final", "answer": "Delhi aage hai"})
            create.side_effect = [reply(report), advice, reply(query), final, advice]
            app = AppTest.from_file("../app.py", default_timeout=90).run()
            next(b for b in app.button if "Sales" in b.label).click().run()
            self.assertEqual(create.call_count, 0)  # shared key: nothing is sent until the visitor opts in
            app.toggle[0].set_value(True).run()
            self.assertFalse(app.exception)
            self.assertIn("Retail Sales Dashboard", [h.value for h in app.header])
            self.assertFalse(app.warning)

            next(t for t in app.text_input if t.label.startswith("Apna")).input("City wise sales?")
            next(b for b in app.button if b.label == "Jaanch shuru karein").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(create.call_count, 4)  # report, advice, one agent query and its conclusion
            self.assertTrue(any("Sum of Sales Amount" in d.value.columns for d in app.dataframe))

            next(m for m in app.multiselect if m.label == "City").select("Delhi").run()
            self.assertFalse(app.exception)
            self.assertEqual(create.call_count, 5)  # new filters, new advice

    def test_api_failure_falls_back(self):
        with mock.patch.dict(os.environ, {"GROQ_API_KEY": "test-key"}), mock.patch("groq.Groq") as client:
            client.return_value.chat.completions.create.return_value = reply(["not", "an", "object"])
            app = AppTest.from_file("../app.py", default_timeout=90).run()
            next(b for b in app.button if b.label.endswith("HR")).click().run()
            app.toggle[0].set_value(True).run()
            self.assertFalse(app.exception)
            self.assertTrue(app.warning)
            self.assertIn("HR", app.header[0].value)


if __name__ == "__main__":
    unittest.main()
