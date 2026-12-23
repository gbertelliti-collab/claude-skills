#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""operarios.py - motor da skill orquestrador.

Registra como cada operario (haiku/sonnet/opus) se saiu em cada tarefa e devolve
uma ficha com a rota recomendada aprendida do historico.

Comandos: status, registrar, ficha, conferir, retomar, resumo, atualizar, atualizacao.
ORQ_SEM_AVISO_ATUALIZACAO=1 cala o aviso de atualizacao automatica desligada.
Variaveis de ambiente: ORQ_REGISTRO (registro; padrao ~/.claude/orquestrador/registro.jsonl),
ORQ_FICHA (arquivo .md onde `atualizar` grava a ficha; sem ela `atualizar` so avisa e sai 0),
ORQ_PROJECTS (transcripts; padrao ~/.claude/projects).
CLAUDE_CODE_SESSION_ID (do Claude Code) escopa conferir/registrar/resumo na sessao atual.
"""
import argparse
import hashlib
import io
import json
import os
import re
import shutil
import statistics
import sys
import tempfile
import time
import unicodedata
from datetime import datetime, timedelta

# ----------------------------------------------------------------------------
# Constantes ajustaveis
# ----------------------------------------------------------------------------
TIPOS = ["busca", "leitura", "pesquisa-web", "edicao-mecanica", "edicao-logica",
         "teste", "dados-sql", "front", "design", "debug", "texto", "revisao", "coordenacao", "outro"]
MODELOS = ["haiku", "sonnet", "opus", "fable", "chefe"]
RESULTADOS = ["de_primeira", "corrigido", "escalado", "falhou", "anulado"]
CLASSES_ERRO = {
    "escopo": ("mexeu fora ou esqueceu um lugar que usa",
               "liste TODOS os lugares que usam o que muda (grep colado)"),
    "contrato": ("assinatura, tipo, nome de campo, formato",
                 "cole a assinatura, o tipo e o nome de campo exatos dos dois lados"),
    "borda": ("vazio, nulo, limite, data",
              "tabela de casos com vazio, nulo, zero, limite e data torta"),
    "estado": ("ordem dos eventos, ciclo de vida, cache",
               "a ordem dos eventos e o que acontece ao repetir, cancelar, recarregar"),
    "desempenho": ("laco, por quadro, por linha",
                   "o que roda em laco ou por quadro e o teto aceito"),
    "teste": ("sem teste ou teste que nao prova",
              "o teste que tem que existir e o que ele tem que derrubar"),
    "alegacao": ("disse feito sem prova",
                 "exija a saida real colada de cada comando do ACEITE"),
    "leitura": ("leu errado ou inventou",
                "exija trecho copiado com arquivo:linha em cada afirmacao"),
    "visual": ("layout, foco, corte",
               "medida, estado de foco e o que nao pode cortar ou sobrepor"),
    "seguranca": ("acesso, vazamento, segredo",
                  "quem pode chamar, o que nao pode vazar, falha fechada"),
    "outro": ("nao coube", ""),
}
_NOMES_CLASSE = list(CLASSES_ERRO)
EFFORTS = ["low", "medium", "high", "xhigh", "max"]
# Esforco (effort) de cada operario. Agente aberto sem effort herda o de quem o abriu ou, se e do mesmo
# modelo da sessao, o nivel da sessao: em uso real, 73% do custo dos operarios foi modelo maior em xhigh/max
# que ninguem pediu. Por isso a rota traz sempre um effort, e acima de high nunca sai daqui.
# Haiku em high: na bancada custou o mesmo que medium e foi o unico que seguiu o formato pedido em todas as rodadas.
EFFORT_MODELO = {"haiku": "high", "sonnet": "medium", "opus": "medium", "fable": "high"}
EFFORT_JUIZO = {"design", "coordenacao", "revisao"}   # sem checagem executavel que pegue o erro
EFFORT_CARO = ("xhigh", "max")
ESCADA = ["haiku", "sonnet", "opus"]   # roteamento; "chefe" e so o destino final
ALIASES = ["haiku", "sonnet", "opus", "fable"]

PADRAO = {
    "busca": ("haiku", 2),
    "leitura": ("haiku", 2),
    "pesquisa-web": ("haiku", 2),
    "edicao-mecanica": ("sonnet", 3),
    "edicao-logica": ("sonnet", 3),
    "teste": ("sonnet", 3),
    "dados-sql": ("sonnet", 3),
    "front": ("sonnet", 3),
    "design": ("opus", 3),
    "debug": ("sonnet", 3),
    "texto": ("sonnet", 3),
    "revisao": ("sonnet", 2),
    "coordenacao": ("opus", 3),
    "outro": ("sonnet", 3),
}
EXPERIMENTAR_BRIEF_MENOR = False
JANELA = 20             # ultimos N registros por (tipo, modelo)
MIN_N = 4               # minimo de registros num balde pra confiar
TAXA_OK_MIN = 0.6       # abaixo disso o balde "nao da"
TAXA_1A_MIN = 0.5       # abaixo disso o balde "precisa ajuda"
TAXA_1A_PROMOVER = 0.8  # a partir disso promove pro modelo mais barato
FALHAS_SEGUIDAS = 3     # balde duro: ultimas N todas escalado/falhou
RETESTE_DIAS = 30
BRIEF_MENOR_N = 6
BRIEF_MENOR_TAXA = 0.9
MAX_AVISOS = 3
JANELA_GERAL = 60
TIPOS_EXPERIMENTO = {"busca", "leitura", "pesquisa-web", "edicao-mecanica", "teste"}
TIPOS_EXP_FORTE = {"front", "edicao-logica", "texto", "outro"}
TIPOS_SEM_BARATO = {"revisao", "debug", "dados-sql", "coordenacao"}
TIPOS_SEM_DESCIDA = {"design"}   # tela que o dono julga pelo olho: nunca promove nem experimenta modelo menor
REGRA_TIPO = {
    "design": ("design nao se fatia nem desce de modelo: o chefe desenha a 1a tela com a skill de design "
               "aberta; se delegar, UM autor por tela (orq-designer, opus) com a referencia em maos e "
               "prova por print em desktop e celular; operario sonnet so liga dados (tipo front) depois "
               "do visual aprovado"),
    "revisao": "dinheiro, folha, acesso, seguranca ou migracao: opus effort high (o effort da rota e o do modelo dela)",
}
TIPOS_ESCRITA = [t for t in TIPOS if t not in ("busca", "leitura", "pesquisa-web", "revisao", "coordenacao")]
GRANDE_RESPOSTAS = 30   # respostas ate a 1a entrega a partir das quais a tarefa de escrita e "grande"
PEQUENA_RESPOSTAS = 15  # abaixo disso a tarefa e candidata ao experimento no modelo mais barato
TAMANHO_MIN_N = 8
CLASSE_TIPO_MIN = 3     # entregas com erro da mesma classe, no tipo, pra virar aviso
TAMANHO_DIF = 0.15
JANELA_TAMANHO = 200
_PREFIXOS_HARNESS = ("<system-reminder>", "[handback-send-enforce]", "[Image:", "This session is being continued")
EXP_FORTE_N = 6
EXP_FORTE_TAXA = 0.75
EXP_META = 4
TOKENS_V = 2            # versao da contagem de tokens_saida (1 = somava linha, 2 = por resposta)
MAX_FRENTE = 40
MAX_ERRO = 160
MAX_TAREFA = 160
MAX_LICAO = 200
MAX_BRIEF_EXEMPLO = 6000

MARC_INI = "<!-- auto:inicio -->"
MARC_FIM = "<!-- auto:fim -->"


# ----------------------------------------------------------------------------
# Caminhos
# ----------------------------------------------------------------------------
def p_registro():
    return os.environ.get("ORQ_REGISTRO") or os.path.join(
        os.path.expanduser("~"), ".claude", "orquestrador", "registro.jsonl")


def p_ficha():
    """Arquivo da ficha gravada por `atualizar`. None = ORQ_FICHA nao definida (nao grava)."""
    return os.environ.get("ORQ_FICHA") or None


def p_projects():
    return os.environ.get("ORQ_PROJECTS") or os.path.join(
        os.path.expanduser("~"), ".claude", "projects")


def p_exemplos():
    return os.path.join(os.path.dirname(os.path.abspath(p_registro())), "exemplos")


def p_exemplo(tipo, modelo):
    return os.path.join(p_exemplos(), "%s--%s.md" % (tipo, modelo))


def sessao_atual():
    return os.environ.get("CLAUDE_CODE_SESSION_ID") or None


def _long(p):
    """Prefixo \\\\?\\ no Windows: transcripts passam de 260 chars."""
    p = os.path.abspath(p)
    if os.name == "nt" and not p.startswith("\\\\?\\"):
        return "\\\\?\\" + p
    return p


# ----------------------------------------------------------------------------
# Redacao e limpeza
# ----------------------------------------------------------------------------
_FALLBACK = [
    ("chave", re.compile(r"(?:sk-[A-Za-z0-9_\-]{16,}|ghp_[A-Za-z0-9]{16,}|gho_[A-Za-z0-9]{16,}"
                         r"|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16})")),
    ("bearer", re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-~+/=]{6,}")),
    ("email", re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")),
    ("cpf", re.compile(r"(?<!\d)\d{11}(?!\d)")),
]


def _fallback_redigir(texto):
    if not texto:
        return texto, []
    achados = []
    for classe, rx in _FALLBACK:
        def _rep(m, c=classe):
            achados.append(c)
            return "[REDIGIDO:%s]" % c
        texto = rx.sub(_rep, texto)
    return texto, achados


_REDATOR, _REDACAO_MODO = _fallback_redigir, "interno"


def redigir(texto):
    if not texto:
        return texto, []
    try:
        t, cls = _REDATOR(texto)
    except Exception:
        t, cls = _fallback_redigir(texto)
    return t, list(cls)


# metade solta de um emoji (texto cortado no meio do par): nao cabe em UTF-8 e derrubaria a gravacao
_RE_MEIO_EMOJI = re.compile(r"[\ud800-\udfff]")


def _limpar(s):
    """Uma linha so, sem marcadores de comentario HTML nem pipe."""
    s = _RE_MEIO_EMOJI.sub("\ufffd", str(s if s is not None else ""))
    s = re.sub(r"\s+", " ", s).strip()
    for _ in range(6):
        antes = s
        s = s.replace("-->", "- ->").replace("<!--", "<!- -").replace("|", "/")
        if s == antes:
            break
    return s


# ----------------------------------------------------------------------------
# Esforco, versao do modelo, custo e brief em arquivo (usados por mais de um comando)
# ----------------------------------------------------------------------------
def effort_padrao(tipo, modelo):
    """Esforco com que a rota sai quando o registro nao pede outro. None pro chefe."""
    if modelo == "opus" and tipo in EFFORT_JUIZO:
        return "high"
    return EFFORT_MODELO.get(modelo)


def num_versao(versao):
    """(5, 6) de "claude-opus-5-6-20261221"; None se nao da pra ler."""
    m = re.search(r"-(\d{1,2})(?:-(\d{1,2}))?(?!\d)", versao if isinstance(versao, str) else "")
    return (int(m.group(1)), int(m.group(2) or 0)) if m else None


def versao_curta(versao):
    v = num_versao(versao)
    return "%d.%d" % v if v else "?"


_CUSTO = None


def _mod_custo():
    """custo.py desta pasta, com a tabela de ORQ_PRECOS aplicada. None se nao carregar."""
    global _CUSTO
    if _CUSTO is None:
        try:
            pasta = os.path.dirname(os.path.abspath(__file__))
            if pasta not in sys.path:
                sys.path.insert(0, pasta)
            import custo
            extra = os.environ.get("ORQ_PRECOS")
            if extra:
                novos, erro = custo.carregar_precos(extra)
                if not erro:
                    custo.PRECO.update(novos)
            _CUSTO = custo
        except Exception:
            _CUSTO = False
    return _CUSTO or None


def medir_transcript(jsonl, desde=None, ate=None):
    """{"custo_usd", "modelo", "effort", "estimado", "respostas"} de um transcript (ou do trecho
    (desde, ate] dele, em segundos), ou None."""
    c = _mod_custo()
    if c is None:
        return None
    try:
        return c.resumo_transcript(jsonl, desde=desde, ate=ate)
    except Exception:
        return None


def _epoca(v):
    c = _mod_custo()
    return c.epoca(v) if c else None


def usd_do_registro(r):
    """custo_usd gravado no registro, ou None (registro antigo, campo torto)."""
    v = r.get("custo_usd")
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0 or v != v:
        return None
    return float(v)


def fmt_usd(v):
    if 0 < v < 0.01:
        return "< US$ 0,01"
    return ("US$ %.0f" % v) if v >= 100 else ("US$ %.2f" % v).replace(".", ",")


def versao_atual(regs, modelo):
    """(x, y) da versao mais nova que o registro viu deste modelo; None se nenhum registro diz."""
    vs = [num_versao(r.get("versao")) for r in regs if r["modelo"] == modelo]
    vs = [v for v in vs if v]
    return max(vs) if vs else None


def tamanho_tipo(regs, tipo):
    """de_primeira da tarefa pequena x grande DENTRO do tipo: {"corte", "peq": [ok, n], "gra": [ok, n],
    "pesa": bool}. None sem TAMANHO_MIN_N tarefas medidas de cada lado."""
    lista = [r for r in regs if r["tipo"] == tipo and r["resultado"] != "anulado"
             and isinstance(r.get("respostas_1a"), int) and not isinstance(r.get("respostas_1a"), bool)]
    lista = lista[-JANELA_TAMANHO:]
    peq = [r for r in lista if r["respostas_1a"] < GRANDE_RESPOSTAS]
    gra = [r for r in lista if r["respostas_1a"] >= GRANDE_RESPOSTAS]
    if len(peq) < TAMANHO_MIN_N or len(gra) < TAMANHO_MIN_N:
        return None
    dp = len([r for r in peq if r["resultado"] == "de_primeira"])
    dg = len([r for r in gra if r["resultado"] == "de_primeira"])
    return {"corte": GRANDE_RESPOSTAS, "peq": [dp, len(peq)], "gra": [dg, len(gra)],
            "pesa": dp / float(len(peq)) - dg / float(len(gra)) >= TAMANHO_DIF - 1e-9}


_RE_ARQ_ASPAS = re.compile(r"[\"'`]([^\"'`<>|*?\n]{1,400}?\.(?:md|txt))[\"'`]", re.I)   # pode ter espaco
_RE_PEDACO = re.compile(r"[^\s\"'`<>|*?()\[\]{},;]+")
_RE_ARQ_BRIEF = re.compile(r"(.*\.(?:md|txt))\b", re.I)
_RE_NAO_E_BRIEF = re.compile(r"(?:skill|claude|agents|readme|modo-god|fundamentos|orq-[a-z]+)\.md", re.I)
MAX_CAMINHO = 400
MAX_ARQ_BRIEF = 3
MAX_BYTES_BRIEF = 200 * 1024


def _caminhos_citados(texto):
    """Caminhos .md/.txt na ordem do texto. Pedaco comprido demais pra ser caminho (base64, log colado)
    e pulado: a busca roda dentro do hook, que tem prazo."""
    achados = [(m.start(1), m.group(1)) for m in _RE_ARQ_ASPAS.finditer(texto)]
    for m in _RE_PEDACO.finditer(texto):
        if m.end() - m.start() <= MAX_CAMINHO:
            c = _RE_ARQ_BRIEF.match(m.group(0))
            if c:
                achados.append((m.start(), c.group(1)))
    return [c for _pos, c in sorted(achados)]


def _unidade_de_rede(p):
    """True se a letra de unidade de p e de rede (Z: mapeada)."""
    if os.name != "nt" or p[1:2] != ":":
        return False
    try:
        import ctypes
        return ctypes.windll.kernel32.GetDriveTypeW(p[:2] + "\\") == 4   # DRIVE_REMOTE
    except Exception:
        return False


def arquivos_citados(texto, pasta=None):
    """[(caminho, conteudo)] dos arquivos .md/.txt citados num prompt e que existem (ate 3): o brief pode
    morar num arquivo e o prompt so apontar pra ele. Caminho de rede (//host/x, unidade mapeada) fica de
    fora: abrir espera a rede alem do prazo do hook e, no Windows, manda a credencial da pessoa pro host."""
    out, vistos = [], set()
    for c in _caminhos_citados(texto or ""):
        if _RE_NAO_E_BRIEF.fullmatch(os.path.basename(c.replace("\\", "/"))):
            continue
        p = os.path.expanduser(c)
        g = re.match(r"^/([A-Za-z])/(.*)$", p)
        if os.name == "nt" and g:   # caminho do Git Bash
            p = g.group(1) + ":/" + g.group(2)
        if re.match(r"[\\/]{2}", p) or _unidade_de_rede(p):
            continue
        if not os.path.isabs(p):
            p = os.path.join(pasta or os.getcwd(), p)
        k = os.path.normcase(os.path.abspath(p))
        if k in vistos:
            continue
        vistos.add(k)
        try:
            if os.path.isfile(p) and os.path.getsize(p) <= MAX_BYTES_BRIEF:
                with io.open(p, "r", encoding="utf-8-sig", errors="replace") as f:
                    out.append((p, f.read()))
        except OSError:
            continue
        if len(out) >= MAX_ARQ_BRIEF:
            break
    return out


# ----------------------------------------------------------------------------
# Registro
# ----------------------------------------------------------------------------
def _norm_reg(d):
    if not isinstance(d, dict):
        return None
    tipo, modelo, res = d.get("tipo"), d.get("modelo"), d.get("resultado")
    if tipo not in TIPOS or modelo not in MODELOS or res not in RESULTADOS:
        return None
    r = dict(d)
    er = d.get("erros")
    if isinstance(er, str):
        er = [er]
    if not isinstance(er, list):
        er = []
    r["erros"] = [_limpar(e if isinstance(e, str) else str(e)) for e in er]
    cl = d.get("classes")
    if isinstance(cl, list) and len(cl) == len(r["erros"]):
        r["classes"] = [c if (isinstance(c, str) and c in _NOMES_CLASSE) else "outro" for c in cl]
    else:
        r["classes"] = ["outro"] * len(r["erros"])
    r["licao"] = _limpar(d["licao"] if isinstance(d.get("licao"), str) else
                         ("" if d.get("licao") is None else str(d.get("licao"))))
    b = d.get("brief")
    if isinstance(b, bool) or not isinstance(b, int) or b < 1 or b > 3:
        b = PADRAO[tipo][1]
    r["brief"] = b
    ro = d.get("rodadas")
    r["rodadas"] = ro if isinstance(ro, int) and not isinstance(ro, bool) else 0
    if not isinstance(r.get("ts"), str):
        r["ts"] = ""
    return r


def _linhas_nl(texto):
    """Linhas do registro com o fim preservado, cortando SO em \\n.

    str.splitlines corta tambem em U+2028, U+2029, U+0085 e outros; um campo com um deles
    partia o registro em dois pedacos de JSON invalido e a tarefa sumia da ficha."""
    partes = texto.split("\n")
    linhas = [p + "\n" for p in partes[:-1]]
    if partes[-1]:
        linhas.append(partes[-1])
    return linhas


def _linhas_cruas(reg):
    """Linhas do registro pra regravar: byte fora do UTF-8 vai e volta igual."""
    with io.open(reg, "r", encoding="utf-8-sig", errors="surrogateescape", newline="") as f:
        return _linhas_nl(f.read())


def _sem_quebra_no_fim(reg):
    """O arquivo nao termina em \\n (editado a mao, gravacao cortada): a linha nova colaria na ultima."""
    try:
        with open(reg, "rb") as f:
            f.seek(-1, os.SEEK_END)
            return f.read(1) != b"\n"
    except OSError:   # nao existe ou esta vazio
        return False


def ler_registro_ex():
    p = p_registro()
    regs, ign = [], 0
    if not os.path.exists(p):
        return regs, ign
    try:
        with io.open(p, "r", encoding="utf-8-sig", errors="replace", newline="") as f:
            linhas = _linhas_nl(f.read())
    except OSError:
        return regs, ign
    for linha in linhas:
        linha = linha.strip()
        if not linha:
            continue
        try:
            r = _norm_reg(json.loads(linha))
        except Exception:
            r = None
        if r is None:
            ign += 1
        else:
            regs.append(r)
    return regs, ign


def ler_registro():
    return ler_registro_ex()[0]


def _garantir_pasta(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)


def cmd_status(args):
    reg = p_registro()
    try:
        _garantir_pasta(reg)
    except OSError as e:
        print("erro: nao consegui criar a pasta do registro: %s" % e, file=sys.stderr)
        return 13
    ficha = p_ficha()
    regs, ign = ler_registro_ex()
    out = {
        "canario": "ok",
        "registro": reg,
        "n_registros": len(regs),
        "linhas_ignoradas": ign,
        "ficha": ficha,
        "ficha_existe": bool(ficha) and os.path.exists(ficha),
        "redacao": _REDACAO_MODO,
    }
    print(json.dumps(out, ensure_ascii=False))
    return 0


# ----------------------------------------------------------------------------
# Agentes (transcripts)
# ----------------------------------------------------------------------------
def _achar_metas(raiz, limite_ts, sessao=None):
    """Varre <raiz>/*/<sessao>/subagents/agent-*.meta.json com mtime >= limite."""
    achados = []
    try:
        projetos = list(os.scandir(_long(raiz)))
    except OSError:
        return achados
    for proj in projetos:
        try:
            if not proj.is_dir():
                continue
            sessoes = list(os.scandir(proj.path))
        except OSError:
            continue
        for sess in sessoes:
            try:
                if not sess.is_dir():
                    continue
                if sessao and sess.name != sessao:
                    continue
                sub = os.path.join(sess.path, "subagents")
                if not os.path.isdir(sub):
                    continue
                for f in os.scandir(sub):
                    if f.name.startswith("agent-") and f.name.endswith(".meta.json"):
                        try:
                            mt = f.stat().st_mtime
                        except OSError:
                            continue
                        if mt >= limite_ts:
                            achados.append(f.path)
            except OSError:
                continue
    return achados


def _ler_json(path):
    with io.open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _int0(v):
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def _eh_mensagem_nova(d):
    """linha "user" que e mensagem nova pro agente (brief ou correcao), nao resultado de ferramenta."""
    msg = d.get("message")
    c = msg.get("content") if isinstance(msg, dict) else None
    if isinstance(c, str):
        texto = c.strip()
    elif isinstance(c, list):
        partes = []
        for b in c:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_result":
                return False
            if b.get("type") == "text" and isinstance(b.get("text"), str):
                partes.append(b["text"])
        if not any(isinstance(b, dict) and b.get("type") == "text" for b in c):
            return False
        texto = " ".join(partes).strip()
    else:
        return False
    if not isinstance(c, list) and not texto:
        return False
    return not texto.startswith(_PREFIXOS_HARNESS)


def analisar_agente(meta_path, desde=None, ate=None):
    """O que o operario fez. desde/ate (segundos) olham so um trecho do transcript: o de uma tarefa,
    quando ele recebeu mais de uma."""
    c = _mod_custo() if desde is not None or ate is not None else None
    trecho = c.Trecho(desde, ate) if c else None
    try:
        meta = _ler_json(meta_path)
    except Exception:
        meta = {}
    if not isinstance(meta, dict):
        meta = {}
    desc = meta.get("description")
    desc = desc if isinstance(desc, str) else ""
    pedido = meta.get("model") or None
    if pedido is not None and not isinstance(pedido, str):
        pedido = str(pedido)
    jsonl = meta_path[:-len(".meta.json")] + ".jsonl"
    reais = {}
    efforts = {}
    # varias linhas "assistant" por resposta (1 por bloco, mesmo message.id e mesma usage):
    # agrupa por id e fica com a usage de maior output_tokens (empate: a primeira)
    resp = {}
    novas = 0           # mensagens novas (brief + correcoes) vistas ate agora
    chaves_1a = set()   # respostas vistas antes da 2a mensagem nova
    try:
        with io.open(jsonl, "r", encoding="utf-8", errors="replace") as f:
            for n, linha in enumerate(f):
                linha = linha.strip()
                if not linha:
                    continue
                eh_assist = '"assistant"' in linha
                if not eh_assist and not ('"user"' in linha and '"tool_result"' not in linha):
                    continue
                try:
                    d = json.loads(linha)
                except ValueError:
                    continue
                if not isinstance(d, dict):
                    continue
                if trecho and not trecho.tem(d):
                    continue
                if d.get("type") == "user":
                    if _eh_mensagem_nova(d):
                        novas += 1
                    continue
                if d.get("type") != "assistant":
                    continue
                msg = d.get("message")
                if not isinstance(msg, dict):
                    msg = {}
                mod = msg.get("model")
                mod = mod if isinstance(mod, str) else None
                u = msg.get("usage")
                if not isinstance(u, dict):
                    u = {}
                # campo torto zera so ele, nao a resposta inteira
                o = _int0(u.get("output_tokens"))
                c = (_int0(u.get("input_tokens")) + _int0(u.get("cache_read_input_tokens"))
                     + _int0(u.get("cache_creation_input_tokens")))
                mid = msg.get("id")
                chave = mid if isinstance(mid, str) and mid else "__linha_%d" % n
                ef = d.get("effort")
                if ef in EFFORTS and mod != "<synthetic>":
                    efforts.setdefault(ef, set()).add(chave)
                if novas < 2:
                    chaves_1a.add(chave)
                atual = resp.get(chave)
                if atual is None:
                    resp[chave] = {"o": o, "c": c, "mod": mod}
                else:
                    if o > atual["o"]:
                        atual["o"], atual["c"] = o, c
                        if mod:
                            atual["mod"] = mod
                    if not atual["mod"] and mod:
                        atual["mod"] = mod
    except OSError:
        pass
    saida = 0
    ctx = 0
    for v in resp.values():
        saida += v["o"]
        ctx = max(ctx, v["c"])
        if v["mod"] and v["mod"] != "<synthetic>":
            reais[v["mod"]] = reais.get(v["mod"], 0) + 1
    tipo = None
    m = re.match(r"^\s*\[[^:\]]+:\s*([^\]]+?)\s*\]", desc)
    if m:
        tipo = m.group(1)
    if not reais:
        status = "SEM-DADO"
    elif pedido is None or pedido.lower() == "inherit":
        status = "herdou"
    elif pedido.lower() in ALIASES:
        status = "DIVERGIU" if any(pedido.lower() not in mod.lower() for mod in reais) else "ok"
    else:
        status = "ok" if all(mod == pedido for mod in reais) else "DIVERGIU"
    sd = meta.get("spawnDepth")
    prof = sd if isinstance(sd, int) and not isinstance(sd, bool) and sd >= 1 else 1
    if prof >= 3:
        status = "ANDAR-3"
    elif prof >= 2 and pedido is None:
        status = "SEM-MODELO"
    pai = meta.get("parentAgentId")
    pai = pai if isinstance(pai, str) and pai else None
    return {
        "agente": os.path.basename(meta_path)[:-len(".meta.json")],
        "profundidade": prof,
        "pai": pai,
        "descricao": desc,
        "tipo": tipo,
        "pedido": pedido,
        "reais": reais,
        "versao": max(reais, key=lambda k: reais[k]) if reais else None,
        "effort": max(efforts, key=lambda k: len(efforts[k])) if efforts else None,
        "effort_pedido": meta.get("effort") if meta.get("effort") in EFFORTS else None,
        "tokens_saida": saida,
        "respostas": len(resp),
        "respostas_1a": len(chaves_1a) if novas >= 2 else len(resp),
        "contexto_max": ctx,
        "status": status,
        "_jsonl": jsonl,
    }


def _alias_real(reais):
    if not reais:
        return None
    top = sorted(reais.items(), key=lambda kv: -kv[1])[0][0].lower()
    for a in ALIASES:
        if a in top:
            return a
    return None


def _brief_do_agente(jsonl):
    try:
        with io.open(jsonl, "r", encoding="utf-8", errors="replace") as f:
            for i, linha in enumerate(f):
                if i >= 20:
                    break
                try:
                    d = json.loads(linha)
                except ValueError:
                    continue
                if isinstance(d, dict) and d.get("type") == "user":
                    c = (d.get("message") or {}).get("content")
                    if isinstance(c, str):
                        return c
                    if isinstance(c, list):
                        return "\n".join(b.get("text", "") for b in c
                                         if isinstance(b, dict) and b.get("type") == "text"
                                         and isinstance(b.get("text"), str))
    except OSError:
        pass
    return ""


def _parse_janela(s):
    m = re.match(r"^(\d+)\s*([hd])$", (s or "").strip().lower())
    if not m:
        raise ValueError("--desde invalido: use Nh ou Nd (ex.: 12h, 2d)")
    n = int(m.group(1))
    return n * 3600 if m.group(2) == "h" else n * 86400


def _parse_ts(s):
    try:
        d = datetime.fromisoformat(s)
    except Exception:
        return None
    if d.tzinfo is None:
        d = d.astimezone()
    return d


def cmd_conferir(args):
    try:
        seg = _parse_janela(args.desde)
    except ValueError as e:
        print("erro: %s" % e, file=sys.stderr)
        return 13
    sessao = args.sessao or (None if args.todas else sessao_atual())
    metas = _achar_metas(p_projects(), time.time() - seg, sessao)
    ags = [analisar_agente(m) for m in metas]
    for a in ags:
        a.pop("_jsonl", None)
    if not ags:
        if args.json:
            print("[]")
        else:
            print("nenhum subagente na janela de %s%s" % (
                args.desde, (" (sessao %s)" % sessao) if sessao else ""))
        return 10
    ags.sort(key=lambda a: a["agente"])
    cont = {"ok": 0, "DIVERGIU": 0, "herdou": 0, "SEM-DADO": 0, "ANDAR-3": 0, "SEM-MODELO": 0}
    for a in ags:
        cont[a["status"]] += 1
    # ordem em arvore: cada raiz seguida dos filhos (recursivo)
    ids = set(a["agente"] for a in ags)
    filhos = {}
    raizes = []
    for a in ags:
        pai = a.get("pai")
        pid = None
        if pai:
            pid = pai if pai.startswith("agent-") else "agent-" + pai
        if pid and pid in ids and pid != a["agente"]:
            filhos.setdefault(pid, []).append(a)
        else:
            raizes.append(a)
    arvore = []
    vistos = set()

    def _desce(a, nivel):
        if a["agente"] in vistos:
            return
        vistos.add(a["agente"])
        arvore.append((a, nivel))
        for f in filhos.get(a["agente"], []):
            _desce(f, nivel + 1)

    for a in raizes:
        _desce(a, 1)
    for a in ags:   # ciclo improvavel: nao perder agente
        _desce(a, 1)
    ags = [a for a, _ in arvore]
    if args.json:
        print(json.dumps(ags, ensure_ascii=False, indent=2))
    else:
        print("%-10s %-8s %-14s %-6s %-26s %8s %8s %2s  %s" % (
            "status", "pedido", "tipo", "effort", "reais", "saida", "ctx_max", "nv", "descricao"))
        for a, nivel in arvore:
            reais = ",".join("%s x%d" % (k, v) for k, v in a["reais"].items()) or "-"
            pref = "" if nivel == 1 else "  " * (nivel - 1) + "└ "
            print("%-10s %-8s %-14s %-6s %-26s %8d %8d %2d  %s" % (
                a["status"], a["pedido"] or "-", (a["tipo"] or "-")[:14], a.get("effort") or "-", reais[:26],
                a["tokens_saida"], a["contexto_max"], a["profundidade"],
                pref + a["descricao"][:60]))
        linha = "%d agentes: %d ok, %d DIVERGIU, %d herdou, %d sem dado" % (
            len(ags), cont["ok"], cont["DIVERGIU"], cont["herdou"], cont["SEM-DADO"])
        F = len([a for a in ags if a["profundidade"] == 2])
        B = len([a for a in ags if a["profundidade"] >= 3])
        if F > 0:
            linha += ", %d netos" % F
        if B > 0:
            linha += ", %d bisnetos (PROIBIDO)" % B
        if cont["SEM-MODELO"] > 0:
            linha += ", %d sem modelo" % cont["SEM-MODELO"]
        caros = len([a for a in ags if a.get("effort") in EFFORT_CARO])
        if caros:
            linha += ", %d em xhigh/max" % caros
        print(linha)
    return 3 if (cont["DIVERGIU"] or cont["ANDAR-3"] or cont["SEM-MODELO"]) else 0


def _sessao_do_hook():
    """session_id do JSON em stdin (so se nao for terminal); erro = None."""
    try:
        if sys.stdin is None or sys.stdin.isatty():
            return None
        bruto = getattr(sys.stdin, "buffer", None)
        if bruto is not None:   # bytes: o encoding padrao do Windows quebra em caminho com acento
            texto = bruto.read().decode("utf-8", "replace")
        else:
            texto = sys.stdin.read()
        d = json.loads(texto)
        s = d.get("session_id") if isinstance(d, dict) else None
        return s if isinstance(s, str) and s else None
    except Exception:
        return None


_TAG_OPERARIO = re.compile(r"^\s*\[(?:%s)[:\]]" % "|".join(ALIASES))


def _e_operario(meta_path, descricao):
    """So conta o que o orquestrador despachou: papel orq-* (com ou sem prefixo de plugin) ou
    descricao no formato [modelo:tipo]. Subagente comum do usuario (Explore, general-purpose
    sem a etiqueta) fica de fora: o hook roda em toda sessao de quem instalou o plugin."""
    try:
        meta = _ler_json(meta_path)
    except Exception:
        meta = {}
    papel = meta.get("agentType") if isinstance(meta, dict) else None
    if isinstance(papel, str) and papel.rsplit(":", 1)[-1].startswith("orq-"):
        return True
    return bool(_TAG_OPERARIO.match(descricao or ""))


def cmd_retomar(args):
    if args.hook:
        try:
            return _retomar(args)
        except Exception:
            return 0
    return _retomar(args)


def _retomar(args):
    hook = args.hook
    try:
        seg = _parse_janela(args.desde)
    except ValueError as e:
        if hook:
            return 0
        print("erro: %s" % e, file=sys.stderr)
        return 13
    sessao = args.sessao
    if not sessao and hook:
        sessao = _sessao_do_hook()
    if not sessao:
        sessao = sessao_atual()
    if not sessao:
        if hook:
            return 0
        print("erro: sem sessao (use --sessao ID ou rode dentro do Claude Code)", file=sys.stderr)
        return 2
    metas = _achar_metas(p_projects(), time.time() - seg, sessao)
    ags = []
    for m in metas:
        a = analisar_agente(m)
        if _e_operario(m, a.get("descricao")):
            ags.append(a)
    if not ags:
        if hook:
            return 0
        if args.json:
            print(json.dumps({"sessao": sessao, "operarios": 0, "registrados": 0,
                              "sem_registro": [], "resultados": {}}))
        else:
            print("nenhum operario encontrado na sessao %s (janela de %s)" % (sessao, args.desde))
        return 10
    regs = [r for r in ler_registro() if r.get("sessao") == sessao]
    ids_reg = set(r.get("agente") for r in regs if r.get("agente"))
    ags.sort(key=lambda a: a["agente"])
    sem = [a for a in ags if a["agente"] not in ids_reg]
    n_reg = len(ags) - len(sem)
    cont = {}
    for r in regs:
        cont[r["resultado"]] = cont.get(r["resultado"], 0) + 1
    res = [(k, cont[k]) for k in RESULTADOS if cont.get(k, 0) > 0]
    if args.json:
        print(json.dumps({
            "sessao": sessao, "operarios": len(ags), "registrados": n_reg,
            "sem_registro": [{"agente": a["agente"], "descricao": a["descricao"],
                              "reais": a["reais"], "respostas": a["respostas"]} for a in sem],
            "resultados": dict(res)}, ensure_ascii=False))
        return 0
    n = len(ags)
    print("orquestrador: esta sessao ja despachou %d operario%s (%d registrados, %d sem registro)." % (
        n, "" if n == 1 else "s", n_reg, len(sem)))
    if sem:
        print("sem registro (confira a entrega e registre; o que nao rodou e anulado):")
        for a in sem[:15]:
            print("  - %s | modelo real: %s | %d respostas" % (
                a["descricao"] or "(sem descricao)", ",".join(a["reais"]) or "-", a["respostas"]))
        if len(sem) > 15:
            print("  ... e mais %d" % (len(sem) - 15))
    if res:
        print("registrados: " + ", ".join("%d %s" % (v, k) for k, v in res))
    try:
        vv = agentes_vivos(sessao)
    except Exception:
        vv = None
    if vv:
        print("agentes vivos agora: %d (o Claude Code recusa despacho acima de %d)" % (len(vv), limite_agentes()))
    print("proximo passo do chefe: reler o arquivo de estado se houver, rodar `conferir` e dizer "
          "ao usuario quem esta vivo e o que falta.")
    return 0


# ----------------------------------------------------------------------------
# Registrar
# ----------------------------------------------------------------------------
def _trunc(s, n):
    s = s or ""
    return s if len(s) <= n else s[:n]


def _achar_agente(texto):
    """Devolve (info, erro_msg). Casa pela descricao do meta.json, que e pequeno; o transcript, que
    pesa, so e lido no agente achado."""
    alvo = _limpar(texto).lower()
    cands = []   # (descricao limpa, descricao, caminho do meta)
    for m in _achar_metas(p_projects(), 0, sessao_atual()):
        try:
            meta = _ler_json(m)
        except Exception:
            meta = {}
        desc = meta.get("description") if isinstance(meta, dict) else None
        desc = desc if isinstance(desc, str) else ""
        d = _limpar(desc).lower()
        if d == alvo or d.startswith(alvo):
            cands.append((d, desc, m))
    iguais = [c for c in cands if c[0] == alvo]
    if iguais:
        cands = iguais
    if len(cands) == 1:
        return analisar_agente(cands[0][2]), None
    if not cands:
        return None, "nenhum agente com descricao igual ou iniciada por %r" % texto
    return None, "mais de um agente casa com %r: %s" % (
        texto, " | ".join(_limpar(c[1])[:60] for c in cands))


TRAVA_S = 10.0       # prazo pra pegar a trava do registro
TRAVA_PASSO_S = 0.05


def _pegar_trava(fd):
    """Tenta travar o byte 0 de fd sem bloquear. True se pegou."""
    try:
        if os.name == "nt":
            import msvcrt
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _soltar_trava(fd):
    try:
        if os.name == "nt":
            import msvcrt
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_UN)
    except OSError:
        pass


def _com_trava(caminho_trava, func):
    """Roda func() com a trava de arquivo `caminho_trava` (criada se faltar, nunca apagada).
    Sem trava em TRAVA_S segundos: avisa em stderr e roda func() assim mesmo."""
    fd = os.open(caminho_trava, os.O_RDWR | os.O_CREAT)
    pegou = False
    try:
        fim = time.time() + TRAVA_S
        while True:
            pegou = _pegar_trava(fd)
            if pegou or time.time() >= fim:
                break
            time.sleep(TRAVA_PASSO_S)
        if not pegou:
            print("aviso: registro sem trava apos 10 s; gravando assim mesmo", file=sys.stderr)
        return func()
    finally:
        if pegou:
            _soltar_trava(fd)
        os.close(fd)


def _classe_do_erro(e):
    """Devolve (classe, detalhe) de um --erro "classe: detalhe", ou (None, e) sem classe."""
    m = re.match(r"^\s*([^\W\d_]+)(?:[-_][^:\s]{0,30})?\s*:(.*)$", e, re.S)
    if not m:
        return None, e
    tok = "".join(ch for ch in unicodedata.normalize("NFD", m.group(1).lower())
                  if unicodedata.category(ch) != "Mn")
    if tok in _NOMES_CLASSE:
        return tok, m.group(2).strip() or e
    return None, e


def _bloco_reg(r, i_marca=None):
    out = ["%s %s %s %s %s" % (r.get("id", "-"), (r.get("ts") or "")[:10], r["modelo"],
                               r["tipo"], r.get("projeto") or "-")]
    for i, (c, e) in enumerate(zip(r["classes"], r["erros"]), 1):
        out.append("  [%d] %s: %s" % (i, c, e))
    return out


def cmd_reclassificar(args):
    if args.listar:
        achou = False
        for r in ler_registro():
            if "outro" in r["classes"]:
                achou = True
                print("\n".join(_bloco_reg(r)))
        if not achou:
            print("nenhum erro sem classe")
            return 10
        return 0
    classes = args.classe or []
    novo_tipo = getattr(args, "tipo", None)
    if not classes and not novo_tipo:
        print("erro: --id exige ao menos um --classe ou --tipo", file=sys.stderr)
        return 13
    reg = p_registro()
    if not os.path.exists(reg):
        print("erro: id nao encontrado: %s" % args.id, file=sys.stderr)
        return 13

    def trabalho():
        linhas = _linhas_cruas(reg)
        alvo = None
        for i, ln in enumerate(linhas):
            try:
                d = json.loads(ln)
            except Exception:
                continue
            if isinstance(d, dict) and d.get("id") == args.id:
                alvo = (i, d)
                break
        if alvo is None:
            print("erro: id nao encontrado: %s" % args.id, file=sys.stderr)
            return 13
        i, d = alvo
        er = d.get("erros")
        if isinstance(er, str):
            er = [er]
        if not isinstance(er, list):
            er = []
        if classes and len(er) != len(classes):
            atuais = d.get("classes") if isinstance(d.get("classes"), list) else []
            print("erro: o registro tem %d erro(s) e vieram %d classe(s):" % (len(er), len(classes)),
                  file=sys.stderr)
            for k, e in enumerate(er):
                c = atuais[k] if k < len(atuais) and isinstance(atuais[k], str) else "outro"
                print("  [%d] %s: %s" % (k + 1, c, e), file=sys.stderr)
            return 13
        tipo_antes = d.get("tipo")
        muda_tipo = bool(novo_tipo) and tipo_antes != novo_tipo
        if not classes and not muda_tipo:
            print("nada a mudar: %s ja e do tipo %s" % (args.id, novo_tipo))
            return 0
        ln = linhas[i]
        fim = ln[len(ln.rstrip("\r\n")):]
        if classes:
            d["classes"] = list(classes)
        if muda_tipo:
            d["tipo"] = novo_tipo
            if isinstance(tipo_antes, str) and tipo_antes and "tipo_antes" not in d:
                d["tipo_antes"] = tipo_antes
        shutil.copyfile(reg, reg + ".antes-de-reclassificar")
        linhas[i] = json.dumps(d, ensure_ascii=False) + fim
        _gravar_atomico(reg, "".join(linhas))
        nr = _norm_reg(d)
        if nr is None:
            nr = {"id": d.get("id"), "ts": d.get("ts") or "", "modelo": d.get("modelo"),
                  "tipo": d.get("tipo"), "projeto": d.get("projeto"),
                  "classes": [str(x) for x in (d.get("classes") or [])] if isinstance(d.get("classes"), list)
                  else [], "erros": [str(x) for x in er]}
        nr.setdefault("id", d.get("id"))
        print("\n".join(_bloco_reg(nr)))
        if muda_tipo:
            print("  tipo: %s -> %s" % (tipo_antes, novo_tipo))
        return 0

    try:
        return _com_trava(reg + ".trava", trabalho)
    except (OSError, UnicodeError) as e:
        print("erro: nao consegui reescrever o registro: %s. Nada foi alterado." % e, file=sys.stderr)
        return 13


def cmd_reprovar(args):
    if bool(args.id) == bool(args.agente):
        print("erro: passe --id ou --agente (um dos dois, nao os dois). Nada foi alterado.",
              file=sys.stderr)
        return 13
    erros_in = args.erro or []
    if not erros_in:
        print("erro: reprovar exige ao menos um --erro \"classe: detalhe\". Nada foi alterado.",
              file=sys.stderr)
        return 13
    for e in erros_in:
        if _classe_do_erro(e)[0] is None:
            print('erro: --erro sem classe: "%s"' % e[:60], file=sys.stderr)
            print('use "classe: detalhe", um erro por --erro. Classes:', file=sys.stderr)
            for c, v in CLASSES_ERRO.items():
                print("  %s: %s" % (c, v[0]), file=sys.stderr)
            print('"outro: detalhe" so quando nenhuma couber. Nada foi alterado.', file=sys.stderr)
            return 13
    novos, novas_classes = [], []
    for e in erros_in:
        classe, det = _classe_do_erro(e)
        t, _cls = redigir(det)
        novos.append(_trunc(_limpar(t), MAX_ERRO))
        novas_classes.append(classe)
    if args.id:
        alvo_txt = "id %s" % args.id
    else:
        alvo_txt = "tarefa %s" % args.agente
        t, _cls = redigir(args.agente)
        agente_limpo = _trunc(_limpar(t), MAX_TAREFA)
    reg = p_registro()
    if not os.path.exists(reg):
        print("erro: nao achei registro com %s" % alvo_txt, file=sys.stderr)
        return 13

    def trabalho():
        linhas = _linhas_cruas(reg)
        alvo = None
        for i, ln in enumerate(linhas):
            try:
                d = json.loads(ln)
            except Exception:
                continue
            if not isinstance(d, dict):
                continue
            if args.id:
                if d.get("id") == args.id:
                    alvo = (i, d)
                    break
            elif d.get("tarefa") in (args.agente, agente_limpo):
                alvo = (i, d)      # sem break: vale o mais recente
        if alvo is None:
            print("erro: nao achei registro com %s" % alvo_txt, file=sys.stderr)
            return 13
        i, d = alvo
        antes = d.get("resultado")
        if antes == "anulado":
            print("erro: tarefa anulada nao tem entrega pra reprovar", file=sys.stderr)
            return 13
        if antes not in RESULTADOS:
            print("erro: a linha de %s esta sem resultado valido. Nada foi alterado." % alvo_txt, file=sys.stderr)
            return 13
        rod = d.get("rodadas")
        rod = rod if isinstance(rod, int) and not isinstance(rod, bool) else 0
        er = d.get("erros")
        if isinstance(er, str):
            er = [er]
        er = list(er) if isinstance(er, list) else []
        cl = d.get("classes")
        cl = list(cl) if isinstance(cl, list) else []
        for c in novas_classes:
            if c not in cl:
                cl.append(c)
        if antes == "de_primeira":
            d["resultado"] = "corrigido"
        d["rodadas"] = rod + 1
        d["erros"] = er + novos
        d["classes"] = cl
        d["reprovado"] = True
        ln = linhas[i]
        fim = ln[len(ln.rstrip("\r\n")):]
        shutil.copyfile(reg, reg + ".antes-de-reprovar")
        nova = json.dumps(d, ensure_ascii=False)
        linhas[i] = nova + fim
        _gravar_atomico(reg, "".join(linhas))
        print(nova)
        print("reprovado: %s %s %s %s -> %s (rodadas %d)" % (
            d.get("id", "-"), d.get("tipo"), d.get("modelo"), antes, d["resultado"], d["rodadas"]))
        return 0

    try:
        return _com_trava(reg + ".trava", trabalho)
    except (OSError, UnicodeError) as e:
        print("erro: nao consegui reescrever o registro: %s. Nada foi alterado." % e, file=sys.stderr)
        return 13


# Completar registros antigos: versao do modelo, effort e custo saem do transcript do agente,
# que o Claude Code apaga com uns 30 dias. Transcript mexido ha menos que isso pode estar no meio.
COMPLETAR_ASSENTADO_S = 600


def _tem_texto(v):
    return isinstance(v, str) and bool(v)


def _falta_completar(d):
    """True se o registro ainda nao tem versao, effort ou custo_usd."""
    return (not _tem_texto(d.get("versao")) or not _tem_texto(d.get("effort"))
            or usd_do_registro(d) is None)


def _acumulado(d, parte):
    """Linha antiga da 2a tarefa em diante: os numeros dela somam as tarefas anteriores do operario."""
    return parte > 1 and not isinstance(d.get("parte"), int)


def _mudancas_completar(d, a, m, parte=0):
    """Campos a gravar em d. a = analisar_agente e m = medir_transcript do trecho desta linha; parte = qual
    tarefa do operario ela e (0 = a unica). Decide sempre com o registro atual (relido na trava)."""
    mud = {}
    a = a if isinstance(a, dict) else {}
    refaz = bool(a) and _acumulado(d, parte)
    if refaz:
        mud.update(parte=parte, tokens_saida=a["tokens_saida"], tokens_v=TOKENS_V, respostas=a["respostas"],
                   respostas_1a=_respostas_1a(a, d.get("rodadas") or 0))
    antigo = not _tem_texto(d.get("versao"))
    if antigo and a.get("versao"):
        mud["versao"] = a["versao"]
    real = a.get("effort")
    if real:
        ef = d.get("effort")
        if not _tem_texto(ef):
            mud["effort"] = real
        elif antigo and ef != real:
            mud["effort_pedido"] = ef
            mud["effort"] = real
    if isinstance(m, dict):
        v = m.get("custo_usd")
        if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0:
            atual = usd_do_registro(d)
            # linha unica so cresce (correcao depois do registro); com mais de uma, a anterior tambem
            # desce: ela pode ter levado o transcript inteiro antes de a seguinte existir
            if atual is None or refaz or v > atual * 1.01 or (parte and v < atual * 0.99):
                mud["custo_usd"] = round(float(v), 4)
    return mud


def _trechos(regs):
    """{id: (desde, ate, parte)} das linhas de operario com mais de uma: cada uma fica com o trabalho
    entre o registro anterior e o dela; a ultima vai ate o fim do transcript. Linha sem hora = None: nao da
    pra saber o trecho, e medir o operario inteiro somaria o trabalho das outras de novo."""
    por = {}
    for d in regs:
        por.setdefault(d["agente"], []).append(d)
    out = {}
    for g in por.values():
        horas = sorted((t, i, d["id"]) for i, d in enumerate(g) for t in [_epoca(d.get("ts"))] if t is not None)
        if len(g) > 1 and len(horas) < len(g):
            com_hora = set(id_ for _t, _i, id_ in horas)
            out.update((d["id"], None) for d in g if d["id"] not in com_hora)
        if len(horas) < 2:
            continue
        for k, (t, _i, id_) in enumerate(horas):
            out[id_] = (horas[k - 1][0] if k else None, t if k < len(horas) - 1 else None, k + 1)
    return out


def _indice_subagents():
    """{sessao: [pastas subagents]} de todas as pastas de projeto, numa passada so."""
    idx = {}
    try:
        with os.scandir(_long(p_projects())) as it:
            projetos = [e.path for e in it if e.is_dir()]
    except OSError:
        return idx
    for pj in projetos:
        try:
            with os.scandir(pj) as it:
                for e in it:
                    sub = os.path.join(e.path, "subagents")
                    if e.is_dir() and os.path.isdir(sub):
                        idx.setdefault(e.name, []).append(sub)
        except OSError:
            continue
    return idx


def _achar_jsonl(idx, sessao, agente):
    """(jsonl, meta) do agente na sessao, ou (None, None) se o transcript nao esta no disco."""
    if "/" in agente or "\\" in agente or agente in (".", ".."):
        return None, None
    for sub in idx.get(sessao, []):
        jsonl = os.path.join(sub, agente + ".jsonl")
        if os.path.isfile(jsonl):
            return jsonl, os.path.join(sub, agente + ".meta.json")
    return None, None


def _finished(meta):
    try:
        return _ler_json(meta).get("finished") is True
    except Exception:
        return False


def completar_registro(agora=None):
    """Preenche versao, effort e custo_usd dos registros antigos, lendo o transcript do agente
    enquanto ele existe no disco. So mexe no que falta ou no que o transcript corrigiu depois.
    Devolve {com_agente, completados, ja_completos, sem_transcript, em_andamento}."""
    cont = {"com_agente": 0, "completados": 0, "ja_completos": 0,
            "sem_transcript": 0, "em_andamento": 0}
    reg = p_registro()
    if not os.path.exists(reg):
        return cont
    agora = time.time() if agora is None else agora
    linhas = _linhas_cruas(reg)
    regs = []
    for ln in linhas:
        try:
            d = json.loads(ln)
        except Exception:
            continue
        if isinstance(d, dict) and all(_tem_texto(d.get(k)) for k in ("id", "agente", "sessao")):
            regs.append(d)
    cont["com_agente"] = len(regs)
    idx = _indice_subagents()
    trechos = _trechos(regs)
    # hora da ultima passada: transcript parado desde antes dela, de operario sem linha nova, ja foi lido
    marca = reg + ".completado"
    try:
        passada = os.path.getmtime(marca)
    except OSError:
        passada = None
    ultima_linha = {}
    for d in regs:
        ultima_linha[d["agente"]] = max(_epoca(d.get("ts")) or 0, ultima_linha.get(d["agente"], 0))
    pend = {}
    achou = falhou = False
    for d in regs:
        trecho = trechos.get(d["id"], (None, None, 0))
        if trecho is None:
            cont["sem_transcript"] += 1
            continue
        desde, ate, parte = trecho
        falta = _falta_completar(d) or _acumulado(d, parte)
        jsonl, meta = _achar_jsonl(idx, d["sessao"], d["agente"])
        mtime = None
        if jsonl is not None:
            try:
                mtime = os.path.getmtime(jsonl)
            except OSError:
                mtime = None
        if mtime is None:
            cont["sem_transcript" if falta else "ja_completos"] += 1
            continue
        achou = True
        ts = _parse_ts(d["ts"]) if _tem_texto(d.get("ts")) else None
        mexido_depois = ts is not None and mtime > ts.timestamp() + 60
        ja_lido = (passada is not None and mtime < passada - COMPLETAR_ASSENTADO_S
                   and ultima_linha[d["agente"]] < passada)
        if not falta and (ja_lido or not mexido_depois):
            cont["ja_completos"] += 1
            continue
        if agora - mtime < COMPLETAR_ASSENTADO_S and not _finished(meta):
            cont["em_andamento"] += 1
            continue
        a = analisar_agente(meta, desde, ate)
        if parte and not a["versao"]:   # trecho sem resposta: versao e effort sao os do operario
            inteiro = analisar_agente(meta)
            a.update((k, inteiro[k]) for k in ("versao", "effort"))
        m = medir_transcript(jsonl, desde, ate)
        falhou = falhou or (m is None and bool(a["versao"]))   # sem versao = so erro da API: nao ha o que medir
        if not _mudancas_completar(d, a, m, parte):
            cont["ja_completos"] += 1
            continue
        pend[d["id"]] = (a, m, parte)

    def marcar():
        if falhou or not achou:   # pasta de projetos errada ou medicao que nao saiu: a proxima passada rele
            return
        with open(marca, "a"):
            os.utime(marca, (agora, agora))

    if not pend:
        marcar()
        return cont

    def trabalho():
        linhas = _linhas_cruas(reg)
        novas, feitos = [], 0
        for ln in linhas:
            try:
                d = json.loads(ln)
            except Exception:
                d = None
            if isinstance(d, dict) and _tem_texto(d.get("id")) and d["id"] in pend:
                mud = _mudancas_completar(d, *pend[d["id"]])
                if mud:
                    d.update(mud)
                    fim = ln[len(ln.rstrip("\r\n")):]
                    ln = json.dumps(d, ensure_ascii=False) + fim
                    feitos += 1
            novas.append(ln)
        if feitos:
            copia = reg + ".antes-de-completar"
            if not os.path.exists(copia):   # so a 1a: e a unica com os numeros de antes da migracao
                _gravar_atomico(copia, "".join(linhas))   # inteira ou nenhuma
            _gravar_atomico(reg, "".join(novas))
        return feitos

    cont["completados"] = _com_trava(reg + ".trava", trabalho)
    marcar()
    return cont


def cmd_completar(args):
    try:
        r = completar_registro()
    except (OSError, UnicodeError) as e:
        print("erro: nao consegui completar o registro: %s. Nada foi alterado." % e, file=sys.stderr)
        return 13
    if args.json:
        print(json.dumps(r, ensure_ascii=False))
        return 0
    print("completar: %d registros com agente; %d completados, %d ja completos, %d sem transcript, "
          "%d em andamento" % (r["com_agente"], r["completados"], r["ja_completos"],
                               r["sem_transcript"], r["em_andamento"]))
    return 0


def _respostas_1a(info, rodadas):
    """Respostas ate a 1a entrega, ou None quando nao da pra dizer."""
    n, r1 = info["respostas"], info["respostas_1a"]
    if not n:
        return None
    return n if rodadas == 0 else (r1 if r1 < n else None)


def _ja_registrado(agente):
    """(hora do ultimo registro deste operario, qual tarefa dele e a proxima). (None, 1) = a primeira."""
    horas = [_epoca(r["ts"]) for r in ler_registro() if r.get("agente") == agente]
    horas = [h for h in horas if h is not None]
    return (max(horas), len(horas) + 1) if horas else (None, 1)


def cmd_registrar(args):
    if args.brief < 1 or args.brief > 3:
        print("erro: --brief deve ser 1, 2 ou 3", file=sys.stderr)
        return 13
    if args.rodadas < 0:
        print("erro: --rodadas nao pode ser negativo", file=sys.stderr)
        return 13
    if args.resultado == "de_primeira" and args.rodadas != 0:
        print("erro: de_primeira exige --rodadas 0", file=sys.stderr)
        return 13
    if args.resultado == "corrigido" and args.rodadas < 1:
        print("erro: corrigido exige --rodadas >= 1", file=sys.stderr)
        return 13
    for e in (args.erro or []):
        if _classe_do_erro(e)[0] is None:
            print('erro: --erro sem classe: "%s"' % e[:60], file=sys.stderr)
            print('use "classe: detalhe", um erro por --erro. Classes:', file=sys.stderr)
            for c, v in CLASSES_ERRO.items():
                print("  %s: %s" % (c, v[0]), file=sys.stderr)
            print('"outro: detalhe" so quando nenhuma couber. Nada foi gravado.', file=sys.stderr)
            return 13

    tipo, modelo = args.tipo, args.modelo
    info = None
    pedido = None
    desde, parte, total = None, 1, None
    if args.agente:
        info, msg = _achar_agente(args.agente)
        if info is None:
            print("erro: %s" % msg, file=sys.stderr)
            return 13
        if not tipo:
            tipo = info["tipo"]
        real = _alias_real(info["reais"])
        if real:
            if modelo and modelo != real:
                pedido = modelo
                print("AVISO: pedido %s, rodou %s" % (modelo, real), file=sys.stderr)
            modelo = real
        # operario que ja tem linha no registro: esta fica so com o que ele fez depois dela
        total = info["respostas"]
        desde, parte = _ja_registrado(info["agente"])
        if desde is not None:
            t = analisar_agente(info["_jsonl"][:-len(".jsonl")] + ".meta.json", desde=desde)
            info.update((k, t[k]) for k in ("tokens_saida", "respostas", "respostas_1a"))
            if t["versao"]:
                info.update((k, t[k]) for k in ("versao", "effort", "contexto_max"))
    if tipo not in TIPOS:
        print("erro: nao consegui determinar o tipo (use --tipo ou a tag [modelo:tipo] na descricao)",
              file=sys.stderr)
        return 13
    if modelo not in MODELOS:
        print("erro: nao consegui determinar o modelo (use --modelo)", file=sys.stderr)
        return 13
    ach, conf = getattr(args, "achados", None), getattr(args, "confirmados", None)
    if ach is not None or conf is not None:
        if tipo != "revisao":
            print("erro: --achados e --confirmados so valem para revisao", file=sys.stderr)
            return 13
        if (ach is not None and ach < 0) or (conf is not None and conf < 0):
            print("erro: --achados e --confirmados nao podem ser negativos", file=sys.stderr)
            return 13
        if conf is not None and ach is None:
            print("erro: --confirmados exige --achados", file=sys.stderr)
            return 13
        if conf is not None and conf > ach:
            print("erro: --confirmados nao pode passar de --achados", file=sys.stderr)
            return 13

    classes = []

    def limpa(txt, n):
        if txt is None:
            return None
        t, cls = redigir(txt)
        classes.extend(cls)
        return _trunc(_limpar(t), n)

    ts = datetime.now().astimezone().isoformat(timespec="seconds")
    rec = {
        "tipo": tipo,
        "modelo": modelo,
        "resultado": args.resultado,
        "rodadas": args.rodadas,
        "brief": args.brief,
    }
    if args.effort:
        rec["effort"] = args.effort
    erros, classes_e = [], []
    avisou_pv = False
    for e in (args.erro or []):
        classe, det = _classe_do_erro(e)
        if ";" in det:
            avisou_pv = True
        erros.append(limpa(det, MAX_ERRO))
        classes_e.append(classe)
    if avisou_pv:
        print('AVISO: --erro com ";" parece juntar mais de um erro: registre um por --erro, '
              'cada um com a sua classe', file=sys.stderr)
    if erros:
        rec["erros"] = erros
        rec["classes"] = classes_e
    if args.frente:
        fr = limpa(args.frente, MAX_FRENTE)
        if fr:
            rec["frente"] = fr
    if args.licao:
        rec["licao"] = limpa(args.licao, MAX_LICAO)
    if args.projeto:
        rec["projeto"] = limpa(args.projeto, MAX_TAREFA)
    tarefa = args.tarefa or (info["descricao"] if info else None)
    if tarefa:
        rec["tarefa"] = limpa(tarefa, MAX_TAREFA)
    if args.experimento:
        rec["experimento"] = True
    if ach is not None:
        rec["achados"] = ach
        if conf is not None:
            rec["confirmados"] = conf
    if args.tokens is not None:
        rec["tokens"] = args.tokens
    if sessao_atual():
        rec["sessao"] = sessao_atual()
    if info:
        rec["agente"] = info["agente"]
        if parte > 1:
            rec["parte"] = parte
            if not info["respostas"]:
                print("AVISO: nada novo no transcript depois do ultimo registro deste operario: a linha entra "
                      "com custo 0 (o custo esta na anterior). Mesma entrega? Uma tarefa = uma linha, e correcao "
                      "entra nela, com --rodadas. Outra tarefa? Registre cada uma ao fechar, antes de mandar a "
                      "proxima.", file=sys.stderr)
        rec["tokens_saida"] = info["tokens_saida"]
        rec["respostas"] = info["respostas"]
        r1 = _respostas_1a(info, args.rodadas)
        if r1 is not None:
            rec["respostas_1a"] = r1
        rec["tokens_v"] = TOKENS_V
        rec["contexto_max"] = info["contexto_max"]
        rec["profundidade"] = info["profundidade"]
        if info.get("versao"):
            rec["versao"] = info["versao"]
        if info.get("effort"):
            # effort real (o que o transcript mostra) vence o --effort; o pedido so entra se for outro
            pedido_ef = args.effort or info.get("effort_pedido")
            rec["effort"] = info["effort"]
            if pedido_ef and pedido_ef != info["effort"]:
                rec["effort_pedido"] = pedido_ef
                print("AVISO: effort pedido %s, rodou %s (a variavel CLAUDE_CODE_EFFORT_LEVEL vence o "
                      "parametro e o arquivo do papel)" % (pedido_ef, info["effort"]), file=sys.stderr)
        medido = medir_transcript(info["_jsonl"], desde=desde)
        if medido and medido.get("custo_usd") is not None:
            rec["custo_usd"] = round(medido["custo_usd"], 4)
        if info.get("pai"):
            pai = info["pai"]
            nome = pai if pai.startswith("agent-") else "agent-" + pai
            mp = os.path.join(os.path.dirname(info["_jsonl"]), nome + ".meta.json")
            try:
                dp = _ler_json(mp)
                dd = dp.get("description") if isinstance(dp, dict) else None
                if isinstance(dd, str) and dd:
                    rec["mestre"] = limpa(dd, MAX_TAREFA)
            except Exception:
                pass
    if pedido:
        rec["pedido"] = pedido
    if classes:
        rec["redigido"] = sorted(set(classes))
    base = "%s|%s|%d|%d" % (json.dumps(rec, ensure_ascii=False, sort_keys=True), ts,
                            time.time_ns(), os.getpid())
    ordenado = {"ts": ts, "id": hashlib.sha1(base.encode("utf-8")).hexdigest()[:8]}
    ordenado.update(rec)
    linha = json.dumps(ordenado, ensure_ascii=False)
    reg = p_registro()
    try:
        _garantir_pasta(reg)
        def _grava():
            antes = "\n" if _sem_quebra_no_fim(reg) else ""
            with io.open(reg, "a", encoding="utf-8", newline="") as f:
                f.write(antes + linha + "\n")
        _com_trava(reg + ".trava", _grava)
    except OSError as e:
        print("erro: nao consegui gravar o registro: %s" % e, file=sys.stderr)
        return 13

    if info and args.resultado == "de_primeira" and parte == 1:   # o 1o prompt e o brief da 1a tarefa
        try:
            brief_txt = _brief_do_agente(info["_jsonl"])
            if brief_txt and "aceite" not in brief_txt.lower():
                # o brief pode morar num arquivo citado pelo prompt: o ACEITE fica la
                for caminho, conteudo in arquivos_citados(brief_txt):
                    if "aceite" in conteudo.lower():
                        brief_txt += "\n\n--- %s ---\n%s" % (os.path.basename(caminho), conteudo)
                        break
            if brief_txt:
                t, _ = redigir(brief_txt)
                t = _trunc(t, MAX_BRIEF_EXEMPLO)
                cab = "# %s | %s | %s" % (ts[:10], rec.get("projeto", "-"), rec.get("tarefa", "-"))
                os.makedirs(p_exemplos(), exist_ok=True)
                with io.open(p_exemplo(tipo, modelo), "w", encoding="utf-8", errors="replace", newline="") as f:
                    f.write(cab + "\n\n" + t + "\n")
        except OSError as e:
            print("AVISO: nao consegui salvar o exemplo: %s" % e, file=sys.stderr)
    _avisos_registrar(ordenado, args, total)
    print(linha)
    return 0


def _avisos_registrar(rec, args, total=None):
    """Avisos curtos em stderr depois de gravar; nunca derrubam o registrar. total = respostas do
    operario inteiro (a linha guarda so as desta tarefa): o que pesa no agente longo e o contexto todo."""
    ruim = ("corrigido", "escalado", "falhou")
    res, tipo, modelo = rec["resultado"], rec["tipo"], rec["modelo"]
    r1 = rec.get("respostas_1a")
    r1 = r1 if isinstance(r1, int) and not isinstance(r1, bool) else None
    try:
        if r1 is not None and r1 >= GRANDE_RESPOSTAS and tipo in TIPOS_ESCRITA and res in ruim:
            t = tamanho_tipo(ler_registro(), tipo)
            if t is None:
                print("AVISO: tarefa grande (%d respostas ate a 1a entrega). Na proxima: um objetivo por tarefa."
                      % r1, file=sys.stderr)
            elif t["pesa"]:
                print("AVISO: tarefa grande (%d respostas ate a 1a entrega; em %s, com %d ou mais passa de "
                      "primeira %d/%d, contra %d/%d nas menores). Na proxima: um objetivo por tarefa."
                      % (r1, tipo, t["corte"], t["gra"][0], t["gra"][1], t["peq"][0], t["peq"][1]),
                      file=sys.stderr)
    except Exception:
        pass
    try:
        if (res == "de_primeira" and not args.experimento and tipo in TIPOS_ESCRITA
                and modelo in ESCADA and r1 is not None and r1 < PEQUENA_RESPOSTAS):
            rota = rota_tipo(ler_registro(), tipo)
            exp = rota.get("experimento")
            if exp and exp["modelo"] in ESCADA and ESCADA.index(exp["modelo"]) < ESCADA.index(modelo):
                print("AVISO: tarefa pequena (%d respostas) de primeira em %s: a proxima parecida de %s "
                      "vale o experimento em %s brief %d effort %s (feitos %d de %d), registrando com "
                      "--experimento." % (r1, modelo, tipo, exp["modelo"], exp["brief"], exp["effort"],
                                          exp["feitos"], exp["meta"]),
                      file=sys.stderr)
    except Exception:
        pass
    try:
        if res in ruim and not args.erro and not args.licao:
            print("AVISO: %s sem --erro e sem --licao: a ficha nao aprende com esta linha. "
                  "Erro do operario = --erro \"classe: detalhe\"; faltou no brief = --licao." % res,
                  file=sys.stderr)
    except Exception:
        pass
    try:
        if res == "de_primeira" and tipo in ("front", "design"):
            print("AVISO: tela de primeira so vale se voce VIU o print (desktop e celular). O dono reprovou "
                  "depois? reprovar --id %s --erro \"visual: <o que ele disse>\"." % rec.get("id", "<id>"),
                  file=sys.stderr)
    except Exception:
        pass
    try:
        if tipo == "revisao" and res != "anulado" and getattr(args, "achados", None) is None:
            print("AVISO: revisao sem --achados/--confirmados: o placar do revisor fica sem dado "
                  "(0 e 0 tambem vale).", file=sys.stderr)
    except Exception:
        pass
    try:
        resp = total if total is not None else rec.get("respostas")
        if (isinstance(resp, int) and not isinstance(resp, bool) and resp >= AGENTE_LONGO
                and tipo != "coordenacao" and res != "anulado"):
            ctx = rec.get("contexto_max")
            extra = ""
            if isinstance(ctx, int) and not isinstance(ctx, bool) and ctx > 0:
                extra = ", contexto ate %d mil" % round(ctx / 1000.0)
            print("AVISO: agente longo (%d respostas%s): cada resposta rele o contexto inteiro, entao o "
                  "fim da tarefa custa bem mais que o comeco. Na proxima: entregas menores com arquivo de "
                  "notas, e a continuacao vai pra operario novo que le as notas." % (resp, extra),
                  file=sys.stderr)
    except Exception:
        pass
    try:
        ef = rec.get("effort")
        if ef in EFFORT_CARO and res != "anulado":
            usd = usd_do_registro(rec)
            pad = effort_padrao(tipo, modelo)
            print("AVISO: rodou em effort %s%s: acima de high o gasto sobe de 2,5 a 3 vezes por 1 a 3 pontos "
                  "de acerto. Se nao foi ordem do usuario, passe effort no despacho%s."
                  % (ef, (" (%s)" % fmt_usd(usd)) if usd is not None else "",
                     (" (padrao de %s em %s: %s)" % (tipo, modelo, pad)) if pad is not None else ""),
                  file=sys.stderr)
    except Exception:
        pass
    try:
        resp = total if total is not None else rec.get("respostas")
        if (tipo == "coordenacao" and modelo == "fable" and res != "anulado"
                and isinstance(resp, int) and not isinstance(resp, bool) and resp >= ENGENHEIRO_LONGO):
            print("AVISO: engenheiro longo (%d respostas): cada consulta retomada rele a conversa inteira com "
                  "o cache frio. Uma visita = um engenheiro novo lendo a planta." % resp, file=sys.stderr)
    except Exception:
        pass


# ----------------------------------------------------------------------------
# Rota (evidencia por nivel de brief)
# ----------------------------------------------------------------------------
def _norm_erro(e):
    e = (e or "").lower().strip()
    e = re.sub(r"\s+", " ", e)
    e = re.sub(r"[\s\.\,\;\:\!\?]+$", "", e)
    return e


def _pares(regs, tipo, m):
    return [r for r in regs if r["tipo"] == tipo and r["modelo"] == m
            and r["resultado"] != "anulado"][-JANELA:]


def _da_versao(regs, m, atual):
    """id() dos registros de m que contam na versao atual: os que a dizem e os sem versao (registrar com
    --tipo e --modelo, sem transcript, nao grava versao) que vieram depois do primeiro deles, pela hora.
    Linha sem hora legivel vale pela posicao no arquivo."""
    dizem, mudos = [], []
    for i, r in enumerate(regs):
        if r["modelo"] == m:
            v = num_versao(r.get("versao"))
            if v == atual or v is None:
                (mudos if v is None else dizem).append((i, _epoca(r.get("ts")), r))
    if not dizem:
        return set()
    primeiro = min(((h, i) for i, h, _r in dizem if h is not None), default=None)
    out = set(id(r) for _i, _h, r in dizem)
    out.update(id(r) for i, h, r in mudos
               if (i > dizem[0][0] if h is None or primeiro is None else (h, i) > primeiro))
    return out


def _balde(regs, tipo, m, L):
    """Registros que contam pro par (tipo, modelo) com este nivel de brief.
    Saiu versao nova do modelo: com MIN_N tarefas (ou a falha dura) nela, so ela conta. Antes disso a
    aprovacao da versao anterior continua valendo e a reprovacao nao: o modelo novo ganha a chance."""
    b = [r for r in _pares(regs, tipo, m) if r["brief"] == L]
    atual = versao_atual(regs, m)
    if atual is None:
        return b
    da_atual = _da_versao(regs, m, atual)
    novos = [r for r in b if id(r) in da_atual]
    if len(novos) == len(b):
        return b
    julgados = [r for r in novos if not _do_brief(r)]
    if len(julgados) >= MIN_N or _duro(julgados) or _classe(b) == "nao_da":
        return novos
    return b


def _reprovacao_expirou(regs, tipo, m, L):
    """True quando o balde completo reprova e o que conta hoje nao: a reprovacao era da versao anterior."""
    cheio = [r for r in _pares(regs, tipo, m) if r["brief"] == L]
    return _classe(cheio) == "nao_da" and _classe(_balde(regs, tipo, m, L)) != "nao_da"


def _tok_saida(r):
    """tokens_saida so vale se contado por resposta (tokens_v == TOKENS_V)."""
    t = r.get("tokens_saida")
    tv = r.get("tokens_v")
    if isinstance(tv, bool) or tv != TOKENS_V:
        return None
    return t if isinstance(t, int) and not isinstance(t, bool) else None


def _do_brief(r):
    """rodada causada por brief incompleto: corrigido, sem erro do operario, com licao."""
    return (r["resultado"] == "corrigido" and not any(e for e in r["erros"])
            and bool(r["licao"].strip()))


def _bstats(lista):
    n = len(lista)
    c = {k: 0 for k in RESULTADOS}
    toks = []
    for r in lista:
        c[r["resultado"]] += 1
        t = _tok_saida(r)
        if t is not None:
            toks.append(t)
    return {
        "tok_med": statistics.median(toks) if toks else None,
        "n": n,
        "do_brief": len([r for r in lista if _do_brief(r)]),
        "de_primeira": c["de_primeira"],
        "corrigido": c["corrigido"],
        "escalado": c["escalado"],
        "falhou": c["falhou"],
        "p1": round(c["de_primeira"] / n, 3) if n else 0.0,
        "pok": round((c["de_primeira"] + c["corrigido"]) / n, 3) if n else 0.0,
    }


def _duro(b):
    return len(b) >= FALHAS_SEGUIDAS and all(
        r["resultado"] in ("escalado", "falhou") for r in b[-FALHAS_SEGUIDAS:])


def _classe(b):
    # rodada que voltou por falta no brief nao julga o operario: o balde e avaliado sem ela,
    # com as mesmas regras de sempre (falha de verdade continua pesando inteira)
    j = [r for r in b if not _do_brief(r)]
    if _duro(j):
        return "nao_da"
    s = _bstats(j)
    if s["n"] >= MIN_N and s["pok"] < TAXA_OK_MIN:
        return "nao_da"
    if s["n"] < MIN_N:
        return "sem_dado"
    if s["p1"] < TAXA_1A_MIN:
        return "precisa_ajuda"
    return "bom"


def _avaliar(regs, tipo, m, b0):
    """Devolve (usar, brief, effort, motivos)."""
    L = b0
    motivos = []

    def _nota_versao(nivel):
        if _reprovacao_expirou(regs, tipo, m, nivel):
            msg = "%s reprovado so na versao anterior: a %d.%d ganha nova chance" % (
                (m,) + versao_atual(regs, m))
            if msg not in motivos:
                motivos.append(msg)

    _nota_versao(b0)
    if _classe(_balde(regs, tipo, m, b0)) == "sem_dado":
        for L2 in range(b0 + 1, 4):
            b2 = _balde(regs, tipo, m, L2)
            if _classe(b2) == "bom":
                dp = _bstats(b2)["de_primeira"]
                _nota_versao(L2)
                return True, L2, None, motivos + [
                    "sem prova com brief %d; provado com brief %d (%d/%d)" % (b0, L2, dp, len(b2))]
    while True:
        _nota_versao(L)
        b = _balde(regs, tipo, m, L)
        s = _bstats(b)
        c = _classe(b)
        if c in ("sem_dado", "bom"):
            return True, L, None, motivos
        if c == "precisa_ajuda":
            if L >= 3:
                saida = "ja roda em high: tarefa menor" if effort_padrao(tipo, m) == "high" else "effort high"
                motivos.append("%s brief 3: de primeira %d/%d -> %s" % (
                    m, s["de_primeira"], s["n"] - s["do_brief"], saida))
                return True, 3, "high", motivos
            motivos.append("%s brief %d: de primeira %d/%d -> brief %d" % (
                m, L, s["de_primeira"], s["n"] - s["do_brief"], L + 1))
            L += 1
        else:
            ok = s["de_primeira"] + s["corrigido"]
            if L >= 3:
                motivos.append("%s nao deu conta nem com brief 3: ok %d/%d" % (m, ok, s["n"]))
                return False, 3, None, motivos
            motivos.append("%s brief %d: ok %d/%d -> brief 3" % (m, L, ok, s["n"]))
            L = 3


def avisos_par(regs, tipo, m):
    par = _pares(regs, tipo, m)
    cont = {}
    for r in par:
        for k in set(_norm_erro(e) for e in r["erros"]):
            if k:
                cont[k] = cont.get(k, 0) + 1
    ordem = sorted(cont.items(), key=lambda kv: (-kv[1], kv[0]))
    out = []
    listados = set()
    com_erro = [r for r in par if any(e for e in r["erros"])]
    M = len(com_erro)
    por_classe = {}
    for r in com_erro:
        vistas = {}
        for e, c in zip(r["erros"], r["classes"]):
            if e and c != "outro":
                vistas[c] = e
        for c, det in vistas.items():
            ent = por_classe.setdefault(c, [0, ""])
            ent[0] += 1
            ent[1] = det   # registros em ordem: o ultimo a gravar e o mais recente
    for c, (N, ultimo) in sorted(por_classe.items(), key=lambda kv: (-kv[1][0], kv[0])):
        if N >= 2 and len(out) < MAX_AVISOS:
            msg = "cuidado: %d de %d entregas com erro foram de %s (ultimo: %s)" % (
                N, M, c, ultimo[:100])
            if CLASSES_ERRO[c][1]:
                msg += " -> no brief: " + CLASSES_ERRO[c][1]
            out.append(msg)
    for k, v in ordem:
        if v >= 2 and len(out) < MAX_AVISOS:
            out.append("cuidado: %s (%dx)" % (k, v))
            listados.add(k)
    modelo_regs = [r for r in regs if r["modelo"] == m
                   and r["resultado"] != "anulado"][-JANELA_GERAL:]
    g = {}
    for r in modelo_regs:
        # reprovacao do dono fala de UMA entrega daquele tipo: nao e tropeco geral do modelo
        if r.get("reprovado") is True and r["tipo"] != tipo:
            continue
        for k in set(_norm_erro(e) for e in r["erros"]):
            if k:
                g[k] = g.get(k, 0) + 1
    for k, v in sorted(g.items(), key=lambda kv: (-kv[1], kv[0])):
        if v >= 3 and k not in listados:
            out.append("geral: %s (%dx)" % (k, v))
            break
    return out


def _nome_projeto(r):
    p = r.get("projeto")
    return p.strip() if isinstance(p, str) else ""


def projeto_da_pasta(regs, pasta=None):
    """Projeto do registro que bate com a raiz do git da pasta ou, se ela nao bate, com alguma
    pasta subindo a partir da atual. None se nada bate."""
    nomes = {}
    for r in regs:
        p = _nome_projeto(r)
        if p:
            nomes[p.lower()] = p
    if not nomes:
        return None
    try:
        atual = os.path.abspath(pasta or os.getcwd())
    except OSError:
        return None
    subindo = [atual]
    while os.path.dirname(subindo[-1]) != subindo[-1]:
        subindo.append(os.path.dirname(subindo[-1]))
    raiz = [d for d in subindo if os.path.exists(os.path.join(d, ".git"))][:1]
    for d in raiz + subindo:
        p = nomes.get(os.path.basename(d).lower())
        if p:
            return p
    return None


def _por_projeto(itens, projeto, maximo, max_outros):
    """itens = [(registro, texto)]. Devolve (itens que valem, quantos mostrar, funcao do prefixo): os do
    projeto sem prefixo; se ele nao tem nenhum, poucos dos outros com o nome do projeto na frente."""
    if not projeto:
        return itens, maximo, lambda p: "(%s) " % p if p else ""
    alvo = projeto.strip().lower()
    dele = [it for it in itens if _nome_projeto(it[0]).lower() == alvo]
    if dele:
        return dele, maximo, lambda p: ""
    return itens, max_outros, lambda p: "(%s) " % (p or "outro projeto")


def faltou_par(regs, tipo, m, projeto=None):
    """licoes distintas dos registros devolvidos por falta no brief (mais recente primeiro, max 2;
    com projeto, as dele, ou 1 de outro projeto com o nome na frente)."""
    itens = [(r, r["licao"].strip()) for r in _pares(regs, tipo, m) if _do_brief(r)]
    itens, maximo, prefixo = _por_projeto(itens, projeto, 2, 1)
    vistos = set()
    out = []
    for r, l in reversed(itens):
        if l.lower() in vistos:
            continue
        vistos.add(l.lower())
        out.append(prefixo(_nome_projeto(r)) + l)
        if len(out) >= maximo:
            break
    return out


def classe_do_tipo(regs, tipo):
    """Classe de erro mais comum no TIPO, somando todos os modelos: trocar o modelo da rota
    nao apaga o que o tipo de tarefa ja ensinou. Devolve (classe, n, com_erro) ou None."""
    rs = [r for r in regs if r["tipo"] == tipo and r["resultado"] != "anulado"][-JANELA_GERAL:]
    com_erro = 0
    cont = {}
    for r in rs:
        if not any(e for e in r["erros"]):
            continue
        com_erro += 1
        for c in set(c for e, c in zip(r["erros"], r["classes"]) if e and c != "outro"):
            cont[c] = cont.get(c, 0) + 1
    if not cont:
        return None
    c, n = sorted(cont.items(), key=lambda kv: (-kv[1], kv[0]))[0]
    if n < CLASSE_TIPO_MIN:
        return None
    return c, n, com_erro


def avisos_rota(regs, tipo, m):
    """Avisos do par (tipo, modelo) mais, se couber, o da classe mais comum no tipo."""
    out = avisos_par(regs, tipo, m)
    ct = classe_do_tipo(regs, tipo)
    if ct and len(out) < MAX_AVISOS and not any((" foram de %s " % ct[0]) in a for a in out):
        msg = "no tipo: %d de %d entregas com erro foram de %s, somando os modelos" % (
            ct[1], ct[2], ct[0])
        if CLASSES_ERRO[ct[0]][1]:
            msg += " -> no brief: " + CLASSES_ERRO[ct[0]][1]
        out.append(msg)
    return out


def licoes_par(regs, tipo, m, projeto=None):
    itens = [(r, r["licao"].strip()) for r in _pares(regs, tipo, m)
             if r["resultado"] in ("de_primeira", "corrigido") and not _do_brief(r)
             and r["licao"].strip()]
    itens, maximo, prefixo = _por_projeto(itens, projeto, 3, 2)
    grupos = {}
    for i, (r, l) in enumerate(itens):
        g = grupos.setdefault(l.lower(), {"n": 0})
        g["n"] += 1
        g["i"] = i
        g["txt"] = l
        g["proj"] = _nome_projeto(r)
    ordem = sorted(grupos.values(), key=lambda g: (-g["n"], -g["i"]))[:maximo]
    return [prefixo(g["proj"])
            + (("%s (%dx)" % (g["txt"], g["n"])) if g["n"] > 1 else g["txt"]) for g in ordem]


def esforcos_par(regs, tipo, m):
    """Acerto e custo por (versao, effort) do par; so grupos com 2 ou mais registros, max 4."""
    grupos = {}
    par = [r for r in regs if r["tipo"] == tipo and r["modelo"] == m
           and r["resultado"] != "anulado"][-JANELA_GERAL:]
    for r in par:
        ef = r.get("effort")
        if ef in EFFORTS:
            grupos.setdefault((num_versao(r.get("versao")), ef), []).append(r)

    def ordem(kv):
        (v, ef), rs = kv
        return (v is None, tuple(-x for x in v) if v else (), -len(rs), EFFORTS.index(ef))

    out = []
    for (v, ef), rs in sorted([kv for kv in grupos.items() if len(kv[1]) >= 2], key=ordem)[:4]:
        usd = [u for u in (usd_do_registro(r) for r in rs) if u]   # 0 = registro repetido, nao e tarefa barata
        conf = []
        if tipo == "revisao":
            conf = [r["confirmados"] for r in rs
                    if all(isinstance(r.get(k), int) and not isinstance(r.get(k), bool)
                           for k in ("achados", "confirmados"))]
        out.append({
            "versao": "%d.%d" % v if v else "?",
            "effort": ef,
            "n": len(rs),
            "de_primeira": len([r for r in rs if r["resultado"] == "de_primeira"]),
            "usd_med": statistics.median(usd) if usd else None,
            "conf_por_rev": sum(conf) / float(len(conf)) if conf else None,
        })
    return out


def _stats_tipo(regs, tipo):
    out = {}
    for m in MODELOS:
        par = _pares(regs, tipo, m)
        if not par:
            continue
        s = _bstats(par)
        niveis = {}
        for L in (1, 2, 3):
            b = [r for r in par if r["brief"] == L]
            if b:
                niveis[str(L)] = _bstats(b)
        s["niveis"] = niveis
        n_rev = ach = conf = 0
        for r in par:
            a, c = r.get("achados"), r.get("confirmados")
            if (isinstance(a, int) and not isinstance(a, bool)
                    and isinstance(c, int) and not isinstance(c, bool)):
                n_rev += 1
                ach += a
                conf += c
        s["placar"] = [n_rev, ach, conf]
        out[m] = s
    return out


def rota_tipo(regs, tipo, agora=None, projeto=None):
    agora = agora or datetime.now().astimezone()
    d, b0 = PADRAO[tipo]
    idx = ESCADA.index(d)
    escolha = None  # (modelo, brief, effort, motivos)
    acum = []

    # 1) promocao. Onde nada pega o erro (design, revisao, coordenacao) "de primeira" nao prova o modelo menor
    for m in ([] if tipo in EFFORT_JUIZO else ESCADA[:idx]):
        for L in (1, 2, 3):
            b = [r for r in _balde(regs, tipo, m, L) if not _do_brief(r)]   # falta do brief nao julga o modelo
            s = _bstats(b)
            if s["n"] >= MIN_N and s["p1"] >= TAXA_1A_PROMOVER and not _duro(b):
                escolha = (m, L, None, ["promovido: %s de primeira %d/%d com brief %d" % (
                    m, s["de_primeira"], s["n"], L)])
                break
        if escolha:
            break

    # 2) avaliar a partir do padrao
    if not escolha:
        for m in ESCADA[idx:]:
            usar, L, eff, mot = _avaliar(regs, tipo, m, b0)
            acum.extend(mot)
            if usar:
                escolha = (m, L, eff, acum)
                break

    # 3) todos reprovados
    if not escolha:
        escolha = ("chefe", None, None, acum + ["todos reprovados: o chefe faz"])

    modelo, brief, effort, motivos = escolha
    if not motivos:
        motivos = ["rota padrao, sem historico" if not any(
            r["tipo"] == tipo and r["resultado"] != "anulado" for r in regs)
                   else "rota padrao"]

    # experimento
    experimento = None
    abaixo = None
    if modelo == "chefe":
        abaixo = "opus"
    elif modelo != "haiku":
        abaixo = ESCADA[ESCADA.index(modelo) - 1]
    if tipo in TIPOS_SEM_DESCIDA:
        abaixo = None
    if abaixo and tipo not in TIPOS_SEM_BARATO:
        b3 = _balde(regs, tipo, abaixo, 3)
        cl = _classe(b3)
        par_ab = _pares(regs, tipo, abaixo)
        if cl == "sem_dado":
            if tipo in TIPOS_EXPERIMENTO or par_ab:
                experimento = {"modelo": abaixo, "brief": 3,
                               "motivo": "sem prova com brief 3 (n=%d)" % len(b3)}
        elif par_ab:
            dt = _parse_ts(par_ab[-1]["ts"])
            if dt is not None and agora - dt >= timedelta(days=RETESTE_DIAS):
                experimento = {"modelo": abaixo, "brief": 3,
                               "motivo": "ultimo teste ha %d dias: retestar" % (agora - dt).days}
    if (experimento is None and abaixo and tipo in TIPOS_EXP_FORTE
            and modelo in ("sonnet", "opus") and brief):
        # prova forte = o par inteiro OU um nivel de brief sozinho (um registro solto de outro nivel nao dilui a prova)
        cands = ([dict(_bstats(_pares(regs, tipo, modelo)), de="todos os briefs")]
                 + [dict(_bstats(_balde(regs, tipo, modelo, L)), de="brief %d" % L) for L in (1, 2, 3)])
        fortes = [c for c in cands
                  if c["n"] >= EXP_FORTE_N and c["de_primeira"] / float(c["n"]) >= EXP_FORTE_TAXA]
        sf = max(fortes, key=lambda c: (c["de_primeira"] / float(c["n"]), c["n"])) if fortes else None
        if sf is not None and _classe(_balde(regs, tipo, abaixo, 3)) == "sem_dado":
            experimento = {"modelo": abaixo, "brief": 3,
                           "motivo": "%s acerta %d/%d de primeira (%s): testar %s na tarefa "
                                     "mais mecanica do tipo" % (
                                         modelo, sf["de_primeira"], sf["n"], sf["de"], abaixo)}
    if (EXPERIMENTAR_BRIEF_MENOR and experimento is None and modelo != "chefe" and brief and brief >= 2
            and tipo not in TIPOS_SEM_DESCIDA):
        b = _balde(regs, tipo, modelo, brief)
        s = _bstats(b)
        if (s["n"] >= BRIEF_MENOR_N and s["p1"] >= BRIEF_MENOR_TAXA
                and _classe(_balde(regs, tipo, modelo, brief - 1)) == "sem_dado"):
            experimento = {"modelo": modelo, "brief": brief - 1,
                           "motivo": "acerta com brief %d (%d/%d): testar com menos detalhe" % (
                               brief, s["de_primeira"], s["n"])}
    versao = None
    if modelo != "chefe":
        effort = effort or effort_padrao(tipo, modelo)
        atual = versao_atual(regs, modelo)
        versao = "%d.%d" % atual if atual else None
    if experimento:
        experimento["effort"] = effort_padrao(tipo, experimento["modelo"])
        experimento["avisos"] = avisos_par(regs, tipo, experimento["modelo"])
        experimento["feitos"] = len([r for r in _pares(regs, tipo, experimento["modelo"])
                                     if r.get("experimento") is True
                                     and r["brief"] == experimento["brief"]])
        experimento["meta"] = EXP_META

    ex = p_exemplo(tipo, modelo)
    return {
        "tipo": tipo,
        "modelo": modelo,
        "brief": brief,
        "effort": effort,
        "versao": versao,
        "motivo": "; ".join(motivos),
        "experimento": experimento,
        "regra": REGRA_TIPO.get(tipo),
        "avisos": avisos_rota(regs, tipo, modelo),
        "licoes": licoes_par(regs, tipo, modelo, projeto),
        "faltou": faltou_par(regs, tipo, modelo, projeto),
        "do_brief": [len([r for r in _pares(regs, tipo, modelo) if _do_brief(r)]),
                     len(_pares(regs, tipo, modelo))],
        "exemplo": ex if os.path.exists(ex) else None,
        "stats": _stats_tipo(regs, tipo),
        "esforcos": esforcos_par(regs, tipo, modelo),
        "tamanho": tamanho_tipo(regs, tipo) if tipo in TIPOS_ESCRITA else None,
    }


def todas_rotas(regs, tipo=None, projeto=None):
    return [rota_tipo(regs, t, projeto=projeto) for t in ([tipo] if tipo else TIPOS)]


def _fmt_stats(stats):
    partes = []
    for m, s in stats.items():
        niv = []
        for L, b in sorted(s["niveis"].items()):
            t = "b%s 1a %d/%d ok %d/%d" % (
                L, b["de_primeira"], b["n"], b["de_primeira"] + b["corrigido"], b["n"])
            if b.get("tok_med") is not None:
                t += " ~%dk" % int(round(b["tok_med"] / 1000.0))
            niv.append(t)
        t = "%s %s" % (m, "; ".join(niv))
        pl = s.get("placar")
        if pl and pl[0] > 0:
            t += " achados %d confirmados %d em %d revisoes" % (pl[1], pl[2], pl[0])
        partes.append(t)
    return " | ".join(partes)


def texto_tamanho_tipo(t):
    """Texto do tamanho de um tipo, so quando a diferenca pesa; senao None."""
    if not t or not t["pesa"]:
        return None
    return ("tamanho: menos de %d respostas passa de primeira %d/%d; com %d ou mais, %d/%d "
            "-> um objetivo por tarefa" % (
                t["corte"], t["peq"][0], t["peq"][1], t["corte"], t["gra"][0], t["gra"][1]))


def _fmt_esforcos(esforcos):
    partes = []
    for e in esforcos:
        t = "%s %s %d/%d" % (e["versao"], e["effort"], e["de_primeira"], e["n"])
        if e["usd_med"] is not None:
            t += " ~" + fmt_usd(e["usd_med"])
        if e["conf_por_rev"] is not None:
            t += (" %.1f confirmados/revisao" % e["conf_por_rev"]).replace(".", ",")
        partes.append(t)
    return " | ".join(partes)


def texto_rota(r):
    if r["modelo"] == "chefe":
        L = ["%s -> chefe faz direto (%s)" % (r["tipo"], r["motivo"])]
    else:
        cab = "%s -> %s brief %d" % (r["tipo"], r["modelo"], r["brief"])
        if r["effort"]:
            cab += " effort %s" % r["effort"]
        L = [cab + " (%s)" % r["motivo"]]
    if r.get("regra"):
        L.append("  regra: " + r["regra"])
    for a in r["avisos"]:
        L.append("  " + a)
    tam = texto_tamanho_tipo(r["tamanho"])
    if tam:
        L.append("  " + tam)
    if r["do_brief"][0] >= 2:
        L.append("  brief: %d das ultimas %d entregas voltaram por falta no brief "
                 "(nao conta contra o modelo)" % (r["do_brief"][0], r["do_brief"][1]))
    for f in r["faltou"]:
        L.append("  faltou no brief: " + f)
    for l in r["licoes"]:
        L.append("  licao: " + l)
    e = r["experimento"]
    if e:
        L.append("  experimento: %s brief %d effort %s (%s; feitos %d de %d)" % (
            e["modelo"], e["brief"], e["effort"], e["motivo"], e["feitos"], e["meta"]))
        for a in e.get("avisos", []):
            L.append("    " + a)
    if r["esforcos"]:
        L.append("  esforco: " + _fmt_esforcos(r["esforcos"]))
    if r["exemplo"]:
        L.append("  exemplo: " + r["exemplo"])
    if r["stats"]:
        L.append("  stats: " + _fmt_stats(r["stats"]))
    return L


def cmd_ficha(args):
    regs = ler_registro()
    projeto = (args.projeto or "").strip() or projeto_da_pasta(regs)
    rotas = todas_rotas(regs, args.tipo, projeto)
    if args.json:
        print(json.dumps(rotas, ensure_ascii=False, indent=2))
    else:
        if projeto:
            print("projeto: %s (licoes dele primeiro)" % projeto)
        for r in rotas:
            for l in texto_rota(r):
                print(l)
    return 0


# ----------------------------------------------------------------------------
# Resumo
# ----------------------------------------------------------------------------
def _fmt_mi(n):
    v = n / 1e6
    s = ("%.2f" % v) if (v < 1 and "%.2f" % v != "1.00") else ("%.1f" % v)
    return s.replace(".", ",") + "M"


def cmd_resumo(args):
    try:
        seg = _parse_janela(args.desde)
    except ValueError as e:
        print("erro: %s" % e, file=sys.stderr)
        return 13
    sessao = None if args.todas else sessao_atual()
    limite = datetime.now().astimezone() - timedelta(seconds=seg)
    sel = []
    for r in ler_registro():
        dt = _parse_ts(r["ts"])
        if dt is None or dt < limite:
            continue
        if sessao and r.get("sessao") != sessao:
            continue
        sel.append(r)
    if not sel:
        print("operarios: nenhuma tarefa registrada")
        return 10
    validos = [r for r in sel if r["resultado"] != "anulado"]
    K = len(sel) - len(validos)
    c = {k: 0 for k in RESULTADOS}
    por = {}
    for r in validos:
        c[r["resultado"]] += 1
        t = por.setdefault(r["modelo"], [0, 0])
        t[1] += 1
        if r["resultado"] == "de_primeira":
            t[0] += 1
    ordem = [m for m in MODELOS if m in por]
    mods = "; ".join("%s %d/%d de primeira" % (m, por[m][0], por[m][1]) for m in ordem)
    cabeca = "operarios: %d tarefas, %d de primeira, %d corrigidas, %d escaladas, %d falharam" % (
        len(validos), c["de_primeira"], c["corrigido"], c["escalado"], c["falhou"])
    if K > 0:
        cabeca += ", %d anuladas" % K
    partes = [cabeca]
    if mods:
        partes.append(mods)
    somas = {}
    for r in validos:
        t = _tok_saida(r)
        if t is not None:
            somas[r["modelo"]] = somas.get(r["modelo"], 0) + t
    if somas:
        partes.append("saida: " + PONTO.join(
            "%s %s" % (m, _fmt_mi(somas[m])) for m in MODELOS if m in somas))
    custos = {}
    sem_custo = 0
    for r in validos:
        u = usd_do_registro(r)
        if u is None:
            sem_custo += 1
        else:
            custos[r["modelo"]] = custos.get(r["modelo"], 0.0) + u
    if custos:
        det = PONTO.join("%s %s" % (m, fmt_usd(custos[m])) for m in MODELOS if m in custos)
        if sem_custo:
            det += ", %d sem custo" % sem_custo
        partes.append("custo: %s (%s)" % (fmt_usd(sum(custos.values())), det))
    caros = [r for r in validos if r.get("effort") in EFFORT_CARO]
    if caros:
        usd = [u for u in (usd_do_registro(r) for r in caros) if u is not None]
        t = "esforco caro: %d de %d em %s" % (len(caros), len(validos), "/".join(EFFORT_CARO))
        if usd:
            t += ", " + fmt_usd(sum(usd))
        partes.append(t)
    partes.append("haiku fez %d de %d" % (
        len([r for r in validos if r["modelo"] == "haiku"]), len(validos)))
    forte = [r for r in validos if r["modelo"] in ("opus", "fable") and r["tipo"] in TIPOS_ESCRITA]
    if forte:
        rot = "+".join(m for m in ("opus", "fable") if any(r["modelo"] == m for r in forte))
        toks = [_tok_saida(r) for r in forte]
        toks = [t for t in toks if t is not None]
        partes.append("%s em execucao: %d tarefas, %s de saida, %d de primeira" % (
            rot, len(forte), _fmt_mi(sum(toks)) if toks else "-",
            len([r for r in forte if r["resultado"] == "de_primeira"])))
    com_resp = [r for r in validos if r["tipo"] in TIPOS_ESCRITA
                and isinstance(r.get("respostas_1a"), int) and not isinstance(r.get("respostas_1a"), bool)]
    grandes = [r for r in com_resp if r["respostas_1a"] >= GRANDE_RESPOSTAS]
    if grandes:
        partes.append("grandes: %d de %d de escrita, %d de primeira" % (
            len(grandes), len(com_resp),
            len([r for r in grandes if r["resultado"] == "de_primeira"])))
    print(" | ".join(partes))
    if args.por_frente:
        grupos = {}
        for r in validos:
            f = r.get("frente")
            f = f if isinstance(f, str) and f else "(sem frente)"
            g = grupos.setdefault(f, {"n": 0, "dp": 0, "corr": 0, "falh": 0, "tok": 0})
            g["n"] += 1
            if r["resultado"] == "de_primeira":
                g["dp"] += 1
            elif r["resultado"] == "corrigido":
                g["corr"] += 1
            elif r["resultado"] == "falhou":
                g["falh"] += 1
            t = _tok_saida(r)
            if t is not None:
                g["tok"] += t
                g["com_tok"] = True
        nomes = sorted(k for k in grupos if k != "(sem frente)")
        if "(sem frente)" in grupos:
            nomes.append("(sem frente)")
        for f in nomes:
            g = grupos[f]
            # sem nenhum registro com tokens contados por resposta: "-" (nao e custo zero)
            print("  %s: %d tarefas, %d de primeira, %d corrigidas, %d falharam, saida %s" % (
                f, g["n"], g["dp"], g["corr"], g["falh"],
                _fmt_mi(g["tok"]) if g.get("com_tok") else "-"))
    return 0


# ----------------------------------------------------------------------------
# Atualizar nota
# ----------------------------------------------------------------------------
CABECALHO = (
    "---\n"
    "name: fichas-operarios\n"
    "description: \"Fichas dos operarios Haiku/Sonnet/Opus da skill orquestrador: rota atual por tipo "
    "de tarefa, taxa de acerto, avisos e licoes, geradas do registro\"\n"
    "metadata:\n"
    "  type: reference\n"
    "  origem: auto\n"
    "---\n\n"
    "# Fichas dos operarios (skill orquestrador)\n\n"
    "O trecho entre os marcadores abaixo e gerado por `operarios.py atualizar`.\n"
    "Escreva notas a mao fora dos marcadores: elas sao preservadas.\n\n"
)

PONTO = " \u00b7 "


def _cel(stats, m):
    s = stats.get(m)
    if not s or not s["niveis"]:
        return "-"
    return PONTO.join("b%s %d/%d" % (L, b["de_primeira"], b["n"])
                      for L, b in sorted(s["niveis"].items()))


def gerar_bloco(regs):
    rotas = todas_rotas(regs)
    agora = datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")
    L = []
    L.append("Gerado em %s - %d registros." % (agora, len(regs)))
    L.append("")
    L.append("| tipo | rota atual | haiku (de primeira/n) | sonnet (de primeira/n) | opus (de primeira/n) | avisos |")
    L.append("|---|---|---|---|---|---|")
    for r in rotas:
        if r["modelo"] == "chefe":
            rota = "chefe"
        else:
            rota = "%s b%d" % (r["modelo"], r["brief"])
            if r["effort"]:
                rota += " %s" % r["effort"]
        tam = texto_tamanho_tipo(r["tamanho"])
        av = _limpar("; ".join((["regra: " + r["regra"]] if r.get("regra") else []) + r["avisos"]
                               + ([tam] if tam else []))) or "-"
        L.append("| %s | %s | %s | %s | %s | %s |" % (
            r["tipo"], _limpar(rota), _limpar(_cel(r["stats"], "haiku")),
            _limpar(_cel(r["stats"], "sonnet")), _limpar(_cel(r["stats"], "opus")), av))
    L.append("")
    L.append("## O que funciona")
    L.append("")
    algum = False
    for r in rotas:
        if r["licoes"]:
            algum = True
            L.append("### %s (%s)" % (r["tipo"], r["modelo"]))
            for l in r["licoes"]:
                L.append("- " + _limpar(l))
            L.append("")
    if not algum:
        L.append("Sem licoes registradas ainda.")
        L.append("")
    faltas = [r for r in rotas if r["faltou"]]
    if faltas:
        L.append("## O que faltou no brief")
        L.append("")
        for r in faltas:
            L.append("### %s (%s)" % (r["tipo"], r["modelo"]))
            for f in r["faltou"]:
                L.append("- " + _limpar(f))
            L.append("")
    L.append("## Exemplos de brief")
    L.append("")
    achou = False
    try:
        for nome in sorted(os.listdir(p_exemplos())):
            if nome.endswith(".md"):
                achou = True
                L.append("- " + _limpar(os.path.join(p_exemplos(), nome)))
    except OSError:
        pass
    if not achou:
        L.append("Nenhum exemplo salvo ainda.")
    L.append("")
    return "\n".join(L)


def _gravar_atomico(path, conteudo):
    pasta = os.path.dirname(os.path.abspath(path))
    os.makedirs(pasta, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".ficha-", suffix=".tmp", dir=pasta)
    try:
        with io.open(fd, "w", encoding="utf-8", errors="surrogateescape", newline="") as f:
            f.write(conteudo)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


# ----------------------------------------------------------------------------
# Agentes vivos (limite de agentes ao mesmo tempo)
# ----------------------------------------------------------------------------
# desde a 2.1.349 o Claude Code recusa despacho acima disso ("Concurrent subagent limit reached"); agente de workflow nao conta
LIMITE_AGENTES_PADRAO = 64
FOLGA_AGENTES = 2            # o aviso sai quando faltam ate 2 vagas
VIVO_JANELA_S = 6 * 3600     # sem "finished" e parado ha mais que isso = resto de sessao que caiu
AGENTE_LONGO = 200           # respostas a partir das quais o registrar avisa do custo
ENGENHEIRO_LONGO = 100       # respostas do engenheiro (fable em coordenacao) a partir das quais o registrar avisa


def limite_agentes():
    v = (os.environ.get("CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS") or "").strip()
    try:
        n = int(v)
    except ValueError:
        return LIMITE_AGENTES_PADRAO
    return n if n >= 1 else LIMITE_AGENTES_PADRAO


def agentes_vivos(sessao, agora=None):
    """Agentes da sessao que o Claude Code ainda nao marcou como terminados (meta.json sem
    "finished": true) e com atividade nas ultimas VIVO_JANELA_S. Olha so o primeiro nivel de
    <sessao>/subagents/: os de workflow ficam em subpasta e nao contam no limite do Claude Code; os
    operarios dos mestres ficam no primeiro nivel e contam. Lista do mais recente pro mais parado.
    None = nao da pra saber (sem sessao, sem agentes, ou versao que nao grava "finished")."""
    if not sessao:
        return None
    agora = time.time() if agora is None else agora
    try:
        projetos = [e.path for e in os.scandir(_long(p_projects())) if e.is_dir()]
    except OSError:
        return None
    recentes, antigos = [], []
    vistos = set()   # a mesma sessao pode aparecer em duas pastas de projeto: cada agente conta uma vez
    for proj in projetos:
        sub = os.path.join(proj, sessao, "subagents")
        if not os.path.isdir(sub):
            continue
        try:
            arqs = os.listdir(sub)
        except OSError:
            continue
        for nome in arqs:
            if not (nome.startswith("agent-") and nome.endswith(".meta.json")):
                continue
            if nome in vistos:
                continue
            vistos.add(nome)
            mp = os.path.join(sub, nome)
            try:
                mt = os.stat(mp[:-len(".meta.json")] + ".jsonl").st_mtime
            except OSError:
                try:
                    mt = os.stat(mp).st_mtime
                except OSError:
                    continue
            (recentes if agora - mt <= VIVO_JANELA_S else antigos).append((mt, mp))
    if not recentes and not antigos:
        return None
    marca = False   # esta versao do Claude Code grava "finished"?
    vivos = []
    for mt, mp in recentes:
        try:
            meta = _ler_json(mp)
        except Exception:
            continue
        if not isinstance(meta, dict):
            continue
        if "finished" in meta:
            marca = True
        if meta.get("finished") is True:
            continue
        papel = meta.get("agentType")
        desc = meta.get("description")
        vivos.append({"agente": os.path.basename(mp)[:-len(".meta.json")],
                      "papel": papel if isinstance(papel, str) else "?",
                      "descricao": _limpar(desc) if isinstance(desc, str) else "",
                      "parado_s": max(0, int(agora - mt))})
    if not marca:
        for mt, mp in sorted(antigos, reverse=True)[:40]:
            try:
                meta = _ler_json(mp)
            except Exception:
                continue
            if isinstance(meta, dict) and "finished" in meta:
                marca = True
                break
    if not marca:
        return None
    vivos.sort(key=lambda a: a["parado_s"])
    return vivos


def _dur_curta(s):
    if s < 90:
        return "%d s" % s
    if s < 5400:
        return "%d min" % round(s / 60.0)
    return "%.1f h" % (s / 3600.0)


def cmd_vivos(args):
    sessao = args.sessao or sessao_atual()
    if not sessao:
        print("erro: sem sessao (use --sessao ID ou rode dentro do Claude Code)", file=sys.stderr)
        return 2
    v = agentes_vivos(sessao)
    lim = limite_agentes()
    if args.json:
        print(json.dumps({"sessao": sessao, "limite": lim, "vivos": None if v is None else len(v),
                          "agentes": v or []}, ensure_ascii=False))
        return 0 if v is not None else 10
    if v is None:
        print("nao deu pra contar os agentes vivos da sessao %s (sem agentes, ou esta versao do "
              "Claude Code nao marca agente terminado)" % sessao)
        return 10
    print("%d agente%s vivo%s na sessao %s (o Claude Code recusa acima de %d; %d vaga%s)" % (
        len(v), "" if len(v) == 1 else "s", "" if len(v) == 1 else "s", sessao[:8], lim,
        max(0, lim - len(v)), "" if lim - len(v) == 1 else "s"))
    for a in v[:40]:
        print("  %-16s parado ha %-8s | %s" % (a["papel"].rsplit(":", 1)[-1][:16], _dur_curta(a["parado_s"]),
                                              a["descricao"][:80]))
    return 0


_TAG_DESPACHO = re.compile(r"^\s*\[\s*([^:\]\s]+)\s*:\s*([^\]]+?)\s*\]")


def _p_avisos_despacho():
    return os.path.join(os.path.dirname(os.path.abspath(p_registro())), "despacho-avisos.json")


def _ler_avisos_despacho():
    try:
        with io.open(_p_avisos_despacho(), encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _ja_avisou(sessao, chave):
    if not sessao:
        return False
    v = _ler_avisos_despacho().get(sessao)
    return isinstance(v, list) and chave in v


def _marcar_avisou(sessao, chave):
    if not sessao:
        return
    try:
        d = _ler_avisos_despacho()
        v = d.get(sessao)
        v = v if isinstance(v, list) else []
        if chave not in v:
            v.append(chave)
        d.pop(sessao, None)
        d[sessao] = v
        while len(d) > 30:
            d.pop(next(iter(d)))
        _gravar_atomico(_p_avisos_despacho(), json.dumps(d, ensure_ascii=False))
    except Exception:
        pass


_RE_PARECE_DESIGN = re.compile(
    r"\b(landing|home ?page|pagina inicial|tela inicial|pagina de vendas?|hero|redesenh\w*|redesign|"
    r"identidade visual|acabamento visual|visual novo|novo visual|layout novo|novo layout|"
    r"tela nova|nova tela|pagina nova|nova pagina)\b")


def _sem_acento(s):
    return "".join(ch for ch in unicodedata.normalize("NFD", (s or "").lower())
                   if unicodedata.category(ch) != "Mn")


def avaliar_despacho(d, regs=None):
    """Avisos sobre o despacho de um operario. None = nao e despacho da skill; [] = tudo certo."""
    if not isinstance(d, dict) or d.get("tool_name") not in ("Agent", "Task"):
        return None
    ti = d.get("tool_input")
    if not isinstance(ti, dict):
        return None
    if (os.environ.get("ORQ_SEM_AVISO_DESPACHO") or "").strip().lower() in ("1", "true", "sim", "yes"):
        return None
    st = ti.get("subagent_type")
    papel = st.rsplit(":", 1)[-1] if isinstance(st, str) else ""
    e_orq = papel.startswith("orq-")
    desc = ti.get("description")
    desc = desc if isinstance(desc, str) else ""
    m = _TAG_DESPACHO.match(desc)
    tag_modelo = m.group(1).lower() if m else None
    tag_tipo = m.group(2).strip().lower() if m else None
    if not e_orq and (not m or tag_tipo not in TIPOS):
        return None
    mod = ti.get("model")
    modelo = mod.lower() if isinstance(mod, str) and mod else None
    prompt = ti.get("prompt")
    prompt = prompt if isinstance(prompt, str) else ""
    cwd = d.get("cwd")
    cwd = cwd if isinstance(cwd, str) and cwd else None
    citado = []   # texto dos arquivos citados no prompt; so e lido se o prompt sozinho nao bastar

    def _do_arquivo():
        if not citado:
            try:
                citado.append("\n".join(c for _p, c in arquivos_citados(prompt, cwd)))
            except Exception:
                citado.append("")
        return _sem_acento(citado[0])

    def _brief_tem(chaves):
        if any(k in _sem_acento(prompt) for k in chaves):
            return True
        arq = _do_arquivo()
        return any(k in arq for k in chaves)

    av = []
    if modelo is None:
        av.append("sem model: passe model explicito (haiku, sonnet ou opus) em todo despacho")
    if not m:
        av.append('descricao sem [modelo:tipo]: o registrar --agente e o conferir dependem dela '
                  '(ex.: "[sonnet:front] cartao na lista")')
    elif tag_tipo not in TIPOS:
        av.append('tipo "%s" nao existe. Tipos: %s' % (tag_tipo, ", ".join(TIPOS)))
    if tag_modelo and modelo and tag_modelo not in modelo:
        av.append("a descricao diz %s e o model e %s: acerte um dos dois" % (tag_modelo, modelo))
    escrita = tag_tipo in TIPOS_ESCRITA
    if escrita and tag_tipo != "debug" and papel in ("orq-leitor", "orq-revisor"):
        av.append("%s nao grava arquivo: tarefa de %s vai pra %s" % (
            papel, tag_tipo, "orq-designer" if tag_tipo == "design" else "orq-executor"))
    # executor sem etiqueta valida: o papel ja diz que a tarefa escreve
    if (escrita or (papel == "orq-executor" and tag_tipo not in TIPOS)) and not _brief_tem(("aceite",)):
        av.append("brief sem ACEITE: escreva o comando ou a checagem que voce vai rodar na conferencia")
    efetivo = modelo if modelo is not None else tag_modelo
    valido = tag_tipo in TIPOS
    sessao = d.get("session_id")
    sessao = sessao if isinstance(sessao, str) and sessao else sessao_atual()
    try:
        vivos = agentes_vivos(sessao)
    except Exception:
        vivos = None
    lim = limite_agentes()
    if vivos is not None and len(vivos) >= max(1, lim - FOLGA_AGENTES):
        av.insert(0, "%d agentes vivos nesta sessao e o Claude Code recusa o despacho acima de %d (contam os "
                     "operarios dos mestres): segure este ate uma entrega voltar. Se vier \"Concurrent "
                     "subagent limit\", nao re-tente: espere, ou faca voce o que for pequeno, e registre "
                     "anulado uma vez so" % (len(vivos), lim))
    pn = _sem_acento(prompt)
    dn = _sem_acento(desc)
    if tag_tipo == "design":
        fam = None
        for f in ("haiku", "sonnet", "opus", "fable"):
            if efetivo and f in efetivo:
                fam = f
                break
        if fam in ("haiku", "sonnet"):
            av.append("design em %s: tela que o dono julga pelo olho nao desce de modelo. O chefe desenha "
                      "com a skill de design aberta, ou UM operario opus por tela (orq-designer)" % fam)
        if papel == "orq-executor":
            av.append("orq-executor nao abre skill de design: design vai pra orq-designer (papel nao "
                      "existe na sessao: general-purpose opus com a ordem de ler o agents/orq-designer.md "
                      "do plugin orquestrador)")
        if not _brief_tem(("print", "screenshot", "captura")):
            av.append("brief de design sem prova por print: o ACEITE e o print em desktop e celular, "
                      "visto pelo chefe ao lado da referencia")
        if not _brief_tem(("referencia", "previa", "design.md", "mockup", "figma", "doop", "prototipo")):
            av.append("brief de design sem referencia visual: aponte a previa aprovada, o DESIGN.md (do projeto "
                      "ou de um projeto anterior do dono) ou o print de referencia (caminho do arquivo)")
    if (tag_tipo == "front" and _RE_PARECE_DESIGN.search(dn + " " + pn[:800])
            and not _ja_avisou(sessao, "design:front")):
        av.append("parece design (tela que o dono vai julgar pelo olho) com etiqueta front: se for, o tipo "
                  "e design e a rota e outra (ficha --tipo design); front e ligar dados numa tela com o "
                  "visual ja aprovado")
        _marcar_avisou(sessao, "design:front")
    grande = None
    if efetivo:
        grande = "opus" if "opus" in efetivo else ("fable" if "fable" in efetivo else None)
    quer_f = bool(valido and escrita and grande)
    quer_g = bool(valido and efetivo)
    if quer_f or quer_g:
        if regs is None:
            regs = ler_registro()
        rota = rota_tipo(regs, tag_tipo)
        chave_f = "%s:%s:%s" % (grande, tag_tipo, time.strftime("%Y-%m-%d"))   # 1x por dia, por sessao
        if quer_f and rota["modelo"] in ("haiku", "sonnet") and not _ja_avisou(sessao, chave_f):
            msg = ("%s em execucao: a ficha manda %s brief %d effort %s pra %s. Modelo maior nao compra "
                   "acerto: tarefa menor e brief nivel 3 primeiro. Se foi ordem do usuario ou regra do "
                   "projeto, siga." % (grande, rota["modelo"], rota["brief"], rota["effort"], tag_tipo))
            st = rota.get("stats") if isinstance(rota.get("stats"), dict) else {}
            sg, sr = st.get(grande), st.get(rota["modelo"])
            if (isinstance(sg, dict) and isinstance(sr, dict)
                    and sg.get("n", 0) >= 3 and sr.get("n", 0) >= 3):
                def _linha_st(nome, s):
                    t = "%s %d/%d de primeira" % (nome, s.get("de_primeira", 0), s["n"])
                    tok = s.get("tok_med")
                    if isinstance(tok, (int, float)) and tok > 0:
                        t += ", ~%dk de saida por tarefa" % round(tok / 1000.0)
                    return t
                msg += " No registro: %s; %s." % (_linha_st(grande, sg), _linha_st(rota["modelo"], sr))
            av.append(msg)
            _marcar_avisou(sessao, chave_f)
        ex = rota.get("experimento")
        if (quer_g and rota["modelo"] in ESCADA and rota["modelo"] in efetivo and ex
                and ex["modelo"] in ESCADA
                and ESCADA.index(ex["modelo"]) < ESCADA.index(rota["modelo"])
                and not _ja_avisou(sessao, "exp:%s" % tag_tipo)):
            av.append("experimento aberto em %s: %s brief %d effort %s (feitos %d de %d). Se a proxima "
                      "tarefa do tipo for das mais mecanicas, despache nela e registre com --experimento."
                      % (tag_tipo, ex["modelo"], ex["brief"], ex["effort"], ex["feitos"], ex["meta"]))
            _marcar_avisou(sessao, "exp:%s" % tag_tipo)
    for chave, msg in _avisos_effort(d, ti, sessao, papel, tag_tipo, efetivo):
        if len(av) < 6 and not _ja_avisou(sessao, chave):
            av.append(msg)
            _marcar_avisou(sessao, chave)
    return av[:6]


def _avisos_effort(d, ti, sessao, papel, tag_tipo, efetivo):
    """[(chave, aviso)] sobre o esforco do despacho. A variavel de ambiente vence os outros dois."""
    env = (os.environ.get("CLAUDE_CODE_EFFORT_LEVEL") or "").strip().lower()
    if env in EFFORTS:
        return [("env-effort", "CLAUDE_CODE_EFFORT_LEVEL=%s no ambiente vence o effort de todo operario: o "
                               "esforco da ficha e o do papel nao valem nesta sessao" % env)]
    out = []
    dia = time.strftime("%Y-%m-%d")
    fam = next((f for f in ("haiku", "sonnet", "opus", "fable") if efetivo and f in efetivo), None)
    effort = ti.get("effort")
    if effort in EFFORT_CARO:
        out.append(("ef:%s:%s" % (tag_tipo, dia),
                    "effort %s: acima de high o gasto sobe de 2,5 a 3 vezes por 1 a 3 pontos de acerto. Se "
                    "nao foi ordem do usuario, use %s" % (effort, effort_padrao(tag_tipo, fam) or
                                                          "high ou menos")))
    s = d.get("effort")
    nivel = s.get("level") if isinstance(s, dict) else None
    if (not papel.startswith("orq-") and fam in ("opus", "fable") and effort in (None, "")
            and nivel in EFFORT_CARO):
        out.append(("herda:%s" % dia,
                    "agente generico sem effort herda o %s desta sessao: passe effort %s, ou use um papel "
                    "orq-* (que ja traz o dele)" % (nivel, effort_padrao(tag_tipo, fam))))
    return out


def _despacho(args):
    bruto = getattr(sys.stdin, "buffer", None)
    if bruto is not None:   # bytes: o encoding padrao do Windows quebra em texto com acento
        texto = bruto.read().decode("utf-8", "replace")
    else:
        texto = sys.stdin.read()
    try:
        d = json.loads(texto) if texto.strip() else None
    except ValueError:
        d = None
    av = avaliar_despacho(d)
    if args.hook:
        if av:
            desc = ""
            if isinstance(d, dict) and isinstance(d.get("tool_input"), dict):
                x = d["tool_input"].get("description")
                desc = x if isinstance(x, str) else ""
            cab = 'orquestrador: aviso sobre o despacho "%s" (nao bloqueia; aplique no proximo):' % desc[:60]
            txt = cab + "\n" + "\n".join("- " + a for a in av)
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                     "additionalContext": txt}}))
        return 0
    if av is None:
        print("nao e despacho da skill")
    elif not av:
        print("despacho ok")
    else:
        for a in av:
            print(a)
    return 0


def cmd_despacho(args):
    if args.hook:
        try:
            return _despacho(args)
        except Exception:
            return 0
    return _despacho(args)


def cmd_atualizar(args):
    try:
        comp = completar_registro()
        if comp["completados"] > 0:
            print("completados: %d registros antigos com versao, esforco e custo" % comp["completados"])
    except Exception as e:
        print("aviso: nao consegui completar os registros antigos: %s" % e, file=sys.stderr)
    path = p_ficha()
    if not path:
        print("aviso: ORQ_FICHA nao definida; ficha nao gravada (defina ORQ_FICHA com o caminho "
              "de um arquivo .md)", file=sys.stderr)
        return 0
    regs = ler_registro()
    bloco = gerar_bloco(regs)
    criado = False
    if os.path.exists(path):
        with io.open(path, "r", encoding="utf-8-sig", newline="") as f:
            atual = f.read()
        crlf = "\r\n" in atual
        nl = "\r\n" if crlf else "\n"
        trecho = MARC_INI + "\n" + bloco + "\n" + MARC_FIM
        if crlf:
            trecho = trecho.replace("\n", "\r\n")
        ni, nf = atual.count(MARC_INI), atual.count(MARC_FIM)
        if ni == 0 and nf == 0:
            sep = "" if (atual.endswith("\n") or not atual) else nl
            conteudo = atual + sep + nl + trecho + nl
        elif ni == 1 and nf == 1 and atual.find(MARC_INI) < atual.find(MARC_FIM):
            i = atual.find(MARC_INI)
            j = atual.find(MARC_FIM) + len(MARC_FIM)
            conteudo = atual[:i] + trecho + atual[j:]
        else:
            print("erro: marcadores da nota inconsistentes (%d de inicio, %d de fim, ou fora de "
                  "ordem) em %s; corrija a mao e rode de novo. Nada foi gravado." % (ni, nf, path),
                  file=sys.stderr)
            return 13
    else:
        conteudo = CABECALHO + MARC_INI + "\n" + bloco + "\n" + MARC_FIM + "\n"
        criado = True
    try:
        _gravar_atomico(path, conteudo)
    except OSError as e:
        print("erro: nao consegui gravar a ficha: %s" % e, file=sys.stderr)
        return 13
    print("ficha %s: %s (%d registros)" % ("criada" if criado else "atualizada", path, len(regs)))
    return 0


# ----------------------------------------------------------------------------
# Atualizacao automatica do plugin
# ----------------------------------------------------------------------------
# O Claude Code so liga a atualizacao automatica sozinho nos marketplaces oficiais; num marketplace
# de terceiro ela nasce desligada e quem publica nao consegue ligar por ninguem. Este bloco le a
# configuracao LOCAL (sem rede) pra dizer se quem instalou esta recebendo as versoes novas, avisa
# uma vez por semana (no maximo 3 vezes) e, so quando o usuario aceita, liga.
PLUGIN_NOME = "orquestrador"
AVISO_ATUALIZACAO_DIAS = 7
AVISO_ATUALIZACAO_MAX = 3
ENV_TRAVA_UPDATE = ("DISABLE_UPDATES", "DISABLE_AUTOUPDATER", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC")


def p_config():
    """Pasta de configuracao do Claude Code. ORQ_CLAUDE_DIR existe so pra teste."""
    return (os.environ.get("ORQ_CLAUDE_DIR") or os.environ.get("CLAUDE_CONFIG_DIR")
            or os.path.join(os.path.expanduser("~"), ".claude"))


def p_estado_atualizacao():
    return os.path.join(os.path.dirname(os.path.abspath(p_registro())), "atualizacao.json")


def _agora_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _env_ligada(nome):
    return (os.environ.get(nome) or "").strip().lower() not in ("", "0", "false", "no", "off")


def _json_ou_none(path):
    """Le um JSON de configuracao (aceita BOM). Devolve None se nao existe ou nao e objeto valido."""
    try:
        with io.open(path, "r", encoding="utf-8-sig") as f:
            dados = json.load(f)
    except (OSError, ValueError):
        return None
    return dados if isinstance(dados, dict) else None


def _mesmo_caminho(a, b):
    try:
        return os.path.normcase(os.path.realpath(a)) == os.path.normcase(os.path.realpath(b))
    except (OSError, ValueError):
        return False


def _raiz_plugin(args):
    raiz = getattr(args, "raiz", None)
    if raiz:
        return os.path.abspath(raiz)
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _marketplace_da_instalacao(raiz):
    """Nome do marketplace de onde ESTA copia do plugin foi instalada, ou None (copia solta,
    --plugin-dir, pasta de desenvolvimento): ai nao ha o que atualizar e ninguem e avisado."""
    cfg = p_config()
    inst = _json_ou_none(os.path.join(cfg, "plugins", "installed_plugins.json")) or {}
    plugins = inst.get("plugins")
    if isinstance(plugins, dict):
        for chave, entradas in plugins.items():
            if not isinstance(chave, str) or "@" not in chave or not isinstance(entradas, list):
                continue
            nome, mkt = chave.split("@", 1)
            if nome != PLUGIN_NOME or not mkt:
                continue
            for e in entradas:
                if isinstance(e, dict) and isinstance(e.get("installPath"), str) \
                        and _mesmo_caminho(e["installPath"], raiz):
                    return mkt
    # installed_plugins.json pode estar um passo atras (plugin atualizado no meio da sessao):
    # a pasta <config>/plugins/cache/<marketplace>/<plugin>/<versao> tambem diz de onde veio
    try:
        rel = os.path.relpath(os.path.realpath(raiz), os.path.realpath(os.path.join(cfg, "plugins", "cache")))
    except (OSError, ValueError):
        return None
    partes = rel.replace("\\", "/").split("/")
    if len(partes) == 3 and partes[0] not in ("..", ".", "") and partes[1] == PLUGIN_NOME:
        return partes[0]
    return None


def _arquivos_settings():
    """(rotulo, caminho) do que mais manda pro que menos manda."""
    if os.name == "nt":
        ger = os.path.join(os.environ.get("ProgramFiles") or "C:\\Program Files", "ClaudeCode",
                           "managed-settings.json")
    elif sys.platform == "darwin":
        ger = "/Library/Application Support/ClaudeCode/managed-settings.json"
    else:
        ger = "/etc/claude-code/managed-settings.json"
    cwd = os.getcwd()
    return [("gerenciado", ger),
            ("local do projeto", os.path.join(cwd, ".claude", "settings.local.json")),
            ("do projeto", os.path.join(cwd, ".claude", "settings.json")),
            ("do usuario", os.path.join(p_config(), "settings.json"))]


def _estado_auto_update(mkt):
    """(ligada, origem). Ordem da documentacao do Claude Code: `autoUpdate` na entrada do
    marketplace em `extraKnownMarketplaces` de um arquivo de settings; depois o `autoUpdate` do
    known_marketplaces.json (o que o botao do /plugin grava); depois o padrao (desligada)."""
    for rotulo, caminho in _arquivos_settings():
        dados = _json_ou_none(caminho) or {}
        ekm = dados.get("extraKnownMarketplaces")
        entrada = ekm.get(mkt) if isinstance(ekm, dict) else None
        if isinstance(entrada, dict) and isinstance(entrada.get("autoUpdate"), bool):
            return entrada["autoUpdate"], "settings " + rotulo
    conhecidos = _json_ou_none(os.path.join(p_config(), "plugins", "known_marketplaces.json")) or {}
    entrada = conhecidos.get(mkt)
    if isinstance(entrada, dict) and isinstance(entrada.get("autoUpdate"), bool):
        return entrada["autoUpdate"], "botao do /plugin"
    return False, "padrao"


def _settings_env(nome):
    """Valor de uma variavel no bloco `env` do settings que mais manda, ou None se nenhum declara."""
    for _rotulo, caminho in _arquivos_settings():
        env = (_json_ou_none(caminho) or {}).get("env")
        if isinstance(env, dict) and nome in env:
            return str(env[nome])
    return None


def _var_ligada(nome):
    """Ligada no ambiente do processo ou no `env` de um settings (vale a partir da proxima sessao)."""
    if _env_ligada(nome):
        return True
    v = _settings_env(nome)
    return v is not None and v.strip().lower() not in ("", "0", "false", "no", "off")


def _trava_update():
    """(variavel, quem) que desliga a passada de atualizacao automatica, ou (None, None).
    quem = "sessao" quando e so DISABLE_AUTOUPDATER vindo do ambiente da sessao, sem estar escrito em
    nenhum settings: e o que o app desktop faz em toda sessao (ele atualiza o proprio Claude Code), e
    ai vale oferecer FORCE_AUTOUPDATE_PLUGINS. Nao da pra distinguir do usuario que pos a variavel no
    perfil do shell, e o erro barato e perguntar a ele uma vez, nao deixar o app sem aviso nenhum.
    quem = "usuario" nas travas mais fortes ou declaradas em settings: escolha de alguem, respeitada."""
    if _var_ligada("FORCE_AUTOUPDATE_PLUGINS"):
        return None, None
    for nome in ENV_TRAVA_UPDATE:
        if not _var_ligada(nome):
            continue
        da_sessao = nome == "DISABLE_AUTOUPDATER" and _settings_env(nome) is None
        return nome, ("sessao" if da_sessao else "usuario")
    return None, None


def _ler_estado_atualizacao():
    return _json_ou_none(p_estado_atualizacao()) or {}


def _gravar_estado_atualizacao(estado):
    _gravar_atomico(p_estado_atualizacao(), json.dumps(estado, ensure_ascii=False, indent=1) + "\n")


def _cmd_python():
    """Comando pra colar: sem aspas no interpretador quando o caminho nao tem espaco, porque assim a
    mesma linha roda em sh e em PowerShell (la, linha que comeca com aspas e texto, nao comando)."""
    exe = (sys.executable or "python").replace("\\", "/")
    motor = os.path.abspath(__file__).replace("\\", "/")
    if re.search(r"\s", exe):
        exe = '"%s"' % exe
    return '%s "%s"' % (exe, motor)


def _gravar_settings(caminho, texto):
    """Grava o settings.json no arquivo de verdade (segue link simbolico em vez de troca-lo por um
    arquivo comum) e mantem a permissao que ele tinha."""
    alvo = os.path.realpath(caminho)
    pasta = os.path.dirname(alvo)
    os.makedirs(pasta, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".settings-", suffix=".tmp", dir=pasta)
    try:
        with io.open(fd, "w", encoding="utf-8", newline="") as f:
            f.write(texto)
        if os.path.exists(alvo):
            try:
                shutil.copymode(alvo, tmp)
            except OSError:
                pass
        os.replace(tmp, alvo)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _ligar_auto_update(mkt, forcar):
    """Poe `autoUpdate: true` na entrada do marketplace em settings.json do usuario e, com `forcar`,
    `FORCE_AUTOUPDATE_PLUGINS=1` no bloco `env` (no app desktop a passada de atualizacao so roda
    assim). Nao mexe no resto do arquivo. Devolve (rc, mensagem). Arquivo ilegivel = nao toca."""
    caminho = os.path.join(p_config(), "settings.json")
    texto = None
    if os.path.exists(caminho):
        try:
            with io.open(caminho, "r", encoding="utf-8-sig", newline="") as f:
                texto = f.read()
            dados = json.loads(texto) if texto.strip() else {}
        except (OSError, ValueError) as e:
            return 13, "nao consegui ler %s (%s). Nada foi alterado." % (caminho, e)
        if not isinstance(dados, dict):
            return 13, "%s nao e um objeto JSON. Nada foi alterado." % caminho
    else:
        dados = {}
    ekm = dados.get("extraKnownMarketplaces")
    if ekm is not None and not isinstance(ekm, dict):
        return 13, "`extraKnownMarketplaces` em %s nao e um objeto. Nada foi alterado." % caminho
    entrada = (ekm or {}).get(mkt)
    if entrada is not None and not isinstance(entrada, dict):
        return 13, "a entrada de `%s` em %s nao e um objeto. Nada foi alterado." % (mkt, caminho)
    env = dados.get("env")
    if forcar and env is not None and not isinstance(env, dict):
        return 13, "`env` em %s nao e um objeto. Nada foi alterado." % caminho
    if entrada is None:
        conhecidos = _json_ou_none(os.path.join(p_config(), "plugins", "known_marketplaces.json")) or {}
        fonte = conhecidos.get(mkt).get("source") if isinstance(conhecidos.get(mkt), dict) else None
        if not isinstance(fonte, dict):
            return 13, ("o marketplace `%s` nao esta cadastrado nesta maquina. Ligue pelo /plugin, "
                        "aba Marketplaces." % mkt)
        entrada = {"source": fonte}
    feito = []
    if entrada.get("autoUpdate") is not True:
        if ekm is None:
            ekm = dados["extraKnownMarketplaces"] = {}
        ekm[mkt] = entrada
        entrada["autoUpdate"] = True
        feito.append("`autoUpdate: true` no marketplace `%s`" % mkt)
    if forcar and str((env or {}).get("FORCE_AUTOUPDATE_PLUGINS", "")).strip() != "1":
        if env is None:
            env = dados["env"] = {}
        env["FORCE_AUTOUPDATE_PLUGINS"] = "1"
        feito.append("`FORCE_AUTOUPDATE_PLUGINS=1` em `env` (a sessao roda com DISABLE_AUTOUPDATER=1, como no app "
                     "desktop, e sem isso a atualizacao de plugins nao roda)")
    if not feito:
        return 0, "a atualizacao automatica de `%s` ja estava ligada em %s." % (mkt, caminho)
    recuo, fim = 2, "\n"
    if texto is not None:
        m = re.search(r'^\s*\{\s*\r?\n([ \t]+)"', texto)
        if m:
            recuo = m.group(1) if "\t" in m.group(1) else len(m.group(1))
        fim = "\r\n" if "\r\n" in texto else "\n"
    copia = caminho + ".antes-do-orquestrador"
    try:
        # allow_nan=False: um 1e400 no arquivo viraria `Infinity`, que nao e JSON
        novo = json.dumps(dados, ensure_ascii=False, indent=recuo, allow_nan=False).replace("\n", fim) + fim
        novo.encode("utf-8")
        if texto is not None:
            _gravar_atomico(copia, texto)
        _gravar_settings(caminho, novo)
    except (OSError, ValueError) as e:
        return 13, "nao consegui gravar %s (%s). Nada foi alterado." % (caminho, e)
    msg = "atualizacao automatica ligada em %s: %s." % (caminho, "; ".join(feito))
    if texto is not None:
        msg += " Copia de antes: %s." % copia
    return 0, msg


def cmd_atualizacao(args):
    if args.hook:
        try:
            return _atualizacao(args)
        except Exception:
            return 0
    return _atualizacao(args)


def _atualizacao(args):
    hook = args.hook
    if args.nao_perguntar:
        estado = _ler_estado_atualizacao()
        estado["recusou"] = True
        estado["quando_recusou"] = _agora_iso()
        _gravar_estado_atualizacao(estado)
        print("anotado: o plugin nao volta a perguntar sobre atualizacao automatica.")
        return 0
    mkt = _marketplace_da_instalacao(_raiz_plugin(args))
    if not mkt:
        if not hook:
            print("esta copia do plugin nao veio de um marketplace (pasta solta ou --plugin-dir): "
                  "nao ha atualizacao automatica pra ligar.")
        return 0 if hook else 10
    ligada, origem = _estado_auto_update(mkt)
    trava, quem = _trava_update()
    if args.ligar:
        rc, msg = _ligar_auto_update(mkt, forcar=(quem == "sessao"))
        if rc != 0:
            sys.stderr.write("erro: " + msg + "\n")
            return rc
        print(msg)
        estado = _ler_estado_atualizacao()
        estado["ligou"] = _agora_iso()
        _gravar_estado_atualizacao(estado)
        ligada, origem = _estado_auto_update(mkt)
        trava, quem = _trava_update()
        if not ligada:
            print("atencao: o settings %s desliga a atualizacao deste marketplace e manda mais que o "
                  "do usuario; ela continua desligada." % origem.replace("settings ", ""))
        if trava:
            print("atencao: a variavel %s desliga toda atualizacao automatica nesta maquina; se foi "
                  "voce que definiu e quer so a dos plugins, defina tambem FORCE_AUTOUPDATE_PLUGINS=1."
                  % trava)
        if ligada and not trava:
            print("vale a partir da proxima sessao; a versao nova chega nos primeiros minutos dela.")
        return 0
    if hook:
        if _env_ligada("ORQ_SEM_AVISO_ATUALIZACAO"):
            return 0
        if not ligada and origem != "padrao":
            return 0  # alguem desligou de proposito: nao e o plugin que vai insistir
        if trava and quem != "sessao":
            return 0  # idem: quem desligou as atualizacoes da maquina foi o usuario ou a empresa
        if ligada and not trava:
            return 0  # esta tudo certo
        estado = _ler_estado_atualizacao()
        if estado.get("recusou") or _int0(estado.get("avisos")) >= AVISO_ATUALIZACAO_MAX:
            return 0
        ultimo = _parse_ts(estado.get("ultimo_aviso")) if estado.get("ultimo_aviso") else None
        if ultimo is not None and datetime.now().astimezone() - ultimo < timedelta(days=AVISO_ATUALIZACAO_DIAS):
            return 0
        estado["ultimo_aviso"] = _agora_iso()
        estado["avisos"] = _int0(estado.get("avisos")) + 1
        _gravar_estado_atualizacao(estado)
        cmd = _cmd_python()
        if ligada:
            motivo = ("O marketplace `%s` esta com a atualizacao automatica ligada, mas esta sessao roda "
                      "com DISABLE_AUTOUPDATER=1 (o app desktop faz isso em toda sessao), o que desliga "
                      "tambem a atualizacao de plugins" % mkt)
        elif trava:
            motivo = ("O marketplace `%s` esta com a atualizacao automatica desligada (padrao do Claude "
                      "Code pra marketplace de terceiro) e esta sessao roda com DISABLE_AUTOUPDATER=1 (o app "
                      "desktop faz isso em toda sessao), o que desliga tambem a atualizacao de plugins" % mkt)
        else:
            motivo = ("O marketplace `%s` esta com a atualizacao automatica desligada (padrao do Claude "
                      "Code pra marketplace de terceiro)" % mkt)
        muda = "`autoUpdate: true` na entrada do marketplace"
        if trava:
            muda += " e `FORCE_AUTOUPDATE_PLUGINS=1` no bloco `env`"
        print("orquestrador: este plugin nao esta recebendo atualizacoes sozinho. %s; correcoes novas nao "
              "chegam. Na primeira resposta, diga isso ao usuario em 1 linha e pergunte se ele quer "
              "ligar. Se sim, rode: %s atualizacao --ligar (poe %s no settings.json do usuario e guarda "
              "copia do arquivo). Se nao, rode: %s atualizacao --nao-perguntar. Nao ligue sem a resposta "
              "dele." % (motivo, cmd, muda, cmd))
        return 0
    dados = {"marketplace": mkt, "ligada": ligada, "origem": origem, "travada_por": trava,
             "trava_de": quem}
    if args.json:
        print(json.dumps(dados, ensure_ascii=False))
    else:
        print("marketplace: %s" % mkt)
        print("atualizacao automatica: %s (%s)" % ("LIGADA" if ligada else "DESLIGADA", origem))
        if trava:
            print("mas nao roda: a variavel %s desliga a atualizacao em segundo plano (%s)"
                  % (trava, "vem do ambiente da sessao, como no app desktop" if quem == "sessao" else "escolha desta maquina"))
        if not ligada or quem == "sessao":
            print("ligar: %s atualizacao --ligar" % _cmd_python())
    return 0 if ligada and not trava else 3


# ----------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------
class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        sys.stderr.write("erro: %s\n" % message)
        sys.exit(13)


def montar_parser():
    ap = Parser(prog="operarios.py", description="Motor da skill orquestrador.")
    sub = ap.add_subparsers(dest="cmd", parser_class=Parser)
    sub.required = True

    s = sub.add_parser("status", help="canario e caminhos")
    s.set_defaults(fn=cmd_status)

    r = sub.add_parser(
        "registrar", help="grava o resultado de um operario",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="classes de erro (--erro \"classe: detalhe\"):\n" + "\n".join(
            "  %s: %s" % (c, v[0]) for c, v in CLASSES_ERRO.items()))
    r.add_argument("--tipo", choices=TIPOS)
    r.add_argument("--modelo", choices=MODELOS)
    r.add_argument("--resultado", required=True, choices=RESULTADOS,
                   help="anulado = nao rodou ou foi barrada (fica no registro, fora das "
                        "estatisticas)")
    r.add_argument("--frente", help="frente da obra (ate %d chars)" % MAX_FRENTE)
    r.add_argument("--rodadas", required=True, type=int)
    r.add_argument("--brief", required=True, type=int)
    r.add_argument("--effort", choices=EFFORTS)
    r.add_argument("--erro", action="append",
                   help='repetivel; a classe e obrigatoria: "classe: detalhe" (classes abaixo)')
    r.add_argument("--licao")
    r.add_argument("--projeto")
    r.add_argument("--tarefa")
    r.add_argument("--experimento", action="store_true")
    r.add_argument("--achados", type=int, help="revisao: quantos achados o revisor trouxe")
    r.add_argument("--confirmados", type=int,
                   help="revisao: quantos o chefe confirmou reproduzindo ou lendo o codigo")
    r.add_argument("--tokens", type=int)
    r.add_argument("--agente", help="descricao do subagente (igual ou prefixo); deduz tipo, "
                                    "modelo real e tokens do transcript")
    r.set_defaults(fn=cmd_registrar)

    rc = sub.add_parser("reclassificar", help="conserta a classe dos erros ou o tipo de um registro "
                                              "ja gravado")
    g = rc.add_mutually_exclusive_group(required=True)
    g.add_argument("--listar", action="store_true", help="lista registros com erro de classe outro")
    g.add_argument("--id", help="id do registro a corrigir")
    rc.add_argument("--classe", action="append", choices=_NOMES_CLASSE,
                    help="repetivel; uma por erro do registro, na ordem")
    rc.add_argument("--tipo", choices=TIPOS,
                    help="com --id: troca o tipo do registro (ex.: front antigo que era design); "
                         "o tipo anterior fica em tipo_antes")
    rc.set_defaults(fn=cmd_reclassificar)

    rp = sub.add_parser("reprovar", help="marca que uma entrega ja registrada foi reprovada depois "
                                         "(dono viu e nao aprovou)")
    rp.add_argument("--id", help="id do registro")
    rp.add_argument("--agente", help="descricao do despacho (campo tarefa); vale o mais recente")
    rp.add_argument("--erro", action="append",
                    help='"classe: detalhe", repetivel; ao menos um')
    rp.set_defaults(fn=cmd_reprovar)

    f = sub.add_parser("ficha", help="rota recomendada por tipo (fable e aceito no registro e "
                                     "aparece nas stats, mas nao entra na rota)")
    f.add_argument("--tipo", choices=TIPOS)
    f.add_argument("--json", action="store_true")
    f.add_argument("--projeto", help="licoes deste projeto primeiro (padrao: deduzido da pasta atual)")
    f.set_defaults(fn=cmd_ficha)

    c = sub.add_parser("conferir", help="confere qual modelo cada subagente rodou")
    c.add_argument("--desde", default="12h", help="Nh ou Nd (padrao 12h)")
    c.add_argument("--json", action="store_true")
    c.add_argument("--todas", action="store_true", help="todas as sessoes (padrao: sessao atual)")
    c.add_argument("--sessao", help="id de uma sessao especifica")
    c.set_defaults(fn=cmd_conferir)

    t = sub.add_parser("retomar", help="diz quais operarios a sessao despachou e quais faltam registrar")
    t.add_argument("--sessao", help="id da sessao (padrao: sessao atual)")
    t.add_argument("--desde", default="7d", help="Nh ou Nd (padrao 7d)")
    t.add_argument("--json", action="store_true")
    t.add_argument("--hook", action="store_true", help="modo silencioso para hook de sessao")
    t.set_defaults(fn=cmd_retomar)

    t = sub.add_parser("vivos", help="quantos agentes da sessao ainda estao rodando (o Claude Code "
                                     "recusa despacho acima do limite)")
    t.add_argument("--sessao", help="id da sessao (padrao: sessao atual)")
    t.add_argument("--json", action="store_true")
    t.set_defaults(fn=cmd_vivos)

    t = sub.add_parser("despacho", help="avalia o despacho de um operario (JSON do hook PreToolUse em stdin)")
    t.add_argument("--hook", action="store_true", help="saida JSON para hook; nunca falha")
    t.set_defaults(fn=cmd_despacho)

    u = sub.add_parser("resumo", help="1 linha com os registros da janela")
    u.add_argument("--desde", default="12h", help="Nh ou Nd (padrao 12h)")
    u.add_argument("--todas", action="store_true", help="todas as sessoes (padrao: sessao atual)")
    u.add_argument("--por-frente", action="store_true", help="1 linha por frente")
    u.set_defaults(fn=cmd_resumo)

    cp = sub.add_parser("completar", help="preenche versao do modelo, esforco e custo nos registros antigos, lendo o transcript que ainda existe")
    cp.add_argument("--json", action="store_true")
    cp.set_defaults(fn=cmd_completar)

    a = sub.add_parser("atualizar", help="grava a nota da ficha")
    a.set_defaults(fn=cmd_atualizar)

    z = sub.add_parser("atualizacao", help="diz se o plugin recebe versoes novas sozinho; --ligar liga",
                       description="Sem opcao: mostra o estado (sai 0 ligada, 3 desligada, 10 copia "
                                   "que nao veio de marketplace). So le arquivos locais, sem rede.")
    zx = z.add_mutually_exclusive_group()
    zx.add_argument("--ligar", action="store_true",
                   help="poe autoUpdate: true na entrada do marketplace no settings.json do usuario")
    zx.add_argument("--nao-perguntar", action="store_true", help="o aviso de inicio de sessao nao volta")
    z.add_argument("--json", action="store_true")
    zx.add_argument("--hook", action="store_true", help="modo silencioso para hook de sessao")
    z.add_argument("--raiz", help=argparse.SUPPRESS)
    z.set_defaults(fn=cmd_atualizacao)
    return ap


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
        sys.stderr.reconfigure(encoding="utf-8", errors="backslashreplace")
    except Exception:
        pass
    args = montar_parser().parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
