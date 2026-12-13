// GSTIN validation helpers (shared by the popup).
const GST_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ";

const STATE_CODES = {
  "01": "Jammu & Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh",
  "05": "Uttarakhand", "06": "Haryana", "07": "Delhi", "08": "Rajasthan",
  "09": "Uttar Pradesh", "10": "Bihar", "11": "Sikkim", "12": "Arunachal Pradesh",
  "13": "Nagaland", "14": "Manipur", "15": "Mizoram", "16": "Tripura",
  "17": "Meghalaya", "18": "Assam", "19": "West Bengal", "20": "Jharkhand",
  "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh", "24": "Gujarat",
  "25": "Daman & Diu (old)", "26": "Dadra & Nagar Haveli and Daman & Diu", "27": "Maharashtra",
  "28": "Andhra Pradesh (old)", "29": "Karnataka", "30": "Goa", "31": "Lakshadweep",
  "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry", "35": "Andaman & Nicobar Islands",
  "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh", "97": "Other Territory",
  "99": "Centre Jurisdiction"
};

const PAN_ENTITY = {
  P: "Individual", C: "Company", H: "HUF", F: "Firm / LLP", A: "AOP",
  T: "Trust", B: "BOI", L: "Local Authority", J: "Artificial Juridical Person", G: "Government"
};

function gstinCheckChar(first14) {
  let sum = 0;
  for (let i = 0; i < 14; i++) {
    const v = GST_CHARS.indexOf(first14[i]);
    if (v < 0) return null;
    const p = v * ((i % 2) + 1);
    sum += Math.floor(p / 36) + (p % 36);
  }
  return GST_CHARS[(36 - (sum % 36)) % 36];
}

function validateGSTIN(raw) {
  const g = String(raw || "").trim().toUpperCase().replace(/\s+/g, "");
  const out = { gstin: g, valid: false, state: "", pan: "", entity: "", entityNo: "", remarks: "" };
  if (g.length !== 15) { out.remarks = `Length is ${g.length}, should be 15`; return out; }
  if (!/^[0-9]{2}[A-Z0-9]{13}$/.test(g)) { out.remarks = "Invalid characters"; return out; }

  const sc = g.slice(0, 2);
  out.state = STATE_CODES[sc] || `Unknown state code ${sc}`;
  out.pan = g.slice(2, 12);
  out.entityNo = g[12];

  const isRegularPAN = /^[A-Z]{5}[0-9]{4}[A-Z]$/.test(out.pan);
  if (isRegularPAN) out.entity = PAN_ENTITY[out.pan[3]] || `Type '${out.pan[3]}'`;
  else out.entity = "Special (TDS/TCS/UIN/NRTP etc.)";

  const expected = gstinCheckChar(g.slice(0, 14));
  if (expected !== g[14]) {
    out.remarks = `Checksum fails (last char should be ${expected})`;
    return out;
  }
  if (!STATE_CODES[sc]) { out.remarks = "Checksum OK but state code unknown"; return out; }

  out.valid = true;
  const notes = [];
  if (g[13] !== "Z") notes.push(`14th char is '${g[13]}' (normally Z)`);
  if (!isRegularPAN) notes.push("Not a regular PAN-based GSTIN");
  out.remarks = notes.join("; ") || "OK";
  return out;
}

// Export for Node tests; harmless in the browser.
if (typeof module !== "undefined") module.exports = { validateGSTIN, gstinCheckChar };
