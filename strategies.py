# -*- coding: utf-8 -*-
"""
================================================================================
Nāsaṅsimo 策略核心大腦 (strategies.py)
================================================================================
【檔案用途】
  統一管理台股大盤判讀、美股／VIX／台指期夜盤白話翻譯、三大選股引擎、
  除息填息快打雷達，以及 5：3：2 三策略標籤庫存健檢（供網頁與 LINE 共用）。

【日後想調整參數，改最上方「集中參數設定區」即可，不需翻動底下演算法】
================================================================================
"""

import pandas as pd

# ==============================================================================
# 一、集中參數設定區（想調整策略寬鬆度，改這裡就全部同步）
# ==============================================================================

# 1. 核心保護名單（單一來源：網頁版與 LINE 推播共用）
#    寫在這裡的代號若未特別標記「預計退場／觀察追蹤」，預設歸為「穩健領息（核心不賣）」
CORE_NO_SELL_IDS = {"0050", "0056", "00878", "00919"}

# 2. 五種試算表 strategy 標籤的預設硬停損紅燈（負數小數；None 代表不設機械停損）
STRATEGY_RULES = {
    "穩健領息": {
        "default_stop": None,   # 核心底倉不砍低點
        "review_loss": -0.15,   # 虧損達 -15% 提醒重檢營收與配息體質
        "desc": "50% 核心不賣｜看體質不看短線波動",
    },
    "價值拉回": {
        "default_stop": -0.10,  # 預設 -10% 紅燈停損
        "review_loss": None,
        "desc": "30% 穩健衛星｜破月線先緩衝觀察，破 20 週線或達 -10% 出場",
    },
    "強勢波段": {
        "default_stop": -0.08,  # 預設 -8% 紅燈停損
        "review_loss": None,
        "desc": "20% 進攻衛星｜破月線與達 -8% 先到先執行，絕不凹成存股",
    },
    "預計退場": {
        "default_stop": -0.08,  # 已決定退場，達 -8% 優先出清
        "review_loss": None,
        "desc": "不再加碼｜逢高或破月線分批出清",
    },
    "觀察追蹤": {
        "default_stop": None,   # 尚未買進的自選追蹤清單（股數可填 0、均價填目標買價）
        "review_loss": None,
        "desc": "自選觀察清單｜到目標價或落入便宜區即時提醒",
    },
}

# 3. 常用風控門檻
VIX_HIGH_THRESHOLD = 20.0       # VIX 恐慌指數警戒線（>= 20 代表今日波動偏大）
OVERHEAT_BIAS20_PCT = 15.0      # 選股清單正乖離過熱提示門檻（高出 20 日線 >= 15%）
SWING_OVERHEAT_BIAS20 = 20.0    # 波段持股極度過熱門檻（高出 20 日線 >= 20% 提醒改盯 5 日線）
PROFIT_TRAIL_PCT = 0.15         # 獲利達 +15% 啟動移動停利提醒
DEFAULT_YIELD_BUY = 0.055       # 預設大俠便宜區殖利率門檻（5.5%）
DEFAULT_YIELD_SELL = 0.035      # 預設大俠偏貴調節殖利率門檻（3.5%）


# ==============================================================================
# 二、共用防呆工具函式（策略標籤歸一化、停損比例容錯解析）
# ==============================================================================

def normalize_strategy(raw_strat: str, sid: str) -> str:
    """
    將 Google 試算表 strategy 欄統一對應為 5 種標準標籤，並完全相容舊寫法：
      - 「穩健領息／領息／核心不賣／核心存股／核心／存股」 -> 穩健領息
      - 「價值拉回／拉回／價值／價值型」                 -> 價值拉回
      - 「強勢波段／波段／波段型」                       -> 強勢波段
      - 「預計退場／慢慢賣／退場」                       -> 預計退場
      - 「觀察追蹤／觀察中／自選／觀察」                 -> 觀察追蹤
      - 空白或舊「一般持股」：在核心名單歸「穩健領息」，其餘歸「強勢波段」以嚴格保護本金
    """
    s = str(raw_strat or "").strip()
    if s in ("預計退場", "慢慢賣", "退場"):
        return "預計退場"
    if s in ("觀察追蹤", "觀察中", "自選", "觀察", "自選觀察"):
        return "觀察追蹤"
    if s in ("穩健領息", "領息", "核心不賣", "核心存股", "核心", "存股"):
        return "穩健領息"
    if s in ("價值拉回", "拉回", "價值", "價值型"):
        return "價值拉回"
    if s in ("強勢波段", "波段", "波段型"):
        return "強勢波段"
    return "穩健領息" if sid in CORE_NO_SELL_IDS else "強勢波段"


def resolve_stop_pct(raw_val, default_pct):
    """
    容錯解析試算表的 custom_stop_pct 欄位：
    無論填入 -0.08、-8、8 或 8%，都會安全轉成 -0.08；空白或 0 則套用策略預設值。
    """
    if raw_val is None or pd.isna(raw_val):
        return default_pct
    try:
        n = float(str(raw_val).replace("%", "").replace(",", "").strip())
    except ValueError:
        return default_pct
    if n == 0:
        return default_pct
    if abs(n) > 1.0:
        n = n / 100.0
    return -abs(n)


# ==============================================================================
# 三、大盤三色燈號與盤前四風向白話判讀（台股均線＋美股／道瓊＋VIX＋台指期夜盤）
# ==============================================================================

def calc_market_status(taiex_df: pd.DataFrame) -> dict:
    """計算林恩如大盤三色燈號（對照 20 日月線與 100 日線）與近 90 日走勢圖資料"""
    df = taiex_df.sort_values("date").copy()
    df["close"] = pd.to_numeric(df["close"], errors="coerce")
    df = df.dropna(subset=["close"]).reset_index(drop=True)
    df["ma20"] = df["close"].rolling(20).mean()
    df["ma100"] = df["close"].rolling(100).mean()

    latest = df.iloc[-1]
    prev_close = float(df.iloc[-2]["close"]) if len(df) >= 2 else float(latest["close"])
    close = float(latest["close"])
    ma20 = float(latest["ma20"]) if pd.notna(latest["ma20"]) else close
    ma100 = float(latest["ma100"]) if pd.notna(latest["ma100"]) else close
    change = close - prev_close
    change_pct = (change / prev_close * 100.0) if prev_close > 0 else 0.0

    # 同時站上兩條線＝紅燈（多方）；同時跌破＝綠燈（空方）；介於中間＝黃燈（震盪）
    if close > ma20 and close > ma100:
        light_code, light_label = "red", "🔴 紅燈（多方趨勢：站上 20 日與 100 日均線）"
    elif close < ma20 and close < ma100:
        light_code, light_label = "green", "🟢 綠燈（空方趨勢：跌破 20 日與 100 日均線）"
    else:
        light_code, light_label = "yellow", "🟡 黃燈（盤整震盪：介於 20 日與 100 日均線之間）"

    hist = [
        {
            "d": str(r["date"]),
            "c": round(float(r["close"]), 2),
            "m20": round(float(r["ma20"]), 2) if pd.notna(r["ma20"]) else None,
            "m100": round(float(r["ma100"]), 2) if pd.notna(r["ma100"]) else None,
        }
        for _, r in df.tail(90).iterrows()
    ]

    return {
        "date": str(latest["date"]),
        "close": round(close, 2),
        "change": round(change, 2),
        "change_pct": round(change_pct, 2),
        "ma20": round(ma20, 2),
        "ma100": round(ma100, 2),
        "light_code": light_code,
        "light_label": light_label,
        "history": hist,
    }


def build_market_narrative(
    market_status: dict,
    us_markets: list[dict],
    taifex_night: dict | None = None,
) -> dict:
    """
    將台股均線、美股（那斯達克／道瓊／費半／台積電 ADR）、VIX 恐慌指數與台指期夜盤，
    翻譯為新手易懂的白話局勢列點與今日結論（taifex_night 為選填，向下相容舊呼叫）。
    """
    bullets = []
    lc, close, ma20, ma100 = (
        market_status["light_code"],
        market_status["close"],
        market_status["ma20"],
        market_status["ma100"],
    )

    # 1. 台股均線位置與乖離率
    if lc == "red":
        bullets.append(
            f"台股收在 {close:,.0f} 點，站穩 20 日月線（{ma20:,.0f}）與 100 日線（{ma100:,.0f}）上方，屬於多頭順風盤。"
        )
    elif lc == "green":
        bullets.append(
            f"台股收在 {close:,.0f} 點，位於 20 日月線（{ma20:,.0f}）與 100 日線（{ma100:,.0f}）下方，屬於空方逆風盤，波段切忌追高。"
        )
    else:
        pos = "站在月線上但尚未站回長期均線" if close >= ma20 else "跌破月線但長期均線仍有撐"
        bullets.append(
            f"台股收在 {close:,.0f} 點，{pos}（20 日線 {ma20:,.0f} / 100 日線 {ma100:,.0f}），屬於區間震盪盤，操作宜放慢分批。"
        )

    bias20 = (close - ma20) / ma20 * 100.0 if ma20 > 0 else 0.0
    if bias20 >= 4.0:
        bullets.append(f"大盤高出 20 日均線 {bias20:.1f}%，短線漲幅偏快，進場建議分批避免單筆追高。")
    elif bias20 <= -4.0:
        bullets.append(f"大盤低於 20 日均線 {abs(bias20):.1f}%，氣氛偏冷，反而容易讓穩健領息 ETF 出現打折價。")
    else:
        bullets.append(f"大盤距離 20 日均線約 {bias20:+.1f}%，乖離位置中性，無明顯過熱或超跌。")

    # 2. 美股開盤風向（整合那斯達克、道瓊、費半、台積電 ADR）
    us_map = {m["key"]: m for m in (us_markets or []) if m.get("ok")}
    ixic, dji = us_map.get("IXIC"), us_map.get("DJI")
    sox, tsm = us_map.get("SOX"), us_map.get("TSM")
    vix = us_map.get("VIX")

    core_us = [x for x in (ixic, dji, sox, tsm) if x is not None]
    if core_us:
        parts = []
        if ixic:
            parts.append(f"那斯達克 {ixic['change_pct']:+.2f}%")
        if dji:
            parts.append(f"道瓊 {dji['change_pct']:+.2f}%")
        if sox:
            parts.append(f"費半 {sox['change_pct']:+.2f}%")
        if tsm:
            parts.append(f"台積電 ADR {tsm['change_pct']:+.2f}%")
        avg_us = sum(x["change_pct"] for x in core_us) / len(core_us)
        s = "、".join(parts)

        if avg_us >= 0.7:
            bullets.append(f"美股昨晚收紅走強（{s}）→ 今日台股開盤偏向開高，切忌早盤急追高點。")
        elif avg_us <= -0.7:
            bullets.append(f"美股昨晚收黑承壓（{s}）→ 今日台股容易開低震盪，開盤前 15 分鐘先觀察再分批行動。")
        else:
            bullets.append(f"美股昨晚表現平穩（{s}）→ 對台股開盤方向影響中性，回歸個股均線與紀律。")
    else:
        bullets.append("昨晚美股暫無最新變動（可能休市），今日以台股自身均線趨勢為主。")

    # 3. VIX 恐慌指數判讀（20 為多空波動分水嶺）
    if vix and vix.get("close") is not None:
        vix_val = float(vix["close"])
        if vix_val >= 30.0:
            bullets.append(f"VIX 恐慌指數高達 {vix_val:.1f}（≥ 30 極度恐慌）→ 盤面劇烈洗盤機率高，嚴守現金比例切忌融資或滿倉。")
        elif vix_val >= VIX_HIGH_THRESHOLD:
            bullets.append(f"VIX 恐慌指數為 {vix_val:.1f}（≥ 20 波動放大）→ 今日震盪幅度會較大，盤中急跌別恐慌亂砍，買單請分批拉開價差。")
        else:
            bullets.append(f"VIX 恐慌指數為 {vix_val:.1f}（< 20 情緒平穩）→ 市場波動相對溫和，照既定 5：3：2 紀律執行即可。")

    # 4. 台指期夜盤方向判讀（清晨 05:00 收盤參考，若抓不到則安全略過）
    if taifex_night and taifex_night.get("ok"):
        n_chg = float(taifex_night.get("change", 0) or 0)
        n_pct = float(taifex_night.get("change_pct", 0) or 0)
        n_close = float(taifex_night.get("close", 0) or 0)
        if n_chg > 0:
            n_dir = "收紅偏多，有利早盤開高"
        elif n_chg < 0:
            n_dir = "收黑偏弱，留意早盤開低"
        else:
            n_dir = "平盤作收，開盤方向中性"
        bullets.append(
            f"台指期夜盤收 {n_close:,.0f} 點（{n_chg:+.0f} 點 / {n_pct:+.2f}%）→ {n_dir}。"
        )

    # 5. 依紅黃綠燈給出今日資金節奏結論（綠燈維持選項 A 紀律）
    if lc == "red":
        c_code, c_title = "buy", "偏多順風：今日適合依計畫分批買入"
        c_desc = "紅燈環境下，優先配約 70% 給落入便宜區的穩健領息／拉回股，餘力約 30% 關注雙軌共鳴或恩如起漲股。"
    elif lc == "yellow":
        c_code, c_title = "neutral", "震盪精選：先顧庫存，買賣嚴守紅燈紀律"
        c_desc = "黃燈盤整期間波段比重自動縮減至 15%，優先留意領息便宜區並檢查拉回／波段股是否觸及停損防線。"
    else:
        c_code, c_title = "cautious", "偏空防守：波段歸零，僅穩健領息打折小額分批"
        c_desc = "綠燈啟動選項 A 紀律：波段買進強制歸 0%、優先檢查賣出紅燈；僅穩健領息落入便宜區時小額投入 30%～40%，保留至少 60% 現金。"

    return {
        "bullets": bullets,
        "conclusion_code": c_code,
        "conclusion_title": c_title,
        "conclusion_desc": c_desc,
    }


# ==============================================================================
# 四、個股技術指標計算（5 日線、20 日月線、20 週生命線、正乖離率與均量）
# ==============================================================================

def compute_indicators(daily_df: pd.DataFrame) -> pd.DataFrame:
    """計算單檔股票的 5 日線、20 日月線、20 週均線（週五重採樣）、月線乖離率、5 日均量與近 20 日前高"""
    df = daily_df.sort_values("date").copy()
    df["date_dt"] = pd.to_datetime(df["date"])
    df = df.set_index("date_dt")

    df["prev_close"] = df["close"].shift(1)
    df["chg_pct"] = ((df["close"] - df["prev_close"]) / df["prev_close"] * 100.0).fillna(0.0)
    df["ma5_d"] = df["close"].rolling(5).mean()
    df["ma20_d"] = df["close"].rolling(20).mean()
    df["bias20_pct"] = ((df["close"] - df["ma20_d"]) / df["ma20_d"] * 100.0).fillna(0.0)
    df["vol_ma5"] = df["volume"].rolling(5).mean()
    df["high_20d_prev"] = df["high"].rolling(20).max().shift(1)

    weekly = df["close"].resample("W-FRI").last().dropna()
    wma20 = weekly.rolling(20).mean()
    wma20_slope = wma20.diff()

    df["wma20"] = wma20.reindex(df.index, method="ffill")
    df["wma20_up"] = (wma20_slope > 0).reindex(df.index, method="ffill").fillna(False)
    return df.reset_index(drop=True)


# ==============================================================================
# 五、全台股三大選股引擎＋除息填息快打雷達
# ==============================================================================

def scan_lin_enru_entry(latest_df: pd.DataFrame) -> pd.DataFrame:
    """全台股掃描：林恩如右側波段起漲池（量能、雙均線、創高四重過濾，附過熱乖離標記）"""
    if latest_df.empty:
        return pd.DataFrame()
    cond = (
        (latest_df["vol_ma5"] >= 500_000)                      # 5 日均量 >= 500 張（確保流動性）
        & (latest_df["close"] >= 10)                           # 排除 10 元以下雞蛋水餃股
        & (latest_df["close"] > latest_df["wma20"])            # 站上 20 週生命線
        & (latest_df["wma20_up"] == True)                      # 20 週生命線翻揚
        & (latest_df["close"] > latest_df["ma20_d"])           # 站上 20 日月線
        & (latest_df["close"] > latest_df["high_20d_prev"])    # 突破近 20 日高點
        & (latest_df["volume"] >= latest_df["vol_ma5"] * 1.5)  # 成交量放大 >= 1.5 倍
    )
    res = latest_df[cond].copy()
    if res.empty:
        return res
    res["vol_ratio"] = res["volume"] / res["vol_ma5"]
    if "bias20_pct" not in res.columns:
        res["bias20_pct"] = ((res["close"] - res["ma20_d"]) / res["ma20_d"] * 100.0).fillna(0.0)
    res["is_overheated"] = res["bias20_pct"] >= OVERHEAT_BIAS20_PCT
    return res.sort_values("vol_ratio", ascending=False).head(15)


def scan_daxia_all_tw(
    latest_map: dict,
    official_yield_map: dict,
    div_meta_df: pd.DataFrame,
) -> list[dict]:
    """大俠心法：整合全台股官方殖利率表與自動推算之 ETF 股利，掃描左側高息便宜池"""
    meta_map = {}
    if div_meta_df is not None and not div_meta_df.empty:
        for _, r in div_meta_df.iterrows():
            meta_map[str(r["stock_id"]).strip()] = r

    candidates, seen = [], set()

    # 1. 評估流動性佳之 ETF／核心存股
    for sid, r in meta_map.items():
        info = latest_map.get(sid)
        if not info or float(info.get("close", 0) or 0) <= 0:
            continue
        seen.add(sid)
        close = float(info["close"])
        open_p = float(info.get("open", close) or close)
        ma20 = float(info["ma20_d"]) if pd.notna(info.get("ma20_d")) else close
        wma20 = float(info["wma20"]) if pd.notna(info.get("wma20")) else close
        bias20 = ((close - ma20) / ma20 * 100.0) if ma20 > 0 else 0.0
        est_div = float(r.get("est_dividend", 0) or 0)
        est_y_pct = (est_div / close * 100.0) if close > 0 else 0.0
        is_black_k = close < open_p
        freq = str(r.get("freq", "年配") or "年配").strip()
        pay_months = str(r.get("pay_months", "") or "").strip()

        if sid == "0050":
            zone = "便宜可佈局" if close < ma20 else "合理區"
            score = 3 if close < ma20 else 0
            reason = (
                f"市值型核心 ETF，收盤 {close:.2f} 元"
                + (f"已回測 20 日線（{ma20:.2f}）下方，適合閒錢分批承接。" if close < ma20 else f"位於月線（{ma20:.2f}）上方，可等拉回黑 K 再分批。")
            )
        elif est_y_pct >= 5.5:
            zone = "便宜區"
            score = 3 if is_black_k else 2
            reason = (
                f"近一年累計配息約 {est_div:.2f} 元（{freq}），換算殖利率達 {est_y_pct:.2f}%，"
                + ("且昨日收黑 K 回檔，符合大俠『逢綠分批撿』節奏。" if is_black_k else "已進入高息便宜區，可列入分批口袋。")
            )
        elif est_y_pct >= 4.2:
            zone = "合理區"
            score = 0
            reason = f"換算殖利率 {est_y_pct:.2f}%（{freq}）屬合理區間，不急著追買，等拉回再撿。"
        else:
            zone = "偏貴區"
            score = -1
            reason = f"換算殖利率 {est_y_pct:.2f}% 偏低，先觀望把資金留給更便宜標的。"

        if score >= 0:
            candidates.append({
                "stock_id": sid,
                "name": str(info.get("name", r.get("name", sid))),
                "close": round(close, 2),
                "chg_pct": round(float(info.get("chg_pct", 0) or 0), 2),
                "ma20": round(ma20, 2),
                "wma20": round(wma20, 2),
                "wma20_up": bool(info.get("wma20_up", False)),
                "bias20_pct": round(bias20, 1),
                "is_overheated": bias20 >= OVERHEAT_BIAS20_PCT,
                "est_yield_pct": round(est_y_pct, 2),
                "pe": 0.0,
                "pay_months": pay_months,
                "yield_source": f"近一年配息統計（{freq}）",
                "is_black_k": is_black_k,
                "zone": zone,
                "score": score,
                "reason": reason,
            })

    # 2. 全台股自動掃描證交所／櫃買中心官方殖利率表
    auto_stocks = []
    for sid, off in official_yield_map.items():
        if sid in seen:
            continue
        info = latest_map.get(sid)
        if not info:
            continue
        close = float(info.get("close", 0) or 0)
        vol_ma5 = float(info.get("vol_ma5", 0) or 0)
        y_pct = float(off.get("yield_pct", 0) or 0)
        pe = float(off.get("pe", 0) or 0)

        if close < 15 or vol_ma5 < 300_000 or not (5.5 <= y_pct <= 15.0) or pe <= 0 or pe > 22.0:
            continue

        open_p = float(info.get("open", close) or close)
        ma20 = float(info["ma20_d"]) if pd.notna(info.get("ma20_d")) else close
        wma20 = float(info["wma20"]) if pd.notna(info.get("wma20")) else close
        bias20 = ((close - ma20) / ma20 * 100.0) if ma20 > 0 else 0.0
        is_black_k = close < open_p

        auto_stocks.append({
            "stock_id": sid,
            "name": str(info.get("name", sid)),
            "close": round(close, 2),
            "chg_pct": round(float(info.get("chg_pct", 0) or 0), 2),
            "ma20": round(ma20, 2),
            "wma20": round(wma20, 2),
            "wma20_up": bool(info.get("wma20_up", False)),
            "bias20_pct": round(bias20, 1),
            "is_overheated": bias20 >= OVERHEAT_BIAS20_PCT,
            "est_yield_pct": round(y_pct, 2),
            "pe": round(pe, 1),
            "pay_months": "",
            "yield_source": "證交所／櫃買官方表",
            "is_black_k": is_black_k,
            "zone": "便宜區",
            "score": 2 if is_black_k else 1,
            "reason": (
                f"全台股自動掃描入選：官方殖利率 {y_pct:.2f}%、本益比 {pe:.1f} 倍且成交量穩健"
                + ("，昨日收黑 K 回檔，適合左側分批觀察。" if is_black_k else "，具高息下檔保護。")
            ),
        })

    auto_stocks.sort(key=lambda x: (x["score"], x["est_yield_pct"]), reverse=True)
    merged = candidates + auto_stocks[:15]
    merged.sort(key=lambda x: (x["score"], x["est_yield_pct"]), reverse=True)
    return merged[:25]


def scan_dual_resonance(lin_df: pd.DataFrame, daxia_list: list[dict], latest_map: dict) -> list[dict]:
    """雙軌共鳴：同時符合林恩如趨勢向上 ＋ 大俠高息便宜區"""
    has_lin = lin_df is not None and not lin_df.empty
    lin_ids = set(lin_df["stock_id"].astype(str)) if has_lin else set()
    lin_map = lin_df.set_index("stock_id").to_dict(orient="index") if has_lin else {}

    resonance = []
    for item in daxia_list:
        sid = item["stock_id"]
        info = latest_map.get(sid)
        if not info:
            continue
        close = float(info["close"])
        ma20 = float(info["ma20_d"]) if pd.notna(info.get("ma20_d")) else close
        wma20 = float(info["wma20"]) if pd.notna(info.get("wma20")) else close
        wma20_up = bool(info.get("wma20_up", False))

        if sid in lin_ids and item["zone"] in ("便宜區", "便宜可佈局", "合理區"):
            vr = float(lin_map[sid].get("vol_ratio", 0) or 0)
            resonance.append({
                **item,
                "match_level": "⭐ 雙軌完全共鳴",
                "dual_reason": (
                    f"兩派嚴格條件同時成立！技術面站穩雙均線並爆量 {vr:.1f} 倍創 20 日新高；"
                    f"息收面殖利率 {item['est_yield_pct']:.2f}%（{item['zone']}），趨勢與息收兼具。"
                ),
            })
        elif item["zone"] in ("便宜區", "便宜可佈局") and close > ma20 and close > wma20 and wma20_up:
            resonance.append({
                **item,
                "match_level": "✨ 趨勢息收共鳴",
                "dual_reason": (
                    f"息收面落入大俠『{item['zone']}』（殖利率 {item['est_yield_pct']:.2f}%），"
                    f"同時股價穩守 20 日線（{ma20:.2f}）與翻揚 20 週線（{wma20:.2f}）上方，屬有息收保護的多頭標的。"
                ),
            })

    resonance.sort(key=lambda x: (1 if "完全" in x["match_level"] else 0, x["est_yield_pct"]), reverse=True)
    return resonance[:12]


def scan_exdiv_radar(
    upcoming_exdiv: list[dict],
    latest_map: dict,
    official_yield_map: dict,
    div_map: dict,
    market_status: dict,
) -> list[dict]:
    """除息填息快打雷達：未來 3～14 天即將除息、通過雙工法 4 道濾網並附手續費損益兩平試算"""
    radar_list = []
    if not upcoming_exdiv:
        return radar_list

    is_green = market_status.get("light_code") == "green"

    for ev in upcoming_exdiv:
        days_left = int(ev.get("days_left", -1))
        if not (3 <= days_left <= 14):
            continue

        sid = str(ev.get("stock_id", "")).strip()
        info = latest_map.get(sid)
        if not info:
            continue

        close = float(info.get("close", 0) or 0)
        vol_ma5 = float(info.get("vol_ma5", 0) or 0)
        ma20, wma20 = info.get("ma20_d"), info.get("wma20")
        wma20_up = bool(info.get("wma20_up", False))

        if close < 15 or vol_ma5 < 300_000 or pd.isna(ma20) or pd.isna(wma20):
            continue
        ma20, wma20 = float(ma20), float(wma20)

        bias20 = (close - ma20) / ma20 * 100.0 if ma20 > 0 else 0.0
        if not (close > ma20 and close > wma20 and wma20_up and bias20 <= 8.0):
            continue

        is_etf = sid.startswith("00")
        off_info = official_yield_map.get(sid, {})
        pe = float(off_info.get("pe", 0) or 0)
        ann_div = float(div_map.get(sid, 0) or 0)
        est_yield_pct = (ann_div / close * 100.0) if (ann_div > 0 and close > 0) else float(off_info.get("yield_pct", 0) or 0)

        if est_yield_pct < 4.5 or ((not is_etf) and pe > 22.0):
            continue

        # 估算未打折來回成本上限（ETF 證交稅 0.1% -> 0.385%；個股證交稅 0.3% -> 0.585%）
        friction = 0.00385 if is_etf else 0.00585
        cash_div = float(ev.get("cash_div", 0) or 0)
        fee_per_share = close * friction

        if cash_div > 0:
            ex_ref_price = round(close - cash_div, 2)
            breakeven_after_ex = round(ex_ref_price + fee_per_share, 2)
            stop_loss_ref = round(max(0.0, ma20 - cash_div), 2)
        else:
            ex_ref_price = None
            breakeven_after_ex = None
            stop_loss_ref = round(ma20, 2)

        radar_list.append({
            "stock_id": sid,
            "name": str(ev.get("name") or info.get("name") or sid),
            "is_etf": is_etf,
            "ex_date": str(ev["ex_date"]),
            "days_left": days_left,
            "cash_div": round(cash_div, 4),
            "close": round(close, 2),
            "chg_pct": round(float(info.get("chg_pct", 0) or 0), 2),
            "ma20": round(ma20, 2),
            "wma20": round(wma20, 2),
            "bias20": round(bias20, 1),
            "est_yield_pct": round(est_yield_pct, 2),
            "pe": round(pe, 1),
            "cost_pct": round(friction * 100.0, 3),
            "ex_ref_price": ex_ref_price,
            "breakeven_after_ex": breakeven_after_ex,
            "breakeven_pre_ex": round(close + fee_per_share, 2),
            "stop_loss_ref": stop_loss_ref,
            "enru_reason": f"站穩 20 日線（{ma20:.2f}）與翻揚 20 週線（{wma20:.2f}），距月線乖離僅 {bias20:+.1f}%（未過熱），具多頭填息動能。",
            "daxia_reason": (
                f"估算年殖利率達 {est_yield_pct:.2f}%"
                + (f"、本益比 {pe:.1f} 倍" if (not is_etf and pe > 0) else "（ETF 息收族群）")
                + "，息收與基本面有撐，不易一除息就大崩。"
            ),
            "is_green_caution": is_green,
        })

    radar_list.sort(key=lambda x: (x["days_left"], -x["est_yield_pct"]))
    return radar_list[:15]


# ==============================================================================
# 六、私人 LINE 庫存健檢（三策略標籤＋自動損比紅燈＋觀察追蹤到價提醒）
# ==============================================================================

def evaluate_portfolio_for_line(
    portfolio_df: pd.DataFrame,
    latest_map: dict,
    div_map: dict,
    official_yield_map: dict,
) -> list[str]:
    """
    依賣出 5 階優先順序評估試算表庫存並回傳排序後的警示文字（與網頁版 100% 同步）：
      1. 🔥 第1順位：高檔過熱波段鎖利（正乖離 >= 20% 且獲利中，依乖離高到低）
      2. 🔴 第2順位：虧損紅燈停損止血（達 -8%/-10% 或虧損中破線，依虧損由深到淺）
      3. 🚨 第3順位：獲利中破線移動停利（帳面有賺但破 20 日／20 週線）
      4. 🧹 第4順位：預計退場分批／殖利率偏貴精簡調節
      5. 💎 便宜可買／觀察清單到價
      6. 🛡️ / 🔍 / 🟡 / 🎉 / 👀 續抱與觀察
    """
    if portfolio_df is None or portfolio_df.empty:
        return []

    buckets = {
        "p1_overheat": [],  # (sort_key, msg)
        "p2_stop": [],      # (sort_key, msg)
        "p3_profit": [],
        "p4_trim": [],
        "buy": [],
        "watch": [],
    }

    for _, row in portfolio_df.iterrows():
        sid = str(row.get("stock_id", "")).strip()
        if sid.isdigit() and 2 <= len(sid) <= 3:
            sid = sid.zfill(4)
        if not sid or sid not in latest_map:
            continue

        info = latest_map[sid]
        name = str(row.get("name", info.get("name", sid))).strip()
        strategy = normalize_strategy(row.get("strategy", ""), sid)
        avg_cost = pd.to_numeric(row.get("avg_cost"), errors="coerce")
        target_buy = pd.to_numeric(row.get("target_yield_buy"), errors="coerce")
        target_sell = pd.to_numeric(row.get("target_yield_sell"), errors="coerce")

        close = float(info["close"])
        ma5 = float(info["ma5_d"]) if pd.notna(info.get("ma5_d")) else close
        ma20 = float(info["ma20_d"]) if pd.notna(info.get("ma20_d")) else close
        wma20 = float(info["wma20"]) if pd.notna(info.get("wma20")) else close
        high20 = float(info["high_20d_prev"]) if pd.notna(info.get("high_20d_prev")) else close
        bias20_pct = ((close - ma20) / ma20 * 100.0) if ma20 > 0 else 0.0

        cost_f = float(avg_cost) if (pd.notna(avg_cost) and float(avg_cost) > 0) else None
        pnl_val = ((close - cost_f) / cost_f) if cost_f else None
        pnl_sort = pnl_val if pnl_val is not None else 0.0
        pnl_str = f"｜損益 {pnl_val:+.1%}" if pnl_val is not None else ""

        est_div = float(div_map.get(sid, 0) or 0)
        est_y = (est_div / close) if (est_div > 0 and close > 0) else float(official_yield_map.get(sid, {}).get("yield_pct", 0) or 0) / 100.0

        buy_th = float(target_buy) if (pd.notna(target_buy) and target_buy > 0) else DEFAULT_YIELD_BUY
        sell_th = float(target_sell) if (pd.notna(target_sell) and target_sell > 0) else DEFAULT_YIELD_SELL

        rule = STRATEGY_RULES.get(strategy, STRATEGY_RULES["強勢波段"])
        stop_limit = None if strategy in ("穩健領息", "觀察追蹤") else resolve_stop_pct(row.get("custom_stop_pct"), rule["default_stop"])
        stop_lbl = f"{stop_limit * 100:.0f}%" if stop_limit is not None else ""
        hit_stop = pnl_val is not None and stop_limit is not None and pnl_val <= stop_limit

        # --- 類型 1：👀 觀察追蹤 ---
        if strategy == "觀察追蹤":
            hit_target_price = cost_f is not None and close <= cost_f
            hit_cheap_yield = est_y >= buy_th
            if hit_target_price:
                buckets["buy"].append(f"💎 [觀察追蹤] {sid} {name}｜收 {close:.2f} ≤ 目標價 {cost_f:.2f}，到價可評估分批切入")
            elif hit_cheap_yield:
                buckets["buy"].append(f"💎 [觀察追蹤] {sid} {name}｜收 {close:.2f}｜殖利率 {est_y:.2%} 進入便宜區，可留意買點")
            else:
                tp_txt = f"（目標價 {cost_f:.2f}）" if cost_f else ""
                buckets["watch"].append(f"👀 [觀察追蹤] {sid} {name}｜收 {close:.2f}{tp_txt}｜續等理想買點")

        # --- 類型 2：⏳ 預計退場 ---
        elif strategy == "預計退場":
            if hit_stop:
                buckets["p2_stop"].append((pnl_sort, f"🔴 [預計退場] {sid} {name}｜收 {close:.2f}{pnl_str}｜達 {stop_lbl} 紅燈，逢反彈優先出清"))
            elif close < ma20:
                buckets["p4_trim"].append(f"🚨 [預計退場] {sid} {name}｜收 {close:.2f}{pnl_str}｜破月線，建議分批賣 25~30%")
            elif high20 > 0 and close >= high20 * 0.99:
                buckets["p4_trim"].append(f"🚨 [預計退場] {sid} {name}｜收 {close:.2f}{pnl_str}｜近波段高點，可逢高賣 25~30%")
            else:
                buckets["watch"].append(f"👀 [預計退場] {sid} {name}｜收 {close:.2f}{pnl_str}｜區間整理，找紅盤日分批退場")

        # --- 類型 3：🛡️ 穩健領息 ---
        elif strategy == "穩健領息":
            is_cheap = (sid == "0050" and close < ma20) or (sid != "0050" and est_y >= buy_th)
            need_checkup = pnl_val is not None and pnl_val <= rule["review_loss"]

            if need_checkup:
                extra = "（便宜區，確認體質無虞再分批）" if is_cheap else "（重檢配息體質，不機械砍低點）"
                buckets["watch"].append(f"🔍 [穩健領息] {sid} {name}｜收 {close:.2f}{pnl_str}｜達 -15%{extra}")
            elif is_cheap:
                y_txt = f"殖利率 {est_y:.2%}" if est_y > 0 else "回測月線下"
                buckets["buy"].append(f"💎 [穩健領息] {sid} {name}｜收 {close:.2f}{pnl_str}｜便宜區（{y_txt}），可小額分批買")
            else:
                buckets["watch"].append(f"🛡️ [穩健領息] {sid} {name}｜收 {close:.2f}{pnl_str}｜安心續抱領息")

        # --- 類型 4：💎 價值拉回 ---
        elif strategy == "價值拉回":
            daxia_buy = est_y >= buy_th
            daxia_sell = 0 < est_y <= sell_th

            if hit_stop:
                msg = f"達 {stop_lbl} 紅燈（息收便宜仍建議減 50~100%）" if daxia_buy else f"觸及 {stop_lbl} 停損紅燈，建議撤退"
                buckets["p2_stop"].append((pnl_sort, f"🔴 [價值拉回] {sid} {name}｜收 {close:.2f}{pnl_str}｜{msg}"))
            elif wma20 > 0 and close < wma20:
                if pnl_val is not None and pnl_val > 0:
                    buckets["p3_profit"].append(f"🚨 [價值拉回] {sid} {name}｜收 {close:.2f}{pnl_str}｜獲利中破 20 週線，建議移動停利 50~100%")
                elif daxia_buy:
                    buckets["p2_stop"].append((pnl_sort, f"⚠️ [價值拉回] {sid} {name}｜收 {close:.2f}{pnl_str}｜破 20 週線但殖利率 {est_y:.1%} 便宜（建議減 50%）"))
                else:
                    buckets["p2_stop"].append((pnl_sort, f"🔴 [價值拉回] {sid} {name}｜收 {close:.2f}{pnl_str}｜破 20 週生命線，建議賣出 100%"))
            elif ma20 > 0 and close < ma20:
                if pnl_val is not None and pnl_val >= PROFIT_TRAIL_PCT:
                    buckets["p3_profit"].append(f"🚨 [價值拉回] {sid} {name}｜收 {close:.2f}{pnl_str}｜獲利中破月線，建議先移動停利 50%")
                else:
                    buckets["watch"].append(f"🟡 [價值拉回] {sid} {name}｜收 {close:.2f}{pnl_str}｜破月線緩衝觀察（破週線或達 {stop_lbl} 即撤）")
            elif daxia_sell:
                buckets["p4_trim"].append(f"🚨 [價值拉回] {sid} {name}｜收 {close:.2f}{pnl_str}｜殖利率僅 {est_y:.1%} 偏貴，可調節 30%")
            elif pnl_val is not None and pnl_val >= PROFIT_TRAIL_PCT:
                buckets["watch"].append(f"🎉 [價值拉回] {sid} {name}｜收 {close:.2f}{pnl_str}｜獲利達標，沿月線 {ma20:.2f} 移動停利")
            elif daxia_buy:
                buckets["buy"].append(f"💎 [價值拉回] {sid} {name}｜收 {close:.2f}{pnl_str}｜趨勢穩＋殖利率 {est_y:.1%} 便宜，可留意分批")
            else:
                buckets["watch"].append(f"👀 [價值拉回] {sid} {name}｜收 {close:.2f}{pnl_str}｜守穩均線，續抱觀察")

        # --- 類型 5：🚀 強勢波段 ---
        else:
            if hit_stop:
                buckets["p2_stop"].append((pnl_sort, f"🔴 [強勢波段] {sid} {name}｜收 {close:.2f}{pnl_str}｜觸及 {stop_lbl} 停損紅燈，建議全出絕不凹單"))
            elif wma20 > 0 and close < wma20:
                if pnl_val is not None and pnl_val > 0:
                    buckets["p3_profit"].append(f"🚨 [強勢波段] {sid} {name}｜收 {close:.2f}{pnl_str}｜獲利中破 20 週線，建議移動停利")
                else:
                    buckets["p2_stop"].append((pnl_sort, f"🔴 [強勢波段] {sid} {name}｜收 {close:.2f}{pnl_str}｜破 20 週生命線，波段轉空建議全出"))
            elif ma20 > 0 and close < ma20:
                if pnl_val is not None and pnl_val > 0:
                    buckets["p3_profit"].append(f"🚨 [強勢波段] {sid} {name}｜收 {close:.2f}{pnl_str}｜破月線，建議移動停利先出 50%")
                else:
                    buckets["p2_stop"].append((pnl_sort, f"🔴 [強勢波段] {sid} {name}｜收 {close:.2f}{pnl_str}｜破月線轉弱，先減碼 50%（達 {stop_lbl} 全出）"))
            elif bias20_pct >= SWING_OVERHEAT_BIAS20 and (pnl_val is not None and pnl_val >= 0.10):
                buckets["p1_overheat"].append((-bias20_pct, f"🔥 [強勢波段] {sid} {name}｜收 {close:.2f}{pnl_str}｜正乖離 +{bias20_pct:.1f}% 過熱，改盯 5 日線（{ma5:.2f}）優先鎖利"))
            elif pnl_val is not None and pnl_val >= PROFIT_TRAIL_PCT:
                buckets["watch"].append(f"🎉 [強勢波段] {sid} {name}｜收 {close:.2f}{pnl_str}｜獲利達標，守月線 {ma20:.2f} 移動停利")
            else:
                buckets["watch"].append(f"👀 [強勢波段] {sid} {name}｜收 {close:.2f}{pnl_str}｜守月線 {ma20:.2f} 與 {stop_lbl} 防線，續抱")

    p1 = [m for _, m in sorted(buckets["p1_overheat"], key=lambda t: t[0])]
    p2 = [m for _, m in sorted(buckets["p2_stop"], key=lambda t: t[0])]
    return p1 + p2 + buckets["p3_profit"] + buckets["p4_trim"] + buckets["buy"] + buckets["watch"]
