# DPI 自动化测试框架 - 核心流程组件化方案（v4.2 最终稿）

> 状态：设计定稿（7 专家分析 + 7 专家对抗审查 + 3 轮用户复审修正）
> 核心决策：库式组合（组件库，无骨架无钩子）/ 策略注册表 13 类英文 / 写法 C 新标准 /
>          audit 期望值正向推导（彻底移除 dpi.log 依赖）/ 配置架构 4 项增量优化
> 前置文档：v2/v3 业务模板方案（已废弃，审查证明配置模板化方向错误）、v4/v4.1 组件化方案（本版的前身）

---

## 一、方案定位（用户需求，全部复审确认）

1. **流程组件化**：发流量->上报日志->核对日志做成可复用组件库，新业务"拿积木拼"
2. **多类型策略组件**：多类型策略一起下发复用（audit 混合策略场景），配置（注册表）可复用
3. **日志来源定位**：上报策略配置关联业务，直接定位日志在哪
4. **audit 期望值正向推导**：从**上报规则**推导期望（不按策略类型--无策略日志也要统计），**彻底去掉 dpi.log 查询**（测试默认上报功能正常，不查漏传）
5. **写法 C（策略ID/策略类型/策略三列）为新标准**：显式声明类型，不靠内容反查（管道/纯文本策略无法反查）
6. web 平台本期不动（另议）

**明确不做**：跨文件业务配置模板（环境数据）、骨架+钩子框架（v4.1 已砍，库式替代）、运营商变体、配置驱动执行管线。

---

## 二、总体架构：组件库 + 线性编排（库式组合）

**没有骨架、没有钩子。每个业务模式一个函数，函数体是组件的线性调用，特例就地写。**

```
SHEET_HANDLERS（结构照旧，sheet -> 函数）:
  monitor/filter/accesslog 等 14 个  -> log_key（重构后约 250 行组件调用，特判仍 if 就地写）
  audit                             -> log_audit（约 200 行，期望值正向推导）
  bzip                              -> bzip（约 250 行，期望源=logserver 反推插件）
  actdomain发包+联动组               -> log_active（约 200 行，编排：发包+循环收日志）
  block/fz_block/pcapdump/mirrorvlan -> 各自独立模块（不组件化，共享底层小函数）
  install                           -> 完全不动

新业务"X日志" -> 新写一个函数（80-120 行线性编排）+ 配置 + SHEET_HANDLERS 注册
```

**库式 vs 框架式的取舍依据**（复审结论）：
- 特例就地写（audit 中途清上传/bzip 杀进程/socket 先启动），消解 6 种钩子
- 老模块只做"内部换组件"（重复段替换为组件调用），不存在"切换到骨架"的高危动作
- 函数从上往下读就是执行顺序，调试直接打断点
- 骨架后置：若 3 个以上新业务出现相同编排，再按 rule of three 提取

---

## 三、组件清单（12 个，core/pipeline.py）

| 组件 | 职责 | 收敛重复 | 备注 |
|---|---|---|---|
| DeviceContext | 建 4 类连接+流超时 | 4 处逐字相同（已验证） | with Pipeline() 形式 |
| LoggingScope | DynamicFileHandler 注入/清理 | 7 处 | 清理统一 finally（行为修复，明示）；contextvar 隔离在本阶段做 |
| env_setup | devconfig 合并+dpi_init+停进程 | 7 处 | restart 兜底/oversea_switch 参数化；bzip 杀进程留在业务函数（env 后就地调用） |
| deploy_common_config | pcip/house/common.ini/yd/commoninfo | 4 处 | 排除 bzip_ipsegs（IPRangeSet 独立文件）；reportrule 下发归此组件（监听启动留在业务函数发包前） |
| clear_upload_dirs | 清上报目录 | 5+ 种写法 | **LogSource.clear() 方法承载**，时序由调用位置决定（audit 发前/log_key 发后） |
| parse_uploadrule2 | 整行拆解+行选择器 | 4 处 | 列宽/selector 参数化；统一变量命名 |
| deploy_policies | 见第四节 | 5 处 | - |
| send_pcaps | pcap 收集+发包 | 4 处 | mbps/无包策略参数化 |
| wait_for | 声明式等待列表 | 5 种编排 | 失败策略是等待条件属性：UploadDone(srcs, on_fail="raise"/"continue") |
| fetch_and_unpack | 拉取+解压 | 4 处 | zip_complete 重试合并；tmpdir 清理统一 |
| parse_log | 格式分支+分组回调 | 4 处 | - |
| verify_and_write | 核对包装+写回 | 4 处 | only_write 参数化；含期望值回写 Excel 子组件 |

**数据类契约**（新增，复审优化项）：组件间传 `PolicyRow` / `RuleFileBatch` / `LogSource` 三个 dataclass，替代裸 tuple/dict。

---

## 四、多类型策略统一下发（policy_deploy 扩展）

### 4.1 注册表（13 类英文定稿，代码常量+导入期校验）

| 英文 key | 规则文件 | subst | stat | md5check |
|---|---|---|---|---|
| `monitor` | eu_policy.rule | marex-full | get_policy_total | F |
| `filter` | eu_policy.rule | marex-full | get_policy_total | F |
| `pcap_capture` | pcapdump.rule | marex-full | get_policy_total | F |
| `traffic_mirror` | mirror.rule | marex-full | get_policy_total | F |
| `cross_border_block` | vpn_block.rule | marex-full | get_policy_total（+oversea 偏移，注册表字段） | F |
| `antifraud_block_domain` | fz_block.rule | fz_block_fields | adms_allrule_num | T |
| `antifraud_block_ip` | ip_block.rule | commandId-head | adms_allrule_num | T |
| `antifraud_monitor_domain` | fz_monitor.rule | commandId-head | adms_allrule_num | T |
| `antifraud_monitor_ip` | ip_monitor.rule | commandId-head | adms_allrule_num | T |
| `antifraud_blur_match` | fz_blurmatch.rule | marex-blur | adms_allrule_num | T |
| `antifraud_action` | fz_action.txt | raw | none（仅 sleep） | T |
| `antifraud_template` | fz_template.txt | raw | none | T |
| `ip_segment` | ip_segment.txt | raw | none | T |

命名空间：普通域 `[业务名]` / 跨境域 `cross_border_[动作]` / 反诈域 `antifraud_[动作]_[对象]`。_add/_del 变体=基础 key+后缀。**表头列名保持中文（策略ID/策略类型/策略），列值用英文 key。**

### 4.2 接口

```python
extract_policies(cases, *, policy_col="策略", type_col="策略类型", id_col="策略ID",
                 infer_type=False, id_mode="column", first_row_only=False,
                 col_as_type=False, split_lines=True)
aggregate_policies(rows, ctx) -> {rule_file: RuleFileBatch}   # 含明文副本（业务钩子读）
deploy_policies(agg, dpi, stat, *, clear_scope="loaded",
                extra_clear=None)   # extra_clear: 只清不载清单（fz_block 形态）
```

**ACTION_TO_TYPE 反查映射**（老写法适配器）：
```python
ACTION_TO_TYPE = {("eu_plc","monit"):"monitor", ("eu_plc","filt"):"filter",
                  ("mirr",None):"traffic_mirror", ("pcapdump",None):"pcap_capture",
                  ("vpn_block",None):"cross_border_block"}
```

### 4.3 聚合语义（核心）

**策略类型 -> 规则文件多对一归组**：monitor+filter 同进 eu_policy.rule 合并去重，一次写入（分批会互相覆盖）。顺带修复 audit/bzip 现状 policy_dict 累积重复 bug（独立 commit 先行）。

audit 9 行推演：monit2+filt2 -> eu_policy.rule(4条)、mirr2 -> mirror.rule、pcapdump3 -> pcapdump.rule，四阶段等价复现（已验证）。

### 4.4 用例表达（写法 C 新标准 + 三形态适配）

| sheet 写法 | first_row_only | split_lines | 类型来源 | ID 来源 |
|---|---|---|---|---|
| 老 monitor/filter | True | True | sheet 名默认 | commandId 列 |
| 老 audit/bzip | False | True | 逐行反查 | 随机（保持现状） |
| **新标准 C** | **False** | **False**（推荐单行单条） | **策略类型列（英文）** | **策略ID 列** |
| gwfz 17 列 | False | - | 列名别名 excel_cols | commandId |

类型空/写错：反查兜底 -> 报错列出该行内容（不静默跳过）。**存量一次性变更**（阶段1）：policy_deploy 3 个中文 key 改英文 + log_active 调用 + actdomain发包 3 个单元格值。

---

## 五、audit 期望值正向推导（彻底移除 dpi.log）★ 本版核心变化

### 5.1 设计决策（用户拍板，三点确认）

1. **测试默认上报功能正常（不丢不失败），不验证漏传**
2. **期望值从"上报规则"正向推导**（不按策略类型推导--访问日志/活跃日志等无策略日志也要统计）
3. **比对语义 = 逐条对照、不点数**：收到的每条记录必须符合某个标准（对不上=Failed）；该收的没收到不管（默认没丢）

删除 dpi.log grep 全部逻辑（log_audit.py:446-523 约 80 行，含三套运营商模板）。

### 5.2 推导流程（按上报规则，4 步）

**第 1 步：输入 = sheet 的 uploadrule 全部行**（每行 = 一类会被上传的文件）。策略组件与期望推导彻底解耦。

**第 2 步：逐行 src -> fileType（集合制，SRC_FILETYPE 表）**：

| src | fileType 期望 | 说明 |
|---|---|---|
| /dev/shm/sess/YDXML_IS | **{4, 5, 11}** | 承载监测/过滤/镜像三种 XML，传哪种算哪种 |
| /dev/shm/sess/pcap/0x04a1、a3、a5 | **{12, 13, 14}** | 按 way 分 |
| /dev/shm/sess/ACCESSTempt/EU_ACCESS_LOG | 3 | 访问日志（无策略也统计） |
| /dev/shm/sess/IS/ACTIVESTATE | {8, 25, 28, 29, 30} | 活跃（无策略也统计） |
| /dev/shm/sess/IS/AUDIT | **排除** | 审计文件自身的上传不生成期望（保持现状 grep -v AUDIT 语义，用户确认） |
| （其余 src 按需扩表） | - | 24 种真实 src 已收录 |

deviceType 由 fileType 联动（11/12/13/14->8 否则 1）。

**第 3 步：每个文件类展开 operateType 固定 3 行**（1=上传/3=完成/2=关闭，设备审计日志规约）。

**第 4 步：拼完整期望模板**（15 字段来源）：

| 字段 | 来源 |
|---|---|
| version/idcId/houseId/deviceId | common.ini（deviceId 补零 6 位） |
| ipAddress | xsa.json dev_ip |
| logType | "1"（审计日志自身类型，固定） |
| deviceType | fileType 联动 |
| fileType | 第 2 步集合 |
| fileName | **运营商 pattern**（配置项 audit_filename_pattern，移动 `\d{8}_\d{6}_\d{20}\.xml`） |
| operateType | 1/3/2 固定展开 |
| logId | len_ 长度 17 |
| operateTime/timeStamp | time_ 时间窗 |

（现状模板写死的假值 logId/时间借这次清掉，全部走 len_/time_/pattern_ 机制）

### 5.3 比对语义（模板覆盖制，用户确认）

```
for 每条实际审计记录:
    在期望模板清单里找覆盖它的（fileType∈集合 + operateType 相等
                                  + fileName 匹配 pattern + 其余字段相等）
    找不到 -> Failed（多出/字段错）
模板未被任何实际记录命中 -> 不管（默认上报正常，不查丢失）
同一模板可被多条实际记录复用（传 5 个 XML = 5 条都命中 YDXML_IS 模板）
```

**一句话：只验证收到的每条都对，不验证该收的都到了。**

### 5.4 实现形态

```
ExpectationSource 插件:
  ├── excel_source      （Excel exp_ 列，默认）
  ├── derived_source    ★ audit 新用：uploadrule 行 -> 期望模板清单
  │     （audit_filename_pattern 按运营商配置，用户确认收尾方式）
  └── (dpilog_source 已删除)
```

**compare_exp 新增 `pattern_` 前缀字段**（与 len_/time_ 同族）：
```python
# 配置: audit_filename_pattern = \d{8}_\d{6}_\d{20}\.xml
# 比对: re.fullmatch(期望模式, 实际值) 成功->Pass 失败->Failed
```

**audit 验证语义（改造后）**：sftp 实际收到的审计日志内容逐条对照推导模板。

### 5.5 联通/电信 socket 场景的兼容处理（细读代码后修正）

log_audit.py:638-682 是**联通/电信的兼容性处理，不是可删的对账**：

| 代码段 | 真实作用 | v4.2 处理 |
|---|---|---|
| :660-682 期望构造循环 | 联通/电信 **dpi.log 拿不到 fileName**（audit 走 0\|2 模式），从**实际收到的记录借文件名**构造期望（期望和实际同 fileName 必然对上） | **derived_source 的 pattern 模式比对可覆盖此场景**（模式比对不需要具体文件名）。联通/电信文件名结构不同（`0x31+0x03a0+...`），audit_filename_pattern 按运营商各配一个模式即可 |
| :640-647 sockettype2log 收集 | 仅联通/电信+非评测：收集 socket 上报的 FileType 4/5 文件名（给上行构造用） | 随上行构造一起被 derived_source 替代 |
| :656-659 两条 mark 检查 | 检查"设备内部统计>0 时实际**恰好收到 1 个** type4/5 文件"（防 socket 上报缺失/重复） | **行为决策待定**：与"默认上报正常不查数量"语义冲突，但属现网质量检查点。默认保留（归入 Verifier 插件的联通/电信 socket 专项），是否删除由实施时用户确认 |

**结论**：删 dpi.log 主体逻辑（:446-523）成立；:638-682 的期望构造被 derived_source+pattern 替代（需联通/电信各配 pattern 并真机验证）；两条 mark 检查默认保留待定。

### 5.6 bzip 不受影响

bzip 期望源=logserver 反推（四元组聚合统计），与 dpi.log 无关，保持原样。

---

## 六、日志来源定位

```python
locate_log_sources(sheet_name, config, houseid, *, ctx=None, selector=None) -> list[LogSource]
# ctx 携带策略推导的 logtype（YDXML_IS 的 4/5/11 从策略来）
# ★ 注意：这是"收日志算目录"的路径（log_key/log_active 用），与第五节 audit 期望推导
#   （已解耦策略、只看上报规则）是两条独立路径，勿混淆
# selector 行选择器（first / contains-AUDIT / 常态+评测双份）
# ispc 双路：内部同时读 uploadrule_pc，按 ispc 返回 cur/other（保留清空另一路语义）
# LogSource 自带 .clear(logserver) 方法（定位+清空合一）
```

src2logtype 扩展表收录 24 种真实 src（含 _PC 评测/BNS/ADMS_LOG/S_IS）。路径模式 4 类：`0|0|3&1|1|3`=date-only、`1|21|3`=houseid/logtype/date、`1|9`=waytype、其余=base。移动 7 行/电信 12 行推演与现状一致（已验证）。

---

## 七、配置架构优化（4 项增量，库式下不需要模板层）

| # | 优化 | 内容 | 收益 |
|---|---|---|---|
| 1 | 死键清理 | 删除 `*_confirmflag`(19个)/`monitor_dir`/`ircs_*` 等零消费键 | 配置少 25+ 行噪音 |
| 2 | 默认值内化 | sendpktsmode/exist_head/compression 等全文件一致的值进代码 DEFAULTS | 必填 19 -> 约 10 项；模板带注释（不填用默认） |
| 3 | 同文件显式引用 | `filter_uploadrule = @monitor`（仅同文件内解析，绝不跨文件） | 相似 sheet 从抄 19 项降到写 2-3 项 |
| 4 | 排版规范 | 公共参数 -> 各 sheet 分组带注释（空行跳过已验证） | 可读性 |

---

## 八、契约冻结与并发

- 冻结：p_excel 五键、`{sheet}_xxx` 键名、SheetHandler.execute 协议、业务函数默认参数
- 连接：组件每次调用自建连接（共享池不做，socket 无锁）
- 日志：LoggingScope 统一 finally + contextvar（本阶段做，不留阶段 3）
- 行为修复独立 commit 先行：audit/bzip 去重 bug、中文 key 改英文、pcapdump spath bug

---

## 九、新业务接入成本（真实数字）

新业务"X日志"（同族：发包+策略+新目录+XML 核对）：
- **代码 80-120 行**（一个线性编排函数）+ SHEET_HANDLERS/SHEET_GROUPS 注册 2-4 处
- **配置约 10 项**（默认值内化后）+ 用例表头设计（exp_/act_ 列名即核对逻辑，含 pattern_/time_ 模式字段）
- 新策略类型：注册表 1 行（4 字段）+ dpi_constants 路径 + 复用 4 种替换方式
- 收益临界：与 monitor/active 同族最大；全新验证模式收益为零
- 迁移期：阶段完成前新业务继续抄模块（双份成本需接受或排期）

---

## 十、实施路径（3 阶段）

| 阶段 | 内容 | 验证 | 回滚 |
|---|---|---|---|
| **1 纯函数+行为修复** | 注册表英文化（3 key+调用+3 单元格）、audit/bzip 去重 bug 修复（独立 commit）、extract/aggregate（cell 切分/逐行 infer/明文副本/extra_clear）、locate_log_sources（selector/ispc）、derived_source+pattern_ 字段、parse_uploadrule2 | 离线 golden（fixture=现有 7 用例文件只读，输出录制基线，变更 diff 审查） | git revert |
| **2 组件库+模块迁移** | 12 组件 + LoggingScope contextvar；迁移顺序 **bzip -> audit（期望源换 derived_source，删 dpi.log 段）-> log_key 最后（特判就地保留）-> log_active 编排** | 最小验证集：accesslog + monitor(电信文件) + audit + bzip + gwfz_accesslog（覆盖 socket/gwfz/正向推导）| 按模块回退 |
| **3（可选）** | 共享连接池（加锁）等 | 真机并发 | 双跑开关 |

---

## 十一、成立性总结

**审查确认**：12 组件逐字重复为真；注册表 5 参数覆盖 4 种旧形态；定位 3 处收敛点+推演一致；audit 9 行聚合推演通过；policy_deploy 先例（git 实证 50 分钟/11 单测）。

**v4.2 关键决策**：库式组合（砍骨架钩子）/ 13 类英文注册表 / 写法 C 新标准 / **audit 期望正向推导+删 dpi.log（用户拍板：默认上报正常不查漏传）**/ pattern_ 模式字段 / 配置 4 优化 / 真实成本数字。
