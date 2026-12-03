import io

import pandas as pd
import pytest

from gstrecon.clients import ClientError, ClientManager
from gstrecon.vault import InvalidMasterPassword, Vault, VaultError


def test_vault_roundtrip_and_encryption_at_rest(db):
    v = Vault(db)
    with pytest.raises(VaultError):
        v.initialize("short")
    uv = v.initialize("correct horse battery")
    cm = ClientManager(db)
    cid = cm.add("Demo Co", "27AAPFU0939F1ZV", "demo", "P@ssw0rd!", uv)
    raw = open(db.path, "rb").read()
    assert b"P@ssw0rd!" not in raw                     # never stored in plain text
    with pytest.raises(InvalidMasterPassword):
        v.unlock("wrong password")
    assert cm.get_password(cid, v.unlock("correct horse battery")) == "P@ssw0rd!"
    uv2 = v.change_master("correct horse battery", "new master pass")
    assert cm.get_password(cid, uv2) == "P@ssw0rd!"
    audit = " ".join(str(e) for e in db.audit_entries())
    assert "P@ssw0rd!" not in audit


def test_client_crud(db):
    uv = Vault(db).initialize("master pass 1")
    cm = ClientManager(db)
    with pytest.raises(ClientError):
        cm.add("Bad", "27AAPFU0939F1ZX")
    cid = cm.add("A", "27AAPFU0939F1ZV", "u1")
    with pytest.raises(ClientError):
        cm.add("Dup", "27AAPFU0939F1ZV")
    cm.update(cid, "A2", "27AAPFU0939F1ZV", "u2", password="pw", vault=uv)
    c = cm.get(cid)
    assert c.name == "A2" and c.has_password
    cm.update(cid, "A2", "27AAPFU0939F1ZV", "u2", clear_password=True)
    assert not cm.get(cid).has_password
    cm.delete(cid)
    assert cm.list() == []


def test_bulk_import(db, sample_files):
    uv = Vault(db).initialize("master pass 1")
    cm = ClientManager(db)
    df = pd.DataFrame({"Client Name": ["X", "Y", "Z"],
                       "GSTIN": ["27AAPFU0939F1ZV", "27AAPFU0939F1ZX", "27AAPFU0939F1ZV"],
                       "Login User": ["x1", "y1", "z1"], "Password": ["s1", "s2", "s3"]})
    buf = io.BytesIO()
    df.to_excel(buf, index=False)
    rows = cm.parse_import(buf.getvalue(), "m.xlsx")
    assert list(rows["Status"]) == ["Ready", "Error: GSTIN checksum mismatch", "Skip: duplicate in file"]
    out = cm.import_rows(rows, uv, migrate_passwords=True)
    assert out["added"] == 1 and cm.get_password(cm.list()[0].id, uv) == "s1"
    rows2 = cm.parse_import(sample_files["clients"].read_bytes(), "c.xlsx")
    assert (rows2["Status"] == "Ready").sum() == 2


def test_builtin_fallback_engine_is_compatible(db, monkeypatch):
    """If cryptography cannot load, the built-in engine must read/write the same vault."""
    import gstrecon.vault as V
    from gstrecon.fernet_compat import Fernet as Compat
    uv = Vault(db).initialize("master pass 1")
    token = uv.encrypt("portal-secret")
    monkeypatch.setattr(V, "Fernet", Compat)          # simulate DLL failure
    uv2 = Vault(db).unlock("master pass 1")
    assert uv2.decrypt(token) == "portal-secret"
    assert Vault(db).unlock("master pass 1").decrypt(uv2.encrypt("x")) == "x"
