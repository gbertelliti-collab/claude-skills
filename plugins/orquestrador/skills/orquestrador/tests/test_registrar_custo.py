# -*- coding: utf-8 -*-
import io, json, os, sys, unittest
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from test_operarios import Base, operarios  # noqa: E402

USO = {"input_tokens": 1000, "output_tokens": 500, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}


class TestRegistrarCusto(Base):
    def setUp(self):
        super().setUp()
        self.env["CLAUDE_CODE_SESSION_ID"] = "sess1"

    def agente(self, nome, desc, modelo="claude-opus-5-6", alias="opus", n=2, effort=None,
               meta_effort=None, prompt="Faca a tarefa", correcao=False):
        """Agente em sess1: n respostas (1 por id), effort opcional no transcript e no meta.
        correcao=True acrescenta uma mensagem nova (correcao) e mais 1 resposta."""
        sub = os.path.join(self.projects, "proj", "sess1", "subagents")
        os.makedirs(sub, exist_ok=True)
        meta = {"description": desc, "model": alias}
        if meta_effort:
            meta["effort"] = meta_effort
        with io.open(os.path.join(sub, "agent-%s.meta.json" % nome), "w", encoding="utf-8") as f:
            json.dump(meta, f)
        with io.open(os.path.join(sub, "agent-%s.jsonl" % nome), "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "user", "message": {"role": "user", "content": prompt}}) + "\n")
            for i in range(n):
                d = {"type": "assistant", "message": {"id": "m%d" % i, "model": modelo,
                                                      "usage": dict(USO), "content": []}}
                if effort:
                    d["effort"] = effort
                f.write(json.dumps(d) + "\n")
            if correcao:
                f.write(json.dumps({"type": "user", "message": {"role": "user", "content": "corrija"}}) + "\n")
                d = {"type": "assistant", "message": {"id": "mc", "model": modelo,
                                                      "usage": dict(USO), "content": []}}
                if effort:
                    d["effort"] = effort
                f.write(json.dumps(d) + "\n")
        return os.path.join(sub, "agent-%s.meta.json" % nome)

    def registra(self, desc, *extra, resultado="de_primeira", rodadas=0):
        a = ["registrar", "--agente", desc, "--resultado", resultado, "--rodadas", str(rodadas),
             "--brief", "2"] + list(extra)
        return self.run_op(*a)

    def ultimo(self):
        with io.open(self.registro, encoding="utf-8") as f:
            return json.loads(f.read().strip().splitlines()[-1])

    def arquivo_brief(self, conteudo):
        p = os.path.join(self.tmp, "brief-teste.md")
        with io.open(p, "w", encoding="utf-8", newline="") as f:
            f.write(conteudo)
        return p

    def exemplo(self):
        with mock.patch.dict(os.environ, self.env):
            with io.open(operarios.p_exemplo("edicao-mecanica", "opus"), encoding="utf-8") as f:
                return f.read()

    def test_achar_agente_pela_descricao(self):
        self.agente("a1", "[opus:edicao-mecanica] tarefa alfa")
        self.agente("a2", "[opus:edicao-mecanica] tarefa beta")
        self.agente("a3", "[sonnet:leitura] tarefa gama")
        with mock.patch.dict(os.environ, self.env), \
                mock.patch.object(operarios, "analisar_agente", wraps=operarios.analisar_agente) as an:
            info, erro = operarios._achar_agente("[opus:edicao-mecanica] tarefa beta")
        self.assertIsNone(erro)
        self.assertEqual(info["descricao"], "[opus:edicao-mecanica] tarefa beta")
        self.assertEqual(an.call_count, 1)

    def test_prefixo_ambiguo_nao_grava(self):
        self.agente("b1", "[opus:edicao-mecanica] ajustar login")
        self.agente("b2", "[opus:edicao-mecanica] ajustar login e senha")
        p = self.registra("[opus:edicao-mecanica] ajustar")
        self.assertEqual(p.returncode, 13)
        self.assertIn("mais de um agente casa", p.stderr)
        self.assertFalse(os.path.exists(self.registro))

    def test_opus_xhigh_grava_versao_effort_e_custo(self):
        self.agente("c1", "[opus:edicao-mecanica] tarefa xhigh", effort="xhigh", n=2)
        p = self.registra("[opus:edicao-mecanica] tarefa xhigh")
        self.assertEqual(p.returncode, 0, p.stderr)
        r = self.ultimo()
        self.assertEqual(r["versao"], "claude-opus-5-6")
        self.assertEqual(r["effort"], "xhigh")
        self.assertAlmostEqual(r["custo_usd"], 0.028, places=4)
        self.assertIn("AVISO: rodou em effort xhigh (US$ 0,03)", p.stderr)
        self.assertIn("padrao de", p.stderr)

    def test_effort_pedido_diferente_do_real(self):
        self.agente("d1", "[opus:edicao-mecanica] tarefa pedido", effort="xhigh", n=2)
        p = self.registra("[opus:edicao-mecanica] tarefa pedido", "--effort", "high")
        self.assertEqual(p.returncode, 0, p.stderr)
        r = self.ultimo()
        self.assertEqual(r["effort"], "xhigh")
        self.assertEqual(r["effort_pedido"], "high")
        self.assertIn("effort pedido high, rodou xhigh", p.stderr)

    def test_meta_medium_transcript_max(self):
        self.agente("e1", "[opus:edicao-mecanica] tarefa meta", meta_effort="medium", effort="max", n=2)
        p = self.registra("[opus:edicao-mecanica] tarefa meta")
        self.assertEqual(p.returncode, 0, p.stderr)
        r = self.ultimo()
        self.assertEqual(r["effort_pedido"], "medium")
        self.assertEqual(r["effort"], "max")

    def test_transcript_sem_effort_usa_o_parametro(self):
        self.agente("f1", "[opus:edicao-mecanica] tarefa sem effort", n=2)
        p = self.registra("[opus:edicao-mecanica] tarefa sem effort", "--effort", "high")
        self.assertEqual(p.returncode, 0, p.stderr)
        r = self.ultimo()
        self.assertEqual(r["effort"], "high")
        self.assertNotIn("effort_pedido", r)
        self.assertNotIn("rodou em effort", p.stderr)

    def test_pedido_igual_ao_real_nao_avisa(self):
        self.agente("g1", "[opus:edicao-mecanica] tarefa igual", meta_effort="medium", effort="medium", n=2)
        p = self.registra("[opus:edicao-mecanica] tarefa igual")
        self.assertEqual(p.returncode, 0, p.stderr)
        r = self.ultimo()
        self.assertEqual(r["effort"], "medium")
        self.assertNotIn("effort_pedido", r)
        self.assertNotIn("rodou em effort", p.stderr)
        self.assertNotIn("effort pedido", p.stderr)

    def test_sem_agente_nao_grava_versao_nem_custo(self):
        self.reg("edicao-mecanica", "sonnet", "de_primeira")
        r = self.ultimo()
        self.assertNotIn("versao", r)
        self.assertNotIn("custo_usd", r)

    def test_exemplo_inclui_arquivo_com_aceite(self):
        arq = self.arquivo_brief("OBJETIVO: x\nACEITE: npm test\n")
        self.agente("h1", "[opus:edicao-mecanica] tarefa brief", prompt="Leia %s e faca" % arq)
        p = self.registra("[opus:edicao-mecanica] tarefa brief")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("ACEITE: npm test", self.exemplo())

    def test_exemplo_nao_duplica_quando_prompt_ja_tem_aceite(self):
        arq = self.arquivo_brief("OBJETIVO: x\nACEITE: npm test\n")
        self.agente("h2", "[opus:edicao-mecanica] tarefa aceite no prompt",
                    prompt="Leia %s e faca. ACEITE: npm test" % arq)
        p = self.registra("[opus:edicao-mecanica] tarefa aceite no prompt")
        self.assertEqual(p.returncode, 0, p.stderr)
        ex = self.exemplo()
        self.assertIn("ACEITE", ex)
        self.assertNotIn("OBJETIVO: x", ex)

    def test_segredo_do_arquivo_nao_vai_pro_exemplo(self):
        segredo = "ghp_" + "AbCdEf0123456789XyZw"
        arq = self.arquivo_brief("OBJETIVO: x\nACEITE: npm test\nToken: %s\n" % segredo)
        self.agente("h3", "[opus:edicao-mecanica] tarefa segredo", prompt="Leia %s e faca" % arq)
        p = self.registra("[opus:edicao-mecanica] tarefa segredo")
        self.assertEqual(p.returncode, 0, p.stderr)
        ex = self.exemplo()
        self.assertIn("ACEITE: npm test", ex)
        self.assertNotIn(segredo, ex)

    def test_tarefa_grande_nao_avisa_quando_tamanho_nao_pesa(self):
        self.grava("edicao-mecanica", "sonnet", "de_primeira", n=8, respostas_1a=10)
        self.grava("edicao-mecanica", "sonnet", "de_primeira", n=8, respostas_1a=40)
        self.agente("i1", "[sonnet:edicao-mecanica] tarefa grande nao pesa", modelo="claude-sonnet-5-5",
                    alias="sonnet", n=40, correcao=True)
        p = self.registra("[sonnet:edicao-mecanica] tarefa grande nao pesa", "--licao", "x",
                          resultado="corrigido", rodadas=1)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("tarefa grande", p.stderr)

    def test_tarefa_grande_avisa_quando_tamanho_pesa(self):
        self.grava("edicao-mecanica", "sonnet", "de_primeira", n=8, respostas_1a=10)
        self.grava("edicao-mecanica", "sonnet", "corrigido", n=8, rodadas=1, respostas_1a=40)
        self.agente("i2", "[sonnet:edicao-mecanica] tarefa grande pesa", modelo="claude-sonnet-5-5",
                    alias="sonnet", n=40, correcao=True)
        p = self.registra("[sonnet:edicao-mecanica] tarefa grande pesa", "--licao", "x",
                          resultado="corrigido", rodadas=1)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("em edicao-mecanica, com 30 ou mais passa de primeira", p.stderr)

    def test_engenheiro_longo_em_fable_com_100(self):
        self.agente("j1", "[fable:coordenacao] visita cem", modelo="claude-fable-5-0", alias="fable", n=100)
        p = self.registra("[fable:coordenacao] visita cem")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("AVISO: engenheiro longo (100 respostas)", p.stderr)

    def test_engenheiro_longo_nao_avisa_com_99_nem_opus(self):
        self.agente("j2", "[fable:coordenacao] visita noventa e nove", modelo="claude-fable-5-0",
                    alias="fable", n=99)
        p = self.registra("[fable:coordenacao] visita noventa e nove")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("engenheiro longo", p.stderr)
        self.agente("j3", "[opus:coordenacao] visita opus", n=100)
        p = self.registra("[opus:coordenacao] visita opus")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("engenheiro longo", p.stderr)


if __name__ == "__main__":
    unittest.main()
