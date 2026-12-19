"""在同一个目标目录锁内读改写两种发布稿区块。"""
import fcntl
import os
import tempfile
from pathlib import Path


def edit_copy(path, transform):
    # 发布稿会被原子替换，两方必须锁住独立且长期存在的同一个文件。
    fd = os.open(path.parent/".scenic-publish.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "r+b") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError("发布稿正在合并，待另一方完成后重试") from exc
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError("请使用项目内的发布稿.md 普通文件")
        old = path.read_bytes() if path.exists() else None
        source = (old or b"").decode("utf8")
        spans = []
        for kind in ("wechat", "archival"):
            prefix = f"scenic-history-video:{kind}:"
            a,b = [f"<!-- {prefix}{m} -->" for m in ("start", "end")]
            if not (source.count(a) == source.count(b) <= 1 and source.find(a) <= source.find(b)
                    and source.count(prefix) == 2*source.count(a)):
                raise ValueError("发布稿标记损坏")
            if a in source:
                spans.append((source.index(a), source.index(b)+len(b)))
        if len(spans) == 2 and max(x for x,y in spans) < min(y for x,y in spans):
            raise ValueError("不得嵌套发布稿标记")
        text = transform(source)
        if text == source:
            return
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            draft = Path(tmp)/"draft.md"
            draft.write_bytes(text.encode())
            if path.is_symlink() or (path.read_bytes() if path.exists() else None) != old:
                raise ValueError("发布稿并发变化")
            if old is not None:
                draft.chmod(path.stat().st_mode & 0o777)
            os.replace(draft, path)
