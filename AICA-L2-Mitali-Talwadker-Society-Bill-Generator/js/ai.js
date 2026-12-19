/* Society Bill Generator - AI features using Google Gemini.
   Privacy: billing figures, "Other charges" descriptions and typed questions are sent.
   The member name, email and phone fields stay on this computer. */
(function () {
  const SBG = (window.SBG = window.SBG || {});
  const KEY_NAME = 'sbg_gemini_key';

  // True when the bill's due date is already over
  const isOverdue = (st) => {
    const d = new Date();
    const today = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
    return !!st.period.dueDate && today > st.period.dueDate;
  };
  const payBy = (st, what) => (isOverdue(st)
    ? `The due date was ${SBG.dmy(st.period.dueDate)}. Kindly pay ${what}at the earliest, as interest at ${st.rates.interest}% per annum applies to late payment. `
    : `Kindly pay ${what}on or before ${SBG.dmy(st.period.dueDate)} to avoid interest at ${st.rates.interest}% per annum. `);

  SBG.ai = {
    getKey: () => localStorage.getItem(KEY_NAME) || '',
    setKey: (k) => (k ? localStorage.setItem(KEY_NAME, k.trim()) : localStorage.removeItem(KEY_NAME)),
    hasKey: () => !!localStorage.getItem(KEY_NAME),

    async ask(prompt, system, model) {
      const key = SBG.ai.getKey();
      if (!key) throw new Error('Add your free Gemini API key under "Society & Rates" > AI settings first.');
      const m = encodeURIComponent(model || 'gemini-flash-latest');
      const res = await fetch(`https://generativelanguage.googleapis.com/v1beta/models/${m}:generateContent`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'x-goog-api-key': key },
        body: JSON.stringify({
          systemInstruction: { parts: [{ text: system }] },
          contents: [{ role: 'user', parts: [{ text: prompt }] }],
          generationConfig: { temperature: 0.3 },
        }),
      });
      let data = {};
      try { data = await res.json(); } catch (e) { /* ignore */ }
      if (!res.ok) throw new Error((data.error && data.error.message) || `Gemini request failed (${res.status})`);
      const parts = (((data.candidates || [])[0] || {}).content || {}).parts || [];
      return parts.map((p) => p.text || '').join('').trim() || '(Gemini returned no text)';
    },

    context(bills, st) {
      return JSON.stringify({
        society_period: `${SBG.dmy(st.period.start)} to ${SBG.dmy(st.period.end)}`,
        bill_due_date: SBG.dmy(st.period.dueDate),
        rates_per_year: st.rates,
        flats: SBG.anonymisedRows(bills),
      });
    },

    reviewPrompt(bills, st, findings) {
      return `Here are this year's maintenance bills of a housing society (amounts in Indian Rupees) and the results of automatic checks.\n\nBILLS:\n${SBG.ai.context(bills, st)}\n\nAUTOMATIC CHECK FINDINGS:\n${JSON.stringify(findings)}\n\nReview the bills before they are issued. Give:\n1. Anomalies or likely errors (name the flat numbers)\n2. Collection risks (biggest defaulters, late payers)\n3. Three practical actions for the managing committee\nKeep it under 250 words. Use short bullet points.`;
    },

    askPrompt(bills, st, question) {
      return `BILL DATA (amounts in Indian Rupees):\n${SBG.ai.context(bills, st)}\n\nQUESTION: ${question}`;
    },

    summaryPrompt(bills, st) {
      return `BILL DATA (amounts in Indian Rupees):\n${SBG.ai.context(bills, st)}\n\nWrite a short summary for the society's managing committee meeting: total billed, arrears position, wings with the highest dues, payment behaviour, and 3 recommendations. Under 180 words, bullet points.`;
    },

    reminderPrompt(b, st, tone, language) {
      return `Write a ${tone} payment reminder message in ${language} from the managing committee of "${st.society.name}" to the member of flat ${b.unit}.\nFacts (use only these, do not invent anything):\n- Bill amount: Rs ${SBG.fmt(b.netDue)}\n${b.received ? `- Already received against this bill (thank the member for it): Rs ${SBG.fmt(b.received)}\n- Balance still due (ask for this amount): Rs ${SBG.fmt(b.outstanding)}\n` : ''}${b.arrears ? `- Of which arrears from earlier bills: Rs ${SBG.fmt(b.arrears)}\n` : ''}- Bill number: ${b.billNo}\n- Bill due date: ${SBG.dmy(st.period.dueDate)}${isOverdue(st) ? ' (this date has ALREADY PASSED: say so, and ask for payment at the earliest)' : ''}\n- Interest on late payment: ${st.rates.interest}% per annum\n- Payment by cheque in favour of "${st.society.chequeFavour}" or NEFT (details on the bill)\nAddress the member as [MEMBER NAME] exactly (it will be filled in later). Under 120 words. Suitable for email or WhatsApp. No subject line.`;
    },

    // Used when no API key is set, so the feature still works in a demo
    templateReminder(b, st) {
      if (b.received) {
        return `Dear [MEMBER NAME],\n\nThank you for your payment of Rs ${SBG.fmt(b.received)} against bill no. ${b.billNo} for flat ${b.unit}. ` +
          `A balance of Rs ${SBG.fmt(b.outstanding)} (out of Rs ${SBG.fmt(b.netDue)}) is still due.\n\n` +
          payBy(st, 'the balance ') +
          `Cheques may be made in favour of "${st.society.chequeFavour}", or you may pay by NEFT using the details on the bill.\n\n` +
          `If you have already paid, please ignore this message.\n\nRegards,\nManaging Committee\n${st.society.name}`;
      }
      return `Dear [MEMBER NAME],\n\nThis is a gentle reminder that Rs ${SBG.fmt(b.netDue)} is due for flat ${b.unit} as per bill no. ${b.billNo}` +
        (b.arrears ? `, which includes arrears of Rs ${SBG.fmt(b.arrears)} from earlier bills` : '') +
        `.\n\n` + payBy(st, '') +
        `Cheques may be made in favour of "${st.society.chequeFavour}", or you may pay by NEFT using the details on the bill.\n\n` +
        `If you have already paid, please ignore this message.\n\nRegards,\nManaging Committee\n${st.society.name}`;
    },

    SYSTEM_ANALYST: 'You are a careful assistant to the treasurer of an Indian co-operative housing society. Answer only from the data given. Write amounts in Indian Rupees with Indian digit grouping (e.g. Rs 1,23,456). If the data does not contain the answer, say so. Be concise.',
    SYSTEM_WRITER: 'You write polite, clear messages for an Indian co-operative housing society managing committee. Never invent facts, amounts or dates.',
  };
})();
