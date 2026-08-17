#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""audit 期望值正向推导（v4.2 第五节：按上报规则推导，彻底解耦 dpi.log）。

输入 = uploadrule 全部行；每行 src -> fileType 集合；每类展开 operateType
固定 3 行（1=上传/3=完成/2=关闭）；fileName 走 pattern；时间走 time_ 窗口。
IS/AUDIT 行排除（审计文件自身的上传不生成期望）。

展开粒度 = per-src（实控人裁决）：每个 src 一类，只按 operateType 展开 3 行，
不再按 fileType 集合内每个元素二次展开。模板的 fileType 以集合键
exp_fileType_set 表达（比对用集合），单值展示键 exp_fileType 取集合内
最小值（按数值，Excel 展示用），deviceType 由该最小 fileType 计算。"""

from core.upload_path import SRC2BUSINESS

# src -> fileType 期望集合（v4.2 5.2 第2步；集合制：传哪种算哪种）
SRC_FILETYPE = {
    "/dev/shm/sess/YDXML_IS": {"4", "5", "11"},
    "/dev/shm/sess/YDXML_IS_PC": {"4", "5", "11"},
    "/dev/shm/sess/pcap/0x04a1": {"12", "13", "14"},
    "/dev/shm/sess/pcap/0x04a3": {"12", "13", "14"},
    "/dev/shm/sess/pcap/0x04a5": {"12", "13", "14"},
    "/dev/shm/sess/ACCESSTempt/EU_ACCESS_LOG": {"3"},
    "/dev/shm/sess/S_IS/EU_ACCESS_LOG": {"3"},
    "/dev/shm/sess/IS/ACCESSLOG_PC": {"3"},
    "/dev/shm/sess/IS/ACTIVESTATE": {"8", "25", "28", "29", "30"},
    "/dev/shm/sess/BNS/ACTIVESTATE": {"8", "25", "28", "29", "30"},
    # 联通电信 PCAPXDR/MIRRORXDR/attach 等按需扩表（fileType 集合待真机验证补充）
}

# 审计文件自身的上传不生成期望（用户确认 A）。
# 其余 SRC2BUSINESS 已收录的 src 若无 fileType 表项，也跳过（未收录扩展位）。
_AUDIT_SRCS = ("/dev/shm/sess/IS/AUDIT", "/dev/shm/sess/BNS/AUDIT")

_OPERATE_TYPES = ("1", "3", "2")   # 规约：每文件三种操作记录


# fileType -> deviceType（11/12/13/14->8 否则 1；log_audit.py:498-501 语义）
def _device_type(file_type: str) -> str:
    return "8" if file_type in ("11", "12", "13", "14") else "1"


def build_audit_expectations(uploadrule_text: str, config: dict, houseid: str,
                             ctx: dict) -> list:
    """按上报规则生成审计期望模板清单。

    Args:
        uploadrule_text: sheet 的 uploadrule 整块文本
        config: 含 sftppath_logserver
        houseid: 机房号（进模板的 houseId 用 ctx["houseid"]，此处参数留作定位兼容）
        ctx: {version, idcId, houseid, deviceId, dev_ip, filename_pattern}
    Returns:
        [dict(exp_*=..., _src=源路径), ...]  每类文件 x 3 operateType 行；
        fileType 键为 exp_fileType_set（集合），单值展示键 exp_fileType 取集合内
        最小值（按数值，兼容 Excel 展示），比对用集合。
    """
    from utils.common import parse_uploadrule
    rules = parse_uploadrule(uploadrule_text)
    exps = []
    for r in rules:
        src = r.get("uploadsrc") or ""
        if src in _AUDIT_SRCS:
            continue  # 审计文件自身的上传不生成期望（用户确认 A）
        if src not in SRC_FILETYPE:
            continue  # 未收录 src 不生成期望（联通电信扩展位，待真机验证补表）
        ft_set = SRC_FILETYPE[src]
        # per-src 展开：fileType 集合表达为一个模板，3 行 operateType。
        # 展示键取集合内数值最小值，deviceType 由该值计算（YDXML_IS {4,5,11}->1，
        # pcap {12,13,14}->8）。
        ft_min = min(ft_set, key=int)
        device_type = _device_type(ft_min)
        for op in _OPERATE_TYPES:
            exps.append({
                "_src": src,
                "exp_version": ctx["version"],
                "exp_idcId": ctx["idcId"],
                "exp_houseId": ctx["houseid"],
                "exp_len_logId": "1" * 17,        # len_ 长度 17
                "exp_logType": "1",
                "exp_deviceType": device_type,
                "exp_deviceId": ctx["deviceId"].rjust(6, "0"),
                "exp_userName": "",
                "exp_operateContent": "",
                "exp_ipAddress": ctx["dev_ip"],
                "exp_operIp": "",
                "exp_fileType": ft_min,
                "exp_fileType_set": set(ft_set),  # 比对用集合键
                "exp_pattern_fileName": ctx["filename_pattern"],
                "exp_operateType": op,
                "exp_time_operateTime": "",
                "exp_time_timeStamp": "",
            })
    return exps