// ==============================================================================
// 全域狀態管理：存放公開市場資料與解鎖後的私人庫存狀態
// ==============================================================================
let DATA = null;
let CORE_NO_SELL = new Set(["0050", "0056", "00878", "00919"]);
let APPS_SCRIPT_BASE = "";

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
// 除息月曆目前頁籤："upcoming60"（未來 60 天）、"radar"（除息填息快打雷達）、或 "1"~"12" 月
let activeCalTab = "upcoming60";
let calSearchKw = "";
let calOnlyOwned = false;
let calOnlyHighYield = false;
let currentMotto = null;

/* ==================== 數字與文字格式化工具 ==================== */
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

/* ==================== 主分頁與子分頁切換 ==================== */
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

/* ==================== 啟動：載入公開 data.json ==================== */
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

/* ==================== 今日守財箴言（自動輪播＋隨時抽籤） ==================== */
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

/* ==================== 分頁 1：大盤走勢、美股連動、近 14 天除息快報 ==================== */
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

  document.getElementById("us-market-grid").innerHTML = (DATA.us_markets || []).map((u) => `
    <div class="mini-box">
      <div class="mini-label">${u.label}</div>
      <div class="mini-val">${u.ok ? fmtNum(u.close, 2) : "暫無"}</div>
      <div class="mini-sub ${u.ok ? signCls(u.change_pct) : "muted"}">
        ${u.ok ? fmtSign(u.change_pct, 2, "%") + "（" + u.date + "）" : "休市或連線逾時"}
      </div>
    </div>
  `).join("");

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
  const areaPath =
    closePath +
    ` L ${xOf(hist.length - 1).toFixed(1)} ${(H - padB).toFixed(1)} L ${xOf(0).toFixed(1)} ${(H - padB).toFixed(1)} Z`;

  let gridHtml = "";
  for (let i = 0; i <= 3; i++) {
    const v = minV + (span * i) / 3;
    const y = yOf(v);
    gridHtml += `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="rgba(124,115,102,0.18)" stroke-dasharray="3,4" />`;
    gridHtml += `<text x="${padL - 6}" y="${y + 4}" text-anchor="end" fill="#7c7366" font-size="11">${Math.round(v).toLocaleString()}</text>`;
  }
  const idxs = [0, Math.floor(hist.length / 2), hist.length - 1];
  let xLabels = "";
  idxs.forEach((idx) => {
    const p = hist[idx];
    if (p) xLabels += `<text x="${xOf(idx)}" y="${H - 6}" text-anchor="middle" fill="#7c7366" font-size="11">${p.d.slice(5)}</text>`;
  });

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
  const ownedSet = new Set((vaultState.rows || []).map((r) => r.stock_id));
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

/* ==================== 分頁 2：雙軌共鳴、恩如劍譜、大俠心法 ==================== */
function renderTab2Public() {
  const isGreen = DATA.market_status.light_code === "green";
  const greenBanner = isGreen
    ? `<div class="notice-green">🟢 今日大盤亮綠燈：本區波段候選僅供加入自選追蹤觀察，依選項 A 紀律暫停追買波段股。</div>`
    : "";
  document.getElementById("dual-market-notice").innerHTML = greenBanner;
  document.getElementById("lin-market-notice").innerHTML = greenBanner;

  const ownedMap = {};
  (vaultState.rows || []).forEach((r) => { ownedMap[r.stock_id] = r.strategy; });
  const ownedBadge = (sid) =>
    ownedMap[sid] ? `<span class="badge b-core">📦 你已持有（${ownedMap[sid]}）</span>` : "";

  const dual = DATA.dual_list || [];
  document.getElementById("dual-list").innerHTML = !dual.length
    ? `<div class="empty-state">🌫️ 今日盤面尚未出現「趨勢強＋高息便宜」同時成立的雙軌標的，可分別參考恩如劍譜或大俠心法。</div>`
    : dual.map((x) => `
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
        <div class="kv-row">
          <span>20 日線：${fmtNum(x.ma20, 2)}</span>
          <span>20 週線：${fmtNum(x.wma20, 2)}</span>
          <span>資料來源：${x.yield_source || "官方殖利率"}</span>
        </div>
        <div class="reason-text">${x.dual_reason}</div>
      </div>
    `).join("");

  const lin = DATA.lin_list || [];
  document.getElementById("lin-list").innerHTML = !lin.length
    ? `<div class="empty-state">今日全台股無同時滿足「站上翻揚 20 週線＋突破 20 日高＋爆量 1.5 倍」的波段標的。</div>`
    : lin.map((x) => `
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
        <div class="kv-row">
          <span>20 日線：${fmtNum(x.ma20, 2)}</span>
          <span>20 週線：${fmtNum(x.wma20, 2)}（翻揚）</span>
          <span>近 20 日前高：${fmtNum(x.high20, 2)}</span>
        </div>
        <div class="reason-text">${x.reason}</div>
      </div>
    `).join("");

  const dax = DATA.daxia_list || [];
  document.getElementById("daxia-list").innerHTML = !dax.length
    ? `<div class="empty-state">今日無符合大俠高息便宜條件之標的。</div>`
    : dax.map((x) => {
      const zCls = x.zone.includes("便宜") ? "b-buy" : x.zone.includes("合理") ? "b-core" : "b-watch";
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
          <div class="kv-row">
            <span>來源：${x.yield_source || "官方表"}</span>
            ${x.pe > 0 ? `<span>本益比：${fmtNum(x.pe, 1)} 倍</span>` : ""}
            ${x.pay_months ? `<span>常見配息月：${x.pay_months.replace(/;/g, "、")} 月</span>` : ""}
          </div>
          <div class="reason-text">${x.reason}</div>
        </div>
      `;
    }).join("");
}

/* ==================== 私密層：Google Apps Script 暗號解鎖 ==================== */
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

function normalizeRow(r) {
  let sid = String(r.stock_id || "").trim();
  if (/^\d{2,3}$/.test(sid)) sid = sid.padStart(4, "0");
  const toNum = (v) => {
    if (v === "" || v === null || v === undefined) return null;
    const n = Number(String(v).replace(/,/g, "").replace(/%/g, "").trim());
    return isNaN(n) ? null : n;
  };
  const rawStrategy = String(r.strategy || "").trim();
  let strategy = "一般持股";
  if (rawStrategy === "核心不賣" || rawStrategy === "核心存股" || CORE_NO_SELL.has(sid)) {
    strategy = "核心不賣";
  } else if (rawStrategy === "預計退場" || rawStrategy === "慢慢賣") {
    strategy = "預計退場";
  }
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

/* ==================== 前端即時雙視角庫存評估 ==================== */
function evaluatePortfolioJS(rows) {
  const snap = DATA.market_snapshot || {};
  const divMeta = DATA.dividend_meta_map || {};

  const list = rows.map((r) => {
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
    const pnlPct = costVal > 0 ? pnlAmt / costVal : 0;

    const estDiv = dm ? dm.est_dividend : 0;
    let estYield = 0;
    if (estDiv > 0 && close > 0) estYield = estDiv / close;
    else if (s && s.y > 0) estYield = s.y / 100.0;

    const isBlackK = close < openP;
    const isCore = r.strategy === "核心不賣" || CORE_NO_SELL.has(r.stock_id);

    let groupRank = 3;
    let groupLabel = "👀 需觀察";
    let badgeCls = "b-watch";
    let sellPct = 0;
    let enruNote = "";
    let daxiaNote = "";
    let actionReason = "";

    if (r.strategy === "預計退場") {
      enruNote = close < ma20
        ? `跌破 20 日線（${fmtNum(ma20, 2)}），轉弱可分批出`
        : high20 > 0 && close >= high20 * 0.99
          ? `逼近近 20 日高點（${fmtNum(high20, 2)}），可逢高分批`
          : `位於月線（${fmtNum(ma20, 2)}）與近高間整理`;
      daxiaNote = "已標記為預計退場，不再加碼買進。";
      if (close < ma20 || (high20 > 0 && close >= high20 * 0.99)) {
        groupRank = 1;
        groupLabel = close < ma20 ? "🚨 預計退場（破月線減碼）" : "🚨 預計退場（逢高分批）";
        badgeCls = "b-sell";
        sellPct = 25;
        actionReason = "建議趁機分批賣出 20%～30%，配合領息節奏優雅退場。";
      } else {
        groupRank = 3;
        groupLabel = "👀 預計退場（續等賣點）";
        badgeCls = "b-watch";
        actionReason = "尚未碰到高點或破月線，先抱著等更好的分批賣點。";
      }
    } else if (isCore) {
      const buyTh = r.target_yield_buy && r.target_yield_buy > 0 ? r.target_yield_buy : 0.055;
      const hit0050 = r.stock_id === "0050" && close < ma20;
      const hitYield = r.stock_id !== "0050" && estYield >= buyTh;
      enruNote = "核心底倉已開啟不賣保護，不因短線破線賣出。";
      daxiaNote = hit0050
        ? `股價拉回至 20 日線（${fmtNum(ma20, 2)}）下方，進入分批承接區。`
        : estYield > 0
          ? `目前推估殖利率 ${(estYield * 100).toFixed(2)}%（便宜門檻 ${(buyTh * 100).toFixed(1)}%）。`
          : "長期核心底倉追蹤。";

      if (hit0050 || hitYield) {
        groupRank = 2;
        groupLabel = "💎 核心不賣（便宜可買）";
        badgeCls = "b-buy";
        actionReason = hit0050
          ? "0050 回測 20 日均線下方，適合依閒錢預算分批買進。"
          : `殖利率達 ${(estYield * 100).toFixed(2)}% 落入便宜區` + (isBlackK ? "且昨日收黑 K，適合逢低分批加碼。" : "，可列為今日分批買進候選。");
      } else {
        groupRank = 3;
        groupLabel = "🛡️ 核心不賣（安心續抱）";
        badgeCls = "b-core";
        actionReason = "尚未跌入便宜打折區，安心續抱累積股息即可。";
      }
    } else {
      const hitStop = r.custom_stop_pct !== null && pnlPct <= r.custom_stop_pct;
      let enruState = "hold";
      if (hitStop) {
        enruState = "sell_all";
        enruNote = `帳面 ${fmtSign(pnlPct * 100, 1, "%")} 觸及自訂停損線，紀律建議出場 100%。`;
      } else if (wma20 > 0 && close < wma20) {
        enruState = "sell_all";
        enruNote = `跌破 20 週生命線（${fmtNum(wma20, 2)}），趨勢偏空，建議賣出 100%。`;
      } else if (ma20 > 0 && close < ma20) {
        enruState = "sell_part";
        enruNote = `跌破 20 日月線（${fmtNum(ma20, 2)}）但仍守 20 週線，建議先減碼 30%。`;
      } else {
        enruNote = `站穩 20 日線（${fmtNum(ma20, 2)}）與 20 週線（${fmtNum(wma20, 2)}），趨勢續抱。`;
      }

      const buyTh = r.target_yield_buy && r.target_yield_buy > 0 ? r.target_yield_buy : 0.055;
      const sellTh = r.target_yield_sell && r.target_yield_sell > 0 ? r.target_yield_sell : 0.035;
      let daxiaState = "hold";
      if (estYield <= 0) {
        daxiaState = "none";
        daxiaNote = "暫無官方配息／殖利率資料，以恩如均線趨勢為主。";
      } else if (estYield >= buyTh) {
        daxiaState = "buy";
        daxiaNote = `殖利率 ${(estYield * 100).toFixed(2)}% 落入便宜區（≥ ${(buyTh * 100).toFixed(1)}%），偏存股可分批撿。`;
      } else if (estYield <= sellTh) {
        daxiaState = "sell_part";
        daxiaNote = `殖利率僅 ${(estYield * 100).toFixed(2)}% 偏貴（≤ ${(sellTh * 100).toFixed(1)}%），若賺價差可分批調節 30%。`;
      } else {
        daxiaNote = `殖利率 ${(estYield * 100).toFixed(2)}% 屬合理區，暫不加碼、續抱領息。`;
      }

      if (enruState === "sell_all") {
        groupRank = 1;
        badgeCls = "b-sell";
        if (daxiaState === "buy") {
          groupLabel = "⚠️ 兩派分歧（破週線／息收便宜）";
          sellPct = 50;
          actionReason = "趨勢轉空但殖利率偏高：偏波段紀律建議減碼 50%～100%；若改長期領息可減輕賣出比例。";
        } else {
          groupLabel = "🚨 可賣出（波段紀律出場）";
          sellPct = 100;
          actionReason = "趨勢跌破長期生命線且無高息保護，建議紀律賣出 100% 把資金收回來。";
        }
      } else if (enruState === "sell_part") {
        groupRank = 1;
        badgeCls = "b-sell";
        sellPct = 30;
        groupLabel = daxiaState === "buy" ? "⚠️ 兩派分歧（破月線／息收便宜）" : "🚨 可賣出（破月線先減碼）";
        actionReason = daxiaState === "buy"
          ? "短線跌破月線、但殖利率進便宜區：偏波段先減碼 30% 鎖風險；偏存股領息可暫緩賣出。"
          : "短線跌破 20 日月線，建議先賣出 30% 降低波動，若再破 20 週線則全出。";
      } else if (daxiaState === "sell_part") {
        groupRank = 1;
        groupLabel = "🚨 可賣出（殖利率偏貴調節）";
        badgeCls = "b-sell";
        sellPct = 30;
        actionReason = "股價漲高導致殖利率偏低，若帳面已有不錯價差，可依大俠心法分批獲利調節 30%。";
      } else if (daxiaState === "buy") {
        groupRank = 2;
        groupLabel = "💎 可買進（趨勢穩＋息收便宜）";
        badgeCls = "b-buy";
        actionReason = "均線未破且殖利率落入便宜區，大盤非綠燈時可考慮分批加碼（綠燈期間優先買核心不賣）。";
      } else {
        groupRank = 3;
        groupLabel = "👀 需觀察（雙派皆無賣訊）";
        badgeCls = "b-watch";
        actionReason = "目前趨勢與殖利率皆在安全區間，安心續抱觀察即可。";
      }
    }

    return {
      ...r, name, close, chgPct, ma20, wma20, marketVal, costVal, pnlAmt, pnlPct,
      estDiv, estYield, isBlackK, isCore, groupRank, groupLabel, badgeCls, sellPct,
      enruNote, daxiaNote, actionReason
    };
  });

  list.sort((a, b) => a.groupRank - b.groupRank || b.marketVal - a.marketVal);
  return list;
}

/* ==================== 渲染私密層畫面 ==================== */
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
    document.getElementById("portfolio-list").innerHTML = renderVaultLockUI("私房庫存");
    document.getElementById("sell-plan-content").innerHTML = renderVaultLockUI("今日賣股計畫");
    document.getElementById("buy-plan-content").innerHTML = renderBuyPlanLocked();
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
  renderBuyPlanUnlocked();
  renderSellPlanUnlocked();
  renderDividendCalendar();
}

function renderPortfolioOverview() {
  const items = vaultState.evaluated;
  const totalVal = items.reduce((s, x) => s + x.marketVal, 0);
  const totalCost = items.reduce((s, x) => s + x.costVal, 0);
  const totalPnl = totalVal - totalCost;
  const totalPct = totalCost > 0 ? (totalPnl / totalCost) * 100 : 0;

  const cSell = items.filter((x) => x.groupRank === 1).length;
  const cBuy = items.filter((x) => x.groupRank === 2).length;
  const cWatch = items.filter((x) => x.groupRank === 3).length;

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
        <div class="mini-val"><span class="txt-sell">${cSell} 檔</span> / <span class="txt-buy">${cBuy} 檔</span></div>
        <div class="mini-sub muted">已依緊急度由上而下排好</div>
      </div>
      <div class="mini-box">
        <div class="mini-label">🛡️/👀 續抱觀察</div>
        <div class="mini-val">${cWatch} 檔</div>
        <div class="mini-sub muted">核心不賣已開啟保護</div>
      </div>
    </div>
  `;

  document.getElementById("portfolio-list").innerHTML = items.map((x) => `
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
        ${x.estYield > 0 ? `<span>殖利率：<strong class="gold">${(x.estYield * 100).toFixed(2)}%</strong></span>` : ""}
      </div>
      <div class="dual-views">
        <div class="view-box"><div class="view-title">⚔️ 恩如視角（趨勢）</div>${x.enruNote}</div>
        <div class="view-box"><div class="view-title">📜 大俠視角（息收）</div>${x.daxiaNote}</div>
      </div>
      <div class="reason-text"><strong>🕯️ 綜合建議：</strong>${x.actionReason}</div>
    </div>
  `).join("");
}

/* ==================== 今日買股配置（綠燈選項 A） ==================== */
function renderBuyPlanLocked() {
  const lc = DATA.market_status.light_code;
  const ruleText = lc === "red"
    ? "紅燈順風：預設 70% 優先配給庫存便宜存股、30% 配給新推薦波段／共鳴股。"
    : lc === "yellow"
      ? "黃燈震盪：波段比重減半（優先照顧便宜存股，波段最多 15%）。"
      : "綠燈選項 A（折衷穩健）：波段買進固定 0%，僅在核心不賣落入便宜區時小額投入 30%～40%，強制保留 60%～70% 現金！";
  return `
    <div class="reason-text" style="margin-top:0;margin-bottom:14px;">
      <strong>今日大盤資金紀律：</strong>${ruleText}
    </div>
    ${renderVaultLockUI("今日買股配置與佔比")}
  `;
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

  const ownedIds = new Set(vaultState.evaluated.map((x) => x.stock_id));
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

  let corePct = 0;
  let swingPct = 0;

  if (lc === "green") {
    swingPct = 0;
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
            ? "目前大盤亮綠燈（波段 0%），且核心不賣標的尚未落入便宜加碼區，安心保留現金等更好買點！"
            : "今日庫存無便宜加碼訊號，且無符合紀律的新波段訊號，沒好球就不揮棒！"}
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
        tag: lc === "green" ? "💎 綠燈打折小額撿（核心不賣）" : "💎 優先顧庫存（便宜加碼）",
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
        <div class="mini-label">庫存便宜存股</div>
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
      <span class="muted" style="font-size:0.8rem;">（改完數字點空白處即重算零股數）</span>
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

/* ==================== 今日賣股計畫 ==================== */
function renderSellPlanUnlocked() {
  const box = document.getElementById("sell-plan-content");
  const sellList = vaultState.evaluated.filter((x) => x.groupRank === 1);
  const coreList = vaultState.evaluated.filter((x) => x.isCore);

  let html = "";
  if (!sellList.length) {
    html += `
      <div class="empty-state" style="margin-bottom:14px;">
        <div class="txt-buy" style="font-size:1.2rem;margin-bottom:6px;">✅ 今日無賣出訊號（0% 賣出）</div>
        <div style="font-size:0.88rem;">手上的一般持股目前皆無破線或過貴警報，預計退場標的亦尚未觸發分批點，安心續抱即可！</div>
      </div>
    `;
  } else {
    html += sellList.map((x) => {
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
              <div class="txt-sell">約賣出 ${fmtInt(sellShares)} 股 / 共 ${fmtInt(x.shares)} 股</div>
              <div class="${signCls(x.pnlPct)}" style="font-size:0.82rem;">
                現價 ${fmtNum(x.close, 2)}（帳面 ${fmtSign(x.pnlPct * 100, 1, "%")}）
              </div>
            </div>
          </div>
          <div class="dual-views">
            <div class="view-box"><div class="view-title">⚔️ 恩如視角</div>${x.enruNote}</div>
            <div class="view-box"><div class="view-title">📜 大俠視角</div>${x.daxiaNote}</div>
          </div>
          <div class="reason-text"><strong>🕯️ 賣出原因：</strong>${x.actionReason}</div>
        </div>
      `;
    }).join("");
  }

  if (coreList.length) {
    html += `
      <div class="mini-box" style="margin-top:12px;">
        <div class="gold" style="font-weight:700;font-size:0.88rem;margin-bottom:4px;">🛡️ 已鎖定保護・原則不賣之核心存股（${coreList.length} 檔）</div>
        <div class="muted" style="font-size:0.82rem;">
          ${coreList.map((x) => `${x.stock_id} ${x.name}`).join("、")} —— 已自動排除於賣出名單外。
        </div>
      </div>
    `;
  }
  box.innerHTML = html;
}

/* ==================== 全台股 1～12 月除息月曆 ＋ 除息填息快打雷達 ==================== */
function setCalTab(tab) {
  activeCalTab = tab;
  renderDividendCalendar();
}

// 彙整 1~12 月全台股除息分桶資料（供月曆外殼與搜尋結果共用）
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
  (vaultState.evaluated || []).forEach((x) => { ownedMap[x.stock_id] = x; });
  return { upcoming60, monthBuckets, ownedMap };
}

function renderExDivRadarSection(ownedMap) {
  const radar = DATA.exdiv_radar || [];
  const isGreen = DATA.market_status.light_code === "green";

  const greenWarn = isGreen
    ? `<div class="notice-green">🟢 <strong>綠燈煞車警報：</strong>目前台股處於空方綠燈，市場追價意願低、除息後極易「貼息套牢」。以下名單今日<strong>僅供觀察練習，切勿衝動進場搶短</strong>！</div>`
    : `<div class="mini-box" style="margin-bottom:12px;font-size:0.83rem;">
         💡 <strong>除息短打新手須知：</strong>除息當天股價會直接扣除配息金額，必須「漲回填息並超過交易手續費＋證交稅」才算真賺錢；也可觀察除息前若已有拉抬，於除息前一日先行獲利了結。
       </div>`;

  const rulesCard = `
    <div class="mini-box" style="margin-bottom:12px;font-size:0.8rem;color:var(--muted);">
      <strong class="gold">雙工法 4 道安全濾網：</strong>
      ① 未來 3～14 天除息 ｜ ② 恩如趨勢（站上 20 日與翻揚 20 週線、乖離 ≤ 8%、均量 ≥ 300 張）｜ ③ 大俠息收（年殖利率 ≥ 4.5%、個股本益比 ≤ 22）｜ ④ 附來回手續費損益兩平價與停損底線。
    </div>
  `;

  if (!radar.length) {
    return greenWarn + rulesCard + `
      <div class="empty-state">
        <div class="gold" style="font-size:1.15rem;font-weight:700;margin-bottom:6px;">⚡ 今日無同時通過雙工法 4 道濾網的近期除息標的</div>
        <div style="font-size:0.86rem;">寧缺勿濫！沒有「趨勢站穩＋高息保護」的除息好球時，乖乖保留現金最安全。</div>
      </div>
    `;
  }

  const cards = radar.map((x) => {
    const isOwned = !!ownedMap[x.stock_id];
    let calcHtml = "";
    if (x.cash_div > 0 && x.ex_ref_price !== null) {
      calcHtml = `
        <div class="reason-text">
          <strong>🧮 交易成本與退場紀律試算（估算來回手續費＋證交稅約 ${x.cost_pct}%）：</strong><br/>
          • 預估除息參考價：<strong>${fmtNum(x.ex_ref_price, 2)} 元</strong>（現價 ${fmtNum(x.close, 2)} － 股息 ${x.cash_div.toFixed(2)}）<br/>
          • 若參與除息：除息後股價至少須漲回 <strong class="txt-buy">${fmtNum(x.breakeven_after_ex, 2)} 元以上</strong> 才打平交易成本；漲回 <strong>${fmtNum(x.close, 2)} 元</strong> 才算完整填息賺滿股息。<br/>
          • 若除息前先賣（只賺除息前波段）：須漲破 <strong>${fmtNum(x.breakeven_pre_ex, 2)} 元</strong> 才開始獲利。<br/>
          • 🛑 短打防守停損底線：除息後若跌破參考月線 <strong>${fmtNum(x.stop_loss_ref, 2)} 元</strong>，務必紀律退場。
        </div>
      `;
    } else {
      calcHtml = `
        <div class="reason-text">
          <strong>🧮 交易成本與退場紀律試算（估算來回手續費＋證交稅約 ${x.cost_pct}%）：</strong><br/>
          • 本次確切配息金額尚待投信／公司公告（暫以近一年年化殖利率 ${x.est_yield_pct.toFixed(2)}% 評估）。<br/>
          • 若除息前搶反彈先賣：股價須漲破 <strong class="txt-buy">${fmtNum(x.breakeven_pre_ex, 2)} 元</strong> 才扣完手續費與證交稅。<br/>
          • 🛑 短打防守底線：跌破 20 日月線（<strong>${fmtNum(x.stop_loss_ref, 2)} 元</strong>）即紀律退出。
        </div>
      `;
    }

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
      </div>
    `;
  }).join("");

  return greenWarn + rulesCard + cards;
}

// 【本次修復】切換月份／解鎖時畫出上方按鈕與固定搜尋框；打字時只刷新下方 #cal-results-area，不再搶走游標焦點
function renderDividendCalendar() {
  const box = document.getElementById("div-calendar-box");
  if (!box || !DATA) return;

  const nowMonth = new Date().getMonth() + 1;
  const { upcoming60, monthBuckets, ownedMap } = buildExDivBuckets();
  const radarCount = (DATA.exdiv_radar || []).length;

  let myAnnualBanner = "";
  if (vaultState.unlocked) {
    const annualCash = vaultState.evaluated.reduce((sum, x) => {
      if (x.shares > 0 && x.estDiv > 0) return sum + x.shares * x.estDiv;
      if (x.shares > 0 && x.estYield > 0) return sum + x.marketVal * x.estYield;
      return sum;
    }, 0);
    myAnnualBanner = `
      <div class="mini-box" style="margin-bottom:12px;">
        <span class="muted">依目前持股與預估／官方殖利率推估全年股息：</span>
        <strong class="gold" style="font-size:1.05rem;">約 $${fmtInt(annualCash)} 元</strong>
        <span class="muted" style="font-size:0.78rem;">（僅供領息節奏參考）</span>
      </div>
    `;
  }

  const topPill = `
    <div class="filter-pills">
      <button class="pill-btn ${activeCalTab === "upcoming60" ? "active" : ""}" onclick="setCalTab('upcoming60')">
        🔥 未來 60 天已公告（${upcoming60.length} 檔）
      </button>
      <button class="pill-btn ${activeCalTab === "radar" ? "active" : ""}" onclick="setCalTab('radar')">
        ⚡ 除息填息快打雷達（${radarCount} 檔）
      </button>
      <button class="pill-btn ${activeCalTab === String(nowMonth) ? "active" : ""}" onclick="setCalTab('${nowMonth}')">
        📍 快速看本月（${nowMonth} 月）
      </button>
    </div>
  `;

  const monthButtons = `<div class="month-grid">` + monthBuckets.map((mapObj, idx) => {
    const m = idx + 1;
    const isAct = activeCalTab === String(m);
    const isNow = m === nowMonth;
    return `
      <button class="month-btn ${isAct ? "active" : ""} ${isNow ? "is-now" : ""}" onclick="setCalTab('${m}')">
        ${m} 月
        <span class="m-cnt">${mapObj.size} 檔</span>
      </button>
    `;
  }).join("") + `</div>`;

  if (activeCalTab === "radar") {
    box.innerHTML = myAnnualBanner + topPill + monthButtons + renderExDivRadarSection(ownedMap);
    return;
  }

  // 搜尋框與勾選項獨立放在外殼裡，輸入文字只觸發 onCalFilterChange() 更新下方清單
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

// 【本次修復】打字或切換勾選項時只更新下方結果，不重建搜尋框，連續輸入順暢不中斷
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
      stock_id: u.stock_id,
      name: u.name,
      announced: true,
      ex_date: u.ex_date,
      days_left: u.days_left,
      cash_div: u.cash_div
    }));
  } else {
    const mIdx = parseInt(activeCalTab, 10) - 1;
    list = mIdx >= 0 && mIdx < 12 ? Array.from(monthBuckets[mIdx].values()) : [];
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

/* ==================== 分頁 4：新手教學卡片 ==================== */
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

initApp();
