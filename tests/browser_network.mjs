import assert from 'node:assert/strict'

export async function network({page,origin,outlet,expect,tokens}){
  const visit=async who=>{
    await page.context().addCookies([{url:origin+'/',name:'__Host-bimketha',value:tokens[who],secure:true,httpOnly:true,sameSite:'Strict'}])
    const api=origin+'/api/v1/'
    const endpoint=who<2?'outlets/'+outlet+'/partners':'partners?outlet='+outlet
    const [profile,desk]=await Promise.all([
      page.waitForResponse(api+'auth/me'),
      page.waitForResponse(api+endpoint),
      page.goto(origin+'/partners.html?outlet='+outlet+(who<2?'&staff=1':''))
    ])
    assert.equal(profile.status(),200)
    assert.equal(desk.status(),200)
    const actor=await profile.json()
    await expect(page.getByText('Account ID · '+actor.id,{exact:true})).toBeVisible()
  }
  const button=(name,scope=page)=>scope.getByRole('button',{name,exact:true})
  const request=async(name,fields={},scope=page)=>{
    const form=scope.locator('form').filter({has:button(name)})
    for(const [k,v] of Object.entries({...fields,reason:'Test'})){
      const input=form.locator('[name='+k+']')
      if(await input.evaluate(x=>x.tagName==='SELECT'))await input.selectOption(v)
      else await input.fill(v)
    }
    const response=page.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/partners'))
    await button(name,scope).click()
    const r=await response
    assert.equal(r.status(),200,name+' '+await r.text())
    await expect(page.locator('fieldset')).toBeEnabled()
    return r.json()
  }
  const detail=async text=>{
    const summary=page.locator('summary').filter({hasText:text}).first()
    await summary.click()
    return summary.locator('..')
  }
  const review=async kind=>{
    await visit(1)
    const row=await detail(kind+' · pending')
    await request('Approve',{},row)
    await request('Post')
  }
  const apply=async kind=>{
    await visit(2)
    await detail('Apply or renew')
    const a=await request('Submit application',{kind,name:'Demo business',territory:'North',evidence:crypto.randomUUID()})
    await review('apply')
    await visit(0)
    await detail('Propose agreement')
    await page.getByLabel('Verified application').selectOption(a.id)
    const fields=kind!=='trade'?{rate:'5'}:{slug:'black',sku:'TEA1',credit:'3500',price:'400',minimum:'5',days:'7'}
    await request('Submit for review',{starts:'2020-01-01',ends:'2099-12-31',...fields})
    await review('agreement')
    await visit(2)
    await expect(page.getByText(kind+' · Revision 1 · Enabled',{exact:true})).toBeVisible()
  }
  await visit(3)
  const buyer=(await page.getByText(/^Account ID/).innerText()).split(' · ')[1]
  await apply('agent')
  await expect(page.getByText('Open storefront')).toHaveCount(0)
  await detail('Storefront moderation')
  await request('Submit public profile',{name:'Northern tea'})
  await review('store')
  await visit(2)
  await expect(page.getByText('Open storefront')).toBeVisible()
  await detail('New lead')
  await request('Save lead',{buyer,due:'2090-01-01'})
  const lead=await detail('lead · posted')
  await request('Record follow-up',{due:'2090-01-02',stage:'qualified'},lead)
  await request('Request sample',{slug:'black',sku:'TEA1',units:'1'},lead)
  await review('sample')
  await visit(2)
  await detail('sample · posted')
  await button('Return sample for review').click()
  await expect(page.getByRole('status')).toContainText('sample return · pending')
  await review('sample return')
  await apply('trade')
  await request('Request wholesale quote',{units:'8',expires:'2090-01-01'})
  await review('quote')
  await visit(2)
  await detail('quote · posted')
  await button('Place distributor order').click()
  await expect(page.getByRole('status')).toContainText('commit · pending')
  await review('commit')
  await visit(0)
  await detail('commit · posted')
  await button('Prepare invoice').click()
  await expect(page.getByRole('status')).toContainText('invoice · pending')
  await review('invoice')
  await visit(0)
  await detail('invoice · posted')
  await request('Allocate payment',{amount:'1000'})
  await review('payment')
  await visit(2)
  await expect(page.getByText(/2200.00 due/)).toBeVisible()
  await apply('franchise')
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
}
