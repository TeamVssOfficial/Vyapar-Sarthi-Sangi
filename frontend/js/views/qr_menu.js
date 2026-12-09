import { API } from "../api.js";

export async function renderQRMenu(container, businessId) {
  if (!businessId) {
    container.innerHTML = `<div style="padding: 40px; text-align: center;">Invalid Restaurant QR Code.</div>`;
    return;
  }

  container.innerHTML = `<div style="padding: 40px; text-align: center; color: #64748B;">Loading Digital Menu...</div>`;

  let menuData;
  try {
    menuData = await API.posPublicMenu(businessId);
  } catch (err) {
    container.innerHTML = `
      <div style="max-width: 480px; margin: 40px auto; padding: 28px; background: #fff; border-radius: 14px; text-align: center; border: 1px solid #E2E8F0;">
        <h2 style="color: #14233D; font-weight: 800; margin-bottom: 8px;">Menu Unavailable</h2>
        <p style="color: #64748B; font-size: 13px;">${err.message}</p>
      </div>
    `;
    return;
  }

  const items = menuData.items || [];
  const categories = ["ALL", ...Array.from(new Set(items.map(i => i.category || "Main Course")))];
  let activeCat = "ALL";
  let cart = []; // { menu_item_id, name, portion, price, qty, image_url }
  let idempotencyKey = `qr_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;

  function render() {
    const filtered = activeCat === "ALL" ? items : items.filter(i => (i.category || "Main Course") === activeCat);
    const totalQty = cart.reduce((s, c) => s + c.qty, 0);
    const totalAmt = cart.reduce((s, c) => s + c.qty * c.price, 0);

    container.innerHTML = `
      <div style="max-width: 720px; margin: 0 auto; padding-bottom: 100px; font-family: 'Inter', sans-serif;">
        <!-- Restaurant Header -->
        <div style="background: linear-gradient(135deg, #14233D, #0C1729); color: #fff; padding: 22px 20px; border-radius: 16px; margin-bottom: 16px; box-shadow: 0 8px 24px rgba(12,23,41,0.18);">
          <div style="display: flex; justify-content: space-between; align-items: center; gap: 10px;">
            <div>
              <div style="font-size: 10px; font-weight: 800; text-transform: uppercase; letter-spacing: 1px; color: #E99A3A;">Digital QR Menu • Table Ordering</div>
              <h1 style="font-size: 22px; font-weight: 800; margin: 4px 0 0 0;">${menuData.restaurant_name}</h1>
              ${menuData.address ? `<div style="font-size: 12px; color: #CBD5E1; margin-top: 4px;">${menuData.address}</div>` : ""}
            </div>
            <div style="background: rgba(233,154,58,0.18); border: 1px solid #E99A3A; color: #FBBF24; padding: 6px 10px; border-radius: 8px; font-size: 11px; font-weight: 700; text-align: center;">
              Offline Counter<br/>Payment
            </div>
          </div>
        </div>

        <!-- Category Filter Pills -->
        <div style="display: flex; gap: 8px; overflow-x: auto; padding-bottom: 8px; margin-bottom: 14px;">
          ${categories.map(cat => `
            <button data-cat="${cat}" class="qr-cat-btn" style="padding: 7px 14px; border-radius: 20px; font-size: 12px; font-weight: 700; white-space: nowrap; cursor: pointer; border: 1px solid ${activeCat === cat ? "#14233D" : "#CBD5E1"}; background: ${activeCat === cat ? "#14233D" : "#FFFFFF"}; color: ${activeCat === cat ? "#FFFFFF" : "#14233D"};">
              ${cat}
            </button>
          `).join("")}
        </div>

        <!-- Menu Items -->
        <div style="display: flex; flex-direction: column; gap: 12px;">
          ${filtered.length === 0 ? `<div style="padding: 30px; text-align: center; background: #fff; border-radius: 12px; color: #64748B;">No items available in this category.</div>` : filtered.map(item => `
            <div style="background: #fff; border: 1px solid #E2E8F0; border-radius: 14px; padding: 14px; display: flex; gap: 14px; align-items: flex-start;">
              ${item.image_url
                ? `<img src="${item.image_url}" alt="${item.name}" style="width: 84px; height: 84px; object-fit: cover; border-radius: 10px; flex-shrink: 0; border: 1px solid #E2E8F0;" />`
                : `<div style="width: 84px; height: 84px; border-radius: 10px; background: #F7F6F2; display: flex; align-items: center; justify-content: center; font-size: 28px; flex-shrink: 0; border: 1px solid #E2E8F0;">🍽️</div>`
              }
              <div style="flex: 1; min-width: 0;">
                <div style="display: flex; align-items: center; gap: 6px; margin-bottom: 4px;">
                  <span style="display: inline-block; width: 10px; height: 10px; border-radius: 50%; background: ${item.is_veg ? "#10B981" : "#EF4444"};"></span>
                  <h3 style="font-size: 15px; font-weight: 800; color: #14233D; margin: 0;">${item.name}</h3>
                </div>
                ${item.description ? `<p style="font-size: 12px; color: #64748B; margin: 0 0 8px 0;">${item.description}</p>` : ""}

                <div style="display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px;">
                  ${(item.portions || []).map(p => {
                    const inCart = cart.find(c => c.menu_item_id === item.id && c.portion === p.label);
                    return `
                      <div style="display: flex; align-items: center; gap: 8px; background: #F8FAFC; border: 1px solid #CBD5E1; border-radius: 8px; padding: 5px 10px;">
                        <span style="font-size: 12px; font-weight: 700; color: #14233D;">${p.label} • ₹${Number(p.price).toFixed(0)}</span>
                        ${inCart ? `
                          <div style="display: flex; align-items: center; gap: 6px;">
                            <button class="qr-qty-dec" data-id="${item.id}" data-portion="${p.label}" style="width: 24px; height: 24px; border-radius: 6px; border: 1px solid #CBD5E1; background: #fff; font-weight: 800; cursor: pointer;">-</button>
                            <span style="font-size: 12px; font-weight: 800; min-width: 16px; text-align: center;">${inCart.qty}</span>
                            <button class="qr-qty-inc" data-id="${item.id}" data-portion="${p.label}" style="width: 24px; height: 24px; border-radius: 6px; border: none; background: #E99A3A; color: #0C1729; font-weight: 800; cursor: pointer;">+</button>
                          </div>
                        ` : `
                          <button class="qr-add-btn" data-id="${item.id}" data-name="${item.name.replace(/"/g, '&quot;')}" data-portion="${p.label}" data-price="${p.price}" style="padding: 4px 10px; border-radius: 6px; border: none; background: #14233D; color: #fff; font-size: 11px; font-weight: 700; cursor: pointer;">+ Add</button>
                        `}
                      </div>
                    `;
                  }).join("")}
                </div>
              </div>
            </div>
          `).join("")}
        </div>

        <!-- Order Checkout Card (when cart has items) -->
        ${totalQty > 0 ? `
          <div style="margin-top: 20px; background: #fff; border: 2px solid #E99A3A; border-radius: 14px; padding: 18px; box-shadow: 0 8px 24px rgba(0,0,0,0.08);">
            <h3 style="font-size: 16px; font-weight: 800; color: #14233D; margin: 0 0 12px 0;">Your Order (${totalQty} items • ₹${totalAmt.toFixed(2)})</h3>
            <div style="display: grid; grid-template-columns: 1fr 1fr; gap: 10px; margin-bottom: 10px;">
              <input id="qr-cust-name" type="text" placeholder="Your Name *" style="padding: 10px; border: 1px solid #CBD5E1; border-radius: 8px; font-size: 13px;" />
              <input id="qr-cust-phone" type="tel" placeholder="Phone Number *" style="padding: 10px; border: 1px solid #CBD5E1; border-radius: 8px; font-size: 13px;" />
            </div>
            <div style="display: grid; grid-template-columns: 1fr 2fr; gap: 10px; margin-bottom: 12px;">
              <input id="qr-table-no" type="text" placeholder="Table No (e.g. T-4)" style="padding: 10px; border: 1px solid #CBD5E1; border-radius: 8px; font-size: 13px;" />
              <input id="qr-order-notes" type="text" placeholder="Special instructions (less spicy, etc.)" style="padding: 10px; border: 1px solid #CBD5E1; border-radius: 8px; font-size: 13px;" />
            </div>
            <div id="qr-order-msg" style="display: none; padding: 10px; border-radius: 8px; font-size: 12.5px; margin-bottom: 10px;"></div>
            <button id="qr-submit-order" style="width: 100%; padding: 13px; border-radius: 10px; border: none; background: linear-gradient(135deg, #E99A3A, #F59E0B); color: #0C1729; font-size: 14px; font-weight: 800; cursor: pointer;">
              Submit Order (Pay ₹${totalAmt.toFixed(2)} Offline at Counter)
            </button>
          </div>
        ` : ""}
      </div>
    `;

    container.querySelectorAll(".qr-cat-btn").forEach(btn => {
      btn.onclick = () => { activeCat = btn.getAttribute("data-cat"); render(); };
    });

    container.querySelectorAll(".qr-add-btn").forEach(btn => {
      btn.onclick = () => {
        cart.push({
          menu_item_id: btn.getAttribute("data-id"),
          name: btn.getAttribute("data-name"),
          portion: btn.getAttribute("data-portion"),
          price: Number(btn.getAttribute("data-price")),
          qty: 1
        });
        render();
      };
    });

    container.querySelectorAll(".qr-qty-inc").forEach(btn => {
      btn.onclick = () => {
        const it = cart.find(c => c.menu_item_id === btn.getAttribute("data-id") && c.portion === btn.getAttribute("data-portion"));
        if (it) it.qty += 1;
        render();
      };
    });

    container.querySelectorAll(".qr-qty-dec").forEach(btn => {
      btn.onclick = () => {
        const idx = cart.findIndex(c => c.menu_item_id === btn.getAttribute("data-id") && c.portion === btn.getAttribute("data-portion"));
        if (idx >= 0) {
          cart[idx].qty -= 1;
          if (cart[idx].qty <= 0) cart.splice(idx, 1);
        }
        render();
      };
    });

    const submitBtn = container.querySelector("#qr-submit-order");
    if (submitBtn) {
      submitBtn.onclick = async () => {
        const custName = container.querySelector("#qr-cust-name").value.trim();
        const custPhone = container.querySelector("#qr-cust-phone").value.trim();
        const tableNo = container.querySelector("#qr-table-no").value.trim();
        const notes = container.querySelector("#qr-order-notes").value.trim();
        const msgBox = container.querySelector("#qr-order-msg");

        if (!custName || custPhone.length < 6) {
          msgBox.style.display = "block";
          msgBox.style.background = "#FEE2E2";
          msgBox.style.color = "#B91C1C";
          msgBox.innerText = "Please enter your Name and Phone Number to place the order.";
          return;
        }

        submitBtn.disabled = true;
        submitBtn.innerText = "Submitting Order...";
        try {
          const res = await API.posSubmitPublicOrder(businessId, {
            customer_name: custName,
            customer_phone: custPhone,
            table_number: tableNo || null,
            notes: notes || null,
            idempotency_key: idempotencyKey,
            items: cart.map(c => ({ menu_item_id: c.menu_item_id, portion: c.portion, qty: c.qty }))
          });
          cart = [];
          idempotencyKey = `qr_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
          container.innerHTML = `
            <div style="max-width: 480px; margin: 40px auto; padding: 28px; background: #fff; border-radius: 16px; text-align: center; border: 2px solid #10B981;">
              <div style="font-size: 42px; margin-bottom: 10px;">✅</div>
              <h2 style="color: #14233D; font-weight: 800; margin: 0 0 8px 0;">Order Sent to Kitchen!</h2>
              <div style="font-size: 14px; font-weight: 700; color: #E99A3A; margin-bottom: 12px;">Order No: ${res.order_number}</div>
              <p style="font-size: 13px; color: #475569; margin-bottom: 16px;">Total Amount: <b>₹${Number(res.total_amount).toFixed(2)}</b><br/>${res.payment_note}</p>
              <button onclick="window.location.reload()" style="padding: 10px 20px; border-radius: 8px; border: none; background: #14233D; color: #fff; font-weight: 700; cursor: pointer;">Order More Items</button>
            </div>
          `;
        } catch (err) {
          msgBox.style.display = "block";
          msgBox.style.background = "#FEE2E2";
          msgBox.style.color = "#B91C1C";
          msgBox.innerText = err.message;
          submitBtn.disabled = false;
          submitBtn.innerText = `Submit Order (Pay ₹${totalAmt.toFixed(2)} Offline at Counter)`;
        }
      };
    }
  }

  render();
}
