type Props = { percentage: number; matched: string[]; totalRequired: number }
export default function IngredientCoverage({ percentage, matched, totalRequired }: Props) {
  return <div className="recipe-coverage"><div className="coverage-label"><span>Ingredient match</span><strong>{Math.round(percentage)}%</strong></div><progress max="100" value={percentage} aria-label={`Ingredient match ${Math.round(percentage)} percent`} /><small>{matched.length} of {totalRequired} required ingredients on hand{matched.length ? `: ${matched.join(', ')}` : ''}</small></div>
}
