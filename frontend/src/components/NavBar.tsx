import { ChefHat, Heart, History, Refrigerator, LogIn, LogOut, MessageCircle, Search, UserRound } from 'lucide-react'
import { Link, NavLink } from 'react-router-dom'
import { logout, useCurrentUser } from '../services/authService'
import { useI18n } from '../i18n'
import LanguageSwitcher from './LanguageSwitcher'

const links = [
  { to: '/recipes', label: 'nav.recipes', icon: Search },
  { to: '/pantry', label: 'nav.pantry', icon: Refrigerator },
  { to: '/history', label: 'nav.history', icon: History },
  { to: '/chat', label: 'nav.chat', icon: MessageCircle },
  { to: '/favorites', label: 'nav.favorites', icon: Heart },
]

export default function NavBar() {
  const { user, isLoading, setUser } = useCurrentUser()
  const { t } = useI18n()
  return (
    <header className="navbar">
      <nav className="navbar-inner" aria-label={t('nav.main')}>
        <Link to="/" className="navbar-brand"><span className="brand-mark"><ChefHat size={15} /></span> {t('brand')}</Link>
        <div className="navbar-links">
          {links.map(({ to, label, icon: Icon }) => (
            <NavLink key={to} to={to} className={({ isActive }) => `navbar-link${isActive ? ' active' : ''}`}><Icon size={14} /> <span>{t(label)}</span></NavLink>
          ))}
        </div>
        <div className="navbar-account">
          <LanguageSwitcher />
          {isLoading ? null : user ? (
            <>
              <NavLink to="/profile" className={({ isActive }) => `navbar-link${isActive ? ' active' : ''}`}><UserRound size={14} /> <span>{user.name}</span></NavLink>
              <button type="button" className="navbar-icon" aria-label={t('nav.signout')} onClick={() => logout().finally(() => setUser(null))}><LogOut size={14} /></button>
            </>
          ) : (
            <Link to="/login" className="navbar-link"><LogIn size={14} /> <span>{t('nav.signin')}</span></Link>
          )}
        </div>
      </nav>
    </header>
  )
}
