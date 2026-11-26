# -*- coding: utf-8 -*-
"""
EchoMusic 下载核心：鉴权 / 取直链 / 歌曲详情 / 分享解析 / 下载 / 音轨提取
接口与签名常量取自 EchoMusic 安装目录 resources/server
"""
import hashlib, json, os, re, shutil, sqlite3, subprocess, sys, tempfile, time
import urllib.parse, urllib.request

APP_DIR = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
MEIPASS = getattr(sys, "_MEIPASS", APP_DIR)
DB_SRC = os.path.join(os.environ.get("APPDATA", ""), "echo-music", "echomusic.sqlite")
UA_API = "Android15-1070-11083-46-0-DiscoveryDRADProtocol-wifi"
UA_DL = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/126 Safari/537.36"

PLATFORMS = {
    "lite":    {"appid": 3116, "clientver": 11440,
                "salt_sig": "LnT6xpN3khm36zse0QzvmgTZ3waWdRSA",
                "salt_key": "185672dd44712f60bb1736df5a377e82",
                "pid": 411, "page_id": 967177915,
                "ppage_id": "356753938,823673182,967485191"},
    "default": {"appid": 1005, "clientver": 20489,
                "salt_sig": "OIlwieks28dk2k092lksi2UIkp",
                "salt_key": "57ae12eb6890223e355ccfcb74edf70d",
                "pid": 2, "page_id": 151369488,
                "ppage_id": "463467626,350369493,788954147"},
}

# 音效：界面名 -> 请求参数（None 表示原声，靠 quality 决定）
EFFECTS = [
    ("原声",     None),
    ("钢琴",     "piano"),
    ("人声",     "vocal"),
    ("伴奏",     "instrumental"),
    ("骨笛",     "subwoofer"),
    ("尤克里里", "ancient"),
    ("唢呐",     "surnay"),
    ("DJ",       "dj"),
]
MAGIC_QUALITY = {"piano": "magic_piano", "subwoofer": "magic_subwoofer",
                 "ancient": "magic_ancient", "surnay": "magic_surnay", "dj": "magic_dj"}


def md5(s):
    return hashlib.md5(s.encode("utf-8")).hexdigest()


def log(*a):
    print(*a, file=sys.stderr)


# ---------------- 鉴权 ----------------

def read_auth():
    """从 EchoMusic 的 sqlite 快照里取设备与账号凭据"""
    if not os.path.exists(DB_SRC):
        raise RuntimeError("找不到 EchoMusic 数据库，请先打开并登录 EchoMusic")
    tmpdir = os.path.join(tempfile.gettempdir(), "echo_dl_cache")
    os.makedirs(tmpdir, exist_ok=True)
    dst = os.path.join(tmpdir, "e.sqlite")
    for suffix in ("", "-wal", "-shm"):
        src = DB_SRC + suffix
        if os.path.exists(src):
            try:
                shutil.copy2(src, dst + suffix)
            except Exception:
                pass
    con = sqlite3.connect(dst)
    try:
        dev = json.loads(con.execute("select value_json from app_kv where key='pinia:device'").fetchone()[0])["info"]
        usr = json.loads(con.execute("select value_json from app_kv where key='pinia:user'").fetchone()[0])["info"]
    finally:
        con.close()
    if not usr.get("token"):
        raise RuntimeError("EchoMusic 未登录，请先在软件里登录账号")
    return {"dfid": dev.get("dfid") or "-", "mid": str(dev.get("mid") or ""),
            "userid": usr.get("userid") or 0, "token": usr.get("token") or ""}


# ---------------- 接口 ----------------

def get_song_url(hash_, album_audio_id=0, album_id=0, auth=None,
                 quality="320", platform="lite", free_part=0):
    P = PLATFORMS[platform]
    auth = auth or read_auth()
    q = MAGIC_QUALITY.get(quality, quality)
    ct = int(time.time())
    params = {
        "dfid": auth["dfid"], "mid": auth["mid"], "uuid": "-",
        "appid": P["appid"], "clientver": P["clientver"], "clienttime": ct,
        "album_id": int(album_id or 0), "area_code": 1, "hash": hash_.lower(),
        "ssa_flag": "is_fromtrack", "version": 11430, "page_id": P["page_id"],
        "quality": q, "album_audio_id": int(album_audio_id or 0),
        "behavior": "play", "pid": P["pid"], "cmd": 26, "pidversion": 3001,
        "IsFreePart": free_part, "ppage_id": P["ppage_id"], "cdnBackup": 1, "module": "",
    }
    if auth["token"]:
        params["token"] = auth["token"]
    if auth["userid"]:
        params["userid"] = auth["userid"]
    params["key"] = md5("%s%s%s%s%s" % (params["hash"], P["salt_key"], P["appid"],
                                        auth["mid"], auth["userid"] or 0))
    ps = "".join("%s=%s" % (k, v) for k, v in sorted(params.items()))
    params["signature"] = md5("%s%s%s" % (P["salt_sig"], ps, P["salt_sig"]))
    url = "https://gateway.kugou.com/v5/url?" + urllib.parse.urlencode(params, safe=",")
    req = urllib.request.Request(url, headers={
        "User-Agent": UA_API, "x-router": "trackercdn.kugou.com",
        "dfid": auth["dfid"], "mid": auth["mid"], "clienttime": str(ct)})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8", "ignore"))


def song_detail(hash_, auth=None, album_audio_id=0, platform="lite"):
    """必须用 audio_id=0 只按 hash 查，传别的 id 会串成另一首歌"""
    P = PLATFORMS[platform]
    auth = auth or read_auth()
    ct = int(time.time() * 1000)
    dm = {"appid": P["appid"], "clienttime": ct, "clientver": P["clientver"],
          "data": [{"hash": hash_.upper(), "audio_id": 0}],
          "dfid": auth["dfid"],
          "key": md5("%s%s%s%s" % (P["appid"], P["salt_sig"], P["clientver"], ct)),
          "mid": auth["mid"]}
    if auth["token"]:
        dm["token"] = auth["token"]
    if auth["userid"]:
        dm["userid"] = auth["userid"]
    body = json.dumps(dm, separators=(",", ":"), ensure_ascii=False)
    ps = "".join("%s=%s" % (k, json.dumps(v, separators=(",", ":"), ensure_ascii=False)
                            if isinstance(v, (dict, list)) else v) for k, v in sorted(dm.items()))
    dm["signature"] = md5("%s%s%s%s" % (P["salt_sig"], ps, body, P["salt_sig"]))
    req = urllib.request.Request(
        "http://kmr.service.kugou.com/v1/audio/audio", data=body.encode("utf-8"),
        headers={"User-Agent": UA_API, "x-router": "kmr.service.kugou.com",
                 "Content-Type": "application/json", "dfid": dm["dfid"],
                 "mid": dm["mid"], "clienttime": str(ct)})
    with urllib.request.urlopen(req, timeout=25) as r:
        res = json.loads(r.read().decode("utf-8", "ignore"))
    d = (res.get("data") or [{}])[0]
    if (d.get("hash") or "").upper() != hash_.upper():
        raise RuntimeError("详情与 hash 不匹配")
    return d


# ---------------- 分享链接 ----------------

HASH_RE = re.compile(r"[0-9A-Fa-f]{32}")
URL_RE = re.compile(r"https?://[^\s\"'<>）)]+")
HASH_IN_URL = re.compile(r"/v3/([0-9a-f]{32})/", re.I)


def url_file_hash(url):
    m = HASH_IN_URL.search(url or "")
    return m.group(1).upper() if m else ""


def parse_share(text):
    """返回 {'kind','hash','album_id','album_audio_id'} 或 None"""
    text = (text or "").strip()
    if not text:
        return None
    m = URL_RE.search(text)
    target = None
    if m:
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(m.group(0)).query)
        target = (qs.get("target") or [None])[0]
    elif text.startswith("echomusic://"):
        target = text
    if target:
        u = urllib.parse.urlparse(target)
        kind = (u.netloc or "song").lower()
        h = u.path.strip("/").upper()
        p = dict(urllib.parse.parse_qsl(u.query))
        if HASH_RE.fullmatch(h):
            return {"kind": kind, "hash": h,
                    "album_id": p.get("albumId") or p.get("albumid") or 0,
                    "album_audio_id": p.get("albumAudioId") or p.get("album_audio_id") or 0}
    h = HASH_RE.search(text)
    if h:
        return {"kind": "song", "hash": h.group(0).upper(), "album_id": 0, "album_audio_id": 0}
    return None


# ---------------- 音源解析 ----------------

def _pick_stream(hash_, album_audio_id, album_id, auth, quality, allow=None, fallback=True):
    """返回 (url, ext, bitrate, file_hash) 或 None；带音源白名单校验

    fallback=False 用于魔法音效：宁可失败也不能悄悄退化成原声。
    """
    allow = {x.upper() for x in (allow or []) if x}
    quals = (quality, "320", "128") if fallback else (quality,)
    for plat in ("lite", "default"):
        for br in quals:
            try:
                r = get_song_url(hash_, album_audio_id, album_id, auth, quality=br, platform=plat)
            except Exception:
                continue
            urls = r.get("url") or []
            if not urls:
                continue
            fh = url_file_hash(urls[0])
            if allow and fh and fh not in allow:
                continue
            return urls[0], (r.get("extName") or "mp3").lower(), r.get("bitRate") or 0, fh
    return None


def resolve(hash_, album_audio_id, album_id, detail, effect, quality="320"):
    """
    effect: None=原声, 'vocal'=人声, 'instrumental'=伴奏, 其余为魔法音效参数
    返回 dict(url, ext, bitrate, file_hash, kind)
    """
    allow = [detail.get("hash_320"), detail.get("hash_128"), detail.get("hash"), hash_]
    if effect in (None, ""):
        got = _pick_stream(hash_, album_audio_id, album_id, _AUTH(), quality=quality, allow=allow)
        if not got:
            raise RuntimeError("取不到原声音源")
        return {"url": got[0], "ext": got[1], "bitrate": got[2], "file_hash": got[3], "kind": "normal"}
    if effect in ("vocal", "instrumental"):
        r = get_song_url(hash_, album_audio_id, album_id, _AUTH(),
                         quality="magic_acappella", platform="lite")
        urls = r.get("url") or []
        if not urls:
            raise RuntimeError("这首不支持人声分离（%s）" % (r.get("error_code") or r.get("status")))
        return {"url": urls[0], "ext": (r.get("extName") or "mkv").lower(),
                "bitrate": r.get("bitRate") or 0, "file_hash": url_file_hash(urls[0]),
                "kind": effect}
    got = _pick_stream(hash_, album_audio_id, album_id, _AUTH(), quality=effect, fallback=False)
    if not got:
        raise RuntimeError("这首不支持该音效（酷狗返回 20010）")
    return {"url": got[0], "ext": got[1], "bitrate": got[2], "file_hash": got[3], "kind": effect}


_AUTH_CACHE = {}


def _AUTH():
    if "cur" not in _AUTH_CACHE:
        _AUTH_CACHE["cur"] = read_auth()
    return _AUTH_CACHE["cur"]


def refresh_auth():
    _AUTH_CACHE.pop("cur", None)
    return _AUTH()


# ---------------- 下载 ----------------

def download(url, path, file_hash="", progress=None, session=None):
    """下载并做 md5 对账；返回 (字节数, 实际落盘路径)

    目标文件可能被杀软/播放器占用，此时自动改用带序号的备用名，不中断流程。
    """
    tmp = path + ".part"
    if os.path.exists(tmp):
        try:
            os.remove(tmp)
        except Exception:
            tmp = "%s.%d.part" % (path, os.getpid())
    h = hashlib.md5()
    got = 0
    req = urllib.request.Request(url, headers={"User-Agent": UA_DL, "Referer": "https://www.kugou.com/"})
    with urllib.request.urlopen(req, timeout=90) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("content-length") or 0)
        while True:
            if session is not None and session.get("cancel"):
                try:
                    os.remove(tmp)
                except Exception:
                    pass
                raise RuntimeError("已取消")
            chunk = r.read(1 << 18)
            if not chunk:
                break
            h.update(chunk)
            f.write(chunk)
            got += len(chunk)
            if progress:
                progress(got, total)
    if file_hash and h.hexdigest().upper() != file_hash.upper():
        try:
            os.remove(tmp)
        except Exception:
            pass
        raise RuntimeError("音源校验失败（文件与曲目不符）")

    final = path
    try:
        os.replace(tmp, path)
    except OSError:
        stem, ext = os.path.splitext(path)
        for i in range(2, 20):
            cand = "%s_%d%s" % (stem, i, ext)
            try:
                os.replace(tmp, cand)
                final = cand
                break
            except OSError:
                continue
        else:
            raise RuntimeError("输出文件被占用，无法写入：%s（关掉正在播放它的程序后重试）"
                               % os.path.basename(path))
    return got, final


# ---------------- ffmpeg 音轨提取 ----------------

def find_tool(name):
    cands = [os.path.join(MEIPASS, name + ".exe"), os.path.join(APP_DIR, name + ".exe"),
             os.path.join(APP_DIR, "bin", name + ".exe")]
    for c in cands:
        if os.path.exists(c):
            return c
    exe = shutil.which(name)
    if exe:
        return exe
    for root in (r"D:\剪映", r"C:\Program Files", r"D:\SnowLeopard Vision"):
        if os.path.isdir(root):
            for dirpath, _dirs, files in os.walk(root):
                if name + ".exe" in files:
                    return os.path.join(dirpath, name + ".exe")
    return None


def list_tracks(mkv_path):
    """用 ffmpeg -i 解析音轨（不依赖 ffprobe，静态构建也适用）

    返回 [(index, title, bitrate_str)]
    """
    ff = find_tool("ffmpeg")
    if not ff:
        return []
    try:
        p = subprocess.run([ff, "-hide_banner", "-i", mkv_path],
                           capture_output=True, timeout=60)
        text = (p.stderr or b"").decode("utf-8", "ignore")
    except Exception:
        return []
    tracks = []
    cur = None
    for line in text.splitlines():
        m = re.search(r"Stream #0:(\d+).*?: Audio:.*?(\d+) kb/s", line)
        if m:
            cur = [int(m.group(1)), "", m.group(2)]
            tracks.append(cur)
            continue
        if cur is not None:
            t = re.search(r"title\s*:\s*(.+)", line)
            if t and not cur[1]:
                cur[1] = t.group(1).strip()
    return [(i, title, br) for i, title, br in tracks]


def _ffmpeg_error(rc, stderr_bytes):
    """把 ffmpeg 的失败翻译成能看懂的原因"""
    tail = (stderr_bytes or b"").decode("utf-8", "ignore").strip()
    if rc in (-1073741515, 3221225781):
        return "ffmpeg 无法启动：缺少依赖 DLL（请改用静态构建的 ffmpeg）"
    if rc == 0:
        return "未生成输出文件：%s" % (tail[-300:] or "ffmpeg 无输出")
    return "音轨提取失败（退出码 %s）：%s" % (rc, tail[-300:] or "ffmpeg 无任何输出")


def extract_track(mkv_path, want, out_path):
    """want: '人声' / '伴奏'；从 mkv 里 copy 出对应音轨为 mp3"""
    ff = find_tool("ffmpeg")
    if not ff:
        raise RuntimeError("缺少 ffmpeg，无法拆出人声/伴奏")
    if not os.path.exists(mkv_path):
        raise RuntimeError("临时文件不存在：%s" % os.path.basename(mkv_path))
    tracks = list_tracks(mkv_path)
    idx = None
    for i, title, _br in tracks:
        if want and want in title:
            idx = i
            break
    if idx is None:
        # 兜底：0 号=伴奏、1 号=人声（与酷狗文件实测一致）
        idx = 0 if want == "伴奏" else 1
    if os.path.exists(out_path):
        try:
            os.remove(out_path)
        except Exception:
            raise RuntimeError("输出文件被占用，无法覆盖：%s" % os.path.basename(out_path))
    cmd = [ff, "-hide_banner", "-y", "-i", mkv_path, "-map", "0:a:%d" % idx,
           "-c", "copy", out_path]
    p = subprocess.run(cmd, capture_output=True, timeout=300)
    if p.returncode != 0 or not os.path.exists(out_path) or os.path.getsize(out_path) == 0:
        raise RuntimeError(_ffmpeg_error(p.returncode, p.stderr))
    return out_path
