import { Link, useLocation } from "react-router-dom";
import { LogOut, Moon, Sparkles, Sun, User as UserIcon } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { useTheme } from "../../context/ThemeContext";

export default function Navbar() {
  const { user, logout } = useAuth();
  const { isDark, toggleTheme } = useTheme();
  const location = useLocation();
  const profile = user?.profile;

  return (
    <header className="sticky top-0 shrink-0 z-20 border-b border-slate-200 dark:border-slate-800 bg-white/95 dark:bg-slate-900/95 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-7xl items-center justify-between px-4 sm:px-6">
        <div className="flex items-center gap-3">
          <Link to="/genie" className="flex items-center gap-2 font-bold text-slate-900 dark:text-slate-100">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-orange-500 text-white">
              <Sparkles className="h-4 w-4" />
            </span>
            <span>Twiggy Genie</span>
          </Link>

          {profile && (
            <div className="hidden md:flex items-center gap-1.5 text-xs">
              <span className="rounded-full bg-slate-100 dark:bg-slate-800 px-2.5 py-0.5 font-medium text-slate-700 dark:text-slate-200">
                {profile.city}
              </span>
              <span className="rounded-full bg-emerald-50 dark:bg-emerald-950/70 px-2.5 py-0.5 font-medium text-emerald-700 dark:text-emerald-300 uppercase">
                {profile.diet}
              </span>
              <span className="rounded-full bg-orange-50 dark:bg-orange-950/70 px-2.5 py-0.5 font-medium text-orange-700 dark:text-orange-300">
                Budget ₹{profile.budget}
              </span>
              {profile.allergens?.length > 0 && (
                <span className="rounded-full bg-rose-50 dark:bg-rose-950/70 px-2.5 py-0.5 font-medium text-rose-700 dark:text-rose-300">
                  No {profile.allergens.join(", ")}
                </span>
              )}
            </div>
          )}
        </div>

        <nav className="flex items-center gap-2">
          <Link
            to="/genie"
            className={`rounded-lg px-3 py-1.5 text-sm font-medium transition ${
              location.pathname === "/genie"
                ? "bg-orange-50 dark:bg-orange-950/60 text-orange-700 dark:text-orange-300"
                : "text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
            }`}
          >
            Chat
          </Link>
          <Link
            to="/profile"
            className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition ${
              location.pathname === "/profile"
                ? "bg-orange-50 dark:bg-orange-950/60 text-orange-700 dark:text-orange-300"
                : "text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800"
            }`}
          >
            <UserIcon className="h-4 w-4" />
            <span>Profile</span>
          </Link>
          <button
            type="button"
            onClick={toggleTheme}
            title={isDark ? "Switch to light theme" : "Switch to dark theme"}
            aria-label={isDark ? "Switch to light theme" : "Switch to dark theme"}
            className="flex items-center justify-center rounded-lg p-2 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition cursor-pointer"
          >
            {isDark ? <Sun className="h-4 w-4 text-amber-400" /> : <Moon className="h-4 w-4" />}
          </button>
          <button
            type="button"
            onClick={logout}
            className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 transition cursor-pointer"
          >
            <LogOut className="h-4 w-4" />
            <span className="hidden sm:inline">Logout</span>
          </button>
        </nav>
      </div>
    </header>
  );
}
