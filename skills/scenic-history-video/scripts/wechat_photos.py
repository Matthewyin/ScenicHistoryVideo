#!/usr/bin/env python3
"""按成片全局帧整理真老照，更新发布稿，可选写入公众号贴图草稿。"""

import argparse
import fcntl
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import secrets
import sys
import tempfile
from urllib.parse import urlencode

BEGIN = "<!-- scenic-history-video:wechat:start -->"
END = "<!-- scenic-history-video:wechat:end -->"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write(data)
    Path(temp.name).replace(path)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2).encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def line(value, field):
    check(isinstance(value, str) and value.strip() and len(value.splitlines()) == 1
          and "<" not in value and ">" not in value, f"请核实单行字段 {field}")
    return value.strip()


def collect(project, manifest):
    spec = manifest["old_photos"]
    total = manifest["total_frames"]
    check(type(total) is int and total > 0, "请先冻结总帧数")
    events = spec["appearances"]
    check(isinstance(events, list), "缺少成片老照片出场表")
    extra = spec.get("supplements", [])
    check(isinstance(extra, list) and all(isinstance(p, str) for p in extra), "补充图应为路径列表")
    if not events and not extra:
        return []
    assets = read(project / "assets/manifest.json")["assets"]
    index = {a["path"]: a for a in assets}
    check(len(index) == len(assets), "素材路径重复")
    for event in events:
        check(type(event["frame"]) is int and 0 <= event["frame"] < total, "出场帧越界")
    seen, hashes, photos = set(), {}, []
    ordered = sorted(events, key=lambda e: e["frame"])
    ordered.extend({"path": path, "frame": None} for path in extra)
    for event in ordered:
        path = event["path"]
        a = index[path]
        check(a["category"] == "historical_photo", f"{path} 不是历史照片")
        check(not Path(path).is_absolute() and ".." not in Path(path).parts, "请用项目内相对路径")
        source = (project / path).resolve()
        check(source.is_relative_to(project / "assets") and source.is_file(),
              "照片必须是项目 assets 内的文件")
        check(source.stat().st_size < 10 * 1024 * 1024, f"{path} 需先制作小于 10 MB 的副本")
        data = source.read_bytes()
        sha = digest(data)
        check(sha == a["sha256"], f"{path} 与过审素材不符")
        pid = line(a["photo_id"], "photo_id")
        check(hashes.setdefault(sha, pid) == pid, "同一照片存在不同编号，请统一 photo_id")
        if pid in seen:
            continue
        seen.add(pid)
        ext = "jpg" if data.startswith(b"\xff\xd8\xff") else "png"
        check(ext == "jpg" or data.startswith(b"\x89PNG\r\n\x1a\n"), f"{path} 需为 JPEG 或 PNG")
        credit = a["credit"]
        check(credit.get("redistribution_ok") is True, f"{path} 未核准单图转载与署名")
        name, origin, taken, _ = (line(credit.get(k), f"{path} {k}")
                                      for k in ("name", "source", "time", "author"))
        check(origin not in ("不详", "未知", "待核", "来源不详"), f"{path} 缺少可追溯来源")
        n = len(photos) + 1
        caption = f"{n:02d}｜{name}｜{taken}"
        photos.append({"file": f"{n:02d}.{ext}", "path": path, "frame": event["frame"],
                       "sha256": sha, "caption": caption})
    return photos


def batches(title, photos):
    result = []
    count = (len(photos) + 19) // 20
    for i in range(count):
        group = photos[20*i:20*i+20]
        heading = title if count == 1 else f"{title}（{i+1}/{count}）"
        body = "\n".join(p["caption"] for p in group)
        check(len(heading) <= 32 and len(body) < 20000, "请精简贴图标题或文案，禁止截断署名")
        result.append((heading, body, group))
    return result


def update_copy(project, groups):
    path = project / "发布稿.md"
    check(not path.is_symlink(), "请使用项目内的发布稿.md 普通文件")
    old = path.read_bytes().decode() if path.exists() else ""
    check(old.count(BEGIN) == old.count(END) <= 1 and old.find(BEGIN) <= old.find(END),
          "发布稿中的贴图区块标记异常，请核对")
    block = [BEGIN, "## 微信公众号贴图"]
    for title, body, _ in groups:
        block.extend([f"### 贴图标题\n\n{title}", f"### 贴图文案\n\n```text\n{body}\n```"])
    if not groups:
        block.append("本版成片没有老照片，未创建贴图。")
    block.append(END)
    text = "\n\n".join(block)
    if BEGIN in old:
        text = old.partition(BEGIN)[0] + text + old.partition(END)[2]
    else:
        text = old + ("" if not old or old.endswith("\n\n") else "\n" if old.endswith("\n") else "\n\n") + text + "\n"
    if text != old:
        write(path, text.encode())


def credentials(env_path, keys=("WECHAT_APP_ID", "WECHAT_APP_SECRET")):
    check(isinstance(keys, (tuple, list)) and len(keys) == 2 and keys[0] != keys[1]
          and all(re.fullmatch(r"[A-Z][A-Z0-9_]+", key) for key in keys), "请核对公众号变量名")
    values = [os.getenv(k, "").strip() for k in keys]
    if not any(values) and env_path.is_file():
        env = {}
        for row in env_path.read_text(encoding="utf-8-sig").splitlines():
            match = re.fullmatch(r"\s*(?:export\s+)?([A-Z][A-Z0-9_]+)\s*=\s*(.*?)\s*", row)
            if match and match.group(1) in keys:
                key, value = match.groups()
                env[key] = re.split(r"\s+#", value, 1)[0].strip().strip("'\"")
        values = [env.get(k) for k in keys]
    check(all(values), "请在同一环境中配置 WECHAT_APP_ID 与 WECHAT_APP_SECRET")
    return values


class Rejected(Exception):
    pass


def post(endpoint, payload, token=None, filename=None):
    query = {"access_token": token} if token else {}
    if filename:
        query["type"] = "image"
        boundary = secrets.token_hex(16)
        mime = "image/jpeg" if filename.endswith(".jpg") else "image/png"
        header = (f'--{boundary}\r\nContent-Disposition: form-data; name="media"; '
                  f'filename="{filename}"\r\nContent-Type: {mime}\r\n\r\n')
        data = header.encode() + payload + f"\r\n--{boundary}--\r\n".encode()
        kind = f"multipart/form-data; boundary={boundary}"
    else:
        data, kind = encode(payload), "application/json; charset=utf-8"
    conn = http.client.HTTPSConnection("api.weixin.qq.com", timeout=60)
    try:
        url = "/cgi-bin/" + endpoint + ("?" + urlencode(query) if query else "")
        conn.request("POST", url, data, {"Content-Type": kind})
        response = conn.getresponse()
        check(response.status == 200, "HTTP 请求失败")
        result = json.loads(response.read())
        check(isinstance(result, dict), "响应格式异常")
    except (OSError, http.client.HTTPException, ValueError):
        raise ValueError(f"{endpoint} 请求结果不明，请先核查微信后台与本地回执") from None
    finally:
        conn.close()
    code = result.get("errcode", 0)
    if type(code) is int and code != 0:
        raise Rejected(f"{endpoint} 微信错误码 {code}")
    return result


def save_drafts(project, folder, groups):
    settings = project / "scenic.json"
    cfg = read(settings) if settings.exists() else {}
    check(not cfg.get("fixture"), "隔离测试片禁止上传")
    names = cfg.get("brand", {}).get("wechat_env", ["WECHAT_APP_ID", "WECHAT_APP_SECRET"])
    appid, secret = credentials(project.parent.parent / ".env", names)
    receipt = folder.parent / "微信回执.json"
    state = read(receipt) if receipt.exists() else {
        "account": digest(appid.encode()), "images": {}, "drafts": {}}
    check(state["account"] == digest(appid.encode()), "公众号已变化，请核对原账号")
    check("pending" not in state, "有上次写入结果待核对，请先查微信后台，禁止重复提交")
    token = post("stable_token", {"grant_type": "client_credential", "appid": appid,
                                  "secret": secret}).get("access_token")
    check(token, "未获得公众号调用凭证")

    def once(bucket, key, endpoint, payload, filename=None):
        if key not in state[bucket]:
            state["pending"] = {"bucket": bucket, "key": key, "file": filename, "folder": folder.name}
            write(receipt, encode(state))
            try:
                mid = post(endpoint, payload, token, filename).get("media_id")
                check(mid, f"{endpoint} 未返回 media_id，请先核查微信后台")
                state[bucket][key] = mid
            except Rejected:
                del state["pending"]
                write(receipt, encode(state))
                raise
            del state["pending"]
            write(receipt, encode(state))
        return state[bucket][key]

    for title, body, group in groups:
        images = []
        for photo in group:
            data = (folder / photo["file"]).read_bytes()
            check(digest(data) == photo["sha256"], "贴图文件已变化")
            mid = once("images", photo["sha256"], "material/add_material", data, photo["file"])
            images.append({"image_media_id": mid})
        article = {"article_type": "newspic", "title": title, "content": body,
                   "image_info": {"image_list": images}}
        key = digest(encode(article))
        draft = once("drafts", key, "draft/add", {"articles": [article]})
        items = post("draft/get", {"media_id": draft}, token).get("news_item", [])
        check(len(items) == 1 and items[0].get("article_type") == "newspic"
              and items[0].get("title") == title and items[0].get("content", "").replace("\r\n", "\n") == body
              and [p.get("image_media_id") for p in items[0].get("image_info", {}).get("image_list", [])]
              == [p["image_media_id"] for p in images], "草稿回读不一致，请核对后台，不重复创建")
        print(f"[已核验] {title}，{len(group)} 张")


def run(project, submit):
    project = project.resolve()
    manifest = read(project / "render-manifest.json")
    version = manifest["version"]
    check(re.fullmatch(r"v[1-9]\d*", version), "成片版本号无效")
    photos = collect(project, manifest)
    if not photos:
        update_copy(project, [])
        print("成片未使用老照片，已跳过贴图")
        return
    spec = manifest["old_photos"]
    title = line(spec["title"], "贴图标题")
    groups = batches(title, photos)
    index = encode({"title": title, "photos": photos})
    folder = project / "公众号贴图" / f"{version}-{digest(index)[:12]}"
    check(not folder.parent.is_symlink() and not folder.is_symlink(), "请使用项目内的真实贴图目录")
    folder.mkdir(parents=True, exist_ok=True)
    for photo in photos:
        data = (project / photo["path"]).read_bytes()
        check(digest(data) == photo["sha256"], "素材已更改")
        write(folder / photo["file"], data)
    write(folder / "清单.json", index)
    update_copy(project, groups)
    print(f"[本地] {len(photos)} 张，{len(groups)} 组，{folder}，已更新发布稿.md")
    if submit:
        credits = {a["path"]: a["credit"] for a in read(project / "assets/manifest.json")["assets"]
                   if "credit" in a}
        for photo in photos:
            credit = credits[photo["path"]]
            check(not credit.get("attribution") or credit.get("attribution_on_image") is True,
                  photo["path"] + " 需要公开署名，请先核验图内署名或更换照片")
        master = (project / spec["master"]).resolve()
        check(master.is_relative_to(project) and master.name.endswith(f"-成片-{version}.mp4")
              and master.is_file() and master.stat().st_size > 0, "请核对本版母版")
        with master.open("rb") as stream:
            checksum = hashlib.sha256()
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                checksum.update(chunk)
            sha = checksum.hexdigest()
        check(any(d.get("path") == spec["master"] and d.get("sha256") == sha
                  and d.get("state") == "PASS" for d in manifest["deliverables"]),
              "母版未通过终审或摘要不一致，不上传")
        save_drafts(project, folder, groups)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--draft", action="store_true", help="将已终审的照片存入公众号贴图草稿箱")
    args = parser.parse_args()
    project = args.project
    try:
        with (project / "render-manifest.json").open("rb") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            run(project, args.draft)
    except BlockingIOError:
        sys.exit("[未完成] 本项目已有贴图任务运行中")
    except (OSError, ValueError, Rejected, KeyError, TypeError, AttributeError) as exc:
        sys.exit(f"[未完成] {exc}")


if __name__ == "__main__":
    main()
