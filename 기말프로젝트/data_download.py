import os
import pandas as pd
from pathlib import Path
import urllib.parse

# --------------------------------------------------
# Paths
# --------------------------------------------------
os.makedirs("data", exist_ok=True)

DATA_DIR = Path("data")
BBG_FILE = DATA_DIR / "REITs Data.xlsx"

if not BBG_FILE.exists():
    raise FileNotFoundError(f"파일을 찾을 수 없습니다: {BBG_FILE}")


# --------------------------------------------------
# Bloomberg Excel Reader
# --------------------------------------------------
def read_bloomberg_value_sheet(file_path, sheet_name):
    """
    Bloomberg Excel의 *_value 시트를 읽어서
    date + ticker columns 형태로 변환
    """
    raw = pd.read_excel(file_path, sheet_name=sheet_name, header=None)

    # Bloomberg export 기준:
    # row 4(index 3): ticker
    # row 7(index 6)부터 실제 데이터
    tickers = raw.iloc[3, 1:].dropna().tolist()

    data = raw.iloc[6:, :len(tickers) + 1].copy()
    data.columns = ["date"] + tickers

    data["date"] = pd.to_datetime(data["date"], errors="coerce")
    data = data.dropna(subset=["date"]).sort_values("date")

    for col in data.columns:
        if col != "date":
            data[col] = pd.to_numeric(data[col], errors="coerce")

    return data


# --------------------------------------------------
# FRED Data Reader
# --------------------------------------------------
def fetch_fred_series(series_id, start_date="2015-12-31"):
    """
    FRED CSV download 방식으로 시계열 수집.
    예: DGS10 = U.S. 10-Year Treasury Constant Maturity Rate
    """
    url = (
        "https://fred.stlouisfed.org/graph/fredgraph.csv?"
        f"id={urllib.parse.quote(series_id)}"
    )

    df = pd.read_csv(url)
    df.columns = ["date", series_id.lower()]

    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df[series_id.lower()] = pd.to_numeric(df[series_id.lower()], errors="coerce")

    df = df.dropna(subset=["date"])
    df = df[df["date"] >= pd.to_datetime(start_date)]
    df = df.sort_values("date")

    return df


# --------------------------------------------------
# Return calculation helper
# --------------------------------------------------
def calc_return_by_date(series, start_date, end_date):
    s = series.dropna()

    if s.empty:
        return None

    start_values = s[s.index <= start_date]
    end_values = s[s.index <= end_date]

    if start_values.empty or end_values.empty:
        return None

    start = start_values.iloc[-1]
    end = end_values.iloc[-1]

    if pd.isna(start) or start == 0:
        return None

    return (end / start - 1) * 100


# --------------------------------------------------
# 1) Macro / Index data 생성
# --------------------------------------------------
index_df = read_bloomberg_value_sheet(
    BBG_FILE,
    sheet_name="Index Performance_value"
)

# UST 10Y는 Bloomberg Excel 대신 FRED DGS10 사용
ust_df = fetch_fred_series("DGS10", start_date="2015-12-31")

dividend_df = read_bloomberg_value_sheet(
    BBG_FILE,
    sheet_name="Dividend 12Month Yield_Value"
)

ust_col = [c for c in ust_df.columns if c != "date"][0]
div_col = [c for c in dividend_df.columns if c != "date"][0]

macro = index_df[
    [
        "date",
        "TRNGLU Index",     # FTSE EPRA Nareit Developed
        "SPTR500N Index",   # S&P 500
        "M1WO Index"        # MSCI World
    ]
].copy()

macro = macro.rename(
    columns={
        "TRNGLU Index": "FTSE EPRA Nareit Developed",
        "SPTR500N Index": "S&P 500",
        "M1WO Index": "MSCI World"
    }
)

macro = macro.merge(
    ust_df[["date", ust_col]].rename(columns={ust_col: "UST 10Y"}),
    on="date",
    how="left"
)

macro = macro.merge(
    dividend_df[["date", div_col]].rename(columns={div_col: "Dividend Yield"}),
    on="date",
    how="left"
)

macro = macro.dropna(subset=["FTSE EPRA Nareit Developed"])
macro = macro.sort_values("date")

final_path = DATA_DIR / "timeseries_macro.csv"
macro.to_csv(final_path, index=False)

print("Saved:", final_path)
print(macro.columns.tolist())
print(macro.head())


# --------------------------------------------------
# 2) Sector Performance data 생성
# --------------------------------------------------
SECTOR_INDEX_MAP = {
    "ENGCT Index": "Data Centers",
    "TENGVU Index": "Diversified",
    "TENGEU Index": "Healthcare",
    "TENGIU Index": "Industrial",
    # Industrial / Office Mixed는 Bloomberg 티커 확인되면 추가
    "TENGOU Index": "Lodging / Resorts",
    "TENGFU Index": "Office",
    "TENGAU Index": "Residential",
    "TENGTU Index": "Retail",
    "TENGSU Index": "Self Storage",
    "ENGYT Index": "Specialty",
}

sector_cols = [
    ticker for ticker in SECTOR_INDEX_MAP.keys()
    if ticker in index_df.columns
]

sector_source = index_df[["date"] + sector_cols].copy()
sector_source = sector_source.set_index("date").sort_index()

sector_end_date = sector_source.index.max()
sector_one_month_start = sector_end_date - pd.DateOffset(months=1)
sector_twelve_month_start = sector_end_date - pd.DateOffset(months=12)
sector_ytd_start = pd.Timestamp(year=sector_end_date.year, month=1, day=1)

sector_rows = []

for ticker in sector_cols:
    sector_name = SECTOR_INDEX_MAP[ticker]
    series = sector_source[ticker]

    sector_rows.append(
        {
            "sector": sector_name,
            "ticker": ticker,
            "as_of_date": sector_end_date.strftime("%Y-%m-%d"),
            "return_1m": calc_return_by_date(series, sector_one_month_start, sector_end_date),
            "return_ytd": calc_return_by_date(series, sector_ytd_start, sector_end_date),
            "return_12m": calc_return_by_date(series, sector_twelve_month_start, sector_end_date),
            "n_tickers": 1
        }
    )

sector_returns = pd.DataFrame(sector_rows)

sector_returns = sector_returns.dropna(
    subset=["return_1m", "return_ytd", "return_12m"],
    how="all"
)

final_path = DATA_DIR / "sector_returns.csv"
sector_returns.to_csv(final_path, index=False)

print("Saved:", final_path)
print(sector_returns)


# --------------------------------------------------
# 3) Regional Performance data 생성
# --------------------------------------------------
REGION_INDEX_MAP = {
    "TERNAU Index": "North America",
    "UNUS Index": "United States",
    "RXUK Index": "United Kingdom",
    # "ELUK Index": "United Kingdom",
    "TEGAXU Index": "Asia Pacific ex Japan",
    "ELJP Index": "Japan",
    "ELHK Index": "Hong Kong",
}

region_cols = [
    ticker for ticker in REGION_INDEX_MAP.keys()
    if ticker in index_df.columns
]

region_source = index_df[["date"] + region_cols].copy()
region_source = region_source.set_index("date").sort_index()

region_end_date = region_source.index.max()
region_one_month_start = region_end_date - pd.DateOffset(months=1)
region_twelve_month_start = region_end_date - pd.DateOffset(months=12)
region_ytd_start = pd.Timestamp(year=region_end_date.year, month=1, day=1)

region_rows = []

for ticker in region_cols:
    region_name = REGION_INDEX_MAP[ticker]
    series = region_source[ticker]

    region_rows.append(
        {
            "region": region_name,
            "ticker": ticker,
            "as_of_date": region_end_date.strftime("%Y-%m-%d"),
            "return_1m": calc_return_by_date(series, region_one_month_start, region_end_date),
            "return_ytd": calc_return_by_date(series, region_ytd_start, region_end_date),
            "return_12m": calc_return_by_date(series, region_twelve_month_start, region_end_date),
        }
    )

region_returns = pd.DataFrame(region_rows)

region_returns = region_returns.dropna(
    subset=["return_1m", "return_ytd", "return_12m"],
    how="all"
)

final_path = DATA_DIR / "region_returns.csv"
region_returns.to_csv(final_path, index=False)

print("Saved:", final_path)
print(region_returns)