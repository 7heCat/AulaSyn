"""
HU9 · Condiciones especiales de los estudiantes

  GET   /condiciones-especiales                              página
  GET   /api/condiciones-especiales/catalogo                 condiciones que se pueden elegir
  GET   /api/condiciones-especiales/estudiantes              lista de estudiantes (?q=)
  GET   /api/condiciones-especiales/estudiantes/<id>         ficha: condiciones + historial
  POST  /api/condiciones-especiales/estudiantes/<id>/condiciones   registrar una condición
  PUT   /api/condiciones-especiales/condiciones/<id>         actualizar observación / requisito
  PATCH /api/condiciones-especiales/condiciones/<id>/estado  desactivar o reactivar

Permisos (solo el coordinador):
  consultar_condiciones_estudiantes   páginas y consultas
  gestionar_condiciones_estudiantes   registrar, actualizar y desactivar

Son datos sensibles, por eso cada registro, cambio y consulta de una ficha queda en
auditoria_condiciones_estudiante (quién y cuándo). La auditoría no guarda el texto de
la observación.
"""
import psycopg
from flask import Blueprint, current_app, g, jsonify, render_template, request
from psycopg.rows import dict_row

from config.database import obtener_conexion
from permisos import requiere_permiso

condiciones_bp = Blueprint("condiciones_estudiantes", __name__)

MAX_OBSERVACION = 500
MAX_REQUISITO = 200
MAX_BUSQUEDA = 80
LIMITE_LISTA = 200
MSG_500 = "No fue posible completar la operación. Intenta de nuevo."


def _err(mensaje, codigo, **extra):
    return jsonify({"mensaje": mensaje, **extra}), codigo


def _entero(valor):
    """int estricto (rechaza bool, texto y decimales)."""
    return valor if isinstance(valor, int) and not isinstance(valor, bool) else None


def _texto_opcional(valor, maximo, campo):
    """Devuelve (texto_o_None, error). Vacío -> None."""
    if valor is None:
        return None, None
    if not isinstance(valor, str):
        return None, f"{campo} debe ser texto."
    valor = valor.strip()
    if len(valor) > maximo:
        return None, f"{campo} no puede superar {maximo} caracteres."
    return (valor or None), None


def _auditar(cur, id_estudiante, accion, detalle=None, id_condicion_estudiante=None):
    cur.execute(
        "INSERT INTO public.auditoria_condiciones_estudiante "
        "(id_estudiante, id_condicion_estudiante, accion, id_usuario, detalle) "
        "VALUES (%s, %s, %s, %s, %s)",
        (id_estudiante, id_condicion_estudiante, accion, g.id_usuario, detalle),
    )


def _buscar_estudiante(cur, id_estudiante, bloquear=False):
    cur.execute(
        "SELECT id_usuario, nombres, apellidos, correo, documento "
        "FROM public.usuarios "
        "WHERE id_usuario = %s AND rol = 'estudiante' AND activo = TRUE "
        "  AND estado_cuenta = 'activo'" + (" FOR UPDATE" if bloquear else ""),
        (id_estudiante,),
    )
    return cur.fetchone()


def _leer_condicion(cur, id_cond_est, bloquear=False):
    cur.execute(
        "SELECT ce.id_condicion_estudiante, ce.id_estudiante, ce.id_condicion, ce.activa, "
        "       c.nombre AS condicion "
        "FROM public.condiciones_estudiante ce "
        "JOIN public.catalogo_condiciones_especiales c ON c.id_condicion = ce.id_condicion "
        "WHERE ce.id_condicion_estudiante = %s" + (" FOR UPDATE OF ce" if bloquear else ""),
        (id_cond_est,),
    )
    return cur.fetchone()


# ---------------------------------------------------------------------
# Página y catálogo
# ---------------------------------------------------------------------
@condiciones_bp.route("/condiciones-especiales")
@requiere_permiso("consultar_condiciones_estudiantes")
def pagina_condiciones_especiales():
    return render_template("condiciones_especiales.html")


@condiciones_bp.route("/api/condiciones-especiales/catalogo", methods=["GET"])
@requiere_permiso("consultar_condiciones_estudiantes")
def catalogo():
    try:
        with obtener_conexion() as con, con.cursor(row_factory=dict_row) as cur:
            cur.execute(
                "SELECT id_condicion, nombre, descripcion, requisito_espacio_sugerido, codigo "
                "FROM public.catalogo_condiciones_especiales WHERE activa = TRUE ORDER BY id_condicion"
            )
            filas = cur.fetchall()
    except psycopg.Error:
        current_app.logger.exception("Error al consultar el catálogo de condiciones")
        return _err(MSG_500, 500)
    return jsonify({"catalogo": filas})


# ---------------------------------------------------------------------
# Consulta (D)
# ---------------------------------------------------------------------
@condiciones_bp.route("/api/condiciones-especiales/estudiantes", methods=["GET"])
@requiere_permiso("consultar_condiciones_estudiantes")
def listar_estudiantes():
    q = (request.args.get("q") or "").strip()[:MAX_BUSQUEDA]
    solo = request.args.get("solo_con_condiciones") == "1"
    patron = f"%{q.lower()}%"
    try:
        with obtener_conexion() as con, con.cursor(row_factory=dict_row) as cur:
            cur.execute(
                """
                SELECT u.id_usuario, u.nombres, u.apellidos, u.correo, u.documento,
                       COUNT(ce.id_condicion_estudiante) FILTER (WHERE ce.activa) AS condiciones_activas
                FROM public.usuarios u
                LEFT JOIN public.condiciones_estudiante ce ON ce.id_estudiante = u.id_usuario
                WHERE u.rol = 'estudiante' AND u.activo = TRUE AND u.estado_cuenta = 'activo'
                  AND (%s::text = '' OR LOWER(u.nombres || ' ' || u.apellidos) LIKE %s::text
                       OR LOWER(u.correo) LIKE %s::text OR LOWER(COALESCE(u.documento, '')) LIKE %s::text)
                GROUP BY u.id_usuario
                HAVING (NOT %s::boolean OR COUNT(ce.id_condicion_estudiante) FILTER (WHERE ce.activa) > 0)
                ORDER BY u.nombres, u.apellidos
                LIMIT %s
                """,
                (q, patron, patron, patron, solo, LIMITE_LISTA),
            )
            filas = cur.fetchall()
    except psycopg.Error:
        current_app.logger.exception("Error al listar estudiantes")
        return _err(MSG_500, 500)
    return jsonify({"estudiantes": filas})


@condiciones_bp.route("/api/condiciones-especiales/estudiantes/<int:id_estudiante>", methods=["GET"])
@requiere_permiso("consultar_condiciones_estudiantes")
def ficha_estudiante(id_estudiante):
    try:
        with obtener_conexion() as con, con.cursor(row_factory=dict_row) as cur:
            estudiante = _buscar_estudiante(cur, id_estudiante)
            if estudiante is None:
                return _err("El estudiante no existe o no está activo.", 404)
            cur.execute(
                """
                SELECT ce.id_condicion_estudiante, ce.id_condicion, c.nombre AS condicion,
                       ce.observacion, ce.requisito_espacio, ce.activa,
                       to_char(ce.fecha_creacion, 'YYYY-MM-DD HH24:MI') AS fecha_creacion,
                       to_char(ce.fecha_actualizacion, 'YYYY-MM-DD HH24:MI') AS fecha_actualizacion
                FROM public.condiciones_estudiante ce
                JOIN public.catalogo_condiciones_especiales c ON c.id_condicion = ce.id_condicion
                WHERE ce.id_estudiante = %s
                ORDER BY ce.activa DESC, ce.fecha_creacion DESC
                """,
                (id_estudiante,),
            )
            condiciones = cur.fetchall()
            # Historial: se lee ANTES de anotar esta consulta.
            cur.execute(
                """
                SELECT a.accion, a.detalle,
                       to_char(a.fecha, 'YYYY-MM-DD HH24:MI') AS fecha,
                       u.nombres || ' ' || u.apellidos AS usuario
                FROM public.auditoria_condiciones_estudiante a
                JOIN public.usuarios u ON u.id_usuario = a.id_usuario
                WHERE a.id_estudiante = %s
                ORDER BY a.fecha DESC, a.id_auditoria DESC
                LIMIT 20
                """,
                (id_estudiante,),
            )
            historial = cur.fetchall()
            _auditar(cur, id_estudiante, "consultar", "Consulta de la ficha")
    except psycopg.Error:
        current_app.logger.exception("Error al consultar la ficha del estudiante")
        return _err(MSG_500, 500)
    return jsonify({"estudiante": estudiante, "condiciones": condiciones, "historial": historial})


# ---------------------------------------------------------------------
# Registro y actualización (C)
# ---------------------------------------------------------------------
@condiciones_bp.route("/api/condiciones-especiales/estudiantes/<int:id_estudiante>/condiciones",
                      methods=["POST"])
@requiere_permiso("gestionar_condiciones_estudiantes")
def registrar_condicion(id_estudiante):
    datos = request.get_json(silent=True)
    datos = datos if isinstance(datos, dict) else {}
    id_condicion = _entero(datos.get("id_condicion"))
    if id_condicion is None:
        return _err("Selecciona una condición.", 400)
    observacion, error = _texto_opcional(datos.get("observacion"), MAX_OBSERVACION, "La observación")
    if error:
        return _err(error, 400)
    requisito, error = _texto_opcional(datos.get("requisito_espacio"), MAX_REQUISITO, "El requisito de espacio")
    if error:
        return _err(error, 400)
    try:
        with obtener_conexion() as con, con.cursor(row_factory=dict_row) as cur:
            if _buscar_estudiante(cur, id_estudiante, bloquear=True) is None:
                return _err("El estudiante no existe o no está activo.", 404)
            cur.execute(
                "SELECT nombre, codigo FROM public.catalogo_condiciones_especiales "
                "WHERE id_condicion = %s AND activa = TRUE", (id_condicion,))
            cat = cur.fetchone()
            if cat is None:
                return _err("La condición seleccionada no está disponible.", 404)
            if cat["codigo"] == "otra" and not observacion:
                return _err("Describe la condición en la observación.", 400)
            cur.execute(
                "SELECT 1 FROM public.condiciones_estudiante "
                "WHERE id_estudiante = %s AND id_condicion = %s AND activa", (id_estudiante, id_condicion))
            if cur.fetchone():
                return _err("El estudiante ya tiene registrada esa condición.", 409)
            cur.execute(
                "INSERT INTO public.condiciones_estudiante "
                "(id_estudiante, id_condicion, observacion, requisito_espacio, creado_por) "
                "VALUES (%s, %s, %s, %s, %s) RETURNING id_condicion_estudiante",
                (id_estudiante, id_condicion, observacion, requisito, g.id_usuario),
            )
            nuevo = cur.fetchone()["id_condicion_estudiante"]
            _auditar(cur, id_estudiante, "registrar", cat["nombre"], nuevo)
    except psycopg.errors.UniqueViolation:
        return _err("El estudiante ya tiene registrada esa condición.", 409)
    except psycopg.Error:
        current_app.logger.exception("Error al registrar la condición")
        return _err(MSG_500, 500)
    return jsonify({"mensaje": "Condición registrada correctamente.",
                    "id_condicion_estudiante": nuevo}), 201


@condiciones_bp.route("/api/condiciones-especiales/condiciones/<int:id_cond_est>", methods=["PUT"])
@requiere_permiso("gestionar_condiciones_estudiantes")
def actualizar_condicion(id_cond_est):
    datos = request.get_json(silent=True)
    datos = datos if isinstance(datos, dict) else {}
    observacion, error = _texto_opcional(datos.get("observacion"), MAX_OBSERVACION, "La observación")
    if error:
        return _err(error, 400)
    requisito, error = _texto_opcional(datos.get("requisito_espacio"), MAX_REQUISITO, "El requisito de espacio")
    if error:
        return _err(error, 400)
    try:
        with obtener_conexion() as con, con.cursor(row_factory=dict_row) as cur:
            actual = _leer_condicion(cur, id_cond_est, bloquear=True)
            if actual is None:
                return _err("La condición no existe.", 404)
            if not actual["activa"]:
                return _err("La condición está desactivada. Reactívala para editarla.", 409)
            cur.execute("SELECT codigo FROM public.catalogo_condiciones_especiales WHERE id_condicion = %s",
                        (actual["id_condicion"],))
            if cur.fetchone()["codigo"] == "otra" and not observacion:
                return _err("Describe la condición en la observación.", 400)
            cur.execute(
                "UPDATE public.condiciones_estudiante "
                "SET observacion = %s, requisito_espacio = %s, "
                "    actualizado_por = %s, fecha_actualizacion = CURRENT_TIMESTAMP "
                "WHERE id_condicion_estudiante = %s",
                (observacion, requisito, g.id_usuario, id_cond_est),
            )
            _auditar(cur, actual["id_estudiante"], "actualizar", actual["condicion"], id_cond_est)
    except psycopg.Error:
        current_app.logger.exception("Error al actualizar la condición")
        return _err(MSG_500, 500)
    return jsonify({"mensaje": "Condición actualizada correctamente."})


@condiciones_bp.route("/api/condiciones-especiales/condiciones/<int:id_cond_est>/estado", methods=["PATCH"])
@requiere_permiso("gestionar_condiciones_estudiantes")
def cambiar_estado_condicion(id_cond_est):
    datos = request.get_json(silent=True)
    activa = datos.get("activa") if isinstance(datos, dict) else None
    if not isinstance(activa, bool):
        return _err("El estado enviado no es válido.", 400)
    try:
        with obtener_conexion() as con, con.cursor(row_factory=dict_row) as cur:
            actual = _leer_condicion(cur, id_cond_est, bloquear=True)
            if actual is None:
                return _err("La condición no existe.", 404)
            if actual["activa"] == activa:
                return jsonify({"mensaje": "La condición ya tenía ese estado."})
            if activa:
                cur.execute(
                    "SELECT 1 FROM public.condiciones_estudiante "
                    "WHERE id_estudiante = %s AND id_condicion = %s AND activa",
                    (actual["id_estudiante"], actual["id_condicion"]))
                if cur.fetchone():
                    return _err("El estudiante ya tiene esa condición activa.", 409)
            cur.execute(
                "UPDATE public.condiciones_estudiante "
                "SET activa = %s, actualizado_por = %s, fecha_actualizacion = CURRENT_TIMESTAMP "
                "WHERE id_condicion_estudiante = %s",
                (activa, g.id_usuario, id_cond_est),
            )
            _auditar(cur, actual["id_estudiante"], "reactivar" if activa else "desactivar",
                     actual["condicion"], id_cond_est)
    except psycopg.errors.UniqueViolation:
        return _err("El estudiante ya tiene esa condición activa.", 409)
    except psycopg.Error:
        current_app.logger.exception("Error al cambiar el estado de la condición")
        return _err(MSG_500, 500)
    return jsonify({"mensaje": "Condición reactivada." if activa else "Condición desactivada."})
