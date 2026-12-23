"""Ponte entre o painel Gold TFM e os graficos do MetaTrader 5, por arquivos de texto.

O painel GRAVA arquivos em MQL5\\Files\\GoldTFM (pasta de dados do terminal) e o indicador OURO_Leitura_IA, no
MetaTrader 5, apenas os LE e desenha. De volta, o indicador grava um arquivo curto dizendo o que leu e desenhou,
para o painel conferir que a comunicacao funciona de verdade. Nenhuma ordem e nenhum comando passam por aqui.

    estado.txt         painel -> indicador   estado do sistema, cores e linhas do painel lateral (a cada poucos segundos)
    marcas_5m.txt ...  painel -> indicador   marcacoes de um periodo (so quando mudam; estado.txt anuncia o numero)
    retorno_5m.txt ... indicador -> painel   o que o indicador leu, desenhou e mediu no terminal
    avisos.txt         painel -> indicador   ultimos avisos da IA e, quando e o MetaTrader 5 que fala, qual audio tocar
    aviso_0.wav ...    painel -> indicador   sinal sonoro e fala em um arquivo so (o MetaTrader 5 toca um som por vez)
    robo_stopalvo.txt  robo -> painel        sinal de vida do OURO_StopAlvo (se esta ligado, onde, e o que o impede)

Formato (UTF-8, campos separados por ponto e virgula, horarios em segundos no relogio do servidor da corretora):

    estado.txt   #GoldTFM;3
                 META;utc;servidor;simbolo;bid;ask;versao;codigo do estado;texto do estado
                 C;cor;R,G,B;R,G,B do texto;R,G,B da faixa
                 CAT;categoria;nome;primeiro modo em que ela aparece (1 Limpo, 2 Analise, 3 Completo)
                 SEQ;periodo;numero
                 SEC;secao;titulo
                 L;periodo ou *;secao;rotulo;valor;tom;id da marcacao
                 #END;linhas
    marcas_*.txt #GoldTFM;3;periodo;numero;utc
                 M;id;categoria;codigo;direcao;estado;cor;nivel;prioridade;antiga;grupo;onde;t;preco;lado;texto;seta;resumo
                 T;id;tipo;nivel;t1;p1;t2;p2;estilo;extra;texto
                 I;id;campo (0 a 7);texto da explicacao
                 #END;linhas
    retorno_*.txt #GoldTFM;3
                 R;periodo;utc;numero lido;marcas lidas;visiveis;modo;painel;passagens do mouse;cliques;autoteste;erro;
                   tempo do desenho (ms);bid;ask;tick (ms, servidor);barra fechada (servidor);EMA20;EMA50;EMA200;RSI;ATR;build;
                   grafico no padrao de cores;simbolo;ultimo aviso tocado;resultado (1 tocou, 0 falhou);silenciado no grafico
                   (os tres ultimos campos existem desde a versao 4 do indicador)
                 #END;1
    avisos.txt   #GoldTFM;3;avisos
                 A;utc;servidor;estado do assistente;texto;avisos no grafico (0 ou 1)
                 E;numero;utc;servidor;tipo;prioridade (0 a 3);periodo;direcao;titulo;resumo;fase do cenario
                 T;numero;tocar ate (utc);arquivo em MQL5\\Files;segundos
                 P;contador (aumenta quando e para cortar o som)
                 #END;linhas

Tambem copia os arquivos .mq5 para a pasta do terminal e, se o MetaEditor estiver la, os compila.
"""

import os
import re
import shutil
import subprocess
import time
import zlib

import visual

FOLDER = "GoldTFM"
# onde cada arquivo vai dentro de <pasta de dados>\MQL5 (os indicadores primeiro: o script procura as versoes compiladas)
TARGETS = {"OURO_Leitura_IA.mq5": "Indicators", "OURO_Configurar.mq5": "Scripts"}
FORMAT = 3
BRIDGE_TFS = ("1m", "5m", "15m", "1h", "4h")
STYLE = {"solid": 0, "dash": 1, "dot": 2}


# ------------------------------------------------------------------ arquivos que o indicador le

def folder(data_path):
    return os.path.join(data_path, "MQL5", "Files", FOLDER)


def installed(data_path):
    """O indicador que le estes arquivos ja esta compilado neste terminal?"""
    return bool(data_path) and os.path.isfile(os.path.join(data_path, "MQL5", "Indicators", FOLDER, "OURO_Leitura_IA.ex5"))


def clean(text, limit=400):
    """Texto seguro para um campo: sem ponto e virgula nem quebra de linha."""
    return re.sub(r"\s+", " ", str("" if text is None else text).replace(";", ",")).strip()[:limit]


def price(x):
    return "0" if x is None else "%.3f" % float(x)


def rgb(hex_color):
    return "%d,%d,%d" % visual.rgb(hex_color)


def marks_text(tf, marks, offset_s, now=None):
    """-> (numero, texto) do arquivo de marcacoes de um periodo. O numero so muda quando o conteudo muda."""
    def srv(t):
        return "0" if t is None else str(int(t + offset_s))

    lines = []
    for m in marks:
        lb = m["label"] or {"at": "", "t": None, "p": None, "side": "", "text": "", "sym": False}
        lines.append(";".join([
            "M", m["id"], m["cat"], clean(m["code"], 20), m["dir"] or "", m["state"], m["color"], str(m["level"]), str(m["prio"]),
            "1" if m["old"] else "0", m["group"] or "", lb["at"], srv(lb["t"]), price(lb["p"]), lb["side"], clean(lb["text"], 60),
            "1" if lb["sym"] else "0", clean(m["summary"], 120)]))
        base = visual.STATES[m["state"]]["line"]
        for k in m["strokes"]:
            kind, extra, t1, p1, t2, p2 = k["kind"], 0, k.get("t1"), k.get("p1"), k.get("t2"), k.get("p2")
            style = STYLE[k.get("line") or base]
            if kind == "level":
                p1 = k["p"]
            elif kind == "zone":
                p1, p2, extra = k["lo"], k["hi"], 1 if k.get("hollow") else 0
            elif kind == "arrow":
                t1, p1, extra = k["t"], k["p"], 1 if k["side"] == "above" else -1
            elif kind == "margin":
                p1 = k["p"]
            elif kind == "margin_zone":
                p1, p2 = k["lo"], k["hi"]
            elif kind == "vertical":
                t1 = k["t"]
            elif kind == "ema":
                extra = k["n"]
            text = price(k["edge"]) if kind == "zone" and k.get("edge") else clean(k.get("text"), 40)
            lines.append(";".join(["T", m["id"], kind, str(k.get("level", m["level"])), srv(t1), price(p1), srv(t2), price(p2),
                                   str(style), str(extra), text]))
        for i, (key, _label) in enumerate(visual.INFO_KEYS):
            lines.append(";".join(["I", m["id"], str(i), clean(m["info"].get(key))]))
    body = "\n".join(lines)
    seq = zlib.crc32(body.encode("utf-8")) & 0x7FFFFFFF
    now = time.time() if now is None else now
    return seq, "#GoldTFM;%d;%s;%d;%d\n%s\n#END;%d\n" % (FORMAT, tf, seq, now, body, len(lines))


def state_text(meta, panels, seqs, now=None, offset_s=0):
    """Texto do estado.txt. meta: {symbol, bid, ask, version, code, text}; panels: {periodo: painel.build(...)}."""
    now = time.time() if now is None else now
    lines = [";".join(["META", str(int(now)), str(int(now + offset_s)), clean(meta.get("symbol")), price(meta.get("bid")),
                       price(meta.get("ask")), clean(meta.get("version")), clean(meta.get("code")), clean(meta.get("text"), 160)])]
    for key, c in visual.PALETTE.items():
        lines.append(";".join(["C", key, rgb(c["hex"]), rgb(c["text"]), rgb(visual.blend(c["hex"]))]))
    for c in visual.CATEGORIES:
        lines.append(";".join(["CAT", c["id"], clean(c["label"], 40), str(c["level"])]))
    for tf, seq in sorted(seqs.items()):
        lines.append("SEQ;%s;%d" % (tf, seq))
    titles = next((p["titles"] for p in panels.values()), [])
    for sec, title in titles:
        lines.append("SEC;%s;%s" % (sec, clean(title)))
    for tf, p in panels.items():
        for sec, _title in p["titles"]:
            for r in p[sec]:
                # preco, bid, ask e spread o indicador le no proprio terminal, a cada tick
                if sec == "mercado" and r["k"] in ("Preço", "Bid / Ask", "Spread"):
                    continue
                lines.append(";".join(["L", tf, sec, clean(r["k"], 40), clean(r["v"], 160), r.get("tone") or "", r.get("mark") or ""]))
    return "#GoldTFM;%d\n%s\n#END;%d\n" % (FORMAT, "\n".join(lines), len(lines))


def write(data_path, name, text):
    """Grava um arquivo da ponte. -> (ok, caminho ou motivo)."""
    path = os.path.join(folder(data_path), name)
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


RETURN_FIELDS = (("tf", str), ("utc", int), ("seq", int), ("marks", int), ("visible", int), ("mode", int), ("panel", int),
                 ("hovers", int), ("clicks", int), ("selftest", int), ("error", int), ("draw_ms", float), ("bid", float),
                 ("ask", float), ("tick_msc", int), ("bar", int), ("ema20", float), ("ema50", float), ("ema200", float),
                 ("rsi", float), ("atr", float), ("build", int), ("standard", int),
                 ("symbol", str))
RETURN_SOUND = (("sound", int), ("sound_ok", int), ("muted", int))       # so o indicador da versao 4 em diante envia


def parse_return(text):
    """Le um retorno_*.txt. -> dict ou None (incompleto ou de outro formato)."""
    rows = [r for r in text.replace("\r", "").split("\n") if r]
    if len(rows) < 3 or rows[0] != "#GoldTFM;%d" % FORMAT or not rows[-1].startswith("#END"):
        return None
    f = rows[1].split(";")
    if f[0] != "R" or len(f) < len(RETURN_FIELDS) + 1:
        return None
    try:
        out = {key: cast(v) for (key, cast), v in zip(RETURN_FIELDS, f[1:])}
        extra = f[len(RETURN_FIELDS) + 1:]
        if len(extra) >= len(RETURN_SOUND):
            out.update({key: cast(v) for (key, cast), v in zip(RETURN_SOUND, extra)})
        return out
    except ValueError:
        return None


def read_returns(data_path):
    """O que cada grafico respondeu: {periodo: dict}. Quem confere a idade e quem usa (campo utc)."""
    out = {}
    if not data_path:
        return out
    for tf in BRIDGE_TFS:
        try:
            with open(os.path.join(folder(data_path), "retorno_%s.txt" % tf), encoding="utf-8", errors="replace") as f:
                r = parse_return(f.read(4000))
        except OSError:
            continue
        if r and r["tf"] == tf:
            out[tf] = r
    return out


def continua(texto, limite):
    """Texto que vem depois de dois-pontos: comeca com minuscula, menos as siglas."""
    t = clean(texto, limite)
    return t if t[1:2].isupper() else t[:1].lower() + t[1:]


def detalhe(a):
    """O que o painel do MetaTrader mostra embaixo do titulo: o resto do resumo ou, sem condicoes a mostrar, o comeco do texto."""
    resto = (a.get("resumo") or "")
    resto = resto[len(a["title"]):].lstrip(". ") if resto.startswith(a["title"]) else resto
    condicoes = [(a.get(k) or {}).get("texto") for k in ("confirma", "invalida")]
    dito = re.sub(r"^(confirma|invalida)\w* com ", "", resto.lower())
    if any(c and dito == c.lower() for c in condicoes) or (not resto and any(condicoes)):
        return ""                                              # a condicao ja vai no campo dela
    return resto or a.get("text") or ""


def leva_marca(data_path, origem):
    """Copia as imagens da marca para MQL5\\Images\\GoldTFM, de onde o indicador as carrega. Sem elas ele escreve o nome.

    -> quantas foram gravadas (0 = ja estavam la, iguais)."""
    destino, n = os.path.join(data_path, "MQL5", "Images", FOLDER), 0
    for nome in sorted(os.listdir(origem)):
        if not nome.endswith(".bmp"):
            continue
        with open(os.path.join(origem, nome), "rb") as f:
            novo = f.read()
        alvo = os.path.join(destino, nome)
        try:
            with open(alvo, "rb") as f:
                if f.read() == novo:
                    continue
        except OSError:
            os.makedirs(destino, exist_ok=True)
        with open(alvo, "wb") as f:
            f.write(novo)
        n += 1
    return n


class Avisos:
    """Avisos da IA dentro do MetaTrader 5: texto sempre, som e voz so quando e ele que fala.

    O indicador so le e toca. O numero de cada audio cresce sempre, e uma variavel global do terminal garante que um unico
    grafico o toque; um numero antigo ou vencido e ignorado.
    """

    VIVO = 15                     # segundos: o indicador escreve o retorno a cada 5 s e assim que toca

    def __init__(self, pasta, clock=time.time):
        self.pasta, self.clock = pasta, clock
        self.numero, self.cortes, self.tocar, self.dono = 0, 0, None, None
        self.offset, self.ultimo, self._visto, self._lido = 0, None, 0.0, {}
        self.error = None

    def retornos(self, now=None, idade=1.0):
        """Respostas dos graficos, lidas no maximo uma vez por segundo."""
        now = self.clock() if now is None else now
        if now - self._visto >= idade or now < self._visto:
            self._visto, self._lido = now, read_returns(self.pasta())
        return self._lido

    def graficos(self, now):
        """Graficos com o indicador novo respondendo agora."""
        return {tf: r for tf, r in self.retornos(now).items() if "sound" in r and now - r["utc"] < self.VIVO}

    def disponivel(self, now):
        vivos = self.graficos(now)
        return bool(vivos) and not any(r["muted"] for r in vivos.values())

    def silenciado(self, now):
        return any(r["muted"] for r in self.graficos(now).values())

    def toca(self, msg, audio, now):
        """Entrega o audio ao indicador. -> True se os arquivos foram gravados."""
        base = self.pasta()
        if not base:
            return False
        numero = max(self.numero + 1, int(now))            # cresce mesmo depois de reiniciar o programa
        nome = "aviso_%d.wav" % (numero % 4)
        try:
            os.makedirs(folder(base), exist_ok=True)
            with open(os.path.join(folder(base), nome), "wb") as f:
                f.write(audio["wav"])
        except OSError as e:
            self.error = "%s: %s" % (e.__class__.__name__, e)
            return False
        self.numero, self.dono = numero, msg["id"]
        self.tocar = (numero, int(now) + 8, "%s\\%s" % (FOLDER, nome), int(round(audio["segundos"])))
        return self.grava(now)

    def confirmou(self, msg):
        if self.dono != msg["id"] or not self.tocar:
            return False
        return any(r.get("sound") == self.tocar[0] and r.get("sound_ok") == 1 for r in self.retornos(idade=0.4).values())

    def para(self):
        if self.tocar:
            self.cortes, self.tocar = self.cortes + 1, None
            self.grava(self.clock())

    def grava(self, now, estado=None, alertas=None, offset_s=None, mostrar=True):
        """Escreve o avisos.txt. Sem argumentos, repete o ultimo estado conhecido (com o audio da vez).

        estado: (codigo, texto, tom, quem fala). O tom so e "ok" quando a analise foi mesmo conferida ha pouco."""
        base = self.pasta()
        if not base:
            return False
        if estado is not None:
            self.ultimo = (estado, alertas or [], mostrar)
        if offset_s is not None:
            self.offset = offset_s
        (codigo, texto, tom, quem), linhas, mostrar = self.ultimo or (("ativo", "", "aviso", ""), [], True)
        out = ["A;%d;%d;%s;%s;%d;%s;%s" % (now, now + self.offset, clean(codigo, 20), clean(texto, 120), 1 if mostrar else 0, clean(tom, 10),
                                           clean(quem, 40)), "P;%d" % self.cortes]            # o corte vem antes: nunca corta o som novo
        if self.tocar and now <= self.tocar[1]:
            out.append("T;%d;%d;%s;%d" % self.tocar)
        for a in linhas[-6:]:
            out.append(";".join(["E", str(a["seq"]), str(a["time"]), str(int(a["time"] + self.offset)), clean(a.get("tipo"), 20),
                                 str({"baixa": 0, "media": 1, "alta": 2, "critica": 3}.get(a.get("prioridade"), 0)), a.get("tf") or "",
                                 str(a.get("dir") or 0), clean(a["title"], 90), clean(detalhe(a), 200), clean(a.get("estado"), 20),
                                 continua((a.get("confirma") or {}).get("texto"), 160), continua((a.get("invalida") or {}).get("texto"), 160)]))
        good, why = write(base, "avisos.txt", "#GoldTFM;%d;avisos\n%s\n#END;%d\n" % (FORMAT, "\n".join(out), len(out)))
        self.error = None if good else why
        return good


ROBOT_FILE = "robo_stopalvo.txt"
ROBOT_FIELDS = (("robo", "name", str), ("versao", "version", str), ("utc", "utc", int), ("ligado", "on", lambda v: v == "1"),
                ("saida", "exit", int), ("impede", "blocked", str), ("simbolo", "symbol", str), ("segundos", "period", int),
                ("modo", "mode", str), ("stop", "stop", float), ("alvo", "target", float), ("tratadas", "handled", int),
                ("falha", "failure", int))


def read_robot(data_path):
    """O ultimo sinal de vida do robo de stop e alvo (OURO_StopAlvo). -> dict ou None (nunca ligado ou arquivo incompleto)."""
    if not data_path:
        return None
    try:
        with open(os.path.join(folder(data_path), ROBOT_FILE), encoding="utf-8", errors="replace") as f:
            rows = [r for r in f.read(4000).replace("\r", "").split("\n") if r]
    except OSError:
        return None
    if len(rows) < 3 or rows[0] != "#GoldTFM-robo;1" or rows[-1] != "#END":
        return None
    got = dict(r.split(";", 1) for r in rows[1:-1] if ";" in r)
    try:
        return {key: cast(got[name]) for name, key, cast in ROBOT_FIELDS}
    except (KeyError, ValueError):
        return None


def robot_installed(data_path):
    """O robo de stop e alvo esta compilado neste terminal?"""
    return bool(data_path) and os.path.isfile(os.path.join(data_path, "MQL5", "Experts", "OURO_StopAlvo.ex5"))


# ------------------------------------------------------------------ instalacao dos arquivos .mq5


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
        os.makedirs(folder(data_path), exist_ok=True)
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
        for name in TARGETS:                  # os indicadores primeiro: o script procura as versoes compiladas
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
                     "cliques em OURO_Configurar. O INSTALAR_NO_MT5.bat faz isso sozinho, com cópia de segurança." % len(rep["compiled"]))
    elif rep["failed"]:
        bad = "; ".join("%s (%s)" % (f["file"], f["detail"] or "sem detalhe") for f in rep["failed"])
        parts.append("A compilação falhou em: %s. Envie esta mensagem para corrigirmos; enquanto isso, o LEIA-ME "
                     "traz a configuração manual." % bad)
    parts.extend(rep["notes"])
    return " ".join(parts)
