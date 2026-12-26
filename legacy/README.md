# 小爱音箱 AirPlay 桥接 · QNAP 部署工具

基于 Philippe 的开源项目 `philippe44/AirConnect`。这里提供旧版 Docker 归档打包脚本和 Compose 配置。音频桥接由上游 airupnp 实现。非官方项目。

## 环境

QNAP x86_64、Container Station 3、同一可信家庭局域网内的小爱 S12。已验证双设备广播及 macOS 系统隔空播放至 S12，尚未验证所有客户端和长时间播放。仅用于音频，不保证视频同步或多房间同步。

## 直接安装

从 [Releases](https://github.com/hizml/xiaoai-airplay-bridge/releases/tag/v0.2.1) 下载 `xiaoai-bridge-amd64.tar` 和 `quickstart.yaml`。Container Station → 映像 → 导入 tar。进入应用程序 → 创建，粘贴 quickstart.yaml 即可。已运行其他桥接实例时先停用旧实例，避免重名。仅适用于 Linux amd64、host 网络和 S12。多网卡时可在 command 的 "-Z" 后加入 "-b", "YOUR_NAS_LAN_IP" 并替换占位符。

镜像不含第三方 AirConnect 二进制。首次启动需联网从 GitHub 获取约 97 MB 的上游原版 ZIP，校验压缩包和可执行文件后缓存到专用 Docker 卷。后续启动复核缓存。网络受限时可以将原版 ZIP 只读挂载到容器内 `/input/AirConnect-1.12.8.zip`。请先阅读上游许可。不要把容器端口开放到公网。

旧版 Actions 在 Linux 上生成旧格式归档，断网测试本地 ZIP 初始化和缓存重启。下方手动方案曾在实际 QNAP 上验证。自动构建镜像与手动方案使用不同镜像名和配置，请勿混用。

## Mac 连接方式

1. 先停止其他直投工具，确保同一个播放器和音箱没有同时被占用。
2. 进入 Mac「系统设置 → 声效 → 输出」，选中带 (NAS) 的音箱，再播放音频。该方式会转发系统输出，建议先调低音量。
3. 使用完切回原扬声器。应用内的“手机投屏”可能列出设备却提示未能连接，尤其是运行在 Mac 上的移动版播放器。只看到设备或 OPTIONS 返回成功都不能证明能播放，请以实际音频和音箱进度为准。

## 手动制作完全离线镜像

1. 在 GitHub 的 `philippe44/AirConnect` Releases 下载原版 `AirConnect-1.12.8.zip`。在空工作目录运行 `python3 build.py AirConnect-1.12.8.zip`。脚本离线核验 SHA-256，生成或覆盖 `airupnp-legacy.tar`。
2. 在 Container Station 的“映像 → 导入”中选该 tar。确认出现 local/airupnp:1.12.8。请用导入映像功能，勿选导入容器。
3. 复制 compose.yaml 为 compose.private.yaml，把副本中 YOUR_NAS_LAN_IP 换成 NAS 局域网 IPv4，建议固定租约。在“应用程序 → 创建”填 xiaoai-airplay，粘贴修改后的 YAML，验证后创建。
4. 等待约一分钟，打开系统音频输出或咪咕音乐投屏列表，选择带 (NAS) 的音箱。先调低音量。Mac 可运行 dns-sd -B _raop._tcp local. 检查广播，按 Ctrl+C 结束。
5. 无设备时先核对 IP、S12 型号、同网段和组播可达性。不需要公网端口映射。要停用，在 Container Station 停止这个应用。

服务使用 host 网络，局域网内其他设备可能发现和控制投放。只在可信网络使用。容器非 root、文件系统只读、无 NAS 数据挂载。

## 授权说明

本仓库原创部分使用 MIT 许可证。仅包含独立构建脚本和配置。上游仓库 LICENSE 标注 MIT 并保留第三方条件，1.12.8 程序的 -t 声明 GPL v3 或更高版本。此包不分发上游程序。请勿直接发布生成的 tar，重新分发前需核实上游及依赖的许可和对应源码义务。
