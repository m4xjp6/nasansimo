import os
import time
import requests
import pandas as pd
import yfinance as yf

HEADERS = {"User-Agent": "Mozilla/5.0"}
BATCH_SIZE = 100


def is_stock_or_etf(sid: str) -> bool:
    """僅保留 4 碼一般上市櫃股票，以及 00 開頭的 ETF（排除權證與可轉債）"""
    if len(sid) == 4 and sid.isdigit():
        return True
    if sid.startswith("00") and 4 <= len(sid) <= 6:
        return True
    return False


def fetch_all_tw_tickers() -> dict[str, tuple[str, str]]:
    """取得全台股上市（.TW）與上櫃（.TWO）個股與 ETF 清單"""
    twse_url = "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"
    tpex_url = "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes"

    twse = requests.get(twse_url, headers=HEADERS, timeout=30).json()
    tpex = requests.get(tpex_url, headers=HEADERS, timeout=30).json()

    tickers = {}
    for x in twse:
        sid = str(x.get("Code", "")).strip()
        if is_stock_or_etf(sid):
            tickers[f"{sid}.TW"] = (sid, str(x.get("Name", sid)).strip())

    for x in tpex:
        sid = str(x.get("SecuritiesCompanyCode", "")).strip()
        if is_stock_or_etf(sid):
            tickers[f"{sid}.TWO"] = (sid, str(x.get("CompanyName", sid)).strip())

    print(f"共取得 {len(tickers)} 檔上市櫃個股與 ETF 清單。", flush=True)
    return tickers


def download_all_history(tickers: dict[str, tuple[str, str]]) -> pd.DataFrame:
    """分批下載過去 1 年日 K，含即時進度與防呆"""
    symbols = list(tickers.keys())
    records = []

    for i in range(0, len(symbols), BATCH_SIZE):
        batch = symbols[i : i + BATCH_SIZE]
        print(f"下載進度：{i + 1} ~ {min(i + BATCH_SIZE, len(symbols))} / {len(symbols)}", flush=True)
        try:
            raw = yf.download(
                batch,
                period="1y",
                group_by="ticker",
                auto_adjust=False,
                threads=True,
                progress=False,
            )
        except Exception as e:
            print(f"批次 {i} 下載失敗，略過：{e}", flush=True)
            continue

        if raw is None or raw.empty:
            continue

        is_multi = isinstance(raw.columns, pd.MultiIndex)
        level0 = set(raw.columns.get_level_values(0)) if is_multi else set()

        for sym in batch:
            sid, name = tickers[sym]
            try:
                if is_multi:
                    if sym not in level0:
                        continue
                    sub = raw[sym].dropna(subset=["Close"]).reset_index()
                else:
                    if len(batch) != 1:
                        continue
                    sub = raw.dropna(subset=["Close"]).reset_index()

                for _, r in sub.iterrows():
                    records.append({
                        "stock_id": sid,
                        "name": name,
                        "date": pd.to_datetime(r["Date"]).strftime("%Y-%m-%d"),
                        "open": float(r["Open"]),
                        "high": float(r["High"]),
                        "low": float(r["Low"]),
                        "close": float(r["Close"]),
                        "volume": float(r["Volume"]) if pd.notna(r["Volume"]) else 0.0,
                    })
            except Exception:
                continue

        time.sleep(0.8)

    df = pd.DataFrame(records)
    if not df.empty:
        df = df.drop_duplicates(subset=["stock_id", "date"], keep="last")
        df = df.sort_values(["stock_id", "date"]).reset_index(drop=True)
    return df


def main():
    os.makedirs("data", exist_ok=True)
    tickers = fetch_all_tw_tickers()
    daily_df = download_all_history(tickers)
    daily_df.to_parquet("data/tw_daily.parquet", index=False)
    print(f"已寫入 data/tw_daily.parquet（共 {len(daily_df)} 筆）", flush=True)

    taiex = yf.download("^TWII", period="1y", auto_adjust=False, progress=False).reset_index()
    close_col = taiex["Close"]
    if isinstance(close_col, pd.DataFrame):
        close_col = close_col.iloc[:, 0]
    taiex_df = pd.DataFrame({
        "date": pd.to_datetime(taiex["Date"]).dt.strftime("%Y-%m-%d"),
        "close": close_col.astype(float),
    }).dropna()
    taiex_df.to_parquet("data/taiex_daily.parquet", index=False)
    print(f"已寫入 data/taiex_daily.parquet（共 {len(taiex_df)} 筆）", flush=True)


if __name__ == "__main__":
    main()
