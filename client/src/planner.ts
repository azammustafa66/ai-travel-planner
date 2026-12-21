export type Section = 'activities' | 'hotels' | 'transport'
export type Action = 'choose' | 'clarify' | 'revise' | 'retry' | 'approve'
type Expense = { category: string; converted_min: string; converted_max: string }
type Leg = {
  transport_mode: string
  origin: string
  destination: string
  departure_time: string | null
  duration_minutes: number | null
}
type Budget = {
  total_min: string
  total_max: string
  currency: string
  limit: string
  within_budget: boolean
  expenses: Expense[]
  rates: { base: string; quote: string; date: string; rate: string }[]
}
export type Report = {
  destination: string
  accommodation: {
    name: string
    location: string
    currency: string
    min_price_per_night: string
    max_price_per_night: string
  } | null
  transport: { outbound: { legs: Leg[] }; inbound: { legs: Leg[] } }
  activities: {
    name: string
    location: string
    duration_minutes: number
    description: string
    accessibility: string | null
    difficulty: string | null
  }[]
  days: { day: number; summary: string; visits: { start: string; activity: number }[] }[]
  budget: Budget
  warnings: string[]
  sources: string[]
}
export type TripResult = {
  id: string
  checkpoint: string
  status:
    | 'running'
    | 'clarify'
    | 'choose_destination'
    | 'review'
    | 'needs_changes'
    | 'failed'
    | 'complete'
  actions: Action[]
  issues: string[]
  trip: {
    destination?: string
    origin?: string
    travelers?: number
    duration_days?: number
    currency?: string
    budget?: string
  } | null
  options: {
    name: string
    country: string
    recommendation_reason: string
    highlights: string[]
    match_score: number
    budget_comparison: Budget
    sources: string[]
  }[]
  report: Report | null
}
export const defaults = {
  mode: 'form' as 'form' | 'text',
  message: '',
  origin: '',
  destination: '',
  timing: 'flexible' as 'flexible' | 'dates',
  month: '',
  start: '',
  end: '',
  duration: 5,
  travelers: 2,
  currency: 'INR',
  budget: '',
  flexibility: 0,
  interests: [] as string[],
  requirements: '',
  style: '',
  stay: '',
  transport: '',
}
export type Form = typeof defaults

export function makeRequest(f: Form) {
  if (f.mode === 'text') {
    if (!f.message.trim()) throw Error('Describe your trip to start planning.')
    return { message: f.message.trim() }
  }
  if (!f.origin.trim()) throw Error('Enter your starting city.')
  if (!Number.isFinite(Number(f.budget)) || Number(f.budget) <= 0)
    throw Error('Enter a positive total budget.')
  if (!Number.isInteger(f.travelers) || f.travelers < 1)
    throw Error('Choose at least one traveler.')
  if (f.timing === 'dates' && (!f.start || !f.end || f.end < f.start))
    throw Error('Choose a departure date and a return on or after that date.')
  if (f.timing === 'flexible' && (!Number.isInteger(f.duration) || f.duration < 1))
    throw Error('Choose a trip length in whole days.')
  return {
    trip: {
      origin: f.origin.trim(),
      destination: f.destination.trim() || undefined,
      ...(f.timing === 'dates'
        ? { start_date: f.start, end_date: f.end }
        : { duration_days: f.duration, travel_month: f.month || undefined }),
      budget: f.budget,
      currency: f.currency,
      travelers: f.travelers,
      budget_flexibility_percent: f.flexibility,
      interests: f.interests,
      travel_style: f.style || undefined,
      accommodation_type: f.stay || undefined,
      transport_preferences: f.transport
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean),
      special_requirements: f.requirements.trim() || undefined,
    },
  }
}
export type Decision = {
  action: Action
  choice?: number
  message?: string
  sections?: Section[]
  trip?: ReturnType<typeof makeRequest>['trip']
}
export function resumeBody(record: TripResult, decision: Decision) {
  if (!record.actions.includes(decision.action))
    throw Error('This decision is no longer available. Reload the trip.')
  return { ...decision, checkpoint: record.checkpoint }
}
export function describeCost(low: string, high: string, currency: string) {
  const money = new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency,
    minimumFractionDigits: 0,
    maximumFractionDigits: 3,
  })
  return [...new Set([low, high].map((x) => money.format(Number(x))))].join(' – ')
}

export class PlannerError extends Error {
  status = 0
}
export async function api(path: string, body?: unknown): Promise<TripResult> {
  let res: Response
  try {
    res = await fetch(
      '/api' + path,
      body
        ? {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body),
          }
        : {},
    )
  } catch {
    throw Error('Could not reach the planner. Check your connection and try again.')
  }
  const data = await res.json().catch(() => null)
  if (!res.ok || !data?.id || !data?.checkpoint) {
    const detail = data?.detail
    let message = Array.isArray(detail) ? detail.map((d) => d.msg).join(' ') : detail
    if (res.status === 503)
      message =
        'Live research needs Gemini and Firecrawl keys in server/.env. Restart the server or try the sample trip.'
    if (res.status === 409)
      message = 'This plan changed or is still running. Reload the trip before continuing.'
    const error = new PlannerError(
      message || 'The planner is unavailable. Check the FastAPI server or try the sample trip.',
    )
    error.status = res.status
    throw error
  }
  return data
}
