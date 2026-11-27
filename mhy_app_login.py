# -*- coding: utf-8 -*-
"""
米游社 App 密码登录（纯 Python）
协议逆向自真机 HAR + APK 2.119.2，完整链路：

  1) POST app/loginByPassword（无 aigis）
       -> -3101 请求频繁 + 响应头 X-Rpc-Aigis:{session_id,gt,use_v4,risk_type:"icon"}
  2) 极验 4 代 icon 点选（initGeetest4 带 riskType=icon / userInfo={session_id}）
       -> lot_number / captcha_output / pass_token / gen_time
  3) x-rpc-aigis = session_id + ";" + base64(json{captcha_id,lot_number,pass_token,gen_time,captcha_output})
     再 POST -> 0 成功 / -3235 需要身份验证
  4) 若 -3235：读响应头 X-Rpc-Verify 拿 action_ticket
       createMobileCaptchaByActionTicket 发短信 -> verifyActionTicketPartly 校验
       -> checkRiskVerified 换取 token(stoken)

用法: python mhy_app_login.py <账号> <密码>
产物: stoken.json
"""
import base64
import hashlib
import json
import os
import random
import string
import subprocess
import sys
import threading
import time
import uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import requests


def _playwright():
    """延迟导入 Playwright，这样轻量版 exe 可以不带浏览器组件"""
    try:
        from playwright.sync_api import sync_playwright
        return sync_playwright
    except Exception:
        raise RuntimeError(
            "当前版本不含浏览器组件（登录 / 极验需要 Playwright）。\n"
            "    用完整版: miyoushe_tool_full.exe\n"
            "    或自行安装: pip install playwright 然后 python -m playwright install chromium")

APP_ID = "bll8iq97cem8"
BASE = "https://passport-api.mihoyo.com/account/"
SALT = "IZPgfb0dRPtBeLuFkdDznSZ6f4wWt6y2"
DICT = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ1234567890"

PUB_PEM = """MIGfMA0GCSqGSIb3DQEBAQUAA4GNADCBiQKBgQDDvekdPMHN3AYhm/vktJT+YJr7cI5DcsNKqdsx5DZX0gDuWFuIjzdwButrIYPNmRJ1G8ybDIF7oDW2eEpm5sMbL9zs
9ExXCdvqrn51qELbqj0XxtMTIpaCHFSI50PfPpTFV9Xt/hmyVwokoOXFlAEgCn+Q
CgGs52bFoYMtyi+xEQIDAQAB"""

DEVICE_ID = "".join(random.choice("0123456789abcdef") for _ in range(16))
DEVICE_FP = "".join(random.choice(string.digits) for _ in range(11))
LIFECYCLE = str(uuid.uuid4())


# ---------------- 基础工具 ----------------
def _der(b, p):
    t = b[p]; p += 1
    l = b[p]; p += 1
    if l & 0x80:
        n = l & 0x7F
        l = int.from_bytes(b[p:p + n], "big"); p += n
    return t, b[p:p + l], p + l


def _load_pub():
    der = base64.b64decode("".join(PUB_PEM.split()))
    _, spki, _ = _der(der, 0)
    _, _, p = _der(spki, 0)
    _, bits, _ = _der(spki, p)
    _, seq, _ = _der(bits[1:], 0)
    _, nb, p = _der(seq, 0)
    _, eb, _ = _der(seq, p)
    return int.from_bytes(nb, "big"), int.from_bytes(eb, "big")


N, E = _load_pub()


def rsa_enc(s):
    m = s.encode(); k = (N.bit_length() + 7) // 8
    ps = bytes(random.randint(1, 255) for _ in range(k - len(m) - 3))
    em = b"\x00\x02" + ps + b"\x00" + m
    return base64.b64encode(pow(int.from_bytes(em, "big"), E, N).to_bytes(k, "big")).decode()


def make_ds(body_str):
    t = str(int(time.time()))
    r = "".join(random.choice(DICT) for _ in range(6))
    raw = "salt=%s&t=%s&r=%s&b=%s&q=" % (SALT, t, r, body_str)
    return "%s,%s,%s" % (t, r, hashlib.md5(raw.encode()).hexdigest())


def headers():
    return {
        "User-Agent": "okhttp/4.9.3",
        "Accept": "*/*",
        "Content-Type": "application/json",
        "x-rpc-app_id": APP_ID,
        "x-rpc-client_type": "2",
        "x-rpc-device_id": DEVICE_ID,
        "x-rpc-device_fp": DEVICE_FP,
        "x-rpc-device_name": "Xiaomi 2304FPN6DC",
        "x-rpc-device_model": "2304FPN6DC",
        "x-rpc-sys_version": "16",
        "x-rpc-game_biz": "bbs_cn",
        "x-rpc-app_version": "2.119.2",
        "x-rpc-sdk_version": "2.44.0",
        "x-rpc-lifecycle_id": LIFECYCLE,
        "x-rpc-account_version": "2.44.0",
    }


def post(path, payload, aigis=None):
    body = json.dumps(payload, separators=(",", ":"))
    h = headers()
    h["DS"] = make_ds(body)
    if aigis:
        h["x-rpc-aigis"] = aigis
    r = requests.post(BASE + path, headers=h, data=body.encode(), timeout=30)
    try:
        j = r.json()
    except Exception:
        j = {"_raw": r.text[:300]}
    return r, j


# ---------------- 极验 ----------------
GT_HTML = """<!doctype html><html><head><meta charset="utf-8"><title>极验验证</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>body{font-family:system-ui;padding:12px;background:#fff}
h3{margin:8px 0}#st{color:#888;font-size:13px}#box{width:360px;min-height:200px}</style></head><body>
<h3>请完成点选验证</h3><div id="st">等待控件加载…</div><div id="box"></div>
<script src="https://static.geetest.com/v4/gt4.js"></script>
<script>
window.__result=null;
var q=new URLSearchParams(location.search);
function log(m){document.getElementById('st').textContent=m;}
initGeetest4({captchaId:q.get('gt'),product:'bind',protocol:'https://',
  riskType:'icon',clientType:'h5',
  userInfo:JSON.stringify({session_id:q.get('sid')})},function(c){
  c.onReady(function(){c.appendTo('#box');try{c.showBox();}catch(e){}log('控件已加载，请点选图标');});
  c.onSuccess(function(){window.__result=c.getValidate();log('已完成，可以回到终端');});
  c.onError(function(e){log('验证出错: '+JSON.stringify(e));});
});</script></body></html>"""


def start_server(docroot):
    os.makedirs(docroot, exist_ok=True)
    open(os.path.join(docroot, "gt.html"), "w", encoding="utf-8").write(GT_HTML)
    h = lambda *a, **k: SimpleHTTPRequestHandler(*a, directory=docroot, **k)
    srv = ThreadingHTTPServer(("127.0.0.1", 0), h)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def _driver_dir():
    try:
        import playwright
    except Exception:
        raise RuntimeError(
            "当前版本不含浏览器组件（登录 / 极验需要 Playwright）。\n"
            "    请改用完整版: miyoushe_tool_full.exe")
    return os.path.join(os.path.dirname(os.path.abspath(playwright.__file__)), "driver")


def _has_chromium(root):
    if not root or not os.path.isdir(root):
        return None
    for name in os.listdir(root):
        if name.startswith("chromium"):
            for sub in ("chrome-win64", "chrome-win", "chrome-linux", "chrome-mac"):
                exe = os.path.join(root, name, sub, "chrome.exe" if "win" in sub else "chrome")
                if os.path.exists(exe):
                    return exe
            # 再兜一层
            for dirpath, _, files in os.walk(os.path.join(root, name)):
                for f in files:
                    if f in ("chrome.exe", "chrome"):
                        return os.path.join(dirpath, f)
    return None


def ensure_browser(verbose=True):
    """确保能找到 Chromium；把 PLAYWRIGHT_BROWSERS_PATH 指到真实位置。
    打包成 exe 后默认会去 _MEI 临时目录找，所以必须显式指定。"""
    cur = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if cur and _has_chromium(cur):
        return cur

    exe_dir = (os.path.dirname(os.path.abspath(sys.executable))
               if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__)))
    candidates = [
        os.path.join(os.environ.get("LOCALAPPDATA", "") or "", "ms-playwright"),
        os.path.join(exe_dir, "ms-playwright"),
        os.path.join(os.path.expanduser("~"), "AppData", "Local", "ms-playwright"),
    ]
    for cand in candidates:
        exe = _has_chromium(cand)
        if exe:
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = cand
            if verbose:
                print("    [*] 使用浏览器:", exe)
            return cand

    # 没找到 -> 用打包进来的 driver 自己下载一份到 exe 目录
    target = os.path.join(exe_dir, "ms-playwright")
    os.makedirs(target, exist_ok=True)
    d = _driver_dir()
    node = os.path.join(d, "node.exe")
    cli = os.path.join(d, "package", "cli.js")
    if not (os.path.exists(node) and os.path.exists(cli)):
        raise RuntimeError("找不到 Playwright driver，无法自动安装浏览器")
    if verbose:
        print("    [*] 首次使用，正在下载 Chromium 到 %s …" % target)
    env = dict(os.environ)
    env["PLAYWRIGHT_BROWSERS_PATH"] = target
    subprocess.run([node, cli, "install", "chromium"], env=env)
    exe = _has_chromium(target)
    if not exe:
        raise RuntimeError("浏览器安装失败，请手动执行: python -m playwright install chromium")
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = target
    if verbose:
        print("    [*] 浏览器已就绪:", exe)
    return target


def solve_aigis(gt, session_id, timeout=420):
    ensure_browser()
    srv, port = start_server(os.path.join(os.getcwd(), "_gt"))
    try:
        sync_playwright = _playwright()
        with sync_playwright() as p:
            b = p.chromium.launch(headless=False, args=["--start-maximized"])
            ctx = b.new_context(viewport={"width": 520, "height": 780}, locale="zh-CN")
            pg = ctx.new_page()
            pg.goto("http://127.0.0.1:%d/gt.html?gt=%s&sid=%s" % (port, gt, session_id),
                    timeout=30000)
            print("    [*] 已打开极验控件，请点选图标")
            deadline = time.time() + timeout
            res = None
            while time.time() < deadline:
                try:
                    res = pg.evaluate("window.__result")
                except Exception:
                    pass
                if res:
                    break
                time.sleep(1)
            b.close()
            return res
    finally:
        srv.shutdown()


def build_aigis(session_id, gt, v):
    payload = {
        "captcha_id": gt,
        "lot_number": v.get("lot_number"),
        "pass_token": v.get("pass_token"),
        "gen_time": v.get("gen_time"),
        "captcha_output": v.get("captcha_output"),
    }
    b64 = base64.b64encode(json.dumps(payload, separators=(",", ":")).encode()).decode()
    return "%s;%s" % (session_id, b64)


def parse_aigis_header(meta_str):
    meta = json.loads(meta_str)
    inner = meta.get("data")
    if isinstance(inner, str):
        inner = json.loads(inner)
    return meta["session_id"], inner.get("gt"), inner


def call_with_aigis(path, payload, retries=2):
    """调用一个可能需要极验的接口：-3101 就解验证再重试"""
    aigis = None
    for attempt in range(retries + 1):
        r, j = post(path, payload, aigis)
        rc = j.get("retcode")
        hdr = r.headers.get("X-Rpc-Aigis") or r.headers.get("x-rpc-aigis")
        if rc == -3101 and hdr and attempt < retries:
            sid, gt, inner = parse_aigis_header(hdr)
            print("    [!] 需要人机验证 gt=%s risk=%s" % (gt, inner.get("risk_type")))
            v = solve_aigis(gt, sid)
            if not v:
                return r, j
            aigis = build_aigis(sid, gt, v)
            continue
        return r, j
    return r, j


# ---------------- 主流程 ----------------
def save(j, tag="登录"):
    d = j.get("data") or {}
    tok = (d.get("token") or {}).get("token")
    ui = d.get("user_info") or {}
    if not tok:
        print("    [!] %s 成功但没有 token 字段: %s" % (tag, json.dumps(j, ensure_ascii=False)[:300]))
        return False
    try:
        import mhy_store
        mhy_store.set_account(tok, ui.get("mid"), ui.get("aid"))
        where = mhy_store.data_path()
    except Exception:
        json.dump({"stoken": tok, "mid": ui.get("mid"), "aid": ui.get("aid")},
                  open("stoken.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        where = os.path.abspath("stoken.json")
    print("\n" + "=" * 62)
    print("[+] %s 成功，stoken 已写入 %s" % (tag, where))
    print("    aid =", ui.get("aid"), " mid =", ui.get("mid"))
    print("    stoken =", tok[:52], "...")
    print("=" * 62)
    return True


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    code = None
    for i, a in enumerate(sys.argv):
        if a == "--code" and i + 1 < len(sys.argv):
            code = sys.argv[i + 1]
    if len(args) < 2:
        print("用法:")
        print("  python mhy_app_login.py <账号> <密码>                  # 走登录+发短信")
        print("  python mhy_app_login.py <账号> <密码> --code 123456    # 提交短信验证码完成登录")
        return
    account, password = args[0], args[1]
    state_file = "risk_ticket.json"

    # ---- 已有风险票据 + 给了验证码：直接跳到校验 ----
    if code and os.path.exists(state_file):
        st = json.load(open(state_file, encoding="utf-8"))
        print("[*] 复用已有风险票据:", st["action_ticket"][:12], "...")
        return finish_risk(st["action_ticket"], st["risky_ticket"], code)

    print("[1] 密码登录")
    r, j = call_with_aigis("ma-cn-passport/app/loginByPassword",
                           {"account": rsa_enc(account), "password": rsa_enc(password)})
    rc = j.get("retcode")
    print("    retcode =", rc, j.get("message"))
    if rc == 0:
        save(j)
        return

    if rc != -3235:
        print("    body:", json.dumps(j, ensure_ascii=False)[:400])
        return

    # ---- 新设备/风险验证：短信 ----
    verify_hdr = r.headers.get("X-Rpc-Verify") or r.headers.get("x-rpc-verify")
    if not verify_hdr:
        print("    [!] -3235 但没有 X-Rpc-Verify 头，头列表:", list(r.headers))
        return
    meta = json.loads(verify_hdr)
    action_ticket = meta.get("action_ticket")
    vs = meta.get("verify_str")
    if isinstance(vs, str):
        vs = json.loads(vs)
    risky_ticket = (vs or {}).get("ticket")
    print("\n[2] 风险验证票据: action_ticket=%s  risky=%s" % (action_ticket, risky_ticket))

    print("\n[3] 发送短信验证码（必须用 verify_str.ticket 而不是 action_ticket）")
    r2, j2 = call_with_aigis("ma-cn-verifier/verifier/createMobileCaptchaByActionTicket",
                             {"action_ticket": risky_ticket,
                              "action_type": "verify_for_component"})
    print("    retcode =", j2.get("retcode"), j2.get("message"))
    if j2.get("retcode") != 0:
        print("    body:", json.dumps(j2, ensure_ascii=False)[:300])
        return

    json.dump({"action_ticket": action_ticket, "risky_ticket": risky_ticket,
               "account": account},
              open(state_file, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("    [*] 短信已发出，票据已存 %s" % state_file)

    if not code:
        print("\n请查看手机短信，然后运行：")
        print("  python mhy_app_login.py %s %s --code <验证码>" % (account, "******"))
        return

    finish_risk(action_ticket, risky_ticket, code)


def finish_risk(action_ticket, risky_ticket, code):
    print("\n[4] 校验短信验证码")
    r3, j3 = call_with_aigis("ma-cn-verifier/verifier/verifyActionTicketPartly",
                             {"action_ticket": risky_ticket,
                              "action_type": "verify_for_component",
                              "verify_method": 1,
                              "mobile_captcha": code})
    print("    retcode =", j3.get("retcode"), j3.get("message"))
    if j3.get("retcode") != 0:
        print("    body:", json.dumps(j3, ensure_ascii=False)[:300])
        return

    print("\n[5] 换取登录票据")
    r4, j4 = call_with_aigis("ma-cn-passport/app/checkRiskVerified",
                             {"action_ticket": action_ticket})
    print("    retcode =", j4.get("retcode"), j4.get("message"))
    if j4.get("retcode") == 0:
        save(j4, "风险验证后登录")
        if os.path.exists("risk_ticket.json"):
            os.remove("risk_ticket.json")
    else:
        print("    body:", json.dumps(j4, ensure_ascii=False)[:500])


if __name__ == "__main__":
    main()
