# -*- coding: utf-8 -*-
"""EchoMusic 下载器 —— 图形界面"""
import json, os, queue, re, sys, threading, time, traceback
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

try:
    from ctypes import windll
    windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass

import core

BG      = "#FFFFFF"
CARD    = "#F6F7F9"
FIELD   = "#FFFFFF"
BORDER  = "#E3E4E8"
TEXT    = "#1B1D22"
SUB     = "#8A8F98"
GREEN   = "#13B58A"
GREEN_BG= "#E7F8F1"
HOVER   = "#EFEFF3"

FONT      = ("Microsoft YaHei UI", 9)
FONT_B    = ("Microsoft YaHei UI", 9, "bold")
FONT_T    = ("Microsoft YaHei UI", 13, "bold")
FONT_S    = ("Microsoft YaHei UI", 8)
FONT_MONO = ("Consolas", 8)

EFFECTS = core.EFFECTS


def fmt_dur(ms):
    s = int(int(ms or 0) / 1000)
    return "%d:%02d" % (s // 60, s % 60)


def fmt_size(n):
    if not n:
        return ""
    return "%.2f MB" % (n / 1048576)


class RoundCard(tk.Frame):
    def __init__(self, master, **kw):
        kw.setdefault("bg", CARD)
        super().__init__(master, bg=CARD, highlightbackground=BORDER,
                         highlightthickness=1, bd=0)


class EffButton(tk.Frame):
    """扁平音效按钮，支持选中态"""
    def __init__(self, master, text, cmd, width=8):
        super().__init__(master, bg=CARD, highlightbackground=BORDER,
                         highlightthickness=1, bd=0, cursor="hand2")
        self.text = text
        self.cmd = cmd
        self.selected = False
        self.enabled = True
        self.lb = tk.Label(self, text=text, bg=CARD, fg=TEXT, font=FONT,
                           padx=10, pady=6, cursor="hand2")
        self.lb.pack(fill="both", expand=True)
        for w in (self, self.lb):
            w.bind("<Button-1>", self._click)
            w.bind("<Enter>", self._enter)
            w.bind("<Leave>", self._leave)

    def _click(self, _e=None):
        if self.enabled and self.cmd:
            self.cmd(self.text)

    def _enter(self, _e=None):
        if not self.selected and self.enabled:
            self.config(bg=HOVER)
            self.lb.config(bg=HOVER)

    def _leave(self, _e=None):
        if not self.selected:
            self.config(bg=CARD)
            self.lb.config(bg=CARD)

    def set_selected(self, on):
        self.selected = on
        if on:
            self.config(bg=GREEN_BG, highlightbackground=GREEN)
            self.lb.config(bg=GREEN_BG, fg=GREEN, font=FONT_B)
        else:
            self.config(bg=CARD, highlightbackground=BORDER)
            self.lb.config(bg=CARD, fg=TEXT, font=FONT)


class App:
    def __init__(self, root):
        self.root = root
        self.q = queue.Queue()
        self.session = {"cancel": False}
        self.busy = False
        self.detail = None
        self.cur_hash = ""
        self.effect = "原声"
        self.lossless = tk.BooleanVar(value=False)
        self._debounce = None

        root.title("EchoMusic 下载器")
        root.configure(bg=BG)
        root.geometry("600x668")
        root.minsize(560, 600)
        try:
            root.iconbitmap(default="")
        except Exception:
            pass

        self._build()
        self.root.after(80, self._poll)

    # ---------------- 界面 ----------------

    def _build(self):
        wrap = tk.Frame(self.root, bg=BG)
        wrap.pack(fill="both", expand=True, padx=16, pady=(12, 12))

        head = tk.Frame(wrap, bg=BG)
        head.pack(fill="x")
        tk.Label(head, text="EchoMusic 下载器", bg=BG, fg=TEXT, font=FONT_T).pack(side="left")
        self.state_lb = tk.Label(head, text="", bg=BG, fg=SUB, font=FONT_S)
        self.state_lb.pack(side="right")
        self.dis_lb = tk.Label(head, text="免责声明", bg=BG, fg=SUB, font=FONT_S,
                               cursor="hand2")
        self.dis_lb.pack(side="right", padx=(0, 10))
        self.dis_lb.bind("<Button-1>", lambda _e: self._open_disclaimer())
        self.dis_lb.bind("<Enter>", lambda _e: self.dis_lb.config(fg=GREEN))
        self.dis_lb.bind("<Leave>", lambda _e: self.dis_lb.config(fg=SUB))

        # --- 分享链接 ---
        self._section(wrap, "分享链接")
        row1 = tk.Frame(wrap, bg=BG)
        row1.pack(fill="x", pady=(5, 10))
        self.url_var = tk.StringVar()
        self.url_entry = tk.Entry(row1, textvariable=self.url_var, font=FONT, bg=FIELD, fg=TEXT,
                                  relief="flat", highlightthickness=1,
                                  highlightbackground=BORDER, highlightcolor=GREEN,
                                  insertbackground=TEXT)
        self.url_entry.pack(side="left", fill="x", expand=True, ipady=8, padx=(0, 8))
        self.url_var.trace_add("write", lambda *_: self._on_url_change())
        self._small_btn(row1, "粘贴", self._paste)

        # --- 保存位置 ---
        self._section(wrap, "保存位置")
        row2 = tk.Frame(wrap, bg=BG)
        row2.pack(fill="x", pady=(5, 10))
        self.dir_var = tk.StringVar(value=self._default_dir())
        tk.Entry(row2, textvariable=self.dir_var, font=FONT, bg=FIELD, fg=TEXT, relief="flat",
                 highlightthickness=1, highlightbackground=BORDER, highlightcolor=GREEN,
                 insertbackground=TEXT).pack(side="left", fill="x", expand=True, ipady=8, padx=(0, 8))
        self._small_btn(row2, "浏览", self._browse)

        # --- 音效 ---
        self._section(wrap, "歌曲音效")
        grid = tk.Frame(wrap, bg=BG)
        grid.pack(fill="x", pady=(5, 3))
        self.eff_btns = {}
        for i, (name, _param) in enumerate(EFFECTS):
            r, c = divmod(i, 3)
            b = EffButton(grid, name, self._select_effect)
            b.grid(row=r, column=c, padx=(0, 6), pady=(0, 6), sticky="ew")
            self.eff_btns[name] = b
        for c in range(3):
            grid.columnconfigure(c, weight=1)

        qrow = tk.Frame(wrap, bg=BG)
        qrow.pack(fill="x", pady=(2, 9))
        tk.Label(qrow, text="原声音质", bg=BG, fg=SUB, font=FONT_S).pack(side="left")
        self.q_lb = tk.Label(qrow, text="", bg=BG, fg=SUB, font=FONT_S)
        for txt, val in (("320 kbps", False), ("无损 FLAC", True)):
            rb = tk.Radiobutton(qrow, text=txt, variable=self.lossless, value=val, bg=BG, fg=TEXT,
                                font=FONT_S, activebackground=BG, selectcolor=BG,
                                highlightthickness=0, bd=0, cursor="hand2")
            rb.pack(side="left", padx=(12, 0))
        self.q_lb.pack(side="left", padx=(10, 0))

        # --- 识别信息 ---
        self.card = RoundCard(wrap)
        self.card.pack(fill="x", pady=(3, 9))
        self.info = tk.Label(self.card, text="粘贴分享链接后自动识别歌曲", bg=CARD, fg=SUB,
                             font=FONT, anchor="w", justify="left", padx=12, pady=10)
        self.info.pack(fill="x")

        # --- 进度 ---
        prow = tk.Frame(wrap, bg=BG)
        prow.pack(fill="x", pady=(0, 5))
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("Echo.Horizontal.TProgressbar", troughcolor="#EEEEF1",
                        background=GREEN, bordercolor="#EEEEF1", lightcolor=GREEN,
                        darkcolor=GREEN, thickness=8)
        self.pb = ttk.Progressbar(prow, style="Echo.Horizontal.TProgressbar",
                                  mode="determinate", maximum=100)
        self.pb.pack(side="left", fill="x", expand=True, padx=(0, 12))
        self.pct = tk.Label(prow, text="", bg=BG, fg=SUB, font=FONT_S, width=9)
        self.pct.pack(side="left")

        self.dl_btn = tk.Label(wrap, text="开始下载", bg=GREEN, fg="#FFFFFF", font=FONT_B,
                               pady=9, cursor="hand2")
        self.dl_btn.pack(fill="x", pady=(5, 9))
        self.dl_btn.bind("<Button-1>", lambda _e: self._start())
        self.dl_btn.bind("<Enter>", lambda _e: self.dl_btn.config(bg="#0FA57C"))
        self.dl_btn.bind("<Leave>", lambda _e: self.dl_btn.config(bg=GREEN))

        # --- 日志 ---
        self._section(wrap, "日志")
        lg = tk.Frame(wrap, bg=BG)
        lg.pack(fill="both", expand=True, pady=(5, 0))
        self.log_txt = tk.Text(lg, height=5, font=FONT_MONO, bg=CARD, fg=SUB, relief="flat",
                               highlightthickness=1, highlightbackground=BORDER, wrap="word",
                               padx=10, pady=8, state="disabled")
        self.log_txt.pack(side="left", fill="both", expand=True)
        sb = tk.Scrollbar(lg, command=self.log_txt.yview, relief="flat", width=10)
        sb.pack(side="right", fill="y")
        self.log_txt.config(yscrollcommand=sb.set)

        self._select_effect("原声")

    def _section(self, parent, text):
        tk.Label(parent, text=text, bg=BG, fg=TEXT, font=FONT_B).pack(anchor="w")

    def _small_btn(self, parent, text, cmd):
        b = tk.Label(parent, text=text, bg=CARD, fg=TEXT, font=FONT, padx=12, pady=6,
                     cursor="hand2", highlightbackground=BORDER, highlightthickness=1)
        b.pack(side="left")
        b.bind("<Button-1>", lambda _e: cmd())
        b.bind("<Enter>", lambda _e: b.config(bg=HOVER))
        b.bind("<Leave>", lambda _e: b.config(bg=CARD))
        return b

    def _open_disclaimer(self):
        for p in (resource_path("免责声明.txt"),
                  os.path.join(core.APP_DIR, "免责声明.txt"),
                  os.path.join(core.APP_DIR, "EchoMusic下载", "免责声明.txt")):
            if os.path.exists(p):
                try:
                    os.startfile(p)
                    return
                except Exception as e:
                    messagebox.showinfo("免责声明", "无法打开：%s" % e)
                    return
        messagebox.showinfo("免责声明", "未找到免责声明文件")

    def _default_dir(self):
        base = core.APP_DIR
        legacy = os.path.join(base, "EchoMusic下载", "分享下载")
        d = legacy if os.path.isdir(os.path.dirname(legacy)) else os.path.join(base, "分享下载")
        os.makedirs(d, exist_ok=True)
        return d

    # ---------------- 交互 ----------------

    def _paste(self):
        try:
            self.url_var.set(self.root.clipboard_get())
        except Exception:
            self._log("剪贴板为空")

    def _browse(self):
        d = filedialog.askdirectory(initialdir=self.dir_var.get() or os.path.expanduser("~"))
        if d:
            self.dir_var.set(d)

    def _select_effect(self, name):
        self.effect = name
        for k, b in self.eff_btns.items():
            b.set_selected(k == name)
        self.q_lb.config(text="（选中原声时生效）" if name != "原声" else "")

    def _on_url_change(self):
        if self._debounce:
            self.root.after_cancel(self._debounce)
        self._debounce = self.root.after(650, self._lookup)

    def _lookup(self):
        raw = self.url_var.get().strip()
        info = core.parse_share(raw)
        if not info:
            self.detail = None
            self.cur_hash = ""
            self.info.config(text="粘贴分享链接后自动识别歌曲", fg=SUB)
            return
        if info["hash"] == self.cur_hash and self.detail:
            return
        self.cur_hash = info["hash"]
        self.info.config(text="识别中…", fg=SUB)
        threading.Thread(target=self._lookup_worker, args=(info["hash"],), daemon=True).start()

    def _lookup_worker(self, h):
        try:
            d = core.song_detail(h, core.refresh_auth())
            self.q.put(("detail", d))
        except Exception as e:
            self.q.put(("detail_err", str(e)))

    # ---------------- 下载 ----------------

    def _start(self):
        if self.busy:
            self.session["cancel"] = True
            self._log("正在取消…")
            return
        raw = self.url_var.get().strip()
        info = core.parse_share(raw)
        if not info:
            messagebox.showwarning("提示", "请先粘贴有效的分享链接或歌曲 hash")
            return
        outdir = self.dir_var.get().strip()
        if not outdir:
            messagebox.showwarning("提示", "请选择保存位置")
            return
        try:
            os.makedirs(outdir, exist_ok=True)
        except Exception as e:
            messagebox.showerror("错误", "保存目录不可用：%s" % e)
            return
        # 所有 Tk 变量必须在主线程读出来再交给工作线程
        eff_name = self.effect
        param = dict(EFFECTS).get(eff_name)
        quality = "flac" if (eff_name == "原声" and self.lossless.get()) else "320"
        self.busy = True
        self.session = {"cancel": False}
        self.dl_btn.config(text="取消")
        self.pb["value"] = 0
        self.pct.config(text="0%")
        self.state_lb.config(text="准备中")
        threading.Thread(target=self._worker,
                         args=(info, outdir, eff_name, param, quality),
                         daemon=True).start()

    def _worker(self, info, outdir, eff_name, param, quality):
        # 注意：本函数跑在工作线程，禁止直接访问任何 Tk 控件或变量
        h = info["hash"]
        try:
            auth = core.refresh_auth()
            self.q.put(("log", "查询歌曲信息…"))
            d = core.song_detail(h, auth)
            title = d.get("audio_name") or h[:8]
            artist = d.get("author_name") or ""
            # 取音频要用分享链接里的 albumAudioId；详情返回的 audio_id 语义不同，会串到别的音源
            aid = int(info.get("album_audio_id") or 0) or int(d.get("audio_id") or 0)
            alb = int(info.get("album_id") or 0) or int(d.get("album_id") or 0)
            self.q.put(("detail", d))
            self.q.put(("log", "albumAudioId=%s / albumId=%s" % (aid, alb)))

            self.q.put(("log", "解析音源：%s%s" % (
                eff_name, "（无损 FLAC）" if quality == "flac" else "")))
            st = core.resolve(h, aid, alb, d, param, quality=quality)
            self.q.put(("log", "命中音源：%s / %dkbps" % (st["ext"], (st["bitrate"] or 0) // 1000)))

            base = "%s - %s" % (artist, title) if artist and artist not in title else title
            if eff_name != "原声":
                base += " [%s]" % eff_name
            base = re.sub(r'[\\/:*?"<>|\r\n\t]', "_", base).strip()[:110]

            if st["kind"] in ("vocal", "instrumental"):
                tmp_mkv = os.path.join(outdir, ".__tmp_%s.mkv" % h[:8])
                self.q.put(("stage", "下载人声分离文件"))
                _, tmp_mkv = core.download(st["url"], tmp_mkv, st["file_hash"],
                                           progress=lambda a, b: self.q.put(("prog", a, b)),
                                           session=self.session)
                want = "人声" if st["kind"] == "vocal" else "伴奏"
                self.q.put(("stage", "提取音轨：%s" % want))
                out = os.path.join(outdir, base + ".mp3")
                core.extract_track(tmp_mkv, want, out)
                try:
                    os.remove(tmp_mkv)
                except Exception:
                    pass
            else:
                out = os.path.join(outdir, base + "." + st["ext"])
                self.q.put(("stage", "下载 " + os.path.basename(out)))
                _, out = core.download(st["url"], out, st["file_hash"],
                                       progress=lambda a, b: self.q.put(("prog", a, b)),
                                       session=self.session)

            size = os.path.getsize(out) if os.path.exists(out) else 0
            self.q.put(("done", out, size))
        except Exception as e:
            self.q.put(("fail", str(e) or type(e).__name__))

    # ---------------- 事件循环 ----------------

    def _poll(self):
        try:
            while True:
                msg = self.q.get_nowait()
                try:
                    self._handle(msg)
                except Exception as e:
                    self._log("界面处理异常：%s" % e)
        except queue.Empty:
            pass
        except Exception:
            pass
        finally:
            self.root.after(80, self._poll)

    def _handle(self, msg):
        kind = msg[0]
        if kind == "detail":
            d = msg[1]
            self.detail = d
            name = d.get("audio_name") or ""
            artist = d.get("author_name") or ""
            head = (artist + " - ") if artist and artist not in name else ""
            self.info.config(text="%s%s\n时长 %s" % (head, name, fmt_dur(d.get("timelength"))), fg=TEXT)
            self.state_lb.config(text="已识别")
        elif kind == "detail_err":
            self.info.config(text="识别失败：%s" % msg[1], fg="#D9534F")
            self.state_lb.config(text="识别失败")
        elif kind == "log":
            self._log(msg[1])
        elif kind == "stage":
            self.state_lb.config(text=msg[1])
            self._log(msg[1])
        elif kind == "prog":
            got, total = msg[1], msg[2]
            if total:
                pct = int(got * 100 / total)
                self.pb["value"] = pct
                self.pct.config(text="%d%%  %.1f/%.1f MB" % (pct, got / 1048576, total / 1048576))
            else:
                self.pct.config(text="%.1f MB" % (got / 1048576))
        elif kind == "done":
            path, size = msg[1], msg[2]
            self.pb["value"] = 100
            self.pct.config(text="100%")
            self.state_lb.config(text="下载完成")
            self._log("完成：%s  (%.2f MB)" % (os.path.basename(path), size / 1048576))
            self._finish()
            if messagebox.askyesno("完成", "已保存到：\n%s\n\n是否打开所在文件夹？" % path):
                try:
                    os.startfile(os.path.dirname(path))
                except Exception:
                    pass
        elif kind == "fail":
            self.state_lb.config(text="失败")
            self._log("失败：%s" % msg[1])
            self._finish()
            messagebox.showerror("下载失败", msg[1])

    def _finish(self):
        self.busy = False
        self.dl_btn.config(text="开始下载")

    def _log(self, s):
        self.log_txt.config(state="normal")
        self.log_txt.insert("end", "%s  %s\n" % (time.strftime("%H:%M:%S"), s))
        self.log_txt.see("end")
        self.log_txt.config(state="disabled")


def resource_path(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


# ---------------- 免责声明 ----------------

DISCLAIMER_VERSION = 2

DISCLAIMER_BRIEF = """本项目仅供学习使用，请尊重版权，请勿利用此项目从事商业行为及非法用途！

使用本项目的过程中可能会产生版权数据。对于这些版权数据，本项目不拥有它们的所有权。为了避免侵权，使用者务必在 24 小时内清除使用本项目的过程中所产生的版权数据。

由于使用本项目产生的，包括由于本协议或由于使用或无法使用本项目而引起的任何性质的任何直接、间接、特殊、偶然或结果性损害（包括但不限于因商誉损失、停工、计算机故障或故障引起的损害赔偿，或任何及所有其他商业损害或损失）由使用者负责。

禁止在违反当地法律法规的情况下使用本项目。对于使用者在明知或不知当地法律法规不允许的情况下使用本项目所造成的任何违法违规行为，由使用者承担，本项目不承担由此造成的任何直接、间接、特殊、偶然或结果性责任。

音乐平台不易，请尊重版权，支持正版。

本项目仅用于对技术可行性的探索及研究，不接受任何商业（包括但不限于广告等）合作及捐赠。

如果官方音乐平台觉得本项目不妥，可联系本项目开发者更改或移除。"""


def config_path():
    base = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"),
                        "EchoMusicDownloader")
    try:
        os.makedirs(base, exist_ok=True)
    except Exception:
        pass
    return os.path.join(base, "config.json")


def load_config():
    try:
        with open(config_path(), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_config(cfg):
    try:
        with open(config_path(), "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=1)
    except Exception:
        pass


class DisclaimerWindow(tk.Tk):
    """独立窗口的免责声明确认框（不用 Toplevel，避免父窗口隐藏时被一并隐藏）"""

    def __init__(self):
        super().__init__()
        self.accepted = False
        self.remember = tk.BooleanVar(value=True)
        self.title("免责声明")
        self.configure(bg=BG)
        self.resizable(False, False)
        try:
            ico = resource_path("app.ico")
            if os.path.exists(ico):
                self.iconbitmap(ico)
        except Exception:
            pass

        wrap = tk.Frame(self, bg=BG)
        wrap.pack(fill="both", expand=True, padx=18, pady=14)

        tk.Label(wrap, text="使用前请阅读", bg=BG, fg=TEXT, font=FONT_T).pack(anchor="w")
        tk.Label(wrap, text="EchoMusic 下载器 · 仅供个人学习与技术研究", bg=BG, fg=SUB,
                 font=FONT_S).pack(anchor="w", pady=(2, 10))

        box = tk.Frame(wrap, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        box.pack(fill="both", expand=True)
        txt = tk.Text(box, height=13, wrap="word", bg=CARD, fg=TEXT, font=FONT,
                      relief="flat", padx=12, pady=10, spacing1=2, spacing3=4)
        sb = tk.Scrollbar(box, command=txt.yview, relief="flat", width=10)
        txt.config(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        txt.pack(side="left", fill="both", expand=True)
        txt.insert("1.0", DISCLAIMER_BRIEF)
        txt.config(state="disabled")

        link = tk.Label(wrap, text="查看完整条款（免责声明.txt）", bg=BG, fg=GREEN,
                        font=FONT_S, cursor="hand2")
        link.pack(anchor="w", pady=(8, 0))
        link.bind("<Button-1>", lambda _e: self._open_full())

        cb = tk.Checkbutton(wrap, text="我已阅读并同意，以后不再提示", variable=self.remember,
                            bg=BG, fg=TEXT, font=FONT_S, activebackground=BG,
                            selectcolor=BG, highlightthickness=0, bd=0, cursor="hand2")
        cb.pack(anchor="w", pady=(10, 8))

        row = tk.Frame(wrap, bg=BG)
        row.pack(fill="x")
        quit_lb = tk.Label(row, text="退出", bg=CARD, fg=TEXT, font=FONT_B, padx=22, pady=8,
                           cursor="hand2", highlightbackground=BORDER, highlightthickness=1)
        quit_lb.pack(side="right")
        quit_lb.bind("<Button-1>", lambda _e: self._on_quit())
        ok_lb = tk.Label(row, text="同意并继续", bg=GREEN, fg="#FFFFFF", font=FONT_B,
                         padx=22, pady=8, cursor="hand2")
        ok_lb.pack(side="right", padx=(0, 8))
        ok_lb.bind("<Button-1>", lambda _e: self._on_ok())
        ok_lb.bind("<Enter>", lambda _e: ok_lb.config(bg="#0FA57C"))
        ok_lb.bind("<Leave>", lambda _e: ok_lb.config(bg=GREEN))

        self.protocol("WM_DELETE_WINDOW", self._on_quit)
        self.update_idletasks()
        w, h = 580, 560
        x = max(0, (self.winfo_screenwidth() - w) // 2)
        y = max(0, (self.winfo_screenheight() - h) // 3)
        self.geometry("%dx%d+%d+%d" % (w, h, x, y))
        self.lift()
        self.focus_force()

    def _open_full(self):
        for p in (resource_path("免责声明.txt"),
                  os.path.join(core.APP_DIR, "免责声明.txt"),
                  os.path.join(core.APP_DIR, "EchoMusic下载", "免责声明.txt")):
            if os.path.exists(p):
                try:
                    os.startfile(p)
                    return
                except Exception:
                    break
        messagebox.showinfo("提示", "未找到完整条款文件", parent=self)

    def _on_ok(self):
        self.accepted = True
        self.destroy()

    def _on_quit(self):
        self.accepted = False
        self.destroy()


def main():
    cfg = load_config()
    if cfg.get("disclaimer_version") != DISCLAIMER_VERSION:
        dlg = DisclaimerWindow()
        dlg.mainloop()
        accepted = dlg.accepted
        remember = dlg.remember.get()
        if not accepted:
            return
        if remember:
            cfg["disclaimer_version"] = DISCLAIMER_VERSION
            save_config(cfg)

    root = tk.Tk()
    try:
        ico = resource_path("app.ico")
        if os.path.exists(ico):
            root.iconbitmap(ico)
    except Exception:
        pass
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
