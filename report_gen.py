import json
import os
import shutil

# 亮色宣紙 × 莫蘭迪青瓷暖金星宿蠟燭圖示（手機加入主畫面會顯示這張圖）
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

MANIFEST_JSON = {
    "name": "🕯️Nāsaṅsimo",
    "short_name": "🕯️",
    "description": "營室守財・古風莫蘭迪雙軌選股星卷",
    "start_url": "./index.html",
    "display": "standalone",
    "background_color": "#f5f0e6",
    "theme_color": "#f5f0e6",
    "icons": [{"src": "./icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any maskable"}],
}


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
    exdiv_radar: list[dict],        # 【本次新增】接收「除息填息快打雷達」篩選結果
    latest_map: dict,
    official_yield_map: dict,
    div_meta_df,
    lessons: list[dict],
    core_no_sell_ids: set[str],
    apps_script_base_url: str,
    web_src_dir: str = "web",
    out_dir: str = "docs",
) -> None:
    """輸出純公開靜態網站與 data.json（絕不含個人持股與暗號）"""
    os.makedirs(out_dir, exist_ok=True)

    # 1. 整理林恩如起漲池清單（轉為前端易讀格式＋白話原因）
    lin_list = []
    if lin_df is not None and not lin_df.empty:
        for _, r in lin_df.iterrows():
            vr = float(r.get("vol_ratio", 0) or 0)
            close, ma20, wma20, high20 = (
                float(r["close"]),
                float(r["ma20_d"]),
                float(r["wma20"]),
                float(r["high_20d_prev"]),
            )
            lin_list.append({
                "stock_id": str(r["stock_id"]),
                "name": str(r["name"]),
                "close": round(close, 2),
                "chg_pct": round(float(r.get("chg_pct", 0) or 0), 2),
                "ma20": round(ma20, 2),
                "wma20": round(wma20, 2),
                "high20": round(high20, 2),
                "vol_ratio": round(vr, 2),
                "reason": (
                    f"股價收 {close:.2f} 元，站上 20 日線（{ma20:.2f}）與翻揚 20 週線（{wma20:.2f}），"
                    f"突破近 20 日高點（{high20:.2f}）且量比放大至 {vr:.1f} 倍。"
                ),
            })

    # 2. 壓縮全台股最新快照（含官方殖利率 y，讓前端解鎖私人試算表後能即時做雙視角診斷）
    market_snapshot = {}
    for sid, info in latest_map.items():
        c = info.get("close")
        if c is None or c != c:
            continue
        m20, w20, h20 = info.get("ma20_d"), info.get("wma20"), info.get("high_20d_prev")
        off_y = official_yield_map.get(str(sid), {}).get("yield_pct", 0.0)
        market_snapshot[str(sid)] = {
            "n": str(info.get("name", sid)),
            "c": round(float(c), 2),
            "o": round(float(info.get("open", c) or c), 2),
            "chg": round(float(info.get("chg_pct", 0) or 0), 2),
            "m20": round(float(m20), 2) if (m20 is not None and m20 == m20) else round(float(c), 2),
            "w20": round(float(w20), 2) if (w20 is not None and w20 == w20) else round(float(c), 2),
            "h20": round(float(h20), 2) if (h20 is not None and h20 == h20) else round(float(c), 2),
            "y": round(float(off_y), 2) if off_y else 0.0,
        }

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
        "narrative": narrative,
        "dual_list": dual_list,
        "lin_list": lin_list,
        "daxia_list": daxia_list,
        "upcoming_exdiv": upcoming_exdiv,
        "exdiv_all_months": exdiv_all_months,
        "exdiv_radar": exdiv_radar,   # 【本次新增】輸出除息填息快打雷達資料
        "dividend_meta_map": dividend_meta_map,
        "market_snapshot": market_snapshot,
        "lessons": lessons,
    }

    with open(os.path.join(out_dir, "data.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))

    # 5. 將 web/ 內的瘦身前端檔複製到 GitHub Pages 發布目錄 docs/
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

    print(f"已產出莫蘭迪宣紙古風網站至 {out_dir}/（除息快打雷達共 {len(exdiv_radar)} 檔）", flush=True)
