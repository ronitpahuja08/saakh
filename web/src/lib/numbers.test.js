// Run with: node --test web/src/lib
// Strings are written the way Chrome's hi-IN recognition returns them.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { parseAmount, parsePercent, parseYesNo, parseYears, saysOwned, saysNone } from './numbers.js';

const amt = (s) => parseAmount(s)?.value ?? null;

test('Devanagari number words', () => {
  assert.equal(amt('ढाई हजार'), 2500);
  assert.equal(amt('ढाई हज़ार'), 2500); // with nukta
  assert.equal(amt('डेढ़ हजार'), 1500);
  assert.equal(amt('साढ़े तीन हजार'), 3500);
  assert.equal(amt('साढ़े सात सौ'), 750);
  assert.equal(amt('सवा लाख'), 125000);
  assert.equal(amt('सवा दो हजार'), 2250);
  assert.equal(amt('पौने दो हजार'), 1750);
  assert.equal(amt('पच्चीस सौ'), 2500);
  assert.equal(amt('दो हजार पांच सौ'), 2500);
  assert.equal(amt('दो हजार पाँच सौ'), 2500); // chandrabindu
  assert.equal(amt('पचास हजार'), 50000);
  assert.equal(amt('एक लाख पचास हजार'), 150000);
  assert.equal(amt('हजार'), 1000);
  assert.equal(amt('छह साल'), 6);
});

test('digits and mixed forms', () => {
  assert.equal(amt('2500'), 2500);
  assert.equal(amt('₹2,500'), 2500);
  assert.equal(amt('3000 रुपये रोज'), 3000);
  assert.equal(amt('2 हजार 500'), 2500);
  assert.equal(amt('2हजार'), 2000);
  assert.equal(amt('2.5 हजार'), 2500);
  assert.equal(amt('2.5k'), 2500);
  assert.equal(amt('1.5 लाख'), 150000);
  assert.equal(amt('२५००'), 2500); // Devanagari digits
  assert.equal(amt('करीब तीन हजार रुपये, आधा नकद'), 3000);
  assert.equal(amt('एक दिन में तीन हजार'), 3000);
  assert.equal(amt('2500/-'), 2500);
});

test('romanised and English', () => {
  assert.equal(amt('dhai hazaar'), 2500);
  assert.equal(amt('dedh lakh'), 150000);
  assert.equal(amt('saade teen hazaar'), 3500);
  assert.equal(amt('pachees sau'), 2500);
  assert.equal(amt('two thousand five hundred'), 2500);
  assert.equal(amt('twenty five thousand'), 25000);
  assert.equal(amt('about 4000 a month'), 4000);
});

test('ranges give the midpoint and are marked approximate', () => {
  assert.deepEqual(parseAmount('1000 से 1500'), { value: 1250, approx: true, range: [1000, 1500] });
  assert.equal(amt('दो से तीन हजार'), 2500);
  assert.equal(amt('2000-3000'), 2500);
  assert.equal(parseAmount('दो से तीन हजार').approx, true);
});

test('no number', () => {
  assert.equal(parseAmount('मेरा नाम सुनीता है'), null);
  assert.equal(parseAmount(''), null);
});

test('percent of sales in cash', () => {
  const pct = (s) => parsePercent(s)?.value ?? null;
  assert.equal(pct('आधा'), 50);
  assert.equal(pct('आधा आधा'), 50);
  assert.equal(pct('70 परसेंट'), 70);
  assert.equal(pct('70%'), 70);
  assert.equal(pct('सत्तर प्रतिशत नकद'), 70);
  assert.equal(pct('सौ में से साठ'), 60);
  assert.equal(pct('ज्यादातर नकद, करीब 70 परसेंट'), 70);
  assert.equal(pct('ज़्यादातर कैश'), 70);
  assert.equal(pct('पूरा नकद'), 100);
  assert.equal(pct('सब UPI से'), 0);
  assert.equal(pct('60 परसेंट UPI'), 40);
  assert.equal(pct('एक चौथाई'), 25);
  assert.equal(pct('half cash'), 50);
  assert.equal(pct('60'), 60);
});

test('yes / no', () => {
  assert.equal(parseYesNo('हाँ'), 'yes');
  assert.equal(parseYesNo('हां जी बिल्कुल'), 'yes');
  assert.equal(parseYesNo('जी'), 'yes');
  assert.equal(parseYesNo('ठीक है'), 'yes');
  assert.equal(parseYesNo('हाँ भेज दो'), 'yes');
  assert.equal(parseYesNo('नहीं'), 'no');
  assert.equal(parseYesNo('सही नहीं है'), 'no');
  assert.equal(parseYesNo('गलत है'), 'no');
  assert.equal(parseYesNo('yes'), 'yes');
  assert.equal(parseYesNo('nahi'), 'no');
  assert.equal(parseYesNo('मौसम अच्छा है'), null);
});

test('years, owned shop, none', () => {
  assert.equal(parseYears('2018 से', new Date('2026-11-29')).value, 8);
  assert.equal(parseYears('छह साल से', new Date('2026-11-29')).value, 6);
  assert.equal(saysOwned('अपनी दुकान है'), true);
  assert.equal(saysOwned('चार हजार'), false);
  assert.equal(saysNone('कोई लोन नहीं है'), true);
  assert.equal(saysNone('नहीं'), true);
  assert.equal(saysNone('1500 की किस्त'), false);
});
