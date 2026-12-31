export async function loyalty({page,origin,outlet,expect,tokens}){
  const click=name=>page.getByRole('button',{name,exact:true}).click()
  const status=msg=>expect(page.getByRole('status')).toContainText(msg)
  const visit=async(who,pos=false)=>{
    await page.goto('about:blank')
    await page.context().addCookies([{url:origin+'/',name:'__Host-bimketha',value:tokens[who],secure:true,httpOnly:true,sameSite:'Strict'}])
    await page.goto(origin+'/admin.html?outlet='+outlet+(pos?'&device=Mobile#pos':'&access#loyalty-policy'))
    if(pos)await expect(page.getByText('Connected · 0 saved')).toBeVisible()
    else await status('Ready')
  }
  const submit=async name=>{
    await page.getByLabel('Decision reason',{exact:true}).fill('Check loyalty rules')
    await click(name)
    await status('Confirmed by server')
  }
  await visit(0)
  const panel=page.locator('#loyalty-policy')
  await panel.getByLabel('Eligible spend').fill('10')
  await panel.getByLabel('Silver annual').fill('150')
  await panel.getByLabel('Birthday message').fill('Birthday test offer')
  await panel.getByLabel('Member announcement').fill('Loyalty trial')
  await submit('Propose loyalty policy')
  await visit(1)
  await submit('Approve loyalty revision 1')
  const customer=async()=>{
    await page.goto('about:blank')
    await page.context().addCookies([{url:origin+'/',name:'__Host-bimketha',value:tokens[3],secure:true,httpOnly:true,sameSite:'Strict'}])
    await page.goto(origin+'/partners.html?outlet='+outlet)
    await expect(page.getByText('Loyalty trial')).toBeVisible()
  }
  await customer()
  const member=(await (await page.request.get(origin+'/api/v1/auth/me')).json()).id
  await visit(0,true)
  for(const name of ['Enable outlet','Enable terminal','Open shift'])await click(name)
  const items=async count=>{
    const input=page.getByLabel('Scan SKU or batch')
    for(let i=0;i<count;i++){
      await input.fill('TEA1')
      await input.press('Enter')
    }
    await page.getByText('Member and points').click()
    await page.getByLabel('Member ID').fill(member)
    await click('Look up member')
    await status('Member found')
  }
  await items(1)
  await page.getByLabel('Cash tendered').fill('1600')
  await click('Charge test sale')
  await status('Receipt')
  await customer()
  await expect(page.getByRole('heading',{name:/Silver · 160(\.00)? points this year/})).toBeVisible()
  await expect(page.getByLabel('Points to reserve')).toHaveAttribute('min','100')
  await page.goto(origin+'/?account&outlet='+outlet)
  await expect(page.getByText('Loyalty trial')).toBeVisible()
  await page.getByText('Birthday offers',{exact:true}).click()
  const day=new Intl.DateTimeFormat('en-US',{timeZone:'Asia/Colombo',month:'2-digit',day:'2-digit'}).format(new Date()).replace('/','-')
  await page.getByLabel('Birthday (MM-DD)').fill(day)
  await click('Save birthday')
  await expect(page.getByText('Birthday test offer',{exact:true})).toBeVisible()
  await click('Stop birthday offers')
  await expect(page.getByText('Birthday test offer',{exact:true})).toHaveCount(0)
  await expect(page.getByLabel('Birthday (MM-DD)')).toHaveValue('')
}
