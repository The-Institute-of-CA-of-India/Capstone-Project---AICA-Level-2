// A certificate for the office network, made with the tools built into Windows.
import { execFileSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { randomBytes, X509Certificate } from 'node:crypto';
import { hostname, networkInterfaces } from 'node:os';
import { root } from './config.js';

export const lanAddresses = () => Object.values(networkInterfaces()).flat()
  .filter((n) => n && n.family === 'IPv4' && !n.internal && !n.address.startsWith('169.254.')).map((n) => n.address);

// Names and passphrase go in through the environment, never into the script text.
const SCRIPT = `$ErrorActionPreference = 'Stop'
$cert = New-SelfSignedCertificate -Subject 'CN=CA ERP PRO' -FriendlyName 'CA ERP PRO' -CertStoreLocation Cert:\\CurrentUser\\My -NotAfter (Get-Date).AddDays(825) -KeyExportPolicy Exportable -KeyAlgorithm RSA -KeyLength 2048 -TextExtension @("2.5.29.17={text}$env:CA_SAN", '2.5.29.37={text}1.3.6.1.5.5.7.3.1')
try {
  Export-PfxCertificate -Cert $cert -FilePath $env:CA_PFX -Password (ConvertTo-SecureString $env:CA_PASS -AsPlainText -Force) | Out-Null
  Export-Certificate -Cert $cert -FilePath $env:CA_CER | Out-Null
} finally { Remove-Item -Path $cert.PSPath -DeleteKey }`;

/** Returns TLS options, creating the certificate on first use or when this computer's address changes. */
export function officeCertificate() {
  const dir = root('certs');
  const pfx = `${dir}/server.pfx`, cer = `${dir}/office-certificate.cer`, secret = `${dir}/passphrase.txt`;
  const host = hostname();
  if (existsSync(pfx) && existsSync(cer) && existsSync(secret)) {
    const current = new X509Certificate(readFileSync(cer));
    if (lanAddresses().every((ip) => current.checkIP(ip)) && new Date(current.validTo) > new Date())
      return { pfx: readFileSync(pfx), passphrase: readFileSync(secret, 'utf8'), cer, renewed: false };
  }
  mkdirSync(dir, { recursive: true });
  const passphrase = randomBytes(24).toString('base64url');
  const names = [`DNS=${host}`, 'DNS=localhost', 'IPAddress=127.0.0.1', ...lanAddresses().map((ip) => `IPAddress=${ip}`)].join('&');
  execFileSync('powershell.exe', ['-NoProfile', '-NonInteractive', '-Command', SCRIPT],
    { env: { ...process.env, CA_SAN: names, CA_PFX: pfx, CA_CER: cer, CA_PASS: passphrase }, windowsHide: true, stdio: ['ignore', 'ignore', 'pipe'] });
  writeFileSync(secret, passphrase);
  return { pfx: readFileSync(pfx), passphrase, cer, renewed: true };
}
