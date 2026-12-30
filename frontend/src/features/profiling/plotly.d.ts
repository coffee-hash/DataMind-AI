declare module "plotly.js-dist-min" {
  export function newPlot(
    root: HTMLElement,
    traces: object[],
    layout: object,
    options: object,
  ): Promise<void>;
  export function downloadImage(
    root: HTMLElement,
    options: object,
  ): Promise<string>;
  export function purge(root: HTMLElement): void;
  export const Plots: { resize(root: HTMLElement): Promise<void> };
}
