# 第三方组件与替换说明

蹲货助手的原创部分采用 MIT。第三方组件保留各自版权及许可。安装目录的 notices 中提供许可证文本，具体组件版本见 requirements.txt 和构建环境。

| 组件 | 许可与来源 |
| --- | --- |
| Python 3.12 | PSF 及随附许可，见 [CPython](https://github.com/python/cpython/tree/3.12) |
| Qt、PySide6 Essentials、Shiboken6 6.12.1 | 使用 LGPL v3 版本，见 [Qt 源码归档](https://download.qt.io/archive/qt/6.12/6.12.1/single/) 和 [Qt for Python 源码](https://code.qt.io/cgit/pyside/pyside-setup.git/?h=v6.12.1) |
| Playwright 及其驱动 | [Apache 2.0](https://github.com/microsoft/playwright-python)，驱动内含 Node.js 与其他组件，详见随附 LICENSE、NOTICE 和 ThirdPartyNotices |
| pywin32 | [项目各模块许可](https://github.com/mhammond/pywin32)，包含 Mark Hammond 等作者的声明 |
| greenlet | [greenlet](https://github.com/python-greenlet/greenlet) 的 MIT/PSF 条款 |
| PyInstaller | [GPL 及引导程序分发例外](https://github.com/pyinstaller/pyinstaller/blob/develop/COPYING.txt) |

Qt 组件以动态库形式放在 _internal 中，未修改其源码。用户可以为调试修改后的 LGPL 库进行必要的逆向工程，并在退出程序后用接口兼容的自编译版本替换相应 DLL 或 pyd。请备份原文件，保持相同的目录结构和 x64 架构。Edge 和 Chrome 由用户单独安装。

本清单用于说明主要组件，不替代各组件的完整分发条款。
