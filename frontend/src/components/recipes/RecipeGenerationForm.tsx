import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { generateRecipe, refineRecipe } from '../../services/recipeGenerationService'
import { formatRecipeError } from '../../services/recipeService'
import type { GeneratedRecipe, GenerationRequest } from '../../types/generatedRecipe'

type Props = { ingredients: string[]; allergies: string[]; cuisines: string[]; cuisinesLoading: boolean; cuisinesError: boolean }
export default function RecipeGenerationForm({ ingredients, allergies, cuisines, cuisinesLoading, cuisinesError }: Props) {
  const [cuisine, setCuisine] = useState('')
  const [diets, setDiets] = useState<string[]>([])
  const [prep, setPrep] = useState('')
  const [cook, setCook] = useState('')
  const [difficulty, setDifficulty] = useState<'easy' | 'medium' | 'hard'>('easy')
  const [servings, setServings] = useState(2)
  const [instructions, setInstructions] = useState('')
  const [recipe, setRecipe] = useState<GeneratedRecipe | null>(null)
  const [refinement, setRefinement] = useState('')
  const generation = useMutation({ mutationFn: generateRecipe, onSuccess: setRecipe })
  const refine = useMutation({ mutationFn: ({ id, text }: { id: string; text: string }) => refineRecipe(id, text), onSuccess: setRecipe })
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
    <h2 className="serif">Generate with AI</h2><p>Uses your confirmed ingredients and saved recipe references when available.</p>
    <form className="recommend-form" onSubmit={submit}>
      <label>Cuisine<select value={cuisine} onChange={(event) => setCuisine(event.target.value)}><option value="">Any cuisine</option>{cuisines.map((value) => <option key={value} value={value}>{value}</option>)}</select>{cuisinesLoading && <small>Loading available cuisines…</small>}{cuisinesError && <small role="status">Cuisine choices are unavailable. Any cuisine remains available.</small>}{!cuisinesLoading && !cuisinesError && cuisines.length === 0 && <small>No cuisine labels are available yet.</small>}</label>
      <fieldset><legend>Dietary restrictions</legend>{['vegetarian', 'vegan', 'gluten_free', 'dairy_free', 'egg_free'].map((value) => <label key={value}><input type="checkbox" checked={diets.includes(value)} onChange={() => toggle(value)}/>{value.replace('_', ' ')}</label>)}</fieldset>
      <div className="filter-fields"><label>Max prep (min)<input type="number" min="1" max="1440" value={prep} onChange={(event) => setPrep(event.target.value)}/></label><label>Max cook (min)<input type="number" min="1" max="1440" value={cook} onChange={(event) => setCook(event.target.value)}/></label><label>Difficulty<select value={difficulty} onChange={(event) => setDifficulty(event.target.value as typeof difficulty)}><option>easy</option><option>medium</option><option>hard</option></select></label><label>Servings<input type="number" min="1" max="20" value={servings} onChange={(event) => setServings(Number(event.target.value))}/></label></div>
      <label>Additional instructions<textarea value={instructions} onChange={(event) => setInstructions(event.target.value)} maxLength={1000} rows={2} placeholder="Make it spicy"/></label>
      <button className="primary-button" aria-busy={generation.isPending} disabled={generation.isPending || ingredients.length === 0}>{generation.isPending ? 'Generating…' : 'Generate recipe'}</button>
    </form>
    {generation.isPending && <p role="status" aria-live="polite">Generating your recipe. This may take up to two minutes.</p>}
    {error && <p className="recipe-error" role="alert">{formatRecipeError(error)}</p>}
    {recipe && <article className="generated-recipe-card"><p className="eyebrow">{recipe.cuisine ?? 'Cuisine unspecified'} · {recipe.total_time} min · Serves {recipe.servings}</p><h3>{recipe.recipe_name}</h3><p>{recipe.description}</p>
      <p>References: {recipe.generation_metadata.used_rag ? `${recipe.retrieved_recipe_ids.length} database recipes` : 'No matching database references; generated without RAG.'}</p>
      <h4>Ingredients</h4><ul>{recipe.ingredients.map((item, index) => <li key={`${item.name}-${index}`}><strong>{item.status === 'available' ? 'Available' : item.status === 'missing' ? 'Missing' : 'Unverified'}:</strong> {item.quantity ?? ''} {item.unit ?? ''} {item.name}{item.optional ? ' (optional)' : ''}</li>)}</ul>
      <h4>Method</h4><ol>{recipe.instructions.map((step) => <li key={step.step}><strong>{step.title}.</strong> {step.description}</li>)}</ol>
      <form onSubmit={(event) => { event.preventDefault(); if (refinement.trim()) refine.mutate({ id: recipe.generation_id, text: refinement.trim() }) }}><label>Refine this recipe<input value={refinement} onChange={(event) => setRefinement(event.target.value)} maxLength={1000} placeholder="Make it less spicy"/></label><button disabled={refine.isPending || !refinement.trim()}>{refine.isPending ? 'Refining…' : 'Refine'}</button></form>
    </article>}
  </section>
}
