# -*- coding: utf-8 -*-
"""Aviso de despacho: esforco (effort), brief em arquivo, limite de agentes e coluna effort do conferir."""
import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_operarios as base  # noqa: E402
from test_operarios import operarios  # noqa: E402


class Desp(base.Base):
    bruto = base.TestDespacho.bruto
    ctx = base.TestDespacho.ctx

    def setUp(self):
        base.Base.setUp(self)
        self.env.pop("CLAUDE_CODE_EFFORT_LEVEL", None)
        self.env.pop("CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS", None)
        self.env.pop("ORQ_SEM_AVISO_DESPACHO", None)

    def desp(self, desc, st="orq-executor", model="sonnet", prompt="OBJETIVO: x ACEITE: npm test",
             effort=None, sessao=None, sid="s1", cwd=None, env_extra=None):
        ti = {"description": desc, "prompt": prompt, "subagent_type": st}
        if model is not None:
            ti["model"] = model
        if effort is not None:
            ti["effort"] = effort
        d = {"hook_event_name": "PreToolUse", "tool_name": "Agent", "tool_input": ti, "session_id": sid}
        if sessao is not None:
            d["effort"] = sessao
        if cwd is not None:
            d["cwd"] = cwd
        return self.ctx(self.bruto(json.dumps(d), env_extra=env_extra))

    def arquivo(self, texto, nome="BRIEF.md"):
        p = os.path.join(self.tmp, nome)
        with io.open(p, "w", encoding="utf-8") as f:
            f.write(texto)
        return p


class TestEffort(Desp):
    BOM = "ACEITE: print em desktop e celular ao lado da previa aprovada"

    def test_effort_caro_uma_vez(self):
        kw = dict(st="orq-designer", model="opus", prompt=self.BOM, effort="xhigh")
        c = self.desp("[opus:design] tela", **kw)
        self.assertIn("effort xhigh: acima de high", c)
        self.assertTrue(c.endswith("use high"), c)
        self.assertNotIn("acima de high", self.desp("[opus:design] tela", **kw))

    def test_effort_max_sonnet(self):
        self.assertTrue(self.desp("[sonnet:front] x", effort="max").endswith("use medium"))

    def test_effort_high_calado(self):
        self.assertEqual(self.desp("[sonnet:front] x", effort="high"), "")

    def test_herda_da_sessao(self):
        c = self.desp("[opus:revisao] diff", st="general-purpose", model="opus", sessao={"level": "max"})
        self.assertIn("herda o max desta sessao: passe effort high", c)

    def test_papel_orq_e_sonnet_nao_herdam(self):
        self.assertEqual(self.desp("[opus:revisao] diff", st="orq-revisor", model="opus",
                                   sessao={"level": "max"}), "")
        self.assertEqual(self.desp("[opus:revisao] diff", st="general-purpose", model="sonnet",
                                   sessao={"level": "max"}).count("herda"), 0)

    def test_sem_etiqueta_calado(self):
        self.assertEqual(self.desp("Pesquisar", st="general-purpose", model="opus", prompt="x",
                                   sessao={"level": "max"}), "")

    def test_variavel_vence(self):
        kw = dict(st="general-purpose", model="opus", sessao={"level": "max"},
                  env_extra={"CLAUDE_CODE_EFFORT_LEVEL": " XHIGH "})
        c = self.desp("[opus:revisao] diff", effort="max", **kw)
        self.assertIn("CLAUDE_CODE_EFFORT_LEVEL=xhigh no ambiente vence", c)
        self.assertEqual(c.count("\n- "), 1)
        self.assertEqual(self.desp("[opus:revisao] diff", effort="max", **kw), "")
        self.assertEqual(self.desp("[opus:revisao] diff", **kw), "")

    def test_variavel_vazia_ou_auto(self):
        for v in ("", "auto"):
            self.assertEqual(self.desp("[sonnet:front] x", env_extra={"CLAUDE_CODE_EFFORT_LEVEL": v}), "", v)

    def test_entradas_tortas(self):
        for s in ("max", [1], {"level": 5}, {"level": ["max"]}):
            self.assertEqual(self.desp("[opus:revisao] diff", st="general-purpose", model="opus", sessao=s), "")
        d = {"tool_name": "Agent", "effort": None, "tool_input": {
            "description": "[sonnet:front] x", "prompt": "ACEITE: x", "model": "sonnet",
            "subagent_type": "orq-executor", "effort": 5}}
        self.assertEqual(self.bruto(json.dumps(d)).stdout.strip(), "")
        d["tool_input"]["effort"] = ["max"]
        self.assertEqual(self.bruto(json.dumps(d)).stdout.strip(), "")

    def test_corte_de_seis_nao_marca(self):
        # sem model, etiqueta diverge nao se aplica sem model: enche com design + vivos
        base.TestVivos.meta(self, "fim", finished=True)
        for i in range(2):
            base.TestVivos.meta(self, "v%d" % i)
        cheio = self.desp("[sonnet:design] tela", st="orq-executor", model=None, prompt="x", effort="xhigh",
                          env_extra={"CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS": "2"})
        self.assertEqual(cheio.count("\n- "), 6, cheio)
        self.assertNotIn("acima de high", cheio)
        limpo = self.desp("[sonnet:design] tela", st="orq-designer", model="opus", prompt=self.BOM,
                          effort="xhigh")
        self.assertIn("effort xhigh: acima de high", limpo)


class TestBriefEmArquivo(Desp):
    D = "[sonnet:edicao-logica] regra"

    def test_aceite_no_arquivo(self):
        p = self.arquivo("ACEITE: npm test")
        self.assertEqual(self.desp(self.D, prompt="Leia %s e execute" % p), "")

    def test_arquivo_sem_aceite_ou_inexistente(self):
        p = self.arquivo("OBJETIVO: x")
        for alvo in (p, os.path.join(self.tmp, "NAOHA.md")):
            self.assertIn("brief sem ACEITE", self.desp(self.D, prompt="Leia %s e execute" % alvo))

    def test_relativo_com_cwd(self):
        self.arquivo("ACEITE: npm test")
        self.assertEqual(self.desp(self.D, prompt="Leia BRIEF.md e execute", cwd=self.tmp), "")

    def test_design_no_arquivo(self):
        p = self.arquivo("ACEITE: print ao lado da refer" + chr(234) + "ncia")
        c = self.desp("[opus:design] inicio", st="orq-designer", model="opus", prompt="Leia %s" % p)
        self.assertEqual(c, "")

    def test_prompt_completo_nao_abre_arquivo(self):
        d = {"tool_name": "Agent", "session_id": "s1", "tool_input": {
            "description": "[opus:design] inicio", "subagent_type": "orq-designer", "model": "opus",
            "prompt": "Leia BRIEF.md. ACEITE: print ao lado da referencia"}}
        with mock.patch.dict(os.environ, {"ORQ_REGISTRO": self.registro, "ORQ_PROJECTS": self.projects}), \
                mock.patch.object(operarios, "arquivos_citados") as ler:
            self.assertIsNotNone(operarios.avaliar_despacho(d, regs=[]))
        ler.assert_not_called()


class TestLimite(Desp):
    meta = base.TestVivos.meta
    vivos = base.TestVivos.vivos

    def test_workflow_nao_conta(self):
        self.meta("fim", finished=True)
        self.meta("w1", sub=os.path.join("workflows", "wf_1"), tipo="workflow-subagent")
        self.assertEqual(self.vivos()[1]["vivos"], 0)

    def test_limite_64(self):
        self.meta("fim", finished=True)
        for i in range(61):
            self.meta("v%d" % i)
        self.assertEqual(self.desp("[sonnet:front] x"), "")
        self.meta("v61")
        c = self.desp("[sonnet:front] x")
        self.assertIn("62 agentes vivos", c)
        self.assertIn("acima de 64", c)


class TestConferirEffort(base.Base):
    def test_coluna_e_total(self):
        sub = os.path.join(self.projects, "proj", "sess1", "subagents")
        os.makedirs(sub)
        for nome, ef in (("a1", "xhigh"), ("a2", "medium")):
            with io.open(os.path.join(sub, "agent-%s.meta.json" % nome), "w", encoding="utf-8") as f:
                json.dump({"description": "[haiku:busca] " + nome, "model": "haiku"}, f)
            with io.open(os.path.join(sub, "agent-%s.jsonl" % nome), "w", encoding="utf-8") as f:
                f.write(json.dumps({"type": "assistant", "effort": ef, "message": {
                    "model": "claude-haiku-5-5", "usage": {"output_tokens": 10}}}) + "\n")
        p = self.run_op("conferir", "--desde", "1h", "--todas")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        linhas = p.stdout.splitlines()
        self.assertEqual(linhas[0].split()[:5], ["status", "pedido", "tipo", "effort", "reais"])
        self.assertEqual(linhas[1].split()[3], "xhigh")
        self.assertEqual(linhas[2].split()[3], "medium")
        self.assertIn(", 1 em xhigh/max", linhas[-1])


if __name__ == "__main__":
    unittest.main()
