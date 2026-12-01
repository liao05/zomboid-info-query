# 僵毁信息查询

[简体中文](README.md) | [English](README.en.md)

一个使用 Tkinter、SQLite 和 Python 的 Project Zomboid 本地只读查询工具。选择游戏根目录后，它读取原版脚本，并按需发现同一 Steam 库的创意工坊 MOD 与当前 Windows 用户的本地 MOD，提供配方、物品用途和种植信息查询。

项目与游戏官方无隶属关系。工具不启动游戏、不连接游戏进程、不修改游戏、MOD 或存档，也不下载任何内容。

## 下载并使用 Windows 压缩包

1. 打开 [Releases 最新版本](https://github.com/liao05/zomboid-info-query-public/releases/latest)，下载 ZIP 和对应的 `.sha256` 校验文件。
2. （可选）用 SHA-256 校验文件验证 ZIP 完整性，然后将 ZIP 完整解压到普通文件夹；必须保留 EXE 旁的 `_internal` 文件夹。
3. 双击 `僵毁信息查询.exe`。
4. 首次使用时选择 `ProjectZomboid` 游戏根目录，保持“自动查找常用 MOD 目录”选中。
5. 点击“保存并自动扫描”，完成后即可查询。

游戏目录应包含 `media/scripts`。自动发现只检查游戏所在 Steam 库的 `steamapps/workshop/content/108600` 和当前用户的 `Zomboid/mods`，不会遍历其他磁盘。其他 Steam 库或自定义目录可以在设置中添加。数据、设置和日志保存在 `%LOCALAPPDATA%\ZomboidInfoQuery`。

发行包面向 Windows 10/11 64 位，免安装且自带 Python 运行环境。发行包未签名；发布时会同时提供 ZIP 的 SHA-256 校验文件。首次扫描耗时取决于本机游戏和 MOD 文件数量。

完整操作步骤见[操作手册](docs/操作手册.md)，离线 HTML 版本可由构建脚本生成。

## 功能范围

- 配方查询：制作方式、材料用途、工具用途、制作站和全部内容。
- 结果展示：中文名称、英文名称/ID、来源三列；窄窗口支持横向滚动，详情区独立纵向滚动。
- 种植指南：月份、生长周期、水分、药用作用、病虫害处理和可确认的用途。
- 来源管理：原版、自动发现的 MOD 和手动补充目录；重叠目录中的同一 `media` 目录去重。
- 保守解析：只静态读取脚本和翻译，不执行 MOD Lua；动态运行时条件可能无法完全还原。
- 本地缓存：扫描结果写入用户数据目录，SQLite 导入使用事务和 WAL，更新失败时保留旧结果。

工具收录扫描范围内已经下载到本机的 MOD，包括尚未启用的 MOD；它不读取服务器或存档的完整启用顺序。缺失翻译会保留英文或 ID，并标记工具补译来源，不冒充官方名称。

## 从源码运行

需要带 Tkinter 的 Windows Python 3.12：

```text
py -3 desktop_entry.py
```

也可以双击 `start_recipe_tool.bat`。源码运行时数据默认保存在项目目录的 `data/`、日志在 `logs/`、设置在 `settings.json`；这些本地运行文件已被 Git 忽略。

## 构建 Windows 包

在 Windows x64 Python 中创建独立构建环境：

```text
py -3 -m venv tools/packaging-venv
tools\packaging-venv\Scripts\python.exe -m pip install -r packaging/requirements-build.txt
tools\packaging-venv\Scripts\python.exe scripts/build_windows.py
tools\packaging-venv\Scripts\python.exe scripts/test_windows_package.py
```

构建脚本会生成离线手册、文件夹发行包、ZIP、SHA-256 校验文件、构建清单和运行时许可文本。构建需要 Windows x64；源码单元测试不要求本机拥有游戏缓存。

## 验证

公开源码的默认测试使用仓库内人工样本，可在带 Python 3.12 的环境运行：

```text
python scripts/test_recipe_parser.py
python scripts/test_requirements.py
python scripts/test_item_names.py
python scripts/test_herbal_effects.py
python scripts/test_farming_index.py
python scripts/test_desktop_store.py
python scripts/test_recipe_context.py
python scripts/test_supplemental_translations.py
python scripts/test_launcher.py
```

`test_local_sources.py` 和 `test_desktop_ui.py` 需要可用的 Tk 图形会话；它们使用临时目录和人工样本，不读取开发者游戏缓存。安装了本地游戏时，可额外运行 `python scripts/test_farming_index.py --game PATH` 做只读集成检查。Windows 包测试必须在先完成构建后运行。分层验证说明见[开发与验证](docs/开发与验证.md)。

## 许可证与第三方内容

本项目自行编写的源码、文档、人工样本、名称补译和图标按 [MIT License](LICENSE) 发布。游戏、MOD、商标和本机输入内容归各自权利人所有，不因本项目采用 MIT 而转授权。Python、Tcl/Tk、SQLite、PyInstaller、Markdown 等组件的许可说明见[资源与第三方许可](THIRD_PARTY_NOTICES.md)。
