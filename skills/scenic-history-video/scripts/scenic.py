"""在单片目录运行。每次只加载指定阶段。"""
import argparse
import fcntl
import importlib
import sys
from engine.common import local

VERSION = "2.2.1"

sys.dont_write_bytecode = True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    sub = parser.add_subparsers(dest="stage", required=True)
    p = sub.add_parser("voice")
    p.add_argument("--redo", help="重合成一个 seg_XX")
    p = sub.add_parser("assets")
    p.add_argument("action", choices=["search", "prepare", "video"])
    p.add_argument("terms", nargs="*")
    sub.add_parser("maps")
    p = sub.add_parser("archival", help="独立老照片短片")
    p.add_argument("action", choices=["import", "plan", "selection", "run", "batch", "samples", "render", "master", "final", "cover", "publish"])
    p.add_argument("--project-copy", action="store_true", help="将短片区合入同级对应正片发布稿")
    p.add_argument("--legacy", help="片内旧版清单.json")
    p.add_argument("--chunk", type=lambda value: int(value.removeprefix("C")))
    p.add_argument("--domcheck", action="store_true")
    mode=sub.add_parser("plan").add_mutually_exclusive_group()
    mode.add_argument("--revise",action="store_true")
    mode.add_argument("--migrate",action="store_true")
    p = sub.add_parser("sandbox")
    p.add_argument("--mode", choices=["qc", "batch"], default="qc")
    p.add_argument("--shot")
    p.add_argument("--jobs", choices=[1, 2], type=int, default=1)
    p = sub.add_parser("render")
    p.add_argument("--chunk",type=lambda value:int(value.removeprefix("C")))
    p.add_argument("--shots", help="逗号分隔镜号")
    p.add_argument("--domcheck", action="store_true")
    p.add_argument("--samples", action="store_true")
    p = sub.add_parser("master")
    p.add_argument("--no-bgm", action="store_true")
    p = sub.add_parser("cover")
    p.add_argument("styles", nargs="+")
    p = sub.add_parser("remote")
    p.add_argument("action", choices=["preflight", "push", "pull", "status", "log", "run"])
    p.add_argument("items", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    with local("scenic.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        importlib.import_module("engine." + args.stage).main(args)


if __name__ == "__main__":
    main()
