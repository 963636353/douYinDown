# AGENTS.md

本文件为 AI 编程助手在本仓库中协作开发提供项目说明与架构规范。

## 项目概述

**青柠视频下载**是一款基于 `PyQt5` + `PyQt-Fluent-Widgets` 的模块化多平台媒体下载工具，目前已支持 **抖音**、**B 站**、**小红书**、**快手**。
核心能力包括：抖音浏览器扫码登录（Playwright 优先调用本地 Edge，回退 Chrome）与 `a_bogus` 接口签名、B 站软件内扫码登录与 WBI 签名、小红书浏览器扫码登录 / SSR 笔记解析 / Playwright 主页滚动抓包、快手浏览器扫码登录 / GraphQL 与 SSR 兜底解析 / 合集与主页分页、内置 FFmpeg DASH 音视频合并与 `.m4a`/`.mp3` 音频提取、非通用图片（WebP 等）自动转 JPG 与 `.txt` 文案导出、分享文案链接提取、单作品/图文/实况图/多 P/番剧下载、合集选集、博主/UP 主主页分页解析（支持动态进度与中途停止）、结构化错误诊断以及多线程并发下载。
项目面向扩展设计，可通过实现 `BasePlatform` 接入更多平台。

## 代码开发与架构规范（必须遵守）

所有新增功能、重构和 Bug 修复均须遵循以下原则，确保代码长期易于修改、扩展与升级：

1. **单一职责与文件拆分**
   - 每个文件只承担一类明确职责，**严禁将不同维度的功能混写在同一文件中**（例如把链接正则、HTTP 请求、JSON 解析、文件后处理和 GUI 界面堆在一起）。
   - 控制单文件与单函数体量：当一个模块承载超过一种职责或代码显著膨胀（通常超过 400–600 行）时，应按职责拆分为内聚的子模块；避免超长嵌套函数，将独立步骤抽离为语义清晰的辅助函数。

2. **清晰的分层与目录分类**
   - `core/`（核心层）：存放平台无关的通用基础设施与流程编排，**禁止在核心层直接依赖或硬编码具体平台实现**，统一通过 `BasePlatform` 抽象契约交互。
   - `platforms/<平台名>/`（平台层）：每个平台独立建包，各平台之间互不耦合；包内按职责拆分为独立文件（如 `url_parser.py` 链接识别、`api.py` 请求与风控处理、`*_parser.py` 数据解析、`platform.py` 平台编排等）。
   - `gui/`（界面层）：只负责界面布局、用户交互、状态反馈与信号绑定；业务解析、网络请求、下载与后处理逻辑必须下沉到 `core/` 或 `platforms/`。弹窗、反馈组件、平台专属页面应拆分为独立文件。
   - `tests/`（测试层）：按功能或平台划分独立测试文件，与源码模块对应。

3. **低耦合与面向扩展（方便升级与维护）**
   - 遵循开闭原则：扩展新平台或新特性时，优先通过扩展抽象接口、策略/配置表或独立模块实现，尽量避免在公共代码中堆砌大量 `if platform == ...` 条件分支。
   - **单一数据源**：版本号（如 `core/update_checker.py` 的 `APP_VERSION`）、配置键、端点地址和复用正则只在一处定义并由其他模块引用，避免多处硬编码导致升级遗漏。
   - **消除冗余**：复用逻辑抽取为公共函数或工具类，禁止跨平台/跨页面大段复制粘贴。

4. **规范化与可验证性**
   - 命名清晰统一，模块对外暴露稳定的函数签名与数据结构（如 `VideoInfo`、`CollectionInfo`、`ErrorDiagnosis`），修改公共契约前需评估所有调用方。
   - 修改核心逻辑、解析规则或平台适配时，应同步补充或更新对应单元测试，并在交付前运行测试验证无回归。
   - 新增、重命名或拆分模块后，需同步更新本文件中的目录架构说明（涉及用户可见功能时同步更新 `README.md`）。

## 常用命令

```powershell
# 激活虚拟环境（优先 .venv，其次 venv）
.\.venv\Scripts\Activate.ps1

# 启动桌面 GUI 程序
python main.py

# 启动旧版 CLI 命令行入口（保留兼容）
python douyin_downloader.py

# 安装客户端依赖
python -m pip install -r requirements.txt

# 运行全部单元测试与 GUI 测试（完整运行需同时安装服务端依赖）
python -m unittest discover -s tests -v
```

## 目录架构

```
main.py                         — 程序入口：注册平台并启动 GUI
│
├── core/                       — 平台无关的核心基础设施
│   ├── base_platform.py        — BasePlatform 抽象基类及 VideoInfo/VideoVariant/ImageItem/CollectionInfo 数据模型
│   ├── config_manager.py       — config.json 默认配置定义与读写持久化
│   ├── cookie_manager.py       — Netscape 格式 Cookie 持久化（按平台隔离）
│   ├── browser_login.py        — Playwright 浏览器扫码登录编排（优先 Edge，回退 Chrome）
│   ├── chromedriver_util.py    — 旧版 CLI 使用的 ChromeDriver 自动下载与缓存
│   ├── downloader.py           — 流式视频、DASH 合并、音频流及图文/实况图下载器
│   ├── filename_util.py        — 跨平台复用的文件系统安全文件名清理工具
│   ├── media_postprocess.py    — 非通用图片（如 WebP）转 JPG 与 .txt 文案导出
│   ├── download_runner.py      — 批量编号、媒体分发、进度节流与打开所在目录
│   ├── ffmpeg_util.py          — FFmpeg 查找（内置/imageio-ffmpeg/PATH）、音视频合并与 MP3 转换
│   ├── changelog.py            — 结构化近期更新记录数据与 HTML 格式化
│   ├── url_extractor.py        — 从分享文案/混合文本中提取并去重链接
│   ├── quality.py              — 视频清晰度归一化与偏好匹配
│   ├── parse_service.py        — 批量解析编排服务（合集 / 单作品 / 主页）
│   ├── error_diagnosis.py      — 结构化错误诊断与跨平台修复指引
│   ├── update_checker.py       — 远程版本检查（APP_VERSION 单一数据源）与启动公告
│   ├── payment_config.py       — 支付接口地址与本地凭证路径配置
│   ├── logger.py               — 统一轮转日志、启动环境快照、设备标识记录与全局崩溃异常捕获
│   └── paths.py                — 运行时路径解析（源码运行 vs PyInstaller 打包 exe）
│
├── platforms/                  — 平台适配器（一平台一独立包）
│   ├── douyin/
│   │   ├── platform.py         — DouyinPlatform(BasePlatform) 编排与主页分页
│   │   ├── api.py              — a_bogus 签名、参数构造与接口请求
│   │   ├── aweme_parser.py     — Aweme JSON → VideoInfo/ImageItem/VideoVariant 解析
│   │   └── url_parser.py       — 链接解析（视频/图文/合集/主页/短链）与文件名清理
│   ├── bilibili/
│   │   ├── platform.py         — BilibiliPlatform(BasePlatform) 单视频/多P/番剧/合集/UP 主页
│   │   ├── api.py              — B 站 HTTP/WBI 接口请求与统一错误处理
│   │   ├── wbi.py              — WBI 密钥缓存与查询签名
│   │   ├── qr_login.py         — 官方二维码登录轮询与 buvid3/buvid4 初始化
│   │   ├── stream_parser.py    — DASH（优先 AVC）与 durl 回退流解析
│   │   ├── collection_parser.py — 多P、合集（ugc_season）、系列、收藏夹、番剧与空间列表构建
│   │   └── url_parser.py       — BV/av/b23.tv/ep/ss/合集/系列/收藏夹/空间链接解析
│   ├── xiaohongshu/
│   │   ├── platform.py         — XiaohongshuPlatform(BasePlatform)、主页懒解析与登录守卫
│   │   ├── api.py              — SSR 笔记/主页抓取与风控错误处理
│   │   ├── note_parser.py      — __INITIAL_STATE__ 视频/图文/实况图、主页 SSR 与文案解析
│   │   ├── profile_fetcher.py  — SSR 快速路径 + 无头 Playwright 滚动抓包获取完整主页
│   │   └── url_parser.py       — explore/discovery/profile/xhslink.com 链接解析（保留 xsec_token）
│   └── kuaishou/
│       ├── platform.py         — KuaishouPlatform(BasePlatform)、登录守卫、合集与主页分页
│       ├── api.py              — 快手 GraphQL 接口请求、SSR 兜底与风控错误处理
│       ├── photo_parser.py     — 多画质视频、atlas 图文原图、合集归属与 __APOLLO_STATE__ 解析
│       └── url_parser.py       — 短链/单作品/合集/博主主页链接识别与文件名清理
│
├── gui/                        — QFluentWidgets 桌面界面层
│   ├── app.py                  — MainWindow 主窗口、左侧导航、状态栏与启动流程
│   ├── platform_registry.py    — 多平台 UI 元数据注册表（图标、页面工厂、登录说明与扫码模式）
│   ├── startup_dialogs.py      — 更新提示弹窗、检查失败弹窗与公告弹窗
│   ├── download_tab.py         — 抖音下载页及可复用的队列/批量下载基类页
│   ├── download_parse_mixin.py — 链接解析、合集选集队列与解析错误恢复交互 Mixin
│   ├── download_batch_controller.py — 下载线程池、并发控制、批次进度与单任务执行编排
│   ├── download_input_widgets.py — 可复用的日期/合集筛选行、链接输入行与登录角标控件
│   ├── bilibili_download_tab.py — B 站专属下载页（4K/DASH、m4a/mp3、快捷扫码）
│   ├── xiaohongshu_download_tab.py — 小红书专属下载页（文案 .txt、WebP→JPG、快捷登录）
│   ├── kuaishou_download_tab.py — 快手专属下载页（极简模式、主页日期筛选、合集展开、快捷登录）
│   ├── download_feedback.py    — 队列项构建、批量完成汇总弹窗与 InfoBar 提示工具
│   ├── platform_icons.py       — 抖音/B 站/小红书/快手内联 SVG 彩色品牌图标
│   ├── bilibili_qr_dialog.py   — 软件内 B 站二维码扫码登录弹窗
│   ├── collection_dialog.py    — 合集/多P/番剧选集弹窗
│   ├── error_widgets.py        — 解析提示横幅、解析失败弹窗与下载失败弹窗
│   ├── parse_progress_banner.py — 带动画进度与“停止解析”按钮的解析进度横幅
│   ├── compact_style.py        — 紧凑间距/尺寸规范与浅色/深色主题辅助
│   ├── login_tab.py            — 多平台扫码登录与 Cookie 状态管理页
│   ├── settings_tab.py         — config.json 配置编辑页（目录、代理、并发数等）
│   ├── about_tab.py            — 版本信息、作者联系方式、机器码与教程链接页
│   ├── authorization_tab.py    — 后台授权状态检查与下载统计上报
│   ├── payment_intro_card.py   — 授权弹窗价值介绍区与更新日志卡片子组件
│   ├── payment_dialog.py       — 试用期到期套餐选择与扫码支付弹窗
│   └── widgets.py              — ProgressPanel 与 DownloadList 基础控件
│
├── payment_kit/                — 客户端支付、UUID 机器码识别、授权与统计工具包
├── 服务端/                     — 独立部署的支付、授权、统计与版本更新服务端
├── tests/                      — unittest 测试套件（接口、图文、合集、诊断、GUI、服务端）
├── cookies/                    — 按平台保存的 Cookie 文件（Netscape 格式，已加入 gitignore）
├── downloads/                  — 媒体下载输出目录（已加入 gitignore）
├── logs/                       — 运行日志目录（已加入 gitignore）
└── config.json                 — 用户本地配置文件（已加入 gitignore，参考 config.example.json）
```

## 新增平台指南

1. 在 `platforms/<平台名>/` 下按职责创建独立模块（如 `platform.py`、`api.py`、`url_parser.py`、`*_parser.py`）。
2. 在 `platform.py` 中继承并实现 `BasePlatform` 抽象接口。
3. 在 `main.py` 中注册新平台，并按需在 `gui/` 中创建对应的专属下载页与品牌图标。
4. Cookie 管理与浏览器登录机制可通过 `BasePlatform` 契约自动复用。

## 核心依赖

- `f2` — 提供 `f2.utils.abogus`，用于抖音 `a_bogus` 签名与浏览器指纹生成
- `playwright` — 用于桌面端扫码登录（优先调用本地 Edge，回退 Chrome）及小红书主页滚动解析
- `undetected_chromedriver` / `selenium` — 仅用于旧版 CLI 入口（`douyin_downloader.py`）
- `PyQt5` + `PyQt-Fluent-Widgets` — QFluentWidgets 桌面界面组件库
- `requests` — 用于接口请求与流式媒体下载

## 核心数据流

1. **登录流程**：`LoginTab` → `browser_login.perform_browser_login(platform)`（或 B 站软件内 `BilibiliQrDialog`）→ 扫码完成 → Cookie 保存至 `cookies/<平台名>_cookies.txt`
2. **解析流程**：`core.url_extractor.extract_urls` → `core.parse_service.run_batch_parse` → `platform.extract_*` / `platform.get_*` → 输出 `VideoInfo` / `CollectionInfo`（失败时输出结构化 `ErrorDiagnosis`）
3. **下载流程**：`DownloadTab._start_download_batch` → 授权校验 → `core.download_runner` 分发至 `core.downloader.download_video` / `download_images` 及 `core.media_postprocess` → 写入 `downloads/` 并通过 Qt 信号实时回报进度

## 关键文件说明

- `config.json` — 用户本地偏好配置（保存目录、代理、并发数等）
- `cookies/<平台名>_cookies.txt` — 各平台持久化登录 Cookie
- 首次运行时，根目录遗留的 `douyin_cookies.txt` 会自动迁移至 `cookies/douyin_cookies.txt`
