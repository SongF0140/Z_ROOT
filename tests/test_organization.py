from __future__ import annotations

import copy
import re
import unittest

from Z_MANAGER.core import desk
from Z_MANAGER.core.organization import build_organization, build_workflows

_EXPECTED_TOP_KEYS = {"version", "goal", "domains", "roles"}
_EXPECTED_ROLE_KEYS = {"id", "title", "mission", "domain", "skills", "tools"}
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_ASCII_LETTER_RE = re.compile(r"[A-Za-z]")


class TestBuildOrganization(unittest.TestCase):
    def _assert_valid_organization_shape(self, org: dict) -> None:
        self.assertEqual(set(org.keys()), _EXPECTED_TOP_KEYS)
        self.assertIs(type(org["version"]), int)
        self.assertEqual(org["version"], 1)
        self.assertEqual(desk.line(org["goal"]), org["goal"])
        self.assertIsInstance(org["domains"], dict)
        self.assertGreaterEqual(len(org["domains"]), 1)
        for key, name in org["domains"].items():
            self.assertEqual(desk.slug(key), key)
            self.assertEqual(desk.line(name), name)

        self.assertIsInstance(org["roles"], list)
        seen_ids: set[str] = set()
        for role in org["roles"]:
            self.assertEqual(set(role.keys()), _EXPECTED_ROLE_KEYS)
            role_id = role["id"]
            self.assertEqual(desk.slug(role_id), role_id)
            self.assertNotIn(role_id, seen_ids)
            seen_ids.add(role_id)

            self.assertEqual(desk.line(role["title"]), role["title"])
            self.assertEqual(desk.line(role["mission"]), role["mission"])
            self.assertTrue(
                role["domain"] == "general" or role["domain"] in org["domains"]
            )

            for list_field in ("skills", "tools"):
                items = role[list_field]
                self.assertIsInstance(items, list)
                self.assertEqual(len(items), len(set(items)))
                for item in items:
                    self.assertEqual(desk.line(item), item)

    def test_new_industry_domains_and_custom_roles(self) -> None:
        profile = {
            "goal": "建成季节性精品烘焙工坊并稳定交付社区订单",
            "domains": {
                "sourcing": "原料采购",
                "baking": "配方烘焙",
                "store-ops": "门店运营",
            },
            "roles": [
                {
                    "id": "food-safety",
                    "title": "食安专员",
                    "mission": "制定原料留样与操作卫生巡检计划并记录异常。",
                    "domain": "baking",
                    "skills": ["卫生巡检", "台账记录", "卫生巡检", " 台账记录 "],
                    "tools": ["检查表", "温湿度记录", "检查表"],
                },
                {
                    "id": "customer-liaison",
                    "title": "客户联络人",
                    "mission": "收集社区客户反馈并同步至协调人安排调整。",
                    "domain": "general",
                },
            ],
        }

        org = build_organization(profile)
        self._assert_valid_organization_shape(org)

        self.assertEqual(
            list(org["domains"].keys()), ["baking", "sourcing", "store-ops"]
        )
        by_id = {role["id"]: role for role in org["roles"]}
        self.assertEqual(
            set(by_id.keys()),
            {
                "lead",
                "review",
                "baking",
                "sourcing",
                "store-ops",
                "food-safety",
                "customer-liaison",
            },
        )
        self.assertEqual(by_id["baking"]["domain"], "baking")
        self.assertEqual(by_id["sourcing"]["domain"], "sourcing")
        self.assertEqual(by_id["store-ops"]["domain"], "store-ops")
        self.assertEqual(by_id["food-safety"]["skills"], ["卫生巡检", "台账记录"])
        self.assertEqual(by_id["food-safety"]["tools"], ["检查表", "温湿度记录"])
        self.assertEqual(by_id["customer-liaison"]["domain"], "general")
        self.assertEqual(by_id["customer-liaison"]["skills"], [])
        self.assertEqual(by_id["customer-liaison"]["tools"], [])

    def test_multilingual_domain_names_accepted(self) -> None:
        profile = {
            "goal": "筹备跨国现代艺术巡展",
            "domains": {
                "curation": "Curation",
                "lighting": "照明デザイン",
            },
        }
        org = build_organization(profile)
        self._assert_valid_organization_shape(org)
        self.assertEqual(
            org["domains"], {"curation": "Curation", "lighting": "照明デザイン"}
        )
        by_id = {role["id"]: role for role in org["roles"]}
        self.assertIn("curation", by_id)
        self.assertIn("lighting", by_id)

    def test_only_general_domain_creates_single_general_executor(self) -> None:
        profile = {
            "goal": "梳理家庭年度财务与保障清单",
            "domains": {"general": "综合事务"},
        }
        org = build_organization(profile)
        self._assert_valid_organization_shape(org)

        self.assertEqual(len(org["roles"]), 3)
        by_id = {role["id"]: role for role in org["roles"]}
        self.assertEqual(set(by_id.keys()), {"lead", "review", "general"})
        self.assertEqual(by_id["general"]["domain"], "general")
        self.assertIn("综合事务", by_id["general"]["title"])

    def test_general_with_non_general_domains_skips_extra_general_executor(
        self,
    ) -> None:
        profile = {
            "goal": "推进有机蔬菜大棚秋季轮作",
            "domains": {
                "general": "日常综合",
                "planting": "农艺种植",
            },
            "roles": [
                {
                    "id": "general",
                    "title": "机动支援",
                    "mission": "在农忙节点协助物资搬运与后勤补位。",
                    "domain": "general",
                }
            ],
        }
        org = build_organization(profile)
        self._assert_valid_organization_shape(org)

        by_id = {role["id"]: role for role in org["roles"]}
        self.assertEqual(set(by_id.keys()), {"lead", "review", "planting", "general"})
        self.assertEqual(by_id["general"]["title"], "机动支援")

    def test_default_responsibilities_are_pure_chinese_and_actionable(self) -> None:
        profile = {
            "goal": "策划并执行社区非遗手作市集",
            "domains": {
                "crafts": "匠人邀约",
                "venue": "场地布置",
            },
        }
        org = build_organization(profile)
        self._assert_valid_organization_shape(org)

        by_id = {role["id"]: role for role in org["roles"]}
        self.assertEqual(by_id["lead"]["domain"], "general")
        self.assertEqual(by_id["review"]["domain"], "general")
        self.assertIn("拆解", by_id["lead"]["mission"])
        self.assertIn("独立", by_id["review"]["mission"])
        self.assertIn("匠人邀约", by_id["crafts"]["mission"])
        self.assertIn("场地布置", by_id["venue"]["mission"])

        for role in org["roles"]:
            self.assertTrue(_CJK_RE.search(role["title"]))
            self.assertTrue(_CJK_RE.search(role["mission"]))
            self.assertIsNone(_ASCII_LETTER_RE.search(role["title"]))
            self.assertIsNone(_ASCII_LETTER_RE.search(role["mission"]))
            # No client capabilities have been explicitly requested.
            self.assertEqual(role["skills"], [])
            self.assertEqual(role["tools"], [])

    def test_ambiguous_domain_slugs_lead_and_review(self) -> None:
        profile = {
            "goal": "提升图书出版与读者口碑转化效率",
            "domains": {
                "lead": "线索培育",
                "review": "书评传播",
                "lead-exec": "线索转单",
                "review-exec": "书评复盘",
            },
        }
        org = build_organization(profile)
        self._assert_valid_organization_shape(org)

        self.assertEqual(len(org["roles"]), 6)
        by_id = {role["id"]: role for role in org["roles"]}
        self.assertEqual(by_id["lead"]["domain"], "general")
        self.assertEqual(by_id["review"]["domain"], "general")
        self.assertEqual(by_id["lead-exec"]["domain"], "lead-exec")
        self.assertEqual(by_id["review-exec"]["domain"], "review-exec")

        lead_domain_execs = [r for r in org["roles"] if r["domain"] == "lead"]
        review_domain_execs = [r for r in org["roles"] if r["domain"] == "review"]
        self.assertEqual(len(lead_domain_execs), 1)
        self.assertEqual(len(review_domain_execs), 1)
        self.assertNotIn(
            lead_domain_execs[0]["id"], {"lead", "review", "lead-exec", "review-exec"}
        )
        self.assertNotIn(
            review_domain_execs[0]["id"], {"lead", "review", "lead-exec", "review-exec"}
        )

    def test_custom_role_cannot_override_default_or_duplicate_ids(self) -> None:
        base_domains = {"lead": "销售线索", "ops": "现场运营"}
        baseline = build_organization(
            {"goal": "完成季度展会筹备", "domains": base_domains}
        )
        lead_exec_id = next(r["id"] for r in baseline["roles"] if r["domain"] == "lead")

        for forbidden_id in ("lead", "review", "ops", lead_exec_id):
            with self.subTest(forbidden_id=forbidden_id), self.assertRaises(ValueError):
                build_organization(
                    {
                        "goal": "完成季度展会筹备",
                        "domains": base_domains,
                        "roles": [
                            {
                                "id": forbidden_id,
                                "title": "自定义角色",
                                "mission": "承担补充协作职责。",
                                "domain": "ops",
                            }
                        ],
                    }
                )

        with self.assertRaises(ValueError):
            build_organization(
                {
                    "goal": "处理综合日常事务",
                    "domains": {"general": "综合事务"},
                    "roles": [
                        {
                            "id": "general",
                            "title": "覆盖通用执行",
                            "mission": "试图覆盖默认通用执行者。",
                            "domain": "general",
                        }
                    ],
                }
            )

        with self.assertRaises(ValueError):
            build_organization(
                {
                    "goal": "完成季度展会筹备",
                    "domains": {"ops": "现场运营"},
                    "roles": [
                        {
                            "id": "helper",
                            "title": "协助一",
                            "mission": "负责物料清单核对。",
                            "domain": "ops",
                        },
                        {
                            "id": "helper",
                            "title": "协助二",
                            "mission": "负责嘉宾签到引导。",
                            "domain": "ops",
                        },
                    ],
                }
            )

    def test_invalid_inputs_raise_value_error(self) -> None:
        valid_goal = "完成新课程研发与试讲"
        valid_domains = {"curriculum": "课程设计"}

        invalid_profiles: list[tuple[str, object]] = [
            ("non_dict_profile_none", None),
            ("non_dict_profile_list", []),
            ("non_dict_profile_str", "goal"),
            ("missing_goal", {"domains": valid_domains}),
            ("missing_domains", {"goal": valid_goal}),
            (
                "unknown_top_key",
                {"goal": valid_goal, "domains": valid_domains, "version": 1},
            ),
            (
                "non_str_top_key",
                {"goal": valid_goal, "domains": valid_domains, 1: "bad"},
            ),
            ("goal_empty", {"goal": "", "domains": valid_domains}),
            ("goal_blank", {"goal": "   ", "domains": valid_domains}),
            ("goal_newline", {"goal": "第一行\n第二行", "domains": valid_domains}),
            ("goal_cr", {"goal": "第一行\r第二行", "domains": valid_domains}),
            ("goal_trailing_newline", {"goal": "单行目标\n", "domains": valid_domains}),
            ("goal_control_char", {"goal": "包含\x00控制符", "domains": valid_domains}),
            ("goal_int", {"goal": 123, "domains": valid_domains}),
            ("goal_bool", {"goal": True, "domains": valid_domains}),
            ("domains_empty", {"goal": valid_goal, "domains": {}}),
            ("domains_list", {"goal": valid_goal, "domains": ["curriculum"]}),
            ("domains_none", {"goal": valid_goal, "domains": None}),
            ("domain_key_int", {"goal": valid_goal, "domains": {1: "课程"}}),
            ("domain_key_upper", {"goal": valid_goal, "domains": {"Course": "课程"}}),
            (
                "domain_key_underscore",
                {"goal": valid_goal, "domains": {"course_a": "课程"}},
            ),
            (
                "domain_key_digit_start",
                {"goal": valid_goal, "domains": {"1course": "课程"}},
            ),
            (
                "domain_key_reserved_con",
                {"goal": valid_goal, "domains": {"con": "课程"}},
            ),
            (
                "domain_key_reserved_nul",
                {"goal": valid_goal, "domains": {"nul": "课程"}},
            ),
            (
                "domain_key_too_long",
                {"goal": valid_goal, "domains": {"a" * 49: "课程"}},
            ),
            ("domain_val_empty", {"goal": valid_goal, "domains": {"curriculum": ""}}),
            (
                "domain_val_blank",
                {"goal": valid_goal, "domains": {"curriculum": "   "}},
            ),
            (
                "domain_val_newline",
                {"goal": valid_goal, "domains": {"curriculum": "课程\n设计"}},
            ),
            ("domain_val_int", {"goal": valid_goal, "domains": {"curriculum": 42}}),
            (
                "roles_none",
                {"goal": valid_goal, "domains": valid_domains, "roles": None},
            ),
            ("roles_dict", {"goal": valid_goal, "domains": valid_domains, "roles": {}}),
            (
                "roles_tuple",
                {"goal": valid_goal, "domains": valid_domains, "roles": ()},
            ),
            (
                "roles_str",
                {"goal": valid_goal, "domains": valid_domains, "roles": "role"},
            ),
            (
                "role_item_not_dict",
                {"goal": valid_goal, "domains": valid_domains, "roles": ["x"]},
            ),
            (
                "role_missing_mission",
                {
                    "goal": valid_goal,
                    "domains": valid_domains,
                    "roles": [{"id": "tutor", "title": "助教", "domain": "curriculum"}],
                },
            ),
            (
                "role_unknown_field",
                {
                    "goal": valid_goal,
                    "domains": valid_domains,
                    "roles": [
                        {
                            "id": "tutor",
                            "title": "助教",
                            "mission": "辅助试讲记录。",
                            "domain": "curriculum",
                            "permissions": ["all"],
                        }
                    ],
                },
            ),
            (
                "role_invalid_id_slug",
                {
                    "goal": valid_goal,
                    "domains": valid_domains,
                    "roles": [
                        {
                            "id": "Bad_Id",
                            "title": "助教",
                            "mission": "辅助试讲记录。",
                            "domain": "curriculum",
                        }
                    ],
                },
            ),
            (
                "role_reserved_id",
                {
                    "goal": valid_goal,
                    "domains": valid_domains,
                    "roles": [
                        {
                            "id": "aux",
                            "title": "助教",
                            "mission": "辅助试讲记录。",
                            "domain": "curriculum",
                        }
                    ],
                },
            ),
            (
                "role_undeclared_domain",
                {
                    "goal": valid_goal,
                    "domains": valid_domains,
                    "roles": [
                        {
                            "id": "tutor",
                            "title": "助教",
                            "mission": "辅助试讲记录。",
                            "domain": "marketing",
                        }
                    ],
                },
            ),
            (
                "role_title_newline",
                {
                    "goal": valid_goal,
                    "domains": valid_domains,
                    "roles": [
                        {
                            "id": "tutor",
                            "title": "助教\n专员",
                            "mission": "辅助试讲记录。",
                            "domain": "curriculum",
                        }
                    ],
                },
            ),
            (
                "role_mission_non_str",
                {
                    "goal": valid_goal,
                    "domains": valid_domains,
                    "roles": [
                        {
                            "id": "tutor",
                            "title": "助教",
                            "mission": None,
                            "domain": "curriculum",
                        }
                    ],
                },
            ),
            (
                "role_skills_none",
                {
                    "goal": valid_goal,
                    "domains": valid_domains,
                    "roles": [
                        {
                            "id": "tutor",
                            "title": "助教",
                            "mission": "辅助试讲记录。",
                            "domain": "curriculum",
                            "skills": None,
                        }
                    ],
                },
            ),
            (
                "role_skills_str",
                {
                    "goal": valid_goal,
                    "domains": valid_domains,
                    "roles": [
                        {
                            "id": "tutor",
                            "title": "助教",
                            "mission": "辅助试讲记录。",
                            "domain": "curriculum",
                            "skills": "课堂记录",
                        }
                    ],
                },
            ),
            (
                "role_skills_non_str_item",
                {
                    "goal": valid_goal,
                    "domains": valid_domains,
                    "roles": [
                        {
                            "id": "tutor",
                            "title": "助教",
                            "mission": "辅助试讲记录。",
                            "domain": "curriculum",
                            "skills": ["课堂记录", 100],
                        }
                    ],
                },
            ),
            (
                "role_tools_newline_item",
                {
                    "goal": valid_goal,
                    "domains": valid_domains,
                    "roles": [
                        {
                            "id": "tutor",
                            "title": "助教",
                            "mission": "辅助试讲记录。",
                            "domain": "curriculum",
                            "tools": ["评估\n表格"],
                        }
                    ],
                },
            ),
            (
                "role_tools_tuple",
                {
                    "goal": valid_goal,
                    "domains": valid_domains,
                    "roles": [
                        {
                            "id": "tutor",
                            "title": "助教",
                            "mission": "辅助试讲记录。",
                            "domain": "curriculum",
                            "tools": ("记录表",),
                        }
                    ],
                },
            ),
        ]

        for name, bad_profile in invalid_profiles:
            with self.subTest(case=name), self.assertRaises(ValueError):
                build_organization(bad_profile)  # type: ignore[arg-type]

    def test_idempotent_order_independent_and_no_input_mutation(self) -> None:
        profile_a = {
            "goal": "  打造区域冷链配送与溯源体系  ",
            "domains": {
                "review": "口碑抽检",
                "lead-exec": "重点客户对接",
                "cold-chain": "冷链运输",
                "lead": "渠道线索",
            },
            "roles": [
                {
                    "id": "dispatcher",
                    "title": "调度专员",
                    "mission": "根据每日温控仓位动态排班发车。",
                    "domain": "cold-chain",
                    "skills": ["路线规划", "异常处理", "路线规划"],
                    "tools": ["调度表"],
                }
            ],
        }
        profile_b = {
            "goal": "打造区域冷链配送与溯源体系",
            "domains": {
                "cold-chain": "冷链运输",
                "lead": "渠道线索",
                "review": "口碑抽检",
                "lead-exec": "重点客户对接",
            },
            "roles": copy.deepcopy(profile_a["roles"]),
        }

        snapshot_a = copy.deepcopy(profile_a)
        first = build_organization(profile_a)
        second = build_organization(profile_a)
        reordered = build_organization(profile_b)

        self.assertEqual(profile_a, snapshot_a)
        self.assertEqual(first, second)
        self.assertEqual(first, reordered)
        self.assertEqual(
            list(first["domains"].keys()), list(reordered["domains"].keys())
        )
        self.assertEqual(
            [role["id"] for role in first["roles"]],
            [role["id"] for role in reordered["roles"]],
        )

        first["domains"]["cold-chain"] = "已篡改"
        first["roles"][0]["skills"].append("额外项")
        first["roles"][-1]["tools"].append("额外工具")
        self.assertEqual(profile_a, snapshot_a)
        self.assertEqual(build_organization(profile_a), second)


class TestBuildWorkflows(unittest.TestCase):
    def test_invalid_workflow_objects_identify_the_field(self) -> None:
        domains = {"field": "社区观察"}
        cases = (
            ([], domains, "workflows 必须为字典"),
            ({}, None, "domains 必须为字典"),
            ({"field": []}, domains, "workflows[field] 必须为字典"),
        )
        for workflows, declared, message in cases:
            with self.subTest(message=message):
                with self.assertRaises(ValueError) as error:
                    build_workflows(workflows, declared)
                self.assertEqual(str(error.exception), message)

    def test_invalid_stage_list_keeps_its_type_error(self) -> None:
        workflows = {"field": {"summary": "现场记录", "stages": "采集"}}
        with self.assertRaises(TypeError) as error:
            build_workflows(workflows, {"field": "社区观察"})
        self.assertEqual(str(error.exception), "workflows[field].stages 必须为列表")


if __name__ == "__main__":
    unittest.main()
