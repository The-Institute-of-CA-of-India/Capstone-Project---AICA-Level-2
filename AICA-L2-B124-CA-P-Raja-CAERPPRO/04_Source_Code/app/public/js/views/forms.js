// Create/edit dialog generated from the server's record definition.
import { api } from '../api.js';
import { h, field, dialog, toast } from '../ui.js';
import { session, render, refreshLookups } from '../app.js';

export const refOptions = (ref) => session.lookups[ref] ?? [];

export function recordDialog(key, def, record) {
  const body = [];
  for (const f of def.fields) {
    if (f.section) body.push(h('h3', null, f.section));
    const opts = f.t === 'ref' || f.t === 'multiref' ? refOptions(f.ref) : f.opts;
    body.push(field({ ...f, opts }, record ? record[f.n] : f.def === 'today' ? session.lookups.today : f.def));
  }
  dialog(record ? `Edit ${def.singular.toLowerCase()}` : `New ${def.singular.toLowerCase()}`, h('div', { class: 'fields' }, body), async (data) => {
    const saved = record ? await api.put(`m/${key}/${record.id}`, data) : await api.post('m/' + key, data);
    toast(saved.mail ? `Saved. ${saved.mail}` : 'Saved.');
    await refreshLookups();
    render();
  });
}
