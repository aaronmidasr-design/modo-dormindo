#!/usr/bin/env python3
"""
JARVIS — assistente de voz que enxerga a sua tela.

- Segure F9 e fale. Solte pra ele responder (em voz).
- Ou digite a pergunta no terminal e aperte Enter.
- Toda pergunta vai junto com um print da tela, então dá pra perguntar
  "o que é esse erro?", "resume esse texto", "o que eu clico aqui?".
- Apertar F9 enquanto ele fala corta a fala.

Roda 100% no seu PC: Whisper (ouvir) + Ollama/Qwen3-VL (ver e pensar).
A voz usa o edge-tts (precisa de internet); sem internet ele usa a voz do Windows.
"""
import asyncio
import base64
import io
import json
import os
import re
import secrets
import socket
import sys
import tempfile
import threading
import time
import urllib.request

# ===================== CONFIGURAÇÕES =====================
MODELO = "qwen3-vl:4b-instruct"     # troque por "qwen3-vl:8b-instruct" se ficar com VRAM sobrando
OLLAMA = "http://localhost:11434"
TECLA = "f9"                         # segure pra falar
VOZ = "pt-BR-AntonioNeural"          # ou "pt-BR-FranciscaNeural" (voz feminina)
WHISPER = "small"                    # "base" = mais rápido, "medium" = entende melhor
WHISPER_DEVICE = "cpu"               # "cuda" se tiver CUDA/cuDNN instalados
MANDAR_TELA = True                   # manda print da tela junto com cada pergunta
LARGURA_PRINT = 1280                 # print menor = resposta mais rápida
FALAR = True                         # False = só escreve, não fala
NOME = "Noname"
PORTA_APP = 8765                     # porta pro app do celular se conectar
# =========================================================

SYSTEM = (
    f"Você é o JARVIS, assistente pessoal do {NOME}. Fale em português do Brasil, "
    "de forma natural, direta e com um toque de bom humor, como o JARVIS do Homem de Ferro. "
    "Suas respostas vão ser LIDAS EM VOZ ALTA: não use markdown, listas, asteriscos, emojis "
    "nem blocos de código; use frases curtas (no máximo 3 ou 4, a não ser que peçam detalhes). "
    "Junto com cada pergunta você recebe um print da tela atual do PC. Use o print quando a "
    "pergunta tiver a ver com o que está na tela; se não tiver, ignore o print e não comente sobre ele. "
    "Se não souber ou não der pra ver direito, diga isso em vez de inventar."
)

trava = threading.Lock()
historico = []
falando = threading.Event()
whisper_model = None


# ---------------------------- TELA ----------------------------
def print_da_tela():
    import mss
    from PIL import Image
    with mss.mss() as sct:
        mon = sct.monitors[1]  # monitor principal
        shot = sct.grab(mon)
        img = Image.frombytes("RGB", shot.size, shot.rgb)
    if img.width > LARGURA_PRINT:
        h = int(img.height * LARGURA_PRINT / img.width)
        img = img.resize((LARGURA_PRINT, h), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=75)
    return base64.b64encode(buf.getvalue()).decode()


# ---------------------------- IA ----------------------------
def limpar(texto):
    texto = re.sub(r"(?s)<think>.*?</think>", "", texto)
    texto = re.sub(r"(?s)^.*</think>", "", texto)
    texto = re.sub(r"[*_#`]+", "", texto)
    return texto.strip()


def perguntar_ia(pergunta, tela=None):
    msg = {"role": "user", "content": pergunta}
    if MANDAR_TELA if tela is None else tela:
        try:
            msg["images"] = [print_da_tela()]
        except Exception as e:
            print(f"  (não consegui tirar print: {e})")

    mensagens = [{"role": "system", "content": SYSTEM}] + historico[-8:] + [msg]
    body = json.dumps({
        "model": MODELO,
        "messages": mensagens,
        "stream": True,
        "keep_alive": "30m",
        "options": {"num_ctx": 8192, "temperature": 0.6},
    }).encode()
    req = urllib.request.Request(f"{OLLAMA}/api/chat", data=body,
                                 headers={"Content-Type": "application/json"})
    resposta = ""
    print("JARVIS: ", end="", flush=True)
    with urllib.request.urlopen(req, timeout=300) as r:
        for linha in r:
            if not linha.strip():
                continue
            parte = json.loads(linha)
            if "error" in parte:
                raise RuntimeError(parte["error"])
            pedaco = parte.get("message", {}).get("content", "")
            resposta += pedaco
            print(pedaco, end="", flush=True)
            if parte.get("done"):
                break
    print("\n")
    resposta = limpar(resposta)
    # guarda só o texto no histórico (sem as imagens, pra não pesar)
    historico.append({"role": "user", "content": pergunta})
    historico.append({"role": "assistant", "content": resposta})
    return resposta


# ---------------------------- VOZ (falar) ----------------------------
def falar(texto):
    if not FALAR or not texto:
        return
    falando.set()
    try:
        try:
            _falar_edge(texto)
        except Exception as e:
            print(f"  (voz online falhou: {e} — usando a voz do Windows)")
            _falar_windows(texto)
    finally:
        falando.clear()


def _falar_edge(texto):
    import edge_tts
    import pygame
    arq = os.path.join(tempfile.gettempdir(), "jarvis_fala.mp3")
    asyncio.run(edge_tts.Communicate(texto, VOZ, rate="+8%").save(arq))
    if not pygame.mixer.get_init():
        pygame.mixer.init()
    pygame.mixer.music.load(arq)
    pygame.mixer.music.play()
    while pygame.mixer.music.get_busy():
        if not falando.is_set():          # alguém mandou parar
            pygame.mixer.music.stop()
            break
        time.sleep(0.05)
    pygame.mixer.music.unload()


def _falar_windows(texto):
    import pyttsx3
    eng = pyttsx3.init()
    for v in eng.getProperty("voices"):
        if "pt" in (v.id + v.name).lower() or "brazil" in v.name.lower():
            eng.setProperty("voice", v.id)
            break
    eng.say(texto)
    eng.runAndWait()


def parar_fala():
    falando.clear()


# ---------------------------- VOZ (ouvir) ----------------------------
def carregar_whisper():
    global whisper_model
    from faster_whisper import WhisperModel
    try:
        tipo = "float16" if WHISPER_DEVICE == "cuda" else "int8"
        whisper_model = WhisperModel(WHISPER, device=WHISPER_DEVICE, compute_type=tipo)
    except Exception as e:
        print(f"  (Whisper na GPU falhou: {e} — usando CPU)")
        whisper_model = WhisperModel(WHISPER, device="cpu", compute_type="int8")


def gravar_enquanto_segura():
    import keyboard
    import numpy as np
    import sounddevice as sd
    pedacos = []

    def cb(indata, frames, t, status):
        pedacos.append(indata.copy())

    with sd.InputStream(samplerate=16000, channels=1, dtype="float32", callback=cb):
        while keyboard.is_pressed(TECLA):
            time.sleep(0.02)
    if not pedacos:
        return None
    audio = np.concatenate(pedacos)[:, 0]
    return audio if len(audio) > 16000 * 0.4 else None   # menos de 0,4 s = ignorado


def transcrever(audio):
    segs, _ = whisper_model.transcribe(audio, language="pt", beam_size=1, vad_filter=True)
    return " ".join(s.text for s in segs).strip()


# ---------------------------- SERVIDOR PRO APP DO CELULAR ----------------------------
CHAVE_ARQ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "chave_do_app.txt")


def chave_do_app():
    try:
        with open(CHAVE_ARQ, encoding="utf-8") as f:
            k = f.read().strip()
            if k:
                return k
    except Exception:
        pass
    k = secrets.token_hex(4)
    with open(CHAVE_ARQ, "w", encoding="utf-8") as f:
        f.write(k)
    return k


def meu_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def iniciar_servidor(chave):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        def _json(self, code, obj):
            b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def _autorizado(self):
            return secrets.compare_digest(self.headers.get("X-Chave", ""), chave)

        def do_GET(self):
            if self.path == "/ping":
                if not self._autorizado():
                    return self._json(401, {"erro": "chave errada"})
                return self._json(200, {"ok": True, "modelo": MODELO})
            self._json(404, {"erro": "não existe"})

        def do_POST(self):
            if self.path != "/chat":
                return self._json(404, {"erro": "não existe"})
            if not self._autorizado():
                return self._json(401, {"erro": "chave errada"})
            try:
                n = int(self.headers.get("Content-Length", "0"))
                dados = json.loads(self.rfile.read(n) or b"{}")
                texto = str(dados.get("texto", "")).strip()
            except Exception:
                return self._json(400, {"erro": "pedido inválido"})
            if not texto:
                return self._json(400, {"erro": "texto vazio"})
            if dados.get("limpar"):
                historico.clear()
            if not trava.acquire(timeout=120):
                return self._json(503, {"erro": "ocupado respondendo outra coisa"})
            try:
                print(f"\nVocê (celular): {texto}")
                resposta = perguntar_ia(texto, tela=bool(dados.get("tela", True)))
                if dados.get("falar_no_pc"):
                    threading.Thread(target=falar, args=(resposta,), daemon=True).start()
                self._json(200, {"resposta": resposta})
            except Exception as e:
                self._json(500, {"erro": str(e)})
            finally:
                trava.release()

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("0.0.0.0", PORTA_APP), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()


# ---------------------------- LOOP ----------------------------
def atender(pergunta):
    if not trava.acquire(blocking=False):
        print("  (calma, ainda tô respondendo a anterior)")
        return
    try:
        resposta = perguntar_ia(pergunta)
        falar(resposta)
    except urllib.error.URLError as e:
        print(f"\n❌ Não achei o Ollama ({e}). Ele está aberto? Rode: ollama serve")
    except Exception as e:
        print(f"\n❌ Erro: {e}")
    finally:
        trava.release()


def ouvir_tecla():
    import keyboard
    while True:
        keyboard.wait(TECLA)
        if falando.is_set():               # F9 durante a fala = cala a boca
            parar_fala()
            while keyboard.is_pressed(TECLA):
                time.sleep(0.05)
            continue
        if trava.locked():
            continue
        print("\n🎙️  ouvindo... (solte a tecla quando terminar)")
        audio = gravar_enquanto_segura()
        if audio is None:
            print("  (muito curto, segura a tecla enquanto fala)")
            continue
        texto = transcrever(audio)
        if not texto:
            print("  (não entendi nada)")
            continue
        print(f"Você (voz): {texto}")
        threading.Thread(target=atender, args=(texto,), daemon=True).start()


def checar_ollama():
    try:
        with urllib.request.urlopen(f"{OLLAMA}/api/tags", timeout=5) as r:
            nomes = [m["name"] for m in json.load(r).get("models", [])]
    except Exception:
        print("❌ O Ollama não está rodando. Abra o app do Ollama (ou rode 'ollama serve') e tente de novo.")
        sys.exit(1)
    if not any(n == MODELO or n.startswith(MODELO + ":") for n in nomes):
        print(f"❌ O modelo {MODELO} não está baixado. Rode: ollama pull {MODELO}")
        sys.exit(1)


def main():
    print("=" * 52)
    print("  J.A.R.V.I.S. — iniciando")
    print("=" * 52)
    checar_ollama()
    print("• Ollama OK")
    print("• Carregando o ouvido (Whisper)... na primeira vez ele baixa o modelo")
    carregar_whisper()
    print("• Esquentando o cérebro...")
    try:
        urllib.request.urlopen(urllib.request.Request(
            f"{OLLAMA}/api/generate",
            data=json.dumps({"model": MODELO, "prompt": "", "keep_alive": "30m"}).encode(),
            headers={"Content-Type": "application/json"}), timeout=180).read()
    except Exception:
        pass

    threading.Thread(target=ouvir_tecla, daemon=True).start()

    chave = chave_do_app()
    try:
        iniciar_servidor(chave)
        print(f"\n📱 App do celular → Endereço: {meu_ip()}:{PORTA_APP}   Chave: {chave}")
        print("   (celular e PC no mesmo Wi-Fi; se o Windows perguntar do firewall, permita em 'Redes privadas')")
    except Exception as e:
        print(f"  (servidor do app não iniciou: {e})")
    print(f"\n✅ Pronto! Segure {TECLA.upper()} e fale, ou digite aqui. ('sair' fecha, 'limpar' esquece a conversa)\n")
    threading.Thread(target=falar, args=(f"Às suas ordens, {NOME}.",), daemon=True).start()

    while True:
        try:
            texto = input().strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not texto:
            continue
        if texto.lower() in ("sair", "exit", "quit"):
            break
        if texto.lower() == "limpar":
            historico.clear()
            print("  (conversa esquecida)\n")
            continue
        atender(texto)
    print("Até mais.")


if __name__ == "__main__":
    main()
