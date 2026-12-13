import { useQuery } from '@tanstack/react-query'
import { describeRatio, getSubstitutions } from '../../services/substitutionService'
import { useI18n } from '../../i18n'
import { useIngredientName } from '../../i18n/useIngredientName'

type Props = { missing: string[]; optional: string[]; have?: string[]; exclude?: string[] }

export default function MissingIngredients({ missing, optional, have = [], exclude = [] }: Props) {
  const { t, lang } = useI18n()
  const ing = useIngredientName()
  const subs = useQuery({
    queryKey: ['substitutions', missing, have, exclude, lang],
    queryFn: () => getSubstitutions(missing, have, exclude),
    enabled: missing.length > 0,
    staleTime: 10 * 60_000,
    retry: false, // hints are a bonus: fail quietly
  })
  const hints = missing.flatMap((name) => {
    const best = subs.data?.substitutions[name]?.[0]
    return best ? [{ name, best }] : []
  })
  const blends = missing.flatMap((name) => (subs.data?.diy_blends[name] ? [{ name, blend: subs.data.diy_blends[name] }] : []))
  return (
    <div className="recipe-missing">
      <span><b>{t('miss.still')}</b> {missing.length ? missing.map(ing).join(', ') : t('miss.nothing')}</span>
      {optional.length > 0 && <small>{t('miss.optional')} {optional.map(ing).join(', ')}</small>}
      {hints.length > 0 && (
        <ul className="substitution-hints" aria-label={t('miss.subs')}>
          {hints.map(({ name, best }) => (
            <li key={name} title={best.notes ?? undefined}>
              <b>{ing(name)}</b> → {best.name}{best.ratio !== null && <> ({describeRatio(best.ratio, t)})</>}
              {best.available && <span className="have-badge">{t('miss.have')}</span>}
            </li>
          ))}
        </ul>
      )}
      {blends.map(({ name, blend }) => (
        <details key={name} className="diy-blend">
          <summary>{t('miss.make', { name: ing(name) })} <span className="have-badge">{t('miss.youhave', { have: blend.available_count, total: blend.components.length })}</span></summary>
          <ul>
            {blend.components.map((c) => <li key={c.name} className={c.available ? 'have' : ''}>{t('unit.tsp_of', { n: c.teaspoons, name: ing(c.name) })}{c.available ? ' ✓' : ''}</li>)}
          </ul>
          <p>{blend.method} {t('miss.makes', { makes: blend.makes })}</p>
        </details>
      ))}
    </div>
  )
}
