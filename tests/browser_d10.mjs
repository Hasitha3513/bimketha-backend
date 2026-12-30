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
  const field=name=>page.getByLabel(name,{exact:true})
  const save=async(name,url)=>{
    await field('Decision reason').fill('Outlet training')
    const response=page.waitForResponse(path+url)
    await page.getByRole('button',{name,exact:true}).click()
    assert((await response).ok(),url)
    await expect(page.getByRole('status')).toHaveText('Confirmed by server')
  }
  const account=await sign(2)
  await visit(0)
  await expect(page.getByRole('combobox',{name:'Permission profile'}).locator('option')).toHaveCount(20)
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))
  await field('POS permission').selectOption('')
  await save('Submit for review','roles/cashier/propose')
  await expect(page.getByText(/Another owner/)).toBeVisible()
  await visit(1)
  await save('Approve revision 1','roles/cashier/approve')
  await expect(page.getByText(/Active revision 1/)).toBeVisible()
  await field('Decision reason').fill('Outlet training')
  await field('Account UUID').fill(account)
  await field('Grant expires').fill(new Date(Date.now()+86400000).toISOString().slice(0,16))
  await page.getByText(/Additional roles/).click()
  await field('Catalog Editor').check()
  await save('Grant access','staff')
  await visit(2)
  assert.equal((await page.request.get(path+'pos')).status(),403)
  await save('Catalog Editor','switch-role')
  assert.equal((await page.request.get(path+'catalog/categories')).status(),200)
  await expect(page.getByRole('heading',{name:'Roles & permissions'})).toHaveCount(0)
}
