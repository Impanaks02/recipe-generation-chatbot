import { Languages } from 'lucide-react'
import { LANGUAGES, useI18n, type LanguageCode } from '../i18n'

export default function LanguageSwitcher() {
  const { lang, setLang, t } = useI18n()
  return (
    <label className="language-switcher">
      <Languages size={14} aria-hidden="true" />
      <span className="sr-only">{t('lang.label')}</span>
      <select value={lang} onChange={(event) => setLang(event.target.value as LanguageCode)} aria-label={t('lang.label')}>
        {LANGUAGES.map((language) => <option key={language.code} value={language.code}>{language.native}</option>)}
      </select>
    </label>
  )
}
