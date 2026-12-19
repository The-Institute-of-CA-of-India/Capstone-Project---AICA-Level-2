/*
 * Topic-specific intake questions for the free AI intake brief.
 * Each expert field asks what that kind of expert actually needs (an agri expert asks about the crop,
 * an architect about the plot) instead of the same "since when / last date" questions for everyone.
 * Live mode (Sarvam/Gemini) receives `topics` and writes the question in any language;
 * the built-in demo uses the ready translations below (other languages fall back to the generic set).
 */
export interface IntakeSet {
  labels: [string, string, string]; // English labels for the brief's key facts
  topics: [string, string, string]; // what to ask about (sent to the live model)
  en: [string, string, string];
  hi: [string, string, string];
  hing: [string, string, string];
  cg: [string, string, string];
}

const SETS: Record<string, IntakeSet> = {
  ca: {
    labels: ["Notice / matter & deadline", "Year / period & amount", "Documents in hand"],
    topics: ["the notice or matter date and the last date to reply", "the financial year/period and the approximate amount involved", "which documents (notice, returns, invoices, statements) the client already has"],
    en: ["What is the date of the notice/matter, and what is the last date to reply?", "Which financial year/period is it for, and roughly what amount is involved?", "Which documents do you have — notice copy, returns, invoices, bank statements?"],
    hi: ["नोटिस या मामले की तारीख क्या है, और जवाब देने की अंतिम तिथि कब है?", "यह किस वित्तीय वर्ष/अवधि का है और लगभग कितनी राशि शामिल है?", "आपके पास कौन-से दस्तावेज़ हैं — नोटिस की कॉपी, रिटर्न, बिल, बैंक स्टेटमेंट?"],
    hing: ["Notice ya matter ki date kya hai, aur reply ki last date kab hai?", "Yeh kis FY/period ka hai aur approx kitna amount involved hai?", "Aapke paas kaun-se documents hain — notice copy, returns, invoices, bank statement?"],
    cg: ["नोटिस कब आए हे, अउ जवाब देय के आखिरी तारीख काय हे?", "ये कोन साल/अवधि के हे अउ लगभग कतका रकम के बात हे?", "तोर करा कोन-कोन कागज हे — नोटिस, रिटर्न, बिल, बैंक स्टेटमेंट?"],
  },
  cs: {
    labels: ["Entity & stage", "Key compliance dates", "Documents in hand"],
    topics: ["the type of business entity (proprietorship, LLP, company) and its current stage", "any filing or compliance that is due or missed, with dates", "which documents (PAN, incorporation papers, past filings) the client has"],
    en: ["What type of business is it (proprietorship, LLP, private limited) — new or already registered?", "Is any ROC filing or compliance due or missed? Please share the dates.", "Which documents do you have — PANs/IDs of partners/directors, incorporation papers, past filings?"],
    hi: ["आपका व्यवसाय किस प्रकार का है (प्रोप्राइटरशिप, LLP, प्राइवेट लिमिटेड) — नया है या पहले से पंजीकृत?", "क्या कोई ROC फाइलिंग या कंप्लायंस बाकी या छूट गई है? तारीखें बताइए।", "आपके पास कौन-से दस्तावेज़ हैं — पार्टनर/डायरेक्टर के PAN/ID, पंजीकरण के कागज़, पुरानी फाइलिंग?"],
    hing: ["Aapka business kis type ka hai (proprietorship, LLP, pvt ltd) — naya hai ya registered?", "Koi ROC filing ya compliance due ya miss hui hai? Dates batayein.", "Kaun-se documents hain — partners/directors ke PAN/ID, incorporation papers, purani filings?"],
    cg: ["तोर बेपार कोन किसम के हे (प्रोप्राइटरशिप, LLP, प्राइवेट लिमिटेड) — नवा हे के पहिली ले पंजीकृत?", "कोनो ROC फाइलिंग या कंप्लायंस बाकी या छूट गे हे का? तारीख बतावव।", "तोर करा कोन कागज हे — पार्टनर/डायरेक्टर के PAN/ID, पंजीयन के कागज, जुन्ना फाइलिंग?"],
  },
  cma: {
    labels: ["Product / business", "Volumes & period", "Data available"],
    topics: ["which product or business activity needs costing or a cost audit", "production/sales volumes and the period concerned", "which data (cost sheets, purchase and production records) is available"],
    en: ["Which product or activity do you want to cost or get audited?", "What are the approximate monthly production/sales volumes, and for which period?", "Which data do you have — cost sheet, purchase bills, production or stock records?"],
    hi: ["आप किस उत्पाद या काम की लागत निकलवाना या कॉस्ट ऑडिट करवाना चाहते हैं?", "लगभग मासिक उत्पादन/बिक्री कितनी है, और किस अवधि की बात है?", "आपके पास कौन-सा डेटा है — कॉस्ट शीट, खरीद बिल, उत्पादन या स्टॉक रिकॉर्ड?"],
    hing: ["Kis product ya activity ki costing ya cost audit karwani hai?", "Approx monthly production/sales kitni hai, aur kis period ki baat hai?", "Kaun-sa data hai — cost sheet, purchase bills, production ya stock records?"],
    cg: ["कोन सामान या काम के लागत निकलवाना हे या कॉस्ट ऑडिट करवाना हे?", "महीना म लगभग कतका उत्पादन/बिक्री होथे, अउ कोन अवधि के बात हे?", "तोर करा कोन डेटा हे — कॉस्ट शीट, खरीदी बिल, उत्पादन या स्टॉक रिकॉर्ड?"],
  },
  lawyer: {
    labels: ["What happened & who is involved", "Notice / case stage & dates", "Papers in hand"],
    topics: ["what happened, when, and who the other party is", "whether any legal notice, complaint, FIR or court case exists, its stage and next date", "which papers (agreement, deed, notices, receipts, messages) the client has"],
    en: ["Briefly, what happened and when — and who is the other party?", "Has any legal notice, complaint or court case started? If yes, what stage and next date?", "Which papers do you have — agreement/deed, notices, receipts, messages or photos?"],
    hi: ["संक्षेप में क्या हुआ और कब — और दूसरा पक्ष कौन है?", "क्या कोई कानूनी नोटिस, शिकायत या कोर्ट केस शुरू हुआ है? हाँ तो किस चरण में और अगली तारीख कब है?", "आपके पास कौन-से कागज़ हैं — एग्रीमेंट/डीड, नोटिस, रसीदें, मैसेज या फ़ोटो?"],
    hing: ["Short mein kya hua aur kab — aur doosri party kaun hai?", "Koi legal notice, complaint ya court case shuru hua hai? Haan to kis stage par aur next date kab?", "Kaun-se papers hain — agreement/deed, notices, receipts, messages ya photos?"],
    cg: ["थोरकुन म बतावव का होइस अउ कब — अउ दूसर पक्ष कोन हे?", "कोनो कानूनी नोटिस, सिकायत या कोर्ट केस सुरू होय हे का? हव त कोन चरण म अउ अगला तारीख कब हे?", "तोर करा कोन कागज हे — एग्रीमेंट/डीड, नोटिस, रसीद, मैसेज या फोटो?"],
  },
  sebi: {
    labels: ["Goal & time horizon", "Current investments & monthly amount", "Age & risk comfort"],
    topics: ["the financial goal and in how many years the money is needed", "current investments and how much the client can invest monthly", "the client's age and comfort with market ups and downs"],
    en: ["What is the goal (education, house, retirement…) and in how many years will you need the money?", "What do you already invest in, and roughly how much can you invest every month?", "What is your age, and how comfortable are you if the value falls for some time?"],
    hi: ["लक्ष्य क्या है (पढ़ाई, घर, रिटायरमेंट…) और पैसा कितने साल बाद चाहिए?", "अभी आप कहाँ निवेश करते हैं, और हर महीने लगभग कितना निवेश कर सकते हैं?", "आपकी उम्र क्या है, और कुछ समय के लिए मूल्य घटे तो आप कितना सहज रहेंगे?"],
    hing: ["Goal kya hai (education, ghar, retirement…) aur paisa kitne saal baad chahiye?", "Abhi kahan invest karte hain, aur har mahine approx kitna invest kar sakte hain?", "Aapki age kya hai, aur kuch time value gire to kitne comfortable rahenge?"],
    cg: ["लक्ष्य का हे (पढ़ई, घर, रिटायरमेंट…) अउ पइसा कतका साल बाद चाही?", "अभी कहाँ निवेस करथस, अउ हर महीना लगभग कतका निवेस कर सकथस?", "तोर उमर कतका हे, अउ कुछ दिन बर कीमत घटय त कतका सहज रहिबे?"],
  },
  planner: {
    labels: ["Family & goal", "Existing policies / loans", "Monthly budget"],
    topics: ["family members, their ages and the main goal", "existing insurance policies and loans/EMIs", "the monthly budget available for premium or EMI"],
    en: ["Who is in your family (ages), and what do you want to plan — insurance, loan, savings?", "Which insurance policies or loans/EMIs do you already have?", "Roughly how much can you spend monthly on premium or EMI?"],
    hi: ["परिवार में कौन-कौन हैं (उम्र), और आप क्या प्लान करना चाहते हैं — बीमा, लोन, बचत?", "आपके पास अभी कौन-सी बीमा पॉलिसी या लोन/EMI हैं?", "प्रीमियम या EMI पर हर महीने लगभग कितना खर्च कर सकते हैं?"],
    hing: ["Family mein kaun-kaun hain (age), aur kya plan karna hai — insurance, loan, savings?", "Abhi kaun-si insurance policies ya loans/EMIs hain?", "Premium ya EMI par monthly approx kitna kharch kar sakte hain?"],
    cg: ["परिवार म कोन-कोन हें (उमर), अउ का प्लान करना हे — बीमा, लोन, बचत?", "तोर करा अभी कोन बीमा पॉलिसी या लोन/EMI हे?", "प्रीमियम या EMI म हर महीना लगभग कतका खरचा कर सकथस?"],
  },
  architect: {
    labels: ["Plot size, facing & location", "Requirement & budget", "Drawings / photos in hand"],
    topics: ["plot size, which side the road/facing is, and the city/area", "how many floors and rooms are needed, and the rough budget", "which drawings, photos or approvals the client already has"],
    en: ["What is the plot size (e.g. 30×50 ft), which side is the road/facing, and in which city/area?", "How many floors and rooms do you need, and what is your rough budget?", "Do you have any drawings, plot photos or approvals already?"],
    hi: ["प्लॉट का साइज़ कितना है (जैसे 30×50 फ़ीट), सड़क/मुख किस दिशा में है, और कौन-सा शहर/इलाका?", "कितनी मंज़िल और कितने कमरे चाहिए, और लगभग बजट कितना है?", "क्या आपके पास पहले से कोई नक्शा, प्लॉट की फ़ोटो या स्वीकृति है?"],
    hing: ["Plot size kitna hai (jaise 30×50 ft), road/facing kis side hai, aur kaunsa city/area?", "Kitni floors aur kitne rooms chahiye, aur approx budget kitna hai?", "Kya pehle se koi drawing, plot photos ya approval hai?"],
    cg: ["प्लॉट कतका बड़े हे (जइसे 30×50 फीट), सड़क/मुंह कोन दिसा म हे, अउ कोन सहर/इलाका?", "कतका मंजिल अउ कतका कमरा चाही, अउ लगभग बजट कतका हे?", "तोर करा पहिली ले कोनो नक्सा, प्लॉट के फोटो या मंजूरी हे का?"],
  },
  civil: {
    labels: ["Problem, location & since when", "Building age & extent", "Photos / drawings"],
    topics: ["where the problem is (wall, slab, column, roof) and since when", "the age of the building and how big or widespread the problem is", "whether photos or structural drawings are available"],
    en: ["Where exactly is the problem (wall, slab, column, roof) and since when have you noticed it?", "How old is the building, and how big or widespread is the crack/seepage?", "Can you share close-up photos, or do you have structural drawings?"],
    hi: ["समस्या ठीक कहाँ है (दीवार, स्लैब, कॉलम, छत) और कब से दिख रही है?", "मकान कितना पुराना है, और दरार/सीलन कितनी बड़ी या कितनी जगह है?", "क्या आप नज़दीक से फ़ोटो भेज सकते हैं, या स्ट्रक्चरल ड्रॉइंग है?"],
    hing: ["Problem exactly kahan hai (wall, slab, column, chhat) aur kab se dikh rahi hai?", "Building kitni purani hai, aur crack/seepage kitna bada ya kitni jagah hai?", "Close-up photos bhej sakte hain, ya structural drawings hain?"],
    cg: ["समस्या ठीक कहाँ हे (दीवार, स्लैब, कॉलम, छानी) अउ कब ले दिखत हे?", "मकान कतका जुन्ना हे, अउ दरार/सीलन कतका बड़े या कतका जगा म हे?", "नजदीक ले फोटो भेज सकथस, या स्ट्रक्चरल ड्रॉइंग हे का?"],
  },
  electrical: {
    labels: ["Bill & sanctioned load", "Roof / site details", "Appliances & photos"],
    topics: ["monthly electricity units/bill and the sanctioned load", "roof space or site details and location", "main appliances and any photos of the meter, roof or wiring"],
    en: ["What is your average monthly bill or units, and the sanctioned load on the bill?", "How much roof space is free, and is it shaded? Which city?", "Which main appliances do you run? Can you share photos of the meter or roof?"],
    hi: ["औसत मासिक बिल या यूनिट कितनी है, और बिल पर स्वीकृत लोड कितना है?", "छत पर कितनी खाली जगह है, क्या छाया पड़ती है? कौन-सा शहर?", "कौन-से मुख्य उपकरण चलते हैं? क्या मीटर या छत की फ़ोटो भेज सकते हैं?"],
    hing: ["Average monthly bill ya units kitni hain, aur bill par sanctioned load kitna hai?", "Chhat par kitni khaali jagah hai, shade padta hai kya? Kaunsa city?", "Kaun-se main appliances chalte hain? Meter ya chhat ki photo bhej sakte hain?"],
    cg: ["महीना के औसत बिल या यूनिट कतका हे, अउ बिल म स्वीकृत लोड कतका हे?", "छानी म कतका खाली जगा हे, छइंहा परथे का? कोन सहर?", "कोन-कोन बड़े उपकरण चलथे? मीटर या छानी के फोटो भेज सकथस?"],
  },
  tech: {
    labels: ["What to build / fix", "Users, features & timeline", "Existing system / examples"],
    topics: ["what the client wants to build or fix", "who will use it, must-have features, timeline and budget", "any existing website/app, screenshots or examples they like"],
    en: ["What do you want to build or fix — website, app, software, or a security issue?", "Who will use it, what are the must-have features, and what is your timeline/budget?", "Do you have an existing site/app, screenshots, or examples you like?"],
    hi: ["आप क्या बनवाना या ठीक करवाना चाहते हैं — वेबसाइट, ऐप, सॉफ़्टवेयर या सुरक्षा की समस्या?", "इसे कौन इस्तेमाल करेगा, ज़रूरी फ़ीचर क्या हैं, और समय/बजट कितना है?", "क्या कोई मौजूदा साइट/ऐप, स्क्रीनशॉट या पसंदीदा उदाहरण है?"],
    hing: ["Kya banwana ya fix karwana hai — website, app, software ya security issue?", "Ise kaun use karega, must-have features kya hain, aur timeline/budget kitna hai?", "Koi existing site/app, screenshots ya pasand ke examples hain?"],
    cg: ["का बनवाना या सुधरवाना हे — वेबसाइट, ऐप, सॉफ्टवेयर या सुरक्छा के समस्या?", "एला कोन चलाही, जरूरी फीचर का हे, अउ समय/बजट कतका हे?", "कोनो चलत साइट/ऐप, स्क्रीनशॉट या पसंद के उदाहरन हे का?"],
  },
  doctor: {
    labels: ["Symptoms, since when & age", "Existing conditions / medicines", "Reports in hand"],
    topics: ["the main symptoms, since when, and the patient's age (and tell them to call 108/112 for chest pain, breathlessness or fainting)", "any existing health conditions and current medicines", "recent lab reports or prescriptions available"],
    en: ["What are the main symptoms, since when, and the patient's age? (For chest pain, breathlessness or fainting, call 108/112 now.)", "Any existing health conditions, and which medicines are being taken?", "Do you have recent lab reports or prescriptions you can share?"],
    hi: ["मुख्य लक्षण क्या हैं, कब से हैं, और मरीज़ की उम्र क्या है? (सीने में दर्द, साँस फूलना या बेहोशी हो तो अभी 108/112 पर कॉल करें।)", "कोई पुरानी बीमारी है, और अभी कौन-सी दवाएँ चल रही हैं?", "क्या हाल की जाँच रिपोर्ट या पर्चा है जो आप भेज सकें?"],
    hing: ["Main symptoms kya hain, kab se hain, aur patient ki age kya hai? (Chest pain, saans phoolna ya behoshi ho to abhi 108/112 call karein.)", "Koi purani bimari hai, aur abhi kaun-si medicines chal rahi hain?", "Recent lab reports ya prescription hain jo bhej sakein?"],
    cg: ["मुख्य लच्छन का हे, कब ले हे, अउ मरीज के उमर कतका हे? (छाती म दरद, साँस फूलना या बेहोसी होय त अभी 108/112 म फोन करव।)", "कोनो जुन्ना बीमारी हे, अउ अभी कोन दवई चलत हे?", "हाल के जाँच रिपोर्ट या परचा हे का जउन भेज सकथस?"],
  },
  agri: {
    labels: ["Crop, variety & age", "Symptoms & field conditions", "Inputs used & photos"],
    topics: ["which crop and variety, sowing date or age of the crop, and field area", "what symptoms are seen (leaf colour, spots, pests) and irrigation/weather conditions", "which fertiliser or pesticide was used, and whether photos or a soil health card are available"],
    en: ["Which crop and variety is it, when was it sown (or how old is the crop), and how big is the field?", "What do you see on the plants — yellow leaves, spots, pests? How is the irrigation/water level?", "Which fertiliser or pesticide have you used so far? Can you share photos or the soil health card?"],
    hi: ["कौन-सी फसल और किस्म है, बुवाई कब हुई (या फसल कितने दिन की है), और खेत कितना बड़ा है?", "पौधों पर क्या दिख रहा है — पीली पत्तियाँ, धब्बे, कीड़े? सिंचाई/पानी का स्तर कैसा है?", "अब तक कौन-सी खाद या दवा डाली है? क्या फ़ोटो या मृदा स्वास्थ्य कार्ड भेज सकते हैं?"],
    hing: ["Kaunsi fasal aur variety hai, buwai kab hui (ya fasal kitne din ki hai), aur khet kitna bada hai?", "Paudhon par kya dikh raha hai — peeli pattiyan, dhabbe, keede? Sinchai/paani ka level kaisa hai?", "Ab tak kaunsi khaad ya dawa daali hai? Photos ya soil health card bhej sakte hain?"],
    cg: ["कोन फसल अउ किस्म हे, बोनी कब होइस (या फसल कतका दिन के हे), अउ खेत कतका बड़े हे?", "पौधा म का दिखत हे — पिंवरा पत्ती, दाग, कीरा? पानी/सिंचाई कइसे हे?", "अब तक कोन खातू या दवई डारे हस? फोटो या माटी जाँच कार्ड भेज सकथस?"],
  },
  career: {
    labels: ["Current class / qualification", "Interests & target", "Constraints"],
    topics: ["current class or qualification and marks", "interests, target course or exam", "constraints such as budget, location and timeline"],
    en: ["What is your current class/qualification, and roughly what marks?", "Which subjects or careers interest you — any target course or exam?", "Any constraints — budget, city, or by when you need to decide?"],
    hi: ["अभी आप किस कक्षा/योग्यता में हैं, और लगभग कितने अंक हैं?", "कौन-से विषय या करियर में रुचि है — कोई लक्ष्य कोर्स या परीक्षा?", "कोई सीमा है — बजट, शहर, या कब तक फ़ैसला करना है?"],
    hing: ["Abhi kis class/qualification mein hain, aur approx kitne marks hain?", "Kaun-se subjects ya career mein interest hai — koi target course ya exam?", "Koi constraint hai — budget, city, ya kab tak decide karna hai?"],
    cg: ["अभी कोन कक्छा/योग्यता म हस, अउ लगभग कतका नंबर हे?", "कोन बिसय या करियर म रुचि हे — कोनो लक्ष्य कोर्स या परीक्छा?", "कोनो बंधन हे — बजट, सहर, या कब तक फइसला करना हे?"],
  },
  property: {
    labels: ["Property type & location", "Purpose & stage", "Documents in hand"],
    topics: ["the property type and its location/area", "the purpose (sale, purchase, loan, registration, RERA) and current stage", "which documents (deed, land records, approvals, builder agreement) are available"],
    en: ["What type of property is it (plot, house, flat, land) and where is it located?", "What is the purpose — buying, selling, loan, registration or a builder issue — and at what stage?", "Which documents do you have — sale deed, land records, approvals, builder agreement?"],
    hi: ["संपत्ति किस प्रकार की है (प्लॉट, मकान, फ़्लैट, ज़मीन) और कहाँ स्थित है?", "उद्देश्य क्या है — खरीद, बिक्री, लोन, रजिस्ट्री या बिल्डर की समस्या — और अभी किस चरण में?", "आपके पास कौन-से दस्तावेज़ हैं — रजिस्ट्री/डीड, भू-अभिलेख, स्वीकृतियाँ, बिल्डर एग्रीमेंट?"],
    hing: ["Property kis type ki hai (plot, ghar, flat, zameen) aur kahan hai?", "Purpose kya hai — kharid, bikri, loan, registry ya builder issue — aur kis stage par hai?", "Kaun-se documents hain — sale deed, land records, approvals, builder agreement?"],
    cg: ["संपत्ति कोन किसम के हे (प्लॉट, मकान, फ्लैट, जमीन) अउ कहाँ हे?", "मकसद का हे — खरीदी, बेचई, लोन, रजिस्ट्री या बिल्डर के समस्या — अउ अभी कोन चरण म?", "तोर करा कोन कागज हे — रजिस्ट्री/डीड, भुइयाँ रिकॉर्ड, मंजूरी, बिल्डर एग्रीमेंट?"],
  },
};

const GENERIC: IntakeSet = {
  labels: ["Since when / any deadline", "Key details", "Documents / photos in hand"],
  topics: ["since when the issue exists and any important date", "the key details that apply to this question", "which documents, reports or photos the client has"],
  en: ["Since when has this been an issue, and is there any important date?", "Please share the key details of your question.", "Which documents, reports or photos do you already have?"],
  hi: ["यह समस्या कब से है, और क्या कोई ज़रूरी तारीख है?", "अपने सवाल की मुख्य जानकारी बताइए।", "आपके पास अभी कौन-से दस्तावेज़, रिपोर्ट या फ़ोटो हैं?"],
  hing: ["Yeh problem kab se hai, aur koi important date hai kya?", "Apne sawal ki main details batayein.", "Aapke paas abhi kaun-se documents, reports ya photos hain?"],
  cg: ["ये समस्या कब ले हे, अउ कोनो जरूरी तारीख हे का?", "अपन सवाल के मुख्य बात बतावव।", "तोर करा अभी कोन कागज, रिपोर्ट या फोटो हे?"],
};

export function intakeSet(category?: string): IntakeSet {
  return (category && SETS[category]) || GENERIC;
}

/** Ready-made question for the demo mode, or null when the language needs the generic translated set. */
export function intakeQuestion(category: string | undefined, language: string, index: number): string | null {
  const s = intakeSet(category);
  const i = Math.min(Math.max(index, 0), 2);
  const set = language === "Hindi" ? s.hi : language === "Chhattisgarhi" ? s.cg : language === "Hinglish" ? s.hing : language === "English" ? s.en : null;
  return set ? set[i] ?? null : null;
}
