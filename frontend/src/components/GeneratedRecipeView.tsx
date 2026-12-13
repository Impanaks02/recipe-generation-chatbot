import type { GeneratedRecipe } from '../types/generatedRecipe'
import { useI18n } from '../i18n'

const STATUS = { available: 'gen.had', missing: 'gen.needed', unknown: 'gen.unverified' } as const

export default function GeneratedRecipeView({ recipe }: { recipe: GeneratedRecipe }) {
  const { t, label } = useI18n()
  return (
    <article className="generated-recipe-card">
      <p className="eyebrow">{recipe.cuisine ? label('cuisine', recipe.cuisine) : t('gen.cuisine_unspecified')} · {t('gen.minutes', { n: recipe.total_time })} · {t('gen.serves', { n: recipe.servings })} · {label('diff', recipe.difficulty)}</p>
      <h2 className="serif">{recipe.recipe_name}</h2>
      <p>{recipe.description}</p>
      <h4>{t('gen.ingredients')}</h4>
      <ul>{recipe.ingredients.map((item, i) => <li key={`${item.name}-${i}`}><strong>{t(STATUS[item.status] ?? 'gen.unverified')}:</strong> {item.quantity ?? ''} {item.unit ?? ''} {item.display_name ?? item.name}{item.optional ? ` ${t('gen.optional')}` : ''}</li>)}</ul>
      <h4>{t('gen.method')}</h4>
      <ol>{recipe.instructions.map((s) => <li key={s.step}><strong>{s.title}.</strong> {s.description}</li>)}</ol>
      {recipe.substitutions.length > 0 && <><h4>{t('gen.substitutions')}</h4><ul>{recipe.substitutions.map((s) => <li key={s}>{s}</li>)}</ul></>}
      {recipe.cooking_tips.length > 0 && <><h4>{t('gen.tips')}</h4><ul>{recipe.cooking_tips.map((s) => <li key={s}>{s}</li>)}</ul></>}
    </article>
  )
}
