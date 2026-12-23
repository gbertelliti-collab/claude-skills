# -*- coding: utf-8 -*-
"""Rota: effort sempre preenchido e evidencia contada por versao do modelo."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_operarios import Base, operarios  # noqa: E402

V54 = "claude-haiku-5-4-20260101"
H55 = "claude-haiku-5-5-20260601"
V55 = "claude-sonnet-5-5"
V56 = "claude-sonnet-5-6-20261221"
NOTA = "reprovado so na versao anterior: a 5.6 ganha nova chance"


class TestRotaVersao(Base):
    def confere(self, r, modelo, brief, effort):
        self.assertEqual((r["modelo"], r["brief"], r["effort"]), (modelo, brief, effort), r["motivo"])

    def velhas_falhas(self, **extra):
        self.grava("debug", "sonnet", "falhou", n=4, brief=3, **extra)

    def nova_chance(self):
        r = self.ficha_json("debug")
        self.confere(r, "sonnet", 3, "medium")
        self.assertIn(NOTA, r["motivo"])
        self.assertEqual(r["versao"], "5.6")

    def test_sem_historico(self):
        r = self.ficha_json("debug")
        self.confere(r, "sonnet", 3, "medium")
        self.assertIsNone(r["versao"])

    def test_reprovado_na_versao_atual_sobe(self):
        self.velhas_falhas(versao=V55)
        r = self.ficha_json("debug")
        self.confere(r, "opus", 3, "medium")

    def test_versao_nova_no_mesmo_tipo(self):
        self.velhas_falhas(versao=V55)
        self.grava("debug", "sonnet", "de_primeira", brief=3, versao=V56)
        self.nova_chance()

    def test_versao_nova_vista_em_outro_tipo(self):
        self.velhas_falhas(versao=V55)
        self.grava("texto", "sonnet", "de_primeira", brief=3, versao=V56)
        self.nova_chance()

    def test_registro_sem_versao_conta_como_anterior(self):
        self.velhas_falhas()
        self.grava("debug", "sonnet", "de_primeira", brief=3, versao=V56)
        self.nova_chance()

    def test_registro_novo_sem_versao_conta_como_atual(self):
        # registrar com --tipo/--modelo (sem transcript) nao grava versao: a falha de hoje tem que valer
        self.grava("texto", "sonnet", "de_primeira", brief=3, versao=V56)
        self.grava("debug", "sonnet", "falhou", n=4, brief=3)
        self.confere(self.ficha_json("debug"), "opus", 3, "medium")

    def test_sem_versao_so_conta_como_atual_depois_da_primeira_da_versao(self):
        self.velhas_falhas()
        self.grava("texto", "sonnet", "de_primeira", brief=3, versao=V56)
        self.grava("debug", "sonnet", "de_primeira", n=3, brief=3)
        r = self.ficha_json("debug")   # 4 velhas ruins + 3 novas boas: o balde inteiro nao reprova a 5.6
        self.assertEqual(r["modelo"], "sonnet", r["motivo"])

    def test_registro_juntado_fora_de_ordem_vale_a_hora(self):
        # dois registros colados: a falha velha ficou abaixo da primeira linha da 5.6
        self.grava("texto", "sonnet", "de_primeira", brief=3, versao=V56)
        self.velhas_falhas(dias=60)
        self.nova_chance()

    def test_linha_sem_hora_vale_a_posicao(self):
        self.grava("texto", "sonnet", "de_primeira", brief=3, versao=V56)
        self.velhas_falhas(ts="ontem")
        self.confere(self.ficha_json("debug"), "opus", 3, "medium")

    def test_aprovacao_antiga_continua_valendo(self):
        self.grava("debug", "sonnet", "de_primeira", n=6, brief=3, versao=V55)
        self.grava("debug", "sonnet", "corrigido", n=2, brief=3, versao=V56)
        r = self.ficha_json("debug")
        self.confere(r, "sonnet", 3, "medium")
        self.assertNotIn("versao anterior", r["motivo"])
        self.assertEqual(r["versao"], "5.6")

    def test_versao_nova_reprovada_com_min_n(self):
        self.grava("debug", "sonnet", "de_primeira", n=6, brief=3, versao=V55)
        self.grava("debug", "sonnet", "falhou", n=4, brief=3, versao=V56)
        self.confere(self.ficha_json("debug"), "opus", 3, "medium")

    def test_falha_dura_na_versao_nova(self):
        self.grava("debug", "sonnet", "de_primeira", n=6, brief=3, versao=V55)
        self.grava("debug", "sonnet", "falhou", n=3, brief=3, versao=V56)
        self.confere(self.ficha_json("debug"), "opus", 3, "medium")

    def test_falta_do_brief_nao_segura_a_promocao(self):
        self.grava("edicao-mecanica", "haiku", "de_primeira", n=4, brief=3, versao=H55)
        self.grava("edicao-mecanica", "haiku", "corrigido", n=2, brief=3, versao=H55, licao="faltou o caso vazio")
        self.assertIn("promovido: haiku de primeira 4/4", self.ficha_json("edicao-mecanica")["motivo"])
        # 3 julgadas ainda nao bastam, e erro do operario continua pesando
        self.grava("teste", "haiku", "de_primeira", n=3, brief=3, versao=H55)
        self.grava("teste", "haiku", "corrigido", brief=3, versao=H55, licao="faltou o caso vazio")
        self.assertEqual(self.ficha_json("teste")["modelo"], "sonnet")
        self.grava("texto", "haiku", "de_primeira", n=4, brief=3, versao=H55)
        self.grava("texto", "haiku", "corrigido", n=2, brief=3, versao=H55, erros=["borda"], classes=["borda"])
        self.assertEqual(self.ficha_json("texto")["modelo"], "sonnet")

    def test_revisao_e_coordenacao_nao_descem_por_passar_de_primeira(self):
        # revisao quase sempre "passa de primeira", tenha achado o defeito ou nao
        self.grava("revisao", "haiku", "de_primeira", n=9, brief=2, versao=H55)
        self.confere(self.ficha_json("revisao"), "sonnet", 2, "medium")
        self.grava("coordenacao", "sonnet", "de_primeira", n=9, brief=3, versao=V56)
        self.confere(self.ficha_json("coordenacao"), "opus", 3, "high")
        self.grava("dados-sql", "haiku", "de_primeira", n=9, brief=3, versao=H55)   # aqui o ACEITE pega o erro
        self.confere(self.ficha_json("dados-sql"), "haiku", 3, "high")

    def test_modelo_sem_versao_nenhuma(self):
        self.velhas_falhas()
        self.confere(self.ficha_json("debug"), "opus", 3, "medium")

    def test_volta_para_haiku(self):
        for L in (2, 3):
            self.grava("busca", "haiku", "falhou", n=4, brief=L, versao=V54)
        self.grava("texto", "haiku", "de_primeira", versao=H55)
        r = self.ficha_json("busca")
        self.confere(r, "haiku", 2, operarios.effort_padrao("busca", "haiku"))
        self.assertIn("a 5.5 ganha nova chance", r["motivo"])

    def test_promocao_so_com_a_versao_nova(self):
        self.grava("edicao-mecanica", "haiku", "de_primeira", n=4, brief=3, versao=H55)
        self.grava("edicao-mecanica", "haiku", "corrigido", n=4, brief=3,
                   versao="claude-haiku-5-6-20261221")
        r = self.ficha_json("edicao-mecanica")
        self.assertEqual(r["modelo"], "sonnet", r["motivo"])
        self.assertNotIn("promovido", r["motivo"])

    def test_promove_quando_so_a_versao_nova_acerta(self):
        self.grava("edicao-mecanica", "haiku", "corrigido", n=4, brief=3, versao=H55)
        self.grava("edicao-mecanica", "haiku", "de_primeira", n=4, brief=3,
                   versao="claude-haiku-5-6-20261221")
        r = self.ficha_json("edicao-mecanica")
        self.assertEqual((r["modelo"], r["brief"]), ("haiku", 3), r["motivo"])
        self.assertIn("promovido: haiku de primeira 4/4", r["motivo"])

    def test_precisa_ajuda_vai_para_high(self):
        for L in (2, 3):
            self.grava("revisao", "sonnet", "corrigido", n=4, brief=L)
        r = self.ficha_json("revisao")
        self.confere(r, "sonnet", 3, "high")
        self.assertTrue(r["motivo"].endswith("-> effort high"), r["motivo"])

    def test_precisa_ajuda_ja_em_high(self):
        for L in (2, 3):
            self.grava("revisao", "sonnet", "falhou", n=4, brief=L)
        self.grava("revisao", "opus", "corrigido", n=4, brief=3)
        self.grava("revisao", "opus", "corrigido", n=4, brief=2)
        r = self.ficha_json("revisao")
        self.confere(r, "opus", 3, "high")
        self.assertIn("ja roda em high: tarefa menor", r["motivo"])

    def test_design_sem_historico(self):
        self.confere(self.ficha_json("design"), "opus", 3, "high")

    def test_experimento_traz_effort(self):
        self.grava("front", "sonnet", "de_primeira", n=5, brief=2)
        self.grava("front", "sonnet", "corrigido", brief=2)
        ex = self.ficha_json("front")["experimento"]
        self.assertEqual(ex["modelo"], "haiku")
        self.assertEqual(ex["effort"], operarios.effort_padrao("front", "haiku"))

    def test_todos_reprovados(self):
        for m in ("sonnet", "opus"):
            self.grava("debug", m, "falhou", n=4, brief=3, versao="claude-%s-5-6" % m)
        r = self.ficha_json("debug")
        self.confere(r, "chefe", None, None)
        self.assertIsNone(r["versao"])

    def test_versao_torta(self):
        for v in ("lixo", 5, None):
            self.grava("debug", "sonnet", "de_primeira", brief=3, versao=v)
        r = self.ficha_json("debug")
        self.confere(r, "sonnet", 3, "medium")
        self.assertIsNone(r["versao"])


if __name__ == "__main__":
    unittest.main()
