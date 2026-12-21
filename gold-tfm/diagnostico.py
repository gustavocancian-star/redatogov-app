#!/usr/bin/env python3
"""Diagnostico da integracao com o MetaTrader 5 (etapas 1 e 2: ambiente e conexao).

    python diagnostico.py          (no Windows: dois cliques em DIAGNOSTICO.bat)

Verifica, sem alterar nada: Python, pacote MetaTrader5, terminal aberto e conectado,
tipo de conta, simbolo do ouro, cotacao, fuso do servidor, candles de cada periodo,
historico de ticks, diferenca para uma referencia externa e a pasta usada para as
marcacoes. Somente leitura: nao envia ordens e nao le saldo nem posicoes.
O resultado aparece na tela e fica salvo em diagnostico.txt.
"""

import os
import platform
import struct
import sys
import time
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.abspath(__file__))
TFS = (("1m", "M1"), ("5m", "M5"), ("15m", "M15"), ("1h", "H1"), ("4h", "H4"), ("1d", "D1"))


def _clock(ts, offset_s=0):
    return datetime.fromtimestamp(ts + offset_s, timezone.utc).strftime("%d/%m %H:%M:%S")


def run(feed=None, spot_price=None, now=None, connect=True):
    """-> (texto do relatorio, pronto para uso?). `feed` e um Mt5Feed; sem ele, cria um."""
    now = time.time() if now is None else now
    out, problems = [], []

    def title(text):
        out.append("")
        out.append(text.upper())

    def ok(text):
        out.append("  [ok]  " + text)

    def warn(text):
        out.append("  [!]   " + text)

    def bad(text, fix):
        out.append("  [X]   " + text)
        problems.append(fix)

    out.append("DIAGNÓSTICO DO GOLD TFM COM O METATRADER 5")
    out.append("Feito em %s (relógio deste computador). Somente leitura: nada foi alterado." %
               datetime.fromtimestamp(now).strftime("%d/%m/%Y %H:%M:%S"))

    # ------------------------------------------------------------- 1. computador
    title("1. Computador e Python")
    ok("Sistema: %s %s" % (platform.system(), platform.release()))
    bits = struct.calcsize("P") * 8
    ver = "%d.%d.%d" % sys.version_info[:3]
    if sys.version_info[:2] < (3, 10) or sys.version_info[:2] > (3, 13):
        warn("Python %s (%d bits): o Gold TFM foi testado do 3.10 ao 3.13." % (ver, bits))
    else:
        ok("Python %s, %d bits" % (ver, bits))
    if platform.system() != "Windows":
        bad("O MetaTrader 5 e o pacote MetaTrader5 só existem para Windows.",
            "Rode o Gold TFM no computador com Windows em que o MetaTrader 5 está instalado.")
    elif bits != 64:
        bad("Python de 32 bits: o pacote MetaTrader5 exige Python de 64 bits.",
            "Rode o INSTALAR.bat de novo: ele instala um Python de 64 bits só para o Gold TFM.")

    # ---------------------------------------------------------------- 2. pacote
    title("2. Pacote oficial MetaTrader5 (integração com Python)")
    if feed is None:
        from mt5feed import Mt5Feed
        feed = Mt5Feed(_config(), offset_file=os.path.join(ROOT, "mt5_offset.json"))
        feed.sleep = time.sleep
    if not feed._import():
        bad("Pacote MetaTrader5 não instalado neste Python.",
            "No Windows, rode o INSTALAR.bat de novo (ele instala o pacote), ou: .venv\\Scripts\\pip install MetaTrader5")
        return _finish(out, problems)
    mt5 = feed.mt5
    ok("Pacote MetaTrader5 instalado%s" % (" (versão %s)" % mt5.__version__ if hasattr(mt5, "__version__") else ""))

    # -------------------------------------------------------------- 3. terminal
    title("3. Terminal MetaTrader 5")
    if not feed.connected:
        if not feed.is_running():
            bad("O MetaTrader 5 não está aberto.",
                "Abra o MetaTrader 5 da sua corretora, faça login e rode o diagnóstico de novo.")
            return _finish(out, problems)
        if not connect or not feed.connect():
            bad("Não consegui conectar ao MetaTrader 5: %s." % feed.status,
                "Confira se o terminal está aberto e logado numa conta (demo serve). Se houver mais de um MetaTrader 5 "
                "instalado, informe o caminho em config.json (mt5_path).")
            return _finish(out, problems)
    st = feed.state()
    term = st["terminal"]
    ok("Conectado a: %s%s" % (term.get("name") or "MetaTrader 5", ", build %s" % term["build"] if term.get("build") else ""))
    if term.get("path"):
        ok("Instalado em: %s" % term["path"])
    if term.get("data_path"):
        ok("Pasta de dados: %s" % term["data_path"])
    if st["server_connected"] is False:
        bad("O terminal está aberto, mas SEM conexão com o servidor da corretora.",
            "No MetaTrader 5, veja o canto inferior direito (barras de conexão) e faça login de novo: Arquivo, Login na conta.")
    else:
        ok("Terminal conectado ao servidor da corretora")
    if term.get("trade_allowed"):
        warn("O botão Algo Trading está LIGADO no terminal. O Gold TFM não precisa dele (só lê cotações): "
             "pode desligar para garantir que nenhum robô opere.")
    elif term.get("trade_allowed") is False:
        ok("Botão Algo Trading desligado (o Gold TFM não negocia; é o estado recomendado)")

    # ----------------------------------------------------------------- 4. conta
    title("4. Conta (só o tipo e o servidor; saldo e posições não são lidos)")
    ok("Corretora: %s | servidor: %s" % (st["company"] or "?", st["server"] or "?"))
    mode = st["account_mode"]
    if mode == "demo":
        ok("Conta de demonstração: ideal para estudo e simulação")
    elif mode == "real":
        warn("Conta REAL. O Gold TFM só lê cotações e nunca envia ordens, mas para testes e simulações "
             "prefira uma conta de demonstração.")
    else:
        warn("Tipo de conta: %s" % mode)

    # --------------------------------------------------------------- 5. simbolo
    title("5. Ouro na corretora")
    cands = []
    try:
        for s in mt5.symbols_get() or ():
            u = s.name.upper()
            if "XAU" in u or "GOLD" in u:
                cands.append(s.name)
    except Exception:  # noqa: BLE001
        pass
    ok("Símbolos com XAU ou GOLD nesta corretora: %s" % (", ".join(cands[:12]) or "nenhum"))
    ok("Símbolo usado pelo painel: %s%s" % (st["symbol"], " (%s)" % st["description"] if st["description"] else ""))
    spec = st["spec"]
    if spec:
        size = spec.get("contract_size")
        ok("Especificação: %s casas decimais, contrato de %s onças por lote, lote mínimo %s" % (
            spec.get("digits", "?"), "%g" % size if isinstance(size, (int, float)) else "?", spec.get("volume_min", "?")))
    out.append("        Se este não for o ouro que você opera, defina mt5_symbol em config.json.")

    # --------------------------------------------------------------- 6. cotacao
    title("6. Cotação e relógio")
    quote = None
    try:
        quote = feed.quote()
    except RuntimeError as e:
        bad("O terminal não devolveu a cotação: %s" % e, "Abra o gráfico do ouro no MetaTrader 5 e confira se há cotações.")
    off = feed.offset_s or 0
    if quote:
        ok("Venda (bid) %.2f | compra (ask) %.2f | spread %.2f" % (quote["bid"], quote["ask"], quote["spread"] or 0))
        out.append("        >>> Compare com a Observação do Mercado do MetaTrader 5: os valores devem ser os mesmos.")
        age = now - quote["time_utc"]
        ok("Relógio do servidor: UTC%+g h (detectado por: %s)" % (off / 3600.0, feed.offset_src))
        ok("Último tick: %s no relógio do servidor, há %d s" % (_clock(quote["time_utc"], off), max(0, age)))
        health = feed.health(now, _market_open(now))
        if health["phase"] == "ao_vivo":
            ok("Preços ao vivo")
        elif health["phase"] == "mercado_fechado":
            warn("Mercado fechado agora: o último tick é o do fechamento. Rode de novo com o mercado aberto para "
                 "conferir os preços ao vivo.")
        else:
            bad(health["text"], "Confira a conexão do MetaTrader 5 com a corretora e se o ouro tem cotações.")
        if str(feed.offset_src or "").startswith("desconhecido"):
            warn("Não deu para detectar o fuso do servidor: os horários do painel podem ficar deslocados. "
                 "Defina mt5_utc_offset_hours em config.json.")

    # --------------------------------------------------------------- 7. candles
    title("7. Candles de cada período (horário do servidor, igual ao gráfico do MetaTrader 5)")
    for tf, name in TFS:
        try:
            bars = feed.rates(tf)
        except Exception as e:  # noqa: BLE001
            bad("%s: o terminal não devolveu candles (%s)." % (name, e),
                "Abra um gráfico de %s do ouro no MetaTrader 5 para ele baixar o histórico." % name)
            continue
        b = bars[-1]
        shown = _clock(b[0], 0 if tf == "1d" else off)
        line = "%-3s %5d barras | última: %s  A %.2f  Máx %.2f  Mín %.2f  F %.2f" % (name, len(bars), shown, b[1], b[2], b[3], b[4])
        (ok if len(bars) >= 300 else warn)(line + ("" if len(bars) >= 300 else "  (poucas barras: o painel precisa de 300)"))
    out.append("        >>> Abra o gráfico M5 no MetaTrader 5 e compare a última barra com a linha M5 acima.")

    # ----------------------------------------------------------------- 8. ticks
    title("8. Histórico de ticks (últimos 5 minutos)")
    stats = feed.tick_stats(300)
    if stats:
        ok("%d ticks | spread médio %.2f | máximo %.2f" % (stats["ticks"], stats["spread_avg"], stats["spread_max"]))
    else:
        warn("Sem ticks nos últimos 5 minutos (normal com o mercado fechado).")

    # ------------------------------------------------------------ 9. validacao
    title("9. Comparação com uma referência externa (só para conferir; nunca substitui a corretora)")
    if spot_price is None:
        try:
            from spotfeed import _http_spot
            spot_price = _http_spot()[1]
        except Exception as e:  # noqa: BLE001
            warn("Referência externa indisponível agora (%s). Isso não afeta o painel." % e.__class__.__name__)
    if spot_price is not None and quote:
        diff = quote["mid"] - spot_price
        text = "Corretora %.2f | referência (gold-api.com) %.2f | diferença %+.2f" % (quote["mid"], spot_price, diff)
        if not _market_open(now):
            warn(text + " (mercado fechado: a comparação só vale com o mercado aberto)")
        elif abs(diff) <= max(3.0, 0.0012 * quote["mid"]):
            ok(text)
        else:
            warn(text + ". Diferença acima do normal: confira se o símbolo é o ouro à vista em dólar.")

    # ------------------------------------------------------------ 10. marcacoes
    title("10. Pasta das marcações no gráfico do MetaTrader 5")
    data_path = term.get("data_path")
    if data_path and os.path.isdir(data_path):
        files = os.path.join(data_path, "MQL5", "Files")
        try:
            os.makedirs(os.path.join(files, "GoldTFM"), exist_ok=True)
            probe = os.path.join(files, "GoldTFM", "teste_escrita.tmp")
            with open(probe, "w", encoding="utf-8") as f:
                f.write("ok")
            os.remove(probe)
            ok("Pasta gravável: %s" % os.path.join(files, "GoldTFM"))
        except OSError as e:
            warn("Não consegui gravar em %s (%s): as marcações no gráfico do MetaTrader 5 não vão funcionar." % (files, e))
        for name, kind in (("OURO_Configurar", "Scripts"), ("OURO_Medias", "Indicators"), ("OURO_Marcacoes", "Indicators")):
            base = os.path.join(data_path, "MQL5", kind, "GoldTFM", name)
            state = "compilado" if os.path.exists(base + ".ex5") else ("copiado, falta compilar" if os.path.exists(base + ".mq5")
                                                                       else "ainda não copiado (botão na aba MT5 do painel)")
            (ok if state == "compilado" else warn)("%s: %s" % (name, state))
    else:
        warn("Pasta de dados do terminal não informada: as marcações no gráfico do MetaTrader 5 ficam indisponíveis.")
    return _finish(out, problems)


def _config():
    """config.json (opcional): simbolo, caminho do terminal e fuso definidos pelo usuario."""
    try:
        import json
        with open(os.path.join(ROOT, "config.json"), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _market_open(now):
    try:
        from marketcal import market_open
        return market_open(now)
    except Exception:  # noqa: BLE001
        return True


def _finish(out, problems):
    out.append("")
    out.append("RESUMO")
    if problems:
        out.append("  Falta resolver %d %s:" % (len(problems), "ponto" if len(problems) == 1 else "pontos"))
        for i, fix in enumerate(problems, 1):
            out.append("  %d. %s" % (i, fix))
    else:
        out.append("  Tudo certo: o painel pode usar os preços do MetaTrader 5.")
        out.append("  Confira você mesmo os itens marcados com >>> comparando com a tela do MetaTrader 5.")
    return "\n".join(out) + "\n", not problems


def main():
    text, good = run()
    print(text)
    try:
        with open(os.path.join(ROOT, "diagnostico.txt"), "w", encoding="utf-8") as f:
            f.write(text)
        print("Relatório salvo em %s" % os.path.join(ROOT, "diagnostico.txt"))
    except OSError:
        pass
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
