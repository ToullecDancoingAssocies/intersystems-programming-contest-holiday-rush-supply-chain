/* Test local game launch against an explicitly supplied isolated frontend. */
const {chromium} = require('../external/tda-front-tools/node_modules/playwright-core');

(async () => {
  const base=process.env.TDA_FRONTEND_URL;
  if(!['http://127.0.0.1:8096','http://127.0.0.1:8097'].includes(base)) throw new Error('Use an isolated frontend on 127.0.0.1:8096 or 8097');
  const browser=await chromium.launch({executablePath:process.env.TDA_TEST_BROWSER || 'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
  try {
    const page=await browser.newPage();
    await page.route('**/api/compass/v1/alerts',route=>route.abort());
    await page.goto(base+'/');
    await page.getByLabel('User',{exact:true}).fill(process.env.TDA_TEST_USER||'TDA');
    await page.getByLabel('Password',{exact:true}).fill(process.env.TDA_TEST_PASSWORD||'TDA');
    await page.getByRole('button',{name:'Sign in'}).click();
    await page.getByRole('heading',{name:"Sam's warehouse"}).waitFor();
    await page.getByLabel('Scenario').selectOption('quick');
    await page.getByLabel('Confirm password').fill(process.env.TDA_TEST_PASSWORD||'TDA');
    await page.getByRole('button',{name:'Start game'}).click();
    await page.getByText('Game started; waiting for its run ID.').waitFor();
    const identity=await page.request.post(base+'/api/compass/v1/login',{headers:{Origin:base},data:{user:process.env.TDA_TEST_USER||'TDA',password:process.env.TDA_TEST_PASSWORD||'TDA'}});
    if(!identity.ok())throw new Error('Second login failed');
    const token=(await identity.json()).access_token;
    const duplicate=await page.request.post(base+'/local/game',{headers:{Origin:base,Authorization:'Bearer '+token},data:{scenario:'quick',user:process.env.TDA_TEST_USER||'TDA',password:process.env.TDA_TEST_PASSWORD||'TDA'}});
    if(duplicate.status()!==409)throw new Error('Concurrent game should be rejected: '+duplicate.status());
    await page.waitForFunction(()=>/^[0-9a-f]{32}$/.test(document.querySelector('input[placeholder*="run ID"]').value),null,{timeout:30000});
    const runId=await page.getByLabel('Game run ID').inputValue();
    await page.getByText(/Finished · quick/).waitFor({timeout:45000});
    await page.getByRole('button',{name:'Refresh warehouse'}).click();
    await page.getByText('Warehouse refreshed.').waitFor();
    await page.getByText('quick-order',{exact:true}).waitFor();
    console.log('Isolated UI launched and completed game '+runId);
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
