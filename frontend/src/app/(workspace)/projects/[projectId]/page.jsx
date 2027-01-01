import { ProjectDetails } from "@/features/projects/projects";
export default async function Page({ params }) {
  return <ProjectDetails id={(await params).projectId} />;
}
