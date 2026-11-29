// Run against a disposable local Flask fixture only, with Playwright available.
const {chromium}=require('playwright');
const assert=require('node:assert/strict');
(async()=>{
 const url=process.env.SURVEY_TEST_URL||'http://127.0.0.1:5128';
 assert.ok(['localhost','127.0.0.1','::1'].includes(new URL(url).hostname),'Only disposable local fixtures are allowed');
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try {
  const context=await browser.newContext({viewport:{width:390,height:844},isMobile:true,hasTouch:true});
  const page=await context.newPage();const errors=[];const writes=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(r.method()==='PUT')writes.push(r.url());});
  await page.goto(url);await page.locator('#welcome').waitFor({state:'visible'});
  assert.match(await page.locator('.welcome-details').innerText(),/27/);
  await page.locator('#start').click();
  const count=async n=>{await page.waitForFunction(n=>document.querySelector('#question-count').textContent===`Preguntita ${n} de 27`,n);};
  const next=async()=>{const old=await page.locator('#question-count').innerText();await page.locator('#next').click();await page.waitForFunction(old=>document.querySelector('#question-count').textContent!==old||!document.querySelector('#finished').hidden,old);};
  const skip=async()=>{const old=await page.locator('#question-count').innerText();await page.locator('#skip').click();await page.waitForFunction(old=>document.querySelector('#question-count').textContent!==old||!document.querySelector('#finished').hidden,old);};
  const state=async()=>await (await context.request.get(url+'/api/state')).json();
  await count(1);
  await page.locator('#list-items input').first().fill('Peli de prueba');
  await page.locator('#add-list-item').click();await page.locator('#list-items input').nth(1).fill('Serie de prueba');
  assert.equal(writes.length,0,'Typing must not save drafts');
  await next();await count(2);
  assert.deepEqual((await state()).responses.favorite_movies_series.answer.items,['Peli de prueba','Serie de prueba']);
  await page.locator('#list-items input').fill('Canción de prueba');
  await page.locator('#music-links').fill('https://youtu.be/example');await next();await count(3);await skip();await count(4);
  const yes=()=>page.locator('#choice-options').getByRole('button',{name:'Sí',exact:true});
  const no=()=>page.locator('#choice-options').getByRole('button',{name:'No',exact:true});
  await yes().click();await page.locator('#followup-field').waitFor({state:'visible'});
  await page.locator('#followup-list input').fill('Portal');await page.locator('#add-followup-item').click();
  await page.locator('#followup-list input').nth(1).fill('Stardew Valley');
  await page.screenshot({path:'/private/tmp/survey26-mobile-games.png',fullPage:true,animations:'disabled'});
  await next();await count(5);await page.locator('#back').click();await count(4);
  assert.equal(await page.locator('#followup-list input').nth(1).inputValue(),'Stardew Valley');
  await no().click();await count(5);assert.equal((await state()).responses.plays_video_games.answer.followup,undefined);
  for(let n=5;n<9;n++){await count(n);await skip();}
  await count(9);assert.equal(await page.locator('#progress-track').getAttribute('aria-valuemax'),'27');
  assert.equal(await page.locator('#progress-track').getAttribute('aria-valuenow'),'8');
  await page.getByRole('button',{name:'Rosa',exact:true}).click();
  await page.locator('#custom-color').fill('Naranja');await page.locator('#add-color').click();await next();
  assert.deepEqual((await state()).responses.favorite_colors.answer.colors,['Rosa','Naranja']);
  for(let n=10;n<20;n++){await count(n);await skip();}
  await count(20);await no().click();await count(20);
  await page.locator('#answer').fill('Explicación opcional de prueba');await next();await count(21);await skip();await count(22);
  await yes().click();await page.locator('#followup-answer').fill('Libro de prueba');await next();await count(23);
  await page.locator('#back').click();await count(22);
  assert.equal(await page.locator('#followup-answer').inputValue(),'Libro de prueba');
  await no().click();await count(23);assert.equal((await state()).responses.likes_reading.answer.followup,undefined);
  for(let n=23;n<=26;n++){await count(n);await skip();}
  await count(27);await page.locator('#answer').fill('14 de febrero');await next();
  assert.equal((await state()).responses.date_of_birth.answer.text,'14 de febrero');
  await page.locator('#finished').waitFor({state:'visible'});
  const done=await state();assert.equal(done.completed,true);assert.equal(done.total,27);assert.equal(done.pending,0);
  assert.equal(done.answered+done.skipped,27);
  assert.equal(await page.locator('#finished-message').innerText(),'T KIERO MUCHISISISISISISISISISISIMO <3');
  assert.equal(await page.locator('#review').count(),0);
  await page.reload();await page.locator('#finished').waitFor({state:'visible'});
  await page.setViewportSize({width:320,height:680});
  await page.evaluate(()=>window.scrollTo(0,0));
  await page.waitForFunction(()=>getComputedStyle(document.querySelector('#finished')).opacity==='1');
  assert.equal(await page.locator('.site-header').count(),1);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true,'No mobile horizontal overflow');
  await page.screenshot({path:'/private/tmp/survey26-mobile-320.png',fullPage:true,animations:'disabled'});
  for(const q of done.questions){const response=await context.request.get(url+'/static/images/cats/'+(q.cat_image||q.cat+'.svg'));assert.equal(response.status(),200);}
  await page.setViewportSize({width:1280,height:900});
  await page.screenshot({path:'/private/tmp/survey26-desktop.png',fullPage:true,animations:'disabled'});
  assert.deepEqual(errors,[]);
  console.log('PASS: 27 questions, conditional Yes/No and clearing, lists, colors, optional explanation, progress, recovery, no draft saving, all cat images, mobile 320/390 and desktop.');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
