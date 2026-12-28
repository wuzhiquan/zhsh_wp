# -*- coding: utf-8 -*-
"""
账号物品整理 v1.1 · 多账号背包物品查看 + 挂刷辅助（纯 HTTP）
====================================================================
  · 每人一个「用户URL」（任意游戏页面URL即可, 自动导航到【我的背包】）
  · 读取: 负重(当前/上限) · 银贝 · 铜贝
  · 读取: 道具 / 药品 / 宝石 三个页签, 自动翻完所有页并合并(同名物品数量相加)
  · 界面: 「汇总」(跨账号合并) + 「单独账号」(单号明细) 两个视图, 均可模糊查询
  · 赠送: 单独账号视图点「赠送给」→ 填数量(≤持有, ≤1000), 后台走游戏内赠送流程
    (好友→查找玩家→赠送物品→核实赠送人→提交→检测负重不足), 宝石类不可赠送
  · 挂刷辅助: 顶栏「挂刷辅助」按当前选中账号打开弹框, 按攻击频率统一节奏
    遇怪URL(留空默认识别URL)→点怪→点攻击→结算点「继续」/「继续战斗」(计1只)→继续点怪;
    没怪则刷新; 可选万能药(按「你状态」匹配)与定时「启用卖装/修装」(自动走铁匠铺流程后回遇怪URL)。
    每账号独立保存上次配置, 关闭弹框自动停止, 统计击杀不写日志。
数据落到 数据/背包数据.json; 账号落到 配置/账号物品整理配置.json;
挂刷配置落到 配置/挂刷辅助配置.json。
(版本号唯一出处见下方 APP_VER 常量)
"""

import os
import re
import sys
import json
import time
import html as html_mod
import threading
import functools
import csv
from datetime import datetime
from urllib.parse import urlencode

import requests
try:
    import urllib3
    from urllib3.exceptions import InsecureRequestWarning
    urllib3.disable_warnings(InsecureRequestWarning)
except Exception:
    pass

try:
    from PyQt5.QtWidgets import (
        QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
        QLabel, QPushButton, QLineEdit, QMessageBox, QFrame, QSizePolicy,
        QButtonGroup, QStackedWidget, QTableWidget, QTableWidgetItem,
        QHeaderView, QAbstractItemView, QListWidget, QListWidgetItem,
        QProgressBar, QDialog, QFileDialog, QSpinBox, QTextEdit, QCheckBox)
    from PyQt5.QtCore import Qt, QThread, pyqtSignal, QSize
    from PyQt5.QtGui import QColor, QFont, QTextCursor
    HAS_GUI = True
except Exception:
    HAS_GUI = False

# ============================================================
# 版本 / 常量
# ============================================================
APP_VER = "1.1"
APP_BUILD = "2026-12-22"
CATS = ("道具", "药品", "宝石")

CHANGELOG = """\
【v1.1】2026-12-28
· 挂刷辅助支持多账号同时挂刷：A账号挂刷中时，切换到B账号再点「挂刷辅助」可新开弹框并行挂刷；
  同一账号仍最多一个弹框（运行中再点只置前已开弹框）；去掉「请先停止后再切换账号」的限制。
· 移动端与设计页保持不变。

【v1.1】2026-12-22
· 新增「挂刷辅助」：顶栏「删除账号」后增加入口，按当前选中账号弹出配置与击杀统计面板。
  遇怪URL（留空默认识别URL）→地图页模糊匹配怪物名→点攻击→结算点击「继续」/「继续战斗」计1只→继续点怪；
  找不到怪物一直刷新页面；攻击与刷新统一使用设置的攻击频率。
· 支持启用万能药（按英文 ; 分隔的触发状态，在「你状态」段匹配；不启用则完全不消耗万能药）
  与启用卖装/修装（按「每隔N分钟」自动走 城内地图→铁匠铺→铁匠→装备出售→一键卖出白装
  →返回游戏/无可卖时多一次返回→铁匠→修理装备→一键修理装备，最后直接访问遇怪URL）。
· 点击「开始挂刷」即保存该账号配置，运行中修改不生效，停止后修改再开始才生效；
  关闭弹框自动停止；每账号单独存储上次配置；仅显示击杀统计，不写日志。
· 同步移动端：汇总页去掉「删除账号」、更新数据改为次按钮样式；单独账号页去掉「全部读取」，
  挪入「删除账号」并新增「挂刷辅助」。

【v1.0】2026-12-20
· 首版: 从「简易低级副本1.0」改造为多账号背包物品查看工具。
· 只读: 负重 / 银贝 / 铜贝 + 道具 / 药品 / 宝石 三个页签, 自动翻完所有页合并。
· 视图: 「汇总」(跨账号合并, KPI可点弹明细) + 「单独账号」(单号明细)。
· 两视图均支持分类切换(道具/药品/宝石)与模糊查询(物品名/账号/标记)。
· 汇总页「读取全部账号数据」一键重读所有账号。
· 导出当前表为 CSV。
· 移除: 打副本 / 挂机 / 修装URL / 工具栏 / 清空已打记录 / 飞书通知 / 副本引擎。
· 赠送: 单独账号表点其他账号→填数量(≤持有且≤1000), 后台走游戏内赠送流程;
  核实赠送人、检测好友负重不足、不可赠物品提示; 成功后自动重读本号。宝石类不可赠送。
"""

BASE_PATH = "http://zh.mxsjol.xin:8092/game/g.g"
HOST = "http://zh.mxsjol.xin:8092"
HEADERS = {
    'User-Agent': ('Mozilla/5.0 (SymbianOS/9.4; Series60/5.0 Nokia5800XpressMusic/51.2.007; '
                   'Profile/MIDP-2.1 Configuration/CLDC-1.1) AppleWebKit/413 '
                   '(KHTML, like Gecko) Safari/413'),
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
}

# 出网闸门: 同一时刻只放一个请求, 两次请求至少隔 REQ_MIN_GAP 秒(服务器盯瞬时并发)
REQ_GATE = threading.Lock()
REQ_LAST = [0.0]
REQ_MIN_GAP = 0.02
REQ_GAP_MIN = 0.010
REQ_GAP_MAX = 0.040
REQ_CLEAN_STREAK = [0]


def req_backoff():
    global REQ_MIN_GAP
    REQ_MIN_GAP = min(REQ_GAP_MAX, REQ_MIN_GAP * 1.5)
    REQ_CLEAN_STREAK[0] = 0


def req_recover():
    global REQ_MIN_GAP
    REQ_CLEAN_STREAK[0] += 1
    if REQ_CLEAN_STREAK[0] >= 50:
        REQ_MIN_GAP = max(REQ_GAP_MIN, REQ_MIN_GAP - 0.002)
        REQ_CLEAN_STREAK[0] = 0


def gated_request(sess, method, url, timeout=15, **kw):
    """按全局闸门发一次请求: 锁内占时间槽, 锁外睡满间隔再发。"""
    with REQ_GATE:
        now = time.time()
        wait = REQ_MIN_GAP - (now - REQ_LAST[0])
        REQ_LAST[0] = max(now, REQ_LAST[0]) + REQ_MIN_GAP
    if wait > 0:
        time.sleep(wait)
    r = sess.request(method, url, timeout=timeout, verify=False, **kw)
    try:
        if is_throttled(getattr(r, "text", "") or ""):
            req_backoff()
        else:
            req_recover()
    except Exception:
        pass
    return r


def gated_get(sess, url, timeout=15):
    return gated_request(sess, "GET", url, timeout)


def new_session():
    s = requests.Session()
    s.headers.update(HEADERS)
    try:
        from requests.adapters import HTTPAdapter
        ad = HTTPAdapter(pool_connections=4, pool_maxsize=4, max_retries=0)
        s.mount("http://", ad)
        s.mount("https://", ad)
    except Exception:
        pass
    return s


# ============================================================
# 目录 / JSON / 日志 (崩溃只写本地日志, 不推任何外部)
# ============================================================
def base_dir():
    return os.path.dirname(os.path.abspath(__file__))


def _sub_dir(name):
    p = os.path.join(base_dir(), name)
    try:
        os.makedirs(p, exist_ok=True)
    except Exception:
        p = base_dir()
    return p


def cfg_dir():
    return _sub_dir("配置")


def data_dir():
    return _sub_dir("数据")


def log_dir():
    return _sub_dir("日志")


def _json_read(path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _json_write(path, d, indent=None):
    """原子写 JSON(先写 .tmp 再 os.replace)。"""
    try:
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=indent)
        os.replace(tmp, path)
    except Exception:
        pass


def _safe_name(s):
    return re.sub(r'[\\/:*?"<>|\s]+', "_", str(s or ""))[:40] or "x"


def log_path():
    return os.path.join(log_dir(), "账号物品整理日志.log")


def account_log_path(name):
    """个人账号日志: 日志/{账号名}.log"""
    return os.path.join(log_dir(), "%s.log" % _safe_name(name))


def account_log(name, line):
    """追加一条到个人账号日志(只记录赠送等操作)。"""
    try:
        with open(account_log_path(name), "a", encoding="utf-8") as f:
            f.write("[%s] %s\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), line))
    except Exception:
        pass


def account_log_read(name, max_lines=300):
    """读个人账号日志最后 max_lines 行(新→旧反转, 供界面显示)。"""
    try:
        with open(account_log_path(name), "r", encoding="utf-8") as f:
            lines = f.read().splitlines()
        return list(reversed(lines[-max_lines:]))
    except Exception:
        return []


def _app_log(line):
    try:
        with open(log_path(), "a", encoding="utf-8") as f:
            f.write("[%s] %s\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), line))
    except Exception:
        pass


# 崩溃兜底: 只写本地日志
def _crash_record(type_=None, value=None, tb=None):
    try:
        import traceback
        with open(os.path.join(log_dir(), "crash.log"), "a", encoding="utf-8") as f:
            f.write("\n=== " + time.strftime("%Y-%m-%d %H:%M:%S") + " ===\n")
            if type_ is None:
                traceback.print_exc(file=f)
            else:
                traceback.print_exception(type_, value, tb, file=f)
    except Exception:
        pass


def _hook_main(type_, value, tb):
    _crash_record(type_, value, tb)
    try:
        import traceback
        traceback.print_exception(type_, value, tb)
    except Exception:
        pass


def _hook_thread(args):
    _crash_record(args.exc_type, args.exc_value, args.exc_traceback)


sys.excepthook = _hook_main
try:
    threading.excepthook = _hook_thread
except Exception:
    pass


# ============================================================
# 页面解析工具
# ============================================================
ANCHOR_RE = re.compile(
    r'<a\b[^>]*?\bhref\s*=\s*(?:"([^"]*)"|\'([^\']*)\'|([^\s>]+))[^>]*>(.*?)</a>',
    re.I | re.S)
_BROADCAST_RE = re.compile(r"<div\s+id\s*=\s*['\"]top['\"][^>]*>.*?</div>", re.I | re.S)
_CHARSET_RE = re.compile(r'charset\s*=\s*["\']?\s*([\w\-]+)', re.I)


def strip_broadcast(s):
    return _BROADCAST_RE.sub(" ", s or "")


def strip_tags(s):
    s = re.sub(r'<(script|style)\b[^>]*>.*?</\1>', ' ', s or '', flags=re.I | re.S)
    s = re.sub(r'<[^>]+>', ' ', s)
    s = html_mod.unescape(s)
    return re.sub(r'\s+', ' ', s)


def strip_html(s):
    return re.sub(r"<[^>]+>", "", s).strip()


def page_text(page):
    s = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", page or "", flags=re.I | re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s)).strip()


@functools.lru_cache(maxsize=16)
def _anchor_pairs(page):
    out = []
    for m in ANCHOR_RE.finditer(page or ''):
        href = (m.group(1) or m.group(2) or m.group(3) or '').strip()
        txt = strip_tags(m.group(4)).strip()
        if href and txt:
            out.append((txt, href))
    return tuple(out)


def extract_anchors(page):
    return [{'text': t, 'href': h} for t, h in _anchor_pairs(page)]


def resolve(href):
    if not href:
        return BASE_PATH
    if href.startswith('http://') or href.startswith('https://'):
        return href
    if href.startswith('?'):
        return BASE_PATH + href
    if href.startswith('/'):
        return HOST + href
    return BASE_PATH + href


def url_token(u):
    from urllib.parse import urlparse, parse_qsl
    try:
        for k, v in parse_qsl(urlparse(u or "").query, keep_blank_values=True):
            if k.lower() == "cmd" and v:
                return v
    except Exception:
        pass
    return (u or "").strip()


def is_throttled(page):
    return ("战斗机" in (page or "")) or ("反应不过来" in (page or ""))


def decode_page(r):
    """按 utf-8 → 声明charset → gb18030 → 启发式 解码, 并丢掉页顶世界播报。"""
    body = r.content or b""
    m = _CHARSET_RE.search(r.headers.get("Content-Type") or "")
    cands = ["utf-8", m.group(1) if m else "", "gb18030", r.apparent_encoding or ""]
    for enc in cands:
        if not enc:
            continue
        try:
            raw = body.decode(enc)
            out = strip_broadcast(raw)
            # 兜底: 剥播报误删正文时退回完整解码页
            return raw if ("<a" not in out and "<a" in raw) else out
        except (LookupError, UnicodeDecodeError):
            continue
    raw = body.decode("utf-8", "replace")
    out = strip_broadcast(raw)
    return raw if ("<a" not in out and "<a" in raw) else out


_HREF = r"href=[\"']?([^\"'>\s]+)[\"']?"
_SIMPLE_ANCHOR_RE = re.compile(r"<a[^>]*" + _HREF + r"[^>]*>(.*?)</a>", re.S)


@functools.lru_cache(maxsize=16)
def _simple_anchors(page):
    out = []
    for m in _SIMPLE_ANCHOR_RE.finditer(page or ""):
        out.append((strip_html(m.group(2)), m.group(1)))
    return tuple(out)


def find_exact_anchor(page, text):
    for raw, href in _simple_anchors(page):
        if raw.strip() == text:
            return text, href
    return None


# ============================================================
# 挂刷辅助 · 页面解析工具（参考「简易挂机2.5」的战斗判定口径）
# ============================================================
DEAD_HREF = ("javascript:", "mailto:", "#")
# 地图页里这些是导航/路口/功能按钮, 不能当成怪物去模糊匹配
NAV_SKIP_WORDS = (
    "返回游戏", "返回", "继续", "状态", "物品", "装备", "刷新", "帮助", "聊天",
    "排行", "军团", "好友", "宠物", "队伍", "任务", "查看", "下一页", "上一页",
    "返回上页", "跳转", "确定", "取消", "关闭", "攻击", "撤退", "撤离", "使用",
    "万能药", "神圣药水", "体力宝", "养牛场", "花场", "城内地图", "登录", "传送",
    "离开", "小M报时", "交易", "地图", "背包", "系统", "设置",
)


def is_dead_href(href):
    return (not href) or href.strip().lower().startswith(DEAD_HREF)


def find_attack(page):
    """精确匹配「攻击」——避开「开始自动攻击」。"""
    a = find_exact_anchor(page, "攻击")
    return a[1] if a else None


# 结算页的继续类按钮: 点击其中任意一个即记 1 只击杀
CONTINUE_WORDS = ("继续", "继续战斗")


def find_continue_anchor(page):
    """找结算页的「继续」/「继续战斗」链接(必须有效 href), 返回 (text, href) 或 None。"""
    anchors = [(raw.strip(), href) for raw, href in _simple_anchors(page)
               if raw.strip() and not is_dead_href(href)]
    for word in CONTINUE_WORDS:
        for t, href in anchors:
            if t == word or t.rstrip("!！。. ") == word:
                return t, href
    return None


def find_anchor(page, *keys, mode="any"):
    """按链接文字包含匹配找锚点, 返回 (text, href) 或 None。"""
    ks = [k for k in keys if k]
    if not ks:
        return None
    for raw, href in _simple_anchors(page):
        t = raw.strip()
        if not t or is_dead_href(href):
            continue
        if mode == "and":
            if all(k in t for k in ks):
                return t, href
        elif any(k in t for k in ks):
            return t, href
    return None


def my_bad_status(page, tokens=None):
    """只在「你状态:(...)」这一段里找负面状态; tokens 为空时用默认 诅咒/虚弱/制裁 5~10。"""
    txt = page_text(page)
    m = re.search(r"你状态\s*[:：][^（(]{0,10}[（(]([^)）]*)[)）]", txt)
    seg = m.group(1) if m else ""
    if not seg:
        return ""
    if tokens:
        for tk in tokens:
            if tk and tk in seg:
                return tk
        return ""
    for w in ("诅咒", "虚弱", "制裁"):
        for lv in range(5, 11):
            mark = "%s%d" % (w, lv)
            if mark in seg:
                return mark
    return ""


def parse_status_tokens(text):
    """把用户输入的触发状态按英文 ; 拆成列表(兼容中文分号/换行)。"""
    return [s.strip() for s in re.split(r"[;；\r\n]+", text or "") if s.strip()]


def _segment(page, start, end):
    """截取两个标记之间的 HTML 片段(用于限定怪物所在区间)。"""
    i = (page or "").find(start)
    if i < 0:
        return ""
    i += len(start)
    j = (page or "").find(end, i) if end else -1
    return page[i:j] if j > 0 else page[i:]


def find_monster_link(page, name):
    """按怪物名模糊匹配, 优先在普通地图页「你看到…请选择路口」区间内找。

    0) 普通地图页(有「你看到…请选择路口」): 只在此区间点怪, 区间内没有就返回 None 去刷新,
       绝不误点「山边/紫石林」等路口或底部功能导航;
    1) 非此结构的页面(如活动页): 全页先排除含导航词的链接;
    2) 再放宽为只排除文字本身即导航词, 兼容带状态后缀的怪物(如「圣战使者 (虚弱)」)。
    """
    want = (name or "").strip().lower()
    if not want:
        return None
    seg = _segment(page, "你看到", "请选择路口") or _segment(page, "你看到", "请选择")
    if seg:
        for t, href in _simple_anchors(seg):
            t = t.strip()
            if not t or is_dead_href(href):
                continue
            if any(k in t for k in NAV_SKIP_WORDS):
                continue
            if want in t.lower():
                return t, href
        return None
    anchors = [(raw.strip(), href) for raw, href in _simple_anchors(page)
               if raw.strip() and not is_dead_href(href)]
    for t, href in anchors:
        if any(k in t for k in NAV_SKIP_WORDS):
            continue
        if want in t.lower():
            return t, href
    for t, href in anchors:
        if t in NAV_SKIP_WORDS:
            continue
        if want in t.lower():
            return t, href
    return None


def is_grinding_anomaly(page):
    """异常页判定: 防刷/网络异常/野怪消失/受伤阵亡/押镖锁等。

    注意: 「阵亡」不能单字词命中——活动规则/聊天里常有「超时或阵亡后不能再次进入」
    这类说明文字; 死亡/受伤提示必须无「攻击」按钮且非结算页才判定。
    """
    t = page_text(page)
    if (
        is_throttled(page)
        or "网络异常" in t or "正在授权" in t
        or "野怪不存在" in t or "已消失" in t
        or "押镖期间" in t
    ):
        return True
    if find_attack(page) or "你战胜了" in t or find_continue_anchor(page):
        return False
    return ("你已经阵亡" in t or "你已阵亡" in t or "已经受伤" in t or "请先治疗" in t)


# ------------------------------------------------------------
# 牛头山挂刷 · 页面解析（特殊地图: 入口+12层, 每层主干/东侧/西侧共3张图）
# ------------------------------------------------------------
NT_ROTATION = ((10, "t"), (10, "e"), (10, "w"), (11, "t"), (11, "e"), (11, "w"),
               (12, "t"), (12, "e"), (12, "w"))
NT_POS_NAME = {"t": "主干", "e": "东侧", "w": "西侧"}
# 路口链接: 「北：牛头山十一层」等（「北：」为纯文本, 层名是链接）
NT_DIR_ANCHOR_RE = re.compile(
    r"([东南西北])\s*[：:]\s*<a[^>]*?href\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))[^>]*>(.*?)</a>",
    re.I | re.S,
)


def nt_layer_num(text):
    """「牛头山十一层」→ 11；「牛头山入口」→ 0；解析失败 → -1。"""
    t = strip_html(text or "").replace(" ", "").replace("　", "")
    if t.startswith("牛头山入口"):
        return 0
    m = re.match(r"^牛头山([一二三四五六七八九十]{1,2})层", t)
    if not m:
        return -1
    cn = m.group(1)
    digits = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5,
              "六": 6, "七": 7, "八": 8, "九": 9}
    if cn == "十":
        return 10
    if cn.startswith("十"):
        return 10 + digits.get(cn[1:], 0)
    if cn.endswith("十"):
        return digits.get(cn[0], 0) * 10
    return digits.get(cn, -1)


def nt_parse_dirs(page):
    """解析「请选择路口」之后的路口链接: {方向: (目标层号, href)}。"""
    seg = _segment(page, "请选择路口", None)
    dirs = {}
    for m in NT_DIR_ANCHOR_RE.finditer(seg or ""):
        d = m.group(1)
        href = (m.group(2) or m.group(3) or m.group(4) or "").strip()
        layer = nt_layer_num(m.group(5))
        if href and d not in dirs and layer >= 0:
            dirs[d] = (layer, href)
    return dirs


def nt_parse_pos(dirs):
    """由路口推断当前位置: 返回 (层号, 't'|'e'|'w') 或 None。

    主干图必有 北(上一层)/南(下一层) 之一; 东西侧图只有一个出口
    （出口向东 → 当前在西侧, 出口向西 → 当前在东侧）。"""
    if "北" in dirs or "南" in dirs:
        if "北" in dirs:
            layer = dirs["北"][0]
            if layer == 1:
                return 0, "t"      # 北→一层 是「牛头山入口」
            return layer - 1, "t"
        return dirs["南"][0] + 1, "t"
    if "东" in dirs and "西" in dirs:
        return None
    if "东" in dirs:
        return dirs["东"][0], "w"
    if "西" in dirs:
        return dirs["西"][0], "e"
    return None


def nt_monsters(page):
    """「你看到…请选择路口」区间的怪物链接列表（排除导航词）。"""
    seg = _segment(page, "你看到", "请选择路口") or _segment(page, "你看到", "请选择")
    if not seg:
        return []
    out = []
    for t, href in _simple_anchors(seg):
        t = t.strip()
        if not t or is_dead_href(href):
            continue
        if any(k in t for k in NAV_SKIP_WORDS):
            continue
        out.append((t, href))
    return out


# ============================================================
# 背包读取核心
# ============================================================
def fetch(sess, url):
    return decode_page(gated_get(sess, url))


def reach_bag(sess, url):
    """从任意游戏页导航到【我的背包】页。"""
    p = fetch(sess, url)
    for _ in range(5):
        if "我的背包" in p:
            return p
        a = find_exact_anchor(p, "物品")
        if a:
            p = fetch(sess, resolve(a[1]))
            if "我的背包" in p:
                return p
        back = find_exact_anchor(p, "返回游戏") or find_exact_anchor(p, "返回")
        if not back:
            break
        p = fetch(sess, resolve(back[1]))
    return p if "我的背包" in p else None


def bag_meta(page):
    """解析 负重 / 银贝 / 铜贝。"""
    t = page_text(page)
    num = lambda x: int(x.replace(",", "").replace("，", ""))
    w = re.search(r'负重\s*[:：]\s*([\d,，]+)\s*/\s*([\d,，]+)', t)
    s = re.search(r'银贝\s*[:：]\s*([\d,，]+)', t)
    c = re.search(r'铜贝\s*[:：]\s*([\d,，]+)', t)
    return {
        "weight_cur": num(w.group(1)) if w else None,
        "weight_max": num(w.group(2)) if w else None,
        "silver": num(s.group(1)) if s else None,
        "copper": num(c.group(1)) if c else None,
    }


def bag_tabs(page):
    """取页签栏里各页签的链接(当前页签是纯文本, 其余是链接)。"""
    out = {}
    for m in re.finditer(r'【([^【】]*)】', page or '', re.S):
        seg = m.group(1)
        if "药品" in seg and "宝石" in seg:
            for t, h in _anchor_pairs(seg):
                if t in ("装备", "道具", "药品", "宝石", "时装", "羽翼", "卡片"):
                    out[t] = h
            break
    return out


def bag_items(page):
    """解析当前页物品行 -> [{name, qty}]。数量是名称里的 xN 后缀。"""
    m = re.search(r'【([^【】]*药品[^【】]*)】', page or '', re.S)
    if not m:
        return []
    start = m.end()
    em = re.search(r'(下一页|<form|跳转到第)', page[start:], re.S)
    seg = page[start:start + em.start()] if em else page[start:start + 10000]
    out = []
    # 翻页/跳转等系统导航锚点, 不是物品
    NAV = {"上一页", "下一页", "返回上页", "返回游戏", "返回", "跳转", "跳转到第",
           "确定", "首页", "末页", "上一页", "下一页", "重置", "提交"}
    for t, _h in _anchor_pairs(seg):
        t = t.strip()
        if not t or t in NAV:
            continue
        mm = re.match(r'^(.*?)[x×](\d+)$', t)
        if mm:
            out.append({"name": mm.group(1).strip(), "qty": int(mm.group(2))})
        else:
            out.append({"name": t, "qty": 1})
    return out


def bag_next(page):
    a = find_exact_anchor(page, "下一页")
    return a[1] if a else None


def bag_pages(page):
    m = re.search(r'\((\d+)\s*/\s*(\d+)\)', page or '')
    return (int(m.group(1)), int(m.group(2))) if m else (1, 1)


def read_bag(url, log=lambda s: None):
    """读一个账号的完整背包: 概览 + 三页签全页合并。"""
    sess = new_session()
    page = reach_bag(sess, url)
    if not page:
        raise RuntimeError("无法进入【我的背包】页, 请确认用户URL有效")
    meta = bag_meta(page)
    tabs = {}
    for tab in CATS:
        links = bag_tabs(page)
        href = links.get(tab)
        tp = fetch(sess, resolve(href)) if href else page
        items = []
        seen = set()
        _cur, total = bag_pages(tp)
        for _ in range(300):
            items.extend(bag_items(tp))
            nxt = bag_next(tp)
            if not nxt or nxt in seen:
                break
            seen.add(nxt)
            tp = fetch(sess, resolve(nxt))
        tabs[tab] = items
        log("%s %d种 / %d页" % (tab, len(items), total))
        page = tp  # 从本页继续找下一个页签链接
    return {"meta": meta, "tabs": tabs, "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}


# ============================================================
# 赠送核心 (真实游戏内赠送, 只读导航 + 一次提交)
# ============================================================
class GiftResult(Exception):
    """赠送流程中可预期的失败(带界面提示文案)。"""
    pass


def _bad_page(page):
    return is_throttled(page) or "网络异常" in page or "正在授权" in page


def gfetch(sess, url, tries=8, data=None, referer=None):
    """赠送用请求: 遇到节流/网络异常自动重试; 返回解码后的页面。"""
    last = ""
    for i in range(tries):
        if data is None:
            kw = {"headers": {"Referer": referer}} if referer else {}
            r = gated_request(sess, "GET", url, timeout=20, **kw)
        else:
            h = {"Referer": referer} if referer else {}
            r = gated_request(sess, "POST", url, timeout=20, data=data, headers=h)
        last = decode_page(r)
        if _bad_page(last):
            time.sleep(1.2)
            continue
        return last
    return last


def _follow_home(sess, url, log=lambda s: None):
    """从任意游戏页回到游戏首页(含 好友/背包/状态 导航)。"""
    p = gfetch(sess, url)
    for _ in range(6):
        t = page_text(p)
        if "好友" in t and "背包" in t and "状态" in t:
            return p
        nxt = None
        for kw in ("取消自动攻击", "返回游戏", "返回"):
            a = find_exact_anchor(p, kw)
            if a:
                nxt = a[1]; break
        if not nxt:
            break
        p = gfetch(sess, resolve(nxt))
    return p


def _attr(tag, key):
    """从标签里取属性(支持双引号/单引号/无引号)。"""
    m = re.search(key + r'\s*=\s*"(.*?)"', tag, re.I)
    if m:
        return m.group(1)
    m = re.search(key + r"\s*=\s*'(.*?)'", tag, re.I)
    if m:
        return m.group(1)
    m = re.search(key + r'\s*=\s*([^\s>]+)', tag, re.I)
    return m.group(1) if m else ""


def _form_fields(form_html):
    """从 <form>...</form> 里抽出 {name: value}(含 text/number input)。"""
    out = {}
    for inp in re.finditer(r'<input\b[^>]*>', form_html or "", re.I):
        tag = inp.group(0)
        nm = _attr(tag, "name")
        if nm:
            out[nm] = _attr(tag, "value")
    return out


def _find_player_link(page, target):
    """结果页里找昵称以 target 开头的玩家锚点(文本如 '小乔(180级)')。"""
    for a in extract_anchors(page):
        t = a["text"].strip()
        if t == target or t.startswith(target + "(") or t.startswith(target + "（"):
            return a
    return None


def _gift_item_rows(page):
    """赠送物品页: 返回 [(物品名, 赠送链接或None)] —— 成对解析锚点。"""
    anc = extract_anchors(page)
    rows = []
    for i, a in enumerate(anc):
        t = a["text"].strip()
        if not t or t in ("[赠送]",):
            continue
        # 跳过纯导航锚点
        if t in ("道具", "药品", "装备", "下一页", "上一页", "返回上页", "返回游戏", "跳转"):
            continue
        # 物品名形如 "猫眼石x377" / "冰蚀长刃(124级)"
        nm = re.match(r'^(.*?)[x×]\d+$', t)
        name = nm.group(1).strip() if nm else t
        if not name:
            continue
        # [赠送] 必须紧跟在该物品锚点之后(i+1), 不能向后看2个,
        # 否则不可赠物品(如"马")会错误拿到下一件物品的[赠送]链接。
        gift = None
        if i + 1 < len(anc) and anc[i + 1]["text"].strip() == "[赠送]":
            gift = anc[i + 1]["href"]
        rows.append((name, gift))
    return rows


def do_gift(sender_url, target, item_name, category, qty, log=lambda s: None):
    """执行完整赠送链路。成功返回 None; 失败抛 GiftResult(消息即提示文案)。"""
    sess = new_session()
    log("进入游戏首页…")
    p = _follow_home(sess, sender_url, log)

    log("打开好友列表…")
    a = find_exact_anchor(p, "好友")
    if not a:
        raise GiftResult("未找到【好友】入口")
    p = gfetch(sess, resolve(a[1]), referer=sender_url)

    log("查找玩家：%s" % target)
    a = find_exact_anchor(p, "查找玩家")
    if not a:
        raise GiftResult("未找到【查找玩家】入口")
    find_url = resolve(a[1])
    pf = gfetch(sess, find_url, referer=find_url)
    fm = re.search(r'<form\b[^>]*>(.*?)</form>', pf, re.I | re.S)
    if not fm:
        raise GiftResult("查找玩家页没有搜索表单")
    fields = _form_fields(fm.group(1))
    fields["name"] = target
    # 该表单是 GET: 用 query 提交(实测 POST 会被判网络异常)
    res = gfetch(sess, BASE_PATH + "?" + urlencode(fields), referer=find_url)
    pa = _find_player_link(res, target)
    if not pa:
        raise GiftResult("未搜索到玩家「%s」" % target)

    log("打开 %s 的资料页…" % target)
    pd = gfetch(sess, resolve(pa["href"]), referer=find_url)
    a = find_exact_anchor(pd, "赠送物品")
    if not a:
        raise GiftResult("该玩家页没有【赠送物品】入口")
    pg = gfetch(sess, resolve(a[1]), referer=resolve(pa["href"]))

    log("切换到【%s】分类查找…" % category)
    a = find_exact_anchor(pg, category)
    if not a:
        raise GiftResult("赠送页没有【%s】分类" % category)
    tab_url = resolve(a[1])
    pt = gfetch(sess, tab_url, referer=resolve(pa["href"]))

    gift_href = None
    not_giftable = False
    seen = set()
    pt_url = tab_url
    for _ in range(200):
        for nm, gh in _gift_item_rows(pt):
            if nm == item_name:
                if gh is None:
                    not_giftable = True
                else:
                    gift_href = gh
                break
        if gift_href is not None or not_giftable:
            break
        nxt = find_exact_anchor(pt, "下一页")
        if not nxt or nxt[1] in seen:
            break
        seen.add(nxt[1])
        pt_url = resolve(nxt[1])
        pt = gfetch(sess, pt_url, referer=pt_url)
    if not_giftable and gift_href is None:
        raise GiftResult("此物品无法赠送")
    if gift_href is None:
        raise GiftResult("未找到物品「%s」" % item_name)

    log("打开赠送确认页…")
    confirm_url = resolve(gift_href)
    pc = gfetch(sess, confirm_url, referer=pt_url)
    # 双重核实: 确认页物品名必须 == 目标物品, 防止拿错链接送错物品
    nm = re.search(r'名称\s*[:：]\s*([^<\r\n]+)', pc)
    real_item = strip_tags(nm.group(1)).strip() if nm else ""
    if real_item != item_name:
        raise GiftResult("物品不符：确认页是「%s」，不是「%s」，赠送失败" % (real_item or "未知", item_name))
    mm = re.search(r'赠送给\s*[:：]\s*<a[^>]*>([^<]+)</a>', pc)
    recv = strip_tags(mm.group(1)).strip() if mm else ""
    if recv != target:
        raise GiftResult("赠送人不是%s，赠送失败" % target)

    fm = re.search(r'<form\b[^>]*>(.*?)</form>', pc, re.I | re.S)
    if not fm:
        raise GiftResult("赠送确认页没有提交表单")
    fields = _form_fields(fm.group(1))
    # 数量字段名随分类不同: 道具=djcount, 药品=ypcount。取表单里 type=number 的字段名。
    qty_field = None
    for inp in re.finditer(r'<input\b[^>]*>', fm.group(1), re.I):
        tag = inp.group(0)
        if re.search(r'type\s*=\s*["\']?number', tag, re.I):
            qty_field = _attr(tag, "name")
            break
    if not qty_field:
        qty_field = "djcount" if fields.get("lx") == "dj" else "ypcount"
    fields[qty_field] = str(int(qty))
    log("提交赠送 %s ×%d → %s…" % (item_name, qty, target))
    # 确认页表单无 method/action: 默认 GET 提交到当前URL(带cmd令牌)。
    # 一次性动作, 不做重试(避免重复赠送)。
    submit_url = confirm_url.split("?")[0] + "?" + urlencode(fields)
    r = gated_request(sess, "GET", submit_url, timeout=20,
                      headers={"Referer": confirm_url})
    pr = decode_page(r)
    txt = page_text(pr)
    if "负重不足" in txt:
        raise GiftResult("好友负重不足，赠送失败")
    if _bad_page(pr):
        raise GiftResult("赠送提交失败(网络异常), 请稍后重试")
    return None


# ============================================================
# 账号识别
# ============================================================
class RoleIdentify(QThread):
    done = pyqtSignal(str, str)

    _NAME_RE = re.compile(r'昵称[：:]*\s*<a[^>]*>([^<]+)</a>')
    _NAV_ORDER = ("状态", "返回游戏", "城内地图", "帮助", "物品", "装备",
                  "聊天", "排行", "军团", "好友", "宠物", "队伍", "任务")
    _MAX_HOPS = 3
    _MAX_REQ = 8

    def __init__(self, url):
        super().__init__()
        self.url = url

    def _name_in(self, page):
        m = self._NAME_RE.search(page or "")
        if m:
            nm = strip_tags(m.group(1)).strip()
            if nm and "昵称" not in nm:
                return nm
        return ""

    def run(self):
        name, err = "", ""
        try:
            sess = new_session()
            seen = set()
            queue_ = [(self.url, 0)]
            reqs = 0
            while queue_ and reqs < self._MAX_REQ and not name:
                url, depth = queue_.pop(0)
                if url in seen:
                    continue
                seen.add(url)
                reqs += 1
                page = fetch(sess, url)
                name = self._name_in(page)
                if name or depth >= self._MAX_HOPS:
                    continue
                found = {}
                for a in extract_anchors(page):
                    if a['text'] in self._NAV_ORDER and a['text'] not in found:
                        found[a['text']] = a['href']
                for t in self._NAV_ORDER:
                    if t in found:
                        queue_.append((resolve(found[t]), depth + 1))
            if not name:
                err = "没识别到角色名，请确认这个URL能打开游戏页面"
        except Exception as e:
            err = "识别失败: %s" % e
        self.done.emit(name, err)


# ============================================================
# 背包读取线程 (顺序读多个账号, 避免并发打服务器)
# ============================================================
class BagReader(QThread):
    sig_log = pyqtSignal(str, str)      # (账号, 日志行)
    sig_one = pyqtSignal(str, dict)     # (账号, 数据)
    sig_done = pyqtSignal()

    def __init__(self, names, roles):
        super().__init__()
        self.names = names
        self.roles = roles

    def run(self):
        for name in self.names:
            try:
                url = (self.roles.get(name) or {}).get("url", "")
                self.sig_log.emit(name, "开始读取背包…")
                data = read_bag(url, lambda s: self.sig_log.emit(name, s))
                self.sig_one.emit(name, data)
                self.sig_log.emit(name, "读取完成")
            except Exception as e:
                self.sig_log.emit(name, "读取失败: %s" % e)
        self.sig_done.emit()


# ============================================================
# QSS
# ============================================================
def build_qss():
    return """
* { font-family: 'Microsoft YaHei'; }
QMainWindow, QWidget { background: #14161b; color: #d7dae0; font-size: 13px; }
QFrame#card { background: #1c1f26; border: 1px solid #2a2e37; border-radius: 10px; }
QFrame#kpi { background: #10131a; border: 1px solid #2a2e37; border-radius: 8px; }
QFrame#kpi[clickable="true"]:hover { border-color: #3a9d72; }
QLabel#brand { font-size: 18px; font-weight: bold; color: #e8eaee; }
QLabel#brandsub { color: #6c7383; font-size: 11px; }
QLabel#kpilb { color: #6c7383; font-size: 11px; }
QLabel#kpival { color: #e8eaee; font-size: 20px; font-weight: bold; }
QLabel#kpisub { color: #5b6270; font-size: 11px; }
QPushButton { background: #262b35; color: #d7dae0; border: 1px solid #333947;
              border-radius: 6px; padding: 5px 14px; }
QPushButton:hover { background: #303642; }
QPushButton:pressed { background: #1f242e; }
QPushButton:disabled { color: #565d6b; background: #1e222a; }
QPushButton#primary { background: #2f7d5c; border: 1px solid #3a9d72; color: #fff; }
QPushButton#primary:hover { background: #38926d; }
QPushButton#danger { background: #8a3a3a; border: 1px solid #a54848; color: #fff; }
QPushButton#ghost { background: #20242c; border: 1px solid #333947; color: #d7dae0; }
QPushButton#seg { background: #10131a; border: 1px solid #2a2e37; border-radius: 6px;
                  padding: 6px 18px; color: #9aa2b1; }
QPushButton#seg:checked { background: #26313d; color: #e8eaee; border-color: #34485a; }
QPushButton#chip { background: #1c2c3a; color: #7fb8e8; border: 1px solid #2a4256;
                   border-radius: 4px; padding: 2px 8px; font-size: 11px; }
QPushButton#chip:hover { background: #264058; }
QLineEdit { background: #10131a; border: 1px solid #2f3542; border-radius: 6px;
            padding: 5px 8px; color: #d7dae0; selection-background-color: #2f7d5c; }
QSpinBox { background: #10131a; border: 1px solid #2f3542; border-radius: 6px; padding: 3px 6px; }
QListWidget { background: #171a21; border: 1px solid #2a2e37; border-radius: 8px; }
QListWidget::item { padding: 8px 10px; border-radius: 6px; margin: 2px 4px; }
QListWidget::item:selected { background: #26313d; color: #fff; }
QListWidget::item:hover { background: #20262f; }
QTableWidget { background: #10131a; border: 1px solid #2a2e37; border-radius: 8px;
               gridline-color: #21252d; alternate-background-color: #12151c; }
QHeaderView::section { background: #1a1d24; color: #8b93a3; border: none;
                       border-bottom: 1px solid #2a2e37; padding: 7px 10px; }
QTableWidget::item { padding: 4px 8px; border-bottom: 1px solid #21252d; }
QTableWidget::item:hover { background: #1f242c; }
QTableWidget::item:selected { background: #26313d; }
QLabel#srcchip { background: #1c2c3a; color: #7fb8e8; border: 1px solid #2a4256;
                 border-radius: 4px; padding: 1px 6px; font-size: 11px; }
QProgressBar { background: #262b35; border-radius: 3px; height: 6px; text-align: center; }
QProgressBar::chunk { background: #c9a45c; border-radius: 3px; }
QLabel#dlgtitle { font-size: 15px; font-weight: bold; color: #e8eaee; }
QLabel#dlgnote { color: #8b93a3; font-size: 12px; }
QLabel#gsnote { color: #8b93a3; font-size: 11px; background: #10131a;
                border: 1px solid #2a2e37; border-radius: 6px; padding: 8px; }
QLabel#gswarn { color: #d9b96c; font-size: 11px; background: #2a2419;
                border: 1px solid #4a3e28; border-radius: 6px; padding: 6px; }
QLabel#logline { color: #5fc08a; font-size: 11px; }
QTextEdit#giftlog { background: #0d1016; border: 1px solid #2a2e37; border-radius: 6px;
                   color: #9fb0c4; font-size: 11px; font-family: Consolas, Menlo, monospace;
                   padding: 6px 8px; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 0; }
QScrollBar::handle:vertical { background: #333947; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
"""


# ============================================================
# 小组件
# ============================================================
class KpiCard(QFrame):
    clicked = pyqtSignal()

    def __init__(self, label, value, sub="", clickable=False, bar=None):
        super().__init__()
        self.setObjectName("kpi")
        self._clickable = clickable
        self.setProperty("clickable", "true" if clickable else "false")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(2)
        lb = QLabel(label); lb.setObjectName("kpilb")
        self.val = QLabel(value); self.val.setObjectName("kpival")
        lay.addWidget(lb)
        lay.addWidget(self.val)
        if bar is not None:
            self.bar = QProgressBar(); self.bar.setRange(0, 100); self.bar.setValue(bar)
            self.bar.setTextVisible(False); self.bar.setFixedHeight(6)
            lay.addWidget(self.bar)
        else:
            self.bar = None
        if sub:
            sb = QLabel(sub); sb.setObjectName("kpisub"); lay.addWidget(sb)

    def set_value(self, v):
        self.val.setText(str(v))

    def mousePressEvent(self, e):
        if self._clickable:
            self.clicked.emit()


class DetailDlg(QDialog):
    def __init__(self, title, headers, rows, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(460, 440)
        lay = QVBoxLayout(self)
        t = QLabel(title); t.setObjectName("dlgtitle"); lay.addWidget(t)
        tbl = QTableWidget(len(rows), len(headers))
        tbl.setHorizontalHeaderLabels(headers)
        tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        tbl.verticalHeader().setVisible(False)
        tbl.verticalHeader().setDefaultSectionSize(34)
        tbl.setEditTriggers(QAbstractItemView.NoEditTriggers)
        for r, row in enumerate(rows):
            for c, v in enumerate(row):
                it = QTableWidgetItem(str(v))
                if c > 0:
                    it.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                tbl.setItem(r, c, it)
        lay.addWidget(tbl)
        b = QPushButton("关闭"); b.clicked.connect(self.accept)
        lay.addWidget(b)


def make_src_widget(src):
    """把 {账号: 数量} 渲染成一行蓝色小标签(账号蓝字+数量金字), 可自动换行。"""
    box = QWidget()
    lay = QHBoxLayout(box)
    lay.setContentsMargins(2, 0, 2, 0)
    lay.setSpacing(4)
    lay.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    for acc, qty in src.items():
        lb = QLabel()
        lb.setObjectName("srcchip")
        lb.setText('%s <span style="color:#d9b96c;">×%d</span>' % (acc, qty))
        lb.setTextFormat(Qt.RichText)
        lay.addWidget(lb)
    lay.addStretch(1)
    return box


class GiftDlg(QDialog):
    """赠送数量输入(上限 = min(当前持有, 1000))。"""
    def __init__(self, item, target, own, parent=None):
        super().__init__(parent)
        self.setWindowTitle("赠送给 %s" % target)
        self.resize(380, 190)
        max_qty = max(1, min(1000, int(own)))  # 上限 = min(当前持有, 1000)
        lay = QVBoxLayout(self)
        t = QLabel("赠送给 %s" % target); t.setObjectName("dlgtitle"); lay.addWidget(t)
        note = QLabel("物品：%s　当前持有 ×%d" % (item, own))
        note.setObjectName("dlgnote"); lay.addWidget(note)
        row = QHBoxLayout()
        row.addWidget(QLabel("赠送数量"))
        self.spin = QSpinBox(); self.spin.setRange(1, max_qty); self.spin.setValue(1)
        row.addWidget(self.spin); row.addWidget(QLabel("范围 1–%d" % max_qty))
        lay.addLayout(row)
        btns = QHBoxLayout()
        ok = QPushButton("确认"); ok.setObjectName("primary"); ok.clicked.connect(self.accept)
        ca = QPushButton("取消"); ca.clicked.connect(self.reject)
        btns.addStretch(1); btns.addWidget(ca); btns.addWidget(ok)
        lay.addLayout(btns)


class GiftWorker(QThread):
    """后台执行真实赠送, 避免卡界面。"""
    sig_log = pyqtSignal(str)
    sig_done = pyqtSignal(bool, str)   # (成功?, 消息)

    def __init__(self, sender_url, sender_name, target, item, category, qty):
        super().__init__()
        self.sender_url = sender_url
        self.sender_name = sender_name
        self.target = target
        self.item = item
        self.category = category
        self.qty = qty

    def run(self):
        head = "赠送 %s ×%d → %s" % (self.item, self.qty, self.target)
        account_log(self.sender_name, "【开始】" + head)
        def _log(s):
            account_log(self.sender_name, s)
            self.sig_log.emit(s)
        try:
            do_gift(self.sender_url, self.target, self.item, self.category,
                    self.qty, _log)
            msg = "【成功】" + head
            account_log(self.sender_name, msg)
            self.sig_done.emit(True, "赠送成功：%s ×%d → %s" % (self.item, self.qty, self.target))
        except GiftResult as e:
            msg = "【失败】%s —— %s" % (head, e)
            account_log(self.sender_name, msg)
            self.sig_done.emit(False, str(e))
        except Exception as e:
            msg = "【出错】%s —— %s" % (head, e)
            account_log(self.sender_name, msg)
            self.sig_done.emit(False, "赠送出错：%s" % e)


# ============================================================
# 挂刷辅助 · 后台线程 + 配置弹框（统计击杀, 不写日志）
# ============================================================
GS_NOTE = (
    "挂刷辅助功能说明：遇怪URL为城市中走到有怪的URL，如果不填，默认获取识别URL。"
    "通常配合勾选启用卖装/修装一起。遇怪URL如果找不到怪物，会一直刷新页面，直到找到为止"
    "（挂刷脚本不会自动停，怪物会被打完，需要等待刷新，只能一直刷新，直到怪物出来，"
    "匹配到，执行攻击指令）。不要关闭挂刷辅助弹框，关闭自动停止。"
    "每一个账号单独存储上一次使用记录。\n"
    "万能药备注：勾选后按英文 ; 分隔触发状态（如「诅咒9;诅咒10;」），"
    "仅在战斗页「你状态:(...)」命中时点一次「万能药」；常见副本状态为 诅咒5~10 / 虚弱5~10 / 制裁5~10。"
    "不勾选则完全不消耗万能药。"
)

GS_NT_NOTE = (
    "牛头山挂刷说明：牛头山需要玩家自己进到地图里面去，请先手动进入牛头山再点「开始挂刷」，"
    "所以没有遇怪URL和怪物名称。一共12层，只有第十、十一、十二层的怪物才是需要挂刷的，"
    "一到九层的怪物爆的物品不需要，不去。\n"
    "只刷十~十二层：按「主干→东侧→西侧」顺序逐图轮转，防止走漏（每层都有主干/东/西3张图，"
    "主干往北是下一层，东西路口是同层两侧）。凡是在「你看到:」到「请选择路口」之间的怪物"
    "都会一个一个点击击杀；若区间出现「野怪刷新剩余」字眼说明还在倒计时，切到下一个地图；"
    "若区间没有任何文字，说明怪物倒计时刚完成，会按攻击频率一直刷新页面直到怪物出来。"
    "不要关闭挂刷辅助弹框，关闭自动停止。每一个账号单独存储上一次使用记录。"
)


def fmt_gs_duration(sec):
    """挂刷时长: <1小时 mm:ss, >=1小时 HH:mm:ss, >=1天 XX天HH:mm:ss"""
    sec = max(0, int(sec))
    d, rem = divmod(sec, 86400)
    h, rem = divmod(rem, 3600)
    mi, s = divmod(rem, 60)
    if d > 0:
        return "%d天%02d:%02d:%02d" % (d, h, mi, s)
    if h > 0:
        return "%02d:%02d:%02d" % (h, mi, s)
    return "%02d:%02d" % (mi, s)


class GuashuaWorker(QThread):
    """挂刷主循环：攻击与页面刷新统一使用 cfg['rate'] 毫秒节奏。"""
    sig_stat = pyqtSignal(str, int, str)   # (状态, 本次击杀, "目标 / 时长")
    sig_done = pyqtSignal(str)            # 结束原因

    def __init__(self, url, cfg, parent=None):
        super().__init__(parent)
        self.url = url
        self.cfg = dict(cfg)
        self.running = True
        self.rate = max(25, int(self.cfg.get("rate") or 500))
        self.kills = 0
        self.start_ts = time.time()
        self.last_repair = time.time()
        self.status = "准备中"

    def stop(self):
        self.running = False

    def _emit(self, status=None):
        if status:
            self.status = status
        target = int(self.cfg.get("target") or 0)
        el = int(time.time() - self.start_ts)
        goal = ("%d" % target) if target > 0 else "不限"
        self.sig_stat.emit(self.status, self.kills, "%s / %s" % (goal, fmt_gs_duration(el)))

    def _sleep(self, min_gap=0.0):
        """统一节奏：每次请求前等待一个攻击频率周期, 可被 stop() 立即打断。
        卖装/修装等副本外导航至少 500ms, 点太快服务器会返回「返回 | 返回游戏」提示页而断链。"""
        end = time.time() + max(self.rate / 1000.0, min_gap)
        while self.running and time.time() < end:
            time.sleep(min(0.05, max(0.001, end - time.time())))

    def _get(self, sess, url, min_gap=0.0):
        if not self.running or not url:
            return ""
        self._sleep(min_gap)
        try:
            return fetch(sess, url)
        except Exception:
            return ""

    def _click_link(self, sess, page, text, gap=0.5):
        """精确点击某链接并返回新页面; 找不到/无效/请求失败返回 ''。"""
        a = find_exact_anchor(page, text)
        if not a or is_dead_href(a[1]):
            return ""
        return self._get(sess, resolve(a[1]), min_gap=gap)

    def _do_sell_repair(self, sess, page, meet_url):
        """卖装 + 修装完整路线（不写日志, 仅更新状态栏）:
        城内地图→铁匠铺→铁匠→装备出售→一键卖出白装
          · 有装备可卖: 结果页含「一键卖出成功」且有「返回游戏」→ 点「返回游戏」
          · 无装备可卖: 结果页「暂无可出售的装备！」+「返回」→ 点「返回」回装备出售页 → 再点「返回游戏」
        再点 铁匠→修理装备→一键修理装备；最后不管当前页, 直接访问遇怪URL。
        返回 (最终页面, 是否走完)。"""
        p = page or ""
        # 先回到城内地图
        if not find_exact_anchor(p, "城内地图"):
            np = self._click_link(sess, p, "返回游戏")
            if np:
                p = np
        if not find_exact_anchor(p, "城内地图"):
            np = self._get(sess, self.url, min_gap=0.5)
            if np:
                p = np
        np = self._click_link(sess, p, "城内地图")
        if np:
            p = np

        ok = True
        for text in ("铁匠铺", "铁匠", "装备出售", "一键卖出白装"):
            if not self.running:
                return "", False
            np = self._click_link(sess, p, text)
            if not np:
                self._emit("卖装/修装中断·缺「%s」" % text)
                ok = False
                break
            p = np

        if ok and self.running:
            txt = page_text(p)
            if "暂无可出售的装备" in txt:
                # 点「返回」回到「装备出售」页(比结果页多一步), 然后点「返回游戏」
                np = self._click_link(sess, p, "返回")
                if np:
                    p = np
                np = self._click_link(sess, p, "返回游戏")
                if not np:
                    self._emit("卖装/修装中断·无可卖装备后无返回游戏")
                    ok = False
                else:
                    p = np
            else:
                # 有装备卖出: 结果页含「一键卖出成功」+「返回游戏」
                np = self._click_link(sess, p, "返回游戏")
                if not np:
                    self._emit("卖装/修装中断·卖装后无返回游戏")
                    ok = False
                else:
                    p = np

        if ok and self.running:
            # 修装: 返回游戏后点「铁匠」→「修理装备」→「一键修理装备」
            if not find_exact_anchor(p, "铁匠"):
                np = self._click_link(sess, p, "城内地图")
                if np:
                    p = np
            for text in ("铁匠", "修理装备", "一键修理装备"):
                if not self.running:
                    return "", False
                np = self._click_link(sess, p, text)
                if not np:
                    self._emit("卖装/修装中断·缺「%s」" % text)
                    ok = False
                    break
                p = np

        self._emit("卖装/修装完成·回遇怪URL" if ok else "卖装/修装中断·回遇怪URL")
        final = self._get(sess, meet_url, min_gap=0.5)
        return final, ok

    def _use_potion(self, sess, page):
        """不启用万能药时直接返回, 不消耗任何药。"""
        if not self.cfg.get("potionOn"):
            return page
        tokens = parse_status_tokens(self.cfg.get("potion") or "")
        bad = my_bad_status(page, tokens)
        if not bad:
            return page
        med = find_anchor(page, "万能药")
        if not med:
            return page
        self._emit("使用万能药(%s)" % bad)
        np = self._get(sess, resolve(med[1]))
        return np if np else page

    def run(self):
        if (self.cfg.get("mode") or "normal") == "niutou":
            self.run_niutou()
        else:
            self.run_normal()

    def _nt_nav_step(self, layer, pos, dirs, tgt):
        """牛头山寻路: 返回从当前位置走向目标(层,位置)的下一步链接; 无法走返回 None。"""
        t_layer, t_pos = tgt
        if pos != "t":
            # 东西侧只有一个出口, 点它回到本层主干
            d = "东" if "东" in dirs else "西"
            return dirs[d][1]
        if layer != t_layer:
            d = "北" if t_layer > layer else "南"
            if d not in dirs:
                return None
            return dirs[d][1]
        if t_pos != "t":
            d = "东" if t_pos == "e" else "西"
            if d not in dirs:
                return None
            return dirs[d][1]
        return None

    def run_niutou(self):
        """牛头山挂刷主循环（玩家手动进图后启动）:
        只刷 10~12 层, 按「主干→东侧→西侧」逐图轮转; 区间有怪逐一击杀,
        有「野怪刷新剩余」切下个地图, 区间为空则按攻击频率刷新等怪出。"""
        sess = new_session()
        target = int(self.cfg.get("target") or 0)
        try:
            cur_url = self.url
            page = self._get(sess, cur_url)
            # 入口: 与普通挂刷一致, 先点一次「返回游戏」进入当前所在地图
            back = find_exact_anchor(page, "返回游戏")
            if back and not is_dead_href(back[1]):
                cur_url = resolve(back[1])
                page = self._get(sess, cur_url)
            self._emit("牛头山挂刷启动")
            rot_idx = 0
            while self.running:
                if target > 0 and self.kills >= target:
                    self._emit("已达目标")
                    break
                t = page_text(page)
                # 1) 防刷 / 网络异常 → 点返回游戏
                if is_throttled(page) or "网络异常" in t or "正在授权" in t:
                    self._emit("异常·返回游戏")
                    back = find_exact_anchor(page, "返回游戏") or find_exact_anchor(page, "返回")
                    if back and not is_dead_href(back[1]):
                        cur_url = resolve(back[1])
                        page = self._get(sess, cur_url)
                    continue
                # 2) 结算页 → 点「继续」/「继续战斗」记 1 只
                atk_href = find_attack(page)
                cont = find_continue_anchor(page)
                if cont and (not atk_href or "你战胜了" in t):
                    cur_url = resolve(cont[1])
                    nxt = self._get(sess, cur_url)
                    if not self.running:
                        break
                    if not nxt:
                        continue
                    self.kills += 1
                    self._emit("已击杀 %d" % self.kills)
                    page = nxt
                    continue
                # 3) 战斗页 → 按需万能药 → 一直点「攻击」
                if atk_href and not is_dead_href(atk_href):
                    page = self._use_potion(sess, page)
                    atk_href = find_attack(page)
                    if not self.running:
                        break
                    if atk_href and not is_dead_href(atk_href):
                        self._emit("攻击中")
                        cur_url = resolve(atk_href)
                        page = self._get(sess, cur_url)
                    continue
                # 4) 其他异常页 → 点「返回游戏」
                if is_grinding_anomaly(page):
                    back = find_exact_anchor(page, "返回游戏") or find_exact_anchor(page, "返回")
                    if back and not is_dead_href(back[1]):
                        self._emit("异常·返回游戏")
                        cur_url = resolve(back[1])
                        page = self._get(sess, cur_url)
                        continue
                # 5) 牛头山地图页: 定位当前层/主干东西侧
                dirs = nt_parse_dirs(page)
                pos = nt_parse_pos(dirs)
                if pos is None:
                    # 不在牛头山地图（玩家未进图/被带离）→ 回入口重试, 等玩家手动进图
                    self._emit("未在牛头山·请手动进入地图")
                    cur_url = self.url
                    page = self._get(sess, cur_url, min_gap=1.0)
                    back = find_exact_anchor(page, "返回游戏")
                    if back and not is_dead_href(back[1]):
                        cur_url = resolve(back[1])
                        page = self._get(sess, cur_url, min_gap=1.0)
                    continue
                layer, ppos = pos
                tgt = NT_ROTATION[rot_idx]
                if (layer, ppos) != tgt:
                    # 6a) 赶路: 走向轮转目标图
                    href = self._nt_nav_step(layer, ppos, dirs, tgt)
                    if href:
                        self._emit("移动·%d层%s → %d层%s"
                                   % (layer, NT_POS_NAME[ppos], tgt[0], NT_POS_NAME[tgt[1]]))
                        cur_url = resolve(href)
                        page = self._get(sess, cur_url, min_gap=0.5)
                        continue
                    rot_idx = (rot_idx + 1) % len(NT_ROTATION)
                    continue
                # 6b) 已在轮转目标图: 先杀怪 → 倒计时切图 → 空则刷新等怪
                mons = nt_monsters(page)
                if mons:
                    self._emit("牛头山%d层·%s 点怪「%s」"
                               % (layer, NT_POS_NAME[ppos], mons[0][0]))
                    cur_url = resolve(mons[0][1])
                    page = self._get(sess, cur_url)
                    continue
                seg = _segment(page, "你看到", "请选择路口") or _segment(page, "你看到", "请选择")
                if "野怪刷新剩余" in page_text(seg):
                    self._emit("牛头山%d层·%s 野怪刷新倒计时中·切下个地图"
                               % (layer, NT_POS_NAME[ppos]))
                    rot_idx = (rot_idx + 1) % len(NT_ROTATION)
                    continue
                # 区间为空 = 倒计时刚结束, 按攻击频率一直刷新直到怪物出现
                self._emit("牛头山%d层·%s 刷新等怪" % (layer, NT_POS_NAME[ppos]))
                rf = find_exact_anchor(page, "刷新")
                if rf and not is_dead_href(rf[1]):
                    cur_url = resolve(rf[1])
                page = self._get(sess, cur_url)
        finally:
            self.running = False
            self._emit("已停止")
            self.sig_done.emit("挂刷已停止")

    def run_normal(self):
        sess = new_session()
        target = int(self.cfg.get("target") or 0)
        monster = (self.cfg.get("monster") or "").strip()
        # 遇怪URL: 优先用户输入, 留空则用系统识别的用户URL
        meet_url_input = (self.cfg.get("meetUrl") or "").strip()
        meet_url = meet_url_input or self.url
        custom_meet = bool(meet_url_input)
        repair_min = float(self.cfg.get("repairMin") or 0)
        repair_on = bool(self.cfg.get("repairOn")) and repair_min > 0
        self.last_repair = time.time()
        try:
            cur = meet_url
            # 入口: 填了遇怪URL则直接进入, 避免「返回游戏」把它带离遇怪页;
            # 不填则与旧版完全一致: 先点一次「返回游戏」回到地图
            page = self._get(sess, cur)
            if not custom_meet:
                back = find_exact_anchor(page, "返回游戏")
                if back and not is_dead_href(back[1]):
                    cur = resolve(back[1])
                    page = self._get(sess, cur)
            self._emit("找怪中")
            while self.running:
                if target > 0 and self.kills >= target:
                    self._emit("已达目标")
                    break
                # 1) 防刷 / 网络异常 → 点返回游戏
                if is_throttled(page) or "网络异常" in page_text(page) or "正在授权" in page_text(page):
                    self._emit("异常·返回游戏")
                    back = find_exact_anchor(page, "返回游戏") or find_exact_anchor(page, "返回")
                    if back and not is_dead_href(back[1]):
                        cur = resolve(back[1])
                    page = self._get(sess, cur)
                    continue
                # 2) 结算页 → 点击「继续」/「继续战斗」→ 记 1 只 → 再继续点怪
                #    击杀计数严格以成功点击继续类链接为准, 不凭正文「你战胜了」直接计数
                atk_href = find_attack(page)
                cont = find_continue_anchor(page)
                if cont and (not atk_href or "你战胜了" in page_text(page)):
                    cur = resolve(cont[1])
                    nxt = self._get(sess, cur)
                    if not self.running:
                        break
                    if not nxt:
                        continue  # 点击失败不计数, 下一轮重试同一继续链接
                    self.kills += 1
                    self._emit("已击杀 %d" % self.kills)
                    page = nxt
                    continue
                # 3) 战斗页 → 按需万能药 → 一直点「攻击」
                if atk_href and not is_dead_href(atk_href):
                    page = self._use_potion(sess, page)
                    atk_href = find_attack(page)
                    if not self.running:
                        break
                    if atk_href and not is_dead_href(atk_href):
                        self._emit("攻击中")
                        cur = resolve(atk_href)
                        page = self._get(sess, cur)
                    continue
                # 4) 其他异常页（野怪不存在 / 受伤 / 阵亡 / 押镖锁）→ 点「返回游戏」
                #    若页面没有返回入口, 不要原地空转, 落入后面的点怪/刷新逻辑
                if is_grinding_anomaly(page):
                    back = find_exact_anchor(page, "返回游戏") or find_exact_anchor(page, "返回")
                    if back and not is_dead_href(back[1]):
                        self._emit("异常·返回游戏")
                        cur = resolve(back[1])
                        page = self._get(sess, cur)
                        continue
                # 5) 按间隔执行「卖装/修装」, 完成后直接访问遇怪URL
                if repair_on and time.time() - self.last_repair >= repair_min * 60:
                    self._emit("卖装/修装中")
                    np, _ok = self._do_sell_repair(sess, page, meet_url)
                    self.last_repair = time.time()
                    if not self.running:
                        break
                    cur = meet_url
                    page = np if np else self._get(sess, meet_url)
                    continue
                # 6) 地图页: 模糊匹配怪物名, 点怪开打
                ml = find_monster_link(page, monster)
                if ml:
                    self._emit("点怪「%s」" % ml[0])
                    cur = resolve(ml[1])
                    page = self._get(sess, cur)
                    continue
                # 7) 没找到怪 → 一直刷新页面（与攻击共用攻击频率）
                #    优先点页面「刷新」; 没有则重访遇怪URL换新链接
                self._emit("刷新找怪")
                rf = find_exact_anchor(page, "刷新")
                if rf and not is_dead_href(rf[1]):
                    cur = resolve(rf[1])
                elif custom_meet:
                    cur = meet_url
                page = self._get(sess, cur)
        finally:
            self.running = False
            self._emit("已停止")
            self.sig_done.emit("挂刷已停止")


class GuashuaDlg(QDialog):
    """挂刷辅助弹框：统计击杀面板 + 遇怪URL/5 项配置 + 启用卖装/修装间隔 + 开始/停止。"""
    sig_toggle = pyqtSignal(bool)   # True=点开始挂刷, False=请求停止/关闭弹框
    sig_closed = pyqtSignal()

    def __init__(self, name, cfg, parent=None):
        super().__init__(parent)
        self.name = name
        self.running = False
        self.setWindowTitle("挂刷辅助 · %s" % name)
        self.resize(560, 640)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(9)

        t = QLabel("挂刷辅助 · %s" % name); t.setObjectName("dlgtitle"); lay.addWidget(t)
        d = QLabel("遇怪URL不填默认获取识别URL · 每号独立保存上次配置 · 统计击杀不写日志")
        d.setObjectName("dlgnote"); lay.addWidget(d)

        # 统计击杀面板
        stat = QHBoxLayout(); stat.setSpacing(8)
        self.c_status = KpiCard("状态", "未运行")
        self.c_kills = KpiCard("本次击杀", "0")
        self.c_goal = KpiCard("目标 / 时长", "不限 / 00:00")
        for c in (self.c_status, self.c_kills, self.c_goal):
            stat.addWidget(c, 1)
        lay.addLayout(stat)

        note = QLabel(GS_NOTE); note.setObjectName("gsnote")
        note.setWordWrap(True); lay.addWidget(note)
        self.note = note

        # 挂刷模式 Tab：普通挂刷 / 牛头山挂刷
        tabs = QHBoxLayout(); tabs.setSpacing(6)
        self.btn_tab_normal = QPushButton("普通挂刷"); self.btn_tab_normal.setCheckable(True)
        self.btn_tab_niutou = QPushButton("牛头山挂刷"); self.btn_tab_niutou.setCheckable(True)
        self.btn_tab_normal.clicked.connect(lambda: self._switch_mode("normal"))
        self.btn_tab_niutou.clicked.connect(lambda: self._switch_mode("niutou"))
        tabs.addWidget(self.btn_tab_normal, 1); tabs.addWidget(self.btn_tab_niutou, 1)
        lay.addLayout(tabs)

        self.nt_note = QLabel(GS_NT_NOTE)
        self.nt_note.setObjectName("gsnote"); self.nt_note.setWordWrap(True)
        self.nt_note.setVisible(False); lay.addWidget(self.nt_note)
        self.nt_normal_only = []   # 仅普通挂刷显示的控件

        # 配置项
        self.ed_meet = QLineEdit()
        self.ed_meet.setPlaceholderText("城市中走到有怪的URL，不填默认获取识别URL")
        self.ed_monster = QLineEdit(); self.ed_monster.setPlaceholderText("输入怪物名称（模糊匹配）")
        self.ed_rate = QLineEdit(); self.ed_rate.setPlaceholderText("攻击与页面刷新统一间隔（ms，如 500）")
        self.ed_target = QLineEdit(); self.ed_target.setPlaceholderText("杀够停止挂刷，不填一直击杀")

        def add_row(label, widget, normal_only=False):
            r = QHBoxLayout(); r.setSpacing(8)
            lb = QLabel(label); lb.setFixedWidth(100)
            r.addWidget(lb); r.addWidget(widget, 1)
            lay.addLayout(r)
            if normal_only:
                self.nt_normal_only += [lb, widget]

        add_row("遇怪URL", self.ed_meet, normal_only=True)
        add_row("怪物名称", self.ed_monster, normal_only=True)
        add_row("攻击频率", self.ed_rate)
        add_row("击杀数量", self.ed_target)

        self.ck_potion = QCheckBox("启用万能药")
        self.ed_potion = QLineEdit(); self.ed_potion.setPlaceholderText("输入触发使用的状态，英文 ; 隔开，如 诅咒9;诅咒10;")
        rp = QHBoxLayout(); rp.setSpacing(8)
        rp.addWidget(self.ck_potion); rp.addWidget(self.ed_potion, 1)
        lay.addLayout(rp)

        self.ck_repair = QCheckBox("启用卖装/修装（每隔")
        self.ed_repair_min = QLineEdit(); self.ed_repair_min.setFixedWidth(70)
        self.ed_repair_min.setPlaceholderText("分钟")
        self.lb_repair_unit = QLabel("分钟）")
        rr = QHBoxLayout(); rr.setSpacing(6)
        rr.addWidget(self.ck_repair); rr.addWidget(self.ed_repair_min)
        rr.addWidget(self.lb_repair_unit); rr.addStretch(1)
        lay.addLayout(rr)
        self.nt_normal_only += [self.ck_repair, self.ed_repair_min, self.lb_repair_unit]

        self.warn = QLabel("运行中修改配置不会生效；停止挂刷后修改配置，再点「开始挂刷」才生效")
        self.warn.setObjectName("gswarn"); self.warn.setWordWrap(True)
        self.warn.setVisible(False); lay.addWidget(self.warn)

        btns = QHBoxLayout()
        self.btn_close = QPushButton("关闭"); self.btn_close.clicked.connect(self.close)
        self.btn_toggle = QPushButton("开始挂刷"); self.btn_toggle.setObjectName("primary")
        self.btn_toggle.clicked.connect(self._on_toggle)
        btns.addStretch(1); btns.addWidget(self.btn_close); btns.addWidget(self.btn_toggle)
        lay.addLayout(btns)

        # 加载上次配置（兼容旧配置里已废弃的 repairUrl，忽略即可）
        self.ed_meet.setText(str(cfg.get("meetUrl") or ""))
        self.ed_monster.setText(str(cfg.get("monster") or ""))
        self.ed_rate.setText(str(cfg.get("rate") or ""))
        self.ed_target.setText(str(cfg.get("target") or ""))
        self.ck_potion.setChecked(bool(cfg.get("potionOn")))
        self.ed_potion.setText(str(cfg.get("potion") or ""))
        self.ck_repair.setChecked(bool(cfg.get("repairOn")))
        self.ed_repair_min.setText(str(cfg.get("repairMin") or ""))

        # 恢复上次的挂刷模式（普通 / 牛头山）
        self._switch_mode("niutou" if cfg.get("mode") == "niutou" else "normal")

    def _switch_mode(self, mode):
        """切换 普通挂刷/牛头山挂刷: 牛头山没有 遇怪URL/怪物名称/卖装修装 三项。"""
        nt = mode == "niutou"
        for w in self.nt_normal_only:
            w.setVisible(not nt)
        self.note.setVisible(not nt)
        self.nt_note.setVisible(nt)
        self.btn_tab_normal.setChecked(not nt)
        self.btn_tab_niutou.setChecked(nt)
        on = ("QPushButton { background:#1d3328; color:#5fc08a; font-weight:bold;"
              " border:1px solid #2f7d5c; border-radius:6px; padding:6px; }")
        off = ("QPushButton { background:#10131a; color:#9aa2b1;"
               " border:1px solid #2a2e37; border-radius:6px; padding:6px; }")
        self.btn_tab_normal.setStyleSheet(off if nt else on)
        self.btn_tab_niutou.setStyleSheet(on if nt else off)
        self.mode = mode

    def read_cfg(self):
        return {
            "mode": self.mode,
            "meetUrl": self.ed_meet.text().strip(),
            "monster": self.ed_monster.text().strip(),
            "rate": self.ed_rate.text().strip(),
            "target": self.ed_target.text().strip(),
            "potionOn": self.ck_potion.isChecked(),
            "potion": self.ed_potion.text().strip(),
            "repairOn": self.ck_repair.isChecked(),
            "repairMin": self.ed_repair_min.text().strip(),
        }

    def set_stats(self, status, kills, goal_elapsed):
        self.c_status.set_value(status)
        self.c_kills.set_value(str(kills))
        self.c_goal.set_value(goal_elapsed)
        # 时长出现时/天后字符串变长, 自动缩字号避免 KPI 卡被撑宽或截断
        sz = 12 if len(goal_elapsed) > 15 else (14 if len(goal_elapsed) > 11 else 20)
        self.c_goal.val.setStyleSheet("color: #e8eaee; font-size: %dpx; font-weight: bold;" % sz)

    def set_running(self, on):
        self.running = on
        self.btn_toggle.setText("停止挂刷" if on else "开始挂刷")
        self.btn_toggle.setObjectName("danger" if on else "primary")
        self.btn_toggle.style().unpolish(self.btn_toggle)
        self.btn_toggle.style().polish(self.btn_toggle)
        self.warn.setVisible(on)
        if not on and self.c_status.val.text() != "已停止":
            self.c_status.set_value("未运行")

    def _on_toggle(self):
        self.sig_toggle.emit(not self.running)

    def closeEvent(self, e):
        # 不要关闭挂刷辅助弹框，关闭自动停止
        if self.running:
            self.sig_toggle.emit(False)
        self.sig_closed.emit()
        super().closeEvent(e)


# ============================================================
# 主窗口
# ============================================================
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("账号物品整理 v%s · 多账号背包物品查看" % APP_VER)
        self.resize(1280, 820)
        self.roles = {}
        self.order = []
        self.bag = {}            # name -> {meta, tabs, time}
        self.cur = None
        self.sum_cat = CATS[0]
        self.single_cat = CATS[0]
        self.sum_q = ""
        self.single_q = ""
        self.reader = None
        self.ident = None
        self.gift_worker = None
        self.gift_item = None
        self.gift_target = None
        self.gs_dlg = {}       # name -> GuashuaDlg（每账号最多一个弹框, 可多账号同时挂刷）
        self.gs_workers = {}   # name -> GuashuaWorker
        self.load_cfg()
        self.load_bag()
        self._build_ui()
        self.rebuild_accounts()
        self.refresh_all()
        self._refresh_log()

    # ---------- 配置 / 数据 ----------
    def cfg_path(self):
        return os.path.join(cfg_dir(), "账号物品整理配置.json")

    def old_cfg_path(self):
        return os.path.join(cfg_dir(), "低级副本配置.json")

    def bag_path(self):
        return os.path.join(data_dir(), "背包数据.json")

    def load_cfg(self):
        p = self.cfg_path()
        if not os.path.exists(p):
            # 首次运行: 从旧副本配置迁移 name + url (只保留 url)
            old = _json_read(self.old_cfg_path())
            roles = {}
            for name, c in (old.get("roles") or {}).items():
                if isinstance(c, dict) and (c.get("url") or "").strip():
                    roles[name] = {"url": c["url"].strip()}
            order = [n for n in (old.get("order") or []) if n in roles]
            for n in roles:
                if n not in order:
                    order.append(n)
            _json_write(p, {"order": order, "roles": roles}, indent=2)
        d = _json_read(p)
        roles = d.get("roles") or {}
        for name, c in roles.items():
            if isinstance(c, dict) and (c.get("url") or "").strip():
                self.roles[name] = {"url": c["url"].strip()}
        self.order = [n for n in (d.get("order") or []) if n in self.roles]
        for n in self.roles:
            if n not in self.order:
                self.order.append(n)

    def save_cfg(self):
        _json_write(self.cfg_path(), {"order": self.order, "roles": self.roles}, indent=2)

    def load_bag(self):
        self.bag = _json_read(self.bag_path())

    def save_bag(self):
        _json_write(self.bag_path(), self.bag, indent=1)

    def gs_cfg_path(self):
        return os.path.join(cfg_dir(), "挂刷辅助配置.json")

    def load_gs_cfg(self):
        return _json_read(self.gs_cfg_path()).get("accounts") or {}

    def save_gs_cfg(self, data):
        _json_write(self.gs_cfg_path(), {"accounts": data}, indent=2)

    # ---------- 界面 ----------
    def _build_ui(self):
        central = QWidget(); self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(9)

        # 顶栏
        head = QFrame(); head.setObjectName("card")
        hl = QHBoxLayout(head); hl.setContentsMargins(16, 10, 16, 10)
        box = QVBoxLayout()
        t = QLabel("账号物品整理"); t.setObjectName("brand")
        s = QLabel("v%s · 多账号背包物品查看（负重 / 银贝 / 铜贝 / 道具 / 药品 / 宝石）" % APP_VER)
        s.setObjectName("brandsub")
        box.addWidget(t); box.addWidget(s)
        hl.addLayout(box); hl.addStretch(1)
        bv = QPushButton("v%s" % APP_VER); bv.clicked.connect(self._changelog)
        hl.addWidget(bv)
        root.addWidget(head)

        # 同行: 视图切换(tab在左) + URL(右)
        top = QFrame(); top.setObjectName("card")
        tl = QHBoxLayout(top); tl.setContentsMargins(12, 9, 12, 9); tl.setSpacing(10)
        self.view_grp = QButtonGroup(self); self.view_grp.setExclusive(True)
        bs = QPushButton("汇总"); bs.setObjectName("seg"); bs.setCheckable(True); bs.setChecked(True)
        bi = QPushButton("单独账号"); bi.setObjectName("seg"); bi.setCheckable(True)
        self.view_grp.addButton(bs, 0); self.view_grp.addButton(bi, 1)
        self.view_grp.buttonClicked.connect(self._on_view)
        tl.addWidget(bs); tl.addWidget(bi)
        tl.addSpacing(12)
        tl.addWidget(QLabel("用户URL"))
        self.url = QLineEdit(); self.url.setPlaceholderText("粘贴该账号的任意游戏页面URL（状态页 / 地图页均可）")
        tl.addWidget(self.url, 1)
        badd = QPushButton("识别并添加"); badd.setObjectName("primary"); badd.clicked.connect(self.on_add)
        bdel = QPushButton("删除账号"); bdel.setObjectName("danger"); bdel.clicked.connect(self.on_del)
        bgs = QPushButton("挂刷辅助"); bgs.setObjectName("ghost"); bgs.clicked.connect(self.on_guashua)
        tl.addWidget(badd); tl.addWidget(bdel); tl.addWidget(bgs)
        root.addWidget(top)

        # 两个视图
        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_sum())
        self.stack.addWidget(self._build_single())
        root.addWidget(self.stack, 1)

    def _kpi_row_sum(self):
        row = QHBoxLayout(); row.setSpacing(10)
        self.k_acc = KpiCard("已读取账号", "0", "共 0 个账号")
        self.k_w = KpiCard("负重（各号合计）", "0 / 0", clickable=True, bar=0)
        self.k_s = KpiCard("银贝合计", "0", clickable=True)
        self.k_c = KpiCard("铜贝合计", "0", clickable=True)
        self.k_w.clicked.connect(lambda: self._detail("weight"))
        self.k_s.clicked.connect(lambda: self._detail("silver"))
        self.k_c.clicked.connect(lambda: self._detail("copper"))
        for k in (self.k_acc, self.k_w, self.k_s, self.k_c):
            row.addWidget(k, 1)
        return row

    def _tool_row(self, which):
        row = QHBoxLayout(); row.setSpacing(8)
        grp = QButtonGroup(self); grp.setExclusive(True)
        btns = {}
        for c in CATS:
            b = QPushButton(c); b.setObjectName("seg"); b.setCheckable(True)
            b.setChecked(c == CATS[0]); grp.addButton(b)
            row.addWidget(b); btns[c] = b
        grp.buttonClicked.connect(lambda b, w=which: self._on_cat(w, b.text()))
        if which == "sum":
            self.sum_cat_grp = grp; self.sum_cat_btns = btns
            read_all = QPushButton("读取全部账号数据"); read_all.setObjectName("primary")
            read_all.clicked.connect(lambda: self.on_read(True))
            row.addWidget(read_all)
        else:
            self.single_cat_grp = grp; self.single_cat_btns = btns
        ed = QLineEdit()
        ed.setPlaceholderText("模糊搜索：物品名 / 账号 / 标记…" if which == "sum" else "模糊搜索：物品名 / 标记…")
        ed.textChanged.connect(lambda t, w=which: self._on_search(w, t))
        if which == "sum":
            self.sum_search = ed
        else:
            self.single_search = ed
        row.addWidget(ed, 1)
        ex = QPushButton("导出 CSV"); ex.clicked.connect(lambda _, w=which: self._export(w))
        row.addWidget(ex)
        return row

    def _build_sum(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(10, 10, 10, 10); v.setSpacing(9)
        card = QFrame(); card.setObjectName("card")
        cv = QVBoxLayout(card); cv.setContentsMargins(12, 12, 12, 10); cv.setSpacing(9)
        cv.addLayout(self._kpi_row_sum())
        cv.addLayout(self._tool_row("sum"))
        self.sum_tbl = QTableWidget(0, 5)
        self.sum_tbl.setHorizontalHeaderLabels(["#", "物品名称", "分类", "数量合计", "来源账号（该号数量）"])
        self.sum_tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)
        self.sum_tbl.setColumnWidth(0, 72); self.sum_tbl.setColumnWidth(1, 210)
        self.sum_tbl.setColumnWidth(2, 58); self.sum_tbl.setColumnWidth(3, 92)
        self.sum_tbl.verticalHeader().setVisible(False)
        self.sum_tbl.verticalHeader().setDefaultSectionSize(34)
        self.sum_tbl.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.sum_tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        cv.addWidget(self.sum_tbl, 1)
        self.sum_log = QLabel(""); self.sum_log.setObjectName("logline"); cv.addWidget(self.sum_log)
        v.addWidget(card)
        return w

    def _build_single(self):
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(10, 10, 10, 10); h.setSpacing(10)
        left = QFrame(); left.setObjectName("card")
        left.setMinimumWidth(380)
        lv = QVBoxLayout(left); lv.setContentsMargins(10, 10, 10, 10); lv.setSpacing(6)
        lv.addWidget(QLabel("账号列表"))
        self.acct_list = QListWidget()
        self.acct_list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.acct_list.currentRowChanged.connect(self._on_select)
        lv.addWidget(self.acct_list, 1)
        br = QHBoxLayout()
        br1 = QPushButton("读取本号"); br1.setObjectName("primary"); br1.clicked.connect(lambda: self.on_read(False))
        br2 = QPushButton("全部读取"); br2.clicked.connect(lambda: self.on_read(True))
        br.addWidget(br1); br.addWidget(br2)
        self.read_btns = (br1, br2)
        lv.addLayout(br)
        h.addWidget(left, 0)

        right = QFrame(); right.setObjectName("card")
        rv = QVBoxLayout(right); rv.setContentsMargins(12, 12, 12, 10); rv.setSpacing(9)
        krow = QHBoxLayout(); krow.setSpacing(10)
        self.sk_w = KpiCard("负重 · —", "— / —", bar=0)
        self.sk_s = KpiCard("银贝", "—")
        self.sk_c = KpiCard("铜贝", "—")
        for k in (self.sk_w, self.sk_s, self.sk_c):
            krow.addWidget(k, 1)
        rv.addLayout(krow)
        rv.addLayout(self._tool_row("single"))
        self.single_tbl = QTableWidget(0, 5)
        self.single_tbl.setHorizontalHeaderLabels(["#", "物品名称", "分类", "数量", "赠送给（点击填数量）"])
        self.single_tbl.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)
        self.single_tbl.setColumnWidth(0, 72); self.single_tbl.setColumnWidth(1, 180)
        self.single_tbl.setColumnWidth(2, 58); self.single_tbl.setColumnWidth(3, 90)
        self.single_tbl.verticalHeader().setVisible(False)
        self.single_tbl.verticalHeader().setDefaultSectionSize(34)
        self.single_tbl.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.single_tbl.setSelectionBehavior(QAbstractItemView.SelectRows)
        rv.addWidget(self.single_tbl, 1)
        self.single_log = QLabel(""); self.single_log.setObjectName("logline"); rv.addWidget(self.single_log)
        h.addWidget(right, 1)

        # 右侧独立日志面板(仅单独账号视图, 日志不自动清除, 仅手动点按钮清空)
        logpanel = QFrame(); logpanel.setObjectName("card")
        logpanel.setMinimumWidth(200)
        logv = QVBoxLayout(logpanel); logv.setContentsMargins(10, 10, 10, 10); logv.setSpacing(6)
        loghead = QHBoxLayout()
        self.log_title = QLabel("赠送日志")
        loghead.addWidget(self.log_title); loghead.addStretch(1)
        logv.addLayout(loghead)
        self.gift_log = QTextEdit(); self.gift_log.setObjectName("giftlog")
        self.gift_log.setReadOnly(True)
        logv.addWidget(self.gift_log, 1)
        self.log_clear = QPushButton("清空日志"); self.log_clear.clicked.connect(self._clear_log)
        logv.addWidget(self.log_clear)
        h.addWidget(logpanel, 0)
        return w

    # ---------- 账号列表 ----------
    def rebuild_accounts(self):
        old = self.cur
        self.acct_list.clear()
        for name in self.order:
            d = self.bag.get(name)
            if d:
                tabs = d.get("tabs") or {}
                cnt = "道具%d / 药品%d / 宝石%d" % (
                    len(tabs.get("道具", [])), len(tabs.get("药品", [])), len(tabs.get("宝石", [])))
                meta = d.get("meta") or {}
                wc, wm = meta.get("weight_cur"), meta.get("weight_max")
                if wc is not None or wm is not None:
                    cs = f"{wc:,}" if wc is not None else "—"
                    ms = f"{wm:,}" if wm is not None else "—"
                    wtxt = "（负重：%s/%s）" % (cs, ms)
                else:
                    wtxt = ""
                cnt_html = " / ".join(
                    '<span style="color:#7fb8e8;">%s</span>' % seg for seg in cnt.split(" / "))
                html = ('<span style="color:#d9b96c;">%s</span>'
                        '<span style="color:#8b93a3;">%s</span>&nbsp;&nbsp;'
                        '<span style="color:#5fc08a;">[已读取]</span><br/>'
                        '<span style="color:#6c7383;">%s · </span>%s'
                        % (name, wtxt, d.get("time", ""), cnt_html))
            else:
                html = ('<span style="color:#d9b96c;">%s</span>&nbsp;&nbsp;'
                        '<span style="color:#e06c75;">[未读取]</span>' % name)
            it = QListWidgetItem(); it.setData(Qt.UserRole, name)
            lab = QLabel(html); lab.setWordWrap(True)
            lab.setTextInteractionFlags(Qt.NoTextInteraction)
            lab.setStyleSheet("background:transparent;")
            self.acct_list.addItem(it)
            sh = lab.sizeHint()
            # 富文本 QLabel 的 sizeHint 高度可能只算一行, 显式给足两行高度,
            # 否则第二行(时间+道具/药品/宝石)会被裁掉看不见
            it.setSizeHint(QSize(sh.width(), max(62, sh.height())))
            self.acct_list.setItemWidget(it, lab)
        self.acct_list.blockSignals(True)
        if old in self.order:
            self.acct_list.setCurrentRow(self.order.index(old))
        elif self.order:
            self.acct_list.setCurrentRow(0)
        self.acct_list.blockSignals(False)
        self.cur = old if old in self.order else (self.order[0] if self.order else None)

    # ---------- 视图/分类/搜索 ----------
    def _on_view(self, btn):
        self.stack.setCurrentIndex(0 if self.view_grp.checkedId() == 0 else 1)

    def _on_cat(self, which, text):
        if which == "sum":
            self.sum_cat = text; self.render_sum()
        else:
            self.single_cat = text; self.render_single()

    def _on_search(self, which, text):
        if which == "sum":
            self.sum_q = text.strip().lower(); self.render_sum()
        else:
            self.single_q = text.strip().lower(); self.render_single()

    def _on_select(self, row):
        if row < 0:
            self.cur = None
        else:
            it = self.acct_list.item(row)
            self.cur = it.data(Qt.UserRole) if it else None
        # 切换账号时, 关闭其他账号未在挂刷的弹框; 运行中的弹框保持挂刷不受影响
        for n, d in list(self.gs_dlg.items()):
            if n != self.cur and not d.running:
                d.close()
        self.render_single()
        self._refresh_log()

    # ---------- 账号增删 ----------
    def on_add(self):
        url = self.url.text().strip()
        if not url:
            QMessageBox.warning(self, "提示", "请先粘贴用户URL")
            return
        if url in [(self.roles.get(n) or {}).get("url") for n in self.order]:
            QMessageBox.information(self, "提示", "这个URL对应的账号已存在")
            return
        self.ident = RoleIdentify(url)
        self.ident.done.connect(lambda name, err: self._add_done(url, name, err))
        self.ident.start()

    def _add_done(self, url, name, err):
        if err or not name:
            QMessageBox.warning(self, "识别失败", err or "未识别到角色名")
            return
        if name in self.roles:
            QMessageBox.information(self, "提示", "账号 %s 已存在" % name)
            return
        self.roles[name] = {"url": url}
        self.order.append(name)
        self.save_cfg()
        self.rebuild_accounts()
        self.url.clear()
        QMessageBox.information(self, "已添加", "账号「%s」已添加, 正在读取背包…" % name)
        self.on_read(False)

    def on_del(self):
        row = self.acct_list.currentRow()
        if row < 0:
            QMessageBox.warning(self, "提示", "请先选中一个账号")
            return
        name = self.acct_list.item(row).data(Qt.UserRole)
        if QMessageBox.question(self, "确认删除", "确定删除账号「%s」？其背包数据也会移除。" % name) != QMessageBox.Yes:
            return
        d = self.gs_dlg.get(name)
        if d is not None:
            d.close()   # closeEvent 会自动停止该账号的挂刷
        else:
            w = self.gs_workers.get(name)
            if w and w.isRunning():
                w.stop()
        self.gs_dlg.pop(name, None)
        self.gs_workers.pop(name, None)
        if name in self.roles:
            del self.roles[name]
        if name in self.bag:
            del self.bag[name]
        gs_cfg = self.load_gs_cfg()
        if name in gs_cfg:
            del gs_cfg[name]
            self.save_gs_cfg(gs_cfg)
        self.order = [n for n in self.order if n != name]
        self.save_cfg(); self.save_bag()
        self.rebuild_accounts(); self.refresh_all()
        self._refresh_log()

    # ---------- 读取 ----------
    def on_read(self, all_accounts):
        if self.reader and self.reader.isRunning():
            QMessageBox.information(self, "提示", "正在读取中, 请稍候")
            return
        names = list(self.order) if all_accounts else ([self.cur] if self.cur else [])
        if not names:
            QMessageBox.warning(self, "提示", "请先添加账号")
            return
        self.reader = BagReader(names, self.roles)
        self.reader.sig_log.connect(self._reader_log)
        self.reader.sig_one.connect(self._reader_one)
        self.reader.sig_done.connect(self._reader_done)
        for b in self.read_btns:
            b.setEnabled(False)
        self.reader.start()

    def _reader_log(self, name, line):
        self.single_log.setText("%s %s" % (name, line))
        _app_log("%s %s" % (name, line))

    def _reader_one(self, name, data):
        self.bag[name] = data
        self.save_bag()
        self.rebuild_accounts()
        self.refresh_all()

    def _reader_done(self):
        for b in self.read_btns:
            b.setEnabled(True)
        self.sum_log.setText("读取完成 · %s" % datetime.now().strftime("%H:%M:%S"))
        self.single_log.setText("读取完成")

    # ---------- 渲染 ----------
    def refresh_all(self):
        self.render_sum()
        self.render_single()

    def render_sum(self):
        read = [n for n in self.order if self.bag.get(n)]
        wc = sum((self.bag[n]["meta"].get("weight_cur") or 0) for n in read)
        wm = sum((self.bag[n]["meta"].get("weight_max") or 0) for n in read)
        sv = sum((self.bag[n]["meta"].get("silver") or 0) for n in read)
        cp = sum((self.bag[n]["meta"].get("copper") or 0) for n in read)
        self.k_acc.set_value("%d / %d" % (len(read), len(self.order)))
        self.k_w.set_value("%s / %s" % (f"{wc:,}", f"{wm:,}"))
        self.k_w.bar.setValue(int(wc * 100 / wm) if wm else 0)
        self.k_s.set_value(f"{sv:,}")
        self.k_c.set_value(f"{cp:,}")

        agg = {}
        for name in read:
            tabs = self.bag[name].get("tabs") or {}
            for cat in CATS:
                for it in tabs.get(cat, []):
                    key = (cat, it["name"])
                    g = agg.setdefault(key, {"total": 0, "src": {}})
                    g["total"] += it["qty"]
                    g["src"][name] = g["src"].get(name, 0) + it["qty"]
        rows = []
        for (cat, nm), g in agg.items():
            if self.sum_cat != cat:
                continue
            src_txt = "  ".join("%s ×%d" % (a, q) for a, q in g["src"].items())
            hay = (nm + " " + cat + " " + " ".join(g["src"].keys())).lower()
            if self.sum_q and self.sum_q not in hay:
                continue
            rows.append((cat, nm, g["total"], src_txt, dict(g["src"])))
        rows.sort(key=lambda r: -r[2])
        t = self.sum_tbl
        t.setRowCount(len(rows))
        for i, (cat, nm, total, src, src_map) in enumerate(rows):
            no = QTableWidgetItem(str(i + 1)); no.setForeground(QColor("#5b6270"))
            t.setItem(i, 0, no)
            t.setItem(i, 1, QTableWidgetItem(nm))
            ci = QTableWidgetItem(cat); ci.setForeground(QColor("#5fc08a"))
            t.setItem(i, 2, ci)
            q = QTableWidgetItem("×%d" % total)
            q.setForeground(QColor("#d9b96c"))
            f = QFont(); f.setBold(True); q.setFont(f)
            q.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            t.setItem(i, 3, q)
            # 视觉: 蓝色小标签; 同时保留纯文本 item 供导出 CSV 使用
            si = QTableWidgetItem(src)
            si.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap)
            t.setItem(i, 4, si)
            t.setCellWidget(i, 4, make_src_widget(src_map))
        t.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)

    def render_single(self):
        d = self.bag.get(self.cur) if self.cur else None
        if d:
            meta = d.get("meta") or {}
            wc, wm = meta.get("weight_cur") or 0, meta.get("weight_max") or 0
            self.sk_w.val.setText("%s / %s" % (f"{wc:,}", f"{wm:,}"))
            self.sk_w.bar.setValue(int(wc * 100 / wm) if wm else 0)
            self.sk_s.set_value(f"{meta.get('silver') or 0:,}")
            self.sk_c.set_value(f"{meta.get('copper') or 0:,}")
        else:
            self.sk_w.val.setText("— / —"); self.sk_w.bar.setValue(0)
            self.sk_s.set_value("—"); self.sk_c.set_value("—")

        items = (d.get("tabs") or {}).get(self.single_cat, []) if d else []
        others = [n for n in self.order if n != self.cur]
        shown = []
        for it in items:
            hay = (it["name"] + " " + self.single_cat).lower()
            if self.single_q and self.single_q not in hay:
                continue
            shown.append(it)
        shown.sort(key=lambda x: -x["qty"])
        t = self.single_tbl
        is_gem = (self.single_cat == "宝石")   # 宝石不可赠送
        t.setRowCount(len(shown))
        # 列显隐与宽度: 宝石隐藏赠送列, 名称/分类/数量均分宽度
        hh = t.horizontalHeader()
        if is_gem:
            t.setColumnHidden(4, True)
            hh.setSectionResizeMode(1, QHeaderView.Stretch)
            hh.setSectionResizeMode(2, QHeaderView.Stretch)
            hh.setSectionResizeMode(3, QHeaderView.Stretch)
        else:
            t.setColumnHidden(4, False)
            hh.setSectionResizeMode(1, QHeaderView.Fixed); t.setColumnWidth(1, 180)
            hh.setSectionResizeMode(2, QHeaderView.Fixed); t.setColumnWidth(2, 58)
            hh.setSectionResizeMode(3, QHeaderView.Fixed); t.setColumnWidth(3, 90)
            hh.setSectionResizeMode(4, QHeaderView.Stretch)
        for i, it in enumerate(shown):
            no = QTableWidgetItem(str(i + 1)); no.setForeground(QColor("#5b6270"))
            t.setItem(i, 0, no)
            t.setItem(i, 1, QTableWidgetItem(it["name"]))
            ci = QTableWidgetItem(self.single_cat); ci.setForeground(QColor("#5fc08a"))
            t.setItem(i, 2, ci)
            q = QTableWidgetItem("×%d" % it["qty"])
            q.setForeground(QColor("#d9b96c"))
            f = QFont(); f.setBold(True); q.setFont(f)
            q.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            t.setItem(i, 3, q)
            if not is_gem:
                cell = QWidget(); gl = QHBoxLayout(cell)
                gl.setContentsMargins(2, 0, 2, 0); gl.setSpacing(4)
                for target in others:
                    b = QPushButton(target); b.setObjectName("chip")
                    b.clicked.connect(lambda _, nm=it["name"], tg=target, own=it["qty"], c=self.single_cat:
                                      self._gift_click(nm, tg, own, c))
                    gl.addWidget(b)
                gl.addStretch(1)
                t.setCellWidget(i, 4, cell)

    def _gift_click(self, item, target, own, category):
        dlg = GiftDlg(item, target, own, self)
        if dlg.exec_() != QDialog.Accepted:
            return
        if self.gift_worker and self.gift_worker.isRunning():
            QMessageBox.information(self, "提示", "正在赠送中, 请稍候")
            return
        qty = dlg.spin.value()
        url = (self.roles.get(self.cur) or {}).get("url")
        if not url:
            QMessageBox.warning(self, "提示", "当前账号没有有效URL")
            return
        self.gift_item, self.gift_target = item, target
        self.single_log.setText("正在赠送 %s ×%d → %s…" % (item, qty, target))
        self._refresh_log()
        self.gift_worker = GiftWorker(url, self.cur, target, item, category, qty)
        self.gift_worker.sig_log.connect(lambda s: (self.single_log.setText(s), self._refresh_log()))
        self.gift_worker.sig_done.connect(self._gift_done)
        self.gift_worker.start()

    def _gift_done(self, ok, msg):
        self.single_log.setText(msg)
        self._refresh_log()
        if ok:
            QMessageBox.information(self, "赠送成功", msg)
            # 成功后重新读取本号数据
            if self.cur and self.cur in self.roles:
                self.gift_item, self.gift_target = None, None
                self.on_read(False)
        else:
            QMessageBox.warning(self, "赠送失败", msg)

    # ---------- 挂刷辅助 ----------
    def on_guashua(self):
        name = self.cur
        url = (self.roles.get(name) or {}).get("url") if name else ""
        if not name or not url:
            QMessageBox.warning(self, "提示", "请先选中一个有效账号")
            return
        # 同一账号最多一个弹框: 已存在(含运行中)直接置前, 不再新建
        d = self.gs_dlg.get(name)
        if d is not None:
            d.raise_()
            d.activateWindow()
            return
        # 其他账号在挂刷不影响: 直接为本账号再开一个弹框, 多账号可同时挂刷
        cfg = self.load_gs_cfg().get(name) or {}
        dlg = GuashuaDlg(name, cfg, self)
        dlg.sig_toggle.connect(lambda on, n=name, u=url, dd=dlg: self._gs_toggle(n, u, dd, on))
        dlg.sig_closed.connect(lambda dd=dlg: self._gs_dlg_closed(dd))
        self.gs_dlg[name] = dlg
        dlg.show()

    def _gs_dlg_closed(self, dlg):
        for n, d in list(self.gs_dlg.items()):
            if d is dlg:
                self.gs_dlg.pop(n, None)

    def _gs_toggle(self, name, url, dlg, on):
        if not on:
            w = self.gs_workers.get(name)
            if w and w.isRunning():
                w.stop()
            dlg.set_running(False)
            return
        cfg = dlg.read_cfg()
        nt_mode = cfg.get("mode") == "niutou"
        if not nt_mode:
            if cfg["meetUrl"] and not cfg["meetUrl"].startswith(("http://", "https://")):
                QMessageBox.warning(dlg, "提示", "遇怪URL需以 http:// 或 https:// 开头，不填则默认获取识别URL")
                return
            if not cfg["monster"]:
                QMessageBox.warning(dlg, "提示", "请输入怪物名称")
                return
        try:
            rate = int(cfg["rate"])
        except ValueError:
            QMessageBox.warning(dlg, "提示", "请输入有效的攻击频率（ms）")
            return
        if rate < 25:
            QMessageBox.warning(dlg, "提示", "攻击频率不能小于 25 ms")
            return
        cfg["rate"] = rate
        if cfg["target"]:
            try:
                cfg["target"] = int(cfg["target"])
                if cfg["target"] < 1:
                    raise ValueError()
            except ValueError:
                QMessageBox.warning(dlg, "提示", "击杀数量需为正整数，不填则一直击杀")
                return
        else:
            cfg["target"] = 0
        if nt_mode:
            # 牛头山挂刷: 不做卖装/修装
            cfg["repairOn"] = False
            cfg["repairMin"] = 0
        elif cfg["repairOn"]:
            try:
                cfg["repairMin"] = float(cfg["repairMin"])
                if cfg["repairMin"] <= 0:
                    raise ValueError()
            except ValueError:
                QMessageBox.warning(dlg, "提示", "启用卖装/修装时请输入有效的间隔（分钟）")
                return
        else:
            cfg["repairMin"] = 0
        # 点击「开始挂刷」即保存该账号配置（每号独立）
        all_cfg = self.load_gs_cfg()
        all_cfg[name] = cfg
        self.save_gs_cfg(all_cfg)
        eff = dict(cfg)   # 生效快照：运行中修改配置不生效
        dlg.set_running(True)
        dlg.set_stats("启动中", 0, "不限 / 00:00" if not eff["target"] else "%d / 00:00" % eff["target"])
        w = GuashuaWorker(url, eff, self)
        w.sig_stat.connect(dlg.set_stats)
        w.sig_done.connect(lambda _msg, n=name: self._gs_done(n))
        self.gs_workers[name] = w
        w.start()

    def _gs_done(self, name):
        self.gs_workers.pop(name, None)
        d = self.gs_dlg.get(name)
        if d is not None:
            d.set_running(False)

    # ---------- 赠送日志显示 ----------
    def _refresh_log(self):
        """把当前账号的个人日志刷新到日志显示区。"""
        name = self.cur
        if hasattr(self, "log_title"):
            self.log_title.setText("赠送日志（日志/%s.log）" % (name or "账号"))
        if hasattr(self, "gift_log"):
            lines = account_log_read(name) if name else []
            self.gift_log.setPlainText("\n".join(lines) if lines else "（暂无赠送记录）")
            self.gift_log.moveCursor(QTextCursor.End)

    def _clear_log(self):
        if not self.cur:
            QMessageBox.information(self, "提示", "请先选中一个账号")
            return
        if QMessageBox.question(self, "确认清空", "确定清空账号「%s」的赠送日志？" % self.cur) != QMessageBox.Yes:
            return
        try:
            with open(account_log_path(self.cur), "w", encoding="utf-8"):
                pass
        except Exception:
            pass
        self._refresh_log()

    def _detail(self, kind):
        read = [n for n in self.order if self.bag.get(n)]
        if kind == "weight":
            rows = []
            tc = tm = 0
            for n in read:
                m = self.bag[n]["meta"]
                c, mx = m.get("weight_cur") or 0, m.get("weight_max") or 0
                tc += c; tm += mx
                rows.append((n, f"{c:,}", f"{mx:,}", ("%.1f%%" % (c * 100 / mx)) if mx else "-"))
            rows.append(("合计", f"{tc:,}", f"{tm:,}", ("%.1f%%" % (tc * 100 / tm)) if tm else "-"))
            DetailDlg("负重明细", ["账号", "当前负重", "上限", "占用率"], rows, self).exec_()
        else:
            key = "silver" if kind == "silver" else "copper"
            title = "银贝明细" if kind == "silver" else "铜贝明细"
            rows = []; tot = 0
            for n in read:
                v = self.bag[n]["meta"].get(key) or 0
                tot += v
                rows.append((n, f"{v:,}"))
            rows.append(("合计", f"{tot:,}"))
            DetailDlg(title, ["账号", "金额"], rows, self).exec_()

    # ---------- 导出 ----------
    def _export(self, which):
        t = self.sum_tbl if which == "sum" else self.single_tbl
        cols = [c for c in range(t.columnCount()) if not t.isColumnHidden(c)]
        heads = [t.horizontalHeaderItem(c).text() for c in cols]
        path, _ = QFileDialog.getSaveFileName(
            self, "导出 CSV", os.path.join(base_dir(), "%s.csv" % which), "CSV 文件 (*.csv)")
        if not path:
            return
        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f); w.writerow(heads)
                for r in range(t.rowCount()):
                    row = []
                    for c in cols:
                        it = t.item(r, c)
                        row.append(it.text() if it else "")
                    w.writerow(row)
            QMessageBox.information(self, "已导出", path)
        except Exception as e:
            QMessageBox.warning(self, "导出失败", str(e))

    def _changelog(self):
        QMessageBox.information(self, "更新日志", CHANGELOG)


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(build_qss())
    w = MainWindow()
    w.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    if HAS_GUI:
        main()
    else:
        print("PyQt5 不可用; 仅核心解析模块已加载。")
