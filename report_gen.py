# -*- coding: utf-8 -*-
"""
================================================================================
Nāsaṅsimo 公開靜態網站與資料打包引擎 (report_gen.py)
================================================================================
【檔案用途】
  1. 將每日掃描結果打包為純公開的 docs/data.json（絕不含個人持股與暗號）。
  2. 將 web/ 目錄下的前端正本（index.html、style.css、app.js）自動同步複製到
     GitHub Pages 發布目錄 docs/，確保排程更新與手動改版永遠一致。
  3. 產出手機桌面 PWA 所需的 icon.svg、manifest.json 與 .nojekyll。

【data.json 欄位速查（方便前端 web/app.js 對照維護）】
  - market_status     : 台股大盤三色燈號、收盤價、20/100 日線與近 90 日走勢
  - us_markets        : 美股 5 指標（那斯達克、道瓊、費半、標普 500、台積電 ADR）＋ VIX 恐慌指數
  - taifex_night      : 台指期夜盤收盤與漲跌（含抓不到時的防呆連結）
  - dual_list         : 雙軌共鳴選股清單（附三大法人外資 f／投信 t 張數與過熱標記）
  - lin_list          : 恩如劍譜起漲池（附量比、正乖離、法人張數）
  - daxia_list        : 大俠心法高息便宜池（附殖利率、本益比、法人張數）
  - exdiv_radar       : 除息填息快打雷達（未來 3~14 天除息＋損益兩平試算）
  - mini_charts       : 僅針對上述推薦池（約 30~50 檔）打包近 30 日走勢，供網頁輕量展開
  - market_snapshot   : 全台股約 1,800 檔精簡快照（供解鎖私房試算表即時計算庫存用）
      欄位縮寫對照 -> n:股名, c:收盤, o:開盤, chg:漲跌幅%, m5:5日線, m20:月線,
                      w20:20週線, h20:20日高, y:官方殖利率%, f:外資買賣超(張), t:投信買賣超(張)
================================================================================
"""

import json
import os
import shutil

# ==============================================================================
# 亮色宣紙 × 莫蘭迪青瓷暖金星宿蠟燭圖示（手機加入主畫面顯示）
# 配色說明：
#   #f5f0e6 宣紙米白（圖示底色）   ｜ #9c7b42 古卷暖金（外框與星點）
#   #5a7a70 莫蘭迪青瓷（內框與燭台）｜ #b2584c 陶土赤紅（點綴星點）
#   #c97952 琥珀橘金（外層燭火）   ｜ #f7dca4 暖黃晨光（內層燭芯）
# ==============================================================================
ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <defs>
    <radialGradient id="glow" cx="50%" cy="34%" r="55%">
      <stop offset="0%" stop-color="#e8b86d"/>
      <stop offset="55%" stop-color="#c9826c" stop-opacity="0.35"/>
      <stop offset="100%" stop-color="#f5f0e6" stop-opacity="0"/>
    </radialGradient>
  </defs>
  <rect width="512" height="512" rx="112" fill="#f5f0e6"/>
  <rect x="24" y="24" width="464" height="464" rx="92" fill="none" stroke="#9c7b42" stroke-width="10" stroke-opacity="0.72"/>
  <rect x="40" y="40" width="432" height="432" rx="78" fill="none" stroke="#5a7a70" stroke-width="4" stroke-opacity="0.45"/>
  <circle cx="256" cy="200" r="140" fill="url(#glow)"/>
  <circle cx="132" cy="128" r="5" fill="#9c7b42" fill-opacity="0.7"/>
  <circle cx="384" cy="134" r="6" fill="#5a7a70" fill-opacity="0.7"/>
  <circle cx="352" cy="100" r="4" fill="#b2584c" fill-opacity="0.7"/>
  <path d="M256 100 C282 142 294 170 282 200 C274 218 266 226 256 226 C246 226 238 218 230 200 C218 170 230 142 256 100 Z" fill="#c97952"/>
  <path d="M256 140 C268 164 274 182 266 198 C262 206 259 210 256 210 C253 210 250 206 246 198 C238 182 244 164 256 140 Z" fill="#f7dca4"/>
  <rect x="220" y="240" width="72" height="146" rx="14" fill="#fcfaf5" stroke="#9c7b42" stroke-width="6"/>
  <path d="M220 264 Q244 278 256 264 Q270 254 292 268 L292 246 Q256 236 220 246 Z" fill="#ede4d3"/>
  <ellipse cx="256" cy="396" rx="90" ry="18" fill="#5a7a70"/>
  <ellipse cx="256" cy="392" rx="70" ry="10" fill="#9c7b42" fill-opacity="0.8"/>
</svg>
"""

# 手機桌面 App（PWA）身分設定檔
MANIFEST_JSON = {
    "name": "🕯️Nāsaṅsimo",
    "short_name": "🕯️",
    "description": "營室守財・古風莫蘭迪雙軌選股星卷",
    "start_url": "./index.html",
    "display": "standalone",
    "background_color": "#f5f0e6",  # 宣紙米白（啟動背景）
    "theme_color": "#f5f0e6",       # 宣紙米白（頂部狀態列）
    "icons": [{"src": "./icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any maskable"}],
}


def _attach_insti(items: list[dict], insti_map: dict) -> list[dict]:
    """替推薦清單每檔標的補上外資（f）與投信（t）買賣超張數（無資料時為 0）"""
    if not items:
        return []
    enriched = []
    for item in items:
        sid = str(item.get("stock_id", "")).strip()
        inst = insti_map.get(sid) or {}
        enriched.append({
            **item,
            "f": int(inst.get("f", 0)),
            "t": int(inst.get("t", 0)),
        })
    return enriched


def _safe_round(val, fallback: float, digits: int = 2) -> float:
    """安全四捨五入，遇到 None 或 NaN 時回傳備援值"""
    if val is None or val != val:
        return round(float(fallback), digits)
    return round(float(val), digits)


def generate_public_site(
    today_str: str,
    market_date: str,
    market_status: dict,
    us_markets: list[dict],
    narrative: dict,
    daily_motto: dict,
    motto_pool: list[dict],
    dual_list: list[dict],
    lin_df,
    daxia_list: list[dict],
    upcoming_exdiv: list[dict],
    exdiv_all_months: list[dict],
    exdiv_radar: list[dict],
    latest_map: dict,
    official_yield_map: dict,
    div_meta_df,
    lessons: list[dict],
    core_no_sell_ids: set[str],
    apps_script_base_url: str,
    taifex_night: dict | None = None,   # 【新增】台指期夜盤收盤資訊（含防呆連結）
    insti_map: dict | None = None,      # 【新增】全市場三大法人買賣超張數對照表
    mini_charts: dict | None = None,    # 【新增】推薦池近 30 日迷你走勢陣列
    web_src_dir: str = "web",
    out_dir: str = "docs",
) -> None:
    """輸出純公開靜態網站與 data.json（絕不含個人持股與暗號）"""
    os.makedirs(out_dir, exist_ok=True)
    insti_map = insti_map or {}
    mini_charts = mini_charts or {}

    # 1. 整理林恩如起漲池清單（轉為前端易讀格式＋正乖離過熱＋三大法人張數）
    lin_list = []
    if lin_df is not None and not lin_df.empty:
        for _, r in lin_df.iterrows():
            sid = str(r["stock_id"]).strip()
            vr = float(r.get("vol_ratio", 0) or 0)
            close = float(r["close"])
            ma20 = float(r["ma20_d"])
            wma20 = float(r["wma20"])
            high20 = float(r["high_20d_prev"])
            bias20 = float(r.get("bias20_pct", ((close - ma20) / ma20 * 100.0) if ma20 > 0 else 0.0) or 0.0)
            is_overheated = bool(r.get("is_overheated", bias20 >= 15.0))
            inst = insti_map.get(sid) or {}

            lin_list.append({
                "stock_id": sid,
                "name": str(r["name"]),
                "close": round(close, 2),
                "chg_pct": round(float(r.get("chg_pct", 0) or 0), 2),
                "ma20": round(ma20, 2),
                "wma20": round(wma20, 2),
                "high20": round(high20, 2),
                "vol_ratio": round(vr, 2),
                "bias20_pct": round(bias20, 1),
                "is_overheated": is_overheated,
                "f": int(inst.get("f", 0)),
                "t": int(inst.get("t", 0)),
                "reason": (
                    f"股價收 {close:.2f} 元，站上 20 日線（{ma20:.2f}）與翻揚 20 週線（{wma20:.2f}），"
                    f"突破近 20 日高點（{high20:.2f}）且量比放大至 {vr:.1f} 倍。"
                ),
            })

    # 2. 壓縮全台股最新快照（供前端解鎖私人試算表後即時算損益、5 日線、月線與法人動向）
    market_snapshot = {}
    for sid, info in latest_map.items():
        sid_s = str(sid).strip()
        c = info.get("close")
        if c is None or c != c:
            continue
        c_f = float(c)
        off_y = official_yield_map.get(sid_s, {}).get("yield_pct", 0.0)
        inst = insti_map.get(sid_s)

        entry = {
            "n": str(info.get("name", sid_s)),
            "c": round(c_f, 2),
            "o": _safe_round(info.get("open"), c_f),
            "chg": _safe_round(info.get("chg_pct"), 0.0),
            "m5": _safe_round(info.get("ma5_d"), c_f),      # 5 日線（波段過熱短線停利用）
            "m20": _safe_round(info.get("ma20_d"), c_f),    # 20 日月線
            "w20": _safe_round(info.get("wma20"), c_f),     # 20 週生命線
            "h20": _safe_round(info.get("high_20d_prev"), c_f),
            "y": round(float(off_y), 2) if off_y else 0.0,
        }
        # 僅在有法人買賣超數值時寫入 f/t，節省 data.json 檔案大小
        if inst:
            if inst.get("f", 0) != 0:
                entry["f"] = int(inst["f"])
            if inst.get("t", 0) != 0:
                entry["t"] = int(inst["t"])
        market_snapshot[sid_s] = entry

    # 3. 整理自動推算之 ETF／重點股利對照表
    dividend_meta_map = {}
    if div_meta_df is not None and not div_meta_df.empty:
        for _, r in div_meta_df.iterrows():
            sid = str(r["stock_id"]).strip()
            dividend_meta_map[sid] = {
                "stock_id": sid,
                "name": str(r.get("name", sid)).strip(),
                "est_dividend": round(float(r.get("est_dividend", 0) or 0), 2),
                "freq": str(r.get("freq", "年配") or "年配").strip(),
                "pay_months": str(r.get("pay_months", "") or "").strip(),
            }

    # 4. 打包成單一公開 JSON 檔案供前端讀取
    payload = {
        "generated_at": today_str,
        "market_date": market_date,
        "core_no_sell_ids": sorted(list(core_no_sell_ids)),
        "apps_script_base_url": apps_script_base_url.strip(),
        "daily_motto": daily_motto,
        "motto_pool": motto_pool,
        "market_status": market_status,
        "us_markets": us_markets,
        "taifex_night": taifex_night or {"ok": False},
        "narrative": narrative,
        "dual_list": _attach_insti(dual_list, insti_map),
        "lin_list": lin_list,
        "daxia_list": _attach_insti(daxia_list, insti_map),
        "upcoming_exdiv": upcoming_exdiv,
        "exdiv_all_months": exdiv_all_months,
        "exdiv_radar": _attach_insti(exdiv_radar, insti_map),
        "mini_charts": mini_charts,
        "dividend_meta_map": dividend_meta_map,
        "market_snapshot": market_snapshot,
        "lessons": lessons,
    }

    with open(os.path.join(out_dir, "data.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))

    # 5. 將 web/ 內的前端正本自動同步複製到 GitHub Pages 發布目錄 docs/
    for fname in ("index.html", "style.css", "app.js"):
        src = os.path.join(web_src_dir, fname)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(out_dir, fname))

    with open(os.path.join(out_dir, "icon.svg"), "w", encoding="utf-8") as f:
        f.write(ICON_SVG)
    with open(os.path.join(out_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(MANIFEST_JSON, f, ensure_ascii=False, indent=2)
    with open(os.path.join(out_dir, ".nojekyll"), "w", encoding="utf-8") as f:
        f.write("")

    print(
        f"已產出公開網站至 {out_dir}/（法人籌碼 {len(insti_map)} 檔｜迷你走勢 {len(mini_charts)} 檔｜除息雷達 {len(exdiv_radar)} 檔）",
        flush=True,
    )
