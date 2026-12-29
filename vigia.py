"""Lê canais públicos do Telegram e avisa quando uma busca armada aparece."""
import html
import json
import os
import re
import sys
import unicodedata
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ESTADO = Path("estado/estado.json")
BRASILIA = timezone(timedelta(hours=-3))


def baixar(url, dados=None):
    req = urllib.request.Request(url, data=dados, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as resposta:
        return resposta.read().decode("utf-8", "replace")


def normalizar(texto):
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sem_acento.lower()


def limpar(trecho):
    # Preço riscado é o preço antigo: sai antes de ler o texto.
    trecho = re.sub(r"<(s|del|strike)\b[^>]*>.*?</\1>", " ", trecho, flags=re.S)
    trecho = re.sub(r"<br\s*/?>", "\n", trecho)
    return html.unescape(re.sub(r"<[^>]+>", "", trecho)).strip()


def extrair_mensagens(pagina):
    mensagens = []
    for bloco in re.split(r'(?=data-post=")', pagina)[1:]:
        ident = re.match(r'data-post="[^"/]+/(\d+)"', bloco)
        if not ident:
            continue
        corpo = re.search(r'class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', bloco, re.S)
        hora = re.search(r'<time datetime="([^"]+)"', bloco)
        links = re.findall(r'href="(https?://(?!t\.me)[^"]+)"', corpo.group(1) if corpo else "")
        mensagens.append({
            "id": int(ident.group(1)),
            "texto": limpar(corpo.group(1)) if corpo else "",
            "hora": hora.group(1) if hora else None,
            "link": html.unescape(links[0]) if links else None,
        })
    return mensagens


def extrair_preco(texto):
    """Devolve o menor preço de compra citado, ou None."""
    t = normalizar(texto)
    valores = []
    for m in re.finditer(r"r\$\s*(\d{1,3}(?:\.\d{3})+|\d+)(,\d{2})?", t):
        antes = t[max(0, m.start() - 20):m.start()]
        depois = t[m.end():m.end() + 14]
        if re.search(r"(\bde|\d+\s*x(\s+de)?|cupom( de)?|desconto de|economize|menos)\s*[:\-*~]*\s*$", antes):
            continue
        if re.match(r"\s*(off\b|de desconto|de cashback)", depois):
            continue
        valores.append(float(m.group(1).replace(".", "") + (m.group(2) or "").replace(",", ".")))
    return min(valores) if valores else None


def tem_btu(t, btu):
    mil = btu // 1000
    padrao = rf"(?<![\d.,])(?:{mil}[.\s]?000|{mil}\s?mil|{mil}\s?k)(?![\w])|(?<![\d.,]){mil}[.\s]?000\s?btus?"
    return re.search(padrao, t) is not None


def combina(texto, busca):
    """Devolve o preço se a mensagem atende à busca; senão, None."""
    t = normalizar(texto)
    if not all(normalizar(termo) in t for termo in busca["termos"]):
        return None
    if any(normalizar(termo) in t for termo in busca.get("excluir", [])):
        return None
    if busca.get("btu") and not tem_btu(t, busca["btu"]):
        return None
    preco = extrair_preco(texto)
    # Valor muito abaixo do teto costuma ser cupom ou parcela, não o produto.
    if preco is None or preco > busca["teto"] or preco < busca["teto"] * 0.4:
        return None
    return preco


def reais(valor):
    return "R$ " + f"{valor:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def montar_aviso(busca, preco, canal, msg):
    linhas = [f"🔔 {busca['nome']} por {reais(preco)}", f"Teto: {reais(busca['teto'])}", f"Canal: {canal}"]
    if msg["hora"]:
        quando = datetime.fromisoformat(msg["hora"]).astimezone(BRASILIA)
        linhas.append(f"Postado em {quando:%d/%m às %H:%M}")
    if msg["link"]:
        linhas.append(msg["link"])
    linhas.append(f"https://t.me/{canal}/{msg['id']}")
    return "\n".join(linhas)


def telegram(token, metodo, **campos):
    try:
        url = f"https://api.telegram.org/bot{token}/{metodo}"
        return json.loads(baixar(url, urllib.parse.urlencode(campos).encode()))
    except Exception as erro:  # nunca imprimir a URL: ela contém o token
        sys.exit(f"Falha no Telegram ({metodo}): {type(erro).__name__} {getattr(erro, 'code', '')}")


def extrair_token(bruto):
    """Aceita o secret mesmo que venha com o texto do BotFather junto."""
    achado = re.search(r"\d{6,}:[A-Za-z0-9_-]{30,}", bruto)
    return achado.group(0) if achado else bruto.strip()


def whatsapp(texto):
    """Cópia do aviso no WhatsApp pelo CallMeBot; só roda se os dois secrets existirem."""
    fone = os.environ.get("WHATSAPP_PHONE", "").strip()
    chave = os.environ.get("CALLMEBOT_APIKEY", "").strip()
    if not (fone and chave):
        return
    consulta = urllib.parse.urlencode({"phone": fone, "text": texto, "apikey": chave})
    try:  # o registro é público: nunca imprimir URL, resposta, telefone ou chave
        baixar(f"https://api.callmebot.com/whatsapp.php?{consulta}")
        print("WhatsApp: pedido aceito pelo CallMeBot.")
    except Exception as erro:
        print(f"WhatsApp falhou: {type(erro).__name__} {getattr(erro, 'code', '')}")


def avisar(token, chat_id, texto):
    telegram(token, "sendMessage", chat_id=chat_id, text=texto)
    whatsapp(texto)


def informar_chat_id(token):
    """Responde a quem mandou mensagem ao bot com o próprio chat ID, sem registrar no log."""
    ids = set()
    for item in telegram(token, "getUpdates").get("result", []):
        chat = item.get("message", {}).get("chat", {})
        if chat.get("type") == "private":
            ids.add(chat["id"])
    for chat_id in ids:
        telegram(token, "sendMessage", chat_id=chat_id,
                 text=f"Seu chat ID é {chat_id}. Salve como o secret TELEGRAM_CHAT_ID no GitHub.")
    print(f"Respondidas {len(ids)} conversa(s). Se foi 0, mande 'oi' ao bot e rode de novo.")


def mensagens_novas(canal, ultimo):
    base = f"https://t.me/s/{canal}"
    if ultimo is None:
        lote = extrair_mensagens(baixar(base))
        if not lote:
            raise RuntimeError("nenhuma mensagem lida: a página do canal mudou?")
        return lote
    novas = []
    for _ in range(40):
        lote = [m for m in extrair_mensagens(baixar(f"{base}?after={ultimo}")) if m["id"] > ultimo]
        if not lote:
            break
        novas += lote
        ultimo = max(m["id"] for m in lote)
    return novas


def main():
    config = json.loads(Path("buscas.json").read_text(encoding="utf-8"))
    token = extrair_token(os.environ.get("TELEGRAM_TOKEN", ""))
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    modo = os.environ.get("MODO", "vigiar")

    if modo == "chat-id":
        if not token:
            sys.exit("Falta o secret TELEGRAM_TOKEN.")
        return informar_chat_id(token)
    if modo == "teste":
        if not (token and chat_id):
            sys.exit("Faltam os secrets TELEGRAM_TOKEN e/ou TELEGRAM_CHAT_ID.")
        avisar(token, chat_id, "✅ Teste: o vigia de promoções está ligado.")
        return

    ativas = [b for b in config["buscas"] if b.get("ativa")]
    pronto = bool(token and chat_id)
    estado = json.loads(ESTADO.read_text()) if ESTADO.exists() else {}
    for canal in config["canais"]:
        mensagens = mensagens_novas(canal, estado.get(canal))
        achados = 0
        for msg in mensagens:
            for busca in ativas:
                preco = combina(msg["texto"], busca)
                if preco is None:
                    continue
                achados += 1
                if pronto:
                    avisar(token, chat_id, montar_aviso(busca, preco, canal, msg))
        print(f"{canal}: {len(mensagens)} mensagem(ns) nova(s), {len(ativas)} busca(s) armada(s), {achados} achado(s).")
        if pronto and mensagens:
            estado[canal] = max(m["id"] for m in mensagens)
    if not pronto:
        print("Secrets do Telegram ainda não configurados: leitura feita, nada enviado.")
    ESTADO.parent.mkdir(exist_ok=True)
    ESTADO.write_text(json.dumps(estado))


if __name__ == "__main__":
    main()
