#python/app_server.py

from __future__ import annotations

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

from main import build_pipeline_report


HTML_PAGE = """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>Structure Pipeline</title>
  <style>
    :root {
      color-scheme: dark;
      --bg: #0d1117;
      --panel: #161b22;
      --panel-2: #0f1720;
      --text: #e6edf3;
      --muted: #9aa4b2;
      --border: #263041;
      --accent: #7dd3fc;
      --accent-2: #f59e0b;
      --danger: #f87171;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      font-family: Inter, system-ui, -apple-system, Segoe UI, Arial, sans-serif;
      background: radial-gradient(circle at top, #152030 0%, var(--bg) 52%);
      color: var(--text);
    }
    .wrap {
      max-width: 1180px;
      margin: 0 auto;
      padding: 24px;
    }
    h1 { margin: 0 0 8px; font-size: 28px; }
    .sub { color: var(--muted); margin-bottom: 18px; }
    .panel {
      background: rgba(22, 27, 34, 0.9);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 18px;
      box-shadow: 0 16px 48px rgba(0,0,0,0.35);
      margin-bottom: 18px;
    }
    .grid {
      display: grid;
      grid-template-columns: repeat(4, minmax(0, 1fr));
      gap: 12px;
    }
    .grid-2 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    label { display: block; font-size: 12px; color: var(--muted); margin-bottom: 6px; }
    input, select, textarea, button {
      width: 100%;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: var(--panel-2);
      color: var(--text);
      padding: 10px 12px;
      font: inherit;
    }
    textarea { min-height: 92px; resize: vertical; }
    button {
      background: linear-gradient(135deg, #1f6feb, #38bdf8);
      border: none;
      cursor: pointer;
      font-weight: 700;
    }
    button.secondary {
      background: transparent;
      border: 1px solid var(--border);
    }
    button.danger {
      background: transparent;
      border: 1px solid rgba(248, 113, 113, 0.45);
      color: #fecaca;
    }
    .rows { display: grid; gap: 12px; }
    .row {
      background: rgba(15, 23, 32, 0.8);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 14px;
    }
    .row-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 12px;
    }
    .row-title { font-weight: 700; }
    .muted { color: var(--muted); font-size: 13px; }
    .hidden { display: none !important; }
    pre {
      white-space: pre-wrap;
      word-break: break-word;
      background: #0b1220;
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 16px;
      min-height: 140px;
      overflow: auto;
    }
    .actions {
      display: flex;
      gap: 10px;
      flex-wrap: wrap;
      align-items: center;
    }
    .actions > * { width: auto; min-width: 160px; }
    @media (max-width: 960px) {
      .grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    }
    @media (max-width: 640px) {
      .grid, .grid-2 { grid-template-columns: 1fr; }
      .actions > * { width: 100%; min-width: 0; }
    }
  </style>
</head>
<body>
  <div class="wrap">
    <h1>Structure Pipeline</h1>
    <div class="sub">One endpoint for ticker, date range, candle size, and multiple structure rows.</div>

    <div class="panel">
      <div class="grid">
        <div>
          <label for="ticker">Ticker</label>
          <input id="ticker" value="VEDL.NS" placeholder="VEDL.NS" />
        </div>
        <div>
          <label for="from">Date From</label>
          <input id="from" type="date" />
        </div>
        <div>
          <label for="to">Date To</label>
          <input id="to" type="date" />
        </div>
        <div>
          <label for="interval">Source Candle Size</label>
          <select id="interval">
            <option value="1d">1D</option>
            <option value="1w">1W</option>
            <option value="1m">1M</option>
          </select>
        </div>
      </div>
      <div class="grid" style="margin-top:12px;">
        <div>
          <label for="frame_mode">Output Timeframe</label>
          <select id="frame_mode">
            <option value="1D">1D</option>
            <option value="1W">1W</option>
            <option value="1M">1M</option>
            <option value="custom">Custom days</option>
          </select>
        </div>
        <div id="frame_days_wrap" class="hidden">
          <label for="frame_days">Days</label>
          <input id="frame_days" type="number" min="1" step="1" value="5" />
        </div>
        <div>
          <label for="period">Yahoo Period</label>
          <input id="period" value="max" />
        </div>
        <div class="actions" style="align-self:end;">
          <button id="addLine" type="button" class="secondary">Add Line</button>
          <button id="submitBtn" type="button">Run Pipeline</button>
        </div>
      </div>
      <div class="grid" style="margin-top:12px;">
        <div>
          <label for="strictness">Strictness</label>
          <select id="strictness">
            <option value="balanced">balanced</option>
            <option value="aggressive">aggressive</option>
            <option value="conservative">conservative</option>
          </select>
        </div>
        <div>
          <label for="zone_mode">Zone Mode</label>
          <select id="zone_mode">
            <option value="atr_symmetric">atr_symmetric</option>
            <option value="touch_dispersion">touch_dispersion</option>
            <option value="percentile_cluster">percentile_cluster</option>
            <option value="wick_extremes">wick_extremes</option>
            <option value="hybrid">hybrid</option>
          </select>
        </div>
        <div>
          <label for="touch_proximity_atr">Touch Proximity ATR</label>
          <input id="touch_proximity_atr" type="number" step="0.01" value="0.25" />
        </div>
        <div>
          <label for="reaction_window">Reaction Window</label>
          <input id="reaction_window" type="number" min="1" step="1" value="5" />
        </div>
        <div>
          <label for="breakout_confirm_bars">Breakout Confirm Bars</label>
          <input id="breakout_confirm_bars" type="number" min="1" step="1" value="3" />
        </div>
        <div class="grid-2" style="grid-column: 1 / -1;">
          <div>
            <label>
              <input id="touch_use_wicks" type="checkbox" checked style="width:auto; margin-right:8px;" />
              Use wick touches
            </label>
          </div>
          <div>
            <label>
              <input id="touch_use_body" type="checkbox" checked style="width:auto; margin-right:8px;" />
              Use body touches
            </label>
          </div>
        </div>
      </div>
    </div>

    <div class="panel">
      <div class="row-head">
        <div>
          <div class="row-title">Structure Lines</div>
          <div class="muted">Use support/resistance with price, trendline with two or more points. Touch direction is handled automatically from above/below.</div>
        </div>
      </div>
      <div id="rows" class="rows"></div>
    </div>

    <div class="panel">
      <div class="row-head">
        <div>
          <div class="row-title">Output JSON</div>
          <div class="muted">Compact response from the engine.</div>
        </div>
      </div>
      <pre id="output">{}</pre>
    </div>
  </div>

  <template id="rowTemplate">
    <div class="row">
      <div class="row-head">
        <div class="row-title">Line</div>
        <button type="button" class="danger removeBtn">Remove</button>
      </div>
      <div class="grid">
        <div>
          <label>Label</label>
          <input class="label" value="" placeholder="R1 / S1 / TL1" />
        </div>
        <div>
          <label>Type</label>
          <select class="kind">
            <option value="resistance">resistance</option>
            <option value="support">support</option>
            <option value="trendline">trendline</option>
            <option value="fib">fib</option>
          </select>
        </div>
        <div class="priceWrap">
          <label>Price</label>
          <input class="price" type="number" step="0.01" placeholder="60" />
        </div>
        <div class="pointsWrap hidden">
          <label>Points JSON</label>
          <textarea class="points" placeholder='[{"date":"2024-01-01","price":50},{"date":"2024-06-01","price":60}]'></textarea>
        </div>
        <div class="grid-2" style="grid-column: 1 / -1;">
          <div>
            <label>Notes</label>
            <textarea class="notes" placeholder="Optional context"></textarea>
          </div>
          <div>
            <label>Fib Ratio</label>
            <input class="fibRatio" type="number" step="0.001" placeholder="0.618" />
          </div>
        </div>
      </div>
    </div>
  </template>

  <script>
    const rows = document.getElementById("rows");
    const rowTemplate = document.getElementById("rowTemplate");
    const output = document.getElementById("output");
    const frameMode = document.getElementById("frame_mode");
    const frameDaysWrap = document.getElementById("frame_days_wrap");

    function syncRow(row) {
      const kind = row.querySelector(".kind").value;
      const priceWrap = row.querySelector(".priceWrap");
      const pointsWrap = row.querySelector(".pointsWrap");
      const fibRatio = row.querySelector(".fibRatio");
      const isTrend = kind === "trendline";
      priceWrap.classList.toggle("hidden", isTrend);
      pointsWrap.classList.toggle("hidden", !isTrend);
      fibRatio.closest("div").classList.toggle("hidden", kind !== "fib");
    }

    function addRow(initial = {}) {
      const node = rowTemplate.content.firstElementChild.cloneNode(true);
      node.querySelector(".label").value = initial.label || "";
      node.querySelector(".kind").value = initial.kind || "resistance";
      node.querySelector(".price").value = initial.price || "";
      node.querySelector(".points").value = initial.points || "";
      node.querySelector(".notes").value = initial.notes || "";
      node.querySelector(".fibRatio").value = initial.fibRatio || "";
      node.querySelector(".kind").addEventListener("change", () => syncRow(node));
      node.querySelector(".removeBtn").addEventListener("click", () => node.remove());
      syncRow(node);
      rows.appendChild(node);
    }

    function buildRequest() {
      const timeframe = frameMode.value === "custom"
        ? `${document.getElementById("frame_days").value || 1}D`
        : frameMode.value;

      return {
        ticker: document.getElementById("ticker").value.trim(),
        from: document.getElementById("from").value || null,
        to: document.getElementById("to").value || null,
        interval: document.getElementById("interval").value,
        timeframe,
        period: document.getElementById("period").value.trim() || "max",
        strictness: document.getElementById("strictness").value,
        zone_mode: document.getElementById("zone_mode").value,
        touch_use_wicks: document.getElementById("touch_use_wicks").checked,
        touch_use_body: document.getElementById("touch_use_body").checked,
        touch_proximity_atr: Number(document.getElementById("touch_proximity_atr").value || 0.25),
        reaction_window: Number(document.getElementById("reaction_window").value || 5),
        breakout_confirm_bars: Number(document.getElementById("breakout_confirm_bars").value || 3),
        structures: [...rows.children].map((row, index) => {
          const kind = row.querySelector(".kind").value;
          const rawPoints = row.querySelector(".points").value.trim();
          let points = null;
          if (rawPoints) {
            try {
              points = JSON.parse(rawPoints);
            } catch {
              points = [];
            }
          }
          return {
            id: row.querySelector(".label").value.trim() || `line_${index + 1}`,
            kind,
            price: row.querySelector(".price").value ? Number(row.querySelector(".price").value) : null,
            points,
            notes: row.querySelector(".notes").value.trim(),
            fib_ratio: row.querySelector(".fibRatio").value ? Number(row.querySelector(".fibRatio").value) : null
          };
        })
      };
    }

    async function submit() {
      const payload = buildRequest();
      const response = await fetch("/", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      const data = await response.json();
      output.textContent = JSON.stringify(data, null, 2);
    }

    frameMode.addEventListener("change", () => {
      frameDaysWrap.classList.toggle("hidden", frameMode.value !== "custom");
    });

    document.getElementById("addLine").addEventListener("click", () => addRow());
    document.getElementById("submitBtn").addEventListener("click", submit);

    addRow({ label: "R1", kind: "resistance" });
    addRow({ label: "S1", kind: "support" });
  </script>
</body>
</html>
"""


class StructureRequestHandler(BaseHTTPRequestHandler):
    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_html(self, status: int = 200) -> None:
        body = HTML_PAGE.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path in {"/", "/index.html"}:
            self._send_html()
            return
        self._send_json(404, {"error": "Not found"})

    def do_POST(self):  # noqa: N802
        parsed = urlparse(self.path)
        if parsed.path != "/":
            self._send_json(404, {"error": "Not found"})
            return

        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8-sig").strip()

        try:
            if self.headers.get("Content-Type", "").startswith("application/json"):
                request = json.loads(raw) if raw else {}
            else:
                form = parse_qs(raw)
                request = {
                    "ticker": form.get("ticker", [""])[0],
                    "from": form.get("from", [""])[0] or None,
                    "to": form.get("to", [""])[0] or None,
                    "interval": form.get("interval", ["1d"])[0],
                    "timeframe": form.get("timeframe", ["1D"])[0],
                    "period": form.get("period", ["max"])[0],
                    "structures": json.loads(form.get("structures", ["[]"])[0]),
                }

            report = build_pipeline_report(request)
            self._send_json(200, report)
        except Exception as exc:  # pragma: no cover - runtime request parsing / market lookup
            self._send_json(400, {"error": str(exc)})

    def log_message(self, format, *args):  # noqa: A003
        return


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Serve the structure pipeline as a local web endpoint.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    server = ThreadingHTTPServer((args.host, args.port), StructureRequestHandler)
    print(f"Serving on http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
