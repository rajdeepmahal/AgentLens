import { Outlet, NavLink, useLocation } from 'react-router-dom';
import { 
  Sparkles,
  Zap,
} from 'lucide-react';

export default function Layout() {
  const location = useLocation();
  const isNewRun = location.pathname === '/new-run';

  return (
    <div className="min-h-screen bg-surface-50">
      {/* Subtle background mesh gradient */}
      <div className="fixed inset-0 bg-mesh-gradient pointer-events-none" />
      
      {/* Header */}
      <header className="sticky top-0 z-50 glass border-b border-surface-200/50">
        <div className="max-w-6xl mx-auto px-6">
          <div className="flex items-center justify-between h-16">
            {/* Logo */}
            <NavLink to="/new-run" className="flex items-center gap-3 group">
              <div className="relative">
                <div className="w-10 h-10 bg-gradient-to-br from-primary-500 to-primary-600 rounded-xl flex items-center justify-center shadow-soft group-hover:shadow-glow transition-shadow duration-300">
                  <Zap className="w-5 h-5 text-white" />
                </div>
                <div className="absolute -top-1 -right-1 w-3 h-3 bg-success-400 rounded-full border-2 border-white" />
              </div>
              <div className="hidden sm:block">
                <h1 className="text-base font-semibold text-surface-900 group-hover:text-primary-600 transition-colors">
                  Q-Agent Eval
                </h1>
                <p className="text-xs text-surface-500">Testing Framework</p>
              </div>
            </NavLink>

            {/* Navigation */}
            <nav className="flex items-center gap-2">
              <NavLink
                to="/new-run"
                className={({ isActive }) =>
                  `flex items-center gap-2 px-4 py-2 rounded-xl text-sm font-medium transition-all duration-200
                  ${isActive 
                    ? 'bg-primary-50 text-primary-700 shadow-inner-soft' 
                    : 'text-surface-600 hover:bg-surface-100 hover:text-surface-900'
                  }`
                }
              >
                <Sparkles className="w-4 h-4" />
                <span className="hidden sm:inline">New Test Run</span>
              </NavLink>
            </nav>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="relative">
        <div className={`max-w-6xl mx-auto px-6 ${isNewRun ? 'py-8' : 'py-6'}`}>
          <Outlet />
        </div>
      </main>

      {/* Footer - minimal */}
      <footer className="mt-auto py-6 text-center">
        <p className="text-xs text-surface-400">
          Q-Agent Evaluation Framework
        </p>
      </footer>
    </div>
  );
}
