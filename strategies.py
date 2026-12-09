import pandas as pd

# ==============================================================================
# 核心保護名單（單一來源：網頁版與 LINE 推播都會自動讀取這裡）
# 寫在這裡的代號系統會鎖定「原則不賣」，避免短線波動把長期存股洗出場
# ==============================================================================
CORE_NO_SELL_IDS = {"0050", "0056", "00878", "00919"}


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


def build_market_narrative(market_status: dict, us_markets: list[dict]) -> dict:
    """把大盤與美股數字翻譯成新手看得懂的白話局勢列點與今日結論（綠燈採選項 A）"""
    bullets = []
    lc, close, ma20, ma100 = (
        market_status["light_code"],
        market_status["close"],
        market_status["ma20"],
        market_status["ma100"],
    )

    # 1. 台股均線位置白話說明
    if lc == "red":
        bullets.append(
            f"台股收在 {close:,.0f} 點，站穩短期 20 日線（{ma20:,.0f}）與長期 100 日線（{ma100:,.0f}）上方，屬於多頭順風盤。"
        )
    elif lc == "green":
        bullets.append(
            f"台股收在 {close:,.0f} 點，位於 20 日線（{ma20:,.0f}）與 100 日線（{ma100:,.0f}）下方，屬於空方逆風盤，波段切忌追高。"
        )
    else:
        pos = "站在月線上但尚未站回長期均線" if close >= ma20 else "跌破月線但長期均線仍有撐"
        bullets.append(
            f"台股收在 {close:,.0f} 點，{pos}（20 日線 {ma20:,.0f} / 100 日線 {ma100:,.0f}），屬於區間震盪盤，操作宜放慢分批。"
        )

    # 2. 乖離率防追高提醒
    bias20 = (close - ma20) / ma20 * 100.0 if ma20 > 0 else 0.0
    if bias20 >= 4.0:
        bullets.append(f"大盤高出 20 日均線 {bias20:.1f}%，短線漲幅偏快，進場建議分批避免單筆追高。")
    elif bias20 <= -4.0:
        bullets.append(f"大盤低於 20 日均線 {abs(bias20):.1f}%，氣氛偏冷，反而容易讓核心存股 ETF 出現打折價。")
    else:
        bullets.append(f"大盤距離 20 日均線約 {bias20:+.1f}%，乖離位置中性，無明顯過熱或超跌。")

    # 3. 美股科技股連動白話解讀
    us_map = {m["key"]: m for m in us_markets if m.get("ok")}
    sox, tsm, ixic = us_map.get("SOX"), us_map.get("TSM"), us_map.get("IXIC")
    if sox or tsm:
        tech_vals = [x["change_pct"] for x in (sox, tsm, ixic) if x is not None]
        avg_tech = sum(tech_vals) / len(tech_vals) if tech_vals else 0.0
        parts = []
        if sox:
            parts.append(f"費半 {sox['change_pct']:+.2f}%")
        if tsm:
            parts.append(f"台積電 ADR {tsm['change_pct']:+.2f}%")
        if ixic:
            parts.append(f"那斯達克 {ixic['change_pct']:+.2f}%")
        s = "、".join(parts)
        if avg_tech >= 1.0:
            bullets.append(f"美股科技指標昨晚走強（{s}），有利今日台股電子與權值股開盤氣氛。")
        elif avg_tech <= -1.0:
            bullets.append(f"美股科技指標昨晚承壓（{s}），今日開盤可能偏震盪或開低，開盤前 15 分鐘先觀察別急追。")
        else:
            bullets.append(f"美股科技指標昨晚表現平穩（{s}），對台股開盤影響中性，回歸個股條件。")
    else:
        bullets.append("昨晚美股暫無最新變動（可能休市），今日以台股自身均線趨勢為主。")

    # 4. 依紅黃綠燈給出資金節奏結論
    if lc == "red":
        c_code, c_title = "buy", "偏多順風：今日適合依計畫分批買入"
        c_desc = "紅燈環境下，優先配約 70% 給落入便宜區的庫存存股，餘力約 30% 關注雙軌共鳴或恩如起漲股。"
    elif lc == "yellow":
        c_code, c_title = "neutral", "震盪精選：先顧庫存，買賣嚴守紀律"
        c_desc = "黃燈盤整期間波段比重自動縮減至 15%，優先留意存股便宜區並檢查手上一般持股是否破線。"
    else:
        c_code, c_title = "cautious", "偏空防守：波段歸零，僅核心存股打折小額分批"
        c_desc = "綠燈啟動選項 A 紀律：波段買進強制歸 0%、優先檢查賣出防守；僅核心不賣落入便宜區時小額投入 30%～40%，保留至少 60% 現金。"

    return {"bullets": bullets, "conclusion_code": c_code, "conclusion_title": c_title, "conclusion_desc": c_desc}


def compute_indicators(daily_df: pd.DataFrame) -> pd.DataFrame:
    """計算單檔股票的 20 日均線、20 週均線（週五收盤重採樣）、5 日均量與近 20 日前高"""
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
    return df.reset_index(drop=True)


def scan_lin_enru_entry(latest_df: pd.DataFrame) -> pd.DataFrame:
    """全台股掃描：林恩如右側波段起漲池（量能、均線、創高四重過濾）"""
    if latest_df.empty:
        return pd.DataFrame()
    cond = (
        (latest_df["vol_ma5"] >= 500_000)                  # 5 日均量 >= 500 張（避免買到沒人交易的冷門股）
        & (latest_df["close"] >= 10)                       # 排除 10 元以下低價雞蛋水餃股
        & (latest_df["close"] > latest_df["wma20"])        # 站上 20 週生命線
        & (latest_df["wma20_up"] == True)                  # 20 週生命線向上翻揚
        & (latest_df["close"] > latest_df["ma20_d"])       # 站上 20 日月線
        & (latest_df["close"] > latest_df["high_20d_prev"])  # 突破近 20 日高點
        & (latest_df["volume"] >= latest_df["vol_ma5"] * 1.5)  # 成交量放大至平時 1.5 倍以上
    )
    res = latest_df[cond].copy()
    if res.empty:
        return res
    res["vol_ratio"] = res["volume"] / res["vol_ma5"]
    return res.sort_values("vol_ratio", ascending=False).head(15)


def scan_daxia_all_tw(
    latest_map: dict,
    official_yield_map: dict,
    div_meta_df: pd.DataFrame,
) -> list[dict]:
    """大俠心法：整合全台股官方殖利率表與自動推算之 ETF 股利，自動掃描高息便宜池"""
    meta_map = {}
    if div_meta_df is not None and not div_meta_df.empty:
        for _, r in div_meta_df.iterrows():
            meta_map[str(r["stock_id"]).strip()] = r

    candidates = []
    seen = set()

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

        # 過濾：股價 >= 15、5 日均量 >= 300 張、官方殖利率 5.5% ~ 15%、本益比健康（0 < PE <= 22）
        if close < 15 or vol_ma5 < 300_000:
            continue
        if not (5.5 <= y_pct <= 15.0):
            continue
        if pe <= 0 or pe > 22.0:
            continue

        open_p = float(info.get("open", close) or close)
        ma20 = float(info["ma20_d"]) if pd.notna(info.get("ma20_d")) else close
        wma20 = float(info["wma20"]) if pd.notna(info.get("wma20")) else close
        is_black_k = close < open_p
        score = 2 if is_black_k else 1

        auto_stocks.append({
            "stock_id": sid,
            "name": str(info.get("name", sid)),
            "close": round(close, 2),
            "chg_pct": round(float(info.get("chg_pct", 0) or 0), 2),
            "ma20": round(ma20, 2),
            "wma20": round(wma20, 2),
            "wma20_up": bool(info.get("wma20_up", False)),
            "est_yield_pct": round(y_pct, 2),
            "pe": round(pe, 1),
            "pay_months": "",
            "yield_source": "證交所／櫃買官方表",
            "is_black_k": is_black_k,
            "zone": "便宜區",
            "score": score,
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


# ==============================================================================
# 【本次新增】⚡ 除息填息快打雷達（雙工法 4 道安全濾網＋手續費損益兩平試算）
# 用途：針對未來 3～14 天即將除息的股票，挑出「趨勢偏多且有息收保護」的標的，
#       同時試算買賣手續費＋證交稅後的損益兩平價，並在大盤綠燈時強制發出警語。
# ==============================================================================
def scan_exdiv_radar(
    upcoming_exdiv: list[dict],
    latest_map: dict,
    official_yield_map: dict,
    div_map: dict,
    market_status: dict,
) -> list[dict]:
    """掃描未來 3～14 天即將除息、且同時符合林恩如趨勢關與大俠息收關之標的"""
    radar_list = []
    if not upcoming_exdiv:
        return radar_list

    is_green = market_status.get("light_code") == "green"

    for ev in upcoming_exdiv:
        days_left = int(ev.get("days_left", -1))
        # 第 1 道濾網：時間窗口只鎖定「未來 3～14 天」（太早資金閒置、前一天才買容易追高）
        if not (3 <= days_left <= 14):
            continue

        sid = str(ev.get("stock_id", "")).strip()
        info = latest_map.get(sid)
        if not info:
            continue

        close = float(info.get("close", 0) or 0)
        vol_ma5 = float(info.get("vol_ma5", 0) or 0)
        ma20 = info.get("ma20_d")
        wma20 = info.get("wma20")
        wma20_up = bool(info.get("wma20_up", False))

        # 基礎流動性防呆：排除股價 < 15 元或 5 日均量 < 300 張（怕除息後想賣賣不掉）
        if close < 15 or vol_ma5 < 300_000:
            continue
        if pd.isna(ma20) or pd.isna(wma20):
            continue
        ma20, wma20 = float(ma20), float(wma20)

        # 第 2 道濾網（林恩如趨勢關）：站上 20 日線與翻揚 20 週線，且乖離 <= 8% 防追高山頂
        bias20 = (close - ma20) / ma20 * 100.0 if ma20 > 0 else 0.0
        if not (close > ma20 and close > wma20 and wma20_up and bias20 <= 8.0):
            continue

        # 第 3 道濾網（大俠息收關）：估算年殖利率 >= 4.5%，一般個股本益比 <= 22 倍防炒作股
        is_etf = sid.startswith("00")
        off_info = official_yield_map.get(sid, {})
        pe = float(off_info.get("pe", 0) or 0)

        ann_div = float(div_map.get(sid, 0) or 0)
        if ann_div > 0 and close > 0:
            est_yield_pct = ann_div / close * 100.0
        else:
            est_yield_pct = float(off_info.get("yield_pct", 0) or 0)

        if est_yield_pct < 4.5:
            continue
        if (not is_etf) and pe > 22.0:
            continue

        # 第 4 道防呆計算：一買一賣手續費＋證交稅（未打折上限估算，新手抓保守最安全）
        # ETF 證交稅 0.1%，來回交易成本約 0.385%；一般個股證交稅 0.3%，來回成本約 0.585%
        friction = 0.00385 if is_etf else 0.00585
        cash_div = float(ev.get("cash_div", 0) or 0)
        fee_per_share = close * friction

        # 若官方已公告本次現金股利金額，試算「除息參考價」、「除息後至少要漲回多少才回本」與「停損防守價」
        if cash_div > 0:
            ex_ref_price = round(close - cash_div, 2)
            # 參與除息後，賣出價 + 領到的股息 >= 買進價 + 來回交易成本，才算打平不虧錢
            breakeven_after_ex = round(ex_ref_price + fee_per_share, 2)
            stop_loss_ref = round(max(0.0, ma20 - cash_div), 2)
        else:
            ex_ref_price = None
            breakeven_after_ex = None
            stop_loss_ref = round(ma20, 2)

        # 若選擇「除息前先賣（不領息只賺除息前拉抬）」，至少需漲過此價才扣完手續費與稅
        breakeven_pre_ex = round(close + fee_per_share, 2)

        enru_reason = (
            f"站穩 20 日線（{ma20:.2f}）與翻揚 20 週線（{wma20:.2f}），距月線乖離僅 {bias20:+.1f}%（未過熱），具多頭填息動能。"
        )
        daxia_reason = (
            f"估算年殖利率達 {est_yield_pct:.2f}%"
            + (f"、本益比 {pe:.1f} 倍" if (not is_etf and pe > 0) else "（ETF 息收族群）")
            + "，息收與基本面有撐，不易一除息就大崩。"
        )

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
            "breakeven_pre_ex": breakeven_pre_ex,
            "stop_loss_ref": stop_loss_ref,
            "enru_reason": enru_reason,
            "daxia_reason": daxia_reason,
            "is_green_caution": is_green,
        })

    # 依「距離除息天數由近到遠、殖利率由高到低」排序，最多取前 15 檔
    radar_list.sort(key=lambda x: (x["days_left"], -x["est_yield_pct"]))
    return radar_list[:15]


def evaluate_portfolio_for_line(
    portfolio_df: pd.DataFrame,
    latest_map: dict,
    div_map: dict,
    official_yield_map: dict,
) -> list[str]:
    """僅供私人 LINE 統計使用：相容極簡 5 欄試算表，對一般持股提供恩如＋大俠雙視角判斷"""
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
        raw_strat = str(row.get("strategy", "") or "").strip()
        avg_cost = pd.to_numeric(row.get("avg_cost"), errors="coerce")
        stop_pct = pd.to_numeric(row.get("custom_stop_pct"), errors="coerce")
        target_buy = pd.to_numeric(row.get("target_yield_buy"), errors="coerce")
        target_sell = pd.to_numeric(row.get("target_yield_sell"), errors="coerce")

        close = float(info["close"])
        ma20 = float(info["ma20_d"]) if pd.notna(info.get("ma20_d")) else close
        wma20 = float(info["wma20"]) if pd.notna(info.get("wma20")) else close
        high20 = float(info["high_20d_prev"]) if pd.notna(info.get("high_20d_prev")) else close

        pnl_val = ((close - avg_cost) / avg_cost) if (pd.notna(avg_cost) and avg_cost > 0) else None
        pnl_str = f"｜損益 {pnl_val:+.1%}" if pnl_val is not None else ""

        est_div = float(div_map.get(sid, 0) or 0)
        if est_div > 0 and close > 0:
            est_y = est_div / close
        else:
            est_y = float(official_yield_map.get(sid, {}).get("yield_pct", 0) or 0) / 100.0

        is_core = (raw_strat in ("核心不賣", "核心存股")) or (sid in CORE_NO_SELL_IDS)
        is_exit = raw_strat in ("預計退場", "慢慢賣")

        if is_exit:
            if close < ma20:
                buckets["sell"].append(f"🚨 [預計退場] {sid} {name}｜收 {close:.2f}{pnl_str}｜破月線，建議分批賣 20~30%")
            elif high20 > 0 and close >= high20 * 0.99:
                buckets["sell"].append(f"🚨 [預計退場] {sid} {name}｜收 {close:.2f}{pnl_str}｜近波段高點，可逢高賣 20~30%")
            else:
                buckets["watch"].append(f"👀 [預計退場] {sid} {name}｜收 {close:.2f}{pnl_str}｜區間整理，續等分批賣點")
        elif is_core:
            buy_th = float(target_buy) if (pd.notna(target_buy) and target_buy > 0) else 0.055
            if (sid == "0050" and close < ma20) or (sid != "0050" and est_y >= buy_th):
                y_txt = f"殖利率 {est_y:.2%}" if est_y > 0 else "回測月線下"
                buckets["buy"].append(f"💎 [核心不賣] {sid} {name}｜收 {close:.2f}{pnl_str}｜便宜區（{y_txt}），可小額分批買")
            else:
                buckets["watch"].append(f"🛡️ [核心不賣] {sid} {name}｜收 {close:.2f}{pnl_str}｜安心續抱領息")
        else:
            buy_th = float(target_buy) if (pd.notna(target_buy) and target_buy > 0) else 0.055
            sell_th = float(target_sell) if (pd.notna(target_sell) and target_sell > 0) else 0.035
            hit_stop = pnl_val is not None and pd.notna(stop_pct) and pnl_val <= stop_pct

            enru_sell_all = hit_stop or (wma20 > 0 and close < wma20)
            enru_sell_part = (not enru_sell_all) and (ma20 > 0 and close < ma20)
            daxia_buy = est_y >= buy_th
            daxia_sell = 0 < est_y <= sell_th

            if enru_sell_all:
                if daxia_buy:
                    buckets["sell"].append(f"⚠️ [一般持股] {sid} {name}｜收 {close:.2f}{pnl_str}｜破週線但殖利率 {est_y:.1%} 便宜（波段建議減 50~100%）")
                else:
                    buckets["sell"].append(f"🚨 [一般持股] {sid} {name}｜收 {close:.2f}{pnl_str}｜破 20 週線／停損，建議賣出 100%")
            elif enru_sell_part:
                buckets["sell"].append(f"🚨 [一般持股] {sid} {name}｜收 {close:.2f}{pnl_str}｜破 20 日月線，建議先減碼 30%")
            elif daxia_sell:
                buckets["sell"].append(f"🚨 [一般持股] {sid} {name}｜收 {close:.2f}{pnl_str}｜殖利率僅 {est_y:.1%} 偏貴，可調節 30%")
            elif daxia_buy:
                buckets["buy"].append(f"💎 [一般持股] {sid} {name}｜收 {close:.2f}{pnl_str}｜趨勢穩＋殖利率 {est_y:.1%} 便宜，可留意分批")
            else:
                buckets["watch"].append(f"👀 [一般持股] {sid} {name}｜收 {close:.2f}{pnl_str}｜雙派皆無賣訊，續抱觀察")

    return buckets["sell"] + buckets["buy"] + buckets["watch"]
