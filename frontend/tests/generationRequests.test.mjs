import assert from 'node:assert/strict'
import test from 'node:test'

import {
  AI_GENERATION_TIMEOUT_MESSAGE,
  AI_GENERATION_TIMEOUT_MS,
  DEFAULT_API_TIMEOUT_MS,
  generateRecipeRequest,
  getHttpTimeoutMessage,
  isHttpTimeoutError,
  refineRecipeRequest,
} from '../src/services/generationRequests.mjs'

test('ordinary API timeout stays short while AI generation gets a longer budget', () => {
  assert.equal(DEFAULT_API_TIMEOUT_MS, 5_000)
  assert.equal(AI_GENERATION_TIMEOUT_MS, 120_000)
})

test('generation posts its payload to the FastAPI route with the AI timeout', async () => {
  const calls = []
  const client = { post: async (...args) => { calls.push(args); return { data: { generation_id: 'g-1' } } } }
  const payload = { ingredients: ['tomato'], servings: 2 }
  const result = await generateRecipeRequest(client, payload)
  assert.deepEqual(result, { generation_id: 'g-1' })
  assert.deepEqual(calls, [['/api/recipes/generate', payload, { timeout: AI_GENERATION_TIMEOUT_MS }]])
})

test('refinement uses the same AI timeout and route-specific body', async () => {
  const calls = []
  const client = { post: async (...args) => { calls.push(args); return { data: { generation_id: 'g-2' } } } }
  await refineRecipeRequest(client, 'g-1', 'less spicy')
  assert.deepEqual(calls, [['/api/recipes/generate/refine',
    { generation_id: 'g-1', instructions: 'less spicy' }, { timeout: AI_GENERATION_TIMEOUT_MS }]])
})

test('Axios timeout errors are recognized and mapped to a user-facing message', () => {
  assert.equal(isHttpTimeoutError({ code: 'ECONNABORTED', message: 'timeout of 5000ms exceeded' }), true)
  assert.equal(isHttpTimeoutError({ code: 'ETIMEDOUT' }), true)
  assert.equal(isHttpTimeoutError({ code: 'ERR_BAD_REQUEST', message: 'bad request' }), false)
  assert.equal(getHttpTimeoutMessage({ code: 'ECONNABORTED' }), AI_GENERATION_TIMEOUT_MESSAGE)
  assert.equal(getHttpTimeoutMessage({ code: 'ERR_BAD_REQUEST' }), null)
  assert.match(getHttpTimeoutMessage({ code: 'ETIMEDOUT' }), /try again/i)
})
