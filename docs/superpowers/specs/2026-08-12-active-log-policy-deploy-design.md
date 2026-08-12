# 活跃日志多类型策略下发 - 设计文档

> 状态：已 review 定稿，待 writing-plans
> 背景：活跃日志 3.2 规范新增 `block`/`topDomainflag`/`topDomain` 等字段，与封堵过滤功能关联。要让 active log XML 覆盖这些字段，需在 pcap 发包前下发能命中的监测策略 + 过滤策略。当前 `log_active.py` 只清策略不下策略。

## 一、范围与边界

- **只改日志字段覆盖**：active log XML 里 `block`/`topDomainflag`/`topDomain` 被正确填充并比对通过。不做 RST/封堵命中数验证（那属于 `eu_policy.py` 的职责）。
- **pcap 重放即可触发**：pcap 重放流量能被 DPI 命中过滤策略，active log XML 即记录封堵信息，不需要 webvisit 真实流量。
- **先抽公共函数，log_active 第一个接入**：抽取"读策略列 -> 替换 -> 聚合 -> 下发 -> 等待"的公共流程，`log_key.py`/`eu_policy.py` 以后可逐步迁移。不做"声明式策略库"（YAGNI，复用价值不足）。

## 二、用例中多类型策略的表达

### 2.1 三独立提取（策略 / 期望日志 / pcap 互不耦合）

`parser_excel()` 已把每个用例的行存为 `cases[用例名] = [行1, 行2, ...]`。策略、期望日志、pcap 是**三次独立的列扫描**，互不干扰：

| 提取流程 | 扫描的列 | 产物 | 行数 |
|---|---|---|---|
| 策略提取（新） | `策略ID` / `策略类型` / `策略` | `policy_rows = [(策略ID, 策略类型, 策略), ...]` | 独立 |
| 期望日志提取（现有 `casename2exp_log`） | `exp_*` 列 | `exp_logs = [{exp_...}, ...]` | 独立 |
| pcap 提取（新，见第五节） | `pcap` 列 | `pcap_list = ["路径1\n路径2", ...]` | 独立 |

- 同一行可同时填策略、pcap、`exp_*`，也可只填其一。
- 三者都 `list_rstrip` 去尾部空元素，都绑定同一用例名。
- 三者行数互不相关，完全独立。

### 2.2 一条用例示例（监测 + 封堵，覆盖 active log 的 block 字段）

| 用例名 | 执行状态 | 策略ID | 策略类型 | 策略 | pcap | exp_findDomainListDomain | exp_block | exp_topDomainflag |
|---|---|---|---|---|---|---|---|---|
| 域名_入向_封堵 | 1 | 1000000001 | 监测 | `1000000001 ip.dst==20.1.1.52&&pkt.dstport==80 with action.do{eu_plc,type=monit,hid=,log=enable,cid=,way=2,time=...}` | test1.pcap test2.pcap | | | |
| 域名_入向_封堵 | | 1000000001 | 反诈封堵(域名) | `<fz_block 管道规则行，命中 www.example.com>` | test3.pcap | | | |
| 域名_入向_封堵 | | | | | | www.example.com | 1 | 1 |

- 第1行：监测策略 + 用例级字段（执行状态在首行，pcap 单行多文件：test1 + test2 空白分隔）
- 第2行：反诈封堵策略 + 又一行 pcap（test3）
- 第3行：期望值（策略三列和 pcap 列均空，跳过提取）
- 多类型多策略 = 多行，每行一个 `策略类型`，代码自动按类型聚合下发。
- pcap 多行多文件 = 逐行收集后全用例聚合，一次 `pcap_send` 发出（见第五节）。

## 三、策略类型注册表（核实代码后）

设备上只有**两套统计机制**，对应两类流程。真实 action 从 marex 的 `action.do{...}` 解析得出，用 `MAREX_` 前缀命名；反诈类规则文件无 `action.do{}`，用 **`VIRTUAL_` 前缀虚拟 action** 做流程路由 key（不参与设备通信）。

| 策略类型 | 规则文件 | action | action来源 | 替换方式 | 统计(等0/等N) | md5check |
|---|---|---|---|---|---|---|
| 监测 | eu_policy.rule | `MAREX_EU_PLC` | 解析 | marex-full (6.1) | get_policy_total(eu_plc) | False |
| 过滤 | eu_policy.rule | `MAREX_EU_PLC` | 解析 | marex-full (6.1) | get_policy_total(eu_plc) | False |
| 抓包 | pcapdump.rule | `MAREX_PCAPDUMP` | 解析 | marex-full (6.1) | get_policy_total(pcapdump) | False |
| 镜像 | mirror.rule | `MAREX_MIRR` | 解析 | marex-full (6.1) | get_policy_total(mirr) | False |
| 跨境阻断 | vpn_block.rule | `MAREX_VPN_BLOCK` | 解析 | marex-full (6.1) | get_policy_total(vpn_block) | False |
| 反诈封堵(域名) | fz_block.rule | `VIRTUAL_FZ_BLOCK_DOMAIN` | 虚拟 | eu/active场景:fz_block字段(6.2) / gwfz场景:commandId(6.3) | adms_allrule_num | True |
| 反诈封堵(IP) | ip_block.rule | `VIRTUAL_IP_BLOCK` | 虚拟 | commandId (6.3) | adms_allrule_num | True |
| 反诈监测(域名) | fz_monitor.rule | `VIRTUAL_FZ_MONITOR_DOMAIN` | 虚拟 | commandId (6.3) | adms_allrule_num | True |
| 反诈监测(IP) | ip_monitor.rule | `VIRTUAL_IP_MONITOR` | 虚拟 | commandId (6.3) | adms_allrule_num | True |
| 反诈模糊匹配 | fz_blurmatch.rule | `VIRTUAL_FZ_BLURMATCH` | 虚拟 | marex-blur (6.1b) | adms_allrule_num | True |
| 反诈动作 | fz_action.txt | `VIRTUAL_FZ_ACTION` | 虚拟 | 原样 (6.4) | 无(仅sleep) | True |
| 反诈模板 | fz_template.txt | `VIRTUAL_FZ_TEMPLATE` | 虚拟 | 原样 (6.4) | 无(仅sleep) | True |
| IP段 | ip_segment.txt | `VIRTUAL_IP_SEGMENT` | 虚拟 | 原样 (6.4) | 无(仅sleep) | True |

**关键说明：**

- **action 命名**：`MAREX_` 前缀 = 真实 action（从规则 `action.do{...}` 解析，参与设备通信，下发时传原始值如 `eu_plc`/`pcapdump`）；`VIRTUAL_` 前缀 = 虚拟 action（纯流程路由 key，不参与设备通信）。
- **监测 + 过滤 多对一**：同 action `MAREX_EU_PLC`、同文件 `eu_policy.rule`，阶段4按文件聚合时必须合并后一次下发（分两批会互相覆盖）。
- **替换方式取决于"策略类型 × 场景"**（review 修正）：`fz_block.rule` 在 eu_policy/active log 场景用 fz_block 字段分割替换（6.2），在 gwfz 场景用 commandId 行首替换（6.3）。公共函数需按场景选择替换方式。
- **`_add`/`_del` 变体**：`fz_block_add.rule`/`fz_block_del.rule`/`ip_block_add.rule` 等是同类规则的增量操作文件，走与基础文件相同的替换方式和流程，仅远程文件路径不同。注册表用基础类型标识，变体通过文件名后缀派生路径。
- **同一文件两套行为**：`fz_block.rule` 在 idcfz 场景走 adms 统计（清/等0/下/等N），在 gwfz 场景只 md5check+sleep。active log 场景走 adms 统计，见第九节决策1。

## 四、完整流程（编号表格，不用 mermaid）

### 阶段0: Excel 解析（现有，不改）

| 步骤 | 动作 | 产物 |
|---|---|---|
| 0.1 | `parser_excel()` 解析 sheet | `cases[用例名] = [行1, 行2, ...]` |
| 0.2 | 读取表头 | `heads = 表头列名列表` |

### 阶段1: 三独立提取（每个用例内，三次列扫描互不干扰）

| 步骤 | 提取流程 | 扫描列 | 收集条件 | 产物 |
|---|---|---|---|---|
| 1.1 | 策略提取（新） | 策略ID / 策略类型 / 策略 | 策略类型非空且策略非空 | `policy_rows = [(策略ID, 策略类型, 策略), ...]` |
| 1.2 | 期望日志提取（现有 `casename2exp_log`） | `exp_*` 列 | exp_* 非空 | `exp_logs = [{exp_...}, ...]` |
| 1.3 | pcap 提取（新，见第五节） | `pcap` 列 | pcap 非空 | `pcap_list = [路径串, ...]` |

三者都 `list_rstrip` 去尾部空元素，都绑定同一用例名，行数互不相关。

策略提取说明：收集条件是"策略类型非空且策略非空"，两者都要非空才收集。策略ID 在提取时可为空（替换阶段3才用），但替换时若策略ID 为空会导致替换异常，故实际用例应保证策略ID 非空。

### 阶段2: 逐行判类型 + 确定 action

| 步骤 | 动作 | 说明 |
|---|---|---|
| 2.1 | 遍历 `policy_rows`，查注册表[策略类型] | 得到 (规则文件, action, action来源, 替换方式, 统计, md5check) |
| 2.2a | action来源=解析 | action = `get_action_from_marex(策略)`，得 `MAREX_EU_PLC`/`MAREX_PCAPDUMP`/`MAREX_MIRR`/`MAREX_VPN_BLOCK` |
| 2.2b | action来源=虚拟 | action = 注册表虚拟标识，`VIRTUAL_FZ_BLOCK_DOMAIN` 等 |

### 阶段3: 占位符替换（按替换方式分支，见第六节）

| 替换方式 | 适用类型 | 场景 | 详见 |
|---|---|---|---|
| marex-full | 监测/过滤/抓包/镜像/跨境 | 所有场景 | 6.1 |
| marex-blur | 反诈模糊匹配 | gwfz | 6.1b |
| fz_block字段 | 反诈封堵(域名) | eu_policy/active log | 6.2 |
| commandId行首 | 反诈封堵(域名)/封堵(IP)/监测(域名/IP) | gwfz | 6.3 |
| 原样 | 反诈动作/模板/IP段 | 所有场景 | 6.4 |

注：反诈封堵(域名) 在 eu_policy/active log 场景用 6.2，在 gwfz 场景用 6.3。

### 阶段4: 按规则文件聚合（关键：按文件归组，不按类型）

| 步骤 | 动作 | 说明 |
|---|---|---|
| 4.1 | 建 `file2policies = {}`，文件 -> [策略bytes] | - |
| 4.2 | 监测 + 过滤 -> eu_policy.rule | ★多对一合并★（同 action `MAREX_EU_PLC`，分两批会互相覆盖） |
| 4.3 | 其他类型各自文件 | 反诈封堵(域名)->fz_block.rule，反诈封堵(IP)->ip_block.rule，... |
| 4.4 | 每文件内去重 | `list(dict.fromkeys(...))` |
| 4.5 | 记录每文件的 action、统计方式、md5check | 供阶段5使用 |

### 阶段5: 下发与确认（四阶段，见第八节）

"需清空/需等待的文件"= **本次实际下发策略的文件**（阶段4聚合后 file2policies 非空的文件），不是注册表全部文件。本次不下发策略的文件不清空、不等0、不下发、不等N。

| 子阶段 | 动作 | 涉及确认项 |
|---|---|---|
| 5a 统一清空 | 本次下发的所有文件批量写空（C5纯文本跳过）；流程A文件和流程B文件一起清 | 无 |
| 5b 串行等0 | 逐文件 wait_until 确认归0（流程A文件用get_policy_total，流程B文件用adms） | C1、C3（仅 MAREX_VPN_BLOCK 加 oversea 偏移） |
| 5c 批量下发 | 逐文件下发（md5check按类型），下发即返回不等；C5纯文本直接下发+sleep | 无 |
| 5d 串行等N | 全部下发完，逐文件 wait_until 确认加载成功；len 为该文件聚合去重后的下发条数 | C2、C4（仅 MAREX_VPN_BLOCK 加 oversea 偏移） |

### 阶段6: 发包 + 收日志

| 步骤 | 动作 | 说明 |
|---|---|---|
| 6.1 | 全部文件阶段5完成 | 策略就绪 |
| 6.2 | `pcap_send(pcaps=pcap_list)` | 用例级聚合的所有 pcap，一次发出，现有发包参数不变 |
| 6.3 | 等流超时 + 等上报周期 | - |
| 6.4 | 收日志 -> 用 `exp_logs` 比对 | 期望日志流程，独立于策略与 pcap |

## 五、pcap 提取与聚合

pcap 与策略、期望日志并列为第三个独立提取流程。pcap 没有"类型"概念，不按文件分发，而是**按用例聚合、一次发出**。

### 5.1 现状（`log_active.py:302-335`）

- 只读 `case[0]`（首行）的 pcap，非首行 pcap 被丢弃。
- 单行多 pcap：`case[0]["pcap"].split()` 按空白拆分 -> 各自拼 `pcap_path` 前缀 -> `"\n".join` 成一个字符串。
- 多用例聚合：各用例产出一个 pcap 字符串 -> `pcaps_tmp.append` -> `pcap_send(pcaps=pcaps_tmp)` 一次发。
- `pcap_send` 接收 `list[str]`，每个元素是"换行分隔的多 pcap 路径串"。

### 5.2 新设计：逐行收集 + 全用例聚合

新用例结构下一个用例有多行，pcap 可能分散在多行。改为**逐行扫描 pcap 列**（与策略提取同模式），不再只取首行：

| 步骤 | 动作 | 说明 |
|---|---|---|
| 5.2.1 | 遍历用例每一行 | - |
| 5.2.2 | 判断 pcap 列非空 | 空则跳过 |
| 5.2.3 | `split()` 按空白拆分 | 单行多 pcap -> 文件名列表 |
| 5.2.4 | 各文件名拼 `pcap_path` 前缀 | `path_flag` 按 `/` 或 `\` 判断；Windows 下 `/` 替换为 `\` |
| 5.2.5 | 当前行内 `"\n".join` 成一个字符串 | 行内聚合 |
| 5.2.6 | append 到该用例的 pcap_list | - |
| 5.2.7 | 全部行处理完，`list_rstrip` 去尾部空元素 | 该用例 pcap_list 就绪 |
| 5.2.8 | 跨用例聚合：所有启用用例（`执行状态=1`）的 pcap_list 拼接 | 传给 pcap_send |

### 5.3 三种聚合层次

| 层次 | 含义 | 产物 |
|---|---|---|
| 行内聚合（单行多 pcap） | 一行 `pcap` 列里空白分隔的多个文件名，拼前缀后 `"\n".join` | 一个字符串 |
| 用例内聚合（多行 pcap） | 一个用例多行的 pcap 字符串，逐行收集成列表 | `pcap_list = [str, str, ...]` |
| 跨用例聚合 | 所有启用用例（`执行状态=1`）的 `pcap_list` 拼接 | 传给 `pcap_send` 的总列表 |

跨用例聚合时，保持用例顺序（按 Excel 中用例出现顺序），`pcap_send` 一次发出。

### 5.4 与策略/期望日志的关系

- **独立**：pcap 提取只看 `pcap` 列，策略提取只看策略三列，期望日志只看 `exp_*` 列。同一行三者可并存或只存其一。
- **时序**：pcap 发送在阶段6，必须在阶段5（全部策略下发完成）之后。策略就绪 -> 发包 -> 收日志。
- **pcap 不参与类型/文件聚合**：pcap 没有策略类型概念，不走注册表，直接收集后交给 `pcap_send`。

## 六、占位符替换细节

替换所需的配置上下文（`houseid`/`houseid_inner`/`hid`/`sip`/`dip`/`host`/`url`）来源：

| 变量 | 来源 | 说明 |
|---|---|---|
| `houseid` / `houseid_inner` | 配置 sheet（现有，`house_ipsegs` 第一行 split `|`） | log_active 已有（line 183） |
| `hid` | 设备 `house_ipsegs.txt` 动态读取（现有，eu_policy.py:299 同方式） | - |
| `sip` / `dip` / `host` / `url` | 配置 sheet 新增配置项（`ip_dip`/`ip_sip`/`block_host`/`block_url`） | 见下文说明 |

**active log 场景的 sip/dip/host/url 来源**（决策）：active log 是 pcap 重放，没有 webvisit 的靶站概念（eu_policy.py 的 sip/dip 来自 `ip_靶站A`/`ip_靶站B` 配置）。active log 选**配置 sheet 新增配置项**方案：fz_block 规则里的 IP/host 必须和 pcap 里的流量 IP 对齐，pcap 固定则 IP 固定，配一次即可，与 eu_policy 从配置取 IP 的方式一致。不采用"用例列"方案（不同用例重复填 IP，pcap 固定时无必要）。

**active log 实际使用的策略类型**：仅"监测"（marex-full，覆盖 findDomainListDomain 等基础字段）+ "反诈封堵(域名)"（fz_block字段，覆盖 block/topDomainflag/topDomain）。注册表的其余类型（过滤/抓包/镜像/跨境/反诈监测/模糊匹配/动作/模板/IP段）为公共函数通用性而保留，供 log_key/eu_policy 以后迁移用，active log 不用。

**替换方式取决于"策略类型 × 场景"两个维度**（review 修正）：同一个 `fz_block.rule` 文件，在 eu_policy/active log 场景用管道字段分割替换（6.2），在 gwfz 场景用 commandId 行首替换（6.3）。同理，"marex"替换有两种 regex：普通策略列用 marex-full（6.1，含 hid/cid/prex/vpnId），fz_blurmatch.rule 用 marex-blur（6.1b，含 id= 但无 hid）。注册表的"替换方式"列标注的是该类型在各场景的实际方式。

### 6.1 marex-full 替换（监测/过滤/抓包/镜像/跨境）

适用：log_key 普通策略列、active log 监测策略。代码出处 `log_key.py:632-634`。

| 步骤 | 动作 |
|---|---|
| 6.1.1 | `re.sub(r"hid=\d+,", hid={houseid_inner},)` |
| 6.1.2 | `re.sub(r"^\d+\s", 1+策略ID[-6:]+" ")` |
| 6.1.3 | `re.sub(r"(?<=cid=)\d+,|(?<=prex=)\d+|(?<=vpnId=)\d+,", 策略ID+",")` |

### 6.1b marex-blur 替换（反诈模糊匹配 fz_blurmatch.rule）

适用：gwfz 场景 fz_blurmatch.rule。代码出处 `log_key.py:733`。与 marex-full 不同：无 hid 替换，有 id= 替换。

| 步骤 | 动作 |
|---|---|
| 6.1b.1 | `re.sub(r"(?<=id=)\d+", 策略ID)` |
| 6.1b.2 | `re.sub(r"^\d+", 1+策略ID[-6:])` |

### 6.2 fz_block 字段替换（反诈封堵 域名 - eu_policy/active log 场景）

适用：eu_policy.py 的 fz_block.rule、active log 场景的 fz_block.rule。代码出处 `eu_policy.py:302-318`。

| 步骤 | 动作 | 说明 |
|---|---|---|
| 6.2.1 | `fields = 策略.split("|")` | 管道分割 |
| 6.2.2 | `fields[0] = 策略ID` | 策略ID |
| 6.2.3 | `fields[3] = hid` | 从 house_ipsegs.txt 取 |
| 6.2.4 | 按 `fields[4]` 类型替换 `fields[5]` | 见下表；未识别类型 raise RuntimeError |
| 6.2.5 | `策略 = "|".join(fields)` | 重组 |

`fields[4]` 类型对应：

| fields[4] | 含义 | fields[5] 替换为 |
|---|---|---|
| 9 | 目的IP | dip（含"-"则为 `dip-dip`） |
| 8 | 源IP | sip（含"-"则为 `sip-sip`） |
| 2 | host | host |
| 1 | url | url_with_protocol |
| 其他 | - | raise RuntimeError（不支持） |

### 6.3 commandId 行首替换（gwfz 场景 fz_block/ip_block/fz_monitor/ip_monitor）

适用：gwfz 场景的所有 `.rule` 文件（fz_block.rule、ip_block.rule、fz_monitor.rule、ip_monitor.rule 及其 _add/_del 变体）。代码出处 `log_key.py:731`。注意：gwfz 场景的 fz_block.rule 用此方式，而非 6.2 的字段分割方式。

| 步骤 | 动作 |
|---|---|
| 6.3.1 | `re.sub(r"^\d+", 策略ID)` |

### 6.4 原样（反诈动作/模板/IP段）

适用：fz_action.txt、fz_template.txt、ip_segment.txt（所有场景）。代码出处 `log_key.py:735`。

| 步骤 | 动作 |
|---|---|
| 6.4.1 | 不替换 |

## 七、按文件聚合示例（多对一关键）

| 已替换策略 | 策略类型 | action | 归入文件 |
|---|---|---|---|
| 策略1 | 监测 | MAREX_EU_PLC | eu_policy.rule |
| 策略2 | 过滤 | MAREX_EU_PLC | eu_policy.rule（与策略1★合并★） |
| 策略3 | 反诈封堵(域名) | VIRTUAL_FZ_BLOCK_DOMAIN | fz_block.rule |
| 策略4 | 反诈封堵(IP) | VIRTUAL_IP_BLOCK | ip_block.rule |

聚合后每文件去重 `list(dict.fromkeys(...))`，各自走对应流程：
- eu_policy.rule -> 流程A: get_policy_total(eu_plc)
- fz_block.rule -> 流程B: adms_allrule_num
- ip_block.rule -> 流程B: adms_allrule_num

## 八、下发与确认（四阶段 + 确认项）

### 8.1 确认项清单

| 编号 | 确认项 | 适用范围 | 统计函数 | 期望值 | 时机 |
|---|---|---|---|---|---|
| C1 | 流程A清空成功 | 监测/过滤/抓包/镜像/跨境 | get_policy_total(action) | "0"（仅 MAREX_VPN_BLOCK 为 "0"+oversea） | 5b |
| C2 | 流程A加载成功 | 监测/过滤/抓包/镜像/跨境 | get_policy_total(action) | str(len)（仅 MAREX_VPN_BLOCK 为 str(len+oversea)） | 5d |
| C3 | 流程B清空成功 | 反诈封堵(域名/IP)/反诈监测(域名/IP)/模糊匹配 | adms_idc_debug2dict("adms_allrule_num") | "0" | 5b |
| C4 | 流程B加载成功 | 反诈封堵(域名/IP)/反诈监测(域名/IP)/模糊匹配 | adms_idc_debug2dict("adms_allrule_num") | str(len) | 5d |
| C5 | 纯文本无确认 | 反诈动作/模板/IP段 | 无 | 无 | 5c 仅 md5check+sleep，不走清空 |

**不进 wait_until 确认列表**：C5。设备无统计接口，靠 md5check=True + sleep(3) 间接保证。C5 跳过 5a/5b，直接在 5c 下发。

### 8.2 四阶段流程

| 子阶段 | 动作 | 涉及确认项 | 说明 |
|---|---|---|---|
| 5a 统一清空 | 所有需清空的文件批量写空（`marex_policy_update([], 文件)`） | 无 | C5纯文本跳过；多个文件清空互不影响（不同 action/文件统计独立） |
| 5b 串行等0 | 逐文件 `wait_until` 确认各自归0 | C1、C3 | 仅 MAREX_VPN_BLOCK 的期望值加 oversea 偏移 |
| 5c 批量下发 | 逐文件 `marex_policy_update(策略, 文件, md5check)`，下发即返回不等；C5纯文本直接下发+sleep(3) | 无 | md5check：流程A=False，流程B/C=True |
| 5d 串行等N | 全部下发完，逐文件 `wait_until` 确认加载成功 | C2、C4 | 仅 MAREX_VPN_BLOCK 的期望值加 oversea 偏移 |

**为什么等0 在下发前**：清空成功（统计归0）才能下发。若下发后再等0，统计值已非0，`wait_until` 永远失败。
**为什么等N 在全部下发后**：所有文件下发完，再逐个确认加载成功，满足"下发后一起等加载"。

### 8.3 三种流程对比

| 步骤 | 流程A (get_policy_total) | 流程B (adms_allrule_num) | 流程C (纯文本) |
|---|---|---|---|
| 清空(5a) | marex_policy_update([], 文件) | marex_policy_update([], 文件) | ❌ 跳过 |
| 等0(5b) | wait_until(get_policy_total, "0", action) | wait_until(adms_idc_debug2dict, "0", "adms_allrule_num") | ❌ 跳过 |
| 替换(阶段3) | marex-full 正则 | fz_block字段(6.2) / commandId(6.3) | 原样 |
| 下发(5c) | marex_policy_update(策略, 文件, **False**) | marex_policy_update(策略, 文件, **True**) | marex_policy_update(策略, 文件, **True**) |
| 等N(5d) | wait_until(get_policy_total, str(len), action) | wait_until(adms_idc_debug2dict, str(len), "adms_allrule_num") | ❌ 跳过 |
| 收尾 | - | - | sleep(3) |
| 适用 | 监测/过滤/抓包/镜像/跨境 | 反诈封堵(域名/IP)/反诈监测(域名/IP)/模糊匹配 | 反诈动作/模板/IP段 |

oversea 偏移仅 `MAREX_VPN_BLOCK` 非零（跨境内置规则数），其他 action 为0。偏移在处理该文件时动态获取（`cat vpn_block_inner.rule|grep -c`，现有逻辑），由公共函数按 action 自动处理。

## 九、已定决策

1. **`fz_block.rule` 在 active log 场景走 adms 统计**（方案甲）。

   现状：`eu_policy.py`/`log_key.py` 的 idcfz 场景走 adms 统计（等0/等N），gwfz 场景只 md5check+sleep。`log_active.py` 现状不下发 fz_block，只清空。

   active log 新场景选 adms 统计。理由：active log 核心目标是验证 `block`/`topDomainflag`/`topDomain` 字段，fz_block 策略没加载成功就发包，这些字段必然测不准且静默失败。adms 统计能保证加载成功才发包，与 idcfz/eu_policy 一致，失败可定位。设备查询成本一次 wait_until（最多 60s，通常几秒），可接受。

2. **多文件下发顺序无依赖**。

   各规则文件独立下发、可任意顺序。监测/封堵/抓包等互不依赖，全部下发完成（5d 确认完毕）即可发包。

3. **oversea 偏移纳入公共函数**。

   `get_policy_total` 等待时的 `policys_length_oversea`（仅 `MAREX_VPN_BLOCK` 非零，跨境内置规则数），由公共函数按 action 自动处理。调用方不关心 vpn_block 内部偏移。偏移在处理该文件时动态获取（`cat vpn_block_inner.rule|grep -c`，现有逻辑）。

## 十、实现范围（当前任务 vs 迁移预留）

active log 当前任务最小化实现，公共函数可扩展，不破坏现有 log_key/eu_policy。

### 10.1 当前任务（active log）实现范围

| 维度 | 实现 | 说明 |
|---|---|---|
| 策略类型 | 仅"监测"(marex-full) + "反诈封堵(域名)"(fz_block字段) | active log 覆盖 block/topDomainflag/topDomain 所需的最小集 |
| 替换方式 | 仅 marex-full (6.1) + fz_block字段 (6.2) | 这两种的规则内容格式不同，替换方式不可合并 |
| 注册表 | 只填上述两行 | 其余类型留空，迁移时补 |
| 场景维度 | active log 场景固定走 6.2 | gwfz 场景的 6.3(commandId) 不实现 |

### 10.2 迁移预留（log_key/eu_policy 以后迁移时补）

| 维度 | 预留点 | 何时补 |
|---|---|---|
| 替换方式 marex-blur (6.1b) | 注册表"替换方式"列可扩展 | 迁移 gwfz 的 fz_blurmatch.rule 时 |
| 替换方式 commandId (6.3) | 注册表"替换方式"列可扩展 | 迁移 gwfz 的 fz_block/ip_block/fz_monitor/ip_monitor 时 |
| `_add`/`_del` 变体 | 注册表路径用函数生成，变体通过文件名后缀派生 | 迁移 gwfz 16 列时 |
| 场景维度 | 注册表"替换方式"按"类型×场景"配 | 迁移时同一文件多场景（如 fz_block.rule 的 6.2/6.3）需要 |
| 策略类型 | 注册表可加行 | 迁移过滤/抓包/镜像/跨境/反诈监测/模糊匹配/动作/模板/IP段时 |

### 10.3 三处替换差异的处理结论

review 发现的三处替换差异（fz_block 场景差异、marex 两种 regex、_add/_del 变体），根因是**规则内容格式不同**，不是历史包袱，不可强行统一。处理方式：

- 差异1（fz_block 6.2 vs 6.3）：注册表按"类型×场景"配替换方式。active log 用 6.2，gwfz 的 6.3 迁移时补。
- 差异2（marex-full vs marex-blur）：注册表区分两种替换方式。active log 用 marex-full，marex-blur 迁移时补。
- 差异3（_add/_del 变体）：注册表路径用函数生成。active log 不用变体，变体派生迁移时补。

三处都不影响 active log 当前任务，公共函数注册表设计成可扩展即可。
