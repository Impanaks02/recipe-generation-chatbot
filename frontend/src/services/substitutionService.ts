import { api } from './api'

export type SubstituteOption = {
  name: string
  ratio: number | null
  role: string | null
  notes: string | null
  vegan: boolean | null
  dairy_free: boolean | null
  verified: boolean
  available: boolean
}
export type BlendComponent = { name: string; teaspoons: number; available: boolean }
export type DiyBlend = { makes: string; method: string; components: BlendComponent[]; available_count: number }
export type SubstitutionResponse = { substitutions: Record<string, SubstituteOption[]>; diy_blends: Record<string, DiyBlend>; unresolved: string[] }

export async function getSubstitutions(names: string[], have: string[] = [], exclude: string[] = []): Promise<SubstitutionResponse> {
  const { data } = await api.get<SubstitutionResponse>('/api/ingredients/substitutions', {
    params: { names: names.join(','), have: have.join(','), exclude: exclude.join(',') },
  })
  return data
}

/** "1:1", "2:1", "½ as much" … in plain words. */
export function describeRatio(ratio: number | null, t: (key: string, vars?: Record<string, string | number>) => string): string {
  if (ratio === null) return ''
  if (ratio === 1) return t('ratio.same')
  if (ratio < 1) return t('ratio.less', { percent: Math.round(ratio * 100) })
  return t('ratio.more', { n: ratio })
}
