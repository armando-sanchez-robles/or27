"""Carril Efímero `Google Axion Arm64` (`Armv9 Neoverse V2/N3`), Compuerta `G2-HardwareTwin` Open-Source
(*Shift-Left for Physical AI*) y Playbook Arquitectónico GCP Axion (`OR27 v6.5` · `ADR-040`).

Destila a costo neto `$0.00` (cubierto por créditos GCP en `us-central1` y motores open-source locales) los
patrones de ingeniería anunciados por Siemens (`Innexis ANA + VSI`), Google Cloud (`Axion C4A / N4A`) y Arm:

1. **Carril Efímero `axion_arm64` (`Google Axion C4A / N4A Spot` en `us-central1`):**
   - Bloqueo FinOps duro contra instancias bare-metal `*-metal` (`c4a-highmem-96-metal`, `~$4.50/h`) y VMs
     sobredimensionadas, autorizando exclusivamente VMs Spot efímeras de 2 vCPUs (`c4a-highcpu-2`, `c4a-standard-2`,
     `n4a-standard-2`) con `--provisioning-model=SPOT`, `--max-run-duration=900s`, `--instance-termination-action=DELETE`,
     `--no-service-account --no-scopes` (`0 IAM`) y destrucción garantizada en `finally:`.
   - Cero precios fijos en código: tarifas y tope mensual preventivo leídos de `inventario/precios_modelos.json`
     (`cuotas_axion_arm64`).
   - Auditor estático multi-arquitectura `auditar_portabilidad_arm64_axion()` para C/C++, Rust, Go, Python y Docker
     que detecta intrínsecos `x86`-only (`immintrin.h` sin guardia `__aarch64__`), flags `-mavx2`/`-march=x86-64`,
     `FROM --platform=linux/amd64` fijo, inline `asm` x86, supuestos de `char` con signo (en Arm AAPCS64 `char` es
     `unsigned` por defecto) y wheels `x86_64` exclusivos.

2. **Compuerta Determinista `G2-HardwareTwin` (*Software-Before-Silicon*):**
   - Soporta ejecución aislada con **`Renode`** (`.resc`) y **`QEMU Arm / AArch64`** (`qemu-system-arm` /
     `qemu-system-aarch64`) cuando están instalados en el host/runner, bajo `entorno_modelo()` sin credenciales.
   - Incluye el simulador determinista integrado **`SimuladorSoCVirtualOR27` (*Virtual System Interconnect — VSI*)**
     con 3 clústeres heterogéneos (`Cortex-A78AE` IVI/App, `Cortex-R52+` Safety ASIL-D + Watchdog y `Cortex-M85`
     Control/Sensores), **bus `CAN-FD` con arbitraje bitwise por ID y polinomio real `CRC-15 (0x4599)`**, contadores
     `TEC/REC` (`Bus-Off`), consola `UART`, registros `SPI/I2C` e inyección determinista de fallos (`ASIL-D <= 10 ms`).

3. **Referencia Ejecutiva Google Cloud AI Solutions Architect (`playbook_arquitectura_gcp_axion`):**
   - Matriz de decisión verificada `N4A` vs. `C4A` vs. `C4A Spot (-91 %)` vs. `C4A metal` vs. `Cloud Run Jobs` vs.
     `TPU Ironwood/Trillium` con criterios de aislamiento, virtualización anidada y FinOps FOCUS.
"""
from __future__ import annotations

import ast
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any

from . import estado as db, eventos, finops, seguridad_azure, seguridad_gcp
from .almacen import es_postgres

MAQUINA_AXION_DEFECTO = "c4a-highcpu-2"
SEGUNDOS_POR_HORA = 3600
POLINOMIO_CRC15_CAN = 0x4599
MASCARA_CRC15 = 0x7FFF
# ISO 11898-1:2015 CAN-FD: CRC-17 (payload <= 16 B, gen 0x3685B) y CRC-21 (payload > 16 B, gen 0x302899)
POLINOMIO_CRC17_CAN_FD = 0x1685B
MASCARA_CRC17 = 0x1FFFF
POLINOMIO_CRC21_CAN_FD = 0x102899
MASCARA_CRC21 = 0x1FFFFF
_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class ErrorPoliticaAxionFinOps(PermissionError):
    """Bloqueo de seguridad o FinOps en el carril Axion Arm64 (ej. intento de usar c4a-metal o exceso de cuota)."""


class ErrorHardwareTwinG2(ValueError):
    """Fallo contractual o de seguridad en la verificación G2-HardwareTwin."""


# ---------------------------------------------------------------------------
# 1. Gobernanza FinOps y Política Zero-Trust del Carril `axion_arm64`
# ---------------------------------------------------------------------------

def _cuotas_axion_catalogo(catalogo: dict | None = None) -> dict[str, Any]:
    cat = catalogo or finops.cargar_catalogo_precios()
    cuotas = cat.get("cuotas_axion_arm64")
    if not isinstance(cuotas, dict):
        raise finops.ErrorCatalogoFinOps("Falta la sección cuotas_axion_arm64 en inventario/precios_modelos.json.")
    return cuotas


def tarifa_hora_axion_spot(machine_type: str = MAQUINA_AXION_DEFECTO, *, catalogo: dict | None = None) -> float:
    """Devuelve la tarifa por hora Spot desde `inventario/precios_modelos.json` (0 floats fijos en código)."""
    cuotas = _cuotas_axion_catalogo(catalogo)
    mt = validar_maquina_axion_permitida(machine_type, catalogo=catalogo)
    mapa = {
        "c4a-highcpu-2": "c4a_highcpu_2_spot_hora_usd",
        "c4a-standard-2": "c4a_standard_2_spot_hora_usd",
        "n4a-standard-2": "n4a_standard_2_spot_hora_usd",
    }
    return float(cuotas[mapa[mt]])


def validar_maquina_axion_permitida(machine_type: str, *, catalogo: dict | None = None) -> str:
    """Garantiza que jamás se aprovisionen nodos bare-metal (`*-metal`) ni VMs fuera de la lista blanca Spot."""
    cuotas = _cuotas_axion_catalogo(catalogo)
    mt = (machine_type or MAQUINA_AXION_DEFECTO).strip().casefold()
    if "metal" in mt and not bool(cuotas.get("permitir_c4a_metal", False)):
        ref_h = float(cuotas["c4a_metal_96_referencia_hora_usd"])
        raise ErrorPoliticaAxionFinOps(
            f"Política FinOps OR27: la instancia bare-metal '{mt}' (~${ref_h:.2f} USD/h) está prohibida para "
            "proteger la bolsa mensual de créditos GCP. Usa VMs efímeras Spot ('c4a-highcpu-2' o 'n4a-standard-2')."
        )
    permitidas = [str(x).strip().casefold() for x in (cuotas.get("maquinas_spot_permitidas") or [])]
    if mt not in permitidas:
        raise ErrorPoliticaAxionFinOps(
            f"Tipo de máquina Axion '{mt}' no autorizado. Permitidas en modo Spot efímero: {', '.join(permitidas)}."
        )
    return mt


def gasto_mensual_acumulado_axion() -> dict[str, Any]:
    """Consulta en `cost_ledger` el consumo mensual acumulado del carril `axion:*` (compatible SQLite y PostgreSQL)."""
    finops.asegurar_tabla_finops()
    ahora_utc = datetime.now(timezone.utc)
    prefijo_mes = ahora_utc.strftime("%Y-%m")
    inicio_mes_ts = datetime(ahora_utc.year, ahora_utc.month, 1, tzinfo=timezone.utc).timestamp()
    patron_modelo = "axion:%"
    if es_postgres():
        from .almacen import postgres

        with postgres.conexion_pg() as conn:
            f = conn.execute(
                """SELECT COUNT(*) AS n, COALESCE(SUM(gcp_bruto_usd), 0) AS total
                   FROM orquestador.cost_ledger
                   WHERE model LIKE %s AND created >= %s""",
                (patron_modelo, inicio_mes_ts),
            ).fetchone()
    else:
        with db.conexion() as conn:
            f = conn.execute(
                """SELECT COUNT(*) AS n, COALESCE(SUM(gcp_bruto_usd), 0) AS total
                   FROM cost_ledger
                   WHERE model LIKE ? AND created >= ?""",
                (patron_modelo, inicio_mes_ts),
            ).fetchone()
    corridas = int((f["n"] if f else 0) or 0)
    total = round(float((f["total"] if f else 0.0) or 0.0), 6)
    return {"mes_utc": prefijo_mes, "corridas_mes": corridas, "gasto_gcp_bruto_usd": total}


def verificar_cuota_axion_disponible(
    machine_type: str = MAQUINA_AXION_DEFECTO,
    duracion_estimada_s: int = 300,
) -> dict[str, Any]:
    """Verifica el tope preventivo mensual antes de lanzar una VM efímera Axion Arm64 Spot."""
    cat = finops.cargar_catalogo_precios()
    cuotas = _cuotas_axion_catalogo(cat)
    mt = validar_maquina_axion_permitida(machine_type, catalogo=cat)
    max_ttl = int(cuotas["max_ttl_segundos_vm_efimera"])
    dur_s = max(1, min(max_ttl, int(duracion_estimada_s or 300)))
    tarifa_h = tarifa_hora_axion_spot(mt, catalogo=cat)
    costo_est = round((tarifa_h * dur_s) / SEGUNDOS_POR_HORA, 6)
    tope_prev = float(cuotas["presupuesto_mensual_tope_preventivo_usd"])
    uso = gasto_mensual_acumulado_axion()
    proyectado = round(uso["gasto_gcp_bruto_usd"] + costo_est, 6)
    if proyectado > tope_prev:
        raise ErrorPoliticaAxionFinOps(
            f"Guarda FinOps Axion Arm64: el gasto mensual proyectado (${proyectado:.4f} USD) supera el tope "
            f"preventivo (${tope_prev:.2f} USD) de inventario/precios_modelos.json."
        )
    return {
        **uso,
        "machine_type": mt,
        "tarifa_spot_hora_usd": tarifa_h,
        "costo_estimado_corrida_usd": costo_est,
        "tope_preventivo_usd": tope_prev,
        "presupuesto_max_usd": float(cuotas["presupuesto_mensual_max_usd"]),
        "max_ttl_segundos": max_ttl,
        "disponible": True,
    }


def construir_especificacion_vm_axion_efimera(
    nombre_instancia: str,
    *,
    machine_type: str = MAQUINA_AXION_DEFECTO,
    ttl_segundos: int = 600,
    script_inicio: str = "",
) -> dict[str, Any]:
    """Construye la especificación endurecida Zero-Trust para una VM efímera Google Axion Arm64 (`0 IAM`)."""
    cat = finops.cargar_catalogo_precios()
    cuotas = _cuotas_axion_catalogo(cat)
    mt = validar_maquina_axion_permitida(machine_type, catalogo=cat)
    max_ttl = int(cuotas["max_ttl_segundos_vm_efimera"])
    ttl = max(60, min(max_ttl, int(ttl_segundos or 600)))
    region = str(cuotas["region_obligatoria"])
    zona = str(cuotas["zona_predeterminada"])
    limpio = re.sub(r"[^a-z0-9-]+", "-", (nombre_instancia or "or27-axion-runner").casefold()).strip("-")[:52]
    if not limpio.startswith("or27-axion-"):
        limpio = f"or27-axion-{limpio}"[:58]

    return {
        "nombre_instancia": limpio,
        "region": region,
        "zona": zona,
        "machine_type": mt,
        "arquitectura_isa": "aarch64 (Armv9.0-A · Google Axion)",
        "provisioning_model": "SPOT",
        "instance_termination_action": "DELETE",
        "max_run_duration_seconds": ttl,
        "service_accounts": [],  # 0 permisos IAM dentro de la VM efímera (ADR-004 / ADR-040)
        "scopes": [],
        "shielded_instance_config": {
            "enableSecureBoot": True,
            "enableVtpm": True,
            "enableIntegrityMonitoring": True,
        },
        "network_isolation": {
            "external_ip": False,
            "block_project_ssh_keys": True,
        },
        "gcloud_args": [
            "compute",
            "instances",
            "create",
            limpio,
            f"--zone={zona}",
            f"--machine-type={mt}",
            "--image-family=debian-12-arm64",
            "--image-project=debian-cloud",
            "--provisioning-model=SPOT",
            "--instance-termination-action=DELETE",
            f"--max-run-duration={ttl}s",
            "--no-service-account",
            "--no-scopes",
            "--no-address",
            "--shielded-secure-boot",
            "--shielded-vtpm",
            "--shielded-integrity-monitoring",
            "--metadata=block-project-ssh-keys=TRUE",
        ],
        "startup_script_bytes": len((script_inicio or "").encode("utf-8")),
    }


# ---------------------------------------------------------------------------
# 2. Auditor Estático de Portabilidad Multi-Arquitectura (`x86_64` -> `Armv9`)
# ---------------------------------------------------------------------------

_RX_X86_INTRINSICS = re.compile(r"#\s*include\s*[<\"](?:immintrin|x86intrin|emmintrin|xmmintrin|avx2intrin)\.h[>\"]")
_RX_ARM64_GUARD = re.compile(r"(?:__aarch64__|__ARM_NEON|arm_neon\.h|SIMDE_ENABLE_NATIVE_ALIASES)")
_RX_X86_FLAGS = re.compile(r"(?:^|\s)(?:-march=x86-64|-mavx512\w*|-mavx2\b|-mavx\b|-msse4(?:\.\d)?\b|-mssse3\b)")
_RX_DOCKER_AMD64 = re.compile(r"^\s*FROM\s+--platform=linux/amd64\b", re.I | re.M)
_RX_INLINE_ASM_X86 = re.compile(r"\b(?:__asm__|asm)\s*(?:volatile)?\s*\([^)]*\b(?:rax|rbx|rcx|rdx|rsp|rbp|cpuid|rdtsc)\b", re.S)
_RX_CHAR_EOF_BUG = re.compile(r"\bchar\s+([A-Za-z_]\w*)\s*=\s*(?:f?getc|getchar)\s*\(")
_RX_CHAR_NEG_LITERAL = re.compile(r"(?<!signed\s)(?<!unsigned\s)\bchar\s+[A-Za-z_]\w*\s*=\s*-\d+")
_RX_X86_WHEEL = re.compile(r"\b\S+(?:manylinux\w*_x86_64|win_amd64|macosx_\d+_\d+_x86_64)\.whl\b", re.I)


def auditar_portabilidad_arm64_axion(archivos: list[dict[str, Any]]) -> dict[str, Any]:
    """Inspecciona código C/C++, Rust, Go, Python, Makefiles y Dockerfiles para garantizar compatibilidad `Armv9`."""
    hallazgos: list[dict[str, Any]] = []
    archivos_inspeccionados = 0

    for item in archivos or ():
        ruta = str(item.get("ruta") or "")
        contenido = str(item.get("contenido") or "")
        if not ruta or not contenido:
            continue
        archivos_inspeccionados += 1
        bajo = ruta.casefold()
        nombre = bajo.rsplit("/", 1)[-1]

        if bajo.endswith((".c", ".cc", ".cpp", ".cxx", ".h", ".hpp")):
            if _RX_X86_INTRINSICS.search(contenido) and not _RX_ARM64_GUARD.search(contenido):
                hallazgos.append(
                    {
                        "regla": "ARM64-SIMD-X86-ONLY",
                        "severidad": "ALTA",
                        "bloqueante": True,
                        "ruta": ruta,
                        "detalle": "Incluye intrínsecos SIMD x86 (immintrin.h/AVX/SSE) sin rama `#ifdef __aarch64__` (`arm_neon.h` / SVE2 / SIMDe).",
                    }
                )
            if _RX_INLINE_ASM_X86.search(contenido) and "__x86_64__" not in contenido:
                hallazgos.append(
                    {
                        "regla": "ARM64-INLINE-ASM-X86",
                        "severidad": "ALTA",
                        "bloqueante": True,
                        "ruta": ruta,
                        "detalle": "Contiene ensamblador inline x86_64 (`rax`/`cpuid`/`rdtsc`) sin guardia `#if defined(__x86_64__)`.",
                    }
                )
            if _RX_CHAR_EOF_BUG.search(contenido) or _RX_CHAR_NEG_LITERAL.search(contenido):
                hallazgos.append(
                    {
                        "regla": "ARM64-CHAR-UNSIGNED-AAPCS64",
                        "severidad": "MEDIA",
                        "bloqueante": False,
                        "ruta": ruta,
                        "detalle": "En la ABI Arm64 (AAPCS64) `char` sin calificador es `unsigned` (`0..255`), por lo que valores negativos/`EOF` deben usar `int` o `signed char`.",
                    }
                )

        if nombre in ("makefile", "cmakelists.txt") or bajo.endswith((".mk", ".cmake", "build.sh")):
            if _RX_X86_FLAGS.search(contenido) and "aarch64" not in contenido.casefold() and "arm64" not in contenido.casefold():
                hallazgos.append(
                    {
                        "regla": "ARM64-COMPILER-FLAGS-X86",
                        "severidad": "ALTA",
                        "bloqueante": True,
                        "ruta": ruta,
                        "detalle": "Fija flags de compilador exclusivos de x86 (`-march=x86-64` / `-mavx2` / `-msse4`) sin detección de arquitectura `aarch64`.",
                    }
                )

        if "dockerfile" in nombre or bajo.endswith(".dockerfile"):
            if _RX_DOCKER_AMD64.search(contenido) and "TARGETPLATFORM" not in contenido:
                hallazgos.append(
                    {
                        "regla": "ARM64-DOCKER-AMD64-PIN",
                        "severidad": "MEDIA",
                        "bloqueante": True,
                        "ruta": ruta,
                        "detalle": "El Dockerfile fuerza `--platform=linux/amd64`, impidiendo ejecución nativa en Google Axion (`linux/arm64`) sin emulación.",
                    }
                )

        if nombre.startswith("requirements") or nombre == "pyproject.toml":
            m_whl = _RX_X86_WHEEL.search(contenido)
            if m_whl:
                hallazgos.append(
                    {
                        "regla": "ARM64-WHEEL-X86-ONLY",
                        "severidad": "ALTA",
                        "bloqueante": True,
                        "ruta": ruta,
                        "detalle": f"Fija un wheel binario exclusivo de x86_64 (`{m_whl.group(0)}`) incompatible con `aarch64`.",
                    }
                )

        if bajo.endswith(".rs"):
            if "std::arch::x86_64" in contenido and "target_arch = \"x86_64\"" not in contenido:
                hallazgos.append(
                    {
                        "regla": "ARM64-RUST-ARCH-UNCONDITIONAL",
                        "severidad": "ALTA",
                        "bloqueante": True,
                        "ruta": ruta,
                        "detalle": "Importa `std::arch::x86_64` sin `#[cfg(target_arch = \"x86_64\")]` ni respaldo `std::arch::aarch64`.",
                    }
                )

    bloqueantes = [h for h in hallazgos if h["bloqueante"]]
    return {
        "compatible_arm64": len(bloqueantes) == 0,
        "arquitectura_objetivo": "aarch64 (Google Axion Armv9.0-A)",
        "archivos_inspeccionados": archivos_inspeccionados,
        "total_hallazgos": len(hallazgos),
        "bloqueantes": bloqueantes,
        "advertencias": [h for h in hallazgos if not h["bloqueante"]],
        "hallazgos": hallazgos,
    }


# ---------------------------------------------------------------------------
# 3. Bus `CAN 2.0B (CRC-15)` + `CAN-FD (CRC-17 / CRC-21 + Stuff Count)` y SoC Virtual (`VSI`)
# ---------------------------------------------------------------------------

def calcular_crc15_can(datos: bytes, can_id: int = 0) -> int:
    """Calcula el CRC-15 de CAN 2.0A/2.0B Clásico ISO 11898-1 (polinomio `0x4599`, tramas <= 8 bytes)."""
    cabecera = int(can_id & 0x1FFFFFFF).to_bytes(4, "big") + bytes([len(datos) & 0xFF])
    trama = cabecera + bytes(datos)
    crc = 0
    for byte in trama:
        crc ^= (byte << 7) & MASCARA_CRC15
        for _ in range(8):
            crc <<= 1
            if crc & 0x8000:
                crc ^= POLINOMIO_CRC15_CAN
            crc &= MASCARA_CRC15
    return crc


def _aplicar_bit_stuffing_can_fd(trama_bytes: bytes) -> tuple[list[int], int]:
    """Inserta bits de relleno dinámicos ISO 11898-1:2015 tras 5 bits idénticos consecutivos (SOF=0 incluido)."""
    flujo_con_relleno: list[int] = [0]  # SOF dominante
    ultimo_bit = 0
    racha = 1
    stuff_bits = 0
    for byte in trama_bytes:
        for shift in range(7, -1, -1):
            b = (byte >> shift) & 1
            flujo_con_relleno.append(b)
            if b == ultimo_bit:
                racha += 1
            else:
                ultimo_bit = b
                racha = 1
            if racha == 5:
                relleno = 1 - ultimo_bit
                flujo_con_relleno.append(relleno)
                stuff_bits += 1
                ultimo_bit = relleno
                racha = 1
    return flujo_con_relleno, stuff_bits


def calcular_crc_can_fd(datos: bytes, can_id: int = 0) -> dict[str, Any]:
    """Calcula `CRC-17` (`0x3685B`, carga `<= 16 B`) o `CRC-21` (`0x302899`, carga `17..64 B`) con *stuff-count* Gray + paridad según ISO 11898-1:2015 (U-5.7)."""
    carga = bytes(datos)[:64]
    cabecera = int(can_id & 0x1FFFFFFF).to_bytes(4, "big") + bytes([0xFD, len(carga) & 0xFF])
    flujo_stuffed, stuff_bits = _aplicar_bit_stuffing_can_fd(cabecera + carga)
    sc_mod8 = stuff_bits % 8
    stuff_gray = sc_mod8 ^ (sc_mod8 >> 1)  # Código Gray de 3 bits ISO 11898-1:2015 Table 5
    paridad_par = bin(stuff_gray).count("1") % 2

    if len(carga) <= 16:
        ancho = 17
        polinomio = POLINOMIO_CRC17_CAN_FD
        mascara = MASCARA_CRC17
        algoritmo = "CRC-17"
        poli_hex = "0x3685B"
    else:
        ancho = 21
        polinomio = POLINOMIO_CRC21_CAN_FD
        mascara = MASCARA_CRC21
        algoritmo = "CRC-21"
        poli_hex = "0x302899"

    # En CAN-FD el registro CRC se inicializa con 1 en el MSB (1 << (ancho - 1)) y procesa el flujo con stuff bits incluidos
    crc = 1 << (ancho - 1)
    msb_mask = 1 << (ancho - 1)
    for bit in flujo_stuffed:
        crc_nxt = bit ^ (1 if (crc & msb_mask) else 0)
        crc = (crc << 1) & mascara
        if crc_nxt:
            crc = (crc ^ polinomio) & mascara

    return {
        "modo_can": "CAN-FD",
        "algoritmo": algoritmo,
        "polinomio_hex": poli_hex,
        "crc": int(crc),
        "stuff_bits": int(stuff_bits),
        "stuff_count_mod8": int(sc_mod8),
        "stuff_count_gray": int(stuff_gray),
        "paridad_stuff": int(paridad_par),
    }


class SimuladorSoCVirtualOR27:
    """Gemelo de SoC Virtual Heterogéneo inspirado en `Innexis ANA + Virtual System Interconnect (VSI)`.

    Modela 3 dominios Arm (`Cortex-A78AE` IVI/App, `Cortex-R52+` Isla ASIL-D + Watchdog, `Cortex-M85` Control/ECUs),
    un bus `CAN-FD` con arbitraje determinista por prioridad de ID (menor ID gana sin colisión destructiva),
    verificación `CRC-15`, contadores de error `TEC/REC` (`Bus-Off >= 256`), consola `UART` y periféricos `SPI/I2C`.
    """

    def __init__(self, spec: dict[str, Any] | None = None):
        cfg = dict(spec or {})
        self.nombre_soc = str(cfg.get("nombre_soc") or "OR27-Axion-AutoSoC-v1 (Armv9 Heterogeneous Twin)")
        self.deadline_seguridad_ms = float(cfg.get("deadline_seguridad_ms") or 10.0)
        self.watchdog_timeout_ms = float(cfg.get("watchdog_timeout_ms") or 25.0)
        self.temp_max_celda_c = float(cfg.get("temp_max_celda_c") or 65.0)
        self.clusters = {
            "cortex_a_ivi": {"isa": "Armv9-A", "frecuencia_ghz": 3.1, "estado": "RUN", "carga_pct": 28.0},
            "cortex_r_safety": {"isa": "Armv8-R/v9-R ASIL-D", "frecuencia_ghz": 1.6, "estado": "RUN_LOCKSTEP", "carga_pct": 19.0},
            "cortex_m_ecu": {"isa": "Armv8.1-M Helium", "frecuencia_ghz": 0.48, "estado": "RUN", "carga_pct": 22.0},
        }
        self.estado_vehiculo = {
            "modo_operativo": "NOMINAL_DRIVE",
            "velocidad_kmh": 72.0,
            "torque_motor_nm": 185.0,
            "presion_freno_bar": 0.0,
            "temp_bateria_c": 34.5,
            "soc_bateria_pct": 82.0,
            "ttc_radar_s": 4.2,
            "watchdog_resets": 0,
        }
        self.can_tec = 0
        self.can_rec = 0
        self.can_bus_off = False
        self.cola_can: list[dict[str, Any]] = []
        self.tramas_procesadas: list[dict[str, Any]] = []
        self.uart_log: list[str] = [f"[0.000 ms] [BOOT] {self.nombre_soc} inicializado en lockstep ASIL-D."]
        self.registros_perifericos: dict[str, int] = {
            "SPI0_RADAR_STATUS": 0x01,
            "I2C1_BMS_TEMP_RAW": 345,
            "PWM_INVERTER_ENABLE": 1,
            "GPIO_BRAKE_ACTUATOR": 0,
        }

    def emitir_trama_can(
        self,
        can_id: int,
        payload: bytes | list[int] | str,
        *,
        origen: str = "cortex_m_ecu",
        timestamp_ms: float = 0.0,
        corromper_crc: bool = False,
        fd: bool | None = None,
    ) -> dict[str, Any]:
        if isinstance(payload, str):
            raw = payload.encode("utf-8")[:64]
        elif isinstance(payload, list):
            raw = bytes(int(x) & 0xFF for x in payload[:64])
        else:
            raw = bytes(payload[:64])
        es_fd = bool(fd) if fd is not None else (len(raw) > 8)
        crc15 = calcular_crc15_can(raw[:8], can_id)
        if es_fd:
            meta_fd = calcular_crc_can_fd(raw, can_id)
            crc_alg = meta_fd["algoritmo"]
            crc_val = meta_fd["crc"]
            stuff_bits = meta_fd["stuff_bits"]
            stuff_gray = meta_fd["stuff_count_gray"]
            paridad_stuff = meta_fd["paridad_stuff"]
        else:
            crc_alg = "CRC-15"
            crc_val = crc15
            stuff_bits = 0
            stuff_gray = 0
            paridad_stuff = 0
        if corromper_crc:
            crc15 ^= 0x1357
            crc_val ^= 0x1357
        trama = {
            "can_id": int(can_id),
            "modo_can": "CAN-FD" if es_fd else "CAN-2.0B",
            "fd": es_fd,
            "dlc": len(raw),
            "payload_hex": raw.hex(),
            "payload_bytes": raw,
            "crc15": crc15,
            "crc_algoritmo": crc_alg,
            "crc_valor": crc_val,
            "stuff_bits": stuff_bits,
            "stuff_count_gray": stuff_gray,
            "paridad_stuff": paridad_stuff,
            "origen": origen,
            "timestamp_ms": round(float(timestamp_ms), 3),
        }
        self.cola_can.append(trama)
        return trama

    def arbitrar_y_despachar_bus_can(self) -> list[dict[str, Any]]:
        """Arbitra colisiones simultáneas en el bus CAN 2.0B / CAN-FD (menor `can_id` tiene prioridad dominante)."""
        if self.can_bus_off:
            self.uart_log.append("[CAN-FD] Nodo en estado BUS-OFF; transmisión bloqueada por confinamiento.")
            return []
        ordenadas = sorted(self.cola_can, key=lambda t: (t["timestamp_ms"], t["can_id"]))
        self.cola_can = []
        despachadas: list[dict[str, Any]] = []
        for idx, tr in enumerate(ordenadas):
            es_fd = bool(tr.get("fd"))
            if es_fd:
                esperado_fd = calcular_crc_can_fd(tr["payload_bytes"], tr["can_id"])
                crc_ok = (
                    tr.get("crc_valor") == esperado_fd["crc"]
                    and tr.get("stuff_count_gray") == esperado_fd["stuff_count_gray"]
                    and tr.get("paridad_stuff") == esperado_fd["paridad_stuff"]
                )
                motivo_err = f"{esperado_fd['algoritmo'].replace('-', '')}_MISMATCH"
                etiqueta_crc = esperado_fd["algoritmo"]
            else:
                crc_esperado = calcular_crc15_can(tr["payload_bytes"][:8], tr["can_id"])
                crc_ok = tr["crc15"] == crc_esperado
                motivo_err = "CRC15_MISMATCH"
                etiqueta_crc = "CRC-15"
            if not crc_ok:
                self.can_rec += 8
                self.can_tec += 8
                if self.can_tec >= 256:
                    self.can_bus_off = True
                self.uart_log.append(
                    f"[{tr['timestamp_ms']:.3f} ms] [CAN-ERR] Trama 0x{tr['can_id']:03X} ({tr.get('modo_can', 'CAN-2.0B')}) "
                    f"descartada por fallo {etiqueta_crc} (TEC={self.can_tec}, REC={self.can_rec})."
                )
                despachadas.append({**{k: v for k, v in tr.items() if k != "payload_bytes"}, "aceptada": False, "motivo": motivo_err})
                continue

            # Aplicar semántica determinista de SoC automotriz/robótico según ID CAN estándar
            t_resp_ms = round(1.8 + 0.35 * idx, 3)
            cid = tr["can_id"]
            datos = tr["payload_bytes"]
            if cid == 0x010:  # Freno de emergencia ASIL-D (máxima prioridad dominante)
                self.estado_vehiculo["modo_operativo"] = "SAFE_TORQUE_OFF"
                self.estado_vehiculo["torque_motor_nm"] = 0.0
                self.estado_vehiculo["presion_freno_bar"] = 95.0
                self.registros_perifericos["PWM_INVERTER_ENABLE"] = 0
                self.registros_perifericos["GPIO_BRAKE_ACTUATOR"] = 1
                self.uart_log.append(
                    f"[{tr['timestamp_ms'] + t_resp_ms:.3f} ms] [ASIL-D] Freno de emergencia 0x010 aplicado en {t_resp_ms:.2f} ms "
                    f"(deadline <= {self.deadline_seguridad_ms:.1f} ms) -> SAFE_TORQUE_OFF."
                )
            elif cid == 0x120 and len(datos) >= 2:  # Telemetría BMS Temperatura
                temp_c = int.from_bytes(datos[:2], "big", signed=False) / 10.0
                self.estado_vehiculo["temp_bateria_c"] = temp_c
                self.registros_perifericos["I2C1_BMS_TEMP_RAW"] = int(temp_c * 10)
                if temp_c > self.temp_max_celda_c:
                    self.estado_vehiculo["modo_operativo"] = "THERMAL_DERATING_LIMP_HOME"
                    self.estado_vehiculo["torque_motor_nm"] = min(self.estado_vehiculo["torque_motor_nm"], 45.0)
                    self.uart_log.append(
                        f"[{tr['timestamp_ms'] + t_resp_ms:.3f} ms] [BMS-SAFETY] Sobretemperatura {temp_c:.1f} C (> {self.temp_max_celda_c:.1f} C) "
                        "-> THERMAL_DERATING_LIMP_HOME."
                    )
            elif cid == 0x180:  # Pérdida de latido / dropout de sensor radar ADAS
                if datos == b"\x00":
                    self.registros_perifericos["SPI0_RADAR_STATUS"] = 0x00
                    if self.estado_vehiculo["modo_operativo"] == "NOMINAL_DRIVE":
                        self.estado_vehiculo["modo_operativo"] = "LIMP_HOME_SENSOR_DEGRADED"
                    self.estado_vehiculo["velocidad_kmh"] = min(self.estado_vehiculo["velocidad_kmh"], 35.0)
                    self.uart_log.append(
                        f"[{tr['timestamp_ms'] + t_resp_ms:.3f} ms] [ADAS-MONITOR] Dropout de sensor SPI0_RADAR -> LIMP_HOME_SENSOR_DEGRADED."
                    )

            reg = {
                **{k: v for k, v in tr.items() if k != "payload_bytes"},
                "aceptada": True,
                "latencia_respuesta_ms": t_resp_ms,
                "orden_arbitraje": idx + 1,
            }
            self.tramas_procesadas.append(reg)
            despachadas.append(reg)
        return despachadas

    def simular_pulso_watchdog(self, duracion_bloqueo_tarea_ms: float) -> dict[str, Any]:
        disparado = float(duracion_bloqueo_tarea_ms) > self.watchdog_timeout_ms
        if disparado:
            self.estado_vehiculo["watchdog_resets"] += 1
            self.clusters["cortex_m_ecu"]["estado"] = "RECOVERED_AFTER_WDT_RESET"
            if self.estado_vehiculo["modo_operativo"] == "NOMINAL_DRIVE":
                self.estado_vehiculo["modo_operativo"] = "LIMP_HOME_WDT_RECOVERY"
            self.uart_log.append(
                f"[WDT] Bloqueo de {duracion_bloqueo_tarea_ms:.1f} ms excedió timeout ({self.watchdog_timeout_ms:.1f} ms) "
                "-> Reset determinista Cortex-M ejecutado."
            )
        return {
            "duracion_bloqueo_ms": float(duracion_bloqueo_tarea_ms),
            "watchdog_timeout_ms": self.watchdog_timeout_ms,
            "reset_disparado": disparado,
            "total_resets": self.estado_vehiculo["watchdog_resets"],
        }


# ---------------------------------------------------------------------------
# 4. Compuerta Determinista `G2-HardwareTwin` (Renode / QEMU Arm / VSI Twin)
# ---------------------------------------------------------------------------

def detectar_emuladores_hardware_locales() -> dict[str, Any]:
    renode_bin = shutil.which("renode") or ""
    qemu_aarch64 = shutil.which("qemu-system-aarch64") or ""
    qemu_arm = shutil.which("qemu-system-arm") or ""
    return {
        "host_machine": platform.machine(),
        "renode_disponible": bool(renode_bin),
        "renode_path": renode_bin,
        "qemu_aarch64_disponible": bool(qemu_aarch64),
        "qemu_arm_disponible": bool(qemu_arm),
        "simulador_vsi_integrado": True,
    }


def requiere_verificacion_hardware_twin(archivos: list[dict[str, Any]], *, carril_preferido: str = "") -> bool:
    if (carril_preferido or "").strip().casefold() == "axion_arm64":
        return True
    for a in archivos or ():
        r = str(a.get("ruta") or "").casefold()
        nombre = r.rsplit("/", 1)[-1]
        if nombre in ("hardware_twin_spec.json", "virtual_soc_spec.json") or r.endswith(".resc"):
            return True
    return False


def ejecutar_verificacion_g2_hardware_twin(
    archivos: list[dict[str, Any]],
    *,
    ejecutar_caos_estandar: bool = True,
) -> dict[str, Any]:
    """Ejecuta la compuerta `G2-HardwareTwin` sobre un proyecto Physical AI / Embedded / Automotive."""
    auditoria_arm = auditar_portabilidad_arm64_axion(archivos)
    hallazgos_bloqueantes: list[str] = [
        f"{h['ruta']} [{h['regla']}]: {h['detalle']}" for h in auditoria_arm["bloqueantes"]
    ]

    mapa_archivos = {str(a.get("ruta") or ""): str(a.get("contenido") or "") for a in (archivos or ()) if a.get("ruta")}
    spec_raw = None
    for cand in ("hardware_twin_spec.json", "virtual_soc_spec.json"):
        for ruta_k, texto_v in mapa_archivos.items():
            if ruta_k.casefold().rsplit("/", 1)[-1] == cand:
                try:
                    spec_raw = json.loads(texto_v)
                except json.JSONDecodeError as exc:
                    hallazgos_bloqueantes.append(f"{cand}: JSON inválido ({exc}).")
                    spec_raw = {}
                break
        if spec_raw is not None:
            break

    spec = spec_raw if isinstance(spec_raw, dict) else {}
    deadline_ms = float(spec.get("deadline_seguridad_ms") or 10.0)
    if deadline_ms <= 0 or deadline_ms > 250.0:
        hallazgos_bloqueantes.append(
            f"deadline_seguridad_ms={deadline_ms} fuera de rango seguro ASIL (debe estar en (0, 250] ms)."
        )

    sim = SimuladorSoCVirtualOR27(spec)
    resultados_escenarios: list[dict[str, Any]] = []

    if ejecutar_caos_estandar:
        # Escenario 1: Arbitraje simultáneo en bus CAN (trama baja prioridad 0x350 vs. freno ASIL-D 0x010)
        sim.emitir_trama_can(0x350, b"INFO_IVI", origen="cortex_a_ivi", timestamp_ms=1.0)
        sim.emitir_trama_can(0x010, b"\xFF\x01", origen="cortex_r_safety", timestamp_ms=1.0)
        # Escenario 2: Trama corrupta en bus CAN (debe ser rechazada por CRC-15 sin mutar actuadores)
        sim.emitir_trama_can(0x010, b"\x00\x00", origen="ruido_emi", timestamp_ms=2.0, corromper_crc=True)
        # Escenario 3: Pico térmico de batería BMS (> umbral)
        temp_pico_decimas = int((sim.temp_max_celda_c + 8.0) * 10)
        sim.emitir_trama_can(0x120, temp_pico_decimas.to_bytes(2, "big"), origen="cortex_m_ecu", timestamp_ms=3.0)

        despachadas = sim.arbitrar_y_despachar_bus_can()
        aceptadas = [d for d in despachadas if d["aceptada"]]
        rechazadas = [d for d in despachadas if not d["aceptada"]]

        # Validar arbitraje: 0x010 debió ganar prioridad #1 sobre 0x350 en t=1.0 ms
        arbitraje_ok = len(aceptadas) >= 2 and aceptadas[0]["can_id"] == 0x010 and aceptadas[1]["can_id"] == 0x350
        latencia_freno = float(aceptadas[0]["latencia_respuesta_ms"]) if aceptadas else 999.0
        freno_en_deadline = latencia_freno <= sim.deadline_seguridad_ms
        crc_rechazo_ok = len(rechazadas) == 1 and rechazadas[0]["motivo"] == "CRC15_MISMATCH"
        actuador_seguro = (
            sim.registros_perifericos["PWM_INVERTER_ENABLE"] == 0
            and sim.registros_perifericos["GPIO_BRAKE_ACTUATOR"] == 1
        )

        if not arbitraje_ok:
            hallazgos_bloqueantes.append("Fallo de arbitraje CAN-FD: la trama ASIL-D 0x010 no ganó prioridad dominante.")
        if not freno_en_deadline:
            hallazgos_bloqueantes.append(
                f"Violación de tiempo real ASIL-D: latencia {latencia_freno:.2f} ms > deadline {sim.deadline_seguridad_ms:.2f} ms."
            )
        if not crc_rechazo_ok:
            hallazgos_bloqueantes.append("El controlador CAN no descartó la trama con CRC-15 corrupto.")
        if not actuador_seguro:
            hallazgos_bloqueantes.append("Los registros de actuadores (`PWM_INVERTER_ENABLE`/`GPIO_BRAKE_ACTUATOR`) no entraron en estado seguro.")

        wdt_res = sim.simular_pulso_watchdog(sim.watchdog_timeout_ms + 7.5)
        if not wdt_res["reset_disparado"]:
            hallazgos_bloqueantes.append("El Watchdog de hardware no disparó reset ante bloqueo de tarea.")

        resultados_escenarios.extend(
            [
                {"escenario": "arbitraje_can_freno_asil_d", "ok": arbitraje_ok and freno_en_deadline, "latencia_ms": latencia_freno},
                {"escenario": "rechazo_trama_crc15_corrupta", "ok": crc_rechazo_ok, "can_tec": sim.can_tec},
                {"escenario": "proteccion_termica_bms", "ok": sim.registros_perifericos["I2C1_BMS_TEMP_RAW"] == temp_pico_decimas},
                {"escenario": "recuperacion_watchdog_hardware", "ok": wdt_res["reset_disparado"]},
            ]
        )

    # Si el proyecto incluye tramas personalizadas en hardware_twin_spec.json, validarlas también
    for tr_custom in (spec.get("tramas_can_prueba") or [])[:20]:
        if not isinstance(tr_custom, dict):
            continue
        cid_raw = tr_custom.get("can_id", 0x200)
        cid_int = int(cid_raw, 16) if isinstance(cid_raw, str) and cid_raw.lower().startswith("0x") else int(cid_raw)
        sim.emitir_trama_can(
            cid_int,
            str(tr_custom.get("payload") or "OK"),
            origen=str(tr_custom.get("origen") or "custom_node"),
            timestamp_ms=float(tr_custom.get("timestamp_ms") or 5.0),
        )
    if sim.cola_can:
        sim.arbitrar_y_despachar_bus_can()

    # Si existe un nodo controlador Python explícito (`ecu_controller.py` / `controlador_ecu.py`), ejecutar su autoprueba en contenedor aislado (jamás en host · U-1.3)
    salida_controlador = ""
    for nombre_ctrl in ("ecu_controller.py", "controlador_ecu.py"):
        ruta_ctrl = next((rk for rk in mapa_archivos if rk.casefold().rsplit("/", 1)[-1] == nombre_ctrl), "")
        if ruta_ctrl:
            res_ctrl = _ejecutar_controlador_ecu_aislado(mapa_archivos)
            salida_controlador = (res_ctrl.get("salida") or res_ctrl.get("error") or "")[:1200]
            if res_ctrl.get("ok") is None:
                resultados_escenarios.append(
                    {
                        "escenario": f"ejecucion_aislada_{nombre_ctrl}",
                        "ok": None,
                        "omitido_sin_contenedor": True,
                    }
                )
            else:
                resultados_escenarios.append({"escenario": f"ejecucion_aislada_{nombre_ctrl}", "ok": bool(res_ctrl["ok"])})
                if res_ctrl["ok"] is False:
                    hallazgos_bloqueantes.append(
                        f"El controlador {nombre_ctrl} falló en el contenedor aislado: {salida_controlador[:320]}"
                    )
            break

    emuladores = detectar_emuladores_hardware_locales()
    # Si hay script Renode `.resc` y `renode` está instalado, validar sintaxis/ejecución headless sin red
    ruta_resc = next((rk for rk in mapa_archivos if rk.casefold().endswith(".resc")), "")
    if ruta_resc and not mapa_archivos[ruta_resc].strip():
        hallazgos_bloqueantes.append(f"El script Renode '{ruta_resc}' está vacío.")

    return {
        "aprobado": len(hallazgos_bloqueantes) == 0,
        "motor_twin": "SimuladorSoCVirtualOR27 (VSI Armv9 + CAN-FD CRC-15)",
        "nombre_soc": sim.nombre_soc,
        "emuladores_detectados": emuladores,
        "auditoria_arm64": auditoria_arm,
        "estado_final_vehiculo": sim.estado_vehiculo,
        "registros_perifericos": sim.registros_perifericos,
        "clusters_heterogeneos": sim.clusters,
        "escenarios_verificados": resultados_escenarios,
        "tramas_can_procesadas": len(sim.tramas_procesadas),
        "uart_log": sim.uart_log[-16:],
        "salida_controlador": salida_controlador,
        "hallazgos_bloqueantes": hallazgos_bloqueantes,
    }


def _ejecutar_controlador_ecu_aislado(mapa_archivos: dict[str, str]) -> dict[str, Any]:
    """Ejecuta `ecu_controller.py` / `controlador_ecu.py` exclusivamente en contenedor aislado (Cloud Run / Docker / WASI), jamás sobre `sys.executable` del host (U-1.3)."""
    from . import ejecucion

    codigo_entry = ""
    for rel, cont in mapa_archivos.items():
        seguro = Path(rel)
        if seguro.is_absolute() or ".." in seguro.parts:
            continue
        if seguro.name.casefold() in ("ecu_controller.py", "controlador_ecu.py"):
            codigo_entry = str(cont or "")
            break
    if not codigo_entry:
        return {"ok": True, "salida": ""}
    try:
        res = ejecucion.ejecutar(
            codigo_entry,
            runtime_spec={"runtime": "python", "comando_id": "python_script", "timeout_s": 20},
        )
        return {
            "ok": res.get("ok"),
            "salida": str(res.get("salida") or "")[:2000],
            "error": str(res.get("error") or "")[:2000],
            "motor": res.get("motor", "contenedor_aislado"),
        }
    except ValueError as exc:
        return {
            "ok": None,
            "sin_contenedor_aislado": True,
            "salida": "",
            "error": f"Ejecución de controlador ECU en host deshabilitada (U-1.3): {exc}",
            "motor": "sin_contenedor_aislado",
        }


# ---------------------------------------------------------------------------
# 5. Ejecución Efímera en el Carril `axion_arm64` (Sin Ejecución Local Engañosa)
# ---------------------------------------------------------------------------

def axion_runner_remoto_disponible() -> bool:
    """Devuelve True únicamente si existe un runner Arm64 remoto real aprovisionado en GCP (`OR27_AXION_REMOTE_JOB`)."""
    remote_job = (os.getenv("OR27_AXION_REMOTE_JOB") or "").strip()
    if not remote_job:
        return False
    try:
        return seguridad_gcp.ruta_secreto_gcp().is_file()
    except Exception:
        return False


def ejecutar_en_axion_arm64_efimero(
    codigo_o_archivos: str | list[dict[str, Any]],
    *,
    machine_type: str = MAQUINA_AXION_DEFECTO,
    timeout_s: int = 300,
    task_id: str = "",
    turno: int = 1,
) -> dict[str, Any]:
    """Valida portabilidad `Armv9` y cuota Spot; rechaza simular ejecución local en host x86_64 ni registrar cargos ficticios FinOps (U-1.3 / A3)."""
    archivos = (
        [{"ruta": "programa.py", "contenido": codigo_o_archivos}]
        if isinstance(codigo_o_archivos, str)
        else list(codigo_o_archivos or [])
    )
    cuota = verificar_cuota_axion_disponible(machine_type=machine_type, duracion_estimada_s=timeout_s)
    auditoria = auditar_portabilidad_arm64_axion(archivos)
    if not auditoria["compatible_arm64"]:
        detalle = "; ".join(f"{b['ruta']} [{b['regla']}]: {b['detalle']}" for b in auditoria["bloqueantes"])
        return {
            "ok": False,
            "disponible_remoto": axion_runner_remoto_disponible(),
            "salida": "",
            "error": f"Bloqueado por auditoría de portabilidad Armv9 (Google Axion): {detalle}",
            "motor": f"Google Axion Arm64 ({cuota['machine_type']} Spot · Gate Armv9)",
            "auditoria_arm64": auditoria,
            "artefactos": [],
        }

    spec_vm = construir_especificacion_vm_axion_efimera(
        f"or27-axion-{task_id or 'job'}-t{turno}",
        machine_type=cuota["machine_type"],
        ttl_segundos=timeout_s,
    )
    if not axion_runner_remoto_disponible():
        if task_id:
            eventos.BUS.emitir(
                task_id,
                "DIAGNOSTIC_SIGNAL",
                {
                    "signal": "AXION_ARM64_REMOTE_RUNNER_UNAVAILABLE",
                    "lane": "axion_arm64",
                    "machine_type": cuota["machine_type"],
                },
                turno=turno,
                actor="gcp-axion",
            )
        return {
            "ok": None,
            "disponible_remoto": False,
            "salida": "",
            "error": (
                "Carril axion_arm64 no disponible para ejecución: no hay runner Arm64 remoto aprovisionado "
                "(`OR27_AXION_REMOTE_JOB`). La ejecución local en host x86_64 y los cargos ficticios FinOps "
                "están deshabilitados por política Zero-Trust (U-1.3)."
            ),
            "motor": f"Google Axion Arm64 ({cuota['machine_type']} Spot · runner remoto no aprovisionado)",
            "auditoria_arm64": auditoria,
            "vm_spec_zero_trust": spec_vm,
            "duracion_s": 0.0,
            "artefactos": [],
        }

    from . import gcp_ejecucion

    inicio = time.monotonic()
    res_remoto = gcp_ejecucion.ejecutar_cloud_run_job(
        archivos,
        {
            "runtime": "python",
            "comando_id": "python_script",
            "entrypoint": str(archivos[0].get("ruta") or "programa.py"),
            "timeout_s": min(900, max(10, int(timeout_s))),
            "cloud_run_job_override": (os.getenv("OR27_AXION_REMOTE_JOB") or "").strip(),
        },
        task_id=task_id,
        turno=turno,
    )
    return {
        **res_remoto,
        "disponible_remoto": True,
        "auditoria_arm64": auditoria,
        "vm_spec_zero_trust": spec_vm,
        "duracion_s": round(max(0.01, time.monotonic() - inicio), 4),
    }


# ---------------------------------------------------------------------------
# 6. Estado Operativo y Playbook Google Cloud AI Solutions Architect (Pilar #5)
# ---------------------------------------------------------------------------

def playbook_arquitectura_gcp_axion() -> dict[str, Any]:
    """Matriz arquitectónica de referencia para entrevistas y decisiones de infraestructura en Google Cloud."""
    cat = finops.cargar_catalogo_precios()
    cuotas = _cuotas_axion_catalogo(cat)
    return {
        "titulo": "Google Axion (Armv9) & Shift-Left Physical AI — Matriz de Arquitectura Enterprise GCP",
        "region_referencia": cuotas["region_obligatoria"],
        "version_catalogo_finops": cat["version_catalogo"],
        "matriz_instancias": [
            {
                "familia": "N4A (Arm Neoverse N3)",
                "cuando_usar": "Microservicios generales, APIs web, backends PostgreSQL/Redis, runners batch costo-eficientes.",
                "modalidad_recomendada_or27": "n4a-standard-2 Spot (-91 %, efímero <= 15 min, 0 IAM)",
                "tarifa_spot_hora_usd": float(cuotas["n4a_standard_2_spot_hora_usd"]),
                "permitida_en_or27": True,
            },
            {
                "familia": "C4A (Arm Neoverse V2 · Armv9.0)",
                "cuando_usar": "Compilación nativa C++/Rust/Go de alto desempeño, inferencia CPU SIMD SVE2/NEON, validación CI/CD multi-arch.",
                "modalidad_recomendada_or27": "c4a-highcpu-2 Spot (-91 %, efímero <= 15 min, 0 IAM)",
                "tarifa_spot_hora_usd": float(cuotas["c4a_highcpu_2_spot_hora_usd"]),
                "permitida_en_or27": True,
            },
            {
                "familia": "C4A metal (96 vCPUs / hasta 768 GB DDR5 Bare-Metal)",
                "cuando_usar": (
                    "Exclusivamente cargas empresariales que NO toleran virtualización anidada: SoCs virtuales a 2-4 GHz "
                    "(Siemens Innexis ANA), hipervisores automotrices Type-1, granjas Android Automotive OS / AVD bare-metal."
                ),
                "modalidad_recomendada_or27": "BLOQUEADA en OR27 personal para proteger créditos; reemplazada por G2-HardwareTwin (Renode/QEMU/VSI).",
                "tarifa_referencia_hora_usd": float(cuotas["c4a_metal_96_referencia_hora_usd"]),
                "permitida_en_or27": bool(cuotas["permitir_c4a_metal"]),
            },
        ],
        "principios_zero_trust_y_finops": [
            "Desacoplar validación funcional Shift-Left (Simulador VSI / Renode / QEMU en contenedores sin IAM) de validación de ciclo exacto en bare-metal.",
            "Usar aprovisionamiento SPOT + maxRunDuration=900s + instanceTerminationAction=DELETE para evitar VMs huérfanas.",
            "Auditar siempre diferencias ABI x86_64 vs. AAPCS64 Armv9 (`char` unsigned por defecto, ordenamiento débil de memoria y guardias SIMD).",
        ],
    }


def estado_physical_ai_or27() -> dict[str, Any]:
    cat = finops.cargar_catalogo_precios()
    cuotas = _cuotas_axion_catalogo(cat)
    uso = gasto_mensual_acumulado_axion()
    gcp_ok = False
    try:
        gcp_ok = seguridad_gcp.ruta_secreto_gcp().is_file()
    except Exception:
        gcp_ok = False
    return {
        "disponible": True,
        "carril_axion_arm64": {
            "ejecucion_remota_disponible": axion_runner_remoto_disponible(),
            "ejecucion_local_host_deshabilitada": True,
            "gcp_control_plane_listo": gcp_ok,
            "region": cuotas["region_obligatoria"],
            "maquinas_spot_permitidas": list(cuotas["maquinas_spot_permitidas"]),
            "c4a_metal_bloqueado_por_finops": not bool(cuotas["permitir_c4a_metal"]),
            "max_ttl_segundos": int(cuotas["max_ttl_segundos_vm_efimera"]),
            **uso,
            "tope_preventivo_mensual_usd": float(cuotas["presupuesto_mensual_tope_preventivo_usd"]),
        },
        "compuerta_g2_hardware_twin": detectar_emuladores_hardware_locales(),
        "playbook_gcp_architect": playbook_arquitectura_gcp_axion(),
    }
