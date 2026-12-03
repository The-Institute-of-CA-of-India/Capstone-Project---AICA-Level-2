/* WO MIS — audit trail, users & settings, backup/restore, help */
'use strict';
(function (M) {
  const E = M.esc;
  const $ = (s, r) => (r || document).querySelector(s);
  const $$ = (s, r) => [...(r || document).querySelectorAll(s)];
  const WD = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];

  // ===================== AUDIT TRAIL =====================
  const AU = { rows: null, loading: false, q: '', user: '', entity: '' };
  M.pages.audit = {
    title: 'Audit Trail', render(main) {
      if (!['admin', 'mis', 'mgmt'].includes(M.S.me.role)) { main.innerHTML = '<div class="banner Y">Your role does not include the audit trail.</div>'; return; }
      if (!AU.rows && !AU.loading) { load(); }
      const rows = (AU.rows || []).filter(r => (!AU.user || r.by === AU.user) && (!AU.entity || r.entity === AU.entity) && (!AU.q || JSON.stringify(r).toLowerCase().includes(AU.q.toLowerCase())));
      const users = [...new Set((AU.rows || []).map(r => r.by))], ents = [...new Set((AU.rows || []).map(r => r.entity))];
      main.innerHTML = '<div class="card"><div class="hd"><div><h2>Who entered and changed what</h2><p>Every create, change and delete with date, time, user and the previous and updated values. Showing the most recent 90 days of activity.</p></div><button class="btn sm" id="auR" type="button">Refresh</button>' + M.exportBtns('au') + '</div>' +
        '<div class="row" style="margin-bottom:10px"><label class="f">User<select id="auU"><option value="">All users</option>' + users.map(u => '<option value="' + E(u) + '"' + (AU.user === u ? ' selected' : '') + '>' + E(M.nameOf(u)) + '</option>').join('') + '</select></label><label class="f">Record type<select id="auE"><option value="">All</option>' + ents.map(u => '<option' + (AU.entity === u ? ' selected' : '') + '>' + E(u) + '</option>').join('') + '</select></label><label class="f">Search<input id="auQ" value="' + E(AU.q) + '" placeholder="WO no., field, value"></label></div>' +
        (AU.loading && !AU.rows ? '<div class="empty">Loading audit trail…</div>' : rows.length ? '<div class="tw"><table><thead><tr><th>Date & time</th><th>User</th><th>Action</th><th>Record type</th><th>Record</th><th>Field</th><th>Previous value</th><th>Updated value</th></tr></thead><tbody>' +
          rows.slice(0, 800).map(r => { const ch = r.ch && r.ch.length ? r.ch : [{ f: '', b: '', a: '' }]; return ch.map((c, i) => '<tr>' + (i ? '<td colspan="5"></td>' : '<td class="nw" rowspan="1">' + M.fdt(r.at) + '</td><td>' + E(M.nameOf(r.by)) + '</td><td>' + M.chip(r.action === 'Deleted' ? 'R' : r.action === 'Created' ? 'G' : 'B', r.action) + '</td><td>' + E(r.entity) + '</td><td>' + E(r.key) + '</td>') + '<td>' + E(c.f) + '</td><td style="max-width:280px;word-break:break-word;font-size:12.5px">' + E(c.b) + '</td><td style="max-width:280px;word-break:break-word;font-size:12.5px">' + E(c.a) + '</td></tr>').join(''); }).join('') + '</tbody></table></div>' : '<div class="empty"><b>No audit entries</b>Changes will appear here as people use the system.</div>') + '</div>';
      $('#auR', main).onclick = () => { AU.rows = null; load(); };
      $('#auU', main).onchange = e => { AU.user = e.target.value; M.render(); };
      $('#auE', main).onchange = e => { AU.entity = e.target.value; M.render(); };
      let t; $('#auQ', main).oninput = e => { clearTimeout(t); t = setTimeout(() => { AU.q = e.target.value; M.render(); const q = $('#auQ'); if (q) { q.focus(); q.setSelectionRange(99, 99); } }, 300); };
      M.bindExport(main, { au: () => ({ title: 'Audit Trail', sheet: 'Audit Trail', period: 'Last 90 days', rows: rows.flatMap(r => (r.ch && r.ch.length ? r.ch : [{}]).map(c => ({ at: M.fdt(r.at), by: M.nameOf(r.by), action: r.action, entity: r.entity, key: r.key, f: c.f || '', b: c.b || '', a: c.a || '' }))), cols: [{ h: 'Date & time', k: 'at', t: 'text' }, { h: 'User', k: 'by', t: 'text' }, { h: 'Action', k: 'action', t: 'text' }, { h: 'Record type', k: 'entity', t: 'text' }, { h: 'Record', k: 'key', t: 'text' }, { h: 'Field', k: 'f', t: 'text' }, { h: 'Previous value', k: 'b', t: 'text' }, { h: 'Updated value', k: 'a', t: 'text' }] }) });
    }
  };
  async function load() {
    AU.loading = true;
    try {
      const docs = await M.DB.be.query('audit', { orderBy: 'date', dir: 'desc', limit: 400 });
      const since = M.addDays(M.today(), -90);
      AU.rows = docs.filter(d => !d.date || d.date >= since).flatMap(d => (d.entries || [])).sort((a, b) => b.at - a.at);
      await M.names(AU.rows.map(r => r.by));
    } catch (e) { AU.rows = []; M.toast('Could not load audit trail: ' + (e.message || e.code), 'bad'); }
    AU.loading = false;
    if (M.current === 'audit') M.render();
  }

  // ===================== USERS & SETTINGS =====================
  M.pages.setup = {
    title: 'Users, Settings & Backup', render(main) {
      if (M.S.me.role !== 'admin') { main.innerHTML = '<div class="banner Y">Only an Administrator can change user IDs and settings.</div>'; return; }
      const s = M.clone(M.S.settings), users = M.S.roles.users;
      main.innerHTML =
        '<div class="grid g2">' +
        '<div class="card"><h2>Company & reporting</h2><p class="muted">Shown on every report and export.</p><div class="form"><label class="fld full">Company name<input id="sCo" value="' + E(s.companyName) + '"></label><label class="fld">Financial year starts in<select id="sFy">' + MONTHS.map((m, i) => '<option value="' + (i + 1) + '"' + (s.fyStart === i + 1 ? ' selected' : '') + '>' + m + '</option>').join('') + '</select></label><div class="fld"><span>Weekly off days (no entry expected)</span><div class="row">' + WD.map((d, i) => '<label style="display:flex;gap:4px;align-items:center;font-weight:400"><input type="checkbox" data-wd="' + i + '"' + ((s.offDays || []).includes(i) ? ' checked' : '') + ' style="width:18px;height:18px">' + d + '</label>').join('') + '</div></div></div></div>' +
        '<div class="card"><h2>Alert thresholds</h2><p class="muted">Used by Alerts & Exceptions and the dashboard.</p><div class="form">' +
        [['normalOtHours', 'OT hours counted for “Normal OT”'], ['idlePct', 'Excessive idle: % of equipment idle above'], ['otHoursPerPerson', 'Excessive overtime: hours per person per day above'], ['dieselRisePct', 'Diesel increase: % rise vs previous 7 days above'], ['nearEndDays', 'Approaching completion: days before completion date'], ['missingDays', 'Daily entries missing: critical after (days)']].map(([k, l]) => '<label class="fld">' + E(l) + '<input type="number" min="0" step="any" data-th="' + k + '" value="' + E(k === 'normalOtHours' ? (s.normalOtHours || 0) : s.thresholds[k]) + '"></label>').join('') + '</div></div>' +
        '</div>' +
        '<div class="card" style="margin-top:14px"><div class="hd"><div><h2>Custom fields</h2><p>Extra columns for daily entry. They appear on the Daily Entry form (section C) and in the production / resource registers, consolidated MIS and exports. Removing a field hides it but keeps the data already entered.</p></div></div><div id="cfList"></div><button class="btn sm" id="cfAdd" type="button" style="margin-top:8px">+ Add custom field</button></div>' +
        '<div class="row" style="margin-top:12px"><span class="sp"></span><button class="btn pri" id="sSave" type="button">Save settings</button></div>' +
        '<div class="card" style="margin-top:14px"><div class="hd"><div><h2>User IDs & passwords</h2><p>Everyone signs in with a User ID and password created here. Give each person their User ID and temporary password; they are asked to set their own password at first sign-in. People also need access to the app link (Share on claude.ai: Contributor to enter data, Viewer to only view).</p></div>' + (M.S.me.isSuper ? '<button class="btn pri" id="uNew" type="button">+ Create user ID</button>' : '') + '</div>' +
        '<div class="tw"><table><thead><tr><th>User ID</th><th>Name</th><th>Role</th><th>Status</th><th>Work order & screen access</th><th>Created</th><th></th></tr></thead><tbody>' +
        Object.values(M.S.logins || {}).sort((a, b) => (b.super ? 1 : 0) - (a.super ? 1 : 0) || String(a.userId).localeCompare(String(b.userId))).map(a => '<tr><td><b>' + E(a.userId) + '</b>' + (a.super ? ' ' + M.chip('B', 'Super Admin') : '') + '</td><td>' + E(a.name || '') + '</td><td>' + E(M.ROLES[a.role] || a.role) + '</td><td>' + (a.active === false ? M.chip('R', 'Deactivated') : a.mustChange ? M.chip('Y', 'Temporary password') : M.chip('G', 'Active')) + '</td><td style="font-size:12.5px;max-width:260px">' + E(accessText(a)) + '<span class="sub">' + E(a.super ? 'All screens' : Array.isArray(a.pages) ? a.pages.length + ' screen' + (a.pages.length === 1 ? '' : 's') + ' selected' : 'Role default screens') + (a.canExport === false ? ' · no downloads' : '') + '</span></td><td class="nw" style="font-size:12.5px">' + M.fdt(a.createdAt) + '</td><td class="nw">' + (M.S.me.isSuper && !a.super ? '<button class="btn sm" data-uedit="' + E(a.key) + '" type="button">Edit</button> <button class="btn sm" data-ureset="' + E(a.key) + '" type="button">Reset password</button>' : '') + (M.S.me.isSuper && a.super && 'login:' + a.key === M.S.me.id ? '<button class="btn sm" data-uself type="button">Change my password</button> ' : '') + (M.S.me.isSuper && (!a.super || 'login:' + a.key === M.S.me.id) ? ' <button class="btn sm" data-uren="' + E(a.key) + '" type="button">' + ('login:' + a.key === M.S.me.id ? 'Rename my User ID' : 'Rename User ID') + '</button>' : '') + '</td></tr>').join('') +
        '</tbody></table></div>' + (M.S.me.isSuper ? '' : '<p class="muted" style="font-size:13px">Only the Super Admin can create or change User IDs.</p>') + '</div>' +
        '<div class="card" style="margin-top:14px"><div class="hd"><div><h2>Backup & data recovery</h2><p>The database is hosted with the app and kept between visits and versions. Download a full backup regularly (for example weekly) and keep it safe; restore brings back work orders, daily data, monthly overrides and settings.</p></div></div><div class="row"><button class="btn pri" id="bJson" type="button">Download full backup (.json)</button><button class="btn" id="bX" type="button">Download all data as Excel</button><label class="btn" style="cursor:pointer">Restore from backup…<input type="file" id="bFile" accept=".json,application/json" hidden></label></div><p class="muted" style="font-size:12.5px;margin-bottom:0">' + storageInfo() + '</p></div>';
      drawCF(s);
      $('#cfAdd', main).onclick = () => { s.customFields.push({ key: 'f' + M.uid().slice(-6), label: '', type: 'text', area: 'site' }); drawCF(s); };
      $('#sSave', main).onclick = async () => {
        s.companyName = $('#sCo').value.trim() || 'Your Company Name'; s.fyStart = +$('#sFy').value;
        s.offDays = $$('[data-wd]:checked').map(c => +c.dataset.wd);
        $$('[data-th]').forEach(i => { if (i.dataset.th === 'normalOtHours') s.normalOtHours = M.num(i.value); else s.thresholds[i.dataset.th] = M.num(i.value); });
        s.customFields = s.customFields.filter(f => f.label.trim());
        try { await M.DB.saveSettings(s); M.toast('Settings saved', 'ok'); } catch (e) { M.toast('Could not save: ' + (e.message || e.code), 'bad'); }
      };
      // user IDs (Super Admin only)
      const A = M.auth;
      const accessBlock = acc => {
        const sel = acc ? Array.isArray(acc.woAccess) : true;
        const picked = acc && Array.isArray(acc.woAccess) ? acc.woAccess : [];
        const wos = Object.values(M.S.woRaw).sort((a, b) => String(a.woNo).localeCompare(String(b.woNo), undefined, { numeric: true }));
        return '<div class="fld full" style="margin-top:14px"><span>Work order access</span><select id="uAcc" style="height:40px;border:1px solid var(--line);border-radius:8px;padding:0 10px;font-size:16px;max-width:360px"><option value="all"' + (sel ? '' : ' selected') + '>All work orders</option><option value="sel"' + (sel ? ' selected' : '') + '>Selected work orders only</option></select><small>Restricted users see and work on only the work orders ticked here — dashboard, entry, registers and reports included.</small></div>' +
          '<div id="uWoList" style="margin-top:8px"><div class="row" style="margin-bottom:6px"><button class="btn sm" type="button" id="uWoAll">Select all</button><button class="btn sm" type="button" id="uWoNone">Clear</button></div><div style="max-height:220px;overflow:auto;border:1px solid var(--line);border-radius:8px;padding:6px 10px">' +
          (wos.length ? wos.map(w => '<label style="display:flex;gap:8px;align-items:center;min-height:34px;font-size:14px"><input type="checkbox" value="' + E(w.id) + '"' + (picked.includes(w.id) ? ' checked' : '') + ' style="width:18px;height:18px"><b>' + E(w.woNo) + '</b> ' + E(w.name || '') + (w.items && w.items.length ? ' <span class="muted">(' + (w.items.length + 1) + ' Sl. No.)</span>' : '') + ' <span class="muted">· ' + E(w.status || '') + '</span></label>').join('') : '<p class="muted">No work orders yet.</p>') + '</div></div>';
      };
      const screenBlock = acc => {
        const custom = acc && Array.isArray(acc.pages), picked = custom ? acc.pages : [];
        const items = M.NAV.flatMap(g => g[1]).filter(([k]) => k !== 'help' && k !== 'setup');
        return '<div class="fld full" style="margin-top:14px"><span>Screen access</span><select id="uScr" style="height:40px;border:1px solid var(--line);border-radius:8px;padding:0 10px;font-size:16px;max-width:360px"><option value="role"' + (custom ? '' : ' selected') + '>Role default</option><option value="custom"' + (custom ? ' selected' : '') + '>Selected screens only</option></select><small>Role default gives the normal screens of the role. Choose “Selected screens only” to switch screens on or off for this person (a role can never get more than its own rights).</small></div>' +
          '<div id="uScrList" style="margin-top:8px;border:1px solid var(--line);border-radius:8px;padding:6px 10px;display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:0 12px">' + items.map(([k, l]) => '<label style="display:flex;gap:8px;align-items:center;min-height:34px;font-size:14px" data-scr-row="' + k + '"><input type="checkbox" value="' + k + '"' + (!custom || picked.includes(k) ? ' checked' : '') + ' style="width:18px;height:18px">' + E(l) + '</label>').join('') + '</div>' +
          '<label style="display:flex;gap:8px;align-items:center;margin-top:10px;font-size:14px"><input type="checkbox" id="uExp"' + (acc && acc.canExport === false ? '' : ' checked') + ' style="width:18px;height:18px"> Allow downloading reports (Excel / PDF / CSV)</label>';
      };
      const userForm = acc => {
        const isNew = !acc;
        const d = M.modal('<header><h3>' + (isNew ? 'Create user ID' : 'Edit ' + E(acc.userId)) + '</h3></header><form class="body" id="uF" novalidate><div class="form" style="grid-template-columns:1fr 1fr"><label class="fld">User ID<input name="uid" value="' + E(acc ? acc.userId : '') + '"' + (isNew ? '' : ' readonly') + ' autocapitalize="none" spellcheck="false"><small>3–40 letters, numbers or . _ - @ +</small></label><label class="fld">Full name<input name="name" value="' + E(acc ? acc.name : '') + '"></label><label class="fld">Role<select name="role">' + ['admin', 'mgmt', 'pm', 'site', 'mis'].map(k => '<option value="' + k + '"' + (acc && acc.role === k ? ' selected' : !acc && k === 'site' ? ' selected' : '') + '>' + M.ROLES[k] + '</option>').join('') + '</select></label>' + (isNew ? '<label class="fld">Temporary password<input name="pw" type="text" autocomplete="off"><small>At least 8 characters with letters and numbers. The user sets their own at first sign-in.</small></label>' : '<label class="fld">Status<select name="active"><option value="1"' + (acc.active !== false ? ' selected' : '') + '>Active</option><option value="0"' + (acc.active === false ? ' selected' : '') + '>Deactivated (cannot sign in)</option></select></label>') + '</div>' + accessBlock(acc) + screenBlock(acc) + '<div id="uErr" class="note R" style="margin-top:10px" hidden></div></form><footer>' + (isNew ? '' : '<button class="btn dan" id="uDel" type="button" style="margin-right:auto">Delete user ID</button>') + '<button class="btn" id="uX" type="button">Cancel</button><button class="btn pri" id="uS" type="button">Save</button></footer>', 'sm');
        $('#modal').dataset.lock = '1';
        $('#uX', d).onclick = M.closeModal;
        const syncAcc = () => { const sel = $('#uAcc', d).value === 'sel'; $('#uWoList', d).hidden = !sel; };
        $('#uAcc', d).onchange = syncAcc; syncAcc();
        $('#uWoAll', d).onclick = () => $$('#uWoList input[type=checkbox]', d).forEach(c => c.checked = true);
        $('#uWoNone', d).onclick = () => $$('#uWoList input[type=checkbox]', d).forEach(c => c.checked = false);
        const syncScr = () => { $('#uScrList', d).hidden = $('#uScr', d).value !== 'custom'; const role = $('#uF [name=role]', d).value; $$('[data-scr-row]', d).forEach(r => { const okk = M.roleAllows(role, r.dataset.scrRow); r.style.opacity = okk ? '' : '.45'; r.querySelector('input').disabled = !okk; r.title = okk ? '' : 'Not available for this role'; }); };
        $('#uScr', d).onchange = syncScr; $('#uF [name=role]', d).addEventListener('change', syncScr); syncScr();
        const roleSel = $('#uF [name=role]', d); roleSel.addEventListener('change', () => { if (['pm', 'site'].includes(roleSel.value)) { $('#uAcc', d).value = 'sel'; syncAcc(); } });
        $('#uS', d).onclick = async () => {
          const f = $('#uF', d), err = $('#uErr', d), v = k => f[k] ? f[k].value : '';
          let msg = isNew ? (A.validateId(v('uid')) || (A.find(v('uid')) ? 'User ID ' + v('uid').trim() + ' already exists.' : '') || A.validatePw(v('pw'))) : '';
          if (!msg && !v('name').trim()) msg = 'Enter the full name.';
          if (msg) { err.hidden = false; err.textContent = msg; return; }
          try {
            const woAccess = $('#uAcc', d).value === 'all' ? 'all' : $$('#uWoList input[type=checkbox]:checked', d).map(c => c.value);
            const pages = $('#uScr', d).value === 'custom' ? $$('#uScrList input[type=checkbox]:checked:not(:disabled)', d).map(c => c.value) : 'role';
            const canExport = $('#uExp', d).checked;
            if (isNew) { const n = await A.makeAccount(v('uid'), v('name'), v('role'), v('pw'), { mustChange: true, woAccess, pages, canExport }); await A.save(n, 'Created'); M.closeModal(); M.toast('User ID ' + n.userId + ' created — give them the User ID and temporary password', 'ok'); }
            else { await A.save(Object.assign({}, acc, { name: v('name').trim(), role: v('role'), active: v('active') === '1', woAccess, pages, canExport, updatedAt: Date.now() }), 'Modified'); M.closeModal(); M.toast('User ID updated', 'ok'); }
          } catch (x) { err.hidden = false; err.textContent = 'Could not save: ' + (x.message || x.code); }
        };
        const del = $('#uDel', d); if (del) del.onclick = async () => { M.closeModal(); if (await M.confirmBox('Delete user ID?', 'Delete <b>' + E(acc.userId) + '</b>? They will no longer be able to sign in. Their past entries stay in the records and audit trail.', 'Delete', true)) { await A.remove(acc); M.toast('User ID deleted', 'ok'); } };
      };
      const nu = $('#uNew', main); if (nu) nu.onclick = () => userForm(null);
      $$('[data-uedit]', main).forEach(b => b.onclick = () => userForm(M.S.logins[b.dataset.uedit]));
      $$('[data-uself]', main).forEach(b => b.onclick = () => M.changePassword(false));
      $$('[data-uren]', main).forEach(b => b.onclick = () => {
        const acc = M.S.logins[b.dataset.uren], self = 'login:' + acc.key === M.S.me.id;
        const d = M.modal('<header><h3>Rename User ID · ' + E(acc.userId) + '</h3></header><div class="body"><label class="fld">New User ID<input id="rnU" value="' + E(acc.userId) + '" autocapitalize="none" spellcheck="false"><small>3–40 letters, numbers or . _ - @ + (no spaces). The password stays the same.' + (self ? ' Use the new User ID the next time you sign in.' : ' Tell the user their new User ID.') + '</small></label><div id="rnErr" class="note R" style="margin-top:10px" hidden></div></div><footer><button class="btn" id="rnX" type="button">Cancel</button><button class="btn pri" id="rnS" type="button">Rename</button></footer>', 'sm');
        $('#modal').dataset.lock = '1';
        $('#rnX', d).onclick = M.closeModal;
        $('#rnS', d).onclick = async () => { const btn = $('#rnS', d); btn.disabled = true; try { const n = await M.auth.rename(acc, $('#rnU', d).value); M.closeModal(); M.toast('User ID renamed to ' + n.userId, 'ok'); M.render(); } catch (x) { btn.disabled = false; const e = $('#rnErr', d); e.hidden = false; e.textContent = x.message || x.code; } };
      });
      $$('[data-ureset]', main).forEach(b => b.onclick = () => {
        const acc = M.S.logins[b.dataset.ureset];
        const d = M.modal('<header><h3>Reset password · ' + E(acc.userId) + '</h3></header><div class="body"><label class="fld">New temporary password<input id="rp" type="text" autocomplete="off"><small>Give this to the user; they must set their own at next sign-in.</small></label><div id="rpErr" class="note R" style="margin-top:10px" hidden></div></div><footer><button class="btn" id="rX" type="button">Cancel</button><button class="btn pri" id="rS" type="button">Reset password</button></footer>', 'sm');
        $('#rX', d).onclick = M.closeModal;
        $('#rS', d).onclick = async () => { const pw = $('#rp', d).value, msg = A.validatePw(pw); if (msg) { const e = $('#rpErr', d); e.hidden = false; e.textContent = msg; return; } try { await A.setPassword(acc, pw, true); M.closeModal(); M.toast('Password reset for ' + acc.userId, 'ok'); } catch (x) { M.toast('Could not reset: ' + (x.message || x.code), 'bad'); } };
      });
      // backup
      $('#bJson', main).onclick = () => { const b = backup(); M.xport.save('WO_MIS_Backup_' + M.today() + '.json', new Blob([JSON.stringify(b, null, 1)], { type: 'application/json' })); };
      $('#bX', main).onclick = () => { const f = M.S.filter, keep = M.clone(f); Object.assign(f, { mode: 'all', wo: '', loc: '', inch: '', status: '', q: '' }); try { const reps = M.R.CATALOG.map(([k]) => k === 'consolidated' ? M.R.consolidated('month') : M.R.build(k)); M.xport.save('WO_MIS_All_Data_' + M.today() + '.xlsx', M.xport.xlsx(reps)); } finally { Object.assign(f, keep); } };
      $('#bFile', main).onchange = e => { const file = e.target.files[0]; if (file) restore(file); e.target.value = ''; };
    }
  };
  // which work orders a user ID can open: everything, or only the work orders selected for that user
  function accessText(a) {
    if (a.super) return 'All (Super Admin)';
    const viaWo = Object.values(M.S.woRaw).filter(w => (w.pmIds || []).concat(w.siteIds || []).includes('login:' + a.key)).map(w => w.woNo);
    if (Array.isArray(a.woAccess)) { const L = a.woAccess.map(id => M.S.woRaw[id] && M.S.woRaw[id].woNo).filter(Boolean); const all = [...new Set(L.concat(viaWo))]; return all.length ? 'Only: ' + all.join(', ') : 'None selected — no work orders'; }
    if (a.role === 'pm' || a.role === 'site') return viaWo.length ? 'Only: ' + viaWo.join(', ') : 'None — select work orders for this user';
    return 'All work orders';
  }
  M.accessText = accessText;
  function drawCF(s) {
    const box = $('#cfList');
    box.innerHTML = s.customFields.length ? '<div class="tw lines" style="max-height:none"><table><thead><tr><th>Field label</th><th>Type</th><th>Appears in</th><th></th></tr></thead><tbody>' + s.customFields.map((f, i) => '<tr><td><input class="cell w" data-cl="' + i + '" value="' + E(f.label) + '" placeholder="e.g. Rainfall (mm)"></td><td><select class="cell" data-ct="' + i + '">' + [['text', 'Text'], ['number', 'Number'], ['date', 'Date']].map(([k, l]) => '<option value="' + k + '"' + (f.type === k ? ' selected' : '') + '>' + l + '</option>').join('') + '</select></td><td><select class="cell" data-ca="' + i + '">' + [['site', 'Site operational register'], ['production', 'Daily production register']].map(([k, l]) => '<option value="' + k + '"' + (f.area === k ? ' selected' : '') + '>' + l + '</option>').join('') + '</select></td><td><button class="xbtn" data-cx="' + i + '" type="button" aria-label="Remove field">×</button></td></tr>').join('') + '</tbody></table></div>' : '<p class="muted">No custom fields yet.</p>';
    $$('[data-cl]', box).forEach(i => i.oninput = () => s.customFields[+i.dataset.cl].label = i.value);
    $$('[data-ct]', box).forEach(i => i.onchange = () => s.customFields[+i.dataset.ct].type = i.value);
    $$('[data-ca]', box).forEach(i => i.onchange = () => s.customFields[+i.dataset.ca].area = i.value);
    $$('[data-cx]', box).forEach(b => b.onclick = () => { s.customFields.splice(+b.dataset.cx, 1); drawCF(s); });
  }
  function storageInfo() {
    const sheets = Object.keys(M.S.sheets).length, days = Object.values(M.S.sheets).reduce((n, s) => n + Object.values(s.days || {}).filter(Boolean).length, 0);
    const big = Object.entries(M.S.sheets).map(([k, v]) => [k, JSON.stringify(v).length]).sort((a, b) => b[1] - a[1])[0];
    return 'Stored: ' + Object.keys(M.S.woRaw).length + ' work orders (' + Object.keys(M.S.wo).length + ' items), ' + sheets + ' monthly sheets, ' + days + ' daily entries.' + (big ? ' Largest monthly sheet ' + Math.round(big[1] / 1024) + ' KB of the 256 KB limit.' : '') + ' Storage mode: ' + (M.S.mode === 'db' ? 'shared database' : 'this browser only') + '.';
  }
  function backup() { return { app: 'wo-mis', version: 1, exportedAt: new Date().toISOString(), exportedBy: M.S.me.id, settings: M.S.settings, roles: M.S.roles, wo: M.S.woRaw, sheets: M.S.sheets }; }
  M.backup = backup;
  async function restore(file) {
    let data;
    try { data = JSON.parse(await file.text()); } catch (e) { M.toast('That file is not a valid backup', 'bad'); return; }
    if (!data || data.app !== 'wo-mis' || typeof data.wo !== 'object' || typeof data.sheets !== 'object') { M.toast('That file is not a WO MIS backup', 'bad'); return; }
    const nW = Object.keys(data.wo).length, nS = Object.keys(data.sheets).length;
    const d = M.modal('<header><h3>Restore backup</h3></header><div class="body"><dl class="kv"><dt>Backup taken</dt><dd>' + E(M.fdt(Date.parse(data.exportedAt))) + '</dd><dt>Work orders</dt><dd>' + nW + '</dd><dt>Monthly sheets</dt><dd>' + nS + '</dd></dl><p>Restoring overwrites work orders and monthly sheets with the same IDs and keeps anything newer that is not in the backup.</p><label style="display:flex;gap:8px;align-items:center"><input type="checkbox" id="rSet" checked style="width:18px;height:18px"> Restore settings</label><label style="display:flex;gap:8px;align-items:center;margin-top:6px"><input type="checkbox" id="rRol" style="width:18px;height:18px"> Restore users & roles</label><div id="rProg" class="note" style="margin-top:12px" hidden></div></div><footer><button class="btn" id="c" type="button">Cancel</button><button class="btn pri" id="go" type="button">Restore</button></footer>', 'sm');
    $('#modal').dataset.lock = '1';
    $('#c', d).onclick = M.closeModal;
    $('#go', d).onclick = async () => {
      const prog = $('#rProg', d); prog.hidden = false; $('#go', d).disabled = true;
      const ops = [];
      if ($('#rSet', d).checked && data.settings) ops.push(['config/settings', data.settings]);
      if ($('#rRol', d).checked && data.roles) ops.push(['config/roles', data.roles]);
      Object.entries(data.wo).forEach(([id, w]) => ops.push(['wo/' + id, w]));
      Object.entries(data.sheets).forEach(([id, s]) => ops.push(['sheet/' + id, s]));
      let done = 0, fail = 0;
      for (const [p, v] of ops) { try { await M.DB.be.set(p, v); } catch (e) { fail++; } done++; if (done % 5 === 0 || done === ops.length) prog.textContent = 'Restored ' + done + ' of ' + ops.length + (fail ? ' (' + fail + ' failed)' : '') + '…'; }
      await M.audit('Restored', 'Backup', file.name, [{ f: 'records', b: '', a: String(done - fail) }]);
      prog.className = fail ? 'note Y' : 'note G'; prog.textContent = 'Restore finished: ' + (done - fail) + ' records written' + (fail ? ', ' + fail + ' failed' : '') + '.';
      delete $('#modal').dataset.lock; $('#c', d).textContent = 'Close';
    };
  }

  // ===================== HELP & USER MANUAL =====================
  M.pages.help = {
    title: 'Help & User Manual', render(main) {
      main.innerHTML = '<div class="card help" style="max-width:980px">' +
        '<h2 style="font-size:20px">User manual</h2><p class="muted">Work Order / Service Order MIS — for management, project managers, site in-charges and MIS executives.</p>' +
        '<h3>1. Getting started (Administrator)</h3><ol><li>Open <b>Users & Settings</b>. Enter the company name (printed on every report), the financial-year start month and any weekly off days.</li><li>Sign-in: the first time, the owner creates the <b>Super Admin</b> User ID and password on the sign-in screen. Then, in <b>Users & Settings → User IDs & passwords</b>, select <b>+ Create user ID</b> for each person (User ID, name, role, temporary password) and give them their User ID and temporary password. They set their own password at first sign-in. Also share the app link with them on claude.ai (Contributor to enter data, Viewer to only view).</li><li>Open <b>Work Order Master</b> and add each work order with its dates, UOM, rate, quantity, management monthly target, monthly minimum production and penalty clause (Item 1). If the work order has more activities in other units, select <b>+ Add another UOM / item</b> and fill the same fields for each; they are listed under the same WO No. as Sl. No. 2, 3 … with their own daily entry, targets, penalty rule and reports. Tick the project managers and site users who work on it.</li><li>Configure each work order’s penalty rule on <b>Penalty & Contract</b> and approve it. Until approved, no penalty is estimated.</li></ol>' +
        '<h3>2. Daily routine (Site In-charge)</h3><ol><li>Open <b>Daily Entry</b>, choose the work order (number and name) and date (one entry per work order per day). In Production & certification, choose the work order Sl. No. & description on each line when the work order has several items. Select the shift — A Shift, B Shift, C Shift or General. After saving one shift you can reopen the same date and use <b>+ Add shift</b> for the next one; the day total of all shifts is shown under the lines and in the reports.</li><li>Enter daily production and certified quantity. Pending certification is calculated. Certified cannot exceed production unless a PM, MIS Executive or Administrator ticks <b>Authorised adjustment</b> and gives a reason.</li><li>Fill sections A–C: diesel issued (one line per equipment — name, number, status Running / Idle / Breakdown / Scrap, litres, remarks), manpower (one line per employee — name, safety pass number, category, designation, attendance Present / Absent / Half day, OT applicable and OT hours category, remarks) and any extra description. Equipment deployment figures come from the diesel lines. Equipment in Diesel issued (name, number, status, remarks) is also carried forward automatically — only the diesel litres must be entered every day (0 if none). The diesel equipment list (name, number, status, remarks) is carried forward from the last entry too — only the litres must be entered each day (0 if none). Manpower is carried forward automatically: a new day opens with the previous entry’s employees and every column as it was — change only what is different and save. <b>Copy resources from last entry</b> also brings back the previous equipment list (names, numbers, status).</li><li>Tick <b>No work on this date</b> for holidays or stoppages so the day is not reported as missing.</li><li>Select <b>Save entry</b>. Opening a date that already has an entry edits it — duplicates are not created.</li></ol>' +
        '<h3>3. Monitoring (Management, PM, MIS)</h3><ul><li><b>Dashboard</b>: 14 KPI cards, alerts and the single-screen work-order matrix for the selected period. Select a work order number to drill down.</li><li><b>Filters</b> at the top apply to every screen, chart and export: Month, Financial year, Calendar year, Date range or Cumulative, plus work order, site, in-charge, status and the search box.</li><li><b>Daily Production Register</b> lists every expected day. Red rows are missing entries. Statuses: Updated, Partially Updated (equipment or manpower missing), Awaiting Certification, Pending.</li><li><b>Pending Data Report</b> shows which work orders have not updated, with the in-charge’s phone.</li><li><b>Monthly Monitoring</b> compares management target and minimum production separately. A PM can override either target for one month.</li><li><b>Consolidated MIS</b> gives every master and operational field per work order — by selected period, day, month, quarter or cumulative.</li></ul>' +
        '<h3>4. Calculations</h3><ul><li>Total WO value = WO quantity × rate. Remaining quantity = WO quantity − cumulative actual production. Remaining duration = completion date − today.</li><li>Management target achievement % = actual ÷ management target × 100. Minimum production achievement % = actual ÷ minimum target × 100.</li><li>Uncertified = actual − certified. Production variance = actual − management target. Balance WO quantity = WO quantity − cumulative actual.</li><li>Total manpower = employees present for the day (Present 1, Half day 0.5, Absent 0). OT hours: P+1 = 1 hour … P+8 = 8 hours; Normal OT = the hours set in Users & Settings.</li><li>When work orders with different UOMs are combined, totals are shown in value (₹ = quantity × rate) so they can be added; select one work order (or switch to Quantity) to see quantities.</li><li>Potential penalty (approved rules only): rate × shortfall, or % × shortfall × WO rate, or a fixed amount per month below minimum, optionally capped. The running month uses projected month-end production.</li></ul>' +
        '<h3>5. Colours</h3><p>' + M.chip('G', 'Green') + ' target achieved or above · ' + M.chip('Y', 'Yellow') + ' needs attention (below target but above minimum, or running behind pro-rata) · ' + M.chip('R', 'Red') + ' below minimum, missing entries, pending certification or critical issue · ' + M.chip('B', 'Blue') + ' normal / on track / not yet due.</p>' +
        '<h3>6. Reports & export</h3><p><b>Reports & Export</b> produces 14 reports in Excel (.xlsx), PDF and CSV, plus a full MIS workbook. Files carry the company name, reporting period, generation date and page numbers. Most screens also have their own Excel / PDF / CSV buttons.</p>' +
        '<h3>7. Roles</h3><ul><li><b>Administrator</b> — everything: users, settings, penalty approval, backup and restore.</li><li><b>Management</b> — view all dashboards and reports, export.</li><li><b>Project Manager</b> — edit assigned work orders, their daily data, month targets and penalty rules.</li><li><b>Site In-charge</b> — daily production and site registers for assigned work orders.</li><li><b>MIS Executive</b> — verify and correct all daily entries, authorise certification adjustments, generate reports.</li></ul>' +
        '<h3>8. Audit trail, backup & recovery</h3><p>Every save records who, when, and the previous and updated values (<b>Audit Trail</b>). Corrections are made by editing the entry — history is kept. The Administrator should download a <b>full backup (.json)</b> regularly from Users & Settings; <b>Restore from backup</b> brings it back.</p>' +
        '<h3>9. Deployment, desktop app & mobile</h3><ul><li><b>Desktop app (Windows / Mac):</b> open the app in the Claude desktop app and select <b>Install desktop app</b> at the top (or <b>Install as app</b> in the artifact’s menu). It gets its own window, icon and a badge showing the number of critical alerts. Sign in with your User ID and password as usual.</li><li>The app is a hosted page on claude.ai with its own database — nothing to install on a server. Share it from claude.ai to give people access.</li><li>It works in any modern browser on desktop, tablet and phone, including Android (Chrome) and the Claude mobile app. On a phone, use the ☰ menu for navigation; tables scroll sideways.</li><li>Data lives in the app’s database and survives new versions of the app. Historical months are never overwritten when a new month starts.</li><li>Capacity: about 25,000 stored records; one record holds a whole month of one work order, so 50 work orders for 10 years use about 6,000.</li></ul>' +
        '<h3>Your access</h3><dl class="kv"><dt>Name</dt><dd>' + E(M.nameOf(M.S.me.id)) + '</dd><dt>Role</dt><dd>' + E(M.ROLES[M.S.me.role]) + '</dd><dt>User ID</dt><dd>' + E(M.S.me.login ? M.S.me.login.userId : '—') + '</dd><dt>Storage</dt><dd>' + (M.S.mode === 'db' ? 'Shared database' : 'This browser only') + '</dd></dl></div>';
    }
  };
})(window.M);
