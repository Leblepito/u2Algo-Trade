export const meta = {
  name: 'research-propose',
  description: 'Research iteration, propose half: champion loss facts -> hypotheses -> challenger recipes in recipes/gen/ (+ new parts)',
  whenToUse: 'Step 1 of every research iteration (docs/research/RUNBOOK.md). Args {epoch, iteration, mode: "seed"|"improve", champions, merged, notes}.',
  phases: [
    { title: 'Analyze', detail: 'improve mode: one loss-analyst per TF champion, in parallel', model: 'opus' },
    { title: 'Plan', detail: 'orchestrator: epoch brainstorm (seed mode, epoch >= 2), then 2-3 hypotheses on old/new bases or 3 seed briefs', model: 'fable' },
    { title: 'Propose', detail: 'the assigned domain agents write and validate recipes/gen/ challengers, in parallel', model: 'opus' },
    { title: 'Build', detail: 'one part-engineer per part request, strictly one after another (they edit code and commit)', model: 'opus' },
  ],
}

// Controller glue, argument meanings and what happens with the result: docs/research/RUNBOOK.md.
// Agent contracts: .claude/agents/<name>.md (spec docs/superpowers/specs/2026-11-09-u2algo-trade-design.md §2.4).
// args: epoch E >= 1; iteration I >= 1 (iteration 1 = "seed", 2+ = "improve"); champions = research/champions.json
// ({track: {recipe, hash, run} | null}; track = an entry TF or its optional <tf>-kronos track, which no loss-analyst
// reads: Kronos runs carry no search trades); merged = the judge's `merged` paths of iteration I-1 (batched again in this
// iteration, and the "new" base); notes = free text from the controller (e.g. the /kronos summary of a new epoch).
// Returns {recipes, parts, hypotheses, dropped, families}: `recipes` is the list for `python -m u2algo batch`.

const MODELS = {
  'orchestrator': 'fable',
  'loss-analyst': 'opus',
  'part-engineer': 'opus',
  's1-structure': 'opus',
  's2-levels': 'opus',
  's3-regime': 'opus',
  'c1-patterns': 'opus',
  'c2-fvg-ob': 'opus',
  'c3-po3': 'opus',
  'e1-sizing': 'opus',
  'e2-trade-mgmt': 'opus',
  'e3-guardian': 'opus',
}
const DOMAIN = ['s1-structure', 's2-levels', 's3-regime', 'c1-patterns', 'c2-fvg-ob', 'c3-po3', 'e1-sizing',
                'e2-trade-mgmt', 'e3-guardian']
const TFS = ['3m', '5m', '15m']
const KRONOS_TRACKS = TFS.map(tf => `${tf}-kronos`)       // docs/research/RUNBOOK.md "Kronos recipes"
const ANCHORS = ['recipes/wick_4h.yaml', 'recipes/sweep_1h.yaml', 'recipes/pin_fvg_touch.yaml', 'recipes/pin_fvg_ce.yaml']
const PY = '.venv/Scripts/python'
const STR = { type: 'string' }
const NUM = { type: ['number', 'null'] }

// Every agent goes through call(): agentType = its name, model = its alias (fable = Fable 5.1, opus = Opus 5.5).
function call(name, prompt, opts) {
  if (!(name in MODELS)) throw new Error(`research-propose: ${name} is not an agent of this workflow`)
  if (!opts || !opts.schema) throw new Error(`research-propose: agent ${name} called without a schema`)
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
const E = A.epoch, I = A.iteration, MODE = A.mode
if (!Number.isInteger(E) || E < 1) throw new Error('args.epoch must be an integer >= 1 (research/state.json epoch)')
if (!Number.isInteger(I) || I < 1) throw new Error('args.iteration must be an integer >= 1 (research/state.json iteration + 1)')
if (MODE !== 'seed' && MODE !== 'improve') throw new Error('args.mode must be "seed" or "improve"')
if ((MODE === 'seed') !== (I === 1)) {
  throw new Error(`args.mode ${MODE} at iteration ${I}: iteration 1 of an epoch is "seed", iterations 2+ are "improve" (spec §2.4)`)
}
const CHAMPIONS = A.champions
if (!CHAMPIONS || typeof CHAMPIONS !== 'object' || Array.isArray(CHAMPIONS)) {
  throw new Error('args.champions must be the research/champions.json object ({track: {recipe, hash, run} | null})')
}
for (const [tf, c] of Object.entries(CHAMPIONS)) {
  if (![...TFS, ...KRONOS_TRACKS].includes(tf)) {
    throw new Error(`args.champions.${tf}: a track is one of ${[...TFS, ...KRONOS_TRACKS].join(', ')}`)
  }
  if (c !== null && !(c && typeof c.recipe === 'string' && typeof c.run === 'string' && typeof c.hash === 'string')) {
    throw new Error(`args.champions.${tf} must be null or {recipe, hash, run}`)
  }
}
const MERGED = A.merged === undefined ? [] : A.merged
if (!Array.isArray(MERGED) || !MERGED.every(p => typeof p === 'string')) {
  throw new Error('args.merged must be a list of recipe paths (the judge result of the previous iteration)')
}
const NOTES = A.notes === undefined || A.notes === null ? '' : (typeof A.notes === 'string' ? A.notes : JSON.stringify(A.notes))
const champ = tf => CHAMPIONS[tf] || null
const json = x => JSON.stringify(x, null, 1)

const CTX = [
  `Research iteration e${E}-i${I} (${MODE} mode), workflow research-propose (docs/research/RUNBOOK.md, spec §2.4).`,
  `Run every command from the repository root with the repo venv: \`${PY} -m u2algo ...\` where your agent file says ` +
    `\`python -m u2algo ...\`, and \`${PY} -m pytest ...\` for tests.`,
  'Your agent file (Role, Inputs, Output contract, Rules) governs; your final answer is its Output contract JSON.',
].join('\n')
const champLine = t => champ(t) ? `- ${t}: recipe ${champ(t).recipe} (hash ${champ(t).hash}), run ${champ(t).run}`
                                 : `- ${t}: no champion`
const KRONOS_TEXT = 'Kronos tracks: a recipe with filters.kronos is scored on the Kronos splits and gated only against ' +
  'its TF\'s <tf>-kronos champion, by the same rules as every other run (none: its first run with search n >= 30 ' +
  'becomes it), so a Kronos challenger can replace a Kronos champion. Its run JSON carries no search trades, so no ' +
  'loss-analyst reads it; the gate code bootstraps on the run\'s gate-only sidecar in research/runs-kronos/private/, ' +
  'which no agent reads. A Kronos hypothesis may be assigned on any TF:\n' +
  KRONOS_TRACKS.map(champLine).join('\n')
const CHAMP_TEXT = TFS.map(champLine).join('\n') + '\n' + KRONOS_TEXT
const NOTES_TEXT = NOTES ? `\n\nController notes:\n${NOTES}` : ''

// -------------------------------------------------------------------------------------------------------- schemas --
const hypId = tf => `^H-e${E}-i${I}-${tf}-[0-9]+$`

function lossSchema(tf) {
  return {
    type: 'object', required: ['tf', 'champion', 'run', 'categories', 'hypotheses'],
    properties: {
      tf: { type: 'string', enum: [tf] }, champion: STR, run: STR,
      categories: { type: 'array', items: { type: 'object', required: ['id', 'label', 'losers', 'loss_share', 'source'],
        properties: { id: STR, label: STR, losers: { type: 'integer' }, loss_share: NUM, source: STR } } },
      hypotheses: { type: 'array', minItems: 1, maxItems: 6, items: {
        type: 'object', required: ['id', 'domain_agent', 'change', 'rationale', 'loss_share', 'needs_part'],
        properties: { id: { type: 'string', pattern: hypId(tf) }, domain_agent: { type: 'string', enum: DOMAIN },
                      change: STR, rationale: STR, loss_share: NUM, needs_part: { type: 'boolean' } } } },
    },
  }
}

const BRAINSTORM_SCHEMA = {
  type: 'object', required: ['families'],
  properties: { families: { type: 'array', minItems: 3, maxItems: 6, items: {
    type: 'object', required: ['name', 'domain_agent', 'parts_needed', 'expectation'],
    properties: { name: STR, domain_agent: { type: 'string', enum: DOMAIN },
                  parts_needed: { type: 'array', items: STR }, expectation: STR } } } },
}

const SEED_SCHEMA = {
  type: 'object', required: ['mode', 'assignments'],
  properties: {
    mode: { type: 'string', enum: ['seed'] },
    assignments: { type: 'array', minItems: 3, maxItems: 3, items: {
      type: 'object', required: ['hypothesis', 'domain_agent', 'brief', 'anchors'],
      properties: {
        hypothesis: { type: 'object', required: ['id', 'change'],
                      properties: { id: { type: 'string', pattern: `^H-e${E}-i1-seed-[0-9]+$` }, change: STR } },
        domain_agent: { type: 'string', enum: DOMAIN }, brief: STR, anchors: { type: 'array', items: STR } } } },
  },
}

function improveSchema(poolIds, tfs) {
  return {
    type: 'object', required: ['mode', 'assignments', 'skipped'],
    properties: {
      mode: { type: 'string', enum: ['improve'] },
      assignments: { type: 'array', minItems: Math.min(2, poolIds.length), maxItems: 3, items: {
        type: 'object', required: ['hypothesis', 'domain_agent', 'tf', 'bases', 'why'],
        properties: {
          hypothesis: { type: 'object', required: ['id', 'change', 'loss_share'],
                        properties: { id: { type: 'string', enum: poolIds }, change: STR, loss_share: NUM } },
          domain_agent: { type: 'string', enum: DOMAIN }, tf: { type: 'string', enum: tfs },
          bases: { type: 'object', required: ['old', 'new'], properties: { old: STR, new: STR } }, why: STR } } },
      skipped: { type: 'array', items: { type: 'object', required: ['id', 'reason'], properties: { id: STR, reason: STR } } },
    },
  }
}

function proposeSchema(job) {
  return {
    type: 'object', required: ['agent', 'recipes', 'part_requests'],
    properties: {
      agent: { type: 'string', enum: [job.domain_agent] },
      recipes: { type: 'array', items: { type: 'object', required: ['path', 'hypothesis', 'base', 'validated', 'diff'],
        properties: { path: { type: 'string', enum: job.paths }, hypothesis: { type: 'string', enum: [job.hypothesis.id] },
                      base: STR, validated: { type: 'boolean' }, diff: { type: 'array', items: STR } } } },
      part_requests: { type: 'array', items: { type: 'object', required: ['name', 'kind', 'behaviour', 'test_cases', 'recipes'],
        properties: { name: { type: 'string', pattern: '^[a-z][a-z0-9_]*$' },
                      kind: { type: 'string', enum: ['trigger', 'structure', 'entry', 'sl', 'tp', 'filter', 'lifecycle'] },
                      behaviour: STR, test_cases: { type: 'array', items: STR },
                      recipes: { type: 'array', items: { type: 'string', enum: job.paths } } } } },
    },
  }
}

function buildSchema(req) {
  const maybe = { type: ['string', 'null'] }
  return {
    type: 'object',
    required: ['part', 'status', 'kind', 'schema', 'files', 'funnel_keys', 'tests', 'commit', 'recipes_validated', 'reason'],
    properties: {
      part: { type: 'string', enum: [req.name] }, status: { type: 'string', enum: ['built', 'rejected'] }, kind: STR,
      schema: maybe, files: { type: 'array', items: STR }, funnel_keys: { type: 'array', items: STR }, tests: maybe,
      commit: maybe, recipes_validated: { type: 'array', items: STR }, reason: maybe,
    },
  }
}

// -------------------------------------------------------------------------------------------------------- Analyze --
const analyses = []
if (MODE === 'improve') {
  phase('Analyze')
  const tfs = TFS.filter(tf => champ(tf))
  const missing = TFS.filter(tf => !champ(tf))
  if (missing.length) log(`Analyze: no champion on ${missing.join(', ')}, so no loss-analyst there`)
  const kronos = KRONOS_TRACKS.filter(t => champ(t))
  if (kronos.length) log(`Analyze: no loss-analyst on the Kronos track(s) ${kronos.join(', ')} (no search trades)`)
  if (!tfs.length) throw new Error('improve mode needs at least one TF champion in args.champions')
  const got = await parallel(tfs.map(tf => () => call('loss-analyst', [
    CTX,
    '',
    `Classify why the ${tf} champion's search trades lose and turn the large categories into hypotheses.`,
    `- epoch E = ${E}, iteration I = ${I}, tf = ${tf}; hypothesis ids H-e${E}-i${I}-${tf}-{n}`,
    `- champion recipe: ${champ(tf).recipe}`,
    `- champion run JSON: ${champ(tf).run}`,
    `Start with \`${PY} -m u2algo losses ${champ(tf).run}\`.`,
  ].join('\n') + NOTES_TEXT, { label: `loss-analyst ${tf}`, phase: 'Analyze', schema: lossSchema(tf) })))
  got.forEach((r, k) => {
    if (r) analyses.push(r)
    else log(`Analyze: loss-analyst ${tfs[k]} returned nothing; that TF contributes no hypothesis`)
  })
  if (!analyses.length) throw new Error('Analyze: no loss-analyst returned hypotheses')
}
const pool = {}
for (const a of analyses) {
  for (const h of a.hypotheses) {
    if (h.id in pool) log(`Analyze: duplicate hypothesis id ${h.id} ignored`)
    else pool[h.id] = { ...h, tf: a.tf }
  }
}

// ----------------------------------------------------------------------------------------------------------- Plan --
phase('Plan')
let families = null
if (MODE === 'seed' && E >= 2) {
  const b = await call('orchestrator', [
    CTX,
    '',
    `Epoch brainstorm (spec §2.7; your "Epoch brainstorm" section): epoch ${E} starts because the previous epoch's ` +
      'selection (spec §2.6) was not positive. Use the controller\'s /kronos analysis summary in the notes below and ' +
      'research/ledger/iterations.jsonl (what was tried) to propose 3-6 algorithm families beyond the current parts. ' +
      'Return the Brainstorm JSON.',
  ].join('\n') + NOTES_TEXT, { label: 'orchestrator brainstorm', phase: 'Plan', schema: BRAINSTORM_SCHEMA })
  if (!b) throw new Error('Plan: the orchestrator brainstorm returned nothing')
  families = b.families
}

let plan
if (MODE === 'seed') {
  plan = await call('orchestrator', [
    CTX,
    '',
    `Plan, seed mode (your "Seed mode" section): exactly 3 assignments, hypothesis ids H-e${E}-i1-seed-{n}, ` +
      `anchors ${ANCHORS.join(', ')}.`,
    families
      ? 'Epoch >= 2: each brief takes one of these brainstorm families (spec §2.7); a family may need new parts — ' +
        `its domain agent then files part requests, which the part-engineer builds in this workflow:\n${json(families)}`
      : 'Each brief names one setup family the current schema can express.',
    `Champions (the seed recipes are gated against them):\n${CHAMP_TEXT}`,
  ].join('\n') + NOTES_TEXT, { label: 'orchestrator plan', phase: 'Plan', schema: SEED_SCHEMA })
} else {
  const ids = Object.keys(pool)
  plan = await call('orchestrator', [
    CTX,
    '',
    'Plan, improve mode (your "Hypothesis selection" rules 1-5): choose 2-3 hypotheses from the pool below, each ' +
      'assigned to its domain agent with bases {old, new}.',
    `Hypothesis pool (one loss-analyst per TF champion):\n${json(analyses)}`,
    `Champions (bases.old = the champion recipe of the hypothesis' TF):\n${CHAMP_TEXT}`,
    MERGED.length
      ? `Latest merged recipes (the comparator merges of e${E}-i${I - 1}; they are batched again in this iteration):\n` +
        MERGED.map(p => `- ${p}`).join('\n')
      : `No comparator merge from e${E}-i${I - 1}: for bases.new follow rule 4 (the latest earlier merge in ` +
        'recipes/gen/, else the best seed recipe).',
    `Previous iteration report: docs/reports/research/e${E}-i${I - 1}.md.`,
  ].join('\n') + NOTES_TEXT, { label: 'orchestrator plan', phase: 'Plan',
                               schema: improveSchema(ids, TFS.filter(tf => champ(tf))) })
}
if (!plan) throw new Error('Plan: the orchestrator returned no plan')

const nextK = {}
function slots(agentName) {            // two file numbers per assignment, disjoint when an agent has several
  const n = nextK[agentName] || 0
  nextK[agentName] = n + 2
  return [n + 1, n + 2].map(k => `recipes/gen/e${E}-i${I}-${agentName}-${k}.yaml`)
}

const jobs = []
for (const a of plan.assignments) {
  if (!DOMAIN.includes(a.domain_agent)) throw new Error(`Plan: ${a.domain_agent} is not a domain agent`)
  if (jobs.some(j => j.hypothesis.id === a.hypothesis.id)) {
    log(`Plan: hypothesis ${a.hypothesis.id} assigned twice; the second assignment is ignored`)
    continue
  }
  if (MODE === 'seed') {
    jobs.push({ hypothesis: a.hypothesis, domain_agent: a.domain_agent, brief: a.brief,
                anchors: a.anchors.length ? a.anchors : ANCHORS, paths: slots(a.domain_agent) })
    continue
  }
  const h = pool[a.hypothesis.id]
  if (!h) throw new Error(`Plan: ${a.hypothesis.id} is not in the loss-analysts' hypothesis pool`)
  if (a.tf !== h.tf) log(`Plan: ${h.id} comes from the ${h.tf} champion; tf ${a.tf} replaced by ${h.tf}`)
  const old = champ(h.tf).recipe
  if (a.bases.old !== old) log(`Plan: ${h.id} old base ${a.bases.old} replaced by the ${h.tf} champion ${old} (rule 4)`)
  if (a.domain_agent !== h.domain_agent) log(`Plan: ${h.id} owned by ${h.domain_agent}, assigned to ${a.domain_agent}`)
  jobs.push({ hypothesis: { id: h.id, change: a.hypothesis.change, loss_share: h.loss_share, rationale: h.rationale,
                            needs_part: h.needs_part },
              domain_agent: a.domain_agent, tf: h.tf, bases: { old, new: a.bases.new }, paths: slots(a.domain_agent) })
}

// -------------------------------------------------------------------------------------------------------- Propose --
phase('Propose')
function proposePrompt(j) {
  const head = [CTX, '', `- epoch E = ${E}, iteration I = ${I}, mode ${MODE}`,
                `- your files, in this order: ${j.paths.join(', ')} (name = file stem; use only as many as you need)`,
                `- ${KRONOS_TEXT}`]
  if (MODE === 'seed') {
    return [...head, 'Write 1-2 fresh recipes for this seed brief:',
            json({ hypothesis: j.hypothesis, brief: j.brief, anchors: j.anchors })].join('\n') + NOTES_TEXT
  }
  return [...head, 'Write challengers for this improve assignment (one per base; one file when both bases are the same ' +
            'recipe):', json({ hypothesis: j.hypothesis, tf: j.tf, bases: j.bases }),
          `- evidence: the ${j.tf} champion run ${champ(j.tf).run} (\`${PY} -m u2algo losses ${champ(j.tf).run}\`)`]
    .join('\n') + NOTES_TEXT
}
const proposals = await parallel(jobs.map(j => () => call(j.domain_agent, proposePrompt(j), {
  label: `${j.domain_agent} ${j.hypothesis.id}`, phase: 'Propose', schema: proposeSchema(j) })))

const ready = [], dropped = [], requests = []
proposals.forEach((p, k) => {
  const j = jobs[k]
  if (!p) {
    log(`Propose: ${j.domain_agent} (${j.hypothesis.id}) returned nothing; no challenger for this hypothesis`)
    dropped.push({ hypothesis: j.hypothesis.id, agent: j.domain_agent, reason: 'the domain agent returned nothing' })
    return
  }
  const waiting = new Set(p.part_requests.flatMap(r => r.recipes))
  for (const r of p.recipes) {
    if (r.validated) ready.push(r.path)
    else if (!waiting.has(r.path)) dropped.push({ path: r.path, reason: 'not validated and no part request waits for it' })
  }
  for (const r of p.part_requests) requests.push({ ...r, hypothesis: j.hypothesis.id, agent: j.domain_agent })
})

// ---------------------------------------------------------------------------------------------------------- Build --
const parts = []
if (requests.length) {
  phase('Build')
  log(`Build: ${requests.length} part request(s), one part-engineer at a time`)
  for (const req of requests) {           // strictly sequential: part-engineers edit u2algo/ and commit
    const { hypothesis, agent: from, ...request } = req
    const r = await call('part-engineer', [
      CTX,
      '',
      `Build this part request from ${from} (hypothesis ${hypothesis}), test first, per your Output contract; commit ` +
        `message \`feat(parts): ${req.name} (${req.kind}) for ${hypothesis}\`. Part-engineers of this iteration run one ` +
        'after another; parts built before you are already committed.',
      json(request),
    ].join('\n'), { label: `part-engineer ${req.name}`, phase: 'Build', schema: buildSchema(req) })
    if (!r) {
      throw new Error(`Build: part-engineer ${req.name} returned nothing; check git status and the working tree ` +
                      '(u2algo/, tests/) before resuming this workflow')
    }
    if (r.status === 'built') parts.push(r.part)
    for (const path of req.recipes) {
      if (r.status === 'built' && r.recipes_validated.includes(path)) ready.push(path)
      else dropped.push({ path, reason: r.status === 'built' ? `part ${req.name} built, recipe not validated`
                                                              : `part ${req.name} rejected: ${r.reason}` })
    }
  }
}

// --------------------------------------------------------------------------------------------------------- result --
const recipes = [...new Set([...ready, ...MERGED])]
for (const d of dropped) log(`dropped ${d.path || d.hypothesis}: ${d.reason}`)
log(`research-propose e${E}-i${I}: ${recipes.length} recipe(s) for the batch, ${parts.length} part(s) built, ` +
    `${dropped.length} dropped`)
return {
  recipes,
  parts,
  hypotheses: jobs.map(j => MODE === 'seed'
    ? { ...j.hypothesis, domain_agent: j.domain_agent, brief: j.brief }
    : { ...j.hypothesis, domain_agent: j.domain_agent, tf: j.tf, bases: j.bases }),
  dropped,
  families,
}
