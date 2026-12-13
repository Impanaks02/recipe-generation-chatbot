import { useEffect, useRef } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { ArrowRight, Sparkles } from 'lucide-react'
import RecipeList from './recipes/RecipeList'
import { recommendRecipes } from '../services/recipeService'
import { usePreferences } from '../services/profileService'
import { useI18n } from '../i18n'
import { useIngredientName } from '../i18n/useIngredientName'

type Props = { ingredients: string[]; confirmed: boolean }

/** "Dishes you can make": appears as soon as ingredients are detected and refreshes when they are confirmed or edited. */
export default function DishSuggestions({ ingredients, confirmed }: Props) {
  const { t, lang } = useI18n()
  const ing = useIngredientName()
  const prefs = usePreferences().data
  const allergies = prefs?.allergies ?? []
  const dietary = prefs?.dietary_preferences ?? []
  const key = [...ingredients].sort()
  const query = useQuery({
    queryKey: ['dish-suggestions', key, allergies, dietary, lang],
    queryFn: () => recommendRecipes({ ingredients, allergies, dietary_preferences: dietary, limit: 9 }),
    enabled: ingredients.length > 0,
    placeholderData: (previous) => previous,
  })
  const section = useRef<HTMLElement>(null)
  const scrolled = useRef(false)
  useEffect(() => {
    if (query.isSuccess && !scrolled.current) { scrolled.current = true; section.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }) }
  }, [query.isSuccess])

  if (ingredients.length === 0) return null
  const aiLink = `/recipes?ingredients=${encodeURIComponent(ingredients.join(','))}`
  return <section className="dish-suggestions page-width" ref={section} aria-label={t('sug.title')}>
    <div className="eyebrow"><span className="eyebrow-line" /> {t('sug.cook_next')}</div>
    <h2 className="serif">{t('sug.title')}</h2>
    <p className="suggestions-sub">
      {t(ingredients.length === 1 ? 'sug.based_one' : 'sug.based_many', { n: ingredients.length, list: ingredients.map(ing).join(', ') })}
      {confirmed ? '' : ` ${t('sug.review')}`}
    </p>
    {query.isPending && <p role="status">{t('sug.loading')}</p>}
    {query.isError && <p className="recipe-error" role="alert">{t('sug.error')}</p>}
    {query.data && <RecipeList items={query.data.recommendations} have={ingredients} exclude={allergies} />}
    <Link className="primary-button suggestions-ai" to={aiLink}><Sparkles size={16} /> {t('sug.ai')} <ArrowRight size={16} /></Link>
  </section>
}
