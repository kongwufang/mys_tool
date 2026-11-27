# -*- coding: utf-8 -*-
"""
米游社 Token 管理器（持久化 + 刷新）

模型（逆向自 APK LoginManager / 实测验证）：
    stoken        token_type=1   长效，登录时拿到
        │  POST account/ma-cn-session/app/exchange  dst_token_type=2
        ├────────────► ltoken        token_type=2   短效
        │  POST account/ma-cn-session/app/exchange  dst_token_type=4
        └────────────► cookie_token  token_type=4   短效

stoken 不能刷新（任意 → token_type 1 都是 -3001），只能重新登录。
所以持久化 = 存 stoken，用的时候现换 ltoken / cookie_token。

所有数据落在同目录 data.json（见 mhy_store.py）。
"""
import json
import sys
import time

import requests

import mhy_app_login as L
import mhy_store

DEFAULT_TTL = 600

EXCHANGE_URL = "https://passport-api.mihoyo.com/account/ma-cn-session/app/exchange"
VERIFY_LTOKEN_URL = "https://passport-api.mihoyo.com/account/ma-cn-session/web/verifyLtoken"

UA_APP = ("Mozilla/5.0 (Linux; Android 13; 2304FPN6DC) AppleWebKit/537.36 (KHTML, like Gecko) "
          "Chrome/104.0.0.0 Mobile Safari/537.36 miHoYoBBS/2.119.2")


class TokenError(Exception):
    pass


class TokenManager:
    def __init__(self, ttl=None):
        self.data = mhy_store.load()
        self.account = self.data.get("account") or {}
        self.tokens = self.data.get("tokens") or {}
        self.ttl = ttl if ttl is not None else (self.data.get("settings") or {}).get("ttl", DEFAULT_TTL)

    # ---------- 基本属性 ----------
    @property
    def stoken(self):
        return self.account.get("stoken")

    @property
    def mid(self):
        return self.account.get("mid")

    @property
    def aid(self):
        return self.account.get("aid")

    def has_stoken(self):
        return bool(self.stoken and self.mid)

    def reload(self):
        self.data = mhy_store.load()
        self.account = self.data.get("account") or {}
        self.tokens = self.data.get("tokens") or {}
        return self

    # ---------- exchange ----------
    def _post(self, url, payload, cookie=None):
        body = json.dumps(payload, separators=(",", ":"))
        h = L.headers()
        h["DS"] = L.make_ds(body)
        h["User-Agent"] = UA_APP
        if cookie:
            h["Cookie"] = cookie
        r = requests.post(url, headers=h, data=body.encode(), timeout=25)
        try:
            return r, r.json()
        except Exception:
            return r, {"_raw": r.text[:200]}

    def exchange(self, dst_type):
        """stoken -> 短效 token；dst_type: 2=ltoken, 4=cookie_token"""
        if not self.has_stoken():
            raise TokenError("没有 stoken，先登录")
        payload = {"src_token": {"token": self.stoken, "token_type": 1},
                   "mid": self.mid, "dst_token_type": dst_type}
        r, j = self._post(EXCHANGE_URL, payload)
        rc = j.get("retcode")
        if rc != 0:
            raise TokenError("exchange 失败 retcode=%s %s" % (rc, j.get("message")))
        d = j.get("data") or {}
        tok = (d.get("token") or {}).get("token")
        if not tok:
            raise TokenError("exchange 没有返回 token")
        return tok, d.get("user_info") or {}

    def refresh(self):
        """换一批新的 ltoken + cookie_token 并写回 data.json"""
        ltoken, ui = self.exchange(2)
        cookie_token, _ = self.exchange(4)
        now = int(time.time())
        self.tokens = {
            "ltoken": ltoken,
            "cookie_token": cookie_token,
            "fetched_at": now,
            "fetched_at_str": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now)),
            "mid": self.mid,
            "aid": self.aid,
        }
        if ui:
            self.tokens["user_info"] = {k: ui.get(k) for k in
                                        ("aid", "mid", "mobile", "realname", "area_code", "is_adult")}
        self.data["tokens"] = self.tokens
        mhy_store.save(self.data)
        return self.tokens

    # ---------- 使用 ----------
    def age(self):
        ts = self.tokens.get("fetched_at") or 0
        return int(time.time()) - ts if ts else 10 ** 9

    def is_fresh(self):
        return bool(self.tokens.get("ltoken")) and self.age() < self.ttl

    def ensure(self, force=False):
        if force or not self.is_fresh():
            self.refresh()
        return self.tokens

    def cookie_header(self, force=False):
        t = self.ensure(force)
        return ("cookie_token=%s;ltoken=%s;account_id=%s;ltuid=%s;ltmid=%s"
                % (t["cookie_token"], t["ltoken"], self.aid, self.aid, self.mid))

    def cookie_v2(self, force=False):
        t = self.ensure(force)
        return ("cookie_token_v2=%s;ltoken_v2=%s;account_id_v2=%s;ltuid_v2=%s;ltmid_v2=%s"
                % (t["cookie_token"], t["ltoken"], self.aid, self.aid, self.mid))

    # ---------- 校验 ----------
    def check(self):
        if not self.has_stoken():
            return False, False
        try:
            self.refresh()
        except TokenError:
            return False, False
        ltoken_ok = False
        body = "{}"
        h = L.headers()
        h["DS"] = L.make_ds(body)
        h["Cookie"] = "ltoken=%s;ltuid=%s" % (self.tokens["ltoken"], self.aid)
        try:
            r = requests.post(VERIFY_LTOKEN_URL, headers=h, data=body.encode(), timeout=20)
            ltoken_ok = r.json().get("retcode") == 0
        except Exception:
            pass
        return True, ltoken_ok

    def status(self):
        return {
            "data_file": mhy_store.data_path(),
            "aid": self.aid,
            "mid": self.mid,
            "stoken": (self.stoken[:36] + "…") if self.stoken else None,
            "ltoken": (self.tokens.get("ltoken") or "")[:36] + "…" if self.tokens.get("ltoken") else None,
            "cookie_token": (self.tokens.get("cookie_token") or "")[:36] + "…"
                            if self.tokens.get("cookie_token") else None,
            "fetched_at": self.tokens.get("fetched_at_str"),
            "age_sec": self.age() if self.tokens.get("fetched_at") else None,
            "ttl_sec": self.ttl,
        }


def main():
    args = sys.argv[1:]
    tm = TokenManager()
    if not tm.has_stoken():
        print("data.json 里没有 stoken，先运行主程序登录")
        print("存储位置:", mhy_store.data_path())
        return
    cmd = args[0] if args else "show"
    if cmd == "refresh":
        try:
            t = tm.refresh()
            print("[+] 已刷新 ->", mhy_store.data_path())
            print("    ltoken       =", t["ltoken"][:44], "...")
            print("    cookie_token =", t["cookie_token"][:44], "...")
            print("    时间         =", t["fetched_at_str"])
        except TokenError as e:
            print("[-]", e)
    elif cmd == "check":
        s, l = tm.check()
        print("stoken      :", "有效" if s else "失效（需要重新登录）")
        print("ltoken      :", "有效" if l else "无效")
    else:
        for k, v in tm.status().items():
            print("%-14s %s" % (k, v))


if __name__ == "__main__":
    main()
