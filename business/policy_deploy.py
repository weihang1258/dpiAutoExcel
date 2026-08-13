#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Desc: 策略下发公共模块 - 注册表/替换/聚合/四阶段下发确认
# 当前仅实现 active log 用到的两类策略，其余类型迁移时补充（spec 10.1）

import re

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


def substitute_policy(policy: str, policy_id: str, subst: str, ctx: dict) -> str:
    """按替换方式替换策略字符串中的占位符，返回替换后的字符串（未编码）。

    Args:
        policy: 策略字符串（未编码）
        policy_id: 用例"策略ID"列取值
        subst: "marex-full" / "fz_block_fields"
        ctx: {"houseid_inner": str, "hid": str, "sip": str, "dip": str,
              "host": str, "url": str}，按需使用
    """
    if subst == "marex-full":
        # 与 log_key.py:632-634 逐字一致
        policy = re.sub(r"hid=\d+,", f"hid={ctx['houseid_inner']},", policy)
        policy = re.sub(r"^\d+\s", f"{'1' + policy_id[-6:]} ", policy)
        policy = re.sub(r"(?<=cid=)\d+,|(?<=prex=)\d+|(?<=vpnId=)\d+,", f"{policy_id},", policy)
        return policy

    if subst == "fz_block_fields":
        # 与 eu_policy.py:302-318 逐字一致
        fields = policy.strip().split("|")
        fields[0] = policy_id
        fields[3] = ctx["hid"]
        if fields[4] == "9" and "-" not in fields[5]:
            fields[5] = ctx["dip"]
        elif fields[4] == "9" and "-" in fields[5]:
            fields[5] = f"{ctx['dip']}-{ctx['dip']}"
        elif fields[4] == "8" and "-" not in fields[5]:
            fields[5] = ctx["sip"]
        elif fields[4] == "8" and "-" in fields[5]:
            fields[5] = f"{ctx['sip']}-{ctx['sip']}"
        elif fields[4] == "2":
            fields[5] = ctx["host"]
        elif fields[4] == "1":
            fields[5] = ctx["url"]
        else:
            raise RuntimeError(f"不支持策略类型：{fields[4]}")
        return "|".join(fields)

    raise ValueError(f"未知替换方式：{subst}")
