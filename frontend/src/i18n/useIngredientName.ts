import { useMemo } from 'react'
import { useQuery } from '@tanstack/react-query'
import { listIngredients } from '../services/ingredientService'
import { useI18n } from './index'

/** Returns a function that shows an English canonical ingredient name in the active language (falls back to the name). */
export function useIngredientName(): (name: string | null | undefined) => string {
  const { lang } = useI18n()
  const catalog = useQuery({ queryKey: ['ingredients', 'all'], queryFn: listIngredients, staleTime: Infinity })
  const byName = useMemo(() => new Map((catalog.data ?? []).map((item) => [item.canonical_name.toLowerCase(), item.translations ?? {}])), [catalog.data])
  return (name) => {
    if (!name) return ''
    if (lang === 'en') return name
    return byName.get(name.toLowerCase())?.[lang] ?? name
  }
}
