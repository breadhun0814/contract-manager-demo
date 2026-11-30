"""Download pinned public model artifacts without sending contracts or executing remote code."""
import argparse
import os
from pathlib import Path

SPECS = {
    "qwen": ("Qwen/Qwen2.5-0.5B-Instruct", "7ae557604adf67be50417f59c2c2f167def9a775"),
    "qwen15": ("Qwen/Qwen2.5-1.5B-Instruct", "989aa7980e4cf806f80c7fef2b1adb7bc71aa306"),
    "e5": ("intfloat/multilingual-e5-small", "614241f622f53c4eeff9890bdc4f31cfecc418b3"),
    "smollm2": ("HuggingFaceTB/SmolLM2-135M-Instruct", "ee72e5415c002e8fc0566a191a07c0b2b708875a"),
}
FILES = (
    "config.json", "generation_config.json", "model.safetensors", "model.safetensors.index.json",
    "model-*.safetensors", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json",
    "merges.txt", "vocab.json", "vocab.txt", "sentencepiece.bpe.model", "chat_template.jinja",
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path("runs/models"))
    parser.add_argument("--model", choices=list(SPECS), action="append")
    options = parser.parse_args()
    os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "90")
    from huggingface_hub import snapshot_download
    for key in dict.fromkeys(options.model or ("qwen", "e5")):
        repository, revision = SPECS[key]
        target = options.root / key
        print(f"{repository} @ {revision} → {target}", flush=True)
        snapshot_download(repository, revision=revision, allow_patterns=FILES, local_dir=target)
        if not ((target / "config.json").is_file()
                and ((target / "model.safetensors").is_file() or (target / "model.safetensors.index.json").is_file())):
            raise RuntimeError(f"모델 파일을 확인하세요: {target}")

if __name__ == "__main__":
    main()

