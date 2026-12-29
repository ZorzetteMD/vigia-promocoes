import unittest

from vigia import combina, extrair_mensagens, extrair_token

B9 = {"termos": ["midea", "ecomaster"], "btu": 9000, "teto": 1650, "excluir": ["quente"]}


class Filtro(unittest.TestCase):
    def test_variacoes_de_capacidade(self):
        for btu in ("9000", "9.000", "9 mil", "9k", "9000BTUs"):
            self.assertEqual(combina(f"Ar Midea AI Ecomaster {btu} frio\nPor R$ 1.629", B9), 1629, btu)

    def test_ignora_preco_antigo_parcela_e_cupom(self):
        texto = "Midea Ecomaster 9000\nDe R$ 1.500\nPor R$ 1.899 ou 10x de R$ 189,90\nCupom R$ 800 OFF"
        self.assertIsNone(combina(texto, B9))

    def test_acima_do_teto_quente_frio_e_outra_capacidade(self):
        self.assertIsNone(combina("Midea Ecomaster 9000 Por R$ 1.651", B9))
        self.assertIsNone(combina("Midea Ecomaster 9000 quente/frio Por R$ 1.500", B9))
        self.assertIsNone(combina("Midea Ecomaster 12000 Por R$ 1.500", B9))
        self.assertIsNone(combina("Midea Ecomaster 19000 Por R$ 1.500", B9))

    def test_le_pagina_e_descarta_riscado(self):
        pagina = (
            '<div data-post="canal/10"><div class="tgme_widget_message_text js">Midea Ecomaster 9.000<br/>'
            '<s>De R$ 1.400</s><br/><b>Por R$ 1.599</b> <a href="https://meli.la/x">link</a></div>'
            '<time datetime="2026-12-28T23:00:00+00:00"></time></div>'
        )
        msg = extrair_mensagens(pagina)[0]
        self.assertEqual((msg["id"], msg["link"]), (10, "https://meli.la/x"))
        self.assertEqual(combina(msg["texto"], B9), 1599)

    def test_token_com_texto_junto(self):
        falso = "123456789:" + "A" * 35
        self.assertEqual(extrair_token(f"HTTP API:\n{falso}\n"), falso)


if __name__ == "__main__":
    unittest.main()
