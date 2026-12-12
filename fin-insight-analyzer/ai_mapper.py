import re
from typing import Dict, List, Optional, Tuple

from rapidfuzz import fuzz
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# Corporate Schedule III Taxonomy (Non-NBFC / Non-Bank)
CANONICAL_ACCOUNTS: List[Dict] = [
    # --- Balance Sheet: Equity & Liabilities ---
    {
        "code": "BS_EQUITY_SHARE_CAP",
        "statement": "BS",
        "label": "Equity Share Capital",
        "synonyms": [
            "equity share capital",
            "share capital",
            "paid up equity share capital",
            "issued subscribed and paid up capital",
        ],
    },
    {
        "code": "BS_OTHER_EQUITY",
        "statement": "BS",
        "label": "Other Equity / Reserves & Surplus",
        "synonyms": [
            "other equity",
            "reserves and surplus",
            "retained earnings",
            "reserves surplus",
        ],
    },
    {
        "code": "BS_NCI",
        "statement": "BS",
        "label": "Non-Controlling Interest",
        "synonyms": [
            "non controlling interest",
            "non-controlling interests",
            "minority interest",
        ],
    },
    {
        "code": "BS_TOTAL_EQUITY",
        "statement": "BS",
        "label": "Total Equity",
        "synonyms": [
            "total equity",
            "total shareholders funds",
            "shareholders funds",
            "equity attributable to owners of the company",
            "net worth",
        ],
    },
    {
        "code": "BS_LT_BORROWINGS",
        "statement": "BS",
        "label": "Non-Current Borrowings (Long-Term Debt)",
        "synonyms": [
            "non current borrowings",
            "long term borrowings",
            "borrowings non current",
            "term loans long term",
        ],
    },
    {
        "code": "BS_LEASE_LIAB",
        "statement": "BS",
        "label": "Lease Liabilities",
        "synonyms": [
            "lease liabilities",
            "non current lease liabilities",
            "current lease liabilities",
        ],
    },
    {
        "code": "BS_ST_BORROWINGS",
        "statement": "BS",
        "label": "Current Borrowings (Short-Term Debt)",
        "synonyms": [
            "current borrowings",
            "short term borrowings",
            "borrowings current",
            "working capital loans",
        ],
    },
    {
        "code": "BS_TRADE_PAYABLES",
        "statement": "BS",
        "label": "Trade Payables",
        "synonyms": [
            "trade payables",
            "sundry creditors",
            "total outstanding dues of creditors",
            "accounts payable",
        ],
    },
    {
        "code": "BS_TOTAL_CURRENT_LIAB",
        "statement": "BS",
        "label": "Total Current Liabilities",
        "synonyms": [
            "total current liabilities",
            "current liabilities total",
        ],
    },
    {
        "code": "BS_TOTAL_LIAB",
        "statement": "BS",
        "label": "Total Liabilities",
        "synonyms": [
            "total liabilities",
            "total non current and current liabilities",
        ],
    },
    # --- Balance Sheet: Assets ---
    {
        "code": "BS_PPE_CWIP",
        "statement": "BS",
        "label": "Property, Plant & Equipment + CWIP",
        "synonyms": [
            "property plant and equipment",
            "property plant equipment",
            "tangible assets",
            "fixed assets net",
            "capital work in progress",
            "right of use assets",
        ],
    },
    {
        "code": "BS_INTANGIBLES",
        "statement": "BS",
        "label": "Intangible Assets & Goodwill",
        "synonyms": [
            "intangible assets",
            "goodwill",
            "other intangible assets",
            "intangible assets under development",
        ],
    },
    {
        "code": "BS_NON_CURRENT_INV",
        "statement": "BS",
        "label": "Non-Current Investments",
        "synonyms": [
            "non current investments",
            "investments non current",
            "investments in subsidiaries associates joint ventures",
        ],
    },
    {
        "code": "BS_INVENTORIES",
        "statement": "BS",
        "label": "Inventories",
        "synonyms": [
            "inventories",
            "stock in trade",
            "closing stock",
            "inventory",
        ],
    },
    {
        "code": "BS_TRADE_RECEIVABLES",
        "statement": "BS",
        "label": "Trade Receivables",
        "synonyms": [
            "trade receivables",
            "sundry debtors",
            "accounts receivable",
            "receivables",
        ],
    },
    {
        "code": "BS_CASH_BANK",
        "statement": "BS",
        "label": "Cash, Bank Balances & Current Investments",
        "synonyms": [
            "cash and cash equivalents",
            "cash and bank balances",
            "bank balances other than cash and cash equivalents",
            "current investments",
            "cash bank balances",
        ],
    },
    {
        "code": "BS_TOTAL_CURRENT_ASSETS",
        "statement": "BS",
        "label": "Total Current Assets",
        "synonyms": [
            "total current assets",
            "current assets total",
        ],
    },
    {
        "code": "BS_TOTAL_ASSETS",
        "statement": "BS",
        "label": "Total Assets",
        "synonyms": [
            "total assets",
            "total equity and liabilities",
        ],
    },
    # --- Statement of Profit & Loss ---
    {
        "code": "PL_REVENUE",
        "statement": "PL",
        "label": "Revenue from Operations",
        "synonyms": [
            "revenue from operations",
            "revenue from contracts with customers",
            "sales turnover",
            "operating revenue",
            "net sales",
        ],
    },
    {
        "code": "PL_OTHER_INCOME",
        "statement": "PL",
        "label": "Other Income",
        "synonyms": [
            "other income",
            "non operating income",
            "interest and other income",
        ],
    },
    {
        "code": "PL_COGS",
        "statement": "PL",
        "label": "Cost of Materials / Direct Costs (COGS)",
        "synonyms": [
            "cost of materials consumed",
            "purchases of stock in trade",
            "changes in inventories of finished goods",
            "cost of goods sold",
            "direct expenses",
            "cost of sales",
        ],
    },
    {
        "code": "PL_EMPLOYEE_COST",
        "statement": "PL",
        "label": "Employee Benefits Expense",
        "synonyms": [
            "employee benefits expense",
            "employee benefit expenses",
            "salaries and wages",
            "staff welfare expenses",
        ],
    },
    {
        "code": "PL_OTHER_EXPENSES",
        "statement": "PL",
        "label": "Other Operating Expenses",
        "synonyms": [
            "other expenses",
            "operating and administrative expenses",
            "selling general and administrative expenses",
        ],
    },
    {
        "code": "PL_DEPRECIATION",
        "statement": "PL",
        "label": "Depreciation & Amortization Expense",
        "synonyms": [
            "depreciation and amortisation expense",
            "depreciation and amortization expense",
            "depreciation amortisation",
            "depreciation expense",
        ],
    },
    {
        "code": "PL_FINANCE_COST",
        "statement": "PL",
        "label": "Finance Costs",
        "synonyms": [
            "finance costs",
            "finance cost",
            "interest expense",
            "borrowing costs",
        ],
    },
    {
        "code": "PL_PBT",
        "statement": "PL",
        "label": "Profit Before Tax (PBT)",
        "synonyms": [
            "profit before tax",
            "profit loss before tax",
            "earnings before tax",
            "profit before exceptional items and tax",
        ],
    },
    {
        "code": "PL_TAX",
        "statement": "PL",
        "label": "Tax Expense",
        "synonyms": [
            "total tax expense",
            "tax expense",
            "current tax and deferred tax",
            "income tax expense",
        ],
    },
    {
        "code": "PL_PAT",
        "statement": "PL",
        "label": "Profit After Tax (PAT)",
        "synonyms": [
            "profit for the year",
            "profit after tax",
            "profit for the period",
            "net profit",
            "profit attributable to owners of the company",
        ],
    },
    # --- Cash Flow Statement ---
    {
        "code": "CF_CFO",
        "statement": "CF",
        "label": "Net Cash Flow from Operating Activities (CFO)",
        "synonyms": [
            "net cash generated from operating activities",
            "net cash flow from operating activities",
            "net cash from operating activities",
            "cash flow from operating activities",
            "net cash used in operating activities",
        ],
    },
    {
        "code": "CF_CAPEX",
        "statement": "CF",
        "label": "Capital Expenditure (Purchase of PPE/Intangibles)",
        "synonyms": [
            "purchase of property plant and equipment",
            "payments for property plant and equipment",
            "capital expenditure",
            "acquisition of property plant equipment and intangible assets",
            "additions to fixed assets",
        ],
    },
    {
        "code": "CF_CFI",
        "statement": "CF",
        "label": "Net Cash Flow from Investing Activities (CFI)",
        "synonyms": [
            "net cash used in investing activities",
            "net cash flow from investing activities",
            "net cash from investing activities",
            "cash flow from investing activities",
        ],
    },
    {
        "code": "CF_CFF",
        "statement": "CF",
        "label": "Net Cash Flow from Financing Activities (CFF)",
        "synonyms": [
            "net cash used in financing activities",
            "net cash flow from financing activities",
            "net cash from financing activities",
            "cash flow from financing activities",
        ],
    },
    {
        "code": "CF_NET_CHANGE",
        "statement": "CF",
        "label": "Net Increase / (Decrease) in Cash & Equivalents",
        "synonyms": [
            "net increase decrease in cash and cash equivalents",
            "net change in cash and cash equivalents",
            "net increase in cash and cash equivalents",
        ],
    },
]

CODE_META: Dict[str, Dict] = {item["code"]: item for item in CANONICAL_ACCOUNTS}
STATEMENT_ORDER = ["BS", "PL", "CF"]


def _clean_text(text: str) -> str:
    text = text.lower()
    text = re.sub(r"^\(?[ivx0-9a-z]{1,4}\)?[\.\)]\s+", "", text)
    text = re.sub(r"[^a-z\s]", " ", text)
    return " ".join(text.split())


class OfflineAccountMapper:
    """Combines SQLite user memory, TF-IDF cosine similarity, and RapidFuzz matching."""

    def __init__(self) -> None:
        self.by_stmt: Dict[str, Dict] = {}
        for stmt in STATEMENT_ORDER:
            corpus: List[str] = []
            codes: List[str] = []
            for acct in CANONICAL_ACCOUNTS:
                if acct["statement"] != stmt:
                    continue
                for syn in acct["synonyms"] + [acct["label"]]:
                    corpus.append(_clean_text(syn))
                    codes.append(acct["code"])
            vec = TfidfVectorizer(ngram_range=(1, 2))
            matrix = vec.fit_transform(corpus)
            self.by_stmt[stmt] = {
                "vectorizer": vec,
                "matrix": matrix,
                "corpus": corpus,
                "codes": codes,
            }

    def map_label(
        self,
        raw_label: str,
        statement: str,
        section_hint: str = "",
        label_memory: Optional[Dict[Tuple[str, str], str]] = None,
    ) -> Tuple[str, float]:
        clean = _clean_text(raw_label)
        if len(clean) < 3 or statement not in self.by_stmt:
            return "UNMAPPED", 0.0

        if label_memory and (clean, statement) in label_memory:
            return label_memory[(clean, statement)], 1.0

        augmented = clean
        if statement == "BS" and section_hint:
            if clean in {"borrowings", "investments", "lease liabilities"}:
                augmented = f"{section_hint} {clean}".strip()

        bucket = self.by_stmt[statement]
        query_vec = bucket["vectorizer"].transform([augmented])
        tfidf_scores = cosine_similarity(query_vec, bucket["matrix"]).flatten()

        best_code = "UNMAPPED"
        best_score = 0.0
        for idx, syn_text in enumerate(bucket["corpus"]):
            fuzzy_score = fuzz.token_sort_ratio(augmented, syn_text) / 100.0
            blended = 0.55 * float(tfidf_scores[idx]) + 0.45 * fuzzy_score
            if blended > best_score:
                best_score = blended
                best_code = bucket["codes"][idx]

        if clean == "total income":
            return "UNMAPPED", 0.0
        if best_score < 0.52:
            return "UNMAPPED", round(best_score, 2)
        return best_code, round(min(best_score, 0.99), 2)


_MAPPER = OfflineAccountMapper()


def map_raw_label(
    raw_label: str,
    statement: str,
    section_hint: str = "",
    label_memory: Optional[Dict[Tuple[str, str], str]] = None,
) -> Tuple[str, float]:
    return _MAPPER.map_label(raw_label, statement, section_hint, label_memory)


def get_code_options(statement: Optional[str] = None) -> List[str]:
    codes = ["UNMAPPED"]
    for acct in CANONICAL_ACCOUNTS:
        if statement is None or acct["statement"] == statement:
            codes.append(acct["code"])
    return codes
