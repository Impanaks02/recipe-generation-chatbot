// Plain (non-React) holder for the active language so axios and fetch helpers can read it.
export const LANGUAGES = [
  { code: 'en', name: 'English', native: 'English' },
  { code: 'hi', name: 'Hindi', native: 'हिन्दी' },
  { code: 'fr', name: 'French', native: 'Français' },
  { code: 'kn', name: 'Kannada', native: 'ಕನ್ನಡ' },
  { code: 'ta', name: 'Tamil', native: 'தமிழ்' },
] as const

export type LanguageCode = (typeof LANGUAGES)[number]['code']
const STORAGE_KEY = 'pantry-to-plate-language'

export function isLanguage(value: string | null | undefined): value is LanguageCode {
  return LANGUAGES.some((language) => language.code === value)
}

export function detectInitialLanguage(): LanguageCode {
  try {
    const saved = localStorage.getItem(STORAGE_KEY)
    if (isLanguage(saved)) return saved
    const browser = navigator.language?.slice(0, 2).toLowerCase()
    if (isLanguage(browser)) return browser
  } catch { /* storage unavailable: use English */ }
  return 'en'
}

let current: LanguageCode = detectInitialLanguage()
export const getLanguage = (): LanguageCode => current
export function setLanguageGlobal(code: LanguageCode): void {
  current = code
  try { localStorage.setItem(STORAGE_KEY, code) } catch { /* ignore */ }
}
