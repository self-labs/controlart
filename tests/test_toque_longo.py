"""Toque longo: a tecla de keypad chega com 2 no quadro, em vez de 1.

O valor 2 vem de um fluxo de Node-RED que roda numa casa ha mais de um ano e
so aciona as cenas com ele. A sequencia de quadros de um toque longo ainda nao
foi capturada num modulo real, por isso os testes cobrem as duas: direto de 0
para 2, e passando por 1.
"""

from __future__ import annotations

import asyncio
import json
import unittest
from unittest import mock

from ha_falso import PACOTE, EscritorFalso, protocolo, relogio, sinais

MAC = "AA-BB-CC"
TECLA = 6
ALAVANCA = 2


def campos(tecla: int = 0, alavanca: int = 0) -> list[str]:
    entradas = ["0"] * 12
    entradas[TECLA - 1], entradas[ALAVANCA - 1] = str(tecla), str(alavanca)
    return entradas + ["0"] * 10


class ToqueLongo(unittest.TestCase):
    def setUp(self):
        sinais.clear()
        relogio.agora = 0.0
        self.eventos: list[str] = []
        envia = protocolo.async_dispatcher_send

        def anota(hass, sinal, *args):
            envia(hass, sinal, *args)
            if sinal == f"controlart_tecla_{MAC}_{TECLA}":
                self.eventos.extend(args)

        remendo = mock.patch.object(protocolo, "async_dispatcher_send", anota)
        remendo.start()
        self.addCleanup(remendo.stop)
        self.mod = protocolo.ModuloConexao(
            None, {"mac": MAC, "host": "x", "port": 4998, "name": "Teste", "keypad_inputs": [TECLA]}
        )

    def quadros(self, *teclas: int) -> list[str]:
        for valor in teclas:
            relogio.agora += 10.0
            self.mod._trata_setcmd(campos(valor))
        return self.eventos

    def test_direto_para_2(self):
        self.assertEqual(self.quadros(0, 2), ["long_press"])

    def test_passando_por_1(self):
        self.assertEqual(self.quadros(0, 1, 2), ["press", "long_press"])

    def test_segurar_nao_repete(self):
        self.assertEqual(self.quadros(0, 2, 2, 2), ["long_press"])

    def test_dois_toques_longos(self):
        self.assertEqual(self.quadros(0, 2, 0, 2), ["long_press", "long_press"])

    def test_de_2_para_1_nao_e_outro_toque(self):
        self.assertEqual(self.quadros(0, 2, 1, 0), ["long_press"])

    def test_toque_curto_como_antes(self):
        self.assertEqual(self.quadros(0, 1, 0, 1), ["press", "press"])

    def test_estado_ao_conectar_nao_e_toque(self):
        self.assertEqual(self.quadros(2), [])

    def test_quadro_de_limpeza_solta_a_tecla(self):
        self.quadros(0, 2)
        relogio.agora += 1.0
        self.mod._trata_setcmd(campos(0))
        self.assertEqual(self.mod.entradas[TECLA - 1], 0)
        self.assertEqual(self.quadros(2), ["long_press", "long_press"])

    def test_interruptor_com_2_conta_como_ligado_e_nao_gera_evento(self):
        self.mod._trata_setcmd(campos())
        relogio.agora += 10.0
        self.mod._trata_setcmd(campos(alavanca=2))
        self.assertTrue(self.mod.entradas[ALAVANCA - 1])
        self.assertEqual(self.eventos, [])
        self.assertNotIn(f"controlart_tecla_{MAC}_{ALAVANCA}", sinais)

    def test_os_dois_tipos_tem_traducao(self):
        for arquivo in ("strings.json", "translations/en.json", "translations/pt-BR.json"):
            textos = json.loads((PACOTE / arquivo).read_text(encoding="utf-8"))
            estados = textos["entity"]["event"]["tecla"]["state_attributes"]["event_type"]["state"]
            with self.subTest(arquivo=arquivo):
                self.assertEqual(set(estados), {"press", "long_press"})


class VigiaDepoisDoToqueLongo(unittest.IsolatedAsyncioTestCase):
    async def test_pede_o_estado_ate_soltar(self):
        with mock.patch.object(protocolo, "ESPERA_TECLA", 0.01):
            relogio.agora = 0.0
            mod = protocolo.ModuloConexao(
                None, {"mac": MAC, "host": "x", "port": 4998, "name": "T", "keypad_inputs": [TECLA]}
            )
            mod._trata_setcmd(campos())
            mod.conectado, mod._writer = True, EscritorFalso()
            relogio.agora = 10.0
            mod._trata_setcmd(campos(2))
            await asyncio.wait_for(mod._vigia, 1)
            pedidos = [x for x in mod._writer.enviado if x.startswith("mdcmd_getmd")]
            self.assertEqual(len(pedidos), protocolo.TENTATIVAS_TECLA)


if __name__ == "__main__":
    unittest.main()
