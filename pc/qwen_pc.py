#!/usr/bin/env python3
"""
Converse pelo PC com o Qwen que roda no PocketPal do celular.
Só usa Python puro (sem instalar nada).

Uso:
    python qwen_pc.py
    python qwen_pc.py 192.168.0.15            (IP do celular)
    python qwen_pc.py 192.168.0.15 minhachave (IP + chave da API)

Comandos no chat:
    /web on | /web off   liga/desliga a pesquisa automática na internet
    /buscar <texto>      pesquisa na internet e pergunta pra IA sobre o resultado
    /limpar              apaga o histórico da conversa
    /sair                fecha
"""
import html
import json
import os
import re
import sys
import urllib.parse
import urllib.request

CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "qwen_pc.json")
SYSTEM = ("Você é um assistente útil. Responda em português do Brasil, de forma clara e direta. "
          "Quando receber resultados de pesquisa, use-os e diga de onde veio a informação.")


def load_config():
    try:
        with open(CONFIG, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_config(cfg):
    with open(CONFIG, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


def ask_ai(cfg, messages, max_tokens=512):
    body = json.dumps({
        "model": "local",
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": 0.7,
        "stream": False,
    }).encode("utf-8")
    req = urllib.request.Request(
        f"http://{cfg['ip']}:{cfg.get('port', 8080)}/v1/chat/completions",
        data=body, method="POST",
        headers={"Content-Type": "application/json", "Content-Length": str(len(body))},
    )
    if cfg.get("key"):
        req.add_header("Authorization", f"Bearer {cfg['key']}")
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"HTTP {e.code}: {detail}")
    text = data["choices"][0]["message"].get("content") or ""
    text = re.sub(r"(?s)<think>.*?</think>", "", text)
    text = re.sub(r"(?s)^.*</think>", "", text)
    return text.strip()


def web_search(query, max_results=4):
    url = "https://html.duckduckgo.com/html/?q=" + urllib.parse.quote(query[:200])
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120"})
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            page = r.read().decode("utf-8", "replace")
    except Exception as e:
        print(f"  (pesquisa falhou: {e})")
        return ""

    def strip(h):
        return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", h))).strip()

    titles = [strip(m) for m in re.findall(r'class="result__a"[^>]*>(.*?)</a>', page, re.S)]
    snippets = [strip(m) for m in re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', page, re.S)]
    links = re.findall(r'class="result__a"[^>]*href="([^"]+)"', page)
    out = []
    for i, (t, s) in enumerate(zip(titles, snippets)):
        if i >= max_results:
            break
        link = links[i] if i < len(links) else ""
        m = re.search(r"uddg=([^&]+)", link)
        if m:
            link = urllib.parse.unquote(m.group(1))
        out.append(f"- {t} ({link}): {s}")
    return "\n".join(out)


def looks_like_question(t):
    return "?" in t and len(t) >= 12


def set_address(cfg, addr):
    addr = addr.strip().replace("http://", "").rstrip("/")
    if addr.endswith("/v1"):
        addr = addr[:-3]
    if ":" in addr:
        addr, port = addr.split(":", 1)
        cfg["port"] = int(port.split("/")[0])
    cfg["ip"] = addr


def setup(cfg):
    args = sys.argv[1:]
    if args:
        set_address(cfg, args[0])
    if len(args) > 1:
        cfg["key"] = args[1]
    if not cfg.get("ip"):
        print("No PocketPal: Configurações > Local API server > ligue o servidor e o LAN.")
        print("Lá aparece um endereço tipo http://192.168.0.15:8080\n")
        set_address(cfg, input("IP do celular (ex: 192.168.0.15 ou 192.168.0.15:8080): "))
        if "key" not in cfg:
            cfg["key"] = input("Chave da API (Enter se não tiver): ").strip()
    cfg.setdefault("port", 8080)
    cfg.setdefault("web", True)
    save_config(cfg)


def main():
    cfg = load_config()
    setup(cfg)
    print(f"\nConectando em {cfg['ip']}:{cfg['port']}...")
    try:
        ask_ai(cfg, [{"role": "user", "content": "Responda só: ok"}], max_tokens=10)
        print("✅ Conectado ao Qwen do celular!")
    except Exception as e:
        print(f"❌ Não conectou: {e}")
        print("Confira: celular e PC no mesmo Wi-Fi, PocketPal aberto com o modelo carregado,")
        print("servidor e LAN ligados, e a chave igual. Pra trocar o IP: python qwen_pc.py NOVO_IP")
        return

    print("Comandos: /web on|off, /buscar <texto>, /limpar, /sair")
    print(f"Pesquisa automática na internet: {'ligada' if cfg['web'] else 'desligada'}\n")
    history = []
    while True:
        try:
            user = input("Você: ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            break
        if not user:
            continue
        if user == "/sair":
            break
        if user == "/limpar":
            history = []
            print("  (histórico apagado)\n")
            continue
        if user.startswith("/web"):
            cfg["web"] = user.endswith("on")
            save_config(cfg)
            print(f"  (pesquisa automática {'ligada' if cfg['web'] else 'desligada'})\n")
            continue

        system = SYSTEM
        forced = user.startswith("/buscar ")
        if forced:
            user = user[len("/buscar "):].strip()
        if forced or (cfg["web"] and looks_like_question(user)):
            print("  🔎 pesquisando...")
            found = web_search(user)
            if found:
                system += "\n\nResultados da internet:\n" + found

        history.append({"role": "user", "content": user})
        messages = [{"role": "system", "content": system}] + history[-10:]
        print("  ...pensando")
        try:
            reply = ask_ai(cfg, messages)
        except Exception as e:
            history.pop()
            print(f"  ❌ Erro: {e}\n")
            continue
        history.append({"role": "assistant", "content": reply})
        print(f"Qwen: {reply}\n")


if __name__ == "__main__":
    main()
