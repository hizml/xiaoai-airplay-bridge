# 小爱音箱 AirPlay 2 Bridge

让局域网里的小爱音箱出现在 AirPlay 菜单里。桥接服务运行在 Linux x86-64 NAS 上。每台音箱有一个单独的播放入口，手机或电脑不需要安装配套客户端。

[下载 2.0.0](https://github.com/hizml/xiaoai-airplay-bridge/releases/tag/v2.0.0) · [旧版 AirConnect](legacy/README.md) · [第三方组件](THIRD_PARTY.md)

## QNAP 安装

1. 从同一版本下载 `xiaoai-bridge-amd64.tar`、`quickstart.yaml` 和 `SHA256SUMS`。在下载目录执行 `shasum -a 256 -c SHA256SUMS` 或 `sha256sum -c SHA256SUMS`。
2. 在 Container Station 的「映像」里导入 tar，保留标签 `local/xiaoai-bridge:2.0.0`。无需解压。
3. 打开「应用程序 → 创建」，给应用取名，粘贴 `quickstart.yaml`，验证并创建。使用主机网络，不映射目录，不需要特权模式。所有运行组件均已打包，启动无需下载依赖。
4. 等待约半分钟。在 AirPlay 菜单选带有「(AirPlay 2)」的音箱，从较低音量开始播放。切回原输出即可结束投放。停止输入后会有数秒缓冲。

Linux Docker 用户也可以执行以下命令。

```sh
docker load -i xiaoai-bridge-amd64.tar
docker compose -f quickstart.yaml up -d
docker compose -f quickstart.yaml logs --tail 20
```

**从旧版升级**　先停止旧服务，保留旧容器和配置。用新的应用名称创建 2.0，避免同一台音箱出现重复入口。需要回退时停止 2.0，再启动旧服务。不要同时运行两个 AirPlay 2 桥接实例。

## 自动发现与兼容性

- 已适配通过 UPnP AVTransport 提供服务的小米 S12。服务约每 30 秒发现一次，最多管理 16 台，已实测两台分别播放和重连。未验证多房间同步或视频同步。非小米或 Apple 官方产品。
- 在运行时读取音箱名称末尾的四位数字，否则用设备标识生成短代号。完整房间名称不会写入 AirPlay 名称。发现同名设备会附加短代号。
- 默认自动发现。多网卡 NAS 可在 YAML 里把 `LAN_IP` 填为 NAS 在音箱所在网段的 IPv4。可用 `SPEAKER_IPS` 限定参与发现的音箱，多个 IPv4 用英文逗号隔开。只在自己的部署副本中填写。允许列表仍需要 SSDP 可达。
- 音箱忙时跳过本次投放，不主动打断已有播放。释放音箱后重新连接。播放中改用其他音源时，桥接只会停止自己创建的流。
- 接收端使用 Shairport Sync 与 NQPTP。每台音箱拥有独立接收进程、时钟接口和音频管道。音频在内存里转换为 192 kbps MP3，再交给音箱拉取，会产生延迟和有损转码。

## 排查问题

| 现象 | 检查方法 |
| --- | --- |
| 日志显示 S12 receivers 为 0 | 确认型号、同一局域网、主机网络和组播可达。检查 Wi-Fi 客户端隔离及网卡选择。 |
| 发现音箱但没有 AirPlay 入口 | 检查 mDNS、UDP 319/320 时钟端口以及 TCP 18000–18015 是否被占用。音频传输还需要动态端口。 |
| 已勾选却没有声音 | 用原生 Apple 播放器交叉验证。Mac 上运行的咪咕音乐移动版曾出现路由成功但未发送音频的情况。可尝试 Mac 系统声音输出，注意系统其他声音也会一起传输。 |
| 重启后设备不见了 | 确认 NAS 网络就绪，再等一次发现周期。检查允许列表中的地址是否已变更。 |

## 隐私和部署边界

仅在可信家庭局域网使用。AirPlay 广播在本地网络可见，默认不要求密码。NAS 到音箱使用明文 HTTP，限制请求方地址和单次随机路径，不提供强身份认证。不要将服务开放至公网。音频不写入文件。不要上传家庭配置、设备截图或原始日志。

## 构建与验证

在 Linux amd64 上使用 Python 3.11+、curl、Docker 和 Compose v2。在仓库根目录执行以下命令。

```sh
PYTHONPATH=bridge python3 -m unittest discover -s tests
python3 tests/privacy.py --source
python3 build.py
python3 tests/privacy.py
bash tests/smoke.sh
```

构建从固定摘要的公开镜像和软件包读取组件，逐层验证并生成适配 Container Station 的单层 Docker 归档。仅打包列出的程序文件。CI 使用隔离网络模拟两台音箱，验证自动发现、两个 RTSP 入口、转码、访问限制和停止逻辑。推送与镜像版本一致的版本标签后，Actions 生成 GitHub Release。构建产物不含个人部署配置。

本仓库原创部分采用 MIT 许可证。第三方组件保留各自授权。
