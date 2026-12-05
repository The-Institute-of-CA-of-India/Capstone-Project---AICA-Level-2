"""A private certificate for HTTPS inside the office. The signing key is thrown away after use."""
import ipaddress, json, socket
from datetime import datetime, timedelta, timezone
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

def addresses():
    name = socket.gethostname()
    found = ["localhost", "127.0.0.1", name.lower()]
    try:
        found += socket.gethostbyname_ex(name)[2]
    except OSError:
        pass
    return sorted(set(found))

def _name(text):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, text)])

def _general(item):
    try:
        return x509.IPAddress(ipaddress.ip_address(item))
    except ValueError:
        return x509.DNSName(item)

def _usage(ca):
    return x509.KeyUsage(digital_signature=True, key_encipherment=not ca, key_cert_sign=ca, crl_sign=ca,
                         content_commitment=False, data_encipherment=False, key_agreement=False,
                         encipher_only=False, decipher_only=False)

def ensure(folder, names=None):
    """Returns (certificate, key, file to install, True if newly made)."""
    folder, names = Path(folder), names or addresses()
    cert, key, install = folder / "server.crt", folder / "server.key", folder / "install-on-office-computers.crt"
    now = datetime.now(timezone.utc)
    try:
        info = json.loads((folder / "info.json").read_text())
        if (set(names) <= set(info["names"]) and datetime.fromisoformat(info["until"]) - now > timedelta(days=30)
                and cert.exists() and key.exists() and install.exists()):
            return cert, key, install, False
    except (OSError, ValueError, KeyError):
        pass
    folder.mkdir(parents=True, exist_ok=True)
    ca_key, leaf_key = (rsa.generate_private_key(65537, 2048) for _ in range(2))
    until = now + timedelta(days=397)
    ca_name = _name(f"Tax Update Desk office certificate {now:%d-%m-%Y}")
    def builder(subject, public):
        return (x509.CertificateBuilder().subject_name(subject).issuer_name(ca_name).public_key(public)
                .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
                .not_valid_after(until))
    ca = (builder(ca_name, ca_key.public_key())
          .add_extension(x509.BasicConstraints(ca=True, path_length=0), True)
          .add_extension(_usage(True), True)
          .add_extension(x509.SubjectKeyIdentifier.from_public_key(ca_key.public_key()), False)
          .sign(ca_key, hashes.SHA256()))
    leaf = (builder(_name("Tax Update Desk"), leaf_key.public_key())
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), True)
            .add_extension(_usage(False), True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), False)
            .add_extension(x509.SubjectAlternativeName([_general(n) for n in names]), False)
            .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), False)
            .sign(ca_key, hashes.SHA256()))
    pem = serialization.Encoding.PEM
    cert.write_bytes(leaf.public_bytes(pem) + ca.public_bytes(pem))
    key.write_bytes(leaf_key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
    install.write_bytes(ca.public_bytes(pem))
    (folder / "info.json").write_text(json.dumps({"names": names, "until": until.isoformat()}))
    return cert, key, install, True
