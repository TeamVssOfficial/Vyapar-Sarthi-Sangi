import { API } from "../api.js";
import { formatMarkdown } from "../utils/markdown_renderer.js";

const MODULE_PRESETS = {
  dashboard: {
    label: "Business Sarthi",
    prompts: [
      "Mere business ki sales kaisi chal rahi hai?",
      "Compare my sales, inventory, expenses and customer performance",
      "Which VSS AI module should I use next?"
    ]
  },
  pos_billing: {
    label: "AI Billing Assistant",
    prompts: [
      "Summarize today's sales and pending bills",
      "Which products sell most frequently?",
      "Show unusual discounts or payment gaps"
    ]
  },
  inventory: {
    label: "AI Inventory Sarthi",
    prompts: [
      "Identify low-stock products and reorder quantities",
      "Which items are out of stock or slow moving?",
      "Recommend stock optimization steps"
    ]
  },
  finance: {
    label: "AI Finance Sarthi",
    prompts: [
      "Summarize profit, loss, and cash-flow trends",
      "Highlight financial risks or unusual expenses",
      "Compare revenue vs cost margins"
    ]
  },
  excel: {
    label: "AI Excel Assistant",
    prompts: [
      "Is sheet mein top 10 selling products dikhao",
      "Is excel sheet me naam aur ID kahan hai?",
      "Suggest formulas and cleaning steps for this sheet"
    ]
  },
  data_intelligence: {
    label: "AI Data Analyst",
    prompts: [
      "What are the most important findings in this dataset?",
      "Explain missing values, duplicates, and outliers",
      "Which columns hold product names, IDs, and amounts?"
    ]
  },
  bi_studio: {
    label: "AI Visualization Assistant",
    prompts: [
      "Recommend the best charts for this dataset",
      "Explain key KPIs and category revenue share",
      "Create a monthly sales trend chart"
    ]
  },
  ml_studio: {
    label: "AI Model Assistant",
    prompts: [
      "Recommend suitable ML algorithms and target columns",
      "Check for possible data leakage or missing features",
      "Explain how to interpret model accuracy and R2"
    ]
  },
  reports: {
    label: "AI Report Assistant",
    prompts: [
      "Generate an executive summary for this dataset",
      "Highlight top risks and action items for my business"
    ]
  }
};

export function resolveModuleFromRoute(route) {
  const r = (route || "").toLowerCase();
  if (r.includes("pos-billing")) return "pos_billing";
  if (r.includes("inventory")) return "inventory";
  if (r.includes("finance")) return "finance";
  if (r.includes("excel")) return "excel";
  if (r.includes("bi-dashboard") || r.includes("analytics")) return "bi_studio";
  if (r.includes("ml-studio")) return "ml_studio";
  if (r.includes("data-studio") || r.includes("auto-analyst") || r.includes("datasets")) return "data_intelligence";
  if (r.includes("reports")) return "reports";
  return "dashboard";
}

let _copilotMounted = false;
let _currentModule = "dashboard";
let _chatLog = [];
let _allowCloud = true;

export function mountContextualAICopilot() {
  if (_copilotMounted) return;
  _copilotMounted = true;

  const fab = document.createElement("button");
  fab.id = "vss-ai-copilot-fab";
  fab.innerHTML = "✨ Ask AI Sarthi";
  fab.style.cssText = "position: fixed; bottom: 22px; right: 22px; z-index: 950; background: #14233D; color: #fff; border: 2px solid #E99A3A; border-radius: 28px; padding: 11px 18px; font-size: 13px; font-weight: 800; cursor: pointer; box-shadow: 0 8px 24px rgba(20,35,61,0.28); display: flex; align-items: center; gap: 8px;";

  const drawer = document.createElement("div");
  drawer.id = "vss-ai-copilot-drawer";
  drawer.style.cssText = "display: none; position: fixed; bottom: 76px; right: 22px; width: min(410px, calc(100vw - 24px)); max-height: 76dvh; z-index: 960; background: #fff; border: 1px solid #CBD5E1; border-top: 4px solid #E99A3A; border-radius: 14px; box-shadow: 0 18px 40px rgba(12,23,41,0.24); flex-direction: column; overflow: hidden; font-family: 'Inter', sans-serif; padding-bottom: env(safe-area-inset-bottom, 0px);";

  drawer.innerHTML = `
    <div style="background: #14233D; color: #fff; padding: 12px 14px; display: flex; justify-content: space-between; align-items: center;">
      <div>
        <div id="copilot-title" style="font-size: 13.5px; font-weight: 800;">✨ AI Business Sarthi</div>
        <div id="copilot-quota" style="font-size: 11px; color: #FDE68A; margin-top: 2px;">Checking plan quota...</div>
      </div>
      <div style="display: flex; align-items: center; gap: 8px;">
        <label style="font-size: 10.5px; display: flex; align-items: center; gap: 4px; cursor: pointer; color: #E2E8F0;" title="Uncheck to process strictly on local PC without cloud AI">
          <input id="copilot-cloud-toggle" type="checkbox" checked /> Cloud AI
        </label>
        <button id="copilot-close" style="background: none; border: none; color: #fff; font-size: 18px; cursor: pointer; line-height: 1;">×</button>
      </div>
    </div>
    <div id="copilot-presets" style="padding: 8px 12px; background: #F7F6F2; border-bottom: 1px solid #E2E8F0; display: flex; gap: 6px; overflow-x: auto;"></div>
    <div id="copilot-messages" style="flex: 1; overflow-y: auto; padding: 12px; display: flex; flex-direction: column; gap: 10px; min-height: 220px; max-height: 360px; background: #F8FAFC;">
      <div style="font-size: 12px; color: #64748B; background: #fff; border: 1px solid #E2E8F0; border-radius: 10px; padding: 10px;">
        Namaste! Main aapka contextual <b>VSS AI Sarthi</b> hoon. Is screen ke data aur business records par koi bhi sawal poochein.
      </div>
    </div>
    <form id="copilot-form" style="padding: 10px; border-top: 1px solid #E2E8F0; background: #fff; display: flex; gap: 8px;">
      <input id="copilot-input" type="text" placeholder="Ask AI about this screen..." style="flex: 1; padding: 8px 10px; border: 1px solid #CBD5E1; border-radius: 8px; font-size: 12.5px;" />
      <button type="submit" style="padding: 8px 14px; background: #E99A3A; color: #14233D; border: none; border-radius: 8px; font-size: 12.5px; font-weight: 800; cursor: pointer;">Send</button>
    </form>
  `;

  document.body.appendChild(fab);
  document.body.appendChild(drawer);

  const refreshPresets = async () => {
    const meta = MODULE_PRESETS[_currentModule] || MODULE_PRESETS.dashboard;
    drawer.querySelector("#copilot-title").textContent = `✨ ${meta.label}`;
    const pEl = drawer.querySelector("#copilot-presets");
    pEl.innerHTML = meta.prompts.map(p => `
      <button type="button" class="copilot-chip" style="padding: 4px 10px; border-radius: 14px; border: 1px solid #CBD5E1; background: #fff; font-size: 11px; font-weight: 600; color: #14233D; white-space: nowrap; cursor: pointer;">${p}</button>
    `).join("");
    pEl.querySelectorAll(".copilot-chip").forEach(btn => {
      btn.onclick = () => {
        drawer.querySelector("#copilot-input").value = btn.textContent;
        drawer.querySelector("#copilot-form").dispatchEvent(new Event("submit", { cancelable: true }));
      };
    });

    try {
      const ent = await API.getMyEntitlements();
      const q = ent.ai_usage || {};
      drawer.querySelector("#copilot-quota").textContent = `${ent.plan_name || "Plan"} • ${q.remaining ?? "--"} / ${q.limit ?? "--"} AI left`;
    } catch {
      drawer.querySelector("#copilot-quota").textContent = "Sign in to activate AI quota";
    }
  };

  fab.onclick = () => {
    const isOpen = drawer.style.display === "flex";
    drawer.style.display = isOpen ? "none" : "flex";
    if (!isOpen) refreshPresets();
  };
  drawer.querySelector("#copilot-close").onclick = () => { drawer.style.display = "none"; };
  drawer.querySelector("#copilot-cloud-toggle").onchange = (e) => { _allowCloud = e.target.checked; };

  drawer.querySelector("#copilot-form").onsubmit = async (e) => {
    e.preventDefault();
    const input = drawer.querySelector("#copilot-input");
    const q = (input.value || "").trim();
    if (!q) return;
    input.value = "";

    const msgBox = drawer.querySelector("#copilot-messages");
    msgBox.innerHTML += `<div style="align-self: flex-end; max-width: 85%; background: #14233D; color: #fff; padding: 8px 12px; border-radius: 10px; font-size: 12.5px;">${q.replace(/</g, "&lt;")}</div>`;
    const loadingId = "copilot-wait-" + Date.now();
    msgBox.innerHTML += `<div id="${loadingId}" style="align-self: flex-start; background: #fff; border: 1px solid #E2E8F0; padding: 8px 12px; border-radius: 10px; font-size: 12px; color: #64748B;">Analyzing live workspace data...</div>`;
    msgBox.scrollTop = msgBox.scrollHeight;

    try {
      const dsId = localStorage.getItem("vss_active_dataset_id") || null;
      const res = await API.askContextualAI({
        question: q,
        dataset_id: dsId,
        module: _currentModule,
        allow_cloud_share: _allowCloud
      });
      const waitEl = drawer.querySelector(`#${loadingId}`);
      if (waitEl) waitEl.remove();

      const htmlAns = typeof formatMarkdown === "function" ? formatMarkdown(res.answer || res.content || "") : (res.answer || "");
      msgBox.innerHTML += `<div style="align-self: flex-start; max-width: 95%; background: #fff; border: 1px solid #E2E8F0; border-radius: 10px; padding: 10px 12px; font-size: 12.5px; color: #0C1729; line-height: 1.45;">${htmlAns}</div>`;
      if (res.ai_usage) {
        drawer.querySelector("#copilot-quota").textContent = `${res.plan_code || "Active"} • ${res.ai_usage.remaining} / ${res.ai_usage.limit} AI left`;
      }
    } catch (err) {
      const waitEl = drawer.querySelector(`#${loadingId}`);
      if (waitEl) waitEl.remove();
      const msg = err?.message || "AI request failed";
      msgBox.innerHTML += `
        <div style="align-self: flex-start; max-width: 95%; background: #FEF2F2; border: 1px solid #FCA5A5; border-radius: 10px; padding: 10px 12px; font-size: 12px; color: #991B1B;">
          <b>Notice:</b> ${msg}
          <div style="margin-top: 6px;">
            <button onclick="window.navigateTo('#subscription')" style="padding: 4px 10px; border-radius: 6px; border: none; background: #E99A3A; color: #14233D; font-weight: 800; font-size: 11px; cursor: pointer;">Upgrade Plan →</button>
          </div>
        </div>
      `;
    }
    msgBox.scrollTop = msgBox.scrollHeight;
  };
}

export function updateCopilotModule(route) {
  _currentModule = resolveModuleFromRoute(route);
  const drawer = document.getElementById("vss-ai-copilot-drawer");
  if (drawer && drawer.style.display === "flex") {
    const meta = MODULE_PRESETS[_currentModule] || MODULE_PRESETS.dashboard;
    const titleEl = drawer.querySelector("#copilot-title");
    if (titleEl) titleEl.textContent = `✨ ${meta.label}`;
  }
}
