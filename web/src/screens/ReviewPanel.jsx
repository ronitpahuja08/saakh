import { useState } from 'react';
import { api } from '../lib/api.js';
import { formatINR } from '../lib/numbers.js';

// The loan officer records their own decision here. Saakh never decides.
const DECISIONS = [
  { id: 'approve', label: 'Approve' },
  { id: 'approve_lower', label: 'Approve a lower amount' },
  { id: 'visit', label: 'Field visit needed' },
  { id: 'more_info', label: 'Need more information' },
  { id: 'decline', label: 'Decline' },
];

export default function ReviewPanel({ app, onSaved }) {
  const r = app.review;
  const [editing, setEditing] = useState(!r);
  const [form, setForm] = useState({
    officer: r?.officer || '',
    decision: r?.decision || '',
    amount: r?.amount || app.answers?.loan_amount || '',
    notes: r?.notes || '',
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });
  const needsAmount = form.decision === 'approve' || form.decision === 'approve_lower';

  async function save(e) {
    e.preventDefault();
    setSaving(true); setError('');
    try {
      const out = await api.review(app.id, { ...form, amount: needsAmount ? Number(form.amount) : null });
      onSaved(out.review);
      setEditing(false);
    } catch (err) {
      setError(err.message);
    } finally {
      setSaving(false);
    }
  }

  if (!editing && r) {
    return (
      <section className={`r-card review done d-${r.decision}`}>
        <div className="row">
          <h2>Loan officer's decision</h2>
          <button className="ghost-btn no-print" onClick={() => setEditing(true)}>Change</button>
        </div>
        <p className="decision">{r.label}{r.amount ? ` · ${formatINR(r.amount)}` : ''}</p>
        {r.notes && <p className="notes">“{r.notes}”</p>}
        <p className="fine">Recorded by {r.officer} on {new Date(r.at).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })}. This decision was made by the officer, not by Saakh.</p>
      </section>
    );
  }

  return (
    <section className="r-card review no-print">
      <h2>Loan officer's decision</h2>
      <p className="fine">Only the officer decides. Saakh's figures above are there to help.</p>
      <form onSubmit={save} className="review-form">
        <label>Officer name<input value={form.officer} onChange={set('officer')} placeholder="e.g. R. Verma" /></label>
        <fieldset>
          <legend>Decision</legend>
          {DECISIONS.map((d) => (
            <label key={d.id} className={`opt ${form.decision === d.id ? 'on' : ''}`}>
              <input type="radio" name="decision" value={d.id} checked={form.decision === d.id} onChange={set('decision')} />
              {d.label}
            </label>
          ))}
        </fieldset>
        {needsAmount && (
          <label>Amount approved (₹)<input type="number" min="1" value={form.amount} onChange={set('amount')} /></label>
        )}
        <label>Notes<textarea rows="3" value={form.notes} onChange={set('notes')} placeholder="What you checked, conditions, follow-ups…" /></label>
        {error && <p className="notice">{error}</p>}
        <div className="row">
          <button type="submit" className="btn" disabled={saving}>{saving ? 'Saving…' : 'Record decision'}</button>
          {r && <button type="button" className="ghost-btn" onClick={() => setEditing(false)}>Cancel</button>}
        </div>
      </form>
    </section>
  );
}
