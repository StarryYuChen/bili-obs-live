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
- 系统托盘：关闭/最小化收起、双击恢复、托盘菜单控制悬浮窗与下播退出
- 快捷发送弹幕：主界面与解锁态悬浮窗输入栏，带基础频率限制和错误提示
- 观众面板：实时高能人数、高能榜、最近进房（上限 50 条），45~60 秒低频刷新
- OBS 健康度：2 秒轮询码率/FPS/丢帧/时长，仅在推流时启用
- OBS 快捷遥控：场景切换、常用音源静音/取消静音
- 本地直播复盘：SQLite 统计、双口径生涯总览、Markdown/HTML 报告、阶段导出
- 21 个 Steam 风格成就：本地桌面弹窗 + OBS 透明 SSE 挂件 + 成就陈列墙
- 15 秒麦克风声学体检：纯 numpy DSP、离线调音处方、A/B 试听、OBS 原生滤镜链
- 可选 OpenAI 兼容 API 补充诊断（只发送小型声学 JSON，不上传音频）
- 自定义全局快捷闭麦（默认 `Ctrl+Shift+M`，可在设置页录制修改）
- 兼容 `SEND_GIFT_V2` / `INTERACT_WORD_V2` Protobuf 事件，礼物付费状态和进房昵称更准确
- 高能榜自动解析直播间主播 UID，账号 UID 不匹配时自动重试
- 本地 Mock 弹幕演示
- PyInstaller onedir 绿色版与 WiX v5 标准 `.msi`

PK 功能已明确取消，不包含任何 PK 事件解析、比分或模拟。

## 界面截图

> 截图占位：`docs/screenshots/main.png`、`docs/screenshots/overlay.png`、`docs/screenshots/settings.png`。
> 后续替换为真实截图，不在仓库中提交包含个人信息或直播画面的图片。

| 主控面板 | 复盘与统计 | 成就 / 麦克风调音 |
| --- | --- | --- |
| 待补充 | 待补充 | 待补充 |

## 环境

- Windows 10/11 x64
- Python 3.11+（开发环境为 3.12.14）
- OBS Studio 28+（自带 WebSocket 5.x）
- Microsoft Visual C++ 2015–2022 运行库（OBS 安装通常会一并提供；本包不重复打包 MSVC DLL）
- `numpy` + `sounddevice`（声学体检；无 scipy/librosa/pydub）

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
- 统计与复盘：`data/stats.db`、`reports/*.md|*.html`

这些文件均被 `.gitignore` 忽略，**不要提交**。`*.db`、临时 `*.wav`、`data/`、`reports/` 也会被 `check_dist.py` 硬拦截。

## 安装版数据目录

MSI 安装后程序运行于 `C:\Program Files\BiliOBSLive`，只读安装目录不会写入配置。运行时自动使用：

```text
%APPDATA%\BiliOBSLive\config
%APPDATA%\BiliOBSLive\logs
%APPDATA%\BiliOBSLive\data
%APPDATA%\BiliOBSLive\reports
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
- 解锁状态下底部显示快捷弹幕输入栏；锁定穿透后自动隐藏，保持画面干净。
- 设置页支持自定义「快捷闭麦」全局快捷键，默认 `Ctrl+Shift+M`，使用 `RegisterHotKey`，不安装底层键盘钩子。

## 系统托盘与窗口行为

设置页默认开启“点击关闭按钮或最小化时收起至系统托盘”。托盘支持：

- 左键单击/双击恢复并置前主窗口；
- 显示/隐藏主窗口；
- 显示/隐藏弹幕悬浮窗；
- 切换悬浮窗鼠标穿透锁定；
- 停止直播（仅直播中可用）；
- 彻底退出：若正在直播，先确认，再停止弹幕线程、注销全局热键并清理托盘图标。

关闭托盘开关后，关闭主窗口会按原有的退出确认逻辑处理。

## 观众 / 高能榜

- 弹幕流被动解析 `INTERACT_WORD` 进房动态、`ONLINE_RANK_COUNT` 人数和 `ONLINE_RANK_V2` 高能榜快照；
- 高能榜只拉取单页最多 50 条文本数据，不下载头像，不做全量爬取；
- 直播中或弹幕连接期间每 50 秒低频自动刷新，也可手动刷新；
- 最近进房记录限制 50 条；
- 悬浮窗进房提醒默认关闭，可在设置页开启，避免人多时刷屏。

## 快捷发送弹幕

- 主界面“直播配置”卡片提供输入框和发送按钮，支持回车；
- 悬浮窗解锁时可交互，底部出现紧凑输入栏，锁定穿透后隐藏；
- 字符上限 20，带 2 秒最小间隔和 10 秒 5 条的基础频率控制；
- 明确提示未登录、发送过快、被禁言、字数超限、屏蔽词等常见错误；
- 日志不记录完整 Cookie、csrf 或弹幕内容。

## 复盘与生涯统计

- 使用内置 `sqlite3`，数据库位于 `data/stats.db`（安装版在 `%APPDATA%\BiliOBSLive\data`）；
- 每 60 秒静默 checkpoint，异常退出后下次启动自动结算为「中断场次」；
- 单场记录包含时长、标题、分区、最高高能、弹幕数、活跃 UID、Top 10 短语、礼物/SC、OBS 健康度均线；
- 礼物金额按 **1000 金瓜子 = ¥1** 自动换算；SC 按人民币存储，两者分开统计后合并展示；
- 「复盘与统计」页支持「仅本程序记录 / 主播生涯总计」双口径、历史场次、常播分区、OBS 均线；
- 停止直播后自动生成 Markdown + HTML 复盘到 `reports/`；
- 支持历史场次右键标记测试局、删除、查看复盘；
- 支持本月/今年/全部阶段 HTML 导出与历史基数设置；
- 纯 PySide6 控件 + 自绘，不引入 matplotlib 或 QtCharts。

## 成就系统

- 21 个事件驱动成就，覆盖生涯里程碑、OBS 黑历史、互动下饭、作息彩蛋四个分类；
- 隐藏成就在解锁前显示 `???`；
- 解锁时屏幕右下角滑出鼠标穿透、不抢焦点的 4 秒卡片，并可播放内置轻量 WAV；
- 可选本地 SSE 挂件服务：`127.0.0.1` 默认端口 `8765`，OBS 浏览器源地址为 `/overlay/achievement`；
- 成就墙展示完成度、分类、等级、解锁时间与重复次数；
- 服务仅本机绑定，不对外网开放。

## 麦克风声学体检与 OBS 调音

- 选择 Windows 麦克风与 OBS 音频输入源；
- 15 秒引导：前 3 秒采集底噪，后 12 秒朗读胸腔音、正常语速、爆破音和齿音示范；
- 录音只驻留内存，离开页面即释放，不创建 WAV 临时文件；
- 纯 numpy FFT 指标：底噪、RMS、峰值、Crest、超低频、200–400Hz、2–5kHz、5–8kHz；
- 4 种目标风格；默认 100% 离线规则引擎；
- 可选 OpenAI 兼容 API：只发送小型声学 JSON + 风格，API Key 保存在 `secrets.json` 并加入脱敏；失败自动回退离线；
- A/B 试听：原声 / 调音后，支持更暖↔更亮和压缩力度微调；
- 一键写入 OBS 原生五级滤镜链：
  1. `[BiliOBS] 降噪`（`noise_suppress_filter_v2`，安静环境用 `rnnoise`，底噪偏高用 `speex`）
  2. `[BiliOBS] 噪声门`（`noise_gate_filter`，按实测底噪设阈值）
  3. `[BiliOBS] 三段均衡`（`basic_eq_filter`，`low` / `mid` / `high`，旧版 OBS 不支持时跳过并提示）
  4. `[BiliOBS] 压缩器`（`compressor_filter`）
  5. `[BiliOBS] 限制器`（`limiter_filter`）
- 首次写入前把目标音源原有 `[BiliOBS]` 滤镜快照保存到 `data/obs_filter_backups.json`；
- 界面提供「移除/还原 BiliOBS 调音滤镜」，绝不删除用户其他滤镜。

## v0.5.1 修复

- 礼物付费状态不再只依赖 `coin_type`：支持 `SEND_GIFT_V2` Protobuf，并在缺少币种时用 `total_coin` / `price` 兜底；
- 礼物金额以金瓜子入库、按 1000:1 换算人民币展示，避免把 1 电池礼物显示成 ¥100；
- 进房昵称支持 `INTERACT_WORD_V2` Protobuf，并兼容 JSON 中字符串形式的 `uinfo`；
- 高能榜请求遇到账号 UID 与主播 UID 不一致时，通过 `get_info` 自动取主播 UID 重试；
- 设置页新增可自定义快捷闭麦，使用 Windows `RegisterHotKey`；
- AI 调音 API Key 明示保存状态，持久化到 `secrets.json` 并加入脱敏。

## OBS 推流健康度与遥控

仅使用 OBS WebSocket 5.x，不内嵌 FFmpeg/libobs：

- OBS 已连接且推流中时，每 2 秒读取 `GetStreamStatus` 和 `GetStats`；
- 基于两次 `outputBytes` 差值计算实时码率，展示 FPS、丢帧数/丢帧率、推流时长；
- 未连接或未推流时停止轮询，保持闲置零额外消耗；
- 场景列表、当前场景、音源静音状态通过 `GetSceneList`、`GetInputList`、`GetInputMute` 获取；
- 支持 `SetCurrentProgramScene` 和 `ToggleInputMute`；
- 监听 `CurrentProgramSceneChanged`、`InputMuteStateChanged` 自动同步；
- OBS 断开或请求失败时降级显示，不阻塞 UI。

## 本地 Mock 演示

无需登录或开播：

```powershell
.\.venv\Scripts\python.exe tools\mock_danmaku.py
```

锁定/穿透模式启动：

```powershell
.\.venv\Scripts\python.exe tools\mock_danmaku.py --locked
```

会循环推送普通弹幕、粉丝牌弹幕、免费/付费礼物、SC、上舰、进房和在线人数消息，用于验收观众面板与悬浮窗进房提醒。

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
release\BiliOBSLive-0.5.1-x64.msi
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

当前共 96 个测试，覆盖登录、签名、开播/下播、OBS 状态机/健康度/场景/静音/滤镜、WBI、SEND_GIFT_V2/INTERACT_WORD_V2 Protobuf、高能榜 UID 回退、弹幕发送、观众高能榜、统计库/复盘、成就引擎、SSE 推送、DSP/调音处方/滤镜备份还原、可配置快捷键、API Key 持久化、托盘设置、路径隔离和图标生成。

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
  stats/         SQLite 统计、复盘、HTML/Markdown 报告
  achievements/  成就引擎、SSE 挂件服务
  audio/         numpy DSP、录音、OBS 滤镜处方
assets/          logo 源图、app.ico、成就音效
packaging/       WiX 配置、版本信息、第三方许可证
tools/           图标生成、Mock、打包扫描
tests/           单元测试
```

## 安全与隐私

- `config/secrets.json`、`config/settings.json`、`logs/`、`data/`、`reports/`、`refs/`、`.tools/`、`dist/`、`build/`、`release/`、`.venv/` 均在 `.gitignore` 中；
- `*.db`、`*.wav`（仅允许 `assets/achievement_unlock.wav`）会被打包隐私扫描拦截；
- `secrets.json` 仅保存在本地，禁止提交；可选大模型 API Key 也只存此处并加入脱敏；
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
