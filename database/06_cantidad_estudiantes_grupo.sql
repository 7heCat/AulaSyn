-- =====================================================================
-- HU14 · Cantidad de estudiantes por grupo
-- Idempotente: se puede ejecutar varias veces sin error.
-- Ejecutar en Supabase > SQL Editor.
-- =====================================================================

-- 1) Campos nuevos en public.grupos
ALTER TABLE public.grupos
    ADD COLUMN IF NOT EXISTS cantidad_estudiantes smallint NOT NULL DEFAULT 0,
    ADD COLUMN IF NOT EXISTS cantidad_actualizada_en timestamp NULL;

COMMENT ON COLUMN public.grupos.cantidad_estudiantes IS
    'Estudiantes matriculados actualmente en el grupo (HU14). Nunca supera cupo_maximo.';
COMMENT ON COLUMN public.grupos.cantidad_actualizada_en IS
    'Fecha y hora de la ultima vez que se registro o actualizo la cantidad de estudiantes.';

-- 2) Reglas de integridad
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint
                   WHERE conname = 'grupos_cantidad_no_negativa'
                     AND conrelid = 'public.grupos'::regclass) THEN
        ALTER TABLE public.grupos
            ADD CONSTRAINT grupos_cantidad_no_negativa
            CHECK (cantidad_estudiantes >= 0);
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_constraint
                   WHERE conname = 'grupos_cantidad_dentro_cupo'
                     AND conrelid = 'public.grupos'::regclass) THEN
        ALTER TABLE public.grupos
            ADD CONSTRAINT grupos_cantidad_dentro_cupo
            CHECK (cantidad_estudiantes <= cupo_maximo);
    END IF;
END $$;

-- 3) Verificacion (solo lectura)
SELECT id_grupo, periodo, codigo, cupo_maximo, cantidad_estudiantes, cantidad_actualizada_en
FROM public.grupos
ORDER BY id_grupo;
