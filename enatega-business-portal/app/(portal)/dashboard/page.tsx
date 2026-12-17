export default function DashboardPage() {
  return (
    <section>
      <h2>Resumen</h2>
      <div className="grid">
        <article className="card"><h3>Productos</h3><p className="muted">Crea y administra el catálogo.</p></article>
        <article className="card"><h3>Pedidos</h3><p className="muted">Actualiza estados y asigna repartidores.</p></article>
        <article className="card"><h3>Configuración</h3><p className="muted">Define tarifas y área de entrega.</p></article>
      </div>
    </section>
  );
}
