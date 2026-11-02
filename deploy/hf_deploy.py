"""Publish the studio to a Hugging Face Space (runs in GitHub Actions on every push to main).

Needs the GitHub secret HF_TOKEN (a Hugging Face "write" token). Optional secrets, copied to the Space:
STUDIO_PASSWORD, GOOGLE_TTS_API_KEY, FREESOUND_API_KEY. Optional variable HF_SPACE_NAME (default arabic-voice-studio).
Without HF_TOKEN the script explains what is missing and exits successfully, so the workflow never blocks merges.
"""
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPACE_README = """---
title: Arabic Voice Studio
emoji: 🎙️
colorFrom: green
colorTo: yellow
sdk: docker
app_port: 7860
pinned: false
---

استوديو الصوت العربي: تحويل النص العربي إلى صوت مع الموسيقى والمؤثرات.
This Space is published automatically from GitHub; edit the code there, not here.
"""
# What the Space needs to build the Dockerfile; everything else (tests, scripts, caches) stays out.
INCLUDE = ["Dockerfile", "backend/requirements.txt", "backend/app", "backend/assets", "frontend"]
SKIP = {"node_modules", ".next", ".next-public", ".next-export", "out", "__pycache__", "tts_cache", "outputs"}
SECRETS = ["STUDIO_PASSWORD", "GOOGLE_TTS_API_KEY", "FREESOUND_API_KEY"]


def stage(target: Path) -> None:
    for item in INCLUDE:
        src, dst = ROOT / item, target / item
        if src.is_dir():
            shutil.copytree(src, dst, ignore=lambda _d, names: [n for n in names if n in SKIP or n.endswith((".bak", ".tsbuildinfo"))])
        else:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    (target / "README.md").write_text(SPACE_README, encoding="utf-8")


def main() -> int:
    token = os.getenv("HF_TOKEN", "").strip()
    if not token:
        print("::notice::HF_TOKEN is not set, so the online copy was not published. "
              "Add it under GitHub Settings > Secrets and variables > Actions.")
        return 0
    from huggingface_hub import HfApi

    api = HfApi(token=token)
    owner = api.whoami()["name"]
    repo_id = f"{owner}/{os.getenv('HF_SPACE_NAME') or 'arabic-voice-studio'}"
    private = os.getenv("HF_SPACE_PRIVATE", "1") != "0"
    api.create_repo(repo_id, repo_type="space", space_sdk="docker", private=private, exist_ok=True)
    for name in SECRETS:
        value = os.getenv(name, "").strip()
        if value:
            api.add_space_secret(repo_id, name, value)
    with tempfile.TemporaryDirectory() as tmp:
        stage(Path(tmp))
        api.upload_folder(
            folder_path=tmp, repo_id=repo_id, repo_type="space",
            delete_patterns=["*"],  # the Space mirrors GitHub exactly
            commit_message=f"Deploy {os.getenv('GITHUB_SHA', 'local')[:7]} from GitHub",
        )
    print(f"Published: https://huggingface.co/spaces/{repo_id}")
    with open(os.getenv("GITHUB_STEP_SUMMARY", os.devnull), "a", encoding="utf-8") as summary:
        summary.write(f"Studio published: https://huggingface.co/spaces/{repo_id}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
