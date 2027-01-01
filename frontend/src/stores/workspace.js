import { create } from "zustand";
export const useWorkspace = create((set) => ({
  collapsed: false,
  toggle: () => set((state) => ({ collapsed: !state.collapsed })),
  interval: 30,
  setIntervalSeconds: (interval) => set({ interval }),
}));
