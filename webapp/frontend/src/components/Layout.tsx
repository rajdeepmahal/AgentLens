import { useState, useEffect } from 'react';
import { Outlet, NavLink } from 'react-router-dom';
import { Zap, Play, Settings2, ChevronLeft, Moon, Sun } from 'lucide-react';
import { useConfigPanel } from '../contexts/ConfigPanelContext';
import { useChat } from '../contexts/ChatContext';

const navItems = [
  { label: 'New Run', icon: Play, to: '/chat' },
];

export default function Layout() {
  const { toggle } = useConfigPanel();
  const { isRunActive, clearMessages } = useChat();
  const [collapsed, setCollapsed] = useState(false);
  const [darkMode, setDarkMode] = useState(() => {
    if (typeof window !== 'undefined') {
      const stored = localStorage.getItem('theme');
      if (stored) return stored === 'dark';
    }
    return false; // default to light mode
  });

  useEffect(() => {
    document.documentElement.classList.toggle('dark', darkMode);
    localStorage.setItem('theme', darkMode ? 'dark' : 'light');
  }, [darkMode]);

  const sidebarWidth = collapsed ? 'w-14' : 'w-48 xl:w-60';
  const mainMargin = collapsed ? 'ml-14' : 'ml-48 xl:ml-60';

  return (
    <div className="flex min-h-screen">
      {/* Fixed Sidebar */}
      <aside className={`fixed inset-y-0 left-0 ${sidebarWidth} bg-gradient-to-b from-[#1e1b4b] to-[#312e81] dark:from-[#1e1b4b]/40 dark:to-[#312e81]/40 dark:backdrop-blur-xl border-r border-indigo-900/50 flex flex-col z-40 transition-all duration-300 ease-out`}>
        {/* Logo + collapse toggle */}
        <div
          className={`flex items-center ${collapsed ? 'justify-center px-2' : 'gap-3 px-5'} h-16 border-b border-white/10 flex-shrink-0 group`}
        >
          <button
            onClick={() => collapsed && setCollapsed(false)}
            className={`w-9 h-9 bg-gradient-to-br from-violet-400 to-indigo-500 rounded-xl flex items-center justify-center shadow-lg shadow-violet-500/25 flex-shrink-0 ${collapsed ? 'cursor-pointer hover:scale-105 transition-transform' : ''}`}
            title={collapsed ? 'Expand sidebar' : undefined}
          >
            <Zap className="w-4 h-4 text-white" />
          </button>
          {!collapsed && (
            <>
              <p className="text-sm font-semibold text-white leading-tight flex-1 whitespace-nowrap">Q-Agent Eval</p>
              <button
                onClick={() => setCollapsed(true)}
                className="p-1 rounded-lg text-white/30 hover:text-white/70 hover:bg-white/10 transition-all opacity-0 group-hover:opacity-100"
                title="Collapse sidebar"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
            </>
          )}
        </div>

        {/* Navigation */}
        <nav className={`flex-1 ${collapsed ? 'px-1.5' : 'px-3'} py-4 space-y-0.5 overflow-y-auto scrollbar-hide`}>
          {navItems.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/chat'}
              title={collapsed ? item.label : undefined}
              onClick={() => !isRunActive && clearMessages()}
              className={({ isActive }) =>
                `sidebar-nav-link ${collapsed ? 'justify-center px-0' : ''} ${isActive ? 'active' : ''}`
              }
            >
              <item.icon className="w-4 h-4 flex-shrink-0" />
              {!collapsed && item.label}
            </NavLink>
          ))}
        </nav>

        {/* Settings + Theme toggle */}
        <div className={`${collapsed ? 'px-1.5' : 'px-3'} py-3 border-t border-white/10 flex-shrink-0 space-y-0.5`}>
          <button
            onClick={() => setDarkMode(!darkMode)}
            title={collapsed ? (darkMode ? 'Light mode' : 'Dark mode') : undefined}
            className={`sidebar-nav-link w-full ${collapsed ? 'justify-center px-0' : ''}`}
          >
            {darkMode ? <Sun className="w-4 h-4 flex-shrink-0" /> : <Moon className="w-4 h-4 flex-shrink-0" />}
            {!collapsed && (darkMode ? 'Light Mode' : 'Dark Mode')}
          </button>
          <button
            onClick={toggle}
            disabled={isRunActive}
            title={collapsed ? 'Settings' : undefined}
            className={`sidebar-nav-link w-full ${collapsed ? 'justify-center px-0' : ''} ${isRunActive ? 'opacity-40 cursor-not-allowed' : ''}`}
          >
            <Settings2 className="w-4 h-4 flex-shrink-0" />
            {!collapsed && 'Settings'}
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <main className={`${mainMargin} flex-1 min-w-0 transition-all duration-300 ease-out`}>
        <Outlet />
      </main>
    </div>
  );
}
