import type { Detection, Prediction } from '../services/ingredientService'

type Props = { detection: Detection; predictions: Prediction[]; setPredictions: (items: Prediction[]) => void }
export default function IngredientDetectionResult({ detection, predictions, setPredictions }: Props) {
  return <section className="detection-results" aria-label="Detected ingredients">
    <h3>What we spotted</h3>
    {detection.warnings.length > 0 && <p className="notice">{detection.warnings.join(' ')}</p>}
    {predictions.length === 0 ? <p>No ingredient predictions were returned. Add ingredients below if you can identify them.</p> : <ul>{predictions.map((item, i) => <li key={`${item.source}-${i}`}>
      <span>{item.canonical_name ?? item.original_name}{item.unresolved && <small> Needs review</small>}</span>
      <button type="button" aria-label={`Remove ${item.original_name}`} onClick={() => setPredictions(predictions.filter((_, index) => index !== i))}>Remove</button>
    </li>)}</ul>}
  </section>
}
