// El pegamento: pide el modelo, dibuja, escucha los eventos y abre el
// detalle de cada caja.

import { ruta, medio, curva, ordenar, banda, hueco, partir } from "./diagrama.js";

const { createApp } = Vue;

createApp({
  data() {
    return {
      tamano: 100,
      vista: "arquitectura",
      pestanas: [
        { id: "arquitectura", titulo: "Arquitectura" },
        { id: "servicios", titulo: "Servicios" },
        { id: "datos", titulo: "Datos" },
        { id: "flota", titulo: "Flota" },
        { id: "cuenta", titulo: "Cuenta" },
      ],

      // La flota. Las tres tablas de abajo van por MAC: cada fila tiene
      // su archivo elegido, su versión escrita, su mensaje y si está
      // subiendo. Así dos placas pueden actualizarse a la vez.
      // «cargando» hasta la primera respuesta. Sin él, mientras llega
      // (son varias llamadas a AWS por placa) la pestaña dice «ninguna
      // placa registrada», y eso se cree.
      flota: { cargando: true, placas: [], desconocidas: [] },
      altaMac: "",
      altaNota: "",
      versiones: {},
      mensajes: {},
      ocupado: {},

      cuenta: { direcciones: [] },
      // Qué ficha acaba de copiarse, para cambiarle el botón un
      // segundo. Sin ese acuse, copiar no se nota y la gente le da
      // tres veces.
      copiado: null,

      nodos: [],
      aristas: [],
      lienzo: { w: 1280, h: 568, pasillo: 1000 },
      leyenda: [],
      equipo: "",
      autor: "",
      demo: false,
      motivo: "",

      modo: "normal",
      modos: [
        { id: "normal", titulo: "Qué pasa" },
        { id: "permisos", titulo: "Qué lo autoriza" },
        { id: "dependencias", titulo: "Qué se rompe" },
      ],
      roto: null,
      ramasVivas: [],
      ultimaFila: null,
      cuandoLlego: null,
      ahora: Date.now(),
      _apagar: null,

      detalle: null,
      pestanaDetalle: "Qué es",
      yaml: [],

      estado: { nodos: {} },

      consulta: { accion: "ultimas", n: 50, umbral: 90 },
      pidiendo: false,
      respuesta: null,
      // La fila bajo el cursor en los gráficos (null = ninguna) y en qué
      // gráfico está, que es donde sale el tooltip.
      cursor: null,
      cursorEn: "nivel",
    };
  },

  computed: {
    // «Oscar Giraldo Castillo» → «OG»: nombre y primer apellido.
    iniciales() {
      return this.autor.split(/\s+/).filter(Boolean).slice(0, 2)
        .map((p) => p[0].toUpperCase()).join("");
    },

    // Las flechas con su camino ya calculado.
    aristasDibujo() {
      const por = {};
      this.nodos.forEach((n) => (por[n.id] = n));
      // El texto de la etiqueta se parte AQUÍ y no en la plantilla
      // porque depende del modo: en «qué lo autoriza» son frases
      // enteras y hay que repartirlas en varias líneas para que quepan
      // en el hueco entre columnas. Al ser un computed, Vue lo rehace
      // solo cuando cambias de modo.
      const L = this.lienzo;
      const permisos = this.modo === "permisos";
      return this.aristas
        .filter((a) => por[a.de] && por[a.a])
        .map((a, i) => {
          const de = por[a.de], al = por[a.a];
          return {
            ...a,
            d: ruta(de, al, i, L.pasillo, a.via),
            m: medio(de, al, L.pasillo, a.via),
            // 5.9 y 6.2 son lo que mide un carácter de la fuente
            // monoespaciada a 10 px y a 10,5 px, que son los dos
            // tamaños que usa .etiqueta-arista.
            lineas: partir(permisos ? a.autoriza : a.etiqueta,
                           hueco(de, al, L.w, L.pasillo, a.via),
                           permisos ? 5.9 : 6.2),
          };
        });
    },

    // Lo que le pasa a cada caja si quitamos la que está seleccionada.
    efectos() {
      const n = this.nodoPorId(this.roto);
      if (!n || !n.si_falta) return {};
      const m = {};
      n.si_falta.forEach((f) => { m[f.nodo] = f; });
      return m;
    },

    filas() {
      if (!this.respuesta) return [];
      return ordenar(this.respuesta.filas || []);
    },

    resumen() {
      return this.respuesta && this.respuesta.resumen;
    },

    columnas() {
      const vistas = [];
      for (const f of this.filas) {
        for (const k of Object.keys(f)) if (!vistas.includes(k)) vistas.push(k);
      }
      const primero = ["momento", "dispositivo", "nivel"];
      return [...primero.filter((k) => vistas.includes(k)),
              ...vistas.filter((k) => !primero.includes(k))];
    },

    // El WHERE de la regla de alarmas, leído de la cuenta por el servidor.
    filtro() {
      return (this.respuesta && this.respuesta.filtro) || null;
    },

    // La línea del nivel: el umbral del filtro si la regla lo tiene; si no,
    // el del resumen, como antes.
    umbralNivel() {
      const c = this.condicion("nivel");
      if (c) return c.valor;
      return this.resumen ? Number(this.resumen.umbral) : null;
    },

    umbralTemp() {
      const c = this.condicion("temp");
      return c ? c.valor : null;
    },

    grafico() {
      return curva(this.filas, "nivel", this.umbralNivel);
    },

    graficoTemp() {
      return curva(this.filas, "temp", this.umbralTemp);
    },

    // Los tramos en que la fila cumple TODO el filtro: ahí la regla dispara.
    // Cada fila ocupa de la mitad con la anterior a la mitad con la siguiente,
    // y las seguidas se juntan en una sola franja.
    franjas() {
      const g = this.grafico, n = this.filas.length;
      if (!g || !this.condicionesFiltro.length) return [];
      const borde = (i) => (i < 0 ? 0 : i >= n - 1 ? g.ancho : (g.enX(i) + g.enX(i + 1)) / 2);
      const tramos = [];
      this.filas.forEach((f, i) => {
        if (!this.cumple(f)) return;
        const ultimo = tramos[tramos.length - 1];
        if (ultimo && ultimo.hasta === i - 1) ultimo.hasta = i;
        else tramos.push({ desde: i, hasta: i });
      });
      return tramos.map((t) => {
        const x = borde(t.desde - 1);
        return { x, w: borde(t.hasta) - x };
      });
    },

    condicionesFiltro() {
      return (this.filtro && this.filtro.condiciones) || [];
    },

    cuantasCumplen() {
      return this.filas.filter((f) => this.cumple(f)).length;
    },

    // El tooltip: los valores de la fila bajo el cursor, junto a su punto en
    // el gráfico donde está el cursor. Se da la vuelta cerca de los bordes
    // para no salirse de la tarjeta.
    tip() {
      if (this.cursor === null) return null;
      const f = this.filas[this.cursor];
      const g = this.cursorEn === "temp" ? this.graficoTemp : this.grafico;
      if (!f || !g) return null;
      const p = g.puntos.find((q) => q.i === this.cursor);
      const x = (g.enX(this.cursor) / g.ancho) * 100;
      const y = p ? (p.y / g.alto) * 100 : 50;
      const tx = x > 75 ? "calc(-100% - 14px)" : x < 25 ? "14px" : "-50%";
      const ty = y > 45 ? "calc(-100% - 14px)" : "14px";
      return {
        serie: this.cursorEn,
        hora: this.hora(f.momento), nivel: f.nivel, temp: f.temp,
        cumple: this.cumple(f),
        estilo: { left: x + "%", top: y + "%", transform: `translate(${tx}, ${ty})` },
      };
    },

    xCursor() {
      return this.cursor === null || !this.grafico ? null : this.grafico.enX(this.cursor);
    },

    // Cuánto hace del último mensaje, y si el equipo dejó de publicar.
    // Importa en clase: un alumno con el dispositivo apagado tiene que
    // leer "no está publicando", no quedarse mirando un dibujo quieto.
    antiguedad() {
      if (!this.cuandoLlego) return null;
      const s = Math.max(0, Math.round((this.ahora - this.cuandoLlego) / 1000));
      if (s < 60) return `hace ${s} s`;
      if (s < 3600) return `hace ${Math.round(s / 60)} min`;
      return `hace ${Math.round(s / 3600)} h`;
    },

    parado() {
      return this.cuandoLlego !== null && this.ahora - this.cuandoLlego > 60000;
    },

    yUmbral() {
      const g = this.grafico, u = this.umbralNivel;
      if (!g || u === null) return null;
      return u < g.min || u > g.max ? null : g.enY(u);
    },

    yUmbralTemp() {
      const g = this.graficoTemp, u = this.umbralTemp;
      if (!g || u === null) return null;
      return u < g.min || u > g.max ? null : g.enY(u);
    },
  },

  async mounted() {
    const a = await (await fetch("/api/arquitectura")).json();
    this.nodos = a.nodos;
    this.aristas = a.aristas;
    this.lienzo = a.lienzo;
    this.leyenda = a.leyenda;
    this.equipo = a.equipo;
    this.autor = a.autor || "";
    if (this.autor) document.title = `${this.autor} · Plataforma IoT`;
    this.demo = a.demo;
    this.motivo = a.motivo;

    this.escuchar();
    // Cada cinco segundos, no cada uno: «hace 40 s» no necesita más
    // precisión, y tocar una propiedad reactiva repinta el dibujo
    // entero. A un segundo, la página no para quieta nunca.
    setInterval(() => { this.ahora = Date.now(); }, 5000);
    this.pedirEstado();
    setInterval(() => this.pedirEstado(), 30000);
    this.pedirDatos();
    this.pedirCuenta();
    // La flota solo se pregunta con su pestaña abierta: son varias
    // llamadas a AWS por placa, y nadie las mira desde otra pestaña.
    setInterval(() => { if (this.vista === "flota") this.pedirFlota(); }, 5000);
  },

  watch: {
    vista(v) {
      if (v === "flota") this.pedirFlota(true);
    },
  },

  methods: {
    banda,

    ajustar(d) {
      this.tamano = Math.min(170, Math.max(70, this.tamano + d));
      document.getElementById("app").style.zoom = this.tamano / 100;
    },

    // Cada mensaje que llega enciende sus ramas durante un momento. El
    // parpadeo es el dato: si una rama no se enciende, su regla no la
    // activó.
    escuchar() {
      const es = new EventSource("/api/eventos");
      es.onmessage = (ev) => {
        const d = JSON.parse(ev.data);
        if (d.tipo !== "fila") return;
        this.ultimaFila = d.fila;
        this.cuandoLlego = Date.parse(d.fila.momento) || Date.now();
        // Un evento histórico no enciende nada: no acaba de pasar.
        if (d.historico) return;
        this.ramasVivas = d.ramas;
        clearTimeout(this._apagar);
        this._apagar = setTimeout(() => { this.ramasVivas = []; }, 1600);
      };
    },

    async pedirEstado() {
      if (this.demo) return;
      try {
        this.estado = await (await fetch("/api/estado")).json();
      } catch (e) { /* la vista aguanta sin estado */ }
    },

    // -----------------------------------------------------------------
    //  La flota
    // -----------------------------------------------------------------
    // Cada petición lleva su número y solo se pinta la última. Sin esto,
    // una lectura periódica que salió ANTES de registrar una placa llega
    // DESPUÉS y la tabla vuelve a enseñar lo de antes durante cinco
    // segundos, justo cuando estás mirando a ver si salió.
    //
    // Y la lectura periódica no sale si hay otra en vuelo: si AWS tarda
    // más que el intervalo, cada una anularía a la anterior antes de
    // llegar y la tabla no se pintaría nunca. Las que vienen de un
    // botón (forzar) sí salen siempre, y ganan por ser las últimas.
    async pedirFlota(forzar = false) {
      if (this._flotaEnVuelo && !forzar) return;
      const n = (this._turnoFlota = (this._turnoFlota || 0) + 1);
      this._flotaEnVuelo = true;
      try {
        const d = await (await fetch("/api/flota")).json();
        if (n === this._turnoFlota) this.flota = d;
      } catch (e) {
        /* la pestaña se queda como estaba */
      } finally {
        if (n === this._turnoFlota) this._flotaEnVuelo = false;
      }
    },

    formatoMac(m) {
      return String(m || "").toUpperCase().match(/.{1,2}/g)?.join(":") || "";
    },

    hace(iso) {
      if (!iso) return "—";
      const s = Math.max(0, Math.round((this.ahora - Date.parse(iso)) / 1000));
      if (s < 60) return `hace ${s} s`;
      if (s < 3600) return `hace ${Math.round(s / 60)} min`;
      if (s < 86400) return `hace ${Math.round(s / 3600)} h`;
      return `hace ${Math.round(s / 86400)} d`;
    },

    // El aprovisionamiento, en palabras. Sale de la fila de la tabla,
    // que escriben esta página (el alta) y el portero (el resto).
    estadoAprov(p) {
      if (p.estado !== "aprovisionado") {
        return { clase: "espera", texto: "Esperando a la placa",
                 detalle: `registrada ${this.hace(p.dado_de_alta)}` };
      }
      // Rechazos posteriores a aprovisionarse: alguien volvió a usar la
      // MAC. Puede ser la propia placa tras borrarle la memoria… o no.
      if (p.ultimo_rechazo && Date.parse(p.ultimo_rechazo) > Date.parse(p.aprovisionado_en)) {
        const n = p.rechazos || 1;
        return { clase: "alerta", texto: "Aprovisionada · intento rechazado",
                 detalle: `alguien volvió a usar esta MAC ${this.hace(p.ultimo_rechazo)}` +
                          (n > 1 ? ` (${n} veces)` : "") };
      }
      return { clase: "bien", texto: "Aprovisionada", detalle: this.hace(p.aprovisionado_en) };
    },

    // La OTA, en palabras. Junta tres fuentes: lo que se pidió (la
    // tabla), el trabajo (IoT Jobs) y lo que la placa dice que lleva
    // (su shadow). Solo cuando las tres cuadran está actualizada.
    estadoOta(p) {
      const quiere = p.firmware_deseado;
      if (!quiere) return { clase: "nada", texto: "—", detalle: "" };
      const t = p.ota;
      const motivo = (d) => d && (d.motivo || d.detalle || d.paso || d.resultado) || "";
      // Un trabajo de otra versión, o anterior a la última petición, no
      // es el de ahora: todavía no se ha creado el nuevo.
      if (!t || t.version !== quiere ||
          (p.ota_pedida_en && Date.parse(t.en_cola) < Date.parse(p.ota_pedida_en) - 2000)) {
        return { clase: "espera", texto: `Pedida ${quiere}`,
                 detalle: "esperando a que la Lambda cree el trabajo" };
      }
      switch (t.estado) {
        case "QUEUED":
          return { clase: "espera", texto: "En cola",
                   detalle: "la placa aún no lo ha recogido (¿está encendida?)" };
        case "IN_PROGRESS":
          return { clase: "curso", texto: "En curso", detalle: motivo(t.detalles) || "descargando" };
        case "SUCCEEDED":
          return p.lleva === quiere
            ? { clase: "bien", texto: `Actualizada a ${quiere}`, detalle: this.hace(t.actualizado) }
            : { clase: "bien", texto: "Hecha", detalle: `la placa confirmó; su shadow aún dice ${p.lleva || "—"}` };
        case "FAILED":
          return { clase: "mal", texto: "Falló", detalle: motivo(t.detalles) || "sin motivo" };
        case "TIMED_OUT":
          return { clase: "mal", texto: "Sin respuesta",
                   detalle: "empezó y dejó de contestar 10 minutos" };
        default:
          return { clase: "mal", texto: t.estado, detalle: motivo(t.detalles) };
      }
    },

    async registrar(mac) {
      this.ocupado = { ...this.ocupado, alta: true };
      this.mensajes = { ...this.mensajes, alta: null };
      try {
        const r = await fetch("/api/flota/alta", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ mac, nota: mac === this.altaMac ? this.altaNota : "" }),
        });
        const d = await r.json();
        if (!r.ok) throw new Error(d.error);
        this.mensajes = { ...this.mensajes, alta: { ok: true,
          texto: `${this.formatoMac(d.mac)} registrada. Ya puede aprovisionarse, una sola vez.` } };
        if (mac === this.altaMac) { this.altaMac = ""; this.altaNota = ""; }
        this.pedirFlota(true);
      } catch (e) {
        this.mensajes = { ...this.mensajes, alta: { ok: false, texto: e.message } };
      } finally {
        this.ocupado = { ...this.ocupado, alta: false };
      }
    },

    // El archivo NO va en data(): un File no se puede volver reactivo,
    // ni hace falta. Se guarda aparte, por MAC.
    elegir(mac, ev) {
      this._archivos = this._archivos || {};
      this._archivos[mac] = ev.target.files[0] || null;
      this.mensajes = { ...this.mensajes, [mac]: null };
    },

    async actualizar(p) {
      const archivo = (this._archivos || {})[p.mac];
      const version = (this.versiones[p.mac] || "").trim();
      const decir = (ok, texto) => { this.mensajes = { ...this.mensajes, [p.mac]: { ok, texto } }; };
      if (!archivo) return decir(false, "Elige primero el .bin.");
      if (!version) return decir(false, "Escribe qué versión es, por ejemplo 1.1.0.");

      this.ocupado = { ...this.ocupado, [p.mac]: true };
      decir(true, `Subiendo ${archivo.name}…`);
      try {
        // El .bin va tal cual en el cuerpo; la MAC y la versión, en la
        // dirección. El servidor comprueba que sea una imagen de ESP32
        // antes de subirlo.
        const r = await fetch(`/api/flota/ota?mac=${encodeURIComponent(p.mac)}` +
                              `&version=${encodeURIComponent(version)}`, {
          method: "POST",
          headers: { "Content-Type": "application/octet-stream" },
          body: await archivo.arrayBuffer(),
        });
        const d = await r.json();
        if (!r.ok) throw new Error(d.error);
        decir(true, `Subido (${Math.round(d.bytes / 1024)} KB). Ahora mira la columna OTA.`);
        this.pedirFlota(true);
      } catch (e) {
        decir(false, e.message);
      } finally {
        this.ocupado = { ...this.ocupado, [p.mac]: false };
      }
    },

    async pedirCuenta() {
      try {
        this.cuenta = await (await fetch("/api/cuenta")).json();
      } catch (e) { /* la pestaña se queda vacía, no se cae la página */ }
    },

    // Copiar al portapapeles tiene tres caminos y hacen falta los tres.
    //
    // navigator.clipboard es el bueno, pero solo existe en un contexto
    // seguro y además el navegador puede negarlo sin avisar: probado
    // aquí, falla incluso con un clic de verdad. Si falla, queda el
    // execCommand de toda la vida, que está obsoleto pero funciona en
    // todas partes. Y si tampoco, se le selecciona el texto al alumno y
    // se le dice que pulse Ctrl+C, que es lo que iba a hacer de todos
    // modos.
    //
    // Un botón que no hace nada y no lo dice es peor que no tener
    // botón: el alumno se queda esperando y pega otra cosa.
    async copiar(texto, id, ev) {
      try {
        await navigator.clipboard.writeText(texto);
        return this._acuse("copiado", id);
      } catch (e) { /* seguimos por el camino de abajo */ }

      try {
        const t = document.createElement("textarea");
        t.value = texto;
        t.setAttribute("readonly", "");
        t.style.position = "fixed";
        t.style.opacity = "0";
        document.body.appendChild(t);
        t.select();
        const fue = document.execCommand("copy");
        document.body.removeChild(t);
        if (fue) return this._acuse("copiado", id);
      } catch (e) { /* y seguimos */ }

      const code = ev && ev.currentTarget.parentElement.querySelector("code");
      if (code) {
        const r = document.createRange();
        r.selectNodeContents(code);
        const sel = window.getSelection();
        sel.removeAllRanges();
        sel.addRange(r);
      }
      this._acuse("manual", id);
    },

    _acuse(modo, id) {
      this.copiado = { id, modo };
      setTimeout(() => {
        if (this.copiado && this.copiado.id === id) this.copiado = null;
      }, modo === "manual" ? 4000 : 1600);
    },

    // El texto del botón, que es el único acuse que recibe el alumno.
    textoCopiar(id) {
      if (!this.copiado || this.copiado.id !== id) return "copiar";
      return this.copiado.modo === "copiado" ? "✓ copiado" : "pulsa Ctrl+C";
    },

    nodoPorId(id) {
      return this.nodos.find((n) => n.id === id) || null;
    },

    // En el modo de dependencias el clic quita la caja en vez de abrir
    // su ficha: en un proyector, pasar el ratón no se ve.
    clicNodo(n) {
      if (this.modo === "dependencias") {
        this.roto = this.roto === n.id ? null : n.id;
        return;
      }
      this.abrir(n);
    },

    // Una flecha muere si toca la caja que quitamos, o si sale de algo
    // que ha dejado de funcionar.
    aristaMuerta(a) {
      if (!this.roto) return false;
      if (a.de === this.roto || a.a === this.roto) return true;
      const e = this.efectos[a.de];
      return !!(e && e.grave);
    },

    async abrir(n) {
      this.detalle = n;
      this.pestanaDetalle = "Qué es";
      this.yaml = [];
      // El detalle sale DEBAJO del dibujo, así que en una pantalla de
      // portátil puede quedar fuera de la vista y parece que el clic no
      // hizo nada. Lo traemos a la pantalla en cuanto existe.
      this.$nextTick(() => {
        const p = this.$refs.panelDetalle;
        if (p) p.scrollIntoView({ behavior: "smooth", block: "start" });
      });
      const r = await (await fetch("/api/yaml?nodo=" + encodeURIComponent(n.id))).json();
      this.yaml = r.bloques || [];
    },

    // Resaltado mínimo del YAML. No es un analizador: pinta lo justo
    // para leerlo de un vistazo en un proyector.
    pintar(texto) {
      const esc = (t) => t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
      return texto.split("\n").map((l) => {
        const e = esc(l);
        if (/^\s*#/.test(e)) return `<span class="c">${e}</span>`;
        return e
          .replace(/(![A-Za-z]+)/g, '<span class="f">$1</span>')
          .replace(/^(\s*)([A-Za-z0-9_-]+):/, '$1<span class="k">$2</span>:');
      }).join("\n");
    },

    async pedirDatos() {
      this.pidiendo = true;
      try {
        const p = new URLSearchParams({
          accion: this.consulta.accion,
          n: this.consulta.n,
          umbral: this.consulta.umbral,
        });
        this.respuesta = await (await fetch("/api/datos?" + p)).json();
        this.cursor = null;
      } catch (e) {
        this.respuesta = { error: String(e), filas: [] };
      } finally {
        this.pidiendo = false;
      }
    },

    condicion(campo) {
      return this.condicionesFiltro.find((c) => c.campo === campo) || null;
    },

    // ¿Esta fila pasa el WHERE de la regla de alarmas? Todas las condiciones
    // a la vez (AND), con el mismo > o >= que tiene la SQL.
    cumple(f) {
      const cs = this.condicionesFiltro;
      return cs.length > 0 && cs.every((c) => {
        const v = Number(f[c.campo]);
        return !isNaN(v) && (c.op === ">=" ? v >= c.valor : v > c.valor);
      });
    },

    // El cursor es compartido: moverlo en un gráfico marca la misma fila en
    // los dos. Apunta a la fila más cercana en x, así que no hace falta
    // acertarle al punto: toda la columna es la zona de hover.
    mover(ev, serie) {
      const g = this.grafico;
      if (!g) return;
      const r = ev.currentTarget.getBoundingClientRect();
      this.cursorEn = serie;
      this.cursor = g.fila(((ev.clientX - r.left) / r.width) * g.ancho);
    },

    // Con el teclado: al entrar con Tab se muestra la última lectura.
    enfocar(serie) {
      this.cursorEn = serie;
      if (this.cursor === null && this.filas.length) this.cursor = this.filas.length - 1;
    },

    salir() {
      this.cursor = null;
    },

    // Con el teclado, flechas izquierda y derecha: lo mismo que con el ratón.
    pasar(d) {
      const n = this.filas.length;
      if (!n) return;
      const i = this.cursor === null ? n - 1 : this.cursor;
      this.cursor = Math.max(0, Math.min(n - 1, i + d));
    },

    hora(iso) {
      const d = new Date(iso);
      return isNaN(d) ? iso : d.toLocaleTimeString();
    },
  },
}).mount("#app");
