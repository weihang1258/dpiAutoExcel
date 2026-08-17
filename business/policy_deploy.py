#!/usr/bin/env python
# -*- coding: utf-8 -*-
# @Desc: 策略下发公共模块 - 注册表/替换/聚合/四阶段下发确认
# 13 类策略类型注册表（英文 key + 中文别名兼容），见 POLICY_TYPE_REGISTRY / ALIAS_ZH2EN

import os
import random
import re
import time
from typing import NamedTuple

from device.dpi_constants import (
    action2policyfile, fz_block_rulefile, ip_block_rulefile,
    fz_monitor_rulefile, ip_monitor_rulefile, fz_blurmatch_rulefile,
    fz_action_txtfile, fz_template_txtfile, ip_segment_txtfile,
)
from utils.common import wait_until
from utils.marex_helper import get_action_from_marex, get_type_from_marex

# 策略提取结果行（extract_policies 统一输出）
class PolicyRow(NamedTuple):
    policy_id: str
    policy_type: str
    policy_text: str


# 聚合结果批次（aggregate_policies 返回 value；plaintext 供业务钩子读取）
class RuleFileBatch(NamedTuple):
    policies: list      # bytes 列表（下发用）
    plaintext: list     # 替换后明文列表（业务钩子读，如 bzip 提取 commandid）
    action: str
    stat: str
    md5check: bool
    stat_offset: str    # "" 或 "oversea"

# 13 类英文注册表（v4.2 定稿命名）
# subst: marex-full / marex-blur / fz_block_fields / commandId-head / raw
# stat: get_policy_total / adms_allrule_num / none(仅下发+sleep)
POLICY_TYPE_REGISTRY = {
    "monitor": {
        "rule_file": lambda: action2policyfile["eu_plc"],
        "action_kind": "parse", "subst": "marex-full",
        "stat": "get_policy_total", "md5check": False,
    },
    "filter": {
        "rule_file": lambda: action2policyfile["eu_plc"],
        "action_kind": "parse", "subst": "marex-full",
        "stat": "get_policy_total", "md5check": False,
    },
    "pcap_capture": {
        "rule_file": lambda: action2policyfile["pcapdump"],
        "action_kind": "parse", "subst": "marex-full",
        "stat": "get_policy_total", "md5check": False,
    },
    "traffic_mirror": {
        "rule_file": lambda: action2policyfile["mirr"],
        "action_kind": "parse", "subst": "marex-full",
        "stat": "get_policy_total", "md5check": False,
    },
    "cross_border_block": {
        "rule_file": lambda: action2policyfile["vpn_block"],
        "action_kind": "parse", "subst": "marex-full",
        "stat": "get_policy_total", "stat_offset": "oversea", "md5check": False,
    },
    "antifraud_block_domain": {
        "rule_file": lambda: fz_block_rulefile,
        "action_kind": "virtual", "action": "VIRTUAL_FZ_BLOCK_DOMAIN",
        "subst": "fz_block_fields", "stat": "adms_allrule_num", "md5check": True,
    },
    "antifraud_block_ip": {
        "rule_file": lambda: ip_block_rulefile,
        "action_kind": "virtual", "action": "VIRTUAL_FZ_BLOCK_IP",
        "subst": "commandId-head", "stat": "adms_allrule_num", "md5check": True,
    },
    "antifraud_monitor_domain": {
        "rule_file": lambda: fz_monitor_rulefile,
        "action_kind": "virtual", "action": "VIRTUAL_FZ_MONITOR_DOMAIN",
        "subst": "commandId-head", "stat": "adms_allrule_num", "md5check": True,
    },
    "antifraud_monitor_ip": {
        "rule_file": lambda: ip_monitor_rulefile,
        "action_kind": "virtual", "action": "VIRTUAL_FZ_MONITOR_IP",
        "subst": "commandId-head", "stat": "adms_allrule_num", "md5check": True,
    },
    "antifraud_blur_match": {
        "rule_file": lambda: fz_blurmatch_rulefile,
        "action_kind": "virtual", "action": "VIRTUAL_FZ_BLURMATCH",
        "subst": "marex-blur", "stat": "adms_allrule_num", "md5check": True,
    },
    "antifraud_action": {
        "rule_file": lambda: fz_action_txtfile,
        "action_kind": "virtual", "action": "VIRTUAL_FZ_ACTION",
        "subst": "raw", "stat": "none", "md5check": True,
    },
    "antifraud_template": {
        "rule_file": lambda: fz_template_txtfile,
        "action_kind": "virtual", "action": "VIRTUAL_FZ_TEMPLATE",
        "subst": "raw", "stat": "none", "md5check": True,
    },
    "ip_segment": {
        "rule_file": lambda: ip_segment_txtfile,
        "action_kind": "virtual", "action": "VIRTUAL_IP_SEGMENT",
        "subst": "raw", "stat": "none", "md5check": True,
    },
}

# 中文旧名 -> 英文（兼容期：老用例/老调用过渡用）
ALIAS_ZH2EN = {
    "监测": "monitor", "过滤": "filter", "抓包": "pcap_capture",
    "镜像": "traffic_mirror", "跨境阻断": "cross_border_block",
    "反诈封堵(域名)": "antifraud_block_domain", "反诈封堵(IP)": "antifraud_block_ip",
    "反诈监测(域名)": "antifraud_monitor_domain", "反诈监测(IP)": "antifraud_monitor_ip",
    "反诈模糊匹配": "antifraud_blur_match", "反诈动作": "antifraud_action",
    "反诈模板": "antifraud_template", "IP段": "ip_segment",
}

# action 反查映射（老写法 A/B 适配器用；type_col 为 None 时查第二维）
ACTION_TO_TYPE = {
    ("eu_plc", "monit"): "monitor",
    ("eu_plc", "filt"): "filter",
    ("mirr", None): "traffic_mirror",
    ("pcapdump", None): "pcap_capture",
    ("vpn_block", None): "cross_border_block",
}

# 导入期校验：非法 subst/stat 组合在导入即失败（loudly fail）
_VALID_SUBST = {"marex-full", "marex-blur", "fz_block_fields", "commandId-head", "raw"}
_VALID_STAT = {"get_policy_total", "adms_allrule_num", "none"}
for _k, _e in POLICY_TYPE_REGISTRY.items():
    assert _e["subst"] in _VALID_SUBST, f"非法 subst: {_k}"
    assert _e["stat"] in _VALID_STAT, f"非法 stat: {_k}"

# gwfz 规则文件列名 -> 英文 key（col_as_type 模式用；_add/_del 变体按后缀映射）
GWFZ_COL2TYPE = {
    "fz_block.rule": "antifraud_block_domain",
    "fz_block_add.rule": "antifraud_block_domain",   # 变体：见 GWFZ_COL_SUFFIX
    "fz_block_del.rule": "antifraud_block_domain",
    "ip_block.rule": "antifraud_block_ip",
    "ip_block_add.rule": "antifraud_block_ip",
    "ip_block_del.rule": "antifraud_block_ip",
    "fz_monitor.rule": "antifraud_monitor_domain",
    "fz_monitor_add.rule": "antifraud_monitor_domain",
    "fz_monitor_del.rule": "antifraud_monitor_domain",
    "ip_monitor.rule": "antifraud_monitor_ip",
    "ip_monitor_add.rule": "antifraud_monitor_ip",
    "ip_monitor_del.rule": "antifraud_monitor_ip",
    "fz_blurmatch.rule": "antifraud_blur_match",
    "fz_blurmatch_add.rule": "antifraud_blur_match",
    "fz_action.txt": "antifraud_action",
    "ip_segment.txt": "ip_segment",
    "fz_template.txt": "antifraud_template",
}


def get_policy_spec(policy_type: str) -> dict:
    """返回注册表条目的浅拷贝，rule_file 已解析为字符串路径。
    支持中文别名（兼容期）。未知类型 KeyError（loudly fail）。"""
    policy_type = ALIAS_ZH2EN.get(policy_type, policy_type)
    entry = dict(POLICY_TYPE_REGISTRY[policy_type])
    entry["rule_file"] = entry["rule_file"]() if callable(entry["rule_file"]) else entry["rule_file"]
    return entry


def substitute_policy(policy: str, policy_id: str, subst: str, ctx: dict) -> str:
    """按替换方式替换策略字符串中的占位符，返回替换后的字符串（未编码）。

    Args:
        policy: 策略字符串（未编码）
        policy_id: 用例"策略ID"列取值
        subst: "marex-full" / "fz_block_fields" / "commandId-head" / "marex-blur" / "raw"
        ctx: {"houseid_inner": str, "hid": str, "sip": str, "dip": str,
              "host": str, "url": str}，按需使用
    """
    if subst == "marex-full":
        # 与 log_key.py:632-634 逐字一致
        policy = re.sub(r"hid=\d+,", f"hid={ctx['houseid_inner']},", policy)
        policy = re.sub(r"^\d+\s", f"{'1' + policy_id[-6:]} ", policy)
        policy = re.sub(r"(?<=cid=)\d+,|(?<=prex=)\d+,|(?<=vpnId=)\d+,", f"{policy_id},", policy)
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

    if subst == "commandId-head":
        # gwfz 场景：每行行首数字替换为 policy_id（log_key.py:731 语义）
        return "\n".join(
            re.sub(r"^\d+", policy_id, line) for line in policy.split("\n")
        )

    if subst == "marex-blur":
        # fz_blurmatch.rule：id= 替换 + 行首 1+后6位（log_key.py:733 语义）
        out = re.sub(r"(?<=id=)\d+", policy_id, policy)
        out = "\n".join(
            re.sub(r"^\d+", "1" + policy_id[-6:], line) for line in out.split("\n")
        )
        return out

    if subst == "raw":
        return policy

    raise ValueError(f"未知替换方式：{subst}")


def extract_policies(cases: dict, *, policy_col="策略", type_col="策略类型",
                     id_col="策略ID", infer_type=False, id_mode="column",
                     first_row_only=False, col_as_type=False,
                     split_lines=True, first_row_gate=False) -> list:
    """从用例行提取策略行，统一输出 [PolicyRow(policy_id, policy_type, policy_text), ...]

    三种老形态 + 写法 C 由参数组合表达：
      老 monitor/filter: first_row_only=True, type_col=None（sheet 名默认类型由调用方传
                        default_type，或 infer_type=True 逐行反查）
      老 audit/bzip:    infer_type=True, id_mode="random", split_lines=True
                        真实 Excel 为 forward-fill 形态（只首行填 用例名/执行状态，后续行
                        用例名=None、策略分散全行）-> 必须配 first_row_gate=True，
                        用 case[0] 做门后收集全部行策略（老代码语义，见 task-10-review）
      写法 C:           split_lines=False（类型/ID 直读列）
      gwfz 17 列:       col_as_type=True（列名当类型，Task 4 实现）
    类型空且反查不出 -> ValueError（列出该行内容，不静默跳过）。
    """
    rows = []
    if col_as_type:
        for case_name, case_lines in cases.items():
            for line in case_lines:
                if not line.get("用例名") or str(line.get("执行状态", "")) != "1":
                    continue  # gwfz 语义：str()!="1" 跳过（含 "1.0"）
                for col, key in GWFZ_COL2TYPE.items():
                    raw = line.get(col)
                    if not raw:
                        continue
                    for text in raw.strip().split("\n"):
                        if not text.strip():
                            continue
                        rows.append(PolicyRow(str(line.get("commandId") or ""), key, text.strip()))
        return rows
    for case_name, case_lines in cases.items():
        if not case_lines:
            continue
        # first_row_gate: 用 case[0] 做门（老 forward-fill 语义：整 case 只判首行
        # 用例名 + 执行状态==1），通过后收集 case_lines 全部行的策略字段，
        # 不要求行级 用例名/执行状态（后续行 None 也被收集）。
        if first_row_gate:
            head = case_lines[0]
            if not head.get("用例名"):
                continue
            if head.get("执行状态") is not None and int(head["执行状态"]) != 1:
                continue
        lines_to_scan = case_lines[:1] if first_row_only else case_lines
        for line in lines_to_scan:
            if not first_row_gate and not line.get("用例名"):
                continue
            if not first_row_gate and line.get("执行状态") is not None and int(line["执行状态"]) != 1:
                continue
            raw = line.get(policy_col)
            if not raw:
                continue
            texts = raw.strip().split("\n") if split_lines else [raw.strip()]
            declared_type = line.get(type_col) if (type_col and not split_lines) else None
            for text in texts:
                if declared_type:
                    ptype = ALIAS_ZH2EN.get(declared_type, declared_type)
                elif infer_type:
                    ptype = _infer_type_from_text(text)
                else:
                    raise ValueError(f"无法识别策略类型（未声明且未开反查）：{text[:80]}")
                if id_mode == "random":
                    pid = str(random.randint(10000000, 99999999))
                else:
                    pid = str(line.get(id_col) or "")
                rows.append(PolicyRow(pid, ptype, text))
    return rows


def _infer_type_from_text(text: str) -> str:
    """从策略内容反查类型；查不出抛 ValueError。

    注意：action 解析为 None 时也显式抛 ValueError，不进入
    get_type_from_marex（marex_helper 既有陷阱：early-return 时 res 未赋值
    会 UnboundLocalError 崩溃）。保持与既有 ValueError 同文案，统一可诊断。
    """
    action = get_action_from_marex(text)
    if action is None:
        raise ValueError(f"无法识别策略类型：{text[:80]}")
    ptype = get_type_from_marex(text) if action == "eu_plc" else None
    key = (action, ptype)
    if key in ACTION_TO_TYPE:
        return ACTION_TO_TYPE[key]
    raise ValueError(f"无法识别策略类型：{text[:80]}")


def aggregate_policies(policy_rows: list, ctx: dict) -> dict:
    """按规则文件聚合替换后的策略，文件内去重。返回 {rule_file: RuleFileBatch}。
    plaintext 是替换后明文副本（供业务钩子读取）。"""
    agg = {}
    for policy_id, policy_type, policy_text in policy_rows:
        spec = get_policy_spec(policy_type)
        rule_file = spec["rule_file"]
        if rule_file not in agg:
            agg[rule_file] = {
                "policies": [], "plaintext": [], "action": None,
                "stat": spec["stat"], "md5check": spec["md5check"],
                "stat_offset": spec.get("stat_offset", ""),
            }
        if spec["action_kind"] == "parse":
            action = get_action_from_marex(policy_text)
        else:
            action = spec["action"]
        agg[rule_file]["action"] = action
        text = substitute_policy(policy_text, policy_id, spec["subst"], ctx)
        agg[rule_file]["plaintext"].append(text)
        agg[rule_file]["policies"].append(text.encode("utf-8"))
    for rule_file, info in agg.items():
        # 按明文去重（等价旧 bytes 去重）
        seen, keep_text = set(), []
        for t in info["plaintext"]:
            if t not in seen:
                seen.add(t)
                keep_text.append(t)
        info["plaintext"] = keep_text
        info["policies"] = [t.encode("utf-8") for t in keep_text]
        agg[rule_file] = RuleFileBatch(**info)
    return agg


def _oversea_offset(dpi_xsa, rule_file):
    """跨境内置规则数偏移（log_key.py:656-658 语义）。dpi_xsa 为 None 返回 0。"""
    if dpi_xsa is None:
        return 0
    cmd = "cat vpn_block_inner.rule|grep vpn_block -c"
    return int(dpi_xsa.cmd(cmd, cwd=os.path.dirname(rule_file)).strip() or 0)


def deploy_policies(agg: dict, dpi_xsa, stat_dpi_xsa, *,
                    clear_scope="loaded", extra_clear=None) -> None:
    """四阶段下发确认。clear_scope="all" 时先清空 action2policyfile 全部文件。
    extra_clear: 只清不载清单（isfile 守卫、清空、不等统计、不加载）。
    stat="none" 的文件：跳过清空/等待，直接下发+sleep(3)。"""

    # extra_clear 旁路（只清不载）
    for path in (extra_clear or []):
        if dpi_xsa.isfile(path):
            dpi_xsa.marex_policy_update(policy=[], path=path)

    none_files = [f for f, b in agg.items() if b.stat == "none"]
    wait_files = [f for f, b in agg.items() if b.stat != "none"]

    if clear_scope == "all":
        for policyfile in action2policyfile.values():
            dpi_xsa.marex_policy_update(policy=[], path=policyfile)

    # 5a 清空（仅统计确认类）
    for rule_file in wait_files:
        dpi_xsa.marex_policy_update(policy=[], path=rule_file)
    # 5b 等0
    for rule_file in wait_files:
        info = agg[rule_file]
        offset = _oversea_offset(dpi_xsa, rule_file) if info.stat_offset == "oversea" else 0
        if info.stat == "get_policy_total":
            wait_until(stat_dpi_xsa.get_policy_total, str(0 + offset), 2, 60, info.action)
        else:
            wait_until(stat_dpi_xsa.adms_idc_debug2dict, "0", 2, 60, "adms_allrule_num")
    # 5c 批量下发
    for rule_file, info in agg.items():
        dpi_xsa.marex_policy_update(policy=info.policies, path=rule_file, md5check=info.md5check)
    # 5d 等N
    for rule_file in wait_files:
        info = agg[rule_file]
        offset = _oversea_offset(dpi_xsa, rule_file) if info.stat_offset == "oversea" else 0
        n = str(len(info.policies) + offset)
        if info.stat == "get_policy_total":
            wait_until(stat_dpi_xsa.get_policy_total, n, 2, 60, info.action)
        else:
            wait_until(stat_dpi_xsa.adms_idc_debug2dict, n, 2, 60, "adms_allrule_num")
    # stat=none 收尾 sleep
    if none_files:
        time.sleep(3)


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
