import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Search, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { authErrorMessage, useCurrentUser } from '../services/authService'
import { useI18n } from '../i18n'
import { useIngredientName } from '../i18n/useIngredientName'
import { addPantryItem, deletePantryItem, expiryStatus, listCatalogNames, listPantry, updatePantryItem, type PantryItem } from '../services/pantryService'

export default function PantryPage() {
  const { user, isLoading } = useCurrentUser()
  const { t } = useI18n()
  const ing = useIngredientName()
  const client = useQueryClient()
  const pantry = useQuery({ queryKey: ['pantry'], queryFn: listPantry, enabled: Boolean(user) })
  const catalog = useQuery({ queryKey: ['catalog-names'], queryFn: listCatalogNames, staleTime: 10 * 60_000 })
  const refresh = () => client.invalidateQueries({ queryKey: ['pantry'] })
  const [name, setName] = useState(''); const [quantity, setQuantity] = useState(''); const [unit, setUnit] = useState(''); const [expiry, setExpiry] = useState('')
  const [error, setError] = useState('')

  const add = useMutation({
    mutationFn: addPantryItem,
    onSuccess: () => { setName(''); setQuantity(''); setUnit(''); setExpiry(''); setError(''); void refresh() },
    onError: (err) => setError(authErrorMessage(err, t)),
  })
  const update = useMutation({ mutationFn: ({ id, patch }: { id: number; patch: Parameters<typeof updatePantryItem>[1] }) => updatePantryItem(id, patch), onSuccess: () => void refresh(), onError: (err) => setError(authErrorMessage(err, t)) })
  const remove = useMutation({ mutationFn: deletePantryItem, onSuccess: () => void refresh(), onError: (err) => setError(authErrorMessage(err, t)) })

  if (isLoading) return <main className="page-simple">{t('common.loading')}</main>
  if (!user) return <main className="page-simple"><h1 className="serif">{t('pantry.title')}</h1><p>{t('pantry.signin')}</p><Link className="primary-button" to="/login">{t('nav.signin')}</Link></main>

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setError('')
    add.mutate({ name, quantity: quantity === '' ? null : Number(quantity), unit: unit || null, expiry_date: expiry || null })
  }
  const items = pantry.data ?? []
  const finderLink = `/recipes?ingredients=${encodeURIComponent(items.map((i) => i.name).join(','))}`

  return (
    <main className="page-simple">
      <h1 className="serif">{t('pantry.title')}</h1>
      <p className="muted">{t('pantry.sub')}</p>

      <form className="pantry-add" onSubmit={submit}>
        <label>{t('pantry.ingredient')}<input list="catalog" value={name} onChange={(e) => setName(e.target.value)} placeholder={t('pantry.ph')} required maxLength={120} /></label>
        <datalist id="catalog">{catalog.data?.map((n) => <option key={n} value={ing(n)} />)}</datalist>
        <label>{t('pantry.quantity')}<input type="number" min={0} step="any" value={quantity} onChange={(e) => setQuantity(e.target.value)} /></label>
        <label>{t('pantry.unit')}<input value={unit} onChange={(e) => setUnit(e.target.value)} placeholder={t('pantry.unit_ph')} maxLength={40} /></label>
        <label>{t('pantry.expires')}<input type="date" value={expiry} onChange={(e) => setExpiry(e.target.value)} /></label>
        <button className="primary-button" type="submit" disabled={add.isPending}>{add.isPending ? t('pantry.adding') : t('pantry.add')}</button>
      </form>
      {error && <p role="alert" className="auth-error">{error}</p>}

      {pantry.isPending && <p>{t('pantry.loading')}</p>}
      {pantry.isError && <p role="alert" className="auth-error">{t('pantry.error_load')}</p>}
      {pantry.isSuccess && items.length === 0 && <p className="muted">{t('pantry.empty')}</p>}

      {items.length > 0 && (
        <>
          <Link className="primary-button pantry-finder" to={finderLink}><Search size={15} /> {t('pantry.find', { n: items.length })}</Link>
          <ul className="pantry-list">
            {items.map((item) => <PantryRow key={item.id} item={item} onPatch={(patch) => update.mutate({ id: item.id, patch })} onDelete={() => remove.mutate(item.id)} />)}
          </ul>
        </>
      )}
    </main>
  )
}

function PantryRow({ item, onPatch, onDelete }: { item: PantryItem; onPatch: (p: { quantity?: number | null; unit?: string | null; expiry_date?: string | null }) => void; onDelete: () => void }) {
  const { t, label } = useI18n()
  const ing = useIngredientName()
  const status = expiryStatus(item.days_until_expiry, t)
  return (
    <li className="pantry-row">
      <div className="pantry-name"><strong>{ing(item.name)}</strong><small>{label('cat', item.category)}{item.source === 'image_detection' ? ` · ${t('pantry.from_photo')}` : ''}</small></div>
      <input aria-label={t('pantry.qty_aria', { name: ing(item.name) })} type="number" min={0} step="any" defaultValue={item.quantity ?? ''} onBlur={(e) => { const v = e.target.value === '' ? null : Number(e.target.value); if (v !== item.quantity) onPatch({ quantity: v }) }} />
      <input aria-label={t('pantry.unit_aria', { name: ing(item.name) })} defaultValue={item.unit ?? ''} maxLength={40} onBlur={(e) => { const v = e.target.value.trim() || null; if (v !== item.unit) onPatch({ unit: v }) }} />
      <input aria-label={t('pantry.expiry_aria', { name: ing(item.name) })} type="date" defaultValue={item.expiry_date ?? ''} onChange={(e) => onPatch({ expiry_date: e.target.value || null })} />
      <span className={`expiry-badge ${status.tone}`}>{status.label}</span>
      <button type="button" className="navbar-icon" aria-label={t('pantry.remove_aria', { name: ing(item.name) })} onClick={onDelete}><Trash2 size={14} /></button>
    </li>
  )
}
