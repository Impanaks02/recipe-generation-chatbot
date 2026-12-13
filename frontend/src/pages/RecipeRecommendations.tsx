import { useEffect, useRef, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Link, useSearchParams } from 'react-router-dom'
import { ArrowLeft, Search } from 'lucide-react'
import RecipeFilters from '../components/recipes/RecipeFilters'
import RecipeList from '../components/recipes/RecipeList'
import { formatRecipeError, getCuisines, recommendRecipes } from '../services/recipeService'
import type { RecipeFilters as FilterValues } from '../types/recipe'
import RecipeGenerationForm from '../components/recipes/RecipeGenerationForm'
import { usePreferences } from '../services/profileService'
import { useI18n } from '../i18n'

const initial: FilterValues = { dietary_preferences: [], cuisine_preference: '', meal_type_preference: '', max_preparation_time: '' }
export default function RecipeRecommendations() {
  const { t } = useI18n()
  const [params] = useSearchParams()
  const [ingredientText, setIngredientText] = useState(params.get('ingredients')?.split(',').join(', ') ?? '')
  const [allergyText, setAllergyText] = useState('')
  const [filters, setFilters] = useState(initial)
  const saved = usePreferences().data
  const prefilled = useRef(false)
  useEffect(() => {
    if (!saved || prefilled.current) return
    prefilled.current = true
    setAllergyText(saved.allergies.join(', '))
    setFilters((f) => ({
      ...f,
      dietary_preferences: saved.dietary_preferences,
      max_preparation_time: saved.max_cooking_time ? String(saved.max_cooking_time) : f.max_preparation_time,
    }))
  }, [saved])
  const cuisines = useQuery({ queryKey: ['recipe-cuisines'], queryFn: getCuisines })
  const confirmedIngredients = [...new Set(ingredientText.split(',').map((item) => item.trim()).filter(Boolean))]
  const allergies = allergyText.split(',').map((item) => item.trim()).filter(Boolean)
  const query = useMutation({ mutationFn: recommendRecipes })
  const submit = (event: React.FormEvent) => {
    event.preventDefault()
    const ingredients = confirmedIngredients
    query.mutate({
      ingredients,
      dietary_preferences: filters.dietary_preferences,
      allergies,
      cuisine_preference: filters.cuisine_preference || undefined,
      meal_type_preference: filters.meal_type_preference || undefined,
      max_preparation_time: filters.max_preparation_time ? Number(filters.max_preparation_time) : undefined,
      limit: 10,
    })
  }
  return <main className="recipes-page"><header className="recipes-top"><Link to="/" className="back-link"><ArrowLeft size={16}/> {t('brand')}</Link><span>{t('reco.finder')}</span></header><section className="recipes-heading"><p className="eyebrow">{t('reco.eyebrow')}</p><h1 className="serif">{t('reco.h1a')}<br/><em>{t('reco.h1b')}</em></h1><p>{t('reco.intro')}</p></section><form className="recommend-form" onSubmit={submit}><label htmlFor="available-ingredients">{t('reco.ingredients')}</label><textarea id="available-ingredients" required value={ingredientText} onChange={(e) => setIngredientText(e.target.value)} placeholder={t('reco.ingredients_ph')} rows={2}/><label htmlFor="allergies">{t('reco.allergies')}</label><input id="allergies" value={allergyText} onChange={(e) => setAllergyText(e.target.value)} placeholder={t('reco.allergies_ph')}/><RecipeFilters value={filters} onChange={setFilters} cuisines={cuisines.data ?? []} cuisinesLoading={cuisines.isPending} cuisinesError={cuisines.isError}/><button className="primary-button" type="submit" disabled={query.isPending}><Search size={16}/>{query.isPending ? t('reco.finding') : t('reco.find')}</button></form>
    {query.isError && <p className="recipe-error" role="alert">{formatRecipeError(query.error, t)}</p>}
    {query.isSuccess && <section className="recommendation-results"><div className="results-heading"><h2 className="serif">{t('reco.results')}</h2><p>{query.data.semantic_available ? t('reco.semantic') : t('reco.nosemantic')}</p></div>{query.data.warnings.map((warning) => <p className="notice" key={warning}>{warning}</p>)}<RecipeList items={query.data.recommendations} have={confirmedIngredients} exclude={allergies}/></section>}
    <RecipeGenerationForm ingredients={confirmedIngredients} allergies={allergies} cuisines={cuisines.data ?? []} cuisinesLoading={cuisines.isPending} cuisinesError={cuisines.isError}/>
  </main>
}
