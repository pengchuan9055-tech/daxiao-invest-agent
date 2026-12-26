// 大霄智投 —— 前端交互逻辑（原生 JS，零外部依赖）
(() => {
  "use strict";

  const state = {
    overview: null,
    stocksLoaded: false,
    etfsLoaded: false,
    portfolioLoaded: false,
    knowledgeLoaded: false,
    presets: {},
    currentStep: 4,
    acTimer: null,
  };

  // ── 工具函数 ────────────────────────────────────────────────────────────────
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  function esc(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function clsByNum(v) {
    const n = Number(v);
    if (!Number.isFinite(n) || n === 0) return "";
    return n > 0 ? "up" : "down";
  }

  function fmtSigned(v, dec = 2) {
    const n = Number(v);
    if (!Number.isFinite(n)) return "--";
    return (n > 0 ? "+" : "") + n.toFixed(dec);
  }

  function toast(msg, ms = 2800) {
    const el = $("#toast");
    el.textContent = msg;
    el.classList.remove("hidden");
    clearTimeout(toast._t);
    toast._t = setTimeout(() => el.classList.add("hidden"), ms);
  }

  async function api(url, opts = {}) {
    const resp = await fetch(url, opts);
    const data = await resp.json().catch(() => ({ ok: false, error: "响应解析失败" }));
    if (!resp.ok && data.ok === undefined) {
      data.ok = false;
      data.error = data.error || `请求失败 (${resp.status})`;
    }
    return data;
  }

  // 安全轻量 Markdown 渲染（支持标题、加粗、斜体、引用、列表、表格、行内代码、分隔线）
  function renderMarkdown(raw) {
    const lines = String(raw ?? "").replace(/\r\n/g, "\n").split("\n");
    const out = [];
    let inList = false;
    let inTable = false;

    const inline = (s) => {
      let t = esc(s);
      t = t.replace(/`([^`]+)`/g, "<code>$1</code>");
      t = t.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
      t = t.replace(/\*([^*]+)\*/g, "<em>$1</em>");
      return t;
    };

    const closeList = () => {
      if (inList) { out.push("</ul>"); inList = false; }
    };
    const closeTable = () => {
      if (inTable) { out.push("</tbody></table>"); inTable = false; }
    };

    for (let i = 0; i < lines.length; i++) {
      const line = lines[i];
      const trim = line.trim();

      if (!trim) {
        closeList();
        closeTable();
        continue;
      }
      if (/^---+$/.test(trim)) {
        closeList(); closeTable();
        out.push("<hr/>");
        continue;
      }
      // 表格行
      if (trim.startsWith("|") && trim.endsWith("|")) {
        closeList();
        const cells = trim.slice(1, -1).split("|").map((c) => c.trim());
        // 分隔行跳过
        if (cells.every((c) => /^:?-{2,}:?$/.test(c))) continue;
        if (!inTable) {
          out.push("<table><thead><tr>" + cells.map((c) => `<th>${inline(c)}</th>`).join("") + "</tr></thead><tbody>");
          inTable = true;
        } else {
          out.push("<tr>" + cells.map((c) => `<td>${inline(c)}</td>`).join("") + "</tr>");
        }
        continue;
      }
      closeTable();

      if (/^#{1,4}\s+/.test(trim)) {
        closeList();
        out.push(`<h3>${inline(trim.replace(/^#{1,4}\s+/, ""))}</h3>`);
        continue;
      }
      if (trim.startsWith(">")) {
        closeList();
        out.push(`<blockquote>${inline(trim.replace(/^>\s*/, ""))}</blockquote>`);
        continue;
      }
      if (/^[-*•]\s+/.test(trim)) {
        if (!inList) { out.push("<ul>"); inList = true; }
        out.push(`<li>${inline(trim.replace(/^[-*•]\s+/, ""))}</li>`);
        continue;
      }
      closeList();
      out.push(`<p>${inline(trim)}</p>`);
    }
    closeList();
    closeTable();
    return `<div class="md">${out.join("")}</div>`;
  }

  // ── 导航与主题 ──────────────────────────────────────────────────────────────
  function switchView(name) {
    $$(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
    $$(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${name}`));

    if (name === "market" && !state.overview) loadOverview();
    if (name === "stocks" && !state.stocksLoaded) loadStocks();
    if (name === "etfs" && !state.etfsLoaded) loadEtfs();
    if (name === "portfolio" && !state.portfolioLoaded) loadPortfolio();
    if (name === "knowledge" && !state.knowledgeLoaded) {
      loadKnowledgeStats();
      loadSettings();
    }
  }

  function initTheme() {
    const saved = localStorage.getItem("daxiao_theme") || "dark";
    document.documentElement.setAttribute("data-theme", saved);
    $("#themeToggleBtn").textContent = saved === "dark" ? "切换浅色主题" : "切换深色主题";
  }

  // ── 健康检查与顶部行情条 ───────────────────────────────────────────────────
  async function loadHealth() {
    const d = await api("/api/health");
    if (!d.ok) return;
    const pill = $("#engineStatusPill");
    const txt = $("#engineStatusText");
    if (d.llm_ready) {
      pill.classList.add("llm");
      txt.textContent = `大模型: ${d.llm_model}`;
    } else {
      pill.classList.remove("llm");
      txt.textContent = "内置实时量化引擎";
    }
    $("#kbMiniStat").textContent = `知识库已收录 ${d.kb_chunks} 条核心段落`;
  }

  async function loadOverview(force = false) {
    try {
      const d = await api("/api/overview");
      state.overview = d;
      renderTicker(d);
      renderMarketView(d);
      if (force) toast("已刷新最新联网行情与风向标");
    } catch (e) {
      $("#tickerItems").innerHTML = `<span class="ticker-loading">行情联网超时，请点击右侧刷新重试</span>`;
    }
  }

  function renderTicker(d) {
    const m = d.metrics || {};
    const list = [...(d.indices?.a_share || []).slice(0, 5), ...(d.indices?.hk_share || []).slice(0, 1)];
    const chips = list.map((x) => {
      const c = clsByNum(x.change_pct);
      return `<span class="ticker-chip">
        <span class="t-name">${esc(x.name)}</span>
        <span class="t-val ${c}">${x.price}</span>
        <span class="t-chg ${c}">${fmtSigned(x.change_pct)}%</span>
      </span>`;
    });
    chips.push(`<span class="ticker-chip">
      <span class="t-name">股债差ERP</span>
      <span class="t-val gold">${m.erp ?? "--"}%</span>
    </span>`);
    chips.push(`<span class="ticker-chip">
      <span class="t-name">温度</span>
      <span class="t-val gold">${d.temperature}°</span>
    </span>`);
    $("#tickerItems").innerHTML = chips.join("");
    $("#tickerTime").textContent = (d.updated_at || "").slice(11, 19);
  }

  // ── 视图 1：智能体对话 ─────────────────────────────────────────────────────
  function appendChatMessage(msg, scroll = true) {
    const wrap = $("#chatMessages");
    const role = msg.role === "user" ? "user" : "assistant";
    const div = document.createElement("div");
    div.className = `msg ${role}`;

    const avatar = role === "user" ? "我" : "霄";
    let bodyHtml = role === "user" ? esc(msg.content).replace(/\n/g, "<br/>") : renderMarkdown(msg.content);

    let extraHtml = "";
    if (role === "assistant") {
      const traces = Array.isArray(msg.tool_trace) ? msg.tool_trace : [];
      const refs = Array.isArray(msg.book_refs) ? msg.book_refs : [];
      if (traces.length) {
        extraHtml += `<details class="trace-details"><summary>🔍 已执行 ${traces.length} 次实时联网/知识库调用</summary>` +
          traces.map((t) => `<div class="trace-item"><strong>${esc(t.tool)}</strong>：${esc(t.summary)}</div>`).join("") +
          `</details>`;
      }
      if (refs.length) {
        extraHtml += `<details class="trace-details"><summary>📖 原著依据引用（${refs.length} 段）</summary>` +
          refs.map((r) => `<div class="book-ref-card"><strong>《${esc(r.chapter)}》</strong>：${esc(r.text)}</div>`).join("") +
          `</details>`;
      }
    }

    const modeLabel = msg.mode && msg.mode.startsWith("llm:") ? ` · 大模型(${msg.mode.slice(4)})` : (role === "assistant" ? " · 内置实时引擎" : "");
    div.innerHTML = `
      <div class="msg-avatar">${avatar}</div>
      <div>
        <div class="msg-bubble">${bodyHtml}${extraHtml}</div>
        <div class="msg-meta">${esc(msg.time || "")}${esc(modeLabel)}</div>
      </div>`;
    wrap.appendChild(div);
    if (scroll) wrap.scrollTop = wrap.scrollHeight;
  }

  async function loadChatHistory() {
    const d = await api("/api/chat/history");
    const wrap = $("#chatMessages");
    wrap.innerHTML = "";
    const msgs = d.messages || [];
    if (!msgs.length) {
      appendChatMessage({
        role: "assistant",
        content:
          "### 您好，我是「大霄智投」智能体！\n" +
          "我已深度学习 **《李大霄投资战略（第三版）》全文（102章）**，并可 **实时联网** 获取 A股/港股/美股行情、10年期国债收益率、股债差(ERP)、分红记录与财经快讯。\n\n" +
          "您可以直接问我：\n" +
          "- **研判大势**：“今天大盘温度多少？现在适合买还是卖？”\n" +
          "- **蓝筹选股**：“筛选低估值高股息核心蓝筹好股”\n" +
          "- **ETF 指南**：“按散户六步骤，哪些宽基和红利 ETF 值得定投？”\n" +
          "- **诊股买卖点**：“分析 `601398` 工商银行 成本 7.2，给出买入和卖出计划”\n" +
          "- **实时资讯**：“查一下最新关于汇金、社保基金和李大霄的消息”\n\n" +
          "> *牢记三大基石：余钱投资、理性投资、价值投资。做好人，买好股，得好报！*",
        time: "欢迎使用",
        mode: "builtin",
      }, false);
      return;
    }
    msgs.forEach((m) => appendChatMessage(m, false));
    wrap.scrollTop = wrap.scrollHeight;
  }

  async function sendChat(text) {
    const msg = (text ?? $("#chatInput").value).trim();
    if (!msg) return;
    $("#chatInput").value = "";
    appendChatMessage({ role: "user", content: msg, time: new Date().toTimeString().slice(0, 8) });

    const btn = $("#chatSendBtn");
    btn.disabled = true;
    btn.textContent = "思考中…";

    const pending = document.createElement("div");
    pending.className = "msg assistant";
    pending.innerHTML = `<div class="msg-avatar">霄</div><div class="msg-bubble">正在实时联网查行情、算股债差并检索李大霄原著…</div>`;
    $("#chatMessages").appendChild(pending);
    $("#chatMessages").scrollTop = $("#chatMessages").scrollHeight;

    try {
      const res = await api("/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: msg }),
      });
      pending.remove();
      if (res.ok && res.message) {
        appendChatMessage(res.message);
      } else {
        appendChatMessage({ role: "assistant", content: `⚠️ 请求出错：${res.error || "请稍后重试"}`, time: "" });
      }
    } catch (e) {
      pending.remove();
      appendChatMessage({ role: "assistant", content: `⚠️ 网络请求失败：${e}`, time: "" });
    } finally {
      btn.disabled = false;
      btn.textContent = "发送";
    }
  }

  // ── 视图 2：大势风向标 ─────────────────────────────────────────────────────
  function renderTempGauge(temp) {
    const t = Math.max(0, Math.min(100, Number(temp) || 0));
    const angle = (-180 + (t / 100) * 180) * (Math.PI / 180);
    const cx = 150, cy = 140, r = 108;
    const px = cx + r * Math.cos(angle);
    const py = cy + r * Math.sin(angle);
    const color = t < 45 ? "#26a69a" : (t < 62 ? "#f0b429" : "#ef5350");

    return `<svg viewBox="0 0 300 170" width="280" height="160">
      <defs>
        <linearGradient id="gArc" x1="0%" y1="0%" x2="100%" y2="0%">
          <stop offset="0%" stop-color="#26a69a"/>
          <stop offset="50%" stop-color="#f0b429"/>
          <stop offset="100%" stop-color="#ef5350"/>
        </linearGradient>
      </defs>
      <path d="M 42 140 A 108 108 0 0 1 258 140" fill="none" stroke="rgba(147,163,192,0.22)" stroke-width="18" stroke-linecap="round"/>
      <path d="M 42 140 A 108 108 0 0 1 258 140" fill="none" stroke="url(#gArc)" stroke-width="18" stroke-linecap="round"/>
      <line x1="${cx}" y1="${cy}" x2="${px.toFixed(1)}" y2="${py.toFixed(1)}" stroke="${color}" stroke-width="4" stroke-linecap="round"/>
      <circle cx="${cx}" cy="${cy}" r="8" fill="${color}"/>
      <text x="${cx}" y="110" text-anchor="middle" fill="var(--text)" font-size="34" font-weight="800">${t.toFixed(1)}°</text>
      <text x="38" y="160" text-anchor="middle" fill="var(--down)" font-size="11">0° 冰点</text>
      <text x="150" y="20" text-anchor="middle" fill="var(--accent)" font-size="11">50° 均衡</text>
      <text x="262" y="160" text-anchor="middle" fill="var(--up)" font-size="11">100° 狂热</text>
    </svg>`;
  }

  function renderHistoryAxis(ssec) {
    const minP = 900, maxP = 6300;
    const pct = (p) => Math.max(2, Math.min(98, ((p - minP) / (maxP - minP)) * 100));
    const marks = [
      { p: 998, l: "998底" },
      { p: 1664, l: "1664底" },
      { p: 2440, l: "2440底" },
      { p: 2689, l: "2689底" },
      { p: 3000, l: "3000线" },
      { p: 3731, l: "3731顶" },
      { p: 5178, l: "5178顶" },
      { p: 6124, l: "6124顶" },
    ];
    return `
      <div class="axis-line"></div>
      <div class="axis-now" style="left:${pct(ssec)}%">当前 ${ssec}</div>
      ${marks.map((m) => `<div class="axis-mark" style="left:${pct(m.p)}%"><div class="axis-dot"></div><div class="axis-label">${m.l}</div></div>`).join("")}
    `;
  }

  function renderMarketView(d) {
    const m = d.metrics || {};
    $("#marketUpdatedAt").textContent = `更新：${d.updated_at || "--"}`;
    $("#tempGauge").innerHTML = renderTempGauge(d.temperature);
    const rb = $("#regimeBanner");
    rb.className = `regime-banner ${d.regime_color}`;
    rb.innerHTML = `${esc(d.regime_label)} ｜ 建议余钱仓位：${esc(d.position_range)}<div style="font-weight:400;font-size:12px;margin-top:3px;">${esc(d.action_stance)}</div>`;
    $("#regimeQuote").textContent = d.book_quote || "";

    $("#coreMetricsGrid").innerHTML = `
      <div class="metric-box">
        <div class="metric-label">上证指数</div>
        <div class="metric-value ${clsByNum(m.ssec_change_pct)}">${m.ssec_price}</div>
        <div class="metric-sub ${clsByNum(m.ssec_change_pct)}">${fmtSigned(m.ssec_change_pct)}% ｜ PE ${m.ssec_pe ?? "--"}</div>
      </div>
      <div class="metric-box">
        <div class="metric-label">沪深300 PE</div>
        <div class="metric-value">${m.hs300_pe ?? "--"}</div>
        <div class="metric-sub">盈利收益率 ${m.earnings_yield ?? "--"}%</div>
      </div>
      <div class="metric-box">
        <div class="metric-label">10Y 国债收益率</div>
        <div class="metric-value">${m.bond_10y ?? "--"}%</div>
        <div class="metric-sub">${esc(m.bond_date || "")}${m.bond_live ? " (实时)" : " (参考)"}</div>
      </div>
      <div class="metric-box">
        <div class="metric-label">股债差 (ERP)</div>
        <div class="metric-value gold">${m.erp ?? "--"}%</div>
        <div class="metric-sub">回购再贷款锚 ${m.repo_loan_rate}%</div>
      </div>
      <div class="metric-box">
        <div class="metric-label">上证年线 MA250</div>
        <div class="metric-value">${m.ssec_ma250 ?? "--"}</div>
        <div class="metric-sub">${m.ssec_above_ma250 ? "站上年线" : "年线下方"} (${fmtSigned(m.ssec_bias_ma250)}%)</div>
      </div>
      <div class="metric-box">
        <div class="metric-label">上证52周分位</div>
        <div class="metric-value">${m.ssec_pos_52w ?? "--"}%</div>
        <div class="metric-sub">红利PE ${m.dividend_pe ?? "--"}</div>
      </div>
    `;
    $("#historyAxis").innerHTML = renderHistoryAxis(m.ssec_price || 3000);

    $("#windvaneGrid").innerHTML = (d.windvanes || []).map((w) => `
      <div class="wv-card ${esc(w.level)}">
        <div class="wv-name">${esc(w.name)}</div>
        <div class="wv-status">${esc(w.status)}</div>
        <div class="wv-detail">${esc(w.detail)}</div>
      </div>`).join("");

    // 跨市场与汇率
    const rows = [
      ...(d.indices?.a_share || []),
      ...(d.indices?.hk_share || []),
      ...(d.indices?.us_share || []),
    ];
    const fxRows = Object.values(d.fx_rates || {});
    $("#crossMarketTable").innerHTML = `
      <table class="data-table">
        <thead><tr><th>市场 / 指数</th><th class="num">点位</th><th class="num">涨跌%</th><th class="num">PE</th></tr></thead>
        <tbody>
          ${rows.map((r) => `<tr>
            <td>${esc(r.name)} <span class="cell-sub">${esc(r.code)}</span></td>
            <td class="num ${clsByNum(r.change_pct)}">${r.price}</td>
            <td class="num ${clsByNum(r.change_pct)}">${fmtSigned(r.change_pct)}%</td>
            <td class="num">${r.pe_ttm ?? "--"}</td>
          </tr>`).join("")}
          ${fxRows.map((f) => `<tr>
            <td>${esc(f.label)}</td>
            <td class="num gold">${f.rate}</td>
            <td class="num">--</td>
            <td class="num">${esc(f.date)}</td>
          </tr>`).join("")}
        </tbody>
      </table>`;

    renderNewsList(d.news || []);
  }

  function renderNewsList(items) {
    const el = $("#marketNewsList");
    if (!items.length) {
      el.innerHTML = `<div class="table-empty">未检索到相关快讯</div>`;
      return;
    }
    el.innerHTML = items.map((n) => `
      <div class="news-item">
        <a href="${esc(n.url || "#")}" target="_blank" rel="noopener">${esc(n.title)}</a>
        <div class="news-meta">${esc(n.time || "")} · ${esc(n.source || "")}</div>
      </div>`).join("");
  }

  // ── 视图 3：好股优选 ───────────────────────────────────────────────────────
  async function loadStocks() {
    const sector = $("#stockSectorFilter").value || "";
    const minDiv = $("#stockMinDivFilter").value || "0";
    const under = $("#stockUndervaluedOnly").checked ? "1" : "0";
    $("#stocksTableBody").innerHTML = `<tr><td colspan="12" class="table-empty">正在联网计算评分…</td></tr>`;

    const d = await api(`/api/screen/stocks?sector=${encodeURIComponent(sector)}&min_div=${encodeURIComponent(minDiv)}&only_undervalued=${under}`);
    state.stocksLoaded = true;
    $("#stocksBenchmark").textContent = `10Y国债 ${d.bond_10y}% ｜ 回购锚 ${d.repo_rate}%`;

    const sel = $("#stockSectorFilter");
    if (sel.options.length === 0 && Array.isArray(d.sectors)) {
      sel.innerHTML = d.sectors.map((s) => `<option value="${esc(s)}">${esc(s)}</option>`).join("");
    }

    const items = d.items || [];
    if (!items.length) {
      $("#stocksTableBody").innerHTML = `<tr><td colspan="12" class="table-empty">无符合筛选条件的蓝筹股</td></tr>`;
      return;
    }
    $("#stocksTableBody").innerHTML = items.map((x, idx) => {
      const c = clsByNum(x.change_pct);
      const pillCls = x.light === "green" ? "pill-green" : (x.light === "red" ? "pill-red" : "pill-yellow");
      return `<tr>
        <td>${idx + 1}</td>
        <td><strong>${esc(x.name)}</strong><span class="cell-sub">${esc(x.code)} · ${esc(x.pool_tag)}${x.is_broken_net ? " · 破净" : ""}</span></td>
        <td>${esc(x.sector)}</td>
        <td class="num ${c}">${x.price}</td>
        <td class="num ${c}">${fmtSigned(x.change_pct)}%</td>
        <td class="num">${x.pe_ttm ?? "--"}</td>
        <td class="num ${x.is_broken_net ? "gold" : ""}">${x.pb ?? "--"}</td>
        <td class="num ${Number(x.dividend_yield) >= 3.5 ? "gold" : ""}">${x.dividend_yield != null ? x.dividend_yield + "%" : "--"}</td>
        <td class="num">${x.total_cap_yi ?? "--"}</td>
        <td class="num"><strong>${x.score}</strong></td>
        <td><span class="pill ${pillCls}">${esc(x.verdict)}</span></td>
        <td>
          <button class="btn-act-xs" onclick="window.__goAnalyze('${esc(x.code)}')">诊股</button>
          <button class="btn-act-xs" onclick="window.__quickAddHold('${esc(x.code)}','${x.price}')">+持仓</button>
        </td>
      </tr>`;
    }).join("");
  }

  // ── 视图 4：ETF 指南 ───────────────────────────────────────────────────────
  function renderSixStepsStrip(activeStep = 4) {
    const steps = [
      { n: 1, name: "货币型基金", r: "极低风险" },
      { n: 2, name: "债券型基金", r: "低风险" },
      { n: 3, name: "混合型基金", r: "中低风险" },
      { n: 4, name: "指数型 ETF", r: "中风险 ★推荐" },
      { n: 5, name: "股票型基金", r: "中高风险" },
      { n: 6, name: "蓝筹龙头股", r: "毕业后进阶" },
    ];
    $("#sixStepsStrip").innerHTML = steps.map((s) => `
      <div class="step-box ${s.n === activeStep ? "active-step" : ""}">
        <div class="step-num">第 ${s.n} 步</div>
        <div class="step-name">${s.name}</div>
        <div class="step-risk">${s.r}</div>
      </div>`).join("");
  }

  async function loadEtfs() {
    renderSixStepsStrip(state.currentStep || 4);
    const grp = $("#etfGroupFilter").value || "";
    $("#etfsTableBody").innerHTML = `<tr><td colspan="10" class="table-empty">正在实时拉取 ETF K线与量比…</td></tr>`;

    const d = await api(`/api/screen/etfs?group=${encodeURIComponent(grp)}`);
    state.etfsLoaded = true;
    const sel = $("#etfGroupFilter");
    if (sel.options.length === 0 && Array.isArray(d.groups)) {
      sel.innerHTML = d.groups.map((g) => `<option value="${esc(g)}">${esc(g)}</option>`).join("");
    }
    const items = d.items || [];
    $("#etfsTableBody").innerHTML = items.map((x) => {
      const c = clsByNum(x.change_pct);
      const pillCls = x.light === "green" ? "pill-green" : (x.light === "red" ? "pill-red" : "pill-yellow");
      return `<tr>
        <td><strong>${esc(x.name)}</strong><span class="cell-sub">${esc(x.code)} · ${esc(x.role)}</span></td>
        <td>${esc(x.group)}</td>
        <td class="num ${c}">${x.price}</td>
        <td class="num ${c}">${fmtSigned(x.change_pct)}%</td>
        <td class="num">${x.index_pe ?? "--"}</td>
        <td class="num">${x.pos_52w != null ? x.pos_52w + "%" : "--"}</td>
        <td class="num ${Number(x.vol_ratio) >= 1.5 ? "gold" : ""}">${x.vol_ratio ?? "--"}</td>
        <td style="white-space:normal;max-width:210px;font-size:12px;color:var(--text-muted);">${esc(x.tip)}</td>
        <td><span class="pill ${pillCls}">${esc(x.rating)}</span></td>
        <td>
          <button class="btn-act-xs" onclick="window.__goAnalyze('${esc(x.code)}')">诊股</button>
          <button class="btn-act-xs" onclick="window.__quickAddHold('${esc(x.code)}','${x.price}')">+持仓</button>
        </td>
      </tr>`;
    }).join("");
  }

  // ── 视图 5：个股/ETF 诊股与 K线 SVG ────────────────────────────────────────
  function renderKlineSvg(bars) {
    if (!Array.isArray(bars) || bars.length < 5) {
      return `<div class="empty-state">暂无足够日 K 线数据</div>`;
    }
    const slice = bars.slice(-120);
    const W = 820, H = 260, padL = 52, padR = 16, padT = 16, padB = 26;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;

    let minP = Infinity, maxP = -Infinity;
    slice.forEach((b) => {
      minP = Math.min(minP, b.low);
      maxP = Math.max(maxP, b.high);
      ["ma20", "ma60", "ma250"].forEach((k) => {
        if (b[k] != null) { minP = Math.min(minP, b[k]); maxP = Math.max(maxP, b[k]); }
      });
    });
    if (maxP <= minP) { maxP += 1; minP -= 1; }
    const padRange = (maxP - minP) * 0.06;
    minP -= padRange; maxP += padRange;

    const xOf = (i) => padL + (i / Math.max(1, slice.length - 1)) * plotW;
    const yOf = (p) => padT + ((maxP - p) / (maxP - minP)) * plotH;
    const cw = Math.max(2, plotW / slice.length * 0.65);

    const grid = [0, 0.25, 0.5, 0.75, 1].map((t) => {
      const val = maxP - t * (maxP - minP);
      const y = padT + t * plotH;
      return `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="rgba(147,163,192,0.16)" stroke-dasharray="3,3"/>
        <text x="${padL - 6}" y="${y + 4}" text-anchor="end" fill="var(--text-muted)" font-size="10">${val.toFixed(val < 10 ? 3 : 2)}</text>`;
    }).join("");

    const candles = slice.map((b, i) => {
      const x = xOf(i);
      const isUp = b.close >= b.open;
      const col = isUp ? "var(--up)" : "var(--down)";
      const yO = yOf(b.open), yC = yOf(b.close), yH = yOf(b.high), yL = yOf(b.low);
      const rectY = Math.min(yO, yC);
      const rectH = Math.max(1.2, Math.abs(yC - yO));
      return `<line x1="${x}" y1="${yH}" x2="${x}" y2="${yL}" stroke="${col}" stroke-width="1"/>
        <rect x="${x - cw / 2}" y="${rectY}" width="${cw}" height="${rectH}" fill="${col}"/>`;
    }).join("");

    const makeLine = (key, color) => {
      let d = "";
      slice.forEach((b, i) => {
        if (b[key] == null) return;
        d += (d ? " L " : "M ") + `${xOf(i).toFixed(1)} ${yOf(b[key]).toFixed(1)}`;
      });
      return d ? `<path d="${d}" fill="none" stroke="${color}" stroke-width="1.5"/>` : "";
    };

    const labels = [0, Math.floor(slice.length / 2), slice.length - 1].map((idx) =>
      `<text x="${xOf(idx)}" y="${H - 6}" text-anchor="middle" fill="var(--text-muted)" font-size="10">${esc(slice[idx].date)}</text>`
    ).join("");

    return `<svg viewBox="0 0 ${W} ${H}" width="100%" style="max-height:270px;">
      ${grid}${candles}
      ${makeLine("ma20", "#4f9cf9")}
      ${makeLine("ma60", "#f0b429")}
      ${makeLine("ma250", "#c084fc")}
      ${labels}
    </svg>`;
  }

  async function runAnalyze(symOverride) {
    const q = (symOverride ?? $("#analyzeQuery").value).trim();
    if (!q) return toast("请输入股票或 ETF 代码/名称");
    if (symOverride) $("#analyzeQuery").value = symOverride;
    const cost = $("#analyzeCost").value.trim();
    const shares = $("#analyzeShares").value.trim();
    $("#searchSuggestList").classList.add("hidden");
    $("#analyzeResultWrap").innerHTML = `<div class="card empty-state">正在实时联网获取行情、K线、分红与新闻…</div>`;

    const params = new URLSearchParams({ q });
    if (cost) params.set("cost", cost);
    if (shares) params.set("shares", shares);

    const d = await api(`/api/analyze?${params.toString()}`);
    if (!d.ok) {
      $("#analyzeResultWrap").innerHTML = `<div class="card empty-state">⚠️ ${esc(d.error || "诊断失败")}</div>`;
      return;
    }
    const qt = d.quote, kl = d.kline, sc = d.scoring, act = d.action;
    const c = clsByNum(qt.change_pct);
    const pillCls = sc.light === "green" ? "pill-green" : (sc.light === "red" ? "pill-red" : "pill-yellow");
    const upPos = d.user_position || {};

    $("#analyzeResultWrap").innerHTML = `
      <div class="card">
        <div class="card-title-row">
          <div>
            <span style="font-size:20px;font-weight:800;">${esc(qt.name)}</span>
            <span style="color:var(--text-muted);margin-left:6px;">${esc(qt.symbol.toUpperCase())}</span>
            <span class="pill ${pillCls}" style="margin-left:8px;">${esc(sc.verdict)} · ${sc.total_score}分</span>
          </div>
          <div style="text-align:right;">
            <span style="font-size:24px;font-weight:800;" class="${c}">${qt.price}</span>
            <span class="${c}" style="font-size:14px;font-weight:600;margin-left:6px;">${fmtSigned(qt.change_pct)}%</span>
          </div>
        </div>
        <div class="metric-grid">
          <div class="metric-box"><div class="metric-label">市盈率 PE(TTM)</div><div class="metric-value">${qt.pe_ttm ?? "--"}</div></div>
          <div class="metric-box"><div class="metric-label">市净率 PB</div><div class="metric-value">${qt.pb ?? "--"}</div></div>
          <div class="metric-box"><div class="metric-label">股息率</div><div class="metric-value gold">${qt.dividend_yield != null ? qt.dividend_yield + "%" : "--"}</div><div class="metric-sub">10Y国债 ${d.bond_10y}%</div></div>
          <div class="metric-box"><div class="metric-label">52周分位</div><div class="metric-value">${kl.pos_52w != null ? kl.pos_52w + "%" : "--"}</div><div class="metric-sub">${kl.low_52w ?? "--"} ~ ${kl.high_52w ?? "--"}</div></div>
          <div class="metric-box"><div class="metric-label">年线 MA250</div><div class="metric-value">${kl.ma250 ?? "--"}</div><div class="metric-sub">${kl.above_ma250 ? "年线上方" : "年线下方"} (${fmtSigned(kl.bias_ma250)}%)</div></div>
          <div class="metric-box"><div class="metric-label">${upPos.pnl_pct != null ? "我的盈亏" : "总市值(亿)"}</div><div class="metric-value ${upPos.pnl_pct != null ? clsByNum(upPos.pnl_pct) : ""}">${upPos.pnl_pct != null ? fmtSigned(upPos.pnl_pct) + "%" : (qt.total_cap_yi ?? "--")}</div><div class="metric-sub">${upPos.pnl_amount != null ? "¥" + upPos.pnl_amount : "量比 " + (kl.vol_ratio_1_20 ?? "--")}</div></div>
        </div>

        <div class="regime-banner ${sc.light === "green" ? "success" : (sc.light === "red" ? "danger" : "warning")}" style="margin-top:14px;text-align:left;">
          <strong>核心操作建议：${esc(act.label)}</strong><br/>
          <span style="font-weight:400;font-size:12.5px;">${esc(act.summary)}</span>
        </div>
        ${d.step_warning ? `<div class="warn-banner">📌 ${esc(d.step_warning)}</div>` : ""}
        ${sc.red_flags.length ? `<div class="warn-banner">⚠️ <strong>黑五类排雷提示：</strong>${esc(sc.red_flags.join("；"))}</div>` : ""}
      </div>

      <div class="two-col-grid">
        <div class="card">
          <div class="card-title">前复权日 K 线与均线图（近120日）</div>
          <div class="kline-legend">
            <span style="color:#4f9cf9;">● MA20: ${kl.ma20 ?? "--"}</span>
            <span style="color:#f0b429;">● MA60: ${kl.ma60 ?? "--"}</span>
            <span style="color:#c084fc;">● MA250(年线): ${kl.ma250 ?? "--"}</span>
          </div>
          <div class="kline-wrap">${renderKlineSvg(kl.bars)}</div>
        </div>
        <div class="card">
          <div class="card-title">李大霄六维评分拆解</div>
          ${sc.dimensions.map((dm) => `
            <div class="dim-row">
              <span class="dim-name">${esc(dm.name)}</span>
              <div class="dim-track"><div class="dim-fill" style="width:${Math.min(100, (dm.score / dm.max) * 100)}%"></div></div>
              <span class="dim-val">${dm.score}/${dm.max}</span>
            </div>`).join("")}
          ${d.dividends && d.dividends.length ? `
            <div class="sub-box">
              <div class="sub-box-title">近几次分红记录</div>
              ${d.dividends.slice(0, 4).map((dv) => `<div style="font-size:12px;color:var(--text-muted);margin:3px 0;">${esc(dv.report_date)}：${esc(dv.plan)}</div>`).join("")}
            </div>` : ""}
          <div class="btn-row" style="margin-top:12px;">
            <button class="btn-primary btn-sm" onclick="window.__quickAddHold('${esc(qt.code)}','${qt.price}')">加入持仓体检</button>
            <button class="btn-secondary btn-sm" onclick="window.__askAgentAbout('${esc(qt.code)} ${esc(qt.name)}')">在智囊对话中追问</button>
          </div>
        </div>
      </div>

      <div class="two-col-grid">
        <div class="card">
          <div class="card-title down">📥 金字塔 3 档买入计划（越跌越买 · 仅限余钱）</div>
          <div class="plan-box">
            ${d.buy_plan.map((b) => `<div class="plan-tier">
              <div><strong>${esc(b.tier)}</strong><div class="cell-sub">${esc(b.condition)}</div></div>
              <div style="text-align:right;"><div class="plan-price down">${b.price}</div><div class="cell-sub">${esc(b.weight)}</div></div>
            </div>`).join("")}
          </div>
        </div>
        <div class="card">
          <div class="card-title up">📤 摘熟苹果 3 档卖出 / 止盈计划</div>
          <div class="plan-box">
            ${d.sell_plan.map((s) => `<div class="plan-tier">
              <div><strong>${esc(s.tier)}</strong><div class="cell-sub">${esc(s.condition)}</div></div>
              <div style="text-align:right;"><div class="plan-price up">${s.price}</div><div class="cell-sub">${esc(s.weight)}</div></div>
            </div>`).join("")}
          </div>
        </div>
      </div>

      <div class="two-col-grid">
        <div class="card">
          <div class="card-title">🛡️ 认错与风控红线</div>
          <ul style="margin-left:18px;font-size:13px;color:var(--text-muted);display:flex;flex-direction:column;gap:6px;">
            ${d.stop_rules.map((r) => `<li>${esc(r)}</li>`).join("")}
          </ul>
          ${d.book_refs.length ? `<div class="sub-box"><div class="sub-box-title">原著依据</div>${d.book_refs.map((r) => `<div class="book-ref-card"><strong>《${esc(r.chapter)}》</strong>：${esc(r.text)}</div>`).join("")}</div>` : ""}
        </div>
        <div class="card">
          <div class="card-title">📰 标的实时资讯</div>
          <div class="news-list">
            ${d.news && d.news.length ? d.news.map((n) => `<div class="news-item"><a href="${esc(n.url || "#")}" target="_blank" rel="noopener">${esc(n.title)}</a><div class="news-meta">${esc(n.time)} · ${esc(n.source)}</div></div>`).join("") : `<div class="table-empty">暂无近期相关资讯</div>`}
          </div>
        </div>
      </div>
    `;
  }

  // 搜索联想
  function initAutocomplete() {
    const input = $("#analyzeQuery");
    const box = $("#searchSuggestList");
    input.addEventListener("input", () => {
      clearTimeout(state.acTimer);
      const q = input.value.trim();
      if (q.length < 2) { box.classList.add("hidden"); return; }
      state.acTimer = setTimeout(async () => {
        const d = await api(`/api/search?q=${encodeURIComponent(q)}`);
        const items = d.items || [];
        if (!items.length) { box.classList.add("hidden"); return; }
        box.innerHTML = items.map((it) =>
          `<div class="ac-item" data-code="${esc(it.code)}"><span><strong>${esc(it.name)}</strong> <span style="color:var(--text-muted);">${esc(it.code)}</span></span><span class="cell-sub">${esc(it.type)}</span></div>`
        ).join("");
        box.classList.remove("hidden");
        $$(".ac-item", box).forEach((el) => {
          el.addEventListener("click", () => {
            input.value = el.dataset.code;
            box.classList.add("hidden");
            runAnalyze(el.dataset.code);
          });
        });
      }, 280);
    });
    document.addEventListener("click", (e) => {
      if (!e.target.closest(".autocomplete-wrap")) box.classList.add("hidden");
    });
  }

  // ── 视图 6：持仓体检 ───────────────────────────────────────────────────────
  async function loadPortfolio() {
    const d = await api("/api/portfolio");
    state.portfolioLoaded = true;
    renderPortfolio(d);
  }

  function renderPortfolio(d) {
    const pr = d.profile || {};
    const sm = d.summary || {};
    state.currentStep = pr.current_step || 4;
    $("#profBudget").value = pr.spare_cash_budget ?? 100000;
    $("#profStep").value = String(pr.current_step ?? 4);
    $("#profNoLev").checked = Boolean(pr.no_leverage_confirmed);
    $("#profFamily").checked = Boolean(pr.family_agreed);

    $("#portfolioSummaryGrid").innerHTML = `
      <div class="metric-box"><div class="metric-label">总余钱预算</div><div class="metric-value">¥${Number(pr.spare_cash_budget || 0).toLocaleString()}</div></div>
      <div class="metric-box"><div class="metric-label">当前持仓市值</div><div class="metric-value">¥${Number(sm.total_market_value || 0).toLocaleString()}</div></div>
      <div class="metric-box"><div class="metric-label">余钱仓位占比</div><div class="metric-value gold">${sm.position_ratio ?? 0}%</div><div class="metric-sub">后备现金 ¥${Number(sm.cash_reserve || 0).toLocaleString()}</div></div>
      <div class="metric-box"><div class="metric-label">累计浮盈亏</div><div class="metric-value ${clsByNum(sm.total_pnl)}">¥${fmtSigned(sm.total_pnl, 2)}</div><div class="metric-sub ${clsByNum(sm.total_pnl_pct)}">${fmtSigned(sm.total_pnl_pct, 2)}%</div></div>
    `;

    $("#portfolioWarnings").innerHTML = (sm.warnings || []).map((w) => `<div class="warn-banner">⚠️ ${esc(w)}</div>`).join("");

    const rows = d.holdings || [];
    if (!rows.length) {
      $("#portfolioTableBody").innerHTML = `<tr><td colspan="10" class="table-empty">尚未录入持仓，可在上方表单添加，或在「好股优选/ETF指南」点击 +持仓。</td></tr>`;
      return;
    }
    $("#portfolioTableBody").innerHTML = rows.map((h) => {
      const pillCls = h.light === "green" ? "pill-green" : (h.light === "red" ? "pill-red" : "pill-yellow");
      return `<tr>
        <td><strong>${esc(h.name)}</strong><span class="cell-sub">${esc(h.code)} · ${h.is_etf ? "ETF" : "个股"}</span></td>
        <td class="num ${clsByNum(h.change_pct)}">${h.price}</td>
        <td class="num">${h.cost}</td>
        <td class="num">${h.shares}</td>
        <td class="num">${Number(h.market_value).toLocaleString()}</td>
        <td class="num ${clsByNum(h.pnl)}">${fmtSigned(h.pnl, 0)}<span class="cell-sub ${clsByNum(h.pnl_pct)}">${fmtSigned(h.pnl_pct)}%</span></td>
        <td class="num">${h.weight_pct}%</td>
        <td class="num"><strong>${h.score}</strong></td>
        <td><span class="pill ${pillCls}">${esc(h.advice)}</span></td>
        <td>
          <button class="btn-act-xs" onclick="window.__goAnalyze('${esc(h.code)}','${h.cost}','${h.shares}')">诊股</button>
          <button class="btn-danger-xs" onclick="window.__delHold('${esc(h.code)}')">删除</button>
        </td>
      </tr>`;
    }).join("");
  }

  // ── 视图 7：知识库与模型设置 ───────────────────────────────────────────────
  async function loadKnowledgeStats() {
    const d = await api("/api/knowledge/stats");
    state.knowledgeLoaded = true;
    $("#kbStatsGrid").innerHTML = `
      <div class="metric-box"><div class="metric-label">总知识段落</div><div class="metric-value gold">${d.total_chunks}</div></div>
      <div class="metric-box"><div class="metric-label">原著第三版</div><div class="metric-value">${d.book_chunks}</div><div class="metric-sub">${d.chapter_count} 章</div></div>
      <div class="metric-box"><div class="metric-label">联网新学习</div><div class="metric-value">${d.web_chunks}</div></div>
      <div class="metric-box"><div class="metric-label">用户导入资料</div><div class="metric-value">${d.custom_chunks}</div></div>
    `;
    const fw = d.framework || {};
    $("#frameworkContainer").innerHTML = `
      <div style="font-size:13px;color:var(--accent);margin-bottom:8px;"><strong>${esc(fw.motto || "")}</strong> <span style="color:var(--text-muted);">（${esc(fw.book_info || "")}）</span></div>
      <div class="fw-grid">
        <div class="fw-card"><h4>三大投资原则</h4><ul>${(fw.three_principles || []).map((x) => `<li><strong>${esc(x.name)}</strong>：${esc(x.desc)}</li>`).join("")}</ul></div>
        <div class="fw-card"><h4>散户投资六步骤</h4><ul>${(fw.six_steps || []).map((x) => `<li>第${x.step}步 <strong>${esc(x.name)}</strong>（${esc(x.risk)}）：${esc(x.desc)}</li>`).join("")}</ul></div>
        <div class="fw-card"><h4>股市四大风向标</h4><ul>${(fw.four_windvanes || []).map((x) => `<li><strong>${esc(x.name)}</strong>：${esc(x.signal)}</li>`).join("")}</ul></div>
        <div class="fw-card"><h4>黑五类排雷 & 卖出纪律</h4><ul>${(fw.black_five || []).map((x) => `<li>避雷：${esc(x)}</li>`).join("")}${(fw.sell_metaphors || []).map((x) => `<li><strong>${esc(x.name)}</strong>：${esc(x.desc)}</li>`).join("")}</ul></div>
      </div>
    `;
    $("#kbMiniStat").textContent = `知识库已收录 ${d.total_chunks} 条核心段落`;
  }

  async function loadSettings() {
    const d = await api("/api/settings");
    state.presets = d.presets || {};
    const s = d.settings || {};
    const sel = $("#setProvider");
    sel.innerHTML = Object.entries(state.presets).map(([k, v]) => `<option value="${esc(k)}">${esc(v.label)}</option>`).join("");
    sel.value = s.llm_provider || "deepseek";
    $("#setLlmEnabled").checked = Boolean(s.llm_enabled);
    $("#setBaseUrl").value = s.llm_base_url || "";
    $("#setModel").value = s.llm_model || "";
    $("#setApiKey").value = "";
    $("#setApiKey").placeholder = s.has_api_key ? `已保存密钥 ${s.llm_api_key_masked}（留空保持不变）` : "输入 API Key";
  }

  // ── 全局快捷方法（表格按钮调用） ────────────────────────────────────────────
  window.__goAnalyze = (code, cost = "", shares = "") => {
    $("#analyzeQuery").value = code;
    $("#analyzeCost").value = cost || "";
    $("#analyzeShares").value = shares || "";
    switchView("analyze");
    runAnalyze(code);
  };
  window.__quickAddHold = async (code, price) => {
    const res = await api("/api/portfolio/holding", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code, cost: Number(price) || 0, shares: 100, note: "快捷加入" }),
    });
    if (res.ok) {
      renderPortfolio(res.portfolio);
      toast(`已将 ${code} 加入持仓体检（默认100股，可去持仓页修改）`);
    } else {
      toast(res.error || "添加失败");
    }
  };
  window.__delHold = async (code) => {
    const res = await api(`/api/portfolio/holding/${encodeURIComponent(code)}`, { method: "DELETE" });
    if (res.ok) {
      renderPortfolio(res.portfolio);
      toast(`已移除 ${code}`);
    }
  };
  window.__askAgentAbout = (label) => {
    switchView("chat");
    sendChat(`请结合最新实时行情和李大霄理念，帮我深度分析 ${label} 的买入与卖出策略。`);
  };

  // ── 事件绑定与初始化 ────────────────────────────────────────────────────────
  function bindEvents() {
    $$(".nav-item").forEach((b) => b.addEventListener("click", () => switchView(b.dataset.view)));

    $("#themeToggleBtn").addEventListener("click", () => {
      const cur = document.documentElement.getAttribute("data-theme") || "dark";
      const next = cur === "dark" ? "light" : "dark";
      document.documentElement.setAttribute("data-theme", next);
      localStorage.setItem("daxiao_theme", next);
      $("#themeToggleBtn").textContent = next === "dark" ? "切换浅色主题" : "切换深色主题";
    });

    $("#refreshAllBtn").addEventListener("click", () => {
      loadOverview(true);
      if (state.stocksLoaded) loadStocks();
      if (state.portfolioLoaded) loadPortfolio();
    });

    // 对话
    $("#chatForm").addEventListener("submit", (e) => { e.preventDefault(); sendChat(); });
    $("#chatInput").addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); sendChat(); }
    });
    $$(".chip").forEach((c) => c.addEventListener("click", () => sendChat(c.dataset.prompt)));
    $("#clearChatBtn").addEventListener("click", async () => {
      await api("/api/chat/history", { method: "DELETE" });
      loadChatHistory();
      toast("对话记录已清空");
    });

    // 新闻搜索
    $("#newsSearchBtn").addEventListener("click", async () => {
      const q = $("#newsSearchInput").value.trim();
      const d = await api(`/api/news?q=${encodeURIComponent(q)}&limit=15`);
      renderNewsList(d.items || []);
    });

    // 选股与ETF筛选
    $("#stockFilterBtn").addEventListener("click", loadStocks);
    $("#etfRefreshBtn").addEventListener("click", loadEtfs);

    // 诊股
    $("#analyzeBtn").addEventListener("click", () => runAnalyze());
    $("#analyzeQuery").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); runAnalyze(); } });
    $$(".link-chip").forEach((b) => b.addEventListener("click", () => runAnalyze(b.dataset.sym)));
    initAutocomplete();

    // 持仓
    $("#profileForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const res = await api("/api/portfolio/profile", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          spare_cash_budget: Number($("#profBudget").value) || 0,
          current_step: Number($("#profStep").value) || 4,
          no_leverage_confirmed: $("#profNoLev").checked,
          family_agreed: $("#profFamily").checked,
        }),
      });
      if (res.ok) { renderPortfolio(res.portfolio); toast("余钱档案已保存"); }
    });
    $("#holdingForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const res = await api("/api/portfolio/holding", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          code: $("#holdCode").value.trim(),
          cost: Number($("#holdCost").value) || 0,
          shares: Number($("#holdShares").value) || 0,
          note: $("#holdNote").value.trim(),
        }),
      });
      if (res.ok) {
        renderPortfolio(res.portfolio);
        $("#holdCode").value = ""; $("#holdCost").value = ""; $("#holdShares").value = ""; $("#holdNote").value = "";
        toast("持仓已保存并完成实时体检");
      } else {
        toast(res.error || "保存失败");
      }
    });

    // 模型设置
    $("#setProvider").addEventListener("change", () => {
      const p = state.presets[$("#setProvider").value];
      if (p) { $("#setBaseUrl").value = p.base_url; $("#setModel").value = p.model; }
    });
    $("#settingsForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const payload = {
        llm_enabled: $("#setLlmEnabled").checked,
        llm_provider: $("#setProvider").value,
        llm_base_url: $("#setBaseUrl").value.trim(),
        llm_model: $("#setModel").value.trim(),
      };
      const k = $("#setApiKey").value.trim();
      if (k) payload.llm_api_key = k;
      const res = await api("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      if (res.ok) {
        $("#settingsMsg").textContent = res.llm_ready ? "✅ 配置已保存，大模型模式已启用！" : "ℹ️ 已保存（当前使用内置零配置引擎）";
        loadHealth();
        loadSettings();
      }
    });
    $("#testLlmBtn").addEventListener("click", async () => {
      $("#settingsMsg").textContent = "正在测试模型连通性…";
      const payload = {
        llm_provider: $("#setProvider").value,
        llm_base_url: $("#setBaseUrl").value.trim(),
        llm_model: $("#setModel").value.trim(),
      };
      const k = $("#setApiKey").value.trim();
      if (k) payload.llm_api_key = k;
      const res = await api("/api/settings/test", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      $("#settingsMsg").textContent = res.ok ? `✅ 连通成功！模型回复：${res.reply}` : `❌ ${res.error}`;
    });

    // 知识库增量学习与检索
    $("#learnWebBtn").addEventListener("click", async () => {
      const kw = $("#learnWebKeyword").value.trim() || "李大霄";
      $("#learnWebMsg").textContent = "正在联网抓取并写入知识库…";
      const res = await api("/api/knowledge/learn-web", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ keyword: kw }),
      });
      $("#learnWebMsg").textContent = res.ok
        ? `✅ 抓取 ${res.fetched} 条，新学入 ${res.added_chunks} 段（知识库共 ${res.total_chunks} 段）`
        : `❌ ${res.error || "抓取失败"}`;
      if (res.ok) loadKnowledgeStats();
    });
    $("#kbUploadBtn").addEventListener("click", async () => {
      const file = $("#kbUploadFile").files?.[0];
      if (!file) return toast("请先选择 .txt / .md / .docx 文件");
      const fd = new FormData();
      fd.append("file", file);
      $("#kbUploadMsg").textContent = "正在解析并重建检索索引…";
      const res = await api("/api/knowledge/import", { method: "POST", body: fd });
      $("#kbUploadMsg").textContent = res.ok
        ? `✅ 成功导入 ${res.filename}，新增 ${res.added_chunks} 段（共 ${res.total_chunks} 段）`
        : `❌ ${res.error}`;
      if (res.ok) loadKnowledgeStats();
    });
    $("#kbSearchBtn").addEventListener("click", async () => {
      const q = $("#kbSearchInput").value.trim();
      if (!q) return;
      const d = await api(`/api/knowledge/search?q=${encodeURIComponent(q)}`);
      const items = d.items || [];
      $("#kbSearchResults").innerHTML = items.length
        ? items.map((r) => `<div class="book-ref-card" style="margin-top:8px;">
            <strong>《${esc(r.chapter)}》</strong> <span class="cell-sub" style="display:inline;">(${esc(r.source)} · 相关度 ${r.score})</span>
            <div style="margin-top:4px;line-height:1.6;">${esc(r.text)}</div>
          </div>`).join("")
        : `<div class="table-empty">未检索到匹配内容</div>`;
    });
  }

  function openDisclaimerModal(forceShow = false) {
    const modal = $("#disclaimerModal");
    const chk = $("#ackDisclaimerChk");
    const btn = $("#confirmDisclaimerBtn");
    if (!modal) return;
    if (forceShow) {
      chk.checked = true;
      btn.disabled = false;
    } else {
      chk.checked = false;
      btn.disabled = true;
    }
    modal.classList.remove("hidden");
  }

  async function checkDisclaimerAck() {
    if (localStorage.getItem("daxiao_disclaimer_ack") === "1") return;
    const d = await api("/api/settings");
    if (d && d.settings && d.settings.disclaimer_ack) {
      localStorage.setItem("daxiao_disclaimer_ack", "1");
      return;
    }
    openDisclaimerModal(false);
  }

  // 启动
  initTheme();
  bindEvents();
  // 免责声明弹窗交互
  $("#openDisclaimerBtn")?.addEventListener("click", () => openDisclaimerModal(true));
  $("#ackDisclaimerChk")?.addEventListener("change", (e) => {
    $("#confirmDisclaimerBtn").disabled = !e.target.checked;
  });
  $("#confirmDisclaimerBtn")?.addEventListener("click", async () => {
    localStorage.setItem("daxiao_disclaimer_ack", "1");
    $("#disclaimerModal").classList.add("hidden");
    await api("/api/settings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ disclaimer_ack: true }),
    });
    toast("已确认免责声明，祝您理性投资");
  });
  loadHealth();
  checkDisclaimerAck();
  loadChatHistory();
  loadOverview(false);
  // 每 60 秒自动静默刷新顶部行情
  setInterval(() => loadOverview(false), 60000);
})();
