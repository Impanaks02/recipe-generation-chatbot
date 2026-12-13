import { api } from './api'
import type { GeneratedRecipe } from '../types/generatedRecipe'

export type HistoryItem = {
  generation_id: string
  recipe_name: string
  description: string
  cuisine: string | null
  servings: number
  total_time: number
  ingredient_names: string[]
  refined: boolean
  created_at: string
}
export type HistoryPage = { items: HistoryItem[]; total: number }

export const PAGE_SIZE = 20
export const listHistory = async (offset = 0) =>
  (await api.get<HistoryPage>('/api/recipes/generated', { params: { limit: PAGE_SIZE, offset } })).data
export const getGenerated = async (id: string) => (await api.get<GeneratedRecipe>(`/api/recipes/generated/${id}`)).data
export const deleteGenerated = async (id: string) => { await api.delete(`/api/recipes/generated/${id}`) }

export function formatWhen(iso: string, locale?: string): string {
  return new Date(iso).toLocaleString(locale, { dateStyle: 'medium', timeStyle: 'short' })
}
