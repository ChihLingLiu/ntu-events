> 副本：原檔為 `docs/concurrency-control.md`，於 2026-12-11 複製；原檔未修改。

# 交易與併行控制

SQLite WAL，每個 HTTP 請求獨立連線。`api.dispatch` 對寫入先 `BEGIN IMMEDIATE`，再讀帳號狀態、權限、活動及報名數；不是先查剩餘名額才取得鎖。所有報名、取消、容量修改、活動取消及管理員停權共用相同寫入策略。SQLite 序列化整個資料庫的寫入，並非 PostgreSQL 的 row lock；讀者可繼續使用 WAL snapshot。

同一事件的有效名額檢查與 INSERT/UPDATE 在同一交易內。唯一鍵 `(user_id,event_id)` 防重複，已取消者更新原列，重複有效報名回傳既有結果。資料庫 registration triggers 再檢查容量、報名時段及帳號狀態。建立活動先 Draft、寫分類、再 Published，任何例外由 connection context rollback。10 秒鎖等待逾時回傳 503，前端可重試；不做無限重試。

取消活動保留 Confirmed/Cancelled 歷史，不再接受新報名；有效參與報表依活動狀態篩選。停用帳號不刪除歷史。Admin 可呼叫 `POST /api/admin/accounts/status`，JSON 為 `{"user_id":4,"account_status":"Suspended"}`；此管理 API 尚無前端按鈕。每次請求重讀狀態，既有 session 立即失去受限操作權。

執行 `python3 -m unittest test_audit.AuditTests -v`。測試含 6 個獨立 HTTP clients 搶 2 席、5 回合，共 30 個同步請求；另含同帳號重送、取消對報名、容量修改對報名、活動取消對報名。Barrier 同步啟動，非依序送出。

展示：正常視窗與無痕視窗登入 student、student2，開活動 1，同按報名，只有一人成功。以名單及 SQLite 有效報名數交叉確認；取消後讓另一人報名。前端 8 秒刷新不記瀏覽。真實雙瀏覽器操作需小組現場演練，HTTP 並行通過不代表已人工驗證畫面。

限制：單一應用程序儲存登入 sessions；多程序 DBM 使用 Unix flock，但跨平台未驗證。DBM 與 SQLite 沒有跨庫原子交易；行為寫入失敗不影響報名，排行榜失敗回傳 503，不以假分數替代。
