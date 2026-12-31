export async function referral({page,origin,outlet,expect,tokens}){
  const staff='/admin.html?access&outlet='+outlet+'#referral-policy'
  const visit=async(who,url)=>{
    await page.goto('about:blank')
    await page.context().addCookies([{url:origin+'/',name:'__Host-bimketha',value:tokens[who],secure:true,httpOnly:true,sameSite:'Strict'}])
    await page.goto(origin+url)
  }
  const status=text=>expect(page.getByRole('status')).toContainText(text)
  const policy=async name=>{
    await page.getByLabel('Decision reason',{exact:true}).fill('Test referral controls')
    await page.getByRole('button',{name,exact:true}).click()
    await status('Confirmed by server')
  }
  await visit(0,staff)
  const box=page.locator('#referral-policy')
  await box.getByLabel('Clearance days').fill('10')
  await policy('Propose referral policy')
  await visit(1,staff)
  await policy('Approve referral revision 2')
  await expect(box.locator('summary').first()).toContainText('Approved v2')
  await expect(box).toContainText('10 days')
  await policy('Hold for review')
  await expect(box).toContainText('held · web')
}
