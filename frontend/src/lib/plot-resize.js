// Coalesce resize notifications and cancel pending work when a plot is purged.
export function observePlot(container, node, plots) {
  let frame;
  const observer = new ResizeObserver(() => {
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(() => {
      if (node.isConnected && node.clientWidth) {
        // Plotly versions may return either void or a promise.
        void Promise.resolve(plots.resize(node)).catch(() => {});
      }
    });
  });
  observer.observe(container);
  return () => {
    observer.disconnect();
    cancelAnimationFrame(frame);
  };
}
