// Writes the Excel files of the Test_Data folder. Run:  node make-testdata.mjs <folder>
// Every person, firm and number is fictional. The passwords belong only to the test staff.
import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import { writeXlsx } from './app/server/xlsx.js';
import { gstinCheckDigit } from './app/server/validate.js';

const folder = process.argv[2] ?? join(import.meta.dirname, 'Test_Data');
mkdirSync(folder, { recursive: true });
const save = (name, headings, rows) => writeFileSync(join(folder, name), writeXlsx([{ name: name.replace(/^\d_|\.xlsx$/g, ''),
  columns: headings.map((h) => { const [label, width, date] = [].concat(h); return { label, width: width ?? Math.max(14, label.length + 4), date }; }), rows }]));
const gstin = (state, pan) => { const first = `${state}${pan}1Z`; return first + gstinCheckDigit(first); };

save('1_Staff.xlsx', ['Code', ['Name', 24], ['User ID (email)', 30], ['Password', 22], ['Designation', 24], 'Role', ['Reports to', 24]], [
  ['T001', 'Test Manager Kavitha', 'manager@test.example', 'Test@Manager2026', 'Audit Manager', 'manager', ''],
  ['T002', 'Test Staff Raja', 'raja@test.example', 'Test@Raja2026', 'Senior Associate', 'staff', 'Test Manager Kavitha'],
  ['T003', 'Test Staff Priya', 'priya@test.example', 'Test@Priya2026', 'Article Assistant', 'staff', 'Test Manager Kavitha'],
]);

const M = 'Test Manager Kavitha', R = 'Test Staff Raja', P = 'Test Staff Priya';
const clients = [
  ['Kaveri Textiles Private Limited', 'Kaveri Textiles', 'Private Limited', 'ZZZCD0001Z', '33', 'Tamil Nadu', 'Coimbatore', R, 60000], ['Nilgiri Foods LLP', 'Nilgiri Foods', 'LLP', 'ZZZFD0002Z', '33', 'Tamil Nadu', 'Coonoor', P, 45000],
  ['Marina Logistics Private Limited', 'Marina Logistics', 'Private Limited', 'ZZZCD0003Z', '33', 'Tamil Nadu', 'Chennai', R, 75000], ['Sri Venba Traders', 'Venba Traders', 'Proprietorship', 'ZZZPD0004Z', '33', 'Tamil Nadu', 'Chennai', P, 24000],
  ['Hampi Craft Exports', 'Hampi Crafts', 'Partnership Firm', 'ZZZFD0005Z', '29', 'Karnataka', 'Bengaluru', R, 36000], ['Thiru S. Test Murugan', 'S. Murugan', 'Individual', 'ZZZPD0006Z', null, 'Tamil Nadu', 'Madurai', P, 5000],
];
save('2_Clients.xlsx', [['Legal name', 34], ['Trade name', 22], ['Entity type', 18], 'PAN', ['GSTIN', 20], ['Address', 40], 'State', ['Contact person', 18], ['Contact email', 28], ['Manager', 24], ['Staff', 20], 'Agreed fee'],
  clients.map(([legal, trade, type, pan, code, state, city, staff, fee], i) => [legal, trade, type, pan, code ? gstin(code, pan) : '', `${i + 1} Test Industrial Estate, ${city}`, state, 'Test Contact', `accounts${i + 1}@client.example`, M, staff, fee]));

save('3_Work.xlsx', [['Client', 20], ['Service', 26], ['Work', 36], ['Staff', 20], ['Reviewer', 24], 'Due in days', 'Priority', ['Status', 20]], [
  ['Kaveri Textiles', 'GSTR-1 preparation', 'GSTR-1 for last month', R, M, 5, 'High', 'Ready for Review'], ['Kaveri Textiles', 'GSTR-3B preparation', 'GSTR-3B for last month', R, M, 12, 'High', 'Not Started'],
  ['Kaveri Textiles', 'Monthly bookkeeping', 'Books for last month', R, M, -3, 'Normal', 'Completed'], ['Nilgiri Foods', 'GSTR-1 preparation', 'GSTR-1 for last month', P, M, 5, 'Normal', 'In Progress'],
  ['Nilgiri Foods', 'Income tax return', 'Income tax return', P, M, -6, 'Normal', 'Completed'], ['Marina Logistics', 'TDS quarterly statement', 'TDS statement for last quarter', R, M, -2, 'Urgent', 'In Progress'],
  ['Marina Logistics', 'Statutory audit', 'Statutory audit', R, M, 40, 'High', 'Waiting for Client'], ['Marina Logistics', 'Payroll processing', 'Payroll for last month', P, M, -4, 'Normal', 'Completed'],
  ['Venba Traders', 'Monthly bookkeeping', 'Books for last month', P, M, 8, 'Normal', 'Ready for Review'], ['Venba Traders', 'GSTR-3B preparation', 'GSTR-3B for last month', P, M, -5, 'Normal', 'Completed'],
  ['Hampi Crafts', 'Monthly bookkeeping', 'Books for last month', R, M, -8, 'Normal', 'Completed'], ['S. Murugan', 'Income tax return', 'Income tax return', P, M, 20, 'Low', 'Not Started'],
]);

const REGISTER = [['Register No', 16], ['Type', 11], ['Date', 13, true], ['Client', 30], ['Service Category', 26], ['Description', 40], ['Reference No', 20], ['Mode', 13], ['Staff In-charge', 22], ['Sent By', 22], ['Received By', 22], ['Due Date', 13, true], ['Status', 15], ['Remarks', 34]];
save('4_Register.xlsx', REGISTER, [
  ['', 'Inward', '2026-12-21', 'Kaveri Textiles', 'GST', 'Purchase invoices, Nov 2026', '', 'By hand', R, 'Client accountant', R, '', 'Received', 'Test entry'], ['', 'Inward', '2026-12-22', 'Nilgiri Foods', 'GST', 'GST notice copy', 'TEST-REF-01', 'Email', P, 'Client', P, '', 'Under Process', 'Test entry'],
  ['', 'Outward', '2026-12-22', 'Kaveri Textiles', 'GST', 'Signed GSTR-1 working', 'TEST-COURIER-02', 'Courier', R, R, 'Client accountant', '', 'Dispatched', 'Test entry'], ['', 'Inward', '2026-12-23', 'S. Murugan', 'Income Tax', 'Form 16 and bank statements', '', 'WhatsApp', P, 'Client', P, '', 'Received', 'Test entry'],
  ['', 'Outward', '2026-12-24', 'Marina Logistics', 'TDS / TCS', 'TDS challans', '', 'By hand', R, R, 'Client accountant', '', 'Acknowledged', 'Test entry'],
]);
save('Import_This_Register.xlsx', REGISTER, [
  ['', 'Inward', '2026-12-26', 'Venba Traders', 'GST', 'Sales bills for import test', '', 'By hand', P, 'Client', P, '', 'Received', 'Import test'], ['', 'Outward', '2026-12-26', 'Hampi Crafts', 'GST', 'GST working for import test', '', 'Email', R, R, 'Client', '', 'Dispatched', 'Import test'],
]);
save('5_Leads.xlsx', [['Prospect', 28], ['Contact person', 20], ['Email', 30], ['Service category', 24], 'Stage', 'Expected fee', 'Follow up in days', ['Lead source', 26]], [
  ['Palar Foods (test)', 'Test Contact', 'palar@prospect.example', 'GST', 'New', 25000, 2, 'Existing client referral'], ['Noyyal Textiles (test)', 'Test Contact', 'noyyal@prospect.example', 'Income Tax', 'Contacted', 40000, 5, 'Firm website'],
]);
save('6_Billing.xlsx', [['Client', 22], ['Work', 30], 'Fee', 'Stage', 'Received', ['Mode', 16], ['Reference', 22]], [
  ['Kaveri Textiles', 'Books for last month', 5000, 'Final', 'Full', 'UPI', 'TEST-UPI-01'], ['Nilgiri Foods', 'Income tax return', 12000, 'Final', '6000', 'Bank transfer', 'TEST-NEFT-02'],
  ['Hampi Crafts', 'Books for last month', 8000, 'Final', '', '', ''], ['Marina Logistics', 'Payroll for last month', 7500, 'Draft', '', '', ''],
]);
save('7_Expenses.xlsx', [['Category', 28], ['Paid to', 28], 'Amount', 'Mode'], [['Printing and stationery', 'Test Stationers', 1500, 'UPI'], ['Internet and telephone', 'Test Internet Services', 1180, 'Bank transfer']]);
console.log('Test data written to ' + folder);
