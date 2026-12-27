import assert from 'node:assert/strict'

export async function stageB({page,origin,outlet,expect,tokens}){
  const cases=JSON.parse(process.env.REVIEW_CASES)
  assert.equal(cases.length,19)
  const url=origin+'/admin.html?outlet='+outlet+'#records?module='
  for(const who of [1,0]){
    await page.context().addCookies([{url:origin+'/',name:'__Host-bimketha',value:tokens[who],secure:true,httpOnly:true,sameSite:'Strict'}])
    await page.goto(url+cases[0].code)
    await page.reload()
    for(const {code,id,assessment,evidence} of cases){
      await page.goto(url+code)
      const row=page.locator('details[data-record="'+id+'"]')
      await expect(row.locator('summary')).toContainText(who?'submitted':'approved')
      await row.locator('summary').click()
      await expect(row.locator('.sourceStatus')).toHaveText('Source matches latest refresh')
      await expect(row.getByText(assessment.summary,{exact:true})).toBeVisible()
      await expect(row.getByText(assessment.proof_label,{exact:true}).locator('+ dd')).toHaveText(evidence)
      if(who){
        await page.getByLabel('Action reason',{exact:true}).fill('Independent review '+code)
        await row.getByRole('button',{name:/^approve$/i}).click()
        await expect(row.locator('summary')).toContainText('approved')
      }else{
        await expect(row.getByText('Reviewed · no posting',{exact:true})).toBeVisible()
        await expect(row.getByRole('button',{name:/^apply$/i})).toHaveCount(0)
        await page.locator('select').filter({has:page.locator('option[value="'+assessment.source_id+'"]')}).first().selectOption(assessment.source_id)
        if(['UX-09-012','UX-11-007'].includes(code)){
          await expect(page.locator('input[name=proof]')).toHaveValue(assessment.source_id)
          await expect(page.locator('input[name=proof]')).not.toBeEditable()
        }
        await expect(page.locator('form[data-workspace="'+code+'"] input[readonly]').first()).toBeVisible()
      }
    }
  }
}
