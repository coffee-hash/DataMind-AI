import "@fontsource-variable/inter";
import "@/styles/globals.css";
import { Providers } from "./providers";
export const metadata = {
  title: "DataMind AI | Autonomous data science",
  description: "A local workspace for data science and machine learning.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" data-scroll-behavior="smooth" suppressHydrationWarning>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
