import { Link, useLocation } from "react-router-dom";
import { LogOut, Sparkles, User as UserIcon } from "lucide-react";
import { useAuth } from "../../context/AuthContext";

export default function Navbar() {
  const { user, logout } = useAuth();
  const location = useLocation();
  const profile = user?.profile;

  return (
    <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 backdrop-blur">
      <div className="mx-auto flex h-14 max-w-7xl items-center justify-between px-4 sm:px-6">
        <div className="flex items-center gap-3">
          <Link to="/genie" className="flex items-center gap-2 font-bold text-slate-900">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-orange-500 text-white">
              <Sparkles className="h-4 w-4" />
            </span>
            <span>Twiggy Genie</span>
          </Link>

          {profile && (
            <div className="hidden md:flex items-center gap-1.5 text-xs">
              <span className="rounded-full bg-slate-100 px-2.5 py-0.5 font-medium text-slate-700">
                {profile.city}
              </span>
              <span className="rounded-full bg-emerald-50 px-2.5 py-0.5 font-medium text-emerald-700 uppercase">
                {profile.diet}
              </span>
              <span className="rounded-full bg-orange-50 px-2.5 py-0.5 font-medium text-orange-700">
                Budget ₹{profile.budget}
              </span>
              {profile.allergens?.length > 0 && (
                <span className="rounded-full bg-rose-50 px-2.5 py-0.5 font-medium text-rose-700">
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
                ? "bg-orange-50 text-orange-700"
                : "text-slate-600 hover:bg-slate-100"
            }`}
          >
            Chat
          </Link>
          <Link
            to="/profile"
            className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition ${
              location.pathname === "/profile"
                ? "bg-orange-50 text-orange-700"
                : "text-slate-600 hover:bg-slate-100"
            }`}
          >
            <UserIcon className="h-4 w-4" />
            <span>Profile</span>
          </Link>
          <button
            type="button"
            onClick={logout}
            className="flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium text-slate-600 hover:bg-slate-100 transition cursor-pointer"
          >
            <LogOut className="h-4 w-4" />
            <span className="hidden sm:inline">Logout</span>
          </button>
        </nav>
      </div>
    </header>
  );
}
