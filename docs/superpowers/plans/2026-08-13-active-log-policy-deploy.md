# 活跃日志多类型策略下发 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 抽取策略下发公共模块，让 `log_active` 在发包前下发"监测(marex-full) + 反诈封堵(域名)(fz_block字段)"两类策略并确认加载成功，使 active log XML 覆盖 `block`/`topDomainflag`/`topDomain` 字段。

**Architecture:** 新增 `business/policy_deploy.py` 公共模块（注册表 + 替换 + 聚合 + 四阶段下发确认），`log_active.py` 接入调用。用例用"策略ID/策略类型/策略"三列多行表达多类型策略，与 exp_*/pcap 三次独立列扫描。pcap 改为逐行收集。不改 log_key/eu_policy（迁移预留）。

**Tech Stack:** Python 3.8+，re，现有 SocketLinux.marex_policy_update / CheckDpiStat / utils.common.wait_until。无新依赖。

**Spec:** `docs/superpowers/specs/2026-08-12-active-log-policy-deploy-design.md`

## Global Constraints

- 只实现 active log 用到的两类策略：监测（marex-full）、反诈封堵(域名)（fz_block字段）。其余类型注册表留空，不实现。
- 不下发时不清空不等待：本次实际下发策略的文件才走 5a~5d（spec 阶段5）。
- 四阶段顺序固定：5a 统一清空 → 5b 串行等0 → 5c 批量下发 → 5d 串行等N（spec 8.2）。
- fz_block 在 active log 走 adms 统计（spec 决策1）；oversea 偏移仅 MAREX_VPN_BLOCK（本次不实现 vpn_block，偏移逻辑留注册表字段，代码只在 action==MAREX_VPN_BLOCK 分支，本次不触发）。
- 不改 log_key.py / eu_policy.py / core/excel_reader.py / device/dpi.py 现有行为。
- 禁止发散生成数据：所有替换 regex、字段索引、统计函数调用必须与现有代码逐字一致（spec 6.1/6.2）。
- 替换上下文：`houseid`/`houseid_inner` 来自配置 `house_ipsegs` 第一行 split("|")；`hid` 从设备 `house_ipsegs.txt` 动态读取（现有方式）；`sip`/`dip`/`host`/`url` 从配置新增项 `ip_sip`/`ip_dip`/`block_host`/`block_url` 读取（缺失时 str 报 KeyError 即可，不静默填充）。
- Windows 环境（xlwings），代码兼容 Python 3.8。

---

### Task 1: 策略注册表 `business/policy_deploy.py`（骨架 + 注册表）

**Files:**
- Create: `business/policy_deploy.py`
- Test: `tests/test_policy_deploy.py`

**Interfaces:**
- Consumes: `device/dpi_constants.py` 的 `action2policyfile`、`fz_block_rulefile`；`utils/marex_helper.py` 的 `get_action_from_marex`
- Produces: `POLICY_TYPE_REGISTRY`（dict，key=策略类型字符串，value=dict 含 `rule_file`/`action_kind`/`action`/`subst`/`stat`/`md5check`）；`get_policy_spec(policy_type)` 返回注册表条目副本（含推导出的实际 rule_file 与 stat key）

- [ ] **Step 1: 写测试**

```python
# tests/test_policy_deploy.py
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from business.policy_deploy import POLICY_TYPE_REGISTRY, get_policy_spec

def test_registry_has_active_log_types_only():
    assert set(POLICY_TYPE_REGISTRY.keys()) == {"监测", "反诈封堵(域名)"}

def test_jianCe_spec_fields():
    s = get_policy_spec("监测")
    assert s["rule_file"].endswith("eu_policy.rule")
    assert s["action_kind"] == "parse"
    assert s["subst"] == "marex-full"
    assert s["md5check"] is False

def test_fzBlock_spec_fields():
    s = get_policy_spec("反诈封堵(域名)")
    assert s["rule_file"].endswith("fz_block.rule")
    assert s["action_kind"] == "virtual"
    assert s["action"] == "VIRTUAL_FZ_BLOCK_DOMAIN"
    assert s["subst"] == "fz_block_fields"
    assert s["md5check"] is True
```

- [ ] **Step 2: 运行测试确认失败**

Run: `cd E:/PycharmProjects/dpiAutoExcel && python -m pytest tests/test_policy_deploy.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'business.policy_deploy'`

- [ ] **Step 3: 实现注册表骨架**

```python
# business/policy_deploy.py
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
```

- [ ] **Step 4: 运行测试确认通过**

Run: `cd E:/PycharmProjects/dpiAutoExcel && python -m pytest tests/test_policy_deploy.py -v`
Expected: PASS（3 passed）

- [ ] **Step 5: Commit**

```bash
git add business/policy_deploy.py tests/test_policy_deploy.py
git commit -m "feat: 新增 policy_deploy 策略类型注册表（active log 两类）"
```

---

### Task 2: 替换函数 `substitute_policy()`（marex-full + fz_block_fields）

**Files:**
- Modify: `business/policy_deploy.py`（追加）
- Test: `tests/test_policy_deploy.py`（追加）

**Interfaces:**
- Consumes: Task 1 的注册表
- Produces: `substitute_policy(policy: str, policy_id: str, subst: str, ctx: dict) -> str`，其中 ctx 为替换上下文 dict，键：`houseid_inner`、`hid`、`sip`、`dip`、`host`、`url`

- [ ] **Step 1: 写测试**

```python
# tests/test_policy_deploy.py 追加
from business.policy_deploy import substitute_policy

def test_substitute_marex_full():
    p = "1000000001 ip.dst==20.1.1.52&&pkt.dstport==80 with action.do{eu_plc,type=monit,hid=66483,blk=disable,log=enable,lvl=3849,cid=1000000001,way=2,time=2022-07-19 20:21:18|2052-07-19 23:59:59}"
    out = substitute_policy(p, "1000000001", "marex-full", {"houseid_inner": "8888"})
    assert "hid=8888," in out
    assert out.startswith("1000000001 ")

def test_substitute_fz_block_fields_dip():
    rule = "1001|0|0|66483|9|20.1.1.52|80|1|0|0|0|0"
    out = substitute_policy(rule, "2002", "fz_block_fields",
                            {"hid": "7777", "sip": "10.0.0.1", "dip": "20.1.1.52",
                             "host": "20.1.1.52:80", "url": "20.1.1.52:80/x"})
    fields = out.split("|")
    assert fields[0] == "2002"
    assert fields[3] == "7777"
    assert fields[5] == "20.1.1.52"

def test_substitute_fz_block_fields_range():
    rule = "1001|0|0|66483|9|20.1.1.0-20.1.1.255|80|1|0|0|0|0"
    out = substitute_policy(rule, "2002", "fz_block_fields",
                            {"hid": "7777", "sip": "10.0.0.1", "dip": "20.1.1.52",
                             "host": "h", "url": "u"})
    assert out.split("|")[5] == "20.1.1.52-20.1.1.52"

def test_substitute_fz_block_fields_unknown_type_raises():
    rule = "1001|0|0|66483|7|x|80|1|0|0|0|0"
    import pytest
    with pytest.raises(RuntimeError):
        substitute_policy(rule, "2002", "fz_block_fields", {})
```

- [ ] **Step 2: 运行测试确认失败**

Run: `cd E:/PycharmProjects/dpiAutoExcel && python -m pytest tests/test_policy_deploy.py -v`
Expected: FAIL with `ImportError: cannot import name 'substitute_policy'`

- [ ] **Step 3: 实现替换函数**

```python
import re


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
```

- [ ] **Step 4: 运行测试确认通过**

Run: `cd E:/PycharmProjects/dpiAutoExcel && python -m pytest tests/test_policy_deploy.py -v`
Expected: PASS（7 passed）

- [ ] **Step 5: Commit**

```bash
git add business/policy_deploy.py tests/test_policy_deploy.py
git commit -m "feat: substitute_policy 实现 marex-full 与 fz_block_fields 替换"
```

---

### Task 3: 策略提取 `extract_policies()` + 聚合 `aggregate_policies()`

**Files:**
- Modify: `business/policy_deploy.py`（追加）
- Test: `tests/test_policy_deploy.py`（追加）

**Interfaces:**
- Consumes: Task 1/2；`p_excel["sheet_name2cases"]` 结构（`{用例名: [行dict, ...]}`，行 dict 含 `用例名`/`执行状态`/`策略ID`/`策略类型`/`策略` 键）
- Produces: `extract_policies(cases: dict) -> list[tuple[str, str, str]]`（[(策略ID, 策略类型, 策略原文), ...]）；`aggregate_policies(policy_rows, ctx) -> dict`（key=rule_file 路径，value={"policies": [bytes], "action": str, "stat": str, "md5check": bool}）

- [ ] **Step 1: 写测试**

```python
# tests/test_policy_deploy.py 追加
from business.policy_deploy import extract_policies, aggregate_policies

CASES = {
    "用例A": [
        {"用例名": "用例A", "执行状态": 1, "策略ID": "1001", "策略类型": "监测", "策略": "1001 ip.dst==20.1.1.52 with action.do{eu_plc,type=monit,hid=66483,cid=1001,}"},
        {"用例名": "用例A", "执行状态": None, "策略ID": "1001", "策略类型": "反诈封堵(域名)", "策略": "1001|0|0|66483|9|20.1.1.52|80|1|0|0|0|0"},
        {"用例名": "用例A", "执行状态": None, "策略ID": None, "策略类型": None, "策略": None},
    ],
    "用例B": [
        {"用例名": "用例B", "执行状态": 0, "策略ID": "2001", "策略类型": "监测", "策略": "2001 x"},
    ],
}

def test_extract_policies_skips_disabled_and_empty():
    rows = extract_policies(CASES)
    assert len(rows) == 2
    assert rows[0][0] == "1001"
    assert rows[1][1] == "反诈封堵(域名)"

def test_aggregate_by_file_with_dedup():
    rows = extract_policies(CASES)
    ctx = {"houseid_inner": "8888", "hid": "7777", "sip": "10.0.0.1",
           "dip": "20.1.1.52", "host": "h", "url": "u"}
    agg = aggregate_policies(rows, ctx)
    assert len(agg) == 2  # eu_policy.rule + fz_block.rule
    for path, info in agg.items():
        assert isinstance(info["policies"], list)
        assert all(isinstance(p, bytes) for p in info["policies"])
        assert info["action"] in ("eu_plc", "VIRTUAL_FZ_BLOCK_DOMAIN")
        assert info["stat"] in ("get_policy_total", "adms_allrule_num")
```

- [ ] **Step 2: 运行测试确认失败**

Run: `cd E:/PycharmProjects/dpiAutoExcel && python -m pytest tests/test_policy_deploy.py -v`
Expected: FAIL with `ImportError: cannot import name 'extract_policies'`

- [ ] **Step 3: 实现提取与聚合**

```python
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
            if line.get("执行状态") and int(line["执行状态"]) != 1:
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
```

- [ ] **Step 4: 运行测试确认通过**

Run: `cd E:/PycharmProjects/dpiAutoExcel && python -m pytest tests/test_policy_deploy.py -v`
Expected: PASS（9 passed）

- [ ] **Step 5: Commit**

```bash
git add business/policy_deploy.py tests/test_policy_deploy.py
git commit -m "feat: extract_policies 三列提取 + aggregate_policies 按文件聚合去重"
```

---

### Task 4: 四阶段下发确认 `deploy_policies()`

**Files:**
- Modify: `business/policy_deploy.py`（追加）
- Test: `tests/test_policy_deploy.py`（追加，用 fake 对象测四阶段调用顺序）

**Interfaces:**
- Consumes: Task 3 的 `aggregate_policies` 返回结构；`device/dpi.py` 的 `Dpi.marex_policy_update(policy, path, md5check=False)`；`monitor/dpistat.py` 的 `CheckDpiStat.get_policy_total(action)`、`adms_idc_debug2dict(param=None)`；`utils/common.py` 的 `wait_until(func, expect_value, step=2, timeout=60, *args)`（超时抛 RuntimeError）
- Produces: `deploy_policies(agg: dict, dpi_xsa, stat_dpi_xsa) -> None`，内部四阶段：5a 统一清空 → 5b 串行等0 → 5c 批量下发 → 5d 串行等N

- [ ] **Step 1: 写测试（fake 对象，验证四阶段顺序与参数）**

```python
# tests/test_policy_deploy.py 追加
from business.policy_deploy import deploy_policies

class FakeDpi:
    def __init__(self):
        self.calls = []
    def marex_policy_update(self, policy, path, md5check=False):
        self.calls.append(("update", policy, path, md5check))

class FakeStat:
    def __init__(self):
        self.calls = []
    def get_policy_total(self, action):
        self.calls.append(("get_policy_total", action))
        return "0" if len([c for c in self.calls if c[0]=="get_policy_total"]) % 2 else "2"
    def adms_idc_debug2dict(self, param=None):
        self.calls.append(("adms", param))
        return "0" if len([c for c in self.calls if c[0]=="adms"]) % 2 else "1"

def test_deploy_policies_four_phase_order(monkeypatch):
    import business.policy_deploy as pd
    fake_wait = lambda func, expect, step=2, timeout=60, *args: True
    monkeypatch.setattr(pd, "wait_until", fake_wait)

    dpi = FakeDpi(); stat = FakeStat()
    agg = {
        "/opt/dpi/euconf/rule/eu_policy.rule": {"policies": [b"p1"], "action": "eu_plc",
                                                "stat": "get_policy_total", "md5check": False},
        "/opt/dpi/xsaconf/rule/fz_block.rule": {"policies": [b"p2"], "action": "VIRTUAL_FZ_BLOCK_DOMAIN",
                                                "stat": "adms_allrule_num", "md5check": True},
    }
    deploy_policies(agg, dpi, stat)

    updates = [c for c in dpi.calls if c[0] == "update"]
    # 5a: 两个清空（policy=[]），5c: 两个下发
    clears = [u for u in updates if u[1] == []]
    loads = [u for u in updates if u[1] != []]
    assert len(clears) == 2 and len(loads) == 2
    # 清空全部在下发之前
    assert updates.index(clears[0]) < updates.index(loads[0])
    assert updates.index(clears[1]) < updates.index(loads[1])
    # md5check 按类型
    assert loads[0][3] is False
    assert loads[1][3] is True
```

- [ ] **Step 2: 运行测试确认失败**

Run: `cd E:/PycharmProjects/dpiAutoExcel && python -m pytest tests/test_policy_deploy.py -v`
Expected: FAIL with `ImportError: cannot import name 'deploy_policies'`

- [ ] **Step 3: 实现四阶段下发确认**

```python
from utils.common import wait_until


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
```

- [ ] **Step 4: 运行测试确认通过**

Run: `cd E:/PycharmProjects/dpiAutoExcel && python -m pytest tests/test_policy_deploy.py -v`
Expected: PASS（10 passed）

- [ ] **Step 5: Commit**

```bash
git add business/policy_deploy.py tests/test_policy_deploy.py
git commit -m "feat: deploy_policies 四阶段下发确认（清空/等0/下发/等N）"
```

---

### Task 5: pcap 逐行提取函数 `extract_pcaps()`

**Files:**
- Modify: `business/policy_deploy.py`（追加，pcap 提取与策略无关但同属"行扫描"模式，放同模块避免新文件）
- Test: `tests/test_policy_deploy.py`（追加）

**Interfaces:**
- Consumes: `p_excel["config"]["pcap_path"]`；现有 `log_active.py:308-312` 的路径拼接逻辑
- Produces: `extract_pcaps(cases: dict, pcap_path: str) -> list[str]`（每个元素是换行分隔的多 pcap 路径串，与现有 `pcap_send` 入参一致）

- [ ] **Step 1: 写测试**

```python
# tests/test_policy_deploy.py 追加
from business.policy_deploy import extract_pcaps

def test_extract_pcaps_multi_row_multi_file():
    cases = {
        "用例A": [
            {"用例名": "用例A", "执行状态": 1, "pcap": "a.pcap b.pcap"},
            {"用例名": "用例A", "执行状态": None, "pcap": "c.pcap"},
            {"用例名": "用例A", "执行状态": None, "pcap": None},
        ],
        "用例B": [{"用例名": "用例B", "执行状态": 0, "pcap": "skip.pcap"}],
    }
    out = extract_pcaps(cases, "/data/pcap")
    assert len(out) == 2
    assert out[0] == "/data/pcap/a.pcap\n/data/pcap/b.pcap"
    assert out[1] == "/data/pcap/c.pcap"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `cd E:/PycharmProjects/dpiAutoExcel && python -m pytest tests/test_policy_deploy.py -v`
Expected: FAIL with `ImportError: cannot import name 'extract_pcaps'`

- [ ] **Step 3: 实现 pcap 逐行提取**

```python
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
            if line.get("执行状态") and int(line["执行状态"]) != 1:
                continue
            if line.get("pcap"):
                pcaps = "\n".join(map(
                    lambda x: pcap_path.rstrip(path_flag) + path_flag + x.lstrip(path_flag),
                    line["pcap"].split()))
                if path_flag == "\\":
                    pcaps = pcaps.replace("/", path_flag)
                pcaps_tmp.append(pcaps)
    return pcaps_tmp
```

- [ ] **Step 4: 运行测试确认通过**

Run: `cd E:/PycharmProjects/dpiAutoExcel && python -m pytest tests/test_policy_deploy.py -v`
Expected: PASS（11 passed）

- [ ] **Step 5: Commit**

```bash
git add business/policy_deploy.py tests/test_policy_deploy.py
git commit -m "feat: extract_pcaps 逐行收集 pcap，支持多行多文件"
```

---

### Task 6: `log_active.py` 接入（替换现有清空+发包段）

**Files:**
- Modify: `business/log_active.py:267-335`（清空策略段 + 发包段替换为公共模块调用）
- Test: 无独立单测（设备依赖），用 `python -m py_compile business/log_active.py` 验证语法；实际验证跑用例（见 Step 4 说明）

**Interfaces:**
- Consumes: Task 3/4/5 的 `extract_policies`/`aggregate_policies`/`deploy_policies`/`extract_pcaps`；配置新增项 `ip_sip`/`ip_dip`/`block_host`/`block_url`
- Produces: `log_active()` 行为改变：发包前下发监测+封堵策略并确认加载成功；pcap 支持多行

- [ ] **Step 1: 修改 import**

在 `business/log_active.py` 顶部 import 区（`from device.dpi_constants import (...)` 之后）追加：

```python
from business.policy_deploy import extract_policies, aggregate_policies, deploy_policies, extract_pcaps
```

- [ ] **Step 2: 替换"清空策略"段（原 267-273）**

找到：

```python
    # 清空策略
    logger.info("清空策略")
    if dpi_xsa.isfile(fz_block_rulefile):
        logger.info(f"清空idc_fz策略：{fz_block_rulefile}")
        dpi_xsa.marex_policy_update(policy=[], path=fz_block_rulefile)
    for policyfile in action2policyfile.values():
        dpi_xsa.marex_policy_update(policy=[], path=policyfile)
```

替换为：

```python
    # 策略提取/替换/聚合/下发（公共模块）
    policy_rows = extract_policies(cases)
    if policy_rows:
        ctx = {
            "houseid_inner": houseid_inner,
            "hid": dpi_xsa.cmd("cat /opt/dpi/xsaconf/rule/house_ipsegs.txt |grep '|' |tail -n 1|awk -F '|' '{print $2}'").strip(),
            "sip": config["ip_sip"],
            "dip": config["ip_dip"],
            "host": config["block_host"],
            "url": config["block_url"],
        }
        agg = aggregate_policies(policy_rows, ctx)
        logger.info(f"策略聚合结果：{list(agg.keys())}")
        deploy_policies(agg, dpi_xsa, stat_dpi_xsa)
    else:
        # 无策略行时保持现状：清空全部策略（原逻辑）
        logger.info("清空策略")
        if dpi_xsa.isfile(fz_block_rulefile):
            logger.info(f"清空idc_fz策略：{fz_block_rulefile}")
            dpi_xsa.marex_policy_update(policy=[], path=fz_block_rulefile)
        for policyfile in action2policyfile.values():
            dpi_xsa.marex_policy_update(policy=[], path=policyfile)
```

- [ ] **Step 3: 替换发包段（原 302-315）**

找到：

```python
    pcaps_tmp = list()
    for case_name, case in cases.items():
        if not case[0]["用例名"] or (case[0]["执行状态"] and int(case[0]["执行状态"])) != 1:
            continue

        # 发包
        if case[0]["pcap"]:
            path_flag = "/" if config["pcap_path"].startswith("/") else "\\"
            pcaps = "\n".join(list(
                map(lambda x: config["pcap_path"].rstrip(path_flag) + path_flag + x.lstrip(path_flag),
                    case[0]["pcap"].split())))
            if path_flag == "\\":
                pcaps = pcaps.replace("/", path_flag)
            pcaps_tmp.append(pcaps)
```

替换为：

```python
    pcaps_tmp = extract_pcaps(cases, config["pcap_path"])
```

- [ ] **Step 4: 验证语法 + 人工验证说明**

Run: `cd E:/PycharmProjects/dpiAutoExcel && python -m py_compile business/log_active.py && python -m pytest tests/test_policy_deploy.py -v`
Expected: 编译无输出（成功）；pytest 11 passed。

设备验证（需真实 DPI 环境，实现者按需执行）：`python main.py -f 用例_移动_1070.xlsx -s actdomain发包`，确认：
1. 日志出现"策略聚合结果"含 eu_policy.rule 与 fz_block.rule；
2. 5b/5d 的 wait_until 全部通过（无超时 RuntimeError）；
3. active log XML 的 `block`/`topDomainflag`/`topDomain` 与 exp 比对通过。

- [ ] **Step 5: Commit**

```bash
git add business/log_active.py
git commit -m "feat: log_active 接入 policy_deploy 公共模块，发包前下发监测+封堵策略"
```

---

### Task 7: 用例文件更新（active log 用例加策略列）

**Files:**
- Modify: `用例_移动_1070.xlsx`（actdomain发包 sheet 增加 策略ID/策略类型/策略 三列，配置 sheet 增加 `ip_sip`/`ip_dip`/`block_host`/`block_url`）
- 无代码改动、无单测

**Interfaces:**
- Consumes: Task 6 的列名约定（`策略ID`/`策略类型`/`策略`、配置项 `ip_sip`/`ip_dip`/`block_host`/`block_url`）

- [ ] **Step 1: 打开用例文件，actdomain发包 sheet 增加三列**

用 Excel 打开 `用例_移动_1070.xlsx`：
1. 在 actdomain发包 sheet 表头行追加三列：`策略ID`、`策略类型`、`策略`（放在 `pcap` 列之后）；
2. 为需要覆盖 block 字段的用例行填写（参考 spec 2.2 示例）：
   - 监测行：策略类型=监测，策略=marex-full 格式（与 pcap 流量 IP 匹配），策略ID 填该策略的 commandId；
   - 封堵行：策略类型=反诈封堵(域名)，策略=fz_block 管道格式（fields[4]=9/8/2/1 与 pcap 流量匹配），策略ID 同 commandId。
3. 期望值行（exp_*）保持不变。

- [ ] **Step 2: 配置 sheet 增加四项**

配置 sheet 增加：
- `ip_sip` = pcap 流量的源 IP（如 `10.0.0.1`）
- `ip_dip` = pcap 流量的目的 IP（如 `20.1.1.52`）
- `block_host` = 封堵域名对应 IP:port（如 `20.1.1.52:80`）
- `block_url` = 封堵 URL 路径（如 `20.1.1.52:80/`）

- [ ] **Step 3: 设备验证**

Run: `python main.py -f 用例_移动_1070.xlsx -s actdomain发包`
Expected: 全部用例通过，active log XML 的 block/topDomainflag/topDomain 与 exp 比对成功。

- [ ] **Step 4: Commit**

```bash
git add 用例_移动_1070.xlsx
git commit -m "test: active log 用例增加策略ID/策略类型/策略列与配置项"
```

---

## Self-Review

**1. Spec coverage（逐节对照）：**
- spec 2.1 三独立提取 → Task 3（策略）、Task 5（pcap）、期望日志沿用现有 casename2exp_log ✅
- spec 2.2 用例示例 → Task 7 ✅
- spec 三 注册表 → Task 1 ✅
- spec 四 阶段0~6 → Task 1-6（阶段0/1/6 沿现有代码）✅
- spec 五 pcap → Task 5 ✅
- spec 六 6.1/6.2 替换 → Task 2 ✅；6.1b/6.3/6.4 迁移预留，不在本计划 ✅
- spec 七 聚合 → Task 3 ✅
- spec 八 四阶段+确认项 → Task 4 ✅
- spec 九 决策 → Task 4（adms 统计）、Task 6（无依赖顺序）✅；oversea 偏移本次不触发（无 vpn_block）✅
- spec 十 实现范围 → Task 1 注册表只填两类 ✅

**2. Placeholder scan:** 无 TBD/TODO；每步含实际代码；测试均为完整代码。✅

**3. Type consistency:** `extract_policies -> list[(str,str,str)]`、`aggregate_policies -> {rule_file: {policies:[bytes], action, stat, md5check}}`、`deploy_policies(agg, dpi_xsa, stat_dpi_xsa)`、`extract_pcaps -> list[str]`、`substitute_policy -> str`，Task 3/4/6 间引用一致。✅
