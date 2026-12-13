import { useQuery } from '@tanstack/react-query'
import { ArrowLeft } from 'lucide-react'
import { Link, useParams } from 'react-router-dom'
import GeneratedRecipeView from '../components/GeneratedRecipeView'
import { useCurrentUser } from '../services/authService'
import { getGenerated } from '../services/historyService'
import { useI18n } from '../i18n'

export default function HistoryDetailPage() {
  const { id = '' } = useParams()
  const { user, isLoading } = useCurrentUser()
  const { t, lang } = useI18n()
  const query = useQuery({ queryKey: ['generated', id, lang], queryFn: () => getGenerated(id), enabled: Boolean(id) && !isLoading, retry: false })
  return (
    <main className="page-simple">
      <Link to="/history" className="back-link"><ArrowLeft size={16} /> {t('history.title')}</Link>
      {query.isPending && <p>{t('history.loading_one')}</p>}
      {query.isError && (
        <p role="alert" className="auth-error">
          {t('history.notfound')} {user ? t('history.deleted') : t('history.signin_first')}
        </p>
      )}
      {query.data && <GeneratedRecipeView recipe={query.data} />}
    </main>
  )
}
