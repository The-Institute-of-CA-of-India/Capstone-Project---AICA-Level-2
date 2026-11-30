"""Offline Arabic -> English for company names.

Two layers, no internet needed:
  1. Glossary  - common business words, legal forms, places and Omani family
                 names translated to their usual English form (e.g. شركة -> Company,
                 ش م م -> LLC, للتجارة -> Trading, الحبسي -> Al Habsi).
  2. Transliteration - any word not in the glossary is spelled in Latin letters.
                 Arabic script rarely writes short vowels, so this is an approximation,
                 flagged as such.

For a full translation of an unusual name, the app also offers an online
translator, but that sends the text outside the company, so it asks first.
"""

import re

_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")
_ARABIC = re.compile(r"[؀-ۿ]")


def has_arabic(s) -> bool:
    return bool(_ARABIC.search(str(s or "")))


def _norm(w: str) -> str:
    w = _DIACRITICS.sub("", w)
    w = re.sub("[إأآٱ]", "ا", w)
    return w.replace("ة", "ه").replace("ى", "ي")


# Multi-word phrases first (normalised Arabic -> English)
_PHRASES = {
    "ش م م": "LLC", "ش.م.م": "LLC", "شمم": "LLC",
    "ش م ع ع": "SAOG", "ش.م.ع.ع": "SAOG", "ش م ع م": "SAOC", "ش.م.ع.م": "SAOC",
    "ش ش و": "SPC", "ش.ش.و": "SPC",
    "ذ م م": "LLC", "ذ.م.م": "LLC",
    "حقول النفط": "Oilfield", "الخدمات اللوجستيه": "Logistics", "للخدمات اللوجستيه": "Logistics",
    "و اولاده": "and Sons", "واولاده": "and Sons", "وشركاه": "and Partners",
    "سلطنه عمان": "Sultanate of Oman", "الهيئه العامه": "Public Authority",
}

_WORDS = {
    # legal forms and structure
    "شركه": "Company", "مؤسسه": "Establishment", "مجموعه": "Group", "القابضه": "Holding",
    "اخوان": "Brothers", "الاخوان": "Brothers", "فرع": "Branch", "مكتب": "Office", "مصنع": "Factory",
    # activities
    "تجاره": "Trading", "التجاره": "Trading", "للتجاره": "Trading", "التجاريه": "Trading",
    "مقاولات": "Contracting", "المقاولات": "Contracting", "للمقاولات": "Contracting",
    "الهندسيه": "Engineering", "للهندسه": "Engineering", "الهندسه": "Engineering",
    "خدمات": "Services", "الخدمات": "Services", "للخدمات": "Services", "لخدمات": "Services",
    "النقل": "Transport", "للنقل": "Transport", "اللوجستيه": "Logistics",
    "للصلب": "Steel", "الصلب": "Steel", "للحديد": "Iron", "الحديد": "Iron",
    "للاسمنت": "Cement", "الاسمنت": "Cement", "للاغذيه": "Foods", "الاغذيه": "Foods", "الغذائيه": "Foods",
    "للادويه": "Pharmaceuticals", "الادويه": "Pharmaceuticals", "الطبيه": "Medical", "الطبي": "Medical",
    "للسيارات": "Motors", "السيارات": "Motors", "البحريه": "Marine", "للمنسوجات": "Textiles",
    "للاثاث": "Furniture", "الاثاث": "Furniture", "للبلاستيك": "Plastics", "للتغليف": "Packaging",
    "للتقنيات": "Technologies", "التقنيه": "Technology", "للتقنيه": "Technology", "للبناء": "Building",
    "البناء": "Building", "النفط": "Oil", "الغاز": "Gas", "للضيافه": "Hospitality", "للسفر": "Travel",
    "السياحه": "Tourism", "للسياحه": "Tourism", "الزراعيه": "Agricultural", "للاسماك": "Fisheries",
    "للزجاج": "Glass", "للدهانات": "Paints", "للامن": "Security", "للطباعه": "Printing",
    "للالبان": "Dairy", "للمياه": "Water", "المياه": "Water", "للطاقه": "Energy", "الطاقه": "Energy",
    "للكابلات": "Cables", "للجرانيت": "Granite", "للاخشاب": "Timber", "للاطارات": "Tyres",
    "للبصريات": "Optics", "للتموين": "Catering", "للديكور": "Interiors", "للكيماويات": "Chemicals",
    "للمخابز": "Bakeries", "للملابس": "Garments", "للبلاط": "Tiles", "الصناعيه": "Industrial",
    "للصناعات": "Industries", "صناعات": "Industries", "الكهربائيه": "Electrical",
    "للكهربائيات": "Electricals", "للالكترونيات": "Electronics", "للاتصالات": "Telecommunications",
    "الاتصالات": "Telecommunications", "للعقارات": "Real Estate", "العقاريه": "Real Estate",
    "للتطوير": "Development", "التطوير": "Development", "للمعدات": "Equipment", "المعدات": "Equipment",
    "للاستثمار": "Investment", "الاستثمار": "Investment", "للاستثمارات": "Investments",
    "للتامين": "Insurance", "التامين": "Insurance", "للتسويق": "Marketing", "للاستشارات": "Consultancy",
    "للتوريدات": "Supplies", "التوريدات": "Supplies", "للتجهيزات": "Supplies", "للالمنيوم": "Aluminium",
    "للنظافه": "Cleaning", "للحراسه": "Guarding", "للصيانه": "Maintenance", "الصيانه": "Maintenance",
    "العامه": "General", "عامه": "General",
    # public bodies and institutions
    "وزاره": "Ministry", "هيئه": "Authority", "الهيئه": "Authority", "بلديه": "Municipality",
    "بنك": "Bank", "مصرف": "Bank", "مستشفي": "Hospital", "مستشفى": "Hospital", "جامعه": "University",
    "كليه": "College", "مدرسه": "School", "الصحه": "Health", "التربيه": "Education", "التعليم": "Education",
    "الاسكان": "Housing", "الماليه": "Finance", "الداخليه": "Interior", "الدفاع": "Defence",
    # qualifiers
    "العالميه": "International", "الدوليه": "International", "الوطنيه": "National", "المتحده": "United",
    "الحديثه": "Modern", "الذهبيه": "Golden", "الملكيه": "Royal", "النجمه": "Star", "اللؤلؤه": "Pearl",
    "الصقر": "Falcon", "الهلال": "Crescent", "الافق": "Horizon", "القمه": "Summit", "الساحليه": "Coastal",
    "الصحراء": "Desert", "الخضراء": "Green", "الزرقاء": "Blue", "الفضيه": "Silver", "الممتازه": "Prime",
    "الاولي": "Premier", "الاولى": "Premier", "العربيه": "Arabian", "الخليج": "Gulf", "الخليجيه": "Gulf",
    "النور": "Al Noor", "المها": "Al Maha", "الفجر": "Al Fajr", "الواحه": "Al Waha", "البحر": "Al Bahar",
    "الوادي": "Al Wadi", "الشرق": "East", "الغرب": "West", "الجديده": "New",
    # places
    "عمان": "Oman", "العمانيه": "Omani", "مسقط": "Muscat", "صحار": "Sohar", "صلاله": "Salalah",
    "نزوي": "Nizwa", "نزوى": "Nizwa", "ظفار": "Dhofar", "الباطنه": "Batinah", "الشرقيه": "Sharqiyah",
    "الداخليه ": "Dakhiliyah", "صور": "Sur", "عبري": "Ibri", "البريمي": "Al Buraimi", "مسندم": "Musandam",
    "الدقم": "Duqm", "مطرح": "Muttrah", "السيب": "Seeb", "بركاء": "Barka", "الرستاق": "Rustaq",
    # common Omani family and tribal names
    "الحبسي": "Al Habsi", "البلوشي": "Al Balushi", "الهنائي": "Al Hinai", "البوسعيدي": "Al Busaidi",
    "الحارثي": "Al Harthy", "الكندي": "Al Kindi", "المسكري": "Al Maskari", "الرواحي": "Al Rawahi",
    "الشكيلي": "Al Shukaili", "السيابي": "Al Siyabi", "الزدجالي": "Al Zadjali", "اللواتي": "Al Lawati",
    "الرئيسي": "Al Raisi", "العامري": "Al Amri", "الغافري": "Al Ghafri", "الهاشمي": "Al Hashmi",
    "الجابري": "Al Jabri", "الخروصي": "Al Kharusi", "المعمري": "Al Mamari", "النبهاني": "Al Nabhani",
    "الريامي": "Al Riyami", "السعدي": "Al Saadi", "الشامسي": "Al Shamsi", "الوهيبي": "Al Wahaibi",
    "اليحيائي": "Al Yahyai", "الفارسي": "Al Farsi", "المحروقي": "Al Mahrouqi", "العبري": "Al Abri",
    "التوبي": "Al Toubi", "الحسني": "Al Hosni", "البهلاني": "Al Bahlani", "الحوسني": "Al Hosni",
    "المعولي": "Al Maawali", "الشحي": "Al Shehhi", "العلوي": "Al Alawi", "الكلباني": "Al Kalbani",
    "الخليلي": "Al Khalili", "البطاشي": "Al Battashi", "السالمي": "Al Salmi", "الحضرمي": "Al Hadhrami",
    "بهوان": "Bahwan", "مجان": "Majan", "الزبير": "Al Zubair", "البحري": "Al Bahri",
    "محمد": "Mohammed", "احمد": "Ahmed", "سالم": "Salim", "سعيد": "Said", "خالد": "Khalid",
    "علي": "Ali", "حمد": "Hamad", "سلطان": "Sultan", "ناصر": "Nasser", "يوسف": "Yousuf",
    "راشد": "Rashid", "هلال": "Hilal", "بدر": "Badar", "فاطمه": "Fatma", "عائشه": "Aisha",
    "مريم": "Maryam", "عبدالله": "Abdullah", "عبد الله": "Abdullah", "بن": "bin", "بنت": "bint",
}

_PHRASES_N = {_norm(k): v for k, v in _PHRASES.items()}
_WORDS_N = {_norm(k).strip(): v for k, v in _WORDS.items()}

_LETTERS = {
    "ا": "a", "ب": "b", "ت": "t", "ث": "th", "ج": "j", "ح": "h", "خ": "kh", "د": "d", "ذ": "dh",
    "ر": "r", "ز": "z", "س": "s", "ش": "sh", "ص": "s", "ض": "d", "ط": "t", "ظ": "z", "ع": "a",
    "غ": "gh", "ف": "f", "ق": "q", "ك": "k", "ل": "l", "م": "m", "ن": "n", "ه": "h", "و": "w",
    "ي": "y", "ء": "", "ئ": "", "ؤ": "", "پ": "p", "چ": "ch", "گ": "g",
}


def _translit_word(w: str) -> str:
    out, n = [], len(w)
    for i, ch in enumerate(w):
        t = _LETTERS.get(ch, ch)
        if ch == "و" and 0 < i < n - 1:
            t = "u"
        elif ch == "ي" and i == n - 1:
            t = "i"
        elif ch == "ي" and 0 < i < n - 1:
            t = "ee" if w[i - 1] not in "اوي" else "y"
        elif ch == "ه" and i == n - 1:
            t = "a"
        out.append(t)
    s = "".join(out)
    return s[:1].upper() + s[1:] if s else s


def _word(w: str):
    """(english, method) for one normalised Arabic word."""
    if w in _WORDS_N:
        return _WORDS_N[w], "glossary"
    for pre, eng in (("وال", "and "), ("و", "and "), ("بال", ""), ("لل", ""), ("ل", "")):
        if w.startswith(pre) and len(w) > len(pre) + 2:
            rest = ("ال" + w[len(pre):]) if pre in ("لل", "وال", "بال") else w[len(pre):]
            if rest in _WORDS_N:
                return (eng + _WORDS_N[rest]).strip(), "glossary"
    if w.startswith("ال") and len(w) > 3:
        return "Al " + _translit_word(w[2:]), "transliterated"
    return _translit_word(w), "transliterated"


def translate_name(text: str):
    """Return (english_text, breakdown list of (arabic, english, method))."""
    if not has_arabic(text):
        return str(text or "").strip(), []
    t = _norm(str(text))
    t = re.sub(r"[()\[\]\-_/,،]", " ", t)
    for ph, eng in sorted(_PHRASES_N.items(), key=lambda kv: -len(kv[0])):
        t = re.sub(rf"(?<!\S){re.escape(ph)}(?!\S)", f" \u0001{eng}\u0001 ", t)
    parts, breakdown = [], []
    for tok in re.findall(r"\u0001[^\u0001]+\u0001|\S+", t):
        if tok.startswith("\u0001"):
            eng = tok.strip("\u0001")
            parts.append(eng)
            breakdown.append(("(phrase)", eng, "glossary"))
        elif has_arabic(tok):
            eng, how = _word(tok)
            parts.append(eng)
            breakdown.append((tok, eng, how))
        else:
            parts.append(tok)
    # English word order: legal form and "Company" read better at the end
    lead = [p for p in parts if p in ("Company", "Establishment")]
    rest = [p for p in parts if p not in ("Company", "Establishment")]
    tail = [p for p in rest if p in ("LLC", "SAOG", "SAOC", "SPC")]
    body = [p for p in rest if p not in ("LLC", "SAOG", "SAOC", "SPC")]
    i = 1
    while i < len(body):                            # "Trading General" -> "General Trading"
        if body[i] == "General" and body[i - 1] in ("Trading", "Contracting", "Services", "Supplies", "Maintenance"):
            body[i - 1], body[i] = body[i], body[i - 1]
            i += 1
        i += 1
    if body and body[0] == "Ministry" and len(body) > 1:
        body.insert(1, "of")                        # وزارة الصحة -> Ministry of Health
    suffix = []
    if lead and not tail:
        suffix = ["Est."] if lead[0] == "Establishment" else ["Co."]
    english = " ".join(body + suffix + tail)
    return re.sub(r"\s+", " ", english).strip(), breakdown


def confidence(breakdown) -> str:
    if not breakdown:
        return ""
    share = sum(1 for _, _, h in breakdown if h == "glossary") / len(breakdown)
    return "High" if share >= 0.8 else "Medium" if share >= 0.5 else "Low (mostly transliterated)"
