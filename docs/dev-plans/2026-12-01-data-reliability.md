# Data Reliability Implementation Plan

Goal: 依專案 SKILL.md 改善實際資料錯誤與還原安全，保留現有架構與資料。
Spec: repository 上一層的 SKILL.md（Project_專案/SKILL.md）及 docs/project-audit.md。

採用共同的 DBM 紀錄驗證器，讀取時將壞資料回報成可辨識錯誤；匯入前完整驗證。相較於直接跳過壞資料，這可避免不知情地顯示不完整排行。資料不自動刪除，跨庫孤立 ID 仍由公開排行 SQL 交集排除。

- [x] 先測 malformed JSON 結構／無時區／非法 ID、備份缺檔、無效匯入不留下部分紀錄、舊快照相容與正常 roundtrip。
- [x] analytics.py：共同 decode／validation；統計及備份不得默默建立缺失資料庫；ValueError 由現有 API unavailable 邏輯接住。
- [x] backup.py：備份兩庫完整性驗證，還原先驗證行為資料再安裝，錯誤不建立目標資料夾。
- [x] 同步 database-design 文件，補技能要求的知識／功能／程式／驗證證據與技術取捨。
- [x] 完整 unittest discovery、語法與 diff 檢查；保留未提交變更，不 push、不動現有資料。

審查另確認並修正重啟自動補造 DBM、缺必要 SQL schema 仍能備份的漏洞。首次 SQL-only 初始化提供明確 --init-demo-behavior 選項，既有歷史遺失仍須完整還原。全套 40 次測試執行（30 個獨立測試方法）通過，52.120 秒；原始輸出見 docs/tests-reliability.txt。
