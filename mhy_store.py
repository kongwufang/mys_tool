# -*- coding: utf-8 -*-
"""
统一配置 / 凭证存储：同目录下的 data.json

打包成 exe 后，data.json 就在 exe 旁边；源码运行时就在脚本目录。

结构：
{
  "account": {"aid": "...", "mid": "...", "stoken": "v2_..."},
  "tokens":  {"ltoken": "...", "cookie_token": "...", "fetched_at": 1795794xxx,
              "fetched_at_str": "...", "user_info": {...}},
  "settings": {"ttl": 600, "auto_refresh": true},
  "meta": {"created_at": ..., "updated_at": ...}
}
"""
import json
import os
import sys
import time

DATA_NAME = "data.json"

DEFAULT_SETTINGS = {"ttl": 600, "auto_refresh": True}


def base_dir():
    """打包后 = exe 所在目录；源码运行 = 模块所在目录"""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def data_path():
    return os.path.join(base_dir(), DATA_NAME)


def _empty():
    return {"account": {}, "tokens": {}, "settings": dict(DEFAULT_SETTINGS),
            "meta": {"created_at": int(time.time())}}


def load():
    p = data_path()
    if os.path.exists(p):
        try:
            d = json.load(open(p, encoding="utf-8"))
            d.setdefault("account", {})
            d.setdefault("tokens", {})
            s = d.setdefault("settings", {})
            for k, v in DEFAULT_SETTINGS.items():
                s.setdefault(k, v)
            d.setdefault("meta", {})
            return d
        except Exception:
            # 文件坏了：备份后重建
            try:
                os.replace(p, p + ".bak")
            except Exception:
                pass
    d = _empty()
    # 首次运行：先把旧的分散文件迁移进来
    _migrate(d)
    # 仍然没有文件 -> 落一个空骨架，让用户知道配置在哪
    if not os.path.exists(p):
        save(d)
    return d


def save(d):
    d.setdefault("meta", {})
    d["meta"]["updated_at"] = int(time.time())
    p = data_path()
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)
    try:
        os.chmod(p, 0o600)
    except Exception:
        pass


def _migrate(d):
    """把 stoken.json / tokens.json 的老数据搬进 data.json"""
    changed = False
    sp = os.path.join(base_dir(), "stoken.json")
    tp = os.path.join(base_dir(), "tokens.json")
    if os.path.exists(sp):
        try:
            s = json.load(open(sp, encoding="utf-8"))
            if s.get("stoken"):
                d["account"] = {"aid": s.get("aid"), "mid": s.get("mid"),
                                "stoken": s.get("stoken")}
                changed = True
        except Exception:
            pass
    if os.path.exists(tp):
        try:
            t = json.load(open(tp, encoding="utf-8"))
            if t.get("ltoken"):
                d["tokens"] = t
                changed = True
        except Exception:
            pass
    if changed:
        save(d)


# ---------------- 便捷访问 ----------------
def get_account():
    return load().get("account") or {}


def set_account(stoken, mid, aid):
    d = load()
    d["account"] = {"aid": aid, "mid": mid, "stoken": stoken}
    save(d)
    return d


def has_account():
    a = get_account()
    return bool(a.get("stoken") and a.get("mid"))


def get_tokens():
    return load().get("tokens") or {}


def set_tokens(tokens):
    d = load()
    d["tokens"] = tokens
    save(d)


def get_settings():
    return load().get("settings") or dict(DEFAULT_SETTINGS)


if __name__ == "__main__":
    d = load()
    a = d.get("account") or {}
    t = d.get("tokens") or {}
    print("data.json :", data_path())
    print("aid       :", a.get("aid"))
    print("mid       :", a.get("mid"))
    st = a.get("stoken") or ""
    print("stoken    :", (st[:40] + "…") if st else None)
    lt = t.get("ltoken") or ""
    print("ltoken    :", (lt[:40] + "…") if lt else None)
    print("刷新时间  :", t.get("fetched_at_str"))
    print("settings  :", d.get("settings"))
