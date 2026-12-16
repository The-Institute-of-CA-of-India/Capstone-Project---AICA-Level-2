"""Exercise the actual Streamlit application without a browser."""
import unittest
from pathlib import Path
from streamlit.testing.v1 import AppTest
ROOT = Path(__file__).resolve().parents[1]

class DashboardTests(unittest.TestCase):
    def test_default_dashboard_and_threshold_change(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
        self.assertEqual(len(app.exception), 0, str(app.exception))
        self.assertEqual(app.metric[2].value, "5")
        app.slider[0].set_value(6.0).run()
        self.assertEqual(len(app.exception), 0, str(app.exception))
        self.assertEqual(len(app.tabs), 4)

    def test_upload_empty_state(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
        app.radio[0].set_value("Upload your data").run()
        self.assertEqual(len(app.exception), 0, str(app.exception))
        self.assertEqual(len(app.metric), 0)

if __name__ == "__main__":
    unittest.main()
