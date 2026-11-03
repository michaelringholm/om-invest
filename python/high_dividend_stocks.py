import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime, timedelta

TICKERS = [
    "VZ","T","XOM","CVX","KO","JNJ","PFE","MMM","IBM","PG",
    "PEP","MRK","CSCO","INTC","SO","DUK","D","O","SPG","ENB"
]

START = (datetime.utcnow() - timedelta(days=365*5+30)).date().isoformat()
END = datetime.utcnow().date().isoformat()

def safe(val, default=np.nan):
    return val if val is not None else default

def year_avg_price(df):
    return df['Close'].mean()

def compute_yields(divs, prices):
    if divs.empty or prices.empty:
        return np.nan, np.nan, np.nan
    prices['Year'] = prices.index.year
    divs['Year'] = divs.index.year
    y_div = divs.groupby('Year')['Dividends'].sum()
    y_price = prices.groupby('Year').apply(year_avg_price)
    years = sorted(set(y_div.index) & set(y_price.index))
    if not years:
        return np.nan, np.nan, np.nan
    yearly_yields = []
    for y in years:
        avg_price = y_price.get(y, np.nan)
        total_div = y_div.get(y, 0.0)
        if pd.notna(avg_price) and avg_price > 0:
            yearly_yields.append(total_div / avg_price)
    if not yearly_yields:
        return np.nan, np.nan, np.nan
    return np.mean(yearly_yields), min(yearly_yields), max(yearly_yields)

rows = []
for t in TICKERS:
    tk = yf.Ticker(t)

    # Price history & dividends
    hist = tk.history(start=START, end=END, auto_adjust=True)
    divs = tk.dividends
    divs = divs[(divs.index >= hist.index.min()) & (divs.index <= hist.index.max())].to_frame('Dividends') if not hist.empty else pd.DataFrame(columns=['Dividends'])
    cur_price = float(hist['Close'].iloc[-1]) if not hist.empty else np.nan
    low_5y = float(hist['Close'].min()) if not hist.empty else np.nan
    high_5y = float(hist['Close'].max()) if not hist.empty else np.nan

    # 5y avg yield (and range)
    avg_yield, min_y, max_y = compute_yields(divs, hist[['Close']].copy()) if not hist.empty else (np.nan, np.nan, np.nan)

    # Financials (annual) for last ~5Y: net income & revenue
    fin = tk.financials  # annual, columns are years
    rev = fin.loc['Total Revenue'] if fin is not None and 'Total Revenue' in fin.index else pd.Series(dtype=float)
    ni  = fin.loc['Net Income'] if fin is not None and 'Net Income' in fin.index else pd.Series(dtype=float)

    # Take last up-to-5 values (most recent columns first)
    ni_vals = [float(v) for v in ni.values[:5]] if not ni.empty else []
    rev_vals = [float(v) for v in rev.values[:5]] if not rev.empty else []

    avg_net_income_abs = np.nan if not ni_vals else np.mean(ni_vals) / 1e6  # USD millions
    # avg net margin % across overlapping years
    margins = []
    for i in range(min(len(ni_vals), len(rev_vals))):
        if rev_vals[i] and not np.isnan(rev_vals[i]):
            margins.append( (ni_vals[i] / rev_vals[i]) * 100.0 )
    avg_net_margin_pct = np.nan if not margins else np.mean(margins)

    # Market cap filter ( > $1B )
    mc = getattr(getattr(tk, "fast_info", None), "market_cap", None)
    if mc is None:
        info = tk.info or {}
        mc = info.get('marketCap')
    market_cap_ok = (mc is not None and mc >= 1_000_000_000)

    # Buy rule
    yield_ok = (pd.notna(avg_yield) and avg_yield > 0.04)
    earnings_ok = (pd.notna(avg_net_income_abs) and avg_net_income_abs > 0)
    price_band_ok = (pd.notna(cur_price) and pd.notna(low_5y) and pd.notna(high_5y) and (low_5y < cur_price < high_5y))
    buy_flag = "🟢 Buy" if (yield_ok and earnings_ok and price_band_ok and market_cap_ok) else ""

    rows.append({
        "Ticker": t,
        "5Y Avg Net Income (USD M)": None if pd.isna(avg_net_income_abs) else round(avg_net_income_abs, 1),
        "5Y Avg Net Margin %": None if pd.isna(avg_net_margin_pct) else round(avg_net_margin_pct, 1),
        "5Y Avg Dividend Yield %": None if pd.isna(avg_yield) else round(avg_yield*100, 2),
        "5Y Min Yield %": None if pd.isna(min_y) else round(min_y*100, 2),
        "5Y Max Yield %": None if pd.isna(max_y) else round(max_y*100, 2),
        "5Y Low Price": None if pd.isna(low_5y) else round(low_5y, 2),
        "5Y High Price": None if pd.isna(high_5y) else round(high_5y, 2),
        "Current Price": None if pd.isna(cur_price) else round(cur_price, 2),
        "🟢 Rule": buy_flag
    })

df = pd.DataFrame(rows)
# Optional: filter out < $1B market cap if any slipped through (info missing)
print(df.to_string(index=False))
