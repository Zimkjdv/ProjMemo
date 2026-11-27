# ProjMemo

ProjMemo 是一個以本機 Python `.venv` 執行的個人專案備註與交接清單管理工具，用來集中保存專案 URL、注意事項、已知問題、環境設定說明與交接資訊；Docker 化安排在功能接近完成後。

目前定位為個人部署、桌面使用。介面提供繁體中文與英文，可在右上角切換；瀏覽器會記住選擇，並保留目前頁面、篩選條件與內容捷徑位置。英文版沿用 `PROJECT OVERVIEW`、`REFERENCE`、`HANDOVER` 等區塊小標。Markdown／PDF 一鍵匯出沿用各格式原本的文件標示；「匯出選項」可獨立選擇繁中或英文的章節標題與固定欄位。專案名稱、說明、備註與標籤等使用者原文保持原樣。[匯出操作](docs/guides/editing-export.md#匯出選項)

## 專案與文件

[安裝與啟動](#本機開發) · [專案檔案架構](#專案檔案架構) · [待辦與驗收條件](ROADMAP.MD) · [已完成的變更](CHANGELOG.MD) · [GitHub 儲存庫](https://github.com/Zimkjdv/ProjMemo)

| 想查的事 | 文件 |
| --- | --- |
| 管理專案與交接 | [桌面介面](docs/guides/desktop-ui.md) · [封存、垃圾桶與復原](docs/guides/project-lifecycle.md) · [搜尋與交接進度](docs/guides/search-handover.md) |
| 編輯備註與匯出 | [表單與草稿](docs/guides/forms.md) · [備註分頁](docs/guides/note-paging.md) · [修改歷程](docs/guides/note-history.md) · [Markdown 編輯與匯出選項](docs/guides/editing-export.md) |
| 啟動、備份或復原資料 | [本機啟動與維運](docs/local-operations.md) · [健康檢查與日誌](docs/operations/operations-health.md) · [備份預覽與保留策略](docs/guides/backup-experience.md) · [備份還原與故障復原](docs/operations/backup-recovery.md) · [SQLite 升級](docs/operations/database-migrations.md) |
| 管理密碼與本機請求 | [保管庫安全](docs/operations/vault-security.md) · [更換主密碼](docs/operations/master-password-change.md) · [本機 Web 請求保護](docs/operations/local-web-security.md) |
| 修改程式或規格 | [程式架構與請求流程](docs/architecture.md) · [依賴維護](docs/development/dependencies.md) · [介面翻譯](docs/development/localization.md) · [Markdown 匯出契約](docs/development/markdown-export.md) |
| 重跑測試或驗收 | [GitHub CI](docs/verification/ci.md) · [瀏覽器回歸](docs/verification/browser-regression.md) · [Windows 桌面實機驗收](docs/verification/desktop-acceptance.md) · [Windows 啟停與重載](docs/verification/windows-lifecycle.md) · [PDF 驗收](docs/verification/pdf-verification.md) |
| 追查歷史決策 | [查詢效能與分頁量測](docs/records/performance-r03.md) · [R06 桌面設計與實機紀錄](docs/records/desktop-ui-r06.md) · [程式碼稽核報告](docs/records/codebase-audit-2026-10-22.md) · [依賴掃描原始紀錄（JSON）](docs/records/dependency-audit-2026-10-15.json) |

## 專案檔案架構

日常啟動從 `run-local.bat` 進入 `app/launcher.py`，由 `app/main.py` 組裝 FastAPI。下圖列出主要檔案與預設的本機資料位置。

```text
ProjMemo/
├── app/
│   ├── launcher.py             # 本機啟動、連接埠與開發重載入口
│   ├── main.py                 # 註冊路由、中介層與啟停流程
│   ├── routers/                # HTTP 請求、表單及下載回應
│   ├── services/               # 業務規則、查詢與交易
│   │   ├── urls.py             # 專案 URL 的新增、修改與刪除
│   │   ├── notes.py            # 備註寫入與歷程記錄
│   │   ├── checklist.py        # 交接項目維護與完成切換
│   │   ├── environment_variables.py # 環境變數說明維護
│   │   └── content.py          # 既有內容服務匯入入口
│   ├── db.py                   # SQLite 連線、交易與升級流程
│   ├── migrations.py           # 各版 schema 與遷移定義
│   ├── backup.py               # SQLite 快照、還原及失敗回復
│   ├── vault.py                # 密碼加解密與解鎖狀態
│   ├── markdown_export.py      # Markdown 文件產生器
│   ├── pdf_export.py           # PDF 文件產生器
│   ├── presentation.py         # 模板資料與 Markdown 顯示
│   ├── templates/              # Jinja2 頁面及共用片段
│   │   ├── project_detail.html # 專案頁與內容導覽
│   │   ├── _project_urls.html  # URL 區塊
│   │   ├── _project_notes.html # 備註區塊
│   │   ├── _project_checklist.html # 交接清單區塊
│   │   ├── _project_environment.html # 環境變數說明區塊
│   │   └── access_accounts.html     # 帳號與權限區塊
│   ├── static/                 # CSS 與原生 JavaScript
│   └── locales/                # 介面與匯出譯文、雙語備註模板
├── docs/
│   ├── architecture.md         # 現行程式架構與資料模型總覽
│   ├── local-operations.md     # 安裝與啟動排錯入口，程式錯誤訊息亦指向此檔
│   ├── guides/                 # 操作介面與功能說明
│   ├── operations/             # 維運、安全與資料復原
│   ├── development/            # 開發規格、翻譯與依賴維護
│   ├── verification/           # CI、瀏覽器、Windows 與 PDF 驗收方法
│   └── records/                # 特定版本的稽核報告、掃描結果與效能量測
├── scripts/                    # 原始碼與翻譯檢查、依賴鎖定、效能量測與 PDF 驗證工具
├── tests/                      # Python 測試與共用測試資料產生器
│   ├── fixtures/               # HTTP 契約快照
│   ├── js/                     # Node.js 前端互動測試
│   └── browser/                # Playwright 端對端測試與隔離測試服務
├── .github/                    # workflows/ci.yml 與 CI 專用的 pip 安裝清單
├── prompts/                    # 程式碼稽核提示詞
├── requirements/               # 依賴來源清單、測試鎖定檔與維護工具清單
├── requirements.txt            # 正式執行環境使用的依賴鎖定檔
├── setup-local.bat             # 建立本機環境與安裝依賴
├── run-local.bat               # 日常啟動
├── run-dev.bat                 # 開發啟動，偵測 Python 變更並重載
├── .gitignore                  # Git 排除的本機環境、資料與測試產物
├── .venv/                      # 本機 Python 虛擬環境，由 Git 忽略
├── data/                       # 預設本機資料目錄，由 Git 忽略
│   ├── projmemo.db             # SQLite 資料庫
│   ├── backups/                # 復原點與升級前快照
│   └── logs/                   # 維運日誌
├── README.md                   # 使用入口、檔案架構與文件導覽
├── ROADMAP.MD                  # 待辦與驗收條件
└── CHANGELOG.MD                # 按日期整理的完成紀錄
```

使用 `PROJMEMO_DB_PATH` 指定其他資料庫時，`backups/` 與 `logs/` 會跟著放在該資料庫所在目錄。[本機啟動與維運](docs/local-operations.md)

新增文件時，依主要用途選擇子目錄，並更新上方導覽。可重跑的驗收步驟放在 `docs/verification/`，針對某次版本留下的獨立報告放在 `docs/records/`。[R22 完成紀錄](CHANGELOG.MD#r22-架構與文件整理)

## 主要目標

- 集中管理個人負責的專案資訊
- 快速記錄重要 URL 與專案注意事項
- 保存 Known Issues 與 Workarounds
- 將專案內容整理成交接清單
- 一鍵匯出 Markdown 或 PDF，方便交接與寄送
- 下載 SQLite 備份，並在還原前自動保留目前資料

## 目前功能

目前已提供 URL、Markdown 備註、交接清單、環境變數說明，以及 Markdown/PDF 匯出。專案列表可切換卡片或明細清單檢視，並支援每頁 10、20 或 50 筆。

專案可由右上角「管理專案」封存或移至垃圾桶；首頁分類可切換使用中、已封存及垃圾桶。封存仍可編輯與匯出，垃圾桶保留全部內容及密文但阻擋舊網址的內容操作，復原後回原分類。永久刪除僅限垃圾桶，需完整名稱及勾選確認，且先成功建立完整 SQLite 復原點；資料備份頁可下載。這不是安全抹除，復原點及既有備份仍可能保留資料；詳見 [操作與安全界線](docs/guides/project-lifecycle.md)。

首頁支援搜尋、篩選與列表偏好，內容搜尋可以直接定位命中的備註，並排除密碼欄位。內容頁支援卡片／明細、備註分頁、長文展開與草稿保護。操作規則見 [搜尋與交接](docs/guides/search-handover.md) · [桌面介面](docs/guides/desktop-ui.md) · [備註分頁](docs/guides/note-paging.md) · [表單與草稿](docs/guides/forms.md)。

### 1. Project Basic Info

- 專案名稱
- 專案描述
- 專案狀態：維護中、已結案、移交中
- 專案負責人
- 標籤
- 建立時間與最後更新時間

重要 URL 類型包括：

- 正式環境
- 測試環境
- Git Repository
- Figma
- API 文件
- 其他自訂連結
- URL 可編輯與刪除

### 2. Notes & Cautions

- 支援 Markdown 格式
- 支援程式碼區塊與表格
- 可記錄一般備註、注意事項、Known Issues 與 Workarounds
- 可設定備註優先等級
- 可編輯與刪除備註
- 從備註的更多選單開啟「備註歷程」，可選擇啟用修改前版本記錄，再比較、復原或手動清理。[備註歷程操作](docs/guides/note-history.md)

### 3. Handover Checklist

- 卡片、明細與內容頁顯示交接完成筆數／總數及剩餘項目；零項目不算全部完成
- 內容頁可切換「全部交接項目／僅未完成」，完成後不刪除資料，導覽及標題仍保留全部數量
- 備註分頁、內容表單成功／錯誤及重送保留未完成檢視；匯出與備份仍包含完整交接清單
- 帳號與權限清單
- AWS 或其他雲端權限說明
- 第三方服務與負責人
- 部署步驟
- 環境變數對照表
- 交接項目完成狀態
- 可編輯與刪除交接項目
- 補充說明與相關文件連結

### 4. Export

- 匯出單一專案為 Markdown
- 匯出單一專案為 PDF
- 匯出內容包含：
  - 專案基本資料
  - 重要 URL
  - 注意事項
  - Known Issues
  - 部署流程
  - 環境變數說明
  - 交接清單

### 5. Data Backup & Restore

- 從「資料備份」頁面下載完整 `.sqlite3` 資料庫快照
- 可還原先前下載的 ProjMemo 備份；還原前會檢查 SQLite 完整性、必要資料表、欄位及關聯資料
- 還原先預覽目前／備份的版本、各類筆數、保管庫與匯出政策；不立即替換。勾選並輸入 `RESTORE` 才確認；10 分鐘過期、重啟、其他瀏覽器或預覽後資料變更會拒絕，須重新預覽
- 替換前會驗證八張業務表、遷移紀錄（v2 起）、必要索引（v3 起）、型別、關聯與保管庫參數；兼容沒有保管庫表的舊版備份，拒絕不完整結構與未知版本。還原後初始化及驗證失敗會自動回復原資料
- 還原會等既有作業完成，期間的新資料請求及第二次還原回覆 503，請稍後重試；這個保護限單程序，仍須使用單 worker
- 自動回復若失敗，一般資料存取會被阻止，但備份頁與還原前備份仍可下載。請依 [復原操作指南](docs/operations/backup-recovery.md) 停止程式後復原
- 每次還原前會自動保留一份可下載的還原前備份
- 還原上傳限制為 100 MB
- 還原前備份保存在目前資料庫所在目錄的 `backups/` 子目錄，最多顯示最近 10 份且不會自動刪除
- 可自訂復原點保留份數與最短天數；預設全部保留，不定時刪檔。清理須先預覽檔名、下載需要的副本，再勾選並輸入 `DELETE`；只刪列出的檔案，至少保留一份驗證通過的復原點。遷移快照、正式 DB 及未知檔案不在清理範圍
- 保留政策在 `backups/retention-policy.json`，不隨 SQLite 還原覆寫；完整備份加密目前只有評估，下載仍是含明文專案資料的 SQLite。詳見 [備份操作與安全界線](docs/guides/backup-experience.md)
- 啟動／還原時會將已支援的舊 schema 逐版升級；升級前快照另存於 `backups/migrations/`，不列入還原前備份清單，也不會自動刪除。遷移或復原失敗時停止該次初始化，見 [資料庫升級與復原](docs/operations/database-migrations.md)

### 6. 帳號與密碼保管庫

- 可記錄資料庫、網站測試帳號、主機、雲端及第三方服務的帳號資訊，並關聯環境、端點、權限範圍、用途與負責人
- URL、主機／登入網址、登入帳號及 Markdown 程式碼區塊可複製完整原始文字；剪貼簿不可用時保留文字供手動複製，沒有實際密碼複製功能
- 專案與保管庫頁顯示本次解鎖剩餘時間／到期時刻，重新載入不延長；到期遮蔽並停用密碼操作，跨分頁通知或定期重查後保持一致，非敏感草稿保留
- 保管庫只支援單程序、單 worker；重複解鎖撤銷舊 token、定期清理過期項目，安全界線見 [保管庫安全說明](docs/operations/vault-security.md)
- 實際密碼以主密碼派生的金鑰使用 AES-GCM 加密後存入 SQLite；資料庫不保存明文密碼或主密碼
- 只有實際密碼欄位加密；帳號名稱、登入名稱、主機、用途、專案備註等一般資料不加密
- 主密碼至少 16 個字元；忘記主密碼後無法解密既有密碼，也沒有重設或後門
- 可在保管庫更換主密碼，但必須重新驗證目前主密碼：先建立完整復原點，再交易式重加密全部帳號，完成後撤銷全部舊 session。舊備份仍須使用舊主密碼，詳見 [主密碼更換與復原](docs/operations/master-password-change.md)。
- 解鎖金鑰暫存在應用程式記憶體，session 有效期限為 15 分鐘，重啟後失效；這不等於到期瞬間即保證安全抹除記憶體，詳見保管庫安全說明
- 密碼只有在使用者主動解鎖後才可短暫顯示；切換離開瀏覽器分頁會立即遮蔽
- 一般 Markdown／PDF 匯出永遠不含實際密碼；保管庫設定預設禁止敏感匯出
- 如確有需要，可在設定中允許額外的含密碼匯出；每次仍須解鎖並勾選確認，產生的文件會標示為敏感資料
- SQLite 備份中的實際密碼為密文，其他專案及帳號欄位仍為明文；還原密碼資料必須使用原主密碼
- 此保管庫是本機個人用途的便利功能，不應取代組織核准的密碼管理工具；避免保存高權限正式環境密碼
- ProjMemo 目前沒有登入與多使用者權限，請勿將服務公開到區域網路或網際網路

## 目前資料模型

### Project

- `id`
- `name`
- `description`
- `status`
- `owner`
- `tags`
- `created_at`
- `updated_at`

### ProjectUrl

- `type`
- `title`
- `url`
- `note`

### Note

- `category`：`note`、`caution`、`known_issue`、`workaround`
- `title`
- `content_markdown`
- `priority`

### ChecklistItem

- `category`：帳號、部署、環境、服務
- `title`
- `description`
- `owner`
- `completed`
- `note`

### EnvironmentVariable

- `key`
- `environment`：local、staging、production
- `description`
- `source_or_owner`
- `is_secret`

環境變數區只記錄設定用途、套用環境及 Secret 的存放位置或負責人，不提供 Secret 值欄位。帳號與登入密碼請另存於加密保管庫。重要 URL 與環境變數也可編輯或刪除。

### AccessAccount、VaultConfig、AppSettings

- `access_accounts`：所屬專案、類別、環境、端點、資料庫名稱、登入名稱、權限、用途、負責人、保管位置及密碼密文／nonce。
- `vault_config`：salt、加密驗證資料及 Argon2id 參數；不保存主密碼或解密金鑰。
- `app_settings`：是否允許額外的敏感匯出，預設關閉。

實際 schema 與逐版定義以 `app/migrations.py` 為準，由 `app/db.py` 管理交易、快照與失敗復原。`PRAGMA user_version` 現為 **5**，新增備註歷程表、索引與設定。支援 v0（完整五表或八表）及 v1–v4 升級，保留既有資料 ID 與保管庫密文。遷移紀錄自 v2 起保存名稱與 UTC 執行時間。已是最新版時只驗證結構，版本、紀錄或必要結構不符時拒絕啟動或還原。[資料庫升級與復原](docs/operations/database-migrations.md)

寫入服務會先預留 SQLite writer，SQL 鎖等待明確為一秒；忙碌時回滾並回覆 503／Retry-After，不自動重送資料。備份 API 另限制連續鎖等待，不限制健康複製的總時間。索引不改變資料排序、保管庫加密或完整匯出；備註伺服器端分頁與 R05 草稿保護已交付，畫面只讀當頁，匯出仍讀全部資料。見 [量測、代價與設計](docs/records/performance-r03.md)。

## 技術方向

- Backend：FastAPI
- Architecture：`app/main.py` 組裝應用，`routers/` 處理 HTTP、`services/` 管理交易與業務；共用 `ProjectData` 與列舉供 UI／Markdown／PDF 使用
- Initial UI：Jinja2 + HTML/CSS
- Database：SQLite
- Local runtime：Python `.venv`
- Later deployment：Docker Compose
- 文件格式：Markdown
- PDF：ReportLab 產生 A4 文件

PDF 匯出會包含專案資料、重要 URL、備註中的 Markdown 內容、環境變數說明及交接清單，並加入頁首、頁尾與頁碼。繁體中文字型會自動尋找作業系統字型（Windows 優先使用 Microsoft JhengHei；Linux 可安裝 Noto Sans CJK）。如需指定字型，可設定 `PROJMEMO_PDF_FONT`；粗體字型可選用 `PROJMEMO_PDF_BOLD_FONT`。

目前先以本機 `.venv` 執行，確認資料模型與使用流程接近完成後，再進行 Docker 化。第一版不急著導入 MySQL、複雜權限或多使用者架構。未來若需要多人協作，再考慮切換至 PostgreSQL 或 MySQL。

## Markdown 編輯與匯出選項

備註新增／編輯支援四種雙語模板與安全 Markdown 預覽；套用模板前會確認是否覆蓋現存草稿，不會自動儲存。停用 JavaScript 仍可在新分頁預覽，獨立工具為 `/editor`。

專案「匯出專案 → 匯出選項」可選六個章節及獨立的繁中／英文文件標題，使用者原文不翻譯。Markdown 和 PDF 只載入專案及所選章節，原一鍵匯出仍包含完整內容。預設不含實際密碼，敏感匯出仍須政策、解鎖與再次確認。Mermaid 目前顯示程式碼，不執行圖形或任意 HTML。操作及安全設計見 [編輯與匯出](docs/guides/editing-export.md)。

## 本機開發

Windows x64 首次安裝或明確更新依賴時執行（目前支援 CPython 3.12 與 Windows `py` launcher）：

```bat
setup-local.bat
```

日常啟動不安裝或升級套件，可從其他工作目錄呼叫完整腳本路徑：

```bat
run-local.bat
```

`run-local.bat --check` 只檢查環境，可離線執行，不啟動服務、不取得資料庫鎖，也不開啟資料庫。缺少 `.venv`／依賴會顯示修復指引並以非零代碼結束，不會自動連網安裝。安裝腳本也會檢查 venv／pip／依賴失敗，不在失敗後繼續啟動。

開發時可用 `run-dev.bat` 啟用 Python 自動重載。兩種模式預設共用 `data/projmemo.db`，需隔離時可用 `PROJMEMO_DB_PATH` 指定獨立的資料庫。手動建立環境、指定連接埠與啟動排錯見 [本機啟動與維運](docs/local-operations.md)。


## 測試

[GitHub CI 與檢查規範](docs/verification/ci.md)：push／PR 預設只跑 Windows baseline；Linux／CJK 需手動 Run workflow 勾選 `run_linux` 且 Windows 成功後才執行，使用相同依賴鎖。2026-10-16 已完成 PDF glyph 修正後的兩平台完整補驗，手動 gate 保留；skipped 不算該次驗收通過。本機可先執行 `python scripts/check_sources.py`。CI 不部署、不上傳資料庫。

雙語維護可執行 `python scripts/check_catalogs.py`；新增 UI 文字、動態訊息、unused key 與佔位符規範見 [catalog 維護](docs/development/localization.md)。Markdown 特殊字元與投影回歸見 [匯出契約](docs/development/markdown-export.md)。

真實桌面瀏覽器另有獨立 npm 開發鎖與 [瀏覽器回歸指南](docs/verification/browser-regression.md)：Chromium／Firefox，Windows CI 另驗證已安裝 Edge；每例自行建立隔離 DB 與空閒 loopback port，不連目前使用的服務。原生／JS、雙語表單及備份流程均可重跑；不代替 R06 的系統剪貼簿或真實 Windows 縮放驗收。

真實 PDF 的生成、抽字、CJK／邊界與逐頁渲染見 [PDF 驗收指南](docs/verification/pdf-verification.md)，含可重跑假資料工具。額外 PDF 工具僅在測試鎖，日常 runtime 不需要 pypdf／PDFium／Poppler；一般匯出仍不含密碼。

日常 setup 只裝根目錄 `requirements.txt` 的 runtime；人工需求、測試鎖與維護工具清單集中在 `requirements/`，沒有合併到正式安裝。開發測試先執行 `.\.venv\Scripts\python.exe -m pip install --require-hashes -r requirements/requirements-test.txt`，再執行 `.\.venv\Scripts\python.exe -m pytest tests -q`。若有安裝 Node.js，完整前端檢視、分頁、表單與密碼遮蔽測試可執行 `node --test tests/js/*.test.cjs`；Node.js 只用於開發測試，並非應用程式執行需求。架構邊界、HTTP 契約及交易回滾另有 `tests/test_architecture.py`；使用隔離 DB，初始化不得指向正式資料。套件鎖定、更新／離線重建與漏洞掃描見 [依賴維護](docs/development/dependencies.md)。

## 安全原則

環境變數與一般備註不應直接保存密碼、API Key 或其他 Secret。建議只記錄：

- Secret 的存放位置
- 申請或取得方式
- 負責人
- 使用環境
- 相關文件連結

如使用帳號與密碼保管庫，請使用唯一且難以猜測的主密碼並妥善保存；任何拿到 SQLite 檔案的人都能看到非密碼專案資料及密文，密碼內容則仍需要正確主密碼才能解密。敏感匯出可能留下可讀取密碼的檔案副本，預設不啟用。

## 開發進度

已完成的階段紀錄移至 [CHANGELOG.MD](CHANGELOG.MD)，未完成項目統一維護於 [ROADMAP.MD](ROADMAP.MD)。R09 已提供封存、垃圾桶、復原及先快照再永久刪除；R10 已提供獨立標籤／負責人篩選、內容搜尋與交接進度；R11 已提供還原前比較及明確確認、自訂復原點保留策略與手動清理。完整備份加密僅完成評估，實際功能另列 Later。

P0、R03／R04／R05／R06／R07／R08 已完成。R08 的 Markdown、catalog、CI、真實瀏覽器互動與真實 PDF 生成／抽字／渲染／Windows 視覺驗收已交付；PDF 字型修正後的 Linux／CJK 雲端補驗，以及 R06-B 的實際 Windows 系統剪貼簿手動貼回與雙語失敗回饋，亦於 2026-10-16 通過。R06 另外完成 Windows Chrome 真正 125%／150% 的 72 組版面、120 組表單、鍵盤／長文與人工錨點確認，最後還原原本 100%；原驗收文字及方法見 CHANGELOG 與實機指南，不以等效寬度或工具虛擬剪貼簿代替。套用新依賴前先停止舊服務，再執行一次 `setup-local.bat`，日常用 `run-local.bat`。Docker 待本機功能穩定後另行安排；多人協作與手機排版不屬於目前個人版範圍。
