import assert from 'node:assert/strict'

export async function provenance({page,origin,outlet,expect,tokens}){
  const visit=async(who,supply=false)=>{
    await page.goto('about:blank')
    await page.context().addCookies([{url:origin+'/',name:'__Host-bimketha',value:tokens[who],secure:true,httpOnly:true,sameSite:'Strict'}])
    await page.goto(origin+(supply?'/operations.html?supply&outlet='+outlet:'/admin.html?access&outlet='+outlet+'#provenance-policy'))
    await expect(page.getByRole('status')).toContainText('Ready')
  }
  const save=async name=>{
    await page.getByLabel('Decision reason',{exact:true}).fill('Independent review')
    await page.getByRole('button',{name,exact:true}).click()
    await expect(page.getByRole('status')).toContainText('Confirmed by server')
  }
  const act=async(name,fields={})=>{
    const form=page.getByRole('form',{name,exact:true})
    for(const [k,v] of Object.entries(fields))await form.locator('input[name="'+k+'"]').fill(v)
    await page.getByLabel('Action reason').fill('Fixture '+name)
    const request=page.waitForResponse(r=>r.request().method()==='POST'&&r.url().includes('/packaging'))
    await form.getByRole('button').click()
    const response=await request
    assert.equal(response.status(),200,name+' '+await response.text())
    await expect(page.getByRole('status')).toContainText(name+' · ')
  }
  await visit(0)
  const panel=page.locator('#provenance-policy')
  await panel.getByLabel('Require certificate').check()
  await panel.getByLabel('Minimum remaining').fill('45')
  await save('Propose provenance policy')
  await visit(1)
  await save('Approve provenance revision 1')
  await visit(0,true)
  await act('Reserve pack run',{manufactured:'2024-02-10',origin:'Test garden',supplier_record:'internal-vendor',origin_rights:'origin-file',certificate:'QC-certificate',certificate_rights:'document-rights',sku:'TEA1',units:'5'})
  await act('Submit for QC')
  await visit(1,true)
  await act('release',{inspection:'inspected'})
  const href=await page.getByText('Public passport').getAttribute('href')
  const passport=async()=>await (await page.request.get(href)).json()
  const lot=await passport()
  assert.equal(lot.origin,'Test garden')
  assert.equal(lot.recalled,false)
  assert.ok(lot.code.endsWith('-20240210-00001'))
  assert.equal(lot.source,undefined)
  assert.ok(!JSON.stringify(lot).includes('internal-vendor'))
  await act('recall')
  assert.equal((await passport()).recalled,true)
  await page.goto(origin+'/?outlet='+outlet)
  await page.getByText('Check a batch').click()
  await page.getByPlaceholder('Batch code').fill(lot.code)
  await page.getByRole('button',{name:'Check',exact:true}).click()
  await expect(page.getByText('Recalled',{exact:true})).toBeVisible()
  await expect(page.getByText('Origin · Test garden')).toBeVisible()
}
