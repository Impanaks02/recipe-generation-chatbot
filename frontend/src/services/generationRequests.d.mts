import type { AxiosInstance } from 'axios'
import type { GeneratedRecipe, GenerationRequest } from '../types/generatedRecipe'

export const DEFAULT_API_TIMEOUT_MS: number
export const AI_GENERATION_TIMEOUT_MS: number
export const AI_GENERATION_TIMEOUT_MESSAGE: string
export function generateRecipeRequest(client: AxiosInstance, payload: GenerationRequest): Promise<GeneratedRecipe>
export function refineRecipeRequest(client: AxiosInstance, generationId: string, instructions: string): Promise<GeneratedRecipe>
export function isHttpTimeoutError(error: unknown): boolean
export function getHttpTimeoutMessage(error: unknown): string | null
