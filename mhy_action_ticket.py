# -*- coding: utf-8 -*-
"""
米游社「网页会话 → action_ticket」通道（逆向自 APK 2.119.2 + H5 账号 SDK）

关键点（踩过的坑）：
  1. 必须带 DS 签名头
  2. body 必须有 {"action_type": "..."}，只传 {} 会 -100
  3. **Cookie 必须整包发**（含 SERVERID / SERVERCORSID / DEVICEFP / _MHYUUID / aliyungf_tc），
     只发 cookie_token_v2 / ltoken_v2 那几颗一定 -100

用法：
  python mhy_action_ticket.py verify_for_component
  python mhy_action_ticket.py --list          # 跑一遍 action_type 能力矩阵
"""
import json
import sys

import mhy_qrlogin as M

URL = "https://passport-api.mihoyo.com/account/ma-cn-verifier/verifier/createActionTicketByCookieToken"


def load_cookie_jar(path="mhy_cookies.json"):
    ck = json.load(open(path, encoding="utf-8"))
    return ";".join("%s=%s" % (k, v) for k, v in ck.items())


def create_action_ticket(action_type, cookie_jar=None, client_type="2"):
    """返回 (retcode, data)"""
    cookie_jar = cookie_jar or load_cookie_jar()
    body = json.dumps({"action_type": action_type}, separators=(",", ":"))
    h = M.base_headers(client_type)
    h["Cookie"] = cookie_jar
    h["DS"] = M.make_ds(body)
    r, j = M.post(URL, h, body)
    return j.get("retcode"), j.get("data"), j.get("message")


ACTIONS = [
    "verify_for_component", "change_password", "update_realname", "disable_device_grant",
    "bind_email", "verify_by_priority", "lock_account", "bind_mobile", "rebind_mobile",
    "add_realname", "forget_password", "device_grant", "extinfo", "log_query", "bbs_landlord",
]


def main():
    cj = load_cookie_jar()
    if "--list" in sys.argv:
        print("%-26s %-7s %-8s %s" % ("action_type", "retcode", "status", "说明"))
        print("-" * 78)
        for a in ACTIONS:
            rc, data, msg = create_action_ticket(a, cj)
            st = ((data or {}).get("verify_info") or {}).get("status") if rc == 0 else ""
            print("%-26s %-7s %-8s %s" % (a, rc, st, (msg or "")[:36]))
        return

    at = sys.argv[1] if len(sys.argv) > 1 else "verify_for_component"
    rc, data, msg = create_action_ticket(at, cj)
    print("retcode:", rc, " message:", msg)
    if rc == 0:
        print(json.dumps(data, ensure_ascii=False, indent=2)[:1200])


if __name__ == "__main__":
    main()
