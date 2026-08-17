#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Desc: 策略下发公共模块 - 注册表/替换/聚合/四阶段下发确认
# 当前仅实现 active log 用到的三类策略（监测/过滤/反诈封堵），其余类型迁移时补充（spec 10.1）

import re

from device.dpi_constants import action2policyfile, fz_block_rulefile
from utils.common import wait_until
from utils.marex_helper import get_action_from_marex

# 策略类型注册表：key=用例"策略类型"列取值
# 监测/过滤 同为 eu_policy.rule（多对一，聚合时合并），"过滤"为 blk=enable 封堵语义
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
    "过滤": {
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


def extract_policies(cases: dict) -> list:
    """从用例行中提取策略行（策略类型非空且策略非空、用例执行状态=1）。

    Args:
        cases: p_excel["sheet_name2cases"][sheet_name]，{用例名: [行dict, ...]}

    Returns:
        [(策略ID, 策略类型, 策略原文), ...]，按用例顺序、行顺序
    """
    rows = []
    for case_name, case_lines in cases.items():
        for line in case_lines:
            if not line.get("用例名"):
                continue
            if line.get("执行状态") is not None and int(line["执行状态"]) != 1:
                continue
            if line.get("策略类型") and line.get("策略"):
                rows.append((line.get("策略ID"), line["策略类型"], line["策略"]))
    return rows


def aggregate_policies(policy_rows: list, ctx: dict) -> dict:
    """按规则文件聚合替换后的策略，文件内去重。

    Args:
        policy_rows: extract_policies() 的返回
        ctx: substitute_policy() 的上下文

    Returns:
        {rule_file: {"policies": [bytes, ...], "action": str,
                     "stat": str, "md5check": bool}}
    """
    agg = {}
    for policy_id, policy_type, policy_text in policy_rows:
        spec = get_policy_spec(policy_type)
        rule_file = spec["rule_file"]
        if rule_file not in agg:
            agg[rule_file] = {"policies": [], "action": None,
                              "stat": spec["stat"], "md5check": spec["md5check"]}
        if spec["action_kind"] == "parse":
            action = get_action_from_marex(policy_text)
        else:
            action = spec["action"]
        agg[rule_file]["action"] = action
        agg[rule_file]["policies"].append(
            substitute_policy(policy_text, policy_id, spec["subst"], ctx).encode("utf-8"))
    for info in agg.values():
        info["policies"] = list(dict.fromkeys(info["policies"]))
    return agg


def _stat_zero(info, stat_dpi_xsa):
    """返回 (func, expect, args) 用于等0。oversea 偏移仅 MAREX_VPN_BLOCK，本次不触发。"""
    if info["stat"] == "get_policy_total":
        return stat_dpi_xsa.get_policy_total, "0", info["action"]
    return stat_dpi_xsa.adms_idc_debug2dict, "0", "adms_allrule_num"


def _stat_loaded(info, stat_dpi_xsa):
    """返回 (func, expect, args) 用于等N。"""
    n = str(len(info["policies"]))
    if info["stat"] == "get_policy_total":
        return stat_dpi_xsa.get_policy_total, n, info["action"]
    return stat_dpi_xsa.adms_idc_debug2dict, n, "adms_allrule_num"


def deploy_policies(agg: dict, dpi_xsa, stat_dpi_xsa) -> None:
    """四阶段下发确认：5a 统一清空 → 5b 串行等0 → 5c 批量下发 → 5d 串行等N。

    Args:
        agg: aggregate_policies() 的返回
        dpi_xsa: Dpi 实例（有 marex_policy_update）
        stat_dpi_xsa: CheckDpiStat 实例（有 get_policy_total/adms_idc_debug2dict）
    """
    # 5a 统一清空（本次实际下发策略的文件）
    for rule_file, info in agg.items():
        dpi_xsa.marex_policy_update(policy=[], path=rule_file)

    # 5b 串行等0
    for rule_file, info in agg.items():
        func, expect, arg = _stat_zero(info, stat_dpi_xsa)
        wait_until(func, expect, 2, 60, arg)

    # 5c 批量下发
    for rule_file, info in agg.items():
        dpi_xsa.marex_policy_update(policy=info["policies"], path=rule_file, md5check=info["md5check"])

    # 5d 串行等N
    for rule_file, info in agg.items():
        func, expect, arg = _stat_loaded(info, stat_dpi_xsa)
        wait_until(func, expect, 2, 60, arg)


def extract_pcaps(cases: dict, pcap_path: str) -> list:
    """逐行收集 pcap 列（不再只取首行），与现有 log_active.py:308-312 路径拼接一致。

    Returns:
        [换行分隔的多pcap路径串, ...]，供 pcap_send(pcaps=...) 使用
    """
    path_flag = "/" if pcap_path.startswith("/") else "\\"
    pcaps_tmp = []
    for case_name, case_lines in cases.items():
        for line in case_lines:
            if not line.get("用例名"):
                continue
            if line.get("执行状态") is not None and int(line["执行状态"]) != 1:
                continue
            if line.get("pcap"):
                pcaps = "\n".join(map(
                    lambda x: pcap_path.rstrip(path_flag) + path_flag + x.lstrip(path_flag),
                    line["pcap"].split()))
                if path_flag == "\\":
                    pcaps = pcaps.replace("/", path_flag)
                pcaps_tmp.append(pcaps)
    return pcaps_tmp
