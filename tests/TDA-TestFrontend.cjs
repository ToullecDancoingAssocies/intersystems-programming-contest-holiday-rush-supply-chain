/* Exercise the local React UI against real IRIS. Alert polling is blocked to
   avoid acknowledging unrelated demonstration alerts during this test. */
const {chromium} = require('../external/tda-front-tools/node_modules/playwright-core');

(async () => {
  const browser = await chromium.launch({executablePath: process.env.TDA_TEST_BROWSER || 'C:/Program Files/Google/Chrome/Application/chrome.exe', headless: true});
  try {
    const page = await browser.newPage();
    await page.route('**/api/compass/v1/alerts', route => process.env.TDA_UI_ALERT_PRODUCT
      ? route.continue({url:route.request().url()+'?productId='+encodeURIComponent(process.env.TDA_UI_ALERT_PRODUCT)})
      : route.abort());
    const base=process.env.TDA_FRONTEND_URL || 'http://127.0.0.1:8095';
    const login=await page.request.post(base+'/api/compass/v1/login',{headers:{Origin:base},data:{user:process.env.TDA_TEST_USER||'TDA',password:process.env.TDA_TEST_PASSWORD||'TDA'}});
    if(!login.ok())throw new Error('IRIS login failed: '+login.status());
    const token=(await login.json()).access_token;
    const created=process.env.TDA_UI_RUN_ID
      ? await page.request.get(base+'/api/compass/v1/game-runs/'+process.env.TDA_UI_RUN_ID,{headers:{Authorization:'Bearer '+token}})
      : await page.request.post(base+'/api/compass/v1/game-runs',{headers:{Origin:base,Authorization:'Bearer '+token},data:{gameId:'TDA-UI-'+Date.now(),durationSeconds:600,hourSeconds:60}});
    if(!created.ok())throw new Error('Fixture game failed: '+await created.text());
    const game=await created.json(), runId=game.runId;
    await page.goto(base+'/');
    await page.getByLabel('User', {exact:true}).fill(process.env.TDA_TEST_USER || 'TDA');
    await page.getByLabel('Password').fill(process.env.TDA_TEST_PASSWORD || 'TDA');
    await page.getByRole('button', {name:'Sign in'}).click();
    await page.getByRole('heading', {name:"Sam's warehouse"}).waitFor();
    if(process.env.TDA_UI_ALERT_MESSAGE) await page.getByText(process.env.TDA_UI_ALERT_MESSAGE,{exact:true}).waitFor();
    await page.getByLabel('Game run ID').fill(runId);
    await page.getByRole('button', {name:'Refresh warehouse'}).click();
    await page.getByText('Warehouse refreshed.').waitFor();
    await page.getByRole('heading', {name:'Available warehouse stock'}).waitFor();
    await page.locator('section').filter({has:page.getByRole('heading',{name:'Available warehouse stock'})}).getByText('PART-FIR',{exact:true}).waitFor();
    await page.getByRole('button', {name:'History'}).click();
    await page.getByLabel('ISO year').fill('2026');
    await page.getByLabel('ISO week').fill('23');
    await page.getByLabel('Years to compare').fill('3');
    await page.getByRole('button', {name:'Compare'}).click();
    await page.getByText('103 orders').waitFor();
    await page.getByText('PART-DECOR', {exact:true}).first().waitFor();
    await page.getByRole('heading', {name:'2025 · week 23'}).waitFor();
    await page.getByRole('heading', {name:'2024 · week 23'}).waitFor();
    if(process.env.TDA_UI_PRODUCT) {
      await page.getByRole('button',{name:'Supply'}).click();
      await page.locator('#product-options option[value="'+process.env.TDA_UI_PRODUCT+'"]').waitFor({state:'attached'});
      const forecast=page.locator('section').filter({has:page.getByRole('heading',{name:'Plan demand'})});
      await forecast.getByLabel('Product ID').fill(process.env.TDA_UI_PRODUCT);
      await forecast.getByLabel('Quantity').fill('3');
      await forecast.getByRole('button',{name:'Save forecast'}).click();
      await page.getByText('Forecast saved.').waitFor();
      const order=page.locator('section').filter({has:page.getByRole('heading',{name:'Schedule a supplier order'})});
      await order.getByLabel('Supplier ID').fill('ARSENAL');
      await page.locator('#supplier-options option[value="ARSENAL"]').waitFor({state:'attached'});
      const at=new Date(game.simulatedStart.replace(' ','T')+'Z');at.setUTCHours(at.getUTCHours()+1);
      await order.getByLabel('Simulated order time').fill(at.toISOString().slice(0,16));
      await order.getByRole('button',{name:'Schedule order'}).click();
      await page.getByText('Supplier order scheduled.').waitFor();
    }
    if(process.env.TDA_UI_EMPLOYEE) {
      await page.getByRole('button',{name:'Warehouse',exact:true}).click();
      const shift=page.locator('section').filter({has:page.getByRole('heading',{name:'Plan employee hours'})});
      await shift.getByLabel('Employee ID').fill(process.env.TDA_UI_EMPLOYEE);
      await shift.getByLabel('Work date').fill(process.env.TDA_UI_WORKDATE);
      await shift.getByLabel('Hours').fill('9');
      await shift.getByRole('button',{name:'Save hours'}).click();
      await page.getByText('Working hours saved.').waitFor();
      const priority=page.locator('section').filter({has:page.getByRole('heading',{name:'Team priority'})});
      await priority.getByLabel('Priority').selectOption('PREPARATION');
      await priority.getByRole('button',{name:'Save priority'}).click();
      await page.getByText('Team priority saved.').waitFor();
    }
    if(process.env.TDA_UI_EXPIRY_INV) {
      await page.getByRole('button',{name:/^Alerts/}).click();
      const correction=page.locator('section').filter({has:page.getByRole('heading',{name:'Correct expiration date'})});
      await correction.getByLabel('Inventory ID').fill(process.env.TDA_UI_EXPIRY_INV);
      await correction.getByLabel('Simulated date').fill(game.simulatedStart.slice(0,10));
      await correction.getByLabel('New expiration date').fill('2035-01-01');
      await correction.getByRole('button',{name:'Update date'}).click();
      await page.getByText('Expiration date updated.').waitFor();
      const loss=page.locator('section').filter({has:page.getByRole('heading',{name:'Confirm expiration loss'})});
      await loss.getByLabel('Inventory ID').fill(process.env.TDA_UI_LOSS_INV);
      await loss.getByLabel('Quantity lost').fill('1');
      await loss.getByRole('button',{name:'Record loss'}).click();
      await page.getByText('Expiration loss recorded.').waitFor();
      const policy=page.locator('section').filter({has:page.getByRole('heading',{name:'Environmental limits'})});
      await policy.getByLabel('Product ID').fill(process.env.TDA_UI_POLICY_PRODUCT);
      await policy.getByLabel('Minimum °C').fill('15');
      await policy.getByRole('button',{name:'Save limits'}).click();
      await page.getByText('Environmental limits saved.').waitFor();
    }
    if(process.env.TDA_UI_FINANCE_REVENUE) {
      await page.getByRole('button',{name:'Results'}).click();
      await page.getByRole('button',{name:'Load results'}).click();
      await page.getByText('Complete report',{exact:true}).waitFor();
      await page.getByText(process.env.TDA_UI_FINANCE_REVENUE,{exact:true}).first().waitFor();
      await page.getByText('3 / 3',{exact:true}).waitFor();
    }
    await page.screenshot({path:'external/tda-front-build/TDA-FrontendTest.png', fullPage:true});
    console.log('Frontend login and historical comparison passed against IRIS');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
