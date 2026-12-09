import json
import os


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
    "icons": [
        {
            "src": "./icon.svg",
            "sizes": "any",
            "type": "image/svg+xml",
            "purpose": "any maskable",
        }
    ],
}


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-Hant">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
  <meta name="theme-color" content="#110f0d" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-status-bar-style" content="black-translucent" />
  <meta name="apple-mobile-web-app-title" content="🕯️" />
  <link rel="manifest" href="./manifest.json" />
  <link rel="icon" href="./icon.svg" type="image/svg+xml" />
  <link rel="apple-touch-icon" href="./icon.svg" />
  <title>🕯️Nāsaṅsimo</title>
  <style>
    :root {
      --bg: #110f0d;
      --bg-soft: #1a1612;
      --card: #1f1a15;
      --card-2: #26201a;
      --border: rgba(212, 175, 55, 0.24);
      --border-strong: rgba(212, 175, 55, 0.55);
      --gold: #e5c158;
      --gold-dim: #b5923c;
      --text: #f0e8da;
      --muted: #aba08e;
      --up: #ef5b5b;
      --down: #3eb478;
      --warn: #f5b942;
      --sell-bg: rgba(196, 69, 105, 0.22);
      --sell-bd: #e66789;
      --buy-bg: rgba(58, 175, 133, 0.2);
      --buy-bd: #55d4a6;
      --core-bg: rgba(212, 175, 55, 0.16);
      --core-bd: #d4af37;
      --watch-bg: rgba(148, 163, 184, 0.16);
      --watch-bd: #94a3b8;
    }
    * { box-sizing: border-box; -webkit-tap-highlight-color: transparent; }
    body {
      margin: 0;
      font-family: "Noto Serif TC", "Songti TC", "PingFang TC", "Microsoft JhengHei", serif;
      background:
        radial-gradient(circle at 15% 0%, rgba(212, 175, 55, 0.08), transparent 40%),
        radial-gradient(circle at 85% 10%, rgba(168, 76, 52, 0.08), transparent 38%),
        var(--bg);
      color: var(--text);
      line-height: 1.65;
      padding-bottom: 84px;
    }
    .sans {
      font-family: "PingFang TC", "Noto Sans TC", "Microsoft JhengHei", system-ui, sans-serif;
    }
    header.hero {
      position: sticky;
      top: 0;
      z-index: 40;
      background: rgba(17, 15, 13, 0.92);
      backdrop-filter: blur(10px);
      border-bottom: 1px solid var(--border);
      padding: 12px 16px;
    }
    .hero-inner {
      max-width: 980px;
      margin: 0 auto;
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 10px;
    }
    .brand {
      display: flex;
      flex-direction: column;
    }
    .brand-title {
      font-size: 1.25rem;
      font-weight: 700;
      letter-spacing: 1.5px;
      color: var(--gold);
    }
    .brand-sub {
      font-size: 0.76rem;
      color: var(--muted);
      letter-spacing: 0.8px;
    }
    .meta-pill {
      font-size: 0.75rem;
      color: var(--muted);
      border: 1px solid var(--border);
      background: var(--card);
      padding: 4px 10px;
      border-radius: 999px;
      white-space: nowrap;
    }
    main {
      max-width: 980px;
      margin: 0 auto;
      padding: 16px 14px 28px;
    }
    .tab-panel { display: none; animation: fadeIn 0.22s ease; }
    .tab-panel.active { display: block; }
    @keyframes fadeIn { from { opacity: 0; transform: translateY(4px); } to { opacity: 1; transform: translateY(0); } }

    .card {
      background: linear-gradient(180deg, var(--card) 0%, #191511 100%);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 16px;
      margin-bottom: 14px;
      box-shadow: 0 8px 24px rgba(0, 0, 0, 0.28);
    }
    .card-title {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      margin: 0 0 12px;
      font-size: 1.05rem;
      color: var(--gold);
      border-bottom: 1px dashed rgba(212, 175, 55, 0.22);
      padding-bottom: 8px;
    }
    .sub-tabs {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
      margin-bottom: 14px;
    }
    .sub-btn {
      flex: 1 1 auto;
      min-width: 112px;
      padding: 9px 12px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: var(--card);
      color: var(--muted);
      font-size: 0.86rem;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.18s;
      text-align: center;
    }
    .sub-btn.active {
      background: linear-gradient(135deg, rgba(212, 175, 55, 0.24), rgba(158, 127, 44, 0.14));
      color: var(--gold);
      border-color: var(--border-strong);
      box-shadow: 0 0 0 1px rgba(212, 175, 55, 0.2);
    }
    .sub-panel { display: none; }
    .sub-panel.active { display: block; animation: fadeIn 0.18s ease; }

    /* 燈號與指標 */
    .light-banner {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      padding: 14px 16px;
      border-radius: 12px;
      margin-bottom: 12px;
      border: 1px solid var(--border);
    }
    .light-red { background: rgba(239, 91, 91, 0.14); border-color: rgba(239, 91, 91, 0.48); }
    .light-yellow { background: rgba(245, 185, 66, 0.14); border-color: rgba(245, 185, 66, 0.48); }
    .light-green { background: rgba(62, 180, 120, 0.14); border-color: rgba(62, 180, 120, 0.48); }

    .big-num { font-size: 1.55rem; font-weight: 700; letter-spacing: 0.5px; }
    .up { color: var(--up); }
    .down { color: var(--down); }
    .gold { color: var(--gold); }
    .muted { color: var(--muted); }

    .grid-4 {
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 10px;
    }
    .grid-2 {
      display: grid;
      grid-template-columns: repeat(2, 1fr);
      gap: 12px;
    }
    @media (max-width: 720px) {
      .grid-4 { grid-template-columns: repeat(2, 1fr); }
      .grid-2 { grid-template-columns: 1fr; }
    }
    .mini-box {
      background: var(--card-2);
      border: 1px solid rgba(212, 175, 55, 0.16);
      border-radius: 10px;
      padding: 10px 12px;
    }
    .mini-label { font-size: 0.78rem; color: var(--muted); }
    .mini-val { font-size: 1.05rem; font-weight: 700; margin-top: 2px; }
    .mini-sub { font-size: 0.8rem; margin-top: 2px; }

    /* 圖表 */
    .chart-wrap {
      width: 100%;
      background: #14110e;
      border: 1px solid rgba(212, 175, 55, 0.18);
      border-radius: 12px;
      padding: 10px 8px 6px;
      margin: 10px 0 12px;
    }
    .chart-legend {
      display: flex;
      flex-wrap: wrap;
      gap: 14px;
      font-size: 0.76rem;
      color: var(--muted);
      padding: 0 6px 6px;
    }
    .dot { display: inline-block; width: 10px; height: 3px; vertical-align: middle; margin-right: 4px; border-radius: 2px; }

    /* 白話列點與結論卡 */
    ul.clue-list {
      margin: 0;
      padding-left: 18px;
    }
    ul.clue-list li {
      margin-bottom: 8px;
      font-size: 0.94rem;
    }
    .verdict-box {
      border-radius: 14px;
      padding: 16px;
      border: 1px solid var(--border-strong);
      background: linear-gradient(135deg, rgba(212, 175, 55, 0.14), rgba(31, 26, 21, 0.95));
    }
    .btn-row {
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-top: 12px;
    }
    .cta-btn {
      display: inline-flex;
      align-items: center;
      justify-content: center;
      gap: 6px;
      padding: 10px 16px;
      border-radius: 10px;
      border: 1px solid var(--border-strong);
      background: linear-gradient(135deg, #c99c35, #9a7120);
      color: #16120c;
      font-weight: 700;
      font-size: 0.9rem;
      cursor: pointer;
    }
    .cta-btn.secondary {
      background: var(--card-2);
      color: var(--gold);
      border-color: var(--border);
    }
    .cta-btn.small {
      padding: 6px 12px;
      font-size: 0.82rem;
    }

    /* 股票卡片 */
    .stock-card {
      background: var(--card-2);
      border: 1px solid rgba(212, 175, 55, 0.18);
      border-radius: 12px;
      padding: 13px 14px;
      margin-bottom: 10px;
    }
    .stock-head {
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      gap: 8px;
      flex-wrap: wrap;
    }
    .stock-name {
      font-size: 1.02rem;
      font-weight: 700;
      color: var(--text);
    }
    .stock-price {
      text-align: right;
      font-weight: 700;
    }
    .badge {
      display: inline-block;
      padding: 2px 8px;
      border-radius: 999px;
      font-size: 0.74rem;
      font-weight: 700;
      border: 1px solid transparent;
      margin-right: 4px;
      margin-top: 4px;
    }
    .b-sell { background: var(--sell-bg); border-color: var(--sell-bd); color: #ff9ab5; }
    .b-buy { background: var(--buy-bg); border-color: var(--buy-bd); color: #7ef0c7; }
    .b-core { background: var(--core-bg); border-color: var(--core-bd); color: var(--gold); }
    .b-watch { background: var(--watch-bg); border-color: var(--watch-bd); color: #cbd5e1; }
    .reason-text {
      margin-top: 8px;
      font-size: 0.88rem;
      color: #dfd6c7;
      background: rgba(0, 0, 0, 0.22);
      padding: 8px 10px;
      border-radius: 8px;
      border-left: 3px solid var(--gold-dim);
    }
    .kv-row {
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      margin-top: 8px;
      font-size: 0.82rem;
      color: var(--muted);
    }

    /* 暗號解鎖門鎖 */
    .vault-box {
      text-align: center;
      padding: 24px 16px;
      border: 1px dashed var(--border-strong);
      border-radius: 14px;
      background: rgba(212, 175, 55, 0.05);
    }
    .vault-input {
      width: 100%;
      max-width: 320px;
      padding: 10px 12px;
      border-radius: 10px;
      border: 1px solid var(--border-strong);
      background: #14110e;
      color: var(--text);
      font-size: 0.95rem;
      margin: 10px auto;
      display: block;
    }
    .vault-bar {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 8px;
      background: rgba(212, 175, 55, 0.09);
      border: 1px solid var(--border);
      padding: 10px 12px;
      border-radius: 10px;
      margin-bottom: 12px;
      font-size: 0.83rem;
    }

    /* 除息月曆 */
    .cal-grid {
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 10px;
    }
    @media (max-width: 680px) {
      .cal-grid { grid-template-columns: repeat(2, 1fr); }
    }
    .cal-month {
      background: var(--card-2);
      border: 1px solid rgba(212, 175, 55, 0.18);
      border-radius: 10px;
      padding: 10px;
      min-height: 92px;
    }
    .cal-month.current-m {
      border-color: var(--gold);
      box-shadow: 0 0 0 1px rgba(229, 193, 88, 0.25);
    }
    .cal-m-title {
      font-size: 0.86rem;
      font-weight: 700;
      color: var(--gold);
      margin-bottom: 6px;
      display: flex;
      justify-content: space-between;
    }
    .cal-chip {
      font-size: 0.78rem;
      padding: 4px 7px;
      border-radius: 6px;
      background: rgba(212, 175, 55, 0.12);
      margin-bottom: 5px;
      border-left: 2px solid var(--gold);
    }

    /* 教學卡片 */
    .filter-pills {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
      margin-bottom: 12px;
    }
    .pill-btn {
      padding: 5px 12px;
      border-radius: 999px;
      border: 1px solid var(--border);
      background: var(--card-2);
      color: var(--muted);
      font-size: 0.8rem;
      cursor: pointer;
    }
    .pill-btn.active {
      background: var(--gold);
      color: #16120c;
      font-weight: 700;
      border-color: var(--gold);
    }
    .lesson-card {
      background: var(--card-2);
      border: 1px solid rgba(212, 175, 55, 0.22);
      border-radius: 12px;
      padding: 14px;
      margin-bottom: 12px;
    }
    .lesson-tip {
      margin-top: 10px;
      padding: 8px 10px;
      border-radius: 8px;
      background: rgba(212, 175, 55, 0.11);
      color: var(--gold);
      font-size: 0.84rem;
    }

    /* 底部固定導覽列（手機 APP 體驗） */
    nav.bottom-nav {
      position: fixed;
      left: 0;
      right: 0;
      bottom: 0;
      z-index: 50;
      background: rgba(17, 15, 13, 0.96);
      backdrop-filter: blur(12px);
      border-top: 1px solid var(--border);
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      padding-bottom: env(safe-area-inset-bottom, 0px);
    }
    .nav-btn {
      background: none;
      border: none;
      color: var(--muted);
      padding: 10px 4px 9px;
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 2px;
      cursor: pointer;
      font-size: 0.74rem;
      font-family: inherit;
    }
    .nav-btn .ico { font-size: 1.25rem; line-height: 1.1; }
    .nav-btn.active {
      color: var(--gold);
      font-weight: 700;
      background: rgba(212, 175, 55, 0.08);
    }

    .budget-input-row {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 8px;
      margin: 10px 0 14px;
      padding: 10px 12px;
      background: rgba(0,0,0,0.25);
      border-radius: 10px;
      border: 1px solid var(--border);
    }
    .budget-input-row input {
      width: 130px;
      padding: 6px 10px;
      border-radius: 8px;
      border: 1px solid var(--border-strong);
      background: #14110e;
      color: var(--gold);
      font-weight: 700;
      font-size: 0.95rem;
    }
    .empty-state {
      text-align: center;
      padding: 26px 14px;
      color: var(--muted);
      border: 1px dashed rgba(212, 175, 55, 0.25);
      border-radius: 12px;
    }
  </style>
</head>
<body>
  <header class="hero">
    <div class="hero-inner">
      <div class="brand">
        <div class="brand-title">🕯️Nāsaṅsimo</div>
        <div class="brand-sub sans">開始推理吧・古風雙軌選股密卷</div>
      </div>
      <div class="meta-pill sans" id="header-date">載入中...</div>
    </div>
  </header>

  <main class="sans">
    <!-- ==================== 分頁 1：大盤趨勢與局勢 ==================== -->
    <section id="tab1" class="tab-panel active">
      <div class="card">
        <h2 class="card-title">
          <span>🏮 第一卷・台股大盤走勢與多空燈號</span>
          <span id="taiex-date-tag" class="muted" style="font-size:0.78rem;"></span>
        </h2>
        <div id="market-light-box" class="light-banner"></div>
        <div class="chart-wrap">
          <div class="chart-legend">
            <span><i class="dot" style="background:#e5c158;"></i>加權指數收盤</span>
            <span><i class="dot" style="background:#ef5b5b;"></i>20 日均線（月線）</span>
            <span><i class="dot" style="background:#3eb478;"></i>100 日均線（近似 20 週線）</span>
          </div>
          <div id="taiex-chart"></div>
        </div>
        <div class="grid-4" id="us-market-grid"></div>
      </div>

      <div class="card">
        <h2 class="card-title"><span>📜 今日白話局勢判讀（含美股連動）</span></h2>
        <ul class="clue-list" id="market-bullets"></ul>
      </div>

      <div class="card">
        <h2 class="card-title">
          <span>🗓️ 近 14 天除息快報（避免誤把除息跳空當大跌）</span>
          <button class="cta-btn secondary small" onclick="goTab('tab3','sub-cal')">看完整月曆</button>
        </h2>
        <div id="exdiv-14d-list"></div>
      </div>

      <div class="verdict-box" id="tab1-verdict"></div>
    </section>

    <!-- ==================== 分頁 2：推薦選股 ==================== -->
    <section id="tab2" class="tab-panel">
      <div class="sub-tabs">
        <button class="sub-btn active" data-sub="sub1" onclick="switchSub('tab2','sub1')">🔎 1 雙軌共鳴</button>
        <button class="sub-btn" data-sub="sub2" onclick="switchSub('tab2','sub2')">⚔️ 2 恩如劍譜</button>
        <button class="sub-btn" data-sub="sub3" onclick="switchSub('tab2','sub3')">📜 3 大俠心法</button>
        <button class="sub-btn" data-sub="sub4" onclick="switchSub('tab2','sub4')">💰 4 今日買股配置</button>
      </div>

      <div id="sub1" class="sub-panel active">
        <div class="card">
          <h2 class="card-title"><span>🔎 雙軌共鳴（林恩如趨勢 × 大俠息收）</span></h2>
          <p class="muted" style="font-size:0.85rem;margin-top:0;">
            同時考量「均線趨勢走穩」與「殖利率合理／便宜」的標的。兩派本來一順勢、一逢低，能同時符合代表體質與趨勢較均衡。
          </p>
          <div id="dual-list"></div>
        </div>
      </div>

      <div id="sub2" class="sub-panel">
        <div class="card">
          <h2 class="card-title"><span>⚔️ 恩如劍譜（右側波段起漲池）</span></h2>
          <p class="muted" style="font-size:0.85rem;margin-top:0;">
            篩選條件：5 日均量 ≥ 500 張、股價 ≥ 10 元、站上 20 日與翻揚 20 週均線、創近 20 日新高且量比 ≥ 1.5 倍。波段單務必嚴守破線停損。
          </p>
          <div id="lin-list"></div>
        </div>
      </div>

      <div id="sub3" class="sub-panel">
        <div class="card">
          <h2 class="card-title"><span>📜 大俠心法（左側存股便宜池）</span></h2>
          <p class="muted" style="font-size:0.85rem;margin-top:0;">
            依據預估全年股利換算目前殖利率位階。存股追求「好標的打折時分批撿」，越跌殖利率越高，切勿拿去追高殺低。
          </p>
          <div id="daxia-list"></div>
        </div>
      </div>

      <div id="sub4" class="sub-panel">
        <div class="card">
          <h2 class="card-title"><span>💰 子分頁 4・今日買股配置與佔比推理</span></h2>
          <div id="sub4-content"></div>
          <div class="btn-row" style="margin-top:16px;padding-top:12px;border-top:1px dashed var(--border);">
            <button class="cta-btn secondary" onclick="goTab('tab3','sub5')">
              ⚖️ 今日如果打算賣股 👉 前往子分頁 5（今日賣股計畫）
            </button>
          </div>
        </div>
      </div>
    </section>

    <!-- ==================== 分頁 3：私房庫存 ==================== -->
    <section id="tab3" class="tab-panel">
      <div class="sub-tabs">
        <button class="sub-btn active" data-sub="sub-hold" onclick="switchSub('tab3','sub-hold')">📦 庫存總覽</button>
        <button class="sub-btn" data-sub="sub5" onclick="switchSub('tab3','sub5')">⚖️ 5 今日賣股計畫</button>
        <button class="sub-btn" data-sub="sub-cal" onclick="switchSub('tab3','sub-cal')">📅 完整除息月曆</button>
      </div>

      <div id="vault-status-bar"></div>

      <div id="sub-hold" class="sub-panel active">
        <div class="card">
          <h2 class="card-title"><span>📦 私房庫存總覽（依 可賣出 → 可買進 → 需觀察 整合排序）</span></h2>
          <div id="portfolio-summary"></div>
          <div id="portfolio-list"></div>
        </div>
      </div>

      <div id="sub5" class="sub-panel">
        <div class="card">
          <h2 class="card-title"><span>⚖️ 子分頁 5・今日賣股計畫與減碼佔比</span></h2>
          <p class="muted" style="font-size:0.85rem;margin-top:0;">
            核心存股（如 0050、0056、00878、00919、2603、2886）已自動鎖定保護、原則不賣；本區僅針對「波段股」與「慢慢賣標的」提供紀律減碼比例。
          </p>
          <div id="sub5-content"></div>
        </div>
      </div>

      <div id="sub-cal" class="sub-panel">
        <div class="card">
          <h2 class="card-title"><span>📅 完整除息月曆（1～12 月領息行事曆）</span></h2>
          <p class="muted" style="font-size:0.85rem;margin-top:0;">
            整合你的庫存常態配息月份與證交所／櫃買中心最新公告除息日；解鎖庫存後會自動依你的股數試算預估現金股利。
          </p>
          <div id="div-calendar-box"></div>
        </div>
      </div>
    </section>

    <!-- ==================== 分頁 4：新手教學 ==================== -->
    <section id="tab4" class="tab-panel">
      <div class="card">
        <h2 class="card-title"><span>📖 第四卷・超級小白投資手札</span></h2>
        <input id="lesson-search" class="vault-input" style="max-width:100%;margin:0 0 10px;" type="text" placeholder="🔍 搜尋關鍵字（例如：均線、除息、殖利率、美股）..." oninput="renderLessons()" />
        <div class="filter-pills" id="lesson-pills"></div>
        <div id="lesson-list"></div>
      </div>
    </section>
  </main>

  <nav class="bottom-nav sans">
    <button class="nav-btn active" data-tab="tab1" onclick="goTab('tab1')">
      <span class="ico">🏮</span><span>大盤局勢</span>
    </button>
    <button class="nav-btn" data-tab="tab2" onclick="goTab('tab2')">
      <span class="ico">🔎</span><span>推薦選股</span>
    </button>
    <button class="nav-btn" data-tab="tab3" onclick="goTab('tab3')">
      <span class="ico">📜</span><span>私房庫存</span>
    </button>
    <button class="nav-btn" data-tab="tab4" onclick="goTab('tab4')">
      <span class="ico">📖</span><span>新手教學</span>
    </button>
  </nav>

  <script id="public-data" type="application/json">__PUBLIC_DATA_JSON__</script>
  <script>
    const DATA = JSON.parse(document.getElementById("public-data").textContent);
    const APPS_SCRIPT_BASE = "__APPS_SCRIPT_URL__";
    const CORE_NO_SELL = new Set(["0050", "0056", "00878", "00919", "2603", "2886"]);

    let vaultState = {
      unlocked: false,
      loading: false,
      error: "",
      updatedAt: "",
      rows: [],
      evaluated: [],
      buyBudget: 10000
    };
    let activeLessonCat = "全部";

    /* ==================== 分頁切換 ==================== */
    function goTab(tabId, subId) {
      document.querySelectorAll(".tab-panel").forEach(el => el.classList.remove("active"));
      document.getElementById(tabId).classList.add("active");
      document.querySelectorAll(".nav-btn").forEach(btn => {
        btn.classList.toggle("active", btn.dataset.tab === tabId);
      });
      if (subId) switchSub(tabId, subId);
      window.scrollTo({ top: 0, behavior: "smooth" });
    }

    function switchSub(tabId, subId) {
      const container = document.getElementById(tabId);
      container.querySelectorAll(".sub-panel").forEach(el => el.classList.remove("active"));
      container.querySelectorAll(".sub-btn").forEach(btn => {
        btn.classList.toggle("active", btn.dataset.sub === subId);
      });
      const target = document.getElementById(subId);
      if (target) target.classList.add("active");
    }

    /* ==================== 格式化小幫手 ==================== */
    const fmtNum = (n, d = 2) => (n === null || n === undefined || isNaN(n)) ? "-" : Number(n).toLocaleString("zh-TW", { minimumFractionDigits: d, maximumFractionDigits: d });
    const fmtInt = (n) => (n === null || n === undefined || isNaN(n)) ? "0" : Math.round(Number(n)).toLocaleString("zh-TW");
    const signCls = (n) => Number(n) > 0 ? "up" : (Number(n) < 0 ? "down" : "muted");
    const fmtSign = (n, d = 2, suffix = "") => {
      if (n === null || n === undefined || isNaN(n)) return "-";
      const v = Number(n);
      return (v > 0 ? "+" : "") + fmtNum(v, d) + suffix;
    };

    /* ==================== 分頁 1：大盤、圖表、美股、除息快報 ==================== */
    function renderTab1() {
      const m = DATA.market_status;
      document.getElementById("header-date").textContent = "資料日 " + DATA.market_date;
      document.getElementById("taiex-date-tag").textContent = "最新收盤 " + m.date;

      const lightBox = document.getElementById("market-light-box");
      lightBox.className = "light-banner light-" + m.light_code;
      lightBox.innerHTML = `
        <div>
          <div style="font-weight:700;font-size:1.02rem;">${m.light_label}</div>
          <div class="muted" style="font-size:0.82rem;margin-top:2px;">
            20 日均線：${fmtNum(m.ma20, 0)} ｜ 100 日均線：${fmtNum(m.ma100, 0)}
          </div>
        </div>
        <div style="text-align:right;">
          <div class="big-num ${signCls(m.change)}">${fmtNum(m.close, 2)}</div>
          <div class="${signCls(m.change)}" style="font-size:0.88rem;font-weight:700;">
            ${fmtSign(m.change, 2)}（${fmtSign(m.change_pct, 2, "%")}）
          </div>
        </div>
      `;

      renderTaiexChart(m.history || []);

      // 美股四大指數
      const usGrid = document.getElementById("us-market-grid");
      usGrid.innerHTML = (DATA.us_markets || []).map(u => `
        <div class="mini-box">
          <div class="mini-label">${u.label}</div>
          <div class="mini-val">${u.ok ? fmtNum(u.close, 2) : "暫無"}</div>
          <div class="mini-sub ${u.ok ? signCls(u.change_pct) : "muted"}">
            ${u.ok ? fmtSign(u.change_pct, 2, "%") + "（" + u.date + "）" : "美股休市或連線逾時"}
          </div>
        </div>
      `).join("");

      // 白話列點
      const nav = DATA.narrative;
      document.getElementById("market-bullets").innerHTML = (nav.bullets || [])
        .map(b => `<li>${b}</li>`).join("");

      // 結論與跳轉按鈕
      const vBox = document.getElementById("tab1-verdict");
      const buyBtn = `<button class="cta-btn" onclick="goTab('tab2','sub4')">💰 前往子分頁 4：看今日買股配置</button>`;
      const sellBtn = `<button class="cta-btn secondary" onclick="goTab('tab3','sub5')">⚖️ 前往子分頁 5：檢查賣出防守</button>`;
      vBox.innerHTML = `
        <div class="gold" style="font-weight:700;font-size:1.05rem;">🕯️ 今日推論結論：${nav.conclusion_title}</div>
        <p style="margin:8px 0 0;font-size:0.92rem;color:#e8dfd0;">${nav.conclusion_desc}</p>
        <div class="btn-row">
          ${nav.conclusion_code === "cautious" ? sellBtn + buyBtn : buyBtn + sellBtn}
        </div>
      `;

      renderExDiv14d();
    }

    function renderTaiexChart(hist) {
      const box = document.getElementById("taiex-chart");
      if (!hist.length) {
        box.innerHTML = `<div class="empty-state">尚無走勢資料</div>`;
        return;
      }
      const W = 760, H = 220, padL = 52, padR = 14, padT = 14, padB = 26;
      const vals = [];
      hist.forEach(p => {
        vals.push(p.c);
        if (p.m20) vals.push(p.m20);
        if (p.m100) vals.push(p.m100);
      });
      const minV = Math.min(...vals) * 0.992;
      const maxV = Math.max(...vals) * 1.008;
      const span = (maxV - minV) || 1;
      const xOf = (i) => padL + (i / Math.max(hist.length - 1, 1)) * (W - padL - padR);
      const yOf = (v) => padT + (1 - (v - minV) / span) * (H - padT - padB);

      const pathOf = (key) => {
        let d = "";
        hist.forEach((p, i) => {
          if (p[key] === null || p[key] === undefined) return;
          d += (d ? " L " : "M ") + xOf(i).toFixed(1) + " " + yOf(p[key]).toFixed(1);
        });
        return d;
      };

      const closePath = pathOf("c");
      const areaPath = closePath + ` L ${xOf(hist.length - 1).toFixed(1)} ${(H - padB).toFixed(1)} L ${xOf(0).toFixed(1)} ${(H - padB).toFixed(1)} Z`;

      // Y 軸 4 條參考線
      let gridHtml = "";
      for (let i = 0; i <= 3; i++) {
        const v = minV + (span * i / 3);
        const y = yOf(v);
        gridHtml += `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="rgba(212,175,55,0.12)" stroke-dasharray="3,4" />`;
        gridHtml += `<text x="${padL - 6}" y="${y + 4}" text-anchor="end" fill="#9a8f7e" font-size="11">${Math.round(v).toLocaleString()}</text>`;
      }
      // X 軸日期（頭、中、尾）
      const idxs = [0, Math.floor(hist.length / 2), hist.length - 1];
      let xLabels = "";
      idxs.forEach(idx => {
        const p = hist[idx];
        if (!p) return;
        xLabels += `<text x="${xOf(idx)}" y="${H - 6}" text-anchor="middle" fill="#9a8f7e" font-size="11">${p.d.slice(5)}</text>`;
      });

      box.innerHTML = `
        <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;">
          <defs>
            <linearGradient id="taiexFill" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stop-color="#e5c158" stop-opacity="0.28"/>
              <stop offset="100%" stop-color="#e5c158" stop-opacity="0.01"/>
            </linearGradient>
          </defs>
          ${gridHtml}
          <path d="${areaPath}" fill="url(#taiexFill)" />
          <path d="${pathOf("m100")}" fill="none" stroke="#3eb478" stroke-width="1.8" stroke-dasharray="5,4" />
          <path d="${pathOf("m20")}" fill="none" stroke="#ef5b5b" stroke-width="1.8" stroke-dasharray="4,3" />
          <path d="${closePath}" fill="none" stroke="#e5c158" stroke-width="2.4" />
          ${xLabels}
        </svg>
      `;
    }

    function renderExDiv14d() {
      const box = document.getElementById("exdiv-14d-list");
      const ownedSet = new Set((vaultState.rows || []).map(r => r.stock_id));
      const divMetaIds = new Set((DATA.daxia_list || []).map(x => x.stock_id));
      const list = (DATA.upcoming_exdiv || []).filter(x => x.days_left >= 0 && x.days_left <= 14);

      // 優先排序：你的庫存 → 大俠關注存股 → 其他上市櫃
      const prioritized = [...list].sort((a, b) => {
        const pa = ownedSet.has(a.stock_id) ? 2 : (divMetaIds.has(a.stock_id) ? 1 : 0);
        const pb = ownedSet.has(b.stock_id) ? 2 : (divMetaIds.has(b.stock_id) ? 1 : 0);
        if (pb !== pa) return pb - pa;
        return a.days_left - b.days_left;
      });

      if (!prioritized.length) {
        box.innerHTML = `<div class="muted" style="font-size:0.88rem;">未來 14 天內證交所／櫃買預告表暫無除息事件，安心看盤即可。</div>`;
        return;
      }

      const showItems = prioritized.slice(0, 8);
      box.innerHTML = showItems.map(x => {
        const isOwned = ownedSet.has(x.stock_id);
        const isWatch = divMetaIds.has(x.stock_id);
        return `
          <div class="stock-card" style="padding:10px 12px;margin-bottom:8px;${isOwned ? "border-color:var(--gold);" : ""}">
            <div class="stock-head">
              <div>
                <span class="stock-name">${x.stock_id} ${x.name}</span>
                ${isOwned ? '<span class="badge b-core">⭐ 你的庫存</span>' : (isWatch ? '<span class="badge b-buy">關注存股</span>' : '')}
              </div>
              <div style="text-align:right;font-size:0.86rem;">
                <span class="gold" style="font-weight:700;">${x.ex_date}</span>
                <span class="muted">（${x.days_left === 0 ? "就是今天" : x.days_left + " 天後"}）</span>
              </div>
            </div>
            <div class="kv-row">
              <span>每股現金股利：<strong class="gold">${x.cash_div > 0 ? x.cash_div.toFixed(2) + " 元" : "依公告"}</strong></span>
              <span>新手提醒：除息日股價會先扣除配息金額，開低不是暴跌喔！</span>
            </div>
          </div>
        `;
      }).join("");
    }

    /* ==================== 分頁 2：子分頁 1～3 ==================== */
    function renderTab2Public() {
      // 子分頁 1：雙軌共鳴
      const dualBox = document.getElementById("dual-list");
      const dual = DATA.dual_list || [];
      if (!dual.length) {
        dualBox.innerHTML = `
          <div class="empty-state">
            <div style="font-size:1.3rem;margin-bottom:6px;">🌫️ 今日盤面迷霧重重，雙軌尚未交會</div>
            <div style="font-size:0.86rem;">林恩如追突破、大俠撿便宜，兩者同時成立本就稀少；可先分開參考「恩如劍譜」或「大俠心法」。</div>
          </div>
        `;
      } else {
        dualBox.innerHTML = dual.map(x => `
          <div class="stock-card">
            <div class="stock-head">
              <div>
                <div class="stock-name">${x.stock_id} ${x.name}</div>
                <span class="badge b-core">${x.match_level}</span>
                <span class="badge b-buy">${x.zone}｜殖利率 ${x.est_yield_pct.toFixed(2)}%</span>
              </div>
              <div class="stock-price">
                <div style="font-size:1.05rem;">${fmtNum(x.close, 2)}</div>
                <div class="${signCls(x.chg_pct)}" style="font-size:0.82rem;">${fmtSign(x.chg_pct, 2, "%")}</div>
              </div>
            </div>
            <div class="kv-row">
              <span>20 日線：${fmtNum(x.ma20, 2)}</span>
              <span>20 週線：${fmtNum(x.wma20, 2)}</span>
              <span>配息頻率：${x.freq}</span>
            </div>
            <div class="reason-text">${x.dual_reason}</div>
          </div>
        `).join("");
      }

      // 子分頁 2：林恩如
      const linBox = document.getElementById("lin-list");
      const lin = DATA.lin_list || [];
      if (!lin.length) {
        linBox.innerHTML = `<div class="empty-state">今日全台股無同時滿足「站上 20 週線＋突破 20 日高＋爆量 1.5 倍」的波段標的，空手觀望也是紀律。</div>`;
      } else {
        linBox.innerHTML = lin.map(x => `
          <div class="stock-card">
            <div class="stock-head">
              <div>
                <div class="stock-name">${x.stock_id} ${x.name}</div>
                <span class="badge b-buy">量比 ${fmtNum(x.vol_ratio, 2)}x</span>
                <span class="badge b-core">突破 20 日高</span>
              </div>
              <div class="stock-price">
                <div style="font-size:1.05rem;">${fmtNum(x.close, 2)}</div>
                <div class="${signCls(x.chg_pct)}" style="font-size:0.82rem;">${fmtSign(x.chg_pct, 2, "%")}</div>
              </div>
            </div>
            <div class="kv-row">
              <span>20 日線：${fmtNum(x.ma20, 2)}</span>
              <span>20 週線：${fmtNum(x.wma20, 2)}（翻揚）</span>
              <span>近 20 日前高：${fmtNum(x.high20, 2)}</span>
            </div>
            <div class="reason-text">${x.reason}</div>
          </div>
        `).join("");
      }

      // 子分頁 3：大俠心法
      const daxBox = document.getElementById("daxia-list");
      const dax = DATA.daxia_list || [];
      if (!dax.length) {
        daxBox.innerHTML = `<div class="empty-state">尚無存股觀察清單（請確認 data/dividend_meta.csv）。</div>`;
      } else {
        daxBox.innerHTML = dax.map(x => {
          const zCls = x.zone.includes("便宜") ? "b-buy" : (x.zone.includes("合理") ? "b-core" : "b-watch");
          return `
            <div class="stock-card">
              <div class="stock-head">
                <div>
                  <div class="stock-name">${x.stock_id} ${x.name}</div>
                  <span class="badge ${zCls}">${x.zone}</span>
                  <span class="badge b-watch">${x.freq}</span>
                  ${x.is_black_k ? '<span class="badge b-buy">昨日收黑K</span>' : ''}
                </div>
                <div class="stock-price">
                  <div style="font-size:1.05rem;">${fmtNum(x.close, 2)}</div>
                  <div class="gold" style="font-size:0.84rem;">預估殖利率 ${x.est_yield_pct.toFixed(2)}%</div>
                </div>
              </div>
              <div class="kv-row">
                <span>預估年股利：${fmtNum(x.est_dividend, 2)} 元</span>
                <span>配息月份：${x.pay_months ? x.pay_months.replace(/;/g, "、") + " 月" : "依公告"}</span>
              </div>
              <div class="reason-text">${x.reason}</div>
            </div>
          `;
        }).join("");
      }
    }

    /* ==================== 私密層：Google Apps Script 暗號解鎖 ==================== */
    function renderVaultLockUI(targetLabel) {
      return `
        <div class="vault-box">
          <div style="font-size:1.5rem;margin-bottom:6px;">🔐</div>
          <div class="gold" style="font-weight:700;font-size:1.02rem;">輸入暗號，開啟${targetLabel}</div>
          <p class="muted" style="font-size:0.84rem;max-width:460px;margin:6px auto 12px;">
            你的個人持股不會寫在公開網站裡。輸入你在 Google Apps Script 設定的暗號，瀏覽器將直接連線你的私人試算表即時計算。
          </p>
          <input type="password" id="vault-key-input" class="vault-input" placeholder="請輸入你的自訂暗號..." onkeydown="if(event.key==='Enter') unlockVault()" />
          <label style="display:inline-flex;align-items:center;gap:6px;font-size:0.82rem;color:var(--muted);margin-bottom:12px;cursor:pointer;">
            <input type="checkbox" id="vault-remember" checked /> 記住暗號在這支手機上（下次免重打）
          </label>
          <div>
            <button class="cta-btn" onclick="unlockVault()">🕯️ 驗證暗號並讀取最新庫存</button>
          </div>
          ${vaultState.error ? `<div class="up" style="margin-top:10px;font-size:0.85rem;">⚠️ ${vaultState.error}</div>` : ""}
        </div>
      `;
    }

    async function unlockVault(savedKey) {
      const inputEl = document.getElementById("vault-key-input");
      const rememberEl = document.getElementById("vault-remember");
      const key = (savedKey !== undefined ? savedKey : (inputEl ? inputEl.value : "")).trim();
      if (!key) {
        vaultState.error = "請先輸入暗號喔！";
        renderPrivateViews();
        return;
      }
      if (!APPS_SCRIPT_BASE) {
        vaultState.error = "尚未設定 Apps Script 網址，請確認 GitHub Secret PORTFOLIO_SHEET_URL。";
        renderPrivateViews();
        return;
      }

      vaultState.loading = true;
      vaultState.error = "";
      renderPrivateViews();

      try {
        const url = APPS_SCRIPT_BASE + "?key=" + encodeURIComponent(key) + "&t=" + Date.now();
        const resp = await fetch(url, { redirect: "follow" });
        const json = await resp.json();
        if (!json.ok) {
          throw new Error(json.error || "暗號驗證失敗");
        }
        if (savedKey === undefined && rememberEl && rememberEl.checked) {
          localStorage.setItem("nasansimo_vault_key", key);
        }
        vaultState.unlocked = true;
        vaultState.loading = false;
        vaultState.updatedAt = new Date().toLocaleTimeString("zh-TW", { hour12: false });
        vaultState.rows = (json.rows || []).map(normalizeRow).filter(r => r.stock_id);
        vaultState.evaluated = evaluatePortfolioJS(vaultState.rows);
        renderExDiv14d();
        renderPrivateViews();
      } catch (err) {
        vaultState.loading = false;
        vaultState.unlocked = false;
        vaultState.error = "讀取失敗：" + err.message;
        if (savedKey !== undefined) {
          localStorage.removeItem("nasansimo_vault_key");
        }
        renderPrivateViews();
      }
    }

    function lockVault() {
      localStorage.removeItem("nasansimo_vault_key");
      vaultState.unlocked = false;
      vaultState.rows = [];
      vaultState.evaluated = [];
      vaultState.error = "";
      renderExDiv14d();
      renderPrivateViews();
    }

    function normalizeRow(r) {
      let sid = String(r.stock_id || "").trim();
      // 防呆：若試算表 0050 被吃掉前導零變成 50 或 878
      if (/^\d{2,3}$/.test(sid)) {
        sid = sid.padStart(4, "0");
      }
      const toNum = (v) => {
        if (v === "" || v === null || v === undefined) return null;
        const n = Number(String(v).replace(/,/g, "").replace(/%/g, "").trim());
        return isNaN(n) ? null : n;
      };
      return {
        stock_id: sid,
        name: String(r.name || "").trim(),
        strategy: String(r.strategy || "波段").trim(),
        shares: toNum(r.shares) || 0,
        avg_cost: toNum(r.avg_cost) || 0,
        custom_stop_pct: toNum(r.custom_stop_pct),
        target_yield_buy: toNum(r.target_yield_buy),
        target_yield_sell: toNum(r.target_yield_sell),
        budget_left: toNum(r.budget_left) || 0
      };
    }

    /* ==================== 前端即時雙軌庫存評估 ==================== */
    function evaluatePortfolioJS(rows) {
      const snap = DATA.market_snapshot || {};
      const divMeta = DATA.dividend_meta_map || {};

      const list = rows.map(r => {
        const s = snap[r.stock_id] || null;
        const dm = divMeta[r.stock_id] || null;
        const close = s ? s.c : r.avg_cost;
        const openP = s ? s.o : close;
        const ma20 = s ? s.m20 : close;
        const wma20 = s ? s.w20 : close;
        const high20 = s ? s.h20 : close;
        const chgPct = s ? s.chg : 0;
        const name = r.name || (s ? s.n : r.stock_id);

        const marketVal = close * r.shares;
        const costVal = r.avg_cost * r.shares;
        const pnlAmt = marketVal - costVal;
        const pnlPct = costVal > 0 ? (pnlAmt / costVal) : 0;

        const estDiv = dm ? dm.est_dividend : 0;
        const estYield = (estDiv > 0 && close > 0) ? (estDiv / close) : 0;
        const isBlackK = close < openP;
        const isCore = (r.strategy === "核心存股") || CORE_NO_SELL.has(r.stock_id);

        // 排序權重：1=可賣出、2=可買進、3=需觀察
        let groupRank = 3;
        let groupLabel = "👀 需觀察";
        let badgeCls = "b-watch";
        let sellPct = 0;
        let actionReason = "";

        if (r.strategy === "慢慢賣") {
          if (close < ma20) {
            groupRank = 1;
            groupLabel = "🚨 可賣出（分批減碼）";
            badgeCls = "b-sell";
            sellPct = 25;
            actionReason = `目前設定為「慢慢賣」，股價 ${fmtNum(close, 2)} 已跌破 20 日均線（${fmtNum(ma20, 2)}），建議分批賣出 20%～30%，配合領息逐步退場。`;
          } else if (high20 > 0 && close >= high20 * 0.99) {
            groupRank = 1;
            groupLabel = "🚨 可賣出（逢高分批）";
            badgeCls = "b-sell";
            sellPct = 25;
            actionReason = `目前設定為「慢慢賣」，股價來到近 20 日高點（${fmtNum(high20, 2)}）附近，適合趁反彈高點分批賣出 20%～30%。`;
          } else {
            groupRank = 3;
            groupLabel = "👀 需觀察（續等賣點）";
            badgeCls = "b-watch";
            actionReason = `股價位於月線（${fmtNum(ma20, 2)}）與近高之間整理，先續抱領息，等創高或破月線再分批出清。`;
          }
        } else if (isCore) {
          const hitYield = (r.target_yield_buy && r.target_yield_buy > 0 && estYield >= r.target_yield_buy);
          const hit0050 = (r.stock_id === "0050" && close < ma20);
          if (hitYield || hit0050) {
            groupRank = 2;
            groupLabel = "💎 可買進（便宜區加碼）";
            badgeCls = "b-buy";
            actionReason = hit0050
              ? `市值型核心存股拉回至 20 日均線（${fmtNum(ma20, 2)}）下方，屬打折區間，適合動用閒錢預算分批買進。`
              : `預估殖利率達 ${(estYield * 100).toFixed(2)}%（已達你設定的 ${(r.target_yield_buy * 100).toFixed(1)}% 便宜門檻）` +
                (isBlackK ? "，且昨日收黑 K 回檔，非常適合分批加碼。" : "，已落入便宜區可分批承接。");
          } else {
            groupRank = 3;
            groupLabel = "🛡️ 核心續抱（原則不賣）";
            badgeCls = "b-core";
            actionReason = estYield > 0
              ? `目前預估殖利率 ${(estYield * 100).toFixed(2)}%，尚未跌到便宜加碼價；核心存股原則不賣，安心續抱領股息。`
              : `核心存股已開啟不賣保護，安心持有累積張數即可。`;
          }
        } else {
          // 波段股
          const hitStop = (r.custom_stop_pct !== null && pnlPct <= r.custom_stop_pct);
          if (hitStop || (wma20 > 0 && close < wma20)) {
            groupRank = 1;
            groupLabel = "🚨 可賣出（紀律出場）";
            badgeCls = "b-sell";
            sellPct = 100;
            actionReason = hitStop
              ? `波段單目前損益 ${(pnlPct * 100).toFixed(1)}%，已觸及你設定的停損線（${(r.custom_stop_pct * 100).toFixed(0)}%），建議紀律賣出剩餘 100% 控管風險。`
              : `波段單股價 ${fmtNum(close, 2)} 跌破長期生命線 20 週均線（${fmtNum(wma20, 2)}），趨勢轉弱，依林恩如紀律建議賣出 100%。`;
          } else if (ma20 > 0 && close < ma20) {
            groupRank = 1;
            groupLabel = "🚨 可賣出（破月線先減碼）";
            badgeCls = "b-sell";
            sellPct = 30;
            actionReason = `波段單跌破短期 20 日均線（${fmtNum(ma20, 2)}），但仍守在 20 週均線（${fmtNum(wma20, 2)}）之上，建議先減碼 30% 鎖利或降風險。`;
          } else {
            groupRank = 3;
            groupLabel = "👀 需觀察（波段續抱）";
            badgeCls = "b-watch";
            actionReason = `股價站穩 20 日線（${fmtNum(ma20, 2)}）與 20 週線（${fmtNum(wma20, 2)}）之上，趨勢未壞，續抱讓獲利奔跑即可。`;
          }
        }

        return {
          ...r,
          name,
          close,
          chgPct,
          ma20,
          wma20,
          marketVal,
          costVal,
          pnlAmt,
          pnlPct,
          estDiv,
          estYield,
          isBlackK,
          isCore,
          groupRank,
          groupLabel,
          badgeCls,
          sellPct,
          actionReason,
          payMonths: dm ? dm.pay_months : "",
          freq: dm ? dm.freq : ""
        };
      });

      // 依「1 可賣出 → 2 可買進 → 3 需觀察」排序
      list.sort((a, b) => a.groupRank - b.groupRank || b.marketVal - a.marketVal);
      return list;
    }

    function renderPrivateViews() {
      const statusBar = document.getElementById("vault-status-bar");
      if (vaultState.loading) {
        statusBar.innerHTML = `<div class="vault-bar">⏳ 正在向 Google 試算表驗證暗號並抓取最新庫存...</div>`;
        document.getElementById("sub4-content").innerHTML = `<div class="empty-state">⏳ 正在連線你的私房試算表...</div>`;
        return;
      }

      if (!vaultState.unlocked) {
        statusBar.innerHTML = "";
        document.getElementById("portfolio-summary").innerHTML = "";
        document.getElementById("portfolio-list").innerHTML = renderVaultLockUI("私房庫存");
        document.getElementById("sub5-content").innerHTML = renderVaultLockUI("今日賣股計畫");
        document.getElementById("sub4-content").innerHTML = renderSub4Locked();
        renderDividendCalendar();
        return;
      }

      statusBar.innerHTML = `
        <div class="vault-bar">
          <span>🔓 已解鎖私房試算表（共 <strong>${vaultState.evaluated.length}</strong> 檔｜最後同步 ${vaultState.updatedAt}）</span>
          <div style="display:flex;gap:6px;">
            <button class="cta-btn secondary small" onclick="refreshVault()">🔄 同步試算表</button>
            <button class="cta-btn secondary small" onclick="lockVault()">🔒 上鎖</button>
          </div>
        </div>
      `;

      renderPortfolioOverview();
      renderSub4Unlocked();
      renderSub5Unlocked();
      renderDividendCalendar();
    }

    function refreshVault() {
      const saved = localStorage.getItem("nasansimo_vault_key");
      if (saved) unlockVault(saved);
      else {
        vaultState.unlocked = false;
        renderPrivateViews();
      }
    }

    /* ==================== 分頁 3：庫存總覽 ==================== */
    function renderPortfolioOverview() {
      const items = vaultState.evaluated;
      const totalVal = items.reduce((s, x) => s + x.marketVal, 0);
      const totalCost = items.reduce((s, x) => s + x.costVal, 0);
      const totalPnl = totalVal - totalCost;
      const totalPct = totalCost > 0 ? (totalPnl / totalCost * 100) : 0;

      const cSell = items.filter(x => x.groupRank === 1).length;
      const cBuy = items.filter(x => x.groupRank === 2).length;
      const cWatch = items.filter(x => x.groupRank === 3).length;

      document.getElementById("portfolio-summary").innerHTML = `
        <div class="grid-4" style="margin-bottom:14px;">
          <div class="mini-box">
            <div class="mini-label">庫存總市值</div>
            <div class="mini-val gold">$${fmtInt(totalVal)}</div>
            <div class="mini-sub muted">投入成本 $${fmtInt(totalCost)}</div>
          </div>
          <div class="mini-box">
            <div class="mini-label">未實現損益</div>
            <div class="mini-val ${signCls(totalPnl)}">${totalPnl >= 0 ? "+" : ""}$${fmtInt(totalPnl)}</div>
            <div class="mini-sub ${signCls(totalPnl)}">${fmtSign(totalPct, 2, "%")}</div>
          </div>
          <div class="mini-box">
            <div class="mini-label">🚨 留意賣出 / 💎 可買</div>
            <div class="mini-val"><span style="color:#ff9ab5;">${cSell} 檔</span> / <span style="color:#7ef0c7;">${cBuy} 檔</span></div>
            <div class="mini-sub muted">已依緊急度由上而下排好</div>
          </div>
          <div class="mini-box">
            <div class="mini-label">🛡️/👀 續抱觀察</div>
            <div class="mini-val">${cWatch} 檔</div>
            <div class="mini-sub muted">核心存股已開啟不賣保護</div>
          </div>
        </div>
      `;

      document.getElementById("portfolio-list").innerHTML = items.map(x => `
        <div class="stock-card">
          <div class="stock-head">
            <div>
              <div class="stock-name">${x.stock_id} ${x.name}</div>
              <span class="badge ${x.badgeCls}">${x.groupLabel}</span>
              <span class="badge b-watch">${x.strategy}</span>
            </div>
            <div class="stock-price">
              <div>現價 ${fmtNum(x.close, 2)} <span class="${signCls(x.chgPct)}" style="font-size:0.8rem;">(${fmtSign(x.chgPct, 2, "%")})</span></div>
              <div class="${signCls(x.pnlAmt)}" style="font-size:0.85rem;">
                ${x.pnlAmt >= 0 ? "+" : ""}${fmtInt(x.pnlAmt)} 元（${fmtSign(x.pnlPct * 100, 1, "%")}）
              </div>
            </div>
          </div>
          <div class="kv-row">
            <span>持股：<strong>${fmtInt(x.shares)} 股</strong></span>
            <span>均價：${fmtNum(x.avg_cost, 2)}</span>
            <span>市值：$${fmtInt(x.marketVal)}</span>
            ${x.estYield > 0 ? `<span>預估殖利率：<strong class="gold">${(x.estYield * 100).toFixed(2)}%</strong></span>` : ""}
            ${x.budget_left > 0 ? `<span>預留加碼金：$${fmtInt(x.budget_left)}</span>` : ""}
          </div>
          <div class="reason-text">${x.actionReason}</div>
        </div>
      `).join("");
    }

    /* ==================== 子分頁 4：今日買股配置 ==================== */
    function renderSub4Locked() {
      const lc = DATA.market_status.light_code;
      const ruleText = lc === "red"
        ? "目前大盤亮紅燈：預設 70% 優先配給庫存便宜存股、30% 配給新推薦波段／共鳴股。"
        : (lc === "yellow"
          ? "目前大盤亮黃燈：波段比重自動砍半（85% 優先給便宜存股、最多 15% 給波段）。"
          : "目前大盤亮綠燈：波段買進自動歸 0%（不追高接刀），僅保留給便宜區核心存股分批。");
      return `
        <div class="reason-text" style="margin-top:0;margin-bottom:14px;">
          <strong>今日大盤資金紀律：</strong>${ruleText}
        </div>
        ${renderVaultLockUI("今日個人買股配置與佔比")}
      `;
    }

    function updateBuyBudget(val) {
      const n = Number(val);
      vaultState.buyBudget = (!isNaN(n) && n >= 0) ? n : 10000;
      renderSub4Unlocked();
    }

    function renderSub4Unlocked() {
      const box = document.getElementById("sub4-content");
      const lc = DATA.market_status.light_code;
      const budget = vaultState.buyBudget;

      // 1. 找出庫存中落入便宜區且可買進的核心存股
      const buyCore = vaultState.evaluated.filter(x => x.groupRank === 2);

      // 2. 找出新推薦標的（優先取「雙軌共鳴」，若無則取「恩如劍譜」前 2 檔，且排除手上已有的慢慢賣）
      const ownedIds = new Set(vaultState.evaluated.map(x => x.stock_id));
      let swingPicks = [];
      if (lc !== "green") {
        const dualPicks = (DATA.dual_list || []).slice(0, 2).map(x => ({
          stock_id: x.stock_id,
          name: x.name,
          close: x.close,
          source: ownedIds.has(x.stock_id) ? "庫存×雙軌共鳴" : "新推薦・雙軌共鳴",
          reason: x.dual_reason
        }));
        if (dualPicks.length) {
          swingPicks = dualPicks;
        } else {
          swingPicks = (DATA.lin_list || []).slice(0, 2).map(x => ({
            stock_id: x.stock_id,
            name: x.name,
            close: x.close,
            source: "新推薦・恩如起漲池",
            reason: x.reason
          }));
        }
      }

      // 3. 套用防呆資金分配公式（紅燈 70/30、黃燈 85/15、綠燈 100/0；若任一邊無標的自動調整）
      let coreTargetPct = lc === "red" ? 70 : (lc === "yellow" ? 85 : 100);
      let swingTargetPct = 100 - coreTargetPct;

      if (!buyCore.length && !swingPicks.length) {
        box.innerHTML = `
          <div class="empty-state">
            <div style="font-size:1.35rem;color:var(--gold);margin-bottom:6px;">🛑 今日建議投入：0%（宜觀望）</div>
            <p style="font-size:0.9rem;margin:0 auto;max-width:480px;">
              今日庫存中沒有標的跌入你設定的便宜加碼區，且${lc === "green" ? "大盤亮綠燈暫停波段追高" : "無符合紀律的新波段訊號"}。<br/>
              對新手來說，<strong>「沒好球就不揮棒、安心保留現金」</strong>就是最穩健的操作！
            </p>
          </div>
        `;
        return;
      }

      if (!buyCore.length) {
        // 只有波段候選、沒有便宜存股 -> 嚴格控管，不把存股額度全灌進波段！
        coreTargetPct = 0;
        swingTargetPct = lc === "red" ? 30 : (lc === "yellow" ? 15 : 0);
      } else if (!swingPicks.length) {
        swingTargetPct = 0;
        // 保留 30% 現金當預備隊，只投入 70% 給便宜存股分批（綠燈時更保守投入 50%）
        coreTargetPct = lc === "green" ? 50 : 70;
      }

      const cashPct = Math.max(0, 100 - coreTargetPct - swingTargetPct);
      const planRows = [];

      if (buyCore.length && coreTargetPct > 0) {
        const eachPct = coreTargetPct / buyCore.length;
        buyCore.forEach(x => {
          const amt = budget * (eachPct / 100);
          const estShares = x.close > 0 ? Math.floor(amt / x.close) : 0;
          planRows.push({
            tag: "💎 優先顧庫存（便宜加碼）",
            badgeCls: "b-buy",
            stock_id: x.stock_id,
            name: x.name,
            close: x.close,
            pct: eachPct,
            amt,
            estShares,
            reason: x.actionReason
          });
        });
      }

      if (swingPicks.length && swingTargetPct > 0) {
        const eachPct = swingTargetPct / swingPicks.length;
        swingPicks.forEach(x => {
          const amt = budget * (eachPct / 100);
          const estShares = x.close > 0 ? Math.floor(amt / x.close) : 0;
          planRows.push({
            tag: "⚔️ " + x.source,
            badgeCls: "b-core",
            stock_id: x.stock_id,
            name: x.name,
            close: x.close,
            pct: eachPct,
            amt,
            estShares,
            reason: x.reason
          });
        });
      }

      const totalInvestPct = coreTargetPct + swingTargetPct;
      box.innerHTML = `
        <div class="grid-4" style="margin-bottom:10px;">
          <div class="mini-box">
            <div class="mini-label">今日建議總投入</div>
            <div class="mini-val gold">${totalInvestPct}%</div>
            <div class="mini-sub muted">約 $${fmtInt(budget * totalInvestPct / 100)}</div>
          </div>
          <div class="mini-box">
            <div class="mini-label">庫存便宜存股</div>
            <div class="mini-val" style="color:#7ef0c7;">${coreTargetPct}%</div>
            <div class="mini-sub muted">${buyCore.length} 檔達標</div>
          </div>
          <div class="mini-box">
            <div class="mini-label">波段／共鳴新機會</div>
            <div class="mini-val gold">${swingTargetPct}%</div>
            <div class="mini-sub muted">${lc === "green" ? "綠燈煞車歸零" : swingPicks.length + " 檔候選"}</div>
          </div>
          <div class="mini-box">
            <div class="mini-label">保留現金預備隊</div>
            <div class="mini-val">${cashPct}%</div>
            <div class="mini-sub muted">留著等更好買點</div>
          </div>
        </div>

        <div class="budget-input-row">
          <span>💵 試算今日打算投入的閒錢預算（新台幣）：</span>
          <input type="number" min="0" step="1000" value="${budget}" onchange="updateBuyBudget(this.value)" />
          <span class="muted" style="font-size:0.8rem;">（改完數字點空白處即重新換算股數，零股也可買）</span>
        </div>

        ${planRows.map(p => `
          <div class="stock-card">
            <div class="stock-head">
              <div>
                <div class="stock-name">${p.stock_id} ${p.name}</div>
                <span class="badge ${p.badgeCls}">${p.tag}</span>
                <span class="badge b-core">建議佔比 ${p.pct.toFixed(1)}%</span>
              </div>
              <div class="stock-price">
                <div class="gold">約投入 $${fmtInt(p.amt)}</div>
                <div class="muted" style="font-size:0.82rem;">參考價 ${fmtNum(p.close, 2)}｜約 ${fmtInt(p.estShares)} 股</div>
              </div>
            </div>
            <div class="reason-text">${p.reason}</div>
          </div>
        `).join("")}
      `;
    }

    /* ==================== 子分頁 5：今日賣股計畫 ==================== */
    function renderSub5Unlocked() {
      const box = document.getElementById("sub5-content");
      const sellList = vaultState.evaluated.filter(x => x.groupRank === 1);
      const coreList = vaultState.evaluated.filter(x => x.isCore);

      let html = "";
      if (!sellList.length) {
        html += `
          <div class="empty-state" style="margin-bottom:14px;">
            <div style="font-size:1.25rem;color:#7ef0c7;margin-bottom:6px;">✅ 今日無賣出訊號（0% 賣出）</div>
            <div style="font-size:0.88rem;">你手上的波段股目前都穩守在均線之上，慢慢賣標的也尚未觸發減碼點，安心續抱即可！</div>
          </div>
        `;
      } else {
        html += sellList.map(x => {
          const sellShares = Math.max(1, Math.round(x.shares * (x.sellPct / 100)));
          return `
            <div class="stock-card" style="border-color:var(--sell-bd);">
              <div class="stock-head">
                <div>
                  <div class="stock-name">${x.stock_id} ${x.name}</div>
                  <span class="badge b-sell">建議賣出佔比：${x.sellPct}%</span>
                  <span class="badge b-watch">${x.strategy}</span>
                </div>
                <div class="stock-price">
                  <div style="color:#ff9ab5;">約賣出 ${fmtInt(sellShares)} 股 / 共 ${fmtInt(x.shares)} 股</div>
                  <div class="${signCls(x.pnlPct)}" style="font-size:0.82rem;">
                    現價 ${fmtNum(x.close, 2)}（帳面 ${fmtSign(x.pnlPct * 100, 1, "%")}）
                  </div>
                </div>
              </div>
              <div class="reason-text">${x.actionReason}</div>
            </div>
          `;
        }).join("");
      }

      if (coreList.length) {
        html += `
          <div class="mini-box" style="margin-top:12px;">
            <div class="gold" style="font-weight:700;font-size:0.88rem;margin-bottom:4px;">🛡️ 已鎖定保護・原則不賣之核心存股（${coreList.length} 檔）</div>
            <div class="muted" style="font-size:0.82rem;">
              ${coreList.map(x => `${x.stock_id} ${x.name}`).join("、")} —— 系統已自動排除於賣出名單外，避免短線波動洗出場。
            </div>
          </div>
        `;
      }
      box.innerHTML = html;
    }

    /* ==================== 分頁 3：完整 12 個月除息月曆 ==================== */
    function renderDividendCalendar() {
      const box = document.getElementById("div-calendar-box");
      const nowMonth = new Date().getMonth() + 1;
      const divMeta = DATA.dividend_meta_map || {};
      const exMap = {};
      (DATA.upcoming_exdiv || []).forEach(e => { exMap[e.stock_id] = e; });

      // 若已解鎖只顯示「個人庫存中有配息者」；未解鎖則顯示公開觀察存股月曆當預覽
      const sourceList = vaultState.unlocked
        ? vaultState.evaluated.filter(x => x.payMonths || x.estDiv > 0)
        : Object.values(divMeta).map(d => ({
            stock_id: d.stock_id,
            name: d.name,
            shares: 0,
            estDiv: d.est_dividend,
            payMonths: d.pay_months,
            freq: d.freq
          }));

      const months = Array.from({ length: 12 }, () => []);
      let estAnnualCash = 0;

      sourceList.forEach(item => {
        const ms = String(item.payMonths || "").split(";").map(s => parseInt(s, 10)).filter(n => n >= 1 && n <= 12);
        const perPayDiv = (ms.length > 0 && item.estDiv > 0) ? (item.estDiv / ms.length) : 0;
        if (vaultState.unlocked && item.shares > 0 && item.estDiv > 0) {
          estAnnualCash += item.shares * item.estDiv;
        }
        ms.forEach(m => {
          const ex = exMap[item.stock_id];
          const exMatch = ex && (parseInt(ex.ex_date.slice(5, 7), 10) === m);
          months[m - 1].push({
            stock_id: item.stock_id,
            name: item.name,
            estCash: vaultState.unlocked ? Math.round(item.shares * perPayDiv) : null,
            exDate: exMatch ? ex.ex_date.slice(5) : null,
            exactDiv: exMatch && ex.cash_div > 0 ? ex.cash_div : null
          });
        });
      });

      const headerNote = vaultState.unlocked
        ? `<div class="mini-box" style="margin-bottom:12px;">
             <span class="muted">依目前持股股數推估全年現金股利總額：</span>
             <strong class="gold" style="font-size:1.1rem;">約 $${fmtInt(estAnnualCash)} 元</strong>
             <span class="muted" style="font-size:0.8rem;">（僅供新手領息節奏參考，實際依各公司當年公告為準）</span>
           </div>`
        : `<div class="mini-box" style="margin-bottom:12px;font-size:0.84rem;">
             💡 目前顯示為「公開熱門存股參考月曆」。解鎖私房庫存後，將自動只列出你的持股並幫你試算每月可領股息金額！
           </div>`;

      box.innerHTML = headerNote + `<div class="cal-grid">` + months.map((arr, idx) => {
        const m = idx + 1;
        const mSum = arr.reduce((s, x) => s + (x.estCash || 0), 0);
        return `
          <div class="cal-month ${m === nowMonth ? "current-m" : ""}">
            <div class="cal-m-title">
              <span>${m} 月 ${m === nowMonth ? "・本月" : ""}</span>
              ${vaultState.unlocked && mSum > 0 ? `<span style="font-size:0.76rem;color:#7ef0c7;">~$${fmtInt(mSum)}</span>` : ""}
            </div>
            ${arr.length ? arr.map(x => `
              <div class="cal-chip">
                <strong>${x.stock_id}</strong> ${x.name}
                ${x.exDate ? `<div style="color:#ff9ab5;font-size:0.72rem;">📌 公告除息 ${x.exDate}${x.exactDiv ? "（配 " + x.exactDiv.toFixed(2) + "）" : ""}</div>` : ""}
                ${x.estCash ? `<div class="muted" style="font-size:0.72rem;">預估領約 $${fmtInt(x.estCash)}</div>` : ""}
              </div>
            `).join("") : `<div class="muted" style="font-size:0.76rem;">本月無預計配息</div>`}
          </div>
        `;
      }).join("") + `</div>`;
    }

    /* ==================== 分頁 4：新手教學卡片 ==================== */
    function renderLessons() {
      const lessons = DATA.lessons || [];
      const cats = ["全部", ...Array.from(new Set(lessons.map(l => l.category)))];
      document.getElementById("lesson-pills").innerHTML = cats.map(c => `
        <button class="pill-btn ${c === activeLessonCat ? "active" : ""}" onclick="setLessonCat('${c}')">${c}</button>
      `).join("");

      const kw = (document.getElementById("lesson-search").value || "").trim().toLowerCase();
      const filtered = lessons.filter(l => {
        const catOk = (activeLessonCat === "全部" || l.category === activeLessonCat);
        const text = (l.title + " " + l.summary + " " + (l.points || []).join(" ") + " " + (l.tip || "")).toLowerCase();
        return catOk && (!kw || text.includes(kw));
      });

      const listEl = document.getElementById("lesson-list");
      if (!filtered.length) {
        listEl.innerHTML = `<div class="empty-state">找不到符合條件的教學卡片，換個關鍵字試試看吧！</div>`;
        return;
      }

      listEl.innerHTML = filtered.map(l => `
        <div class="lesson-card">
          <span class="badge b-core">${l.category}</span>
          <h3 style="margin:6px 0 6px;font-size:1.02rem;color:var(--text);">${l.title}</h3>
          <p style="margin:0 0 8px;font-size:0.9rem;color:#e5dccd;">${l.summary}</p>
          <ul class="clue-list" style="font-size:0.86rem;color:#d6ccb9;">
            ${(l.points || []).map(p => `<li>${p}</li>`).join("")}
          </ul>
          ${l.tip ? `<div class="lesson-tip">💡 小白秘訣：${l.tip}</div>` : ""}
        </div>
      `).join("");
    }

    function setLessonCat(cat) {
      activeLessonCat = cat;
      renderLessons();
    }

    /* ==================== 啟動初始化 ==================== */
    renderTab1();
    renderTab2Public();
    renderLessons();
    renderPrivateViews();

    // 若此手機之前有勾選記住暗號，自動靜默解鎖
    const remembered = localStorage.getItem("nasansimo_vault_key");
    if (remembered) {
      unlockVault(remembered);
    }
  </script>
</body>
</html>
"""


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
    div_meta_df,
    lessons: list[dict],
    apps_script_base_url: str,
    out_dir: str = "docs",
) -> None:
    """輸出純公開、不含個人庫存與暗號的靜態古風網站至 docs/"""
    os.makedirs(out_dir, exist_ok=True)

    # 1. 整理林恩如清單（含新手白話原因）
    lin_list = []
    if lin_df is not None and not lin_df.empty:
        for _, r in lin_df.iterrows():
            vr = float(r.get("vol_ratio", 0) or 0)
            close = float(r["close"])
            ma20 = float(r["ma20_d"])
            wma20 = float(r["wma20"])
            high20 = float(r["high_20d_prev"])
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
                    f"股價收 {close:.2f} 元，站上 20 日線（{ma20:.2f}）與翻揚中的 20 週生命線（{wma20:.2f}），"
                    f"同時突破近 20 日高點（{high20:.2f}）且成交量放大到平時 {vr:.1f} 倍，符合林恩如起漲動能。"
                ),
            })

    # 2. 壓縮全台股最新快照（供前端解鎖庫存後即時計算損益與均線，體積精巧）
    market_snapshot = {}
    for sid, info in latest_map.items():
        c = info.get("close")
        if c is None or c != c:
            continue
        m20 = info.get("ma20_d")
        w20 = info.get("wma20")
        h20 = info.get("high_20d_prev")
        market_snapshot[str(sid)] = {
            "n": str(info.get("name", sid)),
            "c": round(float(c), 2),
            "o": round(float(info.get("open", c) or c), 2),
            "chg": round(float(info.get("chg_pct", 0) or 0), 2),
            "m20": round(float(m20), 2) if (m20 is not None and m20 == m20) else round(float(c), 2),
            "w20": round(float(w20), 2) if (w20 is not None and w20 == w20) else round(float(c), 2),
            "h20": round(float(h20), 2) if (h20 is not None and h20 == h20) else round(float(c), 2),
        }

    # 3. 整理股利表對照（供前端除息月曆與殖利率試算）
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

    safe_json = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    html = (
        HTML_TEMPLATE
        .replace("__PUBLIC_DATA_JSON__", safe_json)
        .replace("__APPS_SCRIPT_URL__", apps_script_base_url.strip())
    )

    with open(os.path.join(out_dir, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)
    with open(os.path.join(out_dir, "icon.svg"), "w", encoding="utf-8") as f:
        f.write(ICON_SVG)
    with open(os.path.join(out_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(MANIFEST_JSON, f, ensure_ascii=False, indent=2)
    with open(os.path.join(out_dir, ".nojekyll"), "w", encoding="utf-8") as f:
        f.write("")

    print(f"已產出公開古風網站至 {out_dir}/index.html（絕不含個人持股與暗號）", flush=True)
