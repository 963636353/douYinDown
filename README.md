# 青柠视频下载（抖音 & B站 & 小红书 & 快手视频下载器）

青柠视频下载是一个以 QFluentWidgets 图形界面为主的多平台媒体下载工具，当前支持 **抖音**、**B站（Bilibili）**、**小红书** 与 **快手**。支持扫码登录与 Cookie 持久化、分享口令批量提取、单视频/高清 DASH 合并/音频（`.m4a`/`.mp3`）/图文/实况图下载、小红书 WebP 自动转 JPG 与笔记文案 `.txt` 保存、多P与合集选集、番剧、作者/UP主/博主主页作品解析、错误诊断指引与跨平台一键切换，以及并发下载。项目保留了早期的抖音命令行入口，同时包含支付授权、用户统计和更新信息服务端。

> 说明：本项目仅供个人学习、研究和下载本人有权保存的内容使用。请遵守抖音平台规则、当地法律法规以及作品版权要求，不要用于批量搬运、侵权传播或任何违反平台条款的用途。

## 阅读导航

| 你想了解的内容 | 对应章节 |
| --- | --- |
| 软件能做什么 | [功能特性](#功能特性)、[当前支持范围](#当前支持范围)、[截图](#截图) |
| 怎么运行和下载 | [运行环境](#运行环境)、[快速开始](#快速开始)、[GUI 使用流程](#gui-使用流程)、[CLI 备用入口](#cli-备用入口) |
| 怎么配置、各目录有什么用 | [配置说明](#配置说明)、[目录结构](#目录结构) |
| 怎么维护和检查修改 | [架构说明](#架构说明)、[维护与测试](#维护与测试)、[添加新平台](#添加新平台) |
| 怎么部署和发布 | [服务端部署与补充文档](#服务端部署与补充文档)、[打包发布](#打包发布) |
| 出错或准备上传源码 | [常见问题](#常见问题)、[GitHub 上传前检查](#github-上传前检查)、[已知限制](#已知限制)、[许可证](#许可证) |

首次使用可以先阅读快速开始；不熟悉项目文件时，可以直接查看目录结构及用途表。

## 功能特性

- 图形界面：基于 `PyQt-Fluent-Widgets`，采用紧凑精致排版并自适应明暗主题；左侧导航包含 **抖音下载**、**B站下载**、**小红书下载**、**快手下载**（均带品牌彩色小图标）、**账号登录**、**设置** 和 **说明**。
- B站全能下载：支持软件内弹窗二维码扫码登录（`cookies/bilibili_cookies.txt`）、WBI 签名、最高 4K/1080P60 DASH 音视频无损合并（内置 FFmpeg）、原声 `.m4a` 或转码 `.mp3` 音频提取，覆盖单视频（BV/av/b23.tv）、多P分集、UP主合集/系列/收藏夹、UP主主页（按日期筛选）与番剧单集/整季。
- 小红书全能下载：支持 Playwright 浏览器扫码登录（`cookies/xiaohongshu_cookies.txt`，准确区分游客与真实登录态）、分享短链 `xhslink.com` 与 `xsec_token` 保留、无水印视频/无水印图集/实况图 Live Photo、博主主页全部作品翻页解析，并可选自动将 WebP 等非通用格式高质量转为 `.jpg` 及同步保存笔记文案 `.txt`。
- 快手全能下载：支持 Playwright 浏览器扫码登录（`cookies/kuaishou_cookies.txt`）、分享短链 `v.kuaishou.com` 展开、无水印多画质视频与原图集、合集选集（含勾选“解析视频所属合集”从单集展开）以及博主主页分页解析（支持按发布日期筛选、动态进度与中途停止）。
- 跨平台防误贴：在抖音、B站、小红书或快手页面误贴其他已支持平台链接时，自动提示并提供一键切换并带入链接按钮。
- 使用权限：后台登记电脑身份并校验使用期限，到期后点击下载或失败重试才显示单个窗口选套餐和扫码付款；付费授权确认后自动继续下载，体验期间不显示授权入口或收费信息。
- 浏览器扫码登录：通过 Playwright 打开本机 Edge，启动失败时改用 Chrome。扫码时无需下载浏览器或 ChromeDriver。
- Cookie 管理：登录 Cookie 保存为 Netscape 格式，默认路径为 `cookies/douyin_cookies.txt`。
- 分享口令与多链接提取：支持直接粘贴抖音 App 分享口令、混合文本或多条链接，自动提取并去重有效 URL。
- 视频与图文/实况图解析：支持抖音短链、普通视频链接、图文/笔记链接以及带 `modal_id` 的页面链接（含 `user/self?...&modal_id=` 和精选页）；图文作品自动下载全部高清无水印原图到独立子目录，并支持同时保存实况图（Live Photo）动态视频。
- 合集解析与选集：支持手机端合集分享短链、网页合集链接，以及勾选“解析视频所属合集”后从单视频展开所属合集；解析后弹窗勾选需要下载的集数并按合集名建子目录保存。
- 作者主页解析：支持从抖音用户主页链接中提取 `sec_user_id`，按需按发布日期筛选并分页获取作者公开作品。
- 视频/音频切换与画质选择：GUI 可选择下载视频或提取音频；解析到多个视频源时，可按最高可用、1080p、720p、540p、480p、最低可用或默认源选择。
- 并发下载与错误诊断：可在设置页配置并发数，进度实时回写到列表与进度条；解析或下载失败时提供结构化错误原因、快捷操作（如一键跳转登录/重试）、失败明细弹窗及列表项双击查看详情与单项重试。
- 更新检查与公告：GUI 启动后请求远程版本配置，支持版本号比对、可选/强制更新及启动公告弹窗；更新检查失败时显示提示并退出。
- 用户统计：后台上报启动和成功保存的视频数量，服务端提供公开的活跃用户汇总页面。
- 登录页“检查登录信息”只检查本地 Cookie 是否存在、是否超过保存的有效期；实际接口是否允许访问，以解析结果为准。
- 旧版 CLI 保留：`douyin_downloader.py` 仍可作为命令行版本运行。
- 平台扩展接口：通过 `BasePlatform` 抽象，后续可按目录约定添加新的平台实现。

## 当前支持范围

当前内置支持 **抖音**、**B站（Bilibili）**、**小红书** 与 **快手** 四大平台：

| 平台与类型 | 支持情况 |
| --- | --- |
| 抖音短链 / 分享口令 `https://v.douyin.com/...` | 支持直接粘贴整段分享文案，自动提取 URL 并跟随跳转 |
| 抖音视频链接 `https://www.douyin.com/video/<id>` | 支持；若视频属于合集，勾选“解析视频所属合集”可展开整套合集 |
| 抖音图文/笔记链接 `https://www.douyin.com/note/<id>` | 支持下载全部高清无水印原图（按序号存入子目录），含实况图 Live Photo 视频 |
| 抖音带 `modal_id` 的页面链接 | 支持从查询参数提取视频或图文作品 ID（含 `/user/self?...&modal_id=`、`/jingxuan?modal_id=`） |
| 抖音合集链接 `/collection/<id>`、`/share/mix/detail/`、`/share/playlet/detail/` | 支持分页解析合集并在弹窗中勾选集数下载 |
| 抖音作者主页 `/user/<sec_user_id>` | 支持分页获取公开作品，可选按发布日期范围筛选 |
| B站单视频 / 短链 / 裸号（`BV...`、`av...`、`b23.tv`） | 支持 4K/1080P60/1080P/720P/480P DASH 合并与 `.m4a`/`.mp3` 音频；勾选“解析视频所属合集”可从合集单集/多P/番剧单集展开全集 |
| B站多P / 合集 / 系列 / 收藏夹 / 番剧（`ep`/`ss`） | 自动或勾选后弹出选集窗口按集数勾选下载，自动归档子目录 |
| B站 UP 主主页 `space.bilibili.com/<mid>` | 支持 WBI 签名分页获取投稿，可选按发布日期范围筛选 |
| 小红书短链 / 单篇笔记（`xhslink.com`、`/explore/`、`/discovery/item/`） | 支持无水印视频、无水印图文、实况图 Live Photo、WebP 自动转 JPG 及 `.txt` 文案保存 |
| 小红书博主主页 `xiaohongshu.com/user/profile/<uid>` | 支持 SSR + 浏览器静默滚动翻页获取全部作品并按需下载 |
| 快手短链 / 单条作品（`v.kuaishou.com`、`/short-video/`、`/fw/photo/`） | 支持无水印多画质视频与图文原图下载；勾选“解析视频所属合集”可展开整套合集 |
| 快手合集与博主主页（`/collection/`、`/profile/<uid>`） | 支持合集弹窗选集下载，以及博主主页分页解析（支持按发布日期筛选与中途停止） |
| 需要登录或权限受限内容 | 需要有效 Cookie，仍可能因权限、大会员限制、删除或风控失败 |

## 截图

![主界面](images/01.png)
![登录](images/02.png)
![设置](images/03.png)
![设置](images/04.png)
![设置](images/05.png)

## 运行环境

推荐环境：

- Windows 10/11
- Python 3.10 或更高版本
- Chrome 或 Edge 浏览器
- 可访问抖音 Web 端及更新和授权服务的网络环境

主要依赖：

- `f2`：提供 `a_bogus` 签名相关能力。
- `PyQt5`：Qt GUI 基础库。
- `PyQt-Fluent-Widgets`：QFluentWidgets 风格 GUI 组件。
- `requests`：HTTP 请求和流式下载。
- `playwright`：用于抖音 GUI 扫码登录，调用本机 Edge 或 Chrome。
- `qrcode`、`Pillow`：用于 B 站软件内二维码登录弹窗渲染。
- `imageio-ffmpeg`：提供精简版 FFmpeg，用于 B 站 DASH 音视频无损合并与 `.mp3` 转码（打包时自动内置到 `bin/ffmpeg.exe`）。
- `undetected-chromedriver`、`selenium`：用于旧版命令行登录。

客户端运行依赖见 [requirements.txt](requirements.txt)。本地启动服务端或执行完整测试时，另需安装 [服务端/requirements.txt](服务端/requirements.txt)。

## 快速开始

### 1. 创建并激活虚拟环境

以下命令在项目根目录执行。虚拟环境是本机保存 Python 和依赖的目录；已有可用环境时，直接激活即可，无需重新创建。

Windows PowerShell：

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

Git Bash：

```bash
python -m venv venv
source venv/Scripts/activate
```

本机当前已有 `.venv/`，可以在 PowerShell 中使用：

```powershell
.\.venv\Scripts\Activate.ps1
```

不激活也可以通过 `.\.venv\Scripts\python.exe main.py` 直接启动。`venv` 和 `.venv` 都是环境目录名称，后续运行和安装依赖时应使用实际存在的环境。打包脚本优先使用 `.venv`，不存在时使用 `venv`，具体见[打包发布](#打包发布)。

### 2. 安装依赖

```bash
python -m pip install -U pip
python -m pip install -r requirements.txt
```

安装 Python 依赖后，用本机已有的 Edge 或 Chrome 即可扫码。

### 3. 启动 GUI

```bash
python main.py
```

首次使用时，进入「账号登录」界面切换对应平台扫码登录：抖音与小红书通过本机 Edge/Chrome 扫码，B站支持软件内直接弹窗扫码。登录成功后 Cookie 自动保存至 `cookies/<platform>_cookies.txt`，后续启动自动复用。

客户端默认连接项目配置的远程服务，不会自动启动 `服务端/` 下的程序。启动后会联网检查更新并在后台登记电脑身份；到期后的下载需要有效授权。更新与授权服务配置见[配置说明](#配置说明)，本地联调和服务器部署见[服务端部署与补充文档](#服务端部署与补充文档)。

## GUI 使用流程

1. 启动程序：

   ```bash
   python main.py
   ```

2. 账号登录：

   - 打开左侧「账号登录」，在顶部切换 **抖音账号 / B站账号 / 小红书账号**（也可以在 B站/小红书下载页右上角直接点击快捷「扫码登录」）。
   - **抖音 / 小红书**：点击「浏览器扫码登录」，使用对应手机 App 扫描弹出浏览器中的二维码，登录后自动保存 Cookie 并关闭窗口。
   - **B站**：点击「软件内扫码登录」，直接使用手机哔哩哔哩 App 扫描软件内弹出的二维码。

3. 解析链接：

   - 在左侧导航选择 **抖音下载**、**B站下载** 或 **小红书下载**。
   - 按需配置选项：抖音与 B站支持视频/音频切换、画质偏好、主页按发布日期筛选、勾选「解析视频所属合集」；B站支持 `.m4a`/`.mp3` 音频格式；小红书支持「同时保存笔记文案 (.txt)」与「WebP 等自动转 JPG」。
   - 在输入框粘贴单条/多条链接或整段 App 分享文案（自动提取去重）；若跨平台误贴链接，顶部提示条会提供一键切换并带入链接。
   - 点击「解析」或按 `Ctrl + Enter`；解析期间顶部会展示**动态解析进度条（含实时阶段、已耗时计数与「停止解析」按钮）**，三端均支持中途停止并保留已解析作品。
   - 解析合集/多P/番剧时会自动弹出选集窗口勾选集数；若部分或全部链接失败，顶部展示错误诊断提示条并支持一键处理与查看明细。

4. 下载：

   - 解析成功后，作品会进入下载列表。
   - 点击「全部下载」开始并发下载；失败项可双击列表行查看具体诊断原因并单独重试，也可点击「失败重试」。
   - 文件名会按队列顺序自动加序号前缀，图文、合集和博主主页作品会自动归档到对应子目录；小红书勾选文案选项时会自动生成 `.txt` 文案文件。
   - 使用期限到期时会在下载前显示套餐、近期更新记录与扫码支付窗口；关闭窗口不会开始下载，网络异常或设备禁用会分别提示。
   - 整批任务结束后弹出汇总窗口并附带「打开所在文件夹」快捷按钮；如在设置中勾选“下载完成后打开文件夹”，也会自动定位保存目录。

## CLI 备用入口

如果只想使用命令行版本，可以运行：

```bash
python douyin_downloader.py
```

CLI 版本会在首次运行时尝试扫码登录，并把 Cookie 保存到项目根目录下的 `douyin_cookies.txt`。GUI 入口 `main.py` 启动时会自动把旧路径的 Cookie 迁移到 `cookies/douyin_cookies.txt`。

CLI 版本主要面向单链接交互下载；GUI 版本功能更完整，推荐优先使用 GUI。

## 配置说明

### 下载设置

`config.json` 保存本机下载路径、代理和并发等设置；不存在时程序使用默认值，在设置页保存后写入该文件。源码运行时文件位于项目根目录，打包后位于 exe 所在目录。该文件已在 `.gitignore` 中忽略；仓库中提供 [config.example.json](config.example.json) 作为示例：

```json
{
  "download_dir": "",
  "proxy_enabled": false,
  "proxy_url": "",
  "max_concurrent": 2,
  "open_folder_after": false
}
```

字段说明：

| 字段 | 说明 |
| --- | --- |
| `download_dir` | 下载文件保存目录。为空时使用项目根目录（或 exe 所在目录）下的 `downloads/`。 |
| `proxy_enabled` | 代理开关，目前仅保存设置，未接入下载和抖音 API 请求。 |
| `proxy_url` | 代理地址，目前请求层尚未实际读取该字段。 |
| `max_concurrent` | 并发下载数量。 |
| `open_folder_after` | 整批任务结束、确认结果后，打开第一个成功下载所在的目录；没有成功下载则不打开。 |

### 支付与授权连接

客户端通过 `payment_kit/` 访问 `服务端/` 提供的接口，完成电脑登记、授权校验、支付和下载统计。两者属于同一个项目，但分别运行：客户端在使用者电脑上运行，服务端在服务器上单独部署。

默认 API 地址由 [core/payment_config.py](core/payment_config.py) 中的 `DEFAULT_API_BASE` 设置为 `https://douyindown.secs.cc/api/pc`。需要更换服务时，可参考 [payment_client.example.json](payment_client.example.json)，在项目根目录（或 exe 所在目录）创建本机 `payment_client.json`：

```json
{
  "api_base": "https://douyindown.secs.cc/api/pc"
}
```

服务地址选择顺序为：非空环境变量 `QINGNING_PAYMENT_API_BASE` → 本机配置中的 `api_base` → 代码默认地址。正式远程服务使用 HTTPS，HTTP 仅供本机调试。微信商户配置保存在服务端，不放入客户端连接文件。

Windows 电脑身份缓存和下载待上报队列保存在 `%LOCALAPPDATA%\QingningVideoDownloader\`。20261017 起仅用稳定的电脑 UUID 识别用户，不再生成、保存或提交设备令牌；已有 UUID 用户丢失旧凭据后仍沿用原授权。早期随机编号用户升级时只读旧 `payment_credentials/` 中的设备编号，关联并保留原订单和授权。部署说明见 [UUID 身份更新部署](docs/UUID身份更新部署.md)。

### 更新信息

GUI 默认从 `https://douyindown.secs.cc/videoDown.txt` 获取更新信息，地址由 [core/update_checker.py](core/update_checker.py) 中的 `UPDATE_CHECK_URL` 设置，独立于支付 API 地址。

数字日期版本只在远程 `version_number` 大于本地 `APP_VERSION` 时提示更新，避免测试新版被线上旧配置引导降级；非数字版本保留不相等时提示的兼容行为。普通更新可选择暂不升级；强制更新会在更新窗口关闭后退出。请求失败或返回内容无法解析时，会显示“检查更新失败”窗口并退出。版本维护和服务端文件修改分别见[维护与测试](#维护与测试)及[更新信息部署](docs/更新信息部署.md)。

同一次版本检查还会读取可选的 `announcement` 公告文本。有内容时每次启动显示一次：普通升级提示关闭后再显示，没有新版本时直接显示，强制升级退出时跳过。公告支持换行和滚动查看；留空、只有空白、字段缺失或类型误填均不显示。旧客户端忽略此字段，新客户端也兼容未提供公告的旧服务端。日常只需修改线上现有 `videoDown.txt` 的公告文字并保存，不改版本号即可生效；首次需要覆盖服务端 `payment_server/app.py` 并重启一次，详情见上述部署说明。

## 目录结构

下面列出主要源码、文档和运行目录，省略常规的 `__init__.py` 包标记文件。部分运行目录由程序自动创建，不要求在新下载的源码中预先存在。

```text
.
├── README.md                       # 项目说明
├── AGENTS.md                       # AI 编程助手维护此项目时参考的说明
├── .gitignore                      # GitHub 上传忽略规则
├── main.py                         # GUI 入口：注册平台并启动主窗口
├── douyin_downloader.py            # 旧版命令行入口
├── requirements.txt                # 客户端运行依赖
├── config.example.json             # 下载设置示例
├── payment_client.example.json     # 支付授权服务连接配置示例
├── build_exe.ps1                   # Windows PyInstaller 打包脚本
├── package_release.bat             # 打包脚本快捷入口
├── images/                         # README 截图
├── docs/                           # 补充文档，不参与程序启动
│   ├── UUID身份更新部署.md          # 电脑 UUID 身份迁移与部署说明
│   ├── 产品计划.md                  # 需求、修改记录和待核实事项
│   ├── 统计更新部署.md              # 用户统计升级与旧电脑身份迁移说明
│   └── 更新信息部署.md              # 更新接口部署与 videoDown.txt 维护说明
├── tests/                          # 自动测试：链接提取、图文/合集、错误诊断、下载、Cookie、支付授权与更新
├── payment_kit/                    # 客户端直接依赖：支付接口、电脑身份、授权、Qt 窗口和统计上报
├── 服务端/                         # 单独部署的支付授权、用户统计及更新信息后台
│   ├── README.md                   # 服务端安装、配置、接口与联调说明
│   ├── main.py                     # 服务端入口
│   ├── requirements.txt            # 服务端依赖
│   ├── .env.example                # 服务端环境配置示例
│   ├── videoDown.txt               # 对外提供的更新信息，内容为 JSON
│   ├── check_database_dates.py     # SQLite 时间字段只读检查工具
│   └── payment_server/
│       ├── app.py                  # HTTP 接口与应用初始化
│       ├── config.py               # 服务配置及套餐定义
│       ├── database.py             # 数据库初始化、迁移和备份
│       ├── models.py               # 用户与订单数据模型
│       ├── service.py              # 注册、授权、订单及统计业务
│       ├── stats_page.py           # 公开用户统计页面
│       └── wechat.py               # 微信支付请求、签名及回调校验
├── core/                           # 平台无关基础能力
│   ├── base_platform.py            # BasePlatform 抽象类、VideoInfo / VideoVariant / ImageItem / CollectionInfo
│   ├── browser_login.py            # Playwright 扫码登录：Edge → Chrome（含平台自定义登录态钩子）
│   ├── changelog.py                # 近期更新记录数据与 HTML 渲染
│   ├── chromedriver_util.py        # 旧版 CLI ChromeDriver 检测、下载与缓存
│   ├── cookie_manager.py           # Netscape 格式 Cookie 读写（按平台分文件）
│   ├── download_runner.py          # 批量编号、多形态媒体分发（视频/DASH/音频/图集/懒解析）与目录定位
│   ├── downloader.py               # 流式视频、DASH 合并、音频流与图文/实况图多源回退下载
│   ├── error_diagnosis.py          # 解析与下载失败的结构化错误诊断与跨平台一键切换引导
│   ├── ffmpeg_util.py              # 内置/imageio-ffmpeg/PATH FFmpeg 查找、DASH 合并与 MP3 转码
│   ├── media_postprocess.py        # WebP 等非通用图片转 JPG 与笔记文案 .txt 导出
│   ├── parse_service.py            # 平台无关的批量链接解析编排（合集/视频/主页分流、取消信号与汇总）
│   ├── paths.py                    # 源码运行和 exe 运行时路径
│   ├── payment_config.py           # 支付连接配置和本机凭据路径
│   ├── quality.py                  # 视频多清晰度选项归一化与偏好匹配
│   ├── update_checker.py           # 远程版本检查（APP_VERSION）与启动公告
│   └── url_extractor.py            # 从分享口令与混合文本中提取并去重 URL
├── gui/                            # QFluentWidgets GUI
│   ├── app.py                      # 主窗口、左侧导航、状态栏与跨平台跳转编排
│   ├── startup_dialogs.py          # 更新提示、检查更新失败与启动公告弹窗
│   ├── about_tab.py                # 说明页：版本、作者、电脑身份和教程
│   ├── authorization_tab.py        # 后台授权校验、电脑登记和下载统计，不加入导航
│   ├── bilibili_download_tab.py    # B站专属下载页（4K/DASH、m4a/mp3、合集展开、快捷扫码）
│   ├── bilibili_qr_dialog.py       # B站软件内扫码登录弹窗
│   ├── xiaohongshu_download_tab.py # 小红书专属下载页（笔记文案 .txt、WebP 转 JPG、快捷登录）
│   ├── collection_dialog.py        # 合集/多P/番剧选集弹窗
│   ├── compact_style.py            # 紧凑视觉比例与明暗主题辅助样式
│   ├── download_feedback.py        # 下载队列项构造、批量汇总弹窗与 InfoBar 提示
│   ├── download_tab.py             # 抖音下载页及三端复用的队列/进度/并发下载基类
│   ├── error_widgets.py            # 顶部错误诊断提示条、批量解析失败明细弹窗与下载失败详情弹窗
│   ├── parse_progress_banner.py    # 解析中动态进度条、已耗时计数与中途「停止解析」横幅
│   ├── platform_icons.py           # 抖音 / B站 / 小红书内联 SVG 彩色品牌徽章图标
│   ├── login_tab.py                # 多平台登录状态切换、扫码登录与 Cookie 管理
│   ├── payment_dialog.py           # 到期后的近期更新记录、套餐选择与扫码支付窗口
│   ├── settings_tab.py             # 设置页和 config.json 编辑
│   └── widgets.py                  # 底部进度条、下载列表组件
├── platforms/
│   ├── douyin/
│   │   ├── platform.py             # DouyinPlatform 接口实现与分页抓取
│   │   ├── api.py                  # 抖音 API 参数、请求头和 a_bogus 签名
│   │   ├── aweme_parser.py         # Aweme JSON 解析、图文/实况图与画质变体提取
│   │   └── url_parser.py           # 链接解析（视频/图文/合集/主页）和文件名清理
│   ├── bilibili/
│   │   ├── platform.py             # BilibiliPlatform（单视频/多P/番剧/合集/系列/收藏夹/UP主主页）
│   │   ├── api.py                  # B站 HTTP/WBI 接口封装与统一错误判断
│   │   ├── wbi.py                  # WBI 密钥缓存与参数签名
│   │   ├── qr_login.py             # B站官方二维码申请、轮询与 buvid 初始化
│   │   ├── stream_parser.py        # DASH（优先 AVC）与 durl 流解析
│   │   ├── collection_parser.py    # 多P、合集、系列、收藏夹、番剧与 UP 主空间分页构建
│   │   └── url_parser.py           # BV/av/b23.tv/ep/ss/season/series/favlist/space 链接解析
│   └── xiaohongshu/
│       ├── platform.py             # XiaohongshuPlatform、主页懒解析与真实登录态检测
│       ├── api.py                  # 小红书笔记/主页 SSR 请求与风控/不可访问识别
│       ├── note_parser.py          # __INITIAL_STATE__ 清洗、视频(EF4/H.264)/图集/实况图与文案解析
│       ├── profile_fetcher.py      # SSR 快速路径 + Playwright 滚动拦截博主全部作品
│       └── url_parser.py           # explore/discovery/profile/xhslink.com 解析与 xsec_token 保留
├── cookies/                        # 登录 Cookie，公开上传前不要提交真实文件
├── downloads/                      # 下载输出目录
└── logs/                           # 程序状态与错误日志，以及 f2 或历史运行日志
```

### 各类目录是否需要保留

| 类别 | 目录或文件 | 用途与保留建议 |
| --- | --- | --- |
| 程序源码 | `core/`、`gui/`、`platforms/`、`payment_kit/` | 当前客户端使用的功能模块，不能按“README 里没提到”判断为多余文件。 |
| 服务端源码 | `服务端/` | 支付、授权、统计和更新后台；不由客户端自动启动，但属于项目，建议保留。 |
| 维护资料 | `docs/`、`tests/`、`AGENTS.md` | 分别是补充说明、自动检查和 AI 助手维护指南；日常运行不需要，后续修改或部署时有用，建议保留。 |
| 文档图片 | `images/` | README 使用的截图，删除会导致图片无法显示。 |
| 版本记录 | `.git/` | 隐藏的 Git 版本记录；软件运行不需要，删除会失去本地修改历史和仓库信息。 |
| 本机环境 | `venv/` 或 `.venv/` | Python 和已安装的依赖；使用该环境运行时需要，可以重建，通常不提交。 |
| Python 缓存 | 各目录中的 `__pycache__/` | 运行后自动生成的缓存，可重新生成，通常不提交。 |
| 运行数据 | `cookies/`、`downloads/`、`logs/`、本机 `config.json` | 登录信息、下载文件、日志和个人设置；不属于源码，目录可能在运行后生成。Cookie 含登录态。 |
| 构建产物 | `build/`、`dist/`、`release/`、生成的 `.spec` 和 zip | 打包时生成，可重新构建，通常不提交。 |

`docs/` 和 `tests/` 都与项目有关，只是不参与日常启动；`payment_kit/` 则被当前客户端直接调用。不要通过删除不认识的目录来整理项目。

## 架构说明

项目采用平台抽象加 GUI 编排的结构。客户端负责解析和下载，独立服务端负责支付、使用权限、用户统计和更新信息。

核心数据流：

```text
客户端启动
  -> 后台读取电脑身份并向服务端登记、上报启动
  -> 后台查询使用期限
  -> 独立请求远程更新信息

扫码登录
  -> core.browser_login.perform_browser_login()
  -> core.cookie_manager.save_cookies()
  -> cookies/<platform>_cookies.txt

解析链接
  -> core.url_extractor.extract_urls() 从分享口令或混合文本提取去重 URL
  -> core.parse_service.run_batch_parse() 分流合集 / 单作品 / 作者主页
  -> platform.extract_collection_id() / extract_video_id() / extract_profile_id()
  -> platform.get_collection_videos() / get_video_info() / get_profile_videos()
  -> core.base_platform.VideoInfo / CollectionInfo（失败时由 core.error_diagnosis 诊断归类）

下载文件
  -> gui.download_tab.DownloadTab._start_all_downloads()
  -> 后台授权校验；到期时显示套餐和支付窗口
  -> 校验通过后提交并发下载任务
  -> core.downloader.download_video() 或 download_images()
  -> 保存到 download_dir（图文与合集按子目录归档）
  -> 成功保存的视频写入本机统计队列，后台上报服务端
```

下载统计只记录成功保存的视频，音频、图文和失败任务不计入；重复下载成功会再次计数。网络失败时队列保留并重试，服务端直接累加增量，少量重试可能重复计数。统计口径见[统计更新部署](docs/统计更新部署.md)。

`BasePlatform` 定义了平台需要实现的接口：

- `name`
- `display_name`
- `cookie_domain`
- `login_url`
- `session_cookie_names`
- `extract_video_id(url)`
- `get_video_info(video_id, cookies)`
- `sanitize_filename(title)`
- `build_download_headers(cookies)`
- `resolve_short_url(url)`

`BasePlatform` 还提供主页与合集解析的可选接口，并支持可选 `cancel_event` 实现中途停止（当前由抖音、B站、小红书按需实现）：

- `extract_profile_id(url)`
- `get_profile_videos(profile_id, cookies, progress_callback=None, *, start_time=None, end_time=None, cancel_event=None)`
- `extract_collection_id(url)`
- `get_collection_videos(collection_id, cookies, progress_callback=None, *, cancel_event=None)`

抖音 Web API 通过 `f2.utils.abogus` 生成 `a_bogus` 参数，并使用本地 Cookie 的 UIFID、同源指纹及 SecSDK 签名。明确的 Argus 身份拒绝立即提示，其他临时 403 最多请求三次；这些身份头不会发送到视频下载 CDN。

## 维护与测试

### 修改客户端版本号

修改 [core/update_checker.py](core/update_checker.py) 中的 `APP_VERSION`，例如 `APP_VERSION = '20261010'`。GUI 说明页和更新请求读取同一个值。

远程发布版本号在 `服务端/videoDown.txt` 的 `version_number` 中维护。数字日期版本比较大小，同一版本填写一致的字符串；公告单独使用可选的 `announcement` 字段，不需要改变版本号。服务端文件格式、下载地址、公告及强制升级字段见[更新信息部署](docs/更新信息部署.md)。

### 自动测试

`tests/` 相当于项目的“自动检查员”，用于确认修改代码后旧功能仍按预期工作。普通使用者运行下载器时不需要执行测试，`python main.py` 也不会自动运行这些文件。

完整测试涉及客户端 GUI 和服务端接口，需要在同一个测试环境中安装两套依赖。激活实际使用的虚拟环境后，在项目根目录运行：

```powershell
python -m pip install -r requirements.txt -r 服务端/requirements.txt
python -m unittest discover -s tests -v
```

| 测试内容 | 检查目的 |
| --- | --- |
| 浏览器登录、Cookie 和电脑身份 | 检查浏览器启动顺序、保存和读取登录信息、保持电脑身份稳定。 |
| 抖音签名、详情、图文/实况图、合集与主页分页 | 验证签名、无水印图文与 Live Photo 保存、合集选集、短链提取与分页错误处理。 |
| B站 WBI、DASH/FFmpeg、合集展开与扫码弹窗 | 验证 WBI 签名、AVC 优先流选择、FFmpeg 合并与 MP3 转码、合集/番剧展开及软件内二维码渲染。 |
| 小红书 SSR/EF4、WebP 转 JPG、文案导出与中途停止 | 验证 `xsec_token`、JS 构造表达式清洗、视频/图集/实况图解析、Pillow 转 JPG、`.txt` 导出、防游客误判登录及三端动态进度条与取消机制。 |
| 错误诊断与 UI 反馈 | 检查未登录、跨平台误贴、风控、网络超时等错误归类，以及顶部提示条、失败弹窗与单项重试交互。 |
| 支付接口和授权窗口 | 检查订单、回调、授权期限、到期拦截、付款后继续下载及取消操作。 |
| 用户统计和数据库迁移 | 检查成功下载计数、待上报队列、自然日边界、旧数据保留和时间字段。 |
| 更新信息、启动公告与本机联调 | 检查更新文件读取、启动公告显示、错误响应、版本判断及本机 HTTP 演示流程。 |

支付相关自动测试使用临时数据库、模拟微信响应或本机演示服务，不代表已经验证线上真实支付回调。线上部署状态和历史联调记录需要另行核实。

## 添加新平台

新增平台时建议按下面的步骤：

1. 在 `platforms/<platform_name>/` 下创建：

   ```text
   platform.py
   api.py
   url_parser.py
   __init__.py
   ```

2. 在 `platform.py` 中继承并实现 `BasePlatform`。

3. 如果平台需要登录，配置：

   - `cookie_domain`
   - `login_url`
   - `session_cookie_names`

4. 在 `main.py` 中导入并注册平台：

   ```python
   from platforms.example.platform import ExamplePlatform

   platforms = [
       DouyinPlatform(),
       ExamplePlatform(),
   ]
   ```

5. 如果平台 API 需要签名或特殊请求头，把逻辑放在对应平台的 `api.py` 中，不要写进 GUI 层。

## 服务端部署与补充文档

服务端有独立的依赖和启动入口，详细安装、商户配置、本地演示及接口说明见下表。日常客户端使用项目默认配置的远程服务；维护者需要自行部署或更新服务器时再阅读部署文档。

| 文档 | 适用场景 |
| --- | --- |
| [服务端说明](服务端/README.md) | 安装和启动服务端、配置支付、修改套餐、查看接口及本机演示流程。 |
| [统计更新部署](docs/统计更新部署.md) | 升级用户统计、迁移数据库、保留电脑身份和旧授权。 |
| [更新信息部署](docs/更新信息部署.md) | 部署更新接口、维护版本号和下载地址；统计更新尚未部署时先完成统计升级。 |
| [产品计划](docs/产品计划.md) | 查看需求、已实现修改和待核实事项；其中的历史价格与联调记录不代表当前线上状态。 |

客户端配置的默认域名并不证明服务端已经部署了最新源码。升级前按相应文档保留配置并备份数据，再核对接口；商户参数只配置在服务器上。

## 打包发布

项目包含 Windows 下的 PyInstaller 打包脚本。源码调试直接运行 `python main.py` 即可，需要发布时再打包。

脚本自动查找项目内的 Python 环境，优先使用 `.venv\Scripts\python.exe`，不存在时使用 `venv\Scripts\python.exe`。无需手动激活或重命名环境；如果两者都有，使用 `.venv`。脚本显示实际使用的 Python 路径，检查解释器和客户端依赖，并通过同一个 Python 安装和运行 PyInstaller。

```powershell
.\build_exe.ps1
```

也可以双击或运行快捷入口：

```bat
package_release.bat
```

脚本在缺少 PyInstaller 时自动安装，执行编译检查后清理旧的 `build/` 和 `dist/`，生成 `dist/DouyinDownloader/`，默认将 zip 保存到 `release/`。本机 `payment_client.json` 存在时会复制到客户端发布目录；服务端单独部署，`docs/` 和 `tests/` 不作为客户端运行目录复制。`build/`、`dist/`、`release/` 和自动生成的 `.spec` 文件均属于本地构建产物，默认不提交。

可选参数：`-CheckOnly` 只检查环境和依赖，不安装 PyInstaller、不清理或生成构建产物；`-SkipZip` 跳过压缩；`-SmokeTest` 启动生成的程序做短暂检查。后者会实际启动客户端并执行正常联网流程，只在需要时使用。

## 常见问题

### 1. 提示未登录或 Cookie 无效

进入「账号登录」标签页切换对应平台重新扫码登录。如果仍失败，可以删除 `cookies/` 下对应平台的 Cookie 文件（如 `douyin_cookies.txt`、`bilibili_cookies.txt`、`xiaohongshu_cookies.txt`）后重新登录。小红书单篇笔记建议直接从 App「分享 → 复制链接」复制包含 `xsec_token` 的完整链接。

### 2. 扫码登录时浏览器没有打开

请先手动打开 Edge 或 Chrome，确认能访问抖音。使用发布包时，请完整解压并保留 EXE 旁的 `_internal` 目录。源码运行时，在所用的 Python 环境更新依赖：

```bash
python -m pip install -r requirements.txt
```

GUI 登录失败时会弹出最后一条错误信息，完整运行日志位于 `logs/app.log`。

### 3. API 返回错误或视频不可用

常见原因包括：

- Cookie 失效。
- 作品已删除、私密、仅好友可见或区域受限。
- 抖音 Web API 或风控策略发生变化。
- `f2` 的 `a_bogus` 签名实现与当前接口不兼容。

### 4. 下载音频失败

音频下载依赖作品接口返回的 `music.play_url`。部分作品可能没有可用音频链接，此时应切回视频下载。

### 5. 代理设置为什么没有生效

当前设置页能保存 `proxy_enabled` 和 `proxy_url`，但 `requests.get()` 调用尚未接入 `proxies` 参数。如需代理，需要在 `platforms/douyin/platform.py` 和 `core/downloader.py` 的请求处扩展。

### 6. 作者主页只解析出第一页作品

先在「登录」页重新扫码登录，再解析主页。登录过期时，接口可能仍返回第一页公开作品，但后续页只返回 `status_code`，没有作品列表和分页字段。

程序读取 Cookie 时会排除已过期的 Cookie，并在解析前检查登录 Cookie。不完整分页响应会最多请求三次；仍不完整或分页游标异常时，会提示「解析未完成」，不会把已获取的第一页误报为全部作品。要获取全部作品，请确认未勾选「按发布日期筛选」。

### 7. 启动后提示检查更新失败并退出

这是当前程序的更新失败处理方式。检查网络能否访问 `core/update_checker.py` 中 `UPDATE_CHECK_URL` 指定的地址，以及服务端是否返回有效的更新 JSON。修改 `payment_client.json` 只改变支付授权地址，不改变更新地址。

维护者应检查更新接口是否已部署、反向代理是否正确，以及服务端 `videoDown.txt` 是否存在且格式有效。详细排查步骤见[更新信息部署](docs/更新信息部署.md)。

### 8. 下载时提示无法验证使用状态

抖音登录和软件使用授权是两套独立流程，重新扫码登录抖音不能解决授权服务连接问题。检查网络、支付 API 地址和本机连接配置；网络异常或设备禁用不会被当作到期来引导付款。电脑身份或旧凭据异常时，请保留本机数据并联系客服，不要通过删除凭据尝试恢复。

### 9. 为什么打包提示找不到 Python 环境

脚本会依次查找项目内的 `.venv/` 和 `venv/`，并显示选中的 Python 路径。若都不存在，按快速开始创建环境并安装 `requirements.txt`；若提示缺少依赖，在选中环境内安装客户端依赖。可以先运行 `.\build_exe.ps1 -CheckOnly` 检查，详细说明见[打包发布](#打包发布)。

## GitHub 上传前检查

公开仓库前检查本地数据，当前忽略规则以 [.gitignore](.gitignore) 为准；本机环境、缓存和构建产物的用途见[目录结构](#目录结构)。

| 内容 | 上传前处理 |
| --- | --- |
| Cookie、设备令牌、`.env`、数据库、证书私钥 | 包含登录态、商户配置、授权或订单数据，保留在本机或服务器，不公开。 |
| `config.json`、`payment_client.json` | 本机配置不提交，对外使用对应的 `.example.json` 示例。 |
| `downloads/`、`logs/` | 下载内容和运行日志不提交，日志可能含个人信息或调试内容。 |
| `.payment-test/`、`服务端/payment_reuse/` | 如本机存在，属于旧参考代码或临时联调资料，当前程序不依赖，也不提交。 |
| `服务端/支付代码.txt`、`_debug_curl.html`、`要下载的.txt`、`细节记录.txt` | 如本机存在，属于私有参考或历史调试资料，已在忽略规则中。 |
| 客户端和服务端源码、`docs/`、`tests/`、截图及配置示例 | 属于项目内容，保留；`服务端/videoDown.txt` 是公开更新信息文件，也应保留。 |

仅添加忽略规则不会停止跟踪已经提交过的文件。如检查发现私有文件已被 Git 跟踪，应按实际路径用 `git rm --cached`（目录使用 `git rm -r --cached`）停止跟踪；该操作保留本机文件，已提交的历史内容仍需另行处理。

本机电脑身份缓存位于用户目录。早期随机编号用户首次升级前应保留旧 `payment_credentials/` 用于关联；已经关联电脑 UUID 的用户不再依赖这些凭据文件。

`config.example.json` 仅是示例，修改它不会自动改变程序默认值；实际默认值在 `gui/settings_tab.py` 的 `DEFAULT_CONFIG` 中。修改程序默认设置时同步更新示例与 README，不提交自己的真实配置。

## 已知限制

- 当前主要按 Windows 环境实现，旧版 CLI 的 ChromeDriver 自动下载路径使用 Windows 版本。
- 抖音接口和风控策略可能变化，项目可用性依赖当前 Web API、Cookie 和签名逻辑。
- 代理设置目前已经出现在配置与 UI 中，但下载请求和 API 请求尚未完整接入。
- GUI 当前已内置抖音、B站与小红书三个平台；如需接入更多平台，可按 `BasePlatform` 接口扩展。
- 打包脚本面向 Windows/PyInstaller。分发包附带 Playwright 运行组件，扫码时使用本机 Edge 或 Chrome。

## 许可证

当前仓库尚未包含 `LICENSE` 文件。上传 GitHub 前建议根据你的开源意愿选择合适的许可证，例如 MIT、Apache-2.0 或仅保留私有使用声明。
