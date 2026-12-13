import { useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from './api'
import { useCurrentUser } from './authService'

export type Preferences = {
  dietary_preferences: string[]
  allergies: string[]
  preferred_cuisines: string[]
  max_cooking_time: number | null
  skill_level: 'beginner' | 'intermediate' | 'advanced' | null
  preferred_servings: number | null
}

export const DIETARY_OPTIONS: [string, string][] = [
  ['vegetarian', 'Vegetarian'], ['vegan', 'Vegan'], ['gluten_free', 'Gluten-free'], ['dairy_free', 'Dairy-free'],
  ['egg_free', 'Egg-free'], ['high_protein', 'High protein'], ['low_carb', 'Low carb'],
]

export const getPreferences = async () => (await api.get<Preferences>('/api/users/me/preferences')).data
export const savePreferences = async (prefs: Preferences) => (await api.put<Preferences>('/api/users/me/preferences', prefs)).data

export const listFavoriteIds = async () => (await api.get<string[]>('/api/favorites/ids')).data
export const addFavorite = async (id: string) => { await api.put(`/api/favorites/${id}`) }
export const removeFavorite = async (id: string) => { await api.delete(`/api/favorites/${id}`) }
export const listFavorites = async () => (await api.get<import('../types/recipe').RecipeSummary[]>('/api/favorites')).data

/** Saved preferences for the signed-in user (undefined while loading or when signed out). */
export function usePreferences() {
  const { user } = useCurrentUser()
  return useQuery({ queryKey: ['preferences'], queryFn: getPreferences, enabled: Boolean(user), staleTime: 60_000 })
}

export function useFavoriteIds() {
  const { user } = useCurrentUser()
  const client = useQueryClient()
  const query = useQuery({ queryKey: ['favorite-ids'], queryFn: listFavoriteIds, enabled: Boolean(user) })
  const ids = new Set(query.data ?? [])
  const toggle = async (id: string) => {
    if (ids.has(id)) await removeFavorite(id)
    else await addFavorite(id)
    await Promise.all([client.invalidateQueries({ queryKey: ['favorite-ids'] }), client.invalidateQueries({ queryKey: ['favorites'] })])
  }
  return { ids, toggle, signedIn: Boolean(user) }
}
