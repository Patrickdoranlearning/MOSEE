/**
 * Stores FAF with Claude, or updates it after src/lib/faf-agent.ts changes. Run from web/:
 *
 *   node scripts/setup-faf.mjs
 *
 * Needs ANTHROPIC_API_KEY in web/.env.local. Prints the two ids the website needs. It does
 * not run FAF, so it costs nothing.
 */
import { existsSync } from 'node:fs'
import Anthropic from '@anthropic-ai/sdk'
import { FAF_AGENT, FAF_ENVIRONMENT } from '../src/lib/faf-agent.ts'

if (existsSync('.env.local')) process.loadEnvFile('.env.local')
if (!process.env.ANTHROPIC_API_KEY) {
  console.error('Add ANTHROPIC_API_KEY to web/.env.local first.')
  process.exit(1)
}

const { agents, environments } = new Anthropic().beta
const { FAF_AGENT_ID, FAF_ENVIRONMENT_ID } = process.env

let agentId = FAF_AGENT_ID
if (agentId) {
  const { version } = await agents.retrieve(agentId)
  await agents.update(agentId, { ...FAF_AGENT, version })
  console.log('FAF updated.')
} else {
  agentId = (await agents.create(FAF_AGENT)).id
  console.log('FAF created.')
}
const environmentId = FAF_ENVIRONMENT_ID ?? (await environments.create(FAF_ENVIRONMENT)).id

console.log(`FAF_AGENT_ID=${agentId}\nFAF_ENVIRONMENT_ID=${environmentId}`)
