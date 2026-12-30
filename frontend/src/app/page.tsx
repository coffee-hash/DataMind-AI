import Link from "next/link";
import {
  ArrowRight,
  ArrowDown,
  Sparkles,
  Database,
  ChartNoAxesCombined,
  BrainCircuit,
  MessagesSquare,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/primitives";
import { Brand } from "@/components/layout/brand";
import { ThemeToggle } from "@/components/layout/theme";
import { Illustration } from "@/components/illustration";

const features = [
  {
    Icon: Database,
    name: "Dataset Hub",
    available: true,
    description: "Upload, generate and preview datasets in a private project.",
    color: "text-blue-600 bg-blue-100",
  },
  {
    Icon: ChartNoAxesCombined,
    name: "Visual exploration",
    description: "Discover trends and correlations with interactive charts.",
    color: "text-violet-600 bg-violet-100",
  },
  {
    Icon: BrainCircuit,
    name: "Machine learning",
    description: "Train, compare and explain models without writing code.",
    color: "text-teal-700 bg-teal-100",
  },
  {
    Icon: MessagesSquare,
    name: "AI assistant",
    description:
      "Ask questions in plain language and trace answers to your data.",
    color: "text-orange-600 bg-orange-100",
  },
];

export default function Home() {
  return (
    <div id="overview">
      <header className="border-b">
        <div className="wrap flex items-center justify-between h-[76px]">
          <Brand />
          <nav
            aria-label="Main"
            className="hidden md:flex gap-9 text-sm font-medium text-subtle"
          >
            <a className="text-accent" href="#overview">
              Overview
            </a>
            <a className="hover:text-accent" href="#features">
              Features
            </a>
            <a className="hover:text-accent" href="#workflow">
              How it works
            </a>
          </nav>
          <div className="flex gap-2 sm:gap-5 items-center">
            <Link
              className="hidden lg:block text-sm font-medium hover:text-accent"
              href="/sign-in"
            >
              Sign in
            </Link>
            <ThemeToggle />
            <Button asChild className="max-sm:px-2.5 max-sm:text-xs">
              <Link href="/dashboard">
                Dashboard <ArrowRight />
              </Link>
            </Button>
          </div>
        </div>
      </header>
      <main>
        <section className="hero relative overflow-hidden border-b">
          <div className="dots absolute inset-0" />
          <div className="wrap relative grid items-center md:grid-cols-[49%_51%] py-14 md:py-[clamp(44px,4.3vw,86px)]">
            <div className="z-10">
              <div className="inline-flex gap-2 items-center rounded-full bg-blue-500/7 border border-blue-500/20 px-3.5 py-1.5 text-[13px] font-medium text-accent">
                <Sparkles size={15} /> AI-powered data platform
              </div>
              <h1 className="text-[clamp(42px,6.15vw,86px)] leading-[1.045] tracking-[-.062em] font-[730] mt-6 mb-6">
                Data science,
                <br />
                <span className="bg-linear-to-r from-[#235aff] via-[#4566ff] to-[#8742f6] dark:from-blue-400 dark:via-indigo-400 dark:to-purple-400 bg-clip-text text-transparent">
                  automated.
                </span>
              </h1>
              <p className="max-w-[485px] text-base lg:text-[19px] leading-[1.65] text-subtle">
                From raw datasets to predictive models. Clean, explore, and
                understand your data in one AI-powered workspace, without
                writing code.
              </p>
              <div className="flex gap-3 sm:gap-4 mt-8 flex-wrap">
                <Button
                  asChild
                  size="lg"
                  className="max-lg:px-3 max-lg:text-sm"
                >
                  <Link href="/dashboard">
                    Open dashboard <ArrowRight />
                  </Link>
                </Button>
                <Button
                  asChild
                  variant="outline"
                  size="lg"
                  className="max-lg:px-3 max-lg:text-sm"
                >
                  <a href="#features">
                    Explore features <ArrowDown />
                  </a>
                </Button>
              </div>
            </div>
            <div className="md:-mr-[6%] mt-10 md:mt-0 -mb-6 md:mb-0">
              <Illustration />
            </div>
          </div>
        </section>
        <section id="features" className="wrap py-14">
          <div className="flex flex-wrap gap-3 items-center justify-between mb-7">
            <h2 className="text-[30px] font-bold tracking-[-.05em]">
              Platform features
            </h2>
            <Link
              href="/projects"
              className="text-sm font-semibold inline-flex items-center gap-2 text-accent"
            >
              My projects <ArrowRight size={16} />
            </Link>
          </div>
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-5">
            {features.map(({ Icon, name, description, color, available }) => (
              <Card key={name}>
                <div
                  className={
                    "size-12 rounded-xl grid place-items-center " + color
                  }
                >
                  <Icon size={25} />
                </div>
                <h3 className="font-semibold tracking-tight text-lg mt-5 mb-2">
                  {name}
                </h3>
                <p className="text-sm leading-6 text-subtle">{description}</p>
                <div className="mt-4 text-xs font-semibold">
                  {available ? (
                    <Link className="text-accent" href="/projects">
                      Choose a project →
                    </Link>
                  ) : (
                    <span className="text-subtle">Coming soon</span>
                  )}
                </div>
              </Card>
            ))}
          </div>
        </section>
        <section id="workflow" className="wrap border-t py-14">
          <h2 className="text-3xl font-bold tracking-tight mb-7">
            How it works
          </h2>
          <ol className="grid md:grid-cols-3 gap-7">
            {[
              "Create a private project and open its Dataset Hub.",
              "Upload a file, choose a sample or generate synthetic data.",
              "Check column types, filter the preview and download a version.",
            ].map((text, i) => (
              <li key={text} className="flex gap-4 text-subtle">
                <span className="text-accent font-bold">0{i + 1}</span>
                {text}
              </li>
            ))}
          </ol>
          <p className="mt-10 text-sm text-subtle">
            Each version keeps its own schema and normalized Parquet file.
          </p>
        </section>
      </main>
    </div>
  );
}
