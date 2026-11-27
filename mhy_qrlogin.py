# -*- coding: utf-8 -*-
"""
米游社 扫码登录 —— 完整可运行实现（协议逆向自 APK 2.119.2）

角色：
  A 端（被登录设备 / 电视 / 网页…）：生成二维码 + 轮询状态
  B 端（已登录的手机）：扫到二维码里的 tk 后调用 scanQRLogin / confirmQRLogin

用法：
  1) 只要 A 端（生成二维码，自己渲染）：
       python mhy_qrlogin.py qr
  2) 完整链路（需要 B 端 stoken）：
       把 stoken 和 mid 写进 stoken.json: {"stoken":"v2_xxx","mid":"xxxx"}
       python mhy_qrlogin.py full

关键点（缺一个就 -3001 参数不合法 / -100 登录失效）：
  * B 端必须带 header "DS"，算法见 make_ds()，salt 来自 RequestUtils
  * B 端 Cookie 必须是 "stoken=<stoken>;mid=<mid>"（app 的 token，不是网页 cookie）
  * 请求体 JSON 必须与计算 DS 时的 b 完全一致（同一串字符串）
"""
import hashlib, json, os, random, sys, time, uuid
from urllib.parse import urlparse, parse_qs

import requests

SALT = "IZPgfb0dRPtBeLuFkdDznSZ6f4wWt6y2"      # com.mihoyo.platform.account.sdk.network.RequestUtils.salt
DICT = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ1234567890"
APP_ID = "bll8iq97cem8"
UA = ("Mozilla/5.0 (Linux; Android 13; 2304FPN6DC) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/104.0.0.0 Mobile Safari/537.36 miHoYoBBSB/2.119.2")

DEVICE_ID = os.environ.get("MHY_DEVICE_ID") or "".join(random.choice("0123456789abcdef") for _ in range(16))
DEVICE_FP = os.environ.get("MHY_DEVICE_FP") or "".join(random.choice(DICT) for _ in range(13))
LIFECYCLE = str(uuid.uuid4())


# ---------------- DS 签名 ----------------
def make_ds(body_str: str, query: str = "") -> str:
    """DS = t,r,md5("salt=<salt>&t=<t>&r=<r>&b=<body>&q=<query>")"""
    t = str(int(time.time()))
    r = "".join(random.choice(DICT) for _ in range(6))
    raw = "salt=%s&t=%s&r=%s&b=%s&q=%s" % (SALT, t, r, body_str, query)
    return "%s,%s,%s" % (t, r, hashlib.md5(raw.encode()).hexdigest())


def base_headers(client_type="2"):
    return {
        "User-Agent": UA,
        "Accept": "*/*",
        "Content-Type": "application/json",
        "x-rpc-app_id": APP_ID,
        "x-rpc-client_type": client_type,
        "x-rpc-game_biz": "bbs_cn",
        "x-rpc-device_id": DEVICE_ID,
        "x-rpc-device_fp": DEVICE_FP,
        "x-rpc-device_name": "Xiaomi 2304FPN6DC",
        "x-rpc-device_model": "2304FPN6DC",
        "x-rpc-sys_version": "13",
        "x-rpc-app_version": "2.119.2",
        "x-rpc-sdk_version": "2.44.0",
        "x-rpc-lifecycle_id": LIFECYCLE,
        "x-rpc-account_version": "1",
        "Referer": "https://app.mihoyo.com",
    }


def post(url, headers, body_str):
    r = requests.post(url, headers=headers, data=body_str.encode(), timeout=25)
    try:
        return r, r.json()
    except Exception:
        return r, {"_raw": r.text[:300]}


# ---------------- A 端 ----------------
A_HOST = "https://passport-api.miyoushe.com"


def a_create():
    r, j = post(A_HOST + "/account/ma-cn-passport/web/createQRLogin",
                base_headers("4"), "{}")
    return j


def a_query(ticket):
    body = json.dumps({"ticket": ticket}, separators=(",", ":"))
    return post(A_HOST + "/account/ma-cn-passport/web/queryQRLoginStatus",
                base_headers("4"), body)


# ---------------- B 端 ----------------
B_HOST = "https://passport-api.mihoyo.com"


def b_scan(tk, token_types, cookie):
    body = json.dumps({"ticket": tk, "token_types": token_types}, separators=(",", ":"))
    h = base_headers("2")
    h["DS"] = make_ds(body)
    h["Cookie"] = cookie
    return post(B_HOST + "/account/ma-cn-passport/app/scanQRLogin", h, body)


def b_confirm(tk, token_types, cookie, ext=""):
    body = json.dumps({"ticket": tk, "token_types": token_types, "ext": ext},
                      separators=(",", ":"), ensure_ascii=False)
    h = base_headers("2")
    h["DS"] = make_ds(body)
    h["Cookie"] = cookie
    return post(B_HOST + "/account/ma-cn-passport/app/confirmQRLogin", h, body)


def b_cancel(tk, token_types, cookie):
    body = json.dumps({"ticket": tk, "token_types": token_types}, separators=(",", ":"))
    h = base_headers("2")
    h["DS"] = make_ds(body)
    h["Cookie"] = cookie
    return post(B_HOST + "/account/ma-cn-passport/app/cancelQRLogin", h, body)


# ---------------- 主流程 ----------------
def new_qr():
    j = a_create()
    if j.get("retcode") != 0:
        raise SystemExit("createQRLogin 失败: %s" % j)
    url, ticket = j["data"]["url"], j["data"]["ticket"]
    q = parse_qs(urlparse(url).query)
    tk = q.get("tk", [ticket])[0]
    token_types = q.get("token_types", ["4"])
    return url, ticket, tk, token_types


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "qr"
    url, ticket, tk, token_types = new_qr()
    print("二维码 URL :", url)
    print("ticket     :", ticket, " tk:", tk, " token_types:", token_types)
    print("轮询状态   :", a_query(ticket)[1].get("data", {}).get("status"))

    if mode != "full":
        print("\n(只生成二维码。渲染这个 URL 后，用手机米游社扫一扫即可；")
        print(" 要程序化确认，请先在 mhy_cli.py 登录，然后: python mhy_qrlogin.py full)")
        return

    try:
        import mhy_store
        acc = mhy_store.get_account()
    except Exception:
        acc = {}
    if not acc.get("stoken"):
        if os.path.exists("stoken.json"):
            acc = json.load(open("stoken.json", encoding="utf-8"))
        else:
            raise SystemExit("还没有 stoken，先运行 mhy_cli.py 登录")
    cookie = "stoken=%s;mid=%s" % (acc["stoken"], acc["mid"])

    r, j = b_scan(tk, token_types, cookie)
    print("scanQRLogin   :", j.get("retcode"), j.get("message"))
    if j.get("retcode") != 0:
        return
    print("  被登录设备信息:", json.dumps(j.get("data"), ensure_ascii=False)[:300])

    r, j = b_confirm(tk, token_types, cookie)
    print("confirmQRLogin:", j.get("retcode"), j.get("message"))
    time.sleep(1)

    r, j = a_query(ticket)
    d = j.get("data") or {}
    print("A 端状态      :", d.get("status"))
    if d.get("user_info"):
        print("user_info     :", json.dumps(d["user_info"], ensure_ascii=False)[:300])
    ck = r.cookies.get_dict()
    if ck:
        json.dump(ck, open("qr_login_cookies.json", "w", encoding="utf-8"),
                  ensure_ascii=False, indent=2)
        print("A 端登录 Cookie:", list(ck.keys()))


if __name__ == "__main__":
    main()
