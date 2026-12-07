/** Canonical city names so areas/old spellings roll up into one city. */

const ALIASES: Record<string, string> = {
  bengaluru: "Bangalore", bangalore: "Bangalore", blr: "Bangalore", "bangalore urban": "Bangalore",
  "bengaluru urban": "Bangalore", "bangalore rural": "Bangalore", "bengaluru rural": "Bangalore",
  bombay: "Mumbai", mumbai: "Mumbai", "navi mumbai": "Mumbai", thane: "Mumbai",
  madras: "Chennai", chennai: "Chennai", calcutta: "Kolkata", kolkata: "Kolkata",
  "new delhi": "Delhi", delhi: "Delhi", gurgaon: "Gurugram", gurugram: "Gurugram",
  poona: "Pune", pune: "Pune", hyderabad: "Hyderabad", secunderabad: "Hyderabad",
  cyberabad: "Hyderabad", mysuru: "Mysore", mysore: "Mysore", mangaluru: "Mangalore",
  mangalore: "Mangalore", trivandrum: "Thiruvananthapuram", thiruvananthapuram: "Thiruvananthapuram",
  cochin: "Kochi", kochi: "Kochi", ernakulam: "Kochi", peking: "Beijing", beijing: "Beijing",
  "new york city": "New York", nyc: "New York", "new york": "New York",
};

/** Well-known localities that belong to a bigger city. */
const AREAS: Record<string, string> = {
  // Bangalore
  "electronic city": "Bangalore", "electronics city": "Bangalore", "e city": "Bangalore",
  whitefield: "Bangalore", koramangala: "Bangalore", indiranagar: "Bangalore", "hsr layout": "Bangalore",
  jayanagar: "Bangalore", "jp nagar": "Bangalore", marathahalli: "Bangalore", hebbal: "Bangalore",
  yelahanka: "Bangalore", "mg road": "Bangalore", malleshwaram: "Bangalore", "btm layout": "Bangalore",
  bellandur: "Bangalore", sarjapur: "Bangalore", "sarjapur road": "Bangalore", devanahalli: "Bangalore",
  "kempegowda international airport": "Bangalore", "kr puram": "Bangalore", "rajajinagar": "Bangalore",
  "basavanagudi": "Bangalore", "bommanahalli": "Bangalore", "hosur road": "Bangalore", "domlur": "Bangalore",
  "ulsoor": "Bangalore", "banashankari": "Bangalore", "yeshwanthpur": "Bangalore", "majestic": "Bangalore",
  "outer ring road": "Bangalore", "manyata tech park": "Bangalore", "itpl": "Bangalore",
  // Mumbai
  andheri: "Mumbai", bandra: "Mumbai", powai: "Mumbai", juhu: "Mumbai", colaba: "Mumbai", worli: "Mumbai",
  "lower parel": "Mumbai", goregaon: "Mumbai", malad: "Mumbai", borivali: "Mumbai", vashi: "Mumbai",
  // Delhi NCR
  "connaught place": "Delhi", aerocity: "Delhi", "karol bagh": "Delhi", dwarka: "Delhi", saket: "Delhi",
  // Hyderabad
  "hitech city": "Hyderabad", "hi tech city": "Hyderabad", gachibowli: "Hyderabad", madhapur: "Hyderabad",
  "banjara hills": "Hyderabad", "jubilee hills": "Hyderabad", kondapur: "Hyderabad",
  // Chennai
  "t nagar": "Chennai", adyar: "Chennai", guindy: "Chennai", velachery: "Chennai", "omr": "Chennai",
  // Pune
  hinjewadi: "Pune", kharadi: "Pune", "koregaon park": "Pune", wakad: "Pune", "viman nagar": "Pune",
  // Beijing
  chaoyang: "Beijing", haidian: "Beijing", dongcheng: "Beijing", xicheng: "Beijing", sanlitun: "Beijing",
};

function key(s: string) {
  return s
    .toLowerCase()
    .replace(/\b\d{5,6}\b/g, " ") // pin / zip codes
    .replace(/[.,'"()\-_/]+/g, " ")
    .replace(/\b(city of|district|dist|municipality|metropolitan|metro|taluk|phase \d+|stage \d+)\b/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function titleCase(s: string) {
  return s.replace(/\s+/g, " ").trim().toLowerCase().replace(/\b\w/g, (c) => c.toUpperCase());
}

/** Return the real city for a captured city (and optional address). Empty string if unknown. */
export function canonicalCity(city?: string | null, address?: string | null): string {
  const k = key(city ?? "");
  if (k) {
    if (ALIASES[k]) return ALIASES[k];
    if (AREAS[k]) return AREAS[k];
    // "Electronic City, Bangalore" style values
    for (const part of k.split(/\s{0,}(?:,|\s-\s)\s{0,}/)) if (ALIASES[part]) return ALIASES[part];
    for (const [a, c] of Object.entries(ALIASES)) if (new RegExp(`\\b${a}\\b`).test(k)) return c;
    for (const [a, c] of Object.entries(AREAS)) if (new RegExp(`\\b${a}\\b`).test(k)) return c;
    return titleCase(k);
  }
  const ak = key(address ?? "");
  if (ak) {
    for (const [a, c] of Object.entries(ALIASES)) if (new RegExp(`\\b${a}\\b`).test(ak)) return c;
    for (const [a, c] of Object.entries(AREAS)) if (new RegExp(`\\b${a}\\b`).test(ak)) return c;
  }
  return "";
}
