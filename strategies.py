import pandas as pd

# 原則不賣的核心存股代號（搭配 Google 試算表 strategy == "核心存股" 雙重保護）
CORE_NO_SELL_IDS = {"0050", "0056", "00878", "00919"}


def calc_market_status(taiex_df: pd.DataFrame) -> dict:
    """計算林恩如大盤三色燈號與近 90 日走勢圖資料"""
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

    if close > ma20 and close > ma100:
        light_code = "red"
        light_label = "🔴 紅燈（多方趨勢：站上 20 日與 100 日均線）"
        light_short = "多方紅燈"
    elif close < ma20 and close < ma100:
        light_code = "green"
        light_label = "🟢 綠燈（空方趨勢：跌破 20 日與 100 日均線）"
        light_short = "空方綠燈"
    else:
        light_code = "yellow"
        light_label = "🟡 黃燈（盤整震盪：介於 20 日與 100 日均線之間）"
        light_short = "震盪黃燈"

    hist = []
    for _, r in df.tail(90).iterrows():
        hist.append({
            "d": str(r["date"]),
            "c": round(float(r["close"]), 2),
            "m20": round(float(r["ma20"]), 2) if pd.notna(r["ma20"]) else None,
            "m100": round(float(r["ma100"]), 2) if pd.notna(r["ma100"]) else None,
        })

    return {
        "date": str(latest["date"]),
        "close": round(close, 2),
        "change": round(change, 2),
        "change_pct": round(change_pct, 2),
        "ma20": round(ma20, 2),
        "ma100": round(ma100, 2),
        "light_code": light_code,
        "light_label": light_label,
        "light_short": light_short,
        "history": hist,
    }


def build_market_narrative(market_status: dict, us_markets: list[dict]) -> dict:
    """把大盤與美股指標翻譯成新手看得懂的白話局勢列點與今日結論"""
    bullets = []
    lc = market_status["light_code"]
    close = market_status["close"]
    ma20 = market_status["ma20"]
    ma100 = market_status["ma100"]

    # 1. 台股均線位置白話說明
    if lc == "red":
        bullets.append(
            f"台股目前收在 {close:,.0f} 點，同時站在短期 20 日線（{ma20:,.0f}）與長期 100 日線（{ma100:,.0f}）上方，整體屬於「多頭順風盤」，適合照紀律尋找買點。"
        )
    elif lc == "green":
        bullets.append(
            f"台股目前收在 {close:,.0f} 點，跌破短期 20 日線（{ma20:,.0f}）與長期 100 日線（{ma100:,.0f}），屬於「偏空逆風盤」，波段單切忌追高接刀，應以防守與保留現金為主。"
        )
    else:
        pos_desc = "站在月線上但尚未站回長期均線" if close >= ma20 else "跌破月線但長期均線仍有撐"
        bullets.append(
            f"台股目前收在 {close:,.0f} 點，{pos_desc}（20 日線 {ma20:,.0f} / 100 日線 {ma100:,.0f}），屬於「區間震盪盤」，個股表現會比較分歧，買進動作宜放慢、分批進行。"
        )

    # 2. 乖離率防追高提醒
    bias20 = (close - ma20) / ma20 * 100.0 if ma20 > 0 else 0.0
    if bias20 >= 4.0:
        bullets.append(f"短線大盤已高出 20 日均線 {bias20:.1f}%，短線漲幅較快，進場建議採分批方式、避免單筆追高。")
    elif bias20 <= -4.0:
        bullets.append(f"短線大盤低於 20 日均線 {abs(bias20):.1f}%，市場氣氛偏冷，反而常讓優質存股／高股息 ETF 出現打折便宜區。")
    else:
        bullets.append(f"大盤距離 20 日均線僅 {bias20:+.1f}%，位置相對中性，沒有明顯過熱或超跌失控的現象。")

    # 3. 美股連動白話解讀
    us_map = {m["key"]: m for m in us_markets if m.get("ok")}
    sox = us_map.get("SOX")
    tsm = us_map.get("TSM")
    ixic = us_map.get("IXIC")

    if sox or tsm:
        tech_vals = [x["change_pct"] for x in (sox, tsm, ixic) if x is not None]
        avg_tech = sum(tech_vals) / len(tech_vals) if tech_vals else 0.0
        parts = []
        if sox:
            parts.append(f"費城半導體 {sox['change_pct']:+.2f}%")
        if tsm:
            parts.append(f"台積電 ADR {tsm['change_pct']:+.2f}%")
        if ixic:
            parts.append(f"那斯達克 {ixic['change_pct']:+.2f}%")
        summary_str = "、".join(parts)

        if avg_tech >= 1.0:
            bullets.append(f"美股科技指標昨晚走強（{summary_str}），通常有利今日台股電子與權值股開盤氣氛。")
        elif avg_tech <= -1.0:
            bullets.append(f"美股科技指標昨晚承壓（{summary_str}），今日台股開盤可能偏震盪或開低，開盤前 15 分鐘先觀察、別急著追價。")
        else:
            bullets.append(f"美股科技指標昨晚走勢平穩（{summary_str}），對台股開盤影響偏中性，回歸個股表現。")
    else:
        bullets.append("昨晚美股報價暫無最新變動（可能遇美股休市），今日以台股自身趨勢與個股均線為主。")

    # 4. 新手資金節奏結論（分三種狀態）
    if lc == "red":
        conclusion_code = "buy"
        conclusion_title = "偏多順風：今日適合依計畫分批買入"
        conclusion_desc = "大盤亮紅燈，優先照顧庫存中落入便宜區的核心存股（約 70%），有餘力再撥約 30% 關注雙軌共鳴或恩如起漲波段股。"
    elif lc == "yellow":
        conclusion_code = "neutral"
        conclusion_title = "震盪精選：先顧庫存，買賣皆須嚴守紀律"
        conclusion_desc = "大盤亮黃燈代表方向整理中：波段買進比重自動減半（最多約 15%），優先留意存股便宜區分批，同時記得檢查手上波段股有無跌破月線。"
    else:
        conclusion_code = "cautious"
        conclusion_title = "偏空防守：優先檢查賣出防守，波段暫停追高"
        conclusion_desc = "大盤亮綠燈時系統自動將波段買進歸零（0%），建議先到賣股清單檢查手上波段股是否破線，僅針對長期核心存股在便宜區小額分批。"

    return {
        "bullets": bullets,
        "conclusion_code": conclusion_code,
        "conclusion_title": conclusion_title,
        "conclusion_desc": conclusion_desc,
    }


def compute_indicators(daily_df: pd.DataFrame) -> pd.DataFrame:
    """計算單檔股票的 20 日均線、20 週均線、5 日均量與近 20 日前高"""
    df = daily_df.sort_values("date").copy()
    df["date_dt"] = pd.to_datetime(df["date"])
    df = df.set_index("date_dt")

    df["prev_close"] = df["close"].shift(1)
    df["chg_pct"] = ((df["close"] - df["prev_close"]) / df["prev_close"] * 100.0).fillna(0.0)
    df["ma20_d"] = df["close"].rolling(20).mean()
    df["vol_ma5"] = df["volume"].rolling(5).mean()
    df["high_20d_prev"] = df["high"].rolling(20).max().shift(1)

    weekly = df["close"].resample("W-FRI").last().dropna()
    wma20 = weekly.rolling(20).mean()
    wma20_slope = wma20.diff()

    df["wma20"] = wma20.reindex(df.index, method="ffill")
    df["wma20_up"] = (wma20_slope > 0).reindex(df.index, method="ffill").fillna(False)

    df = df.reset_index(drop=True)
    return df


def scan_lin_enru_entry(latest_df: pd.DataFrame) -> pd.DataFrame:
    """子分頁 2：全台股掃描林恩如右側波段起漲池"""
    if latest_df.empty:
        return pd.DataFrame()

    cond = (
        (latest_df["vol_ma5"] >= 500_000)                 # 5 日均量 >= 500 張
        & (latest_df["close"] >= 10)                      # 排除 10 元以下低價股
        & (latest_df["close"] > latest_df["wma20"])       # 站上 20 週均線
        & (latest_df["wma20_up"] == True)                 # 20 週均線翻揚
        & (latest_df["close"] > latest_df["ma20_d"])      # 站上 20 日均線
        & (latest_df["close"] > latest_df["high_20d_prev"])  # 突破近 20 日高點
        & (latest_df["volume"] >= latest_df["vol_ma5"] * 1.5)  # 成交量放大 1.5 倍
    )
    res = latest_df[cond].copy()
    if res.empty:
        return res
    res["vol_ratio"] = res["volume"] / res["vol_ma5"]
    return res.sort_values("vol_ratio", ascending=False).head(15)


def scan_daxia_candidates(latest_map: dict, div_meta_df: pd.DataFrame) -> list[dict]:
    """子分頁 3：大俠《全息人生》左側存股位階與白話推薦原因"""
    results = []
    if div_meta_df is None or div_meta_df.empty:
        return results

    for _, r in div_meta_df.iterrows():
        sid = str(r["stock_id"]).strip()
        info = latest_map.get(sid)
        if not info or float(info.get("close", 0) or 0) <= 0:
            continue

        close = float(info["close"])
        open_p = float(info.get("open", close) or close)
        ma20 = float(info["ma20_d"]) if pd.notna(info.get("ma20_d")) else close
        wma20 = float(info["wma20"]) if pd.notna(info.get("wma20")) else close
        wma20_up = bool(info.get("wma20_up", False))
        est_div = float(r.get("est_dividend", 0) or 0)
        freq = str(r.get("freq", "年配") or "年配").strip()
        pay_months = str(r.get("pay_months", "") or "").strip()

        est_yield = (est_div / close) if close > 0 else 0.0
        is_black_k = close < open_p

        if sid == "0050":
            # 市值型 ETF 看回測月線或殖利率達標
            if close < ma20 or est_yield >= 0.020:
                zone = "便宜可佈局"
                score = 2 if close < ma20 else 1
                reason = (
                    f"市值型核心 ETF，目前股價 {close:.2f} 元"
                    + ("已拉回至 20 日線下方，適合閒錢分批承接。" if close < ma20 else "處於合理回檔區間，可依預算定期分批。")
                )
            else:
                zone = "合理區"
                score = 0
                reason = f"市值型核心 ETF，股價位於月線（{ma20:.2f}）之上，建議等拉回黑 K 再分批加碼。"
        else:
            if est_yield >= 0.055:
                zone = "便宜區"
                score = 2 if is_black_k else 1
                reason = (
                    f"預估年股利 {est_div:.2f} 元（{freq}），換算預估殖利率達 {est_yield:.2%}，已進入高息便宜區"
                    + ("，且昨日收黑 K 回檔，符合大俠『逢綠分批撿』條件。" if is_black_k else "，可列為分批布局口袋名單。")
                )
            elif est_yield >= 0.042:
                zone = "合理區"
                score = 0
                reason = f"預估年股利 {est_div:.2f} 元（{freq}），預估殖利率 {est_yield:.2%} 屬合理區間，不急著一次買滿，可等回檔再分批。"
            else:
                zone = "偏貴區"
                score = -1
                reason = f"預估殖利率僅 {est_yield:.2%}，目前股價相對股利偏貴，建議先觀望、把現金留給更便宜的標的。"

        results.append({
            "stock_id": sid,
            "name": str(info.get("name", r.get("name", sid))),
            "close": round(close, 2),
            "chg_pct": round(float(info.get("chg_pct", 0) or 0), 2),
            "ma20": round(ma20, 2),
            "wma20": round(wma20, 2),
            "wma20_up": wma20_up,
            "est_dividend": round(est_div, 2),
            "est_yield_pct": round(est_yield * 100.0, 2),
            "freq": freq,
            "pay_months": pay_months,
            "is_black_k": is_black_k,
            "zone": zone,
            "score": score,
            "is_core": sid in CORE_NO_SELL_IDS,
            "reason": reason,
        })

    # 依推薦分數（便宜區＋收黑K）與殖利率高低排序
    results.sort(key=lambda x: (x["score"], x["est_yield_pct"]), reverse=True)
    return results


def scan_dual_resonance(lin_df: pd.DataFrame, daxia_list: list[dict], latest_map: dict) -> list[dict]:
    """子分頁 1：同時符合林恩如趨勢＋大俠存股價值的雙軌共鳴"""
    lin_ids = set(lin_df["stock_id"].astype(str)) if (lin_df is not None and not lin_df.empty) else set()
    lin_map = lin_df.set_index("stock_id").to_dict(orient="index") if (lin_df is not None and not lin_df.empty) else {}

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
        vol_ma5 = float(info.get("vol_ma5", 0) or 0)
        vol_ratio = (float(info.get("volume", 0) or 0) / vol_ma5) if vol_ma5 > 0 else 0.0

        # 情況 A：嚴格雙軌交集（同時入選林恩如爆量突破 ＋ 大俠便宜/合理區）
        if sid in lin_ids and item["zone"] in ("便宜區", "便宜可佈局", "合理區"):
            vr = float(lin_map[sid].get("vol_ratio", vol_ratio) or vol_ratio)
            resonance.append({
                **item,
                "vol_ratio": round(vr, 2),
                "match_level": "⭐ 雙軌完全共鳴",
                "dual_reason": (
                    f"同時觸發兩派條件！技術面站上 20 日線（{ma20:.2f}）與翻揚 20 週線（{wma20:.2f}）並爆量 {vr:.1f} 倍突破；"
                    f"息收面預估殖利率 {item['est_yield_pct']:.2f}%（{item['zone']}），兼顧趨勢動能與配息保護。"
                ),
            })
        # 情況 B：趨勢與息收共鳴（大俠便宜區或高息＋林恩如雙均線多頭排列）
        elif item["zone"] in ("便宜區", "便宜可佈局") and close > ma20 and close > wma20 and wma20_up:
            resonance.append({
                **item,
                "vol_ratio": round(vol_ratio, 2),
                "match_level": "✨ 趨勢息收共鳴",
                "dual_reason": (
                    f"息收面已落入大俠『{item['zone']}』（預估殖利率 {item['est_yield_pct']:.2f}%），"
                    f"同時技術面穩守林恩如 20 日線（{ma20:.2f}）與翻揚的 20 週線（{wma20:.2f}）上方，屬於『有配息保護、趨勢也沒走壞』的穩健標的。"
                ),
            })

    resonance.sort(key=lambda x: (1 if "完全" in x["match_level"] else 0, x["est_yield_pct"]), reverse=True)
    return resonance


def evaluate_portfolio_for_line(portfolio_df: pd.DataFrame, latest_map: dict, div_map: dict) -> list[str]:
    """僅供私人 LINE 推播使用：依『可賣出 → 可買進 → 需觀察』排序產生白話庫存提醒"""
    if portfolio_df is None or portfolio_df.empty:
        return []

    buckets = {"sell": [], "buy": [], "watch": []}
    for _, row in portfolio_df.iterrows():
        sid = str(row.get("stock_id", "")).strip()
        if not sid:
            continue
        info = latest_map.get(sid)
        if not info:
            continue

        name = str(row.get("name", info.get("name", sid))).strip()
        strategy = str(row.get("strategy", "波段")).strip()
        avg_cost = pd.to_numeric(row.get("avg_cost"), errors="coerce")
        stop_pct = pd.to_numeric(row.get("custom_stop_pct"), errors="coerce")
        target_buy = pd.to_numeric(row.get("target_yield_buy"), errors="coerce")
        budget = pd.to_numeric(row.get("budget_left"), errors="coerce")

        close = float(info["close"])
        open_p = float(info.get("open", close) or close)
        ma20 = float(info["ma20_d"]) if pd.notna(info.get("ma20_d")) else close
        wma20 = float(info["wma20"]) if pd.notna(info.get("wma20")) else close
        high20 = float(info["high_20d_prev"]) if pd.notna(info.get("high_20d_prev")) else close

        pnl_str = ""
        pnl_val = None
        if pd.notna(avg_cost) and avg_cost > 0:
            pnl_val = (close - avg_cost) / avg_cost
            pnl_str = f"｜損益 {pnl_val:+.1%}"

        is_core = (strategy == "核心存股") or (sid in CORE_NO_SELL_IDS)

        if strategy == "慢慢賣":
            if close < ma20:
                buckets["sell"].append(f"🚨 [慢慢賣] {sid} {name}｜收 {close:.2f}{pnl_str}｜跌破月線，建議分批賣出 20~30%")
            elif close >= high20 * 0.99:
                buckets["sell"].append(f"🚨 [慢慢賣] {sid} {name}｜收 {close:.2f}{pnl_str}｜接近波段高點，可趁高分批賣出 20~30%")
            else:
                buckets["watch"].append(f"👀 [慢慢賣] {sid} {name}｜收 {close:.2f}{pnl_str}｜區間整理，等高點或破月線再分批出")
        elif is_core:
            est_div = float(div_map.get(sid, 0) or 0)
            est_y = (est_div / close) if (est_div > 0 and close > 0) else 0.0
            cond_cheap = (pd.notna(target_buy) and target_buy > 0 and est_y >= target_buy) or (sid == "0050" and close < ma20)
            if cond_cheap:
                extra = "＋收黑K" if close < open_p else ""
                b_txt = f"（剩餘預算 {int(budget):,} 元）" if pd.notna(budget) and budget > 0 else ""
                buckets["buy"].append(
                    f"💎 [核心存股] {sid} {name}｜收 {close:.2f}{pnl_str}｜便宜區（殖利率 {est_y:.2%}）{extra}，可分批買進{b_txt}"
                )
            else:
                y_txt = f"殖利率 {est_y:.2%}" if est_y > 0 else "長期追蹤"
                buckets["watch"].append(f"🛡️ [核心不賣] {sid} {name}｜收 {close:.2f}{pnl_str}｜{y_txt}，安心續抱領息")
        else:
            # 波段股
            hit_stop = (pnl_val is not None and pd.notna(stop_pct) and pnl_val <= stop_pct)
            if hit_stop or close < wma20:
                why = "觸及停損線" if hit_stop else f"跌破 20 週均線（{wma20:.2f}）"
                buckets["sell"].append(f"🚨 [波段] {sid} {name}｜收 {close:.2f}{pnl_str}｜{why}，建議紀律賣出 100%")
            elif close < ma20:
                buckets["sell"].append(f"⚠️ [波段] {sid} {name}｜收 {close:.2f}{pnl_str}｜跌破 20 日均線（{ma20:.2f}），建議先減碼 30%")
            else:
                buckets["watch"].append(f"👀 [波段] {sid} {name}｜收 {close:.2f}{pnl_str}｜站穩雙均線，續抱觀察")

    return buckets["sell"] + buckets["buy"] + buckets["watch"]
