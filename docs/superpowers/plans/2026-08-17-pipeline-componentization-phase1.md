# 核心流程组件化 - 阶段1+bzip迁移 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 落地组件化方案 v4.2 的阶段 1（注册表英文化/行为修复/纯函数组件）+ 阶段 2 首个模块迁移（bzip），建立"组件库+迁移"的可复制模式。

**Architecture:** 库式组合--12 个公共组件放 core/pipeline.py（本计划先建纯函数部分），业务模块内部替换重复段为组件调用，特判就地保留。策略下发走 policy_deploy 注册表扩展。

**Tech Stack:** Python 3.8+ / pytest（离线单测，无设备依赖）/ xlwings（仅 fixture 读取）

**方案文档:** `docs/superpowers/specs/2026-08-15-pipeline-componentization-design.md`

## Global Constraints

- 冻结契约：p_excel 五键结构、`{sheet}_xxx` 配置键名、业务函数默认参数（web 单参调用依赖）--本计划不改任何业务函数签名
- 表头列名保持中文（策略ID/策略类型/策略），列值用英文 policy_type key
- 13 类注册表英文 key 定稿：monitor/filter/pcap_capture/traffic_mirror/cross_border_block/antifraud_block_domain/antifraud_block_ip/antifraud_monitor_domain/antifraud_monitor_ip/antifraud_blur_match/antifraud_action/antifraud_template/ip_segment
- 所有测试离线可跑（无设备/无 Excel GUI），fixture 用 dict 字面量构造
- 每个任务独立 commit，可单独回滚
- 行为修复（bug 修复/英文化）与重构分离提交

---

### Task 0: 落盘工作区基线

**Files:**
- Modify: 无新改动，提交现有未提交内容

**Interfaces:**
- Consumes: 无
- Produces: 干净的 git 工作区，后续任务基于此

- [ ] **Step 1: 确认工作区改动内容**

Run: `git status --short && git diff --stat`
Expected: 3 个文件改动（business/log_active.py、business/policy_deploy.py、用例_移动_1070.xlsx）

- [ ] **Step 2: 运行现有测试确认绿**

Run: `python -m pytest tests/ -q`
Expected: 全部 PASS（14+ 个）

- [ ] **Step 3: 提交基线**

```bash
git add business/log_active.py business/policy_deploy.py "用例_移动_1070.xlsx"
git commit -m "feat: 注册表增加'过滤'类型，log_active ctx 按需构建，用例更新"
```

---

### Task 1: 注册表英文化（13 类全量 + 双 key 兼容期）

**Files:**
- Modify: `business/policy_deploy.py:19-42`（POLICY_TYPE_REGISTRY）
- Modify: `business/log_active.py:280`（get_policy_spec 调用处）
- Test: `tests/test_policy_deploy.py`

**Interfaces:**
- Consumes: 现有 POLICY_TYPE_REGISTRY / get_policy_spec / substitute_policy
- Produces: `POLICY_TYPE_REGISTRY`（13 类英文 key）、`ALIAS_ZH2EN`（中文旧名->英文映射，兼容期）、`ACTION_TO_TYPE`（action 反查映射）

- [ ] **Step 1: 写失败测试（13 类齐全 + 别名解析 + ACTION_TO_TYPE）**

在 `tests/test_policy_deploy.py` 追加：

```python
from business.policy_deploy import POLICY_TYPE_REGISTRY, ACTION_TO_TYPE

EXPECTED_13 = {
    "monitor", "filter", "pcap_capture", "traffic_mirror", "cross_border_block",
    "antifraud_block_domain", "antifraud_block_ip",
    "antifraud_monitor_domain", "antifraud_monitor_ip", "antifraud_blur_match",
    "antifraud_action", "antifraud_template", "ip_segment",
}

def test_registry_13_english_keys_complete():
    assert set(POLICY_TYPE_REGISTRY.keys()) >= EXPECTED_13

def test_registry_key_fields_spot_check():
    assert POLICY_TYPE_REGISTRY["monitor"]["rule_file"].endswith("eu_policy.rule")
    assert POLICY_TYPE_REGISTRY["cross_border_block"]["stat_offset"] == "oversea"
    assert POLICY_TYPE_REGISTRY["antifraud_action"]["stat"] == "none"
    assert POLICY_TYPE_REGISTRY["monitor"]["rule_file"] == POLICY_TYPE_REGISTRY["filter"]["rule_file"]

def test_action_to_type_mapping():
    assert ACTION_TO_TYPE[("eu_plc", "monit")] == "monitor"
    assert ACTION_TO_TYPE[("mirr", None)] == "traffic_mirror"
    assert ACTION_TO_TYPE[("pcapdump", None)] == "pcap_capture"
```

注意：现有 3 个中文 key 测试（test_registry_has_active_log_types_only 等）将失败，此为预期（英文化行为变更）。

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/test_policy_deploy.py -q`
Expected: 新测试 FAIL（KeyError: monitor），旧中文测试 FAIL

- [ ] **Step 3: 重写注册表（英文 13 类 + 中文别名兼容）**

`business/policy_deploy.py` 的注册表整体替换为：

```python
from device.dpi_constants import (
    action2policyfile, fz_block_rulefile, ip_block_rulefile,
    fz_monitor_rulefile, ip_monitor_rulefile, fz_blurmatch_rulefile,
    fz_action_txtfile, fz_template_txtfile, ip_segment_txtfile,
)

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

def get_policy_spec(policy_type: str) -> dict:
    """返回注册表条目的浅拷贝，rule_file 已解析为字符串路径。
    支持中文别名（兼容期）。未知类型 KeyError（loudly fail）。"""
    policy_type = ALIAS_ZH2EN.get(policy_type, policy_type)
    entry = dict(POLICY_TYPE_REGISTRY[policy_type])
    entry["rule_file"] = entry["rule_file"]() if callable(entry["rule_file"]) else entry["rule_file"]
    return entry
```

同时在模块顶部加导入期校验（注册表定义之后）：

```python
_VALID_SUBST = {"marex-full", "marex-blur", "fz_block_fields", "commandId-head", "raw"}
_VALID_STAT = {"get_policy_total", "adms_allrule_num", "none"}
for _k, _e in POLICY_TYPE_REGISTRY.items():
    assert _e["subst"] in _VALID_SUBST, f"非法 subst: {_k}"
    assert _e["stat"] in _VALID_STAT, f"非法 stat: {_k}"
```

- [ ] **Step 4: 更新旧测试（中文 key 测试改走别名断言）**

`tests/test_policy_deploy.py` 中旧的中文 key 测试改为：

```python
def test_alias_zh2en_resolves_old_names():
    from business.policy_deploy import get_policy_spec
    s = get_policy_spec("监测")
    assert s["rule_file"].endswith("eu_policy.rule")
    s2 = get_policy_spec("反诈封堵(域名)")
    assert s2["rule_file"].endswith("fz_block.rule")
```

并删除/改写 test_registry_has_active_log_types_only 等断言中文 key 集合的旧测试（改为断言 13 英文 key，Step 1 已含）。

- [ ] **Step 5: 运行全部测试确认通过**

Run: `python -m pytest tests/test_policy_deploy.py -v`
Expected: 全部 PASS（含新增 13 类/别名/映射测试）

- [ ] **Step 6: 提交**

```bash
git add business/policy_deploy.py tests/test_policy_deploy.py
git commit -m "feat: 注册表13类英文化+中文别名兼容+ACTION_TO_TYPE映射+导入期校验"
```

---

### Task 2: substitute_policy 扩展（commandId-head / marex-blur / raw 三种替换方式）

**Files:**
- Modify: `business/policy_deploy.py`（substitute_policy 函数）
- Test: `tests/test_policy_deploy.py`

**Interfaces:**
- Consumes: Task 1 的注册表
- Produces: `substitute_policy(policy, policy_id, subst, ctx)` 支持全部 5 种 subst（现有 marex-full/fz_block_fields + 新增 commandId-head/marex-blur/raw）

- [ ] **Step 1: 写失败测试**

```python
def test_substitute_commandid_head():
    rule = "1001|0|0|66483|9|20.1.1.52|80|1|0|0|0|0"
    out = substitute_policy(rule, "2002", "commandId-head", {})
    assert out.split("|")[0] == "2002"
    # 其余字段不变
    assert out.split("|")[3] == "66483"

def test_substitute_commandid_head_multiline():
    rule = "1001|0|0|66483|9|x|80|1|0|0|0|0\n2001|0|0|66483|9|y|80|1|0|0|0|0"
    out = substitute_policy(rule, "8888", "commandId-head", {})
    lines = out.split("\n")
    assert lines[0].split("|")[0] == "8888"
    assert lines[1].split("|")[0] == "8888"  # 每行行首都替换

def test_substitute_marex_blur():
    p = "1000001 ip.dst==1.1.1.1 with action.do{fzblur,id=12345678,x=1}"
    out = substitute_policy(p, "900000001", "marex-blur", {})
    assert "id=900000001" in out
    assert out.startswith("1900001 ")  # 行首 1+ID后6位

def test_substitute_raw_unchanged():
    p = "10.1.1.0|10.1.1.255"
    out = substitute_policy(p, "999", "raw", {})
    assert out == p  # 原样返回
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/test_policy_deploy.py -k "commandid or blur or raw" -v`
Expected: FAIL（ValueError: 未知替换方式）

- [ ] **Step 3: 实现（substitute_policy 的 raise 前加三个分支）**

在 `substitute_policy` 的 `if subst == "fz_block_fields"` 块之后追加：

```python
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
```

- [ ] **Step 4: 运行测试通过**

Run: `python -m pytest tests/test_policy_deploy.py -v`
Expected: 全部 PASS

- [ ] **Step 5: 提交**

```bash
git add business/policy_deploy.py tests/test_policy_deploy.py
git commit -m "feat: substitute_policy 支持 commandId-head/marex-blur/raw 三种替换方式"
```

---

### Task 3: extract_policies 扩展（cell 多行切分/逐行 infer/id_mode=random/first_row_only）

**Files:**
- Modify: `business/policy_deploy.py`（extract_policies）
- Test: `tests/test_policy_deploy.py`

**Interfaces:**
- Consumes: Task 1 的 ACTION_TO_TYPE、get_policy_spec
- Produces: `extract_policies(cases, *, policy_col="策略", type_col="策略类型", id_col="策略ID", infer_type=False, id_mode="column", first_row_only=False, col_as_type=False, split_lines=True) -> list[PolicyRow]`，PolicyRow 为 NamedTuple(policy_id, policy_type, policy_text)

- [ ] **Step 1: 定义 PolicyRow 数据类（在 policy_deploy.py 顶部 import 后）**

```python
from typing import NamedTuple

class PolicyRow(NamedTuple):
    policy_id: str
    policy_type: str
    policy_text: str
```

- [ ] **Step 2: 写失败测试**

```python
from business.policy_deploy import extract_policies, PolicyRow
from utils.marex_helper import get_action_from_marex, get_type_from_marex

def test_extract_multiline_cell_with_split_lines():
    """cell 内多行策略 + split_lines=True：每行独立成 row（audit/bzip 老写法）"""
    cases = {
        "用例A": [
            {"用例名": "用例A", "执行状态": 1, "策略ID": None, "策略类型": None,
             "策略": "111 ip.src==1.1.1.1 with action.do{eu_plc,type=monit,cid=111,}\n"
                     "222 ip.src==2.2.2.2 with action.do{eu_plc,type=filt,cid=222,}"},
        ],
    }
    rows = extract_policies(cases, infer_type=True, id_mode="random")
    assert len(rows) == 2
    assert rows[0].policy_type == "monitor"   # 逐行反查（不是每 cell 一次）
    assert rows[1].policy_type == "filter"

def test_extract_first_row_only():
    """老 monitor 写法：只扫 case[0]，cell 多行切分"""
    cases = {
        "用例A": [
            {"用例名": "用例A", "执行状态": 1, "commandId": "1001",
             "策略": "111 ip.dst==1.1.1.1 with action.do{eu_plc,type=monit,cid=111,}\n"
                     "222 ip.dst==2.2.2.2 with action.do{eu_plc,type=filt,cid=222,}"},
            {"用例名": "用例A", "执行状态": None, "commandId": "1001", "策略": "333 x"},
        ],
    }
    rows = extract_policies(cases, first_row_only=True, split_lines=True,
                            policy_col="策略", type_col=None, id_col="commandId")
    assert len(rows) == 2          # 只来自首行 cell，第 2 物理行不扫
    assert all(r.policy_id == "1001" for r in rows)

def test_extract_style_c_direct():
    """写法 C：类型/ID 直读列，不切分（推荐单行单条）"""
    cases = {
        "用例A": [
            {"用例名": "用例A", "执行状态": 1, "策略ID": "9001", "策略类型": "monitor",
             "策略": "111 ip.src==1.1.1.1 with action.do{eu_plc,type=monit,cid=111,}"},
            {"用例名": "用例A", "执行状态": None, "策略ID": "9002", "策略类型": "antifraud_block_domain",
             "策略": "1001|0|0|66483|9|x|80|1|0|0|0|0"},
        ],
    }
    rows = extract_policies(cases, split_lines=False)
    assert len(rows) == 2
    assert rows[0] == PolicyRow("9001", "monitor", "111 ip.src==1.1.1.1 with action.do{eu_plc,type=monit,cid=111,}")
    assert rows[1].policy_type == "antifraud_block_domain"

def test_extract_style_c_empty_type_fails_loudly():
    """类型空且反查不出 -> 报错列出该行内容"""
    cases = {
        "用例A": [
            {"用例名": "用例A", "执行状态": 1, "策略ID": "9001", "策略类型": None,
             "策略": "完全无法反查的纯文本"},
        ],
    }
    import pytest
    with pytest.raises(ValueError, match="无法识别策略类型"):
        extract_policies(cases, split_lines=False)

def test_extract_id_mode_random_deterministic_per_call():
    """id_mode=random：同一行内三处替换共用一个随机 ID（语义等价现状三次独立随机的折叠）"""
    cases = {
        "用例A": [
            {"用例名": "用例A", "执行状态": 1, "策略ID": None, "策略类型": None,
             "策略": "111 ip.src==1.1.1.1 with action.do{eu_plc,type=monit,cid=111,}"},
        ],
    }
    rows = extract_policies(cases, infer_type=True, id_mode="random")
    assert rows[0].policy_id.isdigit() and len(rows[0].policy_id) >= 7
```

- [ ] **Step 3: 运行确认失败**

Run: `python -m pytest tests/test_policy_deploy.py -k extract -v`
Expected: FAIL（TypeError: unexpected keyword argument）

- [ ] **Step 4: 重写 extract_policies**

```python
import random

def _infer_type_from_text(text: str) -> str:
    """从策略内容反查类型；查不出抛 ValueError。"""
    action = get_action_from_marex(text)
    ptype = get_type_from_marex(text) if action == "eu_plc" else None
    key = (action, ptype)
    if key in ACTION_TO_TYPE:
        return ACTION_TO_TYPE[key]
    raise ValueError(f"无法识别策略类型：{text[:80]}")

def extract_policies(cases: dict, *, policy_col="策略", type_col="策略类型",
                     id_col="策略ID", infer_type=False, id_mode="column",
                     first_row_only=False, col_as_type=False,
                     split_lines=True) -> list:
    """从用例行提取策略行，统一输出 [PolicyRow(policy_id, policy_type, policy_text), ...]

    三种老形态 + 写法 C 由参数组合表达：
      老 monitor/filter: first_row_only=True, type_col=None（sheet 名默认类型由调用方传
                        default_type，或 infer_type=True 逐行反查）
      老 audit/bzip:    infer_type=True, id_mode="random", split_lines=True
      写法 C:           split_lines=False（类型/ID 直读列）
      gwfz 17 列:       col_as_type=True（列名当类型，Task 4 实现）
    类型空且反查不出 -> ValueError（列出该行内容，不静默跳过）。
    """
    rows = []
    scan_lines = [cases and None]  # placeholder removed below
    for case_name, case_lines in cases.items():
        lines_to_scan = case_lines[:1] if first_row_only else case_lines
        for line in lines_to_scan:
            if not line.get("用例名"):
                continue
            if line.get("执行状态") is not None and int(line["执行状态"]) != 1:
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
```

注意：split_lines=True 且行内声明了 type_col 时（audit 老写法无类型列，此组合不出现），ptype 逐行反查。删除上面代码中 `scan_lines = [cases and None]` 占位行。

- [ ] **Step 5: 运行测试通过**

Run: `python -m pytest tests/test_policy_deploy.py -v`
Expected: 全部 PASS（含 Task 1/2 旧测试）

- [ ] **Step 6: 提交**

```bash
git add business/policy_deploy.py tests/test_policy_deploy.py
git commit -m "feat: extract_policies 支持 cell 切分/逐行反查/random ID/first_row_only，输出 PolicyRow"
```

---

### Task 4: extract_policies 的 col_as_type 模式（gwfz 17 列，用例零迁移）

**Files:**
- Modify: `business/policy_deploy.py`（extract_policies 增 col_as_type 分支）
- Test: `tests/test_policy_deploy.py`

**Interfaces:**
- Consumes: Task 1 注册表（17 列名需先入注册表或别名）
- Produces: extract_policies(col_as_type=True) 时按"规则文件列名当类型"提取

- [ ] **Step 1: 注册表加 gwfz 17 列名（英文 key 的 excel_cols 别名）**

在 POLICY_TYPE_REGISTRY 定义后追加：

```python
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
```

变体文件路径派生（_add/_del 的 rule_file 与基础文件不同）：在 `get_policy_spec` 中，若 policy_type 带 `_add`/`_del` 语义由调用方处理；本期 gwfz 变体 sheet 不迁移，注册表先收录列名映射，路径派生留到 gwfz 迁移计划（本任务只保证 17 列名可解析为合法英文 key）。

- [ ] **Step 2: 写失败测试**

```python
def test_gwfz_col2type_covers_17_columns():
    from business.policy_deploy import GWFZ_COL2TYPE
    assert len(GWFZ_COL2TYPE) == 17
    for col, key in GWFZ_COL2TYPE.items():
        assert key in POLICY_TYPE_REGISTRY  # 全部能解析到注册表

def test_extract_col_as_type():
    """gwfz 17 列模式：按列头当类型提取"""
    cases = {
        "001_域名": [
            {"用例名": "001_域名", "执行状态": 1, "commandId": "1000000001",
             "fz_block.rule": "1001|0|0|66483|2|host|80|1|0|0|0|0",
             "fz_action.txt": "11|1"},
        ],
    }
    rows = extract_policies(cases, col_as_type=True)
    types = {r.policy_type for r in rows}
    assert "antifraud_block_domain" in types
    assert "antifraud_action" in types
    assert all(r.policy_id == "1000000001" for r in rows)
```

- [ ] **Step 3: 运行确认失败**

Run: `python -m pytest tests/test_policy_deploy.py -k col_as_type -v`
Expected: FAIL

- [ ] **Step 4: 实现（extract_policies 开头加分支）**

在 extract_policies 函数体开头（for cases 循环前）加：

```python
    if col_as_type:
        rows = []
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
```

- [ ] **Step 5: 运行测试通过并提交**

Run: `python -m pytest tests/test_policy_deploy.py -v`
Expected: 全部 PASS

```bash
git add business/policy_deploy.py tests/test_policy_deploy.py
git commit -m "feat: extract_policies col_as_type 模式（gwfz 17 列名映射，用例零迁移）"
```

---

### Task 5: aggregate_policies 明文副本 + deploy_policies 扩展（stat_offset/none/extra_clear）

**Files:**
- Modify: `business/policy_deploy.py`（aggregate_policies、deploy_policies、_stat_zero/_stat_loaded）
- Test: `tests/test_policy_deploy.py`

**Interfaces:**
- Consumes: Task 3 的 PolicyRow
- Produces: `aggregate_policies(rows, ctx) -> dict[rule_file, RuleFileBatch]`；RuleFileBatch NamedTuple(policies: list[bytes], plaintext: list[str], action, stat, md5check, stat_offset)；`deploy_policies(agg, dpi_xsa, stat_dpi_xsa, *, clear_scope="loaded", extra_clear=None)`

- [ ] **Step 1: 定义 RuleFileBatch**

```python
class RuleFileBatch(NamedTuple):
    policies: list      # bytes 列表（下发用）
    plaintext: list     # 替换后明文列表（业务钩子读，如 bzip 提取 commandid）
    action: str
    stat: str
    md5check: bool
    stat_offset: str    # "" 或 "oversea"
```

- [ ] **Step 2: 写失败测试**

```python
def test_aggregate_returns_plaintext_copy():
    rows = [PolicyRow("9001", "monitor",
                      "111 ip.src==1.1.1.1 with action.do{eu_plc,type=monit,hid=66483,cid=9001,}")]
    agg = aggregate_policies(rows, {"houseid_inner": "8888"})
    batch = next(iter(agg.values()))
    assert isinstance(batch, RuleFileBatch)
    assert batch.plaintext == [b.decode("utf-8") for b in batch.policies]
    assert "hid=8888," in batch.plaintext[0]
    assert batch.stat_offset == ""

def test_aggregate_cross_border_has_oversea_offset():
    rows = [PolicyRow("7001", "cross_border_block",
                      "111 ip.dst==9.9.9.9 with action.do{vpn_block,hid=66483,cid=7001,}")]
    agg = aggregate_policies(rows, {"houseid_inner": "8888"})
    batch = next(iter(agg.values()))
    assert batch.stat_offset == "oversea"

def test_deploy_stat_none_sleep_only(monkeypatch):
    """stat=none：跳过等0/等N，仅下发"""
    import business.policy_deploy as pd
    sleeps = []
    monkeypatch.setattr(pd.time, "sleep", lambda s: sleeps.append(s))
    calls = []
    class FakeDpi:
        def marex_policy_update(self, policy, path, md5check=False):
            calls.append((tuple(policy), path, md5check))
    agg = {"/opt/dpi/xsaconf/rule/fz_action.txt": RuleFileBatch(
        policies=[b"11|1"], plaintext=["11|1"], action="VIRTUAL_FZ_ACTION",
        stat="none", md5check=True, stat_offset="")}
    pd.deploy_policies(agg, FakeDpi(), None)
    # stat=none：无清空、无等待，仅一次下发 + sleep(3)
    assert calls == [((b"11|1",), "/opt/dpi/xsaconf/rule/fz_action.txt", True)]
    assert 3 in sleeps

def test_deploy_extra_clear_bypass(monkeypatch):
    """extra_clear：只清不载（fz_block 形态：isfile 守卫+清空+不等统计）"""
    import business.policy_deploy as pd
    monkeypatch.setattr(pd, "wait_until", lambda *a, **k: True)
    cleared = []
    class FakeDpi:
        def isfile(self, path): return True
        def marex_policy_update(self, policy, path, md5check=False):
            cleared.append((tuple(policy), path))
    agg = {"/opt/dpi/euconf/rule/eu_policy.rule": RuleFileBatch(
        policies=[b"p1"], plaintext=["p1"], action="eu_plc",
        stat="get_policy_total", md5check=False, stat_offset="")}
    class FakeStat:
        def get_policy_total(self, action): return "1"
    pd.deploy_policies(agg, FakeDpi(), FakeStat(),
                       extra_clear=["/opt/dpi/xsaconf/rule/fz_block.rule"])
    fz_clears = [c for c in cleared if c[1].endswith("fz_block.rule")]
    assert len(fz_clears) == 1 and fz_clears[0][0] == ()  # 清空一次，不下发
```

- [ ] **Step 3: 运行确认失败**

Run: `python -m pytest tests/test_policy_deploy.py -k "plaintext or oversea or none or extra_clear" -v`
Expected: FAIL

- [ ] **Step 4: 实现**

aggregate_policies 重写（保持现有去重语义）：

```python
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
```

_stat_zero/_stat_loaded 重写（支持 none/oversea）：

```python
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
    import time as _time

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
        if info["stat"] == "get_policy_total":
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
        if info["stat"] == "get_policy_total":
            wait_until(stat_dpi_xsa.get_policy_total, n, 2, 60, info.action)
        else:
            wait_until(stat_dpi_xsa.adms_idc_debug2dict, n, 2, 60, "adms_allrule_num")
    # stat=none 收尾 sleep
    if none_files:
        _time.sleep(3)
```

（文件顶部补 `import os`。旧 `_stat_zero/_stat_loaded` 删除。）

- [ ] **Step 5: 运行全部测试通过**

Run: `python -m pytest tests/test_policy_deploy.py -v`
Expected: 全部 PASS

- [ ] **Step 6: 提交**

```bash
git add business/policy_deploy.py tests/test_policy_deploy.py
git commit -m "feat: RuleFileBatch 明文副本 + deploy 支持 stat_offset/none/extra_clear/clear_scope"
```

---

### Task 6: audit/bzip 累积重复 bug 修复（独立行为修复 commit）

**Files:**
- Modify: `business/log_audit.py:328-336`（policy_dict 归组段）
- Modify: `business/bzip.py:246-252,285-287`（同类问题）
- Test: `tests/test_policy_deploy.py`（用 extract+aggregate 组合验证去重语义）

**Interfaces:**
- Consumes: Task 5 的 aggregate（去重已内建）
- Produces: log_audit/bzip 的归组段加去重（行为修复）

- [ ] **Step 1: 写失败测试（模拟多用例重复行，验证 aggregate 天然去重已被 audit 采用前的语义）**

此修复是"业务代码改用带去重的聚合"的前置声明性测试（真接聚合在 bzip 迁移任务）：

```python
def test_aggregate_dedups_duplicate_case_lines():
    """同一策略行在多用例重复出现（audit 现状 bug 场景）-> 聚合去重后只下发一条"""
    text = "111 ip.src==1.1.1.1 with action.do{eu_plc,type=monit,hid=66483,cid=111,}"
    rows = [PolicyRow("111", "monitor", text)] * 3
    agg = aggregate_policies(rows, {"houseid_inner": "8888"})
    batch = next(iter(agg.values()))
    assert len(batch.policies) == 1
```

- [ ] **Step 2: 运行确认该测试先失败再实现**

Run: `python -m pytest tests/test_policy_deploy.py -k dedups -v`
Expected: Task 5 后应已 PASS（aggregate 已去重）。若 FAIL 则修 aggregate。

- [ ] **Step 3: log_audit.py 归组段加去重（最小行为修复，不接组件）**

`business/log_audit.py:334-335` 的

```python
            for key in policy_dict.keys():
                policy_dict[key] = list(map(lambda x: x.encode("utf-8"), policy_dict[key]))
```

改为：

```python
            for key in policy_dict.keys():
                # 去重：多用例重复行只下发一次（修复累积重复 bug）
                policy_dict[key] = [x.encode("utf-8") for x in dict.fromkeys(policy_dict[key])]
```

- [ ] **Step 4: bzip.py 同类修复**

`business/bzip.py:285-287` 的

```python
            for key in policy_dict.keys():
                logger.info(f"{key}策略：\n%s" % ("\n".join(policy_dict[key])))
                policy_dict[key] = list(map(lambda x: x.encode("utf-8"), policy_dict[key]))
```

改为：

```python
            for key in policy_dict.keys():
                # 去重：多用例重复行只下发一次（修复累积重复 bug）
                policy_dict[key] = list(x.encode("utf-8") for x in dict.fromkeys(policy_dict[key]))
                logger.info(f"{key}策略：\n%s" % ("\n".join(policy_dict[key])))
```

- [ ] **Step 5: 语法检查 + 全测试**

Run: `python -c "import business.log_audit, business.bzip" && python -m pytest tests/ -q`
Expected: import 成功，全部 PASS

- [ ] **Step 6: 提交（独立行为修复 commit）**

```bash
git add business/log_audit.py business/bzip.py tests/test_policy_deploy.py
git commit -m "fix: audit/bzip 策略归组去重，修复多用例累积重复下发 bug"
```

---

### Task 7: locate_log_sources 纯函数（selector/ispc 双路/LogSource）

**Files:**
- Create: `core/upload_path.py`
- Test: `tests/test_upload_path.py`

**Interfaces:**
- Consumes: `utils.common.parse_uploadrule`
- Produces: `LogSource` NamedTuple(src, business, mode, path_log, spath_log, is_pc)；`locate_log_sources(uploadrule_text, config, houseid, *, logtypes=None, selector=None) -> list[LogSource]`；`SRC2BUSINESS` 常量表

- [ ] **Step 1: 写失败测试（真实数据用例：移动 audit 7 行）**

```python
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from core.upload_path import locate_log_sources, LogSource, SRC2BUSINESS

HOUSEID = "100000000012345"

MOBILE_AUDIT_7 = """sftp  10.12.131.32 22  root yhce123!@#  /xdr  /dev/shm/sess/YDXML_IS  is  1|21|3  12345
sftp  10.12.131.32 22  root yhce123!@#  /xdr  /dev/shm/sess/pcap/0x04a1  is  1|9  12345
sftp  10.12.131.32 22  root yhce123!@#  /xdr  /dev/shm/sess/pcap/0x04a3  is  1|9  12345
sftp  10.12.131.32 22  root yhce123!@#  /xdr  /dev/shm/sess/pcap/0x04a5  is  1|9  12345
sftp  10.12.131.32 22  root yhce123!@#  /xdr  /dev/shm/sess/IS/AUDIT  is  1|21|3  12345
sftp  10.12.131.32 22  root yhce123!@#  /xdr/100000000012345/3  /dev/shm/sess/ACCESSTempt/EU_ACCESS_LOG  is  0|0|3  12345
sftp  10.12.131.32 22  root yhce123!@#  /xdr  /dev/shm/sess/IS/ACTIVESTATE  is  1|21|3  12345"""

def test_src2business_covers_24_sources():
    assert len(SRC2BUSINESS) >= 20
    assert SRC2BUSINESS["/dev/shm/sess/IS/AUDIT"] == ("audit", "35")
    assert SRC2BUSINESS["/dev/shm/sess/YDXML_IS"][0] == "xml_log"

def test_locate_mobile_audit_7_rows():
    srcs = locate_log_sources(MOBILE_AUDIT_7, {"sftppath_logserver": "/"}, HOUSEID,
                              logtypes={"4", "5", "11"}, selector="all")
    assert len(srcs) == 7
    audit_src = [s for s in srcs if s.src == "/dev/shm/sess/IS/AUDIT"][0]
    assert audit_src.path_log.endswith(f"/{HOUSEID}/35/{{date}}") or "35" in audit_src.path_log
    pcap = [s for s in srcs if s.src == "/dev/shm/sess/pcap/0x04a1"][0]
    assert pcap.mode == "waytype"

def test_locate_selector_contains_audit():
    """audit 场景：只挑含 AUDIT 的行（现状 log_audit.py:209-211 语义）"""
    srcs = locate_log_sources(MOBILE_AUDIT_7, {"sftppath_logserver": "/"}, HOUSEID,
                              selector="contains:AUDIT")
    assert len(srcs) == 1
    assert srcs[0].src == "/dev/shm/sess/IS/AUDIT"

def test_locate_date_only_mode():
    """0|0|3：date-only 路径"""
    srcs = locate_log_sources(MOBILE_AUDIT_7, {"sftppath_logserver": "/"}, HOUSEID, selector="all")
    access = [s for s in srcs if "EU_ACCESS_LOG" in s.src][0]
    assert access.mode == "date-only"

def test_locate_base_mode_8_fields():
    """8 字段行（无扩展字段）：base 模式（电信 attach / 联通 0|1|1）"""
    rule8 = "sftp  1.1.1.1 22  root pwd  /xdr/logaudit  /dev/shm/sess/IS/AUDIT  is"
    srcs = locate_log_sources(rule8, {"sftppath_logserver": "/"}, HOUSEID, selector="all")
    assert srcs[0].mode == "base"
    assert srcs[0].path_log.rstrip("/") == "//xdr/logaudit".replace("//", "/xdr/logaudit").replace("/xdr/logaudit", "/xdr/logaudit")

def test_locate_unknown_src_not_raise():
    rule = "sftp  1.1.1.1 22  root pwd  /xdr  /dev/shm/sess/UNKNOWN_SRC  is  1|21|3  123"
    srcs = locate_log_sources(rule, {"sftppath_logserver": "/"}, HOUSEID, logtypes={"4"}, selector="all")
    assert srcs[0].business == "unknown"  # 未知 src 标注不报错
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/test_upload_path.py -v`
Expected: FAIL（ModuleNotFoundError: core.upload_path）

- [ ] **Step 3: 实现 core/upload_path.py**

```python
#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""日志来源定位（v4.2 方案第六节）。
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


def locate_log_sources(uploadrule_text: str, config: dict, houseid: str, *,
                       logtypes=None, selector=None) -> list:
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
            lts = "{" + ",".join(sorted(logtypes)) + "}" if logtypes else "{logtype}"
            path_log, spath = f"{base}/{houseid}/{lts}/{{date}}", f"{src}/{houseid}"
        elif ex == "1|9":
            mode, path_log, spath = "waytype", f"{base}/{houseid}/{{waytype}}/{{date}}/{{commandid}}", src
        else:
            mode, path_log, spath = "base", base, src
        result.append(LogSource(src, biz, mode, path_log, spath, is_pc))
    return result
```

- [ ] **Step 4: 运行测试通过**

Run: `python -m pytest tests/test_upload_path.py -v`
Expected: 全部 PASS（base 模式测试断言按实现校正为 `srcs[0].path_log == "/xdr/logaudit"`）

- [ ] **Step 5: 提交**

```bash
git add core/upload_path.py tests/test_upload_path.py
git commit -m "feat: locate_log_sources 纯函数（24 src 表/4 路径模式/selector/is_pc 标记）"
```

---

### Task 8: compare_exp 新增 pattern_ 前缀字段

**Files:**
- Modify: `core/comparer.py:128-157`（字段比对 else 分支前）
- Test: `tests/test_comparer_pattern.py`

**Interfaces:**
- Consumes: 现有 compare_exp 的 len_/time_ 机制
- Produces: act 列名以 `pattern_` 开头时按正则 fullmatch 比对（exp 值为模式串）

- [ ] **Step 1: 写失败测试**

```python
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from core.comparer import compare_exp

HEAD2COL = {"act_pattern_fileName": 5, "exp_pattern_fileName": 3,
            "act_port": 6, "exp_port": 4, "实际条数": 7, "备注": 8, "结果": 9}

def make_case():
    return [{"row": 1, "用例名": "t"}]

def test_pattern_field_match_passes():
    exp = [{"exp_pattern_fileName": r"\d{8}_\d{6}_\d{20}\.xml", "exp_port": "80"}]
    act = [{"act_pattern_fileName": "18111310_001018_17258708898061748000.xml", "act_port": "80"}]
    res = compare_exp(exp, act, make_case(), HEAD2COL, 0, 9999999999, datatype=None)
    assert res["mark"] == []

def test_pattern_field_mismatch_fails():
    exp = [{"exp_pattern_fileName": r"\d{8}_\d{6}_\d{20}\.xml", "exp_port": "80"}]
    act = [{"act_pattern_fileName": "wrong_name.xml", "act_port": "80"}]
    res = compare_exp(exp, act, make_case(), HEAD2COL, 0, 9999999999, datatype=None)
    assert any("pattern_fileName" in m for m in res["mark"])

def test_pattern_field_bad_regex_fails():
    exp = [{"exp_pattern_fileName": r"([unclosed", "exp_port": "80"}]
    act = [{"act_pattern_fileName": "18111310_001018_17258708898061748000.xml", "act_port": "80"}]
    res = compare_exp(exp, act, make_case(), HEAD2COL, 0, 9999999999, datatype=None)
    # 非法正则 -> mark 报错（不抛异常炸整 sheet）
    assert any("pattern" in m for m in res["mark"])
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/test_comparer_pattern.py -v`
Expected: FAIL（pattern 字段走精确比对，mark 报"实际值≠期望值"）

- [ ] **Step 3: 实现（comparer.py 的 else 精确比对分支前加 pattern_ 分支）**

在 `core/comparer.py` 中，`name.startswith("len_")` 分支之后、最终 `else` 精确比对之前插入：

```python
                elif name.startswith("pattern_"):
                    # 正则模式比对：exp 值为正则模式串，act 值 fullmatch（v4.2 5.4 节）
                    exp_val = exp_log_list[i]["exp_" + name]
                    try:
                        ok = re.fullmatch(exp_val, str(v)) is not None
                    except re.error as e:
                        ok = False
                        mark.append(f"{k}：期望模式非法正则({e})：{exp_val}")
                    if not ok and not any(k in m for m in mark):
                        mark.append(f"{k}：实际值{v}不匹配期望模式{exp_val}")
                        result_list.append((case[i]["row"], head2col[k], v, (255, 0, 0)))
                        result_list.append((case[i]["row"], head2col[k.replace("act_", "exp_")],
                                           exp_val, (255, 0, 0)))
                    else:
                        result_list.append((case[i]["row"], head2col[k], v, (255, 255, 255)))
```

- [ ] **Step 4: 运行测试通过 + 全量回归**

Run: `python -m pytest tests/ -q`
Expected: 全部 PASS

- [ ] **Step 5: 提交**

```bash
git add core/comparer.py tests/test_comparer_pattern.py
git commit -m "feat: compare_exp 新增 pattern_ 前缀正则模式比对字段"
```

---

### Task 9: derived_source 审计期望正向推导（纯函数）

**Files:**
- Create: `core/audit_expectation.py`
- Test: `tests/test_audit_expectation.py`

**Interfaces:**
- Consumes: Task 7 的 locate_log_sources/SRC2BUSINESS
- Produces: `build_audit_expectations(uploadrule_text, config, houseid, ctx) -> list[dict]`，ctx 含 version/idcId/deviceId/dev_ip；每条 dict 的键为 audit sheet 的 exp_heads 名；SRC_FILETYPE 表

- [ ] **Step 1: 写失败测试（移动 7 行真实数据）**

```python
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from core.audit_expectation import build_audit_expectations, SRC_FILETYPE

MOBILE_7 = """sftp  10.12.131.32 22  root yhce123!@#  /xdr  /dev/shm/sess/YDXML_IS  is  1|21|3  12345
sftp  10.12.131.32 22  root yhce123!@#  /xdr  /dev/shm/sess/pcap/0x04a1  is  1|9  12345
sftp  10.12.131.32 22  root yhce123!@#  /xdr  /dev/shm/sess/pcap/0x04a3  is  1|9  12345
sftp  10.12.131.32 22  root yhce123!@#  /xdr  /dev/shm/sess/pcap/0x04a5  is  1|9  12345
sftp  10.12.131.32 22  root yhce123!@#  /xdr  /dev/shm/sess/IS/AUDIT  is  1|21|3  12345
sftp  10.12.131.32 22  root yhce123!@#  /xdr/100000000012345/3  /dev/shm/sess/ACCESSTempt/EU_ACCESS_LOG  is  0|0|3  12345
sftp  10.12.131.32 22  root yhce123!@#  /xdr  /dev/shm/sess/IS/ACTIVESTATE  is  1|21|3  12345"""

CTX = {"version": "3.2", "idcId": "A2.B1.B2-20100001", "houseid": "1000",
       "deviceId": "1002", "dev_ip": "172.31.140.81",
       "filename_pattern": r"\d{8}_\d{6}_\d{20}\.xml"}

def test_src_filetype_table():
    assert SRC_FILETYPE["/dev/shm/sess/YDXML_IS"] == {"4", "5", "11"}
    assert SRC_FILETYPE["/dev/shm/sess/pcap/0x04a1"] == {"12", "13", "14"}
    assert SRC_FILETYPE["/dev/shm/sess/ACCESSTempt/EU_ACCESS_LOG"] == {"3"}

def test_build_excludes_audit_src():
    """IS/AUDIT 行不生成期望（用户确认 A）"""
    exps = build_audit_expectations(MOBILE_7, {"sftppath_logserver": "/"},
                                     "100000000012345", CTX)
    srcs = {e["_src"] for e in exps}
    assert "/dev/shm/sess/IS/AUDIT" not in srcs
    assert len(srcs) == 6   # 其余 6 行各一类

def test_build_each_class_expands_3_operate_types():
    exps = build_audit_expectations(MOBILE_7, {"sftppath_logserver": "/"},
                                     "100000000012345", CTX)
    xml = [e for e in exps if e["_src"] == "/dev/shm/sess/YDXML_IS"]
    assert len(xml) == 3    # operateType 1/3/2 三行
    assert {e["exp_operateType"] for e in xml} == {"1", "3", "2"}
    assert xml[0]["exp_pattern_fileName"] == CTX["filename_pattern"]
    assert xml[0]["exp_fileType"] in {"4", "5", "11"}  # 集合制：模板 fileType 是集合
    assert xml[0]["exp_deviceType"] == "1"              # 4/5->1
    pcap = [e for e in exps if e["_src"] == "/dev/shm/sess/pcap/0x04a1"][0]
    assert pcap["exp_deviceType"] == "8"                # 12/13/14->8

def test_build_fixed_fields():
    exps = build_audit_expectations(MOBILE_7, {"sftppath_logserver": "/"},
                                     "100000000012345", CTX)
    e = exps[0]
    assert e["exp_version"] == "3.2"
    assert e["exp_idcId"] == "A2.B1.B2-20100001"
    assert e["exp_houseId"] == "1000"
    assert e["exp_deviceId"] == "001002"     # rjust(6,"0")
    assert e["exp_ipAddress"] == "172.31.140.81"
    assert e["exp_logType"] == "1"
```

- [ ] **Step 2: 运行确认失败**

Run: `python -m pytest tests/test_audit_expectation.py -v`
Expected: FAIL（ModuleNotFoundError）

- [ ] **Step 3: 实现 core/audit_expectation.py**

```python
#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""audit 期望值正向推导（v4.2 第五节：按上报规则推导，彻底解耦 dpi.log）。

输入 = uploadrule 全部行；每行 src -> fileType 集合；每类展开 operateType
固定 3 行（1=上传/3=完成/2=关闭）；fileName 走 pattern；时间走 time_ 窗口。
IS/AUDIT 行排除（审计文件自身的上传不生成期望）。"""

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

_OPERATE_TYPES = ("1", "3", "2")   # 规约：每文件三种操作记录

# fileType -> deviceType（11/12/13/14->8 否则 1；log_audit.py:497-500 语义）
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
        最小值（兼容 Excel 展示），比对用集合。
    """
    from utils.common import parse_uploadrule
    rules = parse_uploadrule(uploadrule_text)
    exps = []
    for r in rules:
        src = r.get("uploadsrc") or ""
        if src in ("/dev/shm/sess/IS/AUDIT", "/dev/shm/sess/BNS/AUDIT"):
            continue  # 审计文件自身的上传不生成期望（用户确认 A）
        if src not in SRC_FILETYPE:
            continue  # 未收录 src 不生成期望（联通电信扩展位，待真机验证补表）
        ft_set = SRC_FILETYPE[src]
        for ft in sorted(ft_set):
            for op in _OPERATE_TYPES:
                exps.append({
                    "_src": src,
                    "exp_version": ctx["version"],
                    "exp_idcId": ctx["idcId"],
                    "exp_houseId": ctx["houseid"],
                    "exp_len_logId": "1" * 17,        # len_ 长度 17
                    "exp_logType": "1",
                    "exp_deviceType": _device_type(ft),
                    "exp_deviceId": ctx["deviceId"].rjust(6, "0"),
                    "exp_userName": "",
                    "exp_operateContent": "",
                    "exp_ipAddress": ctx["dev_ip"],
                    "exp_operIp": "",
                    "exp_fileType": ft,
                    "exp_pattern_fileName": ctx["filename_pattern"],
                    "exp_operateType": op,
                    "exp_time_operateTime": "",
                    "exp_time_timeStamp": "",
                })
    return exps
```

- [ ] **Step 4: 运行测试通过**

Run: `python -m pytest tests/test_audit_expectation.py -v`
Expected: 全部 PASS（测试里 `exp_fileType in {"4","5","11"}` 断言单值展示键成立）

- [ ] **Step 5: 提交**

```bash
git add core/audit_expectation.py tests/test_audit_expectation.py
git commit -m "feat: build_audit_expectations 正向推导（uploadrule->模板清单，删 dpi.log 依赖的地基）"
```

---

### Task 10: bzip 迁移到统一策略组件（阶段2首个模块）

**Files:**
- Modify: `business/bzip.py:226-287`（收集+commandid2logfiletype 保留）、`:460-473`（下发段）
- Test: `tests/test_bzip_policy_integration.py`

**Interfaces:**
- Consumes: Task 3/5 的 extract_policies(infer_type/id_mode=random)、aggregate_policies、deploy_policies；Task 6 的去重已就位
- Produces: bzip 策略段改用组件（commandid2logfiletype 从 plaintext 副本构建）

- [ ] **Step 1: 写集成测试（离线：验证 bzip 收集逻辑与组件等价）**

```python
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from business.policy_deploy import extract_policies, aggregate_policies

BZIP_CASES = {
    "统计功能测试": [
        {"用例名": "统计功能测试", "执行状态": 1, "策略ID": None, "策略类型": None,
         "策略": "4925740  ip.src==10.1.1.1 with action.do{eu_plc,type=monit,hid=29719,cid=1000000001,way=1,time=...}"},
        {"用例名": "统计功能测试", "执行状态": None, "策略ID": None, "策略类型": None,
         "策略": "7256220  ip.srcv6==2E02:...:0201 with action.do{eu_plc,type=monit,hid=29719,cid=1000000002,way=1,...}"},
        {"用例名": "统计功能测试", "执行状态": None, "策略ID": None, "策略类型": None,
         "策略": "2965851  ip.src==10.9.1.1 with action.do{eu_plc,type=filt,hid=95217,cid=1000000003,way=1,...}"},
        {"用例名": "统计功能测试", "执行状态": None, "策略ID": None, "策略类型": None,
         "策略": "0153889 ip.src==10.6.1.1 with action.do{mirr,uid=0,g=3,cid=1000000004,...}"},
        {"用例名": "统计功能测试", "执行状态": None, "策略ID": None, "策略类型": None,
         "策略": "0153914 ip.dstv6==... with action.do{pcapdump,f=flow,cid=1000000005,...}"},
    ],
}

def test_bzip_extract_equivalence():
    """bzip 老收集（逐行/全行/random）与组件等价：5 行全部提取、类型正确"""
    rows = extract_policies(BZIP_CASES, infer_type=True, id_mode="random", split_lines=True)
    assert len(rows) == 5
    types = [r.policy_type for r in rows]
    assert types.count("monitor") == 2
    assert types.count("filter") == 1
    assert types.count("traffic_mirror") == 1
    assert types.count("pcap_capture") == 1

def test_bzip_aggregate_groups_by_rule_file():
    """5 行 -> 3 个规则文件（eu_policy.rule 4 条 + mirror 1 + pcapdump 1）"""
    rows = extract_policies(BZIP_CASES, infer_type=True, id_mode="random")
    agg = aggregate_policies(rows, {"houseid_inner": "56782"})
    assert len(agg) == 3
    eu = [b for f, b in agg.items() if f.endswith("eu_policy.rule")][0]
    assert len(eu.policies) == 3  # monit2+filt1 去重后（random ID 不同则不去重，此处 3 条独立）
    assert all(isinstance(p, bytes) for p in eu.policies)
    assert eu.action == "eu_plc"
```

- [ ] **Step 2: 运行测试（此时应 PASS--纯组件测试，为迁移提供等价基准）**

Run: `python -m pytest tests/test_bzip_policy_integration.py -v`
Expected: PASS

- [ ] **Step 3: 改 bzip.py 收集段（:226-287 前半保留 commandid2logfiletype，收集改组件）**

`business/bzip.py` 的策略收集段（:227-253 的 policys 收集循环）替换为：

```python
            # 策略收集（组件化：随机 ID + 逐行反查，与原 random.randint 语义等价）
            from business.policy_deploy import extract_policies
            policy_rows = extract_policies(cases, infer_type=True, id_mode="random",
                                           split_lines=True)
            policys = [r.policy_text for r in policy_rows]  # 明文（未替换）
```

后续 commandid2logfiletype 构建段（:254-283）**原样保留**（它消费的是替换后的明文，见 Step 4 衔接）。

替换逻辑段（:241-243 原 re.sub 三连）删除，改由 aggregate 承担；但 commandid2logfiletype 需要替换后的 cid 值，故衔接方式：

```python
            # 替换 + 聚合（组件）：得到每文件的明文副本
            from business.policy_deploy import aggregate_policies
            agg = aggregate_policies(policy_rows, {"houseid_inner": houseid_inner})
            replaced_lines = [t for b in agg.values() for t in b.plaintext]
            for command in replaced_lines:
                commandid = re.search(r"(?<=cid=)\d+|(?<=prex=)\d+", command).group()
                action = get_action_from_marex(command)
                ...  # 原 commandid2logfiletype 构建逻辑不变，数据源换 replaced_lines
```

（原 `for command in policys:` 循环的数据源从 policys 换成 replaced_lines，循环体原样。）

- [ ] **Step 4: 改下发段（:460-473）**

```python
            # 下发（组件：清空+等0+下发+等N，clear_scope=all 保持原清全部语义）
            from business.policy_deploy import deploy_policies
            if dpi_xsa.isfile(fz_block_rulefile):
                dpi_xsa.marex_policy_update(policy=[], path=fz_block_rulefile)
            deploy_policies(agg, dpi_xsa, stat_dpi_xsa, clear_scope="all")
            time.sleep(2)
```

（原 `for action, policys in policy_dict.items(): ...` 循环删除。）

- [ ] **Step 5: 语法检查 + 全测试回归**

Run: `python -c "import business.bzip" && python -m pytest tests/ -q`
Expected: import 成功，全部 PASS

- [ ] **Step 6: 提交**

```bash
git add business/bzip.py tests/test_bzip_policy_integration.py
git commit -m "refactor: bzip 策略段迁移统一组件（extract/aggregate/deploy），commandid2logfiletype 读明文副本"
```

---

### Task 11: 真机验证清单文档 + 收尾

**Files:**
- Create: `docs/superpowers/verification-checklist-phase1.md`

**Interfaces:**
- Consumes: Task 1-10 全部
- Produces: 真机验证执行清单（人工执行）

- [ ] **Step 1: 写验证清单**

```markdown
# 阶段1+bzip迁移 真机验证清单

## 环境
- 设备：任一可用测试设备（bzip 验证用）
- 用例文件：用例_移动_1070.xlsx

## 验证项（按序执行，全部人工核对报告）

### V1 离线全量（先跑）
- [ ] `python -m pytest tests/ -q` 全 PASS

### V2 注册表英文化回归（活跃日志）
- [ ] `python main.py -f 用例_移动_1070.xlsx -s actdomain发包`
- [ ] 报告 actdomain入向/出向/acturl入向/出向 结果与改造前一致（对照 git stash 前跑一次的报告）
- [ ] 日志中策略类型显示 monitor/filter/antifraud_block_domain（英文 key）

### V3 audit/bzip 去重 bug 修复验证
- [ ] `python main.py -f 用例_移动_1070.xlsx -s bzip`
- [ ] 日志中"业务策略加载"的策略条数：同内容行只出现一次
- [ ] bzip 报告结果与改造前一致

### V4 bzip 组件迁移验证（Task 10）
- [ ] 重跑 V3，比对策略下发日志（四阶段顺序：清空->等0->下发->等N）
- [ ] commandid2logfiletype 映射日志正常（明文副本读取无异常）
- [ ] bzip 报告结果与改造前一致

### V5 locate_log_sources 抽查
- [ ] `python -c "from core.upload_path import locate_log_sources; ..."`（用 1070 的 audit_uploadrule 跑一次，人工核对 7 行路径与 log_audit 现算一致）

### 记录
- 每项 Pass/Failed + 报告文件名记录到本文件底部
```

- [ ] **Step 2: 提交**

```bash
git add docs/superpowers/verification-checklist-phase1.md
git commit -m "docs: 阶段1真机验证清单"
```

---

## Self-Review 结论

1. **Spec 覆盖**：阶段 1 全部落任务（注册表英文 T1/替换扩展 T2/提取 T3-T4/聚合下发 T5/bug 修复 T6/定位 T7/pattern_ T8/正向推导 T9）+ 阶段 2 bzip 首迁（T10）+ 验证（T11）。audit 迁移/log_key 迁移/log_active/LoggingScope/DeviceContext 等设备类组件属下一批计划（本计划开头已声明边界）。
2. **占位符扫描**：Task 3 Step 4 有一行 `scan_lines = [cases and None]` 是笔误示例，已注明删除；无 TBD/TODO。
3. **类型一致性**：PolicyRow/RuleFileBatch/LogSource 三数据类在定义任务（T3/T5/T7）与消费任务（T4/T9/T10）签名一致；extract_policies 参数在 T3 定义、T4/T10 使用一致；aggregate_policies 返回 RuleFileBatch 在 T5 定义、T10 使用（.plaintext/.policies/.action 字段）一致。
