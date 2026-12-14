-- Which compliances the daily job reminds clients about. Law check is internal.
alter table public.compliance_types add column auto_remind boolean not null default true;
update public.compliance_types set auto_remind = false where code = 'LAW_CHECK';

-- Draft messages, editable in the app. A compliance uses the template whose key
-- is its code, otherwise 'default'. Placeholders are filled when sending.
insert into public.templates (key, kind, name, body) values
('default', 'compliance', 'Any other compliance',
$$नमस्ते {name} जी 🙏
{firm} का {compliance} ({period}) बाकी है। अंतिम तारीख: {due_date}
कृपया ज़रूरी जानकारी हमें भेजें।

Dear {name}, {compliance} for {period} is pending. Due date: {due_date}. Please share the required details.
– Vijay Choudhary & Associates$$),

('GSTR1', 'compliance', 'GSTR-1',
$$नमस्ते {name} जी 🙏
{firm} का {compliance} ({period}) 🧾 अंतिम तारीख: {due_date}
कृपया बिक्री के सभी बिल हमें भेजें।

Dear {name}, {compliance} for {period} is due: {due_date}. Please send your sales invoices.
– Vijay Choudhary & Associates$$),

('GSTR3B', 'compliance', 'GSTR-3B',
$$नमस्ते {name} जी 🙏
{firm} का {compliance} ({period}) अंतिम तारीख: {due_date}
कृपया खरीद के बिल भेजें और टैक्स की राशि समय पर जमा करें। 💰

Dear {name}, {compliance} for {period} is due: {due_date}. Please send purchase bills and keep the tax amount ready.
– Vijay Choudhary & Associates$$),

('PF', 'compliance', 'PF Return',
$$नमस्ते {name} जी 🙏
{firm} का {compliance} ({period}) अंतिम तारीख: {due_date}
कृपया वेतन (salary) का विवरण भेजें और चालान समय पर जमा करें।

Dear {name}, {compliance} for {period} is due: {due_date}. Please send the salary details.
– Vijay Choudhary & Associates$$),

('ESI', 'compliance', 'ESI Return',
$$नमस्ते {name} जी 🙏
{firm} का {compliance} ({period}) अंतिम तारीख: {due_date}
कृपया कर्मचारियों का वेतन विवरण भेजें।

Dear {name}, {compliance} for {period} is due: {due_date}. Please send employee salary details.
– Vijay Choudhary & Associates$$),

('TDS_PAYMENT', 'compliance', 'TDS Payment',
$$नमस्ते {name} जी 🙏
{firm} का TDS ({period}) जमा करने की अंतिम तारीख: {due_date}
देरी पर ब्याज लगता है। ⚠️

Dear {name}, TDS for {period} must be deposited. Due date: {due_date}. Interest applies if late.
– Vijay Choudhary & Associates$$),

('TDS_RETURN', 'compliance', 'TDS Return',
$$नमस्ते {name} जी 🙏
{firm} का {compliance} ({period}) अंतिम तारीख: {due_date}
कृपया भुगतान और कटौती का विवरण भेजें।

Dear {name}, {compliance} for {period} is due: {due_date}. Please send payment and deduction details.
– Vijay Choudhary & Associates$$),

('ACCOUNTING', 'compliance', 'Accounting / bank statement',
$$नमस्ते {name} जी 🙏
कृपया {firm} का {period} का बैंक स्टेटमेंट 🏦 और बिल {due_date} तक भेजें।

Dear {name}, please send the bank statement and bills for {period} by {due_date}.
– Vijay Choudhary & Associates$$),

('ROC', 'compliance', 'ROC',
$$नमस्ते {name} जी 🙏
{firm} की ROC फाइलिंग ({period}) अंतिम तारीख: {due_date}
कृपया ज़रूरी दस्तावेज़ 📄 भेजें।

Dear {name}, the ROC filing for {period} is due: {due_date}. Please send the required documents.
– Vijay Choudhary & Associates$$),

('payment', 'payment', 'Payment reminder',
$$नमस्ते {name} जी 🙏
{firm} की बकाया फीस ₹{amount} है। कृपया भुगतान करें।

Dear {name}, your outstanding fee is ₹{amount}. Kindly arrange payment.
– Vijay Choudhary & Associates$$);
