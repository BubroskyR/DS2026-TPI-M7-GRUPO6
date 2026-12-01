// Anterior y Siguiente para las listas de M7, que vienen por páginas
// (page desde 0 y total_paginas, esquema Pagina del contrato).
export default function Paginas({ pagina, totalPaginas, alCambiar, cargando }) {
  if (totalPaginas <= 1) return null;
  return (
    <nav className="paginas" aria-label="Páginas">
      <button type="button" className="boton secundario" onClick={() => alCambiar(pagina - 1)} disabled={pagina === 0 || cargando}>
        Anterior
      </button>
      <span>
        Página {pagina + 1} de {totalPaginas}
      </span>
      <button
        type="button"
        className="boton secundario"
        onClick={() => alCambiar(pagina + 1)}
        disabled={pagina + 1 >= totalPaginas || cargando}
      >
        Siguiente
      </button>
    </nav>
  );
}
