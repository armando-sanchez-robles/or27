"use strict";

/* ==========================================================================
   Gemelos Organizacionales y Estudios Digitales Vivos (#empresas · ADR-034)
   Campus Visual Dual (Plano Arquitectónico 2.5D SVG + Maqueta Espacial 3D
   en Canvas 60 FPS), Estantería Científica/Libros (arXiv · OpenAlex · Open
   Library + Bóveda Usuario), Silla del CEO (HITL) y Circuito Cerrado
   Empresa #2 (Agencia Radar) -> Empresa #1 (Estudio Imagineering & Hub).
   ========================================================================== */

(function () {
  const SVG_NS = "http://www.w3.org/2000/svg";

  const PRESETS_POR_EMPRESA = {
    "agencia-radar-maquetas-saas": [
      {
        titulo: "Predicción a 5 Años & Evolución de Productos (H1–H3)",
        escala: "corporativo",
        prompt: "Investiga señales débiles (CIPHER) y papers científicos sobre hacia dónde evolucionarán las plataformas de productividad y agentes empresariales en los próximos 12, 36 y 60 meses; emite predicciones bayesianas calibradas, aplica leyes TRIZ/Wardley/Curvas S de Bass y fabrica 3 prototipos diferenciados (H1, H2 y H3) junto con el Informe Ejecutivo en PDF."
      },
      {
        titulo: "Prospectiva Salud & Clínicas + Curvas S de Bass",
        escala: "corporativo",
        prompt: "Analiza la evolución tecnológica y qué demandará el mercado de clínicas dentales y consultorios médicos independientes a 1, 3 y 5 años; audita en Comité Escéptico Kill-Gate y construye el informe prospectivo PDF, modelo Excel de 4 hojas y 3 prototipos interactivos."
      },
      {
        titulo: "Radar FinOps IA & Sistemas Autónomos + 3 Prototipos",
        escala: "estudio",
        prompt: "Detecta señales tempranas de mercado y puntos de inflexión en gobierno de costos de IA y automatización operativa; proyecta curvas S de difusión de Bass y construye los 3 prototipos comparables en el Showroom vivo."
      },
      {
        titulo: "Futuro del Comercio & Nuevas Categorías (Outcome-Based)",
        escala: "corporativo",
        prompt: "Investiga cómo evolucionarán las herramientas B2B/Prosumer desde suscripciones por asiento hacia sistemas contratados por resultado garantizado, proponiendo nuevos productos ganadores con experimentos falsables de 7 días."
      },
      {
        titulo: "Physical AI & Virtual SoCs Automotrices/Robótica 2027–2030 (Wardley + Bass)",
        escala: "corporativo",
        prompt: "Investiga señales CIPHER y la transición Wardley de bancos físicos de ECUs hacia Virtual SoCs nativos Armv9 en la nube para vehículos definidos por software (SDV) y robótica autónoma; emite predicciones bayesianas 12/36/60 meses, curvas S de Bass y 3 prototipos B2B (H1 caos CAN-FD en CI, H2 homologación ISO 26262, H3 certificación autónoma Sim2Real)."
      }
    ],
    "estudio-imagineering-hub": [
      {
        titulo: "Libro Infantil Ilustrado PDF (Listo para Imprimir)",
        escala: "corporativo",
        prompt: "Diseña un cuento ilustrado en PDF para niños sobre una pequeña relojera de estrellas que aprende a transformar el miedo a la oscuridad en curiosidad, listo para imprimirse o venderse."
      },
      {
        titulo: "Podcast Conversacional Master -16 LUFS (.mp3)",
        escala: "corporativo",
        prompt: "Produce un episodio de podcast conversacional con dos locutores y música original sobre cómo las grandes decisiones creativas nacen de pequeños experimentos cotidianos."
      },
      {
        titulo: "Serie de Cortos de 2 Minutos (.mp4 + .srt)",
        escala: "corporativo",
        prompt: "Produce una serie de cortos animados de 2 minutos sobre dos exploradores que reactivan faros antiguos entre islas flotantes, cuidando continuidad visual del personaje, voces y música."
      },
      {
        titulo: "Página Web tipo Cómic / Webtoon con Historias",
        escala: "corporativo",
        prompt: "Crea una página web tipo cómic con historias ilustradas originales sobre mensajeros aéreos y bibliotecas sumergidas, con modo Webtoon vertical y globos de diálogo nítidos."
      },
      {
        titulo: "Canción Original 48 kHz & Co-Producción (Lyria 4)",
        escala: "corporativo",
        prompt: "Compón una canción original en español de 2 minutos con Lyria 4 en 48 kHz estéreo, con introducción de piano acústico, cuerdas cinematográficas, letra emotiva por secciones y portada oficial del single."
      },
      {
        titulo: "Libro Digital Multi-Formato EPUB 3 + PDF 2:3 + Kit Redes (Puntos de Control)",
        escala: "corporativo",
        prompt: "Diseña un libro digital ilustrado breve en proporción 2:3 (12 escenas, lectura de 10–20 minutos en español neutro y tono cercano para jóvenes de 13 a 35 años) sobre el valor del cuidado cotidiano en tiempos de hiperconexión. Entregables: EPUB 3 validado, PDF 2:3, PNG de cada página, kit de redes (12 verticales 1080×1920 en zona segura TikTok/Reels + 8 carruseles 1080×1350 con pies y hashtags), biblia de estilo, cuaderno de fidelidad e informe final de una página."
      },
      {
        titulo: "Digital Cockpit Automotriz IVI + Cluster & Bus CAN-FD Virtual (Physical AI)",
        escala: "corporativo",
        prompt: "Diseña un Digital Cockpit automotriz interactivo de doble pantalla (Instrument Cluster + Consola IVI + Radar ADAS 60 FPS) conectado a un SoC virtual Armv9 y bus CAN-FD con verificación CRC-15, banco de inyección de fallos ISO 26262 ASIL-D y manifiesto Android Automotive VHAL."
      },
      {
        titulo: "Impresión 3D Manifold en Blender 5.2 (.stl + .3mf Listos para Laminar)",
        escala: "corporativo",
        prompt: "Diseña en Blender para impresión 3D un engrane planetario y soporte mecánico en milímetros 100% watertight/manifold (.stl y .3mf) con espesor mínimo >= 1.6 mm, base plana en Z=0, hoja técnica de 4 vistas y visor 3D interactivo 360°."
      },
      {
        titulo: "Asset 3D Game-Ready en Blender 5.2 para Unity / Unreal (.glb + LODs + UCX)",
        escala: "corporativo",
        prompt: "Construye en Blender un asset 3D game-ready de torreta modular sci-fi para Unreal Engine y Unity con niveles de detalle LOD0 y LOD1, mapa UV sin solape, material PBR, colisionador convexo UCX_* y visor 3D 360°."
      },
      {
        titulo: "Estudio Fotográfico 3D de Producto & ArchViz en Blender 5.2 (Cycles + GLB)",
        escala: "corporativo",
        prompt: "Produce en Blender un packshot 3D comercial de diseño de productos con ciclorama infinito, iluminación de 3 softboxes, materiales físicos vidrio/metal Principled BSDF, etiqueta UV nítida sin texto deformado y modelo interactivo .glb para tienda online."
      }
    ]
  };

  const PRESETS_GENERICOS = [
    {
      titulo: "Crear Producto Digital Insignia v1.0",
      escala: "estudio",
      prompt: "Investiga el estado del arte, diseña la arquitectura, somete la propuesta a crítica sin complacencia y construye un producto digital interactivo completo verificado por G2."
    }
  ];

  const estadoEmp = {
    inicializado: false,
    empresas: [],
    empresaActiva: null,
    deptoSeleccionadoId: "",
    bibliotecaDepto: [],
    corridas: [],
    corridaActiva: null,
    vistaCampus: "2d", // "2d" | "3d"
    ceoPropuestaElegida: 1,
    sse: null,
    pollTimer: null,
    colaAnimacion: [],
    animTimer: null,
    deptoVisualActivo: "",
    versionVisualActiva: "v0.1",
    // Cámara y picking 3D
    raf3d: 0,
    yaw: -0.58,
    pitch: 0.56,
    zoom: 1.02,
    arrastrando3d: false,
    dragMoved: false,
    lastX: 0,
    lastY: 0,
    projectedBoxes: [],
    tInicio3d: performance.now()
  };

  function elSvg(tag, attrs = {}, text = null) {
    const n = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v != null) n.setAttribute(k, String(v));
    }
    if (text != null) n.textContent = text;
    return n;
  }

  function deptosSegunEscala(empresa, escala) {
    if (!empresa || !Array.isArray(empresa.departamentos)) return [];
    const esc = escala || $("companyScaleSelect").value || "estudio";
    const filtrados = empresa.departamentos.filter(d => !d.escalas || d.escalas.includes(esc));
    return (filtrados.length ? filtrados : empresa.departamentos).slice().sort((a, b) => (a.orden || 0) - (b.orden || 0));
  }

  function mostrarAvisoCorrida(msg) {
    const box = $("companyRunNotice");
    box.hidden = !msg;
    box.textContent = msg || "";
  }

  function estadoDeptoEnCorrida(deptoId) {
    const exp = estadoEmp.corridaActiva?.expediente;
    const mapa = exp?.departamentos || {};
    const info = mapa[deptoId];
    if (estadoEmp.deptoVisualActivo && estadoEmp.deptoVisualActivo === deptoId) {
      return info?.estado === "debate_critico" || info?.estado === "esperando_ceo" ? info.estado : "trabajando";
    }
    if (info?.estado) return info.estado;
    if (exp?.departamentos_en_guardia?.[deptoId]) return "en_guardia";
    return "en_espera";
  }

  function colorEstadoDepto(st, baseColor) {
    if (st === "trabajando") return "#14b88a";
    if (st === "debate_critico" || st === "esperando_ceo") return "#e5941a";
    if (st === "aprobado") return "#0f8a68";
    if (st === "en_guardia") return "#293d3d";
    return baseColor || "#1c4a46";
  }

  function etiquetaEstadoDepto(st) {
    return {
      en_espera: "En espera",
      en_guardia: "En guardia",
      trabajando: "Dailies activas",
      debate_critico: "Debate Crítico",
      esperando_ceo: "Silla del CEO",
      aprobado: "Aprobado ✓"
    }[st] || "Listo";
  }

  /* ------------------------------------------------------------------------
     Tarjetas de Empresas Gemelas y Encargos Sugeridos
     ------------------------------------------------------------------------ */
  function renderTarjetasEmpresas() {
    const grid = $("companyCardsGrid");
    grid.replaceChildren();
    for (const emp of estadoEmp.empresas) {
      const activa = estadoEmp.empresaActiva?.id === emp.id;
      const card = node("button", "companyCard" + (activa ? " active" : ""));
      card.type = "button";
      card.setAttribute("role", "option");
      card.setAttribute("aria-selected", String(activa));

      const top = node("div", "companyCardTop");
      const tipoPill = emp.arquetipo === "radar_y_maquetas_masivas"
        ? node("span", "guideMiniBadge p1", "Empresa #2 · Prospectiva & Venture Studio")
        : node("span", "guideMiniBadge g2plus", emp.id === "estudio-imagineering-hub" ? "Empresa #1 · Estudio & Hub Total" : "Empresa Clonada");
      const antiMast = emp.validacion_antimast?.valido
        ? node("span", "pill ok", "Anti-MAST ✓")
        : node("span", "pill wait", "Revisión familias");
      top.append(tipoPill, antiMast);

      const h3 = node("h3", "", emp.nombre);
      const desc = node("p", "", emp.descripcion || "");

      const stats = node("div", "companyCardStats");
      const nDeptos = (emp.departamentos || []).length;
      const fams = new Set((emp.departamentos || []).map(d => d.familia_ia));
      stats.append(
        node("span", "guideMiniBadge", `${nDeptos} departamentos`),
        node("span", "guideMiniBadge", `${fams.size} familias IA`),
        node("span", "guideMiniBadge", `📚 ${emp.total_obras_biblioteca || 0} obras en estantería`)
      );

      card.append(top, h3, desc, stats);
      card.onclick = () => seleccionarEmpresa(emp.id);
      grid.append(card);
    }
  }

  function renderPresetsEmpresa() {
    const tray = $("companyPresetChips");
    tray.replaceChildren();
    const emp = estadoEmp.empresaActiva;
    if (!emp) return;
    const lista = PRESETS_POR_EMPRESA[emp.id] || PRESETS_GENERICOS;
    for (const item of lista) {
      const btn = node("button", "companyPresetBtn", "✦ " + item.titulo);
      btn.type = "button";
      btn.onclick = () => {
        $("companyScaleSelect").value = item.escala || "estudio";
        $("companyBriefInput").value = item.prompt;
        renderCampusActual();
        $("companyBriefInput").focus();
      };
      tray.append(btn);
    }
  }

  async function seleccionarEmpresa(empresaId, conservarCorrida = false) {
    const emp = estadoEmp.empresas.find(x => x.id === empresaId) || estadoEmp.empresas[0];
    if (!emp) return;
    estadoEmp.empresaActiva = emp;
    label("selectedCompanyHeading", emp.nombre);
    label("selectedCompanyMeta", `Inspiración organizacional: ${emp.inspiracion || "Estudio multidisciplinario"} · ${emp.total_obras_biblioteca || 0} libros y papers científicos activos.`);

    if (!conservarCorrida && estadoEmp.corridaActiva && estadoEmp.corridaActiva.empresa_id !== emp.id) {
      detenerSeguimientoCorrida();
      estadoEmp.corridaActiva = null;
      estadoEmp.deptoVisualActivo = "";
      estadoEmp.versionVisualActiva = "v0.1";
    }

    const deptos = deptosSegunEscala(emp);
    if (!deptos.some(d => d.id === estadoEmp.deptoSeleccionadoId)) {
      estadoEmp.deptoSeleccionadoId = deptos[0]?.id || "";
    }

    renderTarjetasEmpresas();
    renderPresetsEmpresa();
    renderEstadoCorridaUI();
    renderCampusActual();
    await cargarInspectorDepartamento(estadoEmp.deptoSeleccionadoId);
  }

  /* ------------------------------------------------------------------------
     Plano Arquitectónico 2.5D en SVG Vivo + Cápsula Evolutiva Viajera
     ------------------------------------------------------------------------ */
  function partirTextoLineas(texto, maxChars, maxLineas = 2) {
    const limpio = String(texto || "").trim();
    if (!limpio) return [""];
    if (limpio.length <= maxChars) return [limpio];
    const palabras = limpio.split(/\s+/);
    const lineas = [];
    let actual = "";
    for (let i = 0; i < palabras.length; i++) {
      const p = palabras[i];
      const candidato = actual ? `${actual} ${p}` : p;
      if (candidato.length <= maxChars || !actual) {
        actual = candidato;
      } else {
        lineas.push(actual);
        if (lineas.length === maxLineas - 1) {
          const resto = palabras.slice(i).join(" ");
          lineas.push(resto.length > maxChars + 3 ? resto.slice(0, maxChars + 1).trimEnd() + "…" : resto);
          return lineas;
        }
        actual = p;
      }
    }
    if (actual) lineas.push(actual);
    return lineas.slice(0, maxLineas);
  }

  function estiloPastillaEstado2D(st) {
    if (st === "trabajando") {
      return {bg: "#0d4a3a", stroke: "#2bf0b3", fg: "#a8ffe3"};
    }
    if (st === "debate_critico" || st === "esperando_ceo") {
      return {bg: "#4d3209", stroke: "#ffb638", fg: "#ffe2a4"};
    }
    if (st === "aprobado") {
      return {bg: "#0e4737", stroke: "#5ce8b8", fg: "#baffea"};
    }
    if (st === "en_guardia") {
      return {bg: "#162425", stroke: "#354f4e", fg: "#9ab5b0"};
    }
    return {bg: "#1c3b3a", stroke: "#3a6e68", fg: "#d8f0e8"};
  }

  function calcularCoordenadas2D(deptos) {
    const W = 1040;
    const coords = new Map();
    const n = deptos.length;
    const cols = n <= 4 ? 2 : 3;
    const boxW = cols === 2 ? 476 : 314;
    const boxH = 142;
    const rowStep = 180;
    const topOffset = 60;
    const gapX = (W - 48 - cols * boxW) / Math.max(1, cols - 1);

    deptos.forEach((dep, idx) => {
      const fila = Math.floor(idx / cols);
      const colEnFila = idx % cols;
      // Recorrido serpentina arquitectónico para que los conectores fluyan limpio
      const col = fila % 2 === 1 ? (cols - 1 - colEnFila) : colEnFila;
      const x = 24 + col * (boxW + gapX);
      const y = topOffset + fila * rowStep;
      coords.set(dep.id, {x, y, w: boxW, h: boxH, cx: x + boxW / 2, cy: y + boxH / 2, fila, col});
    });
    const maxFila = Math.max(0, Math.floor((n - 1) / cols));
    return {coords, cols, width: W, height: Math.max(264, topOffset + maxFila * rowStep + boxH + 26)};
  }

  function renderCampus2D() {
    const stage = $("campus2dStage");
    stage.replaceChildren();
    const emp = estadoEmp.empresaActiva;
    if (!emp) return;

    const escala = estadoEmp.corridaActiva?.escala || $("companyScaleSelect").value || "estudio";
    const deptos = deptosSegunEscala(emp, escala);
    const {coords, cols, width, height} = calcularCoordenadas2D(deptos);
    const maxTituloLinea = cols === 2 ? 52 : 35;
    const maxRolesChars = cols === 2 ? 64 : 42;
    const maxSalidaChars = cols === 2 ? 40 : 25;

    const svg = elSvg("svg", {
      viewBox: `0 0 ${width} ${height}`,
      fill: "none",
      stroke: "none",
      role: "img",
      "aria-label": `Plano arquitectónico 2.5D de ${emp.nombre}`
    });

    // Definiciones de gradientes, recortes y filtros luminosos
    const defs = elSvg("defs");
    const glow = elSvg("filter", {id: "capsuleGlow", x: "-40%", y: "-40%", width: "180%", height: "180%"});
    glow.append(
      elSvg("feGaussianBlur", {stdDeviation: "4", result: "blur"}),
      elSvg("feMerge", {}, null)
    );
    glow.lastChild.append(
      elSvg("feMergeNode", {in: "blur"}),
      elSvg("feMergeNode", {in: "SourceGraphic"})
    );
    defs.append(glow);
    deptos.forEach((dep, idx) => {
      const box = coords.get(dep.id);
      if (!box) return;
      const cp = elSvg("clipPath", {id: `deptCardClip-${idx}`});
      cp.append(elSvg("rect", {x: box.x, y: box.y, width: box.w, height: box.h, rx: 13}));
      defs.append(cp);
    });
    svg.append(defs);

    // Retícula arquitectónica de fondo
    svg.append(elSvg("rect", {x: 0, y: 0, width, height, rx: 12, fill: "#0b1b1c"}));
    for (let gx = 32; gx < width; gx += 40) {
      svg.append(elSvg("line", {x1: gx, y1: 0, x2: gx, y2: height, stroke: "#132c2d", "stroke-width": 1}));
    }
    for (let gy = 32; gy < height; gy += 40) {
      svg.append(elSvg("line", {x1: 0, y1: gy, x2: width, y2: gy, stroke: "#132c2d", "stroke-width": 1}));
    }

    // Cinta superior de plano técnico con alto contraste
    svg.append(
      elSvg("rect", {x: 18, y: 12, width: width - 36, height: 32, rx: 9, fill: "#11292a", stroke: "#26524b", "stroke-width": 1.1}),
      elSvg("text", {
        x: 32,
        y: 32,
        fill: "#d8fbee",
        stroke: "none",
        "font-size": 12.2,
        "font-weight": 700,
        "letter-spacing": "0.06em"
      }, `PLANO ORGANIZACIONAL VIVO · ${emp.nombre.toUpperCase()} · ESCALA ${escala.toUpperCase()}`)
    );

    // 1) Puentes, conductos y flechas direccionales entre departamentos
    const edgesGroup = elSvg("g");
    deptos.forEach((dep, idx) => {
      const dst = coords.get(dep.id);
      const padres = (dep.recibe_de || []).filter(pid => coords.has(pid));
      const origenes = padres.length ? padres : (idx > 0 ? [deptos[idx - 1].id] : []);
      for (const pid of origenes) {
        const src = coords.get(pid);
        if (!src || !dst) continue;
        const stDst = estadoDeptoEnCorrida(dep.id);
        const activo = stDst === "trabajando" || stDst === "aprobado" || stDst === "debate_critico";
        const mx = (src.cx + dst.cx) / 2;
        const my = (src.cy + dst.cy) / 2 - (src.fila === dst.fila ? 20 : 0);
        const colLinea = dep.es_critico
          ? (activo ? "#ffb638" : "#a8792e")
          : (activo ? "#2ff2b3" : "#3d7e74");
        const dPath = `M ${src.cx} ${src.cy} Q ${mx} ${my} ${dst.cx} ${dst.cy}`;
        edgesGroup.append(
          elSvg("path", {
            d: dPath,
            fill: "none",
            stroke: colLinea,
            "stroke-width": activo ? 3.0 : 2.0,
            "stroke-dasharray": dep.es_critico ? "7 4" : (activo ? "none" : "5 4"),
            opacity: activo ? 0.98 : 0.85
          })
        );
        // Flecha direccional en el punto medio de la curva cuadrática (t = 0.5)
        const bx = 0.25 * src.cx + 0.5 * mx + 0.25 * dst.cx;
        const by = 0.25 * src.cy + 0.5 * my + 0.25 * dst.cy;
        const ang = Math.atan2(dst.cy - src.cy, dst.cx - src.cx) * (180 / Math.PI);
        edgesGroup.append(
          elSvg("polygon", {
            points: "-5,-4.5 6,0 -5,4.5",
            fill: colLinea,
            stroke: "#0b1b1c",
            "stroke-width": 0.9,
            transform: `translate(${bx.toFixed(1)}, ${by.toFixed(1)}) rotate(${ang.toFixed(1)})`
          })
        );
      }
    });
    // Flechas ámbar de devolución (Turnover Input Rejection: Receptor ↺ Emisor)
    const devoluciones = estadoEmp.corridaActiva?.expediente?.devoluciones_turnover || [];
    for (const tk of devoluciones) {
      const rec = coords.get(tk.de_receptor_id);
      const emi = coords.get(tk.hacia_emisor_id);
      if (!rec || !emi) continue;
      const mxR = (rec.cx + emi.cx) / 2;
      const myR = Math.min(rec.y, emi.y) - 24;
      edgesGroup.append(
        elSvg("path", {
          d: `M ${rec.cx} ${rec.y + 8} Q ${mxR} ${myR} ${emi.cx} ${emi.y + 8}`,
          fill: "none",
          stroke: "#ff9f1c",
          "stroke-width": 2.4,
          "stroke-dasharray": "6 4"
        }),
        elSvg("text", {
          x: mxR,
          y: myR - 4,
          fill: "#ffd166",
          stroke: "none",
          "font-size": 10.2,
          "font-weight": 700,
          "text-anchor": "middle"
        }, `↺ Devolución Input (#${tk.intento || 1})`)
      );
    }
    svg.append(edgesGroup);

    // 2) Salas / Edificios Departamentales
    const nodesGroup = elSvg("g");
    const capsulasActivas = [];

    deptos.forEach((dep, idx) => {
      const box = coords.get(dep.id);
      const st = estadoDeptoEnCorrida(dep.id);
      const esSel = dep.id === estadoEmp.deptoSeleccionadoId;
      const colBorde = esSel ? "#a6ffe0" : colorEstadoDepto(st, dep.color);
      const g = elSvg("g", {
        class: "campus2dDeptNode",
        "data-dept-id": dep.id,
        opacity: st === "en_guardia" ? "0.52" : "1"
      });

      const rolesTooltip = (dep.puestos || []).map(p => p.titulo).join(", ");
      g.append(elSvg("title", {}, `${dep.nombre}\nFamilia IA: ${(dep.familia_ia || "ia").toUpperCase()}\nRoles: ${rolesTooltip}\nSalida: ${dep.artefacto_salida || "capa.json"}`));

      // Sombra isométrica 2.5D
      g.append(elSvg("rect", {
        x: box.x + 5,
        y: box.y + 6,
        width: box.w,
        height: box.h,
        rx: 13,
        fill: "#050d0e",
        opacity: 0.8
      }));

      // Halo vivo cuando el departamento está trabajando o en debate crítico
      if (st === "trabajando" || st === "debate_critico" || st === "esperando_ceo") {
        g.append(elSvg("rect", {
          x: box.x - 4,
          y: box.y - 4,
          width: box.w + 8,
          height: box.h + 8,
          rx: 16,
          fill: "none",
          stroke: st === "trabajando" ? "#29f0b4" : "#f7b334",
          "stroke-width": 2.4,
          opacity: 0.88
        }));
        capsulasActivas.push({box, dep, st});
      }

      // Caja principal de la sala
      g.append(elSvg("rect", {
        class: "deptBoxBg",
        x: box.x,
        y: box.y,
        width: box.w,
        height: box.h,
        rx: 13,
        fill: esSel ? "#183c38" : "#112829",
        stroke: colBorde,
        "stroke-width": esSel ? 2.6 : 1.8
      }));

      // Barra superior cromática recortada limpiamente al borde superior de la tarjeta
      const headerGroup = elSvg("g", {"clip-path": `url(#deptCardClip-${idx})`});
      headerGroup.append(
        elSvg("rect", {
          x: box.x,
          y: box.y,
          width: box.w,
          height: 30,
          fill: dep.color || "#14594a"
        }),
        elSvg("line", {
          x1: box.x,
          y1: box.y + 30,
          x2: box.x + box.w,
          y2: box.y + 30,
          stroke: "#ffffff",
          "stroke-opacity": 0.16,
          "stroke-width": 1
        })
      );
      g.append(headerGroup);

      // Re-trazar borde exterior para nitidez sobre la banda superior
      g.append(elSvg("rect", {
        x: box.x,
        y: box.y,
        width: box.w,
        height: box.h,
        rx: 13,
        fill: "none",
        stroke: colBorde,
        "stroke-width": esSel ? 2.6 : 1.8
      }));

      // Familia IA y sello Crítico / Paralelo
      const tagFam = `${(dep.familia_ia || "ia").toUpperCase()}${dep.es_critico ? " · MESA CRÍTICA" : (dep.paralelo_grupo ? " · PARALELO" : "")}`;
      g.append(elSvg("text", {
        x: box.x + 12,
        y: box.y + 20,
        fill: "#ffffff",
        stroke: "none",
        "font-size": 11,
        "font-weight": 700,
        "letter-spacing": "0.03em"
      }, tagFam.slice(0, 32)));

      // Contador de estantería en esquina derecha dentro de cápsula oscura legible
      const nObras = dep.estanteria_resumen?.total_obras ?? 0;
      g.append(
        elSvg("rect", {
          x: box.x + box.w - 50,
          y: box.y + 6,
          width: 40,
          height: 19,
          rx: 9.5,
          fill: "#061415",
          "fill-opacity": 0.48
        }),
        elSvg("text", {
          x: box.x + box.w - 30,
          y: box.y + 19.5,
          fill: "#ffffff",
          stroke: "none",
          "font-size": 10.5,
          "font-weight": 700,
          "text-anchor": "middle"
        }, `📚 ${nObras}`)
      );

      // Nombre completo del departamento en hasta 2 líneas limpias sin truncar palabras
      const lineasTitulo = partirTextoLineas(dep.nombre, maxTituloLinea, 2);
      const textTitulo = elSvg("text", {
        x: box.x + 12,
        y: box.y + 51,
        fill: "#ffffff",
        stroke: "none",
        "font-size": 13.1,
        "font-weight": 700
      });
      lineasTitulo.forEach((linea, li) => {
        textTitulo.append(elSvg("tspan", {
          x: box.x + 12,
          dy: li === 0 ? 0 : 17
        }, linea));
      });
      g.append(textTitulo);

      // Roles especialistas resumidos con alto contraste
      const primerRol = dep.puestos?.[0]?.titulo || "Especialista";
      const textoRoles = `${(dep.puestos || []).length} roles · ${primerRol}`;
      const yRoles = lineasTitulo.length > 1 ? box.y + 90 : box.y + 76;
      g.append(elSvg("text", {
        x: box.x + 12,
        y: yRoles,
        fill: "#cce8df",
        stroke: "none",
        "font-size": 11.2,
        "font-weight": 500
      }, textoRoles.length > maxRolesChars ? textoRoles.slice(0, maxRolesChars - 1).trimEnd() + "…" : textoRoles));

      // Separador inferior de sala
      g.append(elSvg("line", {
        x1: box.x + 12,
        y1: box.y + 107,
        x2: box.x + box.w - 12,
        y2: box.y + 107,
        stroke: "#234a46",
        "stroke-width": 1
      }));

      // Capa de salida OpenUSD + Pastilla de estado actual con contraste garantizado
      const salidaRaw = dep.artefacto_salida || "capa.json";
      const salidaCorta = salidaRaw.length > maxSalidaChars ? salidaRaw.slice(0, maxSalidaChars - 1) + "…" : salidaRaw;
      g.append(elSvg("text", {
        x: box.x + 12,
        y: box.y + 127,
        fill: "#8ff5d0",
        stroke: "none",
        "font-size": 10.6,
        "font-weight": 600,
        "font-family": "ui-monospace, Consolas, monospace"
      }, `→ ${salidaCorta}`));

      const txtEstado = etiquetaEstadoDepto(st);
      const estPill = estiloPastillaEstado2D(st);
      const pillW = Math.max(72, Math.round(txtEstado.length * 6.2 + 16));
      const pillX = box.x + box.w - 11 - pillW;
      g.append(
        elSvg("rect", {
          x: pillX,
          y: box.y + 113,
          width: pillW,
          height: 20,
          rx: 10,
          fill: estPill.bg,
          stroke: estPill.stroke,
          "stroke-width": 1
        }),
        elSvg("text", {
          x: pillX + pillW / 2,
          y: box.y + 126.8,
          fill: estPill.fg,
          stroke: "none",
          "font-size": 10.2,
          "font-weight": 700,
          "text-anchor": "middle"
        }, txtEstado)
      );

      g.onclick = () => {
        estadoEmp.deptoSeleccionadoId = dep.id;
        renderCampusActual();
        cargarInspectorDepartamento(dep.id);
      };
      nodesGroup.append(g);
    });
    svg.append(nodesGroup);

    // 3) Cápsula Viajera del Producto (o Cápsula Final v1.0 en el último departamento al completar)
    if (!capsulasActivas.length && estadoEmp.corridaActiva?.status === "completada" && deptos.length) {
      const ult = deptos[deptos.length - 1];
      capsulasActivas.push({box: coords.get(ult.id), dep: ult, st: "aprobado"});
    }
    for (const cap of capsulasActivas) {
      if (!cap.box) continue;
      const cg = elSvg("g", {filter: "url(#capsuleGlow)"});
      const cx = cap.box.cx;
      const cy = cap.box.y - 12;
      const colCap = cap.st === "debate_critico" || cap.st === "esperando_ceo" ? "#ffb638" : "#2bf0b3";
      cg.append(
        elSvg("rect", {x: cx - 48, y: cy - 12, width: 96, height: 22, rx: 11, fill: "#07201b", stroke: colCap, "stroke-width": 2}),
        elSvg("circle", {cx: cx - 34, cy: cy - 1, r: 4.5, fill: colCap}),
        elSvg("text", {
          x: cx + 6,
          y: cy + 3,
          fill: "#ebfff8",
          "font-size": 10.5,
          "font-weight": 700,
          "text-anchor": "middle",
          "font-family": "ui-monospace, Consolas, monospace"
        }, `USD ${estadoEmp.versionVisualActiva || estadoEmp.corridaActiva?.version_usd || "v0.1"}`)
      );
      svg.append(cg);
    }

    stage.append(svg);
  }

  /* ------------------------------------------------------------------------
     Maqueta Espacial 3D Interactiva en <canvas> (60 FPS, 0 dependencias CDN)
     ------------------------------------------------------------------------ */
  function proyectarPunto3D(x, y, z, w, h) {
    const cosY = Math.cos(estadoEmp.yaw);
    const sinY = Math.sin(estadoEmp.yaw);
    const cosP = Math.cos(estadoEmp.pitch);
    const sinP = Math.sin(estadoEmp.pitch);

    const rx = x * cosY - z * sinY;
    const rz = x * sinY + z * cosY;
    const ry = y * cosP - rz * sinP;
    const rz2 = y * sinP + rz * cosP + 9.2;

    const fov = Math.min(w, h) * 0.92 * estadoEmp.zoom;
    const scale = fov / Math.max(2.2, rz2);
    return {
      sx: w * 0.5 + rx * scale,
      sy: h * 0.54 - ry * scale,
      depth: rz2,
      scale
    };
  }

  function dibujarPrisma3D(ctx, cx, cz, ancho, alto, prof, colorTop, colorSide, bordeCol, w, h) {
    const hw = ancho / 2;
    const hd = prof / 2;
    const b0 = proyectarPunto3D(cx - hw, 0, cz - hd, w, h);
    const b1 = proyectarPunto3D(cx + hw, 0, cz - hd, w, h);
    const b2 = proyectarPunto3D(cx + hw, 0, cz + hd, w, h);
    const b3 = proyectarPunto3D(cx - hw, 0, cz + hd, w, h);

    const t0 = proyectarPunto3D(cx - hw, alto, cz - hd, w, h);
    const t1 = proyectarPunto3D(cx + hw, alto, cz - hd, w, h);
    const t2 = proyectarPunto3D(cx + hw, alto, cz + hd, w, h);
    const t3 = proyectarPunto3D(cx - hw, alto, cz + hd, w, h);

    const caras = [
      {pts: [b0, b1, t1, t0], fill: colorSide},
      {pts: [b1, b2, t2, t1], fill: colorSide},
      {pts: [b2, b3, t3, t2], fill: colorSide},
      {pts: [b3, b0, t0, t3], fill: colorSide}
    ].sort((a, b) => {
      const da = a.pts.reduce((s, p) => s + p.depth, 0);
      const db2 = b.pts.reduce((s, p) => s + p.depth, 0);
      return db2 - da;
    });

    ctx.lineWidth = 1.3;
    ctx.strokeStyle = bordeCol;
    for (const c of caras) {
      ctx.beginPath();
      ctx.moveTo(c.pts[0].sx, c.pts[0].sy);
      for (let i = 1; i < 4; i++) ctx.lineTo(c.pts[i].sx, c.pts[i].sy);
      ctx.closePath();
      ctx.fillStyle = c.fill;
      ctx.fill();
      ctx.stroke();
    }

    // Techo luminoso del edificio departamental
    ctx.beginPath();
    ctx.moveTo(t0.sx, t0.sy);
    ctx.lineTo(t1.sx, t1.sy);
    ctx.lineTo(t2.sx, t2.sy);
    ctx.lineTo(t3.sx, t3.sy);
    ctx.closePath();
    ctx.fillStyle = colorTop;
    ctx.fill();
    ctx.lineWidth = 1.8;
    ctx.strokeStyle = bordeCol;
    ctx.stroke();

    const xs = [b0.sx, b1.sx, b2.sx, b3.sx, t0.sx, t1.sx, t2.sx, t3.sx];
    const ys = [b0.sy, b1.sy, b2.sy, b3.sy, t0.sy, t1.sy, t2.sy, t3.sy];
    return {
      centerTop: proyectarPunto3D(cx, alto + 0.22, cz, w, h),
      minX: Math.min(...xs),
      maxX: Math.max(...xs),
      minY: Math.min(...ys),
      maxY: Math.max(...ys),
      depth: (t0.depth + t2.depth) * 0.5
    };
  }

  function dibujarFrameCampus3D(now) {
    if (estadoEmp.vistaCampus !== "3d" || $("companies").hidden) {
      estadoEmp.raf3d = 0;
      return;
    }
    const canvas = $("campus3dCanvas");
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const w = 940;
    const h = 430;
    const targetW = Math.round(w * dpr);
    const targetH = Math.round(h * dpr);
    if (canvas.width !== targetW || canvas.height !== targetH) {
      canvas.width = targetW;
      canvas.height = targetH;
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    const emp = estadoEmp.empresaActiva;
    if (!emp) return;
    const escala = estadoEmp.corridaActiva?.escala || $("companyScaleSelect").value || "estudio";
    const deptos = deptosSegunEscala(emp, escala);
    const tSec = (now - estadoEmp.tInicio3d) * 0.001;

    // 1) Piso de retícula espacial 3D
    ctx.strokeStyle = "rgba(46, 122, 108, 0.24)";
    ctx.lineWidth = 1;
    for (let g = -4.5; g <= 4.5; g += 0.9) {
      const a = proyectarPunto3D(g, 0, -3.6, w, h);
      const b = proyectarPunto3D(g, 0, 3.6, w, h);
      ctx.beginPath();
      ctx.moveTo(a.sx, a.sy);
      ctx.lineTo(b.sx, b.sy);
      ctx.stroke();

      const c = proyectarPunto3D(-4.5, 0, g * 0.8, w, h);
      const d = proyectarPunto3D(4.5, 0, g * 0.8, w, h);
      ctx.beginPath();
      ctx.moveTo(c.sx, c.sy);
      ctx.lineTo(d.sx, d.sy);
      ctx.stroke();
    }

    // Posiciones 3D por departamento
    const posMap = new Map();
    deptos.forEach((dep, idx) => {
      const p = dep.pos_3d || {
        x: ((idx % 3) - 1) * 2.4,
        y: 0,
        z: (Math.floor(idx / 3) - 0.8) * 2.1
      };
      posMap.set(dep.id, {x: Number(p.x || 0), z: Number(p.z || 0), dep});
    });

    // 2) Puentes elevados de transferencia y partículas viajeras
    deptos.forEach((dep, idx) => {
      const dst = posMap.get(dep.id);
      const padres = (dep.recibe_de || []).filter(pid => posMap.has(pid));
      const origenes = padres.length ? padres : (idx > 0 ? [deptos[idx - 1].id] : []);
      const stDst = estadoDeptoEnCorrida(dep.id);
      for (const pid of origenes) {
        const src = posMap.get(pid);
        if (!src || !dst) continue;
        const p1 = proyectarPunto3D(src.x, 0.42, src.z, w, h);
        const pm = proyectarPunto3D((src.x + dst.x) * 0.5, 0.82, (src.z + dst.z) * 0.5, w, h);
        const p2 = proyectarPunto3D(dst.x, 0.42, dst.z, w, h);

        const activo = stDst === "trabajando" || stDst === "aprobado" || stDst === "debate_critico";
        ctx.beginPath();
        ctx.moveTo(p1.sx, p1.sy);
        ctx.quadraticCurveTo(pm.sx, pm.sy, p2.sx, p2.sy);
        ctx.strokeStyle = dep.es_critico
          ? (activo ? "rgba(245, 174, 52, 0.9)" : "rgba(156, 108, 36, 0.45)")
          : (activo ? "rgba(45, 238, 177, 0.9)" : "rgba(52, 118, 106, 0.45)");
        ctx.lineWidth = activo ? 2.6 : 1.4;
        ctx.stroke();

        // Cápsula orbital viajando sobre el puente hacia el departamento activo
        if (stDst === "trabajando" || stDst === "debate_critico" || (!estadoEmp.corridaActiva && idx === (Math.floor(tSec * 0.7) % Math.max(1, deptos.length)))) {
          const u = (tSec * 0.85) % 1;
          const bx = (1 - u) * (1 - u) * src.x + 2 * (1 - u) * u * ((src.x + dst.x) * 0.5) + u * u * dst.x;
          const bz = (1 - u) * (1 - u) * src.z + 2 * (1 - u) * u * ((src.z + dst.z) * 0.5) + u * u * dst.z;
          const by = 0.42 + Math.sin(u * Math.PI) * 0.45;
          const pc = proyectarPunto3D(bx, by, bz, w, h);
          ctx.beginPath();
          ctx.arc(pc.sx, pc.sy, 6.2, 0, Math.PI * 2);
          ctx.fillStyle = dep.es_critico ? "#ffbe42" : "#34f5b8";
          ctx.shadowColor = ctx.fillStyle;
          ctx.shadowBlur = 14;
          ctx.fill();
          ctx.shadowBlur = 0;
        }
      }
    });

    // 3) Ordenar edificios por profundidad del pintor (far -> near)
    const ordenPintor = deptos.map(dep => {
      const p = posMap.get(dep.id);
      const centro = proyectarPunto3D(p.x, 0.5, p.z, w, h);
      return {dep, p, depth: centro.depth};
    }).sort((a, b) => b.depth - a.depth);

    const hitBoxes = [];
    for (const {dep, p} of ordenPintor) {
      const st = estadoDeptoEnCorrida(dep.id);
      const esSel = dep.id === estadoEmp.deptoSeleccionadoId;
      const pulso = st === "trabajando" ? 0.14 * Math.sin(tSec * 5.0) : 0;
      const alto = (dep.es_critico ? 1.18 : 0.92) + (esSel ? 0.12 : 0) + pulso;
      const colTop = st === "trabajando"
        ? "rgba(32, 212, 155, 0.92)"
        : st === "debate_critico" || st === "esperando_ceo"
          ? "rgba(235, 158, 36, 0.92)"
          : st === "aprobado"
            ? "rgba(18, 148, 112, 0.88)"
            : (dep.color || "#185c4d");
      const colSide = esSel ? "rgba(26, 78, 70, 0.92)" : "rgba(16, 44, 43, 0.9)";
      const borde = esSel ? "#b2ffe0" : (st === "trabajando" ? "#3df5bc" : "#3a7d72");

      const box = dibujarPrisma3D(ctx, p.x, p.z, 1.24, Math.max(0.55, alto), 1.04, colTop, colSide, borde, w, h);
      hitBoxes.push({id: dep.id, ...box});

      // Etiqueta flotante de alto contraste sobre el edificio 3D
      const lblX = box.centerTop.sx;
      const lblY = box.centerTop.sy - 8;
      const sinPrefijo = dep.nombre.replace(/^\d+[A-Z]?\s*·\s*/, "");
      const corto = sinPrefijo.length > 27 ? sinPrefijo.slice(0, 26).trimEnd() + "…" : sinPrefijo;
      ctx.font = "650 11.5px 'Segoe UI', system-ui, sans-serif";
      const tw = ctx.measureText(corto).width + 16;
      ctx.fillStyle = esSel ? "rgba(10, 118, 93, 0.96)" : "rgba(7, 20, 21, 0.92)";
      ctx.strokeStyle = borde;
      ctx.lineWidth = 1.25;
      ctx.beginPath();
      ctx.roundRect(lblX - tw / 2, lblY - 15, tw, 21, 6);
      ctx.fill();
      ctx.stroke();

      ctx.fillStyle = "#ffffff";
      ctx.textAlign = "center";
      ctx.fillText(corto, lblX, lblY);

      const badgeFam = `${(dep.familia_ia || "").toUpperCase()} · 📚${dep.estanteria_resumen?.total_obras ?? 0}`;
      ctx.font = "700 10px ui-monospace, Consolas, monospace";
      const fw = ctx.measureText(badgeFam).width + 12;
      ctx.fillStyle = "rgba(6, 17, 18, 0.88)";
      ctx.beginPath();
      ctx.roundRect(lblX - fw / 2, lblY - 33, fw, 16, 8);
      ctx.fill();
      ctx.fillStyle = "#a6ffe0";
      ctx.fillText(badgeFam, lblX, lblY - 21.5);
    }

    // Guardar en orden near -> far para hit-testing preciso al hacer clic
    estadoEmp.projectedBoxes = hitBoxes.reverse();
    estadoEmp.raf3d = requestAnimationFrame(dibujarFrameCampus3D);
  }

  function iniciarLoop3D() {
    if (!estadoEmp.raf3d) {
      estadoEmp.raf3d = requestAnimationFrame(dibujarFrameCampus3D);
    }
  }

  function renderCampusActual() {
    const es3d = estadoEmp.vistaCampus === "3d";
    $("campus2dStage").hidden = es3d;
    $("campus3dWrap").hidden = !es3d;
    $("campusView2dBtn").classList.toggle("active", !es3d);
    $("campusView3dBtn").classList.toggle("active", es3d);
    if (es3d) iniciarLoop3D();
    else renderCampus2D();
  }

  /* ------------------------------------------------------------------------
     Inspector de Departamento + Estantería Científica y Bóveda de Libros
     ------------------------------------------------------------------------ */
  async function cargarInspectorDepartamento(deptoId) {
    const emp = estadoEmp.empresaActiva;
    if (!emp || !deptoId) return;
    const dep = (emp.departamentos || []).find(d => d.id === deptoId) || emp.departamentos?.[0];
    if (!dep) return;

    estadoEmp.deptoSeleccionadoId = dep.id;
    label("deptInspectorTitle", dep.nombre);
    label("deptInspectorFamilyBadge", `Familia ${(dep.familia_ia || "").toUpperCase()} · ${dep.modelo_sugerido || "arbitraje"}`);
    label("companyActiveDeptPill", `Inspeccionando: ${dep.nombre} (${(dep.familia_ia || "").toUpperCase()})`);

    const badgeAnti = $("deptInspectorAntiMastBadge");
    if (dep.es_critico) {
      badgeAnti.className = "pill wait";
      badgeAnti.textContent = "Mesa Crítica Independiente (Anti-MAST)";
    } else {
      badgeAnti.className = "pill ok";
      badgeAnti.textContent = dep.paralelo_grupo ? "Pista de Producción Paralela" : "Departamento Productor";
    }

    // Gerente de Área (Accountable) y Puestos Especialistas (Responsible)
    const stCorrida = estadoEmp.corridaActiva?.expediente?.departamentos?.[dep.id];
    const stGuardia = estadoEmp.corridaActiva?.expediente?.departamentos_en_guardia?.[dep.id];
    const mgrBox = $("deptManagerBox");
    mgrBox.replaceChildren();
    const tituloGerente = stCorrida?.gerente || dep.gerente?.titulo || `Gerente · ${dep.nombre}`;
    const descGerente = dep.gerente?.responsabilidad_raci || "Accountable (A) — Asigna tareas, dirige Dailies internas y firma salida.";
    mgrBox.append(
      node("strong", "", `👔 ${tituloGerente}`),
      node("span", "", stGuardia ? stGuardia.motivo : descGerente)
    );

    const rolesBox = $("deptRolesList");
    rolesBox.replaceChildren();
    for (const puesto of dep.puestos || []) {
      const item = node("div", "deptRoleItem");
      item.append(
        node("strong", "", puesto.titulo),
        node("span", "", puesto.enfoque || "")
      );
      rolesBox.append(item);
    }

    // Caja de Herramientas Reales (Scoped Toolbox)
    const toolsBox = $("deptToolsBox");
    toolsBox.replaceChildren();
    const autorizadas = stCorrida?.herramientas_autorizadas || dep.herramientas || [];
    const usadasSet = new Set(stCorrida?.herramientas_usadas || []);
    if (!autorizadas.length) {
      toolsBox.append(node("span", "meta", "Estantería RAG L3 + Síntesis estructurada"));
    } else {
      for (const hId of autorizadas) {
        const usada = usadasSet.has(hId);
        toolsBox.append(
          node("span", "guideMiniBadge" + (usada ? " p1" : ""), (usada ? "✓ " : "🔧 ") + hId)
        );
      }
    }

    // Dailies Internas (Especialista <-> Gerente) y Compuerta Bilateral de Input (Turnover)
    const dtBox = $("deptDailiesTurnoverBox");
    const dailies = stCorrida?.historial_dailies || [];
    const actaIn = stCorrida?.acta_recepcion_input;
    const devsDepto = (estadoEmp.corridaActiva?.expediente?.devoluciones_turnover || []).filter(
      t => t.de_receptor_id === dep.id || t.hacia_emisor_id === dep.id
    );
    if (dailies.length || actaIn || devsDepto.length) {
      dtBox.hidden = false;
      dtBox.replaceChildren(node("strong", "", "Bitácora de Dailies Internas y Compuerta de Recepción (Input Gate):"));
      const ulDt = node("ul");
      if (actaIn) {
        ulDt.append(node(
          "li",
          "",
          `Recepción de Input desde ${actaIn.emisor_nombre}: ${actaIn.aceptado_como_input ? "ACEPTADO ✓" : "DEVUELTO"} (Inspector Anti-MAST: ${(actaIn.familia_inspectora_input || "").toUpperCase()}).`
        ));
      }
      for (const dv of devsDepto) {
        ulDt.append(node("li", "", `↺ Ticket #${dv.intento}: ${dv.instruccion}`));
      }
      for (const dl of dailies) {
        ulDt.append(node(
          "li",
          "",
          `Dailies Ronda ${dl.ronda} (${dl.gerente}): ${dl.cumple_dod ? "Aprobado DoD ✓" : "Solicitó ajustes"} — ${dl.resumen || ""}`
        ));
      }
      dtBox.append(ulDt);
    } else {
      dtBox.hidden = true;
      dtBox.replaceChildren();
    }

    // Notas de crítica Braintrust / Red-Team si la corrida activa pasó por este departamento
    const critBox = $("deptCritiqueBox");
    const notasCrit = stCorrida?.notas_critica || [];
    if (notasCrit.length) {
      critBox.hidden = false;
      critBox.replaceChildren(node("strong", "", "Dictamen sin complacencia emitido en esta corrida:"));
      const ul = node("ul");
      for (const n of notasCrit) ul.append(node("li", "", n));
      critBox.append(ul);
    } else {
      critBox.hidden = true;
      critBox.replaceChildren();
    }

    // Playbook destilado (<= 4 KiB)
    const pbBox = $("deptPlaybookBox");
    pbBox.replaceChildren();
    const pb = dep.playbook || {};
    for (const ley of pb.leyes_estado_del_arte || []) {
      pbBox.append(node("div", "deptPlaybookLaw", "• " + ley));
    }
    if ((pb.criterios_veto || []).length) {
      pbBox.append(node("div", "meta", "Criterios de veto: " + pb.criterios_veto.join(" · ")));
    }

    $("harvestQueryInput").value = dep.consulta_academia || "";

    // Consultar estantería real del departamento en la BD
    try {
      const res = await api(`empresas/${encodeURIComponent(emp.id)}/biblioteca?departamento_id=${encodeURIComponent(dep.id)}`);
      estadoEmp.bibliotecaDepto = res.obras || [];
      renderEstanteriaDepartamento(estadoEmp.bibliotecaDepto);
    } catch (_) {
      renderEstanteriaDepartamento([]);
    }
  }

  function renderEstanteriaDepartamento(obras) {
    label("deptBookshelfCount", `${obras.length} ${obras.length === 1 ? "obra indexada" : "obras indexadas"}`);
    const list = $("deptBookshelfList");
    list.replaceChildren();
    if (!obras.length) {
      list.append(node("p", "meta", "Aún no hay libros o papers en este departamento. Usa el botón de cosecha Open-Access o sube un libro propio."));
      return;
    }
    for (const ob of obras) {
      const card = node("div", "bookshelfItem");
      const top = node("div", "bookshelfItemTop");
      const esLibro = !String(ob.tipo_obra || "").includes("paper");
      top.append(
        node("strong", "", ob.titulo),
        node("span", "guideMiniBadge" + (esLibro ? " p2" : " p1"), esLibro ? "Libro" : "Paper Científico")
      );
      const metaTxt = [
        ob.autores || "Autor institucional",
        ob.anio ? `(${ob.anio})` : "",
        ob.fuente || "Academia OR27",
        ob.identificador_externo || ""
      ].filter(Boolean).join(" · ");
      card.append(top, node("span", "bookshelfMeta", metaTxt));
      list.append(card);
    }
  }

  /* ------------------------------------------------------------------------
     Estado de Corrida Activa: Silla del CEO, Sinergia #2->#1, OpenUSD y G2
     ------------------------------------------------------------------------ */
  function renderEstadoCorridaUI() {
    const c = estadoEmp.corridaActiva;
    const statusPill = $("companyRunStatusPill");
    const verPill = $("companyUsdVersionPill");
    const linkWs = $("openCompanyTaskWorkspaceLink");
    const linkWsBottom = $("openRunPreviewWorkspaceBtn");

    if (!c) {
      statusPill.className = "pill";
      statusPill.textContent = "Campus listo";
      verPill.textContent = "OpenUSD v0.1";
      linkWs.hidden = true;
      linkWsBottom.hidden = true;
      $("ceoChairCard").hidden = true;
      $("promoteToHubCard").hidden = true;
      $("companyLiveFeed").replaceChildren(node("span", "meta", "Inicia una corrida para observar cómo la cápsula del producto evoluciona por cada departamento."));
      renderTimelineOpenUSD([]);
      renderEntregablesCorrida(null);
      return;
    }

    const verMostrar = estadoEmp.colaAnimacion.length ? estadoEmp.versionVisualActiva : (c.version_usd || "v0.1");
    const esDegradada = Boolean(c.expediente?.modo_degradado) || c.status === "incierta";
    statusPill.className = "pill " + (esDegradada ? "wait" : (tones[c.status] || "wait"));
    statusPill.textContent = esDegradada
      ? "Modo degradado · INCIERTO"
      : (stateNames[c.status] || c.status);
    verPill.textContent = "OpenUSD " + verMostrar;
    if (esDegradada && Array.isArray(c.expediente?.motivos_degradacion) && c.expediente.motivos_degradacion.length) {
      mostrarAvisoCorrida("Modo degradado (INCIERTO — sin motor IA vivo): " + c.expediente.motivos_degradacion.join(" · "));
    }

    const hrefTarea = taskHash(c.task_id);
    linkWs.href = hrefTarea;
    linkWs.hidden = false;
    linkWsBottom.href = hrefTarea;
    linkWsBottom.hidden = !["completada", "incierta"].includes(c.status);

    // Banner Silla del CEO y Puntos de Control Multi-Etapa (1..K HITL)
    if (c.status === "esperando_aprobacion") {
      $("ceoChairCard").hidden = false;
      const cpNum = Number(c.expediente?.esperando_checkpoint || 0);
      const cpTotal = Number(c.expediente?.total_checkpoints || 0);
      const cpTitulo = c.expediente?.titulo_checkpoint_activo || "";
      if (cpNum > 0 && cpTotal > 0) {
        label("ceoChairHeadingText", `Punto de Control ${cpNum}/${cpTotal} · Aprobación de Etapa antes de Escalar`);
        label("ceoChairMetaText", `${cpTitulo} — Revisa los entregables de esta etapa abajo en la bandeja de archivos y aprueba para avanzar al siguiente Punto de Control.`);
        label("ceoChairBadgePill", `Punto de Control ${cpNum}/${cpTotal}`);
      } else {
        label("ceoChairHeadingText", "Silla del CEO · Decisión Ejecutiva antes de Producción Paralela");
        label("ceoChairMetaText", "La Mesa Crítica (familia matemática independiente) auditó las propuestas. Elige la dirección ganadora y añade una directriz opcional antes de movilizar a los departamentos de producción.");
        label("ceoChairBadgePill", "Esperando decisión CEO");
      }
      const opciones = c.expediente?.opciones_silla_ceo || [];
      const optBox = $("ceoOptionsList");
      optBox.replaceChildren();
      opciones.forEach(op => {
        const sel = estadoEmp.ceoPropuestaElegida === op.id;
        const card = node("div", "ceoOptionCard" + (sel ? " selected" : ""));
        const scoreTxt = op.score_total ? ` · Score ${op.score_total}/100` : "";
        card.append(
          node("strong", "", `#${op.id} · ${op.nombre}${scoreTxt}`),
          node("p", "", op.enfoque || "")
        );
        if (op.pricing) card.append(node("span", "guideMiniBadge", op.pricing));
        card.onclick = () => {
          estadoEmp.ceoPropuestaElegida = op.id;
          renderEstadoCorridaUI();
        };
        optBox.append(card);
      });
    } else {
      $("ceoChairCard").hidden = true;
    }

    // Banner de Sinergia en 1 clic: Agencia Radar (Empresa #2) -> Hub de Evolución Total (Empresa #1)
    const esRadarCompletada = c.status === "completada" && c.expediente?.arquetipo === "radar_y_maquetas_masivas";
    $("promoteToHubCard").hidden = !esRadarCompletada;
    if (esRadarCompletada) {
      const selProp = $("promoteProposalSelect");
      selProp.replaceChildren(
        new Option("Maqueta #1 · Wedge Operativo (Recomendada MCDA)", "1"),
        new Option("Maqueta #2 · Copilot Multi-Equipo", "2"),
        new Option("Maqueta #3 · API & Compliance Vault", "3")
      );
      selProp.value = String(c.propuesta_seleccionada || 1);
    }

    // Bitácora en vivo de eventos departamentales
    const feed = $("companyLiveFeed");
    feed.replaceChildren();
    const evs = (c.eventos || []).slice(-10).reverse();
    if (!evs.length) {
      feed.append(node("span", "meta", "Preparando departamentos y estantería científica…"));
    } else {
      for (const ev of evs) {
        const row = node("div", "liveFeedRow");
        row.append(
          node("span", "liveFeedVer", ev.version_usd || "v0.1"),
          node("span", "", ev.resumen || "")
        );
        feed.append(row);
      }
    }

    renderTimelineOpenUSD(c.expediente?.versiones_usd || []);
    renderEntregablesCorrida(c);
  }

  function renderTimelineOpenUSD(versiones) {
    const slider = $("usdVersionRange");
    const list = $("usdTimelineList");
    list.replaceChildren();

    if (!versiones.length) {
      slider.max = "0";
      slider.value = "0";
      label("usdVersionStepLabel", "v0.1 · Brief inicial");
      list.append(node("p", "meta", "Cada departamento añadirá aquí su capa OpenUSD firmada y las citas de literatura consultadas."));
      return;
    }

    slider.max = String(versiones.length - 1);
    slider.value = String(versiones.length - 1);
    const actual = versiones[Number(slider.value)] || versiones[versiones.length - 1];
    label("usdVersionStepLabel", `${actual.version} · ${actual.departamento || actual.titulo || ""}`);

    versiones.forEach((v, idx) => {
      const item = node("div", "usdTimelineItem" + (idx === Number(slider.value) ? " highlighted" : ""));
      const top = node("div", "usdTimelineTop");
      top.append(
        node("span", "guideTaskCode", v.version),
        node("strong", "", v.departamento || v.titulo || "Capa"),
        v.familia_ia ? node("span", "guideMiniBadge", v.familia_ia.toUpperCase()) : node("span", "", "")
      );
      item.append(top, node("p", "", v.detalle || ""));
      if ((v.citas || []).length) {
        item.append(node("span", "bookshelfMeta", "Citas RAG aplicadas: " + v.citas.join(" | ")));
      }
      list.append(item);
    });
  }

  function renderEntregablesCorrida(corrida) {
    const list = $("companyDeliverablesList");
    list.replaceChildren();
    const archivos = corrida?.entregables || [];
    label("companyDeliverablesCount", `${archivos.length} ${archivos.length === 1 ? "archivo" : "archivos"}`);
    if (!archivos.length) {
      list.append(node("p", "meta", "Al concluir la verificación G2 aparecerán aquí las maquetas HTML, el servidor /healthz, activos SVG, modelo Excel .xlsx y biblia OpenUSD."));
      return;
    }
    const principalRuta = corrida?.expediente?.producto_principal
      || (archivos.find(x => x.es_producto_principal)?.ruta)
      || (archivos.find(x => !x.ruta.includes("/") && /\.(?:pdf|xlsx)$/i.test(x.ruta))?.ruta)
      || "";

    for (const f of archivos) {
      const esPrincipal = f.ruta === principalRuta;
      const a = node("a", "companyDeliverableLink" + (esPrincipal ? " primaryDeliverable" : ""));
      a.href = `/api/tareas/${encodeURIComponent(corrida.task_id)}/archivo/${f.ruta.split("/").map(encodeURIComponent).join("/")}`;
      a.download = f.ruta.split("/").pop();
      a.target = "_blank";
      a.rel = "noopener";
      a.append(
        node("span", "", esPrincipal ? `★ Descargar Producto Final: ${f.ruta}` : f.ruta),
        node("span", "meta", `${humanSize(f.bytes || 0)} · ${esPrincipal ? "LISTO" : "G2 ✓"}`)
      );
      list.append(a);
    }

    const bibTemp = corrida?.expediente?.temporada_biblia;
    const cardSerie = $("nextEpisodeSeriesCard");
    if (corrida?.status === "completada" && bibTemp?.es_serie) {
      cardSerie.hidden = false;
      const sigEp = Number(bibTemp.ultimo_episodio_producido || 1) + 1;
      label(
        "nextEpisodeSeriesMeta",
        `Serie «${bibTemp.titulo_serie}» · Episodios producidos: ${(bibTemp.episodios_producidos || []).length}. `
        + `Pulsa para rodar el Episodio ${sigEp} conservando la misma hoja de personaje canónica y elenco vocal.`
      );
      $("produceNextEpisodeBtn").textContent = `Rodar Episodio ${sigEp} (.mp4)`;
    } else {
      cardSerie.hidden = true;
    }
  }

  /* ------------------------------------------------------------------------
     Suscripción SSE en Tiempo Real + Cola Visual Suave de Cápsula
     ------------------------------------------------------------------------ */
  function detenerSeguimientoCorrida() {
    clearTimeout(estadoEmp.sseReconnectTimer);
    estadoEmp.sseReconnectTimer = null;
    estadoEmp.sseRetryAttempt = 0;
    estadoEmp.sseLastSeq = 0;
    estadoEmp.sseSeenSeqs = new Set();
    if (estadoEmp.sse) {
      estadoEmp.sse.close();
      estadoEmp.sse = null;
    }
    clearInterval(estadoEmp.pollTimer);
    estadoEmp.pollTimer = null;
    clearInterval(estadoEmp.animTimer);
    estadoEmp.animTimer = null;
    estadoEmp.colaAnimacion = [];
  }

  function encolarPasoVisual(deptoId, versionUsd) {
    if (!deptoId) return;
    const ultimo = estadoEmp.colaAnimacion[estadoEmp.colaAnimacion.length - 1];
    if (ultimo && ultimo.deptoId === deptoId && ultimo.versionUsd === versionUsd) return;
    estadoEmp.colaAnimacion.push({deptoId, versionUsd: versionUsd || "v0.1"});
    if (!estadoEmp.animTimer) {
      avanzarPasoVisual();
      estadoEmp.animTimer = setInterval(avanzarPasoVisual, 360);
    }
  }

  function avanzarPasoVisual() {
    const paso = estadoEmp.colaAnimacion.shift();
    if (!paso) {
      clearInterval(estadoEmp.animTimer);
      estadoEmp.animTimer = null;
      estadoEmp.deptoVisualActivo = estadoEmp.corridaActiva?.depto_activo || "";
      estadoEmp.versionVisualActiva = estadoEmp.corridaActiva?.version_usd || "v1.0";
      renderEstadoCorridaUI();
      renderCampusActual();
      return;
    }
    estadoEmp.deptoVisualActivo = paso.deptoId;
    estadoEmp.versionVisualActiva = paso.versionUsd;
    label("companyUsdVersionPill", "OpenUSD " + paso.versionUsd);
    renderCampusActual();
  }

  async function refrescarCorridaDesdeServidor(corridaId) {
    try {
      const data = await api("empresas/corridas/" + encodeURIComponent(corridaId));
      const prevLen = estadoEmp.corridaActiva?.eventos?.length || 0;
      estadoEmp.corridaActiva = data;
      for (const ev of (data.eventos || []).slice(prevLen)) {
        if (ev.departamento_id) encolarPasoVisual(ev.departamento_id, ev.version_usd);
      }
      renderEstadoCorridaUI();
      renderCampusActual();
      if (estadoEmp.deptoSeleccionadoId) {
        cargarInspectorDepartamento(estadoEmp.deptoSeleccionadoId);
      }
      if (!["pendiente", "ejecutando"].includes(data.status)) {
        if (estadoEmp.sse) {
          estadoEmp.sse.close();
          estadoEmp.sse = null;
        }
        clearInterval(estadoEmp.pollTimer);
        estadoEmp.pollTimer = null;
        cargarHistorialCorridas();
      }
    } catch (_) {}
  }

  function suscribirCorridaEnVivo(corrida) {
    detenerSeguimientoCorrida();
    estadoEmp.corridaActiva = corrida;
    estadoEmp.ceoPropuestaElegida = corrida.propuesta_seleccionada || 1;
    for (const ev of corrida.eventos || []) {
      if (ev.departamento_id) encolarPasoVisual(ev.departamento_id, ev.version_usd);
    }
    renderEstadoCorridaUI();
    renderCampusActual();

    if (["pendiente", "ejecutando"].includes(corrida.status) && typeof EventSource !== "undefined") {
      const abrirStreamEmpresa = () => {
        if (!estadoEmp.corridaActiva || estadoEmp.corridaActiva.id !== corrida.id) return;
        if (!["pendiente", "ejecutando"].includes(estadoEmp.corridaActiva.status)) return;
        if (estadoEmp.sse) {
          estadoEmp.sse.close();
          estadoEmp.sse = null;
        }
        const afterSeq = Number(estadoEmp.sseLastSeq || 0);
        const es = new EventSource(`/api/tareas/${encodeURIComponent(corrida.task_id)}/stream?after=${afterSeq}`);
        estadoEmp.sse = es;
        es.addEventListener("STATE_DELTA", e => {
          estadoEmp.sseRetryAttempt = 0;
          try {
            const parsed = JSON.parse(e.data);
            const seqNum = Number(parsed?.seq || 0);
            if (Number.isInteger(seqNum) && seqNum > 0) {
              if (!estadoEmp.sseSeenSeqs) estadoEmp.sseSeenSeqs = new Set();
              if (estadoEmp.sseSeenSeqs.has(seqNum)) return;
              estadoEmp.sseSeenSeqs.add(seqNum);
              if (seqNum > (estadoEmp.sseLastSeq || 0)) estadoEmp.sseLastSeq = seqNum;
            }
            const evEmp = parsed?.payload?.evento_empresa;
            if (evEmp?.departamento_id) {
              encolarPasoVisual(evEmp.departamento_id, evEmp.version_usd);
            }
            refrescarCorridaDesdeServidor(corrida.id);
          } catch (_) {}
        });
        es.onerror = () => {
          es.close();
          estadoEmp.sse = null;
          if (!estadoEmp.corridaActiva || estadoEmp.corridaActiva.id !== corrida.id) return;
          if (!["pendiente", "ejecutando"].includes(estadoEmp.corridaActiva.status)) return;
          const attempt = Number(estadoEmp.sseRetryAttempt || 0);
          const delayMs = Math.min(15000, 1000 * Math.pow(2, attempt));
          estadoEmp.sseRetryAttempt = Math.min(attempt + 1, 5);
          clearTimeout(estadoEmp.sseReconnectTimer);
          estadoEmp.sseReconnectTimer = setTimeout(abrirStreamEmpresa, delayMs);
        };
      };
      abrirStreamEmpresa();
      estadoEmp.pollTimer = setInterval(() => refrescarCorridaDesdeServidor(corrida.id), 900);
    }
  }

  async function cargarHistorialCorridas() {
    try {
      const res = await api("empresas/corridas?limite=20");
      estadoEmp.corridas = res.corridas || [];
      const sel = $("companyRunsSelect");
      const actualId = estadoEmp.corridaActiva?.id || "";
      sel.replaceChildren(new Option(estadoEmp.corridas.length ? "Seleccionar corrida reciente…" : "Sin corridas previas", ""));
      for (const c of estadoEmp.corridas) {
        const txt = `[${c.version_usd}] ${c.objetivo.slice(0, 42)} (${stateNames[c.status] || c.status})`;
        sel.append(new Option(txt, c.id));
      }
      if (actualId) sel.value = actualId;
    } catch (_) {}
  }

  /* ------------------------------------------------------------------------
     Eventos de Interfaz y Controles 3D
     ------------------------------------------------------------------------ */
  function enlazarEventosEmpresas() {
    $("toggleNewCompanyBtn").onclick = () => {
      const dr = $("newCompanyDrawer");
      dr.open = !dr.open;
      if (dr.open) $("newCompName").focus();
    };

    $("newCompanyForm").onsubmit = async ev => {
      ev.preventDefault();
      const btn = $("createCompanyBtn");
      const fb = $("newCompFeedback");
      btn.disabled = true;
      fb.hidden = false;
      fb.textContent = "Investigando estructura departamental, validando familias Anti-MAST y poblando estantería académica…";
      try {
        const creada = await api("empresas", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({
            nombre: $("newCompName").value.trim(),
            referente_o_giro: $("newCompRef").value.trim(),
            arquetipo: $("newCompArchetype").value,
            cosechar_literatura_online: $("newCompHarvestCheck").checked
          })
        });
        const lista = await api("empresas");
        estadoEmp.empresas = lista.empresas || [];
        $("newCompName").value = "";
        $("newCompRef").value = "";
        $("newCompanyDrawer").open = false;
        fb.hidden = true;
        await seleccionarEmpresa(creada.id);
      } catch (err) {
        fb.textContent = err.message;
      } finally {
        btn.disabled = false;
      }
    };

    $("companyScaleSelect").onchange = () => {
      const emp = estadoEmp.empresaActiva;
      if (!emp) return;
      const deptos = deptosSegunEscala(emp);
      if (!deptos.some(d => d.id === estadoEmp.deptoSeleccionadoId)) {
        estadoEmp.deptoSeleccionadoId = deptos[0]?.id || "";
        cargarInspectorDepartamento(estadoEmp.deptoSeleccionadoId);
      }
      renderCampusActual();
    };

    $("companyRunForm").onsubmit = async ev => {
      ev.preventDefault();
      const emp = estadoEmp.empresaActiva;
      const objetivo = $("companyBriefInput").value.trim();
      if (!emp || objetivo.length < 5) {
        mostrarAvisoCorrida("Describe el encargo con al menos 5 caracteres.");
        return;
      }
      mostrarAvisoCorrida("");
      const btn = $("launchCompanyRunBtn");
      btn.disabled = true;
      try {
        const corrida = await api("empresas/corridas", {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({
            empresa_id: emp.id,
            objetivo,
            escala: $("companyScaleSelect").value,
            modo_ceo: $("companyCeoModeCheck").checked,
            sincrono: false
          })
        });
        await cargarHistorialCorridas();
        suscribirCorridaEnVivo(corrida);
        setTimeout(() => refrescarCorridaDesdeServidor(corrida.id), 350);
      } catch (err) {
        mostrarAvisoCorrida(err.message);
      } finally {
        btn.disabled = false;
      }
    };

    $("companyRunsSelect").onchange = async () => {
      const cid = $("companyRunsSelect").value;
      if (!cid) return;
      try {
        const corrida = await api("empresas/corridas/" + encodeURIComponent(cid));
        if (corrida.empresa_id !== estadoEmp.empresaActiva?.id) {
          await seleccionarEmpresa(corrida.empresa_id, true);
        }
        suscribirCorridaEnVivo(corrida);
      } catch (err) {
        mostrarAvisoCorrida(err.message);
      }
    };

    $("refreshCompanyRunsBtn").onclick = async () => {
      await cargarHistorialCorridas();
      if (estadoEmp.corridaActiva?.id) {
        await refrescarCorridaDesdeServidor(estadoEmp.corridaActiva.id);
      }
    };

    const enviarDecisionCeo = async decision => {
      const c = estadoEmp.corridaActiva;
      if (!c) return;
      $("ceoApproveBtn").disabled = $("ceoRejectBtn").disabled = true;
      try {
        const actualizada = await api(`empresas/corridas/${encodeURIComponent(c.id)}/ceo`, {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({
            decision,
            propuesta_seleccionada: estadoEmp.ceoPropuestaElegida,
            directriz_ceo: $("ceoDirectiveInput").value.trim()
          })
        });
        $("ceoDirectiveInput").value = "";
        suscribirCorridaEnVivo(actualizada);
        await cargarHistorialCorridas();
      } catch (err) {
        mostrarAvisoCorrida(err.message);
      } finally {
        $("ceoApproveBtn").disabled = $("ceoRejectBtn").disabled = false;
      }
    };
    $("ceoApproveBtn").onclick = () => enviarDecisionCeo("aprobar");
    $("ceoRejectBtn").onclick = () => enviarDecisionCeo("rechazar");

    $("promoteToHubBtn").onclick = async () => {
      const c = estadoEmp.corridaActiva;
      if (!c) return;
      const btn = $("promoteToHubBtn");
      btn.disabled = true;
      mostrarAvisoCorrida("");
      try {
        const nuevaHub = await api(`empresas/corridas/${encodeURIComponent(c.id)}/promover-hub`, {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({
            propuesta_idx: Number($("promoteProposalSelect").value || 1),
            escala_hub: $("promoteScaleSelect").value || "corporativo",
            modo_ceo: $("companyCeoModeCheck").checked,
            notas_adicionales: $("promoteNotesInput").value.trim(),
            sincrono: false
          })
        });
        $("promoteNotesInput").value = "";
        await seleccionarEmpresa("estudio-imagineering-hub", true);
        $("companyScaleSelect").value = nuevaHub.escala || "corporativo";
        await cargarHistorialCorridas();
        suscribirCorridaEnVivo(nuevaHub);
        setTimeout(() => refrescarCorridaDesdeServidor(nuevaHub.id), 350);
      } catch (err) {
        mostrarAvisoCorrida(err.message);
      } finally {
        btn.disabled = false;
      }
    };

    $("produceNextEpisodeBtn").onclick = async () => {
      const c = estadoEmp.corridaActiva;
      if (!c) return;
      const btn = $("produceNextEpisodeBtn");
      btn.disabled = true;
      mostrarAvisoCorrida("");
      try {
        const nuevoEp = await api(`empresas/corridas/${encodeURIComponent(c.id)}/siguiente-episodio`, {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({
            notas_episodio: $("nextEpisodeNotesInput").value.trim(),
            sincrono: false
          })
        });
        $("nextEpisodeNotesInput").value = "";
        await cargarHistorialCorridas();
        suscribirCorridaEnVivo(nuevoEp);
        setTimeout(() => refrescarCorridaDesdeServidor(nuevoEp.id), 350);
      } catch (err) {
        mostrarAvisoCorrida(err.message);
      } finally {
        btn.disabled = false;
      }
    };

    $("campusView2dBtn").onclick = () => {
      estadoEmp.vistaCampus = "2d";
      renderCampusActual();
    };
    $("campusView3dBtn").onclick = () => {
      estadoEmp.vistaCampus = "3d";
      renderCampusActual();
    };
    $("campus3dResetCamBtn").onclick = () => {
      estadoEmp.yaw = -0.58;
      estadoEmp.pitch = 0.56;
      estadoEmp.zoom = 1.02;
    };

    // Interacción táctil / mouse de la Maqueta 3D
    const cv = $("campus3dCanvas");
    cv.addEventListener("pointerdown", e => {
      estadoEmp.arrastrando3d = true;
      estadoEmp.dragMoved = false;
      estadoEmp.lastX = e.clientX;
      estadoEmp.lastY = e.clientY;
      cv.setPointerCapture?.(e.pointerId);
    });
    cv.addEventListener("pointermove", e => {
      if (!estadoEmp.arrastrando3d) return;
      const dx = e.clientX - estadoEmp.lastX;
      const dy = e.clientY - estadoEmp.lastY;
      if (Math.abs(dx) + Math.abs(dy) > 3) estadoEmp.dragMoved = true;
      estadoEmp.yaw += dx * 0.0085;
      estadoEmp.pitch = Math.max(0.2, Math.min(1.22, estadoEmp.pitch + dy * 0.0065));
      estadoEmp.lastX = e.clientX;
      estadoEmp.lastY = e.clientY;
    });
    cv.addEventListener("pointerup", e => {
      const fueClick = !estadoEmp.dragMoved;
      estadoEmp.arrastrando3d = false;
      if (!fueClick) return;
      const rect = cv.getBoundingClientRect();
      const mx = ((e.clientX - rect.left) / Math.max(1, rect.width)) * 940;
      const my = ((e.clientY - rect.top) / Math.max(1, rect.height)) * 430;
      const hit = estadoEmp.projectedBoxes.find(b => mx >= b.minX && mx <= b.maxX && my >= b.minY && my <= b.maxY);
      if (hit) {
        estadoEmp.deptoSeleccionadoId = hit.id;
        cargarInspectorDepartamento(hit.id);
      }
    });
    cv.addEventListener("wheel", e => {
      e.preventDefault();
      const factor = e.deltaY > 0 ? 0.92 : 1.08;
      estadoEmp.zoom = Math.max(0.62, Math.min(1.75, estadoEmp.zoom * factor));
    }, {passive: false});

    // Cosecha Open-Access y Bóveda de Libros del Departamento
    $("harvestDeptLitBtn").onclick = async () => {
      const emp = estadoEmp.empresaActiva;
      const depId = estadoEmp.deptoSeleccionadoId;
      if (!emp || !depId) return;
      const fb = $("deptLibraryFeedback");
      const btn = $("harvestDeptLitBtn");
      btn.disabled = true;
      fb.hidden = false;
      fb.textContent = "Consultando arXiv, OpenAlex y Open Library bajo política anti-SSRF…";
      try {
        const res = await api(`empresas/${encodeURIComponent(emp.id)}/departamentos/${encodeURIComponent(depId)}/cosechar`, {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({
            consulta_especialidad: $("harvestQueryInput").value.trim(),
            max_papers: 3,
            max_libros: 2
          })
        });
        fb.textContent = `Cosecha completada: +${res.nuevas_indexadas || 0} obras nuevas indexadas (${res.duplicadas_omitidas || 0} ya presentes).`;
        const lista = await api("empresas");
        estadoEmp.empresas = lista.empresas || [];
        estadoEmp.empresaActiva = estadoEmp.empresas.find(x => x.id === emp.id) || emp;
        renderTarjetasEmpresas();
        renderCampusActual();
        await cargarInspectorDepartamento(depId);
      } catch (err) {
        fb.textContent = err.message;
      } finally {
        btn.disabled = false;
      }
    };

    $("uploadDeptBookInput").onchange = async ev => {
      const file = ev.target.files?.[0];
      const emp = estadoEmp.empresaActiva;
      const depId = estadoEmp.deptoSeleccionadoId;
      if (!file || !emp || !depId) return;
      const fb = $("deptLibraryFeedback");
      fb.hidden = false;
      fb.textContent = `Extrayendo e indexando "${file.name}" en la estantería departamental…`;
      try {
        const fd = new FormData();
        fd.append("archivo", file, file.name);
        fd.append("titulo", file.name.replace(/\.[^.]+$/, ""));
        const res = await api(`empresas/${encodeURIComponent(emp.id)}/departamentos/${encodeURIComponent(depId)}/subir-libro`, {
          method: "POST",
          body: fd
        });
        fb.textContent = `Obra "${res.titulo}" indexada (${res.fragmentos || 1} fragmentos RAG listos).`;
        const lista = await api("empresas");
        estadoEmp.empresas = lista.empresas || [];
        estadoEmp.empresaActiva = estadoEmp.empresas.find(x => x.id === emp.id) || emp;
        renderTarjetasEmpresas();
        renderCampusActual();
        await cargarInspectorDepartamento(depId);
      } catch (err) {
        fb.textContent = err.message;
      } finally {
        ev.target.value = "";
      }
    };

    $("usdVersionRange").oninput = () => {
      const versiones = estadoEmp.corridaActiva?.expediente?.versiones_usd || [];
      const idx = Number($("usdVersionRange").value || 0);
      const sel = versiones[idx];
      if (!sel) return;
      label("usdVersionStepLabel", `${sel.version} · ${sel.departamento || sel.titulo || ""}`);
      const items = $("usdTimelineList").querySelectorAll(".usdTimelineItem");
      items.forEach((it, i) => it.classList.toggle("highlighted", i === idx));
      if (sel.departamento_id) {
        estadoEmp.deptoSeleccionadoId = sel.departamento_id;
        cargarInspectorDepartamento(sel.departamento_id);
        renderCampusActual();
      }
    };
  }

  window.initCompaniesView = async function () {
    if (!estadoEmp.inicializado) {
      enlazarEventosEmpresas();
      estadoEmp.inicializado = true;
    }
    try {
      const [resEmp] = await Promise.all([api("empresas"), cargarHistorialCorridas()]);
      estadoEmp.empresas = resEmp.empresas || [];
      const idInicial = estadoEmp.empresaActiva?.id || estadoEmp.empresas[0]?.id || "";
      if (idInicial) {
        await seleccionarEmpresa(idInicial, true);
      }
    } catch (err) {
      mostrarAvisoCorrida(err.message);
    }
  };

  window.stopCompaniesLiveView = function () {
    detenerSeguimientoCorrida();
    if (estadoEmp.raf3d) {
      cancelAnimationFrame(estadoEmp.raf3d);
      estadoEmp.raf3d = 0;
    }
  };
})();
