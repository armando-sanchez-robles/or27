---
name: or27-physical-ai-twin
description: Contratos Zero-Trust de OR27 para validación Shift-Left de Physical AI, portabilidad nativa Armv9 (Google Axion C4A/N4A Spot) y simulación determinista de SoCs virtuales + bus CAN-FD (G2-HardwareTwin).
---

# `or27-physical-ai-twin` · Google Axion Arm64 & Compuerta `G2-HardwareTwin`

## Cuándo activar este contrato
- Proyectos de **Physical AI**, sistemas embebidos (`C/C++`, `Rust no_std`, `Zephyr RTOS`), vehículos definidos por software (*SDVs*, `CAN-FD`, `OBD-II`, `Android Automotive OS`), robótica o Edge AI (`ONNX` / `NEON` / `SVE2`).
- Compilación y validación multi-arquitectura (`linux/amd64` + `linux/arm64`) destinada a procesadores **Google Axion (`Armv9.0-A`)**.

## Reglas obligatorias de Ingeniería Multi-Arquitectura (`Armv9`) y `G2-HardwareTwin`
1. **Portabilidad `x86_64` + `aarch64` (`AAPCS64`):**
   - **PROHIBIDO** incluir `<immintrin.h>` / `<x86intrin.h>` o `std::arch::x86_64` sin guardia `#ifdef __aarch64__` / `#[cfg(target_arch = "aarch64")]` con respaldo `<arm_neon.h>` o escalar portable.
   - En la ABI `AAPCS64` de Arm64, `char` sin calificador es **`unsigned` (`0..255`)**; usa siempre `int` para `getc()/getchar()/EOF` y `int8_t` / `signed char` para enteros con signo de 8 bits.
   - Nunca fijes `FROM --platform=linux/amd64` en Dockerfiles ni `-march=x86-64` / `-mavx2` sin detección de arquitectura.
2. **Contrato de SoC Virtual y Bus `CAN-FD` (`hardware_twin_spec.json`):**
   - Declara `deadline_seguridad_ms` (`<= 10.0 ms` para lazos `ASIL-D`), `watchdog_timeout_ms` y `temp_max_celda_c`.
   - Toda trama crítica de seguridad (ej. `0x010` freno de emergencia) debe ganar arbitraje dominante en el bus `CAN-FD`, validar `CRC-15 (0x4599)` y llevar los actuadores a estado seguro (`SAFE_TORQUE_OFF` / `LIMP_HOME`) antes del deadline.
3. **Política FinOps Google Axion (`AGENTS.md`):**
   - Prohibido aprovisionar nodos bare-metal `*-metal` (`c4a-highmem-96-metal`); usar exclusivamente VMs Spot efímeras `c4a-highcpu-2` o `n4a-standard-2` (`TTL <= 900 s`, `0 IAM`, destrucción en `finally:`).
