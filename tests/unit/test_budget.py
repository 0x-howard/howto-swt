#!/usr/bin/env python3
"""Deterministic budget and calculation unit tests."""
import copy
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))
from compare_budget import calculate  # noqa: E402
from budget import (  # noqa: E402
    ASSISTED_ZERO_STATE_INCOME_TAX, calculate_net_income, calculate_position_overview, format_calculation,
    format_position_detail, format_position_overview,
)

class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((ROOT / "assets/budget-example.json").read_text(encoding="utf-8"))

    def scenario(self):
        return self.data["offers"][0]["scenarios"]["base"]

    def result(self):
        return calculate(self.data)["offers"][0]["scenarios"]["base"]

    def test_independent_arithmetic(self):
        result = self.result()
        self.assertEqual(result["gross_earned_usd"], "4992.00")
        self.assertEqual(result["living_expenses_usd"], "3120.00")
        self.assertEqual(result["net_cash_change_usd"], "-1928.00")
        self.assertEqual(result["net_cash_change_cny"], "-13881.60")
        self.assertEqual(result["startup_cash_required_usd"], "4400.00")

    def test_first_pay_cash_not_double_counted(self):
        self.scenario()["cash_living_before_first_pay_usd"] += 100
        self.assertEqual(self.result()["net_cash_change_usd"], "-1928.00")
        self.assertEqual(self.result()["startup_cash_required_usd"], "4500.00")

    def test_refund_timing_and_unpaid_wages(self):
        self.scenario()["deposit_returned_by_end_usd"] = 300
        self.assertEqual(self.result()["net_cash_change_usd"], "-1628.00")
        self.scenario()["gross_pay_unreceived_usd"] = 200
        self.assertEqual(self.result()["net_cash_change_usd"], "-1828.00")

    def test_unknown_not_zero(self):
        for value in (None, "140", True, float("nan"), float("inf"), -1):
            with self.subTest(value=value):
                self.scenario()["housing_weekly_usd"] = value
                with self.assertRaises(ValueError):
                    calculate(self.data)

    def test_second_job_not_in_base(self):
        self.scenario()["second_job_income_usd"] = 1000
        with self.assertRaises(ValueError):
            calculate(self.data)

    def test_input_not_mutated_or_sorted(self):
        original = copy.deepcopy(self.data)
        result = calculate(self.data)
        self.assertEqual(self.data, original)
        self.assertEqual([x["id"] for x in result["offers"]], [x["id"] for x in original["offers"]])

    def test_budget_cli_smoke(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPTS / "budget.py"), "--json", str(ROOT / "assets/net-income-example.json")],
            cwd=ROOT,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('"offers"', result.stdout)

class NetIncomeCalculatorTests(unittest.TestCase):
    def manual_offer(self, **overrides):
        offer = {
            "id": "offer-a",
            "label": "Offer A",
            "state": "Texas",
            "wage_usd_per_hour": 16,
            "hours_per_week": 40,
            "start_date": "2027-06-01",
            "end_date": "2027-09-01",
            "rent_usd_per_week": 150,
            "transport_usd_per_week": 10,
            "food_usd_per_week": 50,
            "other_fixed_usd": 100,
            "tax": {
                "federal_income_tax_percent": 10,
                "state_income_tax_percent": 0,
            },
        }
        offer.update(overrides)
        return offer

    def calculate(self, offers, tax_mode="manual_rates", fx=7.2):
        data = {"tax_mode": tax_mode, "offers": offers}
        if fx is not None:
            data["fx_cny_per_usd"] = fx
        return calculate_net_income(data)

    def test_dates_calculate_days_weeks_and_full_net_income(self):
        item = self.calculate([self.manual_offer()])["offers"][0]
        self.assertEqual(item["period"]["calendar_days"], 93)
        self.assertEqual(item["period"]["work_weeks"], "13.28571428571428571428571429")
        self.assertEqual(item["gross_income_usd"], "8502.86")
        self.assertEqual(item["estimated_taxes"]["total_usd"], "850.29")
        self.assertEqual(item["housing_cost_usd"], "1992.86")
        self.assertEqual(item["other_known_costs_usd"], "897.14")
        self.assertEqual(item["estimated_net_income_usd"], "4762.57")
        self.assertEqual(item["estimated_net_income_cny"], "34290.48")

    def test_date_and_direct_weeks_conflict_needs_confirmation(self):
        offer = self.manual_offer(work_weeks=13)
        item = self.calculate([offer])["offers"][0]
        self.assertEqual(item["calculation_status"], "needs_confirmation")
        self.assertEqual(item["period"]["status"], "needs_confirmation")
        self.assertIsNone(item.get("estimated_net_income_usd"))

    def test_manual_mode_never_defaults_federal_tax_rate(self):
        offer = self.manual_offer(tax={"state_income_tax_percent": 0})
        item = self.calculate([offer])["offers"][0]
        self.assertEqual(item["calculation_status"], "tax_pending")
        self.assertEqual(item["estimated_taxes"]["status"], "needs_rates")
        self.assertIsNone(item["estimated_taxes"]["total_usd"])
        self.assertIsNone(item["estimated_net_income_usd"])

    def test_data_assisted_texas_uses_only_documented_state_zero(self):
        offer = self.manual_offer(
            work_weeks=13,
            tax={"known_federal_income_tax_withheld_usd": 500},
        )
        offer.pop("start_date")
        offer.pop("end_date")
        item = self.calculate([offer], tax_mode="data_assisted", fx=None)["offers"][0]
        self.assertEqual(item["estimated_taxes"]["status"], "known_withholding")
        self.assertEqual(item["estimated_taxes"]["federal_income_tax_usd"], "500.00")
        self.assertEqual(item["estimated_taxes"]["state_income_tax_usd"], "0.00")
        self.assertEqual(item["estimated_net_income_usd"], "4990.00")
        self.assertIsNone(item["estimated_net_income_cny"])
        self.assertEqual(item["fx_status"], "needs_current_or_user_provided_rate")

    def test_data_assisted_nonzero_state_stays_pending_without_evidence(self):
        offer = self.manual_offer(
            state="California",
            work_weeks=13,
            tax={"known_federal_income_tax_withheld_usd": 500},
        )
        offer.pop("start_date")
        offer.pop("end_date")
        item = self.calculate([offer], tax_mode="data_assisted")["offers"][0]
        self.assertEqual(item["calculation_status"], "tax_pending")
        self.assertIn("州所得税", item["estimated_taxes"]["pending_components"])
        self.assertIsNone(item["estimated_net_income_usd"])

    def test_named_work_states_are_accepted_without_inventing_rates(self):
        expected_codes = {
            "Texas": "TX", "California": "CA", "South Carolina": "SC", "New York": "NY",
        }
        for state, code in expected_codes.items():
            with self.subTest(state=state):
                offer = self.manual_offer(state=state, work_weeks=13, tax={})
                offer.pop("start_date")
                offer.pop("end_date")
                item = self.calculate([offer], tax_mode="data_assisted")["offers"][0]
                self.assertEqual(item["state"], code)
                if code == "TX":
                    self.assertEqual(item["estimated_taxes"]["state_income_tax_usd"], "0.00")
                else:
                    self.assertIn("州所得税", item["estimated_taxes"]["pending_components"])

    def test_multiple_offers_compare_only_complete_net_estimates(self):
        data = json.loads((ROOT / "assets/net-income-example.json").read_text(encoding="utf-8"))
        result = calculate_net_income(data)
        self.assertEqual(result["comparison"]["status"], "complete")
        self.assertEqual(result["comparison"]["offers_with_net_estimate"], ["offer-a", "offer-b"])
        output = format_calculation(result)
        self.assertIn("Offer 比较", output)
        self.assertIn("Offer A", output)
        self.assertIn("按 ¥7.20 / $", output)

    def test_overtime_requires_explicit_rate(self):
        offer = self.manual_offer(overtime_hours_per_week=2)
        with self.assertRaises(ValueError):
            self.calculate([offer])

class PositionOverviewTests(unittest.TestCase):
    def setUp(self):
        self.defaults = json.loads((ROOT / "tests/unit/fixtures/position_assumptions.json").read_text(encoding="utf-8"))

    def test_money_precision_and_break_even_outside_work_period(self):
        answer = format_position_overview(self.overview({"wage_usd_per_hour": 16.25, "hours_per_week": 20, "project_cost_usd": 50000}, fx_cny_per_usd=7))
        self.assertIn("$16.25", answer)
        self.assertIn("单靠本岗位无法回本", answer)
        self.assertNotIn("（超过工期）", answer)

    def test_offer_details_write_analysis_and_special_notes(self):
        details = {"sponsor": "CHI", "tips": True, "meals": "free_at_work", "housing_utilities_included": True,
                   "housing_deducted_from_pay": True, "housing_deposit_usd": 0, "housing_contract": True,
                   "commute_bike_minutes": 40, "employer_transport": "assist", "second_job_allowed": True,
                   "ssn_required_before_work": True, "ssn_employer_assist": True, "ssn_office": "Concord, NH",
                   "ssn_office_miles": 30, "training_reduced_hours": True, "open_availability": True,
                   "multiple_locations": 3, "dress_code": "自备防滑鞋。"}
        answer = format_position_overview(calculate_position_overview({"assumptions_confirmed": True, "fx_cny_per_usd": 6.8, "missing_confirmed": True, "offers": [{
            "label": "Dunkin", "city": "Meredith", "state": "NH", "wage_usd_per_hour": 14.5, "hours_per_week": 32,
            "rent_usd_per_week": 100, "details": details}]}))
        self.assertTrue(answer.startswith("**假设项目费 ¥25,000，按 $14.50/h、平均每周 32 小时计算"))
        self.assertIn("| 收入 | $14.50/h；平均 32h/周；约 13 周（估） | 无州所得税，约 10% 的联邦税费 |", answer)
        self.assertIn("水电网全包，从工资扣除", answer)
        self.assertIn("上班期间免费餐饮", answer)
        self.assertIn("住处到岗骑车约 40 分钟；雇主协助安排交通", answer)
        self.assertIn("| 二工 | 可以（需 CHI 批准） |", answer)
        self.assertIn("| 落地便利 | 需先有 SSN 才能开工；雇主协助办理 | 办 SSN（SSA）：Concord, NH（约 30 英里） |", answer)
        notes = answer.split("特殊注意事项", 1)[1]
        for title in ("项目费与工期", "SSN 与开工", "培训期工时", "小费", "排班与门店", "二工审批", "住房合同与押金", "着装自备", "SWT 地点背景"):
            self.assertIn(f"**{title}**", notes)
        self.assertIn("Meredith 的参与者计数", notes)
        self.assertNotIn("工时不保证", answer)

    def test_two_offers_compare_in_analysis_and_group_shared_notes(self):
        shared = {"tips": True, "second_job_allowed": True, "sponsor": "CHI"}
        answer = format_position_overview(calculate_position_overview({"assumptions_confirmed": True, "fx_cny_per_usd": 6.8, "missing_confirmed": True, "offers": [
            {"label": "甲", "state": "NH", "wage_usd_per_hour": 14.5, "hours_per_week": 32, "rent_usd_per_week": 100,
             "details": {**shared, "ssn_required_before_work": True}},
            {"label": "乙", "state": "SC", "wage_usd_per_hour": 11, "hours_per_week": 32, "rent_usd_per_week": 150,
             "details": {**shared, "ssn_required_before_work": False}},
        ]}))
        first = answer.splitlines()[0]
        self.assertIn("甲 更高，每周多剩约", first)
        self.assertIn("两份岗位按当前工时都无法回本", first)
        self.assertIn("| 要素 | 项目 | 甲 | 乙 |\n", answer)
        self.assertIn("| 收入 | 时薪 | $14.50/h | $11/h |", answer)
        self.assertIn("|  | 税费 | 约 10%，无州所得税 | 约 15%（联邦和州） |", answer)
        self.assertIn("**对比要点**\n\n- **时薪**：甲 高 $3.50。\n- **税费**：甲 低约 5 个百分点。\n- **周租**：甲 每周少 $50。", answer)
        notes = answer.split("特殊注意事项", 1)[1]
        self.assertIn("**两份岗位共同**", notes)
        self.assertEqual(notes.count("**小费**"), 1)
        self.assertEqual(notes.count("**二工审批**"), 1)
        self.assertIn("**甲**\n\n- **SSN 与开工**", notes)

    def test_offer_details_are_validated(self):
        base = {"wage_usd_per_hour": 14, "hours_per_week": 32}
        for bad in ({"unknown": True}, {"tips": "yes"}, {"meals": "sometimes"}, {"multiple_locations": True}):
            with self.assertRaises(ValueError):
                calculate_position_overview({"assumptions_confirmed": True, "offers": [{**base, "details": bad}]})

    def overview(self, *offers, **top):
        state_fixture = {
            "常见周租": "$100–150/week",
            "每周基础开销": "$80–120/week",
            "好不好找": "一般偏难",
            "SSN": "一般",
        }
        with patch("budget._overview_defaults", return_value=copy.deepcopy(self.defaults)), \
                patch("budget._state_reference", side_effect=lambda state: state_fixture if state else {}):
            payload = {"offers": list(offers), "fx_cny_per_usd": 10, **top}
            if "assumptions_confirmed" not in payload and len(payload["offers"]) <= 3:
                payload["assumptions_confirmed"] = True
            return calculate_position_overview(payload)

    def test_chart_cli_writes_svg_outside_skill_folder(self):
        data = {"fx_cny_per_usd": 6.8, "assumptions_confirmed": True, "offers": [
            {"id": "A", "label": "A", "state": "MD", "wage_usd_per_hour": 15.5, "expected_hours": 36,
             "min_hours": 32, "max_hours": 40, "work_weeks": 13, "rent_usd_per_week": 150, "project_cost_cny": 25000},
            {"id": "B", "label": "B", "state": "WI", "wage_usd_per_hour": 14, "hours_per_week": 40,
             "hours_guaranteed": True, "work_weeks": 12, "rent_usd_per_week": 110, "project_cost_cny": 25000}]}
        with tempfile.TemporaryDirectory() as temp:
            source = Path(temp) / "input.json"
            source.write_text(json.dumps(data), encoding="utf-8")
            target = Path(temp) / "chart.svg"
            run = subprocess.run([sys.executable, str(ROOT / "scripts/budget.py"), "--chart", str(target), str(source)],
                                 text=True, capture_output=True, check=False)
            self.assertEqual(run.returncode, 0, run.stderr)
            svg = target.read_text(encoding="utf-8")
            self.assertTrue(svg.startswith("<svg"))
            self.assertEqual(svg.count("<polyline"), 2)
            self.assertIn("持平", svg)
            blocked = subprocess.run([sys.executable, str(ROOT / "scripts/budget.py"), "--chart",
                                      str(ROOT / "chart.svg"), str(source)], text=True, capture_output=True, check=False)
            self.assertEqual(blocked.returncode, 2)
            self.assertFalse((ROOT / "chart.svg").exists())

    def test_guaranteed_hours_are_labeled_and_fixed(self):
        result = self.overview({"wage_usd_per_hour": 14, "hours_per_week": 40, "hours_guaranteed": True})
        self.assertEqual(result["offers"][0]["hours_range"], {"min": "40.00", "expected": "40.00", "max": "40.00",
                                                              "status": "guaranteed", "basis": None})
        answer = format_position_overview(result)
        self.assertIn("40h/周", answer)
        self.assertIn("每周保证 40 小时", answer)
        self.assertIn("保证 40h/周", answer)
        self.assertNotIn("工时不保证", answer)
        with self.assertRaises(ValueError):
            self.overview({"wage_usd_per_hour": 14, "hours_per_week": 40, "hours_guaranteed": True,
                           "min_hours": 32, "max_hours": 40})

    def test_week_counts_are_rounded_for_display(self):
        answer = format_position_overview(self.overview(
            {"wage_usd_per_hour": 15.5, "hours_per_week": 36, "start_date": "2027-06-10", "end_date": "2027-09-10"}))
        self.assertIn("6/10–9/10，约 13.3 周", answer)
        self.assertNotIn("13.2857", answer)

    def test_documented_zero_wage_tax_states_use_zero(self):
        real = json.loads((ROOT / "references/default-assumptions.json").read_text(encoding="utf-8"))
        documented = {"TX", "AK", "FL", "NV", "SD", "TN", "WA", "WY", "NH"}
        self.assertEqual(set(real["zero_wage_income_tax_states"]), documented)
        self.assertEqual(set(ASSISTED_ZERO_STATE_INCOME_TAX), documented)
        self.defaults["zero_wage_income_tax_states"] = real["zero_wage_income_tax_states"]
        item = self.overview({"state": "WY", "wage_usd_per_hour": 15, "hours_per_week": 40})["offers"][0]
        self.assertEqual(item["estimated_taxes"]["state_income_tax_usd"], "0.00")

    def test_minimal_wage_and_hours_generates_complete_answer(self):
        item = self.overview({"wage_usd_per_hour": 16, "hours_per_week": 32})["offers"][0]
        self.assertEqual(item["cost_sources"]["work_weeks"], "global_estimate")
        self.assertEqual(item["cost_sources"]["rent_usd_per_week"], "global_estimate")
        self.assertGreater(float(item["estimated_taxes"]["total_usd"]), 0)
        answer = format_position_overview(self.overview({"wage_usd_per_hour": 16, "hours_per_week": 32}))
        self.assertIn("## 1. 六维分析", answer)
        self.assertIn("| 要素 | Offer 数据 | 分析 |", answer)
        self.assertIn("## 2. 回本测算", answer)
        self.assertIn("$100/周（估）", answer)
        self.assertNotIn("岗位收益对比", answer)
        self.assertEqual(answer.count("|---|---|---|"), 2)
        self.assertEqual(answer.count("?"), 0)
        self.assertEqual(len(re.findall(r"(?m)^## \d\. 后续选项$", answer)), 1)
        self.assertIn("最终预计结余", answer)

    def test_missing_fx_leaves_rmb_project_and_final_unknown(self):
        data = {"assumptions_confirmed": True, "offers": [{"wage_usd_per_hour": 16, "hours_per_week": 32, "project_cost_cny": 20000}]}
        result = calculate_position_overview(data)
        item = result["offers"][0]
        self.assertIsNone(item["fx_cny_per_usd"])
        self.assertIsNone(item["project_cost_usd"])
        self.assertIsNone(item["final_project_surplus_usd"])
        self.assertIsNone(item["can_break_even_in_period"])
        self.assertIsNotNone(item["estimated_us_net_usd"])
        self.assertIn("缺少汇率", format_position_overview(result))

    def test_user_rate_is_not_rounded_and_shared_across_offers(self):
        result = calculate_position_overview({"assumptions_confirmed": True, "fx_cny_per_usd": 6.831, "offers": [
            {"wage_usd_per_hour": 16, "hours_per_week": 32, "project_cost_cny": 20000},
            {"wage_usd_per_hour": 17, "hours_per_week": 32, "project_cost_cny": 20000}]})
        self.assertEqual([o["fx_cny_per_usd"] for o in result["offers"]], ["6.831", "6.831"])
        self.assertEqual([o["project_cost_usd"] for o in result["offers"]], ["2927.83", "2927.83"])

    def test_searched_rate_rounding_cli(self):
        for quote, expected in (("6.83", "6.9"), ("6.90", "6.9"), ("6.91", "7.0")):
            result = subprocess.run([sys.executable, str(SCRIPTS / "budget.py"), "--round-fx", quote], text=True, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), expected)

    def test_searched_rate_metadata_and_incomplete_comparison(self):
        offers = [{"wage_usd_per_hour": 16, "hours_per_week": 32, "project_cost_cny": 20000},
                  {"wage_usd_per_hour": 17, "hours_per_week": 32, "project_cost_usd": 3000}]
        missing = calculate_position_overview({"assumptions_confirmed": True, "offers": offers})
        self.assertFalse(missing["comparison_complete"])
        self.assertIsNone(missing["offers"][0]["final_project_surplus_usd"])
        self.assertIsNotNone(missing["offers"][1]["final_project_surplus_usd"])
        output = format_position_overview(calculate_position_overview({"assumptions_confirmed": True, "offers": offers, "fx_cny_per_usd": 6.9, "fx_source": "ECB", "fx_quote_date": "2026-10-30"}))
        self.assertIn("汇率 6.9：10 月 30 日 ECB，向上取一位小数。", output)
        with self.assertRaises(ValueError):
            calculate_position_overview({"assumptions_confirmed": True, "offers": offers, "fx_cny_per_usd": 6.9, "fx_quote_date": "invalid"})

    def test_user_rent_overrides_defaults(self):
        item = self.overview({"wage_usd_per_hour": 16, "hours_per_week": 32, "rent_usd_per_week": 100})["offers"][0]
        self.assertEqual(item["weekly_costs_usd"]["rent_usd_per_week"], "100.00")
        self.assertEqual(item["cost_sources"]["rent_usd_per_week"], "provided")

    def test_state_living_cost_overrides_global(self):
        item = self.overview({"wage_usd_per_hour": 16, "hours_per_week": 32, "state": "AK"})["offers"][0]
        self.assertEqual(item["weekly_costs_usd"]["rent_usd_per_week"], "125.00")
        self.assertEqual(item["weekly_costs_usd"]["food_usd_per_week"], "100.00")
        self.assertEqual(item["cost_sources"]["food_usd_per_week"], "state_estimate")

    def test_two_offers_produce_six_rows_and_four_parallel_tables(self):
        result = self.overview(
            {"label": "甲", "wage_usd_per_hour": 16, "hours_per_week": 32},
            {"label": "乙", "wage_usd_per_hour": 17, "hours_per_week": 35},
        )
        answer = format_position_overview(result)
        self.assertIn("| 要素 | 项目 | 甲 | 乙 |", answer)
        table = answer.split("## 1. 六维分析\n\n", 1)[1].split("\n\n", 1)[0]
        self.assertEqual(len(re.findall(r"(?m)^\| (?:收入|住宿|生活成本|交通|二工|落地便利) \|", table)), 6)

    def test_missing_caution_uses_dash(self):
        answer = format_position_overview(self.overview(
            {"label": "甲", "wage_usd_per_hour": 16, "hours_per_week": 32, "cautions": {"工时": "尚未保证"}},
            {"label": "乙", "wage_usd_per_hour": 17, "hours_per_week": 35},
        ))
        self.assertIn("尚未保证", answer)
        self.assertNotIn("## 3. 特殊注意事项\n\n- 工时", answer)

    def test_housing_followup_only_expands_housing(self):
        detail = format_position_detail(self.overview({"wage_usd_per_hour": 16, "hours_per_week": 32}), "housing")
        self.assertIn("住宿按", detail)
        self.assertNotIn("## 1.", detail)
        self.assertNotIn("餐饮", detail)
        self.assertNotIn("预计税费", detail)

    def test_hours_change_reuses_other_inputs(self):
        raw = {"wage_usd_per_hour": 16, "hours_per_week": 32, "rent_usd_per_week": 110, "food_usd_per_week": 60}
        before = self.overview(raw)["offers"][0]
        after = self.overview({**raw, "hours_per_week": 40})["offers"][0]
        self.assertEqual(before["weekly_costs_usd"], after["weekly_costs_usd"])
        self.assertEqual(before["cost_sources"], after["cost_sources"])
        self.assertGreater(float(after["final_project_surplus_usd"]), float(before["final_project_surplus_usd"]))

    def test_real_food_cost_overrides_estimate(self):
        before = self.overview({"wage_usd_per_hour": 16, "hours_per_week": 32})["offers"][0]
        after = self.overview({"wage_usd_per_hour": 16, "hours_per_week": 32, "food_usd_per_week": 45})["offers"][0]
        self.assertEqual(after["weekly_costs_usd"]["food_usd_per_week"], "45.00")
        self.assertEqual(after["cost_sources"]["food_usd_per_week"], "provided")
        self.assertGreater(float(after["final_project_surplus_usd"]), float(before["final_project_surplus_usd"]))

    def test_federal_tax_uses_brackets_not_a_permanent_flat_ten_percent(self):
        item = self.overview({"state": "TX", "wage_usd_per_hour": 100, "hours_per_week": 40})["offers"][0]
        self.assertEqual(item["gross_income_usd"], "52000.00")
        self.assertEqual(item["estimated_taxes"]["federal_income_tax_usd"], "6152.00")
        self.assertEqual(item["estimated_taxes"]["state_income_tax_usd"], "0.00")

    def test_city_value_precedes_state_value_when_configured(self):
        self.defaults["city_cost_overrides"]["AK|city a"] = {"rent_usd_per_week": 118}
        item = self.overview({"city": "City A", "state": "AK", "wage_usd_per_hour": 16, "hours_per_week": 32})["offers"][0]
        self.assertEqual(item["state"], "AK")
        self.assertEqual(item["weekly_costs_usd"]["rent_usd_per_week"], "118.00")
        self.assertEqual(item["cost_sources"]["rent_usd_per_week"], "city_estimate")
        self.assertEqual(item["cost_sources"]["food_usd_per_week"], "state_estimate")

    def test_user_dates_precede_offer_dates_and_weeks(self):
        item = self.overview({
            "wage_usd_per_hour": 16, "hours_per_week": 32,
            "start_date": "2026-06-01", "end_date": "2026-08-30",
            "offer_start_date": "2026-06-10", "offer_end_date": "2026-09-10", "work_weeks": 13,
        })["offers"][0]
        self.assertEqual(item["cost_sources"]["work_weeks"], "user_dates")
        self.assertEqual(item["work_weeks"], "13.00")

    def test_exact_fallback_arithmetic_uses_test_fixture(self):
        item = self.overview({"wage_usd_per_hour": 16, "hours_per_week": 20})["offers"][0]
        self.assertEqual(item["gross_income_usd"], "4160.00")
        self.assertEqual(item["estimated_taxes"]["federal_income_tax_usd"], "416.00")
        self.assertEqual(item["estimated_taxes"]["state_income_tax_usd"], "208.00")
        self.assertEqual(item["estimated_us_net_usd"], "1391.00")
        self.assertEqual(item["final_project_surplus_usd"], "91.00")
        self.assertEqual(item["break_even_work_weeks"], "12.20")
