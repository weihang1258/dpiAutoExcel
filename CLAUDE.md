# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## ⚠️ 重要原则：禁止发散生成数据

**在处理代码迁移、数据填充、功能扩展时，必须遵守以下规则：**

1. **只保留原始文件中实际存在的数据** - 如果原始文件没有某个数据，必须先确认来源
2. **禁止"补充"或"完善"数据** - 遇到缺失数据时，不要自己做假设或推断
3. **不确定的数据直接删除** - 不要猜测或"合理推断"缺失的内容
4. **先确认，再行动** - 不清楚的事情必须先问用户或找到确切来源
5. **迁移时保持原样** - 从旧代码迁移到新代码时，只做结构重组，不做内容扩充

## Project Overview

dpiAutoExcel is an Excel-driven DPI (Deep Packet Inspection) automated testing framework. Test cases are defined in Excel files, executed against remote DPI devices, and results are written back with color-coded pass/fail status.

## Common Commands

```bash
# Run a test Excel file
python main.py -f 用例_移动.xlsx

# Run specific sheet
python main.py -f 用例_移动.xlsx -s install

# Run multiple sheets (comma-separated)
python main.py -f 用例_移动.xlsx -s install,accesslog

# Generate batch execution scripts
python main.py -bat
python main.py -ps1

# Build Windows executable (recommended: full release pipeline)
python build_release.py

# Build exe only (quick, no packaging)
pyinstaller main_exe.spec --clean

# Web platform (DPI TestCenter) — start backend + frontend dev servers together
scripts/dev.bat            # Windows
./scripts/dev.sh           # Linux/Mac
# Backend only:  cd web && python -m uvicorn main:app --reload --port 8000
# Frontend only: cd web/frontend && npm run dev
# Initialize/seed web DB: cd web && python seed.py

# Install dependencies
pip install -r requirements.txt
```

Requires Python 3.8+ and Windows (xlwings depends on Excel). After PyInstaller build, `versions.json` must be placed alongside the exe. See `打包操作文档.md` for detailed build instructions.

## Architecture

### Directory Structure
```
business/         # 主业务逻辑 (install, pcapdump, eu_policy, log_*, mirrorvlan, bzip)
core/             # 核心测试逻辑 (excel_reader, result, comparer, pcap, tcpdump)
data/             # 数据比对器 (xml_comparer, dict_comparer)
device/           # 设备通信层 (dpi, socket_linux, ssh, tcpdump, hengwei, webvisit)
io_handler/       # 文件 I/O 处理 (excel, ftp_client)
monitor/           # 状态监控 (dpistat, tcpdump)
protocol/          # 协议处理 (pcap_analyzer)
utils/             # 工具模块 (common, dpi_helper, log_handler, rdm_extractor 等)
web/               # DPI TestCenter Web 平台 (FastAPI 后端 + Vue 3 前端，通过 adapters 桥接现有 CLI)
docs/              # 架构文档 (web-architecture.md)
```

### Two Communication Modes
The framework supports two ways to communicate with remote DPI devices:
- **Socket** (`device/socket_linux.py`): Binary protocol with length-prefixed JSON + gzip compression
- **SSH** (`device/ssh.py`): Standard SSH/SFTP for command execution and file transfer

### Class Hierarchy
```
SocketLinux  (device/socket_linux.py - base class)
├── Dpi       (device/dpi.py - DPI device control)
└── CheckDpiStat  (monitor/dpistat.py - stat file parsing)

SSHManager/VerificationSsh  (device/ssh.py - SSH operations)
```

### Data Flow
```
Excel Test Cases → core/excel_reader → business/* → core/result → Excel Report
                                         ↓
                                  device/socket_linux or device/ssh
                                         ↓
                                  Remote DPI Device
```

### Key Patterns
- **Excel-driven**: All test case data, config, and results flow through Excel files
- **Socket Protocol**: Uses struct-packed binary protocol with gzip-compressed JSON payloads
- **Dynamic Logging**: `DynamicFileHandler` allows switching log files at runtime for per-case logging
- **Stat Files**: DPI health is checked via `/dev/shm/xsa/*.stat` shared memory files
- **Sheet Handler Registration**: Each sheet type maps to a `SheetHandler` (wrapping a business function) via the `SHEET_HANDLERS` dict in `main.py`; `SHEET_GROUPS` groups them by category (日志/策略/其他/审计/安装/活跃日志). The web platform dispatches through the same dict via `web/adapters/execution_adapter.py`.

### Adding New Test Types
1. Create a new module in `business/` implementing a handler class
2. Register it in `SHEET_HANDLERS` in `main.py` mapping the sheet name to the handler
3. The handler receives parsed Excel data from `core/excel_reader`, executes via device layer, and returns results through `core/result`

### Socket Binary Protocol
- **Request format**: `<4-byte big-endian length><gzip-compressed JSON payload>`
- **Response format**: Plain JSON (not gzip-compressed)
- **Type codes** (sent as `type` field in JSON): 0=scapy_send, 1=cmd, 7=isfile, 8=upload, 9=download, 10=sftp_upload, 11=sftp_download

### Version Management
- `versions.json` stores FTP paths indexed by `category > project > version`
- Mode suffixes map to product categories:
  - `is`/`isbns` → Information Security (信息安全)
  - `bns`/`ns`/`bnsns` → Network Security (网络安全)
  - `ds` → Data Security (数据安全)
- `target_version` in Excel triggers auto-fetch from RDM platform via `utils/rdm_extractor.py`
- Different package prefixes have different version extraction logic: `ACT-DPI-EU-*` vs `ACT-DPI-ISE-*`

### Excel Test Case Structure
- **Sheet names** define test types: `install`, `accesslog`, `monitor`, `block`, `pcapdump`, `bzip`, etc.
- **Configuration sheet**: Contains device IP, credentials, mode, target version
- **Device Init Config sheet**: Pre-test device setup commands
- `core/excel_reader.parser_excel()` parses all sheets into a dict keyed by sheet name

### Web Platform (DPI TestCenter)

A FastAPI + Vue 3 management UI layered on top of the existing CLI handlers — it does **not** reimplement test logic. The bridge is the adapter layer.

```
Browser (Vue 3 + Element Plus)
  ↕ HTTP / WebSocket
FastAPI backend (web/)
  ↕ async SQLAlchemy
SQLite (data/testcenter.db)
  ↕ Adapters (web/adapters/)
Existing CLI code (business/*.py via SHEET_HANDLERS)
```

- **Backend** (`web/`): `main.py` (FastAPI entry, JWT dependency, lifespan), `api/` (14 routers), `services/` (business logic), `models/` (SQLAlchemy tables), `config.py` (`Settings` — DB URL, JWT, CORS, encryption key).
- **Frontend** (`web/frontend/`): Vue 3 + Vite + Element Plus + Pinia + ECharts; dev server on port 5173, backend on 8000, API docs at `/docs`.
- **Adapters** (`web/adapters/`) — the critical bridge to CLI:
  - `p_excel_builder.py` reconstructs the `p_excel` dict (same shape `parser_excel()` produces) from DB rows, so business handlers run unchanged.
  - `execution_adapter.py` reuses `SHEET_HANDLERS` from `main.py` to dispatch sheet → handler.
  - `log_adapter.py` injects a logging `Handler` that streams handler logs to WebSocket + DB.
  - `device_adapter.py` wraps `SocketLinux`/SSH connections.
- **Config override chain** (`services/config_resolver.py`): 6 levels — Library → DeviceGroup → Project → Category → Task → TaskCategory.
- **Execution** (`services/execution_service.py` + `result_collector.py`): ThreadPoolExecutor, 5-state machine, real-time progress over WebSocket (`api/ws.py`).

Design docs: `web/design/` (DB schema, API endpoints, execution engine) and `docs/web-architecture.md`.

## Important Modules

| Module | Purpose |
|--------|---------|
| `business/install.py` | DPI 安装/升级流程 |
| `business/pcapdump.py` | PCAP 抓包测试 |
| `business/eu_policy.py` | EU 策略测试 |
| `core/excel_reader.py` | `parser_excel()` 解析 Excel 返回 dict |
| `core/result.py` | `result_deal()` 处理测试结果 |
| `core/comparer.py` | 期望值与实际值比对 |
| `device/dpi.py` | DPI 生命周期管理 |
| `device/socket_linux.py` | 二进制 Socket 通信客户端 |
| `device/ssh.py` | SSH/SFTP 客户端 |
| `io_handler/excel.py` | Excel 封装 (xlwings) |
| `io_handler/ftp_client.py` | FTP 客户端 |
| `monitor/dpistat.py` | 解析 `/dev/shm/xsa/*.stat` 文件 |
| `data/xml_comparer.py` | XML 格式比对 |
| `data/dict_comparer.py` | 字典格式比对 |
| `utils/rdm_extractor.py` | RDM 平台发布路径提取 |
| `build_release.py` | 完整发布构建脚本（PyInstaller + 复制文件 + 打包 zip） |
| `打包操作文档.md` | 构建打包操作文档 |
| `utils/common.py` | 通用工具函数 |
| `web/main.py` | FastAPI 应用入口（生命周期、JWT 依赖、路由注册） |
| `web/adapters/p_excel_builder.py` | 从 DB 行重建 `p_excel` dict，桥接 Web → CLI handler |
| `web/adapters/execution_adapter.py` | 复用 `SHEET_HANDLERS` 分发 sheet 执行 |
| `web/services/execution_service.py` | 线程池执行引擎 + 5 态状态机 |
| `web/services/config_resolver.py` | 6 级配置覆盖链 |
| `web/services/result_collector.py` | 实时结果聚合与进度跟踪 |

## Development Notes

- **Windows only**: Uses xlwings which requires Excel and Windows
- **Base directory**: `get_base_dir()` handles both PyInstaller exe and source modes
- **Resource cleanup**: FTP, SSH connections use `__del__` for cleanup
- **NTP sync**: `ntpget()` syncs remote DPI time before tests
- **No automated test suite**: Validation is done by running Excel test cases against real devices, not unit tests
- **Report output**: Results are written to `report/` directory as color-coded Excel files with a statistics summary sheet
- **Logging**: Each module creates its own logger via `setup_logging()`. `install.py` injects `DynamicFileHandler` into multiple module loggers at runtime for per-case log files
- **RDM extraction**: `utils/rdm_extractor.py` uses Playwright (headless browser) to scrape version paths from the RDM platform, navigating iframes to reach project data
