# BiliOBSLive

面向 Windows 10/11 x64 的轻量桌面工具：使用 B 站 App 扫码登录后获取 RTMP 推流信息，通过 OBS WebSocket 5.x 自动联动开播/下播，并在桌面提供始终置顶、可鼠标穿透的实时弹幕悬浮窗。

> **免责声明**
>
> - 本项目是**非官方第三方工具**，与哔哩哔哩（Bilibili）、OBS Project 及其关联公司**没有任何隶属、合作或背书关系**。
> - 本项目包含 **AI 辅助开发**内容，可能存在缺陷、不完整之处或与最新平台接口不兼容。
> - 本项目**仅供技术学习与交流**，请勿用于商业用途、规避平台风控或其他违法违规场景。
> - 使用本项目可能违反平台服务条款，可能导致账号受限、直播中断或其他风险；请在遵守平台规范的前提下自行评估并承担全部后果。
> - 项目作者不对因使用本项目造成的账号、数据、设备、收益或法律风险承担责任。
> - 项目名称与图标仅用于标识本工具；Bilibili、OBS 等名称与商标归其各自权利人所有。
> - B 站接口属于非公开接口，随时可能变更；请勿在公开仓库、Issue 或日志中提交 Cookie、推流密钥等敏感信息。

## 功能

- 扫码登录、凭证本地保存、启动免扫码、退出登录
- 直播分区同步/搜索、标题配置、记住上次选择
- B 站 `startLive` / `stopLive`，获取 RTMP 推流信息
- 60024 / 60043 核验二维码与手动重试
- OBS WebSocket 5.x 配置、连接测试、自动写入推流设置并开始推流
- OBS 停止推流联动：弹窗询问 / 自动下播 / 仅提示
- 独立线程 `asyncio + websockets` 弹幕引擎
- WBI 签名、buvid3 鉴权、zlib/Brotli 解包、30 秒心跳、断线重连
- 弹幕、免费/付费礼物、醒目留言、上舰/大航海消息
- 无边框、半透明、始终置顶的独立悬浮窗
- 鼠标点击穿透（`WindowTransparentForInput` + Win32 `WS_EX_TRANSPARENT`）
- Windows 原生 `RegisterHotKey` 全局快捷键 `Ctrl+Shift+T`
- 本地 Mock 弹幕演示
- PyInstaller onedir 绿色版与 WiX v5 标准 `.msi`

PK 功能已明确取消，不包含任何 PK 事件解析、比分或模拟。

## 界面截图

> 截图占位：`docs/screenshots/main.png`、`docs/screenshots/overlay.png`、`docs/screenshots/settings.png`。
> 后续替换为真实截图，不在仓库中提交包含个人信息或直播画面的图片。

| 主控面板 | 弹幕悬浮窗 | 设置页 |
| --- | --- | --- |
| 待补充 | 待补充 | 待补充 |

## 环境

- Windows 10/11 x64
- Python 3.11+（开发环境为 3.12.14）
- OBS Studio 28+（自带 WebSocket 5.x）

## 本地运行

```powershell
git clone <your-repo-url>
cd bili-obs-live
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe main.py
```

也可以双击 `run.bat`。

首次启动点击“扫码登录”，用哔哩哔哩 App 扫码。

### 开发态数据目录

- 设置与凭证：`config/settings.json`、`config/secrets.json`
- 日志：`logs/app.log`

这些文件均被 `.gitignore` 忽略，**不要提交**。

## 安装版数据目录

MSI 安装后程序运行于 `C:\Program Files\BiliOBSLive`，只读安装目录不会写入配置。运行时自动使用：

```text
%APPDATA%\BiliOBSLive\config
%APPDATA%\BiliOBSLive\logs
```

首次运行时目录会自动创建。

## OBS 设置

在 OBS 中打开 `工具 → WebSocket 服务器设置`：

- 启用 WebSocket 服务器
- 端口默认 `4455`
- 如设置了密码，在本工具“设置”页填写相同密码
- 点击“测试连接”

勾选“获取推流码后自动让 OBS 开始推流”后，开播流程会：

1. 检查 OBS 是否已在推流；
2. 已在推流时默认拒绝覆盖；
3. 保存旧推流设置；
4. 写入 B 站 RTMP 地址与密钥；
5. 调用 `StartStream`。

## 下播联动

默认策略为弹窗询问：

- OBS 停止推流后置顶询问；
- 15 秒未选择则保留 B 站直播间；
- 可在设置中改为自动关闭或仅提示；
- 默认不恢复 OBS 旧推流设置，可在设置中开启。

## 弹幕悬浮窗

- 设置页可调整背景透明度、字号、显示/隐藏；
- 开播时可按设置自动打开悬浮窗并自动连接弹幕；
- 顶部拖动栏移动窗口，右下角手柄缩放；
- 锁定后隐藏拖动栏/手柄，鼠标点击穿透；
- 按 `Ctrl+Shift+T` 在锁定/交互模式间切换；
- 窗口位置、尺寸、透明度、字号、锁定状态会持久化；
- 设置页提供“重置窗口位置”和全局快捷键开关。

## 本地 Mock 演示

无需登录或开播：

```powershell
.\.venv\Scripts\python.exe tools\mock_danmaku.py
```

锁定/穿透模式启动：

```powershell
.\.venv\Scripts\python.exe tools\mock_danmaku.py --locked
```

会循环推送普通弹幕、粉丝牌弹幕、免费/付费礼物、SC 和上舰消息。

## 构建 MSI

需要 **WiX Toolset v5**（`wix --version`）。也可以把 WiX v5 解压到 `.tools\wix5`，`build_msi.bat` 会自动查找。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
build_msi.bat
```

脚本会：

1. 清理 `build/`、`dist/`、`release/`；
2. 生成 `assets/app.ico`；
3. PyInstaller onedir 打包；
4. 隐私扫描 `dist/`，发现 `secrets.json`、`settings.json`、`app.log`、`refs`、Cookie 或推流密钥特征立即中止；
5. 调用 WiX 生成 `.msi`。

产物：

```text
release\BiliOBSLive-0.3.0-x64.msi
dist\BiliOBSLive\
```

MSI 安装目录为 `C:\Program Files\BiliOBSLive`，自动创建桌面/开始菜单快捷方式，卸载时清理；使用固定 UpgradeCode，支持后续版本覆盖升级。

## 图标

`assets/logo.*` 是图标源，`assets/app.ico` 是打包用多尺寸图标。更换源图后：

```powershell
.\.venv\Scripts\python.exe tools\make_icon.py
```

脚本会自动裁切/补齐 1:1、识别纯白不透明底并加透明圆角蒙版，生成 16/24/32/48/64/128/256 尺寸。

## 测试

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check src main.py tests tools
.\.venv\Scripts\python.exe -m ruff format --check src main.py tests tools
```

当前共 56 个测试，覆盖登录、签名、分区、开播/下播、OBS 状态机、WBI、zlib/Brotli、消息解析、悬浮窗、路径隔离和图标生成。

## 项目结构

```text
src/bili_obs/
  bilibili/      扫码登录、分区、开播/下播、签名
  danmaku/       WBI、弹幕 WSS、解包、消息解析
  obs/           OBS WebSocket 请求与事件监听
  session/       应用状态机与控制器
  ui/            主窗口、设置页、悬浮窗、弹窗
  security/      凭证包装、日志脱敏
  paths.py       开发态/安装态路径隔离
assets/          logo 源图与 app.ico
packaging/       WiX 配置、版本信息、第三方许可证
tools/           图标生成、Mock、打包扫描
tests/           单元测试
```

## 安全与隐私

- `config/secrets.json`、`config/settings.json`、`logs/`、`refs/`、`.tools/`、`dist/`、`build/`、`release/`、`.venv/` 均在 `.gitignore` 中；
- `secrets.json` 仅保存在本地，禁止提交；
- 推流密钥由本工具传给 OBS，本工具自身不落盘；
- 日志、异常、stderr 会脱敏 Cookie、buvid3、弹幕 token、推流密钥和 OBS 密码；
- Issue/PR 中请勿粘贴完整日志或配置，如必须提供请先手动打码。

## 许可证

本项目采用 **GNU General Public License v3.0**，详见根目录 [LICENSE](LICENSE)。

`obsws-python` 使用 GPL-3.0；`PySide6` 使用 LGPL-3.0；其他第三方组件与许可证信息见 `packaging/THIRD_PARTY_LICENSES.txt`。

## 已知限制

- 不支持直播中修改标题/分区。
- 60043 采用 `data.qr` 或官方核验页 + 手动重试，未实现完整 `v_voucher` 风控解密。
- 不支持多账号、托盘、发送弹幕、SRT 推流。
- MSI 未做数字签名，SmartScreen 可能提示。
- B 站非公开接口可能变更，接口错误请附带错误码反馈。
