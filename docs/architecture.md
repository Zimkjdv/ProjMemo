# ProjMemo 程式架構

目前定位：本機 `.venv`、FastAPI／Jinja2／原生 JavaScript、SQLite、單程序個人桌面版。這份文件描述現行程式，不是多人協作或 Docker 部署設計。

查找原始碼、測試、操作指南與本機資料的位置，可從 [README 的檔案架構](../README.md#專案檔案架構) 開始。

## 模組邊界

```text
app/main.py：create_app()、lifespan、middleware 與錯誤處理
  └─ routers/：projects、content、note_history、accounts、vault、backups、exports、editor、language、health
       ├─ presentation.py：模板、繁中／英文 context、安全 Markdown、轉址
       └─ services/：projects、workspace、urls、notes、checklist、environment_variables、note_history、accounts、vault、backups、exports、lifecycle
            ├─ db.py／database_access.py：交易與程序內排他作業
            ├─ vault.py：密碼學、session 與限流原件
            ├─ backup.py：SQLite 備份／還原與失敗回復
            └─ markdown_export.py／pdf_export.py：文件產生器

共用：options.py、project_data.py、errors.py、runtime.py、export_options.py、markdown_editor.py
```

| 模組 | 責任與限制 |
| --- | --- |
| `main.py` | 組裝 app、掛載 static 與 router、全域 CSRF 依賴及錯誤處理；啟動先儲存預檢與日誌、遷移，再每 30 秒清理 session／備份預覽，停止時清理暫存、取消工作並關閉自有日誌。不放 SQL／表單業務邏輯。 |
| `launcher.py`／`database_lock.py` | 正式入口先依實際 DB 路徑取得程序間鎖，再保留 loopback socket 並以單 worker 啟動。開發監督程序和 worker 共用鎖，持續涵蓋重載。Windows 服務期間採 Selector 相容性政策，結束時恢復。 |
| `operations.py` | 安全錯誤摘要、64 MiB 基本空間與可寫預檢、唯讀 readiness，不存放請求內容或密碼。 |
| `windows_reload.py` | Windows 正式 launcher 的重載相容性分層：保留 Uvicorn 監看與 socket handoff、縮短閒置等待以便處理訊號，以私有 Event 等待舊 worker 正常結束再替換，避免重載廣播 Ctrl+C；第一個 console 訊號不因 Event 競態變成強制退出。不提供 HTTP 停機 API、不改 Linux；依賴鎖定版本的 reloader／訊號介面，升級須重跑 [正式啟停驗證](verification/windows-lifecycle.md)。 |
| `sqlite_policy.py` | 明確的一秒 SQL lock wait、BUSY／LOCKED 判斷及有連續鎖等待上限的 SQLite backup API；不自動重播交易，不限制健康大檔案複製總時間。遷移與主密碼更換共用 SQLite authorizer，由各自的外層流程管理交易與回復。 |
| `routers/` | 保留既有 URL、參數、表單預設值及回應格式。讀取 Request／cookie，呼叫服務，處理 HTML／JSON、下載、303 及安全 cookie／header；不執行 SQL 或自行提交交易。 |
| `services/projects.py`／`workspace.py` | 共用專案與非備註查詢、列表／搜尋、修改與 `touch_project()`。預設載入完整 `ProjectData`，設定式匯出可只載入所選章節。Workspace 採 COUNT／LIMIT／OFFSET 提供 UI 專用 10／20／50 分頁，依備註 ID 定位搜尋命中及深頁表單錯誤。 |
| `services/urls.py`／`notes.py`／`checklist.py`／`environment_variables.py` | 各自處理該類內容的寫入。寫入前套用共用欄位驗證，資料修改與專案更新時間在同一交易內。HTTP 路由直接呼叫各服務。`services/content.py` 保留既有寫入函式的匯入路徑。 |
| `services/accounts.py` | 帳號金鑰取得與密文寫入共用 DB admission／writer，避免主密碼更換後寫回舊金鑰密文；帳號 ID 先建立再加密，失敗整筆回滾。reveal 在解密前及回傳前檢查解鎖，避免到期後回傳明文。 |
| `routers/note_history.py`／`services/note_history.py` | 單筆備註版本分頁、差異、復原與明確清理，以及預設關閉的記錄偏好。一般編輯和復原在同一交易寫入舊版本與目前備註。復原與清理在取得 writer 後核對確認狀態。歷程回應使用 `no-store`。[備註歷程](guides/note-history.md) |
| `services/vault.py` | 設定／解鎖、限流、session、敏感匯出政策與 R13 主密碼更換。排他維護先等待舊 HTTP 作業完成，先快照再單一 writer 交易重加密，提交後於重新開放前清除全部 session；不確定結果阻擋資料存取。底層保留 Argon2id／AES-GCM、KDF 參數及 AAD 格式，見 [更換與復原](operations/master-password-change.md)。 |
| `services/lifecycle.py` | 確認名稱／勾選／revision、封存／垃圾桶／復原及先快照再永久刪除；單筆寫入交易保留原分類、CASCADE 子資料，提交後撤銷 session。共用父專案查詢與 `touch_project` 阻擋垃圾桶的舊讀寫入口。 |
| `services/backups.py` | 頁面真實數量、下載產生紀錄、上傳／既有復原點預覽及狀態比對、還原與 session 撤銷、保留策略／清理編排及恢復檔案路徑檢查。既有復原點先複製至相同私有暫存，不直接還原原檔。`backup.py` 保有 SQLite 級驗證、快照、排他與回復。上傳 HTTP 檔案由 router 關閉。 |
| `presentation.py`／`_timestamps.html` | 將 SQLite 日期時間和復原點的原始檔案時間戳換成主機本地時間，附 UTC 偏移及等值的 HTML `datetime`。還原摘要保留原偏移以供顯示；SQL 選取、排序、保留策略與還原指紋維持既有資料語意。 |
| `backup_inspection.py`／`backup_plans.py`／`backup_retention.py` | 唯讀數量／設定摘要與具型別／長度邊界的邏輯指紋；每 app 的 10 分鐘瀏覽器／DB／種類綁定確認與暫存清理；主機端保留政策及明確預覽後才刪除的檔案白名單。預設不清理，至少保留一份驗證通過的復原點。不改 schema／密碼格式，不含完整備份加密。 |
| `backup_activity.py` | 主機端 `backups/download-activity.json` 保存最近一次成功產生下載檔的 UTC 時間，不證明瀏覽器已收到或已另存。原子替換、拒絕連結、限制讀取大小；缺少與損壞分開呈現，寫入失敗不阻斷下載。內部快照不記錄，不改 SQLite／還原／清理政策，見 [備份摘要](guides/backup-experience.md#備份摘要與檔案選擇)。 |
| `services/exports.py` | 普通／敏感匯出的資料載入、政策及文件產生，回傳 `ExportArtifact`。路由加上下載 header。Markdown 與 PDF 共用 `ProjectData`，一鍵匯出讀完整內容，設定式匯出只查專案和所選章節。敏感匯出沿用確認、解鎖與政策，選到帳號才執行該章節的密文查詢及解密。 |
| `export_options.py`／`markdown_editor.py` | 不依賴 HTTP／DB 的文件選項白名單、版本化模板及預覽字數驗證；獨立文件 catalog 只翻譯固定欄位，不取代使用者原文。 |
| `routers/editor.py`／`presentation.py` | 唯讀編輯工具與受 CSRF 保護的預覽；兩層 allowlist、禁止外連的 CSP／無權限框架，不保存草稿。原生／AJAX 共用安全輸出，詳見 [編輯與匯出](guides/editing-export.md)。 |
| `options.py` | 單一份狀態、類別、優先級與環境列舉，以及既有匯出用標籤。頁面透過 `presentation.py` 翻譯；使用者內容和既有匯出文字不自動翻譯。 |
| `project_search.py` | R10 純查詢條件／白名單、精確 token、分類內建議及交接進度。內容使用參數化 EXISTS、頁面用索引 COUNT；無解密、FTS、migration 或資料寫入。SQLite token 函式僅註冊於該次查詢連線，不寫入 schema。 |
| `project_data.py` | `ProjectData` 定義專案與五類內容，提供模板 context 與 Markdown／PDF 相同的參數順序。普通查詢只回傳帳號 metadata／`has_secret`，不含密文、nonce 或明文。敏感匯出另外授權／查詢，以新的 projection 取代帳號清單，不污染普通資料。 |
| `errors.py`／`validation.py`／`form_errors.py` | 服務獨立的業務／欄位錯誤與六類統一輸入規則；HTTP 邊界依原生 HTML／JSON 回覆，展開原表單、跳脫一般值，永不回填或持久化密碼。 |
| `runtime.py`／`submissions.py` | 每個 app 的 session／限流／單次送出 registry；token 綁定 CSRF，並發單次執行、成功重播 303，不保存表單。單程序、24 小時、最多 10,000 筆，重啟／過期拒絕，不是多人權限或跨重啟 exactly-once。 |

ASGI 入口仍是 `app.main:app`；日常透過 `run-local.bat`／`python -m app.launcher`，開發才使用 `run-dev.bat`。launcher 固定 loopback、單 worker，持有已綁定 socket 交給 Uvicorn，日常不安裝套件。`create_app(runtime=None)` 方便隔離測試及依賴替換；建立 app 不會連線或建立 DB，真正儲存預檢、日誌及初始化在 lifespan。

## 一次內容修改的流程

1. `LocalRequestSecurityMiddleware` 檢查本機 Host／來源及 Fetch Metadata；`DatabaseAccessMiddleware` 協調一般作業與還原。
2. 全域 `require_csrf` 驗證所有寫入路由，FastAPI 解析既有表單型別；router 不增加安全繞過開關。
3. router 呼叫服務。服務執行既有空值／enum／URL 等驗證，開啟 `db_session()`，讀取所屬專案或內容。
4. 寫入服務使用 `db_session(write=True)` 的 `BEGIN IMMEDIATE`，同一連線修改內容並呼叫 `touch_project(connection, project_id)`，一次 commit；包括專案時間在內，任何一步例外都 rollback。基本資料修改的欄位與時間仍在同一 UPDATE。普通讀取以 `BEGIN` 保持多查詢一致快照；鎖定逾時回覆禁止快取的雙語 503／Retry-After，不自動重送業務操作。
5. router 依原有方式回傳 303、頁面、JSON 或下載。頁面共用 context 與 Markdown HTML 清理，不把密碼插入 HTML。

還原／恢復下載是特殊流程：備份頁及還原前檔案保留存取能力，還原本身取得排他權，等待已接納作業完成，再快照、撤銷解鎖、替換、遷移及驗證。請遵循 [備份與復原操作](operations/backup-recovery.md)，不要用一般內容交易包住還原。

## 專案內容頁模板

`templates/project_detail.html` 組裝專案摘要、內容導覽及兩欄結構。`_project_urls.html`、`_project_notes.html`、`access_accounts.html`、`_project_checklist.html` 和 `_project_environment.html` 各自管理區塊和原生表單。備註局部換頁直接重用 `_project_notes.html`。卡片與明細切換共用同一組區塊及表單。[桌面介面](guides/desktop-ui.md)

## SQLite 資料模型

現行 schema **v5** 包含九張業務表、遷移紀錄表、七個量測查詢索引、生命週期索引與備註歷程索引。`projects.id` 是下列五類內容的父項，備註又是歷程的父項。外鍵刪除規則為 CASCADE。永久刪除只允許垃圾桶專案，需確認並先完成完整快照。封存專案仍可編輯，垃圾桶專案的內容、歷程、匯出及密碼讀取均受限制。[專案生命週期](guides/project-lifecycle.md)

| 表 | 內容 |
| --- | --- |
| `projects` | 名稱、說明、狀態、負責人、標籤與建立／更新時間；v4 追加封存／垃圾桶時間及每次寫入遞增的確認版本 revision。 |
| `project_urls` | 專案連結的類型、名稱、URL、說明。 |
| `notes` | 類別、優先級、標題、Markdown 本文。 |
| `note_revisions` | 備註的前一版本欄位、時間與父備註 ID，依版本 ID 由新到舊讀取。 |
| `checklist_items` | 交接類別、內容、負責人、完成狀態及備註。 |
| `environment_variables` | 變數名稱、環境、用途、Secret 位置／負責人；不保存變數實際 Secret 值。 |
| `access_accounts` | 帳號 metadata；只有實際密碼以 `secret_ciphertext`／`secret_nonce` 加密保存。 |
| `vault_config` | 單筆 salt、驗證密文、nonce 與 KDF 參數；不保存主密碼或解密金鑰。 |
| `app_settings` | 敏感匯出與備註歷程預設關閉，手動清理的預設保留份數為 20。 |
| `schema_migrations` | 自 v2 起的版本、固定名稱、UTC 套用時間；與 `PRAGMA user_version` 一致。 |

完整欄位與索引定義在 `app/migrations.py`。`app/schema_validation.py` 供啟動／還原共用，`app/db.py` 負責逐版交易、升級前快照與錯誤復原。細節見 [SQLite 結構升級與復原](operations/database-migrations.md)；v3 只新增量測過的索引，不切換 WAL 或重寫密文。效能、鎖等待與當時的 UI 分頁／草稿評估見 [R03 量測報告](records/performance-r03.md)；實際 UI 伺服器端分頁及草稿保護已由 R05 交付，現行行為見 [備註分頁](guides/note-paging.md)。

## 執行設定與安全界線

| 設定 | 使用方式 |
| --- | --- |
| `PROJMEMO_DB_PATH` | 由 `db.py` 讀取，預設為專案根目錄下 `data/projmemo.db`；相對路徑依目前工作目錄解析，因此建議使用絕對路徑。切換前先停止程式並備份。 |
| `PROJMEMO_PORT` | launcher 的起始 port（預設 8000，`--port` 優先），真實 bind／持有，衝突時最多 100 個 port，`--port-end` 可縮小範圍；不先探測再釋放。 |
| `PROJMEMO_PDF_FONT`／`PROJMEMO_PDF_BOLD_FONT` | 指定 PDF 的 CJK 字型；未指定時依作業系統候選字型尋找。Windows 候選位置使用系統 `WINDIR`（缺少時為 `C:\Windows`）。 |

維持 `127.0.0.1`、**單程序／單 worker**。AppRuntime 隔離只代表不同 app 不共用解鎖與限流物件；DB 路徑仍由程序環境設定，DB 排他 registry 和 CSRF 簽章也有程序範圍，不能據此宣稱多租戶、任意多 app 共用 DB 或多 worker 安全。

主密碼僅用於當次金鑰派生與驗證，解鎖金鑰保留於 app 記憶體 session；cookie 僅保存不透明 token。來源／CSRF 規則及 15 分鐘安全界線維持原設計，詳見 [本機請求保護](operations/local-web-security.md)、[保管庫安全說明](operations/vault-security.md)。`--reload` 重載及程式重啟都會使解鎖失效。資料目錄、快照與敏感輸出不得提交 Git。

R07 的 `SafeDiagnosticsMiddleware` 外包既有本機／資料庫 middleware，以伺服器追蹤碼與固定錯誤分類記錄失敗，關閉 Uvicorn raw access log。`/health/live` 不碰 DB；`/health/ready` 自行檢查唯讀連線及 maintenance／recovery 准入，故兩者不使用普通資料 middleware 的外層 lease，仍沿用 Host／來源規則與全域 CSRF dependency。兩個 GET probe 不加入業務 OpenAPI，歷史契約快照保持原樣，測試明確驗證新增路由。詳見 [維運健康與日誌](operations/operations-health.md)。

## 測試與後續修改

- `tests/fixtures/http_contract.json` 固定來自 `45369b5` 重構前的 HTTP 契約；比對 URL／method、operation ID、查詢／表單欄位、預設值及回應 schema。測試不自行更新此基準，真的改 API 時才人工審查。
- R09 在既有 projects router 追加 GET `/projects/{project_id}/manage` 與 POST `/projects/{project_id}/lifecycle/{action}`，測試將這兩個明列新增路徑分開驗證，所有歷史路徑仍完整比對凍結快照。首頁 `collection` 由 Request 讀取，為相容性未改既有 OpenAPI 參數宣告；合法值與行為見生命週期文件。
- R10 沿用相同相容方式，從 Request 讀取 `owner`／`tag`／`search_scope`／`handover` 及內容頁的 `checklist`，不修改歷史 OpenAPI 快照。`visible_checklist` 僅供 UI；原完整 `ProjectData` 與匯出不裁切。非敏感 UI 狀態沿用既有 CSRF helper 的隱藏欄位、單次送出 redirect 及錯誤回填，未變更 CSRF 驗證本身。詳見 [搜尋與交接](guides/search-handover.md)。
- `tests/test_architecture.py` 檢查邊界、共用列舉、app 狀態隔離、16 種內容操作的交易回滾／時間更新、加密失敗回滾及完整／不解密的普通匯出。
- 依賴替身應套在實際擁有者：PDF 在 `app.services.exports.generate_project_pdf`，reveal 解密在 `app.services.accounts.decrypt_secret`，還原初始化／快照流程在 `app.services.backups`；不要重新匯入 `main.py` 當服務定位器。
- 測試先以 `PROJMEMO_DB_PATH` 指向隔離資料庫，再進入 app lifespan；不得用正式 DB 驗證。完整執行 Python 與 Node 測試，舊版 migration、備份回復與加密 AAD 仍要一起回歸。
- 路由／服務重構時，以相同測試資料及固定的 ReportLab 非內容時間資訊，比對重構前後普通／敏感 Markdown 與實際 PDF 一致。後續 R08 又驗證了長表格與逐頁渲染，並於 2026-10-16 完成 Linux／CJK 補驗。[PDF 驗收](verification/pdf-verification.md) · [Linux／CJK 結果](verification/ci.md#2026-10-16-linuxcjk-修正後補驗)

查詢／索引量測、UI 備註伺服器端分頁及 R05 表單回饋已交付；CI、啟動維運與其他待辦見 [ROADMAP.MD](../ROADMAP.MD)。本機單程序定位不變，未改成 Docker、多人或手機版。
