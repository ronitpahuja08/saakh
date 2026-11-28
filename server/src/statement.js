// Parses a bank / UPI statement CSV and summarises what the money shows.
// Accepts the sample format (date,description,counterparty,type,amount) and
// the common bank export shape (date, narration, debit, credit).

export function parseCSV(text) {
  const rows = [];
  let row = [];
  let cell = '';
  let quoted = false;
  const s = String(text || '').replace(/^﻿/, '');
  for (let i = 0; i < s.length; i++) {
    const c = s[i];
    if (quoted) {
      if (c === '"' && s[i + 1] === '"') { cell += '"'; i++; }
      else if (c === '"') quoted = false;
      else cell += c;
    } else if (c === '"') quoted = true;
    else if (c === ',') { row.push(cell); cell = ''; }
    else if (c === '\n' || c === '\r') {
      if (c === '\r' && s[i + 1] === '\n') i++;
      row.push(cell); cell = '';
      if (row.some((x) => x.trim() !== '')) rows.push(row);
      row = [];
    } else cell += c;
  }
  row.push(cell);
  if (row.some((x) => x.trim() !== '')) rows.push(row);
  return rows;
}

function parseDate(v) {
  const t = String(v || '').trim();
  let m = t.match(/^(\d{4})-(\d{1,2})-(\d{1,2})/);
  if (m) return new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  m = t.match(/^(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})/);
  if (m) {
    const y = m[3].length === 2 ? 2000 + +m[3] : +m[3];
    return new Date(Date.UTC(y, +m[2] - 1, +m[1]));
  }
  return null;
}

const num = (v) => {
  const n = parseFloat(String(v || '').replace(/[₹,\s]/g, ''));
  return Number.isFinite(n) ? n : 0;
};

export function parseStatement(csvText) {
  const rows = parseCSV(csvText);
  if (rows.length < 2) throw new Error('The statement file has no transactions.');
  const header = rows[0].map((h) => h.trim().toLowerCase());
  const col = (...names) => header.findIndex((h) => names.some((n) => h.includes(n)));
  const iDate = col('date');
  const iDesc = col('description', 'narration', 'particulars', 'remarks', 'details');
  const iParty = col('counterparty', 'payee', 'name');
  const iType = col('type', 'dr/cr', 'cr/dr');
  const iAmt = header.findIndex((h) => h === 'amount' || h.startsWith('amount'));
  const iDebit = col('debit', 'withdrawal');
  const iCredit = col('credit', 'deposit');
  if (iDate < 0 || iDesc < 0 || (iAmt < 0 && iDebit < 0 && iCredit < 0)) {
    throw new Error('Could not find date, description and amount columns in the statement.');
  }

  const txns = [];
  for (const r of rows.slice(1)) {
    const date = parseDate(r[iDate]);
    if (!date) continue;
    let type; let amount;
    if (iAmt >= 0 && iType >= 0) {
      amount = Math.abs(num(r[iAmt]));
      type = /^c/i.test(String(r[iType]).trim()) ? 'CR' : 'DR';
    } else if (iAmt >= 0) {
      const a = num(r[iAmt]);
      amount = Math.abs(a); type = a >= 0 ? 'CR' : 'DR';
    } else {
      const d = num(r[iDebit]); const c = num(r[iCredit]);
      amount = c || d; type = c ? 'CR' : 'DR';
    }
    if (!amount) continue;
    const description = String(r[iDesc] || '').trim();
    const counterparty = iParty >= 0 ? String(r[iParty] || '').trim() : '';
    txns.push({ date, description, counterparty, type, amount, category: categorise(type, description, counterparty) });
  }
  if (!txns.length) throw new Error('No readable transactions in the statement.');
  return txns;
}

export function categorise(type, description, counterparty = '') {
  const s = `${description} ${counterparty}`;
  if (type === 'CR') {
    if (/cash\s*dep|cash\s*deposit|by\s*cash/i.test(s)) return 'cash_deposit';
    if (/upi|imps|p2m|qr/i.test(s)) return 'customer_upi';
    return 'other_credit';
  }
  if (/\bemi\b|nach|\becs\b|loan|microfin|finance/i.test(s)) return 'emi';
  if (/rent|kiraya/i.test(s)) return 'rent';
  if (/atm|cash\s*withdrawal|self\s*withdrawal/i.test(s)) return 'cash_withdrawal';
  if (/traders|wholesale|distributor|agenc|enterprise|supplier|suppl|dairy|foods|brothers|bros\b|mart|depot|stores?\b/i.test(s)) return 'supplier';
  return 'other_debit';
}

const DAY = 86400000;

export function summarise(txns) {
  const sorted = [...txns].sort((a, b) => a.date - b.date);
  const from = sorted[0].date;
  const to = sorted[sorted.length - 1].date;
  const days = Math.round((to - from) / DAY) + 1;
  const months = days / 30;
  const sum = (cat) => sorted.filter((t) => t.category === cat).reduce((s, t) => s + t.amount, 0);

  const suppliers = {};
  for (const t of sorted.filter((x) => x.category === 'supplier')) {
    const name = t.counterparty || t.description.split('/').pop();
    suppliers[name] = suppliers[name] || { name, total: 0, count: 0 };
    suppliers[name].total += t.amount;
    suppliers[name].count += 1;
  }
  const weekday = Array(7).fill(0);
  for (const t of sorted.filter((x) => x.category === 'customer_upi')) weekday[t.date.getUTCDay()] += t.amount;
  const dayNames = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];

  const r = (n) => Math.round(n);
  return {
    period: { from: from.toISOString().slice(0, 10), to: to.toISOString().slice(0, 10), days },
    shortHistory: days < 30,
    transactionCount: sorted.length,
    customerUpiCount: sorted.filter((t) => t.category === 'customer_upi').length,
    upiDailyAvg: r(sum('customer_upi') / days),
    upiMonthly: r(sum('customer_upi') / months),
    cashDepositsMonthly: r(sum('cash_deposit') / months),
    supplierMonthly: r(sum('supplier') / months),
    rentMonthly: r(sum('rent') / months),
    emiMonthly: r(sum('emi') / months),
    cashWithdrawalMonthly: r(sum('cash_withdrawal') / months),
    otherDebitMonthly: r(sum('other_debit') / months),
    totalCreditsMonthly: r(sorted.filter((t) => t.type === 'CR').reduce((s, t) => s + t.amount, 0) / months),
    totalDebitsMonthly: r(sorted.filter((t) => t.type === 'DR').reduce((s, t) => s + t.amount, 0) / months),
    topSuppliers: Object.values(suppliers).sort((a, b) => b.total - a.total).slice(0, 5)
      .map((s) => ({ ...s, monthly: r(s.total / months) })),
    busiestDay: dayNames[weekday.indexOf(Math.max(...weekday))],
  };
}
