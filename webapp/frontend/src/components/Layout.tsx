import { useState, useEffect } from 'react';
import { Outlet, useNavigate } from 'react-router-dom';
import { Settings2, Moon, Sun, Workflow, HelpCircle, History } from 'lucide-react';
import { useConfigPanel } from '../contexts/ConfigPanelContext';
import { useChat } from '../contexts/ChatContext';
import { FEATURE_FLAGS } from '../featureFlags';


export default function Layout(): JSX.Element {
  const { toggle } = useConfigPanel();
  const { isRunActive } = useChat();
  const navigate = useNavigate();
  const [darkMode, setDarkMode] = useState(() => {
    if (typeof window !== 'undefined') {
      const stored = localStorage.getItem('theme');
      if (stored) return stored === 'dark';
      return window.matchMedia('(prefers-color-scheme: dark)').matches;
    }
    return false;
  });

  useEffect(() => {
    document.documentElement.classList.toggle('dark', darkMode);
    localStorage.setItem('theme', darkMode ? 'dark' : 'light');
  }, [darkMode]);

  return (
    <div className="flex flex-col min-h-screen">
      {/* Top bar */}
      <header className="flex-shrink-0 h-12 flex items-center justify-between px-4 border-b border-surface-200/60 dark:border-surface-700/50 bg-white/80 dark:bg-surface-900/80 backdrop-blur-sm z-30">
        {/* Logo + app name */}
        <span
          className="font-f1-wide text-xl font-extrabold bg-gradient-to-r from-violet-600 via-primary-400 to-indigo-600 bg-clip-text text-transparent tracking-wider"
          style={{ transform: 'scaleY(1.25)', transformOrigin: 'center' }}
        >
          AgentLens
        </span>

        {/* Actions */}
        <div className="flex items-center gap-1.5">
          <button
            onClick={() => navigate('/runs')}
            title="Run History"
            className="p-2 rounded-lg text-surface-500 dark:text-surface-300 hover:text-surface-700 dark:hover:text-surface-100 hover:bg-surface-100 dark:hover:bg-surface-800 transition-colors"
          >
            <History className="w-5 h-5" />
          </button>
          {FEATURE_FLAGS.HOW_IT_WORKS_ENABLED && (
            <button
              onClick={() => navigate('/how-it-works')}
              title="How It Works"
              className="p-2 rounded-lg text-surface-500 dark:text-surface-300 hover:text-surface-700 dark:hover:text-surface-100 hover:bg-surface-100 dark:hover:bg-surface-800 transition-colors"
            >
              <Workflow className="w-5 h-5" />
            </button>
          )}
          <button
            onClick={() => navigate('/help')}
            title="Help"
            className="p-2 rounded-lg text-surface-500 dark:text-surface-300 hover:text-surface-700 dark:hover:text-surface-100 hover:bg-surface-100 dark:hover:bg-surface-800 transition-colors"
          >
            <HelpCircle className="w-5 h-5" />
          </button>
          <button
            onClick={() => setDarkMode(!darkMode)}
            title={darkMode ? 'Light mode' : 'Dark mode'}
            className="p-2 rounded-lg text-surface-500 dark:text-surface-300 hover:text-surface-700 dark:hover:text-surface-100 hover:bg-surface-100 dark:hover:bg-surface-800 transition-colors"
          >
            {darkMode ? <Sun className="w-5 h-5" /> : <Moon className="w-5 h-5" />}
          </button>
          <button
            onClick={toggle}
            disabled={isRunActive}
            title="Settings"
            className={`p-2 rounded-lg text-surface-500 dark:text-surface-300 hover:text-surface-700 dark:hover:text-surface-100 hover:bg-surface-100 dark:hover:bg-surface-800 transition-colors
              ${isRunActive ? 'opacity-40 cursor-not-allowed' : ''}`}
          >
            <Settings2 className="w-5 h-5" />
          </button>
        </div>
      </header>

      {/* Main Content */}
      <main className="flex-1 min-w-0">
        <Outlet />
      </main>
    </div>
  );
}
