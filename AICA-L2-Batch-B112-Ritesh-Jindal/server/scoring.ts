import type {
  AssessmentBreakdown,
  CriterionEvidenceResult,
  EvidenceMatchLevel,
  FitLabel,
  JobCriteria,
  LocationAssessmentResult,
  LocationMatchStatus,
  MandatoryEligibility,
  QualificationEvidenceResult,
  QualificationGroup,
  QualificationOutcome,
} from '../src/types.js';

export const SCORING_RULES_VERSION = 3;

export const BASE_WEIGHTS = {
  skills: 35,
  responsibilitiesExperience: 30,
  qualifications: 25,
  location: 10,
} as const;

/**
 * Documented points rule for evidence levels within skills and responsibilities/experience:
 * - demonstrated: 100% credit (concrete hands-on project/task/deliverable evidence)
 * - partial: 60% credit (transferable, adjacent, or assisted/partial evidence)
 * - bare_mention: 25% credit (listed in a skills block or brief mention without hands-on context)
 * - none: 0% credit (no supporting evidence)
 * - needs_verification: 0% credit (ambiguous/unverified; tracked as unconfirmed points)
 */
export const EVIDENCE_LEVEL_MULTIPLIER: Record<EvidenceMatchLevel, number> = {
  demonstrated: 1.0,
  partial: 0.6,
  bare_mention: 0.25,
  none: 0.0,
  needs_verification: 0.0,
};

export const ALLOWED_MATCH_LEVELS = new Set<EvidenceMatchLevel>([
  'demonstrated',
  'partial',
  'bare_mention',
  'none',
  'needs_verification',
]);

export const ALLOWED_QUAL_OUTCOMES = new Set<QualificationOutcome>([
  'met',
  'unmet',
  'needs_verification',
  'partial',
]);

export const ALLOWED_CITY_STATUSES = new Set<'explicit' | 'ambiguous' | 'missing'>([
  'explicit',
  'ambiguous',
  'missing',
]);

/**
 * Required/mandatory criteria receive double weight compared to preferred criteria within the same category.
 */
export const PRIORITY_WEIGHT = {
  required: 2.0,
  preferred: 1.0,
  mandatory: 2.0,
} as const;

export const ASSESSMENT_DISCLAIMER =
  'Candidate-reported résumé evidence only; not independent credential verification. Shortlist and hiring decisions remain with the recruiter.';

// --- Raw Gemini Evidence Contract (validated before scoring) ---

export interface RawCriterionFinding {
  criterionId: string;
  matchLevel: EvidenceMatchLevel;
  explanation: string;
  excerpt: string | null;
  locationRef: string | null;
}

export interface RawCandidateCredential {
  credentialName: string;
  status: 'completed' | 'pursuing' | 'partial' | 'articleship_only' | 'ambiguous';
  excerpt: string | null;
  locationRef: string | null;
}

export interface RawQualificationItemAssessment {
  item: string;
  outcome: 'met' | 'unmet' | 'needs_verification';
  excerpt?: string | null;
}

export interface RawQualificationFinding {
  groupId: string;
  outcome: QualificationOutcome;
  detectedCredentials: string[];
  explanation: string;
  excerpt: string | null;
  locationRef: string | null;
  itemAssessments?: RawQualificationItemAssessment[];
}

export interface RawLocationFinding {
  currentCity: string | null;
  currentCityStatus: 'explicit' | 'ambiguous' | 'missing';
  supportingExcerpt: string | null;
  locationRef: string | null;
  isOnlyPastEmployerOrCollege: boolean;
  willingnessToRelocate: string | null;
  relocationExcerpt: string | null;
}

export interface RawGeminiEvidence {
  summary: string;
  experienceDetected: string;
  qualificationsDetected: string;
  skillFindings: RawCriterionFinding[];
  responsibilityFindings: RawCriterionFinding[];
  experienceFindings: RawCriterionFinding[];
  qualificationFindings: RawQualificationFinding[];
  candidateCredentials: RawCandidateCredential[];
  locationFinding: RawLocationFinding;
}

// --- Normalization & Strict Contiguous Word-Boundary Verification ---

export function normalizeTextForMatch(input: string): string {
  return input
    .toLowerCase()
    .replace(/[\u2018\u2019\u201c\u201d]/g, "'")
    .replace(/[\u2013\u2014]/g, '-')
    .replace(/[^a-z0-9'\s]/g, ' ')
    .replace(/'+/g, "'")
    .replace(/(^|\s)'+|'+(\s|$)/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

interface SourceToken {
  text: string;
  start: number;
  end: number;
}

function tokenizeWithOffsets(raw: string): SourceToken[] {
  const tokens: SourceToken[] = [];
  const regex = /[a-zA-Z0-9]+(?:['\u2018\u2019][a-zA-Z0-9]+)*/g;
  let match: RegExpExecArray | null;
  while ((match = regex.exec(raw)) !== null) {
    tokens.push({
      text: match[0].toLowerCase().replace(/[\u2018\u2019]/g, "'"),
      start: match.index,
      end: match.index + match[0].length,
    });
  }
  return tokens;
}

function extractEnclosingPassage(sourceText: string, start: number, end: number): string {
  // Expand backward to sentence/line boundary (newline, period+space, bullet)
  let s = start;
  while (s > 0) {
    const ch = sourceText[s - 1];
    if (ch === '\n' || ch === '\r') break;
    if ((ch === '.' || ch === '!' || ch === '?') && /\s/.test(sourceText[s] || '')) {
      break;
    }
    if (start - s > 220) break;
    s--;
  }

  let e = end;
  while (e < sourceText.length) {
    const ch = sourceText[e];
    if (ch === '\n' || ch === '\r') break;
    if (ch === '.' || ch === '!' || ch === '?') {
      e++;
      break;
    }
    if (e - end > 220) break;
    e++;
  }

  return sourceText.slice(s, e).replace(/\s+/g, ' ').trim();
}

export interface ExcerptVerificationDetail {
  matched: boolean;
  matchedPassage: string | null;
  surroundingContext: string | null;
  startIndex: number;
  endIndex: number;
}

/**
 * Strictly verifies that a quoted excerpt occurs as a CONTIGUOUS word-boundary token sequence
 * in sourceText. Tolerates harmless punctuation/whitespace/newline differences, but NEVER skips
 * intervening words (e.g. "I led statutory audit" will NOT match "I never led statutory audit").
 */
export function verifyExcerptInSourceDetailed(
  excerpt: string | null | undefined,
  sourceText: string
): ExcerptVerificationDetail {
  if (!excerpt || !excerpt.trim() || !sourceText || !sourceText.trim()) {
    return { matched: false, matchedPassage: null, surroundingContext: null, startIndex: -1, endIndex: -1 };
  }

  const sourceTokens = tokenizeWithOffsets(sourceText);
  if (sourceTokens.length === 0) {
    return { matched: false, matchedPassage: null, surroundingContext: null, startIndex: -1, endIndex: -1 };
  }

  const findContiguousTokens = (
    needleTokens: SourceToken[],
    fromTokenIndex: number = 0
  ): { firstIdx: number; lastIdx: number } | null => {
    if (needleTokens.length === 0) return null;
    const nLen = needleTokens.length;
    const limit = sourceTokens.length - nLen;
    for (let i = fromTokenIndex; i <= limit; i++) {
      let ok = true;
      for (let j = 0; j < nLen; j++) {
        if (sourceTokens[i + j].text !== needleTokens[j].text) {
          ok = false;
          break;
        }
      }
      if (ok) {
        return { firstIdx: i, lastIdx: i + nLen - 1 };
      }
    }
    return null;
  };

  // 1. Direct contiguous token sequence match
  const excerptTokens = tokenizeWithOffsets(excerpt);
  if (excerptTokens.length === 0) {
    return { matched: false, matchedPassage: null, surroundingContext: null, startIndex: -1, endIndex: -1 };
  }

  // Require at least 2 characters total
  const joinedLen = excerptTokens.reduce((acc, t) => acc + t.text.length, 0);
  if (joinedLen < 2) {
    return { matched: false, matchedPassage: null, surroundingContext: null, startIndex: -1, endIndex: -1 };
  }

  const direct = findContiguousTokens(excerptTokens, 0);
  if (direct) {
    const startChar = sourceTokens[direct.firstIdx].start;
    const endChar = sourceTokens[direct.lastIdx].end;
    const matchedPassage = sourceText.slice(startChar, endChar).replace(/\s+/g, ' ').trim();
    const surroundingContext = extractEnclosingPassage(sourceText, startChar, endChar);
    return {
      matched: true,
      matchedPassage,
      surroundingContext,
      startIndex: startChar,
      endIndex: endChar,
    };
  }

  // 2. If Gemini explicitly joined two verbatim snippets with "..." or "…", verify EACH segment contiguously in order
  //    AND reject if an intervening word between segments is a negation word (e.g., "I ... led" skipping "never")!
  const rawSegments = excerpt
    .split(/\.\.\.|…/)
    .map((s) => s.trim())
    .filter((s) => s.length > 0);
  if (rawSegments.length >= 2 && rawSegments.length <= 3) {
    const segTokenLists = rawSegments.map((s) => tokenizeWithOffsets(s));
    if (segTokenLists.every((list) => list.length >= 2)) {
      let cursor = 0;
      const spans: Array<{ firstIdx: number; lastIdx: number }> = [];
      let allMatched = true;
      for (const segTokens of segTokenLists) {
        const hit = findContiguousTokens(segTokens, cursor);
        if (!hit) {
          allMatched = false;
          break;
        }
        // Check skipped tokens between previous segment and this segment for negation!
        if (spans.length > 0) {
          const prevEnd = spans[spans.length - 1].lastIdx;
          const gapTokens = sourceTokens.slice(prevEnd + 1, hit.firstIdx).map((t) => t.text).join(' ');
          if (hasNegationMarker(gapTokens)) {
            allMatched = false;
            break;
          }
        }
        spans.push(hit);
        cursor = hit.lastIdx + 1;
      }
      if (allMatched && spans.length > 0) {
        const startChar = sourceTokens[spans[0].firstIdx].start;
        const endChar = sourceTokens[spans[spans.length - 1].lastIdx].end;
        // Keep the actual contiguous source passage if reasonably short, otherwise join actual segments
        const actualPassage =
          endChar - startChar <= 320
            ? sourceText.slice(startChar, endChar).replace(/\s+/g, ' ').trim()
            : spans
                .map((sp) =>
                  sourceText
                    .slice(sourceTokens[sp.firstIdx].start, sourceTokens[sp.lastIdx].end)
                    .replace(/\s+/g, ' ')
                    .trim()
                )
                .join(' ... ');
        const surroundingContext = extractEnclosingPassage(sourceText, startChar, endChar);
        return {
          matched: true,
          matchedPassage: actualPassage,
          surroundingContext,
          startIndex: startChar,
          endIndex: endChar,
        };
      }
    }
  }

  return { matched: false, matchedPassage: null, surroundingContext: null, startIndex: -1, endIndex: -1 };
}

export function verifyExcerptInSource(excerpt: string | null | undefined, sourceText: string): boolean {
  return verifyExcerptInSourceDetailed(excerpt, sourceText).matched;
}

// --- Negation, Contradiction & Attribution Guard ---

const NEGATION_PATTERN =
  /\b(never|no\s+experience|no\s+exposure|no\s+prior|no\s+direct|no\s+hands[\s-]*on|zero\s+experience|lack(?:s|ed|ing)?\s+(?:experience|exposure|knowledge|proficiency)?|without\s+(?:any\s+)?(?:experience|exposure|direct|hands[\s-]*on)?|haven't|have\s+not|hasn't|has\s+not|didn't|did\s+not|don't|do\s+not|cannot|can't|couldn't|could\s+not|unfamiliar\s+with|unable\s+to|not\s+(?:led|handled|managed|performed|executed|worked|completed|qualified|experienced|familiar|proficient|involved|responsible)|non[\s-]*ca\b|neither\b|nor\b)\b/i;

function hasNegationMarker(text: string): boolean {
  if (!text) return false;
  // Ignore harmless accounting/audit positive idioms like "not only ... but also" or "no audit qualifications"
  const scrubbed = text
    .replace(/\bnot\s+only\b/gi, ' ')
    .replace(/\bno\s+(?:audit\s+)?(?:qualifications?|exceptions?|discrepancies|errors|material\s+weakness(?:es)?)\b/gi, ' ')
    .replace(/\bwithout\s+(?:any\s+)?(?:errors?|delays?|exceptions?|supervision)\b/gi, ' ');
  return NEGATION_PATTERN.test(scrubbed);
}

const THIRD_PARTY_ONLY_PATTERN =
  /\b(?:my\s+(?:manager|partner|boss|supervisor|lead|colleague|team\s+lead)|the\s+(?:partner|manager|supervisor)\s+(?:led|handled|managed|performed|executed)|worked\s+(?:only\s+)?in\s+an?\s+unrelated|observed\s+others|never\s+personally)\b/i;

export interface PositiveEvidenceCheckResult {
  status: 'verified' | 'contradicted' | 'unverified';
  actualPassage: string | null;
  note: string | null;
}

/**
 * Verifies a positive skill / responsibility / experience finding against sourceText:
 * 1. Excerpt must occur as a contiguous word-boundary token sequence in sourceText.
 * 2. Inspects the full enclosing sentence/clause around the match for negation or non-candidate attribution.
 * 3. Returns the actual supporting passage from sourceText so the recruiter sees authentic context.
 */
export function verifyPositiveCriterionEvidence(
  excerpt: string | null | undefined,
  sourceText: string,
  claimedMatchLevel: EvidenceMatchLevel
): PositiveEvidenceCheckResult {
  const detail = verifyExcerptInSourceDetailed(excerpt, sourceText);
  if (!detail.matched) {
    return {
      status: 'unverified',
      actualPassage: null,
      note: 'Quoted excerpt could not be matched contiguously in the extracted document; points withheld pending manual verification.',
    };
  }

  const context = detail.surroundingContext || detail.matchedPassage || '';

  // Check if the clause containing the matched span negates the claimed skill/experience
  // Split context on clause connectors like "but", "however", ";" to inspect the clause that actually holds matchedPassage
  const clauses = context.split(/(?:\s*;\s*|\bhowever\b|\balthough\b|\bwhereas\b)/i);
  const normMatched = normalizeTextForMatch(detail.matchedPassage || '');
  const relevantClause =
    clauses.find((c) => normalizeTextForMatch(c).includes(normMatched)) || context;

  // Also check if a negation precedes the matched span inside the same clause
  if (hasNegationMarker(relevantClause)) {
    return {
      status: 'contradicted',
      actualPassage: context,
      note: 'Source passage negates or contradicts this claim; no positive credit awarded.',
    };
  }

  // For 'demonstrated' claims, guard against third-party-only attribution (e.g. "My manager led statutory audits")
  if (claimedMatchLevel === 'demonstrated' && THIRD_PARTY_ONLY_PATTERN.test(relevantClause)) {
    return {
      status: 'contradicted',
      actualPassage: context,
      note: 'Source passage attributes this activity to someone else rather than the candidate; no demonstrated credit awarded.',
    };
  }

  // Always prefer returning the full enclosing context if it's concise so recruiter sees complete meaning
  const displayPassage =
    context && context.length <= 280 ? context : detail.matchedPassage;

  return {
    status: 'verified',
    actualPassage: displayPassage,
    note: null,
  };
}

// --- Indian City Variant Normalization & Strict Location Verification ---

const CITY_SYNONYM_MAP: Record<string, string> = {
  bombay: 'mumbai',
  mumbai: 'mumbai',
  'greater mumbai': 'mumbai',
  'mumbai suburban': 'mumbai',
  'mumbai metropolitan': 'mumbai',
  'new mumbai': 'navi mumbai',
  'navi mumbai': 'navi mumbai',
  navimumbai: 'navi mumbai',
  thane: 'thane',
  'thane west': 'thane',
  'thane east': 'thane',
  bangalore: 'bengaluru',
  bengaluru: 'bengaluru',
  blr: 'bengaluru',
  gurgaon: 'gurugram',
  gurugram: 'gurugram',
  poona: 'pune',
  pune: 'pune',
  pimpri: 'pimpri-chinchwad',
  'pimpri chinchwad': 'pimpri-chinchwad',
  madras: 'chennai',
  chennai: 'chennai',
  calcutta: 'kolkata',
  kolkata: 'kolkata',
  'new delhi': 'delhi',
  delhi: 'delhi',
  noida: 'noida',
  'greater noida': 'greater noida',
  ghaziabad: 'ghaziabad',
  faridabad: 'faridabad',
  baroda: 'vadodara',
  vadodara: 'vadodara',
  cochin: 'kochi',
  kochi: 'kochi',
  trivandrum: 'thiruvananthapuram',
  thiruvananthapuram: 'thiruvananthapuram',
  mysore: 'mysuru',
  mysuru: 'mysuru',
  vizag: 'visakhapatnam',
  visakhapatnam: 'visakhapatnam',
  hyderabad: 'hyderabad',
  secunderabad: 'secunderabad',
  ahmedabad: 'ahmedabad',
  amdavad: 'ahmedabad',
  gandhinagar: 'gandhinagar',
  jaipur: 'jaipur',
  surat: 'surat',
  indore: 'indore',
  nagpur: 'nagpur',
  chandigarh: 'chandigarh',
  mohali: 'mohali',
  panchkula: 'panchkula',
  lucknow: 'lucknow',
  coimbatore: 'coimbatore',
  mangalore: 'mangaluru',
  mangaluru: 'mangaluru',
  nasik: 'nashik',
  nashik: 'nashik',
};

export function normalizeCityName(raw: string | null | undefined): string {
  if (!raw) return '';
  const cleaned = raw
    .toLowerCase()
    .replace(
      /\b(india|maharashtra|karnataka|gujarat|tamil nadu|telangana|west bengal|uttar pradesh|haryana|rajasthan|kerala|madhya pradesh|punjab|delhi ncr|ncr)\b/g,
      ''
    )
    .replace(/[(),.|\-/]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();

  if (CITY_SYNONYM_MAP[cleaned]) {
    return CITY_SYNONYM_MAP[cleaned];
  }

  for (const [alias, canonical] of Object.entries(CITY_SYNONYM_MAP)) {
    if (cleaned === alias) return canonical;
  }

  const firstSegment = raw
    .split(',')[0]
    .toLowerCase()
    .replace(/[^a-z\s]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  if (CITY_SYNONYM_MAP[firstSegment]) {
    return CITY_SYNONYM_MAP[firstSegment];
  }

  return cleaned || firstSegment;
}

function getCityAliasesForCanonical(cityRaw: string): string[] {
  const canonical = normalizeCityName(cityRaw);
  const aliases = new Set<string>();
  const rawNorm = normalizeTextForMatch(cityRaw);
  if (rawNorm) aliases.add(rawNorm);
  if (canonical) aliases.add(normalizeTextForMatch(canonical));
  for (const [alias, target] of Object.entries(CITY_SYNONYM_MAP)) {
    if (target === canonical) {
      aliases.add(normalizeTextForMatch(alias));
    }
  }
  return Array.from(aliases).filter((a) => a.length >= 2);
}

const RELOCATION_ONLY_PASSAGE_PATTERN =
  /\b(willing\s+to\s+relocate|open\s+to\s+relocat(?:e|ing|ion)|ready\s+to\s+relocate|preferred\s+location|looking\s+for\s+roles?\s+in|seeking\s+opportunities\s+in)\b/i;

const EMPLOYER_OR_COLLEGE_ONLY_PATTERN =
  /\b(university|college|institute|school|pvt\.?\s*ltd\.?|private\s+limited|llp|associates|& co\.?|client\s+site|project\s+location|headquartered|branch\s+at)\b/i;

const EXPLICIT_RESIDENCE_CUE_PATTERN =
  /\b(current\s+(?:city|location|residence|address)|residing\s+(?:in|at)|based\s+(?:in|out\s+of)|lives?\s+in|residence|address|location\s*:|city\s*:|home\s*town|domicile)\b/i;

/**
 * Verifies that a model's claimed currentCity is genuinely supported by its quoted passage:
 * - Excerpt must match sourceText contiguously.
 * - Claimed city (or a recognized alias like Bombay -> Mumbai) MUST actually appear in the verified passage!
 *   (So a quote saying "Current city: Pune" CANNOT support a model claim of "Thane".)
 * - Rejects passages that are purely willingness-to-relocate or employer/college addresses without residence cues.
 */
export function verifyLocationClaimAgainstSource(
  rawLoc: RawLocationFinding,
  sourceText: string
): {
  valid: boolean;
  actualPassage: string | null;
  reason: string | null;
} {
  if (rawLoc.currentCityStatus !== 'explicit' || !rawLoc.currentCity?.trim()) {
    return { valid: false, actualPassage: null, reason: null };
  }
  if (rawLoc.isOnlyPastEmployerOrCollege) {
    return {
      valid: false,
      actualPassage: null,
      reason:
        'No explicitly stated current city found (past employer, college, or client/project locations do not establish current residence).',
    };
  }

  const detail = verifyExcerptInSourceDetailed(rawLoc.supportingExcerpt, sourceText);
  if (!detail.matched) {
    return {
      valid: false,
      actualPassage: null,
      reason: 'Location quote could not be verified in the extracted document; treated as Location unknown.',
    };
  }

  const matchedPassage = detail.matchedPassage || '';
  const enclosing = detail.surroundingContext || matchedPassage;
  const normMatched = normalizeTextForMatch(matchedPassage);

  // 1. Claimed city (or recognized alias) MUST appear as a whole-word boundary match inside the verified excerpt!
  const aliases = getCityAliasesForCanonical(rawLoc.currentCity);
  const cityMentionedInExcerpt = aliases.some((alias) => {
    const escaped = alias.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    return new RegExp(`(?:^|\\s)${escaped}(?:\\s|$)`, 'i').test(normMatched);
  });

  if (!cityMentionedInExcerpt) {
    return {
      valid: false,
      actualPassage: enclosing,
      reason: `Supporting passage "${matchedPassage}" does not state claimed city "${rawLoc.currentCity}"; treated as Location unknown.`,
    };
  }

  // 2. Reject if the passage is purely a willingness-to-relocate statement (not current residence!)
  if (RELOCATION_ONLY_PASSAGE_PATTERN.test(enclosing) && !EXPLICIT_RESIDENCE_CUE_PATTERN.test(enclosing)) {
    return {
      valid: false,
      actualPassage: enclosing,
      reason:
        'Quoted passage describes willingness to relocate or preferred location rather than current residence; treated as Location unknown.',
    };
  }

  // 3. Reject if the passage is clearly an employer/college/client address without an explicit current-residence cue
  if (EMPLOYER_OR_COLLEGE_ONLY_PATTERN.test(enclosing) && !EXPLICIT_RESIDENCE_CUE_PATTERN.test(enclosing)) {
    return {
      valid: false,
      actualPassage: enclosing,
      reason:
        'Quoted passage refers to an employer, college, or client location rather than current residence; treated as Location unknown.',
    };
  }

  // 4. Reject explicit negation of residence (e.g. "not based in Mumbai", "no longer living in Thane")
  if (/\b(not\s+(?:based|residing|living|located)\s+in|no\s+longer\s+(?:in|based\s+in|living\s+in)|previously\s+(?:in|based\s+in))\b/i.test(enclosing)) {
    return {
      valid: false,
      actualPassage: enclosing,
      reason: 'Quoted passage negates or describes past residence rather than current city; treated as Location unknown.',
    };
  }

  return {
    valid: true,
    actualPassage: enclosing.length <= 260 ? enclosing : matchedPassage,
    reason: null,
  };
}

// --- Indian Qualification Canonicalization & Deterministic Verification ---

type CanonicalQual =
  | 'qualified_ca'
  | 'ca_finalist'
  | 'ca_inter'
  | 'ca_articleship'
  | 'any_graduate'
  | 'bcom'
  | 'mcom'
  | 'ba'
  | 'bsc'
  | 'bba'
  | 'btech'
  | 'bca'
  | 'mba'
  | 'cma'
  | 'cs'
  | 'cpa'
  | 'acca'
  | 'cfa'
  | 'llb'
  | 'other';

const GRADUATE_DEGREES: Set<CanonicalQual> = new Set([
  'bcom',
  'mcom',
  'ba',
  'bsc',
  'bba',
  'btech',
  'bca',
  'mba',
  'llb',
  'any_graduate',
]);

export function canonicalizeQualificationName(raw: string): CanonicalQual {
  const s = raw.toLowerCase().replace(/\./g, '').replace(/\s+/g, ' ').trim();

  // Order matters: distinguish CA Inter / Finalist / Articleship BEFORE Qualified CA
  if (/\b(articleship|article\s*assistant|article\s*trainee|ca\s*intern|worked\s+under\s+(a\s+)?ca)\b/i.test(s)) {
    return 'ca_articleship';
  }
  if (
    /\b(ca\s*inter|ca\s*intermediate|ipcc|pe[\s-]*ii|pcc|semi[\s-]*qualified\s*ca|semi[\s-]*qualified)\b/i.test(s)
  ) {
    return 'ca_inter';
  }
  if (
    /\b(ca\s*finalist|ca\s*final|pursuing\s*ca|appearing\s*(for\s*)?ca\s*final|ca\s*final\s*(group|student|candidate|pending|pursuing))\b/i.test(
      s
    ) &&
    !/\b(cleared\s*ca\s*final\s*both|qualified\s*ca|chartered\s*accountant\s*\(icai\)|icai\s*member|\baca\b|\bfca\b)\b/i.test(
      s
    )
  ) {
    return 'ca_finalist';
  }
  if (
    /\b(qualified\s*ca|qualified\s*chartered\s*accountant|chartered\s*accountant|\baca\b|\bfca\b|icai\s*member|fellow\s*chartered\s*accountant|associate\s*chartered\s*accountant)\b/i.test(
      s
    ) ||
    s === 'ca'
  ) {
    return 'qualified_ca';
  }

  if (
    /\b(any\s*graduate|any\s*graduation|graduate\s*in\s*any|bachelor'?s?\s*degree\s*\(any\)|any\s*bachelor|graduation\s*\(any\))\b/i.test(
      s
    ) ||
    s === 'graduate'
  ) {
    return 'any_graduate';
  }
  if (/\b(m\s*com|mcom|master\s*of\s*commerce)\b/i.test(s)) return 'mcom';
  if (/\b(b\s*com|bcom|bachelor\s*of\s*commerce)\b/i.test(s)) return 'bcom';
  if (/\b(b\s*a\b|bachelor\s*of\s*arts)\b/i.test(s)) return 'ba';
  if (/\b(b\s*sc|bsc|bachelor\s*of\s*science)\b/i.test(s)) return 'bsc';
  if (/\b(bba|bms|bachelor\s*of\s*business|bachelor\s*of\s*management)\b/i.test(s)) return 'bba';
  if (/\b(b\s*tech|btech|\bb\s*e\b|bachelor\s*of\s*technology|bachelor\s*of\s*engineering|m\s*tech|mtech)\b/i.test(s)) {
    return 'btech';
  }
  if (/\b(bca|mca|bachelor\s*of\s*computer|master\s*of\s*computer)\b/i.test(s)) return 'bca';
  if (/\b(mba|pgdm|master\s*of\s*business)\b/i.test(s)) return 'mba';
  if (/\b(cma|icwa|icwai|cost\s*and\s*management\s*accountant)\b/i.test(s)) return 'cma';
  if (/\b(company\s*secretary|\bcs\b|icsi)\b/i.test(s)) return 'cs';
  if (/\b(cpa|certified\s*public\s*accountant)\b/i.test(s)) return 'cpa';
  if (/\b(acca)\b/i.test(s)) return 'acca';
  if (/\b(cfa)\b/i.test(s)) return 'cfa';
  if (/\b(llb|ll\s*b|bachelor\s*of\s*law)\b/i.test(s)) return 'llb';

  return 'other';
}

function passageMentionsCanonicalQual(passage: string, canon: CanonicalQual, rawName: string): boolean {
  const s = passage.toLowerCase().replace(/\./g, '').replace(/\s+/g, ' ');
  switch (canon) {
    case 'qualified_ca':
      return /\b(chartered\s*accountant|qualified\s*ca|icai|\baca\b|\bfca\b|\bca\b)\b/i.test(s);
    case 'ca_finalist':
      return /\b(ca\s*final|ca\s*finalist|pursuing\s*ca|appearing.*ca)\b/i.test(s);
    case 'ca_inter':
      return /\b(ca\s*inter|intermediate|ipcc|semi[\s-]*qualified)\b/i.test(s);
    case 'ca_articleship':
      return /\b(articleship|article\s*assistant|article\s*trainee|under\s+(a\s+)?ca)\b/i.test(s);
    case 'bcom':
      return /\b(b\s*com|bcom|bachelor\s*of\s*commerce)\b/i.test(s);
    case 'mcom':
      return /\b(m\s*com|mcom|master\s*of\s*commerce)\b/i.test(s);
    case 'ba':
      return /\b(b\s*a\b|bachelor\s*of\s*arts)\b/i.test(s);
    case 'bsc':
      return /\b(b\s*sc|bsc|bachelor\s*of\s*science)\b/i.test(s);
    case 'bba':
      return /\b(bba|bms|bachelor\s*of\s*business|bachelor\s*of\s*management)\b/i.test(s);
    case 'btech':
      return /\b(b\s*tech|btech|\bb\s*e\b|bachelor\s*of\s*technology|bachelor\s*of\s*engineering|m\s*tech|mtech)\b/i.test(s);
    case 'bca':
      return /\b(bca|mca|computer\s*applications?)\b/i.test(s);
    case 'mba':
      return /\b(mba|pgdm|master\s*of\s*business)\b/i.test(s);
    case 'cma':
      return /\b(cma|icwa|icwai|cost\s*and\s*management)\b/i.test(s);
    case 'cs':
      return /\b(company\s*secretary|\bcs\b|icsi)\b/i.test(s);
    case 'cpa':
      return /\b(cpa|certified\s*public\s*accountant)\b/i.test(s);
    case 'acca':
      return /\b(acca)\b/i.test(s);
    case 'cfa':
      return /\b(cfa)\b/i.test(s);
    case 'llb':
      return /\b(llb|ll\s*b|bachelor\s*of\s*law)\b/i.test(s);
    case 'any_graduate':
      return /\b(bachelor|master|graduate|graduation|degree|b\s*com|b\s*a\b|b\s*sc|b\s*tech|bba|bca|m\s*com|mba|llb)\b/i.test(s);
    default: {
      const tokens = normalizeTextForMatch(rawName)
        .split(' ')
        .filter((t) => t.length >= 2);
      return tokens.length > 0 && tokens.some((t) => s.includes(t));
    }
  }
}

export interface VerifiedCredential {
  cred: RawCandidateCredential;
  actualPassage: string;
}

export function verifyCandidateCredentialAgainstSource(
  cred: RawCandidateCredential,
  sourceText: string
): VerifiedCredential | null {
  const detail = verifyExcerptInSourceDetailed(cred.excerpt, sourceText);
  if (!detail.matched) return null;
  const enclosing = detail.surroundingContext || detail.matchedPassage || '';
  const credCanon = canonicalizeQualificationName(cred.credentialName);

  // Ensure the quoted source passage genuinely mentions the claimed credential (or alias)
  if (!passageMentionsCanonicalQual(enclosing, credCanon, cred.credentialName)) {
    return null;
  }

  return {
    cred,
    actualPassage: enclosing.length <= 280 ? enclosing : detail.matchedPassage || enclosing,
  };
}

function doesCandidateCredentialSatisfyTarget(
  targetRaw: string,
  verified: VerifiedCredential
): 'met' | 'unmet_explicit' | 'none' {
  const { cred, actualPassage } = verified;
  const targetCanon = canonicalizeQualificationName(targetRaw);
  const credCanon = canonicalizeQualificationName(cred.credentialName);
  const passageLower = actualPassage.toLowerCase();

  const excerptNegatesCompletion =
    /\b(not\s+(?:a\s+)?(?:qualified\s+)?(?:ca|chartered\s+accountant|mba|graduate)|non[\s-]*ca|did\s+not\s+complete|never\s+completed|dropped\s+out|failed\s+(?:ca|final|both\s+groups))\b/i.test(
      passageLower
    );

  // Safety guard: pursuing / appearing / articleship / worked under a CA NEVER satisfies a completed qualification
  const excerptIndicatesPursuing =
    /\b(pursuing|appearing|enrolled|pending|student|currently\s+studying|final\s+year\s+student|awaiting\s+results?|finalist)\b/i.test(
      passageLower
    ) &&
    !/\b(completed\s+(?:ca|both\s+groups|degree)|passed\s+both\s+groups|qualified\s+ca|qualified\s+chartered\s+accountant|membership\s+no|m\.?\s*no\.?|\baca\b|\bfca\b|graduated)\b/i.test(
      passageLower
    );

  const excerptIndicatesOnlyWorkedAtCaFirm =
    /\b(worked\s+under\s+(a\s+)?ca|reporting\s+to\s+(a\s+)?ca|article\s+assistant|articleship|trainee\s+at)\b/i.test(
      passageLower
    ) &&
    !/\b(qualified\s+ca|qualified\s+chartered\s+accountant|icai\s+member|membership\s+no|m\.?\s*no\.?|\baca\b|\bfca\b)\b/i.test(
      passageLower
    );

  // Target is Qualified CA
  if (targetCanon === 'qualified_ca') {
    if (
      credCanon === 'qualified_ca' &&
      cred.status === 'completed' &&
      !excerptNegatesCompletion &&
      !excerptIndicatesPursuing &&
      !excerptIndicatesOnlyWorkedAtCaFirm
    ) {
      return 'met';
    }
    if (
      credCanon === 'ca_finalist' ||
      credCanon === 'ca_inter' ||
      credCanon === 'ca_articleship' ||
      (credCanon === 'qualified_ca' &&
        (cred.status === 'pursuing' ||
          cred.status === 'partial' ||
          cred.status === 'articleship_only' ||
          excerptNegatesCompletion ||
          excerptIndicatesPursuing ||
          excerptIndicatesOnlyWorkedAtCaFirm))
    ) {
      return 'unmet_explicit';
    }
    return 'none';
  }

  // Target is Any Graduate
  if (targetCanon === 'any_graduate') {
    if (cred.status === 'completed' && !excerptNegatesCompletion && !excerptIndicatesPursuing) {
      if (
        GRADUATE_DEGREES.has(credCanon) ||
        /\b(bachelor|master|graduate|degree|b\.?com|b\.?a\b|b\.?sc|b\.?tech|b\.?e\b|bba|bca|m\.?com|mba|m\.?sc|m\.?a\b|llb)\b/i.test(
          cred.credentialName
        )
      ) {
        return 'met';
      }
    }
    return 'none';
  }

  // Specific named qualification match (B.Com == Bachelor of Commerce, M.Com == Master of Commerce, etc.)
  if (targetCanon !== 'other' && credCanon === targetCanon) {
    if (cred.status === 'completed' && !excerptNegatesCompletion && !excerptIndicatesPursuing) {
      return 'met';
    }
    if (
      cred.status === 'pursuing' ||
      cred.status === 'partial' ||
      excerptNegatesCompletion ||
      excerptIndicatesPursuing
    ) {
      return 'unmet_explicit';
    }
  }

  // Fallback for 'other' custom qualifications (e.g. "Diploma in IFRS", "DISA")
  if (targetCanon === 'other') {
    const normTarget = normalizeTextForMatch(targetRaw);
    const normCred = normalizeTextForMatch(cred.credentialName);
    if (normTarget.length >= 2 && (normCred === normTarget || normCred.includes(normTarget) || normTarget.includes(normCred))) {
      if (cred.status === 'completed' && !excerptNegatesCompletion && !excerptIndicatesPursuing) return 'met';
      if (cred.status === 'pursuing' || cred.status === 'partial' || excerptNegatesCompletion) return 'unmet_explicit';
    }
  }

  return 'none';
}

// --- Smart Deduplication Across Skills & Responsibilities ---

/**
 * Deduplicates ONLY genuine duplicates (same normalized concept, ignoring trivial leading wrappers
 * like "Experience in ..." or "Knowledge of ...").
 * Retains distinct responsibilities mentioning a skill (e.g. "Internal audit" skill AND
 * "Present internal audit findings to the audit committee" responsibility are BOTH retained!).
 * Always preserves Internal Audit and Statutory Audit as separate skills.
 */
export function deduplicateJobCriteria(criteria: JobCriteria): {
  deduped: JobCriteria;
  deduplicatedNotes: string[];
} {
  const notes: string[] = [];

  const canonicalConceptKey = (text: string): string => {
    let norm = normalizeTextForMatch(text);
    // Strip ONLY trivial generic skill wrappers, never substantive actions/verbs like "present ... to the audit committee"
    norm = norm
      .replace(
        /^(?:strong|good|solid|practical|working|hands\s+on|deep|proven)?\s*(?:experience|knowledge|proficiency|expertise|skills?|background)\s+(?:in|of|with)\s+/i,
        ''
      )
      .replace(/\s+(?:skills?|expertise|knowledge|proficiency)$/i, '')
      .replace(/\s+/g, ' ')
      .trim();
    return norm;
  };

  // 1. Deduplicate within skills (preferring 'required' if duplicate)
  const skillMap = new Map<string, JobCriteria['skills'][number]>();
  for (const sk of criteria.skills || []) {
    const key = canonicalConceptKey(sk.name);
    if (!key) continue;
    const existing = skillMap.get(key);
    if (!existing) {
      skillMap.set(key, sk);
    } else {
      if (sk.priority === 'required' && existing.priority !== 'required') {
        skillMap.set(key, { ...existing, priority: 'required' });
      }
      notes.push(`Merged duplicate skill "${sk.name}" with "${existing.name}".`);
    }
  }
  const uniqueSkills = Array.from(skillMap.values());
  const skillKeys = new Set(uniqueSkills.map((s) => canonicalConceptKey(s.name)));

  // 2. Deduplicate responsibilities ONLY when genuinely identical to another responsibility or a skill
  const uniqueResponsibilities: JobCriteria['responsibilities'] = [];
  const seenRespKeys = new Set<string>();
  for (const resp of criteria.responsibilities || []) {
    const key = canonicalConceptKey(resp.text);
    if (!key) continue;
    if (seenRespKeys.has(key)) {
      notes.push(`Merged duplicate responsibility "${resp.text}".`);
      continue;
    }
    if (skillKeys.has(key)) {
      notes.push(`Avoided double-counting "${resp.text}" (identical to listed Key Skill).`);
      continue;
    }
    seenRespKeys.add(key);
    uniqueResponsibilities.push(resp);
  }

  return {
    deduped: {
      ...criteria,
      skills: uniqueSkills,
      responsibilities: uniqueResponsibilities,
      experienceRequirements: criteria.experienceRequirements || [],
      qualifications: criteria.qualifications || [],
      location: criteria.location || { enabled: false, jobCity: '', nearbyCities: [] },
    },
    deduplicatedNotes: notes,
  };
}

// --- Post-Merge Schema, Allowed Values & Coverage Validation ---

export interface EvidenceCompletenessReport {
  valid: boolean;
  missingIds: string[];
  invalidValues: string[];
  unknownIds: string[];
}

/**
 * Validates that merged evidence covers EVERY active criterion ID with allowed enum values.
 * A model response that omits active criteria or uses invalid enum values is incomplete and
 * must NOT be silently turned into a definitive zero or enter current rankings.
 */
export function validateEvidenceCompleteness(
  criteria: JobCriteria,
  evidence: RawGeminiEvidence
): EvidenceCompletenessReport {
  const { deduped } = deduplicateJobCriteria(criteria);
  const missingIds: string[] = [];
  const invalidValues: string[] = [];
  const unknownIds: string[] = [];

  const expectedSkillIds = new Set((deduped.skills || []).map((s) => s.id));
  const expectedRespIds = new Set((deduped.responsibilities || []).map((r) => r.id));
  const expectedExpIds = new Set((deduped.experienceRequirements || []).map((e) => e.id));
  const expectedQualIds = new Set((deduped.qualifications || []).map((q) => q.id));

  const seenSkillIds = new Set<string>();
  for (const f of evidence.skillFindings || []) {
    if (!f?.criterionId) continue;
    if (!expectedSkillIds.has(f.criterionId)) {
      unknownIds.push(f.criterionId);
      continue;
    }
    if (!ALLOWED_MATCH_LEVELS.has(f.matchLevel)) {
      invalidValues.push(`skill:${f.criterionId}=${String(f.matchLevel)}`);
      continue;
    }
    seenSkillIds.add(f.criterionId);
  }
  for (const id of expectedSkillIds) {
    if (!seenSkillIds.has(id)) missingIds.push(id);
  }

  const seenRespIds = new Set<string>();
  for (const f of evidence.responsibilityFindings || []) {
    if (!f?.criterionId) continue;
    if (!expectedRespIds.has(f.criterionId)) {
      unknownIds.push(f.criterionId);
      continue;
    }
    if (!ALLOWED_MATCH_LEVELS.has(f.matchLevel)) {
      invalidValues.push(`responsibility:${f.criterionId}=${String(f.matchLevel)}`);
      continue;
    }
    seenRespIds.add(f.criterionId);
  }
  for (const id of expectedRespIds) {
    if (!seenRespIds.has(id)) missingIds.push(id);
  }

  const seenExpIds = new Set<string>();
  for (const f of evidence.experienceFindings || []) {
    if (!f?.criterionId) continue;
    if (!expectedExpIds.has(f.criterionId)) {
      unknownIds.push(f.criterionId);
      continue;
    }
    if (!ALLOWED_MATCH_LEVELS.has(f.matchLevel)) {
      invalidValues.push(`experience:${f.criterionId}=${String(f.matchLevel)}`);
      continue;
    }
    seenExpIds.add(f.criterionId);
  }
  for (const id of expectedExpIds) {
    if (!seenExpIds.has(id)) missingIds.push(id);
  }

  const seenQualIds = new Set<string>();
  for (const qf of evidence.qualificationFindings || []) {
    if (!qf?.groupId) continue;
    if (!expectedQualIds.has(qf.groupId)) {
      unknownIds.push(qf.groupId);
      continue;
    }
    if (!ALLOWED_QUAL_OUTCOMES.has(qf.outcome)) {
      invalidValues.push(`qualification:${qf.groupId}=${String(qf.outcome)}`);
      continue;
    }
    seenQualIds.add(qf.groupId);
  }
  for (const id of expectedQualIds) {
    if (!seenQualIds.has(id)) missingIds.push(id);
  }

  if (deduped.location?.enabled && deduped.location?.jobCity?.trim()) {
    const locStatus = evidence.locationFinding?.currentCityStatus;
    if (!locStatus || !ALLOWED_CITY_STATUSES.has(locStatus)) {
      invalidValues.push(`location:currentCityStatus=${String(locStatus)}`);
    }
  }

  return {
    valid: missingIds.length === 0 && invalidValues.length === 0,
    missingIds,
    invalidValues,
    unknownIds,
  };
}

// --- Weight Computation ---

export interface EffectiveWeights {
  skills: { active: boolean; base: number; effective: number };
  responsibilitiesExperience: { active: boolean; base: number; effective: number };
  qualifications: { active: boolean; base: number; effective: number };
  location: { active: boolean; base: number; effective: number };
}

export function computeEffectiveWeights(criteria: JobCriteria): EffectiveWeights {
  const skillsActive = (criteria.skills?.length || 0) > 0;
  const respExpActive =
    (criteria.responsibilities?.length || 0) > 0 || (criteria.experienceRequirements?.length || 0) > 0;
  const qualsActive = (criteria.qualifications?.length || 0) > 0;
  const locationActive = Boolean(criteria.location?.enabled && criteria.location?.jobCity?.trim());

  const activeBaseSum =
    (skillsActive ? BASE_WEIGHTS.skills : 0) +
    (respExpActive ? BASE_WEIGHTS.responsibilitiesExperience : 0) +
    (qualsActive ? BASE_WEIGHTS.qualifications : 0) +
    (locationActive ? BASE_WEIGHTS.location : 0);

  const scale = activeBaseSum > 0 ? 100 / activeBaseSum : 0;

  return {
    skills: {
      active: skillsActive,
      base: BASE_WEIGHTS.skills,
      effective: skillsActive ? BASE_WEIGHTS.skills * scale : 0,
    },
    responsibilitiesExperience: {
      active: respExpActive,
      base: BASE_WEIGHTS.responsibilitiesExperience,
      effective: respExpActive ? BASE_WEIGHTS.responsibilitiesExperience * scale : 0,
    },
    qualifications: {
      active: qualsActive,
      base: BASE_WEIGHTS.qualifications,
      effective: qualsActive ? BASE_WEIGHTS.qualifications * scale : 0,
    },
    location: {
      active: locationActive,
      base: BASE_WEIGHTS.location,
      effective: locationActive ? BASE_WEIGHTS.location * scale : 0,
    },
  };
}

/**
 * Derives the displayed fit label strictly from the exact same scoring rules used for the final total.
 */
export function deriveFitLabel(totalScore: number): FitLabel {
  if (totalScore >= 80) return 'Strong Fit';
  if (totalScore >= 65) return 'Moderate Fit';
  if (totalScore >= 45) return 'Potential Fit';
  return 'Not Recommended';
}

// --- Shared Deterministic Server-Side Scoring Function ---

export function scoreCandidateAssessment(params: {
  criteria: JobCriteria;
  evidence: RawGeminiEvidence;
  sourceText: string;
  modelUsed: string;
}): AssessmentBreakdown {
  const { sourceText, modelUsed, evidence } = params;
  const { deduped: criteria, deduplicatedNotes } = deduplicateJobCriteria(params.criteria);
  const weights = computeEffectiveWeights(criteria);

  let totalFindings = 0;
  let verifiedFindings = 0;
  let unverifiedDowngraded = 0;

  // Helper to score a list of skill or resp/exp items with required(2x)/preferred(1x) weights
  const scoreEvidenceItems = (
    items: Array<{ id: string; label: string; priority: 'required' | 'preferred'; kind: 'skill' | 'responsibility' | 'experience' }>,
    rawFindings: RawCriterionFinding[],
    categoryEffectiveWeight: number
  ): { results: CriterionEvidenceResult[]; earned: number; unconfirmed: number } => {
    if (items.length === 0 || categoryEffectiveWeight <= 0) {
      return { results: [], earned: 0, unconfirmed: 0 };
    }

    const totalPriorityWeight = items.reduce(
      (sum, item) => sum + (item.priority === 'required' ? PRIORITY_WEIGHT.required : PRIORITY_WEIGHT.preferred),
      0
    );

    const findingById = new Map<string, RawCriterionFinding>();
    for (const f of rawFindings || []) {
      if (f && f.criterionId) findingById.set(f.criterionId, f);
    }

    let earnedSum = 0;
    let unconfirmedSum = 0;
    const results: CriterionEvidenceResult[] = [];

    for (const item of items) {
      const itemWeight = item.priority === 'required' ? PRIORITY_WEIGHT.required : PRIORITY_WEIGHT.preferred;
      const pointsAvailable = (categoryEffectiveWeight * itemWeight) / totalPriorityWeight;

      const finding = findingById.get(item.id);
      const rawLevel: EvidenceMatchLevel =
        finding && ALLOWED_MATCH_LEVELS.has(finding.matchLevel) ? finding.matchLevel : 'needs_verification';
      let effectiveLevel: EvidenceMatchLevel = rawLevel;
      let displayExcerpt = finding?.excerpt?.trim() || null;
      const locationRef = finding?.locationRef?.trim() || null;
      let evidenceVerified = true;
      let verificationNote: string | null = null;

      if (rawLevel === 'demonstrated' || rawLevel === 'partial' || rawLevel === 'bare_mention') {
        totalFindings++;
        const check = verifyPositiveCriterionEvidence(displayExcerpt, sourceText, rawLevel);
        if (check.status === 'verified') {
          verifiedFindings++;
          // Always display the actual source passage so recruiter sees true context
          displayExcerpt = check.actualPassage || displayExcerpt;
        } else if (check.status === 'contradicted') {
          evidenceVerified = false;
          unverifiedDowngraded++;
          effectiveLevel = 'none';
          displayExcerpt = check.actualPassage || displayExcerpt;
          verificationNote = check.note;
        } else {
          evidenceVerified = false;
          unverifiedDowngraded++;
          effectiveLevel = 'needs_verification';
          verificationNote = check.note;
        }
      }

      const multiplier = EVIDENCE_LEVEL_MULTIPLIER[effectiveLevel] ?? 0;
      const pointsEarned = pointsAvailable * multiplier;
      const unconfirmedPoints = effectiveLevel === 'needs_verification' ? pointsAvailable : 0;

      earnedSum += pointsEarned;
      unconfirmedSum += unconfirmedPoints;

      results.push({
        criterionId: item.id,
        label: item.label,
        priority: item.priority,
        kind: item.kind,
        matchLevel: effectiveLevel,
        rawMatchLevel: rawLevel,
        evidenceVerified,
        verificationNote,
        explanation:
          verificationNote ||
          finding?.explanation?.trim() ||
          (effectiveLevel === 'none' ? 'No supporting evidence found in the résumé.' : 'Evaluated against résumé content.'),
        excerpt: displayExcerpt,
        locationRef,
        pointsEarned,
        pointsAvailable,
        unconfirmedPoints,
      });
    }

    return { results, earned: earnedSum, unconfirmed: unconfirmedSum };
  };

  // 1. Score Key Skills (35 base)
  const skillInputs = (criteria.skills || []).map((s) => ({
    id: s.id,
    label: s.name,
    priority: s.priority,
    kind: 'skill' as const,
  }));
  const skillsScored = scoreEvidenceItems(skillInputs, evidence.skillFindings || [], weights.skills.effective);

  // 2. Score JD Responsibilities & Relevant Experience (30 base)
  const respExpInputs = [
    ...(criteria.responsibilities || []).map((r) => ({
      id: r.id,
      label: r.text,
      priority: r.priority,
      kind: 'responsibility' as const,
    })),
    ...(criteria.experienceRequirements || []).map((e) => ({
      id: e.id,
      label: e.text,
      priority: e.priority,
      kind: 'experience' as const,
    })),
  ];
  const combinedRespExpFindings = [
    ...(evidence.responsibilityFindings || []),
    ...(evidence.experienceFindings || []),
  ];
  const respExpScored = scoreEvidenceItems(
    respExpInputs,
    combinedRespExpFindings,
    weights.responsibilitiesExperience.effective
  );

  // 3. Score Qualifications (25 base) & Mandatory Eligibility
  const qualGroups = criteria.qualifications || [];
  const qualResults: QualificationEvidenceResult[] = [];
  let qualEarned = 0;
  let qualUnconfirmed = 0;

  const totalQualWeight = qualGroups.reduce(
    (sum, g) => sum + (g.requirementType === 'mandatory' ? PRIORITY_WEIGHT.mandatory : PRIORITY_WEIGHT.preferred),
    0
  );

  const qualFindingMap = new Map<string, RawQualificationFinding>();
  for (const qf of evidence.qualificationFindings || []) {
    if (qf && qf.groupId) qualFindingMap.set(qf.groupId, qf);
  }

  // Strictly verify EVERY candidate credential against sourceText (contiguous match + passage actually names credential)
  const verifiedCredentials: VerifiedCredential[] = [];
  for (const cred of evidence.candidateCredentials || []) {
    const v = verifyCandidateCredentialAgainstSource(cred, sourceText);
    if (v) verifiedCredentials.push(v);
  }

  for (const group of qualGroups) {
    const groupWeight =
      group.requirementType === 'mandatory' ? PRIORITY_WEIGHT.mandatory : PRIORITY_WEIGHT.preferred;
    const pointsAvailable =
      totalQualWeight > 0 ? (weights.qualifications.effective * groupWeight) / totalQualWeight : 0;

    const rawFinding = qualFindingMap.get(group.id);
    const items = group.items && group.items.length > 0 ? group.items : [group.label];

    // Evaluate EACH alternative independently from verified credentials + per-item evidence
    const itemStatuses: Array<'met' | 'unmet' | 'needs_verification'> = [];
    const matchedCredNames: string[] = [];
    let bestExcerpt: string | null = null;
    let bestLocationRef: string | null = null;

    for (const targetItem of items) {
      let itemStatus: 'met' | 'unmet' | 'needs_verification' = 'needs_verification';
      let foundExplicitUnmet = false;

      for (const vc of verifiedCredentials) {
        const res = doesCandidateCredentialSatisfyTarget(targetItem, vc);
        if (res === 'met') {
          itemStatus = 'met';
          matchedCredNames.push(vc.cred.credentialName);
          if (!bestExcerpt) {
            bestExcerpt = vc.actualPassage;
            bestLocationRef = vc.cred.locationRef || null;
          }
          break;
        } else if (res === 'unmet_explicit') {
          foundExplicitUnmet = true;
          if (!bestExcerpt) {
            bestExcerpt = vc.actualPassage;
            bestLocationRef = vc.cred.locationRef || null;
          }
        }
      }

      if (itemStatus !== 'met') {
        if (foundExplicitUnmet) {
          itemStatus = 'unmet';
        } else {
          // Check if model supplied an explicit verified per-item unmet assessment (e.g. "No MBA" or "High School Diploma only")
          const normTarget = normalizeTextForMatch(targetItem);
          const perItem = (rawFinding?.itemAssessments || []).find(
            (ia) => normalizeTextForMatch(ia.item) === normTarget
          );
          if (perItem?.outcome === 'unmet' && perItem.excerpt) {
            const detail = verifyExcerptInSourceDetailed(perItem.excerpt, sourceText);
            if (detail.matched) {
              itemStatus = 'unmet';
              if (!bestExcerpt) bestExcerpt = detail.surroundingContext || detail.matchedPassage;
            }
          } else if (
            items.length === 1 &&
            rawFinding?.outcome === 'unmet' &&
            verifiedCredentials.length > 0 &&
            rawFinding.excerpt &&
            verifyExcerptInSource(rawFinding.excerpt, sourceText)
          ) {
            // Single-item requirement with verified non-qualifying education section cited by model (e.g., High School Diploma only for Qualified CA)
            itemStatus = 'unmet';
            if (!bestExcerpt) {
              const d = verifyExcerptInSourceDetailed(rawFinding.excerpt, sourceText);
              bestExcerpt = d.surroundingContext || d.matchedPassage;
            }
          } else {
            // Alternative is silent / unknown in résumé -> strictly 'needs_verification'!
            itemStatus = 'needs_verification';
          }
        }
      }

      itemStatuses.push(itemStatus);
    }

    // Combine item statuses strictly according to group.matchMode:
    // - any_one_of: 'met' if ANY alternative is met; 'unmet' ONLY when EVERY alternative is explicitly unmet; otherwise 'needs_verification'
    // - all_of: 'met' if EVERY alternative is met; 'unmet' if ANY alternative is explicitly unmet; otherwise 'needs_verification'
    let finalOutcome: QualificationOutcome;
    if (group.matchMode === 'any_one_of') {
      if (itemStatuses.some((s) => s === 'met')) {
        finalOutcome = 'met';
      } else if (itemStatuses.length > 0 && itemStatuses.every((s) => s === 'unmet')) {
        finalOutcome = 'unmet';
      } else {
        finalOutcome = 'needs_verification';
      }
    } else {
      // 'all_of'
      if (itemStatuses.length > 0 && itemStatuses.every((s) => s === 'met')) {
        finalOutcome = 'met';
      } else if (itemStatuses.some((s) => s === 'unmet')) {
        finalOutcome = 'unmet';
      } else {
        finalOutcome = 'needs_verification';
      }
    }

    let evidenceVerified = true;
    let verificationNote: string | null = null;
    let finalExcerpt = bestExcerpt || null;
    const finalLocationRef = bestLocationRef || rawFinding?.locationRef?.trim() || null;

    if (!finalExcerpt && rawFinding?.excerpt) {
      const d = verifyExcerptInSourceDetailed(rawFinding.excerpt, sourceText);
      if (d.matched) {
        finalExcerpt = d.surroundingContext || d.matchedPassage;
      }
    }

    if (finalOutcome === 'met') {
      totalFindings++;
      if (finalExcerpt && verifyExcerptInSource(finalExcerpt, sourceText)) {
        verifiedFindings++;
      } else {
        evidenceVerified = false;
        unverifiedDowngraded++;
        finalOutcome = 'needs_verification';
        verificationNote = 'Qualification completion quote could not be verified in extracted document.';
      }
    } else if (rawFinding?.outcome === 'met') {
      if (!verifyExcerptInSource(rawFinding.excerpt, sourceText)) {
        evidenceVerified = false;
        unverifiedDowngraded++;
        verificationNote = 'Quoted qualification evidence could not be verified in extracted document.';
      } else {
        verificationNote =
          'Deterministic qualification check: pursuing, semi-qualified, or articleship/firm experience does not establish completed qualification.';
      }
    }

    // Preferred-only partial credit if candidate is pursuing a preferred qualification
    if (
      group.requirementType === 'preferred' &&
      finalOutcome === 'unmet' &&
      rawFinding?.outcome === 'partial' &&
      finalExcerpt &&
      verifyExcerptInSource(finalExcerpt, sourceText)
    ) {
      finalOutcome = 'partial';
    }

    let pointsEarned = 0;
    let unconfirmedPoints = 0;
    if (finalOutcome === 'met') {
      pointsEarned = pointsAvailable;
    } else if (finalOutcome === 'partial') {
      pointsEarned = pointsAvailable * 0.35;
    } else if (finalOutcome === 'needs_verification') {
      pointsEarned = 0;
      unconfirmedPoints = pointsAvailable;
    } else {
      pointsEarned = 0;
      unconfirmedPoints = 0;
    }

    qualEarned += pointsEarned;
    qualUnconfirmed += unconfirmedPoints;

    const detectedCreds = Array.from(
      new Set([
        ...matchedCredNames,
        ...verifiedCredentials.map((vc) => `${vc.cred.credentialName} (${vc.cred.status})`),
      ])
    ).slice(0, 8);

    const unknownItems = items.filter((_, idx) => itemStatuses[idx] === 'needs_verification');
    const unmetItems = items.filter((_, idx) => itemStatuses[idx] === 'unmet');

    const explanation =
      finalOutcome === 'met'
        ? rawFinding?.explanation?.trim() ||
          `Satisfied by candidate-reported completed credential (${matchedCredNames.join(', ')}).`
        : finalOutcome === 'unmet'
        ? verificationNote || rawFinding?.explanation?.trim() || `Candidate credentials do not satisfy ${group.label}.`
        : verificationNote ||
          (unmetItems.length > 0 && unknownItems.length > 0
            ? `${unmetItems.join(', ')} not met; résumé provides no conclusive evidence for alternative(s): ${unknownItems.join(', ')}. Needs recruiter verification.`
            : `Résumé is silent or ambiguous regarding ${group.label}; requires recruiter verification.`);

    qualResults.push({
      groupId: group.id,
      label: group.label,
      requirementType: group.requirementType,
      matchMode: group.matchMode,
      items,
      outcome: finalOutcome,
      detectedCredentials: detectedCreds,
      evidenceVerified,
      verificationNote,
      explanation,
      excerpt: finalExcerpt,
      locationRef: finalLocationRef,
      pointsEarned,
      pointsAvailable,
      unconfirmedPoints,
    });
  }

  // Compute Mandatory Eligibility separately from numerical score
  const mandatoryGroups = qualResults.filter((q) => q.requirementType === 'mandatory');
  let mandatoryEligibility: MandatoryEligibility;
  if (mandatoryGroups.length === 0) {
    mandatoryEligibility = 'No mandatory criteria';
  } else if (mandatoryGroups.some((g) => g.outcome === 'unmet')) {
    mandatoryEligibility = 'Mandatory criterion unmet';
  } else if (mandatoryGroups.some((g) => g.outcome === 'needs_verification')) {
    mandatoryEligibility = 'Needs verification';
  } else {
    mandatoryEligibility = 'Meets mandatory criteria';
  }

  // 4. Score Location Preference (10 base when enabled)
  const locPref = criteria.location || { enabled: false, jobCity: '', nearbyCities: [] };
  const rawLoc = evidence.locationFinding || {
    currentCity: null,
    currentCityStatus: 'missing',
    supportingExcerpt: null,
    locationRef: null,
    isOnlyPastEmployerOrCollege: false,
    willingnessToRelocate: null,
    relocationExcerpt: null,
  };

  const relocDetail = verifyExcerptInSourceDetailed(rawLoc.relocationExcerpt, sourceText);
  const verifiedRelocExcerpt = relocDetail.matched
    ? relocDetail.surroundingContext || relocDetail.matchedPassage
    : null;

  let locationResult: LocationAssessmentResult;
  if (!weights.location.active) {
    const locCheck = verifyLocationClaimAgainstSource(rawLoc, sourceText);
    locationResult = {
      enabled: false,
      jobCity: locPref.jobCity?.trim() || null,
      nearbyCities: locPref.nearbyCities || [],
      status: 'disabled',
      detectedCity: locCheck.valid ? rawLoc.currentCity!.trim() : null,
      supportingExcerpt: locCheck.valid ? locCheck.actualPassage : null,
      locationRef: locCheck.valid ? rawLoc.locationRef || null : null,
      evidenceVerified: true,
      willingnessToRelocate: verifiedRelocExcerpt ? rawLoc.willingnessToRelocate || null : null,
      relocationExcerpt: verifiedRelocExcerpt,
      pointsEarned: 0,
      pointsAvailable: 0,
      unconfirmedPoints: 0,
      explanation: 'Location preference is disabled for this role; its 10-point weight was redistributed proportionally.',
    };
  } else {
    const locAvail = weights.location.effective;
    const normJobCity = normalizeCityName(locPref.jobCity);
    const normNearbySet = new Set((locPref.nearbyCities || []).map((c) => normalizeCityName(c)).filter(Boolean));

    const locCheck = verifyLocationClaimAgainstSource(rawLoc, sourceText);
    if (rawLoc.currentCityStatus === 'explicit' && rawLoc.currentCity?.trim()) {
      totalFindings++;
      if (locCheck.valid) {
        verifiedFindings++;
      } else {
        unverifiedDowngraded++;
      }
    }

    let locStatus: LocationMatchStatus = 'location_unknown';
    let locEarned = 0;
    let locUnconfirmed = 0;
    let locExplanation = '';

    if (!locCheck.valid) {
      locStatus = 'location_unknown';
      locEarned = 0;
      locUnconfirmed = locAvail;
      locExplanation =
        locCheck.reason || 'Current city is missing or ambiguous in the résumé (Location unknown).';
    } else {
      const normCandidateCity = normalizeCityName(rawLoc.currentCity);
      if (normCandidateCity && normCandidateCity === normJobCity) {
        locStatus = 'job_city';
        locEarned = locAvail; // 10/10 at default weights
        locUnconfirmed = 0;
        locExplanation = `Explicitly stated current city (${rawLoc.currentCity}) matches job city (${locPref.jobCity}).`;
      } else if (normCandidateCity && normNearbySet.has(normCandidateCity)) {
        locStatus = 'nearby_city';
        locEarned = locAvail * 0.7; // 7/10 at default weights
        locUnconfirmed = 0;
        locExplanation = `Explicitly stated current city (${rawLoc.currentCity}) matches accepted nearby location for ${locPref.jobCity}.`;
      } else {
        locStatus = 'other_city';
        locEarned = 0;
        locUnconfirmed = 0;
        locExplanation = `Explicitly stated current city (${rawLoc.currentCity}) is outside ${locPref.jobCity} and the accepted nearby list.`;
      }
    }

    locationResult = {
      enabled: true,
      jobCity: locPref.jobCity.trim(),
      nearbyCities: locPref.nearbyCities || [],
      status: locStatus,
      detectedCity: locCheck.valid ? rawLoc.currentCity!.trim() : null,
      supportingExcerpt: locCheck.actualPassage,
      locationRef: locCheck.valid ? rawLoc.locationRef || null : null,
      evidenceVerified: locCheck.valid || rawLoc.currentCityStatus !== 'explicit',
      willingnessToRelocate: verifiedRelocExcerpt ? rawLoc.willingnessToRelocate || null : null,
      relocationExcerpt: verifiedRelocExcerpt,
      pointsEarned: locEarned,
      pointsAvailable: locAvail,
      unconfirmedPoints: locUnconfirmed,
      explanation: locExplanation,
    };
  }

  // 5. Sum exact floating-point totals; round ONLY the final total; preserve genuine 0!
  const rawTotal =
    skillsScored.earned + respExpScored.earned + qualEarned + locationResult.pointsEarned;
  const totalUnconfirmed =
    skillsScored.unconfirmed +
    respExpScored.unconfirmed +
    qualUnconfirmed +
    locationResult.unconfirmedPoints;

  const finalTotal = Math.min(100, Math.max(0, Math.round(rawTotal)));
  const fitLabel = deriveFitLabel(finalTotal);
  const isProvisional = totalUnconfirmed > 0.001;

  return {
    scoringRulesVersion: SCORING_RULES_VERSION,
    criteriaVersion: criteria.version || 1,
    modelUsed,
    assessedAt: new Date().toISOString(),
    totalScore: finalTotal,
    rawTotal: Number(rawTotal.toFixed(4)),
    isProvisional,
    unconfirmedPoints: Number(totalUnconfirmed.toFixed(1)),
    fitLabel,
    mandatoryEligibility,
    summary: evidence.summary?.trim() || 'Candidate assessment completed against confirmed job criteria.',
    experienceDetected: evidence.experienceDetected?.trim() || 'Experience details reviewed',
    qualificationsDetected:
      evidence.qualificationsDetected?.trim() ||
      (verifiedCredentials.length > 0
        ? verifiedCredentials.map((vc) => `${vc.cred.credentialName} (${vc.cred.status})`).join(', ')
        : 'Not stated in résumé'),
    categories: {
      skills: {
        key: 'skills',
        label: 'Key Skills',
        active: weights.skills.active,
        baseWeight: weights.skills.base,
        effectiveWeight: Number(weights.skills.effective.toFixed(2)),
        pointsEarned: Number(skillsScored.earned.toFixed(2)),
        unconfirmedPoints: Number(skillsScored.unconfirmed.toFixed(2)),
        items: skillsScored.results,
      },
      responsibilitiesExperience: {
        key: 'responsibilities_experience',
        label: 'JD Responsibilities & Relevant Experience',
        active: weights.responsibilitiesExperience.active,
        baseWeight: weights.responsibilitiesExperience.base,
        effectiveWeight: Number(weights.responsibilitiesExperience.effective.toFixed(2)),
        pointsEarned: Number(respExpScored.earned.toFixed(2)),
        unconfirmedPoints: Number(respExpScored.unconfirmed.toFixed(2)),
        items: respExpScored.results,
      },
      qualifications: {
        key: 'qualifications',
        label: 'Qualifications',
        active: weights.qualifications.active,
        baseWeight: weights.qualifications.base,
        effectiveWeight: Number(weights.qualifications.effective.toFixed(2)),
        pointsEarned: Number(qualEarned.toFixed(2)),
        unconfirmedPoints: Number(qualUnconfirmed.toFixed(2)),
        items: qualResults,
      },
      location: {
        key: 'location',
        label: 'Location Preference',
        active: weights.location.active,
        baseWeight: weights.location.base,
        effectiveWeight: Number(weights.location.effective.toFixed(2)),
        pointsEarned: Number(locationResult.pointsEarned.toFixed(2)),
        unconfirmedPoints: Number(locationResult.unconfirmedPoints.toFixed(2)),
        details: locationResult,
      },
    },
    evidenceVerification: {
      totalFindings,
      verifiedFindings,
      unverifiedDowngraded,
    },
    deduplicatedNotes: deduplicatedNotes.length > 0 ? deduplicatedNotes : undefined,
    disclaimer: ASSESSMENT_DISCLAIMER,
  };
}

/**
 * Builds a structured JobCriteria from legacy fields without inventing defaults for empty fields.
 */
export function buildCriteriaFromLegacyFields(job: {
  ideal_skills?: string[];
  experience_range?: string | null;
  qualifications?: string | null;
  must_haves?: string | null;
  location_enabled?: boolean;
  location_city?: string | null;
  location_nearby?: string[];
  criteria_version?: number;
  criteria_confirmed?: boolean;
}): JobCriteria {
  const skills = (job.ideal_skills || [])
    .map((s) => s.trim())
    .filter(Boolean)
    .map((name, idx) => ({
      id: `skill_${idx + 1}`,
      name,
      priority: 'required' as const,
      source: 'manual' as const,
    }));

  const experienceRequirements =
    job.experience_range && job.experience_range.trim()
      ? [
          {
            id: 'exp_1',
            text: job.experience_range.trim(),
            priority: 'required' as const,
            source: 'manual' as const,
          },
        ]
      : [];

  const responsibilities =
    job.must_haves && job.must_haves.trim()
      ? job.must_haves
          .split(/[;\n]+/)
          .map((s) => s.trim())
          .filter(Boolean)
          .map((text, idx) => ({
            id: `resp_${idx + 1}`,
            text,
            priority: 'required' as const,
            source: 'manual' as const,
          }))
      : [];

  const qualifications: QualificationGroup[] = [];
  if (job.qualifications && job.qualifications.trim()) {
    const rawQual = job.qualifications.trim();
    const isOr = /\bor\b|\//i.test(rawQual);
    const items = rawQual
      .split(/\bor\b|[/,;]/i)
      .map((s) => s.trim())
      .filter(Boolean);
    qualifications.push({
      id: 'qual_1',
      label: rawQual,
      requirementType: 'mandatory',
      matchMode: isOr || items.length > 1 ? 'any_one_of' : 'all_of',
      items: items.length > 0 ? items : [rawQual],
      source: 'manual',
    });
  }

  return {
    version: job.criteria_version || 1,
    confirmed: Boolean(job.criteria_confirmed),
    skills,
    responsibilities,
    experienceRequirements,
    qualifications,
    location: {
      enabled: Boolean(job.location_enabled && job.location_city?.trim()),
      jobCity: job.location_city?.trim() || '',
      nearbyCities: Array.isArray(job.location_nearby) ? job.location_nearby : [],
    },
  };
}
