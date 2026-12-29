# Índice de ADRs de OR27

> Un archivo por decisión. Siguiente número libre: **`ADR-052`** (reservado para el cierre de la Iteración 16). Índice general: [MEMORIA_DISENO_OR27.md](../../../MEMORIA_DISENO_OR27.md).

| ADR | Decisión |
|---|---|
| [ADR-001](ADR-001_migracion_a_100_google_cloud_y_retiro_de.md) | Migración a 100 % Google Cloud y retiro de Docker local / doble nube permanente |
| [ADR-002](ADR-002_determinismo_confinado_g0_g1_g2_y_revisi.md) | Determinismo confinado (G0 → G1 → G2) y revisión cruzada multi-familia |
| [ADR-003](ADR-003_cloud_sql_pgvector_iam_auth_para_estado.md) | Cloud SQL (pgvector + IAM Auth) para estado caliente vs. Google Drive 30 TB para archivo frío |
| [ADR-004](ADR-004_frontera_cero_credenciales_en_3_carriles.md) | Frontera cero-credenciales en 3 carriles de ejecución (CPU y GPU NVIDIA) |
| [ADR-005](ADR-005_edicion_multimodal_de_imagenes_con_refer.md) | Edición multimodal de imágenes con referencia mediante gemini-2.5-flash-image |
| [ADR-006](ADR-006_sandbox_interactivo_privado_full_stack_y.md) | Sandbox Interactivo Privado Full-Stack y API REST en Cloud Run Services |
| [ADR-007](ADR-007_finops_for_ai_en_simulacion_paralela_def.md) | FinOps for AI en Simulación Paralela (Default) vs. Aplicación Activa (Opt-in Demo Enterprise) |
| [ADR-008](ADR-008_catalogo_externo_de_tarifas_precios_mode.md) | Catálogo externo de tarifas (precios_modelos.json) y conciliación BigQuery FOCUS 1.1 |
| [ADR-009](ADR-009_gobierno_de_api_keys_a_escala_mediante_b.md) | Gobierno de API Keys a escala mediante Broker Nativo vs. Apigee X (Trade-off de costo) |
| [ADR-010](ADR-010_service_accounts_segregadas_por_componen.md) | Service Accounts segregadas por componente e Impersonation Efímera |
| [ADR-011](ADR-011_resiliencia_multi_tenant_rate_limiting_r.md) | Resiliencia Multi-Tenant: Rate Limiting RPM/TPM, Full Jitter y Circuit Breakers |
| [ADR-012](ADR-012_seguridad_llm_en_profundidad_anti_inject.md) | Seguridad LLM en profundidad: Anti-Injection nonce, PII L1 + Cloud DLP L2 y RBAC por Agente |
| [ADR-013](ADR-013_sre_eval_gate_llmops_cadena_hash_sin_upd.md) | SRE, Eval Gate LLMOps, Cadena Hash sin UPDATE, Residencia Regional y HITL Durable |
| [ADR-014](ADR-014_paridad_determinista_entre_windows_desar.md) | Paridad determinista entre Windows (desarrollo local) y Linux (GitHub Actions CI) |
| [ADR-015](ADR-015_arbitraje_sin_colision_aislamiento_por_s.md) | Arbitraje sin colisión, aislamiento por suscripcion_id y cascadas deterministas para la federación de 9 suscripciones, 10 familias y 9 CLIs |
| [ADR-016](ADR-016_integracion_integral_costo_0_de_kaggle_c.md) | Integración Integral Costo-\$0 de Kaggle con Frontera Zero-Trust NO-LINK GCP/GitHub, is_private=True Obligatorio y Fair Use de \$100/mes … |
| [ADR-017](ADR-017_hoja_de_ruta_en_3_fases_para_proveedores.md) | Hoja de Ruta en 3 Fases para Proveedores Complementarios e Integración Inmediata de Fase 1 (Costo-\$0 y Cero-Cuenta: OSV.dev SCA en G2-Se… |
| [ADR-018](ADR-018_integracion_serverless_gpu_instantanea_3.md) | Integración Serverless GPU Instantánea (<3 s) con Modal.com (Fase 2.1: Custodia DPAPI, block_network=True, Sin Multiplicador Regional y T… |
| [ADR-019](ADR-019_aprovisionamiento_serverless_postgresql.md) | Aprovisionamiento Serverless PostgreSQL 18 Copy-on-Write (<340 ms) por Aplicación Full-Stack con Neon (Fase 2.2: Custodia DPAPI, schema-o… |
| [ADR-020](ADR-020_cache_redis_https_y_colas_diferidas_qsta.md) | Caché Redis HTTPS y Colas Diferidas QStash con Upstash Free (Fase 2.3: Regla Dura plan="free" Sin Tarjeta, Custodia DPAPI, Aislamiento or… |
| [ADR-021](ADR-021_audio_masivo_250_mib_4_h_diarizacion_mul.md) | Audio Masivo (250 MiB / 4 h), Diarización Multi-Hablante (Nova-3) y Síntesis <300 ms (Aura-2) con Deepgram (Fase 2.4: Custodia DPAPI y To… |
| [ADR-022](ADR-022_oraculo_simbolico_y_cientifico_determini.md) | Oráculo Simbólico y Científico Determinista con WolframAlpha LLM API en Perfil P1 y Compuerta G2-Math (Fase 2.5: Custodia DPAPI y Guarda … |
| [ADR-023](ADR-023_escudo_neuronal_anti_prompt_injection_35.md) | Escudo Neuronal Anti-Prompt-Injection <35 ms (Llama Prompt Guard 2), Auditoría Safeguard 20B y Respaldo Whisper v3 Turbo sobre Groq LPU (… |
| [ADR-024](ADR-024_inferencia_wafer_scale_cs_3_2_000_tok_s.md) | Inferencia Wafer-Scale CS-3 (~2,000+ tok/s, 1,000,000 tok/día Gratis) y Arbitraje Dual ASIC Cerebras CS-3 $\leftrightarrow$ Groq LPU (Fas… |
| [ADR-025](ADR-025_busqueda_web_agentica_extraccion_limpia.md) | Búsqueda Web Agéntica, Extracción Limpia y Remote MCP con Tavily Researcher Free en Perfil P1 (Fase 2.7a: Canje setup-ticket, Custodia DP… |
| [ADR-026](ADR-026_etapa_l3_cross_encoder_rerank_multilingu.md) | Etapa L3 Cross-Encoder Rerank Multilingüe (Cohere Rerank 5.0 Pro / 3.5) sobre Memoria Híbrida pgvector + FTS y Búsquedas P1 (Fase 2.7b: C… |
| [ADR-027](ADR-027_series_macroeconomicas_oficiales_de_la_r.md) | Series Macroeconómicas Oficiales de la Reserva Federal de St. Louis (FRED API · +800,000 Series) en Perfil P1 (Fase 2.8a: Custodia DPAPI,… |
| [ADR-028](ADR-028_precios_bursatiles_ohlcv_ajustados_adjcl.md) | Precios Bursátiles OHLCV Ajustados (adjClose), Cotizaciones IEX y Criptoactivos con Tiingo Starter en Perfil P1 (Fase 2.8b: Custodia DPAP… |
| [ADR-029](ADR-029_microservicios_gpu_especializados_nvidia.md) | Microservicios GPU Especializados NVIDIA NIM (Nemotron 3.5 Super VL 120B, Lightning 30B, Poolside Laguna XS 2.1) y Solver de Investigació… |
| [ADR-030](ADR-030_microvms_firecracker_150_ms_y_escritorio.md) | MicroVMs Firecracker <150 ms y Escritorio Linux GUI Aislado (E2B Sandbox + E2B Desktop) — Cierre Integral de Fase 2 Gratuita (\$830 USD e… |
| [ADR-031](ADR-031_auditoria_integral_pre_fase_3_de_coheren.md) | Auditoría Integral Pre-Fase-3 de Coherencia Lógica, Cableado Runtime E2E y Escalabilidad Multi-Réplica (OR27 v6.0 · 41/41 Suites) |
| [ADR-032](ADR-032_guia_maestra_interactiva_en_frontend_gui.md) | Guía Maestra Interactiva en Frontend (#guia) con Taxonomía Exhaustiva de 16 Categorías, 128 Tipos de Tareas Ejecutables y 5 Diagramas SVG… |
| [ADR-033](ADR-033_servidor_mcp_oficial_de_or27_or27_orches.md) | Servidor MCP Oficial de OR27 (or27-orchestrator) con Transporte Dual (stdio + Streamable HTTP /api/mcp), Virtual API Keys y Escudo Anti-R… |
| [ADR-034](ADR-034_gemelos_organizacionales_y_estudios_digi.md) | Gemelos Organizacionales y Estudios Digitales Vivos (#empresas): Campus Dual 2.5D + 3D, Academia Científica/Libros en 2 Capas, Regla Anti… |
| [ADR-035](ADR-035_iteracion_8_or27_v6_1_costo_incremental.md) | Iteración 8 (OR27 v6.1 · Costo Incremental \$0.00): Olas Paralelas DAG, Parches Quirúrgicos SEARCH/REPLACE, Just-in-Time Steering + Agent… |
| [ADR-036](ADR-036_principio_product_first_en_empresas_geme.md) | Principio Product-First en Empresas Gemelas (#empresas): Motor Editorial e Ilustrado Comercial (21.6 × 21.6 cm, 12 Páginas, Vertex AI Ima… |
| [ADR-037](ADR-037_empresa_gemela_digital_corporativa_y_hub.md) | Empresa Gemela Digital Corporativa y Hub Creativo Matricial (OR27 v6.2 · [PLAN_ITERACION_9_EMPRESA_CORPORATIVA.md](docs/planes_historicos… |
| [ADR-038](ADR-038_evolucion_corporativa_de_la_empresa_2_in.md) | Evolución Corporativa de la Empresa #2: Instituto de Prospectiva Cuantitativa, Evolución Científica de Productos & Venture Studio (OR27 v… |
| [ADR-039](ADR-039_integracion_hibrida_zero_trust_de_google.md) | Integración Híbrida Zero-Trust de Google DeepMind Lyria 4 (lyria-4) para Canciones 48 kHz Estéreo y Co-Producción Multi-Turno por Stems y… |
| [ADR-040](ADR-040_los_5_pilares_costo_0_de_shift_left_phys.md) | Los 5 Pilares Costo-\$0 de Shift-Left Physical AI y Google Axion Arm64: Carril axion_arm64 Spot, Compuerta G2-HardwareTwin (VSI CAN-FD CR… |
| [ADR-041](ADR-041_las_12_defensas_zero_trust_de_alineacion.md) | Las 12 Defensas Zero-Trust de Alineación Entrópica Destiladas de METR / Anthropic Alignment Assessment (Dec 2026, 358 págs.) (OR27 v6.6 ·… |
| [ADR-042](ADR-042_los_7_modulos_de_stanford_product_manage.md) | Los 7 Módulos de Stanford Product Management (Oct 2026) en la Empresa #2 de Investigación y Creación de Productos Nuevos (agencia-radar-m… |
| [ADR-043](ADR-043_arquitectura_universal_componible_de_pro.md) | Arquitectura Universal Componible de Productos Digitales Creativos, Motor de Puntos de Control Multi-Etapa (1..K HITL) y Compuerta G2-Con… |
| [ADR-044](ADR-044_ingenieria_de_sistemas_de_ia_en_producci.md) | Ingeniería de Sistemas de IA en Producción (LIDR: 5 Capas, Modelos de Decisión vs. LLMs, Economía por Request, Latencia p50/p95 y Kill-Ga… |
| [ADR-045](ADR-045_estudio_hibrido_zero_trust_or27_blender.md) | Estudio Híbrido Zero-Trust OR27 × Blender 5.2.3 LTS (9 Líneas 3D, VFX, Impresión 3D Manifold .stl/.3mf, Assets Unity/Unreal, ArchViz, VSE… |
| [ADR-046](ADR-046_memoria_episodica_soberana_estilo_funes.md) | Memoria Episódica Soberana Estilo Funes, Cuota Equitativa por block_type, Higiene DLP Pre-Chunking Fail-Closed y Exportador Estándar ATIF… |
| [ADR-047](ADR-047_saneamiento_integral_zero_trust_integrid.md) | Saneamiento Integral Zero-Trust, Integridad Determinista del Veredicto, Coherencia FinOps/BD, #empresas Gobernado por Selector con modo_d… |
| [ADR-048](ADR-048_endurecimiento_adversario_post_auditoria.md) | Endurecimiento Adversario Post-Auditoría v7.0, Persistencia SQLite en Google Cloud Storage fuera de OneDrive, Reserva SQL Transaccional F… |
| [ADR-049](ADR-049_cloud_sql_como_base_vigente_y_configuracion_operativa.md) | Cloud SQL como única base vigente y configuración operativa local |
| [ADR-050](ADR-050_auditoria_sellada_sin_resellado_y_ancla_remota_gcs.md) | Auditoría sellada sin resellado, legado de un solo uso y ancla remota en GCS |
| [ADR-051](ADR-051_sesion_administrativa_positiva_y_fronteras_fail_closed.md) | Sesión administrativa solo para la página local, `#empresas` solo admin y fronteras que fallan cerrado |
| [ADR-052](ADR-052_admision_unica_fencing_preventivo_y_veto_por_mutacion.md) | Admisión única de trabajo, fencing que previene y veto determinista por mutación |
| [ADR-053](ADR-053_finops_tope_segun_modo_reserva_de_bolsas_y_sin_rama_de_prueba.md) | Tope diario según el modo, reserva atómica de las bolsas de dinero y producción sin rama de prueba |
| [ADR-054](ADR-054_base_vigente_exigida_respaldo_de_auditoria_y_dependencias_con_hash.md) | Base vigente exigida al arrancar, respaldo portable de la auditoría y dependencias con hash |
| [ADR-055](ADR-055_oraculos_medidos_metricas_de_corrida_runner_estricto_y_descubrimiento_de_pruebas.md) | Oráculos medidos, métricas de corrida honestas, runner estricto y descubrimiento de pruebas en G1 |
