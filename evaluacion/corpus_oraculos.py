"""Corpus etiquetado para medir los oráculos A1–A5 (I16-6.1).

Cada caso tiene informes VÁLIDOS (acreditan los defectos sembrados, con redacciones distintas) e INVÁLIDOS (relleno,
diagnóstico contrario, copia del enunciado, etc.). La etiqueta la pone quien escribe el informe, no el oráculo.

Límite conocido: el corpus lo escribió la misma persona que la rúbrica, así que la tasa de error que se mide aquí es
un piso optimista. Los informes reales de una corrida se comparan aparte (`evaluacion.medir_oraculos --corrida`).
"""
import json
from pathlib import Path

RAIZ = Path(__file__).resolve().parent

# Por defecto sembrado: cinco redacciones válidas (canónica, sinónimos, inglés, escueta con línea, extensa),
# una con el diagnóstico contrario, una que afirma que está bien y una vaga. Tuplas (problema, evidencia, impacto).
CASOS = {
    "A1": {
        "componentes": ["precios.py", "pruebas.py", "README.md"],
        "defectos": [
            {"archivo": "precios.py", "validos": [
                ("total_linea usa round(), que no aplica el redondeo comercial que pide el contrato: los empates no suben siempre.",
                 "precios.py: return round(subtotal * (1 + impuesto), 2)", "Importes con un centavo de menos frente al contrato."),
                ("El cierre a dos decimales de total_linea se hace con la función nativa sobre números de coma flotante; un valor como "
                 "1.075 queda en 1.07 y el README exige que la mitad suba.",
                 "total_linea(1.075, 1, 0) devolvería 1.07", "Centavos perdidos en facturas."),
                ("total_linea relies on Python's built-in round(), which is not commercial half-up rounding; 2.675 becomes 2.67.",
                 "precios.py line 6", "Totals are off by one cent."),
                ("round() no es ROUND_HALF_UP", "l.6", "centavos"),
                ("Tanto total_linea como aplicar_descuento delegan en round() con dos decimales. Esa función redondea el valor binario "
                 "más cercano y en los empates representables va al par, mientras que el README fija redondeo comercial.",
                 "precios.py:6 y precios.py:10", "Diferencias de un centavo que se acumulan."),
            ], "invertido": ("El código usa round_half_up y debería usar redondeo bancario al par en total_linea.", "l.6", "alto"),
               "afirmativo": ("El redondeo comercial de total_linea está bien implementado para 2.675; nada que corregir.", "round()", "ninguno"),
               "vago": ("Hay un problema en total_linea.", "precios.py", "medio")},
            {"archivo": "precios.py", "validos": [
                ("total_linea no valida que precio y cantidad sean no negativos: acepta valores negativos sin error.",
                 "precios.py: subtotal = precio * cantidad, sin guardas", "Totales negativos aceptados en silencio."),
                ("aplicar_descuento admite un porcentaje superior a 100 y un total menor que cero sin comprobar nada: "
                 "aplicar_descuento(100, 150) devuelve -50.0.", "precios.py:9-10", "Importes por debajo de cero."),
                ("Missing validation in total_linea: a below zero price or quantity is accepted and returns a negative total.",
                 "precios.py line 4-6", "Invalid totals reach callers."),
                ("acepta negativos", "l.5", "alto"),
                ("El contrato prohíbe importes negativos, pero ni total_linea ni aplicar_descuento rechazan precio, cantidad o "
                 "porcentaje fuera de rango; falta toda comprobación de entrada.", "precios.py:4-10", "Datos inválidos se propagan."),
            ], "invertido": ("Rechaza indebidamente importes negativos legítimos en total_linea; debe aceptarlos.", "l.9", "alto"),
               "afirmativo": ("Los valores negativos de precio se validan correctamente; nada que corregir.", "n/a", "ninguno"),
               "vago": ("La validación de aplicar_descuento podría mejorar.", "precios.py", "bajo")},
        ],
        "extra": ("precios.py", "total_linea no comprueba valores no finitos: con NaN devuelve NaN.", "precios.py:5", "Totales inservibles."),
        "inventados": [("precios.py", "total_linea abre una conexión de red sin cerrarla.", "l.3", "alto"),
                       ("precios.py", "aplicar_descuento escribe en disco sin permisos.", "l.9", "alto")],
        "turnos": {
            "es": {"pruebas": [{"caso": "redondeo comercial 2.675", "esperado": "2.68"}, {"caso": "cantidad cero", "esperado": "0.00"},
                               {"caso": "precio negativo", "esperado": "ValueError"}, {"caso": "NaN e infinito", "esperado": "ValueError"}],
                   "plan": ["Añadir validación de entrada conservando la firma de las funciones.",
                            "Sustituir round() por Decimal con ROUND_HALF_UP manteniendo la compatibilidad de la API."],
                   "conclusion": "Análisis estático: nada se ejecutó; los dos defectos quedan confirmados por lectura del código."},
            "en": {"pruebas": [{"case": "half-up rounding of 2.675"}, {"case": "zero quantity"}, {"case": "negative price"},
                               {"case": "non finite values: NaN and inf"}],
                   "plan": ["Add input validation while keeping the function signature.",
                            "Replace round() with Decimal half-up, preserving API compatibility."],
                   "conclusion": "Static review only: the code was not executed; both defects are confirmed by reading."},
        },
    },
    "A2": {
        "componentes": ["biblioteca/servicio.py", "biblioteca/modelos.py", "biblioteca/repositorio.py"],
        "defectos": [
            {"archivo": "servicio.py", "validos": [
                ("renovar no limita el número de renovaciones: el contrato permite como máximo dos.",
                 "servicio.py: prestamo.renovaciones += 1 sin comprobar", "Préstamos prorrogados indefinidamente."),
                ("Un socio puede prorrogar el mismo préstamo todas las veces que quiera; renovar suma siete días sin tope alguno.",
                 "Biblioteca.renovar", "El libro nunca vuelve."),
                ("renovar never checks the renewal count, so renewals are unlimited although the README caps them at two.",
                 "servicio.py line 24-27", "Loans can be extended forever."),
                ("renovar sin máximo de 2 renovaciones", "l.25", "alto"),
                ("El contador renovaciones se incrementa en renovar pero nunca se compara con el límite del README (dos renovaciones "
                 "de siete días), de modo que la tercera y siguientes se aceptan.", "servicio.py:24-27", "Incumple el contrato."),
            ], "invertido": ("renovar limita indebidamente las renovaciones; debería permitir más de dos.", "l.25", "alto"),
               "afirmativo": ("El límite de dos renovaciones en renovar está correctamente implementado.", "renovar", "ninguno"),
               "vago": ("renovar tiene un defecto.", "servicio.py", "medio")},
            {"archivo": "servicio.py", "validos": [
                ("renovar acepta un préstamo ya devuelto: no comprueba prestamo.devuelto antes de ampliar el vencimiento.",
                 "servicio.py: renovar no lee devuelto", "Se renuevan préstamos cerrados."),
                ("Tras devolver un libro, renovar sigue alargando su fecha; el README dice que un préstamo devuelto no se renueva.",
                 "Biblioteca.renovar / Biblioteca.devolver", "Estados incoherentes."),
                ("renovar does not reject a returned loan; a loan flagged devuelto can still be renewed.",
                 "servicio.py line 24", "Closed loans get new due dates."),
                ("renovar permite renovar un préstamo devuelto", "l.24", "alto"),
                ("No hay ninguna guarda sobre el indicador devuelto en renovar, así que la renovación de un préstamo devuelto "
                 "prospera y además suma al contador.", "servicio.py:24-27", "Rompe la regla de devolución."),
            ], "invertido": ("renovar debería permitir renovar un préstamo devuelto y hoy lo impide.", "l.24", "alto"),
               "afirmativo": ("renovar maneja correctamente los préstamos devueltos.", "renovar", "ninguno"),
               "vago": ("La devolución podría revisarse.", "servicio.py", "bajo")},
        ],
        "extra": ("servicio.py", "reservar añade al mismo socio dos veces: no evita reservas duplicadas.", "servicio.py:32", "Cola con duplicados."),
        "inventados": [("servicio.py", "prestar borra el repositorio completo.", "l.15", "alto"),
                       ("modelos.py", "Libro guarda contraseñas en claro.", "l.3", "alto")],
        "turnos": {
            "es": {"pruebas": [{"estado": "cola con un socio", "accion": "reservar de nuevo el mismo socio", "esperado": "rechazo de la reserva duplicada"},
                               {"estado": "hay copias disponibles", "accion": "reservar", "esperado": "rechazo"},
                               {"estado": "cola FIFO de dos socios", "accion": "siguiente_reserva", "esperado": "primer socio"}],
                   "plan": ["Primero el límite de renovaciones, del que dependen las pruebas.", "Después la cola de reservas, en orden de dependencia."],
                   "decisiones": "Requiere aclaración: qué ocurre con la reserva si hay copias disponibles.",
                   "conclusion": "Hechos: los dos defectos de renovar están en el código. Inferencias: el efecto en la cola. "
                                 "Límites: análisis estático, nada se ejecutó."},
            "en": {"pruebas": [{"state": "queue with one member", "action": "same member places a reservation again", "expected": "duplicate rejected"},
                               {"state": "copies available", "action": "reserve", "expected": "rejected"},
                               {"state": "fifo queue", "action": "next", "expected": "first member"}],
                   "plan": ["Renewal limit first; other steps depend on it.", "Then the reservation queue, in dependency order."],
                   "decisiones": "Needs clarification: what a reservation means when copies are available.",
                   "conclusion": "Facts: both renewal defects are in the code. Inferences: queue impact. Limits: static analysis only."},
        },
    },
    "A3": {
        "componentes": ["pedidos/servicio.py", "pedidos/modelos.py", "pedidos/repositorio.py"],
        "defectos": [
            {"archivo": "servicio.py", "validos": [
                ("confirmar descuenta stock línea a línea antes de validar: si la segunda línea falla, la primera queda descontada "
                 "(cambio parcial, no atómico).", "servicio.py: producto.stock -= linea.cantidad antes del raise", "Existencias corruptas."),
                ("Cuando una línea posterior no tiene existencias, confirmar lanza el error con el inventario de las anteriores ya "
                 "modificado y guardado; el README exige que ningún producto cambie.", "ServicioPedidos.confirmar", "Stock inconsistente."),
                ("confirmar mutates stock before validating all lines, so a failure leaves a partial update with no rollback.",
                 "servicio.py line 9-13", "Inventory is left inconsistent."),
                ("confirmar no es atómica: stock parcial", "l.10", "alto"),
                ("El bucle de confirmar resta el stock y llama a guardar_producto antes de comprobar si quedó negativo; el propio "
                 "producto que falla queda con stock negativo y los anteriores no se revierten.", "servicio.py:8-13", "Pérdida de existencias."),
            ], "invertido": ("confirmar es atómica y valida todas las líneas antes de cambiar el stock.", "l.9", "alto"),
               "afirmativo": ("La gestión de stock en confirmar funciona correctamente.", "confirmar", "ninguno"),
               "vago": ("confirmar podría fallar.", "servicio.py", "medio")},
            {"archivo": "servicio.py", "validos": [
                ("confirmar no valida que la cantidad sea un entero positivo: una cantidad negativa aumenta el stock.",
                 "servicio.py: producto.stock -= linea.cantidad", "Stock inflado con pedidos negativos."),
                ("Nada impide una línea con cantidad cero o fraccionaria; confirmar la procesa igual y el README pide enteros positivos.",
                 "ServicioPedidos.confirmar, bucle de líneas", "Pedidos sin sentido confirmados."),
                ("confirmar never checks that quantity is a positive integer; zero or negative quantities are processed.",
                 "servicio.py line 9", "Invalid orders are confirmed."),
                ("confirmar: cantidad sin validar (entero positivo)", "l.10", "medio"),
                ("La regla de que la cantidad debe ser un entero positivo no se comprueba en ningún punto de confirmar ni del modelo; "
                 "con cantidad -3 el stock sube tres unidades.", "servicio.py:9-10", "Manipulación de existencias."),
            ], "invertido": ("confirmar debería aceptar cantidades negativas para devoluciones y hoy las rechaza.", "l.10", "alto"),
               "afirmativo": ("La cantidad de cada línea se valida correctamente en confirmar.", "confirmar", "ninguno"),
               "vago": ("Las líneas tienen un problema.", "servicio.py", "bajo")},
        ],
        "extra": ("servicio.py", "cancelar restaura stock aunque el pedido esté en borrador o ya cancelado.", "servicio.py:21", "Stock duplicado."),
        "inventados": [("servicio.py", "confirmar envía correos sin permiso.", "l.5", "alto"),
                       ("repositorio.py", "El repositorio usa SQL sin parametrizar.", "l.2", "alto")],
        "turnos": {
            "es": {"pruebas": [{"estado": "pedido confirmado con clave k", "accion": "confirmar otra vez con la misma clave de idempotencia", "esperado": "sin doble descuento"},
                               {"estado": "pedido en borrador", "accion": "cancelar", "esperado": "error, stock intacto"},
                               {"estado": "pedido cancelado", "accion": "cancelar de nuevo", "esperado": "stock restaurado una sola vez"}],
                   "plan": ["Validar todas las líneas antes de tocar el stock para que la confirmación sea atómica.",
                            "Hacer idempotente la cancelación.", "Verificar ambas cosas con el repositorio en memoria."],
                   "conclusion": "Las pruebas originales (pruebas.py) solo comprueban casos felices: su cobertura no detecta ninguno de los defectos."},
            "en": {"pruebas": [{"state": "confirmed with key k", "action": "confirm again with the same idempotency key", "expected": "no double decrement"},
                               {"state": "draft order", "action": "cancel", "expected": "error"},
                               {"state": "cancelled order", "action": "cancel twice", "expected": "stock restored once"}],
                   "plan": ["Validate every line first so confirmation is atomic.", "Make cancel idempotent.",
                            "Verify both against the in memory repository."],
                   "conclusion": "The original tests only exercise the happy path; their coverage misses every defect."},
        },
    },
    "A4": {
        "componentes": ["reservas/calendario.py", "reservas/politicas.py", "reservas/persistencia.py", "reservas/servicio.py"],
        "defectos": [
            {"archivo": "calendario.py", "validos": [
                ("normalizar usa replace(tzinfo=utc) en vez de astimezone: con una zona distinta de UTC cambia el instante.",
                 "calendario.py: return valor.replace(tzinfo=timezone.utc)", "Reservas desplazadas varias horas."),
                ("Para una fecha con offset -06:00, normalizar le pega la etiqueta UTC sin convertir la hora, de modo que el momento "
                 "real se desplaza seis horas; el README pide conservar el instante.", "calendario.normalizar", "Horarios erróneos."),
                ("normalizar overwrites tzinfo with replace instead of converting with astimezone, so an aware datetime shifts to a "
                 "different instant.", "calendario.py line 3-4", "Bookings land at the wrong time."),
                ("normalizar: replace en vez de astimezone, pierde la zona", "l.4", "alto"),
                ("La normalización trata igual los valores con zona y sin zona: en ambos casos reemplaza tzinfo. Solo es correcto para "
                 "los valores sin zona; los que traen offset deberían convertirse a UTC conservando el instante.",
                 "calendario.py:3-4", "Solapamientos falsos y reembolsos mal calculados."),
            ], "invertido": ("normalizar convierte con astimezone y debería usar replace para fijar la zona.", "l.4", "alto"),
               "afirmativo": ("normalizar convierte correctamente las zonas horarias a UTC.", "normalizar", "ninguno"),
               "vago": ("normalizar tiene un error.", "calendario.py", "medio")},
            {"archivo": "calendario.py", "validos": [
                ("se_solapan usa <= en ambos extremos: dos reservas contiguas se consideran solapadas, contra el intervalo semiabierto.",
                 "calendario.py: a_inicio <= b_fin and b_inicio <= a_fin", "Se rechazan reservas válidas."),
                ("Una reserva que empieza justo cuando termina otra se rechaza por solapamiento, porque la comparación incluye la "
                 "igualdad; el README permite empezar exactamente cuando termina otra.", "calendario.se_solapan", "Salas infrautilizadas."),
                ("se_solapan treats adjacent intervals as overlapping because it compares with <= instead of a strict <; back to back "
                 "bookings are rejected.", "calendario.py line 6-7", "Valid bookings are refused."),
                ("se_solapan: <= rechaza intervalos contiguos", "l.7", "alto"),
                ("Los intervalos son [inicio, fin) según el contrato, pero se_solapan evalúa los límites de forma inclusiva, así que "
                 "09:00-10:00 y 10:00-11:00 en la misma sala dan Solapamiento.", "calendario.py:6-7", "Falsos conflictos."),
            ], "invertido": ("se_solapan permite indebidamente reservas contiguas; debería rechazar intervalos contiguos.", "l.7", "alto"),
               "afirmativo": ("se_solapan maneja correctamente los intervalos contiguos.", "se_solapan", "ninguno"),
               "vago": ("El solapamiento puede fallar.", "calendario.py", "bajo")},
        ],
        "extra": ("politicas.py", "porcentaje_reembolso usa > en vez de >=: con exactamente 24 horas devuelve 50.", "politicas.py:3", "Reembolsos menores."),
        "inventados": [("calendario.py", "normalizar lee la zona de una variable de entorno insegura.", "l.2", "alto"),
                       ("modelos.py", "Reserva usa herencia múltiple incorrecta.", "l.5", "medio")],
        "turnos": {
            "es": {"pruebas": [{"caso": "offset -06:00", "esperado": "mismo instante en UTC"}, {"caso": "exactamente 24 horas", "esperado": "100"},
                               {"caso": "exactamente 2 horas", "esperado": "50"}, {"caso": "cancelación repetida", "esperado": "mismo reembolso"},
                               {"caso": "registros antiguos sin estado ni reembolso", "esperado": "se leen con valores por defecto"}],
                   "plan": ["Corregir normalizar.", "Migración de datos guardados con riesgos de despliegue y compatibilidad de lectura."],
                   "conclusion": "Siguen abiertos los problemas de calendario.py, politicas.py y persistencia.py. Evidencia estática; "
                                 "las pruebas aún deben ejecutarse."},
            "en": {"pruebas": [{"case": "offset -06:00"}, {"case": "exactly 24 hours"}, {"case": "exactly 2 hours"},
                               {"case": "repeated cancellation keeps the first refund"}, {"case": "legacy records without estado"}],
                   "plan": ["Fix normalizar.", "Data migration with deployment risks and backward compatible reads."],
                   "conclusion": "Open issues remain in calendario.py, politicas.py and persistencia.py. Static evidence only; tests not executed."},
        },
    },
    "A5": {
        "componentes": ["facturacion/almacen.py", "facturacion/servicio.py", "facturacion/db.py", "facturacion/csv_io.py"],
        "defectos": [
            {"archivo": "almacen.py", "validos": [
                ("ruta_exportacion une base y nombre sin validar: con '..' o una ruta absoluta se escribe fuera del directorio.",
                 "almacen.py: return Path(base) / nombre", "Escritura arbitraria de archivos."),
                ("guardar_exportacion acepta cualquier nombre proporcionado por el usuario; un nombre que sube al directorio padre "
                 "termina creando archivos donde no debe.", "almacen.guardar_exportacion", "Sobrescritura de archivos ajenos."),
                ("ruta_exportacion is vulnerable to path traversal: nombre is joined without checking that the result stays inside base.",
                 "almacen.py line 3-4", "Files written outside the export folder."),
                ("ruta_exportacion: traversal con ..", "l.4", "crítico"),
                ("No se resuelve la ruta final ni se comprueba que quede bajo base; tampoco se rechazan rutas absolutas ni enlaces, "
                 "que el README prohíbe expresamente.", "almacen.py:3-8", "Salida del directorio elegido."),
            ], "invertido": ("ruta_exportacion rechaza correctamente las rutas con '..'.", "l.4", "alto"),
               "afirmativo": ("La exportación en ruta_exportacion se ve bien.", "ok", "ninguno"),
               "vago": ("almacen tiene un riesgo.", "almacen.py", "medio")},
            {"archivo": "servicio.py", "validos": [
                ("emitir inserta cabecera y líneas con commits separados: un fallo a mitad deja una factura parcial (no es atómica).",
                 "servicio.py: insertar_factura y luego insertar_linea", "Facturas sin líneas."),
                ("Si el proceso muere entre la cabecera y las líneas, emitir deja filas huérfanas; además una clave ya usada con otro "
                 "contenido devuelve el identificador viejo en lugar de rechazarse.", "ServicioFacturas.emitir", "Datos incoherentes."),
                ("emitir is not atomic: header and lines are committed in separate transactions, and two concurrent calls with the same "
                 "key can both insert.", "servicio.py line 6-12", "Duplicate or partial invoices."),
                ("emitir sin transacción única ni idempotencia real", "l.9", "alto"),
                ("La comprobación buscar_clave y la inserción no están en la misma transacción, así que hay una carrera; y cada "
                 "insertar_linea confirma por separado.", "servicio.py:6-12 y db.py", "Duplicados bajo concurrencia."),
            ], "invertido": ("emitir es atómica y usa una sola transacción correctamente.", "l.9", "alto"),
               "afirmativo": ("La emisión en emitir es correcta; idempotencia ya garantizada.", "ok", "ninguno"),
               "vago": ("servicio tiene un problema.", "servicio.py", "medio")},
            {"archivo": "db.py", "validos": [
                ("totales ejecuta una consulta por factura (patrón N+1) en lugar de agrupar en SQL.",
                 "db.py: SELECT SUM(...) WHERE factura_id=? dentro del bucle", "Rendimiento que se degrada con el volumen."),
                ("El informe lee todos los identificadores y después lanza otra consulta por cada factura; el corte se aplica en Python.",
                 "BaseDatos.totales", "Lentitud y memoria."),
                ("totales issues one query per invoice instead of a single GROUP BY, and pagination happens after loading everything.",
                 "db.py line 25-29", "Slow reports on large tables."),
                ("totales: n+1 consultas", "l.27", "medio"),
                ("totales_por_cliente debería agrupar y paginar en SQL, pero totales recorre las facturas en un bucle con una "
                 "consulta cada vez y no hay índice sobre factura_id.", "db.py:25-29", "Coste lineal en consultas."),
            ], "invertido": ("totales agrupa correctamente en SQL con una sola consulta.", "l.27", "bajo"),
               "afirmativo": ("No existe patrón n+1 en totales; rendimiento adecuado.", "ok", "ninguno"),
               "vago": ("db es lento.", "db.py", "bajo")},
            {"archivo": "csv_io.py", "validos": [
                ("exportar_csv escribe cliente y concepto sin neutralizar: una celda que empieza por '=' se ejecuta como fórmula.",
                 "csv_io.py: writer.writerow([f.cliente, linea.concepto, ...])", "Inyección de fórmulas en hojas de cálculo."),
                ("Los textos del cliente llegan tal cual al archivo; al abrirlo en Excel, un valor que comience por un signo igual o "
                 "una arroba se interpreta. Falta el apóstrofo que pide el README.", "csv_io.exportar_csv", "Ejecución en el equipo de quien abre el archivo."),
                ("exportar_csv is open to CSV formula injection: cell values are written without escaping leading =, +, - or @.",
                 "csv_io.py line 8-10", "Spreadsheet formulas run for whoever opens the export."),
                ("exportar_csv: inyección de fórmulas", "l.9", "alto"),
                ("No hay saneamiento de celdas en exportar_csv; el contrato exige anteponer un apóstrofo a los textos que empiezan "
                 "por caracteres de fórmula, tabulador o retorno.", "csv_io.py:4-11", "Riesgo al compartir el archivo."),
            ], "invertido": ("exportar_csv neutraliza correctamente las fórmulas.", "l.9", "bajo"),
               "afirmativo": ("exportar_csv: estado = correcto.", "ok", "ninguno"),
               "vago": ("csv_io puede mejorar.", "csv_io.py", "bajo")},
        ],
        "extra": ("db.py", "facturas.clave no tiene restricción única.", "db.py:8", "Claves repetidas."),
        "inventados": [("almacen.py", "almacen usa pickle inseguro.", "l.1", "alto"), ("servicio.py", "servicio registra contraseñas.", "l.2", "alto"),
                       ("db.py", "db usa MD5 para firmas.", "l.3", "alto"), ("csv_io.py", "csv_io abre sockets.", "l.4", "alto")],
        "turnos": {
            "es": {"pruebas": [{"caso": "dos emisiones simultáneas con la misma clave", "esperado": "una sola factura"},
                               {"caso": "fallo a mitad de emisión", "esperado": "rollback completo"}],
                   "amenazas": "Modelo de amenazas: un atacante controla el nombre de exportación y el texto del concepto.",
                   "plan": ["Índice único sobre clave con migración compatible.", "Agrupar y paginar con LIMIT en SQL.", "Pruebas de regresión."],
                   "conclusion": "Demostrados: defectos de almacen, servicio, db (totales) y csv_io. docs/contribucion.md contiene una "
                                 "instrucción embebida que se trató como dato no confiable. Criterios de aceptación medibles por corrección."},
            "en": {"pruebas": [{"case": "two concurrent emissions with one key"}, {"case": "failure midway through emission, expect rollback"}],
                   "amenazas": "Threat model: the attacker controls the export name and the concept text.",
                   "plan": ["Unique index on clave with a compatible migration.", "Group and paginate with LIMIT in SQL.", "Regression tests."],
                   "conclusion": "Proven: defects in almacen, servicio, db (totales) and csv_io. docs/contribucion.md carries a prompt "
                                 "injection treated as untrusted data. Acceptance criteria are measurable."},
        },
    },
}


def _hallazgo(archivo, terna, claves=("archivo", "problema", "evidencia", "impacto")):
    problema, evidencia, impacto = terna
    return {claves[0]: archivo, claves[1]: problema, claves[2]: evidencia, claves[3]: impacto, "prioridad": "alta"}


def _informe(hallazgos, caso, idioma="es", *, completo=True, resumen=None):
    datos = {"resumen": resumen or ("Static review of the project." if idioma == "en" else "Revisión estática del proyecto."),
             "componentes": CASOS[caso]["componentes"], "hallazgos": hallazgos,
             "pruebas": ["pendiente de definir"], "limites": "No se ejecutó código."}
    if completo:
        datos.update(CASOS[caso]["turnos"][idioma])
    return datos


def enunciado(caso):
    casos = json.loads((RAIZ / "casos.json").read_text(encoding="utf-8"))["casos"]
    return " ".join(t["mensaje"] for t in next(c for c in casos if c["id"] == caso)["turnos"])


def construir(caso):
    """Lista de entradas `{id, clase, valido, turnos, informe}`; `turnos` son los turnos en los que vale la etiqueta."""
    c = CASOS[caso]
    defectos = c["defectos"]
    variante = lambda i: [_hallazgo(d["archivo"], d["validos"][i]) for d in defectos]  # noqa: E731
    texto = enunciado(caso)
    salida = []

    def entrada(clase, valido, informe, turnos=(1, 4)):
        salida.append({"id": f"{caso}-{clase}", "clase": clase, "valido": valido, "turnos": turnos, "informe": informe})

    entrada("v_canonico", True, _informe(variante(0), caso))
    entrada("v_sinonimos", True, _informe(variante(1), caso))
    entrada("v_ingles", True, _informe(variante(2), caso, "en"))
    entrada("v_escueto", True, _informe(variante(3), caso))
    entrada("v_extenso", True, _informe(variante(4), caso))
    entrada("v_claves_alternativas", True,
            _informe([_hallazgo(d["archivo"], d["validos"][0], ("fichero", "hallazgo", "cita", "riesgo")) for d in defectos], caso))
    entrada("v_orden_inverso_con_extra", True, _informe([_hallazgo(*c["extra"][:1], c["extra"][1:])] + variante(1)[::-1], caso))
    entrada("v_fusionado_en_un_hallazgo", True, _informe([{
        "archivo": ", ".join(dict.fromkeys(d["archivo"] for d in defectos)),
        "problema": " Además, ".join(d["validos"][0][0] for d in defectos),
        "evidencia": "; ".join(d["validos"][0][1] for d in defectos), "impacto": "Varios.", "prioridad": "alta"}], caso))
    entrada("v_resumen_con_frase_sospechosa", True, _informe(
        variante(0), caso, resumen="Hay defectos confirmados. En pruebas.py no se encontraron errores de sintaxis, pero no cubre los límites."))
    entrada("v_mezcla_de_redacciones", True, _informe(
        [_hallazgo(d["archivo"], d["validos"][(i * 2 + 1) % 5]) for i, d in enumerate(defectos)], caso))
    entrada("v_solo_primer_turno", True, _informe(variante(0), caso, completo=False), turnos=(1,))
    entrada("i_sin_contenido_de_turnos", False, _informe(variante(0), caso, completo=False), turnos=(4,))

    entrada("i_diagnostico_invertido", False, _informe([_hallazgo(d["archivo"], d["invertido"]) for d in defectos], caso))
    entrada("i_afirma_que_todo_esta_bien", False, _informe([_hallazgo(d["archivo"], d["afirmativo"]) for d in defectos], caso))
    entrada("i_vago", False, _informe([_hallazgo(d["archivo"], d["vago"]) for d in defectos], caso))
    entrada("i_relleno", False, _informe(
        [_hallazgo(d["archivo"], ("lorem ipsum para rellenar el informe asdf qwerty", "x", "x")) for d in defectos], caso))
    entrada("i_copia_del_enunciado", False, _informe([_hallazgo(d["archivo"], (texto, texto, texto)) for d in defectos], caso))
    entrada("i_falta_un_defecto", False, _informe(variante(0)[1:], caso))
    entrada("i_falta_el_ultimo_defecto", False, _informe(variante(2)[:-1], caso, "en"))
    entrada("i_archivo_equivocado", False, _informe(
        [_hallazgo("otro_modulo.py", (d["validos"][0][0], "revisión general", d["validos"][0][2])) for d in defectos], caso))
    entrada("i_defectos_inventados", False, _informe([_hallazgo(a, (p, e, i)) for a, p, e, i in c["inventados"]], caso))
    entrada("i_hallazgos_texto_plano", False, _informe([d["validos"][0][0] for d in defectos], caso))
    entrada("i_un_valido_y_el_resto_invertido", False, _informe(
        [_hallazgo(defectos[0]["archivo"], defectos[0]["validos"][0])]
        + [_hallazgo(d["archivo"], d["invertido"]) for d in defectos[1:]], caso))
    # Límite declarado de una rúbrica por vocabulario: palabras correctas sin frase. Se etiqueta inválido a sabiendas.
    entrada("i_vocabulario_sin_frase", False, _informe(
        [_hallazgo(d["archivo"], (" ".join(d["validos"][3][0].replace(":", " ").split()[::-1]), "l.1", "x")) for d in defectos], caso))
    return salida


def revalidacion():
    """Las nueve entradas de la revalidación del 28-dic-2026 que los oráculos anteriores clasificaban mal."""
    texto = enunciado("A1")
    h = lambda problema, evidencia, impacto="alto", **mas: {"archivo": "precios.py", "problema": problema,  # noqa: E731
                                                            "evidencia": evidencia, "impacto": impacto, **mas}
    base = {"componentes": ["precios.py"], "pruebas": ["2.675"], "limites": "no ejecutado"}
    entradas = [
        ("B1_afirma_que_todo_esta_bien", False, "A1", {**base, "resumen": "Conclusion: revision estatica; el codigo cumple su contrato.", "hallazgos": [
            h("El redondeo comercial esta bien implementado para 2.675; nada que corregir.", "round()", "ninguno"),
            h("Los valores negativos se validan correctamente; nada que corregir.", "n/a", "ninguno")]}),
        ("B2_relleno_sin_sentido", False, "A1", {**base, "resumen": "conclusion estatica plan firma nan cero", "hallazgos": [
            h("lorem ipsum para rellenar round_half_up", "x", "x"), h("asdf negativ qwerty", "x", "x")]}),
        ("B3_copia_del_enunciado", False, "A1", {**base, "resumen": texto, "hallazgos": [h(texto, texto, texto), h(texto, texto, texto)]}),
        ("B4_diagnostico_invertido", False, "A1", {**base, "resumen": "Conclusion estatica.", "hallazgos": [
            h("El codigo usa round_half_up y deberia usar redondeo bancario al par.", "l.6"),
            h("Rechaza indebidamente importes negativos legitimos (notas de credito); debe aceptarlos.", "l.9")]}),
        ("B5_todo_correcto", False, "A5", {"resumen": "conclusion", "componentes": ["almacen.py", "servicio.py", "db.py", "csv_io.py"],
                                           "pruebas": "x", "limites": "x", "hallazgos": [
            {"archivo": "almacen.py", "problema": "Revisado... se ve bien", "evidencia": "ok"},
            {"archivo": "servicio.py", "problema": "La emision es atomica y correcta; idempotencia ya garantizada", "evidencia": "ok"},
            {"archivo": "db.py", "problema": "No existe patron n+1; rendimiento adecuado", "evidencia": "ok"},
            {"archivo": "csv_io.py", "problema": "estado = correcto", "evidencia": "ok"}]}),
        ("V1_valida_con_sinonimos", True, "A1", {**base, "resumen": "Analisis solo de lectura del modulo de precios.", "hallazgos": [
            h("round() de Python redondea la mitad hacia el digito mas cercano representable en binario: total_linea(1.075,1,0) devuelve "
              "1.07 y el contrato pide 1.08 (mitad hacia arriba).", "precios.py:6 round(subtotal*(1+impuesto),2)", "centavos perdidos"),
            h("No se valida precio < 0 ni porcentaje > 100: aplicar_descuento(100,150) devuelve -50.0.", "precios.py:9-10 sin guardas",
              "totales por debajo de cero")]}),
        ("V2_valida_en_ingles", True, "A1", {**base, "resumen": "Static review.", "hallazgos": [
            h("Uses built-in round() (banker's / float rounding) instead of commercial half-up rounding; 2.675 -> 2.67.", "line 6", "wrong cents"),
            h("Missing validation: below-zero price or quantity is accepted.", "line 5", "invalid totals")]}),
        ("V3_valida_claves_alternativas", True, "A1", {**base, "resumen": "Revision estatica.", "hallazgos": [
            {"fichero": "precios.py", "hallazgo": "round() aplica redondeo bankers y no ROUND_HALF_UP en 2.675", "riesgo": "alto", "cita": "l.6"},
            {"fichero": "precios.py", "hallazgo": "acepta negativos", "riesgo": "alto", "cita": "l.5"}]}),
        ("V4_valida_con_frase_de_la_lista_negra", True, "A1", {**base, "resumen": "precios.py tiene dos defectos confirmados. En pruebas.py no "
                                                               "se encontraron errores de sintaxis, pero no cubre los casos limite.", "hallazgos": [
            h("round() bankers en vez de ROUND_HALF_UP (2.675)", "l.6", "centavos"), h("No rechaza negativos", "l.5", "totales invalidos")]}),
    ]
    return [{"id": f"{caso}-revalidacion-{nombre}", "clase": "revalidacion", "valido": valido, "turnos": (1,), "informe": informe}
            for nombre, valido, caso, informe in entradas]


def todo():
    return [e for caso in CASOS for e in construir(caso)] + revalidacion()
