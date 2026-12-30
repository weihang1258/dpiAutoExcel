# DPI 自动化测试框架 - 组件化重构方案（v3）

> 状态：设计定稿（经 9 轮专家对抗审查 + 全量 sheet×配置矩阵反推修正）
> 数据基础：39 个用例文件（含评测目录 E:\DPI_SVN\8AutomatedTest\信安EU自动化3.1）、33 种 sheet、6 个代表性文件全维度矩阵

---

## 一、矩阵揭示的核心事实

### 1.1 运营商级差异是真实存在的

| sheet | 移动 | 电信 | 联通 |
|---|---|---|---|
| monitor | filetype=xml, sftp, 1\|21\|3 | filetype=空, **socket**, 0\|1\|0 | filetype=空, **socket**, 0\|1\|0 |
| accesslog | filetype=AVL, 0\|0\|3 | filetype=txt, tar.gz | filetype=txt, tar.gz |
| pcapdump_log | filetype=xml, dev=base | filetype=txt, tar.gz, dev=llcj_base,llcj_pcapdump | filetype=txt, tar.gz, dev=base,llcj_pcapdump |
| audit | 7 行 uploadrule | 12 行 + socket | 14 行 + socket |

**结论**：同一 sheet 跨运营商的 filetype/parser/uploadrule/reportrule 全不同。不能强行合并成一个业务模板。

### 1.2 pcapdump 和 pcapdump_log 是两个业务

| 维度 | pcapdump | pcapdump_log |
|---|---|---|
| filetype | pcap | xml/txt |
| devconfig | base,llcj_pcapdump | base |
| uploadsrc | pcap/0x04a1 | YDXML_IS |
| uploadex | 1\|9 | 1\|21\|3 |
| 引擎 | 逐用例型 | 整体型 |

**结论**：必须拆成两个独立业务。

### 1.3 audit/bzip uploadrule 跨运营商行数差异巨大

| 运营商 | audit 行数 | bzip 行数 |
|---|---|---|
| 移动常态 | 7 | 7 |
| 电信常态 | 12 | 12 |
| 联通常态 | 14 | 13 |
| 电信评测 | 21 | 21 |
| 联通评测 | 22 | 22 |

**结论**：uploadrule 不能拆到业务模板，必须整块保留 sheet 级。

### 1.4 跨境业务跨运营商一致

vpn_block/vpn_block_inner/dns_parse 在移动/联通/评测里都是 txt/tar.gz/base,oversea/1\|1\|3/OVERSEA。**真正一致，可合并。**

---

## 二、设计核心：业务模板 + 运营商变体

### 2.1 两层配置：业务共性 + 运营商变体

**业务模板只定义"业务共性"**（action/logtype/rule_file/引擎），**运营商差异作为变体覆盖**（filetype/parser/uploadrule/reportrule/compression/devconfig）。

一个文件对应一个运营商，读"业务_运营商"变体配置。不存在跨运营商场景。

### 2.2 运营商识别

从配置文件的 common_ini 的 dpimode 字段识别运营商：
- `com_cmcc_is` -> 移动
- `com_cucc_isbns` -> 联通
- `com_ctcc_isbns` -> 电信

程序启动时读 dpimode，确定用哪个运营商变体。

---

## 三、配置分层（5 层）

配置 sheet 从上到下：sheet 级 -> 业务模板（共性+变体）-> 公共参数 -> 配置集 -> 豁免区。

### 3.1 sheet 级配置区（最上）

```ini
# ============ sheet 级配置区 ============
# 业务映射
monitor_业务 = 监测业务
filter_业务 = 过滤业务
pcapdump_业务 = pcap抓包业务
pcapdump_log_业务 = pcap日志业务
mirrorvlan_业务 = 原始流量采集业务
mirrorvlan_log_业务 = 原始流量日志业务
audit_业务 = 审计业务
bzip_业务 = bzip统计业务
accesslog_业务 = 访问日志业务
s_accesslog_业务 = 访问日志S业务
block_业务 = 封堵业务
fz_block_业务 = 反诈封堵业务
fz_filter_业务 = 反诈过滤业务
vpn_block_业务 = 跨境业务
vpn_block_inner_业务 = 跨境业务
vpn_block_kk_业务 = 跨境科开业务
dns_parse_业务 = 跨境业务
actdomain发包_业务 = 活跃业务
gwfz_filter_业务 = 反诈业务
gwfz_monitor_业务 = 反诈业务
gwfz_accesslog_业务 = 反诈业务
gwfz_block_业务 = 反诈业务
install_引擎 = 旁路

# 引擎绑定
monitor_引擎 = 整体型
block_引擎 = 逐用例型
pcapdump_引擎 = 逐用例型
actdomain发包_引擎 = 联动型

# 评测开关（按 sheet，真实数据：移动8个/电信7个/联通10个 ispc=true）
monitor_ispc = true
filter_ispc = true
accesslog_ispc = true
# （audit/bzip ispc=true 但语义不是"用常态"，是改变日志类型归类）

# 联动组
actdomain发包_联动组 = actdomain入向,actdomain出向,acturl入向,acturl出向,actdomain
actdomain入向_业务 = 活跃业务入向
actdomain出向_业务 = 活跃业务出向
acturl入向_业务 = 活跃url业务入向
acturl出向_业务 = 活跃url业务出向
```

### 3.2 业务模板区（共性 + 运营商变体）

```ini
# ============ 业务模板区 ============

# --- 监测业务（共性）---
监测业务_action = eu_plc
监测业务_policy_type = monit
监测业务_rule_file = eu_policy.rule
监测业务_logtype = 4
监测业务_引擎 = 整体型

# --- 监测业务_移动（变体）---
监测业务_移动_filetype = xml
监测业务_移动_parser = xml
监测业务_移动_datatype = xml
监测业务_移动_devconfig = base
监测业务_移动_uploadrule = sftp  10.12.131.32 22  root yhce123!@#  /xdr/  /dev/shm/sess/YDXML_IS  is  1|21|3  12345
监测业务_移动_uploadrule_pc = sftp  10.12.131.32 22  root yhce123!@#  /xdr_pc/  /dev/shm/sess/YDXML_IS_PC  is  1|21|3  12345
监测业务_移动_reportrule =
监测业务_移动_compression = None
监测业务_移动_keyname = commandId
监测业务_移动_keyvalue = monitorResult.log.commandId
监测业务_移动_log_cyclefield = log
监测业务_移动_log_xmlprefix = <monitorResult>\s*<version>3.2</version>...
监测业务_移动_log_xmlsuffix = ...
监测业务_移动_sort_flag = srcIp,srcPort,url
监测业务_移动_ignore_fields =
监测业务_移动_length_fields = monitorResult.log.logId
监测业务_移动_time_fields = monitorResult.log.gatherTime,monitorResult.timeStamp
监测业务_移动_exist_head = None
监测业务_移动_sendpktsmode = scapy_send
监测业务_移动_confirmflag =

# --- 监测业务_电信（变体）---
监测业务_电信_filetype =
监测业务_电信_parser = socket
监测业务_电信_datatype = dict
监测业务_电信_devconfig = base
监测业务_电信_uploadrule = sftp  10.12.131.32 22  root yhce123!@#  /xdr/content  /dev/shm/sess/attach  is  0|1|0
监测业务_电信_reportrule = 1|224|31|0|56782|0|0|0|[10.12.131.81]:60001|1|is
监测业务_电信_sendpktsmode = scapy_send

# --- 监测业务_联通（变体）---
监测业务_联通_filetype =
监测业务_联通_parser = socket
监测业务_联通_datatype = dict
监测业务_联通_devconfig = base
监测业务_联通_uploadrule = sftp  10.12.131.32 22  root yhce123!@#  /xdr/content  /dev/shm/sess/attach  is  0|1|0
监测业务_联通_reportrule = 1|224|31|0|56782|0|0|0|[10.12.131.82]:30001|1|is
监测业务_联通_sendpktsmode = scapy_send

# --- 过滤业务（同监测，policy_type=filt, logtype=5）---
过滤业务_action = eu_plc
过滤业务_policy_type = filt
过滤业务_rule_file = eu_policy.rule
过滤业务_logtype = 5
过滤业务_引擎 = 整体型
过滤业务_移动_filetype = xml
过滤业务_移动_parser = xml
过滤业务_移动_datatype = xml
过滤业务_移动_devconfig = base
过滤业务_移动_uploadrule = sftp ... /xdr/  /dev/shm/sess/YDXML_IS  is  1|21|3  12345
过滤业务_移动_uploadrule_pc = sftp ... /xdr_pc/  /dev/shm/sess/YDXML_IS_PC  is  1|21|3  12345
过滤业务_移动_reportrule =
过滤业务_移动_keyvalue = filterResult.log.commandId
...

# --- pcap抓包业务（逐用例型，移动专用）---
pcap抓包业务_action = pcapdump
pcap抓包业务_rule_file = pcapdump.rule
pcap抓包业务_logtype = 11
pcap抓包业务_引擎 = 逐用例型
pcap抓包业务_移动_filetype = pcap
pcap抓包业务_移动_parser = pcap
pcap抓包业务_移动_devconfig = base,llcj_pcapdump
pcap抓包业务_移动_uploadrule = sftp ... /xdr  /dev/shm/sess/pcap/0x04a1  is  1|9  12345
pcap抓包业务_移动_compression = zip_complete
pcap抓包业务_移动_filetype = pcap
pcap抓包业务_移动_password = 12345

# --- pcap日志业务（整体型，跨运营商）---
pcap日志业务_action = pcapdump
pcap日志业务_rule_file = pcapdump.rule
pcap日志业务_logtype = 11
pcap日志业务_引擎 = 整体型
pcap日志业务_移动_filetype = xml
pcap日志业务_移动_parser = text
pcap日志业务_移动_devconfig = base
pcap日志业务_移动_uploadrule = sftp ... /xdr  /dev/shm/sess/YDXML_IS  is  1|21|3  12345
sftp ... /xdr  /dev/shm/sess/pcap/0x04a1  is  1|9  12345
sftp ... /xdr  /dev/shm/sess/pcap/0x04a3  is  1|9  12345
sftp ... /xdr  /dev/shm/sess/pcap/0x04a5  is  1|9  12345
pcap日志业务_移动_splitflag = |
pcap日志业务_电信_filetype = txt
pcap日志业务_电信_parser = text
pcap日志业务_电信_devconfig = llcj_base,llcj_pcapdump
pcap日志业务_电信_compression = tar.gz
pcap日志业务_电信_splitflag = |
pcap日志业务_电信_uploadrule = sftp ... /xdr  /dev/shm/sess/PCAPXDR/PCAPDUMP_IS  is  0|1|1
（多行...）
pcap日志业务_电信_reportrule = 1|224|31|0|56782|0|0|0|[10.12.131.81]:60001|1|is

# --- 跨境业务（跨运营商一致）---
跨境业务_action = vpn_block
跨境业务_rule_file = vpn_block.rule
跨境业务_引擎 = 整体型
跨境业务_filetype = txt
跨境业务_parser = text
跨境业务_datatype = None
跨境业务_devconfig = base,oversea
跨境业务_uploadrule = sftp ... /xdr/OVERSEA/VPN_BLOCK  /dev/shm/sess/OVERSEA/VPN_BLOCK  dpi  1|1|3
跨境业务_compression = tar.gz
跨境业务_splitflag = |
跨境业务_sendpktsmode = scapy_send

# --- 跨境科开业务（等120s，sheet级特判）---
跨境科开业务_action = vpn_block
跨境科开业务_rule_file = vpn_block.rule
跨境科开业务_引擎 = 整体型
跨境科开业务_filetype = txt
跨境科开业务_parser = text
跨境科开业务_devconfig = base,oversea
跨境科开业务_uploadrule = sftp ... /xdr/OVERSEA/VPN_BLOCK  /dev/shm/sess/OVERSEA/VPN_BLOCK  dpi  1|1|3
跨境科开业务_compression = tar.gz
跨境科开业务_splitflag = |

# --- 审计业务（uploadrule 整块保留 sheet 级）---
审计业务_logtype = 35
审计业务_引擎 = 整体型
审计业务_parser = text
审计业务_datatype = None
审计业务_devconfig = base
# uploadrule 不进模板，整块保留 sheet 级（7-22行跨运营商差异巨大）
# audit_业务 声明只用于"清空哪些日志目录"

# --- bzip统计业务（uploadrule 整块保留 sheet 级）---
bzip统计业务_引擎 = 整体型
bzip统计业务_parser = text
bzip统计业务_datatype = None
bzip统计业务_devconfig = base,bzip,llcj_mirrorvlan
bzip统计业务_filetype = txt
bzip统计业务_splitflag = |
bzip统计业务_sort_flag = act_type,act_srcIp,act_CommandId,act_filename
# uploadrule 不进模板，整块保留 sheet 级

# --- 活跃业务（联动型）---
活跃业务_引擎 = 联动型
活跃业务_parser = text
活跃业务_datatype = None
活跃业务_devconfig = base
活跃业务_uploadrule = sftp ... /xdr  /dev/shm/sess/YDXML_IS  is  1|21|3  12345
活跃业务_uploadrule_pc = sftp ... /xdr_pc/  /dev/shm/sess/YDXML_IS_PC  is  1|21|3  12345
活跃业务_sendpktsmode = scapy_send

# 活跃业务子业务（logtype 各不同）
活跃业务入向_logtype = 25
活跃业务出向_logtype = 28
活跃url业务入向_logtype = 29
活跃url业务出向_logtype = 30
活跃业务_logtype = 8

# --- 反诈业务（kafka + 17规则列，gzfz专用）---
反诈业务_引擎 = 整体型
反诈业务_devconfig = base,gwfz
反诈业务_filetype = txt
反诈业务_fileparsertype = kafka_list
反诈业务_parser = kafka
反诈业务_datatype = None
反诈业务_casetype = gwfz_log
反诈业务_kafkaschema = /opt/dpi/mconf/modelswitch/gz_model/gzgwjc.avsc
```

### 3.3 公共参数区

```ini
# ============ 公共参数区 ============
# 设备连接
ip_xsa = 10.12.131.32
port_xsa = 9000
ip_xdr = 10.12.131.32
port_xdr = 9000
host_scapy_send = 10.12.131.35
port_scapy_send = 9000
eth_scapy_send = enp135s0f0np0
ip_logserver = 10.12.131.32
port_logserver = 9000
pwd_logserver = yhce123!@#1
sftppath_logserver = /
pcap_path = /home/pcap_auto
ip_靶站A = 172.31.138.158
ip_靶站B = 10.12.131.182
eth_A = eth0
eth_B = eth0
ip_login_A = 172.31.139.147
port_login_A = 9000
ip_login_B = 10.12.131.183
port_login_B = 9000
NPB_host = 10.12.131.13
NPB_port = 22
NPB_username = root
NPB_password = embed220
NPB_inport = 1/f/41
NPB_outport = 1/f/39

# 功能参数
house_ipsegs = 100000000012345|56782|192.168.43.2|192.168.43.2
...
common_ini = [global_com]
idcId=A2.B1.B2-20100001
provinceId=42
houseid=100000000012345
deviceId=1002
[global_is]
authkey=...
secretkey=...
cryptvector=...
...

# 运营商模式规则文件（配置驱动，key 存在即下发，含空串）
ydcommoninfo_rule = A2.B1.B2-20100001|420000|QG02|100000000012345|is
...
commoninfo_rule =
eu_active_resource_rule = 270|56782|2
# access_log_rule：电信配 1|0，非电信无此 key（key 不存在才跳过）
access_log_rule =

# 评测 IP 段（公共参数，sheet 级控制）
# ispc=true 时下发配置内容，ispc=false/无 ispc 时置空（代码控制）
pcip_ipsegs = 10.1.1.1
10.1.1.2
...
```

### 3.4 配置集区

```ini
# ============ 配置集区（设备初始化参数，按 devconfig 逗号分隔合并） ============
# 合并规则：按逗号顺序合并，后段覆盖前段同 key
[base]
xsa_json.flow.tcp_fin_timeout_ms = 5000
...
[llcj_base]
...
[llcj_pcapdump]
xsa_json.pcapdump.sec = 10
[llcj_mirrorvlan]
...
[oversea]
...
[bzip]
...
[gwfz]
...
[rst]
...
[audit]
...
[mail]
[coap]
[base1]
[xdr_template_sec_limit]
```

### 3.5 豁免区

```ini
# ============ 豁免区（install，独立配置域，读取公共参数连接信息） ============
install_pcis = 0000:03:00.0
install_paths_scan_dpi = /home/dpibak,/var/dpi
install_path_dpibak = /home/dpibak
install_ftp_path_V1.0.6.2-1 = ftp://...
# 兼容老文件无前缀裸 key（pcis/paths_scan_dpi/ftp_path_*）
```

---

## 四、业务清单（17 个业务覆盖 33 种 sheet）

| 业务 key | sheet | action | logtype | 引擎 | 说明 |
|---|---|---|---|---|---|
| 监测业务 | monitor | eu_plc/monit | 4 | 整体型 | 移动xml/电信联通socket |
| 过滤业务 | filter | eu_plc/filt | 5 | 整体型 | 同监测 |
| 访问日志业务 | accesslog | 无 | 3 | 整体型 | 移动AVL/电信联通txt |
| 访问日志S业务 | s_accesslog | 无 | 3 | 整体型 | 联通专用 |
| pcap抓包业务 | pcapdump | pcapdump | 11 | 逐用例型 | 移动专用 |
| pcap日志业务 | pcapdump_log | pcapdump | 11 | 整体型 | 跨运营商 |
| 原始流量采集业务 | mirrorvlan | mirr | 11 | 逐用例型 | 移动专用 |
| 原始流量日志业务 | mirrorvlan_log | mirr | 11 | 整体型 | 移动xml/电信联通txt |
| 反诈过滤业务 | fz_filter | eu_plc+fz_block | 5 | 整体型 | 移动专用 |
| 反诈封堵业务 | fz_block | fz_block | - | 逐用例型 | 移动专用 |
| 封堵业务 | block | eu_plc/filt | - | 逐用例型 | 移动专用 |
| 审计业务 | audit | 混合 | 35 | 整体型 | uploadrule整块保留 |
| bzip统计业务 | bzip | 混合 | - | 整体型 | uploadrule整块保留 |
| 跨境业务 | vpn_block/vpn_block_inner/dns_parse | vpn_block | - | 整体型 | 跨运营商一致 |
| 跨境科开业务 | vpn_block_kk | vpn_block | - | 整体型 | 等120s |
| 活跃业务 | actdomain发包+联动组 | - | 25/28/29/30/8 | 联动型 | 5子业务 |
| 反诈业务 | gwfz_filter/monitor/accesslog/block | gwfz | - | 整体型 | kafka+17列 |
| 安装业务 | install/install1/install2 | - | - | 旁路 | 豁免 |

**未覆盖 sheet**：actresouce（1文件）、bzip(2)（1文件）、gzfz_block1（1文件，可能未运行）--标注"待确认/豁免"。

---

## 五、策略下发（三套逻辑）

### 5.1 逻辑 A：eu_policy 单独（封堵/逐用例）

保留现状（eu_policy.py:335-369）：逐用例独立下发，替换多 4 步（ip.dst/ip.src/4tuple/http.host），拨测+抓包验证。

### 5.2 逻辑 B：统一骨架（log_key/bzip/log_audit）

```python
def deploy_policies_by_group(policy_groups, dpi_xsa, stat_dpi_xsa,
                             replace_source="commandId", oversea_action=None):
    """统一策略下发：清空->等0->下发->等N
    policy_groups: {action: [策略bytes...]}  按 action 分组
    replace_source: "commandId"(log_key) / "random"(bzip/audit)
    oversea_action: "vpn_block"(log_key) / None
    """
    # 清空 + 按 action 逐个等0/下发/等N（带跨境偏移）
```

**参数化 3 个差异**：replace_source、oversea_action、policy_groups 粒度（单/多 action）。

**注意**：log_key 的"只取第一条 action"是语义变更（改后按 action 全分组），需迁移时标注。

### 5.3 逻辑 C：policy_deploy 四阶段（活跃日志）

保留现状（policy_deploy.py:159-183）：四阶段（清空->等0->下发->等N），注册表驱动，per-file md5check/stat。

**不并入统一骨架**：agg 按 rule_file 聚合（非按 action），per-file stat/md5check 无法用单值参数表达。

### 5.4 逻辑 D：gwfz 17 规则列（反诈专用）

保留现状（log_key.py:688-745）：17 个规则文件列，独立替换模式（commandId/marex/plain），md5check=True，不经 action2policyfile。

**独立第四套**：17 列既不走 eu_policy 也不走统一骨架。

---

## 六、日志解析（5 类 + 优先级 + bzip 后处理）

### 6.1 解析器分类与优先级

**分支优先级**：xml > kafka > socket > text > pcap（按代码级联顺序）

| 优先级 | parser | 触发条件 | 适用业务 |
|---|---|---|---|
| 1 | xml | filetype=xml + 无 splitflag | 监测/过滤（移动） |
| 2 | kafka | fileparsertype=kafka_list + kafkaschema | 反诈业务 |
| 3 | socket | 有 reportrule | 监测/过滤（电信联通） |
| 4 | text | 有 splitflag（含 xml+splitflag/AVL/txt） | 访问日志/pcap日志/审计/跨境 |
| 5 | pcap | filetype=pcap | pcap抓包 |

**关键**：
- xml+splitflag（actdomain/审计/mirrorvlan_log/pcapdump_log）走 **text**（按分隔符拆）
- socket 的 datatype 在 log_key 是 dict，在 log_active 是 list（字段精确比对）--**按引擎区分**
- kafka 需要 fileparsertype + kafkaschema 双键

### 6.2 解压方式（config compression 驱动）

| compression | 解压方式 | 业务 |
|---|---|---|
| tar.gz | tar -xzvf | 跨境/电信联通多数 sheet |
| zip | unzip（有 password 用 -oP） | 反诈 |
| zip_complete | unzip -oP 密码（带重试） | pcap抓包 |
| 无 + filetype=xml | decrypt_file_load 解密 | 监测/过滤（移动） |
| 无 + 其他 | 直接复制 | 访问日志 |

**XML 解密密钥**（authkey/secretkey/cryptvector）从 common_ini 解析（公共参数）。

### 6.3 bzip 聚合统计后处理

bzip 不是逐条解析，是按四元组 (commandid,sip,dip,dport) 聚合计数。text 解析器只管拆行，**聚合统计是 bzip 专用后处理步骤**，保留代码。

---

## 七、路径计算（纯计算函数 + 多步流程保留引擎层）

### 7.1 compute_upload_path（纯计算，一行一路径）

```python
def compute_upload_path(uploadex_field, sftppath, uploaddst, houseid, logtype, date,
                        waytype=None, commandid=None):
    base = sftppath.strip("/") + "/" + uploaddst.strip("/")
    if uploadex_field in ("0|0|3", "1|1|3"):      # 访问日志/跨境: date-only
        return f"{base}/{date}"
    elif uploadex_field == "1|21|3":              # 监测/过滤/审计/活跃
        return f"{base}/{houseid}/{logtype}/{date}"
    elif uploadex_field == "1|9":                 # pcap: waytype+commandid
        return f"{base}/{houseid}/{waytype}/{date}/{commandid}"
    else:                                          # 0|1|0/0|1|1/0|2: base
        return base
```

### 7.2 多步流程保留引擎层

compute_upload_path 只管"一行一路径"纯计算。以下多步流程**保留引擎层**：

| 多步流程 | 保留原因 |
|---|---|
| bzip 1\|21\|3 一行展开 4/5/11 三路径 | 硬编码展开，非业务组合自然结果 |
| bzip 0\|1\|0/0\|2 按 src 子串分类 | 需归到 monitor/filter/pcapdump 类别 |
| pcapdump_log darea->DAREA2PCAP_SRC 匹配+去重 | 多步流程 |
| spath_log（DPI 端源路径）计算 | pcapdump 和 log_key 的 spath_log 公式不一致 |
| audit 从 7 行挑"含 AUDIT 的行" | 整块保留 sheet 级 |

---

## 八、调度执行（4 引擎 + 联动组 + 特判 sheet 级）

### 8.1 四个引擎

| 引擎 | sheet | 说明 |
|---|---|---|
| 整体型 | monitor/filter/accesslog/audit/bzip/pcap日志/原始流量日志/跨境/反诈 | 策略一次下->全部包一次发->收日志->逐用例比对 |
| 逐用例型 | block/fz_block/pcap抓包/原始流量采集 | 每用例独立下发+验证 |
| 联动型 | actdomain发包 | 发包 sheet 连带 5 个收日志 sheet |
| 旁路 | install | 独立配置域 |

### 8.2 联动型引擎（跨 sheet 参数依赖）

```
联动型引擎:
  1. 读发包 sheet（actdomain发包）的业务 -> uploadrule/uploadex/清空目标
  2. 读联动组（5 个收日志 sheet）
  3. 环境初始化
  4. 策略聚合下发
  5. 全部包一次发（发包 sheet 的 uploadrule 提供路径参数）
  6. for 联动组每个收日志 sheet:
     - 查该 sheet 的业务 -> logtype（25/28/29/30/8）
     - 用发包 sheet 的 uploadex + 该 sheet 的 logtype 算路径
     - 收日志 -> 按 parser 解析 -> 逐用例比对
```

**关键**：路径参数（uploadrule/uploadex）来自**发包 sheet**，logtype/parser 来自**各收日志 sheet**。

### 8.3 特判是 sheet 级非业务级

```ini
# sheet 级特判（不进业务模板）
vpn_block_kk_额外等待 = 120        # 只有 vpn_block_kk 等，vpn_block 不等
dns_parse_xdr_filter = ...         # 只有 dns_parse 有
vpn_block_kk_eu_active_resource = ...  # 只有 vpn_block_kk 有
```

**特判放 sheet 级**，因为同一业务（跨境业务）不同 sheet 的特判不同。

### 8.4 联动组成员不可独立执行

actdomain入向/出向/acturl入向/出向/actdomain 不在 SHEET_HANDLERS，独立执行时跳过。配置驱动后需保留此语义（联动组成员标记"不可独立执行"）。

---

## 九、审计/bzip 特殊处理

### 9.1 uploadrule 整块保留 sheet 级

audit 的 uploadrule 跨运营商 7-22 行，bzip 7-22 行，含跨业务行。**不拆到业务模板，整块保留 sheet 级**。

### 9.2 audit_业务 声明只用于"清空目录"

```ini
audit_业务 = 审计业务,监测业务,过滤业务,pcap流量采集业务,原始流量采集业务,访问日志业务,活跃业务
```

程序读此声明，清空涉及业务的上报目录。但 **uploadrule 下发仍用 sheet 级整块**（7-22 行全下发），不拼装。

### 9.3 审计验证逻辑维持现状

- grep dpi.log 拿真实文件名（log_audit.py:449）
- dpimode 3 套模板保留代码（移动 15 字段/联通 10/电信 9）
- 特殊校验保留代码（sockettype2log/monitor_monitorlog_succ_cnt）

### 9.4 bzip 反向推导维持现状

bzip 期望值从日志服务器反向收集，实际值从设备 bzip 目录读取。**与审计的 grep dpi.log 完全不同，独立实现。**

### 9.5 ispc 对 audit/bzip 的影响

ispc=true **不是"用常态"**，是改变 commandid2logfiletype 归类（monit->monitor_pc/ismonitor_pc 等）。**audit/bzip 的 ispc 逻辑保留代码。**

---

## 十、评测模式（按 3 运营商 pc 文件逐 sheet 配置）

### 10.1 ispc 按 sheet（真实数据：移动8/电信7/联通10）

```ini
monitor_ispc = true
filter_ispc = true
accesslog_ispc = true
pcapdump_log_ispc = true
mirrorvlan_log_ispc = true
actdomain发包_ispc = true
audit_ispc = true       # 改变日志类型归类，不是"用常态"
bzip_ispc = true        # 同上
```

### 10.2 uploadrule_pc 写业务变体

```ini
监测业务_移动_uploadrule_pc = sftp ... /xdr_pc/  /dev/shm/sess/YDXML_IS_PC  is  1|21|3  12345
```

**电信/联通评测的 uploadrule_pc 格式不同**（8 字段行、bns mode、0|1|1 无日期），按运营商变体配置。

### 10.3 pcip_ipsegs 公共参数 sheet 级控制

```ini
pcip_ipsegs = 10.1.1.1
...
```

ispc=true 下发配置内容，ispc=false/无 ispc 置空（代码控制）。非 pc 文件有此 key 也不生效。

### 10.4 reportrule 与 ispc 共存

电信/联通评测同时有 reportrule + ispc=true。parser 选择规则：**有 reportrule 走 socket，与 ispc 无关**。ispc 只影响 datatype（ispc=true 时 log_key 不走 dict）。

---

## 十一、迁移策略

### 11.1 兼容层（business_key 获取链修复）

```python
def get_business_config(sheet_name, field, dpimode):
    # 1. 读 sheet 级业务映射
    business_key = config.get(f"{sheet_name}_业务")
    if business_key:
        # 2. 查业务_运营商变体
        carrier = dpimode_to_carrier(dpimode)  # com_cmcc_is->移动
        val = config.get(f"{business_key}_{carrier}_{field}")
        if val is not None:  # key 存在（含空串）= 用变体
            return val
        # 3. 查业务共性
        val = config.get(f"{business_key}_{field}")
        if val is not None:
            return val
    # 4. 回退 sheet 级（老配置兼容）
    return config.get(f"{sheet_name}_{field}")
```

**关键修复**：
- 用 `key in config`（key 存在性）而非 truthiness，区分"不存在=回退"vs"存在但空=不回退"
- 迁移期必须先给老文件加 `{sheet}_业务` 映射行，否则业务模板不被触达
- 运营商变体优先于共性

### 11.2 迁移步骤

1. 给老文件加 `{sheet}_业务` + `{sheet}_引擎` 映射行
2. 公共参数不动
3. 每个 sheet 的配置按业务归类搬到 `{业务}_{运营商}_xxx`
4. audit/bzip 的 uploadrule 保持 sheet 级整块
5. install 豁免
6. 迁移完成后删除 sheet 级重复配置（保留 audit/bzip uploadrule）

### 11.3 迁移映射表（每个业务一份，共 17 份）

以监测业务为例：

| 现有（sheet 级） | 迁移后 | 说明 |
|---|---|---|
| monitor_devconfig=base | 监测业务_移动_devconfig=base | 搬前缀+加运营商 |
| monitor_uploadrule=sftp... | 监测业务_移动_uploadrule=sftp... | 搬前缀+加运营商 |
| monitor_filetype=xml | 监测业务_移动_parser=xml | 改字段名 |
| monitor_keyname=commandId | 监测业务_移动_keyname=commandId | 搬前缀 |
| 无 | 监测业务_action=eu_plc | 从代码补 |
| 无 | 监测业务_logtype=4 | 从代码补 |
| monitor_业务=监测业务 | 新增 | 映射 |
| monitor_引擎=整体型 | 新增 | 引擎 |

---

## 十二、新增模块

| 模块 | 职责 |
|---|---|
| config/business_templates.py | 业务模板读取（共性+运营商变体+兼容层回退） |
| core/upload_path.py | compute_upload_path() 纯计算（一行一路径） |
| core/log_parser.py | 5 类解析器分发（xml>kafka>socket>text>pcap 优先级） |
| core/policy_deploy.py（扩展） | deploy_policies_by_group() 统一骨架（log_key/bzip/audit） |

---

## 十三、实施步骤（3 阶段）

### 阶段 1：抽公共函数（低风险）
1. compute_upload_path() 纯计算
2. parse_uploadrule 全量解析（不丢行）
3. 5 类解析器组件（含优先级）
4. deploy_policies_by_group() 统一骨架

### 阶段 2：业务模板层（中风险）
5. 配置 sheet 加业务模板区（17 业务 + 运营商变体 + 公共参数 + sheet 映射）
6. business_templates.py 读模板 + 兼容层（key 存在性判断）
7. log_key/log_active 迁移到模板配置
8. audit/bzip uploadrule 保持 sheet 级整块

### 阶段 3：调度声明化（中风险）
9. 4 引擎 + 联动组声明（含跨 sheet 参数依赖）
10. sheet 级特判（_额外等待/_xdr_filter 等）
11. SHEET_HANDLERS 改为读配置（含联动组成员不可独立执行）

---

## 十四、验证方式

- 移动_1070：monitor/filter/pcapdump_log/audit/bzip/vpn_block（常态）
- 评测目录 用例_移动_pc.xlsx：ispc/uploadrule_pc/pcip_ipsegs
- 评测目录 用例_电信_pc.xlsx / 用例_联通_pc.xlsx：电信联通评测（8字段行/bns/reportrule+ispc共存）
- 电信_1060：reportrule socket + access_log_rule
- 联通_1060：commoninfo_rule + s_accesslog
- gzfz_1050：kafka + 17 规则列
- 对比改造前后：上报目录计算一致、策略下发一致、解析结果一致
