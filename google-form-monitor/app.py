from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.express as px
import streamlit as st


st.set_page_config(page_title="表單數據監測", page_icon="📊", layout="wide")


def csv_export_url(sheet_url: str) -> str:
    """Accept a normal Sheets URL or a published-to-web URL and return CSV."""
    parsed = urlparse(sheet_url.strip())
    if "/spreadsheets/d/e/" in parsed.path:
        path = parsed.path.replace("/pubhtml", "/pub").rstrip("/")
        query = parse_qs(parsed.query)
        fragment_gid = re.search(r"(?:^|&)gid=(\d+)", parsed.fragment)
        gid = (query.get("gid") or [None])[0] or (fragment_gid.group(1) if fragment_gid else None)
        params = {"output": "csv", "single": "true"}
        if gid:
            params["gid"] = gid
        return urlunparse(parsed._replace(path=path, query=urlencode(params), fragment=""))

    if "/export" in parsed.path and parse_qs(parsed.query).get("format") == ["csv"]:
        return sheet_url.strip()

    match = re.search(r"/spreadsheets/d/([\w-]+)", sheet_url)
    if not match:
        raise ValueError("找不到試算表 ID，請貼上 Google 試算表網址。")
    sheet_id = match.group(1)
    gid_match = re.search(r"(?:[?#&])gid=(\d+)", sheet_url)
    gid = gid_match.group(1) if gid_match else "0"
    return f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}"


@st.cache_data(ttl=25, show_spinner=False)
def load_google_sheets(sources: tuple[tuple[str, str], ...]) -> pd.DataFrame:
    frames = []
    for source_name, url in sources:
        frame = clean_frame(pd.read_csv(url))
        frame["表單來源"] = source_name
        frames.append(frame)
    return pd.concat(frames, ignore_index=True, sort=False)


def clean_frame(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.copy()
    frame.columns = [str(c).strip() or f"欄位{i + 1}" for i, c in enumerate(frame.columns)]
    frame = frame.dropna(how="all")
    return frame


st.title("📊 Google 表單數據監測")
st.caption("固定顯示管理者指定的表單彙總結果；每 30 秒自動更新。")

try:
    configured_sheets = dict(st.secrets["GOOGLE_SHEETS"])
except Exception:
    configured_sheets = {}

if not configured_sheets:
    st.warning("尚未設定資料來源。請由管理者在 Streamlit Cloud 的 App settings → Secrets 設定 GOOGLE_SHEETS。")
    st.code('[GOOGLE_SHEETS]\n"表單名稱一" = "https://docs.google.com/spreadsheets/d/e/已發布ID/pub?output=csv&gid=0"\n"表單名稱二" = "https://docs.google.com/spreadsheets/d/e/另一個已發布ID/pub?output=csv&gid=0"', language="toml")
    st.stop()

try:
    sheet_sources = tuple((str(name), csv_export_url(str(url).strip())) for name, url in configured_sheets.items())
except Exception as exc:
    st.error(f"管理者設定的試算表網址無效：{exc}")
    st.stop()

with st.sidebar:
    st.header("資料來源")
    st.caption(f"管理者固定設定 {len(sheet_sources)} 份試算表；訪客無法更換或上傳資料。")
    if st.button("重新整理資料", use_container_width=True):
        load_google_sheets.clear()


@st.fragment(run_every="30s")
def render_dashboard(sources: tuple[tuple[str, str], ...]):
    try:
        frame = load_google_sheets(sources)
    except Exception as exc:
        st.error(f"讀取失敗：{exc}")
        return

    frame = clean_frame(frame)
    if frame.empty:
        st.warning("資料來源目前沒有回覆資料。")
        return

    all_columns = [c for c in frame.columns if c != "表單來源"]
    timestamp_candidates = [c for c in all_columns if any(k in c.lower() for k in ("時間", "timestamp", "date"))]
    default_timestamp = timestamp_candidates[0] if timestamp_candidates else all_columns[0]

    with st.sidebar:
        st.divider()
        selected_sources = st.multiselect("納入表單", frame["表單來源"].unique().tolist(),
                                          default=frame["表單來源"].unique().tolist(), key="selected_sources")
        source_filtered = frame[frame["表單來源"].isin(selected_sources)]
        timestamp_col = st.selectbox("回覆時間欄位", ["不使用"] + all_columns,
                                     index=(all_columns.index(default_timestamp) + 1), key="timestamp_col")
        if timestamp_col == "不使用":
            timestamp_col = None
        question_cols = [c for c in all_columns if c != timestamp_col]
        selected_question = st.selectbox("分析題目", question_cols, key="selected_question") if question_cols else None
        if selected_question:
            answers = source_filtered[selected_question].dropna().astype(str).unique().tolist()
            filter_options = st.multiselect("篩選答案", answers, default=[], key="filter_options")
        else:
            filter_options = []

    filtered = source_filtered.copy()
    if selected_question and filter_options:
        filtered = filtered[filtered[selected_question].astype(str).isin(filter_options)]

    dated = None
    if timestamp_col:
        parsed = pd.to_datetime(filtered[timestamp_col], errors="coerce")
        valid = parsed.notna()
        if valid.any():
            dated = filtered.loc[valid].copy()
            dated["__回覆時間"] = parsed.loc[valid]

    today_count = 0
    if dated is not None:
        today_count = int((dated["__回覆時間"].dt.date == datetime.now(ZoneInfo("Asia/Taipei")).date()).sum())
        latest = dated["__回覆時間"].max().strftime("%Y-%m-%d %H:%M")
    else:
        latest = "—"

    cols = st.columns(4)
    cols[0].metric("回覆總數", f"{len(filtered):,}")
    cols[1].metric("今日回覆", f"{today_count:,}")
    cols[2].metric("納入表單數", f"{len(selected_sources):,}")
    cols[3].metric("最後回覆時間", latest)

    left, right = st.columns([1.4, 1])
    with left:
        st.subheader("回覆趨勢")
        if dated is not None and not dated.empty:
            trend = dated.set_index("__回覆時間").resample("D").size().rename("回覆數").reset_index()
            trend.columns = ["日期", "回覆數"]
            fig = px.area(trend, x="日期", y="回覆數", markers=True)
            fig.update_layout(margin=dict(l=0, r=0, t=10, b=0), xaxis_title=None, yaxis_title="回覆數")
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.caption("選擇有效的時間欄位即可查看每日回覆趨勢。")

    with right:
        st.subheader("答案分布")
        if selected_question:
            distribution = filtered[selected_question].fillna("（未填答）").astype(str).value_counts().head(15)
            if not distribution.empty:
                dist_df = distribution.rename_axis("答案").reset_index(name="筆數")
                fig = px.bar(dist_df, x="筆數", y="答案", orientation="h", text="筆數")
                fig.update_layout(margin=dict(l=0, r=0, t=10, b=0), yaxis={"categoryorder": "total ascending"})
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.caption("目前沒有可顯示的答案。")
        else:
            st.caption("沒有可分析的題目欄位。")

    st.caption("僅顯示彙總指標與圖表，不顯示逐筆回覆或提供下載。資料每 30 秒自動檢查。")


render_dashboard(sheet_sources)
