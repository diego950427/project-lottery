# 專題抽籤 · 午夜沙龍

[開啟線上版](https://diego-project-lottery.streamlit.app/)

32 組、42 位組員的共用抽籤牌桌。主持人在右上角登入後操作，訪客可查看同一份進度與組別卡冊。

- 每輪抽 1–5 張，使用實際剩餘牌張洗牌，抽走後即時更新張數。
- 雙人組完整列出兩位姓名；已抽出卡片可標記或取消缺席。
- 固定赤絨場景與視角，音效預設開啟，保留簡化動態與 CSV 匯出。
- PostgreSQL 保存共用進度，網站休眠、重新部署及換裝置後從資料庫載入。
- 每兩秒同步牌局；觀眾同步結果，主持人播放完整洗牌動畫。
- 主持人登入有效八小時；重新整理建立新連線時需重新登入。
- 重開牌局會直接清除舊抽籤進度、缺席紀錄及舊場次封存；名單與設定保留。

首次使用共用版會建立空牌局。若同一瀏覽器保留舊版進度，主持人可在雲端牌局尚未開始時確認匯入；匯入會保留抽牌順序、未完成輪次及缺席紀錄，不刪除瀏覽器舊存檔。共用牌局已有任何操作後即禁止覆蓋匯入。

## 執行

```text
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```

Streamlit Community Cloud：main 分支、入口 streamlit_app.py、Python 3.12。

在 Streamlit 的私有 Secrets 設定資料庫與主持人密碼：

```toml
LOTTERY_DATABASE_HOST = "Supabase Session pooler 主機"
LOTTERY_DATABASE_PORT = 5432
LOTTERY_DATABASE_NAME = "postgres"
LOTTERY_DATABASE_USER = "postgres.專案識別碼"
LOTTERY_DATABASE_PASSWORD = "資料庫密碼"
LOTTERY_HOST_PASSWORD = "至少4字元的主持人密碼"
```

請使用實際設定值。程式會自動處理連線密碼的 URL 編碼，使用 TLS，並在後端檢查主持人密碼。也支援 LOTTERY_DATABASE_URL 與 PBKDF2 格式的 LOTTERY_HOST_PASSWORD_HASH，分別優先於上述欄位。

真實密碼與 secrets.toml 不可提交到 GitHub。資料透過後端直接連接 PostgreSQL，不需開啟 Supabase Data API。資料表位於專用 lottery_private schema，更新採交易、版本檢查與重送去重；未揭曉牌面及牌序不傳送到瀏覽器。

component/index.html 是共用版完整前端；根目錄 index.html 是保留的舊離線版，不供新版網站載入。