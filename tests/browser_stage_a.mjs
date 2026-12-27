import assert from 'node:assert/strict'

export async function stageA({page,origin,outlet,expect,tokens}){
  const root=origin+'/api/v1/outlets/'+outlet+'/'
  const panel=origin+'/operations.html?outlet='+outlet
  async function visit(who,url=panel){
    await page.context().addCookies([{url:origin+'/',name:'__Host-bimketha',value:tokens[who],secure:true,httpOnly:true,sameSite:'Strict'}])
    await page.goto(url)
    if(url===panel)await expect(page.getByRole('status')).toHaveText('Ready')
  }
  const rows=page.locator('details[data-operation]')
  async function open(kind,state){
    const row=rows.filter({has:page.locator('summary').filter({hasText:new RegExp('^'+kind+' · .* · '+state+'$')})}).first()
    if(await row.getAttribute('open')===null)await row.locator('summary').click()
    return row
  }
  async function act(row,name){
    await page.getByLabel('Action reason',{exact:true}).fill('Stage A verification')
    const response=page.waitForResponse(r=>r.url()===root+'operations'&&r.request().method()==='POST')
    await row.locator('button').filter({hasText:new RegExp('^'+name+'$','i')}).click()
    const result=await response
    assert.equal(result.status(),200)
    const {id,state}=await result.json()
    await expect(page.locator('details[data-operation="'+id+'"] summary')).toContainText(' · '+state)
    await expect(page.getByLabel('Action reason',{exact:true})).toHaveValue('')
    await expect(page.locator('fieldset').filter({has:rows})).toBeEnabled()
  }
  await visit(2,origin+'/?account&outlet='+outlet)
  const buyer=(await (await page.request.get(origin+'/api/v1/auth/me')).json()).id
  await visit(0)
  for(let i=0;i<2;i++){
    const row=await open('quote','draft')
    await row.getByLabel('Buyer account UUID').fill(buyer)
    await act(row,'Submit recipient for review')
  }
  await visit(1)
  for(let i=0;i<2;i++)await act(await open('quote','addressed'),'Approve recipient')
  await visit(0)
  for(let i=0;i<2;i++)await act(await open('quote','cleared'),'Issue quotation')
  await visit(2,origin+'/?account&outlet='+outlet)
  await page.getByText('My quotations (2)').click()
  for(let i=1;i<=2;i++){
    await page.getByText('Confirm receipt',{exact:true}).first().click()
    await expect(page.getByText('Receipt confirmed',{exact:true})).toHaveCount(i)
  }
  await page.reload()
  await page.getByText('My quotations (2)').click()
  await expect(page.getByText('Receipt confirmed',{exact:true})).toHaveCount(2)
  await visit(0)
  const employee=await open('employee','active')
  const staff=(await (await page.request.get(root+'staff')).json()).find(g=>g.role==='warehouse')
  await employee.getByLabel('Staff account').selectOption(staff.account)
  await act(employee,'Link employee')
  await expect(employee.getByText('Matched',{exact:true})).toBeVisible()
  const revoke=await page.request.post(root+'staff/'+staff.id+'/revoke',{headers:{Origin:origin,'X-Bimketha-CSRF':'1'},data:{reason:'End assignment'}})
  assert.equal(revoke.status(),204)
  await visit(0)
  await expect((await open('employee','active')).getByText('Revoked',{exact:true})).toBeVisible()
  const asset=await open('asset','posted')
  await asset.getByLabel('Depreciation month').fill('2026-01')
  await act(asset,'Prepare depreciation')
  await visit(1)
  await act(await open('depreciation','pending'),'approve')
  await visit(0)
  await act(await open('depreciation','approved'),'post')
  await visit(0)
  const budget=await open('budget','active')
  await expect(budget.getByText('Posted spending').locator('+ dd')).toHaveText('13.33')
  await expect(budget.getByText('Remaining budget').locator('+ dd')).toHaveText('-3.33')
}
