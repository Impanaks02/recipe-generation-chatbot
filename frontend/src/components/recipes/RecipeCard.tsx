import { Link } from 'react-router-dom'
import { ArrowRight, Clock3 } from 'lucide-react'
import type { Recommendation } from '../../types/recipe'
import IngredientCoverage from './IngredientCoverage'
import MissingIngredients from './MissingIngredients'
import DishImage from '../DishImage'
import { useI18n } from '../../i18n'
import { useIngredientName } from '../../i18n/useIngredientName'

export default function RecipeCard({ item, have, exclude }: { item: Recommendation; have?: string[]; exclude?: string[] }) {
  const { t, label } = useI18n()
  const ing = useIngredientName()
  const reason = t('card.reason', { has: item.matched_ingredients.map(ing).join(', ') || t('card.none_provided'), needs: item.missing_ingredients.map(ing).join(', ') || t('card.no_other') })
  return <article className="recipe-card"><Link to={`/recipes/${item.recipe_id}`} tabIndex={-1} aria-hidden="true"><DishImage src={item.image_url} name={item.recipe_name}/></Link><div className="recipe-card-meta"><span>{item.cuisine ? label('cuisine', item.cuisine) : t('card.recipe')}{item.preparation_time !== null ? ` · ${t('card.prep', { n: item.preparation_time })}` : ''}</span><span className="recipe-score"><Clock3 size={14}/>{item.preparation_time !== null ? t('gen.minutes', { n: item.preparation_time }) : '—'}</span></div><h3>{item.recipe_name}</h3><IngredientCoverage percentage={item.ingredient_coverage} matched={item.matched_ingredients} totalRequired={item.total_required_ingredients}/><MissingIngredients missing={item.missing_ingredients} optional={item.optional_missing_ingredients} have={have} exclude={exclude}/><p className="recipe-reason">{reason}</p><Link className="recipe-link" to={`/recipes/${item.recipe_id}`}>{t('card.details')} <ArrowRight size={15}/></Link></article>
}
