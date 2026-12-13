import type { Detection, Prediction } from '../services/ingredientService'
import { useI18n } from '../i18n'
import { useIngredientName } from '../i18n/useIngredientName'

type Props = { detection: Detection; predictions: Prediction[]; setPredictions: (items: Prediction[]) => void }
export default function IngredientDetectionResult({ detection, predictions, setPredictions }: Props) {
  const { t } = useI18n()
  const ing = useIngredientName()
  return <section className="detection-results" aria-label={t('det.aria')}>
    <h3>{t('det.title')}</h3>
    {detection.warnings.length > 0 && <p className="notice">{detection.warnings.join(' ')}</p>}
    {predictions.length === 0 ? <p>{t('det.none')}</p> : <ul>{predictions.map((item, i) => <li key={`${item.source}-${i}`}>
      <span>{item.canonical_name ? ing(item.canonical_name) : item.original_name}{(item.count ?? 1) > 1 && <small className="detect-count"> ×{item.count}</small>}{item.unresolved && <small> {t('det.review')}</small>}</span>
      <button type="button" aria-label={t('det.remove_aria', { name: item.original_name })} onClick={() => setPredictions(predictions.filter((_, index) => index !== i))}>{t('det.remove')}</button>
    </li>)}</ul>}
  </section>
}
