-- =====================================================================
-- HU9 · Condiciones especiales de los estudiantes
-- Idempotente: se puede ejecutar varias veces sin error.
-- Ejecutar en Supabase > SQL Editor.
--
-- Crea:
--   1) catalogo_condiciones_especiales     lista de condiciones que se pueden elegir
--   2) condiciones_estudiante              condiciones registradas a cada estudiante
--   3) auditoria_condiciones_estudiante    quién registró, cambió o consultó (dato sensible)
--   4) permisos nuevos y su asignación al coordinador
-- =====================================================================

-- 1) Catálogo ----------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.catalogo_condiciones_especiales (
    id_condicion               smallint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    codigo                     varchar(40)  NOT NULL UNIQUE,
    nombre                     varchar(80)  NOT NULL UNIQUE,
    descripcion                text,
    requisito_espacio_sugerido varchar(200),
    activa                     boolean      NOT NULL DEFAULT TRUE
);

INSERT INTO public.catalogo_condiciones_especiales (codigo, nombre, descripcion, requisito_espacio_sugerido)
VALUES
  ('movilidad_reducida',   'Movilidad reducida',
   'Dificultad para desplazarse o subir escaleras.',
   'Salón en primer piso o con acceso por rampa o ascensor'),
  ('discapacidad_visual',  'Discapacidad visual',
   'Baja visión o ceguera.',
   'Ubicación cercana al tablero y buena iluminación'),
  ('discapacidad_auditiva','Discapacidad auditiva',
   'Pérdida auditiva parcial o total.',
   'Ubicación frontal con buena acústica y línea de visión al docente'),
  ('otra',                 'Otra condición',
   'Cualquier otra necesidad; se describe en la observación.',
   NULL)
ON CONFLICT (codigo) DO NOTHING;

-- 2) Condiciones por estudiante ----------------------------------------
CREATE TABLE IF NOT EXISTS public.condiciones_estudiante (
    id_condicion_estudiante bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_estudiante           integer  NOT NULL REFERENCES public.usuarios(id_usuario),
    id_condicion            smallint NOT NULL REFERENCES public.catalogo_condiciones_especiales(id_condicion),
    observacion             varchar(500),
    requisito_espacio       varchar(200),
    activa                  boolean  NOT NULL DEFAULT TRUE,
    creado_por              integer  REFERENCES public.usuarios(id_usuario),
    fecha_creacion          timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP,
    actualizado_por         integer  REFERENCES public.usuarios(id_usuario),
    fecha_actualizacion     timestamp
);

-- Un estudiante no puede tener la misma condición activa dos veces.
CREATE UNIQUE INDEX IF NOT EXISTS uq_condicion_estudiante_activa
    ON public.condiciones_estudiante (id_estudiante, id_condicion)
    WHERE activa;

CREATE INDEX IF NOT EXISTS idx_condiciones_estudiante_estudiante
    ON public.condiciones_estudiante (id_estudiante);

-- 3) Auditoría ----------------------------------------------------------
-- No guarda el texto de la observación: solo quién hizo qué y cuándo.
CREATE TABLE IF NOT EXISTS public.auditoria_condiciones_estudiante (
    id_auditoria            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    id_estudiante           integer NOT NULL REFERENCES public.usuarios(id_usuario),
    id_condicion_estudiante bigint,
    accion                  varchar(20) NOT NULL
        CHECK (accion IN ('registrar', 'actualizar', 'desactivar', 'reactivar', 'consultar')),
    id_usuario              integer NOT NULL REFERENCES public.usuarios(id_usuario),
    detalle                 varchar(200),
    fecha                   timestamp NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_auditoria_condiciones_estudiante
    ON public.auditoria_condiciones_estudiante (id_estudiante, fecha DESC);

-- 4) Seguridad: datos sensibles, igual que las demás tablas (RLS activo).
--    El backend se conecta con el usuario propietario, así que no se ve afectado;
--    sin políticas, nadie puede leerlas por la API pública de Supabase.
ALTER TABLE public.catalogo_condiciones_especiales   ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.condiciones_estudiante            ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.auditoria_condiciones_estudiante  ENABLE ROW LEVEL SECURITY;

-- 5) Permisos: solo el coordinador accede a estos datos -----------------
INSERT INTO public.permisos (codigo, nombre, descripcion) VALUES
  ('consultar_condiciones_estudiantes', 'Consultar condiciones especiales',
   'Ver las condiciones especiales registradas de los estudiantes.'),
  ('gestionar_condiciones_estudiantes', 'Gestionar condiciones especiales',
   'Registrar, actualizar y desactivar condiciones especiales de los estudiantes.')
ON CONFLICT (codigo) DO NOTHING;

INSERT INTO public.rol_permiso (id_rol, id_permiso)
SELECT r.id_rol, p.id_permiso
FROM public.roles r
JOIN public.permisos p
  ON p.codigo IN ('consultar_condiciones_estudiantes', 'gestionar_condiciones_estudiantes')
WHERE r.codigo = 'coordinador'
ON CONFLICT DO NOTHING;

-- 6) Verificación (solo lectura) ---------------------------------------
SELECT nombre, requisito_espacio_sugerido FROM public.catalogo_condiciones_especiales ORDER BY id_condicion;

SELECT r.codigo AS rol, p.codigo AS permiso
FROM public.rol_permiso rp
JOIN public.roles r ON r.id_rol = rp.id_rol
JOIN public.permisos p ON p.id_permiso = rp.id_permiso
WHERE p.codigo LIKE '%condiciones_estudiantes'
ORDER BY 1, 2;
