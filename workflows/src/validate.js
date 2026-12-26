// n8n Code node "Validate" (mode: run once for each item).
// Parses the model's classification, enforces the schema, decides whether a
// human must review, and builds the draft-reply request grounded in the
// knowledge base.

const CATEGORIES = [
  'billing', 'refund_return', 'delivery', 'technical_issue', 'warranty_repair',
  'account', 'product_question', 'complaint', 'other',
];
const PRIORITIES = ['low', 'normal', 'high', 'urgent'];
const MIN_CONFIDENCE = 0.6;
const ALWAYS_HUMAN = new Set(['complaint', 'other']);
// Safety and legal terms escalate whatever the model says. Added after the eval
// showed a 3B model marking smoke, a swollen battery and an electric shock as
// "high" instead of "urgent". English plus common Hinglish words.
const SAFETY_OR_LEGAL = /\b(?:smoke|smoking|fire|burn(?:ing|t)?|spark(?:s|ing)?|shock|swell(?:ing)?|swollen|explod(?:e|ed|ing)|overheat(?:ing|s)?|melt(?:ed|ing)?|consumer court|consumer forum|lawyer|legal (?:notice|action)|aag|dhuan|dhuaan|current laga)\b/i;

// Policy snippets the draft may rely on. Fictional store, illustrative policy.
const KNOWLEDGE_BASE = {
  billing: 'Duplicate or wrong charges are refunded to the original payment method within 5-7 working days after verification. Invoices can be downloaded from Orders > Invoice.',
  refund_return: 'Unused items can be returned within 10 days of delivery. Refunds go to the original payment method within 5-7 working days after the item passes inspection.',
  delivery: 'Orders ship within 2 working days. Tracking is under Orders > Track. If tracking has not moved for 5 days, we open a courier investigation.',
  technical_issue: 'Basic steps: restart the device, update to the latest software, and reset network settings. If the issue persists, share the model number and a photo or video of the problem.',
  warranty_repair: 'Products carry a 1-year manufacturer warranty from the invoice date. Repairs are booked at the nearest service centre; physical or liquid damage is not covered.',
  account: 'Password resets are done from the login page via "Forgot password". For a changed phone number or email, we verify identity before updating the account.',
  product_question: 'Specifications, compatibility and in-box contents are listed on each product page. We can confirm details if the customer shares the model number.',
  complaint: 'Acknowledge the problem, apologise, and confirm that a team lead will review the case.',
  other: 'Acknowledge the message and confirm that the team will review it.',
};

function parseClassification(response) {
  if (!response || response.error) {
    return { ok: false, reason: 'model call failed' };
  }
  const content = response.message && response.message.content;
  if (typeof content !== 'string' || !content.trim()) {
    return { ok: false, reason: 'empty model output' };
  }
  let data;
  try {
    data = JSON.parse(content);
  } catch (e) {
    return { ok: false, reason: 'model output was not valid JSON' };
  }
  const problems = [];
  if (!CATEGORIES.includes(data.category)) problems.push('unknown category');
  if (!PRIORITIES.includes(data.priority)) problems.push('unknown priority');
  const confidence = Number(data.confidence);
  if (!Number.isFinite(confidence)) problems.push('confidence missing');
  if (problems.length) return { ok: false, reason: problems.join(', ') };
  return {
    ok: true,
    category: data.category,
    priority: data.priority,
    summary: String(data.summary || '').slice(0, 300),
    confidence: Math.max(0, Math.min(1, confidence)),
  };
}

function validate(response, prepared) {
  const parsed = parseClassification(response);
  const reasons = [];
  let category = 'other';
  let priority = 'normal';
  let summary = '';
  let confidence = 0;

  if (prepared.input_errors && prepared.input_errors.length) {
    reasons.push(...prepared.input_errors);
  }
  const text = `${prepared.ticket.subject} ${prepared.ticket.body}`;
  if (SAFETY_OR_LEGAL.test(text)) reasons.push('safety or legal terms in the ticket');
  if (parsed.ok) {
    ({ category, priority, summary, confidence } = parsed);
    if (confidence < MIN_CONFIDENCE) reasons.push(`low confidence (${confidence.toFixed(2)})`);
    if (priority === 'urgent') reasons.push('urgent priority');
    if (ALWAYS_HUMAN.has(category)) reasons.push(`category "${category}" always goes to a person`);
  } else {
    reasons.push(`classification fallback: ${parsed.reason}`);
  }

  const policy = KNOWLEDGE_BASE[category];
  const draftRequest = {
    model: prepared.model,
    stream: false,
    options: { temperature: 0.2 },
    messages: [
      {
        role: 'system',
        content: [
          'You draft a reply for a human support agent to review and send.',
          'Use only the policy below. Do not promise refunds, replacements, dates or amounts the policy does not state.',
          'If information is missing, ask for it. Keep it under 120 words, polite and plain. Reply in English.',
          `Policy: ${policy}`,
        ].join('\n'),
      },
      {
        role: 'user',
        content: `Subject: ${prepared.ticket.subject || '(none)'}\n\n${prepared.ticket.body}`,
      },
    ],
  };

  return {
    ticket: prepared.ticket,
    model: prepared.model,
    ollama_url: prepared.ollama_url,
    started_at: prepared.started_at,
    category,
    priority,
    summary,
    confidence,
    classification_ok: parsed.ok,
    reasons,
    policy_used: category,
    draft_request: draftRequest,
  };
}

if (typeof module !== 'undefined') {
  module.exports = { validate, parseClassification, KNOWLEDGE_BASE, MIN_CONFIDENCE, SAFETY_OR_LEGAL };
}

// --- n8n entry point ---
if (typeof $json !== 'undefined') {
  return { json: validate($json, $('Prepare').item.json) };
}
