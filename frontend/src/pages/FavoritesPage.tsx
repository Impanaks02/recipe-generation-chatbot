import DishImage from '../components/DishImage'
import { useQuery } from '@tanstack/react-query'
import { Clock3 } from 'lucide-react'
import { Link } from 'react-router-dom'
import FavoriteButton from '../components/FavoriteButton'
import { useCurrentUser } from '../services/authService'
import { listFavorites } from '../services/profileService'
import { useI18n } from '../i18n'

export default function FavoritesPage() {
  const { user, isLoading } = useCurrentUser()
  const { t, label } = useI18n()
  const query = useQuery({ queryKey: ['favorites'], queryFn: listFavorites, enabled: Boolean(user) })
  if (isLoading) return <main className="page-simple">{t('common.loading')}</main>
  if (!user) return <main className="page-simple"><h1 className="serif">{t('favs.title')}</h1><p>{t('favs.signin')}</p><Link className="primary-button" to="/login">{t('nav.signin')}</Link></main>
  return (
    <main className="page-simple">
      <h1 className="serif">{t('favs.title')}</h1>
      {query.isPending && <p>{t('history.loading')}</p>}
      {query.isError && <p role="alert" className="auth-error">{t('favs.error_load')}</p>}
      {query.data?.length === 0 && <p className="muted">{t('favs.empty')}</p>}
      <ul className="favorite-grid">
        {query.data?.map((recipe) => (
          <li key={recipe.id} className="favorite-card">
            <Link to={`/recipes/${recipe.id}`}><DishImage src={recipe.image_url} name={recipe.name} /><h2>{recipe.name}</h2></Link>
            <p>{recipe.description}</p>
            <div className="favorite-meta">
              {recipe.cuisine && <span>{label('cuisine', recipe.cuisine)}</span>}
              {recipe.cooking_time != null && <span><Clock3 size={13} /> {t('gen.minutes', { n: recipe.cooking_time })}</span>}
            </div>
            <FavoriteButton recipeId={recipe.id} />
          </li>
        ))}
      </ul>
    </main>
  )
}
