/**
 * Bharat TaxPlanner - Full-Stack Application Controller (AY 2027-28 / FY 2026-27)
 * Integrates server-side computation, SQLite persistence, multi-plan management,
 * scenario snapshots, CSV/JSON export & import, and real-time multi-assessee studio.
 */

(function () {
  'use strict';

  if (!window.TaxEngine || !window.TaxAPI) {
    console.error('TaxEngine or TaxAPI is not loaded.');
    return;
  }

  const {
    FINANCIAL_YEARS,
    calculateAssesseeTax,
    calculateFamilySummary,
    formatINR,
    formatCurrencyShort
  } = window.TaxEngine;

  const API = window.TaxAPI;

  const INITIAL_FAMILY = [
    {
      id: 'm1',
      name: 'Rajesh (Father - Trader)',
      type: 'individual',
      age: 55,
      selectedRegime: 'auto',
      salary: { gross: 0, hraExempt: 0, ltaExempt: 0, profTax: 0 },
      houseProperty: { selfLoanInterest: 0, letOutRent: 360000, municipalTaxes: 20000, letOutLoanInterest: 0 },
      business: { type: '44ad', grossReceipts: 4000000, declaredPercentage: 8, expenses: 0 },
      capitalGains: { stcg111A: 0, stcgNormal: 0, ltcg112A: 0, ltcgNormal: 0 },
      otherSources: { savingsInterest: 35000, depositInterest: 120000, dividendIncome: 15000, familyPension: 0, otherIncome: 0 },
      deductions: { sec80C: 150000, sec80CCD1B: 0, sec80CCD2: 0, sec80DSelf: 25000, sec80DParents: 0, parentsAreSenior: true, sec80E: 0, sec80G: 0, sec80Other: 0 }
    },
    {
      id: 'm2',
      name: 'Sunita (Mother - Salaried)',
      type: 'individual',
      age: 51,
      selectedRegime: 'auto',
      salary: { gross: 1450000, hraExempt: 120000, ltaExempt: 0, profTax: 2500 },
      houseProperty: { selfLoanInterest: 150000, letOutRent: 0, municipalTaxes: 0, letOutLoanInterest: 0 },
      business: { type: 'none', grossReceipts: 0, declaredPercentage: 0, expenses: 0 },
      capitalGains: { stcg111A: 0, stcgNormal: 0, ltcg112A: 0, ltcgNormal: 0 },
      otherSources: { savingsInterest: 20000, depositInterest: 40000, dividendIncome: 10000, familyPension: 0, otherIncome: 0 },
      deductions: { sec80C: 150000, sec80CCD1B: 50000, sec80CCD2: 50000, sec80DSelf: 25000, sec80DParents: 30000, parentsAreSenior: true, sec80E: 0, sec80G: 10000, sec80Other: 0 }
    },
    {
      id: 'm3',
      name: 'Aman (Son - IT Consultant)',
      type: 'individual',
      age: 26,
      selectedRegime: 'auto',
      salary: { gross: 0, hraExempt: 0, ltaExempt: 0, profTax: 0 },
      houseProperty: { selfLoanInterest: 0, letOutRent: 0, municipalTaxes: 0, letOutLoanInterest: 0 },
      business: { type: '44ada', grossReceipts: 2200000, declaredPercentage: 50, expenses: 0 },
      capitalGains: { stcg111A: 40000, stcgNormal: 0, ltcg112A: 60000, ltcgNormal: 0 },
      otherSources: { savingsInterest: 18000, depositInterest: 30000, dividendIncome: 8000, familyPension: 0, otherIncome: 0 },
      deductions: { sec80C: 150000, sec80CCD1B: 0, sec80CCD2: 0, sec80DSelf: 15000, sec80DParents: 0, parentsAreSenior: false, sec80E: 0, sec80G: 0, sec80Other: 0 }
    },
    {
      id: 'm4',
      name: 'Sharma HUF / Elder',
      type: 'huf',
      age: 45,
      selectedRegime: 'auto',
      salary: { gross: 0, hraExempt: 0, ltaExempt: 0, profTax: 0 },
      houseProperty: { selfLoanInterest: 0, letOutRent: 180000, municipalTaxes: 12000, letOutLoanInterest: 0 },
      business: { type: 'none', grossReceipts: 0, declaredPercentage: 0, expenses: 0 },
      capitalGains: { stcg111A: 0, stcgNormal: 50000, ltcg112A: 0, ltcgNormal: 150000 },
      otherSources: { savingsInterest: 45000, depositInterest: 320000, dividendIncome: 25000, familyPension: 0, otherIncome: 0 },
      deductions: { sec80C: 150000, sec80CCD1B: 0, sec80CCD2: 0, sec80DSelf: 0, sec80DParents: 0, parentsAreSenior: true, sec80E: 0, sec80G: 15000, sec80Other: 0 }
    }
  ];

  const BLANK_FAMILY = [1, 2, 3, 4].map((num, idx) => ({
    id: `m${num}`,
    name: `Family Member ${num}`,
    type: 'individual',
    age: [40, 38, 26, 22][idx],
    selectedRegime: 'auto',
    salary: { gross: 0, hraExempt: 0, ltaExempt: 0, profTax: 0 },
    houseProperty: { selfLoanInterest: 0, letOutRent: 0, municipalTaxes: 0, letOutLoanInterest: 0 },
    business: { type: 'none', grossReceipts: 0, declaredPercentage: 8, expenses: 0 },
    capitalGains: { stcg111A: 0, stcgNormal: 0, ltcg112A: 0, ltcgNormal: 0 },
    otherSources: { savingsInterest: 0, depositInterest: 0, dividendIncome: 0, familyPension: 0, otherIncome: 0 },
    deductions: { sec80C: 0, sec80CCD1B: 0, sec80CCD2: 0, sec80DSelf: 0, sec80DParents: 0, parentsAreSenior: false, sec80E: 0, sec80G: 0, sec80Other: 0 }
  }));

  const state = {
    fy: '2026-27',
    ay: '2027-28',
    activeHeadTab: 'all',
    assessees: JSON.parse(JSON.stringify(INITIAL_FAMILY)),
    theme: 'dark',
    user: null,
    plans: [],
    activePlanId: null,
    activePlanMeta: null,
    serverSummary: null,
    authMode: 'login'
  };

  let taxChartInstance = null;
  let incomeChartInstance = null;
  let syncTimer = null;

  // DOM References
  let selectFy, selectAy, assesseesGrid, memberQuickPills, fullComparisonTable;
  let elFamilyTotalOptimal, elFamilySavingsHighlight, elFamilyTotalNew, elFamilyNewDiff;
  let elFamilyTotalOld, elFamilyOldDiff, elFamilyTotalGross, elFamilyTotalDeductions, elFamilyCountIndicator;
  let modalOverlay, modalTitle, modalBody;
  let syncStatusPill, planSwitcherGroup, guestCtaGroup, selectPlan, authControls;
  let authModal, planModal, snapshotsModal;

  async function init() {
    selectFy = document.getElementById('select-fy');
    selectAy = document.getElementById('select-ay');
    assesseesGrid = document.getElementById('assessees-grid');
    memberQuickPills = document.getElementById('member-quick-pills');
    fullComparisonTable = document.getElementById('full-comparison-table');

    elFamilyTotalOptimal = document.getElementById('family-total-optimal');
    elFamilySavingsHighlight = document.getElementById('family-savings-highlight');
    elFamilyTotalNew = document.getElementById('family-total-new');
    elFamilyNewDiff = document.getElementById('family-new-diff');
    elFamilyTotalOld = document.getElementById('family-total-old');
    elFamilyOldDiff = document.getElementById('family-old-diff');
    elFamilyTotalGross = document.getElementById('family-total-gross');
    elFamilyTotalDeductions = document.getElementById('family-total-deductions');
    elFamilyCountIndicator = document.getElementById('family-count-indicator');

    modalOverlay = document.getElementById('breakdown-modal');
    modalTitle = document.getElementById('modal-title');
    modalBody = document.getElementById('modal-body-content');

    syncStatusPill = document.getElementById('sync-status-pill');
    planSwitcherGroup = document.getElementById('plan-switcher-group');
    guestCtaGroup = document.getElementById('guest-cta-group');
    selectPlan = document.getElementById('select-plan');
    authControls = document.getElementById('auth-controls');

    authModal = document.getElementById('auth-modal');
    planModal = document.getElementById('plan-modal');
    snapshotsModal = document.getElementById('snapshots-modal');

    attachGlobalEventListeners();
    renderWorkspaceHeader();
    renderAll();

    await bootstrapSession();
  }

  async function bootstrapSession() {
    try {
      const meRes = await API.me();
      if (meRes && meRes.user) {
        state.user = meRes.user;
        await loadUserPlans();
      } else {
        await syncWithServer({ renderAfter: true });
      }
    } catch (err) {
      console.warn('Bootstrap fallback to local calculation:', err);
    }
    renderWorkspaceHeader();
  }

  async function loadUserPlans(preferredPlanId = null) {
    const res = await API.listPlans();
    state.plans = res.plans || [];
    if (state.plans.length === 0) {
      const created = await API.createPlan({
        title: 'My Family Tax Plan',
        clientCode: 'FAM-01',
        fy: state.fy,
        template: 'sample'
      });
      state.plans = [created.plan];
    }

    const storedId = localStorage.getItem('btp_active_plan_id');
    const targetId =
      preferredPlanId ||
      (state.plans.some(p => p.id === storedId) ? storedId : state.plans[0].id);

    await selectAndLoadPlan(targetId);
  }

  async function selectAndLoadPlan(planId) {
    const res = await API.getPlan(planId);
    const plan = res.plan;
    state.activePlanId = plan.id;
    state.activePlanMeta = plan;
    state.fy = plan.fy;
    state.ay = plan.ay;
    state.assessees = plan.assessees;
    state.serverSummary = plan.summary;

    localStorage.setItem('btp_active_plan_id', plan.id);
    if (selectFy) selectFy.value = state.fy;
    if (selectAy) selectAy.value = state.ay;

    setSyncStatus('saved', 'Saved to DB ✓');
    renderWorkspaceHeader();
    renderAll(plan.summary);
  }

  function setSyncStatus(status, label) {
    if (!syncStatusPill) return;
    syncStatusPill.dataset.status = status;
    syncStatusPill.textContent = label;
  }

  function renderWorkspaceHeader() {
    if (!authControls) return;
    if (state.user) {
      if (planSwitcherGroup) planSwitcherGroup.style.display = 'flex';
      if (guestCtaGroup) guestCtaGroup.style.display = 'none';
      if (selectPlan) {
        selectPlan.innerHTML = state.plans
          .map(p => {
            const code = p.clientCode ? ` [${escapeHtml(p.clientCode)}]` : '';
            return `<option value="${escapeHtml(p.id)}" ${p.id === state.activePlanId ? 'selected' : ''}>${escapeHtml(p.title)}${code} • ${p.fy}</option>`;
          })
          .join('');
      }
      authControls.innerHTML = `
        <span class="user-badge">
          <span>👤 ${escapeHtml(state.user.fullName)}</span>
          <span class="user-role-tag">${escapeHtml(state.user.role)}</span>
        </span>
        <button type="button" class="btn btn-secondary btn-sm" id="btn-logout">Sign Out</button>
      `;
      const btnLogout = document.getElementById('btn-logout');
      if (btnLogout) btnLogout.addEventListener('click', handleLogout);
    } else {
      if (planSwitcherGroup) planSwitcherGroup.style.display = 'none';
      if (guestCtaGroup) guestCtaGroup.style.display = 'flex';
      setSyncStatus('guest', '● Guest Sandbox');
      authControls.innerHTML = `
        <button type="button" class="btn btn-secondary btn-sm" id="btn-quick-demo">⚡ Demo CA Account</button>
        <button type="button" class="btn btn-primary btn-sm" id="btn-open-auth">Sign In / Save</button>
      `;
      const btnOpenAuth = document.getElementById('btn-open-auth');
      const btnQuickDemo = document.getElementById('btn-quick-demo');
      if (btnOpenAuth) btnOpenAuth.addEventListener('click', () => openAuthModal('login'));
      if (btnQuickDemo) btnQuickDemo.addEventListener('click', handleDemoLogin);
    }
  }

  function scheduleServerSync() {
    if (syncTimer) clearTimeout(syncTimer);
    if (state.user && state.activePlanId) {
      setSyncStatus('saving', 'Saving...');
    }
    syncTimer = setTimeout(() => {
      syncWithServer({ renderAfter: false });
    }, 320);
  }

  async function syncWithServer({ renderAfter = false } = {}) {
    try {
      if (state.user && state.activePlanId) {
        const res = await API.updatePlan(state.activePlanId, {
          fy: state.fy,
          assessees: state.assessees
        });
        state.serverSummary = res.plan.summary;
        state.activePlanMeta = res.plan;
        setSyncStatus('saved', 'Saved to DB ✓');
        if (renderAfter) renderAll(res.plan.summary);
        else refreshCalculationsFromSummary(res.plan.summary);
      } else {
        const res = await API.calculateTax(state.fy, state.assessees);
        state.serverSummary = res.summary;
        if (renderAfter) renderAll(res.summary);
        else refreshCalculationsFromSummary(res.summary);
      }
    } catch (err) {
      console.error('Server sync failed:', err);
      if (state.user) setSyncStatus('error', 'Sync Error');
    }
  }

  function attachGlobalEventListeners() {
    if (selectFy) selectFy.addEventListener('change', (e) => syncFyAy(e.target.value, 'fy'));
    if (selectAy) selectAy.addEventListener('change', (e) => syncFyAy(e.target.value, 'ay'));

    const headTabsBar = document.getElementById('head-tabs-bar');
    if (headTabsBar) {
      headTabsBar.addEventListener('click', (e) => {
        const btn = e.target.closest('.head-tab-btn');
        if (!btn) return;
        const targetTab = btn.dataset.tab;
        if (!targetTab) return;
        headTabsBar.querySelectorAll('.head-tab-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        state.activeHeadTab = targetTab;
        applyHeadTabFilter(targetTab);
      });
    }

    document.getElementById('btn-optimize-all')?.addEventListener('click', async () => {
      state.assessees.forEach(a => (a.selectedRegime = 'auto'));
      renderAll();
      if (state.user && state.activePlanId) {
        const res = await API.optimizePlan(state.activePlanId);
        state.serverSummary = res.plan.summary;
        setSyncStatus('saved', 'Saved to DB ✓');
        showToast('Optimal regimes applied and saved!', 'success');
      } else {
        scheduleServerSync();
        showToast('Optimal regimes selected for all members.', 'success');
      }
    });

    document.getElementById('btn-scroll-comparison')?.addEventListener('click', () => {
      document.getElementById('comparison-matrix-section')?.scrollIntoView({ behavior: 'smooth' });
    });

    document.getElementById('btn-export-csv')?.addEventListener('click', handleExportCsv);
    document.getElementById('btn-print')?.addEventListener('click', () => window.print());

    document.getElementById('btn-clear-all')?.addEventListener('click', () => {
      if (confirm('Clear all sample data? This will reset all 4 member calculators to zero so you can enter fresh family details.')) {
        state.assessees = JSON.parse(JSON.stringify(BLANK_FAMILY));
        renderAll();
        scheduleServerSync();
      }
    });

    document.getElementById('btn-reset-demo')?.addEventListener('click', () => {
      if (confirm('Reset family profile back to default 4-member setup for AY 2027-28?')) {
        state.assessees = JSON.parse(JSON.stringify(INITIAL_FAMILY));
        renderAll();
        scheduleServerSync();
      }
    });

    const btnThemeToggle = document.getElementById('btn-theme-toggle');
    btnThemeToggle?.addEventListener('click', () => {
      state.theme = state.theme === 'dark' ? 'light' : 'dark';
      document.documentElement.setAttribute('data-theme', state.theme);
      btnThemeToggle.textContent = state.theme === 'dark' ? '🌓' : '☀️';
      updateCharts();
    });

    document.getElementById('btn-add-member-top')?.addEventListener('click', addNewMember);

    // Plan toolbar handlers
    selectPlan?.addEventListener('change', (e) => selectAndLoadPlan(e.target.value));
    document.getElementById('btn-new-plan')?.addEventListener('click', () => openPlanModal('create'));
    document.getElementById('btn-edit-plan')?.addEventListener('click', () => openPlanModal('edit'));
    document.getElementById('btn-snapshots')?.addEventListener('click', openSnapshotsModal);
    document.getElementById('btn-export-json')?.addEventListener('click', handleExportJson);
    document.getElementById('btn-import-json')?.addEventListener('click', () => {
      document.getElementById('input-import-file')?.click();
    });
    document.getElementById('input-import-file')?.addEventListener('change', handleImportJsonFile);

    // Modal closers
    document.getElementById('btn-close-modal')?.addEventListener('click', () => closeOverlay(modalOverlay));
    document.getElementById('btn-close-auth-modal')?.addEventListener('click', () => closeOverlay(authModal));
    document.getElementById('btn-close-plan-modal')?.addEventListener('click', () => closeOverlay(planModal));
    document.getElementById('btn-close-snapshots-modal')?.addEventListener('click', () => closeOverlay(snapshotsModal));

    [modalOverlay, authModal, planModal, snapshotsModal].forEach(overlay => {
      overlay?.addEventListener('click', (e) => {
        if (e.target === overlay) closeOverlay(overlay);
      });
    });

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') {
        [modalOverlay, authModal, planModal, snapshotsModal].forEach(o => closeOverlay(o));
      }
    });

    // Auth Modal Controls
    document.getElementById('tab-login')?.addEventListener('click', () => setAuthMode('login'));
    document.getElementById('tab-register')?.addEventListener('click', () => setAuthMode('register'));
    document.getElementById('auth-form')?.addEventListener('submit', handleAuthSubmit);
    document.getElementById('btn-demo-fill-login')?.addEventListener('click', handleDemoLogin);

    // Plan Modal Controls
    document.getElementById('plan-form')?.addEventListener('submit', handlePlanSubmit);
    document.getElementById('btn-delete-plan')?.addEventListener('click', handleDeletePlan);

    // Snapshot Form
    document.getElementById('snapshot-form')?.addEventListener('submit', handleCreateSnapshot);

    // Assessees Grid Event Delegation
    if (assesseesGrid) {
      assesseesGrid.addEventListener('click', (e) => {
        const accHeader = e.target.closest('.accordion-header');
        if (accHeader) {
          accHeader.closest('.accordion-section')?.classList.toggle('collapsed');
          return;
        }

        const regimeBtn = e.target.closest('.regime-chip');
        if (regimeBtn) {
          const target = state.assessees.find(a => a.id === regimeBtn.dataset.id);
          if (target) {
            target.selectedRegime = regimeBtn.dataset.regime;
            renderAll();
            scheduleServerSync();
          }
          return;
        }

        const busBtn = e.target.closest('.presumptive-type-btn');
        if (busBtn) {
          const target = state.assessees.find(a => a.id === busBtn.dataset.id);
          if (target) {
            if (!target.business) target.business = {};
            const busType = busBtn.dataset.bustype;
            target.business.type = busType;
            if (busType === '44ad') target.business.declaredPercentage = 8;
            else if (busType === '44ada') target.business.declaredPercentage = 50;
            renderAll();
            scheduleServerSync();
          }
          return;
        }

        const pctBtn = e.target.closest('.pct-chip');
        if (pctBtn) {
          const target = state.assessees.find(a => a.id === pctBtn.dataset.id);
          if (target && target.business) {
            target.business.declaredPercentage = Number(pctBtn.dataset.pct);
            renderAll();
            scheduleServerSync();
          }
          return;
        }

        const dupBtn = e.target.closest('.btn-action-duplicate');
        if (dupBtn) {
          duplicateMember(dupBtn.dataset.id);
          return;
        }

        const delBtn = e.target.closest('.btn-action-remove');
        if (delBtn) {
          removeMember(delBtn.dataset.id);
          return;
        }

        const breakdownBtn = e.target.closest('.btn-open-breakdown');
        if (breakdownBtn) {
          openBreakdownModal(breakdownBtn.dataset.id);
          return;
        }

        if (e.target.closest('.add-assessee-card')) {
          addNewMember();
        }
      });

      assesseesGrid.addEventListener('input', (e) => {
        if (e.target.classList.contains('member-name-input')) {
          const id = e.target.dataset.id;
          const target = state.assessees.find(a => a.id === id);
          if (target) {
            target.name = e.target.value;
            const pillSpan = document.querySelector(`.member-pill[data-id="${id}"] span:first-child`);
            if (pillSpan) pillSpan.textContent = e.target.value;
            scheduleServerSync();
          }
          return;
        }

        if (e.target.dataset.path) {
          const id = e.target.dataset.id;
          const path = e.target.dataset.path.split('.');
          const val = Number(e.target.value) || 0;
          const target = state.assessees.find(a => a.id === id);
          if (target) {
            let curr = target;
            for (let i = 0; i < path.length - 1; i++) {
              if (!curr[path[i]]) curr[path[i]] = {};
              curr = curr[path[i]];
            }
            curr[path[path.length - 1]] = val;
            recalcFast();
            scheduleServerSync();
          }
        }
      });

      assesseesGrid.addEventListener('change', (e) => {
        if (e.target.dataset.field === 'type') {
          const target = state.assessees.find(a => a.id === e.target.dataset.id);
          if (target) {
            target.type = e.target.value;
            renderAll();
            scheduleServerSync();
          }
          return;
        }

        if (e.target.dataset.field === 'age') {
          const target = state.assessees.find(a => a.id === e.target.dataset.id);
          if (target) {
            target.age = Number(e.target.value) || 30;
            renderAll();
            scheduleServerSync();
          }
        }
      });
    }
  }

  // Auth & Workspace Handlers
  function openAuthModal(mode = 'login') {
    setAuthMode(mode);
    const errEl = document.getElementById('auth-error');
    if (errEl) errEl.style.display = 'none';
    authModal?.classList.add('open');
  }

  function setAuthMode(mode) {
    state.authMode = mode;
    const isRegister = mode === 'register';
    document.getElementById('tab-login')?.classList.toggle('active', !isRegister);
    document.getElementById('tab-register')?.classList.toggle('active', isRegister);
    const regFields = document.getElementById('register-fields');
    if (regFields) regFields.style.display = isRegister ? 'block' : 'none';
    const titleEl = document.getElementById('auth-modal-title');
    if (titleEl) titleEl.textContent = isRegister ? 'Create Bharat TaxPlanner Account' : 'Sign In to Bharat TaxPlanner';
    const submitBtn = document.getElementById('btn-auth-submit');
    if (submitBtn) submitBtn.textContent = isRegister ? 'Create Account & Save Workspace' : 'Sign In';
  }

  async function handleAuthSubmit(e) {
    e.preventDefault();
    const email = document.getElementById('auth-email').value.trim();
    const password = document.getElementById('auth-password').value;
    const fullName = document.getElementById('auth-fullname').value.trim();
    const role = document.getElementById('auth-role').value;
    const errEl = document.getElementById('auth-error');
    if (errEl) errEl.style.display = 'none';

    try {
      let res;
      if (state.authMode === 'register') {
        res = await API.register({
          email,
          fullName: fullName || 'TaxPlanner User',
          password,
          role,
          guestAssessees: state.assessees,
          guestFy: state.fy
        });
        showToast('Account created and workspace saved!', 'success');
      } else {
        res = await API.login(email, password);
        showToast(`Welcome back, ${res.user.fullName}!`, 'success');
      }
      state.user = res.user;
      closeOverlay(authModal);
      await loadUserPlans();
    } catch (err) {
      if (errEl) {
        errEl.textContent = err.message || 'Authentication failed.';
        errEl.style.display = 'block';
      }
    }
  }

  async function handleDemoLogin() {
    try {
      const res = await API.login('demo@bharattaxplanner.in', 'Demo@1234');
      state.user = res.user;
      closeOverlay(authModal);
      await loadUserPlans();
      showToast('Signed in to Demo CA Account with pre-loaded client plans!', 'success');
    } catch (err) {
      showToast(err.message || 'Demo login failed', 'error');
    }
  }

  async function handleLogout() {
    await API.logout().catch(() => null);
    state.user = null;
    state.plans = [];
    state.activePlanId = null;
    state.activePlanMeta = null;
    localStorage.removeItem('btp_active_plan_id');
    renderWorkspaceHeader();
    showToast('Signed out. Switched to Guest Sandbox.', 'success');
  }

  function openPlanModal(mode) {
    const errEl = document.getElementById('plan-error');
    if (errEl) errEl.style.display = 'none';
    const isEdit = mode === 'edit' && state.activePlanMeta;

    document.getElementById('plan-edit-id').value = isEdit ? state.activePlanMeta.id : '';
    document.getElementById('plan-modal-title').textContent = isEdit ? 'Edit Family Tax Plan' : 'Create New Family Tax Plan';
    document.getElementById('plan-title').value = isEdit ? state.activePlanMeta.title : '';
    document.getElementById('plan-client-code').value = isEdit ? (state.activePlanMeta.clientCode || '') : '';
    document.getElementById('plan-fy').value = isEdit ? state.activePlanMeta.fy : state.fy;
    document.getElementById('plan-notes').value = isEdit ? (state.activePlanMeta.notes || '') : '';

    document.getElementById('plan-template-field').style.display = isEdit ? 'none' : 'flex';
    document.getElementById('btn-delete-plan').style.display = isEdit && state.plans.length > 1 ? 'inline-flex' : 'none';
    document.getElementById('btn-plan-submit').textContent = isEdit ? 'Save Changes' : 'Create Plan';

    planModal?.classList.add('open');
  }

  async function handlePlanSubmit(e) {
    e.preventDefault();
    const editId = document.getElementById('plan-edit-id').value;
    const title = document.getElementById('plan-title').value.trim();
    const clientCode = document.getElementById('plan-client-code').value.trim();
    const fy = document.getElementById('plan-fy').value;
    const notes = document.getElementById('plan-notes').value.trim();
    const template = document.getElementById('plan-template').value;
    const errEl = document.getElementById('plan-error');
    if (errEl) errEl.style.display = 'none';

    try {
      if (editId) {
        await API.updatePlan(editId, { title, clientCode, fy, notes });
        closeOverlay(planModal);
        await loadUserPlans(editId);
        showToast('Plan details updated!', 'success');
      } else {
        const payload = {
          title,
          clientCode,
          fy,
          notes,
          template,
          assessees: template === 'custom' ? state.assessees : undefined
        };
        const res = await API.createPlan(payload);
        closeOverlay(planModal);
        await loadUserPlans(res.plan.id);
        showToast(`Created plan "${res.plan.title}"!`, 'success');
      }
    } catch (err) {
      if (errEl) {
        errEl.textContent = err.message || 'Could not save plan.';
        errEl.style.display = 'block';
      }
    }
  }

  async function handleDeletePlan() {
    if (!state.activePlanId || state.plans.length <= 1) return;
    if (!confirm(`Delete "${state.activePlanMeta?.title}" permanently?`)) return;
    await API.deletePlan(state.activePlanId);
    closeOverlay(planModal);
    await loadUserPlans();
    showToast('Plan deleted.', 'success');
  }

  async function openSnapshotsModal() {
    if (!state.user || !state.activePlanId) return;
    snapshotsModal?.classList.add('open');
    await refreshSnapshotsList();
  }

  async function refreshSnapshotsList() {
    const container = document.getElementById('snapshots-list');
    if (!container || !state.activePlanId) return;
    const res = await API.listSnapshots(state.activePlanId);
    const items = res.snapshots || [];
    if (items.length === 0) {
      container.innerHTML = '<p style="color:var(--text-secondary); font-size:0.85rem;">No snapshots saved yet. Save one above to bookmark this scenario.</p>';
      return;
    }
    container.innerHTML = items.map(s => `
      <div class="snapshot-item">
        <div class="snapshot-meta">
          <strong>${escapeHtml(s.label)}</strong>
          <span>FY ${escapeHtml(s.fy)} (AY ${escapeHtml(s.ay)}) • ${s.memberCount} Members • Optimal Tax: ${formatINR(s.optimalTax)} • ${new Date(s.createdAt).toLocaleString()}</span>
        </div>
        <button type="button" class="btn btn-secondary btn-sm btn-restore-snap" data-snapid="${escapeHtml(s.id)}">↩️ Restore</button>
      </div>
    `).join('');

    container.querySelectorAll('.btn-restore-snap').forEach(btn => {
      btn.addEventListener('click', async () => {
        const resRestore = await API.restoreSnapshot(state.activePlanId, btn.dataset.snapid);
        state.assessees = resRestore.plan.assessees;
        state.fy = resRestore.plan.fy;
        state.ay = resRestore.plan.ay;
        if (selectFy) selectFy.value = state.fy;
        if (selectAy) selectAy.value = state.ay;
        closeOverlay(snapshotsModal);
        renderAll(resRestore.plan.summary);
        showToast('Restored scenario snapshot!', 'success');
      });
    });
  }

  async function handleCreateSnapshot(e) {
    e.preventDefault();
    const input = document.getElementById('snapshot-label');
    const label = input.value.trim();
    if (!label || !state.activePlanId) return;
    await API.createSnapshot(state.activePlanId, label);
    input.value = '';
    await refreshSnapshotsList();
    showToast('Scenario snapshot saved!', 'success');
  }

  async function handleExportCsv() {
    try {
      if (state.user && state.activePlanId) {
        window.location.href = `/api/plans/${encodeURIComponent(state.activePlanId)}/export/csv`;
        return;
      }
      const res = await API.exportStatelessCsv('Guest Family Plan', state.fy, state.assessees);
      const blob = await res.blob();
      triggerBlobDownload(blob, `bharat-taxplanner-AY-${state.ay}.csv`);
    } catch (err) {
      showToast(err.message || 'CSV export failed', 'error');
    }
  }

  function handleExportJson() {
    if (state.user && state.activePlanId) {
      window.location.href = `/api/plans/${encodeURIComponent(state.activePlanId)}/export/json`;
    }
  }

  async function handleImportJsonFile(e) {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const parsed = JSON.parse(text);
      const res = await API.importPlan({
        title: parsed.title || file.name.replace(/\.json$/i, ''),
        clientCode: parsed.clientCode || '',
        fy: parsed.fy || state.fy,
        notes: parsed.notes || 'Imported from JSON backup',
        assessees: parsed.assessees
      });
      await loadUserPlans(res.plan.id);
      showToast(`Imported plan "${res.plan.title}"!`, 'success');
    } catch (err) {
      showToast(`Import failed: ${err.message}`, 'error');
    } finally {
      e.target.value = '';
    }
  }

  function triggerBlobDownload(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }

  function syncFyAy(value, source) {
    if (source === 'fy') {
      state.fy = value;
      if (FINANCIAL_YEARS[value]) {
        state.ay = FINANCIAL_YEARS[value].ay;
        if (selectAy) selectAy.value = state.ay;
      }
    } else {
      state.ay = value;
      for (const [fyKey, config] of Object.entries(FINANCIAL_YEARS)) {
        if (config.ay === value) {
          state.fy = fyKey;
          if (selectFy) selectFy.value = fyKey;
          break;
        }
      }
    }
    const ayLabel = document.getElementById('matrix-ay-label');
    if (ayLabel) ayLabel.textContent = state.ay;
    renderAll();
    scheduleServerSync();
  }

  function applyHeadTabFilter(tabName) {
    document.querySelectorAll('.accordion-section').forEach(sec => {
      const secType = sec.dataset.sectype;
      if (tabName === 'all') {
        sec.classList.remove('tab-filtered-out', 'collapsed');
      } else if (secType === tabName) {
        sec.classList.remove('tab-filtered-out', 'collapsed');
      } else {
        sec.classList.add('tab-filtered-out');
      }
    });
  }

  window.switchTab = function (btn, tabName) {
    const headTabsBar = document.getElementById('head-tabs-bar');
    headTabsBar?.querySelectorAll('.head-tab-btn').forEach(b => b.classList.remove('active'));
    btn?.classList.add('active');
    state.activeHeadTab = tabName;
    applyHeadTabFilter(tabName);
  };

  window.toggleSection = function (headerEl) {
    headerEl.closest('.accordion-section')?.classList.toggle('collapsed');
  };

  function addNewMember() {
    const newIndex = state.assessees.length + 1;
    const newMember = {
      id: 'm_' + Date.now(),
      name: `Member ${newIndex}`,
      type: 'individual',
      age: 30,
      selectedRegime: 'auto',
      salary: { gross: 0, hraExempt: 0, ltaExempt: 0, profTax: 0 },
      houseProperty: { selfLoanInterest: 0, letOutRent: 0, municipalTaxes: 0, letOutLoanInterest: 0 },
      business: { type: 'none', grossReceipts: 0, declaredPercentage: 8, expenses: 0 },
      capitalGains: { stcg111A: 0, stcgNormal: 0, ltcg112A: 0, ltcgNormal: 0 },
      otherSources: { savingsInterest: 0, depositInterest: 0, dividendIncome: 0, familyPension: 0, otherIncome: 0 },
      deductions: { sec80C: 0, sec80CCD1B: 0, sec80CCD2: 0, sec80DSelf: 0, sec80DParents: 0, parentsAreSenior: false, sec80E: 0, sec80G: 0, sec80Other: 0 }
    };
    state.assessees.push(newMember);
    renderAll();
    scheduleServerSync();
    setTimeout(() => {
      document.getElementById(`card-${newMember.id}`)?.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'center' });
    }, 100);
  }

  function duplicateMember(memberId) {
    const source = state.assessees.find(a => a.id === memberId);
    if (!source) return;
    const clone = JSON.parse(JSON.stringify(source));
    clone.id = 'm_' + Date.now();
    clone.name = `${source.name} (Copy)`;
    state.assessees.push(clone);
    renderAll();
    scheduleServerSync();
  }

  function removeMember(memberId) {
    if (state.assessees.length <= 1) {
      showToast('At least one assessee must be maintained.', 'error');
      return;
    }
    state.assessees = state.assessees.filter(a => a.id !== memberId);
    renderAll();
    scheduleServerSync();
  }

  function renderAll(providedSummary = null) {
    const summary = providedSummary || calculateFamilySummary(state.assessees, state.fy);
    const ayLabel = document.getElementById('matrix-ay-label');
    if (ayLabel) ayLabel.textContent = state.ay;
    updateDashboard(summary);
    renderAssesseeCards(summary.memberResults);
    renderQuickPills(summary.memberResults);
    renderFullComparisonTable(summary);
    updateCharts(summary);
    applyHeadTabFilter(state.activeHeadTab);
  }

  function refreshCalculationsFromSummary(summary) {
    updateDashboard(summary);
    updateCardMetrics(summary);
    renderFullComparisonTable(summary);
    updateCharts(summary);
  }

  function updateDashboard(summary) {
    if (!elFamilyTotalOptimal) return;
    elFamilyTotalOptimal.textContent = formatINR(summary.totalFamilyTaxOptimal);
    elFamilySavingsHighlight.textContent = summary.potentialSavings > 0
      ? `🎉 Family saves ${formatINR(summary.potentialSavings)} with optimal regime selection!`
      : 'Optimal regime mix is already applied.';

    elFamilyTotalNew.textContent = formatINR(summary.totalFamilyTaxAllNew);
    const diffNew = summary.totalFamilyTaxAllNew - summary.totalFamilyTaxOptimal;
    elFamilyNewDiff.textContent = diffNew > 0 ? `+${formatINR(diffNew)} vs optimal` : 'Identical to optimal';

    elFamilyTotalOld.textContent = formatINR(summary.totalFamilyTaxAllOld);
    const diffOld = summary.totalFamilyTaxAllOld - summary.totalFamilyTaxOptimal;
    elFamilyOldDiff.textContent = diffOld > 0 ? `+${formatINR(diffOld)} vs optimal` : 'Identical to optimal';

    elFamilyTotalGross.textContent = formatINR(summary.totalFamilyGrossIncome);
    elFamilyTotalDeductions.textContent = `Old Regime Deductions: ${formatINR(summary.totalFamilyDeductions)}`;
    elFamilyCountIndicator.textContent = `${summary.memberCount} Assessees (${summary.memberCount >= 4 ? 'Min 4 Active' : 'Adding recommended'})`;
  }

  function renderQuickPills(memberResults) {
    if (!memberQuickPills) return;
    memberQuickPills.innerHTML = memberResults.map((res, idx) => `
      <button class="member-pill" data-id="${res.assesseeId}">
        <span>#${idx + 1} ${escapeHtml(res.name)}</span>
        <span class="pill-tax">${formatINR(res.finalPayableTax)}</span>
      </button>
    `).join('');

    memberQuickPills.querySelectorAll('.member-pill').forEach(btn => {
      btn.addEventListener('click', () => {
        document.getElementById(`card-${btn.dataset.id}`)?.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'center' });
      });
    });
  }

  function renderAssesseeCards(memberResults) {
    if (!assesseesGrid) return;
    const cardsHtml = state.assessees.map((assessee, index) => {
      const result = memberResults.find(r => r.assesseeId === assessee.id);
      return createAssesseeCardHTML(assessee, result, index);
    }).join('');

    const addSlotCardHtml = `
      <div class="add-assessee-card" id="slot-add-member">
        <div class="add-icon-circle">+</div>
        <h3>Add Family Member</h3>
        <p>Simultaneously plan tax for another family member or HUF</p>
        <button class="btn btn-secondary btn-sm" type="button">+ Add Assessee</button>
      </div>
    `;

    assesseesGrid.innerHTML = cardsHtml + addSlotCardHtml;
  }

  function createAssesseeCardHTML(a, res) {
    const isAuto = a.selectedRegime === 'auto';
    const isNew = a.selectedRegime === 'new';
    const isOld = a.selectedRegime === 'old';
    const newTax = res.newRegime.totalTax;
    const oldTax = res.oldRegime.totalTax;

    let winnerText = '⚖️ EQUAL TAX IN BOTH REGIMES';
    let winnerClass = 'badge-equal';
    if (res.isNewBetter) {
      winnerText = `🔥 NEW REGIME SAVES ${formatINR(res.taxSavings)}`;
      winnerClass = 'badge-new';
    } else if (res.isOldBetter) {
      winnerText = `🔥 OLD REGIME SAVES ${formatINR(res.taxSavings)}`;
      winnerClass = 'badge-old';
    }

    const busType = a.business?.type || 'none';
    const isPresumptive = busType === '44ad' || busType === '44ada' || busType === '44ae';
    const declaredPct = a.business?.declaredPercentage !== undefined ? a.business.declaredPercentage : (busType === '44ada' ? 50 : 8);
    const fyConfig = FINANCIAL_YEARS[state.fy] || FINANCIAL_YEARS['2026-27'];

    return `
      <article class="assessee-card" id="card-${a.id}" data-id="${a.id}">
        <div class="card-header">
          <div class="card-title-row">
            <input type="text" class="member-name-input" value="${escapeHtml(a.name)}" data-id="${a.id}" title="Click to rename assessee" />
            <div class="card-actions">
              <button class="btn-card-action btn-action-duplicate" data-id="${a.id}" title="Duplicate Member">📋</button>
              <button class="btn-card-action btn-action-remove" data-id="${a.id}" title="Remove Member">🗑️</button>
            </div>
          </div>

          <div class="assessee-profile-grid">
            <div class="profile-input-group">
              <label>Assessee Type</label>
              <select class="profile-select" data-id="${a.id}" data-field="type">
                <option value="individual" ${a.type === 'individual' ? 'selected' : ''}>Individual</option>
                <option value="huf" ${a.type === 'huf' ? 'selected' : ''}>HUF (Hindu Undivided Family)</option>
              </select>
            </div>
            <div class="profile-input-group">
              <label>Age: ${a.type === 'huf' ? 'HUF' : (a.age >= 80 ? 'Super Senior' : (a.age >= 60 ? 'Senior' : 'Regular'))}</label>
              <input type="number" min="18" max="120" class="profile-input" value="${a.age}" ${a.type === 'huf' ? 'disabled' : ''} data-id="${a.id}" data-field="age" />
            </div>
          </div>

          <div class="card-regime-selector">
            <span style="font-size:0.72rem; font-weight:700; color:var(--text-secondary);">Regime:</span>
            <div class="regime-pills">
              <button class="regime-chip ${isAuto ? 'active-auto' : ''}" data-id="${a.id}" data-regime="auto">⭐ Best Mix</button>
              <button class="regime-chip ${isNew ? 'active-new' : ''}" data-id="${a.id}" data-regime="new">⚡ New</button>
              <button class="regime-chip ${isOld ? 'active-old' : ''}" data-id="${a.id}" data-regime="old">📜 Old</button>
            </div>
          </div>
        </div>

        <div class="member-tax-highlight">
          <div class="tax-winner-badge ${winnerClass}">
            <span>${winnerText}</span>
            <span>${res.chosenRegime === 'new' ? 'Using New' : 'Using Old'}</span>
          </div>
          <div class="regime-duo-metrics">
            <div class="regime-metric-card ${res.recommendedRegime === 'new' ? 'recommended' : ''}">
              <div class="regime-title title-new"><span>New Regime</span>${res.recommendedRegime === 'new' ? '<span>✓</span>' : ''}</div>
              <div class="regime-tax-amount">${formatINR(newTax)}</div>
              <div class="regime-income-note">Taxable: ${formatCurrencyShort(res.newRegime.taxableIncome)}</div>
            </div>
            <div class="regime-metric-card ${res.recommendedRegime === 'old' ? 'recommended' : ''}">
              <div class="regime-title title-old"><span>Old Regime</span>${res.recommendedRegime === 'old' ? '<span>✓</span>' : ''}</div>
              <div class="regime-tax-amount">${formatINR(oldTax)}</div>
              <div class="regime-income-note">Taxable: ${formatCurrencyShort(res.oldRegime.taxableIncome)}</div>
            </div>
          </div>
        </div>

        <div class="card-body-sections">
          <div class="accordion-section open" data-sectype="salary">
            <div class="accordion-header" onclick="window.toggleSection(this)">
              <div class="accordion-title"><span>💼 Income from Salary</span></div>
              <div style="display:flex; align-items:center; gap:0.4rem;">
                <span class="accordion-badge">${formatINR(a.salary?.gross || 0)}</span>
                <span class="accordion-icon">▼</span>
              </div>
            </div>
            <div class="accordion-content">
              <div class="field-group">
                <label class="field-label">Gross Salary (Annual)</label>
                <div class="field-input-wrapper">
                  <span class="field-prefix">₹</span>
                  <input type="number" step="1000" class="field-input" data-id="${a.id}" data-path="salary.gross" value="${a.salary?.gross || 0}" />
                </div>
              </div>
              <div class="field-group">
                <label class="field-label"><span>HRA Exemption u/s 10(13A)</span><span style="font-size:0.68rem; color:var(--text-muted);">(Old Regime only)</span></label>
                <div class="field-input-wrapper">
                  <span class="field-prefix">₹</span>
                  <input type="number" step="1000" class="field-input" data-id="${a.id}" data-path="salary.hraExempt" value="${a.salary?.hraExempt || 0}" />
                </div>
              </div>
              <div class="field-group">
                <label class="field-label">Professional Tax u/s 16(iii)</label>
                <div class="field-input-wrapper">
                  <span class="field-prefix">₹</span>
                  <input type="number" step="100" class="field-input" data-id="${a.id}" data-path="salary.profTax" value="${a.salary?.profTax || 0}" />
                </div>
              </div>
              <div style="font-size:0.7rem; color:var(--text-muted); margin-top:0.35rem; padding:0.35rem 0.5rem; background:rgba(255,255,255,0.03); border-radius:4px;">
                ℹ️ Standard Deduction: <strong>${formatINR(fyConfig.newRegimeStdDeduction)}</strong> (New) | <strong>${formatINR(fyConfig.oldRegimeStdDeduction)}</strong> (Old)
              </div>
            </div>
          </div>

          <div class="accordion-section open" data-sectype="houseProperty">
            <div class="accordion-header" onclick="window.toggleSection(this)">
              <div class="accordion-title"><span>🏠 House Property</span></div>
              <div style="display:flex; align-items:center; gap:0.4rem;">
                <span class="accordion-badge">${formatINR(res.breakdown.houseProperty.letOutNet - (a.houseProperty?.selfLoanInterest || 0))}</span>
                <span class="accordion-icon">▼</span>
              </div>
            </div>
            <div class="accordion-content">
              <div class="field-group">
                <label class="field-label"><span>Self-Occupied Home Loan Interest u/s 24(b)</span><span style="font-size:0.68rem; color:var(--text-muted);">(Max 2L in Old)</span></label>
                <div class="field-input-wrapper">
                  <span class="field-prefix">₹</span>
                  <input type="number" step="1000" class="field-input" data-id="${a.id}" data-path="houseProperty.selfLoanInterest" value="${a.houseProperty?.selfLoanInterest || 0}" />
                </div>
              </div>
              <div class="field-group">
                <label class="field-label">Let-out Property Annual Rent Received</label>
                <div class="field-input-wrapper">
                  <span class="field-prefix">₹</span>
                  <input type="number" step="1000" class="field-input" data-id="${a.id}" data-path="houseProperty.letOutRent" value="${a.houseProperty?.letOutRent || 0}" />
                </div>
              </div>
              <div class="field-group">
                <label class="field-label">Municipal Taxes Paid (Let-out)</label>
                <div class="field-input-wrapper">
                  <span class="field-prefix">₹</span>
                  <input type="number" step="1000" class="field-input" data-id="${a.id}" data-path="houseProperty.municipalTaxes" value="${a.houseProperty?.municipalTaxes || 0}" />
                </div>
              </div>
            </div>
          </div>

          <div class="accordion-section open" data-sectype="business">
            <div class="accordion-header" onclick="window.toggleSection(this)">
              <div class="accordion-title"><span>🏢 Business &amp; 44AD/44ADA Presumptive</span></div>
              <div style="display:flex; align-items:center; gap:0.4rem;">
                <span class="accordion-badge">${formatINR(res.breakdown.business.profit)}</span>
                <span class="accordion-icon">▼</span>
              </div>
            </div>
            <div class="accordion-content">
              <div class="field-group">
                <label class="field-label">Business Taxation Regime / Method</label>
                <div class="presumptive-badge-row">
                  <button type="button" class="presumptive-type-btn ${busType === 'none' ? 'active' : ''}" data-id="${a.id}" data-bustype="none">None</button>
                  <button type="button" class="presumptive-type-btn ${busType === 'regular' ? 'active' : ''}" data-id="${a.id}" data-bustype="regular">Regular Business</button>
                  <button type="button" class="presumptive-type-btn ${busType === '44ad' ? 'active' : ''}" data-id="${a.id}" data-bustype="44ad">Sec 44AD (Trader/Shop)</button>
                  <button type="button" class="presumptive-type-btn ${busType === '44ada' ? 'active' : ''}" data-id="${a.id}" data-bustype="44ada">Sec 44ADA (Professional)</button>
                </div>
              </div>
              ${busType !== 'none' ? `
                <div class="field-group">
                  <label class="field-label">
                    <span>${busType === '44ada' ? 'Gross Professional Receipts' : 'Gross Annual Turnover / Receipts'}</span>
                    <span style="font-size:0.68rem; color:var(--text-muted);">${busType === '44ad' ? '(Limit up to ₹3 Cr)' : (busType === '44ada' ? '(Limit up to ₹75 L)' : '')}</span>
                  </label>
                  <div class="field-input-wrapper">
                    <span class="field-prefix">₹</span>
                    <input type="number" step="5000" class="field-input" data-id="${a.id}" data-path="business.grossReceipts" value="${a.business?.grossReceipts || 0}" />
                  </div>
                </div>
                ${isPresumptive ? `
                  <div class="field-group" style="background:rgba(59, 130, 246, 0.05); border:1px solid rgba(59,130,246,0.25); border-radius:6px; padding:0.65rem;">
                    <label class="field-label" style="color:#93c5fd; font-weight:700;">
                      <span>% of Gross Turnover/Receipts Offered for Taxation</span>
                      <span style="font-size:0.75rem;">Declared: <strong>${declaredPct}%</strong></span>
                    </label>
                    <div class="field-input-wrapper">
                      <input type="number" min="1" max="100" step="0.5" class="field-input field-input-clean" data-id="${a.id}" data-path="business.declaredPercentage" value="${declaredPct}" placeholder="Enter % offered" />
                      <span style="position:absolute; right:0.75rem; color:var(--text-muted); font-weight:700;">%</span>
                    </div>
                    <div class="percentage-chips-row">
                      <span style="font-size:0.68rem; color:var(--text-muted);">Quick Presets:</span>
                      <button type="button" class="pct-chip ${declaredPct === 6 ? 'active' : ''}" data-id="${a.id}" data-pct="6">6% (Digital)</button>
                      <button type="button" class="pct-chip ${declaredPct === 8 ? 'active' : ''}" data-id="${a.id}" data-pct="8">8% (44AD Cash)</button>
                      <button type="button" class="pct-chip ${declaredPct === 50 ? 'active' : ''}" data-id="${a.id}" data-pct="50">50% (44ADA)</button>
                      <button type="button" class="pct-chip ${declaredPct === 60 ? 'active' : ''}" data-id="${a.id}" data-pct="60">60%</button>
                      <button type="button" class="pct-chip ${declaredPct === 100 ? 'active' : ''}" data-id="${a.id}" data-pct="100">100%</button>
                    </div>
                    <div class="calculated-deemed-profit">
                      <span>Taxable Deemed Profit (Turnover × ${declaredPct}%):</span>
                      <span>${formatINR(res.breakdown.business.profit)}</span>
                    </div>
                  </div>
                ` : `
                  <div class="field-group">
                    <label class="field-label">Allowable Business Expenses (₹)</label>
                    <div class="field-input-wrapper">
                      <span class="field-prefix">₹</span>
                      <input type="number" step="5000" class="field-input" data-id="${a.id}" data-path="business.expenses" value="${a.business?.expenses || 0}" />
                    </div>
                  </div>
                  <div class="calculated-deemed-profit">
                    <span>Net Taxable Business Profit:</span>
                    <span>${formatINR(res.breakdown.business.profit)}</span>
                  </div>
                `}
              ` : ''}
            </div>
          </div>

          <div class="accordion-section open" data-sectype="capitalGains">
            <div class="accordion-header" onclick="window.toggleSection(this)">
              <div class="accordion-title"><span>📈 Capital Gains</span></div>
              <div style="display:flex; align-items:center; gap:0.4rem;">
                <span class="accordion-badge">${formatINR(res.breakdown.capitalGains.total)}</span>
                <span class="accordion-icon">▼</span>
              </div>
            </div>
            <div class="accordion-content">
              <div class="field-group">
                <label class="field-label">STCG (Normal / Slab Rate)</label>
                <div class="field-input-wrapper"><span class="field-prefix">₹</span><input type="number" step="5000" class="field-input" data-id="${a.id}" data-path="capitalGains.stcgNormal" value="${a.capitalGains?.stcgNormal || 0}" /></div>
              </div>
              <div class="field-group">
                <label class="field-label">STCG u/s 111A (Equity / 15% - 20%)</label>
                <div class="field-input-wrapper"><span class="field-prefix">₹</span><input type="number" step="5000" class="field-input" data-id="${a.id}" data-path="capitalGains.stcg111A" value="${a.capitalGains?.stcg111A || 0}" /></div>
              </div>
              <div class="field-group">
                <label class="field-label">LTCG u/s 112A (Equity / 10% - 12.5%)</label>
                <div class="field-input-wrapper"><span class="field-prefix">₹</span><input type="number" step="5000" class="field-input" data-id="${a.id}" data-path="capitalGains.ltcg112A" value="${a.capitalGains?.ltcg112A || 0}" /></div>
              </div>
              <div class="field-group">
                <label class="field-label">Other LTCG (Property / Gold / Unlisted)</label>
                <div class="field-input-wrapper"><span class="field-prefix">₹</span><input type="number" step="5000" class="field-input" data-id="${a.id}" data-path="capitalGains.ltcgNormal" value="${a.capitalGains?.ltcgNormal || 0}" /></div>
              </div>
            </div>
          </div>

          <div class="accordion-section open" data-sectype="otherSources">
            <div class="accordion-header" onclick="window.toggleSection(this)">
              <div class="accordion-title"><span>🪙 Other Sources</span></div>
              <div style="display:flex; align-items:center; gap:0.4rem;">
                <span class="accordion-badge">${formatINR(res.breakdown.otherSources.oldNet)}</span>
                <span class="accordion-icon">▼</span>
              </div>
            </div>
            <div class="accordion-content">
              <div class="field-group">
                <label class="field-label">Savings Bank Account Interest</label>
                <div class="field-input-wrapper"><span class="field-prefix">₹</span><input type="number" step="1000" class="field-input" data-id="${a.id}" data-path="otherSources.savingsInterest" value="${a.otherSources?.savingsInterest || 0}" /></div>
              </div>
              <div class="field-group">
                <label class="field-label">Fixed Deposit (FD) Interest</label>
                <div class="field-input-wrapper"><span class="field-prefix">₹</span><input type="number" step="1000" class="field-input" data-id="${a.id}" data-path="otherSources.depositInterest" value="${a.otherSources?.depositInterest || 0}" /></div>
              </div>
              <div class="field-group">
                <label class="field-label">Dividend Income</label>
                <div class="field-input-wrapper"><span class="field-prefix">₹</span><input type="number" step="500" class="field-input" data-id="${a.id}" data-path="otherSources.dividendIncome" value="${a.otherSources?.dividendIncome || 0}" /></div>
              </div>
              <div class="field-group">
                <label class="field-label">Family Pension Received</label>
                <div class="field-input-wrapper"><span class="field-prefix">₹</span><input type="number" step="1000" class="field-input" data-id="${a.id}" data-path="otherSources.familyPension" value="${a.otherSources?.familyPension || 0}" /></div>
              </div>
            </div>
          </div>

          <div class="accordion-section open" data-sectype="deductions">
            <div class="accordion-header" onclick="window.toggleSection(this)">
              <div class="accordion-title"><span>🧾 Deductions (Old Regime)</span></div>
              <div style="display:flex; align-items:center; gap:0.4rem;">
                <span class="accordion-badge" style="color:#fbbf24;">${formatINR(res.totalOldDeductions)}</span>
                <span class="accordion-icon">▼</span>
              </div>
            </div>
            <div class="accordion-content">
              <div class="field-group">
                <label class="field-label"><span>Section 80C (PPF, EPF, ELSS, LIC)</span><span style="font-size:0.68rem; color:var(--text-muted);">(Max ₹1.5L)</span></label>
                <div class="field-input-wrapper"><span class="field-prefix">₹</span><input type="number" step="5000" class="field-input" data-id="${a.id}" data-path="deductions.sec80C" value="${a.deductions?.sec80C || 0}" /></div>
              </div>
              <div class="field-group">
                <label class="field-label"><span>Section 80CCD(1B) (Self NPS)</span><span style="font-size:0.68rem; color:var(--text-muted);">(Max ₹50k)</span></label>
                <div class="field-input-wrapper"><span class="field-prefix">₹</span><input type="number" step="2000" class="field-input" data-id="${a.id}" data-path="deductions.sec80CCD1B" value="${a.deductions?.sec80CCD1B || 0}" /></div>
              </div>
              <div class="field-group">
                <label class="field-label"><span>Section 80CCD(2) (Employer NPS)</span><span style="font-size:0.68rem; color:#34d399;">(BOTH Regimes!)</span></label>
                <div class="field-input-wrapper"><span class="field-prefix">₹</span><input type="number" step="2000" class="field-input" data-id="${a.id}" data-path="deductions.sec80CCD2" value="${a.deductions?.sec80CCD2 || 0}" /></div>
              </div>
              <div class="field-group">
                <label class="field-label"><span>Section 80D - Health Insurance (Self)</span><span style="font-size:0.68rem; color:var(--text-muted);">(Max 25k / 50k Senior)</span></label>
                <div class="field-input-wrapper"><span class="field-prefix">₹</span><input type="number" step="1000" class="field-input" data-id="${a.id}" data-path="deductions.sec80DSelf" value="${a.deductions?.sec80DSelf || 0}" /></div>
              </div>
              <div class="field-group">
                <label class="field-label"><span>Section 80D - Parents Health Insurance</span><span style="font-size:0.68rem; color:var(--text-muted);">(Max 25k / 50k Senior)</span></label>
                <div class="field-input-wrapper"><span class="field-prefix">₹</span><input type="number" step="1000" class="field-input" data-id="${a.id}" data-path="deductions.sec80DParents" value="${a.deductions?.sec80DParents || 0}" /></div>
              </div>
              <div class="field-group">
                <label class="field-label"><span>Section 80TTA / 80TTB (Interest Deduction)</span><span style="font-size:0.68rem; color:#38bdf8;">(Auto: ${formatINR(res.deductionsDetail.sec80TTA_TTB)})</span></label>
              </div>
              <div class="field-group">
                <label class="field-label">Section 80E &amp; 80G (Education Loan &amp; Donations)</label>
                <div class="field-input-wrapper"><span class="field-prefix">₹</span><input type="number" step="1000" class="field-input" data-id="${a.id}" data-path="deductions.sec80G" value="${a.deductions?.sec80G || 0}" /></div>
              </div>
            </div>
          </div>
        </div>

        <div class="card-footer">
          <span style="font-size:0.8rem; font-weight:600; color:var(--text-secondary);">
            Tax: <strong style="color:var(--text-primary); font-size:1rem;">${formatINR(res.finalPayableTax)}</strong>
          </span>
          <button class="btn btn-secondary btn-sm btn-open-breakdown" type="button" data-id="${a.id}">🔍 Slabs Breakdown</button>
        </div>
      </article>
    `;
  }

  function updateCardMetrics(summary) {
    for (const res of summary.memberResults) {
      const card = document.getElementById(`card-${res.assesseeId}`);
      if (!card) continue;

      const badge = card.querySelector('.tax-winner-badge');
      if (badge) {
        if (res.isNewBetter) {
          badge.className = 'tax-winner-badge badge-new';
          badge.innerHTML = `<span>🔥 NEW REGIME SAVES ${formatINR(res.taxSavings)}</span><span>${res.chosenRegime === 'new' ? 'Using New' : 'Using Old'}</span>`;
        } else if (res.isOldBetter) {
          badge.className = 'tax-winner-badge badge-old';
          badge.innerHTML = `<span>🔥 OLD REGIME SAVES ${formatINR(res.taxSavings)}</span><span>${res.chosenRegime === 'new' ? 'Using New' : 'Using Old'}</span>`;
        } else {
          badge.className = 'tax-winner-badge badge-equal';
          badge.innerHTML = `<span>⚖️ EQUAL TAX IN BOTH REGIMES</span><span>${res.chosenRegime === 'new' ? 'Using New' : 'Using Old'}</span>`;
        }
      }

      const newMetric = card.querySelector('.regime-metric-card:first-child');
      if (newMetric) {
        newMetric.classList.toggle('recommended', res.recommendedRegime === 'new');
        newMetric.querySelector('.regime-tax-amount').textContent = formatINR(res.newRegime.totalTax);
        newMetric.querySelector('.regime-income-note').textContent = `Taxable: ${formatCurrencyShort(res.newRegime.taxableIncome)}`;
      }

      const oldMetric = card.querySelector('.regime-metric-card:last-child');
      if (oldMetric) {
        oldMetric.classList.toggle('recommended', res.recommendedRegime === 'old');
        oldMetric.querySelector('.regime-tax-amount').textContent = formatINR(res.oldRegime.totalTax);
        oldMetric.querySelector('.regime-income-note').textContent = `Taxable: ${formatCurrencyShort(res.oldRegime.taxableIncome)}`;
      }

      const footerTax = card.querySelector('.card-footer strong');
      if (footerTax) footerTax.textContent = formatINR(res.finalPayableTax);

      const deemedBox = card.querySelector('.calculated-deemed-profit span:last-child');
      if (deemedBox) deemedBox.textContent = formatINR(res.breakdown.business.profit);

      const pillTax = document.querySelector(`.member-pill[data-id="${res.assesseeId}"] .pill-tax`);
      if (pillTax) pillTax.textContent = formatINR(res.finalPayableTax);
    }
  }

  function recalcFast() {
    const summary = calculateFamilySummary(state.assessees, state.fy);
    refreshCalculationsFromSummary(summary);
  }

  function renderFullComparisonTable(summary) {
    if (!fullComparisonTable) return;
    const members = summary.memberResults;
    const headerHtml = `
      <thead>
        <tr>
          <th style="min-width: 220px;">Income Head / Tax Component</th>
          ${members.map(m => `<th>${escapeHtml(m.name)} (${m.type === 'huf' ? 'HUF' : `Age ${m.age}`})</th>`).join('')}
          <th class="family-total-col" style="min-width:140px;">👨‍👩‍👧‍👦 Total Family</th>
        </tr>
      </thead>
    `;

    const makeRow = (label, getter, isBold = false) => {
      const vals = members.map(m => getter(m));
      const allNumbers = vals.every(v => typeof v === 'number');
      const total = allNumbers ? vals.reduce((acc, curr) => acc + curr, 0) : null;
      const style = isBold ? 'font-weight:700;' : '';
      return `
        <tr>
          <td style="${style}">${label}</td>
          ${vals.map(v => `<td style="${style}">${typeof v === 'number' ? formatINR(v) : v}</td>`).join('')}
          <td class="family-total-col" style="${style}">${total !== null ? formatINR(total) : '-'}</td>
        </tr>
      `;
    };

    const bodyHtml = `
      <tbody>
        <tr style="background:rgba(255,255,255,0.02); font-weight:600;"><td colspan="${members.length + 2}">INCOME HEADS</td></tr>
        ${makeRow('Gross Salary', m => m.breakdown.salary.gross)}
        ${makeRow('House Property (Net)', m => m.breakdown.houseProperty.oldNetHP)}
        ${makeRow('Business / Presumptive Profit', m => m.breakdown.business.profit)}
        ${makeRow('Business Mode / % Declared', m => m.breakdown.business.type === 'none' ? '-' : `${m.breakdown.business.type.toUpperCase()} (${m.breakdown.business.declaredPercentage}%)`)}
        ${makeRow('Capital Gains (Total)', m => m.breakdown.capitalGains.total)}
        ${makeRow('Other Sources (Interest, etc.)', m => m.breakdown.otherSources.oldNet)}
        ${makeRow('Gross Total Income (GTI)', m => m.oldGrossTotalIncome, true)}
        <tr style="background:rgba(255,255,255,0.02); font-weight:600;"><td colspan="${members.length + 2}">DEDUCTIONS (OLD REGIME)</td></tr>
        ${makeRow('Section 80C (EPF, PPF, LIC)', m => m.deductionsDetail.sec80C)}
        ${makeRow('Section 80CCD(1B) (NPS)', m => m.deductionsDetail.sec80CCD1B)}
        ${makeRow('Section 80CCD(2) (Employer NPS)', m => m.deductionsDetail.sec80CCD2)}
        ${makeRow('Section 80D (Health Insurance)', m => m.deductionsDetail.sec80D)}
        ${makeRow('Section 80TTA / 80TTB (Interest)', m => m.deductionsDetail.sec80TTA_TTB)}
        ${makeRow('Total Deductions Claimed', m => m.totalOldDeductions, true)}
        <tr style="background:rgba(255,255,255,0.02); font-weight:600;"><td colspan="${members.length + 2}">TAX COMPUTATION (AY ${state.ay})</td></tr>
        ${makeRow('Taxable Income (Old Regime)', m => m.oldRegime.taxableIncome)}
        ${makeRow('Taxable Income (New Regime)', m => m.newRegime.taxableIncome)}
        ${makeRow('Tax as per OLD Regime (with Cess)', m => m.oldRegime.totalTax)}
        ${makeRow('Tax as per NEW Regime (with Cess)', m => m.newRegime.totalTax)}
        ${makeRow('Recommended Regime', m => m.recommendedRegime === 'new' ? '⚡ New Regime' : '📜 Old Regime')}
        <tr class="total-row">
          <td style="color:#34d399;">PAYABLE TAX (OPTIMAL MIX)</td>
          ${members.map(m => `<td style="color:#34d399;">${formatINR(m.finalPayableTax)}</td>`).join('')}
          <td class="family-total-col" style="color:#34d399; font-size:1.1rem;">${formatINR(summary.totalFamilyTaxOptimal)}</td>
        </tr>
      </tbody>
    `;
    fullComparisonTable.innerHTML = headerHtml + bodyHtml;
  }

  function updateCharts(summary) {
    if (typeof Chart === 'undefined') return;
    if (!summary) summary = calculateFamilySummary(state.assessees, state.fy);

    const isDark = state.theme === 'dark';
    const textColor = isDark ? '#94a3b8' : '#475569';
    const gridColor = isDark ? 'rgba(255, 255, 255, 0.08)' : 'rgba(0, 0, 0, 0.08)';

    const ctxTax = document.getElementById('chart-tax-comparison');
    if (ctxTax) {
      if (taxChartInstance) taxChartInstance.destroy();
      taxChartInstance = new Chart(ctxTax, {
        type: 'bar',
        data: {
          labels: [...summary.memberResults.map(m => m.name), 'Family Total'],
          datasets: [
            {
              label: 'New Regime Tax',
              data: [...summary.memberResults.map(m => m.newRegime.totalTax), summary.totalFamilyTaxAllNew],
              backgroundColor: 'rgba(99, 102, 241, 0.82)',
              borderColor: '#6366f1',
              borderRadius: 6,
              borderWidth: 1
            },
            {
              label: 'Old Regime Tax',
              data: [...summary.memberResults.map(m => m.oldRegime.totalTax), summary.totalFamilyTaxAllOld],
              backgroundColor: 'rgba(245, 158, 11, 0.82)',
              borderColor: '#f59e0b',
              borderRadius: 6,
              borderWidth: 1
            }
          ]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { labels: { color: textColor, font: { family: 'Inter', size: 12 } } },
            tooltip: { callbacks: { label: (item) => `${item.dataset.label}: ${formatINR(item.raw)}` } }
          },
          scales: {
            x: { ticks: { color: textColor, font: { family: 'Inter', size: 11 } }, grid: { display: false } },
            y: { ticks: { color: textColor, callback: (val) => formatCurrencyShort(val) }, grid: { color: gridColor } }
          }
        }
      });
    }

    const ctxIncome = document.getElementById('chart-income-distribution');
    if (ctxIncome) {
      let totSalary = 0, totBusiness = 0, totHP = 0, totCG = 0, totOther = 0;
      for (const m of summary.memberResults) {
        totSalary += m.breakdown.salary.gross;
        totBusiness += m.breakdown.business.profit;
        totHP += Math.max(0, m.breakdown.houseProperty.letOutNet);
        totCG += m.breakdown.capitalGains.total;
        totOther += m.breakdown.otherSources.oldNet;
      }
      if (incomeChartInstance) incomeChartInstance.destroy();
      incomeChartInstance = new Chart(ctxIncome, {
        type: 'doughnut',
        data: {
          labels: ['Salary', 'Business & 44AD/ADA', 'House Property', 'Capital Gains', 'Other Sources'],
          datasets: [{
            data: [totSalary, totBusiness, totHP, totCG, totOther],
            backgroundColor: ['#3b82f6', '#10b981', '#8b5cf6', '#f59e0b', '#ec4899'],
            borderWidth: 2,
            borderColor: isDark ? '#111827' : '#ffffff'
          }]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { position: 'bottom', labels: { color: textColor, font: { family: 'Inter', size: 11 }, boxWidth: 12 } },
            tooltip: { callbacks: { label: (item) => `${item.label}: ${formatINR(item.raw)}` } }
          },
          cutout: '65%'
        }
      });
    }
  }

  function openBreakdownModal(memberId) {
    const assessee = state.assessees.find(a => a.id === memberId);
    if (!assessee) return;
    const res = calculateAssesseeTax(assessee, state.fy);
    modalTitle.textContent = `${assessee.name} - Detailed Tax Computation (AY ${state.ay} / FY ${state.fy})`;

    const renderSlabRows = (breakdown) => {
      if (!breakdown || breakdown.length === 0) return '<tr><td colspan="3">Zero taxable income</td></tr>';
      return breakdown.map(b => `<tr><td>${b.range}</td><td>${b.rate}</td><td>${formatINR(b.slabTax)}</td></tr>`).join('');
    };

    modalBody.innerHTML = `
      <div style="display:grid; grid-template-columns:1fr 1fr; gap:1.25rem;">
        <div style="border:1px solid rgba(99, 102, 241, 0.3); border-radius:10px; padding:1rem; background:rgba(99, 102, 241, 0.05);">
          <h4 style="color:#818cf8; margin-bottom:0.75rem; font-size:1.05rem;">⚡ New Regime (Section 115BAC)</h4>
          <div style="font-size:0.85rem; display:flex; flex-direction:column; gap:0.4rem; margin-bottom:1rem;">
            <div style="display:flex; justify-content:space-between;"><span>Gross Total Income:</span><strong>${formatINR(res.newGrossTotalIncome)}</strong></div>
            <div style="display:flex; justify-content:space-between;"><span>Standard Deduction:</span><span>-${formatINR(res.breakdown.salary.newDeduction)}</span></div>
            <div style="display:flex; justify-content:space-between;"><span>Employer NPS (80CCD(2)):</span><span>-${formatINR(res.deductionsDetail.sec80CCD2)}</span></div>
            <div style="display:flex; justify-content:space-between; border-top:1px solid rgba(255,255,255,0.1); padding-top:0.3rem;"><span>Taxable Income:</span><strong>${formatINR(res.newRegime.taxableIncome)}</strong></div>
          </div>
          <h5 style="font-size:0.78rem; color:var(--text-secondary); margin-bottom:0.4rem;">Slab Calculations:</h5>
          <table class="slab-table"><thead><tr><th>Slab Range</th><th>Rate</th><th>Tax</th></tr></thead><tbody>${renderSlabRows(res.newRegime.breakdown)}</tbody></table>
          <div style="margin-top:0.75rem; font-size:0.82rem; display:flex; flex-direction:column; gap:0.3rem;">
            <div style="display:flex; justify-content:space-between;"><span>Tax on Slabs:</span><span>${formatINR(res.newRegime.baseTax)}</span></div>
            ${res.newRegime.rebate87A > 0 ? `<div style="display:flex; justify-content:space-between; color:#34d399;"><span>Section 87A Rebate:</span><span>-${formatINR(res.newRegime.rebate87A)}</span></div>` : ''}
            ${res.newRegime.marginalRelief87A > 0 ? `<div style="display:flex; justify-content:space-between; color:#38bdf8;"><span>Marginal Relief u/s 87A:</span><span>-${formatINR(res.newRegime.marginalRelief87A)}</span></div>` : ''}
            <div style="display:flex; justify-content:space-between;"><span>Surcharge (${res.newRegime.surchargeRate * 100}%):</span><span>${formatINR(res.newRegime.surcharge)}</span></div>
            <div style="display:flex; justify-content:space-between;"><span>Health &amp; Education Cess (4%):</span><span>${formatINR(res.newRegime.cess)}</span></div>
            <div style="display:flex; justify-content:space-between; font-weight:700; font-size:0.95rem; border-top:1px solid rgba(99,102,241,0.3); padding-top:0.4rem; color:#818cf8;"><span>Total New Regime Tax:</span><span>${formatINR(res.newRegime.totalTax)}</span></div>
          </div>
        </div>
        <div style="border:1px solid rgba(245, 158, 11, 0.3); border-radius:10px; padding:1rem; background:rgba(245, 158, 11, 0.05);">
          <h4 style="color:#fbbf24; margin-bottom:0.75rem; font-size:1.05rem;">📜 Old Regime (With Deductions)</h4>
          <div style="font-size:0.85rem; display:flex; flex-direction:column; gap:0.4rem; margin-bottom:1rem;">
            <div style="display:flex; justify-content:space-between;"><span>Gross Total Income:</span><strong>${formatINR(res.oldGrossTotalIncome)}</strong></div>
            <div style="display:flex; justify-content:space-between;"><span>Standard Deduction:</span><span>-${formatINR(res.breakdown.salary.oldDeduction)}</span></div>
            <div style="display:flex; justify-content:space-between;"><span>Chapter VI-A Deductions:</span><span>-${formatINR(res.totalOldDeductions)}</span></div>
            <div style="display:flex; justify-content:space-between; border-top:1px solid rgba(255,255,255,0.1); padding-top:0.3rem;"><span>Taxable Income:</span><strong>${formatINR(res.oldRegime.taxableIncome)}</strong></div>
          </div>
          <h5 style="font-size:0.78rem; color:var(--text-secondary); margin-bottom:0.4rem;">Slab Calculations (Exemption: ${res.ageCategory === 'super_senior' ? '5L' : (res.ageCategory === 'senior' ? '3L' : '2.5L')}):</h5>
          <table class="slab-table"><thead><tr><th>Slab Range</th><th>Rate</th><th>Tax</th></tr></thead><tbody>${renderSlabRows(res.oldRegime.breakdown)}</tbody></table>
          <div style="margin-top:0.75rem; font-size:0.82rem; display:flex; flex-direction:column; gap:0.3rem;">
            <div style="display:flex; justify-content:space-between;"><span>Tax on Slabs:</span><span>${formatINR(res.oldRegime.baseTax)}</span></div>
            ${res.oldRegime.rebate87A > 0 ? `<div style="display:flex; justify-content:space-between; color:#34d399;"><span>Section 87A Rebate:</span><span>-${formatINR(res.oldRegime.rebate87A)}</span></div>` : ''}
            <div style="display:flex; justify-content:space-between;"><span>Surcharge (${res.oldRegime.surchargeRate * 100}%):</span><span>${formatINR(res.oldRegime.surcharge)}</span></div>
            <div style="display:flex; justify-content:space-between;"><span>Health &amp; Education Cess (4%):</span><span>${formatINR(res.oldRegime.cess)}</span></div>
            <div style="display:flex; justify-content:space-between; font-weight:700; font-size:0.95rem; border-top:1px solid rgba(245,158,11,0.3); padding-top:0.4rem; color:#fbbf24;"><span>Total Old Regime Tax:</span><span>${formatINR(res.oldRegime.totalTax)}</span></div>
          </div>
        </div>
      </div>
      <div style="margin-top:1.15rem; padding:0.75rem 1rem; border-radius:8px; background:rgba(16,185,129,0.1); border:1px solid rgba(16,185,129,0.3); display:flex; justify-content:space-between; align-items:center;">
        <span style="font-weight:600; color:#34d399;">Optimal Recommendation: ${res.recommendedRegime === 'new' ? '⚡ New Regime is more tax-beneficial' : '📜 Old Regime is more tax-beneficial'}</span>
        <span style="font-weight:700; font-size:1.05rem; color:#34d399;">Tax Savings: ${formatINR(res.taxSavings)}</span>
      </div>
    `;
    modalOverlay?.classList.add('open');
  }

  function closeOverlay(overlayEl) {
    overlayEl?.classList.remove('open');
  }

  function showToast(message, type = 'info') {
    const container = document.getElementById('toast-container');
    if (!container) return;
    const el = document.createElement('div');
    el.className = `toast toast-${type}`;
    el.textContent = message;
    container.appendChild(el);
    setTimeout(() => el.remove(), 3500);
  }

  function escapeHtml(text) {
    if (!text) return '';
    return String(text).replace(/[&<>"']/g, (m) => ({
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#039;'
    })[m]);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
