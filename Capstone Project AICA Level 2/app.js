/**
 * Bharat TaxPlanner - Application Controller (AY 2027-28 / FY 2026-27)
 * Side-by-Side Multi-Assessee Tax Calculator & Family Planning Studio
 */

(function () {
  'use strict';

  // Ensure TaxEngine is available
  if (!window.TaxEngine) {
    console.error('TaxEngine is not loaded! Please check taxCalculator.js.');
    return;
  }

  const {
    FINANCIAL_YEARS,
    calculateAssesseeTax,
    calculateFamilySummary,
    formatINR,
    formatCurrencyShort
  } = window.TaxEngine;

  // Default Demo Family Profile (4 Distinct Indian Assessees for AY 2027-28)
  const INITIAL_FAMILY = [
    {
      id: 'm1',
      name: 'Rajesh (Father - Trader)',
      type: 'individual',
      age: 55,
      selectedRegime: 'auto',
      salary: { gross: 0, hraExempt: 0, ltaExempt: 0, profTax: 0 },
      houseProperty: { selfLoanInterest: 0, letOutRent: 360000, municipalTaxes: 20000, letOutLoanInterest: 0 },
      business: {
        type: '44ad',
        grossReceipts: 4000000, // 40 Lakhs turnover
        declaredPercentage: 8,  // 8% declared for taxation = 3.2L deemed profit
        expenses: 0
      },
      capitalGains: { stcg111A: 0, stcgNormal: 0, ltcg112A: 0, ltcgNormal: 0 },
      otherSources: { savingsInterest: 35000, depositInterest: 120000, dividendIncome: 15000, familyPension: 0, otherIncome: 0 },
      deductions: {
        sec80C: 150000,
        sec80CCD1B: 0,
        sec80CCD2: 0,
        sec80DSelf: 25000,
        sec80DParents: 0,
        parentsAreSenior: true,
        sec80E: 0,
        sec80G: 0,
        sec80Other: 0
      }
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
      deductions: {
        sec80C: 150000,
        sec80CCD1B: 50000,
        sec80CCD2: 50000, // Employer NPS
        sec80DSelf: 25000,
        sec80DParents: 30000,
        parentsAreSenior: true,
        sec80E: 0,
        sec80G: 10000,
        sec80Other: 0
      }
    },
    {
      id: 'm3',
      name: 'Aman (Son - IT Consultant)',
      type: 'individual',
      age: 26,
      selectedRegime: 'auto',
      salary: { gross: 0, hraExempt: 0, ltaExempt: 0, profTax: 0 },
      houseProperty: { selfLoanInterest: 0, letOutRent: 0, municipalTaxes: 0, letOutLoanInterest: 0 },
      business: {
        type: '44ada',
        grossReceipts: 2200000, // 22 Lakhs gross professional receipts
        declaredPercentage: 50, // 50% presumptive profit rate = 11 Lakhs deemed profit
        expenses: 0
      },
      capitalGains: { stcg111A: 40000, stcgNormal: 0, ltcg112A: 60000, ltcgNormal: 0 },
      otherSources: { savingsInterest: 18000, depositInterest: 30000, dividendIncome: 8000, familyPension: 0, otherIncome: 0 },
      deductions: {
        sec80C: 150000,
        sec80CCD1B: 0,
        sec80CCD2: 0,
        sec80DSelf: 15000,
        sec80DParents: 0,
        parentsAreSenior: false,
        sec80E: 0,
        sec80G: 0,
        sec80Other: 0
      }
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
      deductions: {
        sec80C: 150000,
        sec80CCD1B: 0,
        sec80CCD2: 0,
        sec80DSelf: 0,
        sec80DParents: 0,
        parentsAreSenior: true,
        sec80E: 0,
        sec80G: 15000,
        sec80Other: 0
      }
    }
  ];

  // Blank 4-Member Family Template for Fresh Entry
  const BLANK_FAMILY = [
    {
      id: 'm1',
      name: 'Family Member 1',
      type: 'individual',
      age: 40,
      selectedRegime: 'auto',
      salary: { gross: 0, hraExempt: 0, ltaExempt: 0, profTax: 0 },
      houseProperty: { selfLoanInterest: 0, letOutRent: 0, municipalTaxes: 0, letOutLoanInterest: 0 },
      business: { type: 'none', grossReceipts: 0, declaredPercentage: 8, expenses: 0 },
      capitalGains: { stcg111A: 0, stcgNormal: 0, ltcg112A: 0, ltcgNormal: 0 },
      otherSources: { savingsInterest: 0, depositInterest: 0, dividendIncome: 0, familyPension: 0, otherIncome: 0 },
      deductions: { sec80C: 0, sec80CCD1B: 0, sec80CCD2: 0, sec80DSelf: 0, sec80DParents: 0, parentsAreSenior: false, sec80E: 0, sec80G: 0, sec80Other: 0 }
    },
    {
      id: 'm2',
      name: 'Family Member 2',
      type: 'individual',
      age: 38,
      selectedRegime: 'auto',
      salary: { gross: 0, hraExempt: 0, ltaExempt: 0, profTax: 0 },
      houseProperty: { selfLoanInterest: 0, letOutRent: 0, municipalTaxes: 0, letOutLoanInterest: 0 },
      business: { type: 'none', grossReceipts: 0, declaredPercentage: 8, expenses: 0 },
      capitalGains: { stcg111A: 0, stcgNormal: 0, ltcg112A: 0, ltcgNormal: 0 },
      otherSources: { savingsInterest: 0, depositInterest: 0, dividendIncome: 0, familyPension: 0, otherIncome: 0 },
      deductions: { sec80C: 0, sec80CCD1B: 0, sec80CCD2: 0, sec80DSelf: 0, sec80DParents: 0, parentsAreSenior: false, sec80E: 0, sec80G: 0, sec80Other: 0 }
    },
    {
      id: 'm3',
      name: 'Family Member 3',
      type: 'individual',
      age: 26,
      selectedRegime: 'auto',
      salary: { gross: 0, hraExempt: 0, ltaExempt: 0, profTax: 0 },
      houseProperty: { selfLoanInterest: 0, letOutRent: 0, municipalTaxes: 0, letOutLoanInterest: 0 },
      business: { type: 'none', grossReceipts: 0, declaredPercentage: 8, expenses: 0 },
      capitalGains: { stcg111A: 0, stcgNormal: 0, ltcg112A: 0, ltcgNormal: 0 },
      otherSources: { savingsInterest: 0, depositInterest: 0, dividendIncome: 0, familyPension: 0, otherIncome: 0 },
      deductions: { sec80C: 0, sec80CCD1B: 0, sec80CCD2: 0, sec80DSelf: 0, sec80DParents: 0, parentsAreSenior: false, sec80E: 0, sec80G: 0, sec80Other: 0 }
    },
    {
      id: 'm4',
      name: 'Family Member 4',
      type: 'individual',
      age: 22,
      selectedRegime: 'auto',
      salary: { gross: 0, hraExempt: 0, ltaExempt: 0, profTax: 0 },
      houseProperty: { selfLoanInterest: 0, letOutRent: 0, municipalTaxes: 0, letOutLoanInterest: 0 },
      business: { type: 'none', grossReceipts: 0, declaredPercentage: 8, expenses: 0 },
      capitalGains: { stcg111A: 0, stcgNormal: 0, ltcg112A: 0, ltcgNormal: 0 },
      otherSources: { savingsInterest: 0, depositInterest: 0, dividendIncome: 0, familyPension: 0, otherIncome: 0 },
      deductions: { sec80C: 0, sec80CCD1B: 0, sec80CCD2: 0, sec80DSelf: 0, sec80DParents: 0, parentsAreSenior: false, sec80E: 0, sec80G: 0, sec80Other: 0 }
    }
  ];

  // Application State
  const state = {
    fy: '2026-27',
    ay: '2027-28',
    activeHeadTab: 'all', // 'all', 'salary', 'business', 'houseProperty', 'capitalGains', 'otherSources', 'deductions'
    assessees: JSON.parse(JSON.stringify(INITIAL_FAMILY)),
    theme: 'dark'
  };

  // Chart instances
  let taxChartInstance = null;
  let incomeChartInstance = null;

  // DOM Elements
  let selectFy, selectAy, assesseesGrid, memberQuickPills, fullComparisonTable;
  let elFamilyTotalOptimal, elFamilySavingsHighlight, elFamilyTotalNew, elFamilyNewDiff;
  let elFamilyTotalOld, elFamilyOldDiff, elFamilyTotalGross, elFamilyTotalDeductions, elFamilyCountIndicator;
  let modalOverlay, modalTitle, modalBody;

  /**
   * Initialize Application on DOM Ready
   */
  function init() {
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

    attachGlobalEventListeners();
    syncFyAy('2026-27', 'fy');
    renderAll();
  }

  /**
   * Attach All Global Event Listeners
   */
  function attachGlobalEventListeners() {
    // 1. FY & AY Synchronization (supports latest AY 2027-28)
    if (selectFy) {
      selectFy.addEventListener('change', (e) => syncFyAy(e.target.value, 'fy'));
    }
    if (selectAy) {
      selectAy.addEventListener('change', (e) => syncFyAy(e.target.value, 'ay'));
    }

    // 2. Global Head Navigation Tabs (Click to filter/expand heads simultaneously across all 4 calculators)
    const headTabsBar = document.getElementById('head-tabs-bar');
    if (headTabsBar) {
      headTabsBar.addEventListener('click', (e) => {
        const btn = e.target.closest('.head-tab-btn');
        if (!btn) return;
        const targetTab = btn.dataset.tab;
        if (!targetTab) return;

        // Update active class on tab buttons
        headTabsBar.querySelectorAll('.head-tab-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');

        // Update state and apply filter to all 4 cards
        state.activeHeadTab = targetTab;
        applyHeadTabFilter(targetTab);
      });
    }

    // 3. Header Action Buttons
    const btnOptimizeAll = document.getElementById('btn-optimize-all');
    if (btnOptimizeAll) {
      btnOptimizeAll.addEventListener('click', () => {
        state.assessees.forEach(a => a.selectedRegime = 'auto');
        renderAll();
      });
    }

    const btnScrollComparison = document.getElementById('btn-scroll-comparison');
    if (btnScrollComparison) {
      btnScrollComparison.addEventListener('click', () => {
        const el = document.getElementById('comparison-matrix-section');
        if (el) el.scrollIntoView({ behavior: 'smooth' });
      });
    }

    const btnPrint = document.getElementById('btn-print');
    if (btnPrint) {
      btnPrint.addEventListener('click', () => window.print());
    }

    const btnClearAll = document.getElementById('btn-clear-all');
    if (btnClearAll) {
      btnClearAll.addEventListener('click', () => {
        if (confirm('Clear all sample data? This will reset all 4 member calculators to zero so you can enter your fresh family details.')) {
          state.assessees = JSON.parse(JSON.stringify(BLANK_FAMILY));
          renderAll();
        }
      });
    }

    const btnResetDemo = document.getElementById('btn-reset-demo');
    if (btnResetDemo) {
      btnResetDemo.addEventListener('click', () => {
        if (confirm('Reset family profile back to default 4-member setup for AY 2027-28?')) {
          state.assessees = JSON.parse(JSON.stringify(INITIAL_FAMILY));
          renderAll();
        }
      });
    }

    const btnThemeToggle = document.getElementById('btn-theme-toggle');
    if (btnThemeToggle) {
      btnThemeToggle.addEventListener('click', () => {
        state.theme = state.theme === 'dark' ? 'light' : 'dark';
        document.documentElement.setAttribute('data-theme', state.theme);
        btnThemeToggle.textContent = state.theme === 'dark' ? '🌓' : '☀️';
        updateCharts();
      });
    }

    const btnAddMemberTop = document.getElementById('btn-add-member-top');
    if (btnAddMemberTop) {
      btnAddMemberTop.addEventListener('click', addNewMember);
    }

    // 4. Modal Close Handlers
    const btnCloseModal = document.getElementById('btn-close-modal');
    if (btnCloseModal) {
      btnCloseModal.addEventListener('click', closeModal);
    }
    if (modalOverlay) {
      modalOverlay.addEventListener('click', (e) => {
        if (e.target === modalOverlay) closeModal();
      });
    }
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && modalOverlay && modalOverlay.classList.contains('open')) {
        closeModal();
      }
    });

    // 5. Robust Event Delegation on the Assessees Grid Container
    if (assesseesGrid) {
      // Click delegation
      assesseesGrid.addEventListener('click', (e) => {
        // A. Accordion Header Toggle
        const accHeader = e.target.closest('.accordion-header');
        if (accHeader) {
          const section = accHeader.closest('.accordion-section');
          if (section) section.classList.toggle('collapsed');
          return;
        }

        // B. Regime Choice Chips (Auto / New / Old)
        const regimeBtn = e.target.closest('.regime-chip');
        if (regimeBtn) {
          const id = regimeBtn.dataset.id;
          const regime = regimeBtn.dataset.regime;
          const target = state.assessees.find(a => a.id === id);
          if (target) {
            target.selectedRegime = regime;
            renderAll();
          }
          return;
        }

        // C. Presumptive Business Type Buttons (None / Regular / 44AD / 44ADA)
        const busBtn = e.target.closest('.presumptive-type-btn');
        if (busBtn) {
          const id = busBtn.dataset.id;
          const busType = busBtn.dataset.bustype;
          const target = state.assessees.find(a => a.id === id);
          if (target) {
            if (!target.business) target.business = {};
            target.business.type = busType;
            if (busType === '44ad') {
              target.business.declaredPercentage = 8;
            } else if (busType === '44ada') {
              target.business.declaredPercentage = 50;
            }
            renderAll();
          }
          return;
        }

        // D. Percentage Declared Preset Chips (6%, 8%, 50%, 60%, 100%)
        const pctBtn = e.target.closest('.pct-chip');
        if (pctBtn) {
          const id = pctBtn.dataset.id;
          const pct = Number(pctBtn.dataset.pct);
          const target = state.assessees.find(a => a.id === id);
          if (target && target.business) {
            target.business.declaredPercentage = pct;
            renderAll();
          }
          return;
        }

        // E. Duplicate Member Action
        const dupBtn = e.target.closest('.btn-action-duplicate');
        if (dupBtn) {
          const id = dupBtn.dataset.id;
          duplicateMember(id);
          return;
        }

        // F. Remove Member Action
        const delBtn = e.target.closest('.btn-action-remove');
        if (delBtn) {
          const id = delBtn.dataset.id;
          removeMember(id);
          return;
        }

        // G. Detailed Slab Breakdown Modal Button
        const breakdownBtn = e.target.closest('.btn-open-breakdown');
        if (breakdownBtn) {
          const id = breakdownBtn.dataset.id;
          openBreakdownModal(id);
          return;
        }

        // H. Add Slot Card Click
        const addCard = e.target.closest('.add-assessee-card');
        if (addCard) {
          addNewMember();
          return;
        }
      });

      // Input delegation (for text, numbers, dropdowns)
      assesseesGrid.addEventListener('input', (e) => {
        // Name input
        if (e.target.classList.contains('member-name-input')) {
          const id = e.target.dataset.id;
          const target = state.assessees.find(a => a.id === id);
          if (target) {
            target.name = e.target.value;
            const pillSpan = document.querySelector(`.member-pill[data-id="${id}"] span:first-child`);
            if (pillSpan) pillSpan.textContent = e.target.value;
          }
          return;
        }

        // Numeric field inputs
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
          }
        }
      });

      // Change delegation for select dropdowns & age input
      assesseesGrid.addEventListener('change', (e) => {
        if (e.target.dataset.field === 'type') {
          const id = e.target.dataset.id;
          const target = state.assessees.find(a => a.id === id);
          if (target) {
            target.type = e.target.value;
            renderAll();
          }
          return;
        }

        if (e.target.dataset.field === 'age') {
          const id = e.target.dataset.id;
          const target = state.assessees.find(a => a.id === id);
          if (target) {
            target.age = Number(e.target.value) || 30;
            renderAll();
          }
          return;
        }
      });
    }
  }

  /**
   * Synchronize FY and AY automatically
   */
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
    renderAll();
  }

  /**
   * Apply Global Head Tab filter to all 4 cards
   */
  function applyHeadTabFilter(tabName) {
    const sections = document.querySelectorAll('.accordion-section');
    sections.forEach(sec => {
      const secType = sec.dataset.sectype;
      if (tabName === 'all') {
        sec.classList.remove('tab-filtered-out');
        sec.classList.remove('collapsed');
      } else {
        if (secType === tabName) {
          sec.classList.remove('tab-filtered-out');
          sec.classList.remove('collapsed');
        } else {
          sec.classList.add('tab-filtered-out');
        }
      }
    });
  }

  // Expose global functions on window for direct HTML inline calls
  window.switchTab = function (btn, tabName) {
    const headTabsBar = document.getElementById('head-tabs-bar');
    if (headTabsBar) {
      headTabsBar.querySelectorAll('.head-tab-btn').forEach(b => b.classList.remove('active'));
    }
    if (btn) {
      btn.classList.add('active');
    }
    state.activeHeadTab = tabName;
    applyHeadTabFilter(tabName);
  };

  window.toggleSection = function (headerEl) {
    const section = headerEl.closest('.accordion-section');
    if (section) {
      section.classList.toggle('collapsed');
    }
  };

  /**
   * Add a new member
   */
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
      deductions: {
        sec80C: 0,
        sec80CCD1B: 0,
        sec80CCD2: 0,
        sec80DSelf: 0,
        sec80DParents: 0,
        parentsAreSenior: false,
        sec80E: 0,
        sec80G: 0,
        sec80Other: 0
      }
    };
    state.assessees.push(newMember);
    renderAll();

    setTimeout(() => {
      const newCard = document.getElementById(`card-${newMember.id}`);
      if (newCard) newCard.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'center' });
    }, 100);
  }

  /**
   * Duplicate a member
   */
  function duplicateMember(memberId) {
    const source = state.assessees.find(a => a.id === memberId);
    if (!source) return;
    const clone = JSON.parse(JSON.stringify(source));
    clone.id = 'm_' + Date.now();
    clone.name = `${source.name} (Copy)`;
    state.assessees.push(clone);
    renderAll();
  }

  /**
   * Remove a member
   */
  function removeMember(memberId) {
    if (state.assessees.length <= 1) {
      alert('At least one assessee must be maintained.');
      return;
    }
    state.assessees = state.assessees.filter(a => a.id !== memberId);
    renderAll();
  }

  /**
   * Full Render Pipeline
   */
  function renderAll() {
    const summary = calculateFamilySummary(state.assessees, state.fy);
    updateDashboard(summary);
    renderAssesseeCards(summary.memberResults);
    renderQuickPills(summary.memberResults);
    renderFullComparisonTable(summary);
    updateCharts(summary);
    applyHeadTabFilter(state.activeHeadTab);
  }

  /**
   * Update Dashboard Banner
   */
  function updateDashboard(summary) {
    if (!elFamilyTotalOptimal) return;
    elFamilyTotalOptimal.textContent = formatINR(summary.totalFamilyTaxOptimal);

    if (summary.potentialSavings > 0) {
      elFamilySavingsHighlight.textContent = `🎉 Family saves ${formatINR(summary.potentialSavings)} with optimal regime selection!`;
    } else {
      elFamilySavingsHighlight.textContent = `Optimal regime mix is already applied.`;
    }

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

  /**
   * Render Quick Jump Pills
   */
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
        const id = btn.dataset.id;
        const target = document.getElementById(`card-${id}`);
        if (target) target.scrollIntoView({ behavior: 'smooth', block: 'nearest', inline: 'center' });
      });
    });
  }

  /**
   * Render Side-by-Side Assessee Cards Grid
   */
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

  /**
   * Build HTML for Single Assessee Card
   */
  function createAssesseeCardHTML(a, res, index) {
    const isAuto = a.selectedRegime === 'auto';
    const isNew = a.selectedRegime === 'new';
    const isOld = a.selectedRegime === 'old';

    const newTax = res.newRegime.totalTax;
    const oldTax = res.oldRegime.totalTax;

    let winnerText = '';
    let winnerClass = '';

    if (res.isNewBetter) {
      winnerText = `🔥 NEW REGIME SAVES ${formatINR(res.taxSavings)}`;
      winnerClass = 'badge-new';
    } else if (res.isOldBetter) {
      winnerText = `🔥 OLD REGIME SAVES ${formatINR(res.taxSavings)}`;
      winnerClass = 'badge-old';
    } else {
      winnerText = `⚖️ EQUAL TAX IN BOTH REGIMES`;
      winnerClass = 'badge-equal';
    }

    const busType = a.business?.type || 'none';
    const isPresumptive = busType === '44ad' || busType === '44ada' || busType === '44ae';
    const declaredPct = a.business?.declaredPercentage !== undefined ? a.business.declaredPercentage : (busType === '44ada' ? 50 : 8);

    const fyConfig = FINANCIAL_YEARS[state.fy];
    const newStdDedDisplay = formatINR(fyConfig.newRegimeStdDeduction);
    const oldStdDedDisplay = formatINR(fyConfig.oldRegimeStdDeduction);

    return `
      <article class="assessee-card" id="card-${a.id}" data-id="${a.id}">
        
        <!-- Card Header -->
        <div class="card-header">
          <div class="card-title-row">
            <input type="text" 
                   class="member-name-input" 
                   value="${escapeHtml(a.name)}" 
                   data-id="${a.id}" 
                   title="Click to rename assessee" />
            <div class="card-actions">
              <button class="btn-card-action btn-action-duplicate" data-id="${a.id}" title="Duplicate Member">📋</button>
              <button class="btn-card-action btn-action-remove" data-id="${a.id}" title="Remove Member">🗑️</button>
            </div>
          </div>

          <!-- Assessee Profile: Type & Age -->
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
              <input type="number" 
                     min="18" 
                     max="120" 
                     class="profile-input" 
                     value="${a.age}" 
                     ${a.type === 'huf' ? 'disabled' : ''} 
                     data-id="${a.id}" 
                     data-field="age" />
            </div>
          </div>

          <!-- Regime Selector Chips -->
          <div class="card-regime-selector">
            <span style="font-size:0.72rem; font-weight:700; color:var(--text-secondary);">Regime:</span>
            <div class="regime-pills">
              <button class="regime-chip ${isAuto ? 'active-auto' : ''}" 
                      data-id="${a.id}" 
                      data-regime="auto" 
                      title="Automatically picks whichever regime charges less tax">
                ⭐ Best Mix
              </button>
              <button class="regime-chip ${isNew ? 'active-new' : ''}" 
                      data-id="${a.id}" 
                      data-regime="new">
                ⚡ New
              </button>
              <button class="regime-chip ${isOld ? 'active-old' : ''}" 
                      data-id="${a.id}" 
                      data-regime="old">
                📜 Old
              </button>
            </div>
          </div>
        </div>

        <!-- Live Regime Tax Winner Highlight -->
        <div class="member-tax-highlight">
          <div class="tax-winner-badge ${winnerClass}">
            <span>${winnerText}</span>
            <span>${res.chosenRegime === 'new' ? 'Using New' : 'Using Old'}</span>
          </div>

          <!-- Side-by-Side Mini Metrics -->
          <div class="regime-duo-metrics">
            <div class="regime-metric-card ${res.recommendedRegime === 'new' ? 'recommended' : ''}">
              <div class="regime-title title-new">
                <span>New Regime</span>
                ${res.recommendedRegime === 'new' ? '<span>✓</span>' : ''}
              </div>
              <div class="regime-tax-amount">${formatINR(newTax)}</div>
              <div class="regime-income-note">Taxable: ${formatCurrencyShort(res.newRegime.taxableIncome)}</div>
            </div>

            <div class="regime-metric-card ${res.recommendedRegime === 'old' ? 'recommended' : ''}">
              <div class="regime-title title-old">
                <span>Old Regime</span>
                ${res.recommendedRegime === 'old' ? '<span>✓</span>' : ''}
              </div>
              <div class="regime-tax-amount">${formatINR(oldTax)}</div>
              <div class="regime-income-note">Taxable: ${formatCurrencyShort(res.oldRegime.taxableIncome)}</div>
            </div>
          </div>
        </div>

        <!-- Collapsible Heads of Income & Deductions -->
        <div class="card-body-sections">
          
          <!-- HEAD 1: SALARY -->
          <div class="accordion-section open" data-sectype="salary">
            <div class="accordion-header" onclick="window.toggleSection(this)">
              <div class="accordion-title">
                <span>💼 Income from Salary</span>
              </div>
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
                <label class="field-label">
                  <span>HRA Exemption u/s 10(13A)</span>
                  <span style="font-size:0.68rem; color:var(--text-muted);">(Old Regime only)</span>
                </label>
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
                ℹ️ Standard Deduction: <strong>${newStdDedDisplay}</strong> (New) | <strong>${oldStdDedDisplay}</strong> (Old)
              </div>
            </div>
          </div>

          <!-- HEAD 2: HOUSE PROPERTY -->
          <div class="accordion-section open" data-sectype="houseProperty">
            <div class="accordion-header" onclick="window.toggleSection(this)">
              <div class="accordion-title">
                <span>🏠 House Property</span>
              </div>
              <div style="display:flex; align-items:center; gap:0.4rem;">
                <span class="accordion-badge">${formatINR(res.breakdown.houseProperty.letOutNet - (a.houseProperty?.selfLoanInterest || 0))}</span>
                <span class="accordion-icon">▼</span>
              </div>
            </div>
            <div class="accordion-content">
              <div class="field-group">
                <label class="field-label">
                  <span>Self-Occupied Home Loan Interest u/s 24(b)</span>
                  <span style="font-size:0.68rem; color:var(--text-muted);">(Max 2L in Old)</span>
                </label>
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

          <!-- HEAD 3: BUSINESS & PROFESSION (PGBP) WITH PRESUMPTIVE TAXATION & % DECLARED -->
          <div class="accordion-section open" data-sectype="business">
            <div class="accordion-header" onclick="window.toggleSection(this)">
              <div class="accordion-title">
                <span>🏢 Business & 44AD/44ADA Presumptive</span>
              </div>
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
                  <button type="button" class="presumptive-type-btn ${busType === '44ad' ? 'active' : ''}" data-id="${a.id}" data-bustype="44ad" title="Presumptive business u/s 44AD (min 6% digital / 8% cash)">Sec 44AD (Trader/Shop)</button>
                  <button type="button" class="presumptive-type-btn ${busType === '44ada' ? 'active' : ''}" data-id="${a.id}" data-bustype="44ada" title="Presumptive professionals u/s 44ADA (min 50%)">Sec 44ADA (Professional)</button>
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
                  <!-- REQUIRED: Column to declare what percentage of income is being offered for taxation -->
                  <div class="field-group" style="background:rgba(59, 130, 246, 0.05); border:1px solid rgba(59,130,246,0.25); border-radius:6px; padding:0.65rem;">
                    <label class="field-label" style="color:#93c5fd; font-weight:700;">
                      <span>% of Gross Turnover/Receipts Offered for Taxation</span>
                      <span style="font-size:0.75rem;">Declared: <strong>${declaredPct}%</strong></span>
                    </label>
                    
                    <div class="field-input-wrapper">
                      <input type="number" 
                             min="1" 
                             max="100" 
                             step="0.5" 
                             class="field-input field-input-clean" 
                             data-id="${a.id}" 
                             data-path="business.declaredPercentage" 
                             value="${declaredPct}" 
                             placeholder="Enter % offered" />
                      <span style="position:absolute; right:0.75rem; color:var(--text-muted); font-weight:700;">%</span>
                    </div>

                    <!-- Quick Percentage Presets -->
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

          <!-- HEAD 4: CAPITAL GAINS -->
          <div class="accordion-section open" data-sectype="capitalGains">
            <div class="accordion-header" onclick="window.toggleSection(this)">
              <div class="accordion-title">
                <span>📈 Capital Gains</span>
              </div>
              <div style="display:flex; align-items:center; gap:0.4rem;">
                <span class="accordion-badge">${formatINR(res.breakdown.capitalGains.total)}</span>
                <span class="accordion-icon">▼</span>
              </div>
            </div>
            <div class="accordion-content">
              <div class="field-group">
                <label class="field-label">STCG (Normal / Slab Rate)</label>
                <div class="field-input-wrapper">
                  <span class="field-prefix">₹</span>
                  <input type="number" step="5000" class="field-input" data-id="${a.id}" data-path="capitalGains.stcgNormal" value="${a.capitalGains?.stcgNormal || 0}" />
                </div>
              </div>
              <div class="field-group">
                <label class="field-label">STCG u/s 111A (Equity / 15% - 20%)</label>
                <div class="field-input-wrapper">
                  <span class="field-prefix">₹</span>
                  <input type="number" step="5000" class="field-input" data-id="${a.id}" data-path="capitalGains.stcg111A" value="${a.capitalGains?.stcg111A || 0}" />
                </div>
              </div>
              <div class="field-group">
                <label class="field-label">LTCG u/s 112A (Equity / 10% - 12.5%)</label>
                <div class="field-input-wrapper">
                  <span class="field-prefix">₹</span>
                  <input type="number" step="5000" class="field-input" data-id="${a.id}" data-path="capitalGains.ltcg112A" value="${a.capitalGains?.ltcg112A || 0}" />
                </div>
              </div>
              <div class="field-group">
                <label class="field-label">Other LTCG (Property / Gold / Unlisted)</label>
                <div class="field-input-wrapper">
                  <span class="field-prefix">₹</span>
                  <input type="number" step="5000" class="field-input" data-id="${a.id}" data-path="capitalGains.ltcgNormal" value="${a.capitalGains?.ltcgNormal || 0}" />
                </div>
              </div>
            </div>
          </div>

          <!-- HEAD 5: OTHER SOURCES -->
          <div class="accordion-section open" data-sectype="otherSources">
            <div class="accordion-header" onclick="window.toggleSection(this)">
              <div class="accordion-title">
                <span>🪙 Other Sources</span>
              </div>
              <div style="display:flex; align-items:center; gap:0.4rem;">
                <span class="accordion-badge">${formatINR(res.breakdown.otherSources.oldNet)}</span>
                <span class="accordion-icon">▼</span>
              </div>
            </div>
            <div class="accordion-content">
              <div class="field-group">
                <label class="field-label">Savings Bank Account Interest</label>
                <div class="field-input-wrapper">
                  <span class="field-prefix">₹</span>
                  <input type="number" step="1000" class="field-input" data-id="${a.id}" data-path="otherSources.savingsInterest" value="${a.otherSources?.savingsInterest || 0}" />
                </div>
              </div>
              <div class="field-group">
                <label class="field-label">Fixed Deposit (FD) Interest</label>
                <div class="field-input-wrapper">
                  <span class="field-prefix">₹</span>
                  <input type="number" step="1000" class="field-input" data-id="${a.id}" data-path="otherSources.depositInterest" value="${a.otherSources?.depositInterest || 0}" />
                </div>
              </div>
              <div class="field-group">
                <label class="field-label">Dividend Income</label>
                <div class="field-input-wrapper">
                  <span class="field-prefix">₹</span>
                  <input type="number" step="500" class="field-input" data-id="${a.id}" data-path="otherSources.dividendIncome" value="${a.otherSources?.dividendIncome || 0}" />
                </div>
              </div>
              <div class="field-group">
                <label class="field-label">Family Pension Received</label>
                <div class="field-input-wrapper">
                  <span class="field-prefix">₹</span>
                  <input type="number" step="1000" class="field-input" data-id="${a.id}" data-path="otherSources.familyPension" value="${a.otherSources?.familyPension || 0}" />
                </div>
              </div>
            </div>
          </div>

          <!-- DEDUCTIONS (CHAPTER VI-A) - REQUIRED FOR OLD REGIME -->
          <div class="accordion-section open" data-sectype="deductions">
            <div class="accordion-header" onclick="window.toggleSection(this)">
              <div class="accordion-title">
                <span>🧾 Deductions (Old Regime)</span>
              </div>
              <div style="display:flex; align-items:center; gap:0.4rem;">
                <span class="accordion-badge" style="color:#fbbf24;">${formatINR(res.totalOldDeductions)}</span>
                <span class="accordion-icon">▼</span>
              </div>
            </div>
            <div class="accordion-content">
              
              <div class="field-group">
                <label class="field-label">
                  <span>Section 80C (PPF, EPF, ELSS, LIC, Home Loan Principal)</span>
                  <span style="font-size:0.68rem; color:var(--text-muted);">(Max ₹1.5L)</span>
                </label>
                <div class="field-input-wrapper">
                  <span class="field-prefix">₹</span>
                  <input type="number" step="5000" class="field-input" data-id="${a.id}" data-path="deductions.sec80C" value="${a.deductions?.sec80C || 0}" />
                </div>
              </div>

              <div class="field-group">
                <label class="field-label">
                  <span>Section 80CCD(1B) (Self NPS contribution)</span>
                  <span style="font-size:0.68rem; color:var(--text-muted);">(Max ₹50k)</span>
                </label>
                <div class="field-input-wrapper">
                  <span class="field-prefix">₹</span>
                  <input type="number" step="2000" class="field-input" data-id="${a.id}" data-path="deductions.sec80CCD1B" value="${a.deductions?.sec80CCD1B || 0}" />
                </div>
              </div>

              <div class="field-group">
                <label class="field-label">
                  <span>Section 80CCD(2) (Employer NPS contribution)</span>
                  <span style="font-size:0.68rem; color:#34d399;">(Allowed in BOTH Regimes!)</span>
                </label>
                <div class="field-input-wrapper">
                  <span class="field-prefix">₹</span>
                  <input type="number" step="2000" class="field-input" data-id="${a.id}" data-path="deductions.sec80CCD2" value="${a.deductions?.sec80CCD2 || 0}" />
                </div>
              </div>

              <div class="field-group">
                <label class="field-label">
                  <span>Section 80D - Health Insurance (Self & Family)</span>
                  <span style="font-size:0.68rem; color:var(--text-muted);">(Max 25k / 50k for Senior)</span>
                </label>
                <div class="field-input-wrapper">
                  <span class="field-prefix">₹</span>
                  <input type="number" step="1000" class="field-input" data-id="${a.id}" data-path="deductions.sec80DSelf" value="${a.deductions?.sec80DSelf || 0}" />
                </div>
              </div>

              <div class="field-group">
                <label class="field-label">
                  <span>Section 80D - Parents Health Insurance</span>
                  <span style="font-size:0.68rem; color:var(--text-muted);">(Max 25k / 50k for Senior Parents)</span>
                </label>
                <div class="field-input-wrapper">
                  <span class="field-prefix">₹</span>
                  <input type="number" step="1000" class="field-input" data-id="${a.id}" data-path="deductions.sec80DParents" value="${a.deductions?.sec80DParents || 0}" />
                </div>
              </div>

              <div class="field-group">
                <label class="field-label">
                  <span>Section 80TTA / 80TTB (Interest Deduction)</span>
                  <span style="font-size:0.68rem; color:#38bdf8;">(Auto-calculated: ${formatINR(res.deductionsDetail.sec80TTA_TTB)})</span>
                </label>
              </div>

              <div class="field-group">
                <label class="field-label">Section 80E & 80G (Education Loan & Donations)</label>
                <div class="field-input-wrapper">
                  <span class="field-prefix">₹</span>
                  <input type="number" step="1000" class="field-input" data-id="${a.id}" data-path="deductions.sec80G" value="${a.deductions?.sec80G || 0}" />
                </div>
              </div>

            </div>
          </div>

        </div>

        <!-- Card Footer -->
        <div class="card-footer">
          <span style="font-size:0.8rem; font-weight:600; color:var(--text-secondary);">
            Tax: <strong style="color:var(--text-primary); font-size:1rem;">${formatINR(res.finalPayableTax)}</strong>
          </span>
          <button class="btn btn-secondary btn-sm btn-open-breakdown" type="button" data-id="${a.id}">
            🔍 Slabs Breakdown
          </button>
        </div>

      </article>
    `;
  }

  /**
   * Fast In-Place Recalculation
   */
  function recalcFast() {
    const summary = calculateFamilySummary(state.assessees, state.fy);
    updateDashboard(summary);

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
        if (res.recommendedRegime === 'new') newMetric.classList.add('recommended');
        else newMetric.classList.remove('recommended');
        const amt = newMetric.querySelector('.regime-tax-amount');
        if (amt) amt.textContent = formatINR(res.newRegime.totalTax);
        const incNote = newMetric.querySelector('.regime-income-note');
        if (incNote) incNote.textContent = `Taxable: ${formatCurrencyShort(res.newRegime.taxableIncome)}`;
      }

      const oldMetric = card.querySelector('.regime-metric-card:last-child');
      if (oldMetric) {
        if (res.recommendedRegime === 'old') oldMetric.classList.add('recommended');
        else oldMetric.classList.remove('recommended');
        const amt = oldMetric.querySelector('.regime-tax-amount');
        if (amt) amt.textContent = formatINR(res.oldRegime.totalTax);
        const incNote = oldMetric.querySelector('.regime-income-note');
        if (incNote) incNote.textContent = `Taxable: ${formatCurrencyShort(res.oldRegime.taxableIncome)}`;
      }

      const footerTax = card.querySelector('.card-footer strong');
      if (footerTax) footerTax.textContent = formatINR(res.finalPayableTax);

      const deemedBox = card.querySelector('.calculated-deemed-profit span:last-child');
      if (deemedBox) deemedBox.textContent = formatINR(res.breakdown.business.profit);

      const pillTax = document.querySelector(`.member-pill[data-id="${res.assesseeId}"] .pill-tax`);
      if (pillTax) pillTax.textContent = formatINR(res.finalPayableTax);
    }

    renderFullComparisonTable(summary);
    updateCharts(summary);
  }

  /**
   * Render Side-by-Side Full Comparison Table Matrix
   */
  function renderFullComparisonTable(summary) {
    if (!fullComparisonTable) return;
    const members = summary.memberResults;

    let headerHtml = `
      <thead>
        <tr>
          <th style="min-width: 220px;">Income Head / Tax Component</th>
          ${members.map(m => `<th>${escapeHtml(m.name)} (${m.type === 'huf' ? 'HUF' : `Age ${m.age}`})</th>`).join('')}
          <th class="family-total-col" style="min-width:140px;">👨‍👩‍👧‍👦 Total Family</th>
        </tr>
      </thead>
    `;

    const makeRow = (label, getter, isBold = false, isHighlight = false) => {
      const vals = members.map(m => getter(m));
      const total = vals.reduce((acc, curr) => acc + (typeof curr === 'number' ? curr : 0), 0);
      const style = `${isBold ? 'font-weight:700;' : ''} ${isHighlight ? 'color:#34d399;' : ''}`;
      return `
        <tr>
          <td style="${style}">${label}</td>
          ${vals.map(v => `<td style="${style}">${typeof v === 'number' ? formatINR(v) : v}</td>`).join('')}
          <td class="family-total-col" style="${style}">${typeof total === 'number' ? formatINR(total) : '-'}</td>
        </tr>
      `;
    };

    let bodyHtml = `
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
        ${makeRow('Tax as per OLD Regime (with Cess)', m => m.oldRegime.totalTax, false)}
        ${makeRow('Tax as per NEW Regime (with Cess)', m => m.newRegime.totalTax, false)}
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

  /**
   * Update Charts (Chart.js)
   */
  function updateCharts(summary) {
    if (typeof Chart === 'undefined') return;
    if (!summary) summary = calculateFamilySummary(state.assessees, state.fy);

    const isDark = state.theme === 'dark';
    const textColor = isDark ? '#94a3b8' : '#475569';
    const gridColor = isDark ? 'rgba(255, 255, 255, 0.08)' : 'rgba(0, 0, 0, 0.08)';

    // 1. Tax Comparison Bar Chart
    const ctxTax = document.getElementById('chart-tax-comparison');
    if (ctxTax) {
      const labels = [...summary.memberResults.map(m => m.name), 'Family Total'];
      const newTaxData = [...summary.memberResults.map(m => m.newRegime.totalTax), summary.totalFamilyTaxAllNew];
      const oldTaxData = [...summary.memberResults.map(m => m.oldRegime.totalTax), summary.totalFamilyTaxAllOld];

      if (taxChartInstance) taxChartInstance.destroy();

      taxChartInstance = new Chart(ctxTax, {
        type: 'bar',
        data: {
          labels: labels,
          datasets: [
            {
              label: 'New Regime Tax',
              data: newTaxData,
              backgroundColor: 'rgba(99, 102, 241, 0.82)',
              borderColor: '#6366f1',
              borderRadius: 6,
              borderWidth: 1
            },
            {
              label: 'Old Regime Tax',
              data: oldTaxData,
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
            legend: {
              labels: { color: textColor, font: { family: 'Inter', size: 12 } }
            },
            tooltip: {
              callbacks: {
                label: (item) => `${item.dataset.label}: ${formatINR(item.raw)}`
              }
            }
          },
          scales: {
            x: {
              ticks: { color: textColor, font: { family: 'Inter', size: 11 } },
              grid: { display: false }
            },
            y: {
              ticks: {
                color: textColor,
                callback: (val) => formatCurrencyShort(val)
              },
              grid: { color: gridColor }
            }
          }
        }
      });
    }

    // 2. Family Income Donut Chart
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
          datasets: [
            {
              data: [totSalary, totBusiness, totHP, totCG, totOther],
              backgroundColor: [
                '#3b82f6',
                '#10b981',
                '#8b5cf6',
                '#f59e0b',
                '#ec4899'
              ],
              borderWidth: 2,
              borderColor: isDark ? '#111827' : '#ffffff'
            }
          ]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: {
              position: 'bottom',
              labels: { color: textColor, font: { family: 'Inter', size: 11 }, boxWidth: 12 }
            },
            tooltip: {
              callbacks: {
                label: (item) => `${item.label}: ${formatINR(item.raw)}`
              }
            }
          },
          cutout: '65%'
        }
      });
    }
  }

  /**
   * Detailed Slab Breakdown Modal
   */
  function openBreakdownModal(memberId) {
    const assessee = state.assessees.find(a => a.id === memberId);
    if (!assessee) return;

    const res = calculateAssesseeTax(assessee, state.fy);
    modalTitle.textContent = `${assessee.name} - Detailed Tax Computation (AY ${state.ay} / FY ${state.fy})`;

    const renderSlabRows = (breakdown) => {
      if (!breakdown || breakdown.length === 0) return '<tr><td colspan="3">Zero taxable income</td></tr>';
      return breakdown.map(b => `
        <tr>
          <td>${b.range}</td>
          <td>${b.rate}</td>
          <td>${formatINR(b.slabTax)}</td>
        </tr>
      `).join('');
    };

    modalBody.innerHTML = `
      <div style="display:grid; grid-template-columns:1fr 1fr; gap:1.25rem;">
        
        <!-- New Regime Card -->
        <div style="border:1px solid rgba(99, 102, 241, 0.3); border-radius:10px; padding:1rem; background:rgba(99, 102, 241, 0.05);">
          <h4 style="color:#818cf8; margin-bottom:0.75rem; font-size:1.05rem;">⚡ New Regime (Section 115BAC)</h4>
          <div style="font-size:0.85rem; display:flex; flex-direction:column; gap:0.4rem; margin-bottom:1rem;">
            <div style="display:flex; justify-content:space-between;">
              <span>Gross Total Income:</span>
              <strong>${formatINR(res.newGrossTotalIncome)}</strong>
            </div>
            <div style="display:flex; justify-content:space-between;">
              <span>Standard Deduction:</span>
              <span>-${formatINR(res.breakdown.salary.newDeduction)}</span>
            </div>
            <div style="display:flex; justify-content:space-between;">
              <span>Employer NPS (80CCD(2)):</span>
              <span>-${formatINR(res.deductionsDetail.sec80CCD2)}</span>
            </div>
            <div style="display:flex; justify-content:space-between; border-top:1px solid rgba(255,255,255,0.1); padding-top:0.3rem;">
              <span>Taxable Income:</span>
              <strong>${formatINR(res.newRegime.taxableIncome)}</strong>
            </div>
          </div>

          <h5 style="font-size:0.78rem; color:var(--text-secondary); margin-bottom:0.4rem;">Slab Calculations:</h5>
          <table class="slab-table">
            <thead><tr><th>Slab Range</th><th>Rate</th><th>Tax</th></tr></thead>
            <tbody>${renderSlabRows(res.newRegime.breakdown)}</tbody>
          </table>

          <div style="margin-top:0.75rem; font-size:0.82rem; display:flex; flex-direction:column; gap:0.3rem;">
            <div style="display:flex; justify-content:space-between;">
              <span>Tax on Slabs:</span>
              <span>${formatINR(res.newRegime.baseTax)}</span>
            </div>
            ${res.newRegime.rebate87A > 0 ? `
              <div style="display:flex; justify-content:space-between; color:#34d399;">
                <span>Section 87A Rebate:</span>
                <span>-${formatINR(res.newRegime.rebate87A)}</span>
              </div>
            ` : ''}
            ${res.newRegime.marginalRelief87A > 0 ? `
              <div style="display:flex; justify-content:space-between; color:#38bdf8;">
                <span>Marginal Relief u/s 87A:</span>
                <span>-${formatINR(res.newRegime.marginalRelief87A)}</span>
              </div>
            ` : ''}
            <div style="display:flex; justify-content:space-between;">
              <span>Surcharge (${res.newRegime.surchargeRate * 100}%):</span>
              <span>${formatINR(res.newRegime.surcharge)}</span>
            </div>
            <div style="display:flex; justify-content:space-between;">
              <span>Health & Education Cess (4%):</span>
              <span>${formatINR(res.newRegime.cess)}</span>
            </div>
            <div style="display:flex; justify-content:space-between; font-weight:700; font-size:0.95rem; border-top:1px solid rgba(99,102,241,0.3); padding-top:0.4rem; color:#818cf8;">
              <span>Total New Regime Tax:</span>
              <span>${formatINR(res.newRegime.totalTax)}</span>
            </div>
          </div>
        </div>

        <!-- Old Regime Card -->
        <div style="border:1px solid rgba(245, 158, 11, 0.3); border-radius:10px; padding:1rem; background:rgba(245, 158, 11, 0.05);">
          <h4 style="color:#fbbf24; margin-bottom:0.75rem; font-size:1.05rem;">📜 Old Regime (With Deductions)</h4>
          <div style="font-size:0.85rem; display:flex; flex-direction:column; gap:0.4rem; margin-bottom:1rem;">
            <div style="display:flex; justify-content:space-between;">
              <span>Gross Total Income:</span>
              <strong>${formatINR(res.oldGrossTotalIncome)}</strong>
            </div>
            <div style="display:flex; justify-content:space-between;">
              <span>Standard Deduction:</span>
              <span>-${formatINR(res.breakdown.salary.oldDeduction)}</span>
            </div>
            <div style="display:flex; justify-content:space-between;">
              <span>Chapter VI-A Deductions:</span>
              <span>-${formatINR(res.totalOldDeductions)}</span>
            </div>
            <div style="display:flex; justify-content:space-between; border-top:1px solid rgba(255,255,255,0.1); padding-top:0.3rem;">
              <span>Taxable Income:</span>
              <strong>${formatINR(res.oldRegime.taxableIncome)}</strong>
            </div>
          </div>

          <h5 style="font-size:0.78rem; color:var(--text-secondary); margin-bottom:0.4rem;">Slab Calculations (Exemption: ${res.ageCategory === 'super_senior' ? '5L' : (res.ageCategory === 'senior' ? '3L' : '2.5L')}):</h5>
          <table class="slab-table">
            <thead><tr><th>Slab Range</th><th>Rate</th><th>Tax</th></tr></thead>
            <tbody>${renderSlabRows(res.oldRegime.breakdown)}</tbody>
          </table>

          <div style="margin-top:0.75rem; font-size:0.82rem; display:flex; flex-direction:column; gap:0.3rem;">
            <div style="display:flex; justify-content:space-between;">
              <span>Tax on Slabs:</span>
              <span>${formatINR(res.oldRegime.baseTax)}</span>
            </div>
            ${res.oldRegime.rebate87A > 0 ? `
              <div style="display:flex; justify-content:space-between; color:#34d399;">
                <span>Section 87A Rebate:</span>
                <span>-${formatINR(res.oldRegime.rebate87A)}</span>
              </div>
            ` : ''}
            <div style="display:flex; justify-content:space-between;">
              <span>Surcharge (${res.oldRegime.surchargeRate * 100}%):</span>
              <span>${formatINR(res.oldRegime.surcharge)}</span>
            </div>
            <div style="display:flex; justify-content:space-between;">
              <span>Health & Education Cess (4%):</span>
              <span>${formatINR(res.oldRegime.cess)}</span>
            </div>
            <div style="display:flex; justify-content:space-between; font-weight:700; font-size:0.95rem; border-top:1px solid rgba(245,158,11,0.3); padding-top:0.4rem; color:#fbbf24;">
              <span>Total Old Regime Tax:</span>
              <span>${formatINR(res.oldRegime.totalTax)}</span>
            </div>
          </div>
        </div>

      </div>

      <div style="margin-top:1.15rem; padding:0.75rem 1rem; border-radius:8px; background:rgba(16,185,129,0.1); border:1px solid rgba(16,185,129,0.3); display:flex; justify-content:space-between; align-items:center;">
        <span style="font-weight:600; color:#34d399;">Optimal Recommendation: ${res.recommendedRegime === 'new' ? '⚡ New Regime is more tax-beneficial' : '📜 Old Regime is more tax-beneficial'}</span>
        <span style="font-weight:700; font-size:1.05rem; color:#34d399;">Tax Savings: ${formatINR(res.taxSavings)}</span>
      </div>
    `;

    modalOverlay.classList.add('open');
  }

  function closeModal() {
    if (modalOverlay) modalOverlay.classList.remove('open');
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

  // Self-initialize on DOM ready
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }

})();
