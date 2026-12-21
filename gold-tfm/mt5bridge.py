"""Instalacao dos arquivos do Gold TFM na pasta do MetaTrader 5.

Copia o script OURO_Configurar (monta os graficos do ouro) e o indicador OURO_Medias para a pasta de
dados do terminal e, se o MetaEditor estiver la, compila os dois.

As marcacoes do painel (liquidez, armadilhas, cenarios) NAO vao mais para o MetaTrader 5: a pedido do
usuario, elas ficam so no painel do Gold TFM. O antigo indicador OURO_Marcacoes saiu do programa; para
tira-lo dos graficos, use o INSTALAR_NO_MT5.bat ou o script OURO_Remover_Marcacoes (pasta mt5).
"""

import os
import re
import shutil
import subprocess

FOLDER = "GoldTFM"
# onde cada arquivo vai dentro de <pasta de dados>\MQL5 (o indicador primeiro: o script procura a versao compilada dele)
TARGETS = {"OURO_Medias.mq5": "Indicators", "OURO_Configurar.mq5": "Scripts"}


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
        for name in TARGETS:                  # o indicador primeiro: o script procura a versao compilada dele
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
