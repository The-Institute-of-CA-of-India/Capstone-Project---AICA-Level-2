# Checks an IMAP login the same way n8n's Email Trigger does, and prints the
# server's exact answer. Use it when the n8n IMAP credential says
# "Couldn't connect with these settings / Command failed".
#
#   powershell -ExecutionPolicy Bypass -File n8n\check_imap_login.ps1
#   powershell -ExecutionPolicy Bypass -File n8n\check_imap_login.ps1 -ImapHost imap.ethereal.email
#
# It asks for the username and password, sends them only to the IMAP server,
# never prints the password, and saves nothing.

param(
    [string]$ImapHost = "imap.gmail.com",
    [int]$Port = 993
)

$ErrorActionPreference = "Stop"
$user = (Read-Host "Email address (exactly as in the n8n User field)").Trim()
$secure = Read-Host "Password (for Gmail: the 16-letter app password)" -AsSecureString
$password = [System.Net.NetworkCredential]::new("", $secure).Password

if ($password -match "\s") {
    Write-Host "Note: the password contains spaces. Gmail app passwords are shown in groups of 4; type them WITHOUT spaces in n8n." -ForegroundColor Yellow
    $password = $password -replace "\s", ""
}
if ($ImapHost -like "*gmail*" -and $password.Length -ne 16) {
    Write-Host "Note: a Gmail app password is 16 letters; this one has $($password.Length) characters. It may be your normal password, which Gmail refuses." -ForegroundColor Yellow
}

try {
    $tcp = [System.Net.Sockets.TcpClient]::new($ImapHost, $Port)
    $ssl = [System.Net.Security.SslStream]::new($tcp.GetStream())
    $ssl.AuthenticateAsClient($ImapHost)
    $reader = [System.IO.StreamReader]::new($ssl)
    $writer = [System.IO.StreamWriter]::new($ssl); $writer.AutoFlush = $true
    Write-Host "Connected to ${ImapHost}:${Port} (TLS OK). Server says: $($reader.ReadLine())"

    $quoted = { param($s) '"' + ($s -replace '\\', '\\' -replace '"', '\"') + '"' }
    $writer.Write("a1 LOGIN $(& $quoted $user) $(& $quoted $password)`r`n")
    do { $line = $reader.ReadLine() } while ($line -notmatch "^a1 ")

    if ($line -match "^a1 OK") {
        Write-Host "LOGIN OK. These settings work: use the same User and Password in n8n (Host $ImapHost, Port $Port, SSL/TLS on)." -ForegroundColor Green
        $writer.Write("a2 LOGOUT`r`n")
    } else {
        Write-Host "LOGIN REFUSED. The server's answer: $line" -ForegroundColor Red
        if ($line -match "AUTHENTICATIONFAILED|Invalid credentials") {
            Write-Host "-> Wrong username or password. For Gmail, create a NEW app password at https://myaccount.google.com/apppasswords (signed in as $user) and use it without spaces." -ForegroundColor Yellow
        } elseif ($line -match "Application-specific password|WEBALERT|web browser") {
            Write-Host "-> Gmail wants an app password, or wants you to sign in once in a browser to confirm it is you." -ForegroundColor Yellow
        } elseif ($line -match "IMAP access is disabled") {
            Write-Host "-> Turn on IMAP in Gmail: Settings > See all settings > Forwarding and POP/IMAP > Enable IMAP." -ForegroundColor Yellow
        }
    }
} catch {
    Write-Host "Could not connect: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "-> Check the internet connection, and that a firewall or antivirus is not blocking port $Port." -ForegroundColor Yellow
} finally {
    if ($tcp) { $tcp.Close() }
    $password = $null
}
