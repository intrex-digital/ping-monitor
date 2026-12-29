import { test, expect } from '@playwright/test'

test('public status page loads and sign-in is available', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('PulseMonitor')).toBeVisible()
  await expect(page.getByRole('link', { name: 'Go to Console' })).toBeVisible()
})

test('login page shows credentials and waits for the server to request a TOTP code', async ({
  page,
}) => {
  await page.goto('/login')
  await expect(page.getByLabel('Username')).toBeVisible()
  await expect(page.getByLabel('Password')).toBeVisible()
  await expect(page.getByLabel('Two-factor code')).not.toBeVisible()
})

test('a deep-linked local port scan reaches a terminal result', async ({ page }) => {
  const password = process.env.ADMIN_PASSWORD
  if (!password) {
    test.skip(true, 'ADMIN_PASSWORD is required to exercise the authenticated tool flow')
    return
  }

  await page.goto('/login')
  await page.getByLabel('Username').fill('admin')
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page).toHaveURL(/\/console/)

  await page.goto('/tools?tool=port_scan&target=127.0.0.1&ports=59698')
  await expect(page.getByLabel('Target')).toHaveValue('127.0.0.1')
  await expect(page.getByLabel('Ports or preset')).toHaveValue('59698')
  await page.getByRole('button', { name: 'Scan ports' }).click()

  await expect(page.getByText('Scan complete')).toBeVisible({ timeout: 20_000 })
  await expect(page.getByText('open', { exact: true })).toBeVisible()
})
