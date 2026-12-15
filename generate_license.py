import hashlib
import uuid
import platform
import hmac
import json
from datetime import datetime

SECRET_SALT = b"APEX_TECH_INDIA_PAYROLL_OFFLINE_2026_SECRET_KEY"

def get_machine_fingerprint():
    raw = f"{platform.node()}-{platform.machine()}-{uuid.getnode()}"
    return hashlib.sha256(raw.encode()).hexdigest()[:16].upper()

def generate_license_key(company_name: str, machine_id: str, expiry_date: str = "2099-12-31") -> str:
    """
    Generates an offline verifiable license key bound to Company Name, Machine ID, and Expiry Date.
    Format: APEX-<EXPIRY_COMPACT>-<SIGNATURE_16_HEX>
    """
    payload = f"{company_name.strip().upper()}|{machine_id.strip().upper()}|{expiry_date.strip()}"
    sig = hmac.new(SECRET_SALT, payload.encode(), hashlib.sha256).hexdigest()[:16].upper()
    exp_compact = expiry_date.replace("-", "")
    formatted_sig = "-".join([sig[i:i+4] for i in range(0, 16, 4)])
    return f"APEX-{exp_compact}-{formatted_sig}"

def verify_license_key(company_name: str, machine_id: str, license_key: str) -> tuple[bool, str]:
    try:
        parts = license_key.strip().upper().split("-")
        if len(parts) != 6 or parts[0] != "APEX":
            return False, "Invalid License Key Format."
        exp_compact = parts[1]
        expiry_date = f"{exp_compact[:4]}-{exp_compact[4:6]}-{exp_compact[6:8]}"
        if datetime.now().strftime("%Y-%m-%d") > expiry_date:
            return False, f"License expired on {expiry_date}."
        expected_key = generate_license_key(company_name, machine_id, expiry_date)
        if hmac.compare_digest(license_key.strip().upper(), expected_key):
            return True, f"Valid Offline License (Expires: {expiry_date})"
        return False, "License key does not match this Machine ID or Company Name."
    except Exception as e:
        return False, f"Verification Error: {e}"

if __name__ == "__main__":
    print("=" * 60)
    print("APEX PAYROLL SUITE — OFFLINE LICENSE KEY GENERATOR")
    print("=" * 60)
    current_mid = get_machine_fingerprint()
    print(f"Detected Local Machine ID : {current_mid}")
    comp = input("Enter Company Name [APEX TECHNOLOGIES INDIA PVT. LTD.]: ").strip() or "APEX TECHNOLOGIES INDIA PVT. LTD."
    mid = input(f"Enter Target Machine ID [{current_mid}]: ").strip() or current_mid
    exp = input("Enter Expiry Date YYYY-MM-DD [2027-12-31]: ").strip() or "2027-12-31"
    key = generate_license_key(comp, mid, exp)
    print("\nGENERATED LICENSE KEY:")
    print(f"  {key}")
    print("=" * 60)
