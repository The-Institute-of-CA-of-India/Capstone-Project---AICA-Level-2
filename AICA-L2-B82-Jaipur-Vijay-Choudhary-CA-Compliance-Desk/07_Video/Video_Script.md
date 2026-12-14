# Video script: CA Compliance Desk (about 6 minutes)

**Record the demo only, never the live app.** Keep your face visible throughout and share the screen.

## Before recording

- [ ] Demo open at <http://localhost:3100>, signed in as `owner@example.test` (password `invented-test-pass`)
- [ ] A private (incognito) window ready for `staff@example.test`
- [ ] Other tabs closed, WhatsApp chats and notifications off
- [ ] Browser zoom set so the text is large
- [ ] One full practice run

Easy way to record face and screen: a Zoom meeting with only you, camera on, share screen,
Record to this computer. It saves an `.mp4`.

---

## 1. Introduction (0:00 to 0:30) · face

> "Namaste. Main CA Vijay Choudhary, Jaipur se. AICA Level 2, Batch 82, CoE Jaipur.
> Mera capstone project hai **CA Compliance Desk**: chhoti CA practice ke liye ek app, jo batati
> hai ki **aaj kya karna hai, kise yaad dilana hai, aur kiski fees baaki hai**."

## 2. The problem (0:30 to 1:10) · face

> "Mere office ka poora kaam ek Google Sheet aur uske script par chalta tha. Usme paanch badi
> dikkatein thi:
> script kabhi-kabhi data hi mita deta tha;
> return file hone ka koi status nahi tha, isliye alert aate rehte the;
> overdue kaam dikhta hi nahi tha;
> WhatsApp message haath se likhne padte the;
> aur sabse gambhir, **portal ke password khule pade the**."

## 3. How it was built (1:10 to 1:40) · face

> "Maine ye app **Claude Code** se banayi. Pehle poori zaroorat ek detailed prompt mein likhi.
> Phir paanch phases: design, due dates, reminders, payments aur vault, aur purane data ka import.
> Har phase ke baad test hua, tabhi agla shuru hua.
> Technology hai Next.js, TypeScript aur Supabase."

## 4. Today screen (1:40 to 2:20) · demo

**Show:** the three number cards, then scroll the list.

> "App kholte hi ye Today screen aati hai. Upar teen numbers: overdue, agle 7 din ke kaam, aur
> baaki fees. Laal matlab overdue, aur saath mein likha bhi hai ki kitne din se.
> (Ye sab demo ka nakli data hai.)"

**Do:** on one card press **Mark filed**, then **Confirm filed**.

> "Return file karte hi Mark filed. ARN bhi likh sakte hain. Ab is kaam ka reminder nahi aayega."

## 5. Clients and automatic due dates (2:20 to 3:00) · demo

**Do:** **Clients** → **Demo Traders** → **Compliances** tab. Then **More** → compliance rules.

> "Har client par uske compliances lage hain: GST, TDS, PF, ESI, ROC, Accounting.
> Due date type nahi karni padti, app **aage 12 mahine** ki khud banati hai.
> Niyam badle ya government date badhaye, to yahan se badal sakte hain.
> QRMP walon ke liye quarterly GSTR-1 aur 3B alag se hain."

## 6. WhatsApp reminders (3:00 to 3:40) · demo

**Do:** **Remind** → **Queue**. Show a message. **Do not press Send inside WhatsApp**: the demo
numbers are made up and could belong to a real person.

> "Message Hindi aur English mein apne aap taiyaar hai: client ka naam, kaam, period aur tareekh.
> **Send on WhatsApp** dabane par WhatsApp khulta hai aur send main khud karta hoon.
> Koi paid API nahi, aur client ko galti se apne aap kuch nahi jata."

## 7. Payments (3:40 to 4:10) · demo

**Do:** **Payments**, then open one client's **Payments** tab.

> "Har client ka bill aur receipt ka ledger hai, isliye balance ka hisaab saaf rehta hai.
> Jinki fees baaki hai, unhe ek button se reminder line mein daal sakte hain."

## 8. Security (4:10 to 5:10) · demo (the most important part)

**Do:** **Demo Traders** → **Logins** → **Reveal** → enter the password → show the masked value opening.

> "Portal password ab **encrypted** rehte hain, AES-256 se. Dekhne ke liye apna password dobara
> dena padta hai."

**Do:** **More** → audit log. Point to the reveal entry.

> "Aur kisne kab password dekha, ye yahan record hota hai."

**Do:** switch to the private window, sign in as `staff@example.test`.

> "Ye staff ka login hai. Na Payments, na passwords. Ye rok sirf button chhupa kar nahi,
> **database level par** lagi hai."

## 9. Real use and learning (5:10 to 5:45) · face

> "Ye sirf demo nahi hai. Ise online daal kar maine apne office ke data ke saath shuru kiya hai,
> aur phone par bhi chalti hai.
> Asli data daalte waqt pata chala ki sheet aur soch mein fark hota hai: master list purani thi,
> month ke naam ka matlab samjhana pada, aur QRMP ke liye alag niyam banane pade.
> Seekh ye mili ki AI se kaam tezi se hota hai, par **jaanch CA ko hi karni padti hai**."

## 10. Close (5:45 to 6:00) · face

> "Aage staff jodna, QRMP ka PMT-06 aur WhatsApp Business API plan mein hai.
> CA Compliance Desk: koi deadline na chhoote, aur client ka data surakshit rahe.
> Dhanyavaad."

---

## Likely questions

| Question | Short answer |
|---|---|
| Data kahan rehta hai? | Supabase database mein; har table par row-level security |
| Phone kho gaya to? | Login chahiye; owner staff ko band kar sakta hai |
| WhatsApp apne aap kyun nahi? | Kharcha aur account block ka khatra; baad mein official API jud sakti hai |
| AI ne galti ki to? | Tests, check-only import, aur due dates CA khud confirm karta hai |
