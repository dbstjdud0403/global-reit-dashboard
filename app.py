from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
PARSED_DIR = DATA_DIR / "parsed"

import pandas as pd
import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots

# --------------------------------------------------
# Page config
# --------------------------------------------------
st.set_page_config(page_title="Global REIT Dashboard", layout="wide")

st.title("Global REIT Dashboard")
st.caption("Dashboard for global REIT overview, macro comparison, and sector performance")

# --------------------------------------------------
# Paths
# --------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
PARSED_DIR = DATA_DIR / "parsed"

# --------------------------------------------------
# Helpers
# --------------------------------------------------
def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip().lower() for c in df.columns]
    return df


def find_first_existing_file(candidates):
    for path in candidates:
        if path.exists():
            return path
    return None


def to_numeric_safe(df: pd.DataFrame, cols):
    df = df.copy()
    for col in cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def to_base_100(series: pd.Series) -> pd.Series:
    s = pd.to_numeric(series, errors="coerce")
    valid = s.dropna()
    if valid.empty:
        return s
    base = valid.iloc[0]
    if pd.isna(base) or base == 0:
        return s
    return s / base * 100


def format_metric_value(value, unit=None):
    if pd.isna(value) or str(value).strip().lower() in ["none", "nan", ""]:
        return "-"
    if unit and str(unit).strip().lower() not in ["none", "nan", ""]:
        if str(unit).strip() == "%":
            return f"{value}%"
        return f"{value} {unit}"
    return str(value)


def get_overview_metric_map(overview_df: pd.DataFrame):
    metric_map = {}
    if {"metric", "value"}.issubset(set(overview_df.columns)):
        for _, row in overview_df.iterrows():
            metric_name = str(row.get("metric", "")).strip().lower()
            metric_map[metric_name] = {
                "value": row.get("value"),
                "unit": row.get("unit")
            }
    return metric_map


def pick_date_column(df: pd.DataFrame):
    for c in ["date", "datetime", "month"]:
        if c in df.columns:
            return c
    return None


def guess_ust10y_col(columns):
    preferred_keywords = [
        "ust_10y", "ust10y", "us10y", "us_10y", "10y_treasury",
        "10y treasury", "treasury_10y", "treasury10y", "us treasury 10y",
        "u.s. treasury 10y", "ust 10y", "ust 10yr", "10yr treasury",
        "10-year treasury", "10 year treasury", "usgg10yr", "dgs10"
    ]
    cols_lower = {c.lower(): c for c in columns}

    for key in preferred_keywords:
        for c_lower, orig in cols_lower.items():
            if key in c_lower:
                return orig

    # fallback: treasury + 10
    for c in columns:
        cl = c.lower()
        if ("treasury" in cl or "ust" in cl or "govt" in cl or "government" in cl) and "10" in cl:
            return c

    return None


def guess_index_columns(columns, exclude=None, max_n=3):
    exclude = set(exclude or [])
    candidates = []

    preferred_keywords = [
        "global reit", "reit", "reits",
        "global equity", "equity", "stocks",
        "msci world", "msci_world", "msci",
        "sp500", "s&p", "s&p 500",
        "acwi", "ftse", "nikkei", "kospi"
    ]

    for c in columns:
        if c in exclude:
            continue
        cl = c.lower()

        # treasury/yield/rate류는 제외
        if any(x in cl for x in ["ust", "treasury", "yield", "rate", "cpi", "inflation", "spread", "policy"]):
            continue

        score = 0
        for kw in preferred_keywords:
            if kw in cl:
                score += 1

        if score > 0:
            candidates.append((score, c))

    candidates = [c for _, c in sorted(candidates, key=lambda x: (-x[0], x[1]))]

    # 중복 제거
    unique = []
    for c in candidates:
        if c not in unique:
            unique.append(c)

    if len(unique) >= max_n:
        return unique[:max_n]

    # fallback: 숫자형 후보 중 앞에서 채우기
    for c in columns:
        if c in exclude or c in unique:
            continue
        cl = c.lower()
        if any(x in cl for x in ["ust", "treasury", "yield", "rate", "cpi", "inflation", "spread", "policy"]):
            continue
        unique.append(c)
        if len(unique) >= max_n:
            break

    return unique[:max_n]


def filter_by_period(df: pd.DataFrame, date_col: str, period_label: str):
    if period_label == "All":
        return df.copy()

    latest_date = df[date_col].max()
    if pd.isna(latest_date):
        return df.copy()

    mapping = {
        "1Y": pd.DateOffset(years=1),
        "3Y": pd.DateOffset(years=3),
        "5Y": pd.DateOffset(years=5),
        "10Y": pd.DateOffset(years=10),
    }

    offset = mapping.get(period_label)
    if offset is None:
        return df.copy()

    start_date = latest_date - offset
    filtered = df[df[date_col] >= start_date].copy()
    return filtered


# --------------------------------------------------
# Loaders
# --------------------------------------------------
@st.cache_data
def load_overview_data():
    candidates = [
        PARSED_DIR / "overview_latest.csv",
        DATA_DIR / "overview_latest.csv",
    ]
    file_path = find_first_existing_file(candidates)
    if file_path is None:
        raise FileNotFoundError(f"overview_latest.csv 파일이 없습니다. 경로 후보: {[str(p) for p in candidates]}")
    df = pd.read_csv(file_path)
    df = normalize_columns(df)
    return df, file_path


@st.cache_data
def load_country_weight_data():
    candidates = [
        PARSED_DIR / "country_weight_latest.csv",
        DATA_DIR / "country_weight_latest.csv",
    ]
    file_path = find_first_existing_file(candidates)
    if file_path is None:
        raise FileNotFoundError(f"country_weight_latest.csv 파일이 없습니다. 경로 후보: {[str(p) for p in candidates]}")
    df = pd.read_csv(file_path)
    df = normalize_columns(df)
    return df, file_path


@st.cache_data
def load_macro_data():
    candidates = [
        DATA_DIR / "timeseries_macro.csv",
        DATA_DIR / "macro_timeseries.csv",
        DATA_DIR / "macro.csv",
    ]
    file_path = find_first_existing_file(candidates)
    if file_path is None:
        raise FileNotFoundError(f"매크로 시계열 파일이 없습니다. 경로 후보: {[str(p) for p in candidates]}")
    df = pd.read_csv(file_path)
    df = normalize_columns(df)
    return df, file_path


@st.cache_data
def load_sector_data():
    file_path = DATA_DIR / "sector_returns.csv"
    if not file_path.exists():
        raise FileNotFoundError(f"파일이 없습니다: {file_path}")
    df = pd.read_csv(file_path)
    df = normalize_columns(df)
    return df, file_path


# --------------------------------------------------
# Custom style
# --------------------------------------------------
st.markdown(
    """
    <style>
    .metric-card {
        background-color: #111827;
        border: 1px solid rgba(255,255,255,0.08);
        border-radius: 16px;
        padding: 18px 18px 14px 18px;
        margin-bottom: 12px;
        min-height: 110px;
    }
    .metric-label {
        color: #9CA3AF;
        font-size: 0.9rem;
        margin-bottom: 8px;
    }
    .metric-value {
        color: white;
        font-size: 1.6rem;
        font-weight: 700;
        line-height: 1.2;
        word-break: break-word;
    }
    .section-subtitle {
        font-size: 1.05rem;
        font-weight: 600;
        margin-bottom: 0.6rem;
    }
    </style>
    """,
    unsafe_allow_html=True
)

# --------------------------------------------------
# Section: Overview
# --------------------------------------------------
def render_overview():
    st.header("Overview")

    left, right = st.columns([1.1, 1])

    with left:
        try:
            overview_df, _ = load_overview_data()

            if overview_df.empty:
                st.info("overview 데이터가 비어 있습니다.")
            else:
                metric_map = get_overview_metric_map(overview_df)

                as_of_date = format_metric_value(
                    metric_map.get("as of date", {}).get("value"),
                    metric_map.get("as of date", {}).get("unit")
                )
                ytd_return = format_metric_value(
                    metric_map.get("ytd return", {}).get("value"),
                    metric_map.get("ytd return", {}).get("unit")
                )
                dividend_yield = format_metric_value(
                    metric_map.get("dividend yield", {}).get("value"),
                    metric_map.get("dividend yield", {}).get("unit")
                )
                number_of_constituents = format_metric_value(
                    metric_map.get("number of constituents", {}).get("value"),
                    metric_map.get("number of constituents", {}).get("unit")
                )
                net_market_cap = format_metric_value(
                    metric_map.get("net market cap", {}).get("value"),
                    metric_map.get("net market cap", {}).get("unit")
                )

                st.markdown('<div class="section-subtitle">Key Metrics</div>', unsafe_allow_html=True)

                c1, c2 = st.columns(2)
                c3, c4 = st.columns(2)
                c5, _ = st.columns(2)

                with c1:
                    st.markdown(
                        f"""
                        <div class="metric-card">
                            <div class="metric-label">As of Date</div>
                            <div class="metric-value">{as_of_date}</div>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )

                with c2:
                    st.markdown(
                        f"""
                        <div class="metric-card">
                            <div class="metric-label">YTD Return</div>
                            <div class="metric-value">{ytd_return}</div>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )

                with c3:
                    st.markdown(
                        f"""
                        <div class="metric-card">
                            <div class="metric-label">Dividend Yield</div>
                            <div class="metric-value">{dividend_yield}</div>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )

                with c4:
                    st.markdown(
                        f"""
                        <div class="metric-card">
                            <div class="metric-label">Number of Constituents</div>
                            <div class="metric-value">{number_of_constituents}</div>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )

                with c5:
                    st.markdown(
                        f"""
                        <div class="metric-card">
                            <div class="metric-label">Net Market Cap</div>
                            <div class="metric-value">{net_market_cap}</div>
                        </div>
                        """,
                        unsafe_allow_html=True
                    )

        except Exception as e:
            st.warning("overview_latest.csv를 불러오지 못했습니다.")
            st.code(str(e))

    with right:
        try:
            country_df, _ = load_country_weight_data()

            if country_df.empty:
                st.info("country weight 데이터가 비어 있습니다.")
            else:
                country_col = next((c for c in country_df.columns if c in ["country", "nation", "region"]), None)
                weight_col = next((c for c in country_df.columns if c in ["weight", "weight_pct", "portfolio_weight", "allocation"]), None)

                if country_col and weight_col:
                    plot_df = country_df.copy()
                    plot_df[weight_col] = pd.to_numeric(plot_df[weight_col], errors="coerce")
                    plot_df = plot_df.dropna(subset=[weight_col]).sort_values(weight_col, ascending=False)

                    st.markdown('<div class="section-subtitle">Country Weight</div>', unsafe_allow_html=True)

                    fig = px.pie(
                        plot_df,
                        names=country_col,
                        values=weight_col,
                        hole=0.55,
                        color_discrete_sequence=px.colors.sequential.Blues_r
                    )
                    fig.update_traces(textposition="inside", textinfo="percent+label")
                    fig.update_layout(
                        height=500,
                        margin=dict(t=20, b=20, l=20, r=20),
                        showlegend=False
                    )
                    st.plotly_chart(fig, use_container_width=True)
                else:
                    st.info("country / weight 컬럼을 찾지 못했습니다.")
        except Exception as e:
            st.warning("country_weight_latest.csv를 불러오지 못했습니다.")
            st.code(str(e))


# --------------------------------------------------
# Section: Macro Comparison
# --------------------------------------------------
def render_macro():
    st.header("Macro Comparison")

    try:
        macro_df, _ = load_macro_data()
    except Exception as e:
        st.warning("매크로 데이터 파일을 불러오지 못했습니다.")
        st.code(str(e))
        return

    if macro_df.empty:
        st.info("매크로 데이터가 비어 있습니다.")
        return

    date_col = pick_date_column(macro_df)
    if date_col is None:
        st.warning("date / datetime / month 컬럼을 찾지 못했습니다.")
        st.dataframe(macro_df, use_container_width=True)
        return

    macro_df = macro_df.copy()
    macro_df[date_col] = pd.to_datetime(macro_df[date_col], errors="coerce")
    macro_df = macro_df.dropna(subset=[date_col]).sort_values(date_col)

    numeric_cols = []
    for c in macro_df.columns:
        if c == date_col:
            continue
        macro_df[c] = pd.to_numeric(macro_df[c], errors="coerce")
        if macro_df[c].notna().sum() > 0:
            numeric_cols.append(c)

    if not numeric_cols:
        st.info("차트로 그릴 숫자형 컬럼이 없습니다.")
        st.dataframe(macro_df, use_container_width=True)
        return

    ust_col = guess_ust10y_col(numeric_cols)
    index_default_cols = guess_index_columns(numeric_cols, exclude=[ust_col] if ust_col else [], max_n=3)

    control_left, control_mid, control_right = st.columns([2.4, 1, 1])

    with control_left:
        selected_index_cols = st.multiselect(
            "Select 3 index series",
            options=[c for c in numeric_cols if c != ust_col],
            default=index_default_cols[:3],
            max_selections=3
        )

    with control_mid:
        period = st.selectbox(
            "Period",
            options=["1Y", "3Y", "5Y", "10Y", "All"],
            index=1
        )

    with control_right:
        selected_ust_col = st.selectbox(
            "UST 10Y series",
            options=["(None)"] + numeric_cols,
            index=(["(None)"] + numeric_cols).index(ust_col) if ust_col in numeric_cols else 0
        )

    if not selected_index_cols:
        st.info("최소 1개 이상의 지수 시리즈를 선택해주세요.")
        return

    plot_cols = [date_col] + selected_index_cols
    use_ust = selected_ust_col != "(None)"
    if use_ust:
        plot_cols.append(selected_ust_col)

    plot_df = macro_df[plot_cols].copy()
    plot_df = filter_by_period(plot_df, date_col, period)

    if plot_df.empty:
        st.info("선택한 기간에 해당하는 데이터가 없습니다.")
        return

    # line series: base 100
    line_df = plot_df[[date_col] + selected_index_cols].copy()
    for col in selected_index_cols:
        line_df[col] = to_base_100(line_df[col])

    fig = make_subplots(specs=[[{"secondary_y": True}]])

    line_colors = ["#60A5FA", "#34D399", "#F59E0B"]
    for i, col in enumerate(selected_index_cols):
        fig.add_trace(
            go.Scatter(
                x=line_df[date_col],
                y=line_df[col],
                mode="lines",
                name=col,
                line=dict(width=2.7, color=line_colors[i % len(line_colors)])
            ),
            secondary_y=False
        )

    if use_ust:
        ust_plot = plot_df[[date_col, selected_ust_col]].dropna().copy()
        fig.add_trace(
            go.Bar(
                x=ust_plot[date_col],
                y=ust_plot[selected_ust_col],
                name=selected_ust_col,
                marker_color="rgba(156,163,175,0.45)",
                opacity=0.55
            ),
            secondary_y=True
        )

    fig.update_layout(
        title="Macro Comparison",
        height=580,
        hovermode="x unified",
        barmode="overlay",
        legend_title="Series",
        margin=dict(t=60, b=20, l=20, r=20)
    )

    fig.update_xaxes(title_text="Date")
    fig.update_yaxes(title_text="Index (Start = 100)", secondary_y=False)

    if use_ust:
        fig.update_yaxes(title_text="UST 10Y Yield (%)", secondary_y=True)
    else:
        fig.update_yaxes(title_text="", secondary_y=True, showgrid=False)

    fig.add_hline(y=100, line_dash="dot", line_color="gray", secondary_y=False)

    st.plotly_chart(fig, use_container_width=True)


# --------------------------------------------------
# Section: Sector Performance
# --------------------------------------------------
def render_sector_performance():
    st.header("Sector Performance")

    try:
        sector_df, _ = load_sector_data()
    except Exception as e:
        st.warning("sector_returns.csv를 불러오지 못했습니다.")
        st.code(str(e))
        return

    if sector_df.empty:
        st.info("섹터 데이터가 비어 있습니다.")
        return

    required_cols = ["sector", "return_1m", "return_ytd", "return_12m"]
    missing_cols = [c for c in required_cols if c not in sector_df.columns]

    if missing_cols:
        st.error(f"sector_returns.csv에 필요한 컬럼이 없습니다: {missing_cols}")
        st.write("현재 컬럼:", sector_df.columns.tolist())
        return

    sector_df = to_numeric_safe(sector_df, ["return_1m", "return_ytd", "return_12m", "n_tickers"])

    tab1, tab2, tab3 = st.tabs(["1 Month", "YTD", "Trailing 12 Months"])

    with tab1:
        df_1m = sector_df.dropna(subset=["return_1m"]).sort_values("return_1m", ascending=False)
        if df_1m.empty:
            st.info("1개월 수익률 데이터가 없습니다.")
        else:
            fig_1m = px.bar(
                df_1m,
                x="sector",
                y="return_1m",
                color="return_1m",
                color_continuous_scale="Blues",
                text="return_1m"
            )
            fig_1m.update_traces(texttemplate="%{text:.1f}", textposition="outside")
            fig_1m.update_layout(
                height=500,
                xaxis_title="Sector",
                yaxis_title="Return (%)",
                coloraxis_showscale=False,
                margin=dict(t=40, b=20, l=20, r=20)
            )
            st.plotly_chart(fig_1m, use_container_width=True)

    with tab2:
        df_ytd = sector_df.dropna(subset=["return_ytd"]).sort_values("return_ytd", ascending=False)
        if df_ytd.empty:
            st.info("YTD 수익률 데이터가 없습니다.")
        else:
            fig_ytd = px.bar(
                df_ytd,
                x="sector",
                y="return_ytd",
                color="return_ytd",
                color_continuous_scale="Blues",
                text="return_ytd"
            )
            fig_ytd.update_traces(texttemplate="%{text:.1f}", textposition="outside")
            fig_ytd.update_layout(
                height=500,
                xaxis_title="Sector",
                yaxis_title="Return (%)",
                coloraxis_showscale=False,
                margin=dict(t=40, b=20, l=20, r=20)
            )
            st.plotly_chart(fig_ytd, use_container_width=True)

    with tab3:
        df_12m = sector_df.dropna(subset=["return_12m"]).sort_values("return_12m", ascending=False)
        if df_12m.empty:
            st.info("12개월 수익률 데이터가 없습니다.")
        else:
            fig_12m = px.bar(
                df_12m,
                x="sector",
                y="return_12m",
                color="return_12m",
                color_continuous_scale="Blues",
                text="return_12m"
            )
            fig_12m.update_traces(texttemplate="%{text:.1f}", textposition="outside")
            fig_12m.update_layout(
                height=500,
                xaxis_title="Sector",
                yaxis_title="Return (%)",
                coloraxis_showscale=False,
                margin=dict(t=40, b=20, l=20, r=20)
            )
            st.plotly_chart(fig_12m, use_container_width=True)


# --------------------------------------------------
# Render
# --------------------------------------------------
render_overview()
st.divider()
render_macro()
st.divider()
render_sector_performance()
