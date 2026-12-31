export async function collection({page,origin,outlet,expect,tokens}){
  const staff='/admin.html?access&outlet='+outlet+'#collection-policy'
  const visit=async(who,url)=>{
    await page.goto('about:blank')
    await page.context().addCookies([{url:origin+'/',name:'__Host-bimketha',value:tokens[who],secure:true,httpOnly:true,sameSite:'Strict'}])
    await page.goto(origin+url)
  }
  const status=text=>expect(page.getByRole('status')).toContainText(text)
  const policy=async name=>{
    await page.getByLabel('Decision reason',{exact:true}).fill('Test collection controls')
    await page.getByRole('button',{name,exact:true}).click()
    await status('Confirmed by server')
  }
  await visit(0,staff)
  const box=page.locator('#collection-policy')
  await box.getByLabel('Hold hours').fill('36')
  await policy('Propose collection policy')
  await visit(1,staff)
  await policy('Approve collection revision 1')
  await expect(box.locator('summary').first()).toContainText('Approved v1')
  const shop=(process.env.BIMKETHA_API_BUILD==='1'?'/?outlet=':'/catalog.html?outlet=')+outlet+'&product=black'
  await visit(2,shop)
  await page.getByText('Add to bag').first().click()
  await page.getByText('Bag · 1',{exact:true}).click()
  await page.getByText('Review order').click()
  await page.getByText('Place test order').click()
  await page.getByText('Simulate payment').click()
  await expect(page.getByText('View test invoice')).toBeVisible()
  const desk='/operations.html?delivery&outlet='+outlet
  async function move(name,fields={}){
    const form=page.locator('form[aria-label="'+name+'"]')
    for(const [k,v] of Object.entries({...fields,reason:'Fixture '+name}))await form.locator('[name="'+k+'"]').fill(v)
    await form.getByRole('button').click()
    await expect(form).toHaveCount(0)
  }
  await visit(3,desk)
  await move('Pick')
  await move('Pack')
  await expect(page.locator('.deliveryDesk article')).toContainText('36 h hold')
  await visit(2,shop)
  await page.getByText('Bag · 0',{exact:true}).click()
  await page.getByLabel('Delegate reference').fill('Collector A')
  await page.getByText('Get pickup code').click()
  const code=await page.locator('.orderLine code').innerText()
  await visit(3,desk)
  await move('Collect',{pickup_code:code,delegate:'Collector A',proof:'Proof 01'})
  await expect(page.locator('.deliveryDesk article')).toContainText('delivered')
}
