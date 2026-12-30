import { create } from "zustand";
type Workspace = {
  collapsed: boolean;
  toggle: () => void;
  interval: number;
  setIntervalSeconds: (seconds: number) => void;
};
export const useWorkspace = create<Workspace>((set) => ({
  collapsed: false,
  toggle: () => set((state) => ({ collapsed: !state.collapsed })),
  interval: 30,
  setIntervalSeconds: (interval) => set({ interval }),
}));
