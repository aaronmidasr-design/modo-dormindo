#!/usr/bin/env python3
"""
JARVIS — assistente de voz que enxerga a sua tela.

- Segure F9 e fale. Solte pra ele responder (em voz).
- Ou digite a pergunta no terminal e aperte Enter.
- Quando a pergunta é sobre a tela, ele tira um print e olha:
  "o que é esse erro?", "resume esse texto", "o que eu clico aqui?".
- Sabe a data e a hora e pesquisa na internet quando precisa.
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
TELA = "auto"                        # "auto" = só olha a tela quando a pergunta é sobre ela
                                     # "sempre" = print em toda pergunta, "nunca" = nunca
LARGURA_PRINT = 1280                 # print menor = resposta mais rápida
FALAR = True                         # False = só escreve, não fala
NOME = "Aaron"
PORTA_APP = 8765                     # porta pro app do celular se conectar
# =========================================================

DIAS = ["segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira", "sábado", "domingo"]
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]


def agora_por_extenso():
    import datetime
    a = datetime.datetime.now()
    return f"{DIAS[a.weekday()]}, {a.day} de {MESES[a.month - 1]} de {a.year}, {a.hour:02d}:{a.minute:02d}"


def system_prompt(com_tela):
    p = (
        f"Você é o JARVIS, assistente pessoal do {NOME}, como o JARVIS do Homem de Ferro. "
        "Você é um assistente GERAL: conversa sobre qualquer assunto, responde perguntas, "
        "dá ideias, ajuda com código, estudos, notícias, contas, planos, o que for. "
        "Fale em português do Brasil, de forma natural, direta e com um toque de bom humor. "
        f"Agora é {agora_por_extenso()} (horário do PC do {NOME}, no Brasil). "
        "Suas respostas podem ser LIDAS EM VOZ ALTA: não use markdown, listas, asteriscos, emojis "
        "nem blocos de código; use frases curtas (no máximo 3 ou 4, a não ser que peçam detalhes). "
        "Você tem a ferramenta pesquisar_na_internet: USE-A sempre que a pergunta envolver notícias, "
        "acontecimentos recentes, preços, clima, resultados de jogos, lançamentos, pessoas, lugares, "
        "horários de lojas ou qualquer fato que você não tenha certeza ou que possa ter mudado. "
        "Depois de pesquisar, responda com base nos resultados e diga de onde veio a informação. "
        "Use ler_pagina se precisar de mais detalhes de um link dos resultados. "
        "Nunca invente; se não souber e não achar, diga isso. "
        "Responda SEMPRE à última mensagem do usuário. Não repita uma resposta que você já deu: "
        "se a pergunta for parecida, traga algo novo ou mais detalhado."
    )
    if com_tela:
        p += (" Junto com a pergunta vai um print da tela atual do PC. Use-o só para o que a "
              "pergunta pedir sobre a tela; não descreva a tela se não pediram.")
    else:
        p += (" Você consegue ver a tela do PC quando a pergunta é sobre ela, mas nesta "
              "pergunta não há print; não diga que só pode ajudar com a tela.")
    return p


PALAVRAS_TELA = re.compile(
    r"\b(tela|telas|screen|print|printscreen|monitor|janela|janelas|aba|abas|"
    r"(no|do|meu) (pc|computador|notebook)|(t[oô]|estou|t[aá]) vendo|aberto no|aparecendo|clico|clicar)\b",
    re.IGNORECASE)


def precisa_tela(pergunta, tela):
    """tela: True/None = automático, 'sempre', 'nunca' ou False."""
    modo = TELA if tela in (None, True) else tela
    if modo is False or modo == "nunca":
        return False
    if modo == "sempre":
        return True
    return bool(PALAVRAS_TELA.search(pergunta))


# ---------------------------- INTERNET ----------------------------
FERRAMENTAS = [
    {"type": "function", "function": {
        "name": "pesquisar_na_internet",
        "description": "Pesquisa na internet (DuckDuckGo) e devolve os principais resultados com "
                       "título, link e resumo. Use para qualquer informação atual ou que você não sabe.",
        "parameters": {"type": "object", "properties": {
            "consulta": {"type": "string", "description": "O que pesquisar, de forma curta e específica"}},
            "required": ["consulta"]}}},
    {"type": "function", "function": {
        "name": "ler_pagina",
        "description": "Abre um link e devolve o texto principal da página (resumido).",
        "parameters": {"type": "object", "properties": {
            "url": {"type": "string", "description": "Endereço completo da página (http...)"}},
            "required": ["url"]}}},
]

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"


def _baixar(url, timeout=12):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def _limpar_html(h):
    import html as _html
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h))).strip()


def pesquisar_na_internet(consulta, max_res=5):
    import urllib.parse
    q = urllib.parse.quote(consulta[:200])
    try:
        pagina = _baixar(f"https://html.duckduckgo.com/html/?q={q}&kl=br-pt")
    except Exception as e:
        return f"A pesquisa falhou: {e}"
    titulos = re.findall(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', pagina, re.S)
    resumos = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', pagina, re.S)
    saida = []
    for i, (link, titulo) in enumerate(titulos[:max_res]):
        m = re.search(r"uddg=([^&]+)", link)
        if m:
            link = urllib.parse.unquote(m.group(1))
        resumo = _limpar_html(resumos[i]) if i < len(resumos) else ""
        saida.append(f"{i + 1}. {_limpar_html(titulo)} — {link}\n   {resumo}")
    return "\n".join(saida) if saida else "Nenhum resultado encontrado."


def ler_pagina(url, max_chars=3500):
    if not url.startswith("http"):
        return "Link inválido."
    try:
        h = _baixar(url, timeout=15)
    except Exception as e:
        return f"Não consegui abrir a página: {e}"
    h = re.sub(r"(?is)<(script|style|noscript|header|footer|nav|svg)[^>]*>.*?</\1>", " ", h)
    return _limpar_html(h)[:max_chars]


def executar_ferramenta(nome, args):
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except Exception:
            args = {}
    if nome == "pesquisar_na_internet":
        c = str(args.get("consulta", "")).strip()
        evento("status", texto=f"pesquisando: {c[:40]}")
        print(f"\n  🔎 pesquisando: {c}")
        return pesquisar_na_internet(c)
    if nome == "ler_pagina":
        u = str(args.get("url", "")).strip()
        evento("status", texto="lendo página...")
        print(f"\n  📄 lendo: {u}")
        return ler_pagina(u)
    return "Ferramenta desconhecida."

trava = threading.Lock()


def _nada(*a, **k):
    pass


# A janela (jarvis_janela.py) troca isso por uma função que atualiza a tela.
# Tipos: inicio, token(texto), fim(texto), usuario(texto, origem), status(texto), erro(texto)
evento = _nada
historico = []          # o que vai pro modelo: {role, content}
registro = []           # o que aparece na tela: {quem, texto, origem, hora}
CONVERSA_ARQ = os.path.join(os.path.dirname(os.path.abspath(__file__)), "conversa.json")
PASTA_CONVERSAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "conversas")
_trava_arquivo = threading.Lock()


def carregar_conversa():
    registro.clear()
    historico.clear()
    try:
        with open(CONVERSA_ARQ, encoding="utf-8") as f:
            registro.extend(json.load(f))
    except Exception:
        return
    for r in registro:
        if r.get("quem") in ("voce", "jarvis"):
            historico.append({"role": "user" if r["quem"] == "voce" else "assistant", "content": r["texto"]})


def salvar_conversa():
    with _trava_arquivo:
        try:
            tmp = CONVERSA_ARQ + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(registro, f, ensure_ascii=False, indent=1)
            os.replace(tmp, CONVERSA_ARQ)
        except Exception as e:
            print(f"  (não consegui salvar a conversa: {e})")


def nova_conversa():
    """Arquiva a conversa atual em conversas/ e começa outra."""
    if registro:
        try:
            os.makedirs(PASTA_CONVERSAS, exist_ok=True)
            nome = time.strftime("%Y-%m-%d_%H-%M-%S") + ".json"
            with open(os.path.join(PASTA_CONVERSAS, nome), "w", encoding="utf-8") as f:
                json.dump(registro, f, ensure_ascii=False, indent=1)
        except Exception:
            pass
    registro.clear()
    historico.clear()
    salvar_conversa()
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


_sem_ferramentas = False   # vira True se o modelo não aceitar ferramentas


def _chamar_ollama(mensagens, usar_ferramentas):
    """Faz uma chamada com streaming. Devolve (texto, tool_calls)."""
    corpo = {
        "model": MODELO,
        "messages": mensagens,
        "stream": True,
        "keep_alive": "30m",
        "options": {"num_ctx": 8192, "temperature": 0.7, "repeat_penalty": 1.15},
    }
    if usar_ferramentas:
        corpo["tools"] = FERRAMENTAS
    req = urllib.request.Request(f"{OLLAMA}/api/chat", data=json.dumps(corpo).encode(),
                                 headers={"Content-Type": "application/json"})
    texto, chamadas = "", []
    try:
        r = urllib.request.urlopen(req, timeout=300)
    except urllib.error.HTTPError as e:
        detalhe = e.read().decode("utf-8", "replace")
        raise RuntimeError(f"Ollama HTTP {e.code}: {detalhe[:300]}")
    with r:
        for linha in r:
            if not linha.strip():
                continue
            parte = json.loads(linha)
            if "error" in parte:
                raise RuntimeError(parte["error"])
            msg = parte.get("message", {})
            if msg.get("tool_calls"):
                chamadas.extend(msg["tool_calls"])
            pedaco = msg.get("content", "")
            if pedaco:
                texto += pedaco
                evento("token", texto=pedaco)
                print(pedaco, end="", flush=True)
            if parte.get("done"):
                break
    return texto, chamadas


def perguntar_ia(pergunta, tela=None, origem="pc"):
    global _sem_ferramentas
    com_tela = precisa_tela(pergunta, tela)
    msg = {"role": "user", "content": pergunta}
    if com_tela:
        try:
            evento("status", texto="olhando a tela...")
            msg["images"] = [print_da_tela()]
        except Exception as e:
            com_tela = False
            print(f"  (não consegui tirar print: {e})")

    mensagens = [{"role": "system", "content": system_prompt(com_tela)}] + historico[-12:] + [msg]
    evento("inicio")
    evento("status", texto="pensando...")
    print("JARVIS: ", end="", flush=True)

    resposta = ""
    for _rodada in range(4):
        usar = not _sem_ferramentas and _rodada < 3
        try:
            texto, chamadas = _chamar_ollama(mensagens, usar)
        except RuntimeError as e:
            if usar and "tool" in str(e).lower():
                _sem_ferramentas = True          # modelo sem suporte a ferramentas
                print("  (esse modelo não aceita ferramentas; seguindo sem pesquisa)")
                texto, chamadas = _chamar_ollama(mensagens, False)
            else:
                raise
        resposta += texto
        if not chamadas:
            break
        mensagens.append({"role": "assistant", "content": texto, "tool_calls": chamadas})
        for c in chamadas:
            f = c.get("function", {})
            resultado = executar_ferramenta(f.get("name", ""), f.get("arguments", {}))
            mensagens.append({"role": "tool", "content": resultado, "tool_name": f.get("name", "")})
        evento("status", texto="pensando...")

    print("\n")
    resposta = limpar(resposta)
    evento("fim", texto=resposta)
    # guarda só o texto no histórico (sem as imagens, pra não pesar)
    historico.append({"role": "user", "content": pergunta})
    historico.append({"role": "assistant", "content": resposta})
    hora = time.strftime("%H:%M")
    registro.append({"quem": "voce", "texto": pergunta, "origem": origem, "hora": hora})
    registro.append({"quem": "jarvis", "texto": resposta, "origem": origem, "hora": hora})
    salvar_conversa()
    return resposta


# ---------------------------- VOZ (falar) ----------------------------
def falar(texto):
    if not FALAR or not texto:
        return
    falando.set()
    evento("status", texto="falando")
    try:
        try:
            _falar_edge(texto)
        except Exception as e:
            print(f"  (voz online falhou: {e} — usando a voz do Windows)")
            _falar_windows(texto)
    finally:
        falando.clear()
        evento("status", texto="pronto")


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
    return gravar(lambda: keyboard.is_pressed(TECLA))


def gravar(continuar):
    """Grava do microfone enquanto continuar() for True."""
    import numpy as np
    import sounddevice as sd
    pedacos = []

    def cb(indata, frames, t, status):
        pedacos.append(indata.copy())

    with sd.InputStream(samplerate=16000, channels=1, dtype="float32", callback=cb):
        while continuar():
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
                return self._json(200, {"ok": True, "modelo": MODELO, "nome": NOME})
            if self.path == "/conversa":
                if not self._autorizado():
                    return self._json(401, {"erro": "chave errada"})
                return self._json(200, {"mensagens": registro[-200:]})
            self._json(404, {"erro": "não existe"})

        def do_POST(self):
            if self.path == "/nova":
                if not self._autorizado():
                    return self._json(401, {"erro": "chave errada"})
                if not trava.acquire(timeout=30):
                    return self._json(503, {"erro": "ocupado"})
                try:
                    nova_conversa()
                    evento("nova")
                finally:
                    trava.release()
                return self._json(200, {"ok": True})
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
                nova_conversa()
            if not trava.acquire(timeout=120):
                return self._json(503, {"erro": "ocupado respondendo outra coisa"})
            try:
                print(f"\nVocê (celular): {texto}")
                evento("usuario", texto=texto, origem="celular")
                resposta = perguntar_ia(texto, tela=None if dados.get("tela", True) else "nunca",
                                        origem="celular")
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
def atender(pergunta, origem="pc"):
    if not trava.acquire(blocking=False):
        print("  (calma, ainda tô respondendo a anterior)")
        return
    try:
        resposta = perguntar_ia(pergunta, origem=origem)
        falar(resposta)
    except urllib.error.URLError as e:
        print(f"\n❌ Não achei o Ollama ({e}). Ele está aberto? Rode: ollama serve")
        evento("erro", texto=f"Não achei o Ollama. Ele está aberto? ({e})")
    except Exception as e:
        print(f"\n❌ Erro: {e}")
        evento("erro", texto=str(e))
    finally:
        trava.release()
        if not falando.is_set():
            evento("status", texto="pronto")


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
        evento("status", texto="ouvindo")
        audio = gravar_enquanto_segura()
        processar_audio(audio)


def processar_audio(audio):
    if audio is None:
        print("  (muito curto, segura a tecla enquanto fala)")
        evento("status", texto="pronto")
        return
    evento("status", texto="entendendo")
    texto = transcrever(audio)
    if not texto:
        print("  (não entendi nada)")
        evento("status", texto="pronto")
        return
    print(f"Você (voz): {texto}")
    evento("usuario", texto=texto, origem="voz")
    threading.Thread(target=atender, args=(texto, "voz"), daemon=True).start()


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
    carregar_conversa()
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
            nova_conversa()
            print("  (conversa nova)\n")
            continue
        atender(texto)
    print("Até mais.")


if __name__ == "__main__":
    main()
