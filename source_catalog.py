"""Dataset definitions and column aliases. Supporting registers are evidence-only."""
from collections import OrderedDict

CATALOG = OrderedDict()
def add(key, label, group, base, required=None, optional=None, module=None, head=None):
    CATALOG[key] = dict(label=label, group=group, base=base, required=required,
                        optional=optional, module=module, head=head, evidence_only=base=="evidence")

add("ledger","General ledger / combined transaction file","Ledger scrutiny","ledger")
for key,label,module in [
 ("purchase","Purchase ledger / purchase register","Purchase"),("sales","Sales ledger / sales register","Sales"),
 ("expense","Expense ledger (any individual expense head)","Expense"),("income","Other income ledger","Other Income"),
 ("fixed_asset","Fixed asset / capital expenditure ledger","Fixed Assets"),("inventory","Inventory transaction ledger","Inventory"),
 ("receivables","Receivables / debtors ledger","Receivables"),("payables","Payables / creditors ledger","Payables"),
 ("payroll","Payroll / salary ledger","Payroll"),("gst","GST ledger","GST"),("tds","TDS ledger","TDS"),
 ("journal","Journal vouchers / adjustments","Journal"),("loans","Loans / borrowings ledger","Loans"),
 ("other","Other / custom ledger head","Other")]:
    add("ledger_"+key,label,"Ledger scrutiny","ledger",module=module,head=module)
for key,head in [
 ("factory_maintenance","Factory maintenance"),("freight","Freight and logistics"),("professional","Professional fees"),
 ("security","Security and facility expenses"),("utilities","Power and utilities"),("travel","Travel and conveyance"),
 ("testing","Testing and calibration services"),("office","Office and administration"),
 ("jobwork","Job work / subcontracting"),("raw_material","Raw materials and consumables"),
 ("interest","Interest and finance costs"),("rent","Rent and lease expenses"),("insurance","Insurance"),
 ("repairs","Repairs and maintenance"),("employee_benefits","Employee welfare and benefits")]:
    add("expense_"+key,head+" ledger","Individual expense heads","ledger",module="Expense",head=head)
add("bank_book","Bank ledger / bank book","Bank, cash and assets","bank_book")
add("bank_statement","Bank statement","Bank, cash and assets","bank_statement")
add("cash","Cash book / petty cash (same cash pool)","Bank, cash and assets","cash")
add("assets","Fixed asset register","Bank, cash and assets","assets")
add("atr","Prior audit findings (ATR)","Follow-up","atr")
def evidence(key,label,group,required,optional):
    add(key,label,group,"evidence",required.split(),optional.split())
evidence("purchase_orders","Purchase orders (PO)","Procurement and sales evidence","po_number vendor_id","po_date vendor_name item_code description ordered_qty approved_unit_rate_INR approved_value_INR approval_status approved_by")
evidence("grn","Goods receipt notes (GRN)","Procurement and sales evidence","grn_number po_number","grn_date vendor_id item_code received_qty accepted_qty inspection_status")
evidence("vendor_master","Vendor master","Procurement and sales evidence","vendor_id vendor_name","gstin pan msme_class approval_status bank_account payment_terms_days")
evidence("customer_master","Customer master","Procurement and sales evidence","customer_id customer_name","gstin credit_limit_INR payment_terms_days")
evidence("settlement","Receipt / payment settlement register","Procurement and sales evidence","voucher date amount_INR","invoice account reference type")
evidence("receivables_ageing","Receivables ageing schedule","Procurement and sales evidence","invoice outstanding_INR","voucher customer_id invoice_date due_date gross_invoice_INR settled_INR")
evidence("payables_ageing","Payables ageing schedule","Procurement and sales evidence","invoice outstanding_INR","voucher vendor_id invoice_date due_date gross_invoice_INR settled_INR")
evidence("gst_input","GST input tax as per books","GST evidence","invoice supplier_gstin","date voucher supplier_id taxable_value_INR gst_amount_INR itc_claimed_demo_INR")
evidence("gstr2b","GSTR-2B invoice details","GST evidence","invoice supplier_gstin","date supplier_id taxable_value_INR gst_amount_INR return_period")
evidence("gstr1","GSTR-1 invoice details","GST evidence","invoice customer_gstin","return_period invoice_date taxable_value_INR output_gst_INR filing_reference")
evidence("gstr3b","GSTR-3B summary","GST evidence","return_period","reported_taxable_outward_INR reported_output_gst_INR reported_itc_INR net_tax_discharge_demo_INR filing_reference filing_status")
evidence("gst_totals","GST books / return control totals","GST evidence","period","book_sales_taxable_INR gstr1_filed_taxable_INR book_input_tax_INR gstr2b_reflected_tax_INR")
evidence("tds_books","TDS books / deduction register","TDS and payroll evidence","voucher date","deductee_id deductee pan transaction_nature amount_subject_to_tds_demo_INR expected_rate_demo_pct expected_tds_demo_INR actual_tds_booked_INR return_type quarter")
evidence("tds_26q","TDS return 26Q","TDS and payroll evidence","voucher pan","deductee_id quarter reported_base_INR reported_tds_INR challan_reference return_receipt")
evidence("tds_challan","TDS challans / payment tracker","TDS and payroll evidence","challan_reference","period tds_booked_INR tds_reported_INR deposit_amount_INR deposit_date training_target_date status")
evidence("tds_24q","TDS return 24Q","TDS and payroll evidence","employee_id pay_month","pan salary_INR tds_booked_INR tds_reported_INR return_type")
evidence("payroll_register","Payroll register / employee-wise schedule","TDS and payroll evidence","employee_id pay_month","date employee_name department bank_account gross_salary_INR other_deductions_INR tds_INR net_salary_INR attendance_days employment_status")
evidence("roc","ROC / Companies Act compliance tracker","Compliance and operation evidence","compliance","record_id reporting_period training_target_date actual_filing_date acknowledgement status_as_reported owner")
evidence("loan_schedule","Loan statement / repayment schedule","Compliance and operation evidence","loan_id date","bank_reference opening_principal_INR annual_rate_demo_pct contract_interest_demo_INR interest_charged_INR principal_repaid_INR instalment_debited_INR closing_principal_INR")
evidence("stock_count","Inventory book / physical stock count","Compliance and operation evidence","item_code","description opening_qty grn_receipt_qty issued_to_production_qty book_closing_qty physical_count_qty stock_count_date location unit_cost_demo_INR")
evidence("depreciation_book","Book depreciation schedule","Compliance and operation evidence","asset_id","description put_to_use cost useful_life residual_value location verification_status book_depreciation_Q1_INR")
evidence("cash_count","Physical cash denomination sheet","Compliance and operation evidence","verification_date denomination_INR","number_of_notes_or_coins value_INR verifier")
evidence("client_profile","Client profile / scope evidence","Compliance and operation evidence","client","entity industry location audit_start audit_end frequency financial_year review_as_of currency pan gstin cin scope")
evidence("compliance_other","Other compliance tracker (PF, ESI, licences, etc.)","Compliance and operation evidence","compliance","record_id reporting_period due_date actual_filing_date acknowledgement status owner remarks")
evidence("other_evidence","Other supporting register / custom evidence","Compliance and operation evidence","reference","date description party amount_INR status remarks")
ALIASES={
 "date":["transaction date","posting date","voucher date","invoice date","value date","booking date","entry date"],
 "voucher":["voucher no","voucher number","voucher id","document no","document number","entry no","transaction id"],
 "ledger":["ledger name","ledger head","account","account name","gl account","particulars","expense head"],
 "module":["audit module","category","ledger category"],
 "amount":["transaction amount","amount INR","signed amount","net amount","taxable value INR","taxable value","purchase amount","sales amount","expense amount","gross invoice INR","gross salary INR"],
 "debit":["debit amount","debit INR","dr amount","debit","withdrawal","withdrawals","withdrawal amount"],
 "credit":["credit amount","credit INR","cr amount","credit","deposit","deposits","deposit amount"],
 "party":["party name","supplier name","vendor name","customer name","deductee","employee name"],
 "invoice":["invoice no","invoice number","bill no","bill number","supplier invoice number"],
 "reference":["ref","reference no","reference number","cheque no","cheque number","utr","bank reference","transaction reference","po number","dispatch reference"],
 "narration":["description","remarks","transaction description","particulars"],
 "branch":["location","cost centre","cost center"],
 "due_date":["payment due date","due date"],
 "asset_id":["asset code","asset number","asset no"],
 "description":["asset name","item description","particulars","narration"],
 "put_to_use":["date put to use","put to use date","commissioning date"],
 "cost":["asset cost","original cost","capitalised cost","capitalized cost"],
 "useful_life":["useful life years","life years"],
 "residual_value":["salvage value","residual value INR"],
 "prior_id":["observation id","finding id","prior observation id"],
 "original_target":["original target date","target date","due date"],
 "revised_target":["revised target date","revised due date"],
 "agreed_action":["agreed corrective action","management action"],
 "owner":["responsible person","action owner"],"verification_status":["physical verification status"],
}
