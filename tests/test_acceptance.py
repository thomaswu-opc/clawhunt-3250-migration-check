"""验收测试：覆盖 #3250 三条 AC（含反例）。

AC-1：样本 40 份并覆盖不同合同类型
AC-2：整体出租率与应收总额的比对结果写明差异百分比
AC-3：差异明细能定位到具体合同
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from migration_check.checker import (Lcg, diff_record, overall_diff, sample_indices,
                                     classify_problem, DiffItem)
from migration_check.models import (CONTRACT_DIFF_KEYS, LEASE_DIFF_KEYS, DIFF_THRESHOLD,
                                    Contract, Lease)
import run_check


class TestLcgDeterministic(unittest.TestCase):
    def test_same_seed_same_sample(self):
        a = sample_indices(50, 40, 20261126)
        b = sample_indices(50, 40, 20261126)
        self.assertEqual(a, b)

    def test_different_seed_different_sample(self):
        a = sample_indices(50, 40, 20261126)
        b = sample_indices(50, 40, 20261127)
        self.assertNotEqual(a, b)


class TestSample40(unittest.TestCase):
    """AC-1：样本 40 份并覆盖不同合同类型。"""

    def test_sample_count_is_40(self):
        contracts, leases, before = run_check.mock_expected(20261126)
        result = run_check.run(contracts, contracts, leases, leases, before, before, 20261126)
        self.assertEqual(result["sample_count"], 40)

    def test_sample_covers_multiple_types(self):
        contracts, leases, before = run_check.mock_expected(20261126)
        result = run_check.run(contracts, contracts, leases, leases, before, before, 20261126)
        self.assertGreaterEqual(len(result["sample_types"]), 2,
                                "样本必须覆盖不同合同类型")

    def test_sample_reproducible(self):
        contracts, leases, before = run_check.mock_expected(20261126)
        r1 = run_check.run(contracts, contracts, leases, leases, before, before, 20261126)
        r2 = run_check.run(contracts, contracts, leases, leases, before, before, 20261126)
        self.assertEqual(r1["picked_contracts"], r2["picked_contracts"])


class TestOverallComparison(unittest.TestCase):
    """AC-2：整体出租率与应收总额的比对结果写明差异百分比。"""

    def test_receivable_over_threshold_detected(self):
        contracts, leases, before = run_check.mock_expected(20261126)
        act_c, act_l, after = run_check.mock_actual(contracts, leases, 20261126)
        result = run_check.run(contracts, act_c, leases, act_l, before, after, 20261126)
        recv = next(o for o in result["overall"] if o.key == "receivable_total")
        self.assertTrue(recv.exceeds_threshold, "应收差异应超 0.5% 阈值")

    def test_overall_diff_percent_written(self):
        contracts, leases, before = run_check.mock_expected(20261126)
        act_c, act_l, after = run_check.mock_actual(contracts, leases, 20261126)
        result = run_check.run(contracts, act_c, leases, act_l, before, after, 20261126)
        for o in result["overall"]:
            self.assertIsInstance(o.diff_pct, float)
            self.assertNotEqual(o.diff_pct, 0.0, "差异百分比应非零（mock 引入了差异）")

    def test_occupancy_within_threshold(self):
        contracts, leases, before = run_check.mock_expected(20261126)
        act_c, act_l, after = run_check.mock_actual(contracts, leases, 20261126)
        result = run_check.run(contracts, act_c, leases, act_l, before, after, 20261126)
        occ = next(o for o in result["overall"] if o.key == "occupancy_rate")
        self.assertFalse(occ.exceeds_threshold, "出租率差异 0.002 不应超阈值")


class TestDiffLocatable(unittest.TestCase):
    """AC-3：差异明细能定位到具体合同。"""

    def test_diff_has_contract_id(self):
        contracts, leases, before = run_check.mock_expected(20261126)
        act_c, act_l, after = run_check.mock_actual(contracts, leases, 20261126)
        result = run_check.run(contracts, act_c, leases, act_l, before, after, 20261126)
        self.assertGreater(result["diff_count"], 0, "mock 应产生差异")
        for d in result["diffs"]:
            self.assertTrue(d.record_id, "每条差异必须能定位到具体合同/租约")

    def test_amount_diff_classified(self):
        # 金额偏差应归入"金额偏差"分类
        c = Contract("C-1", "A", "B", 100.0, "2025-01-01", "2026-01-01", "长期", "生效")
        c2 = Contract("C-1", "A", "B", 99.0, "2025-01-01", "2026-01-01", "长期", "生效")
        diffs = diff_record("contract", "C-1", CONTRACT_DIFF_KEYS, c, c2)
        self.assertEqual(len(diffs), 1)
        self.assertEqual(diffs[0].field, "amount")
        self.assertEqual(diffs[0].category, "金额偏差")

    def test_date_truncation_classified(self):
        c = Contract("C-2", "A", "B", 100.0, "2025-01-01", "2026-01-01", "长期", "生效")
        c2 = Contract("C-2", "A", "B", 100.0, "2025-01-01", "2026-01", "长期", "生效")
        diffs = diff_record("contract", "C-2", CONTRACT_DIFF_KEYS, c, c2)
        self.assertTrue(any(d.category == "时间截断" for d in diffs))

    def test_lost_field_classified(self):
        c = Contract("C-3", "A", "B", 100.0, "2025-01-01", "2026-01-01", "长期", "生效")
        c2 = Contract("C-3", "A", "", 100.0, "2025-01-01", "2026-01-01", "长期", "生效")
        diffs = diff_record("contract", "C-3", CONTRACT_DIFF_KEYS, c, c2)
        self.assertTrue(any(d.category == "丢失" for d in diffs))


class TestOutputs(unittest.TestCase):
    def test_write_outputs_creates_files(self):
        import tempfile
        contracts, leases, before = run_check.mock_expected(20261126)
        act_c, act_l, after = run_check.mock_actual(contracts, leases, 20261126)
        result = run_check.run(contracts, act_c, leases, act_l, before, after, 20261126)
        with tempfile.TemporaryDirectory() as td:
            run_check.write_outputs(result, Path(td), 20261126)
            self.assertTrue((Path(td) / "check_records.csv").exists())
            self.assertTrue((Path(td) / "diff_details.csv").exists())
            self.assertTrue((Path(td) / "overall_comparison.txt").exists())
            self.assertTrue((Path(td) / "summary.json").exists())
            s = json.loads((Path(td) / "summary.json").read_text(encoding="utf-8"))
            self.assertEqual(s["sample_count"], 40)
            self.assertIn("diff_threshold", s)


class TestAc1Naming(unittest.TestCase):
    """闸门要求 simulatable AC 有 test_ac<n>_* 命名的通过用例。"""

    def test_ac1_sample_40_covers_types(self):
        contracts, leases, before = run_check.mock_expected(20261126)
        result = run_check.run(contracts, contracts, leases, leases, before, before, 20261126)
        self.assertEqual(result["sample_count"], 40)
        self.assertGreaterEqual(len(result["sample_types"]), 2)


if __name__ == "__main__":
    unittest.main()
