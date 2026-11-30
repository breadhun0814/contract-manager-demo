# 15시40분 실험 작업 이어받기

실험 브랜치는 `codex/question-exception-1540-20261126`, 보류 표시 커밋은 `6aa1c0faf8fae7ac3124624f7aefdb345c0b87bf`, 실험 앱은 `0eb190b1077dcae0b8e3efa8f83a2c4fad48574c`입니다. 일반 실행은main 검증본으로 시작합니다. 실험 코드를main에 병합하거나 검증 완료 기능으로 사용하지 않습니다.

정중한 시간 요청·띄어진 시간 질문·날짜가 포함된 다른 업무의 조건 분리에서 새 개발/확인이 각각48/48·16/16,568건 회귀도 통과했습니다. 그러나 추가 개발 반례에서 다음 오인용이 실제 Qwen/E5 API로 재현됐습니다.

- 원문: 구매자는2355-02-19까지 보고서를 제출한다.
- 질문: 구매자의 보고서 확인 기한을 알려주시겠어요?
- 기대: 확인 기한은 원문에 없으므로 verified_answer=false.
- 실험 결과: verified_answer=true, 제출 기한인2355-02-19까지를 답함.

**568건 통과를 일반적인 정확도 개선으로 해석하지 않습니다.** 기존 고정 실제 API의 보류6건도 줄지 않았고, 요청했던 질문 해석2건·조건/예외2건의 해결을 입증하지 못했습니다. 확인/처리 등 의미 있는 행위를 일반어로 버리는 후보 생성 문제를 새 개발 자료에서 먼저 재현·수정해야 합니다. 모델의 선택에만 맡기거나 검증을 약화하지 않습니다.

## 같은 컴퓨터에서 두 코드를 따로 열기

먼저 main의 설치·모델 설정을 완료합니다. 기존 작업을 보존하고 새 경로를 사용합니다.

```powershell
git fetch origin main codex/question-exception-1540-20261126
git worktree add --detach ..\contract-manager-experimental-1540 origin/codex/question-exception-1540-20261126
```

main의 로컬 모델 환경을 설정한 ML Python으로 다음을 실행합니다. 두 출력 경로는 처음 사용하는 이름이어야 합니다. 두 번째 실행은 현재 실험 코드에서 의도적으로 종료 코드1을 반환하며 실패 JSON을 남깁니다.

```powershell
& $ContractMlPython evaluation/reproduce_other_action_1540.py --output runs/new-pc-stable-other-action.json
& $ContractMlPython evaluation/reproduce_other_action_1540.py --source-root ..\contract-manager-experimental-1540 --output runs/new-pc-experimental-other-action.json
```

이 반례는 새 개발 자료이며 보호된 고정60건이 아닙니다. 실험 브랜치의 evaluation/QUERY_SCOPE_ACCURACY_1540_20261126.md·RELEASE_HOLD_1540_20261126.md·query-scope-1540-20261126/에 단계별 결과·새 확인·실패 기록이 있습니다. 보호된 확인568건과 기존 고정/확인 자료를 후속 규칙 맞춤에 사용하지 않습니다. 새 개발 자료→앱 고정→별도 확인→실제 API·전체 회귀로 진행합니다.

실험 브랜치의 ‘미업로드’ 표현은 당시 관측 기록입니다. 이번 사용자 요청으로 소스·기록을 GitHub에 보존하며 실행 권장으로 바꾸지 않습니다. main에 실험의evidence.py·실험용 단위 검사·실험 확인 행렬을 섞지 않았습니다. 같은 물리 Windows의 검증과 다른 물리 PC·실제 기업 계약·독립 OCR·새 ML 설치는 구분합니다.
