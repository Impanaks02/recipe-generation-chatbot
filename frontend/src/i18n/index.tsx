import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import en from './en.json'
import hi from './hi.json'
import fr from './fr.json'
import kn from './kn.json'
import ta from './ta.json'
import { getLanguage, setLanguageGlobal, type LanguageCode } from './languageState'

export { LANGUAGES, type LanguageCode } from './languageState'

type Dictionary = Record<string, string>
const dictionaries: Record<LanguageCode, Dictionary> = { en, hi, fr, kn, ta }

export type TFunction = (key: string, vars?: Record<string, string | number>) => string

export function translate(lang: LanguageCode, key: string, vars?: Record<string, string | number>): string {
  const text = dictionaries[lang]?.[key] ?? dictionaries.en[key] ?? key
  return vars ? text.replace(/\{(\w+)\}/g, (_, name: string) => String(vars[name] ?? `{${name}}`)) : text
}

type Ctx = {
  lang: LanguageCode
  setLang: (code: LanguageCode) => void
  t: TFunction
  /** Label for a data value such as a cuisine or diet tag: uses `<prefix>.<value>` if translated, otherwise the value itself. */
  label: (prefix: string, value: string | null | undefined) => string
}
const I18nContext = createContext<Ctx | null>(null)

const slug = (value: string) => value.trim().toLowerCase().replace(/[\s-]+/g, '_')

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<LanguageCode>(getLanguage())
  const queryClient = useQueryClient()
  const setLang = useCallback((code: LanguageCode) => {
    setLanguageGlobal(code)
    setLangState(code)
    void queryClient.invalidateQueries()  // recipes, recommendations and history are returned in the active language
  }, [queryClient])
  useEffect(() => { document.documentElement.lang = lang }, [lang])
  const value = useMemo<Ctx>(() => ({
    lang, setLang,
    t: (key, vars) => translate(lang, key, vars),
    label: (prefix, raw) => {
      if (!raw) return ''
      const key = `${prefix}.${slug(raw)}`
      return dictionaries[lang]?.[key] ?? dictionaries.en[key] ?? raw
    },
  }), [lang, setLang])
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>
}

export function useI18n(): Ctx {
  const context = useContext(I18nContext)
  if (!context) throw new Error('useI18n must be used inside <I18nProvider>')
  return context
}
