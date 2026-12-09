import json
import os
import re
import sys
from datetime import datetime, timezone, timedelta
import pandas as pd
import requests
import yfinance as yf

from strategies import (
    CORE_NO_SELL_IDS,
    calc_market_status,
    build_market_narrative,
    compute_indicators,
    scan_lin_enru_entry,
    scan_daxia_all_tw,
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
    tpex_raw = requests.get(
        "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes",
        headers=HEADERS,
        timeout=30,
    ).json()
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

    twse_raw = requests.get(
        "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL",
        headers=HEADERS,
        timeout=30,
    ).json()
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

    return market_date, pd.DataFrame(rows).dropna(subset=["close", "volume"])


def fetch_official_yield_map() -> dict:
    """自動抓取證交所與櫃買中心官方本益比／殖利率總表（供大俠全市場掃描）"""
    ymap = {}
    try:
        r = requests.get("https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL", headers=HEADERS, timeout=25)
        if r.ok:
            for x in r.json():
                sid = str(x.get("Code", "")).strip()
                if not is_stock_or_etf(sid):
                    continue
                y = to_float(x.get("DividendYield"))
                pe = to_float(x.get("PEratio"))
                if pd.notna(y) and y > 0:
                    ymap[sid] = {"yield_pct": y, "pe": pe if pd.notna(pe) else 0.0}
    except Exception as e:
        print(f"上市官方殖利率表抓取略過：{e}", flush=True)

    try:
        r = requests.get("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_peratio_analysis", headers=HEADERS, timeout=25)
        if r.ok:
            for x in r.json():
                sid = str(x.get("SecuritiesCompanyCode", "")).strip()
                if not is_stock_or_etf(sid):
                    continue
                y = to_float(x.get("YieldRatio"))
                pe = to_float(x.get("PriceEarningRatio"))
                if pd.notna(y) and y > 0:
                    ymap[sid] = {"yield_pct": y, "pe": pe if pd.notna(pe) else 0.0}
    except Exception as e:
        print(f"上櫃官方殖利率表抓取略過：{e}", flush=True)

    print(f"已取得官方殖利率資料共 {len(ymap)} 檔。", flush=True)
    return ymap


def fetch_today_taiex() -> pd.DataFrame:
    raw = requests.get("https://openapi.twse.com.tw/v1/indicesReport/MI_5MINS_HIST", headers=HEADERS, timeout=30).json()
    latest = raw[-1]
    return pd.DataFrame([{"date": roc_to_ad_date(latest.get("Date", "")), "close": to_float(latest.get("ClosingIndex"))}]).dropna()


def fetch_us_markets() -> list[dict]:
    targets = [("IXIC", "^IXIC", "那斯達克 NASDAQ"), ("SOX", "^SOX", "費城半導體 SOX"), ("GSPC", "^GSPC", "標普 500 S&P500"), ("TSM", "TSM", "台積電 ADR")]
    results = []
    for key, sym, label in targets:
        try:
            df = yf.download(sym, period="10d", auto_adjust=False, progress=False)
            if df is None or df.empty:
                raise ValueError("empty")
            close_s = (df["Close"].iloc[:, 0] if isinstance(df["Close"], pd.DataFrame) else df["Close"]).dropna()
            if len(close_s) < 2:
                raise ValueError("insufficient")
            c_now, c_prev = float(close_s.iloc[-1]), float(close_s.iloc[-2])
            results.append({
                "key": key,
                "label": label,
                "close": round(c_now, 2),
                "change_pct": round((c_now - c_prev) / c_prev * 100.0, 2) if c_prev > 0 else 0.0,
                "date": pd.to_datetime(close_s.index[-1]).strftime("%m/%d"),
                "ok": True,
            })
        except Exception:
            results.append({"key": key, "label": label, "ok": False})
    return results


def fetch_upcoming_exdiv(today_dt: datetime) -> list[dict]:
    """抓取全上市櫃近 90 天內已公告的除權息預告表"""
    events, seen = [], set()

    def add_event(sid: str, name: str, ex_date: str, cash_div: float):
        if not sid or not ex_date or not is_stock_or_etf(sid):
            return
        try:
            d = datetime.strptime(ex_date, "%Y-%m-%d").replace(tzinfo=TW_TZ)
        except ValueError:
            return
        days_left = (d.date() - today_dt.date()).days
        if days_left < 0 or days_left > 90 or (sid, ex_date) in seen:
            return
        seen.add((sid, ex_date))
        events.append({
            "stock_id": sid,
            "name": name,
            "ex_date": ex_date,
            "days_left": days_left,
            "cash_div": round(cash_div, 4) if (pd.notna(cash_div) and cash_div > 0) else 0.0,
        })

    try:
        r = requests.get("https://openapi.twse.com.tw/v1/exchangeReport/TWT48U_ALL", headers=HEADERS, timeout=25)
        if r.ok:
            for x in r.json():
                add_event(str(x.get("Code", "")).strip(), str(x.get("Name", "")).strip(), roc_to_ad_date(x.get("Date", "")), to_float(x.get("CashDividend", 0)))
    except Exception as e:
        print(f"上市除息預告略過：{e}", flush=True)

    try:
        r = requests.get("https://www.tpex.org.tw/openapi/v1/tpex_exright_prepost", headers=HEADERS, timeout=25)
        if r.ok:
            for x in r.json():
                add_event(
                    str(x.get("SecuritiesCompanyCode", x.get("Code", ""))).strip(),
                    str(x.get("CompanyName", x.get("Name", ""))).strip(),
                    roc_to_ad_date(x.get("ExRightDate", x.get("Date", ""))),
                    to_float(x.get("CashDividend", 0)),
                )
    except Exception as e:
        print(f"上櫃除息預告略過：{e}", flush=True)

    events.sort(key=lambda x: (x["days_left"], x["stock_id"]))
    return events


def fetch_private_portfolio(sheet_url: str) -> pd.DataFrame:
    if not sheet_url:
        return pd.DataFrame()
    try:
        data = requests.get(sheet_url, headers=HEADERS, timeout=25).json()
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
        print(f"讀取試算表失敗：{e}", flush=True)
        return pd.DataFrame()


def send_line_message(text: str) -> None:
    token = os.environ.get("LINE_CHANNEL_ACCESS_TOKEN", "").strip()
    user_id = os.environ.get("LINE_USER_ID", "").strip()
    if not token or not user_id:
        return
    resp = requests.post(
        "https://api.line.me/v2/bot/message/push",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        json={"to": user_id, "messages": [{"type": "text", "text": text[:4900]}]},
        timeout=20,
    )
    resp.raise_for_status()


def main():
    now_tw = datetime.now(TW_TZ)
    today_str = now_tw.strftime("%Y-%m-%d")
    is_manual_run = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"

    hist_df = pd.read_parquet(DAILY_PARQUET)
    hist_df["stock_id"] = hist_df["stock_id"].astype(str).str.strip()
    hist_df["date"] = hist_df["date"].astype(str)
    last_saved_date = hist_df["date"].max() if not hist_df.empty else ""

    market_date, today_df = fetch_today_tw_market()
    if market_date <= last_saved_date and not is_manual_run:
        print(f"最新交易日仍為 {market_date}，跳過排程。", flush=True)
        sys.exit(0)

    taiex_hist = pd.read_parquet(TAIEX_PARQUET)
    taiex_hist["date"] = taiex_hist["date"].astype(str)
    taiex_all = (
        pd.concat([taiex_hist, fetch_today_taiex()], ignore_index=True)
        .drop_duplicates(subset=["date"], keep="last")
        .sort_values("date")
    )
    taiex_all.to_parquet(TAIEX_PARQUET, index=False)
    market_status = calc_market_status(taiex_all)

    all_df = (
        pd.concat([hist_df, today_df], ignore_index=True)
        .drop_duplicates(subset=["stock_id", "date"], keep="last")
        .sort_values(["stock_id", "date"])
    )
    unique_dates = sorted(all_df["date"].unique())
    if len(unique_dates) > 240:
        all_df = all_df[all_df["date"] >= unique_dates[-240]].copy()
    all_df.to_parquet(DAILY_PARQUET, index=False)

    ind_frames = []
    for sid, grp in all_df.groupby("stock_id", sort=False):
        res = compute_indicators(grp)
        res["stock_id"] = sid
        ind_frames.append(res)
    ind_df = pd.concat(ind_frames, ignore_index=True) if ind_frames else pd.DataFrame()
    latest_df = ind_df[ind_df["date"] == market_date].copy() if not ind_df.empty else pd.DataFrame()
    latest_map = latest_df.set_index("stock_id").to_dict(orient="index") if not latest_df.empty else {}

    us_markets = fetch_us_markets()
    narrative = build_market_narrative(market_status, us_markets)
    upcoming_exdiv = fetch_upcoming_exdiv(now_tw)
    official_yield_map = fetch_official_yield_map()

    div_meta_df = pd.read_csv(DIVIDEND_CSV, dtype={"stock_id": str}) if os.path.exists(DIVIDEND_CSV) else pd.DataFrame()
    if not div_meta_df.empty:
        div_meta_df["stock_id"] = div_meta_df["stock_id"].str.strip()
        div_map = dict(zip(div_meta_df["stock_id"], div_meta_df["est_dividend"]))
    else:
        div_map = {}

    lessons = json.load(open(LESSONS_JSON, "r", encoding="utf-8")) if os.path.exists(LESSONS_JSON) else []

    lin_df = scan_lin_enru_entry(latest_df)
    daxia_list = scan_daxia_all_tw(latest_map, official_yield_map, div_meta_df)
    dual_list = scan_dual_resonance(lin_df, daxia_list, latest_map)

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
        official_yield_map=official_yield_map,
        div_meta_df=div_meta_df,
        lessons=lessons,
        core_no_sell_ids=CORE_NO_SELL_IDS,
        apps_script_base_url=apps_script_base_url,
    )

    portfolio_df = fetch_private_portfolio(full_sheet_url)
    portfolio_alerts = evaluate_portfolio_for_line(portfolio_df, latest_map, div_map, official_yield_map)

    lines = [
        f"🕯️ 【Nāsaṅsimo 盤前戰情 {today_str}】",
        f"（最新收盤日 {market_date}）",
        f"大盤燈號：{market_status['light_label']}",
        f"今日結論：{narrative['conclusion_title']}",
        "",
        "一、私房庫存健檢（可賣出 → 可買進 → 需觀察）",
    ]
    lines.extend(portfolio_alerts if portfolio_alerts else ["（尚未讀到試算表庫存）"])

    lines.append("")
    if market_status["light_code"] == "green":
        lines.append("二、雙軌共鳴 & 恩如起漲（🟢 綠燈僅供觀察，暫停追買）")
    else:
        lines.append("二、雙軌共鳴 & 恩如起漲前 5 名")
    if dual_list:
        for x in dual_list[:3]:
            lines.append(f"• [共鳴] {x['stock_id']} {x['name']}｜收 {x['close']:.1f}｜殖利率 {x['est_yield_pct']:.2f}%")
    if not lin_df.empty:
        for _, r in lin_df.head(5).iterrows():
            lines.append(f"• [波段] {r['stock_id']} {r['name']}｜收 {r['close']:.1f}｜量比 {r['vol_ratio']:.1f}x")
    elif not dual_list:
        lines.append("今日無符合條件標的")

    if not portfolio_df.empty:
        my_ids = set(portfolio_df["stock_id"])
        my_ex = [e for e in upcoming_exdiv if e["stock_id"] in my_ids and e["days_left"] <= 7]
        if my_ex:
            lines.append("")
            lines.append("三、🔔 你的庫存近 7 天即將除息")
            for e in my_ex:
                div_str = f"配 {e['cash_div']:.2f} 元" if e["cash_div"] > 0 else "配息依投信／公司公告"
                lines.append(f"• {e['stock_id']} {e['name']}｜除息日 {e['ex_date']}（{div_str}）")

    send_line_message("\n".join(lines))
    print("新版雙軌主控程式執行完成！", flush=True)


if __name__ == "__main__":
    main()
