import { Heart } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useFavoriteIds } from '../services/profileService'
import { useI18n } from '../i18n'

export default function FavoriteButton({ recipeId }: { recipeId: string }) {
  const { ids, toggle, signedIn } = useFavoriteIds()
  const { t } = useI18n()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const saved = ids.has(recipeId)
  const click = async () => {
    if (!signedIn) { navigate('/login'); return }
    setBusy(true)
    try { await toggle(recipeId) } finally { setBusy(false) }
  }
  return (
    <button type="button" className={`favorite-button${saved ? ' saved' : ''}`} onClick={click} disabled={busy} aria-pressed={saved}>
      <Heart size={15} fill={saved ? 'currentColor' : 'none'} /> {saved ? t('fav.saved') : signedIn ? t('fav.save') : t('fav.signin')}
    </button>
  )
}
