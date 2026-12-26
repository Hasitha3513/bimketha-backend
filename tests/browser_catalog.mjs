import {createRequire} from 'node:module'
import {readFileSync} from 'node:fs'
import assert from 'node:assert/strict'
const { chromium, expect } = createRequire(process.cwd() + '/package.json')('@playwright/test')
const [origin, outlet, mode, email, code, batch, source] = process.argv.slice(2)
const browser = await chromium.launch()
try {
  const page = await browser.newPage({ignoreHTTPSErrors:true, viewport:{width:390,height:844}})
  page.setDefaultTimeout(6000)
  const url = origin + '/catalog.html?outlet=' + outlet
  await page.goto(url)
  if (mode === 'review' || mode === 'recalled') {
    await page.goto(url + '&product=black')
    await expect(page.getByText('Out of stock')).toBeVisible()
    await expect(page.getByText('Add to bag')).toBeDisabled()
    await page.getByText('Check a batch').click()
    await page.getByPlaceholder('Batch code').fill(batch)
    await page.getByRole('button',{name:'Check',exact:true}).click()
    if (mode === 'review') {
      await expect(page.getByText('Batch not found')).toBeVisible()
    } else {
      await expect(page.getByText('Recalled',{exact:true})).toBeVisible()
      await expect(page.getByText(source,{exact:false})).toBeVisible()
    }
  } else if (mode !== 'open') {
    await expect(page.getByText('No products found')).toBeVisible()
    await page.goto(url + '&product=black')
    await expect(page.getByText('Product unavailable')).toBeVisible()
    await expect(page.locator('article')).toHaveCount(0)
  } else {
    const price = page.locator('article strong')
    await expect(price).toHaveText('LKR 1600')
    await page.getByRole('heading',{name:'Tea'}).click()
    await expect(price).toHaveText('LKR 1600')
    await expect(page.getByText('Available · 9')).toBeVisible()
    await page.getByText('Add to bag').click()
    await page.getByPlaceholder('Email',{exact:true}).fill(email)
    await page.getByText('Sign in').click()
    const input = page.getByPlaceholder('Email code')
    await input.waitFor()
    await input.fill(readFileSync(code,'utf8'))
    await page.getByText('Verify').click()
    await expect(page.getByText('Sign out')).toBeVisible()
    await expect(page.getByText('1 × LKR 1600',{exact:false})).toBeVisible()
    assert(await page.evaluate(()=>document.documentElement.scrollWidth <= innerWidth))
    await page.getByText('සිංහල').click()
    await expect(page.getByRole('heading',{name:'තේ'})).toBeVisible()
    await page.getByText('தமிழ்').click()
    await expect(page.getByRole('heading',{name:'தேயிலை'})).toBeVisible()
    await page.route('**/api/v1/products/**',route=>route.abort())
    await page.goto(url + '&product=black')
    await expect(page.getByText('Catalog unavailable',{exact:false})).toBeVisible()
    await expect(page.locator('article')).toHaveCount(0)
  }
} finally { await browser.close() }
