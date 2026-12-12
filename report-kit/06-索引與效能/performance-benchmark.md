> 副本：原檔為 `docs/performance-benchmark.md`，於 2026-12-11 複製；原檔未修改。

# 效能實測（2026-11-28）

使用隔離、固定 NTU_SEED_DATE=2026-11-28 的合成資料。benchmark.py 複製到記憶體，索引移除／建立只在副本執行；一輪暖機、七輪計時、取中位數，核對查詢結果相同。100 次事件查詢不是單條 SQL 延遲。兩種寫法各查完整活動集合，不能直接和前述 100 次查詢比較。

```text
macOS-27.0.1-arm64-arm-64bit
Python 3.12.7 | packaged by Anaconda, Inc. | (main, Oct  4 2024, 08:22:19) [Clang 14.0.6 ]
SQLite 3.45.3
報名紀錄 14346 筆
SEARCH registration USING INDEX sqlite_autoindex_registration_1 (ANY(user_id) AND event_id=?) ｜100 次查詢中位數 42.847 ms
SEARCH registration USING COVERING INDEX ix_reg_event_status (event_id=? AND status=?) ｜100 次查詢中位數 0.865 ms
correlated 0.580 ms [(3, 0, 0, 'SCAN e'), (7, 0, 0, 'CORRELATED SCALAR SUBQUERY 1'), (12, 7, 0, 'SEARCH r USING COVERING INDEX ix_reg_event_status (event_id=? AND status=?)')]
preaggregate 1.215 ms [(3, 0, 0, 'MATERIALIZE counts'), (10, 3, 0, 'SCAN registration USING COVERING INDEX ix_reg_event_status'), (45, 0, 0, 'SCAN e'), (51, 0, 0, 'BLOOM FILTER ON c (event_id=?)'), (61, 0, 0, 'SEARCH c USING AUTOMATIC COVERING INDEX (event_id=?) LEFT-JOIN')]
```

複合 covering index 降低訪問資料列的成本，此次約 49.5 倍加速。保留現有索引，沒有再建立同義索引。每筆報名寫入也需維護此索引，會增加空間與寫入成本，尚未量測該成本。相關子查詢在本資料集勝過預聚合，不代表所有資料分布均如此。

既有其他索引：event(status,start_time,event_id)、event(created_by,event_id)、event(organization_id,event_id)、event_category(category_id,event_id)、favorite(event_id,created_at)、organization_member(user_id,member_role)，以及 PK/UNIQUE 自動索引。未因候選清單而全部新增。DBM 查詢為掃描，沒有二級索引或 EXPLAIN；大規模 NoSQL、百萬筆 SQL 與高寫入負載：NOT VERIFIED。

重現：在新 NTU_DATA_DIR 執行 `NTU_SEED_DATE=2026-11-28 python3 benchmark.py`。實際數字依硬體、SQLite 版本與分析統計而變；舊 README 數字已由此次測量取代。
