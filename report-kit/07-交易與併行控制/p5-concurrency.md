> 副本：原檔為 `docs/p5-concurrency.md`，於 2026-12-11 複製；原檔未修改。
>
> 【更新註記】第 67 行提到的畫面名稱已改版：「組織申請」頁改名為「組織」，申請改用頁面上方的按鈕送出；平台管理員的「成立申請」改在管理後台「待審核」分頁。交易與測試內容不受影響。

# P5 並行與回滾驗證

基線為 `feature/p5-concurrency` 的 `1687f19`（與本地 `develop` 相同）。測試環境為 macOS、Python 3.9.6、SQLite 3.51.0。每個 P5 案例使用全新的 SQLite 與 DBM 目錄，HTTP 伺服器使用獨立的 loopback 埠。原有 `data/` 與備份均未修改。

```sh
python3 -m unittest test_p5_concurrency -v
python3 -m unittest discover -v
```

## 交易與重疊驗證

- 每個 HTTP 請求取得自己的 SQLite 連線。SQLite 使用 WAL，讀取走 `BEGIN` 並讀取快照。寫入在讀取權限、狀態與跨列條件前執行 `BEGIN IMMEDIATE`。同一資料庫一次只允許一筆寫交易，所以第二個寫入者取得鎖後，讀到的是第一筆交易提交後的狀態。連線的鎖等待上限為 10 秒，超時由 API 回覆 503。
- `api.dispatch` 的連線 context manager 將成功的寫入一起提交，遇到例外則整筆回滾。T1 的組織、申請審核欄位、首位負責人與成員歷程共用同一交易。測試觸發器先檢查前三項確已寫入，再讓最後的歷程寫入失敗。觸發器的 `RAISE(ABORT)` 中止該 SQL 語句，而請求邊界負責回滾先前語句。
- 報名與取消、容量修改和活動取消共用寫入鎖。SQLite 的報名唯一鍵、報名狀態與容量觸發器補強 API 檢查。審核在鎖內重新讀取 Pending 狀態。退出在鎖內檢查組織是否仍有其他有效 Manager（帳號和成員資格均為 Active）。
- 並行測試用事件同步真實 HTTP 請求。A 完成業務寫入後停在提交前。B 的獨立連線以零等待時間先嘗試 `BEGIN IMMEDIATE`，實際收到 `database is locked`，再恢復原等待設定並進入正常請求交易。測試確認 B 已到達 `BEGIN IMMEDIATE` 且尚未進入業務邏輯，同時由第三條連線讀取舊的已提交狀態，才放行 A。兩筆請求完成後再以獨立連線讀取最終資料。SQLite 單一 writer 的設計使兩筆交易無法同時持有寫入權。

## 實測結果

| 案例 | 初始資料與操作順序 | HTTP 結果 | 最終資料庫狀態 |
|---|---|---|---|
| T1 組織成立 | Pending 申請。Operator 核准，最後一筆歷程寫入故意失敗。移除測試觸發器後重試，再送重複核准。 | 409 → 200 → 409 | 失敗後組織、會員、歷程筆數不變，申請含審核欄位原樣。成功後三表各增一列，申請連到新組織，申請人是 Active Manager，審核者、時間與歷程均存在。 |
| T2 搶最後一席 | Published，容量 1，零報名。學生一先取得寫入權，學生二競爭同一席。 | 200、409（名額已滿） | 容量仍為 1，只有學生一的 Confirmed 紀錄。 |
| T3 並行審核 | 學生一是成員，晉升申請為 Pending。Manager 2 核准，同組織 Manager 4 帶理由退回。 | 200、409（已處理） | 申請為 Approved，審核者為 2，保留核准時間和原審核說明，只有一筆 Promoted 歷程。 |
| T4 最後兩位 Manager 退出 | 組織 1 僅有有效 Manager 2、4。4 先退出，2 也嘗試退出。 | 200、409（最後一位有效負責人） | Manager 4 的會員列保留為 Left，只有一筆退出歷程，Manager 2 仍有效。 |
| 報名 vs. 縮減容量 | 容量 2，已有一筆報名。先補滿第二席，再嘗試縮為 1。 | 200、409 | 容量仍為 2，兩筆 Confirmed。 |
| 取消報名 vs. 報名 | 容量 1 且已滿。先取消原報名，另一人搶釋出的席次。 | 200、200 | 原列為 Cancelled 且有取消時間，另一人 Confirmed。 |
| 取消活動 vs. 報名 | Published、容量 2，已有一筆報名。先取消活動，另一人嘗試報名。 | 200、409 | 活動為 Cancelled，原報名留存，未新增報名。 |

開發前完整基線 99/99（71.012 秒），P5 專項 7/7（12.846 秒），開發後完整回歸 106/106（82.626 秒）。測試輸出見 [開發前基線](tests-p5-baseline.txt)、[P5 專項](tests-p5-specialized.txt)、[完整回歸](tests-p5-regression.txt)。舊版測試原有的同時送出請求、重複報名、活動更新、回滾及權限案例繼續執行。

## 雙前端手動 Demo（T2）

1. 在專案根目錄開終端機，啟動獨立後端和新展示資料。預設展示活動 1 的名額為 1，且無報名。每次重跑可使用新的臨時目錄。

   ```sh
   P5_DEMO_DIR="$(mktemp -d)" || exit 1
   export NTU_DATA_DIR="$P5_DEMO_DIR"
   unset NTU_SEED_DATE
   printenv NTU_DATA_DIR
   python3 server.py --host 127.0.0.1 --port 8766
   ```

2. 用一般視窗和無痕視窗，或兩個不同瀏覽器設定檔，開啟同一後端首頁。點右上「登入」，分別按「學生一」和「學生二」。兩邊開啟同一個活動詳情 `http://127.0.0.1:8766/#event/1`（暗房裡的臺大：底片沖洗體驗），確認都顯示可報名。若要記錄 HTTP 結果，先在兩邊的開發者工具開啟 Network，篩選 `register`。
3. 倒數後兩邊幾乎同時按「立即報名」。兩個請求都送出時，Network 應顯示一筆 200、一筆 409。成功一方能取消報名，另一方看到「報名名額已滿」。如果另一方在點擊前已刷新而無法送出，請用新臨時目錄重跑。介面每 8 秒同步，也可按「立即更新」。
4. 在成功一方按「取消報名」並確認。另一方按「立即更新」，再按「立即報名」，確認可取得釋出的名額。
5. 以相同的臨時路徑查 SQLite。可在步驟 2、3、4 後各查一次，預期依序為空、單筆 Confirmed、原紀錄 Cancelled 加另一筆 Confirmed。在另一個終端機執行時，將下面的第一個參數換成啟動後端時的絕對路徑。

   ```sh
   python3 - "$NTU_DATA_DIR" <<'PY'
   import sqlite3
   import sys
   from contextlib import closing
   from pathlib import Path

   uri = (Path(sys.argv[1]) / "events.sqlite3").resolve().as_uri() + "?mode=ro"
   with closing(sqlite3.connect(uri, uri=True)) as conn:
       print(conn.execute("SELECT capacity, status FROM event WHERE event_id=1").fetchall())
       print(conn.execute("""
           SELECT user_id, status, cancelled_at FROM registration
           WHERE event_id=1 ORDER BY user_id
       """).fetchall())
   PY
   ```

2026-12-06 實際以 headless Chrome 158 驅動兩個獨立瀏覽器工作階段點擊原有介面，確認兩筆 POST 分別回傳 200、409，且成功方可取消、失敗方顯示額滿。原成功者學生二取消後，學生一刷新並成功報名。資料庫最終為使用者 4 的 Cancelled 紀錄（有取消時間），以及使用者 1 的 Confirmed 紀錄。瀏覽器展示驗證跨前端的可見行為，寫鎖重疊由專項測試證明。

亦可用「組織申請」頁面觀察組織流程。T1 由一般使用者送出「申請成立組織」，平台管理員在「成立申請」核准，原申請者重新開啟組織頁應取得該組織的負責人操作。T3/T4 可先讓學生二加入「台大管院學生會」並由既有組織管理者核准為負責人。T3 由學生一申請升任，兩位負責人各保留同一待審列並送出不同決定。T4 請在核准學生一升任之前或另一份全新展示資料中執行，確認只有兩名有效負責人，再分別按「退出組織」並確認。故障注入、固定交易順序與資料庫欄位核對由自動測試完成。

## 範圍與限制

本階段維持既有後端、前端和 schema。寫入鎖是 SQLite 資料庫層級，這些測試沒有量測高負載吞吐量或 10 秒逾時行為。專項測試固定由哪筆交易先取得鎖以重現受測結果。正式資料庫與部署未作驗證。

P6 可沿用 schema v7 與既有 SQLite／DBM 資料模型，將資料生成與基準資料隔離。P5 使用的單席活動與故障觸發器僅用於測試。
