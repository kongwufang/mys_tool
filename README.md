# mys_tool

米游社（miHoYo BBS）扫码登录 / Token 管理的命令行工具。

通过逆向米游社 Android 客户端（`mihoyobbs 2.119.2`）的通行证 SDK，还原了 **扫码登录** 与 **App 密码登录** 两套协议，并用纯 Python 实现。附带一份完整的协议逆向报告。

## 功能

| 菜单 | 功能 | 说明 |
|---|---|---|
| 1 | 登录 | 账号密码 → 极验 4 代点选 → 短信验证 → 拿到 `stoken` |
| 2 | 扫描二维码图片 | 给一张二维码截图，自动解码 + 扫码 + 确认登录（本机扮演「手机」） |
| 3 | 贴 URL 手动确认 | 同上，但先展示目标设备信息，可取消 |
| 4 | 查看 / 校验账号 | 用 `stoken` 换短效 token 并校验有效性 |
| 5 | 刷新 Token | `stoken → ltoken / cookie_token` |
| 9 | 环境自检 | 检查浏览器 / 二维码解码 / 网络 |

## 快速开始

```bash
pip install requests pillow zxing-cpp
pip install playwright && python -m playwright install chromium   # 只有「登录」需要

python mhy_cli.py
```

首次运行会在**同目录**生成 `data.json`，所有凭证只存在这一个文件里。

### 免交互登录（脚本用）

```powershell
$env:MHY_USER='你的账号'; $env:MHY_PASS='你的密码'
python mhy_cli.py
```

## 打包成 exe

```bash
# 轻量版：不含浏览器（约 22MB）
pyinstaller --onefile --console --name miyoushe_tool \
  --exclude-module playwright --exclude-module cv2 --exclude-module numpy mhy_cli.py

# 完整版：含浏览器（约 60MB）
pyinstaller --onefile --console --name miyoushe_tool_full \
  --collect-all playwright --exclude-module cv2 --exclude-module numpy mhy_cli.py
```

`data.json` 会生成在 exe 旁边。

## 目录结构

```
mys_tool/
├─ mhy_cli.py              交互式 CLI 入口
├─ mhy_app_login.py        App 密码登录（RSA + DS 签名 + 极验 + 短信风控）
├─ mhy_qrlogin.py          扫码登录协议（A 端生成 / B 端确认）
├─ mhy_token.py            Token 刷新（stoken → ltoken / cookie_token）
├─ mhy_store.py            统一存储 data.json
├─ mhy_action_ticket.py    网页会话 → action_ticket 通道
├─ mhy_api_matrix.py       40 条业务接口可用性批量验证
├─ reversing/              逆向工程：流程、工具、复现脚本
│  ├─ README.md            APK → 协议 的完整步骤
│  ├─ dexsel.py            dex 字符串池抽取（无依赖）
│  └─ setup_tools.ps1      下载 baksmali 全家桶
├─ docs/                   协议与实测报告
│  ├─ 米游社扫码登录协议逆向报告.md
│  ├─ 米游社接口实测报告.md
│  └─ liver3rd-项目速览.md
└─ third_party/
   └─ liver3rd             git submodule（早期研究的第三方米游社客户端）
```

## 逆向工程

完整流程写在 [`reversing/README.md`](reversing/README.md)：

```bash
# 1. 先从 APK 里扫字符串池，快速拿到全部接口路径
python reversing/dexsel.py mihoyobbs.apk "QRLogin,ma-cn-passport"

# 2. 下载反汇编器
pwsh reversing/setup_tools.ps1

# 3. 反汇编 classes5.dex（通行证 SDK 都在这）
java -cp "reversing\libs\baksmali.jar;..." org.jf.baksmali.Main d classes5.dex -o out5
```

关键类：

| 类 | 作用 |
|---|---|
| `login/qr/QRLoginApiService` | Retrofit 接口，注解里直接写着路径与 header 名 |
| `login/qr/PorteQRLoginManager` | 扫码的业务编排 |
| `network/RequestUtils` | **DS 签名算法 + salt** |
| `login/LoginApiService` | 登录/会话接口全集 |

## 技术要点

- **DS 签名**：`t,r,md5("salt=...&t=...&r=...&b=...&q=...")`，salt 从 `RequestUtils` 里取
- **极验 4 代**：`x-rpc-aigis = session_id + ";" + base64(json{captcha_id,lot_number,pass_token,gen_time,captcha_output})`，用 `initGeetest4({riskType:'icon', userInfo:{session_id}})` 才能拿到和 App 一致的点选题
- **Token 模型**：`stoken`(type 1) 长效且不可刷新，`ltoken`(2) / `cookie_token`(4) 由 `exchange` 现换
- **扫码登录**：A 端 `web/createQRLogin` + `web/queryQRLoginStatus`；B 端 `app/scanQRLogin` + `app/confirmQRLogin`（必须带 `DS` 和 `Cookie: stoken=…;mid=…`）

详细协议见 [docs/米游社扫码登录协议逆向报告.md](docs/米游社扫码登录协议逆向报告.md)。

## 注意

- 本项目仅用于**个人账号的自动化与协议研究**，请使用自己的账号。
- `data.json` 里的 `stoken` 等同于账号本身，**不要提交到仓库、不要分享**。仓库的 `.gitignore` 已经排除它。
- 接口可能随官方更新失效，本项目按 2026-11 的线上行为验证。

## License

MIT
