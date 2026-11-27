# R08 桌面瀏覽器回歸

互動回歸在獨立 Chromium／Firefox 引擎執行，Windows 可加上已安裝的 Edge。`tests/browser/package-lock.json` 固定 Playwright 1.64.1 與 npm integrity，供開發與 CI 使用。所有專案採零自動重試。用 `--list` 查看目前案例，以對應提交的測試輸出或 Actions 執行紀錄確認通過數。

## 重跑

先使用 Python 3.12 的含雜湊測試鎖建立開發 venv，Node 版本依 CI 基線。Windows：

```powershell
npm ci --ignore-scripts --no-fund --prefix tests/browser
npm exec --prefix tests/browser -- playwright install chromium firefox
$env:PROJMEMO_TEST_PYTHON = (Resolve-Path .venv/Scripts/python.exe).Path
npm test --prefix tests/browser
```

Linux 改用 `.venv/bin/python`，安裝引擎時使用 `playwright install --with-deps chromium firefox`。不設定 `PROJMEMO_TEST_PYTHON` 時預設使用專案 `.venv`；也可指定獨立測試 venv。可加 `-- --project=firefox` 或 `-- --headed`；headed 會開啟測試瀏覽器，並非日常執行需求。

安裝 npm 測試依賴後，執行 `npm test --prefix tests/browser -- --list` 可列出案例。Windows 要加入已安裝的 Edge，先設定 `$env:PROJMEMO_TEST_EDGE = "1"`；可加 `--project=edge` 查閱或執行該專案。正規執行缺少 Edge 時會失敗。Windows CI 跑三個專案，Linux job 須在 Run workflow 勾選 `run_linux` 才跑 Chromium／Firefox。

測試自行啟動 Python fixture，先覆寫 DB 路徑為新建 `data/r08-browser-*` 私有目錄，再匯入應用。socket 綁定 loopback port 0 並保留到 Uvicorn 接手，不探測後重綁、不重用現有服務、沒有可指向正式主機的 base URL 參數。每例建立 55 筆假備註和一條 example.invalid URL，結束以 stdin EOF 正常關閉並清除私有 DB／日誌／復原點。若程序被強制終止可能留存目錄，先確認測試程序結束再刪除該輪精確路徑，不能批次清除整個 data。

R10 補強 fixture 結束順序：先關閉該例測試頁面，再讓 `appURL` 的 EOF 停機流程執行；另先確認偏好已保存及重設頁載入完成，不以尚未執行 defer 腳本的 DOM 當作偏好持久化成功。只關頁仍不足以解決本機逾時，階段診斷抓到 Python 3.12 Proactor 的 `_call_connection_lost` 在 `socket.shutdown` 拋出 WinError 10054、尚未執行 `_server._detach()`，伺服器停在 shutdown。

因此 Windows **測試服務程序**改用 Selector event-loop policy；Linux 不變，不安裝／修補依賴，不更動正式 launcher 或 app 的 loop／timeout。保留 5 秒停止判定、零 retry、EOF／停機／暫存清理階段診斷，任何清理失敗仍算失敗。Selector 下的互動結果不冒充正式 Proactor 入口的連線重設／停機容錯驗收；後者在 Roadmap 另列補驗，未在 R10 擅自更改正式執行策略。

上述是 R10 當時的界線。2026-10-20 已另外以正式 launcher 完成 Windows 補驗並加入 Selector／私有 Event 重載處理，沒有拿本 fixture 的結果代替；原始待辦移至 Changelog。四種正式入口、真正 OS Ctrl+C、真實檔案重載與獨立 Chromium 加強路徑見 [Windows 啟停驗證](windows-lifecycle.md)。本文件的歷史 R10／R13 輪次不追改成當時已完成正式補驗。

## 截圖輸出

備份儀表板、編輯／匯出、保管庫設定與主密碼更換的截圖使用 `testInfo.outputPath()`。Playwright 為各瀏覽器專案的每個案例分配子目錄，同一語言及寬度的截圖可用同名檔辨識，再從各專案的案例目錄取回。[Playwright 測試輸出路徑](https://playwright.dev/docs/api/class-testinfo#test-info-output-path)

預設輸出為 `data/r08-browser-results/`。Playwright 在啟動時清理該輪的輸出目錄。若要保留不同輪的結果，請每輪用 `--output` 指定新的目錄。已安裝上節的 Firefox 與 Edge 時，可在專案根目錄執行下列命令。[Playwright 輸出目錄設定](https://playwright.dev/docs/api/class-testconfig#test-config-output-dir)

```powershell
$env:PROJMEMO_TEST_EDGE = '1'
$output = Join-Path $PWD.Path "data/browser-results-$([guid]::NewGuid().ToString('N').Substring(0, 8))"
npm test --prefix tests/browser -- --project=edge --project=firefox --output $output `
    backup-dashboard.spec.cjs editing-exports.spec.cjs vault-settings.spec.cjs vault-rotation.spec.cjs
Get-ChildItem -LiteralPath $output -Recurse -Filter '*.png'
```

## 驗收內容

| 每語言／引擎案例 | 檢查 |
| --- | --- |
| 無 JavaScript | 原生分頁、伺服器錯誤回填、修正後成功 |
| 專案表單 | 超長名稱 400、保留說明、錯誤摘要焦點／aria-invalid、token 負責人／標籤、重試建立、原生雙語切換 |
| URL 表單 | 瀏覽器接受但伺服器拒絕的 userinfo URL、回填後重試、編輯、Escape／取消保護、筆數未重複 |
| 內容工作區 | 卡片／明細、10／20／50、未存草稿取消／確認換頁、請求失敗保留 DOM／原頁次、重試、語言切換取消保留原文 |
| 備份 | 真正 SQLite 下載、錯誤上傳、原資料仍在、確認還原舊備份後新增專案消失 |
| 保管庫 | 假主密碼設定、假帳號加密保存、顯示／鎖定、錯誤解鎖不回填、正確重試；一般 Markdown 不含明文，瀏覽器儲存不含假密碼 |
| R09 生命週期 | 假資料封存、分類入口、垃圾桶、復原到已封存、取消封存、錯誤名稱拒絕並重新確認、永久刪除及復原點列表 |
| R09 無 JavaScript | 原生展開確認、完整名稱／勾選、POST 封存及管理頁狀態更新 |
| R10 搜尋與進度 | 五類內容搜尋、負責人／完整標籤／未完成交接的交集、卡片／明細、偏好還原／明確空值／重設、直接勾選交接；1280／1440／1920 寬度無整頁橫向溢出，進階條件維持全寬而非被 flex 擠成側欄 |
| R10 原生交接 | 無 JavaScript 新增／切換未完成、備註 10 筆換頁、完成最後一項後空結果與全部數量，切回全部可見已完成內容 |
| R11 備份預覽 | 雙語上傳比較、取消不建復原點、token 不進 URL／storage、1280／1440／1920 寬度及純假資料截圖；原備份回歸改為預覽後明確確認，另驗語言切換返回可 GET 的備份首頁 |
| R11 原生還原與清理 | 無 JavaScript 勾選／輸入 RESTORE 還原；以相容 API 在私有 fixture 建三份有效快照，存策略不刪除、預覽兩份候選、取消不刪、DELETE 確認後只保留一份 |
| R13 主密碼更換 | 繁中／英文、JavaScript／原生提交，錯誤不回填三個密碼與勾選，正確重試後鎖定、新密碼可解鎖而舊密碼拒絕；跨分頁遮蔽及更換前快照下載。舊備份實際還原與競態／交易故障由 Python 隔離測試涵蓋 |
| 保管庫設定頁 | 單一狀態徽章、真實倒數／進度條及重新整理不延長期限；雙語 Switch 鍵盤操作、儲存／草稿分離、未變更停用、原生無 JavaScript 提交、鎖定仍可關閉敏感匯出但不能開啟。1280／1920 桌面等高、四欄提醒／紅框、圖示保留及跨分頁鎖定／狀態失敗遮蔽 |
| 備份設定頁 | 真實下載產生紀錄、1280／1440／1920 等高及底部對齊、可見文字至少 13px、原生 filechooser／拖放不自動上傳、未選／空檔／多檔停用、檔名純文字；復原點表格先預覽再確認，自訂保留欄位切換保留草稿，無 JavaScript 可展開及儲存 |

瀏覽器網路限制只允許當例 loopback origin；不造訪 example.invalid，不連外部帳號。失敗上下文與明確保存的截圖只含假資料，預設存於 Git 忽略的 `data/r08-browser-results`。Trace、錄影及自動失敗截圖均停用。CI 不上傳資料 artifacts。安裝依賴／引擎本身需要網路。

## 驗收界線與原始規劃

R08 當時使用 1440 × 1000 headless 桌面 viewport。引擎為 Chrome for Testing 156.0.8078.4（Chromium revision 1248）與 Firefox 157.0（revision 1555）。本機 Chromium 12 項通過；Firefox 兩次啟動均發生 `spawn UNKNOWN`，該次本機結果只記錄 Chromium。原工作區每語言六項，R09 追加兩項、R10 再追加搜尋與原生交接兩項，至 R10 的案例矩陣為兩引擎共 40 項，啟用 Edge 為 60 項。

`8b979b8` 的 [run 38709940208](https://github.com/Zimkjdv/ProjMemo/actions/runs/38709940208) 最終成功：Windows 三瀏覽器 36 項、Python 462 項（1 個 Linux 專用 skip）、Node 66 項；Linux 兩引擎 24 項、Python 452 項（11 個 Windows 專用 skip）、Node 66 項及 CJK glyph。保留既有兩個第三方棄用警告。本機 Edge 另有 12 項通過；Firefox 的本機啟動限制仍如實保留，由真正 Windows runner 的 Firefox 結果補驗，不把本機未執行算成功。

來源 `3e482af:ROADMAP.MD` 的原條目保留如下，避免拆分時遺失範圍；最後一句當時依使用者要求與 R06-B 一起保留待驗收，不因該輪瀏覽器測試勾選完成；後續補驗結果見下段：

> 補表單錯誤等回歸及更多標準桌面瀏覽器的完整互動驗收；過期 session、重複解鎖、延遲 reveal、CSRF、完整備份驗證及還原異常流程已有隔離測試。來源政策與原生表單的衝突已修正，並完成實際瀏覽器中英文切換驗證；Header／token 測試不能取代瀏覽器驗收。補實際 Windows 瀏覽器剪貼簿貼回驗收，內嵌瀏覽器的虛擬剪貼簿與頁面 Clipboard API 無法互通。

既有過期／延遲 reveal／CSRF／還原異常的隔離 Python／Node 測試仍保留；本套瀏覽器案例不是每個異常分支的替代品。R06-B 系統剪貼簿已於 2026-10-16 另以使用者實際 Windows Chrome 手動貼回、四類原文逐字比對與 32 組故障提示補驗，原句於 Changelog 完整勾選移錄。R06 真正 Chrome 125%／150% 縮放及人工鍵盤錨點亦於同日另行完成並還原 100%，方法及範圍見 [實機操作](desktop-acceptance.md)。這不表示本套 headless CI 取得 OS 剪貼簿或真正桌面縮放驗收能力，兩者仍須分開執行。

官方工具規範：[Playwright CI](https://playwright.dev/docs/ci)、[瀏覽器引擎](https://playwright.dev/docs/browsers)。fixture 刻意不採用可重用的既有 webServer，避免本機資料混入測試。

## 備份設定頁本機補驗（2026-10-22）

Chromium／Edge 完整各 50 項，共 **100 passed**；其中 `backup-dashboard.spec.cjs` 新增 12 項，驗證繁中／英文的真實下載產生紀錄、初始未選檔停用、原生 filechooser 及拖放選取不自動上傳、空檔／多檔拒絕與檔名純文字。另驗 1280／1440／1920 卡片等高、底部按鈕對齊、無整頁橫向溢出及可見文字至少 13px；復原點表格先預覽再確認，保留原檔及未勾選／未輸入的確認狀態，自訂模式切換不清除數字草稿，無 JavaScript 仍可展開、填寫與保存。

完整 Python **736 passed／1 個既有 Linux 專用 skip**（新增 16 項），Node **87 passed**（新增 4 項），保留原兩個第三方棄用警告。Python 補摘要持久化、預覽與失敗快照不捏造紀錄、寫入失敗不阻斷下載、損壞／hard link、全數計數與最近 10 份，以及復原點預覽後的明確確認；不從測試結果推論完整備份已加密或外部副本已存妥。

完整瀏覽器回歸後，依截圖局部修正還原／清理勾選框的普通輸入框高度繼承問題，並將進階策略儲存按鈕獨立成列；補上 computed-style 斷言後，兩引擎備份頁另 **28 passed**。這是最終 CSS 補驗，不將其重複累加為 128 個不同案例。

檢視雙語純假資料首頁、比較及有復原點的清理畫面；測試只使用私有資料與既有鎖定環境，未操作正式 DB／備份或升級原 `.venv`。保留零 retry 與原停止期限，不把本輪 headless 桌面案例當成重新驗證本機 Firefox、真正 Windows 縮放／系統剪貼簿或 Linux／CJK 手動 gate。下載時間語意、原生選檔及保留設定界線見 [備份介面說明](../guides/backup-experience.md)。

## 保管庫設定頁本機補驗（2026-10-20）

Chromium／Edge 完整各 44 項，共 **88 passed**；其中 `vault-settings.spec.cjs` 新增 12 項，驗證繁中／英文的增強與無 JavaScript 表單、單一狀態徽章、圖示保留、Switch 空白鍵操作、已保存政策／未保存草稿的區分、切回原值時停用儲存，以及鎖定時可關閉敏感匯出但不能開啟。倒數與進度條實際遞減、重新整理不延長期限，另一分頁鎖定及狀態查詢失敗時隱藏倒數／密碼操作。倒數到期及扣除慢狀態請求耗時由 Node 隔離測試涵蓋，不宣稱瀏覽器案例等待完整 15 分鐘。

1280／1920 桌面寬度驗證左右卡片等高、四欄提醒、風險紅框及無整頁橫向溢出，明確保存並檢視雙語純假資料截圖；初始 1440 viewport 另檢查設定卡片等高。保留零 retry、原五秒停止期限、既有 R13 更換主密碼、備份還原、編輯匯出與內容工作區回歸。完整 Python **720 passed／1 個既有 Linux 專用 skip**、Node **83 passed**，保留原兩個第三方棄用警告；來源／catalog、pip check 及 Git whitespace 通過。

只使用私有假資料與原有鎖定測試環境，未操作正式 DB／復原點或升級依賴。受限環境程序／暫存權限的失敗不算成功，沒有放寬檢查以取得通過；本輪沒有重跑本機 Firefox、真正 Windows 縮放／剪貼簿或 Linux／CJK 手動 gate。倒數與無 JavaScript 的界線見 [保管庫安全](../operations/vault-security.md)。

## R13 本機補驗（2026-10-20）

Chromium／Edge 全套各 38 項，共 **76 passed**；R13 新增 8 個雙語 × JavaScript／原生 × 兩引擎案例，完整驗證錯誤清空／重新確認、正確重試、成功後鎖定、舊密碼拒絕與新密碼解鎖、更換前復原點列表／下載。啟用 JavaScript 時另驗已揭露密碼的分頁在更換後遮蔽並停用揭露，無 JavaScript 不宣稱即時遮蔽。原生命週期、搜尋、備份清理、草稿、編輯／匯出與分頁回歸保留，未增加 retry 或放寬停止期限。

完整 Python **703 passed／1 個既有 Linux 專用 skip**（R13 新增 28 項）、Node **78 passed**，保留原兩個第三方棄用警告。檢視展開且密碼空白的繁中／英文純假資料截圖；未操作正式 DB、既有備份或原 `.venv`。本輪沒有重跑本機 Firefox、真正 Windows 縮放／剪貼簿或 Linux／CJK 手動 gate；Windows 測試服務仍沿用上述 Selector 界線，不代表正式 Proactor 補驗完成。操作、原主密碼必要性與舊備份復原見 [主密碼更換](../operations/master-password-change.md)。

## R12 本機補驗（2026-10-19）

Chromium／Edge 全套各 34 項，共 **68 passed**；其中 12 個新案例驗證雙語模板套用／取消、注入防護預覽、過時／失敗回應保留草稿、備註換頁重新綁定、獨立文件語言／章節下載及無 JavaScript 模板／原生預覽。原備份／還原、清理、生命週期、搜尋、草稿、分頁及保管庫流程仍通過，維持零 retry 與原停止期限。全套 Python **675 passed／1 個既有 Linux 專用 skip**，Node **78 passed**；追加原生匯出錯誤保留選項後，R12 16 項另再通過，不重複累加。

檢視純假資料編輯／匯出截圖及雙語各 7 頁 PDF 渲染，未操作正式資料庫、既有復原點或原 `.venv`。本輪沒有重跑本機 Firefox、真正 Windows 縮放／剪貼簿或 Linux／CJK 手動 gate；初期受限環境的失敗輪次不列為成功。操作與 Mermaid 安全設計見 [編輯與匯出](../guides/editing-export.md)。

## R11 本機補驗（2026-10-19）

Chromium／Edge 原全套加 R11 三類流程共 52 項通過；預覽頁語言切換的安全 GET 返回另新增並通過 4 項，共 56 個不同案例。最後的返回標記讓既有 `language.js` 使用正確備份首頁，不只修改 hidden input 後便假定前端不會覆寫。失敗輪次不計入成功，未改既有 5 秒停止期限或零 retry。

檢視純假資料的繁中還原比較及英文清理截圖；R11 預覽在兩語言／兩引擎的 1280／1440／1920 寬度無整頁橫向溢出。這是 headless 桌面與欄位操作驗證，不冒充重新完成 OS 剪貼簿、真正 125%／150% 縮放、本機 Firefox 或 Linux／CJK 補驗。截圖只存忽略的測試輸出目錄，不提交任何資料庫或敏感內容。
