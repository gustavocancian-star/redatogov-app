"""
Historico das marcacoes da IA e avaliacao de desempenho.

O que este modulo faz
  1. REGISTRA cada marcacao nova no momento em que ela e identificada: armadilhas de liquidez, cenarios de
     entrada (compra/venda), rompimentos e mudancas de estrutura (BOS/CHOCH), divergencias de RSI e noticias
     de alto impacto com direcao para o ouro. Cada registro guarda horario, preco da corretora, tempo grafico,
     tipo, interpretacao, justificativas, direcao esperada, grau de confianca, condicoes de confirmacao e de
     invalidacao, alvo, contexto de mercado e um retrato do grafico (as barras de antes e o desenho).
  2. GUARDA tudo em arquivos que so recebem acrescimos (uma linha por registro) com cadeia de hash: cada
     linha leva o hash da anterior. Mudar ou apagar uma linha antiga quebra a cadeia e o painel avisa. Nao
     existe funcao para alterar um registro: o que foi previsto fica como foi previsto.
  3. AVALIA, so com as barras reais do MetaTrader 5, o que o preco fez depois: deslocamento em 5, 15, 30 e
     60 minutos (4 h e 24 h quando o prazo da marcacao chega la), maior movimento a favor e contra, tempo
     ate a confirmacao e ate o desfecho, se o alvo foi atingido, se houve invalidacao.
  4. CLASSIFICA pelos criterios gravados junto com a marcacao: ACERTO, PARCIAL, ERRO, NAO CONFIRMADO ou
     INCONCLUSIVO. A previsao nunca serve de prova dela mesma, e um movimento momentaneo a favor nao basta.
  5. RESUME (com intervalos de confianca), SUGERE ajustes quando a diferenca e estatisticamente clara e
     EXPORTA para planilha.

Os criterios tem versao (CRITERIA_VERSION). Toda mudanca entra em CRITERIA_LOG e cada registro e cada
avaliacao guardam a versao usada, para comparar o desempenho antes e depois.
"""

import csv
import hashlib
import io
import json
import math
import os
import re
import threading
import time
from datetime import datetime, timezone

import structure
from marketcal import session_of

# ------------------------------------------------------------------ criterios (versionados)

CRITERIA_VERSION = "1"
CRITERIA = {
    # prazo de avaliacao, em minutos de pregao (so contam minutos com barra do MT5: fim de semana e pausa nao contam)
    "horizon_min": {"1m": 60, "5m": 240, "15m": 480, "1h": 1440, "4h": 4320, "news": 120},
    "generic_target_atr": 1.0,       # BOS/CHOCH, divergencia e noticia: alvo de referencia = 1 ATR a favor
    "generic_invalid_max_atr": 1.5,  # invalidacao estrutural limitada a 1,5 ATR do preco da identificacao
    "news_atr_tf": "15m",            # noticia: ATR de referencia do grafico de 15 min
    "partial_frac": 0.5,             # PARCIAL: andou pelo menos metade do caminho ate o alvo, por fechamento
    "against_frac": 0.5,             # ERRO no fim do prazo: terminou contra por pelo menos metade da distancia
    "trap_max_wait_bars": 8,         # armadilha: barras do proprio tempo grafico para a confirmacao aparecer
    "min_target_gap_atr": 0.25,      # alvo da armadilha a pelo menos 0,25 ATR alem da confirmacao
    "event_window_min": 30,          # desfecho ate 30 min depois de indicador de alto impacto -> INCONCLUSIVO
    "m1_max_horizon_min": 1440,      # prazos maiores que 24 h sao avaliados com barras de 5 min
    "snapshot_bars": 80,             # barras guardadas no retrato do grafico
    "path_max_bars": 240,            # barras de depois guardadas no desfecho
    "stale_days": 7,                 # sem dados do MT5 por 7 dias depois do prazo -> INCONCLUSIVO
}
CRITERIA_LOG = [
    {"version": "1", "date": "2026-11-13", "summary": "Versão inicial dos critérios de registro e de avaliação.",
     "details": [
         "Marcações registradas: armadilhas (em formação ou confirmadas), cenários com entrada, stop e alvo, "
         "BOS, CHOCH, divergências de RSI e notícias de alto impacto confirmadas com direção para o ouro.",
         "Só entram marcações feitas com preços do MetaTrader 5, em barras fechadas, no momento em que surgem "
         "(nada é registrado retroativamente).",
         "Avaliação só com barras do MetaTrader 5 (1 min; 5 min quando o prazo passa de 24 h).",
         "Armadilha: confirma com fechamento do próprio tempo gráfico além da confirmação, em até 8 barras; "
         "invalida com fechamento além do extremo; alvo (liquidez oposta ou projeção) vale por toque depois "
         "da confirmação.",
         "Cenário: um por lado e tempo gráfico de cada vez (enquanto um cenário comprador de M5 está em avaliação, "
         "outro comprador de M5 não é registrado); gatilho quando o preço toca a região de entrada; stop e alvo valem "
         "por toque; stop e alvo na mesma barra de 1 min = INCONCLUSIVO.",
         "BOS, CHOCH, divergência e notícia: alvo de 1 ATR a favor e invalidação no nível estrutural (no "
         "máximo 1,5 ATR; notícia: 1 ATR de 15 min contra), ambos por fechamento de barra de 1 min.",
         "PARCIAL: sem alvo e sem invalidação no prazo, mas andou ao menos metade do caminho (por "
         "fechamento). ERRO no fim do prazo: terminou contra por ao menos metade da distância.",
         "INCONCLUSIVO: desfecho até 30 min depois de indicador dos EUA de alto impacto (marcações técnicas), "
         "stop e alvo na mesma barra, ou falta de dados do MetaTrader 5.",
         "O resultado é decidido uma única vez (alvo, invalidação, expiração ou fim do prazo) e não muda mais. "
         "O acompanhamento continua até o fim do prazo da marcação, mesmo depois do resultado: deslocamento em "
         "5, 15, 30 e 60 min (e 4 h e 24 h quando o prazo chega lá) e comportamento (continuidade ou reversão).",
         "Maior movimento a favor e contra: da identificação até o resultado (zero quando o preço nunca foi "
         "para aquele lado).",
     ]},
]

KIND_LABEL = {"armadilha": "Armadilha de liquidez", "cenario": "Cenário de entrada", "bos": "BOS (rompimento de estrutura)",
              "choch": "CHOCH (mudança de estrutura)", "divergencia": "Divergência de RSI", "noticia": "Notícia de alto impacto"}
TF_LABEL = {"1m": "M1", "5m": "M5", "15m": "M15", "1h": "H1", "4h": "H4", "news": "Notícia"}
TF_SECONDS = {"1m": 60, "5m": 300, "15m": 900, "1h": 3600, "4h": 14400}
TF_NEXT = {"1m": "5m", "5m": "15m", "15m": "1h", "1h": "4h", "4h": "1d"}
WINDOWS = (5, 15, 30, 60, 240, 1440)
ACERTO, PARCIAL, ERRO, NAO, INC = "ACERTO", "PARCIAL", "ERRO", "NÃO CONFIRMADO", "INCONCLUSIVO"
STATUSES = (ACERTO, PARCIAL, ERRO, NAO, INC)
SESSION_LABEL = {"asia": "Ásia", "londres": "Londres", "ny": "Nova York"}
GENESIS = "0" * 64


def r2(x):
    return None if x is None else round(float(x), 2)


def money(x):
    return ("%.2f" % x).replace(".", ",") if x is not None else "?"


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def chain_hash(prev, obj):
    return hashlib.sha256((prev + canonical(obj)).encode("utf-8")).hexdigest()


def record_id(key):
    return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


def detector_signature():
    """Versao dos parametros de deteccao (mudou o detector, muda a assinatura gravada no registro)."""
    return hashlib.sha1(canonical(structure.PARAMS).encode("utf-8")).hexdigest()[:10]


TREND_WORD = {1: "alta", -1: "baixa", "up": "alta", "down": "baixa"}


def sign_of(direction):
    return 1 if direction == "alta" else (-1 if direction == "baixa" else 0)


def local_text(ts):
    return datetime.fromtimestamp(ts).strftime("%d/%m/%Y %H:%M:%S")


def is_decided(out):
    """A marcacao ja tem resultado (que nao muda mais)? Avaliacoes antigas so tinham "final"."""
    return bool(out) and bool(out.get("decided", out.get("final")))


# o que foi decidido no resultado; avaliacoes seguintes so acrescentam o acompanhamento (janelas, comportamento)
DECISION_FIELDS = ("status", "decided", "decided_at", "reason", "confirmed_at", "confirm_min", "entered_at", "target_at",
                   "invalidated_at", "resolved_at", "resolve_min", "target_hit", "invalidated", "event", "mfe", "mae",
                   "mfe_atr", "mae_atr", "criteria")


def merge(prev, new):
    """Junta uma avaliacao nova a anterior: depois de decidido, o resultado (e como ele foi decidido) fica como
    estava; da avaliacao nova entram so o acompanhamento e o encerramento. Janela ja medida nao e medida de novo."""
    if not is_decided(prev):
        return new
    out = dict(new)
    for k in DECISION_FIELDS:
        if k in prev:
            out[k] = prev[k]
    out["decided"] = True
    wins = dict(new.get("windows") or {})
    wins.update(prev.get("windows") or {})
    out["windows"] = wins
    for k in ("behavior", "last_close", "tracked_min"):
        if out.get(k) is None:
            out[k] = prev.get(k)
    return out


# ------------------------------------------------------------------ armazenamento (so acrescenta)

class Journal:
    """Registros e avaliacoes em dois arquivos JSONL com cadeia de hash.

    registros.jsonl : {"seq", "prev", "hash", "rec"}  um por marcacao, gravado uma unica vez
    avaliacoes.jsonl: {"seq", "prev", "hash", "out"}  cada mudanca de situacao de uma marcacao
    """

    REC_FILE, OUT_FILE = "registros.jsonl", "avaliacoes.jsonl"

    def __init__(self, folder=None):
        self.lock = threading.RLock()
        self.folder = None
        self.records, self.order, self.keys = {}, [], set()
        self.outcomes, self.timeline = {}, {}
        self.rec_head = self.out_head = GENESIS
        self.rec_seq = self.out_seq = 0
        self.problems, self.altered = [], set()
        if folder:
            self.attach(folder)

    def attach(self, folder):
        os.makedirs(folder, exist_ok=True)
        with self.lock:
            self.folder = folder
            self.__init_state()
            self._load()

    def __init_state(self):
        self.records, self.order, self.keys = {}, [], set()
        self.outcomes, self.timeline = {}, {}
        self.rec_head = self.out_head = GENESIS
        self.rec_seq = self.out_seq = 0
        self.problems, self.altered = [], set()

    def _lines(self, name):
        try:
            with open(os.path.join(self.folder, name), encoding="utf-8") as f:
                return f.read().split("\n")
        except OSError:
            return []

    def _load(self):
        prev = GENESIS
        for i, line in enumerate(self._lines(self.REC_FILE), 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                rec, stored = row["rec"], row["hash"]
            except (ValueError, KeyError, TypeError):
                self.problems.append("registros: linha %d ilegível (gravação interrompida ou arquivo editado)" % i)
                continue
            if row.get("prev") != prev:
                self.problems.append("registros: antes da linha %d havia um registro que foi apagado ou alterado" % i)
                self.altered.add(rec.get("id"))
            if chain_hash(row.get("prev", ""), rec) != stored:
                self.problems.append("registros: a linha %d foi alterada depois de gravada (%s)" % (i, rec.get("id")))
                self.altered.add(rec.get("id"))
            prev = stored
            self.rec_seq = max(self.rec_seq, int(row.get("seq") or 0))
            if rec.get("id") and rec["id"] not in self.records:
                self.records[rec["id"]] = rec
                self.order.append(rec["id"])
                self.keys.add(rec.get("key"))
        self.rec_head = prev
        prev = GENESIS
        for i, line in enumerate(self._lines(self.OUT_FILE), 1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
                out, stored = row["out"], row["hash"]
            except (ValueError, KeyError, TypeError):
                self.problems.append("avaliações: linha %d ilegível" % i)
                continue
            if row.get("prev") != prev or chain_hash(row.get("prev", ""), out) != stored:
                self.problems.append("avaliações: a linha %d foi alterada ou veio fora de ordem" % i)
            prev = stored
            self.out_seq = max(self.out_seq, int(row.get("seq") or 0))
            self.outcomes[out["id"]] = out
            self.timeline.setdefault(out["id"], []).append(self._step(out))
        self.out_head = prev

    @staticmethod
    def _step(out):
        return {"at": out.get("evaluated_at"), "status": out.get("status"), "decided": is_decided(out),
                "final": bool(out.get("final")), "reason": out.get("reason"), "tracking": out.get("tracking"),
                "criteria": out.get("criteria")}

    def _append(self, name, row):
        if not self.folder:
            return
        with open(os.path.join(self.folder, name), "a", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
            f.flush()
            try:
                os.fsync(f.fileno())
            except OSError:
                pass

    def add(self, rec):
        """Grava uma marcacao nova. -> o registro gravado, ou None se a mesma marcacao ja estava la."""
        with self.lock:
            if rec["key"] in self.keys:
                return None
            rec = dict(rec, id=record_id(rec["key"]))
            self.rec_seq += 1
            row = {"seq": self.rec_seq, "prev": self.rec_head, "rec": rec}
            row["hash"] = chain_hash(self.rec_head, rec)
            self._append(self.REC_FILE, row)
            self.rec_head = row["hash"]
            self.records[rec["id"]] = rec
            self.order.append(rec["id"])
            self.keys.add(rec["key"])
            return rec

    def set_outcome(self, out):
        """Guarda a avaliacao. O resultado decidido nunca e reescrito (merge) e o acompanhamento encerrado nao e
        reaberto. Vai para o arquivo quando a situacao muda: primeira avaliacao, resultado decidido, encerramento."""
        with self.lock:
            last = self.outcomes.get(out["id"])
            if last and last.get("final"):
                return False                               # o desfecho registrado nao e reescrito
            out = merge(last, out)
            changed = (not last or last.get("status") != out.get("status") or is_decided(last) != is_decided(out)
                       or bool(last.get("final")) != bool(out.get("final")))
            self.outcomes[out["id"]] = out
            if not changed:
                return False
            self.out_seq += 1
            row = {"seq": self.out_seq, "prev": self.out_head, "out": out}
            row["hash"] = chain_hash(self.out_head, out)
            self._append(self.OUT_FILE, row)
            self.out_head = row["hash"]
            self.timeline.setdefault(out["id"], []).append(self._step(out))
            return True

    def open_records(self):
        """Marcacoes ainda acompanhadas (sem resultado, ou com resultado e dentro do prazo)."""
        with self.lock:
            return [self.records[i] for i in self.order if not (self.outcomes.get(i) or {}).get("final")]

    def undecided_records(self):
        """Marcacoes ainda sem resultado."""
        with self.lock:
            return [self.records[i] for i in self.order if not is_decided(self.outcomes.get(i))]

    def rows(self):
        with self.lock:
            return [(self.records[i], self.outcomes.get(i)) for i in self.order]

    def get(self, rid):
        with self.lock:
            rec = self.records.get(rid)
            if not rec:
                return None
            return {"record": rec, "outcome": self.outcomes.get(rid), "timeline": list(self.timeline.get(rid, [])),
                    "altered": rid in self.altered}

    def integrity(self):
        with self.lock:
            return {"ok": not self.problems, "records": len(self.order), "evaluations": self.out_seq,
                    "problems": self.problems[:20], "head": self.rec_head[:16], "folder": self.folder}


# ------------------------------------------------------------------ contexto e retrato do grafico

def compact(bars, n):
    return [[int(b[0]), r2(b[1]), r2(b[2]), r2(b[3]), r2(b[4])] for b in bars[-n:]]


def side_confidence(sc, direction):
    """Grau de confianca: as confirmacoes que o cenario do mesmo lado somava naquele momento."""
    if not sc:
        return None
    want = "buy" if direction == "alta" else ("sell" if direction == "baixa" else None)
    s = next((x for x in sc.get("scenarios", []) if x.get("id") == want), None)
    if not s or not s.get("max"):
        return None
    return {"points": int(s["points"]), "max": int(s["max"]), "pct": int(round(100.0 * s["points"] / s["max"])),
            "text": "%d de %d confirmações a favor" % (s["points"], s["max"])}


def market_context(t0, tf, direction, an, view, mtf=None, news=None, events=None):
    """Condicoes de mercado no momento da identificacao (para filtros e para as sugestoes)."""
    atrs = [a for a in structure.atr_list(view)[-120:] if a] if view else []
    a = (an or {}).get("atr") or (atrs[-1] if atrs else None)
    med = sorted(atrs)[len(atrs) // 2] if atrs else None
    ratio = round(a / med, 2) if a and med else None
    vol = None if ratio is None else ("baixa" if ratio < 0.8 else ("alta" if ratio > 1.25 else "normal"))
    trend = TREND_WORD.get(((an or {}).get("trend") or {}).get("dir"), "lateral")
    nxt = TF_NEXT.get(tf)
    higher = next((m.get("dir") for m in (mtf or []) if m.get("tf") == nxt), None)
    higher = {"up": 1, "down": -1}.get(higher, higher)
    higher_txt = TREND_WORD.get(higher, "lateral") if higher is not None else None
    d = sign_of(direction)
    if higher in (1, -1) and d:
        align = "a favor" if higher == d else "contra"
    else:
        align = "sem tendência"
    recent = []
    for it in (news or {}).get("items", []):
        if it.get("relevance") == "alto" and it.get("confirmed") and it.get("stance") != "relato" and \
                0 <= t0 - it.get("published", 0) <= 3600:
            recent.append({"title": str(it.get("title"))[:140], "impact": it.get("impact"),
                           "age_min": int((t0 - it["published"]) // 60), "id": it.get("id")})
    high = [e for e in (events or []) if e.get("impact") == "alto"]
    nxt_ev = min((e for e in high if e["time"] >= t0), key=lambda e: e["time"], default=None)
    near = [e for e in high if abs(e["time"] - t0) <= 3600]
    return {
        "session": session_of(t0), "volatility": vol, "atr_ratio": ratio, "trend_tf": trend, "trend_higher": higher_txt,
        "alignment": align, "news_recent": recent[:5], "news_high_60": bool(recent),
        "event_next": {"title": nxt_ev["title"], "time": nxt_ev["time"],
                       "in_min": int((nxt_ev["time"] - t0) // 60)} if nxt_ev else None,
        "event_near": bool(near),
    }


def _base(kind, tf, key, t0, bar_time, quote, direction, pattern, description, justification, confirm, invalidation,
          target, atr, horizon, snapshot, context, confidence, evidence=None, extra=None):
    rec = {
        "key": key, "kind": kind, "kind_label": KIND_LABEL[kind], "tf": tf, "pattern": pattern,
        "symbol": quote.get("symbol"), "source": "mt5",
        "identified_at": round(float(t0), 3), "identified_text": local_text(t0), "bar_time": int(bar_time),
        "price": {"bid": r2(quote.get("bid")), "ask": r2(quote.get("ask")),
                  "spread": r2(quote["ask"] - quote["bid"]) if quote.get("ask") and quote.get("bid") else None},
        "direction": direction, "description": description, "justification": [str(x) for x in justification if x],
        "confirm": confirm, "invalidation": invalidation, "target": target, "atr": r2(atr),
        "horizon_min": int(horizon), "confidence": confidence, "evidence": evidence, "context": context,
        "snapshot": snapshot, "criteria": CRITERIA_VERSION, "detector": detector_signature(),
    }
    if extra:
        rec.update(extra)
    return rec


def _snapshot(view, closed, tf, marks):
    return {"tf": tf, "bars": compact(view[:closed], CRITERIA["snapshot_bars"]), "marks": marks}


def trap_record(tr, an, tf, t0, quote, view, closed, sc=None, ctx=None):
    up = tr["dir"] == "up"                                   # bear trap: expectativa de alta
    direction = "alta" if up else "baixa"
    a = an.get("atr") or 0.0
    conf, inv = tr["confirm"], tr["invalid"]
    gap = CRITERIA["min_target_gap_atr"] * a
    side = "above" if up else "below"
    cands = [lv for lv in an["levels"][side] if (lv["price"] > conf + gap if up else lv["price"] < conf - gap)]
    if cands:
        lv = min(cands, key=lambda x: x["price"]) if up else max(cands, key=lambda x: x["price"])
        target, tlabel = lv["price"], "liquidez %s: %s %s" % ("acima" if up else "abaixo", lv["label"], money(lv["price"]))
    else:
        span = max(abs(inv - conf), gap)
        target = conf + span if up else conf - span
        tlabel = "projeção do percurso da armadilha (%s)" % money(target)
    label = TF_LABEL[tf]
    beyond, back = ("acima", "abaixo") if up else ("abaixo", "acima")
    state = tr["state"]
    desc = ("%s em %s %s: o preço passou do nível, atraiu %s e voltou. Expectativa de %s%s." % (
        tr["title"], tr["level_label"], money(tr["level"]), "vendedores" if up else "compradores", direction,
        " (já confirmada)" if state == "confirmed" else " depois da confirmação"))
    just = list(tr.get("evidence") or []) + ["evidência %d/100" % tr["score"] if tr.get("score") is not None else ""]
    marks = [{"type": "box", "t1": tr["t_start"], "t2": tr["t_reclaim"], "p1": tr["level"], "p2": tr["extreme"],
              "label": tr["title"]},
             {"type": "hline", "price": conf, "role": "confirm", "label": "Confirmação %s" % money(conf)},
             {"type": "hline", "price": inv, "role": "invalid", "label": "Invalidação %s" % money(inv)},
             {"type": "hline", "price": r2(target), "role": "target", "label": "Alvo %s" % money(target)}]
    bar_time = tr["t_confirm"] if state == "confirmed" and tr.get("t_confirm") else tr["t_reclaim"]
    return _base(
        "armadilha", tf, "%s|armadilha|%s|%d|%d" % (tf, tr["side"], tr["t_start"], int(round(tr["level"] * 100))),
        t0, bar_time, quote, direction, tr["title"], desc, just,
        {"rule": "close_tf", "level": conf, "state": state,
         "text": "Já confirmada na identificação." if state == "confirmed" else
         "Fechamento de uma barra de %s %s de %s em até %d barras." % (label, beyond, money(conf), CRITERIA["trap_max_wait_bars"])},
        {"rule": "close_tf", "level": inv,
         "text": "Fechamento de uma barra de %s %s de %s (o extremo da armadilha)." % (label, back, money(inv))},
        {"rule": "touch", "price": r2(target), "text": "Alvo: %s, depois da confirmação." % tlabel},
        a, CRITERIA["horizon_min"][tf], _snapshot(view, closed, tf, marks), ctx, side_confidence(sc, direction),
        evidence=tr.get("score"), extra={"subtype": tr.get("kind"), "state_at_identification": state})


def structure_record(e, an, tf, t0, quote, view, closed, sc=None, ctx=None):
    up = e["dir"] == "up"
    direction = "alta" if up else "baixa"
    a = an.get("atr") or 0.0
    p0 = quote["bid"]
    d = 1 if up else -1
    target = p0 + d * CRITERIA["generic_target_atr"] * a
    inv, capped = e["level"], False
    lim = CRITERIA["generic_invalid_max_atr"] * a
    if a and abs(p0 - inv) > lim:
        inv, capped = p0 - d * lim, True
    kind = "choch" if e["type"] == "CHOCH" else "bos"
    beyond, back = ("acima", "abaixo") if up else ("abaixo", "acima")
    what = "topo" if up else "fundo"
    trend = TREND_WORD.get(an["trend"]["dir"], "lateral")
    if kind == "bos":
        desc = "BOS de %s: fechamento %s do último %s relevante (%s), a favor da estrutura. Expectativa de continuação." % (
            direction, beyond, what, money(e["level"]))
    else:
        desc = "CHOCH de %s: fechamento %s do último %s relevante (%s), contra a estrutura anterior. Possível mudança para %s." % (
            direction, beyond, what, money(e["level"]), direction)
    just = ["Fechamento de %s %s de %s, rompendo o %s formado em %s" % (TF_LABEL[tf], beyond, money(e["level"]), what,
                                                                         local_text(e["swing_t"])[:16]),
            "Estrutura do %s depois do rompimento: %s" % (TF_LABEL[tf], trend)]
    if ctx and ctx.get("trend_higher"):
        just.append("Tempo maior (%s): %s" % (TF_LABEL.get(TF_NEXT.get(tf), TF_NEXT.get(tf)), ctx["trend_higher"]))
    marks = [{"type": "segment", "t1": e["swing_t"], "p1": e["level"], "t2": e["t"], "p2": e["level"], "label": e["type"]},
             {"type": "hline", "price": r2(inv), "role": "invalid", "label": "Invalidação %s" % money(inv)},
             {"type": "hline", "price": r2(target), "role": "target", "label": "Alvo 1 ATR %s" % money(target)}]
    return _base(
        kind, tf, "%s|%s|%s|%d" % (tf, kind, e["dir"], e["t"]), t0, e["t"], quote, direction, e["type"], desc, just,
        {"rule": "target", "text": "Confirma quando uma barra de 1 min fecha %s de %s (1 ATR a favor) antes da invalidação."
         % (beyond, money(target))},
        {"rule": "close_m1", "level": r2(inv), "text": "Fechamento de uma barra de 1 min %s de %s (%s)." % (
            back, money(inv), "nível rompido" if not capped else "1,5 ATR contra; o nível rompido estava mais longe")},
        {"rule": "close_m1", "price": r2(target), "text": "1 ATR a favor: %s." % money(target)},
        a, CRITERIA["horizon_min"][tf], _snapshot(view, closed, tf, marks), ctx, side_confidence(sc, direction))


def divergence_record(dv, an, tf, t0, quote, view, closed, sc=None, ctx=None):
    up = dv["dir"] == "up"
    direction = "alta" if up else "baixa"
    a = an.get("atr") or 0.0
    p0 = quote["bid"]
    d = 1 if up else -1
    target = p0 + d * CRITERIA["generic_target_atr"] * a
    inv, capped = dv["p2"], False
    lim = CRITERIA["generic_invalid_max_atr"] * a
    if a and abs(p0 - inv) > lim:
        inv, capped = p0 - d * lim, True
    beyond, back = ("acima", "abaixo") if up else ("abaixo", "acima")
    if up:
        desc = ("Divergência de alta no RSI: o preço fez fundo mais baixo (%s → %s) e o RSI fundo mais alto (%s → %s). "
                "A queda perde força; expectativa de alta." % (money(dv["p1"]), money(dv["p2"]), dv["r1"], dv["r2"]))
    else:
        desc = ("Divergência de baixa no RSI: o preço fez topo mais alto (%s → %s) e o RSI topo mais baixo (%s → %s). "
                "A alta perde força; expectativa de baixa." % (money(dv["p1"]), money(dv["p2"]), dv["r1"], dv["r2"]))
    just = ["%s em %s e %s" % ("Fundos" if up else "Topos", local_text(dv["t1"])[:16], local_text(dv["t2"])[:16]),
            "RSI 14: %s → %s" % (dv["r1"], dv["r2"])]
    marks = [{"type": "segment", "t1": dv["t1"], "p1": dv["p1"], "t2": dv["t2"], "p2": dv["p2"], "label": "div. RSI"},
             {"type": "hline", "price": r2(inv), "role": "invalid", "label": "Invalidação %s" % money(inv)},
             {"type": "hline", "price": r2(target), "role": "target", "label": "Alvo 1 ATR %s" % money(target)}]
    return _base(
        "divergencia", tf, "%s|divergencia|%s|%d" % (tf, dv["type"], dv["t2"]), t0, dv["t_known"], quote, direction,
        "Divergência de %s" % ("alta" if up else "baixa"), desc, just,
        {"rule": "target", "text": "Confirma quando uma barra de 1 min fecha %s de %s (1 ATR a favor) antes da invalidação."
         % (beyond, money(target))},
        {"rule": "close_m1", "level": r2(inv), "text": "Fechamento de uma barra de 1 min %s de %s (%s)." % (
            back, money(inv), "extremo da divergência" if not capped else "1,5 ATR contra")},
        {"rule": "close_m1", "price": r2(target), "text": "1 ATR a favor: %s." % money(target)},
        a, CRITERIA["horizon_min"][tf], _snapshot(view, closed, tf, marks), ctx, side_confidence(sc, direction))


def scenario_record(s, an, tf, t0, quote, view, closed, sc=None, ctx=None):
    up = s["id"] == "buy"
    direction = "alta" if up else "baixa"
    a = an.get("atr") or 0.0
    lo, hi = s["entry"]["lo"], s["entry"]["hi"]
    active = s["state"] == "ativo"
    desc = "%s: %s. %s" % (s["title"], s.get("setup") or "", s.get("trigger") or "")
    just = list(s.get("confirm") or []) + ["Contra: %s" % x for x in (s.get("against") or [])] + \
        ["Faltava: %s" % x for x in (s.get("missing") or [])]
    marks = [{"type": "zone", "lo": lo, "hi": hi, "label": "Região de entrada"},
             {"type": "hline", "price": s["stop"], "role": "invalid", "label": "Stop %s" % money(s["stop"])},
             {"type": "hline", "price": s["target"], "role": "target", "label": "Alvo %s" % money(s["target"])}]
    source = hashlib.sha1((s.get("setup") or "").encode("utf-8")).hexdigest()[:10]
    return _base(
        "cenario", tf, "%s|cenario|%s|%s" % (tf, s["id"], source), t0, an["last_time"], quote, direction,
        "Cenário %s" % ("comprador" if up else "vendedor"), desc.strip(), just,
        {"rule": "touch_zone", "lo": r2(lo), "hi": r2(hi), "state": s["state"],
         "text": "Gatilho já ocorrido na identificação (entrada no preço do momento)." if active else
         "Gatilho: o preço tocar a região de entrada %s–%s." % (money(lo), money(hi))},
        {"rule": "touch", "level": r2(s["stop"]), "text": (s.get("invalid") or "") + " Stop técnico em %s." % money(s["stop"])},
        {"rule": "touch", "price": r2(s["target"]), "text": "Alvo %s (%s; R:R %s)." % (
            money(s["target"]), s.get("target_label") or "liquidez", ("%.1f" % (s.get("rr") or 0)).replace(".", ","))},
        a, CRITERIA["horizon_min"][tf], _snapshot(view, closed, tf, marks), ctx, side_confidence(sc, direction),
        extra={"entry_ref": r2(s.get("entry_ref")), "rr": s.get("rr"), "state_at_identification": s["state"]})


def news_record(item, t0, quote, atr_ref, view5=None, sc=None, ctx=None):
    up = item["impact"] == "positivo"
    direction = "alta" if up else "baixa"
    p0 = quote["bid"]
    d = 1 if up else -1
    a = atr_ref or 0.0
    target = p0 + d * CRITERIA["generic_target_atr"] * a
    inv = p0 - d * CRITERIA["generic_target_atr"] * a
    beyond, back = ("acima", "abaixo") if up else ("abaixo", "acima")
    desc = "Notícia %s para o ouro: %s (%s)." % ("positiva" if up else "negativa", item["title"], item.get("source") or "fonte")
    just = [item.get("why"), item.get("effect"),
            "Relevância %s · %s" % (item.get("relevance"), item.get("stance_label") or item.get("stance")),
            "Fontes: %s" % ", ".join(item.get("sources") or [item.get("source") or "?"])]
    marks = [{"type": "vline", "t": int(item["published"]), "label": "Notícia"},
             {"type": "hline", "price": r2(inv), "role": "invalid", "label": "Invalidação %s" % money(inv)},
             {"type": "hline", "price": r2(target), "role": "target", "label": "Alvo 1 ATR %s" % money(target)}]
    snap = {"tf": "5m", "bars": compact(view5 or [], 60), "marks": marks}
    return _base(
        "noticia", "news", "news|%s" % item["id"], t0, int(t0), quote, direction, item.get("label") or "Notícia",
        desc, just,
        {"rule": "target", "text": "Confirma quando uma barra de 1 min fecha %s de %s (1 ATR de 15 min a favor) "
                                   "antes da invalidação." % (beyond, money(target))},
        {"rule": "close_m1", "level": r2(inv), "text": "Fechamento de uma barra de 1 min %s de %s (1 ATR de 15 min contra)."
         % (back, money(inv))},
        {"rule": "close_m1", "price": r2(target), "text": "1 ATR de 15 min a favor: %s." % money(target)},
        a, CRITERIA["horizon_min"]["news"], snap, ctx, side_confidence(sc, direction),
        extra={"news": {"id": item["id"], "title": item["title"], "published": item["published"],
                        "relevance": item.get("relevance"), "stance": item.get("stance"), "source": item.get("source")}})


def collect(an, view, closed, tf, t0, quote, since, upto, sc=None, mtf=None, news=None, events=None, seen_scen=None,
            busy=None):
    """Marcacoes que surgiram em barras fechadas depois de `since` e ate `upto` (horarios das barras).

    busy: lados com cenario ainda em avaliacao ("5m|alta"...): um cenario por lado e tempo grafico de cada vez.
    """
    if not an:
        return []
    out = []

    def ctx(direction):
        return market_context(t0, tf, direction, an, view[:closed], mtf, news, events)

    for tr in an.get("traps", []):
        if tr["state"] not in ("forming", "confirmed") or tr.get("provisional") or tr.get("score") is None:
            continue
        known = tr["t_confirm"] if tr["state"] == "confirmed" and tr.get("t_confirm") else tr["t_reclaim"]
        if since < known <= upto:
            d = "alta" if tr["dir"] == "up" else "baixa"
            out.append(trap_record(tr, an, tf, t0, quote, view, closed, sc, ctx(d)))
    for e in an.get("events", []):
        if e.get("provisional") or not since < e["t"] <= upto:
            continue
        d = "alta" if e["dir"] == "up" else "baixa"
        out.append(structure_record(e, an, tf, t0, quote, view, closed, sc, ctx(d)))
    for dv in (an.get("indicators") or {}).get("divergences", []):
        if since < dv["t_known"] <= upto:
            d = "alta" if dv["dir"] == "up" else "baixa"
            out.append(divergence_record(dv, an, tf, t0, quote, view, closed, sc, ctx(d)))
    for s in (sc or {}).get("scenarios", []):
        if s.get("id") not in ("buy", "sell") or s.get("state") not in ("aguardando", "ativo", "reteste"):
            continue
        if not s.get("entry") or s.get("stop") is None or s.get("target") is None:
            continue
        side = "alta" if s["id"] == "buy" else "baixa"
        if busy and "%s|%s" % (tf, side) in busy:
            continue
        rec = scenario_record(s, an, tf, t0, quote, view, closed, sc, ctx(side))
        if seen_scen is not None and rec["key"] in seen_scen:
            continue
        out.append(rec)
    return out


def busy_sides(undecided):
    """Lados com cenario ainda sem resultado (Journal.undecided_records), no formato que collect() usa."""
    return {"%s|%s" % (r["tf"], r["direction"]) for r in undecided if r["kind"] == "cenario"}


def scenario_keys(an, tf, sc):
    """Chaves dos cenarios que ja existiam quando o registro comecou (nao entram como novos)."""
    keys = set()
    for s in (sc or {}).get("scenarios", []):
        if s.get("id") in ("buy", "sell") and s.get("state") in ("aguardando", "ativo", "reteste") and s.get("entry") \
                and s.get("stop") is not None and s.get("target") is not None:
            source = hashlib.sha1((s.get("setup") or "").encode("utf-8")).hexdigest()[:10]
            keys.add("%s|cenario|%s|%s" % (tf, s["id"], source))
    return keys


def news_candidates(snap, now, max_age=1800):
    """Noticias que valem como analise com direcao: alto impacto, fato confirmado, positiva ou negativa."""
    out = []
    for it in (snap or {}).get("items", []):
        if it.get("relevance") != "alto" or not it.get("confirmed") or it.get("stance") == "relato":
            continue
        if it.get("impact") not in ("positivo", "negativo"):
            continue
        if 0 <= now - it.get("published", 0) <= max_age:
            out.append(it)
    return out


# ------------------------------------------------------------------ avaliacao (so precos do MT5)

def family(kind):
    return {"armadilha": "trap", "cenario": "trade"}.get(kind, "generic")


def evaluate(rec, bars, tfbars=None, now=None, events=(), step=60):
    """Compara a marcacao com o que o preco fez depois. -> avaliacao (dict).

    bars  : barras do MetaTrader 5 [t, o, h, l, c] (1 min; 5 min para prazos longos), horarios em UTC
    tfbars: barras do tempo grafico da marcacao (confirmacao e invalidacao das armadilhas)
    events: indicadores dos EUA (para marcar o que foi decidido por uma divulgacao)

    Duas etapas. RESULTADO ("decided"): decidido pelos criterios gravados (alvo, invalidacao, expiracao, fim do
    prazo) e, depois disso, nunca muda (Journal.set_outcome junta com merge). ACOMPANHAMENTO: o deslocamento em
    5/15/30/60 min (e 4 h/24 h) e o comportamento continuam sendo medidos ate o fim do prazo, mesmo com o resultado
    ja decidido. "final" = prazo inteiro acompanhado (ou dados que nao voltam mais).
    """
    now = time.time() if now is None else now
    t0 = rec["identified_at"]
    d = sign_of(rec["direction"])
    p0 = rec["price"]["bid"]
    atr = rec.get("atr") or 0.0
    hz = rec["horizon_min"]
    need = int(math.ceil(hz * 60.0 / step))
    post = [b for b in bars if b[0] >= t0][:need]
    out = {"id": rec["id"], "criteria": CRITERIA_VERSION, "evaluated_at": int(now), "status": NAO, "decided": False,
           "decided_at": None, "final": False, "tracking": None, "tracked_min": 0, "reason": "", "data": "%d min" % (step // 60),
           "bars": len(post), "confirmed_at": None, "confirm_min": None, "entered_at": None, "target_at": None,
           "invalidated_at": None, "resolved_at": None, "resolve_min": None, "target_hit": False, "invalidated": False,
           "mfe": None, "mae": None, "mfe_atr": None, "mae_atr": None, "windows": {}, "behavior": None, "event": None,
           "last_close": None}
    covered = bool(bars) and bars[0][0] <= t0 + step
    stale = now - t0 > hz * 60 + CRITERIA["stale_days"] * 86400
    if not post:
        if stale:
            out.update(status=INC, decided=True, decided_at=int(now), final=True, tracking="sem barras do MetaTrader 5",
                       reason="Sem barras do MetaTrader 5 para o período da avaliação.")
        else:
            out["reason"] = "Aguardando as primeiras barras depois da identificação."
        return out
    if not covered:
        out.update(status=INC, decided=True, decided_at=int(now), final=True,
                   tracking="interrompido: as barras do MetaTrader 5 disponíveis já não cobrem o início da marcação",
                   reason="As barras do MetaTrader 5 disponíveis não cobrem o início da marcação.")
        return out
    complete = len(post) >= need
    end_time = post[-1][0] + step
    out["tracked_min"] = int(round(len(post) * step / 60.0))
    out["last_close"] = r2(post[-1][4])
    # deslocamento depois da identificacao, a partir do preco gravado (a favor = positivo)
    favs = [d * (b[4] - p0) for b in post] if d else [abs(b[4] - p0) for b in post]
    for w in WINDOWS:
        if w > max(hz, 60):
            continue
        k = int(math.ceil(w * 60.0 / step))
        if len(post) >= k:
            seg = post[:k]
            mv = d * (seg[-1][4] - p0) if d else seg[-1][4] - p0
            fav, adv = _excursion(seg, d, p0)
            out["windows"][str(w)] = {"close": r2(seg[-1][4]), "move": r2(mv), "move_atr": round(mv / atr, 2) if atr else None,
                                      "max_fav": r2(fav), "max_adv": r2(adv), "data": "%d min" % (step // 60)}
    fam = family(rec["kind"])
    if fam == "trade":
        res = _scan_trade(rec, post, step, d)
    elif fam == "trap":
        res = _scan_trap(rec, post, tfbars or [], step, d, end_time if complete else now)
    else:
        res = _scan_generic(rec, post, d, step)
    out.update({k: v for k, v in res.items() if k not in ("status", "reason", "ref", "fav_close", "base", "expired",
                                                         "expired_at", "final_reason")})
    for k in ("confirmed_at", "entered_at", "target_at", "invalidated_at", "resolved_at"):
        if out.get(k):
            out[k] = int(out[k])
    if out.get("confirmed_at"):
        out["confirm_min"] = round((out["confirmed_at"] - t0) / 60.0, 1)
    if res.get("status"):
        out.update(status=res["status"], decided=True, decided_at=out.get("resolved_at"), reason=res["reason"])
    elif res.get("expired"):
        out.update(status=NAO, decided=True, decided_at=res.get("expired_at"), reason=res["reason"])
    elif complete:
        out.update(_horizon_end(rec, res, post, d), decided_at=end_time)
    else:
        out["reason"] = res.get("reason") or "Em andamento: ainda dentro do prazo de %s." % _dur(hz)
    if out.get("decided_at"):
        out["decided_at"] = int(out["decided_at"])
    if out.get("resolved_at"):
        out["resolve_min"] = round((out["resolved_at"] - t0) / 60.0, 1)
    # maior movimento a favor e contra: da identificacao ate o resultado (zero quando nunca foi para aquele lado)
    upto = [b for b in post if not out["decided_at"] or b[0] < out["decided_at"]] or post[:1]
    fav, adv = _excursion(upto, d, p0)
    out["mfe"], out["mae"] = r2(fav), r2(adv)
    if atr:
        out["mfe_atr"], out["mae_atr"] = round(fav / atr, 2), round(adv / atr, 2)
    # desfecho decidido por indicador de alto impacto (so para marcacoes tecnicas)
    if out["decided"] and out["status"] in (ACERTO, ERRO, PARCIAL) and rec["kind"] != "noticia":
        when = out.get("decided_at") or end_time
        for e in events or ():
            if e.get("impact") == "alto" and t0 < e["time"] <= when and when - e["time"] <= CRITERIA["event_window_min"] * 60:
                out["event"] = {"title": e.get("title"), "time": e["time"]}
                out.update(status=INC, reason="Desfecho decidido logo depois da divulgação de %s (%s): resultado prejudicado "
                                               "por condição excepcional. Antes disso: %s" % (
                                                   e.get("title"), local_text(e["time"])[11:16], out["reason"]))
                break
    if out["decided"] or complete:
        ref = res.get("ref") or (CRITERIA["generic_target_atr"] * atr) or 1.0
        out["behavior"] = _behavior(favs, ref)
    # encerramento do acompanhamento: prazo inteiro medido (ou barras que nao vem mais)
    if complete:
        out.update(final=True, tracking="completo: %s de pregão acompanhados" % _dur(hz))
    elif stale:
        if not out["decided"]:
            out.update(status=INC, decided=True, decided_at=int(now),
                       reason="Faltam barras do MetaTrader 5 para completar o prazo da avaliação.")
        out.update(final=True, tracking="incompleto: sem barras do MetaTrader 5 depois de %s de pregão" % _dur(out["tracked_min"]))
    elif out["decided"]:
        out["tracking"] = "acompanhando até o fim do prazo: %s de %s" % (_dur(out["tracked_min"]), _dur(hz))
    return out


def _excursion(bars, d, p0):
    """Maior movimento a favor (>= 0) e contra (<= 0) em relacao a p0, pelas maximas e minimas."""
    if not d or not bars:
        return 0.0, 0.0
    fav = max(d * ((b[2] if d > 0 else b[3]) - p0) for b in bars)
    adv = min(d * ((b[3] if d > 0 else b[2]) - p0) for b in bars)
    return max(0.0, fav), min(0.0, adv)


def _dur(minutes):
    if minutes < 120:
        return "%d min" % minutes
    if minutes < 2880:
        return "%d h" % (minutes // 60)
    return "%d dias" % (minutes // 1440)


def _behavior(favs, ref):
    """Continuidade, reversao, contrario ou lateral, pelo caminho inteiro do prazo (por fechamento)."""
    if not favs or not ref:
        return None
    last, best = favs[-1], max(favs)
    if best >= 0.5 * ref and last <= 0:
        return "reversão"
    if last >= 0.25 * ref:
        return "continuidade"
    if last <= -0.25 * ref:
        return "contrário"
    return "lateral"


def _horizon_end(rec, res, post, d):
    """Fim do prazo sem alvo e sem invalidacao."""
    base = res.get("base")
    ref = res.get("ref")
    if base is None or not ref:
        return {"status": NAO, "decided": True,
                "reason": res.get("final_reason") or "Prazo encerrado sem a condição de confirmação."}
    best = res.get("fav_close", 0.0)
    last = d * (post[-1][4] - base)
    if best >= CRITERIA["partial_frac"] * ref:
        return {"status": PARCIAL, "decided": True,
                "reason": "Andou %s a favor (%d%% do caminho até o alvo, por fechamento), mas não atingiu o alvo no prazo." % (
                    money(best), int(100 * best / ref))}
    if last <= -CRITERIA["against_frac"] * ref:
        return {"status": ERRO, "decided": True,
                "reason": "Prazo encerrado com o preço %s contra o esperado (movimento contrário)." % money(-last)}
    return {"status": NAO, "decided": True, "reason": "Prazo encerrado sem alvo e sem invalidação: movimento insuficiente "
                                                      "para avaliar (%d%% do caminho)." % max(0, int(100 * best / ref))}


def _scan_generic(rec, post, d, step=60):
    """BOS, CHOCH, divergencia e noticia: alvo e invalidacao por FECHAMENTO de barra (1 min; 5 min em prazos longos)."""
    p0 = rec["price"]["bid"]
    tgt, inv = rec["target"]["price"], rec["invalidation"]["level"]
    best = 0.0
    for b in post:
        c = b[4]
        if d * (c - inv) <= 0:
            return {"status": ERRO, "invalidated": True, "invalidated_at": b[0] + step, "resolved_at": b[0] + step,
                    "reason": "Invalidada: fechamento em %s, além de %s, antes do alvo." % (money(c), money(inv)),
                    "ref": abs(tgt - p0), "base": p0, "fav_close": best}
        if d * (c - tgt) >= 0:
            return {"status": ACERTO, "target_hit": True, "target_at": b[0] + step, "resolved_at": b[0] + step,
                    "confirmed_at": b[0] + step,
                    "reason": "Alvo atingido por fechamento (%s) antes da invalidação." % money(c),
                    "ref": abs(tgt - p0), "base": p0, "fav_close": best}
        best = max(best, d * (c - p0))
    return {"ref": abs(tgt - p0), "base": p0, "fav_close": best}


def _scan_trade(rec, post, step, d):
    """Cenario: gatilho por toque na regiao de entrada; stop e alvo por toque, como ordens de verdade."""
    lo, hi = rec["confirm"]["lo"], rec["confirm"]["hi"]
    stop, tgt = rec["invalidation"]["level"], rec["target"]["price"]
    entered = rec["confirm"].get("state") == "ativo"
    entry = rec["price"]["bid"] if entered else None
    entered_at = rec["identified_at"] if entered else None
    best = 0.0
    for b in post:
        hit_entry_bar = False
        if not entered:
            if b[3] <= hi and b[2] >= lo:
                entered, entered_at, hit_entry_bar = True, b[0], True
                ref = rec.get("entry_ref")
                entry = ref if ref is not None and lo <= ref <= hi else (hi if d > 0 else lo)
            else:
                continue
        stop_hit = (b[3] <= stop) if d > 0 else (b[2] >= stop)
        tgt_hit = (b[2] >= tgt) if d > 0 else (b[3] <= tgt)
        common = {"entered_at": entered_at, "confirmed_at": entered_at, "ref": abs(tgt - entry), "base": entry}
        if stop_hit and tgt_hit:
            return dict(common, status=INC, resolved_at=b[0] + step,
                        reason="Stop e alvo na mesma barra de %d min: não dá para saber qual veio primeiro." % (step // 60))
        if stop_hit:
            return dict(common, status=ERRO, invalidated=True, invalidated_at=b[0] + step, resolved_at=b[0] + step,
                        reason="Stop atingido (%s) %s." % (money(stop), "na barra da entrada" if hit_entry_bar else "antes do alvo"))
        if tgt_hit and not hit_entry_bar:
            return dict(common, status=ACERTO, target_hit=True, target_at=b[0] + step, resolved_at=b[0] + step,
                        reason="Alvo atingido (%s) depois da entrada, sem passar pelo stop." % money(tgt))
        best = max(best, d * (b[4] - entry))
    if not entered:
        return {"reason": "O gatilho (toque na região de entrada) ainda não ocorreu.",
                "final_reason": "Prazo encerrado sem o gatilho: o preço não tocou a região de entrada."}
    return {"entered_at": entered_at, "confirmed_at": entered_at, "ref": abs(tgt - entry), "base": entry, "fav_close": best,
            "reason": "Entrada ocorrida; aguardando alvo ou stop."}


def _scan_trap(rec, post, tfbars, step, d, horizon_end):
    """Armadilha: confirmacao e invalidacao por fechamento do proprio tempo grafico; alvo por toque."""
    tf = rec["tf"]
    sec = TF_SECONDS[tf]
    conf_lvl, inv = rec["confirm"]["level"], rec["invalidation"]["level"]
    tgt = rec["target"]["price"]
    after = [b for b in tfbars if b[0] >= rec["bar_time"] + sec and b[0] + sec <= horizon_end]
    confirmed_at = rec["identified_at"] if rec["confirm"].get("state") == "confirmed" else None
    confirm_px = rec["price"]["bid"] if confirmed_at else None
    waited = 0
    inv_at = None
    for b in after:
        close_t = b[0] + sec
        if confirmed_at is None:
            waited += 1
            if d * (b[4] - conf_lvl) > 0:
                confirmed_at, confirm_px = close_t, b[4]
                continue
            if d * (b[4] - inv) < 0:
                return {"status": ERRO, "invalidated": True, "invalidated_at": close_t, "resolved_at": close_t,
                        "reason": "Invalidada antes de confirmar: fechamento de %s em %s, além do extremo %s." % (
                            TF_LABEL[tf], money(b[4]), money(inv))}
            if waited >= CRITERIA["trap_max_wait_bars"]:
                return {"expired": True, "expired_at": close_t,
                        "reason": "Não confirmou em %d barras de %s." % (waited, TF_LABEL[tf])}
        elif d * (b[4] - inv) < 0 and close_t > confirmed_at:
            inv_at = close_t
            break
    if confirmed_at is None:
        return {"reason": "Aguardando a confirmação (fechamento de %s além de %s)." % (TF_LABEL[tf], money(conf_lvl)),
                "final_reason": "Prazo encerrado sem a confirmação (fechamento de %s além de %s)." % (TF_LABEL[tf], money(conf_lvl))}
    ref = abs(tgt - confirm_px) or 1.0
    best, tgt_at = 0.0, None
    for b in post:
        if b[0] < confirmed_at:
            continue
        if inv_at is not None and b[0] >= inv_at:
            break
        if (b[2] >= tgt) if d > 0 else (b[3] <= tgt):
            tgt_at = b[0] + step
            break
        best = max(best, d * (b[4] - confirm_px))
    common = {"confirmed_at": confirmed_at, "ref": ref, "base": confirm_px, "fav_close": best}
    if tgt_at is not None:
        return dict(common, status=ACERTO, target_hit=True, target_at=tgt_at, resolved_at=tgt_at,
                    reason="Confirmou e atingiu o alvo %s antes da invalidação." % money(tgt))
    if inv_at is not None:
        return dict(common, status=ERRO, invalidated=True, invalidated_at=inv_at, resolved_at=inv_at,
                    reason="Confirmou, mas falhou: fechamento de %s além do extremo %s antes do alvo." % (TF_LABEL[tf], money(inv)))
    return dict(common, reason="Confirmada; aguardando o alvo %s ou a invalidação." % money(tgt))


def evaluation_bars(rec, m1, m5):
    """Escolhe as barras da avaliacao: 1 min quando cobrem o periodo; senao 5 min. -> (barras, passo)."""
    t0 = rec["identified_at"]
    if rec["horizon_min"] <= CRITERIA["m1_max_horizon_min"] and m1 and m1[0][0] <= t0 + 60:
        return m1, 60
    return (m5 or []), 300


def path_bars(rec, tfbars, end):
    """Barras do tempo grafico depois da identificacao, ate o fim do prazo (vao junto com o desfecho)."""
    t0 = rec["identified_at"]
    sel = [b for b in tfbars if t0 - TF_SECONDS.get(rec["tf"], 300) <= b[0] <= end][:CRITERIA["path_max_bars"]]
    return compact(sel, len(sel)) if sel else []


# ------------------------------------------------------------------ estatisticas

def wilson(k, n, z=1.96):
    """Intervalo de confianca de 95% (Wilson) para uma proporcao."""
    if n <= 0:
        return None
    p = k / float(n)
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return [round(100 * max(0.0, mid - half), 1), round(100 * min(1.0, mid + half), 1)]


def tally(rows):
    """Contagens e taxas de um grupo de (registro, avaliacao). So conta resultado de marcacao ja decidida."""
    c = {s: 0 for s in STATUSES}
    conf_mins, res_mins, mfe, mae = [], [], [], []
    pending = tracking = 0
    for rec, out in rows:
        if not is_decided(out):
            pending += 1
            if out and out.get("confirm_min") is not None:
                conf_mins.append(out["confirm_min"])
            continue
        c[out.get("status") or NAO] = c.get(out.get("status") or NAO, 0) + 1
        if not out.get("final"):
            tracking += 1
        if out.get("confirm_min") is not None:
            conf_mins.append(out["confirm_min"])
        if out.get("resolve_min") is not None:
            res_mins.append(out["resolve_min"])
        if out.get("mfe_atr") is not None:
            mfe.append(out["mfe_atr"])
            mae.append(out["mae_atr"])
    total = len(rows)
    decided = total - pending
    judged = c[ACERTO] + c[PARCIAL] + c[ERRO]
    return {
        "total": total, "acertos": c[ACERTO], "parciais": c[PARCIAL], "erros": c[ERRO], "nao_confirmadas": c[NAO],
        "inconclusivas": c[INC], "avaliadas": judged, "decididas": decided, "em_andamento": pending,
        "acompanhando": tracking,
        "taxa_acerto": round(100.0 * c[ACERTO] / judged, 1) if judged else None,
        "ic_acerto": wilson(c[ACERTO], judged),
        "taxa_acerto_parcial": round(100.0 * (c[ACERTO] + c[PARCIAL]) / judged, 1) if judged else None,
        "taxa_nao_confirmadas": round(100.0 * c[NAO] / decided, 1) if decided else None,
        "tempo_confirmacao_min": _avg(conf_mins), "tempo_desfecho_min": _avg(res_mins),
        "tempo_desfecho_mediana_min": _median(res_mins),
        "mfe_atr_medio": _avg(mfe), "mae_atr_medio": _avg(mae),
    }


def _avg(xs):
    return round(sum(xs) / len(xs), 1) if xs else None


def _median(xs):
    if not xs:
        return None
    s = sorted(xs)
    m = len(s) // 2
    return round(s[m] if len(s) % 2 else (s[m - 1] + s[m]) / 2.0, 1)


def conf_bucket(rec):
    c = rec.get("confidence")
    if not c:
        return "sem grau"
    p = c["points"]
    return "baixa (0–3)" if p <= 3 else ("média (4–6)" if p <= 6 else "alta (7–10)")


def week_of(ts):
    iso = datetime.fromtimestamp(ts).isocalendar()
    return "%d-S%02d" % (iso[0], iso[1])


DIMENSIONS = {
    "kind": ("Tipo de padrão", lambda r: KIND_LABEL.get(r["kind"], r["kind"])),
    "tf": ("Tempo gráfico", lambda r: TF_LABEL.get(r["tf"], r["tf"])),
    "side": ("Cenário comprador × vendedor", lambda r: {"alta": "Comprador (alta)", "baixa": "Vendedor (baixa)"}.get(r["direction"], "Neutro")),
    "session": ("Sessão", lambda r: SESSION_LABEL.get((r.get("context") or {}).get("session"), "?")),
    "volatility": ("Volatilidade", lambda r: (r.get("context") or {}).get("volatility") or "?"),
    "alignment": ("Tempo maior", lambda r: (r.get("context") or {}).get("alignment") or "?"),
    "news": ("Notícias", lambda r: "notícia (análise da notícia)" if r["kind"] == "noticia" else (
        "técnica com notícia de alto impacto na última hora" if (r.get("context") or {}).get("news_high_60")
        else "técnica sem notícia de alto impacto")),
    "confidence": ("Grau de confiança", conf_bucket),
    "criteria": ("Versão dos critérios", lambda r: "v%s" % r.get("criteria")),
    "week": ("Semana", lambda r: week_of(r["identified_at"])),
}


# grupos com ordem natural (os demais vao do maior para o menor)
GROUP_ORDER = {
    "tf": [TF_LABEL[k] for k in ("1m", "5m", "15m", "1h", "4h", "news")],
    "side": ["Comprador (alta)", "Vendedor (baixa)", "Neutro"],
    "session": ["Ásia", "Londres", "Nova York"],
    "volatility": ["baixa", "normal", "alta"],
    "alignment": ["a favor", "contra", "sem tendência"],
    "confidence": ["baixa (0–3)", "média (4–6)", "alta (7–10)", "sem grau"],
}


def group_stats(rows, dim):
    label, fn = DIMENSIONS[dim]
    groups = {}
    for rec, out in rows:
        groups.setdefault(fn(rec), []).append((rec, out))
    items = [dict(tally(v), group=k) for k, v in groups.items()]
    order = GROUP_ORDER.get(dim)
    if dim in ("week", "criteria"):
        items.sort(key=lambda x: x["group"])
    elif order:
        items.sort(key=lambda x: (order.index(x["group"]) if x["group"] in order else len(order), -x["total"]))
    else:
        items.sort(key=lambda x: -x["total"])
    return {"label": label, "items": items}


def stats(rows):
    return {"summary": tally(rows), "by": {k: group_stats(rows, k) for k in DIMENSIONS}}


def suggestions(rows, min_n=20):
    """Onde a IA acerta mais e onde erra mais, so quando a diferenca e clara (intervalos de 95% sem sobreposicao)."""
    judged = [(r, o) for r, o in rows if is_decided(o) and o.get("status") in (ACERTO, PARCIAL, ERRO)]
    out = []
    if len(judged) < min_n:
        return [{"level": "info", "text": "Ainda há poucas análises avaliadas (%d; o mínimo para comparar é %d por grupo). "
                                          "As sugestões aparecem quando houver dados suficientes." % (len(judged), min_n)}]
    advice = {
        "kind": "rever os critérios de identificação deste tipo de marcação (por exemplo, exigir evidência maior)",
        "tf": "dar menos peso às marcações deste tempo gráfico ou exigir confirmação no tempo maior",
        "session": "exigir uma confirmação a mais nesta sessão ou evitá-la",
        "volatility": "ajustar a distância de alvo e de invalidação a este regime de volatilidade",
        "alignment": "exigir alinhamento com a tendência do tempo maior",
        "news": "esperar a reação do preço antes de agir perto de notícias de alto impacto",
        "confidence": "rever como as confirmações são contadas",
        "side": "rever os critérios deste lado (compra ou venda)",
    }
    for dim in ("kind", "tf", "side", "session", "volatility", "alignment", "news", "confidence"):
        label, fn = DIMENSIONS[dim]
        groups = {}
        for rec, o in judged:
            groups.setdefault(fn(rec), []).append(o)
        for g, outs in groups.items():
            rest = [o for k, v in groups.items() if k != g for o in v]
            n, m = len(outs), len(rest)
            if n < min_n or m < min_n:
                continue
            k = sum(1 for o in outs if o["status"] == ACERTO)
            j = sum(1 for o in rest if o["status"] == ACERTO)
            a, b = wilson(k, n), wilson(j, m)
            rate, rrate = 100.0 * k / n, 100.0 * j / m
            if a[1] < b[0]:
                out.append({"level": "pior", "dimension": label, "group": g,
                            "text": "%s · %s: %d%% de acerto (n=%d, IC 95%% %d–%d%%), abaixo do restante (%d%%, n=%d). "
                                    "Sugestão: %s." % (label, g, round(rate), n, round(a[0]), round(a[1]),
                                                       round(rrate), m, advice[dim])})
            elif a[0] > b[1]:
                out.append({"level": "melhor", "dimension": label, "group": g,
                            "text": "%s · %s: %d%% de acerto (n=%d, IC 95%% %d–%d%%), acima do restante (%d%%, n=%d). "
                                    "Estas marcações merecem mais peso." % (label, g, round(rate), n, round(a[0]),
                                                                            round(a[1]), round(rrate), m)})
    # o grau de confianca separa acertos de erros?
    buckets = {}
    for rec, o in judged:
        buckets.setdefault(conf_bucket(rec), []).append(o)
    lo, hi = buckets.get("baixa (0–3)", []), buckets.get("alta (7–10)", [])
    if len(lo) >= min_n and len(hi) >= min_n:
        rl = 100.0 * sum(1 for o in lo if o["status"] == ACERTO) / len(lo)
        rh = 100.0 * sum(1 for o in hi if o["status"] == ACERTO) / len(hi)
        if rh <= rl:
            out.append({"level": "pior", "dimension": "Grau de confiança", "group": "calibração",
                        "text": "O grau de confiança não está separando acertos de erros: confiança alta acertou %d%% "
                                "(n=%d) e baixa %d%% (n=%d). Sugestão: %s." % (round(rh), len(hi), round(rl), len(lo),
                                                                               advice["confidence"])})
    if not out:
        out.append({"level": "info", "text": "Com %d análises avaliadas, nenhum grupo se destacou de forma estatisticamente "
                                             "clara (intervalos de 95%% se sobrepõem). Nenhuma mudança de critério é "
                                             "sugerida por enquanto." % len(judged)})
    return out


# ------------------------------------------------------------------ filtros e exportacao

def matches(rec, out, f):
    """Filtros da pesquisa. f: dict com de/ate (timestamps), tipo, tf, direcao, resultado, conf_min, sessao,
    volatilidade, noticias ('com'/'sem'/'noticia'), alinhamento, texto."""
    if f.get("de") is not None and rec["identified_at"] < f["de"]:
        return False
    if f.get("ate") is not None and rec["identified_at"] > f["ate"]:
        return False
    if f.get("tipo") and rec["kind"] != f["tipo"]:
        return False
    if f.get("tf") and rec["tf"] != f["tf"]:
        return False
    if f.get("direcao") and rec["direction"] != f["direcao"]:
        return False
    if f.get("resultado"):
        if f["resultado"] == "andamento":
            if is_decided(out):
                return False
        elif not is_decided(out) or out.get("status") != f["resultado"]:
            return False
    if f.get("conf_min") is not None:
        c = rec.get("confidence")
        if not c or c["points"] < f["conf_min"]:
            return False
    ctx = rec.get("context") or {}
    if f.get("sessao") and ctx.get("session") != f["sessao"]:
        return False
    if f.get("volatilidade") and ctx.get("volatility") != f["volatilidade"]:
        return False
    if f.get("alinhamento") and ctx.get("alignment") != f["alinhamento"]:
        return False
    if f.get("noticias") == "noticia" and rec["kind"] != "noticia":
        return False
    if f.get("noticias") == "com" and not (rec["kind"] != "noticia" and ctx.get("news_high_60")):
        return False
    if f.get("noticias") == "sem" and (rec["kind"] == "noticia" or ctx.get("news_high_60")):
        return False
    if f.get("texto"):
        hay = " ".join([rec.get("description") or "", rec.get("pattern") or ""] + rec.get("justification", [])).lower()
        if f["texto"].lower() not in hay:
            return False
    return True


def row_summary(rec, out):
    out = out or {}
    w60 = (out.get("windows") or {}).get("60") or {}
    return {
        "id": rec["id"], "identified_at": rec["identified_at"], "identified_text": rec.get("identified_text"),
        "kind": rec["kind"], "kind_label": rec.get("kind_label"), "tf": rec["tf"], "tf_label": TF_LABEL.get(rec["tf"], rec["tf"]),
        "pattern": rec.get("pattern"), "direction": rec["direction"], "price": rec["price"]["bid"],
        "confidence": rec.get("confidence"), "evidence": rec.get("evidence"),
        "status": out.get("status") or NAO, "decided": is_decided(out), "final": bool(out.get("final")),
        "reason": out.get("reason") or "", "tracking": out.get("tracking"),
        "move_60": w60.get("move"), "move_60_atr": w60.get("move_atr"), "resolve_min": out.get("resolve_min"),
        "behavior": out.get("behavior"), "session": (rec.get("context") or {}).get("session"),
        "news_high_60": bool((rec.get("context") or {}).get("news_high_60")), "description": rec.get("description"),
    }


CSV_COLUMNS = [
    ("id", "id"), ("data_hora", "identificação (horário local)"), ("tempo_grafico", "tempo gráfico"), ("tipo", "tipo"),
    ("padrao", "padrão"), ("direcao", "direção esperada"), ("preco_venda", "preço de venda (bid)"), ("preco_compra", "preço de compra (ask)"),
    ("confianca", "confirmações a favor"), ("confianca_max", "confirmações possíveis"), ("evidencia", "evidência (armadilha)"),
    ("descricao", "interpretação"), ("justificativas", "justificativas"), ("confirmacao", "condição de confirmação"),
    ("invalidacao", "condição de invalidação"), ("alvo", "alvo"), ("atr", "ATR"), ("prazo_min", "prazo (min de pregão)"),
    ("sessao", "sessão"), ("volatilidade", "volatilidade"), ("tempo_maior", "tempo maior"), ("noticia_60min", "notícia de alto impacto na última hora"),
    ("resultado", "resultado"), ("encerrado", "acompanhamento encerrado"), ("acompanhamento", "acompanhamento"),
    ("motivo", "motivo"),
    ("confirmou_min", "minutos até confirmar"),
    ("desfecho_min", "minutos até o desfecho"), ("alvo_atingido", "alvo atingido"), ("invalidada", "invalidada"),
    ("mfe_atr", "maior movimento a favor (ATR)"), ("mae_atr", "maior movimento contra (ATR)"),
    ("mov_5", "movimento em 5 min"), ("mov_15", "movimento em 15 min"), ("mov_30", "movimento em 30 min"),
    ("mov_60", "movimento em 60 min"), ("mov_240", "movimento em 4 h"), ("mov_1440", "movimento em 24 h"),
    ("comportamento", "comportamento"), ("criterios", "versão dos critérios"), ("detector", "versão do detector"),
    ("integridade", "integridade do registro"),
]


def _num(x, nd=2):
    if x is None:
        return ""
    if isinstance(x, bool):
        return "sim" if x else "não"
    if isinstance(x, (int, float)):
        return (("%." + str(nd) + "f") % x).replace(".", ",")
    return str(x)


def csv_seguro(v):
    """Texto que veio de fora (titulo de noticia, por exemplo) nunca vira formula ao abrir a planilha."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") and not re.fullmatch(r"[+-]?[\d.]+(,\d+)?", v):
        return "'" + v
    return v


def export_csv(rows, altered=()):
    """Planilha (CSV com ponto e virgula, virgula decimal e marca UTF-8: abre direto no Excel em portugues)."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\r\n", quoting=csv.QUOTE_MINIMAL)
    w.writerow([c[1] for c in CSV_COLUMNS])
    for rec, out in rows:
        out = out or {}
        ctx = rec.get("context") or {}
        conf = rec.get("confidence") or {}
        win = out.get("windows") or {}
        vals = {
            "id": rec["id"], "data_hora": local_text(rec["identified_at"]), "tempo_grafico": TF_LABEL.get(rec["tf"], rec["tf"]),
            "tipo": KIND_LABEL.get(rec["kind"], rec["kind"]), "padrao": rec.get("pattern"), "direcao": rec["direction"],
            "preco_venda": _num(rec["price"]["bid"]), "preco_compra": _num(rec["price"]["ask"]),
            "confianca": _num(conf.get("points"), 0), "confianca_max": _num(conf.get("max"), 0), "evidencia": _num(rec.get("evidence"), 0),
            "descricao": rec.get("description"), "justificativas": " | ".join(rec.get("justification", [])),
            "confirmacao": (rec.get("confirm") or {}).get("text"), "invalidacao": (rec.get("invalidation") or {}).get("text"),
            "alvo": _num((rec.get("target") or {}).get("price")), "atr": _num(rec.get("atr")), "prazo_min": _num(rec.get("horizon_min"), 0),
            "sessao": SESSION_LABEL.get(ctx.get("session"), ctx.get("session")), "volatilidade": ctx.get("volatility"),
            "tempo_maior": ctx.get("alignment"), "noticia_60min": _num(bool(ctx.get("news_high_60"))),
            "resultado": (out.get("status") or NAO) if is_decided(out) else "EM ANDAMENTO",
            "encerrado": _num(bool(out.get("final"))), "acompanhamento": out.get("tracking"), "motivo": out.get("reason"),
            "confirmou_min": _num(out.get("confirm_min"), 1), "desfecho_min": _num(out.get("resolve_min"), 1),
            "alvo_atingido": _num(bool(out.get("target_hit"))), "invalidada": _num(bool(out.get("invalidated"))),
            "mfe_atr": _num(out.get("mfe_atr")), "mae_atr": _num(out.get("mae_atr")),
            "comportamento": out.get("behavior"), "criterios": rec.get("criteria"), "detector": rec.get("detector"),
            "integridade": "ALTERADO" if rec["id"] in altered else "ok",
        }
        for wmin in WINDOWS:
            vals["mov_%d" % wmin] = _num((win.get(str(wmin)) or {}).get("move"))
        w.writerow(["" if vals.get(c[0]) is None else csv_seguro(vals.get(c[0])) for c in CSV_COLUMNS])
    return "﻿" + buf.getvalue()
