"""Text of the How to use page. Each topic is a list of (heading, explanation) steps."""
import ids_engine as eng


def codes(values):
    return ", ".join(f"{n} = {v}" for n, v in enumerate(values))


EXCEL = [
    ("Get the blank files",
     "Dashboard > Save blank templates > choose a folder. Three files are saved: Purchase Books, "
     "GSTR-2B and Sales Register."),
    ("Fill the files",
     "Keep the headings in row 1 as they are. Enter one line per invoice and tax rate. Use the "
     "drop-down lists where a cell has one. Type dates as dd-mm-yyyy and the GSTR-2B period as "
     "mm-yyyy. Save and close each file."),
    ("Enter your details",
     "On the Dashboard, type the Applicant GSTIN and the From and To periods as mmyyyy "
     "(November 2026 is 112026)."),
    ("Open the three files",
     "Click 1. Open Purchase Books, 2. Open GSTR-2B and 3. Open Sales Register. The number of lines "
     "read appears under each button. For GSTR-2B you can open the Excel file exactly as "
     "downloaded from the GST portal."),
    ("Run checks",
     "Click Run checks, then follow the steps in the tab After loading."),
]

TALLY = [
    ("Prepare TallyPrime (once)",
     "Open TallyPrime with the company loaded. Go to F1 (Help) > Settings > Connectivity > "
     "Client/Server configuration. Set TallyPrime acts as: Both (or Server), and Port: 9000. "
     "Restart Tally and keep it open."),
    ("Enter vouchers as usual",
     "No special narration is needed. Tax ledgers are recognised from their GST duty head or name, "
     "so rate-wise ledgers such as Input CGST 9% or CGST 2.5% also work. Keep them under Duties & "
     "Taxes. Enter the supplier's invoice number and date, and keep the party's GSTIN in its ledger."),
    ("Give the HSN/SAC",
     "Set the HSN/SAC in the purchase, sales or expense ledger, or use stock items that carry it. "
     "A line without HSN/SAC is left out until you add it."),
    ("What the tool assumes",
     "ITC is not blocked under 17(5) and is fully eligible. A ledger under Fixed Assets is Capital "
     "Goods, under Direct or Indirect Expenses is Input Services, otherwise Inputs. Imports, ISD "
     "and SEZ supplies are not detected: change the type of supply on the Inward invoices page."),
    ("Optional narration line",
     "To fix these details inside Tally, add a line like this to the narration. It overrides the "
     "automatic reading.\n"
     "Purchase:  IDS;T=0;D=0;C=0;H=38123990;R=18;PC=;BL=No;EL=Yes;AMT=18450\n"
     "Sale:  IDS;O=0;D=0;H=64029990;R=5\n"
     f"T: {codes(eng.INWARD_TYPES)}\n"
     f"O: {codes(eng.OUTWARD_TYPES)}\n"
     f"D: {codes(eng.DOC_TYPES)}\n"
     f"C: {codes(eng.CATEGORIES)}"),
    ("Import into the tool",
     "On the Dashboard, type the Applicant GSTIN and From period first. Type the Tally company name "
     "(or leave it blank for the active company), then click Or import books from Tally. Then open "
     "Checks to see the points to review."),
    ("Add GSTR-2B and run",
     "Tally does not hold GSTR-2B. Click 2. Open GSTR-2B and choose the Excel file (see the Excel "
     "files tab for its format). Then click Run checks."),
]

AFTER = [
    ("Reconciliation",
     "Each kind of difference has its own colour. Click a coloured box to see only those documents. "
     "Take up missing invoices with the supplier."),
    ("Checks",
     "Excluded lines are not part of the refund. Check lines need your attention. The reason is shown "
     "against each."),
    ("Correct mistakes",
     "Use Inward invoices or Outward invoices: select a row, change it and click Update selected. "
     "Dashboard > Save edited data keeps your changes in new Excel files."),
    ("Refund working",
     "Enter any GSTR-3B reversals, click Recalculate and review the Rule 89(5) figures."),
    ("Portal calculator",
     "Click Fill from my data, then replace the sample ledger balances with your own credit ledger "
     "figures and click Compute refund."),
    ("Statement 1A",
     "Click Check my loaded data. Clear any errors, then click Create JSON."),
    ("Upload on the GST portal",
     "Services > Refunds > Application for Refund > ITC accumulated due to inverted tax structure > "
     "choose the period. Upload the JSON, tick the declaration, Proceed, then Validate Statement."),
    ("CA certificate (only if the officer asks)",
     "Open CA certificate, click Fill from my data, complete the firm details, tick the confirmations "
     "and click Create certificate."),
]

PROBLEMS = [
    ("Tally did not answer on port 9000",
     "Check that TallyPrime is open with the company loaded and the port setting is 9000."),
    ("Nothing imported from Tally",
     "No voucher has a GST tax ledger, or the From period is in another financial year."),
    ("This does not look like the file",
     "A heading in row 1 was changed or the wrong file was chosen. Start from the blank template."),
    ("Could not save",
     "The file is open in Excel. Close it and save again."),
    ("The portal rejects documents",
     "Use Download Invalid Document on the portal, correct those documents here and upload only them."),
]

TOPICS = {"Using Excel files": EXCEL, "Using Tally": TALLY, "After loading": AFTER,
          "If something goes wrong": PROBLEMS}
