import { useState, useEffect } from 'react';
import { Outlet, useNavigate } from 'react-router-dom';
import { Settings2, Moon, Sun, Workflow, HelpCircle, History, MessageSquare } from 'lucide-react';
import { useConfigPanel } from '../contexts/ConfigPanelContext';
import { useChat } from '../contexts/ChatContext';
import { FEATURE_FLAGS } from '../featureFlags';
import { useHealthCheck } from '../hooks/useHealthCheck';
import DbHealthBanner from './DbHealthBanner';


function Tooltip({ label, children }: { label: string; children: React.ReactNode }): JSX.Element {
  return (
    <div className="relative group/tip">
      {children}
      <div className="pointer-events-none absolute left-1/2 -translate-x-1/2 top-full mt-1.5 px-2 py-1 rounded-md text-xs font-medium whitespace-nowrap
        bg-surface-800 dark:bg-surface-200 text-white dark:text-surface-900 shadow-lg
        opacity-0 scale-95 group-hover/tip:opacity-100 group-hover/tip:scale-100 transition-all duration-150 z-50">
        {label}
        <div className="absolute left-1/2 -translate-x-1/2 -top-1 w-2 h-2 rotate-45 bg-surface-800 dark:bg-surface-200" />
      </div>
    </div>
  );
}


export default function Layout(): JSX.Element {
  const { toggle } = useConfigPanel();
  const { isRunActive } = useChat();
  const health = useHealthCheck();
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

  const btnClass = "p-2 rounded-lg text-surface-500 dark:text-surface-300 hover:text-surface-700 dark:hover:text-surface-100 hover:bg-surface-100 dark:hover:bg-surface-800 transition-colors";
  const disabledDuringRun = isRunActive ? 'opacity-40 cursor-not-allowed pointer-events-none' : '';

  return (
    <div className="flex flex-col min-h-screen overflow-hidden">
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
          <Tooltip label="Run History">
            <button aria-label="Run History" onClick={() => !isRunActive && navigate('/runs')} className={`${btnClass} ${disabledDuringRun}`}>
              <History className="w-5 h-5" />
            </button>
          </Tooltip>
          {FEATURE_FLAGS.HOW_IT_WORKS_ENABLED && (
            <Tooltip label="How It Works">
              <button aria-label="How It Works" onClick={() => !isRunActive && navigate('/how-it-works')} className={`${btnClass} ${disabledDuringRun}`}>
                <Workflow className="w-5 h-5" />
              </button>
            </Tooltip>
          )}
          {FEATURE_FLAGS.IR_CHAT_ENABLED && (
            <Tooltip label="IR Chat">
              <button aria-label="IR Chat" onClick={() => !isRunActive && navigate('/ir-chat')} className={`${btnClass} ${disabledDuringRun}`}>
                <MessageSquare className="w-5 h-5" />
              </button>
            </Tooltip>
          )}
          <Tooltip label="Help">
            <button aria-label="Help" onClick={() => !isRunActive && navigate('/help')} className={`${btnClass} ${disabledDuringRun}`}>
              <HelpCircle className="w-5 h-5" />
            </button>
          </Tooltip>
          <Tooltip label={darkMode ? 'Light Mode' : 'Dark Mode'}>
            <button aria-label={darkMode ? 'Light Mode' : 'Dark Mode'} onClick={() => setDarkMode(!darkMode)} className={btnClass}>
              {darkMode ? <Sun className="w-5 h-5" /> : <Moon className="w-5 h-5" />}
            </button>
          </Tooltip>
          <Tooltip label="Settings">
            <button
              aria-label="Settings"
              onClick={toggle}
              disabled={isRunActive}
              className={`${btnClass} ${disabledDuringRun}`}
            >
              <Settings2 className="w-5 h-5" />
            </button>
          </Tooltip>
        </div>
      </header>

      <DbHealthBanner health={health} />

      {/* Main Content */}
      <main className="flex-1 min-w-0">
        <Outlet />
      </main>
    </div>
  );
}
