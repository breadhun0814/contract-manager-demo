# GitHub 업로드 없이 다른 컴퓨터로 이어받기

이 안내와 `contract-manager-local-20261126-21b2c95.bundle`을 함께 복사합니다. 로컬 묶음은 GitHub에 올리지 않았습니다. Git 이력·코드·인수인계·합성 검증 기록을 포함하고, 실제 계약·로컬 DB·백업·키·내려받은 기본 모델은 전달 대상으로 넣지 않았습니다.

- 전달 커밋: `21b2c959650a27b0c582a4a1ee5dd4cce11a9f6a`
- 실제 앱 검증 코드: `a5ab938f0b30d89e00db73a7fe16297949a9692e`
- 고정 문항의 실제 로컬 모델 API 경로: 정답 인용24/30·보류6·오인용0. 보류6건은 미해결입니다.
- 검색 결과 전용 기존 평가는54/60·보류5·오인용0이며 실제 앱 경로의 보류 감소로 일반화하지 않습니다.
- 이 묶음 뒤에 추가한 마감 메타데이터가 있어도 앱 코드는 위 고정 소스입니다.

## 1. 파일 확인과 복제

Git을 설치한 Windows PowerShell에서 복사한 파일 폴더로 이동합니다. 기존 작업 폴더에 덮어쓰지 말고 존재하지 않는 새 폴더 이름을 사용합니다.

```powershell
Get-FileHash -Algorithm SHA256 .\contract-manager-local-20261126-21b2c95.bundle
git clone --branch codex/money-claims-20261126 .\contract-manager-local-20261126-21b2c95.bundle .\contract-manager-continue
Set-Location .\contract-manager-continue
git status --short --branch
git log -1 --oneline
```

묶음 SHA-256은 `edb211453d3b3ef26750fd11214bafcbb50845ad1189ed8a85df854e30851146`입니다. 복제 커밋은21b2c95, 브랜치는codex/money-claims-20261126이어야 합니다. 이 로컬 묶음만으로 복제할 수 있으며 이 단계에서 GitHub 인증은 필요 없습니다. 복제된 origin은 로컬 묶음을 가리킵니다. GitHub 업로드는 사용자가 다시 요청한 때만 진행합니다.

## 2. 설치와 이어하기

`AGENTS.md`, `HANDOFF.md`, `CONTINUE_PROMPT.md`, `README.md`, `evaluation/VERIFICATION.md`를 읽습니다. Windows Python3.12를 설치하고 HANDOFF 순서대로 기본 합성 데모→로컬 Qwen/E5/v3→Tesseract kor+eng를 확인합니다. 실제 계약 백업이 별도로 없다면 합성 데이터를 사용합니다. 기본 모델과 ML 환경·OCR 실행 파일은 새 컴퓨터에서 별도로 준비합니다. 실제 모델 실행에는 모델 설정을 비우는 start-demo.ps1을 쓰지 않고 HANDOFF의 직접 실행 절차를 따릅니다.

기본 설치 후 소스 일치를 확인합니다. 결과 이름이 이미 있으면 새 이름을 사용합니다.

```powershell
.\.venv\Scripts\python.exe evaluation/verify_handoff.py --manifest evaluation/handoff-20261126.json --output runs/new-pc-source-integrity.json
```

파일 일치는 설치·모델·OCR·정확도 검사를 대신하지 않습니다. 같은 물리 Windows에서 이 묶음을 새 폴더로 실제 복제해 브랜치/커밋·깨끗한 작업 상태·앱 이력·819개 소스 일치를 확인했습니다. 새 컴퓨터·새 환경 설치·복제 폴더의 모델/OCR 추론까지 실행한 결과는 아닙니다. 복제 폴더에 모델이 없는 상태의 선택적 모델 검사를 통과로 세지 않습니다.

새 Codex에는 저장소 안의 `CONTINUE_PROMPT.md` 내용을 붙여넣고 실제 작업 폴더를 지정합니다. 남은 앱 API 보류6건을 새 독립 개발 자료로 진단하고 보호된 고정/확인 자료로 규칙을 맞추지 않습니다. 확인504/504와 개발 변형1000/1000은 독립 기업 정확도로 합산하지 않습니다.
