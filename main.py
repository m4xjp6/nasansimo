import json
import os
import random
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
    scan_exdiv_radar,               # 【本次新增】匯入除息填息快打雷達
    evaluate_portfolio_for_line,
)
from report_gen import generate_public_site

TW_TZ = timezone(timedelta(hours=8))
DAILY_PARQUET = "data/tw_daily.parquet"
TAIEX_PARQUET = "data/taiex_daily.parquet"
EXDIV_HIST_PARQUET = "data/exdiv_history.parquet"
DIVIDEND_CSV = "data/dividend_meta.csv"   # 刪除後程式會自動改用歷史除息紀錄加總推算，不會報錯
LESSONS_JSON = "data/lessons.json"
HEADERS = {"User-Agent": "Mozilla/5.0"}

# 內建古風守財箴言庫（免使用者手動建立，每日自動輪播）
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


def is_stock_or_etf(sid: str) -> bool:
    """只保留 4 碼一般上市櫃個股與 00 開頭 ETF（排除大量權證與可轉債）"""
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
    try:
        return float(str(val).replace(",", "").strip())
    except (ValueError, TypeError):
        return float("nan")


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


def fetch_today_tw_market() -> tuple[str, pd.DataFrame]:
    """抓取證交所（上市）與櫃買中心（上櫃）最新交易日全市場收盤行情"""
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
    """抓取最新台股加權指數收盤"""
    raw = requests.get("https://openapi.twse.com.tw/v1/indicesReport/MI_5MINS_HIST", headers=HEADERS, timeout=30).json()
    latest = raw[-1]
    return pd.DataFrame([{"date": roc_to_ad_date(latest.get("Date", "")), "close": to_float(latest.get("ClosingIndex"))}]).dropna()


def fetch_us_markets() -> list[dict]:
    """抓取美股四大關鍵指標（那斯達克、費半、標普 500、台積電 ADR）"""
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
    """抓取證交所與櫃買中心未來 60 天（約 2 個月）內已公告之全市場除息預告"""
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
                fields = j.get("fields", [])
                data_rows = j.get("data", [])
                idx_date = next((i for i, f in enumerate(fields) if "日期" in f), 0)
                idx_sid = next((i for i, f in enumerate(fields) if "代號" in f), 1)
                idx_name = next((i for i, f in enumerate(fields) if "名稱" in f), 2)
                idx_val = next((i for i, f in enumerate(fields) if "息值" in f or "權值" in f), 5)
                for row in data_rows:
                    if len(row) <= max(idx_date, idx_sid, idx_name):
                        continue
                    sid = str(row[idx_sid]).strip()
                    if not is_stock_or_etf(sid):
                        continue
                    ex_d = roc_to_ad_date(row[idx_date])
                    if not ex_d:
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
            tpex_hist_url = (
                "https://www.tpex.org.tw/www/zh-tw/exRight/dailyQry"
                f"?startDate={roc_start}&endDate={roc_end}&response=json"
            )
            r = requests.get(tpex_hist_url, headers=HEADERS, timeout=25)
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
                    if not is_stock_or_etf(sid):
                        continue
                    ex_d = roc_to_ad_date(row[idx_date])
                    if not ex_d:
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

    # 將最新公告累積進歷史快取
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
            sid = str(r["stock_id"]).strip()
            ex_d = str(r["ex_date"])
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
    """自動加總過去 12 個月歷史除息金額推算年度股利（刪除 dividend_meta.csv 也能全自動算 ETF 殖利率）"""
    div_map = {}
    meta_rows = {}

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


def fetch_private_portfolio(sheet_url: str) -> pd.DataFrame:
    """透過 Apps Script 暗號讀取 Google 試算表私人庫存（只用於 LINE 統計，不寫入公開網頁）"""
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

    # 1. 讀取歷史檔並比對最新交易日（自動排程防休市重複推播）
    hist_df = pd.read_parquet(DAILY_PARQUET)
    hist_df["stock_id"] = hist_df["stock_id"].astype(str).str.strip()
    hist_df["date"] = hist_df["date"].astype(str)
    last_saved_date = hist_df["date"].max() if not hist_df.empty else ""

    market_date, today_df = fetch_today_tw_market()
    if market_date <= last_saved_date and not is_manual_run:
        print(f"最新交易日仍為 {market_date}，跳過排程。", flush=True)
        sys.exit(0)

    # 2. 更新大盤指數與全台股歷史日 K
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

    # 3. 計算全市場均線與量能指標
    ind_frames = []
    for sid, grp in all_df.groupby("stock_id", sort=False):
        res = compute_indicators(grp)
        res["stock_id"] = sid
        ind_frames.append(res)
    ind_df = pd.concat(ind_frames, ignore_index=True) if ind_frames else pd.DataFrame()
    latest_df = ind_df[ind_df["date"] == market_date].copy() if not ind_df.empty else pd.DataFrame()
    latest_map = latest_df.set_index("stock_id").to_dict(orient="index") if not latest_df.empty else {}

    # 4. 抓美股、守財箴言、未來 60 天除息預告、官方殖利率表與全台股 1～12 月除息底圖
    us_markets = fetch_us_markets()
    narrative = build_market_narrative(market_status, us_markets)
    daily_motto = fetch_daily_motto()
    upcoming_exdiv = fetch_upcoming_exdiv(now_tw)
    official_yield_map = fetch_official_yield_map()

    manual_div_df = pd.read_csv(DIVIDEND_CSV, dtype={"stock_id": str}) if os.path.exists(DIVIDEND_CSV) else pd.DataFrame()
    if not manual_div_df.empty:
        manual_div_df["stock_id"] = manual_div_df["stock_id"].str.strip()

    exdiv_all_months, exdiv_hist_df = refresh_and_build_exdiv_months(now_tw, upcoming_exdiv, manual_div_df)
    div_meta_df, div_map = build_auto_dividend_meta(exdiv_hist_df, now_tw, latest_map, manual_div_df)

    lessons = json.load(open(LESSONS_JSON, "r", encoding="utf-8")) if os.path.exists(LESSONS_JSON) else []

    # 5. 執行三大選股引擎 ＋ 【本次新增】除息填息快打雷達
    lin_df = scan_lin_enru_entry(latest_df)
    daxia_list = scan_daxia_all_tw(latest_map, official_yield_map, div_meta_df)
    dual_list = scan_dual_resonance(lin_df, daxia_list, latest_map)
    exdiv_radar = scan_exdiv_radar(upcoming_exdiv, latest_map, official_yield_map, div_map, market_status)

    # 6. 產出公開莫蘭迪宣紙網站（不含個人持股與暗號）
    full_sheet_url = os.environ.get("PORTFOLIO_SHEET_URL", "").strip()
    apps_script_base_url = full_sheet_url.split("?")[0] if full_sheet_url else ""

    generate_public_site(
        today_str=today_str,
        market_date=market_date,
        market_status=market_status,
        us_markets=us_markets,
        narrative=narrative,
        daily_motto=daily_motto,
        motto_pool=WEALTH_MOTTO_POOL,
        dual_list=dual_list,
        lin_df=lin_df,
        daxia_list=daxia_list,
        upcoming_exdiv=upcoming_exdiv,
        exdiv_all_months=exdiv_all_months,
        exdiv_radar=exdiv_radar,          # 【本次新增】傳給公開網站
        latest_map=latest_map,
        official_yield_map=official_yield_map,
        div_meta_df=div_meta_df,
        lessons=lessons,
        core_no_sell_ids=CORE_NO_SELL_IDS,
        apps_script_base_url=apps_script_base_url,
    )

    # ==========================================================================
    # 【本次微調】組裝確認版精簡 LINE 盤前戰情
    # 格式：標題（拿掉收盤日行）→ 庫存買賣總數 → 除息將近條列 → 共鳴起漲條列 → 大盤／結論／箴言
    # ==========================================================================
    portfolio_df = fetch_private_portfolio(full_sheet_url)
    portfolio_alerts = evaluate_portfolio_for_line(portfolio_df, latest_map, div_map, official_yield_map)

    if portfolio_df.empty:
        hold_summary = "尚未讀到試算表庫存"
    else:
        sell_cnt = sum(1 for x in portfolio_alerts if x.startswith(("🚨", "⚠️")))
        buy_cnt = sum(1 for x in portfolio_alerts if x.startswith("💎"))
        hold_summary = f"可賣出共 {sell_cnt} 支股票，可買入共 {buy_cnt} 支股票"

    # 準備「除息將近」條列（你的庫存未來 7 天內即將除息）
    ex_lines = []
    if not portfolio_df.empty:
        my_ids = set(portfolio_df["stock_id"])
        my_ex = [e for e in upcoming_exdiv if e["stock_id"] in my_ids and e["days_left"] <= 7]
        for e in my_ex:
            div_str = f"配 {e['cash_div']:.2f} 元" if e["cash_div"] > 0 else "配息依投信／公司公告"
            ex_lines.append(f"- {e['stock_id']} {e['name']}｜除息日 {e['ex_date']}（{div_str}）")

    # 準備「共鳴起漲」條列（保留收盤價與量比）
    pick_lines = []
    if dual_list:
        for x in dual_list[:3]:
            pick_lines.append(f"- [共鳴] {x['stock_id']} {x['name']}｜收 {x['close']:.1f}｜殖利率 {x['est_yield_pct']:.2f}%")
    if not lin_df.empty:
        for _, r in lin_df.head(5).iterrows():
            pick_lines.append(f"- [波段] {r['stock_id']} {r['name']}｜收 {r['close']:.1f}｜量比 {r['vol_ratio']:.1f}x")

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

    lines.extend([
        "",
        f"大盤燈號：{market_status['light_label']}",
        f"今日結論：{narrative['conclusion_title']}",
        f"守財箴言：{daily_motto['text']}",
    ])

    send_line_message("\n".join(lines))
    print("精簡條列版 LINE 戰情推播與除息雷達產出完成！", flush=True)


if __name__ == "__main__":
    main()
