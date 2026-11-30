import {chromium} from 'playwright';
import assert from 'node:assert/strict';
import {readFile,writeFile} from 'node:fs/promises';
import {join} from 'node:path';

const browser=await chromium.launch({executablePath:process.env.TEST_BROWSER_PATH,headless:true});
try {
  const page=await browser.newPage();
  await page.goto(process.env.TEST_BASE_URL);
  await page.getByLabel('계정').fill('fiction');
  await page.getByLabel('비밀번호').fill('local-rehearsal-password');
  await page.getByRole('button',{name:'로그인',exact:true}).click();
  await page.getByRole('button',{name:/가상 HTTP OCR 3/}).click();
  const endpoint=response=>response.url().endsWith('/ocr')&&response.request().method()==='POST';
  let pending=page.waitForResponse(endpoint);
  await page.getByRole('button',{name:'한국어 OCR 실행',exact:true}).click();
  const busy=await pending;
  assert.equal(busy.status(),503);
  const message='OCR 요청이 많습니다. 다른 문서의 인식이 끝난 뒤 다시 시도하세요.';
  await page.getByText(message,{exact:true}).waitFor();
  if(process.env.TEST_OCR_CAPACITY_SCREENSHOT) await page.screenshot({path:process.env.TEST_OCR_CAPACITY_SCREENSHOT});
  await writeFile(join(process.env.TEST_OCR_GATE,'release'),'release');
  let finished;
  for(let attempt=0;attempt<600;attempt++) {
    try {finished=JSON.parse(await readFile(join(process.env.TEST_OCR_GATE,'requests-completed.json'),'utf8'));break;}
    catch(error) {if(error.code!=='ENOENT'&&!(error instanceof SyntaxError)) throw error;}
    await new Promise(resolve=>setTimeout(resolve,50));
  }
  assert.deepEqual(finished,[200,200]);
  pending=page.waitForResponse(endpoint);
  await page.getByRole('button',{name:'한국어 OCR 실행',exact:true}).click();
  const retry=await pending;
  assert.equal(retry.status(),200,await retry.text());
  await page.getByText('OCR 인식 텍스트가 포함되어 있습니다. 근거를 원본 PDF와 대조하세요.',{exact:true}).waitFor();
  assert.equal(await page.getByText(message,{exact:true}).count(),0);
  assert.equal(await page.getByRole('button',{name:'한국어 OCR 실행',exact:true}).count(),0);
  await writeFile(join(process.env.TEST_OCR_GATE,'browser-result.json'),JSON.stringify({busy_status:503,retry_status:200,warning_cleared:true,real_chrome:true}));
  console.log('PASS: live HTTP OCR capacity message, real-engine completion, and Chrome retry.');
} finally {await browser.close();}
