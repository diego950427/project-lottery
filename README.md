# 專題抽籤 · 午夜沙龍

課程分組抽牌網頁的 Streamlit Community Cloud 包裝。首頁、洗牌、選牌、翻牌、牌組紀錄、主題與音效均由 `index.html` 執行；Python 只負責把完整網頁嵌入全視窗 iframe。

## 部署檔案

將本資料夾內容作為 GitHub repository 根目錄：

- `streamlit_app.py`：Streamlit 入口。
- `index.html`：最終建置的單一 HTML，包含圖片、程式及課程名單。
- `requirements.txt`：固定 `streamlit==1.68.0`。
- `.streamlit/config.toml`：宿主配色與工具列設定。

`index.html` 由主專案最終建置後複製進來，不由包裝程式動態產生。每次更新網頁，只要替換這個檔案並推送 repository。

從主專案根目錄準備網頁：

```powershell
node build.cjs --preview
Copy-Item -LiteralPath .\index.html -Destination .\streamlit-site\index.html
```

## Streamlit Community Cloud

1. 在 [diego950427 的 Streamlit 工作區](https://share.streamlit.io/user/diego950427) 建立 app。
2. 選擇存放本資料夾內容的 GitHub repository，以及要部署的 branch。
3. Main file path 填 `streamlit_app.py`。
4. Advanced settings 選 **Python 3.12**。不需要 Secrets。
5. 部署後使用產生的 `https://…streamlit.app` 網址開啟。

Streamlit 1.68.0 要求 Python 3.11 以上。若把本資料夾保留為 repository 的子資料夾，必須同步調整入口路徑與 Community Cloud 的設定檔位置；建議直接以本資料夾作為 repository 根目錄。

## 嵌入方式與行為

使用目前公開 API `st.iframe(Path("index.html"))`。`st.components.v1.html` 與 `st.components.v1.iframe` 自 1.56.0 起已棄用，因此沒有使用舊 API。整份 HTML 與 JavaScript 不會透過 `st.html` 注入宿主 DOM；`st.html` 只放宿主版面 CSS。

iframe 採固定視窗尺寸，以 `100dvh` 配合手機瀏覽器工具列變化，並保留 `100vh` fallback。沒有增加產品導覽、Python 按鈕或額外操作步驟。

抽牌與偏好使用瀏覽器 `localStorage`。同一瀏覽器、同一正式 app 網址重新整理後可恢復；不同裝置、瀏覽器或 app 網域不會共用進度。這是每個瀏覽器獨立的牌局，沒有多人同步後端。無痕模式、封鎖儲存或清除網站資料會影響保存；原網頁已處理無法儲存時的情況。

原網頁的 CSV 匯出仍在瀏覽器用 Blob 下載；全螢幕仍由使用者點擊頁面按鈕觸發。Streamlit 官方 iframe 預設政策包含 JavaScript、same-origin、下載與 fullscreen 權限，故保留原功能、不額外改寫宿主權限。最終仍須在部署網址驗證：瀏覽器或上層嵌入頁的政策可限制下載及全螢幕；iOS／內建瀏覽器的全螢幕行為也可能不同。若再把正式網址嵌入其他網站，外層 iframe 也必須允許對應功能。

音效遵循瀏覽器使用者手勢規則，首次互動後才啟用。Streamlit Cloud 服務暫停／喚醒可能造成首次載入等待，與本地 HTML 的離線啟動方式不同。

## 維護與驗證

本包裝不需要額外 JavaScript 套件、資料庫或金鑰。

```bash
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```

本次準備僅驗證 Python 語法與 TOML 解析，未在本機啟動 HTTP 服務。部署後檢查：首頁與手機高度、開始抽牌、部分翻牌後重新整理、CSV 匯出、音效、全螢幕進出，以及牌組明細。

全視窗樣式使用 Streamlit 的 DOM test-id 及 iframe `title` selector；已固定框架版本，升級 Streamlit 後應重查版面。單一 iframe 沒有 Python widget，因此抽牌操作不觸發 Python rerun。

## 官方參考

- [st.iframe API](https://docs.streamlit.io/develop/api-reference/text/st.iframe)
- [舊 components.v1.html 棄用說明](https://docs.streamlit.io/develop/api-reference/custom-components/st.components.v1.html)
- [Streamlit 1.68.0 發行套件與 Python 版本要求](https://pypi.org/project/streamlit/1.68.0/)
- [官方 iframe sandbox 與功能政策來源](https://github.com/streamlit/streamlit/blob/develop/frontend/lib/src/util/IFrameUtil.ts)
- [Community Cloud 部署步驟](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy)
- [config.toml 設定與位置](https://docs.streamlit.io/develop/api-reference/configuration/config.toml)
