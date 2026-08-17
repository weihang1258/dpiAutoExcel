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

## 本阶段产出 commit 对照
（按执行顺序列出 T0-T11 关键 commit 主题，便于验证时核对版本）

| 任务 | commit | commit 主题 |
|------|--------|-------------|
| T0 | `3841e9e` | feat: 注册表增加'过滤'类型，log_active ctx 按需构建，用例更新 |
| T1 | `39b14c6` | feat: 注册表13类英文化+中文别名兼容+ACTION_TO_TYPE映射+导入期校验 |
| T2 | `5b04fe1` | feat: substitute_policy 支持 commandId-head/marex-blur/raw 三种替换方式 |
| T3 | `f41a1aa` + fix `4f1d40b` | feat: extract_policies 支持 cell 切分/逐行反查/random ID/first_row_only；fix: action=None 显式抛 ValueError、log_active 传 split_lines=False 适配直读列 |
| T4 | `4c30565` | feat: extract_policies col_as_type 模式（gwfz 17 列名映射，用例零迁移） |
| T5 | `0ad4432` | feat: RuleFileBatch 明文副本 + deploy 支持 stat_offset/none/extra_clear/clear_scope |
| T6 | `c5a4bac` + fix `090792b` | fix: audit/bzip 策略归组去重，修复多用例累积重复下发 bug；fix: bzip 策略去重日志移到 encode 前，修复 join bytes TypeError |
| T7 | `dc992e8` | feat: locate_log_sources 纯函数（24 src 表/4 路径模式/selector/is_pc 标记） |
| T8 | `b384d31` | feat: compare_exp 新增 pattern_ 前缀正则模式比对字段 |
| T9 | `11fed5b` | feat: build_audit_expectations 正向推导（uploadrule->模板清单，删 dpi.log 依赖的地基） |
| T10 | `109ad28` + fix `2b72455` | refactor: bzip 策略段迁移统一组件（extract/aggregate/deploy），commandid2logfiletype 读明文副本；fix: extract_policies 新增 first_row_gate 适配 forward-fill 老形态，修复 bzip 迁移 14-条→1-条 Critical |
| T11 | 本文件 commit | docs: 阶段1真机验证清单 |