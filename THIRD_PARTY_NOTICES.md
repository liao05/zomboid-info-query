# 资源与第三方许可

本项目自行编写的 Python/JavaScript 源码、文档、测试样本、名称补译和图标按 [MIT License](LICENSE) 发布。MIT 的版权声明覆盖本项目的贡献；游戏、MOD 及第三方组件各自的权利和许可仍由其权利人保留。

| 内容 | 来源与适用范围 |
| --- | --- |
| 程序与文档 | 本项目自行编写，采用 MIT。 |
| `assets/recipe_mascot.ico` | 由本项目的 `scripts/create_mascot_icon.py` 用几何绘图生成；图标与绘图代码均采用 MIT。重新生成图标时需要 Pillow，运行程序不需要 Pillow。 |
| `data/translations/*.json` | 本项目维护的名称补译、ID 恢复词表及校对标记。英文名称和 ID 用来与本地安装内容匹配；补译不等于官方翻译，不授予对游戏、MOD、商标或名称的额外权利。程序优先使用使用者本机的原有翻译，保留工具补译来源标记。 |
| 人工测试数据 | 项目内为验证解析行为而编写的最小脚本与演示数据，采用 MIT。未包含游戏 JAR、完整原版/MOD 脚本或扫描缓存。 |

Project Zomboid 及其游戏内容归 The Indie Stone 和相应权利人所有，MOD 内容归各自作者所有。本工具为独立的社区项目，与游戏官方无隶属关系。使用者选择目录后，程序只在本地读取已安装内容；这些输入及生成的本地查询库不属于本项目的 MIT 授权范围。

Windows 包包含以下运行组件及各自许可证，构建脚本将可取得的许可文本收集到发行包的 `licenses/`：

- Python：PSF License 及其附带的许可文本，见 <https://docs.python.org/3/license.html>。
- Tcl/Tk：各自的宽松许可证，见 <https://www.tcl.tk/software/tcltk/license.html>。
- SQLite：公共领域；Python SQLite 扩展随 Python 分发，见 <https://sqlite.org/copyright.html>。
- PyInstaller 引导与分发组件：GPL 及其打包程序分发例外，见 <https://pyinstaller.org/en/stable/license.html>。

PyInstaller、Markdown 及构建依赖仅用于构建。Markdown 使用 BSD 许可证；需要重新生成图标时使用的 Pillow 采用 HPND 许可证。它们的许可证与本项目 MIT 协议分别适用。贡献者更新依赖或新增资源时，应同时更新本说明和发行包许可收集逻辑。
