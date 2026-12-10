/**
 * Indian Income Tax Calculation Engine
 * Supports Old Regime vs New Regime across Financial Years:
 * - FY 2026-27 (AY 2027-28) - LATEST
 * - FY 2025-26 (AY 2026-27)
 * - FY 2024-25 (AY 2025-26)
 * - FY 2023-24 (AY 2024-25)
 * Supports Presumptive Taxation (44AD, 44ADA, 44AE) with customizable profit declaration percentage.
 */

(function() {
  'use strict';

  const FINANCIAL_YEARS = {
    '2026-27': {
      ay: '2027-28',
      label: 'FY 2026-27 (AY 2027-28) - Latest',
      newRegimeStdDeduction: 75000,
      oldRegimeStdDeduction: 50000,
      newRegime87ALimit: 700000,
      newRegimeMax87ARebate: 25000,
      oldRegime87ALimit: 500000,
      oldRegimeMax87ARebate: 12500,
      newRegimeSlabs: [
        { upTo: 300000, rate: 0.00 },
        { upTo: 700000, rate: 0.05 },
        { upTo: 1000000, rate: 0.10 },
        { upTo: 1200000, rate: 0.15 },
        { upTo: 1500000, rate: 0.20 },
        { upTo: Infinity, rate: 0.30 }
      ]
    },
    '2025-26': {
      ay: '2026-27',
      label: 'FY 2025-26 (AY 2026-27)',
      newRegimeStdDeduction: 75000,
      oldRegimeStdDeduction: 50000,
      newRegime87ALimit: 700000,
      newRegimeMax87ARebate: 25000,
      oldRegime87ALimit: 500000,
      oldRegimeMax87ARebate: 12500,
      newRegimeSlabs: [
        { upTo: 300000, rate: 0.00 },
        { upTo: 700000, rate: 0.05 },
        { upTo: 1000000, rate: 0.10 },
        { upTo: 1200000, rate: 0.15 },
        { upTo: 1500000, rate: 0.20 },
        { upTo: Infinity, rate: 0.30 }
      ]
    },
    '2024-25': {
      ay: '2025-26',
      label: 'FY 2024-25 (AY 2025-26)',
      newRegimeStdDeduction: 75000,
      oldRegimeStdDeduction: 50000,
      newRegime87ALimit: 700000,
      newRegimeMax87ARebate: 25000,
      oldRegime87ALimit: 500000,
      oldRegimeMax87ARebate: 12500,
      newRegimeSlabs: [
        { upTo: 300000, rate: 0.00 },
        { upTo: 700000, rate: 0.05 },
        { upTo: 1000000, rate: 0.10 },
        { upTo: 1200000, rate: 0.15 },
        { upTo: 1500000, rate: 0.20 },
        { upTo: Infinity, rate: 0.30 }
      ]
    },
    '2023-24': {
      ay: '2024-25',
      label: 'FY 2023-24 (AY 2024-25)',
      newRegimeStdDeduction: 50000,
      oldRegimeStdDeduction: 50000,
      newRegime87ALimit: 700000,
      newRegimeMax87ARebate: 25000,
      oldRegime87ALimit: 500000,
      oldRegimeMax87ARebate: 12500,
      newRegimeSlabs: [
        { upTo: 300000, rate: 0.00 },
        { upTo: 600000, rate: 0.05 },
        { upTo: 900000, rate: 0.10 },
        { upTo: 1200000, rate: 0.15 },
        { upTo: 1500000, rate: 0.20 },
        { upTo: Infinity, rate: 0.30 }
      ]
    }
  };

  /**
   * Get Old Regime tax slabs according to age category:
   * - normal (< 60 years or HUF): basic exemption limit 2.5L
   * - senior (60 to <80 years): basic exemption limit 3.0L
   * - super_senior (80+ years): basic exemption limit 5.0L
   */
  function getOldRegimeSlabs(ageCategory) {
    if (ageCategory === 'super_senior') {
      return [
        { upTo: 500000, rate: 0.00 },
        { upTo: 1000000, rate: 0.20 },
        { upTo: Infinity, rate: 0.30 }
      ];
    } else if (ageCategory === 'senior') {
      return [
        { upTo: 300000, rate: 0.00 },
        { upTo: 500000, rate: 0.05 },
        { upTo: 1000000, rate: 0.20 },
        { upTo: Infinity, rate: 0.30 }
      ];
    } else {
      // Normal individual (<60) or HUF
      return [
        { upTo: 250000, rate: 0.00 },
        { upTo: 500000, rate: 0.05 },
        { upTo: 1000000, rate: 0.20 },
        { upTo: Infinity, rate: 0.30 }
      ];
    }
  }

  /**
   * Determine age category string from numeric age and assessee type
   */
  function getAgeCategory(assesseeType, age) {
    if (assesseeType === 'huf') return 'normal';
    const numAge = Number(age) || 30;
    if (numAge >= 80) return 'super_senior';
    if (numAge >= 60) return 'senior';
    return 'normal';
  }

  /**
   * Calculate Slabs Tax given income and slab definition
   */
  function calculateSlabTax(income, slabs) {
    if (income <= 0) return { tax: 0, breakdown: [] };

    let remaining = income;
    let tax = 0;
    let previousLimit = 0;
    const breakdown = [];

    for (const slab of slabs) {
      if (remaining <= 0) break;

      const slabSpan = slab.upTo - previousLimit;
      const taxableInThisSlab = Math.min(remaining, slabSpan);

      if (taxableInThisSlab > 0) {
        const slabTax = taxableInThisSlab * slab.rate;
        tax += slabTax;
        breakdown.push({
          range: `${formatCurrencyShort(previousLimit)} - ${slab.upTo === Infinity ? 'Above' : formatCurrencyShort(slab.upTo)}`,
          rate: `${(slab.rate * 100).toFixed(0)}%`,
          taxableAmount: taxableInThisSlab,
          slabTax: slabTax
        });
        remaining -= taxableInThisSlab;
      }

      if (slab.upTo === Infinity) break;
      previousLimit = slab.upTo;
    }

    return { tax, breakdown };
  }

  /**
   * Calculate Surcharge and Marginal Relief
   */
  function calculateSurcharge(taxableIncome, baseTax, regime) {
    if (taxableIncome <= 5000000 || baseTax <= 0) {
      return { surchargeRate: 0, surcharge: 0, marginalRelief: 0 };
    }

    let rate = 0;
    let threshold = 5000000;

    if (taxableIncome > 50000000) {
      rate = regime === 'new' ? 0.25 : 0.37; // New regime surcharge capped at 25%
      threshold = 50000000;
    } else if (taxableIncome > 20000000) {
      rate = 0.25;
      threshold = 20000000;
    } else if (taxableIncome > 10000000) {
      rate = 0.15;
      threshold = 10000000;
    } else if (taxableIncome > 5000000) {
      rate = 0.10;
      threshold = 5000000;
    }

    let rawSurcharge = baseTax * rate;
    const excessIncome = taxableIncome - threshold;
    let marginalRelief = 0;
    if (rawSurcharge > excessIncome) {
      marginalRelief = Math.max(0, rawSurcharge - excessIncome);
      rawSurcharge = Math.max(0, rawSurcharge - marginalRelief);
    }

    return {
      surchargeRate: rate,
      surcharge: Math.round(rawSurcharge),
      marginalRelief: Math.round(marginalRelief)
    };
  }

  /**
   * Currency formatters
   */
  function formatINR(val) {
    if (isNaN(val) || val === null || val === undefined) return '₹0';
    const num = Math.round(val);
    return '₹' + num.toLocaleString('en-IN');
  }

  function formatCurrencyShort(val) {
    if (val === 0) return '₹0';
    if (val >= 10000000) return `₹${(val / 10000000).toFixed(val % 10000000 === 0 ? 0 : 2)} Cr`;
    if (val >= 100000) return `₹${(val / 100000).toFixed(val % 100000 === 0 ? 0 : 2)} L`;
    if (val >= 1000) return `₹${(val / 1000).toFixed(0)}k`;
    return `₹${val}`;
  }

  /**
   * Main function: Computes comprehensive tax breakdown for an Assessee data object
   */
  function calculateAssesseeTax(assessee, fyKey) {
    const fyConfig = FINANCIAL_YEARS[fyKey] || FINANCIAL_YEARS['2026-27'];
    const ageCategory = getAgeCategory(assessee.type, assessee.age);

    // 1. Salary Head
    const grossSalary = Number(assessee.salary?.gross) || 0;
    const hraExemption = Number(assessee.salary?.hraExempt) || 0;
    const ltaExemption = Number(assessee.salary?.ltaExempt) || 0;
    const profTax = Number(assessee.salary?.profTax) || 0;

    const oldSalaryDeductions = Math.min(grossSalary, (grossSalary > 0 ? fyConfig.oldRegimeStdDeduction : 0) + hraExemption + ltaExemption + profTax);
    const oldNetSalary = Math.max(0, grossSalary - oldSalaryDeductions);

    const newSalaryDeduction = grossSalary > 0 ? Math.min(grossSalary, fyConfig.newRegimeStdDeduction) : 0;
    const newNetSalary = Math.max(0, grossSalary - newSalaryDeduction);

    // 2. House Property Head
    const selfHomeLoanInterest = Number(assessee.houseProperty?.selfLoanInterest) || 0;
    const letOutRent = Number(assessee.houseProperty?.letOutRent) || 0;
    const municipalTaxes = Number(assessee.houseProperty?.municipalTaxes) || 0;
    const letOutLoanInterest = Number(assessee.houseProperty?.letOutLoanInterest) || 0;

    const netAnnualValue = Math.max(0, letOutRent - municipalTaxes);
    const letOutStdDeduction = netAnnualValue * 0.30;
    const letOutIncome = netAnnualValue - letOutStdDeduction - letOutLoanInterest;

    const oldSelfOccupiedDeduction = Math.min(200000, selfHomeLoanInterest);
    const oldNetHP = letOutIncome - oldSelfOccupiedDeduction;
    const newNetHP = Math.max(0, letOutIncome); // Loss cannot be set off in New Regime

    // 3. Business / Profession Head (PGBP)
    const businessType = assessee.business?.type || 'none';
    let businessProfit = 0;
    let grossReceipts = 0;
    let declaredPercentage = 0;

    if (businessType === 'regular') {
      grossReceipts = Number(assessee.business?.grossReceipts) || 0;
      const businessExpenses = Number(assessee.business?.expenses) || 0;
      businessProfit = Math.max(0, grossReceipts - businessExpenses);
      declaredPercentage = grossReceipts > 0 ? (businessProfit / grossReceipts) * 100 : 0;
    } else if (businessType === '44ad') {
      grossReceipts = Number(assessee.business?.grossReceipts) || 0;
      declaredPercentage = assessee.business?.declaredPercentage !== undefined ? Number(assessee.business?.declaredPercentage) : 8;
      businessProfit = Math.max(0, grossReceipts * (declaredPercentage / 100));
    } else if (businessType === '44ada') {
      grossReceipts = Number(assessee.business?.grossReceipts) || 0;
      declaredPercentage = assessee.business?.declaredPercentage !== undefined ? Number(assessee.business?.declaredPercentage) : 50;
      businessProfit = Math.max(0, grossReceipts * (declaredPercentage / 100));
    } else if (businessType === '44ae') {
      const heavyVehicles = Number(assessee.business?.heavyVehicles) || 0;
      const otherVehicles = Number(assessee.business?.otherVehicles) || 0;
      businessProfit = (otherVehicles * 7500 * 12) + (heavyVehicles * 1000 * 12 * 12);
      grossReceipts = Number(assessee.business?.grossReceipts) || businessProfit;
      declaredPercentage = grossReceipts > 0 ? (businessProfit / grossReceipts) * 100 : 100;
    }

    // 4. Capital Gains Head
    const stcgSpecial = Number(assessee.capitalGains?.stcg111A) || 0;
    const stcgNormal = Number(assessee.capitalGains?.stcgNormal) || 0;
    const ltcg112A = Number(assessee.capitalGains?.ltcg112A) || 0;
    const ltcgNormal = Number(assessee.capitalGains?.ltcgNormal) || 0;
    const totalCapitalGains = stcgSpecial + stcgNormal + ltcg112A + ltcgNormal;

    // 5. Other Sources Head
    const savingsInterest = Number(assessee.otherSources?.savingsInterest) || 0;
    const depositInterest = Number(assessee.otherSources?.depositInterest) || 0;
    const dividendIncome = Number(assessee.otherSources?.dividendIncome) || 0;
    const familyPension = Number(assessee.otherSources?.familyPension) || 0;
    const otherIncomeMisc = Number(assessee.otherSources?.otherIncome) || 0;

    const oldFamilyPensionDed = familyPension > 0 ? Math.min(15000, familyPension * (1 / 3)) : 0;
    const newFamilyPensionDed = familyPension > 0 ? Math.min(fyConfig.newRegimeStdDeduction === 75000 ? 25000 : 15000, familyPension * (1 / 3)) : 0;

    const oldNetOtherSources = savingsInterest + depositInterest + dividendIncome + (familyPension - oldFamilyPensionDed) + otherIncomeMisc;
    const newNetOtherSources = savingsInterest + depositInterest + dividendIncome + (familyPension - newFamilyPensionDed) + otherIncomeMisc;

    // Gross Total Income (GTI)
    const effectiveOldHP = Math.max(-200000, oldNetHP);
    const oldGrossTotalIncome = Math.max(0, oldNetSalary + effectiveOldHP + businessProfit + stcgNormal + oldNetOtherSources);
    const newGrossTotalIncome = Math.max(0, newNetSalary + newNetHP + businessProfit + stcgNormal + newNetOtherSources);

    // 6. Chapter VI-A Deductions
    const d80C_raw = Number(assessee.deductions?.sec80C) || 0;
    const sec80C = Math.min(150000, d80C_raw);

    const d80CCD1B_raw = Number(assessee.deductions?.sec80CCD1B) || 0;
    const sec80CCD1B = Math.min(50000, d80CCD1B_raw);

    const sec80CCD2 = Number(assessee.deductions?.sec80CCD2) || 0; // Employer NPS (both regimes)

    const d80D_self_raw = Number(assessee.deductions?.sec80DSelf) || 0;
    const isSelfSenior = assessee.age >= 60;
    const sec80DSelf = Math.min(isSelfSenior ? 50000 : 25000, d80D_self_raw);

    const d80D_parents_raw = Number(assessee.deductions?.sec80DParents) || 0;
    const areParentsSenior = assessee.deductions?.parentsAreSenior !== false;
    const sec80DParents = Math.min(areParentsSenior ? 50000 : 25000, d80D_parents_raw);
    const total80D = sec80DSelf + sec80DParents;

    let sec80TTA_TTB = 0;
    if (ageCategory === 'senior' || ageCategory === 'super_senior') {
      sec80TTA_TTB = Math.min(50000, savingsInterest + depositInterest);
    } else {
      sec80TTA_TTB = Math.min(10000, savingsInterest);
    }

    const sec80E = Number(assessee.deductions?.sec80E) || 0;
    const sec80G = Number(assessee.deductions?.sec80G) || 0;
    const sec80Other = Number(assessee.deductions?.sec80Other) || 0;

    const totalOldDeductions = sec80C + sec80CCD1B + sec80CCD2 + total80D + sec80TTA_TTB + sec80E + sec80G + sec80Other;
    const totalNewDeductions = sec80CCD2;

    // Total Taxable Income
    const oldTaxableIncome = Math.max(0, oldGrossTotalIncome - totalOldDeductions);
    const newTaxableIncome = Math.max(0, newGrossTotalIncome - totalNewDeductions);

    // 7. Old Regime Slab Tax & 87A Rebate
    const oldSlabs = getOldRegimeSlabs(ageCategory);
    const oldSlabResult = calculateSlabTax(oldTaxableIncome, oldSlabs);
    let oldBaseTax = oldSlabResult.tax;

    let old87ARebate = 0;
    if (oldTaxableIncome <= fyConfig.oldRegime87ALimit) {
      old87ARebate = Math.min(oldBaseTax, fyConfig.oldRegimeMax87ARebate);
    }
    const oldTaxAfterRebate = Math.max(0, oldBaseTax - old87ARebate);

    const oldSurchargeResult = calculateSurcharge(oldTaxableIncome, oldTaxAfterRebate, 'old');
    const oldTaxPlusSurcharge = oldTaxAfterRebate + oldSurchargeResult.surcharge;
    const oldCess = Math.round(oldTaxPlusSurcharge * 0.04);
    const oldTotalTax = oldTaxPlusSurcharge + oldCess;

    // 8. New Regime Slab Tax & 87A Rebate with Marginal Relief
    const newSlabs = fyConfig.newRegimeSlabs;
    const newSlabResult = calculateSlabTax(newTaxableIncome, newSlabs);
    let newBaseTax = newSlabResult.tax;

    let new87ARebate = 0;
    let newMarginalRelief87A = 0;
    if (newTaxableIncome <= fyConfig.newRegime87ALimit) {
      new87ARebate = Math.min(newBaseTax, fyConfig.newRegimeMax87ARebate);
    } else if (newTaxableIncome > fyConfig.newRegime87ALimit) {
      const excessIncome = newTaxableIncome - fyConfig.newRegime87ALimit;
      if (newBaseTax > excessIncome) {
        newMarginalRelief87A = newBaseTax - excessIncome;
        newBaseTax = excessIncome;
      }
    }

    const newTaxAfterRebate = Math.max(0, newBaseTax - new87ARebate);

    const newSurchargeResult = calculateSurcharge(newTaxableIncome, newTaxAfterRebate, 'new');
    const newTaxPlusSurcharge = newTaxAfterRebate + newSurchargeResult.surcharge;
    const newCess = Math.round(newTaxPlusSurcharge * 0.04);
    const newTotalTax = newTaxPlusSurcharge + newCess;

    // Recommendation
    const taxDifference = oldTotalTax - newTotalTax;
    let recommendedRegime = 'new';
    if (oldTotalTax < newTotalTax) {
      recommendedRegime = 'old';
    } else if (oldTotalTax === newTotalTax) {
      recommendedRegime = 'new';
    }

    const activeRegimeChoice = assessee.selectedRegime || 'auto';
    const chosenRegime = activeRegimeChoice === 'auto' ? recommendedRegime : activeRegimeChoice;
    const finalPayableTax = chosenRegime === 'new' ? newTotalTax : oldTotalTax;

    return {
      assesseeId: assessee.id,
      name: assessee.name,
      type: assessee.type,
      age: assessee.age,
      ageCategory,
      fy: fyKey,
      ay: fyConfig.ay,

      breakdown: {
        salary: {
          gross: grossSalary,
          oldNet: oldNetSalary,
          newNet: newNetSalary,
          oldDeduction: oldSalaryDeductions,
          newDeduction: newSalaryDeduction
        },
        houseProperty: {
          selfHomeLoanInterest,
          letOutRent,
          letOutNet: letOutIncome,
          oldNetHP: effectiveOldHP,
          newNetHP: newNetHP
        },
        business: {
          type: businessType,
          grossReceipts,
          declaredPercentage,
          profit: businessProfit
        },
        capitalGains: {
          total: totalCapitalGains,
          stcgSpecial,
          stcgNormal,
          ltcg112A,
          ltcgNormal
        },
        otherSources: {
          savingsInterest,
          depositInterest,
          dividendIncome,
          familyPension,
          oldNet: oldNetOtherSources,
          newNet: newNetOtherSources
        }
      },

      oldGrossTotalIncome,
      newGrossTotalIncome,
      totalOldDeductions,
      totalNewDeductions,
      deductionsDetail: {
        sec80C,
        sec80CCD1B,
        sec80CCD2,
        sec80D: total80D,
        sec80TTA_TTB,
        sec80E,
        sec80G,
        sec80Other
      },

      oldRegime: {
        taxableIncome: oldTaxableIncome,
        baseTax: oldSlabResult.tax,
        rebate87A: old87ARebate,
        surcharge: oldSurchargeResult.surcharge,
        surchargeRate: oldSurchargeResult.surchargeRate,
        cess: oldCess,
        totalTax: oldTotalTax,
        breakdown: oldSlabResult.breakdown
      },

      newRegime: {
        taxableIncome: newTaxableIncome,
        baseTax: newSlabResult.tax,
        rebate87A: new87ARebate,
        marginalRelief87A: newMarginalRelief87A,
        surcharge: newSurchargeResult.surcharge,
        surchargeRate: newSurchargeResult.surchargeRate,
        cess: newCess,
        totalTax: newTotalTax,
        breakdown: newSlabResult.breakdown
      },

      recommendedRegime,
      chosenRegime,
      taxSavings: Math.abs(taxDifference),
      isNewBetter: newTotalTax < oldTotalTax,
      isOldBetter: oldTotalTax < newTotalTax,
      isEqual: oldTotalTax === newTotalTax,
      finalPayableTax
    };
  }

  /**
   * Family Aggregate Summary Calculator across all members
   */
  function calculateFamilySummary(assessees, fyKey) {
    const memberResults = assessees.map(a => calculateAssesseeTax(a, fyKey));

    let totalFamilyTaxOptimal = 0;
    let totalFamilyTaxAllNew = 0;
    let totalFamilyTaxAllOld = 0;
    let totalFamilyGrossIncome = 0;
    let totalFamilyTaxableIncomeOptimal = 0;
    let totalFamilyDeductions = 0;

    for (const res of memberResults) {
      const optimalTax = Math.min(res.oldRegime.totalTax, res.newRegime.totalTax);
      totalFamilyTaxOptimal += optimalTax;
      totalFamilyTaxAllNew += res.newRegime.totalTax;
      totalFamilyTaxAllOld += res.oldRegime.totalTax;
      totalFamilyGrossIncome += res.oldGrossTotalIncome;
      totalFamilyDeductions += res.totalOldDeductions;
      totalFamilyTaxableIncomeOptimal += (optimalTax === res.newRegime.totalTax ? res.newRegime.taxableIncome : res.oldRegime.taxableIncome);
    }

    const maxFamilyTax = Math.max(totalFamilyTaxAllNew, totalFamilyTaxAllOld);
    const potentialSavings = maxFamilyTax - totalFamilyTaxOptimal;

    return {
      memberResults,
      totalFamilyTaxOptimal,
      totalFamilyTaxAllNew,
      totalFamilyTaxAllOld,
      totalFamilyGrossIncome,
      totalFamilyTaxableIncomeOptimal,
      totalFamilyDeductions,
      potentialSavings,
      memberCount: memberResults.length
    };
  }

  // Pure global attachment - zero syntax errors in any browser!
  window.TaxEngine = {
    FINANCIAL_YEARS,
    getOldRegimeSlabs,
    getAgeCategory,
    calculateSlabTax,
    calculateSurcharge,
    formatINR,
    formatCurrencyShort,
    calculateAssesseeTax,
    calculateFamilySummary
  };

})();
