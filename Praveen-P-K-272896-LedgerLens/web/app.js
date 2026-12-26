/* LedgerLens dashboard
 * Reads data/findings.json, which the Python engine writes, and renders it.
 * Charts are drawn as inline SVG with no external library, so the dashboard
 * opens on a laptop with no internet connection.
 */

(function () {
  "use strict";

  var SEVERITY_COLOUR = {
    High: "var(--status-critical)",
    Medium: "var(--status-serious)",
    Low: "var(--status-warning)"
  };
  var BAND_COLOUR = {
    High: "var(--status-critical)",
    Moderate: "var(--status-serious)",
    Low: "var(--status-good)"
  };

  var tooltip = document.getElementById("tooltip");

  /* ----------------------------------------------------------------- */
  /* Formatting                                                         */
  /* ----------------------------------------------------------------- */

  function groupIndian(digits) {
    if (digits.length <= 3) { return digits; }
    var tail = digits.slice(-3);
    var head = digits.slice(0, -3);
    var parts = [];
    while (head.length > 2) {
      parts.unshift(head.slice(-2));
      head = head.slice(0, -2);
    }
    if (head) { parts.unshift(head); }
    return parts.join(",") + "," + tail;
  }

  function rupees(value, decimals) {
    if (value === null || value === undefined || isNaN(value)) { return "n.a."; }
    var negative = value < 0;
    var fixed = Math.abs(value).toFixed(decimals === undefined ? 0 : decimals);
    var bits = fixed.split(".");
    var out = "\u20B9 " + groupIndian(bits[0]) + (bits[1] ? "." + bits[1] : "");
    return negative ? "(" + out + ")" : out;
  }

  function compactRupees(value) {
    var abs = Math.abs(value);
    if (abs >= 1e7) { return "\u20B9 " + (value / 1e7).toFixed(2) + " cr"; }
    if (abs >= 1e5) { return "\u20B9 " + (value / 1e5).toFixed(2) + " lakh"; }
    return rupees(value);
  }

  function count(value) {
    return Number(value).toLocaleString("en-IN");
  }

  function escapeHtml(text) {
    return String(text === null || text === undefined ? "" : text).replace(
      /[&<>"']/g,
      function (ch) {
        return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
      }
    );
  }

  /* ----------------------------------------------------------------- */
  /* Tooltip                                                            */
  /* ----------------------------------------------------------------- */

  function attachTooltip(element, html) {
    element.addEventListener("mousemove", function (event) {
      tooltip.innerHTML = html;
      tooltip.classList.add("on");
      var pad = 14;
      var box = tooltip.getBoundingClientRect();
      var x = event.clientX + pad;
      var y = event.clientY + pad;
      if (x + box.width > window.innerWidth - 8) { x = event.clientX - box.width - pad; }
      if (y + box.height > window.innerHeight - 8) { y = event.clientY - box.height - pad; }
      tooltip.style.left = x + "px";
      tooltip.style.top = y + "px";
    });
    element.addEventListener("mouseleave", function () {
      tooltip.classList.remove("on");
    });
  }

  /* ----------------------------------------------------------------- */
  /* SVG helpers                                                        */
  /* ----------------------------------------------------------------- */

  var NS = "http://www.w3.org/2000/svg";

  function svgEl(name, attrs) {
    var node = document.createElementNS(NS, name);
    Object.keys(attrs || {}).forEach(function (key) {
      node.setAttribute(key, attrs[key]);
    });
    return node;
  }

  var LADDER = [1, 1.25, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];

  function niceCeiling(value) {
    if (value <= 0) { return 1; }
    var magnitude = Math.pow(10, Math.floor(Math.log10(value)));
    var scaled = value / magnitude;
    for (var i = 0; i < LADDER.length; i += 1) {
      if (scaled <= LADDER[i] + 1e-9) { return LADDER[i] * magnitude; }
    }
    return 10 * magnitude;
  }

  /** Vertical bar chart over a categorical axis (months, digits). */
  function verticalBars(container, rows, options) {
    options = options || {};
    var width = 560;
    var height = options.height || 240;
    var margin = { top: 14, right: 8, bottom: 38, left: 64 };
    var plotWidth = width - margin.left - margin.right;
    var plotHeight = height - margin.top - margin.bottom;

    var maxValue = niceCeiling(
      rows.reduce(function (acc, row) { return Math.max(acc, row.value); }, 0)
    );
    var svg = svgEl("svg", {
      viewBox: "0 0 " + width + " " + height,
      role: "img",
      "aria-label": options.label || "bar chart"
    });

    for (var t = 0; t <= 4; t += 1) {
      var yValue = (maxValue / 4) * t;
      var y = margin.top + plotHeight - (yValue / maxValue) * plotHeight;
      svg.appendChild(svgEl("line", {
        x1: margin.left, x2: margin.left + plotWidth, y1: y, y2: y,
        class: t === 0 ? "baseline" : "gridline"
      }));
      var tick = svgEl("text", {
        x: margin.left - 8, y: y + 4, "text-anchor": "end", class: "tick"
      });
      tick.textContent = options.tickFormat ? options.tickFormat(yValue) : compactRupees(yValue);
      svg.appendChild(tick);
    }

    var slot = plotWidth / rows.length;
    var barWidth = Math.min(slot - 6, options.maxBarWidth || 46);

    rows.forEach(function (row, index) {
      var barHeight = (row.value / maxValue) * plotHeight;
      var x = margin.left + slot * index + (slot - barWidth) / 2;
      var y = margin.top + plotHeight - barHeight;
      var rect = svgEl("rect", {
        x: x, y: y, width: barWidth, height: Math.max(barHeight, 1),
        rx: 4, ry: 4, fill: options.colour || "var(--series-1)"
      });
      attachTooltip(rect, "<b>" + escapeHtml(row.label) + "</b><br>"
        + (options.tooltipFormat ? options.tooltipFormat(row) : rupees(row.value)));
      svg.appendChild(rect);

      if (index % (options.labelEvery || 1) === 0) {
        var label = svgEl("text", {
          x: margin.left + slot * index + slot / 2,
          y: height - 16, "text-anchor": "middle", class: "tick"
        });
        label.textContent = row.shortLabel || row.label;
        svg.appendChild(label);
      }
    });

    container.innerHTML = "";
    container.appendChild(svg);
  }

  /** Horizontal bar chart, for ranked categories with long names. */
  function horizontalBars(container, rows, options) {
    options = options || {};
    var width = 560;
    var rowHeight = 28;
    var margin = { top: 6, right: 90, bottom: 24, left: 168 };
    var height = margin.top + margin.bottom + rows.length * rowHeight;
    var plotWidth = width - margin.left - margin.right;

    var maxValue = niceCeiling(
      rows.reduce(function (acc, row) { return Math.max(acc, row.value); }, 0)
    );
    var svg = svgEl("svg", {
      viewBox: "0 0 " + width + " " + height,
      role: "img",
      "aria-label": options.label || "ranked bar chart"
    });

    svg.appendChild(svgEl("line", {
      x1: margin.left, x2: margin.left, y1: margin.top,
      y2: margin.top + rows.length * rowHeight, class: "baseline"
    }));

    rows.forEach(function (row, index) {
      var barHeight = 14;
      var y = margin.top + index * rowHeight + (rowHeight - barHeight) / 2;
      var barWidth = Math.max((row.value / maxValue) * plotWidth, 2);

      var name = svgEl("text", {
        x: margin.left - 10, y: y + barHeight - 2, "text-anchor": "end", class: "tick"
      });
      name.textContent = row.label.length > 26 ? row.label.slice(0, 25) + "\u2026" : row.label;
      svg.appendChild(name);

      var rect = svgEl("rect", {
        x: margin.left, y: y, width: barWidth, height: barHeight,
        rx: 4, ry: 4, fill: options.colour || "var(--series-1)"
      });
      attachTooltip(rect, "<b>" + escapeHtml(row.label) + "</b><br>" + rupees(row.value));
      svg.appendChild(rect);

      var value = svgEl("text", {
        x: margin.left + barWidth + 8, y: y + barHeight - 2, class: "tick"
      });
      value.textContent = compactRupees(row.value);
      svg.appendChild(value);
    });

    container.innerHTML = "";
    container.appendChild(svg);
  }

  /** Two series side by side, used for observed against expected. */
  function groupedBars(container, rows) {
    var width = 560;
    var height = 250;
    var margin = { top: 14, right: 8, bottom: 40, left: 46 };
    var plotWidth = width - margin.left - margin.right;
    var plotHeight = height - margin.top - margin.bottom;

    var maxValue = niceCeiling(
      rows.reduce(function (acc, row) {
        return Math.max(acc, row.observed_pct, row.expected_pct);
      }, 0)
    );
    var svg = svgEl("svg", {
      viewBox: "0 0 " + width + " " + height,
      role: "img",
      "aria-label": "observed and expected leading digit frequency"
    });

    for (var t = 0; t <= 4; t += 1) {
      var yValue = (maxValue / 4) * t;
      var y = margin.top + plotHeight - (yValue / maxValue) * plotHeight;
      svg.appendChild(svgEl("line", {
        x1: margin.left, x2: margin.left + plotWidth, y1: y, y2: y,
        class: t === 0 ? "baseline" : "gridline"
      }));
      var tick = svgEl("text", {
        x: margin.left - 8, y: y + 4, "text-anchor": "end", class: "tick"
      });
      tick.textContent = yValue.toFixed(0) + "%";
      svg.appendChild(tick);
    }

    var slot = plotWidth / rows.length;
    var barWidth = Math.min((slot - 10) / 2, 20);

    rows.forEach(function (row, index) {
      var centre = margin.left + slot * index + slot / 2;
      [
        { value: row.observed_pct, colour: "var(--series-1)", name: "Observed", offset: -barWidth - 1 },
        { value: row.expected_pct, colour: "var(--series-2)", name: "Expected", offset: 1 }
      ].forEach(function (series) {
        var barHeight = (series.value / maxValue) * plotHeight;
        var rect = svgEl("rect", {
          x: centre + series.offset,
          y: margin.top + plotHeight - barHeight,
          width: barWidth, height: Math.max(barHeight, 1),
          rx: 3, ry: 3, fill: series.colour
        });
        attachTooltip(rect,
          "<b>Leading digit " + row.digit + "</b><br>"
          + series.name + ": " + series.value.toFixed(2) + "%<br>"
          + "z statistic: " + row.z + (row.significant ? " (flagged)" : ""));
        svg.appendChild(rect);
      });

      var label = svgEl("text", {
        x: centre, y: height - 18, "text-anchor": "middle", class: "tick"
      });
      label.textContent = row.digit;
      svg.appendChild(label);

      if (row.significant) {
        var mark = svgEl("text", {
          x: centre, y: height - 4, "text-anchor": "middle", class: "tick"
        });
        mark.setAttribute("fill", "var(--status-critical)");
        mark.textContent = "\u25B2";
        svg.appendChild(mark);
      }
    });

    container.innerHTML = "";
    container.appendChild(svg);
  }

  function renderTable(container, headers, rows) {
    var html = "<table><thead><tr>";
    headers.forEach(function (header) {
      html += '<th class="' + (header.num ? "num" : "") + '">' + escapeHtml(header.text) + "</th>";
    });
    html += "</tr></thead><tbody>";
    rows.forEach(function (row) {
      html += "<tr>";
      row.forEach(function (cell, index) {
        html += '<td class="' + (headers[index].num ? "num" : "") + '">' + cell + "</td>";
      });
      html += "</tr>";
    });
    container.innerHTML = html + "</tbody></table>";
  }

  /* ----------------------------------------------------------------- */
  /* Rendering                                                          */
  /* ----------------------------------------------------------------- */

  function renderRisk(risk) {
    document.getElementById("risk-score").textContent = risk.score;
    document.getElementById("risk-band").textContent = risk.band + " risk";
    document.getElementById("risk-guidance").textContent = risk.guidance;
    var colour = BAND_COLOUR[risk.band] || "var(--series-1)";
    var fill = document.getElementById("risk-fill");
    fill.style.width = risk.score + "%";
    fill.style.background = colour;
    document.querySelector("#risk-pill .dot").style.background = colour;
  }

  function renderKpis(meta) {
    var tiles = [
      { label: "Entries examined", value: count(meta.total_entries), note: "vouchers read from the export" },
      { label: "Value examined", value: compactRupees(meta.total_value), note: "debits and credits in absolute terms" },
      { label: "Entries flagged", value: count(meta.flagged_entries), note: "picked up by one or more rules" },
      { label: "Parties", value: count(meta.unique_parties), note: meta.unique_ledgers + " ledger heads" }
    ];
    document.getElementById("kpis").innerHTML = tiles.map(function (tile) {
      return '<div class="card"><div class="kpi-label">' + tile.label + "</div>"
        + '<div class="kpi-value">' + tile.value + "</div>"
        + '<div class="kpi-note">' + escapeHtml(tile.note) + "</div></div>";
    }).join("");
  }

  function renderSeverityTiles(severity) {
    var order = ["High", "Medium", "Low"];
    var icons = { High: "\u25C6", Medium: "\u25B2", Low: "\u25CF" };
    document.getElementById("severity-tiles").innerHTML = order.map(function (level) {
      return '<div class="card"><div class="kpi-label">'
        + '<span style="color:' + SEVERITY_COLOUR[level] + '">' + icons[level] + "</span> "
        + level + " severity</div>"
        + '<div class="kpi-value">' + (severity[level] || 0) + "</div>"
        + '<div class="kpi-note">observation' + ((severity[level] || 0) === 1 ? "" : "s") + "</div></div>";
    }).join("");
  }

  function renderFindings(findings) {
    var host = document.getElementById("findings");
    if (!findings.length) {
      host.innerHTML = '<div class="card">No observation was raised by the rule set on this data.</div>';
      return;
    }
    host.innerHTML = findings.map(function (finding, index) {
      var vouchers = finding.vouchers.map(function (voucher) {
        return "<tr><td>" + escapeHtml(voucher.date) + "</td>"
          + "<td>" + escapeHtml(voucher.voucher_no) + "</td>"
          + "<td>" + escapeHtml(voucher.ledger) + "</td>"
          + "<td>" + escapeHtml(voucher.party) + "</td>"
          + '<td class="num">' + rupees(voucher.amount, 2) + "</td>"
          + "<td>" + escapeHtml(voucher.narration) + "</td></tr>";
      }).join("");

      return '<details class="finding"' + (index === 0 ? " open" : "") + ">"
        + "<summary>"
        + '<span class="finding-code">' + escapeHtml(finding.code) + "</span>"
        + '<span class="pill"><span class="dot" style="background:'
        + SEVERITY_COLOUR[finding.severity] + '"></span>' + finding.severity + "</span>"
        + '<span class="finding-title">' + escapeHtml(finding.title) + "</span>"
        + '<span class="finding-stat">' + count(finding.count) + " entries &middot; "
        + compactRupees(finding.value) + "</span>"
        + "</summary>"
        + '<div class="finding-body">'
        + '<p><span class="label">Reference</span><br>' + escapeHtml(finding.basis) + "</p>"
        + '<p><span class="label">Why it matters</span><br>' + escapeHtml(finding.why_it_matters) + "</p>"
        + '<p><span class="label">Suggested procedure</span><br>' + escapeHtml(finding.suggested_action) + "</p>"
        + (vouchers
          ? '<p><span class="label">Largest entries under this observation</span></p>'
            + "<table><thead><tr><th>Date</th><th>Voucher</th><th>Ledger</th>"
            + '<th>Party</th><th class="num">Amount</th><th>Narration</th></tr></thead>'
            + "<tbody>" + vouchers + "</tbody></table>"
          : "")
        + "</div></details>";
    }).join("");
  }

  function renderBenford(benford) {
    var note = document.getElementById("benford-note");
    if (!benford.applicable) {
      note.textContent = benford.reason;
      document.getElementById("chart-benford").innerHTML = "";
      return;
    }
    note.textContent = "Sample of " + count(benford.sample_size)
      + " amounts. Mean absolute deviation " + benford.mad
      + ", which reads as " + benford.conformity.toLowerCase() + "."
      + (benford.flagged_digits && benford.flagged_digits.length
        ? " Digits marked with a triangle depart significantly from the expectation."
        : "");
    groupedBars(document.getElementById("chart-benford"), benford.digits);
    renderTable(
      document.getElementById("table-benford"),
      [{ text: "Leading digit", num: true }, { text: "Entries", num: true },
       { text: "Observed %", num: true }, { text: "Expected %", num: true },
       { text: "z", num: true }, { text: "Flagged" }],
      benford.digits.map(function (row) {
        return [row.digit, count(row.observed_count), row.observed_pct.toFixed(2),
                row.expected_pct.toFixed(2), row.z, row.significant ? "Yes" : ""];
      })
    );
  }

  function renderRatios(ratios) {
    if (!ratios) {
      document.getElementById("ratios-section").classList.add("hidden");
      return;
    }
    var figures = Object.keys(ratios.figures).map(function (name) {
      return "<tr><td>" + escapeHtml(name) + '</td><td class="num">'
        + rupees(ratios.figures[name]) + "</td></tr>";
    }).join("");

    var rows = ratios.ratios.map(function (ratio) {
      return "<tr><td>" + escapeHtml(ratio.name) + "</td>"
        + '<td class="num"><strong>' + (ratio.value === null ? "n.a." : ratio.value)
        + "</strong></td><td>" + escapeHtml(ratio.unit) + "</td>"
        + "<td>" + escapeHtml(ratio.basis) + "</td>"
        + "<td>" + escapeHtml(ratio.comment) + "</td></tr>";
    }).join("");

    var cycle = Object.keys(ratios.cycle || {}).map(function (name) {
      return "<tr><td>" + escapeHtml(name) + '</td><td class="num">'
        + (ratios.cycle[name] === null ? "n.a." : ratios.cycle[name]) + "</td></tr>";
    }).join("");

    document.getElementById("ratios-card").innerHTML =
      '<div class="chart-title">Ratios disclosed under Schedule III</div>'
      + '<div class="chart-note">Computed from the trial balance supplied with the ledger.</div>'
      + '<table><thead><tr><th>Ratio</th><th class="num">Value</th><th>Unit</th>'
      + "<th>Basis</th><th>What to read into it</th></tr></thead><tbody>" + rows + "</tbody></table>"
      + '<div class="grid two" style="margin-top:20px;">'
      + '<div><div class="chart-title">Figures behind the ratios</div>'
      + '<table><tbody>' + figures + "</tbody></table></div>"
      + '<div><div class="chart-title">Working capital cycle</div>'
      + "<table><tbody>" + cycle + "</tbody></table></div>"
      + "</div>";
  }

  function renderCharts(charts) {
    verticalBars(
      document.getElementById("chart-monthly"),
      charts.monthly_value.map(function (row) {
        return { label: row.month, shortLabel: row.month.split(" ")[0], value: row.value };
      }),
      { label: "value of entries by month" }
    );
    renderTable(
      document.getElementById("table-monthly"),
      [{ text: "Month" }, { text: "Value", num: true }],
      charts.monthly_value.map(function (row) {
        return [escapeHtml(row.month), rupees(row.value)];
      })
    );

    horizontalBars(
      document.getElementById("chart-parties"),
      charts.top_parties.map(function (row) {
        return { label: row.party, value: row.value };
      }),
      { label: "largest parties by value" }
    );
    renderTable(
      document.getElementById("table-parties"),
      [{ text: "Party" }, { text: "Value", num: true }],
      charts.top_parties.map(function (row) {
        return [escapeHtml(row.party), rupees(row.value)];
      })
    );
  }

  /* ----------------------------------------------------------------- */
  /* Controls                                                           */
  /* ----------------------------------------------------------------- */

  function wireControls() {
    var themeButton = document.getElementById("toggle-theme");
    themeButton.addEventListener("click", function () {
      var dark = document.documentElement.getAttribute("data-theme") === "dark";
      document.documentElement.setAttribute("data-theme", dark ? "light" : "dark");
      themeButton.textContent = dark ? "Dark mode" : "Light mode";
    });

    var tablesButton = document.getElementById("toggle-tables");
    tablesButton.addEventListener("click", function () {
      var views = document.querySelectorAll(".table-view");
      var showing = !views[0].classList.contains("hidden");
      Array.prototype.forEach.call(views, function (view) {
        view.classList.toggle("hidden", showing);
      });
      tablesButton.textContent = showing ? "Show data tables" : "Hide data tables";
    });

    document.getElementById("print").addEventListener("click", function () {
      window.print();
    });
  }

  /* ----------------------------------------------------------------- */
  /* Boot                                                               */
  /* ----------------------------------------------------------------- */

  function render(summary) {
    document.getElementById("sub").textContent =
      summary.meta.client_name + "  \u00B7  " + summary.meta.period_from
      + " to " + summary.meta.period_to + "  \u00B7  generated " + summary.meta.generated_at;
    document.title = "LedgerLens - " + summary.meta.client_name;

    renderRisk(summary.risk);
    renderKpis(summary.meta);
    renderSeverityTiles(summary.charts.severity);
    renderFindings(summary.findings);
    renderCharts(summary.charts);
    renderBenford(summary.benford);
    renderRatios(summary.ratios);

    document.getElementById("loading").classList.add("hidden");
    document.getElementById("app").classList.remove("hidden");
    wireControls();
  }

  // A standalone build carries the scrutiny output inside the page itself, so it
  // opens by double-clicking with no server running. Otherwise the page fetches
  // the findings file the engine wrote.
  if (window.__LEDGERLENS_DATA__) {
    render(window.__LEDGERLENS_DATA__);
    return;
  }

  fetch("data/findings.json", { cache: "no-store" })
    .then(function (response) {
      if (!response.ok) { throw new Error("HTTP " + response.status); }
      return response.json();
    })
    .then(render)
    .catch(function (error) {
      document.getElementById("loading").innerHTML =
        "<p><strong>The scrutiny output could not be read.</strong></p>"
        + "<p>Run the engine first, then reload this page:</p>"
        + "<p><code>python -m ledgerlens.cli --ledger data/sample_ledger.csv</code></p>"
        + "<p>If the page was opened straight from the file system, serve the folder "
        + "instead, because a browser will not fetch a local file: "
        + "<code>python -m http.server 8000</code></p>"
        + '<p style="color:var(--text-secondary)">' + escapeHtml(error.message) + "</p>";
    });
})();
