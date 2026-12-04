# 實際資料庫設計

目前 schema v5 有 19 張業務表，以 `schema.sql`、`integrity.sql`、`integrity_v5.sql` 為準。型別沿用 INTEGER ID、TEXT 日期；所有 API 時間正規化為臺北本地 ISO 秒精度，DBM 時間帶 +08:00。`integrity.sql` 已對業務時間欄位的新增／更新加入合法日曆及格式驗證；歷史既有列不自動改寫，不混用 UTC 無時區字串。現有 Proposal 第 3、10 頁皆為截止「不晚於」開始，故保留 `registration_end <= start_time`，不套用貼文誤寫的嚴格小於。

草稿也必須有完整時間、地點、報名方式；可缺分類，發布時需有效分類。下架及取消視為封存，API 不允許重新發布。管理員下架、使用者取消皆保留報名。活動發布者必須仍為 Approved 組織 Manager；原建立者失去資格後的活動重新發布將被 trigger 阻擋，此既有規則未放寬。

## 候選鍵與功能相依

每列的「鍵 → 其餘欄位」是目前系統承認的功能相依；不由樣本值推論額外相依。

| 表 | 候選鍵／決定項 | 非鍵屬性及分析 |
|---|---|---|
| user_account | user_id；email（NOCASE） | 名稱、hash、建立時間、狀態；email 不是名稱的決定項 |
| role | role_id；role_name | 兩個候選鍵，無非鍵依賴 |
| user_role | (user_id,role_id) | 純關聯，沒有非鍵屬性 |
| organization | organization_id | 名稱、說明、時間、狀態、組織類型、聯絡信箱；`lower(trim(organization_name))` 唯一（SQLite expression index） |
| organization_member | (organization_id,user_id) | 角色、加入時間與成員狀態依賴整個組合 |
| category | category_id；category_name | is_active 依賴任一候選鍵 |
| venue | venue_id | 名稱、地址；同名場地可能不同，未假定名稱唯一 |
| event | event_id | 建立者、組織、場地、內容、時間、方式、容量、狀態；不儲存場地地址或主辦單位名稱 |
| event_category | (event_id,category_id) | 純關聯 |
| registration | registration_id；(user_id,event_id) | 時間及狀態依賴候選鍵；不是每次報名操作一列 |
| favorite | (user_id,event_id) | 收藏時間依賴完整組合 |
| event_host | event_id（PK/FK） | 主辦公開暱稱，只在有暱稱的活動保留一列 |
| event_audience | event_id（PK/FK） | 純識別關聯，存在代表限定主辦組織成員，不重存 organization_id |
| organization_request（legacy） | request_id | 申請人、名稱快照、組織目標、理由與審核歷史；不把快照當目前名稱 |
| organization_application | application_id | 建立組織申請資料、狀態、審核；核准後 organization_id 為非 NULL 唯一結果，不能假定 Pending 時為候選鍵 |
| membership_application | application_id | Join/Promotion 申請、user_id、organization_id、目標角色、說明及審核資料；同組合可有多次歷史，只有 Pending 唯一 |
| organization_closure_request | request_id | 申請人、組織、理由、狀態、審核；只限制每個組織同時一件 Pending |
| membership_history | history_id | 成員複合 FK、角色/狀態前後值、異動種類、時間、行為人與可選申請來源；非現況重複快取 |
| event_cancellation | event_id（PK/FK） | 取消時間、取消者及理由；每活動至多一筆，不杜撰 legacy 取消資料 |

在上述 FD 假設下，欄位為原子值，複合鍵無部分相依，沒有已知非鍵決定項或遞移相依，可支持 1NF、2NF、3NF、BCNF 的判定。角色、分類、收藏已分開，沒有發現同表獨立多值事實的非平凡 MVD；4NF 僅在此業務假設下成立，無法由 DDL 或有限資料證明所有可能的 MVD。沒有快取報名人數或分數的 denormalization，因此沒有同步計數器的維護負擔。

P1 補充與取捨：

- **1NF／2NF：** 每列一個事實，文字欄位是單一說明，角色、分類、收藏與會員 M:N 各自建表。`user_role`、`organization_member`、`event_category`、`favorite` 的非鍵屬性若存在，皆依賴完整複合鍵。
- **3NF／BCNF：** 上述候選鍵與 FD 假設適用於各現行實體；場地資訊不重存到 event，平台角色不存到組織角色，活動原建立者與組織所有權分開。不把條件式 UNIQUE（Pending 或非 NULL）誤當成整表候選鍵，也不由資料樣本推導額外 FD。
- **有意保留的歷史欄位：** 舊申請與新建立申請的組織名稱、聯絡資料是送件當時快照，不依賴目前組織資料；history 的 from/to 是事件當時的狀態，而不是 membership 當前值。history 的可選申請 FK 同時保留成員對象，形成跨表可推導資訊；為支援無申請異動和歷史查詢保留，使用 `membership_history_application` trigger 驗證對象一致，不能當成無條件 BCNF 證明。`change_type` 與前後狀態的重疊資訊是可讀歷史事件類型，CHECK 限制一致性。
- **角色：** 既有 User/Admin 為平台角色，Admin 對應規格 Operator；Member/Manager 屬 `(organization_id,user_id)`，不授予全域 Admin。維持 legacy Admin 同時具有 User 的資料，不在 P1 強制移除其既有角色；P2/P3 再實作 Operator 與學生業務的完整互斥授權。
- **正規化名稱：** SQLite `lower(trim(name))` 只處理 SQLite 支援的大小寫與首尾空格，未合併台／臺、Unicode 異體或同義名稱；現有衝突拒絕升級，不猜測合併。申請中的組織名稱是快照，不強制 FK 到尚未建立的組織。
- **時間與狀態：** organization 使用 Pending/Approved/Suspended/Closing/Closed 單一狀態欄，避免另一個重複 lifecycle；event 保留出版狀態，活動是否已結束由時間推導。P2/P3 的跨列工作流程不以不必要的資料表取代。


## NoSQL 行為資料

沿用 GDBM 或 dbm.dumb 鍵值資料庫，明確禁止 SQLite-backed DBM。邏輯 event_views 為所有 `log/<帶時區時間>/<uuid>` 鍵中 kind=view 的紀錄；鍵包含唯一 ID 與 viewed_at，JSON 值為 `["view", event_id, visitor_hash]`。這是既有實體格式，沒有另建 MongoDB collection 或假裝使用 MongoDB aggregation。

登入訪客雜湊 `u:<user_id>`；匿名訪客使用 30 天隨機 HttpOnly cookie，再 hash。不同裝置、清除 cookie、登入前後可能算不同人，並非反作弊系統；不儲存 IP。列表與 refresh 不記瀏覽，真正詳情 GET 記錄。重試可能增加原始 page views，但期間內相同訪客只貢獻 1 個 unique view，因此不灌排行榜分數。

預設最近 7 個臺北曆日（含今天午夜至現在），非 168 小時。唯一訪客＋1 倍有效新收藏，沿用已有明確公式；`NTU_RANKING_DAYS`、`NTU_FAVORITE_WEIGHT` 可調，若要使用貼文建議權重 3 設後者為 3。兩庫用同一時間上界，排除未來紀錄。僅 Published 入榜，保留已結束活動供歷史曝光分析；同分開始時間降冪、event_id 升冪。

DBM 無二級索引，查詢掃描 log keys 並以 set 去重，複雜度 O(N)，記憶體 O(期間內唯一訪客組合)。SQL 收藏使用 `(event_id,created_at)` 索引。此資料量先沿用架構；大量行為資料需實測後考慮日期分桶或支援索引的 NoSQL，不能宣稱已有索引加速。孤立 event_id 不會加入 SQL 活動榜，未發布事件亦不顯示。兩庫一致性是查詢時交集，不是跨庫 FK。

## Migration

`migrations.py:migrate` 支援 v1/v2/v3 到 v5 的原子升級（先重建既有表、原值複製並新增 v4 的五張基礎表與 v5 guards）；v4 到 v5 只在原表新增五個 DELETE triggers，不重建、不修改既有業務列、不再建立 baseline history。先確認既有完整性與 FK，再檢查必要欄位/PK/FK metadata 與具名索引／trigger 定義；版本更新及 DDL 同一交易。遇未知版本、缺漏核心 schema、名稱衝突或未預期 legacy 欄位安全拒絕；失敗 rollback。已有 v5 啟動也檢查必要 schema，未全面證明任意外部修改的 CHECK 或資料語意。舊備份還原到新目錄後適用。正式升級前先停止服務並備份，勿直接覆蓋 data。

## 可重現的設計參考

[實際 Schema／資料字典／關聯圖](schema-reference.md) 由 `python3 schema_docs.py` 根據目前 DDL 產生，含全部欄位、FK、索引及 CHECK／trigger。原已繳交 Proposal 不變。

行為紀錄讀取與匯入使用共同格式驗證；損壞資料不刪除、不跳過計算假分數，而是使統計標示不可用。備份不得把缺少 DBM 的目錄默認成空行為資料庫；還原必須先驗證完整備份。
