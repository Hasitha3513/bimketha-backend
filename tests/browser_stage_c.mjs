import assert from 'node:assert/strict'

export async function stageC({page,browser,origin,outlet,expect,tokens,cases}){
  const url=origin+'/admin.html?outlet='+outlet+'#records?module='
  const root=origin+'/api/v1/'
  const reviewer=await browser.newPage({ignoreHTTPSErrors:true})
  const reason=p=>p.getByLabel('Action reason',{exact:true})
  for(const [i,p] of [page,reviewer].entries()){
    await p.context().addCookies([{url:origin+'/',name:'__Host-bimketha',value:tokens[i],secure:true,httpOnly:true,sameSite:'Strict'}])
    await p.goto(url+cases[0].code)
    await expect(p.getByRole('status')).toHaveText('Ready')
  }
  async function action(p,record,command){
    const item=p.locator('details[data-record="'+record.id+'"]')
    await expect(item.locator('summary')).toContainText(record.state)
    if(await item.getAttribute('open')===null)await item.locator('summary').click()
    await expect(item.getByText(record.assessment.summary,{exact:true})).toBeVisible()
    await reason(p).fill('Stage C '+command)
    const pending=p.waitForResponse(r=>r.url()===root+'records/'+record.id+'/'+(command==='approve'?'review':'submit'))
    await item.getByRole('button',{name:new RegExp('^'+command+'$','i')}).click()
    const response=await pending
    assert.equal(response.status(),200,record.code+' '+command)
    await expect(reason(p)).toHaveValue('')
    return response.json()
  }
  assert.equal(cases.length,101)
  for(const data of cases){
    const {code,source}=data
    await page.goto(url+code)
    const form=page.locator('form[data-workspace="'+code+'"]')
    await expect(form.locator('[name=proof]')).toBeEnabled()
    await page.locator('select[name=business_id]').selectOption(source.id)
    await reason(page).fill('Link '+code)
    const saved=page.waitForResponse(r=>r.url()===root+'outlets/'+outlet+'/records'&&r.request().method()==='POST')
    await form.evaluate((f,d)=>{
      for(const [key,value] of Object.entries(d.fields)){
        const input=f.elements.namedItem('value-'+key)
        if(Object.hasOwn(d.source.fields,key)){
          if(!(input.readOnly||input.disabled)||input.value!==value)throw Error(d.code+' unexpected linked value '+key)
        }else input.value=value
      }
      f.elements.due.value=d.due
      f.elements.proof.value=d.evidence
      if(!f.checkValidity())throw Error(d.code+' invalid control '+f.querySelector(':invalid').name)
      f.requestSubmit()
    },data)
    const response=await saved
    assert.equal(response.status(),200,code)
    const row=await response.json()
    assert.deepEqual(row.source,source)
    const sent=await action(page,row,'submit')
    if(code===cases[0].code)await reviewer.reload()
    else await reviewer.goto(url+code)
    const approved=await action(reviewer,sent,'approve')
    assert.equal(approved.state,'approved')
    assert.equal(approved.result,null)
    assert.notEqual(approved.maker,approved.reviewer)
  }
  await page.reload()
  const last=cases.at(-1)
  await expect(page.locator('details[data-record] summary').first()).toContainText('approved')
  await page.locator('details[data-record] summary').first().click()
  await expect(page.getByText(last.evidence,{exact:true}).first()).toBeVisible()
  await reviewer.close()
}
