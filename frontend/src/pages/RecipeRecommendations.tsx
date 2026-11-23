import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { ArrowLeft, Search } from 'lucide-react'
import RecipeFilters from '../components/recipes/RecipeFilters'
import RecipeList from '../components/recipes/RecipeList'
import { formatRecipeError, getCuisines, recommendRecipes } from '../services/recipeService'
import type { RecipeFilters as FilterValues } from '../types/recipe'
import RecipeGenerationForm from '../components/recipes/RecipeGenerationForm'

const initial: FilterValues = { dietary_preferences: [], cuisine_preference: '', meal_type_preference: '', max_preparation_time: '' }
export default function RecipeRecommendations() {
  const [ingredientText, setIngredientText] = useState('')
  const [allergyText, setAllergyText] = useState('')
  const [filters, setFilters] = useState(initial)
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
  return <main className="recipes-page"><header className="recipes-top"><Link to="/" className="back-link"><ArrowLeft size={16}/> Pantry to plate</Link><span>RECIPE FINDER</span></header><section className="recipes-heading"><p className="eyebrow">A GOOD PLACE TO BEGIN</p><h1 className="serif">What can you make<br/><em>with what you have?</em></h1><p>Enter ingredients you’ve confirmed. Required dietary restrictions filter recipes before they’re ranked.</p></section><form className="recommend-form" onSubmit={submit}><label htmlFor="available-ingredients">Your confirmed ingredients</label><textarea id="available-ingredients" required value={ingredientText} onChange={(e) => setIngredientText(e.target.value)} placeholder="tomato, onion, potato" rows={2}/><label htmlFor="allergies">Allergies to exclude</label><input id="allergies" value={allergyText} onChange={(e) => setAllergyText(e.target.value)} placeholder="e.g. peanuts, milk"/><RecipeFilters value={filters} onChange={setFilters} cuisines={cuisines.data ?? []} cuisinesLoading={cuisines.isPending} cuisinesError={cuisines.isError}/><button className="primary-button" type="submit" disabled={query.isPending}><Search size={16}/>{query.isPending ? 'Finding recipes…' : 'Find recipes'}</button></form>
    {query.isError && <p className="recipe-error" role="alert">{formatRecipeError(query.error)}</p>}
    {query.isSuccess && <section className="recommendation-results"><div className="results-heading"><h2 className="serif">A few ideas to start with</h2><p>{query.data.semantic_available ? 'Ingredient fit and semantic similarity informed the ranking.' : 'Ranked by ingredient fit and available preferences; semantic vectors are unavailable.'}</p></div>{query.data.warnings.map((warning) => <p className="notice" key={warning}>{warning}</p>)}<RecipeList items={query.data.recommendations}/></section>}
    <RecipeGenerationForm ingredients={confirmedIngredients} allergies={allergies} cuisines={cuisines.data ?? []} cuisinesLoading={cuisines.isPending} cuisinesError={cuisines.isError}/>
  </main>
}
