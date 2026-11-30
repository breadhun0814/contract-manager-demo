import os
from functools import lru_cache
from pathlib import Path

MODEL_ID = "HuggingFaceTB/SmolLM2-135M-Instruct"

@lru_cache(maxsize=3)
def load_model(model_path, adapter=None, device="cpu"):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(model_path, local_files_only=True)
    dtype = torch.bfloat16 if device == "cuda" and torch.cuda.is_bf16_supported() else (
        torch.float16 if device == "cuda" else torch.float32)
    model = AutoModelForCausalLM.from_pretrained(model_path, local_files_only=True, dtype=dtype)
    if adapter:
        from peft import PeftModel
        model = PeftModel.from_pretrained(model, adapter, local_files_only=True)
    return tokenizer, model.to(device).eval()


@lru_cache(maxsize=2)
def load_embedding_model(path):
    from transformers import AutoModel, AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(path, local_files_only=True)
    return tokenizer, AutoModel.from_pretrained(path, local_files_only=True).eval()


class E5Embedder:
    """E5 asymmetric query/passage embeddings on local model files."""
    def __init__(self, path):
        self.path = str(Path(path).resolve())
        root = Path(self.path)
        artifacts = sorted((file.name, file.stat().st_size, file.stat().st_mtime_ns)
                           for file in root.iterdir() if file.is_file()
                           and file.suffix in (".json", ".safetensors", ".model", ".bin"))
        self.embedding_key = f"e5:{self.path}:{artifacts}"

    def vectorize(self, texts, prefix):
        import torch
        from torch.nn.functional import normalize
        tokenizer, model = load_embedding_model(self.path)
        vectors = []
        with torch.inference_mode():
            for offset in range(0, len(texts), 16):
                inputs = tokenizer([prefix + text for text in texts[offset:offset + 16]],
                                   padding=True, truncation=True, max_length=512, return_tensors="pt")
                hidden = model(**inputs).last_hidden_state
                mask = inputs.attention_mask.unsqueeze(-1)
                pooled = (hidden * mask).sum(dim=1) / mask.sum(dim=1).clamp_min(1)
                vectors.extend(normalize(pooled, dim=-1).tolist())
        return vectors

    def embed(self, texts):
        return self.vectorize(texts, "passage: ")

    def embed_query(self, text):
        return self.vectorize([text], "query: ")[0]

def dialogue(tokenizer, prompt):
    return tokenizer.apply_chat_template([{"role": "user", "content": prompt}],
                                         tokenize=False, add_generation_prompt=True)

class LocalModel:
    def __init__(self, path, adapter=None, *, device="cpu", embedding_path=None, max_new_tokens=192):
        self.path = path
        self.adapter = adapter
        self.name = os.path.basename(os.path.normpath(path))
        self.device = device
        self.max_new_tokens = max_new_tokens
        self.embedder = E5Embedder(embedding_path) if embedding_path else None
        self.embedding_key = self.embedder.embedding_key if self.embedder else f"hidden:{Path(path).resolve()}"

    def generate(self, prompt):
        import torch
        tokenizer, model = load_model(self.path, self.adapter, self.device)
        inputs = tokenizer(dialogue(tokenizer, prompt), return_tensors="pt", add_special_tokens=False).to(self.device)
        if inputs.input_ids.shape[1] > 7000:
            raise ValueError("모델 입력 길이 제한을 넘었습니다.")
        with torch.inference_mode():
            output = model.generate(**inputs, max_new_tokens=self.max_new_tokens, do_sample=False,
                                    pad_token_id=tokenizer.eos_token_id)
        return tokenizer.decode(output[0, inputs.input_ids.shape[1]:], skip_special_tokens=True)

    def choose(self, prompt, labels):
        import torch
        tokenizer, model = load_model(self.path, self.adapter, self.device)
        tokens = tokenizer(dialogue(tokenizer, prompt), return_tensors="pt", add_special_tokens=False).to(self.device)
        if tokens.input_ids.shape[1] > 7000:
            raise ValueError("선택 답변의 모델 입력 길이 제한을 넘었습니다.")
        options = []
        for label in labels:
            indices = {sequence[0] for variant in (label, " " + label)
                       if len(sequence := tokenizer.encode(variant, add_special_tokens=False)) == 1}
            if not indices:
                raise ValueError("선택 토큰을 확인할 수 없습니다.")
            options.append(sorted(indices))
        with torch.inference_mode():
            logits = model(**tokens, use_cache=False, logits_to_keep=1).logits[0, -1].float()
            scores = torch.stack([torch.logsumexp(logits[ids], dim=0) for ids in options])
        return labels[scores.argmax().item()]

    def embed(self, texts):
        if self.embedder:
            return self.embedder.embed(texts)
        import torch
        import torch.nn.functional as functional
        tokenizer, model = load_model(self.path)
        base = model.base_model
        vectors = []
        with torch.inference_mode():
            for text in texts:
                inputs = tokenizer(text, return_tensors="pt", max_length=384, truncation=True)
                hidden = base(**inputs).last_hidden_state.mean(dim=1)
                vectors.append(functional.normalize(hidden, dim=-1)[0].tolist())
        return vectors

    def embed_query(self, text):
        return self.embedder.embed_query(text) if self.embedder else self.embed([text])[0]

