import { ProjectDetails } from "@/features/projects/projects";
export default async function Page({
  params,
}: {
  params: Promise<{ projectId: string }>;
}) {
  return <ProjectDetails id={(await params).projectId} />;
}
