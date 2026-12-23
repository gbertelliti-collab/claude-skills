# -*- coding: utf-8 -*-
"""Operario que recebeu mais de uma tarefa: cada linha do registro guarda so o trabalho da dela.
E o brief em arquivo: caminho com espaco, papel do plugin e texto gigante."""
import io, json, os, sys, time, unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from test_operarios import Base, operarios  # noqa: E402

USO = {"input_tokens": 1000, "output_tokens": 500, "cache_read_input_tokens": 0,
       "cache_creation_input_tokens": 0}
UM = 0.014   # custo de 1 resposta destas em opus 5.6
DESC = "[opus:edicao-mecanica] tarefa alfa"


class Repetida(Base):
    def setUp(self):
        super().setUp()
        self.env["CLAUDE_CODE_SESSION_ID"] = "sess1"
        self.sub = os.path.join(self.projects, "proj", "sess1", "subagents")
        os.makedirs(self.sub, exist_ok=True)
        self.agora = datetime.now(timezone.utc)

    def hora(self, minutos_atras, transcript=True):
        t = self.agora - timedelta(minutes=minutos_atras)
        if transcript:
            return t.isoformat(timespec="milliseconds").replace("+00:00", "Z")
        return t.astimezone().isoformat(timespec="seconds")

    def agente(self, passos, nome="a1", desc=DESC, parado_min=20, com_hora=True):
        """passos = [("user", texto, minutos_atras) | ("resp", n, minutos_atras)]"""
        with io.open(os.path.join(self.sub, "agent-%s.meta.json" % nome), "w", encoding="utf-8") as f:
            json.dump({"description": desc, "model": "opus"}, f)
        jp = os.path.join(self.sub, "agent-%s.jsonl" % nome)
        k = 0
        with io.open(jp, "w", encoding="utf-8") as f:
            for tipo, valor, atras in passos:
                h = {"timestamp": self.hora(atras)} if com_hora else {}
                if tipo == "user":
                    f.write(json.dumps(dict(h, type="user", message={"role": "user", "content": valor})) + "\n")
                    continue
                for _ in range(valor):
                    f.write(json.dumps(dict(h, type="assistant", effort="high", message={
                        "id": "m%d" % k, "model": "claude-opus-5-6", "usage": dict(USO), "content": []})) + "\n")
                    k += 1
        t = time.time() - parado_min * 60
        os.utime(jp, (t, t))
        return "agent-" + nome

    def linha(self, id_, atras, agente="agent-a1", **extra):
        d = {"ts": self.hora(atras, False), "id": id_, "tipo": "edicao-mecanica", "modelo": "opus",
             "resultado": "de_primeira", "rodadas": 0, "brief": 2, "sessao": "sess1", "agente": agente,
             "tokens_v": 2}
        d.update(extra)
        return d

    def escreve(self, *linhas):
        os.makedirs(os.path.dirname(self.registro), exist_ok=True)
        with io.open(self.registro, "w", encoding="utf-8", newline="") as f:
            f.write("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in linhas))

    def regs(self):
        with io.open(self.registro, encoding="utf-8") as f:
            return [json.loads(l) for l in f.read().split("\n") if l.strip()]

    def comp(self):
        with mock.patch.dict(os.environ, self.env):
            return operarios.completar_registro()

    def registra(self, *extra, resultado="de_primeira", rodadas=0):
        p = self.run_op("registrar", "--agente", DESC, "--resultado", resultado, "--rodadas", str(rodadas),
                        "--brief", "2", *extra)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p


class TestRegistrar(Repetida):
    DUAS = [("user", "tarefa 1", 60), ("resp", 3, 58), ("user", "tarefa 2", 40), ("resp", 2, 39)]

    def test_segunda_tarefa_grava_so_o_trabalho_dela(self):
        self.agente(self.DUAS)
        self.escreve(self.linha("l1", 50, custo_usd=3 * UM, respostas=3, tokens_saida=1500))
        self.registra()
        r = self.regs()[-1]
        self.assertEqual(r["parte"], 2)
        self.assertEqual((r["respostas"], r["respostas_1a"], r["tokens_saida"]), (2, 2, 1000))
        self.assertAlmostEqual(r["custo_usd"], 2 * UM, places=4)
        self.assertEqual((r["versao"], r["effort"]), ("claude-opus-5-6", "high"))
        self.assertAlmostEqual(sum(x["custo_usd"] for x in self.regs()), 5 * UM, places=4)

    def test_correcao_na_segunda_tarefa_conta_a_1a_entrega_dela(self):
        self.agente(self.DUAS + [("user", "corrija o caso vazio", 30), ("resp", 1, 29)])
        self.escreve(self.linha("l1", 50, custo_usd=3 * UM))
        self.registra("--erro", "borda: vazio", resultado="corrigido", rodadas=1)
        r = self.regs()[-1]
        self.assertEqual((r["respostas"], r["respostas_1a"]), (3, 2))

    def test_primeira_tarefa_nao_ganha_parte(self):
        self.agente(self.DUAS[:2])
        p = self.registra()
        r = self.regs()[-1]
        self.assertNotIn("parte", r)
        self.assertEqual(r["respostas"], 3)
        self.assertNotIn("ja foi registrado", p.stderr)

    def test_registro_repetido_sem_trabalho_novo_avisa_e_custa_zero(self):
        self.agente(self.DUAS[:2])
        self.registra()
        p = self.registra()
        a, b = self.regs()
        self.assertAlmostEqual(a["custo_usd"], 3 * UM, places=4)
        self.assertEqual((b["custo_usd"], b["respostas"], b["parte"]), (0.0, 0, 2))
        self.assertNotIn("respostas_1a", b)
        self.assertEqual(b["versao"], "claude-opus-5-6")
        self.assertIn("ja foi registrado e nao trabalhou depois", p.stderr)

    def test_aviso_de_agente_longo_olha_o_operario_inteiro(self):
        n = operarios.AGENTE_LONGO
        self.agente([("user", "tarefa 1", 60), ("resp", n - 2, 58), ("user", "tarefa 2", 40), ("resp", 4, 39)])
        self.escreve(self.linha("l1", 50, custo_usd=1.0))
        p = self.registra()
        self.assertEqual(self.regs()[-1]["respostas"], 4)
        self.assertIn("agente longo (%d respostas" % (n + 2), p.stderr)

    def test_exemplo_de_brief_nao_sai_da_segunda_tarefa(self):
        self.agente(self.DUAS)
        self.escreve(self.linha("l1", 50, custo_usd=3 * UM))
        self.registra()
        with mock.patch.dict(os.environ, self.env):
            self.assertFalse(os.path.exists(operarios.p_exemplo("edicao-mecanica", "opus")))


class TestCompletar(Repetida):
    TRES = [("user", "t1", 100), ("resp", 3, 98), ("user", "t2", 80), ("resp", 2, 79),
            ("user", "t3", 60), ("resp", 1, 59), ("user", "corrija", 40), ("resp", 4, 39)]

    def test_linhas_antigas_do_mesmo_operario_somam_o_custo_uma_vez(self):
        self.agente(self.TRES)
        # fora de ordem no arquivo de proposito; tokens e respostas antigos sao o acumulado
        self.escreve(self.linha("l2", 70, respostas=5, tokens_saida=2500, respostas_1a=5),
                     self.linha("l1", 90, respostas=3, tokens_saida=1500, respostas_1a=3),
                     self.linha("l3", 50, respostas=6, tokens_saida=3000, respostas_1a=6))
        self.assertEqual(self.comp()["completados"], 3)
        r = {d["id"]: d for d in self.regs()}
        self.assertEqual([round(r[k]["custo_usd"] / UM) for k in ("l1", "l2", "l3")], [3, 2, 5])
        self.assertAlmostEqual(sum(d["custo_usd"] for d in r.values()), 10 * UM, places=4)
        self.assertEqual([r[k]["respostas"] for k in ("l1", "l2", "l3")], [3, 2, 5])
        self.assertEqual([r[k]["tokens_saida"] for k in ("l1", "l2", "l3")], [1500, 1000, 2500])
        self.assertEqual([r[k].get("parte") for k in ("l1", "l2", "l3")], [None, 2, 3])
        antes = self.regs()
        self.assertEqual(self.comp()["completados"], 0)   # rodar de novo nao mexe
        self.assertEqual(self.regs(), antes)

    def test_linha_que_ja_tinha_o_total_desce_quando_aparece_a_segunda(self):
        self.agente(self.TRES[:4])
        self.escreve(self.linha("l1", 90, custo_usd=5 * UM, versao="claude-opus-5-6", effort="high"),
                     self.linha("l2", 70, custo_usd=2 * UM, versao="claude-opus-5-6", effort="high", parte=2,
                                respostas=2, tokens_saida=1000))
        self.comp()
        self.assertEqual([round(d["custo_usd"] / UM) for d in self.regs()], [3, 2])

    def test_linha_sem_trabalho_fica_completa_com_custo_zero(self):
        self.agente(self.TRES[:2])
        self.escreve(self.linha("l1", 90, respostas=3, respostas_1a=3), self.linha("l2", 70, respostas=3, respostas_1a=3))
        self.comp()
        a, b = self.regs()
        self.assertAlmostEqual(a["custo_usd"], 3 * UM, places=4)
        self.assertEqual((b["custo_usd"], b["respostas"], b["respostas_1a"]), (0.0, 0, None))
        self.assertEqual((b["versao"], b["effort"]), ("claude-opus-5-6", "high"))
        self.assertEqual(self.comp()["completados"], 0)

    def test_segunda_passada_so_rele_o_que_mudou(self):
        def passada(minutos_atras):
            t = time.time() - minutos_atras * 60
            os.utime(self.registro + ".completado", (t, t))

        def custos():
            return [round(d["custo_usd"] / UM) for d in self.regs()]

        self.agente(self.TRES[:4], parado_min=75)   # mexido depois do registro de l1
        self.escreve(self.linha("l1", 90))
        self.comp()
        self.assertEqual(custos(), [5])
        passada(60)
        real = operarios.analisar_agente
        with mock.patch.object(operarios, "analisar_agente", side_effect=real) as an:
            self.assertEqual(self.comp()["ja_completos"], 1)
            self.assertEqual(an.call_count, 0)   # nada mudou: nao abre transcript
        passada(60)
        self.escreve(self.regs()[0], self.linha("l2", 50))   # linha nova: a primeira devolve o que nao e dela
        self.comp()
        self.assertEqual(custos(), [3, 2])
        passada(45)
        self.agente(self.TRES[:4] + [("resp", 1, 30)], parado_min=29)   # o transcript cresceu
        self.comp()
        self.assertEqual(custos(), [3, 3])

    def test_linha_com_hora_torta_nao_estraga_as_outras(self):
        self.agente(self.TRES[:4])
        self.escreve(self.linha("l0", 95, ts="ontem"), self.linha("l1", 90), self.linha("l2", 70))
        self.comp()
        r = {d["id"]: d for d in self.regs()}
        self.assertEqual([round(r[k]["custo_usd"] / UM) for k in ("l1", "l2")], [3, 2])

    def test_transcript_sem_hora_fica_todo_na_primeira_linha(self):
        self.agente(self.TRES[:4], com_hora=False)
        self.escreve(self.linha("l1", 90), self.linha("l2", 70))
        self.comp()
        self.assertEqual([round(d["custo_usd"] / UM) for d in self.regs()], [5, 0])

    def test_linha_gravada_enquanto_espera_a_trava_nao_se_perde(self):
        self.agente(self.TRES[:2])
        self.escreve(self.linha("l1", 90))
        nova = self.linha("nova", 1, agente="agent-outro")
        original = operarios._com_trava
        usadas = []

        def com_trava(caminho, func):
            usadas.append(caminho)
            with io.open(self.registro, "a", encoding="utf-8", newline="") as f:
                f.write(json.dumps(nova) + "\n")
            return original(caminho, func)

        with mock.patch.object(operarios, "_com_trava", side_effect=com_trava):
            self.comp()
        self.assertEqual(usadas, [self.registro + ".trava"])   # a mesma trava do registrar
        self.assertEqual([d["id"] for d in self.regs()], ["l1", "nova"])
        self.assertAlmostEqual(self.regs()[0]["custo_usd"], 3 * UM, places=4)


class TestLeitura(Repetida):
    def test_custo_zero_nao_entra_na_mediana_e_o_resumo_soma_certo(self):
        base = dict(versao="claude-opus-5-6", effort="high")
        self.escreve(self.linha("l1", 9, custo_usd=4.0, **base), self.linha("l2", 8, custo_usd=0.0, parte=2, **base),
                     self.linha("l3", 7, custo_usd=2.0, agente="agent-b", **base))
        with mock.patch.dict(os.environ, self.env):
            e = operarios.esforcos_par(operarios.ler_registro(), "edicao-mecanica", "opus")
        self.assertEqual((e[0]["n"], e[0]["usd_med"]), (3, 3.0))
        self.assertIn("custo: US$ 6,00", self.run_op("resumo").stdout)


class TestArquivosCitados(Repetida):
    def arq(self, *partes, texto="ACEITE: rodar"):
        p = os.path.join(self.tmp, *partes)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with io.open(p, "w", encoding="utf-8") as f:
            f.write(texto)
        return p

    def test_caminho_com_espaco_entre_aspas_ou_crases(self):
        p = self.arq("meu projeto", "brief 1.md")
        for a in ('"%s"', "`%s`", "'%s'"):
            self.assertEqual([c for c, _t in operarios.arquivos_citados("Leia %s e faca" % (a % p))], [p])

    def test_caminho_solto_com_pontuacao_ou_linha(self):
        p = self.arq("brief.md")
        for t in ("Leia %s.", "Leia (%s)", "Leia %s:12 e faca", "Leia %s, depois faca"):
            self.assertEqual([c for c, _t in operarios.arquivos_citados(t % p)], [p], t)

    def test_papel_do_plugin_nao_e_brief(self):
        p = self.arq("agents", "orq-designer.md", texto="print em desktop e celular, referencia, ACEITE")
        self.assertEqual(operarios.arquivos_citados("Leia %s e faca a tela" % p), [])

    def test_texto_gigante_sem_espaco_nao_trava(self):
        p = self.arq("brief.md")
        t0 = time.time()
        achados = operarios.arquivos_citados("A" * 150000 + " leia " + p + " " + "b.md/" * 20000)
        self.assertLess(time.time() - t0, 3)   # antes: mais de 20 s, e o hook morre aos 15
        self.assertEqual([c for c, _t in achados], [p])


if __name__ == "__main__":
    unittest.main()
