"""Focused Schedule III disclosure reviewer; run in IDLE or with --self-test."""
import sys, re, subprocess, importlib.util, threading, queue, tempfile
from pathlib import Path
from datetime import date
if importlib.util.find_spec('openpyxl') is None:
    if getattr(sys,'frozen',False): raise RuntimeError('openpyxl missing')
    subprocess.check_call([sys.executable,'-m','pip','install','openpyxl'])
import openpyxl as x
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.comments import Comment
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.table import Table, TableStyleInfo
TITLE='FINANCIAL STATEMENT COMPLIANCE BY AT'
SOURCE='https://wm.incometaxindia.gov.in/w/schedule-iii'
def norm(s): return re.sub(r'[^a-z0-9]+',' ',str(s).lower()).strip()
def review(path, division, fy):
    w=x.load_workbook(path,keep_vba=str(path).lower().endswith('.xlsm'))
    rows=[]
    for s in w:
        if re.search(r'\b(tb|trial balance|ledger|workings|tax computation)\b',norm(s.title)): continue
        grouped={}
        for c in s._cells.values():
            if c.value is not None: grouped.setdefault(c.row,[]).append(c)
        for r,cells in sorted(grouped.items()):
            cells.sort(key=lambda c:c.column)
            strings=[c for c in cells if isinstance(c.value,str) and c.data_type=='s']
            if strings: rows.append((s.title,r,strings[0].coordinate,' | '.join(c.value for c in strings),any(isinstance(c.value,(int,float)) and c.value!=0 or c.data_type=='f' for c in cells)))
    findings=[]
    def add(row,topic,issue,action,ref,kind='Potential omission'):
        findings.append((row[0],row[2],topic,kind,row[3],issue,action,f'Division {division} — {ref}'))
    def matches(p): return [r for r in rows if re.search(p,norm(r[3]))]
    def section(row,span=16): return ' '.join(norm(r[3]) for r in rows if r[0]==row[0] and row[1]<=r[1]<=row[1]+span)
    def missing(anchor,topic,pattern,action,ref):
        if anchor and not matches(pattern): add(anchor[0],topic,'Relevant balance is presented, but the specified disclosure could not be located in financial statement text.',action,ref)
    if int(fy[:4])<2021: return findings, 'Selected year predates the supported 2021 amendment rules.'
    if division=='III': return findings,'Division III requires a separate NBFC rule set; not supported by this release.'
    capital=[r for r in matches(r'\b(equity share capital|share capital)\b') if r[4]]
    missing(capital,'Promoter shareholding',r'promoter.{0,40}(share|holding)|shares held by promoters','Provide class-wise promoter name, shares held, percentage holding and percentage change during the year.','Part I, Share Capital')
    for r in matches(r'promoter.{0,40}(shareholding|share holding)|shares held by promoters'):
        t=section(r)
        if not re.search(r'change|variation',t): add(r,'Promoter shareholding','Promoter table does not visibly include percentage change during the year.','Add percentage change column using verified opening and closing holdings.','Part I, Share Capital','Incomplete disclosure')
    for name,pat,age,action in [('Trade receivables',r'\btrade receivables\b',r'(receivables.{0,50}(ageing|aging)|(ageing|aging).{0,50}receivables)', 'Provide ageing by due date (transaction date if no due date), prescribed time buckets, disputed/undisputed and applicable credit quality categories; show unbilled dues separately.'),('Trade payables',r'\btrade payables\b',r'(payables.{0,50}(ageing|aging)|(ageing|aging).{0,50}payables)','Provide ageing by due date (transaction date if no due date), MSME/others and disputed categories, prescribed time buckets and separate unbilled dues.')]:
        anchors=[r for r in matches(pat) if r[4]]
        # Recognise alternative headings and ageing tables without an explicit ageing title.
        tables=matches(age)
        if not tables:
            tables=[r for r in matches(pat) if re.search(r'1\s*2 years|1 to 2 years|one to two years',section(r)) and re.search(r'disputed|undisputed',section(r))]
        if anchors and not tables: add(anchors[0],name+' ageing','Ageing disclosure could not be located; verify that it is not presented under an alternative heading.',action,'Part I, '+name)
        for r in tables:
            t=section(r)
            if not re.search(r'disputed',t): add(r,name+' ageing','Ageing table has no visible disputed balance category.',action,'Part I, '+name,'Incomplete disclosure')
    for r in matches(r'\btrade payables\b'):
        if not r[4] or re.search(r'ageing|aging',norm(r[3])): continue
        t=section(r,8)
        if not re.search(r'micro.{0,25}small|msme|mse\b',t) and not matches(r'micro.{0,25}small|msme|mse\b'):
            add(r,'Trade payables classification','Separate micro and small enterprise dues and other creditor dues could not be located.','Present separate amounts for micro and small enterprises and other creditors, using verified creditor classification.','Part I, Trade Payables'); break
    missing([r for r in matches(r'capital work in progress|\bcwip\b') if r[4]],'CWIP ageing',r'cwip.{0,40}(ageing|aging)|capital work in progress.{0,40}(ageing|aging)|ageing.{0,40}cwip','Provide ageing by projects in progress and temporarily suspended; completion schedule for overdue or cost-overrun projects where applicable.','Part I, Additional Regulatory Information')
    for r in matches(r'\bfinancial ratios\b|\banalytical ratios\b'):
        t=section(r,30)
        if not re.search(r'numerator|denominator|components|formula|basis of calculation|basis of computation',t): add(r,'Financial ratios','Calculation components are not visible in the ratio disclosure.','Disclose numerator and denominator components for applicable ratios and explanations for changes exceeding 25%.','Part I, Additional Regulatory Information','Incomplete disclosure')
    # Conditional regulatory disclosures: absence is not proof of non-compliance.
    anchor=next((r for r in rows if re.search(r'additional disclosures|other disclosures',norm(r[3]))),rows[0] if rows else None)
    regulatory=[
      ('Benami property',r'benami','Whether proceedings have been initiated or are pending for holding benami property is not stated.','Confirm applicability. If proceedings exist, disclose property details, amount, beneficiaries, nature/status of proceedings and related accounting details; otherwise a verified negative statement may be added.'),
      ('Registration of charges',r'(registration|satisfaction|registered).{0,45}charges|charges.{0,45}(registration|satisfaction|registered)','No disclosure concerning charges or satisfaction beyond the statutory registration period was located.','Confirm with ROC records; disclose details and reasons for delay where applicable.'),
      ('Crypto or virtual currency',r'crypto|virtual currency','No information on trading or investment in crypto or virtual currency was located.','Confirm applicability; if applicable disclose profit/loss, holdings and deposits or advances received for trading.'),
      ('CSR',r'corporate social responsibility|\bcsr\b','CSR applicability and related disclosures could not be established.','Confirm section 135 applicability; where covered disclose required expenditure, actual expenditure, shortfall, reasons and related prescribed details.')]
    if anchor:
        for topic,pat,issue,action in regulatory:
            if not matches(pat): add(anchor,topic,issue,action,'Part I, Additional Regulatory Information','Applicability confirmation')
    cc=matches(r'cash credit|cash credit facility|\bcc account\b')
    if cc:
        r=cc[0]
        if not matches(r'(cash credit.{0,90}(repay|interest rate|terms)|(?:interest rate|repayment terms|repayable on demand).{0,90}cash credit)'):
            add(r,'Cash credit borrowing','Cash credit security is described, but repayment terms are not identifiable.','State actual repayment terms, including repayable on demand if confirmed; describe security and any guarantees/defaults where applicable. Do not invent sanction terms.','Part I, Short-term borrowings','Potential incomplete disclosure')
        if not matches(r'quarterly.{0,100}(agree|agreement|reconcil|difference|discrepanc)'):
            add(r,'Bank quarterly returns','Agreement of quarterly returns with books is not stated.','For borrowings secured by current assets, disclose whether quarterly returns agree with books; if not, provide reconciliation and reasons for material discrepancies.','Part I, Additional Regulatory Information','Potential omission')
    # Test distinct categories in the actual ageing table, not unrelated nearby text.
    for r in matches(r'trade receivables ageing|trade receivables aging'):
        t=section(r,7)
        if not re.search(r'unbilled',t): add(r,'Unbilled trade receivables','Unbilled dues are not separately identified in this ageing schedule.','Confirm whether unbilled dues exist; if so disclose separately.','Part I, Trade receivables','Applicability confirmation')
    # Shareholding percentage threshold is distinct from promoter disclosure.
    if capital and not matches(r'(more than|exceeding|above|over).{0,15}(5|five).{0,15}(percent|per cent|holding)|shareholders holding.{0,20}5'):
        add(capital[0],'Shareholders holding more than 5%','The prescribed threshold-based shareholder disclosure is not explicitly identifiable.','Disclose names and number of shares held by each shareholder holding more than 5% of each class; existing shareholding table may be relabelled if it already contains the required information.','Part I, Share capital','Potential incomplete disclosure')
    # Section-aware checks: isolate numbered notes instead of accepting workbook-wide keywords.
    if division=='I':
        notes={}; current=None
        for r in rows:
            m=re.match(r'^\s*(\d+)\s+(.+)',r[3])
            if m and not r[4]:
                current=(r[0],m.group(1)); notes[current]=[r]
            elif current and current[0]==r[0]: notes[current].append(r)
            else: current=None
        def note(p):
            return next((v for v in notes.values() if re.search(p,norm(v[0][3]))),[])
        def text(rs): return ' '.join(norm(r[3]) for r in rs)
        def check(rs,topic,pattern,issue,action,ref,kind='Incomplete disclosure'):
            if rs and not re.search(pattern,text(rs)): add(rs[0],topic,issue,action,ref,kind)
        for sh in w:
            rr=[r for r in rows if r[0]==sh.title]; t=text(rr)
            if not rr: continue
            if 'equity and liabilities' in t and 'share capital' in t and 'total' in t:
                for label,pat,action in [('Shareholders funds',r'^shareholders funds$','Group share capital and reserves under Shareholders’ funds.'),('Non-current liabilities',r'^non current liabilities$','Group long-term liabilities under Non-current liabilities.'),('Current liabilities',r'^current liabilities$','Group short-term liabilities under Current liabilities.'),('Non-current assets',r'^non current assets$','Group long-term assets under Non-current assets.'),('Current assets',r'^current assets$','Group short-term assets under Current assets.')]:
                    if not any(re.search(pat,norm(r[3])) for r in rr): add(rr[0],label,'Separate prescribed classification heading not located on the balance sheet.',action,'Part I, Balance Sheet','Presentation deficiency')
                if 'intangible assets' in t and not any(re.search(r'property plant and equipment and intangible assets',norm(r[3])) for r in rr): add(rr[0],'PPE parent heading','PPE and intangible assets appear without the combined parent heading.','Present the applicable asset subheads under the prescribed parent classification.','Part I, Balance Sheet','Presentation deficiency')
                for r in rr:
                    if re.search(r'^trade payables (msme|others)$',norm(r[3])): add(r,'Trade payable terminology','Abbreviated category does not explicitly identify micro and small enterprises versus other creditors.','Use outstanding dues of micro and small enterprises / creditors other than micro and small enterprises, as applicable.','Part I, Trade payables','Presentation deficiency')
            if 'profit before tax' in t and 'current tax' in t and 'deferred tax' in t:
                if not any(norm(r[3])=='tax expense' for r in rr): add(next(r for r in rr if norm(r[3])=='current tax'),'Tax expense heading','Current and deferred tax lack a visible parent heading.','Group current and deferred tax under Tax expense.','Part II, Statement of Profit and Loss','Presentation deficiency')
                for r in rr:
                    if 'diluted eps' in norm(r[3]):
                        n=note(r'earnings per share'); c=sh.cell(r[1],2)
                        if n and isinstance(c.value,int) and str(c.value)!=re.match(r'\d+',n[0][3]).group(): add(r,'EPS note reference',f'Note {c.value} does not match the earnings per share note.','Refer to Note '+re.match(r'\d+',n[0][3]).group()+'.','General instructions 3(ii)','Cross-disclosure inconsistency')
        check(note(r'non current investments'),'Investment particulars',r'investee|name of|limited|\bltd\b','Investment note lacks identifiable investee names.','Provide investee names, nature and extent of holdings and applicable investment classification.','Part I, Non-current investments')
        for label in ['long term loans and advances','short term loans and advances']:
            check(note(label),label.title(),r'considered good|doubtful','Security and recoverability categories are not visible.','Classify as secured good, unsecured good or doubtful as applicable.','Part I, Loans and advances')
        check(note(r'revenue from operations'),'Revenue categories',r'sale of products|sale of goods|sale of services|other operating revenue','Revenue note does not identify prescribed revenue categories.','Identify product sales, service sales and other operating revenue as applicable.','Part II, Revenue from operations')
        for r in matches(r'^scrap sales'):
            add(r,'Scrap revenue','Scrap sales may arise from ordinary manufacturing operations.','Assess whether scrap sales belong in other operating revenue rather than other income.','Part II, Revenue from operations','Applicability confirmation')
        for r in matches(r'loans? to promoters|loans? or advances.{0,60}promoters'):
            t=norm(r[3]); absent=[v for v in ['directors','related parties','repayment'] if v not in t];
            if not re.search(r'key managerial|\bkmp\b',t): absent.append('KMP')
            if not re.search(r'without.{0,40}(terms|period)',t): absent.append('unspecified repayment terms')
            if absent: add(r,'Loans to specified persons','Declaration omits: '+', '.join(absent)+'.','Cover promoters, directors, KMP and related parties, jointly or individually, and demand loans or loans without specified terms/period. Confirm facts before revising.','Part I, Additional Regulatory Information')
        for r in matches(r'funds.{0,50}(intermediaries|funding party)'):
            t=norm(r[3]); absent=[v for v in ['invest','guarantee','security'] if v not in t]
            if absent: add(r,'Ultimate beneficiary declaration','Declaration does not expressly cover '+', '.join(absent)+'.','Extend the declaration to relevant lending, investment, guarantee and security arrangements; confirm facts.','Part I, Additional Regulatory Information')
        for r in matches(r'principal is repayable|principal repayable'):
            if not re.search(r'\d+\s*(years|months|instalments)|maturity|tenure',norm(r[3])): add(r,'Term loan repayment','Frequency is given but tenure or repayment schedule is not evident.','Provide actual repayment terms including tenure or schedule.','Part I, Long-term borrowings','Potential incomplete disclosure')
        for topic,pat,action in [('Borrowing guarantees',r'guaranteed by|guarantees by directors','Disclose aggregate guaranteed borrowings where applicable.'),('Borrowing defaults',r'default.{0,40}(principal|interest|repayment)|no defaults','Disclose amount and period of continuing default where applicable.'),('Specific purpose borrowing',r'borrow.{0,60}(specific purpose|utilised|utilized)','Confirm end use; disclose diversion of specific-purpose borrowings where applicable.')]:
            if cc and not matches(pat): add(cc[0],topic,'Relevant disclosure not located; applicability is not established.',action,'Part I, Borrowings','Applicability confirmation')
        for r in matches(r'^msme interest paid under section 16'):
            add(r,'MSME disclosure wording','Interest paid line does not identify associated payments beyond the appointed day.','Include the substance of section 22(iii), including payments beyond the appointed day.','Part I, Trade payables; MSMED Act section 22','Incomplete disclosure')
        for r in matches(r'trade (receivables|payables) ageing'):
            if not re.search(r'due date|transaction date',section(r,8)): add(r,'Ageing basis','Basis of ageing is not explicitly stated in the table.','Confirm ageing from due date or transaction date when no due date exists; clarify basis if necessary.','Part I, Ageing schedules','Applicability confirmation')
        for r in matches(r'^unsecured considered good$'):
            vals=[c.value for c in w[r[0]][r[1]] if isinstance(c.value,(int,float))]
            good=matches(r'^undisputed considered good$'); doubtful=matches(r'^undisputed considered doubtful$')
            for i,(g,b) in enumerate(zip(good,doubtful)):
                gv=[c.value for c in w[g[0]][g[1]] if isinstance(c.value,(int,float))]; bv=[c.value for c in w[b[0]][b[1]] if isinstance(c.value,(int,float))]
                if i<len(vals) and gv and bv and bv[-1]>0 and abs(vals[i]-gv[-1]-bv[-1])<0.00001: add(r,'Receivable quality classification',f'Period {i+1}: note shows good {vals[i]}, ageing shows good {gv[-1]} and doubtful {bv[-1]}.','Reconcile gross good and doubtful categories before allowance; verify disputed balances.','Part I, Trade receivables','Cross-disclosure inconsistency')
    # Additional disclosure consistency checks (Division I only).
    if division=='I':
        cached=x.load_workbook(path,data_only=True)
        def numbers(r):
            return [c.value for c in cached[r[0]][r[1]] if isinstance(c.value,(int,float)) and not isinstance(c.value,bool)]
        def compare(a,b,topic,ref):
            if len(a)==1 and b:
                av=numbers(a[0]); bv=[numbers(r) for r in b]
                if len(av)==2 and all(len(v)==2 for v in bv):
                    for i in range(2):
                        total=sum(v[i] for v in bv)
                        if abs(av[i]-total)>0.00001:
                            add(a[0],topic,f'{["Current","Previous"][i]} year: disclosed {av[i]:g}; comparison {total:g}; difference {av[i]-total:g} (workbook units). Sources: '+', '.join(r[0]+'!'+r[2] for r in b),'Reconcile the amounts and explain legitimate differences; correct only after verification.',ref,'Cross-disclosure inconsistency')
        compare(matches(r'^related party director remuneration$'),matches(r'^remuneration (?!payable|expense|to directors).+'),'Director remuneration reconciliation','Related party disclosure — AS 18; Schedule III general instructions')
        compare(matches(r'^foreign currency earnings$'),matches(r'^export sales$'),'Export earnings reconciliation','Part II, foreign currency earnings disclosure')
        for r in matches(r'opening gross.*additions.*closing gross'):
            t=norm(r[3]); prior=str(int(fy[:4])); current=str(int(fy[:4])+1)
            if re.search(r'net '+prior+r'\b',t) and re.search(r'net '+current+r'\b',t):
                other=[z for z in matches(r'opening gross.*additions.*closing gross') if z!=r]
                if not other:
                    add(r,'Comparative PPE movement','Previous year net carrying amount is shown, but a separate comparative movement reconciliation was not located.','Review comparative reconciliation requirements and provide prior-year gross and net movement where applicable.','Part I, PPE; general comparative instructions','Potential incomplete disclosure')
                    if any(z[0]==r[0] for z in matches(r'^software$|^intangible assets$')):
                        add(r,'Comparative intangible movement','Prior-year intangible movement reconciliation not located.','Provide comparative movement where applicable; confirm reporting requirements.','Part I, intangible assets; general comparative instructions','Potential incomplete disclosure')
        for r in matches(r'^trade payables ageing'):
            hdr=next((z for z in rows if z[0]==r[0] and r[1]<z[1]<=r[1]+3 and '1 2 years' in norm(z[3])),None)
            if not hdr: continue
            cols=[c.column for c in w[hdr[0]][hdr[1]] if re.search(r'\b1 (?:to )?2 years\b',norm(c.value))]
            if not cols: continue
            for z in rows:
                if z[0]!=r[0] or not hdr[1]<z[1]<=hdr[1]+5 or not re.search(r'^msme$|^micro and small enterprises$',norm(z[3])): continue
                v=cached[z[0]].cell(z[1],cols[0]).value
                interest=matches(r'^msme interest outstanding$')
                if isinstance(v,(int,float)) and v>0 and len(interest)==1 and numbers(interest[0])==[0,0]:
                    add(z,'MSME overdue interest',f'Ageing shows {v:g} in 1–2 years, while interest outstanding is nil in both periods.','Verify supplier eligibility, appointed day, actual payment dates and statutory interest; recognise and disclose amounts if required.','Part I, trade payables; MSMED Act sections 15–16 and 22','Cross-disclosure inconsistency')
        ms=matches(r'\bmsme\b|micro and small enterprises')
        if ms:
            text=' '.join(norm(r[3]) for r in ms)
            checks=[('principal and interest remaining unpaid',r'principal.*outstanding.*interest.*outstanding'),('interest paid with payments beyond appointed day',r'interest paid.*beyond.*appointed day|beyond appointed day.*interest paid'),('interest due for delay without statutory interest',r'interest due.*delay.*without'),('interest accrued and remaining unpaid at year end',r'interest accrued.*(unpaid|outstanding)'),('further interest until actually paid',r'further interest.*(actually paid|date.*paid)')]
            absent=[name for name,pat in checks if not re.search(pat,text)]
            if absent: add(ms[-1],'MSME five-point disclosure','Full substance not identifiable: '+ '; '.join(absent),'Review all five clauses of section 22 and disclose verified amounts separately, including nil amounts where appropriate.','Part I, trade payables; MSMED Act section 22','Potential incomplete disclosure')
        promoters=matches(r'^promoter .*percentage holding')
        if promoters and not any(re.search(r'promoter.*(number|shares).*percentage.*change',norm(r[3])) for r in rows):
            add(promoters[0],'Promoter table structure','Promoter percentages appear separately; a consolidated prescribed table was not located.','Present promoter name, number of shares, percentage of total shares and percentage change during year, class-wise; verify existing holdings.','Part I, share capital','Potential incomplete disclosure')
        cached.close()
    # Independent additional regulatory and presentation checks; no finding quota.
    if anchor:
        for topic,pat,action in [
            ('Title deeds',r'title deeds|title deed','Confirm whether immovable property title deeds are held in the company name; disclose prescribed exceptions and reasons.'),
            ('Wilful defaulter',r'wilful defaulter|willful defaulter','Confirm lender classification; if declared wilful defaulter disclose date, amount and nature of default.'),
            ('Struck-off companies',r'struck off|strike off','Confirm transactions with struck-off companies; disclose names, nature, balances and relationship where applicable.'),
            ('Layers of companies',r'layers of companies|number of layers','Confirm compliance with prescribed layers; disclose excess layers and company details if applicable.'),
            ('Scheme of arrangement',r'scheme of arrangement','If an approved scheme exists, disclose whether accounting follows the scheme and applicable standards; explain deviations.'),
            ('Undisclosed income',r'undisclosed income|previously unrecorded income','Confirm tax assessments and surrendered income; disclose previously unrecorded transactions and whether recorded in books where applicable.'),
            ('Revaluation',r'registered valuer','If PPE or intangible assets were revalued, disclose whether valuation was based on a registered valuer.'),
            ('Intermediaries and ultimate beneficiaries',r'ultimate beneficiar|intermediar','Confirm whether prescribed funding arrangements exist; disclose parties, amounts and relevant declarations where applicable.')]:
            if not matches(pat): add(anchor,topic,'Required facts cannot be established from the supplied statements; disclosure not located.',action,'Part I, Additional Regulatory Information','Applicability confirmation')
    ratio_names=[('Current ratio',r'current ratio'),('Debt equity ratio',r'debt (to )?equity ratio'),('Debt service coverage ratio',r'debt service coverage|dscr'),('Return on equity',r'return on equity|roe'),('Inventory turnover',r'inventory turnover'),('Trade receivables turnover',r'(trade )?receivables turnover'),('Trade payables turnover',r'(trade )?payables turnover'),('Net capital turnover',r'net capital turnover|working capital turnover'),('Net profit ratio',r'net profit (ratio|margin)'),('Return on capital employed',r'return on capital employed|roce'),('Return on investment',r'return on investment|roi')]
    if anchor:
        for label,pat in ratio_names:
            if not matches(pat): add(anchor,label,'Prescribed ratio not located.','Provide the ratio and computation components or explain why it is not applicable; explain changes exceeding 25% where applicable.','Part I, Additional Regulatory Information — ratios','Potential omission')
    for r in matches(r'trade (receivables|payables) ageing|trade (receivables|payables) aging'):
        t=section(r,10); rec='receivables' in norm(r[3]); buckets=[('1–2 years',r'1 (to )?2 years'),('2–3 years',r'2 (to )?3 years'),('More than 3 years',r'(more than|above|over|greater than) 3 years|3 years and above')]
        for label,pat in buckets:
            if not re.search(pat,t): add(r,'Ageing bucket: '+label,'Prescribed ageing bucket not identifiable in the local table.','Verify table headings and add the applicable ageing bucket, including nil balances where appropriate.','Part I, Trade '+('receivables' if rec else 'payables'),'Potential incomplete disclosure')
    # Keep distinct locations and issues, remove exact duplicates only.
    findings=list(dict.fromkeys(findings))
    w.close()
    return findings,'V9 expanded disclosure and targeted reconciliation checks; conditional findings require evidence and are not confirmed violations. No arithmetic or tax review. Later amendments and Division III are not validated.' 
HEAD=['Worksheet','Cell','Disclosure','Finding type','Existing disclosure / anchor','What is wrong','Required correction','Schedule III reference']
def export(path,dest,findings,division,fy,limit):
    if Path(path).resolve()==Path(dest).resolve(): raise ValueError('Choose a different output file.')
    if Path(path).suffix.lower()!=Path(dest).suffix.lower(): raise ValueError('Keep the original file extension.')
    w=x.load_workbook(path,keep_vba=str(path).lower().endswith('.xlsm'))
    if 'WORKINGS' in w: w['WORKINGS'].title='Original WORKINGS' if 'Original WORKINGS' not in w else 'Original WORKINGS '+str(len(w))
    s=w.create_sheet('WORKINGS',0); s.append([TITLE]); s.append([f'FY {fy} | Division {division} | {len(findings)} observations']); s.append([limit]); s.append([SOURCE]); s.append(HEAD)
    for f in findings:
        s.append(f)
        c=w[f[0]][f[1]]; c.fill=PatternFill('solid',fgColor='FFF0C2'); msg=f[5]+'\nRequired action: '+f[6]+'\n'+f[7]; c.comment=Comment((c.comment.text+'\n\n' if c.comment else '')+msg,'Schedule III reviewer')
    for i,width in enumerate([25,12,30,25,48,65,75,45],1): s.column_dimensions[get_column_letter(i)].width=width
    for r in s.iter_rows():
        for c in r: c.alignment=Alignment(wrap_text=True,vertical='top')
        s.row_dimensions[r[0].row].height=90 if r[0].row>5 else 30
    for c in s[5]: c.fill=PatternFill('solid',fgColor='2455A6'); c.font=Font(color='FFFFFF',bold=True)
    if findings:
        tab=Table(displayName='ScheduleIIIReview',ref=f'A5:H{s.max_row}'); tab.tableStyleInfo=TableStyleInfo(name='TableStyleMedium2',showRowStripes=True); s.add_table(tab)
    s.freeze_panes='C6'; s.sheet_view.showGridLines=False; w.save(dest)
def gui():
    import tkinter as tk
    from tkinter import ttk,filedialog,messagebox
    root=tk.Tk(); root.title(TITLE+' | V9'); root.geometry('1100x700'); root.minsize(800,550); root.configure(bg='#edf4ff')
    style=ttk.Style(); style.theme_use('clam'); style.configure('TFrame',background='#edf4ff'); style.configure('TLabel',background='#edf4ff',font=('Segoe UI',11)); style.configure('TNotebook.Tab',background='#dbeafe',padding=(22,12),font=('Segoe UI',11,'bold')); style.map('TNotebook.Tab',background=[('selected','#b9e7dc')]); style.configure('TButton',font=('Segoe UI',11,'bold'),padding=9); style.configure('Treeview',rowheight=34,font=('Segoe UI',10)); style.configure('Treeview.Heading',font=('Segoe UI',10,'bold'),background='#cfe2ff')
    tk.Label(root,text=TITLE,bg='#17458c',fg='white',font=('Segoe UI',20,'bold'),pady=20).pack(fill='x')
    tk.Label(root,text='AT',font=('Segoe UI',34,'bold'),fg='#9bb7dc',bg='#edf4ff').pack(side='bottom',anchor='e',padx=24); nb=ttk.Notebook(root); nb.pack(fill='both',expand=True,padx=16,pady=12); tabs=[ttk.Frame(nb,padding=18) for _ in range(3)]
    for t,n in zip(tabs,['01  Upload & settings','02  Disclosure findings','03  Export reviewed FS']): nb.add(t,text=n)
    p=tk.StringVar(); div=tk.StringVar(value='I'); fy=tk.StringVar(value=f'{date.today().year-1}-{str(date.today().year)[-2:]}'); status=tk.StringVar(value='Select financial statements to begin.'); state={}; q=queue.Queue()
    def browse():
        v=filedialog.askopenfilename(filetypes=[('Excel workbook','*.xlsx *.xlsm')]);
        if v: p.set(v); state.clear(); status.set('Workbook selected.'); tree.delete(*tree.get_children())
    ttk.Label(tabs[0],text='Financial statement workbook').pack(anchor='w'); ttk.Entry(tabs[0],textvariable=p,width=100).pack(fill='x',pady=8); ttk.Button(tabs[0],text='Browse Excel',command=browse).pack(anchor='w'); ttk.Label(tabs[0],text='Financial year').pack(anchor='w',pady=(24,4)); ttk.Combobox(tabs[0],textvariable=fy,values=[f'{y}-{str(y+1)[-2:]}' for y in range(2021,date.today().year+1)],state='readonly').pack(anchor='w'); ttk.Label(tabs[0],text='Schedule III division (I = AS; II = Ind AS)').pack(anchor='w',pady=(20,4)); ttk.Combobox(tabs[0],textvariable=div,values=['I','II'],state='readonly').pack(anchor='w'); ttk.Label(tabs[0],textvariable=status,wraplength=1000).pack(anchor='w',pady=20)
    count=tk.StringVar(value='No review yet'); ttk.Label(tabs[1],textvariable=count).pack(anchor='w'); tableframe=ttk.Frame(tabs[1]); tableframe.pack(fill='both',expand=True); tree=ttk.Treeview(tableframe,columns=('sheet','cell','topic','kind'),show='headings',height=10); tree.pack(fill='both',expand=True,side='left'); scroll=ttk.Scrollbar(tableframe,orient='vertical',command=tree.yview); scroll.pack(side='right',fill='y'); tree.configure(yscrollcommand=scroll.set); tree.tag_configure('even',background='#edf5ff'); tree.tag_configure('odd',background='#ffffff')
    for k,n in zip(tree['columns'],['Worksheet','Cell','Disclosure','Finding type']): tree.heading(k,text=n); tree.column(k,width=180)
    detailframe=ttk.Frame(tabs[1]); detailframe.pack(fill='both',expand=True,pady=10); detail=tk.Text(detailframe,height=9,wrap='word',font=('Segoe UI',11),bg='white'); detail.pack(fill='both',expand=True,side='left'); ds=ttk.Scrollbar(detailframe,command=detail.yview); ds.pack(side='right',fill='y'); detail.configure(yscrollcommand=ds.set); detail.bind('<MouseWheel>',lambda e: detail.yview_scroll(-int(e.delta/120),'units'))
    def select(e=None):
        if not tree.selection(): return
        f=state['findings'][int(tree.selection()[0])]; detail.delete('1.0','end'); detail.insert('end','\n\n'.join(f'{k}: {v}' for k,v in zip(HEAD,f)))
    tree.bind('<<TreeviewSelect>>',select)
    def save():
        if not state: return messagebox.showwarning(TITLE,'Run review first.')
        src=state['path']; dest=filedialog.asksaveasfilename(defaultextension=Path(src).suffix,initialfile=Path(src).stem+' - Schedule III Reviewed'+Path(src).suffix)
        if dest:
            try: export(src,dest,state['findings'],state['division'],state['fy'],state['limit']); messagebox.showinfo(TITLE,'Saved: '+dest)
            except Exception as e: messagebox.showerror(TITLE,str(e))
    ttk.Button(tabs[1],text='Export reviewed Excel',command=save).pack(anchor='e'); ttk.Label(tabs[2],text='Export includes WORKINGS and highlighted disclosure locations. No financial figures are altered.',wraplength=900).pack(anchor='w',pady=20); ttk.Button(tabs[2],text='Save reviewed financial statements',command=save).pack(anchor='w')
    def start():
        src=p.get(); d=div.get(); y=fy.get()
        if not Path(src).is_file(): return messagebox.showerror(TITLE,'Select a valid workbook.')
        state.clear(); tree.delete(*tree.get_children()); detail.delete('1.0','end'); btn.configure(state='disabled'); status.set('Reviewing disclosure content…')
        def worker():
            try: q.put((src,d,y,*review(src,d,y)))
            except Exception as e: q.put(e)
        threading.Thread(target=worker,daemon=True).start(); root.after(100,poll)
    def poll():
        try: result=q.get_nowait()
        except queue.Empty: root.after(100,poll); return
        btn.configure(state='normal')
        if isinstance(result,Exception): status.set('Review failed'); messagebox.showerror(TITLE,str(result)); return
        src,d,y,f,l=result; state.update(path=src,division=d,fy=y,findings=f,limit=l); status.set(f'Review complete: {len(f)} observations. '+l)
        for i,r in enumerate(f): tree.insert('','end',iid=str(i),values=r[:4],tags=('even' if i%2==0 else 'odd',))
        count.set(f'{len(f)} total findings — scroll to view all; Division {d} | FY {y}'); detail.insert('end',status.get()); nb.select(tabs[1])
    btn=ttk.Button(tabs[0],text='Start Schedule III review',command=start); btn.pack(anchor='w'); root.mainloop()
def selftest():
    with tempfile.TemporaryDirectory() as d:
        p=Path(d)/'in.xlsx'; o=Path(d)/'out.xlsx'; w=x.Workbook(); s=w.active; s.title='Notes'; s.append(['Trade payables',100]); s.append(['MSME',50]); s.append(['Trade payables ageing']); s.append(['Disputed dues']); s.append(['Share capital',100]); w.save(p); original=p.read_bytes(); f,l=review(p,'I','2025-26'); assert any(z[2]=='Promoter shareholding' for z in f); assert not any(z[2]=='Trade payables classification' for z in f); export(p,o,f,'I','2025-26',l); assert p.read_bytes()==original; assert x.load_workbook(o).sheetnames[0]=='WORKINGS'; print('Core disclosure and export tests passed')
if __name__=='__main__':
    if '--self-test' in sys.argv: selftest()
    else: gui()
