import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Clock3 } from 'lucide-react'
import { formatRecipeError, getRecipe } from '../services/recipeService'

export default function RecipeDetails() {
  const { recipeId = '' } = useParams()
  const query = useQuery({ queryKey: ['recipe', recipeId], queryFn: () => getRecipe(recipeId), enabled: Boolean(recipeId) })
  if (query.isPending) return <main className="recipe-detail-state">Loading recipe…</main>
  if (query.isError || !query.data) return <main className="recipe-detail-state"><p role="alert">{formatRecipeError(query.error)}</p><Link to="/recipes">Back to recommendations</Link></main>
  const recipe = query.data
  return <main className="recipe-detail-page"><Link to="/recipes" className="back-link"><ArrowLeft size={16}/> Recommendations</Link><p className="eyebrow">{recipe.cuisine ?? 'RECIPE'}{recipe.meal_type ? ` · ${recipe.meal_type}` : ''}</p><h1 className="serif">{recipe.name}</h1><p className="recipe-description">{recipe.description}</p><div className="detail-meta"><span><Clock3 size={15}/> Prep {recipe.preparation_time ?? '—'} min</span><span>Cook {recipe.cooking_time ?? '—'} min</span><span>{recipe.servings ? `${recipe.servings} servings` : ''}</span>{Object.entries(recipe.dietary_tags).filter(([, value]) => value === true).map(([tag]) => <span className="dietary-tag" key={tag}>{tag.replace(/_/g, ' ')}</span>)}</div><div className="recipe-detail-columns"><section><h2>Ingredients</h2><ul className="recipe-ingredients">{recipe.ingredients.map((item) => <li key={item.ingredient_id}><span>{item.quantity ?? ''} {item.unit ?? ''} {item.ingredient_name}{item.is_optional ? ' (optional)' : ''}</span>{item.preparation_note && <small>{item.preparation_note}</small>}</li>)}</ul>{recipe.unmatched_ingredients.length > 0 && <p className="notice">Some imported ingredient names are pending review: {recipe.unmatched_ingredients.map((item) => item.original_description).join('; ')}</p>}</section><section><h2>Method</h2><ol className="recipe-steps">{recipe.steps.map((step) => <li key={step.step_number}>{step.instruction}</li>)}</ol></section></div>{recipe.source && <p className="recipe-source">Source: {recipe.source}{recipe.source_url ? <> · <a href={recipe.source_url} target="_blank" rel="noreferrer">Source details</a></> : ''}</p>}</main>
}
