# CPU LoRA 어댑터

Windows CPU의 합성 자료 8건으로 12스텝 학습한 검증용 PEFT 어댑터입니다. 기반 모델은 HuggingFaceTB/SmolLM2-135M-Instruct의 커밋 `ee72e5415c002e8fc0566a191a07c0b2b708875a`입니다. 이 폴더에는 기반 모델 가중치가 포함되지 않습니다.

프로젝트 폴더에서 기반 모델을 로컬에 받아 `python ml.py infer --model runs/smollm2 --adapter evaluation/adapter --clause '가상의 공급자가 2035-07-21까지 부품을 납품한다.'`로 불러올 수 있습니다. 시험 5건에서 의무 추출 F1은 0.00이었습니다. 기록은 상위 폴더의 [training.json](../training.json)과 [smoke.json](../smoke.json)에 있습니다.

