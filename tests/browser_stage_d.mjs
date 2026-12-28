import assert from 'node:assert/strict'

export async function stageD({desk,page,browser,origin,outlet,expect,tokens,cases,execute,assisted,period,evidence,scenarios,observations}){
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
    await expect(item.getByText(record.assessment.summary,{exact:true}).first()).toBeVisible()
    await reason(p).fill('Stage D '+command)
    if(command==='approve'){
      await expect(item.getByRole('button',{name:'approve',exact:true})).toBeDisabled()
      await item.getByRole('checkbox').check()
    }
    const pending=p.waitForResponse(r=>r.url()===root+'records/'+record.id+'/'+(command==='approve'?'review':command))
    await item.getByRole('button',{name:new RegExp('^'+command+'$','i')}).click()
    const response=await pending
    assert.equal(response.status(),200,record.code+' '+command)
    await expect(reason(p)).toHaveValue('')
    return response.json()
  }
  assert.equal(cases.length,observations?10:scenarios?29:evidence?30:period?41:assisted?28:execute?24:162)
  let previews=0
  const results=new Map()
  for(const data of cases){
    const {code}=data
    for(const [name,value] of Object.entries(data.options)){
      if(results.has(value))data.options[name]=results.get(value)
    }
    await page.goto(url+code)
    const form=page.locator('form[data-workspace="'+code+'"]')
    if(assisted){
      if(observations){
        await page.getByText('Device or provider evidence',{exact:true}).click()
        const op=page.getByLabel('Operation UUID')
        const subject=page.getByLabel('Subject alias')
        const lookup=page.getByRole('button',{name:'Check event'})
        await op.fill(data.options.Operation)
        await subject.fill('WRONG')
        await lookup.click()
        await expect(page.getByText(/No matching event/)).toBeVisible()
        await expect(form.locator('[name=proof]')).toBeEnabled()
        await subject.fill(data.options.Subject)
        await op.fill(data.late)
        await lookup.click()
        await expect(page.getByText(/Delayed event/)).toBeVisible()
        await expect(form.locator('[name=proof]')).toBeEnabled()
        await op.fill(data.options.Operation)
        await lookup.click()
        await expect(page.getByText(data.source.label,{exact:true})).toBeVisible()
      }else if(evidence&&await page.locator('[name=referenceCheck]').count()){
        const reference=page.locator('[name=referenceCheck]')
        await reference.fill('MISSING')
        await page.getByRole('button',{name:'Check reference'}).click()
        await expect(page.getByText(/No current evidence/)).toBeVisible()
        await expect(form).toHaveCount(0)
        await reference.fill(data.source.id)
        await page.getByRole('button',{name:'Check reference'}).click()
        await expect(page.getByText(/Current evidence ·/)).toBeVisible()
      }else if(period){
        await page.locator('.periodReview summary').click()
        await page.getByRole('button',{name:'Load period'}).click()
        await page.locator('select[name=period]').selectOption(data.source.id)
        if(code==='UX-06-045'){
          await page.getByLabel('Compare outlet').selectOption(desk)
          await expect(page.locator('.periodReview aside')).toContainText(desk)
          await expect(page.locator('.periodReview aside dd')).toHaveText(['1','0','0','0'])
        }
        const amount=data.options['Statement total']
        if(amount){
          const input=page.locator('input[name=statement]')
          await input.fill('99999999')
          await expect(page.getByText(/On hold · difference/)).toBeVisible()
          await expect(form).toHaveCount(0)
          await input.fill(amount)
          await expect(page.getByText(/Matched · attach/)).toBeVisible()
        }
      }else await page.locator('select[name=assistance]').selectOption(data.source.id)
      for(const [name,value] of Object.entries(data.source.fields)){
        const input=form.locator('[name="value-'+name+'"]')
        await expect(input).toHaveValue(value)
        assert(await input.evaluate(el=>el.readOnly||el.disabled))
      }
    }
    await expect(form.locator('[name=proof]')).toBeEnabled()
    await reason(page).fill('Review '+code)
    const saved=page.waitForResponse(r=>r.url()===root+'outlets/'+outlet+'/records'&&r.request().method()==='POST')
    await form.evaluate((f,d)=>{
      for(const [key,value] of Object.entries(d.fields)){
        if(d.source?.fields[key]!=null)continue
        const input=f.elements.namedItem('value-'+key)
        input.value=value
      }
      for(const [key,value] of Object.entries(d.options))if(!d.late&&key!=='Statement total')f.elements.namedItem('option-'+key).value=value
      f.elements.due.value=d.due
      f.elements.proof.value=d.evidence
      if(!f.checkValidity())throw Error(d.code+' invalid control '+f.querySelector(':invalid').name)

    },data)
    const preview=form.getByRole('button',{name:'Check worksheet'})
    if(await preview.count()){
      await preview.click()
      const result=form.locator('[data-preview]')
      await expect(result).toContainText('Ready for review')
      if(assisted)await expect(result).toContainText(Object.keys(data.source.fields).sort().join(', '))
      else await expect(result).toContainText(data.expected)
      if(scenarios){
        await expect(result).toContainText(data.source.label)
        const save=form.getByRole('button',{name:'Save draft'})
        await expect(save).toBeEnabled()
        const field=code==='UX-05-033'?'Projected monthly sales':code==='UX-15-008'?'Target users':null
        if(field){
          const input=form.locator('[name="value-'+field+'"]')
          await input.fill('41')
          await expect(save).toBeDisabled()
          await expect(result).toHaveCount(0)
          await input.fill(data.fields[field])
          await preview.click()
          await expect(result).toContainText(data.source.label)
        }
      }
      previews++
    }
    await form.evaluate(f=>f.requestSubmit())
    const response=await saved
    assert.equal(response.status(),200,code)
    const row=await response.json()
    assert.deepEqual(row.source,data.source??null)
    if(execute){
      assert.deepEqual(row.options,data.options)
      data.expected=row.assessment.summary
    }else if(assisted)data.expected=row.assessment.summary
    else assert.equal(row.assessment.summary,data.expected,code)
    const sent=await action(page,row,'submit')
    if(code===cases[0].code)await reviewer.reload()
    else await reviewer.goto(url+code)
    const approved=await action(reviewer,sent,'approve')
    assert.equal(approved.state,'approved')
    assert.equal(approved.result,null)
    assert.notEqual(approved.maker,approved.reviewer)
    const decision=reviewer.locator('[data-decision="'+approved.id+'"]')
    await expect(decision).toContainText(data.expected)
    await expect(decision).toContainText(data.evidence)
    await expect(decision).toContainText(approved.assessment.signoff.follow_up)
    if(execute){
      assert.equal(approved.assessment.signoff.prepared,true)
      await page.reload()
      const completed=await action(page,approved,'execute')
      assert.equal(completed.state,'executed')
      assert.ok(completed.result)
      if(code==='UX-06-038'){
        const poster=page.locator('[data-operation="'+completed.result+'"]')
        await expect(poster.locator('summary')).toContainText('released')
        await poster.locator('summary').click()
        const download=page.waitForEvent('download')
        await poster.getByText('Download released poster').click()
        const file=await download
        assert.equal(file.suggestedFilename(),'bimketha-poster.svg')
        assert.equal(await file.failure(),null)
      }
      results.set('@'+code.slice(3),completed.result)
      await expect(page.locator('[data-executed="'+completed.id+'"]')).toContainText(completed.result)
    }
  }
  await page.reload()
  assert.equal(previews,observations?10:scenarios?29:evidence?30:period?41:assisted?28:execute?0:138)
  const last=cases.at(-1)
  if(scenarios){
    const policy=page.locator('details.periodReview')
    await policy.locator('summary').click()
    await policy.locator('input[name=Policy]').fill('Test rollout')
    await policy.locator('input[name="Rollout percent"]').fill('25')
    await reason(page).fill('Change sandbox rollout')
    await policy.getByRole('button',{name:'Draft simulation policy'}).click()
    await expect(policy.locator('summary')).toContainText('v2 pending')
    await expect(page.locator('select[name=assistance] option')).toHaveCount(1)
    await reviewer.reload()
    await reviewer.locator('details.periodReview summary').click()
    await reviewer.getByRole('link',{name:'Review policy and history'}).click()
    await reviewer.getByLabel('Decision reason').fill('Checked sample')
    await reviewer.getByRole('button',{name:'Approve policy'}).click()
    await expect(reviewer.getByRole('status')).toHaveText('Confirmed by server')
    await page.reload()
    await expect(page.locator('select[name=assistance]')).toContainText('v2')
    await reviewer.close()
    return
  }
  if(evidence){
    await expect(page.locator('details[data-record] summary').filter({hasText:'approved'})).toHaveCount(2)
    const form=page.locator('form[data-workspace="'+last.code+'"]')
    await form.getByLabel('Register a checked copy for reuse').check()
    const fields={...last.fields}
    for(const [key,value] of Object.entries(fields))await form.locator('[name="value-'+key+'"]').fill(value)
    for(const [key,value] of Object.entries({'Evidence ID':last.source.id,Edition:'2',Issuer:'Copy desk',Effective:'2020-01-01',Expires:'2099-12-31'})){
      await form.locator('[name="register-'+key+'"]').fill(value)
    }
    await form.locator('[name=due]').fill(last.due)
    await form.locator('[name=proof]').fill('Updated original')
    await reason(page).fill('Register edition 2')
    const save=page.waitForResponse(r=>r.url()===root+'outlets/'+outlet+'/records'&&r.request().method()==='POST')
    await form.getByRole('button',{name:'Save draft'}).click()
    const res=await save
    assert.equal(res.status(),200)
    const submitted=await action(page,await res.json(),'submit')
    await reviewer.reload()
    const registered=await action(reviewer,submitted,'approve')
    await page.reload()
    await expect(page.locator('select[name=assistance]')).toContainText('Copy desk · v2')
    await action(page,registered,'archive')
    await expect(page.locator('select[name=assistance] option')).toHaveCount(1)
    await reviewer.close()
    return
  }
  await expect(page.locator('details[data-record] summary').first()).toContainText(execute?'executed':'approved')
  await page.locator('details[data-record] summary').first().click()
  await expect(page.getByText(last.evidence,{exact:true}).first()).toBeVisible()
  await reviewer.close()
}
