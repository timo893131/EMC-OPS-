# 驗收清單（對照規格 v1.0）

本文件逐條對照規格書的驗收標準，列出證據（檔案或指令）與狀態。
狀態：✅ 已完成並可重現 · 👤 需作者本人完成（無法由程式碼代勞）。

最後一次全面檢查：2026-12-07，在乾淨 clone 上（Python 3.12）從 `make install` 跑到
`make bench`，結果見文末〈乾淨環境重現紀錄〉。

## 1. 里程碑驗收（§9）

| 里程碑 | 驗收標準 | 證據 | 狀態 |
|---|---|---|---|
| M0 骨架 | `make demo-data` 可產生資料 | `make demo-data` → `wrote 21 runs and 12 cases to data/demo` | ✅ |
| M0 | 限值檔通過 schema 驗證 | `make validate-limits`（5 個檔全部 OK）；`tests/unit/test_limits_schema.py` | ✅ |
| M1 分析核心 | core 覆蓋率 ≥ 90 % | `make cov` → `emc_labops/core` **99 %** | ✅ |
| M1 | 邊界頻點取較嚴格值 | `tests/unit/test_limits_eval.py::test_limit_values`（230 MHz、3 GHz、5 MHz、88 MHz 邊界案例） | ✅ |
| M1 | log 內插 | `test_log_interp_geometric_midpoint`、`test_log_interp_known_value`、hypothesis `test_log_segment_monotone_and_bounded` | ✅ |
| M1 | NEEDS_QP | `tests/unit/test_margin.py::test_needs_qp_when_pk_over_qp_limit_without_qp` | ✅ |
| M1 | 諧波推測 | `tests/unit/test_harmonics.py` | ✅ |
| M1 | hypothesis：measured 上升時 margin 單調下降 | `tests/unit/test_margin.py::test_margin_monotonically_decreases_with_measured` | ✅ |
| M1 | CLI `emc-labops analyze run.csv` | `emc-labops analyze data/demo/runs/AUR-EVT-RE.csv`；`tests/unit/test_cli.py` | ✅ |
| M2 服務與報告 | API 測試通過 | `tests/api/test_api.py`、`tests/api/test_pages.py` | ✅ |
| M2 | 報告 golden file 測試 | `tests/golden/test_reports_golden.py` | ✅ |
| M2 | 乾淨環境 `docker compose up` 後 5 分鐘內走完「上傳 → 分析 → 比對 → 下載報告」 | CI `docker` job 每次 push 都 build 映像並等 `/health` 回 200；流程本身由 `tests/api/test_api.py`（upload / compare / reports）覆蓋 | ✅ CI · 👤 建議驗收時本機實際跑一次 |
| CS50 | 2026/12/31 23:59 UTC 前提交 3 分鐘內影片 | — | 👤 |
| M3 案例庫、RAG、MCP | `make eval` 產出 Hit@3、引用正確率、拒答率 | `make eval` → `eval/results/2026-12-07.json`（另含 MRR、nDCG@3、誤拒率） | ✅ |
| M3 | MCP 工具能在 MCP client 中實際呼叫 | `tests/unit/test_mcp.py`：以官方 MCP SDK client 呼叫全部 5 個工具（`test_tool_calls`），並以 stdio 子行程實際啟動 server（`test_stdio_server_process`） | ✅ · 👤 Claude Desktop 實機截圖 |
| M4 收尾 | CI 全綠 | GitHub Actions `CI`（test + docker 兩個 job） | ✅ |
| M4 | README、架構圖 | `README.md`、`docs/architecture.md` | ✅ |
| M4 | 90 秒 demo 影片 | `docs/media/demo.mp4`（無聲加字幕；問答畫面是較早版本） | ✅ · 👤 可視需要重錄有旁白版本 |
| M4 | bench 結果 | `make bench` → 0.73 s（Python 3.13）；Python 3.12 乾淨 clone 兩次 0.88 s、1.08 s | ✅ · 👤 筆電實測數字 |
| M4 | 依 README 從零重現 | 文末〈乾淨環境重現紀錄〉 | ✅ |
| M4 | README 的數字都附重現指令 | README〈Measured results〉每列最後一欄 | ✅ |

## 2. 硬性限制（§3）

| 限制 | 檢查方式 | 狀態 |
|---|---|---|
| 不得使用公司資料 | 全部示範資料由 `scripts/generate_demo_data.py` 以固定種子產生；產品名皆虛構；全 repo 搜尋公司／客戶名稱無結果 | ✅ |
| 個人時間、個人設備；不宣稱已在某公司上線 | README 與 `docs/deploy.md` 只寫 "designed for on-premises / intranet deployment" | ✅ · 👤 開發環境由作者自行確認 |
| 標準限值的版權處理 | `limits/*.yaml` 每個檔都有來源與「需以正式標準核對」；README〈Limitations〉要求以合法取得的標準核對 | ✅ |
| 離線可用 | 匯入、分析、報告、關鍵字搜尋不需網路；CI 的 eval 以 `EMC_LABOPS_LLM_ENABLED=false`、無模型執行；沒有 API key 時回答為擷取式 | ✅ |
| 不放密鑰 | `.env.example` 存在、`.env` 在 `.gitignore`；key 只從環境變數讀取 | ✅ |
| 數字只寫自己量到的 | README 每個數字都附 `make` 指令；結果檔在 `eval/results/` | ✅ |

## 3. 功能規格（§5）

| 項目 | 證據 | 狀態 |
|---|---|---|
| 5.1 標準 CSV、中繼資料 YAML、匯入器外掛、模擬儀器格式 | `emc_labops/importers/standard_csv.py`、`sim_instrument.py`（文件註明為自製模擬格式）；`tests/unit/test_importers.py` | ✅ |
| 5.1 錯誤回報列、欄、原因 | `tests/api/test_api.py::test_upload_validation_errors` | ✅ |
| 5.2 限值 YAML（flat/log、邊界取嚴） | `limits/`（CISPR 32 RE 3 m／10 m、CE；FCC 15 RE 3 m、CE）；規則寫在 README〈Rules in one place〉 | ✅ |
| 5.3 Margin、判定、峰值、比對、諧波、趨勢 | `emc_labops/core/`；對應單元測試 | ✅ |
| 5.4 REST API（全部 9 個端點）、OpenAPI、6 個頁面、SQLite／PostgreSQL、Alembic | `emc_labops/api/`、`emc_labops/web/`、`emc_labops/db/migrations/`；`tests/unit/test_migrations.py` | ✅ |
| 5.5 HTML／PDF 報告、Excel 峰值表 | `emc_labops/reports/`；golden 測試 | ✅ |
| 5.6 案例庫、混合檢索（BM25＋Qdrant）、必附引用、低於門檻拒答、LLM 抽象 | `emc_labops/rag/`；`docs/decisions.md`（選 Qdrant 的理由）；`docs/rag-evaluation.md` | ✅ |
| 5.6 自寫 EMC 除錯筆記 5–10 篇 | `knowledge/notes/`（自行撰寫，中文附英文翻譯行） | ✅ |
| 5.6 評測（規格約 20 題） | 140 題：dev 22 題＋5 個保留測試集 118 題 | ✅ |
| 5.7 MCP server，5 個唯讀工具 | `emc_labops/mcp_server.py`（`readOnlyHint`）；`tests/unit/test_mcp.py` | ✅ |
| 5.8 合成資料產生器（固定種子、改善前後、3 產品 × 3 build × RE/CE、10–15 筆案例） | `scripts/generate_demo_data.py`；`tests/unit/test_demo_data.py`；12 筆案例 | ✅ |

## 4. 非功能需求（§6）

| 項目 | 證據 | 狀態 |
|---|---|---|
| 部署：`docker compose up`、multi-stage、非 root | `Dockerfile`（`build`／`runtime` 兩階段，`USER labops`）、`compose.yaml` | ✅ |
| 設定：環境變數或 `config.yaml` | `config.yaml`、`emc_labops/config.py`、`.env.example` | ✅ |
| 離線：embedding 模型可預先下載或掛載 | `make model`；`docs/deploy.md` | ✅ |
| 可追溯：SHA-256、匯入時間、工具版本印在報告 | `reports/templates/run_report.html`、`compare_report.html`、Excel `source_sha256`／`tool_version` | ✅ |
| 日誌：JSON 結構化；`/health` 回報 DB 與索引 | `EMC_LABOPS_LOG_JSON`；`api/routes_system.py` | ✅ |
| 效能：1 萬點匯入＋分析 < 2 秒 | `make bench` → 0.73 s／0.88 s | ✅ |
| 安全：大小上限、副檔名白名單、路徑穿越防護、不執行上傳內容 | `config.max_upload_mb`、`api/uploads.py`；`test_upload_validation_errors` | ✅ |

## 5. README 必備內容（§10）

| 項目 | 位置 | 狀態 |
|---|---|---|
| 痛點與解法＋頻譜圖＋比對報告截圖 | README 開頭、`docs/img/spectrum.png`、`docs/img/compare-report.png` | ✅ |
| 快速開始（docker compose、demo 資料） | README〈Quick start〉 | ✅ |
| 架構圖 | README〈Architecture〉、`docs/architecture.md` | ✅ |
| 量測結果表（bench、評測、測試數、覆蓋率，附指令） | README〈Measured results〉 | ✅ |
| 限制與聲明 | README〈Limitations and disclaimers〉 | ✅ |
| MCP 使用範例 | README〈MCP server〉（設定檔＋實際回應） | ✅ · 👤 實際對話截圖或錄影 |

## 6. 履歷模板（§11，已用實測數字填入）

> **EMC LabOps｜個人專案**（Python、FastAPI、SQLAlchemy、Docker、pytest、RAG、MCP）
> 為 EMC 實驗室設計的測試資料平台：匯入 EMI 掃描資料，自動計算 Margin 與 PASS／FAIL／需 QP 複測，比對重工前後差異並推測時脈諧波來源，輸出 HTML/PDF/Excel 驗證報告。案例庫採混合檢索 RAG，回答附引用；在 **30** 題保留測試集中 Hit@3 為 **100 %**，引用正確率為 **85 %**（寬鬆計算 95 %）。提供 MCP server 供 AI Agent 查詢。以 Docker Compose 一鍵部署、可離線運作；共 **169** 項測試，core 覆蓋率 **99 %**；1 萬點掃描檔匯入加分析耗時 **0.73** 秒。

數字來源與重現：

* Hit@3、引用正確率：`make model && make eval` → `eval/results/2026-12-07.json` 的 `by_split.test`。
  全部 140 題（含調參用的 dev）為 Hit@3 100 %、引用正確率 92 %；履歷建議只寫保留測試集，較保守。
* 測試數、覆蓋率：`make test`、`make cov`。
* bench：`make bench`（雲端 VM，4 vCPU）。**面試前請在自己的筆電重跑並改用該數字。**

## 7. 作者本人待辦

1. 本機執行 `docker compose up`，計時走完「上傳 → 分析 → 比對 → 下載報告」（M2 驗收）。
2. 在 Claude Desktop 設定 MCP（README〈MCP server〉的設定檔），截一張實際對話圖放到 `docs/img/`。
3. 在自己的筆電跑 `make bench`，更新 README 與履歷的秒數。
4. CS50 期末影片：2026/12/31 23:59 UTC 前提交。
5. （可選）重錄 demo 影片，讓問答畫面與目前版本一致。

## 乾淨環境重現紀錄

2026-12-07，從 GitHub 重新 clone（commit `ea03251`），Python 3.12.3 新 venv：

| 步驟 | 結果 |
|---|---|
| `make install` | 成功 |
| `make demo-data` | 21 runs、12 cases |
| `make validate-limits` | 5 個限值檔全部 OK |
| `make lint` | ruff：93 個檔案格式正確 |
| `make typecheck` | mypy：no issues |
| `emc-labops analyze` | `AUR-EVT-RE` 10,009 點，FAIL，最小 margin −3.70 dB |
| `emc-labops harmonics` | 336 MHz → USB2 PLL ref (48 MHz) × 7（候選） |
| `make cov` | 169 passed；總覆蓋率 96 % |
| `make eval`（無模型，BM25） | 140 題 Hit@3 1.00、引用正確率 0.93、拒答率 0.97；與 repo 內 `eval/results/2026-12-07-bm25.json` 數字完全一致 |
| `make bench` | 服務路徑匯入＋分析 1.08 s（中位數，Xeon 2.10 GHz × 4），低於 2 秒門檻 |
