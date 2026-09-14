# Security policy

## Reporting

请不要在公开 Issue 中提交真实学号、密码、`sessionId`、课程 UUID 或其他个人信息。发现安全问题时，请使用 GitHub 仓库的 Private vulnerability reporting 功能联系维护者。

## Scope

本程序仅监听 `127.0.0.1`，拒绝非本机 Host 和跨来源 POST 请求。凭据只用于当前 UCAS 请求，不写入磁盘和应用日志。

维护者仅支持最新发布版本。UCAS 上游接口或认证方式发生变化不属于本地服务漏洞，但欢迎提交不包含个人数据的兼容性报告。
