import { api } from './api'

export type PantryItem = {
  id: number
  ingredient_id: number
  name: string
  category: string
  quantity: number | null
  unit: string | null
  expiry_date: string | null
  source: string
  days_until_expiry: number | null
}
export type PantryInput = { name: string; quantity?: number | null; unit?: string | null; expiry_date?: string | null }

export const listPantry = async () => (await api.get<PantryItem[]>('/api/pantry')).data
export const addPantryItem = async (input: PantryInput) => (await api.post<PantryItem>('/api/pantry', input)).data
export const updatePantryItem = async (id: number, patch: Partial<Pick<PantryItem, 'quantity' | 'unit' | 'expiry_date'>>) =>
  (await api.patch<PantryItem>(`/api/pantry/${id}`, patch)).data
export const deletePantryItem = async (id: number) => { await api.delete(`/api/pantry/${id}`) }
export const listCatalogNames = async () =>
  (await api.get<{ canonical_name: string }[]>('/api/ingredients', { params: { limit: 500 } })).data.map((i) => i.canonical_name)

/** Plain-language expiry status for a badge. */
export function expiryStatus(days: number | null, t: (key: string, vars?: Record<string, string | number>) => string): { label: string; tone: 'none' | 'ok' | 'soon' | 'expired' } {
  if (days === null) return { label: t('expiry.none'), tone: 'none' }
  if (days < 0) return { label: t('expiry.expired', { n: -days }), tone: 'expired' }
  if (days === 0) return { label: t('expiry.today'), tone: 'soon' }
  if (days <= 3) return { label: t('expiry.left', { n: days }), tone: 'soon' }
  return { label: t('expiry.left', { n: days }), tone: 'ok' }
}
