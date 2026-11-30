# Qwen 의무·기한 추출 어댑터 v3

Windows RTX 4060의 BF16 학습에서 가상 조항 300건으로 360스텝을 실행했습니다. 개발 검증은 42건이었고, v2와 v3 비교는 같은 검증 세트에서 수행했습니다. 가중합 기준으로 v3를 별도 시험에 사용했습니다.

기반 모델은 Qwen/Qwen2.5-0.5B-Instruct 커밋 `7ae557604adf67be50417f59c2c2f167def9a775`이며 `AI_EXTRACTION_MODE=spans`를 사용합니다. 기반 모델을 모델 다운로드 명령으로 따로 준비합니다.

20건의 별도 합성 시험에서 의무 추출 F1 0.47, 원문 근거 F1 0.83, 기한 표현 F1 0.47, 조건 F1 0.00을 기록했습니다. 자동 추출 결과는 원문 대조를 거치는 후보입니다. [선택 기록](../qwen-model-selection.json) · [학습 기록](../qwen-v3-training.json) · [최종 시험](../qwen-v3-heldout.json)

