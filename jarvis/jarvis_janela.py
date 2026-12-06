#!/usr/bin/env python3
"""
Janela do JARVIS no PC — visual no estilo do Claude/ChatGPT.

- Escreva e aperte Enter (Shift+Enter pula linha)
- 🎤 segure pra falar (o F9 continua funcionando)
- Chip "Voz" liga/desliga a fala, chip "Tela" escolhe quando ele olha a tela
- Tema claro/escuro segue o Windows (botão ☀/☾ troca)
- Mostra também o que você manda pelo app do celular
"""
import json
import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import font as tkfont

import jarvis as J

PASTA = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(PASTA, "jarvis_config.json")
ICO = os.path.join(PASTA, "jarvis.ico")
PNG = os.path.join(PASTA, "jarvis.png")
WIN = sys.platform == "win32"

# Paletas no estilo do app do Claude
TEMAS = {
    "escuro": dict(bg="#262624", painel="#30302E", bolha="#141413", borda="#3E3E38",
                   texto="#FAF9F5", fraco="#A6A39A", chip="#30302E", chip_on="#3B3B36",
                   botao="#FAF9F5", botao_txt="#262624", hover="#3A3A36", erro="#E5715E",
                   ok="#7DBE8A", gravando="#E5484D"),
    "claro": dict(bg="#FAF9F5", painel="#FFFFFF", bolha="#F0EEE6", borda="#E3E0D5",
                  texto="#141413", fraco="#73726C", chip="#FFFFFF", chip_on="#F0EEE6",
                  botao="#141413", botao_txt="#FAF9F5", hover="#EDEBE3", erro="#C4452D",
                  ok="#3F8F55", gravando="#D93C3C"),
}


# ---------------------------------------------------------------- utilidades
def carregar_config():
    try:
        with open(CONFIG, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def salvar_config(cfg):
    try:
        with open(CONFIG, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
    except Exception:
        pass


def tema_do_windows():
    if not WIN:
        return "escuro"
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                           r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
        claro, _ = winreg.QueryValueEx(k, "AppsUseLightTheme")
        return "claro" if claro else "escuro"
    except Exception:
        return "escuro"


def gerar_logo():
    """Mesma logo do app do celular: círculo escuro com anel e núcleo ciano."""
    from PIL import Image, ImageDraw
    if os.path.exists(PNG) and os.path.exists(ICO):
        return
    S = 1024
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = S / 2
    u = S / 24  # o desenho original é 24x24

    def circ(r, cor):
        d.ellipse((c - r * u, c - r * u, c + r * u, c + r * u), fill=cor)

    circ(12, "#0B1220")
    circ(8, "#27D3F5")
    circ(6, "#0B1220")
    circ(3.5, "#8BEFFF")
    img = img.resize((256, 256), Image.LANCZOS)
    img.save(PNG)
    img.save(ICO, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])


def criar_atalho():
    """Cria o atalho 'Jarvis' com a logo na Área de Trabalho (uma vez)."""
    if not WIN:
        return
    cfg = carregar_config()
    if cfg.get("atalho_criado"):
        return
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    if not os.path.exists(pyw):
        pyw = sys.executable
    script = os.path.join(PASTA, "jarvis_janela.py")
    ps = (
        "$d=[Environment]::GetFolderPath('Desktop');"
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'Jarvis.lnk'));"
        f"$s.TargetPath='{pyw}';$s.Arguments='\"{script}\"';"
        f"$s.WorkingDirectory='{PASTA}';$s.IconLocation='{ICO}';"
        "$s.Description='JARVIS';$s.Save()"
    )
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                       creationflags=0x08000000, timeout=20)
        cfg = carregar_config()
        cfg["atalho_criado"] = True
        salvar_config(cfg)
    except Exception:
        pass


def preparar_windows():
    if not WIN:
        return
    import ctypes
    try:  # ícone próprio na barra de tarefas (em vez do ícone do Python)
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Noname.Jarvis")
    except Exception:
        pass
    try:  # texto nítido em telas com zoom
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass


def barra_de_titulo_escura(root, escura):
    if not WIN:
        return
    try:
        import ctypes
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        v = ctypes.c_int(1 if escura else 0)
        for attr in (20, 19):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))
    except Exception:
        pass


def retangulo_redondo(cv, x1, y1, x2, y2, r, **kw):
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return cv.create_polygon(pts, smooth=True, splinesteps=24, **kw)


class Redondo(tk.Canvas):
    """Caixa com cantos arredondados. modo='fit' ajusta ao conteúdo, 'fill' ocupa a largura."""

    def __init__(self, pai, fundo, cor, raio=18, pad=(14, 10), borda=None, modo="fit"):
        super().__init__(pai, bg=fundo, highlightthickness=0, bd=0)
        self.cor, self.raio, self.pad, self.borda, self.modo = cor, raio, pad, borda, modo
        self.dentro = tk.Frame(self, bg=cor)
        self._win = self.create_window(pad[0], pad[1], anchor="nw", window=self.dentro)
        self.dentro.bind("<Configure>", self._ajustar)
        self.bind("<Configure>", self._redesenhar)

    def _ajustar(self, _e=None):
        w = self.dentro.winfo_reqwidth() + 2 * self.pad[0]
        h = self.dentro.winfo_reqheight() + 2 * self.pad[1]
        if self.modo == "fit":
            self.configure(width=w, height=h)
        else:
            self.configure(height=h)
        self._redesenhar()

    def _redesenhar(self, _e=None):
        w, h = self.winfo_width(), self.winfo_height()
        if self.modo == "fill" and w > 2 * self.pad[0]:
            self.itemconfigure(self._win, width=w - 2 * self.pad[0])
        self.delete("fundo")
        retangulo_redondo(self, 1, 1, w - 1, h - 1, self.raio, fill=self.cor,
                          outline=self.borda or self.cor, width=1, tags="fundo")
        self.tag_lower("fundo")


class BotaoRedondo(tk.Canvas):
    def __init__(self, pai, fundo, cor, cor_txt, texto, tam=34, fonte=None, hover=None):
        super().__init__(pai, width=tam, height=tam, bg=fundo, highlightthickness=0, bd=0, cursor="hand2")
        self.cor, self.cor_txt, self.hover_cor, self.tam = cor, cor_txt, hover or cor, tam
        self.circ = self.create_oval(1, 1, tam - 1, tam - 1, fill=cor, outline=cor)
        self.txt = self.create_text(tam / 2, tam / 2, text=texto, fill=cor_txt, font=fonte)
        self.bind("<Enter>", lambda e: self.itemconfigure(self.circ, fill=self.hover_cor, outline=self.hover_cor))
        self.bind("<Leave>", lambda e: self.pintar(self.cor))

    def pintar(self, cor, cor_txt=None):
        self.cor = cor
        self.itemconfigure(self.circ, fill=cor, outline=cor)
        if cor_txt:
            self.itemconfigure(self.txt, fill=cor_txt)


# ---------------------------------------------------------------- janela
class Janela:
    LARGURA_MAX = 760

    def __init__(self, root):
        self.root = root
        self.fila = queue.Queue()
        self.cfg = carregar_config()
        J.FALAR = self.cfg.get("falar", True)
        J.TELA = self.cfg.get("tela_modo", "auto")
        self.tema_nome = self.cfg.get("tema") or tema_do_windows()
        J.carregar_conversa()
        self.mensagens = [(r.get("quem"), r.get("texto", ""), r.get("origem")) for r in J.registro]
        self.rotulos = []         # labels que precisam de wraplength
        self.atual = None         # label da resposta sendo escrita
        self.atual_txt = ""
        self.gravando = False
        self.status_txt = "iniciando..."
        self.info_txt = ""
        self.inicial = None

        root.title("Jarvis")
        root.geometry("820x760")
        root.minsize(460, 520)
        try:
            gerar_logo()
            if WIN:
                root.iconbitmap(default=ICO)
            from PIL import Image, ImageTk
            base = Image.open(PNG)
            self.logo_peq = ImageTk.PhotoImage(base.resize((26, 26), Image.LANCZOS))
            self.logo_avatar = ImageTk.PhotoImage(base.resize((24, 24), Image.LANCZOS))
            self.logo_grande = ImageTk.PhotoImage(base.resize((64, 64), Image.LANCZOS))
            self._icone = ImageTk.PhotoImage(base.resize((64, 64), Image.LANCZOS))
            root.iconphoto(True, self._icone)
        except Exception:
            self.logo_peq = self.logo_avatar = self.logo_grande = None

        familia = "Segoe UI" if WIN else tkfont.nametofont("TkDefaultFont").actual()["family"]
        emoji = "Segoe UI Emoji" if WIN else familia
        self.f_titulo = tkfont.Font(family=familia, size=13, weight="bold")
        self.f_txt = tkfont.Font(family=familia, size=11)
        self.f_peq = tkfont.Font(family=familia, size=9)
        self.f_saud = tkfont.Font(family="Georgia", size=22)
        self.f_icone = tkfont.Font(family=emoji, size=12)
        self.f_seta = tkfont.Font(family=familia, size=13, weight="bold")

        root.bind("<Escape>", lambda e: J.parar_fala())
        self.montar()
        root.after(50, self._processar_fila)

    # ------------------------------------------------ montagem
    def montar(self):
        T = self.T = TEMAS[self.tema_nome]
        for w in self.root.winfo_children():
            w.destroy()
        self.rotulos.clear()
        self.atual = None
        self.inicial = None
        self.root.configure(bg=T["bg"])
        self.root.update_idletasks()
        barra_de_titulo_escura(self.root, self.tema_nome == "escuro")

        self._topo()
        self._compositor()
        self._area_chat()

        if not self.mensagens:
            self._tela_inicial()
        for quem, texto, origem in self.mensagens:
            self._desenhar(quem, texto, origem)
        self._status(self.status_txt)
        if self.mensagens:
            self.root.after(150, self._no_fim)

    def _topo(self):
        T = self.T
        topo = tk.Frame(self.root, bg=T["bg"])
        topo.pack(fill="x", padx=18, pady=(12, 0))
        if self.logo_peq:
            tk.Label(topo, image=self.logo_peq, bg=T["bg"]).pack(side="left")
        tk.Label(topo, text="Jarvis", font=self.f_titulo, fg=T["texto"], bg=T["bg"]).pack(side="left", padx=(8, 0))

        self.lbl_status = tk.Label(topo, text="", font=self.f_peq, fg=T["fraco"], bg=T["bg"])
        self.lbl_status.pack(side="left", padx=12)

        self._botao_topo(topo, "☾" if self.tema_nome == "claro" else "☀", self.trocar_tema)
        self._botao_topo(topo, "＋  Nova conversa", self.limpar)

        self.lbl_info = tk.Label(self.root, text=self.info_txt, font=self.f_peq,
                                 fg=T["fraco"], bg=T["bg"], anchor="w")
        self.lbl_info.pack(fill="x", padx=20, pady=(2, 0))

    def _botao_topo(self, pai, texto, cmd):
        T = self.T
        b = tk.Label(pai, text=texto, font=self.f_peq, fg=T["texto"], bg=T["bg"], padx=10, pady=5, cursor="hand2")
        b.pack(side="right", padx=2)
        b.bind("<Button-1>", lambda e: cmd())
        b.bind("<Enter>", lambda e: b.configure(bg=T["hover"]))
        b.bind("<Leave>", lambda e: b.configure(bg=T["bg"]))

    def _area_chat(self):
        T = self.T
        self.cv = tk.Canvas(self.root, bg=T["bg"], highlightthickness=0, bd=0)
        self.cv.pack(fill="both", expand=True)
        self.coluna = tk.Frame(self.cv, bg=T["bg"])
        self._col_win = self.cv.create_window(0, 0, anchor="n", window=self.coluna)
        self.coluna.bind("<Configure>", lambda e: self._regiao())
        self.cv.bind("<Configure>", self._redimensionar)
        self.root.bind_all("<MouseWheel>", self._rolar)
        self.root.bind_all("<Button-4>", lambda e: self.cv.yview_scroll(-3, "units"))
        self.root.bind_all("<Button-5>", lambda e: self.cv.yview_scroll(3, "units"))

    def _regiao(self):
        caixa = self.cv.bbox("all") or (0, 0, 0, 0)
        self.cv.configure(scrollregion=(0, 0, self.cv.winfo_width(), max(caixa[3], self.cv.winfo_height())))

    def _largura_coluna(self):
        return max(300, min(self.LARGURA_MAX, self.cv.winfo_width() - 48))

    def _redimensionar(self, e):
        larg = self._largura_coluna()
        self.cv.coords(self._col_win, e.width / 2, 0)
        self.cv.itemconfigure(self._col_win, width=larg)
        self._regiao()
        for lbl, fator in self.rotulos:
            try:
                lbl.configure(wraplength=int(larg * fator))
            except tk.TclError:
                pass

    def _rolar(self, e):
        if str(e.widget).startswith(str(self.ent)):
            return
        self.cv.yview_scroll(int(-e.delta / 40), "units")

    def _no_fim(self):
        self.root.update_idletasks()
        self.cv.yview_moveto(1.0)

    def _tela_inicial(self):
        T = self.T
        self.inicial = tk.Frame(self.coluna, bg=T["bg"])
        self.inicial.pack(fill="x", pady=(110, 0))
        if self.logo_grande:
            tk.Label(self.inicial, image=self.logo_grande, bg=T["bg"]).pack()
        h = time.localtime().tm_hour
        saud = "Bom dia" if 5 <= h < 12 else "Boa tarde" if 12 <= h < 18 else "Boa noite"
        tk.Label(self.inicial, text=f"{saud}, {J.NOME}", font=self.f_saud, fg=T["texto"],
                 bg=T["bg"]).pack(pady=(14, 4))
        tk.Label(self.inicial, text="Pergunte qualquer coisa, peça pra pesquisar ou pra olhar sua tela.",
                 font=self.f_txt, fg=T["fraco"], bg=T["bg"]).pack()

    def _compositor(self):
        T = self.T
        base = tk.Frame(self.root, bg=T["bg"])
        base.pack(side="bottom", fill="x", pady=(6, 4))
        tk.Label(base, text="O Jarvis pode errar. Confira informações importantes.", font=self.f_peq,
                 fg=T["fraco"], bg=T["bg"]).pack(side="bottom", pady=(4, 6))

        holder = tk.Frame(base, bg=T["bg"])
        holder.pack(side="bottom", fill="x")
        self.caixa = Redondo(holder, T["bg"], T["painel"], raio=22, pad=(16, 12), borda=T["borda"], modo="fill")
        self.caixa.pack(padx=24, fill="x")
        holder.bind("<Configure>", self._centralizar_caixa)
        d = self.caixa.dentro

        self.ent = tk.Text(d, height=1, wrap="word", bd=0, bg=T["painel"], fg=T["texto"],
                           insertbackground=T["texto"], font=self.f_txt, highlightthickness=0,
                           relief="flat", padx=2, pady=4)
        self.ent.pack(fill="x")
        self._tem_placeholder = False
        self._placeholder(True)
        self.ent.bind("<FocusIn>", lambda e: self._placeholder(False))
        self.ent.bind("<FocusOut>", lambda e: self._placeholder(True))
        self.ent.bind("<Return>", self._enter)
        self.ent.bind("<KeyRelease>", lambda e: self._altura_texto())

        linha = tk.Frame(d, bg=T["painel"])
        linha.pack(fill="x", pady=(8, 0))
        self.chip_voz = self._chip(linha, self.alternar_voz)
        self.chip_tela = self._chip(linha, self.alternar_tela)
        self._atualizar_chips()

        self.btn_enviar = BotaoRedondo(linha, T["painel"], T["botao"], T["botao_txt"], "↑", 34, self.f_seta)
        self.btn_enviar.pack(side="right")
        self.btn_enviar.bind("<Button-1>", lambda e: self.enviar())

        self.btn_mic = BotaoRedondo(linha, T["painel"], T["painel"], T["texto"], "🎤", 34, self.f_icone,
                                    hover=T["hover"])
        self.btn_mic.pack(side="right", padx=6)
        self.btn_mic.bind("<ButtonPress-1>", self.mic_apertou)
        self.btn_mic.bind("<ButtonRelease-1>", self.mic_soltou)

    def _centralizar_caixa(self, e):
        larg = max(300, min(self.LARGURA_MAX, e.width - 48))
        lado = max(24, (e.width - larg) // 2)
        self.caixa.pack_configure(padx=lado)

    def _chip(self, pai, cmd):
        T = self.T
        r = Redondo(pai, T["painel"], T["chip"], raio=15, pad=(10, 4), borda=T["borda"])
        r.pack(side="left", padx=(0, 6))
        lbl = tk.Label(r.dentro, text="", font=self.f_peq, bg=T["chip"], fg=T["texto"], cursor="hand2")
        lbl.pack()
        for w in (r, lbl):
            w.bind("<Button-1>", lambda e: cmd())
        r.lbl = lbl
        return r

    def _pintar_chip(self, chip, texto, ligado):
        T = self.T
        cor = T["chip_on"] if ligado else T["chip"]
        chip.cor = cor
        chip.dentro.configure(bg=cor)
        chip.lbl.configure(text=texto, bg=cor, fg=T["texto"] if ligado else T["fraco"])
        chip._ajustar()

    def _atualizar_chips(self):
        self._pintar_chip(self.chip_voz, "🔊  Voz ligada" if J.FALAR else "🔇  Voz desligada", J.FALAR)
        nomes = {"auto": "👁  Tela: automático", "sempre": "👁  Tela: sempre", "nunca": "👁  Tela: nunca"}
        self._pintar_chip(self.chip_tela, nomes.get(J.TELA, nomes["auto"]), J.TELA != "nunca")

    # ------------------------------------------------ caixa de texto
    def _placeholder(self, mostrar):
        T = self.T
        if mostrar:
            if not self._tem_placeholder and not self.ent.get("1.0", "end").strip():
                self.ent.insert("1.0", "Fale com o Jarvis...")
                self.ent.configure(fg=T["fraco"])
                self._tem_placeholder = True
        elif self._tem_placeholder:
            self.ent.delete("1.0", "end")
            self.ent.configure(fg=T["texto"])
            self._tem_placeholder = False

    def _texto(self):
        if self._tem_placeholder:
            return ""
        return self.ent.get("1.0", "end").strip()

    def _altura_texto(self):
        linhas = int(self.ent.index("end-1c").split(".")[0])
        self.ent.configure(height=max(1, min(6, linhas)))

    def _enter(self, e):
        if e.state & 0x0001:  # Shift+Enter = nova linha
            self.root.after(1, self._altura_texto)
            return None
        self.enviar()
        return "break"

    # ------------------------------------------------ mensagens
    def _desenhar(self, quem, texto, origem=None):
        T = self.T
        if self.inicial is not None:
            self.inicial.destroy()
            self.inicial = None
        larg = self._largura_coluna()
        if quem == "voce":
            linha = tk.Frame(self.coluna, bg=T["bg"])
            linha.pack(fill="x", pady=(14, 2))
            if origem and origem not in ("janela", "pc"):
                tk.Label(linha, text={"celular": "📱 pelo celular", "voz": "🎤 por voz"}.get(origem, origem),
                         font=self.f_peq, fg=T["fraco"], bg=T["bg"]).pack(anchor="e", padx=4)
            b = Redondo(linha, T["bg"], T["bolha"], raio=18, pad=(16, 10))
            b.pack(anchor="e")
            lbl = tk.Label(b.dentro, text=texto, font=self.f_txt, fg=T["texto"], bg=T["bolha"],
                           justify="left", wraplength=int(larg * 0.72))
            lbl.pack()
            self.rotulos.append((lbl, 0.72))
            return lbl
        if quem == "erro":
            lbl = tk.Label(self.coluna, text="⚠  " + texto, font=self.f_peq, fg=T["erro"], bg=T["bg"],
                           justify="left", wraplength=larg, anchor="w")
            lbl.pack(fill="x", pady=(10, 0))
            self.rotulos.append((lbl, 1.0))
            return lbl
        # jarvis
        linha = tk.Frame(self.coluna, bg=T["bg"])
        linha.pack(fill="x", pady=(16, 2))
        if self.logo_avatar:
            tk.Label(linha, image=self.logo_avatar, bg=T["bg"]).pack(side="left", anchor="n", pady=2)
        lbl = tk.Label(linha, text=texto, font=self.f_txt, fg=T["texto"], bg=T["bg"],
                       justify="left", anchor="w", wraplength=int(larg * 0.92))
        lbl.pack(side="left", fill="x", padx=(12, 0))
        self.rotulos.append((lbl, 0.92))
        return lbl

    def adicionar(self, quem, texto, origem=None):
        self.mensagens.append((quem, texto, origem))
        lbl = self._desenhar(quem, texto, origem)
        self._no_fim()
        return lbl

    def _status(self, texto):
        self.status_txt = texto
        T = self.T
        cor = T["ok"] if texto.startswith("pronto") else T["gravando"] if texto.startswith("ouvindo") else T["fraco"]
        self.lbl_status.configure(text="●  " + texto, fg=cor)

    # ------------------------------------------------ ações
    def trocar_tema(self):
        self.tema_nome = "claro" if self.tema_nome == "escuro" else "escuro"
        self.cfg["tema"] = self.tema_nome
        salvar_config(self.cfg)
        self.montar()

    def alternar_voz(self):
        J.FALAR = not J.FALAR
        if not J.FALAR:
            J.parar_fala()
        self.cfg["falar"] = J.FALAR
        salvar_config(self.cfg)
        self._atualizar_chips()

    def alternar_tela(self):
        ordem = ["auto", "sempre", "nunca"]
        J.TELA = ordem[(ordem.index(J.TELA) + 1) % 3] if J.TELA in ordem else "auto"
        self.cfg["tela_modo"] = J.TELA
        salvar_config(self.cfg)
        self._atualizar_chips()

    def limpar(self):
        if J.trava.locked():
            return
        J.nova_conversa()
        self.mensagens.clear()
        self.montar()

    def enviar(self):
        texto = self._texto()
        if not texto:
            return
        if J.trava.locked():
            self._status("ainda respondendo...")
            return
        self.ent.delete("1.0", "end")
        self._altura_texto()
        J.parar_fala()
        self.adicionar("voce", texto)
        threading.Thread(target=J.atender, args=(texto, "pc"), daemon=True).start()

    def mic_apertou(self, _e=None):
        if J.whisper_model is None:
            self._status("o microfone ainda está carregando...")
            return
        if self.gravando or J.trava.locked():
            return
        J.parar_fala()
        self.gravando = True
        self.btn_mic.pintar(self.T["gravando"], "#FFFFFF")
        self._status("ouvindo... solte pra enviar")

        def trabalho():
            audio = J.gravar(lambda: self.gravando)
            J.processar_audio(audio)

        threading.Thread(target=trabalho, daemon=True).start()

    def mic_soltou(self, _e=None):
        if self.gravando:
            self.gravando = False
            self.btn_mic.pintar(self.T["painel"], self.T["texto"])

    # ------------------------------------------------ eventos (outras threads)
    def receber_evento(self, tipo, **dados):
        self.fila.put((tipo, dados))

    def _processar_fila(self):
        try:
            while True:
                tipo, d = self.fila.get_nowait()
                if tipo == "inicio":
                    self.atual_txt = ""
                    self.atual = self.adicionar("jarvis", "pensando…")
                    self.atual.configure(fg=self.T["fraco"])
                elif tipo == "token":
                    if self.atual is not None:
                        self.atual_txt += d["texto"]
                        self.atual.configure(text=self.atual_txt.replace("**", "").lstrip(), fg=self.T["texto"])
                        self._no_fim()
                elif tipo == "fim":
                    texto = d["texto"] or "(sem resposta)"
                    if self.atual is not None:
                        self.atual.configure(text=texto, fg=self.T["texto"])
                    for i in range(len(self.mensagens) - 1, -1, -1):
                        if self.mensagens[i][0] == "jarvis":
                            self.mensagens[i] = ("jarvis", texto, None)
                            break
                    self.atual = None
                    self._status("pronto")
                elif tipo == "usuario":
                    if d.get("origem") != "janela":
                        self.adicionar("voce", d["texto"], d.get("origem"))
                elif tipo == "erro":
                    self.adicionar("erro", d["texto"])
                    self._status("erro")
                elif tipo == "status":
                    t = d["texto"]
                    if self.atual is not None and not self.atual_txt and t.startswith(("pesquisando", "lendo", "olhando")):
                        self.atual.configure(text=t + "…", fg=self.T["fraco"])
                    self._status("ouvindo... (F9)" if t == "ouvindo" else t)
                elif tipo == "info":
                    self.info_txt = d["texto"]
                    self.lbl_info.configure(text=d["texto"])
                elif tipo == "nova":
                    self.mensagens.clear()
                    self.montar()
                elif tipo == "msg":
                    self.adicionar("jarvis", d["texto"])
        except queue.Empty:
            pass
        self.root.after(40, self._processar_fila)


# ---------------------------------------------------------------- inicialização
def ollama_rodando():
    try:
        J.checar_ollama()
        return True
    except SystemExit:
        return False


def iniciar_sistemas(jan):
    ev = jan.receber_evento
    if not ollama_rodando():
        ev("status", texto="abrindo o Ollama...")
        try:
            subprocess.Popen(["ollama", "serve"], creationflags=0x08000000 if WIN else 0,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except Exception:
            pass
        for _ in range(15):
            time.sleep(1)
            if ollama_rodando():
                break
        else:
            ev("erro", texto=f"Não consegui falar com o Ollama ou o modelo {J.MODELO} não está baixado. "
                             "Abra o Ollama e reinicie o Jarvis.")
            ev("status", texto="sem cérebro")
            return

    ev("status", texto="carregando o microfone...")
    try:
        J.carregar_whisper()
    except Exception as e:
        ev("erro", texto=f"Não carreguei o reconhecimento de voz: {e}")

    chave = J.chave_do_app()
    try:
        J.iniciar_servidor(chave)
        ev("info", texto=f"📱  App do celular: {J.meu_ip()}:{J.PORTA_APP}   ·   chave {chave}")
    except Exception as e:
        ev("info", texto=f"📱  O app do celular não vai conectar ({e}). Feche outro Jarvis aberto.")

    threading.Thread(target=J.ouvir_tecla, daemon=True).start()

    ev("status", texto="aquecendo...")
    try:
        import urllib.request
        urllib.request.urlopen(urllib.request.Request(
            f"{J.OLLAMA}/api/generate",
            data=json.dumps({"model": J.MODELO, "prompt": "", "keep_alive": "30m"}).encode(),
            headers={"Content-Type": "application/json"}), timeout=180).read()
    except Exception:
        pass
    ev("status", texto="pronto")
    criar_atalho()


def main():
    preparar_windows()
    root = tk.Tk()
    jan = Janela(root)
    J.evento = jan.receber_evento
    threading.Thread(target=iniciar_sistemas, args=(jan,), daemon=True).start()
    root.mainloop()
    os._exit(0)


if __name__ == "__main__":
    main()
