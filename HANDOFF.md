# Contract Manager Demo 인수인계

- 공개 저장소: https://github.com/breadhun0814/contract-manager-demo
- 공개 사이트: https://breadhun0814.github.io/contract-manager-demo/
- GitHub Pages 원본: `main`, 루트(`/`), `.nojekyll`
- 실제 애플리케이션: `application/`. 원본 `breadhun0814/contract-manager` 최신 main `211448a0b85509875541b127cd0b2f5179ce51f0`의 파일 864개 전체
- 이전 Sites 게시본과 독립적으로 관리합니다. 이 저장소에는 Sites 식별자나 인증 정보를 넣지 않습니다.

## 다른 컴퓨터에서 실제 앱 시작

```powershell
git clone --branch main https://github.com/breadhun0814/contract-manager-demo.git
cd contract-manager-demo/application
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup-demo.ps1
```

Windows Python 3.12가 필요합니다. 합성 데모 로그인은 `demo / Demo-Contract-2026!`입니다. 기존 작업이 있으면 브랜치와 미저장 변경부터 확인하고 보존합니다. `application/AGENTS.md`, HANDOFF.md, CONTINUE_PROMPT.md, README.md, PLAN.md, evaluation/VERIFICATION.md를 먼저 읽습니다.

모델·OCR 연결과 실제 백업 복원은 `application/HANDOFF.md`를 따릅니다. 원본 문서의 옛 저장소 주소와 비공개 표현은 당시 기록입니다. 이 저장소에서는 위의 새 주소를 복제하고 `application`에서 명령을 실행합니다. 실제 모델 실행에 `start-demo.ps1`을 사용하면 모델 설정을 비운다는 원본 주의사항도 유지합니다.

`SOURCE_SNAPSHOT.json`에 864개 파일의 원본 Git blob ID를 기록했습니다. 다음 검사는 Git 인덱스와 원본 파일 목록의 일치를 확인하며, 앱 실행 검사는 아닙니다.

```powershell
# 저장소 루트에서 실행
python verify_source_snapshot.py
```

실제 앱 파일의 내용은 변경하지 않았습니다. 원본 앱의 설치·전체 회귀·모델·OCR 검사를 이번 통합에서 새로 수행한 결과로 설명하지 않습니다. 원본 Git 변경 이력과 실험 브랜치는 복사하지 않았습니다. 이전 이름인 `contract-manager-portfolio` 대신 새 데모 주소를 갤러리에 사용하세요.

## 수정 순서

1. 브랜치와 미저장 변경을 확인하고 기존 작업을 보존합니다.
2. HTML·CSS·JS를 수정하고 로컬 정적 서버로 확인합니다. 상대 경로를 유지해야 프로젝트 하위 주소에서도 자산을 읽습니다.
3. `node --check app.js`를 실행합니다.
4. 원문 선택·예외 적용 여부·대조 확인의 승인 조건, OCR 숫자 불일치/일치, 버전 대체와 초기화를 확인합니다.
5. 작은 화면의 메뉴와 가로 넘침을 확인합니다.
6. 사용자가 GitHub 업로드를 요청한 경우 커밋·푸시하고 Pages 배포와 공개 주소를 확인합니다.

## 검증을 구분할 것

원본 프로젝트의 2026-11-26 백엔드·실제 모델 검증 기록과, 2026-11-30에 직접 확인한 포트폴리오 브라우저 동작을 구분합니다. 원본의 미해결 보류 6건과 실제 기업 계약 평가의 한계를 유지합니다. 단순 화면 체험을 실제 모델·OCR 실행 결과로 설명하지 않습니다.

## 공개 범위

공개 소개 자료·합성 체험과 원본 main의 실제 앱 전체 소스를 관리합니다. 실제 계약이나 DB·백업·키·내려받은 기본 모델은 원본 Git 추적 파일에 없으며 이 저장소에도 추가하지 않습니다. 공개 사이트의 방문자 입력과 선택은 브라우저 메모리에서만 처리하며, 실제 AI나 계약 서버를 호출하지 않습니다. 실제 앱은 내 컴퓨터에서 별도로 실행합니다. 이번 요청은 이름 변경과 원본 main 파일 전체의 공개 업로드에 대한 승인입니다. 이후 업로드는 사용자가 요청할 때만 합니다.

## 갤러리 등록용 요약

계약 원문을 근거로 의무와 기한을 검토하고, 조건·예외 적용과 승인 이력을 관리하는 프로젝트입니다. 합성 계약으로 원문 연결, 예외에 따른 일정 제외, OCR 숫자 대조, 문서 버전별 일정 변경을 체험할 수 있습니다. 실제 앱은 로컬 Qwen·E5·Tesseract를 활용하며, 공개 체험은 AI 호출 없이 브라우저에서 실행됩니다.

갤러리에 등록할 때는 위 공개 사이트 주소를 사용합니다. 등록 화면에 기수가 없으면 담당 관리자의 기수 추가가 필요합니다.
