"""Estudio Generativo Multimodal MiniMax (M Plan Explore) y telemetría oficial de cuota (`mmx >= 1.0.19`).

Garantías de seguridad y gobernanza:
1. Cero secretos en código o `argv`: la credencial M Plan (`or27-minimax-mplan-key`) se lee desde Google Cloud Secret Manager
   (o desde el almacén local de OpenCode en modo desarrollo) y se materializa únicamente dentro de un `MMX_CONFIG_DIR`
   efímero (`config.json`), evitando de raíz el bloqueo `rc=3` por tokens OAuth expirados en `~/.mmx/config.json`.
2. Invocación 100 % determinista desde el DAG de OR27 (sin herramientas autónomas abiertas):
   - Video 2K con audio estéreo: `MiniMax-H3`
   - Locución HD multilingüe: `speech-2.8-hd`
   - Música instrumental/vocal: `music-3.0`
   - Telemetría viva de cuota: `mmx quota show --output json`
3. Compuerta determinista `G2-Media`: validación estructural de cabeceras MP4 (`ftyp`) / MP3 (`ID3` o sync MPEG),
   inspección `ffprobe` (resolución, duración, canales de audio) cuando está disponible y hash SHA-256 verificable.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

from . import cli_principales, finops, secretos_gcp
from .seguridad_gcp import ErrorSeguridadGCP

SECRETO_MINIMAX_MPLAN = "or27-minimax-mplan-key"
MODELOS_VIDEO_PERMITIDOS = frozenset({"MiniMax-H3", "MiniMax-Hailuo-2.3", "MiniMax-Hailuo-2.3-Fast"})
MODELOS_SPEECH_PERMITIDOS = frozenset({"speech-2.8-hd"})
MODELOS_MUSICA_PERMITIDOS = frozenset({
    "music-3.0",
    "music-2.6",
    "lyria-4",
    "lyria-3.5",
    "lyria-3-pro-preview",
    "lyria-3-clip-preview",
    "lyria-002",
})
_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class ErrorMiniMaxMultimodal(RuntimeError):
    """Error operativo sanitizado sin exponer credenciales ni tokens."""


def resolver_credencial_mplan(*, gestor: secretos_gcp.GestorSecretosGCP | None = None) -> tuple[str, str]:
    """Obtiene la llave M Plan desde Secret Manager (prioridad #1) o sesión local OpenCode sin escribirla en logs."""
    g = gestor or secretos_gcp.GESTOR_SECRETOS
    en_cache = any(k[0] == SECRETO_MINIMAX_MPLAN for k in getattr(g, "_cache", {}))
    if en_cache or (os.getenv("OR27_USAR_SECRET_MANAGER_CLIS") or "").strip() == "1":
        try:
            val = g.obtener_texto(SECRETO_MINIMAX_MPLAN)
            if val:
                return val, "gcp_secret_manager"
        except (secretos_gcp.ErrorSecretManagerGCP, ErrorSeguridadGCP):
            pass

    env_key = (os.getenv("OR27_MINIMAX_MPLAN_KEY") or os.getenv("MINIMAX_API_KEY") or "").strip()
    if env_key:
        return env_key, "entorno_efimero"

    ruta_auth_oc = Path.home() / ".local" / "share" / "opencode" / "auth.json"
    if ruta_auth_oc.is_file():
        try:
            datos = json.loads(ruta_auth_oc.read_text(encoding="utf-8"))
            mm = datos.get("minimax") if isinstance(datos, dict) else None
            llave = str((mm or {}).get("key") or "").strip()
            if llave:
                return llave, "opencode_local_auth"
        except (OSError, ValueError):
            pass
    return "", "no_configurada"


def preparar_entorno_mmx(
    base_env: dict,
    carpeta_temporal: Path,
    *,
    gestor: secretos_gcp.GestorSecretosGCP | None = None,
) -> dict:
    """Construye un MMX_CONFIG_DIR efímero limpio de sesiones OAuth expiradas y jamás pasa --api-key en argv."""
    env = dict(base_env, NO_COLOR="1", CI="1")
    mmx_dir = Path(carpeta_temporal) / "mmx_cfg"
    mmx_dir.mkdir(parents=True, exist_ok=True)
    llave, _ = resolver_credencial_mplan(gestor=gestor)
    cfg = {"region": "global"}
    if llave:
        cfg["api_key"] = llave
    (mmx_dir / "config.json").write_text(json.dumps(cfg, separators=(",", ":")), encoding="utf-8")
    env["MMX_CONFIG_DIR"] = str(mmx_dir)
    return env


def _binario_mmx() -> tuple[str, ...]:
    cmd = cli_principales.comando("mmx", "1.0.19")
    if cmd:
        return cmd
    exe = shutil.which("mmx.exe" if os.name == "nt" else "mmx") or shutil.which("mmx")
    return (exe,) if exe else ()


def consultar_cuota_minimax(
    *,
    runner=None,
    gestor: secretos_gcp.GestorSecretosGCP | None = None,
    umbral_alerta_semanal_pct: int | None = None,
) -> dict:
    """Consulta en vivo `mmx quota show --output json` devolviendo porcentajes restantes de ventana e intervalo semanal."""
    if umbral_alerta_semanal_pct is None:
        umbral_alerta_semanal_pct = int(finops.valor_catalogo("guardas_cuota", "minimax_semanal_min_pct"))
    cmd_base = _binario_mmx() if runner is None else ("mmx",)
    if not cmd_base:
        return {
            "disponible": False,
            "plan": "MiniMax M Plan Explore",
            "motivo": "mmx_no_instalado",
            "en_guarda_preventiva": False,
        }
    from .seguridad_azure import entorno_cli_suscripcion

    with tempfile.TemporaryDirectory(prefix="or27-mmx-quota-", ignore_cleanup_errors=True) as tmp:
        env = preparar_entorno_mmx(entorno_cli_suscripcion("mmx", config_dir=Path(tmp) / "azure-clean"), Path(tmp), gestor=gestor)
        args = [*cmd_base, "quota", "show", "--non-interactive", "--no-color", "--output", "json"]
        ejecutor = runner or (
            lambda a, e: subprocess.run(a, stdin=subprocess.DEVNULL, capture_output=True, env=e, timeout=20, creationflags=_FLAGS)
        )
        try:
            res = ejecutor(args, env)
        except (OSError, subprocess.TimeoutExpired):
            return {
                "disponible": False,
                "plan": "MiniMax M Plan Explore",
                "motivo": "timeout_o_error_proceso",
                "en_guarda_preventiva": False,
            }
        if res.returncode != 0:
            return {
                "disponible": False,
                "plan": "MiniMax M Plan Explore",
                "motivo": f"rc_{res.returncode}",
                "en_guarda_preventiva": False,
            }
        try:
            raw = json.loads(res.stdout.decode("utf-8", "replace") if isinstance(res.stdout, (bytes, bytearray)) else str(res.stdout))
        except ValueError:
            return {
                "disponible": False,
                "plan": "MiniMax M Plan Explore",
                "motivo": "json_invalido",
                "en_guarda_preventiva": False,
            }

    # Normalizar respuesta de `mmx quota show` (soporta esquema `model_remains` / `quotas` / campos planos)
    porcentajes_semanales: list[float] = []
    porcentajes_intervalo: list[float] = []
    lista_items = raw.get("model_remains") or raw.get("quotas") or raw.get("items") or []
    if isinstance(lista_items, list):
        for item in lista_items:
            if not isinstance(item, dict):
                continue
            for k_sem in ("weekly_remaining_percent", "weekly_remain_pct", "remain_percent_weekly"):
                if isinstance(item.get(k_sem), (int, float)):
                    porcentajes_semanales.append(float(item[k_sem]))
            if isinstance(item.get("weekly_total"), (int, float)) and float(item["weekly_total"]) > 0:
                usado_w = float(item.get("weekly_used") or 0.0)
                porcentajes_semanales.append(max(0.0, 100.0 * (1.0 - usado_w / float(item["weekly_total"]))))
            for k_int in ("remaining_percent", "interval_remaining_percent", "remain_pct"):
                if isinstance(item.get(k_int), (int, float)):
                    porcentajes_intervalo.append(float(item[k_int]))
            if isinstance(item.get("current_interval_total_count"), (int, float)) and float(item["current_interval_total_count"]) > 0:
                rest = float(item.get("current_interval_usage_count") or 0.0)
                # En MiniMax coding_plan remains, usage_count o remain_count indica saldo restante
                tot = float(item["current_interval_total_count"])
                pct = max(0.0, min(100.0, 100.0 * (rest / tot)))
                porcentajes_intervalo.append(pct)

    for k_top_w in ("weekly_remaining_percent", "weekly_pct"):
        if isinstance(raw.get(k_top_w), (int, float)):
            porcentajes_semanales.append(float(raw[k_top_w]))
    for k_top_i in ("interval_remaining_percent", "remaining_percent"):
        if isinstance(raw.get(k_top_i), (int, float)):
            porcentajes_intervalo.append(float(raw[k_top_i]))

    semanal_min = round(min(porcentajes_semanales), 2) if porcentajes_semanales else 100.0
    intervalo_min = round(min(porcentajes_intervalo), 2) if porcentajes_intervalo else semanal_min
    en_guarda = semanal_min < float(umbral_alerta_semanal_pct)
    return {
        "disponible": True,
        "plan": "MiniMax M Plan Explore (3x Go)",
        "intervalo_restante_pct": intervalo_min,
        "semanal_restante_pct": semanal_min,
        "umbral_guarda_semanal_pct": int(umbral_alerta_semanal_pct),
        "en_guarda_preventiva": en_guarda,
        "items_reportados": len(lista_items) if isinstance(lista_items, list) else 0,
    }


def inspeccionar_artefacto_multimedia_g2(ruta_archivo: Path, *, ffprobe_runner=None) -> dict:
    """Compuerta determinista G2-Media: valida cabeceras binarias MP4/MP3, tamaño, SHA-256 y metadatos ffprobe."""
    p = Path(ruta_archivo)
    if not p.is_file() or p.is_symlink():
        return {"valido": False, "errores": [f"No existe el archivo multimedia: {p.name}"]}
    raw = p.read_bytes()
    errores: list[str] = []
    if len(raw) < 32:
        errores.append("Archivo multimedia truncado (< 32 bytes).")
    ext = p.suffix.casefold()
    if ext == ".mp4":
        if b"ftyp" not in raw[:32]:
            errores.append("Cabecera ISO BMFF/MP4 inválida (falta átomo 'ftyp').")
    elif ext == ".mp3":
        es_id3 = raw[:3] == b"ID3"
        es_sync = len(raw) >= 2 and raw[0] == 0xFF and (raw[1] & 0xE0) == 0xE0
        if not (es_id3 or es_sync):
            errores.append("Cabecera MP3 inválida (falta etiqueta ID3 o frame sync MPEG).")
    elif ext == ".wav":
        if not (raw[:4] == b"RIFF" and raw[8:12] == b"WAVE"):
            errores.append("Cabecera RIFF/WAVE inválida.")
    else:
        errores.append(f"Extensión multimedia no soportada por G2-Media: {ext}")

    meta_probe: dict = {}
    ffprobe_ejecutado = False
    probe_bin = shutil.which("ffprobe")
    if not errores and (ffprobe_runner is not None or probe_bin):
        args_p = [
            probe_bin or "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration:stream=codec_type,width,height,channels",
            "-of",
            "json",
            str(p),
        ]
        ejec_p = ffprobe_runner or (
            lambda a: subprocess.run(a, stdin=subprocess.DEVNULL, capture_output=True, timeout=15, creationflags=_FLAGS)
        )
        try:
            r_p = ejec_p(args_p)
            if r_p.returncode == 0:
                info_p = json.loads(r_p.stdout.decode("utf-8", "replace") if isinstance(r_p.stdout, (bytes, bytearray)) else str(r_p.stdout))
                ffprobe_ejecutado = True
                dur = float((info_p.get("format") or {}).get("duration") or 0.0)
                streams = info_p.get("streams") or []
                meta_probe["duracion_s"] = round(dur, 3)
                meta_probe["streams"] = streams
                if dur <= 0.0:
                    errores.append("ffprobe reportó duración <= 0 s.")
                if ext == ".mp4" and not any(s.get("codec_type") == "video" for s in streams if isinstance(s, dict)):
                    errores.append("El contenedor MP4 no incluye pista de video válida.")
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass

    verificaciones_ejecutadas = ["cabecera_binaria", "sha256"]
    if ffprobe_ejecutado:
        verificaciones_ejecutadas.append("ffprobe_streams_y_duracion")

    return {
        "valido": len(errores) == 0,
        "ruta": p.name,
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "errores": errores,
        "ffprobe_ejecutado": ffprobe_ejecutado,
        "verificaciones_ejecutadas": verificaciones_ejecutadas,
        "ffprobe": meta_probe,
    }


def generar_clip_video_mmx(
    prompt: str,
    *,
    ruta_salida: Path,
    first_frame: Path | None = None,
    modelo: str = "MiniMax-H3",
    mmx_runner=None,
    ffprobe_runner=None,
    gestor: secretos_gcp.GestorSecretosGCP | None = None,
) -> dict:
    """Genera un clip individual de video 2K (`MiniMax-H3`) con escudo G0 anti-PII y validación `G2-Media` (U-5.3)."""
    from . import compuertas

    texto_p = (prompt or "").strip()
    if len(texto_p) < 4:
        raise ValueError("El prompt de video para MiniMax-H3 debe contener al menos 4 caracteres.")
    if compuertas.evaluar_g0(texto_p)["contiene_sensibles"]:
        raise ErrorMiniMaxMultimodal(
            "Bloqueo Zero-Trust G0: el prompt de video contiene PII o secretos; no se envía a MiniMax."
        )
    mod_v = (modelo or "MiniMax-H3").strip()
    if mod_v not in MODELOS_VIDEO_PERMITIDOS:
        raise ErrorMiniMaxMultimodal(f"Modelo de video no permitido en M Plan Explore: {mod_v!r}")

    cmd_base = _binario_mmx() if mmx_runner is None else ("mmx",)
    if not cmd_base:
        raise ErrorMiniMaxMultimodal("El ejecutable mmx (>= 1.0.19) no está disponible en el host.")

    from .seguridad_azure import entorno_cli_suscripcion

    destino = Path(ruta_salida)
    destino.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="or27-mmx-clip-", ignore_cleanup_errors=True) as tmp:
        env = preparar_entorno_mmx(entorno_cli_suscripcion("mmx", config_dir=Path(tmp) / "azure-clean"), Path(tmp), gestor=gestor)
        ejecutor = mmx_runner or (
            lambda a, e: subprocess.run(a, stdin=subprocess.DEVNULL, capture_output=True, env=e, timeout=600, creationflags=_FLAGS)
        )
        args_v = [
            *cmd_base,
            "video",
            "generate",
            "--model",
            mod_v,
            "--prompt",
            texto_p,
            "--output-file",
            str(destino),
            "--non-interactive",
            "--no-color",
            "--output",
            "json",
        ]
        if first_frame is not None and Path(first_frame).is_file():
            args_v.extend(["--first-frame", str(first_frame)])
        res_v = ejecutor(args_v, env)
        if res_v.returncode != 0:
            raise ErrorMiniMaxMultimodal(f"mmx video generate falló con código {res_v.returncode}.")
        insp_v = inspeccionar_artefacto_multimedia_g2(destino, ffprobe_runner=ffprobe_runner)
        if not insp_v["valido"]:
            raise ErrorMiniMaxMultimodal("G2-Media rechazó video generado: " + "; ".join(insp_v["errores"]))
        return {"ok": True, "tipo": "video", "modelo": mod_v, **insp_v}


def ejecutar_storyboard_multimedia(
    storyboard: dict,
    carpeta_salida: Path,
    *,
    mmx_runner=None,
    ffprobe_runner=None,
    gestor: secretos_gcp.GestorSecretosGCP | None = None,
) -> dict:
    """Materializa determinísticamente escenas Video H3, Locución Speech-2.8-HD y Música (Lyria 4 o MiniMax 3.0) con validación G2."""
    destino = Path(carpeta_salida)
    destino.mkdir(parents=True, exist_ok=True)
    requiere_mmx = bool(storyboard.get("videos") or storyboard.get("locuciones")) or any(
        not str(m.get("modelo") or "music-3.0").startswith("lyria") for m in (storyboard.get("musica") or [])
    )
    cmd_base = (_binario_mmx() if mmx_runner is None else ("mmx",)) if requiere_mmx else ()
    if requiere_mmx and not cmd_base:
        raise ErrorMiniMaxMultimodal("El ejecutable mmx (>= 1.0.19) no está disponible en el host.")

    from .seguridad_azure import entorno_cli_suscripcion

    producidos: list[dict] = []
    with tempfile.TemporaryDirectory(prefix="or27-mmx-studio-", ignore_cleanup_errors=True) as tmp:
        env = preparar_entorno_mmx(entorno_cli_suscripcion("mmx", config_dir=Path(tmp) / "azure-clean"), Path(tmp), gestor=gestor)
        ejecutor = mmx_runner or (
            lambda a, e: subprocess.run(a, stdin=subprocess.DEVNULL, capture_output=True, env=e, timeout=600, creationflags=_FLAGS)
        )

        # 1) Video 2K con audio estéreo (MiniMax-H3)
        for idx, escena in enumerate(storyboard.get("videos") or [], 1):
            modelo_v = str(escena.get("modelo") or "MiniMax-H3")
            if modelo_v not in MODELOS_VIDEO_PERMITIDOS:
                raise ErrorMiniMaxMultimodal(f"Modelo de video no permitido en M Plan Explore: {modelo_v!r}")
            nombre_v = str(escena.get("ruta") or f"video_{idx}.mp4")
            salida_v = destino / Path(nombre_v).name
            args_v = [
                *cmd_base,
                "video",
                "generate",
                "--model",
                modelo_v,
                "--prompt",
                str(escena.get("prompt") or ""),
                "--output-file",
                str(salida_v),
                "--non-interactive",
                "--no-color",
                "--output",
                "json",
            ]
            if escena.get("first_frame"):
                args_v.extend(["--first-frame", str(escena["first_frame"])])
            res_v = ejecutor(args_v, env)
            if res_v.returncode != 0:
                raise ErrorMiniMaxMultimodal(f"mmx video generate falló con código {res_v.returncode}.")
            insp_v = inspeccionar_artefacto_multimedia_g2(salida_v, ffprobe_runner=ffprobe_runner)
            if not insp_v["valido"]:
                raise ErrorMiniMaxMultimodal("G2-Media rechazó video generado: " + "; ".join(insp_v["errores"]))
            producidos.append({"tipo": "video", "modelo": modelo_v, **insp_v})

        # 2) Locución HD (speech-2.8-hd)
        for idx, loc in enumerate(storyboard.get("locuciones") or [], 1):
            modelo_s = str(loc.get("modelo") or "speech-2.8-hd")
            if modelo_s not in MODELOS_SPEECH_PERMITIDOS:
                raise ErrorMiniMaxMultimodal(f"Modelo de síntesis de voz no permitido: {modelo_s!r}")
            nombre_s = str(loc.get("ruta") or f"locucion_{idx}.mp3")
            salida_s = destino / Path(nombre_s).name
            args_s = [
                *cmd_base,
                "speech",
                "synthesize",
                "--model",
                modelo_s,
                "--text",
                str(loc.get("texto") or ""),
                "--out",
                str(salida_s),
                "--non-interactive",
                "--no-color",
                "--output",
                "json",
            ]
            res_s = ejecutor(args_s, env)
            if res_s.returncode != 0:
                raise ErrorMiniMaxMultimodal(f"mmx speech synthesize falló con código {res_s.returncode}.")
            insp_s = inspeccionar_artefacto_multimedia_g2(salida_s, ffprobe_runner=ffprobe_runner)
            if not insp_s["valido"]:
                raise ErrorMiniMaxMultimodal("G2-Media rechazó locución generada: " + "; ".join(insp_s["errores"]))
            producidos.append({"tipo": "locucion", "modelo": modelo_s, **insp_s})

        # 3) Música (Google DeepMind Lyria 4 o MiniMax music-3.0)
        for idx, mus in enumerate(storyboard.get("musica") or [], 1):
            modelo_m = str(mus.get("modelo") or "music-3.0")
            if modelo_m not in MODELOS_MUSICA_PERMITIDOS:
                raise ErrorMiniMaxMultimodal(f"Modelo de música no permitido: {modelo_m!r}")
            nombre_m = str(mus.get("ruta") or f"musica_{idx}.mp3")
            salida_m = destino / Path(nombre_m).name
            if modelo_m.startswith("lyria"):
                from . import lyria_integracion

                prompt_lyria = str(mus.get("prompt") or "")
                if mus.get("lyrics"):
                    prompt_lyria = f"{prompt_lyria}\n\n{mus['lyrics']}"
                fmt_lyria = "wav" if salida_m.suffix.casefold() == ".wav" else "mp3"
                try:
                    res_lyria = lyria_integracion.generar_musica_lyria(
                        prompt_lyria,
                        modelo=modelo_m,
                        formato_salida=fmt_lyria,
                        previous_interaction_id=str(mus.get("previous_interaction_id") or ""),
                        ruta_salida=salida_m,
                    )
                except Exception as exc:
                    raise ErrorMiniMaxMultimodal(f"Lyria ({modelo_m}) falló: {exc}") from exc
                insp_m = inspeccionar_artefacto_multimedia_g2(salida_m, ffprobe_runner=ffprobe_runner)
                if not insp_m["valido"]:
                    raise ErrorMiniMaxMultimodal("G2-Media rechazó pista musical Lyria: " + "; ".join(insp_m["errores"]))
                producidos.append(
                    {
                        "tipo": "musica",
                        "modelo": modelo_m,
                        "interaction_id": res_lyria.get("interaction_id", ""),
                        **insp_m,
                    }
                )
                continue

            args_m = [
                *cmd_base,
                "music",
                "generate",
                "--model",
                modelo_m,
                "--prompt",
                str(mus.get("prompt") or ""),
                "--out",
                str(salida_m),
                "--non-interactive",
                "--no-color",
                "--output",
                "json",
            ]
            if mus.get("lyrics"):
                args_m.extend(["--lyrics", str(mus["lyrics"])])
            res_m = ejecutor(args_m, env)
            if res_m.returncode != 0:
                raise ErrorMiniMaxMultimodal(f"mmx music generate falló con código {res_m.returncode}.")
            insp_m = inspeccionar_artefacto_multimedia_g2(salida_m, ffprobe_runner=ffprobe_runner)
            if not insp_m["valido"]:
                raise ErrorMiniMaxMultimodal("G2-Media rechazó pista musical generada: " + "; ".join(insp_m["errores"]))
            producidos.append({"tipo": "musica", "modelo": modelo_m, **insp_m})

    return {"ok": True, "total_artefactos": len(producidos), "artefactos": producidos}
