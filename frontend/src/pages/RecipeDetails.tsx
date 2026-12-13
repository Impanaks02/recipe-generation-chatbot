import DishImage from '../components/DishImage'
import { useQuery } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, Clock3 } from 'lucide-react'
import { formatRecipeError, getRecipe } from '../services/recipeService'
import FavoriteButton from '../components/FavoriteButton'
import { useI18n } from '../i18n'

export default function RecipeDetails() {
  const { recipeId = '' } = useParams()
  const { t, lang, label } = useI18n()
  const query = useQuery({ queryKey: ['recipe', recipeId, lang], queryFn: () => getRecipe(recipeId), enabled: Boolean(recipeId) })
  if (query.isPending) return <main className="recipe-detail-state">{t('history.loading_one')}</main>
  if (query.isError || !query.data) return <main className="recipe-detail-state"><p role="alert">{formatRecipeError(query.error, t)}</p><Link to="/recipes">{t('detail.back_reco')}</Link></main>
  const recipe = query.data
  return <main className="recipe-detail-page"><Link to="/recipes" className="back-link"><ArrowLeft size={16}/> {t('detail.back')}</Link><p className="eyebrow">{recipe.cuisine ? label('cuisine', recipe.cuisine) : t('detail.recipe')}{recipe.meal_type ? ` · ${label('meal', recipe.meal_type)}` : ''}</p><h1 className="serif">{recipe.name}</h1><DishImage src={recipe.image_url} name={recipe.name} size="hero" /><FavoriteButton recipeId={recipe.id} /><p className="recipe-description">{recipe.description}</p><div className="detail-meta"><span><Clock3 size={15}/> {t('detail.prep', { n: recipe.preparation_time ?? '—' })}</span><span>{t('detail.cook', { n: recipe.cooking_time ?? '—' })}</span><span>{recipe.servings ? t('detail.servings', { n: recipe.servings }) : ''}</span>{Object.entries(recipe.dietary_tags).filter(([, value]) => value === true).map(([tag]) => <span className="dietary-tag" key={tag}>{label('diet', tag)}</span>)}</div><div className="recipe-detail-columns"><section><h2>{t('gen.ingredients')}</h2><ul className="recipe-ingredients">{recipe.ingredients.map((item) => <li key={item.ingredient_id}><span>{item.quantity ?? ''} {item.unit ?? ''} {item.ingredient_name}{item.is_optional ? ` ${t('gen.optional')}` : ''}</span>{item.preparation_note && <small>{item.preparation_note}</small>}</li>)}</ul>{recipe.unmatched_ingredients.length > 0 && <p className="notice">{t('detail.pending')} {recipe.unmatched_ingredients.map((item) => item.original_description).join('; ')}</p>}</section><section><h2>{t('gen.method')}</h2><ol className="recipe-steps">{recipe.steps.map((step) => <li key={step.step_number}>{step.instruction}</li>)}</ol></section></div>{recipe.source && <p className="recipe-source">{t('detail.source')} {recipe.source}{recipe.source_url ? <> · <a href={recipe.source_url} target="_blank" rel="noreferrer">{t('detail.source_details')}</a></> : ''}</p>}</main>
}
