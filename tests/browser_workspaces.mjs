import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
const vectors=JSON.parse(readFileSync(new URL('./workspaces.json',import.meta.url),'utf8'))
const directory=JSON.parse(readFileSync(new URL('../app/features/records/directory.json',import.meta.url),'utf8'))
export async function workspaces({page,browser,origin,outlet,expect,tokens}){
  const endpoint=origin+'/api/v1/outlets/'+outlet+'/records'
  const url=origin+'/admin.html?outlet='+outlet+'#records?module='
  const label=(name,p=page)=>p.getByLabel(name,{exact:true})
  const button=(name,p=page)=>p.getByRole('button',{name:new RegExp('^'+name+'$','i')})
  const visit=async(p,i,code)=>{
    await p.context().addCookies([{url:origin+'/',name:'__Host-bimketha',value:tokens[i],secure:true,httpOnly:true,sameSite:'Strict'}])
    await p.goto(url+code)
    await expect(p.getByRole('status')).toHaveText('Ready')
  }
  await visit(page,0,'UX-05-001')
  assert.deepEqual(await page.locator('[data-module]').evaluateAll(rows=>rows.map(r=>r.dataset.module)),Object.keys(vectors))
  await expect(label('Demo operator')).toHaveCount(0)
  await label('Find module').fill('UX-05-030')
  await expect(page.locator('[data-module]')).toHaveCount(1)
  await label('Find module').fill('')
  const scope=Object.keys(vectors).filter(code=>process.env.FULL_WORKSPACES||directory[code].fields.some(f=>f.label==='Reason')||['UX-14-012','UX-05-001'].includes(code))
  assert.equal(Object.values(directory).filter(x=>x.fields.some(f=>f.label==='Reason')).length,46)
  const savedIds=new Map()
  const summary=(p,code)=>p.locator('details[data-record="'+savedIds.get(code)+'"] > summary')
  for(const code of scope){
    await page.locator('[data-module="'+code+'"]').evaluate(b=>b.click())
    const form=page.locator('form[data-workspace="'+code+'"]')
    await expect(form.locator('[name=proof]')).toBeEnabled()
    assert(page.url().endsWith('module='+code))
    await label('Action reason').fill('Save '+code)
    if(directory[code].fields.some(f=>f.label==='Reason'))await expect(label('Reason')).toHaveCount(1)
    const saved=page.waitForResponse(r=>r.url()===endpoint&&r.request().method()==='POST')
    await form.evaluate((f,{values,code})=>{
      const fields=[...f.querySelectorAll('[name^="value-"]')]
      fields.forEach((field,i)=>{field.value=values[i]})
      f.elements.due.value='2099-12-31'
      f.elements.proof.value='Demo evidence'
      if(code==='UX-14-012'){
        f.elements['option-question'].value='Question'
        f.elements['option-answer'].value='Answer'
      }
      if(!f.checkValidity())throw Error('Invalid control '+code+' '+f.querySelector(':invalid').name)
      f.requestSubmit()
    },{values:vectors[code],code})
    const result=await saved
    assert.equal(result.status(),200,code+' '+await result.text())
    await expect(form.locator('[name=proof]')).toBeEnabled()
    const record=await result.json()
    assert.equal(record.code,code)
    savedIds.set(code,record.id)
    await expect(summary(page,code)).toContainText('draft')
  }
  const second=await browser.newPage({ignoreHTTPSErrors:true})
  const code='UX-05-030'
  await visit(page,0,code)
  await visit(second,0,code)
  for(const p of [page,second]){
    await summary(p,code).click()
    await button('Edit',p).click()
    await label('Action reason',p).fill('Save correction')
    await label('Reason',p).fill(p===page?'Corrected business reason':'Older revision')
  }
  await button('Save draft').click()
  await expect(summary(page,code)).toContainText('v2')
  await button('Save draft',second).click()
  await expect(second.getByRole('alert')).toContainText('conflicts')
  await expect(label('Reason',second)).toHaveValue('Older revision')
  await button('Reload latest revision',second).click()
  await expect(summary(second,code)).toContainText('v2')
  await button('History',second).click()
  await expect(second.locator('details details')).toHaveCount(2)
  const rows=await (await second.request.get(endpoint+'?code='+code)).json()
  assert.equal(rows[0].fields.Reason,'Corrected business reason')
  const act=async(p,name,state)=>{
    await label('Action reason',p).fill('Action '+name)
    await button(name,p).click()
    await expect(summary(p,'UX-14-012')).toContainText(state)
  }
  const open=async(p,i)=>{
    await visit(p,i,'UX-14-012')
    await summary(p,'UX-14-012').click()
  }
  await open(page,0)
  await act(page,'submit','submitted')
  await open(second,1)
  await act(second,'approve','approved')
  await page.reload()
  await summary(page,'UX-14-012').click()
  await act(page,'apply','applied')
  await act(page,'Request reverse','reversal_requested')
  await second.reload()
  await summary(second,'UX-14-012').click()
  await act(second,'Approve reverse','reversal_approved')
  await page.reload()
  await summary(page,'UX-14-012').click()
  await act(page,'Reverse','reversed')
  for(const name of ['Export CSV','Export workforce CSV']){
    const downloaded=page.waitForEvent('download')
    await page.getByRole('link',{name,exact:true}).click()
    assert.equal(await (await downloaded).failure(),null)
    await expect(second.getByRole('link',{name,exact:true})).toHaveCount(0)
  }
  await label('Task').selectOption('invoice')
  for(const [k,v] of Object.entries({reference:'DRAFT1',party:'Example',amount:'100'}))await label(k).fill(v)
  await button('Create invoice').click()
  await expect(page.getByText('invoice · DRAFT1 · pending')).toBeVisible()
  await second.close()
}
