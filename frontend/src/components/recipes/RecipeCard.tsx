import { Link } from 'react-router-dom'
import { ArrowRight, Clock3 } from 'lucide-react'
import type { Recommendation } from '../../types/recipe'
import IngredientCoverage from './IngredientCoverage'
import MissingIngredients from './MissingIngredients'

export default function RecipeCard({ item }: { item: Recommendation }) {
  return <article className="recipe-card"><div className="recipe-card-meta"><span>{item.cuisine ?? 'Recipe'}{item.preparation_time !== null ? ` · ${item.preparation_time} min prep` : ''}</span><span className="recipe-score"><Clock3 size={14}/>{item.preparation_time ?? '—'} min</span></div><h3>{item.recipe_name}</h3><IngredientCoverage percentage={item.ingredient_coverage} matched={item.matched_ingredients} totalRequired={item.total_required_ingredients}/><MissingIngredients missing={item.missing_ingredients} optional={item.optional_missing_ingredients}/><p className="recipe-reason">{item.recommendation_reason}</p><Link className="recipe-link" to={`/recipes/${item.recipe_id}`}>Recipe details <ArrowRight size={15}/></Link></article>
}
