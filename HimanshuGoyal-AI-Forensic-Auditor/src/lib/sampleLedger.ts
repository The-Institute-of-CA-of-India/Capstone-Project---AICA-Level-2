import type { MasterEntityRecord, TransactionRecord } from '../types/forensics.ts';

function normStr(val: string): string {
  return val.trim().toLowerCase().replace(/\s+/g, ' ');
}

function normInv(val: string): string {
  return val.trim().toUpperCase().replace(/\s+/g, '');
}

interface SeedEntry {
  transactionId: string;
  rawDate: string;
  vendorName: string;
  invoiceNumber: string;
  description: string;
  amount: number;
  paymentReference: string;
  department: string;
  approvedBy: string;
}

export function getDemoMasterRecords(): MasterEntityRecord[] {
  return [
    {
      entityType: 'Vendor',
      name: 'Shree Ganesh Consultancy',
      taxId: '27AAACSG4412Q1Z5',
      bankAccount: 'HDFC-9940128831',
      phone: '+91-98201-77412',
      address: 'Unit 402, Trade Center, Thane West',
    },
    {
      entityType: 'Vendor',
      name: 'Shri Ganesh Consultancies',
      taxId: '27AAACSG4412Q1Z5',
      bankAccount: 'HDFC-9940128831',
      phone: '+91-98201-77412',
      address: 'Unit 402, Trade Center, Thane West',
    },
    {
      entityType: 'Vendor',
      name: 'Orion Facilities Management',
      taxId: '27AABCO8821M1Z2',
      bankAccount: 'HDFC-9940128831', // Shared bank account shell indicator with Shree Ganesh!
      phone: '+91-98201-88910',
      address: 'Plot 14, MIDC Industrial Area, Navi Mumbai',
    },
    {
      entityType: 'Vendor',
      name: 'Zenith Advisory Partners',
      taxId: '27AAFCZ3319K1Z8',
      bankAccount: 'ICIC-0041928371',
      phone: '+91-98190-55102',
      address: 'Flat 7B, Horizon Residency, Powai, Mumbai', // Shared residential address with employee!
    },
    {
      entityType: 'Employee',
      name: 'R. Deshmukh (Procurement Lead)',
      taxId: 'ABCPD4412K',
      bankAccount: 'SBIN-3091827364',
      phone: '+91-98190-55102',
      address: 'Flat 7B, Horizon Residency, Powai, Mumbai',
    },
    {
      entityType: 'Vendor',
      name: 'Kaveri Logistics LLP',
      taxId: '27AAKFK1120D1Z9',
      bankAccount: 'AXIS-9180200314',
      phone: '+91-98220-33419',
      address: 'Sector 18, Vashi Logistics Park',
    },
    {
      entityType: 'Vendor',
      name: 'Meridian IT Solutions',
      taxId: '27AABCM7741E1Z4',
      bankAccount: 'KOTAK-441092831',
      phone: '+91-98450-11290',
      address: 'Tower B, Cyber Hub, Pune',
    },
    {
      entityType: 'Vendor',
      name: 'BlueStar Office Supplies',
      taxId: '27AABCB6620L1Z1',
      bankAccount: 'ICIC-8820192834',
      phone: '+91-98330-22104',
      address: 'Gala 12, Lower Parel, Mumbai',
    },
  ];
}

export function getDemoLedgerData(): {
  transactions: TransactionRecord[];
  creditReversals: TransactionRecord[];
  masterRecords: MasterEntityRecord[];
} {
  const normalVendors: Array<{
    vendor: string;
    dept: string;
    approver: string;
    descPrefix: string;
    invPrefix: string;
    baseAmounts: number[];
  }> = [
    {
      vendor: 'Tata Steel Downstream Ltd.',
      dept: 'Procurement',
      approver: 'VP Operations',
      descPrefix: 'Cold rolled steel coils batch',
      invPrefix: 'TSD/26/',
      baseAmounts: [184250, 219400, 142890, 312600, 167340, 258910, 195420, 128750],
    },
    {
      vendor: 'Bharat Heavy Electricals Supply',
      dept: 'Plant Maintenance',
      approver: 'Plant Head',
      descPrefix: 'Switchgear & transformer spares',
      invPrefix: 'BHE/INV/',
      baseAmounts: [43820, 61250, 32940, 74180, 28450, 51390, 82640],
    },
    {
      vendor: 'AWS India Cloud Services',
      dept: 'IT Infrastructure',
      approver: 'CTO',
      descPrefix: 'Production cloud compute & storage',
      invPrefix: 'AWS-IN-',
      baseAmounts: [112450, 118920, 124380, 115640, 121890, 119410],
    },
    {
      vendor: 'BlueStar Office Supplies',
      dept: 'Administration',
      approver: 'Admin Manager',
      descPrefix: 'Stationery, toner & pantry consumables',
      invPrefix: 'BOS/26/',
      baseAmounts: [11420, 13850, 9640, 14280, 12190, 10840, 15320],
    },
    {
      vendor: 'Kaveri Logistics LLP',
      dept: 'Supply Chain',
      approver: 'Logistics Lead',
      descPrefix: 'Interstate freight & container haulage',
      invPrefix: 'KVL-26-',
      baseAmounts: [38450, 44920, 29180, 56340, 63810, 34290, 41750],
    },
    {
      vendor: 'Meridian IT Solutions',
      dept: 'IT Infrastructure',
      approver: 'IT Manager',
      descPrefix: 'ERP license support & endpoint security',
      invPrefix: 'MIT-8',
      baseAmounts: [24600, 31850, 19420, 27910, 36480],
    },
    {
      vendor: 'Vardhman Steel Corp',
      dept: 'Procurement',
      approver: 'VP Operations',
      descPrefix: 'Structural steel plates & fasteners',
      invPrefix: 'VSC/26/',
      baseAmounts: [136720, 158490, 174230, 129610, 214870],
    },
    {
      vendor: 'Surya Industrial Gases',
      dept: 'Manufacturing',
      approver: 'Plant Head',
      descPrefix: 'Argon & oxygen cylinder refills',
      invPrefix: 'SIG-44',
      baseAmounts: [18450, 22310, 16890, 21470, 19620, 23840],
    },
    {
      vendor: 'National Power Grid Corp',
      dept: 'Utilities',
      approver: 'CFO',
      descPrefix: 'Factory HT electricity tariff settlement',
      invPrefix: 'NPGC/',
      baseAmounts: [342180, 318940, 356210, 329450],
    },
    {
      vendor: 'Reliance Jio Enterprise',
      dept: 'IT Infrastructure',
      approver: 'IT Manager',
      descPrefix: 'MPLS leased line & SIP trunk billing',
      invPrefix: 'JIO-ENT-',
      baseAmounts: [14890, 14920, 15110, 14850],
    },
    {
      vendor: 'Precision Calibration Labs',
      dept: 'Quality Assurance',
      approver: 'QA Head',
      descPrefix: 'ISO 9001 gauge calibration & testing',
      invPrefix: 'PCL/26/',
      baseAmounts: [16240, 18910, 13450, 21830, 17650],
    },
    {
      vendor: 'Safexpress Courier Network',
      dept: 'Supply Chain',
      approver: 'Logistics Lead',
      descPrefix: 'Domestic priority parcel dispatch',
      invPrefix: 'SFX-9',
      baseAmounts: [11280, 12940, 14620, 13190, 15840, 11950],
    },
  ];

  const businessDates = [
    '2026-01-05 10:15:22',
    '2026-01-06 11:42:10',
    '2026-01-07 14:08:44',
    '2026-01-08 16:21:09',
    '2026-01-09 09:48:33',
    '2026-01-12 12:19:50',
    '2026-01-13 15:30:18',
    '2026-01-14 10:05:11',
    '2026-01-15 17:12:40',
    '2026-01-16 11:29:04',
    '2026-01-19 14:44:27',
    '2026-01-20 09:33:19',
    '2026-01-21 16:02:55',
    '2026-01-22 13:15:48',
    '2026-01-23 15:51:12',
    '2026-01-27 10:40:06',
    '2026-01-28 12:24:39',
    '2026-01-29 14:18:22',
    '2026-02-02 09:55:14',
    '2026-02-03 11:10:31',
    '2026-02-04 16:45:03',
    '2026-02-05 13:28:47',
    '2026-02-06 10:12:19',
    '2026-02-09 15:04:52',
    '2026-02-10 11:38:26',
    '2026-02-11 14:22:08',
    '2026-02-12 17:09:41',
    '2026-02-13 10:50:17',
    '2026-02-16 12:31:59',
    '2026-02-17 16:14:23',
    '2026-02-18 09:47:36',
    '2026-02-19 13:52:11',
    '2026-02-20 15:26:45',
    '2026-02-23 11:19:02',
    '2026-02-24 14:37:28',
    '2026-02-25 10:08:54',
    '2026-02-26 16:22:16',
    '2026-03-02 09:41:30',
    '2026-03-03 12:06:49',
    '2026-03-04 15:33:14',
    '2026-03-05 11:27:42',
    '2026-03-06 14:59:08',
    '2026-03-09 10:14:35',
    '2026-03-10 13:45:21',
    '2026-03-11 16:18:57',
    '2026-03-12 09:52:04',
    '2026-03-13 15:07:38',
    '2026-03-16 11:44:12',
    '2026-03-17 14:29:50',
    '2026-03-18 17:02:15',
    '2026-03-19 10:36:43',
    '2026-03-20 12:51:29',
    '2026-03-23 15:18:06',
    '2026-03-24 11:03:44',
    '2026-03-25 14:25:19',
  ];

  const seeds: SeedEntry[] = [];
  let seq = 1001;
  let dateCursor = 0;

  for (const v of normalVendors) {
    v.baseAmounts.forEach((amt, idx) => {
      const dt = businessDates[dateCursor % businessDates.length];
      dateCursor += 1;
      const txnNum = seq++;
      seeds.push({
        transactionId: `TXN-${txnNum}`,
        rawDate: dt,
        vendorName: v.vendor,
        invoiceNumber: `${v.invPrefix}${201 + idx * 7}`,
        description: `${v.descPrefix} #${idx + 1}`,
        amount: amt,
        paymentReference: `UTR${202601000 + txnNum}`,
        department: v.dept,
        approvedBy: v.approver,
      });
    });
  }

  const extraNormal: SeedEntry[] = [
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-01-12 11:20:00',
      vendorName: 'Hindustan Lubricants Co.',
      invoiceNumber: 'HLC-26-011',
      description: 'CNC coolant & hydraulic oil drums',
      amount: 17480,
      paymentReference: 'UTR202601901',
      department: 'Manufacturing',
      approvedBy: 'Plant Head',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-01-21 10:14:22',
      vendorName: 'Hindustan Lubricants Co.',
      invoiceNumber: 'HLC-26-029',
      description: 'Spindle grease & industrial solvents',
      amount: 21340,
      paymentReference: 'UTR202601902',
      department: 'Manufacturing',
      approvedBy: 'Plant Head',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-02-10 15:40:10',
      vendorName: 'Hindustan Lubricants Co.',
      invoiceNumber: 'HLC-26-054',
      description: 'Gearbox synthetic lubricant refill',
      amount: 19260,
      paymentReference: 'UTR202601903',
      department: 'Manufacturing',
      approvedBy: 'Plant Head',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-02-18 12:11:05',
      vendorName: 'Deccan Packaging Systems',
      invoiceNumber: 'DPS/881',
      description: 'Corrugated export cartons & strapping',
      amount: 26410,
      paymentReference: 'UTR202601904',
      department: 'Supply Chain',
      approvedBy: 'Logistics Lead',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-03-04 14:05:33',
      vendorName: 'Deccan Packaging Systems',
      invoiceNumber: 'DPS/912',
      description: 'Wooden pallets & shrink wrap rolls',
      amount: 31720,
      paymentReference: 'UTR202601905',
      department: 'Supply Chain',
      approvedBy: 'Logistics Lead',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-03-17 11:32:18',
      vendorName: 'Deccan Packaging Systems',
      invoiceNumber: 'DPS/945',
      description: 'Moisture barrier export crating',
      amount: 18950,
      paymentReference: 'UTR202601906',
      department: 'Supply Chain',
      approvedBy: 'Logistics Lead',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-01-28 16:20:00',
      vendorName: 'Apex Legal & Statutory LLP',
      invoiceNumber: 'ALS-26-14',
      description: 'GST compliance & ROC filing retainer',
      amount: 35400,
      paymentReference: 'UTR202601907',
      department: 'Finance',
      approvedBy: 'CFO',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-02-24 16:45:00',
      vendorName: 'Apex Legal & Statutory LLP',
      invoiceNumber: 'ALS-26-31',
      description: 'Contract vetting & labour law advisory',
      amount: 28900,
      paymentReference: 'UTR202601908',
      department: 'Finance',
      approvedBy: 'CFO',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-03-19 10:15:00',
      vendorName: 'Metro Fire & Safety Equipments',
      invoiceNumber: 'MFSE-104',
      description: 'Annual fire extinguisher hydro-testing',
      amount: 14680,
      paymentReference: 'UTR202601909',
      department: 'Facilities',
      approvedBy: 'Admin Manager',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-02-12 13:20:41',
      vendorName: 'Metro Fire & Safety Equipments',
      invoiceNumber: 'MFSE-078',
      description: 'PPE helmets, safety shoes & ear protection',
      amount: 23490,
      paymentReference: 'UTR202601910',
      department: 'Facilities',
      approvedBy: 'Admin Manager',
    },
  ];
  seeds.push(...extraNormal);

  // 1. DUPLICATE TRANSACTIONS
  seeds.push(
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-02-03 11:18:40',
      vendorName: 'Meridian IT Solutions',
      invoiceNumber: 'INV-MIT-882',
      description: 'Annual firewall & SIEM appliance renewal',
      amount: 84500,
      paymentReference: 'UTR202602301',
      department: 'IT Infrastructure',
      approvedBy: 'IT Manager',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-02-05 16:42:11',
      vendorName: 'Meridian IT Solutions',
      invoiceNumber: 'INV-MIT-882',
      description: 'Annual firewall & SIEM appliance renewal',
      amount: 84500,
      paymentReference: 'UTR202602388',
      department: 'IT Infrastructure',
      approvedBy: 'IT Manager',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-01-14 10:22:00',
      vendorName: 'Kaveri Logistics LLP',
      invoiceNumber: 'INV-2026-4412',
      description: 'Nhava Sheva port customs clearance & drayage',
      amount: 145000,
      paymentReference: 'UTR202601412',
      department: 'Supply Chain',
      approvedBy: 'Logistics Lead',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-01-19 15:10:00',
      vendorName: 'Kaveri Logistics LLP',
      invoiceNumber: 'INV-2026-4412',
      description: 'Port customs clearance & drayage re-billing',
      amount: 145000,
      paymentReference: 'UTR202601498',
      department: 'Supply Chain',
      approvedBy: 'Logistics Lead',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-02-19 14:11:00',
      vendorName: 'Vardhman Steel Corp',
      invoiceNumber: 'VSC/26/109',
      description: 'Alloy steel bar stock Lot-B',
      amount: 237840,
      paymentReference: 'UTR202602601',
      department: 'Procurement',
      approvedBy: 'VP Operations',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-02-21 10:30:00',
      vendorName: 'Vardhman Steel Corp',
      invoiceNumber: 'VSC/26/109-A',
      description: 'Alloy steel bar stock Lot-B settlement',
      amount: 237840,
      paymentReference: 'UTR202602644',
      department: 'Procurement',
      approvedBy: 'VP Operations',
    }
  );

  // 2. ROUND FIGURE & UNUSUAL AMOUNT ANOMALIES + RSF SPIKE
  seeds.push(
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-02-26 17:45:00',
      vendorName: 'BlueStar Office Supplies',
      invoiceNumber: 'BOS/26/999',
      description: 'Executive conference room refurbishment & furniture',
      amount: 340000,
      paymentReference: 'UTR202602777',
      department: 'Administration',
      approvedBy: 'Admin Manager',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-01-29 18:10:00',
      vendorName: 'Zenith Advisory Partners',
      invoiceNumber: 'ZAP-001',
      description: 'Strategic business restructuring advisory',
      amount: 500000,
      paymentReference: 'UTR202601811',
      department: 'Executive',
      approvedBy: 'CFO',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-03-31 21:45:12',
      vendorName: 'Zenith Advisory Partners',
      invoiceNumber: 'ZAP-018',
      description: 'Year-end management retainer fee',
      amount: 250000,
      paymentReference: 'UTR202603991',
      department: 'Executive',
      approvedBy: 'CFO',
    }
  );

  // 3. WEEKEND, AFTER-HOURS, YEAR-END & SSD (Same-Same-Different)
  seeds.push(
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-01-18 22:47:12',
      vendorName: 'Nova Marketing Agency',
      invoiceNumber: 'NMA-26-04',
      description: 'Urgent digital campaign media buy',
      amount: 160000,
      paymentReference: 'UTR202601555',
      department: 'Marketing',
      approvedBy: 'Marketing Head',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-02-14 23:18:05',
      vendorName: 'Nova Marketing Agency',
      invoiceNumber: 'NMA-26-11',
      description: 'Trade expo branding fabrication advance',
      amount: 95000,
      paymentReference: 'UTR202602514',
      department: 'Marketing',
      approvedBy: 'Marketing Head',
    },
    // Same-Same-Different pair on 2026-02-17 for INR 1,32,500 across two different vendors
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-02-17 15:10:00',
      vendorName: 'Zenith Advisory Partners',
      invoiceNumber: 'ZAP-009',
      description: 'Market entry assessment tranche 1',
      amount: 132500,
      paymentReference: 'UTR202602711',
      department: 'Executive',
      approvedBy: 'CFO',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-02-17 15:28:00',
      vendorName: 'Nova Marketing Agency',
      invoiceNumber: 'NMA-26-15',
      description: 'Market entry campaign collateral tranche 1',
      amount: 132500,
      paymentReference: 'UTR202602712',
      department: 'Marketing',
      approvedBy: 'Marketing Head',
    },
    // Year-end entry with post-period reversal
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-03-30 19:55:00',
      vendorName: 'Omega Civil Contractors',
      invoiceNumber: 'OCC/FY26/88',
      description: 'Warehouse flooring & bay civil works',
      amount: 450000,
      paymentReference: 'UTR202603950',
      department: 'Facilities',
      approvedBy: 'VP Operations',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-03-31 23:04:19',
      vendorName: 'Omega Civil Contractors',
      invoiceNumber: 'OCC/FY26/92',
      description: 'Emergency boundary wall reinforcement',
      amount: 190000,
      paymentReference: 'UTR202603999',
      department: 'Facilities',
      approvedBy: 'Admin Manager',
    }
  );

  // 4. SPLIT TRANSACTIONS + FUZZY VENDOR VARIANT
  seeds.push(
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-02-09 10:15:00',
      vendorName: 'Orion Facilities Management',
      invoiceNumber: 'OFM-26-101',
      description: 'HVAC duct cleaning Phase 1',
      amount: 96000,
      paymentReference: 'UTR202602101',
      department: 'Facilities',
      approvedBy: 'Admin Manager',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-02-10 14:22:00',
      vendorName: 'Orion Facilities Management',
      invoiceNumber: 'OFM-26-102',
      description: 'HVAC duct cleaning Phase 2',
      amount: 98500,
      paymentReference: 'UTR202602102',
      department: 'Facilities',
      approvedBy: 'Admin Manager',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-02-11 16:40:00',
      vendorName: 'Orion Facilities Management',
      invoiceNumber: 'OFM-26-103',
      description: 'HVAC duct cleaning Phase 3',
      amount: 97200,
      paymentReference: 'UTR202602103',
      department: 'Facilities',
      approvedBy: 'Admin Manager',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-03-06 11:05:00',
      vendorName: 'Shree Ganesh Consultancy',
      invoiceNumber: 'SGC-041',
      description: 'Vendor onboarding verification Part A',
      amount: 48500,
      paymentReference: 'UTR202603041',
      department: 'Procurement',
      approvedBy: 'Procurement Lead',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-03-07 20:35:00',
      vendorName: 'Shree Ganesh Consultancy',
      invoiceNumber: 'SGC-042',
      description: 'Vendor onboarding verification Part B',
      amount: 49200,
      paymentReference: 'UTR202603042',
      department: 'Procurement',
      approvedBy: 'Procurement Lead',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-03-08 02:14:33',
      vendorName: 'Shree Ganesh Consultancy',
      invoiceNumber: 'SGC-043',
      description: 'Vendor onboarding verification Part C',
      amount: 47800,
      paymentReference: 'UTR202603043',
      department: 'Procurement',
      approvedBy: 'Procurement Lead',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-03-09 17:48:00',
      vendorName: 'Shri Ganesh Consultancies', // Disguised fuzzy vendor spelling!
      invoiceNumber: 'SGC-044',
      description: 'Special liaison & documentation charges',
      amount: 94000,
      paymentReference: 'UTR202603044',
      department: 'Procurement',
      approvedBy: 'Procurement Lead',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-03-27 15:12:00',
      vendorName: 'Shree Ganesh Consultancy',
      invoiceNumber: 'SGC-051',
      description: 'Compliance audit facilitation Stage 1',
      amount: 95000,
      paymentReference: 'UTR202603051',
      department: 'Procurement',
      approvedBy: 'Procurement Lead',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-03-30 18:40:00',
      vendorName: 'Shree Ganesh Consultancy',
      invoiceNumber: 'SGC-052',
      description: 'Compliance audit facilitation Stage 2',
      amount: 98000,
      paymentReference: 'UTR202603052',
      department: 'Procurement',
      approvedBy: 'Procurement Lead',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-01-22 14:15:00',
      vendorName: 'Crown Express Carriers',
      invoiceNumber: 'CEC-301',
      description: 'Express air freight consignment A',
      amount: 49500,
      paymentReference: 'UTR202601601',
      department: 'Supply Chain',
      approvedBy: 'Logistics Lead',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-01-23 16:05:00',
      vendorName: 'Crown Express Carriers',
      invoiceNumber: 'CEC-302',
      description: 'Express air freight consignment B',
      amount: 49800,
      paymentReference: 'UTR202601602',
      department: 'Supply Chain',
      approvedBy: 'Logistics Lead',
    },
    {
      transactionId: `TXN-${seq++}`,
      rawDate: '2026-01-25 11:30:00',
      vendorName: 'Crown Express Carriers',
      invoiceNumber: 'CEC-303',
      description: 'Weekend air charter surcharge',
      amount: 91500,
      paymentReference: 'UTR202601603',
      department: 'Supply Chain',
      approvedBy: 'Logistics Lead',
    }
  );

  // Credit / Reversal entry in early April reversing March 30 year-end entry
  const reversalSeeds: SeedEntry[] = [
    {
      transactionId: `CRN-${seq++}`,
      rawDate: '2026-04-02 10:05:00',
      vendorName: 'Omega Civil Contractors',
      invoiceNumber: 'OCC/CN/01',
      description: 'Reversal of FY26 year-end warehouse civil accrual',
      amount: -450000,
      paymentReference: 'REV202604002',
      department: 'Facilities',
      approvedBy: 'VP Operations',
    },
  ];

  const mapEntry = (entry: SeedEntry, idx: number): TransactionRecord => {
    const [dateIso, ts] = entry.rawDate.split(' ');
    return {
      rowIndex: idx + 1,
      transactionId: entry.transactionId,
      dateIso,
      timestamp: ts ?? null,
      rawDate: entry.rawDate,
      vendorName: entry.vendorName,
      normalizedVendor: normStr(entry.vendorName),
      invoiceNumber: entry.invoiceNumber,
      normalizedInvoice: normInv(entry.invoiceNumber),
      description: entry.description,
      amount: entry.amount,
      paymentReference: entry.paymentReference,
      department: entry.department,
      approvedBy: entry.approvedBy,
      extraFields: {
        Department: entry.department,
        'Approved By': entry.approvedBy,
      },
    };
  };

  return {
    transactions: seeds.map(mapEntry),
    creditReversals: reversalSeeds.map((e, i) => mapEntry(e, seeds.length + i)),
    masterRecords: getDemoMasterRecords(),
  };
}

export function getDemoLedgerTransactions(): TransactionRecord[] {
  return getDemoLedgerData().transactions;
}
