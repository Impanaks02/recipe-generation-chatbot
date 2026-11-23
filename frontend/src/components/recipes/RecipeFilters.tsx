import type { RecipeFilters as Values } from '../../types/recipe'

const dietaryChoices = [
  ['vegetarian', 'Vegetarian'], ['vegan', 'Vegan'], ['gluten_free', 'Gluten-free'],
  ['dairy_free', 'Dairy-free'], ['egg_free', 'Egg-free'], ['high_protein', 'High-protein'], ['low_carb', 'Low-carb'],
]
type Props = {
  value: Values
  onChange: (next: Values) => void
  cuisines: string[]
  cuisinesLoading: boolean
  cuisinesError: boolean
}
export default function RecipeFilters({ value, onChange, cuisines, cuisinesLoading, cuisinesError }: Props) {
  const toggle = (tag: string) => onChange({ ...value, dietary_preferences: value.dietary_preferences.includes(tag) ? value.dietary_preferences.filter((item) => item !== tag) : [...value.dietary_preferences, tag] })
  const selectedUnavailable = value.cuisine_preference && !cuisines.some((cuisine) => cuisine.toLocaleLowerCase() === value.cuisine_preference.toLocaleLowerCase())
  return <fieldset className="recipe-filters"><legend>Recipe preferences</legend><div className="dietary-choices">{dietaryChoices.map(([tag, label]) => <label key={tag}><input type="checkbox" checked={value.dietary_preferences.includes(tag)} onChange={() => toggle(tag)}/>{label}</label>)}</div><div className="filter-fields"><label>Cuisine<select aria-label="Cuisine" value={value.cuisine_preference} onChange={(e) => onChange({ ...value, cuisine_preference: e.target.value })}><option value="">Any cuisine</option>{selectedUnavailable && <option value={value.cuisine_preference}>{value.cuisine_preference} (unavailable)</option>}{cuisines.map((cuisine) => <option key={cuisine} value={cuisine}>{cuisine}</option>)}</select>{cuisinesLoading && <small>Loading available cuisines…</small>}{cuisinesError && <small role="status">Cuisine choices are unavailable. You can still search Any cuisine.</small>}{!cuisinesLoading && !cuisinesError && cuisines.length === 0 && <small>No cuisine labels are available yet. Any cuisine will search all recipes.</small>}</label><label>Meal type<input value={value.meal_type_preference} onChange={(e) => onChange({ ...value, meal_type_preference: e.target.value })} placeholder="Any meal"/></label><label>Max prep time (min)<input type="number" min="1" max="1440" value={value.max_preparation_time} onChange={(e) => onChange({ ...value, max_preparation_time: e.target.value })} placeholder="Any"/></label></div></fieldset>
}
