import { useState } from 'react'
import type { Ingredient, Prediction } from '../services/ingredientService'
import { useI18n } from '../i18n'
import { useIngredientName } from '../i18n/useIngredientName'

type Props = { ingredients: Ingredient[]; predictions: Prediction[]; onConfirm: (ids: number[]) => void; busy: boolean }
export default function IngredientConfirmation({ ingredients, predictions, onConfirm, busy }: Props) {
  const { t } = useI18n()
  const ing = useIngredientName()
  const [manualIds, setManualIds] = useState<number[]>([])
  const [excludedIds, setExcludedIds] = useState<number[]>([])
  const [overrides, setOverrides] = useState<Record<number, number>>({})
  const [manualId, setManualId] = useState('')
  const detectedIds = predictions.map((p, index) => {
    const matched = ingredients.find((i) => i.id === p.ingredient_id || i.canonical_name.toLowerCase() === p.canonical_name?.toLowerCase())?.id
    return matched === undefined ? undefined : (overrides[index] ?? matched)
  }).filter((id): id is number => id !== undefined && !excludedIds.includes(id))
  const ids = [...new Set([...detectedIds, ...manualIds])]
  return <div className="confirmation-box">
    <label htmlFor="manual-ingredient">{t('conf.add')}</label>
    <div className="ingredient-add"><select id="manual-ingredient" value={manualId} onChange={(e) => setManualId(e.target.value)}><option value="">{t('conf.choose')}</option>{ingredients.map((item) => <option key={item.id} value={item.id}>{ing(item.canonical_name)}</option>)}</select><button type="button" disabled={!manualId} onClick={() => { const id = Number(manualId); setExcludedIds((current) => current.filter((value) => value !== id)); setManualIds((current) => current.includes(id) ? current : [...current, id]); setManualId('') }}>{t('conf.add_btn')}</button></div>
    <div className="confirmed-list">{ids.map((id) => { const item = ingredients.find((i) => i.id === id)!; const predictionIndex = predictions.findIndex((p, index) => (overrides[index] ?? (ingredients.find((i) => i.id === p.ingredient_id || i.canonical_name.toLowerCase() === p.canonical_name?.toLowerCase())?.id)) === id); return <label key={id} className="confirmed-item"><select aria-label={t('conf.edit_aria', { name: ing(item.canonical_name) })} value={id} onChange={(e) => { const replacement = Number(e.target.value); if (predictionIndex >= 0) setOverrides((current) => ({ ...current, [predictionIndex]: replacement })); else setManualIds((current) => [...new Set(current.map((value) => value === id ? replacement : value))]) }}>{ingredients.map((option) => <option key={option.id} value={option.id}>{ing(option.canonical_name)}</option>)}</select><button type="button" title={t('conf.remove_title', { name: ing(item.canonical_name) })} onClick={() => { setManualIds(manualIds.filter((value) => value !== id)); setExcludedIds((current) => current.includes(id) ? current : [...current, id]) }}>×</button></label> })}</div>
    <button className="upload-button" disabled={busy} onClick={() => onConfirm(ids)}>{t('conf.confirm')}</button>
  </div>
}
