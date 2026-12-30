"use client";
import { useState } from "react";
import {
  LayoutDashboard,
  PanelLeft,
  Menu,
  FolderKanban,
  Database,
  ChartColumn,
  BrainCircuit,
  Boxes,
  MessagesSquare,
  FileText,
  ListChecks,
  House,
} from "lucide-react";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/modal";
import { useWorkspace } from "@/stores/workspace";
import { ThemeToggle } from "./theme";
import { Brand } from "./brand";

const modules = [
  ["Projects", FolderKanban],
  ["Datasets", Database],
  ["Exploration", ChartColumn],
  ["Training", BrainCircuit],
  ["Models", Boxes],
  ["AI assistant", MessagesSquare],
  ["Reports", FileText],
  ["Jobs", ListChecks],
] as const;
function Navigation({
  compact = false,
  onNavigate,
}: {
  compact?: boolean;
  onNavigate?: () => void;
}) {
  return (
    <nav
      aria-label="Workspace"
      className="flex flex-col gap-1 text-sm font-medium"
    >
      <Link
        aria-current="page"
        onClick={onNavigate}
        href="/dashboard"
        aria-label="Dashboard"
        className="flex gap-3 rounded-lg items-center text-accent bg-blue-500/10 px-3 h-11"
      >
        <LayoutDashboard size={19} />
        {!compact && "Dashboard"}
      </Link>
      {compact ? (
        <hr className="my-4" />
      ) : (
        <span className="text-subtle text-[11px] font-semibold uppercase tracking-widest px-3 mt-7 mb-2">
          Coming soon
        </span>
      )}
      {modules.map(([label, Icon]) => (
        <button
          key={label}
          disabled
          title={label + " · Coming soon"}
          aria-label={label + " coming soon"}
          className="flex gap-3 items-center text-subtle px-3 h-11"
        >
          <Icon size={19} />
          {!compact && label}
        </button>
      ))}
      <Link
        className="flex gap-3 items-center border-t text-subtle hover:text-accent px-3 mt-5 pt-5"
        aria-label="Back to home"
        href="/"
      >
        <House size={19} />
        {!compact && "Back to home"}
      </Link>
    </nav>
  );
}
export function Workspace({ children }: { children: React.ReactNode }) {
  const { collapsed, toggle } = useWorkspace();
  const [drawerOpen, setDrawerOpen] = useState(false);
  return (
    <div className="flex min-h-screen bg-muted/60">
      <aside
        className={
          "hidden lg:block bg-card border-r shrink-0 p-4 " +
          (collapsed ? "w-[77px]" : "w-64")
        }
      >
        <div className={"h-16 mb-4 pt-1 " + (collapsed ? "pl-1" : "pl-2")}>
          <Brand compact={collapsed} />
        </div>
        <Navigation compact={collapsed} />
      </aside>
      <div className="flex-1 min-w-0">
        <header className="flex bg-card items-center gap-3 h-[72px] px-4 md:px-8 border-b">
          <Button
            className="hidden lg:inline-flex"
            size="icon"
            variant="ghost"
            aria-expanded={!collapsed}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            onClick={toggle}
          >
            <PanelLeft />
          </Button>
          <Modal
            drawer
            open={drawerOpen}
            onOpenChange={setDrawerOpen}
            title="DataMind AI"
            description="Workspace navigation"
            trigger={
              <Button
                size="icon"
                variant="ghost"
                className="lg:hidden"
                aria-label="Open navigation"
              >
                <Menu />
              </Button>
            }
          >
            <Navigation onNavigate={() => setDrawerOpen(false)} />
          </Modal>
          <span className="font-medium text-sm text-subtle">Workspace</span>
          <span className="text-subtle">/</span>
          <span className="font-semibold text-sm">Dashboard</span>
          <div className="ml-auto">
            <ThemeToggle />
          </div>
        </header>
        <main className="max-w-[1200px] mx-auto p-5 md:p-10 lg:p-12">
          {children}
        </main>
      </div>
    </div>
  );
}
