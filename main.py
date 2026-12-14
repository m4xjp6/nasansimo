# -*- coding: utf-8 -*-
"""
================================================================================
Nāsaṅsimo 每日盤前自動化總指揮 (main.py)
================================================================================
【執行時機】
  由 .github/workflows/daily_monitor.yml 於台灣時間週一至週五 08:20 自動執行
  （也可在 GitHub Actions 手動點擊 Run workflow 立即測試）。

【每日工作流程】
  1. 抓取上市櫃最新交易日收盤價量與大盤指數，更新滾動歷史 parquet 檔。
  2. 計算全台股均線（5 日、20 日月線、20 週生命線）與正乖離率。
  3. 抓取盤前四風向：美股（那斯達克、道瓊、費半、標普 500、台積電 ADR）、
     VIX 恐慌指數、台指期夜盤（含日期防呆）、三大法人買賣超、官方殖利率與除息預告。
  4. 執行雙軌共鳴／恩如劍譜／大俠心法／除息填息快打雷達，並抽出推薦池 30 日迷你走勢。
  5. 透過 report_gen.py 產出純公開網站（docs/）並同步 web/ 前端正本。
  6. 透過 Apps Script 暗號讀取個人試算表，計算 5:3:2 損比紅燈與買賣總數，推播 LINE 盤前戰情。
================================================================================
"""

import json
import os
import random
import re
import sys
import time
from datetime import datetime, timezone, timedelta
import pandas as pd
import requests
import yfinance as yf

from strategies import (
    CORE_NO_SELL_IDS,
    VIX_HIGH_THRESHOLD,
    calc_market_status,
    build_market_narrative,
    compute_indicators,
    scan_lin_enru_entry,
    scan_daxia_all_tw,
    scan_dual_resonance,
    scan_exdiv_radar,
    evaluate_portfolio_for_line,
)
from report_gen import generate_public_site

# ==============================================================================
# 一、路徑與基礎常數設定
# ==============================================================================
TW_TZ = timezone(timedelta(hours=8))
DAILY_PARQUET = "data/tw_daily.parquet"
TAIEX_PARQUET = "data/taiex_daily.parquet"
EXDIV_HIST_PARQUET = "data/exdiv_history.parquet"
DIVIDEND_CSV = "data/dividend_meta.csv"   # 選配覆寫檔；刪除後會自動用歷史除息加總推算
LESSONS_JSON = "data/lessons.json"
HEADERS = {"User-Agent": "Mozilla/5.0"}

# 內建古風守財箴言庫（每日隨機抽一則顯示於首頁與 LINE 戰情）
WEALTH_MOTTO_POOL = [
    {"text": "營室築庫，貴在守恒；不追無名之漲，只納有度之財。", "source": "室宿守財心法"},
    {"text": "南斗量祿，盈虧有數；留得六分閒銀，方能靜候良機。", "source": "斗宿財庫箴言"},
    {"text": "旱則資舟，水則資車；眾人驚慌打折日，正是從容分批時。", "source": "陶朱公商訓"},
    {"text": "寧可少賺一程風浪，切莫深陷無底套牢。", "source": "林恩如紀律心法"},
    {"text": "本金如水，紀律如堤；先築好堤防，財流自然長久。", "source": "雙魚流財箴言"},
    {"text": "角木生春，萬物有時；大盤未明先藏鋒，待勢起再揚帆。", "source": "角宿順勢箴言"},
    {"text": "人棄我取，分批徐行；莫求買在最低點，只求抱得安心眠。", "source": "全息存股心法"},
    {"text": "未算勝，先算敗；每一筆出手前，先看清退路在何處。", "source": "古卷兵法理財"},
    {"text": "急行無善步，滿倉無好眠；手中有糧，心裡不慌。", "source": "宣紙守財錄"},
    {"text": "波段重勢，破線即收；存股重息，便宜緩撿，切忌混為一談。", "source": "雙軌並進箴言"},
    {"text": "財不入急門，福不降躁心；今日無好球，觀望即是贏家。", "source": "守財靜心錄"},
    {"text": "細水長流方成海，季季領息勝過朝暮追高。", "source": "娵訾聚水心法"},
    {"text": "見紅不躁，見綠不驚；按圖索驥，一切依規矩行事。", "source": "開始推理吧・守財訣"},
    {"text": "買股前先問三遍：是賺價差，還是領股息？退場規則寫好了嗎？", "source": "小白防雷三問"},
    {"text": "金雞司晨，守時守信；定期檢視庫存，勝過整日盯盤焦慮。", "source": "酉雞守律箴言"},
    {"text": "大漲不貪最後一魚尾，大跌不接半空無撐刀。", "source": "股海明鏡錄"},
    {"text": "降婁春啟，厚積薄發；好資產需要時間發酵，別急著拔苗助長。", "source": "降婁長息心法"},
    {"text": "每一次紀律停損，都是為下一回大行情保留火種。", "source": "恩如劍譜要義"},
    {"text": "除息跳空是左袋轉右袋，莫因一時缺口自亂陣腳。", "source": "領息安心訣"},
    {"text": "分散節奏勝過孤注一擲，留有餘裕方能笑看雲起雲落。", "source": "菜根譚理財意"},
    {"text": "市場七成時間在整理，學會空手等待，便贏過多數急躁人。", "source": "靜水流深錄"},
    {"text": "看得懂的錢才賺，看不懂的飆股就當路邊風景。", "source": "營室安穩訣"},
    {"text": "帳面一時紅綠如雲煙，現金流年年長大才是真底氣。", "source": "斗宿積祿心法"},
    {"text": "先顧好家中良田（核心庫存），有餘力再尋山外新苗。", "source": "守庫優先訣"},
]


# ==============================================================================
# 二、共用格式轉換小工具
# ==============================================================================
def is_stock_or_etf(sid: str) -> bool:
    """只保留 4 碼一般上市櫃個股與 00 開頭 ETF（排除權證與可轉債）"""
    if len(sid) == 4 and sid.isdigit():
        return True
    if sid.startswith("00") and 4 <= len(sid) <= 6:
        return True
    return False


def roc_to_ad_date(date_str: str) -> str:
    """將民國年或西元年字串統一轉為 YYYY-MM-DD 格式"""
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
    """安全轉小數，濾除千分位逗號與百分號"""
    try:
        return float(str(val).replace(",", "").replace("%", "").replace("+", "").strip())
    except (ValueError, TypeError):
        return float("nan")


def get_json_with_retry(
    url: str,
    params: dict | None = None,
    timeout: int = 30,
    retries: int = 3,
    delay: int = 3,
):
    """帶自動重試機制的 JSON 抓取工具（對抗台灣官方 API 偶發逾時或晚間維護）"""
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(url, params=params, headers=HEADERS, timeout=timeout)
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            last_err = e
            if attempt < retries:
                wait_s = delay * attempt
                print(f"[連線重試 {attempt}/{retries}] {url} 暫時逾時或異常（{e}），{wait_s} 秒後重試...", flush=True)
                time.sleep(wait_s)
    raise last_err


# ==============================================================================
# 三、外部資料抓取模組（台股收盤、美股＋VIX、台指期夜盤、三大法人、殖利率、除息）
# ==============================================================================
def fetch_daily_motto() -> dict:
    """隨機抽一則守財箴言，並自動連線今日詩詞抓一句古卷雅句"""
    pick = dict(random.choice(WEALTH_MOTTO_POOL))
    pick["poem"] = ""
    try:
        resp = requests.get("https://v1.jinrishici.com/one.json", headers=HEADERS, timeout=6)
        if resp.ok:
            j = resp.json()
            content = str(j.get("content", "")).strip()
            author = str(j.get("author", "")).strip()
            origin = str(j.get("origin", "")).strip()
            if content:
                suffix = f" —— {author}《{origin}》" if (author and origin) else ""
                pick["poem"] = f"{content}{suffix}"
    except Exception as e:
        print(f"線上詩詞 API 略過：{e}", flush=True)
    return pick


def fetch_today_tw_market(fallback_date: str = "") -> tuple[str, pd.DataFrame]:
    """
    抓取證交所（上市）與櫃買中心（上櫃）最新交易日全市場收盤行情。
    【防呆升級】上市與上櫃各自獨立重試 3 次；任一邊主機維護逾時不會導致整份程式當機。
    """
    tpex_raw, twse_raw = [], []
    tpex_date, twse_date = "", ""

    # 1. 上市（證交所 OpenAPI）
    try:
        twse_raw = get_json_with_retry(
            "https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL",
            timeout=35,
            retries=3,
            delay=3,
        )
        if isinstance(twse_raw, list) and twse_raw:
            twse_date = roc_to_ad_date(twse_raw[0].get("Date", ""))
    except Exception as e:
        print(f"⚠️ 上市收盤行情暫時連線失敗（略過本次上市更新）：{e}", flush=True)

    # 2. 上櫃（櫃買中心 OpenAPI）
    try:
        tpex_raw = get_json_with_retry(
            "https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes",
            timeout=35,
            retries=3,
            delay=3,
        )
        if isinstance(tpex_raw, list) and tpex_raw:
            tpex_date = roc_to_ad_date(tpex_raw[0].get("Date", ""))
    except Exception as e:
        print(f"⚠️ 上櫃收盤行情暫時連線失敗（將沿用上櫃前一日歷史快取）：{e}", flush=True)

    # 決定最新交易日（優先採用官方回傳日期；若 TWSE 無 Date 欄位則由大盤指數或備援日期補上）
    market_date = max(d for d in (tpex_date, twse_date) if d) if (tpex_date or twse_date) else ""
    if not market_date and twse_raw:
        taiex_tmp = fetch_today_taiex()
        if not taiex_tmp.empty:
            market_date = str(taiex_tmp.iloc[-1]["date"])
    if not market_date:
        market_date = fallback_date

    rows = []
    for item in (tpex_raw or []):
        sid = str(item.get("SecuritiesCompanyCode", "")).strip()
        if not is_stock_or_etf(sid):
            continue
        rows.append({
            "stock_id": sid,
            "name": str(item.get("CompanyName", sid)).strip(),
            "date": tpex_date or market_date,
            "open": to_float(item.get("Open")),
            "high": to_float(item.get("High")),
            "low": to_float(item.get("Low")),
            "close": to_float(item.get("Close")),
            "volume": to_float(item.get("TradingShares")),
        })

    for item in (twse_raw or []):
        sid = str(item.get("Code", "")).strip()
        if not is_stock_or_etf(sid):
            continue
        rows.append({
            "stock_id": sid,
            "name": str(item.get("Name", sid)).strip(),
            "date": twse_date or market_date,
            "open": to_float(item.get("OpeningPrice")),
            "high": to_float(item.get("HighestPrice")),
            "low": to_float(item.get("LowestPrice")),
            "close": to_float(item.get("ClosingPrice")),
            "volume": to_float(item.get("TradeVolume")),
        })

    if not rows:
        return market_date, pd.DataFrame(columns=["stock_id", "name", "date", "open", "high", "low", "close", "volume"])
    return market_date, pd.DataFrame(rows).dropna(subset=["close", "volume"])


def fetch_institutional_map(market_date: str) -> dict:
    """
    【新增】抓取最新交易日全市場「三大法人買賣超」（上市 T86 ＋ 上櫃 OpenAPI）。
    回傳格式：{ "2330": {"f": 外資買賣超張數, "t": 投信買賣超張數}, ... }
    任何單邊 API 逾時都會安全略過，絕不影響主流程。
    """
    insti_map = {}

    # 1. 上市（證交所 T86 個股三大法人買賣超，單位：股 -> 除以 1000 換算成張）
    try:
        ymd = market_date.replace("-", "")
        r = requests.get(
            "https://www.twse.com.tw/rwd/zh/fund/T86",
            params={"date": ymd, "selectType": "ALLBUT0999", "response": "json"},
            headers=HEADERS,
            timeout=25,
        )
        if r.ok:
            j = r.json()
            fields = [str(f).replace("\n", "").strip() for f in (j.get("fields") or [])]
            data_rows = j.get("data") or []
            if fields and data_rows:
                idx_sid = next((i for i, f in enumerate(fields) if "證券代號" in f or "代號" in f), 0)
                idx_f_main = next((i for i, f in enumerate(fields) if "外陸資買賣超股數" in f), -1)
                idx_f_dlr = next((i for i, f in enumerate(fields) if "外資自營商買賣超股數" in f), -1)
                if idx_f_main < 0:
                    idx_f_main = next((i for i, f in enumerate(fields) if "外資" in f and "買賣超" in f), -1)
                idx_trust = next((i for i, f in enumerate(fields) if "投信買賣超股數" in f or ("投信" in f and "買賣超" in f)), -1)

                for row in data_rows:
                    if len(row) <= idx_sid:
                        continue
                    sid = str(row[idx_sid]).strip()
                    if not is_stock_or_etf(sid):
                        continue
                    f_shares = 0.0
                    if 0 <= idx_f_main < len(row):
                        v = to_float(row[idx_f_main])
                        if pd.notna(v):
                            f_shares += v
                    if 0 <= idx_f_dlr < len(row):
                        v = to_float(row[idx_f_dlr])
                        if pd.notna(v):
                            f_shares += v
                    t_shares = 0.0
                    if 0 <= idx_trust < len(row):
                        v = to_float(row[idx_trust])
                        if pd.notna(v):
                            t_shares = v

                    f_lots, t_lots = int(round(f_shares / 1000.0)), int(round(t_shares / 1000.0))
                    if f_lots != 0 or t_lots != 0:
                        insti_map[sid] = {"f": f_lots, "t": t_lots}
    except Exception as e:
        print(f"上市三大法人 T86 略過：{e}", flush=True)

    # 2. 上櫃（櫃買中心 OpenAPI 個股三大法人買賣超，動態匹配欄位名稱以防官方微調大小寫）
    try:
        r = requests.get(
            "https://www.tpex.org.tw/openapi/v1/tpex_3insti_daily_trading",
            headers=HEADERS,
            timeout=25,
        )
        if r.ok:
            rows_tpex = r.json()
            if isinstance(rows_tpex, list) and rows_tpex:
                sample_keys = list(rows_tpex[0].keys())
                k_sid = next((k for k in sample_keys if k in ("SecuritiesCompanyCode", "Code") or "code" in k.lower()), None)
                # 優先找外資及陸資買賣超合計，其次找一般外資買賣超
                k_f = next(
                    (k for k in sample_keys if "foreign" in k.lower() and ("net" in k.lower() or "diff" in k.lower()) and "dealer" not in k.lower()),
                    next((k for k in sample_keys if "外資" in k and "買賣超" in k), None),
                )
                k_t = next(
                    (k for k in sample_keys if "trust" in k.lower() and ("net" in k.lower() or "diff" in k.lower())),
                    next((k for k in sample_keys if "投信" in k and "買賣超" in k), None),
                )

                if k_sid:
                    for item in rows_tpex:
                        sid = str(item.get(k_sid, "")).strip()
                        if not is_stock_or_etf(sid):
                            continue
                        f_v = to_float(item.get(k_f, 0)) if k_f else 0.0
                        t_v = to_float(item.get(k_t, 0)) if k_t else 0.0
                        f_lots = int(round((f_v if pd.notna(f_v) else 0.0) / 1000.0))
                        t_lots = int(round((t_v if pd.notna(t_v) else 0.0) / 1000.0))
                        if f_lots != 0 or t_lots != 0:
                            insti_map[sid] = {"f": f_lots, "t": t_lots}
    except Exception as e:
        print(f"上櫃三大法人略過：{e}", flush=True)

    print(f"三大法人籌碼整理完成：共 {len(insti_map)} 檔有效資料", flush=True)
    return insti_map


def fetch_official_yield_map() -> dict:
    """抓取證交所與櫃買中心官方本益比／殖利率總表（供大俠與除息雷達自動掃描）"""
    ymap = {}
    try:
        r = requests.get("https://openapi.twse.com.tw/v1/exchangeReport/BWIBBU_ALL", headers=HEADERS, timeout=25)
        if r.ok:
            for x in r.json():
                sid = str(x.get("Code", "")).strip()
                if not is_stock_or_etf(sid):
                    continue
                y, pe = to_float(x.get("DividendYield")), to_float(x.get("PEratio"))
                if pd.notna(y) and y > 0:
                    ymap[sid] = {"yield_pct": y, "pe": pe if pd.notna(pe) else 0.0}
    except Exception as e:
        print(f"上市官方殖利率表略過：{e}", flush=True)

    try:
        r = requests.get("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_peratio_analysis", headers=HEADERS, timeout=25)
        if r.ok:
            for x in r.json():
                sid = str(x.get("SecuritiesCompanyCode", "")).strip()
                if not is_stock_or_etf(sid):
                    continue
                y, pe = to_float(x.get("YieldRatio")), to_float(x.get("PriceEarningRatio"))
                if pd.notna(y) and y > 0:
                    ymap[sid] = {"yield_pct": y, "pe": pe if pd.notna(pe) else 0.0}
    except Exception as e:
        print(f"上櫃官方殖利率表略過：{e}", flush=True)
    return ymap


def fetch_today_taiex() -> pd.DataFrame:
    """抓取最新台股加權指數收盤（含 3 次重試與異常防呆）"""
    try:
        raw = get_json_with_retry(
            "https://openapi.twse.com.tw/v1/indicesReport/MI_5MINS_HIST",
            timeout=30,
            retries=3,
            delay=3,
        )
        if not isinstance(raw, list) or not raw:
            return pd.DataFrame(columns=["date", "close"])
        latest = raw[-1]
        return pd.DataFrame([{"date": roc_to_ad_date(latest.get("Date", "")), "close": to_float(latest.get("ClosingIndex"))}]).dropna()
    except Exception as e:
        print(f"⚠️ 加權指數即時抓取略過（沿用歷史紀錄）：{e}", flush=True)
        return pd.DataFrame(columns=["date", "close"])


def fetch_us_markets() -> list[dict]:
    """
    抓取盤前美股 5 大風向球 ＋ VIX 恐慌指數：
      - IXIC (那斯達克)、DJI (道瓊)、SOX (費半)、GSPC (標普 500)、TSM (台積電 ADR)
      - VIX  (恐慌指數：> 20 波動放大、< 20 相對穩定)
    """
    targets = [
        ("IXIC", "^IXIC", "那斯達克 NASDAQ"),
        ("DJI", "^DJI", "道瓊工業 DJI"),
        ("SOX", "^SOX", "費城半導體 SOX"),
        ("GSPC", "^GSPC", "標普 500 S&P500"),
        ("TSM", "TSM", "台積電 ADR"),
        ("VIX", "^VIX", "VIX 恐慌指數"),
    ]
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


def fetch_taifex_night(now_tw: datetime) -> dict:
    """
    【新增】抓取期交所 OpenAPI「台指期（TX）近月夜盤（盤後時段）」收盤與漲跌。
    內建日期防呆（僅採信近 5 天內資料）與外部查核備援連結，抓不到時絕不報錯。
    """
    fallback = {
        "ok": False,
        "label": "台指期夜盤（近月）",
        "check_url": "https://www.wantgoo.com/futures/wtx&",
        "taifex_url": "https://mis.taifex.com.tw/futures/AfterHoursSession/EquityIndices/FuturesDomestic/",
    }
    try:
        r = requests.get("https://openapi.taifex.com.tw/v1/DailyMarketReportFut", headers=HEADERS, timeout=25)
        if not r.ok:
            return fallback
        rows = r.json()
        if not isinstance(rows, list) or not rows:
            return fallback

        # 篩選出近月單式台指期（Contract == TX，排除價差單 "/"）的盤後（夜盤）交易列
        night_rows = []
        for x in rows:
            if str(x.get("Contract", "")).strip() != "TX":
                continue
            month_str = str(x.get("ContractMonth(Week)", "")).strip()
            if not month_str or "/" in month_str:
                continue
            sess = str(x.get("TradingSession", "")).strip()
            if "盤後" not in sess and "after" not in sess.lower():
                continue
            last_p = to_float(x.get("Last", x.get("Close")))
            if pd.isna(last_p) or last_p <= 0:
                continue
            night_rows.append((month_str, x, last_p))

        if not night_rows:
            return fallback

        # 依到期月份排序，取最近月合約
        night_rows.sort(key=lambda t: t[0])
        contract_month, best, last_p = night_rows[0]

        trade_date = roc_to_ad_date(best.get("Date", ""))
        if trade_date:
            try:
                d_obj = datetime.strptime(trade_date, "%Y-%m-%d").date()
                if abs((now_tw.date() - d_obj).days) > 5:
                    return fallback
            except ValueError:
                pass

        chg = to_float(best.get("Change"))
        chg_pct = to_float(best.get("%", best.get("ChangePct")))
        if pd.isna(chg):
            open_p = to_float(best.get("Open"))
            chg = (last_p - open_p) if pd.notna(open_p) else 0.0
        if pd.isna(chg_pct):
            prev_p = last_p - chg
            chg_pct = (chg / prev_p * 100.0) if prev_p > 0 else 0.0

        return {
            **fallback,
            "ok": True,
            "date": trade_date[5:] if len(trade_date) >= 10 else "",
            "contract": f"TX {contract_month}",
            "close": round(last_p, 0),
            "change": round(chg, 0),
            "change_pct": round(chg_pct, 2),
        }
    except Exception as e:
        print(f"台指期夜盤 OpenAPI 略過（改顯示外部捷徑）：{e}", flush=True)
        return fallback


def fetch_upcoming_exdiv(today_dt: datetime) -> list[dict]:
    """抓取證交所與櫃買中心未來 60 天內已公告之全市場除息預告"""
    events, seen = [], set()

    def add_event(sid: str, name: str, ex_date: str, cash_div: float):
        if not sid or not ex_date or not is_stock_or_etf(sid):
            return
        try:
            d = datetime.strptime(ex_date, "%Y-%m-%d").replace(tzinfo=TW_TZ)
        except ValueError:
            return
        days_left = (d.date() - today_dt.date()).days
        if days_left < 0 or days_left > 60 or (sid, ex_date) in seen:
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


def refresh_and_build_exdiv_months(
    now_tw: datetime,
    upcoming_exdiv: list[dict],
    manual_div_df: pd.DataFrame,
) -> tuple[list[dict], pd.DataFrame]:
    """自動維護全台股 1～12 月除息慣例底圖（每 30 天自動翻新並快取於 data/exdiv_history.parquet）"""
    today_str = now_tw.strftime("%Y-%m-%d")
    need_refresh = True
    hist_df = pd.DataFrame(columns=["stock_id", "name", "ex_date", "cash_div", "fetched_at"])

    if os.path.exists(EXDIV_HIST_PARQUET):
        try:
            hist_df = pd.read_parquet(EXDIV_HIST_PARQUET)
            if not hist_df.empty and "fetched_at" in hist_df.columns:
                last_dt = datetime.strptime(str(hist_df["fetched_at"].max()), "%Y-%m-%d").date()
                if (now_tw.date() - last_dt).days < 30:
                    need_refresh = False
        except Exception:
            need_refresh = True

    new_rows = []
    if need_refresh:
        start_dt = now_tw - timedelta(days=365)
        try:
            url = (
                "https://www.twse.com.tw/rwd/zh/exRight/TWT49U"
                f"?startDate={start_dt.strftime('%Y%m%d')}&endDate={now_tw.strftime('%Y%m%d')}&response=json"
            )
            r = requests.get(url, headers=HEADERS, timeout=30)
            if r.ok:
                j = r.json()
                fields, data_rows = j.get("fields", []), j.get("data", [])
                idx_date = next((i for i, f in enumerate(fields) if "日期" in f), 0)
                idx_sid = next((i for i, f in enumerate(fields) if "代號" in f), 1)
                idx_name = next((i for i, f in enumerate(fields) if "名稱" in f), 2)
                idx_val = next((i for i, f in enumerate(fields) if "息值" in f or "權值" in f), 5)
                for row in data_rows:
                    if len(row) <= max(idx_date, idx_sid, idx_name):
                        continue
                    sid = str(row[idx_sid]).strip()
                    ex_d = roc_to_ad_date(row[idx_date])
                    if not is_stock_or_etf(sid) or not ex_d:
                        continue
                    val = to_float(row[idx_val]) if len(row) > idx_val else 0.0
                    new_rows.append({
                        "stock_id": sid,
                        "name": str(row[idx_name]).strip(),
                        "ex_date": ex_d,
                        "cash_div": round(val, 4) if (pd.notna(val) and val > 0) else 0.0,
                        "fetched_at": today_str,
                    })
        except Exception as e:
            print(f"上市歷史除息略過：{e}", flush=True)

        try:
            roc_start = f"{start_dt.year - 1911}/{start_dt.strftime('%m/%d')}"
            roc_end = f"{now_tw.year - 1911}/{now_tw.strftime('%m/%d')}"
            r = requests.get(
                f"https://www.tpex.org.tw/www/zh-tw/exRight/dailyQry?startDate={roc_start}&endDate={roc_end}&response=json",
                headers=HEADERS,
                timeout=25,
            )
            if r.ok:
                j = r.json()
                tables = j.get("tables", [])
                rows_src = tables[0].get("data", []) if tables else j.get("aaData", [])
                fields = tables[0].get("fields", []) if tables else []
                idx_date = next((i for i, f in enumerate(fields) if "日期" in f), 0)
                idx_sid = next((i for i, f in enumerate(fields) if "代號" in f), 1)
                idx_name = next((i for i, f in enumerate(fields) if "名稱" in f), 2)
                idx_val = next((i for i, f in enumerate(fields) if "現金" in f or "息值" in f), 7)
                for row in rows_src:
                    if len(row) <= max(idx_date, idx_sid, idx_name):
                        continue
                    sid = str(row[idx_sid]).strip()
                    ex_d = roc_to_ad_date(row[idx_date])
                    if not is_stock_or_etf(sid) or not ex_d:
                        continue
                    val = to_float(row[idx_val]) if len(row) > idx_val else 0.0
                    new_rows.append({
                        "stock_id": sid,
                        "name": str(row[idx_name]).strip(),
                        "ex_date": ex_d,
                        "cash_div": round(val, 4) if (pd.notna(val) and val > 0) else 0.0,
                        "fetched_at": today_str,
                    })
        except Exception as e:
            print(f"上櫃歷史除息略過：{e}", flush=True)

    for u in upcoming_exdiv:
        new_rows.append({
            "stock_id": u["stock_id"],
            "name": u["name"],
            "ex_date": u["ex_date"],
            "cash_div": u["cash_div"],
            "fetched_at": today_str,
        })

    if new_rows:
        merged = (
            pd.concat([hist_df, pd.DataFrame(new_rows)], ignore_index=True)
            .drop_duplicates(subset=["stock_id", "ex_date"], keep="last")
            .sort_values(["stock_id", "ex_date"])
        )
        cutoff = (now_tw - timedelta(days=490)).strftime("%Y-%m-%d")
        merged = merged[merged["ex_date"] >= cutoff].copy()
        merged.to_parquet(EXDIV_HIST_PARQUET, index=False)
        hist_df = merged

    agg = {}
    if not hist_df.empty:
        for _, r in hist_df.iterrows():
            sid, ex_d = str(r["stock_id"]).strip(), str(r["ex_date"])
            if len(ex_d) < 7:
                continue
            m = int(ex_d[5:7])
            if sid not in agg:
                agg[sid] = {"sid": sid, "n": str(r["name"]).strip(), "months": set(), "d": 0.0}
            agg[sid]["months"].add(m)
            if pd.notna(r["cash_div"]) and float(r["cash_div"]) > 0:
                agg[sid]["d"] = round(float(r["cash_div"]), 2)

    if manual_div_df is not None and not manual_div_df.empty:
        for _, r in manual_div_df.iterrows():
            sid = str(r["stock_id"]).strip()
            ms = [int(x) for x in str(r.get("pay_months", "")).split(";") if x.strip().isdigit()]
            if sid not in agg:
                agg[sid] = {"sid": sid, "n": str(r.get("name", sid)).strip(), "months": set(), "d": 0.0}
            for m in ms:
                if 1 <= m <= 12:
                    agg[sid]["months"].add(m)
            est_div = float(r.get("est_dividend", 0) or 0)
            if est_div > 0 and ms:
                agg[sid]["d"] = round(est_div / len(ms), 2)

    result = [
        {"sid": v["sid"], "n": v["n"], "m": ";".join(str(x) for x in sorted(v["months"])), "d": v["d"]}
        for v in agg.values()
        if v["months"]
    ]
    result.sort(key=lambda x: x["sid"])
    return result, hist_df


def build_auto_dividend_meta(
    exdiv_hist_df: pd.DataFrame,
    now_tw: datetime,
    latest_map: dict,
    manual_div_df: pd.DataFrame,
) -> tuple[pd.DataFrame, dict]:
    """自動加總過去 12 個月歷史除息推算年度股利（刪除 dividend_meta.csv 也能運作）"""
    div_map, meta_rows = {}, {}

    if exdiv_hist_df is not None and not exdiv_hist_df.empty:
        cutoff_1y = (now_tw - timedelta(days=365)).strftime("%Y-%m-%d")
        today_str = now_tw.strftime("%Y-%m-%d")
        recent = exdiv_hist_df[
            (exdiv_hist_df["ex_date"] >= cutoff_1y) & (exdiv_hist_df["ex_date"] <= today_str)
        ].copy()

        for sid, grp in recent.groupby("stock_id"):
            sid = str(sid).strip()
            valid = grp[pd.to_numeric(grp["cash_div"], errors="coerce").fillna(0) > 0]
            if valid.empty:
                continue
            annual_div = round(float(valid["cash_div"].sum()), 4)
            if annual_div <= 0:
                continue
            div_map[sid] = annual_div

            info = latest_map.get(sid)
            vol_ma5 = float(info.get("vol_ma5", 0) or 0) if info else 0.0
            if sid in CORE_NO_SELL_IDS or (sid.startswith("00") and vol_ma5 >= 500_000):
                months = sorted({int(str(d)[5:7]) for d in valid["ex_date"] if len(str(d)) >= 7})
                n_m = len(months)
                freq = "月配" if n_m >= 10 else ("季配" if n_m >= 4 else ("半年配" if n_m == 2 else "年配"))
                meta_rows[sid] = {
                    "stock_id": sid,
                    "name": str(info.get("name", valid["name"].iloc[-1])) if info else str(valid["name"].iloc[-1]),
                    "est_dividend": round(annual_div, 2),
                    "freq": freq,
                    "pay_months": ";".join(str(m) for m in months),
                }

    if manual_div_df is not None and not manual_div_df.empty:
        for _, r in manual_div_df.iterrows():
            sid = str(r["stock_id"]).strip()
            est_div = float(r.get("est_dividend", 0) or 0)
            if est_div > 0:
                div_map[sid] = est_div
            meta_rows[sid] = {
                "stock_id": sid,
                "name": str(r.get("name", sid)).strip(),
                "est_dividend": round(est_div, 2),
                "freq": str(r.get("freq", "年配") or "年配").strip(),
                "pay_months": str(r.get("pay_months", "") or "").strip(),
            }

    merged_df = pd.DataFrame(list(meta_rows.values())) if meta_rows else pd.DataFrame(
        columns=["stock_id", "name", "est_dividend", "freq", "pay_months"]
    )
    return merged_df, div_map


def build_mini_charts(ind_df: pd.DataFrame, target_ids: set[str], days: int = 30) -> dict:
    """
    【新增】僅針對分頁 2 推薦選股池（雙軌／恩如／大俠／除息雷達）抽出近 30 個交易日收盤與月線點位，
    讓手機網頁可以點開卡片原地看迷你走勢圖，同時保持 data.json 體積輕巧。
    """
    charts = {}
    if ind_df is None or ind_df.empty or not target_ids:
        return charts
    sub = ind_df[ind_df["stock_id"].isin(target_ids)]
    for sid, grp in sub.groupby("stock_id", sort=False):
        tail = grp.sort_values("date").tail(days)
        pts = []
        for _, r in tail.iterrows():
            c = r.get("close")
            if pd.isna(c):
                continue
            m20 = r.get("ma20_d")
            pts.append({
                "d": str(r["date"])[5:],
                "c": round(float(c), 2),
                "m": round(float(m20), 2) if pd.notna(m20) else None,
            })
        if len(pts) >= 5:
            charts[str(sid)] = pts
    return charts


# ==============================================================================
# 四、私密試算表讀取與 LINE 推播
# ==============================================================================
def fetch_private_portfolio(sheet_url: str) -> pd.DataFrame:
    """透過 Apps Script 暗號讀取 Google 試算表私人庫存（僅用於 LINE 統計，不寫入公開網頁）"""
    if not sheet_url:
        return pd.DataFrame()
    try:
        data = requests.get(sheet_url, headers=HEADERS, timeout=25).json()
        if not data.get("ok"):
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
        print("[LINE 略過] 尚未設定 LINE_CHANNEL_ACCESS_TOKEN 或 LINE_USER_ID。", flush=True)
        return
    resp = requests.post(
        "https://api.line.me/v2/bot/message/push",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {token}"},
        json={"to": user_id, "messages": [{"type": "text", "text": text[:4900]}]},
        timeout=20,
    )
    resp.raise_for_status()


# ==============================================================================
# 五、主程式流程
# ==============================================================================
def main():
    now_tw = datetime.now(TW_TZ)
    today_str = now_tw.strftime("%Y-%m-%d")
    is_manual_run = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"

    # 1. 讀取歷史檔並比對最新交易日（自動排程防休市重複推播）
    hist_df = pd.read_parquet(DAILY_PARQUET)
    hist_df["stock_id"] = hist_df["stock_id"].astype(str).str.strip()
    hist_df["date"] = hist_df["date"].astype(str)
    last_saved_date = hist_df["date"].max() if not hist_df.empty else ""

    market_date, today_df = fetch_today_tw_market(fallback_date=last_saved_date)
    if today_df.empty:
        if is_manual_run and last_saved_date:
            print(f"⚠️ 上市櫃官方伺服器暫時維護中，手動測試模式將沿用最新歷史交易日（{last_saved_date}）同步新版網頁！", flush=True)
            market_date = last_saved_date
        else:
            raise RuntimeError("上市與上櫃官方行情 API 皆暫時逾時無回應，待下次排程再試。")

    if market_date <= last_saved_date and not is_manual_run:
        print(f"最新交易日仍為 {market_date}，跳過排程。", flush=True)
        sys.exit(0)

    # 2. 更新大盤指數與全台股歷史日 K
    taiex_hist = pd.read_parquet(TAIEX_PARQUET)
    taiex_hist["date"] = taiex_hist["date"].astype(str)
    taiex_today = fetch_today_taiex()
    taiex_all = (
        pd.concat([taiex_hist, taiex_today], ignore_index=True)
        .drop_duplicates(subset=["date"], keep="last")
        .sort_values("date")
    )
    taiex_all.to_parquet(TAIEX_PARQUET, index=False)
    market_status = calc_market_status(taiex_all)

    all_df = (
        pd.concat([hist_df, today_df], ignore_index=True)
        .drop_duplicates(subset=["stock_id", "date"], keep="last")
        .sort_values(["stock_id", "date"])
    ) if not today_df.empty else hist_df.copy()
    unique_dates = sorted(all_df["date"].unique())
    if len(unique_dates) > 240:
        all_df = all_df[all_df["date"] >= unique_dates[-240]].copy()
    all_df.to_parquet(DAILY_PARQUET, index=False)

    # 3. 計算全市場 5 日線／20 日月線／20 週線／正乖離與均量指標
    ind_frames = []
    for sid, grp in all_df.groupby("stock_id", sort=False):
        res = compute_indicators(grp)
        res["stock_id"] = sid
        ind_frames.append(res)
    ind_df = pd.concat(ind_frames, ignore_index=True) if ind_frames else pd.DataFrame()

    # 波段起漲掃描僅看今日最新交易日；但全市場快照 latest_map 取每檔最新一筆，確保單邊逾時也不會漏掉上櫃持股（如 6865）
    latest_df = ind_df[ind_df["date"] == market_date].copy() if not ind_df.empty else pd.DataFrame()
    latest_per_stock = (
        ind_df.sort_values("date").groupby("stock_id", as_index=False).last()
        if not ind_df.empty else pd.DataFrame()
    )
    latest_map = latest_per_stock.set_index("stock_id").to_dict(orient="index") if not latest_per_stock.empty else {}

    # 4. 抓盤前四風向（美股＋道瓊＋VIX、台指期夜盤）、三大法人、除息與官方殖利率
    us_markets = fetch_us_markets()
    taifex_night = fetch_taifex_night(now_tw)
    narrative = build_market_narrative(market_status, us_markets, taifex_night)
    daily_motto = fetch_daily_motto()
    upcoming_exdiv = fetch_upcoming_exdiv(now_tw)
    official_yield_map = fetch_official_yield_map()
    insti_map = fetch_institutional_map(market_date)

    manual_div_df = pd.read_csv(DIVIDEND_CSV, dtype={"stock_id": str}) if os.path.exists(DIVIDEND_CSV) else pd.DataFrame()
    if not manual_div_df.empty:
        manual_div_df["stock_id"] = manual_div_df["stock_id"].str.strip()

    exdiv_all_months, exdiv_hist_df = refresh_and_build_exdiv_months(now_tw, upcoming_exdiv, manual_div_df)
    div_meta_df, div_map = build_auto_dividend_meta(exdiv_hist_df, now_tw, latest_map, manual_div_df)
    lessons = json.load(open(LESSONS_JSON, "r", encoding="utf-8")) if os.path.exists(LESSONS_JSON) else []

    # 5. 執行選股引擎與除息雷達，並抽出推薦池近 30 日迷你走勢
    lin_df = scan_lin_enru_entry(latest_df)
    daxia_list = scan_daxia_all_tw(latest_map, official_yield_map, div_meta_df)
    dual_list = scan_dual_resonance(lin_df, daxia_list, latest_map)
    exdiv_radar = scan_exdiv_radar(upcoming_exdiv, latest_map, official_yield_map, div_map, market_status)

    featured_ids = set()
    for lst in (dual_list, daxia_list, exdiv_radar):
        for item in lst:
            featured_ids.add(str(item["stock_id"]))
    if lin_df is not None and not lin_df.empty:
        featured_ids.update(lin_df["stock_id"].astype(str).tolist())
    mini_charts = build_mini_charts(ind_df, featured_ids, days=30)

    # 6. 產出公開莫蘭迪宣紙網站（不含個人持股與暗號）
    full_sheet_url = os.environ.get("PORTFOLIO_SHEET_URL", "").strip()
    apps_script_base_url = full_sheet_url.split("?")[0] if full_sheet_url else ""

    generate_public_site(
        today_str=today_str,
        market_date=market_date,
        market_status=market_status,
        us_markets=us_markets,
        taifex_night=taifex_night,
        narrative=narrative,
        daily_motto=daily_motto,
        motto_pool=WEALTH_MOTTO_POOL,
        dual_list=dual_list,
        lin_df=lin_df,
        daxia_list=daxia_list,
        upcoming_exdiv=upcoming_exdiv,
        exdiv_all_months=exdiv_all_months,
        exdiv_radar=exdiv_radar,
        latest_map=latest_map,
        official_yield_map=official_yield_map,
        insti_map=insti_map,
        mini_charts=mini_charts,
        div_meta_df=div_meta_df,
        lessons=lessons,
        core_no_sell_ids=CORE_NO_SELL_IDS,
        apps_script_base_url=apps_script_base_url,
    )

    # 7. 組裝精簡版 LINE 盤前戰情（已納入 🔴 損比紅燈與 🔥 乖離過熱計數，並附 VIX／夜盤速覽）
    portfolio_df = fetch_private_portfolio(full_sheet_url)
    portfolio_alerts = evaluate_portfolio_for_line(portfolio_df, latest_map, div_map, official_yield_map)

    if portfolio_df.empty:
        hold_summary = "尚未讀到試算表庫存"
    else:
        red_cnt = sum(1 for x in portfolio_alerts if x.startswith("🔴"))
        sell_cnt = sum(1 for x in portfolio_alerts if x.startswith(("🔴", "🚨", "⚠️", "🔥")))
        buy_cnt = sum(1 for x in portfolio_alerts if x.startswith("💎"))
        red_note = f"（含 🔴 紅燈 {red_cnt} 支）" if red_cnt > 0 else ""
        hold_summary = f"可賣出共 {sell_cnt} 支{red_note}，可買入共 {buy_cnt} 支"

    # 盤前風向單行速覽（VIX 恐慌指數 ＋ 台指期夜盤）
    wind_parts = []
    vix_item = next((m for m in us_markets if m.get("key") == "VIX" and m.get("ok")), None)
    if vix_item:
        v_val = float(vix_item["close"])
        v_tag = "⚠️ 波動大" if v_val >= VIX_HIGH_THRESHOLD else "平穩"
        wind_parts.append(f"VIX {v_val:.1f}（{v_tag}）")
    if taifex_night.get("ok"):
        n_chg = float(taifex_night["change"])
        n_ico = "🔴" if n_chg > 0 else ("🟢" if n_chg < 0 else "⚪")
        wind_parts.append(f"夜盤 {n_ico} {n_chg:+.0f} 點")

    # 庫存未來 7 天即將除息提醒
    ex_lines = []
    if not portfolio_df.empty:
        my_ids = set(portfolio_df["stock_id"])
        my_ex = [e for e in upcoming_exdiv if e["stock_id"] in my_ids and e["days_left"] <= 7]
        for e in my_ex:
            div_str = f"配 {e['cash_div']:.2f} 元" if e["cash_div"] > 0 else "配息依投信／公司公告"
            ex_lines.append(f"- {e['stock_id']} {e['name']}｜除息日 {e['ex_date']}（{div_str}）")

    # 共鳴與波段起漲精選條列
    pick_lines = []
    if dual_list:
        for x in dual_list[:3]:
            pick_lines.append(f"- [共鳴] {x['stock_id']} {x['name']}｜收 {x['close']:.1f}｜殖利率 {x['est_yield_pct']:.2f}%")
    if lin_df is not None and not lin_df.empty:
        for _, r in lin_df.head(5).iterrows():
            hot_tag = " 🔥偏熱" if bool(r.get("is_overheated", False)) else ""
            pick_lines.append(f"- [波段] {r['stock_id']} {r['name']}｜收 {r['close']:.1f}｜量比 {r['vol_ratio']:.1f}x{hot_tag}")

    lines = [
        f"🕯️ 【Nāsaṅsimo 盤前戰情 {today_str}】",
        "",
        f"庫存健檢：{hold_summary}",
        "",
    ]
    if ex_lines:
        lines.append("除息將近：")
        lines.extend(ex_lines)
    else:
        lines.append("除息將近：無")

    lines.append("")
    if pick_lines:
        header_pick = "共鳴起漲：（🟢 綠燈僅供觀察，暫停追買）" if market_status["light_code"] == "green" else "共鳴起漲："
        lines.append(header_pick)
        lines.extend(pick_lines)
    else:
        lines.append("共鳴起漲：無")

    lines.append("")
    if wind_parts:
        lines.append("盤前風向：" + " ｜ ".join(wind_parts))
    lines.extend([
        f"大盤燈號：{market_status['light_label']}",
        f"今日結論：{narrative['conclusion_title']}",
        f"守財箴言：{daily_motto['text']}",
    ])

    send_line_message("\n".join(lines))
    print("盤前戰情推播與公開網站更新完成！", flush=True)


if __name__ == "__main__":
    main()
