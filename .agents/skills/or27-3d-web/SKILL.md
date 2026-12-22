---
name: or27-3d-web
description: Convenciones de ingeniería 3D Web interactiva (Three.js, WebGL, shaders y simulaciones/juegos en canvas) compatibles con verificación visual G2-UI en Cloud Run.
---

# Ingeniería 3D Web Interactiva (`Three.js` / WebGL)

1. **Sistema de Coordenadas y Cámara (`threejs-frame-conventions`):**
   - Eje `+Y` vertical hacia arriba, `+Z` hacia el observador, `+X` a la derecha; unidades en metros reales y `PerspectiveCamera` con `near >= 0.05` para evitar *z-fighting*.
2. **Inicialización Resiliente del `<canvas>` para `G2-UI`:**
   - Inicializar `WebGLRenderer({ antialias: true, preserveDrawingBuffer: true })` (`preserveDrawingBuffer: true` permite captura PNG no vacía en Playwright `G2-UI`).
   - Manejar `resize` con `Math.min(window.devicePixelRatio || 1, 2)`, exponer `window.__OR27_3D_READY__ = true` tras el primer frame renderizado y garantizar `0 console.error`.
