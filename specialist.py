"""Phase 2 deterministic cross-register checks. No statutory rates/deadlines inferred.
Amounts are compared in paise; ambiguous keys and incomplete inputs are reported.
"""
from collections import defaultdict
from decimal import Decimal
from datetime import date, timedelta
from calendar import monthrange


def run_specialist(project):
    from engine import finding, money, iso, asset_calc
    start,end=project['start'],project['end']
    datasets=project.get('datasets',{})
    findings=[]; coverage=[]
    criteria='Reconciliation of supplied registers / client-approved criteria; legal and accounting applicability requires CA verification.'
    def rows(k): return datasets.get(k,{}).get('rows',[])
    def val(r,k):
        s=r.get(k,'')
        if s is None or str(s).strip()=='': raise ValueError('Missing '+k)
        return money(s)
    def qty(r,k):
        s=r.get(k,'')
        if s is None or str(s).strip()=='': raise ValueError('Missing '+k)
        v=Decimal(str(s).replace(',',''))
        if not v.is_finite(): raise ValueError('Non-finite '+k)
        return v
    def key(r,fields):
        v=tuple(str(r.get(k,'')).strip().upper() for k in fields)
        if not all(v): raise ValueError('Missing key '+', '.join(fields))
        return v
    def f(rule,module,title,rs,condition,action,exposure=None,l=3,i=4):
        findings.append(finding('P2_'+rule,module,title,rs,condition,action,l,i,exposure,criteria))
    def date_rows(rs,field='date'):
        return [r for r in rs if start<=iso(r.get(field,''))<=end]
    def months(rs,field):
        # Partial month books must not be compared to full-month returns.
        a,b=date.fromisoformat(start),date.fromisoformat(end)
        if a.day!=1 or b.day!=monthrange(b.year,b.month)[1]: raise ValueError('Full calendar months required for monthly schedules')
        result=[]
        for r in rs:
            m=str(r.get(field,'')); d=date.fromisoformat(m+'-01')
            if start[:7]<=m<=end[:7]: result.append(r)
        return result
    def index(rs,fields):
        result=defaultdict(list)
        for r in rs: result[key(r,fields)].append(r)
        return result
    def compare(rule,module,left,right,fields,pairs):
        a,b=index(left,fields),index(right,fields)
        for k in sorted(set(a)|set(b)):
            x,y=a.get(k,[]),b.get(k,[]); label=' / '.join(k)
            if len(x)>1 or len(y)>1:
                f(rule+'_AMBIG',module,'Ambiguous reconciliation key',x+y,label+' appears multiple times; no arbitrary matching performed.','Resolve duplicates or aggregate approved line-level records before matching.'); continue
            if not x or not y:
                f(rule+'_MISSING',module,'Unmatched record: '+rule,x+y,label+' absent from '+('right-hand' if x else 'left-hand')+' register.','Verify source completeness, timing, amendments and supporting records.'); continue
            diffs=[(i,j,val(x[0],i)-val(y[0],j)) for i,j in pairs]
            if any(d for _,_,d in diffs):
                f(rule+'_DIFF',module,'Register amount mismatch: '+rule,x+y,label+': '+ '; '.join(f'{i} minus {j} = INR {d/100:,.2f}' for i,j,d in diffs if d),'Reconcile against original documents and approved adjustments.',abs(diffs[-1][2]) if diffs[-1][2] else None)
    def test(name,needed,fn):
        before=len(findings)
        missing=[k for k in needed if not rows(k)]
        if missing:
            coverage.append(dict(test=name,status='Not performed',detail='Missing/empty: '+', '.join(missing),findings=0)); return
        try:
            fn()
            rejected=sum(len(datasets[k].get('rejected',[])) for k in needed)
            coverage.append(dict(test=name,status='Partial' if rejected else 'Performed',detail=f'{rejected} rejected input rows; review scope' if rejected else 'Supplied records only; review required',findings=len(findings)-before))
        except (ValueError,ArithmeticError,TypeError,KeyError) as exc:
            del findings[before:]
            coverage.append(dict(test=name,status='Not performed',detail='Input mapping/validation: '+str(exc),findings=0))
    purchase=[r for r in rows('ledger') if r.get('module')=='Purchase']
    sales=[r for r in rows('ledger') if r.get('module')=='Sales']
    def procurement():
        if not purchase: raise ValueError('Purchase ledger absent')
        po=index(rows('purchase_orders'),['po_number','vendor_id','item_code']); gr=index(rows('grn'),['grn_number','po_number','vendor_id','item_code'])
        for r in date_rows(purchase):
            pk=key(r,['po_number','vendor_id','item_code']); gk=key(r,['grn_number','po_number','vendor_id','item_code'])
            p=po.get(pk,[]); g=gr.get(gk,[])
            if len(p)!=1: f('PO_MATCH','Purchase','PO missing or ambiguous',[r]+p,'PO '+pk[0]+' has '+str(len(p))+' matching rows.','Obtain approved PO and verify supplier/item/line mapping.')
            else:
                delta=val(r,'unit_rate_INR')-val(p[0],'approved_unit_rate_INR')
                if delta>0: f('PO_RATE','Purchase','Invoice rate exceeds PO rate',[r,p[0]],f'{pk[0]}: INR {delta/100:,.2f} per unit above PO.','Verify approved variation and invoice rates.',int(delta*qty(r,'quantity')))
                if qty(r,'quantity')>qty(p[0],'ordered_qty'): f('PO_QTY','Purchase','Invoice quantity exceeds PO',[r,p[0]],'Invoice quantity exceeds ordered quantity.','Verify amended purchase order and cumulative deliveries.')
            if len(g)!=1: f('GRN_MATCH','Purchase','GRN missing or ambiguous',[r]+g,'GRN '+gk[0]+' has '+str(len(g))+' matching rows.','Obtain accepted GRN and confirm receipt.')
            else:
                diff=qty(r,'quantity')-qty(g[0],'accepted_qty')
                if diff>0: f('GRN_QTY','Purchase','Invoice quantity exceeds accepted GRN',[r,g[0]],f'{gk[0]}: {diff} excess units.','Verify receipt and approved payment.',int(diff*val(r,'unit_rate_INR')))
    test('PO / GRN / invoice line matching',['ledger','purchase_orders','grn'],procurement)
    def approvals():
        for r in rows('purchase_orders'):
            if r.get('approval_status','').lower()!='approved' or not r.get('approved_by'):
                f('PO_APPROVAL','Purchase','PO approval evidence incomplete',[r],r['po_number']+' lacks recorded approval.','Obtain authorisation and verify approval limits.')
        for r in rows('grn'):
            if r.get('inspection_status','').lower()!='accepted': f('GRN_INSPECT','Purchase','GRN inspection not accepted',[r],r['grn_number']+' inspection status: '+r.get('inspection_status',''),'Verify acceptance before payment.')
    test('PO approval and GRN inspection (supplied schedules)',['purchase_orders','grn'],approvals)
    def shared(k,idfield,module):
        groups=defaultdict(list)
        for r in rows(k):
            acct=str(r.get('bank_account','')).strip().upper()
            if acct: groups[acct].append(r)
        for rs in groups.values():
            if len({r[idfield] for r in rs})>1: f('SHARED_'+k,module,'Shared bank account across distinct parties',rs,'Distinct IDs share a supplied bank account.','Verify genuine account ownership, approved mandates and duplicate master records.')
    test('Vendor shared bank accounts',['vendor_master'],lambda:shared('vendor_master','vendor_id','Purchase'))
    test('GST input books vs 2B',['gst_input','gstr2b'],lambda:compare('ITC_2B','GST',date_rows(rows('gst_input')),months(rows('gstr2b'),'return_period'),['supplier_gstin','invoice'],[('taxable_value_INR','taxable_value_INR'),('gst_amount_INR','gst_amount_INR')]))
    def outward():
        if not sales: raise ValueError('Sales ledger absent')
        if not project.get('sales_taxable_confirmed'): raise ValueError('Confirm sales ledger amount is taxable value (excluding GST) in Audit configuration')
        # Ledger amount is stored in paise; explicitly reconstruct INR for comparison.
        a=[{**r,'book_taxable_INR':str(Decimal(r['amount'])/100)} for r in date_rows(sales)]
        compare('SALES_GSTR1','GST',a,months(rows('gstr1'),'return_period'),['customer_gstin','invoice'],[('book_taxable_INR','taxable_value_INR'),('gst_amount_INR','output_gst_INR')])
    test('Sales books vs GSTR-1 (taxable amount basis required)',['ledger','gstr1'],outward)
    def totals(left,field,right_field,rule):
        a=index(months(rows(left),'return_period'),['return_period']); b=index(months(rows('gstr3b'),'return_period'),['return_period'])
        for k in sorted(set(a)|set(b)):
            x,y=a.get(k,[]),b.get(k,[])
            if not x or len(y)!=1: f(rule+'_MISSING','GST','Monthly reconciliation incomplete',x+y,k[0]+' missing detail or unique 3B summary.','Obtain full monthly returns.'); continue
            diff=sum(val(r,field) for r in x)-val(y[0],right_field)
            if diff: f(rule,'GST','Monthly GST amount difference',x+y,f'{k[0]}: detail minus 3B = INR {diff/100:,.2f}.','Reconcile timing, amendments, reversals and eligibility; difference alone is not a statutory default.',abs(diff))
    test('GSTR-1 vs 3B output tax',['gstr1','gstr3b'],lambda:totals('gstr1','output_gst_INR','reported_output_gst_INR','GSTR1_3B'))
    test('2B vs 3B ITC (indicative)',['gstr2b','gstr3b'],lambda:totals('gstr2b','gst_amount_INR','reported_itc_INR','ITC_3B'))
    def tds_policy():
        for r in date_rows(rows('tds_books')):
            diff=val(r,'expected_tds_demo_INR')-val(r,'actual_tds_booked_INR')
            if diff: f('TDS_POLICY','TDS','Booked deduction differs from supplied expected amount',[r],f'{r["voucher"]}: expected minus booked INR {diff/100:,.2f}.','Verify statutory applicability and independently approved rate/threshold; supplied expected amount is not law.',abs(diff))
    test('TDS supplied expected deduction vs books',['tds_books'],tds_policy)
    def tds_filing():
        a,b=date.fromisoformat(start),date.fromisoformat(end)
        if a.day!=1 or a.month not in (1,4,7,10) or b.month not in (3,6,9,12) or b.day!=monthrange(b.year,b.month)[1]: raise ValueError('Complete financial quarters required for 26Q comparison')
        quarters=set(); cur=a
        while cur<=b:
            fy=cur.year if cur.month>=4 else cur.year-1
            q=((cur.month-4)%12)//3+1
            quarters.add(f'Q{q} FY {fy}-{(fy+1)%100:02d}')
            month=cur.month+3; cur=date(cur.year+(month>12),(month-1)%12+1,1)
        books=date_rows(rows('tds_books'))
        if any(r.get('quarter') not in quarters for r in books): raise ValueError('Map quarter in Q1 FY 2026-27 format, consistent with dates')
        filing=[r for r in rows('tds_26q') if r.get('quarter') in quarters]
        if rows('tds_26q') and not filing: raise ValueError('No 26Q filing records labelled for selected quarters; verify scope and labels')
        compare('TDS_26Q','TDS',books,filing,['voucher','pan','quarter'],[('amount_subject_to_tds_demo_INR','reported_base_INR'),('actual_tds_booked_INR','reported_tds_INR')])
    test('TDS books vs 26Q',['tds_books','tds_26q'],tds_filing)
    def challans():
        for r in months(rows('tds_challan'),'period'):
            diff=val(r,'tds_reported_INR')-val(r,'deposit_amount_INR')
            if diff: f('TDS_CHALLAN','TDS','Challan deposit differs from supplied reported amount',[r],f'{r["challan_reference"]}: reported minus deposit INR {diff/100:,.2f}.','Reconcile original challans, allocations and filing records.',abs(diff))
            if r.get('training_target_date') and r.get('deposit_date') and iso(r['deposit_date'])>iso(r['training_target_date']): f('TDS_TARGET','TDS','Deposit after supplied target',[r],'Payment after supplied training/client target date.','Verify actual statutory due date and applicability.')
    test('TDS challan schedule checks',['tds_challan'],challans)
    test('Payroll vs 24Q TDS',['payroll_register','tds_24q'],lambda:compare('PAYROLL_24Q','Payroll',months(rows('payroll_register'),'pay_month'),months(rows('tds_24q'),'pay_month'),['employee_id','pay_month'],[('gross_salary_INR','salary_INR'),('tds_INR','tds_reported_INR')]))
    def payroll():
        shared('payroll_register','employee_id','Payroll')
        for r in months(rows('payroll_register'),'pay_month'):
            if qty(r,'attendance_days')==0 and val(r,'gross_salary_INR')>0: f('PAYROLL_ATTEND','Payroll','Salary with zero recorded attendance',[r],r['employee_id']+' '+r['pay_month']+' has zero attendance and positive salary.','Check leave, deputation, attendance and employment records.')
            diff=val(r,'gross_salary_INR')-val(r,'other_deductions_INR')-val(r,'tds_INR')-val(r,'net_salary_INR')
            if diff: f('PAYROLL_NET','Payroll','Net salary arithmetic difference',[r],f'Calculated minus recorded net INR {diff/100:,.2f}.','Verify deductions and salary register.',abs(diff))
    test('Payroll account, attendance and arithmetic',['payroll_register'],payroll)
    def roc():
        asof=iso(project.get('review_as_of') or end)
        for r in rows('roc'):
            due=iso(r['training_target_date']); actual=iso(r['actual_filing_date']) if r.get('actual_filing_date') else None
            if actual and actual>asof: actual=None
            if actual and actual>due: f('ROC_LATE','ROC','Filing after supplied target',[r],r['compliance']+f': {(date.fromisoformat(actual)-date.fromisoformat(due)).days} days after target.','Verify actual statutory applicability, extensions and filing evidence.')
            elif not actual and due<asof and str(r.get('status_as_reported','')).lower() not in ('complete','completed'): f('ROC_OPEN','ROC','Compliance target overdue',[r],r['compliance']+' not evidenced as filed by '+asof+'.','Obtain acknowledgement and independently verify legal deadline.')
            if str(r.get('status_as_reported','')).lower() in ('complete','completed','filed') and not r.get('acknowledgement'): f('ROC_EVIDENCE','ROC','Completion claimed without acknowledgement',[r],r['compliance']+' has no recorded acknowledgement.','Obtain filing receipt, minutes or other appropriate evidence.')
    test('ROC supplied compliance tracker (review date: '+str(project.get('review_as_of') or end)+')',['roc'],roc)
    def loan():
        for r in date_rows(rows('loan_schedule')):
            for rule,diff in [('INTEREST',val(r,'interest_charged_INR')-val(r,'contract_interest_demo_INR')),('PRINCIPAL',val(r,'opening_principal_INR')-val(r,'principal_repaid_INR')-val(r,'closing_principal_INR')),('INSTALMENT',val(r,'principal_repaid_INR')+val(r,'interest_charged_INR')-val(r,'instalment_debited_INR'))]:
                if diff: f('LOAN_'+rule,'Loans','Loan '+rule.lower()+' difference',[r],f'{r["loan_id"]} {r["date"]}: difference INR {diff/100:,.2f}.','Verify sanction terms, lender statement and repayment allocation.',abs(diff))
    test('Loan supplied interest benchmark and roll-forward',['loan_schedule'],loan)
    def inventory():
        for r in date_rows(rows('stock_count'),'stock_count_date'):
            book=qty(r,'book_closing_qty'); physical=qty(r,'physical_count_qty'); roll=qty(r,'opening_qty')+qty(r,'grn_receipt_qty')-qty(r,'issued_to_production_qty')
            if book<0: f('STOCK_NEG','Inventory','Negative book stock',[r],r['item_code']+f': {book} units.','Verify stock movement and cut-off.')
            if book!=physical: f('STOCK_COUNT','Inventory','Book vs physical stock difference',[r],r['item_code']+f': book minus count {book-physical} units.','Obtain signed count evidence, recount and verify valuation.',int(abs(book-physical)*val(r,'unit_cost_demo_INR')))
            if roll!=book: f('STOCK_ROLL','Inventory','Stock roll-forward mismatch',[r],r['item_code']+f': calculated minus book {roll-book} units.','Reconcile movements and adjustments.')
    test('Inventory movement and count',['stock_count'],inventory)
    def depreciation():
        a=index(rows('assets'),['asset_id']); b=index(rows('depreciation_book'),['asset_id'])
        if not (start.endswith('-04-01') and end==start[:4]+'-06-30'): raise ValueError('Book depreciation column is Q1; select April–June period')
        for k,x in a.items():
            y=b.get(k,[])
            if len(x)!=1 or len(y)!=1: f('DEP_MATCH','Fixed Assets','Depreciation schedule missing or ambiguous',x+y,k[0]+' lacks unique asset and schedule match.','Reconcile asset IDs.'); continue
            diff=val(y[0],'book_depreciation_Q1_INR')-money(asset_calc(x[0],start,end)['period_depreciation'])
            if abs(diff)>1: f('DEP_BOOK','Fixed Assets','Book depreciation differs from illustrative SLM',x+y,k[0]+f': book minus recomputed INR {diff/100:,.2f}.','Verify approved useful life, residual value, method and dates.',abs(diff))
    test('Q1 book depreciation vs illustrative SLM',['assets','depreciation_book'],depreciation)
    def ageing(k,module):
        for r in rows(k):
            due=iso(r.get('due_date','')); balance=val(r,'outstanding_INR')
            if due<end and balance>0: f('AGE_'+k,module,'Outstanding balance past due',[r],r['invoice']+f': {(date.fromisoformat(end)-date.fromisoformat(due)).days} days past due; INR {balance/100:,.2f} outstanding.','Verify ageing as of period end, settlements, confirmations and recoverability/payment terms.',None,2,3)
    test('Receivable ageing',['receivables_ageing'],lambda:ageing('receivables_ageing','Receivables'))
    test('Payable ageing',['payables_ageing'],lambda:ageing('payables_ageing','Payables'))
    return findings,coverage
