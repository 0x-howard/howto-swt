#!/usr/bin/env python3
"""October 2026 student-facing output and dispatch regression checks."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from budget import calculate_position_overview, format_position_overview


def with_confirm(payload):
    return {**payload, "assumptions_confirmed": True}


def offer(name, wage=17):
    return {"id": name, "label": name, "state": "TX", "wage_usd_per_hour": wage,
            "expected_hours": 40, "work_weeks": 13, "rent_usd_per_week": 140,
            "food_usd_per_week": 80, "transport_usd_per_week": 0,
            "other_weekly_usd": 15, "project_cost_usd": 3300,
            "tax": {"federal_income_tax_percent": 10, "state_income_tax_percent": 0, "fica_percent": 0}}


def full_details():
    return {
        "tips": True,
        "meals": "none",
        "housing_deposit_usd": 0,
        "employer_transport": "none",
        "second_job_allowed": False,
        "ssn_required_before_work": False,
    }


class StudentOutputContractTests(unittest.TestCase):
    def test_single_offer_six_dim_two_finance_no_roi(self):
        text = format_position_overview(calculate_position_overview(with_confirm({"offers": [offer('A')]})))
        self.assertTrue(text.startswith('**项目费 $3,300，按 $17/h'))
        self.assertIn('预计可以回本。**', text.splitlines()[0])
        self.assertIn('## 1. 六维分析', text)
        self.assertIn('| 要素 | Offer 数据 | 分析 |', text)
        self.assertIn('## 2. 回本测算', text)
        self.assertIn('| 项目 | 每周 | 13 周合计 |', text)
        self.assertIn('回本进度：', text)
        self.assertNotIn('岗位收益对比', text)
        self.assertIn('### 小镇与雇主核查', text)
        self.assertIn('| 雇主核查 | 暂无已核实资料 |', text)
        self.assertIn('## 3. 特殊注意事项', text)
        self.assertIn('## 4. 后续选项', text)
        self.assertTrue(text.endswith('回复字母或直接提问。'))
        for forbidden in ('口径：', '核验口径', '税费规划预留', '要注意', '问我就展开', '关键因素'):
            self.assertNotIn(forbidden, text)

    def test_town_research_is_kept_in_one_table_per_comparison(self):
        first, second = offer("Hotel A"), offer("Hotel B")
        first["town_research"] = {"profile": "夏季音乐节", "employer_reviews": "4.1 分（顾客评价）"}
        first["details"] = {**full_details(), "amenities": ["超市", "洗衣房"]}
        first["cautions"] = {"抵达路线": "提前预约机场接送", "培训安排": "首周培训"}
        second["town_research"] = {"employer_reviews": "4.2 分（顾客评价）"}
        text = format_position_overview(calculate_position_overview(with_confirm({
            "offers": [first, second], "missing_confirmed": True,
        })))
        before, research_onward = text.split("### 小镇与雇主核查")
        table, payback_onward = research_onward.split("## 2. 回本测算")
        _, cautions = payback_onward.split("## 3. 特殊注意事项")
        self.assertIn("## 1. 六维分析", before)
        self.assertIn("| 项目 | Hotel A | Hotel B |", table)
        self.assertIn("| 小镇画像 | 夏季音乐节 | 暂无已核实资料 |", table)
        self.assertIn("| 雇主核查 | 4.1 分（顾客评价） | 4.2 分（顾客评价） |", table)
        for detail in ("超市、洗衣房", "提前预约机场接送"):
            self.assertIn(detail, table)
            self.assertNotIn(detail, cautions)
        self.assertIn("首周培训", cautions)

    def test_state_id_office_appears_with_ssn_in_offer_reports(self):
        first, second = offer("Hotel A"), offer("Hotel B")
        office = "Concord DMV，23 Hazen Drive，[官网预约](https://www.dmv.nh.gov/appointments-and-services)"
        first["details"] = {**full_details(), "ssn_office": "Concord, NH", "state_id_office": office}
        second["details"] = full_details()
        for offers in ([first], [first, second]):
            with self.subTest(offer_count=len(offers)):
                text = format_position_overview(calculate_position_overview(with_confirm({
                    "offers": offers, "missing_confirmed": True,
                })))
                dimensions, _ = text.split("### 小镇与雇主核查")
                self.assertIn("Concord, NH", dimensions)
                self.assertIn("办州 ID", dimensions)
                self.assertIn(office, dimensions)
                self.assertEqual(text.count(office), 1)

    def test_stated_priority_leads_and_verification_action_stays_in_the_table(self):
        item = offer("Hotel A")
        focus = "你没有车，这份岗位是否合适取决于晚班后的返程安排"
        action = "下一步：问雇主晚班几点结束，有没有回宿舍的接送"
        item["town_research"] = {"amenities": f"从宿舍骑车到岗约 40 分钟。{action}。"}
        text = format_position_overview(calculate_position_overview(with_confirm({
            "core_goal": "convenience", "decision_focus": focus, "offers": [item],
        })))
        self.assertTrue(text.startswith(f"**{focus}，项目费 $3,300"))
        self.assertIn("预计可以回本", text.splitlines()[0])
        self.assertIn(f"| 生活便利 | 从宿舍骑车到岗约 40 分钟。{action}。 |", text)
        self.assertEqual(text.count(action), 1)

    def test_two_offers_show_roi(self):
        text = format_position_overview(calculate_position_overview(with_confirm({"offers": [offer('A'), offer('B', 18)]})))
        self.assertIn('岗位收益对比', text)
        self.assertIn('| 要素 | 项目 | A | B |', text)
        self.assertIn('| 项目 | A | B |', text)
        self.assertIn('| **最终预计结余** |', text)
        self.assertIn('| 回本进度 |', text)

    def test_four_offers_ask_core_goal_first(self):
        offers = [offer(str(i), 15 + i) for i in range(4)]
        text = format_position_overview(calculate_position_overview({"offers": offers}))
        self.assertIn('你的赴美核心诉求是什么', text)
        self.assertNotIn('六维分析', text)

    def test_min_hours_line(self):
        item = offer('A')
        item.update(min_hours=30, max_hours=40, expected_hours=35)
        text = format_position_overview(calculate_position_overview(with_confirm({"offers": [item]})))
        self.assertIn('按最低每周 30 小时计算，最终预计结余约', text)
        two = format_position_overview(calculate_position_overview(with_confirm({"offers": [item, offer('B')]})))
        self.assertIn('| 最低工时结余 |', two)
        self.assertIn('（30h/周） | — |', two)

    def test_new_detail_fields_are_validated(self):
        item = offer('A')
        item["details"] = {"amenities": ["超市", ""]}
        with self.assertRaises(ValueError):
            calculate_position_overview(with_confirm({"offers": [item]}))

    def test_full_checklist_skips_popup(self):
        item = offer("A")
        item["details"] = full_details()
        text = format_position_overview(calculate_position_overview({
            "offers": [item], "missing_confirmed": True,
        }))
        self.assertIn("六维分析", text)
        self.assertNotIn("确认住宿周租", text)
        self.assertNotIn("确认项目费", text)

    def test_single_command_preserves_confirmation_and_rejects_multiple_offers(self):
        item = offer("Block Island – Prep Cook")
        del item["project_cost_usd"]
        item["details"] = full_details()
        budget = ROOT / "skills/swt-position/scripts/budget.py"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "offer.json"
            path.write_text(json.dumps({"offers": [item]}), encoding="utf-8")
            run = subprocess.run(
                [sys.executable, str(budget), "--single", "--json", str(path)], capture_output=True, text=True,
                check=True,
            )
            self.assertEqual(json.loads(run.stdout)["stage"], "confirm_assumptions")
            path.write_text(json.dumps(with_confirm({"offers": [item], "agency": "西米"})), encoding="utf-8")
            run = subprocess.run(
                [sys.executable, str(budget), "--single", "--json", str(path)], capture_output=True, text=True,
                check=True,
            )
            blocked = json.loads(run.stdout)
            self.assertEqual(blocked["stage"], "confirm_assumptions")
            self.assertEqual([q["id"] for q in blocked["interaction"]["questions"]], ["project_fee"])
            path.write_text(json.dumps(with_confirm({"offers": [item], "project_cost_cny": 18000})), encoding="utf-8")
            run = subprocess.run(
                [sys.executable, str(budget), "--json", str(path)], capture_output=True, text=True, check=True,
            )
            self.assertEqual(json.loads(run.stdout)["stage"], "research_needed")
            path.write_text(json.dumps({"offers": [item, offer("另一个岗位")]}), encoding="utf-8")
            run = subprocess.run(
                [sys.executable, str(budget), "--single", str(path)], capture_output=True, text=True,
            )
            self.assertEqual(run.returncode, 2)
            self.assertIn("exactly one offer", run.stderr)
            self.assertEqual(run.stdout, "")

    def test_partial_project_cost_prompts_only_for_missing_offer(self):
        first, second = offer("A"), offer("B")
        del second["project_cost_usd"]
        data = {"offers": [first, second], "missing_confirmed": True, "agency": "西米"}
        result = calculate_position_overview(data)
        question, = result["interaction"]["questions"]
        self.assertEqual(question["id"], "project_fee")
        self.assertEqual(question["offer_indexes"], [1])

    def test_complete_report_requires_all_five_research_items(self):
        item = offer("A")
        item["details"] = {**full_details(), "state_id_office": "DMV，23 Hazen Drive"}
        item["town_research"] = {"profile": "夏季音乐节", "amenities": "镇中心可步行买菜"}
        data = with_confirm({"offers": [item]})
        pending = calculate_position_overview(data, require_report_inputs=True)
        self.assertEqual(pending["stage"], "research_needed")
        self.assertEqual(pending["missing_research"][0]["fields"], ["employer_reviews", "ssn_office"])
        self.assertNotIn("回本测算", format_position_overview(pending))

        item["research_unverified"] = {"employer_reviews": "地址无法匹配唯一门店", "ssn_office": "缺少可定位的城镇"}
        text = format_position_overview(calculate_position_overview(data, require_report_inputs=True))
        first_section, _ = text.split("## 2. 回本测算", 1)
        self.assertIn("| 小镇画像 | 夏季音乐节 |", first_section)
        self.assertIn("| 生活便利 | 镇中心可步行买菜 |", first_section)
        self.assertIn("| 雇主核查 | 未核实（地址无法匹配唯一门店） |", first_section)
        self.assertIn("办 SSN（SSA）：未核实（缺少可定位的城镇）", first_section)
        self.assertIn("办州 ID：DMV，23 Hazen Drive", first_section)
        self.assertNotIn("## 3. 小镇", text)

    def test_confirmed_project_cost_estimate_is_still_labeled(self):
        item = offer("A")
        del item["project_cost_usd"]
        result = calculate_position_overview(with_confirm({
            "offers": [item], "project_cost_cny": 20500, "project_cost_estimated": True, "fx_cny_per_usd": 7,
        }))
        text = format_position_overview(result)
        self.assertIn("假设项目费 ¥20,500", text.splitlines()[0])
        self.assertIn("项目费（¥20,500，估）", text)

    def test_missing_wage_blocks_before_project_fee_confirmation(self):
        item = offer("A")
        del item["wage_usd_per_hour"]
        del item["project_cost_usd"]
        result = calculate_position_overview({"offers": [item]})
        self.assertEqual(result["stage"], "ask_missing")
        self.assertEqual(result["missing_fields"][0]["fields"], ["时薪（Hourly wage）"])

    def test_each_missing_field_is_its_own_question(self):
        item = offer("A")
        del item["rent_usd_per_week"]
        # project fee on offer; soft details missing → many separate questions
        result = calculate_position_overview({"offers": [item]})
        self.assertEqual(result["stage"], "confirm_assumptions")
        ids = [q["id"] for q in result["assumption_form"]["questions"]]
        self.assertIn("rent_usd_per_week", ids)
        self.assertIn("tips", ids)
        self.assertIn("meals", ids)
        self.assertTrue(result["interaction"]["separate_questions"])
        self.assertEqual(len(result["interaction"]["questions"]), len(ids))
        text = format_position_overview(result)
        self.assertIn("问题 1", text)
        self.assertNotIn("已从材料读到", text)
        self.assertNotIn("六维分析", text)

    def test_missing_confirmed_skips_soft_but_asks_rent_or_fee(self):
        item = offer("A")
        del item["rent_usd_per_week"]
        del item["project_cost_usd"]
        result = calculate_position_overview({"offers": [item], "missing_confirmed": True})
        self.assertEqual(result["stage"], "confirm_assumptions")
        ids = [q["id"] for q in result["assumption_form"]["questions"]]
        # project fee missing → ask agency first (not raw default fee)
        self.assertEqual(ids, ["agency", "rent_usd_per_week"])
        text = format_position_overview(result)
        self.assertIn("确认住宿周租", text)
        self.assertIn("报名机构", text)
        self.assertNotIn("确认小费", text)

    def test_agency_then_actual_fee_then_optional_estimate(self):
        item = offer("A")
        item["details"] = full_details()
        del item["project_cost_usd"]
        first = calculate_position_overview({"offers": [item], "missing_confirmed": True})
        self.assertEqual([q["id"] for q in first["assumption_form"]["questions"]], ["agency"])
        second = calculate_position_overview({
            "offers": [item], "missing_confirmed": True, "agency": "西米",
        })
        q = second["assumption_form"]["questions"][0]
        self.assertEqual(q["id"], "project_fee")
        self.assertNotIn("proposed", q)
        self.assertIn("实际花了多少", q["title"])
        fee_unknown = calculate_position_overview({
            "offers": [item], "missing_confirmed": True, "agency": "西米", "project_cost_unknown": True,
        })
        estimate = fee_unknown["interaction"]["questions"][0]
        self.assertEqual(estimate["id"], "project_fee_estimate")
        self.assertEqual(estimate["proposed"], 20500)
        self.assertIn("西米", estimate["prompt"])
        final = format_position_overview(calculate_position_overview({
            "offers": [item], "missing_confirmed": True, "agency": "西米",
            "project_cost_cny": 18000, "fx_cny_per_usd": 7,
        }))
        self.assertTrue(final.startswith("**项目费 ¥18,000"))
        self.assertNotIn("20,500", final)

    def test_hours_missing_becomes_its_own_question(self):
        item = offer("B")
        del item["expected_hours"]
        item["details"] = full_details()
        result = calculate_position_overview({"offers": [item], "missing_confirmed": True})
        self.assertEqual(result["stage"], "confirm_assumptions")
        ids = [q["id"] for q in result["assumption_form"]["questions"]]
        self.assertEqual(ids, ["hours_per_week"])
        done = format_position_overview(calculate_position_overview(with_confirm({
            "offers": [item], "missing_confirmed": True,
        })))
        self.assertIn("六维分析", done)

    def test_direct_skill_contract(self):
        router = (ROOT / 'skills/swt/SKILL.md').read_text(encoding='utf-8')
        handoff = (ROOT / 'shared/handoff-contract.md').read_text(encoding='utf-8')
        self.assertIn('直接交给对应 Skill 执行', router)
        self.assertIn('fallback only', handoff)
        stage = (ROOT / 'shared/stage-model.md').read_text(encoding='utf-8')
        self.assertIn('归国收尾', stage)
        self.assertIn('学员可见的八个阶段', stage)


if __name__ == '__main__':
    unittest.main()
