import { ArrowDown, ArrowRight, Check, ChefHat, CircleCheck, ImagePlus, Leaf, Salad, Sparkles, Utensils } from 'lucide-react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { getHealth } from '../services/api'
import { confirmIngredients, detectIngredients, listIngredients, uploadImage, type Detection, type Prediction } from '../services/ingredientService'
import ImageUploader from '../components/ImageUploader'
import IngredientDetectionResult from '../components/IngredientDetectionResult'
import IngredientConfirmation from '../components/IngredientConfirmation'
import { usePreferencesStore } from '../store/preferences'

const steps = [
  { number: '01', title: 'Show what you have', body: 'Start with a photo of the ingredients waiting in your kitchen.' },
  { number: '02', title: 'Find your next favorite', body: 'Get ideas shaped around what is fresh, useful, and already on hand.' },
  { number: '03', title: 'Make it your own', body: 'Adjust for your tastes and make every meal feel like yours.' },
]

export default function HomePage() {
  const { data, isPending, isError } = useQuery({ queryKey: ['health'], queryFn: getHealth })
  const dietaryFocus = usePreferencesStore((state) => state.dietaryFocus)
  const backendReady = data?.status === 'healthy'
  const [preview, setPreview] = useState('')
  const [detection, setDetection] = useState<Detection | null>(null)
  const [predictions, setPredictions] = useState<Prediction[]>([])
  const [progress, setProgress] = useState(0)
  const [message, setMessage] = useState('')
  const ingredients = useQuery({ queryKey: ['ingredients'], queryFn: listIngredients, enabled: false })
  const pipeline = useMutation({ mutationFn: async (file: File) => {
    setMessage(''); setDetection(null); setPredictions([]); setPreview(URL.createObjectURL(file)); setProgress(0)
    const uploaded = await uploadImage(file, setProgress)
    return detectIngredients(uploaded.image_id)
  }, onSuccess: (result) => { setDetection(result); setPredictions(result.ingredients); void ingredients.refetch() }, onError: (error) => { setMessage(error instanceof Error ? error.message : 'Image upload or detection failed.') } })
  const confirmation = useMutation({ mutationFn: (ids: number[]) => confirmIngredients(detection!.detection_id, ids), onSuccess: (result) => setMessage(result.message), onError: (error) => setMessage(error instanceof Error ? error.message : 'Could not save confirmation.') })
  const pickFile = (file: File) => {
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) { setMessage('Choose a JPEG, PNG, or WebP image.'); return }
    if (file.size > 10 * 1024 * 1024) { setMessage('Images must be 10 MB or smaller.'); return }
    pipeline.mutate(file)
  }

  return (
    <main>
      <div className="topline"><div className="topline-inner"><span className="brand-mark"><ChefHat size={17} /></span><span>Pantry to plate</span><span className="topline-separator">/</span><span className="topline-note">A little more inspiration in your kitchen</span><div className="api-status" aria-live="polite"><span className={`status-dot ${backendReady ? 'online' : isError ? 'offline' : ''}`} />{isPending ? 'Connecting to kitchen…' : backendReady ? 'Kitchen is ready' : data ? 'Infrastructure needs attention' : 'Kitchen is taking a break'}</div></div></div>

      <section className="hero page-width">
        <div className="hero-copy">
          <div className="eyebrow"><span className="eyebrow-line" /> COOK WITH WHAT YOU HAVE</div>
          <h1 className="serif">Good food starts<br />right <em>here.</em></h1>
          <p className="hero-description">A thoughtful new way to turn the ingredients in your kitchen into something wonderful. Less wondering what to make, more enjoying what you do.</p>
          <a className="primary-button" href="#how-it-works">Discover the idea <ArrowRight size={17} /></a>
          <div className="hero-footnote"><span className="avatars"><i>✳</i><i>✿</i><i>↗</i></span><span>Made for everyday cooks<br /><b>and whatever’s in the fridge</b></span></div>
        </div>
        <div className="hero-art" aria-label="Illustration of fresh ingredients ready to cook">
          <div className="art-orbit orbit-one"/><div className="art-orbit orbit-two"/>
          <div className="art-label label-top"><span className="label-icon tomato">●</span><span>fresh ideas<br /><b>start with you</b></span></div>
          <div className="produce-card"><div className="produce-caption"><span>ON THE COUNTER TODAY</span><span className="caption-sparkle">✳</span></div><div className="produce-illustration"><span className="tomato-large">🍅</span><span className="avocado">🥑</span><span className="greens">🥬</span><span className="lemon">🍋</span><span className="carrot">🥕</span></div><div className="produce-footer"><span>Simple ingredients, endless possibility.</span><ArrowDown size={15}/></div></div>
          <div className="art-label label-bottom"><span className="label-icon leaf"><Leaf size={16}/></span><span>your kitchen,<br /><b>your kind of good</b></span></div>
          <div className="art-scribble">✦</div>
        </div>
        <a className="scroll-cue" href="#how-it-works"><span className="scroll-line"/> A FRESH WAY TO THINK ABOUT DINNER</a>
      </section>

      <section className="upload-section">
        <div className="page-width upload-layout">
          <div className="section-intro"><div className="eyebrow"><span className="eyebrow-line"/> YOUR PANTRY, REIMAGINED</div><h2 className="serif">Start with what’s<br /><em>already there.</em></h2><p>Share a photo, review the ingredient suggestions, and confirm what belongs in your pantry.</p><div className="coming-soon"><span className="coming-dot"/> AI SUGGESTIONS NEED YOUR REVIEW</div><a className="primary-button recipe-entry-link" href="/recipes">Find a recipe with your ingredients <ArrowRight size={16}/></a></div>
          <div className="upload-card"><div className="upload-card-top"><span className="upload-kicker">YOUR INGREDIENTS</span><span className="upload-icon"><ImagePlus size={19}/></span></div>
            {preview && <img className="ingredient-preview" src={preview} alt="Selected ingredients"/>}
            <ImageUploader onSelect={pickFile} busy={pipeline.isPending} progress={progress}/>
            {pipeline.isPending && <p role="status">Preparing your image and checking for ingredients…</p>}
            {message && <p className="notice" role="status">{message}</p>}
            {detection && <><IngredientDetectionResult detection={detection} predictions={predictions} setPredictions={setPredictions}/><IngredientConfirmation ingredients={ingredients.data ?? []} predictions={predictions} busy={confirmation.isPending} onConfirm={(ids) => confirmation.mutate(ids)}/><p className="image-note">No account is connected, so confirmation is saved to this detection record. Inventory sync requires user authentication.</p></>}
            <div className="upload-card-bottom"><span><span className="mini-check"><Check size={11}/></span> Predictions stay separate until confirmed</span><span>Phase 3</span></div></div>
        </div>
      </section>

      <section className="how-section page-width" id="how-it-works">
        <div className="how-heading"><div><div className="eyebrow"><span className="eyebrow-line"/> THE IDEA IS SIMPLE</div><h2 className="serif">A better answer to<br/><em>“what’s for dinner?”</em></h2></div><p>Good cooking doesn’t always need a plan. Sometimes it just needs a little nudge in the right direction.</p></div>
        <div className="steps-grid">{steps.map((step, index) => <article className="step" key={step.number}><div className="step-top"><span>{step.number}</span>{index === 0 ? <ImagePlus size={19}/> : index === 1 ? <Sparkles size={19}/> : <Utensils size={19}/>}</div><h3 className="serif">{step.title}</h3><p>{step.body}</p><span className="step-underline"/></article>)}</div>
      </section>

      <section className="closing-band"><div className="page-width closing-inner"><div className="closing-icon"><Salad size={25}/></div><div><span className="closing-kicker">A GOOD PLACE TO BEGIN</span><p className="serif">A little creativity. A few ingredients. <em>Something delicious.</em></p></div><div className="closing-note"><CircleCheck size={16}/> <span>Built for real life<br/><b>and real kitchens</b></span></div></div></section>

      <footer className="page-width footer"><span className="footer-brand"><ChefHat size={16}/> Pantry to plate</span><span className="footer-note">Made with care for the everyday table.</span><span className="footer-right"><span className={`footer-status ${backendReady ? 'online' : isError ? 'offline' : ''}`}/> {isPending ? 'Checking API' : backendReady ? 'API and services ready' : data ? 'API connected · services degraded' : 'API unavailable'} <span className="footer-divider">·</span> {dietaryFocus}</span></footer>
    </main>
  )
}
