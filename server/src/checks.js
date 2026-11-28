// Compares what the borrower said with what the money shows, and checks the
// story against itself. Plain arithmetic: no AI model needed, and every figure
// in the report can be traced back to a formula.

// ILLUSTRATIVE ranges only. In a real deployment these are set with the lender.
export const BENCHMARKS = {
  kirana: { label: 'Kirana / general store', marginMin: 10, marginMax: 20 },
  tea_stall: { label: 'Tea stall', marginMin: 40, marginMax: 65 },
  tailor: { label: 'Tailoring', marginMin: 50, marginMax: 80 },
  mobile_repair: { label: 'Mobile repair', marginMin: 30, marginMax: 60 },
  general: { label: 'Small shop (general)', marginMin: 15, marginMax: 40 },
};

export const ASSUMPTIONS = {
  daysPerMonth: 30,
  mismatchThreshold: 0.3, // flag gaps above 30%
  marginTolerance: 5, // percentage points either side of the illustrative range
  loanRateAnnual: 24, // illustrative, for the repayment estimate only
  loanTenureMonths: 24,
  repaymentCapShare: 0.5, // RBI microfinance: repayments up to 50% of monthly household income
  microfinanceIncomeLimit: 300000, // RBI microfinance: annual household income up to ₹3 lakh
};

export function detectBusiness(text) {
  const s = String(text || '').toLowerCase();
  if (/किराना|kirana|grocery|ग्रोसरी|जनरल स्टोर|जनरल|general store|राशन|ration|परचून|parchun/.test(s)) return 'kirana';
  if (/चाय|tea|chai/.test(s)) return 'tea_stall';
  if (/दर्जी|टेलर|tailor|सिलाई|silai|boutique|बुटीक/.test(s)) return 'tailor';
  if (/मोबाइल|mobile|repair|रिपेयर/.test(s)) return 'mobile_repair';
  return 'general';
}

const inr = (n) => '₹' + Math.round(n).toLocaleString('en-IN');
const pct = (n) => Math.round(n) + '%';

export function emi(principal, annualRate, months) {
  if (!principal) return 0;
  const r = annualRate / 12 / 100;
  return Math.round((principal * r) / (1 - Math.pow(1 + r, -months)));
}

/**
 * answers: { name, business_type, years, rent, daily_sales, cash_share, monthly_stock,
 *            household_expense, existing_emi, loan_amount, loan_purpose }
 * summary: output of summarise()
 */
export function analyse(answers, summary) {
  const A = ASSUMPTIONS;
  const a = { ...answers };
  const num = (k) => (Number.isFinite(+a[k]) ? +a[k] : 0);
  const daily = num('daily_sales');
  const cash = Math.min(100, Math.max(0, num('cash_share')));
  const stock = num('monthly_stock');
  const rent = num('rent');
  const household = num('household_expense');
  const existingEmi = num('existing_emi');
  const loan = num('loan_amount');
  const businessKey = detectBusiness(a.business_type);
  const bench = BENCHMARKS[businessKey];
  const monthlySales = daily * A.daysPerMonth;
  const checks = [];

  // 1. Sales vs UPI money coming in
  if (summary) {
    const expected = daily * (1 - cash / 100);
    const actual = summary.upiDailyAvg;
    const gap = expected > 0 ? (expected - actual) / expected : actual > 300 ? -1 : 0;
    const mismatch = Math.abs(gap) > A.mismatchThreshold;
    checks.push({
      id: 'upi_sales',
      kind: 'statement',
      title: 'Stated sales vs UPI money coming in',
      status: mismatch ? 'mismatch' : 'match',
      numbers: { statedDaily: daily, cashShare: cash, expectedUpiDaily: Math.round(expected), statementUpiDaily: actual, gapPct: Math.round(gap * 100) },
      formula: `Expected UPI per day = stated daily sales ${inr(daily)} × (100% − ${pct(cash)} cash) = ${inr(expected)}. Statement shows ${inr(actual)} per day on average.`,
      question: mismatch ? {
        hi: `आपने बताया रोज़ लगभग ${inr(daily)} की बिक्री होती है, जिसमें ${pct(cash)} नकद। तो UPI में रोज़ लगभग ${inr(expected)} आना चाहिए, पर स्टेटमेंट में रोज़ लगभग ${inr(actual)} दिखता है। क्या आप बता सकते हैं ऐसा क्यों है?`,
        en: `You said about ${inr(daily)} of sales a day, ${pct(cash)} in cash. So about ${inr(expected)} a day should come in by UPI, but the statement shows about ${inr(actual)}. Can you help me understand the difference?`,
      } : null,
      updatesField: 'cash_share',
    });

    // 2. Stock purchases vs payments to suppliers
    const paid = summary.supplierMonthly;
    if (stock > 0 || paid > 0) {
      const g = stock > 0 ? (stock - paid) / stock : -1;
      const mm = Math.abs(g) > A.mismatchThreshold;
      const less = paid < stock;
      checks.push({
        id: 'supplier',
        kind: 'statement',
        title: 'Stated stock purchases vs payments to suppliers',
        status: mm ? 'mismatch' : 'match',
        numbers: { statedMonthlyStock: stock, statementSupplierMonthly: paid, gapPct: Math.round(g * 100), suppliers: summary.topSuppliers },
        formula: `Stated stock bought per month ${inr(stock)}. Payments to suppliers in the statement average ${inr(paid)} per month${summary.topSuppliers.length ? ' (' + summary.topSuppliers.map((s) => s.name).join(', ') + ')' : ''}.`,
        question: mm ? (less ? {
          hi: `आपने बताया हर महीने लगभग ${inr(stock)} का सामान खरीदते हैं, पर स्टेटमेंट में सप्लायर्स को लगभग ${inr(paid)} जाता दिखता है। क्या बाकी सामान नकद में खरीदते हैं?`,
          en: `You said you buy about ${inr(stock)} of stock a month, but the statement shows about ${inr(paid)} going to suppliers. Do you pay for the rest in cash?`,
        } : {
          hi: `स्टेटमेंट में सप्लायर्स को हर महीने लगभग ${inr(paid)} जाता है, जो आपके बताए ${inr(stock)} से ज़्यादा है। क्या इसमें कुछ और भी शामिल है?`,
          en: `The statement shows about ${inr(paid)} a month going to suppliers, more than the ${inr(stock)} you mentioned. Does that include anything else?`,
        }) : null,
      });
    }

    // Evidence only: cash deposits back up a cash-heavy story
    if (summary.cashDepositsMonthly > 0) {
      checks.push({
        id: 'cash_deposits',
        kind: 'evidence',
        title: 'Cash deposited into the bank',
        status: 'info',
        numbers: { cashDepositsMonthly: summary.cashDepositsMonthly, statedCashSalesMonthly: Math.round(monthlySales * cash / 100) },
        formula: `Cash deposits average ${inr(summary.cashDepositsMonthly)} per month. Stated cash sales are about ${inr(monthlySales * cash / 100)} per month (${pct(cash)} of ${inr(monthlySales)}).`,
        question: null,
      });
    }
  }

  // 3a. Does the margin look like this kind of business?
  if (monthlySales > 0 && stock > 0) {
    const margin = (1 - stock / monthlySales) * 100;
    const out = margin < bench.marginMin - A.marginTolerance || margin > bench.marginMax + A.marginTolerance;
    checks.push({
      id: 'margin',
      kind: 'story',
      title: `Sales vs stock: margin compared with typical ${bench.label.toLowerCase()} (illustrative)`,
      status: out ? 'mismatch' : 'match',
      numbers: { monthlySales, monthlyStock: stock, impliedMarginPct: Math.round(margin), rangeMin: bench.marginMin, rangeMax: bench.marginMax },
      formula: `Implied margin = 1 − stock ${inr(stock)} ÷ monthly sales ${inr(monthlySales)} = ${pct(margin)}. Illustrative range for ${bench.label.toLowerCase()}: ${bench.marginMin}–${bench.marginMax}% (to be set with the lender).`,
      question: out ? {
        hi: `आपकी बताई बिक्री और सामान की खरीद से मुनाफ़ा लगभग ${pct(margin)} बनता है। ऐसी दुकानों में आमतौर पर यह ${bench.marginMin} से ${bench.marginMax} प्रतिशत होता है। क्या आप इसके बारे में थोड़ा बताएंगे?`,
        en: `From your sales and stock figures, the margin comes to about ${pct(margin)}. Shops like yours usually make ${bench.marginMin}–${bench.marginMax}%. Could you tell me a bit more about that?`,
      } : null,
    });
  }

  // 3b. Do household costs fit inside what the business earns?
  const businessSurplus = monthlySales - stock - rent;
  const outgo = household + existingEmi;
  if (monthlySales > 0) {
    const short = outgo > businessSurplus;
    checks.push({
      id: 'adds_up',
      kind: 'story',
      title: 'Household expenses and loan repayments vs business earnings',
      status: short ? 'mismatch' : 'match',
      numbers: { businessSurplus, household, existingEmi, outgo },
      formula: `Business earnings = sales ${inr(monthlySales)} − stock ${inr(stock)} − rent ${inr(rent)} = ${inr(businessSurplus)} per month. Household expenses ${inr(household)} + existing EMIs ${inr(existingEmi)} = ${inr(outgo)}.`,
      question: short ? {
        hi: `आपकी बताई कमाई से लगभग ${inr(businessSurplus)} महीने बचते हैं, पर घर का खर्च और किस्तें मिलाकर ${inr(outgo)} होते हैं। क्या घर में कोई और भी कमाता है?`,
        en: `From what you told me, the business leaves about ${inr(businessSurplus)} a month, but household costs and EMIs come to ${inr(outgo)}. Does anyone else in the household earn?`,
      } : null,
    });
  }

  // Cash flow and RBI microfinance indicators (for the officer, not a decision)
  const householdIncomeMonthly = Math.max(0, businessSurplus);
  const proposedEmi = emi(loan, A.loanRateAnnual, A.loanTenureMonths);
  const cap = Math.round(householdIncomeMonthly * A.repaymentCapShare);
  const cashflow = {
    monthlySales,
    monthlyStock: stock,
    rent,
    businessSurplus,
    household,
    existingEmi,
    netAfterHousehold: businessSurplus - household - existingEmi,
    lines: [
      { label: 'Sales', value: monthlySales, how: `Stated ${inr(daily)} per day × ${A.daysPerMonth} days`, source: 'stated' },
      { label: 'Stock purchases', value: -stock, how: summary ? `Stated; statement shows ${inr(summary.supplierMonthly)} to suppliers` : 'Stated', source: summary ? 'stated + statement' : 'stated' },
      { label: 'Shop rent', value: -rent, how: summary && summary.rentMonthly ? `Stated; statement shows ${inr(summary.rentMonthly)}` : 'Stated', source: 'stated' },
      { label: 'Business earnings', value: businessSurplus, how: 'Sales − stock − rent', source: 'calculated', total: true },
      { label: 'Household expenses', value: -household, how: 'Stated', source: 'stated' },
      { label: 'Existing EMIs', value: -existingEmi, how: summary && summary.emiMonthly ? `Stated; statement shows ${inr(summary.emiMonthly)}` : 'Stated', source: 'stated' },
      { label: 'Left each month', value: businessSurplus - household - existingEmi, how: 'Business earnings − household − EMIs', source: 'calculated', total: true },
    ],
  };
  const rbi = {
    householdIncomeMonthly,
    householdIncomeAnnual: householdIncomeMonthly * 12,
    withinMicrofinanceIncomeLimit: householdIncomeMonthly * 12 <= A.microfinanceIncomeLimit,
    repaymentCap: cap,
    existingEmi,
    proposedEmi,
    totalEmi: existingEmi + proposedEmi,
    withinRepaymentCap: existingEmi + proposedEmi <= cap,
    note: `Household income taken as business earnings (no other income recorded). Proposed EMI is illustrative: ${inr(loan)} at ${A.loanRateAnnual}% a year over ${A.loanTenureMonths} months. Check against current RBI rules and the lender's policy.`,
  };

  return { business: { key: businessKey, label: bench.label }, checks, cashflow, rbi, assumptions: A };
}
