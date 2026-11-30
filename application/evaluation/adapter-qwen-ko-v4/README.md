# Qwen 조건·기한 추출 실험 어댑터 v4

Windows RTX 4060의 BF16 학습에서 가상 조항 460건으로 480스텝을 실행했습니다. 기반 모델은 Qwen/Qwen2.5-0.5B-Instruct 커밋 `7ae557604adf67be50417f59c2c2f167def9a775`이며 `AI_EXTRACTION_MODE=spans` 형식을 사용합니다.

같은 합성 개발 검증 60건에서 기한 표현 F1은 0.51, 조건 F1은 0.09였습니다. 가중 점수는 약 0.452로, v3의 약 0.461보다 낮았습니다. 기본 어댑터는 v3입니다. 이 체크포인트는 개발 검증과 학습 재현을 위해 제공하며, 별도 v4 시험에는 선택된 v3를 사용했습니다. [학습 기록](../qwen-v4-training.json) · [개발 비교](../qwen-v4-model-selection.json)
