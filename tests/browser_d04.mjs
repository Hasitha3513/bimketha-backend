export async function payout({page,origin,outlet,expect,tokens}){
  const staff='/admin.html?access&outlet='+outlet+'#payout-policy'
  const review='/operations.html?payouts&outlet='+outlet
  const partner='/partners.html?outlet='+outlet
  const visit=async(who,url)=>{
    await page.goto('about:blank')
    await page.context().addCookies([{url:origin+'/',name:'__Host-bimketha',value:tokens[who],secure:true,httpOnly:true,sameSite:'Strict'}])
    await page.goto(origin+url)
  }
  const status=text=>expect(page.getByRole('status')).toContainText(text)
  const policy=async name=>{
    await page.getByLabel('Decision reason',{exact:true}).fill('Test payout controls')
    await page.getByRole('button',{name,exact:true}).click()
    await status('Confirmed by server')
  }
  const act=async(name,fields={})=>{
    const form=page.getByRole('form',{name,exact:true})
    for(const [k,v] of Object.entries(fields))await form.locator('input[name="'+k+'"]').fill(v)
    await form.locator('input[name="reason"]').fill('Sandbox checks')
    await form.getByRole('button').click()
    await status(name==='Request withdrawal'?'withdraw · pending':name+' · Recorded')
  }
  await visit(0,staff)
  await page.getByLabel('Minimum payout').fill('10')
  await page.getByLabel('Weekly cap per agent').fill('50')
  await policy('Propose payout policy')
  await visit(1,staff)
  await policy('Approve payout revision 1')
  await visit(4,review)
  await act('Verify payee',{reference:'PAYEE-TEST'})
  await act('Place hold')
  await act('Review hold')
  await act('Release hold')
  await visit(2,partner)
  await act('Request withdrawal',{amount:'40'})
  await visit(4,review)
  await act('Check payout')
  await visit(0,review)
  await act('Approve withdrawal')
  await visit(4,review)
  await act('Record transfer',{reference:'BANK-001'})
  await visit(2,partner)
  await expect(page.getByText(/Paid this week 40/)).toBeVisible()
  await expect(page.getByText(/Request limit now 10/)).toBeVisible()
  await expect(page.getByText(/PAYEE-TEST/)).toHaveCount(0)
}
