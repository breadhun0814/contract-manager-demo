# 한국어 의무 추출용 Qwen LoRA 어댑터

가상 학습 조항 120건, 검증 18건을 사용해 Windows RTX 4060에서 BF16으로 240스텝 학습했습니다. 기반 모델은 Qwen/Qwen2.5-0.5B-Instruct 커밋 `7ae557604adf67be50417f59c2c2f167def9a775`입니다. 추출 프롬프트는 `extract-ko-spans-v2`입니다.

기반 모델을 다운로드한 뒤 앱을 실행할 때 `AI_LOCAL_MODEL=runs/models/qwen`, `AI_LOCAL_ADAPTER=evaluation/adapter-qwen-ko`, `AI_EXTRACTION_MODE=spans`를 설정합니다. 기본 선택은 CPU이며 CUDA를 검증한 환경에서는 `AI_LOCAL_DEVICE=cuda`를 사용할 수 있습니다.

15건의 격리된 합성 시험에서 의무 추출 F1은 0.55, 근거 F1은 0.78, 기한 원문 F1은 0.18이었습니다. 자동 추출은 검토 후보로 저장되며 원문 대조와 승인 절차를 거칩니다. [학습 기록](../qwen-gpu-training.json) · [최종 시험](../qwen-heldout.json)

