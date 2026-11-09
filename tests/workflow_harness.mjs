// Dry-run harness for the research workflows (.claude/workflows/*.js), used by tests/test_workflows_dryrun.py.
//
//   node tests/workflow_harness.mjs SCRIPT SCENARIO.json   ->   JSON on stdout
//
// Runs a Workflow-tool script under node with its hooks stubbed (agent, parallel, pipeline, phase, log, args, budget).
// SCENARIO = {"args": <workflow args>, "responses": {"<agent label>": <agent return value, null = the agent died>}}.
// Every agent() call is recorded (label, agentType, model, phase, schema, prompt) with start / end events (each call
// yields to the event loop, so concurrent calls interleave). A response is checked against the call's schema the way the
// Workflow tool's StructuredOutput layer checks it; a missing response, a malformed schema or a schema mismatch is a
// harness error. Date.now(), Math.random() and new Date() throw, as in the Workflow runtime.
// Output: {meta, result, error, calls, events, logs, phases, harness_errors}.
import { readFileSync } from 'node:fs'

const [scriptPath, scenarioPath] = process.argv.slice(2)
const scenario = JSON.parse(readFileSync(scenarioPath, 'utf8'))
const source = readFileSync(scriptPath, 'utf8')

const calls = [], events = [], logs = [], phases = [], harnessErrors = []
const KEYWORDS = new Set(['type', 'properties', 'required', 'items', 'enum', 'pattern', 'minItems', 'maxItems'])

function typeOf(v) {
  if (v === null) return 'null'
  if (Array.isArray(v)) return 'array'
  if (typeof v === 'number') return Number.isInteger(v) ? 'integer' : 'number'
  return typeof v
}

function wellFormed(schema, path, errs) {
  for (const k of Object.keys(schema)) if (!KEYWORDS.has(k)) errs.push(`${path}: keyword ${k} is not checked by the harness`)
  for (const key of schema.required || []) {
    if (!schema.properties || !(key in schema.properties)) errs.push(`${path}: required ${key} is not in properties`)
  }
  for (const [key, sub] of Object.entries(schema.properties || {})) wellFormed(sub, `${path}.${key}`, errs)
  if (schema.items) wellFormed(schema.items, `${path}[]`, errs)
}

function validate(schema, value, path, errs) {
  if (schema.type !== undefined) {
    const types = [].concat(schema.type), t = typeOf(value)
    if (!types.some(x => x === t || (x === 'number' && t === 'integer'))) {
      errs.push(`${path}: ${t} is not ${types.join('|')}`)
      return
    }
  }
  if (schema.enum && !schema.enum.some(e => JSON.stringify(e) === JSON.stringify(value))) {
    errs.push(`${path}: ${JSON.stringify(value)} is not one of ${JSON.stringify(schema.enum)}`)
  }
  if (typeof value === 'string' && schema.pattern !== undefined && !new RegExp(schema.pattern).test(value)) {
    errs.push(`${path}: ${JSON.stringify(value)} does not match /${schema.pattern}/`)
  }
  if (Array.isArray(value)) {
    if (schema.minItems !== undefined && value.length < schema.minItems) errs.push(`${path}: fewer than ${schema.minItems} items`)
    if (schema.maxItems !== undefined && value.length > schema.maxItems) errs.push(`${path}: more than ${schema.maxItems} items`)
    if (schema.items) value.forEach((v, k) => validate(schema.items, v, `${path}[${k}]`, errs))
  } else if (value !== null && typeof value === 'object') {
    for (const key of schema.required || []) if (!(key in value)) errs.push(`${path}: missing ${key}`)
    for (const [key, sub] of Object.entries(schema.properties || {})) {
      if (key in value) validate(sub, value[key], `${path}.${key}`, errs)
    }
  }
}

const tick = () => new Promise(resolve => setTimeout(resolve, 5))

async function agent(prompt, opts = {}) {
  const label = opts.label
  calls.push({ label, agentType: opts.agentType ?? null, model: opts.model ?? null, phase: opts.phase ?? null,
               schema: opts.schema ?? null, prompt })
  events.push(['start', label])
  await tick()
  events.push(['end', label])
  if (!Object.prototype.hasOwnProperty.call(scenario.responses, label)) {
    harnessErrors.push(`no scenario response for agent label ${JSON.stringify(label)}`)
    return null
  }
  const value = scenario.responses[label]
  if (opts.schema) {
    const errs = []
    if (opts.schema.type !== 'object' || !opts.schema.properties) errs.push('root must be {type: "object", properties}')
    wellFormed(opts.schema, 'schema', errs)
    if (value !== null) validate(opts.schema, value, 'response', errs)
    if (errs.length) harnessErrors.push(`${label}: ${errs.join('; ')}`)
  }
  return value
}

async function parallel(thunks) {
  return Promise.all(thunks.map(async thunk => {
    try { return await thunk() } catch (e) { harnessErrors.push(`parallel thunk threw: ${e && e.message}`); return null }
  }))
}

async function pipeline(items, ...stages) {
  return Promise.all(items.map(async (item, index) => {
    let value = item
    for (const stage of stages) {
      try { value = await stage(value, item, index) } catch (e) {
        harnessErrors.push(`pipeline stage threw: ${e && e.message}`)
        return null
      }
    }
    return value
  }))
}

const FakeDate = new Proxy(Date, {
  construct(target, a) {
    if (!a.length) throw new Error('new Date() is unavailable in workflow scripts')
    return new target(...a)
  },
  get(target, key) {
    if (key === 'now') return () => { throw new Error('Date.now() is unavailable in workflow scripts') }
    return Reflect.get(target, key)
  },
})
const FakeMath = Object.create(Math, { random: { value: () => { throw new Error('Math.random() is unavailable') } } })
const budget = { total: null, spent: () => 0, remaining: () => Infinity }

const out = { meta: null, result: null, error: null, calls, events, logs, phases, harness_errors: harnessErrors }
if (!source.startsWith('export const meta = {')) {
  out.error = 'script does not start with "export const meta = {"'
} else {
  const box = {}
  const body = source.replace(/^export const meta = /, '__meta.value = ')
  try {
    const AsyncFunction = Object.getPrototypeOf(async function () {}).constructor
    const run = new AsyncFunction('__meta', 'agent', 'parallel', 'pipeline', 'log', 'phase', 'args', 'budget', 'Date',
                                  'Math', body)
    const result = await run(box, agent, parallel, pipeline, m => logs.push(String(m)), t => phases.push(String(t)),
                             scenario.args, budget, FakeDate, FakeMath)
    out.result = result === undefined ? null : result
  } catch (e) {
    out.error = String(e && e.message ? e.message : e)
  }
  out.meta = box.value ?? null
}
process.stdout.write(JSON.stringify(out))
