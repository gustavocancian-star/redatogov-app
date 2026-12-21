"""Ponte de mao unica entre o painel e o grafico do MetaTrader 5.

O painel GRAVA um arquivo de texto (MQL5\\Files\\GoldTFM\\marcacoes.txt, dentro da pasta de
dados do terminal) com as marcacoes calculadas; o indicador OURO_Marcacoes, no MetaTrader 5,
apenas LE esse arquivo e desenha. Nada vai do painel para a conta: nenhuma ordem, nenhum
comando. Os precos continuam vindo so do terminal.

Formato do arquivo (UTF-8, campos separados por ponto e virgula, horarios no relogio do
servidor da corretora, em segundos):

    #GoldTFM;1
    META;utc;servidor;simbolo;periodo principal;bid;ask;postura;resumo
    <tf>;T;id;t1;p1;t2;p2;R,G,B;estilo;largura;raio(0/1);texto;rotulo  linha (rotulo: texto curto
                                                                    para a margem direita; vazio = sem)
    <tf>;R;id;t1;p1;t2;p2;R,G,B;preenchido(0/1);estilo;texto        retangulo
    <tf>;A;id;t;p;codigo;R,G,B;texto                                marcador
    <tf>;L;id;t;p;R,G,B;tamanho;U|D;texto                           rotulo (acima|abaixo do ponto)
    <tf>;V;id;t;R,G,B;estilo;texto                                  linha vertical
    #END;n

<tf> e o periodo a que a marcacao pertence ("5m", "1h"...) ou "*" para todos os graficos.
Estilos: 0 cheia, 1 tracejada, 2 pontilhada.

Os textos ficam do lado DIREITO do grafico: o indicador nao escreve o "texto" no comeco da linha (que
fica a esquerda, muitas vezes por cima dos candles); ele o mostra so ao passar o mouse e escreve o
"rotulo" curto dos niveis horizontais na margem livre depois do ultimo candle.

Tambem instala os arquivos .mq5 na pasta do terminal e, se o MetaEditor estiver la, os compila.
"""

import os
import re
import shutil
import subprocess
import time

FOLDER = "GoldTFM"
FILE = "marcacoes.txt"
TF_SECONDS = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400}
SOLID, DASH, DOT = 0, 1, 2
# cores pensadas para o padrao dos graficos (fundo branco, candles azuis e pretos): escuras o bastante para
# ler no branco e diferentes do azul e do preto dos candles
GOLD, MAG, CYAN, GREY = "184,134,11", "170,40,160", "0,130,160", "150,150,150"
GREEN, RED, VIOLET, AMBER, PALE, SLATE = "0,140,80", "200,30,50", "110,70,200", "210,120,0", "90,90,90", "100,110,130"
# onde cada arquivo vai dentro de <pasta de dados>\MQL5
TARGETS = {"OURO_Configurar.mq5": "Scripts", "OURO_Medias.mq5": "Indicators", "OURO_Marcacoes.mq5": "Indicators"}


def marks_path(data_path):
    return os.path.join(data_path, "MQL5", "Files", FOLDER, FILE)


def clean(text):
    """Texto seguro para um campo: sem ponto e virgula nem quebra de linha."""
    return re.sub(r"\s+", " ", str(text or "").replace(";", ",")).strip()[:160]


def price(x):
    return "%.3f" % float(x)


def _id(*parts):
    return re.sub(r"[^A-Za-z0-9_]", "", "_".join(str(p) for p in parts))


def marks_for(an, offset_s):
    """Marcacoes de um periodo: liquidez, suporte/resistencia, estrutura e armadilhas."""
    tf = an["tf"]
    if tf not in TF_SECONDS:
        return []
    step = TF_SECONDS[tf]
    out = []

    def srv(t):
        return int(t + offset_s)

    last = srv(an.get("last_time") or 0)
    for lv in an["levels"]["above"] + an["levels"]["below"]:
        text = "Liquidez %s %.2f%s" % (lv["label"], lv["price"], " (x%d)" % lv["touches"] if lv["touches"] > 1 else "")
        short = "%s %.2f%s" % (lv["label"], lv["price"], " x%d" % lv["touches"] if lv["touches"] > 1 else "")
        out.append(";".join([tf, "T", _id("LQ", tf, int(round(lv["price"] * 100))), str(srv(lv["t0"])), price(lv["price"]),
                             str(max(last, srv(lv["t0"]) + step)), price(lv["price"]), GOLD, str(DASH), "1", "1", clean(text),
                             clean(short)]))
    for side, name in (("res", "Resistência"), ("sup", "Suporte")):
        for z in an["sr"][side]:
            text = "%s %.2f (%d toques)" % (name, z["price"], z["touches"])
            out.append(";".join([tf, "T", _id("SR", tf, side, int(round(z["price"] * 100))), str(srv(z["t_last"])), price(z["price"]),
                                 str(max(last, srv(z["t_last"]) + step)), price(z["price"]), SLATE, str(DOT), "1", "1", clean(text),
                                 clean("%s %.2f" % (name, z["price"]))]))
    for e in an["events"][-5:]:
        if e.get("provisional"):
            continue
        up = e["dir"] == "up"
        key = _id("EV", tf, e["t"])
        out.append(";".join([tf, "T", key, str(srv(e["swing_t"])), price(e["level"]), str(srv(e["t"])), price(e["level"]),
                             PALE, str(DOT), "1", "0", clean("%s de %s" % (e["type"], "alta" if up else "baixa")), ""]))
        out.append(";".join([tf, "L", key + "_t", str(srv(e["t"])), price(e["level"]), PALE, "8", "U" if up else "D",
                             clean("%s (%s)" % (e["type"], "alta" if up else "baixa"))]))
    for t in an["traps"]:
        bull = t["side"] == "bull_trap"
        dead = t["state"] in ("invalidated", "failed")
        forming = t["state"] == "forming"
        col = GREY if dead else (MAG if bull else CYAN)
        key = _id("TR", tf, t["t_start"], int(round(t["level"] * 100)))
        status = "em formação" if forming else ("invalidada" if dead else "confirmada")
        name = "%s %s" % ("Bull trap" if bull else "Bear trap", status)
        how = "falso rompimento" if t["kind"] == "fakeout" else "varredura de liquidez"
        tip = "%s (%s em %s %.2f; evidência %s/100)" % (name, how, t["level_label"], t["level"], t["score"])
        # regiao de entrada precipitada: do nivel ate o extremo, durante a excursao
        out.append(";".join([tf, "R", key + "_box", str(srv(t["t_start"])), price(t["level"]), str(srv(t["t_reclaim"]) + step),
                             price(t["extreme"]), col, "0" if forming or dead else "1", str(DASH if forming or dead else SOLID),
                             clean(tip)]))
        out.append(";".join([tf, "A", key + "_rev", str(srv(t["t_extreme"])), price(t["extreme"]), "159", col,
                             clean("Ponto de reversão %.2f" % t["extreme"])]))
        out.append(";".join([tf, "L", key + "_txt", str(srv(t["t_start"])), price(t["extreme"]), col, "8",
                             "U" if bull else "D", clean("%s%s" % (name, "" if dead else " (%s)" % t["score"]))]))
        if dead:
            continue
        end = srv(t["t_confirm"]) if t.get("t_confirm") else max(last, srv(t["t_reclaim"]) + step)
        # em formacao, a linha vai ate o ultimo candle: o nivel que confirma ganha rotulo na margem direita
        out.append(";".join([tf, "T", key + "_cf", str(srv(t["t_reclaim"])), price(t["confirm"]), str(end), price(t["confirm"]),
                             col, str(DOT if forming else SOLID), "1", "0",
                             clean(("Confirma com fechamento além de %.2f" if forming else "Confirmação em %.2f") % t["confirm"]),
                             clean("Confirma %s %.2f" % ("bull trap" if bull else "bear trap", t["confirm"])) if forming else ""]))
        if not forming and t.get("target") and t.get("t_confirm"):
            out.append(";".join([tf, "T", key + "_tg", str(srv(t["t_confirm"])), price(t["confirm"]),
                                 str(srv(t["t_confirm"]) + 8 * step), price(t["target"]), col, str(DASH), "1", "0",
                                 clean("%s %.2f" % ("Alvo atingido" if t.get("hit_target") else "Alvo provável", t["target"])), ""]))
    return out


def scenario_marks(sc, now_srv):
    """Regiao de entrada, stop e alvo dos cenarios (em todos os graficos)."""
    out = []
    if not sc or sc.get("blockers"):
        return out
    for s in sc["scenarios"]:
        if s["id"] == "wait" or not s.get("entry") or s.get("stop") is None:
            continue
        buy = s["id"] == "buy"
        col = GREEN if buy else RED
        side = "compra" if buy else "venda"
        t1, t2 = str(now_srv), str(now_srv + 3600)
        lo, hi = s["entry"]["lo"], s["entry"]["hi"]
        label = "Possível %s: entrada %.2f a %.2f (%s)" % (side, lo, hi, s["state_label"])
        zone = "Entrada %s %.2f–%.2f" % (side, lo, hi)          # um rotulo so, na borda mais perto do preco
        sl = "SL %s %.2f" % (side, s["stop"])
        tp = "TP %s %.2f (R:R %.1f)" % (side, s["target"], s["rr"])
        for name, px, style, text, short in (("lo", lo, SOLID, label, "" if buy else zone),
                                             ("hi", hi, SOLID, label, zone if buy else ""),
                                             ("sl", s["stop"], DOT, sl, sl), ("tp", s["target"], DASH, tp, tp)):
            out.append(";".join(["*", "T", _id("SC", s["id"], name), t1, price(px), t2, price(px), col, str(style), "1", "1",
                                 clean(text), clean(short)]))
    return out


def news_marks(news, events, now, offset_s):
    """Noticias de alto impacto das ultimas horas e indicadores dos EUA que ainda vao sair."""
    out = []
    for it in (news or {}).get("items", []):
        if it["relevance"] == "alto" and it["confirmed"] and it["stance"] != "relato" and now - it["published"] <= 12 * 3600:
            out.append(";".join(["*", "V", _id("NW", it["published"]), str(int(it["published"] + offset_s)), VIOLET, str(DOT),
                                 clean("Notícia: %s (%s)" % (it["label"], it["impact"]))]))
    for e in events or []:
        if e.get("impact") == "alto" and -3600 <= e["time"] - now <= 24 * 3600:
            out.append(";".join(["*", "V", _id("EVT", e["time"]), str(int(e["time"] + offset_s)), AMBER, str(DASH),
                                 clean("Indicador dos EUA: %s" % e["title"])]))
    return out[:24]


def compose(meta, analyses, sc=None, news=None, events=None, now=None, offset_s=0):
    """Texto completo do arquivo. meta = {symbol, main_tf, bid, ask, stance, headline}."""
    now = time.time() if now is None else now
    lines = ["#GoldTFM;1",
             ";".join(["META", str(int(now)), str(int(now + offset_s)), clean(meta.get("symbol")), clean(meta.get("main_tf")),
                       price(meta.get("bid") or 0), price(meta.get("ask") or 0), clean(meta.get("stance")),
                       clean(meta.get("headline"))])]
    for an in analyses:
        if an:
            lines.extend(marks_for(an, offset_s))
    lines.extend(scenario_marks(sc, int(now + offset_s)))
    lines.extend(news_marks(news, events, now, offset_s))
    lines.append("#END;%d" % (len(lines) - 2))
    return "\n".join(lines) + "\n"


def write(data_path, text):
    """Grava o arquivo de marcacoes. -> (ok, caminho ou motivo)."""
    path = marks_path(data_path)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".novo"
        # fim de linha do Windows (\r\n): e o unico que a documentacao do MQL5 garante para FileReadString
        with open(tmp, "w", encoding="utf-8", newline="\r\n") as f:
            f.write(text)
        try:
            os.replace(tmp, path)             # troca de uma vez; o indicador nunca le um arquivo pela metade
        except PermissionError:               # o MetaTrader 5 esta lendo neste instante: grava por cima
            with open(path, "w", encoding="utf-8", newline="\r\n") as f:
                f.write(text)
            try:
                os.remove(tmp)
            except OSError:
                pass
        return True, path
    except OSError as e:
        return False, "%s: %s" % (e.__class__.__name__, e)


def _metaeditor(terminal_path):
    for name in ("MetaEditor64.exe", "metaeditor64.exe", "metaeditor.exe"):
        p = os.path.join(terminal_path or "", name)
        if terminal_path and os.path.isfile(p):
            return p
    return None


def compile_command(editor, source):
    """Linha de comando no formato da documentacao do MetaEditor: metaeditor64.exe /compile:"arquivo" /log"""
    return '"%s" /compile:"%s" /log' % (editor, source)


def _read_log(path):
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError:
        return ""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16", "replace")
    return raw.decode("utf-8", "replace")


def _compile(editor, source, run=subprocess.run):
    """Compila um .mq5 com o MetaEditor do proprio terminal. -> (ok, resumo, registro completo)."""
    ex5 = source[:-4] + ".ex5"
    log = source[:-4] + ".log"
    # a versao compilada anterior fica onde esta: se a compilacao falhar, o que ja funcionava continua funcionando
    before = os.path.getmtime(ex5) if os.path.exists(ex5) else 0
    try:
        os.remove(log)                        # para nao ler o registro de uma compilacao antiga
    except OSError:
        pass
    try:
        run(compile_command(editor, source), timeout=180, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as e:  # noqa: BLE001
        return False, "o MetaEditor não rodou (%s)" % e.__class__.__name__, ""
    text = _read_log(log)
    fresh = os.path.exists(ex5) and os.path.getmtime(ex5) > before
    clean = bool(re.search(r"\b0\s+error", text, re.I))          # "Result: 0 errors, 0 warnings"
    ok = fresh or (clean and os.path.exists(ex5))
    rows = [r.strip() for r in text.splitlines() if r.strip()]
    errs = [r for r in rows if re.search(r"\berrors?\b|\berros?\b", r, re.I) and not re.search(r"\b0 err", r, re.I)]
    if ok and errs:                           # nao deveria acontecer; na duvida, vale o arquivo compilado
        errs = []
    detail = " | ".join((errs or rows)[-3:])[:400]
    return ok, detail, text[:6000]


def install(data_path, src_dir, terminal_path=None, compile_now=True, run=subprocess.run):
    """Copia os .mq5 para a pasta do terminal e tenta compila-los. -> relatorio para o painel."""
    report = {"ok": False, "copied": [], "compiled": [], "failed": [], "notes": [], "data_path": data_path, "editor": None}
    if not data_path or not os.path.isdir(data_path):
        report["notes"].append("Pasta de dados do MetaTrader 5 não encontrada: %s" % data_path)
        return report
    try:
        os.makedirs(os.path.dirname(marks_path(data_path)), exist_ok=True)
        for name, kind in TARGETS.items():
            src = os.path.join(src_dir, name)
            dest_dir = os.path.join(data_path, "MQL5", kind, FOLDER)
            os.makedirs(dest_dir, exist_ok=True)
            shutil.copyfile(src, os.path.join(dest_dir, name))
            report["copied"].append(os.path.join("MQL5", kind, FOLDER, name))
    except OSError as e:
        report["notes"].append("Não consegui copiar os arquivos (%s: %s)." % (e.__class__.__name__, e))
        return report
    report["ok"] = True
    editor = _metaeditor(terminal_path) if compile_now else None
    report["editor"] = editor
    if editor:
        # os indicadores primeiro: o script procura as versoes compiladas deles
        for name in ("OURO_Medias.mq5", "OURO_Marcacoes.mq5", "OURO_Configurar.mq5"):
            source = os.path.join(data_path, "MQL5", TARGETS[name], FOLDER, name)
            good, detail, log = _compile(editor, source, run)
            (report["compiled"] if good else report["failed"]).append({"file": name, "detail": detail, "log": log})
    else:
        report["notes"].append("MetaEditor não encontrado na pasta do terminal: compile pelo próprio MetaTrader 5 "
                               "(Navegador, botão direito, Atualizar; ou abra cada arquivo no MetaEditor e tecle F7).")
    return report


def report_text(rep):
    """Resumo do relatorio de instalacao, em uma frase para o painel."""
    if not rep["ok"]:
        return " ".join(rep["notes"]) or "Não foi possível copiar os arquivos."
    parts = ["%d arquivos copiados para %s." % (len(rep["copied"]), os.path.join(rep["data_path"], "MQL5"))]
    if rep["compiled"] and not rep["failed"]:
        parts.append("Os %d foram compilados sem erro: no Navegador do MetaTrader 5, em Scripts, GoldTFM, dê dois "
                     "cliques em OURO_Configurar (ou use o CONFIGURAR_MT5.bat, que faz isso sozinho)." % len(rep["compiled"]))
    elif rep["failed"]:
        bad = "; ".join("%s (%s)" % (f["file"], f["detail"] or "sem detalhe") for f in rep["failed"])
        parts.append("A compilação falhou em: %s. Envie esta mensagem para corrigirmos; enquanto isso, o LEIA-ME "
                     "traz a configuração manual." % bad)
    parts.extend(rep["notes"])
    return " ".join(parts)
