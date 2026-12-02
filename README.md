# 專題抽籤 · 午夜沙龍

[開啟線上版](https://diego-project-lottery.streamlit.app/)

以收藏卡片抽出課程報告組別，包含原始 32 組、42 位組員。

- 每輪抽 1–5 張，抽過的組別不重複。
- 洗牌使用實際剩餘的全部牌張，抽走後立即更新牌數。
- 組別卡冊支援翻卡、搜尋、剩餘／已抽出／缺席篩選。
- 在「已抽出」開啟卡片，即可標記或取消缺席。
- 雙人組完整顯示兩位姓名。
- 音效預設開啟，第一次互動後播放；可手動靜音。
- 固定赤絨場景與視角，提供簡化動態選項。
- 自動保存進度，支援 CSV 紀錄匯出。

進度保存在各瀏覽器的 localStorage；線上版與本機 HTML 的進度分開，不同裝置也不會共用牌局。

## 執行

```bash
python -m pip install -r requirements.txt
python -m streamlit run streamlit_app.py
```

Streamlit Community Cloud 使用 `main` 分支、入口 `streamlit_app.py`、Python 3.12。無需 Secrets。

`index.html` 是包含圖片、樣式與 JavaScript 的單一檔案。`streamlit_app.py` 透過 `st.iframe` 保留原網頁操作，`.streamlit/config.toml` 設定宿主外觀。更新 `index.html` 並提交後，Streamlit 會自動重新部署。
