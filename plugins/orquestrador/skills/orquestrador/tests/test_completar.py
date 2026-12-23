# -*- coding: utf-8 -*-
import io, json, os, sys, time, unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from test_operarios import Base, operarios  # noqa: E402
import argparse  # noqa: E402
from datetime import datetime, timedelta  # noqa: E402

USO = {"input_tokens": 1000, "output_tokens": 500, "cache_read_input_tokens": 0,
       "cache_creation_input_tokens": 0}
CHAVES = {"com_agente", "completados", "ja_completos", "sem_transcript", "em_andamento"}


class TestCompletar(Base):
    SESSAO = "sessao-1"
    AGENTE = "agent-abc"

    def transcript(self, parado_s=3600, respostas=1, finished=None, effort="xhigh"):
        """Cria meta e jsonl do agente; parado_s = segundos desde a ultima mexida no jsonl."""
        pasta = os.path.join(self.projects, "proj", self.SESSAO, "subagents")
        os.makedirs(pasta, exist_ok=True)
        meta = {"description": "tarefa", "model": "claude-opus-5-6"}
        if finished is not None:
            meta["finished"] = finished
        mp = os.path.join(pasta, self.AGENTE + ".meta.json")
        jp = os.path.join(pasta, self.AGENTE + ".jsonl")
        with io.open(mp, "w", encoding="utf-8") as f:
            f.write(json.dumps(meta, ensure_ascii=False))
        with io.open(jp, "w", encoding="utf-8", newline="") as f:
            for k in range(respostas):
                linha = {"type": "assistant", "effort": effort,
                         "message": {"id": "m%d" % k, "model": "claude-opus-5-6",
                                     "usage": dict(USO), "content": []}}
                f.write(json.dumps(linha, ensure_ascii=False) + "\n")
        t = time.time() - parado_s
        os.utime(jp, (t, t))
        return jp

    def linha(self, id_, extra=None, sessao=None, agente=None):
        ts = (datetime.now().astimezone() - timedelta(hours=2)).isoformat(timespec="seconds")
        d = {"id": id_, "ts": ts, "tipo": "busca", "modelo": "haiku", "resultado": "de_primeira",
             "rodadas": 0, "brief": 2, "agente": agente or self.AGENTE,
             "sessao": sessao or self.SESSAO}
        d.update(extra or {})
        return json.dumps(d, ensure_ascii=False)

    def escreve(self, texto):
        os.makedirs(os.path.dirname(self.registro), exist_ok=True)
        with io.open(self.registro, "w", encoding="utf-8", newline="") as f:
            f.write(texto)

    def bytes_reg(self, path=None):
        with open(path or self.registro, "rb") as f:
            return f.read()

    def comp(self, agora=None):
        with mock.patch.dict(os.environ, self.env):
            return operarios.completar_registro(agora)

    def test_completa_registro_antigo(self):
        self.transcript(parado_s=3600)
        outro = self.linha("o1", {"agente": "agent-outro", "sessao": "sessao-x"})
        raw = self.linha("a1") + "\n" + outro + "\n"
        self.escreve(raw)
        r = self.comp()
        self.assertEqual(r["completados"], 1)
        linhas = self.le(self.registro).split("\n")
        d = json.loads(linhas[0])
        self.assertEqual(d["versao"], "claude-opus-5-6")
        self.assertEqual(d["effort"], "xhigh")
        self.assertAlmostEqual(d["custo_usd"], 0.014, places=4)
        self.assertEqual(linhas[1], outro)
        self.assertEqual(self.bytes_reg(self.registro + ".antes-de-completar"), raw.encode("utf-8"))

    def test_ja_completo_nao_mexe(self):
        self.transcript(parado_s=3 * 3600)
        self.escreve(self.linha("a1", {"versao": "claude-opus-5-6", "effort": "xhigh",
                                       "custo_usd": 0.014}) + "\n")
        antes = self.bytes_reg()
        r = self.comp()
        self.assertEqual(r["ja_completos"], 1)
        self.assertEqual(self.bytes_reg(), antes)
        self.assertFalse(os.path.exists(self.registro + ".antes-de-completar"))

    def test_transcript_quente_sem_finished_em_andamento(self):
        self.transcript(parado_s=0)
        self.escreve(self.linha("a1") + "\n")
        antes = self.bytes_reg()
        r = self.comp()
        self.assertEqual(r["em_andamento"], 1)
        self.assertEqual(self.bytes_reg(), antes)

    def test_transcript_quente_com_finished_completa(self):
        self.transcript(parado_s=0, finished=True)
        self.escreve(self.linha("a1") + "\n")
        r = self.comp()
        self.assertEqual(r["completados"], 1)
        self.assertEqual(json.loads(self.le(self.registro).strip())["versao"], "claude-opus-5-6")

    def test_sem_transcript(self):
        self.escreve(self.linha("a1", {"agente": "agent-nao-existe"}) + "\n")
        antes = self.bytes_reg()
        r = self.comp()
        self.assertEqual(r["sem_transcript"], 1)
        self.assertEqual(self.bytes_reg(), antes)

    def test_custo_cresce_com_transcript_corrigido(self):
        self.transcript(parado_s=3600, respostas=2)
        self.escreve(self.linha("a1", {"versao": "claude-opus-5-6", "effort": "xhigh",
                                       "custo_usd": 0.014}) + "\n")
        self.comp()
        d = json.loads(self.le(self.registro).strip())
        self.assertAlmostEqual(d["custo_usd"], 0.028, places=4)
        self.assertEqual(d["versao"], "claude-opus-5-6")

    def test_custo_maior_gravado_nao_diminui(self):
        self.transcript(parado_s=3600)
        self.escreve(self.linha("a1", {"versao": "claude-opus-5-6", "effort": "xhigh",
                                       "custo_usd": 5.0}) + "\n")
        antes = self.bytes_reg()
        self.comp()
        self.assertEqual(self.bytes_reg(), antes)

    def test_effort_pedido_vira_real(self):
        self.transcript(parado_s=3600, effort="xhigh")
        self.escreve(self.linha("a1", {"effort": "high"}) + "\n")
        self.comp()
        d = json.loads(self.le(self.registro).strip())
        self.assertEqual(d["effort"], "xhigh")
        self.assertEqual(d["effort_pedido"], "high")
        self.assertEqual(d["versao"], "claude-opus-5-6")

    def test_linhas_preservadas_crlf(self):
        self.transcript(parado_s=3600)
        inv = "isto nao e json"
        alvo = self.linha("a1")
        outro = self.linha("o1", {"agente": "agent-x", "sessao": "sessao-x"})
        ultimo = self.linha("o2", {"agente": "agent-y", "sessao": "sessao-x"})
        self.escreve(inv + "\r\n" + alvo + "\r\n" + outro + "\r\n" + ultimo)
        self.comp()
        pedacos = self.le(self.registro).split("\n")
        self.assertEqual(len(pedacos), 4)
        self.assertEqual(pedacos[0], inv + "\r")
        self.assertTrue(pedacos[1].endswith("\r"))
        self.assertEqual(json.loads(pedacos[1].rstrip("\r"))["versao"], "claude-opus-5-6")
        self.assertEqual(pedacos[2], outro + "\r")
        self.assertEqual(pedacos[3], ultimo)

    def test_rodar_duas_vezes(self):
        self.transcript(parado_s=3600)
        self.escreve(self.linha("a1") + "\n")
        r1 = self.comp()
        depois1 = self.bytes_reg()
        r2 = self.comp()
        self.assertEqual(r1["completados"], 1)
        self.assertEqual(r2["completados"], 0)
        self.assertEqual(self.bytes_reg(), depois1)

    def test_outro_processo_grava_no_meio(self):
        self.transcript(parado_s=3600)
        self.escreve(self.linha("a1") + "\n")
        nova = self.linha("nova", {"agente": "agent-novo", "sessao": "sessao-y"})

        def medir(jsonl, desde=None, ate=None):
            with io.open(self.registro, "a", encoding="utf-8", newline="") as f:
                f.write(nova + "\n")
            return {"custo_usd": 0.014}

        with mock.patch.object(operarios, "medir_transcript", side_effect=medir):
            r = self.comp()
        self.assertEqual(r["completados"], 1)
        got = self.le(self.registro)
        self.assertIn(nova + "\n", got)
        alvo = [json.loads(x) for x in got.split("\n") if '"a1"' in x][0]
        self.assertAlmostEqual(alvo["custo_usd"], 0.014, places=4)

    def test_atualizar_completa_e_grava_ficha(self):
        self.transcript(parado_s=3600)
        self.escreve(self.linha("a1") + "\n")
        p = self.run_op("atualizar")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("completados: 1", p.stdout)
        self.assertTrue(os.path.exists(self.ficha))

    def test_atualizar_sem_ficha_tambem_completa(self):
        self.transcript(parado_s=3600)
        self.escreve(self.linha("a1") + "\n")
        self.env.pop("ORQ_FICHA", None)
        p = self.run_op("atualizar")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("completados: 1", p.stdout)
        self.assertIn("ORQ_FICHA nao definida", p.stderr)

    def test_atualizar_mesmo_com_falha(self):
        self.escreve(self.linha("a1") + "\n")
        with mock.patch.dict(os.environ, self.env), \
                mock.patch.object(operarios, "completar_registro", side_effect=RuntimeError("boom")):
            rc = operarios.cmd_atualizar(argparse.Namespace())
        self.assertEqual(rc, 0)
        self.assertTrue(os.path.exists(self.ficha))

    def test_completar_json(self):
        self.transcript(parado_s=3600)
        self.escreve(self.linha("a1") + "\n")
        p = self.run_op("completar", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        d = json.loads(p.stdout)
        self.assertEqual(set(d), CHAVES)
        self.assertEqual(d["completados"], 1)


if __name__ == "__main__":
    unittest.main()
