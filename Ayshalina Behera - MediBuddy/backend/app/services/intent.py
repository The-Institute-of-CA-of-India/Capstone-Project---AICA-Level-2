import re
from typing import Dict, Any, Tuple


INTENT_PATTERNS = {
    "HELP": {
        "keywords": [
            # Hindi (Latin / Devanagari)
            "tabiyat", "chakkar", "doctor", "dard", "madat", "madad", "call me",
            "theek nahi", "ulti", "vomit", "seene mein dard", "bura lag raha", "pareshani", "ghabrahat",
            "मदद", "तबीयत", "तबीयत खराब", "चक्कर", "डॉक्टर", "दर्द", "उल्टी", "घबराहट", "सीने में दर्द", "परेशानी", "ठीक नहीं", "बुरा लग रहा", "बीमार",
            # Marathi (Latin / Devanagari)
            "tabyet kharab", "chakkar yet", "doctorna", "tras hoto", "dukhatahe", "ghabrayla", "madat kara",
            "मदत", "तब्येत खराब", "चक्कर येते", "त्रास होतो", "दुखते", "घाबरायला", "मदत करा", "डॉक्टरांना", "त्रास",
            # Gujarati (Latin / Gujarati Script)
            "tabiyat sari nathi", "chakkar ave", "dukhavo", "madad karo",
            "મદદ", "તબિયત સારી નથી", "ચક્કર આવે", "દુખાવો", "મદદ કરો", "ડોક્ટર",
            # Bengali (Latin / Bengali Script)
            "sahajjo", "shorir kharap", "matha ghurche", "daktar", "byatha", "oshustho", "bhalo lagche na", "kharap lagche", "kharap",
            "সাহায্য", "শরীর খারাপ", "মাথা ঘুরছে", "ডাক্তার", "ব্যথা", "অসুস্থ", "ভালো লাগছে না", "খারাপ", "খারাপ লাগছে", "বিপদ",
            # Tamil (Latin / Tamil Script)
            "udhavi", "udambu sari illa", "thalaisuttral", "vali", "maruthuvar", "nenju vali", "sari illa",
            "உதவி", "உடம்பு சரியில்லை", "தலைசுற்றல்", "வலி", "டாக்டர்", "மருத்துவர்", "நெஞ்சு வலி", "சரியில்லை",
            # Telugu (Latin / Telugu Script)
            "sahayam", "aarogyam baaledu", "ontlo baaledu", "kallu tirugutunnayi", "noppi", "gunde noppi", "baaledu",
            "సహాయం", "ఆరోగ్యం బాగాలేదు", "ఒంట్లో బాగాలేదు", "కళ్ళు తిరుగుతున్నాయి", "నొప్పి", "గుండె నొప్పి", "డాక్టర్", "బాగాలేదు",
            # Kannada (Latin / Kannada Script)
            "sahaya", "husharilla", "talesuttu", "novu", "ede novu", "vaidyaru",
            "ಸಹಾಯ", "ಹುಷಾರಿಲ್ಲ", "ತಲೆಸುತ್ತು", "ನೋವು", "ಎದೆ ನೋವು", "ವೈದ್ಯರು", "ಡಾಕ್ಟರ್",
            # Malayalam (Latin / Malayalam Script)
            "sahayam", "sukhamilla", "thalakarakkam", "vedana", "nenju vedana",
            "സഹായം", "സുഖമില്ല", "തലകറക്കം", "വേദന", "നെഞ്ചു വേദന", "ഡോക്ടർ",
            # Punjabi (Latin / Gurmukhi Script)
            "madad", "tabiyat kharab", "chakkar aunde", "dard hunda", "seene vich dard",
            "ਮਦਦ", "ਤਬੀਅਤ ਖ਼ਰਾਬ", "ਚੱਕਰ", "ਦਰਦ", "ਡਾਕਟਰ", "ਸੀਨੇ ਵਿੱਚ ਦਰਦ",
            # Odia (Latin / Odia Script)
            "sahajya", "deha kharap", "munda bulauchi", "jantrana", "kharap",
            "ସାହାଯ୍ୟ", "ଦେହ ଖରାପ", "ମୁଣ୍ଡ ବୁଲାଉଛି", "ଯନ୍ତ୍ରଣା", "ଡାକ୍ତର", "ଖରାପ",
            # English
            "help", "emergency", "not feeling well", "dizziness", "chest pain", "call doctor", "sick", "unwell", "pain"
        ],
        "action": "ESCALATE_CAREGIVER",
        "weight": 1.0
    },
    "SNOOZE": {
        "keywords": [
            # Hindi (Latin / Devanagari)
            "baad mein", "baad me", "15 minute", "15 min", "das minute", "aadhe ghante", "thodi der",
            "abhi nahi", "ruko", "baad me lunga", "baad me lungi", "ruk jao",
            "15 मिनट", "15 मिनिट", "15 min", "15min", "मिनट", "मिनिट", "बाद में", "बाद मे", "बाद", "थोड़ी देर", "रुक", "रुको", "अभी नहीं", "आधे घंटे", "दस मिनट", "रुक जाओ", "बाद में लूंगा", "बाद में लूंगी", "थोड़ा रुको",
            # Marathi (Latin / Devanagari)
            "nantar", "thoda thamb", "nantar gheto", "nantar ghein", "15 minit", "aata nahi", "thamb", "nantar ghenar",
            "नंतर", "थोडा वेळ", "थांब", "नंतर घेतो", "नंतर घेईन", "15 मिनिट", "15 मिनिटे", "आता नाही", "थोड्या वेळाने", "थांबा",
            # Gujarati (Latin / Gujarati Script)
            "pachi", "pachhi", "thodi vaar", "haji nahi", "hve nathi",
            "પછી", "પછી લઈશ", "થોડી વાર", "15 મિનિટ", "હમણાં નહીં", "પછી લઇશ", "વાર છે",
            # Bengali (Latin / Bengali Script)
            "pore", "ekhani na", "ektu pore", "15 minute pore", "thamo",
            "পরে", "এখন না", "একটু পরে", "১৫ মিনিট", "১৫ মিনিট পরে", "পরে খাব",
            # Tamil (Latin / Tamil Script)
            "appuram", "ippo vendam", "piragu", "15 nimidam", "oru 15 nimisham",
            "அப்புறம்", "இப்போ வேண்டாம்", "பிறகு", "15 நிமிடம்", "15 நிமிஷம்", "கொஞ்சம் கழித்து",
            # Telugu (Latin / Telugu Script)
            "taruvatha", "ippudu kaadu", "kasepatlo", "15 nimishalu",
            "తర్వాత", "ఇప్పుడు కాదు", "కాసేపట్లో", "15 నిమిషాలు", "కొద్దిగా ఆగు",
            # Kannada (Latin / Kannada Script)
            "aamele", "eega beda", "nantara", "15 nimisha", "swalpa aagi",
            "ಆಮೇಲೆ", "ಈಗ ಬೇಡ", "ನಂತರ", "15 ನಿಮಿಷ", "ಸ್ವಲ್ಪ ತಡಿ",
            # Malayalam (Latin / Malayalam Script)
            "pinne", "ippol venda", "kurachu kazhinju", "15 minute kazhinju",
            "പിന്നെ", "ഇപ്പോൾ വേണ്ട", "കുറച്ചു കഴിഞ്ഞ്", "15 മിനിറ്റ്", "പിന്നീട്",
            # Punjabi (Latin / Gurmukhi Script)
            "baad vich", "aje nahi", "thodi der baad", "15 minute baad",
            "ਬਾਅਦ ਵਿੱਚ", "ਅਜੇ ਨਹੀਂ", "ਥੋੜੀ ਦੇਰ ਬਾਅਦ", "15 ਮਿੰਟ",
            # Odia (Latin / Odia Script)
            "pare", "ebe nuhein", "kichi samaya pare", "15 minute pare",
            "ପରେ", "ଏବେ ନୁହେଁ", "କିଛି ସମୟ ପରେ", "15 ମିନିଟ୍",
            # English
            "later", "snooze", "in 15 minutes", "after some time", "not now", "remind me later", "wait", "hold on", "15 mins", "15 min"
        ],
        "action": "SCHEDULE_RETRY_15M",
        "weight": 0.9
    },
    "TAKEN": {
        "keywords": [
            # Hindi (Latin / Devanagari)
            "haan", "hanji", "ha ji", "le li", "le liya", "khaa li", "kha li", "pee li", "pi li",
            "ho gaya", "le chuka", "le chuki", "khatam", "le liya hai", "kha liya", "ha", "haa",
            "हाँ", "हां", "हाँजी", "हा जी", "ले ली", "ले लिया", "खा ली", "खा लिया", "पी ली", "पी लिया", "हो गया", "हो गई", "ले चुके", "ले चुकी", "खत्म", "दवाई ले ली", "गोली ले ली", "ले ली है", "खा ली है", "हाँ ले ली", "हां ले ली", "ले ली दवाई",
            # Marathi (Latin / Devanagari)
            "ghetli", "aata ghetli", "ghya zali", "khalli", "ghya", "dili", "leli", "aamhi ghetli",
            "घेतली", "गोळी घेतली", "आता घेतली", "खाल्ली", "झाली", "दिली", "घेऊन झाली", "हो घेतली", "घेतली आहे", "हो",
            # Gujarati (Latin / Gujarati Script)
            "lai lidhi", "dava lai lidhi", "khadhi", "pi lidhi", "lai lidhu",
            "લઈ લીધી", "લઇ લીધી", "દવા લઈ લીધી", "પી લીધી", "ખાધી", "હા", "હા લઈ લીધી",
            # Bengali (Latin / Bengali Script)
            "kheyechi", "niyechi", "oshudh kheyechi", "khawa hoye geche", "haan kheyechi",
            "খেয়েছি", "নিয়েছি", "ওষুধ খেয়েছি", "খাওয়া হয়ে গেছে", "হ্যাঁ খেয়েছি", "হ্যাঁ",
            # Tamil (Latin / Tamil Script)
            "saapitten", "eduthukkonden", "marunthu eduthen", "saaptuten", "aamam",
            "சாப்பிட்டேன்", "எடுத்துக்கொண்டேன்", "மருந்து சாப்பிட்டேன்", "சாப்பிட்டாச்சு", "ஆமாம்",
            # Telugu (Latin / Telugu Script)
            "vesukunnanu", "teesukunnanu", "mandu vesukunna", "aipoindi", "avunu",
            "వేసుకున్నాను", "తీసుకున్నాను", "మందు వేసుకున్నా", "అయిపోయింది", "అవును",
            # Kannada (Latin / Kannada Script)
            "tagonde", "tegedukonde", "aushadhi tagonde", "aaytu", "haudu",
            "ತಗೊಂಡೆ", "ತೆಗೆದುಕೊಂಡೆ", "ಔಷಧಿ ತಗೊಂಡೆ", "ಆಯ್ತು", "ಹೌದು",
            # Malayalam (Latin / Malayalam Script)
            "kazhichu", "eduthu", "marunnu kazhichu", "kazhinju", "athe",
            "കഴിച്ചു", "എടുത്തു", "മരുന്ന് കഴിച്ചു", "കഴിഞ്ഞു", "അതെ",
            # Punjabi (Latin / Gurmukhi Script)
            "le layi", "khaa layi", "dawai le layi", "ho gaya", "haanji",
            "ਲੈ ਲਈ", "ਖਾ ਲਈ", "ਦਵਾਈ ਲੈ ਲਈ", "ਹੋ ਗਿਆ", "ਹਾਂਜੀ",
            # Odia (Latin / Odia Script)
            "khaisarichi", "neisarichi", "aushadha neili", "hoigala", "han",
            "ଖାଇସାରିଛି", "ନେଇସାରିଛି", "ଔଷଧ ନେଇଛି", "ହୋଇଗଲା", "ହଁ",
            # English
            "taken", "took it", "i took it", "have taken", "already taken", "done", "yes", "finished", "ok", "yep", "all done"
        ],
        "action": "MARK_COMPLETED",
        "weight": 0.85
    }
}


def classify_intent(transcript: str) -> Dict[str, Any]:
    """
    Classifies a voice reply transcript into one of the core intents:
    - TAKEN: Senior confirmed medicine has been taken.
    - SNOOZE: Senior requests a reminder later or after 15 minutes.
    - HELP: Senior reports distress, pain, dizziness, or requests assistance.
    - UNKNOWN: Voice reply could not be matched with high certainty.
    """
    if not transcript or not transcript.strip():
        return {
            "intent": "UNKNOWN",
            "confidence": 0.0,
            "matched_keyword": None,
            "action": "MANUAL_REVIEW"
        }

    cleaned_text = transcript.lower().strip()

    # Priority 1: Check HELP intent first (highest safety priority)
    for kw in INTENT_PATTERNS["HELP"]["keywords"]:
        pattern = r"\b" + re.escape(kw.lower()) + r"\b"
        if re.search(pattern, cleaned_text) or kw.lower() in cleaned_text:
            return {
                "intent": "HELP",
                "confidence": 0.95,
                "matched_keyword": kw,
                "action": INTENT_PATTERNS["HELP"]["action"]
            }

    # Priority 2: Check SNOOZE intent
    for kw in INTENT_PATTERNS["SNOOZE"]["keywords"]:
        pattern = r"\b" + re.escape(kw.lower()) + r"\b"
        if re.search(pattern, cleaned_text) or kw.lower() in cleaned_text:
            return {
                "intent": "SNOOZE",
                "confidence": 0.90,
                "matched_keyword": kw,
                "action": INTENT_PATTERNS["SNOOZE"]["action"]
            }

    # Priority 3: Check TAKEN intent
    for kw in INTENT_PATTERNS["TAKEN"]["keywords"]:
        pattern = r"\b" + re.escape(kw.lower()) + r"\b"
        if re.search(pattern, cleaned_text) or kw.lower() in cleaned_text:
            return {
                "intent": "TAKEN",
                "confidence": 0.90,
                "matched_keyword": kw,
                "action": INTENT_PATTERNS["TAKEN"]["action"]
            }

    # Substring fallback for code-mixed speech
    for intent, config in [("HELP", INTENT_PATTERNS["HELP"]), ("SNOOZE", INTENT_PATTERNS["SNOOZE"]), ("TAKEN", INTENT_PATTERNS["TAKEN"])]:
        for kw in config["keywords"]:
            if kw.lower() in cleaned_text:
                return {
                    "intent": intent,
                    "confidence": 0.75,
                    "matched_keyword": kw,
                    "action": config["action"]
                }

    return {
        "intent": "UNKNOWN",
        "confidence": 0.20,
        "matched_keyword": None,
        "action": "MANUAL_REVIEW"
    }
