# Townscroll

Townscroll 在自己的窗口中显示另一台 Mac 的主屏幕，发送鼠标、拖动、滚轮和键盘输入。画面通过 WebRTC 视频轨道传输，输入通过同一连接的加密数据通道传输。

## 桌面版

1. 两台 Apple Silicon Mac（macOS 13 或更新版本）均解压新版 `dist/Townscroll-macOS.zip`，将 `Townscroll.app` 放入应用程序目录后打开。此构建为本地签名，尚未经 Apple 公证。
2. 共享方点「共享我的桌面」。首次使用时，按系统提示在「隐私与安全性」中允许 Townscroll 录制屏幕并使用辅助功能。按系统提示重新打开 Townscroll。系统的「通用 → 共享 → 屏幕共享」可以保持关闭。
3. 共享方点「共享我的桌面」，首次把 TS3 邀请码通过可信私聊发给控制方。控制方点「控制另一台 Mac → 输入首次邀请码」。邀请签发后 10 分钟有效，仅用于一次配对。
4. 共享方看到设备名称与来源 IP，点「允许本次连接」。两端会自动交换应答，控制端随即在 Townscroll 窗口显示桌面。
5. 配对从首次成功起保存 30 天。再次连接时，共享方打开共享，控制方从已配对设备列表发起请求，每次均需共享方同意。点「其他连接方式与配对管理 → 清除本机所有配对」可提前撤销。共享方 IP 变更时，使用新邀请码更新保存的地址。

当前采集上限为主屏幕长边 1920 像素、每秒 30 帧。macOS 保留的系统快捷键由本机处理。

## 加密与跨局域网

自动配对仅在共享方打开共享时监听 TCP 45873。信令使用 TLS 1.3；邀请码带有共享方证书指纹和一次性随机凭据，控制端先核验指纹再发送凭据。重连使用独立随机凭据，受共享方的有效期和人工确认约束。视频使用 DTLS-SRTP，键鼠事件使用 DTLS 保护的 WebRTC 数据通道。

同一局域网或已有路由的两个网络可以直接使用自动配对。默认邀请中是本机局域网 IPv4 地址。已有可达域名或覆盖网络时，可在共享端运行环境用 `TOWNSCROLL_SIGNAL_HOST` 指定客户端可达的主机名或 IPv4 地址；信令端口仍为 TCP 45873。

双方位于不同 NAT 后、共享端没有可达信令地址时，可选「其他连接方式与配对管理」手动交换 WebRTC 信息。STUN 尝试建立直连，效果取决于两端网络。两端运行环境支持 `TOWNSCROLL_TURN_URL`、`TOWNSCROLL_TURN_USER`、`TOWNSCROLL_TURN_PASSWORD`，可接入已有 TURN 服务中继加密数据。发行包没有预置公网信令或 TURN 服务。TURN 只解决媒体和数据通道的可达性，自动配对仍需要可达的信令路径。

## 从源码构建桌面版

在 Apple Silicon Mac 的项目目录运行：

```sh
uv venv --python 3.11 .venv-desktop
uv pip install --python .venv-desktop/bin/python . pyinstaller
desktop/build.sh
PYTHONPATH=src .venv-desktop/bin/python -m unittest discover -s tests
```

构建用 Python 需要带 Tk。传输测试使用合成画面，检查 WebRTC 视频解码、键鼠事件传递和断开后的按键释放。

## 命令行版安装

两端需要 Python 3.11 或更高版本以及 uv。从项目目录运行 `uv tool install .`，或在收到安装包后运行 `uv tool install townscroll-0.1.0-py3-none-any.whl`。

## 命令行版配对

1. 第一台机器运行 `townscroll invite`，把从 `ts1.offer.` 开始到 `~` 结束的整段邀请发给对方，保持终端打开。
2. 第二台机器运行 `townscroll join`，粘贴邀请并回车，再把生成的整段应答发回第一台机器。
3. 第一台机器粘贴应答并回车。两端显示“已建立直连”后即可输入消息，输入 `/quit` 断开。

请通过能确认对方身份的私聊渠道交换配对码。码中含有网络候选地址和本次连接的证书指纹，每次重新连接都需要重新配对。

## 网络条件

默认使用 Google 的公共 STUN 服务发现公网映射地址。可以通过 `--stun stun:主机:端口` 指定自己的 STUN 服务。同一局域网内可在两端使用 `--stun ''`，跳过公网地址探测。STUN 不转发聊天数据。两端没有可用直连路径时会连接失败，例如双方网络均限制 UDP 或使用不兼容的 NAT。默认没有预置中继服务。
