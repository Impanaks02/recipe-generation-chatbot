import type { RecipeFilters as Values } from '../../types/recipe'
import { useI18n } from '../../i18n'

const dietaryChoices = ['vegetarian', 'vegan', 'gluten_free', 'dairy_free', 'egg_free', 'high_protein', 'low_carb']
type Props = {
  value: Values
  onChange: (next: Values) => void
  cuisines: string[]
  cuisinesLoading: boolean
  cuisinesError: boolean
}
export default function RecipeFilters({ value, onChange, cuisines, cuisinesLoading, cuisinesError }: Props) {
  const { t, label } = useI18n()
  const toggle = (tag: string) => onChange({ ...value, dietary_preferences: value.dietary_preferences.includes(tag) ? value.dietary_preferences.filter((item) => item !== tag) : [...value.dietary_preferences, tag] })
  const selectedUnavailable = value.cuisine_preference && !cuisines.some((cuisine) => cuisine.toLocaleLowerCase() === value.cuisine_preference.toLocaleLowerCase())
  return <fieldset className="recipe-filters"><legend>{t('filt.prefs')}</legend><div className="dietary-choices">{dietaryChoices.map((tag) => <label key={tag}><input type="checkbox" checked={value.dietary_preferences.includes(tag)} onChange={() => toggle(tag)}/>{label('diet', tag)}</label>)}</div><div className="filter-fields"><label>{t('filt.cuisine')}<select aria-label={t('filt.cuisine')} value={value.cuisine_preference} onChange={(e) => onChange({ ...value, cuisine_preference: e.target.value })}><option value="">{t('filt.anycuisine')}</option>{selectedUnavailable && <option value={value.cuisine_preference}>{label('cuisine', value.cuisine_preference)} {t('filt.unavailable')}</option>}{cuisines.map((cuisine) => <option key={cuisine} value={cuisine}>{label('cuisine', cuisine)}</option>)}</select>{cuisinesLoading && <small>{t('filt.loading')}</small>}{cuisinesError && <small role="status">{t('filt.cuisine_err')}</small>}{!cuisinesLoading && !cuisinesError && cuisines.length === 0 && <small>{t('filt.cuisine_none')}</small>}</label><label>{t('filt.meal')}<input value={value.meal_type_preference} onChange={(e) => onChange({ ...value, meal_type_preference: e.target.value })} placeholder={t('filt.anymeal')}/></label><label>{t('filt.maxprep')}<input type="number" min="1" max="1440" value={value.max_preparation_time} onChange={(e) => onChange({ ...value, max_preparation_time: e.target.value })} placeholder={t('filt.any')}/></label></div></fieldset>
}
