> 副本：原檔為 `docs/p6-data-generation.md`，於 2026-12-11 複製；原檔未修改。

# P6 資料生成

基線為 `feature/p6-data-generation` 的 `ec4d003`，工作目錄在開發前乾淨。P0～P5 的成果保留，包括 Schema v7、migrations、交易與完整性限制、一般啟動 seed、DBM 日索引和可攜備份。

| 開發前需求 | 狀態 | P6 處理 |
|---|---|---|
| 課程單表超過 10,000 筆 | 已有 | 保留原教學 seed，三個規模各驗證一次 |
| 固定抽樣、相對日期、真實公開活動欄位與合成互動 | 部分完成 | 增加可指定的日期、種子和邏輯指紋；沿用既有公開資料與展示場景 |
| SQLite 與 DBM 大量資料、適合分析的非均勻分布 | 未完成 | 提供三個規模，建立具有時間關係的組織、活動與互動資料 |
| 跨儲存驗證、目的地安全、生成紀錄 | 未完成 | 驗證通過後寫出 manifest，安全拒絕覆寫，保存實際筆數、時間及空間 |
| 備份與還原 | 已有 | 實測備份、還原及使用還原資料執行熱門排行 |

## 重現資料集

從專案根目錄執行，每個 `--output` 指定尚未存在的目錄。以下是本次實測指令。

```sh
python3 generate_data.py --size small  --seed 11507 --date 2026-12-06 --output p6-data/small-verified
python3 generate_data.py --size medium --seed 11507 --date 2026-12-06 --output p6-data/medium
python3 generate_data.py --size large  --seed 11507 --date 2026-12-06 --output p6-data/large
python3 generate_data.py --size large  --seed 11507 --date 2026-12-06 --output p6-data/large-repeat
```

`--size` 與 `--output` 為必填，`--seed` 為整數，預設 11507。基準日 `--date` 指臺北時間當日 00:00，接受 2000～2099 年的 ISO 日期，預設 2026-12-06。日期影響時間窗，種子影響抽樣。四個展示帳號沿用原有密碼及隨機 salt；SQL 邏輯指紋以固定值代表這四列的密碼雜湊。DBM 行為鍵由時間及固定序號組成，內容指紋與 DBM 實體排序無關。比對時使用同一份程式版本及 Python 環境。

產生器對原專案 `data/`、環境指定的 `NTU_DATA_DIR` 及其子目錄拒絕生成。目的地用獨占建立，任何既有目錄都會拒絕。含 `.p6-incomplete` 的目錄代表未完成，應另選新路徑重試。成功的資料夾有 `p6-manifest.json`。本地使用 `p6-data/`，其內容排除於 Git，SQLite、DBM、備份與 manifest 檔名也有忽略規則。

## 模型與分布

- 以既有 migration 安裝 v7。安裝完成後才在開啟 FK、recursive triggers 的 SQLite 連線中執行單一生成交易。沿用展示帳號、分類、場地、活動模板與既有活動建立和成員歷程函式。批次插入帳號、報名與收藏。DBM 使用既有鍵值格式，以單次開啟串流寫入，P4 日索引沿用既有方式在需要時建立。
- 真實公開活動欄位僅沿用既有資料來源，收錄基準日之前已開放報名的既有三場外部活動。這些場次沒有合成的站內報名及瀏覽。原 seed 中的角色、組織授權、其他活動、互動及 P6 新增資料皆為模擬。使用者郵件使用 `ntu.example`，新增帳號無登入密碼。來源與官方場次見 [DATA.md](../DATA.md)。
- 組織成立由 Operator 審核。組織活動由創始 Manager 建立，加入與升任由組織內 Manager 審核。包含核准、拒絕、撤回、待審與不同審核天數。離開保留原 membership 與歷程。關閉流程安排在活動完成後，核准關閉的組織由 Operator 結束待審申請。
- 組織規模與活動量以偏態權重抽樣，學期間的歷史活動密度比寒暑假高。活動以不同主題、個人或組織主辦、公開或成員限定分布。模擬熱門程度會影響使用率、收藏與瀏覽；活躍者在公開活動中較常被抽到。額滿活動的早期取消先釋位，才插入後續報名。取消活動保留當時合理的報名及瀏覽。
- 瀏覽事件具不同熱度，常客較易重複造訪同一場活動，瀏覽者及活動在 SQL 皆可查得。瀏覽分布跨越 168 小時邊界。Medium 的活動 200 有 362 次瀏覽、145 名不同瀏覽者；Large 的活動 6000 有 17 名不同瀏覽者及 3 次重複瀏覽。

## 實際結果

環境為 macOS 26.2 arm64、Python 3.9.6、SQLite 3.51.0、`dbm.dumb`。時間分開記錄，生成含 schema 安裝、寫入和關閉儲存，驗證另計。DBM 空間為生成後 `.dat`、`.dir`、`.bak` 及 lock 檔大小總和；SQLite 欄位列主檔，大小均為檔案位元組數。第一次瀏覽排行榜後的日索引會額外占用空間。

| 規模 | 生成秒數 | 驗證秒數 | SQLite bytes | DBM bytes | 瀏覽總數 | 最近 168 小時 | 較舊 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Small | 1.135 | 0.158 | 2,666,496 | 1,675,711 | 2,500 | 149 | 2,351 |
| Medium | 9.017 | 2.500 | 10,334,208 | 53,876,649 | 80,000 | 10,540 | 69,460 |
| Large | 44.179 | 13.481 | 35,233,792 | 337,566,025 | 500,000 | 83,022 | 416,978 |

| SQLite 資料表 | Small | Medium | Large |
|---|---:|---:|---:|
| category | 6 | 6 | 6 |
| event | 200 | 1,600 | 6,000 |
| event_audience | 8 | 224 | 826 |
| event_cancellation | 1 | 77 | 306 |
| event_category | 337 | 2,699 | 10,074 |
| event_host | 0 | 0 | 0 |
| favorite | 10,509 | 31,351 | 93,767 |
| membership_application | 134 | 3,131 | 15,446 |
| membership_history | 132 | 3,090 | 15,300 |
| organization | 9 | 48 | 153 |
| organization_application | 9 | 60 | 204 |
| organization_closure_request | 4 | 8 | 17 |
| organization_member | 120 | 3,000 | 15,000 |
| organization_request | 0 | 0 | 0 |
| registration | 16,659 | 61,045 | 204,195 |
| role | 2 | 2 | 2 |
| user_account | 1,000 | 5,000 | 15,000 |
| user_role | 1,001 | 5,001 | 15,001 |
| venue | 9 | 9 | 9 |

Large 有 180,046 筆 Confirmed、24,149 筆 Cancelled 報名。其已發布或已取消的站內活動中，有 722 場額滿、4,786 場部分滿席、356 場無有效報名。成員申請有 14,996 筆核准、154 筆拒絕、150 筆撤回與 146 筆待審，已審核案件耗時 1～21 天、平均 10.96 天。完整月份、分類、組織狀態、席次及各儲存指紋見 [實測 JSON](p6-results.json)。

## 驗證

Small 重生比對由專項測試通過。兩次 Large 的 SQL 邏輯指紋、分布與 DBM 指紋完全相同。三個規模的 `PRAGMA integrity_check` 均為 `ok`，`PRAGMA foreign_key_check` 均無異常，16 個 SQL 驗證項目均為零違規。SQLite 的完整性檢查涵蓋資料表／索引一致性，另外查詢帳號、會員、報名和收藏的業務唯一鍵。業務驗證包含有效 Manager、申請及歷程關聯、取消時間、角色、容量和報名及活動時間。成員限定報名及瀏覽依操作當時的歷程判斷，實測包含目前已退會且保留報名的使用者。逐筆解碼 DBM 瀏覽，查核 SQL 活動、使用者、時間及限定資格。SQL 驗證器針對生成快照，網站互動後會增加紀錄。

```sh
python3 -m unittest test_p6_generation -v
python3 -m unittest discover -v
```

完整基線 106/106（81.607 秒），P6 專項 6/6（4.231 秒），完整回歸 112/112（89.935 秒），包含 P5 的 7 個並行與回滾測試。測試紀錄見 [基線輸出](tests-p6-baseline.txt)、[P6 專項輸出](tests-p6-specialized.txt)、[回歸輸出](tests-p6-regression.txt)。專項涵蓋相同種子重生、既有與正式路徑拒絕、模擬生成中斷、可攜備份／還原、還原後 P4 排行，以及注入孤立 DBM 瀏覽後拒絕驗證。

## 用生成資料操作網站

1. 複製 Medium 快照到新目錄並啟動，由網站寫入副本。使用目前日期重新生成自訂 Medium 可保留互動時段，固定日期的驗證快照仍供分析使用。

   ```sh
   P6_WEB_ROOT="$(mktemp -d)" || exit 1
   cp -R p6-data/medium "$P6_WEB_ROOT/data"
   NTU_DATA_DIR="$P6_WEB_ROOT/data" python3 server.py --host 127.0.0.1 --port 8766
   ```

2. 開啟 `http://127.0.0.1:8766/`，登入「學生一」，在活動探索搜尋「底片」，開啟「暗房裡的臺大：底片沖洗體驗」，或直接到 `/#event/1`。
3. 按「立即報名」，確認出現「取消報名」。再按「取消報名」並確認，應再次出現「立即報名」。
4. 開啟「排行榜」的「近期熱門」，確認頁面顯示 168 小時內不重複瀏覽者。再點「組織申請」，確認顯示成立、加入或升任流程。
5. 停止網站後，檢查副本中的 SQLite。使用者 1、活動 1 的報名應為 Cancelled，且有取消時間。

2026-12-06 已以 headless Chrome 158 實際操作以上功能。報名與取消均回傳 200，搜尋呈現相符活動，排行榜與組織頁正常載入，並核對 SQL 的取消結果。

## 交接給 P7／P8

P7 可先在 Medium 調整工作流程，正式比較以 Large 為基準。P8 也使用同一 Large 的副本，保留原始集及既有索引做對照。固定參數為 `--size large --seed 11507 --date 2026-12-06 --output p6-data/large`。P7 的排行或時間窗如要重現這次的生成狀態，採該臺北基準時間。生成器在載入後依現有架構執行 `ANALYZE`，未引入新索引。生成的既有 `event_host`、`organization_request` 為零列，現有工作流程使用 scoped roles 與新申請表。

隊員可執行同一生成指令，也可在服務停止時，用現有備份工具交接兩個儲存。

```sh
NTU_DATA_DIR=p6-data/medium python3 backup.py save p6-data/medium.zip
python3 backup.py restore p6-data/medium.zip p6-data/medium-restored
```

備份工具會將 DBM 原始紀錄匯出成 JSON，還原後由 P4 重建索引。實測可攜往返使用 Small。Large 的備份 JSON 記憶體需求會增加，跨機建議使用固定參數重生。P7、P8 的查詢、索引實驗及正式部署均留給後續階段。
