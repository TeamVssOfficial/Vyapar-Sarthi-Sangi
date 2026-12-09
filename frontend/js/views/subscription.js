import { API } from "../api.js";

export async function renderSubscription(container) {
  container.innerHTML = `
    <div style="max-width: 1100px; margin: 0 auto; padding: 24px 16px; font-family: 'Inter', sans-serif;">
      
      <!-- Top Header Navigation -->
      <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 24px; flex-wrap: wrap; gap: 12px;">
        <div>
          <div style="display: flex; align-items: center; gap: 8px; margin-bottom: 4px;">
            <span style="font-size: 11px; font-weight: 800; background: rgba(233, 154, 58, 0.15); color: #B45309; padding: 3px 8px; border-radius: 4px; text-transform: uppercase; letter-spacing: 0.5px;">
              Access & Billing Management
            </span>
          </div>
          <h1 style="font-size: 24px; font-weight: 800; color: #14233D; margin: 0; font-family: 'Manrope', sans-serif;">
            Vyapar Verse Subscriptions & Plans
          </h1>
          <p style="font-size: 13px; color: #64748B; margin: 4px 0 0 0;">
            Manage your Free Trial, upgrade to Vyapar Business, and review billing history.
          </p>
        </div>
        
        <div style="display: flex; gap: 10px;">
          <button id="btn-sub-refresh" class="btn btn-outline" style="font-size: 12px; padding: 6px 14px; display: inline-flex; align-items: center; gap: 6px;">
            <span>↻</span> Refresh Status
          </button>
          <button onclick="window.navigateTo('#overview')" class="btn" style="background: rgba(20, 35, 61, 0.08); color: #14233D; border: 1px solid #CBD5E1; font-size: 12px; padding: 6px 14px; font-weight: 700; display: inline-flex; align-items: center; gap: 6px; cursor: pointer;">
            <span>&larr;</span> Launchpad
          </button>
        </div>
      </div>

      <!-- Notification Banner -->
      <div id="sub-alert-box" style="display: none; padding: 14px 18px; border-radius: 8px; margin-bottom: 20px; font-size: 13px; font-weight: 600; line-height: 1.5;"></div>

      <!-- Current Subscription Status Hero Card -->
      <div id="current-sub-hero-card" style="background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 12px; padding: 24px; margin-bottom: 30px; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.05); position: relative; overflow: hidden;">
        <div style="display: flex; justify-content: space-between; align-items: flex-start; flex-wrap: wrap; gap: 16px;">
          <div style="flex: 1; min-width: 260px;">
            <div style="display: flex; align-items: center; gap: 10px; margin-bottom: 8px;">
              <span id="sub-status-badge" style="display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border-radius: 20px; font-size: 11px; font-weight: 800; text-transform: uppercase; background: #F1F5F9; color: #475569;">
                Loading Subscription...
              </span>
              <span id="sub-role-badge" style="font-size: 11px; color: #64748B; font-weight: 600;"></span>
            </div>
            
            <h2 id="sub-plan-title" style="font-size: 20px; font-weight: 800; color: #14233D; margin: 0 0 6px 0;">
              Checking Plan...
            </h2>
            <p id="sub-plan-desc" style="font-size: 13px; color: #64748B; margin: 0; max-width: 650px;">
              Connecting to secure subscription ledger...
            </p>
          </div>

          <div id="sub-expiry-box" style="background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 8px; padding: 14px 18px; text-align: right; min-width: 200px;">
            <div style="font-size: 11px; font-weight: 700; color: #64748B; text-transform: uppercase; margin-bottom: 4px;">Trial / Access Expiry</div>
            <div id="sub-expiry-date" style="font-size: 14px; font-weight: 800; color: #14233D;">--</div>
            <div id="sub-days-remaining" style="font-size: 12px; font-weight: 700; color: #E99A3A; margin-top: 2px;">--</div>
          </div>
        </div>

        <!-- Days Remaining Progress Bar -->
        <div id="sub-progress-container" style="margin-top: 20px; display: none;">
          <div style="display: flex; justify-content: space-between; font-size: 11px; font-weight: 600; color: #64748B; margin-bottom: 6px;">
            <span>Access Timeline</span>
            <span id="sub-progress-label">Active</span>
          </div>
          <div style="width: 100%; height: 8px; background: #E2E8F0; border-radius: 4px; overflow: hidden;">
            <div id="sub-progress-bar" style="height: 100%; width: 100%; background: linear-gradient(90deg, #10B981, #059669); transition: width 0.4s ease;"></div>
          </div>
        </div>

        <!-- Granted Features Strip -->
        <div style="margin-top: 18px; padding-top: 16px; border-top: 1px solid #F1F5F9; display: flex; align-items: center; justify-content: space-between; flex-wrap: wrap; gap: 10px;">
          <div style="display: flex; align-items: center; gap: 12px; flex-wrap: wrap; font-size: 12px; color: #334155;">
            <span style="font-weight: 700; color: #14233D;">Included Features:</span>
            <span style="display: inline-flex; align-items: center; gap: 4px; color: #047857;">✓ Auto Data Science Agent</span>
            <span style="display: inline-flex; align-items: center; gap: 4px; color: #047857;">✓ Vyapar Excel Studio</span>
            <span style="display: inline-flex; align-items: center; gap: 4px; color: #047857;">✓ BI Dashboards</span>
            <span style="display: inline-flex; align-items: center; gap: 4px; color: #047857;">✓ Vyapar AI Sarthi</span>
            <span style="display: inline-flex; align-items: center; gap: 4px; color: #047857;">✓ Boardroom Reports</span>
          </div>

          <div id="sub-admin-quick-link" style="display: none;">
            <a href="#admin-subscriptions" style="font-size: 12px; font-weight: 700; color: #2563EB; text-decoration: none; display: inline-flex; align-items: center; gap: 4px;">
              ⚙️ Open Company Admin Subscriptions &rarr;
            </a>
          </div>
        </div>

        <div id="sub-ai-quota-box" style="margin-top: 16px; background: #F7F6F2; border: 1px solid #E2E8F0; border-radius: 8px; padding: 12px 16px;">
          <div style="display: flex; justify-content: space-between; font-size: 12px; font-weight: 700; color: #14233D; margin-bottom: 6px;">
            <span>Monthly Contextual AI Quota</span>
            <span id="sub-ai-quota-text">-- / -- requests</span>
          </div>
          <div style="height: 8px; background: #E2E8F0; border-radius: 99px; overflow: hidden;">
            <div id="sub-ai-quota-bar" style="height: 100%; width: 0%; background: #31856C; transition: width 0.3s ease;"></div>
          </div>
        </div>
      </div>

      <!-- Subscription Options Section (Free Trial vs Paid Plan) -->
      <div style="margin-bottom: 30px;">
        <div style="text-align: center; margin-bottom: 24px;">
          <h2 style="font-size: 20px; font-weight: 800; color: #14233D; margin-bottom: 6px; font-family: 'Manrope', sans-serif;">
            Select Your Business Plan
          </h2>
          <p style="font-size: 13px; color: #64748B; max-width: 600px; margin: 0 auto;">
            Experience 100% of VSS AI features with zero upfront payment during Free Trial, or upgrade for uninterrupted operations.
          </p>
        </div>

        <div style="display: grid; grid-cols-1; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 24px;">
          
          <!-- Plan Card 1: Free Trial -->
          <div id="card-free-trial" style="background: #FFFFFF; border: 2px solid #E2E8F0; border-radius: 12px; padding: 24px; display: flex; flex-direction: column; justify-content: space-between; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.03); transition: transform 0.2s ease, border-color 0.2s ease;">
            <div>
              <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 12px;">
                <span style="background: rgba(16, 185, 129, 0.1); color: #047857; font-size: 11px; font-weight: 800; padding: 4px 10px; border-radius: 20px; text-transform: uppercase;">
                  Full Feature Trial
                </span>
                <span id="trial-duration-badge" style="font-size: 12px; font-weight: 700; color: #64748B;">
                  7 Days Free
                </span>
              </div>

              <h3 style="font-size: 20px; font-weight: 800; color: #14233D; margin: 0 0 4px 0;">Free Trial</h3>
              <p style="font-size: 12px; color: #64748B; margin-bottom: 16px;">
                Evaluate every enterprise module with your actual sales and inventory spreadsheets. Zero card required.
              </p>

              <div style="display: flex; align-items: baseline; gap: 4px; margin-bottom: 20px;">
                <span style="font-size: 32px; font-weight: 900; color: #14233D;">₹0</span>
                <span style="font-size: 13px; color: #64748B; font-weight: 600;">for evaluation period</span>
              </div>

              <ul style="list-style: none; padding: 0; margin: 0 0 24px 0; font-size: 13px; color: #334155; line-height: 2;">
                <li style="display: flex; align-items: center; gap: 8px;">
                  <span style="color: #10B981; font-weight: bold;">✓</span> <b>All Features Unlocked</b> (Zero restriction)
                </li>
                <li style="display: flex; align-items: center; gap: 8px;">
                  <span style="color: #10B981; font-weight: bold;">✓</span> Auto AI Data Science & Cleaning
                </li>
                <li style="display: flex; align-items: center; gap: 8px;">
                  <span style="color: #10B981; font-weight: bold;">✓</span> Vyapar Excel Studio with typing & formulas
                </li>
                <li style="display: flex; align-items: center; gap: 8px;">
                  <span style="color: #10B981; font-weight: bold;">✓</span> Business Intelligence & Sales Run-Rate
                </li>
                <li style="display: flex; align-items: center; gap: 8px;">
                  <span style="color: #10B981; font-weight: bold;">✓</span> Vyapar AI Sarthi Business Copilot
                </li>
                <li style="display: flex; align-items: center; gap: 8px;">
                  <span style="color: #10B981; font-weight: bold;">✓</span> Company-Admin Controlled Extension Support
                </li>
              </ul>
            </div>

            <div id="trial-action-container">
              <button id="btn-start-trial" class="btn" style="width: 100%; padding: 12px; font-weight: 800; font-size: 13px; background: #14233D; color: #FFFFFF; border: none; border-radius: 8px; cursor: pointer; transition: background 0.2s ease;">
                Start Free Trial
              </button>
            </div>
          </div>

          <!-- Hidden legacy container kept for status handler compatibility -->
          <div id="card-paid-plan" style="display: none;">
            <span id="biz-price-display"></span>
            <div id="paid-action-container">
              <button id="btn-subscribe-biz"></button>
            </div>
          </div>

        </div>
      </div>

      <!-- Four-Tier Plans Matrix (Starter ₹99, Smart ₹499, Professional ₹1,999, Business Premium ₹4,999) -->
      <div style="margin-bottom: 30px;">
        <h2 style="font-size: 18px; font-weight: 800; color: #14233D; margin: 0 0 6px 0;">Choose Your Vyapar Verse Tier</h2>
        <p style="font-size: 12.5px; color: #64748B; margin: 0 0 16px 0;">All plans preserve your local business data. Upgrade or switch anytime.</p>
        <div id="four-tier-plans-grid" style="display: grid; grid-template-columns: repeat(auto-fit, minmax(235px, 1fr)); gap: 16px;"></div>
      </div>

      <!-- Referral Code & Tester Plan Switcher Card -->
      <div style="background: #F7F6F2; border: 1px dashed #94A3B8; border-radius: 12px; padding: 18px 22px; margin-bottom: 30px;">
        <div style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px;">
          <div>
            <h3 style="font-size: 15px; font-weight: 800; color: #14233D; margin: 0 0 4px 0;">🎁 Have a Referral Code?</h3>
            <p style="font-size: 12px; color: #64748B; margin: 0;">Enter your Referral Code to unlock Tester Access and test any plan (₹99, ₹499, ₹1,999, ₹4,999) for free.</p>
          </div>
          <div style="display: flex; gap: 8px; flex-wrap: wrap; align-items: center;">
            <input id="tester-code-input" type="text" placeholder="Enter Referral Code..." style="padding: 8px 12px; border: 1px solid #CBD5E1; border-radius: 8px; font-size: 12.5px; min-width: 190px;" />
            <button id="btn-activate-tester" class="btn btn-saffron" style="padding: 8px 16px; font-size: 12.5px; font-weight: 800;">Apply Referral Code</button>
          </div>
        </div>

        <div id="tester-plan-switcher" style="display: none; margin-top: 16px; padding-top: 14px; border-top: 1px solid #E2E8F0;">
          <div style="font-size: 12.5px; font-weight: 800; color: #047857; margin-bottom: 10px;">
            🧪 Tester Mode Unlocked — Select Any Plan to Test Live:
          </div>
          <div style="display: flex; gap: 8px; flex-wrap: wrap;">
            <button class="btn-tester-switch btn btn-outline" data-plan="starter_99" style="font-size: 12px; padding: 8px 14px; font-weight: 700;">Test Starter (₹99)</button>
            <button class="btn-tester-switch btn btn-outline" data-plan="smart_499" style="font-size: 12px; padding: 8px 14px; font-weight: 700;">Test Smart (₹499)</button>
            <button class="btn-tester-switch btn btn-outline" data-plan="pro_1999" style="font-size: 12px; padding: 8px 14px; font-weight: 700;">Test Professional (₹1,999)</button>
            <button class="btn-tester-switch btn btn-saffron" data-plan="business_4999" style="font-size: 12px; padding: 8px 14px; font-weight: 800;">Test Business Premium (₹4,999)</button>
          </div>
        </div>
      </div>

      <!-- Payment History & Ledger Card -->
      <div style="background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 12px; padding: 24px; box-shadow: 0 4px 6px -1px rgba(0,0,0,0.05);">
        <h3 style="font-size: 16px; font-weight: 800; color: #14233D; margin: 0 0 16px 0;">
          Payment & Billing History
        </h3>

        <div id="payment-history-container">
          <div style="text-align: center; padding: 24px; color: #94A3B8; font-size: 13px;">
            No transactions recorded yet.
          </div>
        </div>
      </div>

    </div>

    <!-- Payment Modal (For Sandbox / Testing or Razorpay Fallback) -->
    <div id="sub-payment-modal" class="modal-overlay" style="display: none;">
      <div class="modal-content" style="max-width: 460px; padding: 24px;">
        <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 16px;">
          <h3 style="font-size: 16px; font-weight: 800; color: #14233D;">Complete Subscription Payment</h3>
          <button id="btn-close-payment-modal" style="background: none; border: none; font-size: 20px; cursor: pointer; color: #64748B;">&times;</button>
        </div>

        <div id="payment-modal-body" style="font-size: 13px; color: #334155; line-height: 1.6;">
          <!-- Injected dynamically -->
        </div>
      </div>
    </div>
  `;

  const alertBox = container.querySelector("#sub-alert-box");
  const statusBadge = container.querySelector("#sub-status-badge");
  const planTitle = container.querySelector("#sub-plan-title");
  const planDesc = container.querySelector("#sub-plan-desc");
  const expiryDateVal = container.querySelector("#sub-expiry-date");
  const daysRemVal = container.querySelector("#sub-days-remaining");
  const progressContainer = container.querySelector("#sub-progress-container");
  const progressBar = container.querySelector("#sub-progress-bar");
  const progressLabel = container.querySelector("#sub-progress-label");
  const trialActionContainer = container.querySelector("#trial-action-container");
  const paidActionContainer = container.querySelector("#paid-action-container");
  const bizPriceDisplay = container.querySelector("#biz-price-display");
  const trialDurationBadge = container.querySelector("#trial-duration-badge");
  const paymentHistoryContainer = container.querySelector("#payment-history-container");
  const adminQuickLink = container.querySelector("#sub-admin-quick-link");
  const roleBadge = container.querySelector("#sub-role-badge");

  function showAlert(msg, type = "info") {
    if (!alertBox) return;
    alertBox.style.display = "block";
    alertBox.innerText = msg;
    if (type === "success") {
      alertBox.style.background = "#ECFDF5";
      alertBox.style.color = "#065F46";
      alertBox.style.border = "1px solid #A7F3D0";
    } else if (type === "warning") {
      alertBox.style.background = "#FFFBEB";
      alertBox.style.color = "#92400E";
      alertBox.style.border = "1px solid #FDE68A";
    } else if (type === "error") {
      alertBox.style.background = "#FEF2F2";
      alertBox.style.color = "#991B1B";
      alertBox.style.border = "1px solid #FECACA";
    } else {
      alertBox.style.background = "#EFF6FF";
      alertBox.style.color = "#1E40AF";
      alertBox.style.border = "1px solid #BFDBFE";
    }
  }

  async function loadSubscriptionData() {
    try {
      // 1. Fetch plans
      const plansRes = await API.getSubscriptionPlans();
      const plans = (plansRes && plansRes.plans) || [];
      const trialPlan = plans.find(p => p.code === "free_trial");
      const bizPlan = plans.find(p => p.code === "vyapar_business");

      if (bizPlan && bizPriceDisplay) {
        bizPriceDisplay.innerText = `₹${Math.round(bizPlan.price_inr)}`;
      }
      if (trialPlan && trialDurationBadge) {
        trialDurationBadge.innerText = `${trialPlan.trial_days_default || 7} Days Free`;
      }

      // 2. Fetch current user subscription
      const sub = await API.getCurrentSubscription();

      if (sub.user_role === "admin") {
        if (adminQuickLink) adminQuickLink.style.display = "block";
        if (roleBadge) roleBadge.innerText = "(Company Administrator)";
      }

      // Update hero card based on status
      const status = sub.status || "NONE";
      const isTrial = sub.plan_code === "free_trial";

      if (status === "TRIAL_ACTIVE") {
        statusBadge.innerText = "● Free Trial Active (Full Access)";
        statusBadge.style.background = "#DCFCE7";
        statusBadge.style.color = "#15803D";

        planTitle.innerText = "Vyapar Verse Free Trial";
        planDesc.innerText = `Your free evaluation period is active with full access to all 7 AI Operating Suites. Controlled by company administrator policy.`;

        expiryDateVal.innerText = sub.trial_end_ist || "Calculated by Admin";
        daysRemVal.innerText = `${sub.days_remaining} Days Remaining`;

        progressContainer.style.display = "block";
        progressLabel.innerText = `${sub.days_remaining} Days Remaining (${sub.hours_remaining} hrs)`;
        const pct = Math.min(100, Math.max(10, (sub.days_remaining / 7) * 100));
        progressBar.style.width = `${pct}%`;

        trialActionContainer.innerHTML = `
          <button disabled class="btn" style="width: 100%; padding: 12px; font-weight: 700; font-size: 13px; background: #E2E8F0; color: #64748B; border: none; border-radius: 8px; cursor: not-allowed;">
            ✓ Active Free Trial (${sub.days_remaining}d Left)
          </button>
        `;

        paidActionContainer.innerHTML = `
          <button id="btn-upgrade-now" class="btn btn-saffron" style="width: 100%; padding: 12px; font-weight: 800; font-size: 13px; border-radius: 8px;">
            Upgrade to Vyapar Business Now
          </button>
        `;
        const upBtn = container.querySelector("#btn-upgrade-now");
        if (upBtn) upBtn.onclick = () => handleStartPayment(bizPlan);

      } else if (status === "TRIAL_EXPIRED") {
        statusBadge.innerText = "● Free Trial Expired";
        statusBadge.style.background = "#FEF2F2";
        statusBadge.style.color = "#DC2626";

        planTitle.innerText = "Free Trial Has Expired";
        planDesc.innerText = "Your trial period ended. Your saved datasets, business workbooks, and analyses are safely preserved. Upgrade to continue.";

        expiryDateVal.innerText = sub.trial_end_ist || "Expired";
        daysRemVal.innerText = "0 Days Remaining";
        daysRemVal.style.color = "#DC2626";

        showAlert("Your Free Trial has expired. Please upgrade to Vyapar Business to continue executing automated AI analytics. Your data is 100% safe.", "warning");

        trialActionContainer.innerHTML = `
          <button disabled class="btn" style="width: 100%; padding: 12px; font-weight: 700; font-size: 13px; background: #F1F5F9; color: #94A3B8; border: none; border-radius: 8px; cursor: not-allowed;">
            Trial Already Completed
          </button>
        `;

        paidActionContainer.innerHTML = `
          <button id="btn-renew-biz" class="btn btn-saffron" style="width: 100%; padding: 12px; font-weight: 800; font-size: 13px; border-radius: 8px;">
            Upgrade to Vyapar Business — ₹${bizPlan ? Math.round(bizPlan.price_inr) : 799}/mo
          </button>
        `;
        const renBtn = container.querySelector("#btn-renew-biz");
        if (renBtn) renBtn.onclick = () => handleStartPayment(bizPlan);

      } else if (status === "ACTIVE") {
        const activePlanTitle = sub.plan_name || "Vyapar Business";
        statusBadge.innerText = `● ${activePlanTitle} Active (Paid)`;
        statusBadge.style.background = "#FEF3C7";
        statusBadge.style.color = "#B45309";

        planTitle.innerText = `${activePlanTitle} License`;
        planDesc.innerText = `Your ${activePlanTitle} subscription is active. Enjoy AI assistance, automated pipelines, and local-first business tools.`;

        expiryDateVal.innerText = sub.period_end_ist || "Active";
        daysRemVal.innerText = `${sub.days_remaining} Days in Current Period`;
        daysRemVal.style.color = "#047857";

        progressContainer.style.display = "block";
        progressLabel.innerText = `Current Billing Cycle: ${sub.days_remaining} Days Remaining`;

        trialActionContainer.innerHTML = `
          <button disabled class="btn" style="width: 100%; padding: 12px; font-weight: 700; font-size: 13px; background: #F1F5F9; color: #94A3B8; border: none; border-radius: 8px; cursor: not-allowed;">
            Enterprise Plan Active
          </button>
        `;

        paidActionContainer.innerHTML = `
          <button disabled class="btn" style="width: 100%; padding: 12px; font-weight: 800; font-size: 13px; background: #ECFDF5; color: #047857; border: 1px solid #A7F3D0; border-radius: 8px; cursor: default;">
            ✓ Active Commercial Plan
          </button>
        `;

      } else {
        // NONE or other
        statusBadge.innerText = "● No Active Subscription";
        statusBadge.style.background = "#F1F5F9";
        statusBadge.style.color = "#64748B";

        planTitle.innerText = "Ready to Unlock VSS AI";
        planDesc.innerText = "Select Free Trial to test with your actual spreadsheets or subscribe to Vyapar Business for immediate commercial access.";

        expiryDateVal.innerText = "Not Activated";
        daysRemVal.innerText = "Trial Available";

        const startTrialBtn = container.querySelector("#btn-start-trial");
        if (startTrialBtn) {
          startTrialBtn.onclick = handleStartFreeTrial;
        }

        const subBizBtn = container.querySelector("#btn-subscribe-biz");
        if (subBizBtn) {
          subBizBtn.onclick = () => handleStartPayment(bizPlan);
        }
      }

      // Populate AI Quota Box
      const aiUsage = sub.ai_usage || {};
      const qText = container.querySelector("#sub-ai-quota-text");
      const qBar = container.querySelector("#sub-ai-quota-bar");
      if (qText && qBar) {
        const used = aiUsage.used || 0;
        const limit = aiUsage.limit || 0;
        const pct = Math.min(100, aiUsage.pct_used || 0);
        qText.textContent = `${used} / ${limit} requests used (${aiUsage.remaining ?? 0} remaining)`;
        qBar.style.width = `${pct}%`;
        qBar.style.background = pct >= 90 ? "#DC2626" : (pct >= 70 ? "#E99A3A" : "#31856C");
      }

      // Render 4-Tier Configurable Plans Grid
      const tierGrid = container.querySelector("#four-tier-plans-grid");
      if (tierGrid) {
        const paidTiers = plans.filter(p => !p.is_trial && p.code !== "vyapar_business");
        tierGrid.innerHTML = paidTiers.map(p => {
          const ent = p.entitlements || {};
          const isCurrent = sub.plan_code === p.code && sub.status === "ACTIVE";
          const isPop = p.code === "smart_499";
          const mods = Array.isArray(ent.modules) ? (ent.modules.includes("*") ? "All Modules + Cross-Module AI" : ent.modules.map(m => m.replace("_", " ")).join(", ")) : "Standard";
          return `
            <div style="background: #fff; border: ${isCurrent ? "2px solid #31856C" : (isPop ? "2px solid #E99A3A" : "1px solid #E2E8F0")}; border-radius: 12px; padding: 18px; display: flex; flex-direction: column; justify-content: space-between; box-shadow: 0 4px 10px rgba(0,0,0,0.04);">
              <div>
                <div style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;">
                  <span style="font-size: 16px; font-weight: 800; color: #14233D;">${p.name}</span>
                  ${isPop ? `<span style="background: #E99A3A; color: #0C1729; font-size: 10px; font-weight: 900; padding: 2px 8px; border-radius: 10px;">POPULAR</span>` : ""}
                </div>
                <div style="font-size: 26px; font-weight: 900; color: #14233D; margin-bottom: 6px;">₹${Math.round(p.price_inr)}<span style="font-size: 12px; font-weight: 600; color: #64748B;">/month</span></div>
                <p style="font-size: 12px; color: #64748B; margin: 0 0 12px 0; min-height: 34px;">${p.description || ""}</p>
                <div style="font-size: 11.5px; color: #334155; line-height: 1.7; border-top: 1px solid #F1F5F9; padding-top: 10px; margin-bottom: 14px;">
                  <div>✓ <b>AI Quota:</b> ${ent.ai_quota_monthly || 0} req/mo (${ent.ai_tier || "basic"})</div>
                  <div>✓ <b>Dataset Limit:</b> ${ent.max_dataset_mb >= 1024 ? (ent.max_dataset_mb / 1024) + " GB" : (ent.max_dataset_mb || 10) + " MB"}</div>
                  <div>✓ <b>Cross-Module AI:</b> ${ent.cross_module_ai ? "Enabled" : "No"}</div>
                  <div style="text-transform: capitalize;">✓ <b>Modules:</b> ${mods}</div>
                </div>
              </div>
              <button class="btn-select-tier" data-code="${p.code}" ${isCurrent ? "disabled" : ""} style="width: 100%; padding: 10px; border-radius: 8px; border: none; font-size: 12.5px; font-weight: 800; cursor: ${isCurrent ? "default" : "pointer"}; background: ${isCurrent ? "#ECFDF5" : "#14233D"}; color: ${isCurrent ? "#047857" : "#fff"};">
                ${isCurrent ? "✓ Current Active Plan" : `Choose ${p.name} — ₹${Math.round(p.price_inr)}`}
              </button>
            </div>
          `;
        }).join("");

        tierGrid.querySelectorAll(".btn-select-tier").forEach(btn => {
          btn.onclick = () => {
            const code = btn.getAttribute("data-code");
            const planObj = plans.find(x => x.code === code);
            if (planObj) handleStartPayment(planObj);
          };
        });
      }

      const testerBtn = container.querySelector("#btn-activate-tester");
      const testerSwitcher = container.querySelector("#tester-plan-switcher");
      const testerInput = container.querySelector("#tester-code-input");
      const savedTesterCode = localStorage.getItem("vss_tester_ref_code");
      if (savedTesterCode && testerSwitcher) {
        testerSwitcher.style.display = "block";
        if (testerInput && !testerInput.value) testerInput.value = savedTesterCode;
      }

      const activateWithCode = async (codeVal, planVal) => {
        const activeBiz = localStorage.getItem("vss_active_business_id");
        const res = await API.redeemTesterCode({ code: codeVal, plan_code: planVal, business_id: activeBiz || null });
        localStorage.setItem("vss_tester_ref_code", codeVal);
        if (testerSwitcher) testerSwitcher.style.display = "block";
        showAlert(res.message || "Tester plan activated!", "success");
        await loadSubscriptionData();
      };

      if (testerBtn) {
        testerBtn.onclick = async () => {
          const codeVal = (testerInput?.value || "").trim();
          if (!codeVal) {
            showAlert("Please enter a Referral Code.", "warning");
            return;
          }
          try {
            testerBtn.disabled = true;
            testerBtn.textContent = "Applying...";
            await activateWithCode(codeVal, "business_4999");
          } catch (err) {
            showAlert(err.message || "Invalid referral code.", "error");
          } finally {
            testerBtn.disabled = false;
            testerBtn.textContent = "Apply Referral Code";
          }
        };
      }

      container.querySelectorAll(".btn-tester-switch").forEach(btn => {
        btn.onclick = async () => {
          const codeVal = (testerInput?.value || localStorage.getItem("vss_tester_ref_code") || "").trim();
          const planVal = btn.getAttribute("data-plan");
          if (!codeVal) {
            showAlert("Please enter the Referral Code first.", "warning");
            return;
          }
          try {
            btn.disabled = true;
            await activateWithCode(codeVal, planVal);
          } catch (err) {
            showAlert(err.message || "Failed to switch tester plan.", "error");
          } finally {
            btn.disabled = false;
          }
        };
      });

      // Render Payment History
      const history = sub.payment_history || [];
      if (history.length > 0) {
        let historyHtml = `
          <div style="overflow-x: auto;">
            <table style="width: 100%; border-collapse: collapse; text-align: left; font-size: 12px;">
              <thead>
                <tr style="border-bottom: 2px solid #E2E8F0; color: #64748B; font-weight: 700; text-transform: uppercase;">
                  <th style="padding: 10px 12px;">Date & Time (IST)</th>
                  <th style="padding: 10px 12px;">Order ID</th>
                  <th style="padding: 10px 12px;">Payment ID</th>
                  <th style="padding: 10px 12px;">Amount</th>
                  <th style="padding: 10px 12px;">Status</th>
                </tr>
              </thead>
              <tbody>
        `;
        history.forEach(tx => {
          const isSuccess = tx.status === "SUCCESS";
          const badgeBg = isSuccess ? "#DCFCE7" : "#FEE2E2";
          const badgeColor = isSuccess ? "#166534" : "#991B1B";

          historyHtml += `
            <tr style="border-bottom: 1px solid #F1F5F9;">
              <td style="padding: 12px; font-weight: 600; color: #14233D;">${tx.created_at_ist}</td>
              <td style="padding: 12px; font-family: monospace; color: #475569;">${tx.order_id}</td>
              <td style="padding: 12px; font-family: monospace; color: #475569;">${tx.payment_id || '--'}</td>
              <td style="padding: 12px; font-weight: 700; color: #14233D;">₹${tx.amount_inr}</td>
              <td style="padding: 12px;">
                <span style="background: ${badgeBg}; color: ${badgeColor}; font-weight: 800; font-size: 10px; padding: 3px 8px; border-radius: 12px;">
                  ${tx.status}
                </span>
              </td>
            </tr>
          `;
        });
        historyHtml += `</tbody></table></div>`;
        paymentHistoryContainer.innerHTML = historyHtml;
      }

    } catch (err) {
      console.error("Subscription load error:", err);
      showAlert(`Notice: ${err.message || "Failed to load subscription details"}`, "error");
    }
  }

  async function handleStartFreeTrial() {
    const btn = container.querySelector("#btn-start-trial");
    if (btn) {
      btn.disabled = true;
      btn.innerText = "Activating Free Trial...";
    }
    try {
      const activeBiz = API.getActiveBusinessId();
      const res = await API.startFreeTrial(activeBiz);
      showAlert("🎉 Free Trial Activated! All 7 AI Operating Suites are now fully unlocked for your business.", "success");
      await loadSubscriptionData();
    } catch (err) {
      showAlert(err.message || "Could not activate free trial.", "error");
      if (btn) {
        btn.disabled = false;
        btn.innerText = "Start Free Trial";
      }
    }
  }

  async function handleStartPayment(bizPlan) {
    if (!API.getToken()) {
      if (window.openDirectAuthModal) {
        window.openDirectAuthModal("🔒 Please sign in or register before subscribing to a plan.");
      }
      showAlert("Please sign in first to initiate Razorpay payment.", "warning");
      return;
    }
    const modal = container.querySelector("#sub-payment-modal");
    const modalBody = container.querySelector("#payment-modal-body");
    const activeBiz = API.getActiveBusinessId();

    try {
      showAlert("Initiating secure Razorpay order...", "info");
      const targetPlanCode = (bizPlan && bizPlan.code) ? bizPlan.code : "smart_499";
      const orderRes = await API.createSubscriptionOrder(activeBiz, targetPlanCode);
      const order = orderRes.order;

      if (!order) throw new Error("Order creation failed.");

      // Open Real Razorpay Standard Checkout Modal (no sandbox fallback)
      if (!order.razorpay_configured || !window.Razorpay) {
        throw new Error("Razorpay Checkout SDK or API keys are not configured.");
      }

      const options = {
        key: order.key_id,
        amount: order.amount_paise,
        currency: order.currency,
        name: "Vyapar Verse (VSS AI)",
        description: `${order.plan_name || "Vyapar Verse"} Monthly Subscription`,
        order_id: order.order_id,
        handler: async function (response) {
          try {
            showAlert("Verifying payment signature...", "info");
            await API.verifySubscriptionPayment({
              order_id: response.razorpay_order_id,
              payment_id: response.razorpay_payment_id,
              signature: response.razorpay_signature,
              business_id: activeBiz
            });
            showAlert(`Payment successful! Your ${order.plan_name || "Vyapar Verse"} subscription is now active.`, "success");
            await loadSubscriptionData();
          } catch (vErr) {
            showAlert(`Payment verification error: ${vErr.message}`, "error");
          }
        },
        modal: {
          ondismiss: function () {
            showAlert("Payment cancelled by user. No amount was charged.", "warning");
          }
        },
        theme: {
          color: "#E99A3A"
        }
      };
      const rzp = new window.Razorpay(options);
      rzp.on("payment.failed", function (resp) {
        const reason = (resp && resp.error && resp.error.description) ? resp.error.description : "Payment failed";
        showAlert(`Payment failed: ${reason}`, "error");
      });
      rzp.open();
    } catch (err) {
      const msg = err?.message || "Payment error";
      if ((msg.toLowerCase().includes("session expired") || msg.toLowerCase().includes("authentication token missing")) && window.openDirectAuthModal) {
        window.openDirectAuthModal("🔒 Your session expired. Please sign in again to complete payment.");
      }
      showAlert(`Could not initiate payment order: ${msg}`, "error");
    }
  }

  // Refresh button listener
  const refreshBtn = container.querySelector("#btn-sub-refresh");
  if (refreshBtn) {
    refreshBtn.onclick = () => {
      showAlert("Refreshed latest subscription posture.", "info");
      loadSubscriptionData();
    };
  }

  // Initial load
  await loadSubscriptionData();
}
