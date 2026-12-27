import { test, expect } from '@playwright/test'

test('public status page loads and sign-in is available', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('PulseMonitor')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Go to Console' })).toBeVisible()
})

test('login page accepts role and TOTP fields', async ({ page }) => {
  await page.goto('/login')
  await expect(page.getByLabel('Username (optional)')).toBeVisible()
  await expect(page.getByLabel('Password')).toBeVisible()
  await expect(page.getByLabel('Two-factor code (if enabled)')).toBeVisible()
})
