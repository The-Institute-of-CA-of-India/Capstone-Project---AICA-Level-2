import { describe, it, expect } from "vitest";
import { demoRoute } from "./ai";
import { cityFromText, rankExperts } from "./matching";
import { SEED_USERS } from "@/data/seed";
import { userToExpert } from "./storage";

const experts = SEED_USERS.map(userToExpert);
const rank = (text: string) => {
  const r = demoRoute(text);
  return { r, m: rankExperts(experts, r, { textCity: cityFromText(text) }) };
};

describe("problem router (demo fallback)", () => {
  it("Chhattisgarhi GST notice -> Raipur CAs first", () => {
    const { r, m } = rank("मोला GST के नोटिस आए हे, का करना चाही?");
    expect(r.is_chhattisgarhi_likely).toBe(true);
    expect(r.domain_tags).toContain("GST Notice");
    expect(m.slice(0, 2).map((x) => x.expert.city)).toEqual(["Raipur", "Raipur"]);
  });
  it("Hinglish income tax scrutiny", () => {
    const { r } = rank("Mujhe income tax scrutiny ka notice aaya, reply kaise karu?");
    expect(r.detected_language).toBe("Hinglish");
    expect(r.domain_tags).toContain("Income Tax Scrutiny");
  });
  it("English incorporation in Bengaluru -> Bengaluru expert first", () => {
    const { r, m } = rank("I want to register a private limited company in Bengaluru");
    expect(r.detected_language).toBe("English");
    expect(r.domain_tags).toContain("ROC Incorporation");
    expect(m[0]?.expert.city).toBe("Bengaluru");
  });
});

describe("multi-domain routing", () => {
  it("Hindi house naksha -> Raipur architect first", () => {
    const { r, m } = rank("रायपुर में 30x50 प्लॉट पर मकान का नक्शा बनवाना है");
    expect(r.domain_tags).toContain("House Planning (Naksha)");
    expect(m[0]?.expert.category).toBe("architect");
    expect(m[0]?.expert.city).toBe("Raipur");
  });
  it("Chhattisgarhi paddy problem -> agriculture expert", () => {
    const { r, m } = rank("मोर धान के फसल म पत्ती पिवरा होवत हे, का करंव?");
    expect(r.domain_tags).toContain("Crop Advisory");
    expect(m[0]?.expert.category).toBe("agri");
  });
  it("Hinglish property dispute -> lawyer", () => {
    const { m } = rank("Zameen ke bantware ko lekar bhai se property dispute hai");
    expect(m[0]?.expert.category).toBe("lawyer");
  });
  it("mutual fund SIP -> SEBI RIA", () => {
    const { m } = rank("How should I start a mutual fund SIP for my child's education?");
    expect(m[0]?.expert.category).toBe("sebi");
  });
  it("wall cracks -> civil engineer", () => {
    const { m } = rank("घर की दीवार में दरार और सीलन आ रही है");
    expect(m[0]?.expert.category).toBe("civil");
  });
});

import { demoTriageQuestion } from "./ai";
describe("topic-specific intake questions", () => {
  it("agri asks about the crop, not deadlines", () => {
    const q = [0, 1, 2].map((i) => demoTriageQuestion("Hindi", i, "agri")).join(" ");
    expect(q).toContain("फसल");
    expect(q).not.toMatch(/अंतिम तिथि|नोटिस/);
  });
  it("architect asks about the plot; CA still asks about the notice", () => {
    expect(demoTriageQuestion("English", 0, "architect")).toMatch(/plot size/i);
    expect(demoTriageQuestion("English", 0, "ca")).toMatch(/notice/i);
  });
});
