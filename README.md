# PSN Account ID Helper

一个只用索尼官方登录页，换取 **PSN Account ID**（数字 + Base64）的小工具。
用于 PS5 串流客户端（Veyra / chiaki-ng / PSPlay）配对时填写。

- 不需要第三方查询网站
- 不需要 NPSSO / Cookie
- 密码只在索尼登录页输入，脚本看不到
- **默认走 PowerShell，Windows 自带，零安装**；Python 版作为备选（仅标准库）

## 用法

1. 双击 `psn-id.cmd`（优先用系统自带的 PowerShell 5.1，找不到才退回 Python）。
2. 弹出的浏览器窗口里登录你的 PSN 账号。
3. 登录成功后脚本自动抓取跳转码并输出：

```
numeric Account ID : 1234567890123456789
base64  Account ID : AbCdEfGhIjK=
```

结果同时写入当前目录的 `psn-account-id.txt`。

> Veyra / chiaki-ng 填 Base64 那串；PSPlay 填数字那串。
> **必须使用 PS5 上当前登录的那个 PSN 账号**，否则配对会报 `CE-110032-7`。

## 目录结构

```
sony-accountId-getter/
├── README.md
├── psn-id.cmd              # 双击这里
├── psn-account-id.txt      # 运行后生成，已被 .gitignore 忽略
└── Script/
    ├── psn-id.ps1          # 主入口：PowerShell 版，零依赖
    ├── psn-id-auto.py      # 备选：Python 一键版
    ├── psn-id-history.py
    ├── psn-id.py
    ├── browser_locate.py
    └── check_env.py
```

## 文件

| 文件 | 说明 |
|---|---|
| `psn-id.cmd` | 双击入口：先试 PowerShell，失败才退回 Python |
| `Script/psn-id.ps1` | **PowerShell 版**：零安装，逻辑与 Python 版一致；`-RedirectUrl` 可直接贴 URL，`-DryRun` 只打印浏览器与链接 |
| `Script/psn-id-auto.py` | Python 一键版：用**系统默认浏览器**（Chromium 系）开独立配置窗口，通过 DevTools 抓跳转 URL |
| `Script/psn-id-history.py` | 不启动浏览器，轮询 Edge/Chrome 历史库抓 `?code=`（适合浏览器已开着的情况） |
| `Script/psn-id.py` | 最早版本：手动打开链接，脚本盯剪贴板 |
| `Script/browser_locate.py` | 浏览器定位：注册表 `UserChoice` → `App Paths` → 环境变量展开的安装目录 / PATH |
| `Script/check_env.py` | Python 环境自检 |

一键版不再写死浏览器路径：先读注册表 `UrlAssociations\...\UserChoice` 拿系统默认浏览器，是 Chromium 系（Edge / Chrome / Brave / Vivaldi）就直接用；否则依次查 `App Paths` 和环境变量展开出的安装目录，再不行就走手动模式。代码里没有出现任何 `C:\Users\...` 或盘符前缀。

如果一键版失败（比如浏览器拒绝远程调试），用：

```
python Script\psn-id-history.py --no-open
```

然后手动在浏览器里打开它打印的链接，登录后脚本会自动从历史记录里抓取。

## 环境自检

PowerShell 路径（默认）不需要额外环境，脚本启动时会自己解析浏览器并打印；可以先干跑确认：

```
powershell -NoProfile -ExecutionPolicy Bypass -File Script\psn-id.ps1 -DryRun
```

只有退回 Python 路径时，才会执行 `check_env.py`：

| 检查项 | 失败时 |
|---|---|
| Python ≥ 3.8 | FAIL，中止 |
| `urllib` / `sqlite3` / `base64` | FAIL，中止 |
| `tkinter` | WARN，仅影响剪贴板兜底 |
| Chromium 浏览器 | WARN，可改用手动开链接 |
| 索尼登录端点连通性 | WARN，可能是网络/代理问题 |

也可以单独运行：

```
python Script\check_env.py
```

每个 `.py` 入口另有 Python 版本守卫，直接运行也不会在旧版本上跑出莫名其妙的错误。

## 关于 CLIENT_ID / CLIENT_SECRET

```python
CLIENT_ID = "ba495a24-818c-472b-b12d-ff231c1b5745"
CLIENT_SECRET = "mvaiZkRsAsI1IBkY"
```

这两个是**索尼 Remote Play 官方 Windows 客户端**在 OAuth 里的应用身份：

- `CLIENT_ID` 标明请求来自哪个应用，`CLIENT_SECRET` 在换 token 时做 HTTP Basic 认证；
- 配套的 `redirect_uri`（`https://remoteplay.dl.playstation.net/remoteplay/redirect`）与 `scope`（`psn:clientapp`）也是同一组注册值，必须完全匹配。

它们**不是**作者的账号凭据，也**不是**密码或 NPSSO。原生客户端无法真正保密，这组值早已随客户端二进制公开，[chiaki-ng](https://github.com/chiaki-ng/chiaki-ng) 的 `scripts/psn-account-id.py` 使用的是同一组。持有它们只能发起登录请求，仍然需要你本人在索尼页面登录才能换到 `code`。

风险只有一个：索尼若轮换密钥，本项目（以及所有同类工具）会同时失效。它们归索尼所有，本项目仅作互操作性引用。

## 实现原理

1. 打开索尼 OAuth 授权地址（使用官方 Remote Play Windows 客户端的 client_id）；
2. 登录后被重定向到 `remoteplay.dl.playstation.net/remoteplay/redirect?code=...`；
3. 用 `code` 换 access token，再取 `user_id`；
4. `user_id` 按 8 字节小端转 Base64，就是客户端要的 Account ID。

## 注意

- 非官方工具，与 Sony 无关；索尼改动接口后可能失效。
- 换 token 时若遇到 `SSL handshake timeout`，多半是网络/代理抖动：脚本会自动重试 3 次；`code` 是一次性的，重试仍失败就重新登录拿新 code。
- `psn-account-id.txt` 含个人账号标识，别提交到仓库或发给别人。
- 只在自己信任的机器上运行，源码可自行审阅。
- 不要在任何网站粘贴 NPSSO cookie —— 那等于交出账号控制权。
