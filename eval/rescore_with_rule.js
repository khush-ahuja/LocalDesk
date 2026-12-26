// Recomputes the routing numbers in eval/results/*/results.jsonl as if the
// SAFETY_OR_LEGAL rule in workflows/src/validate.js had been active. The rule
// only changes needs_human (it reads the ticket text), so no model calls are
// needed. Run: node eval/rescore_with_rule.js
const fs = require('fs');
const path = require('path');
const { SAFETY_OR_LEGAL } = require('../workflows/src/validate.js');

const root = path.join(__dirname);
const tickets = Object.fromEntries(
  fs.readFileSync(path.join(root, 'tickets.jsonl'), 'utf8').trim().split('\n')
    .map((l) => JSON.parse(l)).map((t) => [t.id, t]),
);
const pct = (n, d) => `${((100 * n) / d).toFixed(1)}%`;

for (const dir of fs.readdirSync(path.join(root, 'results')).sort()) {
  const file = path.join(root, 'results', dir, 'results.jsonl');
  if (!fs.existsSync(file)) continue;
  const rows = fs.readFileSync(file, 'utf8').trim().split('\n').map((l) => JSON.parse(l));
  const human = (r) => r.needs_human || SAFETY_OR_LEGAL.test(`${tickets[r.id].subject} ${tickets[r.id].body}`);
  const esc = rows.filter((r) => r.must_escalate);
  const routine = rows.filter((r) => !r.must_escalate);
  const auto = rows.filter((r) => !human(r));
  console.log(
    `${dir}: must-escalate reached a person ${pct(esc.filter(human).length, esc.length)}, ` +
    `routine sent to a person ${pct(routine.filter(human).length, routine.length)}, ` +
    `auto-ready ${pct(auto.length, rows.length)}, ` +
    `auto-ready but wrong category ${pct(auto.filter((r) => r.predicted !== r.category).length, rows.length)}`,
  );
}
