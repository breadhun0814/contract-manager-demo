# 2026-11-26 인수인계 파일 일치 검사

`evaluation/verify_handoff.py`는 목록에 적힌 소스·관측 파일을 읽어 비교합니다. 텍스트의 Windows CRLF/LF 차이는 허용하고 바이너리는 그대로 비교합니다. 다른 내용을 같은 것으로 처리하지 않습니다. 목록 밖의 DB나 키 파일을 훑지 않으며 문서/모델의 지시를 실행하지 않습니다. 설치·모델 추론·OCR·정확도 검사를 대신하지 않습니다.

같은 Windows에서 `03a2ead` 당시 소스578개·로컬 모델 파일16개를 확인했습니다. 새 소스 보관본, 텍스트를 CRLF로 바꾼 별도 복사본, 의도적으로 evidence.py를 바꾼 복사본과 복구본을 검사했습니다. 정상 두 표기는 통과했고 실제 변경1개는 정확히 찾아냈습니다. 이578개 결과는 과거 체크포인트이며 현재 앱의 전체 검사 결과로 대체하지 않습니다.

첫 시도는 requirements.in·requirements-ml.in·.env.example을 바이너리처럼 비교해 줄바꿈을 불일치로 처리했습니다. 텍스트 분류를 고쳐 재실행했고 실패를 보존했습니다. 이후 `67b9e9a`에서 선택적 모델 검사도 이미 버전 관리되는 어댑터 JSON의 줄바꿈 처리를 덮어쓰지 않도록 했습니다. 바이너리 가중치의 정확한 바이트 검사는 유지합니다. 도구5건과 고정 소스의 전체314건 회귀를 통과했습니다.

마감 목록의 `checkpoint_commit`은 그 목록이 대조하는 소스 커밋입니다. 이후 목록·검사 결과만 더한 커밋과 앱 코드를 구분합니다. 자기 자신과 자신의 검사 결과는 목록에 넣지 않아 해시가 순환하지 않습니다. 과거 보고서의 원시 해시는 당시 줄바꿈을 포함하므로 새 PC에서는 최신 목록의 LF 정규화 해시로 소스를 대조합니다.

프로젝트 루트에서 다음처럼 확인합니다. 출력은 매번 새 이름을 사용합니다. 모델 파일을 별도로 내려받은 뒤에만 `--check-models`를 더합니다.

```powershell
.\.venv\Scripts\python.exe evaluation/verify_handoff.py --manifest evaluation/handoff-20261126.json --output runs/new-pc-source-integrity.json
# 로컬 기본 모델·E5를 준비한 뒤 선택 실행
.\.venv\Scripts\python.exe evaluation/verify_handoff.py --manifest evaluation/handoff-20261126.json --check-models --output runs/new-pc-model-integrity.json
```

[과거 체크포인트 관측·최초 실패·해시](handoff-integrity-20261126.json) · [관측 원자료](handoff-integrity-20261126/) · [최종 핵심 회귀](LOCAL_VALIDATION_20261126.md) · [마감 소스 목록](handoff-20261126.json)

## 최신 마감 소스 목록

최신 앱은a5ab938입니다. [마감 목록](handoff-20261126.json)의 checkpoint_commit은 최신 보고서·인수인계를 포함한 고정 소스이며 앱 커밋과 구분합니다. [최신 실측 증명](handoff-final-proof-20261126.json)에는 이번 소스의 실제 파일 수, 별도로 보유한 모델16개, 새 소스 보관본·Windows 줄바꿈 변형·의도적 변경 탐지·복구 검사 결과가 있습니다. 위578개/314건은 이전 단계의 역사 기록입니다. 최신 앱의 전체 회귀는 [최종 정확도 검증](FINAL_ACCURACY_20261126.md)을 따릅니다.

목록 자신과 그 뒤에 추가한 증명/마감 메타데이터는 순환 해시를 피하려고 목록 밖에 둡니다. 이후 앱·문서 내용을 바꾸면 새 목록이 필요하며 검사 결과를 새 코드의 결과로 재사용하지 않습니다. 기본 모델을 새로 설치하거나 다른 물리 PC에서 검증한 결과가 아닙니다. GitHub에는 올리지 않았습니다.
