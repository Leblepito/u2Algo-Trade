export const meta = {
  name: 'research-judge',
  description: 'Research iteration, judge half: numeric gate per batch run, comparator per TF, overfit-auditor per gate-passing run, orchestrator rationale',
  whenToUse: 'Step 4 of every research iteration, after the batch (docs/research/RUNBOOK.md). Args {epoch, iteration, batch, champions}.',
  phases: [
    { title: 'Gate', detail: 'backtest-analyst: python -m u2algo gate for every batch run (auditor left at its default)', model: 'opus' },
    { title: 'Compare', detail: 'one comparator per TF in the batch: diff, metrics, trade overlap, one merged recipe', model: 'opus' },
    { title: 'Audit', detail: 'one overfit-auditor per run that passes the numeric gate: OK / WARN / BLOCK', model: 'opus' },
    { title: 'Rationale', detail: 'orchestrator writes the iteration rationale (markdown)', model: 'fable' },
  ],
}

// Controller glue and what happens with the result: docs/research/RUNBOOK.md. Agent contracts: .claude/agents/.
// args: epoch E, iteration I, batch = path of the batch JSON written by `python -m u2algo batch`, champions =
// research/champions.json ({tf: {recipe, hash, run} | null}) at the start of the iteration.
// Returns {verdicts, rationale, merged, unaudited, audits, runs, failures, comparisons}: `verdicts` becomes
// VERDICTS.json and `rationale` RATIONALE.md for `python -m u2algo finish-iteration`; `merged` (the comparator merges)
// goes into the next iteration's batch. Compare and Audit run concurrently; the gate itself is code (finish-iteration).

const MODELS = {
  'orchestrator': 'fable',
  'backtest-analyst': 'opus',
  'comparator': 'opus',
  'overfit-auditor': 'opus',
}
const TFS = ['3m', '5m', '15m']
const PY = '.venv/Scripts/python'
const STR = { type: 'string' }
const NUM = { type: ['number', 'null'] }

// Every agent goes through call(): agentType = its name, model = its alias (fable = Fable 5.1, opus = Opus 5.5).
function call(name, prompt, opts) {
  if (!(name in MODELS)) throw new Error(`research-judge: ${name} is not an agent of this workflow`)
  if (!opts || !opts.schema) throw new Error(`research-judge: agent ${name} called without a schema`)
  // args.inline_agents: the session did not register this repo's .claude/agents (Claude Code started in another
  // directory). The same model then runs with the agent file as its binding instructions (tools are not narrowed).
  const inline = !!(args && args.inline_agents)
  const p = inline ? `You are the \`${name}\` agent of this repository. Before anything else read .claude/agents/${name}.md`
    + ` completely: its Role, Inputs, Output contract and Rules are your binding instructions, exactly as if it were your`
    + ` system prompt (respect its tool limits yourself).

${prompt}` : prompt
  return agent(p, { ...opts, agentType: inline ? undefined : name, model: MODELS[name] })
}

// ------------------------------------------------------------------------------------------------------ arguments --
const A = args || {}
const E = A.epoch, I = A.iteration, BATCH = A.batch
if (!Number.isInteger(E) || E < 1) throw new Error('args.epoch must be an integer >= 1')
if (!Number.isInteger(I) || I < 1) throw new Error('args.iteration must be an integer >= 1')
if (typeof BATCH !== 'string' || !BATCH.endsWith('.json')) {
  throw new Error('args.batch must be the batch JSON path printed by `python -m u2algo batch`')
}
const CHAMPIONS = A.champions
if (!CHAMPIONS || typeof CHAMPIONS !== 'object' || Array.isArray(CHAMPIONS)) {
  throw new Error('args.champions must be the research/champions.json object ({tf: {recipe, hash, run} | null})')
}
const champ = tf => CHAMPIONS[tf] || null
const json = x => JSON.stringify(x, null, 1)

const CTX = [
  `Research iteration e${E}-i${I}, workflow research-judge (docs/research/RUNBOOK.md, spec §2.4-§2.5).`,
  `Run every command from the repository root with the repo venv: \`${PY} -m u2algo ...\` where your agent file says ` +
    `\`python -m u2algo ...\`, and \`${PY} -m pytest ...\` for tests.`,
  'Your agent file (Role, Inputs, Output contract, Rules) governs; your final answer is its Output contract JSON.',
].join('\n')
const CHAMP_TEXT = TFS.map(tf => champ(tf) ? `- ${tf}: recipe ${champ(tf).recipe} (hash ${champ(tf).hash}), run ${champ(tf).run}`
                                           : `- ${tf}: no champion`).join('\n')

// -------------------------------------------------------------------------------------------------------- schemas --
const GATE_OUT = { type: 'object', required: ['promote', 'reasons'],
                   properties: { promote: { type: 'boolean' }, reasons: { type: 'array', items: STR } } }
const SEARCH = { type: 'object', required: ['n', 'net_avg_r'],
                 properties: { n: { type: 'integer' }, win_rate: NUM, net_avg_r: NUM, net_total_r: NUM } }
const VALIDATION = { type: 'object', required: ['n', 'net_avg_r'], properties: { n: { type: 'integer' }, net_avg_r: NUM } }

const GATE_SCHEMA = {
  type: 'object', required: ['runs', 'failures'],
  properties: {
    runs: { type: 'array', items: { type: 'object', required: ['recipe', 'tf', 'path', 'hash', 'search', 'validation', 'gate'],
      properties: { recipe: STR, tf: { type: 'string', enum: TFS }, path: STR, hash: STR, costs: STR, fill_rule: STR,
                    uses_kronos: { type: 'boolean' }, search: SEARCH, validation: VALIDATION,
                    gate: { ...GATE_OUT, type: ['object', 'null'] } } } },
    failures: { type: 'array', items: { type: 'object',
      properties: { recipe: STR, tf: STR, command: STR, exit: { type: ['integer', 'null'] }, stderr_tail: STR } } },
  },
}

const mergedPath = tf => `recipes/gen/e${E}-i${I}-comparator-${TFS.indexOf(tf) + 1}.yaml`

function compareSchema(tf) {
  const r = { type: 'number' }
  return {
    type: 'object', required: ['tf', 'reference', 'reference_is_champion', 'rows', 'merged'],
    properties: {
      tf: { type: 'string', enum: [tf] }, reference: STR, reference_is_champion: { type: 'boolean' },
      rows: { type: 'array', items: { type: 'object',
        required: ['recipe', 'run', 'diff', 'search', 'validation', 'overlap', 'gate'],
        properties: {
          recipe: STR, run: STR, diff: { type: 'array', items: STR }, search: SEARCH, validation: VALIDATION,
          overlap: { type: 'object', required: ['shared', 'challenger_only', 'reference_only', 'net_r'],
                     properties: { shared: { type: 'integer' }, challenger_only: { type: 'integer' },
                                   reference_only: { type: 'integer' },
                                   net_r: { type: 'object', required: ['shared', 'challenger_only', 'reference_only'],
                                            properties: { shared: r, challenger_only: r, reference_only: r } } } },
          gate: GATE_OUT } } },
      merged: { type: ['object', 'null'], required: ['path', 'base', 'adopted'],
                properties: { path: { type: 'string', enum: [mergedPath(tf)] }, base: STR,
                              adopted: { type: 'array', items: STR } } },
    },
  }
}

const AUDIT_SCHEMA = {
  type: 'object', required: ['run', 'champion', 'verdict', 'checks', 'reason'],
  properties: {
    run: STR, champion: { type: ['string', 'null'] }, verdict: { type: 'string', enum: ['OK', 'WARN', 'BLOCK'] },
    checks: { type: 'array', items: { type: 'object', required: ['criterion', 'result', 'evidence'],
      properties: { criterion: STR, result: { type: 'string', enum: ['pass', 'warn', 'block', 'n/a'] }, evidence: STR } } },
    reason: STR,
  },
}

const RATIONALE_SCHEMA = {
  type: 'object', required: ['rationale'],
  properties: { rationale: { type: 'string', pattern: '## Hypotheses[\\s\\S]*## Results[\\s\\S]*## Decision[\\s\\S]*## Next' } },
}

// ----------------------------------------------------------------------------------------------------------- Gate --
phase('Gate')
const table = await call('backtest-analyst', [
  CTX,
  '',
  `The controller has already run the batch; its batch JSON is ${BATCH}. Do not run validate, batch or backtest ` +
    '(your Inputs steps 1-2): run only step 3, once for every entry of the batch JSON\'s `runs`:',
  `\`${PY} -m u2algo gate --challenger <run> --champion <champion run of its tf>\` — without --champion for a TF that ` +
    'has no champion, and without --auditor (it defaults to OK: this is the numeric gate).',
  `Champions at the start of the iteration:\n${CHAMP_TEXT}`,
  'Report one `runs` item per batch entry, in batch order: `path` = the entry\'s `run` value exactly as written in the ' +
    'batch JSON, `recipe` = the entry\'s `recipe` (the recipe file path), `tf` = its tf; `hash`, `costs`, `fill_rule`, ' +
    '`uses_kronos`, `search` and `validation` copied from the run JSON; `gate` = the printed JSON. Copy the batch ' +
    'JSON\'s `failures` into `failures`.',
].join('\n'), { label: 'backtest-analyst gate', phase: 'Gate', schema: GATE_SCHEMA })
if (!table) throw new Error('Gate: the backtest-analyst returned no gate table')

const runs = []
for (const r of table.runs) {
  if (runs.some(x => x.path === r.path)) log(`Gate: run ${r.path} listed twice; the second row is ignored`)
  else runs.push(r)
}
if (table.failures.length) log(`Gate: ${table.failures.length} failed batch run(s), not gated: ${json(table.failures)}`)
const tfs = TFS.filter(tf => runs.some(r => r.tf === tf))
const auditees = runs.filter(r => r.gate === null || r.gate.promote)
log(`Gate: ${runs.length} run(s) on ${tfs.join(', ') || 'no TF'}; ${auditees.length} pass the numeric gate (or have ` +
    'no gate output) and go to the overfit-auditor')

// --------------------------------------------------------------------------------------------- Compare and Audit --
function comparePrompt(tf) {
  const c = champ(tf)
  return [
    CTX,
    '',
    `Compare the ${tf} runs of batch ${BATCH} (the challengers):`,
    runs.filter(r => r.tf === tf).map(r => `- ${r.recipe} -> ${r.path}`).join('\n'),
    c ? `The reference is the ${tf} champion: recipe ${c.recipe}, run ${c.run} (reference_is_champion true; your Role).`
      : `No ${tf} champion: the reference is the epoch-0 run of the 4 ported recipes with the highest search net avg R ` +
        `on ${tf} (reference_is_champion false; your Role).`,
    I === 1
      ? `Iteration 1: the four ported recipes' epoch-0 runs on ${tf} are extra anchors, never the reference: the ` +
        `\`run\` paths of the epoch-0 records with entry_tf ${tf} in research/ledger/iterations.jsonl (files in ` +
        'docs/reports/baseline-runs/).'
      : '',
    `A merged recipe, if any, is written exactly to ${mergedPath(tf)} (name = file stem) with meta.hypothesis ` +
      `H-e${E}-i${I}-merge-${tf}; it is backtested in the next iteration.`,
  ].filter(Boolean).join('\n')
}

function auditPrompt(r) {
  const c = champ(r.tf)
  return [
    CTX,
    '',
    'Audit this challenger run:',
    `- run: ${r.path}`,
    `- challenger recipe: ${r.recipe}`,
    `- tf: ${r.tf}`,
    `- champion run of ${r.tf}: ${c ? c.run : 'none (first champion of this TF: only criteria 1-2 apply)'}`,
    `- champion recipe: ${c ? c.recipe : 'none'}`,
    `- numeric gate output: ${r.gate ? JSON.stringify(r.gate) : 'none reported (audited to be safe)'}`,
  ].join('\n')
}

const thunks = [
  ...tfs.map(tf => () => call('comparator', comparePrompt(tf), { label: `comparator ${tf}`, phase: 'Compare',
                                                                  schema: compareSchema(tf) })),
  ...auditees.map(r => () => call('overfit-auditor', auditPrompt(r), { label: `overfit-auditor ${r.path}`, phase: 'Audit',
                                                                         schema: AUDIT_SCHEMA })),
]
if (tfs.length) phase('Compare')
if (auditees.length) phase('Audit')
const done = await parallel(thunks)
const comparisons = done.slice(0, tfs.length)
const auditResults = done.slice(tfs.length)

const merged = [], verdicts = {}, unaudited = [], audits = []
comparisons.forEach((c, k) => {
  if (!c) log(`Compare: comparator ${tfs[k]} returned nothing; no merge for ${tfs[k]}`)
  else if (c.merged) merged.push(c.merged.path)
})
auditResults.forEach((a, k) => {
  const r = auditees[k]
  if (!a) {
    unaudited.push(r.path)
    log(`Audit: overfit-auditor of ${r.path} returned nothing; finish-iteration refuses the iteration while a run ` +
        'that passes the numeric gate has no verdict, so resume this workflow')
    return
  }
  verdicts[r.path] = a.verdict           // keyed by the batch's run path, never the auditor's echo
  audits.push({ run: r.path, tf: r.tf, recipe: r.recipe, verdict: a.verdict, reason: a.reason })
})

// ------------------------------------------------------------------------------------------------------ Rationale --
phase('Rationale')
const rationale = await call('orchestrator', [
  CTX,
  '',
  `Write the rationale of iteration e${E}-i${I} (your Output contract "Rationale"). The controller passes it verbatim ` +
    'to `python -m u2algo finish-iteration`, which applies the gate (u2algo.research.gate.decide with the auditor ' +
    'verdicts below; per TF the promoted run with the highest search net avg R becomes champion) and puts the text ' +
    `into docs/reports/research/e${E}-i${I}.md.`,
  `- hypotheses: the \`meta\` of recipes/gen/e${E}-i${I}-*.yaml (merges of the previous iteration carry their own meta)`,
  `- champions at the start of the iteration:\n${CHAMP_TEXT}`,
  `- numeric gate per run (backtest-analyst; auditor at its default OK):\n${json(runs)}`,
  `- comparator results per TF:\n${json(comparisons.filter(Boolean))}`,
  `- overfit-auditor verdicts:\n${json(audits)}`,
  unaudited.length ? `- runs without a verdict (auditor failed): ${unaudited.join(', ')}` : '',
  `For each audited run quote \`${PY} -m u2algo gate --challenger <run> --champion <champion run> --auditor <verdict>\` ` +
    '(without --champion when its TF has none) in ## Decision; for the other runs quote their numeric gate reasons.',
].filter(Boolean).join('\n'), { label: 'orchestrator rationale', phase: 'Rationale', schema: RATIONALE_SCHEMA })
if (!rationale) throw new Error('Rationale: the orchestrator returned no rationale; resume this workflow')

log(`research-judge e${E}-i${I}: ${Object.keys(verdicts).length} verdict(s), ${merged.length} merged recipe(s)` +
    (unaudited.length ? `, ${unaudited.length} UNAUDITED run(s) — resume before finish-iteration` : ''))
return {
  verdicts,
  rationale: rationale.rationale,
  merged,
  unaudited,
  audits,
  runs,
  failures: table.failures,
  comparisons,
}
