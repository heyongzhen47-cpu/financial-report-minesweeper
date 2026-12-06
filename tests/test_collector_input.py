import contextlib
import importlib
import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from scripts.evaluate_rules import evaluate


class CollectorInputTest(unittest.TestCase):
    def test_collect_and_score_mock_api_data(self):
        scripts = Path(__file__).resolve().parents[1] / "scripts"

        class SampleClient:
            def __init__(self, token):
                pass

            def _safe_call(self, endpoint, **kwargs):
                sample = {
                    "stock_basic": {"ts_code": "600519.SH", "name": "合成样本", "industry": "食品"},
                    "fina_audit": {"end_date": "20241231", "ann_date": "20250430",
                                   "audit_result": "标准无保留意见"},
                    "balancesheet": {"end_date": "20241231", "goodwill": 42,
                                     "total_hldr_eqy_exc_min_int": 100, "oth_receiv": float("inf")},
                }
                return pd.DataFrame([sample[endpoint]]) if endpoint in sample else pd.DataFrame()

        with patch.object(sys, "path", [str(scripts), *sys.path]):
            collector = importlib.import_module("minesweeper_data")
        with patch.object(collector, "get_token", return_value="synthetic"),                 patch.object(collector, "TushareClient", SampleClient),                 contextlib.redirect_stderr(io.StringIO()):
            data = collector.collect_minesweeper_data("600519")
        self.assertIsNone(data["balance"][0]["oth_receiv"])
        result = evaluate(data, 2024)
        self.assertEqual(result["rules"]["0.2"]["status"], "PASS")
        self.assertEqual(result["rules"]["5.7"]["status"], "FAIL")
        self.assertEqual(result["scoring"]["observed_points"], 3)
        self.assertIsNone(result["scoring"]["risk_level"])

