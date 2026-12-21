"""在本片目录按全局帧冻结已选动效。"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"references/video-production/scripts"))
from motion_bake import main

if __name__ == "__main__":
    main("scenic")
