// Unit tests for the n8n Code node logic. Run: node --test tests/
const test = require('node:test');
const assert = require('node:assert/strict');
const { prepare, CATEGORIES } = require('../workflows/src/prepare.js');
const { validate, parseClassification, SAFETY_OR_LEGAL } = require('../workflows/src/validate.js');
const { assemble, checkDraft } = require('../workflows/src/assemble.js');

const ok = (obj) => ({ message: { content: JSON.stringify(obj) } });
const prepared = () => prepare({ id: 't1', subject: 'Charged twice', body: 'Two debits for one order.' }, {});

test('prepare builds a schema-constrained request with defaults', () => {
  const p = prepared();
  assert.equal(p.model, 'qwen2.5:3b');
  assert.equal(p.ollama_url, 'http://ollama:11434');
  assert.deepEqual(p.classify_request.format.properties.category.enum, CATEGORIES);
  assert.equal(p.classify_request.options.temperature, 0);
  assert.match(p.classify_request.messages[1].content, /Charged twice/);
  assert.deepEqual(p.input_errors, []);
});

test('prepare honours env overrides and trims a trailing slash', () => {
  const p = prepare({ body: 'hi' }, { OLLAMA_MODEL: 'llama3.2:3b', OLLAMA_URL: 'http://localhost:11434/' });
  assert.equal(p.model, 'llama3.2:3b');
  assert.equal(p.ollama_url, 'http://localhost:11434');
});

test('a request can pick the model, but only a safe model name', () => {
  assert.equal(prepare({ body: 'hi', model: 'llama3.2:3b' }, {}).model, 'llama3.2:3b');
  assert.equal(prepare({ body: 'hi', model: 'x; rm -rf /' }, {}).model, 'qwen2.5:3b');
});

test('prepare flags an empty ticket and caps long bodies', () => {
  assert.deepEqual(prepare({}, {}).input_errors, ['ticket needs a subject or body']);
  assert.equal(prepare({ body: 'x'.repeat(10000) }, {}).ticket.body.length, 4000);
});

test('parseClassification rejects invalid output', () => {
  assert.equal(parseClassification({ error: 'timeout' }).ok, false);
  assert.equal(parseClassification({ message: { content: 'not json' } }).ok, false);
  assert.equal(parseClassification(ok({ category: 'pizza', priority: 'low', confidence: 1 })).ok, false);
  assert.equal(parseClassification(ok({ category: 'billing', priority: 'asap', confidence: 1 })).ok, false);
  assert.equal(parseClassification(ok({ category: 'billing', priority: 'low' })).ok, false);
});

test('a confident routine ticket needs no human and uses the matching policy', () => {
  const v = validate(ok({ category: 'billing', priority: 'high', summary: 's', confidence: 0.92 }), prepared());
  assert.equal(v.category, 'billing');
  assert.deepEqual(v.reasons, []);
  assert.match(v.draft_request.messages[0].content, /Duplicate or wrong charges/);
});

test('low confidence, urgent and complaint tickets go to a person', () => {
  const low = validate(ok({ category: 'billing', priority: 'low', summary: '', confidence: 0.3 }), prepared());
  assert.match(low.reasons.join(), /low confidence/);
  const urgent = validate(ok({ category: 'warranty_repair', priority: 'urgent', summary: '', confidence: 0.9 }), prepared());
  assert.match(urgent.reasons.join(), /urgent/);
  const complaint = validate(ok({ category: 'complaint', priority: 'normal', summary: '', confidence: 0.9 }), prepared());
  assert.match(complaint.reasons.join(), /always goes to a person/);
});

test('unparseable output falls back to "other" with a reason', () => {
  const v = validate({ message: { content: 'Sure, billing!' } }, prepared());
  assert.equal(v.category, 'other');
  assert.equal(v.classification_ok, false);
  assert.match(v.reasons.join(), /fallback/);
});

test('confidence is clamped to [0, 1]', () => {
  assert.equal(parseClassification(ok({ category: 'billing', priority: 'low', summary: '', confidence: 7 })).confidence, 1);
});

test('checkDraft catches money amounts, promises and empty drafts', () => {
  assert.deepEqual(checkDraft('Could you share your order number?').problems, []);
  assert.match(checkDraft('We will refund Rs 4999 today.').problems.join(), /money/);
  assert.match(checkDraft("We'll refund the full amount.").problems.join(), /promises/);
  assert.match(checkDraft('   ').problems.join(), /empty/);
});

test('assemble returns the final result with latency and review flag', () => {
  const v = validate(ok({ category: 'delivery', priority: 'normal', summary: 's', confidence: 0.9 }), prepared());
  const r = assemble({ message: { content: 'Please share your order number.' } }, v, v.started_at + 1234);
  assert.equal(r.needs_human, false);
  assert.equal(r.latency_ms, 1234);
  assert.equal(r.classification_ok, true);
  const failed = assemble({ error: 'down' }, v, v.started_at);
  assert.equal(failed.needs_human, true);
  assert.match(failed.reasons.join(), /draft generation failed/);
});

test('safety and legal terms escalate even when the model says high, not urgent', () => {
  const p = prepare({ subject: 'Power bank', body: 'It has swollen and gets hot.' }, {});
  const v = validate(ok({ category: 'technical_issue', priority: 'high', summary: '', confidence: 0.95 }), p);
  assert.match(v.reasons.join(), /safety or legal/);
  for (const t of ['Smoke came out', 'I got a shock', 'I will go to consumer court', 'TV se dhuan nikla']) {
    assert.ok(SAFETY_OR_LEGAL.test(t), t);
  }
  for (const t of ['Charged twice for my order', 'The screen flickers', 'Where is my refund?']) {
    assert.ok(!SAFETY_OR_LEGAL.test(t), t);
  }
});
