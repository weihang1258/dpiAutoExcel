#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""日志来源定位（v4.2 方案第六节，T7）。
locate_log_sources(uploadrule 整行文本) -> [LogSource]。
路径模式 4 类：0|0|3 与 1|1|3=date-only、1|21|3=houseid/logtype/date、
1|9=waytype（返回 src，路径由调用方拼 commandid）、其余=base。"""

from typing import NamedTuple, Optional
from utils.common import parse_uploadrule


class LogSource(NamedTuple):
    src: str            # 设备侧源路径
    business: str       # 业务标识（SRC2BUSINESS 查，未知=unknown）
    mode: str           # date-only / houseid-logtype-date / waytype / base
    path_log: str       # 日志服务器目录（含 {date}/{logtype} 占位或已拼好）
    spath_log: str      # 设备侧源目录
    is_pc: bool         # 评测 pc 行


# 24 种真实 src（v4.2 定稿表：含 _PC 评测/BNS/ADMS_LOG/S_IS）
# trade 段: (business, lt)；lt 为 1|21|3 模式的日志类型字面量（如 AUDIT=35），
# 非数字标记（policy/sheet）表示取调用方传参 logtypes。
SRC2BUSINESS = {
    "/dev/shm/sess/YDXML_IS": ("xml_log", "policy"),        # 4/5/11 由策略推
    "/dev/shm/sess/YDXML_IS_PC": ("xml_log", "policy"),
    "/dev/shm/sess/pcap/0x04a1": ("pcap_capture_is", "waytype"),
    "/dev/shm/sess/pcap/0x04a3": ("pcap_capture_ns", "waytype"),
    "/dev/shm/sess/pcap/0x04a5": ("pcap_capture_ds", "waytype"),
    "/dev/shm/sess/pcap/0x04a1_PC": ("pcap_capture_is", "waytype"),
    "/dev/shm/sess/pcap/0x04a3_PC": ("pcap_capture_ns", "waytype"),
    "/dev/shm/sess/pcap/0x04a5_PC": ("pcap_capture_ds", "waytype"),
    "/dev/shm/sess/IS/AUDIT": ("audit", "35"),
    "/dev/shm/sess/BNS/AUDIT": ("audit", "35"),
    "/dev/shm/sess/ACCESSTempt/EU_ACCESS_LOG": ("access_log", "3"),
    "/dev/shm/sess/S_IS/EU_ACCESS_LOG": ("access_log", "3"),
    "/dev/shm/sess/IS/ACCESSLOG_PC": ("access_log", "3"),
    "/dev/shm/sess/IS/ACTIVESTATE": ("active", "sheet"),    # 8/25/28/29/30 按收日志sheet
    "/dev/shm/sess/BNS/ACTIVESTATE": ("active", "sheet"),
    "/dev/shm/sess/IS/ISMONITOR_PC": ("monitor_pc", "policy"),
    "/dev/shm/sess/PCAPXDR/PCAPDUMP_IS": ("pcap_log_is", "base"),
    "/dev/shm/sess/PCAPXDR/PCAPDUMP_NS": ("pcap_log_ns", "base"),
    "/dev/shm/sess/PCAPXDR/PCAPDUMP_DS": ("pcap_log_ds", "base"),
    "/dev/shm/sess/MIRRORXDR/MIRRORVLAN_IS": ("mirror_log_is", "base"),
    "/dev/shm/sess/MIRRORXDR/MIRRORVLAN_NS": ("mirror_log_ns", "base"),
    "/dev/shm/sess/MIRRORXDR/MIRRORVLAN_DS": ("mirror_log_ds", "base"),
    "/dev/shm/sess/attach": ("content_restore", "base"),
    "/dev/shm/sess/OVERSEA/VPN_BLOCK": ("cross_border", "base"),
    "/dev/shm/sess/OVERSEA/DNS_PARSE": ("dns_parse", "base"),
    "/dev/shm/sess/ADMS_LOG/ADMS_URLHOST_BLOCK": ("antifraud", "base"),
    "/dev/shm/sess/ADMS_LOG/ADMS_MONITOR": ("antifraud", "base"),
    "/dev/shm/sess/ADMS_LOG/ADMS_ACCESS_LOG": ("antifraud", "base"),
}


def _resolve_logtype(src: str, lt: str, logtypes: Optional[set]) -> str:
    """1|21|3 模式的日志类型：SRC2BUSINESS 表 lt 为数字时直接用（AUDIT=35），
    policy/sheet 标记回退调用方 logtypes（str 已归一化为 set），
    均无则用 {logtype} 占位。"""
    if lt and lt.isdigit():
        return lt
    if logtypes:
        return "{" + ",".join(sorted(logtypes)) + "}"
    return "{logtype}"


def locate_log_sources(uploadrule_text: str, config: dict, houseid: str, *,
                       logtypes=None, selector: Optional[str] = None) -> list:
    """解析 uploadrule 整行文本，返回 LogSource 列表。

    Args:
        uploadrule_text: 配置的 uploadrule（多行整块）
        config: 含 sftppath_logserver
        houseid: 机房号
        logtypes: 1|21|3 模式的日志类型集合（YDXML_IS 传策略推导结果如 {"4","5","11"}）；
                  单值时也可传 str
        selector: None=全部行 / "first"=首行 / "contains:XXX"=含子串的行
    Returns:
        [LogSource(src, business, mode, path_log, spath_log, is_pc)]
    """
    rules = parse_uploadrule(uploadrule_text)
    if selector == "first":
        rules = rules[:1]
    elif isinstance(selector, str) and selector.startswith("contains:"):
        sub = selector[len("contains:"):]
        rules = [r for r in rules if sub in (r.get("uploadsrc") or "")]

    sftppath = (config.get("sftppath_logserver") or "/").strip().rstrip("/")
    if isinstance(logtypes, str):
        logtypes = {logtypes}
    result = []
    for r in rules:
        src = r.get("uploadsrc") or ""
        dst = (r.get("uploaddst") or "").strip().strip("/")
        ex = r.get("uploadex_field") or "0|1|1"  # 8 字段行默认（log_key.py:541 语义）
        biz, lt = SRC2BUSINESS.get(src, ("unknown", "policy"))
        is_pc = "_PC" in src or "_pc" in (r.get("uploaddst") or "")
        base = f"{sftppath}/{dst}".replace("//", "/")
        if ex in ("0|0|3", "1|1|3"):
            mode, path_log, spath = "date-only", f"{base}/{{date}}", src
        elif ex == "1|21|3":
            mode = "houseid-logtype-date"
            lts = _resolve_logtype(src, lt, logtypes)
            path_log, spath = f"{base}/{houseid}/{lts}/{{date}}", f"{src}/{houseid}"
        elif ex == "1|9":
            mode, path_log, spath = "waytype", f"{base}/{houseid}/{{waytype}}/{{date}}/{{commandid}}", src
        else:
            mode, path_log, spath = "base", base, src
        result.append(LogSource(src, biz, mode, path_log, spath, is_pc))
    return result