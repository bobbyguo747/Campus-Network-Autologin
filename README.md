# Campus-Network-Autologin

Windows 登录后自动认证兰州大学校园网。仅在连接到 `LZU` 或 `iLZU` 时尝试认证，已联网就退出，不常驻后台。

## 安装

1. 安装 Windows 版 Python 3（含 pip 和 `pythonw.exe`），将项目解压到固定目录。
2. 复制 `config.example.json` 为同目录的 `config.json`。填写 `username` 和 `password`。选择 `@eLearning` 时将 `domain` 设为 `"@study"`，选择 `@lzu.edu.cn` 时保留 `""`。
3. 首次安装请先联网，双击 `install.bat`。脚本会检查并按需安装 Playwright 和 Chromium，然后注册当前用户的计划任务。

`config.json` 含明文密码，仅保存在本机。升级时请保留此文件。如果账号仍写在旧脚本中，请先将其迁移到此文件。更新后重新运行 `install.bat` 即可取消原任务的 15 秒延迟。

## 使用

请让 Windows 自动连接校园 Wi-Fi。登录 Windows 后，脚本立即静默运行一次。若 Wi-Fi 尚未连接，会再等待约 45 秒。可在任务计划程序中手动运行 `LZU_AutoLogin` 测试。

运行日志写入 `login_lzu.log`，达到 256 KiB 后下次启动时轮换，保留一份备份。运行 `uninstall.bat` 可移除任务，本地配置需自行删除。

## 更新日志

### 2026-12-29

- 修复默认打开“统一认证”时无法切换到“账号认证”的问题。
- 登录 Windows 后立即启动，优先查询校园网状态，避免重复提交和误报成功。

### 2026-12-20

- 修复 Python 路径和电池供电导致的自启失败，支持静默登录。
- 优化联网检测和认证表单处理，增加日志自动轮换。
- 账号密码改用独立的本地配置文件。
