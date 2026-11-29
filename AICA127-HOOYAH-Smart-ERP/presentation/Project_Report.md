# HOOYAH Smart ERP — Updated project report
**CA Ranjith Sha | Membership 560394 | ICAI AICA Level 2, Batch 127, Muscat (Oman) | 29 November 2026**

## Executive summary
A rural socks manufacturing enterprise in Wayanad, Kerala, is the business context. Periodic physical stock counts and reliance on external accounting support motivate a simple employee transaction-capture interface and timely owner MIS, with CA oversight. This is an individual educational prototype, not a production rollout. All figures are synthetic.

## Tools and learning
ChatGPT assisted requirements, prompting, accounting logic, debugging, validation and documentation. Google AI Studio supported React/TypeScript web development; Gemini extracts invoice images into structured drafts; Supabase provides authentication, PostgreSQL, RLS and accounting functions; Manus AI with Capacitor packages the web application into Android; GitHub maintains public educational source and evidence. The participant supplied business requirements, accounting judgments and test review.

Day 1: CA Krupal Shah — prompting and governance. Day 2: CA Sulabh Gupta — vision and dashboard concepts. Day 3: CA Bhavin Goklani — Python/programming exposure. Day 4: CA Harpreet Singh — Google AI Studio, Supabase and Android development, including the Manus classroom exercise. Day 5: CA Prabhaw Kumar Agarwalla — workflow automation and MCP concepts. Python and n8n/MCP are learning exposure, not deployed ERP components.

## Architecture and development journey
Employee captures invoice → authenticated Supabase Edge Function calls Gemini → structured unposted draft → human review and mapping → deterministic purchase RPC → inventory WAC and balanced journal → owner reports. AI never posts independently. The team of tools was used iteratively to resolve integration, accounting, security and mobile login problems; credentials were rotated and selected access controls checked. V9.1 login improvements support browser use. Public source is intentionally separate from the working preview.

## Accounting demonstration
One synthetic credit purchase DEMO-YARN-001 (simulated 1 December 2026): 100 kg black yarn × INR 360 = INR 36,000, illustrative recoverable IGST INR 1,800, total INR 37,800. Dr raw materials 36,000; Dr simulated GST 1,800; Cr supplier payable 37,800. Opening 30 kg × 265 = 7,950; closing 130 kg, INR 43,950, WAC 338.0769/kg. No immediate profit impact. Trial balance INR 44,83,850 on each side. Cash/bank 233,000; inventory 114,050; receivables 50,000; supplier payables 1,183,800. No real tax credit or payment is claimed. The 28 November live re-scan returned the expected data without reposting; earlier AI total inconsistency illustrates the need for review.

## Controls and evidence
Selected checks: RLS enabled on 28 tables; 34 policies; 16 views; unassigned authenticated user returned zero rows in three selected views. Duplicate control was tested separately; same-key retry and comprehensive authorization remain untested. Secrets stay server-side; only publishable keys belong in the client. Full production security, clean database restore and the educational frontend build remain unverified. See original evidence files. One restricted sample posting is demonstrated, not a complete manufacturing or statutory tax system.

## Android milestone
Manus compiled a private debug APK using Capacitor, Android SDK 36 and JDK 21. ARM64 AAPT2 override resolved host incompatibility. Package com.hooyah.smarterp, version 9.1, API 24+, approximately 10.26 MB. Manus reports lint, build, sync, APK signature and assembly passed; no live database changes. Desktop and Android browser access were reported working by the participant. Physical APK login and camera/gallery tests remain unconfirmed; iPhone login attempt remains unresolved. Public Android educational source is separately sanitized and has not been rebuilt. Original APK is not published.

## Roadmap and conclusion
Pilot inventory reconciliation, production issues, attendance/payroll, cost per pair, quotations, billing and workflow automation after further controls and testing. Track entry time, stock variance and review effort without claiming measured savings. AI assists routine work; accounting principles, human authorization and professional judgment remain central.

## References and submission
ICAI AICA Level 2 v7.0 manual, pp. 3, 6 and Annexure D; Batch 127 course archive; original web source and evidence in this repository; Manus Android test build report and conversation, 28 November 2026. Presentation and source are educational deliverables. Video and formal ICAI pull request/form submission remain pending at this report date.
