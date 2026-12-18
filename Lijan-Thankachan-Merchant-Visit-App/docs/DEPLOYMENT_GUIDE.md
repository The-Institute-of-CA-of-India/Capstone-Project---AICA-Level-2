# Merch Visits

A phone app for hypermarket merchandisers covering **Lulu, Grand Hyper, City Hypermarket, Al Nasser and HyperMax**, with a live back office for the sales director and the finance director. Version 2.

**Salesman (phone, English/Arabic):**
1. Opens the app and sees **today's plan** from the director, in visiting order, with the director's notes. All other branches are listed below it, nearest first.
2. **GPS check-in** at the branch (must be within 200 m).
3. **Stock check** for **200 ml × 20** and **330 ml × 20** (packs of 20 bottles): Available / Low / Out of stock, packs on shelf, packs in the store room, **packs to order**, facings, **nearest expiry date** and **shelf price**.
4. **Photos** (at least 2) stamped with time, branch, name and GPS.
5. **Store review**: shelf condition (1–5 stars), promotion display yes/no, competitor activity, store manager feedback.
6. **Submit**. It works with no signal and uploads later.

**Sales director (back office):**
- **Dashboard**: today's visits, **plan compliance %**, coverage per chain, instant out-of-stock alerts, photos, director review on each visit, Excel export.
- **Visit planner**: assigns branches per salesman per day, in order and with notes. A **weekly routine** (e.g. "Ahmed: Sunday = these 6 Lulu branches") creates the next 2 weeks of plans in one click.
- **Live map**: where each salesman checked in today, numbered in order with route lines, planned-but-not-visited branches, and a day timeline.
- **Branch status**: every branch of a chain (e.g. all Lulu branches) with last visit, days since, by whom, last stock in packs and nearest expiry. Branches not visited for 7+ days are highlighted.
- **Reports** (7/30/90 days): per salesman planned vs. visited, missed, unplanned, time in stores, average first check-in, out-of-stocks found, order requests, photos and shelf rating. Also coverage and order packs per chain, and a near-expiry list.
- **Branches / Products / Team**: add new chains and branches, new SKUs (with pack size) and logins.

**Finance director:** a **view-only login** (role "Finance") sees the dashboard, map, branch status and reports, but cannot change anything.

| Part | Tool | Cost to start (check current prices) |
|---|---|---|
| App code | Next.js 14 + TypeScript + Tailwind (installable web app, no app store needed) | Free |
| Login, database, photos, live updates | Supabase | Free tier (500 MB DB, 1 GB photos); Pro is $25/month when you grow |
| Hosting | Vercel | Hobby is free but for non-commercial use, so for company use plan on Pro (about $20/month) |
| Code storage | GitHub | Free |
| Optional alert e-mails | Resend | Free up to 3,000 e-mails/month |

At about 1,600 compressed photos (~300 KB each) per month for a team of 5, plan to move Supabase to Pro after 2–3 months, or set an auto-delete rule for photos older than 90 days.

---

## Desktop app (Windows)
`Merch-Visits-Setup-2.0.0.exe` installs the app for the current user (no admin rights needed), with Desktop and Start-menu shortcuts.
- On first run it opens in **Demo mode** with sample salesmen, plans, visits and photos. Choose Sales Director, Salesman or Finance on the sign-in screen.
- To use real data, open **Settings** (gear icon) and paste your Supabase **Project URL** and **anon public key**.
- **View → Phone size** shows the salesman screens at phone size.
- Rebuild it yourself with `scripts/build-desktop.sh`, then in `desktop/`: `npm install`, `npx electron-builder --win dir`, `makensis installer.nsi`.

## Go live in about 30 minutes

### 1. Supabase (database, logins, photos)
1. Create a project at **supabase.com**. Choose the region closest to Kuwait (e.g. **Frankfurt** or **Mumbai**).
2. **SQL Editor → New query** → paste all of `supabase/schema.sql` → **Run**.
3. New query → paste `supabase/schema_v2.sql` → **Run** (planner, packs, finance role).
4. New query → paste `supabase/seed.sql` → **Run**. This creates the 5 chains, a starter branch list and the 200 ml × 20 and 330 ml × 20 products.
   *(Already on version 1? Run only `schema_v2.sql` and then `seed.sql`.)*
5. **Authentication → Providers → Email**: turn **off** "Allow new users to sign up" (only the director creates logins). Turn off "Confirm email".
6. **Authentication → Users → Add user**: create your own director account (email + password).
7. SQL Editor → run (with your email):
   ```sql
   update public.profiles set role = 'director', full_name = 'Sales Director'
   where id = (select id from auth.users where email = 'director@yourcompany.com');
   ```
8. **Project Settings → API**: copy the **Project URL**, the **anon public** key and the **service_role** key.

### 2. GitHub (code)
1. Create a new **private** repository, for example `merch-visit-app`.
2. Upload this folder: on GitHub use **Add file → Upload files**, or run:
   ```bash
   git init && git add . && git commit -m "Merch Visits v1"
   git branch -M main
   git remote add origin https://github.com/<you>/merch-visit-app.git
   git push -u origin main
   ```

### 3. Vercel (put it online)
1. **vercel.com → Add New → Project → Import** your GitHub repo.
2. Add 3 **Environment Variables** (from step 1.8):
   - `NEXT_PUBLIC_SUPABASE_URL`
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY`
   - `SUPABASE_SERVICE_ROLE_KEY`
3. **Deploy**. You get a link like `https://merch-visit-app.vercel.app`. You can add your own domain later, for example `visits.yourcompany.com`.

### 4. Set up the team (in the app, as director)
1. Open the link → sign in → **Team → Add** each salesman (role Salesman), and the finance director (role **Finance (view only)**).
2. **Branches**: the starter list has 19 Lulu branches (4 marked "opening" and switched off), 25 Grand Hyper, 7 City Hypermarket, 1 Al Nasser and 2 HyperMax. It was built from public sources, so **check it with your team**. Then add the missing City Hypermarket, Al Nasser and HyperMax branches with **+ Add** or **Import CSV** (`supabase/branches_template.csv`). New chains: **Add chain**. GPS pins are optional: the **first check-in at each branch saves its location automatically**. You can also stand in the store and press **Use my location**.
3. **Products**: 200 ml × 20 and 330 ml × 20 are ready. Add more SKUs any time, with their pack size.
4. **Visit planner → Weekly routine**: for each salesman and weekday, tick the branches. Press **Create plans for next 2 weeks**, and repeat that every other week. Use **Daily plan** for one-off changes and notes ("check the new chiller display").

### 5. Install on the salesmen's phones
- **iPhone (Safari):** open the link → Share → **Add to Home Screen**.
- **Android (Chrome):** open the link → ⋮ → **Install app** / **Add to Home screen**.
- On first use, allow **Location** and **Camera**.

### 6. Optional: out-of-stock e-mail to the director
The dashboard already alerts live (pop-up and browser notification). For e-mail as well:
```bash
npx supabase functions deploy oos-alert --no-verify-jwt --project-ref <your-ref>
npx supabase secrets set RESEND_API_KEY=re_xxx ALERT_EMAIL_TO=director@company.com ALERT_EMAIL_FROM="Merch Visits <alerts@yourdomain.com>"
```
Then go to Supabase → **Database → Webhooks → Create**: table `alerts`, event `INSERT`, type Edge Function → `oos-alert`.

---

## Built-in checks against cheating
- **GPS check-in:** the salesman must be within the branch radius (default 200 m, adjustable per branch).
- **Photo proof:** every photo is stamped with date and time (Kuwait), branch, salesman name and GPS coordinates. The stamp is burned into the image, so it cannot be edited out.
- **Fresh photos only:** gallery photos older than 5 minutes are rejected.
- **Data separation:** each salesman sees only his own visits. Only the director sees everything. This is enforced in the database, not only in the app.
- **Time on site:** check-in and check-out times are recorded, and the dashboard shows the duration of every visit.

## Run it on a computer (developers)
```bash
cp .env.example .env.local   # fill in the 3 keys
npm install
npm run dev                  # http://localhost:3000
```
GPS and camera need HTTPS on phones, so test on the Vercel link or use `npx localtunnel`.

## Project map
```
supabase/schema.sql          tables, security rules, triggers, photo bucket, realtime
supabase/schema_v2.sql       v2: visit plans, weekly routine, packs, expiry, price, review, finance role
supabase/seed.sql            5 chains, starter branch list, 200/330 ml × 20 products
supabase/functions/oos-alert optional e-mail alert
src/app/login                sign-in (EN/AR)
src/app/app                  salesman: branch list + visit flow
src/app/admin                director: dashboard, planner, map, branch status, reports, branches, products, team
src/app/api/admin/users      creates salesman logins (server only)
src/lib/offline.ts           offline queue + sync
src/lib/image.ts             photo resize + proof stamp
src/lib/export.ts            Excel export
PROMPT.md                    master prompt for future changes with Claude Code
```

## Ideas for version 3
Route optimisation (shortest driving order) · planogram compliance score · share of shelf vs. competitors · photo AI check (is our product actually on the shelf?) · WhatsApp daily summary to the director · sales-order hand-off to your ERP · native app-store build with Capacitor.

_Live app: https://merch-visits.vercel.app_
