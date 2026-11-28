// The loan officer's own decision on an application. Saakh only assists:
// this is the one place a decision is recorded, and only a person makes it.

export const DECISIONS = {
  approve: 'Approved by officer',
  approve_lower: 'Approved for a lower amount',
  visit: 'Field visit needed',
  more_info: 'More information needed',
  decline: 'Declined by officer',
};

export function applyReview(app, input) {
  const officer = String(input.officer || '').trim().slice(0, 80);
  const decision = String(input.decision || '');
  const notes = String(input.notes || '').trim().slice(0, 2000);
  if (!officer) throw new Error("Enter the loan officer's name.");
  if (!DECISIONS[decision]) throw new Error('Choose a decision.');
  let amount = null;
  if (decision === 'approve' || decision === 'approve_lower') {
    amount = Number(input.amount);
    if (!Number.isFinite(amount) || amount <= 0) throw new Error('Enter the approved amount.');
    if (decision === 'approve_lower' && amount >= Number(app.answers?.loan_amount || 0)) {
      throw new Error('A lower amount must be less than the amount requested.');
    }
    amount = Math.round(amount);
  }
  const review = { officer, decision, label: DECISIONS[decision], amount, notes, at: new Date().toISOString() };
  const history = app.review ? [...(app.reviewHistory || []), app.review] : app.reviewHistory || [];
  return { ...app, review, reviewHistory: history };
}
