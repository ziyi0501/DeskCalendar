# 从源码打包

本项目用 [PyInstaller](https://pyinstaller.org/) 打包成**单文件 exe**（`--onefile`），双击即用、无需安装。

## 1. 装依赖

需要 Python 3.10+（开发时为 3.13）、Windows：

```bash
pip install pyinstaller pillow pystray pywin32 caldav icalendar \
            recurring_ical_events lxml requests urllib3 charset_normalizer \
            dateutil tzdata lunardate
```

## 2. 直接运行源码（不打包）

```bash
python src/desk_calendar.py                # 启动
python src/desk_calendar.py --selftest     # 自检，不弹窗，结果写 %APPDATA%\DeskCalendar\selftest_result.json
python src/desk_calendar.py --writetest    # 实测云端是否接受写入（会创建一条可删除的测试日程）
```

## 3. 打单文件 exe

在仓库根目录执行：

```bash
pyinstaller --noconfirm --distpath ./dist --workpath ./work build/DeskCalendar-onefile.spec
```

产物：`dist/DeskCalendar.exe`，改名为 `DeskCalendar-v1.0-win64.exe` 即可分发（GitHub Release 附件名会自动剥掉中文，故用英文名）。

`build/DeskCalendar-onefile.spec` 里：
- 用 `collect_all` 收齐 `caldav`、`icalendar`、`lxml`、`PIL` 等子模块（漏 `caldav.davclient` 会导致云端连接失败，这是踩过的坑）；
- `EXE(...)` 直接包含 `a.binaries` / `a.datas` 且没有 `COLLECT`，这就是单文件的关键；
- `console=False`，窗口程序；图标 `assets/icon.ico`。

## 4. 绿色版行为

- 配置、缓存、日程、备份全部写在 `%APPDATA%\DeskCalendar\`（`config.json`、`cache.json`、`日程.ics`、`backups\`），**不往 exe 所在目录写数据**（`--selftest` 会在 exe 同目录生成一张 `preview.png` 预览图，仅此一个例外）。
- 唯一写系统的地方是**用户主动勾选「开机自启动」**时，创建启动文件夹快捷方式；不勾选则完全零写入。
- 卸载 = 删除 exe；如需连配置一起清除，手动删 `%APPDATA%\DeskCalendar\`。

## 5. 可能被杀软误报

PyInstaller 单文件 exe 会被部分杀软/Defender 误判，这是打包方式的常见误报。可添加信任，或直接用源码运行。
