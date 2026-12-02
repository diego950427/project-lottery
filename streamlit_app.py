"""Serve the self-contained card salon in an isolated, viewport-sized iframe."""

from pathlib import Path

import streamlit as st


st.set_page_config(
    page_title="專題抽籤 · 午夜沙龍",
    page_icon="🃏",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Only presentation CSS enters the host document. All game markup, JavaScript,
# dialogs, sound and browser storage stay inside the st.iframe document.
# The fixed viewport avoids content-height feedback from the game's 100dvh root.
st.html(
    """
    <style>
      html, body, #root, [data-testid="stAppViewContainer"] {
        width: 100%; height: 100%; margin: 0; overflow: hidden;
        background: #090605;
      }
      [data-testid="stHeader"], [data-testid="stToolbar"],
      [data-testid="stDecoration"], #MainMenu, footer {
        display: none !important;
      }
      [data-testid="stMain"] { overflow: hidden; }
      [data-testid="stMainBlockContainer"] {
        padding: 0 !important; max-width: none !important;
      }
      iframe[title="專題抽籤：課程分組抽牌與牌組紀錄"] {
        position: fixed !important;
        inset: 0 !important;
        width: 100vw !important;
        max-width: none !important;
        height: 100vh !important;
        height: 100dvh !important;
        border: 0 !important;
        display: block;
        background: #090605;
        z-index: 1;
      }
    </style>
    """
)

page = Path(__file__).resolve().with_name("index.html")
if not page.is_file():
    st.error("網頁檔案尚未就緒。")
    st.stop()

# Pass a Path, not a URL or a data: URL. Streamlit embeds this trusted local HTML
# as srcdoc, retaining JavaScript and same-origin browser storage behavior.
# A numeric fallback height avoids automatic document-height measurement; CSS
# above sets the actual frame height to the browser's dynamic viewport.
st.iframe(
    page,
    width="stretch",
    height=900,
    tab_index=0,
    alt="專題抽籤：課程分組抽牌與牌組紀錄",
)
