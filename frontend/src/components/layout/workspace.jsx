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
  Network,
  Boxes,
  ScanLine,
  SquareTerminal,
  MessagesSquare,
  FileText,
  ListChecks,
  House,
  UserRound,
  Settings,
} from "lucide-react";
import { usePathname } from "next/navigation";
import { AccountControl, PrivateContent } from "@/features/auth/session";
import Link from "next/link";
import { Button } from "@/components/ui/button";
import { Modal } from "@/components/ui/modal";
import { useWorkspace } from "@/stores/workspace";
import { ThemeToggle } from "./theme";
import { Brand } from "./brand";
/** @type {Array<[string, import("lucide-react").LucideIcon, string]>} */
const pages = [
  ["Dashboard", LayoutDashboard, "/dashboard"],
  ["Projects", FolderKanban, "/projects"],
  ["Profile", UserRound, "/profile"],
  ["Settings", Settings, "/account"],
];
/** @type {Array<[string, import("lucide-react").LucideIcon]>} */
const modules = [
  ["Models", Boxes],
  ["Jobs", ListChecks],
];
function Navigation({ compact = false, onNavigate = undefined }) {
  const path = usePathname();
  const dataset = path.match(
    /^\/projects\/[a-f0-9-]{36}\/datasets\/[a-f0-9-]{36}/,
  )?.[0];
  const project = path.match(/^\/projects\/([a-f0-9-]{36})(?:\/|$)/)?.[1];
  return (
    <nav
      aria-label="Workspace"
      className="flex flex-col gap-1 text-sm font-medium"
    >
      {[
        ...pages,
        ...(project
          ? /** @type {typeof pages} */ ([
              ["Reports", FileText, "/projects/" + project + "/reports"],
            ])
          : []),
      ].map(([label, Icon, href]) => {
        const active =
          (path === href || path.startsWith(href + "/")) &&
          !path.includes("/datasets") &&
          !(label === "Projects" && path.endsWith("/reports"));
        return (
          <Link
            key={href}
            aria-current={active ? "page" : undefined}
            onClick={onNavigate}
            href={href}
            aria-label={label}
            title={label}
            className={
              "flex gap-3 rounded-lg items-center px-3 h-11 " +
              (active
                ? "text-accent bg-blue-500/10"
                : "text-subtle hover:bg-muted")
            }
          >
            <Icon size={19} />
            {!compact && label}
          </Link>
        );
      })}
      {project && (
        <Link
          onClick={onNavigate}
          aria-current={
            path.includes("/datasets") &&
            !path.endsWith("/explore") &&
            !path.endsWith("/train") &&
            !path.endsWith("/deep") &&
            !path.endsWith("/evaluate") &&
            !path.endsWith("/predict") &&
            !path.endsWith("/sql") &&
            !path.endsWith("/assistant")
              ? "page"
              : undefined
          }
          className={
            "flex gap-3 rounded-lg items-center px-3 h-11 " +
            (path.includes("/datasets") &&
            !path.endsWith("/explore") &&
            !path.endsWith("/train") &&
            !path.endsWith("/deep") &&
            !path.endsWith("/evaluate") &&
            !path.endsWith("/predict") &&
            !path.endsWith("/sql") &&
            !path.endsWith("/assistant")
              ? "text-accent bg-blue-500/10"
              : "text-subtle hover:bg-muted")
          }
          href={"/projects/" + project + "/datasets"}
          aria-label="Dataset Hub"
        >
          <Database size={19} />
          {!compact && "Dataset Hub"}
        </Link>
      )}
      {dataset && (
        <Link
          onClick={onNavigate}
          href={dataset + "/explore"}
          aria-label="Exploration"
          aria-current={path.endsWith("/explore") ? "page" : undefined}
          className={
            "flex gap-3 rounded-lg items-center px-3 h-11 " +
            (path.endsWith("/explore")
              ? "text-accent bg-blue-500/10"
              : "text-subtle hover:bg-muted")
          }
        >
          <ChartColumn size={19} />
          {!compact && "Exploration"}
        </Link>
      )}
      {dataset && (
        <Link
          onClick={onNavigate}
          href={dataset + "/train"}
          aria-label="AutoML"
          aria-current={path.endsWith("/train") ? "page" : undefined}
          className={
            "flex gap-3 rounded-lg items-center px-3 h-11 " +
            (path.endsWith("/train")
              ? "text-accent bg-blue-500/10"
              : "text-subtle hover:bg-muted")
          }
        >
          <BrainCircuit size={19} />
          {!compact && "AutoML"}
        </Link>
      )}
      {dataset && (
        <Link
          onClick={onNavigate}
          href={dataset + "/deep"}
          aria-label="Deep Learning"
          aria-current={path.endsWith("/deep") ? "page" : undefined}
          className={
            "flex gap-3 rounded-lg items-center px-3 h-11 " +
            (path.endsWith("/deep")
              ? "text-accent bg-blue-500/10"
              : "text-subtle hover:bg-muted")
          }
        >
          <Network size={19} />
          {!compact && "Deep Learning"}
        </Link>
      )}
      {dataset && (
        <Link
          onClick={onNavigate}
          href={dataset + "/evaluate"}
          aria-label="Evaluation"
          aria-current={path.endsWith("/evaluate") ? "page" : undefined}
          className={
            "flex gap-3 rounded-lg items-center px-3 h-11 " +
            (path.endsWith("/evaluate")
              ? "text-accent bg-blue-500/10"
              : "text-subtle hover:bg-muted")
          }
        >
          <Boxes size={19} />
          {!compact && "Evaluation"}
        </Link>
      )}
      {dataset && (
        <Link
          onClick={onNavigate}
          href={dataset + "/predict"}
          aria-label="Predictions"
          aria-current={path.endsWith("/predict") ? "page" : undefined}
          className={
            "flex gap-3 rounded-lg items-center px-3 h-11 " +
            (path.endsWith("/predict")
              ? "text-accent bg-blue-500/10"
              : "text-subtle hover:bg-muted")
          }
        >
          <ScanLine size={19} />
          {!compact && "Predictions"}
        </Link>
      )}
      {dataset && (
        <Link
          onClick={onNavigate}
          href={dataset + "/sql"}
          aria-label="SQL Playground"
          aria-current={path.endsWith("/sql") ? "page" : undefined}
          className={
            "flex gap-3 rounded-lg items-center px-3 h-11 " +
            (path.endsWith("/sql")
              ? "text-accent bg-blue-500/10"
              : "text-subtle hover:bg-muted")
          }
        >
          <SquareTerminal size={19} />
          {!compact && "SQL Playground"}
        </Link>
      )}
      {dataset && (
        <Link
          onClick={onNavigate}
          href={dataset + "/assistant"}
          aria-label="AI assistant"
          aria-current={path.endsWith("/assistant") ? "page" : undefined}
          className={
            "flex gap-3 rounded-lg items-center px-3 h-11 " +
            (path.endsWith("/assistant")
              ? "text-accent bg-blue-500/10"
              : "text-subtle hover:bg-muted")
          }
        >
          <MessagesSquare size={19} />
          {!compact && "AI assistant"}
        </Link>
      )}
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
export function Workspace({ children }) {
  const path = usePathname();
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
          <span className="hidden sm:block font-medium text-sm text-subtle">
            Workspace
          </span>
          <span className="hidden sm:block text-subtle">/</span>
          <span className="font-semibold text-sm">
            {path.includes("/datasets")
              ? path.endsWith("/deep")
                ? "Deep Learning"
                : path.endsWith("/assistant")
                  ? "AI assistant"
                  : path.endsWith("/sql")
                    ? "SQL Playground"
                    : path.endsWith("/predict")
                      ? "Predictions"
                      : path.endsWith("/evaluate")
                        ? "Evaluation"
                        : path.endsWith("/train")
                          ? "AutoML"
                          : path.endsWith("/explore")
                            ? "Exploration"
                            : "Dataset Hub"
              : path.endsWith("/reports")
                ? "Reports"
                : pages.find(([, , href]) => path.startsWith(href))?.[0]}
          </span>
          <div className="ml-auto flex items-center gap-2">
            <ThemeToggle />
            <AccountControl />
          </div>
        </header>
        <main className="max-w-[1200px] mx-auto p-5 md:p-10 lg:p-12">
          <PrivateContent>{children}</PrivateContent>
        </main>
      </div>
    </div>
  );
}
