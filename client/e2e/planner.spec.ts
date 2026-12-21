import { test, expect, type Page } from '@playwright/test'
import sample from '../src/sample.json' with { type: 'json' }
import { mkdirSync } from 'node:fs'

const evidence = 'docs/evidence'
mkdirSync(evidence, { recursive: true })
const snapshot = {
  id: 'test-id',
  trip: { origin: 'Bangalore', travelers: 2, duration_days: 2 },
  options: [],
  report: null,
  issues: [],
}
const approved = { ...snapshot, status: 'complete', actions: [], checkpoint: 'c3', report: sample }
async function noOverflow(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(
    true,
  )
}
for (const [width, height] of [
  [1440, 900],
  [390, 844],
]) {
  test('planner ' + width, async ({ page }) => {
    await page.setViewportSize({ width, height })
    await page.emulateMedia({ reducedMotion: 'reduce' })
    await page.goto('/')
    await expect(page.getByRole('heading', { name: 'Where to next?' })).toBeVisible()
    await page.evaluate(() => document.fonts.ready)
    await noOverflow(page)
    expect(await page.evaluate(() => document.documentElement.scrollHeight)).toBeLessThanOrEqual(
      height,
    )
    await expect(page.locator('.fade-content')).toHaveCSS('opacity', '1')
    await page.screenshot({ path: evidence + '/' + width + 'x' + height + '.png', fullPage: true })
    await page.keyboard.press('Tab')
    expect(await page.evaluate(() => document.activeElement?.matches(':focus-visible'))).toBe(true)
    await page.getByRole('button', { name: 'My trips' }).click()
    await expect(page.getByText('No trips saved yet')).toBeVisible()
    await page.keyboard.press('Escape')
    await page.getByRole('button', { name: 'Preview sample trip' }).click()
    await expect(
      page.getByRole('article').getByText('Maritime exhibit', { exact: true }),
    ).toBeVisible()
    await noOverflow(page)
    await page.screenshot({ path: evidence + '/sample-' + width + '.png', fullPage: true })
    await page.getByRole('button', { name: 'Back to planner' }).click()
    await page.getByRole('button', { name: 'More preferences' }).click()
    await noOverflow(page)
    await page.getByRole('button', { name: 'Exact dates' }).click()
    await expect(page.getByLabel('Return date')).toBeVisible()
    await noOverflow(page)
  })
}

test('form submits, pauses, selects, revises and approves', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  const calls: any[] = []
  await page.route('**/api/trips**', async (route) => {
    if (route.request().method() === 'GET') return route.fulfill({ json: approved })
    calls.push(route.request().postDataJSON())
    const choices = {
      ...snapshot,
      status: 'choose_destination',
      actions: ['choose', 'revise'],
      checkpoint: 'c1',
      options: [
        {
          name: 'Goa',
          country: 'India',
          highlights: ['Nature'],
          recommendation_reason: 'A break by the sea.',
          budget_comparison: sample.budget,
          match_score: 87,
          sources: sample.sources,
        },
      ],
    }
    const draft = {
      ...snapshot,
      report: sample,
      status: 'review',
      actions: ['revise', 'approve'],
      checkpoint: 'c' + calls.length,
    }
    return route.fulfill({
      json: calls.length === 1 ? choices : calls.length === 4 ? approved : draft,
    })
  })
  await page.goto('/')
  await page.getByPlaceholder('Starting city').fill('Bangalore')
  await page.getByPlaceholder('30,000').fill('18000')
  await page.getByRole('button', { name: 'Nature' }).click()
  await page.getByRole('button', { name: 'Plan my trip' }).click()
  await page.getByRole('button', { name: 'Choose Goa' }).click()
  await expect(
    page.getByRole('article').getByText('Maritime exhibit', { exact: true }),
  ).toBeVisible()
  await page.getByLabel('Your feedback').fill('More walking')
  await page.getByLabel('Activities', { exact: true }).check()
  await page.getByRole('button', { name: 'Revise plan' }).click()
  await expect(page.getByLabel('Your feedback')).toHaveValue('')
  await page.getByRole('button', { name: 'Approve plan' }).click()
  await expect(page.getByText('Approved trip')).toBeVisible()
  expect(calls[0].trip.interests).toEqual(['Nature'])
  expect(calls[1]).toEqual({ action: 'choose', choice: 0, checkpoint: 'c1' })
  expect(calls[2].sections).toEqual(['activities'])
  expect(calls[3].checkpoint).toEqual('c3')
  await page.reload()
  await page.getByRole('button', { name: 'My trips' }).click()
  await page.getByRole('button', { name: /Goa/ }).click()
  await expect(page.getByText('Approved trip')).toBeVisible()
  await noOverflow(page)
})

test('retains text through failure and requests missing details', async ({ page }) => {
  let first = true
  await page.route('**/api/trips', async (route) => {
    if (first) {
      first = false
      return route.fulfill({ status: 503, json: {} })
    }
    return route.fulfill({
      json: {
        ...snapshot,
        status: 'clarify',
        issues: ['Where are you starting from?'],
        actions: ['clarify'],
        checkpoint: 'c1',
      },
    })
  })
  await page.goto('/')
  await page.getByRole('button', { name: 'Describe my trip' }).click()
  await page.getByLabel('Trip description').fill('Take me to Goa')
  await page.getByRole('button', { name: 'Plan my trip' }).click()
  await expect(page.getByRole('alert')).toContainText('server/.env')
  await expect(page.getByLabel('Trip description')).toHaveValue('Take me to Goa')
  await page.getByRole('button', { name: 'Plan my trip' }).click()
  await expect(page.getByText('Where are you starting from?')).toBeVisible()
})

test('research blocks duplicate submissions, then allows retry and stale plan recovery', async ({
  page,
}) => {
  let finish!: () => void
  const pending = new Promise<void>((resolve) => {
    finish = resolve
  })
  await page.route('**/api/trips**', async (route) => {
    const req = route.request()
    if (req.method() === 'GET')
      return route.fulfill({
        json: {
          ...snapshot,
          report: sample,
          checkpoint: 'new',
          status: 'needs_changes',
          actions: ['revise'],
          issues: ['Review the budget.'],
        },
      })
    if (req.url().endsWith('/resume')) return route.fulfill({ status: 409, json: {} })
    await pending
    return route.fulfill({
      json: {
        ...snapshot,
        status: 'failed',
        actions: ['retry'],
        issues: ['Check your connection.'],
        checkpoint: 'old',
      },
    })
  })
  await page.goto('/')
  await page.getByRole('button', { name: 'Describe my trip' }).click()
  await page.getByLabel('Trip description').fill('A trip to Goa')
  const submit = page.getByRole('button', { name: 'Plan my trip' })
  await submit.click()
  await expect(submit).toBeDisabled()
  await expect(page.getByRole('status')).toContainText('Researching')
  finish()
  await page.getByRole('button', { name: 'Retry' }).click()
  await expect(page.getByRole('alert')).toContainText('Reload')
  await page.getByRole('button', { name: 'Reload trip' }).click()
  await expect(page.getByText('Review the budget.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Approve plan' })).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Revise plan' })).toBeVisible()
  await expect(page.locator('.fade-content').first()).toHaveCSS('opacity', '1')
})

test('Vite and FastAPI plan a trip offline and reopen its saved checkpoint', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Describe my trip' }).click()
  await page
    .getByLabel('Trip description')
    .fill('Two days from Bangalore for two travelers. INR 18000 total, interested in history.')
  await page.getByRole('button', { name: 'Plan my trip' }).click()
  await page.getByRole('button', { name: 'Choose Goa' }).click()
  await expect(page.getByText('₹9,380 – ₹11,640').first()).toBeVisible()
  await page.getByRole('button', { name: 'Approve plan' }).click()
  await expect(page.getByText('Approved trip')).toBeVisible()
  await page.reload()
  await page.getByRole('button', { name: 'My trips' }).click()
  await page.getByRole('button', { name: 'Goa' }).click()
  await expect(page.getByText('Approved trip')).toBeVisible()
})
