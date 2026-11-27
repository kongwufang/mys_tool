# -*- coding: utf-8 -*-
"""
米游社 命令行工具（交互式）

  1. 登录            密码 → 极验点选 → 短信验证 → 拿 stoken
  2. 扫描二维码图片  给一张二维码图片路径 → 自动扫码并确认登录
  3. 贴 URL 手动确认 可选取消
  4. 查看 / 校验账号
  5. 刷新 Token      stoken → 新的 ltoken / cookie_token

用法： python mhy_cli.py
"""
import json
import os
import sys
import time
from urllib.parse import urlparse, parse_qs

import mhy_app_login as L
import mhy_qrlogin as Q
from mhy_token import TokenManager, TokenError

STOKEN_FILE = "stoken.json"


# ---------------- 小工具 ----------------
def c(s, code="36"):
    return "\033[%sm%s\033[0m" % (code, s)


def hr():
    print(c("─" * 62, "90"))


def ask(prompt, default=""):
    try:
        v = input(prompt)
    except (EOFError, KeyboardInterrupt):
        print()
        sys.exit(0)
    v = v.replace("\ufeff", "").replace("\u200b", "").strip()
    return v or default


def load_account():
    """从 data.json 读账号；兼容老的 stoken.json（都在程序同目录）"""
    try:
        import mhy_store
        a = mhy_store.get_account()
        if a.get("stoken"):
            return a
    except Exception:
        pass
    try:
        import mhy_store
        legacy = os.path.join(mhy_store.base_dir(), STOKEN_FILE)
    except Exception:
        legacy = STOKEN_FILE
    if os.path.exists(legacy):
        try:
            return json.load(open(legacy, encoding="utf-8"))
        except Exception:
            return None
    return None


def auto_tokens():
    """登录成功后顺手换一批短效 token"""
    try:
        tm = TokenManager()
        tm.refresh()
        print(c("    [*] 已顺手换好 ltoken / cookie_token -> tokens.json", "90"))
    except Exception as e:
        print(c("    [!] token 刷新失败: %s" % e, "33"))


# ---------------- 1. 登录 ----------------
def login_flow():
    hr()
    print(c("【登录米游社账号】", "1;36"))
    acc = os.environ.get("MHY_USER") or ""
    pwd = os.environ.get("MHY_PASS") or ""
    if acc and pwd:
        print("账号（来自 MHY_USER）: %s" % acc)
        print("密码: 已从 MHY_PASS 读取")
    else:
        acc = ask("账号（手机号/邮箱）: ")
        if not acc:
            return
        import getpass
        try:
            pwd = getpass.getpass("密码（输入时不显示）: ")
        except Exception:
            pwd = ask("密码: ")
        if not pwd:
            return

    print("\n" + c("[1/4] 提交密码登录…", "33"))
    try:
        r, j = L.call_with_aigis("ma-cn-passport/app/loginByPassword",
                                 {"account": L.rsa_enc(acc), "password": L.rsa_enc(pwd)})
    except RuntimeError as e:
        print()
        print(c("    [!] %s" % e, "33"))
        return
    rc = j.get("retcode")
    print("      retcode = %s  %s" % (rc, j.get("message")))

    if rc == 0:
        L.save(j)
        auto_tokens()
        return

    if rc != -3235:
        print(c("      登录失败，检查账号密码", "31"))
        return

    hdr = r.headers.get("X-Rpc-Verify") or r.headers.get("x-rpc-verify")
    if not hdr:
        print(c("      没有拿到风险验证头，无法继续", "31"))
        return
    meta = json.loads(hdr)
    action_ticket = meta["action_ticket"]
    vs = meta["verify_str"]
    if isinstance(vs, str):
        vs = json.loads(vs)
    risky = vs["ticket"]
    print("      账号需要身份验证（新设备/风控），走短信")

    print("\n" + c("[2/4] 发送短信验证码…", "33"))
    r2, j2 = L.call_with_aigis("ma-cn-verifier/verifier/createMobileCaptchaByActionTicket",
                               {"action_ticket": risky,
                                "action_type": "verify_for_component"})
    print("      retcode = %s  %s" % (j2.get("retcode"), j2.get("message")))
    if j2.get("retcode") != 0:
        return

    print("\n" + c("[3/4] 短信已发出，请查收", "33"))
    for i in range(3):
        code = ask("      输入短信验证码: ")
        if not code:
            return
        print("      校验中…")
        r3, j3 = L.call_with_aigis("ma-cn-verifier/verifier/verifyActionTicketPartly",
                                   {"action_ticket": risky,
                                    "action_type": "verify_for_component",
                                    "verify_method": 1,
                                    "mobile_captcha": code})
        print("      retcode = %s  %s" % (j3.get("retcode"), j3.get("message")))
        if j3.get("retcode") == 0:
            break
        if i == 2:
            print(c("      验证码多次错误，退出", "31"))
            return

    print("\n" + c("[4/4] 换取登录票据…", "33"))
    r4, j4 = L.call_with_aigis("ma-cn-passport/app/checkRiskVerified",
                               {"action_ticket": action_ticket})
    print("      retcode = %s  %s" % (j4.get("retcode"), j4.get("message")))
    if j4.get("retcode") == 0:
        L.save(j4)
        auto_tokens()
    else:
        print(c("      失败", "31"))


# ---------------- 二维码解码 ----------------
def _decode_qr(path):
    """识别二维码。优先 zxing-cpp（1.8MB，识别率比 opencv 高），
    没装再退回 opencv（体积大，仅作兜底）。"""
    # --- 方案 1：zxing-cpp + Pillow ---
    try:
        import zxingcpp
        from PIL import Image
        im = Image.open(path)
        if im.mode not in ("L", "RGB", "RGBA"):
            im = im.convert("RGB")
        r = zxingcpp.read_barcode(im)
        if r and getattr(r, "text", None):
            return r.text
        for sc in (2, 3):
            big = im.resize((im.width * sc, im.height * sc), Image.LANCZOS)
            r = zxingcpp.read_barcode(big)
            if r and getattr(r, "text", None):
                return r.text
    except Exception:
        pass

    # --- 方案 2：opencv 兜底 ---
    try:
        import cv2
        img = cv2.imread(path)
        if img is None:
            return None
        dets = []
        if hasattr(cv2, "QRCodeDetectorAruco"):
            try:
                dets.append(cv2.QRCodeDetectorAruco())
            except Exception:
                pass
        dets.append(cv2.QRCodeDetector())
        h, w = img.shape[:2]
        pad = max(16, min(h, w) // 10)
        variants = [img,
                    cv2.copyMakeBorder(img, pad, pad, pad, pad,
                                       cv2.BORDER_CONSTANT, value=(255, 255, 255))]
        for det in dets:
            for im2 in variants:
                try:
                    d, _, _ = det.detectAndDecode(im2)
                except Exception:
                    d = None
                if d:
                    return d
    except Exception:
        pass
    return None


def extract_tk(src):
    src = src.strip().strip('"').strip("'")
    if src.lower().endswith((".png", ".jpg", ".jpeg", ".bmp", ".webp")) or os.path.exists(src):
        if not os.path.exists(src):
            print(c("    文件不存在: %s" % src, "31"))
            return None, None
        data = _decode_qr(src)
        if not data:
            print(c("    图片里没识别到二维码（换张清晰点的截图试试）", "31"))
            return None, None
        print("    从图片解出: %s" % c(data[:120], "90"))
        src = data
    q = parse_qs(urlparse(src).query)
    return q.get("tk", [None])[0], q.get("token_types", ["4"])


def _scan_show(tk, tt, acc):
    cookie = "stoken=%s;mid=%s" % (acc["stoken"], acc["mid"])
    r, j = Q.b_scan(tk, tt, cookie)
    rc = j.get("retcode")
    print("\n    scanQRLogin    retcode=%s  %s" % (rc, j.get("message")))
    if rc != 0:
        hints = {
            -3501: "二维码已过期 —— 请在目标设备上点「刷新」重新生成二维码，再截图/再拖进来",
            -3505: "扫码已被取消 —— 重新生成二维码再试",
            -100: "stoken 失效 —— 请先用菜单 1 重新登录",
            -3001: "参数不合法 —— 确认二维码是米游社/游戏客户端的登录码",
        }
        if rc in hints:
            print(c("    ↳ %s" % hints[rc], "33"))
        return False
    d = j.get("data") or {}
    print("    目标设备 : %s (client_type=%s)" % (d.get("app_name"), d.get("client_type")))
    print("    登录账号 : %s" % d.get("account_disp_name"))
    if d.get("risk_note"):
        print("    %s %s" % (c("提示:", "33"), str(d["risk_note"]).replace("\n", " ")))
    return True


# ---------------- 3. 扫图片自动确认 ----------------
def qr_scan_image():
    hr()
    print(c("【扫描二维码图片，自动确认登录】", "1;36"))
    acc = load_account()
    if not acc or not acc.get("stoken"):
        print(c("      需要先登录拿到 stoken（菜单 1）", "31"))
        return
    print("    使用账号 mid = %s" % acc.get("mid"))
    print(c("    提示：可以直接把图片文件拖进这个窗口，回车即可", "90"))
    path = ask("\n    二维码图片路径: ")
    if not path:
        return
    tk, tt = extract_tk(path)
    if not tk:
        return
    print("    tk = %s  token_types = %s" % (tk, tt))
    if not _scan_show(tk, tt, acc):
        return
    cookie = "stoken=%s;mid=%s" % (acc["stoken"], acc["mid"])
    print("\n    自动确认登录…")
    r, j = Q.b_confirm(tk, tt, cookie)
    print("    confirmQRLogin retcode=%s  %s" % (j.get("retcode"), j.get("message")))
    if j.get("retcode") == 0:
        print(c("    [+] 已确认，那台设备现在应该登录成功了", "32"))
    else:
        print(c("    [-] 确认失败", "31"))


# ---------------- 4. 贴 URL 确认 ----------------
def qr_confirm():
    hr()
    print(c("【确认登录：贴 URL 手动确认】", "1;36"))
    acc = load_account()
    if not acc or not acc.get("stoken"):
        print(c("      需要先登录拿到 stoken（菜单 1）", "31"))
        return
    print("    使用账号 mid = %s" % acc.get("mid"))
    src = ask("\n    粘贴二维码里的 URL（或二维码图片路径）: ")
    if not src:
        return
    tk, tt = extract_tk(src)
    if not tk:
        return
    print("    tk = %s  token_types = %s" % (tk, tt))
    if not _scan_show(tk, tt, acc):
        return
    cookie = "stoken=%s;mid=%s" % (acc["stoken"], acc["mid"])
    if ask("\n    确认在这台设备上登录？(y/N): ").lower() not in ("y", "yes"):
        r, j = Q.b_cancel(tk, tt, cookie)
        print("    已取消，retcode=%s" % j.get("retcode"))
        return
    r, j = Q.b_confirm(tk, tt, cookie)
    print("\n    confirmQRLogin retcode=%s  %s" % (j.get("retcode"), j.get("message")))
    if j.get("retcode") == 0:
        print(c("    [+] 已确认，那台设备现在应该登录成功了", "32"))


# ---------------- 5. 查看账号 ----------------
def show_account():
    hr()
    print(c("【当前账号】", "1;36"))
    tm = TokenManager()
    if not tm.has_stoken():
        print(c("    还没有 stoken，先走菜单 1 登录", "31"))
        return
    print("    aid    = %s" % tm.aid)
    print("    mid    = %s" % tm.mid)
    print("    stoken = %s…" % (tm.stoken or "")[:40])

    print("\n    校验 stoken 并换成短效 token…")
    try:
        tm.refresh()
    except TokenError as e:
        print(c("    [-] %s" % e, "31"))
        print(c("    stoken 已失效，需要重新走菜单 1 登录", "33"))
        return
    t = tm.tokens
    print(c("    ✓ stoken 有效", "32"))
    ui = t.get("user_info") or {}
    if ui:
        print("    手机     : %s" % ui.get("mobile"))
        print("    实名     : %s" % ui.get("realname"))
        print("    区号     : %s" % ui.get("area_code"))
        print("    成年     : %s" % ("是" if ui.get("is_adult") else "否"))
    print("    ltoken       = %s…" % t["ltoken"][:36])
    print("    cookie_token = %s…" % t["cookie_token"][:36])
    print("    刷新时间     = %s" % t.get("fetched_at_str"))


# ---------------- 6. 刷新 Token ----------------
def token_flow():
    hr()
    print(c("【Token 刷新】", "1;36"))
    tm = TokenManager()
    if not tm.has_stoken():
        print(c("      还没有 stoken，先走菜单 1 登录", "31"))
        return
    print(c("    stoken 是唯一长效凭证（不能刷新，失效只能重新登录）", "90"))
    print(c("    ltoken / cookie_token 每次用 stoken 现换，可无限换\n", "90"))
    print("    上次刷新   : %s" % (tm.tokens.get("fetched_at_str") or "从未"))
    print("    已过时间   : %s 秒（TTL %s 秒）" % (tm.age(), tm.ttl))
    print("    当前 ltoken: %s" % ("有" if tm.tokens.get("ltoken") else "无"))
    if ask("\n    现在换一批新的？(y/N): ").lower() not in ("y", "yes"):
        return
    try:
        t = tm.refresh()
        ui = t.get("user_info") or {}
        print(c("\n    ✓ 刷新成功", "32"))
        print("    ltoken       = %s…" % t["ltoken"][:40])
        print("    cookie_token = %s…" % t["cookie_token"][:40])
        print("    时间         = %s" % t["fetched_at_str"])
        if ui:
            print("    账号         = %s (%s)" % (ui.get("aid"), ui.get("mobile")))
    except TokenError as e:
        print(c("\n    [-] %s" % e, "31"))
        print(c("    stoken 失效，需要重新登录", "33"))


# ---------------- 9. 环境自检 ----------------
def selfcheck():
    hr()
    print(c("【环境自检】", "1;36"))

    # 1. data.json
    try:
        import mhy_store
        p = mhy_store.data_path()
        print("    配置文件   : %s  %s" % (p, "存在" if os.path.exists(p) else "不存在"))
    except Exception as e:
        print(c("    配置文件   : 读取失败 %s" % e, "31"))

    # 2. 二维码解码
    try:
        import zxingcpp  # noqa
        from PIL import Image  # noqa
        print("    二维码解码 : ✅ zxing-cpp + Pillow")
    except Exception:
        try:
            import cv2
            print("    二维码解码 : ⚠️ 只能用 opencv 兜底 %s" % cv2.__version__)
        except Exception:
            print(c("    二维码解码 : ❌ 缺少 zxing-cpp / Pillow", "31"))

    # 4. 网络
    try:
        import requests
        r = requests.post("https://passport-api.mihoyo.com/account/ma-cn-passport/web/createQRLogin",
                          headers=L.headers() | {"x-rpc-client_type": "4"},
                          data=b"{}", timeout=15)
        ok = r.json().get("retcode") == 0
        print("    网络       : %s passport-api 连通" % ("✅" if ok else "⚠️"))
    except Exception as e:
        print(c("    网络       : ❌ %s" % e, "31"))

    # 5. 浏览器（登录要用）
    print("\n    检查 Playwright 浏览器…")
    try:
        path = L.ensure_browser()
        print("    浏览器     : ✅ %s" % path)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            b = pw.chromium.launch(headless=True)
            pg = b.new_page()
            pg.set_content("<h1>ok</h1>")
            print("    启动测试   : ✅ Chromium 能正常启动")
            b.close()
    except Exception as e:
        print(c("    浏览器     : ❌ %s" % e, "31"))
        print(c("    解决：python -m playwright install chromium", "33"))
    print()
    ask("    按回车返回菜单")
def main():
    while True:
        print()
        hr()
        print(c("  米游社 工具", "1;35"))
        hr()
        acc = load_account()
        if acc and acc.get("stoken"):
            print("  当前 stoken: %s… (mid %s)" % ((acc.get("stoken") or "")[:18], acc.get("mid")))
        else:
            print("  当前未登录" + c("（首次使用：选 1 登录，配置会存到 data.json）", "90"))
        try:
            import mhy_store
            print(c("  配置文件: %s" % mhy_store.data_path(), "90"))
        except Exception:
            pass
        print()
        print("  1. 登录（密码 + 点选验证码 + 短信）")
        print("  2. 扫描二维码图片（给图片路径 → 自动确认登录）")
        print("  3. 贴 URL 手动确认登录")
        print("  4. 查看 / 校验账号")
        print("  5. 刷新 Token（stoken → 新的 ltoken / cookie_token）")
        print("  9. 环境自检（浏览器 / opencv / 网络）")
        print("  0. 退出")
        hr()
        ch = ask("  选择: ")
        if ch in ("0", "q", "exit"):
            print("  再见")
            return
        elif ch == "1":
            login_flow()
        elif ch == "2":
            qr_scan_image()
        elif ch == "3":
            qr_confirm()
        elif ch == "4":
            show_account()
        elif ch == "5":
            token_flow()
        elif ch == "9":
            selfcheck()
        else:
            print(c("  无效选择", "31"))


def _setup_console():
    """Windows 控制台切 UTF-8，避免中文乱码"""
    if os.name != "nt":
        return
    try:
        import ctypes
        ctypes.windll.kernel32.SetConsoleOutputCP(65001)
        ctypes.windll.kernel32.SetConsoleCP(65001)
    except Exception:
        pass
    for stream in (sys.stdout, sys.stderr, sys.stdin):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


if __name__ == "__main__":
    _setup_console()
    try:
        main()
    except KeyboardInterrupt:
        print("\n中断退出")
    except Exception as e:
        import traceback
        traceback.print_exc()
        try:
            input("\n出错了，按回车退出…")
        except Exception:
            pass
