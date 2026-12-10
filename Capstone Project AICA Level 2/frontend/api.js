/**
 * API Client for Bharat TaxPlanner Full-Stack Backend
 */
(function () {
  'use strict';

  async function request(path, options = {}) {
    const headers = { ...(options.headers || {}) };
    if (options.body && !(options.body instanceof FormData) && !headers['Content-Type']) {
      headers['Content-Type'] = 'application/json';
    }

    const res = await fetch(path, {
      credentials: 'same-origin',
      ...options,
      headers
    });

    const contentType = res.headers.get('content-type') || '';
    if (!res.ok) {
      let detail = `Request failed (${res.status})`;
      if (contentType.includes('application/json')) {
        const errBody = await res.json().catch(() => null);
        if (errBody && errBody.detail) {
          detail = typeof errBody.detail === 'string'
            ? errBody.detail
            : JSON.stringify(errBody.detail);
        }
      }
      const err = new Error(detail);
      err.status = res.status;
      throw err;
    }

    if (contentType.includes('application/json')) {
      return res.json();
    }
    return res;
  }

  window.TaxAPI = {
    getHealth: () => request('/api/health'),
    getYears: () => request('/api/tax/years'),
    calculateTax: (fy, assessees) =>
      request('/api/tax/calculate', {
        method: 'POST',
        body: JSON.stringify({ fy, assessees })
      }),
    exportStatelessCsv: (title, fy, assessees) =>
      request('/api/tax/export/csv', {
        method: 'POST',
        body: JSON.stringify({ title, fy, assessees })
      }),

    // Auth
    me: () => request('/api/auth/me'),
    login: (email, password) =>
      request('/api/auth/login', {
        method: 'POST',
        body: JSON.stringify({ email, password })
      }),
    register: (payload) =>
      request('/api/auth/register', {
        method: 'POST',
        body: JSON.stringify(payload)
      }),
    logout: () =>
      request('/api/auth/logout', { method: 'POST' }),

    // Plans
    listPlans: () => request('/api/plans'),
    getPlan: (planId) => request(`/api/plans/${encodeURIComponent(planId)}`),
    createPlan: (payload) =>
      request('/api/plans', {
        method: 'POST',
        body: JSON.stringify(payload)
      }),
    updatePlan: (planId, payload) =>
      request(`/api/plans/${encodeURIComponent(planId)}`, {
        method: 'PUT',
        body: JSON.stringify(payload)
      }),
    deletePlan: (planId) =>
      request(`/api/plans/${encodeURIComponent(planId)}`, {
        method: 'DELETE'
      }),
    optimizePlan: (planId) =>
      request(`/api/plans/${encodeURIComponent(planId)}/optimize`, {
        method: 'POST'
      }),
    importPlan: (payload) =>
      request('/api/plans/import', {
        method: 'POST',
        body: JSON.stringify(payload)
      }),

    // Snapshots
    listSnapshots: (planId) =>
      request(`/api/plans/${encodeURIComponent(planId)}/snapshots`),
    createSnapshot: (planId, label) =>
      request(`/api/plans/${encodeURIComponent(planId)}/snapshots`, {
        method: 'POST',
        body: JSON.stringify({ label })
      }),
    restoreSnapshot: (planId, snapshotId) =>
      request(`/api/plans/${encodeURIComponent(planId)}/snapshots/${encodeURIComponent(snapshotId)}/restore`, {
        method: 'POST'
      })
  };
})();
