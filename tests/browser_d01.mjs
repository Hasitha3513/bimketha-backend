export async function bonus({page,origin,outlet,expect,tokens}){
  const staff='/admin.html?access&outlet='+outlet+'#bonus-policy'
  const visit=async(who,url)=>{
    await page.goto('about:blank')
    await page.context().addCookies([{url:origin+'/',name:'__Host-bimketha',value:tokens[who],secure:true,httpOnly:true,sameSite:'Strict'}])
    await page.goto(origin+url)
  }
  const status=text=>expect(page.getByRole('status')).toContainText(text)
  const policy=async name=>{
    await page.getByLabel('Decision reason',{exact:true}).fill('Test bonus controls')
    await page.getByRole('button',{name,exact:true}).click()
    await status('Confirmed by server')
  }
  await visit(0,staff)
  const box=page.locator('#bonus-policy')
  await box.getByLabel('Monthly target (LKR)').fill('1600')
  await box.getByLabel('Fixed bonus (LKR)').fill('200')
  await box.getByLabel('Monthly cap (LKR)').fill('100')
  await policy('Propose bonus policy')
  await visit(1,staff)
  await policy('Approve bonus revision 1')
  await expect(box.locator('summary').first()).toContainText('Approved v1')
  await visit(0,'/pos.html?outlet='+outlet+'&device=T1')
  await page.getByRole('button',{name:/Tea · TEA1/}).click()
  await page.getByLabel('Agent code or QR URL').fill(tokens[4])
  await page.getByLabel('Cash tendered').fill('1600')
  await page.getByRole('button',{name:'Charge test sale'}).click()
  await status('Receipt')
  const review='/operations.html?bonuses&outlet='+outlet
  const act=async(who,name)=>{
    await visit(who,review)
    const form=page.getByRole('form',{name})
    await form.getByLabel('Decision reason').fill('Sample review')
    await form.getByRole('button',{name}).click()
    await status('Recorded')
  }
  await act(3,/Review bonus /)
  await act(0,'Approve bonus')
  await act(3,'Post bonus')
  await visit(2,'/partners.html?outlet='+outlet)
  await expect(page.getByText('Monthly agent bonuses')).toBeVisible()
  await expect(page.getByText(/Posted LKR 100/)).toBeVisible()
  await expect(page.getByText(/Cleared LKR 1600/)).toBeVisible()
  await page.getByText("Sales breakdown (1)").click()
  await expect(page.getByText(/POS · Cleared/)).toBeVisible()
}
