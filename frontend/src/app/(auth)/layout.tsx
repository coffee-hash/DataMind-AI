import { Brand } from "@/components/layout/brand";
import { ThemeToggle } from "@/components/layout/theme";
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen flex flex-col hero">
      <header className="wrap flex justify-between h-[76px] items-center">
        <Brand />
        <ThemeToggle />
      </header>
      <main className="relative flex-1 flex justify-center items-center px-5 pt-5 pb-20">
        <div className="dots absolute inset-0 pointer-events-none" />
        <div className="relative flex justify-center w-full">{children}</div>
      </main>
    </div>
  );
}
