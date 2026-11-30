# Contract Manager Demo · 계약 의무 관리

계약 원문에서 의무와 기한을 확인하고, 조건·예외를 검토한 뒤 승인과 이행 기록으로 연결하는 프로젝트입니다. 공개 체험 사이트와 실제 애플리케이션 전체 소스를 함께 제공합니다.

**[데모 사이트 열기](https://breadhun0814.github.io/contract-manager-demo/)** · [실제 앱 전체 소스](application/) · [설치·인수인계](HANDOFF.md) · [Codex 이어하기](CONTINUE_PROMPT.md)

## 브라우저에서 체험하기

- **원문과 의무**: 원문 구절을 근거로 선택하고, 날짜와 관련 예외를 검토한 뒤 확정합니다.
- **조건·예외**: 적용 여부를 확인하기 전에는 확정을 막고, 예외 적용을 확인하면 일정 등록에서 제외합니다.
- **OCR 숫자 대조**: 잘못 인식한 예시 금액을 원본과 비교하고 보정합니다.
- **버전과 일정**: 새 문서 버전의 근거를 확인한 뒤 일정을 대체하고 이전 이력을 표시합니다.

체험은 **합성 데이터와 브라우저 안의 고정 로직**으로 실행됩니다. 실제 계약 서버·AI·외부 API에 연결하지 않으므로 방문이나 체험으로 AI 토큰을 사용하지 않습니다. 새로고침하면 체험 상태가 초기화됩니다.

## 프로젝트 구성

실제 애플리케이션은 React·TypeScript·FastAPI·SQLAlchemy를 사용하고, 로컬 Qwen·E5·Qdrant·Tesseract를 연결하는 구조입니다. 루트의 HTML·CSS·JavaScript는 공개 소개 화면이며, 실제 앱은 `application` 폴더에 있습니다. GitHub Pages에서 Python API나 실제 모델이 실행되지는 않습니다.

원본 `breadhun0814/contract-manager`의 최신 main 커밋 `211448a0b85509875541b127cd0b2f5179ce51f0`에 있는 Git 추적 파일 **864개 전체**를 내용 변경 없이 포함했습니다. API, UI, 화면 빌드, 테스트, 합성 예제, 평가 기록, 학습 어댑터, 설치·인수인계 문서가 모두 들어 있습니다. [SOURCE_SNAPSHOT.json](SOURCE_SNAPSHOT.json)에 파일 목록과 원본 Git blob ID를 기록했습니다. Git 변경 이력과 실험 브랜치는 복사하지 않았습니다.

### Windows Python 3.12로 실제 앱 실행

```powershell
git clone --branch main https://github.com/breadhun0814/contract-manager-demo.git
cd contract-manager-demo/application
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup-demo.ps1
```

`http://127.0.0.1:8000`에서 **demo / Demo-Contract-2026!**로 로그인합니다. 실제 모델·OCR 연결과 별도 백업 복원은 [application/HANDOFF.md](application/HANDOFF.md)를 따릅니다. 이 폴더의 AGENTS.md와 README.md도 먼저 읽으세요. 원본 문서의 옛 저장소 주소·비공개 표현은 당시 기록이므로, 이 저장소에서는 위의 새 복제 주소와 `application` 경로를 사용합니다.

## 검증 결과의 범위

포트폴리오의 기능·평가 수치는 원본 저장소 커밋 `211448a0b85509875541b127cd0b2f5179ce51f0`에 기록된 **2026-11-26 검증 결과**입니다.

| 기록된 검사 | 결과 |
| --- | --- |
| PostgreSQL 기능 회귀 | 331/331 통과 |
| SQLite 기능 회귀 | 329 통과, PostgreSQL 전용 2건 제외 |
| 실제 로컬 Qwen·E5 고정 합성 60문항 | 정답 인용 24, 올바른 보류 30, 불필요한 보류 6 |

고정 60문항의 오인용은 0건이지만 실제 기업 계약의 정확도를 보장하지 않습니다. 실제 계약 평가, 독립적인 OCR 정확도 평가와 미해결 보류 개선은 남아 있습니다. 위 백엔드 검사를 이번 포트폴리오 게시 과정에서 다시 실행한 것은 아닙니다.

2026-11-30 포트폴리오 작업에서는 주요 승인 분기, OCR 불일치·일치, 새 버전 일정 대체, 초기화, 설명 전환과 모바일 메뉴를 브라우저로 확인했습니다. [게시·수정 안내](HANDOFF.md)에서 이번 게시 결과를 확인할 수 있습니다.

소스 통합 시에는 864개 원본 파일이 모두 일치함을 확인했습니다. 실제 앱 런타임은 수정하지 않았으며, 이번 통합에서 앱 재설치·전체 회귀·실제 모델·OCR 검사를 새로 실행한 것은 아닙니다.

## 파일과 자료

- `index.html`, `style.css`, `app.js`: 공개 화면 및 브라우저 체험
- `assets/mark.svg`: 포트폴리오 아이콘
- `assets/ocr-evidence.png`: 원본 저장소의 `evaluation/screenshots/ocr-latest-correction-20261124.png`에서 가져온 **가상 계약의 합성 검증 화면**
- `.nojekyll`: GitHub Pages의 정적 파일 게시 설정
- `application/`: 원본 main의 실제 앱 파일 864개 전체
- `SOURCE_SNAPSHOT.json`, `verify_source_snapshot.py`: 복사한 원본 파일 목록 및 Git 인덱스 일치 검사

실제 계약, DB, 백업, API 키, 모델 파일을 포함하지 않습니다. 참고한 디자인은 [Classroom Live 포트폴리오](https://breadhun0814.github.io/classroom-live-java/)입니다.

## 로컬 미리보기 및 수정

저장소를 복제한 뒤 폴더에서 다음 명령으로 실행합니다.

```powershell
python -m http.server 8000 --bind 127.0.0.1
```

브라우저에서 `http://127.0.0.1:8000/`을 엽니다. Pages 게시 원본은 `main`의 루트(`/`)입니다. 수정 후 `main`에 푸시하면 GitHub Pages가 다시 게시합니다.
