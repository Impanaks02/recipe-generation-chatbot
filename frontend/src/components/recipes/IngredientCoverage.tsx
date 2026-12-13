import { useI18n } from '../../i18n'
import { useIngredientName } from '../../i18n/useIngredientName'

type Props = { percentage: number; matched: string[]; totalRequired: number }
export default function IngredientCoverage({ percentage, matched, totalRequired }: Props) {
  const { t } = useI18n()
  const ing = useIngredientName()
  return <div className="recipe-coverage"><div className="coverage-label"><span>{t('cov.match')}</span><strong>{Math.round(percentage)}%</strong></div><progress max="100" value={percentage} aria-label={t('cov.match_aria', { percent: Math.round(percentage) })} /><small>{t('cov.onhand', { matched: matched.length, total: totalRequired })}{matched.length ? `: ${matched.map(ing).join(', ')}` : ''}</small></div>
}
