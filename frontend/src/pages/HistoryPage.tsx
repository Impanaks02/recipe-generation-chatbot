import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Clock3, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useCurrentUser } from '../services/authService'
import { useI18n } from '../i18n'
import { useIngredientName } from '../i18n/useIngredientName'
import TLink from '../components/TLink'
import { PAGE_SIZE, deleteGenerated, formatWhen, listHistory } from '../services/historyService'

export default function HistoryPage() {
  const { user, isLoading } = useCurrentUser()
  const { t, lang, label } = useI18n()
  const ing = useIngredientName()
  const client = useQueryClient()
  const [offset, setOffset] = useState(0)
  const query = useQuery({ queryKey: ['history', offset, lang], queryFn: () => listHistory(offset), enabled: Boolean(user) })
  const remove = useMutation({
    mutationFn: deleteGenerated,
    onSuccess: () => {
      // Deleting the last item on a later page would leave it empty: step back one page.
      if (offset > 0 && query.data?.items.length === 1) setOffset(Math.max(0, offset - PAGE_SIZE))
      void client.invalidateQueries({ queryKey: ['history'] })
    },
  })

  if (isLoading) return <main className="page-simple">{t('common.loading')}</main>
  if (!user) return <main className="page-simple"><h1 className="serif">{t('history.title')}</h1><p>{t('history.signin')}</p><Link className="primary-button" to="/login">{t('nav.signin')}</Link></main>

  const total = query.data?.total ?? 0
  return (
    <main className="page-simple">
      <h1 className="serif">{t('history.title')}</h1>
      <p className="muted">{t('history.sub')}</p>
      {query.isPending && <p>{t('history.loading')}</p>}
      {query.isError && <p role="alert" className="auth-error">{t('history.error_load')}</p>}
      {query.isSuccess && total === 0 && <p className="muted"><TLink i18nKey="history.empty" linkKey="history.finder" to="/recipes" /></p>}
      {remove.isError && <p role="alert" className="auth-error">{t('history.error_delete')}</p>}
      <ul className="favorite-grid">
        {query.data?.items.map((item) => (
          <li key={item.generation_id} className="favorite-card">
            <Link to={`/history/${item.generation_id}`}><h2>{item.recipe_name}</h2></Link>
            <p>{item.description}</p>
            <div className="favorite-meta">
              {item.cuisine && <span>{label('cuisine', item.cuisine)}</span>}
              <span><Clock3 size={13} /> {t('gen.minutes', { n: item.total_time })}</span>
              <span>{t('gen.serves', { n: item.servings })}</span>
              {item.refined && <span className="have-badge">{t('history.refined')}</span>}
            </div>
            <small className="muted">{item.ingredient_names.slice(0, 6).map(ing).join(', ')}{item.ingredient_names.length > 6 ? '…' : ''}</small>
            <div className="history-actions">
              <small className="muted">{formatWhen(item.created_at, lang)}</small>
              <button type="button" className="navbar-icon" aria-label={t('history.delete_aria', { name: item.recipe_name })} disabled={remove.isPending}
                onClick={() => { if (window.confirm(t('history.confirm_delete', { name: item.recipe_name }))) remove.mutate(item.generation_id) }}><Trash2 size={14} /></button>
            </div>
          </li>
        ))}
      </ul>
      {total > PAGE_SIZE && (
        <div className="history-pager">
          <button type="button" className="favorite-button" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE_SIZE))}>{t('history.newer')}</button>
          <small className="muted">{t('history.range', { from: offset + 1, to: Math.min(offset + PAGE_SIZE, total), total })}</small>
          <button type="button" className="favorite-button" disabled={offset + PAGE_SIZE >= total} onClick={() => setOffset(offset + PAGE_SIZE)}>{t('history.older')}</button>
        </div>
      )}
    </main>
  )
}
