# 第三方组件声明

本项目自身代码以 GPL-3.0 发布。以下第三方成果被引用、打包或作为技术参考，
其权利归各自权利人所有。

## 运行时依赖

| 组件 | 用途 | 许可证 | 来源 |
| :--- | :--- | :--- | :--- |
| Python 标准库 | 网络请求、sqlite 读取、图形界面、哈希校验 | PSF License | https://www.python.org/ |
| FFmpeg / ffprobe | 分离容器文件中的独立音轨（仅人声/伴奏功能） | LGPL-2.1-or-later 或 GPL-2.0-or-later，取决于构建配置 | https://ffmpeg.org/ |

本项目**不附带** FFmpeg 二进制文件。使用者需自行获取，并遵守其许可证条款。
自行打包发布可执行文件时，须随附 FFmpeg 的许可证声明与源码获取方式。

## 技术参考与素材

| 组件 | 用途 | 许可证 | 来源 |
| :--- | :--- | :--- | :--- |
| EchoMusic | 通信协议参数、签名算法的技术参考；`assets/app.ico` 图标来源 | GPL-3.0 | https://github.com/hoowhoami/EchoMusic |
| PyInstaller | 打包为独立可执行文件（可选） | GPL-2.0-or-later，附 bootloader 例外 | https://pyinstaller.org/ |

EchoMusic 的界面资源与协议参数使本项目成为其衍生作品，故本项目整体以
GPL-3.0 发布。EchoMusic 中 `resources/server/util/apicache.js` 等文件注明
源自 [Binaryify/NeteaseCloudMusicApi](https://github.com/Binaryify/NeteaseCloudMusicApi)，
本项目未使用该部分代码。

## 未使用的组件

本项目不依赖任何第三方 Python 包，未使用 requests、pydub、Pillow、numpy 等
常见库，全部功能由标准库实现。

## 商标

"酷狗"、"EchoMusic" 等名称与标识归其各自权利人所有。本项目名称中的
EchoMusic 仅用于说明技术来源与兼容目标，不表示任何官方关联、赞助或认可。
