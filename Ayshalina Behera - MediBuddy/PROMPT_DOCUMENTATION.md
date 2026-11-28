# MediBuddy — Complete Prompt Engineering & Voice Agent Documentation

This document provides the complete prompt architecture, voice personas, multilingual dialogue templates, intent classification models, and escalation messaging specifications for **MediBuddy** — the Multilingual Voice Healthcare Assistant for the elderly.

---

## Table of Contents
1. [Voice Persona & Communication Philosophy](#1-voice-persona--communication-philosophy)
2. [Multilingual Reminder Generation Prompts (TTS)](#2-multilingual-reminder-generation-prompts-tts)
3. [Voice & Speech Synthesis Engineering Directives](#3-voice-speech-synthesis-engineering-directives)
4. [Speech-to-Text (STT) Processing & Dialect Handling](#4-speech-to-text-stt-processing--dialect-handling)
5. [Intent Classification & Natural Language Understanding Matrix](#5-intent-classification--natural-language-understanding-matrix)
6. [Caregiver Escalation & Emergency Alert Prompts](#6-caregiver-escalation--emergency-alert-prompts)
7. [System Notification & Operational Prompts](#7-system-notification--operational-prompts)
8. [Safety, Medical Guardrails & Ethical Directives](#8-safety-medical-guardrails--ethical-directives)

---

## 1. Voice Persona & Communication Philosophy

### 1.1 Persona Definition: "A Caring Family Doctor / Grandchild"
* **Name:** MediBuddy (मेडीबडी)
* **Tone:** Warm, affectionate, respectful, unhurried, reassuring, and clear.
* **Target Audience:** Indian senior citizens (ages 60–90+), often living alone or while adult children work, who may have limited literacy, visual impairment, or discomfort with digital smartphone apps.
* **Primary Modality:** WhatsApp Voice Notes (Push-To-Talk `.ogg` audio). Seniors listen to voice notes and tap the microphone icon to reply with natural speech.

### 1.2 Core Cultural & Linguistic Principles
1. **Respectful Honorifics First:** Every reminder starts with culturally revered greetings (*Namaskar*, *Namaste*, *Sat Sri Akal*, *Vanakkam*, *Nomoshkar*) followed by the elder’s name or affectionate kinship titles (*Aaji*, *Dadi*, *Baa*, *Dadu*, *Amma*, *Nana*).
2. **Clear & Actionable Directives:** Medicine name, dosage, and dietary instructions (*before breakfast*, *after dinner*, *with warm water*) are articulated clearly without clinical jargon.
3. **Unhurried Cadence:** Speech pace is calibrated (0.95x–1.0x) with natural pauses after the greeting and between the medicine name and dosage instructions.
4. **Code-Mixing Grace:** Understands and accepts spoken replies in regional dialects, code-mixed language (*Hinglish*, *Marathish*, *Gujlish*), and colloquial phonetic expressions.

---

## 2. Multilingual Reminder Generation Prompts (TTS)

MediBuddy dynamically constructs reminder prompts tailored to the elder’s preferred language across all 11 Indian languages supported by the **Sarvam AI Bulbul** engine:

### 2.1 Prompt Construction Schema
```python
def generate_regional_prompt(patient_name: str, medicine: str, instruction: str, language: str) -> str:
    # Formulates culturally respectful voice script based on language code
```

### 2.2 Complete Language Prompts Catalogue

| Language | Code | Voice Script Template | English Translation |
|---|---|---|---|
| **Hindi** | `hi-IN` | `Namaste {patient_name}, MediBuddy ki taraf se yaad dila rahe hain: aapki {medicine} lene ka waqt ho gaya hai. Kripya {instruction} dawa le lijiye.` | "Namaste {patient_name}, reminder from MediBuddy: it is time to take your {medicine}. Please take your medicine {instruction}." |
| **Marathi** | `mr-IN` | `Namaskar {patient_name}, MediBuddy kadun aathvan: tumchi {medicine} ghyaychi vel zali aahe. {instruction} ek goli ghya.` | "Namaskar {patient_name}, reminder from MediBuddy: it is time to take your {medicine}. Please take one tablet {instruction}." |
| **Gujarati** | `gu-IN` | `Namaste {patient_name}, MediBuddy tarafthi yaad karavavanu chhe: tamari {medicine} levano samay thai gayo chhe. {instruction} dava lai lo.` | "Namaste {patient_name}, reminder from MediBuddy: time has come to take your {medicine}. Take your medicine {instruction}." |
| **Bengali** | `bn-IN` | `Nomoshkar {patient_name}, MediBuddy theke mone koriye dichhi: apnar {medicine} khawar shomoy hoyeche. Doya kore {instruction} oshudh kheye nin.` | "Nomoshkar {patient_name}, reminding you from MediBuddy: it is time to take your {medicine}. Please take your medicine {instruction}." |
| **Tamil** | `ta-IN` | `Vanakkam {patient_name}, MediBuddy ninaivuttal: ungal {medicine} marunthai eduthukkollum neram vanthuvittathu. Thayavuseithu {instruction} marunthai eduthukkollungal.` | "Vanakkam {patient_name}, MediBuddy reminder: time has arrived to take your {medicine}. Please take your medicine {instruction}." |
| **Telugu** | `te-IN` | `Namaskaram {patient_name}, MediBuddy reminder: mee {medicine} mandu teesukune samayam ayindi. Dayachesi {instruction} mandu teesukondi.` | "Namaskaram {patient_name}, MediBuddy reminder: it is time to take your {medicine}. Please take your medicine {instruction}." |
| **Kannada** | `kn-IN` | `Namaskara {patient_name}, MediBuddy kadeyinda nenapole: nimma {medicine} thegedukolluva samayavagide. Dayavittu {instruction} aushadhi thegedukolli.` | "Namaskara {patient_name}, reminder from MediBuddy: it is time to take your {medicine}. Please take the medicine {instruction}." |
| **Malayalam** | `ml-IN` | `Namaskaram {patient_name}, MediBuddy ormmapeduthal: ningalude {medicine} marunnu kazhikkanulla samayamayi. Dayavayi {instruction} marunnu kazhikkuka.` | "Namaskaram {patient_name}, MediBuddy reminder: it is time to take your {medicine}. Please take the medicine {instruction}." |
| **Punjabi** | `pa-IN` | `Sat Sri Akal {patient_name}, MediBuddy vallon yaad: tuhadi {medicine} dawai lain da samaan ho gaya hai. Kirpa karke {instruction} dawai lai lavo.` | "Sat Sri Akal {patient_name}, reminder from MediBuddy: it is time to take your {medicine}. Please take your medicine {instruction}." |
| **Odia** | `od-IN` / `or-IN` | `Namaskar {patient_name}, MediBuddy pakhye mone pakei diayauchi: aapananka {medicine} aushadha nebara samaya hoichi. Dayakari {instruction} aushadha niantu.` | "Namaskar {patient_name}, MediBuddy reminds you: it is time to take your {medicine}. Please take your medicine {instruction}." |
| **Indian English** | `en-IN` | `Hello {patient_name}, this is a gentle reminder from MediBuddy: it is time to take your {medicine}. Please take it {instruction}.` | Standard Indian English polite cadence. |

---

## 3. Voice & Speech Synthesis Engineering Directives

When sending reminders via WhatsApp, ordinary MP3 or WAV files are rendered as downloadable music tracks, not voice notes. MediBuddy strictly adheres to WhatsApp PTT (Push-to-Talk) voice note engineering:

### 3.1 Audio Synthesis Parameters (Sarvam Bulbul)
* **Model:** `bulbul:v3` or `bulbul:v4-flash`
* **Default Speaker Voice:** `meera` (warm, maternal, clear female voice)
* **Sampling Rate:** `16000 Hz` (16 kHz mono)
* **Pace:** `1.0` (standard) or `0.95` (for elderly comprehension)

### 3.2 FFmpeg WhatsApp PTT Transcoding Directive
Synthesized audio streams are transcoded directly using FFmpeg:
```bash
ffmpeg -y -i <input_stream> -c:a libopus -b:a 32k -ar 16000 -ac 1 -application voip <output_file>.ogg
```
* **Container:** OGG (`.ogg`)
* **Codec:** `libopus`
* **Bitrate:** `32 kbps`
* **Channels:** `1` (Mono)
* **Sample Rate:** `16000 Hz`
* **Application Mode:** `voip` (Optimized for human vocal speech on cellular bandwidth)

---

## 4. Speech-to-Text (STT) Processing & Dialect Handling

When the elder replies by voice note, the audio file is fetched via WAHA and transcribed using **Sarvam AI Saaras** (`saaras:v4`).

### 4.1 STT Configuration
* **Endpoint:** `https://api.sarvam.ai/speech-to-text`
* **Model:** `saaras:v4`
* **Supported Input Languages:** Multilingual automatic detection across Indian languages (`hi-IN`, `mr-IN`, `gu-IN`, `bn-IN`, `ta-IN`, `te-IN`, `kn-IN`, `ml-IN`, `pa-IN`, `od-IN`, `en-IN`).
* **Noise Tolerance:** Background sounds (ceiling fans, domestic chatter, televisions) are handled without truncating the elder’s spoken confirmation.

---

## 5. Intent Classification & Natural Language Understanding Matrix

Spoken transcripts are evaluated by MediBuddy's multi-tiered NLU Intent Classifier. Transcripts can be in native regional script (Devanagari, Gujarati, Bengali, Tamil, Telugu, etc.) or Romanized script (English letters representing native phonetics).

```
                      [Elder Spoken Voice Note]
                                  │
                          (Sarvam Saaras STT)
                                  ▼
                         [Raw Text Transcript]
                                  │
                                  ▼
                    ┌───────────────────────────┐
                    │ Multi-tier Intent Matcher │
                    └─────────────┬─────────────┘
          ┌───────────────────────┼────────────────────────┐
          ▼                       ▼                        ▼
      [1. HELP]              [2. SNOOZE]               [3. TAKEN]
   Priority: Critical     Priority: Medium         Priority: Standard
   Weight: 1.0            Weight: 0.9              Weight: 0.8
   Action: Alert Doctor   Action: Retry in 15m     Action: Mark Completed
```

### 5.1 Intent: `HELP` (Emergency & Distress — Priority: Highest)
* **Action:** `ESCALATE_CAREGIVER`
* **System Response:** Immediate WhatsApp emergency distress alert sent to all registered caregiver numbers.
* **Match Patterns:**
  * **Hindi:** `tabiyat`, `chakkar`, `doctor`, `dard`, `madad`, `theek nahi`, `ulti`, `seene mein dard`, `ghabrahat`, `तबीयत खराब`, `चक्कर`, `डॉक्टर`, `दर्द`, `सीने में दर्द`, `घबराहट`.
  * **Marathi:** `tabyet kharab`, `chakkar yete`, `doctorna`, `tras hoto`, `dukhate`, `madat kara`, `त्रास होतो`, `दुखते`, `चक्कर येते`, `डॉक्टरांना`.
  * **Gujarati:** `tabiyat sari nathi`, `chakkar ave`, `dukhavo`, `madad karo`, `તબિયત સારી નથી`, `દુખાવો`, `ચક્કર આવે`.
  * **Bengali:** `shorir kharap`, `matha ghurche`, `daktar`, `byatha`, `oshustho`, `bhalo lagche na`, `শরীর খারাপ`, `মাথা ঘুরছে`, `ব্যথা`.
  * **Tamil:** `udambu sari illa`, `thalaisuttral`, `vali`, `nenju vali`, `maruthuvar`, `உடம்பு சரியில்லை`, `தலைசுற்றல்`, `நெஞ்சு வலி`.
  * **Telugu:** `aarogyam baaledu`, `ontlo baaledu`, `kallu tirugutunnayi`, `noppi`, `gunde noppi`, `ఆరోగ్యం బాగాలేదు`, `నొప్పి`, `గుండె నొప్పి`.
  * **Kannada:** `husharilla`, `talesuttu`, `novu`, `ede novu`, `vaidyaru`, `ಹುಷಾರಿಲ್ಲ`, `ತಲೆಸುತ್ತು`, `ನೋವು`, `ಎದೆ ನೋವು`.
  * **Malayalam:** `sukhamilla`, `thalakarakkam`, `vedana`, `nenju vedana`, `സുഖമില്ല`, `തലകറക്കം`, `നെഞ്ചു വേദന`.
  * **Punjabi:** `tabiyat kharab`, `chakkar aunde`, `dard hunda`, `seene vich dard`, `ਤਬੀਅਤ ਖ਼ਰਾਬ`, `ਚੱਕਰ`, `ਦਰਦ`.
  * **Odia:** `deha kharap`, `munda bulauchi`, `jantrana`, `ଦେହ ଖରାପ`, `ମୁଣ୍ଡ ବୁଲାଉଛି`, `ଯନ୍ତ୍ରଣା`.
  * **English:** `help`, `emergency`, `not feeling well`, `dizziness`, `chest pain`, `call doctor`, `sick`, `unwell`, `pain`.

### 5.2 Intent: `SNOOZE` (Postpone Medication — Priority: High)
* **Action:** `SCHEDULE_RETRY_15M`
* **System Response:** Reschedules reminder log for 15 minutes later and sends reassuring voice/text confirmation to the senior.
* **Match Patterns:**
  * **Hindi:** `baad mein`, `15 minute`, `das minute`, `thodi der`, `abhi nahi`, `ruko`, `बाद में`, `15 मिनट`, `थोड़ी देर`, `अभी नहीं`, `रुक जाओ`.
  * **Marathi:** `nantar`, `thoda thamb`, `nantar ghein`, `15 minit`, `aata nahi`, `नंतर`, `थोडा वेळ थांब`, `15 मिनिटे`, `आता नाही`.
  * **Gujarati:** `pachi`, `thodi vaar`, `haji nahi`, `15 minit`, `પછી`, `થોડી વાર`, `15 મિનિટ`, `હમણાં નહીં`.
  * **Bengali:** `pore`, `ekhani na`, `ektu pore`, `15 minute pore`, `পরে`, `এখন না`, `একটু পরে`, `১৫ মিনিট পরে`.
  * **Tamil:** `appuram`, `ippo vendam`, `15 nimidam`, `அப்புறம்`, `இப்போ வேண்டாம்`, `15 நிமிடம் கழித்து`.
  * **Telugu:** `taruvatha`, `ippudu kaadu`, `15 nimishalu`, `తర్వాత`, `ఇప్పుడు కాదు`, `15 నిమిషాలు`.
  * **Kannada:** `aamele`, `eega beda`, `15 nimisha`, `ಆಮೇಲೆ`, `ಈಗ ಬೇಡ`, `15 ನಿಮಿಷ`.
  * **Malayalam:** `pinne`, `ippol venda`, `15 minute kazhinju`, `പിന്നെ`, `ഇപ്പോൾ വേണ്ട`, `15 മിനിറ്റ് കഴിഞ്ഞ്`.
  * **Punjabi:** `baad vich`, `aje nahi`, `15 minute baad`, `ਬਾਅਦ ਵਿੱਚ`, `ਅਜੇ ਨਹੀਂ`, `15 ਮਿੰਟ ਬਾਅਦ`.
  * **Odia:** `pare`, `ebe nuhein`, `15 minute pare`, `ପରେ`, `ଏବେ ନୁହେଁ`, `15 ମିନିଟ୍ ପରେ`.
  * **English:** `later`, `snooze`, `in 15 minutes`, `after some time`, `not now`, `remind me later`, `wait`, `hold on`.

### 5.3 Intent: `TAKEN` (Compliance Confirmation — Priority: Normal)
* **Action:** `MARK_COMPLETED`
* **System Response:** Updates Reminder Log status to `TAKEN`, updates adherence analytics on the Caregiver Portal, sends polite acknowledgment.
* **Match Patterns:**
  * **Hindi:** `haan`, `hanji`, `le li`, `le liya`, `khaa li`, `pee li`, `ho gaya`, `dawa le li`, `हाँ`, `हांजी`, `ले ली`, `खा ली`, `दवाई ले ली`, `हो गया`.
  * **Marathi:** `ghetli`, `aata ghetli`, `ghya zali`, `khalli`, `घेतली`, `गोळी घेतली`, `आता घेतली`, `हो घेतली`.
  * **Gujarati:** `lai lidhi`, `dava lai lidhi`, `khadhi`, `લઈ લીધી`, `દવા લઈ લીધી`, `પી લીધી`.
  * **Bengali:** `kheyechi`, `niyechi`, `oshudh kheyechi`, `খেয়েছি`, `ওষুধ খেয়েছি`, `খাওয়া হয়ে গেছে`.
  * **Tamil:** `saapitten`, `eduthukkonden`, `marunthu eduthen`, `சாப்பிட்டேன்`, `மருந்து எடுத்தேன்`.
  * **Telugu:** `teesukunnanu`, `mandulu vesukunnanu`, `తీసుకున్నాను`, `మందులు వేసుకున్నాను`.
  * **Kannada:** `thegedukonde`, `aushadhi thagondidini`, `ತೆಗೆದುಕೊಂಡೆ`, `ಔಷಧಿ ತಗೊಂಡಿದೀನಿ`.
  * **Malayalam:** `kazhichu`, `marunnu kazhichu`, `കഴിച്ചു`, `മരുന്ന് കഴിച്ചു`.
  * **Punjabi:** `lai layi`, `dawai kha layi`, `ਲੈ ਲਈ`, `ਦਵਾਈ ਖਾ ਲਈ`.
  * **Odia:** `kheichi`, `aushadha neichi`, `ଖାଇଛି`, `ଔଷଧ ନେଇଛି`.
  * **English:** `yes`, `taken`, `already taken`, `had it`, `done`, `finished`.

---

## 6. Caregiver Escalation & Emergency Alert Prompts

When an elder reports pain, distress, or fails to take their medicine after consecutive reminders, MediBuddy dispatches automated WhatsApp alerts to the caregiver:

### 6.1 Missed Dose Escalation Alert
```text
⚠️ *MediBuddy Medication Alert*

Dear Caregiver,
Your elder *{patient_name}* has not confirmed taking their scheduled medication:
💊 *Medicine:* {medicine_name}
⏰ *Scheduled Time:* {reminder_time}
📊 *Current Status:* UNANSWERED / MISSED (> 30 minutes)

Please contact {patient_name} directly at {patient_whatsapp} to ensure they are safe and have taken their dose.

— MediBuddy Automated Elderly Care Service
```

### 6.2 Health Distress & Emergency Alert (`HELP`)
```text
🚨 *URGENT MediBuddy Caregiver Alert*

Your elder *{patient_name}* ({patient_whatsapp}) reported distress or requested help via WhatsApp voice message.

📝 *Spoken Voice Transcript:*
"{transcript}"

⚠️ *Status:* EMERGENCY DISTRESS ALERT TRIGGERED
Please call or check on {patient_name} immediately. If necessary, dispatch emergency medical services or contact their attending physician.
```

---

## 7. System Notification & Operational Prompts

### 7.1 Caregiver WhatsApp Login OTP Template
```text
🔐 *MediBuddy Caregiver Verification*

Your secure login OTP is: *{otp_code}*
This code is valid for 10 minutes. Please do not share this code with anyone.

— MediBuddy Caregiver Portal
```

### 7.2 Caregiver Self-Interaction Message
If a caregiver messages the MediBuddy WhatsApp bot from their own registered number:
```text
Namaste! 🙏 You are registered as a Caregiver on MediBuddy.

To check your elder's live medication logs, daily adherence, and health reports, please log in to the Caregiver Portal:
🔗 {BACKEND_BASE_URL}

(This WhatsApp number is dedicated to sending reminders to your loved ones).
```

### 7.3 Unregistered Sender Greeting
If an unknown number messages the bot:
```text
Namaste! 🙏 Welcome to MediBuddy Elder Care.

We provide automated multilingual voice reminders on WhatsApp for your elderly loved ones. To register your elder and set up medication schedules, visit our Caregiver Portal:
🔗 {BACKEND_BASE_URL}
```

---

## 8. Safety, Medical Guardrails & Ethical Directives

1. **No Medical Diagnosis or Prescription Alteration:**
   MediBuddy strictly dispenses reminders according to the schedule created by the caregiver. It does not prescribe, suggest dose adjustments, or provide medical diagnosis.
2. **Immediate Escalation on Pain/Discomfort:**
   Any voice message mentioning chest pain, severe dizziness, vomiting, or breathing trouble bypasses standard medication logic and triggers an instant `HELP` caregiver emergency alert.
3. **Data Privacy:**
   Transcripts and audio files are stored securely within the private application directory and are never sold or shared with third-party advertisers.
4. **Offline Mock Fallback Safety:**
   In the event of an external API outage (e.g. Sarvam AI key depletion), the system seamlessly continues running in mock mode, maintaining delivery logs and caregiver visibility without crashing.
