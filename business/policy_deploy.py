#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Desc: 策略下发公共模块 - 注册表/替换/聚合/四阶段下发确认
# 当前仅实现 active log 用到的两类策略，其余类型迁移时补充（spec 10.1）

from device.dpi_constants import action2policyfile, fz_block_rulefile
from utils.marex_helper import get_action_from_marex

# 策略类型注册表：key=用例"策略类型"列取值
# rule_file: 规则文件路径（callable 或 str，见 get_policy_spec）
# action_kind: "parse"=从规则解析真实action，"virtual"=虚拟action仅流程路由
# subst: 替换方式，"marex-full" / "fz_block_fields"
# stat: 统计方式，"get_policy_total" / "adms_allrule_num"
# md5check: 下发时是否校验 md5
POLICY_TYPE_REGISTRY = {
    "监测": {
        "rule_file": lambda: action2policyfile["eu_plc"],
        "action_kind": "parse",
        "subst": "marex-full",
        "stat": "get_policy_total",
        "md5check": False,
    },
    "反诈封堵(域名)": {
        "rule_file": lambda: fz_block_rulefile,
        "action_kind": "virtual",
        "action": "VIRTUAL_FZ_BLOCK_DOMAIN",
        "subst": "fz_block_fields",
        "stat": "adms_allrule_num",
        "md5check": True,
    },
}


def get_policy_spec(policy_type: str) -> dict:
    """返回注册表条目的浅拷贝，rule_file 已解析为字符串路径。"""
    entry = dict(POLICY_TYPE_REGISTRY[policy_type])
    entry["rule_file"] = entry["rule_file"]() if callable(entry["rule_file"]) else entry["rule_file"]
    return entry
