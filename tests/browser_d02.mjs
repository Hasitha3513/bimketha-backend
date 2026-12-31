export async function royalty({page,origin,outlet,expect,tokens}){
  const staff='/admin.html?access&outlet='+outlet+'#royalty-policy'
  const visit=async(who,url)=>{
    await page.goto('about:blank')
    await page.context().addCookies([{url:origin+'/',name:'__Host-bimketha',value:tokens[who],secure:true,httpOnly:true,sameSite:'Strict'}])
    await page.goto(origin+url)
  }
  const status=text=>expect(page.getByRole('status')).toContainText(text)
  const policy=async name=>{
    await page.getByLabel('Decision reason',{exact:true}).fill('Test royalty controls')
    await page.getByRole('button',{name,exact:true}).click()
    await status('Confirmed by server')
  }
  await visit(0,staff)
  const box=page.locator('#royalty-policy')
  await box.getByLabel('Signed agreement reference').fill('Sample agreement')
  await box.getByLabel('Royalty rate (%)').fill('6')
  await policy('Propose royalty policy')
  await visit(1,staff)
  await policy('Approve royalty revision 1')
  await expect(box.locator('summary').first()).toContainText('Approved v1')
  await visit(0,'/pos.html?outlet='+outlet+'&device=T1')
  await page.getByRole('button',{name:/Tea · TEA1/}).click()
  await page.getByLabel('Cash tendered').fill('1600')
  await page.getByRole('button',{name:'Charge test sale'}).click()
  await status('Receipt')
  const review='/operations.html?royalties&outlet='+outlet
  const act=async(who,name,ref,amount)=>{
    await visit(who,review)
    const form=page.getByRole('form',{name,exact:true})
    if(ref)await form.getByLabel('Evidence reference').fill(ref)
    if(amount)await form.getByLabel('Amount (LKR)').fill(amount)
    await form.getByLabel('Decision reason').fill('Sample review')
    await form.getByRole('button',{name,exact:true}).click()
    await status(name+' · Recorded')
  }
  for(const [action,ref,amount] of [['Prepare statement','ST-1'],['Request credit offset','CR-1','6'],['Record payment','PM-1','50']]){
    await act(3,action,ref,amount)
    await act(0,'Approve entry')
    await act(3,'Post entry')
  }
  await visit(2,'/partners.html?outlet='+outlet)
  await expect(page.getByText(/Outstanding · LKR 40.00/)).toBeVisible()
  await expect(page.getByText(/Royalty LKR 96.00 · Due/)).toBeVisible()
  await expect(page.getByText(/payment · LKR 50/)).toBeVisible()
  await expect(page.getByText(/offset · LKR 6/)).toBeVisible()
}
