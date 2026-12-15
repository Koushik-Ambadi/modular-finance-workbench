const state = {
  portfolios: [], selectedId: null, selectedSymbol: null, detail: null,
  analytics: null, metricFilter: "all", realizedPeriod: "all", loadGeneration: 0,
  view: "single", // "single" or "consolidated"
  theme: localStorage.getItem("portfolio_lens_theme") || "light",
  holdingsSort: { column: "weight", direction: "desc" },
  showExitedHoldings: false,
  consolidatedData: null,
  activePortfolioTab: window.location.hash.match(/tab=([a-z]+)/)?.[1] || localStorage.getItem("portfolio_lens_tab") || "overview",
  lotFilter: "",
  lotPage: 1,
  saleFilter: "",
  salePage: 1,
};

const $ = selector => document.querySelector(selector);
const $$ = selector => document.querySelectorAll(selector);
const resolvedBasePath = window.location.pathname
  .replace(/\/index\.html$/, "")
  .replace(/\/+$/, "");
const basePath = resolvedBasePath === "/" ? "" : resolvedBasePath;

const api = async (path, options = {}) => {
  const cleanPath = path.startsWith("/") ? path : `/${path}`;
  const url = `${basePath}${cleanPath}`;
  const response = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options
  });
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try { detail = (await response.json()).detail || detail; } catch (_) { /* non-JSON response */ }
    throw new Error(detail);
  }
  return response.status === 204 ? null : response.json();
};

const setStatus = (message, kind = "") => {
  const node = $("#statusBanner");
  node.textContent = message;
  node.className = `status-banner ${kind}`;
};

const toast = (message, error = false) => {
  const node = $("#toast");
  node.textContent = message;
  node.className = `toast show ${error ? "error" : ""}`;
  window.setTimeout(() => node.className = "toast", 3600);
};

const number = (value, digits = 2) =>
  value == null ? "—" : new Intl.NumberFormat(undefined, { maximumFractionDigits: digits }).format(value);

const percent = (value, digits = 1) =>
  value == null ? "—" : new Intl.NumberFormat(undefined, { style: "percent", maximumFractionDigits: digits, signDisplay: "exceptZero" }).format(value);

const currency = (value, curr = null) =>
  value == null ? "—" : new Intl.NumberFormat(undefined, {
    style: "currency",
    currency: curr || state.detail?.currency || "INR",
    notation: Math.abs(value) > 1e7 ? "compact" : "standard",
    maximumFractionDigits: 0
  }).format(value);

const metric = (metrics, id) => metrics?.find(item => item.id === id)?.value ?? null;
const tone = value => value > 0 ? "positive" : value < 0 ? "negative" : "";
const pad = value => String(value).padStart(2, "0");
const localDateIso = value => `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(value.getDate())}`;

const formatDate = value => {
  if (!value) return "—";
  const datePart = String(value).slice(0, 10);
  const [year, month, day] = datePart.split("-");
  return year && month && day ? `${day}/${month}/${year}` : String(value);
};

const formatShortDate = value => {
  const full = formatDate(value);
  return full === "—" ? full : `${full.slice(0, 6)}${full.slice(-2)}`;
};

const formatDateTime = value =>
  value ? new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" }).format(new Date(value)) : "—";

const parseDateText = text => {
  const match = String(text).trim().match(/^(\d{1,2})[\/-](\d{1,2})[\/-](\d{2}|\d{4})$/);
  if (!match) throw new Error("Use date format DD/MM/YYYY");
  let year = Number(match[3]);
  if (year < 100) year += year >= 70 ? 1900 : 2000;
  const month = Number(match[2]), day = Number(match[1]);
  const value = new Date(year, month - 1, day);
  if (value.getFullYear() !== year || value.getMonth() !== month - 1 || value.getDate() !== day)
    throw new Error("Enter a valid date");
  return `${year}-${pad(month)}-${pad(day)}`;
};

const dateTextFromIso = value => formatDate(String(value).slice(0, 10));
const localDateTimeToIso = (dateIso, time) => new Date(`${dateIso}T${time}:00`).toISOString();
const escapeHtml = value => {
  const node = document.createElement("div");
  node.textContent = String(value ?? "");
  return node.innerHTML;
};

// Theme Management (Light by default)
function applyTheme(theme) {
  state.theme = theme;
  document.documentElement.dataset.theme = theme;
  localStorage.setItem("portfolio_lens_theme", theme);
  const btn = $("#themeToggleButton");
  if (btn) btn.textContent = theme === "dark" ? "☀️ Light mode" : "🌙 Dark mode";
}

function toggleTheme() {
  applyTheme(state.theme === "dark" ? "light" : "dark");
}

// Plain-English hints glossary for non-technical persons (strictly factual & mathematical)
const METRIC_HINTS = {
  "annualized-return": {
    title: "Annualized Return (CAGR)",
    hint: "Compounded annual growth rate: (Ending Value / Beginning Value)^(1 / Years) - 1.",
    interpretation: "Expressed as an annualized rate. Benchmark reference: Nifty 50 CAGR and fixed deposit rates."
  },
  "annualized-volatility": {
    title: "Annualized Volatility",
    hint: "Sample standard deviation of daily simple returns annualized by multiplying by sqrt(252) (ddof=1).",
    interpretation: "Measures statistical dispersion of daily simple returns around the sample mean."
  },
  "downside-deviation": {
    title: "Downside Deviation",
    hint: "Root mean square of return shortfalls below the daily risk-free rate target (MAR = (1 + R_f)^(1/252) - 1): sqrt(mean(min(0, r_t - MAR_daily)^2)) * sqrt(252).",
    interpretation: "Direct risk denominator for the Sortino ratio; quantifies dispersion of returns below the daily risk-free target."
  },
  "maximum-drawdown": {
    title: "Maximum Drawdown",
    hint: "Largest observed peak-to-trough percentage decline in cumulative portfolio value: min((V_t - Peak_t) / Peak_t).",
    interpretation: "Quantifies historical maximum percentage decline from an antecedent peak."
  },
  "current-drawdown": {
    title: "Current Drawdown",
    hint: "Percentage distance from all-time peak valuation to the latest observation: (V_latest - Peak_all_time) / Peak_all_time.",
    interpretation: "Equals 0.0% when current valuation is at or above historical peak."
  },
  "historical-var": {
    title: "Historical Value at Risk (95% VaR)",
    hint: "5th percentile cutoff of daily returns. On 95% of historical sessions, daily returns were >= this value.",
    interpretation: "Non-parametric quantile; reflects historical 1-in-20 trading session return boundary."
  },
  "historical-cvar": {
    title: "Conditional Value at Risk (95% CVaR)",
    hint: "Empirical arithmetic mean loss magnitude of daily returns at or below the 5th percentile VaR cutoff: -mean(R | R <= -VaR_0.95).",
    interpretation: "Quantifies conditional mean loss magnitude in the lower 5% tail of historical returns."
  },
  "beta": {
    title: "Market Beta (Slope vs Benchmark)",
    hint: "OLS regression slope coefficient against benchmark returns: Cov(R_p, R_m) / Var(R_m).",
    interpretation: "Beta = 1.0 indicates unit sensitivity; beta < 1.0 indicates lower sensitivity; beta > 1.0 indicates amplified sensitivity."
  },
  "benchmark-correlation": {
    title: "Benchmark Pearson Correlation",
    hint: "Pearson correlation coefficient (r) between portfolio and benchmark daily returns, bounded between -1.0 and +1.0.",
    interpretation: "Values between 0.70 and 0.95 are common for equity portfolios benchmarked to broad market indices."
  },
  "regression-r-squared": {
    title: "Coefficient of Determination (R²)",
    hint: "Proportion of total portfolio return variance explained by benchmark returns: Correlation(R_p, R_m)^2.",
    interpretation: "Higher R² reflects higher systematic proportion; lower R² reflects higher idiosyncratic variance."
  },
  "jensen-alpha": {
    title: "Jensen's Alpha",
    hint: "Annualized intercept from the CAPM regression model: (R_p - R_f) - Beta * (R_m - R_f).",
    interpretation: "Measures return differential relative to CAPM expected return given portfolio beta."
  },
  "sharpe-ratio": {
    title: "Sharpe Ratio",
    hint: "Ratio of annualized excess return over risk-free rate to annualized standard deviation: (CAGR - R_f) / Volatility.",
    interpretation: "Quantifies excess return earned per unit of total return dispersion."
  },
  "sortino-ratio": {
    title: "Sortino Ratio",
    hint: "Ratio of annualized excess return over risk-free rate to downside deviation: (CAGR - R_f) / Downside Deviation.",
    interpretation: "Quantifies excess return earned per unit of downside negative return dispersion."
  },
  "calmar-ratio": {
    title: "Calmar Ratio",
    hint: "Annualized return (CAGR) divided by absolute value of historical maximum drawdown: CAGR / abs(Max Drawdown).",
    interpretation: "Quantifies annualized return earned per unit of maximum historical peak-to-trough drawdown."
  },
  "up-capture": {
    title: "Up-Market Capture Ratio",
    hint: "Arithmetic mean portfolio daily return divided by arithmetic mean benchmark daily return during sessions where benchmark return > 0.",
    interpretation: "Ratio > 100% indicates arithmetic mean portfolio return exceeded arithmetic mean benchmark return on positive benchmark sessions."
  },
  "down-capture": {
    title: "Down-Market Capture Ratio",
    hint: "Arithmetic mean portfolio daily return divided by arithmetic mean benchmark daily return during sessions where benchmark return < 0.",
    interpretation: "Ratio < 100% indicates arithmetic mean portfolio decline was smaller in magnitude than arithmetic mean benchmark decline on negative benchmark sessions."
  },
  "active-hit-rate": {
    title: "Active Daily Hit Rate",
    hint: "Proportion of trading sessions where portfolio return exceeded benchmark return: Count(R_p > R_m) / Total Days.",
    interpretation: "Empirical frequency of positive active daily excess returns relative to 50% binomial baseline."
  },
  "tracking-error": {
    title: "Tracking Error",
    hint: "Annualized sample standard deviation of excess daily returns: std(R_p - R_m) * sqrt(252).",
    interpretation: "Quantifies dispersion of active returns; lower values indicate tighter index tracking."
  },
  "stress-alpha-5pct": {
    title: "Tail Stress Alpha (Worst 5% Benchmark Days)",
    hint: "Annualized mean CAPM regression residual (alpha_t = r_t - [rf_d + Beta * (b_t - rf_d)]) * 252 on the 5% worst single-day benchmark returns.",
    interpretation: "Measures annualized CAPM residual differential under extreme benchmark downside sessions."
  }
};

function getHint(id, label) {
  if (METRIC_HINTS[id]) return METRIC_HINTS[id];
  if (id.startsWith("point-return-")) {
    const horizon = id.replace("point-return-", "").toUpperCase();
    return {
      title: `${horizon} Trailing Return`,
      hint: `Exact percentage gain or loss over the last ${horizon} window.`,
      interpretation: "Positive indicates gains, negative indicates losses over this calendar horizon."
    };
  }
  return {
    title: label || id,
    hint: "Quantitative metric derived from transaction history and market prices.",
    interpretation: "Inspect the methodology record for mathematical specifics."
  };
}

function openExplainer(id, label, value = null, unit = "") {
  const info = getHint(id, label);
  $("#explainerCategory").textContent = info.title;
  $("#explainerTitle").textContent = label || info.title;
  $("#explainerHint").textContent = info.hint;
  $("#explainerInterpretation").textContent = info.interpretation;
  $("#explainerMeta").innerHTML = value != null ? `<strong>Current value:</strong> ${unit === "ratio" ? percent(value) : number(value)}` : "";
  $("#metricExplainerDialog").showModal();
}

// Portfolio loading and view management
async function loadPortfolios(preferredId = null) {
  state.portfolios = await api("/api/portfolios");
  const savedId = localStorage.getItem("preferred_portfolio_id");
  const nonDemo = state.portfolios.find(p => p.name !== "India Quality Demo");
  state.selectedId = preferredId && state.portfolios.some(p => p.id === preferredId)
    ? preferredId
    : (state.selectedId && state.portfolios.some(p => p.id === state.selectedId)
      ? state.selectedId
      : (savedId && state.portfolios.some(p => p.id === savedId)
        ? savedId
        : (nonDemo?.id || state.portfolios[0]?.id || null)));
  renderPortfolioList();
  if (state.view === "consolidated") {
    await loadConsolidated();
  } else if (state.selectedId) {
    await loadSelected();
  } else {
    renderEmptyWorkspace();
  }
}

function renderPortfolioList() {
  $("#consolidatedNavButton").classList.toggle("active", state.view === "consolidated");
  $("#portfolioList").innerHTML = state.portfolios.map(portfolio => {
    const isActive = state.view === "single" && portfolio.id === state.selectedId;
    const groupBadge = portfolio.group_name && portfolio.group_name !== "Main" ? ` · ${escapeHtml(portfolio.group_name)}` : "";
    return `<button class="portfolio-item ${isActive ? "active" : ""}" data-portfolio-id="${portfolio.id}">
      <strong>${escapeHtml(portfolio.name)}</strong>
      <small>${escapeHtml(portfolio.currency)}${groupBadge}</small>
    </button>`;
  }).join("");
}

function analysisPath(force) {
  const params = new URLSearchParams({ realized_period: state.realizedPeriod });
  if (state.realizedPeriod === "custom") {
    params.set("realized_start", parseDateText($("#realizedStart").value));
    params.set("realized_end", parseDateText($("#realizedEnd").value));
  }
  return `/api/portfolios/${state.selectedId}/${force ? "refresh" : "analytics"}?${params}`;
}

async function loadSelected(force = false) {
  state.view = "single";
  $("#singlePortfolioView").classList.remove("hidden");
  $("#consolidatedView").classList.add("hidden");
  $("#consolidatedNavButton").classList.remove("active");
  switchPortfolioTab(state.activePortfolioTab);
  renderPortfolioList();

  const portfolioId = state.selectedId;
  const generation = ++state.loadGeneration;
  setStatus(force ? "Refreshing market coverage in the background…" : "Loading portfolio data…");
  $("#refreshButton").disabled = true;

  try {
    const detail = await api(`/api/portfolios/${portfolioId}`);
    if (generation !== state.loadGeneration || portfolioId !== state.selectedId) return;
    state.detail = detail;
    state.analytics = null;
    const estCount = new Set((detail.lots || []).map(l => l.symbol)).size;
    const countBadge = $("#tabHoldingsCount");
    if (countBadge && estCount > 0) countBadge.textContent = `(${estCount})`;
    renderHeader();
    renderLots();
    renderSales();
    renderAnalytics();

    const analytics = await api(analysisPath(force), { method: force ? "POST" : "GET" });
    if (generation !== state.loadGeneration || portfolioId !== state.selectedId) return;
    state.analytics = analytics;

    const activeHoldings = (analytics.holdings || []).filter(item => Number(item.quantity) > 1e-9);
    if (!state.selectedSymbol || !activeHoldings.some(item => item.symbol === state.selectedSymbol)) {
      state.selectedSymbol = activeHoldings[0]?.symbol || null;
    }
    renderAnalytics();

    const hits = analytics.market_data.filter(item => item.cache_status === "hit").length;
    const failed = analytics.market_data.filter(item => item.cache_status === "error").length;
    const qualifier = failed ? ` · ${failed} unavailable symbol${failed === 1 ? "" : "s"}; partial values shown` : "";
    setStatus(`Updated ${formatDateTime(analytics.generated_at)} · ${hits}/${analytics.market_data.length} cache hits${qualifier}`, failed ? "warning" : "success");
  } catch (error) {
    if (generation !== state.loadGeneration) return;
    state.analytics = null;
    renderAnalytics();
    setStatus(error.message, "error");
    toast(error.message, true);
  } finally {
    if (generation === state.loadGeneration) $("#refreshButton").disabled = false;
  }
}

function renderHeader() {
  $("#topbarEyebrow").textContent = state.view === "consolidated" ? "Net worth analytics / consolidated" : "Portfolio analytics / historical";
  $("#portfolioTitle").textContent = state.view === "consolidated" ? "Consolidated Net Worth" : state.detail.name;
  $("#portfolioMeta").textContent = state.view === "consolidated"
    ? `Aggregated across ${state.portfolios.length} portfolios · Inter-portfolio insights`
    : `${state.detail.currency} · ${state.detail.group_name || "Main"} · ${state.detail.lots.length} buys · ${state.detail.sales.length} sales`;
}

function renderEmptyWorkspace() {
  $("#portfolioTitle").textContent = "Create your first portfolio";
  $("#portfolioMeta").textContent = "Each portfolio tracks its own assets and transactions.";
  setStatus("No portfolio selected.");
}

function renderAnalytics() {
  if (!state.analytics) {
    $("#summaryCards").innerHTML = "";
    $("#benchmarkCards").innerHTML = "";
    $("#performanceChart").innerHTML = '<div class="chart-empty">Analytics are calculating or compatible market data are unavailable.</div>';
    $("#benchmarkVerdicts").innerHTML = "";
    $("#metricLedger").innerHTML = "";
    $("#heuristicList").innerHTML = '<div class="empty-state">No heuristic output.</div>';
    $("#holdingsTable").innerHTML = "";
    $("#provenanceList").innerHTML = "";
    $("#stockAnalysisSummary").innerHTML = "";
    $("#stockMetricLedger").innerHTML = "";
    $("#stockSelector").innerHTML = "";
    $("#realizedSummary").innerHTML = "";
    if ($("#chargesSummaryCards")) $("#chargesSummaryCards").innerHTML = "";
    if ($("#chargesTableBody")) $("#chargesTableBody").innerHTML = "";
    if ($("#dividendsTableBody")) $("#dividendsTableBody").innerHTML = "";
    return;
  }
  renderSummary();
  renderBenchmarks();
  renderChart();
  renderMetrics();
  renderHeuristics();
  renderHoldings();
  renderStockAnalysis();
  renderRealized();
  renderLots();
  renderSales();
  renderCharges();
  renderDividends();
  renderIpos();
  renderProvenance();

  const openHoldings = (state.analytics.holdings || []).filter(item => Number(item.quantity) > 1e-9);
  const countBadge = $("#tabHoldingsCount");
  if (countBadge) countBadge.textContent = openHoldings.length ? `(${openHoldings.length})` : "";

  if (state.activePortfolioTab) {
    switchPortfolioTab(state.activePortfolioTab);
  }
}

function switchPortfolioTab(targetTab) {
  state.activePortfolioTab = targetTab || "overview";
  try {
    localStorage.setItem("portfolio_lens_tab", state.activePortfolioTab);
    if (window.location.hash !== `#tab=${state.activePortfolioTab}`) {
      history.replaceState(null, "", `#tab=${state.activePortfolioTab}`);
    }
  } catch (_) {}
  $$(".view-tab-btn").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.tabTarget === state.activePortfolioTab);
  });
  $$(".portfolio-tab-view").forEach(view => {
    view.classList.toggle("hidden", view.dataset.tabContent !== state.activePortfolioTab);
  });
}
window.switchPortfolioTab = switchPortfolioTab;
window._onPortfolioTabSwitched = function(targetTab) {
  state.activePortfolioTab = targetTab;
};

function renderSummary() {
  const a = state.analytics, m = a.portfolio_metrics;
  const partial = a.summary.partial_valuation;
  const netRealized = a.summary.net_realized_pnl != null ? a.summary.net_realized_pnl : (a.summary.realized_pnl - (a.summary.total_charges || 0));
  const cards = [
    ["Current market value", currency(a.summary.current_value), `${a.summary.valued_symbols}/${a.summary.symbols} open assets valued`, "", "Market value is the total current worth of all open holdings based on latest daily prices."],
    ["Unrealized profit / loss", currency(a.summary.unrealized_pnl), partial ? `${currency(a.summary.unavailable_cost_basis)} cost awaiting prices` : percent(a.summary.unrealized_pnl_ratio), tone(a.summary.unrealized_pnl), "Total gain or loss on your currently open investments that you haven't sold yet."],
    ["Gross booked profit", currency(a.summary.realized_pnl), a.summary.ipo_realized_pnl ? `Secondary ${currency(a.summary.secondary_realized_pnl)} · IPOs ${currency(a.summary.ipo_realized_pnl)}` : `${a.summary.sales} sales · FIFO`, tone(a.summary.realized_pnl), "Total profit locked in from executed sales before deducting statutory charges, broken down by regular secondary trades vs IPO listings."],
    ["Net booked profit", currency(netRealized), `Gross ${currency(a.summary.realized_pnl)} · Levies ${currency(a.summary.total_charges || 0)}`, tone(netRealized), "Net realized trading profit after deducting all brokerages, STT, exchange fees, DP charges, stamp duty, and GST."],
    ["Dividend income", currency(a.summary.total_dividends || 0), `${a.dividends?.count || 0} dividend payouts credited`, "positive", "Total historical cash dividends paid out directly to your account across your investments."],
    ["Annual growth (CAGR)", percent(metric(m, "annualized-return")), `${m.find(x => x.id === "annualized-return")?.observations || 0} trading days`, tone(metric(m, "annualized-return")), "Compounded annual growth rate. Tells you the average speed your money grew each year."],
    ["Largest drop (drawdown)", percent(metric(m, "maximum-drawdown")), `Current drop: ${percent(metric(m, "current-drawdown"))}`, "negative", "The worst peak-to-trough plunge in your portfolio history. Shows worst-case drop if you invested at the peak."],
    ["Market sensitivity (Beta)", number(metric(m, "beta")), a.benchmark.available ? `1.0 moves with Nifty · R² ${percent(metric(m, "regression-r-squared"))}` : "Benchmark unavailable", "", "Measures OLS slope relative to the benchmark. Below 1.0 indicates lower historical amplitude; above 1.0 indicates higher amplitude."]
  ];
  $("#summaryCards").innerHTML = cards.map(([label, value, detail, klass, hintText]) => `
    <article class="summary-card">
      <div class="summary-header">
        <span class="summary-label">${label}</span>
        <button type="button" class="summary-info-btn" data-hint-text="${escapeHtml(hintText)}" data-hint-title="${escapeHtml(label)}" aria-label="Explain ${label}">ℹ️</button>
      </div>
      <div class="summary-value ${klass}">${value}</div>
      <div class="summary-detail">${detail}</div>
    </article>
  `).join("");
}

// Multi-Benchmark Comparison Card & Scorecard
function renderBenchmarks() {
  const comp = state.analytics.benchmark_comparison;
  if (!comp) {
    $("#benchmarkCards").innerHTML = "";
    $("#benchmarkVerdicts").innerHTML = "";
    return;
  }
  const p = comp.portfolio;
  const cardsHtml = [
    `<div class="benchmark-card portfolio-card">
      <div class="benchmark-name"><span>Your Portfolio</span><span>Primary</span></div>
      <div class="benchmark-return ${tone(p.annualized_return)}">${percent(p.annualized_return)}</div>
      <small class="subtle">Total ${percent(p.total_return)} · Max drop ${percent(p.max_drawdown)}</small>
    </div>`
  ];

  comp.benchmarks.forEach(b => {
    let cardClass = "equity-card";
    if (b.id === "gold") cardClass = "gold-card";
    if (b.id === "fd") cardClass = "fd-card";

    let badge = "";
    if (b.diff_annualized != null) {
      const diffTone = tone(b.diff_annualized);
      const sign = b.diff_annualized >= 0 ? "+" : "";
      badge = `<span class="benchmark-badge ${diffTone}">${sign}${percent(b.diff_annualized)} vs ${b.name.split(" ")[0]}</span>`;
    }
    cardsHtml.push(`
      <div class="benchmark-card ${cardClass}">
        <div class="benchmark-name"><span>${escapeHtml(b.name)}</span>${badge}</div>
        <div class="benchmark-return ${tone(b.annualized_return)}">${percent(b.annualized_return)}</div>
        <small class="subtle">Total ${percent(b.total_return)} ${b.max_drawdown ? `· Max drop ${percent(b.max_drawdown)}` : ""}</small>
      </div>
    `);
  });

  $("#benchmarkCards").innerHTML = cardsHtml.join("");

  // Benchmark return spreads
  const spreads = comp.benchmark_spreads || comp.verdicts || [];
  $("#benchmarkVerdicts").innerHTML = spreads.map(v =>
    `<span class="verdict-tag">${escapeHtml(v)}</span>`
  ).join("");
}

function renderChart() {
  const data = state.analytics.timeseries;
  if (!data.length) {
    $("#performanceChart").innerHTML = '<div class="chart-empty">Not enough observations.</div>';
    return;
  }
  const width = 1000, height = 280, padBox = { l: 45, r: 12, t: 12, b: 28 };
  const values = data.flatMap(d => [d.portfolio_growth, d.benchmark_growth, d.gold_growth, d.fd_growth].filter(v => v != null));
  const min = Math.min(...values), max = Math.max(...values), span = max - min || 1;
  const x = i => padBox.l + i * (width - padBox.l - padBox.r) / Math.max(1, data.length - 1);
  const y = value => padBox.t + (max - value) * (height - padBox.t - padBox.b) / span;
  const points = key => data
    .map((d, i) => (d[key] != null ? `${x(i).toFixed(1)},${y(d[key]).toFixed(1)}` : null))
    .filter(Boolean)
    .join(" ");
  const grid = Array.from({ length: 5 }, (_, i) => {
    const value = min + span * i / 4, yy = y(value);
    return `<line class="chart-grid" x1="${padBox.l}" x2="${width - padBox.r}" y1="${yy}" y2="${yy}"/><text class="chart-label" x="4" y="${yy + 3}">${value.toFixed(2)}×</text>`;
  }).join("");

  const benchmarkLine = points("benchmark_growth") ? `<polyline class="chart-line-benchmark" points="${points("benchmark_growth")}"/>` : "";
  const goldLine = points("gold_growth") ? `<polyline class="chart-line-gold" points="${points("gold_growth")}"/>` : "";
  const fdLine = points("fd_growth") ? `<polyline class="chart-line-fd" points="${points("fd_growth")}"/>` : "";

  $("#performanceChart").innerHTML = `
    <svg viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" role="img">
      <g>${grid}</g>
      ${fdLine}
      ${goldLine}
      ${benchmarkLine}
      <polyline class="chart-line-portfolio" points="${points("portfolio_growth")}"/>
      <text class="chart-label" x="${padBox.l}" y="${height - 6}">${formatShortDate(data[0].date)}</text>
      <text class="chart-label" text-anchor="end" x="${width - padBox.r}" y="${height - 6}">${formatShortDate(data[data.length - 1].date)}</text>
    </svg>
  `;
}

function renderMetrics() {
  const allMetrics = state.analytics.portfolio_metrics;
  const filtered = allMetrics.filter(item => {
    if (state.metricFilter === "plain") return true;
    if (state.metricFilter === "all") return true;
    return item.category === state.metricFilter;
  });
  $("#metricCount").textContent = `${filtered.length} methods`;
  $("#metricLedger").innerHTML = filtered.map(item => metricRow(item, state.metricFilter === "plain")).join("");
}

function metricRow(item, showPlain = false) {
  const hint = getHint(item.id, item.label);
  const plainHintText = item.plain_hint || hint.hint;
  const interpText = item.interpretation || hint.interpretation;
  const detailBlock = showPlain
    ? `<div class="metric-plain-hint">${escapeHtml(plainHintText)}</div>${interpText ? `<div class="metric-plain-hint">${escapeHtml(interpText)}</div>` : ""}`
    : `<div class="metric-method">${escapeHtml(item.method)} · ${item.observations} obs</div>`;
  return `
    <div class="metric-row">
      <div>
        <div class="metric-name-wrap">
          <span class="metric-name">${escapeHtml(showPlain ? (item.plain_title || hint.title || item.label) : (item.label || item.plain_title))}</span>
          <button type="button" class="metric-explain-btn" data-explain-id="${item.id}" data-explain-label="${escapeHtml(item.label)}" aria-label="Explain ${item.label}">ℹ️</button>
        </div>
        ${detailBlock}
      </div>
      <div class="metric-value-wrap">
        <div class="metric-value ${item.value == null ? "metric-warning" : ""}" title="${escapeHtml(item.warning || "")}">
          ${formatMetric(item)}
        </div>
      </div>
    </div>
  `;
}

function formatMetric(item) {
  if (item.value == null) return "n/a";
  return item.unit === "ratio" ? percent(item.value) : number(item.value);
}

function renderHeuristics() {
  const items = state.analytics.heuristics;
  $("#heuristicList").innerHTML = items.length
    ? items.map(item => `
      <article class="heuristic-card">
        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;">
          <strong>${escapeHtml(item.subject)}</strong>
          <span class="pill pill-amber" style="font-size: 10px;">${escapeHtml(item.id.replace(/^H-/, ""))}</span>
        </div>
        <p style="margin: 4px 0 6px; font-size: 12px; color: var(--text);">${escapeHtml(item.message)}</p>
        <div class="heuristic-rule">Trigger: <code>${escapeHtml(item.rule)}</code></div>
      </article>
    `).join("")
    : '<div class="empty-state">No configured investigation rule fired. This is not an all-clear signal.</div>';
}

// Current Portfolio / Holdings Sorting
function getSortedHoldings() {
  let holdings = [...(state.analytics?.holdings || [])];
  // Exclude IPO offerings from regular stock holdings
  holdings = holdings.filter(h => !h.is_ipo);
  if (!state.showExitedHoldings) {
    holdings = holdings.filter(h => Number(h.quantity || 0) > 1e-9);
  }
  const { column, direction } = state.holdingsSort;
  const multiplier = direction === "asc" ? 1 : -1;

  holdings.sort((a, b) => {
    let valA, valB;
    switch (column) {
      case "name":
        valA = (a.asset_name || a.symbol || "").toLowerCase();
        valB = (b.asset_name || b.symbol || "").toLowerCase();
        return valA.localeCompare(valB) * multiplier;
      case "quantity":
        valA = Number(a.quantity || 0);
        valB = Number(b.quantity || 0);
        break;
      case "weight":
        valA = Number(a.weight || 0);
        valB = Number(b.weight || 0);
        break;
      case "market_value":
        valA = Number(a.market_value || 0);
        valB = Number(b.market_value || 0);
        break;
      case "unrealized_pnl":
        valA = Number(a.unrealized_pnl || 0);
        valB = Number(b.unrealized_pnl || 0);
        break;
      case "realized_pnl":
        valA = Number(a.realized_pnl || 0);
        valB = Number(b.realized_pnl || 0);
        break;
      case "annualized_return":
        valA = Number(metric(a.metrics, "annualized-return") ?? -999999);
        valB = Number(metric(b.metrics, "annualized-return") ?? -999999);
        break;
      case "beta":
        valA = Number(metric(a.metrics, "beta") ?? -999999);
        valB = Number(metric(b.metrics, "beta") ?? -999999);
        break;
      default:
        valA = Number(a.weight || 0);
        valB = Number(b.weight || 0);
    }
    return (valA - valB) * multiplier;
  });
  return holdings;
}

function updateSortArrows() {
  const { column, direction } = state.holdingsSort;
  document.querySelectorAll("th.sortable").forEach(th => {
    const col = th.dataset.sortCol;
    const arrow = th.querySelector(".sort-arrow");
    if (col === column) {
      th.classList.add("active-sort");
      if (arrow) arrow.textContent = direction === "asc" ? "▲" : "▼";
    } else {
      th.classList.remove("active-sort");
      if (arrow) arrow.textContent = "⇅";
    }
  });
  const select = $("#holdingsSortSelect");
  if (select) {
    const desired = `${column}_${direction}`;
    if (Array.from(select.options).some(o => o.value === desired)) {
      select.value = desired;
    }
  }
}

function renderHoldings() {
  const regularHoldings = (state.analytics?.holdings || []).filter(item => !item.is_ipo);
  const closedCount = regularHoldings.filter(item => Number(item.quantity || 0) <= 1e-9).length;
  const toggleBtn = $("#toggleExitedHoldingsBtn");
  if (toggleBtn) {
    if (closedCount > 0) {
      toggleBtn.classList.remove("hidden");
      toggleBtn.textContent = state.showExitedHoldings
        ? `Hide exited regular trades (${closedCount})`
        : `Show exited regular trades (${closedCount})`;
    } else {
      toggleBtn.classList.add("hidden");
    }
  }

  const sorted = getSortedHoldings();
  updateSortArrows();

  $("#holdingsTable").innerHTML = sorted.map(item => {
    const unavailable = item.status === "unavailable";
    const displayName = item.asset_name || item.symbol;
    const buySaleInfo = `${item.lot_count} buy${item.lot_count === 1 ? "" : "s"} · ${item.sale_count} sale${item.sale_count === 1 ? "" : "s"}`;
    return `
      <tr class="${unavailable ? "unavailable-row" : ""}">
        <td class="symbol-cell">
          <strong>${escapeHtml(displayName)}</strong>
          <small>${buySaleInfo}</small>
        </td>
        <td class="number">${number(item.quantity, 4)}</td>
        <td class="number">${percent(item.weight)}</td>
        <td class="number">${currency(item.market_value)}</td>
        <td class="number ${tone(item.unrealized_pnl)}">${currency(item.unrealized_pnl)}<br><small>${percent(item.unrealized_pnl_ratio)}</small></td>
        <td class="number ${tone(item.realized_pnl)}">${currency(item.realized_pnl)}</td>
        <td class="number ${tone(metric(item.metrics, "annualized-return"))}">${percent(metric(item.metrics, "annualized-return"))}</td>
        <td class="number">${number(metric(item.metrics, "beta"))}</td>
        <td class="holding-actions">
          ${item.quantity > 0 ? `<button class="text-button select-stock" data-symbol="${escapeHtml(item.symbol)}">Details</button>` : ""}
          ${item.quantity > 0 ? `<button class="text-button sell-holding" data-symbol="${escapeHtml(item.symbol)}" data-name="${escapeHtml(displayName)}">Sell</button>` : ""}
          <button class="text-button remove-symbol" data-symbol="${escapeHtml(item.symbol)}" data-name="${escapeHtml(displayName)}">Remove</button>
        </td>
      </tr>
      ${unavailable ? `<tr class="holding-error"><td colspan="9">⚠ ${escapeHtml(item.market_data_error || "Market data unavailable")}</td></tr>` : ""}
    `;
  }).join("");
}

// Individual Stock Analysis section (Friendly Stock Names only, active holdings only)
function renderStockAnalysis() {
  const activeHoldings = (state.analytics?.holdings || []).filter(item => Number(item.quantity) > 1e-9);
  if (!activeHoldings.length) {
    $("#stockSelector").innerHTML = "";
    $("#stockAnalysisTitle").textContent = "No active holdings";
    $("#stockAnalysisSummary").innerHTML = `
      <div class="empty-state wide">No open holdings in this portfolio. Exited positions are recorded with their final return in Realized P&L below.</div>
    `;
    $("#stockMetricLedger").innerHTML = "";
    return;
  }
  const selected = activeHoldings.find(item => item.symbol === state.selectedSymbol) || activeHoldings[0];
  state.selectedSymbol = selected.symbol;

  const displayName = selected.asset_name || selected.symbol;

  const dd = $("#stockSelectorDropdown");
  if (dd) {
    dd.innerHTML = activeHoldings.map(item => {
      const name = item.asset_name || item.symbol;
      return `<option value="${escapeHtml(item.symbol)}" ${item.symbol === selected.symbol ? "selected" : ""}>${escapeHtml(name)}</option>`;
    }).join("");
  }

  $("#stockSelector").innerHTML = activeHoldings.map(item => {
    const name = item.asset_name || item.symbol;
    return `<button class="stock-chip ${item.symbol === selected.symbol ? "active" : ""}" data-stock-symbol="${escapeHtml(item.symbol)}">${escapeHtml(name)}</button>`;
  }).join("");

  $("#stockAnalysisTitle").textContent = displayName;
  $("#stockAnalysisSummary").innerHTML = `
    <div><span>Status</span><strong>${escapeHtml(selected.status)}</strong></div>
    <div><span>Open units</span><strong>${number(selected.quantity, 4)}</strong></div>
    <div><span>FIFO average</span><strong>${currency(selected.average_entry_price)}</strong></div>
    <div><span>Latest price</span><strong>${currency(selected.latest_price)}</strong></div>
    <div><span>Unrealized</span><strong class="${tone(selected.unrealized_pnl)}">${currency(selected.unrealized_pnl)}</strong></div>
    <div><span>Realized</span><strong class="${tone(selected.realized_pnl)}">${currency(selected.realized_pnl)}</strong></div>
  `;
  $("#stockMetricLedger").innerHTML = selected.metrics.length
    ? selected.metrics.map(item => metricRow(item, false)).join("")
    : `<div class="empty-state wide">${escapeHtml(selected.market_data_error || "No stock metrics are available.")}</div>`;
}

function renderRealized() {
  const selected = state.analytics.realized.selected;
  $("#realizedSummary").innerHTML = `
    <article>
      <span>${escapeHtml(selected.label)}</span>
      <strong class="${tone(selected.realized_pnl)}">${currency(selected.realized_pnl)}</strong>
      <small>${selected.start ? `${formatDate(selected.start)} – ${formatDate(selected.end)}` : "Entire sale history"}</small>
    </article>
    <article>
      <span>Net proceeds</span>
      <strong>${currency(selected.net_proceeds)}</strong>
      <small>${selected.sale_count} sale event${selected.sale_count === 1 ? "" : "s"}</small>
    </article>
    <article>
      <span>Matched FIFO cost</span>
      <strong>${currency(selected.cost_basis)}</strong>
      <small>${number(selected.quantity, 4)} units sold</small>
    </article>
    <article>
      <span>Return on matched cost</span>
      <strong class="${tone(selected.realized_pnl_ratio)}">${percent(selected.realized_pnl_ratio)}</strong>
      <small>Not a tax calculation</small>
    </article>
  `;
}

function renderLots() {
  if (!state.detail) return;
  const lots = state.detail.lots || [];
  $("#lotCount").textContent = `${lots.length} buys`;
  const q = (state.lotFilter || "").toLowerCase().trim();
  const filtered = q
    ? lots.filter(l => (l.asset_name || "").toLowerCase().includes(q) || (l.symbol || "").toLowerCase().includes(q))
    : lots;

  const pageSize = 12;
  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  if (state.lotPage > totalPages) state.lotPage = totalPages;
  if (state.lotPage < 1) state.lotPage = 1;
  const start = (state.lotPage - 1) * pageSize;
  const pageItems = filtered.slice(start, start + pageSize);

  $("#lotsTable").innerHTML = pageItems.length
    ? pageItems.map(lot => {
      const isIpo = (lot.note || "").toUpperCase().includes("IPO");
      return `
      <div class="lot-row">
        <div>
          <div class="lot-title">${escapeHtml(lot.asset_name || lot.symbol)} · ${number(lot.quantity, 4)} @ ${currency(Number(lot.entry_price))}${isIpo ? ' <span class="badge ipo-badge">IPO Allotment</span>' : ''}</div>
          <div class="lot-meta">${formatDate(lot.entry_date)} · fees ${currency(Number(lot.fees))}</div>
          ${lot.note ? `<div class="transaction-note">${escapeHtml(lot.note)}</div>` : ""}
        </div>
        <button class="edit-lot" data-lot-id="${lot.id}">Edit</button>
      </div>
    `;
    }).join("")
    : `<div class="empty-state">${q ? "No buys match search." : "Add a stock entry to begin."}</div>`;

  const pEl = $("#lotsPagination");
  if (pEl) {
    pEl.innerHTML = `
      <span>Showing ${filtered.length ? start + 1 : 0}–${Math.min(start + pageSize, filtered.length)} of ${filtered.length} buys</span>
      <div class="pagination-controls">
        <button type="button" class="pagination-btn" id="prevLotsBtn" ${state.lotPage <= 1 ? "disabled" : ""}>◀ Prev</button>
        <span>Page ${state.lotPage} / ${totalPages}</span>
        <button type="button" class="pagination-btn" id="nextLotsBtn" ${state.lotPage >= totalPages ? "disabled" : ""}>Next ▶</button>
      </div>
    `;
  }
}

function renderSales() {
  if (!state.detail) return;
  const sales = [...(state.detail.sales || [])].reverse();
  $("#saleCount").textContent = `${sales.length} sales`;
  const realized = state.analytics?.realized?.all_time?.events || [];
  const q = (state.saleFilter || "").toLowerCase().trim();
  const filtered = q
    ? sales.filter(s => {
      const result = realized.find(item => item.id === s.id);
      const stockName = result?.asset_name || state.analytics?.holdings?.find(h => h.symbol === s.symbol)?.asset_name || s.symbol;
      return stockName.toLowerCase().includes(q) || s.symbol.toLowerCase().includes(q);
    })
    : sales;

  const pageSize = 12;
  const totalPages = Math.max(1, Math.ceil(filtered.length / pageSize));
  if (state.salePage > totalPages) state.salePage = totalPages;
  if (state.salePage < 1) state.salePage = 1;
  const start = (state.salePage - 1) * pageSize;
  const pageItems = filtered.slice(start, start + pageSize);

  $("#salesTable").innerHTML = pageItems.length
    ? pageItems.map(sale => {
      const result = realized.find(item => item.id === sale.id);
      const stockName = result?.asset_name || state.analytics?.holdings?.find(h => h.symbol === sale.symbol)?.asset_name || sale.symbol;
      const isIpo = (sale.note || "").toUpperCase().includes("IPO");
      return `
        <div class="lot-row">
          <div>
            <div class="lot-title">${escapeHtml(stockName)} · ${number(sale.quantity, 4)} @ ${currency(Number(sale.sale_price))}${isIpo ? ' <span class="badge ipo-badge">IPO Listing</span>' : ''}</div>
            <div class="lot-meta">${formatDateTime(sale.sold_at)} · fees ${currency(Number(sale.fees))}${result ? ` · FIFO P&L <span class="${tone(result.realized_pnl)}">${currency(result.realized_pnl)}</span>` : ""}</div>
            ${sale.note ? `<div class="transaction-note">${escapeHtml(sale.note)}</div>` : ""}
          </div>
          <button class="edit-sale" data-sale-id="${sale.id}">Edit</button>
        </div>
      `;
    }).join("")
    : `<div class="empty-state">${q ? "No sales match search." : "No sale events recorded."}</div>`;

  const pEl = $("#salesPagination");
  if (pEl) {
    pEl.innerHTML = `
      <span>Showing ${filtered.length ? start + 1 : 0}–${Math.min(start + pageSize, filtered.length)} of ${filtered.length} sales</span>
      <div class="pagination-controls">
        <button type="button" class="pagination-btn" id="prevSalesBtn" ${state.salePage <= 1 ? "disabled" : ""}>◀ Prev</button>
        <span>Page ${state.salePage} / ${totalPages}</span>
        <button type="button" class="pagination-btn" id="nextSalesBtn" ${state.salePage >= totalPages ? "disabled" : ""}>Next ▶</button>
      </div>
    `;
  }
}

function renderProvenance() {
  $("#provenanceList").innerHTML = state.analytics.market_data.map(item => {
    const displayName = state.analytics.holdings?.find(h => h.symbol === item.symbol)?.asset_name || item.symbol;
    return `
      <div class="provenance-row ${item.cache_status === "error" ? "provenance-error" : ""}">
        <div>
          <div class="lot-title">${escapeHtml(displayName)}</div>
          <div class="provenance-meta">${item.available_start ? `${formatDate(item.available_start)} → ${formatDate(item.available_end)} · ` : ""}${escapeHtml(item.source)}${item.warning ? ` · ⚠ ${escapeHtml(item.warning)}` : ""}${item.error ? ` · ${escapeHtml(item.error)}` : ""}</div>
        </div>
        <span class="cache-badge">${escapeHtml(item.cache_status)}${item.downloaded_rows ? ` +${item.downloaded_rows}` : ""}</span>
      </div>
    `;
  }).join("");
  $("#warningList").innerHTML = state.analytics.warnings.map(warning => `<div>⚠ ${escapeHtml(warning)}</div>`).join("");
}

function renderCharges() {
  const charges = state.analytics?.charges?.items || [];
  const totalCharges = state.analytics?.charges?.total || 0;
  const grossRealized = state.analytics?.summary?.realized_pnl || 0;
  const netRealized = state.analytics?.summary?.net_realized_pnl != null
    ? state.analytics.summary.net_realized_pnl
    : grossRealized - totalCharges;

  if ($("#chargesHeaderTotal")) {
    $("#chargesHeaderTotal").textContent = `Total: ${currency(totalCharges)}`;
  }

  if ($("#chargesSummaryCards")) {
    $("#chargesSummaryCards").innerHTML = `
      <article>
        <span>Total Charges & Levies</span>
        <strong class="negative">${currency(totalCharges)}</strong>
        <small>${charges.length} fee categories recorded</small>
      </article>
      <article>
        <span>Gross Realized P&L</span>
        <strong class="${tone(grossRealized)}">${currency(grossRealized)}</strong>
        <small>Before broker & regulatory deductions</small>
      </article>
      <article>
        <span>Net Realized P&L</span>
        <strong class="${tone(netRealized)}">${currency(netRealized)}</strong>
        <small>Gross P&L minus Total Charges</small>
      </article>
      <article>
        <span>Cost Drag Ratio</span>
        <strong class="subtle">${grossRealized > 0 ? percent(totalCharges / grossRealized) : "—"}</strong>
        <small>Charges as % of gross profit</small>
      </article>
    `;
  }

  if ($("#chargesTableBody")) {
    $("#chargesTableBody").innerHTML = charges.length
      ? charges.map(c => `
        <tr>
          <td><strong>${escapeHtml(c.category)}</strong></td>
          <td class="number negative"><strong>${currency(Number(c.amount))}</strong></td>
          <td>${escapeHtml(c.description || "—")}</td>
          <td class="subtle">${c.period_start && c.period_end ? `${formatDate(c.period_start)} – ${formatDate(c.period_end)}` : "—"}</td>
        </tr>
      `).join("")
      : '<tr><td colspan="4" class="empty-state">No transaction charges recorded for this portfolio.</td></tr>';
  }
}

function renderDividends() {
  const dividends = state.analytics?.dividends?.items || [];
  const totalDividends = state.analytics?.dividends?.total || 0;

  if ($("#dividendsHeaderTotal")) {
    $("#dividendsHeaderTotal").textContent = `Total: ${currency(totalDividends)} (${dividends.length} payouts)`;
  }

  if ($("#dividendsTableBody")) {
    $("#dividendsTableBody").innerHTML = dividends.length
      ? dividends.map(d => `
        <tr>
          <td>${formatDate(d.ex_date)}</td>
          <td><strong>${escapeHtml(d.symbol)}</strong></td>
          <td>${escapeHtml(d.asset_name || "—")}</td>
          <td class="number">${number(d.shares, 2)}</td>
          <td class="number">${currency(Number(d.dividend_per_share))}</td>
          <td class="number positive"><strong>${currency(Number(d.net_amount))}</strong></td>
          <td class="subtle">${escapeHtml(d.note || "—")}</td>
          <td class="holding-actions">
            <button class="text-button edit-dividend-btn" data-dividend-id="${d.id}" title="Edit dividend record">Edit</button>
            <button class="text-button delete-dividend-btn" data-dividend-id="${d.id}" title="Delete dividend record">🗑</button>
          </td>
        </tr>
      `).join("")
      : '<tr><td colspan="8" class="empty-state">No dividend distributions recorded. Click "+ Record Dividend" to add.</td></tr>';
  }
}

function renderIpos() {
  const ipos = state.analytics?.ipos;
  if (!ipos || !ipos.items || !ipos.items.length) {
    if ($("#ipoTableBody")) $("#ipoTableBody").innerHTML = '<tr><td colspan="10" class="empty-state">No IPO offerings recorded for this portfolio.</td></tr>';
    if ($("#ipoSummaryCards")) $("#ipoSummaryCards").innerHTML = "";
    if ($("#tabIposCount")) $("#tabIposCount").textContent = "";
    if ($("#ipoEventCountBadge")) $("#ipoEventCountBadge").textContent = "0 IPOs";
    return;
  }
  const s = ipos.summary;
  if ($("#tabIposCount")) $("#tabIposCount").textContent = `(${s.count})`;
  if ($("#ipoEventCountBadge")) $("#ipoEventCountBadge").textContent = `${s.count} IPO Allotments (${s.gains_count} Gains · ${s.losses_count} Losses)`;

  if ($("#ipoSummaryCards")) {
    const cards = [
      ["Total Allotment Capital", currency(s.total_cost), `${s.count} primary offerings allotted`, "", "Total capital deployed across retail IPO applications."],
      ["Total Listing Proceeds", currency(s.total_proceeds), "Gross value realized at listing exit", "", "Total amount generated from exiting allotments on the listing session."],
      ["Realized Listing Gain", currency(s.realized_pnl), `${percent(s.realized_pnl_ratio)} aggregate return on cost`, tone(s.realized_pnl), "Total net profit generated strictly from initial public offering listing gains."],
      ["Outcome Distribution", `${s.gains_count} Gains / ${s.losses_count} Losses`, `${percent(s.count ? s.gains_count / s.count : 0)} positive listing ratio`, "positive", "Proportion of allotments exited above vs below allotment issue price."]
    ];

    $("#ipoSummaryCards").innerHTML = cards.map(([label, value, detail, klass, hintText]) => `
      <article class="summary-card">
        <div class="summary-header">
          <span class="summary-label">${label}</span>
          <button type="button" class="summary-info-btn" data-hint-text="${escapeHtml(hintText)}" data-hint-title="${escapeHtml(label)}" aria-label="Explain ${label}">ℹ️</button>
        </div>
        <div class="summary-value ${klass}">${value}</div>
        <div class="summary-detail">${detail}</div>
      </article>
    `).join("");
  }

  if ($("#ipoTableBody")) {
    $("#ipoTableBody").innerHTML = ipos.items.map(item => `
      <tr>
        <td class="symbol-cell">
          <strong>${escapeHtml(item.asset_name)}</strong>
          <small>${escapeHtml(item.symbol)} · <span class="badge ipo-badge">IPO Allotment</span></small>
        </td>
        <td>${formatDate(item.allotment_date)}</td>
        <td>${formatDate(item.exit_date)} <small class="subtle">(${item.holding_days}d)</small></td>
        <td class="number">${number(item.quantity, 0)}</td>
        <td class="number">${currency(item.allotment_price)}</td>
        <td class="number">${currency(item.exit_price)}</td>
        <td class="number">${currency(item.cost_basis)}</td>
        <td class="number">${currency(item.proceeds)}</td>
        <td class="number ${tone(item.realized_pnl)}"><strong>${currency(item.realized_pnl)}</strong></td>
        <td class="number ${tone(item.realized_pnl_ratio)}"><strong>${percent(item.realized_pnl_ratio)}</strong></td>
      </tr>
    `).join("");
  }
}

function openDividendDialog(dividend = null) {
  $("#dividendForm").reset();
  $("#dividendId").value = dividend?.id || "";
  $("#dividendSymbol").value = dividend?.symbol || "";
  $("#dividendAssetName").value = dividend?.asset_name || "";
  $("#dividendIsin").value = dividend?.isin || "";
  const dateIso = dividend?.ex_date || localDateIso(new Date());
  setDateInputs("#dividendDateText", "#dividendDatePicker", dateIso);
  $("#dividendShares").value = dividend?.shares || "";
  $("#dividendPerShare").value = dividend?.dividend_per_share || "";
  $("#dividendNetAmount").value = dividend?.net_amount || "";
  $("#dividendTaxDeducted").value = dividend?.tax_deducted || "0";
  $("#dividendNote").value = dividend?.note || "";
  $("#deleteDividendButton").classList.toggle("hidden", !dividend);
  $("#dividendDialog").showModal();
}


// Consolidated / Inter-Portfolio Analysis View
async function loadConsolidated() {
  state.view = "consolidated";
  $("#singlePortfolioView").classList.add("hidden");
  $("#consolidatedView").classList.remove("hidden");
  renderPortfolioList();
  renderHeader();

  setStatus("Loading consolidated intelligence across all portfolios…");
  try {
    const data = await api("/api/consolidated-analytics");
    state.consolidatedData = data;
    renderConsolidatedView();
    setStatus(`Consolidated net worth across ${data.summary.active_portfolio_count} active portfolios loaded`, "success");
  } catch (error) {
    setStatus(error.message, "error");
    toast(error.message, true);
  }
}

function renderConsolidatedView() {
  const d = state.consolidatedData;
  if (!d) return;

  const s = d.summary;
  const cards = [
    ["Total net worth", currency(s.total_market_value), `${s.active_portfolio_count} active portfolios`, "", "Total combined current market value across all your portfolios."],
    ["Invested capital (cost)", currency(s.total_cost_basis), "FIFO cost basis", "", "Total actual money you deposited/spent to acquire your open investments."],
    ["Unrealized profit", currency(s.total_unrealized_pnl), percent(s.total_unrealized_pnl_ratio), tone(s.total_unrealized_pnl), "Combined open profit across all your investments."],
    ["Booked profit (realized)", currency(s.total_realized_pnl), "Locked-in gains", tone(s.total_realized_pnl), "Total profits you have locked in to date from completed sales."],
    ["Portfolio count", `${s.portfolio_count} portfolios`, `${d.groups?.length || 0} group(s)`, "", "Number of separate portfolio containers you manage."],
    ["Overlapping stocks", `${d.overlaps?.length || 0} duplicates`, d.overlaps?.length ? "Present in >1 portfolio" : "Disjoint across portfolios", "", "Stocks held in more than one portfolio at the same time."]
  ];
  $("#consolidatedSummaryCards").innerHTML = cards.map(([label, value, detail, klass, hintText]) => `
    <article class="summary-card">
      <div class="summary-header">
        <span class="summary-label">${label}</span>
        <button type="button" class="summary-info-btn" data-hint-text="${escapeHtml(hintText)}" data-hint-title="${escapeHtml(label)}" aria-label="Explain ${label}">ℹ️</button>
      </div>
      <div class="summary-value ${klass}">${value}</div>
      <div class="summary-detail">${detail}</div>
    </article>
  `).join("");

  // Inter-portfolio factual summaries
  const insights = d.insights || [];
  $("#consolidatedInsightsList").innerHTML = insights.length
    ? insights.map(i => `
      <div class="insight-card">
        <span class="insight-icon">${i.icon || "💡"}</span>
        <div class="insight-body">
          <strong>${escapeHtml(i.title)}</strong>
          <p>${escapeHtml(i.text)}</p>
        </div>
      </div>
    `).join("")
    : '<div class="empty-state">No inter-portfolio insights available yet.</div>';

  // Scorecard table
  const pList = d.portfolios || [];
  $("#consolidatedPortfoliosTable").innerHTML = pList.map(p => `
    <tr>
      <td><strong>${escapeHtml(p.name)}</strong></td>
      <td><span class="pill">${escapeHtml(p.group_name)}</span></td>
      <td class="number"><strong>${currency(p.market_value, p.currency)}</strong></td>
      <td class="number">${percent(p.share_of_wealth)}</td>
      <td class="number ${tone(p.unrealized_pnl)}">${currency(p.unrealized_pnl, p.currency)}<br><small>${percent(p.unrealized_pnl_ratio)}</small></td>
      <td class="number ${tone(p.realized_pnl)}">${currency(p.realized_pnl, p.currency)}</td>
      <td class="number ${tone(p.annualized_return)}">${percent(p.annualized_return)}</td>
      <td class="number">${number(p.sharpe_ratio)}</td>
      <td class="number">${number(p.beta)}</td>
      <td class="number negative">${percent(p.maximum_drawdown)}</td>
      <td>${escapeHtml(p.top_holding_name)} <small class="subtle">(${percent(p.top_holding_weight)})</small></td>
    </tr>
  `).join("");

  // Groups breakdown
  const gList = d.groups || [];
  $("#consolidatedGroupsList").innerHTML = gList.map(g => `
    <div class="group-row">
      <div>
        <div class="group-title">${escapeHtml(g.group_name)}</div>
        <div class="group-sub">${g.portfolios.join(", ")}</div>
      </div>
      <div style="text-align: right">
        <strong>${currency(g.market_value)}</strong>
        <div class="group-sub">${percent(g.share_of_wealth)} of net worth</div>
      </div>
    </div>
  `).join("");

  // Overlaps list
  const oList = d.overlaps || [];
  $("#consolidatedOverlapsList").innerHTML = oList.length
    ? oList.map(o => `
      <div class="overlap-row">
        <div>
          <div class="overlap-title">${escapeHtml(o.asset_name)}</div>
          <div class="overlap-sub">${o.occurrences.map(occ => `${occ.portfolio_name} (${number(occ.quantity, 2)} units)`).join(" · ")}</div>
        </div>
        <div style="text-align: right">
          <strong>${currency(o.total_market_value)}</strong>
          <div class="overlap-tag">${percent(o.aggregate_share)} of wealth</div>
        </div>
      </div>
    `).join("")
    : '<div class="empty-state">No symbol appears in more than one portfolio.</div>';
}

// Dialog management
function openPortfolioDialog(edit = false) {
  const current = edit ? state.detail : null;
  $("#portfolioDialogTitle").textContent = edit ? "Portfolio settings" : "New portfolio";
  $("#portfolioId").value = current?.id || "";
  $("#portfolioName").value = current?.name || "";
  $("#portfolioGroup").value = current?.group_name || "Personal";
  $("#portfolioBenchmark").value = current?.benchmark_symbol || "^NSEI";
  $("#portfolioCurrency").value = current?.currency || "INR";
  $("#portfolioDescription").value = current?.description || "";
  $("#deletePortfolioButton").classList.toggle("hidden", !edit);
  $("#portfolioDialog").showModal();
}

function setDateInputs(textSelector, pickerSelector, iso) {
  $(textSelector).value = dateTextFromIso(iso);
  $(pickerSelector).value = iso;
}

function openLotDialog(lotId = null) {
  const lot = lotId ? state.detail.lots.find(item => item.id === lotId) : null;
  const dateIso = lot?.entry_date || localDateIso(new Date());
  $("#lotDialogTitle").textContent = lot ? "Edit stock entry" : "Add stock / average";
  $("#lotId").value = lot?.id || "";
  $("#lotAssetName").value = lot?.asset_name || "";
  $("#lotSymbol").value = lot?.symbol || "";
  setDateInputs("#lotDateText", "#lotDatePicker", dateIso);
  $("#lotQuantity").value = lot?.quantity || "";
  $("#lotPrice").value = lot?.entry_price || "";
  $("#lotFees").value = lot?.fees || "0";
  $("#lotNote").value = lot?.note || "";
  $("#deleteLotButton").classList.toggle("hidden", !lot);
  $("#lotDialog").showModal();
}

function openSaleDialog(saleId = null, symbol = null, stockDisplayName = null) {
  const sale = saleId ? state.detail.sales.find(item => item.id === saleId) : null;
  const instant = sale ? new Date(sale.sold_at) : new Date();
  const dateIso = localDateIso(instant);
  const resolvedSymbol = sale?.symbol || symbol || "";
  const resolvedName = stockDisplayName || sale?.asset_name || state.analytics?.holdings?.find(h => h.symbol === resolvedSymbol)?.asset_name || resolvedSymbol;

  $("#saleDialogTitle").textContent = sale ? "Edit sale" : "Record partial / full sale";
  $("#saleId").value = sale?.id || "";
  $("#saleSymbol").value = resolvedSymbol;
  $("#saleStockName").value = resolvedName;
  setDateInputs("#saleDateText", "#saleDatePicker", dateIso);
  $("#saleTime").value = `${pad(instant.getHours())}:${pad(instant.getMinutes())}`;
  $("#saleQuantity").value = sale?.quantity || "";
  $("#salePrice").value = sale?.sale_price || "";
  $("#saleFees").value = sale?.fees || "0";
  $("#saleNote").value = sale?.note || "";
  $("#deleteSaleButton").classList.toggle("hidden", !sale);
  $("#saleDialog").showModal();
}

function bindDatePair(textSelector, pickerSelector) {
  $(pickerSelector).addEventListener("change", () => {
    if ($(pickerSelector).value) $(textSelector).value = dateTextFromIso($(pickerSelector).value);
  });
  $(textSelector).addEventListener("change", () => {
    try { $(pickerSelector).value = parseDateText($(textSelector).value); } catch (_) { /* form submit reports the error */ }
  });
}

// Event Listeners
$("#themeToggleButton").addEventListener("click", toggleTheme);

$("#consolidatedNavButton").addEventListener("click", () => {
  loadConsolidated();
});

$("#portfolioList").addEventListener("click", async event => {
  const button = event.target.closest("[data-portfolio-id]");
  if (!button) return;
  state.selectedId = button.dataset.portfolioId;
  localStorage.setItem("preferred_portfolio_id", state.selectedId);
  state.selectedSymbol = null;
  await loadSelected();
});

$("#newPortfolioButton").addEventListener("click", () => openPortfolioDialog(false));
$("#editPortfolioButton").addEventListener("click", () => {
  if (state.view === "consolidated") {
    toast("Select a specific portfolio to edit its settings");
    return;
  }
  if (state.detail) openPortfolioDialog(true);
});
$("#refreshButton").addEventListener("click", () => {
  if (state.view === "consolidated") {
    loadConsolidated();
  } else if (state.selectedId) {
    loadSelected(true);
  }
});
$("#addLotButton").addEventListener("click", () => state.detail && openLotDialog());

document.addEventListener("click", event => {
  const close = event.target.closest(".close-dialog");
  if (close) close.closest("dialog").close();

  const editLot = event.target.closest(".edit-lot");
  if (editLot) openLotDialog(editLot.dataset.lotId);

  const editSale = event.target.closest(".edit-sale");
  if (editSale) openSaleDialog(editSale.dataset.saleId);

  const explainBtn = event.target.closest("[data-explain-id]");
  if (explainBtn) {
    const id = explainBtn.dataset.explainId;
    const label = explainBtn.dataset.explainLabel;
    openExplainer(id, label);
  }

  const hintBtn = event.target.closest(".summary-info-btn");
  if (hintBtn) {
    const title = hintBtn.dataset.hintTitle;
    const text = hintBtn.dataset.hintText;
    $("#explainerCategory").textContent = "Quick Hint";
    $("#explainerTitle").textContent = title;
    $("#explainerHint").textContent = text;
    $("#explainerInterpretation").textContent = "This summary fact reflects your calculated account history without subjective judgment.";
    $("#explainerMeta").innerHTML = "";
    $("#metricExplainerDialog").showModal();
  }
});

document.querySelectorAll("[data-metric-filter]").forEach(button => {
  button.addEventListener("click", () => {
    state.metricFilter = button.dataset.metricFilter;
    document.querySelectorAll("[data-metric-filter]").forEach(tab => tab.classList.toggle("active", tab === button));
    renderMetrics();
  });
});

// Table header sorting click handler
document.querySelector(".holdings-table thead").addEventListener("click", event => {
  const th = event.target.closest("th.sortable");
  if (!th) return;
  const col = th.dataset.sortCol;
  if (state.holdingsSort.column === col) {
    state.holdingsSort.direction = state.holdingsSort.direction === "asc" ? "desc" : "asc";
  } else {
    state.holdingsSort.column = col;
    state.holdingsSort.direction = col === "name" ? "asc" : "desc";
  }
  renderHoldings();
});

// Table sort select dropdown handler
$("#holdingsSortSelect").addEventListener("change", event => {
  const [col, dir] = event.target.value.split("_");
  state.holdingsSort.column = col;
  state.holdingsSort.direction = dir;
  renderHoldings();
});

$("#toggleExitedHoldingsBtn")?.addEventListener("click", () => {
  state.showExitedHoldings = !state.showExitedHoldings;
  renderHoldings();
});

$("#stockSelector").addEventListener("click", event => {
  const button = event.target.closest("[data-stock-symbol]");
  if (!button) return;
  state.selectedSymbol = button.dataset.stockSymbol;
  renderStockAnalysis();
});

$("#stockSelectorDropdown")?.addEventListener("change", event => {
  state.selectedSymbol = event.target.value;
  renderStockAnalysis();
});

$("#portfolioViewTabs")?.addEventListener("click", event => {
  const btn = event.target.closest(".view-tab-btn");
  if (!btn) return;
  switchPortfolioTab(btn.dataset.tabTarget);
});

$("#lotSearchInput")?.addEventListener("input", event => {
  state.lotFilter = event.target.value;
  state.lotPage = 1;
  renderLots();
});

$("#saleSearchInput")?.addEventListener("input", event => {
  state.saleFilter = event.target.value;
  state.salePage = 1;
  renderSales();
});

$("#lotsPagination")?.addEventListener("click", event => {
  if (event.target.closest("#prevLotsBtn") && state.lotPage > 1) {
    state.lotPage--;
    renderLots();
  } else if (event.target.closest("#nextLotsBtn")) {
    state.lotPage++;
    renderLots();
  }
});

$("#salesPagination")?.addEventListener("click", event => {
  if (event.target.closest("#prevSalesBtn") && state.salePage > 1) {
    state.salePage--;
    renderSales();
  } else if (event.target.closest("#nextSalesBtn")) {
    state.salePage++;
    renderSales();
  }
});

window.addEventListener("hashchange", () => {
  const hash = window.location.hash.match(/tab=([a-z]+)/)?.[1];
  if (hash && hash !== state.activePortfolioTab) {
    switchPortfolioTab(hash);
  }
});

$("#realizedPeriod").addEventListener("change", async event => {
  state.realizedPeriod = event.target.value;
  $("#customPeriod").classList.toggle("hidden", state.realizedPeriod !== "custom");
  if (state.realizedPeriod !== "custom") await loadSelected();
});

$("#applyRealizedPeriod").addEventListener("click", () => loadSelected());

$("#portfolioForm").addEventListener("submit", async event => {
  event.preventDefault();
  const id = $("#portfolioId").value;
  const payload = {
    name: $("#portfolioName").value,
    group_name: $("#portfolioGroup").value || "Personal",
    benchmark_symbol: $("#portfolioBenchmark").value,
    currency: $("#portfolioCurrency").value,
    description: $("#portfolioDescription").value
  };
  try {
    const result = await api(id ? `/api/portfolios/${id}` : "/api/portfolios", {
      method: id ? "PUT" : "POST",
      body: JSON.stringify(payload)
    });
    $("#portfolioDialog").close();
    toast(id ? "Portfolio settings updated" : "Portfolio created");
    await loadPortfolios(result.id);
  } catch (error) {
    toast(error.message, true);
  }
});

$("#deletePortfolioButton").addEventListener("click", async () => {
  const id = $("#portfolioId").value;
  if (!id || !confirm("Delete this portfolio and its transactions? Cached market data remains intact.")) return;
  try {
    await api(`/api/portfolios/${id}`, { method: "DELETE" });
    $("#portfolioDialog").close();
    state.selectedId = null;
    await loadPortfolios();
    toast("Portfolio deleted");
  } catch (error) {
    toast(error.message, true);
  }
});

$("#lotForm").addEventListener("submit", async event => {
  event.preventDefault();
  try {
    const id = $("#lotId").value;
    const payload = {
      symbol: $("#lotSymbol").value,
      asset_name: $("#lotAssetName").value,
      entry_date: parseDateText($("#lotDateText").value),
      quantity: $("#lotQuantity").value,
      entry_price: $("#lotPrice").value,
      fees: $("#lotFees").value,
      note: $("#lotNote").value
    };
    await api(id ? `/api/lots/${id}` : `/api/portfolios/${state.selectedId}/lots`, {
      method: id ? "PUT" : "POST",
      body: JSON.stringify(payload)
    });
    $("#lotDialog").close();
    toast(id ? "Stock entry updated" : "Stock entry added; recalculating analytics");
    await loadSelected();
  } catch (error) {
    toast(error.message, true);
  }
});

$("#deleteLotButton").addEventListener("click", async () => {
  const id = $("#lotId").value;
  if (!id || !confirm("Delete this buy entry? Existing sales must remain fully matched.")) return;
  try {
    await api(`/api/lots/${id}`, { method: "DELETE" });
    $("#lotDialog").close();
    await loadSelected();
    toast("Stock entry deleted");
  } catch (error) {
    toast(error.message, true);
  }
});

$("#saleForm").addEventListener("submit", async event => {
  event.preventDefault();
  try {
    const id = $("#saleId").value;
    const dateIso = parseDateText($("#saleDateText").value);
    const payload = {
      symbol: $("#saleSymbol").value,
      sold_at: localDateTimeToIso(dateIso, $("#saleTime").value),
      quantity: $("#saleQuantity").value,
      sale_price: $("#salePrice").value,
      fees: $("#saleFees").value,
      note: $("#saleNote").value
    };
    await api(id ? `/api/sales/${id}` : `/api/portfolios/${state.selectedId}/sales`, {
      method: id ? "PUT" : "POST",
      body: JSON.stringify(payload)
    });
    $("#saleDialog").close();
    toast(id ? "Sale updated" : "Sale recorded with FIFO realization");
    await loadSelected();
  } catch (error) {
    toast(error.message, true);
  }
});

$("#deleteSaleButton").addEventListener("click", async () => {
  const id = $("#saleId").value;
  if (!id || !confirm("Delete this sale event?")) return;
  try {
    await api(`/api/sales/${id}`, { method: "DELETE" });
    $("#saleDialog").close();
    await loadSelected();
    toast("Sale deleted");
  } catch (error) {
    toast(error.message, true);
  }
});

$("#holdingsTable").addEventListener("click", async event => {
  const detail = event.target.closest(".select-stock");
  if (detail) {
    state.selectedSymbol = detail.dataset.symbol;
    renderStockAnalysis();
    $("#stockAnalysisPanel").scrollIntoView({ behavior: "smooth", block: "start" });
    return;
  }
  const sell = event.target.closest(".sell-holding");
  if (sell) {
    openSaleDialog(null, sell.dataset.symbol, sell.dataset.name);
    return;
  }
  const remove = event.target.closest(".remove-symbol");
  if (!remove) return;
  const stockDisplayName = remove.dataset.name || remove.dataset.symbol;
  if (!confirm(`Remove every ${stockDisplayName} buy entry? Sales must be deleted first.`)) return;
  try {
    await api(`/api/portfolios/${state.selectedId}/symbols/${encodeURIComponent(remove.dataset.symbol)}`, {
      method: "DELETE"
    });
    await loadSelected();
    toast(`${stockDisplayName} removed`);
  } catch (error) {
    toast(error.message, true);
  }
});

bindDatePair("#lotDateText", "#lotDatePicker");
bindDatePair("#saleDateText", "#saleDatePicker");
bindDatePair("#dividendDateText", "#dividendDatePicker");

$("#addDividendButton")?.addEventListener("click", () => state.detail && openDividendDialog());

$("#dividendForm")?.addEventListener("submit", async event => {
  event.preventDefault();
  try {
    const exDate = parseDateText($("#dividendDateText").value);
    const payload = {
      symbol: $("#dividendSymbol").value.trim().toUpperCase(),
      asset_name: $("#dividendAssetName").value.trim(),
      isin: $("#dividendIsin").value.trim().toUpperCase(),
      ex_date: exDate,
      shares: Number($("#dividendShares").value),
      dividend_per_share: Number($("#dividendPerShare").value),
      net_amount: Number($("#dividendNetAmount").value),
      tax_deducted: Number($("#dividendTaxDeducted").value || 0),
      note: $("#dividendNote").value.trim(),
    };
    const id = $("#dividendId").value;
    await api(id ? `/api/dividends/${id}` : `/api/portfolios/${state.selectedId}/dividends`, {
      method: id ? "PUT" : "POST",
      body: JSON.stringify(payload),
    });
    $("#dividendDialog").close();
    toast(id ? "Dividend updated successfully." : "Dividend recorded successfully.");
    await loadSelected();
  } catch (err) {
    toast(err.message, true);
  }
});

$("#deleteDividendButton")?.addEventListener("click", async () => {
  const id = $("#dividendId").value;
  if (!id) return;
  if (!confirm("Are you sure you want to delete this dividend payout record?")) return;
  try {
    await api(`/api/dividends/${id}`, { method: "DELETE" });
    $("#dividendDialog").close();
    toast("Dividend record deleted.");
    await loadSelected();
  } catch (err) {
    toast(err.message, true);
  }
});

$("#dividendsTableBody")?.addEventListener("click", async event => {
  const editBtn = event.target.closest(".edit-dividend-btn");
  if (editBtn) {
    const id = editBtn.dataset.dividendId;
    const div = (state.analytics?.dividends?.items || []).find(item => item.id === id);
    if (div) openDividendDialog(div);
    return;
  }
  const btn = event.target.closest(".delete-dividend-btn");
  if (!btn) return;
  const id = btn.dataset.dividendId;
  if (!id) return;
  if (!confirm("Delete this dividend payout record?")) return;
  try {
    await api(`/api/dividends/${id}`, { method: "DELETE" });
    toast("Dividend record deleted.");
    await loadSelected();
  } catch (err) {
    toast(err.message, true);
  }
});

const todayText = dateTextFromIso(localDateIso(new Date()));
$("#realizedStart").value = todayText;
$("#realizedEnd").value = todayText;

// ==================== FEEDBACK & ROADMAP SYSTEM ====================

const categoryLabel = cat => {
  switch (cat) {
    case "bug": return "🐞 Bug";
    case "feature": return "✨ Feature";
    case "strategy": return "📈 Strategy";
    case "idea": return "💡 Idea";
    case "plan": return "🗺️ Plan";
    default: return "📝 Other";
  }
};

const updateFeedbackBadge = async () => {
  try {
    const summary = await api("/api/feedback/summary/consolidated");
    const total = summary.total_count || 0;
    const badge = $("#feedbackNavBadge");
    const countBadge = $("#feedbackCountBadge");
    if (badge) {
      badge.textContent = total;
      badge.classList.toggle("hidden", total === 0);
    }
    if (countBadge) {
      countBadge.textContent = total;
    }
    // Also update alert count badge
    try {
      const alerts = await api("/api/alerts");
      const activeCount = alerts.filter(a => a.status === "active" || a.status === "triggered").length;
      const alBadge = $("#alertCountBadge");
      if (alBadge) alBadge.textContent = activeCount;
    } catch (_) {}
    return summary;
  } catch (_) {
    return null;
  }
};

const switchFeedbackTab = tabId => {
  document.querySelectorAll(".feedback-tab-button").forEach(btn => {
    btn.classList.toggle("active", btn.dataset.tab === tabId);
  });
  document.querySelectorAll(".feedback-tab-content").forEach(content => {
    content.classList.toggle("active", content.id === tabId);
  });
  if (tabId === "tab-feed") {
    loadFeedbackFeed();
  } else if (tabId === "tab-roadmap") {
    loadFeedbackRoadmap();
  } else if (tabId === "tab-alerts") {
    loadAlerts();
  }
};

const loadFeedbackFeed = async () => {
  const container = $("#feedbackFeedContainer");
  if (!container) return;
  container.innerHTML = `<div class="subtle" style="padding: 1.5rem; text-align: center;">Loading feedback records…</div>`;

  const category = $("#fbFilterCategory")?.value || "";
  const status = $("#fbFilterStatus")?.value || "";
  const search = ($("#fbSearchText")?.value || "").toLowerCase().trim();

  const params = [];
  if (category) params.push(`category=${encodeURIComponent(category)}`);
  if (status) params.push(`status=${encodeURIComponent(status)}`);
  const query = params.length > 0 ? `?${params.join("&")}` : "";

  try {
    const items = await api(`/api/feedback${query}`);
    state.feedbackFeedItems = items;
    let filtered = items;
    if (search) {
      filtered = items.filter(it =>
        (it.title && it.title.toLowerCase().includes(search)) ||
        (it.description && it.description.toLowerCase().includes(search)) ||
        (it.tags && it.tags.toLowerCase().includes(search))
      );
    }

    if (filtered.length === 0) {
      container.innerHTML = `
        <div class="subtle" style="padding: 2.5rem 1rem; text-align: center; border: 1px dashed var(--line); border-radius: 8px;">
          No feedback records match the active filters.
        </div>`;
      return;
    }

    container.innerHTML = filtered.map(item => {
      const catClass = `badge-cat-${item.category || "other"}`;
      const priClass = `badge-pri-${item.priority || "medium"}`;
      const statusVal = item.status || "open";
      const createdStr = item.created_at ? new Date(item.created_at).toLocaleString() : "";
      const hasRes = Boolean(item.resolution_note && item.resolution_note.trim());

      return `
        <div class="feedback-card" data-feedback-id="${item.id}">
          <div class="feedback-card-header">
            <div class="feedback-card-badges">
              <span class="badge-cat ${catClass}">${categoryLabel(item.category)}</span>
              <span class="badge-pri ${priClass}">${item.priority}</span>
              <select class="status-select status-${statusVal}" data-feedback-id="${item.id}">
                <option value="open" ${statusVal === "open" ? "selected" : ""}>Open</option>
                <option value="triaged" ${statusVal === "triaged" ? "selected" : ""}>Triaged</option>
                <option value="in_progress" ${statusVal === "in_progress" ? "selected" : ""}>In Progress</option>
                <option value="resolved" ${statusVal === "resolved" ? "selected" : ""}>Resolved</option>
                <option value="deferred" ${statusVal === "deferred" ? "selected" : ""}>Deferred</option>
              </select>
            </div>
            <div class="feedback-card-actions">
              <button type="button" class="icon-button fb-delete-btn" data-feedback-id="${item.id}" title="Delete record" style="font-size: 14px; color: var(--red);">🗑️</button>
            </div>
          </div>

          <h3 class="feedback-card-title">${escapeHtml(item.title)}</h3>
          <p class="feedback-card-desc">${escapeHtml(item.description)}</p>

          ${hasRes ? `
            <div class="res-note-block">
              <strong>Resolution:</strong> ${escapeHtml(item.resolution_note)}
            </div>
          ` : ""}

          <div class="feedback-card-meta">
            <span>📅 ${createdStr}</span>
            <span>📍 ${escapeHtml(item.source || "interaction")}</span>
            ${item.endpoint ? `<span>🔗 ${escapeHtml(item.endpoint)}</span>` : ""}
            ${item.tags ? `<span>🏷️ ${escapeHtml(item.tags)}</span>` : ""}
            <span class="spacer"></span>
            <button type="button" class="button button-secondary button-sm fb-note-btn" data-feedback-id="${item.id}">
              ${hasRes ? "Edit note" : "+ Resolution note"}
            </button>
          </div>
        </div>
      `;
    }).join("");
  } catch (error) {
    container.innerHTML = `<div class="subtle text-danger" style="padding: 1.5rem; text-align: center;">Failed to load feedback: ${escapeHtml(error.message)}</div>`;
  }
};

const loadFeedbackRoadmap = async () => {
  const container = $("#roadmapSectionsContainer");
  if (!container) return;
  container.innerHTML = `<div class="subtle" style="padding: 1.5rem; text-align: center;">Synthesizing roadmap…</div>`;

  try {
    const summary = await api("/api/feedback/summary/consolidated");
    state.feedbackRoadmap = summary;

    $("#rmTotalCount").textContent = summary.total_count ?? 0;
    $("#rmActiveBugs").textContent = summary.active_bugs?.length ?? 0;
    $("#rmFeatureCount").textContent = summary.feature_backlog?.length ?? 0;
    $("#rmStrategyCount").textContent = summary.strategies_and_ideas?.length ?? 0;
    $("#rmPlanCount").textContent = summary.future_plans?.length ?? 0;
    $("#rmExecSummary").textContent = summary.executive_summary || "No feedback items yet.";

    const renderColumn = (title, icon, items, emptyText) => {
      const count = items ? items.length : 0;
      const body = count === 0
        ? `<div class="subtle" style="font-size: 11px; padding: 12px; text-align: center;">${emptyText}</div>`
        : items.map(it => `
            <div class="roadmap-mini-item pri-${it.priority || "medium"}">
              <div class="roadmap-mini-header">
                <span>${escapeHtml(it.title)}</span>
                <span class="badge-pri badge-pri-${it.priority || "medium"}">${it.priority}</span>
              </div>
              <div class="roadmap-mini-desc">${escapeHtml(it.description)}</div>
            </div>
          `).join("");

      return `
        <div class="roadmap-column">
          <div class="roadmap-col-title">
            <span>${icon} ${title}</span>
            <span class="count-badge">${count}</span>
          </div>
          <div class="roadmap-items-list">
            ${body}
          </div>
        </div>
      `;
    };

    container.innerHTML = `
      ${renderColumn("Active Bugs & Fixes", "🚨", summary.active_bugs, "No open bugs recorded.")}
      ${renderColumn("Feature Backlog", "🚀", summary.feature_backlog, "No pending feature requests.")}
      ${renderColumn("Strategies & Hypotheses", "🧠", summary.strategies_and_ideas, "No active strategy models.")}
      ${renderColumn("Version Milestones & Plans", "🗺️", summary.future_plans, "No future version plans.")}
    `;
  } catch (error) {
    container.innerHTML = `<div class="subtle text-danger" style="padding: 1.5rem; text-align: center;">Failed to load roadmap: ${escapeHtml(error.message)}</div>`;
  }
};

$("#feedbackButton").addEventListener("click", () => {
  $("#feedbackDialog").showModal();
  switchFeedbackTab("tab-record");
  updateFeedbackBadge();
});

document.querySelectorAll(".feedback-tab-button").forEach(btn => {
  btn.addEventListener("click", () => switchFeedbackTab(btn.dataset.tab));
});

$("#fbFilterCategory").addEventListener("change", loadFeedbackFeed);
$("#fbFilterStatus").addEventListener("change", loadFeedbackFeed);
$("#fbSearchText").addEventListener("input", () => {
  window.clearTimeout(state.feedbackSearchTimer);
  state.feedbackSearchTimer = window.setTimeout(loadFeedbackFeed, 200);
});

$("#feedbackForm").addEventListener("submit", async event => {
  event.preventDefault();
  try {
    const payload = {
      category: $("#fbCategory").value,
      priority: $("#fbPriority").value,
      title: $("#fbTitle").value.trim(),
      description: $("#fbDescription").value.trim(),
      source: $("#fbSource").value,
      endpoint: $("#fbEndpoint").value.trim(),
      tags: $("#fbTags").value.trim()
    };
    await api("/api/feedback", {
      method: "POST",
      body: JSON.stringify(payload)
    });
    toast("Feedback recorded successfully!");
    $("#fbTitle").value = "";
    $("#fbDescription").value = "";
    $("#fbTags").value = "";
    await updateFeedbackBadge();
    switchFeedbackTab("tab-feed");
  } catch (error) {
    toast(error.message, true);
  }
});

$("#feedbackFeedContainer").addEventListener("change", async event => {
  const select = event.target.closest(".status-select");
  if (!select) return;
  const id = select.dataset.feedbackId;
  const newStatus = select.value;
  try {
    await api(`/api/feedback/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ status: newStatus })
    });
    toast(`Status updated to ${newStatus}`);
    await updateFeedbackBadge();
    await loadFeedbackFeed();
  } catch (error) {
    toast(error.message, true);
  }
});

$("#feedbackFeedContainer").addEventListener("click", async event => {
  const delBtn = event.target.closest(".fb-delete-btn");
  if (delBtn) {
    const id = delBtn.dataset.feedbackId;
    if (!confirm("Delete this feedback record?")) return;
    try {
      await api(`/api/feedback/${id}`, { method: "DELETE" });
      toast("Feedback record deleted");
      await updateFeedbackBadge();
      await loadFeedbackFeed();
    } catch (error) {
      toast(error.message, true);
    }
    return;
  }

  const noteBtn = event.target.closest(".fb-note-btn");
  if (noteBtn) {
    const id = noteBtn.dataset.feedbackId;
    const currentItem = state.feedbackFeedItems?.find(it => it.id === id);
    const currentNote = currentItem?.resolution_note || "";
    const note = prompt("Resolution note / fix details:", currentNote);
    if (note === null) return;
    try {
      await api(`/api/feedback/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ resolution_note: note.trim() })
      });
      toast("Resolution note updated");
      await loadFeedbackFeed();
    } catch (error) {
      toast(error.message, true);
    }
  }
});

$("#copyRoadmapJsonButton").addEventListener("click", async () => {
  try {
    const summary = await api("/api/feedback/summary/consolidated");
    await navigator.clipboard.writeText(JSON.stringify(summary, null, 2));
    toast("Consolidated roadmap JSON copied to clipboard!");
  } catch (error) {
    toast("Failed to copy JSON: " + error.message, true);
  }
});

// ==================== ALERTS & ACTION TRIGGERS SYSTEM ====================

const loadAlerts = async () => {
  const container = $("#alertsContainer");
  if (!container) return;
  container.innerHTML = `<div class="subtle" style="padding: 1.5rem; text-align: center;">Loading active triggers…</div>`;

  try {
    const alerts = await api("/api/alerts");
    state.alertsList = alerts;
    const activeCount = alerts.filter(a => a.status === "active" || a.status === "triggered").length;
    const badge = $("#alertCountBadge");
    if (badge) badge.textContent = activeCount;

    if (alerts.length === 0) {
      container.innerHTML = `
        <div class="subtle" style="padding: 2.5rem 1rem; text-align: center; border: 1px dashed var(--line); border-radius: 8px;">
          No action triggers or alerts configured yet. Click "+ New alert" to create one.
        </div>`;
      return;
    }

    container.innerHTML = alerts.map(al => {
      const isTrig = al.status === "triggered";
      const sevClass = `sev-${al.severity || "high"}`;
      const statusClass = `status-${al.status || "active"}`;
      const createdStr = al.created_at ? new Date(al.created_at).toLocaleDateString() : "";
      const trigStr = al.triggered_at ? new Date(al.triggered_at).toLocaleTimeString() : "";

      return `
        <div class="alert-card ${sevClass} ${statusClass}" data-alert-id="${al.id}">
          <div class="feedback-card-header">
            <div class="feedback-card-badges">
              <span class="badge-cat ${isTrig ? "badge-cat-bug" : "badge-cat-strategy"}">${al.symbol}</span>
              <span class="badge-pri badge-pri-${al.severity}">${al.severity.toUpperCase()}</span>
              <span class="badge-cat badge-cat-other">${al.trigger_type}</span>
              ${isTrig ? `<span class="alert-badge-trig">🔥 TRIGGERED</span>` : `<span class="pill">${al.status}</span>`}
            </div>
            <div class="feedback-card-actions">
              ${isTrig ? `<button type="button" class="button button-secondary button-sm al-ack-btn" data-alert-id="${al.id}">Acknowledge</button>` : ""}
              <button type="button" class="icon-button al-del-btn" data-alert-id="${al.id}" title="Delete alert" style="font-size: 14px; color: var(--red);">🗑️</button>
            </div>
          </div>

          <div style="font-size: 13px; font-weight: 700; margin: 4px 0 6px; color: var(--text);">
            Target: ₹${number(al.target_value)} ${al.secondary_value ? `(± ₹${number(al.secondary_value)})` : ""}
            ${al.last_evaluated_price != null ? `<span style="font-size: 11px; font-weight: 500; color: var(--text-dim); margin-left: 10px;">[Latest check: ₹${number(al.last_evaluated_price)}]</span>` : ""}
          </div>

          <p class="feedback-card-desc" style="margin-bottom: 6px;">
            <strong>Agreed Action:</strong> ${escapeHtml(al.action_message)}
          </p>

          <div class="feedback-card-meta">
            <span>📅 Created ${createdStr}</span>
            ${isTrig ? `<span class="text-danger font-bold">⚡ Triggered at ${trigStr}</span>` : ""}
            ${al.tags ? `<span>🏷️ ${escapeHtml(al.tags)}</span>` : ""}
          </div>
        </div>
      `;
    }).join("");
  } catch (error) {
    container.innerHTML = `<div class="subtle text-danger" style="padding: 1.5rem; text-align: center;">Failed to load alerts: ${escapeHtml(error.message)}</div>`;
  }
};

$("#toggleAlertFormButton").addEventListener("click", () => {
  const form = $("#alertForm");
  form.classList.toggle("hidden");
});

$("#cancelAlertFormButton").addEventListener("click", () => {
  $("#alertForm").classList.add("hidden");
});

$("#evaluateAlertsButton").addEventListener("click", async () => {
  try {
    toast("Evaluating active triggers against market data…");
    const results = await api("/api/alerts/evaluate", { method: "POST" });
    const triggered = results.filter(r => r.status === "triggered");
    if (triggered.length > 0) {
      toast(`⚡ ${triggered.length} alert(s) triggered!`, true);
    } else {
      toast(`Evaluated ${results.length} alert(s). None triggered.`);
    }
    await loadAlerts();
    await updateFeedbackBadge();
  } catch (error) {
    toast(error.message, true);
  }
});

$("#alertForm").addEventListener("submit", async event => {
  event.preventDefault();
  try {
    const payload = {
      symbol: $("#alSymbol").value.trim().toUpperCase(),
      trigger_type: $("#alTriggerType").value,
      target_value: parseFloat($("#alTargetValue").value),
      secondary_value: $("#alSecondaryValue").value ? parseFloat($("#alSecondaryValue").value) : null,
      severity: $("#alSeverity").value,
      action_message: $("#alActionMessage").value.trim()
    };
    await api("/api/alerts", {
      method: "POST",
      body: JSON.stringify(payload)
    });
    toast("Action trigger saved successfully!");
    $("#alertForm").reset();
    $("#alertForm").classList.add("hidden");
    await loadAlerts();
    await updateFeedbackBadge();
  } catch (error) {
    toast(error.message, true);
  }
});

$("#alertsContainer").addEventListener("click", async event => {
  const delBtn = event.target.closest(".al-del-btn");
  if (delBtn) {
    const id = delBtn.dataset.alertId;
    if (!confirm("Delete this action trigger?")) return;
    try {
      await api(`/api/alerts/${id}`, { method: "DELETE" });
      toast("Alert deleted");
      await loadAlerts();
      await updateFeedbackBadge();
    } catch (error) {
      toast(error.message, true);
    }
    return;
  }

  const ackBtn = event.target.closest(".al-ack-btn");
  if (ackBtn) {
    const id = ackBtn.dataset.alertId;
    try {
      await api(`/api/alerts/${id}`, {
        method: "PATCH",
        body: JSON.stringify({ status: "acknowledged" })
      });
      toast("Alert acknowledged");
      await loadAlerts();
      await updateFeedbackBadge();
    } catch (error) {
      toast(error.message, true);
    }
  }
});

// Initial application boot
applyTheme(state.theme);
updateFeedbackBadge();
loadPortfolios().catch(error => {
  setStatus(error.message, "error");
  toast(error.message, true);
});
