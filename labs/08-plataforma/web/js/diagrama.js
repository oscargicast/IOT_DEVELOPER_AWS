// Geometría: lo único de esta herramienta que tiene algo de matemática.

// El camino de una flecha entre dos cajas.
//
// Hacia adelante (de izquierda a derecha) va en codo: sale por el lado
// derecho, se desplaza hasta la mitad, sube o baja, y entra por el lado
// izquierdo. Hacia atrás —la API, que está abajo y lee de los almacenes,
// que están arriba— sube por un pasillo libre a la derecha y entra por
// el lado derecho del destino.
// «via» lo dice el modelo, no se adivina aquí. Las dos flechas de la
// API van al pasillo aunque sus cajas de destino estén a la derecha:
// si fueran en codo como las demás, sus etiquetas caerían en el mismo
// hueco que la de CloudWatch y se amontonarían las tres.
//
// La franja de la flota necesita tres formas más, porque ahí no todo va
// de izquierda a derecha por la misma fila:
//
//   codo-abajo  sale por la derecha, avanza por encima de la fila de
//               abajo y entra por ARRIBA del destino (portero → tabla)
//   izquierda   recta hacia atrás por la misma fila, por un hueco que
//               está libre (tabla → OTA → Jobs)
//   subir       sale por arriba, cruza por el hueco entre dos filas y
//               entra por DEBAJO del destino (plataforma → tabla)
export function ruta(a, b, i = 0, pasillo = 1045, via = null) {
  const ax = a.x + a.w, ay = a.y + a.h / 2;
  const by = b.y + b.h / 2;
  const acx = a.x + a.w / 2, bcx = b.x + b.w / 2;

  if (via === "codo-abajo") return `M${ax} ${ay} H${bcx} V${b.y}`;
  if (via === "izquierda") return `M${a.x} ${ay} H${b.x + b.w}`;
  if (via === "subir") {
    const carril = a.y - 12;
    return `M${acx} ${a.y} V${carril} H${bcx} V${b.y + b.h}`;
  }

  if (via !== "pasillo" && b.x >= ax) {
    if (Math.abs(ay - by) < 2) return `M${ax} ${ay} H${b.x}`;
    // El desplazamiento por índice evita que dos flechas que salen de
    // la misma caja se pisen en el tramo vertical.
    const m = ax + (b.x - ax) / 2 + (i % 3) * 9;
    return `M${ax} ${ay} H${m} V${by} H${b.x}`;
  }

  const p = pasillo + (i % 3) * 14;
  return `M${ax} ${ay} H${p} V${by} H${b.x + b.w}`;
}

// Punto medio del camino, para colgar ahí la etiqueta.
export function medio(a, b, pasillo = 1045, via = null) {
  const ax = a.x + a.w, ay = a.y + a.h / 2;
  const by = b.y + b.h / 2;
  const acx = a.x + a.w / 2, bcx = b.x + b.w / 2;
  // En las tres de la flota la etiqueta va sobre el tramo horizontal,
  // que es el que cae en espacio libre.
  if (via === "codo-abajo") return { x: (ax + bcx) / 2, y: ay - 7 };
  if (via === "izquierda") return { x: (a.x + b.x + b.w) / 2, y: ay - 7 };
  if (via === "subir") return { x: (acx + bcx) / 2, y: a.y - 12 - 7 };
  if (via !== "pasillo" && b.x >= ax) return { x: ax + (b.x - ax) / 2, y: (ay + by) / 2 - 7 };
  return { x: pasillo, y: (ay + by) / 2 };
}

// Cuánto sitio hay de verdad para la etiqueta de esta flecha: el hueco
// entre las dos cajas, menos un margen para que el texto no bese el
// borde. Las flechas que van hacia atrás cuelgan del pasillo, y ahí el
// espacio libre no es un hueco entre columnas sino la banda vacía a la
// derecha del dibujo, que es más ancha.
// En el pasillo el límite no es un hueco entre columnas: es la banda
// vacía que queda entre CloudWatch, que acaba en 975, y SNS, que
// empieza en 1120. Son 145 px y la etiqueta se centra en 1045, así que
// 110 deja unos 17 px de aire a cada lado.
export function hueco(a, b, ancho = 1400, pasillo = 1045, via = null) {
  const acx = a.x + a.w / 2, bcx = b.x + b.w / 2;
  if (via === "codo-abajo") return Math.max(60, bcx - (a.x + a.w) - 12);
  if (via === "izquierda") return Math.max(60, a.x - (b.x + b.w) - 12);
  if (via === "subir") return Math.max(60, Math.abs(bcx - acx) - 12);
  if (via !== "pasillo" && b.x >= a.x + a.w) {
    return Math.max(60, b.x - (a.x + a.w) - 12);
  }
  return 110;
}

// Partir una etiqueta en las líneas que quepan en ese hueco.
//
// En el modo «qué pasa» las etiquetas son cortas (PutItem, SELECT *) y
// casi siempre salen de una pieza. En el modo «qué lo autoriza» son
// frases enteras —«Rol de la regla + política de recurso de la Lambda»—
// y de una pieza se meterían por debajo de media docena de cajas. Por
// eso se parten aquí y no se recortan: la frase completa ES el
// contenido de ese modo, y una frase cortada con puntos suspensivos no
// enseña nada.
//
// El ancho se calcula contando caracteres porque la fuente es
// monoespaciada: en una proporcional habría que medir de verdad con
// measureText, pero aquí cada letra ocupa lo mismo y la cuenta sale
// exacta.
export function partir(texto, anchoMax, anchoChar = 6.1) {
  const porLinea = Math.max(6, Math.floor(anchoMax / anchoChar));
  const lineas = [];
  let actual = "";
  for (const palabra of String(texto || "").split(/\s+/).filter(Boolean)) {
    if (!actual) {
      actual = palabra;
    } else if ((actual + " " + palabra).length <= porLinea) {
      actual += " " + palabra;
    } else {
      lineas.push(actual);
      actual = palabra;
    }
    // Una palabra sola más larga que la línea (una ARN, un nombre de
    // acción) se parte por donde toque: mejor cortada que desbordada.
    while (actual.length > porLinea) {
      lineas.push(actual.slice(0, porLinea));
      actual = actual.slice(porLinea);
    }
  }
  if (actual) lineas.push(actual);
  return lineas.length ? lineas : [""];
}

// Una línea en SVG con un campo (nivel, temp…) de las filas que han ido
// llegando. Sin librerías. La x es la posición de la FILA, no del punto: así
// dos curvas de las mismas filas quedan alineadas aunque a alguna fila le
// falte el campo. Si hay umbral, entra en la escala para que su línea se vea
// siempre, también cuando todo está por encima o por debajo.
export function curva(filas, campo = "nivel", umbral = null, ancho = 640, alto = 150) {
  const n = filas.length;
  const v = filas
    .map((f, i) => ({ i, y: f[campo] == null ? NaN : Number(f[campo]) }))
    .filter((p) => !isNaN(p.y));
  if (v.length < 2) return null;

  const ys = v.map((p) => p.y);
  if (umbral != null && !isNaN(umbral)) ys.push(umbral);
  let min = Math.min(...ys), max = Math.max(...ys);
  if (max - min < 1) max = min + 1;

  const m = 12;
  const paso = (ancho - 2 * m) / (n - 1);
  const px = (i) => m + i * paso;
  const py = (y) => alto - m - ((y - min) * (alto - 2 * m)) / (max - min);
  // De una x del viewBox a la fila más cercana: el cursor apunta a una hora,
  // no a una línea de 2 px.
  const fila = (x) => Math.max(0, Math.min(n - 1, Math.round((x - m) / paso)));

  return {
    linea: v.map((p) => `${px(p.i).toFixed(1)},${py(p.y).toFixed(1)}`).join(" "),
    // Cada muestra, en coordenadas del viewBox. Se pintan en HTML encima del
    // SVG (el SVG se estira sin mantener proporción y un círculo saldría
    // ovalado).
    puntos: v.map((p) => ({ i: p.i, x: px(p.i), y: py(p.y) })),
    min, max, alto, ancho, enX: px, enY: py, fila,
    desde: filas[0].momento, hasta: filas[n - 1].momento,
  };
}

// DynamoDB devuelve ordenado; S3 no. Ordenar aquí no es un detalle de
// programación: es la diferencia entre las dos formas de guardar.
export function ordenar(filas) {
  return [...filas].sort((a, b) =>
    String(a.momento).localeCompare(String(b.momento)));
}

// La banda de color del borde superior de cada caja. Es un path y no un
// rect porque tiene que llevar las dos esquinas de arriba redondeadas
// igual que la caja (rx=12) y las dos de abajo en pico. Un rect con rx
// redondearía las cuatro.
export function banda(n, alto = 15, r = 12) {
  const { x, y, w } = n;
  return `M ${x} ${y + alto} L ${x} ${y + r}` +
         ` Q ${x} ${y} ${x + r} ${y}` +
         ` L ${x + w - r} ${y}` +
         ` Q ${x + w} ${y} ${x + w} ${y + r}` +
         ` L ${x + w} ${y + alto} Z`;
}
