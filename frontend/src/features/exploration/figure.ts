import { type Plot, type Series, grouped, title } from "./schema";

const palette = [
  "#4169ed",
  "#0da995",
  "#ed913c",
  "#9e6ae8",
  "#d84e78",
  "#2195bf",
  "#bf843c",
  "#6e8b4a",
  "#7943be",
  "#b34553",
  "#328779",
  "#8570cd",
];
const safe = (s: string) =>
  s.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;");
const axis = (v: (string | number)[]) =>
  v.map((s) => (typeof s === "string" ? safe(s) : s));
function pairs(series: Series[], axes: object) {
  const n = series.length;
  const layout: Record<string, unknown> = {};
  const traces: object[] = [];
  series.forEach((row, i) =>
    series.forEach((column, j) => {
      const suffix = i * n + j === 0 ? "" : String(i * n + j + 1);
      const x = "x" + suffix,
        y = "y" + suffix;
      layout["xaxis" + suffix] = {
        ...axes,
        domain: [j / n, (j + 0.92) / n],
        anchor: y,
        showticklabels: i === n - 1,
        nticks: 3,
        title: {
          text: i === n - 1 ? safe(column.name!) : "",
          font: { size: 10 },
        },
      };
      layout["yaxis" + suffix] = {
        ...axes,
        domain: [(n - i - 1) / n, (n - i - 0.08) / n],
        anchor: x,
        showticklabels: j === 0,
        nticks: 3,
        title: { text: j === 0 ? safe(row.name!) : "", font: { size: 10 } },
      };
      traces.push({
        xaxis: x,
        yaxis: y,
        x: column.x,
        ...(i === j
          ? { type: "histogram", nbinsx: 12, marker: { color: palette[1] } }
          : {
              type: "scatter",
              mode: "markers",
              y: row.x,
              marker: { size: 4, color: palette[0], opacity: 0.55 },
            }),
        showlegend: false,
      });
    }),
  );
  return { traces, layout };
}

export function figure(plot: Plot, ink: string, grid: string, paper: string) {
  const { config: c, series } = plot;
  const axes = {
    gridcolor: grid,
    zerolinecolor: grid,
    automargin: true,
    nticks: 6,
  };
  const single = ["violin", "box"].includes(c.kind);
  const yLabel = grouped.includes(c.kind)
    ? c.aggregation === "count"
      ? "Rows"
      : c.aggregation + " · " + c.y
    : single
      ? c.x
      : c.kind === "histogram"
        ? "Count"
        : c.y;
  const layout: Record<string, unknown> = {
    paper_bgcolor: paper,
    plot_bgcolor: paper,
    colorway: palette,
    font: { color: ink, family: "Inter Variable, sans-serif", size: 11 },
    margin: { l: 50, r: 20, t: 36, b: 52 },
    showlegend: !!c.color || c.kind === "pie",
    legend: { orientation: "h", y: -0.28 },
    hovermode: "closest",
    barmode: c.color ? "group" : "relative",
    bargap: c.kind === "histogram" ? 0.06 : 0.24,
    xaxis: {
      ...axes,
      title: { text: safe((single ? c.color : c.x) ?? "") },
      ...(c.kind === "bar" ? { type: "category" } : {}),
    },
    yaxis: { ...axes, title: { text: safe(yLabel ?? "") } },
  };
  if (c.kind === "pair") {
    const matrix = pairs(series, axes);
    return { layout: { ...layout, ...matrix.layout }, traces: matrix.traces };
  }
  const maxSize = Math.max(1, ...series.flatMap((s) => s.sizes ?? []));
  const traces = series.map((s, i) => {
    const name = safe(s.name || c.x || title(c)),
      x = axis(s.x),
      y = s.y;
    const base = { name, marker: { color: palette[i] } };
    switch (c.kind) {
      case "pair":
        throw new Error("Unexpected pair plot");
      case "histogram":
        return {
          ...base,
          type: "bar",
          x,
          y,
          customdata: s.ranges,
          hovertemplate:
            "%{customdata}<br>%{y} rows<extra>%{fullData.name}</extra>",
        };
      case "bar":
        return {
          ...base,
          type: "bar",
          x,
          y,
          customdata: s.counts,
          hovertemplate:
            "%{x} · %{y}<br>n = %{customdata}<extra>%{fullData.name}</extra>",
        };
      case "line":
      case "area":
        return {
          ...base,
          type: "scatter",
          x,
          y,
          mode: "lines+markers",
          fill: c.kind === "area" ? "tozeroy" : "none",
          line: { color: palette[i], width: 2.5 },
        };
      case "bubble":
      case "scatter":
        return {
          ...base,
          type: "scatter",
          mode: "markers",
          x,
          y,
          marker: {
            color: palette[i],
            opacity: 0.73,
            size: s.sizes ?? 7,
            ...(s.sizes
              ? {
                  sizemode: "area",
                  sizeref: (2 * maxSize) / (42 * 42),
                  sizemin: 2,
                }
              : {}),
          },
          ...(s.sizes
            ? {
                customdata: s.sizes,
                hovertemplate:
                  "%{x}, %{y}<br>Size %{customdata}<extra>%{fullData.name}</extra>",
              }
            : {}),
        };
      case "box":
      case "violin":
        return {
          ...base,
          type: c.kind,
          y: x,
          box: { visible: true },
          meanline: { visible: true },
          points: "outliers",
        };
      case "pie":
        return {
          type: "pie",
          labels: x,
          values: y,
          hole: 0.28,
          sort: false,
          textinfo: "percent",
          marker: { colors: palette },
        };
      case "missing":
      case "heatmap": {
        const gaps = c.kind === "missing";
        layout.yaxis = {
          ...axes,
          type: "category",
          autorange: "reversed",
          title: { text: gaps ? "Source row" : "" },
        };
        layout.xaxis = { ...axes, type: "category" };
        return {
          type: "heatmap",
          x,
          y: axis(y!),
          z: s.z,
          customdata: s.counts,
          zmin: gaps ? 0 : -1,
          zmax: 1,
          colorscale: gaps
            ? [
                [0, grid],
                [1, "#ef8c38"],
              ]
            : [
                [0, "#e36762"],
                [0.5, paper],
                [1, "#4269f1"],
              ],
          colorbar: gaps
            ? {
                tickvals: [0, 1],
                ticktext: ["Present", "Missing"],
                thickness: 10,
              }
            : { thickness: 10 },
          hoverongaps: false,
          hovertemplate: gaps
            ? "%{x} · row %{y}<br>Missing = %{z}<extra></extra>"
            : "%{x} × %{y}<br>" +
              c.method +
              " = %{z:.4f}<br>n = %{customdata}<extra></extra>",
        };
      }
    }
  });
  return { layout, traces };
}
