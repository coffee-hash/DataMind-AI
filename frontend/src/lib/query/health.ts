import { useQuery } from "@tanstack/react-query";
import { z } from "zod";
import { apiGet } from "@/lib/api/client";
import { useWorkspace } from "@/stores/workspace";
const schemas = {
  "/health": z.object({
    status: z.literal("ok"),
    service: z.literal("datamind-api"),
  }),
  "/health/db": z.object({
    status: z.literal("ok"),
    database: z.literal("postgresql"),
  }),
};
export function useHealth(path: keyof typeof schemas) {
  const interval = useWorkspace((s) => s.interval);
  return useQuery({
    queryKey: ["health", path],
    queryFn: async ({ signal }) => {
      await apiGet<unknown>(path, schemas[path], signal);
      return true;
    },
    refetchInterval: interval * 1000,
    networkMode: "always",
  });
}
