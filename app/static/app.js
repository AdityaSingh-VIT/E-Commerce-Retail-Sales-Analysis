(() => {
  const state = {
    analytics: null,
    audit: null,
    tables: null,
    sqlFiles: null,
  };

  const PRESET_QUERIES = {
    monthly: `WITH monthly_sales AS (
    SELECT
        strftime('%Y-%m', o.order_date) AS sales_month,
        COUNT(DISTINCT o.order_id) AS order_count,
        ROUND(SUM(oi.quantity * p.selling_price * (1.0 - oi.discount_pct)), 2) AS net_revenue
    FROM orders o
    JOIN order_items oi ON o.order_id = oi.order_id
    JOIN products p ON oi.product_id = p.product_id
    WHERE o.order_status = 'Completed'
      AND oi.quantity > 0 AND oi.discount_pct BETWEEN 0 AND 1
    GROUP BY 1
)
SELECT
    sales_month,
    order_count,
    net_revenue,
    ROUND(
        (net_revenue - LAG(net_revenue) OVER (ORDER BY sales_month))
        / NULLIF(LAG(net_revenue) OVER (ORDER BY sales_month), 0) * 100.0,
        2
    ) AS mom_growth_pct
FROM monthly_sales
ORDER BY sales_month;`,
    top_products: `WITH product_profits AS (
    SELECT
        p.category,
        p.product_name,
        SUM(oi.quantity) AS units_sold,
        ROUND(SUM(oi.quantity * p.selling_price * (1.0 - oi.discount_pct) - oi.quantity * p.unit_cost), 2) AS total_profit
    FROM orders o
    JOIN order_items oi ON o.order_id = oi.order_id
    JOIN products p ON oi.product_id = p.product_id
    WHERE o.order_status = 'Completed'
      AND oi.quantity > 0 AND oi.discount_pct BETWEEN 0 AND 1
    GROUP BY p.product_id
),
ranked AS (
    SELECT *, DENSE_RANK() OVER (PARTITION BY category ORDER BY total_profit DESC) AS profit_rank
    FROM product_profits
)
SELECT category, profit_rank, product_name, units_sold, total_profit
FROM ranked
WHERE profit_rank <= 3
ORDER BY category, profit_rank;`,
    repeat: `WITH customer_orders AS (
    SELECT
        c.customer_id,
        COUNT(DISTINCT o.order_id) AS order_count,
        SUM(oi.quantity * p.selling_price * (1.0 - oi.discount_pct)) AS total_spent
    FROM customers c
    JOIN orders o ON c.customer_id = o.customer_id
    JOIN order_items oi ON o.order_id = oi.order_id
    JOIN products p ON oi.product_id = p.product_id
    WHERE o.order_status = 'Completed'
    GROUP BY c.customer_id
)
SELECT
    CASE WHEN order_count > 1 THEN 'Repeat Buyer' ELSE 'One-Time Buyer' END AS buyer_type,
    COUNT(*) AS customers,
    SUM(order_count) AS orders,
    ROUND(SUM(total_spent), 2) AS total_revenue,
    ROUND(AVG(total_spent), 2) AS avg_ltv
FROM customer_orders
GROUP BY 1;`,
    returns: `SELECT
    p.category,
    COUNT(DISTINCT CASE WHEN o.order_status = 'Completed' THEN o.order_id END) AS completed_orders,
    COUNT(DISTINCT CASE WHEN o.order_status = 'Returned' THEN o.order_id END) AS returned_orders,
    ROUND(AVG(oi.discount_pct) * 100.0, 2) AS avg_discount_pct
FROM orders o
JOIN order_items oi ON o.order_id = oi.order_id
JOIN products p ON oi.product_id = p.product_id
GROUP BY p.category
ORDER BY returned_orders DESC;`,
  };

  // Helpers
  const $ = (id) => document.getElementById(id);
  const esc = (val) =>
    String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  const fmtMoney = (n) =>
    "$" + Number(n || 0).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  function showToast(msg, isError = false) {
    const box = $("toast-container");
    const el = document.createElement("div");
    el.className = `toast ${isError ? "toast-err" : "toast-ok"}`;
    el.textContent = msg;
    box.appendChild(el);
    setTimeout(() => el.remove(), 3600);
  }

  async function api(url, options = {}) {
    const res = await fetch(url, {
      headers: { "Content-Type": "application/json", ...(options.headers || {}) },
      ...options,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(data.detail || `Request failed (${res.status})`);
    }
    return data;
  }

  // Tab switching
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      const tabName = btn.dataset.tab;
      $(`tab-${tabName}`).classList.add("active");
      const showFilter = tabName === "overview" || tabName === "customers";
      $("filter-bar").classList.toggle("hidden", !showFilter);
    });
  });

  // Load All Data
  async function loadAll() {
    await Promise.all([loadTables(), loadAnalytics(), loadAudit()]);
  }

  async function loadAnalytics() {
    const params = new URLSearchParams();
    const region = $("filter-region").value;
    const category = $("filter-category").value;
    const start = $("filter-start").value;
    const end = $("filter-end").value;
    if (region && region !== "All") params.set("region", region);
    if (category && category !== "All") params.set("category", category);
    if (start) params.set("start_date", start);
    if (end) params.set("end_date", end);

    state.analytics = await api(`/api/analytics?${params.toString()}`);
    renderAnalytics();
  }

  async function loadAudit() {
    state.audit = await api("/api/audit");
    renderAudit();
  }

  async function loadTables() {
    state.tables = await api("/api/tables");
    populateDropdowns();
    renderRecentOrders();
  }

  async function loadSqlFiles() {
    state.sqlFiles = await api("/api/sql-files");
    const select = $("sql-file-select");
    select.innerHTML = Object.keys(state.sqlFiles)
      .map((name) => `<option value="${esc(name)}">${esc(name)}</option>`)
      .join("");
    const first = Object.keys(state.sqlFiles)[0];
    if (first) $("sql-file-viewer").textContent = state.sqlFiles[first];
  }

  // Populate selects
  function populateDropdowns() {
    const { regions, categories, customers, products } = state.tables;
    const curRegion = $("filter-region").value || "All";
    const curCat = $("filter-category").value || "All";

    $("filter-region").innerHTML =
      `<option value="All">All Regions</option>` +
      regions.map((r) => `<option value="${esc(r)}">${esc(r)}</option>`).join("");
    $("filter-region").value = regions.includes(curRegion) ? curRegion : "All";

    $("filter-category").innerHTML =
      `<option value="All">All Categories</option>` +
      categories.map((c) => `<option value="${esc(c)}">${esc(c)}</option>`).join("");
    $("filter-category").value = categories.includes(curCat) ? curCat : "All";

    $("order-customer").innerHTML = customers
      .map((c) => `<option value="${c.customer_id}">${esc(c.full_name)} (${esc(c.region)})</option>`)
      .join("");

    // Refresh product options in any existing order lines
    document.querySelectorAll(".line-product").forEach((sel) => {
      const prev = sel.value;
      sel.innerHTML = products
        .map(
          (p) =>
            `<option value="${p.product_id}">${esc(p.product_name)} — ${fmtMoney(p.selling_price)} (${esc(p.category)})</option>`
        )
        .join("");
      if (prev) sel.value = prev;
    });
  }

  function addOrderLineRow() {
    const container = $("order-lines");
    const products = state.tables?.products || [];
    const row = document.createElement("div");
    row.className = "order-line-row";
    row.innerHTML = `
      <select class="line-product" required>
        ${products
          .map(
            (p) =>
              `<option value="${p.product_id}">${esc(p.product_name)} — ${fmtMoney(p.selling_price)} (${esc(p.category)})</option>`
          )
          .join("")}
      </select>
      <input type="number" class="line-qty" value="1" title="Quantity" placeholder="Qty" required />
      <input type="number" class="line-disc" value="0" step="1" title="Discount %" placeholder="Disc %" required />
      <button type="button" class="btn btn-danger btn-sm line-remove" title="Remove item">&times;</button>
    `;
    row.querySelector(".line-remove").addEventListener("click", () => {
      if (container.children.length > 1) row.remove();
    });
    container.appendChild(row);
  }

  // Render Analytics
  function renderAnalytics() {
    const {
      kpis,
      monthly_trends,
      category_performance,
      regional_aov,
      buyer_segments,
      top_products,
      top_customers,
      recommendations,
    } = state.analytics;

    // KPI Cards
    const kpiCards = [
      { label: "Net Revenue", value: fmtMoney(kpis.net_revenue), sub: `Gross: ${fmtMoney(kpis.gross_revenue)}` },
      { label: "Gross Profit", value: fmtMoney(kpis.gross_profit), sub: `Margin: ${kpis.gross_margin_pct}%` },
      { label: "Completed Orders", value: kpis.completed_orders, sub: `${kpis.total_units_sold} units sold` },
      { label: "Avg Order Value", value: fmtMoney(kpis.avg_order_value), sub: `Discounts: ${fmtMoney(kpis.total_discounts_given)}` },
      { label: "Return Rate", value: `${kpis.return_rate_pct}%`, sub: `${kpis.returned_orders} returned / ${kpis.cancelled_orders} cancelled` },
      { label: "Repeat Buyer Rate", value: `${kpis.repeat_buyer_rate_pct}%`, sub: `${kpis.repeat_revenue_share_pct}% of revenue` },
    ];
    $("kpi-grid").innerHTML = kpiCards
      .map(
        (k) => `
      <div class="kpi-card">
        <div class="kpi-label">${esc(k.label)}</div>
        <div class="kpi-value">${esc(k.value)}</div>
        <div class="kpi-sub">${esc(k.sub)}</div>
      </div>`
      )
      .join("");

    renderMonthlySvg(monthly_trends);
    renderCategoryBars(category_performance);

    // Monthly Table
    $("monthly-table").querySelector("tbody").innerHTML = monthly_trends.length
      ? monthly_trends
          .map((m) => {
            const mom = m.mom_growth_pct;
            const momHtml =
              mom === null || mom === undefined
                ? `<span class="muted">—</span>`
                : `<span class="${mom >= 0 ? "pos" : "neg"}">${mom >= 0 ? "+" : ""}${mom}%</span>`;
            return `
            <tr>
              <td><strong>${esc(m.sales_month)}</strong></td>
              <td class="num">${m.order_count}</td>
              <td class="num">${m.units_sold}</td>
              <td class="num">${fmtMoney(m.net_revenue)}</td>
              <td class="num">${fmtMoney(m.gross_profit)}</td>
              <td class="num">${m.gross_margin_pct}%</td>
              <td class="num">${momHtml}</td>
            </tr>`;
          })
          .join("")
      : `<tr><td colspan="7" class="muted">No completed orders match the selected filters.</td></tr>`;

    // Recommendations
    const badgeClass = (p) =>
      p === "High" ? "badge-fail" : p === "Opportunity" ? "badge-pass" : "badge-info";
    $("recommendations-grid").innerHTML = recommendations
      .map(
        (r) => `
      <div class="rec-card">
        <div class="rec-top">
          <span class="badge ${badgeClass(r.priority)}">${esc(r.priority)}</span>
        </div>
        <h3>${esc(r.title)}</h3>
        <div class="rec-metric">${esc(r.metric)}</div>
        <p>${esc(r.insight)}</p>
      </div>`
      )
      .join("");

    // Buyer Segments
    const repeat = buyer_segments.find((b) => b.buyer_type === "Repeat Buyer") || {
      customer_count: 0,
      pct_of_customers: 0,
      revenue_share_pct: 0,
      avg_lifetime_value: 0,
      segment_revenue: 0,
    };
    const oneTime = buyer_segments.find((b) => b.buyer_type === "One-Time Buyer") || {
      customer_count: 0,
      pct_of_customers: 0,
      revenue_share_pct: 0,
      avg_lifetime_value: 0,
      segment_revenue: 0,
    };
    $("buyer-segments-box").innerHTML = `
      <div class="seg-cards">
        <div class="seg-card">
          <div class="kpi-label">Repeat Buyers (&gt;1 order)</div>
          <div class="kpi-value">${repeat.revenue_share_pct}% rev</div>
          <div class="kpi-sub">${repeat.customer_count} customers (${repeat.pct_of_customers}%) &bull; Avg LTV ${fmtMoney(repeat.avg_lifetime_value)}</div>
        </div>
        <div class="seg-card">
          <div class="kpi-label">One-Time Buyers</div>
          <div class="kpi-value">${oneTime.revenue_share_pct}% rev</div>
          <div class="kpi-sub">${oneTime.customer_count} customers (${oneTime.pct_of_customers}%) &bull; Avg LTV ${fmtMoney(oneTime.avg_lifetime_value)}</div>
        </div>
      </div>
      <div class="seg-share-bar" title="Revenue share: Repeat vs One-Time">
        <div class="seg-repeat" style="width:${repeat.revenue_share_pct}%"></div>
        <div class="seg-onetime" style="width:${oneTime.revenue_share_pct}%"></div>
      </div>
      <div class="cat-metrics" style="margin-top:8px;">
        <span>&#9632; Repeat Buyer Revenue: ${fmtMoney(repeat.segment_revenue)}</span>
        <span>&#9632; One-Time Buyer Revenue: ${fmtMoney(oneTime.segment_revenue)}</span>
      </div>`;

    // Regional AOV Table
    $("regional-table").querySelector("tbody").innerHTML = regional_aov
      .map(
        (r) => `
      <tr>
        <td><strong>${esc(r.region)}</strong></td>
        <td class="num">${r.completed_orders}</td>
        <td class="num">${r.avg_basket_size}</td>
        <td class="num">${fmtMoney(r.avg_order_value)}</td>
        <td class="num">${fmtMoney(r.total_net_revenue)}</td>
        <td class="num">${fmtMoney(r.total_gross_profit)}</td>
      </tr>`
      )
      .join("");

    // Top Products Table
    $("top-products-table").querySelector("tbody").innerHTML = top_products
      .map(
        (p) => `
      <tr>
        <td>${esc(p.category)}</td>
        <td class="num"><span class="badge badge-info">#${p.profit_rank}</span></td>
        <td><strong>${esc(p.product_name)}</strong></td>
        <td class="num">${p.units_sold}</td>
        <td class="num">${fmtMoney(p.net_revenue)}</td>
        <td class="num pos">${fmtMoney(p.total_profit)}</td>
      </tr>`
      )
      .join("");

    // Top Customers Table
    $("top-customers-table").querySelector("tbody").innerHTML = top_customers
      .map(
        (c) => `
      <tr>
        <td><strong>${esc(c.full_name)}</strong></td>
        <td>${esc(c.region)}</td>
        <td class="num">${c.completed_orders}</td>
        <td class="num">${c.total_units}</td>
        <td class="num"><strong>${fmtMoney(c.lifetime_spend)}</strong></td>
      </tr>`
      )
      .join("");
  }

  function renderMonthlySvg(data) {
    const container = $("monthly-chart");
    if (!data.length) {
      container.innerHTML = `<p class="muted">No monthly data to plot.</p>`;
      return;
    }
    const W = 620;
    const H = 250;
    const padL = 54;
    const padR = 16;
    const padT = 22;
    const padB = 42;
    const chartW = W - padL - padR;
    const chartH = H - padT - padB;
    const maxVal = Math.max(...data.map((d) => d.net_revenue), 100) * 1.15;
    const step = chartW / data.length;
    const barW = Math.max(10, Math.min(28, step * 0.52));

    const yTicks = [0, 0.25, 0.5, 0.75, 1].map((t) => {
      const val = maxVal * t;
      const y = padT + chartH * (1 - t);
      return `<line x1="${padL}" y1="${y}" x2="${W - padR}" y2="${y}" stroke="#e2e8f0" stroke-dasharray="3,3" />
              <text x="${padL - 8}" y="${y + 4}" text-anchor="end" font-size="10" fill="#64748b">$${Math.round(val)}</text>`;
    });

    const profitPts = [];
    const bars = data.map((d, i) => {
      const cx = padL + step * i + step / 2;
      const revH = (d.net_revenue / maxVal) * chartH;
      const revY = padT + chartH - revH;
      const profY = padT + chartH - (d.gross_profit / maxVal) * chartH;
      profitPts.push(`${cx},${profY}`);
      const label = d.sales_month.slice(2); // YY-MM
      const momTxt = d.mom_growth_pct != null ? ` (${d.mom_growth_pct >= 0 ? "+" : ""}${d.mom_growth_pct}%)` : "";
      return `
        <g>
          <title>${esc(d.sales_month)}: Net Rev ${fmtMoney(d.net_revenue)}${momTxt}, Profit ${fmtMoney(d.gross_profit)}</title>
          <rect x="${cx - barW / 2}" y="${revY}" width="${barW}" height="${revH}" rx="4" fill="#3b82f6" opacity="0.88" />
          <circle cx="${cx}" cy="${profY}" r="3.5" fill="#059669" stroke="#fff" stroke-width="1.2" />
          <text x="${cx}" y="${H - 18}" text-anchor="middle" font-size="10" fill="#64748b">${esc(label)}</text>
        </g>`;
    });

    container.innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" class="svg-chart">
        ${yTicks.join("")}
        ${bars.join("")}
        <polyline fill="none" stroke="#059669" stroke-width="2" points="${profitPts.join(" ")}" />
        <g transform="translate(${padL}, 12)">
          <rect width="10" height="10" rx="2" fill="#3b82f6" />
          <text x="14" y="9" font-size="10.5" fill="#475569">Net Revenue</text>
          <circle cx="98" cy="5" r="4" fill="#059669" />
          <text x="107" y="9" font-size="10.5" fill="#475569">Gross Profit</text>
        </g>
      </svg>`;
  }

  function renderCategoryBars(cats) {
    const container = $("category-chart");
    if (!cats.length) {
      container.innerHTML = `<p class="muted">No category data available.</p>`;
      return;
    }
    const maxRev = Math.max(...cats.map((c) => c.net_revenue), 1);
    container.innerHTML = `<div class="cat-bar-list">` +
      cats
        .map((c) => {
          const pct = Math.max(4, Math.round((c.net_revenue / maxRev) * 100));
          const retBadge =
            c.return_rate_pct >= 20
              ? `<span class="badge badge-fail">${c.return_rate_pct}% returns</span>`
              : `<span class="badge badge-pass">${c.return_rate_pct}% returns</span>`;
          return `
          <div class="cat-row">
            <div class="cat-row-top">
              <span>${esc(c.category)}</span>
              <span>${fmtMoney(c.net_revenue)} ${retBadge}</span>
            </div>
            <div class="cat-track"><div class="cat-fill" style="width:${pct}%"></div></div>
            <div class="cat-metrics">
              <span>Profit: <strong>${fmtMoney(c.gross_profit)}</strong> (${c.gross_margin_pct}%)</span>
              <span>Avg Discount: <strong>${c.avg_discount_pct}%</strong></span>
              <span>Orders: ${c.completed_orders} completed / ${c.returned_orders} returned</span>
            </div>
          </div>`;
        })
        .join("") +
      `</div>`;
  }

  // Render Audit
  function renderAudit() {
    const { total_issues, health_status, checks, anomalous_items, anomalous_orders, status_breakdown } = state.audit;

    const pill = $("health-pill");
    pill.textContent = total_issues === 0 ? "Audit: Healthy (0 issues)" : `Audit: ${total_issues} issue(s)`;
    pill.className = `health-pill ${total_issues === 0 ? "health-ok" : "health-warn"}`;

    const banner = $("audit-banner");
    banner.className = `audit-banner ${total_issues === 0 ? "ok" : "fail"}`;
    banner.textContent =
      total_issues === 0
        ? `Status: ${health_status} — All 14 data integrity checks passed with 0 issues.`
        : `Status: ${health_status} — Found ${total_issues} integrity issue(s) across the database. Review or auto-clean below.`;

    $("audit-checks-table").querySelector("tbody").innerHTML = checks
      .map(
        (c) => `
      <tr>
        <td><code>${esc(c.check_name)}</code></td>
        <td>${esc(c.category)}</td>
        <td>${esc(c.description)}</td>
        <td class="num"><strong>${c.issue_count}</strong></td>
        <td><span class="badge ${c.status === "PASS" ? "badge-pass" : "badge-fail"}">${c.status}</span></td>
      </tr>`
      )
      .join("");

    $("status-breakdown-table").querySelector("tbody").innerHTML = status_breakdown
      .map(
        (s) => `
      <tr>
        <td><strong>${esc(s.order_status)}</strong></td>
        <td class="num">${s.order_count}</td>
        <td class="num">${s.pct_of_orders}%</td>
        <td class="num">${fmtMoney(s.net_order_value)}</td>
      </tr>`
      )
      .join("");

    const anomBox = $("anomalies-box");
    const cards = [];
    anomalous_orders.forEach((o) => {
      cards.push(`
        <div class="anomaly-card">
          <div>
            <strong>Order #${o.order_id}</strong> (${esc(o.customer_name || `Customer #${o.customer_id}`)}) &bull; Date: ${esc(o.order_date)}<br/>
            <span class="neg">${esc(o.issue_reason)}</span>
          </div>
          <button class="btn btn-danger btn-sm" onclick="window.__deleteAuditOrder(${o.order_id})">Delete Order</button>
        </div>`);
    });
    anomalous_items.forEach((i) => {
      cards.push(`
        <div class="anomaly-card">
          <div>
            <strong>Item #${i.item_id}</strong> (Order #${i.order_id}, ${esc(i.product_name || `Product #${i.product_id}`)}) &bull; Qty: ${i.quantity}, Disc: ${(i.discount_pct * 100).toFixed(1)}%<br/>
            <span class="neg">${esc(i.issue_reason)}</span>
          </div>
          <button class="btn btn-danger btn-sm" onclick="window.__deleteAuditItem(${i.item_id})">Delete Item</button>
        </div>`);
    });
    anomBox.innerHTML = cards.length
      ? cards.join("")
      : `<p class="muted">No anomalous rows detected. Click "Inject Sample Dirty Rows" to test the Phase 1 audit workflow.</p>`;
  }

  window.__deleteAuditOrder = async (id) => {
    await api(`/api/audit/order/${id}`, { method: "DELETE" });
    showToast(`Deleted order #${id}`);
    await loadAll();
  };

  window.__deleteAuditItem = async (id) => {
    await api(`/api/audit/item/${id}`, { method: "DELETE" });
    showToast(`Deleted item #${id}`);
    await loadAll();
  };

  function renderRecentOrders() {
    const orders = state.tables?.orders || [];
    $("recent-orders-table").querySelector("tbody").innerHTML = orders
      .map(
        (o) => `
      <tr>
        <td>#${o.order_id}</td>
        <td><strong>${esc(o.customer_name || `Customer #${o.customer_id}`)}</strong></td>
        <td>${esc(o.region || "—")}</td>
        <td>${esc(o.order_date)}</td>
        <td class="num">${o.item_lines}</td>
        <td class="num">${o.total_units}</td>
        <td class="num">${fmtMoney(o.net_total)}</td>
        <td>
          <select class="status-select" data-order-id="${o.order_id}">
            <option value="Completed" ${o.order_status === "Completed" ? "selected" : ""}>Completed</option>
            <option value="Returned" ${o.order_status === "Returned" ? "selected" : ""}>Returned</option>
            <option value="Cancelled" ${o.order_status === "Cancelled" ? "selected" : ""}>Cancelled</option>
          </select>
        </td>
      </tr>`
      )
      .join("");

    document.querySelectorAll(".status-select").forEach((sel) => {
      sel.addEventListener("change", async () => {
        const orderId = sel.dataset.orderId;
        try {
          await api(`/api/orders/${orderId}/status`, {
            method: "PATCH",
            body: JSON.stringify({ order_status: sel.value }),
          });
          showToast(`Order #${orderId} updated to ${sel.value}`);
          await Promise.all([loadAnalytics(), loadAudit()]);
        } catch (err) {
          showToast(err.message, true);
        }
      });
    });
  }

  // Event Listeners
  $("btn-apply-filters").addEventListener("click", () => loadAnalytics());
  $("btn-clear-filters").addEventListener("click", () => {
    $("filter-region").value = "All";
    $("filter-category").value = "All";
    $("filter-start").value = "";
    $("filter-end").value = "";
    loadAnalytics();
  });

  $("btn-reset-db").addEventListener("click", async () => {
    await api("/api/reset", { method: "POST" });
    showToast("Database reset to initial seed dataset.");
    await loadAll();
  });

  $("btn-add-line").addEventListener("click", addOrderLineRow);

  $("form-order").addEventListener("submit", async (e) => {
    e.preventDefault();
    const items = Array.from(document.querySelectorAll(".order-line-row")).map((row) => ({
      product_id: Number(row.querySelector(".line-product").value),
      quantity: Number(row.querySelector(".line-qty").value),
      discount_pct: Number(row.querySelector(".line-disc").value) / 100.0,
    }));
    try {
      const res = await api("/api/orders", {
        method: "POST",
        body: JSON.stringify({
          customer_id: Number($("order-customer").value),
          order_date: $("order-date").value,
          order_status: $("order-status").value,
          items,
          allow_unvalidated: $("order-bypass").checked,
        }),
      });
      showToast(res.message);
      await loadAll();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  $("form-customer").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await api("/api/customers", {
        method: "POST",
        body: JSON.stringify({
          full_name: $("cust-name").value,
          email: $("cust-email").value,
          region: $("cust-region").value,
          signup_date: $("cust-signup").value,
        }),
      });
      showToast(res.message);
      e.target.reset();
      $("cust-signup").value = "2026-12-14";
      await loadAll();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  $("form-product").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await api("/api/products", {
        method: "POST",
        body: JSON.stringify({
          product_name: $("prod-name").value,
          category: $("prod-category").value,
          unit_cost: Number($("prod-cost").value),
          selling_price: Number($("prod-price").value),
        }),
      });
      showToast(res.message);
      e.target.reset();
      await loadAll();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  $("csv-file").addEventListener("change", async (e) => {
    const file = e.target.files[0];
    if (file) {
      $("csv-text").value = await file.text();
    }
  });

  $("btn-sample-csv").addEventListener("click", () => {
    const target = $("csv-target").value;
    if (target === "orders") {
      $("csv-text").value =
        "customer_id,order_date,order_status,product_id,quantity,discount_pct\n" +
        "1,2026-12-14,Completed,1,2,0.05\n" +
        "2,2026-12-14,Completed,5,1,0.00\n" +
        "4,2026-12-14,Returned,10,1,0.30";
    } else if (target === "customers") {
      $("csv-text").value =
        "full_name,email,region,signup_date\n" +
        "Rohan Mehta,rohan.mehta@example.com,West,2026-12-10\n" +
        "Clara Diaz,clara.diaz@example.com,East,2026-12-12";
    } else {
      $("csv-text").value =
        "product_name,category,unit_cost,selling_price\n" +
        "Webcam 4K Pro,Electronics,42.00,119.00\n" +
        "Wool Travel Scarf,Apparel,16.00,48.00";
    }
  });

  $("form-csv").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const res = await api("/api/import-csv", {
        method: "POST",
        body: JSON.stringify({
          target: $("csv-target").value,
          csv_text: $("csv-text").value,
          allow_unvalidated: $("csv-bypass").checked,
        }),
      });
      showToast(res.message);
      await loadAll();
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Audit Buttons
  $("btn-inject-issues").addEventListener("click", async () => {
    const res = await api("/api/audit/inject-sample-issues", { method: "POST" });
    showToast(res.message);
    await loadAll();
  });

  $("btn-auto-clean").addEventListener("click", async () => {
    const res = await api("/api/audit/auto-clean", { method: "POST" });
    showToast(res.message);
    await loadAll();
  });

  $("btn-refresh-audit").addEventListener("click", loadAudit);

  // SQL Viewer & Playground
  $("sql-file-select").addEventListener("change", (e) => {
    $("sql-file-viewer").textContent = state.sqlFiles?.[e.target.value] || "";
  });

  $("sql-preset-select").addEventListener("change", (e) => {
    if (PRESET_QUERIES[e.target.value]) {
      $("sql-query-input").value = PRESET_QUERIES[e.target.value];
    }
  });

  $("btn-run-sql").addEventListener("click", async () => {
    const query = $("sql-query-input").value.trim();
    if (!query) return;
    try {
      const res = await api("/api/sql/run", {
        method: "POST",
        body: JSON.stringify({ query }),
      });
      $("sql-run-status").textContent = `Returned ${res.row_count} row(s).`;
      const tbl = $("sql-result-table");
      tbl.querySelector("thead").innerHTML =
        "<tr>" + res.columns.map((c) => `<th>${esc(c)}</th>`).join("") + "</tr>";
      tbl.querySelector("tbody").innerHTML = res.rows
        .map(
          (r) =>
            "<tr>" + res.columns.map((c) => `<td>${esc(r[c])}</td>`).join("") + "</tr>"
        )
        .join("");
    } catch (err) {
      $("sql-run-status").textContent = err.message;
      showToast(err.message, true);
    }
  });

  // Init
  async function init() {
    $("order-date").value = "2026-12-14";
    $("cust-signup").value = "2026-12-14";
    $("sql-query-input").value = PRESET_QUERIES.monthly;
    await loadAll();
    addOrderLineRow();
    await loadSqlFiles();
  }

  init().catch((err) => showToast(err.message, true));
})();
