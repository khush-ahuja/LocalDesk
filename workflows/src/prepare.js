// n8n Code node "Prepare" (mode: run once for each item).
// Validates the incoming ticket and builds the classification request for Ollama.

const CATEGORIES = [
  'billing',
  'refund_return',
  'delivery',
  'technical_issue',
  'warranty_repair',
  'account',
  'product_question',
  'complaint',
  'other',
];
const PRIORITIES = ['low', 'normal', 'high', 'urgent'];
const MAX_CHARS = 4000;

function prepare(raw, env) {
  const body = raw && typeof raw === 'object' ? raw : {};
  const subject = String(body.subject || '').trim().slice(0, 200);
  const text = String(body.body || body.text || '').trim().slice(0, MAX_CHARS);
  const errors = [];
  if (!text && !subject) errors.push('ticket needs a subject or body');

  // a request may name the model (used by the eval to compare models); otherwise env, then default
  const requested = typeof body.model === 'string' && /^[\w.:/-]{1,80}$/.test(body.model) ? body.model : '';
  const model = requested || (env && env.OLLAMA_MODEL) || 'qwen2.5:3b';
  const ollamaUrl = ((env && env.OLLAMA_URL) || 'http://ollama:11434').replace(/\/+$/, '');

  const system = [
    'You triage customer support tickets for an electronics store.',
    'Return JSON only, matching the schema.',
    `category: one of ${CATEGORIES.join(', ')}.`,
    `priority: one of ${PRIORITIES.join(', ')}. Use urgent for safety risks (smoke, fire, swelling battery, electric shock) or legal threats; high for a customer blocked from using a paid product or charged twice.`,
    'summary: one sentence, under 25 words, in English.',
    'confidence: a number from 0 to 1 for how sure you are of the category.',
    'Tickets may be in English or Hinglish. Classify by the main request.',
  ].join('\n');

  const classifyRequest = {
    model,
    stream: false,
    options: { temperature: 0 },
    format: {
      type: 'object',
      properties: {
        category: { type: 'string', enum: CATEGORIES },
        priority: { type: 'string', enum: PRIORITIES },
        summary: { type: 'string' },
        confidence: { type: 'number' },
      },
      required: ['category', 'priority', 'summary', 'confidence'],
    },
    messages: [
      { role: 'system', content: system },
      { role: 'user', content: `Subject: ${subject || '(none)'}\n\n${text}` },
    ],
  };

  return {
    ticket: { id: body.id || null, subject, body: text },
    input_errors: errors,
    model,
    ollama_url: ollamaUrl,
    classify_request: classifyRequest,
    started_at: Date.now(),
  };
}

if (typeof module !== 'undefined') {
  module.exports = { prepare, CATEGORIES, PRIORITIES };
}

// --- n8n entry point ---
if (typeof $json !== 'undefined') {
  let env = {};
  try {
    env = { OLLAMA_MODEL: $env.OLLAMA_MODEL, OLLAMA_URL: $env.OLLAMA_URL };
  } catch (e) {
    // env access blocked: fall back to defaults (http://ollama:11434, qwen2.5:3b)
  }
  return { json: prepare($json.body, env) };
}
