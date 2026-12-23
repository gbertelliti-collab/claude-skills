# -*- coding: utf-8 -*-
"""Custo por versao/esforco na ficha e no resumo, tamanho por tipo e licoes por projeto."""
import json
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_operarios import Base, SCRIPT  # noqa: E402

V56 = "claude-sonnet-5-6-20261221"
V55 = "claude-sonnet-5-5-20260901"


def linhas(texto, prefixo):
    return [l for l in texto.splitlines() if l.startswith(prefixo)]


class Ficha(Base):
    def saida_ficha(self, *args, **kw):
        p = subprocess.run([sys.executable, SCRIPT, "ficha"] + list(args), env=self.env,
                           cwd=kw.get("cwd"), capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def pasta(self, *partes):
        d = os.path.join(self.tmp, *partes)
        os.makedirs(d, exist_ok=True)
        return d


class TestEsforco(Ficha):
    def test_linha_ordem_e_custo_mediano(self):
        self.grava("front", "sonnet", "de_primeira", n=2, versao=V55, effort="high")
        self.grava("front", "sonnet", "de_primeira", versao=V56, effort="medium", custo_usd=0.5)
        self.grava("front", "sonnet", "de_primeira", versao=V56, effort="medium", custo_usd=0.9)
        self.grava("front", "sonnet", "corrigido", versao=V56, effort="medium", custo_usd=0.7,
                   erros=["x"])
        self.assertEqual(linhas(self.saida_ficha("--tipo", "front"), "  esforco:"),
                         ["  esforco: 5.6 medium 2/3 ~US$ 0,70 | 5.5 high 2/2"])

    def test_grupo_de_um_effort_torto_e_sem_effort_ficam_fora(self):
        self.grava("front", "sonnet", "de_primeira", versao=V56, effort="low")
        self.grava("front", "sonnet", "de_primeira", n=3, versao=V56, effort="turbo")
        self.grava("front", "sonnet", "de_primeira", n=3, versao=V56)
        self.assertEqual(self.ficha_json("front")["esforcos"], [])
        self.assertNotIn("esforco:", self.saida_ficha("--tipo", "front"))

    def test_no_maximo_quatro(self):
        for ef in ("low", "medium", "high", "xhigh", "max"):
            self.grava("front", "sonnet", "de_primeira", n=2, versao=V56, effort=ef)
        self.assertEqual([e["effort"] for e in self.ficha_json("front")["esforcos"]],
                         ["low", "medium", "high", "xhigh"])

    def test_revisao_confirmados_por_revisao(self):
        modelo = self.ficha_json("revisao")["modelo"]
        self.grava("revisao", modelo, "de_primeira", versao=V56, effort="high", achados=8,
                   confirmados=6, custo_usd="x")
        self.grava("revisao", modelo, "de_primeira", versao=V56, effort="high", achados=7,
                   confirmados=7, custo_usd=True)
        self.assertEqual(linhas(self.saida_ficha("--tipo", "revisao"), "  esforco:"),
                         ["  esforco: 5.6 high 2/2 6,5 confirmados/revisao"])


class TestProjeto(Ficha):
    T = "edicao-logica"

    def licoes(self, a=1, b=1):
        for i in range(a):
            self.grava(self.T, "sonnet", "de_primeira", licao="licao A%d" % i, projeto="A")
        for i in range(b):
            self.grava(self.T, "sonnet", "de_primeira", licao="licao B%d" % i, projeto="B")

    def test_com_projeto_so_as_dele(self):
        self.licoes()
        out = self.saida_ficha("--tipo", self.T, "--projeto", "a")
        self.assertEqual(out.splitlines()[0], "projeto: a (licoes dele primeiro)")
        self.assertEqual(linhas(out, "  licao:"), ["  licao: licao A0"])

    def test_projeto_sem_licao_mostra_duas_dos_outros(self):
        self.licoes(a=3, b=0)
        self.grava(self.T, "sonnet", "de_primeira", licao="solta")
        out = self.saida_ficha("--tipo", self.T, "--projeto", "C")
        self.assertEqual(linhas(out, "  licao:"),
                         ["  licao: (outro projeto) solta", "  licao: (A) licao A2"])

    def test_sem_projeto_prefixa(self):
        self.licoes(a=1, b=0)
        out = self.saida_ficha("--tipo", self.T, cwd=self.pasta("qualquer"))
        self.assertEqual(linhas(out, "  licao:"), ["  licao: (A) licao A0"])
        self.assertEqual(linhas(out, "projeto:"), [])

    def test_deduz_pela_raiz_do_git(self):
        self.licoes()
        self.pasta("A", ".git")
        out = self.saida_ficha("--tipo", self.T, cwd=self.pasta("A", "src"))
        self.assertEqual(out.splitlines()[0], "projeto: A (licoes dele primeiro)")

    def test_raiz_do_git_vence_pasta_mais_proxima(self):
        self.licoes()
        self.pasta("B", ".git")
        out = self.saida_ficha("--tipo", self.T, cwd=self.pasta("B", "A", "x"))
        self.assertEqual(out.splitlines()[0], "projeto: B (licoes dele primeiro)")
        self.assertEqual(linhas(out, "  licao:"), ["  licao: licao B0"])

    def test_json_continua_lista(self):
        self.licoes()
        dado = json.loads(self.saida_ficha("--tipo", self.T, "--json", "--projeto", "A"))
        self.assertIsInstance(dado, list)
        self.assertEqual(dado[0]["licoes"], ["licao A0"])

    def test_faltou_do_projeto(self):
        for proj in ("A", "B"):
            self.grava(self.T, "sonnet", "corrigido", licao="faltou " + proj, erros=[], projeto=proj)
        out = self.saida_ficha("--tipo", self.T, "--projeto", "B")
        self.assertEqual(linhas(out, "  faltou no brief:"), ["  faltou no brief: faltou B"])


class TestTamanhoPorTipo(Ficha):
    T = "edicao-logica"

    def bloco(self, texto, tipo):
        dentro, out = False, []
        for l in texto.splitlines():
            if not l.startswith(" "):
                dentro = l.startswith(tipo + " ->")
            if dentro:
                out.append(l)
        return out

    def test_linha_dentro_do_tipo(self):
        self.grava(self.T, "sonnet", "de_primeira", n=7, respostas_1a=10)
        self.grava(self.T, "sonnet", "corrigido", respostas_1a=10, erros=["x"])
        self.grava(self.T, "sonnet", "de_primeira", n=3, respostas_1a=40)
        self.grava(self.T, "sonnet", "corrigido", n=5, respostas_1a=40, erros=["x"])
        out = self.saida_ficha()
        self.assertFalse(out.startswith("tamanho:"))
        self.assertIn("  tamanho: menos de 30 respostas passa de primeira 7/8; com 30 ou mais, 3/8 "
                      "-> um objetivo por tarefa", self.bloco(out, self.T))
        self.assertNotIn("tamanho:", self.saida_ficha("--tipo", "busca"))

    def test_sem_diferenca_sem_linha(self):
        self.grava(self.T, "sonnet", "de_primeira", n=8, respostas_1a=10)
        self.grava(self.T, "sonnet", "de_primeira", n=8, respostas_1a=40)
        self.assertNotIn("tamanho:", self.saida_ficha("--tipo", self.T))


class TestResumoCusto(Base):
    def resumo(self):
        p = self.run_op("resumo")
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout.strip().split(" | ")

    def test_custo_e_esforco_caro(self):
        self.grava("front", "opus", "de_primeira", effort="xhigh", custo_usd=9.10)
        self.grava("front", "sonnet", "de_primeira", effort="medium", custo_usd=3.20)
        self.grava("front", "sonnet", "de_primeira", custo_usd=-1)
        partes = self.resumo()
        self.assertIn(u"custo: US$ 12,30 (sonnet US$ 3,20 \u00b7 opus US$ 9,10, 1 sem custo)", partes)
        self.assertIn("esforco caro: 1 de 3 em xhigh/max, US$ 9,10", partes)

    def test_sem_custo_nem_effort(self):
        self.grava("front", "sonnet", "de_primeira", custo_usd=True)
        texto = " | ".join(self.resumo())
        self.assertNotIn("custo:", texto)
        self.assertNotIn("esforco caro", texto)

    def test_caro_sem_custo_conhecido(self):
        self.grava("front", "sonnet", "de_primeira", effort="max", custo_usd="x")
        self.assertIn("esforco caro: 1 de 1 em xhigh/max", self.resumo())


if __name__ == "__main__":
    unittest.main()
