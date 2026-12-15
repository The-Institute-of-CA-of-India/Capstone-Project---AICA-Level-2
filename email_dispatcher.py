import os
import smtplib
import ssl
from email.message import EmailMessage
import pandas as pd

def dispatch_payslip_emails(
    df_payroll: pd.DataFrame,
    month_label: str,
    smtp_host: str,
    smtp_port: int,
    sender_email: str,
    sender_password: str,
    use_local_outbox_sim: bool = False
) -> pd.DataFrame:
    """
    Sends PDF salary slips automatically to all employees via SMTP (or local mail relay/outbox).
    Updates status per employee.
    """
    results = []
    if use_local_outbox_sim:
        os.makedirs("local_mail_outbox", exist_ok=True)

    context = ssl.create_default_context()
    server = None
    try:
        if not use_local_outbox_sim:
            if smtp_port == 465:
                server = smtplib.SMTP_SSL(smtp_host, smtp_port, context=context, timeout=15)
            else:
                server = smtplib.SMTP(smtp_host, smtp_port, timeout=15)
                server.starttls(context=context)
            if sender_password:
                server.login(sender_email, sender_password)

        for _, row in df_payroll.iterrows():
            emp_id = row["Emp_ID"]
            emp_name = row["Employee_Name"]
            recipient = str(row["Email"]).strip()
            pdf_path = row["PDF_Path"]

            if not recipient or "@" not in recipient:
                results.append({"Emp_ID": emp_id, "Employee_Name": emp_name, "Email": recipient, "Status": "Failed: Invalid Email"})
                continue
            if not os.path.exists(pdf_path):
                results.append({"Emp_ID": emp_id, "Employee_Name": emp_name, "Email": recipient, "Status": "Failed: PDF Not Found"})
                continue

            msg = EmailMessage()
            msg["Subject"] = f"Payslip for {month_label} — {emp_name} ({emp_id})"
            msg["From"] = sender_email
            msg["To"] = recipient
            msg.set_content(
                f"Dear {emp_name},\n\n"
                f"Please find attached your salary slip for the month of {month_label}.\n\n"
                f"Net Salary Payable: INR {row['Net_Salary_Payable']:,.2f}\n\n"
                f"Regards,\nPayroll & HR Operations\nApex Technologies India Pvt. Ltd."
            )

            with open(pdf_path, "rb") as f:
                pdf_bytes = f.read()
            msg.add_attachment(pdf_bytes, maintype="application", subtype="pdf", filename=os.path.basename(pdf_path))

            if use_local_outbox_sim:
                eml_file = os.path.join("local_mail_outbox", f"{emp_id}_{month_label.replace(' ', '_')}.eml")
                with open(eml_file, "wb") as out_f:
                    out_f.write(bytes(msg))
                results.append({"Emp_ID": emp_id, "Employee_Name": emp_name, "Email": recipient, "Status": f"Queued in Local Relay ({eml_file})"})
            else:
                server.send_message(msg)
                results.append({"Emp_ID": emp_id, "Employee_Name": emp_name, "Email": recipient, "Status": "Sent Successfully"})

    except Exception as e:
        results.append({"Emp_ID": "SYSTEM", "Employee_Name": "SMTP Error", "Email": sender_email, "Status": f"Error: {e}"})
    finally:
        if server:
            try:
                server.quit()
            except Exception:
                pass

    return pd.DataFrame(results)
