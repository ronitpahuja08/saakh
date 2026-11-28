import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';
import { parseStatement, summarise, categorise } from '../src/statement.js';
import { analyse, detectBusiness, emi } from '../src/checks.js';

const here = path.dirname(fileURLToPath(import.meta.url));
const csv = readFileSync(path.join(here, '..', 'data', 'sample-statement.csv'), 'utf8');
const summary = summarise(parseStatement(csv));

const sunita = {
  name: 'सुनीता देवी', business_type: 'किराना की दुकान', years: 6, rent: 3500, daily_sales: 3000,
  cash_share: 50, monthly_stock: 72000, household_expense: 9000, existing_emi: 1500, loan_amount: 50000,
};
const byId = (r, id) => r.checks.find((c) => c.id === id);

test('sample statement looks like the demo story', () => {
  assert.equal(summary.period.days, 92);
  assert.ok(summary.upiDailyAvg > 800 && summary.upiDailyAvg < 1000, `UPI/day ${summary.upiDailyAvg}`);
  assert.ok(summary.supplierMonthly > 65000 && summary.supplierMonthly < 75000, `suppliers ${summary.supplierMonthly}`);
  assert.ok(summary.cashDepositsMonthly > 45000, `cash deposits ${summary.cashDepositsMonthly}`);
  assert.equal(summary.rentMonthly > 3000, true);
  assert.equal(summary.emiMonthly > 1000, true);
  assert.equal(summary.topSuppliers[0].name, 'Gupta Traders');
});

test('categorise', () => {
  assert.equal(categorise('CR', 'CASH DEPOSIT - BRANCH'), 'cash_deposit');
  assert.equal(categorise('CR', 'UPI/CR/1/Rahul S'), 'customer_upi');
  assert.equal(categorise('DR', 'NACH/EMI/SOME FINANCE'), 'emi');
  assert.equal(categorise('DR', 'UPI/DR/2/GUPTA TRADERS'), 'supplier');
  assert.equal(categorise('DR', 'UPI/DR/3/RENT - RAJESH'), 'rent');
  assert.equal(categorise('DR', 'BILLPAY/DR/4/ELECTRICITY'), 'other_debit');
});

test('half cash: UPI check flags, supplier and story checks pass', () => {
  const r = analyse(sunita, summary);
  assert.equal(r.business.key, 'kirana');
  assert.equal(byId(r, 'upi_sales').status, 'mismatch');
  assert.match(byId(r, 'upi_sales').question.hi, /₹1,500/);
  assert.equal(byId(r, 'supplier').status, 'match');
  assert.equal(byId(r, 'margin').status, 'match');
  assert.equal(byId(r, 'adds_up').status, 'match');
  assert.equal(byId(r, 'cash_deposits').status, 'info');
});

test('after she explains 70% cash, the UPI check lines up', () => {
  const r = analyse({ ...sunita, cash_share: 70 }, summary);
  assert.equal(byId(r, 'upi_sales').status, 'match');
});

test('supplier gap and story gap are caught', () => {
  const r = analyse({ ...sunita, cash_share: 70, monthly_stock: 120000, household_expense: 60000 }, summary);
  assert.equal(byId(r, 'supplier').status, 'mismatch');
  assert.match(byId(r, 'supplier').question.hi, /नकद/); // stated more than paid: "rest in cash?"
  const r2 = analyse({ ...sunita, monthly_stock: 30000 }, summary);
  assert.match(byId(r2, 'supplier').question.hi, /और भी शामिल/); // paid more than stated
  assert.equal(byId(r, 'margin').status, 'mismatch');
  assert.equal(byId(r, 'adds_up').status, 'mismatch');
});

test('cash flow and RBI indicators', () => {
  const r = analyse({ ...sunita, cash_share: 70 }, summary);
  assert.equal(r.cashflow.businessSurplus, 90000 - 72000 - 3500);
  assert.equal(r.rbi.repaymentCap, 7250);
  assert.equal(r.rbi.proposedEmi, emi(50000, 24, 24));
  assert.equal(r.rbi.withinRepaymentCap, true);
  assert.equal(r.rbi.withinMicrofinanceIncomeLimit, true);
});

test('business detection', () => {
  assert.equal(detectBusiness('किराना की दुकान'), 'kirana');
  assert.equal(detectBusiness('chai ki tapri'), 'tea_stall');
  assert.equal(detectBusiness('सिलाई का काम'), 'tailor');
  assert.equal(detectBusiness('फल की ठेली'), 'general');
});
