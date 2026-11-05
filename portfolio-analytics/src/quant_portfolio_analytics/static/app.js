const state = { portfolios: [], selectedId: null, detail: null, analytics: null, metricFilter: "all" };
const $ = (selector) => document.querySelector(selector);
const api = async (path, options = {}) => {
  const response = await fetch(path, { headers: { "Content-Type": "application/json", ...(options.headers || {}) }, ...options });
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try { detail = (await response.json()).detail || detail; } catch (_) { /* response was not JSON */ }
    throw new Error(detail);
  }
  return response.status === 204 ? null : response.json();
};
const setStatus = (message, kind = "") => { const node = $("#statusBanner"); node.textContent = message; node.className = `status-banner ${kind}`; };
const toast = (message, error = false) => { const node = $("#toast"); node.textContent = message; node.className = `toast show ${error ? "error" : ""}`; window.setTimeout(() => node.className = "toast", 3200); };
const number = (value, digits = 2) => value == null ? "—" : new Intl.NumberFormat(undefined, { maximumFractionDigits: digits }).format(value);
const percent = (value, digits = 1) => value == null ? "—" : new Intl.NumberFormat(undefined, { style: "percent", maximumFractionDigits: digits, signDisplay: "exceptZero" }).format(value);
const currency = (value) => value == null ? "—" : new Intl.NumberFormat(undefined, { style: "currency", currency: state.detail?.currency || "INR", notation: Math.abs(value) > 1e7 ? "compact" : "standard", maximumFractionDigits: 0 }).format(value);
const metric = (metrics, id) => metrics?.find(item => item.id === id)?.value ?? null;
const tone = (value) => value > 0 ? "positive" : value < 0 ? "negative" : "";

async function loadPortfolios(preferredId = null) {
  state.portfolios = await api("/api/portfolios");
  state.selectedId = preferredId && state.portfolios.some(p => p.id === preferredId) ? preferredId : (state.selectedId && state.portfolios.some(p => p.id === state.selectedId) ? state.selectedId : state.portfolios[0]?.id || null);
  renderPortfolioList();
  if (state.selectedId) await loadSelected(); else renderEmptyWorkspace();
}
function renderPortfolioList() {
  $("#portfolioList").innerHTML = state.portfolios.map(portfolio => `<button class="portfolio-item ${portfolio.id === state.selectedId ? "active" : ""}" data-portfolio-id="${portfolio.id}"><strong>${escapeHtml(portfolio.name)}</strong><small>${escapeHtml(portfolio.benchmark_symbol)} · ${escapeHtml(portfolio.currency)}</small></button>`).join("");
}
async function loadSelected(force = false) {
  setStatus(force ? "Refreshing Yahoo coverage and recalculating…" : "Checking compatible cache coverage and calculating…");
  $("#refreshButton").disabled = true;
  try {
    state.detail = await api(`/api/portfolios/${state.selectedId}`);
    renderHeader(); renderLots();
    state.analytics = await api(`/api/portfolios/${state.selectedId}/${force ? "refresh" : "analytics"}`, { method: force ? "POST" : "GET" });
    renderAnalytics();
    const cacheHits = state.analytics.market_data.filter(item => item.cache_status === "hit").length;
    setStatus(`Snapshot ${new Date(state.analytics.generated_at).toLocaleString()} · ${cacheHits}/${state.analytics.market_data.length} symbols served entirely from compatible cache`, "success");
  } catch (error) {
    state.analytics = null; renderAnalytics();
    setStatus(error.message, "error"); toast(error.message, true);
  } finally { $("#refreshButton").disabled = false; }
}
function renderHeader() {
  $("#portfolioTitle").textContent = state.detail.name;
  $("#portfolioMeta").textContent = `${state.detail.benchmark_symbol} benchmark · ${state.detail.currency} · ${state.detail.lots.length} dated entries`;
}
function renderEmptyWorkspace() { $("#portfolioTitle").textContent = "Create your first portfolio"; $("#portfolioMeta").textContent = "Each portfolio has its own benchmark and dated entry lots."; setStatus("No portfolio selected."); }
function renderAnalytics() {
  if (!state.analytics) { $("#summaryCards").innerHTML = ""; $("#performanceChart").innerHTML = '<div class="chart-empty">Analytics will appear after compatible market data is available.</div>'; $("#metricLedger").innerHTML = ""; $("#heuristicList").innerHTML = '<div class="empty-state">No heuristic output.</div>'; $("#holdingsTable").innerHTML = ""; $("#provenanceList").innerHTML = ""; return; }
  renderSummary(); renderChart(); renderMetrics(); renderHeuristics(); renderHoldings(); renderProvenance();
}
function renderSummary() {
  const a = state.analytics, m = a.portfolio_metrics;
  const cards = [
    ["Market value", currency(a.summary.current_value), `${a.summary.symbols} symbols / ${a.summary.lots} lots`, ""],
    ["Unrealized P&L", currency(a.summary.unrealized_pnl), percent(a.summary.unrealized_pnl_ratio), tone(a.summary.unrealized_pnl)],
    ["Annualized return", percent(metric(m, "annualized-return")), `${m.find(x => x.id === "annualized-return")?.observations || 0} observations`, tone(metric(m, "annualized-return"))],
    ["Maximum drawdown", percent(metric(m, "maximum-drawdown")), `Current ${percent(metric(m, "current-drawdown"))}`, "negative"],
    ["Sharpe ratio", number(metric(m, "sharpe-ratio")), `Rf ${percent(a.parameters.risk_free_rate)}`, ""],
    ["Benchmark beta", number(metric(m, "beta")), `R² ${percent(metric(m, "regression-r-squared"))}`, ""]
  ];
  $("#summaryCards").innerHTML = cards.map(([label,value,detail,klass]) => `<article class="summary-card"><div class="summary-label">${label}</div><div class="summary-value ${klass}">${value}</div><div class="summary-detail">${detail}</div></article>`).join("");
}
function renderChart() {
  const data = state.analytics.timeseries;
  if (!data.length) { $("#performanceChart").innerHTML = '<div class="chart-empty">Not enough aligned observations.</div>'; return; }
  const width = 1000, height = 280, pad = { l: 45, r: 12, t: 12, b: 28 };
  const values = data.flatMap(d => [d.portfolio_growth, d.benchmark_growth]); const min = Math.min(...values), max = Math.max(...values); const span = max - min || 1;
  const x = i => pad.l + i * (width - pad.l - pad.r) / Math.max(1, data.length - 1); const y = v => pad.t + (max - v) * (height - pad.t - pad.b) / span;
  const points = key => data.map((d,i) => `${x(i).toFixed(1)},${y(d[key]).toFixed(1)}`).join(" ");
  const grid = Array.from({length:5},(_,i) => { const v = min + span * i / 4; const yy = y(v); return `<line class="chart-grid" x1="${pad.l}" x2="${width-pad.r}" y1="${yy}" y2="${yy}"/><text class="chart-label" x="4" y="${yy+3}">${v.toFixed(2)}×</text>`; }).join("");
  const first = data[0].date, last = data[data.length-1].date;
  $("#performanceChart").innerHTML = `<svg viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" role="img"><g>${grid}</g><polyline class="chart-line-benchmark" points="${points("benchmark_growth")}"/><polyline class="chart-line-portfolio" points="${points("portfolio_growth")}"/><text class="chart-label" x="${pad.l}" y="${height-6}">${first}</text><text class="chart-label" text-anchor="end" x="${width-pad.r}" y="${height-6}">${last}</text></svg>`;
}
function renderMetrics() {
  const metrics = state.analytics.portfolio_metrics.filter(item => state.metricFilter === "all" || item.category === state.metricFilter);
  $("#metricCount").textContent = `${state.analytics.portfolio_metrics.length} methods`;
  $("#metricLedger").innerHTML = metrics.map(item => `<div class="metric-row"><div><div class="metric-name">${escapeHtml(item.label)}</div><div class="metric-method">${item.category.toUpperCase()} · ${escapeHtml(item.method)} · n=${item.observations}</div></div><div class="metric-value ${item.value == null ? "metric-warning" : ""}" title="${escapeHtml(item.warning || "")}">${formatMetric(item)}</div></div>`).join("");
}
function formatMetric(item) { if (item.value == null) return "n/a"; return item.unit === "ratio" ? percent(item.value) : number(item.value); }
function renderHeuristics() {
  const items = state.analytics.heuristics;
  $("#heuristicList").innerHTML = items.length ? items.map(item => `<article class="heuristic-card"><strong>${escapeHtml(item.subject)} · ${escapeHtml(item.id)}</strong><p>${escapeHtml(item.message)}</p><div class="heuristic-rule">${escapeHtml(item.rule)}</div></article>`).join("") : '<div class="empty-state">No configured investigation rule fired. This is not an all-clear signal.</div>';
}
function renderHoldings() {
  $("#holdingsTable").innerHTML = state.analytics.holdings.map(item => `<tr><td class="symbol-cell"><strong>${escapeHtml(item.symbol)}</strong><small>${item.lot_count} lot${item.lot_count === 1 ? "" : "s"} · avg ${currency(item.average_entry_price)}</small></td><td class="number">${percent(item.weight)}</td><td class="number">${currency(item.market_value)}</td><td class="number ${tone(item.unrealized_pnl)}">${currency(item.unrealized_pnl)}<br><small>${percent(item.unrealized_pnl_ratio)}</small></td><td class="number ${tone(metric(item.metrics,"annualized-return"))}">${percent(metric(item.metrics,"annualized-return"))}</td><td class="number">${percent(metric(item.metrics,"annualized-volatility"))}</td><td class="number">${number(metric(item.metrics,"beta"))}</td><td class="number ${tone(metric(item.metrics,"jensen-alpha"))}">${percent(metric(item.metrics,"jensen-alpha"))}</td><td><button class="text-button remove-symbol" data-symbol="${escapeHtml(item.symbol)}">Remove stock</button></td></tr>`).join("");
}
function renderLots() {
  $("#lotCount").textContent = `${state.detail.lots.length} lots`;
  $("#lotsTable").innerHTML = state.detail.lots.length ? state.detail.lots.map(lot => `<div class="lot-row"><div><div class="lot-title">${escapeHtml(lot.symbol)} · ${number(lot.quantity, 6)} @ ${currency(Number(lot.entry_price))}</div><div class="lot-meta">${lot.entry_date} · fees ${currency(Number(lot.fees))}${lot.note ? ` · ${escapeHtml(lot.note)}` : ""}</div></div><button class="edit-lot" data-lot-id="${lot.id}">Edit</button></div>`).join("") : '<div class="empty-state">Add an entry lot to begin.</div>';
}
function renderProvenance() {
  $("#provenanceList").innerHTML = state.analytics.market_data.map(item => `<div class="provenance-row"><div><div class="lot-title">${escapeHtml(item.symbol)}</div><div class="provenance-meta">${item.available_start} → ${item.available_end} · ${escapeHtml(item.source)}</div></div><span class="cache-badge">${escapeHtml(item.cache_status)}${item.downloaded_rows ? ` +${item.downloaded_rows}` : ""}</span></div>`).join("");
  $("#warningList").innerHTML = state.analytics.warnings.map(warning => `<div>⚠ ${escapeHtml(warning)}</div>`).join("");
}
function openPortfolioDialog(edit = false) {
  const current = edit ? state.detail : null; $("#portfolioDialogTitle").textContent = edit ? "Portfolio settings" : "New portfolio"; $("#portfolioId").value = current?.id || ""; $("#portfolioName").value = current?.name || ""; $("#portfolioBenchmark").value = current?.benchmark_symbol || "^NSEI"; $("#portfolioCurrency").value = current?.currency || "INR"; $("#portfolioDescription").value = current?.description || ""; $("#deletePortfolioButton").classList.toggle("hidden", !edit); $("#portfolioDialog").showModal();
}
function openLotDialog(lotId = null) {
  const lot = lotId ? state.detail.lots.find(item => item.id === lotId) : null; $("#lotDialogTitle").textContent = lot ? "Edit dated lot" : "Add dated lot"; $("#lotId").value = lot?.id || ""; $("#lotSymbol").value = lot?.symbol || ""; $("#lotDate").value = lot?.entry_date || new Date().toISOString().slice(0,10); $("#lotQuantity").value = lot?.quantity || ""; $("#lotPrice").value = lot?.entry_price || ""; $("#lotFees").value = lot?.fees || "0"; $("#lotNote").value = lot?.note || ""; $("#deleteLotButton").classList.toggle("hidden", !lot); $("#lotDialog").showModal();
}
function escapeHtml(value) { const node = document.createElement("div"); node.textContent = String(value ?? ""); return node.innerHTML; }

$("#portfolioList").addEventListener("click", async event => { const button = event.target.closest("[data-portfolio-id]"); if (!button) return; state.selectedId = button.dataset.portfolioId; renderPortfolioList(); await loadSelected(); });
$("#newPortfolioButton").addEventListener("click", () => openPortfolioDialog(false));
$("#editPortfolioButton").addEventListener("click", () => state.detail && openPortfolioDialog(true));
$("#refreshButton").addEventListener("click", () => state.selectedId && loadSelected(true));
$("#addLotButton").addEventListener("click", () => state.detail && openLotDialog());
document.addEventListener("click", event => { const close = event.target.closest(".close-dialog"); if (close) close.closest("dialog").close(); const edit = event.target.closest(".edit-lot"); if (edit) openLotDialog(edit.dataset.lotId); });
document.querySelectorAll("[data-metric-filter]").forEach(button => button.addEventListener("click", () => { state.metricFilter = button.dataset.metricFilter; document.querySelectorAll("[data-metric-filter]").forEach(tab => tab.classList.toggle("active", tab === button)); renderMetrics(); }));
$("#portfolioForm").addEventListener("submit", async event => { event.preventDefault(); const id = $("#portfolioId").value; const payload = { name: $("#portfolioName").value, benchmark_symbol: $("#portfolioBenchmark").value, currency: $("#portfolioCurrency").value, description: $("#portfolioDescription").value }; try { const result = await api(id ? `/api/portfolios/${id}` : "/api/portfolios", { method: id ? "PUT" : "POST", body: JSON.stringify(payload) }); $("#portfolioDialog").close(); toast(id ? "Portfolio updated" : "Portfolio created"); await loadPortfolios(result.id); } catch(error) { toast(error.message, true); } });
$("#deletePortfolioButton").addEventListener("click", async () => { const id = $("#portfolioId").value; if (!id || !confirm("Delete this portfolio and all its entry lots? Cached market data remains reusable.")) return; try { await api(`/api/portfolios/${id}`, { method: "DELETE" }); $("#portfolioDialog").close(); state.selectedId = null; await loadPortfolios(); toast("Portfolio deleted"); } catch(error) { toast(error.message, true); } });
$("#lotForm").addEventListener("submit", async event => { event.preventDefault(); const id = $("#lotId").value; const payload = { symbol: $("#lotSymbol").value, entry_date: $("#lotDate").value, quantity: $("#lotQuantity").value, entry_price: $("#lotPrice").value, fees: $("#lotFees").value, note: $("#lotNote").value }; try { await api(id ? `/api/lots/${id}` : `/api/portfolios/${state.selectedId}/lots`, { method: id ? "PUT" : "POST", body: JSON.stringify(payload) }); $("#lotDialog").close(); toast(id ? "Entry updated" : "Entry added; cache will be checked on analysis"); await loadSelected(); } catch(error) { toast(error.message, true); } });
$("#deleteLotButton").addEventListener("click", async () => { const id = $("#lotId").value; if (!id || !confirm("Delete this dated entry?")) return; try { await api(`/api/lots/${id}`, { method: "DELETE" }); $("#lotDialog").close(); await loadSelected(); toast("Entry deleted"); } catch(error) { toast(error.message, true); } });
$("#holdingsTable").addEventListener("click", async event => { const button = event.target.closest(".remove-symbol"); if (!button || !confirm(`Remove every ${button.dataset.symbol} entry from this portfolio?`)) return; try { await api(`/api/portfolios/${state.selectedId}/symbols/${encodeURIComponent(button.dataset.symbol)}`, { method: "DELETE" }); await loadSelected(); toast(`${button.dataset.symbol} removed`); } catch(error) { toast(error.message, true); } });

loadPortfolios().catch(error => { setStatus(error.message, "error"); toast(error.message, true); });
