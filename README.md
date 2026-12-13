# NTU Events 校園活動整合與報名管理平台

資料庫管理（115-1）第 7 組期末專案。

NTU Events 整合臺大官方活動與站內活動，學生可以搜尋、收藏、報名活動，也能以個人名義發起活動。社團與學生會可以在平台上成立組織、審核成員，並以組織名義發布活動（包含僅限成員參加的活動）。平台管理員負責審核組織、管理帳號與分類，並查看營運數據。

- **關聯式資料庫：** SQLite，19 張資料表、34 個外鍵、58 個 Trigger（[sql/schema.sql](sql/schema.sql)）
- **NoSQL：** Python DBM 鍵值資料庫，記錄瀏覽與搜尋行為，供熱門排行使用（[analytics.py](analytics.py)）
- **後端：** Python 標準函式庫 HTTP 伺服器與 JSON API（[server.py](server.py)、[api.py](api.py)）
- **前端：** HTML／CSS／JavaScript（[static/](static/)）

## 1. 系統需求

- Python **3.10 以上**（只用標準函式庫，**不需要 pip install**、不需要資料庫帳號密碼）
- 現代瀏覽器（Chrome、Edge、Safari、Firefox）
- 主要在 macOS 上開發與驗證，Linux 亦可執行

先確認 Python 版本：

```sh
python3 --version
```

> **Windows 使用者：** 下文的 `python3` 請改成 `py`（或 `python`）。需要設定 `NTU_DATA_DIR` 的指令，請參考第 2、5 節的 PowerShell 寫法。Windows 環境尚未完整驗證，建議優先使用 macOS 或 Linux。

## 2. 快速開始（建議）

在終端機依序執行以下指令，下載專案、建立展示資料並啟動系統：

```sh
git clone https://github.com/ChihLingLiu/ntu-events.git
cd ntu-events
python3 demo_personas.py
python3 server.py
```

若從 GitHub 以「Download ZIP」下載，解壓縮後進入專案資料夾，再執行最後兩行即可。

1. `demo_personas.py` 建立資料庫、載入展示資料及示範帳號，完成後會列出可登入的帳號。
2. `server.py`啟動網站，請使用瀏覽器開啟 **<http://127.0.0.1:8765/>**。
3. 要停止網站，在終端機按 `Ctrl+C`。再次啟動時會沿用既有資料。

示範活動的日期以**執行當天**為基準，其中 5 場「12月場／1月場」只剩 1 個名額，可直接展示搶最後一席。

如果 8765 埠已被占用，可改用 `python3 server.py --port 8766`，並開啟 <http://127.0.0.1:8766/>。

若已有其他測試資料，可指定尚未存在的資料目錄，建立獨立展示環境，不影響既有資料：

```sh
NTU_DATA_DIR=fresh-demo python3 demo_personas.py
NTU_DATA_DIR=fresh-demo python3 server.py
```

Windows PowerShell：

```powershell
$env:NTU_DATA_DIR="fresh-demo"
py demo_personas.py
py server.py
```

## 3. 展示帳號

所有帳號的密碼都是 **`Demo2026!`**。點首頁右上角「登入」，輸入電子郵件與密碼。

| 帳號 | 名稱 | 身分與可展示的情境 |
| --- | --- | --- |
| admin@ntu.example | 平台管理員 | 審核組織成立與關閉、管理組織／帳號／活動／分類、查看數據分析 |
| manager@ntu.example | 校園策展人 | 台大管院學生會負責人：審核加入與升任申請、以組織名義發布活動 |
| student@ntu.example | 學生一號 | 台大管院學生會成員：搜尋、收藏、報名活動 |
| student2@ntu.example | 學生二號 | 不屬於任何組織：與學生一號搶最後一席 |
| member5@ntu.example | 林柏宇 | 台大桌球隊唯一負責人：不能退出，只能申請關閉組織 |
| member6@ntu.example | 陳怡君 | 吉他社負責人，組織待平台管理員核准 |
| member7@ntu.example | 張家豪 | 台大管院學生會成員，已申請升任負責人 |
| member8@ntu.example | 黃詩涵 | 台大桌球隊成員 |
| member9@ntu.example | 李承恩 | 已申請加入台大管院學生會 |
| member10@ntu.example | 吳品妤 | 已申請成立攝影社 |
| member11@ntu.example | 周子晴 | 一般學生，已有報名與收藏紀錄 |

訪客也可以自行註冊。註冊需要電子郵件驗證碼，必須先設定寄件 Gmail（見第 7 節）；展示時直接使用上表帳號即可。

## 4. 示例教學

以下情境以第 2 節建立的初始展示資料為準，操作後將改變資料庫狀態。如需重新展示，可使用新的資料目錄。

**情境一：搜尋、收藏與報名（學生）**

1. 以 `student@ntu.example` 登入，在首頁搜尋框輸入關鍵字（例如「講堂」），或點分類標籤篩選。
2. 點進活動詳情，按「收藏」與「報名」，名額比例條會立即更新。
3. 到「我的活動」查看報名與收藏紀錄，也可以在此取消報名；取消後名額會釋出。

**情境二：兩人同時搶最後一席（併行控制）**

1. 開兩個獨立的登入狀態：一般視窗以 `student@ntu.example` 登入，無痕視窗以 `student2@ntu.example` 登入。
2. 兩邊開啟同一場尚可報名、且只剩 1 個名額的示範活動。
3. 兩邊幾乎同時按「報名」：只有一人成功，另一人會看到「報名名額已滿」。
4. 成功的人取消報名後，另一人重新報名即可成功。

**情境三：組織審核（負責人）**

1. 以 `manager@ntu.example` 登入，進入「組織」。
2. 在「申請紀錄」中審核張家豪的升任申請與李承恩的加入申請。
3. 到「我的活動 → 建立活動」，主辦身分選「台大管院學生會」，填寫日期、分類、地點與名額後發布；「報名資格」可選「僅限主辦組織的成員與負責人」。

**情境四：平台管理（管理員）**

1. 以 `admin@ntu.example` 登入，進入「管理後台」。
2. 在「待審核」核准吳品妤的攝影社成立申請，或陳怡君的吉他社。
3. 在「組織」「帳號」「活動」「分類」分頁搜尋與管理資料，在「數據分析」展開各主題報表（熱門搜尋、分類名額使用率、組織成效、取消比例、每月趨勢）。

## 5. 資料庫備份與還原

[demo-backup.zip](demo-backup.zip) 是本專案的資料庫備份檔，包含 SQLite 資料庫與 DBM 行為紀錄（630 筆瀏覽、210 筆搜尋），內容與書面報告的展示資料相同：7 個分類、152 場活動、11 個示範帳號，密碼同上。

還原到新資料夾，再以該資料啟動（macOS／Linux）：

```sh
python3 backup.py restore demo-backup.zip restored-demo
NTU_DATA_DIR=restored-demo python3 server.py --port 8766
```

Windows PowerShell：

```powershell
py backup.py restore demo-backup.zip restored-demo
$env:NTU_DATA_DIR="restored-demo"; py server.py --port 8766
```

開啟 <http://127.0.0.1:8766/> 即可使用。還原目標資料夾必須是尚不存在的新名稱。

這份快照建立於 2026-12-11，活動日期是固定的；其中只剩 1 個名額的示範活動最早於 2026-12-18 截止報名。若要展示搶最後一席，請改用第 2 節的步驟，活動日期會以執行當天為準。

備份目前的資料（請先停止伺服器）：

```sh
python3 backup.py save my-backup.zip
```

若是以自訂 `NTU_DATA_DIR` 啟動系統，備份時也要指定同一個資料目錄，例如：

```sh
NTU_DATA_DIR=restored-demo python3 backup.py save my-backup.zip
```

## 6. 執行測試

```sh
python3 -m unittest
```

共 135 項測試，約需 2–3 分鐘，最後應顯示 `OK`。測試使用臨時資料夾與臨時埠號，不會動到 `data/`。過程中印出的「已備份至…」「行為統計不可用…」是測試刻意製造的情境，不是錯誤。

## 7. 選用功能

- **臺大官方活動：** 伺服器啟動時會在背景同步[臺大活動報名系統](https://my.ntu.edu.tw/actregister/actionList.aspx)與[校園公佈欄 RSS](https://ann.cc.ntu.edu.tw/asp/sort_rss.asp?rss_flag=99)，之後每 6 小時同步一次。首頁分類列的「臺大官方活動」會顯示同步結果；無法連線時保留上次的資料，不影響其他功能。
- **註冊驗證信：** 需要一個開啟兩步驟驗證的 Gmail 帳號與[應用程式密碼](https://myaccount.google.com/apppasswords)。執行 `python3 server.py --gmail`，依提示輸入寄件信箱與應用程式密碼（不會存進專案）。也可以改用環境變數 `NTU_GMAIL_ADDRESS`、`NTU_GMAIL_APP_PASSWORD`。

## 8. 專案結構與文件

```text
ntu-events/
├── server.py            啟動網站（第 2 節）
├── demo_personas.py     建立示範帳號與示範活動（第 2 節）
├── backup.py            資料庫備份與還原（第 5 節）
├── demo-backup.zip      資料庫備份檔
├── api.py、db.py、analytics.py、event_queries.py、memberships.py、
│   migrations.py、ntu_event_sync.py、signup.py、settings.py   後端模組
├── sql/                 schema.sql（資料表）、integrity*.sql（Trigger 與版本升級）
├── static/              前端網頁（HTML／CSS／JavaScript）
├── tests/               自動化測試（第 6 節）
├── tools/               大型資料產生、資料分析查詢、索引效能實驗、資料字典產生
├── docs/                設計文件、測試紀錄與開發紀錄
└── report-kit/          書面報告所用的數據、SQL 與實驗結果
```

系統預設使用 `data/` 儲存執行期間的資料，該目錄不納入版本控制；專案的展示資料庫備份另存於 `demo-backup.zip`。

設計文件：[關聯圖、資料字典與 DDL](docs/schema-reference.md)、[正規化與設計取捨](docs/database-design.md)、[外鍵參照動作](docs/referential-actions.md)、[交易與併行控制](docs/p5-concurrency.md)、[資料分析查詢](docs/p7-analysis.md)、[大型資料產生](docs/p6-data-generation.md)。

### 重現大型資料實驗（選用）

```sh
python3 tools/generate_data.py --size large --seed 11507 --date 2026-12-06 --output p6-data/large
NTU_DATA_DIR="$PWD/p6-data/large" python3 tools/p7_analysis.py
NTU_DATA_DIR="$PWD/p6-data/large" python3 tools/p8_benchmark.py --as-of 2026-12-06T00:00:00
```

Large 含 6,000 場活動與約 20 萬筆報名；改用 `--size xlarge` 會產生約 247 萬筆報名，需要約 1.5 GB 磁碟空間，執行時間也長很多。輸出資料夾必須是尚不存在的新名稱。
