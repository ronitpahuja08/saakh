import { useEffect, useState } from 'react';
import { api } from '../lib/api.js';
import { byId, QUESTIONS } from '../lib/questions.js';
import { formatINR } from '../lib/numbers.js';
import ReviewPanel from './ReviewPanel.jsx';

const Clip = ({ id }) => (id ? <audio className="clip no-print" controls preload="none" src={`/api/audio/${id}`} /> : null);

const STATUS = {
  match: { label: 'Matches', cls: 'ok' },
  info: { label: 'Supporting evidence', cls: 'info' },
  explained_consistent: { label: 'Gap explained · now consistent', cls: 'ok' },
  explained: { label: 'Gap explained · officer to review', cls: 'warn' },
  unexplained: { label: 'Gap not explained', cls: 'flag' },
  mismatch: { label: 'Gap found', cls: 'flag' },
};

const fmtTime = (iso) => new Date(iso).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });

export default function Report({ id }) {
  const [app, setApp] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api.get(id).then(setApp).catch((e) => setError(e.message));
  }, [id]);

  if (error) return <div className="report"><p className="notice">{error}</p><a href="#/lender">← All applications</a></div>;
  if (!app) return <div className="report"><p className="muted">Loading…</p></div>;

  const a = app.answers;
  const st = app.statement?.summary;
  const flags = app.checks.filter((c) => !['match', 'info'].includes(c.displayStatus));
  const fTrans = app.translations?.followups || [];
  const tTrans = app.translations?.transcript || [];
  let bIdx = -1;

  return (
    <div className="report">
      <div className="report-actions no-print">
        <a href="#/lender">← All applications</a>
        <button onClick={() => window.print()}>Print / save as PDF</button>
      </div>

      <header className="r-head">
        <div>
          <p className="eyebrow">Saakh · Assessment aid {app.demo && <span className="chip info">Demo application</span>}</p>
          <h1>{a.name}</h1>
          <p className="sub">{app.business?.label} · {a.business_type} · {a.years} years · Application {app.id}</p>
        </div>
        <div className="r-ask">
          <small>Loan requested</small>
          <strong>{formatINR(a.loan_amount)}</strong>
          <span>{a.loan_purpose}</span>
        </div>
      </header>

      <p className="disclaimer">Assessment aid. <strong>The decision is the loan officer's.</strong> Saakh does not approve or reject loans. Figures are estimates from the borrower's own words and their statement.</p>

      <section className="r-grid">
        <div className="r-card">
          <h2>At a glance</h2>
          <ul className="glance">
            <li><span>Checks raised</span><strong>{flags.length}</strong></li>
            <li><span>Unexplained</span><strong className={app.checks.some((c) => c.displayStatus === 'unexplained') ? 'flag' : ''}>{app.checks.filter((c) => c.displayStatus === 'unexplained').length}</strong></li>
            <li><span>Business earnings / month</span><strong>{formatINR(app.cashflow.businessSurplus)}</strong></li>
            <li><span>Left after household & EMIs</span><strong className={app.cashflow.netAfterHousehold < 0 ? 'flag' : ''}>{formatINR(app.cashflow.netAfterHousehold)}</strong></li>
          </ul>
        </div>
        <div className="r-card">
          <h2>RBI microfinance indicators</h2>
          <ul className="glance">
            <li><span>Household income (est.)</span><strong>{formatINR(app.rbi.householdIncomeMonthly)} / mo · {formatINR(app.rbi.householdIncomeAnnual)} / yr</strong></li>
            <li><span>Within ₹3 lakh annual income limit</span><strong className={app.rbi.withinMicrofinanceIncomeLimit ? 'okc' : 'flag'}>{app.rbi.withinMicrofinanceIncomeLimit ? 'Yes' : 'No'}</strong></li>
            <li><span>Repayment limit (50% of income)</span><strong>{formatINR(app.rbi.repaymentCap)} / mo</strong></li>
            <li><span>Existing + proposed EMI</span><strong className={app.rbi.withinRepaymentCap ? 'okc' : 'flag'}>{formatINR(app.rbi.existingEmi)} + {formatINR(app.rbi.proposedEmi)} = {formatINR(app.rbi.totalEmi)}</strong></li>
          </ul>
          <p className="fine">{app.rbi.note}</p>
        </div>
      </section>

      <ReviewPanel app={app} onSaved={(review) => setApp({ ...app, review })} />

      <section className="r-card">
        <h2>What was said vs what the money shows</h2>
        {app.checks.map((c) => {
          const s = STATUS[c.displayStatus] || STATUS[c.status];
          const fi = app.checks.filter((x) => x.followup).indexOf(c);
          return (
            <div key={c.id} className={`r-check ${s.cls}`}>
              <div className="row">
                <h3>{c.title}</h3>
                <span className={`chip ${s.cls}`}>{s.label}</span>
              </div>
              <p className="formula">{c.formula}</p>
              {c.followup && (
                <div className="quote">
                  <p className="q"><b>Saakh asked:</b> {c.followup.question}</p>
                  <blockquote>
                    “{c.followup.answer || '(no answer)'}”
                    <Clip id={c.followup.audioId} />
                    {fi >= 0 && fTrans[fi] && <span className="tr">English: {fTrans[fi]}</span>}
                  </blockquote>
                  {c.followup.update && (
                    <p className="upd">Based on this answer, cash share updated from {c.followup.update.from}% to {c.followup.update.to}%.</p>
                  )}
                </div>
              )}
            </div>
          );
        })}
        {!app.translations && <p className="fine">English translation of the borrower's words: {app.aiTranslation}.</p>}
      </section>

      <section className="r-grid">
        <div className="r-card">
          <h2>Estimated monthly cash flow</h2>
          <table className="cf">
            <tbody>
              {app.cashflow.lines.map((l) => (
                <tr key={l.label} className={l.total ? 'total' : ''}>
                  <td>{l.label}<small>{l.how}</small></td>
                  <td className={l.value < 0 ? 'neg' : ''}>{l.value < 0 ? '−' : ''}{formatINR(Math.abs(l.value))}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="r-card">
          <h2>Statement evidence</h2>
          {st ? (
            <>
              <p className="sub">{app.statement.source === 'sample' ? 'Sample statement' : 'Uploaded statement'} · {st.period.from} to {st.period.to} ({st.period.days} days, {st.transactionCount} transactions){st.shortHistory && <b className="flag"> · under 30 days</b>}</p>
              <ul className="glance">
                <li><span>Customer UPI payments</span><strong>{formatINR(st.upiDailyAvg)} / day</strong></li>
                <li><span>Cash deposited</span><strong>{formatINR(st.cashDepositsMonthly)} / mo</strong></li>
                <li><span>Paid to suppliers</span><strong>{formatINR(st.supplierMonthly)} / mo</strong></li>
                <li><span>Rent seen</span><strong>{formatINR(st.rentMonthly)} / mo</strong></li>
                <li><span>EMIs seen</span><strong>{formatINR(st.emiMonthly)} / mo</strong></li>
                <li><span>Busiest UPI day</span><strong>{st.busiestDay}</strong></li>
              </ul>
              {st.topSuppliers?.length > 0 && <p className="fine">Suppliers: {st.topSuppliers.map((s) => `${s.name} (${formatINR(s.monthly)}/mo)`).join(' · ')}</p>}
            </>
          ) : <p className="muted">No statement.</p>}
        </div>
      </section>

      <section className="r-card">
        <h2>Borrower's answers</h2>
        <div className="answers">
          {QUESTIONS.map((q) => (
            <div key={q.id}><span>{q.icon} {q.label.en}</span><strong>{q.show(a[q.id], 'en')}</strong></div>
          ))}
        </div>
        {app.corrections?.length > 0 && (
          <p className="fine">Corrected by the borrower during read-back: {app.corrections.map((c) => `${byId[c.field]?.label.en}: ${byId[c.field]?.show(c.from, 'en')} → ${byId[c.field]?.show(c.to, 'en')}`).join('; ')}</p>
        )}
      </section>

      <section className="r-card">
        <h2>Consent</h2>
        <ul className="glance">
          <li><span>Agreed to recording</span><strong>{app.consent?.recording ? `“${app.consent.recording.said}” · ${fmtTime(app.consent.recording.at)}` : '—'}</strong></li>
          <li><span>Agreed to send to lender</span><strong>{app.consent?.send ? `“${app.consent.send.said}” · ${fmtTime(app.consent.send.at)}` : '—'}</strong></li>
        </ul>
      </section>

      <section className="r-card">
        <h2>Full conversation</h2>
        <ol className="transcript">
          {app.transcript.map((t, i) => {
            if (t.role === 'borrower') bIdx++;
            return (
              <li key={i} className={t.role}>
                <span className="who">{t.role === 'saakh' ? 'Saakh' : a.name}</span>
                <span className="txt">{t.text}{t.role === 'borrower' && tTrans[bIdx] && <em> — {tTrans[bIdx]}</em>}<Clip id={t.audioId} /></span>
                <time>{new Date(t.at).toLocaleTimeString('en-IN', { timeStyle: 'short' })}</time>
              </li>
            );
          })}
        </ol>
        <p className="fine">{app.transcript.some((t) => t.audioId) ? "Press play to hear the borrower's own voice." : 'No recordings for this application (typed answers, or a browser without recording).'} Production stores audio in India.</p>
      </section>

      <p className="fine center">Benchmarks and loan terms are illustrative and set with the lender. Generated {fmtTime(app.createdAt)}.</p>
    </div>
  );
}
