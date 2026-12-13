import { useState } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import TLink from '../TLink'
import { useI18n } from '../../i18n'
import { useCurrentUser } from '../../services/authService'
import { generateRecipe, refineRecipe } from '../../services/recipeGenerationService'
import { formatRecipeError } from '../../services/recipeService'
import type { GeneratedRecipe, GenerationRequest } from '../../types/generatedRecipe'

type Props = { ingredients: string[]; allergies: string[]; cuisines: string[]; cuisinesLoading: boolean; cuisinesError: boolean }
export default function RecipeGenerationForm({ ingredients, allergies, cuisines, cuisinesLoading, cuisinesError }: Props) {
  const { t, label } = useI18n()
  const [cuisine, setCuisine] = useState('')
  const [diets, setDiets] = useState<string[]>([])
  const [prep, setPrep] = useState('')
  const [cook, setCook] = useState('')
  const [difficulty, setDifficulty] = useState<'easy' | 'medium' | 'hard'>('easy')
  const [servings, setServings] = useState(2)
  const [instructions, setInstructions] = useState('')
  const [recipe, setRecipe] = useState<GeneratedRecipe | null>(null)
  const { user } = useCurrentUser()
  const client = useQueryClient()
  const onGenerated = (value: GeneratedRecipe) => { setRecipe(value); void client.invalidateQueries({ queryKey: ['history'] }) }
  const [refinement, setRefinement] = useState('')
  const generation = useMutation({ mutationFn: generateRecipe, onSuccess: onGenerated })
  const refine = useMutation({ mutationFn: ({ id, text }: { id: string; text: string }) => refineRecipe(id, text), onSuccess: onGenerated })
  const toggle = (value: string) => setDiets((current) => current.includes(value) ? current.filter((item) => item !== value) : [...current, value])
  const submit = (event: React.FormEvent) => {
    event.preventDefault()
    const payload: GenerationRequest = { ingredients, cuisine: cuisine || undefined, dietary_preferences: diets, allergies,
      max_preparation_time: prep ? Number(prep) : undefined, max_cooking_time: cook ? Number(cook) : undefined,
      difficulty, servings, additional_instructions: instructions || undefined }
    generation.mutate(payload)
  }
  const error = generation.error ?? refine.error
  return <section className="generated-recipe-panel">
    <h2 className="serif">{t('genform.title')}</h2><p>{t('genform.sub')}</p>
    <form className="recommend-form" onSubmit={submit}>
      <label>{t('filt.cuisine')}<select value={cuisine} onChange={(event) => setCuisine(event.target.value)}><option value="">{t('filt.anycuisine')}</option>{cuisines.map((value) => <option key={value} value={value}>{label('cuisine', value)}</option>)}</select>{cuisinesLoading && <small>{t('filt.loading')}</small>}{cuisinesError && <small role="status">{t('genform.cuisine_err')}</small>}{!cuisinesLoading && !cuisinesError && cuisines.length === 0 && <small>{t('genform.cuisine_none')}</small>}</label>
      <fieldset><legend>{t('genform.diets')}</legend>{['vegetarian', 'vegan', 'gluten_free', 'dairy_free', 'egg_free'].map((value) => <label key={value}><input type="checkbox" checked={diets.includes(value)} onChange={() => toggle(value)}/>{label('diet', value)}</label>)}</fieldset>
      <div className="filter-fields"><label>{t('genform.maxprep')}<input type="number" min="1" max="1440" value={prep} onChange={(event) => setPrep(event.target.value)}/></label><label>{t('genform.maxcook')}<input type="number" min="1" max="1440" value={cook} onChange={(event) => setCook(event.target.value)}/></label><label>{t('genform.difficulty')}<select value={difficulty} onChange={(event) => setDifficulty(event.target.value as typeof difficulty)}>{(['easy', 'medium', 'hard'] as const).map((value) => <option key={value} value={value}>{label('diff', value)}</option>)}</select></label><label>{t('genform.servings')}<input type="number" min="1" max="20" value={servings} onChange={(event) => setServings(Number(event.target.value))}/></label></div>
      <label>{t('genform.extra')}<textarea value={instructions} onChange={(event) => setInstructions(event.target.value)} maxLength={1000} rows={2} placeholder={t('genform.extra_ph')}/></label>
      <button className="primary-button" aria-busy={generation.isPending} disabled={generation.isPending || ingredients.length === 0}>{generation.isPending ? t('genform.generating') : t('genform.generate')}</button>
    </form>
    {generation.isPending && <p role="status" aria-live="polite">{t('genform.wait')}</p>}
    {error && <p className="recipe-error" role="alert">{formatRecipeError(error, t)}</p>}
    {recipe && <article className="generated-recipe-card"><p className="eyebrow">{recipe.cuisine ? label('cuisine', recipe.cuisine) : t('gen.cuisine_unspecified')} · {t('gen.minutes', { n: recipe.total_time })} · {t('gen.serves', { n: recipe.servings })}</p><h3>{recipe.recipe_name}</h3><p>{recipe.description}</p>
      <p className="muted">{user ? <TLink i18nKey="genform.saved" linkKey="genform.history_link" to="/history" /> : <TLink i18nKey="genform.signin_keep" linkKey="genform.signin_link" to="/login" />}</p>
      <p>{recipe.generation_metadata.used_rag ? t('genform.refs_db', { n: recipe.retrieved_recipe_ids.length }) : t('genform.refs_none')}</p>
      <h4>{t('gen.ingredients')}</h4><ul>{recipe.ingredients.map((item, index) => <li key={`${item.name}-${index}`}><strong>{item.status === 'available' ? t('gen.available') : item.status === 'missing' ? t('gen.missing') : t('gen.unverified')}:</strong> {item.quantity ?? ''} {item.unit ?? ''} {item.display_name ?? item.name}{item.optional ? ` ${t('gen.optional')}` : ''}</li>)}</ul>
      <h4>{t('gen.method')}</h4><ol>{recipe.instructions.map((step) => <li key={step.step}><strong>{step.title}.</strong> {step.description}</li>)}</ol>
      <form onSubmit={(event) => { event.preventDefault(); if (refinement.trim()) refine.mutate({ id: recipe.generation_id, text: refinement.trim() }) }}><label>{t('genform.refine')}<input value={refinement} onChange={(event) => setRefinement(event.target.value)} maxLength={1000} placeholder={t('genform.refine_ph')}/></label><button disabled={refine.isPending || !refinement.trim()}>{refine.isPending ? t('genform.refining') : t('genform.refine_btn')}</button></form>
    </article>}
  </section>
}
