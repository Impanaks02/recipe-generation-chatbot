import { ArrowDown, ArrowRight, Check, ChefHat, CircleCheck, ImagePlus, Leaf, Salad, Sparkles, Utensils } from 'lucide-react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { getHealth } from '../services/api'
import { confirmIngredients, detectIngredients, listIngredients, uploadImage, type Detection, type Prediction } from '../services/ingredientService'
import ImageUploader from '../components/ImageUploader'
import IngredientDetectionResult from '../components/IngredientDetectionResult'
import IngredientConfirmation from '../components/IngredientConfirmation'
import DishSuggestions from '../components/DishSuggestions'
import { usePreferencesStore } from '../store/preferences'
import { useI18n } from '../i18n'
import { useCurrentUser } from '../services/authService'

const steps = [
  { number: '01', title: 'home.step1_title', body: 'home.step1_body' },
  { number: '02', title: 'home.step2_title', body: 'home.step2_body' },
  { number: '03', title: 'home.step3_title', body: 'home.step3_body' },
]

export default function HomePage() {
  const { t } = useI18n()
  const { user } = useCurrentUser()
  const { data, isPending, isError } = useQuery({ queryKey: ['health'], queryFn: getHealth })
  const dietaryFocus = usePreferencesStore((state) => state.dietaryFocus)
  const backendReady = data?.status === 'healthy'
  const [preview, setPreview] = useState('')
  const [detection, setDetection] = useState<Detection | null>(null)
  const [predictions, setPredictions] = useState<Prediction[]>([])
  const [progress, setProgress] = useState(0)
  const [confirmedNames, setConfirmedNames] = useState<string[] | null>(null)
  const [message, setMessage] = useState('')
  const ingredients = useQuery({ queryKey: ['ingredients'], queryFn: listIngredients, enabled: false })
  const pipeline = useMutation({ mutationFn: async (file: File) => {
    setMessage(''); setDetection(null); setPredictions([]); setConfirmedNames(null); setPreview(URL.createObjectURL(file)); setProgress(0)
    const uploaded = await uploadImage(file, setProgress)
    return detectIngredients(uploaded.image_id)
  }, onSuccess: (result) => { setDetection(result); setPredictions(result.ingredients); void ingredients.refetch() }, onError: (error) => { setMessage(error instanceof Error ? error.message : t('home.err_upload')) } })
  const confirmation = useMutation({ mutationFn: (ids: number[]) => confirmIngredients(detection!.detection_id, ids), onSuccess: (result) => { setMessage(result.inventory_updated ? t('home.saved_pantry') : t('home.saved_detection')); setConfirmedNames(result.confirmed_ingredients.map((item: { canonical_name: string }) => item.canonical_name)) }, onError: (error) => setMessage(error instanceof Error ? error.message : t('home.err_confirm')) })
  const spotted = confirmedNames ?? [...new Set(predictions.filter((p) => !p.unresolved && p.canonical_name).map((p) => p.canonical_name as string))]
  const pickFile = (file: File) => {
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) { setMessage(t('home.err_type')); return }
    if (file.size > 10 * 1024 * 1024) { setMessage(t('home.err_size')); return }
    pipeline.mutate(file)
  }

  return (
    <main>
      <div className="topline"><div className="topline-inner"><span className="brand-mark"><ChefHat size={17} /></span><span>{t('brand')}</span><span className="topline-separator">/</span><span className="topline-note">{t('home.topline_note')}</span><div className="api-status" aria-live="polite"><span className={`status-dot ${backendReady ? 'online' : isError ? 'offline' : ''}`} />{isPending ? t('home.status_connecting') : backendReady ? t('home.status_ready') : data ? t('home.status_attention') : t('home.status_down')}</div></div></div>

      <section className="hero page-width">
        <div className="hero-copy">
          <div className="eyebrow"><span className="eyebrow-line" /> {t('home.eyebrow')}</div>
          <h1 className="serif">{t('home.h1a')}<br /><em>{t('home.h1b')}</em></h1>
          <p className="hero-description">{t('home.hero_desc')}</p>
          <a className="primary-button" href="#how-it-works">{t('home.discover')} <ArrowRight size={17} /></a>
          <div className="hero-footnote"><span className="avatars"><i>✳</i><i>✿</i><i>↗</i></span><span>{t('home.foot_a')}<br /><b>{t('home.foot_b')}</b></span></div>
        </div>
        <div className="hero-art" aria-label={t('home.art_aria')}>
          <div className="art-orbit orbit-one"/><div className="art-orbit orbit-two"/>
          <div className="art-label label-top"><span className="label-icon tomato">●</span><span>{t('home.label_top_a')}<br /><b>{t('home.label_top_b')}</b></span></div>
          <div className="produce-card"><div className="produce-caption"><span>{t('home.counter')}</span><span className="caption-sparkle">✳</span></div><div className="produce-illustration"><span className="tomato-large">🍅</span><span className="avocado">🥑</span><span className="greens">🥬</span><span className="lemon">🍋</span><span className="carrot">🥕</span></div><div className="produce-footer"><span>{t('home.simple')}</span><ArrowDown size={15}/></div></div>
          <div className="art-label label-bottom"><span className="label-icon leaf"><Leaf size={16}/></span><span>{t('home.label_bot_a')}<br /><b>{t('home.label_bot_b')}</b></span></div>
          <div className="art-scribble">✦</div>
        </div>
        <a className="scroll-cue" href="#how-it-works"><span className="scroll-line"/> {t('home.scroll')}</a>
      </section>

      <section className="upload-section">
        <div className="page-width upload-layout">
          <div className="section-intro"><div className="eyebrow"><span className="eyebrow-line"/> {t('home.up_eyebrow')}</div><h2 className="serif">{t('home.up_h2a')}<br /><em>{t('home.up_h2b')}</em></h2><p>{t('home.up_desc')}</p><div className="coming-soon"><span className="coming-dot"/> {t('home.review_note')}</div><a className="primary-button recipe-entry-link" href="/recipes">{t('home.find_recipe')} <ArrowRight size={16}/></a></div>
          <div className="upload-card"><div className="upload-card-top"><span className="upload-kicker">{t('home.card_kicker')}</span><span className="upload-icon"><ImagePlus size={19}/></span></div>
            {preview && <img className="ingredient-preview" src={preview} alt={t('home.preview_alt')}/>}
            <ImageUploader onSelect={pickFile} busy={pipeline.isPending} progress={progress}/>
            {pipeline.isPending && <p role="status">{t('home.preparing')}</p>}
            {message && <p className="notice" role="status">{message}</p>}
            {detection && <><IngredientDetectionResult detection={detection} predictions={predictions} setPredictions={setPredictions}/><IngredientConfirmation ingredients={ingredients.data ?? []} predictions={predictions} busy={confirmation.isPending} onConfirm={(ids) => confirmation.mutate(ids)}/><p className="image-note">{user ? t('home.note_signed_in') : t('home.note_signed_out')}</p></>}
            <div className="upload-card-bottom"><span><span className="mini-check"><Check size={11}/></span> {t('home.bottom')}</span></div></div>
        </div>
      </section>

      <DishSuggestions ingredients={spotted} confirmed={confirmedNames !== null} />

      <section className="how-section page-width" id="how-it-works">
        <div className="how-heading"><div><div className="eyebrow"><span className="eyebrow-line"/> {t('home.how_eyebrow')}</div><h2 className="serif">{t('home.how_h2a')}<br/><em>{t('home.how_h2b')}</em></h2></div><p>{t('home.how_desc')}</p></div>
        <div className="steps-grid">{steps.map((step, index) => <article className="step" key={step.number}><div className="step-top"><span>{step.number}</span>{index === 0 ? <ImagePlus size={19}/> : index === 1 ? <Sparkles size={19}/> : <Utensils size={19}/>}</div><h3 className="serif">{t(step.title)}</h3><p>{t(step.body)}</p><span className="step-underline"/></article>)}</div>
      </section>

      <section className="closing-band"><div className="page-width closing-inner"><div className="closing-icon"><Salad size={25}/></div><div><span className="closing-kicker">{t('reco.eyebrow')}</span><p className="serif">{t('home.closing_a')} <em>{t('home.closing_b')}</em></p></div><div className="closing-note"><CircleCheck size={16}/> <span>{t('home.closing_note_a')}<br/><b>{t('home.closing_note_b')}</b></span></div></div></section>

      <footer className="page-width footer"><span className="footer-brand"><ChefHat size={16}/> {t('brand')}</span><span className="footer-note">{t('home.footer_note')}</span><span className="footer-right"><span className={`footer-status ${backendReady ? 'online' : isError ? 'offline' : ''}`}/> {isPending ? t('home.api_checking') : backendReady ? t('home.api_ready') : data ? t('home.api_degraded') : t('home.api_down')} <span className="footer-divider">·</span> {dietaryFocus}</span></footer>
    </main>
  )
}
