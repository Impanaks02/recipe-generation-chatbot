export const DEFAULT_API_TIMEOUT_MS = 5_000
export const AI_GENERATION_TIMEOUT_MS = 120_000
export const AI_GENERATION_TIMEOUT_MESSAGE = 'The AI recipe request took longer than expected. Please try again.'

export async function generateRecipeRequest(client, payload) {
  const response = await client.post('/api/recipes/generate', payload, { timeout: AI_GENERATION_TIMEOUT_MS })
  return response.data
}

export async function refineRecipeRequest(client, generationId, instructions) {
  const response = await client.post('/api/recipes/generate/refine',
    { generation_id: generationId, instructions }, { timeout: AI_GENERATION_TIMEOUT_MS })
  return response.data
}

export function isHttpTimeoutError(error) {
  return error?.code === 'ECONNABORTED'
    || error?.code === 'ETIMEDOUT'
    || /timeout of \d+ms exceeded/i.test(error?.message ?? '')
}

export function getHttpTimeoutMessage(error) {
  return isHttpTimeoutError(error) ? AI_GENERATION_TIMEOUT_MESSAGE : null
}
