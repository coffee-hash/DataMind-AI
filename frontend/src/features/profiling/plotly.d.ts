declare module "plotly.js-basic-dist-min" {
  export function newPlot(
    root: HTMLElement,
    traces: object[],
    layout: object,
    options: object,
  ): Promise<void>;
  export function purge(root: HTMLElement): void;
  export const Plots: { resize(root: HTMLElement): Promise<void> };
}
