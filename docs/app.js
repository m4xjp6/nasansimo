// ==============================================================================
// Nāsaṅsimo 前端互動核心 (web/app.js)
// ==============================================================================
// 【模組總覽】
//   1. 策略設定表 (STRATEGY_META) ：集中管理 5 種策略標籤、預設紅燈停損(-8%/-10%)與說明
//   2. 共用介面小工具             ：三大法人籌碼膠囊、過熱防雷標籤、30 日迷你 SVG 走勢圖、外部查核鈕
//   3. 分頁 1（大盤局勢）         ：守財箴言、大盤三色燈號、90 日走勢、美股＋VIX、台指期夜盤、14 天除息
//   4. 分頁 2（推薦選股）         ：雙軌共鳴、恩如劍譜、大俠心法、今日買股配置（綠燈選項 A）
//   5. 分頁 3（私房庫存）         ：暗號解鎖、5:3:2 配置條、三策略＋觀察追蹤＋損比紅燈、賣股計畫、除息月曆
//   6. 分頁 4（新手教學）         ：搜尋與分類篩選手札卡片
// ==============================================================================

let DATA = null;
let CORE_NO_SELL = new Set(["0050", "0056", "00878", "00919"]);
let APPS_SCRIPT_BASE = "";

// 【集中設定區】五種試算表 strategy 標籤規則（與後端 strategies.py 100% 同步）
const STRATEGY_META = {
  "穩健領息": {
    label: "🛡️ 穩健領息",
    badgeCls: "b-tag-div",
    defaultStop: null,      // 核心不設機械停損
    reviewLoss: -0.15,      // 達 -15% 提示重檢體質
    ruleHint: "核心不賣｜-15% 重檢體質"
  },
  "價值拉回": {
    label: "💎 價值拉回",
    badgeCls: "b-tag-val",
    defaultStop: -0.10,     // 預設 -10% 硬停損紅燈
    reviewLoss: null,
    ruleHint: "防線 -10% / 破 20 週線"
  },
  "強勢波段": {
    label: "🚀 強勢波段",
    badgeCls: "b-tag-swg",
    defaultStop: -0.08,     // 預設 -8% 硬停損紅燈
    reviewLoss: null,
    ruleHint: "防線 -8% / 破 20 日月線"
  },
  "觀察追蹤": {
    label: "👀 觀察追蹤",
    badgeCls: "b-tag-obs",
    defaultStop: null,      // 自選追蹤清單（均價欄可填目標買價）
    reviewLoss: null,
    ruleHint: "自選觀察｜到目標價或便宜區提醒"
  },
  "預計退場": {
    label: "⏳ 預計退場",
    badgeCls: "b-tag-ext",
    defaultStop: -0.08,
    reviewLoss: null,
    ruleHint: "不加碼｜逢高或破月線分批出"
  }
};

const VIX_HIGH_THRESHOLD = 20.0;
const OVERHEAT_BIAS20_PCT = 15.0;

// 私密庫存解鎖狀態
const vaultState = {
  unlocked: false,
  loading: false,
  error: "",
  updatedAt: "",
  rows: [],
  evaluated: [],
  buyBudget: 10000
};

let activeLessonCat = "全部";
let activeHoldFilter = "全部";
// 預設全部收合：記錄使用者點開的股票代號（庫存總覽與賣股計畫分開記憶）
const expandedHoldIds = new Set();
const expandedSellIds = new Set();
let activeCalTab = "upcoming60"; // "upcoming60" | "radar" | "1"~"12"
let calSearchKw = "";
let calOnlyOwned = false;
let calOnlyHighYield = false;
let currentMotto = null;

/* ==================== 一、數字與通用防呆工具 ==================== */
const fmtNum = (n, d = 2) =>
  n === null || n === undefined || isNaN(n)
    ? "-"
    : Number(n).toLocaleString("zh-TW", { minimumFractionDigits: d, maximumFractionDigits: d });
const fmtInt = (n) =>
  n === null || n === undefined || isNaN(n) ? "0" : Math.round(Number(n)).toLocaleString("zh-TW");
const signCls = (n) => (Number(n) > 0 ? "up" : Number(n) < 0 ? "down" : "muted");
const fmtSign = (n, d = 2, suffix = "") => {
  if (n === null || n === undefined || isNaN(n)) return "-";
  const v = Number(n);
  return (v > 0 ? "+" : "") + fmtNum(v, d) + suffix;
};
const fmtDivLabel = (v) => (v && Number(v) > 0 ? `${Number(v).toFixed(2)} 元` : "依投信／公司公告");

// 停損比例容錯解析（支援試算表填 -0.08、-8、8 或 8%）
function resolveStopPct(rawVal, defaultPct) {
  if (rawVal === null || rawVal === undefined || isNaN(rawVal) || Number(rawVal) === 0) return defaultPct;
  let n = Number(rawVal);
  if (Math.abs(n) > 1) n = n / 100.0;
  return -Math.abs(n);
}

/* ==================== 二、共用介面元件（法人籌碼／過熱警示／迷你圖／查核捷徑） ==================== */
function renderChipsHtml(fLots, tLots, bias20Pct) {
  const pills = [];
  const f = Number(fLots || 0);
  const t = Number(tLots || 0);
  const b = Number(bias20Pct || 0);

  if (f !== 0) {
    pills.push(
      `<span class="chip-pill ${f > 0 ? "chip-buy" : "chip-sell"}">外資 ${f > 0 ? "+" : ""}${fmtInt(f)}張</span>`
    );
  }
  if (t !== 0) {
    pills.push(
      `<span class="chip-pill ${t > 0 ? "chip-buy" : "chip-sell"}">投信 ${t > 0 ? "+" : ""}${fmtInt(t)}張</span>`
    );
  }
  if (b >= OVERHEAT_BIAS20_PCT) {
    pills.push(
      `<span class="chip-pill chip-hot">🔥 短線過熱（乖離 +${b.toFixed(1)}%）勿盲追</span>`
    );
  }
  return pills.length ? `<div class="chip-row">${pills.join("")}</div>` : "";
}

function renderCardToolsHtml(stockId, panelKey) {
  const sid = encodeURIComponent(stockId);
  const hasMini = !!(DATA && DATA.mini_charts && DATA.mini_charts[stockId] && DATA.mini_charts[stockId].length >= 5);
  const chartBtn = hasMini
    ? `<button type="button" class="tool-link chart-toggle" onclick="toggleMiniChart('${stockId}','${panelKey}',this)">📉 30 日走勢</button>`
    : "";
  return `
    <div class="card-tools">
      ${chartBtn}
      <a class="tool-link" href="https://tw.stock.yahoo.com/quote/${sid}" target="_blank" rel="noopener">📈 Yahoo K線</a>
      <a class="tool-link" href="https://goodinfo.tw/tw/StockDetail.asp?STOCK_ID=${sid}" target="_blank" rel="noopener">🔍 Goodinfo</a>
    </div>
    ${hasMini ? `<div id="mc-${panelKey}" class="mini-chart-panel" style="display:none;"></div>` : ""}
  `;
}

// 展開／收合推薦股 30 日輕量 SVG 走勢圖（收盤金線 ＋ 20 日月線紅虛線）
function toggleMiniChart(stockId, panelKey, btn) {
  const box = document.getElementById("mc-" + panelKey);
  if (!box) return;
  const opening = box.style.display === "none";
  if (!opening) {
    box.style.display = "none";
    btn.classList.remove("open");
    btn.textContent = "📉 30 日走勢";
    return;
  }
  const pts = (DATA && DATA.mini_charts && DATA.mini_charts[stockId]) || [];
  box.innerHTML = buildMiniSvg(pts);
  box.style.display = "block";
  btn.classList.add("open");
  btn.textContent = "🔼 收合走勢";
}

function buildMiniSvg(pts) {
  if (!pts.length) return `<div class="muted small-txt">暫無近期走勢</div>`;
  const W = 520, H = 138, padL = 44, padR = 10, padT = 10, padB = 20;
  const vals = [];
  pts.forEach((p) => {
    vals.push(p.c);
    if (p.m !== null && p.m !== undefined) vals.push(p.m);
  });
  const minV = Math.min(...vals) * 0.985;
  const maxV = Math.max(...vals) * 1.015;
  const span = maxV - minV || 1;
  const xOf = (i) => padL + (i / Math.max(pts.length - 1, 1)) * (W - padL - padR);
  const yOf = (v) => padT + (1 - (v - minV) / span) * (H - padT - padB);

  const lineOf = (key) => {
    let d = "";
    pts.forEach((p, i) => {
      if (p[key] === null || p[key] === undefined) return;
      d += (d ? " L " : "M ") + xOf(i).toFixed(1) + " " + yOf(p[key]).toFixed(1);
    });
    return d;
  };
  const closePath = lineOf("c");
  const maPath = lineOf("m");
  const areaPath = `${closePath} L ${xOf(pts.length - 1).toFixed(1)} ${(H - padB).toFixed(1)} L ${xOf(0).toFixed(1)} ${(H - padB).toFixed(1)} Z`;

  let grid = "";
  [minV, (minV + maxV) / 2, maxV].forEach((v) => {
    const y = yOf(v);
    grid += `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="rgba(124,115,102,0.18)" stroke-dasharray="3,3" />`;
    grid += `<text x="${padL - 5}" y="${y + 4}" text-anchor="end" fill="#7c7366" font-size="10">${fmtNum(v, v >= 100 ? 0 : 1)}</text>`;
  });
  const xLabels = [0, Math.floor(pts.length / 2), pts.length - 1]
    .map((idx) => pts[idx] ? `<text x="${xOf(idx)}" y="${H - 4}" text-anchor="middle" fill="#7c7366" font-size="10">${pts[idx].d}</text>` : "")
    .join("");

  return `
    <div class="chart-legend">
      <span><i class="dot" style="background:#9c7b42;"></i>近 30 日收盤</span>
      <span><i class="dot" style="background:#b85a4f;"></i>20 日月線</span>
    </div>
    <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;">
      ${grid}
      <path d="${areaPath}" fill="rgba(156,123,66,0.14)" />
      ${maPath ? `<path d="${maPath}" fill="none" stroke="#b85a4f" stroke-width="1.6" stroke-dasharray="4,3" />` : ""}
      <path d="${closePath}" fill="none" stroke="#9c7b42" stroke-width="2.2" />
      ${xLabels}
    </svg>
  `;
}

/* ==================== 三、主分頁與子分頁切換 ==================== */
function goTab(tabId, subId) {
  document.querySelectorAll(".tab-panel").forEach((el) => el.classList.remove("active"));
  document.getElementById(tabId).classList.add("active");
  document.querySelectorAll(".nav-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabId);
  });
  if (subId) switchSub(tabId, subId);
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function switchSub(tabId, subId) {
  const container = document.getElementById(tabId);
  container.querySelectorAll(".sub-panel").forEach((el) => el.classList.remove("active"));
  container.querySelectorAll(".sub-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.sub === subId);
  });
  const target = document.getElementById(subId);
  if (target) target.classList.add("active");
}

/* ==================== 四、啟動：載入公開 data.json ==================== */
async function initApp() {
  try {
    const resp = await fetch("./data.json?t=" + Date.now());
    if (!resp.ok) throw new Error("無法載入 data.json");
    DATA = await resp.json();
    CORE_NO_SELL = new Set(DATA.core_no_sell_ids || ["0050", "0056", "00878", "00919"]);
    APPS_SCRIPT_BASE = (DATA.apps_script_base_url || "").trim();
    currentMotto = DATA.daily_motto || null;

    renderMotto();
    renderTab1();
    renderTab2Public();
    renderLessons();
    renderPrivateViews();

    const remembered = localStorage.getItem("nasansimo_vault_key");
    if (remembered) unlockVaultDirect(remembered, false);
  } catch (err) {
    document.getElementById("header-date").textContent = "載入失敗";
    document.getElementById("market-light-box").innerHTML =
      `<div class="up">⚠️ 讀取盤面資料失敗：${err.message}，請稍後重新整理。</div>`;
  }
}

/* ==================== 五、分頁 1：大盤走勢、美股＋VIX、台指期夜盤、14 天除息 ==================== */
function renderMotto() {
  const box = document.getElementById("daily-motto-box");
  if (!box) return;
  const m = currentMotto || {
    text: "營室築庫，貴在守恒；不追無名之漲，只納有度之財。",
    source: "室宿守財心法",
    poem: ""
  };
  box.innerHTML = `
    <div class="motto-head">
      <span class="motto-tag">🏮 今日守財箴言・${m.source || "星卷吉語"}</span>
      <button class="cta-btn secondary small" onclick="drawAnotherMotto()">🎲 換一籤</button>
    </div>
    <div class="motto-text">「${m.text}」</div>
    ${m.poem ? `<div class="motto-sub">📜 今日隨機古卷雅句：${m.poem}</div>` : ""}
  `;
}

function drawAnotherMotto() {
  const pool = (DATA && DATA.motto_pool) || [];
  if (!pool.length) return;
  let pick = pool[Math.floor(Math.random() * pool.length)];
  if (currentMotto && pool.length > 1 && pick.text === currentMotto.text) {
    pick = pool[(pool.indexOf(pick) + 1) % pool.length];
  }
  currentMotto = { ...pick, poem: currentMotto ? currentMotto.poem : "" };
  renderMotto();
}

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

  // 美股五大指標 ＋ VIX 恐慌指數（VIX >= 20 自動換琥珀警戒底色）
  document.getElementById("us-market-grid").innerHTML = (DATA.us_markets || []).map((u) => {
    const isVix = u.key === "VIX";
    const vixHigh = isVix && u.ok && Number(u.close) >= VIX_HIGH_THRESHOLD;
    const subHtml = !u.ok
      ? `<div class="mini-sub muted">休市或連線逾時</div>`
      : isVix
        ? `<div class="mini-sub ${vixHigh ? "txt-amber" : "txt-buy"}">
             ${Number(u.close) >= 30 ? "🚨 極度恐慌" : vixHigh ? "⚠️ 波動放大（≥20）" : "🟢 情緒平穩（<20）"}（${u.date}）
           </div>`
        : `<div class="mini-sub ${signCls(u.change_pct)}">${fmtSign(u.change_pct, 2, "%")}（${u.date}）</div>`;

    return `
      <div class="mini-box ${vixHigh ? "vix-warn" : ""}">
        <div class="mini-label">${u.label}</div>
        <div class="mini-val">${u.ok ? fmtNum(u.close, 2) : "暫無"}</div>
        ${subHtml}
      </div>
    `;
  }).join("");

  // 台指期夜盤卡（含防呆與玩股網／期交所直達查核）
  renderTaifexNight();

  const nav = DATA.narrative;
  document.getElementById("market-bullets").innerHTML = (nav.bullets || []).map((b) => `<li>${b}</li>`).join("");

  const buyBtn = `<button class="cta-btn" onclick="goTab('tab2','sub-buy')">💰 看今日買股配置</button>`;
  const sellBtn = `<button class="cta-btn secondary" onclick="goTab('tab3','sub-sell')">⚖️ 檢查賣出防守</button>`;
  document.getElementById("tab1-verdict").innerHTML = `
    <div class="gold" style="font-weight:700;font-size:1.05rem;">🕯️ 今日推論結論：${nav.conclusion_title}</div>
    <p class="txt-body" style="margin:8px 0 0;font-size:0.92rem;">${nav.conclusion_desc}</p>
    <div class="btn-row">${nav.conclusion_code === "cautious" ? sellBtn + buyBtn : buyBtn + sellBtn}</div>
  `;

  renderExDiv14d();
}

function renderTaifexNight() {
  const box = document.getElementById("taifex-night-box");
  if (!box) return;
  const n = DATA.taifex_night || {};
  const wantgoo = n.check_url || "https://www.wantgoo.com/futures/wtx&";
  const taifex = n.taifex_url || "https://mis.taifex.com.tw/futures/AfterHoursSession/EquityIndices/FuturesDomestic/";

  const leftHtml = n.ok
    ? `<div>
         <strong>🌙 台指期夜盤（${n.contract || "近月"} ${n.date || ""}）</strong>：
         <span class="${signCls(n.change)}" style="font-weight:700;">
           ${fmtInt(n.close)} 點（${fmtSign(n.change, 0)} / ${fmtSign(n.change_pct, 2, "%")}）
         </span>
       </div>`
    : `<div class="muted">🌙 <strong>台指期夜盤</strong>：期交所盤前尚未回傳最新夜盤，可點右側 1 秒查紅黑。</div>`;

  box.innerHTML = `
    <div class="night-bar">
      ${leftHtml}
      <div class="night-links">
        <a class="tool-link" href="${wantgoo}" target="_blank" rel="noopener">⚡ 玩股網夜盤</a>
        <a class="tool-link" href="${taifex}" target="_blank" rel="noopener">🏛️ 期交所</a>
      </div>
    </div>
  `;
}

function renderTaiexChart(hist) {
  const box = document.getElementById("taiex-chart");
  if (!hist.length) {
    box.innerHTML = `<div class="empty-state">尚無走勢資料</div>`;
    return;
  }
  const W = 760, H = 220, padL = 54, padR = 14, padT = 14, padB = 26;
  const vals = [];
  hist.forEach((p) => {
    vals.push(p.c);
    if (p.m20) vals.push(p.m20);
    if (p.m100) vals.push(p.m100);
  });
  const minV = Math.min(...vals) * 0.992;
  const maxV = Math.max(...vals) * 1.008;
  const span = maxV - minV || 1;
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
  const areaPath = `${closePath} L ${xOf(hist.length - 1).toFixed(1)} ${(H - padB).toFixed(1)} L ${xOf(0).toFixed(1)} ${(H - padB).toFixed(1)} Z`;

  let gridHtml = "";
  for (let i = 0; i <= 3; i++) {
    const v = minV + (span * i) / 3;
    const y = yOf(v);
    gridHtml += `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="rgba(124,115,102,0.18)" stroke-dasharray="3,4" />`;
    gridHtml += `<text x="${padL - 6}" y="${y + 4}" text-anchor="end" fill="#7c7366" font-size="11">${Math.round(v).toLocaleString()}</text>`;
  }
  const xLabels = [0, Math.floor(hist.length / 2), hist.length - 1]
    .map((idx) => hist[idx] ? `<text x="${xOf(idx)}" y="${H - 6}" text-anchor="middle" fill="#7c7366" font-size="11">${hist[idx].d.slice(5)}</text>` : "")
    .join("");

  box.innerHTML = `
    <svg viewBox="0 0 ${W} ${H}" style="width:100%;height:auto;display:block;">
      <defs>
        <linearGradient id="taiexFill" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0%" stop-color="#9c7b42" stop-opacity="0.24"/>
          <stop offset="100%" stop-color="#9c7b42" stop-opacity="0.02"/>
        </linearGradient>
      </defs>
      ${gridHtml}
      <path d="${areaPath}" fill="url(#taiexFill)" />
      <path d="${pathOf("m100")}" fill="none" stroke="#4d7367" stroke-width="1.9" stroke-dasharray="5,4" />
      <path d="${pathOf("m20")}" fill="none" stroke="#b85a4f" stroke-width="1.9" stroke-dasharray="4,3" />
      <path d="${closePath}" fill="none" stroke="#9c7b42" stroke-width="2.5" />
      ${xLabels}
    </svg>
  `;
}

function renderExDiv14d() {
  const box = document.getElementById("exdiv-14d-list");
  const ownedSet = new Set((vaultState.rows || []).filter((r) => r.strategy !== "觀察追蹤").map((r) => r.stock_id));
  const watchIds = new Set(Object.keys(DATA.dividend_meta_map || {}));
  const list = (DATA.upcoming_exdiv || []).filter((x) => x.days_left >= 0 && x.days_left <= 14);

  const prioritized = [...list].sort((a, b) => {
    const pa = ownedSet.has(a.stock_id) ? 2 : watchIds.has(a.stock_id) ? 1 : 0;
    const pb = ownedSet.has(b.stock_id) ? 2 : watchIds.has(b.stock_id) ? 1 : 0;
    return pb - pa || a.days_left - b.days_left;
  });

  if (!prioritized.length) {
    box.innerHTML = `<div class="muted" style="font-size:0.88rem;">未來 14 天內證交所／櫃買預告表暫無除息事件，安心看盤即可。</div>`;
    return;
  }

  box.innerHTML = prioritized.slice(0, 8).map((x) => {
    const isOwned = ownedSet.has(x.stock_id);
    const isWatch = watchIds.has(x.stock_id);
    return `
      <div class="stock-card" style="padding:10px 12px;margin-bottom:8px;${isOwned ? "border-color:var(--terra);" : ""}">
        <div class="stock-head">
          <div>
            <span class="stock-name">${x.stock_id} ${x.name}</span>
            ${isOwned ? '<span class="badge b-core">⭐ 你的庫存</span>' : isWatch ? '<span class="badge b-buy">熱門存股</span>' : ""}
          </div>
          <div style="text-align:right;font-size:0.86rem;">
            <span class="gold" style="font-weight:700;">${x.ex_date}</span>
            <span class="muted">（${x.days_left === 0 ? "就是今天" : x.days_left + " 天後"}）</span>
          </div>
        </div>
        <div class="kv-row">
          <span>每股現金股利：<strong class="gold">${fmtDivLabel(x.cash_div)}</strong></span>
          <span>新手提醒：除息日股價扣除配息，開低不是暴跌！</span>
        </div>
      </div>
    `;
  }).join("");
}

/* ==================== 六、分頁 2：雙軌共鳴、恩如劍譜、大俠心法 ==================== */
function renderTab2Public() {
  const isGreen = DATA.market_status.light_code === "green";
  const greenBanner = isGreen
    ? `<div class="notice-green">🟢 今日大盤亮綠燈：本區波段候選僅供加入「觀察追蹤」，依選項 A 紀律暫停追買波段股。</div>`
    : "";
  document.getElementById("dual-market-notice").innerHTML = greenBanner;
  document.getElementById("lin-market-notice").innerHTML = greenBanner;

  const ownedMap = {};
  (vaultState.rows || []).forEach((r) => { ownedMap[r.stock_id] = r.strategy; });
  const ownedBadge = (sid) => {
    if (!ownedMap[sid]) return "";
    const meta = STRATEGY_META[ownedMap[sid]];
    const txt = ownedMap[sid] === "觀察追蹤" ? "👀 已在觀察清單" : `📦 你已持有（${meta ? meta.label : ownedMap[sid]}）`;
    return `<span class="badge b-core">${txt}</span>`;
  };

  const snap = DATA.market_snapshot || {};
  const calcBias = (x) =>
    x.bias20_pct !== undefined ? x.bias20_pct : (x.ma20 > 0 ? ((x.close - x.ma20) / x.ma20) * 100 : 0);

  // 1. 雙軌共鳴
  const dual = DATA.dual_list || [];
  document.getElementById("dual-list").innerHTML = !dual.length
    ? `<div class="empty-state">🌫️ 今日盤面尚未出現「趨勢強＋高息便宜」同時成立的雙軌標的，可分別參考恩如劍譜或大俠心法。</div>`
    : dual.map((x, idx) => {
      const s = snap[x.stock_id] || {};
      const f = x.f !== undefined ? x.f : s.f;
      const t = x.t !== undefined ? x.t : s.t;
      return `
        <div class="stock-card">
          <div class="stock-head">
            <div>
              <div class="stock-name">${x.stock_id} ${x.name}</div>
              <span class="badge b-core">${x.match_level}</span>
              <span class="badge b-buy">殖利率 ${x.est_yield_pct.toFixed(2)}%</span>
              ${ownedBadge(x.stock_id)}
            </div>
            <div class="stock-price">
              <div style="font-size:1.05rem;">${fmtNum(x.close, 2)}</div>
              <div class="${signCls(x.chg_pct)}" style="font-size:0.82rem;">${fmtSign(x.chg_pct, 2, "%")}</div>
            </div>
          </div>
          ${renderChipsHtml(f, t, calcBias(x))}
          <div class="kv-row">
            <span>20 日線：${fmtNum(x.ma20, 2)}</span>
            <span>20 週線：${fmtNum(x.wma20, 2)}</span>
            <span>來源：${x.yield_source || "官方殖利率"}</span>
          </div>
          <div class="reason-text">${x.dual_reason}</div>
          ${renderCardToolsHtml(x.stock_id, "dual-" + idx)}
        </div>
      `;
    }).join("");

  // 2. 恩如劍譜
  const lin = DATA.lin_list || [];
  document.getElementById("lin-list").innerHTML = !lin.length
    ? `<div class="empty-state">今日全台股無同時滿足「站上翻揚 20 週線＋突破 20 日高＋爆量 1.5 倍」的波段標的。</div>`
    : lin.map((x, idx) => {
      const s = snap[x.stock_id] || {};
      const f = x.f !== undefined ? x.f : s.f;
      const t = x.t !== undefined ? x.t : s.t;
      return `
        <div class="stock-card">
          <div class="stock-head">
            <div>
              <div class="stock-name">${x.stock_id} ${x.name}</div>
              <span class="badge b-buy">量比 ${fmtNum(x.vol_ratio, 2)}x</span>
              <span class="badge b-core">突破 20 日高</span>
              ${ownedBadge(x.stock_id)}
            </div>
            <div class="stock-price">
              <div style="font-size:1.05rem;">${fmtNum(x.close, 2)}</div>
              <div class="${signCls(x.chg_pct)}" style="font-size:0.82rem;">${fmtSign(x.chg_pct, 2, "%")}</div>
            </div>
          </div>
          ${renderChipsHtml(f, t, calcBias(x))}
          <div class="kv-row">
            <span>20 日線：${fmtNum(x.ma20, 2)}</span>
            <span>20 週線：${fmtNum(x.wma20, 2)}（翻揚）</span>
            <span>近 20 日前高：${fmtNum(x.high20, 2)}</span>
          </div>
          <div class="reason-text">${x.reason}</div>
          ${renderCardToolsHtml(x.stock_id, "lin-" + idx)}
        </div>
      `;
    }).join("");

  // 3. 大俠心法
  const dax = DATA.daxia_list || [];
  document.getElementById("daxia-list").innerHTML = !dax.length
    ? `<div class="empty-state">今日無符合大俠高息便宜條件之標的。</div>`
    : dax.map((x, idx) => {
      const zCls = x.zone.includes("便宜") ? "b-buy" : x.zone.includes("合理") ? "b-core" : "b-watch";
      const s = snap[x.stock_id] || {};
      const f = x.f !== undefined ? x.f : s.f;
      const t = x.t !== undefined ? x.t : s.t;
      return `
        <div class="stock-card">
          <div class="stock-head">
            <div>
              <div class="stock-name">${x.stock_id} ${x.name}</div>
              <span class="badge ${zCls}">${x.zone}</span>
              ${x.is_black_k ? '<span class="badge b-buy">昨日收黑K</span>' : ""}
              ${ownedBadge(x.stock_id)}
            </div>
            <div class="stock-price">
              <div style="font-size:1.05rem;">${fmtNum(x.close, 2)}</div>
              <div class="gold" style="font-size:0.84rem;">殖利率 ${x.est_yield_pct.toFixed(2)}%</div>
            </div>
          </div>
          ${renderChipsHtml(f, t, calcBias(x))}
          <div class="kv-row">
            <span>來源：${x.yield_source || "官方表"}</span>
            ${x.pe > 0 ? `<span>本益比：${fmtNum(x.pe, 1)} 倍</span>` : ""}
            ${x.pay_months ? `<span>常見配息月：${x.pay_months.replace(/;/g, "、")} 月</span>` : ""}
          </div>
          <div class="reason-text">${x.reason}</div>
          ${renderCardToolsHtml(x.stock_id, "dax-" + idx)}
        </div>
      `;
    }).join("");
}

/* ==================== 七、私密層：Apps Script 暗號解鎖與資料正規化 ==================== */
function renderVaultLockUI(targetLabel) {
  return `
    <form class="vault-box" onsubmit="unlockVaultFromForm(event)" autocomplete="off">
      <div style="font-size:1.5rem;margin-bottom:6px;">🔐</div>
      <div class="gold" style="font-weight:700;font-size:1.02rem;">輸入暗號，開啟${targetLabel}</div>
      <p class="muted" style="font-size:0.84rem;max-width:460px;margin:6px auto 12px;">
        你的持股不會寫在公開網站。輸入 Google Apps Script 設定的暗號，即刻連線你的試算表計算。
      </p>
      <div class="vault-input-wrap">
        <input
          type="password"
          data-vault-input
          name="nasansimo_vault_secret"
          autocomplete="new-password"
          class="text-input"
          placeholder="請輸入你的自訂暗號..."
        />
        <button type="button" class="eye-btn" title="顯示或隱藏暗號" onclick="toggleVaultEye(this)">👁️</button>
      </div>
      <label style="display:inline-flex;align-items:center;gap:6px;font-size:0.82rem;color:var(--muted);margin-bottom:12px;cursor:pointer;">
        <input type="checkbox" data-vault-remember checked /> 記住暗號在這支手機上（下次免重打）
      </label>
      <div>
        <button type="submit" class="cta-btn">🕯️ 驗證暗號並讀取最新庫存</button>
      </div>
      ${vaultState.error ? `<div class="up" style="margin-top:10px;font-size:0.85rem;">⚠️ ${vaultState.error}</div>` : ""}
    </form>
  `;
}

function toggleVaultEye(btn) {
  const input = btn.closest(".vault-input-wrap").querySelector("[data-vault-input]");
  if (!input) return;
  input.type = input.type === "password" ? "text" : "password";
  btn.textContent = input.type === "password" ? "👁️" : "🙈";
}

function unlockVaultFromForm(event) {
  event.preventDefault();
  const form = event.target;
  const input = form.querySelector("[data-vault-input]");
  const remember = form.querySelector("[data-vault-remember]");
  const key = input ? input.value.trim() : "";
  if (!key) {
    vaultState.error = "請先輸入暗號喔！";
    renderPrivateViews();
    return;
  }
  unlockVaultDirect(key, !!(remember && remember.checked));
}

async function unlockVaultDirect(key, saveToLocal) {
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
    if (!json.ok) throw new Error(json.error || "暗號驗證失敗");

    if (saveToLocal) localStorage.setItem("nasansimo_vault_key", key);
    vaultState.unlocked = true;
    vaultState.loading = false;
    vaultState.updatedAt = new Date().toLocaleTimeString("zh-TW", { hour12: false });
    vaultState.rows = (json.rows || []).map(normalizeRow).filter((r) => r.stock_id);
    expandedHoldIds.clear();
    expandedSellIds.clear();
    vaultState.evaluated = evaluatePortfolioJS(vaultState.rows);

    renderExDiv14d();
    renderTab2Public();
    renderPrivateViews();
  } catch (err) {
    vaultState.loading = false;
    vaultState.unlocked = false;
    vaultState.error = "讀取失敗：" + err.message;
    if (!saveToLocal) localStorage.removeItem("nasansimo_vault_key");
    renderPrivateViews();
  }
}

function lockVault() {
  localStorage.removeItem("nasansimo_vault_key");
  vaultState.unlocked = false;
  vaultState.rows = [];
  vaultState.evaluated = [];
  vaultState.error = "";
  activeHoldFilter = "全部";
  expandedHoldIds.clear();
  expandedSellIds.clear();
  renderExDiv14d();
  renderTab2Public();
  renderPrivateViews();
}

function refreshVault() {
  const saved = localStorage.getItem("nasansimo_vault_key");
  if (saved) unlockVaultDirect(saved, true);
  else {
    vaultState.unlocked = false;
    renderPrivateViews();
  }
}

// 將試算表 strategy 欄統一轉為 5 種標準標籤（完全向下相容舊寫法）
function normalizeRow(r) {
  let sid = String(r.stock_id || "").trim();
  if (/^\d{2,3}$/.test(sid)) sid = sid.padStart(4, "0");
  const toNum = (v) => {
    if (v === "" || v === null || v === undefined) return null;
    const n = Number(String(v).replace(/,/g, "").replace(/%/g, "").trim());
    return isNaN(n) ? null : n;
  };

  const raw = String(r.strategy || "").trim();
  let strategy = CORE_NO_SELL.has(sid) ? "穩健領息" : "強勢波段";
  if (["預計退場", "慢慢賣", "退場"].includes(raw)) strategy = "預計退場";
  else if (["觀察追蹤", "觀察中", "自選", "觀察", "自選觀察"].includes(raw)) strategy = "觀察追蹤";
  else if (["穩健領息", "領息", "核心不賣", "核心存股", "核心", "存股"].includes(raw)) strategy = "穩健領息";
  else if (["價值拉回", "拉回", "價值", "價值型"].includes(raw)) strategy = "價值拉回";
  else if (["強勢波段", "波段", "波段型"].includes(raw)) strategy = "強勢波段";

  return {
    stock_id: sid,
    name: String(r.name || "").trim(),
    strategy,
    shares: toNum(r.shares) || 0,
    avg_cost: toNum(r.avg_cost) || 0,
    custom_stop_pct: toNum(r.custom_stop_pct),
    target_yield_buy: toNum(r.target_yield_buy),
    target_yield_sell: toNum(r.target_yield_sell)
  };
}

/* ==================== 八、前端即時庫存診斷（三策略＋觀察追蹤＋紅燈停損＋法人） ==================== */
function evaluatePortfolioJS(rows) {
  const snap = DATA.market_snapshot || {};
  const divMeta = DATA.dividend_meta_map || {};

  const list = rows.map((r) => {
    const s = snap[r.stock_id] || null;
    const dm = divMeta[r.stock_id] || null;

    const close = s ? s.c : r.avg_cost;
    const openP = s ? s.o : close;
    const ma5 = s && s.m5 ? s.m5 : close;
    const ma20 = s ? s.m20 : close;
    const wma20 = s ? s.w20 : close;
    const high20 = s ? s.h20 : close;
    const chgPct = s ? s.chg : 0;
    const fLots = s && s.f ? s.f : 0;
    const tLots = s && s.t ? s.t : 0;
    const name = r.name || (s ? s.n : r.stock_id);

    const isObserve = r.strategy === "觀察追蹤";
    const isCore = r.strategy === "穩健領息";
    const marketVal = isObserve ? 0 : close * r.shares;
    const costVal = isObserve ? 0 : r.avg_cost * r.shares;
    const pnlAmt = marketVal - costVal;
    const pnlPct = costVal > 0 ? pnlAmt / costVal : 0;
    const bias20Pct = ma20 > 0 ? ((close - ma20) / ma20) * 100 : 0;

    const estDiv = dm ? dm.est_dividend : 0;
    let estYield = 0;
    if (estDiv > 0 && close > 0) estYield = estDiv / close;
    else if (s && s.y > 0) estYield = s.y / 100.0;

    const isBlackK = close < openP;
    const stratMeta = STRATEGY_META[r.strategy] || STRATEGY_META["強勢波段"];
    const stopLimit = (isCore || isObserve) ? null : resolveStopPct(r.custom_stop_pct, stratMeta.defaultStop);
    const stopLimitLabel = stopLimit !== null ? `${(stopLimit * 100).toFixed(0)}%` : "不設機械停損";
    const hitLossStop = costVal > 0 && stopLimit !== null && pnlPct <= stopLimit;

    const buyTh = r.target_yield_buy && r.target_yield_buy > 0 ? r.target_yield_buy : 0.055;
    const sellTh = r.target_yield_sell && r.target_yield_sell > 0 ? r.target_yield_sell : 0.035;

    // 行動優先順序（嚴格對應「賣出 5 階優先順序」）：
    //   1 = 🔥 第1順位：高檔過熱波段鎖利（反轉最快，優先落袋）
    //   2 = 🔴 第2順位：虧損紅燈停損止血（達 -8%/-10% 或虧損中破線；虧越深越靠前）
    //   3 = 🚨 第3順位：獲利中破線移動停利（帳面有賺但破月線／週線）
    //   4 = 🧹 第4順位：預計退場分批／殖利率偏貴精簡調節
    //   5 = 💎 便宜區可買進／觀察清單到價
    //   6 = 🟡 緩衝觀察／🔍 -15% 重檢體質／🎉 獲利達標續抱／⏳ 預計退場等賣點
    //   7 = 🛡️ 穩健領息安心續抱／👀 觀察追蹤續等
    let actionPriority = 7;
    let prioTag = "";
    let prioCls = "";
    let groupRank = 3; // 1: 賣出/紅燈, 2: 可買/到價, 3: 續抱/觀察
    let groupLabel = "👀 需觀察";
    let badgeCls = "b-watch";
    let guardCls = "guard-safe";
    let guardText = "🟢 狀態健康，守穩防線續抱";
    let guardRule = stratMeta.ruleHint;
    let isRedAlert = false;
    let sellPct = 0;
    let enruNote = "";
    let daxiaNote = "";
    let actionReason = "";

    // --- 類型 1：👀 觀察追蹤（自選清單：avg_cost 作為目標買價） ---
    if (isObserve) {
      const targetP = r.avg_cost > 0 ? r.avg_cost : null;
      const hitPrice = targetP !== null && close <= targetP;
      const hitYield = estYield >= buyTh;
      guardRule = targetP ? `目標買價 ${fmtNum(targetP, 2)} / 殖利率 ≥ ${(buyTh * 100).toFixed(1)}%` : stratMeta.ruleHint;

      enruNote = close > ma20
        ? `目前站穩 20 日月線（${fmtNum(ma20, 2)}），趨勢偏多。`
        : `目前位於 20 日月線（${fmtNum(ma20, 2)}）下方整理，留意止跌訊號。`;
      daxiaNote = estYield > 0
        ? `目前殖利率 ${(estYield * 100).toFixed(2)}%（便宜門檻 ${(buyTh * 100).toFixed(1)}%）。`
        : "暫無官方殖利率資料，以目標價與均線位置判斷進場。";

      if (hitPrice) {
        groupRank = 2; actionPriority = 5;
        groupLabel = "💎 觀察到價（可評估切入）";
        badgeCls = "b-buy"; guardCls = "guard-safe";
        guardText = `🎯 現價 ${fmtNum(close, 2)} 已達目標買價 ${fmtNum(targetP, 2)}！`;
        actionReason = "已落入你設定的目標買價，確認大盤燈號與 5：3：2 預算後，可規劃零股分批切入。";
      } else if (hitYield) {
        groupRank = 2; actionPriority = 5;
        groupLabel = "💎 觀察便宜區（高息達標）";
        badgeCls = "b-buy"; guardCls = "guard-safe";
        guardText = `💎 殖利率 ${(estYield * 100).toFixed(2)}% 落入便宜區`;
        actionReason = "殖利率已達便宜門檻，可評估以穩健領息或價值拉回策略分批佈局。";
      } else {
        groupRank = 3; actionPriority = 7;
        groupLabel = "👀 觀察追蹤（續等好價）";
        badgeCls = "b-watch"; guardCls = "guard-safe";
        guardText = targetP
          ? `⏳ 距離目標買價 ${fmtNum(targetP, 2)} 還有 ${(((close - targetP) / targetP) * 100).toFixed(1)}%`
          : "👀 持續追蹤均線與籌碼變化";
        actionReason = "尚未到理想目標價或便宜區，耐心等待、絕不手癢追高。";
      }
    }

    // --- 類型 2：⏳ 預計退場 ---
    else if (r.strategy === "預計退場") {
      enruNote = hitLossStop
        ? `帳面 ${fmtSign(pnlPct * 100, 1, "%")} 已達停損線（${stopLimitLabel}），建議逢反彈優先出清。`
        : close < ma20
          ? `跌破 20 日月線（${fmtNum(ma20, 2)}），轉弱可分批出。`
          : high20 > 0 && close >= high20 * 0.99
            ? `逼近近 20 日高點（${fmtNum(high20, 2)}），可逢高分批。`
            : `位於月線（${fmtNum(ma20, 2)}）與近高間整理。`;
      daxiaNote = "已標記為預計退場，不再加碼買進。";

      if (hitLossStop) {
        groupRank = 1; actionPriority = 2; isRedAlert = true; sellPct = 100;
        prioTag = "第2順位・止血"; prioCls = "b-prio-2";
        groupLabel = `🔴 預計退場（達 ${stopLimitLabel} 紅燈）`;
        badgeCls = "b-sell"; guardCls = "guard-red";
        guardText = `🔴 虧損 ${fmtSign(pnlPct * 100, 1, "%")} 超過 ${stopLimitLabel} 防線，逢反彈優先出清`;
        actionReason = "虧損已超過設定防線，切忌攤平，建議趁反彈收紅日一次出清收回資金。";
      } else if (close < ma20 || (high20 > 0 && close >= high20 * 0.99)) {
        groupRank = 1; actionPriority = 4; sellPct = 30;
        prioTag = "第4順位・退場"; prioCls = "b-prio-4";
        groupLabel = close < ma20 ? "🧹 預計退場（破月線減碼）" : "🧹 預計退場（逢高分批）";
        badgeCls = "b-sell"; guardCls = "guard-amber";
        guardText = close < ma20 ? "🟡 跌破 20 日線，啟動分批退場" : "🟡 觸及近 20 日高點，逢高分批落袋";
        actionReason = "建議挑紅盤日分批或一次賣出，把資金收回併入主力核心。";
      } else {
        groupRank = 3; actionPriority = 6;
        groupLabel = "⏳ 預計退場（續等賣點）";
        guardText = "⏳ 尚未觸發破線或高點，找紅盤日順手出清";
        actionReason = "尚未碰到高點或破月線，可趁大盤收紅日分批獲利或減碼退場。";
      }
    }

    // --- 類型 3：🛡️ 穩健領息（核心不賣｜不設機械停損｜達 -15% 重檢體質） ---
    else if (isCore) {
      const hit0050 = r.stock_id === "0050" && close < ma20;
      const hitYield = r.stock_id !== "0050" && estYield >= buyTh;
      const needCheckup = costVal > 0 && pnlPct <= -0.15;

      enruNote = needCheckup
        ? `核心底倉不設機械停損；帳面 ${fmtSign(pnlPct * 100, 1, "%")} 達 -15%，請重檢營收與配息體質（勿盲砍低點）。`
        : "穩健領息核心已開啟不賣保護，不因短線破線洗出場。";
      daxiaNote = hit0050
        ? `股價拉回至 20 日線（${fmtNum(ma20, 2)}）下方，進入分批承接區。`
        : estYield > 0
          ? `目前推估殖利率 ${(estYield * 100).toFixed(2)}%（便宜門檻 ${(buyTh * 100).toFixed(1)}%）。`
          : "長期穩健領息底倉追蹤。";

      if (needCheckup) {
        groupRank = (hit0050 || hitYield) ? 2 : 3;
        actionPriority = (hit0050 || hitYield) ? 5 : 6;
        groupLabel = (hit0050 || hitYield) ? "💎 穩健領息（便宜｜-15% 重檢）" : "🔍 穩健領息（-15% 體質重檢）";
        badgeCls = (hit0050 || hitYield) ? "b-buy" : "b-amber";
        guardCls = "guard-amber";
        guardText = `🔍 帳面 ${fmtSign(pnlPct * 100, 1, "%")} 達 -15%｜請確認體質無虞，不機械停損`;
        actionReason = "穩健領息標的不用個股 -8% 砍低點；確認配息體質無虞後可放著領息或低檔分批累積。";
      } else if (hit0050 || hitYield) {
        groupRank = 2; actionPriority = 5; badgeCls = "b-buy";
        groupLabel = "💎 穩健領息（便宜可買）";
        guardText = hit0050 ? "💎 回測月線下方，進入分批承接區" : `💎 殖利率 ${(estYield * 100).toFixed(2)}% 落入便宜區`;
        actionReason = hit0050
          ? "0050 回測 20 日均線下方，適合依閒錢預算分批買進。"
          : `殖利率達 ${(estYield * 100).toFixed(2)}% 落入便宜區` + (isBlackK ? "且昨日收黑 K，適合逢低分批加碼。" : "，可列為今日分批買進候選。");
      } else {
        groupRank = 3; actionPriority = 7;
        groupLabel = "🛡️ 穩健領息（安心續抱）";
        badgeCls = "b-core";
        guardCls = pnlPct >= 0.15 ? "guard-profit" : "guard-safe";
        guardText = pnlPct >= 0.15
          ? `✨ 核心獲利 ${fmtSign(pnlPct * 100, 1, "%")}，安心續抱領息`
          : "🛡️ 核心底座安心續抱，持續累積股息";
        actionReason = "尚未跌入便宜打折區，安心續抱累積股息即可。";
      }
    }

    // --- 類型 4：💎 價值拉回（預設 -10% 紅燈｜破月線先緩衝｜破 20 週線出場） ---
    else if (r.strategy === "價值拉回") {
      guardRule = `停損 ${stopLimitLabel} / 20 週線 ${fmtNum(wma20, 2)}`;
      const daxiaBuy = estYield >= buyTh;
      const daxiaSell = estYield > 0 && estYield <= sellTh;
      daxiaNote = estYield <= 0
        ? "暫無官方殖利率資料，以均線與 -10% 損比防線為主。"
        : daxiaBuy
          ? `殖利率 ${(estYield * 100).toFixed(2)}% 落入便宜區（≥ ${(buyTh * 100).toFixed(1)}%），具高息下檔保護。`
          : daxiaSell
            ? `殖利率僅 ${(estYield * 100).toFixed(2)}% 偏貴（≤ ${(sellTh * 100).toFixed(1)}%），有價差可調節 30%。`
            : `殖利率 ${(estYield * 100).toFixed(2)}% 屬合理區，續抱觀察即可。`;

      if (hitLossStop) {
        groupRank = 1; actionPriority = 2; isRedAlert = true; badgeCls = "b-sell"; guardCls = "guard-red";
        prioTag = "第2順位・止血"; prioCls = "b-prio-2";
        sellPct = daxiaBuy ? 50 : 100;
        groupLabel = daxiaBuy ? `🔴 損比紅燈（達 ${stopLimitLabel}｜息收便宜）` : `🔴 紅燈停損（達 ${stopLimitLabel} 防線）`;
        enruNote = `帳面 ${fmtSign(pnlPct * 100, 1, "%")} 觸及價值拉回 ${stopLimitLabel} 硬停損紅燈！`;
        guardText = `🔴 損比紅燈！帳面 ${fmtSign(pnlPct * 100, 1, "%")} 達 ${stopLimitLabel} 上限`;
        actionReason = daxiaBuy
          ? `已觸及 ${stopLimitLabel} 紅燈，切忌越跌越攤平；雖具高息保護，仍建議減碼 50%～100%。`
          : `價值拉回標的已達 ${stopLimitLabel} 虧損上限，代表原低接假設失效，建議紀律停損收回資金。`;
      } else if (wma20 > 0 && close < wma20) {
        groupRank = 1;
        if (pnlPct > 0) {
          // 帳面仍有獲利但破 20 週線 → 歸入「第3順位・移動停利」（不與深套止血搶第2順位）
          actionPriority = 3; isRedAlert = false; badgeCls = "b-sell"; guardCls = "guard-amber";
          prioTag = "第3順位・停利"; prioCls = "b-prio-3";
          sellPct = daxiaBuy ? 50 : 50;
          groupLabel = "🚨 移動停利（獲利中破 20 週線）";
          enruNote = `帳面仍賺 ${fmtSign(pnlPct * 100, 1, "%")}，但收盤跌破 20 週生命線（${fmtNum(wma20, 2)}），建議先落袋 50%～100%。`;
          guardText = `🟡 獲利 ${fmtSign(pnlPct * 100, 1, "%")} 但破 20 週線（${fmtNum(wma20, 2)}），啟動移動停利`;
          actionReason = "帳面仍處獲利狀態但長期均線轉弱，建議分批停利 50%～100% 鎖住戰果，避免獲利回吐。";
        } else {
          // 帳面虧損中破 20 週線 → 歸入「第2順位・止血」
          actionPriority = 2; isRedAlert = true; badgeCls = "b-sell"; guardCls = "guard-red";
          prioTag = "第2順位・止血"; prioCls = "b-prio-2";
          sellPct = daxiaBuy ? 50 : 100;
          groupLabel = daxiaBuy ? "⚠️ 兩派分歧（破週線／息收便宜）" : "🔴 可賣出（破 20 週生命線）";
          enruNote = `跌破 20 週長期生命線（${fmtNum(wma20, 2)}），中期趨勢翻空。`;
          guardText = `🔴 跌破 20 週生命線（${fmtNum(wma20, 2)}），建議紀律出場`;
          actionReason = daxiaBuy
            ? "跌破長期生命線但殖利率偏高：建議至少減碼 50% 控管風險，勿繼續攤平。"
            : "跌破長期 20 週線且無高息保護，建議賣出 100% 撤退。";
        }
      } else if (ma20 > 0 && close < ma20) {
        if (pnlPct >= 0.15) {
          groupRank = 1; actionPriority = 3; sellPct = 50; badgeCls = "b-sell"; guardCls = "guard-amber";
          prioTag = "第3順位・停利"; prioCls = "b-prio-3";
          groupLabel = "🚨 移動停利（獲利中破月線）";
          enruNote = `帳面仍賺 ${fmtSign(pnlPct * 100, 1, "%")}，但收盤跌破 20 日月線（${fmtNum(ma20, 2)}），建議先落袋 50%。`;
          guardText = `🟡 獲利 ${fmtSign(pnlPct * 100, 1, "%")} 但破月線，先停利一半`;
          actionReason = "戰果豐厚但短線破月線，建議先分批停利 50% 鎖住利潤，剩餘守 20 週線。";
        } else {
          groupRank = 3; actionPriority = 6; badgeCls = "b-amber"; guardCls = "guard-amber";
          groupLabel = "🟡 拉回緩衝觀察（破月線守週線）";
          enruNote = `跌破 20 日線（${fmtNum(ma20, 2)}），但仍守 20 週線（${fmtNum(wma20, 2)}）且未達 ${stopLimitLabel}。`;
          guardText = `🟡 破月線緩衝觀察（破週線或達 ${stopLimitLabel} 即撤）`;
          actionReason = `價值拉回給予緩衝空間：暫不攤平，若後續破 20 週線或達 ${stopLimitLabel} 立刻執行停損。`;
        }
      } else if (daxiaSell) {
        groupRank = 1; actionPriority = 4; sellPct = 30; badgeCls = "b-sell"; guardCls = "guard-profit";
        prioTag = "第4順位・調節"; prioCls = "b-prio-4";
        groupLabel = "🧹 獲利調節（殖利率偏貴）";
        enruNote = `站穩 20 日線（${fmtNum(ma20, 2)}）與 20 週線（${fmtNum(wma20, 2)}），趨勢仍強。`;
        guardText = `🎉 殖利率偏低（${(estYield * 100).toFixed(2)}%），可調節 30%`;
        actionReason = "股價漲高導致殖利率偏低，有價差可分批調節 30%，其餘續沿月線移動停利。";
      } else if (pnlPct >= 0.15) {
        groupRank = 3; actionPriority = 6; badgeCls = "b-core"; guardCls = "guard-profit";
        groupLabel = "🎉 獲利達標（沿月線移動停利）";
        enruNote = `站穩 20 日線（${fmtNum(ma20, 2)}）與 20 週線（${fmtNum(wma20, 2)}），維持移動停利追蹤。`;
        guardText = `🎉 獲利 ${fmtSign(pnlPct * 100, 1, "%")}｜守 20 日線（${fmtNum(ma20, 2)}）移動停利`;
        actionReason = "趨勢健康且已賺超過 +15%，不用急著賣光，收盤沒跌破 20 日線就讓獲利續跑！";
      } else if (daxiaBuy) {
        groupRank = 2; actionPriority = 5; badgeCls = "b-buy";
        groupLabel = "💎 可買進（趨勢穩＋息收便宜）";
        enruNote = `站穩 20 日線（${fmtNum(ma20, 2)}）與 20 週線（${fmtNum(wma20, 2)}），結構穩健。`;
        guardText = `💎 趨勢穩＋殖利率 ${(estYield * 100).toFixed(2)}% 便宜區`;
        actionReason = "均線未破且殖利率落入便宜區，大盤非綠燈時可考慮分批承接。";
      } else {
        groupRank = 3; actionPriority = 7;
        enruNote = `站穩 20 日線（${fmtNum(ma20, 2)}）與 20 週線（${fmtNum(wma20, 2)}），趨勢續抱。`;
        guardText = `🟢 守穩雙均線，距 ${stopLimitLabel} 防線安全`;
        actionReason = "目前趨勢與損益皆在安全區間，安心續抱觀察即可。";
      }
    }

    // --- 類型 5：🚀 強勢波段（預設 -8% 紅燈｜過熱鎖利第1順位｜破月線與達 -8% 先到先執行） ---
    else {
      guardRule = `停損 ${stopLimitLabel} / 月線 ${fmtNum(ma20, 2)} / 5 日線 ${fmtNum(ma5, 2)}`;
      daxiaNote = estYield <= 0
        ? "波段標的以 20 日線與 -8% 損比紀律為主，不看配息硬扛。"
        : `參考殖利率 ${(estYield * 100).toFixed(2)}%（本檔歸類強勢波段，仍須嚴守停損紀律）。`;

      if (hitLossStop) {
        groupRank = 1; actionPriority = 2; isRedAlert = true; sellPct = 100; badgeCls = "b-sell"; guardCls = "guard-red";
        prioTag = "第2順位・止血"; prioCls = "b-prio-2";
        groupLabel = `🔴 波段紅燈停損（達 ${stopLimitLabel}）`;
        enruNote = `帳面 ${fmtSign(pnlPct * 100, 1, "%")} 觸及波段 ${stopLimitLabel} 硬停損紅燈，立即執行撤退！`;
        guardText = `🔴 損比紅燈！帳面 ${fmtSign(pnlPct * 100, 1, "%")} 達 ${stopLimitLabel} 上限，建議全出`;
        actionReason = `強勢波段嚴禁凹成存股！虧損已達 ${stopLimitLabel} 紅燈防線，建議紀律賣出 100% 守住本金。`;
      } else if (wma20 > 0 && close < wma20) {
        groupRank = 1; sellPct = 100; badgeCls = "b-sell";
        if (pnlPct > 0) {
          actionPriority = 3; isRedAlert = false; guardCls = "guard-amber";
          prioTag = "第3順位・停利"; prioCls = "b-prio-3";
          groupLabel = "🚨 波段破週線（移動停利）";
          enruNote = `帳面仍賺 ${fmtSign(pnlPct * 100, 1, "%")}，但跌破 20 週線（${fmtNum(wma20, 2)}），建議停利落袋。`;
          guardText = `🟡 獲利 ${fmtSign(pnlPct * 100, 1, "%")} 破 20 週線，移動停利出場`;
          actionReason = "波段股跌破長期生命線即代表多頭結構結束，趁仍有獲利果斷停利出場。";
        } else {
          actionPriority = 2; isRedAlert = true; guardCls = "guard-red";
          prioTag = "第2順位・止血"; prioCls = "b-prio-2";
          groupLabel = "🔴 波段出場（破 20 週生命線）";
          enruNote = `跌破 20 週生命線（${fmtNum(wma20, 2)}），波段趨勢已破，建議出清 100%。`;
          guardText = `🔴 跌破 20 週生命線（${fmtNum(wma20, 2)}），波段轉空全出`;
          actionReason = "波段股跌破長期生命線即代表多頭結構結束，建議果斷賣出 100% 把資金收回。";
        }
      } else if (ma20 > 0 && close < ma20) {
        groupRank = 1; sellPct = 50; badgeCls = "b-sell";
        if (pnlPct > 0) {
          actionPriority = 3; isRedAlert = false; guardCls = "guard-amber";
          prioTag = "第3順位・停利"; prioCls = "b-prio-3";
          groupLabel = "🚨 波段破月線（移動停利）";
          enruNote = `帳面仍賺 ${fmtSign(pnlPct * 100, 1, "%")}，但收盤跌破 20 日月線（${fmtNum(ma20, 2)}），先落袋 50%。`;
          guardText = `🟡 獲利 ${fmtSign(pnlPct * 100, 1, "%")} 破月線（${fmtNum(ma20, 2)}），先落袋 50%`;
          actionReason = "波段已有獲利但收盤跌破 20 日線，先停利 50% 保住戰果，若連兩日站不回可全出。";
        } else {
          actionPriority = 2; isRedAlert = true; guardCls = "guard-red";
          prioTag = "第2順位・止血"; prioCls = "b-prio-2";
          groupLabel = "🔴 波段破月線轉弱（先減碼）";
          enruNote = `跌破 20 日月線（${fmtNum(ma20, 2)}），波段動能轉弱，先到先執行賣出 50%（達 ${stopLimitLabel} 全出）。`;
          guardText = `🔴 跌破 20 日月線（${fmtNum(ma20, 2)}），建議先減碼 50% 防大賠`;
          actionReason = `收盤跌破 20 日線代表波段轉弱，先減碼 50% 降風險；若續跌至 ${stopLimitLabel} 或破週線立即全撤。`;
        }
      } else if (bias20Pct >= 20 && pnlPct >= 0.10) {
        // 第1順位：高檔過熱波段鎖利（反轉最快，優先處理）
        groupRank = 1; actionPriority = 1; isRedAlert = true; sellPct = 100;
        badgeCls = "b-amber"; guardCls = "guard-profit";
        prioTag = "第1順位・鎖利"; prioCls = "b-prio-1";
        groupLabel = "🔥 波段乖離過大（盯 5 日線停利）";
        enruNote = `股價高出 20 日線 +${bias20Pct.toFixed(1)}%（極度過熱），勿苦等破月線才賣！改盯 5 日線（${fmtNum(ma5, 2)}）。`;
        guardText = `🔥 獲利 ${fmtSign(pnlPct * 100, 1, "%")} 且乖離 +${bias20Pct.toFixed(1)}%，趁高優先鎖利`;
        actionReason = `高風險波段急拉末端反轉最快，建議趁強先獲利了結（或至少賣出 50%～100%），剩餘緊盯 5 日線（${fmtNum(ma5, 2)}）。`;
      } else if (pnlPct >= 0.15) {
        groupRank = 3; actionPriority = 6; badgeCls = "b-core"; guardCls = "guard-profit";
        groupLabel = "🎉 波段獲利（守月線移動停利）";
        enruNote = `站穩 20 日線（${fmtNum(ma20, 2)}）且獲利 ${fmtSign(pnlPct * 100, 1, "%")}，沿月線移動停利。`;
        guardText = `🎉 波段獲利 ${fmtSign(pnlPct * 100, 1, "%")}｜守月線（${fmtNum(ma20, 2)}）移動停利`;
        actionReason = "波段趨勢強勁且已達 +15% 獲利，可先分批鎖利，或守住 20 日線續抱讓獲利放大！";
      } else {
        groupRank = 3; actionPriority = 7;
        enruNote = `站穩 20 日線（${fmtNum(ma20, 2)}）與 20 週線（${fmtNum(wma20, 2)}），波段續抱。`;
        guardText = `🟢 波段趨勢健康｜守月線 ${fmtNum(ma20, 2)} 與 ${stopLimitLabel} 防線`;
        actionReason = "目前站穩月線且未觸及停損防線，照紀律續抱觀察即可。";
      }
    }

    return {
      ...r, name, close, chgPct, ma5, ma20, wma20, bias20Pct, fLots, tLots,
      marketVal, costVal, pnlAmt, pnlPct, estDiv, estYield, isBlackK, isCore, isObserve,
      stratMeta, stopLimit, stopLimitLabel, hitLossStop, isRedAlert,
      actionPriority, prioTag, prioCls,
      guardCls, guardText, guardRule, groupRank, groupLabel, badgeCls, sellPct,
      enruNote, daxiaNote, actionReason
    };
  });

  // 嚴格依賣出 5 階優先順序排序：
  // 1(🔥過熱鎖利) → 2(🔴虧損紅燈止血，虧越深越靠前) → 3(🚨獲利移動停利) → 4(🧹退場調節) → 5(💎可買) → 6(觀察/重檢) → 7(🛡️安心續抱)
  list.sort((a, b) => {
    if (a.actionPriority !== b.actionPriority) return a.actionPriority - b.actionPriority;
    if (a.actionPriority === 1) return b.bias20Pct - a.bias20Pct; // 過熱程度越高越靠前
    if (a.actionPriority === 2) return a.pnlPct - b.pnlPct;       // 虧損越深越靠前（例如 -35% 排在 -19% 前面）
    return b.marketVal - a.marketVal;
  });
  return list;
}

/* ==================== 九、渲染私密層畫面（庫存總覽、買股配置、賣股計畫） ==================== */
function renderPrivateViews() {
  const statusBar = document.getElementById("vault-status-bar");
  if (vaultState.loading) {
    statusBar.innerHTML = `<div class="vault-bar">⏳ 正在向 Google 試算表驗證暗號並抓取最新庫存...</div>`;
    document.getElementById("buy-plan-content").innerHTML = `<div class="empty-state">⏳ 正在連線你的私房試算表...</div>`;
    return;
  }

  if (!vaultState.unlocked) {
    statusBar.innerHTML = "";
    document.getElementById("portfolio-summary").innerHTML = "";
    const fb = document.getElementById("portfolio-filter-bar");
    if (fb) fb.innerHTML = "";
    document.getElementById("portfolio-list").innerHTML = renderVaultLockUI("私房庫存");
    document.getElementById("sell-plan-content").innerHTML = renderVaultLockUI("今日賣股計畫");
    document.getElementById("buy-plan-content").innerHTML = renderBuyPlanLocked();
    renderDividendCalendar();
    return;
  }

  const realCount = vaultState.evaluated.filter((x) => !x.isObserve).length;
  const obsCount = vaultState.evaluated.filter((x) => x.isObserve).length;
  statusBar.innerHTML = `
    <div class="vault-bar">
      <span>🔓 已解鎖試算表（持股 <strong>${realCount}</strong> 檔${obsCount ? `｜觀察 <strong>${obsCount}</strong> 檔` : ""}｜同步 ${vaultState.updatedAt}）</span>
      <div style="display:flex;gap:6px;">
        <button class="cta-btn secondary small" onclick="refreshVault()">🔄 同步</button>
        <button class="cta-btn secondary small" onclick="lockVault()">🔒 上鎖</button>
      </div>
    </div>
  `;

  renderPortfolioOverview();
  renderBuyPlanUnlocked();
  renderSellPlanUnlocked();
  renderDividendCalendar();
}

function setHoldFilter(tag) {
  activeHoldFilter = tag;
  renderPortfolioOverview();
}

// 單張卡片點擊收合／展開（只切換 DOM 狀態，不整頁重畫，流暢且保留已展開的 30 日迷你圖）
function toggleCardOpen(section, stockId) {
  const setObj = section === "sell" ? expandedSellIds : expandedHoldIds;
  const cardEl = document.getElementById(`card-${section}-${stockId}`);
  if (!cardEl) return;
  if (setObj.has(stockId)) {
    setObj.delete(stockId);
    cardEl.classList.remove("is-open");
  } else {
    setObj.add(stockId);
    cardEl.classList.add("is-open");
  }
  syncToggleAllBtn(section);
}

// 一鍵「全部展開 / 全部收合」
function toggleAllCards(section) {
  const setObj = section === "sell" ? expandedSellIds : expandedHoldIds;
  const cards = document.querySelectorAll(`.stock-card.collapsible[data-section="${section}"]`);
  const allOpen = cards.length > 0 && Array.from(cards).every((el) => el.classList.contains("is-open"));
  cards.forEach((el) => {
    const sid = el.dataset.sid;
    if (allOpen) {
      setObj.delete(sid);
      el.classList.remove("is-open");
    } else {
      setObj.add(sid);
      el.classList.add("is-open");
    }
  });
  syncToggleAllBtn(section);
}

function syncToggleAllBtn(section) {
  const btn = document.getElementById(`toggle-all-${section}`);
  if (!btn) return;
  const cards = document.querySelectorAll(`.stock-card.collapsible[data-section="${section}"]`);
  const allOpen = cards.length > 0 && Array.from(cards).every((el) => el.classList.contains("is-open"));
  btn.textContent = allOpen ? "📁 全部收合" : "📂 全部展開";
}

function renderPortfolioOverview() {
  const items = vaultState.evaluated;
  const held = items.filter((x) => !x.isObserve);
  const totalVal = held.reduce((s, x) => s + x.marketVal, 0);
  const totalCost = held.reduce((s, x) => s + x.costVal, 0);
  const totalPnl = totalVal - totalCost;
  const totalPct = totalCost > 0 ? (totalPnl / totalCost) * 100 : 0;

  const cRed = held.filter((x) => x.isRedAlert).length;
  const cSell = held.filter((x) => x.groupRank === 1).length;
  const cBuy = items.filter((x) => x.groupRank === 2).length;
  const cWatch = held.filter((x) => x.groupRank === 3).length;

  // 5:3:2 實際部位佔比（不含觀察追蹤）
  const valByStrat = { "穩健領息": 0, "價值拉回": 0, "強勢波段": 0, "預計退場": 0 };
  held.forEach((x) => {
    if (valByStrat[x.strategy] !== undefined) valByStrat[x.strategy] += x.marketVal;
    else valByStrat["強勢波段"] += x.marketVal;
  });
  const pctOf = (k) => (totalVal > 0 ? (valByStrat[k] / totalVal) * 100 : 0);
  const pDiv = pctOf("穩健領息"), pVal = pctOf("價值拉回"), pSwg = pctOf("強勢波段"), pExt = pctOf("預計退場");

  document.getElementById("portfolio-summary").innerHTML = `
    <div class="grid-4" style="margin-bottom:12px;">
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
        <div class="mini-label">🔴 紅燈 / 🚨 賣訊</div>
        <div class="mini-val"><span class="txt-sell">${cRed} 檔</span> / ${cSell} 檔</div>
        <div class="mini-sub muted">達 -8%／-10% 自動置頂</div>
      </div>
      <div class="mini-box">
        <div class="mini-label">💎 可買 / 🛡️ 續抱</div>
        <div class="mini-val"><span class="txt-buy">${cBuy} 檔</span> / ${cWatch} 檔</div>
        <div class="mini-sub muted">穩健領息已鎖定保護</div>
      </div>
    </div>

    <div class="alloc-mix-card">
      <div class="alloc-mix-head">
        <span>⚖️ 目前 5：3：2 部位配置現況</span>
        <span class="muted" style="font-weight:400;">目標：領息 50% / 拉回 30% / 波段 20%</span>
      </div>
      <div class="alloc-bar">
        <div class="alloc-seg-div" style="width:${pDiv.toFixed(1)}%"></div>
        <div class="alloc-seg-val" style="width:${pVal.toFixed(1)}%"></div>
        <div class="alloc-seg-swg" style="width:${pSwg.toFixed(1)}%"></div>
        ${pExt > 0 ? `<div class="alloc-seg-ext" style="width:${pExt.toFixed(1)}%"></div>` : ""}
      </div>
      <div class="alloc-legend">
        <span><i class="alloc-dot alloc-seg-div"></i>🛡️ 穩健領息 <strong>${pDiv.toFixed(1)}%</strong>（$${fmtInt(valByStrat["穩健領息"])}）</span>
        <span><i class="alloc-dot alloc-seg-val"></i>💎 價值拉回 <strong>${pVal.toFixed(1)}%</strong>（$${fmtInt(valByStrat["價值拉回"])}）</span>
        <span><i class="alloc-dot alloc-seg-swg"></i>🚀 強勢波段 <strong>${pSwg.toFixed(1)}%</strong>（$${fmtInt(valByStrat["強勢波段"])}）</span>
        ${pExt > 0 ? `<span><i class="alloc-dot alloc-seg-ext"></i>⏳ 預計退場 <strong>${pExt.toFixed(1)}%</strong></span>` : ""}
      </div>
    </div>
  `;

  const visible = items.filter((x) => {
    if (activeHoldFilter === "全部") return true;
    if (activeHoldFilter === "紅燈警示") return x.groupRank === 1 || x.isRedAlert;
    return x.strategy === activeHoldFilter;
  });

  // 一鍵策略篩選鈕 ＋ 全部展開／全部收合按鈕
  const filterBar = document.getElementById("portfolio-filter-bar");
  if (filterBar) {
    const cnt = (k) => items.filter((x) => x.strategy === k).length;
    const pills = [
      { key: "全部", label: `全部（${items.length}）` },
      { key: "紅燈警示", label: `🔴 賣出／紅燈（${cSell}）` },
      { key: "穩健領息", label: `🛡️ 穩健領息（${cnt("穩健領息")}）` },
      { key: "價值拉回", label: `💎 價值拉回（${cnt("價值拉回")}）` },
      { key: "強勢波段", label: `🚀 強勢波段（${cnt("強勢波段")}）` }
    ];
    if (cnt("觀察追蹤") > 0) pills.push({ key: "觀察追蹤", label: `👀 觀察追蹤（${cnt("觀察追蹤")}）` });
    if (cnt("預計退場") > 0) pills.push({ key: "預計退場", label: `⏳ 預計退場（${cnt("預計退場")}）` });

    const allOpen = visible.length > 0 && visible.every((x) => expandedHoldIds.has(x.stock_id));
    filterBar.innerHTML = `
      <div class="hold-toolbar">
        <div class="filter-pills">
          ${pills.map((p) => `<button class="pill-btn ${activeHoldFilter === p.key ? "active" : ""}" onclick="setHoldFilter('${p.key}')">${p.label}</button>`).join("")}
        </div>
        ${visible.length ? `<button type="button" id="toggle-all-hold" class="toggle-all-btn" onclick="toggleAllCards('hold')">${allOpen ? "📁 全部收合" : "📂 全部展開"}</button>` : ""}
      </div>
    `;
  }

  if (!visible.length) {
    document.getElementById("portfolio-list").innerHTML = `<div class="empty-state">目前「${activeHoldFilter}」分類下沒有標的。</div>`;
    return;
  }

  // 預設全部收合，點擊卡片頂部摘要列展開完整診斷
  document.getElementById("portfolio-list").innerHTML = visible.map((x, idx) => {
    const isOpen = expandedHoldIds.has(x.stock_id);
    return `
      <div id="card-hold-${x.stock_id}" data-section="hold" data-sid="${x.stock_id}" class="stock-card collapsible ${x.isRedAlert ? "card-red-alert" : ""} ${isOpen ? "is-open" : ""}">
        <div class="card-summary" onclick="toggleCardOpen('hold','${x.stock_id}')">
          <div class="summary-left">
            <div class="stock-name">${x.stock_id} ${x.name}</div>
            ${x.prioTag ? `<span class="badge ${x.prioCls}">${x.prioTag}</span>` : ""}
            <span class="badge ${x.stratMeta.badgeCls}">${x.stratMeta.label}</span>
            <span class="badge ${x.badgeCls}">${x.groupLabel}</span>
          </div>
          <div class="summary-right">
            <div class="stock-price">
              <div>現價 ${fmtNum(x.close, 2)} <span class="${signCls(x.chgPct)}" style="font-size:0.8rem;">(${fmtSign(x.chgPct, 2, "%")})</span></div>
              ${x.isObserve
                ? `<div class="muted" style="font-size:0.82rem;">${x.avg_cost > 0 ? "目標買價 " + fmtNum(x.avg_cost, 2) : "尚未設目標價"}</div>`
                : `<div class="${signCls(x.pnlAmt)}" style="font-size:0.85rem;">${x.pnlAmt >= 0 ? "+" : ""}${fmtInt(x.pnlAmt)} 元（${fmtSign(x.pnlPct * 100, 1, "%")}）</div>`}
            </div>
            <span class="chevron-ico" aria-hidden="true">▾</span>
          </div>
        </div>

        <div class="card-details">
          <div class="guard-banner ${x.guardCls}">
            <span>${x.guardText}</span>
            <span class="guard-rule">${x.guardRule}</span>
          </div>

          ${renderChipsHtml(x.fLots, x.tLots, x.bias20Pct)}

          <div class="kv-row">
            ${x.isObserve ? "" : `<span>持股：<strong>${fmtInt(x.shares)} 股</strong></span><span>均價：${fmtNum(x.avg_cost, 2)}</span><span>市值：$${fmtInt(x.marketVal)}</span>`}
            <span>5 日線：${fmtNum(x.ma5, 2)}</span>
            <span>月線：${fmtNum(x.ma20, 2)}</span>
            ${x.estYield > 0 ? `<span>殖利率：<strong class="gold">${(x.estYield * 100).toFixed(2)}%</strong></span>` : ""}
          </div>
          <div class="dual-views">
            <div class="view-box"><div class="view-title">⚔️ 恩如視角（趨勢／損比）</div>${x.enruNote}</div>
            <div class="view-box"><div class="view-title">📜 大俠視角（息收／體質）</div>${x.daxiaNote}</div>
          </div>
          <div class="reason-text"><strong>🕯️ 綜合建議：</strong>${x.actionReason}</div>
          ${renderCardToolsHtml(x.stock_id, "hold-" + idx)}
        </div>
      </div>
    `;
  }).join("");
}

/* ==================== 十、今日買股配置（綠燈選項 A）與今日賣股計畫 ==================== */
function renderBuyPlanLocked() {
  const lc = DATA.market_status.light_code;
  const ruleText = lc === "red"
    ? "紅燈順風：預設 70% 優先配給庫存便宜存股、30% 配給新推薦波段／共鳴股。"
    : lc === "yellow"
      ? "黃燈震盪：波段比重減半（優先照顧便宜存股，波段最多 15%）。"
      : "綠燈選項 A（折衷穩健）：波段買進固定 0%，僅在穩健領息（核心不賣）落入便宜區時小額投入 30%～40%，強制保留 60%～70% 現金！";
  return `<div class="reason-text" style="margin-top:0;margin-bottom:14px;"><strong>今日大盤資金紀律：</strong>${ruleText}</div>${renderVaultLockUI("今日買股配置與佔比")}`;
}

function updateBuyBudget(val) {
  const n = Number(val);
  vaultState.buyBudget = !isNaN(n) && n >= 0 ? n : 10000;
  renderBuyPlanUnlocked();
}

function renderBuyPlanUnlocked() {
  const box = document.getElementById("buy-plan-content");
  const lc = DATA.market_status.light_code;
  const budget = vaultState.buyBudget;

  const buyCore = vaultState.evaluated.filter((x) =>
    lc === "green" ? x.isCore && x.groupRank === 2 : x.groupRank === 2
  );

  const ownedIds = new Set(vaultState.evaluated.filter((x) => !x.isObserve).map((x) => x.stock_id));
  let swingPicks = [];
  if (lc !== "green") {
    const dualPicks = (DATA.dual_list || []).slice(0, 2).map((x) => ({
      stock_id: x.stock_id,
      name: x.name,
      close: x.close,
      source: ownedIds.has(x.stock_id) ? "庫存×雙軌共鳴" : "新推薦・雙軌共鳴",
      reason: x.dual_reason
    }));
    swingPicks = dualPicks.length
      ? dualPicks
      : (DATA.lin_list || []).slice(0, 2).map((x) => ({
          stock_id: x.stock_id,
          name: x.name,
          close: x.close,
          source: "新推薦・恩如劍譜",
          reason: x.reason
        }));
  }

  let corePct = 0, swingPct = 0;
  if (lc === "green") {
    if (buyCore.length) corePct = buyCore.some((x) => x.isBlackK) ? 40 : 30;
  } else if (lc === "yellow") {
    corePct = buyCore.length ? 60 : 0;
    swingPct = swingPicks.length ? 15 : 0;
  } else {
    corePct = buyCore.length ? 70 : 0;
    swingPct = swingPicks.length ? 30 : 0;
  }

  if (corePct === 0 && swingPct === 0) {
    box.innerHTML = `
      <div class="empty-state">
        <div class="gold" style="font-size:1.25rem;font-weight:700;margin-bottom:6px;">🛑 今日建議投入：0%（宜觀望留現金）</div>
        <p style="font-size:0.88rem;margin:0 auto;max-width:480px;">
          ${lc === "green"
            ? "目前大盤亮綠燈（波段 0%），且穩健領息標的尚未落入便宜加碼區，安心保留現金等更好買點！"
            : "今日庫存與觀察清單無便宜買訊，且無符合紀律的新波段訊號，沒好球就不揮棒！"}
        </p>
      </div>
    `;
    return;
  }

  const cashPct = Math.max(0, 100 - corePct - swingPct);
  const planRows = [];

  if (buyCore.length && corePct > 0) {
    const eachPct = corePct / buyCore.length;
    buyCore.forEach((x) => {
      const amt = budget * (eachPct / 100);
      planRows.push({
        tag: x.isObserve
          ? "🎯 觀察清單到價／便宜"
          : (lc === "green" ? "💎 綠燈打折小額撿（穩健領息）" : "💎 優先顧庫存（便宜加碼）"),
        badgeCls: "b-buy",
        stock_id: x.stock_id,
        name: x.name,
        close: x.close,
        pct: eachPct,
        amt,
        estShares: x.close > 0 ? Math.floor(amt / x.close) : 0,
        reason: x.actionReason
      });
    });
  }

  if (swingPicks.length && swingPct > 0) {
    const eachPct = swingPct / swingPicks.length;
    swingPicks.forEach((x) => {
      const amt = budget * (eachPct / 100);
      planRows.push({
        tag: "⚔️ " + x.source,
        badgeCls: "b-core",
        stock_id: x.stock_id,
        name: x.name,
        close: x.close,
        pct: eachPct,
        amt,
        estShares: x.close > 0 ? Math.floor(amt / x.close) : 0,
        reason: x.reason
      });
    });
  }

  const totalPct = corePct + swingPct;
  box.innerHTML = `
    <div class="grid-4" style="margin-bottom:10px;">
      <div class="mini-box">
        <div class="mini-label">今日建議總投入</div>
        <div class="mini-val gold">${totalPct}%</div>
        <div class="mini-sub muted">約 $${fmtInt((budget * totalPct) / 100)}</div>
      </div>
      <div class="mini-box">
        <div class="mini-label">便宜領息／到價</div>
        <div class="mini-val txt-buy">${corePct}%</div>
        <div class="mini-sub muted">${buyCore.length} 檔達標</div>
      </div>
      <div class="mini-box">
        <div class="mini-label">波段／共鳴新機會</div>
        <div class="mini-val gold">${swingPct}%</div>
        <div class="mini-sub muted">${lc === "green" ? "綠燈煞車歸零" : swingPicks.length + " 檔候選"}</div>
      </div>
      <div class="mini-box">
        <div class="mini-label">保留現金預備隊</div>
        <div class="mini-val">${cashPct}%</div>
        <div class="mini-sub muted">留著越跌越有錢撿</div>
      </div>
    </div>

    <div class="budget-input-row">
      <span>💵 試算今日打算投入的閒錢預算（新台幣）：</span>
      <input type="number" min="0" step="1000" value="${budget}" onchange="updateBuyBudget(this.value)" />
      <span class="muted" style="font-size:0.8rem;">（改完點空白處即重算零股數）</span>
    </div>

    ${planRows.map((p) => `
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

function renderSellPlanUnlocked() {
  const box = document.getElementById("sell-plan-content");
  const sellList = vaultState.evaluated.filter((x) => !x.isObserve && x.groupRank === 1);
  const coreList = vaultState.evaluated.filter((x) => x.isCore);

  let html = "";
  if (!sellList.length) {
    html += `
      <div class="empty-state" style="margin-bottom:14px;">
        <div class="txt-buy" style="font-size:1.2rem;margin-bottom:6px;">✅ 今日無賣出訊號（0% 賣出）</div>
        <div style="font-size:0.88rem;">手上的價值拉回與強勢波段持股目前皆未觸及損比紅燈（-8%／-10%）或破線警報，安心續抱即可！</div>
      </div>
    `;
  } else {
    const allOpen = sellList.every((x) => expandedSellIds.has(x.stock_id));
    html += `
      <div class="hold-toolbar">
        <span class="muted small-txt">已依「🔥過熱鎖利 → 🔴虧損止血 → 🚨移動停利 → 🧹退場調節」排好，點卡片展開明細</span>
        <button type="button" id="toggle-all-sell" class="toggle-all-btn" onclick="toggleAllCards('sell')">${allOpen ? "📁 全部收合" : "📂 全部展開"}</button>
      </div>
    `;
    html += sellList.map((x, idx) => {
      const sellShares = Math.max(1, Math.round(x.shares * (x.sellPct / 100)));
      const isOpen = expandedSellIds.has(x.stock_id);
      return `
        <div id="card-sell-${x.stock_id}" data-section="sell" data-sid="${x.stock_id}" class="stock-card collapsible ${x.isRedAlert ? "card-red-alert" : ""} ${isOpen ? "is-open" : ""}" style="border-color:var(--sell-bd);">
          <div class="card-summary" onclick="toggleCardOpen('sell','${x.stock_id}')">
            <div class="summary-left">
              <div class="stock-name">${x.stock_id} ${x.name}</div>
              ${x.prioTag ? `<span class="badge ${x.prioCls}">${x.prioTag}</span>` : ""}
              <span class="badge ${x.stratMeta.badgeCls}">${x.stratMeta.label}</span>
              <span class="badge b-sell">建議賣出：${x.sellPct}%</span>
            </div>
            <div class="summary-right">
              <div class="stock-price">
                <div class="txt-sell">約賣 ${fmtInt(sellShares)} / ${fmtInt(x.shares)} 股</div>
                <div class="${signCls(x.pnlPct)}" style="font-size:0.82rem;">
                  現價 ${fmtNum(x.close, 2)}（${fmtSign(x.pnlPct * 100, 1, "%")}）
                </div>
              </div>
              <span class="chevron-ico" aria-hidden="true">▾</span>
            </div>
          </div>

          <div class="card-details">
            <div class="guard-banner ${x.guardCls}">
              <span>${x.guardText}</span>
              <span class="guard-rule">${x.guardRule}</span>
            </div>
            ${renderChipsHtml(x.fLots, x.tLots, x.bias20Pct)}
            <div class="dual-views">
              <div class="view-box"><div class="view-title">⚔️ 恩如視角（趨勢／損比）</div>${x.enruNote}</div>
              <div class="view-box"><div class="view-title">📜 大俠視角（息收／體質）</div>${x.daxiaNote}</div>
            </div>
            <div class="reason-text"><strong>🕯️ 賣出原因：</strong>${x.actionReason}</div>
            ${renderCardToolsHtml(x.stock_id, "sell-" + idx)}
          </div>
        </div>
      `;
    }).join("");
  }

  if (coreList.length) {
    html += `
      <div class="mini-box" style="margin-top:12px;">
        <div class="gold" style="font-weight:700;font-size:0.88rem;margin-bottom:4px;">🛡️ 已鎖定保護・穩健領息（核心不賣）名單（${coreList.length} 檔）</div>
        <div class="muted" style="font-size:0.82rem;">
          ${coreList.map((x) => `${x.stock_id} ${x.name}`).join("、")} —— 已自動排除於機械停損名單外（達 -15% 僅於庫存提醒重檢體質）。
        </div>
      </div>
    `;
  }
  box.innerHTML = html;
}

/* ==================== 十一、全台股 1～12 月除息月曆 ＋ 除息填息快打雷達 ==================== */
function setCalTab(tab) {
  activeCalTab = tab;
  renderDividendCalendar();
}

function buildExDivBuckets() {
  const upcoming60 = (DATA.upcoming_exdiv || []).filter((x) => x.days_left >= 0 && x.days_left <= 60);
  const allMonths = DATA.exdiv_all_months || [];
  const monthBuckets = Array.from({ length: 12 }, () => new Map());

  allMonths.forEach((item) => {
    const ms = String(item.m || "").split(";").map((s) => parseInt(s, 10)).filter((n) => n >= 1 && n <= 12);
    ms.forEach((m) => {
      monthBuckets[m - 1].set(item.sid, {
        stock_id: item.sid,
        name: item.n,
        announced: false,
        ex_date: "",
        days_left: 999,
        cash_div: item.d || 0
      });
    });
  });

  upcoming60.forEach((u) => {
    const m = parseInt(String(u.ex_date || "").slice(5, 7), 10);
    if (m >= 1 && m <= 12) {
      const prev = monthBuckets[m - 1].get(u.stock_id);
      monthBuckets[m - 1].set(u.stock_id, {
        stock_id: u.stock_id,
        name: u.name || (prev ? prev.name : u.stock_id),
        announced: true,
        ex_date: u.ex_date,
        days_left: u.days_left,
        cash_div: u.cash_div > 0 ? u.cash_div : (prev ? prev.cash_div : 0)
      });
    }
  });

  const ownedMap = {};
  (vaultState.evaluated || []).filter((x) => !x.isObserve).forEach((x) => { ownedMap[x.stock_id] = x; });
  return { upcoming60, monthBuckets, ownedMap };
}

function renderExDivRadarSection(ownedMap) {
  const radar = DATA.exdiv_radar || [];
  const isGreen = DATA.market_status.light_code === "green";

  const greenWarn = isGreen
    ? `<div class="notice-green">🟢 <strong>綠燈煞車警報：</strong>目前台股處於空方綠燈，除息後極易「貼息套牢」。以下名單今日<strong>僅供觀察練習，切勿衝動搶短</strong>！</div>`
    : `<div class="mini-box" style="margin-bottom:12px;font-size:0.83rem;">
         💡 <strong>除息短打須知：</strong>除息當天股價會直接扣除配息金額，必須「漲回填息並超過手續費＋證交稅」才算真賺錢。
       </div>`;

  const rulesCard = `
    <div class="mini-box" style="margin-bottom:12px;font-size:0.8rem;color:var(--muted);">
      <strong class="gold">雙工法 4 道安全濾網：</strong>
      ① 未來 3～14 天除息 ｜ ② 恩如趨勢（站上 20 日與翻揚 20 週線、乖離 ≤ 8%、均量 ≥ 300 張）｜ ③ 大俠息收（殖利率 ≥ 4.5%、本益比 ≤ 22）｜ ④ 附手續費損益兩平與停損底線。
    </div>
  `;

  if (!radar.length) {
    return greenWarn + rulesCard + `
      <div class="empty-state">
        <div class="gold" style="font-size:1.15rem;font-weight:700;margin-bottom:6px;">⚡ 今日無同時通過雙工法 4 道濾網的近期除息標的</div>
        <div style="font-size:0.86rem;">寧缺勿濫！沒有好球時乖乖保留現金最安全。</div>
      </div>
    `;
  }

  const cards = radar.map((x, idx) => {
    const isOwned = !!ownedMap[x.stock_id];
    const calcHtml = (x.cash_div > 0 && x.ex_ref_price !== null)
      ? `<div class="reason-text">
           <strong>🧮 交易成本與退場紀律試算（估算來回手續費＋證交稅約 ${x.cost_pct}%）：</strong><br/>
           • 預估除息參考價：<strong>${fmtNum(x.ex_ref_price, 2)} 元</strong>（現價 ${fmtNum(x.close, 2)} － 股息 ${x.cash_div.toFixed(2)}）<br/>
           • 若參與除息：須漲回 <strong class="txt-buy">${fmtNum(x.breakeven_after_ex, 2)} 元以上</strong> 才打平交易成本；漲回 <strong>${fmtNum(x.close, 2)} 元</strong> 算完整填息。<br/>
           • 若除息前先賣：須漲破 <strong>${fmtNum(x.breakeven_pre_ex, 2)} 元</strong> 才開始獲利。<br/>
           • 🛑 防守停損底線：除息後跌破參考月線 <strong>${fmtNum(x.stop_loss_ref, 2)} 元</strong> 紀律退場。
         </div>`
      : `<div class="reason-text">
           <strong>🧮 交易成本與退場紀律試算（來回成本約 ${x.cost_pct}%）：</strong><br/>
           • 本次配息尚待公告（暫以近一年年化殖利率 ${x.est_yield_pct.toFixed(2)}% 評估）。<br/>
           • 若除息前先賣：須漲破 <strong class="txt-buy">${fmtNum(x.breakeven_pre_ex, 2)} 元</strong> 才扣完手續費與稅。<br/>
           • 🛑 防守底線：跌破 20 日月線（<strong>${fmtNum(x.stop_loss_ref, 2)} 元</strong>）即紀律退出。
         </div>`;

    return `
      <div class="stock-card" style="${isOwned ? "border-color:var(--terra);" : ""}">
        <div class="stock-head">
          <div>
            <div class="stock-name">${x.stock_id} ${x.name}</div>
            <span class="badge b-sell">⚡ ${x.days_left} 天後除息（${x.ex_date}）</span>
            <span class="badge b-buy">殖利率 ${x.est_yield_pct.toFixed(2)}%</span>
            ${isOwned ? '<span class="badge b-core">⭐ 你已持有</span>' : ""}
          </div>
          <div class="stock-price">
            <div style="font-size:1.05rem;">${fmtNum(x.close, 2)}</div>
            <div class="${signCls(x.chg_pct)}" style="font-size:0.82rem;">${fmtSign(x.chg_pct, 2, "%")}</div>
          </div>
        </div>
        ${renderChipsHtml(x.f, x.t, x.bias20)}
        <div class="kv-row">
          <span>本次公告配息：<strong class="gold">${fmtDivLabel(x.cash_div)}</strong></span>
          <span>20 日線：${fmtNum(x.ma20, 2)}</span>
          <span>20 週線：${fmtNum(x.wma20, 2)}</span>
          ${x.pe > 0 ? `<span>本益比：${fmtNum(x.pe, 1)} 倍</span>` : ""}
        </div>
        <div class="dual-views">
          <div class="view-box"><div class="view-title">⚔️ 恩如趨勢關（通過）</div>${x.enru_reason}</div>
          <div class="view-box"><div class="view-title">📜 大俠息收關（通過）</div>${x.daxia_reason}</div>
        </div>
        ${calcHtml}
        ${renderCardToolsHtml(x.stock_id, "radar-" + idx)}
      </div>
    `;
  }).join("");

  return greenWarn + rulesCard + cards;
}

function renderDividendCalendar() {
  const box = document.getElementById("div-calendar-box");
  if (!box || !DATA) return;

  const nowMonth = new Date().getMonth() + 1;
  const { upcoming60, monthBuckets, ownedMap } = buildExDivBuckets();
  const radarCount = (DATA.exdiv_radar || []).length;

  let myAnnualBanner = "";
  if (vaultState.unlocked) {
    const annualCash = vaultState.evaluated.filter((x) => !x.isObserve).reduce((sum, x) => {
      if (x.shares > 0 && x.estDiv > 0) return sum + x.shares * x.estDiv;
      if (x.shares > 0 && x.estYield > 0) return sum + x.marketVal * x.estYield;
      return sum;
    }, 0);
    myAnnualBanner = `
      <div class="mini-box" style="margin-bottom:12px;">
        <span class="muted">依目前持股推估全年股息：</span>
        <strong class="gold" style="font-size:1.05rem;">約 $${fmtInt(annualCash)} 元</strong>
        <span class="muted" style="font-size:0.78rem;">（僅供領息節奏參考）</span>
      </div>
    `;
  }

  const topPill = `
    <div class="filter-pills">
      <button class="pill-btn ${activeCalTab === "upcoming60" ? "active" : ""}" onclick="setCalTab('upcoming60')">🔥 未來 60 天已公告（${upcoming60.length} 檔）</button>
      <button class="pill-btn ${activeCalTab === "radar" ? "active" : ""}" onclick="setCalTab('radar')">⚡ 除息填息快打雷達（${radarCount} 檔）</button>
      <button class="pill-btn ${activeCalTab === String(nowMonth) ? "active" : ""}" onclick="setCalTab('${nowMonth}')">📍 本月（${nowMonth} 月）</button>
    </div>
  `;

  const monthButtons = `<div class="month-grid">` + monthBuckets.map((mapObj, idx) => {
    const m = idx + 1;
    return `
      <button class="month-btn ${activeCalTab === String(m) ? "active" : ""} ${m === nowMonth ? "is-now" : ""}" onclick="setCalTab('${m}')">
        ${m} 月<span class="m-cnt">${mapObj.size} 檔</span>
      </button>
    `;
  }).join("") + `</div>`;

  if (activeCalTab === "radar") {
    box.innerHTML = myAnnualBanner + topPill + monthButtons + renderExDivRadarSection(ownedMap);
    return;
  }

  const filterBar = `
    <div class="search-bar-row">
      <input id="cal-search-input" class="text-input" style="flex:1;min-width:190px;padding-right:12px;" type="text"
        placeholder="🔍 搜尋全台股代號或名稱（例：00919、2330）..."
        value="${calSearchKw.replace(/"/g, "&quot;")}"
        oninput="onCalFilterChange()" />
      <label style="display:inline-flex;align-items:center;gap:5px;font-size:0.82rem;cursor:pointer;">
        <input id="cal-chk-hy" type="checkbox" ${calOnlyHighYield ? "checked" : ""} onchange="onCalFilterChange()" />
        殖利率 ≥ 5%
      </label>
      ${vaultState.unlocked ? `
        <label style="display:inline-flex;align-items:center;gap:5px;font-size:0.82rem;cursor:pointer;">
          <input id="cal-chk-owned" type="checkbox" ${calOnlyOwned ? "checked" : ""} onchange="onCalFilterChange()" />
          只看我的庫存
        </label>
      ` : ""}
    </div>
  `;

  box.innerHTML = myAnnualBanner + topPill + monthButtons + filterBar + `<div id="cal-results-area"></div>`;
  renderCalResultsList();
}

function onCalFilterChange() {
  const inp = document.getElementById("cal-search-input");
  const hy = document.getElementById("cal-chk-hy");
  const own = document.getElementById("cal-chk-owned");
  if (inp) calSearchKw = inp.value;
  if (hy) calOnlyHighYield = hy.checked;
  if (own) calOnlyOwned = own.checked;
  renderCalResultsList();
}

function renderCalResultsList() {
  const area = document.getElementById("cal-results-area");
  if (!area || !DATA) return;

  const snap = DATA.market_snapshot || {};
  const { upcoming60, monthBuckets, ownedMap } = buildExDivBuckets();

  let list = [];
  if (activeCalTab === "upcoming60") {
    list = upcoming60.map((u) => ({
      stock_id: u.stock_id, name: u.name, announced: true,
      ex_date: u.ex_date, days_left: u.days_left, cash_div: u.cash_div
    }));
  } else {
    const mIdx = parseInt(activeCalTab, 10) - 1;
    list = (mIdx >= 0 && mIdx < 12) ? Array.from(monthBuckets[mIdx].values()) : [];
  }

  const kw = calSearchKw.trim().toLowerCase();
  const enriched = list.map((x) => {
    const s = snap[x.stock_id];
    const owned = ownedMap[x.stock_id];
    const yPct = owned && owned.estYield > 0 ? owned.estYield * 100 : (s && s.y > 0 ? s.y : 0);
    return { ...x, close: s ? s.c : null, yPct, isOwned: !!owned, ownedShares: owned ? owned.shares : 0 };
  }).filter((x) => {
    if (calOnlyOwned && !x.isOwned) return false;
    if (calOnlyHighYield && x.yPct < 5.0) return false;
    if (kw && !(x.stock_id.toLowerCase().includes(kw) || x.name.toLowerCase().includes(kw))) return false;
    return true;
  });

  enriched.sort((a, b) => {
    if (a.announced !== b.announced) return a.announced ? -1 : 1;
    if (a.isOwned !== b.isOwned) return a.isOwned ? -1 : 1;
    if (a.announced && b.announced && a.days_left !== b.days_left) return a.days_left - b.days_left;
    return b.yPct - a.yPct;
  });

  const titleLabel = activeCalTab === "upcoming60"
    ? `未來 60 天全市場已公告除息（共 ${enriched.length} 檔）`
    : `${activeCalTab} 月全台股除息名單（共 ${enriched.length} 檔，最多顯示前 100 筆；善用搜尋可秒查個股）`;

  const rowsHtml = !enriched.length
    ? `<div class="empty-state">查無符合條件的除息標的，可清除搜尋或切換其他月份。</div>`
    : enriched.slice(0, 100).map((x) => `
      <div class="stock-card" style="padding:10px 12px;margin-bottom:8px;${x.isOwned ? "border-color:var(--terra);" : ""}">
        <div class="stock-head">
          <div>
            <span class="stock-name">${x.stock_id} ${x.name}</span>
            ${x.announced ? '<span class="badge b-sell">📌 已公告</span>' : '<span class="badge b-watch">🕒 往年慣例</span>'}
            ${x.isOwned ? '<span class="badge b-core">⭐ 你的庫存</span>' : ""}
          </div>
          <div style="text-align:right;font-size:0.85rem;">
            ${x.announced
              ? `<span class="gold" style="font-weight:700;">${x.ex_date}</span> <span class="muted">(${x.days_left === 0 ? "今天" : x.days_left + "天後"})</span>`
              : `<span class="muted">慣例 ${activeCalTab} 月除息</span>`}
          </div>
        </div>
        <div class="kv-row">
          <span>${x.announced ? "公告現金股利" : "參考配息"}：<strong class="gold">${fmtDivLabel(x.cash_div)}</strong></span>
          ${x.close ? `<span>收盤價：${fmtNum(x.close, 2)}</span>` : ""}
          ${x.yPct > 0 ? `<span>殖利率：<strong class="txt-buy">${x.yPct.toFixed(2)}%</strong></span>` : ""}
          ${x.isOwned && x.cash_div > 0 ? `<span>庫存預估領：<strong>$${fmtInt(x.ownedShares * x.cash_div)}</strong></span>` : ""}
        </div>
      </div>
    `).join("");

  area.innerHTML = `<div class="muted" style="font-size:0.81rem;margin-bottom:10px;">${titleLabel}</div>` + rowsHtml;
}

/* ==================== 十二、分頁 4：新手教學手札 ==================== */
function renderLessons() {
  const lessons = DATA.lessons || [];
  const cats = ["全部", ...Array.from(new Set(lessons.map((l) => l.category)))];
  document.getElementById("lesson-pills").innerHTML = cats.map((c) => `
    <button class="pill-btn ${c === activeLessonCat ? "active" : ""}" onclick="setLessonCat('${c}')">${c}</button>
  `).join("");

  const kw = (document.getElementById("lesson-search").value || "").trim().toLowerCase();
  const filtered = lessons.filter((l) => {
    const catOk = activeLessonCat === "全部" || l.category === activeLessonCat;
    const text = (l.title + " " + l.summary + " " + (l.points || []).join(" ") + " " + (l.tip || "")).toLowerCase();
    return catOk && (!kw || text.includes(kw));
  });

  document.getElementById("lesson-list").innerHTML = !filtered.length
    ? `<div class="empty-state">找不到符合條件的教學卡片，換個關鍵字試試看吧！</div>`
    : filtered.map((l) => `
      <div class="lesson-card">
        <span class="badge b-core">${l.category}</span>
        <h3 style="margin:6px 0;font-size:1.02rem;color:var(--text);">${l.title}</h3>
        <p class="txt-body" style="margin:0 0 8px;font-size:0.9rem;">${l.summary}</p>
        <ul class="clue-list" style="font-size:0.86rem;">
          ${(l.points || []).map((p) => `<li>${p}</li>`).join("")}
        </ul>
        ${l.tip ? `<div class="lesson-tip">💡 小白秘訣：${l.tip}</div>` : ""}
      </div>
    `).join("");
}

function setLessonCat(cat) {
  activeLessonCat = cat;
  renderLessons();
}

// 啟動應用程式
initApp();
