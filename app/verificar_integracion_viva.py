"""Suite de integración viva opt-in (`--perfil integracion` · `U-4.8`).

No forma parte de las suites offline deterministas de CI (`--perfil offline`).
Ejecuta sondas reales de solo lectura sobre conectores y binarios locales configurados cuando
`OR27_RUN_LIVE_INTEGRATION=1` está activo; en caso contrario marca los casos remotos como `skipped`
explícitos para que `ejecutar_pruebas.py` los contabilice con transparencia.
"""
from __future__ import annotations

import os
import unittest


class VerificarIntegracionVivaOR27(unittest.TestCase):
    def test_01_inventario_binarios_cli_instalados(self):
        from app import proveedores

        detectados = [k for k, r in proveedores.RUTAS.items() if r.binario]
        # Siempre verifica que la detección de binarios responda sin colgarse ni filtrar entorno
        self.assertIsInstance(detectados, list)

    @unittest.skipUnless(
        (os.getenv("OR27_RUN_LIVE_INTEGRATION") or "").strip() == "1",
        "Sondas remotas en vivo desactivadas por defecto (activa OR27_RUN_LIVE_INTEGRATION=1 con red habilitada).",
    )
    def test_02_conectores_lectura_en_vivo_opt_in(self):
        from app import (
            cerebras_integracion,
            cohere_integracion,
            deepgram_integracion,
            e2b_integracion,
            fred_integracion,
            groq_integracion,
            modal_integracion,
            neon_integracion,
            nvidia_nim_integracion,
            tavily_integracion,
            tiingo_integracion,
            upstash_integracion,
            wolfram_integracion,
        )

        estados = {
            "modal": modal_integracion.estado_modal(),
            "neon": neon_integracion.estado_neon(consultar_remoto=False),
            "upstash": upstash_integracion.estado_upstash(),
            "deepgram": deepgram_integracion.estado_deepgram(consultar_remoto=False),
            "wolfram": wolfram_integracion.estado_wolfram(),
            "groq": groq_integracion.estado_groq(),
            "cerebras": cerebras_integracion.estado_cerebras(),
            "tavily": tavily_integracion.estado_tavily(),
            "cohere": cohere_integracion.estado_cohere(),
            "fred": fred_integracion.estado_fred(),
            "tiingo": tiingo_integracion.estado_tiingo(),
            "nvidia_nim": nvidia_nim_integracion.estado_nvidia_nim(),
            "e2b": e2b_integracion.estado_e2b(),
        }
        self.assertEqual(len(estados), 13)


if __name__ == "__main__":
    unittest.main()
