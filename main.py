import json
import os
import re
import sys
from datetime import datetime, timezone, timedelta
import pandas as pd
import requests
import yfinance as yf

from strategies import (
    calc_market_status,
    build_market_narrative,
    compute_indicators,
    scan_lin_enru_entry,
    scan_daxia_candidates,
    scan_dual_resonance,
    evaluate_portfolio_for_line,
)
from report_gen import generate_public_site

TW_TZ = timezone(timedelta(hours=8))
DAILY_PARQUET = "data/tw_daily.parquet"
TAIEX_PARQUET = "data/taiex_daily.parquet"
DIVIDEND_CSV = "data/dividend_meta.csv"
LESSONS_JSON = "data/lessons.json"
HEADERS = {"User-Agent": "Mozilla/5.0"}


def is_stock_or_etf(sid: str) -> bool:
    if len(sid) == 4 and sid.isdigit():
        return True
    if sid.startswith("00") and 4 <= len(sid) <= 6:
        return True
    return False


def roc_to_ad_date(date_str: str) -> str:
    """支援 1151209、115/12/09、115年12月09日 或 2026-12-09 轉為 YYYY-MM-DD"""
    s = str(date_str or "").strip()
    m_zh = re.match(r"(\d{2,3})年(\d{1,2})月(\d{1,2})日", s)
    if m_zh:
        return f"{int(m_zh.group(1)) + 1911:04d}-{int(m_zh.group(2)):02d}-{int(m_zh.group(3)):02d}"
    digits = re.sub(r"[^0-9]", "", s)
    if len(digits) == 8:
        return f"{digits[:4]}-{digits[4:6]}-{digits[6:8]}"
    if len(digits) == 7:
        return f"{int(digits[:3]) + 1911:04d}-{digits[3:5]}-{digits[5:7]}"
    return ""


def to_float(val) -> float:
    try:
        return float(str(val).replace(",", "").strip())
    except (ValueError, TypeError):
        return float("nan")


def fetch_today_tw_market() -> tuple[str, pd.DataFrame]:
    """抓取證交所（上市）與櫃買中心（上櫃）最新交易日收盤資料"""
    tpex_url = "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes"
    tpex_resp = requests.get(tpex_url, headers=HEADERS, timeout=30)
    tpex_resp.raise_for_status()
    tpex_raw = tpex_resp.json()
    market_date = roc_to_ad_date(tpex_raw[0].get("Date", ""))

    rows = []
    for item in tpex_raw:
        sid = str(item.get("SecuritiesCompanyCode", "")).strip()
        if not is_stock_or_etf(sid):
            continue
        rows.append({
            "stock_id": sid,
            "name": str(item.get("CompanyName", sid)).strip(),
            "date": market_date,
            "open": to_float(item.get("Open")),
            "high": to_float(item.get("High")),
            "low": to_float(item.get("Low")),
            "close": to_float(item.get("Close")),
            "volume": to_float(item.get("TradingShares")),
        })

    twse_url = "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL"
    twse_resp = requests.get(twse_url, headers=HEADERS, timeout=30)
    twse_resp.raise_for_status()
    twse_raw = twse_resp.json()
    for item in twse_raw:
        sid = str(item.get("Code", "")).strip()
        if not is_stock_or_etf(sid):
            continue
        rows.append({
            "stock_id": sid,
            "name": str(item.get("Name", sid)).strip(),
            "date": market_date,
            "open": to_float(item.get("OpeningPrice")),
            "high": to_float(item.get("HighestPrice")),
            "low": to_float(item.get("LowestPrice")),
            "close": to_float(item.get("ClosingPrice")),
            "volume": to_float(item.get("TradeVolume")),
        })

    df = pd.DataFrame(rows).dropna(subset=["close", "volume"])
    return market_date, df


def fetch_today_taiex() -> pd.DataFrame:
    """抓取最新台股加權指數收盤"""
    url = "https://openapi.twse.com.tw/v1/indicesReport/MI_5MINS_HIST"
    resp = requests.get(url, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    raw = resp.json()
    latest = raw[-1]
    return pd.DataFrame([{
        "date": roc_to_ad_date(latest.get("Date", "")),
        "close": to_float(latest.get("ClosingIndex")),
    }]).dropna()


def fetch_us_markets() -> list[dict]:
    """抓取美股四大關鍵參考指標（那斯達克、費半、標普 500、台積電 ADR）"""
    targets = [
        ("IXIC", "^IXIC", "那斯達克 NASDAQ"),
        ("SOX", "^SOX", "費城半導體 SOX"),
        ("GSPC", "^GSPC", "標普 500 S&P500"),
        ("TSM", "TSM", "台積電 ADR"),
    ]
    results = []
    for key, sym, label in targets:
        try:
            df = yf.download(sym, period="10d", auto_adjust=False, progress=False)
            if df is None or df.empty:
                raise ValueError("empty")
            close_s = df["Close"].iloc[:, 0] if isinstance(df["Close"], pd.DataFrame) else df["Close"]
            close_s = close_s.dropna()
            if len(close_s) < 2:
                raise ValueError("insufficient rows")
            c_now = float(close_s.iloc[-1])
            c_prev = float(close_s.iloc[-2])
            chg_pct = (c_now - c_prev) / c_prev * 100.0 if c_prev > 0 else 0.0
            dt_str = pd.to_datetime(close_s.index[-1]).strftime("%m/%d")
            results.append({
                "key": key,
                "label": label,
                "close": round(c_now, 2),
                "change_pct": round(chg_pct, 2),
                "date": dt_str,
                "ok": True,
            })
        except Exception as e:
            print(f"美股 {sym} 抓取略過：{e}", flush=True)
            results.append({"key": key, "label": label, "ok": False})
    return results


def fetch_upcoming_exdiv(today_dt: datetime) -> list[dict]:
    """抓取證交所與櫃買中心近 60 天內已公告的除權息預告表"""
    events = []
    seen = set()

    def add_event(sid: str, name: str, ex_date: str, cash_div: float):
        if not sid or not ex_date or not is_stock_or_etf(sid):
            return
        try:
            d = datetime.strptime(ex_date, "%Y-%m-%d").replace(tzinfo=TW_TZ)
        except ValueError:
            return
        days_left = (d.date() - today_dt.date()).days
        if days_left < 0 or days_left > 60:
            return
        key = (sid, ex_date)
        if key in seen:
            return
        seen.add(key)
        events.append({
            "stock_id": sid,
            "name": name,
            "ex_date": ex_date,
            "days_left": days_left,
            "cash_div": round(cash_div, 4) if pd.notna(cash_div) else 0.0,
        })

    # 1. 上市除權息預告表
    try:
        r = requests.get("https://openapi.twse.com.tw/v1/exchangeReport/TWT48U_ALL", headers=HEADERS, timeout=25)
        if r.ok:
            for x in r.json():
                sid = str(x.get("Code", "")).strip()
                name = str(x.get("Name", sid)).strip()
                ex_date = roc_to_ad_date(x.get("Date", ""))
                cash_div = to_float(x.get("CashDividend", 0))
                add_event(sid, name, ex_date, cash_div)
    except Exception as e:
        print(f"上市除息預告抓取略過：{e}", flush=True)

    # 2. 上櫃除權息預告表
    try:
        r = requests.get("https://www.tpex.org.tw/openapi/v1/tpex_exright_prepost", headers=HEADERS, timeout=25)
        if r.ok:
            for x in r.json():
                sid = str(x.get("SecuritiesCompanyCode", x.get("Code", ""))).strip()
                name = str(x.get("CompanyName", x.get("Name", sid))).strip()
                ex_date = roc_to_ad_date(x.get("ExRightDate", x.get("Date", "")))
                cash_div = to_float(x.get("CashDividend", 0))
                add_event(sid, name, ex_date, cash_div)
    except Exception as e:
        print(f"上櫃除息預告抓取略過：{e}", flush=True)

    events.sort(key=lambda x: (x["days_left"], x["stock_id"]))
    return events


def fetch_private_portfolio(sheet_url: str) -> pd.DataFrame:
    """僅供後端 LINE 推播使用，透過 Apps Script 暗號讀取私人庫存，絕不寫入公開網站"""
    if not sheet_url:
        return pd.DataFrame()
    try:
        resp = requests.get(sheet_url, headers=HEADERS, timeout=25)
        resp.raise_for_status()
        data = resp.json()
        if not data.get("ok"):
            print(f"Apps Script 暗號驗證失敗：{data.get('error')}", flush=True)
            return pd.DataFrame()
        df = pd.DataFrame(data.get("rows", []))
        if not df.empty and "stock_id" in df.columns:
            df["stock_id"] = df["stock_id"].astype(str).str.strip().apply(
                lambda s: s.zfill(4) if s.isdigit() and len(s) in (2, 3) else s
            )
        return df
    except Exception as e:
        print(f"讀取 Google 試算表庫存失敗（不影響公開網站產生）：{e}", flush=True)
        return pd.DataFrame()


def send_line_message(text: str) -> None:
    token = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN", "").strip()
    user_id = os.environ.get("LINE_USER_ID", "").strip()
    if not token or not user_id:
        print("未設定 LINE 金鑰，略過 LINE 推播。", flush=True)
        return
    url = "https://api.line.me/v2/bot/message/push"
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {token}"}
    payload = {"to": user_id, "messages": [{"type": "text", "text": text[:4900]}]}
    resp = requests.post(url, headers=headers, json=payload, timeout=20)
    if not resp.ok:
        print(f"LINE API 錯誤 ({resp.status_code}): {resp.text}", flush=True)
    resp.raise_for_status()


def main():
    now_tw = datetime.now(TW_TZ)
    today_str = now_tw.strftime("%Y-%m-%d")
    is_manual_run = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"

    if not os.path.exists(DAILY_PARQUET) or not os.path.exists(TAIEX_PARQUET):
        raise FileNotFoundError("找不到歷史股價檔，請先執行 Init Historical Data (Run Once)。")

    # 1. 讀取歷史檔並抓最新交易日全市場收盤
    hist_df = pd.read_parquet(DAILY_PARQUET)
    hist_df["stock_id"] = hist_df["stock_id"].astype(str).str.strip()
    hist_df["date"] = hist_df["date"].astype(str)
    last_saved_date = hist_df["date"].max() if not hist_df.empty else ""

    market_date, today_df = fetch_today_tw_market()

    # 盤前防重複：前日休市或已推播過則自動排程跳過；手動點擊測試一律放行
    if market_date <= last_saved_date and not is_manual_run:
        print(f"最新交易日仍為 {market_date}（前日休市或已更新），跳過本次排程。", flush=True)
        sys.exit(0)

    # 2. 更新大盤歷史並計算三色燈號
    taiex_hist = pd.read_parquet(TAIEX_PARQUET)
    taiex_hist["date"] = taiex_hist["date"].astype(str)
    taiex_new = fetch_today_taiex()
    taiex_all = (
        pd.concat([taiex_hist, taiex_new], ignore_index=True)
        .drop_duplicates(subset=["date"], keep="last")
        .sort_values("date")
    )
    taiex_all.to_parquet(TAIEX_PARQUET, index=False)
    market_status = calc_market_status(taiex_all)

    # 3. 增量合併全台股日 K（保留近 240 個交易日）
    all_df = (
        pd.concat([hist_df, today_df], ignore_index=True)
        .drop_duplicates(subset=["stock_id", "date"], keep="last")
        .sort_values(["stock_id", "date"])
    )
    unique_dates = sorted(all_df["date"].unique())
    if len(unique_dates) > 240:
        all_df = all_df[all_df["date"] >= unique_dates[-240]].copy()
    all_df.to_parquet(DAILY_PARQUET, index=False)

    # 4. 逐檔計算技術指標
    ind_frames = []
    for sid, grp in all_df.groupby("stock_id", sort=False):
        res = compute_indicators(grp)
        res["stock_id"] = sid
        ind_frames.append(res)
    ind_df = pd.concat(ind_frames, ignore_index=True) if ind_frames else pd.DataFrame()

    latest_df = ind_df[ind_df["date"] == market_date].copy() if not ind_df.empty else pd.DataFrame()
    latest_map = latest_df.set_index("stock_id").to_dict(orient="index") if not latest_df.empty else {}

    # 5. 美股、除息預告、存股表、新手教學卡片
    us_markets = fetch_us_markets()
    narrative = build_market_narrative(market_status, us_markets)
    upcoming_exdiv = fetch_upcoming_exdiv(now_tw)

    if os.path.exists(DIVIDEND_CSV):
        div_meta_df = pd.read_csv(DIVIDEND_CSV, dtype={"stock_id": str})
        div_meta_df["stock_id"] = div_meta_df["stock_id"].str.strip()
        div_map = dict(zip(div_meta_df["stock_id"], div_meta_df["est_dividend"]))
    else:
        div_meta_df = pd.DataFrame()
        div_map = {}

    lessons = []
    if os.path.exists(LESSONS_JSON):
        with open(LESSONS_JSON, "r", encoding="utf-8") as f:
            lessons = json.load(f)

    # 6. 執行雙軌公開選股
    lin_df = scan_lin_enru_entry(latest_df)
    daxia_list = scan_daxia_candidates(latest_map, div_meta_df)
    dual_list = scan_dual_resonance(lin_df, daxia_list, latest_map)

    # 7. 產出公開古風網站（只給不含暗號的 Apps Script 門口網址，完全不寫入持股與暗號）
    full_sheet_url = os.environ.get("PORTFOLIO_SHEET_URL", "").strip()
    apps_script_base_url = full_sheet_url.split("?")[0] if full_sheet_url else ""

    generate_public_site(
        today_str=today_str,
        market_date=market_date,
        market_status=market_status,
        us_markets=us_markets,
        narrative=narrative,
        dual_list=dual_list,
        lin_df=lin_df,
        daxia_list=daxia_list,
        upcoming_exdiv=upcoming_exdiv,
        latest_map=latest_map,
        div_meta_df=div_meta_df,
        lessons=lessons,
        apps_script_base_url=apps_script_base_url,
        out_dir="docs",
    )

    # 8. 透過暗號即時讀取私人試算表，發送專屬 LINE 盤前預警
    portfolio_df = fetch_private_portfolio(full_sheet_url)
    portfolio_alerts = evaluate_portfolio_for_line(portfolio_df, latest_map, div_map)

    lines = [
        f"🕯️ 【Nāsaṅsimo 盤前戰情 {today_str}】",
        f"（依據最新收盤日 {market_date}）",
        f"大盤燈號：{market_status['light_label']}",
        f"今日結論：{narrative['conclusion_title']}",
        "",
        "一、私房庫存健檢（可賣出 → 可買進 → 需觀察）",
    ]
    lines.extend(portfolio_alerts if portfolio_alerts else ["（尚未讀到試算表庫存或目前無持股）"])

    lines.append("")
    lines.append("二、雙軌共鳴 & 恩如起漲前 5 名")
    if dual_list:
        for x in dual_list[:3]:
            lines.append(f"• [共鳴] {x['stock_id']} {x['name']}｜收 {x['close']:.1f}｜殖利率 {x['est_yield_pct']:.2f}%")
    if not lin_df.empty:
        for _, r in lin_df.head(5).iterrows():
            lines.append(f"• [波段] {r['stock_id']} {r['name']}｜收 {r['close']:.1f}｜量比 {r['vol_ratio']:.1f}x")
    elif not dual_list:
        lines.append("今日無符合條件標的")

    # 若未來 7 天內有自己持股除息，於 LINE 補上貼心提醒
    if not portfolio_df.empty:
        my_ids = set(portfolio_df["stock_id"])
        my_ex = [e for e in upcoming_exdiv if e["stock_id"] in my_ids and e["days_left"] <= 7]
        if my_ex:
            lines.append("")
            lines.append("三、🔔 你的庫存近 7 天即將除息")
            for e in my_ex:
                lines.append(f"• {e['stock_id']} {e['name']}｜除息日 {e['ex_date']}（配 {e['cash_div']:.2f}）")

    send_line_message("\n".join(lines))
    print("第二階段主控程式執行完成！", flush=True)


if __name__ == "__main__":
    main()
