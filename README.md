# UCAS Course Sign in Local

UCAS 课程查询、直接签到与动态二维码生成工具。程序作为单个本地可执行文件运行，自动打开浏览器；不需要安装 Python、Node.js 或 npm。

项目源码：[SparkBubble/ucas-course-sign-in-local](https://github.com/SparkBubble/ucas-course-sign-in-local)

> [!CAUTION]
> 本项目仅供学习与技术交流。请遵守学校规定，不要将其用于代签、商业用途或其他违规行为。

![桌面端界面](doc/img/local-desktop.png)

## 功能

- 使用学号、密码和日期查询课程
- 选择课程后每 5 秒刷新签到二维码
- 在课程允许的时间范围内直接签到
- 使用课程 ID 或 UUID 手动生成签到码
- 下载二维码 SVG 或复制签到链接
- 只在 `127.0.0.1` 上提供服务，凭据不写入文件或日志

## 下载与运行

从 [GitHub Releases](https://github.com/SparkBubble/ucas-course-sign-in-local/releases) 下载对应文件：

| 系统 | Release 文件 |
| --- | --- |
| Linux x86-64 | `ucas-sign-in-linux-x86_64` |
| Windows x86-64 | `ucas-sign-in-windows-x86_64.exe` |
| macOS Apple Silicon | `ucas-sign-in-macos-arm64` |

Linux 和 macOS 首次运行前需要赋予执行权限：

```bash
chmod +x ./ucas-sign-in-*
./ucas-sign-in-*
```

Windows 可直接双击 `.exe`。程序会选择一个空闲的本机端口并打开浏览器；使用页面右上角的电源按钮即可退出程序。从终端启动时，也可以关闭终端窗口或按 `Ctrl+C` 停止。

macOS 若阻止首次启动，请在“系统设置 > 隐私与安全性”中确认允许运行。项目目前不提供代码签名。

## 从源码运行

要求 Python 3.10 或更高版本：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python launcher.py
```

Windows 激活环境使用 `.venv\Scripts\activate`。固定端口或不自动打开浏览器：

```bash
python launcher.py --port 8765 --no-browser
```

## 测试与打包

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
python scripts/build_local.py
```

PyInstaller 只能为当前操作系统生成原生程序，因此仓库使用 GitHub Actions 分别在 Linux、Windows 和 macOS runner 上构建。推送形如 `v1.0.0` 的标签后，工作流会在全部测试和构建成功后创建 Release，并上传三个可执行文件：

```bash
git tag v1.0.0
git push origin v1.0.0
```

也可以在 Actions 页面手动运行工作流，仅生成可下载的 workflow artifacts，不创建 Release。

## 为什么仍有本地服务

浏览器不能可靠地设置 UCAS App 接口需要的 `User-Agent` 和 `sessionId` 请求头，并会受到跨域策略限制。Python 程序因此同时承担静态页面服务和 UCAS 请求转发：

```text
浏览器（原生 HTML/CSS/JS）
        │ 仅访问 127.0.0.1
        ▼
Python 本地服务
        │ HTTPS 请求
        ▼
UCAS iClass 接口
```

它不是需要部署或长期维护的远程后端。网页、二维码生成和接口代理都已打包进同一个可执行文件。

## 项目结构

```text
.
├── launcher.py                 # 启动本地服务并打开浏览器
├── local_app/
│   ├── qr.py                   # 服务端二维码 SVG 生成
│   ├── server.py               # 静态资源与本地 API
│   └── ucas_client.py          # UCAS 登录、课程、签到和时间请求
├── static/                     # 不依赖 Node.js 的浏览器前端
├── scripts/build_local.py      # PyInstaller 打包入口
├── tests/                      # Python 单元与集成测试
└── .github/workflows/release.yml
```

## 安全说明

- 服务仅绑定回环地址，并校验 Host 与 POST 请求来源。
- 学号、密码和 UCAS 会话仅在请求期间保存在内存中。
- 浏览器安全策略禁止第三方脚本和跨来源请求。
- 本项目无法保证第三方 UCAS 接口持续可用，请勿提交包含真实凭据或课程数据的 Issue。

完整报告方式见 [SECURITY.md](SECURITY.md)。

## 来源与许可证

本项目是 [lccipher/UCAS-Course-Sign-in](https://github.com/lccipher/UCAS-Course-Sign-in) 的修改版本，于 2026 年 9 月将 Next.js/Node.js 架构改写为可本地打包的 Python 应用，并保留原仓库 Git 历史。

项目继续按 [GNU Affero General Public License v3.0](LICENSE) 发布。你可以依照该许可证使用、修改和再发布，但本软件不提供任何担保。`qrcodegen` 的 MIT 许可证声明见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。

贡献约定见 [CONTRIBUTING.md](CONTRIBUTING.md)。
