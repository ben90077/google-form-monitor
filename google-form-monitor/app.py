from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse
from zoneinfo import ZoneInfo

import pandas as pd
import plotly.express as px
import streamlit as st


st.set_page_config(page_title="表單數據監測", page_icon="📊", layout="wide")

st.markdown("""
<style>
  .stApp { background: #f5f7fb; }
  [data-testid="stHeader"] { background: rgba(245,247,251,.92); }
  .block-container { max-width: 1500px; padding-top: 2.1rem; padding-bottom: 3rem; }
  .fb-brand { display:flex; align-items:center; gap:.85rem; margin:0 0 .2rem; }
  .fb-mark { display:grid; place-items:center; width:48px; height:48px; border-radius:15px;
    color:#fff; background:linear-gradient(145deg,#2563eb,#38bdf8); font-size:25px; }
  .fb-name { font-size:1.05rem; font-weight:800; color:#172554; letter-spacing:.02em; }
  .fb-kicker { color:#718096; font-size:.72rem; font-weight:700; letter-spacing:.16em; }
  .fb-status { display:inline-flex; align-items:center; gap:.4rem; border-radius:99px;
    padding:.35rem .75rem; background:#e8f7ef; color:#15803d; font-size:.82rem; font-weight:700; }
  .fb-dot { width:8px; height:8px; border-radius:50%; background:#22c55e; }
  [data-testid="stMetric"] { background:#fff; border:1px solid #e7ebf3; border-radius:18px;
    padding:1.1rem 1.25rem; box-shadow:0 4px 16px rgba(26,49,90,.045); min-height:120px; }
  [data-testid="stMetricLabel"] { color:#68758a; font-weight:600; }
  [data-testid="stMetricValue"] { color:#172554; font-weight:800; }
  [data-testid="stVerticalBlockBorderWrapper"] { background:#fff; border:1px solid #e7ebf3;
    border-radius:18px; padding:1rem 1.15rem; box-shadow:0 4px 16px rgba(26,49,90,.04); }
  h2, h3 { color:#172554; }
  .fb-muted { color:#7b8799; font-size:.9rem; }
  .fb-list { display:flex; flex-direction:column; gap:.55rem; }
  .fb-row { display:flex; align-items:center; justify-content:space-between; gap:1rem;
    padding:.75rem .85rem; background:#f8faff; border-radius:12px; color:#25334d; }
  .fb-count { color:#2563eb; font-weight:800; white-space:nowrap; }
  @media (max-width: 700px) { .block-container { padding:1rem .8rem 2rem; } }
</style>
""", unsafe_allow_html=True)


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


st.markdown("""
<div class="fb-brand"><div class="fb-mark">▥</div><div>
  <div class="fb-name">FormBoard</div><div class="fb-kicker">GOOGLE FORMS ANALYTICS</div>
</div></div>
""", unsafe_allow_html=True)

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
            filter_options = st.multiselect("篩選答案（只影響分布圖）", answers, default=[], key="filter_options")
        else:
            filter_options = []

    filtered = source_filtered.copy()
    chart_frame = filtered
    if selected_question and filter_options:
        chart_frame = filtered[filtered[selected_question].astype(str).isin(filter_options)]

    dated = None
    if timestamp_col:
        timestamp_values = filtered[timestamp_col].astype("string").str.strip()
        timestamp_values = timestamp_values.str.replace("上午", "AM", regex=False).str.replace("下午", "PM", regex=False)
        timestamp_values = timestamp_values.str.replace(r"\s*(AM|PM)\s*", r" \1 ", regex=True).str.replace(r"\s+", " ", regex=True)
        parsed = pd.to_datetime(timestamp_values, format="mixed", errors="coerce")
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

    st.markdown(f'<div class="fb-status"><span class="fb-dot"></span>系統正常　<span class="fb-muted">更新時間 {datetime.now(ZoneInfo("Asia/Taipei")).strftime("%H:%M")}</span></div>', unsafe_allow_html=True)
    st.markdown("## 數據總覽")
    st.caption("已整合管理者指定的 Google 表單；資料約每 30 秒自動更新。")
    cols = st.columns(4)
    cols[0].metric("表單總數", f"{len(selected_sources):,}", "管理中的表單")
    cols[1].metric("累積回覆", f"{len(filtered):,}", "所有表單合計")
    cols[2].metric("今日新增", f"{today_count:,}", "今日回覆數")
    cols[3].metric("最後回覆時間", latest, "最近收到的回覆")

    st.markdown("### 回覆成長趨勢　<span class='fb-muted'>最近七天・每日回覆數</span>", unsafe_allow_html=True)
    trend_col, ranking_col = st.columns([1.55, 1])
    with trend_col, st.container(border=True):
        if dated is not None and not dated.empty:
            today = pd.Timestamp.now(tz="Asia/Taipei").tz_localize(None).normalize()
            days = pd.date_range(end=today, periods=7, freq="D")
            trend = (dated.set_index("__回覆時間").resample("D").size()
                     .reindex(days, fill_value=0).rename("回覆數").rename_axis("日期").reset_index())
            fig = px.area(trend, x="日期", y="回覆數", markers=True)
            fig.update_traces(line_color="#3478e5", fillcolor="rgba(52,120,229,.16)",
                              marker=dict(color="#3478e5", size=7))
            fig.update_layout(margin=dict(l=8, r=8, t=12, b=4), xaxis_title=None, yaxis_title="回覆數",
                              paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                              font=dict(color="#64748b"), yaxis=dict(gridcolor="#edf1f7", rangemode="tozero"))
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.caption("目前沒有可辨識的時間資料，請確認回覆時間欄位。")

    with ranking_col, st.container(border=True):
        st.markdown("#### 表單排行榜")
        st.caption("依累積回覆數排序")
        ranking = (filtered.groupby("表單來源").size().sort_values(ascending=False).head(6))
        st.markdown('<div class="fb-list">', unsafe_allow_html=True)
        for position, (name, count) in enumerate(ranking.items(), start=1):
            st.markdown(f'<div class="fb-row"><span>{position}.　{name}</span><span class="fb-count">{count:,} 筆</span></div>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)

    st.markdown("### 表單詳細分析")
    detail_col, updates_col = st.columns([1.4, 1])
    with detail_col, st.container(border=True):
        if selected_sources:
            selected_detail = st.selectbox("選擇表單", selected_sources, key="detail_source")
            detail = filtered[filtered["表單來源"] == selected_detail]
            detail_today = 0
            if dated is not None:
                detail_dated = dated[dated["表單來源"] == selected_detail]
                detail_today = int((detail_dated["__回覆時間"].dt.date == datetime.now(ZoneInfo("Asia/Taipei")).date()).sum())
            m1, m2 = st.columns(2)
            m1.metric("總回覆數", f"{len(detail):,}")
            m2.metric("今日回覆", f"{detail_today:,}")
            st.markdown("#### 答案分布")
            if selected_question and selected_question in detail.columns:
                distribution = chart_frame.loc[chart_frame["表單來源"] == selected_detail, selected_question]
                distribution = distribution.fillna("（未填答）").astype(str).value_counts().head(12)
                if not distribution.empty:
                    dist_df = distribution.rename_axis("答案").reset_index(name="筆數")
                    fig = px.bar(dist_df, x="筆數", y="答案", orientation="h", text="筆數")
                    fig.update_traces(marker_color="#3478e5", textposition="outside")
                    fig.update_layout(margin=dict(l=4, r=24, t=8, b=4), yaxis={"categoryorder": "total ascending"},
                                      xaxis_title="選擇人數", yaxis_title=None, paper_bgcolor="rgba(0,0,0,0)",
                                      plot_bgcolor="rgba(0,0,0,0)", font=dict(color="#64748b"),
                                      xaxis=dict(gridcolor="#edf1f7", rangemode="tozero"))
                    st.plotly_chart(fig, use_container_width=True)
                else:
                    st.caption("這份表單目前沒有可顯示的答案。")
            else:
                st.caption("請在左側選擇可分析的題目。")
        else:
            st.caption("請至少選擇一份表單。")

    with updates_col, st.container(border=True):
        st.markdown("#### 最近更新的表單")
        st.caption("依最近收到回覆的時間排序")
        if dated is not None and not dated.empty:
            recent = (dated.groupby("表單來源")["__回覆時間"].max().sort_values(ascending=False))
            for name, reply_time in recent.items():
                st.markdown(f'<div class="fb-row"><span>{name}</span><span class="fb-count">{reply_time.strftime("%m/%d %H:%M")}</span></div>', unsafe_allow_html=True)
        else:
            for name in selected_sources:
                st.markdown(f'<div class="fb-row"><span>{name}</span><span class="fb-muted">已載入</span></div>', unsafe_allow_html=True)

    st.caption("僅顯示彙總指標與圖表，不顯示逐筆回覆或提供下載。資料每 30 秒自動檢查。")


render_dashboard(sheet_sources)
