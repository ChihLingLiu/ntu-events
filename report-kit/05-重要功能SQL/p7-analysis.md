> 副本：原檔為 `docs/p7-analysis.md`，於 2026-12-11 複製；原檔未修改。
>
> 【更新註記】本次改版新增「其他」分類，A2 分類名額的結果會從 6 列變成 7 列（「其他」目前沒有活動，數值為 0）。SQL 本身不變。

# P7 操作與分析

## 重現分析

先用同一份資料目錄啟動過系統，確認 SQLite 與 DBM 都已建立。從專案根目錄執行：

```bash
python3 p7_analysis.py > /tmp/ntu-p7-analysis.json
```

使用自訂資料目錄時，執行啟動與分析指令都須指定相同的 `NTU_DATA_DIR`。分析程式使用 SQLite 唯讀查詢交易和既有熱門榜服務。舊備份的 DBM 日期索引可能在首次查詢時自動建立。

## O1–O5 操作查詢

以下是實際服務使用的核心 SQL。流程由 API 驗證身分、權限及狀態，寫入由 `BEGIN IMMEDIATE` 交易包住。用表中的 API 重現完整流程。

| 項目 | API | 完成效果 |
| --- | --- | --- |
| O1 搜尋 | `GET /api/events?q=講座&category_id=1` | 查找已發布活動，搭配文字、分類及期間篩選。 |
| O2 站內報名 | `POST /api/events/{id}/register` | 檢查資格、開放時間、名額與既有紀錄。首次寫入，重報更新原列。 |
| O3 核准成立 | `POST /api/organization-applications/creation/{id}/review` | 建立組織及申請人的 Manager 資格，同時更新申請及異動歷史。 |
| O4 核准加入或升任 | `POST /api/organization-applications/membership/{id}/review` | 更新成員角色及狀態，保留申請與異動歷史。 |
| O5 核准關閉 | `POST /api/organization-closures/{id}/review` | 確認沒有未結束的已發布活動，結案待審申請，保存歷史。 |

O1、O2 的 SQL 見 [SQL 與 NoSQL 分析](sql-analysis.md)。O3–O5 的審核請求以 JSON 傳入 `{"status":"Approved"}`。O3 由平台營運者操作，O4 由該組織現任負責人操作，O5 由平台營運者操作。核心 SQL 如下。

```sql
-- O3：建立組織，接著在同一交易更新申請並授予 Manager。
INSERT INTO organization(organization_name,organization_type,description,created_at,status)
VALUES (:name,:type,:description,:now,'Approved');
UPDATE organization_application
SET status='Approved',reviewed_at=:now,reviewed_by=:actor,review_note=:note,organization_id=:org
WHERE application_id=:id;

-- O4：更新申請，再加入、恢復或升任成員。
UPDATE membership_application
SET status='Approved',reviewed_at=:now,reviewed_by=:actor,review_note=:note
WHERE application_id=:id;
INSERT INTO organization_member(organization_id,user_id,member_role,joined_at,status)
VALUES (:org,:uid,:role,:now,'Active')
ON CONFLICT(organization_id,user_id) DO UPDATE SET member_role=excluded.member_role,status=excluded.status;

-- O5：若第一個查詢有結果就回滾。否則結案待審申請並關閉組織。
SELECT 1 FROM event WHERE organization_id=:org AND status='Published' AND end_time>:now LIMIT 1;
UPDATE membership_application
SET status='Rejected',reviewed_at=:now,reviewed_by=:actor,review_note='組織已關閉'
WHERE organization_id=:org AND status='Pending';
UPDATE organization_request
SET status='Rejected',reviewed_at=:now,reviewed_by=:actor,review_note='組織已關閉'
WHERE organization_id=:org AND status='Pending';
UPDATE organization_closure_request
SET status='Approved',reviewed_at=:now,reviewed_by=:actor,review_note=:note WHERE request_id=:id;
UPDATE organization SET status='Closed' WHERE organization_id=:org;
```

O3、O4 都透過 `memberships.set_membership()` 更新成員並寫入 `membership_history`。

## A1–A5 分析口徑

SQL 定義和輸出欄位見 [分析程式](../p7_analysis.py)。時間一律使用臺北時間。A2、A3、A5 的期間從 12 個完整月份前的月初起，到執行時間為止。A4 只用完整月份。

| 項目 | 指標與例外 | 營運用途 |
| --- | --- | --- |
| A1 熱門排行（DBM＋SQLite） | 重用 P4，過去 168 小時合格帳號去重，取尚未開始、符合資格的公開活動前 10 名。無符合活動時回傳空陣列。 | 挑選近期受關注的活動。 |
| A2 分類名額 | 對期間內結束、目前為 Published 的站內活動逐場算報名數除以容量，分類內取平均。滿額率為滿額場次除以合格場次。多分類活動各算一次，沒有合格活動時百分比為 NULL。 | 判斷哪些類別適合調整容量。 |
| A3 組織成效 | 活動以開始時間入期間，限目前為 Published。以有效報名數排名，同分同名次。成員參與率為至少有效報名一次的現任有效成員去重數，除以目前有效成員數。無有效成員時為 NULL。 | 比較活動供給及現任成員的參與程度。 |
| A4 每月趨勢 | 活動按開始月份，報名按目前 Confirmed 紀錄的最近報名月份歸類，兩者皆限目前為 Published 的活動。補零月份，前月為零或不存在時成長率為 NULL，三個月移動平均於期初採可用月份。 | 觀察季節性活動與報名變化。 |
| A5 成員申請審核 | 以申請送出時間篩選，核准率為核准數除以已核准或拒絕數，審核耗時取已決案件的平均小時。待審滿 7 天列為逾期。無已決案件時相關百分比與耗時為 NULL。 | 找出審核積壓與處理時間較長的組織。 |

所有報名指標以資料中的有效報名計算。P7 可先核對查詢與空資料、正常資料的輸出，期末引用的數字從整合後的交付版本取得。

## P6 Large 驗收結果

使用 P6 Large（種子 11507，基準日 2026-12-06），資料包含 6,000 場活動、204,195 筆報名與 500,000 筆瀏覽紀錄。以 `NTU_DATA_DIR="$PWD/p6-data/large" python3 p7_analysis.py` 執行，五項分析均成功輸出。

| 分析 | 輸出列數 | 單位 |
| --- | ---: | --- |
| A1 熱門排行 | 10 | 活動 |
| A2 分類名額 | 6 | 活動分類 |
| A3 組織成效 | 153 | 組織 |
| A4 每月趨勢 | 12 | 完整月份 |
| A5 成員申請審核 | 153 | 組織 |

A5 以申請建立時間篩選。這次驗收期間為臺北時間 2025-12-01 00:00:00 至 2026-12-06 13:32:14，共納入 150 筆成員申請。用同一組起訖條件直接查 SQLite，結果同為 150 筆。全表 15,446 筆申請中，其餘 15,296 筆建立於分析起日之前，保留在原始資料。A5 的 153 列為組織彙總。重跑時 A1 和 A5 的時間上界會依執行時間更新。
