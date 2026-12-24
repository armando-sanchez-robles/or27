---
name: or27-kaggle-benchmarks
description: Contratos Zero-Trust de OR27 para evaluación multi-modelo con Kaggle Benchmarks (@kbench.task), ingesta curada de Datasets vía Signed URLs V4 y cómputo batch privado GPU 2xT4 / TPU v5e-8.
---

# Contratos Kaggle Zero-Trust en OR27 (`ADR-016`)

1. **Frontera `NO-LINK` y Visibilidad Privada Obligatoria:**
   - Jamás utilizar cuentas OAuth vinculadas de Google Cloud (`google.colab.auth`, `GOOGLE_APPLICATION_CREDENTIALS`) ni `UserSecretsClient` / `kaggle_secrets` dentro de scripts enviados a Kaggle.
   - Todo Kernel, Dataset, Modelo o Benchmark generado desde OR27 debe declarar `"is_private": true` (`"isPrivate": true`) y `"enable_internet": false` por defecto.
   - Si `G0` detecta PII o secretos (`contiene_sensibles=True`) o existe `strict_region_residency`, la carga permanece confinada en Google Cloud Enterprise (`or27-lab-2026`).
2. **Evaluación con `@kbench.task` (`Kaggle AI Models` `$10/día · $100/mes`):**
   - Usar la bolsa de `MODEL_PROXY` exclusivamente para suites de evaluación y benchmarking (`evaluacion/kaggle_benchmarks_bridge.py`), respetando los topes preventivos (`$9.50/día` y `$95.00/mes`).
   - Definir aserciones deterministas (`assert`) verificables sin claves API de terceros en el código del benchmark.
3. **Ciencia de Datos con Datasets Reales:**
   - Ingestar datasets reales mediante `app.kaggle_integracion.ingestar_dataset_a_gcs_staging` (validación anti-zip-bomb + SHA-256) entregando al contenedor `or27-polyglot-runner` (`UID 65534`, 0 IAM) únicamente una **Signed URL V4 de solo lectura**.
