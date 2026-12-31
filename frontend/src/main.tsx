import { StrictMode, useEffect } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, NavLink, Route, Routes } from "react-router";
import type { Appearance } from "./api/client";
import { useLoad } from "./api/useLoad";
import { applyAppearance, DEFAULT_APPEARANCE } from "./appearance";
import { Notice } from "./components/ui";
import "./index.css";
import { Admin } from "./pages/Admin";
import { Alerts } from "./pages/Alerts";
import { Dashboard } from "./pages/Dashboard";
import { Log } from "./pages/Log";
import { Messages } from "./pages/Messages";
import { Modules } from "./pages/Modules";
import { Pictures } from "./pages/Pictures";
import { Playlists } from "./pages/Playlists";
import { Schedules } from "./pages/Schedules";
import { Signs } from "./pages/Signs";

const PAGES = [
  ["/", "Dashboard"],
  ["/messages", "Messages"],
  ["/pictures", "Pictures"],
  ["/modules", "Modules"],
  ["/playlists", "Playlists"],
  ["/alerts", "Alerts"],
  ["/schedules", "Schedules"],
  ["/signs", "Signs"],
  ["/log", "Update log"],
  ["/admin", "Admin"],
] as const;

function App() {
  const settings = useLoad<Appearance>("/settings");
  const health = useLoad<{ database: boolean; database_problem: string | null }>("/health", 30_000);
  const look = settings.data ?? DEFAULT_APPEARANCE;

  useEffect(() => applyAppearance(look), [look]);

  return (
    <div className="min-h-screen md:flex">
      <aside className="border-line bg-panel p-4 max-md:border-b md:min-h-screen md:w-56 md:border-r">
        <p className="px-3 py-2 text-xl font-bold">{look.app_name}</p>
        <nav className="flex gap-1 overflow-x-auto md:mt-4 md:flex-col">
          {PAGES.map(([path, label]) => (
            <NavLink
              key={path}
              to={path}
              end
              className={({ isActive }) =>
                `rounded-lg px-3 py-2 text-sm font-medium whitespace-nowrap ${
                  isActive ? "bg-accent text-on-accent" : "text-quiet hover:bg-field hover:text-ink"
                }`
              }
            >
              {label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="mx-auto w-full max-w-6xl min-w-0 flex-1 space-y-6 p-4 md:p-8">
        {health.data?.database === false && (
          <Notice tone="bad">
            The database isn't available. {health.data.database_problem}{" "}
            <Link to="/admin" className="underline">
              Open Admin to fix it
            </Link>
          </Notice>
        )}
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/messages" element={<Messages />} />
          <Route path="/pictures" element={<Pictures />} />
          <Route path="/modules" element={<Modules />} />
          <Route path="/playlists" element={<Playlists />} />
          <Route path="/alerts" element={<Alerts />} />
          <Route path="/schedules" element={<Schedules />} />
          <Route path="/signs" element={<Signs />} />
          <Route path="/log" element={<Log />} />
          <Route
            path="/admin"
            element={
              <Admin
                appearance={settings.data}
                onAppearance={() => void settings.reload()}
                onDatabase={() => {
                  void settings.reload();
                  void health.reload();
                }}
              />
            }
          />
          <Route path="*" element={<p>That page doesn't exist.</p>} />
        </Routes>
      </main>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </StrictMode>,
);
