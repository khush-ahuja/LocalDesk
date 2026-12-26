// n8n Code node "Assemble" (mode: run once for each item).
// Checks the draft and returns the final triage result to the caller.

const MONEY = /(?:₹|rs\.?|inr|\$|usd)\s?\d|\d+\s?(?:rupees|dollars)/i;
const PROMISE = /\b(?:we will|we'll|i will|i'll)\s+(?:refund|replace|send you a new)\b/i;

function checkDraft(draft) {
  const problems = [];
  const text = String(draft || '').trim();
  if (!text) problems.push('empty draft');
  if (MONEY.test(text)) problems.push('draft mentions an amount of money');
  if (PROMISE.test(text)) problems.push('draft promises a refund or replacement');
  return { text, problems };
}

function assemble(response, validated, now) {
  const reasons = [...validated.reasons];
  let draft = '';
  if (!response || response.error) {
    reasons.push('draft generation failed');
  } else {
    const checked = checkDraft(response.message && response.message.content);
    draft = checked.text;
    reasons.push(...checked.problems);
  }
  return {
    ticket_id: validated.ticket.id,
    category: validated.category,
    priority: validated.priority,
    summary: validated.summary,
    confidence: validated.confidence,
    classification_ok: validated.classification_ok,
    needs_human: reasons.length > 0,
    reasons,
    draft_reply: draft,
    policy_used: validated.policy_used,
    model: validated.model,
    latency_ms: (now || Date.now()) - validated.started_at,
  };
}

if (typeof module !== 'undefined') {
  module.exports = { assemble, checkDraft };
}

// --- n8n entry point ---
if (typeof $json !== 'undefined') {
  return { json: assemble($json, $('Validate').item.json) };
}
