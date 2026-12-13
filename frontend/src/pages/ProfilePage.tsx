import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { useQueryClient } from '@tanstack/react-query'
import { authErrorMessage, useCurrentUser } from '../services/authService'
import { useI18n } from '../i18n'
import { DIETARY_OPTIONS, savePreferences, usePreferences, type Preferences } from '../services/profileService'

const empty: Preferences = { dietary_preferences: [], allergies: [], preferred_cuisines: [], max_cooking_time: null, skill_level: null, preferred_servings: null }
const split = (text: string) => text.split(',').map((s) => s.trim()).filter(Boolean)

export default function ProfilePage() {
  const { user, isLoading } = useCurrentUser()
  const { t, label } = useI18n()
  const query = usePreferences()
  const client = useQueryClient()
  const [prefs, setPrefs] = useState<Preferences>(empty)
  const [allergyText, setAllergyText] = useState('')
  const [cuisineText, setCuisineText] = useState('')
  const [status, setStatus] = useState<{ kind: 'ok' | 'error'; text: string } | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    if (!query.data) return
    setPrefs(query.data)
    setAllergyText(query.data.allergies.join(', '))
    setCuisineText(query.data.preferred_cuisines.join(', '))
  }, [query.data])

  if (isLoading) return <main className="page-simple">{t('common.loading')}</main>
  if (!user) return <main className="page-simple"><h1 className="serif">{t('profile.title')}</h1><p>{t('profile.signin')}</p><Link className="primary-button" to="/login">{t('nav.signin')}</Link></main>

  const toggleDiet = (tag: string) => setPrefs((p) => ({ ...p, dietary_preferences: p.dietary_preferences.includes(tag) ? p.dietary_preferences.filter((t) => t !== tag) : [...p.dietary_preferences, tag] }))
  const numberOrNull = (v: string) => (v === '' ? null : Number(v))

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setBusy(true); setStatus(null)
    try {
      const saved = await savePreferences({ ...prefs, allergies: split(allergyText), preferred_cuisines: split(cuisineText) })
      client.setQueryData(['preferences'], saved)
      setStatus({ kind: 'ok', text: t('profile.saved') })
    } catch (err) {
      setStatus({ kind: 'error', text: authErrorMessage(err, t) })
    } finally { setBusy(false) }
  }

  return (
    <main className="page-simple">
      <h1 className="serif">{t('profile.title')}</h1>
      <p className="muted">{user.name} · {user.email}</p>
      <form className="profile-form" onSubmit={submit}>
        <fieldset><legend>{t('profile.diet')}</legend>
          <div className="dietary-choices">{DIETARY_OPTIONS.map(([tag]) => <label key={tag}><input type="checkbox" checked={prefs.dietary_preferences.includes(tag)} onChange={() => toggleDiet(tag)} /> {label('diet', tag)}</label>)}</div>
        </fieldset>
        <label>{t('profile.allergies')}<input value={allergyText} onChange={(e) => setAllergyText(e.target.value)} placeholder={t('profile.allergies_ph')} /></label>
        <label>{t('profile.cuisines')}<input value={cuisineText} onChange={(e) => setCuisineText(e.target.value)} placeholder={t('profile.cuisines_ph')} /></label>
        <div className="profile-row">
          <label>{t('profile.maxtime')}<input type="number" min={1} max={1440} value={prefs.max_cooking_time ?? ''} onChange={(e) => setPrefs({ ...prefs, max_cooking_time: numberOrNull(e.target.value) })} /></label>
          <label>{t('profile.servings')}<input type="number" min={1} max={20} value={prefs.preferred_servings ?? ''} onChange={(e) => setPrefs({ ...prefs, preferred_servings: numberOrNull(e.target.value) })} /></label>
          <label>{t('profile.skill')}
            <select value={prefs.skill_level ?? ''} onChange={(e) => setPrefs({ ...prefs, skill_level: (e.target.value || null) as Preferences['skill_level'] })}>
              <option value="">{t('skill.notset')}</option><option value="beginner">{t('skill.beginner')}</option><option value="intermediate">{t('skill.intermediate')}</option><option value="advanced">{t('skill.advanced')}</option>
            </select>
          </label>
        </div>
        {status && <p role={status.kind === 'error' ? 'alert' : 'status'} className={status.kind === 'error' ? 'auth-error' : 'form-ok'}>{status.text}</p>}
        <button className="primary-button" type="submit" disabled={busy || query.isPending}>{busy ? t('profile.saving') : t('profile.save')}</button>
      </form>
    </main>
  )
}
