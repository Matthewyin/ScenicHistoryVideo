#!/usr/bin/env python3
"""从用户确认的音色类别中随机选取一份可用于克隆的参考音频。"""

import argparse
import secrets
import wave
from pathlib import Path


def usable_reference(path: Path) -> bool:
    try:
        if not path.with_suffix(".txt").read_text(encoding="utf-8-sig").strip():
            return False
        with wave.open(str(path), "rb") as audio:
            return (
                audio.getnchannels() == 1
                and audio.getframerate() == 24000
                and audio.getsampwidth() == 2
                and audio.getcomptype() == "NONE"
                and audio.getnframes() > 0
                and len(audio.readframes(audio.getnframes())) == 2 * audio.getnframes()
            )
    except (OSError, UnicodeError, EOFError, wave.Error):
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("category", choices=("人声", "AI声"), help="用户已确认的音色类别")
    parser.add_argument("--library", type=Path, default=Path("tts-voice-library"), help="音色库根目录")
    args = parser.parse_args()
    folder = args.library / args.category
    if not folder.is_dir():
        parser.error(f"音色目录不存在：{folder}")
    candidates = [
        path for path in folder.iterdir()
        if path.suffix.lower() == ".wav" and path.is_file() and usable_reference(path)
    ]
    if not candidates:
        parser.error(f"{folder} 没有可用的单声道 24 kHz、16 位 PCM WAV 和同名逐字稿")
    print(secrets.choice(candidates).relative_to(args.library))


if __name__ == "__main__":
    main()
