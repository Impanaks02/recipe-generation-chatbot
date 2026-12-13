import { Link } from 'react-router-dom'
import { useI18n } from '../i18n'

/** Renders a translated sentence containing a link, e.g. "Saved to your {link}." with the link text from `linkKey`. */
export default function TLink({ i18nKey, linkKey, to }: { i18nKey: string; linkKey: string; to: string }) {
  const { t } = useI18n()
  const [before, after = ''] = t(i18nKey, { link: '\u0000' }).split('\u0000')
  return <>{before}<Link to={to}><u>{t(linkKey)}</u></Link>{after}</>
}
