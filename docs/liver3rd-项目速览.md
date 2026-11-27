# liver3rd（肝肝肝）项目速览

- 仓库：https://github.com/han9088/liver3rd
- 本地路径：`C:\Users\Admin\Documents\works\mys_r\liver3rd`
- 克隆方式：`git clone --depth 1`（本机 git 的全局代理 127.0.0.1:7890 不可用，需清零代理配置才能连通）
- 最新提交：`f25ddf1 Update README.md`（浅克隆，只有 1 个提交）
- 许可证：GPL-3.0
- 定位：米哈游「米游社」的**第三方 Flutter 客户端**（非官方），版本 0.0.4 / 2020-11-30，README 自称"功能没有全部实现"

## 体量与构成

| 项 | 值 |
|---|---|
| 文件数（不含 .git） | 426 |
| 总体积 | 4.88 MB |
| Dart 文件 | 203 |
| 页面文件（lib/app/page） | 78 |
| 图片资源 | 62 png + 35 svg + 13 jpg |
| 平台目录 | android / ios / web |

```
liver3rd/
├─ lib/
│  ├─ main.dart          # 入口：Workmanager 定时任务 + Bmob 初始化 + 错误上报
│  ├─ app/
│  │  ├─ app.dart        # 路由表（34 条命名路由）+ 主题 + 权限申请
│  │  ├─ api/            # 接口层（约 24 个文件）
│  │  │  ├─ base_url.dart, utils.dart(ReqUtils)
│  │  │  ├─ forum/       # 米游社社区：帖子/评论/搜索/话题/通知
│  │  │  ├─ forum/user/  # 登录、验证码、token、签到、用户资料
│  │  │  ├─ bh/          # 崩坏3：漫画、女武神、壁纸、动画
│  │  │  ├─ ys/          # 原神：漫画
│  │  │  ├─ bilibili/ netease/ shop/ gitee/
│  │  ├─ page/           # 78 个页面：forum / games / settings / shop / editors
│  │  ├─ store/          # Provider 状态：global_model, comics, emojis, valkyries, tim, wallpapers, redemption, settings
│  │  ├─ utils/          # const_settings, complish_missions(自动签到), handle_cache, tiny_utils
│  │  └─ widget/         # 40 个自研组件：视频播放、表情解析、WebView、底部 bar…
│  └─ custom/            # fork 并改过的第三方库（6 个）
│     ├─ easy_refresh / extended_nested_scroll_view / lyrics / navigate / badge
├─ plugins/geetest_flutter/   # 极验验证码插件（只有一层 Dart 壳）
├─ assets/               # images + javascript（注入 WebView 的隐藏头/引导脚本）
└─ build.bat             # flutter build apk --target-platform android-arm64
```

## 技术栈

- Flutter（SDK 约束 `>=2.7.0 <3.0.0`，README 记录升级到 1.22.2）；Android `applicationId = com.sewerganger.liver3rd`，minSdk 21 / targetSdk 28
- 网络：`dio ^3.0.10`，统一走 `ReqUtils`（`lib/app/api/utils.dart`）
- 状态管理：`provider ^4.0.4`
- 存储：`shared_preferences`（token/uid 存这里，`share.dart` 封装）
- 后台：`workmanager` + `flutter_local_notifications`，用于每天自动完成社区任务
- 其他：`webview_flutter`、`photo_view`、`cached_network_image`、`audioplayers`、`multi_image_picker`、`bot_toast`、`flutter_html`

## 接口层要点

统一基址（`lib/app/api/base_url.dart`）：

```dart
https://api-takumi.mihoyo.com/     // 主力业务 API
https://webapi.account.mihoyo.com/ // 通行证
https://bbs.mihoyo.com             // 网页版
```

伪装成官方 App 的关键手段，都在 `ReqUtils` 里：

1. **固定 UA**：`miHoYoBBS/2.2.0` 的安卓 WebView UA
2. **设备头**：`x-rpc-client_type: 2`、`x-rpc-app_version: 2.2.0`、`x-rpc-device_id`（`androidId`）、`x-rpc-device_model` / `x-rpc-sys_version` 等，全部用 `device_info` 实时读取
3. **Cookie 注入**：拦截器里把 `uid/stoken/ltoken` 拼成 `stuid=..;stoken=..;ltoken=..;ltuid=..;account_id=..`
4. **图片上传**：先调 `/apihub/sapi/getUploadParams` 拿 OSS policy/signature，再表单直传阿里云 OSS

主要接口覆盖（`lib/app/api/forum/src_links.dart`）：

- 首页/版块：`appHome`、`getHomePageRecPosts`、`forumMain`、`getForumPostList`、`getAllGamesForums`
- 帖子：`getPostFull`、`releasePost`、`releaseReply`、`deleteReply`、`upvotePost`、`searchPosts`
- 用户：`signIn`（签到）、`getTokenByWebLoginToken`、`userInfo`、关注/取关、`userPrivacySetting`
- 通知：`getUserNotifications`（comment / system / reply 三类）
- 周边：`getSIMSig`（腾讯 IM）、`emoticon_set`、网易云音乐、B 站视频、米游社商城兑换

## README 里值得注意的坑

- 0.0.4 明确写：发帖接口被米哈游加了加密校对，**评论功能被砍**（页面还留着），说明 `releasePost` 直连已经不通
- 密码登录是新加的；验证码登录"收不到验证码"是已知问题
- 修改过的依赖包：`flutter_lyric`、`easy_refresh`、`extended_nested_scroll_view`、`navigate` —— 对应 `lib/custom/`
- 依赖里有个 git 依赖指向 gitee：`videoPlayerWithHeader`

## 能不能直接跑

- 本机 `PATH` 里没有 `flutter`，需要先装 Flutter SDK（这个项目要求 2.x，用 3.x 会因为空安全和非空兼容报一堆错，建议 `flutter --version` 锁定 2.10.x 一类的版本）
- `pubspec.yaml` 里多数依赖是 `^` 范围且很老，`pub get` 大概率会解析到不兼容的新版本，建议直接按 `pubspec.lock` 走并加 `--no-precompile`，或 `flutter pub get --offline` 前先备份 lock
- 包名和域名都写死在代码里，`com.sewerganger.liver3rd`、Bmob 的 appid/masterkey（明文硬编码在 `const_settings.dart`）都可直接使用

## 结论

一个 2020 年停更的米游社第三方客户端，代码质量对个人项目来说算相当完整：接口层抽象干净、页面 78 个、自研组件 40 个、还 fork 了 6 个原生库做定制。最有参考价值的部分是 **`lib/app/api/` 里那套"伪装官方 App 请求米哈游接口"的完整实现**（设备头 + UA + cookie 注入 + OSS 直传），以及 `complish_missions.dart` 的自动签到逻辑。发帖/评论这两块因为官方加了加密校对，实际上已经失效。整体可以直接当作 Flutter 大型 App 的分层架构案例来看。
