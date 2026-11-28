# 逆向工程流程（米游社 Android 客户端）

本目录记录从 APK 到协议的全过程，方便复现。

## 环境准备

```powershell
# 只需要 JDK；反汇编器用 baksmali（脚本会自动从 maven 下载）
pwsh ./setup_tools.ps1
```

`setup_tools.ps1` 会把 5 个 jar 下到 `./libs/`：

| jar | 用途 |
|---|---|
| `baksmali.jar` | dex → smali 反汇编 |
| `dexlib2.jar` | dex 解析（baksmali 依赖） |
| `util.jar` | smali 公共库 |
| `guava.jar` | 依赖 |
| `jcommander.jar` | 命令行解析 |

## 步骤

### 1. 找目标 dex

APK 里有 15 个 dex，米游社的**通行证 SDK**（`com.mihoyo.platform.account.sdk`）集中在 `classes5.dex`。

```python
import zipfile
z = zipfile.ZipFile("mihoyobbs_2.119.2_miyousheluodi.apk")
open("classes5.dex", "wb").write(z.read("classes5.dex"))
```

### 2. 先扫字符串池（比反编译快）

`dexsel.py` 直接解析 dex 的 `string_ids`，不依赖任何第三方库：

```bash
python dexsel.py <apk路径> "QRLogin,ma-cn-passport,qrcode"
```

这一步能立刻拿到**全部接口路径**，比如：

```
account/ma-cn-passport/app/scanQRLogin
account/ma-cn-passport/app/confirmQRLogin
account/ma-cn-passport/app/cancelQRLogin
account/ma-cn-passport/app/loginByPassword
account/ma-cn-session/app/exchange
combo/panda/qrcode/scan
```

### 3. 反汇编，读注解还原请求结构

```powershell
java -cp "libs\baksmali.jar;libs\dexlib2.jar;libs\util.jar;libs\guava.jar;libs\jcommander.jar" `
     org.jf.baksmali.Main d classes5.dex -o out5
```

关键类（包 `com.mihoyo.platform.account.sdk`）：

| 类 | 作用 |
|---|---|
| `login/qr/QRLoginApiService` | Retrofit 接口，注解里直接写着路径和 header 名（`@Header("DS")`、`@Header("Cookie")`） |
| `login/qr/PorteQRLoginManager` | 业务编排：`passportQRScan` / `confirmQRLogin` / `cancelQRLogin` |
| `login/LoginManager` | 登录编排，能看出每个登录接口要哪些 header |
| `login/LoginApiService` | 全部登录/会话接口定义 |
| `network/RequestUtils` | **DS 签名算法 + salt**，以及全局 header 表 |
| `utils/RSAUtils` | 账号密码的 RSA 公钥 |

### 4. 提取签名算法

`RequestUtils.smali` 里 `createSign` 的逻辑（还原成伪代码）：

```
t = 秒级时间戳
r = 从 "a-zA-Z0-9" 随机取 6 位
b = 请求体 JSON 原文
q = query string
DS = t + "," + r + "," + md5("salt=" + salt + "&t=" + t + "&r=" + r + "&b=" + b + "&q=" + q)
```

### 5. 实测验证

反编译只能给出「参数名」「算法」，**参数是否可省略、错误码含义、风控触发条件**必须用真实请求试出来。经验：

- `-3001 参数不合法` 在 passport 接口里通常表示**缺 header**（不是缺 body 字段）
- 同样的接口，网页 cookie 和 app `stoken` 的权限完全不同
- 带 `X-Rpc-Aigis` 响应头 = 要过极验；带 `X-Rpc-Verify` = 要过风控身份验证

## 目录

```
dexsel.py         dex 字符串池抽取（无依赖）
setup_tools.ps1   下载 baksmali 全家桶到 ./libs/
```

详细的协议与实测结论见 [`../docs/`](../docs/)。
