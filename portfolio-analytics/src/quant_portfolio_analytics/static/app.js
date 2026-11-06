const state = {
  portfolios: [], selectedId: null, selectedSymbol: null, detail: null,
  analytics: null, metricFilter: "all", realizedPeriod: "all", loadGeneration: 0
};
const $ = selector => document.querySelector(selector);
const api = async (path, options = {}) => {
  const response = await fetch(path, { headers: { "Content-Type": "application/json", ...(options.headers || {}) }, ...options });
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try { detail = (await response.json()).detail || detail; } catch (_) { /* non-JSON response */ }
    throw new Error(detail);
  }
  return response.status === 204 ? null : response.json();
};
const setStatus = (message, kind = "") => { const node = $("#statusBanner"); node.textContent = message; node.className = `status-banner ${kind}`; };
const toast = (message, error = false) => { const node = $("#toast"); node.textContent = message; node.className = `toast show ${error ? "error" : ""}`; window.setTimeout(() => node.className = "toast", 3600); };
const number = (value, digits = 2) => value == null ? "—" : new Intl.NumberFormat(undefined, { maximumFractionDigits: digits }).format(value);
const percent = (value, digits = 1) => value == null ? "—" : new Intl.NumberFormat(undefined, { style: "percent", maximumFractionDigits: digits, signDisplay: "exceptZero" }).format(value);
const currency = value => value == null ? "—" : new Intl.NumberFormat(undefined, { style: "currency", currency: state.detail?.currency || "INR", notation: Math.abs(value) > 1e7 ? "compact" : "standard", maximumFractionDigits: 0 }).format(value);
const metric = (metrics, id) => metrics?.find(item => item.id === id)?.value ?? null;
const tone = value => value > 0 ? "positive" : value < 0 ? "negative" : "";
const pad = value => String(value).padStart(2, "0");
const localDateIso = value => `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(value.getDate())}`;
const formatDate = value => {
  if (!value) return "—";
  const datePart = String(value).slice(0, 10); const [year, month, day] = datePart.split("-");
  return year && month && day ? `${day}/${month}/${year}` : String(value);
};
const formatShortDate = value => { const full = formatDate(value); return full === "—" ? full : `${full.slice(0, 6)}${full.slice(-2)}`; };
const formatDateTime = value => value ? new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" }).format(new Date(value)) : "—";
const parseDateText = text => {
  const match = String(text).trim().match(/^(\d{1,2})[\/-](\d{1,2})[\/-](\d{2}|\d{4})$/);
  if (!match) throw new Error("Use date format DD/MM/YYYY");
  let year = Number(match[3]); if (year < 100) year += year >= 70 ? 1900 : 2000;
  const month = Number(match[2]), day = Number(match[1]); const value = new Date(year, month - 1, day);
  if (value.getFullYear() !== year || value.getMonth() !== month - 1 || value.getDate() !== day) throw new Error("Enter a valid date");
  return `${year}-${pad(month)}-${pad(day)}`;
};
const dateTextFromIso = value => formatDate(String(value).slice(0, 10));
const localDateTimeToIso = (dateIso, time) => new Date(`${dateIso}T${time}:00`).toISOString();
const escapeHtml = value => { const node = document.createElement("div"); node.textContent = String(value ?? ""); return node.innerHTML; };

async function loadPortfolios(preferredId = null) {
  state.portfolios = await api("/api/portfolios");
  state.selectedId = preferredId && state.portfolios.some(p => p.id === preferredId) ? preferredId : (state.selectedId && state.portfolios.some(p => p.id === state.selectedId) ? state.selectedId : state.portfolios[0]?.id || null);
  renderPortfolioList();
  if (state.selectedId) await loadSelected(); else renderEmptyWorkspace();
}
function renderPortfolioList() {
  $("#portfolioList").innerHTML = state.portfolios.map(portfolio => `<button class="portfolio-item ${portfolio.id === state.selectedId ? "active" : ""}" data-portfolio-id="${portfolio.id}"><strong>${escapeHtml(portfolio.name)}</strong><small>${escapeHtml(portfolio.benchmark_symbol)} · ${escapeHtml(portfolio.currency)}</small></button>`).join("");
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
  const portfolioId = state.selectedId; const generation = ++state.loadGeneration;
  setStatus(force ? "Refreshing market coverage in the background…" : "Loading portfolio; analytics will arrive when ready…");
  $("#refreshButton").disabled = true;
  try {
    const detail = await api(`/api/portfolios/${portfolioId}`);
    if (generation !== state.loadGeneration || portfolioId !== state.selectedId) return;
    state.detail = detail; state.analytics = null;
    renderHeader(); renderLots(); renderSales(); renderAnalytics();
    const analytics = await api(analysisPath(force), { method: force ? "POST" : "GET" });
    if (generation !== state.loadGeneration || portfolioId !== state.selectedId) return;
    state.analytics = analytics;
    if (!state.selectedSymbol || !analytics.holdings.some(item => item.symbol === state.selectedSymbol)) state.selectedSymbol = analytics.holdings[0]?.symbol || null;
    renderAnalytics();
    const hits = analytics.market_data.filter(item => item.cache_status === "hit").length;
    const failed = analytics.market_data.filter(item => item.cache_status === "error").length;
    const qualifier = failed ? ` · ${failed} unavailable symbol${failed === 1 ? "" : "s"}; partial values shown` : "";
    setStatus(`Snapshot ${formatDateTime(analytics.generated_at)} · ${hits}/${analytics.market_data.length} cache hits${qualifier}`, failed ? "warning" : "success");
  } catch (error) {
    if (generation !== state.loadGeneration) return;
    state.analytics = null; renderAnalytics(); setStatus(error.message, "error"); toast(error.message, true);
  } finally { if (generation === state.loadGeneration) $("#refreshButton").disabled = false; }
}
function renderHeader() {
  $("#portfolioTitle").textContent = state.detail.name;
  $("#portfolioMeta").textContent = `${state.detail.benchmark_symbol} benchmark · ${state.detail.currency} · ${state.detail.lots.length} buys · ${state.detail.sales.length} sales`;
}
function renderEmptyWorkspace() { $("#portfolioTitle").textContent = "Create your first portfolio"; $("#portfolioMeta").textContent = "Each portfolio has its own benchmark and transaction ledger."; setStatus("No portfolio selected."); }
function renderAnalytics() {
  if (!state.analytics) {
    $("#summaryCards").innerHTML = ""; $("#performanceChart").innerHTML = '<div class="chart-empty">Analytics are calculating or compatible market data are unavailable.</div>';
    $("#metricLedger").innerHTML = ""; $("#heuristicList").innerHTML = '<div class="empty-state">No heuristic output.</div>'; $("#holdingsTable").innerHTML = ""; $("#provenanceList").innerHTML = "";
    $("#stockAnalysisSummary").innerHTML = ""; $("#stockMetricLedger").innerHTML = ""; $("#stockSelector").innerHTML = ""; $("#realizedSummary").innerHTML = ""; return;
  }
  renderSummary(); renderChart(); renderMetrics(); renderHeuristics(); renderHoldings(); renderStockAnalysis(); renderRealized(); renderProvenance(); renderSales();
}
function renderSummary() {
  const a = state.analytics, m = a.portfolio_metrics; const partial = a.summary.partial_valuation;
  const cards = [
    [partial ? "Known market value" : "Market value", currency(a.summary.current_value), `${a.summary.valued_symbols}/${a.summary.symbols} open symbols valued`, ""],
    ["Unrealized P&L", currency(a.summary.unrealized_pnl), partial ? `${currency(a.summary.unavailable_cost_basis)} cost awaiting prices` : percent(a.summary.unrealized_pnl_ratio), tone(a.summary.unrealized_pnl)],
    ["Realized P&L", currency(a.summary.realized_pnl), `${a.summary.sales} sale event${a.summary.sales === 1 ? "" : "s"} · FIFO`, tone(a.summary.realized_pnl)],
    ["Annualized return", percent(metric(m, "annualized-return")), `${m.find(x => x.id === "annualized-return")?.observations || 0} observations`, tone(metric(m, "annualized-return"))],
    ["Maximum drawdown", percent(metric(m, "maximum-drawdown")), `Current ${percent(metric(m, "current-drawdown"))}`, "negative"],
    ["Benchmark beta", number(metric(m, "beta")), a.benchmark.available ? `R² ${percent(metric(m, "regression-r-squared"))}` : "Benchmark unavailable", ""]
  ];
  $("#summaryCards").innerHTML = cards.map(([label, value, detail, klass]) => `<article class="summary-card"><div class="summary-label">${label}</div><div class="summary-value ${klass}">${value}</div><div class="summary-detail">${detail}</div></article>`).join("");
}
function renderChart() {
  const data = state.analytics.timeseries; if (!data.length) { $("#performanceChart").innerHTML = '<div class="chart-empty">Not enough observations.</div>'; return; }
  const width = 1000, height = 280, padBox = { l: 45, r: 12, t: 12, b: 28 };
  const values = data.flatMap(d => [d.portfolio_growth, d.benchmark_growth].filter(value => value != null)); const min = Math.min(...values), max = Math.max(...values), span = max - min || 1;
  const x = i => padBox.l + i * (width - padBox.l - padBox.r) / Math.max(1, data.length - 1); const y = value => padBox.t + (max - value) * (height - padBox.t - padBox.b) / span;
  const points = key => data.filter(d => d[key] != null).map((d, i) => `${x(i).toFixed(1)},${y(d[key]).toFixed(1)}`).join(" ");
  const grid = Array.from({ length: 5 }, (_, i) => { const value = min + span * i / 4, yy = y(value); return `<line class="chart-grid" x1="${padBox.l}" x2="${width - padBox.r}" y1="${yy}" y2="${yy}"/><text class="chart-label" x="4" y="${yy + 3}">${value.toFixed(2)}×</text>`; }).join("");
  const benchmarkLine = state.analytics.benchmark.available ? `<polyline class="chart-line-benchmark" points="${points("benchmark_growth")}"/>` : "";
  $("#performanceChart").innerHTML = `<svg viewBox="0 0 ${width} ${height}" preserveAspectRatio="none" role="img"><g>${grid}</g>${benchmarkLine}<polyline class="chart-line-portfolio" points="${points("portfolio_growth")}"/><text class="chart-label" x="${padBox.l}" y="${height - 6}">${formatShortDate(data[0].date)}</text><text class="chart-label" text-anchor="end" x="${width - padBox.r}" y="${height - 6}">${formatShortDate(data[data.length - 1].date)}</text></svg>`;
}
function renderMetrics() {
  const metrics = state.analytics.portfolio_metrics.filter(item => state.metricFilter === "all" || item.category === state.metricFilter);
  $("#metricCount").textContent = `${state.analytics.portfolio_metrics.length} methods`;
  $("#metricLedger").innerHTML = metrics.map(metricRow).join("");
}
function metricRow(item) { return `<div class="metric-row"><div><div class="metric-name">${escapeHtml(item.label)}</div><div class="metric-method">${item.category.toUpperCase()} · ${escapeHtml(item.method)} · n=${item.observations}</div></div><div class="metric-value ${item.value == null ? "metric-warning" : ""}" title="${escapeHtml(item.warning || "")}">${formatMetric(item)}</div></div>`; }
function formatMetric(item) { if (item.value == null) return "n/a"; return item.unit === "ratio" ? percent(item.value) : number(item.value); }
function renderHeuristics() {
  const items = state.analytics.heuristics;
  $("#heuristicList").innerHTML = items.length ? items.map(item => `<article class="heuristic-card"><strong>${escapeHtml(item.subject)} · ${escapeHtml(item.id)}</strong><p>${escapeHtml(item.message)}</p><div class="heuristic-rule">${escapeHtml(item.rule)}</div></article>`).join("") : '<div class="empty-state">No configured investigation rule fired. This is not an all-clear signal.</div>';
}
function renderHoldings() {
  $("#holdingsTable").innerHTML = state.analytics.holdings.map(item => {
    const unavailable = item.status === "unavailable"; const name = item.asset_name ? `<small>${escapeHtml(item.asset_name)}</small>` : "";
    return `<tr class="${unavailable ? "unavailable-row" : ""}"><td class="symbol-cell"><strong>${escapeHtml(item.symbol)}</strong>${name}<small>${item.lot_count} buy${item.lot_count === 1 ? "" : "s"} · ${item.sale_count} sale${item.sale_count === 1 ? "" : "s"}</small></td><td class="number">${number(item.quantity, 6)}</td><td class="number">${percent(item.weight)}</td><td class="number">${currency(item.market_value)}</td><td class="number ${tone(item.unrealized_pnl)}">${currency(item.unrealized_pnl)}<br><small>${percent(item.unrealized_pnl_ratio)}</small></td><td class="number ${tone(item.realized_pnl)}">${currency(item.realized_pnl)}</td><td class="number ${tone(metric(item.metrics, "annualized-return"))}">${percent(metric(item.metrics, "annualized-return"))}</td><td class="number">${number(metric(item.metrics, "beta"))}</td><td class="holding-actions"><button class="text-button select-stock" data-symbol="${escapeHtml(item.symbol)}">Details</button>${item.quantity > 0 ? `<button class="text-button sell-holding" data-symbol="${escapeHtml(item.symbol)}">Sell</button>` : ""}<button class="text-button remove-symbol" data-symbol="${escapeHtml(item.symbol)}">Remove</button></td></tr>${unavailable ? `<tr class="holding-error"><td colspan="9">⚠ ${escapeHtml(item.market_data_error || "Market data unavailable")}</td></tr>` : ""}`;
  }).join("");
}
function renderStockAnalysis() {
  const holdings = state.analytics.holdings; if (!holdings.length) return;
  const selected = holdings.find(item => item.symbol === state.selectedSymbol) || holdings[0]; state.selectedSymbol = selected.symbol;
  $("#stockSelector").innerHTML = holdings.map(item => `<button class="stock-chip ${item.symbol === selected.symbol ? "active" : ""}" data-stock-symbol="${escapeHtml(item.symbol)}">${escapeHtml(item.symbol)}</button>`).join("");
  $("#stockAnalysisTitle").textContent = selected.asset_name ? `${selected.asset_name} · ${selected.symbol}` : selected.symbol;
  $("#stockAnalysisSummary").innerHTML = `<div><span>Status</span><strong>${escapeHtml(selected.status)}</strong></div><div><span>Open units</span><strong>${number(selected.quantity, 6)}</strong></div><div><span>FIFO average</span><strong>${currency(selected.average_entry_price)}</strong></div><div><span>Latest price</span><strong>${currency(selected.latest_price)}</strong></div><div><span>Unrealized</span><strong class="${tone(selected.unrealized_pnl)}">${currency(selected.unrealized_pnl)}</strong></div><div><span>Realized</span><strong class="${tone(selected.realized_pnl)}">${currency(selected.realized_pnl)}</strong></div>`;
  $("#stockMetricLedger").innerHTML = selected.metrics.length ? selected.metrics.map(metricRow).join("") : `<div class="empty-state wide">${escapeHtml(selected.market_data_error || "No stock metrics are available.")}</div>`;
}
function renderRealized() {
  const selected = state.analytics.realized.selected;
  $("#realizedSummary").innerHTML = `<article><span>${escapeHtml(selected.label)}</span><strong class="${tone(selected.realized_pnl)}">${currency(selected.realized_pnl)}</strong><small>${selected.start ? `${formatDate(selected.start)} – ${formatDate(selected.end)}` : "Entire sale history"}</small></article><article><span>Net proceeds</span><strong>${currency(selected.net_proceeds)}</strong><small>${selected.sale_count} sale event${selected.sale_count === 1 ? "" : "s"}</small></article><article><span>Matched FIFO cost</span><strong>${currency(selected.cost_basis)}</strong><small>${number(selected.quantity, 6)} units sold</small></article><article><span>Return on matched cost</span><strong class="${tone(selected.realized_pnl_ratio)}">${percent(selected.realized_pnl_ratio)}</strong><small>Not a tax calculation</small></article>`;
}
function renderLots() {
  if (!state.detail) return; $("#lotCount").textContent = `${state.detail.lots.length} buys`;
  $("#lotsTable").innerHTML = state.detail.lots.length ? state.detail.lots.map(lot => `<div class="lot-row"><div><div class="lot-title">${escapeHtml(lot.asset_name || lot.symbol)} · ${number(lot.quantity, 6)} @ ${currency(Number(lot.entry_price))}</div><div class="lot-meta">${escapeHtml(lot.symbol)} · ${formatDate(lot.entry_date)} · fees ${currency(Number(lot.fees))}</div>${lot.note ? `<div class="transaction-note">${escapeHtml(lot.note)}</div>` : ""}</div><button class="edit-lot" data-lot-id="${lot.id}">Edit</button></div>`).join("") : '<div class="empty-state">Add a stock entry to begin.</div>';
}
function renderSales() {
  if (!state.detail) return; $("#saleCount").textContent = `${state.detail.sales.length} sales`; const realized = state.analytics?.realized?.all_time?.events || [];
  $("#salesTable").innerHTML = state.detail.sales.length ? [...state.detail.sales].reverse().map(sale => { const result = realized.find(item => item.id === sale.id); return `<div class="lot-row"><div><div class="lot-title">${escapeHtml(sale.symbol)} · ${number(sale.quantity, 6)} @ ${currency(Number(sale.sale_price))}</div><div class="lot-meta">${formatDateTime(sale.sold_at)} · fees ${currency(Number(sale.fees))}${result ? ` · FIFO P&L <span class="${tone(result.realized_pnl)}">${currency(result.realized_pnl)}</span>` : ""}</div>${sale.note ? `<div class="transaction-note">${escapeHtml(sale.note)}</div>` : ""}</div><button class="edit-sale" data-sale-id="${sale.id}">Edit</button></div>`; }).join("") : '<div class="empty-state">No sale events recorded.</div>';
}
function renderProvenance() {
  $("#provenanceList").innerHTML = state.analytics.market_data.map(item => `<div class="provenance-row ${item.cache_status === "error" ? "provenance-error" : ""}"><div><div class="lot-title">${escapeHtml(item.symbol)}</div><div class="provenance-meta">${item.available_start ? `${formatDate(item.available_start)} → ${formatDate(item.available_end)} · ` : ""}${escapeHtml(item.source)}${item.error ? ` · ${escapeHtml(item.error)}` : ""}</div></div><span class="cache-badge">${escapeHtml(item.cache_status)}${item.downloaded_rows ? ` +${item.downloaded_rows}` : ""}</span></div>`).join("");
  $("#warningList").innerHTML = state.analytics.warnings.map(warning => `<div>⚠ ${escapeHtml(warning)}</div>`).join("");
}
function openPortfolioDialog(edit = false) {
  const current = edit ? state.detail : null; $("#portfolioDialogTitle").textContent = edit ? "Portfolio settings" : "New portfolio"; $("#portfolioId").value = current?.id || ""; $("#portfolioName").value = current?.name || ""; $("#portfolioBenchmark").value = current?.benchmark_symbol || "^NSEI"; $("#portfolioCurrency").value = current?.currency || "INR"; $("#portfolioDescription").value = current?.description || ""; $("#deletePortfolioButton").classList.toggle("hidden", !edit); $("#portfolioDialog").showModal();
}
function setDateInputs(textSelector, pickerSelector, iso) { $(textSelector).value = dateTextFromIso(iso); $(pickerSelector).value = iso; }
function openLotDialog(lotId = null) {
  const lot = lotId ? state.detail.lots.find(item => item.id === lotId) : null; const dateIso = lot?.entry_date || localDateIso(new Date());
  $("#lotDialogTitle").textContent = lot ? "Edit buy entry" : "Add stock / average"; $("#lotId").value = lot?.id || ""; $("#lotAssetName").value = lot?.asset_name || ""; $("#lotSymbol").value = lot?.symbol || ""; setDateInputs("#lotDateText", "#lotDatePicker", dateIso); $("#lotQuantity").value = lot?.quantity || ""; $("#lotPrice").value = lot?.entry_price || ""; $("#lotFees").value = lot?.fees || "0"; $("#lotNote").value = lot?.note || ""; $("#deleteLotButton").classList.toggle("hidden", !lot); $("#lotDialog").showModal();
}
function openSaleDialog(saleId = null, symbol = null) {
  const sale = saleId ? state.detail.sales.find(item => item.id === saleId) : null; const instant = sale ? new Date(sale.sold_at) : new Date(); const dateIso = localDateIso(instant);
  $("#saleDialogTitle").textContent = sale ? "Edit sale" : "Record partial / full sale"; $("#saleId").value = sale?.id || ""; $("#saleSymbol").value = sale?.symbol || symbol || ""; setDateInputs("#saleDateText", "#saleDatePicker", dateIso); $("#saleTime").value = `${pad(instant.getHours())}:${pad(instant.getMinutes())}`; $("#saleQuantity").value = sale?.quantity || ""; $("#salePrice").value = sale?.sale_price || ""; $("#saleFees").value = sale?.fees || "0"; $("#saleNote").value = sale?.note || ""; $("#deleteSaleButton").classList.toggle("hidden", !sale); $("#saleDialog").showModal();
}
function bindDatePair(textSelector, pickerSelector) {
  $(pickerSelector).addEventListener("change", () => { if ($(pickerSelector).value) $(textSelector).value = dateTextFromIso($(pickerSelector).value); });
  $(textSelector).addEventListener("change", () => { try { $(pickerSelector).value = parseDateText($(textSelector).value); } catch (_) { /* form submit reports the error */ } });
}

$("#portfolioList").addEventListener("click", async event => { const button = event.target.closest("[data-portfolio-id]"); if (!button) return; state.selectedId = button.dataset.portfolioId; state.selectedSymbol = null; renderPortfolioList(); await loadSelected(); });
$("#newPortfolioButton").addEventListener("click", () => openPortfolioDialog(false));
$("#editPortfolioButton").addEventListener("click", () => state.detail && openPortfolioDialog(true));
$("#refreshButton").addEventListener("click", () => state.selectedId && loadSelected(true));
$("#addLotButton").addEventListener("click", () => state.detail && openLotDialog());
document.addEventListener("click", event => { const close = event.target.closest(".close-dialog"); if (close) close.closest("dialog").close(); const editLot = event.target.closest(".edit-lot"); if (editLot) openLotDialog(editLot.dataset.lotId); const editSale = event.target.closest(".edit-sale"); if (editSale) openSaleDialog(editSale.dataset.saleId); });
document.querySelectorAll("[data-metric-filter]").forEach(button => button.addEventListener("click", () => { state.metricFilter = button.dataset.metricFilter; document.querySelectorAll("[data-metric-filter]").forEach(tab => tab.classList.toggle("active", tab === button)); renderMetrics(); }));
$("#stockSelector").addEventListener("click", event => { const button = event.target.closest("[data-stock-symbol]"); if (!button) return; state.selectedSymbol = button.dataset.stockSymbol; renderStockAnalysis(); });
$("#realizedPeriod").addEventListener("change", async event => { state.realizedPeriod = event.target.value; $("#customPeriod").classList.toggle("hidden", state.realizedPeriod !== "custom"); if (state.realizedPeriod !== "custom") await loadSelected(); });
$("#applyRealizedPeriod").addEventListener("click", () => loadSelected());
$("#portfolioForm").addEventListener("submit", async event => { event.preventDefault(); const id = $("#portfolioId").value; const payload = { name: $("#portfolioName").value, benchmark_symbol: $("#portfolioBenchmark").value, currency: $("#portfolioCurrency").value, description: $("#portfolioDescription").value }; try { const result = await api(id ? `/api/portfolios/${id}` : "/api/portfolios", { method: id ? "PUT" : "POST", body: JSON.stringify(payload) }); $("#portfolioDialog").close(); toast(id ? "Portfolio updated" : "Portfolio created"); await loadPortfolios(result.id); } catch (error) { toast(error.message, true); } });
$("#deletePortfolioButton").addEventListener("click", async () => { const id = $("#portfolioId").value; if (!id || !confirm("Delete this portfolio and its buy/sale ledger? Cached market data remains reusable.")) return; try { await api(`/api/portfolios/${id}`, { method: "DELETE" }); $("#portfolioDialog").close(); state.selectedId = null; await loadPortfolios(); toast("Portfolio deleted"); } catch (error) { toast(error.message, true); } });
$("#lotForm").addEventListener("submit", async event => { event.preventDefault(); try { const id = $("#lotId").value; const payload = { symbol: $("#lotSymbol").value, asset_name: $("#lotAssetName").value, entry_date: parseDateText($("#lotDateText").value), quantity: $("#lotQuantity").value, entry_price: $("#lotPrice").value, fees: $("#lotFees").value, note: $("#lotNote").value }; await api(id ? `/api/lots/${id}` : `/api/portfolios/${state.selectedId}/lots`, { method: id ? "PUT" : "POST", body: JSON.stringify(payload) }); $("#lotDialog").close(); toast(id ? "Buy entry updated" : "Stock entry added; analytics are recalculating"); await loadSelected(); } catch (error) { toast(error.message, true); } });
$("#deleteLotButton").addEventListener("click", async () => { const id = $("#lotId").value; if (!id || !confirm("Delete this buy entry? Existing sales must remain fully matched.")) return; try { await api(`/api/lots/${id}`, { method: "DELETE" }); $("#lotDialog").close(); await loadSelected(); toast("Buy entry deleted"); } catch (error) { toast(error.message, true); } });
$("#saleForm").addEventListener("submit", async event => { event.preventDefault(); try { const id = $("#saleId").value; const dateIso = parseDateText($("#saleDateText").value); const payload = { symbol: $("#saleSymbol").value, sold_at: localDateTimeToIso(dateIso, $("#saleTime").value), quantity: $("#saleQuantity").value, sale_price: $("#salePrice").value, fees: $("#saleFees").value, note: $("#saleNote").value }; await api(id ? `/api/sales/${id}` : `/api/portfolios/${state.selectedId}/sales`, { method: id ? "PUT" : "POST", body: JSON.stringify(payload) }); $("#saleDialog").close(); toast(id ? "Sale updated" : "Sale recorded with FIFO realization"); await loadSelected(); } catch (error) { toast(error.message, true); } });
$("#deleteSaleButton").addEventListener("click", async () => { const id = $("#saleId").value; if (!id || !confirm("Delete this sale event?")) return; try { await api(`/api/sales/${id}`, { method: "DELETE" }); $("#saleDialog").close(); await loadSelected(); toast("Sale deleted"); } catch (error) { toast(error.message, true); } });
$("#holdingsTable").addEventListener("click", async event => { const detail = event.target.closest(".select-stock"); if (detail) { state.selectedSymbol = detail.dataset.symbol; renderStockAnalysis(); $("#stockAnalysisPanel").scrollIntoView({ behavior: "smooth", block: "start" }); return; } const sell = event.target.closest(".sell-holding"); if (sell) { openSaleDialog(null, sell.dataset.symbol); return; } const remove = event.target.closest(".remove-symbol"); if (!remove || !confirm(`Remove every ${remove.dataset.symbol} buy entry? Sales must be deleted first.`)) return; try { await api(`/api/portfolios/${state.selectedId}/symbols/${encodeURIComponent(remove.dataset.symbol)}`, { method: "DELETE" }); await loadSelected(); toast(`${remove.dataset.symbol} removed`); } catch (error) { toast(error.message, true); } });
bindDatePair("#lotDateText", "#lotDatePicker"); bindDatePair("#saleDateText", "#saleDatePicker");
const todayText = dateTextFromIso(localDateIso(new Date())); $("#realizedStart").value = todayText; $("#realizedEnd").value = todayText;
loadPortfolios().catch(error => { setStatus(error.message, "error"); toast(error.message, true); });
