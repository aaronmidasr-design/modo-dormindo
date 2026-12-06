#!/usr/bin/env python3
"""
Janela do JARVIS no PC.

- Chat com o Jarvis (digite e aperte Enter)
- Botão 🎤: segure pra falar (o F9 continua funcionando)
- Botão 🔊/🔇: liga e desliga a voz dele
- 👁 Tela: AUTO (só olha quando a pergunta é sobre a tela), SEMPRE ou NUNCA
- Mostra também o que você manda pelo app do celular
"""
import json
import os
import queue
import threading
import tkinter as tk
from tkinter import font as tkfont

import jarvis as J

PASTA = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(PASTA, "jarvis_config.json")

# ---- cores ----
BG = "#0B1220"
PAINEL = "#111B2E"
CAMPO = "#16213A"
CIANO = "#27D3F5"
CIANO_ESC = "#1F4E66"
TEXTO = "#E6F1FF"
CINZA = "#7C8BA8"
VERMELHO = "#E5484D"
VERDE = "#2EBD85"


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


class Janela:
    def __init__(self, root):
        self.root = root
        self.fila = queue.Queue()
        self.cfg = carregar_config()
        J.FALAR = self.cfg.get("falar", True)
        J.TELA = self.cfg.get("tela_modo", "auto")
        self.gravando = False
        self.respondendo = False

        root.title("J.A.R.V.I.S.")
        root.geometry("560x720")
        root.minsize(420, 480)
        root.configure(bg=BG)

        base = tkfont.nametofont("TkDefaultFont").actual()["family"]
        self.f_titulo = tkfont.Font(family="Consolas", size=18, weight="bold")
        self.f_txt = tkfont.Font(family=base, size=11)
        self.f_peq = tkfont.Font(family=base, size=9)
        self.f_nome = tkfont.Font(family="Consolas", size=9, weight="bold")
        self.f_btn = tkfont.Font(family="Segoe UI Emoji", size=14)

        self._topo()
        self._chat()
        self._controles()
        self._entrada()

        root.bind("<Escape>", lambda e: self.parar_fala())
        root.after(50, self._processar_fila)
        self.adicionar("jarvis", "Iniciando os sistemas...")

    # ---------------- montagem ----------------
    def _topo(self):
        topo = tk.Frame(self.root, bg=BG)
        topo.pack(fill="x", padx=16, pady=(14, 4))
        tk.Label(topo, text="J.A.R.V.I.S.", font=self.f_titulo, fg=CIANO, bg=BG).pack(side="left")
        self.lbl_status = tk.Label(topo, text="● iniciando", font=self.f_peq, fg=CINZA, bg=BG)
        self.lbl_status.pack(side="right")
        self.lbl_info = tk.Label(self.root, text="", font=self.f_peq, fg=CINZA, bg=BG, anchor="w")
        self.lbl_info.pack(fill="x", padx=16)

    def _chat(self):
        quadro = tk.Frame(self.root, bg=PAINEL, highlightthickness=1, highlightbackground=CIANO_ESC)
        quadro.pack(fill="both", expand=True, padx=14, pady=8)
        self.txt = tk.Text(quadro, bg=PAINEL, fg=TEXTO, font=self.f_txt, wrap="word", bd=0,
                           padx=12, pady=10, insertbackground=TEXTO, cursor="arrow")
        sb = tk.Scrollbar(quadro, command=self.txt.yview)
        self.txt.configure(yscrollcommand=sb.set, state="disabled")
        sb.pack(side="right", fill="y")
        self.txt.pack(side="left", fill="both", expand=True)
        self.txt.tag_configure("nome_voce", foreground=CIANO, font=self.f_nome, spacing1=10)
        self.txt.tag_configure("nome_jarvis", foreground="#8BEFFF", font=self.f_nome, spacing1=10)
        self.txt.tag_configure("voce", foreground="#CFE9F5", lmargin1=8, lmargin2=8)
        self.txt.tag_configure("jarvis", foreground=TEXTO, lmargin1=8, lmargin2=8)
        self.txt.tag_configure("erro", foreground=VERMELHO, lmargin1=8, lmargin2=8)

    def _controles(self):
        linha = tk.Frame(self.root, bg=BG)
        linha.pack(fill="x", padx=14)
        self.btn_voz = self._botao(linha, "", self.alternar_voz)
        self.btn_voz.pack(side="left")
        self.btn_tela = self._botao(linha, "", self.alternar_tela)
        self.btn_tela.pack(side="left", padx=6)
        self._botao(linha, "⏹ Parar fala", self.parar_fala).pack(side="left")
        self._botao(linha, "🧹 Limpar", self.limpar).pack(side="right")
        self._atualizar_botoes()

    def _entrada(self):
        barra = tk.Frame(self.root, bg=BG)
        barra.pack(fill="x", padx=14, pady=(8, 14))
        self.btn_mic = tk.Label(barra, text="🎤", font=self.f_btn, bg=CIANO, fg=BG,
                                width=3, height=1, cursor="hand2")
        self.btn_mic.pack(side="left", ipady=4)
        self.btn_mic.bind("<ButtonPress-1>", self.mic_apertou)
        self.btn_mic.bind("<ButtonRelease-1>", self.mic_soltou)

        self.ent = tk.Entry(barra, bg=CAMPO, fg=TEXTO, insertbackground=CIANO, font=self.f_txt,
                            bd=0, highlightthickness=1, highlightbackground=CIANO_ESC,
                            highlightcolor=CIANO)
        self.ent.pack(side="left", fill="x", expand=True, padx=8, ipady=9)
        self.ent.bind("<Return>", lambda e: self.enviar())
        self.ent.focus_set()

        enviar = tk.Label(barra, text="➤", font=self.f_btn, bg=CIANO, fg=BG, width=3, cursor="hand2")
        enviar.pack(side="left", ipady=4)
        enviar.bind("<Button-1>", lambda e: self.enviar())

    def _botao(self, pai, texto, cmd):
        b = tk.Label(pai, text=texto, font=self.f_peq, bg=CAMPO, fg=TEXTO, padx=10, pady=6,
                     cursor="hand2")
        b.bind("<Button-1>", lambda e: cmd())
        return b

    def _atualizar_botoes(self):
        if J.FALAR:
            self.btn_voz.configure(text="🔊 Voz: LIGADA", bg=VERDE, fg=BG)
        else:
            self.btn_voz.configure(text="🔇 Voz: DESLIGADA", bg=CAMPO, fg=CINZA)
        rotulos = {"auto": ("👁 Tela: AUTO", CIANO_ESC, TEXTO),
                   "sempre": ("👁 Tela: SEMPRE", CIANO, BG),
                   "nunca": ("👁 Tela: NUNCA", CAMPO, CINZA)}
        t, bg, fg = rotulos.get(J.TELA, rotulos["auto"])
        self.btn_tela.configure(text=t, bg=bg, fg=fg)

    # ---------------- ações ----------------
    def alternar_voz(self):
        J.FALAR = not J.FALAR
        if not J.FALAR:
            J.parar_fala()
        self.cfg["falar"] = J.FALAR
        salvar_config(self.cfg)
        self._atualizar_botoes()

    def alternar_tela(self):
        ordem = ["auto", "sempre", "nunca"]
        J.TELA = ordem[(ordem.index(J.TELA) + 1) % 3] if J.TELA in ordem else "auto"
        self.cfg["tela_modo"] = J.TELA
        salvar_config(self.cfg)
        self._atualizar_botoes()

    def parar_fala(self):
        J.parar_fala()

    def limpar(self):
        J.historico.clear()
        self.txt.configure(state="normal")
        self.txt.delete("1.0", "end")
        self.txt.configure(state="disabled")
        self.adicionar("jarvis", "Conversa nova. O que manda?")

    def enviar(self):
        texto = self.ent.get().strip()
        if not texto:
            return
        if J.trava.locked():
            self.status("ainda respondendo...", CINZA)
            return
        self.ent.delete(0, "end")
        J.parar_fala()
        self.adicionar("voce", texto)
        threading.Thread(target=J.atender, args=(texto,), daemon=True).start()

    def mic_apertou(self, _e=None):
        if self.gravando or J.trava.locked() or J.whisper_model is None:
            return
        J.parar_fala()
        self.gravando = True
        self.btn_mic.configure(bg=VERMELHO)
        self.status("ouvindo... solte pra enviar", VERMELHO)

        def trabalho():
            audio = J.gravar(lambda: self.gravando)
            J.processar_audio(audio)

        threading.Thread(target=trabalho, daemon=True).start()

    def mic_soltou(self, _e=None):
        self.gravando = False
        self.btn_mic.configure(bg=CIANO)

    # ---------------- chat ----------------
    def adicionar(self, quem, texto, origem=None):
        self.txt.configure(state="normal")
        if quem == "voce":
            rot = "VOCÊ" + (f" ({origem})" if origem and origem != "janela" else "")
            self.txt.insert("end", rot + "\n", "nome_voce")
            self.txt.insert("end", texto + "\n", "voce")
        elif quem == "erro":
            self.txt.insert("end", "⚠ " + texto + "\n", "erro")
        else:
            self.txt.insert("end", "JARVIS\n", "nome_jarvis")
            self.txt.insert("end", texto + "\n", "jarvis")
        self.txt.configure(state="disabled")
        self.txt.see("end")

    def status(self, texto, cor=CINZA):
        self.lbl_status.configure(text="● " + texto, fg=cor)

    # eventos vêm de outras threads → fila → thread da janela
    def receber_evento(self, tipo, **dados):
        self.fila.put((tipo, dados))

    def _processar_fila(self):
        try:
            while True:
                tipo, d = self.fila.get_nowait()
                if tipo == "inicio":
                    self.respondendo = True
                    self.status("pensando...", CIANO)
                    self.txt.configure(state="normal")
                    self.txt.insert("end", "JARVIS\n", "nome_jarvis")
                    self.txt.configure(state="disabled")
                elif tipo == "token":
                    self.txt.configure(state="normal")
                    self.txt.insert("end", d["texto"], "jarvis")
                    self.txt.configure(state="disabled")
                    self.txt.see("end")
                elif tipo == "fim":
                    self.respondendo = False
                    self.txt.configure(state="normal")
                    self.txt.insert("end", "\n", "jarvis")
                    self.txt.configure(state="disabled")
                    self.status("pronto", VERDE)
                elif tipo == "usuario":
                    if d.get("origem") != "janela":
                        self.adicionar("voce", d["texto"], d.get("origem"))
                elif tipo == "erro":
                    self.adicionar("erro", d["texto"])
                    self.status("erro", VERMELHO)
                elif tipo == "status":
                    t = d["texto"]
                    cores = {"pronto": VERDE, "falando": CIANO, "ouvindo": VERMELHO, "entendendo": CIANO}
                    self.status(t if t != "ouvindo" else "ouvindo... (F9)", cores.get(t, CINZA))
                elif tipo == "info":
                    self.lbl_info.configure(text=d["texto"])
                elif tipo == "msg":
                    self.adicionar("jarvis", d["texto"])
        except queue.Empty:
            pass
        self.root.after(50, self._processar_fila)


def iniciar_sistemas(jan):
    """Carrega tudo em segundo plano pra janela abrir na hora."""
    ev = jan.receber_evento
    try:
        J.checar_ollama()
    except SystemExit:
        ev("erro", texto=f"O Ollama não está rodando ou o modelo {J.MODELO} não foi baixado. "
                         "Abra o Ollama e reinicie o Jarvis.")
        return
    ev("status", texto="carregando o ouvido...")
    try:
        J.carregar_whisper()
    except Exception as e:
        ev("erro", texto=f"Não carreguei o Whisper (microfone): {e}")

    chave = J.chave_do_app()
    try:
        J.iniciar_servidor(chave)
        ev("info", texto=f"📱 App do celular: {J.meu_ip()}:{J.PORTA_APP}   •   chave: {chave}")
    except Exception as e:
        ev("info", texto=f"📱 servidor do app não iniciou: {e}")

    try:
        threading.Thread(target=J.ouvir_tecla, daemon=True).start()
    except Exception:
        pass

    ev("status", texto="aquecendo o cérebro...")
    try:
        import urllib.request
        urllib.request.urlopen(urllib.request.Request(
            f"{J.OLLAMA}/api/generate",
            data=json.dumps({"model": J.MODELO, "prompt": "", "keep_alive": "30m"}).encode(),
            headers={"Content-Type": "application/json"}), timeout=180).read()
    except Exception:
        pass

    saudacao = f"Às suas ordens, {J.NOME}. Segure o 🎤 (ou F9) pra falar, ou digite aqui."
    ev("msg", texto=saudacao)
    ev("status", texto="pronto")
    if J.FALAR:
        J.falar(f"Às suas ordens, {J.NOME}.")


def main():
    root = tk.Tk()
    jan = Janela(root)
    J.evento = jan.receber_evento
    # o que for digitado na janela não precisa aparecer de novo
    threading.Thread(target=iniciar_sistemas, args=(jan,), daemon=True).start()
    root.mainloop()
    os._exit(0)


if __name__ == "__main__":
    main()
