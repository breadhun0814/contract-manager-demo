# 계약 의무 관리

계약 담당자가 원문에서 의무와 기한을 확인하고 승인·이행을 기록하는 한국어 웹 앱입니다. 계약상 의무 주체와 내부 담당자를 별도로 관리합니다.

다른 컴퓨터에서는 [HANDOFF.md](HANDOFF.md) 순서로 합성 데모→로컬 모델·OCR→필요 시 별도 백업 복원을 진행하세요. [Codex 이어하기 프롬프트](CONTINUE_PROMPT.md)를 함께 제공합니다.

`main`의 실행 코드는 검증본 `a5ab938f0b30d89e00db73a7fe16297949a9692e`입니다. 실제 로컬 모델의 앱 요청 경로에서 고정60문항은54/60·정답 인용24/30·보류6·오인용0입니다. 보류6건은 미해결입니다.15시40분 실험은 추가 오인용이 발견돼 main에 적용하지 않고 별도 브랜치에 보존합니다.

[실험 실패·재현·다음 개발](evaluation/EXPERIMENTAL_1540_HANDOFF_20261126.md) · [게시 확인·직접 실행·미검증](evaluation/GITHUB_HANDOFF_20261126.md). 새 합성 자료의 성과는 독립 기업 정확도가 아닙니다. 실제 계약·DB·백업·키·기본 모델은 별도로 준비합니다.

## Windows에서 실행

릴리스 ZIP을 실행하려면 Python 3.12가 필요합니다. 압축을 푼 뒤 `contract-manager` 폴더에서 다음 명령을 실행하세요.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\setup-demo.ps1
```

[로컬 앱](http://127.0.0.1:8000)을 열고 **demo / Demo-Contract-2026!**로 로그인합니다. 다시 실행할 때는 `start-demo.ps1`을 사용합니다. 화면을 수정하고 다시 빌드할 때는 Node.js 22.12 이상과 npm을 준비해 `setup-demo.ps1 -BuildFrontend`를 실행합니다.

Python 런처가 설치되어 있지 않으면 설치 스크립트의 `-PythonPath` 옵션으로 Python 3.12 실행 파일 경로를 지정할 수 있습니다.

Linux에서는 Python 3.12를 준비하고 같은 폴더에서 실행합니다. ZIP에 포함된 화면을 사용하면 Node.js가 필요 없습니다. 화면을 다시 빌드하려면 Node.js 22.12 이상에서 `npm ci`와 `npm run build`를 실행하세요.

```bash
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.lock
export DATABASE_URL=sqlite:///demo.sqlite ENABLE_DEMO=1
export AI_CHECKPOINT_PATH=runs/demo-analysis.sqlite AI_INDEX_PATH=runs/demo-qdrant
python manage.py upgrade
python manage.py seed-demo
python -m uvicorn api:app --host 127.0.0.1 --port 8000
```

의존성 잠금 및 실제 설치·실행 검증은 Windows x64에서 수행했습니다. Linux 설치 가이드는 실행 검증이 남아 있습니다.

## 업무 흐름

1. `examples`의 합성 TXT 또는 직접 준비한 PDF·DOCX를 등록합니다. 계약 ID와 문서 버전별로 원본, SHA-256, 위치 정보를 저장합니다. 업로드는 8 MiB, PDF 100쪽, 문서 텍스트 50만 자까지 지원합니다.
2. 문단 전체를 근거로 선택하거나 원문에서 글을 드래그하고 **선택한 구절 추가**를 눌러 정확한 인용 범위를 저장합니다. PDF는 인용이 포함된 원본 영역을 표시합니다.
3. 당사자, 의무, 조건, 기한과 담당자를 검토합니다. **기한 계산 미리보기**로 승인 전에 예상 날짜와 정책을 확인할 수 있습니다. 승인한 일정은 표와 월간 달력에 표시됩니다.
4. 매월 반복 의무는 회차별로 이행을 기록합니다. 완료 증빙에는 사내 전표 번호, 링크 또는 PDF·PNG·JPEG·UTF-8 TXT 파일을 사용할 수 있습니다. 첨부는 최대 8 MiB이며 계약 접근 권한이 있어야 다운로드할 수 있습니다.
5. 새 문서를 문서 버전으로 추가하면 조항의 추가·변경·삭제 범위를 대조할 수 있습니다. 이전 의무와 연결한 뒤 **승인 시 이전 의무의 일정을 대체**하는 옵션으로 공개 일정의 교체를 확정합니다. 이전 증빙과 이력은 보존됩니다.

조건·예외가 입력됐거나 인용 문단에서 관련 표현을 찾으면 **검토 대기함**에 원문 대조 사유가 표시됩니다. 다른 조항이 `제4조에도 불구하고`처럼 해당 조항 번호를 명시적으로 참조하면 **연결할 조건·예외 후보**로 표시합니다. 문단을 열어 대조하고 적용되는 문단을 **근거 추가**로 연결한 뒤 의무를 저장하세요. 적용하지 않은 후보는 검토 메모에 판단을 남길 수 있으며 승인 이력에 그 문단 번호와 후보 이유가 기록됩니다. 후보를 찾는 범위는 같은 문서 버전입니다. 조건의 실제 충족은 별도 필드로 관리하며, 필요한 사건이 확인되지 않으면 기한을 미정으로 표시합니다.

조항 번호 없이도 `「지급 보류」에 따른다`처럼 인용한 제목을 명시적으로 참조하면 후보를 찾습니다. 대상 제목이 같은 버전에 중복되면 검토 대기함에서 제목 중복을 표시합니다.

명시적인 참조가 없으면 같은 조항의 앞뒤 인접 조건 문단, 또는 같은 당사자와 구체적인 업무 표현이 겹치는 조건 문단을 검토 후보로 찾습니다. 조항 구분이 없는 문서에서도 인접 문단을 확인합니다. **명시적 참조 없음**과 후보 이유를 함께 표시하며, 조건·예외나 일정에는 자동 반영하지 않습니다. 다른 당사자로 인식되거나 조항 번호가 중복되는 경우는 추정 연결을 보류합니다. 표현에 따른 후보 탐색이므로 무관한 문단이 나오거나 관련 문단을 놓칠 수 있습니다. 후보에 없는 문단은 **현재 문서 버전에서 찾기**로 원문이나 최신 OCR 보정에서 문구를 찾아 직접 연결할 수 있습니다.

예외 내용이 있으면 **예외 적용 여부**를 선택합니다. 확인 전에는 날짜를 확정하지 않고, 적용되는 의무는 일정 미등록 사유를 표시합니다. 미적용으로 확인하면 기존 방식으로 기한을 계산합니다. 일정이 빠졌다가 다시 등록될 때 같은 반복 회차의 이행 기록을 이어갑니다.

**검토 대기함**에서 조건·예외, 기한 확인, OCR 날짜·숫자, 모델 분석 완료로 좁힐 수 있습니다. 계약명과 의무명으로도 검색할 수 있습니다.

### 5분 시연

1. **1분 · 등록** — 데모로 로그인한 뒤 `examples/demo-1.txt`를 새 이름으로 등록합니다. 가상 계약 **유리별 공급**을 열면 미리 연결된 **샘플 분석**도 볼 수 있습니다.
2. **2분 · 승인과 증빙** — **유리별 공급**의 대금 후보를 선택해 인용으로 이동하고, `2027-01-15`를 대조한 뒤 기한 미리보기와 승인을 진행합니다. 일정에서 날짜를 확인하고 증빙 번호를 넣어 완료합니다.
3. **1분 · 보류** — **은하 검수**에서 실제 검수 완료일이 없을 때 기한을 미정으로 유지하는 모습을 확인합니다. **돌담 설치**에서는 서로 다른 두 날짜를 원문에서 대조합니다.
4. **1분 · 모델 미연결** — 기본 데모 구성에서 첫 단계에 등록한 문서의 분석을 요청합니다. 실제 모델 연결이 필요하다는 안내를 확인하고 같은 계약에 수동 의무를 추가해 검토를 이어갈 수 있습니다.

문단 간 조건 검토를 시연하려면 `examples/cross-article-review.txt`를 등록하고 제1조에 근거를 둔 지급 의무를 저장하세요. 「정산 보류」의 조건 문단과 제4조 지급 면제가 후보로 표시됩니다. 제7조를 근거로 만든 의무에서는 운송 예외 제목 중복을 확인할 수 있습니다.

명시적 참조 없는 사례는 `examples/implicit-clause-review.txt`를 사용하세요. 제1조를 근거로 지급 의무를 저장하면 같은 구매자의 제3조 보류 문단이 후보로 표시되고 다른 당사자의 제4조는 제외됩니다. 제5조를 근거로 저장하면 바로 다음 조건 문단이 후보로 표시됩니다. 원문을 확인한 뒤 근거와 조건 필드를 직접 정리해 승인합니다.

### 기한 정책

- 날짜만 원문에 명시되어 있으면 날짜로 관리하고 ICS도 종일 일정으로 내보냅니다. 분 단위 시각은 원문 시간대를 확인한 후 서울 표시용 일시와 UTC 시점을 저장합니다. 서울·UTC·도쿄·싱가포르·런던·파리·뉴욕·로스앤젤레스 시간대를 지원합니다. 일광 절약 시간으로 존재하지 않거나 두 번 발생한 시각은 검토 대상으로 둡니다.
- 사건 상대일은 실제 발생일, 초일 포함 여부, 달력일/영업일, 휴일 조정 근거를 사용합니다. 둘 이상의 사건 중 가장 이른 날이나 가장 늦은 날을 쓰는 경우 모든 발생일을 확인하기 전까지 기한은 미정입니다.
- 관리자 화면에서 휴무 요일과 공휴일을 지정한 영업일 달력 버전을 만들 수 있습니다. 새 버전으로 날짜가 바뀌는 기존 의무를 확인하고 각 의무에서 달력을 바꿔 재승인합니다. 공휴일 목록은 운영자가 지정합니다.
- 매월 반복은 원래 날짜를 유지합니다. 해당 일이 없는 달에는 월말을 쓰거나 건너뛰도록 선택합니다. 반복 횟수는 검사할 개월 수입니다. 개별 회차의 완료 여부와 증빙은 다른 회차와 분리합니다.

### 한국어 OCR

텍스트가 없는 PDF 페이지를 로컬 Tesseract로 인식할 수 있습니다. Windows에 Tesseract와 `kor`·`eng` 언어 데이터를 준비한 뒤 앱을 시작하는 셸에서 경로를 지정합니다. [Tesseract 설치 안내](https://github.com/tesseract-ocr/tessdoc/blob/main/Installation.md) · [한국어·영어 언어 데이터](https://github.com/tesseract-ocr/tessdata_fast/tree/4.1.0)

```powershell
$env:OCR_TESSERACT = 'C:\Program Files\Tesseract-OCR\tesseract.exe'
$env:OCR_TESSDATA = 'C:\Program Files\Tesseract-OCR\tessdata'
$env:OCR_LANGUAGES = 'kor+eng'
powershell -NoProfile -ExecutionPolicy Bypass -File .\start-demo.ps1
```

스캔 문서에서 **한국어 OCR 실행**을 누릅니다. 인식 문단의 **PDF 대조**를 누르면 원본 PDF 영역과 인식 결과가 나란히 표시됩니다. 날짜·금액 등의 숫자 표현은 인식 결과, 최신 보정, 현재 근거로 선택한 이전 보정에서 각각 강조합니다. 인식 결과와 보정의 숫자 표현이 다르면 차이를 표시합니다. 검토자가 원본과 대조해 보정 이력을 남기고 보정본을 인용하면 해당 보정 버전이 의무 근거에 기록됩니다. 같은 문단의 이전 인용 및 원본 파일은 보존됩니다. OCR 텍스트에 근거해 기한을 승인할 때는 원본 PDF의 날짜와 숫자도 확인합니다. 해당 확인 체크가 보이는 동안에는 체크 전 승인을 제한합니다. 한 요청에서 미처리 비백색 페이지를 최대 20쪽 처리합니다. 외부에서 처리한 인식 PDF를 새 버전으로 등록하는 방식도 있습니다.

저장된 근거와 다른 OCR 보정이 생기면 **검토 대기함 → OCR 날짜·숫자**에서 미완료 의무를 다시 확인할 수 있습니다. 승인된 일정과 ICS는 검토 중에도 기존 승인 내용으로 유지됩니다. 최신 보정을 근거로 선택하고 기한을 수정해 재승인하거나, 원본과 대조한 뒤 기존 근거를 유지하는 사유를 검토 메모에 남기세요. **최신 OCR 보정과 저장된 근거를 대조했습니다.**를 확인해 승인하면 당시 보정 번호를 이력에 기록합니다. 확인 중 새 보정이 생기면 재확인해야 합니다. 확인한 승인 의무를 나중에 이전 버전의 대체로 승인하면 확인 번호를 유지하며 **이전 OCR 보정 확인 유지**로 이력에 표시합니다. 의무를 수정하거나 검토 상태로 되돌리면 다시 대조해야 합니다. 완료한 의무의 이력은 보존하며, 재검토하려면 이행 상태를 다시 엽니다.

완전히 흰색으로 렌더링된 페이지는 텍스트 없이 처리하고 해당 쪽을 화면에 안내합니다. 빈 페이지는 실제 OCR 20쪽 한도에 포함하지 않으며 원본 PDF에 그대로 남습니다. 비백색 픽셀이 남은 페이지를 읽지 못하면 계속 미해결로 표시합니다. 전체가 흰색 빈 페이지인 PDF는 읽을 내용이 없다고 안내합니다.

다중 페이지 합성 재현은 `python -m tests.ocr_multipage_rehearsal --font 'C:\Windows\Fonts\malgun.ttf' --output runs/ocr-multipage.json`으로 실행합니다. 디지털 본문·가로/세로 스캔·회전·빈 페이지가 있는 24쪽 PDF를 만들고 두 차례 처리, 원문 보존·좌표·영역 이미지를 검사합니다. `TEST_OCR_MULTIPAGE_PDF`에 생성한 PDF의 전체 경로를 지정하면 Chrome 검사에서도 확인합니다.

앞쪽에 인식 실패 페이지가 몰려 있으면 **OCR 시작 페이지**를 지정해 뒤 본문부터 처리할 수 있습니다. 기본값은 1이며 해당 시작 쪽 이후의 미처리 비백색 페이지를 최대 20쪽 인식합니다. 앞쪽 미해결 페이지도 계속 안내하므로 원본을 대조해 별도 OCR 처리본 등으로 보완합니다. 읽은 페이지의 텍스트·보정은 재처리하지 않습니다.

최근 OCR 보정과의 검토 확인이 남아 있으면 새 완료 기록을 저장할 수 없습니다. 검토자가 원본과 대조해 확인한 뒤 완료를 기록합니다. 진행·보류·다시 열기는 사용할 수 있으며, 보정 전에 완료한 기록의 동일 재전송은 기존 기록을 반환합니다.

OCR은 단일 앱 인스턴스에서 최대 2건씩 실행합니다. 같은 문서를 실행 중이면 HTTP 409, 다른 두 문서가 실행 중이면 HTTP 503을 반환합니다. 완료 뒤 새로고침하거나 다시 요청할 수 있습니다. 실패한 요청도 슬롯을 해제합니다.

## 로컬 모델 연결

모델 설정 없이 합성 데모와 수동 검토, 원문 키워드 검색을 사용할 수 있습니다. Qwen 추출과 다국어 E5 임베딩을 시험하려면 Windows PowerShell에서 아래 명령을 실행합니다. 공개 모델 다운로드는 약 1.4 GB입니다. 프로젝트에 Qwen LoRA 어댑터와 평가 기록을 포함했습니다. [Qwen 모델 카드](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct) · [다국어 E5 모델 카드](https://huggingface.co/intfloat/multilingual-e5-small)

Windows에서 PyTorch 설치 중 경로가 너무 길다는 오류가 나면, 프로젝트 폴더에서 아래 명령으로 짧은 경로에 별도 가상환경을 만들고 이어지는 설치 명령의 첫 줄 대신 이 `$ContractPython`을 사용하세요.

```powershell
$ContractModelEnv = Join-Path $env:LOCALAPPDATA 'cm-ml'
py -3.12 -m venv $ContractModelEnv
$ContractPython = Join-Path $ContractModelEnv 'Scripts\python.exe'
```

```powershell
$ContractPython = '.\.venv\Scripts\python.exe'
& $ContractPython -m pip install -r requirements.lock -r requirements-ml.lock
& $ContractPython download_models.py
$env:DATABASE_URL = 'sqlite:///demo.sqlite'
$env:ENABLE_DEMO = '1'
$env:AI_CHECKPOINT_PATH = 'runs/demo-analysis.sqlite'
$env:AI_INDEX_PATH = 'runs/demo-qdrant'
$env:AI_LOCAL_MODEL = (Resolve-Path 'runs/models/qwen').Path
$env:AI_LOCAL_EMBED_MODEL = (Resolve-Path 'runs/models/e5').Path
$env:AI_LOCAL_ADAPTER = (Resolve-Path 'evaluation/adapter-qwen-ko-v3').Path
$env:AI_EXTRACTION_MODE = 'spans'
$env:AI_LOCAL_DEVICE = 'cpu'
$env:AI_ALLOW_OPENAI = '0'
& $ContractPython manage.py upgrade
& $ContractPython manage.py seed-demo
& $ContractPython -m uvicorn api:app --host 127.0.0.1 --port 8000
```

Windows에서 RTX 4060과 CUDA 12.8 환경의 실행을 재현하려면 기본 ML 의존성을 설치한 뒤 다음 명령을 사용합니다. [PyTorch GPU 설치 안내](https://pytorch.org/get-started/locally/)

`AI_EXTRACTION_MODE`를 생략하면 로컬 모델은 원문 구절 추출(`spans`), 외부 제공자는 일반 JSON 추출을 사용합니다. 필요하면 `spans` 또는 `json`으로 명시할 수 있습니다. 다른 값은 분석을 시작하기 전에 설정 오류로 거부합니다.

```powershell
& $ContractPython -m pip install --upgrade --no-deps --index-url https://download.pytorch.org/whl/cu128 'torch==2.9.1+cu128'
$env:AI_LOCAL_DEVICE = 'cuda'
```

일반 TXT/PDF/DOCX 버전에서 **모델 분석**을 시작합니다. 브라우저에서 다른 업무를 하면서 처리 상태를 확인할 수 있습니다. 로컬 원문 구절 추출에서 형식이나 근거 검증이 실패한 묶음은 최대 8개까지 문단별로 한 번 더 시도합니다. 재시도 후에도 확인되지 않은 문단은 번호를 표시합니다. 후보와 실패 문단을 검토하고 **분석 검토 마치기**를 누릅니다. 재시작 후 중단된 작업을 다시 요청하면 가능한 경우 체크포인트에서 이어집니다.

RAG는 현재 계약과 버전의 검색 결과에서 원문에 있는 구절을 인용 후보로 제시합니다. 기한 후보가 여러 개이거나 질문과 일치하는 근거를 찾지 못하면 검색 문단을 보여주고 답변을 보류합니다. 기한 질의의 문장 주어에서 인식한 당사자나 담당자는 인용 후보의 주어와 대조합니다. 면제 대상을 특정한 기한 질문은 검색 문단을 검토하도록 보류합니다. 달력 날짜를 명시적으로 요청하면 원문의 유효한 연·월·일을 확인합니다. 사건 상대일을 계산하려면 승인 일정에서 사건 발생일과 계산 기준을 확인하세요. “기한 미정인 의무는?”과 “예외로 일정에서 제외된 의무는?”은 해당 버전의 승인 기록에서 원문 근거와 사유를 조회합니다.

키워드·모델 질의는 OCR 문단에 보정 이력이 있으면 최신 보정본을 검색하고 보정 번호를 출처에 표시합니다. 보정이 바뀌면 원문 검색 벡터를 다시 만들며, 조회 도중 보정이 바뀐 요청은 재조회를 안내합니다. 이미 저장한 의무 근거는 선택 당시의 원본·보정 번호를 유지합니다. 모델 의무 추출은 기존 OCR 인식본을 기준으로 하므로, 후보를 저장·승인할 때 보정 근거를 직접 확인해 연결하세요.

`해든센터의 점검표 제출 기한`처럼 소유격으로 지정한 당사자도 원문 주어와 대조합니다. 명확히 구분되는 긍정 의무의 절은 당사자·목적어·행위·날짜를 대조하며, 연결이 모호하면 보류합니다. `경우`, `시`, `다만` 등의 관련 조건·예외가 있으면 기한 인용을 보류하고 원문을 표시합니다. 명확히 다른 독립 의무만 제한적으로 구분하며 적용 여부를 자동 판정하지 않습니다. 같은 문단의 뒤 문장에 있는 예외도 함께 확인합니다. 이는 적용 여부를 자동 판정하는 기능이 아니므로, 조건이 충족된 사례도 원문 검토가 필요할 수 있습니다. 당사자와 조건 탐지는 지원하는 한국어 표현에 대한 규칙이며 모든 조직명·표현을 인식하지는 않습니다.

기한 질문에서 인식한 업무와 그 대상도 원문과 대조합니다. 같은 당사자의 다른 대상·업무 날짜, 또는 한 문장에 나열한 여러 업무 중 어느 것에 날짜가 속하는지 모호한 경우에는 답변을 보류합니다. 동의어나 복잡한 어순은 원문 검토가 필요할 수 있습니다.

### 외부 OpenAI 연결

`AI_ALLOW_OPENAI=1`과 `OPENAI_API_KEY`를 서버에 설정하고 로컬 모델 설정을 비웁니다. 실제 전송은 화면에서 현재 작업에 동의했을 때 이루어집니다. 임베딩에는 선택 버전의 문단 텍스트가 전달되며, 질의에는 질문과 검색한 원문·최신 OCR 보정 문단이 사용됩니다. 전송에 동의하지 않으면 최신 보정본의 로컬 키워드 검색을 사용합니다. 이 환경에서는 OpenAI 서비스 실호출을 실행하지 않았습니다. [환경 변수 예시](.env.example)

## 개발 및 평가 재현

최신11월26일 결과는 [최종 정확도 검증](evaluation/FINAL_ACCURACY_20261126.md)을 따릅니다. 다음 두 문단은11월25일 게시 코드의 역사 기록입니다.

앱 코드 `1468865`에서 실제 OCR 활성 SQLite222건 중220건 통과·PostgreSQL 전용2건 제외, PostgreSQL222건 모두 통과, 실제 Qwen·E5·Tesseract Chrome11개 흐름과 합성 백업 복원·분석 재개를 확인했습니다. 같은 컴퓨터의 기존 환경에서 수행한 검사와 이번 GitHub 인계의 새 Python 환경 설치 검사는 [게시 인계 확인](evaluation/GITHUB_HANDOFF_20261125.md)에서 구분합니다. 다른 물리 PC·실제 기업 계약·독립 OCR·외부 OpenAI·Linux·SSO·운영 배포는 미검증입니다.

고정60건은 이전 인계52→53건 정답·보류7→6건·오인용1건 유지입니다. 이전 정답52건은 유지하고 보류1건을 해결했으며 남은7건은 완료되지 않았습니다. 새 합성 개발·확인 자료는 같은 작성자·관련 구조 계열입니다. 기존 최종 사례를 규칙 맞춤 자료로 쓰지 않았습니다. cb436e3의240건 실제 모델 검사와 최종1468865의240건 규칙 검사·42건 실제 모델 검사를 구분합니다. [당시 상세 기록](evaluation/ACCURACY_1600_20261125.md) · [검증 이력](evaluation/VERIFICATION.md)

아래는 필요한 검사별 명령입니다. 실제 모델은 ML 환경, GPU 학습은 별도 CUDA 환경을 준비합니다. 기존 출력은 보존하고 새 이름으로 실행하세요. 일상 개발에서는 변경에 필요한 검사부터 수행합니다.

```powershell
& $ContractPython -m unittest discover -s tests -v
& $ContractPython -m tests.restore_rehearsal
& $ContractPython -m tests.review_queue_scale
& $ContractPython clause_evaluate.py --data evaluation/fixtures/implicit-clauses-20261124.json --output runs/implicit-clause-evaluation.json
npm.cmd ci
npm.cmd run build
npx.cmd playwright install chromium
& $ContractPython tests/run_browser.py
& $ContractPython ml.py validate --dataset ko-2026-11-v3
& $ContractPython ml.py train --dataset ko-2026-11-v3 --device cuda --steps 360 --model runs/models/qwen --adapter runs/retrained-qwen --output runs/training.json
& $ContractPython ml.py evaluate --dataset ko-2026-11-v3 --device cuda --skip-rag --model runs/models/qwen --adapter runs/retrained-qwen --output runs/heldout.json
& $ContractPython rag_evaluate.py --suite guard --device cuda --model runs/models/qwen --adapter evaluation/adapter-qwen-ko-v3 --embed-model runs/models/e5 --output runs/rag-guard.json
& $ContractPython rag_evaluate.py --suite roles --device cuda --model runs/models/qwen --adapter evaluation/adapter-qwen-ko-v3 --embed-model runs/models/e5 --output runs/rag-roles.json
& $ContractPython rag_evaluate.py --suite calendar --device cuda --model runs/models/qwen --adapter evaluation/adapter-qwen-ko-v3 --embed-model runs/models/e5 --output runs/rag-calendar.json
& $ContractPython rag_evaluate.py --suite parties --device cuda --model runs/models/qwen --adapter evaluation/adapter-qwen-ko-v3 --embed-model runs/models/e5 --output runs/rag-parties.json
& $ContractPython -m tests.clause_model_rehearsal --model runs/models/qwen --adapter evaluation/adapter-qwen-ko-v3 --embed-model runs/models/e5 --device cuda --output runs/clause-review.json
& $ContractPython -m tests.clause_model_rehearsal --suite independent --model runs/models/qwen --adapter evaluation/adapter-qwen-ko-v3 --embed-model runs/models/e5 --device cuda --output runs/clause-review-independent.json
```

브라우저 테스트는 임시 DB와 루프백 포트를 사용합니다. 기존 Chrome 실행 파일은 `TEST_BROWSER_PATH`로 지정할 수 있습니다. PostgreSQL 전용 테스트는 격리된 테스트 데이터베이스를 `CONTRACT_TEST_POSTGRES_URL`에 지정합니다. 이 계정에는 테스트용 임시 스키마 생성·삭제 권한이 필요합니다. OCR 통합 검사에는 `OCR_TEST_REAL=1`, `OCR_TEST_FONT`의 한국어 글꼴 경로와 위 OCR 설정을 사용합니다.

PostgreSQL 실행 파일을 설치했다면 `python -m tests.postgres_rehearsal --bin-dir 'C:\Program Files\PostgreSQL\17\bin'`으로 새 임시 클러스터를 만들어 전체 검사를 재현할 수 있습니다. 임의 비밀번호의 SCRAM 인증과 루프백 포트를 사용하고, 검사 후 서버와 임시 데이터를 정리합니다. Windows 서비스로 등록하지 않습니다. 진단 로그는 기본 `runs/postgres-check`에 남습니다. OCR 환경 변수를 설정하면 같은 실행에 실제 OCR 검사도 포함됩니다.

`python -m tests.model_smoke --model runs/models/qwen --adapter evaluation/adapter-qwen-ko-v3 --embed-model runs/models/e5 --output runs/model-api.json`은 실제 분석·검색·승인 종료를 확인합니다. 결과에는 실제 적용된 추출 모드와 `passed`를 기록하고, 확인 항목이 실패하면 명령도 실패 상태로 종료합니다.

Chrome OCR 검사용 합성 PDF는 `python -m tests.browser_ocr_fixture --font 'C:\Windows\Fonts\malgun.ttf'`로 만듭니다. `TEST_OCR_PDF`에 생성된 `runs/browser-ocr.pdf`의 전체 경로를 지정하고 OCR 환경 변수를 설정한 뒤 브라우저 검사를 실행합니다. 실제 모델까지 함께 검사하려면 로컬 모델 환경 변수와 `TEST_REAL_ANALYSIS=1`을 지정합니다. OCR 인식이 한 줄을 여러 조각으로 나누어도 날짜가 있는 본문 문단을 선택해 보정 이력·질의 출처를 확인합니다.

셸에 `AI_LOCAL_MODEL`, `AI_LOCAL_EMBED_MODEL`, `AI_LOCAL_ADAPTER`를 설정한 뒤 `python -m tests.restore_rehearsal --real-model`을 실행하면, 가상 계약의 백업 복원과 분석 재개를 로컬 모델로 시험할 수 있습니다.

이 실제 모델 복원 검사는 `AI_EXTRACTION_MODE`가 없으면 `spans`를 사용하며 CPU 추론 스레드는 기본 4개입니다. `--threads 1`부터 `--threads 32`까지 지정할 수 있습니다. 앱을 별도로 실행할 때는 위 로컬 모델 연결 절의 환경 변수를 적용하세요. 분석 실패 시에는 HTTP 응답과 분석 상태의 오류 유형을 출력합니다.

`python -m tests.runtime_soak --model runs/models/qwen --adapter evaluation/adapter-qwen-ko-v3 --embed-model runs/models/e5 --cycles 100 --max-seconds 3600 --output runs/runtime-soak.json`은 실제 로컬 모델로 합성 계약의 분석·OCR 보정 이력·승인·검색 인덱스 갱신·증빙·삭제를 반복합니다. 별도 임시 DB와 인덱스만 사용하며, 주기별 메모리와 핸들 수 및 실행 코드 정보를 기록합니다. OCR 상태는 합성 메타데이터이고 Tesseract 인식이나 기업 계약 정확도를 평가하지 않습니다. 제한 시간은 새 주기를 시작하기 전에 확인하므로 진행 중인 한 주기는 끝까지 실행합니다.

`python -m tests.crash_recovery_rehearsal --model runs/models/qwen --adapter evaluation/adapter-qwen-ko-v3 --embed-model runs/models/e5 --browser 'C:\Program Files\Google\Chrome\Application\chrome.exe'`은 새 임시 저장소에서 실제 분석을 시작하고 도구가 직접 띄운 서버 프로세스 트리만 강제 종료합니다. 재시작한 화면의 `분석 이어서 실행`부터 승인·질의까지 Chrome으로 확인합니다. 기본 중단 지점은 검색 인덱스 준비 후이며 `--checkpoint-stage early`로 더 이른 체크포인트를 검사할 수 있습니다. 로그는 `runs/crash-recovery`, 요약은 `runs/crash-recovery.json`에 남습니다. 검증 메타데이터에는 소스 파일 해시를 남기고, Git 메타데이터가 없는 ZIP에서는 커밋 번호를 비워 둡니다.

학습·검증 개발 자료는 `python ml.py export-development --dataset ko-2026-11-v3 --output runs/development.json`으로 내보낼 수 있습니다. [가상 데이터 스키마](examples/corpus.schema.json)

아래 수치는 이전 GPU 합성 학습·시험 기록입니다. 현재 CPU 앱의 회귀와 구분합니다. Qwen 0.5B v3의 별도 시험 20건에서 의무 추출 F1은 **0.00 → 0.47**, 원문 근거 F1은 **0.13 → 0.83**, 기한 표현 F1은 **0.07 → 0.47**이었습니다. 조건 추출 F1은 0.00으로, 조건부 의무의 원문 대조가 필요합니다. 별도의 RAG 시험 20건에서는 인용·보류를 19건 맞혔습니다. [측정 방법과 실행 기록](evaluation/VERIFICATION.md)

조건과 기한 표현을 추가한 v4 학습도 별도로 실행했습니다. 같은 개발 검증 60건에서 v3의 사전 정의 가중 점수가 높아 기본 어댑터로 유지했습니다. 선택된 v3를 새 최종 시험 20건에 적용했을 때 의무 F1은 0.40, 원문 근거 F1은 1.00, 기한 표현 F1은 0.69, 조건 F1은 0.10이었습니다. v4 체크포인트와 학습 기록은 평가 폴더에 있습니다. [모델 비교](evaluation/qwen-v4-model-selection.json) · [새 최종 시험](evaluation/qwen-v4-heldout.json)

```powershell
& $ContractPython ml.py train --dataset ko-2026-11-v4 --device cuda --steps 480 --model runs/models/qwen --adapter runs/retrained-qwen-v4 --output runs/v4-training.json
& $ContractPython ml.py evaluate --dataset ko-2026-11-v4 --split validation --device cuda --skip-rag --model runs/models/qwen --adapter runs/retrained-qwen-v4 --output runs/v4-development.json
```

반복 안정성 검사에 `--retain-contracts 20`을 더하면 처리한 합성 계약을 20건씩 유지하며 오래된 계약을 차례로 삭제합니다. 계약 ID를 새로 발급하면서 여러 검색 컬렉션을 함께 열고 닫는 경우를 확인합니다. `--replace-previous`를 더하면 OCR 보정 확인 뒤 이전 버전 대체, 확인 이력 유지, 같은 승인 재전송도 각 주기에 확인합니다. 끝에는 남은 계약·컬렉션·분석 체크포인트 0건과 완료 회수만큼의 삭제를 검사합니다. 완료한 주기가 없으면 성공으로 기록하지 않습니다.

`python -m tests.ocr_capacity_rehearsal --font 'C:\Windows\Fonts\malgun.ttf'`는 직접 만든 합성 스캔 3개와 실제 Tesseract로 중복·초과·용량 해제 후 재시도를 확인합니다. 실제 인식 전 잠시 대기시키는 검사이며 처리량·인식 정확도 평가와 구분합니다. `python -m tests.ocr_http_rehearsal --font 'C:\Windows\Fonts\malgun.ttf' --browser 'C:\Program Files\Google\Chrome\Application\chrome.exe'`는 별도 루프백 서버·Chrome에서 초과 안내와 재시도를 확인합니다. 직접 띄운 프로세스와 임시 데이터만 정리합니다.

ML 가상환경의 `python -m tests.queue_model_rehearsal --model runs/models/qwen --adapter evaluation/adapter-qwen-ko-v3 --embed-model runs/models/e5`는 실제 모델을 사용해 활성 분석 8건, 초과 요청 보류, 중복 요청, 용량 해제 후 재접수를 검사합니다. ASGI API 검사이며 네트워크 처리량 시험은 아닙니다. OCR 환경을 설정한 같은 환경에서 `python -m tests.ocr_resource_rehearsal`을 실행하면 최대 100쪽의 흰색 PDF와 페이지 수·크기 거부 경계를 확인하고 메모리 표본을 남깁니다.

실제 계약 평가를 준비할 때는 [기록 절차](evaluation/REAL_CONTRACT_REVIEW.md)와 [합성 양식](examples/review-session.synthetic.json)을 사용합니다. 최초 모델 결과와 사람이 수정한 승인 결과를 분리하고 미실행·미확정 사례를 통과로 세지 않습니다. 양식은 평가를 실행하거나 실계약 성적을 제공하지 않습니다.

## 설치 사전 진단

앱을 정상 종료하고 현재 앱의 `DATABASE_URL`과 로컬 모델·OCR 환경 변수를 지정한 뒤 실행합니다. 데모 DB를 검사할 때는 `$env:DATABASE_URL = 'sqlite:///demo.sqlite'`을 사용합니다.

```powershell
& $ContractPython doctor.py --check-ocr --output runs/installation-check.json
```

Python·코어 잠금 패키지·배포 HTML과 JS/CSS·SQLite 스키마를 확인합니다. 로컬 모델을 설정했다면 ML 패키지와 설정된 모델·어댑터·E5의 설정·토크나이저·가중치 및 분할 파일 존재를 확인합니다. `--check-ocr`은 로컬 Tesseract의 언어팩 목록만 읽습니다. 모델 추론·OCR 인식·외부 API 호출·PostgreSQL 접속은 수행하지 않으며 파일 존재 확인은 모델 가중치의 무결성 검증과 구분합니다.

DB가 없으면 만들지 않고 경고합니다. WAL·저널이 있거나 검사 중 파일이 변경되면 DB 검사를 보류합니다. 보고서는 계약 내용·계정·DB 주소·API 키·도구 오류 원문을 포함하지 않습니다. 오류가 없으면 종료 코드 0, 진단 오류가 있으면 1입니다. 경고와 미실행 항목은 `checks`와 `warnings`에서 확인하며 `passed=true`를 실제 앱·모델 검증 통과로 해석하지 않습니다. 표준 출력과 오류 출력도 UTF-8로 내보냅니다. `--output`은 새 UTF-8 파일만 만들고 기존 보고서를 덮어쓰지 않습니다.

## 운영 계정 및 PostgreSQL

### SQLite 백업과 복원

앱을 중지한 뒤 Windows PowerShell에서 앱에 사용했던 SQLite DB, LangGraph 체크포인트, Qdrant 경로를 설정합니다. 아래 예시는 `start-demo.ps1`의 데모 경로입니다.

```powershell
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$ContractPython = '.\.venv\Scripts\python.exe'
$env:DATABASE_URL = 'sqlite:///demo.sqlite'
$env:AI_CHECKPOINT_PATH = 'runs/demo-analysis.sqlite'
$env:AI_INDEX_PATH = 'runs/demo-qdrant'
& $ContractPython manage.py backup-sqlite '..\demo.contract-backup.zip'
& $ContractPython manage.py restore-sqlite '..\demo.contract-backup.zip' '.\restored-demo'
```

백업은 원본·증빙을 담은 SQLite DB와 존재하는 분석 저장소를 함께 복사합니다. 복원 명령은 ZIP의 파일 경로·크기·체크섬과 SQLite 읽기 상태를 검사하고 새 폴더에 복원합니다. ZIP에는 계약과 계정 데이터가 포함되므로 접근 권한이 있는 저장 위치에서 관리하세요. 다른 컴퓨터에서 복원한 폴더로 앱을 시작하는 명령은 [HANDOFF.md](HANDOFF.md)에 있습니다.

복원은 체크섬 검사를 마친 앱 DB 복사본의 로그인 세션을 비웁니다. 계정과 비밀번호는 유지되며 새로 로그인해야 합니다. 원본 DB·백업 ZIP·분석 체크포인트·검색 인덱스는 이 세션 정리로 바뀌지 않습니다. 체크섬은 백업 안의 파일을 검증한 값이므로, 세션을 비운 복원 앱 DB의 전체 파일 해시는 백업 값과 다를 수 있습니다.

### 운영 DB

제품 DB에서 `ENABLE_DEMO=0`을 사용하고 초기 관리자 계정은 `python manage.py create-user <name> admin`으로 만듭니다. 앱의 **설정**에서 역할이 지정된 계정과 계약별 접근을 관리합니다. PostgreSQL을 사용할 때는 `python -m pip install -r requirements-postgres.txt`를 실행하고 `DATABASE_URL`에 PostgreSQL 연결을 설정한 뒤 `python manage.py upgrade`를 실행합니다.

기존 로컬 데이터를 이전하려면 앱의 쓰기를 중지하고 빈 PostgreSQL 앱 스키마를 대상으로 실행합니다.

```powershell
& $ContractPython manage.py upgrade
& $ContractPython manage.py migrate-sqlite 'C:\백업\contracts.sqlite'
```

이전 명령은 SQLite 파일을 읽기 전용으로 열고 사용자, 계약, 파일, 증빙, 분석 및 승인 이력과 달력 버전을 복사합니다. 사용자는 이전 후 다시 로그인해야 합니다. 동일한 분석 체크포인트와 검색 인덱스를 계속 사용할 경우 별도로 백업하고 해당 경로를 새 DB와 함께 연결하세요.

- 데모 DB만 재설정하려면 서버를 중지하고 `ENABLE_DEMO=1` 상태에서 `python manage.py reset-demo --yes`를 실행합니다.
- 계약 삭제는 서버를 중지하고 원래 DB·인덱스·체크포인트 값으로 `python manage.py purge-contract 123`을 먼저 실행해 범위를 확인합니다. 실제 삭제 명령은 `python manage.py purge-contract 123 --confirm 123`입니다. 파일, 증빙, 일정, 인덱스와 분석 기록을 한 계약 단위로 처리합니다.
- 현재 검증한 배포 형태는 단일 Uvicorn 프로세스입니다. 사내 인증·프록시, 백업·암호화 및 공개 네트워크에서의 운영 검증 상태는 [HANDOFF.md](HANDOFF.md)에 있습니다.

## 코드 구성

FastAPI·Pydantic·SQLAlchemy·Alembic 백엔드와 React·TypeScript·Vite 화면을 사용합니다. `api.py`와 `store.py`에서 권한과 업무 상태를 보관하고, `documents.py`·`ocr.py`에서 문서 근거를 검증합니다. `deadlines.py`는 기한 계산을, `ai_routes.py`는 LangGraph 실행과 Qdrant 검색을, `ml.py`·`rag_evaluate.py`는 합성 자료 학습·평가를 담당합니다.

