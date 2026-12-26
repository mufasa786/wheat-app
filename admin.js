const keyInput = document.querySelector("#adminKey");
const authForm = document.querySelector("#authForm");
const authCard = document.querySelector("#authCard");
const dashboard = document.querySelector("#dashboard");
const authError = document.querySelector("#authError");
const toast = document.querySelector("#toast");
const statuses = ["confirmed", "preparing", "out_for_delivery", "delivered", "cancelled"];
let adminKey = sessionStorage.getItem("wg_admin_key") || "";

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[char]));
}
function notify(message) {
  toast.textContent = message;
  toast.classList.add("show");
  window.setTimeout(() => toast.classList.remove("show"), 2400);
}
async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { "Content-Type": "application/json", "X-Admin-Key": adminKey, ...(options.headers || {}) }
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.detail || "Request failed.");
  return data;
}
function metric(label, value) {
  return '<article class="metric"><span>' + escapeHtml(label) + '</span><strong>' + escapeHtml(value) + '</strong></article>';
}
async function loadDashboard() {
  try {
    const [summary, products, orders] = await Promise.all([
      api("/api/admin/summary"), api("/api/admin/products"), api("/api/admin/orders")
    ]);
    document.querySelector("#metrics").innerHTML = [
      metric("Active products", summary.active_products),
      metric("Total demo orders", summary.total_orders),
      metric("Paid demo revenue", "₹" + Number(summary.paid_revenue).toLocaleString("en-IN")),
      metric("Low-stock products", summary.low_stock_products)
    ].join("");
    document.querySelector("#productRows").innerHTML = products.map((product) => \`
      <tr data-product="\${escapeHtml(product.id)}">
        <td><strong>\${escapeHtml(product.emoji)} \${escapeHtml(product.name)}</strong><small>\${escapeHtml(product.id)}</small></td>
        <td>\${escapeHtml(product.category)}</td>
        <td><input class="table-input" type="number" min="0" step="1" value="\${product.price}" data-field="price" aria-label="Price for \${escapeHtml(product.name)}"></td>
        <td><input class="table-input" type="number" min="0" step="1" value="\${product.stock}" data-field="stock" aria-label="Stock for \${escapeHtml(product.name)}"></td>
        <td><button class="save-button" data-save-product="\${escapeHtml(product.id)}">Save</button></td>
      </tr>\`).join("");
    document.querySelector("#orderList").innerHTML = orders.length ? orders.map((order) => \`
      <article class="order-card" data-order="\${escapeHtml(order.id)}">
        <div><h3>\${escapeHtml(order.customer_name)} · \${escapeHtml(order.id)}</h3>
          <span class="status">\${escapeHtml(order.payment_status)} · \${escapeHtml(order.status)}</span>
          <p>\${escapeHtml(order.address)}, \${escapeHtml(order.city)} — \${escapeHtml(order.pin)}<br>\${escapeHtml(order.phone)}</p>
          <p>\${(order.items || []).map((item) => escapeHtml(item.product_name) + " / " + escapeHtml(item.grind) + " × " + item.quantity).join(" · ")}</p>
        </div>
        <div class="order-side"><strong>₹\${Number(order.subtotal).toLocaleString("en-IN")}</strong>
          <select data-order-status aria-label="Update status for \${escapeHtml(order.id)}">
            \${statuses.map((status) => '<option value="' + status + '"' + (status === order.status ? " selected" : "") + ">" + status.replaceAll("_", " ") + "</option>").join("")}
          </select>
        </div>
      </article>\`).join("") : '<p class="muted">No demo orders yet. Place an order from the storefront to see it here.</p>';
    document.querySelector("#lastUpdated").textContent = "Updated " + new Date().toLocaleTimeString();
    authError.textContent = "";
    authCard.hidden = true;
    dashboard.hidden = false;
  } catch (error) {
    authCard.hidden = false;
    dashboard.hidden = true;
    authError.textContent = error.message;
  }
}
authForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  adminKey = keyInput.value.trim();
  if (!adminKey) return;
  await loadDashboard();
  if (!dashboard.hidden) sessionStorage.setItem("wg_admin_key", adminKey);
});
document.querySelector("#refreshButton").addEventListener("click", loadDashboard);
document.querySelector("#lockButton").addEventListener("click", () => {
  sessionStorage.removeItem("wg_admin_key");
  adminKey = "";
  keyInput.value = "";
  dashboard.hidden = true;
  authCard.hidden = false;
});
document.querySelector("#productRows").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-save-product]");
  if (!button) return;
  const row = button.closest("tr");
  const payload = {};
  row.querySelectorAll("[data-field]").forEach((input) => payload[input.dataset.field] = Number(input.value));
  try {
    await api("/api/admin/products/" + encodeURIComponent(button.dataset.saveProduct), {
      method: "PATCH", body: JSON.stringify(payload)
    });
    notify("Product updated.");
    await loadDashboard();
  } catch (error) { notify(error.message); }
});
document.querySelector("#orderList").addEventListener("change", async (event) => {
  const select = event.target.closest("[data-order-status]");
  if (!select) return;
  const id = select.closest("[data-order]").dataset.order;
  try {
    await api("/api/admin/orders/" + encodeURIComponent(id), {
      method: "PATCH", body: JSON.stringify({ status: select.value })
    });
    notify("Order status updated.");
    await loadDashboard();
  } catch (error) { notify(error.message); }
});
if (adminKey) {
  keyInput.value = adminKey;
  loadDashboard();
}