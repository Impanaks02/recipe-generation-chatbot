import { ChefHat } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { authErrorMessage, login, signup, useCurrentUser } from '../services/authService'
import { useI18n } from '../i18n'
import LanguageSwitcher from '../components/LanguageSwitcher'

export default function AuthPage({ mode }: { mode: 'login' | 'signup' }) {
  const isSignup = mode === 'signup'
  const { t } = useI18n()
  const navigate = useNavigate()
  const { setUser } = useCurrentUser()
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const submit = async (event: FormEvent) => {
    event.preventDefault()
    setError(''); setBusy(true)
    try {
      setUser(isSignup ? await signup(name, email, password) : await login(email, password))
      navigate('/')
    } catch (err) {
      setError(authErrorMessage(err, t))
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="auth-page">
      <form className="auth-card" onSubmit={submit}>
        <span className="brand-mark"><ChefHat size={17} /></span>
        <h1 className="serif">{isSignup ? t('auth.create') : t('auth.welcome')}</h1>
        {isSignup && <label>{t('auth.name')}<input value={name} onChange={(e) => setName(e.target.value)} required maxLength={120} autoComplete="name" /></label>}
        <label>{t('auth.email')}<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" /></label>
        <label>{t('auth.password')}<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={isSignup ? 8 : 1} maxLength={72} autoComplete={isSignup ? 'new-password' : 'current-password'} /></label>
        {error && <p className="auth-error" role="alert">{error}</p>}
        <button className="primary-button" type="submit" disabled={busy}>{busy ? t('auth.wait') : isSignup ? t('auth.signup') : t('auth.login')}</button>
        <p>{isSignup ? <>{t('auth.have')} <Link to="/login">{t('auth.login')}</Link></> : <>{t('auth.new')} <Link to="/signup">{t('auth.createlink')}</Link></>}</p>
        <Link to="/">{t('auth.back')}</Link>
        <LanguageSwitcher />
      </form>
    </main>
  )
}
