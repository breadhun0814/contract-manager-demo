'use strict';
const $ = (selector) => document.querySelector(selector);
const all = (selector) => [...document.querySelectorAll(selector)];
const state = { selected: false, exception: 'unknown', checked: false, approved: false, ocrChecked: false, versionApproved: false };
const descriptions = {
  review: '원문의 위치와 내용을 확인하고, 해당 구절을 의무의 근거로 연결합니다.',
  condition: '조건·예외의 연결 후보와 실제 적용 여부는 별도로 검토합니다.',
  ocr: 'OCR이 인식한 숫자를 원본과 비교하고, 보정한 내용을 다시 확인합니다.',
  version: '새 문서의 근거를 검토하고 승인한 뒤에 기존 일정을 대체합니다.'
};
function activateTab(name, focus = false) {
  all('[data-tab]').forEach(button => {
    const active = button.dataset.tab === name;
    button.setAttribute('aria-selected', String(active));
    button.tabIndex = active ? 0 : -1;
    if (active && focus) button.focus();
  });
  all('.demo-pane').forEach(panel => { panel.hidden = panel.id !== `panel-${name}`; });
  $('#demo-explanation').textContent = descriptions[name];
}
all('[data-tab]').forEach(button => {
  button.addEventListener('click', () => activateTab(button.dataset.tab));
  button.addEventListener('keydown', event => {
    const buttons = all('[data-tab]');
    const index = buttons.indexOf(button);
    let next;
    if (event.key === 'ArrowRight') next = (index + 1) % buttons.length;
    if (event.key === 'ArrowLeft') next = (index - 1 + buttons.length) % buttons.length;
    if (event.key === 'Home') next = 0;
    if (event.key === 'End') next = buttons.length - 1;
    if (next !== undefined) { event.preventDefault(); activateTab(buttons[next].dataset.tab, true); }
  });
});
all('[data-open-tab]').forEach(button => button.addEventListener('click', () => activateTab(button.dataset.openTab, true)));
function updateReview() {
  $('#source-quote').classList.toggle('selected', state.selected);
  $('#select-quote').textContent = state.selected ? '원문 근거 선택됨' : '이 구절을 근거로 선택';
  $('#evidence-text').textContent = state.selected ? '문단 1 · 제4조 공급대금 지급' : '원문에서 구절을 선택하세요.';
  const canApprove = state.selected && state.checked && state.exception !== 'unknown';
  $('#approve-obligation').disabled = !canApprove || state.approved;
  const badge = $('#review-status');
  const help = $('#approval-help');
  if (state.approved) {
    badge.textContent = state.exception === 'applied' ? '예외 적용 확인' : '승인됨'; badge.className = 'pill green';
    help.textContent = '합성 체험의 검토 결과입니다. 실제 서버나 일정에는 저장하지 않습니다.';
  } else if (!state.selected) {
    badge.textContent = '근거 선택 전'; badge.className = 'pill amber';
    help.textContent = '원문에서 구절을 선택해 의무와 연결하세요.';
  } else if (state.exception === 'unknown') {
    badge.textContent = '예외 검토 대기'; badge.className = 'pill amber';
    help.textContent = '조건·예외 탭에서 예외 적용 여부를 먼저 확인하세요.';
  } else {
    badge.textContent = '원문 확인 필요'; badge.className = 'pill blue';
    help.textContent = state.exception === 'applied' ? '원문 대조 확인 후 확정하면 면제 이유를 남기고 일정을 등록하지 않습니다.' : '원문 대조 확인 후 확정하면 2027년 1월 15일 일정으로 등록됩니다.';
  }
}
$('#select-quote').addEventListener('click', () => { state.selected = true; updateReview(); });
$('#review-check').addEventListener('change', event => { state.checked = event.target.checked; updateReview(); });
all('input[name="exception"]').forEach(input => input.addEventListener('change', () => {
  state.exception = input.value;
  state.approved = false;
  state.checked = false;
  $('#review-check').checked = false;
  $('#approval-result').textContent = '';
  $('#approval-result').className = 'demo-feedback';
  const preview = $('#condition-preview');
  preview.className = 'decision-preview' + (input.value === 'unknown' ? '' : ' positive');
  const messages = {
    unknown: '적용 여부 확인 전에는 기한을 확정하지 않습니다.',
    'not-applied': '미적용으로 확인했습니다. 의무 검토에서 원문을 대조하고 승인하면 일정을 등록합니다.',
    applied: '적용으로 확인했습니다. 의무 검토에서 확정하면 면제 사유를 남기고 일정을 제외합니다.'
  };
  preview.textContent = messages[input.value];
  updateReview();
}));
$('#approve-obligation').addEventListener('click', () => {
  if (!state.selected || !state.checked || state.exception === 'unknown') return;
  state.approved = true;
  const result = $('#approval-result');
  result.className = 'demo-feedback success';
  result.textContent = state.exception === 'applied'
    ? '예외 적용을 기록했습니다. 지급 의무의 일정은 등록하지 않습니다. (합성 체험)'
    : '검토를 확정했습니다. 공급대금 지급 · 2027. 01. 15. 일정이 등록됐습니다. (합성 체험)';
  updateReview();
});
$('#fill-ocr').addEventListener('click', () => { $('#ocr-amount').value = '1,200,000'; $('#ocr-amount').focus(); });
$('#check-ocr').addEventListener('click', () => {
  const input = $('#ocr-amount');
  const validFormat = /^\s*(?:\d{1,3}(?:,\d{3})+|\d+)\s*$/.test(input.value);
  const correct = validFormat && Number(input.value.replace(/,/g, '').trim()) === 1200000;
  const result = $('#ocr-result');
  result.className = 'demo-feedback ' + (correct ? 'success' : 'error');
  result.textContent = correct ? '원본의 1,200,000원과 일치합니다. 보정 1 · 대조 확인 완료. (합성 체험)' : '원본의 1,200,000원과 다릅니다. 숫자를 다시 대조해 주세요.';
  input.setAttribute('aria-invalid', String(!correct));
  state.ocrChecked = correct;
});
$('#replace-check').addEventListener('change', event => { $('#approve-version').disabled = !event.target.checked || state.versionApproved; });
$('#approve-version').addEventListener('click', () => {
  if (!$('#replace-check').checked) return;
  state.versionApproved = true;
  $('#approve-version').disabled = true;
  $('#old-event').className = 'timeline-event replaced';
  $('#old-event p').textContent = '버전 1 · 이전 이력 보존';
  $('#new-event').className = 'timeline-event current';
  $('#new-event p').textContent = '버전 2 · 승인됨';
  $('#version-status').className = 'pill green';
  $('#version-status').textContent = '버전 2 승인';
  $('#version-result').className = 'demo-feedback success';
  $('#version-result').textContent = '승인 일정이 2027. 02. 10.으로 대체됐습니다. 이전 버전의 이력은 보존합니다. (합성 체험)';
});
$('#reset-demo').addEventListener('click', () => {
  Object.assign(state, { selected:false, exception:'unknown', checked:false, approved:false, ocrChecked:false, versionApproved:false });
  $('#review-check').checked = false;
  $('input[name="exception"][value="unknown"]').checked = true;
  $('#condition-preview').className = 'decision-preview';
  $('#condition-preview').textContent = '적용 여부 확인 전에는 기한을 확정하지 않습니다.';
  $('#approval-result').className = 'demo-feedback'; $('#approval-result').textContent = '';
  $('#ocr-amount').value = '1,700,000'; $('#ocr-amount').removeAttribute('aria-invalid');
  $('#ocr-result').className = 'demo-feedback'; $('#ocr-result').textContent = '원본에 적힌 숫자를 확인하고 보정해 보세요.';
  $('#replace-check').checked = false; $('#approve-version').disabled = true;
  $('#old-event').className = 'timeline-event'; $('#old-event p').textContent = '버전 1 · 승인됨';
  $('#new-event').className = 'timeline-event future'; $('#new-event p').textContent = '버전 2 · 승인 대기';
  $('#version-status').className = 'pill blue'; $('#version-status').textContent = '버전 1 유지';
  $('#version-result').className = 'demo-feedback'; $('#version-result').textContent = '새 버전을 승인하기 전에는 기존 일정을 유지합니다.';
  updateReview(); activateTab('review'); $('#tab-review').focus();
});
const routes = {
  document: {
    steps: [['입력','PDF · DOCX · TXT'],['문서 처리','문단 · 위치 · OCR 보정'],['검토','근거 인용 · 조건 확인'],['확정','사람의 승인 · 일정 · 증빙']],
    text:'원본을 보존하고 문서 버전·문단·보정 번호를 연결합니다. 모델이 의무 후보를 제안해도 승인은 검토자가 수행합니다.'
  },
  query: {
    steps: [['검색','E5 · Qdrant'],['제안','Qwen · 원문 인용 후보'],['대조','당사자 · 행위 · 조건 확인'],['결과','확인된 인용 또는 답변 보류']],
    text:'선택한 버전의 원문과 최신 보정본을 검색합니다. 질문과 근거의 당사자·행위·조건이 맞는지 대조하고, 확정할 수 없는 경우 검토를 유지합니다.'
  }
};
all('[data-route]').forEach(button => button.addEventListener('click', () => {
  all('[data-route]').forEach(item => item.setAttribute('aria-pressed', String(item === button)));
  const route = routes[button.dataset.route];
  const flow = $('#route-flow'); flow.replaceChildren();
  route.steps.forEach(([label,value],index) => {
    if (index) flow.append(document.createElement('i'));
    const node = document.createElement('div'); if(index === 3) node.className = 'route-final';
    const span = document.createElement('span'); span.textContent=label;
    const strong = document.createElement('strong'); strong.textContent=value;
    node.append(span,strong); flow.append(node);
  });
  $('#route-description').textContent = route.text;
}));
const menuButton = $('#menu-toggle');
function closeMenu(){ menuButton.setAttribute('aria-expanded','false'); menuButton.setAttribute('aria-label','메뉴 열기'); $('#main-nav').classList.remove('open'); }
menuButton.addEventListener('click', () => {
  const open = menuButton.getAttribute('aria-expanded') !== 'true';
  menuButton.setAttribute('aria-expanded',String(open)); menuButton.setAttribute('aria-label',open ? '메뉴 닫기' : '메뉴 열기');
  $('#main-nav').classList.toggle('open',open);
});
all('#main-nav a').forEach(link => link.addEventListener('click',closeMenu));
document.addEventListener('keydown', event => { if(event.key === 'Escape') closeMenu(); });
const dialog = $('#ocr-dialog');
$('#open-ocr-image').addEventListener('click', () => dialog.showModal());
$('#close-ocr-image').addEventListener('click', () => dialog.close());
dialog.addEventListener('click', event => { if(event.target === dialog){ const r=dialog.getBoundingClientRect(); if(event.clientX<r.left || event.clientX>r.right || event.clientY<r.top || event.clientY>r.bottom) dialog.close(); } });
$('#copy-install').addEventListener('click', async () => {
  const text = $('#install-command').textContent.trim();
  try {
    if (!navigator.clipboard?.writeText) throw new Error('Clipboard unavailable');
    await navigator.clipboard.writeText(text); $('#copy-status').textContent = '설치 명령을 복사했습니다. PowerShell에 붙여넣으세요.';
  } catch {
    const selection = window.getSelection(); const range = document.createRange();
    range.selectNodeContents($('#install-command')); selection.removeAllRanges(); selection.addRange(range);
    $('#copy-status').textContent = '명령을 선택했습니다. Ctrl+C 또는 복사 메뉴로 가져가세요.';
  }
});
updateReview();
