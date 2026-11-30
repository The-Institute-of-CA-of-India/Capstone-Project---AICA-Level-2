export type UserRole = 'owner' | 'accountant' | 'manager';

export interface UserProfile {
  id: string;
  name: string;
  email: string;
  role: UserRole;
  plantLocation: string;
}

export interface InvoiceItem {
  id: string;
  description: string;
  hsnCode: string;
  quantity: number;
  unit: 'KG' | 'PCS' | 'METERS' | 'BOX';
  rate: number;
  amount: number;
  gstRate: number;
}

export interface ScannedInvoice {
  id: string;
  supplierName: string;
  invoiceNumber: string;
  invoiceDate: string;
  gstin: string;
  subtotal: number;
  cgst: number;
  sgst: number;
  igst: number;
  totalAmount: number;
  currency: string;
  confidenceScore: number;
  status: 'pending_review' | 'approved' | 'flagged' | 'posted';
  lineItems: InvoiceItem[];
  createdAt: string;
  scannedBy: string;
  notes?: string;
}

export interface RawMaterialItem {
  id: string;
  sku: string;
  name: string;
  category: 'Combed Cotton Yarn' | 'Elastane / Spandex' | 'Rubber Thread' | 'Packaging & Labels' | 'Dyes & Chemicals';
  stockQuantity: number;
  unit: 'KG' | 'CONES' | 'ROLLS' | 'PCS';
  weightedAvgCostPerUnit: number;
  totalValue: number;
  reorderLevel: number;
  warehouseLocation: string; // e.g. "Wayanad Main Warehouse - Rack B4"
  supplier: string;
}

export interface FinishedGoodsItem {
  id: string;
  sku: string;
  name: string;
  styleCode: string;
  category: 'Bamboo Crew Socks' | 'Sport Ankle Socks' | 'Thermal Winter Socks' | 'School White Socks' | 'Compression Socks';
  size: 'S' | 'M' | 'L' | 'Free Size';
  color: string;
  stockPairs: number;
  unitCost: number;
  mrp: number;
  totalValuation: number;
}

export interface ProductionBatch {
  id: string;
  batchNumber: string;
  styleName: string;
  targetPairs: number;
  completedPairs: number;
  loomNumber: string; // e.g. "Lonati-04"
  operatorName: string;
  status: 'In Progress' | 'Completed' | 'Quality Check' | 'Packed';
  directMaterialCost: number;
  directLaborCost: number;
  overheadCost: number;
  totalCostPerPair: number;
  date: string;
}

export interface EmployeePayroll {
  id: string;
  employeeCode: string;
  name: string;
  department: 'Knitting Floor' | 'Linking & Toe Closing' | 'Quality Inspection' | 'Packaging & Dispatch' | 'Administration';
  daysPresent: number;
  overtimeHours: number;
  basicSalary: number;
  allowances: number;
  pfDeduction: number;
  esiDeduction: number;
  netPayable: number;
  status: 'Draft' | 'Approved' | 'Disbursed';
}

export interface OpeningBalanceEntry {
  id: string;
  ledgerName: string;
  groupType: 'Asset' | 'Liability' | 'Equity' | 'Income' | 'Expense';
  debitAmount: number;
  creditAmount: number;
  status: 'Pending Approval' | 'Approved' | 'Adjusted';
  verifiedBy?: string;
}

export interface FinancialStatementRow {
  particulars: string;
  amount: number;
  subCategory?: string;
  isHeader?: boolean;
  isTotal?: boolean;
}
