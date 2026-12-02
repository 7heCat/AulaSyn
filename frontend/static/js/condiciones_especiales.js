/* HU9 · Condiciones especiales de los estudiantes */
(() => {
    'use strict';

    const API = '/api/condiciones-especiales';
    const $ = (id) => document.getElementById(id);

    let catalogo = [];
    let estudiantes = [];
    let estudianteActual = null;   // { id_usuario, ... }
    let condiciones = [];
    let saliendo = false;          // evita avisos falsos si el usuario cambia de página
    let ultimaFicha = 0;           // descarta respuestas viejas si se hace clic rápido

    window.addEventListener('beforeunload', () => { saliendo = true; });

    const esc = (valor) => String(valor ?? '').replace(/[&<>"']/g, (c) => (
        { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
    ));

    // ------------------------------------------------------------ utilidades
    function aviso(mensaje, esError = false) {
        const caja = $('ce-notificacion');
        caja.textContent = mensaje;
        caja.classList.toggle('error', esError);
        caja.classList.add('visible');
        setTimeout(() => caja.classList.remove('visible'), 4000);
    }

    async function pedir(url, opciones = {}) {
        let respuesta;
        try {
            respuesta = await fetch(url, opciones);
        } catch (e) {
            if (saliendo) throw new Error('');
            throw new Error('No hay conexión con el servidor. Revisa que la aplicación esté en marcha.');
        }
        let json = {};
        try { json = await respuesta.json(); } catch (e) { /* respuesta sin cuerpo */ }
        if (!respuesta.ok) throw new Error(json.mensaje || 'No fue posible completar la operación.');
        return json;
    }

    function enviarJSON(metodo, cuerpo) {
        return { method: metodo, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(cuerpo) };
    }

    function mostrarError(error) {
        if (error.message) aviso(error.message, true);
    }

    // ------------------------------------------------------------ catálogo
    async function cargarCatalogo() {
        const datos = await pedir(`${API}/catalogo`);
        catalogo = datos.catalogo || [];
        $('ce-condicion').innerHTML = catalogo
            .map((c) => `<option value="${c.id_condicion}">${esc(c.nombre)}</option>`).join('');
    }

    // ------------------------------------------------------------ lista
    async function cargarEstudiantes() {
        const q = $('ce-buscar').value.trim();
        const solo = $('ce-solo').checked ? '1' : '0';
        try {
            const datos = await pedir(`${API}/estudiantes?q=${encodeURIComponent(q)}&solo_con_condiciones=${solo}`);
            estudiantes = datos.estudiantes || [];
            pintarLista();
        } catch (e) {
            $('ce-estudiantes').innerHTML = `<li class="ce-vacio">${esc(e.message || 'No se pudo cargar la lista.')}</li>`;
        }
    }

    function pintarLista() {
        const lista = $('ce-estudiantes');
        if (!estudiantes.length) {
            lista.innerHTML = '<li class="ce-vacio">No se encontraron estudiantes.</li>';
            return;
        }
        lista.innerHTML = estudiantes.map((e) => {
            const n = Number(e.condiciones_activas) || 0;
            const activo = estudianteActual && estudianteActual.id_usuario === e.id_usuario ? ' activo' : '';
            return `<li><button type="button" class="${activo.trim()}" data-id="${e.id_usuario}">
                <span><strong>${esc(e.nombres)} ${esc(e.apellidos)}</strong>
                <small>${esc(e.documento || e.correo)}</small></span>
                <span class="ce-badge ${n ? '' : 'cero'}">${n} ${n === 1 ? 'condición' : 'condiciones'}</span>
            </button></li>`;
        }).join('');
    }

    // ------------------------------------------------------------ ficha
    async function abrirFicha(idEstudiante) {
        const turno = ++ultimaFicha;
        try {
            const datos = await pedir(`${API}/estudiantes/${idEstudiante}`);
            if (turno !== ultimaFicha) return;
            estudianteActual = datos.estudiante;
            condiciones = datos.condiciones || [];
            $('ce-ficha-vacia').hidden = true;
            $('ce-detalle').hidden = false;
            $('ce-nombre').textContent = `${datos.estudiante.nombres} ${datos.estudiante.apellidos}`;
            $('ce-datos').textContent = [datos.estudiante.documento, datos.estudiante.correo].filter(Boolean).join(' · ');
            pintarCondiciones();
            pintarHistorial(datos.historial || []);
            pintarLista();
        } catch (e) {
            mostrarError(e);
        }
    }

    function pintarCondiciones() {
        const cuerpo = $('ce-condiciones');
        if (!condiciones.length) {
            cuerpo.innerHTML = '<tr><td colspan="5" class="ce-vacio">Este estudiante no tiene condiciones registradas.</td></tr>';
            return;
        }
        cuerpo.innerHTML = condiciones.map((c) => `
            <tr class="${c.activa ? '' : 'inactiva'}">
                <td><strong>${esc(c.condicion)}</strong></td>
                <td>${esc(c.requisito_espacio || '—')}</td>
                <td>${esc(c.observacion || '—')}</td>
                <td><span class="ce-estado ${c.activa ? 'activa' : 'inactiva'}">${c.activa ? 'Activa' : 'Desactivada'}</span></td>
                <td>
                    ${c.activa ? `<button type="button" data-editar="${c.id_condicion_estudiante}">Editar</button>` : ''}
                    <button type="button" data-estado="${c.id_condicion_estudiante}" data-activa="${!c.activa}">
                        ${c.activa ? 'Desactivar' : 'Reactivar'}
                    </button>
                </td>
            </tr>`).join('');
    }

    function pintarHistorial(historial) {
        $('ce-historial').innerHTML = historial.length
            ? historial.map((h) => `<li><strong>${esc(h.usuario)}</strong> · ${esc(h.accion)}
                ${h.detalle ? '· ' + esc(h.detalle) : ''} <span>(${esc(h.fecha)})</span></li>`).join('')
            : '<li>Aún no hay movimientos registrados.</li>';
    }

    async function refrescar() {
        if (estudianteActual) await abrirFicha(estudianteActual.id_usuario);
        await cargarEstudiantes();
    }

    // ------------------------------------------------------------ modal
    function abrirModal(condicion = null) {
        $('ce-form').reset();
        $('ce-error').hidden = true;
        $('ce-id').value = condicion ? condicion.id_condicion_estudiante : '';
        $('ce-modal-titulo').textContent = condicion ? 'Editar condición' : 'Registrar condición';
        $('ce-condicion').disabled = Boolean(condicion);
        if (condicion) {
            $('ce-condicion').value = condicion.id_condicion;
            $('ce-requisito').value = condicion.requisito_espacio || '';
            $('ce-observacion').value = condicion.observacion || '';
        } else {
            sugerirRequisito();
        }
        actualizarContador();
        $('ce-modal').classList.add('visible');
        $('ce-modal').setAttribute('aria-hidden', 'false');
        (condicion ? $('ce-requisito') : $('ce-condicion')).focus();
    }

    function cerrarModal() {
        $('ce-modal').classList.remove('visible');
        $('ce-modal').setAttribute('aria-hidden', 'true');
    }

    function sugerirRequisito() {
        const elegido = catalogo.find((c) => String(c.id_condicion) === $('ce-condicion').value);
        $('ce-requisito').value = elegido && elegido.requisito_espacio_sugerido ? elegido.requisito_espacio_sugerido : '';
    }

    function actualizarContador() {
        $('ce-contador').textContent = `${$('ce-observacion').value.length} / 500`;
    }

    function errorModal(mensaje) {
        const caja = $('ce-error');
        caja.textContent = mensaje;
        caja.hidden = false;
    }

    async function guardar(evento) {
        evento.preventDefault();
        if (!estudianteActual) return;
        const id = $('ce-id').value;
        const cuerpo = {
            observacion: $('ce-observacion').value.trim(),
            requisito_espacio: $('ce-requisito').value.trim(),
        };
        if (!id) cuerpo.id_condicion = Number($('ce-condicion').value);
        if (!id && !cuerpo.id_condicion) { errorModal('Selecciona una condición.'); return; }

        const elegida = catalogo.find((c) => c.id_condicion === (id
            ? (condiciones.find((x) => String(x.id_condicion_estudiante) === id) || {}).id_condicion
            : cuerpo.id_condicion));
        if (elegida && elegida.codigo === 'otra' && !cuerpo.observacion) {
            errorModal('Describe la condición en la observación.');
            return;
        }

        const boton = $('ce-form').querySelector('button[type="submit"]');
        boton.disabled = true;
        try {
            const url = id
                ? `${API}/condiciones/${id}`
                : `${API}/estudiantes/${estudianteActual.id_usuario}/condiciones`;
            const datos = await pedir(url, enviarJSON(id ? 'PUT' : 'POST', cuerpo));
            cerrarModal();
            aviso(datos.mensaje);
            await refrescar();
        } catch (e) {
            errorModal(e.message || 'No fue posible guardar.');
        } finally {
            boton.disabled = false;
        }
    }

    async function cambiarEstado(id, activa) {
        try {
            const datos = await pedir(`${API}/condiciones/${id}/estado`, enviarJSON('PATCH', { activa }));
            aviso(datos.mensaje);
            await refrescar();
        } catch (e) {
            mostrarError(e);
        }
    }

    // ------------------------------------------------------------ eventos
    let temporizador = null;
    $('ce-buscar').addEventListener('input', () => {
        clearTimeout(temporizador);
        temporizador = setTimeout(cargarEstudiantes, 250);
    });
    $('ce-solo').addEventListener('change', cargarEstudiantes);

    $('ce-estudiantes').addEventListener('click', (e) => {
        const boton = e.target.closest('[data-id]');
        if (boton) abrirFicha(Number(boton.dataset.id));
    });

    $('ce-nueva').addEventListener('click', () => abrirModal());
    $('ce-cerrar').addEventListener('click', cerrarModal);
    $('ce-cancelar').addEventListener('click', cerrarModal);
    $('ce-condicion').addEventListener('change', sugerirRequisito);
    $('ce-observacion').addEventListener('input', actualizarContador);
    $('ce-form').addEventListener('submit', guardar);
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') cerrarModal(); });

    $('ce-condiciones').addEventListener('click', (e) => {
        const editar = e.target.closest('[data-editar]');
        if (editar) {
            const c = condiciones.find((x) => x.id_condicion_estudiante === Number(editar.dataset.editar));
            if (c) abrirModal(c);
            return;
        }
        const estado = e.target.closest('[data-estado]');
        if (estado) cambiarEstado(Number(estado.dataset.estado), estado.dataset.activa === 'true');
    });

    // ------------------------------------------------------------ inicio
    Promise.all([cargarCatalogo(), cargarEstudiantes()]).catch(mostrarError);
})();
