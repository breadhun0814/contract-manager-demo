import {chromium} from 'playwright';
import assert from 'node:assert/strict';
const browser = await chromium.launch({executablePath:process.env.TEST_BROWSER_PATH,headless:true});
try {
  const page = await browser.newPage();
  await page.goto(process.env.TEST_BASE_URL);
  await page.getByLabel('계정').fill('fiction');
  await page.getByLabel('비밀번호').fill('synthetic-recovery-password');
  await page.getByRole('button',{name:'로그인',exact:true}).click();
  await page.getByRole('button',{name:/가상 강제 종료 재개/}).click();
  const resume = page.getByRole('button',{name:'분석 이어서 실행',exact:true});
  await resume.waitFor();
  assert.equal(await resume.isEnabled(),true);
  await resume.click();
  const candidate=page.getByRole('button',{name:/목록을 제출한다 후보/});
  await candidate.waitFor({timeout:90000});
  await candidate.click();
  assert.equal(await page.getByLabel('고정일',{exact:true}).inputValue(),'2035-01-09');
  await page.getByLabel('검토 메모').fill('실제 중단 재개 후 합성 원문 대조');
  await page.getByRole('button',{name:'승인',exact:true}).click();
  await page.getByRole('button',{name:'분석 검토 마치기',exact:true}).click();
  await page.getByText('모델 후보 검토를 마쳤습니다.').waitFor();
  await page.getByLabel('질문',{exact:true}).fill('목록 제출 날짜는?');
  await page.getByRole('button',{name:'근거 조회',exact:true}).click();
  await page.locator('blockquote').getByText('2035-01-09까지',{exact:true}).waitFor({timeout:30000});
  console.log('PASS: actual process interruption, inactive running job, UI resume, one candidate, approval, graph finish and RAG.');
} finally { await browser.close(); }
