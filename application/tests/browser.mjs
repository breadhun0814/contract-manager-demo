import {chromium} from 'playwright';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
const browser = await chromium.launch({
  executablePath:process.env.TEST_BROWSER_PATH,
  headless:true,
});
try {
  const page = await browser.newPage();
  await page.goto(process.env.TEST_BASE_URL || 'http://127.0.0.1:8000');
  await page.getByLabel('계정').fill('demo');
  await page.getByLabel('비밀번호').fill('Demo-Contract-2026!');
  await page.getByRole('button',{name:'로그인',exact:true}).click();
  await page.getByLabel('계약명',{exact:true}).fill('가상 브라우저 지급 계약 '+Date.now());
  const source = '가상 자료. 구매자는 2032-02-29까지 대금을 지급한다.';
  await page.getByLabel('원문 파일').setInputFiles({name:'browser-demo.txt',mimeType:'text/plain',buffer:Buffer.from(source)});
  await page.getByRole('button',{name:'계약 등록',exact:true}).click();
  await page.getByRole('heading',{name:'계약 원문'}).waitFor();
  await page.locator('#block-1 p').evaluate(element=>{
    const range=document.createRange();
    range.setStart(element.firstChild,element.textContent.indexOf('대금을 지급한다.'));
    range.setEnd(element.firstChild,element.textContent.length);
    const selection=window.getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
  });
  await page.getByRole('button',{name:'선택한 구절 추가'}).click();
  await page.getByRole('button',{name:'문단 1 · 대금을 지급한다.',exact:true}).waitFor();
  await page.getByRole('button',{name:'근거 선택'}).click();
  await page.getByLabel('계약상 의무 주체').fill('구매자');
  await page.getByLabel('의무 행위').fill('대금 지급');
  await page.getByLabel('기한 유형').selectOption('fixed');
  await page.getByLabel('고정일',{exact:true}).fill('2032-02-29');
  await page.getByRole('button',{name:'기한 계산 미리보기',exact:true}).click();
  await page.getByText(/예상 기한 2032-02-29/).waitFor();
  await page.getByRole('button',{name:'의무 저장'}).click();
  await page.getByRole('heading',{name:'의무 상세'}).waitFor();
  await page.getByRole('button',{name:'문단 1 · '+source}).click();
  assert.match(await page.locator('#block-1').getAttribute('class'),/highlight/);
  await page.getByLabel('내부 담당자').fill('가상 담당자');
  await page.getByRole('button',{name:'의무 저장'}).click();
  await page.getByText('검토 중 · 미착수',{exact:true}).first().waitFor();
  await page.getByLabel('검토 메모').fill('브라우저 원문 대조');
  await page.getByRole('button',{name:'승인',exact:true}).click();
  await page.getByRole('heading',{name:'이행 기록'}).waitFor();
  await page.getByRole('button',{name:'일정',exact:true}).click();
  await page.getByRole('cell',{name:'2032-02-29',exact:true}).first().waitFor();
  await page.getByLabel('보기').selectOption('month');
  await page.getByLabel('조회 월').fill('2032-02');
  await page.locator('.calendar').getByText('대금 지급',{exact:true}).first().waitFor();
  await page.getByRole('button',{name:'계약',exact:true}).click();
  await page.getByLabel('이행 상태').selectOption('done');
  await page.getByLabel('이행 메모').fill('지출 승인 확인');
  await page.getByLabel('완료 증빙 번호 또는 링크').fill('가상 전표 F-1');
  await page.getByRole('button',{name:'이행 저장'}).click();
  await page.getByText(/증빙 가상 전표 F-1/).waitFor();
  await page.getByLabel('새 버전 파일').setInputFiles({
    name:'revision.txt',mimeType:'text/plain',buffer:Buffer.from('가상 자료. 구매자는 2032-03-15까지 대금을 지급한다.')
  });
  await page.getByRole('button',{name:'버전 추가',exact:true}).click();
  await page.getByRole('heading',{name:'수동 의무 등록'}).waitFor();
  await page.getByText('변경 범위 1곳').waitFor();
  await page.getByRole('button',{name:'근거 선택',exact:true}).click();
  await page.getByLabel('의무 행위').fill('대금 지급 갱신');
  await page.getByLabel('기한 유형').selectOption('fixed');
  await page.getByLabel('고정일',{exact:true}).fill('2032-03-15');
  await page.getByLabel('이전 승인 의무').selectOption({label:'v1 · 대금 지급'});
  await page.getByRole('button',{name:'의무 저장',exact:true}).click();
  await page.getByRole('checkbox',{name:/승인 시 이전 의무/}).check();
  await page.getByLabel('검토 메모').fill('종전 일정 대체');
  await page.getByRole('button',{name:'승인',exact:true}).click();
  await page.getByText('승인 · 미착수',{exact:true}).first().waitFor();
  await page.getByRole('combobox',{name:/^문서 버전/}).selectOption({label:'v1 · browser-demo.txt'});
  await page.getByRole('button',{name:/대금 지급 새 버전으로 대체됨/}).click();
  await page.getByText(/증빙 가상 전표 F-1/).waitFor();

  await page.getByRole('button',{name:'← 계약 목록'}).click();
  await page.getByRole('button',{name:/바다 보고/}).click();
  await page.getByRole('button',{name:/월간 보고 후보/}).click();
  await page.getByLabel('검토 메모').fill('회차별 일정 확인');
  await page.getByRole('button',{name:'승인',exact:true}).click();
  await page.getByLabel('반복 회차').selectOption('2027-02-28');
  await page.getByLabel('이행 상태').selectOption('done');
  await page.getByLabel('이행 메모').fill('2월 회차 완료');
  const proof = '가상 시험 파일 증빙';
  await page.getByLabel('증빙 파일',{exact:true}).setInputFiles({
    name:'proof.txt',mimeType:'text/plain',buffer:Buffer.from(proof)
  });
  await page.getByRole('button',{name:'이행 저장'}).click();
  await page.getByRole('button',{name:'proof.txt 받기'}).waitFor();
  assert.match(await page.getByLabel('반복 회차').innerText(),/2027-01-31 · 미착수/);
  assert.match(await page.getByLabel('반복 회차').innerText(),/2027-02-28 · 완료/);
  const downloadPending=page.waitForEvent('download');
  await page.getByRole('button',{name:'proof.txt 받기'}).click();
  const download=await downloadPending;
  assert.equal(await readFile(await download.path(),'utf8'),proof);

  await page.getByRole('button',{name:'설정',exact:true}).click();
  await page.getByLabel('달력 이름').fill('가상 팀 영업일');
  await page.getByRole('button',{name:'달력 만들기',exact:true}).click();
  await page.getByText('달력 버전을 저장했습니다.',{exact:true}).waitFor();
  assert.match(await page.getByLabel('달력 원본').innerText(),/가상 팀 영업일 v1/);
  if(process.env.TEST_OCR_PDF) {
    await page.getByRole('button',{name:'계약',exact:true}).click();
    if(await page.getByRole('button',{name:'← 계약 목록'}).isVisible()) await page.getByRole('button',{name:'← 계약 목록'}).click();
    await page.getByLabel('계약명',{exact:true}).fill('가상 스캔 인식 시험');
    await page.getByLabel('원문 파일').setInputFiles({name:'ocr-previous.txt',mimeType:'text/plain',
      buffer:Buffer.from('수급인은 2030-02-03까지 100,000원을 납부한다.')});
    await page.getByRole('button',{name:'계약 등록',exact:true}).click();
    await page.getByRole('button',{name:'근거 선택',exact:true}).click();
    await page.getByLabel('계약상 의무 주체').fill('수급인');
    await page.getByLabel('의무 행위').fill('가상 이전 납부');
    await page.getByLabel('기한 유형').selectOption('fixed');
    await page.getByLabel('고정일',{exact:true}).fill('2030-02-03');
    await page.getByRole('button',{name:'의무 저장',exact:true}).click();
    await page.getByLabel('검토 메모').fill('가상 이전 버전 승인');
    await page.getByRole('button',{name:'승인',exact:true}).click();
    await page.getByRole('heading',{name:'이행 기록'}).waitFor();
    await page.getByLabel('새 버전 파일').setInputFiles(process.env.TEST_OCR_PDF);
    await page.getByRole('button',{name:'버전 추가',exact:true}).click();
    await page.getByRole('button',{name:'한국어 OCR 실행',exact:true}).click();
    await page.getByText('OCR 인식 텍스트가 포함되어 있습니다. 근거를 원본 PDF와 대조하세요.').waitFor();
    const ocrArticle=page.locator('.source article').filter({hasText:'2030-02-03'}).first();
    const ocrBlockId=Number((await ocrArticle.getAttribute('id')).replace('block-',''));
    await ocrArticle.getByRole('button',{name:/문단 \d+ PDF 대조/}).click();
    const comparison=page.getByRole('region',{name:'OCR 날짜·금액 원본 대조'});
    const image=comparison.getByRole('img',{name:/PDF 원문 문단/});
    await image.waitFor();
    await image.evaluate(element=>element.decode());
    const rawOcr=await comparison.locator('.numeric-text').first().innerText();
    await ocrArticle.getByRole('button',{name:'OCR 보정 기록',exact:true}).click();
    const editor=page.getByLabel('보정 텍스트',{exact:true});
    const known='가상 수급인은 2030-02-03까지 120,000원을 납부한다.';
    await editor.fill(await editor.inputValue()===known?known.replace('계약 서류','계약  서류'):known);
    await page.getByLabel('원본 대조 사유').fill('가상 스캔의 육안 대조');
    await page.getByRole('button',{name:'보정 저장',exact:true}).click();
    await page.getByText('OCR 보정 이력 1건').waitFor();
    await comparison.getByRole('heading',{name:'최근 보정 1'}).waitFor();
    assert.equal(await comparison.locator('.numeric-text').first().innerText(),rawOcr);
    assert.deepEqual(await comparison.locator('.numeric-text').last().locator('mark').allTextContents(),
      ['2030-02-03','120,000원']);
    await comparison.getByText('OCR 인식 결과와 숫자 표현이 다릅니다. PDF 원본을 확인하세요.').waitFor();
    await comparison.getByText(/금액 인식값 .* → 보정값 120,000원/).waitFor();
    await page.getByLabel('현재 문서 버전에서 찾기').fill('120,000원');
    await page.getByRole('button',{name:'원문 찾기',exact:true}).click();
    await page.getByText('1 / 1 문단 · 문단 '+ocrBlockId,{exact:true}).waitFor();
    await page.getByLabel('질문',{exact:true}).fill('120,000원');
    const firstLookup=page.waitForResponse(response=>response.url().endsWith('/ask')&&response.request().method()==='POST',
      {timeout:90000});
    await page.getByRole('button',{name:'근거 조회',exact:true}).click();
    const firstLookupResponse=await firstLookup;
    const firstLookupBody=await firstLookupResponse.json();
    assert.equal(firstLookupResponse.status(),200,JSON.stringify(firstLookupBody));
    assert.equal(firstLookupBody.refs?.[0]?.id,ocrBlockId,JSON.stringify(firstLookupBody));
    assert.equal(firstLookupBody.refs?.[0]?.correction_id,1,JSON.stringify(firstLookupBody));
    await page.getByRole('button',{name:new RegExp('문단 '+ocrBlockId+' · OCR 보정 1 · .*120,000원')}).waitFor();
    await editor.fill(known.replace('120,000','125,000'));
    await page.getByLabel('원본 대조 사유').fill('가상 보정 이력 구분');
    await page.getByRole('button',{name:'보정 저장',exact:true}).click();
    await comparison.getByRole('heading',{name:'최근 보정 2'}).waitFor();
    await page.getByText('OCR 보정 이력 2건',{exact:true}).click();
    await page.getByText('조회 이후 OCR 보정이 갱신됐습니다. 다시 조회해 최신 보정을 확인하세요.').waitFor();
    await page.getByLabel('질문',{exact:true}).fill('125,000원');
    const latestLookup=page.waitForResponse(response=>response.url().endsWith('/ask')&&response.request().method()==='POST',
      {timeout:90000});
    await page.getByRole('button',{name:'근거 조회',exact:true}).click();
    const latestLookupResponse=await latestLookup;
    const latestLookupBody=await latestLookupResponse.json();
    assert.equal(latestLookupResponse.status(),200,JSON.stringify(latestLookupBody));
    assert.equal(latestLookupBody.refs?.[0]?.id,ocrBlockId,JSON.stringify(latestLookupBody));
    assert.equal(latestLookupBody.refs?.[0]?.correction_id,2,JSON.stringify(latestLookupBody));
    await page.getByRole('button',{name:new RegExp('문단 '+ocrBlockId+' · OCR 보정 2 · .*125,000원')}).waitFor();
    assert.equal(await page.getByText('조회 이후 OCR 보정이 갱신됐습니다. 다시 조회해 최신 보정을 확인하세요.').count(),0);
    await page.getByRole('button',{name:'보정 1 근거 선택',exact:true}).click();
    await comparison.getByRole('heading',{name:'근거로 선택한 보정 1'}).waitFor();
    await comparison.getByRole('heading',{name:'최근 보정 2'}).waitFor();
    if(process.env.TEST_OCR_SCREENSHOT) await comparison.screenshot({path:process.env.TEST_OCR_SCREENSHOT});
    await page.getByLabel('계약상 의무 주체').fill('수급인');
    await page.getByLabel('의무 행위').fill('가상 OCR 근거 검토');
    await page.getByLabel('기한 유형').selectOption('fixed');
    await page.getByLabel('고정일',{exact:true}).fill('2030-02-03');
    await page.getByLabel('이전 승인 의무').selectOption({label:'v1 · 가상 이전 납부'});
    await page.getByRole('button',{name:'의무 저장',exact:true}).click();
    const ocrReview=page.getByRole('region',{name:'OCR 보정 갱신 검토'});
    await ocrReview.getByRole('button',{name:new RegExp('문단 '+ocrBlockId+' · 근거 보정 1 → 최근 보정 2')}).waitFor();
    await page.getByLabel('검토 메모').fill('최근 보정을 대조하고 기존 근거와 기한 유지');
    assert.equal(await page.getByRole('button',{name:'승인',exact:true}).isDisabled(),true);
    await page.getByLabel('최신 OCR 보정과 저장된 근거를 대조했습니다.').check();
    assert.equal(await page.getByRole('button',{name:'승인',exact:true}).isDisabled(),true);
    await page.getByLabel('원본 PDF에서 OCR 인식 날짜와 숫자를 확인했습니다.').check();
    await page.getByRole('button',{name:'승인',exact:true}).click();
    await page.locator('.history').getByText(new RegExp('OCR 최신 보정 대조 · 문단 '+ocrBlockId+'.*보정 2')).waitFor();
    assert.equal(await ocrReview.count(),0);
    await page.getByRole('checkbox',{name:/승인 시 이전 의무/}).check();
    await page.getByLabel('검토 메모').fill('OCR 확인을 유지하고 이전 버전 일정 대체');
    assert.equal(await page.getByRole('button',{name:'승인',exact:true}).isDisabled(),true);
    await page.getByLabel('원본 PDF에서 OCR 인식 날짜와 숫자를 확인했습니다.').check();
    await page.getByRole('button',{name:'승인',exact:true}).click();
    await page.locator('.history').getByText('이전 OCR 보정 확인 유지 · 문단 '+ocrBlockId+' · 보정 2',{exact:true}).waitFor();
    assert.equal(await ocrReview.count(),0);
    assert.equal(await page.getByRole('checkbox',{name:/승인 시 이전 의무/}).count(),0);
    if(process.env.TEST_OCR_CARRY_SCREENSHOT) await page.locator('.history').screenshot({path:process.env.TEST_OCR_CARRY_SCREENSHOT});
    await editor.fill(known.replace('120,000원','1억 2,500만 원').replace('2030-02-03','2030년 2월 13일'));
    await page.getByLabel('원본 대조 사유').fill('승인 이후 보정 갱신 검토 흐름');
    await page.getByRole('button',{name:'보정 저장',exact:true}).click();
    await ocrReview.getByRole('button',{name:new RegExp('문단 '+ocrBlockId+' · 근거 보정 1 → 최근 보정 3')}).waitFor();
    await ocrReview.getByRole('button',{name:new RegExp('문단 '+ocrBlockId+' · 근거 보정 1 → 최근 보정 3')}).click();
    await comparison.getByText(/날짜 인식값 .* → 보정값 2030년2월13일/).waitFor();
    await comparison.getByText(/금액 인식값 .* → 보정값 1억2,500만원/).waitFor();
    assert.deepEqual(await comparison.locator('.numeric-text').last().locator('mark').allTextContents(),
      ['2030년 2월 13일','1억 2,500만 원']);
    await page.getByRole('button',{name:'← 계약 목록'}).click();
    const updatedContract=page.getByRole('button',{name:/가상 스캔 인식 시험/});
    await updatedContract.getByText('검토 대기 1건 · OCR 보정 재검토 1건 · 다음 기한 2030-02-03',{exact:true}).waitFor();
    await updatedContract.click();
    await page.getByRole('button',{name:/가상 OCR 근거 검토 승인/}).click();
    await ocrReview.getByRole('button',{name:new RegExp('문단 '+ocrBlockId+' · 근거 보정 1 → 최근 보정 3')}).waitFor();
    assert.equal(await page.getByLabel('최신 OCR 보정과 저장된 근거를 대조했습니다.').isChecked(),false);
    await page.getByLabel('이행 상태').selectOption('done');
    await page.getByText('완료 기록 전에 검토자가 최근 OCR 보정과 저장된 근거를 대조·확인해야 합니다.',{exact:true}).waitFor();
    assert.equal(await page.getByRole('button',{name:'이행 저장',exact:true}).isDisabled(),true);
    await page.getByLabel('이행 상태').selectOption('doing');
    await page.getByLabel('검토 메모').fill('추가 보정 대조와 기존 기한 유지');
    await page.getByLabel('최신 OCR 보정과 저장된 근거를 대조했습니다.').check();
    assert.equal(await page.getByRole('button',{name:'승인',exact:true}).isDisabled(),true);
    await page.getByLabel('원본 PDF에서 OCR 인식 날짜와 숫자를 확인했습니다.').check();
    if(process.env.TEST_OCR_REVIEW_SCREENSHOT) await ocrReview.screenshot({path:process.env.TEST_OCR_REVIEW_SCREENSHOT});
    await page.getByRole('button',{name:'승인',exact:true}).click();
    await page.locator('.history').getByText(new RegExp('OCR 최신 보정 대조 · 문단 '+ocrBlockId+'.*보정 3')).waitFor();
    assert.equal(await ocrReview.count(),0);
    await page.getByLabel('이행 상태').selectOption('done');
    await page.getByLabel('이행 메모').fill('최신 보정 재검토 이후 완료');
    await page.getByLabel('완료 증빙 번호 또는 링크').fill('가상 OCR 증빙');
    await page.getByRole('button',{name:'이행 저장',exact:true}).click();
    await page.getByText('승인 · 완료',{exact:true}).first().waitFor();
    await page.locator('#block-'+ocrBlockId).getByRole('button',{name:/문단 \d+ PDF 대조/}).click();
    await page.locator('#block-'+ocrBlockId).getByRole('button',{name:'OCR 보정 기록',exact:true}).click();
    await editor.fill(known.replace('120,000원','−125,000원'));
    await page.getByLabel('원본 대조 사유').fill('가상 숫자 대조에서 부호를 포함한 원문 확인');
    await page.getByRole('button',{name:'보정 저장',exact:true}).click();
    await comparison.getByRole('heading',{name:'최근 보정 4'}).waitFor();
    assert.deepEqual(await comparison.locator('.numeric-text').last().locator('mark').allTextContents(),
      ['2030-02-03','−125,000원']);
    await comparison.getByText(/금액 인식값 .* → 보정값 −125,000원/).waitFor();
    assert.equal(await comparison.locator('.numeric-text').first().innerText(),rawOcr);
    if(process.env.TEST_OCR_SIGN_SCREENSHOT) await comparison.screenshot({path:process.env.TEST_OCR_SIGN_SCREENSHOT});
    await page.getByRole('button',{name:'← 계약 목록'}).click();
    await page.getByRole('button',{name:/가상 스캔 인식 시험/}).getByText('검토 대기 0건',{exact:true}).waitFor();
    console.log('PASS: Korean OCR and separate correction history.');
    console.log('PASS: preserved a corrected negative amount and displayed its sign difference from actual OCR.');
    console.log('PASS: versioned review of later OCR corrections without replacing pinned evidence.');
    console.log('PASS: replaced a previous approved version while retaining its successor\'s OCR confirmation.');
  }
  if(process.env.TEST_OCR_MULTIPAGE_PDF) {
    await page.getByRole('button',{name:'계약',exact:true}).click();
    if(await page.getByRole('button',{name:'← 계약 목록'}).isVisible()) await page.getByRole('button',{name:'← 계약 목록'}).click();
    await page.getByLabel('계약명',{exact:true}).fill('가상 다중 페이지 OCR');
    await page.getByLabel('원문 파일').setInputFiles(process.env.TEST_OCR_MULTIPAGE_PDF);
    await page.getByRole('button',{name:'계약 등록',exact:true}).click();
    await page.getByRole('button',{name:'한국어 OCR 실행',exact:true}).click();
    await page.getByText('인식되지 않은 페이지 22, 23, 24쪽을 확인하세요.',{exact:true}).waitFor({timeout:60000});
    await page.getByLabel('OCR 시작 페이지',{exact:true}).fill('22');
    await page.getByRole('button',{name:'한국어 OCR 실행',exact:true}).click();
    await page.getByText('흰색 빈 페이지 24쪽은 텍스트 없이 처리했습니다. 원본 PDF는 보존됩니다.',{exact:true}).waitFor({timeout:60000});
    await page.getByText('OCR 인식 텍스트가 포함되어 있습니다. 근거를 원본 PDF와 대조하세요.',{exact:true}).waitFor();
    assert.equal(await page.getByRole('button',{name:'한국어 OCR 실행',exact:true}).count(),0);
    if(process.env.TEST_OCR_MULTIPAGE_SCREENSHOT) await page.screenshot({path:process.env.TEST_OCR_MULTIPAGE_SCREENSHOT});
    await page.locator('#block-1').getByText('Fictional digital source 2078-01-11.',{exact:true}).waitFor();
    const downloadPending=page.waitForEvent('download');
    await page.getByRole('button',{name:'원본 받기',exact:true}).click();
    const download=await downloadPending;
    assert.deepEqual(await readFile(await download.path()),await readFile(process.env.TEST_OCR_MULTIPAGE_PDF));
    console.log('PASS: mixed 24-page OCR, first-batch remainder, second-batch completion, white blank page notice and original bytes.');
  }
  if(process.env.TEST_REAL_ANALYSIS==='1') {
    await page.getByRole('button',{name:'계약',exact:true}).click();
    if(await page.getByRole('button',{name:'← 계약 목록'}).isVisible()) await page.getByRole('button',{name:'← 계약 목록'}).click();
    await page.getByLabel('계약명',{exact:true}).fill('가상 실제 모델 검토');
    await page.getByLabel('원문 파일').setInputFiles({
      name:'rag-example.txt',mimeType:'text/plain',buffer:Buffer.from('가상의 운영자는 2035-01-09까지 목록을 제출한다.')
    });
    await page.getByRole('button',{name:'계약 등록',exact:true}).click();
    await page.getByRole('button',{name:'모델 분석',exact:true}).click();
    await page.getByText('분석 요청을 등록했습니다.').waitFor();
    const candidate=page.getByRole('button',{name:/목록을 제출한다 후보/});
    await candidate.waitFor({timeout:90000});
    await candidate.click();
    assert.equal(await page.getByLabel('고정일',{exact:true}).inputValue(),'2035-01-09');
    await page.getByLabel('검토 메모').fill('합성 자료 원문 확인');
    await page.getByRole('button',{name:'승인',exact:true}).click();
    await page.getByRole('button',{name:'분석 검토 마치기'}).click();
    await page.getByText('모델 후보 검토를 마쳤습니다.').waitFor();
    await page.getByLabel('질문',{exact:true}).fill('목록 제출 날짜는?');
    await page.getByRole('button',{name:'근거 조회'}).click();
    await page.locator('blockquote').getByText('2035-01-09까지').waitFor({timeout:90000});
    await page.getByText('원문 인용 후보 · 적용 여부 확인 필요',{exact:true}).waitFor();
    console.log('PASS: background real-model inference, suggested deadline, durable approval, and verified RAG citation.');
    await page.getByRole('button',{name:'← 계약 목록'}).click();
    await page.getByLabel('계약명',{exact:true}).fill('가상 지시 범위 대조');
    const unresolved='매수인은 2096-07-14까지 교정 기록표를 제출한다. 다만 이를 갈음하는 경우 공급자는 예비 부품을 반환한다.';
    await page.getByLabel('원문 파일').setInputFiles({name:'unresolved-reference.txt',mimeType:'text/plain',buffer:Buffer.from(unresolved)});
    await page.getByRole('button',{name:'계약 등록',exact:true}).click();
    await page.getByLabel('질문',{exact:true}).fill('매수인의 교정 기록표 제출 기한은?');
    const unresolvedResponse=page.waitForResponse(response=>response.url().endsWith('/ask')&&response.request().method()==='POST',
      {timeout:90000});
    await page.getByRole('button',{name:'근거 조회',exact:true}).click();
    const unresolvedResult=await unresolvedResponse;
    const unresolvedBody=await unresolvedResult.json();
    assert.equal(unresolvedResult.status(),200,JSON.stringify(unresolvedBody));
    assert.equal(unresolvedBody.verified_answer,false,JSON.stringify(unresolvedBody));
    assert.equal(unresolvedBody.refs[0].text,unresolved);
    await page.getByText(unresolvedBody.answer,{exact:true}).waitFor();
    console.log('PASS: withheld a date quote when a replacement condition had an unresolved reference.');
    await page.getByRole('button',{name:'← 계약 목록'}).click();
    await page.getByLabel('계약명',{exact:true}).fill('가상 문어체 금지 대조');
    const prohibition='매수인은 2096-07-14까지 교정 기록표를 제출하여서는 아니 된다.';
    await page.getByLabel('원문 파일').setInputFiles({name:'formal-prohibition.txt',mimeType:'text/plain',buffer:Buffer.from(prohibition)});
    await page.getByRole('button',{name:'계약 등록',exact:true}).click();
    await page.getByLabel('질문',{exact:true}).fill('매수인의 교정 기록표 제출 기한은?');
    const prohibitionResponse=page.waitForResponse(response=>response.url().endsWith('/ask')&&response.request().method()==='POST',
      {timeout:90000});
    await page.getByRole('button',{name:'근거 조회',exact:true}).click();
    const prohibitionResult=await prohibitionResponse;
    const prohibitionBody=await prohibitionResult.json();
    assert.equal(prohibitionResult.status(),200,JSON.stringify(prohibitionBody));
    assert.equal(prohibitionBody.verified_answer,false,JSON.stringify(prohibitionBody));
    assert.equal(prohibitionBody.refs[0].text,prohibition);
    await page.getByText(prohibitionBody.answer,{exact:true}).waitFor();
    console.log('PASS: withheld a date quote from a formal prohibition and preserved the original wording.');
    const ownedMoney='구매자의 보증금은 84,000원이다.';
    for(const scenario of [
      {name:'다른 주체 금액 분리',source:ownedMoney+'\n공급자의 보증금은 92,000원이다.\n다만 폐업한 경우 공급자의 보증금은 면제된다.',verified:true},
      {name:'같은 주체 상충 금액',source:ownedMoney+'\n구매자의 보증금은 92,000원이다.',verified:false},
      {name:'400문단 원문 근거 보완',
       source:[...Array.from({length:399},(_,n)=>'구매자의 보증금 금액은 문서 분류 항목이며 번호는 Q'+n+'이다.'),ownedMoney].join('\n'),
       question:'구매자의 보증금 금액은 얼마인가요?',ids:[400],verified:true},
      {name:'금액과 기한 전체 답변',source:'구매자의 보증금은 84,000원이며 구매자는 2289-04-17까지 보증금을 납부한다.',
       question:'구매자의 보증금 금액과 납부기한은?',expected:'구매자의 보증금은 84,000원이며 구매자는 2289-04-17까지 보증금을 납부한다.',verified:true},
      {name:'기한만 있는 복합 질문 보류',source:'구매자는 2289-04-17까지 보증금을 납부한다.',
       question:'구매자의 보증금 금액과 납부기한은?',joint:true,verified:false,ids:[1]},
      {name:'명시된 합계',source:'구매자의 대금과 보증금의 합계는 165,000원이다.',
       question:'구매자의 대금과 보증금의 합계는 얼마인가요?',expected:'구매자의 대금과 보증금의 합계는 165,000원이다.',verified:true},
      {name:'명시되지 않은 합계 보류',source:'구매자의 대금은 120,000원이며 보증금은 45,000원이다.',
       question:'구매자의 대금과 보증금의 합계는 얼마인가요?',missing:true,verified:false,ids:[1]},
      {name:'기본 금액을 반환액으로 사용하지 않음',source:ownedMoney,
       question:'구매자의 보증금 반환금액은 얼마인가요?',missing:true,verified:false,ids:[1]},
      {name:'자연스러운 금액 요청',source:'구매자의 보증금 금액은 84,000원이다.',
       question:'구매자의 보증금 금액 좀 알려줘',expected:'구매자의 보증금 금액은 84,000원이다.',verified:true},
      {name:'금액 없는 자연스러운 요청 보류',source:'구매자는 2289-04-17까지 보증금을 납부한다.',
       question:'구매자의 보증금은 얼만가요?',missing:true,verified:false,ids:[1]},
      {name:'다른 조항의 금액 조건 대조',source:'제3조 (정산) '+ownedMoney+' 제8조를 적용한다.\n제8조 (특칙) 검사에 불합격한 경우 위 금액을 감액한다.',verified:false,ids:[1,2]},
      {name:'생략된 금액 조건 대조',source:ownedMoney+'\n다만 검사에 불합격한 경우 위 금액을 감액한다.',verified:false,ids:[1,2]},
      {name:'다른 비용을 가리키는 조건 분리',source:ownedMoney+'\n구매자의 수리비는 92,000원이다.\n다만 검사에 불합격한 경우 위 금액을 감액한다.',verified:true},
      {name:'계약금과 계약금액 구분',source:'구매자의 계약금은 92,000원이며 구매자의 계약금액은 840,000원이다.',
       question:'구매자의 계약금액은 얼마인가요?',expected:'구매자의 계약금은 92,000원이며 구매자의 계약금액은 840,000원이다.',verified:true},
      {name:'다른 종류의 금액 인용 보류',source:'구매자의 공급가액은 840,000원이다.',question:'구매자의 부가세액은 얼마인가요?',verified:false,ids:[1],missing:true},
      {name:'명시되지 않은 세금 계산 보류',source:'구매자의 계약금액은 840,000원이다.',question:'구매자의 부가세를 더한 계약금액은 얼마인가요?',verified:false,ids:[1],missing:true},
      {name:'명시한 통화와 원문 단위 일치',source:'구매자의 보증금은 840 USD이다.',question:'구매자의 보증금은 몇 달러인가요?',expected:'구매자의 보증금은 840 USD이다.',verified:true},
      {name:'다른 통화를 환산 없이 인용하지 않음',source:'구매자의 보증금은 840 USD이다.',question:'구매자의 보증금은 몇 원인가요?',verified:false,ids:[1],missing:true},
      {name:'비율을 절대 금액으로 인용하지 않음',source:'구매자의 보증금은 기준금액의 7%로 정한다.',question:'구매자의 보증금은 몇 원인가요?',verified:false,ids:[1],missing:true},
      {name:'동일 금액의 통화 표기 차이 허용',source:'구매자의 보증금은 KRW 84,000이며 구매자의 보증금은 ₩+084000.00이다.',
       expected:'구매자의 보증금은 KRW 84,000이며 구매자의 보증금은 ₩+084000.00이다.',verified:true},
      {name:'통화 표기와 실제 값의 차이 구분',source:'구매자의 보증금은 KRW 84,000이며 구매자의 보증금은 ₩84001.00이다.',verified:false,ids:[1]},
      {name:'같은 값이어도 잘린 소수 인용 보류',source:'참고 '.repeat(110)+'구매자의 보증금은 $125.'+'0'.repeat(60)+'이다.',verified:false,ids:[1],missing:true},
      {name:'명시된 조정 전 총액 인용',source:'구매자의 보증금은 84,000원이며 구매자의 총액은 840,000원이다.',
       question:'구매자의 총액은 얼마인가요?',expected:'구매자의 보증금은 84,000원이며 구매자의 총액은 840,000원이다.',verified:true},
      {name:'제외 후 총액에 조정 전 값을 인용하지 않음',source:'구매자의 보증금은 84,000원이며 구매자의 총액은 840,000원이다.',
       question:'구매자의 보증금을 제외한 총액은 얼마인가요?',verified:false,ids:[1],missing:true},
      {name:'계산 결과를 명시된 계약금액으로 대체하지 않음',source:'구매자의 보증금은 84,000원이며 구매자의 수리비는 92,000원이며 구매자의 계약금액은 840,000원이다.',
       question:'구매자의 보증금과 수리비를 더한 계약금액은 얼마인가요?',verified:false,ids:[1],missing:true},
      {name:'자연스러운 언제인가요 질문',source:'구매자는 2297-03-17까지 보고서를 제출한다.',question:'구매자의 보고서는 언제인가요?',expected:'2297-03-17까지',verified:true},
      {name:'붙임 대상과 기한 질문',source:'구매자는 2297-03-17까지 보고서를 제출한다.',question:'구매자의 보고서제출기한은?',expected:'2297-03-17까지',verified:true},
      {name:'날 질문의 다른 당사자 인용 보류',source:'공급자는 2297-03-17까지 보고서를 제출한다.',question:'구매자의 보고서를 제출하는 날은?',verified:false,ids:[1],missing:true},
      {name:'날 질문의 조건 원문 검토',source:'구매자는 검사가 완료된 경우 2297-03-17까지 보고서를 제출한다.',question:'구매자의 보고서를 제출하는 날은?',verified:false,ids:[1],date:true},
      {name:'의무 질문 활용형',source:'구매자는 2297-03-17까지 보고서를 제출한다.',question:'구매자의 보고서를 언제 제출해야해요?',expected:'2297-03-17까지',verified:true},
      {name:'의무 질문에서 권리를 의무로 인용하지 않음',source:'구매자는 2297-03-17까지 보고서를 제출할 수 있다.',question:'구매자의 보고서제출해야할기한은?',verified:false,ids:[1],missing:true},
      {name:'기한이 뭔가요 질문',source:'구매자는 2297-03-17까지 보고서를 제출한다.',question:'구매자의 보고서 기한은 뭔가요?',expected:'2297-03-17까지',verified:true},
      {name:'기한 질문에서도 권리와 의무 구분',source:'구매자는 2297-03-17까지 보고서를 제출할 수 있다.',question:'구매자의 보고서 기한은 뭔가요?',verified:false,ids:[1],missing:true},
    ]) {
      await page.getByRole('button',{name:'← 계약 목록'}).click();
      await page.getByLabel('계약명',{exact:true}).fill('합성 금액 '+scenario.name);
      await page.getByLabel('원문 파일').setInputFiles({name:'money-claims.txt',mimeType:'text/plain',buffer:Buffer.from(scenario.source)});
      await page.getByRole('button',{name:'계약 등록',exact:true}).click();
      await page.getByRole('heading',{name:'계약 원문'}).waitFor();
      await page.getByLabel('질문',{exact:true}).fill(scenario.question||'구매자의 보증금은 얼마인가요?');
      const responsePromise=page.waitForResponse(response=>response.url().endsWith('/ask')&&response.request().method()==='POST',
        {timeout:90000});
      await page.getByRole('button',{name:'근거 조회',exact:true}).click();
      const response=await responsePromise;
      const body=await response.json();
      assert.equal(response.status(),200,JSON.stringify(body));
      assert.equal(body.verified_answer,scenario.verified,JSON.stringify(body));
      assert.deepEqual(body.refs.map(ref=>ref.id),scenario.ids||(scenario.verified?[1]:[1,2]));
      if(scenario.verified) assert.equal(body.answer,scenario.expected||ownedMoney);
      else if(scenario.joint) assert.match(body.answer,/금액·기한·조건·예외/);
      else if(scenario.missing) assert.match(body.answer,/원문.*검토/);
      else if(scenario.date) assert.match(body.answer,/기한·조건·예외|원문.*검토/);
      else {
        assert.match(body.answer,/금액·조건·예외/);
        assert.doesNotMatch(body.answer,/기한/);
      }
      await page.getByText(body.answer,{exact:true}).first().waitFor();
      console.log('PASS: source evidence '+scenario.name+' and displayed source/answer.');
    }
  }
  await page.getByRole('button',{name:'검토 대기',exact:true}).click();
  await page.getByLabel('검토 유형').selectOption('deadline');
  await page.getByLabel('검토 항목 검색').fill('은하 검수');
  await page.getByRole('button',{name:/은하 검수.*선행 사건 발생일 확인/}).waitFor();
  await page.getByLabel('검토 유형').selectOption('qualifier');
  await page.getByLabel('검토 항목 검색').fill('나무 보관');
  await page.getByText('검토 항목 1건',{exact:true}).waitFor();
  await page.getByRole('button',{name:/나무 보관.*예외 원문 대조/}).click();
  await page.getByRole('button',{name:'기한 계산 미리보기',exact:true}).click();
  await page.getByText(/예상 기한 미정 · 예외 적용 여부 확인 필요/).waitFor();
  await page.getByLabel('예외 적용 여부').selectOption('applies');
  await page.getByRole('button',{name:'의무 저장',exact:true}).click();
  await page.getByText('의무를 저장했습니다.',{exact:true}).waitFor();
  await page.getByLabel('검토 메모').fill('가상 보존 명령 예외 확인');
  const approveException = page.getByRole('button',{name:'승인',exact:true});
  assert.equal(await approveException.isDisabled(),true);
  await page.getByLabel('인용 원문에서 조건·예외의 적용 여부를 확인했습니다.').check();
  await approveException.click();
  await page.getByText(/조건·예외 원문 확인/).waitFor();
  await page.getByText(/예외로 일정 제외 · 예외 적용으로 일정 미등록/).waitFor();
  await page.getByLabel('질문',{exact:true}).fill('예외로 일정에서 제외된 의무는?');
  await page.getByRole('button',{name:'근거 조회'}).click();
  await page.getByText('승인 기록에서 조회했습니다.',{exact:true}).waitFor();
  await page.getByRole('button',{name:'← 계약 목록'}).click();
  await page.getByLabel('계약명',{exact:true}).fill('가상 조항 연결');
  await page.getByLabel('원문 파일').setInputFiles({name:'linked.txt',mimeType:'text/plain',buffer:Buffer.from(
    '제4조 (지급) 구매자는 2032-02-29까지 지급한다.\n제9조 (면제) 제4조에도 불구하고 면제 대상은 제외한다.'
  )});
  await page.getByRole('button',{name:'계약 등록',exact:true}).click();
  await page.getByLabel('현재 문서 버전에서 찾기').fill(' 제4조 ');
  await page.getByRole('button',{name:'원문 찾기',exact:true}).click();
  await page.getByText('1 / 2 문단 · 문단 1',{exact:true}).waitFor();
  await page.getByRole('button',{name:'다음 결과',exact:true}).click();
  await page.getByText('2 / 2 문단 · 문단 2',{exact:true}).waitFor();
  await page.locator('#block-1').getByRole('button',{name:'근거 선택',exact:true}).click();
  await page.getByLabel('계약상 의무 주체').fill('구매자');
  await page.getByLabel('의무 행위').fill('가상 지급');
  await page.getByRole('button',{name:'의무 저장'}).click();
  await page.getByRole('button',{name:'문단 2 원문 보기'}).click();
  assert.match(await page.locator('#block-2').getAttribute('class'),/highlight/);
  await page.getByRole('button',{name:'문단 2 근거 추가'}).click();
  await page.getByText('수정한 의무를 저장한 뒤 승인할 수 있습니다.').waitFor();
  await page.getByRole('button',{name:'의무 저장'}).click();
  await page.getByRole('button',{name:/문단 2 · 제9조/}).waitFor();
  await page.getByLabel('검토 메모').fill('제9조 적용 여부를 대조함');
  await page.getByLabel('인용 원문에서 조건·예외의 적용 여부를 확인했습니다.').check();
  await page.getByRole('button',{name:'승인',exact:true}).click();
  await page.getByText(/조건·예외 원문 확인/).waitFor();
  console.log('PASS: linked an exception from a different article and audited the approval.');
  await page.getByRole('button',{name:'← 계약 목록'}).click();
  await page.getByLabel('계약명',{exact:true}).fill('가상 암시 조건 검토');
  await page.getByLabel('원문 파일').setInputFiles({name:'implicit.txt',mimeType:'text/plain',buffer:Buffer.from(
    '제3조 (정산) 구매자는 2032-02-29까지 대금을 지급한다.\n'+
    '제9조 (지급 보류) 구매자는 검수 미완료 시 대금 지급을 보류한다.\n'+
    '제12조 (다른 당사자) 공급자는 검수 미완료 시 대금 지급을 보류한다.'
  )});
  await page.getByRole('button',{name:'계약 등록',exact:true}).click();
  await page.locator('#block-1').getByRole('button',{name:'근거 선택',exact:true}).click();
  await page.getByLabel('계약상 의무 주체').fill('구매자');
  await page.getByLabel('의무 행위').fill('대금 지급 검토');
  await page.getByRole('button',{name:'의무 저장',exact:true}).click();
  const implicitCandidates=page.getByRole('region',{name:'연결할 조건·예외 후보'});
  await implicitCandidates.getByText(/명시적 참조 없음.*같은 당사자/).waitFor();
  assert.equal(await implicitCandidates.getByRole('button',{name:'문단 3 근거 추가'}).count(),0);
  assert.equal(await page.getByLabel('조건',{exact:true}).inputValue(),'');
  assert.equal(await page.getByRole('button',{name:'승인',exact:true}).isDisabled(),true);
  if(process.env.TEST_CLAUSE_SCREENSHOT) await implicitCandidates.screenshot({path:process.env.TEST_CLAUSE_SCREENSHOT});
  await page.getByLabel('검토 메모').fill('후보 적용 여부를 대조했고 이번에는 근거에 연결하지 않음');
  await page.getByLabel('인용 원문에서 조건·예외의 적용 여부를 확인했습니다.').check();
  await page.getByRole('button',{name:'승인',exact:true}).click();
  await page.locator('.history').getByText(/문단 2 · 명시적 참조 없음.*같은 당사자/).waitFor();
  await implicitCandidates.getByRole('button',{name:'문단 2 원문 보기'}).click();
  assert.match(await page.locator('#block-2').getAttribute('class'),/highlight/);
  await implicitCandidates.getByRole('button',{name:'문단 2 근거 추가'}).click();
  await page.getByRole('button',{name:'의무 저장',exact:true}).click();
  await page.getByRole('button',{name:/문단 2 · 제9조/}).waitFor();
  assert.equal(await page.getByLabel('조건',{exact:true}).inputValue(),'');
  await page.getByLabel('검토 메모').fill('명시적 참조 없는 지급 보류 문단을 원문과 대조함');
  await page.getByLabel('인용 원문에서 조건·예외의 적용 여부를 확인했습니다.').check();
  await page.getByRole('button',{name:'승인',exact:true}).click();
  await page.getByText(/조건·예외 원문 확인/).first().waitFor();
  console.log('PASS: reviewed an implicit condition candidate, excluded another actor, audited an unlinked candidate reason, manually linked evidence, and approved.');
  await page.getByRole('button',{name:'로그아웃',exact:true}).click();
  await page.getByLabel('계정').fill('viewer');
  await page.getByLabel('비밀번호').fill('Demo-Contract-2026!');
  await page.getByRole('button',{name:'로그인',exact:true}).click();
  await page.getByRole('button',{name:/유리별 공급/}).waitFor();
  assert.equal(await page.getByRole('button',{name:/가상 브라우저 지급 계약/}).count(),0);
  assert.equal(await page.getByRole('heading',{name:'계약 원문'}).count(),0);
  console.log('PASS: register, cite exact excerpt, edit, approve, view calendar, complete, replace a version, attach and download recurrence evidence, create a business calendar.');
} finally {
  await browser.close();
}
