import assert from 'node:assert/strict'

export async function roles({page,origin,outlet,expect,tokens}){
  const path=origin+'/api/v1/outlets/'+outlet+'/'
  const sign=async who=>{
    await page.context().addCookies([{url:origin+'/',name:'__Host-bimketha',value:tokens[who],secure:true,httpOnly:true,sameSite:'Strict'}])
    return (await (await page.request.get(origin+'/api/v1/auth/me')).json()).id
  }
  const visit=async who=>{
    await sign(who)
    await page.goto(origin+'/admin.html?access&outlet='+outlet)
    await expect(page.getByRole('status')).toHaveText('Ready')
  }
  const local=ms=>page.evaluate(delta=>{
    const d=new Date(Date.now()+delta)
    return new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,16)
  },ms)
  const field=name=>page.getByLabel(name,{exact:true})
  const save=async(name,url)=>{
    await field('Decision reason').fill('Outlet training')
    const response=page.waitForResponse(path+url)
    await page.getByRole('button',{name,exact:true}).click()
    const res=await response; if(!res.ok()) assert.fail(url+" "+res.status()+" "+(await res.text()).slice(0,150))
    await expect(page.getByRole('status')).toHaveText('Confirmed by server')
    await expect(field("Decision reason")).toHaveValue("")
  }
  const account=await sign(2)
  await visit(0)
  await expect(page.getByRole('combobox',{name:'Permission profile'}).locator('option')).toHaveCount(20)
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  const grants=await (await page.request.get(path+'staff')).json()
  const superId=grants.find(g=>g.role==='super_admin').id
  await save('Allow sensitive access','staff/'+superId+'/boundaries')
  await expect(page.getByText(/Sensitive access · Expires/)).toBeVisible()
  await save('Lock sensitive access','staff/'+superId+'/boundaries')
  await expect(page.getByText(/Sensitive access · Locked/)).toBeVisible()
  await field('Discount limit').fill('3.5')
  await field('POS permission').selectOption('')
  await save('Submit for review','roles/cashier/propose')
  await expect(page.getByText(/Another owner/)).toBeVisible()
  await visit(1)
  await expect(field('Discount limit')).toHaveValue('3.5')
  await save('Approve revision 1','roles/cashier/approve')
  await expect(page.getByText(/Active revision 1/)).toBeVisible()
  await field('Decision reason').fill('Outlet training')
  await field('Account UUID').fill(account)
  await field('Grant expires').fill(await local(86400000))
  await page.getByText(/Additional roles/).click()
  await field('Catalog Editor').check()
  await save('Grant access','staff')
  const team=await (await page.request.get(path+'staff')).json()
  const user=team.find(g=>g.account===account)
  await field('Decision reason').fill('Duty')
  const row=page.locator('article').filter({hasText:account})
  await row.getByText(/Change access scope/).click()
  await row.getByText(/Shift & warehouse permissions/).click()
  await row.getByLabel('Warehouse bins').fill('A')
  await row.getByLabel('POS device').fill('T1')
  await row.getByLabel('Shift starts').fill(await local(-3600000))
  await row.getByLabel('Shift ends').fill(await local(3600000))
  await save('Save access scope','staff/'+user.id+'/boundaries')
  await expect(row.getByText(/Change access scope · T1 · A/)).toBeVisible()
  await visit(2)
  assert.equal((await page.request.get(path+'pos')).status(),403)
  await save('Catalog Editor','switch-role')
  assert.equal((await page.request.get(path+'catalog/categories')).status(),200)
  await expect(page.getByRole('heading',{name:'Roles & permissions'})).toHaveCount(0)
  await sign(0)
  await page.goto(origin+'/controls.html?policies=1&outlet='+outlet)
  for(let i=1;i<=14;i++){
    const id='D'+String(i).padStart(2,'0')
    await page.getByLabel('Policy decision').selectOption(id)
    await expect(page.getByRole('status')).toHaveText('Ready')
    await page.getByRole('button',{name:'Load recommended terms'}).click()
    await expect(field('Reference')).toHaveValue(id+'-sample-v1')
    await expect(field('Starts')).toHaveValue('')
    await field('Starts').fill('2026-01-01')
    await field('Ends').fill('2026-12-31')
    await field('Reason').fill('Sandbox review')
    if(id==='D08'){
      await expect(field('Tender allocation')).toHaveValue(/exchange/)
      await field('Differences').fill('Review price differences before exchange')
    }
    const saved=page.waitForResponse(r=>r.url()===path+'commercial/'+id && r.request().method()==='POST')
    await page.getByRole('button',{name:'Save draft'}).click()
    assert((await saved).ok(),id)
    await expect(page.getByRole('status')).toHaveText('Saved · draft')
    const history=await (await page.request.get(path+'commercial/'+id)).json()
    assert.equal(history.live_enabled,false)
    assert.equal(history.events.length,1)
    const plan=history.events[0].plan
    assert.deepEqual(Object.keys(plan.terms).sort(),history.fields.sort())
    if(id==='D08')assert.equal(plan.terms.Differences,'Review price differences before exchange')
    if(id==='D03')assert.equal(plan.mode,'disabled')
  }
}
