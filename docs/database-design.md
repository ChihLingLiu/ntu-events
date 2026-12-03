# 實際資料庫設計

SQLite 的 11 張表以 `schema.sql` 為準。型別沿用 INTEGER ID、TEXT 日期；所有 API 時間正規化為臺北本地 ISO 秒精度，DBM 時間帶 +08:00。`integrity.sql` 已對業務時間欄位的新增／更新加入合法日曆及格式驗證；歷史既有列不自動改寫，不混用 UTC 無時區字串。現有 Proposal 第 3、10 頁皆為截止「不晚於」開始，故保留 `registration_end <= start_time`，不套用貼文誤寫的嚴格小於。

草稿也必須有完整時間、地點、報名方式；可缺分類，發布時需有效分類。下架及取消視為封存，API 不允許重新發布。管理員下架、使用者取消皆保留報名。活動發布者必須仍為 Approved 組織 Manager；原建立者失去資格後的活動重新發布將被 trigger 阻擋，此既有規則未放寬。

## 候選鍵與功能相依

每列的「鍵 → 其餘欄位」是目前系統承認的功能相依；不由樣本值推論額外相依。

| 表 | 候選鍵／決定項 | 非鍵屬性及分析 |
|---|---|---|
| user_account | user_id；email（NOCASE） | 名稱、hash、建立時間、狀態；email 不是名稱的決定項 |
| role | role_id；role_name | 兩個候選鍵，無非鍵依賴 |
| user_role | (user_id,role_id) | 純關聯，沒有非鍵屬性 |
| organization | organization_id | 名稱、說明、時間、狀態；名稱不唯一 |
| organization_member | (organization_id,user_id) | 角色與加入時間依賴整個組合 |
| category | category_id；category_name | is_active 依賴任一候選鍵 |
| venue | venue_id | 名稱、地址；同名場地可能不同，未假定名稱唯一 |
| event | event_id | 建立者、組織、場地、內容、時間、方式、容量、狀態；不儲存場地地址或主辦單位名稱 |
| event_category | (event_id,category_id) | 純關聯 |
| registration | registration_id；(user_id,event_id) | 時間及狀態依賴候選鍵；不是每次報名操作一列 |
| favorite | (user_id,event_id) | 收藏時間依賴完整組合 |

在上述 FD 假設下，欄位為原子值，複合鍵無部分相依，沒有已知非鍵決定項或遞移相依，可支持 1NF、2NF、3NF、BCNF 的判定。角色、分類、收藏已分開，沒有發現同表獨立多值事實的非平凡 MVD；4NF 僅在此業務假設下成立，無法由 DDL 或有限資料證明所有可能的 MVD。沒有快取報名人數或分數的 denormalization，因此沒有同步計數器的維護負擔。

## NoSQL 行為資料

沿用 GDBM 或 dbm.dumb 鍵值資料庫，明確禁止 SQLite-backed DBM。邏輯 event_views 為所有 `log/<帶時區時間>/<uuid>` 鍵中 kind=view 的紀錄；鍵包含唯一 ID 與 viewed_at，JSON 值為 `["view", event_id, visitor_hash]`。這是既有實體格式，沒有另建 MongoDB collection 或假裝使用 MongoDB aggregation。

登入訪客雜湊 `u:<user_id>`；匿名訪客使用 30 天隨機 HttpOnly cookie，再 hash。不同裝置、清除 cookie、登入前後可能算不同人，並非反作弊系統；不儲存 IP。列表與 refresh 不記瀏覽，真正詳情 GET 記錄。重試可能增加原始 page views，但期間內相同訪客只貢獻 1 個 unique view，因此不灌排行榜分數。

預設最近 7 個臺北曆日（含今天午夜至現在），非 168 小時。唯一訪客＋1 倍有效新收藏，沿用已有明確公式；`NTU_RANKING_DAYS`、`NTU_FAVORITE_WEIGHT` 可調，若要使用貼文建議權重 3 設後者為 3。兩庫用同一時間上界，排除未來紀錄。僅 Published 入榜，保留已結束活動供歷史曝光分析；同分開始時間降冪、event_id 升冪。

DBM 無二級索引，查詢掃描 log keys 並以 set 去重，複雜度 O(N)，記憶體 O(期間內唯一訪客組合)。SQL 收藏使用 `(event_id,created_at)` 索引。此資料量先沿用架構；大量行為資料需實測後考慮日期分桶或支援索引的 NoSQL，不能宣稱已有索引加速。孤立 event_id 不會加入 SQL 活動榜，未發布事件亦不顯示。兩庫一致性是查詢時交集，不是跨庫 FK。

## Migration

`migrations.py:migrate` 將 user_version=1 的 FK 表交易式重建為明確 ON UPDATE RESTRICT，原樣複製每列並重建 indexes/triggers，檢查 foreign_key_check 後提交 version=2；失敗 rollback。新資料直接使用 v2。`db.init_db` 自動執行；請先停止服務並 `python3 backup.py save before-v2.zip`，再啟動。不可用修改 sqlite_master 的方式繞過驗證。舊版備份還原到新目錄後也適用，原備份不變。

## 可重現的設計參考

[實際 Schema／資料字典／關聯圖](schema-reference.md) 由 `python3 schema_docs.py` 根據目前 DDL 產生，含全部欄位、FK、索引及 CHECK／trigger。原已繳交 Proposal 不變。

行為紀錄讀取與匯入使用共同格式驗證；損壞資料不刪除、不跳過計算假分數，而是使統計標示不可用。備份不得把缺少 DBM 的目錄默認成空行為資料庫；還原必須先驗證完整備份。
