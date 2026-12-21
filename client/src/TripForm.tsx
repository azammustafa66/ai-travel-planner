import { useState } from 'react'
import {
  ArrowRight,
  CalendarDays,
  ChevronDown,
  Compass,
  Landmark,
  Leaf,
  MapPin,
  Minus,
  Mountain,
  Palmtree,
  PenLine,
  Plus,
  SlidersHorizontal,
  Users,
  Utensils,
} from 'lucide-react'
import type { Form } from './planner'

const interests = {
  Nature: Leaf,
  Beaches: Palmtree,
  Food: Utensils,
  Culture: Landmark,
  Adventure: Mountain,
}
const currencies = ['INR', 'USD', 'EUR', 'GBP', 'AED', 'AUD', 'CAD', 'JPY', 'SGD', 'THB']

function Counter({
  value,
  label,
  unit,
  onChange,
}: {
  value: number
  label: string
  unit: string
  onChange: (n: number) => void
}) {
  return (
    <div className='counter field'>
      {unit === 'day' ? <CalendarDays /> : <Users />}
      <input
        type='number'
        min='1'
        required
        aria-label={label}
        value={value || ''}
        onChange={(e) => onChange(Number(e.target.value))}
      />
      <span>
        {unit}
        {value === 1 ? '' : 's'}
      </span>
      <button
        type='button'
        aria-label={'Remove one ' + unit}
        disabled={value <= 1}
        onClick={() => onChange(value - 1)}
      >
        <Minus />
      </button>
      <button type='button' aria-label={'Add one ' + unit} onClick={() => onChange(value + 1)}>
        <Plus />
      </button>
    </div>
  )
}

type Props = {
  form: Form
  change: (change: Partial<Form>) => void
  submit: () => void
  busy: boolean
  error: string
}
export default function TripForm({ form: f, change, submit, busy, error }: Props) {
  const [more, setMore] = useState(false)
  const flexible = f.timing === 'flexible'
  return (
    <form
      className='panel planner'
      onSubmit={(e) => {
        e.preventDefault()
        submit()
      }}
    >
      <fieldset disabled={busy}>
        <div className='modes'>
          <button
            type='button'
            aria-pressed={f.mode === 'form'}
            onClick={() => change({ mode: 'form' })}
          >
            <SlidersHorizontal />
            Trip details
          </button>
          <button
            type='button'
            aria-pressed={f.mode === 'text'}
            onClick={() => change({ mode: 'text' })}
          >
            <PenLine />
            Describe my trip
          </button>
        </div>
        {f.mode === 'text' ? (
          <div className='text-entry'>
            <textarea
              maxLength={4000}
              rows={5}
              aria-label='Trip description'
              placeholder='Plan 5 days from Mumbai for two people with a total budget of ₹30,000. We love beaches, local cafés and quiet places. Where should we go?'
              value={f.message}
              onChange={(e) => change({ message: e.target.value })}
            />
            <p>Include your starting city, group size, dates or duration, and total budget.</p>
          </div>
        ) : (
          <>
            <div className='fields'>
              <label>
                From
                <div className='field'>
                  <MapPin />
                  <input
                    required
                    value={f.origin}
                    placeholder='Starting city'
                    onChange={(e) => change({ origin: e.target.value })}
                  />
                </div>
              </label>
              <label>
                Destination <span className='hint'>(optional)</span>
                <div className='field'>
                  <Compass />
                  <input
                    placeholder='Suggest a place'
                    value={f.destination}
                    onChange={(e) => change({ destination: e.target.value })}
                  />
                </div>
              </label>
              <div className={flexible ? 'schedule' : 'wide'}>
                <div className='label-row'>
                  {flexible ? 'Duration' : 'Travel dates'}
                  <button
                    className='link'
                    type='button'
                    onClick={() => change({ timing: flexible ? 'dates' : 'flexible' })}
                  >
                    {flexible ? 'Exact dates' : 'Flexible dates'}
                  </button>
                </div>
                {flexible ? (
                  <Counter
                    label='Duration in days'
                    unit='day'
                    value={f.duration}
                    onChange={(duration) => change({ duration })}
                  />
                ) : (
                  <div className='dates'>
                    <label>
                      Departure date
                      <input
                        type='date'
                        required
                        value={f.start}
                        onChange={(e) => change({ start: e.target.value })}
                      />
                    </label>
                    <label>
                      Return date
                      <input
                        type='date'
                        required
                        min={f.start}
                        value={f.end}
                        onChange={(e) => change({ end: e.target.value })}
                      />
                    </label>
                  </div>
                )}
              </div>
              <div>
                Travelers
                <Counter
                  label='Travelers'
                  unit='traveler'
                  value={f.travelers}
                  onChange={(travelers) => change({ travelers })}
                />
              </div>
              <div className='money'>
                <label htmlFor='budget'>
                  Total budget <span className='hint'>(whole group)</span>
                </label>
                <div className='field'>
                  <select
                    aria-label='Currency'
                    value={f.currency}
                    onChange={(e) => change({ currency: e.target.value })}
                  >
                    {currencies.map((c) => (
                      <option key={c} value={c}>
                        {c === 'INR' ? '₹ INR' : c}
                      </option>
                    ))}
                  </select>
                  <input
                    id='budget'
                    inputMode='decimal'
                    required
                    placeholder='30,000'
                    value={f.budget}
                    onChange={(e) => change({ budget: e.target.value.replaceAll(',', '') })}
                  />
                </div>
              </div>
            </div>
            <div className='interest-label'>
              Interests <span className='hint'>(optional)</span>
            </div>
            <div className='chips'>
              {Object.entries(interests).map(([name, Icon]) => {
                const chosen = f.interests.includes(name)
                return (
                  <button
                    key={name}
                    type='button'
                    aria-pressed={chosen}
                    onClick={() =>
                      change({
                        interests: chosen
                          ? f.interests.filter((v) => v !== name)
                          : [...f.interests, name],
                      })
                    }
                  >
                    <Icon />
                    {name}
                  </button>
                )
              })}
            </div>
            {more && (
              <div className='fields extras' id='preferences'>
                {flexible && (
                  <label>
                    Travel month
                    <input
                      type='month'
                      value={f.month}
                      onChange={(e) => change({ month: e.target.value })}
                    />
                  </label>
                )}
                <label>
                  Budget flexibility
                  <select
                    value={f.flexibility}
                    onChange={(e) => change({ flexibility: Number(e.target.value) })}
                  >
                    {[0, 5, 10, 20].map((n) => (
                      <option key={n} value={n}>
                        {n ? 'Up to ' + n + '% more' : 'Strict limit'}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Travel style
                  <select value={f.style} onChange={(e) => change({ style: e.target.value })}>
                    <option value=''>Any style</option>
                    <option value='budget'>Budget</option>
                    <option value='mid_range'>Mid-range</option>
                    <option value='luxury'>Luxury</option>
                  </select>
                </label>
                <label>
                  Stay
                  <select value={f.stay} onChange={(e) => change({ stay: e.target.value })}>
                    <option value=''>Any stay</option>
                    {['Hotel', 'Hostel', 'Resort', 'Homestay', 'Apartment'].map((s) => (
                      <option key={s} value={s.toLowerCase()}>
                        {s}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Transport
                  <input
                    value={f.transport}
                    placeholder='Train, bus'
                    onChange={(e) => change({ transport: e.target.value })}
                  />
                </label>
                <label className='wide'>
                  Special requirements
                  <input
                    value={f.requirements}
                    placeholder='Accessibility, dietary needs…'
                    onChange={(e) => change({ requirements: e.target.value })}
                  />
                </label>
              </div>
            )}
          </>
        )}
        {error && (
          <p className='notice' role='alert'>
            {error}
          </p>
        )}
        <div className='actions'>
          {f.mode === 'form' && (
            <button
              type='button'
              className='more'
              aria-expanded={more}
              onClick={() => setMore(!more)}
            >
              More preferences
              <ChevronDown />
            </button>
          )}
          <button className='primary' type='submit'>
            Plan my trip
            <ArrowRight />
          </button>
        </div>
      </fieldset>
    </form>
  )
}
