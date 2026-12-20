# 桌面日程 · DeskCalendar

> 贴在 Windows 桌面上的透明日历面板：**在电脑上直接新建、编辑、删除日程，并与手机小米日历真正双向同步**。
> 免安装单文件 exe，双击即用，没有 setup、不写注册表（除非你主动勾选开机自启）。

![license](https://img.shields.io/badge/license-GPL--3.0-blue)
![platform](https://img.shields.io/badge/platform-Windows%2010%2F11-0078D6)
![python](https://img.shields.io/badge/python-3.13-3776AB)
![caldav](https://img.shields.io/badge/sync-CalDAV%2FiCalendar-green)

![主界面](docs/screenshots/main.png)

---

## ⭐ 为什么这个项目难得：真正双向编辑

**一句话**：绝大多数「手机日历显示到电脑」的方案是**只读订阅**，而这个项目做到的是**两端都是可写的对等客户端** —— 电脑上改，手机同步到；手机上改，电脑也同步到。

### 实测环境

| 项目 | 实测结果 |
| --- | --- |
| 手机 | **Xiaomi 17 T**，系统自带「小米日历」，已验证成功 |
| 云端 | [Framagenda](https://framagenda.org/apps/calendar/dayGridMonth/now)（Framasoft 托管的 Nextcloud，提供可写 CalDAV） |
| 电脑 | Windows，本项目单文件 exe |
| 双向编辑 | ✅ 新建 / 修改 / 删除，两端均可发起 |
| 验证时间 | 2026-12 |

### 难得在哪

| 常见做法 | 为什么做不到双向编辑 |
| --- | --- |
| **飞书日历 CalDAV** | 官方 CalDAV 实测 `Allow: GET, HEAD, OPTIONS, PROPFIND, REPORT`、权限只有 `<read/>`，`PUT` 返回 **409 Conflict** —— 官方只读 |
| **`.ics` 订阅链接** | iCalendar 订阅是单向拉取，电脑端只能看，不能写回 |
| **小米日历官方 PC 端** | 不存在官方桌面客户端，也没有开放写入 API |
| **各类桌面透明日历挂件** | 绝大多数是只读展示层，没有编辑与回写链路 |

也就是说：**「国产手机日历 + 免费可写 CalDAV + 桌面透明可编辑面板」这条链路，是绕开上述四个限制之后才跑通的**，不是把某个现成软件改个名字。

### 架构：两端对等，云端是中间人

```mermaid
flowchart LR
    A["桌面日程<br/>（Windows 透明面板）"] <-->|"CalDAV PUT / REPORT"| B[("Framagenda<br/>Nextcloud CalDAV 云端")]
    B <-->|"手机系统 CalDAV 同步"| C["小米日历<br/>（Xiaomi 17 T）"]
    A -.->|"写前备份 + 镜像"| D["本地 日程.ics"]
    D -.->|"可指向坚果云同步文件夹"| E["坚果云（可选）"]

    classDef pc fill:#32417A,stroke:#563E68,color:#fff;
    classDef cloud fill:#4D715E,stroke:#365B4E,color:#fff;
    classDef phone fill:#A80E29,stroke:#BF3147,color:#fff;
    class A pc; class B cloud; class C phone;
```

**桌面程序与小米日历互不直连**，Framagenda 云端是唯一的中间人：
- 桌面端每次新建 / 修改 / 删除：**先写本地 `日程.ics`（写前自动备份）→ 再上传云端**；
- 手机端改完 → 云端 → 桌面端下次刷新拉取，并覆盖回本地镜像，保证两端一致；
- 电脑不装手机助手、不需要 USB 调试、不依赖手机常驻联网。

### 单向订阅 vs 双向编辑

| 能力 | `.ics` 单向订阅 | 本项目 |
| --- | --- | --- |
| 电脑看手机日程 | ✅ | ✅ |
| 电脑新建日程 → 手机收到 | ❌ | ✅ |
| 手机改日程 → 电脑更新 | ✅（拉订阅） | ✅（且可继续编辑） |
| 电脑删除 → 云端删除 | ❌ | ✅（有二次确认） |
| 位置 / 备注 / 多提醒 | 通常丢失 | ✅ `LOCATION` / `DESCRIPTION` / 多个 `VALARM` 完整读写 |

### 实测同步节奏

| 方向 | 实测延迟 |
| --- | --- |
| Framagenda 网页端改 → 小米日历 | 约 **2~3 分钟** |
| 小米日历改 → Framagenda 云端 | 约 **12 分钟** |

> 桌面面板刷新间隔是本机定时器（30 秒起）；**手机端同步节奏由手机系统决定，本程序不控制也不加速**。

### 关于其他品牌手机

理论上任何支持 **CalDAV 账号**（系统自带，或通过 [DAVx⁵](https://www.davx5.com/) 添加）的 Android 手机都能接入同一套云端日历，链路本身与手机品牌无关。**但本项目只在 Xiaomi 17 T 上实测通过**，不为其他品牌打包票；欢迎在 Issues 里补充你的机型与实测结果。

---

## 快速开始（3 步）

**1. 下载并双击**

去 [Releases](../../releases) 下载 `DeskCalendar-v1.0-win64.exe`，双击即用。没有安装向导、不解压、不写注册表。

> 发布附件用英文文件名，是因为 GitHub Release 会自动剥掉附件名里的中文；下载后重命名成任何你喜欢的名字都不影响运行。

> ⚠️ PyInstaller 打包的单文件 exe 可能被 Windows Defender / 第三方杀软误报。这是打包方式的常见误判，添加信任即可；不放心的可自行从源码打包（见下方「从源码运行」）。

**2. 填 CalDAV 账号（设置 → CalDAV 账号）**

| 字段 | 填什么 |
| --- | --- |
| 服务器地址 | `https://framagenda.org/remote.php/dav` |
| 用户名 | 你的 Framagenda 用户名 |
| CalDAV 密码 | Framagenda 的**应用专用密码**（不是网页登录密码） |

三项留空 = 本地 `.ics` 模式，日程只读写本机的 `日程.ics`，照样能新建编辑。填入后自动切到云端。

**3. 手机端接入同一个云端日历**

小米日历中添加 CalDAV 账号（服务器 / 用户名 / 应用密码同上），或用 DAVx⁵ 作为兜底；详细步骤见 [使用说明](docs/使用说明.md)。

完成后：桌面「＋ 新建」一条日程 → 等 2~3 分钟看手机；手机改一条 → 等约 12 分钟看桌面。

---

## 功能一览

| 类别 | 能力 |
| --- | --- |
| **数据** | 云端 CalDAV（RFC 4791）/ 本地 `.ics`（RFC 5545）二选一；写前 `.ics` 自动备份；删除二次确认；本地镜像可指向坚果云同步文件夹 |
| **日程字段** | 标题 `SUMMARY`、起止 `DTSTART`/`DTEND`、全天、位置 `LOCATION`、备注 `DESCRIPTION`、**提前提醒可多选**（多个标准 `VALARM`）、Windows 系统通知 |
| **视图** | 月历（农历与阳历并排、只显示本月）、周历 / 日历（0:00–23:00 完整）、年历、列表（只显示今天及未来）；切视图自动套 1:1 / 16:9 / 9:16 默认比例 |
| **窗口** | 仅桌面透明图层（唯一模式）；**Win+D 之后仍留在桌面**；四边四角拖拽拉伸；Ctrl+滚轮等比缩放；三滑块不透明度（底色 / 日程条 / 文字，0~100%）；鼠标穿透；底色透明；显示窗格开关 |
| **外观** | 3 个颜色角色 + 30 色块；6 套色卡一键套用（文字恒白）；中文 4 种 / 英文 2 种字体；字号 0~100% 标尺（50% = 3 档标准档）；内容密度 0~100% 标尺（50% = 标准档） |
| **渲染** | 所有内容一次画进**单张 RGBA 图**（`UpdateLayeredWindow` 每像素 alpha），文字统一纯白、最后绘制永远在最顶层；没有第二层文字、黑边或重影 |
| **其它** | 托盘右键菜单、开机自启动、5 视图快捷键、帮助说明页、命令行自检 |

![Win+D 后仍在桌面](docs/screenshots/wind.png)
![设置窗](docs/screenshots/settings-theme.png)

完整说明见 **[docs/使用说明.md](docs/使用说明.md)**（程序内「帮助说明」七节全文 + 首次运行 + 手机端接入 + FAQ），原理见 **[docs/双向同步原理.md](docs/双向同步原理.md)**。

---

## 数据与隐私

- CalDAV 服务器地址 / 用户名 / 密码**只保存在本机** `%APPDATA%\DeskCalendar\config.json`，**不会上传到任何第三方**（除你自己填写的那个 CalDAV 服务器）。
- 日程数据、缓存、配置都存在 `%APPDATA%\DeskCalendar\`：`config.json`、`cache.json`、`日程.ics`、`backups\`；**改设置不会清除这些数据**。
- 每次写操作前自动把 `.ics` 快照备份到 `backups\`，删除日程前二次确认，避免误删。
- 程序不联网做统计、不埋点、不上传崩溃报告；唯一的外部网络请求是你配置的 CalDAV 服务器。
- 本仓库**不含任何真实账号或密码**，所有示例都是占位符。

---

## 常见问题

| 问题 | 说明 |
| --- | --- |
| 按 Win+D 显示桌面后窗格没了 | 已修复：程序识别「显示桌面」状态并临时提层压过壁纸层，300ms 巡检维持；再按一次 Win+D 立即回到仅桌面，平时绝不置顶 |
| 杀软报毒 / 拦截 exe | PyInstaller 单文件常见误报，添加信任；或从源码自行打包 |
| 状态栏 `连接失败：ProxyError` | 本机代理 / 网络到 Framagenda 不通；程序会用缓存继续显示，可在设置里清空用户名密码切回本地 `.ics` 继续编辑 |
| 手机改了没立刻同步 | 手机端节奏由系统决定（实测约 12 分钟到云端），桌面刷新间隔 30 秒起，程序不控制手机 |
| 窗口关不掉 / 点不到 × | 已修复：拉伸手柄只在最外缘命中，不覆盖标题栏按钮 |
| 想换配色 / 字体 / 字号 | 设置窗「配色主题」「不透明度与内容密度」两页，详见使用说明 |

---

## 目录结构

```
DeskCalendar/
├── README.md                 本文件
├── LICENSE                   GPL-3.0 全文
├── CHANGELOG.md
├── CONTRIBUTING.md
├── assets/icon.ico           程序图标
├── build/
│   ├── DeskCalendar-onefile.spec   PyInstaller 单文件打包配置
│   └── README.md              从源码打包说明
├── src/desk_calendar.py      完整源码（账号密码均为占位符）
└── docs/
    ├── 使用说明.md            帮助说明全文 + 首次运行 + 手机接入 + FAQ
    ├── 双向同步原理.md        CalDAV / iCalendar 三层关系与写流程
    ├── wechat-pay.png        支持作者的微信收款码
    └── screenshots/          效果截图
```

## 从源码运行 / 打包

```bash
pip install pyinstaller pillow pystray pywin32 caldav icalendar recurring_ical_events lxml requests lunardate tzdata
python src/desk_calendar.py --selftest     # 自检，不弹窗
python src/desk_calendar.py               # 直接运行
pyinstaller --noconfirm build/DeskCalendar-onefile.spec
```

详见 [build/README.md](build/README.md)。命令行还支持 `--writetest`（实测云端是否接受写入）、`--autostart-on` / `--autostart-off`。

---

## 支持作者

这个项目是个人利用业余时间从零做出来的：从「小米日历怎么在电脑上双向编辑」这个问题开始，试过飞书、`.ics` 订阅、各种桌面挂件，最后跑通 Framagenda + CalDAV 这条链路，再一路迭代出透明渲染、五种视图、多提醒、Win+D 保活等细节。

如果它帮到了你，欢迎**微信扫码支持一下**，也欢迎点个 Star ⭐ 让更多人搜得到。

<img src="docs/wechat-pay.png" width="280" alt="微信收款码" />

> Star 和 Issue 也是很好的支持：[[Issues](../../issues)] · [[Releases](../../releases)]

---

## 许可证与声明

- 本项目采用 **GPL-3.0**（[LICENSE](LICENSE)）。你可以自由使用、修改、分发；**只要分发基于本项目的软件，就必须同样以 GPL-3.0 开源并保留署名**。
- GPL 强调的是「自由而非价格免费」：允许商用与收费，但不允许把它变成闭源的私有资产。
- `Copyright (c) 2026 ziyi0501`，**首次公开发布于 2026-12-20**（本仓库首次公开提交与首个 Release）。
- Framagenda、小米日历、DAVx⁵、坚果云、飞书均为各自所有者的产品/服务，本项目与之**无隶属或合作关系**，仅为协议层面的兼容使用。
- 软件按「现状」提供，不附带任何担保；使用前请自行备份日程数据。
