"""Standalone Kaggle/Colab GPU worker for offline historical media extraction.

Reads media_manifest.jsonl (exported by scripts/media_cache_io.py --export-pending)
and writes media_cache.jsonl using faster-whisper (large-v3-turbo) for audio/video
soundtracks and Qwen2.5-VL-7B-Instruct (4-bit) for images & sampled video keyframes.
"""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

import httpx


def _load_completed_hashes(output_path: Path) -> set[str]:
    if not output_path.exists():
        return set()
    done: set[str] = set()
    for line in output_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            done.add(json.loads(line)["content_hash"])
        except Exception:  # noqa: BLE001
            continue
    return done


def run_worker(input_path: Path, output_path: Path, limit: int | None = None) -> None:
    # Lazy imports so local non-GPU environments don't fail when inspecting this module
    import torch
    from faster_whisper import WhisperModel
    from PIL import Image
    from transformers import AutoProcessor, BitsAndBytesConfig, Qwen2_5_VLForConditionalGeneration

    device = "cuda" if torch.cuda.is_available() else "cpu"
    whisper = WhisperModel("large-v3-turbo", device=device, compute_type="float16" if device == "cuda" else "int8")

    bnb_config = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_compute_dtype=torch.float16)
    vlm_id = "Qwen/Qwen2.5-VL-7B-Instruct"
    processor = AutoProcessor.from_pretrained(vlm_id)
    vlm = Qwen2_5_VLForConditionalGeneration.from_pretrained(
        vlm_id,
        quantization_config=bnb_config if device == "cuda" else None,
        device_map="auto",
    )

    done_hashes = _load_completed_hashes(output_path)
    lines = [ln.strip() for ln in input_path.read_text(encoding="utf-8").splitlines() if ln.strip()]

    processed = 0
    with httpx.Client(timeout=60.0) as client, output_path.open("a", encoding="utf-8") as out_fh:
        for line in lines:
            if limit and processed >= limit:
                break
            item: dict[str, Any] = json.loads(line)
            chash = item["content_hash"]
            if chash in done_hashes:
                continue

            mtype = item["media_type"]
            url = item["media_url"]
            ocr_or_transcript = ""
            status = "ok"
            error_reason = None

            try:
                resp = client.get(url)
                resp.raise_for_status()
                with tempfile.TemporaryDirectory() as tmpdir:
                    tmp = Path(tmpdir)
                    if mtype in {"photo", "image"}:
                        img_path = tmp / "img.jpg"
                        img_path.write_bytes(resp.content)
                        image = Image.open(img_path).convert("RGB")
                        messages = [
                            {
                                "role": "user",
                                "content": [
                                    {"type": "image", "image": image},
                                    {
                                        "type": "text",
                                        "text": (
                                            "Extract all exact OCR text, code, commands, or errors verbatim, "
                                            "and write a concise technical summary in Persian."
                                        ),
                                    },
                                ],
                            }
                        ]
                        text_prompt = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
                        inputs = processor(text=[text_prompt], images=[image], return_tensors="pt").to(vlm.device)
                        out_ids = vlm.generate(**inputs, max_new_tokens=512)
                        ocr_or_transcript = processor.batch_decode(out_ids, skip_special_tokens=True)[0]
                    elif mtype == "audio":
                        aud_path = tmp / "audio.ogg"
                        aud_path.write_bytes(resp.content)
                        segments, _ = whisper.transcribe(str(aud_path), beam_size=5)
                        ocr_or_transcript = " ".join(seg.text.strip() for seg in segments)
                    elif mtype == "video":
                        vid_path = tmp / "video.mp4"
                        aud_path = tmp / "audio.mp3"
                        vid_path.write_bytes(resp.content)
                        subprocess.run(
                            ["ffmpeg", "-y", "-i", str(vid_path), "-vn", "-acodec", "libmp3lame", str(aud_path)],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            check=False,
                        )
                        if aud_path.exists():
                            segments, _ = whisper.transcribe(str(aud_path), beam_size=5)
                            ocr_or_transcript = " ".join(seg.text.strip() for seg in segments)
            except Exception as exc:  # noqa: BLE001
                status = "failed"
                error_reason = str(exc)[:240]

            out_record = {
                "message_id": item["message_id"],
                "content_hash": chash,
                "media_path": item.get("media_path", ""),
                "media_type": mtype,
                "ocr_or_transcript": ocr_or_transcript,
                "summary": "",
                "status": status,
                "error_reason": error_reason,
            }
            out_fh.write(json.dumps(out_record, ensure_ascii=False) + "\n")
            out_fh.flush()
            done_hashes.add(chash)
            processed += 1


def main() -> None:
    parser = argparse.ArgumentParser(description="Offline GPU Media Worker (Kaggle/Colab)")
    parser.add_argument("--input", required=True, help="Input media_manifest.jsonl")
    parser.add_argument("--output", required=True, help="Output media_cache.jsonl")
    parser.add_argument("--limit", type=int, default=None, help="Optional max items to process")
    args = parser.parse_args()
    run_worker(Path(args.input), Path(args.output), args.limit)


if __name__ == "__main__":
    main()
