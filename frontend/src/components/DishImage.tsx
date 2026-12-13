import { useState } from 'react'
import { UtensilsCrossed } from 'lucide-react'
import { useI18n } from '../i18n'

type Props = { src?: string | null; name: string; size?: 'card' | 'hero' }

/** Dish photo with a tidy placeholder when there is no photo (or it fails to load). */
export default function DishImage({ src, name, size = 'card' }: Props) {
  const [failed, setFailed] = useState(false)
  const { t } = useI18n()
  if (!src || failed) {
    return <div className={`dish-image dish-image-${size} dish-image-empty`} role="img" aria-label={t('img.none', { name })}><UtensilsCrossed size={size === 'hero' ? 40 : 28} /></div>
  }
  return <img className={`dish-image dish-image-${size}`} src={src} alt={name} loading="lazy" referrerPolicy="no-referrer" onError={() => setFailed(true)} />
}
