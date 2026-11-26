# -*- coding: utf-8 -*-
"""
EchoMusic Downloader —— 命令行入口

  python cli.py "分享链接"                 下载分享的单曲
  python cli.py --clip                    从剪贴板读取
  python cli.py --file links.txt          批量，一行一条
  python cli.py --effect 伴奏 "链接"        指定音效
  python cli.py --lossless "链接"          原声取无损 FLAC
  python cli.py --dir D:\\Music "链接"      指定输出目录
  python cli.py --all                     导出曲库全部可下载歌曲
  python cli.py --probe                   只探测哪些能下载
"""
import argparse, json, os, re, shutil, sqlite3, sys, tempfile

import core

EFFECT_MAP = dict(core.EFFECTS)


def list_library(limit=2000):
    """读取 EchoMusic 曲库（sqlite 快照）"""
    tmpdir = os.path.join(tempfile.gettempdir(), "echo_dl_cache")
    os.makedirs(tmpdir, exist_ok=True)
    dst = os.path.join(tmpdir, "lib.sqlite")
    for suffix in ("", "-wal", "-shm"):
        src = core.DB_SRC + suffix
        if os.path.exists(src):
            try:
                shutil.copy2(src, dst + suffix)
            except Exception:
                pass
    if not os.path.exists(dst):
        raise RuntimeError("找不到曲库：%s" % core.DB_SRC)
    con = sqlite3.connect(dst)
    con.row_factory = sqlite3.Row
    try:
        rows = con.execute(
            "select hash,title,artist,payload_json from songs "
            "where hash is not null and hash!='' limit ?", (limit,)).fetchall()
    finally:
        con.close()
    out = []
    for r in rows:
        try:
            pj = json.loads(r["payload_json"])
        except Exception:
            pj = {}
        out.append({
            "hash": r["hash"], "title": r["title"] or "unknown",
            "artist": r["artist"] or "",
            "album_id": int(pj.get("albumId") or 0),
            "album_audio_id": int(pj.get("albumAudioId") or 0),
        })
    return out


def safe_name(s):
    return re.sub(r'[\\/:*?"<>|\r\n\t]', "_", str(s)).strip()[:110]


def build_name(title, artist, effect):
    base = ("%s - %s" % (artist, title)) if artist and artist not in title else title
    if effect and effect != "原声":
        base += " [%s]" % effect
    return safe_name(base)


def fetch_one(item, auth, effect, quality, outdir, log):
    h = item["hash"]
    d = core.song_detail(h, auth)
    title = d.get("audio_name") or h[:8]
    artist = d.get("author_name") or ""
    aid = int(item.get("album_audio_id") or 0) or int(d.get("audio_id") or 0)
    alb = int(item.get("album_id") or 0) or int(d.get("album_id") or 0)
    param = EFFECT_MAP.get(effect)
    if effect not in EFFECT_MAP:
        raise RuntimeError("未知音效：%s（可选：%s）" % (effect, "、".join(EFFECT_MAP)))

    st = core.resolve(h, aid, alb, d, param, quality=quality)
    base = build_name(title, artist, effect)

    if st["kind"] in ("vocal", "instrumental"):
        tmp = os.path.join(outdir, ".__tmp_%s.mkv" % h[:8])
        _, tmp = core.download(st["url"], tmp, st["file_hash"])
        want = "人声" if st["kind"] == "vocal" else "伴奏"
        out = os.path.join(outdir, base + ".mp3")
        core.extract_track(tmp, want, out)
        try:
            os.remove(tmp)
        except Exception:
            pass
    else:
        out = os.path.join(outdir, base + "." + st["ext"])
        _, out = core.download(st["url"], out, st["file_hash"])
    return out, st


def main():
    ap = argparse.ArgumentParser(description="EchoMusic Downloader CLI")
    ap.add_argument("inputs", nargs="*", help="分享链接 / 整段分享文本 / 32 位 hash")
    ap.add_argument("--clip", action="store_true", help="从剪贴板读取")
    ap.add_argument("--file", help="从文本文件批量读取，一行一条")
    ap.add_argument("--dir", default=None, help="输出目录")
    ap.add_argument("--effect", default="原声", help="音效：原声/钢琴/人声/伴奏/骨笛/尤克里里/唢呐/DJ")
    ap.add_argument("--lossless", action="store_true", help="原声取无损 FLAC")
    ap.add_argument("--all", action="store_true", help="导出曲库全部可下载歌曲")
    ap.add_argument("--probe", action="store_true", help="只探测能否下载")
    a = ap.parse_args()

    outdir = a.dir or os.path.join(core.APP_DIR, "downloads")
    os.makedirs(outdir, exist_ok=True)
    auth = core.refresh_auth()
    quality = "flac" if a.lossless else "320"

    if a.all or a.probe:
        songs = list_library()
        ok = fail = 0
        for i, s in enumerate(songs, 1):
            tag = "%s - %s" % (s["artist"], s["title"])
            try:
                if a.probe:
                    d = core.song_detail(s["hash"], auth)
                    core.resolve(s["hash"], s["album_audio_id"], s["album_id"], d,
                                 EFFECT_MAP.get(a.effect), quality=quality)
                    ok += 1
                    print("[%d/%d] OK   %s" % (i, len(songs), tag))
                else:
                    out, _ = fetch_one(s, auth, a.effect, quality, outdir, print)
                    ok += 1
                    print("[%d/%d] OK   %s  (%.1f MB)" % (i, len(songs), tag,
                          os.path.getsize(out) / 1048576))
            except Exception as e:
                fail += 1
                print("[%d/%d] FAIL %s  %s" % (i, len(songs), tag, e))
        print("\n成功 %d / 失败 %d\n输出：%s" % (ok, fail, outdir))
        return

    raws = list(a.inputs)
    if a.clip:
        raws.append(gui_clipboard())
    if a.file:
        with open(a.file, encoding="utf-8") as f:
            raws += [ln.strip() for ln in f if ln.strip()]
    if not raws and not sys.stdin.isatty():
        raws += [ln.strip() for ln in sys.stdin if ln.strip()]
    if not raws:
        c = gui_clipboard()
        if c.strip():
            raws.append(c)
    if not raws:
        ap.print_help()
        return

    seen = set()
    for raw in raws:
        info = core.parse_share(raw)
        if not info or info["hash"] in seen:
            continue
        seen.add(info["hash"])
        try:
            out, st = fetch_one(info, auth, a.effect, quality, outdir, print)
            print("OK  %s  (%s / %dkbps / %.1f MB)" % (
                os.path.basename(out), st["ext"], (st["bitrate"] or 0) // 1000,
                os.path.getsize(out) / 1048576))
        except Exception as e:
            print("FAIL %s  %s" % (info["hash"], e))
    print("输出：%s" % outdir)


def gui_clipboard():
    try:
        import ctypes
        u = ctypes.windll.user32
        if not u.OpenClipboard(None):
            return ""
        try:
            h = u.GetClipboardData(13)
            if not h:
                return ""
            p = ctypes.windll.kernel32.GlobalLock(h)
            try:
                return ctypes.wstring_at(p)
            finally:
                ctypes.windll.kernel32.GlobalUnlock(h)
        finally:
            u.CloseClipboard()
    except Exception:
        return ""


if __name__ == "__main__":
    main()
