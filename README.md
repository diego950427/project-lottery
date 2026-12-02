# 專題抽籤 · 午夜沙龍

[開啟線上版](https://diego-project-lottery.streamlit.app/)

32 組、42 位組員的共用抽籤牌桌。主持人登入後操作，訪客可查看同一份進度與組別卡冊。每輪抽 1–5 張、牌數即時更新、雙人組完整列出姓名，抽到後可標記或取消缺席；固定目前配色，音效預設開啟。

## 資料庫狀態

已連上 Firebase 專案 `project-lottery-fb63f` 的 `(default)` Firestore 資料庫（Standard、`asia-east1`），正式讀寫已驗證；控制台確認目前使用 Spark 免費方案。

- 目前牌局存於單一文件 `lottery_private/shared_state`，以交易、版本檢查與操作去重保護抽籤進度。
- 同一服務程序的連線共用 5 秒讀取快取；主持人成功操作立即更新快取，觀眾每 2 秒輪詢。外部程序的修改需待快取重新讀取。
- 重開牌局會清除舊進度、缺席標記與舊操作紀錄，不建立封存；保留名單與設定。
- Firestore 不接受舊版瀏覽器 `localStorage` 進度匯入；瀏覽器只保存個人偏好。
- 預設 Firestore 連線失敗時停止操作，不會自動切換其他資料庫或建立替代進度。

## 部署設定

Streamlit Community Cloud 使用 `main` 分支、`streamlit_app.py` 入口與 Python 3.12。建立此專案專用服務帳號，僅授予 `roles/datastore.user`，將其憑證與主持人密碼填入 Streamlit 私人 **Secrets**。

以下為佔位範例，不包含可用密鑰。頂層設定請放在服務帳號區塊之前：

```toml
LOTTERY_BACKEND = "firestore"
LOTTERY_HOST_PASSWORD = "自行設定至少4字元的私人主持人密碼"

[FIREBASE_SERVICE_ACCOUNT]
type = "service_account"
project_id = "project-lottery-fb63f"
client_email = "專用服務帳號名稱@project-lottery-fb63f.iam.gserviceaccount.com"
private_key_id = "服務帳號金鑰識別碼"
private_key = """-----BEGIN PRIVATE KEY-----
替換為完整的私人金鑰內容
-----END PRIVATE KEY-----
"""
client_id = "服務帳號識別碼"
token_uri = "https://oauth2.googleapis.com/token"
```

主持人密碼支援 4–256 字元，也可用 `LOTTERY_HOST_PASSWORD_HASH` 提供本專案產生的 PBKDF2 雜湊。密碼只在後端驗證，登入有效 8 小時；重建連線後需重新登入。服務帳號私鑰、真實密碼與 `.streamlit/secrets.toml` 不可放進公開 GitHub 或前端。

PostgreSQL 仍可明確選用：設定 `LOTTERY_BACKEND = "postgresql"` 並提供私人 `LOTTERY_DATABASE_URL`，或 `LOTTERY_DATABASE_HOST`、`LOTTERY_DATABASE_PORT`、`LOTTERY_DATABASE_NAME`、`LOTTERY_DATABASE_USER`、`LOTTERY_DATABASE_PASSWORD`。這不是自動備援，也不會自動遷移進度。

## 執行與驗證

```text
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```

原始碼端 41 項 Python 測試及前端 Bridge／UI 檢查已通過。正式環境已驗證主持人遮蔽登入、訪客唯讀，以及抽 3 張時剩餘數依序由 32 減至 29。第 4、28、29 組結果在兩個獨立瀏覽器頁面一致，第 28 組兩位組員完整列出；標記該組缺席後，兩端缺席數均為 1。Firestore 控制台也確認共用文件已寫入，驗證當下為 `revision = 8`。

`component/index.html` 是共用版前端；根目錄 `index.html` 是保留的本機離線版，不承載新的共用進度。

正式站已完成實際 Streamlit 重啟驗證：三組揭曉結果與一組缺席標記保持不變。隨後透過『清除並重開』清理測試進度，並從 Firestore 欄位及重新整理後的獨立觀眾頁面確認：剩餘 32 組、已抽出 0 組、缺席 0 組、輪次 0、名單 42 人；驗證結束時 revision 為 9。Firestore 用戶端規則維持禁止直接讀寫，由專用伺服器帳戶連線。
