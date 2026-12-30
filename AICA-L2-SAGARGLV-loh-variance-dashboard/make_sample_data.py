"""Creates MADE-UP data in the same layout as the monthly extract, for demo and testing."""
import random
from pathlib import Path
import openpyxl

random.seed(42)
here = Path(__file__).resolve().parent / "sample"
here.mkdir(exist_ok=True)
MONTHS = ["January","February","March","April","May","June","July","August","September","October","November","December"]
ASSEMBLY = [("Plant Alpha","Country A","Model One",130),("Plant Bravo","Country B","Model Two",300),("Plant Charlie","Country C","Model Three",200)]
COMPONENT = [("Engine Plant North","Country A","Engine",60),("Engine Plant South","Country B","Engine",90),("Gearbox Plant","Country C","Transmission",50)]
MARKETS = {"Market 1":"Region East","Market 2":"Region East","Market 3":"Region West","Market 4":"Region West","Market 5":"Region North"}
ACTUALS = 5

wb = openpyxl.Workbook(); wb.remove(wb.active)
ex = wb.create_sheet("Exchange")
ex.append([None,None] + ["V2"]*12 + [None,None] + ["V1"]*12)
ex.append([None,"Exchange table"] + MONTHS + [None,None] + MONTHS)
for country, base in [("Country A",1.0),("Country B",18.0),("Country C",0.85)]:
    prior = [base]*12
    current = [base if i <= ACTUALS or base == 1.0 else base*1.03 for i in range(12)]
    ex.append([None,country] + current + [None,country] + prior)

def months_like(prior_units, move):
    return [u if i < ACTUALS else max(0, round(u*random.uniform(1-move,1+move))) for i,u in enumerate(prior_units)]

def cost(units_list, unit_cost, prior=None):
    out = []
    for i, u in enumerate(units_list):
        if prior is not None and i < ACTUALS:
            out.append(prior[i])
        else:
            out.append(-u*unit_cost*random.uniform(.94,1.06)/1e6)
    return out

data = {s: [] for s in ["PTO Current","PTO Prior","PT Volume Current","PT Volume Prior","VO Current","VO Prior","VO Volume Current","VO Volume Prior"]}
for ap, loc, veh, cpu in ASSEMBLY:
    for mkt in MARKETS:
        units_p = [random.randint(300,1500) for _ in MONTHS]
        units_c = months_like(units_p, .10)
        base = cost(units_p, cpu*4)
        data["VO Prior"].append(([loc,ap,mkt,veh], base))
        data["VO Current"].append(([loc,ap,mkt,veh], cost(units_c, cpu*4, base)))
        data["VO Volume Prior"].append(([loc,ap,mkt,veh], units_p))
        data["VO Volume Current"].append(([loc,ap,mkt,veh], units_c))
        for cp, cloc, group, ccpu in COMPONENT:
            share = .5 if group == "Engine" else 1
            pp = [round(u*share) for u in units_p]
            shift = {"Engine Plant North":1.08,"Engine Plant South":.92}.get(cp,1)
            pc = [p if i < ACTUALS else round(units_c[i]*share*shift) for i,p in enumerate(pp)]
            base = cost(pp, ccpu*4)
            data["PTO Prior"].append(([cp,cloc,ap,mkt,veh], base))
            data["PTO Current"].append(([cp,cloc,ap,mkt,veh], cost(pc, ccpu*4, base)))
            data["PT Volume Prior"].append(([cp,ap,mkt,veh], pp))
            data["PT Volume Current"].append(([cp,ap,mkt,veh], pc))

for name, rows in data.items():
    ws = wb.create_sheet(name)
    n = len(rows[0][0])
    if name.startswith("PTO"): head = ["Component Plant","Component Location","Assembly Plant","End Market","Vehicle line"]
    elif name.startswith("PT "): head = ["Component Plant","Assembly Plant","End Market","Vehicle line"]
    else: head = ["Assembly Location","Assembly Plant","End Market","Vehicle line"]
    ws.append([None]*n + ["Fcst_6_6" if "Current" in name else "Fcst_5_7"]*12)
    ws.append(head + MONTHS)
    for keys, values in rows:
        ws.append(keys + values)
wb.save(here / "sample_data.xlsx")

st = openpyxl.Workbook(); st.remove(st.active)
def tab(name, head, rows):
    ws = st.create_sheet(name); ws.append(head)
    for r in rows: ws.append(list(r))
    for i in "ABCDE": ws.column_dimensions[i].width = 30
tab("Linear Rates", ["Stream","Plant","Vehicle line","Linear CPU (USD)"],
    [("VO",a,v,c) for a,_,v,c in ASSEMBLY] + [("PT",c,v,r) for c,_,_,r in COMPONENT for _,_,v,_ in ASSEMBLY])
tab("Market Regions", ["Market","Region"], MARKETS.items())
tab("Component Plants", ["Component plant","Group"], [(c,g) for c,_,g,_ in COMPONENT])
tab("Plant Countries", ["Location in cost tab","Name in Exchange tab"], [(c,c) for c in ["Country A","Country B","Country C"]])
tab("Market Aliases", ["Name in file","Use as"], [])
tab("Market Suffixes", ["Suffix to remove"], [])
tab("Comments", ["Comparison","View (incurred/absorbed)","Plant or market","Comment","Author"],
    [("6+6 vs 5+7","incurred","Plant Bravo","Sample comment: confirm driver with the plant.","Demo controller"),
     ("6+6 vs 5+7","absorbed","Market 1","Sample comment: review volume assumptions.","Demo controller")])
st.save(here / "sample_settings.xlsx")
print("Sample files created in", here)

# invented explanations that add up to the sample cost performance
import loh_dashboard as app

payload, _ = app.calculate(here / "sample_data.xlsx", here / "sample_settings.xlsx")
lines = app.performance_lines(payload)
reasons = [("June: supplier part shortage", "Rest of year: shortage carry-over"),
           ("June: wage agreement timing", "Rest of year: lower pay increase than planned"),
           ("June: maintenance phasing", "Rest of year: maintenance recovery"),
           ("June: bonus accrual timing", "Rest of year: accrual true-up")]
typed = {}
for i, (key, (total, first)) in enumerate(lines.items()):
    a, b = reasons[i % len(reasons)]
    typed[key] = ([[a, round(first, 2)], [b, round(round(total, 2) - round(first, 2), 2)]], "Demo owner")
app.write_template(here / "explanations" / "Explanations_6+6_vs_5+7.xlsx", payload, lines, typed)
print("Sample explanations created")
