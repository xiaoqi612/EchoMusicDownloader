# EchoMusic Downloader

[![GitHub release](https://img.shields.io/github/v/release/xiaoqi612/EchoMusicDownloader?label=%E4%B8%8B%E8%BD%BD&color=13B58A)](https://github.com/xiaoqi612/EchoMusicDownloader/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/xiaoqi612/EchoMusicDownloader/total)](https://github.com/xiaoqi612/EchoMusicDownloader/releases)
[![License](https://img.shields.io/github/license/xiaoqi612/EchoMusicDownloader)](LICENSE)

## 直接下载（免安装）

**[⬇ 点这里下载 v1.0.0 便携版](https://github.com/xiaoqi612/EchoMusicDownloader/releases/latest)**

解压后双击 `EchoMusic下载器.exe` 即可运行 —— 不需要安装 Python，不需要单独下载 FFmpeg，运行环境与音轨工具全部内置。

> 本仓库为公开仓库，无需登录、无需 GitHub 账号即可克隆、下载源码与发行包。

﻿# EchoMusic Downloader

把 EchoMusic 桌面版里能播的歌，按原始音质保存到本地；支持分享链接一键下载与 8 种音效版本。

A GUI + CLI downloader for [EchoMusic](https://github.com/hoowhoami/EchoMusic) shared links. Saves audio at its original bitrate, including vocal/instrumental separation and 6 "magic" arrangement effects.

![界面截图](docs/screenshot.png)

## 为什么需要它

EchoMusic 桌面版（2.3.3-beta.3）的歌曲右键菜单只有：立即播放 / 下一首播放 / 排队候播 / 添加到 / 从歌单删除 / 分享 / 复制信息 —— **没有下载项**。播放是流式的，Chromium 缓存里只留封面和接口响应，没有一首歌的音频。

本项目复刻了该客户端自身使用的音源链路，把「能播放」变成「能保存」。

## 特性

- **分享链接解析** —— 支持整段分享文本、`echomusic://` 协议串、纯 hash
- **8 种音效** —— 原声 / 钢琴 / 人声 / 伴奏 / 骨笛 / 尤克里里 / 唢呐 / DJ
- **原声可选音质** —— 320 kbps 或无损 FLAC
- **音源校验** —— 直链白名单 + 下载后 md5 对账，杜绝下到别的歌
- **图形界面** —— 粘贴即识别，带进度与日志
- **命令行** —— 批量下载、整库导出、可行性探测
- **零第三方依赖** —— 只用 Python 标准库

## 环境要求

| 项目 | 要求 |
| :--- | :--- |
| Python | 3.9 及以上（仅 GUI 用 tkinter，标准库自带） |
| EchoMusic | 需已安装并登录（凭据从它本机数据库读取） |
| FFmpeg | 仅「人声 / 伴奏」需要，放到 `src/` 或加入 PATH |

FFmpeg 可从 [ffmpeg.org](https://ffmpeg.org/download.html) 获取。程序会依次在 `sys._MEIPASS`、程序目录、`bin/`、PATH 中查找 `ffmpeg.exe` 与 `ffprobe.exe`。

## 使用

### 图形界面

```bash
cd src
python gui.py
```

1. 复制别人发来的分享内容，点「粘贴」
2. 选保存位置
3. 点一个音效
4. 点「开始下载」

### 命令行

```bash
cd src

python cli.py "https://hoowhoami.github.io/EchoMusic/share/?target=echomusic%3A%2F%2Fsong%2F..."
python cli.py --clip                       # 从剪贴板读
python cli.py --file links.txt             # 批量，一行一条
python cli.py --effect 伴奏 "链接"           # 指定音效
python cli.py --lossless "链接"             # 原声取无损
python cli.py --dir D:\Music "链接"         # 指定输出目录
python cli.py --all                        # 导出曲库全部可下载歌曲
python cli.py --probe                      # 只探测能不能下
```

### 打包成单文件 exe

```bash
cd src
python -m PyInstaller --onefile --windowed --name "EchoMusic下载器" ^
  --add-binary "ffmpeg.exe;." --add-binary "ffprobe.exe;." ^
  --add-data "../assets/app.ico;." --icon "../assets/app.ico" gui.py
```

## 音效对照

| 界面 | 请求参数 | 产物 |
| :--- | :--- | :--- |
| 原声 | `quality=320` / `quality=flac` | mp3 / flac |
| 钢琴 | `magic_piano` | mp3（192 kbps） |
| 人声 | `magic_acappella` | mkv 双轨 → 抽「人声」轨 mp3 |
| 伴奏 | `magic_acappella` | mkv 双轨 → 抽「伴奏」轨 mp3 |
| 骨笛 | `magic_subwoofer` | mp3 |
| 尤克里里 | `magic_ancient` | mp3 |
| 唢呐 | `magic_surnay` | mp3 |
| DJ | `magic_dj` | mp3 |

`magic_` 前缀不能省，少了服务端会当未知音质返回 `20010`。人声与伴奏其实是同一个双轨 mkv，轨标签写着「伴奏」「人声」，程序读标签决定抽哪一条。

## 工作原理

分享链接解开后是 `echomusic://song/<HASH>?albumId=<ID>&albumAudioId=<ID>`，据此请求两个接口：

| 用途 | 接口 | 关键点 |
| :--- | :--- | :--- |
| 取音频地址 | `GET gateway.kugou.com/v5/url` + `x-router: trackercdn.kugou.com` | `album_audio_id` 要用链接里的 `albumAudioId` |
| 查歌曲信息 | `POST kmr.service.kugou.com/v1/audio/audio` | **必须 `audio_id=0`**，只按 hash 查 |

两个接口对 `albumAudioId` 的处理不同，混用会拿到别的歌或只有 128 kbps 的音源。签名方式：

```
signature = md5(盐 + 按 key 排序的 "k=v" 串 + 盐)
key       = md5(hash + key盐 + appid + mid + userid)
```

参数与盐值取自 EchoMusic 安装目录 `resources/server/` 下的可读资源文件，属协议事实复刻，未复制其源代码。

## 音源校验

早期版本出过事故：下载到的文件是 6:12 的另一首歌，而软件里放的是 4:19。原因是回落通道按陌生 id 返回了不相干音频。现在三道校验：

1. **直链白名单** —— `/v3/<md5>/` 段就是文件自身 md5，只接受命中本曲目 `hash_320 / hash_128 / hash` 的音源
2. **下载后 md5 对账** —— 不符就删掉 `.part`
3. **详情交叉验证** —— 先取 `hash_320`、`timelength` 作参照

## 目录结构

```
├─ src/
│  ├─ core.py      接口、签名、下载、音轨提取
│  ├─ gui.py       tkinter 图形界面
│  └─ cli.py       命令行入口
├─ assets/
│  └─ app.ico      窗口图标
├─ docs/
│  └─ screenshot.png
├─ DISCLAIMER.txt  免责声明全文
├─ LICENSE         GPL-3.0
└─ NOTICE.md       第三方组件声明
```

## 免责声明

> **本项目仅供学习使用，请尊重版权，请勿利用此项目从事商业行为及非法用途！**
>
> 使用本项目的过程中可能会产生版权数据。对于这些版权数据，本项目不拥有它们的所有权。为了避免侵权，**使用者务必在 24 小时内清除**使用本项目的过程中所产生的版权数据。
>
> 由于使用本项目产生的，包括由于本协议或由于使用或无法使用本项目而引起的任何性质的任何直接、间接、特殊、偶然或结果性损害（包括但不限于因商誉损失、停工、计算机故障或故障引起的损害赔偿，或任何及所有其他商业损害或损失）由使用者负责。
>
> 禁止在违反当地法律法规的情况下使用本项目。对于使用者在明知或不知当地法律法规不允许的情况下使用本项目所造成的任何违法违规行为，由使用者承担，本项目不承担由此造成的任何直接、间接、特殊、偶然或结果性责任。
>
> **音乐平台不易，请尊重版权，支持正版。**
>
> 本项目仅用于对技术可行性的探索及研究，不接受任何商业（包括但不限于广告等）合作及捐赠。
>
> 如果官方音乐平台觉得本项目不妥，可联系本项目开发者更改或移除。

- 本项目**不提供任何音源**，不内置曲库、不托管内容、不设服务器
- 音频地址按你本机已登录账号的既有权限获取，**不绕过任何付费、订阅或会员校验**
- 本项目与酷狗音乐、EchoMusic 官方均无隶属或合作关系

程序首次启动时会弹出上述声明，勾选「以后不再提示」后记住选择（记录在 `%APPDATA%\EchoMusicDownloader\config.json`），条款版本更新后会重新提示。

完整条款见 [DISCLAIMER.txt](DISCLAIMER.txt)。

## 许可证

[GPL-3.0](LICENSE)。程序图标与通信协议参数参考自 [EchoMusic](https://github.com/hoowhoami/EchoMusic)（GPL-3.0）。

第三方组件见 [NOTICE.md](NOTICE.md)。
