import { useEffect, useState } from 'react';
import { api } from '../lib/api.js';
import { formatINR } from '../lib/numbers.js';

const DECISION_LABEL = { approve: 'Approved', approve_lower: 'Approved (lower)', visit: 'Visit needed', more_info: 'More info', decline: 'Declined' };
const DECISION_CLS = { approve: 'ok', approve_lower: 'ok', visit: 'warn', more_info: 'warn', decline: 'flag' };

export default function Lender() {
  const [apps, setApps] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => { api.list().then(setApps).catch((e) => setError(e.message)); }, []);

  return (
    <div className="report">
      <p className="eyebrow">Loan officer view</p>
      <h1>Applications</h1>
      <p className="sub">Each report is an assessment aid. The decision stays with the loan officer.</p>
      {error && <p className="notice">{error}</p>}
      {!apps && !error && <p className="muted">Loading…</p>}
      {apps && (
        <table className="apps">
          <thead><tr><th>Borrower</th><th>Business</th><th>Loan</th><th>Checks raised</th><th>Officer decision</th><th>Received</th><th /></tr></thead>
          <tbody>
            {apps.map((a) => (
              <tr key={a.id}>
                <td>{a.name}{a.demo && <span className="chip info">demo</span>}</td>
                <td>{a.business}</td>
                <td>{formatINR(a.loanAmount)}<small>{a.loanPurpose}</small></td>
                <td>{a.flags}{a.unexplained > 0 && <span className="chip flag">{a.unexplained} unexplained</span>}</td>
                <td>{a.review ? <span className={`chip ${DECISION_CLS[a.review.decision] || 'info'}`}>{DECISION_LABEL[a.review.decision]}</span> : <span className="chip warn">Awaiting review</span>}</td>
                <td>{new Date(a.createdAt).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' })}</td>
                <td><a href={`#/report/${a.id}`}>Open report →</a></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
