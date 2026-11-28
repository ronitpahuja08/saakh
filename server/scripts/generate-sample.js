// Generates data/sample-statement.csv: three months of bank + UPI activity for
// the demo borrower, Sunita (kirana shop, Lucknow). All names are fictional.
// Deterministic, so the numbers in the demo never change.
//   node scripts/generate-sample.js
import { writeFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

let seed = 20261129;
const rand = () => {
  seed |= 0; seed = (seed + 0x6d2b79f5) | 0;
  let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};
const between = (a, b) => a + rand() * (b - a);
const round10 = (n) => Math.round(n / 10) * 10;

const customers = ['Rahul S', 'Pooja V', 'Amit K', 'Neha G', 'Imran A', 'Kavita M', 'Sanjay T', 'Ritu P',
  'Deepak Y', 'Farah N', 'Manoj R', 'Anjali D', 'Vikas J', 'Sunil B', 'Meena L', 'Arif H'];

const rows = [];
const start = new Date('2026-08-01T00:00:00Z');
const end = new Date('2026-10-31T00:00:00Z');
let ref = 410000;

for (let d = new Date(start); d <= end; d.setUTCDate(d.getUTCDate() + 1)) {
  const date = d.toISOString().slice(0, 10);
  const dow = d.getUTCDay(); // 0 Sun
  const dom = d.getUTCDate();

  // Customer UPI payments: small, many, roughly ₹900 a day
  const count = 7 + Math.floor(rand() * 5);
  for (let i = 0; i < count; i++) {
    const name = customers[Math.floor(rand() * customers.length)];
    rows.push({ date, description: `UPI/CR/${ref++}/${name}`, counterparty: name, type: 'CR', amount: round10(between(30, 170)) });
  }
  // Weekly cash deposit (Monday): customers who paid cash
  if (dow === 1) rows.push({ date, description: 'CASH DEPOSIT - ALIGANJ BRANCH', counterparty: 'Self', type: 'CR', amount: round10(between(11500, 13500)) });
  // Suppliers
  if (dow === 2) rows.push({ date, description: `UPI/DR/${ref++}/GUPTA TRADERS`, counterparty: 'Gupta Traders', type: 'DR', amount: round10(between(9800, 11200)) });
  if (dow === 4 && Math.floor(dom / 7) % 2 === 0) rows.push({ date, description: `NEFT/DR/${ref++}/SHARMA WHOLESALE`, counterparty: 'Sharma Wholesale', type: 'DR', amount: round10(between(5600, 6400)) });
  if (dow === 6) rows.push({ date, description: `UPI/DR/${ref++}/ANNAPURNA DAIRY DISTRIBUTORS`, counterparty: 'Annapurna Dairy Distributors', type: 'DR', amount: round10(between(2500, 2900)) });
  // Monthly
  if (dom === 5) rows.push({ date, description: `UPI/DR/${ref++}/RENT - RAJESH KUMAR`, counterparty: 'Rajesh Kumar', type: 'DR', amount: 3500 });
  if (dom === 10) rows.push({ date, description: 'NACH/EMI/SHUBH MICROFINANCE (SAMPLE)', counterparty: 'Shubh Microfinance (sample)', type: 'DR', amount: 1500 });
  if (dom === 15) rows.push({ date, description: `BILLPAY/DR/${ref++}/ELECTRICITY`, counterparty: 'Electricity board', type: 'DR', amount: round10(between(800, 1000)) });
  if (dom === 20) rows.push({ date, description: 'ATM CASH WITHDRAWAL', counterparty: 'Self', type: 'DR', amount: 4000 });
}

let balance = 15000;
const lines = ['date,description,counterparty,type,amount,balance'];
for (const r of rows) {
  balance += r.type === 'CR' ? r.amount : -r.amount;
  lines.push([r.date, `"${r.description}"`, `"${r.counterparty}"`, r.type, r.amount, balance].join(','));
}

const here = path.dirname(fileURLToPath(import.meta.url));
const out = path.join(here, '..', 'data', 'sample-statement.csv');
writeFileSync(out, lines.join('\n') + '\n');
console.log(`Wrote ${rows.length} rows to ${out}. Closing balance ₹${balance}.`);
