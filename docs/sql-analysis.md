# SQL 與 NoSQL 分析

所有值使用參數綁定。業務寫入先經 API 身分與權限檢查，以下 SQL 不應繞過 service 直接用於正式資料。具體交易邊界見 concurrency-control.md。

## 五項常用操作

1. 活動搜尋：`api.Events.browse` 組合條件，`event_queries.EVENT_SELECT` 分別查詢報名與收藏，避免 JOIN 膨脹。

```sql
SELECT e.event_id,e.title FROM event e
WHERE e.status='Published' AND instr(lower(e.title),lower(:q))>0
AND EXISTS(SELECT 1 FROM event_category ec WHERE ec.event_id=e.event_id AND ec.category_id=:cid)
ORDER BY e.start_time,e.event_id;
```

2. 報名：`Events.register`，先持有寫入鎖再讀取事件與有效報名數。

```sql
BEGIN IMMEDIATE;
SELECT capacity,status,registration_start,registration_end FROM event WHERE event_id=:eid;
SELECT count(*) FROM registration WHERE event_id=:eid AND status='Confirmed';
INSERT INTO registration(user_id,event_id,registered_at,status) VALUES(:uid,:eid,:now,'Confirmed');
COMMIT;
```

3. 取消及重新報名：同一列更新，service 再驗證期限及容量。

```sql
UPDATE registration SET status='Cancelled',cancelled_at=:now WHERE event_id=:eid AND user_id=:uid;
-- 重新報名（另一筆交易）：
UPDATE registration SET status='Confirmed',registered_at=:now,cancelled_at=NULL WHERE event_id=:eid AND user_id=:uid;
```

4. 收藏與取消：重送不產生重複，也不刷新既有收藏時間。

```sql
INSERT INTO favorite(user_id,event_id,created_at) VALUES(:uid,:eid,:now)
ON CONFLICT(user_id,event_id) DO NOTHING;
DELETE FROM favorite WHERE user_id=:uid AND event_id=:eid;
```

5. 主辦者發布：先建立／更新 Draft、寫分類，再發布；trigger 保證有效分類及 Approved 組織 Manager。

```sql
INSERT INTO event_category(event_id,category_id) VALUES(:eid,:cid);
UPDATE event SET status='Published' WHERE event_id=:eid;
```

## 分析查詢

前四項以下 SQL 直接摘自 `event_queries.reports`，管理後台呼叫同一份實作。分類採全額歸因，各分類總和不可當全站總數。

### 分類參與：調整活動類型及宣傳資源

```sql
WITH registrations AS (
          SELECT event_id,COUNT(*) n FROM registration WHERE status='Confirmed' GROUP BY event_id
        ), favorites AS (SELECT event_id,COUNT(*) n FROM favorite GROUP BY event_id)
        SELECT c.category_id,c.category_name,COUNT(e.event_id) event_count,
               COALESCE(SUM(r.n),0) confirmed_count,COALESCE(SUM(f.n),0) favorite_count
        FROM category c LEFT JOIN event_category ec ON c.category_id=ec.category_id
        LEFT JOIN event e ON e.event_id=ec.event_id AND e.status='Published'
        LEFT JOIN registrations r ON r.event_id=e.event_id LEFT JOIN favorites f ON f.event_id=e.event_id
        GROUP BY c.category_id ORDER BY confirmed_count DESC,c.category_id
```

### 主辦單位成效：比較活動供給與參與

```sql
WITH counts AS (SELECT event_id,COUNT(*) n FROM registration
                        WHERE status='Confirmed' GROUP BY event_id)
        SELECT o.organization_id,o.organization_name,COUNT(e.event_id) event_count,
               COALESCE(SUM(c.n),0) confirmed_count
        FROM organization o LEFT JOIN event e ON e.organization_id=o.organization_id AND e.status='Published'
        LEFT JOIN counts c ON e.event_id=c.event_id GROUP BY o.organization_id
        ORDER BY confirmed_count DESC,o.organization_id
```

### 名額使用率：找出過量或不足容量

```sql
SELECT e.event_id,e.title,e.capacity,COUNT(r.registration_id) confirmed_count
        FROM event e LEFT JOIN registration r ON e.event_id=r.event_id AND r.status='Confirmed'
        WHERE e.status='Published' AND e.registration_type='Internal'
        GROUP BY e.event_id ORDER BY CAST(COUNT(r.registration_id) AS REAL)/e.capacity DESC,e.event_id LIMIT 20
```

### 使用者參與分布：了解高活躍群體（僅管理員）

```sql
WITH reg AS (SELECT user_id,COUNT(*) n FROM registration WHERE status='Confirmed' GROUP BY user_id),
             fav AS (SELECT user_id,COUNT(*) n FROM favorite GROUP BY user_id)
        SELECT u.user_id,u.user_name,u.email,COALESCE(reg.n,0) registration_count,
               COALESCE(fav.n,0) favorite_count FROM user_account u
        LEFT JOIN reg ON reg.user_id=u.user_id LEFT JOIN fav ON fav.user_id=u.user_id
        ORDER BY COALESCE(reg.n,0)+COALESCE(fav.n,0) DESC,u.user_id LIMIT 30
```

### NoSQL 近期熱門與搜尋需求

```python
import analytics
views = analytics.unique_views()  # 真正開啟 DBM、時間篩選、按 event_id 聚合 visitor hash set
searches = analytics.search_terms(7)
print(views, searches)
```

在資料目錄正確設定後，可使用 `python3 -c 'import analytics; print(analytics.unique_views()); print(analytics.search_terms(7))'`。同一 API 請求固定時間上下界，SQL 只取 Published 活動；`recent_views` 為連線上註冊的 Python SQLite 函數，不是 SQLite 內建函數。

```sql
SELECT e.event_id,
 recent_views(e.event_id) + :favorite_weight *
 (SELECT count(*) FROM favorite f WHERE f.event_id=e.event_id
  AND f.created_at>=:week_start AND f.created_at<=:window_end) AS score
FROM event e WHERE e.status='Published'
ORDER BY score DESC,e.start_time DESC,e.event_id;
```

此分析可找近期曝光增加的活動；搜尋詞則揭露尚未報名者的需求。沒有把總歷史報名數除以 7 天瀏覽數冒充轉換率：目前沒有同窗訪客 cohort 的轉換報表，列為未完成。上述四項 SQL 加上 NoSQL 排行／搜尋已滿足至少五項分析，其中至少一項使用 NoSQL。
