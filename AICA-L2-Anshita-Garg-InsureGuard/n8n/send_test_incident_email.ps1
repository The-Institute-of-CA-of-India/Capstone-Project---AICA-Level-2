# Sends one synthetic incident report email, so the "Incident email received"
# (IMAP) trigger of the incident intake workflow has something to read.
#
# Ethereal (default; https://ethereal.email). Mail sent through Ethereal SMTP is
# kept in your Ethereal mailbox, where the IMAP trigger reads it:
#   powershell -ExecutionPolicy Bypass -File n8n\send_test_incident_email.ps1
#
# Gmail (needs a Gmail app password; your normal password is rejected):
#   powershell -ExecutionPolicy Bypass -File n8n\send_test_incident_email.ps1 -SmtpHost smtp.gmail.com
#
# -To sets the address that receives the email. It must be the mailbox the IMAP
# trigger watches. Blank means the sender's own address.
#
# It asks for the SMTP username and password (nothing is saved). Each run sends
# a new email with its own Message-ID, so each makes a new draft. All content is
# synthetic.

param(
    [string]$SmtpHost = "smtp.ethereal.email",
    [int]$Port = 587,
    [string]$To = ""
)

$ErrorActionPreference = "Stop"
$isGmail = $SmtpHost -like "*gmail*"
$label = if ($isGmail) { "Gmail" } else { "Ethereal" }
$user = Read-Host "$label username (full email address)"
$prompt = if ($isGmail) { "Gmail APP password (16 letters, not your normal password)" } else { "Ethereal password" }
$secure = Read-Host $prompt -AsSecureString
$cred = New-Object System.Management.Automation.PSCredential ($user, $secure)
if (-not $To) { $To = $user }

$stamp = Get-Date -Format "d MMMM yyyy HH:mm"
$subject = "Incident report: fire at Suvarnarekha terminal, policy IG/OFF/2025-26/0001"
$body = @"
Dear Risk Team,

A fire broke out in the pump house at the Suvarnarekha onshore receiving terminal, Gujarat coast, at about 02:30 on 10 March 2026. It started in a motor control panel, probably from an electrical short circuit. The terminal fire team put it out by 05:00. No one was hurt.

Two crude transfer pumps, the control panel and cabling in the pump house were damaged. Our first estimate of the loss is INR 6.5 crore.

Photos and the fire brigade report will follow.

Regards,
Terminal Manager (synthetic test email sent $stamp)
"@

try {
    Send-MailMessage -SmtpServer $SmtpHost -Port $Port -UseSsl -Credential $cred `
        -From $user -To $To -Subject $subject -Body $body -Encoding UTF8 -WarningAction SilentlyContinue
} catch {
    Write-Host "Sending failed: $($_.Exception.Message)" -ForegroundColor Red
    if ($isGmail) { Write-Host "Gmail needs an app password (2-Step Verification on). Your normal Gmail password does not work." -ForegroundColor Yellow }
    exit 1
}

$where = if ($isGmail) { "the Gmail inbox of $To" } else { "https://ethereal.email/messages" }
Write-Host "Sent '$subject' to $To. Check $where." -ForegroundColor Green
