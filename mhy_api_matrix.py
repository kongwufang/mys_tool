# -*- coding: utf-8 -*-
"""用已登录的 cookie 批量验证 liver3rd 仓库里那批接口是否还活着"""
import json, sys
import requests

CK = json.load(open("mhy_cookies.json", encoding="utf-8"))
UID = CK.get("ltuid_v2") or CK.get("ltuid")
IMPORTANT = ("cookie_token", "ltoken", "ltuid", "ltmid", "account_id",
             "cookie_token_v2", "ltoken_v2", "ltuid_v2", "ltmid_v2", "account_id_v2")
COOKIE = ";".join("%s=%s" % (k, v) for k, v in CK.items() if k in IMPORTANT)

H = {
    "Cookie": COOKIE,
    "User-Agent": ("Mozilla/5.0 (Linux; Android 13; 2304FPN6DC) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/104.0.0.0 Mobile Safari/537.36 miHoYoBBS/2.71.1"),
    "x-rpc-client_type": "2",
    "x-rpc-app_version": "2.71.1",
    "x-rpc-device_id": "cb2b1a0a5d0e4bf1",
    "x-rpc-device_fp": "38d7efe8b7f79",
    "x-rpc-game_biz": "bbs_cn",
    "x-rpc-sys_version": "13",
    "x-rpc-channel": "miyousheluodi",
    "Referer": "https://app.mihoyo.com",
    "Accept": "*/*",
}

# 仓库里的接口（src_links.dart 里的）逐条验证
CASES = [
    # (名称, 方法, url, body/params)
    ("通知-回复", "GET", "https://api-takumi.mihoyo.com/notification/api/getUserNotifications?category=reply&page_size=5&last_id=0", None),
    ("通知-系统", "GET", "https://api-takumi.mihoyo.com/notification/api/getUserNotifications?category=system&page_size=5&last_id=0", None),
    ("画报 getSplash", "GET", "https://api-takumi.mihoyo.com/apihub/api/getSplash", None),
    ("首页 appHome(崩3)", "GET", "https://api-takumi.mihoyo.com/apihub/api/appHome?gids=1&page=1&page_size=5", None),
    ("推荐帖 getHomePageRecPosts", "GET", "https://api-takumi.mihoyo.com/post/api/getHomePageRecPosts?gids=2&sink_offset=-1&sink_origin_offset=0&table_offset=0&sink_page_size=3", None),
    ("版块 forumMain(甲板)", "GET", "https://api-takumi.mihoyo.com/apihub/api/forumMain?forum_id=1", None),
    ("版本配置 homePageGetGameConfigs", "GET", "https://api-takumi.mihoyo.com/reception/api/homePageGetGameConfigs?gid=2", None),
    ("游戏列表 getGameList", "GET", "https://api-takumi.mihoyo.com/apihub/api/getGameList", None),
    ("帖子列表 getForumPostList", "GET", "https://api-takumi.mihoyo.com/post/api/getForumPostList?forum_id=4&is_good=false&is_hot=false&last_id=&page_size=5&sort_type=1", None),
    ("帖子详情 getPostFull", "GET", "https://api-takumi.mihoyo.com/post/api/getPostFull?post_id=814553", None),
    ("分享配置 getShareConf", "GET", "https://api-takumi.mihoyo.com/apihub/api/getShareConf?entity_type=1&entity_id=814553", None),
    ("搜索帖子 searchPosts", "GET", "https://api-takumi.mihoyo.com/post/api/searchPosts?gids=2&keyword=%E9%9B%B7%E7%94%B5&last_id=&size=5", None),
    ("搜索综合 search", "GET", "https://api-takumi.mihoyo.com/apihub/api/search?gids=2&keyword=%E9%9B%B7%E7%94%B5&preview=true", None),
    ("搜索用户 searchUser", "GET", "https://api-takumi.mihoyo.com/user/api/searchUser?gids=2&keyword=%E7%88%B1&last_id=&size=5", None),
    ("搜索话题 searchTopic", "GET", "https://api-takumi.mihoyo.com/topic/api/searchTopic?gids=2&keyword=%E9%9B%B7&last_id=&size=5", None),
    ("评论 getPostReplies", "GET", "https://api-takumi.mihoyo.com/post/api/getPostReplies?post_id=814553&order_type=3&size=5&only_master=false&last_id=0&is_hot=true", None),
    ("子评论 getSubReplies", "GET", "https://api-takumi.mihoyo.com/post/api/getSubReplies?post_id=814553&floor_id=1&size=5&last_id=0", None),
    ("话题详情 getTopicFullInfo", "GET", "https://api-static.mihoyo.com/takumi/topic/api/getTopicFullInfo?id=57", None),
    ("话题帖子 getTopicPostList", "GET", "https://api-takumi.mihoyo.com/post/api/getTopicPostList?last_id=&list_type=UNKNOWN&page_size=5&topic_id=57", None),
    ("表情包 emoticon_set", "GET", "https://api-takumi.mihoyo.com/misc/api/emoticon_set", None),
    ("全部版块 getAllGamesForums", "GET", "https://api-takumi.mihoyo.com/apihub/api/getAllGamesForums", None),
    ("推荐用户 recommendActiveUserList", "GET", "https://api-community.mihoyo.com/community/user/Follow/recommendActiveUserList?last_id=0&page_size=5", None),
    ("关注流 querytimeline", "GET", "https://api-community.mihoyo.com/community/user/Follow/querytimeline?last_id=&page_size=5", None),
    ("IM getTIMSig", "GET", "https://api-takumi.mihoyo.com/chat/api/getTIMSig", None),
    ("聊天列表 getChatList", "GET", "https://api-takumi.mihoyo.com/chat/api/getChatList?last_id=0&size=20", None),
    ("新闻 getNewsList", "GET", "https://api-takumi.mihoyo.com/post/api/getNewsList?gids=1&page_size=5&last_id=0&type=2", None),
    ("隐私设置 userPrivacySetting", "GET", "https://api-takumi.mihoyo.com/user/wapi/userPrivacySetting", None),
    ("用户信息 getUserFullInfo", "GET", "https://api-takumi.mihoyo.com/user/api/getUserFullInfo?uid=%s" % UID, None),
    ("用户帖子 postList", "GET", "https://api-community.mihoyo.com/community/user/userPost/postList?uid=%s&last_id=-1&page_size=5" % UID, None),
    ("用户收藏 favoritePostList", "GET", "https://api-community.mihoyo.com/community/user/userPost/favoritePostList?uid=%s&last_id=-1&page_size=5" % UID, None),
    ("用户回复 replyList", "GET", "https://api-community.mihoyo.com/community/user/userPost/replyList?uid=%s&last_id=-1&page_size=5" % UID, None),
    ("任务状态 getUserMissionsState", "GET", "https://api-takumi.mihoyo.com/apihub/wapi/getUserMissionsState?app_id=1&point_sn=myb", None),
    ("签到 signIn", "POST", "https://api-takumi.mihoyo.com/apihub/sapi/signIn?gids=1", None),
    ("上传参数 getUploadParams", "GET", "https://api-takumi.mihoyo.com/apihub/sapi/getUploadParams?ext=png&md5=0123456789abcdef0123456789abcdef", None),
    ("B站视频", "GET", "https://api-takumi.mihoyo.com/apihub/api/getBiliBiliVideo?gids=1", None),
]

ok = fail = 0
print("uid =", UID)
print("%-30s %-8s %-7s %s" % ("接口", "HTTP", "retcode", "message"))
print("-" * 78)
for name, method, url, body in CASES:
    try:
        if method == "GET":
            r = requests.get(url, headers=H, timeout=20)
        else:
            r = requests.post(url, headers=H, timeout=20)
        try:
            j = r.json()
            rc = j.get("retcode")
            msg = str(j.get("message"))[:40]
            if rc == 0:
                ok += 1
                flag = "OK "
            else:
                fail += 1
                flag = "x  "
        except Exception:
            rc, msg, flag = "?", r.text[:40], "?  "
            fail += 1
        print("%-30s %-8s %-7s %s %s" % (name, r.status_code, rc, flag, msg))
    except Exception as e:
        print("%-30s 异常 %s" % (name, str(e)[:50]))
        fail += 1
print("-" * 78)
print("可用 %d 条 / 失效 %d 条" % (ok, fail))
