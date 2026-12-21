import { StrictMode, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  ArrowLeft,
  ArrowUpRight,
  BriefcaseBusiness,
  CircleHelp,
  LoaderCircle,
  Map,
  X,
} from 'lucide-react'
import {
  api,
  defaults,
  makeRequest,
  PlannerError,
  resumeBody,
  type TripResult,
  type Decision,
} from './planner'
import TripForm from './TripForm'
import TripView, { Itinerary } from './Itinerary'
import FadeContent from './FadeContent'
import sample from './sample.json'
import '@fontsource-variable/geist'
import '@fontsource/special-elite/latin-400.css'
import '@fontsource-variable/fraunces/wght-italic.css'
import './styles.css'

type Saved = { id: string; label: string }
const storageKey = 'wandor.trips'
function readHistory(): Saved[] {
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey) || '[]')
    return Array.isArray(saved)
      ? saved.filter((x) => typeof x?.id === 'string' && typeof x.label === 'string')
      : []
  } catch {
    return []
  }
}

function App() {
  const [form, setForm] = useState(defaults)
  const [trip, setTrip] = useState<TripResult | null>(null)
  const [preview, setPreview] = useState(false)
  const [history, setHistory] = useState(readHistory)
  const [help, setHelp] = useState(false)
  const [pending, setPending] = useState('')
  const [error, setError] = useState('')
  const [stale, setStale] = useState(false)
  const dialog = useRef<HTMLDialogElement>(null)
  const busy = !!pending
  const home = () => {
    setPreview(false)
    setTrip(null)
    setError('')
    setStale(false)
    window.scrollTo(0, 0)
  }
  function openModal(isHelp: boolean) {
    setHelp(isHelp)
    dialog.current?.showModal()
  }

  // A saved reference always loads the latest server checkpoint, even after a restart.
  async function request(message: string, run: () => Promise<TripResult>) {
    if (busy) return
    setPending(message)
    setError('')
    try {
      const next = await run()
      setStale(false)
      setTrip(next)
      setPreview(false)
      const label =
        next.report?.destination ||
        next.trip?.destination ||
        (next.trip?.origin ? 'From ' + next.trip.origin : 'Trip ' + next.id.slice(0, 6))
      const saved = [{ id: next.id, label }, ...history.filter((x) => x.id !== next.id)]
      setHistory(saved)
      try {
        localStorage.setItem(storageKey, JSON.stringify(saved))
      } catch {
        /* History still works for this tab. */
      }
      window.scrollTo(0, 0)
    } catch (err) {
      if (err instanceof PlannerError && err.status === 409 && trip) setStale(true)
      setError(err instanceof Error ? err.message : 'Please try again.')
      if (trip) window.scrollTo(0, 0)
    } finally {
      setPending('')
    }
  }
  function load(id: string) {
    dialog.current?.close()
    return request('Loading your trip…', () => api('/trips/' + encodeURIComponent(id)))
  }
  function respond(decision: Decision) {
    if (!trip) return
    return request(
      decision.action === 'approve' ? 'Saving your approval…' : 'Updating your plan…',
      () => api('/trips/' + encodeURIComponent(trip.id) + '/resume', resumeBody(trip, decision)),
    )
  }

  return (
    <>
      <header>
        <button className='brand' onClick={home} disabled={busy}>
          <img src='/mark.svg' alt='' />
          wandor
        </button>
        <nav>
          <button aria-label='How it works' onClick={() => openModal(true)}>
            <CircleHelp />
            <span>How it works</span>
          </button>
          <button className='primary' disabled={busy} onClick={() => openModal(false)}>
            <BriefcaseBusiness />
            My trips
          </button>
        </nav>
      </header>
      <main>
        {busy && (
          <div role='status'>
            <LoaderCircle />
            {pending}
          </div>
        )}
        {preview || trip ? (
          <div className='results'>
            <button className='back' disabled={busy} onClick={home}>
              <ArrowLeft />
              Back to planner
            </button>
            {error && (
              <p className='notice' role='alert'>
                {error}
              </p>
            )}
            {stale && trip && (
              <button disabled={busy} className='primary' onClick={() => load(trip.id)}>
                Reload trip
              </button>
            )}
            <FadeContent
              key={trip?.checkpoint || 'sample'}
              className='panel report'
              duration={350}
              initialOpacity={0.45}
            >
              {preview ? (
                <>
                  <p className='eyebrow'>Sample trip</p>
                  <h1>Goa, India</h1>
                  <p>From Bangalore · 2 days · 2 travelers</p>
                  <p className='notice'>This offline example uses fictional places and prices.</p>
                  <Itinerary report={sample} sample />
                </>
              ) : (
                trip && (
                  <fieldset disabled={busy || stale}>
                    <TripView record={trip} respond={respond} reload={() => load(trip.id)} />
                  </fieldset>
                )
              )}
            </FadeContent>
          </div>
        ) : (
          <div className='start'>
            <h1>
              Where to <em>next?</em>
            </h1>
            <p className='intro'>Tell us what you love. Our AI will plan your trip, day by day.</p>
            <FadeContent duration={460} initialOpacity={0.35}>
              <TripForm
                form={form}
                change={(patch) => {
                  setForm({ ...form, ...patch })
                  setError('')
                }}
                busy={busy}
                error={error}
                submit={() =>
                  request('Researching your trip. This can take a few minutes…', () =>
                    api('/trips', makeRequest(form)),
                  )
                }
              />
            </FadeContent>
            <button
              className='sample'
              disabled={busy}
              onClick={() => {
                setError('')
                setPreview(true)
                window.scrollTo(0, 0)
              }}
            >
              <Map />
              Preview sample trip
              <ArrowUpRight />
            </button>
          </div>
        )}
      </main>
      <dialog ref={dialog} aria-labelledby='modal-title'>
        <button className='close' onClick={() => dialog.current?.close()} aria-label='Close'>
          <X />
        </button>
        <h2 id='modal-title'>{help ? 'How it works' : 'My trips'}</h2>
        {help ? (
          <ol>
            <li>
              Enter your details or describe the trip. Leave the destination open to compare
              suggestions.
            </li>
            <li>
              Choose a destination. The research agents look for transport, stays and activities
              within your group budget.
            </li>
            <li>
              Check the sources and prices, request changes, then approve your plan. Nothing is
              booked.
            </li>
          </ol>
        ) : history.length ? (
          history.map((item) => (
            <button key={item.id} className='saved' onClick={() => load(item.id)}>
              {item.label}
              <ArrowUpRight />
            </button>
          ))
        ) : (
          <>
            <h3>No trips saved yet</h3>
            <p>Start a plan to see it here on this browser.</p>
          </>
        )}
      </dialog>
    </>
  )
}
createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
