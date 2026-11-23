import { api } from './api'
import { generateRecipeRequest, refineRecipeRequest } from './generationRequests.mjs'
import type { GeneratedRecipe, GenerationRequest } from '../types/generatedRecipe'

export async function generateRecipe(payload: GenerationRequest): Promise<GeneratedRecipe> {
  return generateRecipeRequest(api, payload)
}
export async function refineRecipe(generation_id: string, instructions: string): Promise<GeneratedRecipe> {
  return refineRecipeRequest(api, generation_id, instructions)
}
