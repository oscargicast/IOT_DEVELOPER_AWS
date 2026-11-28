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
        { id: "cuenta", titulo: "Cuenta" },
      ],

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
    };
  },

  computed: {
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

    grafico() {
      return curva(this.filas);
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
      const g = this.grafico;
      if (!g || !this.resumen) return null;
      const u = Number(this.resumen.umbral);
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
      } catch (e) {
        this.respuesta = { error: String(e), filas: [] };
      } finally {
        this.pidiendo = false;
      }
    },

    hora(iso) {
      const d = new Date(iso);
      return isNaN(d) ? iso : d.toLocaleTimeString();
    },
  },
}).mount("#app");
