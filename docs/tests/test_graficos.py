# -*- coding: utf-8 -*-
"""Testes do gerador de imagens e do --conferir (docs/graficos.py)."""
import io
import json
import os
import re
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET

DOCS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAIZ = os.path.dirname(DOCS)
sys.path.insert(0, DOCS)
import graficos  # noqa: E402
import readme_blocos as rb  # noqa: E402


def dados():
    with io.open(os.path.join(DOCS, "uso-real.json"), encoding="utf-8") as f:
        return json.load(f)


class Imagens(unittest.TestCase):
    def test_sai_uma_imagem_por_idioma_tema_e_largura(self):
        imagens = graficos.gerar_imagens(dados())
        self.assertEqual(len(imagens), len(rb.IMAGENS) * 2 * 2 * 2)
        for nome in rb.IMAGENS:
            for caminho in ("docs/img/%s-claro.svg", "docs/img/%s-escuro-estreito.svg",
                            "docs/img/en/%s-escuro.svg", "docs/img/en/%s-claro-estreito.svg"):
                self.assertIn(caminho % nome, imagens)

    def test_todo_svg_e_xml_valido_e_tem_titulo(self):
        for caminho, conteudo in graficos.gerar_imagens(dados()).items():
            raiz = ET.fromstring(conteudo.encode("utf-8"))
            titulo = raiz.find("{http://www.w3.org/2000/svg}title")
            self.assertTrue(titulo is not None and titulo.text, caminho)

    def test_largura_da_versao_estreita(self):
        for caminho, conteudo in graficos.gerar_imagens(dados()).items():
            esperado = graficos.ESTREITO if caminho.endswith("-estreito.svg") else graficos.LARGO
            self.assertIn('viewBox="0 0 %d ' % esperado, conteudo, caminho)

    def test_ingles_nao_sai_com_texto_em_portugues(self):
        for caminho, conteudo in graficos.gerar_imagens(dados()).items():
            if "/en/" in caminho:
                for palavra in ("tarefas", "chefe", "agentes", "revisão", "de primeira"):
                    self.assertNotIn(palavra, conteudo, caminho)

    def test_poucos_dados_nao_quebra(self):
        d = dados()
        d["por_tipo"] = d["por_tipo"][:1]
        d["custo"]["por_modelo"] = {"sonnet": d["custo"]["por_modelo"]["sonnet"]}
        self.assertEqual(len(graficos.gerar_imagens(d)), 48)

    def test_numero_de_mil_ou_mais_sai_com_separador_em_todo_texto(self):
        d = dados()
        d["tarefas"] *= 10
        d["resultado"] = {k: v * 100 for k, v in d["resultado"].items()}
        d["tarefas"] = sum(d["resultado"].values())
        for t in d["por_tipo"]:
            t["tarefas"] *= 100
            t["de_primeira"] *= 100
        for v in d["custo"]["por_modelo"].values():
            v["agentes"] *= 100
        d["custo"]["agentes"] *= 100
        for caminho, conteudo in graficos.gerar_imagens(d).items():
            raiz = ET.fromstring(conteudo.encode("utf-8"))
            texto = " | ".join("".join(e.itertext()) for e in raiz.iter()
                               if e.tag.rsplit("}", 1)[-1] in ("text", "title"))
            self.assertIsNone(re.search(r"\d{4,}", texto), caminho + ": " + texto[:300])

    def test_modelo_acima_de_80_por_cento_do_custo_cabe_no_desenho(self):
        d = dados()
        pm = d["custo"]["por_modelo"]
        for v in pm.values():
            v["pct"] = 1.0
        pm["opus"]["pct"] = 97.0
        for caminho, conteudo in graficos.gerar_imagens(d).items():
            if "/custo-" not in caminho:
                continue
            largura = graficos.ESTREITO if caminho.endswith("-estreito.svg") else graficos.LARGO
            raiz = ET.fromstring(conteudo.encode("utf-8"))
            for e in raiz.iter():
                if e.tag.rsplit("}", 1)[-1] != "text" or e.get("text-anchor", "start") != "start":
                    continue
                if not "".join(e.itertext()).endswith("%"):
                    continue
                # 40 px: a largura de "97,0%" no corpo 12,5
                self.assertLessEqual(float(e.get("x")) + 40, largura, caminho)

    def test_um_tipo_so_no_resto_sai_no_singular(self):
        d = dados()
        d["por_tipo"] = [t for t in d["por_tipo"] if t["tarefas"] >= graficos.MIN_LINHA and t["tipo"] != "outro"]
        d["por_tipo"].append({"tipo": "outro", "tarefas": 5, "de_primeira": 3, "por_modelo": {},
                              "falhou": 0, "corrigido": 2})
        imagens = graficos.gerar_imagens(d)
        self.assertIn("outro tipo", imagens["docs/img/tipos-claro.svg"])
        self.assertNotIn("outros 1 tipos", imagens["docs/img/tipos-claro.svg"])
        self.assertIn("one other type", imagens["docs/img/en/tipos-claro.svg"])
        self.assertNotIn("other 1 types", imagens["docs/img/en/tipos-claro.svg"])

    def test_registro_so_com_tarefa_de_primeira_nao_quebra(self):
        # quem acabou de instalar: nenhuma corrigida, nenhuma falha, nenhum tipo
        d = dados()
        d["resultado"] = {"de_primeira": d["tarefas"]}
        self.assertEqual(len(graficos.gerar_imagens(d)), 48)
        for idioma in ("pt", "en"):
            self.assertEqual(sorted(rb.blocos(d, idioma, {})), sorted(rb.NOMES))
        d["por_tipo"] = []
        self.assertEqual(len(graficos.gerar_imagens(d)), 48)
        rb.blocos(d, "pt", {})


class Esforco(unittest.TestCase):
    @staticmethod
    def linha(modelo, effort, usd, resultado="de_primeira"):
        return {"modelo": modelo, "effort": effort, "custo_usd": usd, "resultado": resultado, "respostas": 4}

    def test_so_razao_e_parcela_e_par_pequeno_fica_fora(self):
        linhas = ([self.linha("sonnet", "medium", 0.5)] * 20 + [self.linha("opus", "xhigh", 9.0)] * 9 +
                  [self.linha("opus", "xhigh", 9.0, "corrigido")] + [self.linha("opus", "max", 30.0)] * 9 +
                  [{"modelo": "sonnet", "resultado": "de_primeira"}])
        e = graficos.coletar_esforco(linhas)
        self.assertEqual(e["tarefas"], 39)  # a linha sem custo nem esforco nao entra
        self.assertEqual([(p["modelo"], p["effort"]) for p in e["pares"]], [("opus", "xhigh"), ("sonnet", "medium")])
        opus = e["pares"][0]
        self.assertEqual((opus["tarefas"], opus["de_primeira"], opus["custo_vezes_sonnet"]), (10, 9, 18.0))
        self.assertAlmostEqual(opus["custo_pct"], 100.0 * 90 / (10 + 90 + 270), places=2)
        self.assertNotIn("usd", json.dumps(e))

    def test_tarefa_sem_projeto_nao_quebra_a_contagem(self):
        linhas = [{"projeto": "a"}, {"projeto": "b"}, {"projeto": "a"}, {}, {"projeto": None}]
        self.assertEqual(graficos.conta_distintos(linhas, "projeto"), 2)
        self.assertEqual(graficos.conta_distintos(linhas, "sessao"), 0)

    def test_registro_sem_custo_nao_quebra(self):
        self.assertIsNone(graficos.coletar_esforco([{"modelo": "sonnet", "resultado": "de_primeira"}]))
        self.assertIsNone(graficos.coletar_esforco([]))


class Conferir(unittest.TestCase):
    def test_repositorio_esta_em_dia(self):
        self.assertEqual(graficos.conferir(dados()), [])

    def test_numero_diferente_no_json_e_acusado(self):
        d = dados()
        d["tarefas"] += 1
        fora = graficos.conferir(d)
        self.assertTrue(any("numeros" in linha for linha in fora), fora)

    def test_linha_de_comando_sai_zero(self):
        r = subprocess.run([sys.executable, os.path.join(DOCS, "graficos.py"), "--conferir"],
                           capture_output=True)
        self.assertEqual(r.returncode, 0, r.stdout.decode("utf-8", "replace"))


if __name__ == "__main__":
    unittest.main()
