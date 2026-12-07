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
import re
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
                   ok="#7DBE8A", gravando="#E5484D", lateral="#1F1E1D", lateral_sel="#2E2D2A"),
    "claro": dict(bg="#FAF9F5", painel="#FFFFFF", bolha="#F0EEE6", borda="#E3E0D5",
                  texto="#141413", fraco="#73726C", chip="#FFFFFF", chip_on="#F0EEE6",
                  botao="#141413", botao_txt="#FAF9F5", hover="#EDEBE3", erro="#C4452D",
                  ok="#3F8F55", gravando="#D93C3C", lateral="#F3F1EA", lateral_sel="#E8E5DB"),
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


def _fonte_pil(tam):
    from PIL import ImageFont
    for nome in ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(nome, tam)
        except Exception:
            pass
    return ImageFont.load_default()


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


class BotaoIcone(tk.Canvas):
    """Botãozinho de ícone igual ao do Claude (copiar, editar): cinza, fundo aparece ao passar o mouse."""

    def __init__(self, pai, fundo, cor, hover_bg, icone, acao, tam=28, dica=None):
        super().__init__(pai, width=tam, height=tam, bg=fundo, highlightthickness=0, bd=0, cursor="hand2")
        self.fundo, self.cor, self.hover_bg, self.tam, self.acao = fundo, cor, hover_bg, tam, acao
        self.icone = icone
        self._desenhar(False)
        self.bind("<Enter>", lambda e: self._desenhar(True))
        self.bind("<Leave>", lambda e: self._desenhar(False))
        self.bind("<Button-1>", lambda e: self.acao())

    def trocar(self, icone, voltar_ms=None):
        antigo = self.icone
        self.icone = icone
        self._desenhar(False)
        if voltar_ms:
            self.after(voltar_ms, lambda: self.winfo_exists() and self.trocar(antigo))

    def _desenhar(self, hover):
        self.delete("all")
        t, c = self.tam, self.cor
        if hover:
            retangulo_redondo(self, 1, 1, t - 1, t - 1, 7, fill=self.hover_bg, outline=self.hover_bg)
        m = t / 2
        if self.icone == "copiar":
            retangulo_redondo(self, m - 3, m - 6, m + 6, m + 3, 3, fill="", outline=c, width=1.4)
            retangulo_redondo(self, m - 6, m - 3, m + 3, m + 6, 3, fill=self.hover_bg if hover else self.fundo,
                              outline=c, width=1.4)
        elif self.icone == "ok":
            self.create_line(m - 5, m, m - 1.5, m + 4, m + 5.5, m - 4, fill=c, width=1.8, capstyle="round",
                             joinstyle="round")
        elif self.icone == "editar":       # lápis inclinado
            import math
            dx, dy = math.cos(-math.pi / 4), math.sin(-math.pi / 4)     # direção do lápis
            nx, ny = -dy, dx                                            # largura
            tx, ty = m - 5, m + 5                                       # ponta
            w, cone, corpo = 2.3, 3.5, 14.5
            def p(a, b):
                return (tx + dx * a + nx * b, ty + dy * a + ny * b)
            pts = [p(0, 0), p(cone, w), p(corpo, w), p(corpo, -w), p(cone, -w)]
            self.create_polygon([v for q in pts for v in q], fill="", outline=c, width=1.4, joinstyle="round")
            self.create_line(*p(corpo - 2.6, w), *p(corpo - 2.6, -w), fill=c, width=1.2)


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
    LARGURA_LATERAL = 250

    def __init__(self, root):
        self.root = root
        self.fila = queue.Queue()
        self.cfg = carregar_config()
        J.FALAR = self.cfg.get("falar", True)
        J.TELA = self.cfg.get("tela_modo", "auto")
        J.MAIS18 = bool(self.cfg.get("mais18", False))
        J.VOZ = self.cfg.get("voz", J.VOZ_PADRAO)
        self.tema_nome = self.cfg.get("tema") or tema_do_windows()
        self.rotulos = []
        self.atual = None
        self.atual_txt = ""
        self.gravando = False
        self.status_txt = "iniciando..."
        self.info_txt = ""
        self.inicial = None
        self.cv = None
        self.ent = None
        self.respondendo_ctx = None
        J.carregar_dados()
        J.carregar_whats()
        self.view = ("chat", J.conversa_recente("geral"))

        root.title("Jarvis")
        root.geometry("1100x760")
        root.minsize(720, 520)
        try:
            gerar_logo()
            if WIN:
                root.iconbitmap(default=ICO)
            from PIL import Image, ImageTk
            base = Image.open(PNG)
            self.logo_peq = ImageTk.PhotoImage(base.resize((24, 24), Image.LANCZOS))
            self.logo_avatar = ImageTk.PhotoImage(base.resize((24, 24), Image.LANCZOS))
            self.logo_grande = ImageTk.PhotoImage(base.resize((64, 64), Image.LANCZOS))
            self._icone = ImageTk.PhotoImage(base.resize((64, 64), Image.LANCZOS))
            root.iconphoto(True, self._icone)
        except Exception:
            self.logo_peq = self.logo_avatar = self.logo_grande = None

        familia = "Segoe UI" if WIN else tkfont.nametofont("TkDefaultFont").actual()["family"]
        emoji = "Segoe UI Emoji" if WIN else familia
        self.familia = familia
        self.f_titulo = tkfont.Font(family=familia, size=13, weight="bold")
        self.f_h1 = tkfont.Font(family="Georgia", size=20)
        self.f_txt = tkfont.Font(family=familia, size=11)
        self.f_txt_b = tkfont.Font(family=familia, size=11, weight="bold")
        self.f_peq = tkfont.Font(family=familia, size=9)
        self.f_saud = tkfont.Font(family="Georgia", size=22)
        self.f_icone = tkfont.Font(family=emoji, size=12)
        self.f_seta = tkfont.Font(family=familia, size=13, weight="bold")

        root.bind("<Escape>", lambda e: J.parar_fala())
        root.bind_all("<MouseWheel>", self._rolar)
        root.bind_all("<Button-4>", lambda e: self._rolar(e, -1))
        root.bind_all("<Button-5>", lambda e: self._rolar(e, 1))
        self.montar()
        root.after(50, self._processar_fila)

    # ================================================= montagem geral
    CACHEAVEIS = ("projetos", "projeto", "whats")

    def montar(self, completo=False, usar_cache=False):
        """Mostra a tela atual.
        - completo=True: redesenha tudo (troca de tema).
        - usar_cache=True: se essa página já foi aberta, só traz ela pra frente (instantâneo).
        - senão: reconstrói a página atual (depois de editar algo).
        A página nova é montada escondida e aparece POR CIMA da antiga já pronta: não duplica nem pisca."""
        T = self.T = TEMAS[self.tema_nome]
        if self.root.winfo_width() <= 1:
            self.root.update_idletasks()
        self._larg_estimada = max(300, min(self.LARGURA_MAX,
                                           self.root.winfo_width() - self.LARGURA_LATERAL - 48))
        if not hasattr(self, "_paginas"):
            self._paginas = {}
        if completo or getattr(self, "lateral", None) is None or not self.lateral.winfo_exists():
            for w in self.root.winfo_children():
                if not isinstance(w, tk.Toplevel):
                    w.destroy()
            self._paginas = {}
            self._pagina_atual = None
            self._cache_img = {}
            self.root.configure(bg=T["bg"])
            barra_de_titulo_escura(self.root, self.tema_nome == "escuro")
            self.lateral = tk.Frame(self.root, bg=T["lateral"], width=self.LARGURA_LATERAL)
            self.lateral.pack(side="left", fill="y")
            self.lateral.pack_propagate(False)
            self._montar_lateral()
        else:
            self._atualizar_lateral()

        tipo = self.view[0]
        if tipo == "chat" and self.view[1] not in J.conversas:
            self.view = ("chat", J.conversa_recente("geral"))
        J.CTX_VOZ = self.view[1] if tipo == "chat" else "geral"
        chave = tuple(self.view)
        pag = self._paginas.get(chave) if usar_cache else None
        if pag is not None and not pag["frame"].winfo_exists():
            pag = None
        if pag is None:
            velho = self._paginas.pop(chave, None)
            pag = self._construir_pagina()
            if tipo in self.CACHEAVEIS:
                self._paginas[chave] = pag
            if velho is not None and velho is not self._pagina_atual:
                velho["frame"].destroy()

        # mostra por cima e só então esconde/apaga a anterior
        anterior = getattr(self, "_pagina_atual", None)
        pag["frame"].place(x=self.LARGURA_LATERAL, y=0, relheight=1, relwidth=1, width=-self.LARGURA_LATERAL)
        pag["frame"].lift()
        self._pagina_atual = pag
        self.principal, self.cv, self.rotulos = pag["frame"], pag["cv"], pag["rotulos"]
        self._fotos = pag["fotos"]
        self.ent = pag.get("ent")
        if tipo != "chat":
            self.atual = None
        if anterior is not None and anterior is not pag:
            if anterior in self._paginas.values():
                self.root.after_idle(lambda f=anterior["frame"]: f.winfo_exists() and f is not self.principal
                                     and f.place_forget())
            else:
                self.root.after_idle(anterior["frame"].destroy)
        self._status(self.status_txt)

    def _construir_pagina(self):
        """Monta a página da view atual num frame novo (ainda não visível)."""
        T = self.T
        self.rotulos = []
        self._fotos = []
        self._imagens_pendentes = []
        self.inicial = None
        self.cv = None
        self.ent = None
        self.principal = tk.Frame(self.root, bg=T["bg"])
        tipo = self.view[0]
        if tipo == "chat":
            self.atual = None
            self._montar_chat(self.view[1])
        elif tipo == "projetos":
            self._montar_projetos()
        elif tipo == "projeto":
            self._montar_projeto(self.view[1], self.view[2] if len(self.view) > 2 else None)
        elif tipo == "whats":
            self._montar_whats()
        if self._imagens_pendentes:
            self.root.after(15, self._carregar_imagens)
        self._construido_em = time.time()
        return {"frame": self.principal, "cv": self.cv, "rotulos": self.rotulos, "fotos": self._fotos, "ent": self.ent}

    def _invalidar(self, *tipos):
        """Esquece as páginas guardadas desses tipos (porque os dados mudaram)."""
        for k in [k for k in self._paginas if k[0] in tipos]:
            pag = self._paginas.pop(k)
            if pag is not self._pagina_atual:
                pag["frame"].destroy()

    def ir(self, *view):
        if view[0] == "projeto" and len(view) == 2:      # abre na primeira parte
            p = J.achar_projeto(view[1])
            if p and p["partes"]:
                view = ("projeto", view[1], p["partes"][0]["id"])
        if tuple(view) == tuple(self.view) and getattr(self, "_pagina_atual", None) is not None:
            return
        self.view = tuple(view)
        self.montar(usar_cache=True)

    # ================================================= barra lateral
    def _montar_lateral(self):
        T = self.T
        L = self.lateral
        topo = tk.Frame(L, bg=T["lateral"])
        topo.pack(fill="x", padx=14, pady=(14, 10))
        if self.logo_peq:
            tk.Label(topo, image=self.logo_peq, bg=T["lateral"]).pack(side="left")
        tk.Label(topo, text="Jarvis", font=self.f_titulo, fg=T["texto"], bg=T["lateral"]).pack(side="left", padx=8)
        tema = tk.Label(topo, text="☾" if self.tema_nome == "claro" else "☀", font=self.f_txt,
                        fg=T["fraco"], bg=T["lateral"], cursor="hand2")
        tema.pack(side="right")
        tema.bind("<Button-1>", lambda e: self.trocar_tema())

        def item(texto, acao, ativo=False):
            cor = T["lateral_sel"] if ativo else T["lateral"]
            b = tk.Label(L, text=texto, font=self.f_txt, fg=T["texto"], bg=cor, anchor="w",
                         padx=12, pady=7, cursor="hand2")
            b.pack(fill="x", padx=8, pady=1)
            b.bind("<Button-1>", lambda e: acao())
            b.bind("<Enter>", lambda e: b.configure(bg=T["lateral_sel"]))
            b.bind("<Leave>", lambda e: b.configure(bg=b.cor_base))
            b.cor_base = cor
            return b

        item("＋   Nova conversa", self.nova_conversa)
        self.item_proj = item("📁   Projetos", lambda: self.ir("projetos"), self.view[0] in ("projetos", "projeto"))
        self.item_whats = item("💬   WhatsApp", lambda: self.ir("whats"), self.view[0] == "whats")

        tk.Label(L, text="Recentes", font=self.f_peq, fg=T["fraco"], bg=T["lateral"], anchor="w").pack(
            fill="x", padx=20, pady=(16, 4))

        rodape = tk.Frame(L, bg=T["lateral"])
        rodape.pack(side="bottom", fill="x", padx=14, pady=10)
        self.lbl_status = tk.Label(rodape, text="", font=self.f_peq, fg=T["fraco"], bg=T["lateral"], anchor="w")
        self.lbl_status.pack(fill="x")
        self.lbl_info = tk.Label(rodape, text=self.info_txt, font=self.f_peq, fg=T["fraco"], bg=T["lateral"],
                                 anchor="w", justify="left", wraplength=self.LARGURA_LATERAL - 28)
        self.lbl_info.pack(fill="x", pady=(4, 0))

        self.side_cv = tk.Canvas(L, bg=T["lateral"], highlightthickness=0, bd=0)
        self.side_cv.pack(fill="both", expand=True)
        self.lista_lat = tk.Frame(self.side_cv, bg=T["lateral"])
        win = self.side_cv.create_window(0, 0, anchor="nw", window=self.lista_lat)
        self.side_cv.bind("<Configure>", lambda e: self.side_cv.itemconfigure(win, width=e.width))
        self.lista_lat.bind("<Configure>", lambda e: self.side_cv.configure(scrollregion=self.side_cv.bbox("all")))
        self._preencher_recentes()

    def _atualizar_lateral(self):
        T = self.T
        for it, ativo in ((self.item_proj, self.view[0] in ("projetos", "projeto")),
                          (self.item_whats, self.view[0] == "whats")):
            it.cor_base = T["lateral_sel"] if ativo else T["lateral"]
            it.configure(bg=it.cor_base)
        self._preencher_recentes()

    def _preencher_recentes(self):
        T = self.T
        for w in self.lista_lat.winfo_children():
            w.destroy()
        atual = self.view[1] if self.view[0] == "chat" else None
        for c in J.lista_conversas("geral"):
            if not c["mensagens"] and c["id"] != atual:
                continue
            ativo = c["id"] == atual
            cor = T["lateral_sel"] if ativo else T["lateral"]
            b = tk.Label(self.lista_lat, text=c["titulo"], font=self.f_txt, fg=T["texto"] if ativo else T["fraco"],
                         bg=cor, anchor="w", padx=12, pady=6, cursor="hand2")
            b.pack(fill="x", padx=8, pady=1)
            cid = c["id"]
            b.bind("<Button-1>", lambda e, i=cid: self.ir("chat", i))
            b.bind("<Button-3>", lambda e, i=cid: self._menu_conversa(e, i))
            b.bind("<Enter>", lambda e, w=b: w.configure(bg=T["lateral_sel"]))
            b.bind("<Leave>", lambda e, w=b, c2=cor: w.configure(bg=c2))

    def _menu_conversa(self, e, cid):
        m = tk.Menu(self.root, tearoff=0)
        m.add_command(label="Renomear", command=lambda: self.renomear_conversa(cid))
        m.add_command(label="Apagar", command=lambda: self.apagar_conversa(cid))
        m.tk_popup(e.x_root, e.y_root)

    # ================================================= área rolável centralizada
    def _area(self, pai):
        T = self.T
        rotulos_pagina = self.rotulos
        cv = tk.Canvas(pai, bg=T["bg"], highlightthickness=0, bd=0)
        cv.pack(fill="both", expand=True)
        col = tk.Frame(cv, bg=T["bg"])
        win = cv.create_window(0, 0, anchor="n", window=col)

        def regiao(_e=None):
            caixa = cv.bbox("all") or (0, 0, 0, 0)
            cv.configure(scrollregion=(0, 0, cv.winfo_width(), max(caixa[3], cv.winfo_height())))

        def redim(e):
            larg = max(300, min(self.LARGURA_MAX, e.width - 48))
            cv.coords(win, e.width / 2, 0)
            cv.itemconfigure(win, width=larg)
            for lbl, fator in rotulos_pagina:
                try:
                    lbl.configure(wraplength=int(larg * fator))
                except tk.TclError:
                    pass
            regiao()

        col.bind("<Configure>", regiao)
        cv.bind("<Configure>", redim)
        self.cv = cv
        return col

    def _largura_coluna(self):
        w = self.cv.winfo_width() if self.cv is not None else 1
        if w <= 1:   # ainda não foi desenhado: usa a estimativa feita no montar()
            return getattr(self, "_larg_estimada", 600)
        return max(300, min(self.LARGURA_MAX, w - 48))

    def _rolar(self, e, direcao=None):
        d = direcao if direcao is not None else int(-e.delta / 40)
        w = str(e.widget)
        if self.ent is not None and w.startswith(str(self.ent)):
            return
        if hasattr(self, "side_cv") and w.startswith(str(self.side_cv)):
            try:
                self.side_cv.yview_scroll(d, "units")
            except tk.TclError:
                pass
            return
        if self.cv is not None:
            try:
                self.cv.yview_scroll(d, "units")
            except tk.TclError:
                pass

    def _no_fim(self):
        if self.cv is None:
            return
        self.root.update_idletasks()
        self.cv.yview_moveto(1.0)

    def _barra_topo(self, migalhas, titulo, acoes=()):
        """migalhas: [(texto, função)]; acoes: [(texto, função)] à direita."""
        T = self.T
        b = tk.Frame(self.principal, bg=T["bg"])
        b.pack(fill="x", padx=24, pady=(14, 4))
        esq = tk.Frame(b, bg=T["bg"])
        esq.pack(side="left", fill="x", expand=True)
        if migalhas:
            linha = tk.Frame(esq, bg=T["bg"])
            linha.pack(anchor="w")
            for i, (txt, fn) in enumerate(migalhas):
                l = tk.Label(linha, text=txt, font=self.f_peq, fg=T["fraco"], bg=T["bg"], cursor="hand2")
                l.pack(side="left")
                l.bind("<Button-1>", lambda e, f=fn: f())
                if i < len(migalhas) - 1 or titulo:
                    tk.Label(linha, text="  ›  ", font=self.f_peq, fg=T["fraco"], bg=T["bg"]).pack(side="left")
        if titulo:
            tk.Label(esq, text=titulo, font=self.f_titulo, fg=T["texto"], bg=T["bg"], anchor="w").pack(anchor="w")
        for txt, fn in reversed(acoes):
            self._botao_texto(b, txt, fn).pack(side="right", padx=2)

    def _botao_texto(self, pai, texto, cmd, cheio=False):
        T = self.T
        bg = T["botao"] if cheio else T["bg"]
        fg = T["botao_txt"] if cheio else T["texto"]
        b = tk.Label(pai, text=texto, font=self.f_peq if not cheio else self.f_txt, fg=fg, bg=bg,
                     padx=12, pady=6, cursor="hand2")
        b.bind("<Button-1>", lambda e: cmd())
        if not cheio:
            b.bind("<Enter>", lambda e: b.configure(bg=T["hover"]))
            b.bind("<Leave>", lambda e: b.configure(bg=bg))
        return b

    # ================================================= chat
    def _montar_chat(self, cid):
        T = self.T
        c = J.conversas.get(cid, {})
        lugar = c.get("lugar", "geral")
        migalhas = []
        if lugar != "geral":
            pid, _, parte = lugar.partition("/")
            p, x = J.achar_parte(pid, parte)
            if x:
                migalhas = [("Projetos", lambda: self.ir("projetos")),
                            (p["nome"], lambda: self.ir("projeto", pid)),
                            (x["nome"], lambda: self.ir("projeto", pid, parte))]
        self._barra_topo(migalhas, c.get("titulo", "Nova conversa"),
                         [("✎ Renomear", lambda: self.renomear_conversa(cid)),
                          ("🗑 Apagar", lambda: self.apagar_conversa(cid))] if c.get("registro") else [])
        self._compositor()
        self.coluna = self._area(self.principal)
        reg = c.get("registro", [])
        if not reg:
            self._tela_inicial(migalhas)
        for r in reg:
            self._desenhar("voce" if r.get("quem") == "voce" else "jarvis", r.get("texto", ""), r.get("origem"))
        if self.respondendo_ctx == cid:
            self.atual = self._desenhar("jarvis", self.atual_txt or "pensando…")
        if reg:
            self.root.after(150, self._no_fim)
        self.root.after(80, lambda: self.ent and self.ent.focus_set())

    def _tela_inicial(self, migalhas):
        T = self.T
        self.inicial = tk.Frame(self.coluna, bg=T["bg"])
        self.inicial.pack(fill="x", pady=(90, 0))
        if self.logo_grande:
            tk.Label(self.inicial, image=self.logo_grande, bg=T["bg"]).pack()
        if migalhas:
            titulo = migalhas[-1][0]
            sub = f"Conversa nova na parte “{migalhas[-1][0]}” do projeto “{migalhas[-2][0]}”."
        else:
            h = time.localtime().tm_hour
            titulo = ("Bom dia" if 5 <= h < 12 else "Boa tarde" if 12 <= h < 18 else "Boa noite") + f", {J.NOME}"
            sub = "Pergunte qualquer coisa, peça pra pesquisar ou pra olhar sua tela."
        tk.Label(self.inicial, text=titulo, font=self.f_saud, fg=T["texto"], bg=T["bg"]).pack(pady=(14, 4))
        tk.Label(self.inicial, text=sub, font=self.f_txt, fg=T["fraco"], bg=T["bg"]).pack()

    def _compositor(self):
        T = self.T
        base = tk.Frame(self.principal, bg=T["bg"])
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
        # copiar / colar (funciona com Caps Lock e em qualquer teclado) + menu do botão direito
        for k in ("<Control-v>", "<Control-V>", "<Shift-Insert>"):
            self.ent.bind(k, self._colar)
        for k in ("<Control-a>", "<Control-A>"):
            self.ent.bind(k, lambda e: (self.ent.tag_add("sel", "1.0", "end-1c"), "break")[1])
        self.ent.bind("<Control-C>", lambda e: (self.ent.event_generate("<<Copy>>"), "break")[1])
        self.ent.bind("<Control-X>", lambda e: (self.ent.event_generate("<<Cut>>"), "break")[1])
        self.ent.bind("<Button-3>", self._menu_escrever)

        linha = tk.Frame(d, bg=T["painel"])
        linha.pack(fill="x", pady=(8, 0))
        self.chip_voz = self._chip(linha, self.alternar_voz)
        self.chip_tela = self._chip(linha, self.alternar_tela)
        self.chip_escuta = self._chip(linha, self.alternar_escuta)
        self.chip_18 = self._chip(linha, self.alternar_18)
        self.chip_vozes = self._chip(linha, self.escolher_voz)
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
        self._pintar_chip(self.chip_escuta, "👂  Ouvindo “Jarvis”" if J.ESCUTA_ATIVA else "👂  “Jarvis” desligado",
                          J.ESCUTA_ATIVA)
        self._pintar_chip(self.chip_18, "🔞  18+ ligado" if J.MAIS18 else "🔞  18+", J.MAIS18)
        nome_voz = next((n for v, n, _d in J.VOZES if v == J.VOZ), "voz")
        self._pintar_chip(self.chip_vozes, f"🎙  {nome_voz}", False)

    def _colar(self, _e=None):
        try:
            txt = self.root.clipboard_get()
        except tk.TclError:
            return "break"
        self._placeholder(False)
        try:
            self.ent.delete("sel.first", "sel.last")
        except tk.TclError:
            pass
        self.ent.insert("insert", txt)
        self.ent.see("insert")
        self._altura_texto()
        return "break"

    def _menu(self, itens, e):
        T = self.T
        m = tk.Menu(self.root, tearoff=0, bg=T["painel"], fg=T["texto"], activebackground=T["bolha"],
                    activeforeground=T["texto"], bd=0, font=self.f_peq)
        for rot, cmd in itens:
            m.add_command(label=rot, command=cmd)
        try:
            m.tk_popup(e.x_root, e.y_root)
        finally:
            m.grab_release()

    def _menu_escrever(self, e):
        self.ent.focus_set()
        self._placeholder(False)
        self._menu([("Recortar", lambda: self.ent.event_generate("<<Cut>>")),
                    ("Copiar", lambda: self.ent.event_generate("<<Copy>>")),
                    ("Colar", self._colar),
                    ("Selecionar tudo", lambda: self.ent.tag_add("sel", "1.0", "end-1c"))], e)
        return "break"

    def _copiar(self, texto, aviso=None):
        self.root.clipboard_clear()
        self.root.clipboard_append(texto)
        if isinstance(aviso, BotaoIcone):
            aviso.trocar("ok", 1500)

    def _placeholder(self, mostrar):
        T = self.T
        if self.ent is None:
            return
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
        if self.ent is None or self._tem_placeholder:
            return ""
        return self.ent.get("1.0", "end").strip()

    def _altura_texto(self):
        linhas = int(self.ent.index("end-1c").split(".")[0])
        self.ent.configure(height=max(1, min(6, linhas)))

    def _enter(self, e):
        if e.state & 0x0001:
            self.root.after(1, self._altura_texto)
            return None
        self.enviar()
        return "break"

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
            lbl.bind("<Button-3>", lambda e, l=lbl: self._menu([("Copiar", lambda: self._copiar(l.cget("text"))),
                                                                ("Editar", lambda: self._reusar(l.cget("text")))], e))
            acoes = tk.Frame(linha, bg=T["bg"], height=30)
            acoes.pack(anchor="e", pady=(2, 0))
            area = tk.Frame(acoes, bg=T["bg"])
            bc = BotaoIcone(area, T["bg"], T["fraco"], T["bolha"], "copiar", lambda: None)
            bc.acao = lambda l=lbl, b=bc: self._copiar(l.cget("text"), b)
            be = BotaoIcone(area, T["bg"], T["fraco"], T["bolha"], "editar", lambda l=lbl: self._reusar(l.cget("text")))
            be.pack(side="right")
            bc.pack(side="right", padx=(0, 2))
            acoes.pack_propagate(False)
            acoes.configure(width=62)
            self._mostrar_no_hover(linha, area)
            self.rotulos.append((lbl, 0.72))
            return lbl
        if quem == "erro":
            lbl = tk.Label(self.coluna, text="⚠  " + texto, font=self.f_peq, fg=T["erro"], bg=T["bg"],
                           justify="left", wraplength=larg, anchor="w")
            lbl.pack(fill="x", pady=(10, 0))
            self.rotulos.append((lbl, 1.0))
            return lbl
        linha = tk.Frame(self.coluna, bg=T["bg"])
        linha.pack(fill="x", pady=(16, 2))
        if self.logo_avatar:
            tk.Label(linha, image=self.logo_avatar, bg=T["bg"]).pack(side="left", anchor="n", pady=2)
        corpo = tk.Frame(linha, bg=T["bg"])
        corpo.pack(side="left", fill="x", padx=(12, 0))
        lbl = tk.Label(corpo, text=texto, font=self.f_txt, fg=T["texto"], bg=T["bg"],
                       justify="left", anchor="w", wraplength=int(larg * 0.92))
        lbl.pack(anchor="w")
        barra = tk.Frame(corpo, bg=T["bg"])
        barra.pack(anchor="w", pady=(6, 0))
        cp = BotaoIcone(barra, T["bg"], T["fraco"], T["bolha"], "copiar", lambda: None)
        cp.acao = lambda l=lbl, b=cp: self._copiar(l.cget("text"), b)
        cp.pack(side="left")
        lbl.bind("<Button-3>", lambda e, l=lbl: self._menu([("Copiar", lambda: self._copiar(l.cget("text")))], e))
        self.rotulos.append((lbl, 0.92))
        return lbl

    def _mostrar_no_hover(self, linha, area):
        """Os botões da sua mensagem só aparecem com o mouse em cima (igual no Claude)."""
        estado = {"on": False}

        def checar(_e=None):
            try:
                x, y = linha.winfo_pointerxy()
                w = linha.winfo_containing(x, y)
            except (tk.TclError, KeyError):
                return
            dentro = False
            while w is not None:
                if w == linha:
                    dentro = True
                    break
                w = w.master
            if dentro and not estado["on"]:
                area.pack(fill="both", expand=True)
                estado["on"] = True
            elif not dentro and estado["on"]:
                area.pack_forget()
                estado["on"] = False

        def ligar(w):
            w.bind("<Enter>", checar, add="+")
            w.bind("<Leave>", lambda e: linha.after(30, checar), add="+")
            for f in w.winfo_children():
                ligar(f)
        linha.after(50, lambda: ligar(linha))

    def _reusar(self, texto):
        if self.ent is None:
            return
        self._placeholder(False)
        self.ent.delete("1.0", "end")
        self.ent.insert("1.0", texto)
        self.ent.focus_set()
        self._altura_texto()

    def _tem_dialogo(self):
        return any(isinstance(w, tk.Toplevel) for w in self.root.winfo_children())

    def _remontar_mantendo_rolagem(self):
        pos = self.cv.yview()[0] if self.cv is not None else 0
        self.montar()
        if self.cv is not None:
            self.root.update_idletasks()
            self.cv.yview_moveto(pos)

    def _no_chat(self, ctx):
        return self.view[0] == "chat" and self.view[1] == ctx and self.cv is not None

    # ================================================= projetos
    def _montar_projetos(self):
        T = self.T
        self._barra_topo([], "Projetos", [("＋ Novo projeto", self.novo_projeto)])
        col = self._area(self.principal)
        ps = J.resumo_projetos()
        if not ps:
            vazio = tk.Frame(col, bg=T["bg"])
            vazio.pack(fill="x", pady=(110, 0))
            tk.Label(vazio, text="📁", font=tkfont.Font(family=self.f_icone.actual()["family"], size=34),
                     bg=T["bg"], fg=T["texto"]).pack()
            tk.Label(vazio, text="Nenhum projeto ainda", font=self.f_h1, fg=T["texto"], bg=T["bg"]).pack(pady=(8, 4))
            tk.Label(vazio, text="Crie um projeto e divida ele em partes, cada uma com resumo, status, imagens e notícias.",
                     font=self.f_txt, fg=T["fraco"], bg=T["bg"]).pack()
            self._botao_texto(vazio, "＋  Novo projeto", self.novo_projeto, cheio=True).pack(pady=18)
            return
        for p in ps:
            partes = " · ".join(x["nome"] for x in p["partes"]) or "sem partes ainda"
            resumo = " ".join((p.get("resumo") or "").split())
            self._cartao(col, p["nome"], f"{p.get('status', 'Ideia')}   ·   partes: {partes}",
                         lambda pid=p["id"]: self.ir("projeto", pid),
                         resumo[:200] + ("…" if len(resumo) > 200 else ""), logo=self._logo_projeto(p, 64))

    def _logo_projeto(self, p, tam):
        """Logo do projeto (ou um quadrado com a inicial). Fica guardada depois da 1ª vez."""
        chave = ("logo", p.get("logo") or p["nome"][:1], tam)
        if chave in self._cache_img:
            return self._cache_img[chave]
        foto = self._gerar_logo(p, tam)
        if foto is not None:
            self._cache_img[chave] = foto
        return foto

    def _gerar_logo(self, p, tam):
        T = self.T
        from PIL import Image, ImageTk, ImageDraw
        c = J.caminho_arquivo(p["logo"]) if p.get("logo") else None
        try:
            if c:
                im = Image.open(c).convert("RGBA")
                lado = min(im.size)
                im = im.crop(((im.width - lado) // 2, (im.height - lado) // 2,
                              (im.width + lado) // 2, (im.height + lado) // 2))
            else:
                im = Image.new("RGBA", (256, 256), T["painel"])
                ImageDraw.Draw(im).text((128, 128), p["nome"][:1].upper(), fill=T["fraco"], anchor="mm",
                                        font=_fonte_pil(150))
            im = im.resize((tam * 4, tam * 4), Image.LANCZOS)
            mask = Image.new("L", im.size, 0)
            ImageDraw.Draw(mask).rounded_rectangle((0, 0, im.width - 1, im.height - 1), radius=tam, fill=255)
            fundo = Image.new("RGBA", im.size, T["painel"])
            fundo.paste(im, (0, 0), mask)
            final = Image.new("RGBA", im.size, (0, 0, 0, 0))
            final.paste(fundo, (0, 0), mask)
            foto = ImageTk.PhotoImage(final.resize((tam, tam), Image.LANCZOS))
            self._fotos.append(foto)
            return foto
        except Exception:
            return None

    def _cartao(self, pai, titulo, sub, acao, texto="", logo=None):
        T = self.T
        r = Redondo(pai, T["bg"], T["painel"], raio=14, pad=(18, 12), borda=T["borda"], modo="fill")
        r.pack(fill="x", pady=5)
        corpo = r.dentro
        if logo is not None:
            tk.Label(r.dentro, image=logo, bg=T["painel"]).pack(side="left", anchor="n", padx=(0, 14))
            corpo = tk.Frame(r.dentro, bg=T["painel"])
            corpo.pack(side="left", fill="x", expand=True)
        tk.Label(corpo, text=titulo, font=self.f_txt_b, fg=T["texto"], bg=T["painel"], anchor="w").pack(fill="x")
        tk.Label(corpo, text=sub, font=self.f_peq, fg=T["fraco"], bg=T["painel"], anchor="w").pack(fill="x")
        if texto:
            l = tk.Label(corpo, text=texto, font=self.f_txt, fg=T["texto"], bg=T["painel"], anchor="w",
                         justify="left", wraplength=self._largura_coluna() - (120 if logo else 40))
            l.pack(fill="x", pady=(6, 0))
            self.rotulos.append((l, 0.82 if logo else 0.94))
        filhos = [r, r.dentro, corpo] + list(r.dentro.winfo_children()) + list(corpo.winfo_children())
        for w in filhos:
            w.bind("<Button-1>", lambda e: acao())
            w.configure(cursor="hand2")
        return r

    def _pilula(self, pai, texto, cor_fundo, cor_txt, acao=None, fundo=None):
        r = Redondo(pai, fundo or self.T["bg"], cor_fundo, raio=14, pad=(12, 5),
                    borda=self.T["borda"] if cor_fundo in (self.T["bg"], self.T["painel"]) else None)
        l = tk.Label(r.dentro, text=texto, font=self.f_peq, fg=cor_txt, bg=cor_fundo)
        l.pack()
        if acao:
            for w in (r, r.dentro, l):
                w.bind("<Button-1>", lambda e: acao())
                w.configure(cursor="hand2")
        return r

    def _texto_longo(self, pai, texto, cor=None, fator=1.0, fonte=None):
        l = tk.Label(pai, text=texto, font=fonte or self.f_txt, fg=cor or self.T["texto"], bg=pai["bg"],
                     justify="left", anchor="w", wraplength=int(self._largura_coluna() * fator))
        l.pack(fill="x", anchor="w")
        self.rotulos.append((l, fator))
        return l

    def _cor_status(self, st):
        T = self.T
        return {"Em andamento": T["ok"], "Concluído": T["ok"], "Pausado": T["erro"]}.get(st, T["fraco"])

    def _montar_projeto(self, pid, parte_id=None):
        T = self.T
        p = J.achar_projeto(pid)
        if not p:
            return self.ir("projetos")
        if parte_id is None and p["partes"]:
            parte_id = p["partes"][0]["id"]
        self._barra_topo([("Projetos", lambda: self.ir("projetos"))], "",
                         [("✎ Renomear", lambda: self.renomear_projeto(pid)),
                          ("🗑 Apagar", lambda: self.apagar_projeto(pid))])
        col = self._area(self.principal)

        # ---- logo + nome
        cab = tk.Frame(col, bg=T["bg"])
        cab.pack(fill="x", pady=(10, 4))
        logo = self._logo_projeto(p, 84)
        if logo:
            ll = tk.Label(cab, image=logo, bg=T["bg"], cursor="hand2")
            ll.pack(side="left")
            ll.bind("<Button-1>", lambda e: self.trocar_logo(pid))
        lado = tk.Frame(cab, bg=T["bg"])
        lado.pack(side="left", padx=16, fill="x", expand=True)
        tk.Label(lado, text=p["nome"], font=self.f_saud, fg=T["texto"], bg=T["bg"], anchor="w").pack(fill="x")
        tl = tk.Label(lado, text="🖼 trocar logo", font=self.f_peq, fg=T["fraco"], bg=T["bg"], cursor="hand2", anchor="w")
        tl.pack(fill="x")
        tl.bind("<Button-1>", lambda e: self.trocar_logo(pid))

        # ---- resumo do projeto
        linha = tk.Frame(col, bg=T["bg"])
        linha.pack(fill="x", pady=(10, 6))
        st = p.get("status", "Ideia")
        self._pilula(linha, "● " + st, T["painel"], self._cor_status(st),
                     lambda: self._escolher_status(lambda s: J.acao_projeto("editar_projeto", {"id": pid, "status": s}))
                     ).pack(side="left")
        self._botao_texto(linha, "✎ Editar resumo", lambda: self.editar_resumo_projeto(pid)).pack(side="right")
        if p.get("resumo"):
            self._texto_longo(col, p["resumo"], T["texto"])

        # ---- informações
        cab_i = tk.Frame(col, bg=T["bg"])
        cab_i.pack(fill="x", pady=(18, 6))
        tk.Label(cab_i, text="INFORMAÇÕES", font=self.f_peq, fg=T["fraco"], bg=T["bg"]).pack(side="left")
        self._botao_texto(cab_i, "✎ Editar informações", lambda: self.editar_info(pid)).pack(side="right")
        info = p.get("info") or []
        if info:
            caixa = Redondo(col, T["bg"], T["painel"], raio=14, pad=(18, 12), borda=T["borda"], modo="fill")
            caixa.pack(fill="x")
            g = tk.Frame(caixa.dentro, bg=T["painel"])
            g.pack(fill="x")
            g.columnconfigure(1, weight=1)
            for i, it in enumerate(info):
                tk.Label(g, text=it["rotulo"], font=self.f_peq, fg=T["fraco"], bg=T["painel"], anchor="nw").grid(
                    row=i, column=0, sticky="nw", padx=(0, 18), pady=3)
                v = it["valor"]
                lv = tk.Label(g, text=v, font=self.f_txt, fg="#4FA3F7" if v.startswith(("http", "www.")) or
                              v.endswith((".app", ".com", ".com.br", ".dev")) else T["texto"], bg=T["painel"],
                              anchor="w", justify="left", wraplength=int(self._largura_coluna() * 0.7))
                lv.grid(row=i, column=1, sticky="w", pady=3)
                self.rotulos.append((lv, 0.7))
                if lv.cget("fg") == "#4FA3F7":
                    url = v if v.startswith("http") else "https://" + v
                    lv.configure(cursor="hand2")
                    lv.bind("<Button-1>", lambda e, u=url: self._abrir(u))
        else:
            tk.Label(col, text="Sem informações ainda (ex.: site, quando começou, quem participa).",
                     font=self.f_txt, fg=T["fraco"], bg=T["bg"], anchor="w").pack(fill="x")

        # ---- botões das partes
        tk.Label(col, text="PARTES", font=self.f_peq, fg=T["fraco"], bg=T["bg"], anchor="w").pack(
            fill="x", pady=(20, 6))
        botoes = tk.Frame(col, bg=T["bg"])
        botoes.pack(fill="x")
        for x in p["partes"]:
            sel = x["id"] == parte_id
            self._pilula(botoes, x["nome"], T["botao"] if sel else T["painel"], T["botao_txt"] if sel else T["texto"],
                         lambda xid=x["id"]: self.ir("projeto", pid, xid)).pack(side="left", padx=(0, 6), pady=3)
        self._pilula(botoes, "＋ Nova parte", T["bg"], T["fraco"], lambda: self.nova_parte(pid)).pack(
            side="left", pady=3)

        _p, x = J.achar_parte(pid, parte_id) if parte_id else (p, None)
        if x is None:
            if p["partes"]:
                return
            tk.Label(col, text="Divida o projeto em partes pra organizar (ex.: IA, Carro, Site...).",
                     font=self.f_txt, fg=T["fraco"], bg=T["bg"], anchor="w").pack(fill="x", pady=16)
            return
        self._montar_conteudo_parte(col, pid, x)

    def _montar_conteudo_parte(self, col, pid, x):
        T = self.T
        xid = x["id"]
        sep = tk.Frame(col, bg=T["borda"], height=1)
        sep.pack(fill="x", pady=(18, 14))

        cab = tk.Frame(col, bg=T["bg"])
        cab.pack(fill="x")
        tk.Label(cab, text=x["nome"], font=self.f_h1, fg=T["texto"], bg=T["bg"]).pack(side="left")
        for txt, fn in [("🗑", lambda: self.apagar_parte(pid, xid)), ("✎", lambda: self.renomear_parte(pid, xid))]:
            self._botao_texto(cab, txt, fn).pack(side="right")

        info = tk.Frame(col, bg=T["bg"])
        info.pack(fill="x", pady=(8, 4))
        st = x.get("status", "Ideia")
        self._pilula(info, "● " + st, T["painel"], self._cor_status(st),
                     lambda: self._escolher_status(lambda s: J.acao_projeto(
                         "editar_parte", {"id": pid, "parte": xid, "status": s}))).pack(side="left")
        prog = x.get("progresso")
        barra = tk.Canvas(info, width=180, height=22, bg=T["bg"], highlightthickness=0, cursor="hand2")
        barra.pack(side="left", padx=12)
        retangulo_redondo(barra, 1, 7, 179, 15, 4, fill=T["painel"], outline=T["borda"])
        if prog:
            retangulo_redondo(barra, 1, 7, 1 + 178 * prog / 100, 15, 4, fill=T["ok"], outline=T["ok"])
        barra.bind("<Button-1>", lambda e: self.editar_progresso(pid, xid))
        l = tk.Label(info, text=f"{prog}%" if prog is not None else "definir progresso", font=self.f_peq,
                     fg=T["fraco"], bg=T["bg"], cursor="hand2")
        l.pack(side="left")
        l.bind("<Button-1>", lambda e: self.editar_progresso(pid, xid))

        # resumo
        r = Redondo(col, T["bg"], T["painel"], raio=14, pad=(18, 14), borda=T["borda"], modo="fill")
        r.pack(fill="x", pady=(12, 6))
        topo_r = tk.Frame(r.dentro, bg=T["painel"])
        topo_r.pack(fill="x")
        tk.Label(topo_r, text="Resumo  ·  como está indo", font=self.f_peq, fg=T["fraco"], bg=T["painel"]).pack(side="left")
        ed = tk.Label(topo_r, text="✎ editar", font=self.f_peq, fg=T["fraco"], bg=T["painel"], cursor="hand2")
        ed.pack(side="right")
        ed.bind("<Button-1>", lambda e: self.editar_resumo_parte(pid, xid))
        self._texto_longo(r.dentro, x.get("resumo") or "Sem resumo ainda — clique em editar.",
                          T["texto"] if x.get("resumo") else T["fraco"], 0.93)

        # blocos
        for b in x.get("blocos", []):
            self._bloco(col, pid, xid, b)

        add = tk.Frame(col, bg=T["bg"])
        add.pack(fill="x", pady=(16, 30))
        tk.Label(add, text="Adicionar:", font=self.f_peq, fg=T["fraco"], bg=T["bg"]).pack(side="left", padx=(0, 8))
        for txt, tipo in [("＋ Texto", "texto"), ("＋ Imagem", "imagem"), ("＋ Notícia", "noticia"), ("＋ Link", "link")]:
            self._pilula(add, txt, T["painel"], T["texto"], lambda t=tipo: self.adicionar_bloco(pid, xid, t)).pack(
                side="left", padx=(0, 6))

    def _bloco(self, col, pid, xid, b):
        T = self.T
        tipo = b["tipo"]
        r = Redondo(col, T["bg"], T["painel"], raio=14, pad=(18, 14), borda=T["borda"], modo="fill")
        r.pack(fill="x", pady=6)
        d = r.dentro
        topo = tk.Frame(d, bg=T["painel"])
        topo.pack(fill="x")
        rotulo = {"imagem": "🖼  Imagem", "texto": "📝  Texto", "noticia": "📰  Notícia", "link": "🔗  Link"}[tipo]
        if tipo == "noticia" and (b.get("fonte") or b.get("data")):
            rotulo += "  ·  " + "  ·  ".join(v for v in (b.get("fonte"), b.get("data")) if v)
        tk.Label(topo, text=rotulo, font=self.f_peq, fg=T["fraco"], bg=T["painel"]).pack(side="left")
        for txt, fn in [("🗑", lambda: self.apagar_bloco(pid, xid, b)), ("✎", lambda: self.editar_bloco(pid, xid, b)),
                        ("↓", lambda: self.mover_bloco(pid, xid, b, "baixo")),
                        ("↑", lambda: self.mover_bloco(pid, xid, b, "cima"))]:
            l = tk.Label(topo, text=txt, font=self.f_peq, fg=T["fraco"], bg=T["painel"], padx=6, cursor="hand2")
            l.pack(side="right")
            l.bind("<Button-1>", lambda e, f=fn: f())
        if b.get("titulo"):
            tk.Label(d, text=b["titulo"], font=self.f_txt_b, fg=T["texto"], bg=T["painel"], anchor="w",
                     justify="left", wraplength=self._largura_coluna() - 40).pack(fill="x", pady=(6, 4))
        if tipo == "imagem" and b.get("arquivo"):
            caminho = J.caminho_arquivo(b["arquivo"])
            if caminho:
                try:
                    from PIL import Image
                    larg_max = self._largura_coluna() - 40
                    chave = ("img", caminho, larg_max)
                    if chave in self._cache_img:
                        foto = self._cache_img[chave]
                        li = tk.Label(d, image=foto, bg=T["painel"], cursor="hand2")
                    else:
                        with Image.open(caminho) as im:          # só lê o tamanho (rápido)
                            w0, h0 = im.size
                        larg = min(larg_max, w0)
                        alt = int(h0 * larg / w0)
                        li = tk.Label(d, bg=T["bg"], cursor="hand2", width=larg, height=alt,
                                      image=self._vazio())
                        self._imagens_pendentes.append((li, caminho, larg, alt, chave))
                    li.pack(anchor="w", pady=(4, 4))
                    li.bind("<Button-1>", lambda e, c=caminho: self._abrir(c))
                except Exception as e:
                    tk.Label(d, text=f"(não consegui abrir a imagem: {e})", font=self.f_peq, fg=T["erro"],
                             bg=T["painel"]).pack(anchor="w")
            else:
                tk.Label(d, text="(imagem não encontrada)", font=self.f_peq, fg=T["erro"], bg=T["painel"]).pack(anchor="w")
        if b.get("texto"):
            self._texto_longo(d, b["texto"], T["texto"] if tipo != "link" else T["fraco"], 0.93)
        if b.get("url") and tipo in ("noticia", "link"):
            u = tk.Label(d, text=("Abrir notícia ↗" if tipo == "noticia" else b["url"] + "  ↗"), font=self.f_peq,
                         fg="#4FA3F7", bg=T["painel"], cursor="hand2", anchor="w")
            u.pack(fill="x", pady=(6, 0))
            u.bind("<Button-1>", lambda e, url=b["url"]: self._abrir(url))

    def _vazio(self):
        if not hasattr(self, "_img_vazia"):
            self._img_vazia = tk.PhotoImage(width=1, height=1)
        return self._img_vazia

    def _carregar_imagens(self):
        """Redimensiona as imagens numa thread e só coloca na tela no fim (a janela não congela)."""
        pendentes, self._imagens_pendentes = self._imagens_pendentes, []

        def trabalho():
            from PIL import Image
            for li, caminho, larg, alt, chave in pendentes:
                try:
                    with Image.open(caminho) as im:
                        im.draft("RGB", (larg, alt))
                        pronta = im.convert("RGB").resize((larg, alt), Image.LANCZOS)
                except Exception:
                    continue
                self.fila.put(("_imagem", {"li": li, "img": pronta, "chave": chave}))

        threading.Thread(target=trabalho, daemon=True).start()

    def _aplicar_imagem(self, d):
        from PIL import ImageTk
        foto = ImageTk.PhotoImage(d["img"])
        self._cache_img[d["chave"]] = foto
        li = d["li"]
        if li.winfo_exists():
            li.configure(image=foto, bg=self.T["painel"])

    def _abrir(self, alvo):
        try:
            if alvo.startswith("http"):
                import webbrowser
                webbrowser.open(alvo)
            elif WIN:
                os.startfile(alvo)
            else:
                subprocess.Popen(["xdg-open", alvo])
        except Exception:
            pass

    def _escolher_status(self, ao_escolher):
        m = tk.Menu(self.root, tearoff=0)
        for s in J.STATUS_VALIDOS:
            m.add_command(label=s, command=lambda s=s: (ao_escolher(s), self.montar()))
        x, y = self.root.winfo_pointerxy()
        m.tk_popup(x, y)

    # ================================================= WhatsApp
    def _interruptor(self, pai, valor, ao_mudar, fundo):
        T = self.T
        c = tk.Canvas(pai, width=40, height=22, bg=fundo, highlightthickness=0, cursor="hand2")
        cor = T["ok"] if valor else T["borda"]
        retangulo_redondo(c, 1, 1, 39, 21, 10, fill=cor, outline=cor)
        x = 28 if valor else 12
        c.create_oval(x - 8, 3, x + 8, 19, fill="#FFFFFF", outline="#FFFFFF")
        c.bind("<Button-1>", lambda e: ao_mudar(not valor))
        return c

    def _linha_config(self, pai, texto, valor, chave):
        T = self.T
        l = tk.Frame(pai, bg=T["painel"])
        l.pack(fill="x", pady=5)
        tk.Label(l, text=texto, font=self.f_txt, fg=T["texto"], bg=T["painel"], anchor="w").pack(side="left")
        self._interruptor(l, valor, lambda v: (J.mudar_whats_config({chave: v}), self._remontar_mantendo_rolagem()),
                          T["painel"]).pack(side="right")

    def _montar_whats(self):
        T = self.T
        self._barra_topo([], "WhatsApp", [("✉ Nova mensagem", lambda: self._whats_digitado("", None))])
        col = self._area(self.principal)
        cfg = J.whats_config()

        on = J.celular_online()
        tk.Label(col, text="📱  Celular conectado" if on else
                 "📱  Celular desconectado — abra o app Jarvis no celular (leitor de WhatsApp ligado e PC configurado)",
                 font=self.f_peq, fg=T["ok"] if on else T["fraco"], bg=T["bg"], anchor="w", justify="left",
                 wraplength=self._largura_coluna()).pack(fill="x", pady=(10, 8))

        caixa = Redondo(col, T["bg"], T["painel"], raio=14, pad=(18, 14), borda=T["borda"], modo="fill")
        caixa.pack(fill="x")
        d = caixa.dentro
        tk.Label(d, text="CONFIGURAÇÕES (valem no celular também)", font=self.f_peq, fg=T["fraco"],
                 bg=T["painel"], anchor="w").pack(fill="x", pady=(0, 4))
        self._linha_config(d, "Ler as mensagens do WhatsApp", cfg["ativo"], "ativo")
        self._linha_config(d, "Ler as urgentes em voz alta aqui no PC", cfg["falar_urgentes"], "falar_urgentes")
        self._linha_config(d, "Mostrar avisos aqui no PC", cfg["avisar_pc"], "avisar_pc")

        tk.Label(d, text="Me avisar a partir de", font=self.f_peq, fg=T["fraco"], bg=T["painel"], anchor="w").pack(
            fill="x", pady=(10, 4))
        niveis = tk.Frame(d, bg=T["painel"])
        niveis.pack(fill="x")
        for rot, v in (("🔴 Urgente", "urgente"), ("🟡 Importante", "importante"), ("⚪ Todas", "normal")):
            sel = cfg["desde"] == v
            self._pilula(niveis, rot, T["botao"] if sel else T["painel"], T["botao_txt"] if sel else T["texto"],
                         lambda v=v: (J.mudar_whats_config({"desde": v}), self._remontar_mantendo_rolagem()),
                         fundo=T["painel"]).pack(side="left", padx=(0, 6))

        tk.Label(d, text="Contatos que ele SEMPRE lê em voz alta (mesmo mensagem boba)", font=self.f_peq,
                 fg=T["fraco"], bg=T["painel"], anchor="w").pack(fill="x", pady=(14, 6))
        sempre = [x.strip() for x in cfg.get("sempre", "").split(",") if x.strip()]
        salvos = J.contatos_whats()
        grade = tk.Frame(d, bg=T["painel"])
        grade.pack(fill="x")
        colunas = 3 if self._largura_coluna() > 620 else 2
        for i in range(colunas):
            grade.columnconfigure(i, weight=1, uniform="sp")
        cores = ["#D97757", "#6A9BCC", "#8DB86B", "#C78BD6", "#E0B860", "#5FB3B3"]
        for i, nome in enumerate(sempre + [None]):
            r, c = divmod(i, colunas)
            if nome is None:
                card = Redondo(grade, T["painel"], T["painel"], raio=12, pad=(10, 10), borda=T["borda"], modo="fill")
                card.grid(row=r, column=c, sticky="nsew", padx=3, pady=3)
                lb = tk.Label(card.dentro, text="＋  Adicionar", font=self.f_peq, fg=T["fraco"], bg=T["painel"],
                              cursor="hand2", pady=6)
                lb.pack(fill="both", expand=True)
                for w in (card, card.dentro, lb):
                    w.bind("<Button-1>", lambda e: self._adicionar_sempre())
                continue
            card = Redondo(grade, T["painel"], T["bg"], raio=12, pad=(10, 8), borda=T["borda"], modo="fill")
            card.grid(row=r, column=c, sticky="nsew", padx=3, pady=3)
            linha_c = tk.Frame(card.dentro, bg=T["bg"])
            linha_c.pack(fill="x")
            cor = cores[sum(map(ord, nome)) % len(cores)]
            av = tk.Canvas(linha_c, width=26, height=26, bg=T["bg"], highlightthickness=0)
            av.create_oval(1, 1, 25, 25, fill=cor, outline=cor)
            av.create_text(13, 13, text=(nome[:1] or "?").upper(), fill="#FFFFFF", font=self.f_peq)
            av.pack(side="left")
            x = tk.Label(linha_c, text="✕", font=self.f_peq, fg=T["fraco"], bg=T["bg"], cursor="hand2")
            x.pack(side="right")
            x.bind("<Button-1>", lambda e, n=nome: self._alternar_sempre(n, True))
            num = next((n for k, n in salvos.items() if J._norm_nome(k) == J._norm_nome(nome)), "")
            txt = tk.Frame(linha_c, bg=T["bg"])
            txt.pack(side="left", padx=6, fill="x", expand=True)
            tk.Label(txt, text=nome, font=self.f_peq, fg=T["texto"], bg=T["bg"], anchor="w").pack(fill="x")
            if num:
                tk.Label(txt, text=self._formatar_numero(num), font=self.f_peq, fg=T["fraco"], bg=T["bg"],
                         anchor="w").pack(fill="x")
        tk.Label(d, text="🔊 A leitura em voz alta é sempre aqui no PC; com o PC desligado o celular não lê nada.\n"
                         "🚫 Grupos são sempre ignorados: ele não lê nem responde.",
                 font=self.f_peq, fg=T["fraco"], bg=T["painel"], anchor="w", justify="left").pack(fill="x", pady=(12, 0))

        self._grade_contatos(col, cfg)

        # mensagens
        cab = tk.Frame(col, bg=T["bg"])
        cab.pack(fill="x", pady=(20, 6))
        tk.Label(cab, text="MENSAGENS RECEBIDAS", font=self.f_peq, fg=T["fraco"], bg=T["bg"]).pack(side="left")
        if not J.whats_log:
            tk.Label(col, text="Nenhuma ainda. Quando chegar mensagem no WhatsApp do celular, aparece aqui.",
                     font=self.f_txt, fg=T["fraco"], bg=T["bg"], anchor="w").pack(fill="x", pady=6)
        cores = {"urgente": T["gravando"], "importante": "#E0B860", "baixo": T["borda"]}
        for m in J.whats_log[:60]:
            c = Redondo(col, T["bg"], T["painel"], raio=14, pad=(16, 12),
                        borda=T["gravando"] if m["nivel"] == "urgente" else T["borda"], modo="fill")
            c.pack(fill="x", pady=4)
            t = tk.Frame(c.dentro, bg=T["painel"])
            t.pack(fill="x")
            tk.Label(t, text="●", font=self.f_txt, fg=cores.get(m["nivel"], T["fraco"]), bg=T["painel"]).pack(side="left")
            tk.Label(t, text=m["contato"], font=self.f_txt_b, fg=T["texto"], bg=T["painel"]).pack(side="left", padx=6)
            tk.Label(t, text=f"{m['nivel']}  ·  {m['hora']}", font=self.f_peq, fg=T["fraco"], bg=T["painel"]).pack(side="right")
            if m.get("resumo"):
                tk.Label(c.dentro, text=m["resumo"], font=self.f_peq, fg=T["fraco"], bg=T["painel"], anchor="w",
                         justify="left", wraplength=self._largura_coluna() - 40).pack(fill="x", pady=(2, 0))
            self._texto_longo(c.dentro, f"“{m['texto']}”", T["texto"], 0.9)
            b = tk.Frame(c.dentro, bg=T["painel"])
            b.pack(fill="x", pady=(8, 0))
            self._pilula(b, "Responder", T["botao"], T["botao_txt"], lambda n=m["contato"]: self._whats_digitado(n, None),
                         fundo=T["painel"]).pack(side="left")
            self._pilula(b, "🔊 Ler", T["painel"], T["texto"],
                         lambda m=m: threading.Thread(target=J.falar, args=(f"{m['contato']} disse: {m['texto']}", True),
                                                      daemon=True).start(), fundo=T["painel"]).pack(side="left", padx=6)

    # ---------- contatos salvos (um quadradinho pra cada) ----------
    def _grade_contatos(self, col, cfg):
        T = self.T
        cab = tk.Frame(col, bg=T["bg"])
        cab.pack(fill="x", pady=(20, 6))
        tk.Label(cab, text="CONTATOS DO JARVIS", font=self.f_peq, fg=T["fraco"], bg=T["bg"]).pack(side="left")
        tk.Label(cab, text="só pessoas · nunca grupo", font=self.f_peq, fg=T["fraco"], bg=T["bg"]).pack(side="right")
        sempre = [x.strip() for x in cfg.get("sempre", "").split(",") if x.strip()]
        sempre_n = {J._norm_nome(x) for x in sempre}
        contatos = sorted(J.contatos_whats().items(), key=lambda kv: kv[0].lower())
        grade = tk.Frame(col, bg=T["bg"])
        grade.pack(fill="x")
        colunas = 3 if self._largura_coluna() > 620 else 2
        for i in range(colunas):
            grade.columnconfigure(i, weight=1, uniform="ct")
        cores = ["#D97757", "#6A9BCC", "#8DB86B", "#C78BD6", "#E0B860", "#5FB3B3"]

        itens = contatos + [None]
        for i, item in enumerate(itens):
            r, c = divmod(i, colunas)
            if item is None:
                card = Redondo(grade, T["bg"], T["bg"], raio=14, pad=(14, 14), borda=T["borda"], modo="fill")
                card.grid(row=r, column=c, sticky="nsew", padx=4, pady=4)
                lb = tk.Label(card.dentro, text="＋  Adicionar contato", font=self.f_txt, fg=T["fraco"], bg=T["bg"],
                              cursor="hand2", pady=18)
                lb.pack(fill="both", expand=True)
                for w in (card, card.dentro, lb):
                    w.bind("<Button-1>", lambda e: self._editar_contato(None))
                continue
            nome, num = item
            card = Redondo(grade, T["bg"], T["painel"], raio=14, pad=(14, 12), borda=T["borda"], modo="fill")
            card.grid(row=r, column=c, sticky="nsew", padx=4, pady=4)
            d = card.dentro
            topo = tk.Frame(d, bg=T["painel"])
            topo.pack(fill="x")
            cor = cores[sum(map(ord, nome)) % len(cores)]
            av = tk.Canvas(topo, width=34, height=34, bg=T["painel"], highlightthickness=0)
            av.create_oval(1, 1, 33, 33, fill=cor, outline=cor)
            av.create_text(17, 17, text=(nome[:1] or "?").upper(), fill="#FFFFFF", font=self.f_txt_b)
            av.pack(side="left")
            info = tk.Frame(topo, bg=T["painel"])
            info.pack(side="left", padx=8, fill="x", expand=True)
            tk.Label(info, text=nome, font=self.f_txt_b, fg=T["texto"], bg=T["painel"], anchor="w").pack(fill="x")
            tk.Label(info, text=self._formatar_numero(num), font=self.f_peq, fg=T["fraco"], bg=T["painel"],
                     anchor="w").pack(fill="x")
            b = tk.Frame(d, bg=T["painel"])
            b.pack(fill="x", pady=(10, 0))
            self._pilula(b, "✉ Mandar", T["botao"], T["botao_txt"], lambda n=nome: self._whats_digitado(n, None),
                         fundo=T["painel"]).pack(side="left")
            ligado = J._norm_nome(nome) in sempre_n
            self._pilula(b, "🔊" if ligado else "🔈", T["botao"] if ligado else T["painel"],
                         T["botao_txt"] if ligado else T["fraco"],
                         lambda n=nome, l=ligado: self._alternar_sempre(n, l), fundo=T["painel"]).pack(side="left", padx=4)
            self._pilula(b, "🗑", T["painel"], T["fraco"], lambda n=nome: self._apagar_contato(n),
                         fundo=T["painel"]).pack(side="right")
            self._pilula(b, "✎", T["painel"], T["fraco"], lambda n=nome: self._editar_contato(n),
                         fundo=T["painel"]).pack(side="right", padx=4)
        tk.Label(col, text="🔊 = sempre lê em voz alta as mensagens dessa pessoa.   "
                           "Também dá pra falar: \"salva o número do Fulano 55 51 9999 8888\".",
                 font=self.f_peq, fg=T["fraco"], bg=T["bg"], anchor="w", justify="left",
                 wraplength=self._largura_coluna()).pack(fill="x", pady=(6, 0))

    @staticmethod
    def _formatar_numero(n):
        d = re.sub(r"\D", "", n or "")
        if d.startswith("55") and len(d) in (12, 13):
            loc = d[4:]
            return f"+55 {d[2:4]} {loc[:-4]}-{loc[-4:]}"
        return "+" + d if d else ""

    def _alternar_sempre(self, nome, ligado):
        atuais = [x.strip() for x in J.whats_config().get("sempre", "").split(",") if x.strip()]
        if ligado:
            atuais = [x for x in atuais if J._norm_nome(x) != J._norm_nome(nome)]
        else:
            atuais.append(nome)
        J.mudar_whats_config({"sempre": ", ".join(atuais)})
        self._remontar_mantendo_rolagem()

    def _adicionar_sempre(self):
        nome = self._dialogo("Sempre ler em voz alta",
                             campos=[("n", "Nome como aparece no WhatsApp (ou o número)", "", False)], ok="Adicionar")
        if nome and nome["n"].strip():
            atuais = [x.strip() for x in J.whats_config().get("sempre", "").split(",") if x.strip()]
            if J._norm_nome(nome["n"]) not in {J._norm_nome(a) for a in atuais}:
                atuais.append(nome["n"].strip())
                J.mudar_whats_config({"sempre": ", ".join(atuais)})
            self._remontar_mantendo_rolagem()

    def _apagar_contato(self, nome):
        if self._dialogo(f"Apagar {nome}?", confirmar="Ele sai da lista de contatos do Jarvis."):
            cs = J.contatos_whats()
            cs.pop(nome, None)
            J.salvar_contatos(cs)
            self._remontar_mantendo_rolagem()

    def _editar_contato(self, nome):
        cs = J.contatos_whats()
        r = self._dialogo("Novo contato" if nome is None else f"Editar {nome}", ok="Salvar",
                          campos=[("nome", "Nome (como você vai chamar ele pro Jarvis)", nome or "", False),
                                  ("num", "Número do WhatsApp com DDD (ex: 55 51 9 9999 8888)",
                                   self._formatar_numero(cs.get(nome, "")) if nome else "", False)])
        if not r:
            return
        novo = r["nome"].strip()
        d = re.sub(r"\D", "", r["num"])
        if not d.startswith("55") and len(d) in (10, 11):
            d = "55" + d
        if nome is not None and not novo:          # nome apagado = remover contato
            if self._dialogo(f"Apagar {nome}?", confirmar="Ele sai da lista de contatos do Jarvis."):
                cs.pop(nome, None)
                J.salvar_contatos(cs)
                self._remontar_mantendo_rolagem()
            return
        if not novo or len(d) < 12:
            self._dialogo("Faltou alguma coisa", confirmar="Coloca o nome e o número com DDD (ex: 55 51 9 9999 8888).",
                          ok="Ok")
            return
        if nome is not None:
            cs.pop(nome, None)
        cs[novo] = d
        J.salvar_contatos(cs)
        self._remontar_mantendo_rolagem()

    # ================================================= diálogos
    def _dialogo(self, titulo, valor="", confirmar=None, campos=None, ok=None):
        """Janela pequena no mesmo estilo.
        - confirmar="texto": devolve True/None
        - campos=[(chave, rótulo, valor, multilinha)]: devolve dict ou None
        - senão: um campo de texto, devolve a string ou None"""
        T = self.T
        top = tk.Toplevel(self.root, bg=T["bg"])
        top.title(titulo)
        top.transient(self.root)
        top.resizable(False, False)
        try:
            if WIN:
                top.iconbitmap(ICO)
        except Exception:
            pass
        res = {"v": None}
        tk.Label(top, text=titulo, font=self.f_titulo, fg=T["texto"], bg=T["bg"], anchor="w").pack(
            fill="x", padx=22, pady=(18, 8))
        widgets = {}
        if confirmar:
            tk.Label(top, text=confirmar, font=self.f_txt, fg=T["fraco"], bg=T["bg"], justify="left",
                     wraplength=420, anchor="w").pack(fill="x", padx=22)
        else:
            lista = campos or [("_", None, valor, False)]
            for chave, rot, val, multi in lista:
                if rot:
                    tk.Label(top, text=rot, font=self.f_peq, fg=T["fraco"], bg=T["bg"], anchor="w").pack(
                        fill="x", padx=22, pady=(8, 3))
                caixa = Redondo(top, T["bg"], T["painel"], raio=12, pad=(12, 8), borda=T["borda"], modo="fill")
                caixa.pack(fill="x", padx=22)
                if multi:
                    w = tk.Text(caixa.dentro, bd=0, bg=T["painel"], fg=T["texto"], insertbackground=T["texto"],
                                font=self.f_txt, highlightthickness=0, width=60, height=9, wrap="word")
                    w.insert("1.0", val or "")
                else:
                    w = tk.Entry(caixa.dentro, bd=0, bg=T["painel"], fg=T["texto"], insertbackground=T["texto"],
                                 font=self.f_txt, highlightthickness=0, width=60 if campos else 40)
                    w.insert(0, val or "")
                w.pack(fill="x", ipady=3)
                widgets[chave] = (w, multi)
            primeiro = next(iter(widgets.values()))[0]
            primeiro.focus_set()
            if isinstance(primeiro, tk.Entry):
                primeiro.select_range(0, "end")
        botoes = tk.Frame(top, bg=T["bg"])
        botoes.pack(fill="x", padx=22, pady=18)

        rotulo_ok = ok or ("Apagar" if confirmar else "Salvar")

        def ok_fn(_e=None):
            if confirmar:
                res["v"] = True
            else:
                vals = {k: (w.get("1.0", "end").rstrip() if m else w.get().strip()) for k, (w, m) in widgets.items()}
                res["v"] = vals if campos else vals["_"]
            top.destroy()
        self._botao_texto(botoes, rotulo_ok, ok_fn, cheio=True).pack(side="right")
        self._botao_texto(botoes, "Cancelar", top.destroy).pack(side="right", padx=6)
        if not any(m for _w, m in widgets.values()):
            top.bind("<Return>", ok_fn)
        top.bind("<Escape>", lambda e: top.destroy())
        top.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - top.winfo_width()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - top.winfo_height()) // 3
        top.geometry(f"+{max(0, x)}+{max(0, y)}")
        barra_de_titulo_escura(top, self.tema_nome == "escuro")
        top.grab_set()
        self.root.wait_window(top)
        return res["v"]

    # ================================================= ações
    def nova_conversa(self):
        self.ir("chat", J.nova_conversa("geral"))

    def renomear_conversa(self, cid):
        c = J.conversas.get(cid)
        if not c:
            return
        t = self._dialogo("Renomear conversa", c["titulo"])
        if t:
            J.acao_conversa("renomear", {"id": cid, "titulo": t})
            self.montar()

    def apagar_conversa(self, cid):
        c = J.conversas.get(cid)
        if not c or self.respondendo_ctx == cid:
            return
        if self._dialogo("Apagar conversa", confirmar=f"Apagar “{c['titulo']}”? Não dá pra desfazer."):
            J.acao_conversa("apagar", {"id": cid})
            if self.view[0] == "chat" and self.view[1] == cid:
                self.view = ("chat", J.conversa_recente("geral"))
            self.montar()

    def novo_projeto(self):
        nome = self._dialogo("Novo projeto")
        if nome:
            pid = J.acao_projeto("criar_projeto", {"nome": nome})
            self.ir("projeto", pid)

    def renomear_projeto(self, pid):
        p = J.achar_projeto(pid)
        nome = self._dialogo("Renomear projeto", p["nome"]) if p else None
        if nome:
            J.acao_projeto("renomear_projeto", {"id": pid, "nome": nome})
            self.montar()

    def apagar_projeto(self, pid):
        p = J.achar_projeto(pid)
        if p and self._dialogo("Apagar projeto",
                               confirmar=f"Apagar o projeto “{p['nome']}” com todas as partes, imagens e notícias?"):
            J.acao_projeto("apagar_projeto", {"id": pid})
            self.ir("projetos")

    def editar_resumo_projeto(self, pid):
        p = J.achar_projeto(pid)
        r = self._dialogo("Resumo do projeto", campos=[("resumo", "Sobre o que é e como está indo", p.get("resumo", ""), True)])
        if r is not None:
            J.acao_projeto("editar_projeto", {"id": pid, "resumo": r["resumo"]})
            self.montar()

    def trocar_logo(self, pid):
        from tkinter import filedialog
        arq = filedialog.askopenfilename(parent=self.root, title="Escolher a logo do projeto",
                                         filetypes=[("Imagens", "*.png *.jpg *.jpeg *.gif *.webp *.bmp")])
        if arq:
            with open(arq, "rb") as f:
                nome = J.salvar_arquivo(arq, f.read())
            J.acao_projeto("editar_projeto", {"id": pid, "logo": nome})
            self.montar()

    def editar_info(self, pid):
        p = J.achar_projeto(pid)
        atual = "\n".join(f"{i['rotulo']}: {i['valor']}" for i in p.get("info") or [])
        r = self._dialogo("Informações do projeto", campos=[
            ("info", "Uma por linha, no formato  Nome: valor   (ex.: Site: meusite.com)", atual, True)])
        if r is None:
            return
        itens = []
        for linha in r["info"].splitlines():
            if not linha.strip():
                continue
            rot, sep, val = linha.partition(":")
            itens.append({"rotulo": rot.strip(), "valor": val.strip()} if sep else {"rotulo": "", "valor": rot.strip()})
        J.acao_projeto("editar_projeto", {"id": pid, "info": itens})
        self.montar()

    def nova_parte(self, pid):
        nome = self._dialogo("Nova parte do projeto")
        if nome:
            xid = J.acao_projeto("criar_parte", {"id": pid, "nome": nome})
            self.ir("projeto", pid, xid)

    def renomear_parte(self, pid, parte):
        _p, x = J.achar_parte(pid, parte)
        nome = self._dialogo("Renomear parte", x["nome"]) if x else None
        if nome:
            J.acao_projeto("renomear_parte", {"id": pid, "parte": parte, "nome": nome})
            self.montar()

    def apagar_parte(self, pid, parte):
        _p, x = J.achar_parte(pid, parte)
        if x and self._dialogo("Apagar parte", confirmar=f"Apagar a parte “{x['nome']}” com tudo que tem nela?"):
            J.acao_projeto("apagar_parte", {"id": pid, "parte": parte})
            self.ir("projeto", pid)

    def editar_resumo_parte(self, pid, parte):
        _p, x = J.achar_parte(pid, parte)
        r = self._dialogo(f"Resumo — {x['nome']}",
                          campos=[("resumo", "O que é essa parte e como está indo", x.get("resumo", ""), True)])
        if r is not None:
            J.acao_projeto("editar_parte", {"id": pid, "parte": parte, "resumo": r["resumo"]})
            self.montar()

    def editar_progresso(self, pid, parte):
        _p, x = J.achar_parte(pid, parte)
        v = self._dialogo("Progresso (0 a 100)", "" if x.get("progresso") is None else str(x["progresso"]))
        if v is not None:
            J.acao_projeto("editar_parte", {"id": pid, "parte": parte, "progresso": v.strip().rstrip("%") or None})
            self.montar()

    def adicionar_bloco(self, pid, parte, tipo):
        if tipo == "imagem":
            from tkinter import filedialog
            arq = filedialog.askopenfilename(parent=self.root, title="Escolher imagem",
                                             filetypes=[("Imagens", "*.png *.jpg *.jpeg *.gif *.webp *.bmp")])
            if not arq:
                return
            r = self._dialogo("Nova imagem", campos=[("titulo", "Título", os.path.splitext(os.path.basename(arq))[0], False),
                                                     ("texto", "Descrição (opcional)", "", True)])
            if r is None:
                return
            with open(arq, "rb") as f:
                nome = J.salvar_arquivo(arq, f.read())
            J.acao_projeto("add_bloco", {"id": pid, "parte": parte, "tipo": "imagem", "arquivo": nome, **r})
        else:
            campos = {"texto": [("titulo", "Título", "", False), ("texto", "Texto", "", True)],
                      "link": [("titulo", "Nome do link", "", False), ("url", "Endereço (https://...)", "", False),
                               ("texto", "Observação (opcional)", "", True)],
                      "noticia": [("titulo", "Título da notícia", "", False), ("fonte", "Fonte (site/jornal)", "", False),
                                  ("data", "Data", time.strftime("%d/%m/%Y"), False),
                                  ("url", "Link da notícia", "", False), ("texto", "Resumo", "", True)]}[tipo]
            nomes = {"texto": "Novo texto", "link": "Novo link", "noticia": "Nova notícia"}
            r = self._dialogo(nomes[tipo], campos=campos)
            if not r or not any(r.values()):
                return
            J.acao_projeto("add_bloco", {"id": pid, "parte": parte, "tipo": tipo, **r})
        self.montar()

    def editar_bloco(self, pid, parte, b):
        campos = [("titulo", "Título", b.get("titulo", ""), False)]
        if b["tipo"] == "noticia":
            campos += [("fonte", "Fonte", b.get("fonte", ""), False), ("data", "Data", b.get("data", ""), False)]
        if b["tipo"] in ("noticia", "link"):
            campos.append(("url", "Endereço", b.get("url", ""), False))
        campos.append(("texto", "Texto", b.get("texto", ""), True))
        r = self._dialogo("Editar", campos=campos)
        if r is not None:
            J.acao_projeto("editar_bloco", {"id": pid, "parte": parte, "bloco": b["id"], **r})
            self.montar()

    def apagar_bloco(self, pid, parte, b):
        if self._dialogo("Apagar", confirmar=f"Apagar “{b.get('titulo') or b['tipo']}”?"):
            J.acao_projeto("apagar_bloco", {"id": pid, "parte": parte, "bloco": b["id"]})
            self.montar()

    def mover_bloco(self, pid, parte, b, direcao):
        J.acao_projeto("mover_bloco", {"id": pid, "parte": parte, "bloco": b["id"], "direcao": direcao})
        self.montar()

    def _status(self, texto):
        if texto == "pronto" and J._baixando["ativo"]:
            texto = f"baixando o cérebro novo: {J._baixando['pct']}%"
        elif texto == "pronto" and J.JOGO_ATIVO:
            texto = "🎮 jogo aberto: placa liberada"
        self.status_txt = texto
        T = self.T
        cor = T["ok"] if texto.startswith("pronto") else T["gravando"] if texto.startswith("ouvindo") else T["fraco"]
        try:
            self.lbl_status.configure(text="●  " + texto, fg=cor)
        except (tk.TclError, AttributeError):
            pass

    def trocar_tema(self):
        self.tema_nome = "claro" if self.tema_nome == "escuro" else "escuro"
        self.cfg["tema"] = self.tema_nome
        salvar_config(self.cfg)
        self.montar(completo=True)

    def alternar_voz(self):
        J.FALAR = not J.FALAR
        if not J.FALAR:
            J.parar_fala()
        self.cfg["falar"] = J.FALAR
        salvar_config(self.cfg)
        self._atualizar_chips()

    def alternar_escuta(self):
        novo = not J.ESCUTA_ATIVA
        if novo and J.whisper_model is None:
            self._status("o microfone ainda está carregando...")
            return
        J.ligar_escuta(novo)
        self.cfg["escuta"] = novo
        salvar_config(self.cfg)
        self._atualizar_chips()
        self._status("diga “Jarvis” pra falar comigo" if novo else "pronto")

    def escolher_voz(self):
        T = self.T
        top = tk.Toplevel(self.root, bg=T["bg"])
        top.title("Voz do Jarvis")
        top.transient(self.root)
        top.resizable(False, False)
        try:
            if WIN:
                top.iconbitmap(ICO)
        except Exception:
            pass
        top.geometry("540x10")
        tk.Label(top, text="Voz do Jarvis", font=self.f_titulo, fg=T["texto"], bg=T["bg"], anchor="w").pack(
            fill="x", padx=22, pady=(18, 2))
        tk.Label(top, text="Todas grátis. Clica em ▶ pra ouvir e em Usar pra escolher.", font=self.f_peq,
                 fg=T["fraco"], bg=T["bg"], anchor="w").pack(fill="x", padx=22, pady=(0, 10))

        def usar(v):
            J.VOZ = v
            self.cfg["voz"] = v
            salvar_config(self.cfg)
            self._atualizar_chips()
            top.destroy()
            self._status("voz trocada")

        for v, nome, desc in J.VOZES:
            atual = v == J.VOZ
            cor = T["bolha"] if atual else T["painel"]
            l = tk.Frame(top, bg=cor, highlightthickness=1, highlightbackground=T["borda"], padx=14, pady=10)
            l.pack(fill="x", padx=22, pady=3)
            self._pilula(l, "Usar", T["botao"], T["botao_txt"], lambda v=v: usar(v), fundo=cor).pack(side="right")
            self._pilula(l, "▶ Ouvir", cor, T["texto"],
                         lambda v=v: threading.Thread(target=J.testar_voz, args=(v,), daemon=True).start(),
                         fundo=cor).pack(side="right", padx=6)
            info = tk.Frame(l, bg=cor)
            info.pack(side="left", fill="x", expand=True)
            tk.Label(info, text=nome + ("   ✓ atual" if atual else ""), font=self.f_txt_b, fg=T["texto"], bg=cor,
                     anchor="w").pack(fill="x")
            tk.Label(info, text=desc, font=self.f_peq, fg=T["fraco"], bg=cor, anchor="w", justify="left",
                     wraplength=260).pack(fill="x")
        tk.Frame(top, bg=T["bg"], height=16).pack()
        top.bind("<Escape>", lambda e: top.destroy())
        top.geometry("")
        top.update_idletasks()
        top.geometry(f"540x{top.winfo_reqheight()}")
        x = self.root.winfo_rootx() + (self.root.winfo_width() - 540) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - top.winfo_reqheight()) // 3
        top.geometry(f"+{max(0, x)}+{max(0, y)}")
        barra_de_titulo_escura(top, self.tema_nome == "escuro")

    def alternar_18(self):
        J.MAIS18 = not J.MAIS18
        self.cfg["mais18"] = J.MAIS18
        salvar_config(self.cfg)
        self._atualizar_chips()
        self._status("modo 18+ ligado" if J.MAIS18 else "modo 18+ desligado")

    def alternar_tela(self):
        ordem = ["auto", "sempre", "nunca"]
        J.TELA = ordem[(ordem.index(J.TELA) + 1) % 3] if J.TELA in ordem else "auto"
        self.cfg["tela_modo"] = J.TELA
        salvar_config(self.cfg)
        self._atualizar_chips()

    def enviar(self):
        texto = self._texto()
        if not texto or self.view[0] != "chat":
            return
        if J.trava.locked():
            self._status("ainda respondendo...")
            return
        self.ent.delete("1.0", "end")
        self._altura_texto()
        J.parar_fala()
        self._desenhar("voce", texto)
        self._no_fim()
        ctx = self.view[1]
        pedido = J.entender_envio(texto)
        if pedido is not None:
            J.anotar(ctx, "voce", texto)
            self._whats_digitado(*pedido, ctx=ctx)
            return
        if (J._MUSICA.search(texto) or J._ABRIR.match(texto) or J._DESCANSA.match(texto)
                or J._SALVA_NUM.match(texto.strip().rstrip(".!"))):
            def rapido():
                r = J.comando_rapido(texto)
                if r:
                    J.anotar(ctx, "voce", texto)
                    J.anotar(ctx, "jarvis", r)
                    self.fila.put(("msg", {"texto": r}))
                    J.falar(r)
                else:
                    J.atender(texto, "pc", self.view[1])
            threading.Thread(target=rapido, daemon=True).start()
            return
        threading.Thread(target=J.atender, args=(texto, "pc", self.view[1]), daemon=True).start()

    def _whats_digitado(self, contato, texto, ctx=None):
        """'manda mensagem pro Fulano dizendo ...' escrito na janela.
        Se você já escreveu pra quem e o quê, manda direto (o seu pedido já é a confirmação)."""
        def dizer(t):
            self.fila.put(("msg", {"texto": t}))
            if ctx:
                J.anotar(ctx, "jarvis", t)

        if not contato:
            contato = self._dialogo("Mandar WhatsApp pra quem?")
            if not contato:
                return
        if not texto:
            r = self._dialogo(f"Mandar WhatsApp pro {contato}", ok="Enviar",
                              campos=[("texto", "Mensagem", "", True)])
            if not r or not r["texto"].strip():
                return dizer("Beleza, não mandei.")
            texto = r["texto"].strip()
        self._status(f"mandando pro {contato}...")

        def trabalho():
            dizer(J.mandar_whatsapp(contato, texto))
            self.fila.put(("status", {"texto": "pronto"}))
        threading.Thread(target=trabalho, daemon=True).start()

    def mic_apertou(self, _e=None):
        """Clica e fala: ele para sozinho quando você termina (ou clica de novo pra enviar na hora)."""
        if J.whisper_model is None:
            self._status("o microfone ainda está carregando...")
            return
        if self.gravando:                 # 2º clique = já terminei, pode enviar
            self.gravando = False
            return
        if J.trava.locked():
            return
        J.parar_fala()
        self.gravando = True
        self.btn_mic.pintar(self.T["gravando"], "#FFFFFF")
        self._status("ouvindo... pode falar (envia sozinho quando você parar)")

        def trabalho():
            J._gravando_manual.set()
            try:
                audio = J.gravar(lambda: self.gravando, parar_no_silencio=True)
            finally:
                J._gravando_manual.clear()
                self.gravando = False
                self.fila.put(("_mic_off", {}))
            J.processar_audio(audio)

        threading.Thread(target=trabalho, daemon=True).start()

    def mic_soltou(self, _e=None):
        pass                              # agora é clicar, não segurar

    # ================================================= eventos de outras threads
    def receber_evento(self, tipo, **dados):
        self.fila.put((tipo, dados))

    def _processar_fila(self):
        try:
            while True:
                tipo, d = self.fila.get_nowait()
                try:
                    self._tratar(tipo, d)
                except tk.TclError:
                    pass
        except queue.Empty:
            pass
        self.root.after(40, self._processar_fila)

    def _aviso(self, d):
        """Cartão no canto da janela com a mensagem do WhatsApp (some sozinho)."""
        T = self.T
        cores = {"urgente": T["gravando"], "importante": T["alerta"] if "alerta" in T else "#E0B860"}
        cor = cores.get(d.get("nivel"), T["fraco"])
        r = Redondo(self.root, T["bg"], T["painel"], raio=14, pad=(16, 12), borda=cor)
        topo = tk.Frame(r.dentro, bg=T["painel"])
        topo.pack(fill="x")
        tk.Label(topo, text=f"💬 WhatsApp · {d.get('nivel', '').upper()}", font=self.f_peq, fg=cor,
                 bg=T["painel"]).pack(side="left")
        x = tk.Label(topo, text="✕", font=self.f_peq, fg=T["fraco"], bg=T["painel"], cursor="hand2")
        x.pack(side="right", padx=(12, 0))
        x.bind("<Button-1>", lambda e: r.destroy())
        tk.Label(r.dentro, text=d.get("contato", ""), font=self.f_txt_b, fg=T["texto"], bg=T["painel"],
                 anchor="w").pack(fill="x", pady=(4, 0))
        tk.Label(r.dentro, text=d.get("resumo") or d.get("texto", ""), font=self.f_txt, fg=T["texto"],
                 bg=T["painel"], anchor="w", justify="left", wraplength=320).pack(fill="x")
        avisos = [w for w in self.root.place_slaves() if isinstance(w, Redondo)]
        r.place(relx=1.0, rely=1.0, x=-20, y=-20 - 110 * len(avisos), anchor="se")
        self.root.after(12000 if d.get("nivel") == "urgente" else 7000, lambda: r.winfo_exists() and r.destroy())

    def _cartao_confirmacao(self, d):
        """Confirmação de envio pedida por voz: dá pra editar o texto e clicar, ou responder 'sim'."""
        T = self.T
        self._fechar_confirmacao()
        r = Redondo(self.root, T["bg"], T["painel"], raio=16, pad=(18, 14), borda=T["ok"])
        tk.Label(r.dentro, text=f"💬  Mandar WhatsApp pro {d['contato']}?", font=self.f_txt_b, fg=T["texto"],
                 bg=T["painel"], anchor="w").pack(fill="x")
        tk.Label(r.dentro, text="Diga “sim” ou “não”, ou edite e clique.", font=self.f_peq, fg=T["fraco"],
                 bg=T["painel"], anchor="w").pack(fill="x", pady=(2, 6))
        caixa = tk.Text(r.dentro, height=3, width=46, wrap="word", bd=0, bg=T["bg"], fg=T["texto"],
                        insertbackground=T["texto"], font=self.f_txt, highlightthickness=1,
                        highlightbackground=T["borda"], padx=8, pady=6)
        caixa.insert("1.0", d["texto"])
        caixa.pack(fill="x")
        bts = tk.Frame(r.dentro, bg=T["painel"])
        bts.pack(fill="x", pady=(10, 0))

        def responder(ok):
            if J.confirmacao.get("evento") is not None:
                J.confirmacao["texto"] = caixa.get("1.0", "end").strip()
                J.confirmacao["ok"] = ok
                J.confirmacao["evento"].set()
            self._fechar_confirmacao()
        self._botao_texto(bts, "Enviar", lambda: responder(True), cheio=True).pack(side="right")
        self._botao_texto(bts, "Cancelar", lambda: responder(False)).pack(side="right", padx=6)
        r.place(relx=0.5, rely=1.0, y=-130, anchor="s")
        self._confirmacao_widget = r

    def _fechar_confirmacao(self):
        w = getattr(self, "_confirmacao_widget", None)
        if w is not None and w.winfo_exists():
            w.destroy()
        self._confirmacao_widget = None

    def _tratar(self, tipo, d):
        if tipo == "_imagem":
            return self._aplicar_imagem(d)
        if tipo == "_chips":
            if self.ent is not None:
                self._atualizar_chips()
            return
        if tipo == "confirmar_whats":
            return self._cartao_confirmacao(d)
        if tipo == "fechar_confirmacao":
            return self._fechar_confirmacao()
        if tipo == "whatsapp":
            return self._aviso(d)
        ctx = d.get("ctx")
        if tipo == "inicio":
            self.respondendo_ctx = ctx
            self.atual_txt = ""
            if self._no_chat(ctx):
                self.atual = self._desenhar("jarvis", "pensando…")
                self.atual.configure(fg=self.T["fraco"])
                self._no_fim()
        elif tipo == "token":
            self.atual_txt += d["texto"]
            if self.atual is not None and self._no_chat(ctx):
                self.atual.configure(text=self.atual_txt.replace("**", "").lstrip(), fg=self.T["texto"])
                self._no_fim()
        elif tipo == "fim":
            self.respondendo_ctx = None
            if self.atual is not None and self._no_chat(ctx):
                self.atual.configure(text=d["texto"] or "(sem resposta)", fg=self.T["texto"])
            self.atual = None
            self._status("pronto")
        elif tipo == "usuario":
            if d.get("origem") != "janela" and self._no_chat(ctx):
                self._desenhar("voce", d["texto"], d.get("origem"))
                self._no_fim()
        elif tipo == "ajustes":
            self.cfg["mais18"] = J.MAIS18
            salvar_config(self.cfg)
            try:
                self._atualizar_chips()
            except (tk.TclError, AttributeError):
                pass
        elif tipo == "conversas":
            self._preencher_recentes()
        elif tipo == "projetos":
            self._invalidar("projetos", "projeto")
            if self.view[0] in ("projetos", "projeto") and not self._tem_dialogo() \
                    and time.time() - getattr(self, "_construido_em", 0) > 0.5:
                self.root.after(100, self._remontar_mantendo_rolagem)
        elif tipo in ("whats_config", "whats_log"):
            self._invalidar("whats")
            if self.view[0] == "whats" and not self._tem_dialogo() \
                    and time.time() - getattr(self, "_construido_em", 0) > 0.5:
                self.root.after(100, self._remontar_mantendo_rolagem)
        elif tipo == "erro":
            if self.view[0] == "chat":
                self._desenhar("erro", d["texto"])
            self._status("erro")
        elif tipo == "status":
            t = d["texto"]
            if self.atual is not None and not self.atual_txt and t.startswith(("pesquisando", "lendo", "olhando")):
                self.atual.configure(text=t + "…", fg=self.T["fraco"])
            self._status("ouvindo... (F9)" if t == "ouvindo" else t)
        elif tipo == "info":
            self.info_txt = d["texto"]
            self.lbl_info.configure(text=d["texto"])
        elif tipo == "_mic_off":
            try:
                self.btn_mic.pintar(self.T["painel"], self.T["texto"])
            except tk.TclError:
                pass
        elif tipo == "msg":           # falas do Jarvis fora do chat normal (ex.: mandar WhatsApp)
            if self.view[0] == "chat" and self.cv is not None:
                self._desenhar("jarvis", d["texto"])
                self._no_fim()
            else:
                self._aviso({"nivel": "jarvis", "contato": "Jarvis", "texto": d["texto"]})


# ---------------------------------------------------------------- inicialização
def instalar_faltando(ev):
    """Instala (uma vez) as bibliotecas novas do requirements.txt que ainda não estão no PC."""
    try:
        import winrt.windows.media.control  # noqa: F401  (música tocando)
        import psutil  # noqa: F401  (ver se tem jogo aberto)
        return
    except Exception:
        pass
    if not WIN:
        return
    ev("status", texto="instalando o que falta (só na 1ª vez)...")
    py = os.path.join(os.path.dirname(sys.executable), "python.exe")
    try:
        subprocess.run([py if os.path.exists(py) else sys.executable, "-m", "pip", "install", "-q",
                        "--disable-pip-version-check", "-r", os.path.join(PASTA, "requirements.txt")],
                       creationflags=0x08000000, timeout=600)
    except Exception:
        pass


def ollama_rodando():
    try:
        J.checar_ollama()
        return True
    except SystemExit:
        return False


def iniciar_sistemas(jan):
    ev = jan.receber_evento
    # o servidor do celular sobe primeiro, pra o app não ficar "PC fora" enquanto o resto carrega
    chave = J.chave_do_app()
    try:
        J.iniciar_servidor(chave)
        ev("info", texto=f"📱 App do celular\n{J.meu_ip()}:{J.PORTA_APP}  ·  chave {chave}")
    except Exception as e:
        ev("info", texto=f"📱 O app do celular não vai conectar ({e}). Feche outro Jarvis aberto.")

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
            ev("erro", texto="Não consegui falar com o Ollama. Abra o Ollama e reinicie o Jarvis.")
            ev("status", texto="sem cérebro")
            return

    instalar_faltando(ev)
    if not J.preparar_modelo(ev):
        ev("erro", texto=f"Não consegui baixar o modelo {J.MODELO_PREFERIDO}. Confira a internet e reinicie o Jarvis.")
        ev("status", texto="sem cérebro")
        return
    threading.Thread(target=J.vigiar_jogos, daemon=True).start()
    ev("status", texto="carregando o microfone...")
    try:
        J.carregar_whisper()
    except Exception as e:
        ev("erro", texto=f"Não carreguei o reconhecimento de voz: {e}")

    threading.Thread(target=J.ouvir_tecla, daemon=True).start()

    time.sleep(6)          # dá tempo do vigia ver se já tem jogo aberto
    if not J.JOGO_ATIVO:
        ev("status", texto="aquecendo...")
        J.aquecer()
    if jan.cfg.get("escuta") and J.whisper_model is not None:
        J.ligar_escuta(True)
        jan.fila.put(("_chips", {}))
    if not J._baixando["ativo"]:
        ev("status", texto="🎮 jogo aberto: placa liberada" if J.JOGO_ATIVO else "pronto")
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
