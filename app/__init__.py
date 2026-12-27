"""Paquete principal de OR27 — Fuente única de verdad de versión y carriles canónicos (ADR-047 · U-7.5)."""
from __future__ import annotations

__version__ = "7.0.0"
VERSION_SERVIDOR = __version__
VERSION_DISPLAY = "OR27 v7.0"

CARRILES_CANONICOS: tuple[str, ...] = (
    "auto",
    "cloud_run_job",
    "axion_arm64",
    "vertex_sandbox",
    "colab_mcp",
    "modal_gpu",
    "e2b_sandbox",
    "kaggle_gpu",
    "kaggle_tpu",
)

ETIQUETAS_CARRILES_UI: dict[str, str] = {
    "auto": "Automático (Cloud Run / Vertex / Modal GPU / E2B / Colab / Kaggle)",
    "cloud_run_job": "Cloud Run Jobs Políglota (UID 65534, 0 IAM, 0 egress)",
    "axion_arm64": "Google Axion Arm64 (G2-HardwareTwin + Auditor AAPCS64)",
    "vertex_sandbox": "Vertex AI Code Execution Sandbox",
    "colab_mcp": "Google Colab MCP GPU (NVIDIA L4 / A100 / TPU)",
    "modal_gpu": "Modal Serverless GPU (<3 s · T4 / L4 / A100 / H100 · 0 red)",
    "e2b_sandbox": "E2B Firecracker MicroVM (<150 ms · Python/Node/Bash + Desktop GUI · 0 red)",
    "kaggle_gpu": "Kaggle Batch GPU Headless (2× NVIDIA T4 32 GB · 0 IAM)",
    "kaggle_tpu": "Kaggle Batch TPU Headless (TPU v5e-8 · 0 IAM)",
}
