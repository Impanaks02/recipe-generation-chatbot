import type { Recommendation } from '../../types/recipe'
import RecipeCard from './RecipeCard'

export default function RecipeList({ items, have, exclude }: { items: Recommendation[]; have?: string[]; exclude?: string[] }) {
  if (!items.length) return <div className="recipe-empty"><h3>No matches yet</h3><p>Try adding another confirmed ingredient or broadening your filters.</p></div>
  return <div className="recipe-grid">{items.map((item) => <RecipeCard key={item.recipe_id} item={item} have={have} exclude={exclude}/>)}</div>
}
