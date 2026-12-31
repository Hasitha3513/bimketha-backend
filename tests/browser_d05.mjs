export async function settle({page,origin,outlet,expect,tokens}){
  const staff='/admin.html?access&outlet='+outlet+'#settlement-policy'
  const review='/operations.html?settlements&outlet='+outlet
  const partner='/partners.html?outlet='+outlet
  const visit=async(who,url)=>{
    await page.goto('about:blank')
    await page.context().addCookies([{url:origin+'/',name:'__Host-bimketha',value:tokens[who],secure:true,httpOnly:true,sameSite:'Strict'}])
    await page.goto(origin+url)
  }
  const click=name=>page.getByRole('button',{name,exact:true}).click()
  const status=text=>expect(page.getByRole('status')).toContainText(text)
  const policy=async name=>{
    await page.getByLabel('Decision reason',{exact:true}).fill('Test settlement cycle')
    await click(name)
    await status('Confirmed by server')
  }
  const act=async(name,amounts={})=>{
    const form=page.getByRole('form',{name,exact:true})
    for(const [k,v] of Object.entries(amounts))await form.locator('input[name="'+k+'"]').fill(v)
    await form.locator('input[name="reason"]').fill('Test evidence')
    await form.getByRole('button').click()
  }
  await visit(0,staff)
  await page.getByLabel('Owner review above').fill('40')
  await page.locator('#settlement-policy select[name=agent]').selectOption('daily')
  await policy('Propose settlement policy')
  await visit(1,staff)
  await policy('Approve settlement revision 1')
  const amounts={cash:'3200',cod:'0',remitted:'0'}
  await visit(3,review)
  await act('Submit reconciliation',amounts)
  await status('Recorded')
  await visit(0,review)
  await act('Confirm reconciliation',amounts)
  await status('Recorded')
  await visit(0,partner+'&staff=1')
  await click('Prepare statement')
  await status('statement · pending')
  await visit(1,partner+'&staff=1')
  for(const [state,name] of [['pending','Approve'],['approved','Post']]){
    const item=page.locator('details').filter({has:page.locator('summary').filter({hasText:'statement · '+state})})
    const summary=item.locator('summary').first()
    await expect(summary).toBeVisible()
    if(!await item.evaluate(e=>e.open))await summary.click()
    await item.getByLabel('Reason',{exact:true}).fill('Statement checked')
    await item.getByRole('button',{name,exact:true}).click()
    await status(name==='Post'?'statement · posted':'statement · approved')
  }
  await visit(2,partner)
  await act('Dispute statement',{amount:'50'})
  await status('dispute · pending')
  for(const [who,name] of [[3,'Record finance investigation'],[1,'Escalate to owner'],[0,'Owner accept']]){
    await visit(who,review)
    await act(name)
    await status('Recorded')
  }
  await visit(2,partner)
  await expect(page.getByRole('heading',{name:/Statement · 3090/})).toBeVisible()
}
