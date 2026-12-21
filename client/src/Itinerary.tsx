import { useState } from 'react'
import { Check, MapPinned, RefreshCw, BedDouble, Route } from 'lucide-react'
import { describeCost, type TripResult, type Decision, type Report, type Section } from './planner'

function Sources({ urls }: { urls: string[] }) {
  const links = urls.filter((url) => /^https?:\/\//i.test(url))
  return links.length > 0 ? (
    <details>
      <summary>Research sources ({links.length})</summary>
      {links.map((url, i) => (
        <a href={url} key={i} target='_blank' rel='noopener noreferrer'>
          {url}
        </a>
      ))}
    </details>
  ) : null
}

function Price({ budget: b }: { budget: Report['budget'] }) {
  return (
    <div className='estimate'>
      <strong>{describeCost(b.total_min, b.total_max, b.currency)}</strong>
      <span>{b.within_budget ? 'Within' : 'Over'} group budget</span>
    </div>
  )
}

export function Itinerary({ report: r, sample = false }: { report: Report; sample?: boolean }) {
  const b = r.budget
  const stay = r.accommodation
  return (
    <>
      <Price budget={b} />
      <h2>
        <MapPinned />
        Day by day
      </h2>
      {r.days.map((day) => (
        <article key={day.day}>
          <h3>Day {day.day}</h3>
          <p>{day.summary}</p>
          {day.visits.map(({ activity, start }, i) => {
            const a = r.activities[activity]
            return (
              <div className='visit' key={i}>
                <time>{start.slice(0, 5)}</time>
                <div>
                  <strong>{a.name}</strong>
                  <p>{a.description}</p>
                  <small>
                    {[a.location, a.duration_minutes + ' min', a.difficulty, a.accessibility]
                      .filter(Boolean)
                      .join(' · ')}
                  </small>
                </div>
              </div>
            )
          })}
        </article>
      ))}
      {stay && (
        <>
          <h2>
            <BedDouble />
            Stay
          </h2>
          <strong>{stay.name}</strong> · {stay.location}
          <p>
            {describeCost(stay.min_price_per_night, stay.max_price_per_night, stay.currency)} per
            night
          </p>
        </>
      )}
      <h2>
        <Route />
        Getting there and back
      </h2>
      {[...r.transport.outbound.legs, ...r.transport.inbound.legs].map((leg, i) => (
        <p key={i}>
          <strong>
            {leg.origin} → {leg.destination}
          </strong>{' '}
          · {leg.transport_mode}
          {leg.departure_time && ' · ' + leg.departure_time.replace('T', ' ')}
          {leg.duration_minutes && ' · ' + Math.round(leg.duration_minutes) + ' min'}
        </p>
      ))}
      <h2>Group costs</h2>
      {b.expenses.map((x, i) => (
        <div className='cost' key={i}>
          <span>{x.category}</span>
          <span>{describeCost(x.converted_min, x.converted_max, b.currency)}</span>
        </div>
      ))}
      <div className='cost'>
        <strong>Total estimate</strong>
        <strong>{describeCost(b.total_min, b.total_max, b.currency)}</strong>
      </div>
      <p>Budget limit of {describeCost(b.limit, b.limit, b.currency)}</p>
      {b.rates.map((x, i) => (
        <small key={i}>
          1 {x.base} = {x.rate} {x.quote} ({x.date}){' '}
        </small>
      ))}
      {r.warnings.length > 0 && (
        <ul>
          {r.warnings.map((w, i) => (
            <li key={i}>{w}</li>
          ))}
        </ul>
      )}
      {!sample && <Sources urls={r.sources} />}
    </>
  )
}

type Respond = (d: Decision) => void
function Feedback({ clarify, respond }: { clarify: boolean; respond: Respond }) {
  const [message, setMessage] = useState('')
  const [sections, setSections] = useState<Section[]>([])
  const names: Section[] = ['activities', 'hotels', 'transport']
  return (
    <form
      className='feedback'
      onSubmit={(e) => {
        e.preventDefault()
        if (clarify) respond({ action: 'clarify', message: message.trim() })
        else respond({ action: 'revise', message: message.trim(), sections })
      }}
    >
      <label>
        {clarify ? 'Your answer' : 'Your feedback'}
        <textarea
          rows={3}
          required
          maxLength={4000}
          value={message}
          onChange={(e) => setMessage(e.target.value)}
          placeholder={clarify ? 'Add the missing details…' : 'What would you like to change?'}
        />
      </label>
      {!clarify && (
        <>
          <p>Research again (optional)</p>
          <div className='checks'>
            {names.map((name) => (
              <label key={name}>
                <input
                  type='checkbox'
                  checked={sections.includes(name)}
                  onChange={(e) =>
                    setSections(
                      e.target.checked ? [...sections, name] : sections.filter((s) => s !== name),
                    )
                  }
                />
                {name[0].toUpperCase() + name.slice(1)}
              </label>
            ))}
          </div>
        </>
      )}
      <button disabled={!message.trim()} className='secondary'>
        {clarify ? 'Continue' : 'Revise plan'}
      </button>
    </form>
  )
}

const titles = {
  running: 'Research in progress',
  clarify: 'A few more details',
  choose_destination: 'Choose a destination',
  review: 'Review your trip',
  needs_changes: 'Changes needed',
  failed: 'Research paused',
  complete: 'Approved trip',
}

export default function TripView({
  record: t,
  respond,
  reload,
}: {
  record: TripResult
  respond: Respond
  reload: () => void
}) {
  const can = (action: Decision['action']) => t.actions.includes(action)
  return (
    <>
      <p className='eyebrow'>{titles[t.status]}</p>
      <h1>
        {t.report?.destination ||
          t.trip?.destination ||
          (can('choose') ? 'Where to next?' : 'Your trip')}
      </h1>
      {t.trip && (
        <p>
          {[
            t.trip.origin && 'From ' + t.trip.origin,
            t.trip.duration_days && t.trip.duration_days + ' days',
            t.trip.travelers && t.trip.travelers + ' travelers',
          ]
            .filter(Boolean)
            .join(' · ')}
        </p>
      )}
      {t.issues.map((issue, i) => (
        <p className='notice' key={i}>
          {issue}
        </p>
      ))}
      {can('choose') &&
        t.options.map((o, i) => (
          <article key={i}>
            <h2>
              {o.name}, {o.country}
            </h2>
            <p>{o.recommendation_reason}</p>
            <small>
              {o.match_score}% match · {o.highlights.join(' · ')}
            </small>
            <Price budget={o.budget_comparison} />
            <Sources urls={o.sources} />
            <button className='primary' onClick={() => respond({ action: 'choose', choice: i })}>
              Choose {o.name}
            </button>
          </article>
        ))}
      {t.report && <Itinerary report={t.report} />}
      {can('retry') && (
        <button className='primary' onClick={() => respond({ action: 'retry' })}>
          <RefreshCw />
          Retry
        </button>
      )}
      {t.status === 'running' && (
        <button className='secondary' onClick={reload}>
          Reload trip
        </button>
      )}
      {can('approve') && (
        <button className='primary' onClick={() => respond({ action: 'approve' })}>
          <Check />
          Approve plan
        </button>
      )}
      {(can('clarify') || can('revise')) && <Feedback clarify={can('clarify')} respond={respond} />}
    </>
  )
}
