import axios from 'axios'
import { api } from './api'
import type { RecipeDetail, RecommendationResponse, RecipeSummary } from '../types/recipe'
import { getHttpTimeoutMessage } from './generationRequests.mjs'

export type RecommendationRequest = {
  ingredients: string[]; dietary_preferences: string[]; allergies?: string[]; cuisine_preference?: string
  meal_type_preference?: string; max_preparation_time?: number; limit: number
}
export async function recommendRecipes(payload: RecommendationRequest): Promise<RecommendationResponse> {
  return (await api.post<RecommendationResponse>('/api/recipes/recommend', payload)).data
}
export async function getCuisines(): Promise<string[]> {
  return (await api.get<{ cuisines: string[] }>('/api/recipes/cuisines')).data.cuisines
}
export async function getRecipe(id: string): Promise<RecipeDetail> {
  return (await api.get<RecipeDetail>(`/api/recipes/${id}`)).data
}
export async function listRecipes(params?: Record<string, string | number>): Promise<{ items: RecipeSummary[]; total: number }> {
  return (await api.get<{ items: RecipeSummary[]; total: number }>('/api/recipes', { params })).data
}

export function formatRecipeError(error: unknown, t: (key: string) => string): string {
  const timeoutMessage = getHttpTimeoutMessage(error)
  if (timeoutMessage) return t('error.timeout')
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail
    if (typeof detail === 'string') return detail
    if (detail && typeof detail.message === 'string') return detail.message
    if (error.response?.status === 503) return t('error.recipe_unavailable')
  }
  return error instanceof Error ? error.message : t('error.recipe_failed')
}
