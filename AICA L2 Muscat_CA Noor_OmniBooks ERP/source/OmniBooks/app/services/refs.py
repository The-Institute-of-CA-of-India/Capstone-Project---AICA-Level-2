"""Human-readable reference, party and link for any ledger source document."""

LABELS = {
    "purchase_invoice": "Supplier invoice", "supplier_payment": "Supplier payment",
    "petty_cash_voucher": "Petty cash voucher", "petty_cash_topup": "Petty cash top-up", "payroll": "Payroll",
    "depreciation": "Depreciation", "pos_day": "POS day", "daily_sales": "Daily sales (manual)",
    "sales_invoice": "Tax invoice", "credit_note": "Credit note", "customer_receipt": "Customer receipt",
    "aggregator_statement": "Aggregator statement", "bank_line": "Bank entry", "cash_count": "Cash count",
    "manual_journal": "Manual journal", "vat_settlement": "VAT settlement",
}


def doc_ref(conn, source_type, source_id):
    out = dict(ref="", party="", vatin="", attachment="", label=LABELS.get(source_type, source_type))
    if source_id is None:
        return out
    q = conn.execute
    if source_type == "purchase_invoice":
        r = q("""SELECT p.supplier_inv_no, s.name, s.vatin, a.sha256, a.original_name FROM purchase_invoices p
                 JOIN suppliers s ON s.id=p.supplier_id LEFT JOIN attachments a ON a.id=p.attachment_id
                 WHERE p.id=?""", (source_id,)).fetchone()
        if r:
            out.update(ref=r["supplier_inv_no"], party=r["name"], vatin=r["vatin"] or "",
                       attachment=r["original_name"] or "")
    elif source_type == "petty_cash_voucher":
        r = q("""SELECT v.voucher_no, v.payee, v.supplier_vatin, a.original_name FROM petty_cash_vouchers v
                 LEFT JOIN attachments a ON a.id=v.attachment_id WHERE v.id=?""", (source_id,)).fetchone()
        if r:
            out.update(ref=r["voucher_no"], party=r["payee"], vatin=r["supplier_vatin"] or "",
                       attachment=r["original_name"] or "")
    elif source_type == "sales_invoice":
        r = q("""SELECT i.inv_no, c.name, c.vatin FROM sales_invoices i JOIN customers c ON c.id=i.customer_id
                 WHERE i.id=?""", (source_id,)).fetchone()
        if r:
            out.update(ref=r["inv_no"], party=r["name"], vatin=r["vatin"] or "")
    elif source_type == "credit_note":
        r = q("""SELECT n.cn_no, c.name, c.vatin FROM credit_notes n JOIN sales_invoices i ON i.id=n.invoice_id
                 JOIN customers c ON c.id=i.customer_id WHERE n.id=?""", (source_id,)).fetchone()
        if r:
            out.update(ref=r["cn_no"], party=r["name"], vatin=r["vatin"] or "")
    elif source_type == "pos_day":
        r = q("SELECT date, receipts, batch_id FROM pos_days WHERE id=?", (source_id,)).fetchone()
        if r:
            out.update(ref=f"POS {r['date']} ({r['receipts']} receipts)", party="Walk-in customers")
    elif source_type == "daily_sales":
        r = q("SELECT date FROM daily_sales WHERE id=?", (source_id,)).fetchone()
        if r:
            out.update(ref=f"Daily sales {r['date']}", party="Walk-in customers")
    elif source_type == "aggregator_statement":
        r = q("SELECT platform, period_from, period_to, platform_vatin FROM aggregator_statements WHERE id=?",
              (source_id,)).fetchone()
        if r:
            out.update(ref=f"{r['period_from']}..{r['period_to']}", party=r["platform"], vatin=r["platform_vatin"] or "")
    elif source_type == "supplier_payment":
        r = q("""SELECT p.reference, s.name FROM supplier_payments p JOIN suppliers s ON s.id=p.supplier_id
                 WHERE p.id=?""", (source_id,)).fetchone()
        if r:
            out.update(ref=r["reference"] or "", party=r["name"])
    elif source_type == "bank_line":
        r = q("SELECT description FROM bank_statement_lines WHERE id=?", (source_id,)).fetchone()
        if r:
            out.update(ref=r["description"])
    elif source_type == "payroll":
        r = q("SELECT month FROM payroll_journals WHERE id=?", (source_id,)).fetchone()
        if r:
            out.update(ref=f"Payroll {r['month']}")
    return out


DOC_TABLE = {
    "purchase_invoice": "purchase_invoices", "supplier_payment": "supplier_payments",
    "petty_cash_voucher": "petty_cash_vouchers", "petty_cash_topup": "petty_cash_topups",
    "payroll": "payroll_journals", "depreciation": "depreciation_runs", "pos_day": "pos_days",
    "daily_sales": "daily_sales", "sales_invoice": "sales_invoices", "credit_note": "credit_notes",
    "customer_receipt": "customer_receipts", "aggregator_statement": "aggregator_statements",
    "bank_line": "bank_statement_lines", "cash_count": "cash_counts", "vat_settlement": "vat_periods",
}
