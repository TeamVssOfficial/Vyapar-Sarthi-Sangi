import { API } from "../api.js";

export async function renderPOSBilling(container) {
  const activeIndustry = (localStorage.getItem("vss_active_business_industry") || "").toLowerCase();
  const isRestaurantOwner = activeIndustry.includes("restaurant") || activeIndustry.includes("food");
  let activeTab = (window.location.hash.includes("restaurant") || isRestaurantOwner) ? "restaurant" : "pos";
  let dashboard = {};
  let products = [];
  let categories = [];
  let customers = [];
  let bills = [];
  let posSettings = {};
  let cart = []; // { product_id, name, sku, image_url, unit, unit_price, qty, discount, max_stock, tax_rate }
  let searchQuery = "";
  let selectedCategory = "ALL";
  let sortMode = "frequently_sold";
  let lastCreatedBill = null;
  let billIdempotencyKey = `bill_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;

  container.innerHTML = `<div style="padding: 40px; text-align: center; color: #64748B;">Loading Vyapar Billing & Smart POS...</div>`;

  async function refreshCoreData() {
    const [dashRes, prodRes, custRes, setRes] = await Promise.all([
      API.posDashboard().catch(() => ({})),
      API.posListProducts({ include_inactive: "true", sort_by: sortMode }).catch(() => ({ products: [], categories: [] })),
      API.posListCustomers().catch(() => []),
      API.posGetSettings().catch(() => ({}))
    ]);
    dashboard = dashRes || {};
    products = prodRes?.products || [];
    categories = prodRes?.categories || [];
    customers = Array.isArray(custRes) ? custRes : [];
    posSettings = setRes || {};
  }

  await refreshCoreData();

  function formatMoney(v) {
    return `₹${Number(v || 0).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
  }

  function renderLayout() {
    container.innerHTML = `
      <div style="max-width: 1440px; margin: 0 auto; font-family: 'Inter', sans-serif;">
        <!-- Header -->
        <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; margin-bottom: 18px;">
          <div>
            <div style="font-size: 11px; font-weight: 800; color: #E99A3A; text-transform: uppercase; letter-spacing: 0.8px;">Smart Billing. Automatic Inventory. Digital Orders.</div>
            <div style="display: flex; align-items: center; gap: 8px; flex-wrap: wrap;">
              <h1 style="font-size: 22px; font-weight: 800; color: #14233D; margin: 2px 0 0 0; font-family: 'Manrope', sans-serif;">Vyapar Billing & Smart POS</h1>
              ${isRestaurantOwner ? `<span style="background: #FFF7ED; color: #C2410C; border: 1px solid #FDBA74; font-size: 11px; font-weight: 800; padding: 3px 10px; border-radius: 20px;">🍽️ Restaurant Owner Mode</span>` : ""}
            </div>
          </div>
          <div style="display: flex; gap: 8px; flex-wrap: wrap;">
            <button id="pos-btn-new-bill" class="btn btn-saffron" style="font-size: 12px; padding: 8px 14px; font-weight: 800;">+ New Bill</button>
            <button id="pos-btn-sync-inv" class="btn btn-outline" style="font-size: 12px; padding: 8px 14px; font-weight: 700;">↻ Sync Inventory</button>
            <button id="pos-btn-open-settings" class="btn btn-outline" style="font-size: 12px; padding: 8px 14px; font-weight: 700;">⚙ POS Settings</button>
          </div>
        </div>

        <!-- KPI Strip -->
        <div class="pos-kpi-grid">
          <div style="background: #fff; border: 1px solid #E2E8F0; border-left: 4px solid #31856C; border-radius: 10px; padding: 12px 14px;">
            <div style="font-size: 11px; color: #64748B; font-weight: 700;">SALES TODAY</div>
            <div style="font-size: 20px; font-weight: 800; color: #14233D; margin-top: 2px;">${formatMoney(dashboard.sales_today)}</div>
          </div>
          <div style="background: #fff; border: 1px solid #E2E8F0; border-left: 4px solid #14233D; border-radius: 10px; padding: 12px 14px;">
            <div style="font-size: 11px; color: #64748B; font-weight: 700;">TOTAL REVENUE</div>
            <div style="font-size: 20px; font-weight: 800; color: #14233D; margin-top: 2px;">${formatMoney(dashboard.total_revenue)}</div>
          </div>
          <div style="background: #fff; border: 1px solid #E2E8F0; border-left: 4px solid #E99A3A; border-radius: 10px; padding: 12px 14px;">
            <div style="font-size: 11px; color: #64748B; font-weight: 700;">PENDING OFFLINE DUES</div>
            <div style="font-size: 20px; font-weight: 800; color: #D97706; margin-top: 2px;">${formatMoney(dashboard.pending_payments)}</div>
          </div>
          <div style="background: #fff; border: 1px solid #E2E8F0; border-left: 4px solid #EF4444; border-radius: 10px; padding: 12px 14px;">
            <div style="font-size: 11px; color: #64748B; font-weight: 700;">LOW STOCK ALERTS</div>
            <div style="font-size: 20px; font-weight: 800; color: #DC2626; margin-top: 2px;">${dashboard.low_stock_count || 0} Items</div>
          </div>
          <div style="background: #fff; border: 1px solid #E2E8F0; border-left: 4px solid #3B82F6; border-radius: 10px; padding: 12px 14px;">
            <div style="font-size: 11px; color: #64748B; font-weight: 700;">ACTIVE QR ORDERS</div>
            <div style="font-size: 20px; font-weight: 800; color: #2563EB; margin-top: 2px;">${dashboard.active_qr_orders || 0} Orders</div>
          </div>
        </div>

        <!-- Navigation Tabs -->
        <div class="pos-tabs-bar">
          ${(isRestaurantOwner
            ? [
                ["restaurant", "🍽️ Restaurant Menu & QR Orders"],
                ["pos", "🧾 Table / Counter Billing"],
                ["products", "📦 Kitchen Stock & Items"],
                ["bills", "📄 Bills & Offline Payments"],
                ["customers", "👥 Customers"],
                ["excel", "📊 Excel Import & Sync"]
              ]
            : [
                ["pos", "🧾 POS Billing"],
                ["excel", "📊 Excel Import & Sync"],
                ["products", "📦 Products & Stock"],
                ["bills", "📄 Bills & Offline Payments"],
                ["customers", "👥 Customers"],
                ...(posSettings.restaurant_mode_enabled ? [["restaurant", "🍽️ Restaurant & QR Orders"]] : [])
              ]
          ).map(([key, label]) => `
            <button class="pos-tab-btn" data-tab="${key}" style="padding: 9px 15px; border-radius: 8px; border: none; font-size: 12.5px; font-weight: 700; cursor: pointer; white-space: nowrap; background: ${activeTab === key ? "#14233D" : "transparent"}; color: ${activeTab === key ? "#FFFFFF" : "#475569"};">
              ${label}
            </button>
          `).join("")}
        </div>

        <!-- Active Tab Content -->
        <div id="pos-tab-body"></div>

        <!-- Reusable Modal Container -->
        <div id="pos-modal-host"></div>
      </div>
    `;

    container.querySelectorAll(".pos-tab-btn").forEach(btn => {
      btn.onclick = () => {
        activeTab = btn.getAttribute("data-tab");
        renderLayout();
      };
    });

    container.querySelector("#pos-btn-new-bill").onclick = () => {
      activeTab = "pos";
      cart = [];
      lastCreatedBill = null;
      billIdempotencyKey = `bill_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
      renderLayout();
    };

    container.querySelector("#pos-btn-sync-inv").onclick = async () => {
      try {
        const res = await API.posSyncFromInventory();
        alert(res.message);
        await refreshCoreData();
        renderLayout();
      } catch (err) {
        alert("Sync error: " + err.message);
      }
    };

    container.querySelector("#pos-btn-open-settings").onclick = () => openSettingsModal();

    const bodyEl = container.querySelector("#pos-tab-body");
    if (activeTab === "pos") renderPOSTab(bodyEl);
    else if (activeTab === "excel") renderExcelTab(bodyEl);
    else if (activeTab === "products") renderProductsTab(bodyEl);
    else if (activeTab === "bills") renderBillsTab(bodyEl);
    else if (activeTab === "customers") renderCustomersTab(bodyEl);
    else if (activeTab === "restaurant") renderRestaurantTab(bodyEl);
  }

  // ===================================================================
  // TAB 1: POS PRODUCT SELECTION & LIVE BILL BUILDER
  // ===================================================================
  function renderPOSTab(el) {
    const activeProducts = products.filter(p => p.is_active !== false);
    const filtered = activeProducts.filter(p => {
      if (selectedCategory !== "ALL" && (p.category || "") !== selectedCategory) return false;
      if (searchQuery.trim()) {
        const q = searchQuery.trim().toLowerCase();
        return (p.name || "").toLowerCase().includes(q) || (p.sku || "").toLowerCase().includes(q) || (p.barcode || "").toLowerCase().includes(q);
      }
      return true;
    });

    if (sortMode === "frequently_sold") {
      filtered.sort((a, b) => (b.sales_count || 0) - (a.sales_count || 0));
    } else if (sortMode === "recent") {
      filtered.sort((a, b) => new Date(b.created_at || 0) - new Date(a.created_at || 0));
    }

    const renderProductsGridHtml = () => {
      const activeList = products.filter(p => p.is_active !== false);
      const q = (searchQuery || "").trim().toLowerCase();
      const filteredList = activeList.filter(p => {
        if (selectedCategory !== "ALL" && p.category !== selectedCategory) return false;
        if (!q) return true;
        return (p.name || "").toLowerCase().includes(q) || (p.sku || "").toLowerCase().includes(q) || (p.barcode || "").toLowerCase().includes(q);
      });
      if (filteredList.length === 0) {
        return `
          <div style="padding: 40px 20px; text-align: center; color: #64748B; background: #F8FAFC; border-radius: 10px;">
            <div style="font-size: 28px; margin-bottom: 8px;">🛒</div>
            <div style="font-weight: 700; color: #14233D;">No Products Found</div>
            <p style="font-size: 12px; margin: 6px 0 14px 0;">Import products from Excel or add your first product manually.</p>
            <button id="pos-empty-import-btn" class="btn btn-saffron" style="font-size: 12px; padding: 8px 16px;">Import from Excel</button>
          </div>
        `;
      }
      return `
        <div class="pos-prod-grid">
          ${filteredList.map(p => {
            const outOfStock = !posSettings.allow_negative_stock && (p.current_stock || 0) <= 0;
            return `
              <div class="pos-prod-card" style="border: 1px solid ${p.is_low_stock ? "#FCA5A5" : "#E2E8F0"}; border-radius: 10px; padding: 10px; display: flex; flex-direction: column; justify-content: space-between; background: #fff; transition: box-shadow 0.15s;">
                <div>
                  <div style="position: relative; height: 96px; background: #F7F6F2; border-radius: 8px; overflow: hidden; margin-bottom: 8px; display: flex; align-items: center; justify-content: center;">
                    ${p.image_url
                      ? `<img src="${p.image_url}" alt="${p.name}" style="width: 100%; height: 100%; object-fit: cover;" onerror="this.style.display='none'; this.nextElementSibling.style.display='flex';" />
                         <div style="display: none; width: 100%; height: 100%; align-items: center; justify-content: center; font-size: 26px; color: #94A3B8;">📦</div>`
                      : `<div style="font-size: 26px; color: #94A3B8;">📦</div>`
                    }
                    <span style="position: absolute; top: 5px; right: 5px; font-size: 10px; font-weight: 800; padding: 2px 6px; border-radius: 10px; background: ${p.current_stock <= 0 ? "#FEE2E2" : (p.is_low_stock ? "#FEF3C7" : "#DCFCE7")}; color: ${p.current_stock <= 0 ? "#DC2626" : (p.is_low_stock ? "#B45309" : "#15803D")};">
                      ${p.current_stock} ${p.unit}
                    </span>
                  </div>
                  <div style="font-size: 10px; color: #748197; font-weight: 700; text-transform: uppercase;">${p.category}</div>
                  <div style="font-size: 13px; font-weight: 800; color: #14233D; margin: 2px 0 4px 0; line-height: 1.25;">${p.name}</div>
                  <div style="font-size: 14px; font-weight: 800; color: #31856C;">₹${Number(p.selling_price).toFixed(2)}</div>
                </div>
                <button class="pos-add-to-bill" data-id="${p.id}" ${outOfStock ? "disabled" : ""} style="margin-top: 8px; width: 100%; padding: 7px; border-radius: 7px; border: none; font-size: 12px; font-weight: 700; cursor: ${outOfStock ? "not-allowed" : "pointer"}; background: ${outOfStock ? "#E2E8F0" : "#14233D"}; color: ${outOfStock ? "#94A3B8" : "#fff"};">
                  ${outOfStock ? "Out of Stock" : "+ Add to Bill"}
                </button>
              </div>
            `;
          }).join("")}
        </div>
      `;
    };

    const subtotal = cart.reduce((s, it) => s + it.unit_price * it.qty, 0);
    const itemDisc = cart.reduce((s, it) => s + (it.discount || 0), 0);
    const taxSum = cart.reduce((s, it) => s + Math.max(0, it.unit_price * it.qty - (it.discount || 0)) * ((it.tax_rate || posSettings.default_tax_rate || 0) / 100), 0);

    el.innerHTML = `
      <div class="pos-main-split">
        <!-- LEFT: PRODUCT SELECTION GRID -->
        <div style="background: #fff; border: 1px solid #E2E8F0; border-radius: 12px; padding: 16px;">
          <div style="display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 12px;">
            <input id="pos-search-input" type="text" value="${searchQuery.replace(/"/g, "&quot;")}" placeholder="🔍 Search product name, SKU, or barcode..." style="flex: 1; min-width: 200px; padding: 9px 12px; border: 1px solid #CBD5E1; border-radius: 8px; font-size: 13px;" />
            <select id="pos-sort-select" style="padding: 9px 12px; border: 1px solid #CBD5E1; border-radius: 8px; font-size: 12.5px; font-weight: 600;">
              <option value="frequently_sold" ${sortMode === "frequently_sold" ? "selected" : ""}>🔥 Frequently Sold</option>
              <option value="recent" ${sortMode === "recent" ? "selected" : ""}>🆕 Recently Added</option>
            </select>
            <button id="pos-btn-auto-images" class="btn btn-outline" style="font-size: 12px; padding: 8px 12px; font-weight: 700; white-space: nowrap;" title="Automatically search online for missing product photos">🖼️ Auto-Fetch Images</button>
          </div>

          <!-- Category Pills -->
          <div style="display: flex; gap: 6px; overflow-x: auto; padding-bottom: 8px; margin-bottom: 12px;">
            ${["ALL", ...categories].map(c => `
              <button class="pos-cat-pill" data-cat="${c}" style="padding: 5px 12px; border-radius: 18px; font-size: 11.5px; font-weight: 700; white-space: nowrap; cursor: pointer; border: 1px solid ${selectedCategory === c ? "#14233D" : "#E2E8F0"}; background: ${selectedCategory === c ? "#14233D" : "#F8FAFC"}; color: ${selectedCategory === c ? "#fff" : "#475569"};">
                ${c}
              </button>
            `).join("")}
          </div>

          <!-- Product Cards Grid -->
          <div id="pos-products-grid-area">
            ${renderProductsGridHtml()}
          </div>
        </div>

        <!-- RIGHT: CURRENT BILL BUILDER -->
        <div style="background: #fff; border: 1px solid #E2E8F0; border-top: 4px solid #E99A3A; border-radius: 12px; padding: 16px;">
          <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
            <h3 style="font-size: 16px; font-weight: 800; color: #14233D; margin: 0;">Current Bill (${cart.length} items)</h3>
            ${cart.length > 0 ? `<button id="pos-clear-cart" style="background: none; border: none; color: #DC2626; font-size: 11.5px; font-weight: 700; cursor: pointer;">Clear All</button>` : ""}
          </div>

          <!-- Customer Selection -->
          <div style="background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 8px; padding: 10px; margin-bottom: 12px;">
            <label style="font-size: 10.5px; font-weight: 800; color: #64748B; text-transform: uppercase;">Customer Details</label>
            <div class="pos-form-two-col" style="margin-top: 6px;">
              <input id="bill-cust-name" type="text" placeholder="Customer Name" value="Walk-in Customer" style="padding: 7px 9px; border: 1px solid #CBD5E1; border-radius: 6px; font-size: 12px;" />
              <input id="bill-cust-phone" type="tel" placeholder="Phone (for WhatsApp)" style="padding: 7px 9px; border: 1px solid #CBD5E1; border-radius: 6px; font-size: 12px;" />
            </div>
            ${customers.length > 0 ? `
              <select id="bill-cust-select" style="width: 100%; margin-top: 6px; padding: 6px 8px; border: 1px solid #CBD5E1; border-radius: 6px; font-size: 11.5px;">
                <option value="">-- Or pick saved customer --</option>
                ${customers.map(c => `<option value="${c.id}" data-name="${c.name}" data-phone="${c.phone}">${c.name} ${c.phone ? `(${c.phone})` : ""}</option>`).join("")}
              </select>
            ` : ""}
          </div>

          <!-- Cart Items List -->
          <div style="max-height: 260px; overflow-y: auto; margin-bottom: 12px; display: flex; flex-direction: column; gap: 8px;">
            ${cart.length === 0 ? `<div style="padding: 24px; text-align: center; color: #94A3B8; font-size: 12.5px; border: 1px dashed #CBD5E1; border-radius: 8px;">Click "+ Add to Bill" on products to build invoice.</div>` : cart.map((it, idx) => `
              <div style="border: 1px solid #E2E8F0; border-radius: 8px; padding: 8px 10px; display: flex; flex-direction: column; gap: 6px;">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                  <span style="font-size: 12.5px; font-weight: 800; color: #14233D;">${it.name}</span>
                  <button class="cart-rem" data-idx="${idx}" style="background: none; border: none; color: #EF4444; font-weight: 800; cursor: pointer;">×</button>
                </div>
                <div style="display: flex; justify-content: space-between; align-items: center; gap: 6px;">
                  <div style="display: flex; align-items: center; gap: 4px;">
                    <button class="cart-dec" data-idx="${idx}" style="width: 24px; height: 24px; border: 1px solid #CBD5E1; border-radius: 5px; background: #fff; font-weight: 800; cursor: pointer;">-</button>
                    <input class="cart-qty-input" data-idx="${idx}" type="number" min="0.1" step="any" value="${it.qty}" style="width: 48px; text-align: center; padding: 3px; border: 1px solid #CBD5E1; border-radius: 5px; font-size: 12px; font-weight: 700;" />
                    <button class="cart-inc" data-idx="${idx}" style="width: 24px; height: 24px; border: none; border-radius: 5px; background: #14233D; color: #fff; font-weight: 800; cursor: pointer;">+</button>
                  </div>
                  <div style="display: flex; align-items: center; gap: 4px; font-size: 11.5px;">
                    <span>₹</span>
                    <input class="cart-price-input" data-idx="${idx}" type="number" min="0" step="any" value="${it.unit_price}" style="width: 64px; padding: 3px 5px; border: 1px solid #CBD5E1; border-radius: 5px; font-size: 12px; text-align: right;" />
                  </div>
                  <div style="font-size: 12.5px; font-weight: 800; color: #31856C;">
                    ₹${(it.unit_price * it.qty - (it.discount || 0)).toFixed(2)}
                  </div>
                </div>
              </div>
            `).join("")}
          </div>

          <!-- Totals & Offline Payment Controls -->
          <div style="border-top: 1px solid #E2E8F0; padding-top: 10px; font-size: 12.5px;">
            <div style="display: flex; justify-content: space-between; margin-bottom: 4px;">
              <span style="color: #64748B;">Subtotal</span>
              <b>${formatMoney(subtotal)}</b>
            </div>
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;">
              <span style="color: #64748B;">Extra Bill Discount (₹)</span>
              <input id="bill-discount-input" type="number" min="0" value="0" style="width: 85px; padding: 4px 6px; border: 1px solid #CBD5E1; border-radius: 6px; text-align: right; font-size: 12px;" />
            </div>
            <div style="display: flex; justify-content: space-between; margin-bottom: 6px;">
              <span style="color: #64748B;">Tax / GST</span>
              <b>${formatMoney(taxSum)}</b>
            </div>
            <div style="display: flex; justify-content: space-between; font-size: 17px; font-weight: 900; color: #14233D; padding: 8px 0; border-top: 1px dashed #CBD5E1; border-bottom: 1px dashed #CBD5E1; margin-bottom: 10px;">
              <span>Grand Total</span>
              <span id="bill-grand-total">${formatMoney(subtotal - itemDisc + taxSum)}</span>
            </div>

            <!-- Offline Payment Recording -->
            <div style="background: #F7F6F2; border: 1px solid #E2E8F0; border-radius: 8px; padding: 10px; margin-bottom: 12px;">
              <div style="font-size: 10.5px; font-weight: 800; color: #14233D; text-transform: uppercase; margin-bottom: 6px;">Offline Counter Payment (Optional Now)</div>
              <div class="pos-form-two-col">
                <select id="bill-pay-method" style="padding: 7px; border: 1px solid #CBD5E1; border-radius: 6px; font-size: 12px; font-weight: 600;">
                  <option value="NONE">Unpaid (Pay Later)</option>
                  <option value="CASH">Cash at Counter</option>
                  <option value="UPI_COUNTER">UPI at Shop Counter</option>
                  <option value="CARD_MACHINE">Card Machine</option>
                  <option value="OTHER">Other Offline</option>
                </select>
                <input id="bill-pay-amount" type="number" min="0" step="any" placeholder="Amount Received ₹" value="0" style="padding: 7px; border: 1px solid #CBD5E1; border-radius: 6px; font-size: 12px;" />
              </div>
              <div style="font-size: 10.5px; color: #64748B; margin-top: 5px;">Bills are never marked Paid automatically unless offline amount is received.</div>
            </div>

            <button id="btn-confirm-bill" ${cart.length === 0 ? "disabled" : ""} class="btn btn-saffron" style="width: 100%; padding: 12px; font-size: 13.5px; font-weight: 800; justify-content: center;">
              ✓ Confirm Sale & Generate Bill
            </button>
          </div>

          ${lastCreatedBill ? `
            <div style="margin-top: 14px; background: #ECFDF5; border: 1px solid #6EE7B7; border-radius: 10px; padding: 12px;">
              <div style="font-size: 12.5px; font-weight: 800; color: #065F46; margin-bottom: 6px;">✓ Bill ${lastCreatedBill.bill_number} Created! (Stock Deducted)</div>
              <div style="display: flex; gap: 6px; flex-wrap: wrap;">
                <button class="btn-last-pdf btn btn-outline" data-fmt="a4" style="font-size: 11px; padding: 5px 10px;">⬇ A4 PDF</button>
                <button class="btn-last-pdf btn btn-outline" data-fmt="80mm" style="font-size: 11px; padding: 5px 10px;">🧾 80mm</button>
                <button class="btn-last-pdf btn btn-outline" data-fmt="58mm" style="font-size: 11px; padding: 5px 10px;">🧾 58mm</button>
                <button id="btn-last-wa" class="btn" style="background: #25D366; color: #fff; font-size: 11px; padding: 5px 10px;">📱 WhatsApp Share</button>
              </div>
            </div>
          ` : ""}
        </div>
      </div>
    `;

    const wireGridActions = () => {
      const emptyImportBtn = el.querySelector("#pos-empty-import-btn");
      if (emptyImportBtn) emptyImportBtn.onclick = () => { activeTab = "excel"; renderLayout(); };

      el.querySelectorAll(".pos-add-to-bill").forEach(btn => {
        btn.onclick = () => {
          const pid = btn.getAttribute("data-id");
          const prod = products.find(p => p.id === pid);
          if (!prod) return;
          const existing = cart.find(c => c.product_id === pid);
          if (existing) {
            if (!posSettings.allow_negative_stock && existing.qty + 1 > prod.current_stock) {
              alert(`Only ${prod.current_stock} ${prod.unit} available in stock.`);
              return;
            }
            existing.qty += 1;
          } else {
            cart.push({
              product_id: prod.id,
              name: prod.name,
              sku: prod.sku,
              unit: prod.unit,
              unit_price: Number(prod.selling_price),
              qty: 1,
              discount: 0,
              max_stock: Number(prod.current_stock),
              tax_rate: Number(prod.tax_rate || posSettings.default_tax_rate || 0)
            });
          }
          renderPOSTab(el);
        };
      });
    };

    // Wire events (only update #pos-products-grid-area on search typing so #pos-search-input keeps focus!)
    const searchEl = el.querySelector("#pos-search-input");
    searchEl.oninput = (e) => {
      searchQuery = e.target.value;
      const gridArea = el.querySelector("#pos-products-grid-area");
      if (gridArea) {
        gridArea.innerHTML = renderProductsGridHtml();
        wireGridActions();
      }
    };
    el.querySelector("#pos-sort-select").onchange = (e) => { sortMode = e.target.value; renderPOSTab(el); };
    el.querySelector("#pos-btn-auto-images").onclick = async (e) => {
      const btn = e.currentTarget;
      btn.disabled = true;
      btn.textContent = "⏳ Fetching Images...";
      try {
        const res = await API.posAutoFetchImages(true);
        alert(res.message);
        await refreshCoreData();
        renderLayout();
      } catch (err) {
        alert("Image fetch failed: " + err.message);
        btn.disabled = false;
        btn.textContent = "🖼️ Auto-Fetch Images";
      }
    };
    el.querySelectorAll(".pos-cat-pill").forEach(btn => {
      btn.onclick = () => { selectedCategory = btn.getAttribute("data-cat"); renderPOSTab(el); };
    });

    wireGridActions();

    const clearBtn = el.querySelector("#pos-clear-cart");
    if (clearBtn) clearBtn.onclick = () => { cart = []; renderPOSTab(el); };

    const custSel = el.querySelector("#bill-cust-select");
    if (custSel) {
      custSel.onchange = () => {
        const opt = custSel.options[custSel.selectedIndex];
        if (opt && opt.value) {
          el.querySelector("#bill-cust-name").value = opt.getAttribute("data-name") || "";
          el.querySelector("#bill-cust-phone").value = opt.getAttribute("data-phone") || "";
        }
      };
    }

    el.querySelectorAll(".cart-rem").forEach(b => b.onclick = () => { cart.splice(Number(b.getAttribute("data-idx")), 1); renderPOSTab(el); });
    el.querySelectorAll(".cart-dec").forEach(b => b.onclick = () => {
      const i = Number(b.getAttribute("data-idx"));
      cart[i].qty = Math.max(0.1, Number((cart[i].qty - 1).toFixed(2)));
      renderPOSTab(el);
    });
    el.querySelectorAll(".cart-inc").forEach(b => b.onclick = () => {
      const i = Number(b.getAttribute("data-idx"));
      if (!posSettings.allow_negative_stock && cart[i].qty + 1 > cart[i].max_stock) {
        alert(`Only ${cart[i].max_stock} available in stock.`);
        return;
      }
      cart[i].qty = Number((cart[i].qty + 1).toFixed(2));
      renderPOSTab(el);
    });
    el.querySelectorAll(".cart-qty-input").forEach(inp => inp.onchange = () => {
      const i = Number(inp.getAttribute("data-idx"));
      const val = Math.max(0.1, Number(inp.value || 1));
      if (!posSettings.allow_negative_stock && val > cart[i].max_stock) {
        alert(`Only ${cart[i].max_stock} available in stock.`);
        inp.value = cart[i].qty;
        return;
      }
      cart[i].qty = val;
      renderPOSTab(el);
    });
    el.querySelectorAll(".cart-price-input").forEach(inp => inp.onchange = () => {
      const i = Number(inp.getAttribute("data-idx"));
      cart[i].unit_price = Math.max(0, Number(inp.value || 0));
      renderPOSTab(el);
    });

    const discInp = el.querySelector("#bill-discount-input");
    const payMethodSel = el.querySelector("#bill-pay-method");
    const payAmtInp = el.querySelector("#bill-pay-amount");
    const grandTotalEl = el.querySelector("#bill-grand-total");

    const computeGrand = () => Math.max(0, subtotal - itemDisc - Number(discInp.value || 0) + taxSum);
    discInp.oninput = () => { grandTotalEl.innerText = formatMoney(computeGrand()); };
    payMethodSel.onchange = () => {
      if (payMethodSel.value !== "NONE" && Number(payAmtInp.value || 0) === 0) {
        payAmtInp.value = computeGrand().toFixed(2);
      } else if (payMethodSel.value === "NONE") {
        payAmtInp.value = "0";
      }
    };

    el.querySelector("#btn-confirm-bill").onclick = async () => {
      const btn = el.querySelector("#btn-confirm-bill");
      btn.disabled = true;
      btn.innerText = "Creating Bill & Deducting Stock...";
      try {
        const custSelEl = el.querySelector("#bill-cust-select");
        const bill = await API.posCreateBill({
          items: cart.map(c => ({ product_id: c.product_id, qty: c.qty, unit_price: c.unit_price, discount: c.discount || 0 })),
          customer_id: custSelEl?.value || null,
          customer_name: el.querySelector("#bill-cust-name").value.trim() || "Walk-in Customer",
          customer_phone: el.querySelector("#bill-cust-phone").value.trim() || null,
          bill_discount: Number(discInp.value || 0),
          idempotency_key: billIdempotencyKey,
          initial_payment_amount: Number(payAmtInp.value || 0),
          payment_method: payMethodSel.value
        });
        lastCreatedBill = bill;
        cart = [];
        billIdempotencyKey = `bill_${Date.now()}_${Math.random().toString(36).slice(2, 7)}`;
        await refreshCoreData();
        renderLayout();
      } catch (err) {
        alert("Billing error: " + err.message);
        btn.disabled = false;
        btn.innerText = "✓ Confirm Sale & Generate Bill";
      }
    };

    el.querySelectorAll(".btn-last-pdf").forEach(b => {
      b.onclick = () => API.posDownloadBillPdf(lastCreatedBill.id, b.getAttribute("data-fmt"), lastCreatedBill.bill_number);
    });
    const waBtn = el.querySelector("#btn-last-wa");
    if (waBtn) waBtn.onclick = () => openWhatsappModal(lastCreatedBill.id);
  }

  // ===================================================================
  // TAB 2: EXCEL IMPORT & SMART SYNCHRONIZATION
  // ===================================================================
  async function renderExcelTab(el) {
    el.innerHTML = `<div style="padding: 30px; text-align: center; color: #64748B;">Loading Excel Integration & Sync History...</div>`;
    const [sources, history] = await Promise.all([API.posExcelSources().catch(() => ({ datasets: [], workbooks: [] })), API.posExcelHistory().catch(() => [])]);

    el.innerHTML = `
      <div class="pos-two-col-split">
        <div style="background: #fff; border: 1px solid #E2E8F0; border-radius: 12px; padding: 20px;">
          <h3 style="font-size: 16px; font-weight: 800; color: #14233D; margin: 0 0 6px 0;">Import & Sync Products from Excel</h3>
          <p style="font-size: 12.5px; color: #64748B; margin: 0 0 16px 0;">Select an uploaded Dataset, Excel Studio Workbook, or upload a new .xlsx / .xls / .csv sheet. Re-importing updates existing SKUs without duplicates.</p>

          <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-bottom: 14px;">
            <div>
              <label style="font-size: 11px; font-weight: 700; color: #64748B; display: block; margin-bottom: 4px;">Existing Uploaded Dataset</label>
              <select id="xl-dataset-select" style="width: 100%; padding: 8px; border: 1px solid #CBD5E1; border-radius: 8px; font-size: 12.5px;">
                <option value="">-- Select Dataset --</option>
                ${(sources.datasets || []).map(d => `<option value="${d.id}">${d.name} (${d.row_count} rows)</option>`).join("")}
              </select>
            </div>
            <div>
              <label style="font-size: 11px; font-weight: 700; color: #64748B; display: block; margin-bottom: 4px;">Excel Studio Workbook</label>
              <select id="xl-workbook-select" style="width: 100%; padding: 8px; border: 1px solid #CBD5E1; border-radius: 8px; font-size: 12.5px;">
                <option value="">-- Select Workbook --</option>
                ${(sources.workbooks || []).map(w => `<option value="${w.id}">${w.name}</option>`).join("")}
              </select>
            </div>
          </div>

          <div style="margin-bottom: 14px;">
            <label style="font-size: 11px; font-weight: 700; color: #64748B; display: block; margin-bottom: 4px;">Or Upload New Excel / CSV File</label>
            <input id="xl-file-input" type="file" accept=".xlsx,.xls,.csv,.tsv" style="width: 100%; padding: 8px; border: 1px dashed #CBD5E1; border-radius: 8px; background: #F8FAFC; font-size: 12.5px;" />
          </div>

          <button id="xl-btn-preview" class="btn btn-saffron" style="font-size: 13px; padding: 9px 18px; font-weight: 800;">🔍 Analyze Columns & Preview Sync</button>

          <div id="xl-preview-area" style="margin-top: 18px;"></div>
        </div>

        <!-- Sync History -->
        <div style="background: #fff; border: 1px solid #E2E8F0; border-radius: 12px; padding: 20px;">
          <h3 style="font-size: 15px; font-weight: 800; color: #14233D; margin: 0 0 12px 0;">Sync History</h3>
          ${history.length === 0 ? `<div style="font-size: 12.5px; color: #64748B;">No Excel sync jobs recorded yet.</div>` : `
            <div style="display: flex; flex-direction: column; gap: 10px; max-height: 460px; overflow-y: auto;">
              ${history.map(h => `
                <div style="border: 1px solid #E2E8F0; border-radius: 8px; padding: 10px; font-size: 12px;">
                  <div style="font-weight: 800; color: #14233D;">${h.source_name} <span style="font-weight: 600; color: #64748B;">(${h.sheet_name || "Sheet1"})</span></div>
                  <div style="color: #31856C; font-weight: 700; margin-top: 4px;">+${h.imported_count} Imported • ↻ ${h.updated_count} Updated • ${h.error_count} Errors</div>
                  <div style="font-size: 11px; color: #64748B; margin-top: 3px;">Stock Reconciled: ${h.stock_reconciled ? "Yes" : "Protected (POS Stock Kept)"} • ${h.created_at ? new Date(h.created_at).toLocaleString() : ""}</div>
                </div>
              `).join("")}
            </div>
          `}
        </div>
      </div>
    `;

    const buildFormData = (customMapping = null, sheetName = null) => {
      const fd = new FormData();
      const f = el.querySelector("#xl-file-input")?.files?.[0];
      const dsId = el.querySelector("#xl-dataset-select")?.value;
      const wbId = el.querySelector("#xl-workbook-select")?.value;
      if (f) fd.append("file", f);
      else if (dsId) fd.append("dataset_id", dsId);
      else if (wbId) fd.append("workbook_id", wbId);
      if (sheetName) fd.append("sheet_name", sheetName);
      if (customMapping) fd.append("column_mapping_json", JSON.stringify(customMapping));
      return fd;
    };

    const runPreview = async (customMapping = null, sheetName = null) => {
      const area = el.querySelector("#xl-preview-area");
      area.innerHTML = `<div style="padding: 16px; color: #64748B; font-size: 12.5px;">Analyzing Excel columns & checking stock conflicts...</div>`;
      try {
        const res = await API.posExcelPreview(buildFormData(customMapping, sheetName));
        const m = res.detected_mapping || {};
        const cols = res.available_columns || [];
        const fields = [
          ["name", "Product Name *"], ["selling_price", "Selling Price"], ["current_stock", "Quantity / Stock"],
          ["sku", "SKU / Code"], ["image_url", "Image URL / Path"], ["category", "Category"],
          ["unit", "Unit"], ["purchase_price", "Purchase Price"], ["mrp", "MRP"],
          ["barcode", "Barcode"], ["brand", "Brand"], ["supplier_name", "Supplier"], ["tax_rate", "Tax / GST %"]
        ];

        area.innerHTML = `
          <div style="border-top: 1px solid #E2E8F0; padding-top: 14px;">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px;">
              <b style="color: #14233D; font-size: 13.5px;">Column Mapping (${res.total_rows} rows • Sheet: ${res.active_sheet})</b>
              ${(res.worksheets || []).length > 1 ? `
                <select id="xl-sheet-select" style="padding: 5px 8px; border: 1px solid #CBD5E1; border-radius: 6px; font-size: 12px;">
                  ${res.worksheets.map(s => `<option value="${s}" ${s === res.active_sheet ? "selected" : ""}>${s}</option>`).join("")}
                </select>
              ` : ""}
            </div>

            <div style="display: grid; grid-template-columns: repeat(auto-fill, minmax(175px, 1fr)); gap: 8px; margin-bottom: 14px;">
              ${fields.map(([k, lbl]) => `
                <div>
                  <label style="font-size: 10.5px; font-weight: 700; color: #64748B; display: block;">${lbl}</label>
                  <select class="xl-map-sel" data-field="${k}" style="width: 100%; padding: 5px 7px; border: 1px solid #CBD5E1; border-radius: 6px; font-size: 11.5px;">
                    <option value="">-- Ignore --</option>
                    ${cols.map(c => `<option value="${c}" ${m[k] === c ? "selected" : ""}>${c}</option>`).join("")}
                  </select>
                </div>
              `).join("")}
            </div>

            <div style="background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 8px; padding: 12px; margin-bottom: 12px; font-size: 12px;">
              <div><b>Preview Summary:</b> <span style="color: #31856C;">+${res.preview.new_count} New</span> • <span style="color: #2563EB;">↻ ${res.preview.updated_count} Existing</span> • <span style="color: #D97706;">⚠ ${res.preview.stock_conflicts_count} Stock Differences</span></div>
              ${res.preview.stock_conflicts_count > 0 ? `
                <div style="margin-top: 8px; padding: 8px; background: #FEF3C7; border-radius: 6px; color: #92400E;">
                  <b>Stock Safety Notice:</b> ${res.preview.stock_conflicts_count} products have different stock in Excel vs POS (e.g. ${res.preview.stock_conflicts[0].name}: POS=${res.preview.stock_conflicts[0].pos_stock}, Excel=${res.preview.stock_conflicts[0].excel_stock}).
                  <label style="display: flex; align-items: center; gap: 6px; margin-top: 6px; font-weight: 700; cursor: pointer;">
                    <input type="checkbox" id="xl-reconcile-stock" />
                    Overwrite POS stock with Excel quantities (uncheck to preserve newer POS sales)
                  </label>
                </div>
              ` : ""}
            </div>

            <button id="xl-btn-apply" class="btn btn-primary" style="width: 100%; padding: 11px; font-size: 13px; font-weight: 800; justify-content: center;">
              ✓ Apply Import & Sync to POS Catalogue
            </button>
          </div>
        `;

        const sheetSel = area.querySelector("#xl-sheet-select");
        if (sheetSel) sheetSel.onchange = () => runPreview(null, sheetSel.value);

        area.querySelector("#xl-btn-apply").onclick = async () => {
          const finalMap = {};
          area.querySelectorAll(".xl-map-sel").forEach(sel => {
            if (sel.value) finalMap[sel.getAttribute("data-field")] = sel.value;
          });
          const fd = buildFormData(finalMap, res.active_sheet);
          const reconcile = !!area.querySelector("#xl-reconcile-stock")?.checked;
          fd.append("reconcile_stock", reconcile ? "true" : "false");

          const applyBtn = area.querySelector("#xl-btn-apply");
          applyBtn.disabled = true;
          applyBtn.innerText = "Syncing Products...";
          try {
            const out = await API.posExcelApply(fd);
            alert(out.message);
            await refreshCoreData();
            renderLayout();
          } catch (err) {
            alert("Import failed: " + err.message);
            applyBtn.disabled = false;
            applyBtn.innerText = "✓ Apply Import & Sync to POS Catalogue";
          }
        };
      } catch (err) {
        area.innerHTML = `<div style="padding: 12px; background: #FEE2E2; color: #B91C1C; border-radius: 8px; font-size: 12.5px;">${err.message}</div>`;
      }
    };

    el.querySelector("#xl-btn-preview").onclick = () => runPreview();
  }

  // ===================================================================
  // TAB 3: PRODUCTS & MANUAL STOCK EDITING
  // ===================================================================
  async function renderProductsTab(el) {
    const movements = await API.posStockMovements().catch(() => []);

    el.innerHTML = `
      <div style="background: #fff; border: 1px solid #E2E8F0; border-radius: 12px; padding: 18px; margin-bottom: 18px;">
        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; flex-wrap: wrap; gap: 10px;">
          <h3 style="font-size: 16px; font-weight: 800; color: #14233D; margin: 0;">Product Catalogue (${products.length})</h3>
          <div style="display: flex; gap: 8px; flex-wrap: wrap;">
            <button id="prod-btn-auto-images" class="btn btn-outline" style="font-size: 12px; padding: 8px 14px; font-weight: 700;">🖼️ Auto-Fetch Images (Online)</button>
            <button id="prod-btn-reset" class="btn btn-outline" style="font-size: 12px; padding: 8px 14px; font-weight: 700; color: #DC2626; border-color: #FCA5A5;">🗑️ Reset All Products</button>
            <button id="prod-btn-add" class="btn btn-saffron" style="font-size: 12px; padding: 8px 14px; font-weight: 800;">+ Add Product Manually</button>
          </div>
        </div>

        <div style="overflow-x: auto;">
          <table style="width: 100%; border-collapse: collapse; font-size: 12.5px; text-align: left;">
            <thead>
              <tr style="background: #F8FAFC; border-bottom: 2px solid #E2E8F0; color: #64748B;">
                <th style="padding: 10px;">Product</th>
                <th style="padding: 10px;">SKU / Category</th>
                <th style="padding: 10px;">Price (Sell / Buy)</th>
                <th style="padding: 10px;">Stock</th>
                <th style="padding: 10px;">Status</th>
                <th style="padding: 10px; text-align: right;">Actions</th>
              </tr>
            </thead>
            <tbody>
              ${products.map(p => `
                <tr style="border-bottom: 1px solid #F1F5F9;">
                  <td style="padding: 10px; display: flex; align-items: center; gap: 10px;">
                    ${p.image_url ? `<img src="${p.image_url}" style="width: 38px; height: 38px; border-radius: 6px; object-fit: cover; border: 1px solid #E2E8F0;" />` : `<div style="width: 38px; height: 38px; border-radius: 6px; background: #F7F6F2; display: flex; align-items: center; justify-content: center;">📦</div>`}
                    <div>
                      <div style="font-weight: 800; color: #14233D;">${p.name}</div>
                      <label style="font-size: 10.5px; color: #2563EB; cursor: pointer; text-decoration: underline;">
                        Upload Image <input type="file" class="prod-img-input" data-id="${p.id}" accept="image/*" style="display: none;" />
                      </label>
                    </div>
                  </td>
                  <td style="padding: 10px;"><div>${p.sku}</div><div style="font-size: 11px; color: #64748B;">${p.category}</div></td>
                  <td style="padding: 10px;"><b>₹${Number(p.selling_price).toFixed(2)}</b> <span style="color: #64748B; font-size: 11px;">(Buy: ₹${Number(p.purchase_price).toFixed(0)})</span></td>
                  <td style="padding: 10px;"><b style="color: ${p.is_low_stock ? "#DC2626" : "#31856C"};">${p.current_stock} ${p.unit}</b></td>
                  <td style="padding: 10px;">
                    <span style="font-size: 10.5px; font-weight: 800; padding: 3px 8px; border-radius: 12px; background: ${p.is_active ? "#DCFCE7" : "#F1F5F9"}; color: ${p.is_active ? "#15803D" : "#64748B"};">
                      ${p.is_active ? "ACTIVE" : "INACTIVE"}
                    </span>
                  </td>
                  <td style="padding: 10px; text-align: right; white-space: nowrap;">
                    <button class="prod-btn-stock btn btn-outline" data-id="${p.id}" style="font-size: 11px; padding: 4px 8px;">± Stock</button>
                    <button class="prod-btn-edit btn btn-outline" data-id="${p.id}" style="font-size: 11px; padding: 4px 8px;">Edit</button>
                    <button class="prod-btn-del btn btn-outline" data-id="${p.id}" style="font-size: 11px; padding: 4px 8px; color: #DC2626;">Delete</button>
                  </td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>

      <!-- Stock Movement History -->
      <div style="background: #fff; border: 1px solid #E2E8F0; border-radius: 12px; padding: 18px;">
        <h3 style="font-size: 15px; font-weight: 800; color: #14233D; margin: 0 0 12px 0;">Stock Movement History (Audit Trail)</h3>
        <div style="max-height: 300px; overflow-y: auto;">
          <table style="width: 100%; border-collapse: collapse; font-size: 12px; text-align: left;">
            <thead>
              <tr style="background: #F8FAFC; border-bottom: 1px solid #E2E8F0; color: #64748B;">
                <th style="padding: 8px;">Product</th>
                <th style="padding: 8px;">Type</th>
                <th style="padding: 8px;">Change</th>
                <th style="padding: 8px;">Prev → New</th>
                <th style="padding: 8px;">Reason</th>
                <th style="padding: 8px;">By</th>
              </tr>
            </thead>
            <tbody>
              ${movements.slice(0, 40).map(m => `
                <tr style="border-bottom: 1px solid #F1F5F9;">
                  <td style="padding: 8px; font-weight: 700;">${m.product_name}</td>
                  <td style="padding: 8px;"><span style="font-size: 10.5px; font-weight: 800; color: ${m.quantity_delta >= 0 ? "#15803D" : "#DC2626"};">${m.movement_type}</span></td>
                  <td style="padding: 8px; font-weight: 800;">${m.quantity_delta >= 0 ? "+" : ""}${m.quantity_delta}</td>
                  <td style="padding: 8px;">${m.previous_qty} → <b>${m.new_qty}</b></td>
                  <td style="padding: 8px; color: #475569;">${m.reason || "-"}</td>
                  <td style="padding: 8px; color: #64748B;">${m.performed_by_name || "-"}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;

    el.querySelector("#prod-btn-add").onclick = () => openProductModal(null);
    el.querySelector("#prod-btn-auto-images").onclick = async (e) => {
      const btn = e.currentTarget;
      btn.disabled = true;
      btn.textContent = "⏳ Fetching Images...";
      try {
        const res = await API.posAutoFetchImages(true);
        alert(res.message);
        await refreshCoreData();
        renderLayout();
      } catch (err) {
        alert("Image fetch failed: " + err.message);
        btn.disabled = false;
        btn.textContent = "🖼️ Auto-Fetch Images (Online)";
      }
    };
    el.querySelector("#prod-btn-reset").onclick = async () => {
      if (!confirm("Are you sure you want to delete ALL POS products and stock history so you can sync fresh data?")) return;
      const res = await API.posResetProducts();
      alert(res.message);
      await refreshCoreData();
      renderLayout();
    };
    el.querySelectorAll(".prod-btn-edit").forEach(b => b.onclick = () => openProductModal(products.find(p => p.id === b.getAttribute("data-id"))));
    el.querySelectorAll(".prod-btn-stock").forEach(b => b.onclick = () => openStockAdjustModal(products.find(p => p.id === b.getAttribute("data-id"))));
    el.querySelectorAll(".prod-btn-del").forEach(b => b.onclick = async () => {
      const p = products.find(x => x.id === b.getAttribute("data-id"));
      if (!p || !confirm(`Are you sure you want to delete '${p.name}'?`)) return;
      await API.posDeleteProduct(p.id);
      await refreshCoreData();
      renderLayout();
    });
    el.querySelectorAll(".prod-img-input").forEach(inp => inp.onchange = async () => {
      const f = inp.files?.[0];
      if (!f) return;
      try {
        await API.posUploadProductImage(inp.getAttribute("data-id"), f);
        await refreshCoreData();
        renderLayout();
      } catch (err) {
        alert("Image upload failed: " + err.message);
      }
    });
  }

  // ===================================================================
  // TAB 4: BILLS & OFFLINE PAYMENT MANAGEMENT
  // ===================================================================
  async function renderBillsTab(el) {
    bills = await API.posListBills().catch(() => []);
    el.innerHTML = `
      <div style="background: #fff; border: 1px solid #E2E8F0; border-radius: 12px; padding: 18px;">
        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px; flex-wrap: wrap; gap: 10px;">
          <h3 style="font-size: 16px; font-weight: 800; color: #14233D; margin: 0;">Bills & Offline Payment Ledger</h3>
          <input id="bills-search" type="text" placeholder="Search Bill No, Customer, Phone..." style="padding: 8px 12px; border: 1px solid #CBD5E1; border-radius: 8px; font-size: 12.5px; min-width: 240px;" />
        </div>
        <div style="overflow-x: auto;">
          <table style="width: 100%; border-collapse: collapse; font-size: 12.5px; text-align: left;">
            <thead>
              <tr style="background: #F8FAFC; border-bottom: 2px solid #E2E8F0; color: #64748B;">
                <th style="padding: 10px;">Bill / Order</th>
                <th style="padding: 10px;">Customer</th>
                <th style="padding: 10px;">Total</th>
                <th style="padding: 10px;">Paid / Due</th>
                <th style="padding: 10px;">Status</th>
                <th style="padding: 10px; text-align: right;">Actions</th>
              </tr>
            </thead>
            <tbody id="bills-tbody">
              ${bills.map(b => `
                <tr class="bill-row" data-search="${(b.bill_number + " " + b.customer_name + " " + b.customer_phone).toLowerCase()}" style="border-bottom: 1px solid #F1F5F9;">
                  <td style="padding: 10px;"><b>${b.bill_number}</b><div style="font-size: 11px; color: #64748B;">${b.order_id} • ${b.source}</div></td>
                  <td style="padding: 10px;">${b.customer_name}<div style="font-size: 11px; color: #64748B;">${b.customer_phone || ""}</div></td>
                  <td style="padding: 10px; font-weight: 800;">${formatMoney(b.grand_total)}</td>
                  <td style="padding: 10px;">Paid: ${formatMoney(b.amount_paid)}<div style="font-size: 11px; color: ${b.balance_due > 0 ? "#DC2626" : "#15803D"};">Due: ${formatMoney(b.balance_due)}</div></td>
                  <td style="padding: 10px;">
                    <span style="font-size: 10.5px; font-weight: 800; padding: 3px 8px; border-radius: 12px; background: ${b.payment_status === "PAID" ? "#DCFCE7" : (b.payment_status === "PARTIALLY_PAID" ? "#FEF3C7" : "#FEE2E2")}; color: ${b.payment_status === "PAID" ? "#15803D" : (b.payment_status === "PARTIALLY_PAID" ? "#B45309" : "#DC2626")};">${b.payment_status}</span>
                    ${b.bill_status !== "CONFIRMED" ? `<div style="font-size: 10px; color: #DC2626; font-weight: 700; margin-top: 2px;">${b.bill_status}</div>` : ""}
                  </td>
                  <td style="padding: 10px; text-align: right; white-space: nowrap;">
                    ${b.bill_status === "CONFIRMED" && b.balance_due > 0 ? `<button class="bill-pay-btn btn btn-saffron" data-id="${b.id}" style="font-size: 11px; padding: 4px 9px;">₹ Record Payment</button>` : ""}
                    <button class="bill-pdf-btn btn btn-outline" data-id="${b.id}" data-no="${b.bill_number}" data-fmt="a4" style="font-size: 11px; padding: 4px 8px;">A4</button>
                    <button class="bill-pdf-btn btn btn-outline" data-id="${b.id}" data-no="${b.bill_number}" data-fmt="80mm" style="font-size: 11px; padding: 4px 8px;">80mm</button>
                    <button class="bill-wa-btn btn" data-id="${b.id}" style="background: #25D366; color: #fff; font-size: 11px; padding: 4px 8px;">WA</button>
                    ${b.bill_status === "CONFIRMED" ? `<button class="bill-cancel-btn btn btn-outline" data-id="${b.id}" style="font-size: 11px; padding: 4px 8px; color: #DC2626;">Cancel</button>` : ""}
                  </td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      </div>
    `;

    el.querySelector("#bills-search").oninput = (e) => {
      const q = e.target.value.trim().toLowerCase();
      el.querySelectorAll(".bill-row").forEach(r => {
        r.style.display = r.getAttribute("data-search").includes(q) ? "" : "none";
      });
    };

    el.querySelectorAll(".bill-pdf-btn").forEach(b => b.onclick = () => API.posDownloadBillPdf(b.getAttribute("data-id"), b.getAttribute("data-fmt"), b.getAttribute("data-no")));
    el.querySelectorAll(".bill-wa-btn").forEach(b => b.onclick = () => openWhatsappModal(b.getAttribute("data-id")));
    el.querySelectorAll(".bill-pay-btn").forEach(b => b.onclick = () => openPaymentModal(bills.find(x => x.id === b.getAttribute("data-id"))));
    el.querySelectorAll(".bill-cancel-btn").forEach(b => b.onclick = async () => {
      const reason = prompt("Enter reason to Cancel/Return bill (stock will be restored):", "Customer cancelled order");
      if (!reason) return;
      await API.posCancelBill(b.getAttribute("data-id"), { action: "CANCEL", reason });
      await refreshCoreData();
      renderLayout();
    });
  }

  // ===================================================================
  // TAB 5: CUSTOMERS MANAGEMENT
  // ===================================================================
  function renderCustomersTab(el) {
    el.innerHTML = `
      <div style="background: #fff; border: 1px solid #E2E8F0; border-radius: 12px; padding: 18px;">
        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 14px;">
          <h3 style="font-size: 16px; font-weight: 800; color: #14233D; margin: 0;">Customers & Udhaar / Pending Balances</h3>
          <button id="cust-btn-add" class="btn btn-saffron" style="font-size: 12px; padding: 8px 14px; font-weight: 800;">+ Add Customer</button>
        </div>
        <table style="width: 100%; border-collapse: collapse; font-size: 12.5px; text-align: left;">
          <thead>
            <tr style="background: #F8FAFC; border-bottom: 2px solid #E2E8F0; color: #64748B;">
              <th style="padding: 10px;">Name</th>
              <th style="padding: 10px;">Phone</th>
              <th style="padding: 10px;">Total Bills</th>
              <th style="padding: 10px;">Total Purchases</th>
              <th style="padding: 10px;">Pending Balance</th>
              <th style="padding: 10px; text-align: right;">History</th>
            </tr>
          </thead>
          <tbody>
            ${customers.map(c => `
              <tr style="border-bottom: 1px solid #F1F5F9;">
                <td style="padding: 10px; font-weight: 800; color: #14233D;">${c.name}</td>
                <td style="padding: 10px;">${c.phone || "-"}</td>
                <td style="padding: 10px;">${c.total_bills}</td>
                <td style="padding: 10px; font-weight: 700;">${formatMoney(c.total_purchases)}</td>
                <td style="padding: 10px; font-weight: 800; color: ${c.pending_balance > 0 ? "#DC2626" : "#15803D"};">${formatMoney(c.pending_balance)}</td>
                <td style="padding: 10px; text-align: right;"><button class="cust-hist-btn btn btn-outline" data-id="${c.id}" style="font-size: 11px; padding: 4px 10px;">View Bills</button></td>
              </tr>
            `).join("")}
          </tbody>
        </table>
      </div>
    `;

    el.querySelector("#cust-btn-add").onclick = () => openCustomerModal();
    el.querySelectorAll(".cust-hist-btn").forEach(b => b.onclick = async () => {
      const res = await API.posCustomerHistory(b.getAttribute("data-id"));
      const host = container.querySelector("#pos-modal-host");
      host.innerHTML = `
        <div class="modal-overlay" style="display: flex;">
          <div class="modal-content" style="max-width: 540px; padding: 22px;">
            <h3 style="margin: 0 0 10px 0;">${res.customer.name} — Purchase History</h3>
            <div style="font-size: 12.5px; color: #64748B; margin-bottom: 12px;">Total: ${formatMoney(res.customer.total_purchases)} | Pending: ${formatMoney(res.customer.pending_balance)}</div>
            <div style="max-height: 280px; overflow-y: auto;">
              ${res.bills.map(b => `<div style="padding: 8px; border-bottom: 1px solid #E2E8F0; display: flex; justify-content: space-between; font-size: 12px;"><span><b>${b.bill_number}</b> (${b.payment_status})</span><span>${formatMoney(b.grand_total)}</span></div>`).join("") || "No bills yet."}
            </div>
            <button id="close-ch-modal" class="btn btn-outline" style="margin-top: 14px;">Close</button>
          </div>
        </div>
      `;
      host.querySelector("#close-ch-modal").onclick = () => { host.innerHTML = ""; };
    });
  }

  // ===================================================================
  // TAB 6: RESTAURANT DIGITAL MENU, QR CODE & ORDER MANAGEMENT
  // ===================================================================
  async function renderRestaurantTab(el) {
    const [menuItems, orders, qrData] = await Promise.all([
      API.posListMenu().catch(() => []),
      API.posListOrders().catch(() => []),
      API.posGetMenuQr().catch(() => ({}))
    ]);

    el.innerHTML = `
      <div class="pos-two-col-split">
        <!-- LEFT: LIVE ORDERS & MENU -->
        <div style="display: flex; flex-direction: column; gap: 18px;">
          <!-- Live QR Orders -->
          <div style="background: #fff; border: 1px solid #E2E8F0; border-radius: 12px; padding: 18px;">
            <h3 style="font-size: 16px; font-weight: 800; color: #14233D; margin: 0 0 12px 0;">Restaurant QR Orders (${orders.length})</h3>
            ${orders.length === 0 ? `<div style="font-size: 12.5px; color: #64748B;">No digital QR orders yet. Share your QR code with guests!</div>` : `
              <div style="display: flex; flex-direction: column; gap: 10px; max-height: 360px; overflow-y: auto;">
                ${orders.map(o => `
                  <div style="border: 1px solid #E2E8F0; border-radius: 10px; padding: 12px; font-size: 12.5px;">
                    <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;">
                      <b>${o.order_number} • ${o.customer_name} ${o.table_number ? `(Table ${o.table_number})` : ""}</b>
                      <span style="font-size: 11px; font-weight: 800; padding: 3px 8px; border-radius: 10px; background: #EFF6FF; color: #1D4ED8;">${o.status}</span>
                    </div>
                    <div style="color: #475569; font-size: 12px; margin-bottom: 8px;">
                      ${(o.items || []).map(i => `${i.name} (${i.portion}) × ${i.qty}`).join(", ")} — <b>${formatMoney(o.total_amount)}</b>
                    </div>
                    <div style="display: flex; gap: 6px; flex-wrap: wrap;">
                      <select class="ord-status-sel" data-id="${o.id}" style="padding: 4px 8px; border: 1px solid #CBD5E1; border-radius: 6px; font-size: 11.5px;">
                        ${["NEW", "ACCEPTED", "PREPARING", "READY", "COMPLETED", "CANCELLED"].map(st => `<option value="${st}" ${o.status === st ? "selected" : ""}>${st}</option>`).join("")}
                      </select>
                      ${!o.bill_id ? `<button class="ord-bill-btn btn btn-saffron" data-id="${o.id}" style="font-size: 11px; padding: 4px 10px;">Convert to Bill</button>` : `<span style="font-size: 11px; color: #15803D; font-weight: 700;">✓ Billed</span>`}
                    </div>
                  </div>
                `).join("")}
              </div>
            `}
          </div>

          <!-- Digital Menu Builder -->
          <div style="background: #fff; border: 1px solid #E2E8F0; border-radius: 12px; padding: 18px;">
            <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
              <h3 style="font-size: 16px; font-weight: 800; color: #14233D; margin: 0;">Digital Menu Items (${menuItems.length})</h3>
              <button id="menu-btn-add" class="btn btn-saffron" style="font-size: 12px; padding: 7px 14px; font-weight: 800;">+ Add Dish / Item</button>
            </div>
            <div style="display: flex; flex-direction: column; gap: 8px;">
              ${menuItems.map(m => `
                <div style="border: 1px solid #E2E8F0; border-radius: 8px; padding: 10px; display: flex; justify-content: space-between; align-items: center; gap: 10px;">
                  <div style="display: flex; align-items: center; gap: 10px;">
                    ${m.image_url ? `<img src="${m.image_url}" style="width: 44px; height: 44px; border-radius: 6px; object-fit: cover;" />` : `<div style="width: 44px; height: 44px; border-radius: 6px; background: #F7F6F2; display: flex; align-items: center; justify-content: center;">🍽️</div>`}
                    <div>
                      <div style="font-weight: 800; font-size: 13px; color: #14233D;">${m.is_veg ? "🟢" : "🔴"} ${m.name}</div>
                      <div style="font-size: 11.5px; color: #64748B;">${(m.portions || []).map(p => `${p.label}: ₹${p.price}`).join(" | ")}</div>
                      <label style="font-size: 10.5px; color: #2563EB; cursor: pointer; text-decoration: underline;">Upload Photo <input type="file" class="menu-img-inp" data-id="${m.id}" accept="image/*" style="display: none;" /></label>
                    </div>
                  </div>
                  <button class="menu-del-btn btn btn-outline" data-id="${m.id}" style="font-size: 11px; padding: 4px 8px; color: #DC2626;">Delete</button>
                </div>
              `).join("")}
            </div>
          </div>
        </div>

        <!-- RIGHT: QR CODE CARD -->
        <div style="background: #fff; border: 1px solid #E2E8F0; border-top: 4px solid #14233D; border-radius: 12px; padding: 20px; text-align: center;">
          <h3 style="font-size: 16px; font-weight: 800; color: #14233D; margin: 0 0 6px 0;">Restaurant Table QR Code</h3>
          <p style="font-size: 12px; color: #64748B; margin: 0 0 14px 0;">Customers scan this QR to view your menu and place orders (no login required, offline payment at counter).</p>
          <div style="display: inline-block; padding: 12px; background: #fff; border: 1px solid #E2E8F0; border-radius: 12px; margin-bottom: 12px;">
            ${qrData.qr_svg || "QR Unavailable"}
          </div>
          <div style="font-size: 11px; word-break: break-all; background: #F8FAFC; padding: 8px; border-radius: 6px; border: 1px solid #E2E8F0; margin-bottom: 12px;">
            <a href="${qrData.menu_url || "#"}" target="_blank" style="color: #2563EB; font-weight: 700;">${qrData.menu_url || ""}</a>
          </div>
          <button onclick="window.print()" class="btn btn-outline" style="width: 100%; justify-content: center;">🖨️ Print QR Standee</button>
        </div>
      </div>
    `;

    el.querySelector("#menu-btn-add").onclick = () => openMenuModal();
    el.querySelectorAll(".menu-del-btn").forEach(b => b.onclick = async () => {
      await API.posDeleteMenuItem(b.getAttribute("data-id"));
      renderRestaurantTab(el);
    });
    el.querySelectorAll(".menu-img-inp").forEach(inp => inp.onchange = async () => {
      if (inp.files?.[0]) {
        await API.posUploadMenuImage(inp.getAttribute("data-id"), inp.files[0]);
        renderRestaurantTab(el);
      }
    });
    el.querySelectorAll(".ord-status-sel").forEach(sel => sel.onchange = async () => {
      await API.posUpdateOrderStatus(sel.getAttribute("data-id"), sel.value);
      renderRestaurantTab(el);
    });
    el.querySelectorAll(".ord-bill-btn").forEach(b => b.onclick = async () => {
      const bill = await API.posConvertOrderToBill(b.getAttribute("data-id"));
      alert(`Converted to Bill ${bill.bill_number} (₹${bill.grand_total})!`);
      await refreshCoreData();
      renderLayout();
    });
  }

  // ===================================================================
  // MODALS (Product, Stock Adjust, Payment, WhatsApp, Customer, Menu, Settings)
  // ===================================================================
  function openProductModal(existing) {
    const host = container.querySelector("#pos-modal-host");
    host.innerHTML = `
      <div class="modal-overlay" style="display: flex;">
        <div class="modal-content" style="max-width: 520px; padding: 22px;">
          <h3 style="margin: 0 0 14px 0;">${existing ? "Edit Product" : "Add New Product"}</h3>
          <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 10px; font-size: 12px;">
            <div style="grid-column: span 2;"><label>Product Name *</label><input id="pm-name" value="${existing?.name || ""}" style="width: 100%; padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" /></div>
            <div><label>SKU / Code</label><input id="pm-sku" value="${existing?.sku || ""}" style="width: 100%; padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" /></div>
            <div><label>Category</label><input id="pm-cat" value="${existing?.category || "General Merchandise"}" style="width: 100%; padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" /></div>
            <div><label>Selling Price (₹) *</label><input id="pm-sell" type="number" value="${existing?.selling_price ?? 100}" style="width: 100%; padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" /></div>
            <div><label>Purchase Price (₹)</label><input id="pm-buy" type="number" value="${existing?.purchase_price ?? 0}" style="width: 100%; padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" /></div>
            <div><label>Stock Quantity</label><input id="pm-stock" type="number" value="${existing?.current_stock ?? 0}" style="width: 100%; padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" /></div>
            <div><label>Unit (pcs/kg/ltr)</label><input id="pm-unit" value="${existing?.unit || "pcs"}" style="width: 100%; padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" /></div>
            <div style="grid-column: span 2;"><label>Image URL (Optional)</label><input id="pm-img" value="${existing?.image_url || ""}" style="width: 100%; padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" /></div>
          </div>
          <div style="display: flex; justify-content: flex-end; gap: 8px; margin-top: 16px;">
            <button id="pm-cancel" class="btn btn-outline">Cancel</button>
            <button id="pm-save" class="btn btn-saffron">Save Product</button>
          </div>
        </div>
      </div>
    `;
    host.querySelector("#pm-cancel").onclick = () => { host.innerHTML = ""; };
    host.querySelector("#pm-save").onclick = async () => {
      const payload = {
        name: host.querySelector("#pm-name").value.trim(),
        sku: host.querySelector("#pm-sku").value.trim() || null,
        category: host.querySelector("#pm-cat").value.trim() || "General Merchandise",
        selling_price: Number(host.querySelector("#pm-sell").value || 0),
        purchase_price: Number(host.querySelector("#pm-buy").value || 0),
        current_stock: Number(host.querySelector("#pm-stock").value || 0),
        unit: host.querySelector("#pm-unit").value.trim() || "pcs",
        image_url: host.querySelector("#pm-img").value.trim() || null
      };
      if (!payload.name) return alert("Product name is required.");
      if (existing) await API.posUpdateProduct(existing.id, payload);
      else await API.posCreateProduct(payload);
      host.innerHTML = "";
      await refreshCoreData();
      renderLayout();
    };
  }

  function openStockAdjustModal(prod) {
    if (!prod) return;
    const host = container.querySelector("#pos-modal-host");
    host.innerHTML = `
      <div class="modal-overlay" style="display: flex;">
        <div class="modal-content" style="max-width: 440px; padding: 22px;">
          <h3 style="margin: 0 0 6px 0;">Adjust Stock: ${prod.name}</h3>
          <div style="font-size: 12px; color: #64748B; margin-bottom: 12px;">Current Stock: <b>${prod.current_stock} ${prod.unit}</b></div>
          <div style="display: flex; flex-direction: column; gap: 10px; font-size: 12.5px;">
            <select id="sa-action" style="padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;">
              <option value="INCREASE">Increase Stock (+)</option>
              <option value="PURCHASE">Purchase Restock (+)</option>
              <option value="DECREASE">Decrease Stock (-)</option>
              <option value="DAMAGED">Damaged / Spoilage (-)</option>
              <option value="EXPIRED">Expired Stock (-)</option>
              <option value="SET">Set Exact Count (=)</option>
            </select>
            <input id="sa-qty" type="number" min="0" step="any" placeholder="Quantity" style="padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" />
            <input id="sa-reason" type="text" placeholder="Reason (e.g. Physical count audit, Supplier invoice #42)" style="padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" />
          </div>
          <div style="display: flex; justify-content: flex-end; gap: 8px; margin-top: 16px;">
            <button id="sa-cancel" class="btn btn-outline">Cancel</button>
            <button id="sa-save" class="btn btn-saffron">Apply Adjustment</button>
          </div>
        </div>
      </div>
    `;
    host.querySelector("#sa-cancel").onclick = () => { host.innerHTML = ""; };
    host.querySelector("#sa-save").onclick = async () => {
      const reason = host.querySelector("#sa-reason").value.trim();
      if (!reason) return alert("Reason is required for audit trail.");
      await API.posStockAdjust({
        product_id: prod.id,
        action: host.querySelector("#sa-action").value,
        quantity: Number(host.querySelector("#sa-qty").value || 0),
        reason
      });
      host.innerHTML = "";
      await refreshCoreData();
      renderLayout();
    };
  }

  function openPaymentModal(bill) {
    if (!bill) return;
    const host = container.querySelector("#pos-modal-host");
    host.innerHTML = `
      <div class="modal-overlay" style="display: flex;">
        <div class="modal-content" style="max-width: 420px; padding: 22px;">
          <h3 style="margin: 0 0 6px 0;">Record Offline Payment</h3>
          <div style="font-size: 12px; color: #64748B; margin-bottom: 12px;">Bill ${bill.bill_number} • Balance Due: <b>${formatMoney(bill.balance_due)}</b></div>
          <div style="display: flex; flex-direction: column; gap: 10px;">
            <select id="pay-method" style="padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;">
              <option value="CASH">Cash at Counter</option>
              <option value="UPI_COUNTER">UPI at Shop Counter</option>
              <option value="CARD_MACHINE">Card Machine</option>
              <option value="OTHER">Other Offline Method</option>
            </select>
            <input id="pay-amt" type="number" min="0.01" step="any" value="${bill.balance_due}" style="padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" />
            <input id="pay-notes" type="text" placeholder="Notes (optional)" style="padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" />
          </div>
          <div style="display: flex; justify-content: flex-end; gap: 8px; margin-top: 16px;">
            <button id="pay-cancel" class="btn btn-outline">Cancel</button>
            <button id="pay-save" class="btn btn-saffron">Save Offline Payment</button>
          </div>
        </div>
      </div>
    `;
    host.querySelector("#pay-cancel").onclick = () => { host.innerHTML = ""; };
    host.querySelector("#pay-save").onclick = async () => {
      await API.posRecordPayment(bill.id, {
        amount: Number(host.querySelector("#pay-amt").value || 0),
        payment_method: host.querySelector("#pay-method").value,
        notes: host.querySelector("#pay-notes").value.trim() || null
      });
      host.innerHTML = "";
      await refreshCoreData();
      renderLayout();
    };
  }

  async function openWhatsappModal(billId) {
    const res = await API.posGetWhatsappShare(billId);
    const host = container.querySelector("#pos-modal-host");
    host.innerHTML = `
      <div class="modal-overlay" style="display: flex;">
        <div class="modal-content" style="max-width: 480px; padding: 22px;">
          <h3 style="margin: 0 0 6px 0;">WhatsApp Invoice Share</h3>
          <div style="font-size: 11.5px; background: #FEF3C7; color: #92400E; padding: 8px; border-radius: 6px; margin-bottom: 10px;">
            <b>Manual Share Mode:</b> ${res.note}
          </div>
          <textarea id="wa-msg-box" rows="7" style="width: 100%; padding: 10px; border: 1px solid #CBD5E1; border-radius: 8px; font-size: 12px;">${res.message}</textarea>
          <div style="display: flex; gap: 8px; justify-content: flex-end; margin-top: 12px;">
            <button id="wa-close" class="btn btn-outline">Close</button>
            <button id="wa-copy" class="btn btn-outline">Copy Text</button>
            <a href="${res.wa_url}" target="_blank" class="btn" style="background: #25D366; color: #fff;">Open WhatsApp →</a>
          </div>
        </div>
      </div>
    `;
    host.querySelector("#wa-close").onclick = () => { host.innerHTML = ""; };
    host.querySelector("#wa-copy").onclick = () => { navigator.clipboard.writeText(res.message); alert("Invoice summary copied!"); };
  }

  function openCustomerModal() {
    const host = container.querySelector("#pos-modal-host");
    host.innerHTML = `
      <div class="modal-overlay" style="display: flex;">
        <div class="modal-content" style="max-width: 420px; padding: 22px;">
          <h3 style="margin: 0 0 12px 0;">Add Customer</h3>
          <div style="display: flex; flex-direction: column; gap: 10px;">
            <input id="cm-name" placeholder="Customer Name *" style="padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" />
            <input id="cm-phone" placeholder="Phone Number" style="padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" />
            <input id="cm-gst" placeholder="GSTIN (Optional)" style="padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" />
          </div>
          <div style="display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px;">
            <button id="cm-cancel" class="btn btn-outline">Cancel</button>
            <button id="cm-save" class="btn btn-saffron">Save Customer</button>
          </div>
        </div>
      </div>
    `;
    host.querySelector("#cm-cancel").onclick = () => { host.innerHTML = ""; };
    host.querySelector("#cm-save").onclick = async () => {
      await API.posCreateCustomer({ name: host.querySelector("#cm-name").value.trim(), phone: host.querySelector("#cm-phone").value.trim() || null, gstin: host.querySelector("#cm-gst").value.trim() || null });
      host.innerHTML = "";
      await refreshCoreData();
      renderLayout();
    };
  }

  function openMenuModal() {
    const host = container.querySelector("#pos-modal-host");
    host.innerHTML = `
      <div class="modal-overlay" style="display: flex;">
        <div class="modal-content" style="max-width: 460px; padding: 22px;">
          <h3 style="margin: 0 0 12px 0;">Add Restaurant Dish</h3>
          <div style="display: flex; flex-direction: column; gap: 10px; font-size: 12.5px;">
            <input id="mm-name" placeholder="Dish Name (e.g. Steam Momos) *" style="padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" />
            <input id="mm-cat" value="Starters & Snacks" placeholder="Category" style="padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" />
            <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 8px;">
              <input id="mm-full" type="number" placeholder="Full Price (₹) *" value="100" style="padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" />
              <input id="mm-half" type="number" placeholder="Half Price (₹ Optional)" value="50" style="padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" />
            </div>
            <label style="display: flex; align-items: center; gap: 6px;"><input id="mm-veg" type="checkbox" checked /> Pure Veg Item</label>
          </div>
          <div style="display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px;">
            <button id="mm-cancel" class="btn btn-outline">Cancel</button>
            <button id="mm-save" class="btn btn-saffron">Add to Menu</button>
          </div>
        </div>
      </div>
    `;
    host.querySelector("#mm-cancel").onclick = () => { host.innerHTML = ""; };
    host.querySelector("#mm-save").onclick = async () => {
      const portions = [{ label: "Full", price: Number(host.querySelector("#mm-full").value || 0) }];
      const halfP = Number(host.querySelector("#mm-half").value || 0);
      if (halfP > 0) portions.push({ label: "Half", price: halfP });
      await API.posCreateMenuItem({
        name: host.querySelector("#mm-name").value.trim(),
        category: host.querySelector("#mm-cat").value.trim() || "Main Course",
        is_veg: host.querySelector("#mm-veg").checked,
        portions
      });
      host.innerHTML = "";
      renderLayout();
    };
  }

  function openSettingsModal() {
    const host = container.querySelector("#pos-modal-host");
    host.innerHTML = `
      <div class="modal-overlay" style="display: flex;">
        <div class="modal-content" style="max-width: 480px; padding: 22px;">
          <h3 style="margin: 0 0 12px 0;">POS & Invoice Settings</h3>
          <div style="display: flex; flex-direction: column; gap: 10px; font-size: 12.5px;">
            <input id="ps-name" value="${posSettings.business_display_name || ""}" placeholder="Shop / Restaurant Display Name" style="padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" />
            <input id="ps-gst" value="${posSettings.gstin || ""}" placeholder="GSTIN (Optional)" style="padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" />
            <input id="ps-phone" value="${posSettings.phone || ""}" placeholder="Shop Phone Number" style="padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" />
            <input id="ps-addr" value="${posSettings.address || ""}" placeholder="Shop Address" style="padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" />
            <input id="ps-tax" type="number" value="${posSettings.default_tax_rate || 0}" placeholder="Default Tax Rate (%)" style="padding: 8px; border: 1px solid #CBD5E1; border-radius: 6px;" />
            <label style="display: flex; align-items: center; gap: 6px;"><input id="ps-neg" type="checkbox" ${posSettings.allow_negative_stock ? "checked" : ""} /> Allow Negative Stock Sales (Authorized Policy)</label>
          </div>
          <div style="display: flex; justify-content: flex-end; gap: 8px; margin-top: 14px;">
            <button id="ps-cancel" class="btn btn-outline">Cancel</button>
            <button id="ps-save" class="btn btn-saffron">Save Settings</button>
          </div>
        </div>
      </div>
    `;
    host.querySelector("#ps-cancel").onclick = () => { host.innerHTML = ""; };
    host.querySelector("#ps-save").onclick = async () => {
      await API.posUpdateSettings({
        business_display_name: host.querySelector("#ps-name").value.trim(),
        gstin: host.querySelector("#ps-gst").value.trim(),
        phone: host.querySelector("#ps-phone").value.trim(),
        address: host.querySelector("#ps-addr").value.trim(),
        default_tax_rate: Number(host.querySelector("#ps-tax").value || 0),
        allow_negative_stock: host.querySelector("#ps-neg").checked
      });
      host.innerHTML = "";
      await refreshCoreData();
      renderLayout();
    };
  }

  renderLayout();
}
