import json
import os
import shutil

ICON_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <defs>
    <radialGradient id="g" cx="50%" cy="35%" r="60%">
      <stop offset="0%" stop-color="#f7d774"/>
      <stop offset="45%" stop-color="#c9962b"/>
      <stop offset="100%" stop-color="#14110e"/>
    </radialGradient>
  </defs>
  <rect width="512" height="512" rx="112" fill="#14110e"/>
  <rect x="24" y="24" width="464" height="464" rx="92" fill="none" stroke="#c9962b" stroke-width="10" stroke-opacity="0.65"/>
  <circle cx="256" cy="210" r="145" fill="url(#g)" fill-opacity="0.28"/>
  <path d="M256 104 C282 146 296 172 284 202 C276 220 266 228 256 228 C246 228 236 220 228 202 C216 172 230 146 256 104 Z" fill="#f7d774"/>
  <path d="M256 146 C269 168 274 185 267 200 C264 208 260 212 256 212 C252 212 248 208 245 200 C238 185 243 168 256 146 Z" fill="#fff6d6"/>
  <rect x="220" y="242" width="72" height="148" rx="14" fill="#d9c6a3" stroke="#9e7f2c" stroke-width="6"/>
  <path d="M220 264 Q244 278 256 264 Q270 254 292 268 L292 248 Q256 238 220 248 Z" fill="#f5ead4"/>
  <ellipse cx="256" cy="398" rx="88" ry="18" fill="#c9962b" fill-opacity="0.85"/>
</svg>
"""

MANIFEST_JSON = {
    "name": "🕯️Nāsaṅsimo",
    "short_name": "🕯️",
    "description": "開始推理吧・古風雙軌選股密卷",
    "start_url": "./index.html",
    "display": "standalone",
    "background_color": "#110f0d",
    "theme_color": "#110f0d",
    "icons": [{"src": "./icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any maskable"}],
}


def generate_public_site(
    today_str: str,
    market_date: str,
    market_status: dict,
    us_markets: list[dict],
    narrative: dict,
    dual_list: list[dict],
    lin_df,
    daxia_list: list[dict],
    upcoming_exdiv: list[dict],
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

    # 1. 整理恩如清單
    lin_list = []
    if lin_df is not None and not lin_df.empty:
        for _, r in lin_df.iterrows():
            vr = float(r.get("vol_ratio", 0) or 0)
            close, ma20, wma20, high20 = float(r["close"]), float(r["ma20_d"]), float(r["wma20"]), float(r["high_20d_prev"])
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

    # 2. 壓縮全台股快照（含官方殖利率 y，讓前端解鎖任意持股皆可雙視角診斷）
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

    # 3. 整理 ETF／存股配息月份表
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

    payload = {
        "generated_at": today_str,
        "market_date": market_date,
        "core_no_sell_ids": sorted(list(core_no_sell_ids)),
        "apps_script_base_url": apps_script_base_url.strip(),
        "market_status": market_status,
        "us_markets": us_markets,
        "narrative": narrative,
        "dual_list": dual_list,
        "lin_list": lin_list,
        "daxia_list": daxia_list,
        "upcoming_exdiv": upcoming_exdiv,
        "dividend_meta_map": dividend_meta_map,
        "market_snapshot": market_snapshot,
        "lessons": lessons,
    }

    with open(os.path.join(out_dir, "data.json"), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))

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

    print(f"已產出公開網站與資料至 {out_dir}/（已排除個人持股與暗號）", flush=True)
