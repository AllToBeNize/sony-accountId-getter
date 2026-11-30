# PSN Account ID Helper

一个只用索尼官方登录页，换取 **PSN Account ID**（数字 + Base64）的小工具。
用于 PS5 串流客户端（Veyra / chiaki-ng / PSPlay）配对时填写。

- 不需要第三方查询网站
- 不需要 NPSSO / Cookie
- 密码只在索尼登录页输入，脚本看不到
- 只依赖 Python 3 标准库，无需 pip 安装

## 用法

1. 装 Python 3（安装时勾选 `Add python.exe to PATH`）。
2. 双击 `psn-id.cmd`。
3. 弹出的浏览器窗口里登录你的 PSN 账号。
4. 登录成功后脚本自动抓取跳转码并输出：

```
numeric Account ID : 1234567890123456789
base64  Account ID : AbCdEfGhIjK=
```

结果同时写入当前目录的 `psn-account-id.txt`。

> Veyra / chiaki-ng 填 Base64 那串；PSPlay 填数字那串。
> **必须使用 PS5 上当前登录的那个 PSN 账号**，否则配对会报 `CE-110032-7`。

## 文件

| 文件 | 说明 |
|---|---|
| `psn-id.cmd` | 双击入口，自动找 Python 并调用一键版 |
| `psn-id-auto.py` | 一键版：用**系统默认浏览器**（Chromium 系）开独立配置窗口，通过 DevTools 抓跳转 URL |
| `psn-id-history.py` | 不启动浏览器，轮询 Edge/Chrome 历史库抓 `?code=`（适合浏览器已开着的情况） |
| `psn-id.py` | 最早版本：手动打开链接，脚本盯剪贴板 |

一键版不再写死浏览器路径：先读注册表 `UrlAssociations\...\UserChoice` 拿系统默认浏览器，是 Chromium 系（Edge / Chrome / Brave / Vivaldi）就直接用；否则依次查 `App Paths` 和常见安装位置，再不行就走手动模式。

如果一键版失败（比如浏览器拒绝远程调试），用：

```
python psn-id-history.py --no-open
```

然后手动在浏览器里打开它打印的链接，登录后脚本会自动从历史记录里抓取。

## 环境自检

首次运行 `psn-id.cmd` 会先执行 `check_env.py`：

| 检查项 | 失败时 |
|---|---|
| Python ≥ 3.8 | FAIL，中止 |
| `urllib` / `sqlite3` / `base64` | FAIL，中止 |
| `tkinter` | WARN，仅影响剪贴板兜底 |
| Edge / Chrome 是否存在 | WARN，可改用手动开链接 |
| 索尼登录端点连通性 | WARN，可能是网络/代理问题 |

也可以单独运行：

```
python check_env.py
```

每个 `.py` 入口另有 Python 版本守卫，直接运行也不会在旧版本上跑出莫名其妙的错误。

## 实现原理

1. 打开索尼 OAuth 授权地址（使用官方 Remote Play Windows 客户端的 client_id）；
2. 登录后被重定向到 `remoteplay.dl.playstation.net/remoteplay/redirect?code=...`；
3. 用 `code` 换 access token，再取 `user_id`；
4. `user_id` 按 8 字节小端转 Base64，就是客户端要的 Account ID。

## 注意

- 非官方工具，与 Sony 无关；索尼改动接口后可能失效。
- `psn-account-id.txt` 含个人账号标识，别提交到仓库或发给别人。
- 只在自己信任的机器上运行，源码可自行审阅。
- 不要在任何网站粘贴 NPSSO cookie —— 那等于交出账号控制权。
